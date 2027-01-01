"""Internet log, Home Assistant side: one log for all routers.

Observes the polls the coordinators do anyway (``attach_poll_observer``) and
keeps :class:`internet_log.InternetLog` in ``.storage``. No timer and no
router call. One exception to "no network access of its own": when the poll
of a main router fails, that poll tested nothing. Then Home Assistant runs
the same internet test once by itself (``api.async_help_internet``), so that
a silent router is not booked or shown as "no internet" without a
measurement.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime
from functools import partial
from typing import TYPE_CHECKING, Any, Final

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.dt import get_default_time_zone

from .api import async_help_internet
from .const import CONF_HOST, DOMAIN
from .internet_log import InternetLog
from .store_guard import async_save_quietly
from .topology_mesh import (
    _EVIDENCE_NONE,
    _EVIDENCE_STRONG,
    _gateway_evidence,
    remember_polled_gateways,
    restore_gateway,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

    from .coordinator import OpenWrtCoordinator, OpenWrtCoordinatorData

_LOGGER = logging.getLogger(__name__)

STORAGE_KEY: Final = f"{DOMAIN}.internet_log"
_DATA_KEY: Final = f"{DOMAIN}_internet_log"
_LOCK_KEY: Final = f"{DOMAIN}_internet_log_lock"
SAVE_CHANGE_S: Final = 30.0
# How much a crash can cost: that time is then booked as not measured.
SAVE_ALIVE_S: Final = 600.0
DEFAULT_INTERVAL_S: Final = 60.0
# How long Home Assistant's own test counts as "current" (slowest poll is 300 s).
ALONE_VALID_S: Final = 330.0
# No own test within this time.
NO_TEST: Final = object()


def _rate(data: OpenWrtCoordinatorData) -> tuple[float, float]:
    """WAN download rate and the moment its averaging began."""
    traffic = data.wan_traffic or {}
    try:
        sampled = datetime.fromisoformat(traffic["sampled_at"]).timestamp()
        return float(traffic["downstream_bps"]), sampled - traffic["interval_s"]
    except (KeyError, TypeError, ValueError):
        return 0.0, 0.0


def _day(at: float) -> str:
    """The day of Home Assistant's time zone."""
    return datetime.fromtimestamp(at, get_default_time_zone()).date().isoformat()


