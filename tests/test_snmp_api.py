"""Tests for the SNMP v2c client ``snmp_api.py`` (managed switch, package 1).

Every test talks only to the simulated agent in ``tests/snmp_switch_kit.py``
on 127.0.0.1 (no DNS, no other address), so the tests work with the socket
guard of ``tests/conftest.py`` as it is and with a loopback-only UDP rule.
"""

from __future__ import annotations

import asyncio
import logging
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

import pytest

from custom_components.openwrt_router import snmp_api
from custom_components.openwrt_router.snmp_api import (
    IF_TABLE_COLUMNS,
    IF_X_TABLE_COLUMNS,
    MAX_ROWS_PER_TABLE,
    MAX_VARBINDS_PER_POLL,
    MAX_VARBINDS_PER_REQUEST,
    SnmpError,
    SnmpNoSuchObject,
    SnmpResponseError,
    SnmpSwitchClient,
    SnmpTimeoutError,
)
from tests.snmp_switch_kit import (
    BRIDGE_MAC,
    DOT1D_BASE_BRIDGE_ADDRESS,
    DOT1D_TP_FDB_ADDRESS,
    DOT1Q_TP_FDB_PORT,
    IF_ENTRY,
    KIT_COMMUNITY,
    SimulatedSwitch,
    running_switch,
)

SYS_DESCR = "1.3.6.1.2.1.1.1.0"
SYS_OBJECT_ID = "1.3.6.1.2.1.1.2.0"
SYS_UPTIME = "1.3.6.1.2.1.1.3.0"
SYS_NAME = "1.3.6.1.2.1.1.5.0"
IF_DESCR = f"{IF_ENTRY}.2"
IF_IN_ERRORS_2 = f"{IF_ENTRY}.14.2"  # value 0 in the kit


def _client(
    kit: SimulatedSwitch,
    *,
    community: str = KIT_COMMUNITY,
    timeout: float = 0.5,
    retries: int = 0,
) -> SnmpSwitchClient:
    return SnmpSwitchClient(
        kit.host, kit.port, community, timeout=timeout, retries=retries
    )


# ---------------------------------------------------------------------------
# Basic reads
# ---------------------------------------------------------------------------


async def test_get_system_group() -> None:
    async with running_switch() as kit:
        client = _client(kit)
        values = await client.async_get(
            [SYS_DESCR, SYS_OBJECT_ID, SYS_UPTIME, SYS_NAME]
        )
    assert list(values) == [SYS_DESCR, SYS_OBJECT_ID, SYS_UPTIME, SYS_NAME]
    assert values[SYS_DESCR].kind == "octets"
    assert values[SYS_DESCR].text() == "24G Managed Switch"
    assert values[SYS_OBJECT_ID].kind == "oid"
    assert values[SYS_OBJECT_ID].value == "1.3.6.1.4.1.11863.1.1.3"
    assert values[SYS_UPTIME].kind == "timeticks"
    assert values[SYS_UPTIME].value == 123456789
    assert values[SYS_NAME].text() == "TL-SG3424"
    assert kit.pdus() == ["get"]
    assert kit.requests[0].oids == (SYS_DESCR, SYS_OBJECT_ID, SYS_UPTIME, SYS_NAME)


async def test_bulk_walk_if_table_capped() -> None:
    async with running_switch() as kit:
        client = _client(kit)
        descr = await client.async_bulk_walk(IF_DESCR, max_rows=64)
        assert [oid for oid, _ in descr] == [f"{IF_DESCR}.{i}" for i in range(1, 28)]
        assert descr[0][1].text() == "port 1: Gigabit Copper"
        assert descr[26][1].text() == "Vlan-interface1"

        # The whole ifEntry has 15 columns x 27 rows: the walk stops at 64.
        whole = await client.async_bulk_walk(IF_ENTRY, max_rows=64)
        assert len(whole) == MAX_ROWS_PER_TABLE == 64

        # A larger request is clamped to the hard cap.
        clamped = await client.async_bulk_walk(IF_ENTRY, max_rows=10_000)
        assert len(clamped) == 64

        small = await client.async_bulk_walk(IF_DESCR, max_rows=5)
        assert len(small) == 5

    for req in kit.requests:
        assert req.pdu == "getbulk"
        assert req.non_repeaters == 0
        assert 1 <= req.max_repetitions <= MAX_VARBINDS_PER_REQUEST


