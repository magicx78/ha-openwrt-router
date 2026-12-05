"""1.57.1: the TL-SG3424 walks its MAC table's port column out of OID order.

Acceptance at the real switch (2026-12-05): the ``fdb`` block stayed at
``status: failed`` on every round. A raw walk of 2026-12-01 has 78 rows, no
duplicate, reaches the end of the column, but steps back about 40 times (the
first time between rows 2 and 3); resuming from the last OID read goes on in
the switch's own order. 1.57.0 stopped every page at the first step back.

Only the simulated agent on 127.0.0.1: the variants ``unordered`` (the
measured table in a fixed non-sorted walk order, replacement MACs only) and
``unordered_loop`` (the same with a real loop: an OID comes again). The
tests marked "red on 1.57.0" fail against the code of 1.57.0.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

import pytest

from custom_components.openwrt_router import snmp_api, switch_fdb
from custom_components.openwrt_router.snmp_api import (
    FDB_PORT_COLUMN,
    PRIVATE_FDB_PAGE_ROWS,
    PRIVATE_MAX_REPETITIONS,
    SnmpFdbPage,
    SnmpSwitchClient,
    SnmpValue,
)
from custom_components.openwrt_router.switch_fdb import (
    FDB_FAILURES,
    FDB_MAX_PAGES,
    KIND_FDB,
    PAGE_DONE,
    PAGE_FAILED,
    PAGE_RUNNING,
    FdbAssembler,
)
from tests.snmp_switch_kit import (
    KIT_COMMUNITY,
    UNORDERED_LOOP_FROM,
    UNORDERED_LOOP_TO,
    SimulatedSwitch,
    load_fdb_fixture,
    running_switch,
)
from tests.test_switch_coordinator import FakeClock, advance, make

BASE = tuple(int(p) for p in FDB_PORT_COLUMN.split("."))
MEASURED_ROWS_PER_PORT = {
    "PORT2": 66,
    "PORT11": 4,
    "PORT10": 3,
    "PORT4": 1,
    "PORT8": 1,
    "PORT9": 1,
    "PORT13": 1,
    "PORT14": 1,
}
# distinct MACs per ifIndex (3 MACs of port 2 are in two VLANs)
MEASURED_MACS_PER_PORT = {
    "2": 63,
    "4": 1,
    "8": 1,
    "9": 1,
    "10": 3,
    "11": 4,
    "13": 1,
    "14": 1,
}


def _client(kit: SimulatedSwitch) -> SnmpSwitchClient:
    return SnmpSwitchClient(
        kit.host, kit.port, KIT_COMMUNITY, timeout=0.5, retries=0, private_pause=0.0
    )


def _oid(text: str) -> tuple[int, ...]:
    return tuple(int(p) for p in text.split("."))


def _in_column(text: str) -> bool:
    oid = _oid(text)
    return len(oid) == len(BASE) + 7 and oid[: len(BASE)] == BASE


def _steps_back(oids: list[tuple[int, ...]]) -> list[int]:
    return [i for i in range(1, len(oids)) if oids[i] < oids[i - 1]]


def _fdb_requests(kit: SimulatedSwitch) -> list[Any]:
    return [
        r
        for r in kit.requests
        if any(
            o == FDB_PORT_COLUMN or o.startswith(f"{FDB_PORT_COLUMN}.") for o in r.oids
        )
    ]


async def _read_round(client: SnmpSwitchClient) -> list[SnmpFdbPage]:
    """Pages of one round as the coordinator reads them (cursor + seen).

    The first page is asked without ``seen`` (the 1.57.0 call), so a test
    run against 1.57.0 fails on its behaviour, not on the signature.
    """
    seen: set[str] = set()
    pages: list[SnmpFdbPage] = []
    cursor: str | None = None
    while True:
        extra = {"seen": frozenset(seen)} if seen else {}
        page = await client.async_read_fdb_page(cursor, **extra)
        pages.append(page)
        if page.done or page.stop != "page":
            return pages
        seen.update(page.read_oids)
        assert len(pages) < FDB_MAX_PAGES
        cursor = page.next_cursor


# -- the simulator -------------------------------------------------------------


def test_unordered_kit_walks_like_the_real_switch() -> None:
    """78 rows, no duplicate, end reached, about 40 steps back, first at 2-3."""
    kit = SimulatedSwitch(variant="unordered")
    order = kit.fdb_walk()
    column = sorted(
        k for k in kit.table if len(k) > len(BASE) and k[: len(BASE)] == BASE
    )
    assert len(order) == 78 and len(set(order)) == 78
    assert sorted(order) == column
    back = _steps_back(order)
    assert len(back) == 40
    assert back[0] == 2  # row 3 lies before row 2 in OID order
    # a GETNEXT walk from the column reaches every row once, then leaves it
    walked: list[tuple[int, ...]] = []
    cursor = BASE
    while True:
        oid, _value = kit._next(cursor)
        if oid[: len(BASE)] != BASE:
            break
        walked.append(oid)
        cursor = oid
        assert len(walked) <= 78
    assert walked == order
    # only replacement MACs (locally administered, unicast)
    assert all(oid[len(BASE)] == 0x02 for oid in order)
    # the order is not the sorted one, the loop variant differs only in a jump
    loop = SimulatedSwitch(variant="unordered_loop")
    assert loop.fdb_walk() == order
    assert loop._next(order[UNORDERED_LOOP_FROM])[0] == order[UNORDERED_LOOP_TO]


async def test_first_request_already_steps_back() -> None:
    async with running_switch("unordered") as kit:
        await _client(kit).async_read_fdb_page(None)
        first = kit.requests[0]
    assert first.max_repetitions == PRIVATE_MAX_REPETITIONS
    assert _steps_back(kit.fdb_walk()[:10])[0] == 2


# -- the client ------------------------------------------------------------------


async def test_unordered_round_is_complete() -> None:
    """Red on 1.57.0: the first page stopped as not_advancing."""
    data = load_fdb_fixture()
    async with running_switch("unordered") as kit:
        pages = await _read_round(_client(kit))
        requests = _fdb_requests(kit)
    assert [p.stop for p in pages] == ["page", "page", "end"]
    assert [len(p.rows) for p in pages] == [32, 32, 14]
    assert pages[-1].done is True
    rows = [row for page in pages for row in page.rows]
    assert len(rows) == 78
    assert {(mac, vlan) for mac, vlan, _v in rows} == {
        (mac, vlan) for mac, vlan, _p in data["rows"]
    }
    assert Counter(value.text() for _m, _v, value in rows) == MEASURED_ROWS_PER_PORT
    # every row once, in the switch's order (not sorted)
    oids = [oid for page in pages for oid in page.read_oids]
    assert len(set(oids)) == 78
    assert [_oid(o) for o in oids] == kit.fdb_walk()
    # the limits of 1.57.0 hold
    assert len(requests) == 10
    for req in requests:
        assert req.pdu == "getbulk" and len(req.oids) == 1
        assert 1 <= req.max_repetitions <= PRIVATE_MAX_REPETITIONS
    for page in pages:
        assert page.varbinds <= PRIVATE_FDB_PAGE_ROWS


async def test_cursor_stays_in_the_column() -> None:
    """Red on 1.57.0: the round never got past its first page."""
    async with running_switch("unordered") as kit:
        pages = await _read_round(_client(kit))
        requests = _fdb_requests(kit)
    assert pages[-1].done is True and len(pages) == 3
    asked = [req.oids[0] for req in requests]
    assert asked[0] == FDB_PORT_COLUMN
    assert all(_in_column(oid) for oid in asked[1:])
    for page in pages[:-1]:
        assert page.next_cursor == page.read_oids[-1]
        assert _in_column(page.next_cursor)
    # each page starts where the last one ended
    starts = [
        req.oids[0] for req in requests if req.oids[0] in {p.next_cursor for p in pages}
    ]
    assert starts == [pages[0].next_cursor, pages[1].next_cursor]


async def test_loop_across_pages_ends_the_page() -> None:
    """Red on 1.57.0: page 1 stopped at the first step back, not at the loop."""
    async with running_switch("unordered_loop") as kit:
        pages = await _read_round(_client(kit))
        requests = _fdb_requests(kit)
    assert [p.stop for p in pages] == ["page", "not_advancing"]
    assert pages[-1].done is False
    # page 2 read rows 33..41 of the walk, then row 6 came again
    assert len(pages[1].rows) == UNORDERED_LOOP_FROM + 1 - 32
    assert len(requests) <= 8 and all(r.max_repetitions <= 10 for r in requests)
    assert all(p.varbinds <= PRIVATE_FDB_PAGE_ROWS for p in pages)


async def test_repeat_of_the_cursor_or_a_page_row_is_no_progress(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with running_switch("unordered") as kit:
        order = kit.fdb_walk()
        cursor = ".".join(map(str, order[3]))
        real_next = kit._next

        def echo(oid: tuple[int, ...]) -> Any:
            if oid == order[3]:
                return oid, kit.table[oid]  # the OID asked for comes back
            return real_next(oid)

        monkeypatch.setattr(kit, "_next", echo)
        page = await _client(kit).async_read_fdb_page(cursor)
        assert page.stop == "not_advancing" and page.rows == ()
        monkeypatch.setattr(kit, "_next", real_next)
        # an OID of an earlier page (``seen``) ends the page as well
        seen = frozenset(".".join(map(str, o)) for o in order[4:6])
        page = await _client(kit).async_read_fdb_page(cursor, seen=seen)
    assert page.stop == "not_advancing" and page.rows == ()


async def test_column_end_below_the_cursor_is_the_end(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Red on 1.57.0: an object outside the column with a lower OID was a
    step back. The end of the column does not depend on the order."""
    async with running_switch("unordered") as kit:
        order = kit.fdb_walk()
        last = order[-1]
        real_next = kit._next
        below = (1, 3, 6, 1, 2, 1, 1, 1, 0)  # sysDescr.0, far below the column

        def jump(oid: tuple[int, ...]) -> Any:
            if oid == last:
                return below, kit.table[below]
            return real_next(oid)

        monkeypatch.setattr(kit, "_next", jump)
        pages = await _read_round(_client(kit))
    assert pages[-1].stop == "end" and pages[-1].done is True
    assert sum(len(p.rows) for p in pages) == 78


