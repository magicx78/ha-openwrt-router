"""Entities of the managed SNMP switch (1.54.0, package 4).

Every test that needs states runs the real setup path (``__init__.py`` ->
``switch_setup`` -> ``sensor.py``/``binary_sensor.py`` -> ``switch_entities``)
on a real Home Assistant core against the simulated switch on 127.0.0.1
(``tests/switch_hass_kit.py``); the variant is ``tl_sg3424_measured`` (the
owner's TL-SG3424: ports 1-24, link at 1000 on 2, 4, 10, 11 and at 100 on
8, 9, 14, every other port down; AUX, Loopback and Vlan-interface10 are no
ports).

Rules pinned here (see the ``switch_entities`` module docstring):

* unknown (state ``unknown``) = the snapshot value is ``None``; the entity
  stays available;
* unavailable = the last poll failed, the port is not in the list, or its
  ifIndex was renumbered; ``Reachable`` is never unavailable, it is off;
* a down port's link is off and its speed unknown; its rate is what the
  model proves: with 64-bit counters that did not move, 0 bit/s;
* on by default: link and RX/TX rate per port, reachable, uptime and ports
  with link (75 entities on the measured switch); every other value off
  (plan section 3, contract 7.5).
"""

from __future__ import annotations

import ast
import dataclasses
import inspect
import json
import re
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pysnmp.proto.api import v2c
from switch_hass_kit import ENTRY_ID, TITLE, SwitchHass, switch_hass

from custom_components.openwrt_router import snmp_api, switch_entities
from custom_components.openwrt_router.const import DOMAIN
from custom_components.openwrt_router.issues import (
    ISSUE_SWITCH_PORTS_RENUMBERED,
    switch_ports_renumbered_issue_id,
)
from custom_components.openwrt_router.switch_entities import (
    DEVICE_BINARY_SENSORS,
    DEVICE_SENSORS,
    PORT_BINARY_SENSORS,
    PORT_SENSORS,
)
from tests.snmp_switch_kit import IF_ENTRY, IFX_ENTRY, MEASURED_UP_SPEEDS

UP = {2: 1000, 4: 1000, 10: 1000, 11: 1000, 8: 100, 9: 100, 14: 100}
PORTS = range(1, 25)
MAC_RE = re.compile(r"([0-9a-f]{2}[:-]){5}[0-9a-f]{2}", re.IGNORECASE)
COMPONENT = Path(__file__).parents[1] / "custom_components" / "openwrt_router"
# plan section 3: link and RX/TX rate per port on, every other value off
ENABLED_PORT_METRICS = {"link", "rx_rate", "tx_rate"}
DISABLED_PORT_METRICS = {
    "speed",
    "in_errors",
    "out_errors",
    "in_discards",
    "out_discards",
    "admin_state",
}
ENABLED_DEVICE_METRICS = {"reachable", "uptime", "ports_up"}
DISABLED_DEVICE_METRICS = {"counter_width", "poll_duration"}
# 1.55.0 (contract 7.11); the measured switch has the private profile
DISABLED_PORT_METRICS |= {"in_bcast_rate", "in_mcast_rate", "storm", "loop"}
ENABLED_DEVICE_METRICS |= {"storm", "loop_detected", "loop_protection"}
DISABLED_DEVICE_METRICS |= {"stp_mode", "stp_topology_changes"}
PER_PORT = len(ENABLED_PORT_METRICS | DISABLED_PORT_METRICS)  # 13


def _value(h: SwitchHass, uid: str) -> str:
    state = h.state(uid)
    assert state is not None, uid
    return state.state


def _port_states(h: SwitchHass, metric: str) -> dict[int, str]:
    return {i: _value(h, h.port_uid(i, metric)) for i in PORTS}


def test_kit_matches_the_measured_switch() -> None:
    assert MEASURED_UP_SPEEDS == UP


# --- states of the measured switch -------------------------------------------------------


