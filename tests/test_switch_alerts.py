"""Storm event and Repairs issues R1-R3 of a managed switch (1.55.0, package W4).

The storm, loop and protection paths run in a real Home Assistant core
against the simulated switch (``switch_hass_kit``, variant
``tl_sg3424_measured``); the kit's packet counters and private objects are
changed between refreshes. R3 and the edge cases of ``SwitchAlerts`` run on
hand-made snapshots. Nothing here talks to a real switch.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from pysnmp.proto.api import v2c
from switch_hass_kit import ENTRY_ID, TITLE, SwitchHass, switch_hass

from custom_components.openwrt_router import diagnostics
from custom_components.openwrt_router.const import DOMAIN
from custom_components.openwrt_router.switch_alerts import (
    ISSUE_LOOP_DETECTED,
    ISSUE_NO_LOOP_PROTECTION,
    ISSUE_PRIVATE_SUSPENDED,
    STORM_EVENT,
    SwitchAlerts,
    alert_issue_id,
)
from tests.snmp_switch_kit import IFX_ENTRY, KIT_COMMUNITY, LD_PORT_ENTRY, TPLINK

LD_ENABLE = f"{TPLINK}.2.1.5.1.0"  # loopbackDetectionEnable (scalar)
PAYLOAD_KEYS = {
    "entry_id",
    "type",
    "if_index",
    "port",
    "kinds",
    "rate_pps",
    "thresholds",
}
_MAC = re.compile(r"([0-9a-f]{2}[:-]){5}[0-9a-f]{2}")


def _value(h: SwitchHass, uid: str) -> str:
    state = h.state(uid)
    assert state is not None, uid
    return state.state


def _add_packets(
    h: SwitchHass, if_index: int, *, bcast: int = 0, mcast: int = 0
) -> None:
    """Advance one port's in-broadcast/-multicast counters (64 and 32 bit)."""
    for col64, col32, delta in ((9, 3, bcast), (8, 2, mcast)):
        for column, mod, kind in (
            (col64, 2**64, v2c.Counter64),
            (col32, 2**32, v2c.Counter32),
        ):
            key = f"{IFX_ENTRY}.{column}.{if_index}"
            old = h.kit.table.get(tuple(int(p) for p in key.split(".")))
            if old is not None:
                h.kit.put(key, kind((int(old) + delta) % mod))


async def _window(h: SwitchHass, seconds: float = 30.0, **packets: int) -> None:
    h.advance(seconds)
    if packets:
        _add_packets(h, 2, **packets)
    await h.refresh()


def _events(hass: HomeAssistant) -> list[dict[str, Any]]:
    seen: list[dict[str, Any]] = []

    @callback
    def _listener(event: Event) -> None:
        seen.append(dict(event.data))

    hass.bus.async_listen(STORM_EVENT, _listener)
    return seen


def _private_text(payload: Any, h: SwitchHass) -> None:
    text = json.dumps(payload).lower()
    assert KIT_COMMUNITY.lower() not in text
    assert h.kit.host not in text
    assert not _MAC.search(text)


# --- storm event in a real core ------------------------------------------------------


async def test_storm_event_started_and_ended(tmp_path) -> None:
    async with switch_hass(tmp_path) as h:
        events = _events(h.hass)
        await _window(h, bcast=0)  # first window with rates: calm
        assert _value(h, h.device_uid("storm")) == "off"

        await _window(h, bcast=2000 * 30)  # on, 30 s: not yet a storm
        assert events == []
        await _window(h, bcast=2000 * 30)  # on for 60 s: storm
        await h.hass.async_block_till_done()
        assert [e["type"] for e in events] == ["started"]
        started = events[0]
        assert set(started) == PAYLOAD_KEYS
        assert started["entry_id"] == ENTRY_ID
        assert started["if_index"] == 2
        assert started["port"] == "2"
        assert started["kinds"] == ["broadcast"]
        assert started["rate_pps"]["broadcast"] == pytest.approx(2000.0)
        assert started["rate_pps"]["multicast"] == 0.0
        assert started["thresholds"] == {"broadcast": 1000.0, "multicast": 5000.0}
        _private_text(started, h)
        assert _value(h, h.device_uid("storm")) == "on"

        # still a storm: no second "started"
        await _window(h, bcast=2000 * 30)
        assert len(events) == 1

        for _ in range(5):  # 150 s calm: not yet over
            await _window(h, bcast=10 * 30)
        assert len(events) == 1
        assert _value(h, h.device_uid("storm")) == "on"
        await _window(h, bcast=10 * 30)  # 180 s calm
        assert [e["type"] for e in events] == ["started", "ended"]
        ended = events[1]
        assert set(ended) == PAYLOAD_KEYS
        assert ended["kinds"] == ["broadcast"]  # what the storm was
        assert ended["rate_pps"]["broadcast"] == pytest.approx(10.0)
        _private_text(ended, h)
        assert _value(h, h.device_uid("storm")) == "off"


