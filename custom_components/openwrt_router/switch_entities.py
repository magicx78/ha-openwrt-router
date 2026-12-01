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

Switch warnings (1.55.0, contract 7.11), all read from the snapshot:

* per port: ``in_bcast_rate`` / ``in_mcast_rate`` (sensor, ``p/s``, off),
  ``storm`` (binary_sensor problem, off) and, with a private profile,
  ``loop`` (binary_sensor problem, off);
* per device: ``storm`` (binary_sensor problem, ON; attribute ``ports``)
  and, with a private profile, ``loop_detected`` (problem, ON),
  ``loop_protection`` (diagnostic, ON; on = R1 does not hold), ``stp_mode``
  (enum, diagnostic, off) and ``stp_topology_changes`` (diagnostic, off).

Entities of a private profile are created from the profile the static poll
found (``device.private_profile``), not from a first successful private
read, so the set of unique_ids does not depend on luck at start-up; without
data they are unknown.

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
STP_OPTIONS: Final = ["off", "stp", "rstp", "mstp"]
# Home Assistant has no unit constant for packets; "p/s" as in other
# integrations (assumption A-4 of the 1.55.0 plan).
PACKETS_PER_SECOND: Final = "p/s"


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


# --- 1.55.0: storm and protection (snapshot -> value) ------------------------------


