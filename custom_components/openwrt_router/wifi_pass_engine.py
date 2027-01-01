"""Change a Wi-Fi password on every router at once (docs/wifi-password.md).

One :class:`WifiPassword` per Home Assistant, started by an administrator:

1. **Check** every router: reachable, may be changed, no link between routers
   on this network. Nothing changes. One bad router ends the run here.
2. **Prepare** every router (``arm``), still without a change.
3. **Apply** on all routers together, not saved. From here every router goes
   back to the old password by itself after :data:`wifi_pass_shell.WINDOW_S`
   seconds, whatever happens to Home Assistant or the network.
4. **Verify**: every router answers and really sends with the new password,
   twice in a row. The routers without this network must answer, too: they
   may be reached over a radio link of one that changed.
5. **Save** on all routers, or take it back on all.

Afterwards :attr:`WifiPassword.run` lists the devices that were connected
before and which of them are back.

The new password is a local variable of one run. It is never stored, logged,
audited, put into an error or returned by a route; the router reads it from
standard input. After a restart of Home Assistant a run is not continued.

The present password is read from the routers on request, in two ways:
:meth:`WifiPassword.async_current` returns it once to an administrator who asked
to see it (audited, without the password), :meth:`WifiPassword.async_compare`
only says whether a typed one is the same. For the second, keyed hashes stay in
memory for :data:`COMPARE_S` seconds, so typing does not ask the routers again.

:data:`WIFI_PASSWORD_RELEASED` is the delivery latch: while it is False no
router is asked or changed, whoever calls.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import logging
import secrets
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, field
from datetime import timedelta
from typing import Any, Final

from homeassistant.config_entries import SOURCE_IGNORE, ConfigEntryState
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store

from . import wifi_pass_shell as shell
from .api import OpenWrtAuthError, async_wifi_password_command
from .change_log import Change
from .const import (
    CLIENT_KEY_HOSTNAME,
    CLIENT_KEY_MAC,
    CLIENT_KEY_SSID,
    CLIENT_KEY_UNAUTHORIZED,
    DOMAIN,
    NON_AP_RADIO_MODES,
    RADIO_KEY_ENABLED,
    RADIO_KEY_MODE,
    RADIO_KEY_SSID,
    is_switch_entry,
)
from .heal_guard import TARGET_WIFI, ManualAction, async_manual_action
from .store_guard import async_save_quietly
from .wifi_pass_model import Key, keys_of, plan_change

_LOGGER = logging.getLogger(__name__)

# The delivery latch, as firmware_engine.FIRMWARE_RELEASED: a code constant, no
# option or user can flip it. Opened on 2026-12-28 with the owner's approval.
WIFI_PASSWORD_RELEASED: Final = True

DATA_KEY: Final = f"{DOMAIN}_wifi_password"
STORE_KEY: Final = f"{DOMAIN}.wifi_password"
STORE_VERSION: Final = 1
NOTIFICATION_ID: Final = f"{DOMAIN}_wifi_password"
# How long the list of missing devices is kept up to date.
FOLLOW_S: Final = 7 * 24 * 3600
_FOLLOW_EVERY: Final = timedelta(seconds=30)

# Present password: how long hashes serve the comparison, and one read's limit.
COMPARE_S: Final = 120.0
_READ_S: Final = 20
EVENT_SHOWN: Final = "wifi_password.shown"

# Run states
RUNNING: Final = "running"
DONE: Final = "done"
FAILED: Final = "failed"  # stopped before anything changed
REVERTED: Final = "reverted"  # changed, and back to the old password
MIXED: Final = "mixed"  # some routers have the new one, some the old one
INTERRUPTED: Final = "interrupted"  # Home Assistant restarted

# Phases, also the steps of the panel
CHECKING: Final = "checking"
PREPARING: Final = "preparing"
APPLYING: Final = "applying"
VERIFYING: Final = "verifying"
SAVING: Final = "saving"
GOING_BACK: Final = "going_back"

# Router states
WAITING: Final = "waiting"
READY: Final = "ready"
CHANGED: Final = "changed"
SAVED: Final = "saved"
OLD: Final = "old"
WITHOUT: Final = "without"  # does not have this network
SKIPPED: Final = "skipped"  # did not answer, left out on request
UNCLEAR: Final = "unclear"
ERROR: Final = "error"


@dataclass(frozen=True, slots=True)
class Timing:
    """Seconds; the tests use shorter ones."""

    window: int = shell.WINDOW_S
    first_look: float = 12.0
    poll: float = 6.0
    verify: float = 150.0  # from the first apply
    save_margin: float = 15.0  # no confirmation this close to the window's end
    retry: float = 3.0
    settle: float = 45.0  # after the window, for routers that go back


class WifiPasswordError(Exception):
    """A refused request; ``reason`` is a fixed code, never router data."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(slots=True)
