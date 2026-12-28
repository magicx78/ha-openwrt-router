"""Master router, package P2: the runtime controller (no UI, no store).

One :class:`FollowController` per Home Assistant instance
(``hass.data[DATA_FOLLOW_CONTROLLER]``). Every loaded router entry registers
here (``__init__.py``); the controller listens to each router's polls and
is told by the Wi-Fi switch when a user switched a network. The rules live
in :mod:`follow_model`; this module only runs them:

* **pass on (AK2):** a Wi-Fi switch of an active master switched one of the
  master's follow networks with success -> the same network is switched on
  every follower, one follower after the other with a pause (F8), in a
  background task (the master switch returns as fast as in 1.54.0). Every
  follower write runs through ``heal_guard.async_manual_action`` (lock and
  one audit entry, with the context of the user who switched; AK8) and the
  follower's existing ``api.set_wifi_state`` (no new router call).
* **router-side change (F2):** a master poll that shows another state for a
  follow network than the poll before is passed on too (audit without
  user). The first poll after a start or after the network was chosen only
  sets the base. After a command of Home Assistant, polls that still show
  the old state (read before the write) are no edge until a poll confirms
  the command, for at most ``FOLLOW_CONFIRM_WINDOW_S``.
* **catch-up (F3):** a follower that was offline, busy (repair lock) or
  failed is switched on its first good poll after that, with the last
  command, at most ``FOLLOW_CATCH_UP_MAX_AGE_S`` old; a failed one once.
  A user who switches the follower by hand in between drops it (F5).
* **status (F4, F7):** the results per follower are the ``follow`` attribute
  of the master's switch, the follower's switch says whom it ``follows``;
  offline, failed, busy and not switchable keep the master's repair issue
  ``follow_out_of_sync_<entry_id>`` open, which clears itself.

No loops (AK5): followers are never masters (follow_model.follow_groups),
the controller writes to followers through their api, never through their
switch, and the poll after a command of its own is not an edge. Feature off
(the default: no master options) = one look at the entries' options per
poll and per switch, nothing else.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from typing import Any

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store

from .change_log import KIND_WIFI, ORIGIN_MASTER, switched, wifi_uid
from .const import (
    DATA_FOLLOW_CONTROLLER,
    DOMAIN,
    FOLLOW_CATCH_UP_MAX_AGE_S,
    FOLLOW_CONFIRM_WINDOW_S,
    FOLLOW_FOLLOWER_TIMEOUT_S,
    FOLLOW_STEP_PAUSE_S,
    ISSUE_FOLLOW_OUT_OF_SYNC,
    is_switch_entry,
)
from .follow_model import (
    CATCH_UP_RESULTS,
    ISSUE_RESULTS,
    FollowGroups,
    FollowResult,
    MasterConfig,
    SyncState,
    follow_groups,
    has_any_section,
    master_bands,
    master_config,
    networks_of,
    plan_follower,
    sync_state,
    uplinks_of,
)
from .heal_guard import (
    TARGET_WIFI,
    TRANSLATION_REPAIR_RUNNING,
    ManualAction,
    async_manual_action,
)
from .issues import async_clear_issue, async_raise_issue

_LOGGER = logging.getLogger(__name__)

_NO_GROUPS = FollowGroups(followers={}, master_of={})

# (master, ssid, band)
type _NetKey = tuple[str, str, str]
# (master, follower, ssid, band)
type _FollowKey = tuple[str, str, str, str]

# Uplink SSIDs ever seen per router entry (review 2026-12-02, finding 2): a
# router that is not loaded (setup retry, disabled for a moment) keeps its
# uplink protected. Kept until the entry is deleted; one small store.
FOLLOW_STORE_KEY = f"{DOMAIN}.follow_uplinks"
FOLLOW_STORE_VERSION = 1
_SAVE_DELAY_S = 10.0
DATA_FOLLOW_STORE = f"{DOMAIN}_follow_store"


@dataclass
class _UplinkMemory:
    """The uplink SSIDs each router entry ever reported (only ever grows).

    One per instance in ``hass.data``, shared by every controller: one that
    goes (last router unloaded) and a new one see the same memory, and a
    delayed save not written yet is never lost.
    """

    store: Any
    seen: dict[str, frozenset[str]] = field(default_factory=dict)
    loaded: bool = False
    load: asyncio.Task[None] | None = None


def _uplink_memory(hass: HomeAssistant) -> _UplinkMemory:
    memory = hass.data.get(DATA_FOLLOW_STORE)
    if not isinstance(memory, _UplinkMemory):
        memory = _UplinkMemory(Store(hass, FOLLOW_STORE_VERSION, FOLLOW_STORE_KEY))
        hass.data[DATA_FOLLOW_STORE] = memory
    return memory


def _stored_uplinks(memory: _UplinkMemory) -> dict[str, Any]:
    return {"uplinks": {eid: sorted(s) for eid, s in sorted(memory.seen.items())}}


def _save_uplinks(memory: _UplinkMemory) -> None:
    """Save later; never before the stored memory is loaded (no overwrite)."""
    if not memory.loaded:
        return
    try:
        memory.store.async_delay_save(partial(_stored_uplinks, memory), _SAVE_DELAY_S)
    except Exception:  # the memory in RAM still protects
        _LOGGER.debug("Master router: uplink memory not saved", exc_info=True)


async def _async_load_uplinks(memory: _UplinkMemory) -> None:
    fresh = bool(memory.seen)
    try:
        raw = await memory.store.async_load()
    except Exception:  # noqa: BLE001 - start with what the polls report
        _LOGGER.warning("Master router: uplink memory unreadable, starting empty")
        raw = None
    stored = raw.get("uplinks") if isinstance(raw, dict) else None
    if isinstance(stored, dict):
        for entry_id, ssids in stored.items():
            if not isinstance(entry_id, str) or not isinstance(ssids, list):
                continue
            known = {x for x in ssids if isinstance(x, str) and x}
            memory.seen[entry_id] = memory.seen.get(entry_id, frozenset()) | known
    memory.loaded = True
    if fresh:  # seen by polls while loading: keep them too
        _save_uplinks(memory)


async def async_prepare_follow(hass: HomeAssistant) -> None:
    """Load the uplink memory once (``__init__`` and the options dialog)."""
    memory = _uplink_memory(hass)
    if memory.loaded:
        return
    if memory.load is None:
        # one load for every caller (several entries set up at once); the
        # callers await it at once, so a plain loop task is enough
        memory.load = asyncio.get_running_loop().create_task(
            _async_load_uplinks(memory), name=f"{DOMAIN} follow uplink memory"
        )
    await memory.load


def known_uplinks(hass: HomeAssistant) -> set[str]:
    """Every uplink SSID any existing router entry ever reported.

    A router that is not loaded (setup retry, disabled) still protects its
    uplink; the memory of a deleted entry goes. Never fails.
    """
    try:
        memory = _uplink_memory(hass)
        ids = {
            e.entry_id
            for e in hass.config_entries.async_entries(DOMAIN)
            if not is_switch_entry(e)
        }
        gone = [eid for eid in memory.seen if eid not in ids]
        for eid in gone:
            del memory.seen[eid]
        if gone:
            _save_uplinks(memory)
        out: set[str] = set()
        for eid in ids:
            out |= memory.seen.get(eid, frozenset())
        return out
    except Exception:  # the live uplinks still apply
        _LOGGER.debug("Master router: uplink memory unreadable", exc_info=True)
        return set()


def _remember_uplinks(hass: HomeAssistant, entry_id: str, data: Any) -> None:
    """Add what a router reports as its uplink now; nothing is ever removed."""
    seen = frozenset(uplinks_of(data))
    if not seen:
        return
    memory = _uplink_memory(hass)
    old = memory.seen.get(entry_id, frozenset())
    if seen <= old:
        return
    memory.seen[entry_id] = old | seen
    _save_uplinks(memory)


async def _async_pause(seconds: float) -> None:
    """The pause between two followers' writes (F8; a seam for the tests)."""
    if seconds > 0:
        await asyncio.sleep(seconds)


