"""Tests for ``switch_coordinator.py`` (managed switch, package 2).

Every test talks only to the simulated agent of ``tests/snmp_switch_kit.py``
on 127.0.0.1 (the UDP guard in ``tests/conftest.py`` enforces loopback).
Home Assistant is a ``MagicMock`` like in ``tests/test_coordinator.py``; the
coordinator's monotonic clock is a fake one the tests move by hand, so rates
and the 10-minute static schedule are exact. The kit's counters and uptime
are changed directly in its OID table between polls.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from homeassistant.helpers.update_coordinator import UpdateFailed
from pysnmp.proto.api import v2c

from custom_components.openwrt_router import switch_coordinator as sc
from custom_components.openwrt_router.switch_coordinator import (
    RUNTIME_ATTR,
    SwitchCoordinator,
    clamp_scan_interval,
)
from tests.snmp_switch_kit import (
    IF_ENTRY,
    IFX_ENTRY,
    KIT_COMMUNITY,
    SimulatedSwitch,
    running_switch,
)

SYS_DESCR = "1.3.6.1.2.1.1.1.0"
SYS_UPTIME = (1, 3, 6, 1, 2, 1, 1, 3, 0)
IF_DESCR_COLUMN = f"{IF_ENTRY}.2"


class FakeClock:
    """Monotonic clock moved by the test."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now


def _oid(text: str) -> tuple[int, ...]:
    return tuple(int(x) for x in text.split("."))


def make(
    kit: SimulatedSwitch,
    clock: FakeClock | None = None,
    *,
    community: str = KIT_COMMUNITY,
    **kwargs: Any,
) -> SwitchCoordinator:
    return SwitchCoordinator(
        MagicMock(),
        host=kit.host,
        port=kit.port,
        community=community,
        entry_id="switch-entry",
        timeout=kwargs.pop("timeout", 0.5),
        retries=kwargs.pop("retries", 0),
        private_pause=kwargs.pop("private_pause", 0.0),
        monotonic=clock or FakeClock(),
        utcnow=lambda: datetime(2026, 11, 30, 12, 0, tzinfo=UTC),
        **kwargs,
    )


def static_polls(kit: SimulatedSwitch) -> int:
    """Static polls the kit saw (each starts with a GET including sysDescr)."""
    return sum(1 for r in kit.requests if r.pdu == "get" and SYS_DESCR in r.oids)


def counter_polls(kit: SimulatedSwitch) -> int:
    """Counter polls: a GET of sysUpTime alone."""
    uptime = ".".join(map(str, SYS_UPTIME))
    return sum(1 for r in kit.requests if r.pdu == "get" and r.oids == (uptime,))


def uptime_ticks(kit: SimulatedSwitch) -> int:
    return int(kit.table[SYS_UPTIME])


def advance(
    kit: SimulatedSwitch,
    clock: FakeClock,
    seconds: float,
    traffic: dict[int, tuple[int, int]] | None = None,
    *,
    width: int = 64,
) -> None:
    """Move time by ``seconds`` on both sides and add octets per port."""
    clock.now += seconds
    kit.table[SYS_UPTIME] = v2c.TimeTicks(uptime_ticks(kit) + round(seconds * 100))
    for index, (rx, tx) in (traffic or {}).items():
        if width == 64:
            cols, cls, mod = (f"{IFX_ENTRY}.6", f"{IFX_ENTRY}.10"), v2c.Counter64, 2**64
        else:
            cols, cls, mod = (f"{IF_ENTRY}.10", f"{IF_ENTRY}.16"), v2c.Counter32, 2**32
        for col, add in zip(cols, (rx, tx), strict=True):
            key = _oid(f"{col}.{index}")
            kit.table[key] = cls((int(kit.table[key]) + add) % mod)


def port(data: dict[str, Any], index: int) -> dict[str, Any]:
    return next(p for p in data["ports"] if p["if_index"] == index)