class RouterItem:
    """One router of a run."""

    entry_id: str
    title: str
    state: str = WAITING
    reason: str | None = None


@dataclass(slots=True)
class DeviceItem:
    """One device that was connected when the change began."""

    mac: str
    name: str | None
    back: bool = False


@dataclass(slots=True)
class Run:
    """The running or the last change. Never holds a password."""

    ssid: str
    started_at: float
    routers: list[RouterItem]
    state: str = RUNNING
    phase: str = CHECKING
    reason: str | None = None
    finished_at: float | None = None
    same_elsewhere: list[str] = field(default_factory=list)
    devices: list[DeviceItem] = field(default_factory=list)

    def item(self, entry_id: str) -> RouterItem:
        """The router's entry."""
        return next(r for r in self.routers if r.entry_id == entry_id)


class _StopRun(Exception):
    """Ends a run with a reason; the state depends on the phase."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def wifi_password_released() -> bool:
    """The delivery latch, read at call time."""
    return WIFI_PASSWORD_RELEASED is True


class WifiPassword:
    """Runs a change, remembers the result and the missing devices."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        store: Any = None,
        timing: Timing | None = None,
        released: Callable[[], bool] = wifi_password_released,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """Nothing is read or sent here."""
        self.hass = hass
        self.timing = timing or Timing()
        self.run: Run | None = None
        self._store = store or Store(hass, STORE_VERSION, STORE_KEY)
        self._released = released
        self._clock = clock
        self._follow_off: Callable[[], None] | None = None
        # Network -> (read at, hashes, routers that did not answer)
        self._hashes: dict[str, tuple[float, frozenset[bytes], bool]] = {}
        self._hash_key = secrets.token_bytes(32)
        self._read_lock = asyncio.Lock()

    # --- store and view ---------------------------------------------------------

    async def async_load(self) -> None:
        """Read the last run; one that a restart cut off has ended."""
        raw = await self._store.async_load()
        if not isinstance(raw, Mapping):
            return
        try:
            self.run = Run(
                **{
                    **raw,
                    "routers": [RouterItem(**item) for item in raw["routers"]],
                    "devices": [DeviceItem(**item) for item in raw["devices"]],
                }
            )
        except (KeyError, TypeError) as err:
            _LOGGER.warning("Last password change not read (%s)", type(err).__name__)
            return
        if self.run.state == RUNNING:
            # Nobody confirmed: the routers go back by themselves. Only while
            # saving some may have the new password already.
            saving = self.run.phase == SAVING
            for item in self.run.routers:
                if item.state == CHANGED:
                    item.state = UNCLEAR if saving else OLD
            await self._async_finish(self.run, MIXED if saving else INTERRUPTED)
        self._follow()

    async def _async_save(self) -> None:
        await async_save_quietly(
            self._store, asdict(self.run) if self.run else None, "Wi-Fi password change"
        )

    def view(self) -> dict[str, Any]:
        """Everything the panel shows (administrators only)."""
        self._look_for_devices()
        return {
            "released": self._released(),
            "networks": self.networks(),
            "routers": len(self._entries()),
            "run": asdict(self.run) if self.run else None,
        }

    def networks(self) -> list[dict[str, Any]]:
        """Networks of the last poll: name, routers and devices on it."""
        found: dict[str, dict[str, Any]] = {}
        for entry in self._entries():
            data = getattr(self._coordinator(entry), "data", None)
            for radio in getattr(data, "wifi_radios", None) or []:
                ssid = radio.get(RADIO_KEY_SSID)
                mode = str(radio.get(RADIO_KEY_MODE) or "").lower()
                if not isinstance(ssid, str) or not ssid or mode in NON_AP_RADIO_MODES:
                    continue
                item = found.setdefault(ssid, {"routers": set(), "active": False})
                item["routers"].add(entry.entry_id)
                item["active"] |= bool(radio.get(RADIO_KEY_ENABLED))
        clients = self._clients()
        return [
            {
                "ssid": ssid,
                "routers": len(item["routers"]),
                "active": item["active"],
                "devices": sum(1 for on in clients.values() if on == ssid),
            }
            for ssid, item in sorted(found.items())
        ]

    # --- Home Assistant side ------------------------------------------------------

    def _entries(self) -> list[Any]:
        """Every router of the installation, also one that does not answer."""
        return [
            entry
            for entry in self.hass.config_entries.async_entries(DOMAIN)
            if not is_switch_entry(entry)
            and entry.disabled_by is None
            and entry.source != SOURCE_IGNORE
        ]

    @staticmethod
    def _coordinator(entry: Any) -> Any:
        if entry.state is not ConfigEntryState.LOADED:
            return None
        return getattr(getattr(entry, "runtime_data", None), "coordinator", None)

    def _clients(self) -> dict[str, str]:
        """MAC -> network, from routers that answered their last poll."""
        found: dict[str, str] = {}
        for entry in self._entries():
            coordinator = self._coordinator(entry)
            if coordinator is None or coordinator.last_update_success is not True:
                continue
            for client in getattr(coordinator.data, "clients", None) or []:
                mac, ssid = client.get(CLIENT_KEY_MAC), client.get(CLIENT_KEY_SSID)
                if mac and ssid and not client.get(CLIENT_KEY_UNAUTHORIZED):
                    found[str(mac).upper()] = str(ssid)
        return found

    def _devices_on(self, ssid: str) -> list[DeviceItem]:
        from .device_records import async_get_device_records
        from .fleet import fleet_client_names

        records = async_get_device_records(self.hass)
        names = fleet_client_names(self.hass)
        own = {
            str(c.get(CLIENT_KEY_MAC)).upper(): c.get(CLIENT_KEY_HOSTNAME)
            for entry in self._entries()
            for c in getattr(
                getattr(self._coordinator(entry), "data", None), "clients", None
            )
            or []
        }
        items = [
            DeviceItem(
                mac,
                (records.name_of(mac) if records else None)
                or names.get(mac, (None, None))[0]
                or own.get(mac)
                or None,
            )
            for mac, on in self._clients().items()
            if on == ssid
        ]
        return sorted(items, key=lambda d: ((d.name or "~").lower(), d.mac))

    # --- missing devices -------------------------------------------------------------

    def _follow(self) -> None:
        """Watch for the missing devices, from memory only."""
        self._unfollow()
        run = self.run
        if run is None or run.state not in (DONE, MIXED) or not run.devices:
            return

        @callback
        def look(_now: Any) -> None:
            if self._look_for_devices():
                self.hass.async_create_task(self._async_save())
            ended = run.finished_at or 0
            if all(d.back for d in run.devices) or not (
                0 <= self._clock() - ended <= FOLLOW_S
            ):
                self._unfollow()

        self._follow_off = async_track_time_interval(self.hass, look, _FOLLOW_EVERY)

    def _unfollow(self) -> None:
        if self._follow_off is not None:
            self._follow_off()
            self._follow_off = None

    def _look_for_devices(self) -> bool:
        """Mark devices that are on the network again; True: something new.

        Once back stays back: a phone that leaves the house is not missing.
        """
        run = self.run
        if run is None or run.state not in (DONE, MIXED) or self._follow_off is None:
            return False
        clients = self._clients()
        new = [d for d in run.devices if not d.back and clients.get(d.mac) == run.ssid]
        for device in new:
            device.back = True
        return bool(new)

    # --- the present password ---------------------------------------------------------

    async def _async_read_keys(self, ssid: str) -> tuple[list[Key], list[str]]:
        """Passwords per access point, and the names of silent routers.

        Reads only. Raises :class:`WifiPasswordError`.
        """
        if not self._released():
            raise WifiPasswordError("not_released")
        if self.run is not None and self.run.state == RUNNING:
            raise WifiPasswordError("busy")
        if ssid not in {n["ssid"] for n in self.networks()}:
            raise WifiPasswordError("not_found")
        configs: dict[str, Mapping[str, Any]] = {}
        silent: list[str] = []

        async def one(entry: Any) -> None:
            try:
                api = self._api(entry.entry_id)
                async with asyncio.timeout(_READ_S):
                    answer = await api.async_read_wireless_secrets()
                configs[entry.entry_id] = answer
            except Exception as err:  # noqa: BLE001 - the other routers count
                _LOGGER.debug("Wireless config not read (%s)", type(err).__name__)
                silent.append(entry.title)

        await asyncio.gather(*(one(entry) for entry in self._entries()))
        if not configs:
            raise WifiPasswordError("unreachable")
        try:
            return keys_of(configs, ssid), sorted(silent)
        except ValueError as err:
            raise WifiPasswordError(str(err)) from None

    async def async_current(self, ssid: str, user_id: str | None) -> dict[str, Any]:
        """The present password in plain text, for the one who asked.

        More than one entry: the routers disagree. Access points that are
        switched off count only when none is on.
        """
        from .guest_wifi import async_audit

        keys, silent = await self._async_read_keys(ssid)
        titles = {entry.entry_id: entry.title for entry in self._entries()}
        shown = [key for key in keys if key.active] or keys
        groups: dict[str, set[str]] = {}
        for key in shown:
            groups.setdefault(key.value, set()).add(titles.get(key.entry_id, "?"))
        await async_audit(self.hass, EVENT_SHOWN, user_id, {}, "wifi_password")
        return {
            "passwords": [
                {"password": value, "routers": sorted(routers)}
                for value, routers in groups.items()
            ],
            "silent": silent,
        }

    def _hash(self, password: str) -> bytes:
        return hmac.digest(
            self._hash_key, password.encode(errors="replace"), hashlib.sha256
        )

    async def async_compare(self, ssid: str, password: str) -> dict[str, str]:
        """``same``: ``all`` access points have it, ``some`` or ``none``.

        ``all`` only when every router answered: after a change that missed one
        router, the same password again is the right thing to enter.
        """
        async with self._read_lock:
            known = self._hashes.get(ssid)
            if known is None or time.monotonic() - known[0] > COMPARE_S:
                before = self.run
                keys, silent = await self._async_read_keys(ssid)
                hashes = frozenset(self._hash(key.value) for key in keys)
                known = (time.monotonic(), hashes, bool(silent))
                if self.run is before:  # else a change began meanwhile
                    self._hashes = {ssid: known}
        _at, hashes, partly = known
        if self._hash(password) not in hashes:
            return {"same": "none"}
        return {"same": "some" if partly or len(hashes) > 1 else "all"}

    # --- start ------------------------------------------------------------------------

    def start(
        self, ssid: str, password: str, skip: Iterable[str], user_id: str | None
    ) -> None:
        """Begin in the background; :meth:`view` shows how it goes.

        ``skip``: routers the administrator leaves out; accepted only for a
        router that did not answer.

        Raises:
            WifiPasswordError: not released, busy, or not a valid request.
        """
        if not self._released():
            raise WifiPasswordError("not_released")
        if self.run is not None and self.run.state == RUNNING:
            raise WifiPasswordError("busy")
        if self._others_at_work():
            raise WifiPasswordError("others_at_work")
        if not shell.valid_password(password):
            raise WifiPasswordError("bad_password")
        if ssid not in {n["ssid"] for n in self.networks()}:
            raise WifiPasswordError("not_found")
        entries = self._entries()
        left_out = set(skip)
        if not left_out <= {e.entry_id for e in entries}:
            raise WifiPasswordError("unknown_router")
        self._unfollow()
        self._hashes = {}
        run = self.run = Run(
            ssid, self._clock(), [RouterItem(e.entry_id, e.title) for e in entries]
        )
        self.hass.async_create_background_task(
            self._async_run(run, password, left_out, Context(user_id=user_id)),
            f"{DOMAIN} Wi-Fi password",
        )

    def _others_at_work(self) -> bool:
        """A router update or the automatic channel choice is writing."""
        from .firmware_engine import DATA_KEY as FIRMWARE_KEY
        from .replace_engine import replace_running
        from .wifi_tune_engine import async_get_auto_channel

        update = getattr(self.hass.data.get(FIRMWARE_KEY), "run", None)
        tuning = async_get_auto_channel(self.hass)
        return (
            getattr(update, "state", None) == "running"
            or replace_running(self.hass)
            or bool(tuning is not None and tuning.running)
        )

    async def async_dismiss(self) -> None:
        """Forget the result once it was read."""
        if self.run is not None and self.run.state == RUNNING:
            raise WifiPasswordError("busy")
        self._unfollow()
        self.run = None
        await self._async_save()

    # --- the run -----------------------------------------------------------------------

    async def _async_run(
        self, run: Run, password: str, skip: set[str], context: Context
    ) -> None:
        state = FAILED
        try:
            await self._async_save()
            state = await self._async_change(run, password, skip, context)
        except _StopRun as err:
            run.reason = err.reason
        except HomeAssistantError:  # Self-Healing works on one of the routers
            run.reason = "repair_running"
        except Exception as err:  # noqa: BLE001 - by type only, never the text
            _LOGGER.warning("Password change failed (%s)", type(err).__name__)
            run.reason = "internal"
            # Changed ones go back by themselves; a saved one does not.
            if run.phase not in (CHECKING, PREPARING):
                state = MIXED if run.phase == SAVING else REVERTED
        await self._async_finish(run, state)
        self._follow()

    async def _async_finish(self, run: Run, state: str) -> None:
        run.state, run.finished_at = state, self._clock()
        await self._async_save()
        self._notify(run)

    async def _async_phase(self, run: Run, phase: str) -> None:
        run.phase = phase
        await self._async_save()

    async def _async_change(
        self, run: Run, password: str, skip: set[str], context: Context
    ) -> str:
        """All phases; the final state. ``_StopRun``: nothing was changed."""
        plan = await self._async_check(run, skip)
        async with contextlib.AsyncExitStack() as stack:
            outcomes = [
                await stack.enter_async_context(
                    async_manual_action(
                        self.hass,
                        entry_id,
                        ManualAction.WIFI_PASSWORD,
                        TARGET_WIFI,
                        context,
                    )
                )
                for entry_id in plan
            ]
            for entry_id, outcome in zip(plan, outcomes, strict=True):
                # The old password is not kept, so there is no way back.
                outcome.note(
                    Change(
                        kind="wifi.password",
                        ref=run.ssid,
                        name=run.ssid,
                        final=True,
                    )
                )
            state = FAILED
            try:
                state = await self._async_locked(run, plan, password)
            finally:
                # Per router: in a mixed end some have the new password.
                for entry_id, outcome in zip(plan, outcomes, strict=True):
                    outcome.report(run.item(entry_id).state == SAVED)
        return state

    async def _async_check(
        self, run: Run, skip: set[str]
    ) -> dict[str, tuple[str, ...]]:
        """Phase 1: router -> sections. Changes nothing."""
        configs: dict[str, Mapping[str, Any]] = {}

        async def one(item: RouterItem) -> None:
            try:
                reply = await self._async_ask(item.entry_id, shell.probe_command())
                if reply.error or not reply.ok:
                    raise _StopRun(reply.error or "no_answer")
                if reply.state == shell.STATE_APPLIED:
                    raise _StopRun("busy")
                api = self._api(item.entry_id)
                async with asyncio.timeout(30):
                    configs[item.entry_id] = await api.async_read_wireless_secrets()
            except _StopRun as err:
                item.state, item.reason = ERROR, err.reason
            except Exception as err:  # noqa: BLE001 - type only
                _LOGGER.debug("Wireless config not read (%s)", type(err).__name__)
                item.state, item.reason = ERROR, "no_answer"

        await asyncio.gather(*(one(item) for item in run.routers))
        for item in run.routers:
            if item.entry_id in skip and item.reason in ("no_answer", "not_loaded"):
                item.state = SKIPPED
        if any(item.state == ERROR for item in run.routers):
            raise _StopRun("router_check")
        plan = plan_change(configs, run.ssid)
        if plan.block is not None:
            if plan.block_entry is not None:
                item = run.item(plan.block_entry)
                item.state, item.reason = ERROR, plan.block
            raise _StopRun(plan.block)
        run.same_elsewhere = list(plan.same_elsewhere)
        for item in run.routers:
            if item.state != SKIPPED:
                item.state = READY if item.entry_id in plan.sections else WITHOUT
        return dict(plan.sections)

    async def _async_locked(
        self, run: Run, plan: dict[str, tuple[str, ...]], password: str
    ) -> str:
        """Phases 2 to 5, with the repair lock of every router held."""
        await self._async_phase(run, PREPARING)
        data = shell.secret_input(run.ssid, password)
        # router -> access points it looks after from now on
        watched: dict[str, int] = {}

        async def arm(entry_id: str) -> bool:
            reply = await self._async_ask(
                entry_id, shell.arm_command(plan[entry_id]), data
            )
            if reply.error or not reply.ok:
                raise _StopRun(reply.error or "no_answer")
            watched[entry_id] = reply.watched
            return reply.values.get("changes") != "no"

        answers = await self._async_each(run, plan, arm)
        if None in answers.values():
            await self._async_each(run, plan, self._async_cancel, note=False)
            raise _StopRun("router_check")
        if not any(answers.values()):
            await self._async_each(run, plan, self._async_cancel, note=False)
            raise _StopRun("same_password")

        run.devices = self._devices_on(run.ssid)
        await self._async_phase(run, APPLYING)
        began = time.monotonic()
        applied = await self._async_each(run, plan, self._async_apply)
        for entry_id in plan:
            if run.item(entry_id).state != ERROR:
                run.item(entry_id).state = CHANGED
        good = None not in applied.values()
        if good:
            await self._async_phase(run, VERIFYING)
            good = await self._async_verify(run, watched, began)
        if good:
            await self._async_phase(run, SAVING)
            return await self._async_store_all(run, plan, began)
        await self._async_phase(run, GOING_BACK)
        run.reason = run.reason or "not_confirmed"
        await self._async_each(run, plan, self._async_cancel, note=False)
        return await self._async_settle(run, plan, began)

    async def _async_each(
        self,
        run: Run,
        plan: Iterable[str],
        work: Callable[[str], Awaitable[bool]],
        *,
        note: bool = True,
    ) -> dict[str, bool | None]:
        """``work`` on every router at the same time; None: it failed."""

        async def one(entry_id: str) -> bool | None:
            try:
                return await work(entry_id)
            except _StopRun as err:
                if note:
                    item = run.item(entry_id)
                    item.state, item.reason = ERROR, err.reason
                return None

        names = list(plan)
        return dict(
            zip(names, await asyncio.gather(*(one(n) for n in names)), strict=True)
        )

    async def _async_apply(self, entry_id: str) -> bool:
        """Start it. A lost answer is looked up: it may run already."""
        for attempt in range(3):
            if attempt:
                await asyncio.sleep(self.timing.retry)
            with contextlib.suppress(_StopRun):
                reply = await self._async_ask(
                    entry_id, shell.apply_command(self.timing.window)
                )
                if reply.ok:
                    return True
                reply = await self._async_ask(entry_id, shell.status_command())
                if reply.state == shell.STATE_APPLIED:
                    return True
        raise _StopRun("no_answer")

    async def _async_cancel(self, entry_id: str) -> bool:
        return (await self._async_ask(entry_id, shell.cancel_command())).ok

    async def _async_verify(
        self, run: Run, watched: Mapping[str, int], began: float
    ) -> bool:
        """Phase 4: everything answers and sends, twice in a row.

        ``watched`` holds every router that changes, with the number of access
        points it prepared for: an answer about fewer of them proves nothing.
        """
        everyone = [r.entry_id for r in run.routers if r.state != SKIPPED]

        async def look(entry_id: str) -> bool:
            reply = await self._async_ask(entry_id, shell.status_command())
            if entry_id not in watched:
                return reply.ok
            if reply.state != shell.STATE_APPLIED:
                raise _StopRun("not_applied")
            if not reply.on_air or len(reply.radios) != watched[entry_id]:
                raise _StopRun("not_on_air")
            return True

        rounds = 0
        await asyncio.sleep(self.timing.first_look)
        while True:
            answers = await self._async_each(run, everyone, look, note=False)
            rounds = rounds + 1 if all(answers.values()) else 0
            if rounds == 2:
                return True
            if time.monotonic() - began > self.timing.verify:
                for entry_id, answer in answers.items():
                    if not answer:
                        run.item(entry_id).reason = "not_confirmed"
                return False
            await asyncio.sleep(self.timing.poll)

    async def _async_store_all(
        self, run: Run, plan: Iterable[str], began: float
    ) -> str:
        """Phase 5: save on every router, again and again until it is too late."""
        end = began + self.timing.window - self.timing.save_margin

        async def confirm(entry_id: str) -> bool:
            while time.monotonic() < end:
                with contextlib.suppress(_StopRun):
                    reply = await self._async_ask(entry_id, shell.confirm_command())
                    if reply.ok:
                        run.item(entry_id).state = SAVED
                        return True
                    if reply.error:
                        break
                await asyncio.sleep(self.timing.retry)
            return False

        answers = await self._async_each(run, plan, confirm)
        if all(answers.values()):
            await self._async_refresh(run)
            return DONE
        run.reason = "not_saved"
        return await self._async_settle(run, plan, began)

    async def _async_settle(self, run: Run, plan: Iterable[str], began: float) -> str:
        """Wait until every router says where it stands; the final state."""
        end = began + self.timing.window + self.timing.settle
        left = {e for e in plan if run.item(e).state != SAVED}

        async def look(entry_id: str) -> bool:
            state = (await self._async_ask(entry_id, shell.status_command())).state
            item = run.item(entry_id)
            if state == shell.STATE_CONFIRMED:
                item.state = SAVED
            elif state == shell.STATE_REVERT_FAILED:
                item.state, item.reason = UNCLEAR, "revert_failed"
            elif state in (shell.STATE_REVERTED, shell.STATE_NONE):
                item.state = OLD
            else:
                return False
            return True

        while left:
            await asyncio.sleep(self.timing.poll)
            answers = await self._async_each(run, left, look, note=False)
            left -= {e for e, known in answers.items() if known}
            if time.monotonic() > end:
                break
        for entry_id in left:
            # Not one answer until long after the window: it went back by
            # itself, but nobody has seen it.
            item = run.item(entry_id)
            item.state, item.reason = UNCLEAR, "no_answer"
        states = {run.item(e).state for e in plan}
        await self._async_refresh(run)
        if states == {SAVED}:
            return DONE
        return MIXED if SAVED in states or UNCLEAR in states else REVERTED

    async def _async_refresh(self, run: Run) -> None:
        """Poll every router now, so no client list is from before the change."""
        coordinators = [self._coordinator(e) for e in self._entries()]
        await asyncio.gather(
            *(c.async_refresh() for c in coordinators if c is not None),
            return_exceptions=True,
        )

    # --- router ---------------------------------------------------------------------------

    def _api(self, entry_id: str) -> Any:
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.state is not ConfigEntryState.LOADED:
            raise _StopRun("not_loaded")
        return entry.runtime_data.api

    async def _async_ask(
        self, entry_id: str, command: str, data: bytes | None = None
    ) -> shell.Reply:
        if not self._released():
            raise _StopRun("not_released")
        try:
            output = await async_wifi_password_command(
                self._api(entry_id), command, data
            )
        except _StopRun:
            raise
        except OpenWrtAuthError:
            raise _StopRun("login_refused") from None
        except Exception as err:  # noqa: BLE001 - type only
            _LOGGER.debug("Password change: no answer (%s)", type(err).__name__)
            raise _StopRun("no_answer") from None
        reply = shell.parse_output(output)
        if not reply.values:  # no shell of a router, or cut off
            raise _StopRun("no_answer")
        return reply

    def _notify(self, run: Run) -> None:
        from homeassistant.components.persistent_notification import async_create

        german = str(getattr(self.hass.config, "language", "en")).startswith("de")
        title, message = notification_text(run, german)
        try:
            async_create(
                self.hass, message, title=title, notification_id=NOTIFICATION_ID
            )
        except Exception as err:  # noqa: BLE001 - the run is stored anyway
            _LOGGER.debug("Password change: no notification (%s)", type(err).__name__)