# -- the round (pure) -------------------------------------------------------------


def _page(oids: list[str], *, stop: str = "page", cursor: str | None = None) -> Any:
    rows = tuple(
        (f"02:00:00:00:00:{i:02x}", 10, SnmpValue("octets", b"PORT2"))
        for i in range(len(oids))
    )
    return SnmpFdbPage(
        rows=rows,
        next_cursor=cursor if cursor is not None else (oids[-1] if oids else None),
        done=stop == "end",
        stop=stop,
        dropped=0,
        requests=1,
        varbinds=len(oids),
        duration=0.1,
        read_oids=tuple(oids),
    )


def _row(n: int) -> str:
    return f"{FDB_PORT_COLUMN}.2.0.0.0.0.{n}.10"


def test_round_keeps_the_read_oids_out_of_repr() -> None:
    asm = FdbAssembler()
    asm.start(0.0)
    assert asm.add_page(_page([_row(5), _row(1)]), {2: 2}, mono=0.0, wall=None) == (
        PAGE_RUNNING
    )
    assert asm.seen == {_row(5), _row(1)}
    assert "2.0.0.0.0" not in repr(asm._running)
    assert "2.0.0.0.0" not in json.dumps(asm.snapshot(supported=True, mono=0.0))
    # a repeat from an earlier page ends the round (defence behind the client)
    assert asm.add_page(_page([_row(7), _row(1)]), {2: 2}, mono=1.0, wall=None) == (
        PAGE_FAILED
    )
    assert asm.last_failure == "not_advancing" and not asm.running
    assert asm.seen == frozenset()


