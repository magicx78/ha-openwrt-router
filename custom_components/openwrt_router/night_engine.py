"""Wi-Fi night rest: the controller (docs/wifi-night-rest.md).

One :class:`NightRest` per Home Assistant instance. It compares, once a
minute and after every poll of a router, what should be with what the last
poll shows, and switches at most one network at a time. Nothing hangs on a
single moment: a night or a morning missed because Home Assistant or a
router was away is caught up as soon as both are back.

Rules:

* **Off by default.** Without an administrator's setting nothing is read or
  written.
* **Switch on only what was switched off here.** Each network is written to
  the store before its router is told to switch off (:class:`Held`), and
  stays there until a poll shows it on again. If the store cannot be
  written, nothing is switched off.
* **By hand wins.** A network that is off when the night begins stays off in
  the morning. One switched on during the night stays on, one switched off
  during the night stays off.
* **Never a link between routers.** Only positively known AP networks, never
  an SSID any router uses as its uplink (``follow_model``,
  ``follow_engine.known_uplinks``), never a network Home Assistant itself or
  one of the routers is connected to.
* **Master router:** followers have their own record here, so the change is
  announced to the follow controller and not passed on a second time.

Writes use the existing ``api.set_wifi_state`` under
``heal_guard.async_manual_action`` (repair lock, audit log).
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from functools import partial
from typing import Any, Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .change_log import (
    KIND_WIFI,
    ORIGIN_NIGHT_REST,
    Change,
    switched,
    wifi_uid,
)
from .const import (
    DOMAIN,
    RADIO_KEY_ENABLED,
    RADIO_KEY_RADIO_OFF,
    RADIO_KEY_UCI_SECTION,
)
from .discovery_model import build_known_fleet, normalize_mac
from .follow_engine import async_get_follow_controller, known_uplinks
from .follow_model import WifiNet, master_bands, networks_of, uplinks_of
from .heal_guard import TARGET_WIFI, ManualAction, async_manual_action
from .issues import async_clear_issue, async_raise_issue
from .night_model import (
    CONFIRM_S,
    OFF_TRIES,
    Held,
    NightConfig,
    backoff,
    config_from,
    held_from,
    night_of,
)
from .pause_engine import local_macs
from .replace_engine import replace_running
from .wifi_pass_engine import wifi_password_running

_LOGGER = logging.getLogger(__name__)

DATA_KEY: Final = f"{DOMAIN}_night_rest"
STORE_KEY: Final = f"{DOMAIN}.night_rest"
STORE_VERSION: Final = 1
ISSUE_STILL_OFF: Final = "night_rest_still_off"

WRITE_TIMEOUT_S: Final = 45.0
# Between two router writes: every write reloads the router's Wi-Fi.
STEP_PAUSE_S: Final = 3.0
# A network that is still off this long after the morning opens the issue.
STILL_OFF_S: Final = 900.0
# A manual switch counts more than a poll that was read before it.
MANUAL_S: Final = 300.0
# A network that vanished from the router's config is given up after this.
GONE_TRIES: Final = 20

BLOCK_UPLINK: Final = "uplink"
BLOCK_HOME_ASSISTANT: Final = "home_assistant"
BLOCK_ROUTER: Final = "router"

type _Key = tuple[str, str]


async def _async_pause(seconds: float) -> None:
    """The pause between two writes (a seam for the tests)."""
    await asyncio.sleep(seconds)


@dataclass
class _Router:
    entry: Any
    api: Any
    coordinator: Any
    remove_listener: Callable[[], None] | None = None

    @property
    def data(self) -> Any:
        """The last poll, None while the router does not answer."""
        if getattr(self.coordinator, "last_update_success", False) is not True:
            return None
        return getattr(self.coordinator, "data", None)


@dataclass(frozen=True)
class _Step:
    """The next router write."""

    held: Held
    enabled: bool


class NightRest:
    """Settings, records and the one worker of the night rest."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        store: Any = None,
        monotonic: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = dt_util.now,
    ) -> None:
        self.hass = hass
        self._store = store or Store(hass, STORE_VERSION, STORE_KEY)
        self._mono = monotonic
        self._now = now
        self.config = NightConfig()
        self.held: dict[_Key, Held] = {}
        self.loaded = False
        self.own_macs: frozenset[str] = frozenset()
        self.own_ip: str | None = None
        # the night running now, and what was decided in it per network
        self.night: date | None = None
        self._seen: set[_Key] = set()
        # a night that is over (the repeated hour of a clock change must not
        # begin it again) and one the user skips
        self._finished: date | None = None
        self.skipped: date | None = None
        self._routers: dict[str, _Router] = {}
        self._apis: dict[str, Any] = {}
        self._titles: dict[str, str] = {}
        self._manual: dict[_Key, tuple[bool, float]] = {}
        # networks off for a whole holiday (vacation_engine.py), and those
        # the user took out of it: switched on meanwhile, or off before
        self.away: frozenset[str] = frozenset()
        self._away_out: set[_Key] = set()
        self._worker: asyncio.Task[None] | None = None
        self._issue: tuple[str, ...] = ()

    # --- life ------------------------------------------------------------------

    async def async_start(self) -> None:
        """Read the store and begin to look once a minute."""
        raw = await self._store.async_load()
        if isinstance(raw, Mapping):
            self.config = config_from(raw.get("config"))
            for item in raw.get("held") or ():
                if (held := held_from(item)) is not None:
                    # a command just before the restart may still be on its way
                    held.off_at = self._mono()
                    self.held[held.key] = held
            self.night = _day(raw.get("night"))
            self._finished = _day(raw.get("finished"))
            self.skipped = _day(raw.get("skipped"))
            self._seen = _keys(raw.get("seen"))
            self._away_out = _keys(raw.get("away_out"))
        from .vacation_engine import vacation_networks

        self.away = vacation_networks(self.hass)
        self.own_macs = await self.hass.async_add_executor_job(local_macs)
        try:
            from homeassistant.components.network import async_get_source_ip

            self.own_ip = await async_get_source_ip(self.hass)
        except Exception as err:  # noqa: BLE001 - the MAC addresses still count
            _LOGGER.debug("Night rest: own address unknown (%s)", type(err).__name__)
        self.loaded = True
        async_track_time_change(self.hass, self._on_minute, second=0)

    @callback
    def _on_minute(self, _now: Any = None) -> None:
        self.check()

    def _stored(self) -> dict[str, Any]:
        return {
            "config": self.config.to_dict(),
            "held": [h.to_dict() for h in self.held.values()],
            "night": _text(self.night),
            "finished": _text(self._finished),
            "skipped": _text(self.skipped),
            "seen": sorted([e, s] for e, s in self._seen),
            "away_out": sorted([e, s] for e, s in self._away_out),
        }

    def _save(self) -> None:
        self._store.async_delay_save(self._stored, 1.0)

    # --- routers -----------------------------------------------------------------

    @callback
    def register(self, entry: Any, api: Any, coordinator: Any) -> None:
        """Add a loaded router; its polls drive the comparison."""
        self.unregister(entry.entry_id)
        router = _Router(entry, api, coordinator)
        router.remove_listener = coordinator.async_add_listener(self.check)
        self._routers[entry.entry_id] = router
        self._apis[entry.entry_id] = api
        self._titles[entry.entry_id] = str(entry.title or entry.entry_id)
        self.check()

    @callback
    def unregister(self, entry_id: str) -> None:
        """Drop an unloaded router; what it is owed stays."""
        router = self._routers.pop(entry_id, None)
        if router is not None and router.remove_listener is not None:
            try:
                router.remove_listener()
            except Exception:  # noqa: BLE001 - a listener HA already dropped
                _LOGGER.debug("Night rest: listener already removed")

    async def async_forget_router(self, entry_id: str) -> None:
        """A router is deleted: give back its networks now, then forget it."""
        api = self._apis.pop(entry_id, None)
        title = self._titles.pop(entry_id, entry_id)
        owed = [h for h in self.held.values() if h.entry_id == entry_id]
        left: list[str] = []
        for held in owed:
            self.held.pop(held.key, None)
            try:
                async with asyncio.timeout(WRITE_TIMEOUT_S):
                    done = api is not None and await api.set_wifi_state(
                        held.section, enabled=True
                    )
            except Exception as err:  # noqa: BLE001 - reported below
                _LOGGER.debug("Night rest: %s", type(err).__name__)
                done = False
            if not done:
                left.append(held.ssid)
        if owed and api is not None and hasattr(api, "async_close"):
            try:
                await api.async_close()
            except Exception:
                _LOGGER.debug("Night rest: close failed", exc_info=True)
        self._seen = {k for k in self._seen if k[0] != entry_id}
        self._away_out = {k for k in self._away_out if k[0] != entry_id}
        self._save()
        self._sync_issue()
        if left:
            self._notify_left(title, left)

    def _notify_left(self, title: str, networks: list[str]) -> None:
        from homeassistant.components.persistent_notification import async_create

        names = ", ".join(sorted(set(networks)))
        german = str(self.hass.config.language).lower().startswith("de")
        async_create(
            self.hass,
            (
                f"Der Router {title} wurde während der WLAN-Nachtruhe entfernt "
                f"und war nicht erreichbar. Diese WLANs sind dort noch "
                f"ausgeschaltet: {names}. Bitte am Router einschalten."
                if german
                else f"The router {title} was removed during the Wi-Fi night "
                f"rest and did not answer. These networks are still off there: "
                f"{names}. Please switch them on at the router."
            ),
            "WLAN-Nachtruhe" if german else "Wi-Fi night rest",
            f"{DOMAIN}_night_rest_{title}",
        )

    # --- what the polls say ----------------------------------------------------------

    def networks(self) -> list[tuple[str, WifiNet]]:
        """Every AP network of every router that answers."""
        return [
            (entry_id, net)
            for entry_id, router in self._routers.items()
            for net in networks_of(router.data)
        ]

    @property
    def router_ids(self) -> list[str]:
        """Every loaded router."""
        return list(self._routers)

    def data_of(self, entry_id: str) -> Any:
        """The last good poll of a router, or None."""
        router = self._routers.get(entry_id)
        return None if router is None else router.data

    def api_of(self, entry_id: str) -> Any:
        """The router's api, also after its entry was unloaded."""
        return self._apis.get(entry_id)

    def title_of(self, entry_id: str) -> str:
        """The router's name, also while it has not answered since the start."""
        if (title := self._titles.get(entry_id)) is None:
            for entry in self.hass.config_entries.async_entries(DOMAIN):
                if entry.entry_id == entry_id:
                    title = entry.title
        return str(title or entry_id)

    def blocked(self) -> dict[str, str]:
        """SSID -> why the night rest never switches it."""
        out: dict[str, str] = {}
        fleet = build_known_fleet(self.hass.config_entries.async_entries(DOMAIN)).macs
        for entry_id in self._routers:
            for client in getattr(self.data_of(entry_id), "clients", None) or ():
                ssid = client.get("ssid")
                if not isinstance(ssid, str) or not ssid:
                    continue
                mac = normalize_mac(client.get("mac"))
                if mac in self.own_macs or (
                    self.own_ip and client.get("ip") == self.own_ip
                ):
                    out[ssid] = BLOCK_HOME_ASSISTANT
                elif mac in fleet:
                    out.setdefault(ssid, BLOCK_ROUTER)
        uplinks = known_uplinks(self.hass)
        for entry_id in self._routers:
            uplinks |= uplinks_of(self.data_of(entry_id))
        out.update(dict.fromkeys(uplinks, BLOCK_UPLINK))
        return out

    def _state(self, held: Held) -> bool | None:
        """On, off or None (the router does not answer).

        A router that answers without the network counts as off: netifd need
        not list a disabled network.
        """
        data = self.data_of(held.entry_id)
        if data is None:
            return None
        nets = networks_of(data)
        for net in nets:
            if net.uci_section == held.section:
                return self._with_manual(held.entry_id, net)
        return False

    def _with_manual(self, entry_id: str, net: WifiNet) -> bool:
        key = (entry_id, net.uci_section)
        manual = self._manual.get(key)
        if manual is None:
            return net.enabled
        state, at = manual
        if net.enabled == state or self._mono() - at > MANUAL_S:
            del self._manual[key]
            return net.enabled
        return state

    # --- the comparison ----------------------------------------------------------------

    def _turn_night(self) -> None:
        """Begin or end the night; no router call."""
        clock = night_of(self.config, self._now())
        if clock is None and self.night is not None:
            self._finished = self.night
        night = None if clock in (self.skipped, self._finished) else clock
        if night == self.night:
            return
        self.night = night
        self._seen = set()
        for held in self.held.values():
            held.tries, held.not_before, held.wake_since = 0, 0.0, None
            if night is not None:
                # still off from the night before: nothing to do again
                self._seen.add(held.key)
        self._save()

    def _rests_away(self, key: _Key, ssid: str) -> bool:
        return ssid in self.away and key not in self._away_out

    def _rests(self, key: _Key, ssid: str) -> bool:
        """Off now: for the night, or as long as the holiday lasts."""
        return self._rests_away(key, ssid) or (
            self.night is not None and ssid in self.config.networks
        )

    def _decided(self, key: _Key, ssid: str) -> None:
        """The user's hand counts more, for this night and this holiday."""
        if self.night is not None:
            self._seen.add(key)
        if ssid in self.away:
            self._away_out.add(key)

    def _next_step(self) -> _Step | None:
        """Bring the records up to date; the next write that is due."""
        self._turn_night()
        now = self._mono()
        changed = False
        step: _Step | None = None
        for held in list(self.held.values()):
            rest = self._rests(held.key, held.ssid)
            state = self._state(held)
            if rest:
                held.wake_since = None
                if held.woken and state is not None:
                    # rest again right after switching on: this module's own
                    # command is no hand of the user
                    if state is False and now < held.not_before:
                        continue  # a poll read before that command
                    held.woken = held.off = False
                    held.tries, held.not_before = 0, 0.0
                if state is False and not held.off:
                    held.off = changed = True
                    held.tries = 0
                elif state is True and held.off:
                    del self.held[held.key]  # switched on by somebody
                    self._decided(held.key, held.ssid)
                    changed = True
                elif state is True and held.tries < OFF_TRIES:
                    if step is None and now >= held.not_before:
                        step = _Step(held, False)
                continue
            if held.wake_since is None:
                held.wake_since = now
                held.tries, held.not_before = 0, 0.0
            if state is True and held.proves_on(now):
                del self.held[held.key]
                changed = True
            elif state is True:
                # the poll may be older than the command to switch off
                if step is None and now >= held.not_before:
                    step = _Step(held, True)
            elif state is False:
                if held.tries >= GONE_TRIES and not self._listed(held):
                    _LOGGER.warning(
                        "Night rest: a network of %s no longer exists there",
                        self.title_of(held.entry_id),
                    )
                    del self.held[held.key]
                    changed = True
                elif step is None and now >= held.not_before:
                    step = _Step(held, True)
        if self.night is not None or self.away:
            new, touched = self._new_to_rest()
            changed |= touched
            if step is None and new is not None:
                step = _Step(new, False)
        if changed:
            self._save()
        self._sync_issue()
        return step

    def _listed(self, held: Held) -> bool:
        return any(
            net.uci_section == held.section
            for net in networks_of(self.data_of(held.entry_id))
        )

    def _new_to_rest(self) -> tuple[Held | None, bool]:
        """The next network this night or holiday has not decided on yet."""
        follow = async_get_follow_controller(self.hass)
        blocked: dict[str, str] | None = None
        touched = False
        for entry_id, net in self.networks():
            key = (entry_id, net.uci_section)
            tonight = (
                self.night is not None
                and net.ssid in self.config.networks
                and key not in self._seen
            )
            if (
                not (tonight or self._rests_away(key, net.ssid))
                or not net.switchable
                or key in self.held
            ):
                continue
            if follow is not None and follow.owes(entry_id, net.ssid):
                continue  # a change of the master is on its way: wait for it
            if not self._with_manual(entry_id, net):
                # off by hand: stays off in the morning and after the holiday
                self._decided(key, net.ssid)
                touched = True
                continue
            if blocked is None:
                blocked = self.blocked()
            if net.ssid in blocked:
                continue
            return Held(entry_id, net.uci_section, net.ssid, net.band), touched
        return None, touched

    @callback
    def check(self) -> None:
        """Compare and start the worker when there is something to switch."""
        if not self.loaded or (self._worker is not None and not self._worker.done()):
            return
        if not (self.config.enabled or self.held or self.night or self.away):
            return
        if wifi_password_running(self.hass) or replace_running(self.hass):
            return  # the next minute looks again
        try:
            step = self._next_step()
        except Exception:  # a bug here never breaks a poll
            _LOGGER.warning("Night rest: the check failed", exc_info=True)
            return
        if step is not None:
            self._worker = self.hass.async_create_background_task(
                self._async_work(), f"{DOMAIN} night rest", eager_start=False
            )

    async def _async_work(self) -> None:
        """One write after the other, each decided right before it."""
        try:
            while (step := self._next_step()) is not None:
                if not await self._async_switch(step):
                    return
                await _async_pause(STEP_PAUSE_S)
                if wifi_password_running(self.hass) or replace_running(self.hass):
                    return
        except Exception:  # the next minute tries again
            _LOGGER.warning("Night rest: a run failed", exc_info=True)

    async def _async_switch(self, step: _Step) -> bool:
        """Switch one network; False ends this run (the store failed)."""
        held, enabled = step.held, step.enabled
        router = self._routers.get(held.entry_id)
        if router is None:
            return True
        if held.key not in self.held:
            # the record first: a crash after the write must not lose it
            self.held[held.key] = held
            self._seen.add(held.key)
            try:
                await self._store.async_save(self._stored())
            except Exception as err:  # noqa: BLE001 - then nothing goes off
                _LOGGER.warning(
                    "Night rest: not saved (%s), nothing is switched off",
                    type(err).__name__,
                )
                self.held.pop(held.key, None)
                self._seen.discard(held.key)
                return False
            # saving took a moment: decide again on what is true now
            if self._state(held) is not True or not self._rests(held.key, held.ssid):
                return True
        follow = async_get_follow_controller(self.hass)
        if follow is not None:
            follow.note_change(held.entry_id, held.ssid, held.band, enabled)
        held.tries += 1
        held.not_before = self._mono() + backoff(held.tries)
        if not enabled:
            held.off_at = self._mono()  # before the call: it can fail half-way
        done = await self._async_write(router, held, enabled)
        if done:
            held.woken = enabled
            held.not_before = self._mono() + max(CONFIRM_S, backoff(held.tries))
            _LOGGER.info(
                "Night rest: a network of %s switched %s",
                self.title_of(held.entry_id),
                "on" if enabled else "off",
            )
            # A router that was unloaded meanwhile has nobody to read for.
            if self._routers.get(held.entry_id) is router:
                try:
                    await router.coordinator.async_request_refresh()
                except Exception:
                    _LOGGER.debug("Night rest: refresh failed", exc_info=True)
        else:
            held.not_before = self._mono() + backoff(held.tries)
            if follow is not None:
                follow.note_change(held.entry_id, held.ssid, held.band, not enabled)
            _LOGGER.warning(
                "Night rest: %s did not switch a network %s (try %d)",
                self.title_of(held.entry_id),
                "on" if enabled else "off",
                held.tries,
            )
        return True

    async def _async_write(self, router: _Router, held: Held, on: bool) -> bool:
        action = ManualAction.WIFI_ENABLE if on else ManualAction.WIFI_DISABLE
        try:
            async with async_manual_action(
                self.hass, router.entry.entry_id, action, TARGET_WIFI, None
            ) as outcome:
                outcome.note(self._change(held, on))
                async with asyncio.timeout(WRITE_TIMEOUT_S):
                    done = await router.api.set_wifi_state(held.section, enabled=on)
                outcome.report(done)
        except HomeAssistantError:
            return False  # a repair works on the router, or the call failed
        except Exception as err:  # noqa: BLE001 - tried again later
            _LOGGER.debug("Night rest: write failed (%s)", type(err).__name__)
            return False
        return bool(done)

    def _change(self, held: Held, on: bool) -> Change:
        """For the list of changes: one row per network and night."""
        return switched(
            KIND_WIFI,
            wifi_uid(held.entry_id, held.section),
            held.ssid,
            on,
            detail={"band": held.band},
            origin=ORIGIN_NIGHT_REST,
            group=f"night_rest {self._now().date()} {on}",
        )

    # --- the user ------------------------------------------------------------------------

    @callback
    def after_manual_switch(
        self, entry_id: str, section: str, ssid: str, band: str, enabled: bool
    ) -> None:
        """A Wi-Fi switch wrote with success: from now on that counts."""
        if not self.config.enabled and not self.held and not self.away:
            return
        keys = [(entry_id, section)]
        self._manual[keys[0]] = (enabled, self._mono())
        follow = async_get_follow_controller(self.hass)
        if not enabled and follow is not None:
            # off at the master means off at its followers, in the morning too
            followers = follow.followers_of(entry_id, ssid)
            bands = master_bands(networks_of(self.data_of(entry_id)), ssid) | {band}
            keys += [
                h.key
                for h in self.held.values()
                if h.entry_id in followers
                and h.ssid == ssid
                and (h.band == band or h.band not in bands)
            ]
        for key in keys:
            self.held.pop(key, None)
            self._decided(key, ssid)
        self._save()

    @callback
    def set_config(self, config: NightConfig) -> None:
        """New settings; they count at once, also in the middle of a night."""
        self.config = config
        self._finished = None
        self.skipped = None
        # networks added now are decided on like at the start of a night
        self.night = None
        self._save()
        self.check()

    @callback
    def set_skipped(self, skip: bool) -> None:
        """Leave the running night out, or take that back."""
        clock = night_of(self.config, self._now())
        self.skipped = clock if skip else None
        self._save()
        self.check()

    @callback
    def set_away(self, networks: frozenset[str]) -> None:
        """A holiday begins with these networks off, or ends (none)."""
        self.away = networks
        self._away_out = set()
        for held in self.held.values():
            held.tries, held.not_before = 0, 0.0
        self._save()
        self.check()

    # --- for others ------------------------------------------------------------------------

    @property
    def is_night(self) -> bool:
        """The clock says night, skipped or not."""
        clock = night_of(self.config, self._now())
        return clock is not None and clock != self._finished

    @property
    def waking(self) -> list[Held]:
        """Networks that should be on again and are not."""
        return [h for h in self.held.values() if h.wake_since is not None]

    def dark_radio(self) -> bool:
        """A radio sends nothing only because of the night rest."""
        for held in self.held.values():
            data = self.data_of(held.entry_id)
            radios = getattr(data, "wifi_radios", None) or ()
            if any(
                r.get(RADIO_KEY_UCI_SECTION) == held.section
                and r.get(RADIO_KEY_RADIO_OFF)
                for r in radios
            ):
                continue  # its radio is off on the router: not the night rest
            if not any(
                r.get(RADIO_KEY_ENABLED) and r.get("band") == held.band for r in radios
            ):
                return True
        return False

    def is_late(self, held: Held) -> bool:
        """Still off long after it should be on again."""
        since = held.wake_since
        return since is not None and self._mono() - since >= STILL_OFF_S

    def _sync_issue(self) -> None:
        late = tuple(
            sorted(
                {
                    f"{h.ssid} ({self.title_of(h.entry_id)})"
                    for h in self.waking
                    if self.is_late(h)
                }
            )
        )
        if late == self._issue:
            return
        self._issue = late
        if not late:
            async_clear_issue(self.hass, ISSUE_STILL_OFF)
            return
        async_raise_issue(
            self.hass,
            ISSUE_STILL_OFF,
            ISSUE_STILL_OFF,
            ir.IssueSeverity.WARNING,
            {"networks": ", ".join(late)},
        )