_TEXT: Final[Mapping[str, tuple[str, str]]] = {
    DONE: (
        (
            "Das neue WLAN-Passwort gilt auf allen {n} Routern. Welche Geräte noch "
            "fehlen, zeigt das Panel."
        ),
        (
            "The new Wi-Fi password is active on all {n} routers. The panel shows "
            "which devices are still missing."
        ),
    ),
    FAILED: (
        "Das WLAN-Passwort wurde nicht geändert. Der Grund steht im Panel.",
        "The Wi-Fi password was not changed. The panel shows the reason.",
    ),
    REVERTED: (
        (
            "Das neue WLAN-Passwort hat nicht überall geklappt. Auf allen Routern "
            "gilt wieder das alte."
        ),
        (
            "The new Wi-Fi password did not work everywhere. The old one is active "
            "again on all routers."
        ),
    ),
    MIXED: (
        (
            "Das neue WLAN-Passwort gilt noch nicht sicher auf allen Routern. Bitte "
            "im Panel nachsehen und die Änderung wiederholen."
        ),
        (
            "The new Wi-Fi password may not be active on all routers yet. Please "
            "look at the panel and repeat the change."
        ),
    ),
    INTERRUPTED: (
        (
            "Home Assistant wurde beim Ändern des WLAN-Passworts neu gestartet. Es "
            "gilt wieder das alte Passwort."
        ),
        (
            "Home Assistant restarted while the Wi-Fi password was changed. The old "
            "password is active again."
        ),
    ),
}


