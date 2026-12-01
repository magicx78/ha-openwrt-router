"""1.55.0 (package W1): packet counters and private polls of ``snmp_api``.

Every test talks only to the simulated agent of ``tests/snmp_switch_kit.py``
on 127.0.0.1. The variant ``tl_sg3424_measured`` answers the private
TP-Link objects measured on the owner's switch; the other variants answer
them with noSuchObject.
"""

from __future__ import annotations

import inspect
import itertools

import pytest
from pysnmp.proto.api import v2c

from custom_components.openwrt_router import snmp_api
from custom_components.openwrt_router.snmp_api import (
    PKTS_32,
    PKTS_64,
    PRIVATE_COLUMNS,
    PRIVATE_LOOP_STATE,
    PRIVATE_MAX_REPETITIONS,
    PRIVATE_PROTECTION,
    PRIVATE_SCALARS,
    SnmpError,
    SnmpResponseError,
    SnmpSwitchClient,
    SnmpTimeoutError,
)
from tests.snmp_switch_kit import (
    IFX_ENTRY,
    KIT_COMMUNITY,
    LD_PORT_ENTRY,
    TPLINK,
    SimulatedSwitch,
    running_switch,
)

LD_ON_PORTS = {8, 9, *range(12, 25)}


def _client(kit: SimulatedSwitch, *, pause: float = 0.0, **kw) -> SnmpSwitchClient:
    return SnmpSwitchClient(
        kit.host,
        kit.port,
        KIT_COMMUNITY,
        timeout=kw.pop("timeout", 0.5),
        retries=kw.pop("retries", 0),
        private_pause=pause,
    )


def _named_oids(kind: str) -> set[str]:
    return {*PRIVATE_SCALARS[kind].values(), *PRIVATE_COLUMNS[kind].values()}


def _inside(oid: str, kind: str) -> bool:
    """The OID is a named scalar or lies inside a named column of the kind."""
    if oid in PRIVATE_SCALARS[kind].values():
        return True
    return any(
        oid == base or oid.startswith(f"{base}.")
        for base in PRIVATE_COLUMNS[kind].values()
    )


# ---------------------------------------------------------------------------
# Counter poll: packet columns
# ---------------------------------------------------------------------------


async def test_counter_poll_reads_64bit_packet_columns() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        result = await _client(kit).async_poll()
    assert result.packet_width == 64
    for name in PKTS_64:
        column = result.if_x_table[name]
        assert len(column) == 27
        assert {v.kind for v in column.values()} == {"counter64"}
    assert not result.truncated
    assert result.varbinds <= snmp_api.COUNTER_POLL_BUDGET
    static = await _static_width()
    assert static is None


async def _static_width() -> int | None:
    async with running_switch() as kit:
        return (await _client(kit).async_poll(static=True)).packet_width


async def test_32bit_switch_with_ifx_reads_32bit_packet_columns() -> None:
    async with running_switch() as kit:
        for key in list(kit.table):
            text = ".".join(map(str, key))
            if text.startswith((f"{IFX_ENTRY}.6.", f"{IFX_ENTRY}.10.")):
                kit.remove(key)
            if text.startswith((f"{IFX_ENTRY}.8.", f"{IFX_ENTRY}.9.")):
                kit.remove(key)
        result = await _client(kit).async_poll()
    assert result.has_hc_counters is False
    assert result.packet_width == 32
    assert set(result.if_x_table) == set(PKTS_32)
    assert {v.kind for v in result.if_x_table["ifInBroadcastPkts"].values()} == {
        "counter32"
    }
    assert result.octet_width == dict.fromkeys(range(1, 28), 32)


async def test_no_ifx_switch_has_no_packet_columns() -> None:
    async with running_switch("no_ifx") as kit:
        result = await _client(kit).async_poll()
    assert result.packet_width == 32
    assert result.if_x_table == {}
    assert not result.truncated


# ---------------------------------------------------------------------------
# Private polls
# ---------------------------------------------------------------------------


async def test_cut_packet_column_does_not_truncate_the_poll() -> None:
    """Review 2: a packet column past the row cap costs only the packet rates."""
    async with running_switch("tl_sg3424_measured") as kit:
        for i in range(snmp_api.MAX_ROWS_PER_TABLE):  # rows beyond the cap
            kit.put(f"{IFX_ENTRY}.9.{60000 + i}", v2c.Counter64(1))
        result = await _client(kit).async_poll()
    assert result.incomplete_columns == ("ifHCInBroadcastPkts",)
    assert result.stop_reasons["ifHCInBroadcastPkts"] == "row_cap"
    assert result.truncated is False
    assert result.if_x_table["ifHCInOctets"]  # the bit-rate columns are whole


