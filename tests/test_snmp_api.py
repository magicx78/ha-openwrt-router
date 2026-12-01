"""Tests for the SNMP v2c client ``snmp_api.py`` (managed switch, package 1).

Every test talks only to the simulated agent in ``tests/snmp_switch_kit.py``
on 127.0.0.1 (no DNS, no other address), so the tests work with the socket
guard of ``tests/conftest.py`` as it is and with a loopback-only UDP rule.
Host names are only used together with a fake ``socket.getaddrinfo``.
"""

from __future__ import annotations

import asyncio
import logging
import socket
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from custom_components.openwrt_router import snmp_api
from custom_components.openwrt_router.snmp_api import (
    IF_TABLE_COLUMNS,
    IF_X_TABLE_COLUMNS,
    MAX_REPLY_BYTES,
    MAX_ROWS_PER_TABLE,
    MAX_VARBINDS_PER_POLL,
    MAX_VARBINDS_PER_REQUEST,
    SnmpError,
    SnmpNoSuchObject,
    SnmpResponseError,
    SnmpSwitchClient,
    SnmpTimeoutError,
    SnmpWalkResult,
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
DOT1D_BRIDGE = "1.3.6.1.2.1.17"


def _client(
    kit: SimulatedSwitch,
    *,
    community: str = KIT_COMMUNITY,
    timeout: float = 0.5,
    retries: int = 0,
    host: str | None = None,
) -> SnmpSwitchClient:
    return SnmpSwitchClient(
        host or kit.host, kit.port, community, timeout=timeout, retries=retries
    )


def _no_secret(*texts: str) -> None:
    for text in texts:
        assert KIT_COMMUNITY not in text
        assert KIT_COMMUNITY.encode().hex() not in text
        assert repr(KIT_COMMUNITY.encode())[2:-1] not in text


def _exception_texts(exc: BaseException) -> list[str]:
    texts = [str(exc), repr(exc), "".join(traceback.format_exception(exc))]
    assert exc.__cause__ is None, "no library exception may be chained"
    assert exc.__context__ is None, "no library exception may hang on __context__"
    return texts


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
        assert isinstance(descr, SnmpWalkResult)
        assert descr.complete and descr.stop == "end"
        assert [oid for oid, _ in descr.rows] == [
            f"{IF_DESCR}.{i}" for i in range(1, 28)
        ]
        assert descr.rows[0][1].text() == "port 1: Gigabit Copper"
        assert descr.rows[26][1].text() == "Vlan-interface1"

        # The whole ifEntry has 15 columns x 27 rows: the walk stops at 64.
        whole = await client.async_bulk_walk(IF_ENTRY, max_rows=64)
        assert len(whole.rows) == MAX_ROWS_PER_TABLE == 64
        assert not whole.complete and whole.stop == "row_cap"

        # A larger request is clamped to the hard cap.
        clamped = await client.async_bulk_walk(IF_ENTRY, max_rows=10_000)
        assert len(clamped.rows) == 64 and clamped.stop == "row_cap"

        small = await client.async_bulk_walk(IF_DESCR, max_rows=5)
        assert len(small.rows) == 5 and small.stop == "row_cap"

    for req in kit.requests:
        assert req.pdu == "getbulk"
        assert req.non_repeaters == 0
        assert 1 <= req.max_repetitions <= MAX_VARBINDS_PER_REQUEST


@pytest.mark.parametrize(("interfaces", "complete"), [(64, True), (65, False)])
async def test_exactly_64_rows_versus_cut_off(interfaces: int, complete: bool) -> None:
    """The spare row tells "exactly 64" from "cut off at 64"."""
    async with running_switch(interfaces=interfaces) as kit:
        walk = await _client(kit).async_bulk_walk(IF_DESCR)
    assert len(walk.rows) == 64
    assert walk.complete is complete
    assert walk.stop == ("end" if complete else "row_cap")


async def test_end_of_mib_view_ends_walk_cleanly() -> None:
    """endOfMibView (with the requested OID, as agents send it) is a clean end."""
    async with running_switch("no_ifx") as kit:
        walk = await _client(kit).async_bulk_walk(DOT1D_BRIDGE)
    assert [oid for oid, _ in walk.rows] == [DOT1D_BASE_BRIDGE_ADDRESS]
    assert walk.complete and walk.stop == "end"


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


async def test_port_unreachable_fails_fast() -> None:
    """ICMP port unreachable ends the call at once, as SnmpTimeoutError."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()  # nothing listens on this port now
    client = SnmpSwitchClient("127.0.0.1", port, KIT_COMMUNITY, timeout=2, retries=2)
    started = time.monotonic()
    with pytest.raises(SnmpTimeoutError) as err:
        await client.async_get([SYS_NAME])
    assert time.monotonic() - started < 1.0
    assert "unreachable" in str(err.value)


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

        for base in (DOT1D_TP_FDB_ADDRESS, DOT1Q_TP_FDB_PORT):
            walk = await client.async_bulk_walk(base)
            assert walk.rows == [] and walk.complete


# ---------------------------------------------------------------------------
# Untrusted replies
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mode", "oid"),
    [
        ("huge_value", SYS_DESCR),
        ("negative_counter", IF_IN_ERRORS_2),
        ("wrong_oid", SYS_DESCR),
        ("too_many_varbinds", SYS_DESCR),
        ("error_status", SYS_DESCR),
    ],
)
async def test_malformed_reply_rejected(mode: str, oid: str) -> None:
    """A reply that is clearly ours (request-id, community) but broken."""
    async with running_switch("garbage", garbage_mode=mode) as kit:
        client = _client(kit, timeout=1.0)
        with pytest.raises(SnmpResponseError) as err:
            await client.async_get([oid])
    _no_secret(*_exception_texts(err.value))


@pytest.mark.parametrize("mode", ["malformed", "truncated", "oversized"])
async def test_unattributable_datagrams_ignored(mode: str) -> None:
    """Datagrams that cannot be read as our reply are ignored until timeout."""
    async with running_switch("garbage", garbage_mode=mode) as kit:
        with pytest.raises(SnmpTimeoutError) as err:
            await _client(kit, timeout=0.3).async_get([SYS_NAME])
    assert "1 datagram(s) ignored" in str(err.value)
    _no_secret(*_exception_texts(err.value))


async def test_malformed_datagram_then_valid_reply() -> None:
    async with running_switch("garbage", garbage_mode="malformed_then_ok") as kit:
        values = await _client(kit, timeout=1.0).async_get([SYS_NAME])
    assert values[SYS_NAME].text() == "TL-SG3424"


async def test_reply_size_limit_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """A valid reply is accepted up to MAX_REPLY_BYTES and ignored above."""
    oids = [f"{IF_DESCR}.{i}" for i in range(1, 17)]
    async with running_switch("garbage", garbage_mode="big_values") as kit:
        client = _client(kit, timeout=0.3)
        under = await client.async_get(oids[:15])
        assert len(under) == 15
        assert kit.requests[-1].answer_bytes <= MAX_REPLY_BYTES
        with pytest.raises(SnmpTimeoutError):
            await client.async_get(oids)
        assert kit.requests[-1].answer_bytes > MAX_REPLY_BYTES


async def test_varbind_flood_rejected_before_decode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """800 small varbinds (under 16 KB) are counted before pyasn1 decodes."""
    calls: list[int] = []
    real = snmp_api._ber_decoder.decode

    def spy(*args: Any, **kwargs: Any) -> Any:
        calls.append(1)
        return real(*args, **kwargs)

    # Replace only the client's reference: the kit decodes requests with the
    # same pyasn1 module and must not be counted.
    monkeypatch.setattr(snmp_api, "_ber_decoder", SimpleNamespace(decode=spy))
    async with running_switch("garbage", garbage_mode="varbind_flood") as kit:
        with pytest.raises(SnmpResponseError, match="too many varbinds"):
            await _client(kit, timeout=1.0).async_get([SYS_UPTIME])
        assert kit.requests[0].answer_bytes <= MAX_REPLY_BYTES
    assert calls == []
    # Control: a normal reply does go through the spy.
    async with running_switch("tl_sg3424") as kit:
        await _client(kit).async_get([SYS_UPTIME])
    assert calls == [1]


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
    """The agent answers row 2 after row 5, inside the subtree."""
    async with running_switch("backwards") as kit:
        client = _client(kit)
        walk = await client.async_bulk_walk(IF_DESCR)
        assert [oid for oid, _ in walk.rows] == [f"{IF_DESCR}.{i}" for i in range(1, 6)]
        assert not walk.complete and walk.stop == "not_advancing"
        assert len(kit.requests) == 1
        result = await asyncio.wait_for(client.async_poll(), 5)
    assert result.truncated
    assert "ifOperStatus" in result.incomplete_columns
    assert len(result.if_table["ifOperStatus"]) == 5


async def test_walk_echoing_the_requested_oid_stops() -> None:
    async with running_switch("loop") as kit:
        client = _client(kit)
        walk = await client.async_bulk_walk(IF_DESCR)
        assert walk.rows == [] and walk.stop == "not_advancing"
        assert len(kit.requests) == 1
        result = await asyncio.wait_for(client.async_poll(static=True), 5)
    assert result.truncated
    assert result.varbinds <= MAX_VARBINDS_PER_POLL
    assert len(kit.requests) <= 10


async def test_too_big_halves_max_repetitions() -> None:
    async with running_switch(too_big_over=8) as kit:
        walk = await _client(kit).async_bulk_walk(IF_DESCR)
        assert len(walk.rows) == 27 and walk.complete
        reps = [req.max_repetitions for req in kit.requests]
        # 32 -> tooBig -> 16 -> tooBig -> 8, and 8 is kept for the rest
        assert reps == [32, 16, 8, 8, 8, 8]
    async with running_switch(too_big_over=0) as kit:
        with pytest.raises(SnmpResponseError, match="too big"):
            await _client(kit).async_bulk_walk(IF_DESCR)
        assert [req.max_repetitions for req in kit.requests][-1] == 1


# ---------------------------------------------------------------------------
# Event loop, sequence, caps
# ---------------------------------------------------------------------------

# A sys.addaudithook hook cannot be removed. It is installed once and is inert
# (returns at once) unless a test switches recording on for its loop thread.
_AUDIT: dict[str, Any] = {"thread": None, "events": []}
_AUDIT_EVENTS = frozenset(
    {
        "open",
        "os.listdir",
        "os.scandir",
        "import",
        "compile",
        "exec",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
    }
)
_AUDIT_INSTALLED = False


def _audit_hook(event: str, args: tuple) -> None:
    thread = _AUDIT["thread"]
    if thread is None or thread != threading.get_ident():
        return
    if event in _AUDIT_EVENTS:
        _AUDIT["events"].append((event, repr(args)[:120]))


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
       import, compile, exec and name lookup (``socket.getaddrinfo`` and
       friends) on the event-loop thread. There are none. A positive control
       shows the hook does see a file open and a blocking getaddrinfo.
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
        sys.addaudithook(_audit_hook)
        _AUDIT_INSTALLED = True
    async with running_switch() as kit:
        client = _client(kit)
        _AUDIT["thread"] = threading.get_ident()
        try:
            # Positive control: the hook sees a file open and a blocking
            # name lookup on this thread (numeric, so no DNS traffic).
            _AUDIT["events"] = []
            with open(__file__, "rb"):  # noqa: ASYNC230
                pass
            socket.getaddrinfo("127.0.0.1", 161)
            seen = {event for event, _ in _AUDIT["events"]}
            assert {"open", "socket.getaddrinfo"} <= seen, seen
            _AUDIT["events"] = []
            await client.async_test_connection()
            await client.async_poll(static=True)
            await client.async_poll()
            with pytest.raises(SnmpTimeoutError):
                await _client(kit, community="x", timeout=0.05).async_get([SYS_NAME])
            events = list(_AUDIT["events"])
        finally:
            _AUDIT["thread"] = None  # hook inert again
            _AUDIT["events"] = []
    assert events == []


def _fake_getaddrinfo(calls: list[tuple[str, int]], real: Any) -> Any:
    def fake(host: Any, port: Any, *args: Any, **kwargs: Any) -> Any:
        if host in ("switch.test", "nowhere.test"):
            calls.append((host, threading.get_ident()))
            if host == "nowhere.test":
                raise socket.gaierror(socket.EAI_NONAME, "not known")
            return [
                (socket.AF_INET6, socket.SOCK_DGRAM, 17, "", ("::1", port, 0, 0)),
                (socket.AF_INET, socket.SOCK_DGRAM, 17, "", ("127.0.0.1", port)),
            ]
        return real(host, port, *args, **kwargs)

    return fake


async def test_host_name_resolved_once_off_loop_prefer_ipv4(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A host name is resolved once per client, in the executor, IPv4 first."""
    calls: list[tuple[str, int]] = []
    monkeypatch.setattr(
        socket, "getaddrinfo", _fake_getaddrinfo(calls, socket.getaddrinfo)
    )
    loop_thread = threading.get_ident()
    async with running_switch() as kit:  # IPv4 only, like the "::1" pitfall
        client = _client(kit, host="switch.test")
        await client.async_test_connection()
        await client.async_poll()
    assert [host for host, _ in calls] == ["switch.test"]
    assert calls[0][1] != loop_thread
    assert repr(client) == f"SnmpSwitchClient(host='switch.test', port={kit.port})"

    client = SnmpSwitchClient("nowhere.test", 161, KIT_COMMUNITY, timeout=0.5)
    with pytest.raises(SnmpTimeoutError, match="cannot resolve") as err:
        await client.async_get([SYS_NAME])
    _exception_texts(err.value)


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
            assert result.incomplete_columns == ()
            assert all(len(rows) == 27 for rows in result.if_table.values())


@pytest.mark.parametrize("static", [True, False])
async def test_48_port_switch_is_not_cut_off(static: bool) -> None:
    """The budget follows the column lists: 48 ports fit in both polls."""
    async with running_switch(interfaces=48) as kit:
        client = _client(kit)
        await client.async_poll()  # learn the counter width first
        kit.requests.clear()
        result = await client.async_poll(static=static)
        answered = kit.answered_varbinds()
    limit = snmp_api.STATIC_POLL_BUDGET if static else snmp_api.COUNTER_POLL_BUDGET
    assert answered == result.varbinds <= limit
    assert not result.truncated
    assert result.incomplete_columns == ()
    assert set(result.stop_reasons.values()) == {"end"}
    for column in (*result.if_table.values(), *result.if_x_table.values()):
        assert column == {} or set(column) == set(range(1, 49))
    assert all(len(req.oids) <= MAX_VARBINDS_PER_REQUEST for req in kit.requests)
    if not static:
        assert result.octet_width == dict.fromkeys(range(1, 49), 64)


@pytest.mark.parametrize("static", [True, False])
async def test_80_port_switch_hits_the_row_cap_not_the_budget(static: bool) -> None:
    """More rows than the row cap: truncated, every column says "row_cap"."""
    async with running_switch(interfaces=80) as kit:
        client = _client(kit)
        result = await client.async_poll(static=static)
        answered = kit.answered_varbinds()
    limit = snmp_api.STATIC_POLL_BUDGET if static else snmp_api.COUNTER_POLL_BUDGET
    assert answered == result.varbinds <= limit
    assert result.truncated
    cut = [name for name, reason in result.stop_reasons.items() if reason != "end"]
    assert cut and set(result.incomplete_columns) == set(cut)
    # ifAlias etc. exist on every row in the kit; ifConnectorPresent does not
    # exist on this variant, so that column ends cleanly with no rows.
    for name, reason in result.stop_reasons.items():
        table = result.if_table if name in IF_TABLE_COLUMNS else result.if_x_table
        if reason == "end":
            assert table.get(name, {}) == {}
        else:
            assert reason == "row_cap", (name, reason)
            assert set(table[name]) == set(range(1, MAX_ROWS_PER_TABLE + 1))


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
    assert set(static.if_x_table) == {
        "ifName",
        "ifHighSpeed",
        "ifConnectorPresent",
        "ifAlias",
    }
    assert static.if_x_table["ifConnectorPresent"] == {}  # not in this variant
    assert static.if_table["ifType"][27].value == 136
    assert static.if_table["ifSpeed"][1].value == 0  # measured on the device
    assert static.if_x_table["ifName"][1].text() == "port 1: Gigabit Copper"
    assert static.octet_width == {}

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
    assert set(counters.if_x_table) == {
        "ifHCInOctets",
        "ifHCOutOctets",
        # 1.55.0: packet counters for the storm warning
        "ifHCInBroadcastPkts",
        "ifHCInMulticastPkts",
    }
    assert counters.if_table["ifOperStatus"][1].value == 1
    assert counters.octet_width == dict.fromkeys(range(1, 28), 64)
    assert counters.duration >= 0
    for name in (*counters.if_table, *counters.if_x_table):
        assert name in IF_TABLE_COLUMNS or name in IF_X_TABLE_COLUMNS


async def test_octets_fall_back_per_interface() -> None:
    """An interface without 64-bit counters gets its 32-bit counters."""
    async with running_switch(hc_missing=frozenset({25, 27})) as kit:
        client = _client(kit)
        result = await client.async_poll()
        assert result.varbinds <= MAX_VARBINDS_PER_POLL
    assert result.has_hc_counters is True
    assert not result.truncated
    assert result.octet_width[1] == 64
    assert result.octet_width[25] == 32 and result.octet_width[27] == 32
    assert set(result.octet_width) == set(range(1, 28))
    assert set(result.if_table["ifInOctets"]) == {25, 27}
    assert set(result.if_table["ifOutOctets"]) == {25, 27}
    assert result.if_table["ifInOctets"][27].kind == "counter32"
    assert 25 not in result.if_x_table["ifHCInOctets"]
    assert kit.requests[-1].pdu == "get"
    assert len(kit.requests[-1].oids) == 4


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
        texts += _exception_texts(exc)
    _no_secret(*texts)


@pytest.mark.parametrize("oid", ["1.50.1", "0.40", "1.40.6.1", "0.4294967295"])
async def test_invalid_oid_never_leaks_the_community(
    oid: str, caplog: pytest.LogCaptureFixture
) -> None:
    """OIDs the BER encoder refuses are rejected before anything is encoded."""
    caplog.set_level(logging.DEBUG)
    client = SnmpSwitchClient("127.0.0.1", 161, KIT_COMMUNITY)
    for call in (
        client.async_get([oid]),
        client.async_bulk_walk(oid),
    ):
        with pytest.raises(ValueError) as err:
            await call
        _no_secret(*_exception_texts(err.value))
    _no_secret(*[rec.getMessage() for rec in caplog.records])


async def test_encoder_failure_never_leaks_the_community(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Any encoder failure becomes SnmpError("cannot encode request")."""
    from pyasn1.error import PyAsn1Error

    class _Encoder:
        @staticmethod
        def encode(value: Any) -> bytes:
            raise PyAsn1Error(f"cannot encode {value!r} / {KIT_COMMUNITY}")

    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(snmp_api, "_ber_encoder", _Encoder)
    client = SnmpSwitchClient("127.0.0.1", 161, KIT_COMMUNITY)
    for call in (client.async_get([SYS_NAME]), client.async_bulk_walk(IF_DESCR)):
        with pytest.raises(SnmpError, match="cannot encode request") as err:
            await call
        assert type(err.value) is SnmpError
        _no_secret(*_exception_texts(err.value))
    _no_secret(*[rec.getMessage() for rec in caplog.records])


async def test_edge_oids_encode_and_reach_the_agent() -> None:
    """Every OID shape the parser accepts can be encoded and sent."""
    edge = [
        "0.0",
        "0.39",
        "1.39",
        "2.0",
        "2.999",
        "2.4294967295",
        "1.3." + ".".join(["4294967295"] * 126),
    ]
    async with running_switch() as kit:
        client = _client(kit)
        for oid in edge:
            assert await client.async_get([oid], allow_missing=True) == {}
    assert len(kit.requests) == len(edge)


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
    for bad in ("", "1", "1.3.x", "iso.3", "1..3", "1.3.-6", "3.1", "1." + "1." * 200):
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
    assert result.octet_width == dict.fromkeys(range(1, 28), 32)


async def test_poll_detects_counter_width_without_test_connection() -> None:
    async with running_switch() as kit:
        result = await _client(kit).async_poll()
    assert result.has_hc_counters is True
    assert "ifHCInOctets" in result.if_x_table


def test_module_constants() -> None:
    assert snmp_api.MAX_ROWS_PER_TABLE == 64
    n_static = len(snmp_api.STATIC_IF_COLUMNS) + len(snmp_api.STATIC_IF_X_COLUMNS)
    assert snmp_api.STATIC_POLL_BUDGET == n_static * 65 + len(snmp_api.STATIC_SCALARS)
    assert snmp_api.STATIC_POLL_BUDGET == 8 * 65 + 6
    # 1.55.0: + the in-broadcast/-multicast packet pair (12 columns)
    assert snmp_api.COUNTER_POLL_BUDGET == 12 * 65 + 2 == 782
    assert snmp_api.MAX_VARBINDS_PER_POLL == snmp_api.COUNTER_POLL_BUDGET
    assert snmp_api.MAX_VARBINDS_PER_REQUEST == 32
    assert "ifConnectorPresent" in snmp_api.STATIC_IF_X_COLUMNS
    assert snmp_api.IF_X_TABLE_COLUMNS["ifConnectorPresent"] == (
        "1.3.6.1.2.1.31.1.1.1.17"
    )
    assert snmp_api.MAX_REPLY_BYTES == 16_384