async def test_wrong_community_times_out() -> None:
    async with running_switch() as kit:
        client = _client(kit, community="wrong-community", timeout=0.2, retries=1)
        started = time.monotonic()
        with pytest.raises(SnmpTimeoutError):
            await client.async_get([SYS_DESCR])
        elapsed = time.monotonic() - started
    # one request plus one retry, both silently dropped by the agent
    assert [req.community_ok for req in kit.requests] == [False, False]
    assert kit.requests[0].request_id == kit.requests[1].request_id
    assert 0.35 <= elapsed < 2.0


async def test_slow_agent_times_out_then_late_answer_is_harmless() -> None:
    async with running_switch("slow", delay=0.4) as kit:
        client = _client(kit, timeout=0.15, retries=0)
        with pytest.raises(SnmpTimeoutError):
            await client.async_get([SYS_DESCR])
        await asyncio.sleep(0.4)  # the late answer arrives at a closed socket
        fast = _client(kit, timeout=1.0)
        values = await fast.async_get([SYS_NAME])
    assert values[SYS_NAME].text() == "TL-SG3424"


async def test_no_such_object_bridge_fdb() -> None:
    async with running_switch() as kit:
        client = _client(kit)
        with pytest.raises(SnmpNoSuchObject) as err:
            await client.async_get([f"{DOT1D_TP_FDB_ADDRESS}.0.1.2.3.4.5"])
        assert err.value.oids == (f"{DOT1D_TP_FDB_ADDRESS}.0.1.2.3.4.5",)

        mixed = await client.async_get(
            [DOT1D_BASE_BRIDGE_ADDRESS, f"{DOT1D_TP_FDB_ADDRESS}.0.1.2.3.4.5"],
            allow_missing=True,
        )
        assert list(mixed) == [DOT1D_BASE_BRIDGE_ADDRESS]
        assert mixed[DOT1D_BASE_BRIDGE_ADDRESS].kind == "octets"
        assert mixed[DOT1D_BASE_BRIDGE_ADDRESS].value == BRIDGE_MAC

        assert await client.async_bulk_walk(DOT1D_TP_FDB_ADDRESS) == []
        assert await client.async_bulk_walk(DOT1Q_TP_FDB_PORT) == []


# ---------------------------------------------------------------------------
# Untrusted replies
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mode", "oid"),
    [
        ("malformed", SYS_DESCR),
        ("truncated", SYS_DESCR),
        ("oversized", SYS_DESCR),
        ("huge_value", SYS_DESCR),
        ("negative_counter", IF_IN_ERRORS_2),
        ("wrong_oid", SYS_DESCR),
        ("too_many_varbinds", SYS_DESCR),
        ("error_status", SYS_DESCR),
    ],
)
async def test_malformed_reply_rejected(mode: str, oid: str) -> None:
    async with running_switch("garbage", garbage_mode=mode) as kit:
        client = _client(kit, timeout=1.0)
        with pytest.raises(SnmpResponseError) as err:
            await client.async_get([oid])
    assert KIT_COMMUNITY not in str(err.value)
    # No library exception (which could quote the raw message) is chained.
    assert err.value.__cause__ is None
    assert err.value.__context__ is None or err.value.__suppress_context__


async def test_malformed_walk_reply_rejected() -> None:
    async with running_switch("garbage", garbage_mode="too_many_varbinds") as kit:
        client = _client(kit, timeout=1.0)
        with pytest.raises(SnmpResponseError):
            await client.async_bulk_walk(IF_DESCR)