async def test_first_refresh_static_then_counters() -> None:
    async with running_switch() as kit:
        coord = make(kit)
        data = await coord._async_update_data()
        assert static_polls(kit) == 1 and counter_polls(kit) == 1
        first_static = next(
            i for i, r in enumerate(kit.requests) if SYS_DESCR in r.oids
        )
        first_counter = next(
            i
            for i, r in enumerate(kit.requests)
            if r.oids == (".".join(map(str, SYS_UPTIME)),)
        )
        assert first_static == 0 < first_counter
        assert data["reachable"] is True and data["complete"] is True
        assert data["entry_id"] == "switch-entry" and data["host"] == "127.0.0.1"
        assert len(data["ports"]) == 26  # 27 interfaces, the VLAN is not a port
        assert data["device"]["model"] == "TL-SG3424"
        assert data["device"]["manufacturer"] == "TP-Link"
        assert data["device"]["bridge_mac"] == "c0:4a:00:a1:b2:c3"
        assert data["device"]["counter_width"] == 64
        assert data["device"]["uptime_s"] == pytest.approx(1234567.89)
        assert port(data, 1)["oper_state"] == "up"
        assert port(data, 3)["oper_state"] == "down"
        assert port(data, 1)["speed_mbps"] is None  # tl_sg3424 kit variant: speed 0
        assert all(p["rx_bps"] is None for p in data["ports"])  # first counter poll
        assert data["static_polled_at"] == "2026-11-30T12:00:00+00:00"


async def test_refresh_through_home_assistant_path() -> None:
    async with running_switch() as kit:
        coord = make(kit)
        await coord.async_refresh()
        assert coord.last_update_success is True
        assert coord.data["reachable"] is True


async def test_static_poll_every_10min() -> None:
    async with running_switch() as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        await coord._async_update_data()
        for step in (30, 30, 539):  # t = 30, 60, 599
            advance(kit, clock, step)
            await coord._async_update_data()
        assert static_polls(kit) == 1 and counter_polls(kit) == 4
        advance(kit, clock, 1)  # t = 600: due
        await coord._async_update_data()
        assert static_polls(kit) == 2 and counter_polls(kit) == 5
        advance(kit, clock, 30)
        await coord._async_update_data()
        assert static_polls(kit) == 2


async def test_timeout_raises_update_failed() -> None:
    async with running_switch() as kit:
        coord = make(kit, community="not-the-kit-community", timeout=0.2)
        with pytest.raises(UpdateFailed, match="did not answer"):
            await coord._async_update_data()
        assert coord.data["reachable"] is False
        assert coord.data["ports"] == []
        # Through Home Assistant's refresh: no exception, success is False.
        await coord.async_refresh()
        assert coord.last_update_success is False


async def test_static_due_again_after_failed_static_poll() -> None:
    async with running_switch("slow", delay=0.5) as kit:
        coord = make(kit, timeout=0.2)
        with pytest.raises(UpdateFailed):
            await coord._async_update_data()
        kit.delay = 0.0
        data = await coord._async_update_data()
        assert data["reachable"] is True
        assert len(data["ports"]) == 26


def _texts(exc: BaseException) -> list[str]:
    out = [str(exc), repr(exc), *map(str, exc.args)]
    for linked in (exc.__cause__, exc.__context__):
        if linked is not None:
            out += [str(linked), repr(linked)]
    return out


