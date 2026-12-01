"""Protection state from the private MIB (``switch_protection``, 1.55.0 W2).

The measured values come from the simulated agent (``tl_sg3424_measured``),
the edge cases from hand-made results.
"""

from __future__ import annotations

import re
from types import SimpleNamespace
from typing import Any

import pytest

from custom_components.openwrt_router.snmp_api import (
    PRIVATE_LOOP_STATE,
    PRIVATE_PROTECTION,
    SnmpSwitchClient,
    SnmpValue,
)
from custom_components.openwrt_router.switch_protection import (
    STORM_CONTROL_KBPS,
    is_loop_text,
    loop_detected,
    no_loop_protection,
    parse_loop_state,
    parse_protection,
    port_map,
    port_number,
)
from tests.snmp_switch_kit import KIT_COMMUNITY, running_switch

PORTS = {n: n for n in range(1, 25)}  # port number -> ifIndex (measured: equal)
LD_ON_PORTS = {8, 9, *range(12, 25)}


def I(value: Any) -> SnmpValue:
    return SnmpValue("integer", value)


def T(text: str | bytes) -> SnmpValue:
    return SnmpValue("octets", text.encode() if isinstance(text, str) else text)


def result(
    scalars: dict[str, SnmpValue] | None = None,
    columns: dict[str, dict[int, SnmpValue]] | None = None,
    *,
    incomplete: tuple[str, ...] = (),
    complete: bool | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        supported=True,
        scalars=scalars or {},
        columns=columns or {},
        incomplete_columns=incomplete,
        complete=not incomplete if complete is None else complete,
    )


GOOD_SCALARS = {
    "loopbackDetectionEnable": I(1),
    "loopbackDetectionInterval": I(30),
    "loopbackDetectionRecoveryTime": I(3),
    "stpEnable": I(0),
    "rstpEnable": I(0),
    "mstpEnable": I(0),
    "stpEnableStatus": I(0),
    "stpMode": I(0),
    "dosDefendGlobalEnable": I(0),
    "dot1dStpTopChanges": SnmpValue("counter32", 4),
}


def ld_columns(on: set[int], ports: int = 24) -> dict[str, dict[int, SnmpValue]]:
    rows = range(1, ports + 1)
    return {
        "loopbackDetectionState": {n: I(1 if n in on else 0) for n in rows},
        "loopbackDetectionProcessMode": {n: I(0) for n in rows},
        "loopbackDetectionRecoverMode": {n: I(0) for n in rows},
        "stormControlBroadCastRate": {n: I(0) for n in rows},
        "stormControlMultiCastRate": {n: I(0) for n in rows},
        "stormControlULRate": {n: I(0) for n in rows},
    }


# --- measured values ----------------------------------------------------------------


async def test_measured_protection_values() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        client = SnmpSwitchClient(kit.host, kit.port, KIT_COMMUNITY, private_pause=0)
        raw = await client.async_poll_private(PRIVATE_PROTECTION)
        raw_loop = await client.async_poll_private(PRIVATE_LOOP_STATE)
    state = parse_protection(raw, PORTS)
    assert state.complete
    assert state.ld_enabled is True
    assert state.ld_interval_s == 30 and state.ld_recovery_intervals == 3
    assert state.stp_enabled is False and state.stp_mode == "off"
    assert state.topology_changes == 0
    assert state.dos_enabled is False
    assert len(state.dos_types) == 8
    assert state.dos_types[0] == {"name": "Land Attack", "enabled": False}
    assert {i for i, p in state.ports.items() if p.ld_enabled} == LD_ON_PORTS
    # measured: the LD ports block the port (port based), the others alert
    assert {i for i, p in state.ports.items() if p.ld_mode == "port_based"} == (
        LD_ON_PORTS
    )
    assert {p.ld_mode for i, p in state.ports.items() if i not in LD_ON_PORTS} == {
        "alert"
    }
    assert {p.ld_recover for p in state.ports.values()} == {"auto"}
    assert all(
        p.storm_control
        == {"broadcast": None, "multicast": None, "unknown_unicast": None}
        and p.storm_control_known
        for p in state.ports.values()
    )
    # R1 does not hold for the measured switch (LD on, 15 ports)
    assert no_loop_protection(state) is False

    loop = parse_loop_state(raw_loop, PORTS)
    assert loop.complete
    assert {p.loop_state for p in loop.ports.values()} == {"---"}
    assert {p.looped for p in loop.ports.values()} == {False}
    assert {p.blocked for p in loop.ports.values()} == {False}
    assert loop_detected(loop) is False


