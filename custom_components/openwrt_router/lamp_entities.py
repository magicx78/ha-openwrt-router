"""Network light: one sensor for the whole network (docs/network-light.md).

``sensor.openwrt_network_light`` is green, yellow or red. It belongs to no
router. The first router entry whose sensor platform is ready hosts it; when
that entry unloads, another one takes over with the same unique id and what
was shown is kept.

Reads memory only, every :data:`TICK_S`: no router call, nothing is switched.
The light itself belongs to the blueprint ``openwrt_network_light.yaml``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Final

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, ERROR_TYPE_AUTH
from .fleet import async_get_outage_tracker
from .internet_help import _routers as fleet_routers
from .internet_help import wifi_state
from .internet_log_engine import async_get_internet_log
from .lamp_model import (
    COLOURS,
    GREEN,
    RED,
    SLOW_S,
    YELLOW,
    Board,
    Facts,
    Finding,
    assess,
    is_slow,
    message,
    untested,
)
from .night_engine import async_get_night_rest

_LOGGER = logging.getLogger(__name__)

UNIQUE_ID: Final = "openwrt_router_fleet_network_light"
ENTITY_ID: Final = "sensor.openwrt_network_light"
DATA_KEY: Final = f"{DOMAIN}_network_light"
TICK_S: Final = 20
USUAL_DAYS: Final = 7
ICONS: Final = {
    GREEN: "mdi:check-network",
    YELLOW: "mdi:help-network",
    RED: "mdi:close-network",
}


@dataclass
class _Light:
    """Kept while at least one router is loaded."""

    adders: dict[str, AddEntitiesCallback] = field(default_factory=dict)
    host: str | None = None
    board: Board = field(default_factory=Board)
    slow_since: float | None = None
    wifi_seen: bool = False


def _usual_ms(log: Any, now: float) -> float | None:
    """Average response time of the past days on this line."""
    zone = dt_util.get_default_time_zone()
    today = datetime.fromtimestamp(now, zone).date()
    first = today - timedelta(days=USUAL_DAYS)
    last = today - timedelta(days=1)
    value: float | None = log.response(first.isoformat(), last.isoformat())["avg_ms"]
    return value


def _slow(light: _Light, routers: list[Any], log: Any, now: float) -> bool:
    """Every router's last test was slow, for a while already."""
    times = [
        r.data.ping_ms
        for r in routers
        if r.data is not None
        and r.coordinator.last_update_success
        and r.data.ping_ms is not None
    ]
    if not times or not is_slow(min(times), _usual_ms(log, now) if log else None):
        light.slow_since = None
        return False
    if light.slow_since is None or light.slow_since > now:
        light.slow_since = now
    return now - light.slow_since >= SLOW_S


def _wifi_off(hass: HomeAssistant, light: _Light, routers: list[Any]) -> bool:
    """All Wi-Fi went off. Never on, or off for the night, is no trouble."""
    states = [wifi_state(r.data) for r in routers if r.data is not None]
    if any(states):
        light.wifi_seen = True
        return False
    night = async_get_night_rest(hass)
    if not light.wifi_seen or (night is not None and night.held):
        return False
    # A router without data may have a Wi-Fi network that is on.
    return False in states and all(r.data is not None for r in routers)


def collect(hass: HomeAssistant, light: _Light, now: float) -> Facts:
    """The facts of this moment, from memory."""
    routers = fleet_routers(hass)
    outages = async_get_outage_tracker(hass).snapshot().down
    down, refused = [], []
    for router in routers:
        outage = outages.get(router.entry.entry_id)
        state = router.entry.state
        if state is ConfigEntryState.SETUP_ERROR or (
            outage is not None and outage.error_type == ERROR_TYPE_AUTH
        ):
            refused.append(router.entry.title)
        elif state is ConfigEntryState.SETUP_RETRY or outage is not None:
            down.append(router.entry.title)
    engine = async_get_internet_log(hass)
    log = engine.log if engine is not None else None
    code, since = log.state_at(now) if log is not None else (None, None)
    return Facts(
        routers=tuple(r.entry.title for r in routers),
        down=tuple(down),
        main=tuple(r.entry.title for r in routers if r.main),
        refused=tuple(refused),
        internet=code,
        internet_since=since,
        wifi_off=_wifi_off(hass, light, routers),
        slow=_slow(light, routers, log, now),
    )


class NetworkLightSensor(RestoreEntity, SensorEntity):
    """Green, yellow or red, with the reason in words."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "network_light"
    _attr_unique_id = UNIQUE_ID
    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, light: _Light) -> None:
        self._light = light
        self._attr_options = list(COLOURS)
        # The same id in every language: the blueprint finds it by itself.
        self.entity_id = ENTITY_ID

    async def async_added_to_hass(self) -> None:
        """Remember a problem from before a restart, then look regularly."""
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None:
            since = dt_util.parse_datetime(str(last.attributes.get("since")))
            self._light.board.restore(
                last.state,
                last.attributes.get("reason"),
                last.attributes.get("routers"),
                since.timestamp() if since else None,
            )
        self._look()
        self.async_on_remove(
            async_track_time_interval(
                self.hass,
                self._tick,
                timedelta(seconds=TICK_S),
                cancel_on_shutdown=True,
            )
        )

    @callback
    def _look(self) -> None:
        now = dt_util.utcnow().timestamp()
        facts = collect(self.hass, self._light, now)
        self._light.board.step(assess(facts), now, untested(facts))

    @callback
    def _tick(self, _now: datetime) -> None:
        board = self._light.board
        before = (board.shown, board.shown_since)
        self._look()
        if (board.shown, board.shown_since) != before:
            self.async_write_ha_state()

    @property
    def _shown(self) -> Finding | None:
        return self._light.board.shown

    @property
    def native_value(self) -> str | None:
        """The colour; None: nothing measured."""
        return self._shown.colour if self._shown else None

    @property
    def icon(self) -> str:
        """A sign that can be told apart without colours."""
        return ICONS.get(self.native_value or "", "mdi:network-outline")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Why, in words and as a code."""
        shown, since = self._shown, self._light.board.shown_since
        return {
            "message": message(shown, str(self.hass.config.language)),
            "reason": shown.reason if shown else None,
            "routers": list(shown.routers) if shown else [],
            "since": (
                dt_util.utc_from_timestamp(since).isoformat()
                if since is not None
                else None
            ),
        }


# --- hosting ------------------------------------------------------------------


@callback
def _host(light: _Light) -> None:
    if light.host is None and light.adders:
        light.host = min(light.adders)
        light.adders[light.host]([NetworkLightSensor(light)])


@callback
def async_setup_network_light(
    hass: HomeAssistant, entry: Any, async_add_entities: AddEntitiesCallback
) -> None:
    """A router's sensor platform is ready and may host the sensor."""
    light = hass.data.setdefault(DATA_KEY, _Light())
    light.adders[entry.entry_id] = async_add_entities
    _host(light)


@callback
def async_unload_network_light(hass: HomeAssistant, entry_id: str) -> None:
    """The entry's platforms are gone; another router takes the sensor over."""
    light = hass.data.get(DATA_KEY)
    if light is None:
        return
    light.adders.pop(entry_id, None)
    if light.host == entry_id:
        light.host = None
        _host(light)
    if not light.adders:
        hass.data.pop(DATA_KEY, None)