async def test_storm_through_a_switch_restart_is_one_storm(tmp_path) -> None:
    """Review 1: on -> restart -> storm windows: no "ended", no 2nd "started"."""
    async with switch_hass(tmp_path) as h:
        events = _events(h.hass)
        seen: list[str] = []
        for _ in range(3):
            await _window(h, bcast=2000 * 30)
        assert [e["type"] for e in events] == ["started"]
        h.uptime = 100 * 60  # the switch restarted a minute ago
        await _window(h, bcast=2000 * 30)
        seen.append(_value(h, h.device_uid("storm")))
        for _ in range(3):
            await _window(h, bcast=2000 * 30)
            seen.append(_value(h, h.device_uid("storm")))
        assert [e["type"] for e in events] == ["started"]
        assert "off" not in seen
        assert seen[0] == "unknown"  # the restart was seen
        assert seen[-1] == "on"


async def test_storm_start_reads_the_loop_state_at_once(tmp_path) -> None:
    loop_col = f"{LD_PORT_ENTRY}.5"
    async with switch_hass(tmp_path) as h:
        await _window(h, bcast=0)  # loop_state (2nd refresh)
        await _window(h, bcast=0)  # protection
        sent = len(h.kit.requests)
        await _window(h, bcast=2000 * 30)
        await _window(h, bcast=2000 * 30)  # storm starts -> loop state now
        assert any(
            any(oid.startswith(loop_col) for oid in r.oids)
            for r in h.kit.requests[sent:]
        )


# --- R2 loop detected / R1 no protection in a real core ------------------------------


async def test_loop_detected_raises_updates_and_clears(tmp_path) -> None:
    issues_id = alert_issue_id(ISSUE_LOOP_DETECTED, ENTRY_ID)
    loop14 = f"{LD_PORT_ENTRY}.5.14"
    async with switch_hass(tmp_path) as h:
        issues = ir.async_get(h.hass)
        h.kit.put(loop14, v2c.OctetString(b"Loop"))
        await _window(h)  # 2nd refresh: loop_state
        issue = issues.async_get_issue(DOMAIN, issues_id)
        assert issue is not None
        assert issue.translation_key == ISSUE_LOOP_DETECTED
        assert issue.severity is ir.IssueSeverity.WARNING
        assert not issue.is_fixable and not issue.is_persistent
        # the process mode is not read yet: nothing known as blocked
        assert issue.translation_placeholders == {
            "switch": TITLE,
            "ports": "14",
            "blocked_ports": "-",
        }
        assert _value(h, h.device_uid("loop_detected")) == "on"

        await _window(h)  # 3rd refresh: protection (port 14 is port_based)
        issue = issues.async_get_issue(DOMAIN, issues_id)
        assert issue is not None
        assert issue.translation_placeholders["blocked_ports"] == "14"

        h.kit.put(loop14, v2c.OctetString(b"---"))
        await _window(h, 121)
        assert issues.async_get_issue(DOMAIN, issues_id) is None
        assert _value(h, h.device_uid("loop_detected")) == "off"

        h.kit.put(loop14, v2c.OctetString(b"Loop"))
        await _window(h, 121)
        assert issues.async_get_issue(DOMAIN, issues_id) is not None
        await h.unload()
        assert issues.async_get_issue(DOMAIN, issues_id) is None


async def test_no_loop_protection_raises_and_clears(tmp_path) -> None:
    issue_id = alert_issue_id(ISSUE_NO_LOOP_PROTECTION, ENTRY_ID)
    async with switch_hass(tmp_path) as h:
        issues = ir.async_get(h.hass)
        await _window(h)  # loop_state
        await _window(h)  # protection: loopback detection on
        assert issues.async_get_issue(DOMAIN, issue_id) is None
        assert _value(h, h.device_uid("loop_protection")) == "on"

        h.kit.put(LD_ENABLE, v2c.Integer(0))  # and STP is off on this switch
        await _window(h, 601)  # both due: loop_state goes first
        await _window(h)  # then protection
        issue = issues.async_get_issue(DOMAIN, issue_id)
        assert issue is not None
        assert issue.translation_key == ISSUE_NO_LOOP_PROTECTION
        assert issue.translation_placeholders == {"switch": TITLE}
        assert _value(h, h.device_uid("loop_protection")) == "off"

        h.kit.put(LD_ENABLE, v2c.Integer(1))
        await _window(h, 601)
        await _window(h)
        assert issues.async_get_issue(DOMAIN, issue_id) is None