async def test_measured_states_after_setup(tmp_path) -> None:
    async with switch_hass(tmp_path) as h:
        await h.enable_all()  # the speed sensors are off by default
        links = _port_states(h, "link")
        assert {i for i, s in links.items() if s == "on"} == set(UP)
        assert {i for i, s in links.items() if s == "off"} == set(PORTS) - set(UP)
        speeds = _port_states(h, "speed")
        assert {i: int(s) for i, s in speeds.items() if s != STATE_UNKNOWN} == UP
        # a down port has no speed: unknown, never 0
        assert all(speeds[i] == STATE_UNKNOWN for i in set(PORTS) - set(UP))
        # first counter poll: no baseline, no rate: unknown, never 0
        for metric in ("rx_rate", "tx_rate"):
            assert set(_port_states(h, metric).values()) == {STATE_UNKNOWN}
        assert _value(h, h.device_uid("reachable")) == "on"
        assert _value(h, h.device_uid("ports_up")) == "7"
        uptime = h.state(h.device_uid("uptime"))
        assert uptime.attributes["unit_of_measurement"] == "d"
        assert float(uptime.state) == pytest.approx(123456789 / 100 / 86400)
        link2 = h.state(h.port_uid(2, "link"))
        assert link2.attributes["friendly_name"] == "TL-SG3424 Port 2 link"
        assert link2.attributes["device_class"] == "connectivity"
        assert {
            k: link2.attributes[k]
            for k in ("if_index", "name", "speed_mbps", "counter_width")
        } == {
            "if_index": 2,
            "name": "port 2: Gigabit Copper",
            "speed_mbps": 1000,
            "counter_width": 64,
        }
        assert "alias" not in link2.attributes  # ifAlias is empty on the switch
        assert h.state(h.port_uid(1, "link")).attributes["speed_mbps"] is None
        rx = h.state(h.port_uid(2, "rx_rate"))
        assert rx.attributes["unit_of_measurement"] == "Mbit/s"
        assert rx.attributes["state_class"] == "measurement"
        assert rx.attributes["device_class"] == "data_rate"


async def test_rates_after_two_polls(tmp_path) -> None:
    async with switch_hass(tmp_path) as h:
        h.advance(30)
        h.add_octets(2, rx=37_500_000, tx=3_750_000)  # 10 and 1 Mbit/s over 30 s
        h.add_octets(9, rx=375_000, tx=0)  # 0.1 Mbit/s
        await h.refresh()
        assert float(_value(h, h.port_uid(2, "rx_rate"))) == pytest.approx(10.0)
        assert float(_value(h, h.port_uid(2, "tx_rate"))) == pytest.approx(1.0)
        assert float(_value(h, h.port_uid(9, "rx_rate"))) == pytest.approx(0.1)
        assert float(_value(h, h.port_uid(9, "tx_rate"))) == 0.0
        # the model's rule: a 64-bit counter that did not move is a proven
        # 0 bit/s, on an up port without traffic and on a down port alike
        assert float(_value(h, h.port_uid(4, "rx_rate"))) == 0.0
        assert float(_value(h, h.port_uid(1, "rx_rate"))) == 0.0
        assert h.coordinator.data["ports"][0]["rx_bps"] == 0.0


async def test_rates_unknown_after_a_restart(tmp_path) -> None:
    async with switch_hass(tmp_path) as h:
        h.clock.t += 30
        h.uptime = 500  # sysUpTime went back: the switch restarted
        h.kit.put("1.3.6.1.2.1.1.3.0", v2c.TimeTicks(h.uptime))
        h.add_octets(2, rx=1000, tx=1000)
        await h.refresh()
        for metric in ("rx_rate", "tx_rate"):
            assert set(_port_states(h, metric).values()) == {STATE_UNKNOWN}
        assert _value(h, h.port_uid(2, "link")) == "on"


