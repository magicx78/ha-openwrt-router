"""Who connects over WireGuard, as an event (option ``vpn_events``).

Off by default: it asks the router every minute, and Home Assistant's history
then shows who used the VPN when. An event entity per tunnel tells
``connected`` and ``disconnected`` with the name the device has on the router;
never an address or a key.

WireGuard has no log-in. A device counts as connected with a fresh handshake
(vpn_status.CONNECTED_S), and as gone after ten minutes without one, so a phone
that sleeps for a moment is not reported again and again. Who is connected
when Home Assistant starts is not reported.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Mapping
from datetime import timedelta
from typing import Any, ClassVar, Final

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval

from .const import DOMAIN, OPTION_VPN_EVENTS
from .remote_model import RUNNING, tunnels
from .vpn_status import MAX_PEERS, READ_TIMEOUT_S, clock_offset, parse_peer

_LOGGER = logging.getLogger(__name__)

READ_EVERY: Final = timedelta(seconds=60)
GONE_S: Final = 600
CONNECTED: Final = "connected"
DISCONNECTED: Final = "disconnected"


def visits_enabled(options: Any) -> bool:
    """Whether an administrator wants the events for this router."""
    return (options or {}).get(OPTION_VPN_EVENTS) is True


class Visits:
    """The devices of one tunnel. Pure logic, keys stay in memory."""

    def __init__(self) -> None:
        """Nobody is known yet."""
        self._here: dict[str, str | None] | None = None  # key -> name

    def update(
        self, instance: Any, offset: float, now: float
    ) -> list[tuple[str, str | None]]:
        """(event, name of the device) since the last reading."""
        raw = instance.get("peers") if isinstance(instance, Mapping) else None
        if not isinstance(raw, list):
            return []
        first = self._here is None
        here = self._here = self._here or {}
        events: list[tuple[str, str | None]] = []
        seen = set()
        for item in raw[:MAX_PEERS]:
            key = item.get("public_key") if isinstance(item, Mapping) else None
            if not isinstance(key, str) or not key:
                continue
            seen.add(key)
            peer = parse_peer(item, offset, now)
            if peer["connected"]:
                if key not in here and not first:
                    events.append((CONNECTED, peer["name"]))
                here[key] = peer["name"]
            elif (
                key in here
                and peer["connected"] is False
                and (peer["never"] or now - peer["last_handshake"] > GONE_S)
            ):
                events.append((DISCONNECTED, here.pop(key)))
        for key in set(here) - seen:  # taken off the router
            events.append((DISCONNECTED, here.pop(key)))
        return events

    def stopped(self) -> list[tuple[str, str | None]]:
        """The tunnel does not run: nobody is connected."""
        gone = [(DISCONNECTED, name) for name in (self._here or {}).values()]
        if self._here is not None:
            self._here = {}
        return gone


class TunnelEvent(EventEntity):
    """Devices coming and going on one tunnel."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "vpn_connection"
    _attr_icon = "mdi:account-network"
    _attr_event_types: ClassVar[list[str]] = [CONNECTED, DISCONNECTED]

    def __init__(self, entry: Any, name: str) -> None:
        """No router call."""
        self.tunnel = name
        self.visits = Visits()
        self._attr_unique_id = f"{entry.entry_id}_remote_wg_{name}_visits"
        self._attr_translation_placeholders = {"tunnel": name}
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})
        self._attr_available = True

    @callback
    def tell(self, events: list[tuple[str, str | None]]) -> None:
        """One state per event."""
        for kind, name in events:
            self._trigger_event(kind, {"device": name, "tunnel": self.tunnel})
            self.async_write_ha_state()

    @callback
    def set_readable(self, readable: bool) -> None:
        """Whether the router tells who is connected."""
        if self._attr_available is not readable:
            self._attr_available = readable
            self.async_write_ha_state()


@callback
def async_setup_visits(
    hass: HomeAssistant, entry: Any, async_add_entities: AddEntitiesCallback
) -> None:
    """Event entities and the reading once a minute, if wanted."""
    if not visits_enabled(entry.options):
        return
    coordinator = entry.runtime_data.coordinator
    entities: dict[str, TunnelEvent] = {}

    @callback
    def _add() -> None:
        new = [n for n in tunnels(coordinator.data) if n not in entities]
        for name in new:
            entities[name] = TunnelEvent(entry, name)
        if new:
            async_add_entities(entities[name] for name in new)

    reading = asyncio.Lock()

    async def _read(*_: Any) -> None:
        if not entities or coordinator.last_update_success is not True:
            return
        if reading.locked():
            return
        async with reading:
            await _read_once(coordinator, entities)

    _add()
    entry.async_on_unload(coordinator.async_add_listener(_add))
    entry.async_on_unload(async_track_time_interval(hass, _read, READ_EVERY))


async def _read_once(coordinator: Any, entities: Mapping[str, TunnelEvent]) -> None:
    data = coordinator.data
    states = tunnels(data)
    running = []
    for name, entity in entities.items():
        if name not in states:
            continue
        if states[name].state == RUNNING:
            running.append(entity)
        else:
            entity.tell(entity.visits.stopped())
    if not running:
        return
    try:
        async with asyncio.timeout(READ_TIMEOUT_S):
            answer = await coordinator.api.async_read_wireguard()
    except Exception as err:  # noqa: BLE001 - asked again in a minute
        _LOGGER.debug("VPN connections not read (%s)", type(err).__name__)
        answer = None
    offset = clock_offset(
        getattr(data, "localtime", None), getattr(data, "localtime_at", None)
    )
    for entity in running:
        instance = answer.get(entity.tunnel) if isinstance(answer, Mapping) else None
        entity.set_readable(isinstance(instance, Mapping))
        entity.tell(entity.visits.update(instance, offset, time.time()))
