"""Entities of a managed SNMP switch entry (1.54.0, package 4).

``sensor.py`` and ``binary_sensor.py`` send every switch entry here (a short
branch at the top of their ``async_setup_entry``); routers never come here.

Entities read ``SwitchCoordinator.data`` only, the switch snapshot of
contract section 7.3 (``docs/plans/2026-11-30-managed-switch.md``). Nothing
here opens a socket, calls the SNMP client or awaits anything after setup.

One device per switch entry; every port is a set of entities of that device.

Per port (unique_id ``{entry_id}_swport_{ifIndex}_{metric}``):

============  =============  =======  =======================================
metric        platform       default  value
============  =============  =======  =======================================
link          binary_sensor  on       oper_state "up" -> on; "down",
                                      "lower_layer_down", "not_present" ->
                                      off; anything else unknown
rx_rate       sensor         on       rx_bps (bit/s, shown in Mbit/s)
tx_rate       sensor         on       tx_bps
speed         sensor         off      speed_mbps while the link is up, else
                                      unknown (a down port has no speed)
in_errors,    sensor         off      raw counters (total_increasing)
out_errors,
in_discards,
out_discards
admin_state   sensor         off      enum, diagnostic
============  =============  =======  =======================================

Per device (unique_id ``{entry_id}_switch_{metric}``): ``reachable``
(binary_sensor, on), ``uptime`` and ``ports_up`` (sensor, on);
``counter_width`` and ``poll_duration`` (sensor, diagnostic, off). These are
exactly the metrics of contract section 7.5 and the defaults of plan section
3 (link and RX/TX rate per port on, every other port value off).

Unknown versus unavailable
--------------------------
* ``reachable`` is always available: it is OFF while the last poll failed.
* Every other entity is unavailable while the last poll failed (the
  coordinator's ``last_update_success`` is False or the snapshot says
  ``reachable: False``): the values it would show are old.
* A port entity is also unavailable while its ifIndex is not in the
  snapshot's port list (the port vanished: its entities stay, nothing is
  deleted) or is listed in ``renumbered_if_indexes`` (its name changed, so
  the data at this ifIndex may belong to another port; a Repairs issue says
  so, see ``switch_setup``).
* A value of ``None`` in the snapshot is an UNKNOWN state, never 0. The model
  already gives ``None`` for every value it cannot prove (incomplete column,
  first poll, no provable rate). A down port with 64-bit counters that did
  not move has a rate of 0 bit/s: that is the model's proven value.

Ports are created from the snapshot's port list at setup (the coordinator's
first refresh has run a static poll by then). A coordinator listener adds the
entities of ports that appear later, without a reload; no entity is removed
automatically.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, EntityCategory, UnitOfDataRate, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .switch_coordinator import RUNTIME_ATTR, SwitchCoordinator

_LOGGER = logging.getLogger(__name__)

PORT_UID: Final = "{entry_id}_swport_{if_index}_{metric}"
DEVICE_UID: Final = "{entry_id}_switch_{metric}"

LINK_DOWN: Final = frozenset({"down", "lower_layer_down", "not_present"})
ADMIN_OPTIONS: Final = ["up", "down", "testing"]
WIDTH_OPTIONS: Final = ["64_bit", "32_bit", "mixed"]
# Columns whose loss makes the port list or the link states doubtful.
_LIST_COLUMNS: Final = frozenset({"ifType", "ifConnectorPresent", "ifOperStatus"})
# "port 2: Gigabit Copper" -> "2"; other short names are used as they are.
_PORT_NUMBER: Final = re.compile(r"^\s*port\s*(\d{1,5})\b", re.IGNORECASE)
_MAX_LABEL: Final = 32


# --- pure helpers (snapshot -> value) --------------------------------------------


def port_label(port: Mapping[str, Any]) -> str:
    """Short, stable label of a port for its entity names.

    The number of an ifName like "port 2: Gigabit Copper"; else a short
    ifName/ifDescr; else the ifIndex.
    """
    for key in ("name", "descr"):
        name = port.get(key)
        if isinstance(name, str) and name.strip():
            match = _PORT_NUMBER.match(name)
            if match:
                return str(int(match.group(1)))
            if len(name.strip()) <= _MAX_LABEL:
                return name.strip()
    return str(port.get("if_index"))


def link_state(port: Mapping[str, Any]) -> bool | None:
    """On / off / unknown from ``oper_state``."""
    state = port.get("oper_state")
    if state == "up":
        return True
    if state in LINK_DOWN:
        return False
    return None


def port_speed(port: Mapping[str, Any]) -> int | None:
    """Link speed in Mbit/s while the link is up; unknown otherwise."""
    if port.get("oper_state") != "up":
        return None
    speed = port.get("speed_mbps")
    return speed if type(speed) is int and speed > 0 else None


def _number(value: Any) -> float | int | None:
    return value if type(value) in (int, float) else None


def _counter(key: str) -> Callable[[Mapping[str, Any]], Any]:
    def read(port: Mapping[str, Any]) -> Any:
        counters = port.get("counters")
        if not isinstance(counters, Mapping):
            return None
        value = counters.get(key)
        return value if type(value) is int and value >= 0 else None

    return read


def _admin(port: Mapping[str, Any]) -> str | None:
    state = port.get("admin_state")
    return state if state in ADMIN_OPTIONS else None


def ports_up(data: Mapping[str, Any]) -> int | None:
    """Number of ports with link; unknown while the list or a state is."""
    ports = data.get("ports")
    if not isinstance(ports, list) or data.get("counter_polled_at") is None:
        return None
    incomplete = data.get("incomplete")
    if not isinstance(incomplete, list) or _LIST_COLUMNS & set(incomplete):
        return None
    states = [link_state(p) for p in ports if isinstance(p, Mapping)]
    if any(state is None for state in states):
        return None
    return sum(1 for state in states if state)


def counter_width(data: Mapping[str, Any]) -> str | None:
    """'64_bit' / '32_bit' / 'mixed' from the ports' octet counter widths."""
    ports = data.get("ports")
    widths = {
        p.get("counter_width")
        for p in (ports if isinstance(ports, list) else [])
        if isinstance(p, Mapping) and p.get("counter_width") in (32, 64)
    }
    if not widths:
        device = data.get("device")
        width = device.get("counter_width") if isinstance(device, Mapping) else None
        widths = {width} if width in (32, 64) else set()
    if widths == {64}:
        return "64_bit"
    if widths == {32}:
        return "32_bit"
    return "mixed" if widths else None


