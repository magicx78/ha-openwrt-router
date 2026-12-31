"""Fleet-wide release check: when to ask openwrt.org, and who gets told.

One monitor per Home Assistant run serves all routers. It asks at most once
a day (after a failure every six hours), only while at least one loaded
router has the option on, and keeps the answers in ``.storage`` so that a
restart asks nothing again. An answer older than :data:`MAX_AGE_S` no longer
counts: the routers then read "unknown", never "current".
"""

from __future__ import annotations

import logging
import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DEFAULT_RELEASE_CHECK, DOMAIN, OPTION_RELEASE_CHECK
from .issues import async_clear_issue, async_raise_issue
from .release_api import ReleaseSourceError, async_fetch_devices, async_fetch_index
from .release_check import (
    REASON_SOURCE_UNAVAILABLE,
    STATUS_OUTDATED,
    STATUS_UNKNOWN,
    ReleaseIndex,
    RouterFacts,
    Verdict,
    changelog_url,
    evaluate,
    has_image,
    needed_releases,
    parse_devices,
    parse_index,
)
from .store_guard import async_save_quietly

_LOGGER = logging.getLogger(__name__)

_MONITOR_KEY = f"{DOMAIN}_release_monitor"
_STORE_KEY = f"{DOMAIN}.openwrt_releases"
_STORE_VERSION = 1

INTERVAL_S: Final = 24 * 3600
RETRY_S: Final = 6 * 3600
MAX_AGE_S: Final = 72 * 3600
# Spreads the daily request of many installations.
_JITTER_S: Final = 2 * 3600

ISSUE_OPENWRT_OUTDATED = "openwrt_outdated"
FIRMWARE_SELECTOR_URL: Final = "https://firmware-selector.openwrt.org/"


def release_check_enabled(entry: Any) -> bool:
    """The router's option "check for new OpenWrt releases" (default on)."""
    options = getattr(entry, "options", None) or {}
    return options.get(OPTION_RELEASE_CHECK, DEFAULT_RELEASE_CHECK) is not False


@dataclass(slots=True)
class _DeviceList:
    devices: dict[str, frozenset[str]]
    etag: str | None


@dataclass(frozen=True, slots=True)
class _Behind:
    """A router proven to be behind ``latest``."""

    title: str
    installed: str
    latest: str


