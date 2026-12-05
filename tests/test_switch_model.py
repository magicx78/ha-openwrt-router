"""Tests for the pure port model ``switch_model.py`` (managed switch, package 2).

The model gets raw ``SnmpPollResult`` objects as ``snmp_api.py`` delivers
them and turns them into the snapshot of contract section 7.3
(``docs/plans/2026-11-30-managed-switch.md``). Rule under test everywhere:
truth or unknown. Unknown is ``None``, never ``0`` and never ``""``.

The polls here are built by hand (no network). Times are injected: ``mono``
is the caller's monotonic clock in seconds, ``wall`` an aware UTC datetime.
"""

from __future__ import annotations

import json
import math
import random
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

import pytest

from custom_components.openwrt_router import switch_model
from custom_components.openwrt_router.snmp_api import SnmpPollResult, SnmpValue
from custom_components.openwrt_router.switch_model import (
    MAX_32BIT_GAP_UNKNOWN_SPEED_S,
    MAX_RATE_WINDOW_S,
    SwitchModel,
)

T0 = datetime(2026, 11, 30, 12, 0, 0, tzinfo=UTC)
MAC1 = bytes.fromhex("c04a00a1b2c3")


def V(kind: str, value: Any) -> SnmpValue:
    return SnmpValue(kind, value)


def octets(text: str | bytes) -> SnmpValue:
    return V("octets", text.encode() if isinstance(text, str) else text)


def static_poll(
    n: int = 4,
    *,
    if_types: dict[int, int] | None = None,
    names: dict[int, str] | None = None,
    if_speed: dict[int, int] | None = None,
    high_speed: dict[int, int] | None = None,
    macs: dict[int, bytes] | None = None,
    bridge: SnmpValue | None = None,
    sys_name: str = "TL-SG3424",
    sys_descr: str = "24G Managed Switch",
    sys_object_id: str | None = "1.3.6.1.4.1.11863.1.1.3",
    incomplete: tuple[str, ...] = (),
    truncated: bool | None = None,
    with_ifx: bool = True,
    connector: dict[int, int] | None = None,
) -> SnmpPollResult:
    idx = range(1, n + 1)
    types = if_types if if_types is not None else {i: 6 for i in idx}
    nm = names if names is not None else {i: f"port {i}: Gigabit Copper" for i in idx}
    spd = if_speed if if_speed is not None else {i: 0 for i in idx}
    hs = high_speed if high_speed is not None else {i: 1000 for i in idx}
    mc = macs if macs is not None else {i: MAC1[:5] + bytes([i]) for i in idx}
    system: dict[str, SnmpValue] = {
        "sysDescr": octets(sys_descr),
        "sysName": octets(sys_name),
        "sysUpTime": V("timeticks", 100),
    }
    if sys_object_id is not None:
        system["sysObjectID"] = V("oid", sys_object_id)
    if_table = {
        "ifDescr": {i: octets(f"descr {i}") for i in types},
        "ifType": {i: V("integer", t) for i, t in types.items()},
        "ifSpeed": {i: V("gauge32", s) for i, s in spd.items()},
        "ifPhysAddress": {i: octets(m) for i, m in mc.items()},
    }
    if_x_table = (
        {
            "ifName": {i: octets(s) for i, s in nm.items()},
            "ifHighSpeed": {i: V("gauge32", s) for i, s in hs.items()},
            "ifAlias": {i: octets("") for i in types},
        }
        if with_ifx
        else {}
    )
    if connector is not None:
        if_x_table["ifConnectorPresent"] = {
            i: V("integer", c) for i, c in connector.items()
        }
    return SnmpPollResult(
        static=True,
        system=system,
        if_number=V("integer", len(types)),
        if_table=if_table,
        if_x_table=if_x_table,
        bridge_address=bridge if bridge is not None else octets(MAC1),
        has_hc_counters=None,
        octet_width={},
        incomplete_columns=incomplete,
        varbinds=100,
        requests=5,
        truncated=bool(incomplete) if truncated is None else truncated,
        duration=0.2,
    )


def counter_poll(
    uptime_s: float | None,
    traffic: dict[int, tuple[int, int]],
    *,
    width: int = 64,
    widths: dict[int, int] | None = None,
    oper: dict[int, int] | None = None,
    admin: dict[int, int] | None = None,
    errors: dict[int, int] | None = None,
    incomplete: tuple[str, ...] = (),
    truncated: bool | None = None,
    kind: str | None = None,
    duration: float = 0.3,
) -> SnmpPollResult:
    w = widths if widths is not None else {i: width for i in traffic}
    k64 = kind or "counter64"
    k32 = kind or "counter32"
    if_table: dict[str, dict[int, SnmpValue]] = {
        "ifAdminStatus": {i: V("integer", (admin or {}).get(i, 1)) for i in traffic},
        "ifOperStatus": {i: V("integer", (oper or {}).get(i, 1)) for i in traffic},
        "ifInDiscards": {i: V("counter32", 1) for i in traffic},
        "ifInErrors": {i: V("counter32", (errors or {}).get(i, 0)) for i in traffic},
        "ifOutDiscards": {i: V("counter32", 2) for i in traffic},
        "ifOutErrors": {i: V("counter32", 3) for i in traffic},
    }
    if_x_table: dict[str, dict[int, SnmpValue]] = {}
    in64 = {i: V(k64, v[0]) for i, v in traffic.items() if w.get(i) == 64}
    out64 = {i: V(k64, v[1]) for i, v in traffic.items() if w.get(i) == 64}
    in32 = {i: V(k32, v[0]) for i, v in traffic.items() if w.get(i) == 32}
    out32 = {i: V(k32, v[1]) for i, v in traffic.items() if w.get(i) == 32}
    if in64:
        if_x_table = {"ifHCInOctets": in64, "ifHCOutOctets": out64}
    if in32:
        if_table["ifInOctets"] = in32
        if_table["ifOutOctets"] = out32
    system = {}
    if uptime_s is not None:
        system["sysUpTime"] = V("timeticks", round(uptime_s * 100))
    return SnmpPollResult(
        static=False,
        system=system,
        if_number=None,
        if_table=if_table,
        if_x_table=if_x_table,
        bridge_address=None,
        has_hc_counters=width == 64,
        octet_width=dict(w),
        incomplete_columns=incomplete,
        varbinds=100,
        requests=5,
        truncated=bool(incomplete) if truncated is None else truncated,
        duration=duration,
    )


def model_with_static(**kwargs: Any) -> SwitchModel:
    model = SwitchModel("entry1", "10.0.0.2")
    model.apply_static(static_poll(**kwargs), mono=0.0, wall=T0)
    return model


def poll(model: SwitchModel, t: float, result: SnmpPollResult) -> Any:
    return model.apply_counter(result, mono=t, wall=T0 + timedelta(seconds=10))


def port(snapshot: dict[str, Any], if_index: int) -> dict[str, Any]:
    return next(p for p in snapshot["ports"] if p["if_index"] == if_index)


# --- rates --------------------------------------------------------------------


def test_hc_counter_delta() -> None:
    model = model_with_static()
    poll(model, 100.0, counter_poll(1000.0, {1: (10_000, 20_000)}))
    first = port(model.snapshot(), 1)
    assert first["rx_bps"] is None and first["tx_bps"] is None  # first poll
    poll(model, 130.0, counter_poll(1030.0, {1: (10_000 + 3_000_000, 20_000 + 30)}))
    snap = model.snapshot()
    p1 = port(snap, 1)
    assert p1["rx_bps"] == pytest.approx(3_000_000 * 8 / 30)
    assert p1["tx_bps"] == pytest.approx(30 * 8 / 30)
    assert p1["counters"]["in_octets"] == 3_010_000
    assert p1["counter_width"] == 64
    assert snap["device"]["counter_width"] == 64
    assert snap["complete"] is True


def test_hc_counter_backwards_is_unknown() -> None:
    model = model_with_static()
    poll(model, 0.0, counter_poll(1000.0, {1: (10_000, 20_000)}))
    poll(model, 30.0, counter_poll(1030.0, {1: (9_999, 20_100)}))
    p1 = port(model.snapshot(), 1)
    assert p1["rx_bps"] is None
    assert p1["tx_bps"] == pytest.approx(100 * 8 / 30)


def test_32bit_single_wrap() -> None:
    model = model_with_static()  # ifHighSpeed 1000
    start = 2**32 - 1_000
    poll(model, 0.0, counter_poll(500.0, {1: (start, 5)}, width=32))
    poll(model, 30.0, counter_poll(530.0, {1: (4_000, 5)}, width=32))
    snap = model.snapshot()
    p1 = port(snap, 1)
    assert p1["rx_bps"] == pytest.approx(5_000 * 8 / 30)
    assert p1["tx_bps"] == 0.0
    assert p1["counter_width"] == 32
    assert snap["device"]["counter_width"] == 32