def _device(key: str) -> Callable[[Mapping[str, Any]], Any]:
    def read(data: Mapping[str, Any]) -> Any:
        device = data.get("device")
        return _number(device.get(key)) if isinstance(device, Mapping) else None

    return read


# --- descriptions ------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class SwitchPortSensorDescription(SensorEntityDescription):
    """A per-port sensor; ``value_fn`` reads one port dict of the snapshot."""

    value_fn: Callable[[Mapping[str, Any]], Any]


@dataclass(frozen=True, kw_only=True)
class SwitchPortBinaryDescription(BinarySensorEntityDescription):
    """A per-port binary sensor; ``value_fn`` reads one port dict."""

    value_fn: Callable[[Mapping[str, Any]], bool | None]


@dataclass(frozen=True, kw_only=True)
class SwitchDeviceSensorDescription(SensorEntityDescription):
    """A per-switch sensor; ``value_fn`` reads the whole snapshot."""

    value_fn: Callable[[Mapping[str, Any]], Any]


@dataclass(frozen=True, kw_only=True)
class SwitchDeviceBinaryDescription(BinarySensorEntityDescription):
    """A per-switch binary sensor; ``value_fn`` reads the whole snapshot."""

    value_fn: Callable[[Mapping[str, Any]], bool | None]
    always_available: bool = False


def _rate(key: str, field: str) -> SwitchPortSensorDescription:
    return SwitchPortSensorDescription(
        key=key,
        translation_key=f"switch_port_{key}",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.BITS_PER_SECOND,
        suggested_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        suggested_display_precision=2,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda port: _number(port.get(field)),
    )


def _errors(key: str) -> SwitchPortSensorDescription:
    return SwitchPortSensorDescription(
        key=key,
        translation_key=f"switch_port_{key}",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_registry_enabled_default=False,
        value_fn=_counter(key),
    )


PORT_BINARY_SENSORS: Final[tuple[SwitchPortBinaryDescription, ...]] = (
    SwitchPortBinaryDescription(
        key="link",
        translation_key="switch_port_link",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        value_fn=link_state,
    ),
)

PORT_SENSORS: Final[tuple[SwitchPortSensorDescription, ...]] = (
    _rate("rx_rate", "rx_bps"),
    _rate("tx_rate", "tx_bps"),
    SwitchPortSensorDescription(
        key="speed",
        translation_key="switch_port_speed",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        entity_registry_enabled_default=False,
        value_fn=port_speed,
    ),
    _errors("in_errors"),
    _errors("out_errors"),
    _errors("in_discards"),
    _errors("out_discards"),
    SwitchPortSensorDescription(
        key="admin_state",
        translation_key="switch_port_admin_state",
        device_class=SensorDeviceClass.ENUM,
        options=ADMIN_OPTIONS,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=_admin,
    ),
)