def _keys(raw: Any) -> set[_Key]:
    return {
        (k[0], k[1])
        for k in raw or ()
        if isinstance(k, list) and len(k) == 2 and all(isinstance(x, str) for x in k)
    }


def _day(value: Any) -> date | None:
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _text(value: date | None) -> str | None:
    return None if value is None else value.isoformat()


# --- module surface ---------------------------------------------------------------------


@callback
def async_get_night_rest(hass: HomeAssistant | None) -> NightRest | None:
    """The controller once its store is read, else None."""
    data = getattr(hass, "data", None)
    engine = data.get(DATA_KEY) if isinstance(data, dict) else None
    return engine if isinstance(engine, NightRest) and engine.loaded else None


async def async_setup_night_rest(hass: HomeAssistant) -> None:
    """Create the controller and its routes once per instance."""
    if DATA_KEY in hass.data:
        return
    engine = hass.data[DATA_KEY] = NightRest(hass)
    await engine.async_start()
    from .night_views import async_register_night_views

    async_register_night_views(hass)


@callback
def async_setup_night_router(hass: HomeAssistant, entry: Any) -> None:
    """Register a loaded router entry (wrapper in ``__init__.py``)."""
    engine = async_get_night_rest(hass)
    runtime = getattr(entry, "runtime_data", None)
    api = getattr(runtime, "api", None)
    coordinator = getattr(runtime, "coordinator", None)
    if engine is None or api is None or coordinator is None:
        return
    engine.register(entry, api, coordinator)
    entry.async_on_unload(partial(engine.unregister, entry.entry_id))


@callback
def async_night_after_switch(
    hass: HomeAssistant | None,
    entry_id: str,
    section: str,
    ssid: str,
    band: str,
    enabled: bool,
) -> None:
    """Hook of the Wi-Fi switch after a successful write; never raises."""
    engine = async_get_night_rest(hass)
    if engine is None:
        return
    try:
        engine.after_manual_switch(entry_id, section, ssid, band, enabled)
    except Exception:  # the switch must never fail here
        _LOGGER.warning("Night rest: a manual switch was not noted", exc_info=True)


@callback
def night_rest_dark(hass: HomeAssistant) -> bool:
    """True while the night rest silences a radio (automatic channel choice)."""
    engine = async_get_night_rest(hass)
    return engine is not None and engine.dark_radio()