def follow_issue_id(master_id: str) -> str:
    """Issue id of a master whose followers are not all in step."""
    return f"{ISSUE_FOLLOW_OUT_OF_SYNC}_{master_id}"


@dataclass
class _Router:
    """A loaded router entry: what the controller may use of it."""

    entry: Any
    api: Any
    coordinator: Any
    remove_listener: Callable[[], None] | None = None

    @property
    def online(self) -> bool:
        return (
            getattr(self.coordinator, "last_update_success", False) is True
            and getattr(self.coordinator, "data", None) is not None
        )


@dataclass(frozen=True)
class _Command:
    """One change of one master network to pass on."""

    ssid: str
    band: str
    enabled: bool
    context: Context | None = None


@dataclass
class _Pending:
    """A command a follower still owes (F3)."""

    enabled: bool
    at: float
    context: Context | None = None


@dataclass
class _Outcome:
    result: FollowResult
    wrote: bool = False


@dataclass
class FollowController:
    """Passes Wi-Fi changes of master routers on to their followers."""

    hass: HomeAssistant
    now: Callable[[], float] = time.monotonic
    _routers: dict[str, _Router] = field(default_factory=dict)
    # a command of HA, until a master poll confirms it: (state, when)
    _expect: dict[_NetKey, tuple[bool, float]] = field(default_factory=dict)
    _last_seen: dict[_NetKey, bool] = field(default_factory=dict)
    _pending: dict[_FollowKey, _Pending] = field(default_factory=dict)
    _results: dict[_FollowKey, FollowResult] = field(default_factory=dict)
    _queues: dict[str, dict[tuple[str, str], _Command]] = field(default_factory=dict)
    # the command a master's worker passes on now, and the followers done
    _running: dict[str, tuple[_Command, set[str]]] = field(default_factory=dict)
    # when a master's chain last wrote to a follower (F8 across commands)
    _last_write: dict[str, float] = field(default_factory=dict)
    _workers: dict[str, asyncio.Task[None]] = field(default_factory=dict)
    _catch_ups: dict[str, asyncio.Task[None]] = field(default_factory=dict)
    _locks: dict[str, asyncio.Lock] = field(default_factory=dict)
    _issues: dict[str, tuple[str, ...]] = field(default_factory=dict)
    _logged: set[tuple[str, ...]] = field(default_factory=set)

    # --- routers --------------------------------------------------------------

    @callback
    def register(self, entry: Any, api: Any, coordinator: Any) -> None:
        """Add a loaded router; its polls drive edges and catch-up."""
        self.unregister(entry.entry_id)
        router = _Router(entry=entry, api=api, coordinator=coordinator)
        router.remove_listener = coordinator.async_add_listener(
            partial(self._on_poll, entry.entry_id)
        )
        self._routers[entry.entry_id] = router
        # a master sets its base, a follower that still owes a command (it
        # was unloaded) is caught up without waiting for the next poll
        self._on_poll(entry.entry_id)

    @callback
    def unregister(self, entry_id: str) -> None:
        """Drop a router (unload): its tasks stop, its issue goes."""
        router = self._routers.pop(entry_id, None)
        if router is not None and router.remove_listener is not None:
            try:
                router.remove_listener()
            except Exception:  # noqa: BLE001 - a listener HA already dropped
                _LOGGER.debug("Follow listener of %s already removed", entry_id)
        self._hand_over(entry_id)
        for tasks in (self._workers, self._catch_ups):
            task = tasks.pop(entry_id, None)
            if task is not None and not task.done():
                task.cancel()
        self._queues.pop(entry_id, None)
        self._running.pop(entry_id, None)
        self._clear_issue(entry_id)
        self._forget_states(entry_id)

    def _hand_over(self, master_id: str) -> None:
        """A master unloads mid-chain: what its followers did not get is owed.

        Review finding 4: a reload of the master (options saved, setup
        retry) cancels its worker. The running command (for the followers
        not done yet) and the queued ones become catch-ups (F3, same age
        limit), so each follower gets them on its next good poll instead of
        losing them without a word.
        """
        commands: list[tuple[_Command, set[str]]] = []
        running = self._running.get(master_id)
        if running is not None:
            commands.append(running)
        commands += [(c, set()) for c in self._queues.get(master_id, {}).values()]
        if not commands:
            return
        cfg = self._config_of(master_id)
        followers = self.groups().followers.get(master_id, ())
        networks = self._networks(master_id, cfg) if followers else ()
        owed = 0
        for command, done in commands:
            if command.ssid not in networks:
                continue
            for follower_id in followers:
                if follower_id in done:
                    continue
                key = (master_id, follower_id, command.ssid, command.band)
                if cfg.catch_up:
                    self._pending[key] = _Pending(
                        command.enabled, self.now(), command.context
                    )
                owed += 1
        if not owed:
            return
        if cfg.catch_up:
            _LOGGER.info(
                "Master router %s unloaded while passing a change on: %d "
                "follower write(s) are caught up on the next poll",
                master_id,
                owed,
            )
        else:
            _LOGGER.warning(
                "Master router %s unloaded while passing a change on: %d "
                "follower write(s) are not applied (catch-up is off)",
                master_id,
                owed,
            )

    def _forget_states(self, master_id: str, keep: tuple[str, ...] = ()) -> None:
        """Drop the seen and expected states of a master (but ``keep``'s)."""
        for store in (self._last_seen, self._expect):
            for key in [k for k in store if k[0] == master_id and k[1] not in keep]:
                del store[key]

    @property
    def empty(self) -> bool:
        return not self._routers

    async def async_stop(self) -> None:
        """Unregister every router and wait until its tasks have stopped."""
        tasks = [*self._workers.values(), *self._catch_ups.values()]
        for entry_id in list(self._routers):
            self.unregister(entry_id)
        self._workers.clear()
        self._catch_ups.clear()
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task

    # --- the fleet ------------------------------------------------------------

    def _router_entries(self) -> list[Any]:
        return [
            e
            for e in self.hass.config_entries.async_entries(DOMAIN)
            if not is_switch_entry(e)
        ]

    def _configs(self) -> dict[str, MasterConfig]:
        return {
            e.entry_id: master_config(getattr(e, "options", None))
            for e in self._router_entries()
        }

    def groups(self) -> FollowGroups:
        """The effective groups now (options are read live, no reload)."""
        configs = self._configs()
        if not any(cfg.active for cfg in configs.values()):
            return _NO_GROUPS
        groups = follow_groups(configs, routers=configs)
        for master_id, follower_id, why in groups.dropped:
            self._log_once(
                ("dropped", master_id, follower_id, why),
                "Master router %s: follower %s ignored (%s)",
                master_id,
                follower_id,
                why,
            )
        return groups

    def _uplinks(self) -> set[str]:
        """Uplinks of the loaded routers now plus every one ever seen."""
        out = known_uplinks(self.hass)
        for router in self._routers.values():
            out |= uplinks_of(getattr(router.coordinator, "data", None))
        return out

    def _networks(self, master_id: str, cfg: MasterConfig) -> tuple[str, ...]:
        """The master's follow networks minus any uplink SSID of the fleet."""
        uplinks = self._uplinks()
        blocked = [ssid for ssid in cfg.networks if ssid in uplinks]
        if blocked:
            self._log_once(
                ("uplink", master_id, *blocked),
                "Master router %s: %d network(s) are used as an uplink and do "
                "not follow",
                master_id,
                len(blocked),
            )
        return tuple(ssid for ssid in cfg.networks if ssid not in uplinks)

    def _config_of(self, master_id: str) -> MasterConfig:
        router = self._routers.get(master_id)
        entry = (
            router.entry
            if router is not None
            else self.hass.config_entries.async_get_entry(master_id)
        )
        return master_config(getattr(entry, "options", None))

    def _title(self, entry_id: str) -> str:
        router = self._routers.get(entry_id)
        entry = (
            router.entry
            if router is not None
            else self.hass.config_entries.async_get_entry(entry_id)
        )
        title = getattr(entry, "title", None)
        return title if isinstance(title, str) and title else entry_id

    def _log_once(self, key: tuple[str, ...], msg: str, *args: Any) -> None:
        if key not in self._logged:
            self._logged.add(key)
            _LOGGER.warning(msg, *args)

    # --- the switch hook ------------------------------------------------------

    @callback
    def after_manual_switch(
        self,
        entry_id: str,
        ssid: str,
        band: str,
        enabled: bool,
        context: Context | None,
    ) -> None:
        """A user switched a network of ``entry_id`` with success."""
        groups = self.groups()
        if groups is _NO_GROUPS:
            return
        master_id = groups.master_of.get(entry_id)
        if master_id is not None:
            # F5: the user decided for this follower; no catch-up overrides it
            for key in [k for k in self._pending if k[1] == entry_id and k[2] == ssid]:
                del self._pending[key]
        if entry_id not in groups.followers:
            return
        if ssid not in self._networks(entry_id, self._config_of(entry_id)):
            return
        self._expect_state((entry_id, ssid, band), enabled)
        self._enqueue(entry_id, _Command(ssid, band, enabled, context))

    @callback
    def align_now(self, master_id: str, context: Context | None = None) -> int:
        """F6: pass the master's current state of every follow network on.

        Returns the number of commands queued (0 when the router is no
        active master or has no poll).
        """
        groups = self.groups()
        router = self._routers.get(master_id)
        if master_id not in groups.followers or router is None or not router.online:
            return 0
        networks = self._networks(master_id, self._config_of(master_id))
        queued = 0
        for net in networks_of(router.coordinator.data):
            if net.ssid not in networks:
                continue
            self._expect_state((master_id, net.ssid, net.band), net.enabled)
            self._enqueue(master_id, _Command(net.ssid, net.band, net.enabled, context))
            queued += 1
        return queued

    # --- night rest (night_engine.py) -------------------------------------------

    @callback
    def note_change(self, entry_id: str, ssid: str, band: str, enabled: bool) -> None:
        """The night rest switches this network itself, followers included.

        The next polls of a master are then no edge to pass on: a follower
        whose network was off before the night must not come on with it.
        """
        if self.groups().is_master(entry_id):
            self._expect_state((entry_id, ssid, band), enabled)

    def followers_of(self, entry_id: str, ssid: str) -> tuple[str, ...]:
        """The routers that take over a change of ``ssid`` at this master."""
        followers = self.groups().followers.get(entry_id, ())
        if not followers or ssid not in self._networks(
            entry_id, self._config_of(entry_id)
        ):
            return ()
        return followers

    def owes(self, entry_id: str, ssid: str) -> bool:
        """A change of its master for ``ssid`` has not reached this router yet."""
        if any(k[1] == entry_id and k[2] == ssid for k in self._pending):
            return True
        master_id = self.groups().master_of.get(entry_id)
        if master_id is None:
            return False
        running = self._running.get(master_id)
        if (
            running is not None
            and running[0].ssid == ssid
            and entry_id not in running[1]
        ):
            return True
        return any(key[0] == ssid for key in self._queues.get(master_id, {}))

    # --- polls ----------------------------------------------------------------

    @callback
    def _on_poll(self, entry_id: str) -> None:
        """A router finished a poll (good or bad)."""
        try:
            router = self._routers.get(entry_id)
            if router is not None and router.online:
                _remember_uplinks(self.hass, entry_id, router.coordinator.data)
            groups = self.groups()
            if groups.is_master(entry_id):
                self._master_polled(entry_id)
            else:
                self._forget_states(entry_id)
            if entry_id in groups.master_of:
                self._reassess(entry_id, groups.master_of[entry_id])
                self._follower_polled(entry_id)
            for master_id in {*groups.followers, *self._issues}:
                self._sync_issue(master_id, groups)
        except Exception:  # a follow bug never breaks a poll
            _LOGGER.warning("Master router check failed", exc_info=True)

    def _master_polled(self, master_id: str) -> None:
        """F2: an edge in a follow network that HA did not command."""
        router = self._routers.get(master_id)
        if router is None or not router.online:
            return
        networks = self._networks(master_id, self._config_of(master_id))
        self._forget_states(master_id, keep=networks)
        for net in networks_of(router.coordinator.data):
            if net.ssid not in networks:
                continue
            key = (master_id, net.ssid, net.band)
            expected = self._expect.get(key)
            if expected is not None:
                state, at = expected
                if net.enabled != state and self.now() - at < FOLLOW_CONFIRM_WINDOW_S:
                    continue  # a poll that read the router before our write
                del self._expect[key]
                self._last_seen[key] = net.enabled
                if net.enabled == state:
                    continue  # confirmed
                # still different after the window: switched on the router
                # meanwhile (review finding 5) - an edge like any other
            else:
                before = self._last_seen.get(key)
                self._last_seen[key] = net.enabled
                if before is None or before == net.enabled:
                    continue
            _LOGGER.info(
                "Master router %s: a follow network changed on the router; "
                "passing it on",
                master_id,
            )
            self._enqueue(master_id, _Command(net.ssid, net.band, net.enabled))

    def _expect_state(self, key: _NetKey, enabled: bool) -> None:
        """HA commanded ``enabled``: no master poll may read it as an edge."""
        self._expect[key] = (enabled, self.now())
        self._last_seen[key] = enabled

    def _master_state(self, master_id: str, ssid: str, band: str) -> bool | None:
        """What the master has now: HA's last command or its last poll."""
        seen = self._last_seen.get((master_id, ssid, band))
        if seen is not None:
            return seen
        router = self._routers.get(master_id)
        if router is None or not router.online:
            return None
        for net in networks_of(router.coordinator.data):
            if net.ssid == ssid and net.band == band:
                return net.enabled
        return None

    def _reassess(self, follower_id: str, master_id: str) -> None:
        """F4: a follower that matches again drops its old bad result.

        Read-only, from the follower's poll: in step (by hand, a later
        command or a catch-up) or the network is gone -> the result goes, so
        the issue and the attribute show what is true now. An offline
        result goes only once the follower answers again (offline reads as
        offline). No router call.
        """
        keys = [
            k
            for k, r in self._results.items()
            if k[0] == master_id and k[1] == follower_id and r in ISSUE_RESULTS
        ]
        if not keys:
            return
        router = self._routers.get(follower_id)
        data = router.coordinator.data if router and router.online else None
        master = self._routers.get(master_id)
        master_nets = (
            networks_of(getattr(master.coordinator, "data", None)) if master else []
        )
        for key in keys:
            _, _, ssid, band = key
            enabled = self._master_state(master_id, ssid, band)
            if enabled is None:
                continue  # the master's state is not known: keep it
            state = sync_state(
                ssid,
                band,
                enabled,
                master_bands(master_nets, ssid) | {band},
                networks_of(data) if data is not None else None,
                has_any_section=has_any_section(data),
            )
            if state in (SyncState.IN_SYNC, SyncState.NOT_PRESENT):
                del self._results[key]

    def _follower_polled(self, follower_id: str) -> None:
        """F3: a good poll of a follower that still owes a command."""
        router = self._routers.get(follower_id)
        if router is None or not router.online:
            return
        if not any(k[1] == follower_id for k in self._pending):
            return
        task = self._catch_ups.get(follower_id)
        if task is not None and not task.done():
            return
        self._catch_ups[follower_id] = self._start(
            self._async_catch_up(follower_id), f"follow catch-up {follower_id}"
        )

    # --- running commands -----------------------------------------------------

    def _start(self, coro: Any, name: str) -> asyncio.Task[None]:
        return self.hass.async_create_background_task(coro, name, eager_start=False)

    def _enqueue(self, master_id: str, command: _Command) -> None:
        queue = self._queues.setdefault(master_id, {})
        key = (command.ssid, command.band)
        queue.pop(key, None)  # the last command wins, at the end of the queue
        queue[key] = command
        task = self._workers.get(master_id)
        if task is None or task.done():
            self._workers[master_id] = self._start(
                self._async_work(master_id), f"follow {master_id}"
            )

    async def _async_work(self, master_id: str) -> None:
        queue = self._queues.get(master_id)
        while queue:
            key, command = next(iter(queue.items()))
            del queue[key]
            try:
                await self._async_propagate(master_id, command)
            except asyncio.CancelledError:
                raise
            except Exception:  # one bad run must not stop the queue
                _LOGGER.warning(
                    "Master router %s: passing a change on failed",
                    master_id,
                    exc_info=True,
                )
        self._workers.pop(master_id, None)

    def _lock(self, follower_id: str) -> asyncio.Lock:
        return self._locks.setdefault(follower_id, asyncio.Lock())

    async def _async_propagate(self, master_id: str, command: _Command) -> None:
        """Pass one command on to every follower, one after the other."""
        master = self._routers.get(master_id)
        groups = self.groups()
        followers = groups.followers.get(master_id, ())
        cfg = self._config_of(master_id)
        if master is None or not followers:
            return
        if command.ssid not in self._networks(master_id, cfg):
            return
        bands = master_bands(
            networks_of(getattr(master.coordinator, "data", None)), command.ssid
        ) | {command.band}
        queue = self._queues.get(master_id, {})
        results: Counter[str] = Counter()
        done: set[str] = set()
        self._running[master_id] = (command, done)
        try:
            for follower_id in followers:
                if (command.ssid, command.band) in queue:
                    break  # a newer command for this network follows (last wins)
                async with self._lock(follower_id):
                    outcome = await self._async_apply(
                        master_id,
                        follower_id,
                        command,
                        bands,
                        pause=self._pause_for(master_id),
                        cfg=cfg,
                    )
                done.add(follower_id)
                if outcome.wrote:
                    self._last_write[master_id] = self.now()
                results[outcome.result.value] += 1
        finally:
            if self._running.get(master_id, (None,))[0] is command:
                del self._running[master_id]
        self._sync_issue(master_id, self.groups())
        summary = ", ".join(f"{k}={v}" for k, v in sorted(results.items()))
        if any(FollowResult(k) in ISSUE_RESULTS for k in results):
            _LOGGER.warning(
                "Master router %s: change passed on (%s)", master_id, summary
            )
        else:
            _LOGGER.info("Master router %s: change passed on (%s)", master_id, summary)

    def _pause_for(self, master_id: str) -> float:
        """F8: at least the step pause since this master's last follower write.

        Also between two commands (review finding 6): a second change right
        after the first does not start with a write.
        """
        last = self._last_write.get(master_id)
        if last is None:
            return 0.0
        return max(0.0, FOLLOW_STEP_PAUSE_S - (self.now() - last))

    async def _async_apply(
        self,
        master_id: str,
        follower_id: str,
        command: _Command,
        bands: set[str],
        *,
        pause: float,
        cfg: MasterConfig,
    ) -> _Outcome:
        """Switch one follower (lock held); record the result and catch-up."""
        key = (master_id, follower_id, command.ssid, command.band)
        outcome = await self._async_write(follower_id, command, bands, pause=pause)
        self._results[key] = outcome.result
        if outcome.result in CATCH_UP_RESULTS and cfg.catch_up:
            self._pending[key] = _Pending(command.enabled, self.now(), command.context)
        else:
            self._pending.pop(key, None)
        return outcome

    async def _async_write(
        self, follower_id: str, command: _Command, bands: set[str], *, pause: float
    ) -> _Outcome:
        router = self._routers.get(follower_id)
        if router is None or not router.online:
            return _Outcome(FollowResult.OFFLINE)
        data = router.coordinator.data
        plan = plan_follower(
            command.ssid,
            command.band,
            command.enabled,
            bands,
            networks_of(data),
            has_any_section=has_any_section(data),
        )
        if plan.result is not FollowResult.PENDING:
            return _Outcome(plan.result)
        if pause > 0:
            await _async_pause(pause)  # F8
        action = (
            ManualAction.WIFI_ENABLE if command.enabled else ManualAction.WIFI_DISABLE
        )
        for net in plan.to_switch:
            try:
                async with async_manual_action(
                    self.hass, follower_id, action, TARGET_WIFI, command.context
                ) as outcome:
                    outcome.note(
                        switched(
                            KIND_WIFI,
                            wifi_uid(follower_id, net.uci_section),
                            net.ssid,
                            command.enabled,
                            detail={"band": net.band},
                            origin=ORIGIN_MASTER,
                        )
                    )
                    async with asyncio.timeout(FOLLOW_FOLLOWER_TIMEOUT_S):
                        ok = await router.api.set_wifi_state(
                            net.uci_section, enabled=command.enabled
                        )
                    outcome.report(ok)
            except HomeAssistantError as err:
                busy = getattr(err, "translation_key", None) == (
                    TRANSLATION_REPAIR_RUNNING
                )
                return _Outcome(
                    FollowResult.REFUSED_BUSY if busy else FollowResult.FAILED, True
                )
            except asyncio.CancelledError:
                raise
            except Exception as err:  # noqa: BLE001 - reported per follower
                _LOGGER.debug(
                    "Follower %s: Wi-Fi write failed (%s)",
                    follower_id,
                    type(err).__name__,
                )
                return _Outcome(FollowResult.FAILED, True)
            if not ok:
                return _Outcome(FollowResult.FAILED, True)
        try:
            await router.coordinator.async_request_refresh()
        except Exception:  # noqa: BLE001 - the write is done; the poll will come
            _LOGGER.debug("Follower %s: refresh after the write failed", follower_id)
        return _Outcome(FollowResult.OK, True)

    async def _async_catch_up(self, follower_id: str) -> None:
        """F3: the owed commands of one follower, once each."""
        keys = [k for k in self._pending if k[1] == follower_id]
        try:
            for key in keys:
                master_id, _, ssid, band = key
                async with self._lock(follower_id):
                    pending = self._pending.get(key)
                    if pending is None:
                        continue  # done or dropped meanwhile
                    if not self._still_owed(key, pending):
                        del self._pending[key]
                        self._results.pop(key, None)
                        continue
                    before = self._results.get(key)
                    master = self._routers.get(master_id)
                    bands = master_bands(
                        networks_of(getattr(master.coordinator, "data", None))
                        if master is not None
                        else [],
                        ssid,
                    ) | {band}
                    outcome = await self._async_write(
                        follower_id,
                        _Command(ssid, band, pending.enabled, pending.context),
                        bands,
                        pause=0.0,
                    )
                    self._results[key] = outcome.result
                    if outcome.result in (
                        FollowResult.OFFLINE,
                        FollowResult.REFUSED_BUSY,
                    ):
                        continue  # still owed (same age limit)
                    # done, nothing to do there, or failed again: the one
                    # retry of a failed write is spent
                    del self._pending[key]
                    _LOGGER.info(
                        "Follower %s caught up (%s -> %s)",
                        follower_id,
                        before.value if before else "-",
                        outcome.result.value,
                    )
        finally:
            self._catch_ups.pop(follower_id, None)
            groups = self.groups()
            for master_id in {k[0] for k in keys}:
                self._sync_issue(master_id, groups)

    def _still_owed(self, key: _FollowKey, pending: _Pending) -> bool:
        master_id, follower_id, ssid, _band = key
        if self.now() - pending.at > FOLLOW_CATCH_UP_MAX_AGE_S:
            _LOGGER.info(
                "Follower %s: a change of master %s is older than the catch-up "
                "limit and is not applied",
                follower_id,
                master_id,
            )
            return False
        groups = self.groups()
        cfg = self._config_of(master_id)
        return (
            groups.master_of.get(follower_id) == master_id
            and cfg.catch_up
            and ssid in self._networks(master_id, cfg)
        )

    # --- status ---------------------------------------------------------------

    def _bad_followers(self, master_id: str, groups: FollowGroups) -> list[str]:
        followers = set(groups.followers.get(master_id, ()))
        networks = set(self._config_of(master_id).networks)
        return sorted(
            {
                fid
                for (mid, fid, ssid, _band), result in self._results.items()
                if mid == master_id
                and fid in followers
                and ssid in networks
                and result in ISSUE_RESULTS
            }
        )

    def _sync_issue(self, master_id: str, groups: FollowGroups) -> None:
        """Open, update or clear the master's repair issue (F4)."""
        bad = (
            self._bad_followers(master_id, groups) if master_id in self._routers else []
        )
        if not bad:
            self._clear_issue(master_id)
            return
        titles = tuple(self._title(fid) for fid in bad)
        if self._issues.get(master_id) == titles:
            return
        self._issues[master_id] = titles
        async_raise_issue(
            self.hass,
            follow_issue_id(master_id),
            ISSUE_FOLLOW_OUT_OF_SYNC,
            ir.IssueSeverity.WARNING,
            {
                "master": self._title(master_id),
                "followers": ", ".join(titles),
                "count": str(len(titles)),
            },
        )

    def _clear_issue(self, master_id: str) -> None:
        if self._issues.pop(master_id, None) is not None:
            async_clear_issue(self.hass, follow_issue_id(master_id))

    def diagnostics(self, entry_id: str) -> dict[str, Any]:
        """Counts for the diagnostics download (P4).

        Role, the stored choice as counts, results and catch-ups as counts.
        No SSID, no router title and no other entry_id.
        """
        cfg = self._config_of(entry_id)
        groups = self.groups()
        if groups.is_master(entry_id):
            role = "master"
        elif entry_id in groups.master_of:
            role = "follower"
        else:
            role = "none"
        out: dict[str, Any] = {
            "loaded": True,
            "registered": entry_id in self._routers,
            "role": role,
            "option_enabled": cfg.enabled,
            "catch_up": cfg.catch_up,
            "followers_chosen": len(cfg.followers),
            "networks_chosen": len(cfg.networks),
        }
        if role == "master":
            out |= {
                "followers_effective": len(groups.followers[entry_id]),
                "followers_dropped": dict(
                    Counter(why for mid, _, why in groups.dropped if mid == entry_id)
                ),
                "networks_effective": len(self._networks(entry_id, cfg)),
                "results": dict(
                    Counter(
                        r.value for k, r in self._results.items() if k[0] == entry_id
                    )
                ),
                "pending_catch_up": sum(1 for k in self._pending if k[0] == entry_id),
                "queued": len(self._queues.get(entry_id, {})),
                "issue_open": entry_id in self._issues,
            }
        elif role == "follower":
            out |= {
                "results": dict(
                    Counter(
                        r.value for k, r in self._results.items() if k[1] == entry_id
                    )
                ),
                "pending_catch_up": sum(1 for k in self._pending if k[1] == entry_id),
            }
        return out

    def attributes(
        self, entry_id: str, ssid: str, band: str, enabled: bool | None
    ) -> dict[str, Any]:
        """Extra attributes of one Wi-Fi switch (empty when it plays no part)."""
        groups = self.groups()
        if groups is _NO_GROUPS or not ssid:
            return {}
        master_id = groups.master_of.get(entry_id)
        if master_id is not None:
            if ssid in self._networks(master_id, self._config_of(master_id)):
                return {"follows": self._title(master_id)}
            return {}
        if entry_id not in groups.followers:
            return {}
        if ssid not in self._networks(entry_id, self._config_of(entry_id)):
            return {}
        master = self._routers.get(entry_id)
        bands = master_bands(
            networks_of(getattr(master.coordinator, "data", None) if master else None),
            ssid,
        ) | {band}
        status: dict[str, str] = {}
        for follower_id in groups.followers[entry_id]:
            result = self._results.get((entry_id, follower_id, ssid, band))
            if result in ISSUE_RESULTS:
                status[self._title(follower_id)] = result.value
                continue
            router = self._routers.get(follower_id)
            data = router.coordinator.data if router and router.online else None
            state = sync_state(
                ssid,
                band,
                bool(enabled),
                bands,
                networks_of(data) if data is not None else None,
                has_any_section=has_any_section(data),
            )
            status[self._title(follower_id)] = state.value
        return {"follow": status}