async def test_values_of_the_new_entities(tmp_path) -> None:
    async with switch_hass(tmp_path) as h:
        await h.enable_all()
        # before the private polls: the profile entities are unknown
        assert _value(h, h.device_uid("stp_mode")) == "unknown"
        assert _value(h, h.port_uid(14, "loop")) == "unknown"
        h.kit.put(f"{LD_PORT_ENTRY}.5.14", v2c.OctetString(b"Loop"))
        await _window(h, bcast=300 * 30, mcast=40 * 30)  # loop_state
        await _window(h, bcast=300 * 30, mcast=40 * 30)  # protection
        assert float(_value(h, h.port_uid(2, "in_bcast_rate"))) == pytest.approx(300)
        assert float(_value(h, h.port_uid(2, "in_mcast_rate"))) == pytest.approx(40)
        assert _value(h, h.port_uid(2, "storm")) == "off"
        assert _value(h, h.port_uid(14, "loop")) == "on"
        assert _value(h, h.port_uid(2, "loop")) == "off"
        assert _value(h, h.device_uid("stp_mode")) == "off"
        assert _value(h, h.device_uid("stp_topology_changes")) == "0"
        assert _value(h, h.device_uid("loop_protection")) == "on"
        attrs = h.state(h.device_uid("loop_detected")).attributes
        _private_text(dict(attrs), h)


async def test_diagnostics_show_protection_without_secrets(tmp_path) -> None:
    async with switch_hass(tmp_path) as h:
        # a stand-in MAC in the raw text (review 5): masked before output
        h.kit.put(f"{LD_PORT_ENTRY}.5.14", v2c.OctetString(b"Loop 02:11:22:33:44:55"))
        await _window(h)
        await _window(h)
        attrs = dict(h.state(h.device_uid("loop_detected")).attributes)
        dump = await diagnostics.async_get_config_entry_diagnostics(h.hass, h.entry)
    _private_text(attrs, h)
    snapshot = dump["snapshot"]
    assert snapshot["device"]["private_profile"] == "tplink_sg3424"
    assert snapshot["protection"]["loop_detected"] is True
    assert snapshot["protection"]["no_loop_protection"] is False
    assert snapshot["protection"]["loop_if_indexes"] == [14]
    port14 = next(p for p in snapshot["ports"] if p["if_index"] == 14)
    assert port14["protection"]["ld_mode"] == "port_based"
    assert "storm" in port14 and "in_bcast_pps" in port14
    text = json.dumps(dump).lower()
    assert KIT_COMMUNITY.lower() not in text
    assert "127.0.0.1" not in text
    assert not _MAC.search(text)


# --- SwitchAlerts on hand-made snapshots ----------------------------------------------


class _Hass:
    """Just enough of HomeAssistant for SwitchAlerts (bus + issues patched)."""

    def __init__(self) -> None:
        self.fired: list[tuple[str, dict[str, Any]]] = []
        self.bus = self

    def async_fire(self, event_type: str, data: dict[str, Any]) -> None:
        self.fired.append((event_type, data))


@pytest.fixture
def alerts(monkeypatch: pytest.MonkeyPatch) -> tuple[SwitchAlerts, _Hass, dict]:
    from custom_components.openwrt_router import switch_alerts

    hass = _Hass()
    open_issues: dict[str, dict[str, Any]] = {}

    def raise_issue(_hass, issue_id, key, severity, placeholders) -> None:
        assert severity is ir.IssueSeverity.WARNING
        open_issues[issue_id] = {"key": key, **placeholders}

    def clear_issue(_hass, issue_id) -> None:
        open_issues.pop(issue_id, None)

    monkeypatch.setattr(switch_alerts, "async_raise_issue", raise_issue)
    monkeypatch.setattr(switch_alerts, "async_clear_issue", clear_issue)
    return SwitchAlerts(hass, "E1", "SW"), hass, open_issues


def _snap(**protection: Any) -> dict[str, Any]:
    return {"ports": [], "protection": protection}