class InternetLogEngine:
    """The log, its store and the routers that feed it."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.log = InternetLog()
        # Who feeds the log: after a reload the same entry has a new coordinator.
        self._feeds: dict[str, OpenWrtCoordinator] = {}
        self._store: Store[dict[str, Any]] = Store(hass, 1, STORAGE_KEY)
        self._saved_mono = 0.0
        self._unsub_stop: CALLBACK_TYPE | None = None
        # Home Assistant's own test after a failed poll: (when, ms or None).
        self._alone: tuple[float, float | None] | None = None
        self._alone_task: asyncio.Task[None] | None = None
        # The router whose failed poll started it.
        self._alone_for: str | None = None
        # Routers seen as main router in this run.
        self._mains: set[str] = set()

    @property
    def entries(self) -> frozenset[str]:
        """The loaded routers that feed the log."""
        return frozenset(self._feeds)

    @callback
    def attach(self, entry_id: str, coordinator: OpenWrtCoordinator) -> None:
        """This coordinator speaks for the router from now on."""
        self._feeds[entry_id] = coordinator

    @callback
    def detach(self, entry_id: str) -> None:
        """The router was unloaded; its own test would speak for nobody."""
        self._feeds.pop(entry_id, None)
        self._mains.discard(entry_id)
        if self._alone_task is not None and (
            not self._feeds or self._alone_for == entry_id
        ):
            self._alone_task.cancel()
            self._alone_task = None

    async def async_load(self) -> None:
        """Read the store; an unreadable one starts a new log."""
        try:
            raw = await self._store.async_load()
        except Exception as err:  # noqa: BLE001 - a new log beats no log
            _LOGGER.warning(
                "Internet log unreadable (%s), starting a new one", type(err).__name__
            )
            raw = None
        routers = [
            entry.entry_id
            for entry in self.hass.config_entries.async_entries(DOMAIN)
            if entry.disabled_by is None
        ]
        self.log = InternetLog.load(raw, routers)
        self._unsub_stop = self.hass.bus.async_listen_once(
            EVENT_HOMEASSISTANT_STOP, self._on_stop
        )

    @callback
    def _on_stop(self, _event: Event) -> None:
        """Home Assistant writes pending stores last; make sure this is one."""
        self._unsub_stop = None
        self._store.async_delay_save(self.log.dump, 0)

    async def async_flush(self) -> None:
        """Write now (after the last router was unloaded)."""
        if self._unsub_stop is not None:
            self._unsub_stop()
            self._unsub_stop = None
        await async_save_quietly(self._store, self.log.dump(), "The internet log")

    def report(self, since: float, until: float) -> dict[str, Any]:
        """Outages between two moments, see :meth:`InternetLog.report`."""
        report = self.log.report(since, until, dt_util.utcnow().timestamp())
        return {**report, "response": self.log.response(_day(since), _day(until))}

    @callback
    def observe(
        self,
        entry_id: str,
        host: str,
        coordinator: OpenWrtCoordinator,
        data: OpenWrtCoordinatorData | None,
    ) -> None:
        """One finished poll; ``data`` is None when it failed."""
        if self._feeds.get(entry_id) is not coordinator:
            # A poll that ends after the unload: the router no longer feeds
            # the log, and after the last one the store may have a new owner.
            # After a reload the same entry has a new coordinator: the late
            # answer of the old one says nothing about now.
            return
        now = dt_util.utcnow().timestamp()
        if data is None:
            # The log forgets a silent main router once the internet answers
            # without it; it stays a main router for the test all the same.
            if (
                not self.log.gateway_failed(entry_id, now)
                and entry_id not in self._mains
            ):
                return  # a silent access point says nothing about the internet
            # The log forgot it while the internet answered without it. It is
            # silent all the same: a test without an answer is then "router
            # not reachable", not a proven outage.
            self.log.gateway_silent(entry_id, now)
            # The failed poll tested nothing: measure before anything is booked.
            if self._alone_task is None or self._alone_task.done():
                self._alone_for = entry_id
                self._alone_task = self.hass.async_create_background_task(
                    self._async_test_alone(coordinator),
                    "openwrt_router internet test",
                )
            return
        else:
            self._note_gateway(entry_id, host, data, now)
            if not data.ping_checked:
                return  # the first poll does not test the internet
            answered = data.ping_ms is not None
            self.log.note_response(_day(now), data.ping_ms)
        self._book(coordinator, now, answered)

    def _book(
        self, coordinator: OpenWrtCoordinator, now: float, answered: bool
    ) -> None:
        interval = coordinator.update_interval
        seconds = interval.total_seconds() if interval else DEFAULT_INTERVAL_S
        mono = time.monotonic()
        # One lost poll plus its timeouts is no gap yet.
        changed = self.log.sample(now, answered, 2 * seconds + 90, mono)
        if changed or mono - self._saved_mono >= SAVE_ALIVE_S:
            self._saved_mono = mono
            self._store.async_delay_save(self.log.dump, SAVE_CHANGE_S)

    async def _async_test_alone(self, coordinator: OpenWrtCoordinator) -> None:
        """The internet test of a poll that failed, run by Home Assistant itself."""
        try:
            ms = await async_help_internet()
        except Exception:  # a broken test is "not measured"
            _LOGGER.debug("Own internet test failed", exc_info=True)
            self._alone = None  # an older result is no current one
            return
        now = dt_util.utcnow().timestamp()
        self._alone = (now, ms)
        self._book(coordinator, now, ms is not None)

    def current_test(self, now: float) -> Any:
        """Home Assistant's own test, if it is current: ms, None (no answer) or NO_TEST."""
        if self._alone is None or not 0 <= now - self._alone[0] <= ALONE_VALID_S:
            return NO_TEST
        return self._alone[1]

    async def async_settle(self) -> None:
        """Wait for a running own test (unload, tests)."""
        task = self._alone_task
        if task is not None and not task.done():
            await asyncio.wait([task])

    def _note_gateway(
        self, entry_id: str, host: str, data: OpenWrtCoordinatorData, now: float
    ) -> None:
        evidence = _gateway_evidence(data, host)
        if evidence == _EVIDENCE_NONE:
            self.log.forget_gateway(entry_id)
            self._mains.discard(entry_id)
            return
        if evidence != _EVIDENCE_STRONG and entry_id not in self.log.gateways:
            return  # an access point with an unused WAN section
        bps, rate_from = _rate(data)
        self._mains.add(entry_id)
        self.log.gateway_ok(
            entry_id,
            now,
            wan_up=bool(data.wan_connected),
            uptime=data.uptime,
            down_bps=bps,
            rate_from=rate_from,
        )
        if evidence == _EVIDENCE_STRONG:
            remember_polled_gateways(self.hass, entry_id, host, data)
        elif list(self.log.gateways) == [entry_id]:
            restore_gateway(data, host)


@callback
def async_get_internet_log(hass: HomeAssistant) -> InternetLogEngine | None:
    """The running log, or None while no router is loaded."""
    return hass.data.get(_DATA_KEY)


async def async_setup_internet_log(
    hass: HomeAssistant, entry: ConfigEntry, coordinator: OpenWrtCoordinator
) -> None:
    """Let one router feed the log (after its first refresh)."""
    lock: asyncio.Lock = hass.data.setdefault(_LOCK_KEY, asyncio.Lock())
    async with lock:
        engine = async_get_internet_log(hass)
        if engine is None:
            engine = InternetLogEngine(hass)
            await engine.async_load()
            hass.data[_DATA_KEY] = engine
        engine.attach(entry.entry_id, coordinator)
    observer = partial(
        engine.observe, entry.entry_id, entry.data[CONF_HOST], coordinator
    )
    coordinator.attach_poll_observer(observer)
    if coordinator.data is not None:
        observer(coordinator.data)


async def async_unload_internet_log(hass: HomeAssistant, entry_id: str) -> None:
    """Release one router; the last one writes the log and drops it."""
    lock: asyncio.Lock = hass.data.setdefault(_LOCK_KEY, asyncio.Lock())
    async with lock:
        engine = async_get_internet_log(hass)
        if engine is None:
            return
        engine.detach(entry_id)
        if engine.entries:
            engine.log.forget_gateway(entry_id)
            return
        del hass.data[_DATA_KEY]
        await engine.async_flush()