# --- module surface (switch.py, __init__.py) ---------------------------------------


def async_get_follow_controller(hass: HomeAssistant | None) -> FollowController | None:
    """The controller of this instance, or None (never created here)."""
    if hass is None:
        return None
    data = getattr(hass, "data", None)
    if not isinstance(data, dict):
        return None
    controller = data.get(DATA_FOLLOW_CONTROLLER)
    return controller if isinstance(controller, FollowController) else None


@callback
def async_setup_follow(hass: HomeAssistant, entry: Any) -> None:
    """Register a loaded router entry (wrapper in ``__init__.py``)."""
    runtime = getattr(entry, "runtime_data", None)
    api = getattr(runtime, "api", None)
    coordinator = getattr(runtime, "coordinator", None)
    if api is None or coordinator is None:
        return
    controller = async_get_follow_controller(hass)
    if controller is None:
        controller = FollowController(hass)
        hass.data[DATA_FOLLOW_CONTROLLER] = controller
    controller.register(entry, api, coordinator)
    entry.async_on_unload(partial(async_release_follow, hass, entry.entry_id))


@callback
def async_release_follow(hass: HomeAssistant, entry_id: str) -> None:
    """Unregister a router; the last one takes the controller with it."""
    controller = async_get_follow_controller(hass)
    if controller is None:
        return
    controller.unregister(entry_id)  # cancels the router's own tasks
    if controller.empty:
        hass.data.pop(DATA_FOLLOW_CONTROLLER, None)