# --- parsing rules ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("---", False),
        ("", False),
        ("  N/A ", False),
        ("n/a", False),
        ("Loop", True),
        ("Blocked", True),
        ("unknown words", True),  # assumption A-2: rather one warning too many
        (None, None),
    ],
)
def test_loop_text(text: str | None, expected: bool | None) -> None:
    assert is_loop_text(text) is expected


def test_loop_state_texts_and_truncation() -> None:
    raw = result(
        columns={
            "loopbackDetectionLoopState": {1: T("---"), 2: T("Loop"), 3: T("x" * 80)},
            "loopbackDetectionBlockState": {1: T("---"), 2: T("Block"), 3: I(1)},
        }
    )
    loop = parse_loop_state(raw, {1: 1, 2: 2, 3: 3})
    assert loop.ports[2].looped is True and loop.ports[2].blocked is True
    assert loop.ports[2].block_state == "Block"
    assert loop.ports[3].loop_state == "x" * 32
    assert loop.ports[3].blocked is None  # INTEGER where text is expected
    assert loop_detected(loop) is True


def test_loop_state_texts_mask_mac_patterns() -> None:
    """Review 5: a MAC in a raw state text never reaches attributes/diagnostics.

    Stand-in MACs only (locally administered 02:...), no real device.
    """
    texts = {
        1: "Loop 02:11:22:33:44:55",
        2: "Block 02-aa-bb-cc-dd-ee",
        3: "host 0211.2233.4455",
        4: "Loop 021122334455",
        5: "Loop from port 3 by 02:11:22:33:44:55",  # MAC crosses the cut
    }
    raw = result(
        columns={
            "loopbackDetectionLoopState": {n: T(s) for n, s in texts.items()},
            "loopbackDetectionBlockState": {n: T("---") for n in texts},
        }
    )
    loop = parse_loop_state(raw, {n: n for n in texts})
    for n in texts:
        state = loop.ports[n].loop_state
        assert state is not None and len(state) <= 32
        assert not re.search(r"02[:.-]?11|02[:.-]?aa|0211", state.lower()), state
        assert loop.ports[n].looped is True  # the rule sees the raw text
    assert loop.ports[1].loop_state.startswith("Loop ")
    assert loop.ports[1].loop_state != texts[1]


def test_cut_off_or_missing_column_is_unknown() -> None:
    raw = result(
        columns={"loopbackDetectionLoopState": {1: T("Loop")}},
        incomplete=("loopbackDetectionLoopState",),
    )
    loop = parse_loop_state(raw, {1: 1})
    assert loop.ports[1].looped is None and loop.ports[1].blocked is None
    assert loop_detected(loop) is None
    assert loop_detected(None) is None


def test_unmapped_rows_are_ignored_and_ifindex_used() -> None:
    raw = result(columns={"loopbackDetectionLoopState": {1: T("Loop"), 9: T("Loop")}})
    loop = parse_loop_state(raw, {1: 49153})
    assert set(loop.ports) == {49153}
    assert loop.ports[49153].looped is True


