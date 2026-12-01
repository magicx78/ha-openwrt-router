"""Private polls of the switch coordinator (1.55.0, package W3).

Only the simulated agent on 127.0.0.1; the clock is the fake one of
``tests/test_switch_coordinator.py``. Failures of a private poll are made by
replacing the client's ``async_poll_private``.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import pytest
from pysnmp.proto.api import v2c

from custom_components.openwrt_router import switch_coordinator as sc
from custom_components.openwrt_router.snmp_api import SnmpTimeoutError
from tests.snmp_switch_kit import (
    IFX_ENTRY,
    LD_PORT_ENTRY,
    TPLINK,
    SimulatedSwitch,
    running_switch,
)
from tests.test_switch_coordinator import (
    SYS_UPTIME,
    FakeClock,
    advance,
    make,
    port,
)

LOOP_COLUMN = f"{LD_PORT_ENTRY}.5"


def private_requests(kit: SimulatedSwitch) -> list[Any]:
    return [r for r in kit.requests if any(o.startswith(f"{TPLINK}.") for o in r.oids)]


def loop_polls(kit: SimulatedSwitch) -> int:
    return sum(1 for r in kit.requests if r.oids == (LOOP_COLUMN,))


def protection_polls(kit: SimulatedSwitch) -> int:
    """Each protection poll starts with one GET of the scalars."""
    return sum(
        1
        for r in kit.requests
        if r.pdu == "get" and any(o.startswith(f"{TPLINK}.") for o in r.oids)
    )


async def refresh(coord: sc.SwitchCoordinator) -> dict[str, Any]:
    data = await coord._async_update_data()
    coord.data = data
    return data


async def test_schedule_loop_state_first_then_protection() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        data = await refresh(coord)
        assert private_requests(kit) == []  # never in the first refresh
        assert data["protection"]["kinds"] == {
            "protection": "pending",
            "loop_state": "pending",
        }
        advance(kit, clock, 30)
        data = await refresh(coord)
        assert loop_polls(kit) == 1 and protection_polls(kit) == 0
        assert data["protection"]["kinds"]["loop_state"] == "ok"
        assert data["protection"]["loop_detected"] is False
        advance(kit, clock, 30)
        data = await refresh(coord)
        assert loop_polls(kit) == 1 and protection_polls(kit) == 1
        assert data["protection"]["kinds"] == {"protection": "ok", "loop_state": "ok"}
        assert data["protection"]["ld_if_indexes"] == [8, 9, *range(12, 25)]
        assert data["protection"]["no_loop_protection"] is False
        assert data["reachable"] is True
        # nothing private until loop_state is due again (120 s after +30 s)
        for _ in range(2):
            advance(kit, clock, 30)
            await refresh(coord)
        assert loop_polls(kit) == 1 and protection_polls(kit) == 1
        advance(kit, clock, 30)  # +150 s
        await refresh(coord)
        assert loop_polls(kit) == 2 and protection_polls(kit) == 1
        # protection again 600 s after +60 s, i.e. at +660 s
        for _ in range(16):  # up to +630 s
            advance(kit, clock, 30)
            await refresh(coord)
        assert protection_polls(kit) == 1
        advance(kit, clock, 30)
        await refresh(coord)
        assert protection_polls(kit) == 2


async def test_switch_without_private_mib_is_asked_once_per_kind() -> None:
    """Protection: off after one GET. loop_state (no scalars): an empty table
    is "no data" and stays scheduled every 120 s (review 3)."""
    async with running_switch("tl_sg3424") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        for _ in range(3):
            data = await refresh(coord)
            advance(kit, clock, 30)
        assert data["protection"]["kinds"] == {
            "protection": "unsupported",
            "loop_state": "ok",
        }
        assert data["protection"]["loop_detected"] is None  # no data
        assert protection_polls(kit) == 1 and loop_polls(kit) == 1
        for _ in range(30):  # 900 s
            data = await refresh(coord)
            advance(kit, clock, 30)
        assert protection_polls(kit) == 1
        assert loop_polls(kit) == 8  # every 120 s
        assert data["protection"]["loop_detected"] is None
        assert data["reachable"] is True


async def test_empty_loop_table_then_rows_is_read_again() -> None:
    """Review 3: an empty loop table (LD off?) never switches loop_state off."""
    async with running_switch("tl_sg3424_measured") as kit:
        saved = {
            key: value
            for key, value in kit.table.items()
            if ".".join(map(str, key)).startswith(f"{LD_PORT_ENTRY}.5.")
            or ".".join(map(str, key)).startswith(f"{LD_PORT_ENTRY}.6.")
        }
        for key in saved:
            kit.remove(key)
        clock = FakeClock()
        coord = make(kit, clock)
        for _ in range(2):
            data = await refresh(coord)
            advance(kit, clock, 30)
        assert data["protection"]["kinds"]["loop_state"] == "ok"
        assert data["protection"]["loop_detected"] is None
        for key, value in saved.items():
            kit.put(key, value)
        kit.put(f"{LD_PORT_ENTRY}.5.14", v2c.OctetString(b"Loop"))
        for _ in range(5):
            data = await refresh(coord)
            advance(kit, clock, 30)
        assert data["protection"]["loop_detected"] is True


async def test_no_profile_no_private_polls() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        kit.put("1.3.6.1.2.1.1.2.0", v2c.ObjectIdentifier("1.3.6.1.4.1.9.1.1"))
        clock = FakeClock()
        coord = make(kit, clock)
        for _ in range(4):
            data = await refresh(coord)
            advance(kit, clock, 30)
    assert private_requests(kit) == []
    assert data["device"]["private_profile"] is None
    assert data["protection"]["kinds"] == {"protection": "off", "loop_state": "off"}


def failing(coord: sc.SwitchCoordinator, calls: list[str]) -> Any:
    original = coord.client.async_poll_private

    async def fail(kind: str) -> Any:
        calls.append(kind)
        raise SnmpTimeoutError("no answer")

    coord.client.async_poll_private = fail  # type: ignore[method-assign]
    return original


async def test_failure_backs_off_and_never_makes_unreachable(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=sc.__name__)
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        calls: list[str] = []
        await refresh(coord)
        original = failing(coord, calls)
        advance(kit, clock, 30)
        data = await refresh(coord)  # loop_state fails
        assert data["reachable"] is True
        assert data["protection"]["kinds"]["loop_state"] == "failed"
        assert data["protection"]["loop_detected"] is None
        advance(kit, clock, 30)
        await refresh(coord)  # protection fails too
        assert calls == ["loop_state", "protection"]
        # loop_state backs off 240 s, then 480 s
        times: list[float] = []
        start = clock.now
        for _ in range(60):
            advance(kit, clock, 30)
            before = len(calls)
            await refresh(coord)
            if len(calls) > before and calls[-1] == "loop_state":
                times.append(clock.now - start)
        gaps = [b - a for a, b in zip([0.0, *times], times, strict=False)]
        assert gaps[:3] == [210.0, 480.0, 960.0]  # first was due 240 s after +30
        failures = [r for r in caplog.records if "poll failed" in r.getMessage()]
        assert len(failures) == 2  # once per kind, not once per try
        assert all("no answer" in r.getMessage() for r in failures)
        # recovery
        coord.client.async_poll_private = original  # type: ignore[method-assign]
        for _ in range(130):
            advance(kit, clock, 30)
            data = await refresh(coord)
        assert data["protection"]["kinds"] == {"protection": "ok", "loop_state": "ok"}
        assert any("works again" in r.getMessage() for r in caplog.records)


async def test_backoff_is_at_most_one_hour() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        await refresh(coord)
        failing(coord, [])
        for _ in range(400):
            advance(kit, clock, 30)
            await refresh(coord)
        assert coord._private_backoff["loop_state"] == sc.PRIVATE_MAX_BACKOFF_S
        assert coord._private_backoff["protection"] == sc.PRIVATE_MAX_BACKOFF_S


def reboot(kit: SimulatedSwitch, clock: FakeClock, seconds: float = 30.0) -> None:
    clock.now += seconds
    kit.table[SYS_UPTIME] = v2c.TimeTicks(500)


async def test_crash_guard_suspends_a_kind_whose_poll_failed_before_a_restart(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        await refresh(coord)
        calls: list[str] = []
        original = failing(coord, calls)
        advance(kit, clock, 30)
        await refresh(coord)  # loop_state fails: suspect
        coord.client.async_poll_private = original  # type: ignore[method-assign]
        reboot(kit, clock)
        data = await refresh(coord)
        assert data["protection"]["kinds"]["loop_state"] == "suspended"
        assert any("restarted after a failed" in r.getMessage() for r in caplog.records)
        loops = loop_polls(kit)
        for _ in range(20):
            advance(kit, clock, 30)
            data = await refresh(coord)
        assert loop_polls(kit) == loops  # never again
        assert data["protection"]["kinds"] == {
            "protection": "ok",
            "loop_state": "suspended",
        }


async def test_unrelated_restart_suspends_nothing() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        await refresh(coord)
        calls: list[str] = []
        original = failing(coord, calls)
        advance(kit, clock, 30)
        await refresh(coord)  # loop_state fails
        coord.client.async_poll_private = original  # type: ignore[method-assign]
        advance(kit, clock, 30)
        await refresh(coord)  # the switch answers without a restart: cleared
        reboot(kit, clock)
        data = await refresh(coord)
        # a restart right after a GOOD private poll is no reason either
        advance(kit, clock, 30)
        await refresh(coord)
        reboot(kit, clock)
        data = await refresh(coord)
    assert "suspended" not in data["protection"]["kinds"].values()


async def test_storm_start_reads_the_loop_state_at_once() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        bcast = (*map(int, f"{IFX_ENTRY}.9".split(".")), 5)

        def storm(pps: int) -> None:
            kit.table[bcast] = v2c.Counter64(int(kit.table[bcast]) + pps * 30)

        await refresh(coord)
        for _ in range(2):  # loop_state (+30), protection (+60)
            advance(kit, clock, 30)
            await refresh(coord)
        assert loop_polls(kit) == 1
        advance(kit, clock, 30)
        storm(20_000)
        data = await refresh(coord)  # +90: on for 30 s
        assert port(data, 5)["storm"]["active"] is False
        advance(kit, clock, 30)
        storm(20_000)
        data = await refresh(coord)  # +120: active -> loop state at once
        assert port(data, 5)["storm"]["active"] is True
        assert data["storm_if_indexes"] == [5]
        assert loop_polls(kit) == 2
        # the regular 120 s schedule restarts from here
        advance(kit, clock, 30)
        storm(20_000)
        await refresh(coord)
        assert loop_polls(kit) == 2


async def test_no_private_poll_when_the_public_part_took_long() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        await refresh(coord)
        original = coord.client.async_poll

        async def slow(*, static: bool = False) -> Any:
            result = await original(static=static)
            clock.now += 31.0  # 45 - 31 < 15 s left
            return result

        coord.client.async_poll = slow  # type: ignore[method-assign]
        advance(kit, clock, 30)
        await refresh(coord)
        assert private_requests(kit) == []
        coord.client.async_poll = original  # type: ignore[method-assign]
        advance(kit, clock, 30)
        await refresh(coord)
        assert loop_polls(kit) == 1


async def test_private_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sc, "PRIVATE_DEADLINE_S", 0.05)
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        await refresh(coord)

        async def hang(kind: str) -> Any:
            await asyncio.sleep(5)

        coord.client.async_poll_private = hang  # type: ignore[method-assign]
        advance(kit, clock, 30)
        data = await refresh(coord)
    assert data["reachable"] is True
    assert data["protection"]["kinds"]["loop_state"] == "failed"


async def test_public_failure_runs_no_private_poll() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        await refresh(coord)
        calls: list[str] = []
        failing(coord, calls)
        original = coord.client.async_poll

        async def down(*, static: bool = False) -> Any:
            raise SnmpTimeoutError("no answer")

        coord.client.async_poll = down  # type: ignore[method-assign]
        advance(kit, clock, 30)
        with pytest.raises(sc.UpdateFailed):
            await refresh(coord)
        assert calls == []
        coord.client.async_poll = original  # type: ignore[method-assign]
