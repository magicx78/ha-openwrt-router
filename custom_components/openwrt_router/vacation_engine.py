"""Holiday mode, Home Assistant side (docs/vacation-mode.md).

One controller per Home Assistant instance. While a holiday runs

* the chosen Wi-Fi networks stay off. The night rest does that
  (``NightRest.set_away``): it keeps the record of every network it switched
  off and brings it back, also after a restart or a power cut;
* the chosen port forwards are closed. Each is written to the store before
  the router is told, and forgotten only once the router says it is open;
* the automatic channel choice waits and the weekly notification is silent;
* only what matters is sent to the chosen phones.

The store is written before anything is switched. If it cannot be read, the
holiday is over and everything known comes back: off is never the fallback.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from .const import DOMAIN, EVENT_NEW_DEVICE
from .issues import async_clear_issue, async_raise_issue
from .night_model import backoff
from .vacation_model import (
    DAY_S,
    INTERNET_DOWN_S,
    MAX_NEWS,
    NEW_DEVICES_PER_DAY,
    NEWS_ALL_BACK,
    NEWS_ALL_DOWN,
    NEWS_ENDED,
    NEWS_INTERNET,
    NEWS_NEW_DEVICE,
    NEWS_PORT_GONE,
    NEWS_ROUTER_BACK,
    NEWS_ROUTER_DOWN,
    NEWS_SECURITY,
    NEWS_TEST,
    ROUTER_DOWN_S,
    SEND_FOR_S,
    News,
    PortRef,
    VacationConfig,
    config_from,
    message,
    minutes,
    news_from,
    number,
    one_per_phone,
    port_block,
    port_from,
    summary,
)

_LOGGER = logging.getLogger(__name__)

DATA_KEY: Final = f"{DOMAIN}_vacation"
STORE_KEY: Final = f"{DOMAIN}.vacation"
STORE_VERSION: Final = 1
SIGNAL_VACATION: Final = f"{DOMAIN}_vacation_changed"
ISSUE_PORTS_CLOSED: Final = "vacation_ports_closed"
NOTIFICATION_ID: Final = f"{DOMAIN}_vacation"

SWITCH_TIMEOUT_S: Final = 120.0
SEND_TIMEOUT_S: Final = 30.0
CLOSE_TRIES: Final = 5
STILL_CLOSED_S: Final = 900.0
_ALL: Final = "*"


@dataclass
class HeldPort:
    """A port forward this module closed and owes the opening."""

    ref: PortRef
    closed: bool = False
    # not stored: tries begin again after a restart
    tries: int = 0
    not_before: float = 0.0
    open_since: float | None = None

    @property
    def key(self) -> tuple[str, str]:
        """Router entry and port forward."""
        return self.ref.entry_id, self.ref.key


class Vacation:
    """The choice, the running holiday and its one worker."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        store: Any = None,
        monotonic: Callable[[], float] = time.monotonic,
        now: Callable[[], float] = time.time,
    ) -> None:
        self.hass = hass
        self._store = store or Store(hass, STORE_VERSION, STORE_KEY)
        self._mono = monotonic
        self._now = now
        self.loaded = False
        self.config: VacationConfig | None = None
        self.since: float | None = None  # None: no holiday
        self.until: float | None = None
        self.held: dict[tuple[str, str], HeldPort] = {}
        self._ports_out: set[tuple[str, str]] = set()
        self.news: list[News] = []
        self.last: dict[str, Any] | None = None
        # told already: routers that do not answer, hints, internet outages
        self._down: dict[str, float] = {}
        self._hints: set[str] = set()
        self._internet_told: float = 0.0
        self._send_tries = 0
        self._send_after = 0.0
        self._worker: asyncio.Task[None] | None = None
        self._sender: asyncio.Task[None] | None = None
        self._issue: tuple[str, ...] = ()

    # --- life ------------------------------------------------------------------

    @property
    def active(self) -> bool:
        """A holiday runs."""
        return self.since is not None

    async def async_start(self) -> None:
        """Read the store and look once a minute."""
        raw = await self._store.async_load()
        if isinstance(raw, Mapping):
            self.config = config_from(raw.get("config"))
            self.since = number(raw.get("since"))
            self.until = number(raw.get("until"))
            for item in raw.get("held") or ():
                if (ref := port_from(item)) is not None:
                    held = HeldPort(ref, item.get("closed") is True)
                    self.held[held.key] = held
            for item in raw.get("ports_out") or ():
                if (ref := port_from(item)) is not None:
                    self._ports_out.add((ref.entry_id, ref.key))
            self.news = [n for i in raw.get("news") or () if (n := news_from(i))]
            last = raw.get("last")
            self.last = dict(last) if isinstance(last, Mapping) else None
            down = raw.get("down")
            if isinstance(down, Mapping):
                self._down = {
                    str(k): at for k, v in down.items() if (at := number(v)) is not None
                }
            self._hints = {h for h in raw.get("hints") or () if isinstance(h, str)}
            self._internet_told = number(raw.get("internet_told")) or 0.0
            if self.config is None:
                self.since = None
        self.loaded = True
        self.hass.bus.async_listen(EVENT_NEW_DEVICE, self._on_new_device)
        async_track_time_change(self.hass, self._on_minute, second=30)

    def _stored(self) -> dict[str, Any]:
        return {
            "config": None if self.config is None else self.config.to_dict(),
            "since": self.since,
            "until": self.until,
            "held": [
                {**h.ref.to_dict(), "closed": h.closed} for h in self.held.values()
            ],
            "ports_out": [
                {"entry_id": e, "key": k} for e, k in sorted(self._ports_out)
            ],
            "news": [n.to_dict() for n in self.news],
            "last": self.last,
            "down": dict(self._down),
            "hints": sorted(self._hints),
            "internet_told": self._internet_told,
        }

    def _save(self) -> None:
        self._store.async_delay_save(self._stored, 1.0)

    def _changed(self) -> None:
        async_dispatcher_send(self.hass, SIGNAL_VACATION)

    # --- the user ----------------------------------------------------------------

    async def async_begin(self, config: VacationConfig, until: float | None) -> None:
        """Start a holiday, or change the running one."""
        before = (self.config, self.since, self.until)
        now = self._now()
        new = self.since is None
        self.config, self.until = config, until
        if new:
            self.since = now
        try:
            await self._store.async_save(self._stored())
        except Exception:
            # without the record nothing is switched
            self.config, self.since, self.until = before
            raise
        if new:
            self._ports_out.clear()
            self.news.clear()
            self.last = None
            self._down.clear()
            self._internet_told = now
            self._hints = {i for i, _ in self._bad_hints()}
        for held in self.held.values():
            held.tries, held.not_before = 0, 0.0
        self._save()
        self._set_networks()
        self._changed()
        self.check()

    @callback
    def end(self) -> None:
        """Back home: everything returns to how it was."""
        if self.since is None or self.config is None:
            return
        now = self._now()
        self._look()  # the last minutes count too
        self.last = summary(self.news, self.since, now)
        self._tell(NEWS_ENDED, dict(self.last))
        self.since = self.until = None
        self._ports_out.clear()
        for held in self.held.values():
            held.tries, held.not_before = 0, 0.0
        self._save()
        self._set_networks()
        self._changed()
        self.check()

    @callback
    def dismiss(self) -> None:
        """The look back was read."""
        if self.active:
            return
        self.last = None
        self.news = [n for n in self.news if n.pending]
        self._save()

    def _set_networks(self) -> None:
        from .night_engine import async_get_night_rest

        if (night := async_get_night_rest(self.hass)) is not None:
            night.set_away(self.networks)

    @property
    def networks(self) -> frozenset[str]:
        """The networks that are off for this holiday."""
        if not self.active or self.config is None:
            return frozenset()
        return frozenset(self.config.networks)

    # --- the minute ----------------------------------------------------------------

    @callback
    def _on_minute(self, _now: Any = None) -> None:
        if self.active and self.until is not None and self._now() >= self.until:
            self.end()
            return
        try:
            self._look()
        except Exception:  # the ports must come back, whatever the news say
            _LOGGER.warning("Holiday mode: no news this minute", exc_info=True)
        self.check()

    @callback
    def check(self) -> None:
        """Start the workers that have something to do."""
        if not self.loaded:
            return
        if (self._worker is None or self._worker.done()) and self._next_port():
            self._worker = self.hass.async_create_background_task(
                self._async_ports(), f"{DOMAIN} holiday ports", eager_start=False
            )
        if (
            (self._sender is None or self._sender.done())
            and any(n.pending for n in self.news)
            and self._mono() >= self._send_after
        ):
            self._sender = self.hass.async_create_background_task(
                self._async_send(), f"{DOMAIN} holiday messages", eager_start=False
            )
        self._sync_issue()

    # --- port forwards ---------------------------------------------------------------

    def port_block(self, row: Mapping[str, Any]) -> str | None:
        """Why this port forward has to stay open."""
        from .night_engine import async_get_night_rest

        night = async_get_night_rest(self.hass)
        return port_block(
            row,
            None if night is None else night.own_ip,
            getattr(self.hass.config, "external_url", None),
        )

    def _next_port(self) -> tuple[HeldPort, bool] | None:
        """The next port forward to write, and whether it opens."""
        from .remote_ports import async_get_ports

        now = self._mono()
        wanted = {
            (p.entry_id, p.key): p
            for p in (self.config.ports if self.active and self.config else ())
        }
        for held in list(self.held.values()):
            ports = async_get_ports(self.hass, held.ref.entry_id)
            if held.key in wanted:
                held.open_since = None
                row = ports.rows.get(held.key[1]) if ports and ports.readable else None
                if held.closed and row is not None and row["enabled"]:
                    # opened by somebody meanwhile: that counts
                    del self.held[held.key]
                    self._ports_out.add(held.key)
                    self._save()
                elif not held.closed and ports is not None:
                    if held.tries < CLOSE_TRIES and now >= held.not_before:
                        return held, False
                continue
            if held.open_since is None:
                held.open_since = now
                held.tries, held.not_before = 0, 0.0
            if ports is not None and now >= held.not_before:
                return held, True
        for key, ref in wanted.items():
            if key in self.held or key in self._ports_out:
                continue
            ports = async_get_ports(self.hass, ref.entry_id)
            row = ports.rows.get(ref.key) if ports and ports.readable else None
            if row is None:
                continue
            if not row["enabled"]:
                self._ports_out.add(key)  # closed before: stays closed
                self._save()
            elif self.port_block(row) is None:
                return HeldPort(PortRef(ref.entry_id, ref.key, row["name"])), False
        return None

    async def _async_ports(self) -> None:
        try:
            while (step := self._next_port()) is not None:
                if not await self._async_port(*step):
                    return
        except Exception:  # the next minute tries again
            _LOGGER.warning("Holiday mode: port forwards failed", exc_info=True)
        finally:
            self._sync_issue()

    async def _async_port(self, held: HeldPort, opens: bool) -> bool:
        """One write; False ends this run (the store failed)."""
        from .remote_ports import PortRuleGoneError, async_get_ports

        if held.key not in self.held:
            # the record first: a crash after the write must not lose it
            self.held[held.key] = held
            try:
                await self._store.async_save(self._stored())
            except Exception as err:  # noqa: BLE001 - then nothing is closed
                _LOGGER.warning(
                    "Holiday mode: not saved (%s), no port is closed",
                    type(err).__name__,
                )
                self.held.pop(held.key, None)
                return False
        ports = async_get_ports(self.hass, held.ref.entry_id)
        if ports is None:
            return True
        held.tries += 1
        held.not_before = self._mono() + backoff(held.tries)
        try:
            async with asyncio.timeout(SWITCH_TIMEOUT_S):
                await ports.async_set(held.ref.key, opens, None)
        except PortRuleGoneError:
            self.held.pop(held.key, None)
            if opens:
                self._tell(
                    NEWS_PORT_GONE,
                    {
                        "name": held.ref.name,
                        "router": self.title_of(held.ref.entry_id),
                    },
                )
            else:
                self._ports_out.add(held.key)
        except Exception as err:  # noqa: BLE001 - tried again later
            held.not_before = self._mono() + backoff(held.tries)
            _LOGGER.warning(
                "Holiday mode: a port forward of %s was not %s (%s, try %d)",
                self.title_of(held.ref.entry_id),
                "opened" if opens else "closed",
                type(err).__name__,
                held.tries,
            )
        else:
            if opens:
                self.held.pop(held.key, None)
            else:
                held.closed = True
        self._save()
        return True

    async def async_forget_router(self, entry_id: str, api: Any) -> None:
        """A router is deleted: open its port forwards now, then forget it."""
        from .remote_ports import PortController

        left = []
        for held in [h for h in self.held.values() if h.ref.entry_id == entry_id]:
            self.held.pop(held.key, None)
            try:
                async with asyncio.timeout(SWITCH_TIMEOUT_S):
                    await PortController(self.hass, entry_id, api).async_set(
                        held.ref.key, True, None
                    )
            except Exception as err:  # noqa: BLE001 - reported below
                _LOGGER.debug("Holiday mode: %s", type(err).__name__)
                left.append(held.ref.name)
        self._ports_out = {k for k in self._ports_out if k[0] != entry_id}
        self._down.pop(entry_id, None)
        self._save()
        self._sync_issue()
        if left:
            german = str(self.hass.config.language).lower().startswith("de")
            names = ", ".join(sorted(left))
            self._show(
                "Urlaubsmodus" if german else "Holiday mode",
                (
                    f"Ein Router wurde im Urlaubsmodus entfernt. Diese "
                    f"Portfreigaben sind dort noch geschlossen: {names}."
                    if german
                    else f"A router was removed during holiday mode. These port "
                    f"forwards are still closed there: {names}."
                ),
                f"{NOTIFICATION_ID}_{entry_id}",
            )

    def is_late(self, held: HeldPort) -> bool:
        """Still closed long after the return."""
        since = held.open_since
        return since is not None and self._mono() - since >= STILL_CLOSED_S

    def _sync_issue(self) -> None:
        late = tuple(
            sorted(
                f"{h.ref.name} ({self.title_of(h.ref.entry_id)})"
                for h in self.held.values()
                if self.is_late(h)
            )
        )
        if late == self._issue:
            return
        self._issue = late
        if not late:
            async_clear_issue(self.hass, ISSUE_PORTS_CLOSED)
            return
        async_raise_issue(
            self.hass,
            ISSUE_PORTS_CLOSED,
            ISSUE_PORTS_CLOSED,
            ir.IssueSeverity.WARNING,
            {"ports": ", ".join(late)},
        )

    def title_of(self, entry_id: str) -> str:
        """The router's name."""
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            if entry.entry_id == entry_id:
                return str(entry.title or entry_id)
        return entry_id

    # --- news ----------------------------------------------------------------------

    def _tell(self, kind: str, data: dict[str, Any], *, send: bool = True) -> None:
        targets = self.config.notify if send and self.config is not None else ()
        item = News(self._now(), kind, data, targets)
        self.news.append(item)
        del self.news[:-MAX_NEWS]
        if send and not targets:
            title, text = self._words(item)
            self._show(title, text, f"{NOTIFICATION_ID}_{kind}")
        self._send_after = 0.0
        self._save()

    def _words(self, item: News) -> tuple[str, str]:
        return message(item, self.hass.config.language, dt_util.get_default_time_zone())

    def _show(self, title: str, text: str, notification_id: str) -> None:
        from homeassistant.components.persistent_notification import async_create

        async_create(self.hass, text, title, notification_id)

    @callback
    def _on_new_device(self, event: Event) -> None:
        if not self.active:
            return
        now, data = self._now(), event.data
        today = sum(
            1 for n in self.news if n.kind == NEWS_NEW_DEVICE and now - n.at < DAY_S
        )
        self._tell(
            NEWS_NEW_DEVICE,
            {
                "device": data.get("hostname") or data.get("vendor"),
                "ssid": data.get("ssid"),
                "router": data.get("router"),
                "private": data.get("random_mac") is True,
            },
            send=today < NEW_DEVICES_PER_DAY,
        )
        self.check()

    def _look(self) -> None:
        """What happened since the last minute; reads memory only."""
        if not self.active:
            return
        self._look_routers()
        self._look_internet()
        for hint, title in self._bad_hints():
            if hint not in self._hints:
                self._hints.add(hint)
                self._tell(NEWS_SECURITY, {"title": title})

    def _look_routers(self) -> None:
        from .fleet import async_get_outage_tracker
        from .night_engine import async_get_night_rest

        view, now = async_get_outage_tracker(self.hass).snapshot(), self._now()
        night = async_get_night_rest(self.hass)
        if view.fleet_since is not None:
            since = view.fleet_since.timestamp()
            if _ALL not in self._down and now - since >= ROUTER_DOWN_S:
                self._down[_ALL] = since
                self._tell(NEWS_ALL_DOWN, {"since": since})
        else:
            for entry_id, outage in view.down.items():
                since = outage.since.timestamp()
                if entry_id in self._down or now - since < ROUTER_DOWN_S:
                    continue
                if _ALL in self._down:
                    continue  # told as "no router answers"
                self._down[entry_id] = since
                self._tell(
                    NEWS_ROUTER_DOWN,
                    {"router": self.title_of(entry_id), "since": since},
                )
        for entry_id, since in list(self._down.items()):
            # after a restart nobody is "down" yet: only an answer counts
            asked = list(night.router_ids) if night is not None else []
            if entry_id != _ALL:
                asked = [r for r in asked if r == entry_id and r not in view.down]
            if night is None or all(night.data_of(r) is None for r in asked):
                continue
            del self._down[entry_id]
            told: dict[str, Any] = {"minutes": minutes(now - since)}
            if entry_id == _ALL:
                self._tell(NEWS_ALL_BACK, told)
            else:
                self._tell(
                    NEWS_ROUTER_BACK, {"router": self.title_of(entry_id), **told}
                )

    def _internet(self) -> Mapping[str, Any] | None:
        from .internet_log_engine import async_get_internet_log

        log = async_get_internet_log(self.hass)
        if log is None:
            return None
        now = self._now()
        return log.report(self.since if self.since is not None else now - 60, now)

    def _look_internet(self) -> None:
        report = self._internet()
        for outage in (report or {}).get("outages", ()):
            end = outage["end"]
            if end is None or end <= self._internet_told:
                continue
            self._internet_told = end
            if outage["offline_s"] >= INTERNET_DOWN_S:
                self._tell(
                    NEWS_INTERNET,
                    {
                        "since": outage["start"],
                        "minutes": minutes(outage["offline_s"]),
                    },
                )

    def _bad_hints(self) -> list[tuple[str, str]]:
        """Open serious hints of the Security Center."""
        from .security_center import async_get_security_center

        center = async_get_security_center(self.hass)
        if center is None or not center.enabled:
            return []
        return [
            (str(key), str(inc.get("title") or ""))
            for key, inc in list(center.incidents.items())
            if inc.get("status") == "open" and inc.get("severity") == "critical"
        ]

    # --- sending -------------------------------------------------------------------

    def targets(self) -> list[dict[str, str]]:
        """Where a message can go: phones first."""
        found = [
            {"id": f"service:{name}", "name": name}
            for name in self.hass.services.async_services_for_domain("notify")
            if name not in ("persistent_notification", "send_message", "notify")
        ]
        for state in self.hass.states.async_all("notify"):
            found.append({"id": f"entity:{state.entity_id}", "name": state.name})
        for item in found:
            if item["name"].startswith("mobile_app_"):
                item["name"] = item["name"][11:].replace("_", " ")
                item["phone"] = "yes"
        twins = self._twins()
        for item in found:
            if item["id"] in twins:
                item["phone"] = "yes"
        found.sort(key=lambda t: ("phone" not in t, t["name"].lower(), t["id"]))
        chosen = self.config.notify if self.config is not None else ()
        return one_per_phone(found, twins, chosen)

    def _twins(self) -> dict[str, str]:
        """The app offers a phone twice: entity target -> its service target."""
        entities, devices = er.async_get(self.hass), dr.async_get(self.hass)
        twins: dict[str, str] = {}
        for state in self.hass.states.async_all("notify"):
            entity = entities.async_get(state.entity_id)
            if entity is None or entity.platform != "mobile_app":
                continue
            device = devices.async_get(entity.device_id) if entity.device_id else None
            if device is not None and device.name:
                twins[f"entity:{state.entity_id}"] = (
                    f"service:mobile_app_{slugify(device.name)}"
                )
        return twins

    async def _async_deliver(self, target: str, title: str, text: str) -> None:
        kind, _, name = target.partition(":")
        data: dict[str, Any] = {"title": title, "message": text}
        if kind == "entity":
            data["entity_id"] = name
            name = "send_message"
        async with asyncio.timeout(SEND_TIMEOUT_S):
            await self.hass.services.async_call("notify", name, data, blocking=True)

    async def async_test(self, targets: tuple[str, ...]) -> bool:
        """Send a test; True when every target took it."""
        title, text = self._words(News(self._now(), NEWS_TEST))
        ok = bool(targets)
        for target in targets:
            try:
                await self._async_deliver(target, title, text)
            except Exception as err:  # noqa: BLE001 - the panel says it
                _LOGGER.warning(
                    "Holiday mode: test message failed: %s", type(err).__name__
                )
                ok = False
        return ok

    async def _async_send(self) -> None:
        """Deliver what waits; what fails waits for a later minute."""
        report = self._internet()
        if report is not None and report.get("now") == "offline":
            return  # the phone app would swallow the error
        now, failed = self._now(), False
        for item in list(self.news):
            if not item.pending:
                continue
            if now - item.at > SEND_FOR_S:
                item.pending = ()
                continue
            title, text = self._words(item)
            for target in item.pending:
                try:
                    await self._async_deliver(target, title, text)
                except Exception as err:  # noqa: BLE001 - tried again
                    failed = True
                    _LOGGER.warning(
                        "Holiday mode: message not sent (%s)", type(err).__name__
                    )
                else:
                    item.pending = tuple(t for t in item.pending if t != target)
        self._send_tries = self._send_tries + 1 if failed else 0
        self._send_after = self._mono() + backoff(self._send_tries) if failed else 0.0
        self._save()


# --- module surface ---------------------------------------------------------------------


@callback
def async_get_vacation(hass: HomeAssistant | None) -> Vacation | None:
    """The controller once its store is read, else None."""
    data = getattr(hass, "data", None)
    engine = data.get(DATA_KEY) if isinstance(data, dict) else None
    return engine if isinstance(engine, Vacation) and engine.loaded else None


@callback
def vacation_active(hass: HomeAssistant | None) -> bool:
    """A holiday runs (weekly notification, automatic channel choice)."""
    engine = async_get_vacation(hass)
    return engine is not None and engine.active


@callback
def vacation_networks(hass: HomeAssistant | None) -> frozenset[str]:
    """The networks that are off for a holiday, for the night rest."""
    engine = async_get_vacation(hass)
    return frozenset() if engine is None else engine.networks


async def async_setup_vacation(hass: HomeAssistant) -> None:
    """Create the controller and its routes once, before the night rest."""
    if DATA_KEY in hass.data:
        return
    engine = hass.data[DATA_KEY] = Vacation(hass)
    await engine.async_start()
    from .vacation_views import async_register_vacation_views

    async_register_vacation_views(hass)