# --- unknown versus unavailable ------------------------------------------------------------


async def test_unreachable_switch(tmp_path) -> None:
    async with switch_hass(tmp_path) as h:
        await h.enable_all()
        h.kit.community = "not-the-community"  # the switch stays silent
        await h.refresh()
        assert h.coordinator.last_update_success is False
        assert h.coordinator.data["reachable"] is False
        assert _value(h, h.device_uid("reachable")) == "off"  # available, off
        for metric in (ENABLED_DEVICE_METRICS | DISABLED_DEVICE_METRICS) - {
            "reachable"
        }:
            assert _value(h, h.device_uid(metric)) == STATE_UNAVAILABLE, metric
        for metric in ENABLED_PORT_METRICS | DISABLED_PORT_METRICS:
            assert set(_port_states(h, metric).values()) == {STATE_UNAVAILABLE}
        # back again
        h.kit.community = h.entry.data["community"]
        h.advance(30)
        await h.refresh()
        assert _value(h, h.device_uid("reachable")) == "on"
        assert _value(h, h.port_uid(2, "link")) == "on"
        assert _value(h, h.port_uid(2, "rx_rate")) != STATE_UNAVAILABLE


def _spoil_counter_poll(h: SwitchHass, columns: tuple[str, ...]) -> None:
    """Make every following counter poll report ``columns`` as cut off."""
    client = h.coordinator.client
    real = client.async_poll

    async def poll(*, static: bool = False) -> Any:
        result = await real(static=static)
        if static:
            return result
        return dataclasses.replace(result, incomplete_columns=columns, truncated=True)

    client.async_poll = poll  # type: ignore[method-assign]


async def test_incomplete_values_are_unknown_not_unavailable(tmp_path) -> None:
    async with switch_hass(tmp_path) as h:
        await h.enable_all()
        assert h.coordinator.data["complete"] is True
        assert _value(h, h.port_uid(3, "in_errors")) == "1"  # kit: ifIndex % 2
        assert _value(h, h.port_uid(2, "admin_state")) == "up"
        assert _value(h, h.device_uid("counter_width")) == "64_bit"
        assert float(_value(h, h.device_uid("poll_duration"))) >= 0
        _spoil_counter_poll(h, ("ifInErrors",))
        h.advance(30)
        await h.refresh()
        assert h.coordinator.data["complete"] is False
        assert h.coordinator.data["incomplete"] == ["ifInErrors"]
        # the cut-off column: unknown everywhere, still available
        assert set(_port_states(h, "in_errors").values()) == {STATE_UNKNOWN}
        assert _value(h, h.port_uid(4, "out_errors")) == "4"  # kit: ifIndex % 5
        # incomplete data proves no rate
        assert set(_port_states(h, "rx_rate").values()) == {STATE_UNKNOWN}
        assert _value(h, h.port_uid(2, "link")) == "on"
        assert _value(h, h.device_uid("ports_up")) == "7"

        # the link states themselves cut off: link and "ports with link" unknown
        _spoil_counter_poll(h, ("ifOperStatus",))
        h.advance(30)
        await h.refresh()
        assert set(_port_states(h, "link").values()) == {STATE_UNKNOWN}
        assert set(_port_states(h, "speed").values()) == {STATE_UNKNOWN}
        assert _value(h, h.device_uid("ports_up")) == STATE_UNKNOWN
        assert _value(h, h.device_uid("reachable")) == "on"


# --- the port list over time -----------------------------------------------------------------


_IF = tuple(int(p) for p in IF_ENTRY.split("."))
_IFX = tuple(int(p) for p in IFX_ENTRY.split("."))
# columns that carry the port's name: ifDescr (ifTable 2), ifName (ifXTable 1)
_NAME_COLUMNS = {(*_IF, 2), (*_IFX, 1)}