async def test_cut_core_column_still_truncates() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        for i in range(snmp_api.MAX_ROWS_PER_TABLE):
            kit.put(f"{IFX_ENTRY}.6.{60000 + i}", v2c.Counter64(1))
        result = await _client(kit).async_poll()
    assert "ifHCInOctets" in result.incomplete_columns
    assert result.truncated is True


async def test_protection_poll_reads_the_measured_values() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        kit.requests.clear()
        result = await _client(kit).async_poll_private(PRIVATE_PROTECTION)
        requests = list(kit.requests)
    assert result.supported and result.complete
    assert result.missing == ()
    values = {name: v.value for name, v in result.scalars.items()}
    assert values == {
        "loopbackDetectionEnable": 1,
        "loopbackDetectionInterval": 30,
        "loopbackDetectionRecoveryTime": 3,
        "stpEnable": 0,
        "rstpEnable": 0,
        "mstpEnable": 0,
        "stpEnableStatus": 0,
        "stpMode": 0,
        "dosDefendGlobalEnable": 0,
        "dot1dStpTopChanges": 0,
    }
    assert result.scalars["dot1dStpTopChanges"].kind == "counter32"
    state = result.columns["loopbackDetectionState"]
    assert set(state) == set(range(1, 25))
    assert {n for n, v in state.items() if v.value == 1} == LD_ON_PORTS
    assert set(result.columns["dosDefendListType"]) == set(range(1, 9))
    assert result.columns["dosDefendListType"][1].text() == "Land Attack"
    assert result.requests == len(requests)
    # one GET with exactly the named scalars, then one column per GETBULK
    assert requests[0].pdu == "get"
    assert set(requests[0].oids) == set(PRIVATE_SCALARS[PRIVATE_PROTECTION].values())
    for req in requests[1:]:
        assert req.pdu == "getbulk"
        assert len(req.oids) == 1
        assert 1 <= req.max_repetitions <= PRIVATE_MAX_REPETITIONS
        assert req.non_repeaters == 0
    for req in requests:
        for oid in req.oids:
            assert _inside(oid, PRIVATE_PROTECTION), oid
    # every named column was started at its base (no subtree walk)
    starts = {req.oids[0] for req in requests[1:]}
    assert set(PRIVATE_COLUMNS[PRIVATE_PROTECTION].values()) <= starts
    # 6 port columns x 25 + 2 DoS columns x 9 + 10 scalars
    assert result.varbinds <= snmp_api.private_budget(PRIVATE_PROTECTION) == 178


async def test_loop_state_poll_reads_the_raw_texts() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        kit.put(f"{LD_PORT_ENTRY}.5.14", v2c.OctetString(b"Loop"))
        kit.requests.clear()
        result = await _client(kit).async_poll_private(PRIVATE_LOOP_STATE)
        requests = list(kit.requests)
    assert result.supported and result.complete
    assert result.scalars == {}
    loop = result.columns["loopbackDetectionLoopState"]
    assert loop[14].text() == "Loop"
    assert loop[1].text() == "---"
    assert set(result.columns["loopbackDetectionBlockState"]) == set(range(1, 25))
    assert all(req.pdu == "getbulk" for req in requests)
    assert all(_inside(oid, PRIVATE_LOOP_STATE) for r in requests for oid in r.oids)
    assert snmp_api.private_budget(PRIVATE_LOOP_STATE) == 50


async def test_private_pause_before_every_request() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        client = SnmpSwitchClient(kit.host, kit.port, KIT_COMMUNITY, timeout=0.5)
        await client.async_poll()  # a public poll first: no pause there
        public = len(kit.requests)
        await client.async_poll_private(PRIVATE_LOOP_STATE)
        private = kit.requests[public - 1 :]
    assert len(private) >= 3
    for before, after in itertools.pairwise(private):
        assert before.answered_at is not None
        assert after.received_at - before.answered_at >= 0.09


async def test_private_polls_unsupported_without_the_private_mib() -> None:
    async with running_switch("tl_sg3424") as kit:
        client = _client(kit)
        protection = await client.async_poll_private(PRIVATE_PROTECTION)
        assert len(kit.requests) == 1  # the GET only, no column walked
        loop = await client.async_poll_private(PRIVATE_LOOP_STATE)
        assert len(kit.requests) == 3  # one GETBULK per (empty) column
    assert protection.supported is False
    assert protection.columns == {}
    # only the public dot1dStpTopChanges is missing as well
    assert set(protection.missing) == set(PRIVATE_SCALARS[PRIVATE_PROTECTION]) - set(
        protection.scalars
    )
    # review 3: an empty loop table is "no data", never "unsupported"
    assert loop.supported is True and loop.complete
    assert loop.columns == {
        "loopbackDetectionLoopState": {},
        "loopbackDetectionBlockState": {},
    }