def _map(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _flag(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def private_profile(data: Any) -> str | None:
    """The private MIB profile the static poll found (or None)."""
    profile = _map(_map(data).get("device")).get("private_profile")
    return profile if isinstance(profile, str) and profile else None


def port_storm(port: Mapping[str, Any]) -> bool | None:
    return _flag(_map(port.get("storm")).get("active"))


def port_loop(port: Mapping[str, Any]) -> bool | None:
    """Looped or blocked: on if either is on, off if both are off."""
    prot = _map(port.get("protection"))
    flags = (_flag(prot.get("looped")), _flag(prot.get("blocked")))
    if True in flags:
        return True
    if flags == (False, False):
        return False
    return None


def _pps(field: str) -> Callable[[Mapping[str, Any]], Any]:
    def read(port: Mapping[str, Any]) -> Any:
        value = _number(port.get(field))
        return value if value is None or value >= 0 else None

    return read


def _indexes(value: Any) -> list[int] | None:
    if not isinstance(value, list):
        return None
    return [i for i in value if type(i) is int]


def port_labels(data: Mapping[str, Any], indexes: list[int] | None) -> list[str]:
    """Labels of the listed ifIndexes (ifIndex when the port is not listed)."""
    ports = {
        p.get("if_index"): p for p in data.get("ports") or [] if isinstance(p, Mapping)
    }
    return [port_label(ports[i]) if i in ports else str(i) for i in (indexes or [])]


def device_storm(data: Mapping[str, Any]) -> bool | None:
    indexes = _indexes(data.get("storm_if_indexes"))
    return None if indexes is None else bool(indexes)


def _protection(data: Mapping[str, Any]) -> Mapping[str, Any]:
    return _map(data.get("protection"))


def loop_detected(data: Mapping[str, Any]) -> bool | None:
    return _flag(_protection(data).get("loop_detected"))


def loop_protected(data: Mapping[str, Any]) -> bool | None:
    """On while R1 ("no loop protection") does not hold."""
    flag = _flag(_protection(data).get("no_loop_protection"))
    return None if flag is None else not flag


def stp_mode(data: Mapping[str, Any]) -> str | None:
    mode = _map(_protection(data).get("stp")).get("mode")
    return mode if mode in STP_OPTIONS else None


def stp_topology_changes(data: Mapping[str, Any]) -> int | None:
    value = _map(_protection(data).get("stp")).get("topology_changes")
    return value if type(value) is int and value >= 0 else None


def _storm_attrs(port: Mapping[str, Any]) -> dict[str, Any]:
    storm = _map(port.get("storm"))
    return {
        "if_index": port.get("if_index"),
        "kinds": list(storm.get("kinds") or []),
        "since": storm.get("since"),
        "peak_pps": storm.get("peak_pps"),
        "thresholds_pps": dict(_map(storm.get("thresholds"))),
        "in_bcast_pps": port.get("in_bcast_pps"),
        "in_mcast_pps": port.get("in_mcast_pps"),
    }


def _loop_attrs(port: Mapping[str, Any]) -> dict[str, Any]:
    prot = _map(port.get("protection"))
    return {
        "if_index": port.get("if_index"),
        "loop_detection": prot.get("ld_enabled"),
        "mode": prot.get("ld_mode"),
        "recover": prot.get("ld_recover"),
        "loop_state": prot.get("loop_state"),
        "block_state": prot.get("block_state"),
        "storm_control_kbps": dict(_map(prot.get("storm_control"))),
    }


def _device_storm_attrs(data: Mapping[str, Any]) -> dict[str, Any]:
    return {"ports": port_labels(data, _indexes(data.get("storm_if_indexes")))}


def _loop_detected_attrs(data: Mapping[str, Any]) -> dict[str, Any]:
    prot = _protection(data)
    return {
        "ports": port_labels(data, _indexes(prot.get("loop_if_indexes"))),
        "polled_at": prot.get("loop_polled_at"),
    }


def _loop_protection_attrs(data: Mapping[str, Any]) -> dict[str, Any]:
    prot = _protection(data)
    ld = _map(prot.get("loop_detection"))
    return {
        "loop_detection": ld.get("enabled"),
        "loop_detection_ports": port_labels(data, _indexes(prot.get("ld_if_indexes"))),
        "stp_mode": _map(prot.get("stp")).get("mode"),
        "storm_control_ports": port_labels(
            data, _indexes(prot.get("storm_control_if_indexes"))
        ),
        "unprotected_ports_with_link": port_labels(
            data, _indexes(prot.get("unprotected_if_indexes_with_link"))
        ),
        "polled_at": prot.get("polled_at"),
    }


# --- descriptions ------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class SwitchPortSensorDescription(SensorEntityDescription):
    """A per-port sensor; ``value_fn`` reads one port dict of the snapshot."""

    value_fn: Callable[[Mapping[str, Any]], Any]
    private: bool = False  # only with a private MIB profile


@dataclass(frozen=True, kw_only=True)
class SwitchPortBinaryDescription(BinarySensorEntityDescription):
    """A per-port binary sensor; ``value_fn`` reads one port dict.

    ``attrs_fn`` gives the attributes; None keeps the link attributes.
    """

    value_fn: Callable[[Mapping[str, Any]], bool | None]
    attrs_fn: Callable[[Mapping[str, Any]], dict[str, Any]] | None = None
    private: bool = False


@dataclass(frozen=True, kw_only=True)
class SwitchDeviceSensorDescription(SensorEntityDescription):
    """A per-switch sensor; ``value_fn`` reads the whole snapshot."""

    value_fn: Callable[[Mapping[str, Any]], Any]
    private: bool = False


@dataclass(frozen=True, kw_only=True)
class SwitchDeviceBinaryDescription(BinarySensorEntityDescription):
    """A per-switch binary sensor; ``value_fn`` reads the whole snapshot."""

    value_fn: Callable[[Mapping[str, Any]], bool | None]
    always_available: bool = False
    attrs_fn: Callable[[Mapping[str, Any]], dict[str, Any]] | None = None
    private: bool = False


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
    # 1.55.0
    SwitchPortBinaryDescription(
        key="storm",
        translation_key="switch_port_storm",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_registry_enabled_default=False,
        value_fn=port_storm,
        attrs_fn=_storm_attrs,
    ),
    SwitchPortBinaryDescription(
        key="loop",
        translation_key="switch_port_loop",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_registry_enabled_default=False,
        value_fn=port_loop,
        attrs_fn=_loop_attrs,
        private=True,
    ),
)


def _pps_sensor(key: str, field: str) -> SwitchPortSensorDescription:
    return SwitchPortSensorDescription(
        key=key,
        translation_key=f"switch_port_{key}",
        native_unit_of_measurement=PACKETS_PER_SECOND,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value_fn=_pps(field),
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
    # 1.55.0
    _pps_sensor("in_bcast_rate", "in_bcast_pps"),
    _pps_sensor("in_mcast_rate", "in_mcast_pps"),
)

DEVICE_BINARY_SENSORS: Final[tuple[SwitchDeviceBinaryDescription, ...]] = (
    SwitchDeviceBinaryDescription(
        key="reachable",
        translation_key="switch_reachable",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        always_available=True,
        value_fn=lambda data: data.get("reachable") is True,
    ),
    # 1.55.0
    SwitchDeviceBinaryDescription(
        key="storm",
        translation_key="switch_storm",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=device_storm,
        attrs_fn=_device_storm_attrs,
    ),
    SwitchDeviceBinaryDescription(
        key="loop_detected",
        translation_key="switch_loop_detected",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=loop_detected,
        attrs_fn=_loop_detected_attrs,
        private=True,
    ),
    SwitchDeviceBinaryDescription(
        key="loop_protection",
        translation_key="switch_loop_protection",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=loop_protected,
        attrs_fn=_loop_protection_attrs,
        private=True,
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
    # 1.55.0
    SwitchDeviceSensorDescription(
        key="stp_mode",
        translation_key="switch_stp_mode",
        device_class=SensorDeviceClass.ENUM,
        options=STP_OPTIONS,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=stp_mode,
        private=True,
    ),
    SwitchDeviceSensorDescription(
        key="stp_topology_changes",
        translation_key="switch_stp_topology_changes",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=stp_topology_changes,
        private=True,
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
        """Link: ifIndex, name, alias (when set), speed, counter width. No MAC."""
        port = self._port or {}
        if self.entity_description.attrs_fn is not None:
            return self.entity_description.attrs_fn(port)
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

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        attrs_fn = self.entity_description.attrs_fn
        return attrs_fn(self._data) if attrs_fn is not None else None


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


def _wanted(description: Any, coordinator: SwitchCoordinator) -> bool:
    """A private description only with a private MIB profile."""
    return not description.private or private_profile(coordinator.data) is not None


async def async_setup_switch_sensors(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Sensor platform of a switch entry."""
    _setup(
        entry,
        async_add_entities,
        lambda c: [
            SwitchDeviceSensor(c, entry, d) for d in DEVICE_SENSORS if _wanted(d, c)
        ],
        lambda c, index, label: [
            SwitchPortSensor(c, entry, index, label, d)
            for d in PORT_SENSORS
            if _wanted(d, c)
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
            SwitchDeviceBinarySensor(c, entry, d)
            for d in DEVICE_BINARY_SENSORS
            if _wanted(d, c)
        ],
        lambda c, index, label: [
            SwitchPortBinarySensor(c, entry, index, label, d)
            for d in PORT_BINARY_SENSORS
            if _wanted(d, c)
        ],
    )
