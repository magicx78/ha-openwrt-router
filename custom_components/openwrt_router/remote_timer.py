"""Remote access for a limited time (docs/remote-access.md).

``openwrt_router.open_for`` switches a tunnel or a port forward on and, after
the chosen time, off again. The end is stored before anything is opened, so a
restart of Home Assistant does not forget it: an end that passed meanwhile is
made up for as soon as the switch is there again. Closing is tried until the
router confirms it; after some failures a repair hint says so. The router
itself knows nothing of the time.

A refused write may still have reached the file. An end that comes too early
only closes; one that comes too late leaves something open. A later end is
therefore written in two steps: first next to the end that holds (``asked``,
which a start ignores), and only once that is proven in its place.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Container
from datetime import timedelta
from typing import Any, Final

import voluptuous as vol
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.service import async_register_platform_entity_service
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .store_guard import async_save_or_later, async_save_surely

_LOGGER = logging.getLogger(__name__)

SERVICE_OPEN_FOR: Final = "open_for"
ATTR_DURATION: Final = "duration"
MIN_TIME: Final = timedelta(minutes=1)
MAX_TIME: Final = timedelta(days=7)
STORE_VERSION: Final = 1
STORE_KEY: Final = f"{DOMAIN}.remote_timers"
RETRY_S: Final = (60, 120, 300, 600)
FAILS_FOR_HINT: Final = 3
_DATA_KEY: Final = f"{DOMAIN}_remote_timers"

Close = Callable[[], Awaitable[None]]


def hint_id(uid: str) -> str:
    """Repair hint of a switch that could not be closed."""
    return f"remote_not_closed_{uid}"


class RemoteTimers:
    """The ends of all switches, by unique_id."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Nothing is read yet."""
        self.hass = hass
        self._store: Store[dict[str, dict[str, Any]]] = Store(
            hass, STORE_VERSION, STORE_KEY
        )
        self._until: dict[str, float] = {}
        self._names: dict[str, str] = {}  # for hints, also without the switch
        self._loaded = False
        self._lock = asyncio.Lock()
        self._writing = asyncio.Lock()  # one change of the ends at a time
        self._orders: dict[str, asyncio.Lock] = {}
        self._close: dict[str, Close] = {}
        self._pending: dict[str, Callable[[], None]] = {}
        self._fails: dict[str, int] = {}

    async def _load(self) -> None:
        async with self._lock:
            if self._loaded:
                return
            raw = await self._store.async_load()
            for uid, item in (raw if isinstance(raw, dict) else {}).items():
                until = item.get("until") if isinstance(item, dict) else None
                if isinstance(until, int | float):
                    self._until[uid] = float(until)
                    self._names[uid] = str(item.get("name"))
            self._loaded = True

    def _stored(self) -> dict[str, dict[str, Any]]:
        """What holds, as it is stored."""
        return {uid: self._item(uid, until) for uid, until in self._until.items()}

    def _item(self, uid: str, until: float) -> dict[str, Any]:
        return {"until": until, "name": self._names.get(uid, "")}

    def order(self, uid: str) -> asyncio.Lock:
        """One order for a switch at a time: open for a time, by hand, the end.

        Without it an order could overtake another between its end and its
        command, and something would stay open that has no end any more. It
        is per switch and spans the router's answer; the lock of the store
        (``_writing``) never does.
        """
        lock = self._orders.get(uid)
        if lock is None:
            lock = self._orders[uid] = asyncio.Lock()
        return lock

    def until(self, uid: str) -> float | None:
        """When a switch closes; None: no end."""
        return self._until.get(uid)

    def attached(self, uid: str) -> bool:
        """Whether a switch is there that closes at its end."""
        return uid in self._close

    async def async_attach(self, uid: str, name: str, close: Close) -> None:
        """A switch is there: its end counts from now on."""
        await self._load()
        self._close[uid] = close
        self._names[uid] = name
        self._plan(uid)

    @callback
    def async_detach(self, uid: str) -> None:
        """The switch is gone; its end stays stored."""
        self._close.pop(uid, None)
        self._stop(uid)

    async def async_set_end(self, uid: str, seconds: float) -> bool:
        """Set the end; an end is on disk before this returns.

        NotStoredError: the end is not proven to be on disk (refused, lost
        without a word, or not readable again). The end before still counts,
        here and for the plan to close, and the caller must not open anything.
        A restart then never finds a later end than that one.

        False: a later end holds here, but only the one before is proven to
        be on disk; a restart right now may close at that one. Nothing can
        refuse the later end any more at that point, as the file may hold it.

        The lock is held for the disk only, never for a router.
        """
        await self._load()
        async with self._writing:
            # Nothing in memory changes before the file holds it: no end is
            # shown that a restart would not know, and an end that falls due
            # meanwhile still finds itself.
            until, before = time.time() + seconds, self._until.get(uid)
            later = before is not None and until > before
            item = (
                {**self._item(uid, before), "asked": until}
                if later
                else self._item(uid, until)
            )
            await async_save_surely(
                self._store,
                {**self._stored(), uid: item},
                "The end of a time",
                self._stored,
            )
            # Decided. Both before the second write, so whatever ends this
            # call there leaves an end that closes.
            self._until[uid] = until
            self._fails.pop(uid, None)
            self._plan(uid)
            return not later or await async_save_or_later(
                self._store, self._stored(), "The end of a time", self._stored
            )

    async def async_drop_end(self, uid: str) -> None:
        """No end any more: somebody switched by hand, or it is closed."""
        await self._load()
        self._stop(uid)
        self._fails.pop(uid, None)
        ir.async_delete_issue(self.hass, DOMAIN, hint_id(uid))
        async with self._writing:
            if self._until.pop(uid, None) is not None:
                # Whatever was switched is switched: a disk that refuses must
                # not make an error of it. An end left on disk would only
                # close again; the later try writes what holds then.
                await async_save_or_later(
                    self._store, self._stored(), "The end of a time", self._stored
                )

    async def async_give_up(self, prefix: str, keep: Container[str] = ()) -> None:
        """Switches that are gone for good cannot close: say so, once."""
        await self._load()
        lost = [u for u in self._until if u.startswith(prefix) and u not in keep]
        for uid in lost:
            await self.async_drop_end(uid)
            self._hint(uid, "remote_left_open")

    def _hint(self, uid: str, key: str) -> None:
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            hint_id(uid),
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key=key,
            translation_placeholders={"name": self._names.get(uid, uid)},
        )

    def _stop(self, uid: str) -> None:
        if (stop := self._pending.pop(uid, None)) is not None:
            stop()

    def _plan(self, uid: str, wait: float | None = None) -> None:
        self._stop(uid)
        until = self._until.get(uid)
        if until is None or uid not in self._close:
            return

        async def _due(_now: Any) -> None:
            self._pending.pop(uid, None)
            await self._end(uid, until)

        seconds = max(0.0, until - time.time()) if wait is None else wait
        self._pending[uid] = async_call_later(self.hass, seconds, _due)

    async def _end(self, uid: str, until: float) -> None:
        async with self.order(uid):
            if self._until.get(uid) != until:
                return  # a newer order set another end or took it away
            await self._close_now(uid, until)

    async def _close_now(self, uid: str, until: float) -> None:
        if (close := self._close.get(uid)) is None:
            return
        try:
            await close()
        except Exception as err:  # noqa: BLE001 - tried again
            if self._until.get(uid) != until:
                return  # another end was set meanwhile (a forward came back)
            fails = self._fails[uid] = self._fails.get(uid, 0) + 1
            _LOGGER.warning(
                "Time is over, but %s was not closed (%s); trying again",
                self._names[uid],
                type(err).__name__,
            )
            if fails >= FAILS_FOR_HINT:
                self._hint(uid, "remote_not_closed")
            self._plan(uid, RETRY_S[min(fails, len(RETRY_S)) - 1])
            return
        if self._until.get(uid) == until:
            await self.async_drop_end(uid)


@callback
def async_timers(hass: HomeAssistant) -> RemoteTimers:
    """One for all routers."""
    timers: RemoteTimers | None = hass.data.get(_DATA_KEY)
    if timers is None:
        timers = hass.data[_DATA_KEY] = RemoteTimers(hass)
    return timers


async def _async_open_for(entity: Any, call: ServiceCall) -> None:
    """Only remote access has a time; not Wi-Fi, not services."""
    open_for = getattr(entity, "async_open_for", None)
    if open_for is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="no_time_limit",
            translation_placeholders={ATTR_ENTITY_ID: entity.entity_id},
        )
    await open_for(call.data[ATTR_DURATION].total_seconds())


@callback
def async_register_open_for(hass: HomeAssistant) -> None:
    """Register the action once (from ``async_setup``)."""
    async_register_platform_entity_service(
        hass,
        DOMAIN,
        SERVICE_OPEN_FOR,
        entity_domain="switch",
        schema={
            vol.Required(ATTR_DURATION): vol.All(
                cv.positive_time_period, vol.Range(min=MIN_TIME, max=MAX_TIME)
            )
        },
        func=_async_open_for,
    )