async def test_community_never_in_update_failed(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    secret = "TopSecret-c0mm"
    async with running_switch() as kit:
        coord = make(kit, community=secret, timeout=0.2)
        with pytest.raises(UpdateFailed) as info:
            await coord._async_update_data()
        assert info.value.__cause__ is None and info.value.__context__ is None
        await coord.async_refresh()  # HA logs the failure text
        assert coord.last_exception is not None
        texts = _texts(info.value) + _texts(coord.last_exception) + [repr(coord)]
        for text in [*texts, caplog.text]:
            assert secret not in text
    # A switch that answers with an error: SnmpResponseError path.
    async with running_switch("garbage", garbage_mode="error_status") as kit:
        coord = make(kit)
        with pytest.raises(UpdateFailed, match="SNMP error") as info:
            await coord._async_update_data()
        for text in [*_texts(info.value), caplog.text]:
            assert KIT_COMMUNITY not in text


async def test_community_masked_even_if_a_library_quoted_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with running_switch() as kit:
        coord = make(kit)

        async def leaky(*, static: bool = False) -> Any:
            raise sc.SnmpError(f"bad message for {KIT_COMMUNITY}")

        monkeypatch.setattr(coord.client, "async_poll", leaky)
        with pytest.raises(UpdateFailed) as info:
            await coord._async_update_data()
        assert KIT_COMMUNITY not in str(info.value)
        assert "***" in str(info.value)

        async def broken(*, static: bool = False) -> Any:
            raise RuntimeError(f"library text with {KIT_COMMUNITY}")

        monkeypatch.setattr(coord.client, "async_poll", broken)
        with pytest.raises(UpdateFailed, match="unexpected RuntimeError") as info:
            await coord._async_update_data()
        assert KIT_COMMUNITY not in str(info.value)


async def test_rates_after_two_polls_match_kit_counters() -> None:
    async with running_switch() as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        await coord._async_update_data()
        advance(kit, clock, 30, {1: (3_000_000, 600_000), 2: (0, 75)})
        data = await coord._async_update_data()
        assert port(data, 1)["rx_bps"] == pytest.approx(3_000_000 * 8 / 30)
        assert port(data, 1)["tx_bps"] == pytest.approx(600_000 * 8 / 30)
        assert port(data, 2)["rx_bps"] == 0.0
        assert port(data, 2)["tx_bps"] == pytest.approx(20.0)
        assert port(data, 1)["counters"]["in_octets"] == int(
            kit.table[_oid(f"{IFX_ENTRY}.6.1")]
        )


async def test_rates_32bit_device_with_wrap() -> None:
    async with running_switch("no_ifx") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        key = _oid(f"{IF_ENTRY}.10.1")
        kit.table[key] = v2c.Counter32(2**32 - 500)
        await coord._async_update_data()
        advance(kit, clock, 30, {1: (1_500, 0)}, width=32)
        data = await coord._async_update_data()
        assert int(kit.table[key]) == 1_000  # wrapped
        assert port(data, 1)["counter_width"] == 32
        assert port(data, 1)["rx_bps"] == pytest.approx(1_500 * 8 / 30)
        # A gap beyond the 1 Gbit/s bound (speed unknown): no rate.
        advance(kit, clock, 40, {1: (1_500, 0)}, width=32)
        data = await coord._async_update_data()
        assert port(data, 1)["rx_bps"] is None


async def test_reboot_triggers_static_poll_and_unknown_rates() -> None:
    async with running_switch() as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        await coord._async_update_data()
        advance(kit, clock, 30, {1: (1_000, 1_000)})
        data = await coord._async_update_data()
        assert port(data, 1)["rx_bps"] is not None
        assert static_polls(kit) == 1
        clock.now += 30
        kit.table[SYS_UPTIME] = v2c.TimeTicks(1_500)  # 15 s after a restart
        data = await coord._async_update_data()
        assert static_polls(kit) == 2  # at once, not after 10 minutes
        assert all(p["rx_bps"] is None and p["tx_bps"] is None for p in data["ports"])
        assert data["device"]["uptime_s"] == 15.0
        # The poll after that has rates again.
        advance(kit, clock, 30, {1: (300, 0)})
        data = await coord._async_update_data()
        assert port(data, 1)["rx_bps"] == pytest.approx(80.0)
        assert static_polls(kit) == 2


async def test_interface_change_triggers_static_poll() -> None:
    async with running_switch() as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        await coord._async_update_data()
        # A module is plugged in: interface 28 appears (a copy of port 2).
        for col in (2, 3, 5, 6, 7, 8, 10, 13, 14, 16, 19, 20):
            kit.put(f"{IF_ENTRY}.{col}.28", kit.table[_oid(f"{IF_ENTRY}.{col}.2")])
        for col in (1, 6, 10, 15, 18):
            kit.put(f"{IFX_ENTRY}.{col}.28", kit.table[_oid(f"{IFX_ENTRY}.{col}.2")])
        advance(kit, clock, 30)
        data = await coord._async_update_data()
        assert static_polls(kit) == 2
        assert 28 in [p["if_index"] for p in data["ports"]]


async def test_32bit_device_caps_interval(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger=sc.__name__)
    async with running_switch("no_ifx") as kit:
        clock = FakeClock()
        coord = make(kit, clock, scan_interval=120)
        assert coord.update_interval == timedelta(seconds=120)
        await coord._async_update_data()
        assert coord.update_interval == timedelta(seconds=25)
        assert sc.MAX_INTERVAL_32BIT_S == 25
        assert coord.configured_interval == 120
        advance(kit, clock, 30)
        await coord._async_update_data()
        lines = [r for r in caplog.records if "32-bit" in r.getMessage()]
        assert len(lines) == 1
    async with running_switch() as kit:
        coord = make(kit, scan_interval=120)
        await coord._async_update_data()
        assert coord.update_interval == timedelta(seconds=120)
    async with running_switch("no_ifx") as kit:
        coord = make(kit, scan_interval=20)  # already below the cap
        await coord._async_update_data()
        assert coord.update_interval == timedelta(seconds=20)


async def test_polls_do_not_overlap() -> None:
    async with running_switch("slow", delay=0.02) as kit:
        coord = make(kit)
        first, second = await asyncio.gather(
            coord._async_update_data(), coord._async_update_data()
        )
        assert first == second
        assert static_polls(kit) == 1 and counter_polls(kit) == 1
        # Requests never overlap: each one arrives after the previous answer.
        for before, after in zip(kit.requests, kit.requests[1:], strict=False):
            assert before.answered_at is not None
            assert after.received_at >= before.answered_at
        # Home Assistant's own refresh path does not overlap either.
        await asyncio.gather(coord.async_refresh(), coord.async_refresh())
        for before, after in zip(kit.requests, kit.requests[1:], strict=False):
            assert after.received_at >= before.answered_at


async def test_joined_poll_shares_failure() -> None:
    async with running_switch() as kit:
        coord = make(kit, community="wrong-one", timeout=0.2)
        results = await asyncio.gather(
            coord._async_update_data(),
            coord._async_update_data(),
            return_exceptions=True,
        )
        assert all(isinstance(r, UpdateFailed) for r in results)


async def test_poll_deadline_is_45_seconds(monkeypatch: pytest.MonkeyPatch) -> None:
    """B11: the real 45 s deadline, by moving the event loop's clock."""
    assert sc.POLL_DEADLINE_S == 45.0
    loop = asyncio.get_running_loop()
    real_time = loop.time
    skew = [0.0]
    loop.time = lambda: real_time() + skew[0]  # type: ignore[method-assign]
    try:
        async with running_switch() as kit:
            coord = make(kit)
            real_poll = coord.client.async_poll
            step = [22.0]

            async def slow_poll(*, static: bool = False) -> Any:
                skew[0] += step[0]  # this poll "took" step seconds
                return await real_poll(static=static)

            monkeypatch.setattr(coord.client, "async_poll", slow_poll)
            # Static + counter poll: 2 x 22 s = 44 s, inside the deadline.
            data = await coord._async_update_data()
            assert data["reachable"] is True
            # One counter poll of 46 s: over it.
            step[0] = 46.0
            with pytest.raises(UpdateFailed, match="longer than 45 s"):
                await coord._async_update_data()
            assert coord.data["reachable"] is False
    finally:
        del loop.time


async def test_recovery_after_failure_uses_normal_rules() -> None:
    async with running_switch() as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        await coord._async_update_data()
        advance(kit, clock, 30, {1: (300, 0)})

        async def down(*, static: bool = False) -> Any:
            raise sc.SnmpTimeoutError("no answer")

        real = coord.client.async_poll
        coord.client.async_poll = down  # type: ignore[method-assign]
        with pytest.raises(UpdateFailed):
            await coord._async_update_data()
        assert coord.data["reachable"] is False
        assert all(p["rx_bps"] is None for p in coord.data["ports"])
        coord.client.async_poll = real  # type: ignore[method-assign]
        advance(kit, clock, 30, {1: (300, 0)})
        data = await coord._async_update_data()
        assert data["reachable"] is True
        # 64-bit delta over the whole 60 s since the last good poll.
        assert port(data, 1)["rx_bps"] == pytest.approx(600 * 8 / 60)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (5, 15),
        (15, 15),
        (30, 30),
        (299.9, 299),
        (1000, 300),
        ("x", 30),
        (None, 30),
        (True, 30),
        (float("nan"), 30),
    ],
)
def test_clamp_scan_interval(value: Any, expected: int) -> None:
    assert clamp_scan_interval(value) == expected