def test_32bit_unknown_speed_uses_one_gigabit_bound() -> None:
    # Speed unknown (0, e.g. a down port): only gaps up to 34.36 s.
    model = model_with_static(high_speed={1: 0, 2: 0}, n=2)
    poll(model, 0.0, counter_poll(500.0, {1: (0, 0), 2: (0, 0)}, width=32))
    poll(model, 34.0, counter_poll(534.0, {1: (100, 0), 2: (0, 0)}, width=32))
    assert port(model.snapshot(), 1)["rx_bps"] == pytest.approx(800 / 34)
    poll(model, 68.5, counter_poll(568.5, {1: (200, 0), 2: (0, 0)}, width=32))
    assert port(model.snapshot(), 1)["rx_bps"] is None
    assert 34.3 < MAX_32BIT_GAP_UNKNOWN_SPEED_S < 34.4


def test_gap_too_long_rate_unknown() -> None:
    # P2-3: the wrap bound uses max(known speed, 1 Gbit/s). A port that says
    # 100 Mbit/s still gets only 34.36 s (a wrong low ifSpeed must not make a
    # double wrap look provable); its speed stays the absurd-rate ceiling.
    model = model_with_static(high_speed={1: 100, 2: 100}, n=2)
    poll(model, 0.0, counter_poll(10.0, {1: (0, 0), 2: (0, 0)}, width=32))
    poll(model, 30.0, counter_poll(40.0, {1: (1_000, 0), 2: (0, 0)}, width=32))
    assert port(model.snapshot(), 1)["rx_bps"] == pytest.approx(8_000 / 30)
    poll(model, 70.0, counter_poll(80.0, {1: (2_000, 0), 2: (0, 0)}, width=32))
    assert port(model.snapshot(), 1)["rx_bps"] is None  # 40 s > 34.36 s
    # 2 x 100 Mbit/s worth of bytes in 30 s: above 1.5 x 100 Mbit/s -> None.
    poll(
        model,
        100.0,
        counter_poll(110.0, {1: (2_000 + 750_000_000, 0), 2: (0, 0)}, width=32),
    )
    assert port(model.snapshot(), 1)["rx_bps"] is None
    # 64-bit counters across the same gap stay provable.
    model64 = model_with_static(high_speed={1: 100, 2: 100}, n=2)
    poll(model64, 0.0, counter_poll(10.0, {1: (0, 0), 2: (0, 0)}))
    poll(model64, 400.0, counter_poll(410.0, {1: (4_000, 0), 2: (0, 0)}))
    assert port(model64.snapshot(), 1)["rx_bps"] == pytest.approx(80.0)


def test_window_longer_than_max_is_unknown() -> None:
    model = model_with_static()
    poll(model, 0.0, counter_poll(10.0, {1: (0, 0)}))
    gap = MAX_RATE_WINDOW_S + 1
    poll(model, gap, counter_poll(10.0 + gap, {1: (1_000, 0)}))
    assert port(model.snapshot(), 1)["rx_bps"] is None


@pytest.mark.parametrize("delta_t", [0.0, -5.0, math.nan, math.inf])
def test_elapsed_not_positive_is_unknown(delta_t: float) -> None:
    model = model_with_static()
    poll(model, 50.0, counter_poll(10.0, {1: (0, 0)}))
    poll(model, 50.0 + delta_t, counter_poll(10.0, {1: (1_000, 0)}))
    assert port(model.snapshot(), 1)["rx_bps"] is None


def test_uptime_reset_rates_unknown() -> None:
    model = model_with_static()
    poll(model, 0.0, counter_poll(5000.0, {1: (10_000, 0)}))
    outcome = poll(model, 30.0, counter_poll(12.0, {1: (20_000, 0)}))
    assert outcome.reboot is True
    p1 = port(model.snapshot(), 1)
    assert p1["rx_bps"] is None and p1["tx_bps"] is None
    # The next poll after the reboot has a fresh baseline again.
    outcome = poll(model, 60.0, counter_poll(42.0, {1: (20_300, 0)}))
    assert outcome.reboot is False
    assert port(model.snapshot(), 1)["rx_bps"] == pytest.approx(80.0)


def test_uptime_jump_inconsistent_with_clock_is_reboot() -> None:
    # Rebooted during a long gap: uptime went up, but by much less than time.
    model = model_with_static()
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0)}))
    outcome = poll(model, 300.0, counter_poll(160.0, {1: (1_000, 0)}))
    assert outcome.reboot is True
    assert port(model.snapshot(), 1)["rx_bps"] is None
    # Uptime running much faster than the clock is just as impossible.
    model2 = model_with_static()
    poll(model2, 0.0, counter_poll(100.0, {1: (0, 0)}))
    assert poll(model2, 30.0, counter_poll(400.0, {1: (1_000, 0)})).reboot is True
    # Small jitter is fine.
    model3 = model_with_static()
    poll(model3, 0.0, counter_poll(100.0, {1: (0, 0)}))
    assert poll(model3, 30.0, counter_poll(131.5, {1: (1_000, 0)})).reboot is False
    assert port(model3.snapshot(), 1)["rx_bps"] == pytest.approx(8_000 / 30)


def test_uptime_missing_rates_unknown() -> None:
    model = model_with_static()
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0)}))
    outcome = poll(model, 30.0, counter_poll(None, {1: (1_000, 0)}))
    assert outcome.reboot is False
    snap = model.snapshot()
    assert port(snap, 1)["rx_bps"] is None
    assert snap["device"]["uptime_s"] is None


def test_counter_width_change_is_unknown() -> None:
    model = model_with_static()
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0)}, width=64))
    poll(model, 30.0, counter_poll(130.0, {1: (1_000, 0)}, width=32))
    p1 = port(model.snapshot(), 1)
    assert p1["rx_bps"] is None and p1["counter_width"] == 32


def test_not_a_counter_kind_is_unknown() -> None:
    model = model_with_static()
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0)}))
    poll(model, 30.0, counter_poll(130.0, {1: (1_000, 0)}, kind="gauge32"))
    p1 = port(model.snapshot(), 1)
    assert p1["rx_bps"] is None
    assert p1["counters"]["in_octets"] is None
    # 32-bit columns delivered as Counter64 do not count either.
    model2 = model_with_static()
    poll(model2, 0.0, counter_poll(100.0, {1: (0, 0)}, width=32))
    poll(model2, 30.0, counter_poll(130.0, {1: (1_000, 0)}, width=32, kind="counter64"))
    assert port(model2.snapshot(), 1)["rx_bps"] is None


def test_absurd_rate_is_unknown() -> None:
    model = model_with_static()  # 1000 Mbit/s
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0)}))
    limit = int(1000 * 1_000_000 * 1.5 / 8 * 30)  # bytes in 30 s at 1.5 x speed
    poll(model, 30.0, counter_poll(130.0, {1: (limit + 1_000, limit - 1_000)}))
    p1 = port(model.snapshot(), 1)
    assert p1["rx_bps"] is None
    assert p1["tx_bps"] == pytest.approx((limit - 1_000) * 8 / 30)
    # Unknown speed: anything above 1 Tbit/s is absurd.
    model2 = model_with_static(high_speed={1: 0})
    poll(model2, 0.0, counter_poll(100.0, {1: (0, 0)}))
    poll(model2, 30.0, counter_poll(130.0, {1: (4 * 10**12, 3 * 10**12)}))
    p = port(model2.snapshot(), 1)
    assert p["rx_bps"] is None
    assert p["tx_bps"] == pytest.approx(3 * 10**12 * 8 / 30)


def test_incomplete_column_gives_none() -> None:
    model = model_with_static()
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0), 2: (0, 0)}))
    poll(
        model,
        30.0,
        counter_poll(
            130.0,
            {1: (1_000, 10), 2: (5, 5)},
            incomplete=("ifOperStatus", "ifHCInOctets"),
        ),
    )
    snap = model.snapshot()
    assert snap["complete"] is False
    assert snap["incomplete"] == ["ifHCInOctets", "ifOperStatus"]
    for p in snap["ports"]:
        assert p["counters"]["in_octets"] is None
        if p["if_index"] in (1, 2):
            assert p["counters"]["out_octets"] is not None
            assert p["admin_state"] == "up"
        assert p["oper_state"] is None
        assert p["rx_bps"] is None and p["tx_bps"] is None  # rates need complete
    # The cut-off value is not a baseline: the next complete poll has no rx.
    poll(model, 60.0, counter_poll(160.0, {1: (2_000, 20), 2: (5, 5)}))
    p1 = port(model.snapshot(), 1)
    assert p1["rx_bps"] is None
    assert p1["tx_bps"] == pytest.approx(80 / 30)