def test_r3_suspended_private_poll(alerts) -> None:
    sa, _, issues = alerts
    r3 = alert_issue_id(ISSUE_PRIVATE_SUSPENDED, "E1")
    sa.async_update(_snap(kinds={"loop_state": "ok", "protection": "suspended"}))
    assert issues[r3] == {
        "key": ISSUE_PRIVATE_SUSPENDED,
        "switch": "SW",
        "kinds": "protection",
    }
    sa.async_update(_snap(kinds={"loop_state": "suspended", "protection": "suspended"}))
    assert issues[r3]["kinds"] == "loop_state, protection"
    sa.async_update(_snap())  # no kinds known: unchanged
    assert r3 in issues
    sa.async_update(_snap(kinds={"loop_state": "ok", "protection": "unsupported"}))
    assert r3 not in issues


def test_r3_suspended_mac_table_poll(alerts) -> None:
    """1.57.0: a suspended MAC table kind raises R3 as well."""
    sa, _, issues = alerts
    r3 = alert_issue_id(ISSUE_PRIVATE_SUSPENDED, "E1")
    snap = _snap(kinds={"loop_state": "ok", "protection": "ok"})
    snap["fdb"] = {"status": "suspended"}
    sa.async_update(snap)
    assert issues[r3]["kinds"] == "fdb"
    snap["fdb"] = {"status": "ok"}
    sa.async_update(snap)
    assert r3 not in issues


def test_unknown_changes_nothing_and_clear_closes_all(alerts) -> None:
    sa, _, issues = alerts
    sa.async_update(_snap(no_loop_protection=True, loop_detected=True))
    assert set(issues) == {
        alert_issue_id(ISSUE_NO_LOOP_PROTECTION, "E1"),
        alert_issue_id(ISSUE_LOOP_DETECTED, "E1"),
    }
    sa.async_update(_snap(no_loop_protection=None, loop_detected=None))
    assert len(issues) == 2  # unknown keeps an open issue
    sa.async_clear()
    assert issues == {}
    sa.async_update(_snap(no_loop_protection=False, loop_detected=False))
    assert issues == {}


def test_loop_placeholders_list_unknown_ports_by_if_index(alerts) -> None:
    sa, _, issues = alerts
    data = {
        "ports": [
            {"if_index": 3, "name": "port 3: x", "protection": {"blocked": True}},
            {"if_index": 4, "name": "port 4: x", "protection": {"ld_mode": "alert"}},
        ],
        "protection": {"loop_detected": True, "loop_if_indexes": [3, 4, 99, "x"]},
    }
    sa.async_update(data)
    placeholders = issues[alert_issue_id(ISSUE_LOOP_DETECTED, "E1")]
    assert placeholders["ports"] == "3, 4, 99"
    assert placeholders["blocked_ports"] == "3"


def _port(active: Any, kinds: list[str] | None = None) -> dict[str, Any]:
    return {
        "if_index": 5,
        "name": "port 5: x",
        "in_bcast_pps": 1500,
        "in_mcast_pps": None,
        "storm": {"active": active, "kinds": kinds or []},
    }


def test_storm_edges(alerts) -> None:
    sa, hass, _ = alerts
    sa.async_update({"ports": [_port(False)]})  # first known: calm, no event
    sa.async_update({"ports": [_port(None)]})  # unknown: nothing
    assert hass.fired == []
    sa.async_update({"ports": [_port(True, ["broadcast"])]})
    sa.async_update({"ports": [_port(None)]})  # unknown in between
    sa.async_update({"ports": [_port(True, [])]})  # same state, no kinds
    assert [d["type"] for _, d in hass.fired] == ["started"]
    payload = hass.fired[0][1]
    assert payload["rate_pps"] == {"broadcast": 1500.0, "multicast": None}
    assert payload["thresholds"] == {"broadcast": None, "multicast": None}
    sa.async_update({"ports": [_port(False)]})
    assert [d["type"] for _, d in hass.fired] == ["started", "ended"]
    assert hass.fired[1][1]["kinds"] == ["broadcast"]
    assert {name for name, _ in hass.fired} == {STORM_EVENT}


def test_first_known_storm_is_a_start_and_junk_is_ignored(alerts) -> None:
    sa, hass, _ = alerts
    sa.async_update(None)
    sa.async_update({"ports": ["x", {"if_index": "5"}, {"if_index": 5}]})
    assert hass.fired == []
    sa.async_update({"ports": [_port(True, ["multicast"])]})
    assert [d["type"] for _, d in hass.fired] == ["started"]
    assert hass.fired[0][1]["kinds"] == ["multicast"]