@callback
def async_after_manual_switch(
    hass: HomeAssistant | None,
    entry_id: str,
    ssid: str,
    band: str,
    enabled: bool,
    context: Context | None,
) -> None:
    """Hook of the Wi-Fi switch after a successful write; never raises."""
    controller = async_get_follow_controller(hass)
    if controller is None:
        return
    try:
        controller.after_manual_switch(entry_id, ssid, band, enabled, context)
    except Exception:  # the master switch must never fail here
        _LOGGER.warning("Master router: passing a change on failed", exc_info=True)


def follow_attributes(
    hass: HomeAssistant | None,
    entry_id: str,
    ssid: str,
    band: str,
    enabled: bool | None,
) -> dict[str, Any]:
    """Attributes for a Wi-Fi switch; {} without the feature; never raises."""
    controller = async_get_follow_controller(hass)
    if controller is None:
        return {}
    try:
        return controller.attributes(entry_id, ssid, band, enabled)
    except Exception:  # an attribute bug never breaks a state write
        _LOGGER.debug("Master router attributes failed", exc_info=True)
        return {}


__all__ = [
    "FollowController",
    "async_after_manual_switch",
    "async_get_follow_controller",
    "async_release_follow",
    "async_setup_follow",
    "follow_attributes",
    "follow_issue_id",
]