def test_incomplete_static_column_gives_none_and_no_rates() -> None:
    # First static poll, ifName cut off after row 2: rows read are taken,
    # beyond them the name is unknown; no rates while not complete.
    poll1 = static_poll(n=4, incomplete=("ifName",))
    for i in (3, 4):
        del poll1.if_x_table["ifName"][i]
    model = SwitchModel("entry1", "10.0.0.2")
    model.apply_static(poll1, mono=0.0, wall=T0)
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0)}))
    poll(model, 30.0, counter_poll(130.0, {1: (1_000, 0)}))
    snap = model.snapshot()
    assert snap["complete"] is False
    assert snap["incomplete"] == ["ifName"]
    assert [p["name"] for p in snap["ports"]] == [
        "port 1: Gigabit Copper",
        "port 2: Gigabit Copper",
        None,
        None,
    ]
    assert port(snap, 1)["rx_bps"] is None


def test_truncated_without_columns_is_not_complete() -> None:
    model = model_with_static()
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0)}))
    poll(model, 30.0, counter_poll(130.0, {1: (1_000, 0)}, truncated=True))
    snap = model.snapshot()
    assert snap["complete"] is False and snap["incomplete"] == []
    assert port(snap, 1)["rx_bps"] is None


# --- port list and static fields ---------------------------------------------


def test_port_filter_iftype() -> None:
    types = {1: 6, 2: 117, 3: 136, 4: 24, 5: 53, 7: 6}
    model = model_with_static(
        if_types=types, names={i: f"if {i}" for i in types}, high_speed={}, macs={}
    )
    snap = model.snapshot()
    assert [p["if_index"] for p in snap["ports"]] == [1, 2, 7]
    assert [p["if_type"] for p in snap["ports"]] == [6, 117, 6]


def test_ports_sorted_by_if_index() -> None:
    types = {12: 6, 3: 6, 7: 117}
    model = model_with_static(if_types=types, names={}, high_speed={}, macs={})
    assert [p["if_index"] for p in model.snapshot()["ports"]] == [3, 7, 12]


def test_counter_poll_before_static_has_no_ports() -> None:
    model = SwitchModel("entry1", "10.0.0.2")
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0), 2: (0, 0)}))
    snap = model.snapshot()
    assert snap["ports"] == []
    assert snap["device"]["uptime_s"] == 100.0
    assert snap["static_polled_at"] is None
    when = (T0 + timedelta(seconds=10)).isoformat()
    assert snap["counter_polled_at"] == when
    assert snap["polled_at"] == when
    assert snap["complete"] is False
    assert snap["reachable"] is True


def test_counter_only_index_is_not_listed() -> None:
    model = model_with_static(n=2)
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0), 2: (0, 0), 9: (0, 0)}))
    assert [p["if_index"] for p in model.snapshot()["ports"]] == [1, 2]


def test_speed_zero_is_unknown() -> None:
    model = model_with_static(n=3, if_speed={1: 0, 2: 0, 3: 0}, high_speed={1: 0, 2: 0})
    snap = model.snapshot()
    assert [p["speed_mbps"] for p in snap["ports"]] == [None, None, None]


def test_speed_from_if_speed_when_no_high_speed() -> None:
    model = model_with_static(
        n=4,
        if_speed={1: 100_000_000, 2: 10_000_000, 3: 500_000, 4: 1_000_000},
        high_speed={1: 0},
    )
    assert [p["speed_mbps"] for p in model.snapshot()["ports"]] == [100, 10, None, 1]


def test_speed_sentinel_uses_high_speed() -> None:
    sentinel = 4_294_967_295
    model = model_with_static(
        n=3,
        if_speed={1: sentinel, 2: sentinel, 3: 4_294_967_294},
        high_speed={1: 10_000, 2: 0},
    )
    speeds = [p["speed_mbps"] for p in model.snapshot()["ports"]]
    assert speeds == [10_000, None, 4295]


def test_speed_prefers_high_speed() -> None:
    model = model_with_static(n=1, if_speed={1: 100_000_000}, high_speed={1: 1000})
    assert model.snapshot()["ports"][0]["speed_mbps"] == 1000


def test_mac_must_be_six_bytes() -> None:
    macs = {
        1: bytes.fromhex("C04A00A1B2C3"),
        2: bytes.fromhex("c04a00a1b2"),
        3: bytes.fromhex("c04a00a1b2c3d4"),
        4: bytes(6),
        5: b"",
    }
    model = model_with_static(n=5, macs=macs)
    assert [p["mac"] for p in model.snapshot()["ports"]] == [
        "c0:4a:00:a1:b2:c3",
        None,
        None,
        None,
        None,
    ]
    # bridge MAC: the wrong kind is not a MAC either (falls back to port 1).
    model2 = model_with_static(bridge=V("oid", "1.3.6.1"))
    assert model2.snapshot()["device"]["bridge_mac"] == "c0:4a:00:a1:b2:01"


def test_bridge_mac_from_bridge_address() -> None:
    model = model_with_static(bridge=octets(bytes.fromhex("001122334455")))
    assert model.snapshot()["device"]["bridge_mac"] == "00:11:22:33:44:55"


def test_bridge_mac_falls_back_to_lowest_port() -> None:
    model = model_with_static(
        if_types={2: 6, 3: 6, 5: 6, 1: 136},
        macs={
            1: bytes.fromhex("ffffffffff01"),
            2: bytes(6),
            3: bytes.fromhex("aabbccddee03"),
            5: bytes.fromhex("aabbccddee05"),
        },
        names={},
        high_speed={},
        bridge=octets(b"\x00\x01"),
    )
    # Lowest LISTED port with a valid MAC (1 is a VLAN, 2 is all zero).
    assert model.snapshot()["device"]["bridge_mac"] == "aa:bb:cc:dd:ee:03"


def test_empty_text_is_none() -> None:
    model = model_with_static(
        n=2, names={1: "", 2: "   "}, sys_name="", sys_descr="\x00\x01"
    )
    snap = model.snapshot()
    assert snap["device"]["sys_name"] is None
    assert snap["device"]["model"] == "TL-SG3424"  # from sysObjectID
    assert snap["device"]["sys_descr"] is None
    for p in snap["ports"]:
        assert p["name"] is None
        assert p["alias"] is None  # the kit and the real switch send ""
        assert p["descr"] is not None


def test_device_fields() -> None:
    model = model_with_static(sys_name="Keller-Switch")  # renamed by the owner
    dev = model.snapshot()["device"]
    assert dev["sys_name"] == "Keller-Switch"
    assert dev["model"] == "TL-SG3424"  # from the sysObjectID table
    assert dev["sys_descr"] == "24G Managed Switch"
    assert dev["sys_object_id"] == "1.3.6.1.4.1.11863.1.1.3"
    assert dev["enterprise_id"] == 11863
    assert dev["manufacturer"] == "TP-Link"
    assert dev["counter_width"] is None  # no counter poll yet
    assert dev["uptime_s"] is None
    assert dev["poll_duration_s"] is None


@pytest.mark.parametrize(
    ("oid", "enterprise", "manufacturer"),
    [
        ("1.3.6.1.4.1.9.1.1", 9, None),
        ("1.3.6.1.4.1.11863", 11863, "TP-Link"),
        ("1.3.6.1.4.1", None, None),
        ("1.3.6.1.2.1.1", None, None),
        ("1.3.6.1.4.10.5", None, None),
        ("1.3.6.1.4.1.x.2", None, None),
        ("1.3.6.1.4.1.99999999999.2", None, None),
        ("garbage", None, None),
        ("", None, None),
        (None, None, None),
    ],
)
def test_enterprise_id(
    oid: str | None, enterprise: int | None, manufacturer: str | None
) -> None:
    model = model_with_static(sys_object_id=oid)
    dev = model.snapshot()["device"]
    assert dev["enterprise_id"] == enterprise
    assert dev["manufacturer"] == manufacturer
    if not oid:
        assert dev["sys_object_id"] is None