async def test_wrong_type_and_non_utf8_tolerated() -> None:
    async with running_switch("garbage", garbage_mode="non_utf8") as kit:
        info = await _client(kit).async_test_connection()
    assert "�" in info.sys_name
    assert all(ch.isprintable() for ch in info.sys_name + info.sys_descr)
    async with running_switch("garbage", garbage_mode="wrong_type") as kit:
        info = await _client(kit).async_test_connection()
    assert info.sys_uptime is None
    assert info.sys_name == "TL-SG3424"


@pytest.mark.parametrize(
    ("mode", "answered"),
    [
        ("wrong_request_id_then_ok", True),
        ("wrong_request_id", False),
        ("wrong_source_then_ok", True),
        ("wrong_source", False),
        ("wrong_community_reply", False),
    ],
)
async def test_wrong_request_id_ignored(mode: str, answered: bool) -> None:
    """Replies with a wrong request-id, source or community are dropped."""
    async with running_switch("garbage", garbage_mode=mode) as kit:
        client = _client(kit, timeout=0.3)
        if answered:
            values = await client.async_get([SYS_NAME])
            assert values[SYS_NAME].text() == "TL-SG3424"
        else:
            with pytest.raises(SnmpTimeoutError):
                await client.async_get([SYS_NAME])
    assert len(kit.requests) == 1


async def test_walk_that_never_advances_stops() -> None:
    async with running_switch("loop") as kit:
        client = _client(kit)
        rows = await client.async_bulk_walk(IF_DESCR)
        assert rows == []
        assert len(kit.requests) == 1
        result = await asyncio.wait_for(client.async_poll(static=True), 5)
    assert result.varbinds <= MAX_VARBINDS_PER_POLL
    assert len(kit.requests) <= 10


# ---------------------------------------------------------------------------
# Event loop, sequence, caps
# ---------------------------------------------------------------------------

_AUDIT = {"thread": None, "events": []}


def _audit_hook(event: str, args: tuple) -> None:
    if _AUDIT["thread"] != threading.get_ident():
        return
    if event in ("open", "os.listdir", "os.scandir", "import", "compile", "exec"):
        _AUDIT["events"].append((event, repr(args)[:120]))


_AUDIT_INSTALLED = False


async def test_engine_built_in_executor() -> None:
    """No blocking call ever runs in the event loop.

    The client deliberately has no pysnmp ``SnmpEngine`` (it would load all
    MIB modules from disk, ~0.5 s and ~30 MB). It uses pysnmp's protocol API,
    which is imported at module import time; Home Assistant imports the
    integration package in its executor. Proof, in two parts:

    1. A fresh interpreter that imports ``snmp_api`` has the whole codec in
       ``sys.modules`` and never imports ``pysnmp.entity.engine`` or the MIB
       machinery (``pysnmp.smi.view``).
    2. While a full ``async_test_connection`` + two ``async_poll`` run, a
       ``sys.addaudithook`` hook records every file open, directory listing,
       import, compile and exec on the event-loop thread. There are none.
    """
    code = (
        "import sys, custom_components.openwrt_router.snmp_api\n"
        "need = ['pysnmp.proto.api.v2c', 'pyasn1.codec.ber.decoder',"
        " 'pyasn1.codec.ber.encoder']\n"
        "assert all(m in sys.modules for m in need), need\n"
        "bad = [m for m in ('pysnmp.entity.engine', 'pysnmp.smi.view',"
        " 'pysnmp.hlapi') if m in sys.modules]\n"
        "assert not bad, bad\n"
    )
    proc = subprocess.run(  # noqa: ASYNC221 - a short one-off check
        [sys.executable, "-c", code],
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
        cwd=Path(__file__).resolve().parents[1],
    )
    assert proc.returncode == 0, proc.stderr

    global _AUDIT_INSTALLED
    if not _AUDIT_INSTALLED:
        sys.addaudithook(_audit_hook)  # cannot be removed; inactive by default
        _AUDIT_INSTALLED = True
    async with running_switch() as kit:
        client = _client(kit)
        _AUDIT["thread"] = threading.get_ident()
        # Positive control: the hook does see a file open on this thread.
        _AUDIT["events"] = []
        with open(__file__, "rb"):  # noqa: ASYNC230
            pass
        assert _AUDIT["events"], "audit hook is not recording"
        _AUDIT["events"] = []
        try:
            await client.async_test_connection()
            await client.async_poll(static=True)
            await client.async_poll()
            with pytest.raises(SnmpTimeoutError):
                await _client(kit, community="x", timeout=0.05).async_get([SYS_NAME])
        finally:
            _AUDIT["thread"] = None
    assert _AUDIT["events"] == []