def _copy_port(h: SwitchHass, source: int, target: int) -> None:
    """Add interface ``target`` with every row of ``source``."""
    for key, value in list(h.kit.table.items()):
        column = key[:-1]
        if key[-1] != source or column[:-1] not in (_IF, _IFX):
            continue
        if column == (*_IF, 1):  # ifIndex
            value = v2c.Integer(target)
        elif column in _NAME_COLUMNS:
            value = v2c.OctetString(f"port {target}: Gigabit Copper".encode())
        h.kit.put((*column, target), value)


def _drop_port(h: SwitchHass, index: int) -> None:
    for key in [k for k in h.kit.table if k[-1] == index]:
        h.kit.remove(key)


async def test_port_added_later_and_vanished_port(tmp_path) -> None:
    async with switch_hass(tmp_path) as h:
        before = len(h.entities.entities)
        assert h.entity_id(h.port_uid(25, "link")) is None
        _copy_port(h, 2, 25)
        h.advance(30)
        await h.refresh()  # counter poll sees a new interface: static poll at once
        assert h.entity_id(h.port_uid(25, "link")) is not None
        assert len(h.entities.entities) == before + PER_PORT  # no reload needed
        assert _value(h, h.port_uid(25, "link")) == "on"
        assert _value(h, h.port_uid(25, "rx_rate")) == STATE_UNKNOWN  # no baseline
        speed25 = h.entities.async_get(h.entity_id(h.port_uid(25, "speed")))
        assert speed25.disabled_by is er.RegistryEntryDisabler.INTEGRATION
        assert (
            h.state(h.port_uid(25, "link")).attributes["friendly_name"]
            == "TL-SG3424 Port 25 link"
        )

        _drop_port(h, 24)
        h.advance(601)  # the next regular static poll
        await h.refresh()
        assert 24 not in {p["if_index"] for p in h.coordinator.data["ports"]}
        # nothing is deleted; the vanished port is unavailable
        assert len(h.entities.entities) == before + PER_PORT
        assert _value(h, h.port_uid(24, "link")) == STATE_UNAVAILABLE
        assert _value(h, h.port_uid(24, "rx_rate")) == STATE_UNAVAILABLE
        assert _value(h, h.port_uid(2, "link")) == "on"
        assert _value(h, h.device_uid("ports_up")) == "8"  # 7 + port 25


async def test_renumbering_raises_and_clears_a_repairs_issue(tmp_path) -> None:
    async with switch_hass(tmp_path) as h:
        issues = ir.async_get(h.hass)
        issue_id = switch_ports_renumbered_issue_id(ENTRY_ID)
        assert issues.async_get_issue(DOMAIN, issue_id) is None
        name3 = f"{IFX_ENTRY}.1.3"
        h.kit.put(name3, v2c.OctetString(b"port 7: Gigabit Copper"))
        h.advance(601)
        await h.refresh()
        assert h.coordinator.data["renumbered_if_indexes"] == [3]
        issue = issues.async_get_issue(DOMAIN, issue_id)
        assert issue is not None
        assert issue.translation_key == ISSUE_SWITCH_PORTS_RENUMBERED
        assert issue.translation_placeholders == {"switch": TITLE, "if_indexes": "3"}
        assert issue.severity is ir.IssueSeverity.WARNING
        assert not issue.is_fixable and not issue.is_persistent
        # nothing is moved silently: the index's entities are unavailable
        assert _value(h, h.port_uid(3, "link")) == STATE_UNAVAILABLE
        assert _value(h, h.port_uid(2, "link")) == "on"

        h.kit.put(name3, v2c.OctetString(b"port 3: Gigabit Copper"))
        h.advance(601)
        await h.refresh()
        assert issues.async_get_issue(DOMAIN, issue_id) is None
        assert _value(h, h.port_uid(3, "link")) == "off"

        # unload clears an open issue
        h.kit.put(name3, v2c.OctetString(b"port 9: Gigabit Copper"))
        h.advance(601)
        await h.refresh()
        assert issues.async_get_issue(DOMAIN, issue_id) is not None
        await h.unload()
        assert issues.async_get_issue(DOMAIN, issue_id) is None