def test_states_mapped() -> None:
    model = model_with_static(n=9)
    traffic = {i: (0, 0) for i in range(1, 10)}
    oper = {i: i for i in range(1, 10)}  # 8 and 9 are out of range
    admin = {1: 1, 2: 2, 3: 3, 4: 4, 5: 0, 6: -1, 7: 1, 8: 1, 9: 1}
    poll(model, 0.0, counter_poll(100.0, traffic, oper=oper, admin=admin))
    ports = model.snapshot()["ports"]
    assert [p["oper_state"] for p in ports] == [
        "up",
        "down",
        "testing",
        "unknown",
        "dormant",
        "not_present",
        "lower_layer_down",
        None,
        None,
    ]
    assert [p["admin_state"] for p in ports][:6] == [
        "up",
        "down",
        "testing",
        None,
        None,
        None,
    ]


def test_error_counters_passed_through() -> None:
    model = model_with_static()
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0), 2: (0, 0)}, errors={1: 7}))
    c1 = port(model.snapshot(), 1)["counters"]
    assert c1 == {
        "in_octets": 0,
        "out_octets": 0,
        "in_errors": 7,
        "out_errors": 3,
        "in_discards": 1,
        "out_discards": 2,
        # 1.55.0 (contract 7.11): this poll has no packet columns
        "in_broadcast_pkts": None,
        "in_multicast_pkts": None,
    }
    # Before any counter poll everything is None.
    c = port(model_with_static().snapshot(), 1)["counters"]
    assert set(c.values()) == {None}


def test_times_and_polled_at() -> None:
    model = SwitchModel("entry1", "10.0.0.2")
    snap = model.snapshot()
    assert snap["polled_at"] is None and snap["reachable"] is False
    model.apply_static(static_poll(), mono=0.0, wall=T0)
    model.apply_counter(
        counter_poll(100.0, {1: (0, 0)}), mono=30.0, wall=T0 + timedelta(seconds=30)
    )
    snap = model.snapshot()
    assert snap["static_polled_at"] == T0.isoformat()
    assert snap["counter_polled_at"] == (T0 + timedelta(seconds=30)).isoformat()
    assert snap["polled_at"] == snap["counter_polled_at"]
    model.apply_static(static_poll(), mono=40.0, wall=T0 + timedelta(seconds=40))
    assert model.snapshot()["polled_at"] == (T0 + timedelta(seconds=40)).isoformat()
    # A naive datetime is taken as UTC; output is always UTC.
    model.apply_static(static_poll(), mono=50.0, wall=datetime(2026, 11, 30, 13, 0))
    assert model.snapshot()["static_polled_at"] == "2026-11-30T13:00:00+00:00"


def test_snapshot_shape_and_json() -> None:
    model = model_with_static()
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0)}))
    snap = model.snapshot()
    json.dumps(snap, allow_nan=False)
    assert snap["entry_id"] == "entry1" and snap["host"] == "10.0.0.2"
    assert set(snap) == {
        "entry_id",
        "host",
        "reachable",
        "complete",
        "incomplete",
        "polled_at",
        "static_polled_at",
        "counter_polled_at",
        "ports_renumbered",
        "renumbered_if_indexes",
        "device",
        "ports",
        # 1.55.0 (contract 7.11, additive)
        "storm_if_indexes",
        "protection",
        # 1.57.0 (contract 7.12, additive)
        "fdb",
    }
    assert set(snap["device"]) == {
        "private_profile",  # 1.55.0
        "sys_name",
        "sys_descr",
        "sys_object_id",
        "enterprise_id",
        "manufacturer",
        "model",
        "uptime_s",
        "bridge_mac",
        "counter_width",
        "poll_duration_s",
    }
    assert set(snap["ports"][0]) == {
        "if_index",
        "name",
        "descr",
        "alias",
        "if_type",
        "mac",
        "admin_state",
        "oper_state",
        "speed_mbps",
        "counter_width",
        "counters",
        "rx_bps",
        "tx_bps",
        # 1.55.0 (contract 7.11, additive)
        "in_bcast_pps",
        "in_mcast_pps",
        "storm",
        "protection",
    }
    assert snap["device"]["poll_duration_s"] == pytest.approx(0.3)
    # The snapshot is a copy: changing it does not change the model.
    snap["ports"][0]["counters"]["in_octets"] = 99
    snap["incomplete"].append("x")
    snap["renumbered_if_indexes"].append(1)
    again = model.snapshot()
    assert again["ports"][0]["counters"]["in_octets"] == 0
    assert again["incomplete"] == [] and again["renumbered_if_indexes"] == []


def test_unreachable_keeps_values_but_no_rates() -> None:
    model = model_with_static()
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0)}))
    poll(model, 30.0, counter_poll(130.0, {1: (3_000, 0)}))
    model.mark_unreachable()
    snap = model.snapshot()
    assert snap["reachable"] is False
    assert port(snap, 1)["rx_bps"] is None
    assert port(snap, 1)["counters"]["in_octets"] == 3_000
    # Recovery: the baseline survived, the normal rules decide (64-bit, 60 s).
    poll(model, 90.0, counter_poll(190.0, {1: (9_000, 0)}))
    snap = model.snapshot()
    assert snap["reachable"] is True
    assert port(snap, 1)["rx_bps"] == pytest.approx(6_000 * 8 / 60)


# --- renumbering ---------------------------------------------------------------


def test_renumbered_ports_flagged() -> None:
    model = model_with_static(n=4)
    poll(model, 0.0, counter_poll(100.0, {i: (0, 0) for i in range(1, 5)}))
    snap = model.snapshot()
    assert snap["ports_renumbered"] is False
    assert snap["renumbered_if_indexes"] == []
    names = {
        1: "port 1: Gigabit Copper",
        2: "port 3: Gigabit Copper",
        3: "port 2: Gigabit Copper",
        4: "port 4: Gigabit Copper",
    }
    outcome = model.apply_static(static_poll(n=4, names=names), mono=10.0, wall=T0)
    assert outcome.renumbered == (2, 3)
    snap = model.snapshot()
    assert snap["ports_renumbered"] is True
    assert snap["renumbered_if_indexes"] == [2, 3]
    # The data stays at its ifIndex, nothing is moved; names are the new ones.
    assert port(snap, 2)["name"] == "port 3: Gigabit Copper"
    # The counter baseline of a renumbered port is dropped.
    poll(model, 30.0, counter_poll(130.0, {i: (3_000, 0) for i in range(1, 5)}))
    snap = model.snapshot()
    assert port(snap, 1)["rx_bps"] == pytest.approx(800.0)
    assert port(snap, 2)["rx_bps"] is None
    assert port(snap, 3)["rx_bps"] is None
    assert port(snap, 4)["rx_bps"] == pytest.approx(800.0)
    # Back to the original names: the flag clears.
    assert model.apply_static(static_poll(n=4), mono=40.0, wall=T0).renumbered == ()
    snap = model.snapshot()
    assert snap["ports_renumbered"] is False and snap["renumbered_if_indexes"] == []


def test_renumbering_ignores_unknown_names_and_new_ports() -> None:
    model = model_with_static(n=2)
    # ifName cut off: no comparison (unknown is not a mismatch).
    out = model.apply_static(static_poll(n=2, incomplete=("ifName",)), mono=1, wall=T0)
    assert out.renumbered == ()
    # A new port appears: it is learned, not flagged.
    out = model.apply_static(static_poll(n=3), mono=2, wall=T0)
    assert out.renumbered == ()
    # ifDescr is the identity when ifName is missing.
    model2 = model_with_static(n=2, with_ifx=False)
    poll2 = static_poll(n=2, with_ifx=False)
    poll2.if_table["ifDescr"][2] = octets("descr 7")
    assert model2.apply_static(poll2, mono=1, wall=T0).renumbered == (2,)


def test_counter_poll_detects_interface_set_change() -> None:
    model = model_with_static(n=3)
    out = poll(model, 0.0, counter_poll(100.0, {1: (0, 0), 2: (0, 0), 3: (0, 0)}))
    assert out.interfaces_changed is False
    out = poll(model, 30.0, counter_poll(130.0, {1: (0, 0), 2: (0, 0)}))
    assert out.interfaces_changed is True
    out = poll(model, 60.0, counter_poll(160.0, {i: (0, 0) for i in range(1, 5)}))
    assert out.interfaces_changed is True
    # An incomplete oper column says nothing about the set.
    out = poll(
        model, 90.0, counter_poll(190.0, {1: (0, 0)}, incomplete=("ifOperStatus",))
    )
    assert out.interfaces_changed is False
    # No static poll yet: nothing to compare with.
    fresh = SwitchModel("e", "h")
    assert poll(fresh, 0.0, counter_poll(1.0, {1: (0, 0)})).interfaces_changed is False


# --- garbage --------------------------------------------------------------------


class _Weird:
    kind = "octets"
    value = b"abc"

    def text(self) -> str:
        raise RuntimeError("boom")


class _NotStr:
    kind = "octets"
    value = b"x"

    def text(self) -> int:
        return 5