async def test_requests_sequential() -> None:
    async with running_switch("slow", delay=0.03) as kit:
        client = _client(kit, timeout=1.0)
        await asyncio.gather(
            client.async_get([SYS_NAME]),
            client.async_bulk_walk(IF_DESCR),
            client.async_poll(),
            client.async_test_connection(),
        )
    assert len(kit.requests) >= 8
    for prev, nxt in zip(kit.requests, kit.requests[1:], strict=False):
        assert prev.answered_at is not None
        assert nxt.received_at >= prev.answered_at, "requests overlapped"


async def test_poll_stays_under_varbind_cap() -> None:
    async with running_switch() as kit:
        client = _client(kit)
        for static in (True, False):
            kit.requests.clear()
            result = await client.async_poll(static=static)
            assert kit.answered_varbinds() <= MAX_VARBINDS_PER_POLL
            assert result.varbinds == kit.answered_varbinds()
            assert result.requests == len(kit.requests)
            assert not result.truncated
            assert all(len(rows) == 27 for rows in result.if_table.values())

    # A 60-port switch does not fit: the poll stops at the cap and says so.
    async with running_switch(interfaces=60) as kit:
        client = _client(kit)
        result = await client.async_poll()
        assert kit.answered_varbinds() <= MAX_VARBINDS_PER_POLL
        assert result.truncated


async def test_poll_shapes() -> None:
    async with running_switch() as kit:
        client = _client(kit)
        static = await client.async_poll(static=True)
        counters = await client.async_poll()
    assert set(static.system) == {"sysDescr", "sysObjectID", "sysUpTime", "sysName"}
    assert static.if_number is not None and static.if_number.value == 27
    assert static.bridge_address is not None
    assert static.bridge_address.value == BRIDGE_MAC
    assert set(static.if_table) == {
        "ifDescr",
        "ifType",
        "ifSpeed",
        "ifPhysAddress",
    }
    assert set(static.if_x_table) == {"ifName", "ifHighSpeed", "ifAlias"}
    assert static.if_table["ifType"][27].value == 136
    assert static.if_table["ifSpeed"][1].value == 0  # measured on the device
    assert static.if_x_table["ifName"][1].text() == "port 1: Gigabit Copper"

    assert set(counters.system) == {"sysUpTime"}
    assert counters.if_number is None and counters.bridge_address is None
    assert set(counters.if_table) == {
        "ifAdminStatus",
        "ifOperStatus",
        "ifInDiscards",
        "ifInErrors",
        "ifOutDiscards",
        "ifOutErrors",
    }
    assert set(counters.if_x_table) == {"ifHCInOctets", "ifHCOutOctets"}
    assert counters.if_table["ifOperStatus"][1].value == 1
    assert counters.duration >= 0
    for name in (*counters.if_table, *counters.if_x_table):
        assert name in IF_TABLE_COLUMNS or name in IF_X_TABLE_COLUMNS


# ---------------------------------------------------------------------------
# Secrets
# ---------------------------------------------------------------------------