# --- registry, device, privacy -----------------------------------------------------------


async def test_disabled_by_default_set_and_no_non_ports(tmp_path) -> None:
    async with switch_hass(tmp_path) as h:
        mine = [
            e for e in h.entities.entities.values() if e.config_entry_id == ENTRY_ID
        ]
        disabled = {
            e.unique_id
            for e in mine
            if e.disabled_by is er.RegistryEntryDisabler.INTEGRATION
        }
        enabled = {e.unique_id for e in mine if e.disabled_by is None}
        assert enabled == {
            h.port_uid(i, m) for i in PORTS for m in ENABLED_PORT_METRICS
        } | {h.device_uid(m) for m in ENABLED_DEVICE_METRICS}
        assert disabled == {
            h.port_uid(i, m) for i in PORTS for m in DISABLED_PORT_METRICS
        } | {h.device_uid(m) for m in DISABLED_DEVICE_METRICS}
        assert (len(enabled), len(mine)) == (78, 322)
        for index in (52800, 52801, 52804):
            assert not [e for e in mine if f"_swport_{index}_" in e.unique_id]
        diagnostic = {e.unique_id for e in mine if e.entity_category is not None}
        assert diagnostic == {h.port_uid(i, "admin_state") for i in PORTS} | {
            h.device_uid(m) for m in DISABLED_DEVICE_METRICS | {"loop_protection"}
        }


async def test_device_info_and_no_mac_anywhere(tmp_path) -> None:
    async with switch_hass(tmp_path) as h:
        await h.enable_all()
        devices = dr.async_get(h.hass)
        mine = dr.async_entries_for_config_entry(devices, ENTRY_ID)
        assert len(mine) == 1
        device = mine[0]
        assert device.identifiers == {(DOMAIN, ENTRY_ID)}
        assert device.connections == set()  # no MAC: no merge with client devices
        assert device.name == TITLE
        assert device.manufacturer == "TP-Link"
        assert device.model == "TL-SG3424"
        assert device.sw_version is None
        assert device.configuration_url == f"https://{h.kit.host}"
        registered = [
            e for e in h.entities.entities.values() if e.config_entry_id == ENTRY_ID
        ]
        assert {e.device_id for e in registered} == {device.id}
        states = [h.hass.states.get(e.entity_id) for e in registered]
        assert all(s is not None for s in states)
        text = json.dumps([dict(s.attributes) for s in states], default=str)
        assert not MAC_RE.search(text)
        fields = ("identifiers", "connections", "name", "model", "manufacturer")
        shown = {name: getattr(device, name) for name in fields}
        assert not MAC_RE.search(json.dumps(shown, default=str))


def _info_fields(info: Any) -> dict[str, Any]:
    """The set fields of a DeviceInfo: a dataclass with ``as_dict()`` from
    Core 2026.11 (key access deprecated from 2026.12), a TypedDict before."""
    as_dict = getattr(info, "as_dict", None)
    return dict(as_dict()) if callable(as_dict) else dict(info)


def test_device_info_ipv6_and_missing_values() -> None:
    entry = type(
        "E", (), {"entry_id": "e1", "title": "SW", "data": {"host": "2001:db8::1"}}
    )
    fields = _info_fields(
        switch_entities.switch_device_info(
            entry, {"device": {"model": None, "manufacturer": ""}}
        )
    )
    # unknown values are left out, never passed as None
    assert fields == {
        "identifiers": {(DOMAIN, "e1")},
        "name": "SW",
        "configuration_url": "https://[2001:db8::1]",
    }
    fields = _info_fields(
        switch_entities.switch_device_info(
            entry,
            {"device": {"manufacturer": "TP-Link", "model": "TL-SG3424", "x": 1}},
        )
    )
    assert (fields["manufacturer"], fields["model"]) == ("TP-Link", "TL-SG3424")
    assert "sw_version" not in fields and "connections" not in fields
    entry.data = {"host": "192.0.2.50"}
    fields = _info_fields(switch_entities.switch_device_info(entry, None))
    assert fields["configuration_url"] == "https://192.0.2.50"
    entry.data = {}
    assert "configuration_url" not in _info_fields(
        switch_entities.switch_device_info(entry, None)
    )