GARBAGE_VALUES: list[Any] = [
    None,
    1,
    "text",
    b"\x00" * 6,
    V("integer", None),
    V("integer", True),
    V("integer", 2**70),
    V("integer", -(2**70)),
    V("counter64", 2**64),
    V("counter64", -1),
    V("counter32", 2**32),
    V("counter32", 1.5),
    V("gauge32", "1000"),
    V("gauge32", 2**40),
    V("octets", None),
    V("octets", 12),
    V("octets", b"\xff" * 2000),
    V("oid", 5),
    V("oid", "1.3.6.1.4.1.99999999999999999999"),
    V("oid", "1.3.6.1.4.1.-3"),
    V("timeticks", -100),
    V("timeticks", 2**40),
    V("nosuchinstance", None),
    V("endofmibview", None),
    V(None, None),  # type: ignore[arg-type]
    _Weird(),
    _NotStr(),
    object(),
]

GARBAGE_TABLES: list[Any] = [
    None,
    [],
    "ifType",
    {"ifType": None},
    {"ifType": [1, 2]},
    {"ifType": {"1": V("integer", 6)}},
    {"ifType": {True: V("integer", 6)}},
    {"ifType": {-1: V("integer", 6)}},
    {"ifType": {0: V("integer", 6)}},
    {"ifType": {2**40: V("integer", 6)}},
    {"ifType": {None: V("integer", 6)}},
    {"ifType": {1.0: V("integer", 6)}},
]


def _garbage_polls() -> list[Any]:
    base_s = static_poll(n=3)
    base_c = counter_poll(100.0, {1: (0, 0), 2: (0, 0), 3: (0, 0)})
    polls: list[Any] = [None, 0, "poll", object(), {}, [], b"x"]
    for value in GARBAGE_VALUES:
        polls.append(
            replace(
                base_s,
                system={k: value for k in base_s.system},
                bridge_address=value,
                if_number=value,
            )
        )
        polls.append(
            replace(
                base_s,
                if_table={col: {1: value, 2: value} for col in base_s.if_table},
                if_x_table={col: {1: value} for col in base_s.if_x_table},
            )
        )
        polls.append(
            replace(
                base_c,
                system={"sysUpTime": value},
                if_table={col: {1: value} for col in base_c.if_table},
                if_x_table={col: {1: value, 2: value} for col in base_c.if_x_table},
            )
        )
    for table in GARBAGE_TABLES:
        polls.append(replace(base_s, if_table=table, if_x_table=table, system=table))
        polls.append(replace(base_c, if_table=table, if_x_table=table, system=table))
    for field_values in (
        {"octet_width": None},
        {"octet_width": {1: 128, 2: "64", "3": 64, None: 32}},
        {"octet_width": [64, 64]},
        {"incomplete_columns": None},
        {"incomplete_columns": "ifHCInOctets"},
        {"incomplete_columns": (1, None, b"x", "")},
        {"truncated": "yes"},
        {"truncated": None},
        {"duration": "fast"},
        {"duration": math.nan},
        {"duration": -1.0},
        {"duration": True},
        {"has_hc_counters": "yes"},
        {"static": "maybe"},
    ):
        polls.append(replace(base_c, **field_values))
        polls.append(replace(base_s, **field_values))
    return polls


def test_garbage_never_raises() -> None:
    polls = _garbage_polls()
    assert len(polls) > 100
    bad_times: list[Any] = [0.0, -1.0, math.nan, math.inf, 1e300, "now", None, True]
    bad_walls: list[Any] = [T0, None, "2026", 0, datetime(2026, 1, 1)]
    rng = random.Random(4711)
    model = SwitchModel("entry1", "10.0.0.2")
    for i, result in enumerate(polls * 3):
        mono = bad_times[i % len(bad_times)] if i % 5 == 0 else float(i)
        wall = bad_walls[i % len(bad_walls)]
        if rng.random() < 0.5:
            out = model.apply_static(result, mono=mono, wall=wall)
            assert isinstance(out.renumbered, tuple)
        else:
            out = model.apply_counter(result, mono=mono, wall=wall)
            assert isinstance(out.reboot, bool)
            assert isinstance(out.interfaces_changed, bool)
        if i % 7 == 0:
            model.mark_unreachable()
        _assert_snapshot_sane(model.snapshot())


def test_garbage_static_poll_is_ignored_not_half_applied() -> None:
    model = model_with_static(n=2)
    model.apply_static(None, mono=5.0, wall=T0)  # type: ignore[arg-type]
    model.apply_static("x", mono=5.0, wall=T0)  # type: ignore[arg-type]
    snap = model.snapshot()
    assert [p["if_index"] for p in snap["ports"]] == [1, 2]
    assert snap["device"]["sys_name"] == "TL-SG3424"


def _assert_snapshot_sane(snap: dict[str, Any]) -> None:
    json.dumps(snap, allow_nan=False)
    assert isinstance(snap["reachable"], bool)
    assert isinstance(snap["complete"], bool)
    assert isinstance(snap["ports_renumbered"], bool)
    assert snap["incomplete"] == sorted(set(snap["incomplete"]))
    assert all(isinstance(c, str) and c for c in snap["incomplete"])
    for key in ("polled_at", "static_polled_at", "counter_polled_at"):
        assert snap[key] is None or isinstance(snap[key], str)
    dev = snap["device"]
    for key in ("sys_name", "sys_descr", "sys_object_id", "model", "bridge_mac"):
        assert dev[key] is None or (isinstance(dev[key], str) and dev[key])
    assert dev["counter_width"] in (None, 32, 64)
    assert dev["uptime_s"] is None or 0 <= dev["uptime_s"] < 2**32
    assert dev["poll_duration_s"] is None or dev["poll_duration_s"] >= 0
    indexes = [p["if_index"] for p in snap["ports"]]
    assert indexes == sorted(set(indexes))
    for p in snap["ports"]:
        assert type(p["if_index"]) is int and 1 <= p["if_index"] <= 2**31 - 1
        assert p["if_type"] in switch_model.PORT_IF_TYPES
        for key in ("name", "descr", "alias", "mac", "admin_state", "oper_state"):
            assert p[key] is None or (isinstance(p[key], str) and p[key])
        speed = p["speed_mbps"]
        assert speed is None or (type(speed) is int and speed > 0)
        assert p["counter_width"] in (None, 32, 64)
        for value in p["counters"].values():
            assert value is None or (type(value) is int and 0 <= value < 2**64)
        for key in ("rx_bps", "tx_bps"):
            assert p[key] is None or (math.isfinite(p[key]) and p[key] >= 0)


# --- random scenarios against a reference calculation ----------------------------


def _reference_rate(
    prev: tuple[float, float | None, int, int, bool] | None,
    cur: tuple[float, float | None, int, int, bool],
    speed_mbps: int | None,
) -> float | None:
    """Independent reference: (mono, uptime, width, counter, ok) -> bit/s."""
    if prev is None:
        return None
    t0, up0, w0, c0, ok0 = prev
    t1, up1, w1, c1, ok1 = cur
    if not (ok0 and ok1) or up0 is None or up1 is None:
        return None
    dt = t1 - t0
    if not dt > 0 or dt > 900 or w0 != w1:
        return None
    dup = up1 - up0
    if dup < 0 or abs(dup - dt) > max(5.0, 0.1 * dt):
        return None
    if w1 == 64:
        if c1 < c0:
            return None
        delta = c1 - c0
    else:
        line = max(speed_mbps or 0, 1000) * 1e6 / 8  # bytes per second
        if dt * line >= 2**32:
            return None
        delta = (c1 - c0) % 2**32
    bps = delta * 8 / dt
    if speed_mbps:
        ceiling = speed_mbps * 1e6 * 1.5
    else:
        ceiling = 1e12 if w1 == 64 else 1e9
    return None if bps > ceiling else bps