def test_built_from_entry() -> None:
    entry = MagicMock()
    entry.entry_id = "abc"
    entry.data = {
        "device_kind": "snmp_switch",
        "host": "127.0.0.1",
        "port": 1161,
        "community": "c0mm",
        "snmp_version": "2c",
    }
    entry.options = {"scan_interval": 60}
    coord = SwitchCoordinator(MagicMock(), entry)
    assert coord.update_interval == timedelta(seconds=60)
    assert coord.client.host == "127.0.0.1" and coord.client.port == 1161
    assert coord.config_entry is entry
    assert "c0mm" not in repr(coord)
    entry.options = {}
    assert SwitchCoordinator(MagicMock(), entry).update_interval == timedelta(
        seconds=30
    )
    entry.data = {"host": "127.0.0.1"}
    with pytest.raises(TypeError):
        SwitchCoordinator(MagicMock(), entry)


def test_runtime_attribute_name() -> None:
    # Contract 7.5: never "coordinator", so fleet loops skip switch entries.
    assert RUNTIME_ATTR == "switch_coordinator"
    runtime = SimpleNamespace(**{RUNTIME_ATTR: object()})
    assert getattr(runtime, "coordinator", None) is None


async def test_measured_layout_speeds_and_non_ports() -> None:
    # Layout and speeds measured read-only on the real switch (2026-11-30).
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        data = await coord._async_update_data()
        # Exactly ports 1-24: AUX (23), Loopback (24) and Vlan-interface10
        # (ifType 6!) are out because ifConnectorPresent is false(2).
        assert [p["if_index"] for p in data["ports"]] == list(range(1, 25))
        assert port(data, 2)["speed_mbps"] == 1000
        assert port(data, 8)["speed_mbps"] == 100
        assert port(data, 1)["speed_mbps"] is None  # down: 0
        assert port(data, 1)["oper_state"] == "down"
        assert port(data, 2)["oper_state"] == "up"
        # Up port with a known speed: the absurd check uses it (1.5 x 100 Mbit).
        advance(kit, clock, 30, {8: (375_000_000, 1_000)})
        data = await coord._async_update_data()
        assert port(data, 8)["rx_bps"] == pytest.approx(100e6)
        assert port(data, 8)["tx_bps"] == pytest.approx(1_000 * 8 / 30)
        advance(kit, clock, 30, {8: (600_000_000, 0)})
        data = await coord._async_update_data()
        assert port(data, 8)["rx_bps"] is None  # 160 Mbit/s on a 100 Mbit port
        assert static_polls(kit) == 1  # no false "interfaces changed"