DEVICE_BINARY_SENSORS: Final[tuple[SwitchDeviceBinaryDescription, ...]] = (
    SwitchDeviceBinaryDescription(
        key="reachable",
        translation_key="switch_reachable",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        always_available=True,
        value_fn=lambda data: data.get("reachable") is True,
    ),
)

DEVICE_SENSORS: Final[tuple[SwitchDeviceSensorDescription, ...]] = (
    SwitchDeviceSensorDescription(
        key="uptime",
        translation_key="switch_uptime",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.DAYS,
        suggested_display_precision=2,
        value_fn=_device("uptime_s"),
    ),
    SwitchDeviceSensorDescription(
        key="ports_up",
        translation_key="switch_ports_up",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=ports_up,
    ),
    SwitchDeviceSensorDescription(
        key="counter_width",
        translation_key="switch_counter_width",
        device_class=SensorDeviceClass.ENUM,
        options=WIDTH_OPTIONS,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=counter_width,
    ),
    SwitchDeviceSensorDescription(
        key="poll_duration",
        translation_key="switch_poll_duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_display_precision=2,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=_device("poll_duration_s"),
    ),
)


# --- entities ------------------------------------------------------------------------


def switch_device_info(entry: ConfigEntry, data: Any) -> DeviceInfo:
    """One device per switch entry; no MAC ``connections`` (see module doc).

    Built in one call with keyword arguments only: ``DeviceInfo`` is a
    TypedDict up to Core 2026.10 and a dataclass from 2026.11, and setting a
    field by key is deprecated from 2026.12. A field the snapshot does not
    know is left out, never passed as ``None``. The snapshot (contract 7.3)
    has no software version, so none is shown.
    """
    device = data.get("device") if isinstance(data, Mapping) else None
    device = device if isinstance(device, Mapping) else {}
    fields: dict[str, Any] = {}
    for key in ("manufacturer", "model"):
        value = device.get(key)
        if isinstance(value, str) and value:
            fields[key] = value
    host = entry.data.get(CONF_HOST)
    if isinstance(host, str) and host:
        fields["configuration_url"] = (
            f"https://[{host}]" if ":" in host else f"https://{host}"
        )
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, **fields
    )