async def test_community_never_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    errors: list[BaseException] = []
    async with running_switch() as kit:
        client = _client(kit, timeout=0.2)
        await client.async_test_connection()
        await client.async_poll(static=True)
        await client.async_poll()
        try:
            await client.async_get([f"{DOT1D_TP_FDB_ADDRESS}.1"])
        except SnmpError as exc:
            errors.append(exc)
        kit.community = "something-else"
        try:
            await client.async_get([SYS_NAME])
        except SnmpError as exc:
            errors.append(exc)
    for mode in ("malformed", "huge_value", "error_status", "truncated"):
        async with running_switch("garbage", garbage_mode=mode) as kit:
            try:
                await _client(kit, timeout=0.3).async_get([SYS_NAME])
            except SnmpError as exc:
                errors.append(exc)
    assert len(errors) == 6
    assert caplog.records, "the client should log at debug level"
    texts = [repr(client), str(client)]
    texts += [rec.getMessage() for rec in caplog.records]
    texts += [repr(rec.args) for rec in caplog.records]
    for exc in errors:
        texts += [str(exc), repr(exc), "".join(traceback.format_exception(exc))]
    for text in texts:
        assert KIT_COMMUNITY not in text
        assert KIT_COMMUNITY.encode().hex() not in text


def test_invalid_arguments_do_not_echo_the_community() -> None:
    with pytest.raises(ValueError) as err:
        SnmpSwitchClient("127.0.0.1", 0, KIT_COMMUNITY)
    assert KIT_COMMUNITY not in str(err.value)
    with pytest.raises(ValueError):
        SnmpSwitchClient("127.0.0.1", 161, "")
    with pytest.raises(ValueError):
        SnmpSwitchClient("127.0.0.1", 161, "x" * 300)
    client = SnmpSwitchClient("127.0.0.1", 161, KIT_COMMUNITY)
    assert KIT_COMMUNITY not in repr(client)
    assert not any(KIT_COMMUNITY in repr(v) for v in vars(client).values())


async def test_bad_oid_argument_rejected() -> None:
    client = SnmpSwitchClient("127.0.0.1", 161, KIT_COMMUNITY)
    for bad in ("", "1", "1.3.x", "iso.3", "1..3", "1.3.-6", "1." + "1." * 200):
        with pytest.raises(ValueError):
            await client.async_get([bad])
    with pytest.raises(ValueError):
        await client.async_get([])


# ---------------------------------------------------------------------------
# Counter width detection
# ---------------------------------------------------------------------------


async def test_64bit_counters_detected() -> None:
    async with running_switch() as kit:
        client = _client(kit)
        info = await client.async_test_connection()
        result = await client.async_poll()
    assert info.sys_descr == "24G Managed Switch"
    assert info.sys_name == "TL-SG3424"
    assert info.sys_object_id == "1.3.6.1.4.1.11863.1.1.3"
    assert info.sys_uptime == 123456789
    assert info.if_number == 27
    assert info.has_if_x_table is True
    assert info.has_hc_counters is True
    assert result.has_hc_counters is True
    hc_in = result.if_x_table["ifHCInOctets"]
    assert hc_in[1].kind == "counter64"
    assert hc_in[1].value > 2**32
    assert "ifInOctets" not in result.if_table


async def test_no_ifx_detected() -> None:
    async with running_switch("no_ifx") as kit:
        client = _client(kit)
        info = await client.async_test_connection()
        result = await client.async_poll()
    assert info.has_if_x_table is False
    assert info.has_hc_counters is False
    assert info.if_number == 27
    assert result.has_hc_counters is False
    assert result.if_x_table == {}
    assert result.if_table["ifInOctets"][1].kind == "counter32"
    assert set(result.if_table) >= {"ifInOctets", "ifOutOctets"}


async def test_poll_detects_counter_width_without_test_connection() -> None:
    async with running_switch() as kit:
        result = await _client(kit).async_poll()
    assert result.has_hc_counters is True
    assert "ifHCInOctets" in result.if_x_table


def test_module_constants() -> None:
    assert snmp_api.MAX_ROWS_PER_TABLE == 64
    assert snmp_api.MAX_VARBINDS_PER_POLL == 256
