"""MAC table pages of the switch coordinator (1.57.0, package P3).

Only the simulated agent on 127.0.0.1 (variant ``tl_sg3424_measured``: the
MAC table in the measured shape, replacement MACs); the clock is the fake one
of ``tests/test_switch_coordinator.py``. Failures are made by replacing the
client's ``async_read_fdb_page``.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any
from unittest.mock import MagicMock

import pytest
from pysnmp.proto.api import v2c

from custom_components.openwrt_router import switch_coordinator as sc
from custom_components.openwrt_router import switch_fdb
from custom_components.openwrt_router.snmp_api import FDB_PORT_COLUMN, SnmpTimeoutError
from custom_components.openwrt_router.switch_fdb import KIND_FDB
from tests.snmp_switch_kit import (
    LD_PORT_ENTRY,
    TPLINK,
    SimulatedSwitch,
    load_fdb_fixture,
    running_switch,
)
from tests.test_switch_coordinator import SYS_UPTIME, FakeClock, advance, make

LOOP_COLUMN = f"{LD_PORT_ENTRY}.5"
MAC_RE = re.compile(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", re.IGNORECASE)


def fdb_requests(kit: SimulatedSwitch) -> list[Any]:
    return [
        r
        for r in kit.requests
        if any(
            o == FDB_PORT_COLUMN or o.startswith(f"{FDB_PORT_COLUMN}.") for o in r.oids
        )
    ]


def round_starts(kit: SimulatedSwitch) -> int:
    return sum(1 for r in kit.requests if r.oids == (FDB_PORT_COLUMN,))


def private_kind(req: Any) -> str | None:
    oid = req.oids[0]
    if oid == FDB_PORT_COLUMN or oid.startswith(f"{FDB_PORT_COLUMN}."):
        return "fdb"
    if oid.startswith((f"{LD_PORT_ENTRY}.5", f"{LD_PORT_ENTRY}.6")):
        return "loop_state"
    if any(o.startswith(f"{TPLINK}.") or o == "1.3.6.1.2.1.17.2.4.0" for o in req.oids):
        return "protection"
    return None


async def refresh(coord: sc.SwitchCoordinator) -> dict[str, Any]:
    data = await coord._async_update_data()
    coord.data = data
    return data


async def test_order_loop_state_then_protection_then_fdb() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        kinds: list[set[str]] = []
        data: dict[str, Any] = {}
        for _ in range(8):
            before = len(kit.requests)
            data = await refresh(coord)
            kinds.append(
                {k for r in kit.requests[before:] if (k := private_kind(r)) is not None}
            )
            advance(kit, clock, 30)
    # never in the first refresh; loop_state, protection, then the MAC table
    # pages; loop_state is due again at +150 s and goes first
    assert kinds == [
        set(),
        {"loop_state"},
        {"protection"},
        {"fdb"},
        {"fdb"},
        {"loop_state"},
        {"fdb"},
        set(),
    ]
    block = data["fdb"]
    assert block["status"] == "ok" and block["valid"] is True
    assert block["rows"] == 78 and block["macs"] == 75 and block["pages"] == 3
    assert block["busiest_if_index"] == 2
    assert data["reachable"] is True


async def test_never_more_than_one_private_poll_per_refresh() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        for _ in range(60):
            before = len(kit.requests)
            await refresh(coord)
            found = {k for r in kit.requests[before:] if (k := private_kind(r))}
            assert len(found) <= 1, found
            advance(kit, clock, 30)


async def test_round_over_three_refreshes_and_every_300_s() -> None:
    data = load_fdb_fixture()
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        for _ in range(3):  # first refresh, loop_state, protection
            await refresh(coord)
            advance(kit, clock, 30)
        start = clock.now
        await refresh(coord)  # page 1
        assert round_starts(kit) == 1 and coord.fdb_table() is None
        advance(kit, clock, 30)
        await refresh(coord)  # page 2
        assert coord.data["fdb"]["status"] == "pending"
        advance(kit, clock, 30)
        await refresh(coord)  # loop_state is due first
        advance(kit, clock, 30)
        await refresh(coord)  # page 3: the round is complete
        table = coord.fdb_table()
        assert table is not None and len(table) == 75
        assert table[data["gateway_mac"]] == 2
        assert len(fdb_requests(kit)) == 10
        # the next round starts 300 s after the start of the first one
        while clock.now < start + 300 - 30:
            advance(kit, clock, 30)
            await refresh(coord)
        assert round_starts(kit) == 1
        advance(kit, clock, 30)
        await refresh(coord)
        if round_starts(kit) == 1:  # another kind went first in that refresh
            advance(kit, clock, 30)
            await refresh(coord)
        assert round_starts(kit) == 2


async def test_fdb_table_stays_out_of_data() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        for _ in range(8):
            data = await refresh(coord)
            advance(kit, clock, 30)
        assert coord.fdb_table() is not None
    text = json.dumps(data)
    # the switch's own port MACs are in data (7.3); no client MAC is
    client_macs = [m.group(0) for m in MAC_RE.finditer(text)]
    assert not [mac for mac in client_macs if mac.startswith("02:")]
    for mac, _vlan, _port in load_fdb_fixture()["rows"]:
        assert mac not in text


def failing_pages(
    coord: sc.SwitchCoordinator, calls: list[Any], *, after: int = 0
) -> Any:
    original = coord.client.async_read_fdb_page

    async def page(cursor: str | None, seen: Any = frozenset()) -> Any:
        calls.append(cursor)
        if len(calls) > after:
            raise SnmpTimeoutError("no answer")
        return await original(cursor, seen=seen)

    coord.client.async_read_fdb_page = page  # type: ignore[method-assign]
    return original


async def test_page_error_drops_the_round_reachable_stays(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=sc.__name__)
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        for _ in range(3):
            await refresh(coord)
            advance(kit, clock, 30)
        calls: list[Any] = []
        original = failing_pages(coord, calls, after=1)
        await refresh(coord)  # page 1 works
        advance(kit, clock, 30)
        data = await refresh(coord)  # page 2 fails
        assert calls[0] is None and calls[1] is not None
        assert data["reachable"] is True
        assert data["fdb"]["status"] == "failed"
        assert coord.fdb_table() is None
        assert not coord._model.fdb.running  # the round was dropped
        assert coord._private_backoff[KIND_FDB] == 600.0
        failures = [r for r in caplog.records if "fdb poll failed" in r.getMessage()]
        assert len(failures) == 1 and "no answer" in failures[0].getMessage()
        # back off: no page for 600 s, then a NEW round from the start
        coord.client.async_read_fdb_page = original  # type: ignore[method-assign]
        before = len(fdb_requests(kit))
        for _ in range(19):
            advance(kit, clock, 30)
            await refresh(coord)
        assert len(fdb_requests(kit)) == before
        for _ in range(6):
            advance(kit, clock, 30)
            data = await refresh(coord)
        assert fdb_requests(kit)[before].oids == (FDB_PORT_COLUMN,)
        assert data["fdb"]["status"] == "ok"
        assert any("fdb poll works again" in r.getMessage() for r in caplog.records)


async def test_backoff_doubles_up_to_one_hour() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        await refresh(coord)
        failing_pages(coord, [])
        seen: list[float] = []
        for _ in range(500):
            advance(kit, clock, 30)
            await refresh(coord)
            backoff = coord._private_backoff[KIND_FDB]
            if backoff and (not seen or seen[-1] != backoff):
                seen.append(backoff)
    assert seen == [600.0, 1200.0, 2400.0, 3600.0]


@pytest.mark.parametrize(
    ("constant", "value", "status"),
    [("FDB_MAX_PAGES", 1, "too_large"), ("FDB_MAX_ROUND_S", 10.0, "too_slow")],
)
async def test_too_large_or_too_slow_backs_off(
    monkeypatch: pytest.MonkeyPatch, constant: str, value: float, status: str
) -> None:
    """Review P2-1: no new round every 300 s when it never fits."""
    monkeypatch.setattr(switch_fdb, constant, value)
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        await refresh(coord)
        seen: list[float] = []
        data: dict[str, Any] = {}
        for _ in range(500):  # a bit over four hours
            advance(kit, clock, 30)
            data = await refresh(coord)
            assert coord._crash_suspect[KIND_FDB] is False  # the switch answered
            backoff = coord._private_backoff[KIND_FDB]
            if backoff and (not seen or seen[-1] != backoff):
                seen.append(backoff)
        starts = round_starts(kit)
    assert seen == [600.0, 1200.0, 2400.0, 3600.0]
    assert data["fdb"]["status"] == status
    assert data["reachable"] is True
    # without the backoff a round would start about every 300 s (about 50)
    assert starts <= 8, starts


async def test_restart_after_a_failed_page_suspends_fdb(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        for _ in range(3):
            await refresh(coord)
            advance(kit, clock, 30)
        original = failing_pages(coord, [])
        await refresh(coord)  # the page fails: suspect
        coord.client.async_read_fdb_page = original  # type: ignore[method-assign]
        clock.now += 30
        kit.table[SYS_UPTIME] = v2c.TimeTicks(500)  # the switch restarted
        data = await refresh(coord)
        assert data["fdb"]["status"] == "suspended"
        assert any("restarted after a failed" in r.getMessage() for r in caplog.records)
        pages = len(fdb_requests(kit))
        for _ in range(40):
            advance(kit, clock, 30)
            data = await refresh(coord)
        assert len(fdb_requests(kit)) == pages  # never again until reload
        assert data["fdb"]["status"] == "suspended"
        assert coord.fdb_table() is None
        # the other kinds go on
        assert data["protection"]["kinds"] == {"protection": "ok", "loop_state": "ok"}


async def test_a_good_answer_clears_the_suspicion() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        for _ in range(3):
            await refresh(coord)
            advance(kit, clock, 30)
        original = failing_pages(coord, [])
        await refresh(coord)
        coord.client.async_read_fdb_page = original  # type: ignore[method-assign]
        advance(kit, clock, 30)
        await refresh(coord)  # counter poll without restart: cleared
        clock.now += 30
        kit.table[SYS_UPTIME] = v2c.TimeTicks(500)
        data = await refresh(coord)
    assert data["fdb"]["status"] == "failed"


async def test_restart_mid_round_drops_only_the_running_round() -> None:
    """Review P2-2: a restart between two pages never completes that round."""
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        data: dict[str, Any] = {}
        while round_starts(kit) < 2:  # round 1 complete, round 2 has begun
            data = await refresh(coord)
            advance(kit, clock, 30)
        assert data["fdb"]["status"] == "ok"
        assert coord._model.fdb.running
        last = coord._model.fdb.last_round(None)
        assert last is not None
        pages = len(fdb_requests(kit))
        clock.now += 30
        kit.table[SYS_UPTIME] = v2c.TimeTicks(500)  # the switch restarted
        data = await refresh(coord)
        # the last complete round stays, with its status
        assert coord._model.fdb.last_round(None) is last
        assert data["fdb"]["status"] == "ok" and data["fdb"]["valid"] is True
        assert coord.fdb_table() is not None
        # the next page starts a new round at the top of the column
        while len(fdb_requests(kit)) == pages:
            advance(kit, clock, 30)
            data = await refresh(coord)
        assert fdb_requests(kit)[pages].oids == (FDB_PORT_COLUMN,)
        assert round_starts(kit) == 3
        # that new round completes normally
        while coord._model.fdb.last_round(None) is last:
            advance(kit, clock, 30)
            data = await refresh(coord)
        assert data["fdb"]["status"] == "ok" and data["fdb"]["pages"] == 3


async def test_page_deadline_and_the_45_s_rule(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sc, "PRIVATE_DEADLINE_S", 0.05)
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        for _ in range(3):
            await refresh(coord)
            advance(kit, clock, 30)

        async def hang(cursor: str | None, seen: Any = frozenset()) -> Any:
            await asyncio.sleep(5)

        original = coord.client.async_read_fdb_page
        coord.client.async_read_fdb_page = hang  # type: ignore[method-assign]
        data = await refresh(coord)
        assert data["reachable"] is True
        assert data["fdb"]["status"] == "failed"
        coord.client.async_read_fdb_page = original  # type: ignore[method-assign]
        coord._private_next[KIND_FDB] = None  # due again at once
        poll = coord.client.async_poll

        async def slow(*, static: bool = False) -> Any:
            result = await poll(static=static)
            clock.now += 31.0  # 45 - 31 < 15 s left
            return result

        coord.client.async_poll = slow  # type: ignore[method-assign]
        before = len(fdb_requests(kit))
        advance(kit, clock, 30)
        await refresh(coord)
        assert len(fdb_requests(kit)) == before  # no page without 15 s left


async def test_no_profile_no_fdb_poll() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        kit.put("1.3.6.1.2.1.1.2.0", v2c.ObjectIdentifier("1.3.6.1.4.1.9.1.1"))
        clock = FakeClock()
        coord = make(kit, clock)
        for _ in range(12):
            data = await refresh(coord)
            advance(kit, clock, 30)
    assert fdb_requests(kit) == []
    assert data["fdb"]["supported"] is False and data["fdb"]["status"] == "off"
    assert coord.fdb_table() is None


async def test_option_off_no_fdb_poll() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock, fdb_enabled=False)
        for _ in range(12):
            data = await refresh(coord)
            advance(kit, clock, 30)
        assert fdb_requests(kit) == []
        assert data["fdb"]["supported"] is True and data["fdb"]["status"] == "off"
        assert coord.fdb_table() is None
        assert data["protection"]["kinds"] == {"protection": "ok", "loop_state": "ok"}


def test_option_read_from_the_entry() -> None:
    def entry(options: dict[str, Any]) -> Any:
        return MagicMock(
            entry_id="e1",
            data={"host": "192.0.2.10", "port": 161, "community": "c"},
            options=options,
        )

    for options, off in (
        ({}, False),
        ({sc.KEY_FDB_ENABLED: True}, False),
        ({sc.KEY_FDB_ENABLED: False}, True),
    ):
        coord = sc.SwitchCoordinator(MagicMock(), entry(options))
        assert (coord._private_off[KIND_FDB] == "off") is off
        assert (coord._model.fdb.status == "off") is off


async def test_load_at_most_0_05_requests_per_second() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        start = clock.now
        for _ in range(240):  # two hours, refresh every 30 s
            await refresh(coord)
            advance(kit, clock, 30)
        seconds = clock.now - start
    rate = len(fdb_requests(kit)) / seconds
    assert 0.02 < rate <= 0.05, rate
    # every page: one column, max-repetitions <= 10, at most 32 objects
    for req in fdb_requests(kit):
        assert len(req.oids) == 1 and req.max_repetitions <= 10