class _SwitchEntity(CoordinatorEntity[SwitchCoordinator]):
    """Common base: device, availability of the whole switch."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SwitchCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_device_info = switch_device_info(entry, coordinator.data)

    @property
    def _data(self) -> Mapping[str, Any]:
        data = self.coordinator.data
        return data if isinstance(data, Mapping) else {}

    @property
    def _switch_ok(self) -> bool:
        """The last poll succeeded and the snapshot says so."""
        return bool(self.coordinator.last_update_success) and (
            self._data.get("reachable") is True
        )

    @property
    def available(self) -> bool:
        return self._switch_ok


class _PortEntity(_SwitchEntity):
    """A value of one port, found by ifIndex in the current snapshot."""

    def __init__(
        self,
        coordinator: SwitchCoordinator,
        entry: ConfigEntry,
        if_index: int,
        label: str,
        metric: str,
    ) -> None:
        super().__init__(coordinator, entry)
        self._if_index = if_index
        self._attr_unique_id = PORT_UID.format(
            entry_id=entry.entry_id, if_index=if_index, metric=metric
        )
        self._attr_translation_placeholders = {"port": label}

    @property
    def _port(self) -> Mapping[str, Any] | None:
        ports = self._data.get("ports")
        if not isinstance(ports, list):
            return None
        for port in ports:
            if isinstance(port, Mapping) and port.get("if_index") == self._if_index:
                return port
        return None

    @property
    def available(self) -> bool:
        renumbered = self._data.get("renumbered_if_indexes")
        if isinstance(renumbered, list) and self._if_index in renumbered:
            return False
        return self._switch_ok and self._port is not None


class SwitchPortSensor(_PortEntity, SensorEntity):
    """A numeric or enum value of one port."""

    entity_description: SwitchPortSensorDescription

    def __init__(
        self,
        coordinator: SwitchCoordinator,
        entry: ConfigEntry,
        if_index: int,
        label: str,
        description: SwitchPortSensorDescription,
    ) -> None:
        super().__init__(coordinator, entry, if_index, label, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        port = self._port
        return self.entity_description.value_fn(port) if port is not None else None


class SwitchPortBinarySensor(_PortEntity, BinarySensorEntity):
    """The link of one port."""

    entity_description: SwitchPortBinaryDescription

    def __init__(
        self,
        coordinator: SwitchCoordinator,
        entry: ConfigEntry,
        if_index: int,
        label: str,
        description: SwitchPortBinaryDescription,
    ) -> None:
        super().__init__(coordinator, entry, if_index, label, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        port = self._port
        return self.entity_description.value_fn(port) if port is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """ifIndex, name, alias (when set), speed, counter width. No MAC."""
        port = self._port or {}
        attrs: dict[str, Any] = {
            "if_index": self._if_index,
            "name": port.get("name"),
            "speed_mbps": port_speed(port),
            "counter_width": port.get("counter_width"),
        }
        alias = port.get("alias")
        if isinstance(alias, str) and alias:
            attrs["alias"] = alias
        return attrs


class SwitchDeviceSensor(_SwitchEntity, SensorEntity):
    """A value of the whole switch."""

    entity_description: SwitchDeviceSensorDescription

    def __init__(
        self,
        coordinator: SwitchCoordinator,
        entry: ConfigEntry,
        description: SwitchDeviceSensorDescription,
    ) -> None:
        super().__init__(coordinator, entry)
        self.entity_description = description
        self._attr_unique_id = DEVICE_UID.format(
            entry_id=entry.entry_id, metric=description.key
        )

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self._data)


class SwitchDeviceBinarySensor(_SwitchEntity, BinarySensorEntity):
    """Reachable: off (never unavailable) while the last poll failed."""

    entity_description: SwitchDeviceBinaryDescription

    def __init__(
        self,
        coordinator: SwitchCoordinator,
        entry: ConfigEntry,
        description: SwitchDeviceBinaryDescription,
    ) -> None:
        super().__init__(coordinator, entry)
        self.entity_description = description
        self._attr_unique_id = DEVICE_UID.format(
            entry_id=entry.entry_id, metric=description.key
        )

    @property
    def available(self) -> bool:
        return self.entity_description.always_available or self._switch_ok

    @property
    def is_on(self) -> bool | None:
        if not self._switch_ok:
            # reachable: off; any other device binary sensor is unavailable
            return False if self.entity_description.always_available else None
        return self.entity_description.value_fn(self._data)


# --- setup -------------------------------------------------------------------------


def _port_rows(data: Any) -> list[tuple[int, str]]:
    """(ifIndex, label) of every listed port, in snapshot order."""
    ports = data.get("ports") if isinstance(data, Mapping) else None
    rows: list[tuple[int, str]] = []
    for port in ports if isinstance(ports, list) else []:
        if not isinstance(port, Mapping):
            continue
        index = port.get("if_index")
        if type(index) is int and index > 0:
            rows.append((index, port_label(port)))
    return rows


def _setup(
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
    device_entities: Callable[[SwitchCoordinator], list[Entity]],
    port_entities: Callable[[SwitchCoordinator, int, str], list[Entity]],
) -> None:
    """Add the device and port entities; add later ports when they appear."""
    coordinator: SwitchCoordinator = getattr(entry.runtime_data, RUNTIME_ATTR)
    known: set[int] = set()

    def new_ports() -> list[Entity]:
        entities: list[Entity] = []
        for index, label in _port_rows(coordinator.data):
            if index not in known:
                known.add(index)
                entities.extend(port_entities(coordinator, index, label))
        return entities

    async_add_entities([*device_entities(coordinator), *new_ports()])

    @callback
    def _on_update() -> None:
        if entities := new_ports():
            _LOGGER.debug(
                "Switch %s: %d new port entities", entry.entry_id, len(entities)
            )
            async_add_entities(entities)

    entry.async_on_unload(coordinator.async_add_listener(_on_update))


async def async_setup_switch_sensors(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Sensor platform of a switch entry."""
    _setup(
        entry,
        async_add_entities,
        lambda c: [SwitchDeviceSensor(c, entry, d) for d in DEVICE_SENSORS],
        lambda c, index, label: [
            SwitchPortSensor(c, entry, index, label, d) for d in PORT_SENSORS
        ],
    )


async def async_setup_switch_binary_sensors(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Binary sensor platform of a switch entry."""
    _setup(
        entry,
        async_add_entities,
        lambda c: [
            SwitchDeviceBinarySensor(c, entry, d) for d in DEVICE_BINARY_SENSORS
        ],
        lambda c, index, label: [
            SwitchPortBinarySensor(c, entry, index, label, d)
            for d in PORT_BINARY_SENSORS
        ],
    )