def test_cursor_outside_the_column_fails_the_round() -> None:
    """Red on 1.57.0: any text cursor was taken for the next page."""
    for cursor in (
        FDB_PORT_COLUMN,
        f"{FDB_PORT_COLUMN[:-1]}4.2.0.0.0.0.1.10",
        "1.3.6.1.2.1.1.1.0",
        f"{FDB_PORT_COLUMN}0.1",  # column .30, not .3
    ):
        asm = FdbAssembler()
        asm.start(0.0)
        page = _page([_row(1)], cursor=cursor)
        assert asm.add_page(page, {2: 2}, mono=0.0, wall=None) == PAGE_FAILED
        assert asm.last_failure == "bad_page" and asm.cursor is None


def test_the_column_constant_matches_the_client() -> None:
    assert switch_fdb.FDB_PORT_COLUMN == snmp_api.FDB_PORT_COLUMN


def test_last_failure_stays_after_a_good_round() -> None:
    asm = FdbAssembler()
    assert asm.snapshot(supported=True, mono=0.0)["last_failure"] is None
    asm.start(0.0)
    assert asm.add_page(_page([], stop="not_advancing"), {}, mono=0.0, wall=None) == (
        PAGE_FAILED
    )
    block = asm.snapshot(supported=True, mono=0.0)
    assert block["status"] == "failed" and block["last_failure"] == "not_advancing"
    asm.start(10.0)
    assert asm.add_page(_page([_row(1)], stop="end"), {2: 2}, mono=10.0, wall=None) == (
        PAGE_DONE
    )
    block = asm.snapshot(supported=True, mono=10.0)
    assert block["status"] == "ok" and block["valid"] is True
    assert block["last_failure"] == "not_advancing"
    with pytest.raises(ValueError):
        asm.drop("failed", failure="02:00:00:00:00:01")  # never free text
    assert set(FDB_FAILURES) >= {"not_advancing", "timeout", "too_large", "too_slow"}


# -- the coordinator ---------------------------------------------------------------


async def _refresh(coord: Any) -> dict[str, Any]:
    data = await coord._async_update_data()
    coord.data = data
    return data