class _KeywordOnlyInfo(dict):
    """A DeviceInfo stand-in that fails on every dict-style use after
    construction (deprecated on the dataclass from Core 2026.12)."""

    def _forbidden(self, *args: Any, **kwargs: Any) -> Any:
        raise AssertionError("dict-style access on a DeviceInfo")

    __getitem__ = __setitem__ = __delitem__ = __contains__ = _forbidden
    get = update = setdefault = pop = keys = items = _forbidden


def test_device_info_is_built_with_keywords_only() -> None:
    entry = type(
        "E", (), {"entry_id": "e1", "title": "SW", "data": {"host": "192.0.2.50"}}
    )
    snapshot = {"device": {"manufacturer": "TP-Link", "model": "TL-SG3424"}}
    with patch.object(switch_entities, "DeviceInfo", _KeywordOnlyInfo):
        info = switch_entities.switch_device_info(entry, snapshot)
    assert isinstance(info, _KeywordOnlyInfo)
    assert dict.__len__(info) == 5  # identifiers, name, manufacturer, model, url


async def test_german_names(tmp_path) -> None:
    async with switch_hass(tmp_path, language="de") as h:
        names = {
            uid: h.state(uid).attributes["friendly_name"]
            for uid in (
                h.port_uid(2, "link"),
                h.port_uid(2, "rx_rate"),
                h.port_uid(2, "tx_rate"),
                h.device_uid("reachable"),
                h.device_uid("ports_up"),
            )
        }
        assert sorted(names.values()) == sorted(
            [
                "TL-SG3424 Port 2 Link",
                "TL-SG3424 Port 2 Empfangsrate",
                "TL-SG3424 Port 2 Senderate",
                "TL-SG3424 Erreichbar",
                "TL-SG3424 Ports mit Link",
            ]
        )


# --- options: the poll period ----------------------------------------------------------------


def _next_poll_in(h: SwitchHass) -> float:
    handle = h.coordinator._unsub_refresh.__self__  # TimerHandle.cancel
    return handle.when() - h.hass.loop.time()


@pytest.mark.parametrize(
    ("variant", "option", "expected"),
    [
        ("tl_sg3424_measured", None, 30),
        ("tl_sg3424_measured", 60, 60),
        ("tl_sg3424_measured", 15, 15),
        ("no_ifx", 60, 25),  # only 32-bit counters: capped at 25 s
        ("no_ifx", 20, 20),
    ],
)
async def test_scan_interval_sets_the_poll_period(
    tmp_path, variant: str, option: int | None, expected: int
) -> None:
    options = {} if option is None else {"scan_interval": option}
    async with switch_hass(tmp_path, variant, options=options) as h:
        assert h.coordinator.update_interval.total_seconds() == expected
        assert expected - 1.5 <= _next_poll_in(h) <= expected + 1.5
        await h.refresh()
        assert expected - 1.5 <= _next_poll_in(h) <= expected + 1.5
        if variant == "no_ifx":
            assert _value(h, h.port_uid(2, "link")) == "on"
            await h.enable_all()
            assert _value(h, h.device_uid("counter_width")) == "32_bit"


async def test_unload_leaves_no_listener_or_timer(tmp_path) -> None:
    async with switch_hass(tmp_path) as h:
        coordinator = h.coordinator
        assert coordinator._listeners
        await h.unload()
        assert not coordinator._listeners
        assert coordinator._unsub_refresh is None
        assert not h.platforms


