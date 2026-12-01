"""Switch model, 1.55.0 additions (contract 7.11, package W2).

Packet rates, storm state in the snapshot and the protection block. The
helpers of ``tests/test_switch_model.py`` build the public polls; the
private results are hand-made or come from the simulated agent.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from custom_components.openwrt_router.snmp_api import (
    PRIVATE_LOOP_STATE,
    PRIVATE_PROTECTION,
    SnmpPollResult,
    SnmpSwitchClient,
    SnmpValue,
)
from custom_components.openwrt_router.switch_model import (
    PRIVATE_PROFILES,
    SwitchModel,
)
from tests.snmp_switch_kit import KIT_COMMUNITY, running_switch
from tests.test_switch_model import (
    T0,
    V,
    counter_poll,
    model_with_static,
    port,
    static_poll,
)

LD_ON_PORTS = [8, 9, *range(12, 25)]


def with_packets(
    result: SnmpPollResult,
    packets: dict[int, tuple[int, int]],
    *,
    width: int = 64,
    kind: str | None = None,
) -> SnmpPollResult:
    names = (
        ("ifHCInBroadcastPkts", "ifHCInMulticastPkts")
        if width == 64
        else ("ifInBroadcastPkts", "ifInMulticastPkts")
    )
    k = kind or ("counter64" if width == 64 else "counter32")
    table = dict(result.if_x_table)
    table[names[0]] = {i: V(k, v[0]) for i, v in packets.items()}
    table[names[1]] = {i: V(k, v[1]) for i, v in packets.items()}
    return replace(result, if_x_table=table, packet_width=width)


def cpoll(
    t: float,
    packets: dict[int, tuple[int, int]],
    *,
    width: int = 64,
    oper: dict[int, int] | None = None,
    kind: str | None = None,
    uptime: float | None = None,
    truncated: bool | None = None,
) -> SnmpPollResult:
    traffic = dict.fromkeys(packets, (0, 0))
    base = counter_poll(
        100.0 + t if uptime is None else uptime,
        traffic,
        width=width,
        oper=oper,
        truncated=truncated,
    )
    return with_packets(base, packets, width=width, kind=kind)


def apply(model: SwitchModel, t: float, result: SnmpPollResult) -> Any:
    return model.apply_counter(result, mono=t, wall=T0 + timedelta(seconds=t))


# --- packet rates -------------------------------------------------------------------


def test_64bit_packet_rates() -> None:
    model = model_with_static()
    apply(model, 0.0, cpoll(0.0, {1: (1000, 5000), 2: (0, 0)}))
    snap = model.snapshot()
    assert port(snap, 1)["counters"]["in_broadcast_pkts"] == 1000
    assert port(snap, 1)["in_bcast_pps"] is None  # one poll: no rate yet
    apply(model, 30.0, cpoll(30.0, {1: (1600, 8000), 2: (0, 0)}))
    p1 = port(model.snapshot(), 1)
    assert p1["in_bcast_pps"] == pytest.approx(20.0)
    assert p1["in_mcast_pps"] == pytest.approx(100.0)
    assert p1["counters"]["in_multicast_pkts"] == 8000
    assert port(model.snapshot(), 2)["in_bcast_pps"] == 0.0


def test_64bit_packet_counter_backwards_is_unknown() -> None:
    model = model_with_static()
    apply(model, 0.0, cpoll(0.0, {1: (1000, 5000)}))
    apply(model, 30.0, cpoll(30.0, {1: (10, 6000)}))
    p1 = port(model.snapshot(), 1)
    assert p1["in_bcast_pps"] is None
    assert p1["in_mcast_pps"] == pytest.approx(1000 / 30)


def test_32bit_packet_wrap_and_link_rule() -> None:
    model = model_with_static()
    top = 2**32 - 100
    apply(model, 0.0, cpoll(0.0, {1: (top, 0), 2: (0, 0)}, width=32))
    apply(model, 30.0, cpoll(30.0, {1: (500, 30), 2: (60, 0)}, width=32))
    assert port(model.snapshot(), 1)["in_bcast_pps"] == pytest.approx(600 / 30)
    # link down in one of the two polls: no 32-bit rate
    apply(model, 60.0, cpoll(60.0, {1: (800, 60), 2: (90, 0)}, width=32, oper={2: 2}))
    assert port(model.snapshot(), 2)["in_bcast_pps"] is None
    assert port(model.snapshot(), 1)["in_bcast_pps"] == pytest.approx(10.0)


def test_kind_must_match_the_packet_width() -> None:
    model = model_with_static()
    apply(model, 0.0, cpoll(0.0, {1: (0, 0)}, kind="counter32"))
    apply(model, 30.0, cpoll(30.0, {1: (30, 30)}, kind="counter32"))
    p1 = port(model.snapshot(), 1)
    assert p1["counters"]["in_broadcast_pkts"] is None
    assert p1["in_bcast_pps"] is None


def test_width_change_gives_no_packet_rate() -> None:
    model = model_with_static()
    apply(model, 0.0, cpoll(0.0, {1: (0, 0)}, width=64))
    apply(model, 30.0, cpoll(30.0, {1: (30, 30)}, width=32))
    assert port(model.snapshot(), 1)["in_bcast_pps"] is None


def test_absurd_packet_rate_is_unknown() -> None:
    model = model_with_static()  # 1000 Mbit/s: 1.488 Mpps, ceiling 2.23 Mpps
    apply(model, 0.0, cpoll(0.0, {1: (0, 0), 2: (0, 0)}))
    apply(model, 1.0, cpoll(1.0, {1: (2_000_000, 0), 2: (3_000_000, 0)}))
    assert port(model.snapshot(), 1)["in_bcast_pps"] == pytest.approx(2_000_000)
    assert port(model.snapshot(), 2)["in_bcast_pps"] is None


def test_restart_gives_no_packet_rate_and_unknown_storm() -> None:
    model = model_with_static()
    apply(model, 0.0, cpoll(0.0, {1: (0, 0)}))
    apply(model, 30.0, cpoll(30.0, {1: (60, 0)}))
    assert port(model.snapshot(), 1)["storm"]["active"] is False
    outcome = apply(model, 60.0, cpoll(60.0, {1: (90, 0)}, uptime=5.0))
    assert outcome.reboot
    p1 = port(model.snapshot(), 1)
    assert p1["in_bcast_pps"] is None
    assert p1["storm"]["active"] is None
    assert model.snapshot()["storm_if_indexes"] is None


def test_no_packet_columns_no_rates() -> None:
    model = model_with_static()
    model.apply_counter(counter_poll(100.0, {1: (0, 0)}), mono=0.0, wall=T0)
    model.apply_counter(counter_poll(130.0, {1: (0, 0)}), mono=30.0, wall=T0)
    p1 = port(model.snapshot(), 1)
    assert p1["counters"]["in_broadcast_pkts"] is None
    assert p1["in_bcast_pps"] is None and p1["storm"]["active"] is None


def test_incomplete_packet_column_keeps_the_bit_rates() -> None:
    """Review 2: only the packet rates go; the 1.54.0 bit rates stay."""
    model = model_with_static()

    def cut(result: SnmpPollResult) -> SnmpPollResult:
        return replace(
            result, incomplete_columns=("ifHCInMulticastPkts",), truncated=False
        )

    apply(model, 0.0, cut(cpoll(0.0, {1: (0, 0)})))
    apply(model, 30.0, cut(cpoll(30.0, {1: (600, 300)})))
    snap = model.snapshot()
    assert snap["complete"] is True
    assert "ifHCInMulticastPkts" in snap["incomplete"]
    p1 = port(snap, 1)
    assert p1["rx_bps"] is not None and p1["tx_bps"] is not None
    # only the cut column's rate is unknown (and with it the storm state)
    assert p1["in_bcast_pps"] == pytest.approx(20.0)
    assert p1["in_mcast_pps"] is None
    assert p1["counters"]["in_multicast_pkts"] is None
    assert p1["storm"]["active"] is None
    # a cut octet column still truncates the whole poll
    apply(
        model,
        60.0,
        replace(
            cpoll(60.0, {1: (900, 450)}),
            incomplete_columns=("ifHCInOctets",),
            truncated=False,
        ),
    )
    assert model.snapshot()["complete"] is False


# --- storm in the model -------------------------------------------------------------


def storm_series(model: SwitchModel, rates: list[float], *, start: float = 0.0) -> list:
    """Counter polls every 30 s with the given broadcast rate on port 2."""
    outcomes = []
    count = 0
    for n, rate in enumerate(rates):
        t = start + 30.0 * n
        count += int(rate * 30)
        outcomes.append(apply(model, t, cpoll(t, {1: (0, 0), 2: (count, 0)})))
    return outcomes


def test_storm_starts_reports_and_ends() -> None:
    model = model_with_static()
    outcomes = storm_series(model, [0, 5, 5_000, 5_000])
    assert [o.storm_started for o in outcomes] == [False, False, False, True]
    snap = model.snapshot()
    assert snap["storm_if_indexes"] == [2]
    storm = port(snap, 2)["storm"]
    assert storm["active"] is True and storm["kinds"] == ["broadcast"]
    assert storm["since"] == (T0 + timedelta(seconds=60)).isoformat()
    assert storm["peak_pps"] == pytest.approx(5_000)
    assert port(snap, 1)["storm"]["active"] is False
    json.dumps(snap, allow_nan=False)
    # unreachable: every storm state unknown
    model.mark_unreachable()
    snap = model.snapshot()
    assert snap["storm_if_indexes"] is None
    assert port(snap, 2)["storm"]["active"] is None


def test_device_storm_list_is_none_while_a_port_is_undecided() -> None:
    """Review 1: one port on but not yet decided -> None, not []."""
    model = model_with_static()
    storm_series(model, [0, 5_000, 5_000])
    assert model.snapshot()["storm_if_indexes"] == [2]
    # the switch restarts (uptime 5 s); then the storm goes on
    assert apply(model, 90.0, cpoll(90.0, {1: (0, 0), 2: (0, 0)}, uptime=5.0)).reboot
    assert model.snapshot()["storm_if_indexes"] is None
    out = apply(model, 120.0, cpoll(120.0, {1: (0, 0), 2: (150_000, 0)}, uptime=35.0))
    assert not out.storm_started
    snap = model.snapshot()
    assert port(snap, 1)["storm"]["active"] is False
    assert port(snap, 2)["storm"]["active"] is None  # on for 30 s: undecided
    assert snap["storm_if_indexes"] is None  # not [] ("no storm")
    out = apply(model, 150.0, cpoll(150.0, {1: (0, 0), 2: (300_000, 0)}, uptime=65.0))
    assert out.storm_started
    assert model.snapshot()["storm_if_indexes"] == [2]
    # from a known "no storm", an undecided port keeps the list at []
    model = model_with_static()
    storm_series(model, [0, 0, 5_000])
    assert port(model.snapshot(), 2)["storm"]["active"] is False
    assert model.snapshot()["storm_if_indexes"] == []


def test_storm_unknown_while_not_complete() -> None:
    model = model_with_static()
    storm_series(model, [0, 5])
    for n in range(3):
        t = 60.0 + 30 * n
        apply(model, t, cpoll(t, {1: (0, 0), 2: (0, 0)}, truncated=True))
    assert port(model.snapshot(), 2)["storm"]["active"] is None


def test_renumbered_port_forgets_its_storm_state() -> None:
    model = model_with_static()
    storm_series(model, [0, 5_000, 5_000])
    assert port(model.snapshot(), 2)["storm"]["active"] is True
    names = {i: f"port {i}: Gigabit Copper" for i in range(1, 5)}
    names[2] = "port 9: moved"
    model.apply_static(static_poll(names=names), mono=91.0, wall=T0)
    assert port(model.snapshot(), 2)["storm"]["active"] is None


# --- protection block -----------------------------------------------------------------


def I(value: int) -> SnmpValue:
    return SnmpValue("integer", value)


def private(
    scalars: dict[str, SnmpValue] | None = None,
    columns: dict[str, dict[int, SnmpValue]] | None = None,
    *,
    supported: bool = True,
    complete: bool = True,
) -> SimpleNamespace:
    return SimpleNamespace(
        supported=supported,
        scalars=scalars or {},
        columns=columns or {},
        incomplete_columns=() if complete else ("loopbackDetectionState",),
        complete=complete,
    )


SCALARS = {
    "loopbackDetectionEnable": I(1),
    "loopbackDetectionInterval": I(30),
    "loopbackDetectionRecoveryTime": I(3),
    "stpEnable": I(0),
    "rstpEnable": I(0),
    "mstpEnable": I(0),
    "stpEnableStatus": I(0),
    "stpMode": I(0),
    "dosDefendGlobalEnable": I(0),
}


def columns(ld_on: set[int]) -> dict[str, dict[int, SnmpValue]]:
    rows = range(1, 5)
    return {
        "loopbackDetectionState": {n: I(int(n in ld_on)) for n in rows},
        "loopbackDetectionProcessMode": {n: I(1) for n in rows},
        "loopbackDetectionRecoverMode": {n: I(0) for n in rows},
        "stormControlBroadCastRate": {n: I(3 if n == 4 else 0) for n in rows},
        "stormControlMultiCastRate": {n: I(0) for n in rows},
        "stormControlULRate": {n: I(0) for n in rows},
    }


def loop_result(texts: dict[int, str]) -> SimpleNamespace:
    return private(
        columns={
            "loopbackDetectionLoopState": {
                n: SnmpValue("octets", t.encode()) for n, t in texts.items()
            },
            "loopbackDetectionBlockState": {
                n: SnmpValue("octets", b"---") for n in texts
            },
        }
    )


def test_profile_comes_from_sys_object_id() -> None:
    assert PRIVATE_PROFILES == {"1.3.6.1.4.1.11863.1.1.3": "tplink_sg3424"}
    model = model_with_static()
    assert model.private_profile == "tplink_sg3424"
    snap = model.snapshot()
    assert snap["device"]["private_profile"] == "tplink_sg3424"
    prot = snap["protection"]
    assert prot["supported"] is True
    assert prot["kinds"] == {"protection": "pending", "loop_state": "pending"}
    assert prot["loop_detected"] is None and prot["no_loop_protection"] is None
    assert port(snap, 1)["protection"]["looped"] is None


def test_without_profile_no_protection() -> None:
    model = model_with_static(sys_object_id="1.3.6.1.4.1.9.1.1")
    assert model.private_profile is None
    model.apply_private("protection", private(SCALARS, columns({1})), mono=0, wall=T0)
    snap = model.snapshot()
    assert snap["device"]["private_profile"] is None
    assert snap["protection"]["supported"] is False
    assert snap["protection"]["kinds"] == {"protection": "off", "loop_state": "off"}
    assert snap["protection"]["ld_if_indexes"] is None
    assert port(snap, 1)["protection"] is None


def test_protection_values_in_the_snapshot() -> None:
    model = model_with_static()
    model.apply_counter(
        counter_poll(100.0, dict.fromkeys(range(1, 5), (0, 0)), oper={3: 2}),
        mono=0.0,
        wall=T0,
    )
    model.apply_private(
        "protection",
        private(SCALARS, columns({1})),
        mono=1.0,
        wall=T0 + timedelta(seconds=1),
    )
    model.apply_private(
        "loop_state",
        loop_result({1: "---", 2: "Loop", 3: "---", 4: "N/A"}),
        mono=2.0,
        wall=T0 + timedelta(seconds=2),
    )
    snap = model.snapshot()
    json.dumps(snap, allow_nan=False)
    prot = snap["protection"]
    assert prot["polled_at"] == (T0 + timedelta(seconds=1)).isoformat()
    assert prot["loop_polled_at"] == (T0 + timedelta(seconds=2)).isoformat()
    assert prot["complete"] is True
    assert prot["kinds"] == {"protection": "ok", "loop_state": "ok"}
    assert prot["loop_detection"] == {
        "enabled": True,
        "interval_s": 30,
        "recovery_intervals": 3,
    }
    assert prot["stp"] == {"enabled": False, "mode": "off", "topology_changes": None}
    assert prot["ld_if_indexes"] == [1]
    assert prot["storm_control_if_indexes"] == [4]
    assert prot["unprotected_if_indexes_with_link"] == [2, 4]  # 3 is down
    assert prot["loop_if_indexes"] == [2]
    assert prot["loop_detected"] is True
    assert prot["no_loop_protection"] is False
    p2 = port(snap, 2)["protection"]
    assert p2 == {
        "ld_enabled": False,
        "ld_mode": "port_based",
        "ld_recover": "auto",
        "loop_state": "Loop",
        "block_state": "---",
        "looped": True,
        "blocked": False,
        "storm_control": {
            "broadcast": None,
            "multicast": None,
            "unknown_unicast": None,
        },
    }
    assert port(snap, 4)["protection"]["storm_control"]["broadcast"] == 512


def test_r1_from_the_last_complete_poll_and_failure_clears() -> None:
    model = model_with_static()
    unprotected = {**SCALARS, "loopbackDetectionEnable": I(0)}
    model.apply_private(
        "protection", private(unprotected, columns(set())), mono=0, wall=T0
    )
    assert model.snapshot()["protection"]["no_loop_protection"] is True
    # an incomplete poll shows its values but keeps R1 of the complete one
    model.apply_private(
        "protection",
        private(SCALARS, columns({1}), complete=False),
        mono=1,
        wall=T0,
    )
    prot = model.snapshot()["protection"]
    assert prot["complete"] is False and prot["no_loop_protection"] is True
    model.set_private_status("protection", "failed")
    prot = model.snapshot()["protection"]
    assert prot["kinds"]["protection"] == "failed"
    assert prot["no_loop_protection"] is None
    assert prot["loop_detection"]["enabled"] is None and prot["polled_at"] is None


def test_unsupported_and_suspended() -> None:
    model = model_with_static()
    model.apply_private("loop_state", private(supported=False), mono=0, wall=T0)
    assert model.snapshot()["protection"]["kinds"]["loop_state"] == "unsupported"
    model.apply_private("loop_state", loop_result({1: "Loop"}), mono=1, wall=T0)
    assert model.snapshot()["protection"]["loop_detected"] is True
    model.set_private_status("loop_state", "suspended")
    prot = model.snapshot()["protection"]
    assert prot["kinds"]["loop_state"] == "suspended"
    assert prot["loop_detected"] is None and prot["loop_if_indexes"] is None
    with pytest.raises(ValueError):
        model.set_private_status("fdb", "ok")
    with pytest.raises(ValueError):
        model.set_private_status("loop_state", "broken")
    with pytest.raises(ValueError):
        model.apply_private("fdb", private(), mono=0, wall=T0)


async def test_measured_switch_end_to_end() -> None:
    """Static, counter and both private polls of the simulated TL-SG3424."""
    async with running_switch("tl_sg3424_measured") as kit:
        client = SnmpSwitchClient(kit.host, kit.port, KIT_COMMUNITY, private_pause=0)
        model = SwitchModel("entry1", "192.0.2.1")
        model.apply_static(await client.async_poll(static=True), mono=0.0, wall=T0)
        model.apply_counter(await client.async_poll(), mono=1.0, wall=T0)
        for kind in (PRIVATE_PROTECTION, PRIVATE_LOOP_STATE):
            model.apply_private(
                kind, await client.async_poll_private(kind), mono=2.0, wall=T0
            )
    snap = model.snapshot()
    prot = snap["protection"]
    assert prot["supported"] and prot["complete"]
    assert prot["ld_if_indexes"] == LD_ON_PORTS
    assert prot["stp"]["mode"] == "off"
    assert prot["storm_control_if_indexes"] == []
    assert prot["loop_detected"] is False and prot["loop_if_indexes"] == []
    assert prot["no_loop_protection"] is False
    assert len(prot["dos_prevention"]["types"]) == 8
    assert all(port(snap, n)["protection"]["ld_enabled"] for n in LD_ON_PORTS)
    assert port(snap, 1)["counters"]["in_broadcast_pkts"] is not None
    json.dumps(snap, allow_nan=False)