async def test_missing_private_column_is_empty_not_an_error() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        for key in list(kit.table):
            if ".".join(map(str, key)).startswith(f"{TPLINK}.6.2.2.1.1.2."):
                kit.remove(key)
        result = await _client(kit).async_poll_private(PRIVATE_PROTECTION)
    assert result.supported
    assert result.columns["stormControlBroadCastRate"] == {}
    assert len(result.columns["stormControlMultiCastRate"]) == 24


async def test_private_row_cap_marks_the_column_incomplete() -> None:
    async with running_switch("tl_sg3424_measured") as kit:
        for n in range(25, 45):
            kit.put(f"{LD_PORT_ENTRY}.5.{n}", v2c.OctetString(b"---"))
        result = await _client(kit).async_poll_private(PRIVATE_LOOP_STATE)
    assert result.supported
    assert result.incomplete_columns == ("loopbackDetectionLoopState",)
    assert len(result.columns["loopbackDetectionLoopState"]) == 24
    assert not result.complete


async def test_private_walks_read_at_most_one_object_past_a_column() -> None:
    """Review 4: the cap is the table size, max-repetitions stays <= 10."""
    async with running_switch("tl_sg3424_measured") as kit:
        client = _client(kit)
        for kind in (PRIVATE_LOOP_STATE, PRIVATE_PROTECTION):
            before = len(kit.requests)
            result = await client.async_poll_private(kind)
            assert result.complete
            per_column: dict[str, int] = {}
            for req in kit.requests[before:]:
                if req.pdu != "getbulk":
                    continue
                assert 1 <= req.max_repetitions <= PRIVATE_MAX_REPETITIONS
                (oid,) = req.oids
                name = next(
                    n
                    for n, base in PRIVATE_COLUMNS[kind].items()
                    if oid == base or oid.startswith(f"{base}.")
                )
                per_column[name] = per_column.get(name, 0) + req.answer_varbinds
            for name, answered in per_column.items():
                rows = len(result.columns[name])
                assert rows == snmp_api.private_rows(name)
                assert answered == rows + 1, name  # one object past the end
    assert snmp_api.private_rows("dosDefendListType") == 8
    assert snmp_api.private_rows("loopbackDetectionLoopState") == 24


async def test_private_timeout_and_broken_reply_raise() -> None:
    async with running_switch("slow", delay=0.3) as kit:
        with pytest.raises(SnmpTimeoutError):
            await _client(kit, timeout=0.1).async_poll_private(PRIVATE_PROTECTION)
    async with running_switch("garbage", garbage_mode="truncated") as kit:
        with pytest.raises(SnmpError):
            await _client(kit).async_poll_private(PRIVATE_LOOP_STATE)
    async with running_switch("garbage", garbage_mode="error_status") as kit:
        with pytest.raises(SnmpResponseError):
            await _client(kit).async_poll_private(PRIVATE_PROTECTION)


async def test_private_too_big_keeps_max_repetitions_low() -> None:
    async with running_switch("tl_sg3424_measured", too_big_over=3) as kit:
        result = await _client(kit).async_poll_private(PRIVATE_LOOP_STATE)
        reps = [r.max_repetitions for r in kit.requests if r.pdu == "getbulk"]
    assert result.complete
    assert max(reps) <= PRIVATE_MAX_REPETITIONS
    assert reps[-1] <= 3


async def test_unknown_private_kind_rejected() -> None:
    client = SnmpSwitchClient("127.0.0.1", 161, KIT_COMMUNITY)
    with pytest.raises(ValueError):
        await client.async_poll_private("fdb")
    with pytest.raises(ValueError):
        SnmpSwitchClient("127.0.0.1", 161, KIT_COMMUNITY, private_pause=5)


def test_only_get_and_getbulk_can_be_encoded() -> None:
    client = SnmpSwitchClient("127.0.0.1", 161, KIT_COMMUNITY)
    oid = [(1, 3, 6, 1, 2, 1, 1, 5, 0)]
    for kind in ("set", "getnext", "trap", "other"):
        with pytest.raises(SnmpError, match="cannot encode"):
            client._encode_or_fail(kind, 1, oid, 0)
    assert client._encode_or_fail("get", 1, oid, 0)
    assert client._encode_or_fail("getbulk", 1, oid, 5)
    source = inspect.getsource(snmp_api)
    assert "SetRequestPDU" not in source


def test_private_oids_are_named_and_read_only_by_design() -> None:
    """Fixed list: nothing below the private base except these objects."""
    names = _named_oids(PRIVATE_PROTECTION) | _named_oids(PRIVATE_LOOP_STATE)
    for oid in names:
        assert oid.startswith(f"{TPLINK}.") or oid == "1.3.6.1.2.1.17.2.4.0"
    # never the MAC table, never RecoverPort (.8), never a whole subtree
    assert not any(".2.3.2." in oid for oid in names)
    assert f"{LD_PORT_ENTRY}.8" not in names
    assert TPLINK not in names