@pytest.mark.parametrize("seed", range(60))
def test_random_scenarios_match_reference(seed: int) -> None:
    rng = random.Random(seed)
    n = rng.randint(1, 6)
    speeds = {i: rng.choice([0, 10, 100, 1000, 10_000]) for i in range(1, n + 1)}
    model = model_with_static(n=n, high_speed=speeds, if_speed={i: 0 for i in speeds})
    widths = {i: rng.choice([32, 64]) for i in speeds}
    counters = {i: rng.randrange(0, 2**32) for i in speeds}
    mono, uptime = 0.0, rng.uniform(10, 10_000)
    prev: dict[int, Any] = {i: None for i in speeds}
    for _ in range(25):
        step = rng.choice([5.0, 15.0, 30.0, 34.0, 35.0, 60.0, 400.0, 1000.0, 0.0])
        mono += step
        event = rng.random()
        if event < 0.08:
            uptime = rng.uniform(1, 50)  # reboot
        elif event < 0.12:
            uptime += step * 3  # impossible jump
        else:
            uptime += step + rng.uniform(-1, 1)
        if rng.random() < 0.1:
            i = rng.randint(1, n)
            widths[i] = 96 - widths[i]
        for i, spd in speeds.items():
            mbps = spd or 1000
            octets_ = int(rng.uniform(0, 1.7) * mbps * 1e6 / 8 * max(step, 1))
            if rng.random() < 0.05:
                octets_ = -rng.randint(1, 1000)  # counter went back
            mod = 2**64 if widths[i] == 64 else 2**32
            counters[i] = (counters[i] + octets_) % mod
        uptime_known = rng.random() > 0.05
        incomplete = ("ifHCInOctets", "ifInOctets") if rng.random() < 0.05 else ()
        result = counter_poll(
            uptime if uptime_known else None,
            {i: (counters[i], 0) for i in speeds},
            widths=dict(widths),
            incomplete=incomplete,
        )
        model.apply_counter(result, mono=mono, wall=T0)
        snap = model.snapshot()
        for i, spd in speeds.items():
            up = round(uptime * 100) / 100 if uptime_known else None
            cur = (mono, up, widths[i], counters[i], not incomplete)
            expected = _reference_rate(prev[i], cur, spd or None)
            got = port(snap, i)["rx_bps"]
            if expected is None:
                assert got is None, (seed, i, prev[i], cur)
            else:
                assert got == pytest.approx(expected, rel=1e-9), (seed, i)
            prev[i] = cur


def test_module_is_pure() -> None:
    import ast
    import inspect

    tree = ast.parse(inspect.getsource(switch_model))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    assert not any(name.startswith("homeassistant") for name in imported)
    assert not imported & {"socket", "asyncio", "time", "aiohttp", "pysnmp"}
    assert not any("snmp_api" in name for name in imported)


# --- boundaries pinned by the mutation loop -----------------------------------


def test_rate_window_boundary() -> None:
    model = model_with_static()
    poll(model, 0.0, counter_poll(10.0, {1: (0, 0)}))
    poll(
        model, MAX_RATE_WINDOW_S, counter_poll(10.0 + MAX_RATE_WINDOW_S, {1: (900, 0)})
    )
    assert port(model.snapshot(), 1)["rx_bps"] == pytest.approx(8.0)
    poll(model, 1800.5, counter_poll(1800.5 + 10.0, {1: (1_800, 0)}))
    assert port(model.snapshot(), 1)["rx_bps"] is None


def test_uptime_tolerance_boundary() -> None:
    model = model_with_static()
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0)}))
    assert poll(model, 30.0, counter_poll(134.9, {1: (0, 0)})).reboot is False
    assert poll(model, 60.0, counter_poll(170.0, {1: (0, 0)})).reboot is True
    # Same uptime two seconds later is jitter, not a restart.
    assert poll(model, 62.0, counter_poll(170.0, {1: (0, 0)})).reboot is False


def test_first_counter_poll_is_no_reboot() -> None:
    model = model_with_static(n=1)
    out = poll(model, 0.0, counter_poll(1.0, {1: (0, 0)}))
    assert out.reboot is False and out.interfaces_changed is False


def test_unusable_results_give_empty_outcomes() -> None:
    model = model_with_static()
    out = model.apply_counter(None, mono=1.0, wall=T0)
    assert out.reboot is False and out.interfaces_changed is False
    assert model.apply_static(object(), mono=1.0, wall=T0).renumbered == ()


def test_reachable_property_and_static_recovers_it() -> None:
    model = model_with_static()
    assert model.reachable is True
    model.mark_unreachable()
    assert model.reachable is False
    model.apply_static(static_poll(), mono=1.0, wall=T0)
    assert model.reachable is True
    assert model.snapshot()["reachable"] is True


def test_64bit_unchanged_counter_is_zero_rate() -> None:
    model = model_with_static()
    poll(model, 0.0, counter_poll(100.0, {1: (500, 500)}))
    poll(model, 30.0, counter_poll(130.0, {1: (500, 500)}))
    assert port(model.snapshot(), 1)["rx_bps"] == 0.0


def test_rate_exactly_at_ceiling_is_kept() -> None:
    model = model_with_static()  # 1000 Mbit/s: ceiling 1.5e9 bit/s
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0)}))
    poll(model, 8.0, counter_poll(108.0, {1: (1_500_000_000, 0)}))
    assert port(model.snapshot(), 1)["rx_bps"] == 1.5e9


def test_value_range_boundaries() -> None:
    model = model_with_static()
    top = 2**64 - 1
    poll(model, 0.0, counter_poll(0.0, {1: (top, 0)}, errors={1: top}))
    snap = model.snapshot()
    assert port(snap, 1)["counters"]["in_octets"] == top
    assert port(snap, 1)["counters"]["in_errors"] == top
    assert snap["device"]["uptime_s"] == 0.0
    model32 = model_with_static()
    poll(model32, 0.0, counter_poll(0.0, {1: (2**32 - 1, 0)}, width=32, duration=0.0))
    snap = model32.snapshot()
    assert port(snap, 1)["counters"]["in_octets"] == 2**32 - 1
    assert snap["device"]["poll_duration_s"] == 0.0
    poll(model32, 1.0, counter_poll(1.0, {1: (2**32, 0)}, width=32))
    assert port(model32.snapshot(), 1)["counters"]["in_octets"] is None


def test_if_index_boundaries() -> None:
    top = 2**31 - 1
    model = model_with_static(if_types={top: 6, 1: 6}, names={}, high_speed={}, macs={})
    poll(model, 0.0, counter_poll(1.0, {top: (7, 0)}))
    snap = model.snapshot()
    assert [p["if_index"] for p in snap["ports"]] == [1, top]
    assert port(snap, top)["counter_width"] == 64
    assert port(snap, top)["counters"]["in_octets"] == 7


@pytest.mark.parametrize(
    ("oid", "enterprise"),
    [
        (f"1.3.6.1.4.1.{2**32 - 1}.1", 2**32 - 1),
        (f"1.3.6.1.4.1.{2**32}.1", None),
    ],
)
def test_enterprise_arc_range(oid: str, enterprise: int | None) -> None:
    assert (
        model_with_static(sys_object_id=oid).snapshot()["device"]["enterprise_id"]
        == enterprise
    )


def test_speed_boundaries() -> None:
    model = model_with_static(
        n=3,
        if_speed={3: 2**32 - 2},
        high_speed={1: 1, 2: 2**32 - 1, 3: 0},
    )
    assert [p["speed_mbps"] for p in model.snapshot()["ports"]] == [1, 2**32 - 1, 4295]


def test_incomplete_speed_column_gives_no_speed() -> None:
    for column, table in (("ifSpeed", "if_table"), ("ifHighSpeed", "if_x_table")):
        result = static_poll(n=2, incomplete=(column,), if_speed={1: 10**8, 2: 10**8})
        del getattr(result, table)[column][2]  # cut off after row 1
        model = SwitchModel("e", "h")
        model.apply_static(result, mono=0.0, wall=T0)
        speeds = [p["speed_mbps"] for p in model.snapshot()["ports"]]
        assert speeds == [1000, None], column
        # A later cut-off poll keeps the speed it did not reach.
        model.apply_static(static_poll(n=2), mono=1.0, wall=T0)
        model.apply_static(result, mono=2.0, wall=T0)
        speeds = [p["speed_mbps"] for p in model.snapshot()["ports"]]
        assert speeds == [1000, 1000], column


def test_text_needs_bytes_and_is_capped() -> None:
    model = model_with_static(n=2, names={1: "x" * 300})
    snap_ports = model.snapshot()["ports"]
    assert len(snap_ports[0]["name"]) == 255
    poll2 = static_poll(n=1)
    poll2.if_x_table["ifName"][1] = V("octets", 12)
    model2 = SwitchModel("e", "h")
    model2.apply_static(poll2, mono=0.0, wall=T0)
    assert model2.snapshot()["ports"][0]["name"] is None


def test_result_without_truncated_is_not_complete() -> None:
    model = model_with_static()
    full = counter_poll(100.0, {1: (0, 0)})
    fields = {
        name: getattr(full, name) for name in full.__slots__ if name != "truncated"
    }
    model.apply_counter(SimpleNamespace(**fields), mono=0.0, wall=T0)
    assert model.snapshot()["complete"] is False


