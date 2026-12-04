"""1.57.0 (package P1): pages of the TL-SG3424's MAC table in ``snmp_api``.

Every test talks only to the simulated agent of ``tests/snmp_switch_kit.py``
on 127.0.0.1 (variant ``tl_sg3424_measured``: the MAC table in the shape
measured on 2026-12-04, 78 rows, only replacement MACs).
"""

from __future__ import annotations

import asyncio
import inspect

import pytest
from pysnmp.proto.api import v2c

from custom_components.openwrt_router import snmp_api
from custom_components.openwrt_router.snmp_api import (
    FDB_PORT_COLUMN,
    PRIVATE_FDB_PAGE_ROWS,
    PRIVATE_MAX_REPETITIONS,
    SnmpError,
    SnmpFdbPage,
    SnmpSwitchClient,
    SnmpTimeoutError,
)
from tests.snmp_switch_kit import (
    FDB_ENTRY,
    KIT_COMMUNITY,
    SimulatedSwitch,
    fdb_index,
    load_fdb_fixture,
    running_switch,
)


def _client(kit: SimulatedSwitch, *, pause: float = 0.0, **kw) -> SnmpSwitchClient:
    return SnmpSwitchClient(
        kit.host,
        kit.port,
        KIT_COMMUNITY,
        timeout=kw.pop("timeout", 0.5),
        retries=kw.pop("retries", 0),
        private_pause=pause,
    )


def _in_column(oid: str) -> bool:
    return oid.startswith(f"{FDB_PORT_COLUMN}.")


async def _read_round(client: SnmpSwitchClient) -> list[SnmpFdbPage]:
    pages = [await client.async_read_fdb_page(None)]
    while not pages[-1].done:
        assert len(pages) < 10
        pages.append(await client.async_read_fdb_page(pages[-1].next_cursor))
    return pages


async def test_page_reads_at_most_32_rows() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        page = await _client(kit).async_read_fdb_page(None)
        answered = sum(r.answer_varbinds for r in kit.requests)
    assert PRIVATE_FDB_PAGE_ROWS == 32
    assert len(page.rows) == 32
    assert page.stop == "page" and page.done is False
    assert page.varbinds == answered <= 32
    assert page.requests == len(kit.requests) == 4
    assert page.dropped == 0


async def test_max_repetitions_le_10_one_column() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        await _read_round(_client(kit))
        requests = list(kit.requests)
    assert [r.max_repetitions for r in requests] == [10, 10, 10, 2] * 2 + [10, 10]
    for req in requests:
        assert req.pdu == "getbulk"
        assert len(req.oids) == 1  # one column per request
        assert req.oids[0] == FDB_PORT_COLUMN or _in_column(req.oids[0])
        assert 1 <= req.max_repetitions <= PRIVATE_MAX_REPETITIONS
        assert req.non_repeaters == 0
    # no page asks for more than 32 objects in all
    per_page = [sum(r.max_repetitions for r in requests[i : i + 4]) for i in (0, 4)]
    assert per_page == [32, 32]