# --- fix round of PR #95 ------------------------------------------------------


async def test_lasting_list_mismatch_does_not_poll_static_every_refresh() -> None:
    """B10/P2-5: ifOperStatus lists an index ifType never lists."""
    async with running_switch() as kit:
        kit.put(f"{IF_ENTRY}.8.99", v2c.Integer(1))  # ifOperStatus only
        clock = FakeClock()
        coord = make(kit, clock)
        await coord._async_update_data()
        for _ in range(5):
            advance(kit, clock, 30)
            await coord._async_update_data()
        assert static_polls(kit) == 1 and counter_polls(kit) == 6


async def test_interface_change_static_poll_at_most_once_per_10_min() -> None:
    """B10: a flapping interface set gives one extra static poll per 10 min."""
    extra = f"{IF_ENTRY}.8.28"
    async with running_switch() as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        await coord._async_update_data()
        for t, present in ((30, True), (60, False), (90, True), (120, False)):
            if present:
                kit.put(extra, v2c.Integer(1))
            else:
                kit.remove(extra)
            advance(kit, clock, 30)
            await coord._async_update_data()
            assert static_polls(kit) == 2, t  # only the first change
        # A restart still triggers at once, despite the limit.
        clock.now += 30
        kit.table[SYS_UPTIME] = v2c.TimeTicks(1_000)
        await coord._async_update_data()
        assert static_polls(kit) == 3
        # After 10 minutes a change may trigger again.
        clock.now += 600
        kit.table[SYS_UPTIME] = v2c.TimeTicks(1_000 + 63_000)
        await coord._async_update_data()  # regular static poll (due)
        assert static_polls(kit) == 4
        kit.put(extra, v2c.Integer(1))
        advance(kit, clock, 30)
        await coord._async_update_data()
        assert static_polls(kit) == 5


async def test_restart_static_poll_stays_due_when_it_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """B11: the static poll a restart asked for is retried next refresh."""
    async with running_switch() as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        await coord._async_update_data()
        real_poll = coord.client.async_poll

        async def static_fails(*, static: bool = False) -> Any:
            if static:
                raise sc.SnmpTimeoutError("no answer")
            return await real_poll(static=static)

        monkeypatch.setattr(coord.client, "async_poll", static_fails)
        clock.now += 30
        kit.table[SYS_UPTIME] = v2c.TimeTicks(1_500)  # restarted
        with pytest.raises(UpdateFailed):
            await coord._async_update_data()
        monkeypatch.setattr(coord.client, "async_poll", real_poll)
        kit.requests.clear()
        advance(kit, clock, 30)
        await coord._async_update_data()
        assert static_polls(kit) == 1  # first thing of this refresh
        assert SYS_DESCR in kit.requests[0].oids