def test_aware_non_utc_time_is_converted() -> None:
    model = SwitchModel("e", "h")
    plus2 = timezone(timedelta(hours=2))
    model.apply_static(
        static_poll(), mono=0.0, wall=datetime(2026, 11, 30, 14, 0, tzinfo=plus2)
    )
    assert model.snapshot()["static_polled_at"] == "2026-11-30T12:00:00+00:00"


def test_sub_second_elapsed_still_gives_a_rate() -> None:
    model = model_with_static()
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0)}))
    poll(model, 0.5, counter_poll(100.5, {1: (100, 0)}))
    assert port(model.snapshot(), 1)["rx_bps"] == pytest.approx(1_600.0)


def test_if_index_above_range_dropped_and_zero_errors_kept() -> None:
    model = model_with_static(
        if_types={1: 6, 2**31: 6}, names={}, high_speed={}, macs={}
    )
    assert [p["if_index"] for p in model.snapshot()["ports"]] == [1]
    poll(model, 0.0, counter_poll(1.0, {1: (0, 0)}))
    assert port(model.snapshot(), 1)["counters"]["in_errors"] == 0


# --- fix round of PR #95 ------------------------------------------------------


def test_port_filter_connector_present() -> None:
    """A1: ifType in {6, 117, 62, 69} and ifConnectorPresent not false(2)."""
    types = {1: 6, 2: 117, 3: 62, 4: 69, 5: 6, 6: 23, 7: 24, 8: 6}
    common = {"if_types": types, "names": {i: f"if {i}" for i in types}}
    # Like the TL-SG3424: the VLAN interface 5 has ifType 6 but no connector.
    model = model_with_static(
        **common, connector={1: 1, 2: 1, 3: 1, 4: 1, 5: 2, 6: 2, 7: 2, 8: 1}
    )
    assert [p["if_index"] for p in model.snapshot()["ports"]] == [1, 2, 3, 4, 8]
    # No ifConnectorPresent column at all: ifType alone decides.
    model = model_with_static(**common)
    assert [p["if_index"] for p in model.snapshot()["ports"]] == [1, 2, 3, 4, 5, 8]
    # A row without a (usable) value is judged by ifType alone, too.
    model = model_with_static(**common, connector={1: 2, 2: 7, 3: 0})
    assert [p["if_index"] for p in model.snapshot()["ports"]] == [2, 3, 4, 5, 8]


def test_cut_off_type_walk_keeps_previous_list() -> None:
    """A2: rows read are taken as they are, beyond them the old list stays."""
    model = model_with_static(n=6)
    cut = static_poll(n=6, names={i: f"new {i}" for i in range(1, 7)})
    for table in (cut.if_table, cut.if_x_table):
        for column in table.values():
            for index in (2, 4, 5, 6):  # 2 vanished; the walk stopped after 3
                column.pop(index, None)
    cut_columns = (*cut.if_table, *cut.if_x_table)
    cut = replace(cut, incomplete_columns=cut_columns, truncated=True)
    model.apply_static(cut, mono=1.0, wall=T0)
    snap = model.snapshot()
    assert [p["if_index"] for p in snap["ports"]] == [1, 3, 4, 5, 6]
    assert [p["name"] for p in snap["ports"]] == [
        "new 1",
        "new 3",
        "port 4: Gigabit Copper",  # not reached: kept
        "port 5: Gigabit Copper",
        "port 6: Gigabit Copper",
    ]
    assert snap["complete"] is False
    assert snap["incomplete"] == sorted(cut_columns)
    # The next complete poll replaces the list again.
    model.apply_static(static_poll(n=2), mono=2.0, wall=T0)
    assert [p["if_index"] for p in model.snapshot()["ports"]] == [1, 2]


def test_first_static_poll_cut_off_lists_what_was_read() -> None:
    cut = static_poll(n=5)
    for column in cut.if_table.values():
        for index in (4, 5):
            column.pop(index)
    cut = replace(cut, incomplete_columns=("ifType",), truncated=True)
    model = SwitchModel("e", "h")
    model.apply_static(cut, mono=0.0, wall=T0)
    snap = model.snapshot()
    assert [p["if_index"] for p in snap["ports"]] == [1, 2, 3]
    assert snap["complete"] is False and snap["incomplete"] == ["ifType"]


def test_32bit_reset_with_unknown_speed_is_not_a_wrap() -> None:
    """A3/P2-1: unknown speed, 32-bit: the ceiling is 1 Gbit/s, not 1 Tbit/s."""
    model = model_with_static(n=1, high_speed={1: 0})
    poll(model, 0.0, counter_poll(100.0, {1: (1_000, 1_000)}, width=32))
    # in: reset to 0 reads as a wrap of 2**32 - 1000 bytes = 1.145 Gbit/s.
    poll(model, 30.0, counter_poll(130.0, {1: (0, 1_000 + 3_000_000)}, width=32))
    p1 = port(model.snapshot(), 1)
    assert p1["rx_bps"] is None
    assert p1["tx_bps"] == pytest.approx(800_000.0)
    assert switch_model.ABSURD_BPS_UNKNOWN_SPEED_32 == 1e9


@pytest.mark.parametrize(
    ("oper_a", "oper_b", "has_rate"),
    [(1, 1, True), (2, 1, False), (1, 2, False), (2, 2, False), (1, 7, False)],
)
def test_32bit_rate_needs_link_up_in_both_polls(
    oper_a: int, oper_b: int, has_rate: bool
) -> None:
    """A3/P2-1: a link change can reset a 32-bit counter."""
    for width in (32, 64):
        model = model_with_static(n=1)
        poll(
            model,
            0.0,
            counter_poll(100.0, {1: (500, 0)}, width=width, oper={1: oper_a}),
        )
        poll(
            model,
            30.0,
            counter_poll(130.0, {1: (800, 0)}, width=width, oper={1: oper_b}),
        )
        rx = port(model.snapshot(), 1)["rx_bps"]
        if width == 32 and not has_rate:
            assert rx is None
        else:  # 64-bit: a reset goes backwards and is caught by rule 4
            assert rx == pytest.approx(80.0)


def test_sentinel_speed_is_too_fast_for_32bit() -> None:
    """A4/P2-2: ifSpeed 4294967295 without ifHighSpeed: no 32-bit rate."""
    sentinel = switch_model.SPEED_SENTINEL
    model = model_with_static(
        n=2, if_speed={1: sentinel, 2: sentinel}, high_speed={1: 0, 2: 10_000}
    )
    snap = model.snapshot()
    assert [p["speed_mbps"] for p in snap["ports"]] == [None, 10_000]
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0), 2: (0, 0)}, width=32))
    poll(model, 2.0, counter_poll(102.0, {1: (100, 0), 2: (100, 0)}, width=32))
    snap = model.snapshot()
    assert port(snap, 1)["rx_bps"] is None  # too fast for 32-bit
    assert port(snap, 2)["rx_bps"] == pytest.approx(400.0)  # 10G: bound 3.4 s
    # The same port with 64-bit counters keeps its rate.
    model64 = model_with_static(n=1, if_speed={1: sentinel}, high_speed={1: 0})
    poll(model64, 0.0, counter_poll(100.0, {1: (0, 0)}))
    poll(model64, 30.0, counter_poll(130.0, {1: (300, 0)}))
    assert port(model64.snapshot(), 1)["rx_bps"] == pytest.approx(80.0)


def test_no_rate_across_a_change_of_the_interface_set() -> None:
    """A6/P2-4: the poll whose ifOperStatus names another set has no rates."""
    model = model_with_static(n=3)
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0), 2: (0, 0)}))
    out = poll(model, 30.0, counter_poll(130.0, {1: (300, 0), 2: (300, 0), 3: (0, 0)}))
    assert out.interfaces_changed is True
    assert all(p["rx_bps"] is None for p in model.snapshot()["ports"])
    out = poll(model, 60.0, counter_poll(160.0, {1: (600, 0), 2: (600, 0), 3: (0, 0)}))
    assert out.interfaces_changed is False
    assert port(model.snapshot(), 1)["rx_bps"] == pytest.approx(80.0)