async def test_pause_before_every_request(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fake clock: every request of a page waits the private pause first."""
    real_sleep = asyncio.sleep
    pauses: list[float] = []

    async def fake_sleep(delay: float, *args, **kwargs):
        if delay > 0:
            pauses.append(delay)
        return await real_sleep(0)

    async with running_switch("tl_sg3424_measured") as kit:
        client = _client(kit, pause=0.1)
        monkeypatch.setattr(snmp_api.asyncio, "sleep", fake_sleep)
        page = await client.async_read_fdb_page(None)
        monkeypatch.setattr(snmp_api.asyncio, "sleep", real_sleep)
    assert page.requests == 4
    assert pauses == [0.1] * 4


async def test_cursor_outside_column_rejected() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        client = _client(kit)
        for cursor in (
            FDB_PORT_COLUMN,  # the column itself is no row: use None
            f"{FDB_ENTRY}.2.2.0.0.0.0.1.10",  # VLAN column
            f"{FDB_ENTRY}.4.2.0.0.0.0.1.10",
            "1.3.6.1.4.1.11863.1.1.3",
            "1.3.6.1.2.1.1.1.0",
            "not an oid",
            "",
        ):
            with pytest.raises(ValueError):
                await client.async_read_fdb_page(cursor)
        assert kit.requests == []  # nothing was sent


async def test_resume_from_cursor() -> None:
    data = load_fdb_fixture()
    async with running_switch("tl_sg3424_measured") as kit:
        pages = await _read_round(_client(kit))
        total_requests = len(kit.requests)
    assert [len(p.rows) for p in pages] == [32, 32, 14]
    assert [p.requests for p in pages] == [4, 4, 2]
    assert total_requests == 10  # as measured: 10 GETBULK per round
    assert [p.done for p in pages] == [False, False, True]
    assert pages[-1].stop == "end"
    rows = [row for page in pages for row in page.rows]
    expected = [(mac, vlan) for mac, vlan, _port in data["rows"]]
    assert [(mac, vlan) for mac, vlan, _value in rows] == expected
    assert all(value.kind == "octets" for _m, _v, value in rows)
    assert rows[0][2].text().startswith("PORT")
    # the cursor of a page is the OID of its last row
    last = data["rows"][31]
    assert pages[0].next_cursor == f"{FDB_PORT_COLUMN}.{fdb_index(last[0], last[1])}"


async def test_end_of_column_done() -> None:
    data = load_fdb_fixture()
    mac, vlan, _port = data["rows"][-1]
    async with running_switch("tl_sg3424_measured") as kit:
        page = await _client(kit).async_read_fdb_page(
            f"{FDB_PORT_COLUMN}.{fdb_index(mac, vlan)}"
        )
        assert len(kit.requests) == 1
    assert page.rows == ()
    assert page.done is True and page.stop == "end"
    assert page.next_cursor is None


async def test_objects_past_the_column_end_are_bounded() -> None:
    """Review P2-3: at most one whole request (10) past the column end.

    The column ends exactly at a request boundary when the cursor is its last
    row: the next request's 10 objects all lie past it. Every page reads at
    most 32 objects in all, and none past the column becomes a row.
    """
    data = load_fdb_fixture()
    mac, vlan, _port = data["rows"][-1]
    async with running_switch("tl_sg3424_measured") as kit:
        client = _client(kit)
        page = await client.async_read_fdb_page(
            f"{FDB_PORT_COLUMN}.{fdb_index(mac, vlan)}"
        )
        last = kit.requests[-1]
        assert last.max_repetitions == PRIVATE_MAX_REPETITIONS == 10
        assert last.answer_varbinds == 10
        assert page.rows == () and page.varbinds == 10 and page.dropped == 0
        pages = await _read_round(client)
    for p in pages:
        assert p.varbinds <= PRIVATE_FDB_PAGE_ROWS
        assert p.varbinds - len(p.rows) - p.dropped <= PRIVATE_MAX_REPETITIONS
    assert sum(len(p.rows) for p in pages) == len(data["rows"])


async def test_empty_column_is_done_at_once() -> None:
    async with running_switch("tl_sg3424") as kit:  # no private MIB at all
        page = await _client(kit).async_read_fdb_page(None)
    assert page.rows == () and page.done is True and page.requests == 1


async def test_bad_index_dropped() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        # 6 parts, VLAN 0, VLAN 5000, a byte above 255, 8 parts: all dropped
        for suffix in (
            "1.2.3.4.5.6",
            "1.2.3.4.5.7.0",
            "1.2.3.4.5.8.5000",
            "1.2.3.4.5.300.10",
            "1.2.3.4.5.9.10.1",
        ):
            kit.put(f"{FDB_PORT_COLUMN}.{suffix}", v2c.OctetString(b"PORT5"))
        pages = await _read_round(_client(kit))
    rows = [row for page in pages for row in page.rows]
    assert len(rows) == 78
    assert sum(p.dropped for p in pages) == 5
    assert not any(mac.startswith("01:02:03") for mac, _v, _val in rows)


async def test_not_advancing_stops_the_page() -> None:
    async with running_switch("loop") as kit:
        page = await _client(kit).async_read_fdb_page(None)
    assert page.stop == "not_advancing"
    assert page.done is False
    assert page.rows == ()


async def test_timeout_raises() -> None:
    async with running_switch("slow", delay=0.3) as kit:
        with pytest.raises(SnmpTimeoutError):
            await _client(kit, timeout=0.1).async_read_fdb_page(None)
    async with running_switch("garbage", garbage_mode="truncated") as kit:
        with pytest.raises(SnmpError):
            await _client(kit).async_read_fdb_page(None)


async def test_only_get_getbulk_encodable() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        await _read_round(_client(kit))
        assert set(kit.pdus()) == {"getbulk"}
    source = inspect.getsource(snmp_api)
    assert "SetRequestPDU" not in source
    assert snmp_api._ENCODABLE_PDUS == frozenset({"get", "getbulk"})
    client = SnmpSwitchClient("127.0.0.1", 161, KIT_COMMUNITY)
    with pytest.raises(SnmpError, match="cannot encode"):
        client._encode_or_fail("set", 1, [snmp_api._FDB_PORT_BASE + (1,)], 0)


def test_page_repr_holds_no_mac() -> None:
    page = SnmpFdbPage(
        rows=(("02:00:00:00:00:01", 10, snmp_api.SnmpValue("octets", b"PORT2")),),
        next_cursor=f"{FDB_PORT_COLUMN}.2.0.0.0.0.1.10",
        done=True,
        stop="end",
        dropped=0,
        requests=1,
        varbinds=2,
        duration=0.01,
    )
    assert "02:00" not in repr(page)
    assert "2.0.0.0.0.1" not in repr(page)