def test_storm_control_levels() -> None:
    cols = ld_columns(set(), ports=3)
    cols["stormControlBroadCastRate"] = {1: I(1), 2: I(11), 3: I(12)}
    state = parse_protection(result(GOOD_SCALARS, cols), {1: 1, 2: 2, 3: 3})
    assert state.ports[1].storm_control["broadcast"] == 128
    assert state.ports[2].storm_control["broadcast"] == STORM_CONTROL_KBPS[11] == 50000
    assert state.ports[3].storm_control["broadcast"] is None  # out of range
    assert state.ports[3].storm_control_known is False
    assert state.ports[1].storm_control["multicast"] is None  # level 0 = off


@pytest.mark.parametrize(
    ("scalars", "enabled", "mode"),
    [
        ({"stpEnableStatus": I(1), "stpMode": I(2)}, True, "rstp"),
        ({"stpEnable": I(1), "stpMode": I(3)}, True, "mstp"),
        ({"stpEnableStatus": I(1), "stpMode": I(9)}, True, None),
        ({"stpEnableStatus": I(1)}, True, None),
        ({"stpEnableStatus": I(0)}, None, None),  # the other three unknown
        ({"stpEnableStatus": SnmpValue("octets", b"1")}, None, None),
    ],
)
def test_stp_values(
    scalars: dict[str, SnmpValue], enabled: bool | None, mode: str | None
) -> None:
    state = parse_protection(result(scalars), {})
    assert state.stp_enabled is enabled
    assert state.stp_mode == mode


def test_wrong_kinds_and_ranges_are_none() -> None:
    scalars = {
        "loopbackDetectionEnable": I(2),
        "loopbackDetectionInterval": SnmpValue("gauge32", 30),
        "dot1dStpTopChanges": I(5),  # must be Counter32
    }
    state = parse_protection(result(scalars), {})
    assert state.ld_enabled is None
    assert state.ld_interval_s is None
    assert state.topology_changes is None


# --- R1 -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ld_global", "ld_ports", "stp", "expected"),
    [
        (1, {8}, 0, False),  # LD on a port, STP off: protected
        (0, {8}, 0, True),  # LD off globally
        (1, set(), 0, True),  # LD on, but on no port
        (1, set(), 1, False),  # STP on
        (0, set(), 1, False),
    ],
)
def test_r1(ld_global: int, ld_ports: set[int], stp: int, expected: bool) -> None:
    scalars = {
        **GOOD_SCALARS,
        "loopbackDetectionEnable": I(ld_global),
        "stpEnableStatus": I(stp),
    }
    state = parse_protection(result(scalars, ld_columns(ld_ports)), PORTS)
    assert no_loop_protection(state) is expected


def test_r1_unknown_when_a_value_is_missing() -> None:
    scalars = dict(GOOD_SCALARS)
    del scalars["stpEnableStatus"]
    state = parse_protection(result(scalars, ld_columns(set())), PORTS)
    assert no_loop_protection(state) is None
    # LD column cut off and LD global on: "on no port" is unknown
    cols = ld_columns(set())
    state = parse_protection(
        result(GOOD_SCALARS, cols, incomplete=("loopbackDetectionState",)), PORTS
    )
    assert no_loop_protection(state) is None
    # ... but LD off globally decides it alone
    scalars = {**GOOD_SCALARS, "loopbackDetectionEnable": I(0)}
    state = parse_protection(
        result(scalars, cols, incomplete=("loopbackDetectionState",)), PORTS
    )
    assert no_loop_protection(state) is True
    assert no_loop_protection(None) is None


# --- port numbers -------------------------------------------------------------------


def test_port_number_and_map() -> None:
    assert port_number("port 2: Gigabit Copper") == 2
    assert port_number("Port12") == 12
    assert port_number("Vlan-interface10") is None
    assert port_number(None) is None
    pairs = [
        (1, "port 1: Gigabit Copper"),
        (2, "port 2: Gigabit Copper"),
        (3, "port 2: duplicate"),
        (4, "uplink"),
        (5, None),
    ]
    assert port_map(pairs) == {1: 1}