def notification_text(run: Run, german: bool) -> tuple[str, str]:
    """Title and text at the end of a run; no network name, no password."""
    count = sum(r.state == SAVED for r in run.routers)
    text = _TEXT[run.state][0 if german else 1].format(n=count)
    skipped = [r.title for r in run.routers if r.state == SKIPPED]
    if skipped and run.state == DONE:
        names = ", ".join(skipped)
        text = (
            f"Das neue WLAN-Passwort gilt auf {count} Routern. Noch das alte hat: "
            f"{names}."
            if german
            else f"The new Wi-Fi password is active on {count} routers. Still with "
            f"the old one: {names}."
        )
    return ("WLAN-Passwort" if german else "Wi-Fi password"), text


@callback
def async_get_wifi_password(hass: HomeAssistant) -> WifiPassword | None:
    """The one instance, or None before the setup."""
    found = hass.data.get(DATA_KEY)
    return found if isinstance(found, WifiPassword) else None


@callback
def wifi_password_running(hass: HomeAssistant) -> bool:
    """A change is under way: nobody else saves wireless settings now."""
    engine = async_get_wifi_password(hass)
    return engine is not None and engine.run is not None and engine.run.state == RUNNING


async def async_setup_wifi_password(hass: HomeAssistant) -> None:
    """Create it once per Home Assistant instance."""
    if DATA_KEY in hass.data:
        return
    engine = hass.data[DATA_KEY] = WifiPassword(hass)
    await engine.async_load()