# --- entities never touch the network ----------------------------------------------------


async def test_entities_never_call_the_client(tmp_path) -> None:
    async with switch_hass(tmp_path) as h:
        await h.enable_all()
        calls: list[str] = []

        def forbid(name: str) -> Any:
            def boom(*args: Any, **kwargs: Any) -> Any:
                calls.append(name)
                raise AssertionError(f"entity touched the network: {name}")

            return boom

        targets = {
            "async_poll": forbid("async_poll"),
            "async_poll_private": forbid("async_poll_private"),
            "async_get": forbid("async_get"),
            "async_bulk_walk": forbid("async_bulk_walk"),
            "async_test_connection": forbid("async_test_connection"),
        }
        entities = [e for p in h.platforms.values() for e in p.entities.values()]
        assert len(entities) == 322
        with (
            patch.multiple(snmp_api.SnmpSwitchClient, **targets),
            patch.object(h.hass.loop, "create_datagram_endpoint", forbid("datagram")),
            patch.object(h.hass.loop, "sock_sendto", forbid("sendto")),
        ):
            for entity in entities:
                for name in (
                    "available",
                    "state",
                    "native_value",
                    "is_on",
                    "extra_state_attributes",
                    "device_info",
                    "name",
                    "unique_id",
                ):
                    value = getattr(entity, name, None)
                    assert not inspect.isawaitable(value), (entity, name)
                entity.async_write_ha_state()
            # also while the switch is unreachable
            h.coordinator.data = {**h.coordinator.data, "reachable": False}
            h.coordinator.async_update_listeners()
        assert calls == []


def test_switch_entities_has_no_await_and_no_client() -> None:
    source = (COMPONENT / "switch_entities.py").read_text()
    tree = ast.parse(source)
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Await)]
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
        n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
    }
    assert not names & {"client", "async_poll", "snmp_api", "SnmpSwitchClient"}


# --- pure helpers ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ("up", True),
        ("down", False),
        ("lower_layer_down", False),
        ("not_present", False),
        ("testing", None),
        ("dormant", None),
        ("unknown", None),
        (None, None),
        (1, None),
    ],
)
def test_link_state(state: Any, expected: bool | None) -> None:
    assert switch_entities.link_state({"oper_state": state}) is expected


def test_port_speed_and_label() -> None:
    assert switch_entities.port_speed({"oper_state": "up", "speed_mbps": 100}) == 100
    assert switch_entities.port_speed({"oper_state": "down", "speed_mbps": 100}) is None
    assert switch_entities.port_speed({"oper_state": "up", "speed_mbps": None}) is None
    assert switch_entities.port_speed({"oper_state": "up", "speed_mbps": 0}) is None
    assert switch_entities.port_speed({"oper_state": "up", "speed_mbps": True}) is None
    label = switch_entities.port_label
    assert label({"if_index": 3, "name": "port 3: Gigabit Copper"}) == "3"
    assert label({"if_index": 3, "name": "Port07"}) == "7"
    assert label({"if_index": 9, "name": "Gi1/0/9"}) == "Gi1/0/9"
    assert label({"if_index": 9, "name": None, "descr": "eth9"}) == "eth9"
    assert label({"if_index": 9, "name": "x" * 33}) == "9"
    assert label({"if_index": 9, "name": "  "}) == "9"
    assert label({"if_index": 49153}) == "49153"