async def test_cancelled_leader_fails_the_joined_refresh() -> None:
    """B11: a refresh that joined a cancelled poll does not report success."""
    async with running_switch("slow", delay=0.0) as kit:
        coord = make(kit, timeout=2.0)
        await coord._async_update_data()  # a success before
        kit.delay = 0.2
        leader = asyncio.create_task(coord._async_update_data())
        await asyncio.sleep(0.05)
        joiner = asyncio.create_task(coord._async_update_data())
        await asyncio.sleep(0.05)
        leader.cancel()
        with pytest.raises(asyncio.CancelledError):
            await leader
        with pytest.raises(UpdateFailed, match="cancelled"):
            await joiner


async def test_model_error_keeps_traceback_at_debug(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B11: model errors keep their traceback (DEBUG); library errors do not."""
    caplog.set_level(logging.DEBUG, logger=sc.__name__)
    async with running_switch() as kit:
        coord = make(kit)

        def bug(*args: Any, **kwargs: Any) -> Any:
            raise ValueError("model bug")

        monkeypatch.setattr(coord._model, "apply_counter", bug)
        with pytest.raises(UpdateFailed, match="unexpected ValueError"):
            await coord._async_update_data()
        traced = [r for r in caplog.records if r.exc_info is not None]
        assert len(traced) == 1 and traced[0].levelno == logging.DEBUG
        assert "model bug" in caplog.text
        caplog.clear()

        async def library(*, static: bool = False) -> Any:
            raise RuntimeError(f"library text with {KIT_COMMUNITY}")

        monkeypatch.setattr(coord.client, "async_poll", library)
        with pytest.raises(UpdateFailed, match="unexpected RuntimeError"):
            await coord._async_update_data()
        assert all(r.exc_info is None for r in caplog.records)
        assert KIT_COMMUNITY not in caplog.text


async def test_mask_never_rewrites_the_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """B11: a community that is part of the host leaves our words alone."""
    async with running_switch() as kit:
        coord = make(kit, community="127.0")

        async def leaky(*, static: bool = False) -> Any:
            raise sc.SnmpError("quoted 127.0 here")

        monkeypatch.setattr(coord.client, "async_poll", leaky)
        with pytest.raises(UpdateFailed) as info:
            await coord._async_update_data()
        text = str(info.value)
        assert text.startswith(f"Switch 127.0.0.1:{kit.port}: SNMP error")
        assert text.endswith("quoted *** here")
        assert "<masked>" in repr(vars(coord))
        assert "127.0'" not in repr(vars(coord))


async def test_snapshot_never_holds_error_or_community() -> None:
    """B11: a diagnostics dump of the snapshot shows no secret, no error."""
    secret = "Dump-Secret-77"
    async with running_switch() as kit:
        coord = make(kit, community=secret, timeout=0.2)
        with pytest.raises(UpdateFailed) as info:
            await coord._async_update_data()
        dumped = json.dumps(coord.data)
        assert secret not in dumped
        assert str(info.value) not in dumped
        assert "did not answer" not in dumped
    async with running_switch() as kit:
        coord = make(kit)
        data = await coord._async_update_data()
        assert KIT_COMMUNITY not in json.dumps(data)


async def test_counter_time_stamp_is_the_middle_of_the_poll(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """B11: mono passed to the model is end - duration / 2."""
    async with running_switch() as kit:
        clock = FakeClock(1000.0)
        coord = make(kit, clock)
        real_poll = coord.client.async_poll
        seen: list[float] = []
        real_apply = coord._model.apply_counter

        async def four_seconds(*, static: bool = False) -> Any:
            result = await real_poll(static=static)
            clock.now += 4.0
            return result

        def spy(result: Any, *, mono: Any, wall: Any) -> Any:
            seen.append(mono)
            return real_apply(result, mono=mono, wall=wall)

        monkeypatch.setattr(coord.client, "async_poll", four_seconds)
        monkeypatch.setattr(coord._model, "apply_counter", spy)
        await coord._async_update_data()
        # static poll: 1000 -> 1004; counter poll: 1004 -> 1008, middle 1006
        assert seen == [1006.0]


def test_default_clock_is_monotonic() -> None:
    """B11/A7: rates use time.monotonic unless a test injects a clock."""
    coord = SwitchCoordinator(MagicMock(), host="127.0.0.1", community="x")
    assert coord._monotonic is time.monotonic