def test_renumbering_drops_the_shown_rate_at_once() -> None:
    """A6/P2-4: a static poll that sees a new name clears that index's rate."""
    model = model_with_static(n=2)
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0), 2: (0, 0)}))
    poll(model, 30.0, counter_poll(130.0, {1: (300, 0), 2: (300, 0)}))
    assert port(model.snapshot(), 2)["rx_bps"] == pytest.approx(80.0)
    names = {1: "port 1: Gigabit Copper", 2: "port 9: Gigabit Copper"}
    model.apply_static(static_poll(n=2, names=names), mono=40.0, wall=T0)
    snap = model.snapshot()
    assert port(snap, 2)["rx_bps"] is None
    assert port(snap, 1)["rx_bps"] == pytest.approx(80.0)
    # The flag stays while the name differs, but the rate comes back after
    # one counter poll with a fresh baseline.
    poll(model, 60.0, counter_poll(160.0, {1: (600, 0), 2: (600, 0)}))
    assert port(model.snapshot(), 2)["rx_bps"] is None
    model.apply_static(static_poll(n=2, names=names), mono=70.0, wall=T0)
    poll(model, 90.0, counter_poll(190.0, {1: (900, 0), 2: (900, 0)}))
    snap = model.snapshot()
    assert snap["renumbered_if_indexes"] == [2]
    assert port(snap, 2)["rx_bps"] == pytest.approx(80.0)


def test_sys_uptime_wrap_is_not_a_restart() -> None:
    """A7: sysUpTime wraps at 2**32 hundredths; that is no restart."""
    top = (2**32 - 1_000) / 100  # 10 s before the wrap
    model = model_with_static(n=1)
    poll(model, 0.0, counter_poll(top, {1: (0, 0)}))
    out = poll(model, 30.0, counter_poll(20.0, {1: (300, 0)}))  # 10 + 20 s
    assert out.reboot is False
    assert port(model.snapshot(), 1)["rx_bps"] == pytest.approx(80.0)
    # Going back by an amount that does not fit the clock is still a restart.
    out = poll(model, 60.0, counter_poll(5.0, {1: (600, 0)}))
    assert out.reboot is True
    assert port(model.snapshot(), 1)["rx_bps"] is None


def test_32bit_bound_at_the_exact_value() -> None:
    """A7: 2**32 bytes at 1 Gbit/s take exactly 34.359738368 s."""
    assert MAX_32BIT_GAP_UNKNOWN_SPEED_S == 34.359738368
    below = math.nextafter(MAX_32BIT_GAP_UNKNOWN_SPEED_S, 0.0)
    for elapsed, expect in ((MAX_32BIT_GAP_UNKNOWN_SPEED_S, False), (below, True)):
        model = model_with_static(n=1)  # 1000 Mbit/s
        poll(model, 0.0, counter_poll(100.0, {1: (0, 0)}, width=32))
        poll(model, elapsed, counter_poll(100.0 + elapsed, {1: (800, 0)}, width=32))
        rx = port(model.snapshot(), 1)["rx_bps"]
        assert (rx is not None) is expect, elapsed


@pytest.mark.parametrize(
    ("oid", "model_name"),
    [
        ("1.3.6.1.4.1.11863.1.1.3", "TL-SG3424"),
        ("1.3.6.1.4.1.11863.1.1.4", None),
        ("1.3.6.1.4.1.11863.1.1.3.0", None),
        (None, None),
    ],
)
def test_model_comes_from_sys_object_id_not_sys_name(
    oid: str | None, model_name: str | None
) -> None:
    """A8: sysName is what the owner called the switch, not its model."""
    model = model_with_static(sys_name="TL-SG3424", sys_object_id=oid)
    dev = model.snapshot()["device"]
    assert dev["model"] == model_name
    assert dev["sys_name"] == "TL-SG3424"
    assert switch_model.MODELS == {"1.3.6.1.4.1.11863.1.1.3": "TL-SG3424"}


@pytest.mark.parametrize("seed", range(40))
def test_random_true_traffic_matches_rates(seed: int) -> None:
    """A9: true traffic at or below line rate, no resets, timing jitter.

    Independent of the model's rules: every rate the model gives must equal
    the traffic that really flowed (within the jitter), and a 64-bit port
    always has a rate from the second poll on.
    """
    rng = random.Random(1000 + seed)
    n = rng.randint(1, 8)
    speeds = {i: rng.choice([0, 10, 100, 1000, 10_000]) for i in range(1, n + 1)}
    widths = {i: rng.choice([32, 64]) for i in speeds}
    model = model_with_static(n=n, high_speed=speeds, if_speed={i: 0 for i in speeds})
    counters = {i: rng.randrange(0, 2**32) for i in speeds}
    mono, uptime = 0.0, rng.uniform(100, 10_000)
    for polls in range(1, 31):
        true_step = rng.choice([5.0, 15.0, 25.0, 30.0, 34.0, 60.0, 120.0])
        jitter = rng.uniform(-0.05, 0.05)
        mono += true_step + jitter  # when the caller read its clock
        uptime += true_step
        sent: dict[int, int] = {}
        for i, mbps in speeds.items():
            line_bytes = (mbps or 1000) * 1e6 / 8
            sent[i] = int(rng.uniform(0, 1) * line_bytes * true_step)
            counters[i] = (counters[i] + sent[i]) % (2 ** widths[i])
        model.apply_counter(
            counter_poll(uptime, {i: (counters[i], 0) for i in speeds}, widths=widths),
            mono=mono,
            wall=T0,
        )
        snap = model.snapshot()
        for i in speeds:
            rx = port(snap, i)["rx_bps"]
            if polls > 1 and widths[i] == 64:
                assert rx is not None, (seed, i)
            if rx is not None:
                truth = sent[i] * 8 / true_step
                assert rx == pytest.approx(truth, rel=0.02, abs=1e-6), (seed, i)


# --- MAC table block (1.57.0, contract 7.12) ----------------------------------


def _fdb_page(rows: list[list[Any]], *, done: bool) -> Any:
    from custom_components.openwrt_router.snmp_api import SnmpFdbPage

    return SnmpFdbPage(
        rows=tuple((mac, vlan, octets(port)) for mac, vlan, port in rows),
        next_cursor="1.3.6.1.4.1.11863.1.1.3.2.3.2.2.1.3.2.0.0.0.0.9.10",
        done=done,
        stop="end" if done else "page",
        dropped=0,
        requests=4,
        varbinds=len(rows),
        duration=0.4,
    )


def test_fdb_block_without_mac() -> None:
    import re

    from tests.snmp_switch_kit import load_fdb_fixture

    rows = load_fdb_fixture()["rows"]
    model = model_with_static(n=24)
    poll(model, 0.0, counter_poll(100.0, {1: (0, 0)}))
    assert model.snapshot()["fdb"]["status"] == "pending"
    assert model.fdb_table(0.0) is None
    model.fdb.start(10.0)
    assert model.apply_fdb_page(_fdb_page(rows[:32], done=False), mono=10.0, wall=T0)
    model.apply_fdb_page(_fdb_page(rows[32:64], done=False), mono=40.0, wall=T0)
    assert (
        model.apply_fdb_page(_fdb_page(rows[64:], done=True), mono=70.0, wall=T0)
        == "ok"
    )
    snap = model.snapshot()
    block = snap["fdb"]
    assert block["supported"] is True and block["status"] == "ok"
    assert block["valid"] is True
    assert block["rows"] == 78 and block["macs"] == 75
    assert block["per_port"]["2"] == 63
    text = json.dumps(snap, allow_nan=False)
    for mac, _vlan, _port in rows:
        assert mac not in text
    assert not re.search(r"\b02:fd:b0", text)
    table = model.fdb_table(70.0)
    assert table is not None and table[rows[0][0]] == 2
    # the model's clock moves with the polls: the round runs out of hold time
    poll(model, 700.0, counter_poll(100.0, {1: (0, 0)}))
    assert model.snapshot()["fdb"]["valid"] is False
    assert model.fdb_table(700.0) is None


def test_fdb_block_off_without_private_profile() -> None:
    model = model_with_static(sys_object_id="1.3.6.1.4.1.9.1.1")
    block = model.snapshot()["fdb"]
    assert block == {
        "supported": False,
        "status": "off",
        "polled_at": None,
        "valid": False,
        "rows": None,
        "macs": None,
        "unmapped": None,
        "ambiguous": None,
        "pages": None,
        "per_port": None,
        "busiest_if_index": None,
        "last_failure": None,
    }
    assert model.fdb_table(0.0) is None


def test_fdb_port_numbers_follow_the_port_names() -> None:
    names = {i: f"port {i}: Gigabit Copper" for i in range(1, 5)}
    names[3] = "port 9: Gigabit Copper"  # ifIndex 3 is front port 9
    model = model_with_static(names=names)
    model.fdb.start(0.0)
    model.apply_fdb_page(
        _fdb_page([["02:00:00:00:00:51", 10, "PORT9"]], done=True), mono=0.0, wall=T0
    )
    assert model.fdb_table(0.0) == {"02:00:00:00:00:51": 3}
    model.set_fdb_status("off")
    assert model.snapshot()["fdb"]["status"] == "off"
    assert model.fdb_table(0.0) is None