def test_ports_up_and_counter_width_rules() -> None:
    up, down = {"oper_state": "up"}, {"oper_state": "down"}
    base = {"counter_polled_at": "t", "incomplete": [], "ports": [up, down, up]}
    assert switch_entities.ports_up(base) == 2
    assert switch_entities.ports_up({**base, "ports": []}) == 0
    assert switch_entities.ports_up({**base, "counter_polled_at": None}) is None
    assert switch_entities.ports_up({**base, "ports": None}) is None
    assert switch_entities.ports_up({**base, "incomplete": None}) is None
    for column in ("ifType", "ifConnectorPresent", "ifOperStatus"):
        assert switch_entities.ports_up({**base, "incomplete": [column]}) is None
    assert switch_entities.ports_up({**base, "incomplete": ["ifInErrors"]}) == 2
    assert (
        switch_entities.ports_up({**base, "ports": [up, {"oper_state": "x"}]}) is None
    )
    width = switch_entities.counter_width
    assert (
        width({"ports": [{"counter_width": 64}, {"counter_width": None}]}) == "64_bit"
    )
    assert width({"ports": [{"counter_width": 32}]}) == "32_bit"
    assert width({"ports": [{"counter_width": 32}, {"counter_width": 64}]}) == "mixed"
    assert width({"ports": [], "device": {"counter_width": 32}}) == "32_bit"
    assert width({"ports": [], "device": {"counter_width": None}}) is None
    assert width({}) is None


def test_counter_and_admin_values() -> None:
    by_key = {d.key: d for d in PORT_SENSORS}
    errors = by_key["in_errors"].value_fn
    assert errors({"counters": {"in_errors": 5}}) == 5
    assert errors({"counters": {"in_errors": None}}) is None
    assert errors({"counters": {"in_errors": -1}}) is None
    assert errors({"counters": {"in_errors": 1.5}}) is None
    assert errors({"counters": None}) is None
    assert by_key["admin_state"].value_fn({"admin_state": "down"}) == "down"
    assert by_key["admin_state"].value_fn({"admin_state": "weird"}) is None
    assert by_key["rx_rate"].value_fn({"rx_bps": 12.5, "tx_bps": 1.0}) == 12.5
    assert by_key["tx_rate"].value_fn({"rx_bps": 12.5, "tx_bps": 1.0}) == 1.0
    assert by_key["rx_rate"].value_fn({"rx_bps": None}) is None
    assert by_key["rx_rate"].value_fn({"rx_bps": "1"}) is None
    device = {d.key: d for d in DEVICE_SENSORS}
    assert device["uptime"].value_fn({"device": {"uptime_s": 12.0}}) == 12.0
    assert device["uptime"].value_fn({"device": None}) is None
    assert device["poll_duration"].value_fn({"device": {"poll_duration_s": 0.5}}) == 0.5
    binary = {d.key: d for d in DEVICE_BINARY_SENSORS}
    # contract 7.5 + 7.11 (1.55.0)
    assert set(binary) == {"reachable", "storm", "loop_detected", "loop_protection"}
    assert binary["reachable"].value_fn({"reachable": True}) is True
    assert binary["reachable"].value_fn({"reachable": False}) is False
    assert binary["reachable"].value_fn({}) is False


# --- translations ------------------------------------------------------------------------


def test_every_translation_key_is_in_all_three_files() -> None:
    files = [
        json.loads((COMPONENT / name).read_text())
        for name in ("strings.json", "translations/en.json", "translations/de.json")
    ]
    groups = {
        "binary_sensor": (PORT_BINARY_SENSORS, DEVICE_BINARY_SENSORS),
        "sensor": (PORT_SENSORS, DEVICE_SENSORS),
    }
    for platform, (port_descs, device_descs) in groups.items():
        for desc in (*port_descs, *device_descs):
            for data in files:
                text = data["entity"][platform][desc.translation_key]["name"]
                assert ("{port}" in text) is (desc in port_descs), desc.key
                for option in getattr(desc, "options", None) or []:
                    assert (
                        option
                        in data["entity"][platform][desc.translation_key]["state"]
                    )
    for data in files:
        issue = data["issues"][ISSUE_SWITCH_PORTS_RENUMBERED]
        assert "{switch}" in issue["title"]
        assert "{if_indexes}" in issue["description"]