async def test_unordered_round_is_valid_with_the_measured_distribution() -> None:
    """Red on 1.57.0: ``failed`` and ``polled_at: null`` on every round."""
    async with running_switch("unordered") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        original = coord.client.async_read_fdb_page
        pages: list[SnmpFdbPage] = []

        async def record(cursor: str | None, seen: Any = frozenset()) -> Any:
            page = await original(cursor, seen=seen)
            pages.append(page)
            return page

        coord.client.async_read_fdb_page = record  # type: ignore[method-assign]
        data: dict[str, Any] = {}
        for _ in range(8):
            data = await _refresh(coord)
            advance(kit, clock, 30)
    block = data["fdb"]
    assert block["status"] == "ok" and block["valid"] is True
    assert block["polled_at"] is not None
    assert block["rows"] == 78 and block["macs"] == 75 and block["pages"] == 3
    assert block["unmapped"] == 0 and block["ambiguous"] == 0
    assert block["per_port"] == MEASURED_MACS_PER_PORT
    assert block["busiest_if_index"] == 2
    assert block["last_failure"] is None
    rows = [row for page in pages[:3] for row in page.rows]
    assert Counter(value.text() for _m, _v, value in rows) == MEASURED_ROWS_PER_PORT
    table = coord.fdb_table()
    assert table is not None and table[load_fdb_fixture()["gateway_mac"]] == 2
    assert len(_fdb_requests(kit)) == 10


async def test_loop_stays_in_the_limits_and_gives_no_valid_round() -> None:
    """Red on 1.57.0: no ``last_failure``; the round failed on page 1."""
    async with running_switch("unordered_loop") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        per_refresh: list[int] = []
        backoffs: list[float] = []
        data: dict[str, Any] = {}
        start = clock.now
        for _ in range(240):  # two hours, a refresh every 30 s
            before = len(_fdb_requests(kit))
            data = await _refresh(coord)
            per_refresh.append(len(_fdb_requests(kit)) - before)
            assert data["fdb"]["valid"] is False
            assert coord.fdb_table() is None
            assert coord._crash_suspect[KIND_FDB] is False  # the switch answered
            backoff = coord._private_backoff[KIND_FDB]
            if backoff and (not backoffs or backoffs[-1] != backoff):
                backoffs.append(backoff)
            advance(kit, clock, 30)
        requests = _fdb_requests(kit)
        seconds = clock.now - start
    block = data["fdb"]
    assert block["status"] == "failed" and block["polled_at"] is None
    assert block["last_failure"] == "not_advancing"
    assert data["reachable"] is True
    # one page per refresh, never more than one page of requests (4); the
    # first round read a whole first page and stopped on page 2 at the loop
    assert max(per_refresh) <= 4
    assert [n for n in per_refresh if n][:2] == [4, 1]
    # every round fails on its second page (4 + 1 requests), then backs off
    assert backoffs[:3] == [600.0, 1200.0, 2400.0]
    assert len(requests) / seconds <= 0.05
    for req in requests:
        assert req.pdu == "getbulk" and len(req.oids) == 1
        assert req.max_repetitions <= PRIVATE_MAX_REPETITIONS
        assert req.oids[0] == FDB_PORT_COLUMN or _in_column(req.oids[0])


async def test_loop_after_a_good_round_keeps_it_for_the_hold_time() -> None:
    async with running_switch("unordered") as kit:
        clock = FakeClock()
        coord = make(kit, clock)
        for _ in range(8):
            data = await _refresh(coord)
            advance(kit, clock, 30)
        assert data["fdb"]["status"] == "ok"
        last = coord._model.fdb.last_round(None)
        # the switch starts to loop (same table, a jump back on page 2)
        kit.variant = "unordered_loop"
        kit._reorder()
        while data["fdb"]["status"] == "ok":
            advance(kit, clock, 30)
            data = await _refresh(coord)
        assert data["fdb"]["status"] == "failed"
        assert data["fdb"]["last_failure"] == "not_advancing"
        assert coord._model.fdb.last_round(None) is last
        assert data["fdb"]["valid"] is True  # still within the hold time
        assert coord.fdb_table() is not None


async def test_timeout_is_named_in_last_failure() -> None:
    async with running_switch("unordered") as kit:
        clock = FakeClock()
        coord = make(kit, clock)

        async def silent(cursor: str | None, seen: Any = frozenset()) -> Any:
            raise snmp_api.SnmpTimeoutError("no answer")

        coord.client.async_read_fdb_page = silent  # type: ignore[method-assign]
        data: dict[str, Any] = {}
        for _ in range(5):
            data = await _refresh(coord)
            advance(kit, clock, 30)
    assert data["fdb"]["status"] == "failed"
    assert data["fdb"]["last_failure"] == "timeout"