class ReleaseMonitor:
    """Asks the source and judges every registered router."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Start empty; the stored answers are read by the first check."""
        self._hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, _STORE_VERSION, _STORE_KEY)
        self._loaded = False
        self._running = False
        self._routers: dict[str, tuple[Any, Any]] = {}
        self._listeners: dict[str, Callable[[], None]] = {}
        self._index: ReleaseIndex | None = None
        self._index_etag: str | None = None
        self._lists: dict[str, _DeviceList] = {}
        self._checked_at: float | None = None
        self._next_at: float = 0.0
        self._issues: dict[str, tuple[str, ...]] = {}
        self._behind: dict[str, _Behind] = {}

    @property
    def checked_at(self) -> datetime | None:
        """When openwrt.org last answered."""
        if self._checked_at is None:
            return None
        return dt_util.utc_from_timestamp(self._checked_at)

    @callback
    def register(self, entry: Any, coordinator: Any) -> Callable[[], None]:
        """Add a router; the returned function is for its unload."""
        self._routers[entry.entry_id] = (entry, coordinator)

        @callback
        def _unregister() -> None:
            self._routers.pop(entry.entry_id, None)
            # A reload must not delete the hint (and with it an "ignore").
            if getattr(entry, "disabled_by", None) is not None:
                self.async_forget(entry.entry_id)

        return _unregister

    @callback
    def subscribe(self, entry_id: str, update: Callable[[], None]) -> None:
        """Call ``update`` after each finished check (one entity per router)."""
        self._listeners[entry_id] = update

    @callback
    def unsubscribe(self, entry_id: str) -> None:
        """Forget the entity of a router."""
        self._listeners.pop(entry_id, None)

    def verdict(self, router_info: Any) -> Verdict:
        """Judge a router from its polled ``router_info``."""
        facts = RouterFacts.from_router_info(router_info)
        if not self._fresh():
            reason = facts.unclear() or REASON_SOURCE_UNAVAILABLE
            return Verdict(STATUS_UNKNOWN, reason)
        return evaluate(
            facts, self._index, {rel: item.devices for rel, item in self._lists.items()}
        )

    def _fresh(self) -> bool:
        if self._checked_at is None:
            return False
        # A clock set back must not keep an old answer alive.
        return 0 <= dt_util.utcnow().timestamp() - self._checked_at <= MAX_AGE_S

    @callback
    def async_poll(self) -> None:
        """Coordinator listener: start a check when one is due; never raises."""
        try:
            self._sync_issues()
            if self._running or not self._facts():
                return
            if self._loaded and not self._due():
                return
            self._running = True
            self._hass.async_create_background_task(
                self._async_run(), f"{DOMAIN} release check"
            )
        except Exception:  # a listener must not break the poll
            _LOGGER.debug("Release check not started", exc_info=True)

    def _due(self) -> bool:
        now = dt_util.utcnow().timestamp()
        # The second test covers a clock that was set back.
        return now >= self._next_at or self._next_at - now > INTERVAL_S + _JITTER_S

    def _enabled(self) -> list[Any]:
        return [
            coordinator.router_info
            for entry, coordinator in self._routers.values()
            if release_check_enabled(entry)
        ]

    def _facts(self) -> list[RouterFacts]:
        """Routers worth a request: option on and a comparable version."""
        facts = [RouterFacts.from_router_info(info) for info in self._enabled()]
        return [item for item in facts if item.unclear() is None]

    async def _async_run(self) -> None:
        try:
            if not self._loaded:
                await self._async_load()
            if self._due():
                await self._async_check()
        except Exception:
            _LOGGER.warning("Release check failed", exc_info=True)
            self._next_at = dt_util.utcnow().timestamp() + RETRY_S
        finally:
            self._running = False
        self._sync_issues()
        for update in list(self._listeners.values()):
            update()

    async def _async_check(self) -> None:
        now = dt_util.utcnow().timestamp()
        self._next_at = now + RETRY_S
        session = async_get_clientsession(self._hass)
        try:
            answer = await async_fetch_index(session, self._index_etag)
            if answer.payload is not None:
                index = parse_index(answer.payload)
                if index is None:
                    raise ReleaseSourceError("unexpected version list")
                self._index, self._index_etag = index, answer.etag
        except ReleaseSourceError as err:
            _LOGGER.debug("openwrt.org gave no version list (%s)", err)
            return
        assert self._index is not None  # an ETag is only kept with an index
        self._checked_at = now
        self._lists = {
            rel: item
            for rel, item in self._lists.items()
            if rel in self._index.maintained
        }
        if await self._async_check_devices(session, self._index):
            self._next_at = now + INTERVAL_S + random.uniform(0, _JITTER_S)
        # Not stored is no failed check: it must not ask openwrt.org earlier.
        await async_save_quietly(self._store, self._dump(), "The OpenWrt release check")

    async def _async_check_devices(self, session: Any, index: ReleaseIndex) -> bool:
        """Load the device lists that are needed; False if one is missing.

        A stored list is only asked for again while a router is missing from
        it: images of a new release can appear with some delay.
        """
        complete = True
        facts = self._facts()
        for release in index.maintained:
            asking = [f for f in facts if release in needed_releases(f, index)]
            known = self._lists.get(release)
            if not asking or (
                known is not None and all(has_image(f, known.devices) for f in asking)
            ):
                continue
            try:
                answer = await async_fetch_devices(
                    session, release, known.etag if known else None
                )
                if answer.payload is None:
                    continue
                devices = parse_devices(answer.payload)
                if devices is None:
                    raise ReleaseSourceError("unexpected device list")
                self._lists[release] = _DeviceList(devices, answer.etag)
            except ReleaseSourceError as err:
                _LOGGER.debug("No device list for %s (%s)", release, err)
                complete = False
        return complete

    def _dump(self) -> dict[str, Any]:
        index = self._index
        return {
            "stable_version": index.stable if index else None,
            "oldstable_version": index.oldstable if index else None,
            "etag": self._index_etag,
            "checked_at": self._checked_at,
            "next_at": self._next_at,
            "devices": {
                release: {
                    "etag": item.etag,
                    "targets": {t: sorted(ids) for t, ids in item.devices.items()},
                }
                for release, item in self._lists.items()
            },
        }

    async def _async_load(self) -> None:
        """Read the stored answers; anything unreadable is asked for again."""
        self._loaded = True
        try:
            data = await self._store.async_load()
            if not data or (index := parse_index(data)) is None:
                return
            lists = {
                release: _DeviceList(
                    {t: frozenset(ids) for t, ids in item["targets"].items()},
                    item["etag"],
                )
                for release, item in data["devices"].items()
            }
            checked_at, next_at = float(data["checked_at"]), float(data["next_at"])
            etag = data["etag"]
        except Exception as err:  # noqa: BLE001 - only a cache
            _LOGGER.debug("Stored releases not readable (%s)", type(err).__name__)
            return
        self._index, self._index_etag, self._lists = index, etag, lists
        self._checked_at, self._next_at = checked_at, next_at

    @callback
    def async_forget(self, entry_id: str) -> None:
        """The router's config entry was removed (or disabled)."""
        self._routers.pop(entry_id, None)
        self._behind.pop(entry_id, None)
        self._sync_issues()

    def _update_behind(self) -> None:
        """Keep the last proven answer per router.

        A hint must not go away without proof: deleting an issue also
        deletes the user's "ignore". So "unknown" (source down, router not
        read yet) keeps the entry as long as the installed version did not
        change, and so does an entry that is only being reloaded.
        """
        for entry_id, (entry, coordinator) in self._routers.items():
            if not release_check_enabled(entry):
                self._behind.pop(entry_id, None)
                continue
            info = coordinator.router_info
            verdict = self.verdict(info)
            installed = RouterFacts.from_router_info(info).version
            if verdict.status == STATUS_OUTDATED and verdict.latest and installed:
                self._behind[entry_id] = _Behind(entry.title, installed, verdict.latest)
                continue
            known = self._behind.get(entry_id)
            if known is None or (
                verdict.status == STATUS_UNKNOWN
                and installed in (None, known.installed)
            ):
                continue
            del self._behind[entry_id]

    @callback
    def _sync_issues(self) -> None:
        """One Repairs hint per new release, naming the routers behind it.

        The release is part of the issue id: ignoring the hint holds until
        the next release.
        """
        self._update_behind()
        wanted: dict[str, list[str]] = {}
        for item in self._behind.values():
            wanted.setdefault(item.latest, []).append(
                f"- {item.title}: {item.installed}"
            )
        for release in self._issues.keys() - wanted.keys():
            async_clear_issue(self._hass, f"{ISSUE_OPENWRT_OUTDATED}_{release}")
            del self._issues[release]
        for release, lines in wanted.items():
            routers = tuple(sorted(lines))
            if self._issues.get(release) == routers:
                continue
            async_raise_issue(
                self._hass,
                f"{ISSUE_OPENWRT_OUTDATED}_{release}",
                ISSUE_OPENWRT_OUTDATED,
                ir.IssueSeverity.WARNING,
                {
                    "release": release,
                    "routers": "\n".join(routers),
                    "url": changelog_url(release) or "https://openwrt.org",
                    "selector": FIRMWARE_SELECTOR_URL,
                },
            )
            self._issues[release] = routers


@callback
def async_get_release_monitor(hass: HomeAssistant) -> ReleaseMonitor:
    """The monitor of this Home Assistant run (created on first use)."""
    monitor = hass.data.get(_MONITOR_KEY)
    if not isinstance(monitor, ReleaseMonitor):
        monitor = ReleaseMonitor(hass)
        hass.data[_MONITOR_KEY] = monitor
    return monitor
