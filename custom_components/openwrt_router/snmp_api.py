"""SNMP v2c read-only client for a managed switch.

This module is the ONLY place for SNMP traffic, with the same status as
``api.py`` for HTTP/SSH: entities, coordinators and topology code never open
an SNMP socket themselves. It is deliberately thin: it returns raw values
grouped by table; turning them into a port model is ``switch_model.py``.

Design
------
* pysnmp is used for what it is good at, encoding and decoding SNMP messages
  (``pysnmp.proto.api.v2c`` with pyasn1's BER codec). pysnmp's ``SnmpEngine``
  is NOT used: building it loads every MIB module from disk (~0.5 s, ~30 MB
  RSS), it accepts a reply from any source address, and it keeps the
  community in a process-wide configuration store. Without the engine nothing
  touches the disk after import, so there is no executor job for SNMP; the
  module imports pysnmp at import time, which Home Assistant runs in its
  executor (``tests/test_snmp_api.py::test_engine_built_in_executor``).
* Host: an IP literal is used as is. A host name is resolved once per client
  with ``loop.getaddrinfo`` (executor, never blocking the loop), bounded by
  the timeout, IPv4 preferred.
* Transport: one asyncio datagram endpoint per request, CONNECTED to the
  switch. The kernel drops datagrams from other sources. ICMP "port
  unreachable" ends the call at once as ``SnmpTimeoutError``. A late reply to
  a timed-out request reaches a closed socket.
* Requests run strictly one after another per client (``asyncio.Lock``).
* Hard caps: at most ``MAX_ROWS_PER_TABLE`` rows per column/walk (the guard
  against an endless or huge table), a per-poll varbind budget computed from
  the poll's column lists (``poll_budget``: columns x (rows + 1 spare) +
  scalars, so the row cap and never the budget ends a walk on a big switch;
  at most ``MAX_VARBINDS_PER_POLL``), and ``MAX_VARBINDS_PER_REQUEST``
  varbinds per request. A walk stops when it
  leaves its base OID or reaches endOfMibView (complete), or when it does not
  advance, hits the row cap or the poll budget (incomplete, reported).
* Numeric OIDs only, no MIB lookup.
* Every byte from the network is untrusted. A datagram that cannot be read
  as the reply to the request in flight (not BER, too large, other
  request-id, community or version) is ignored until the timeout. A reply that
  IS ours (request-id and community match) but is broken raises
  ``SnmpResponseError``. The varbind count is checked with a tiny BER length
  walk before pyasn1 decodes anything.
* The community never appears in a log line, an exception text, a repr or an
  exception's ``__cause__``/``__context__``: errors are raised outside the
  ``except`` blocks that caught library exceptions, because pyasn1 error
  texts can quote the raw message, which contains the community.
"""

from __future__ import annotations

import asyncio
import hmac
import ipaddress
import logging
import secrets
import socket
import time
from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field
from typing import Any, Final

from pyasn1.codec.ber import decoder as _ber_decoder
from pyasn1.codec.ber import encoder as _ber_encoder
from pysnmp.proto import rfc1905
from pysnmp.proto.api import v2c

_LOGGER = logging.getLogger(__name__)

# --- limits -----------------------------------------------------------------

MAX_ROWS_PER_TABLE: Final = 64
MAX_VARBINDS_PER_REQUEST: Final = 32
# A walk reads up to MAX_ROWS_PER_TABLE rows plus one spare row (to tell
# "exactly 64" from "cut off"), so one column costs at most this many varbinds.
VARBINDS_PER_COLUMN: Final = MAX_ROWS_PER_TABLE + 1
MAX_REPLY_BYTES: Final = 16_384
MAX_OCTETS: Final = 1_024
MAX_OID_LENGTH: Final = 128
MAX_COMMUNITY_BYTES: Final = 255
_MAX_SUBID: Final = 2**32 - 1
_QUEUE_SIZE: Final = 16
_RESPONSE_PDU_TAG: Final = 0xA2

# --- walk stop reasons --------------------------------------------------------

STOP_END: Final = "end"  # left the subtree or endOfMibView: complete
STOP_ROW_CAP: Final = "row_cap"  # more rows exist than max_rows
STOP_NOT_ADVANCING: Final = "not_advancing"  # agent went back or repeated
STOP_BUDGET: Final = "budget"  # the poll's varbind budget ran out

# --- OIDs (numeric only) ------------------------------------------------------

SYSTEM_OIDS: Final[dict[str, str]] = {
    "sysDescr": "1.3.6.1.2.1.1.1.0",
    "sysObjectID": "1.3.6.1.2.1.1.2.0",
    "sysUpTime": "1.3.6.1.2.1.1.3.0",
    "sysName": "1.3.6.1.2.1.1.5.0",
}
IF_NUMBER_OID: Final = "1.3.6.1.2.1.2.1.0"
DOT1D_BASE_BRIDGE_ADDRESS_OID: Final = "1.3.6.1.2.1.17.1.1.0"
IF_X_ENTRY_OID: Final = "1.3.6.1.2.1.31.1.1.1"

IF_TABLE_COLUMNS: Final[dict[str, str]] = {
    "ifDescr": "1.3.6.1.2.1.2.2.1.2",
    "ifType": "1.3.6.1.2.1.2.2.1.3",
    "ifSpeed": "1.3.6.1.2.1.2.2.1.5",
    "ifPhysAddress": "1.3.6.1.2.1.2.2.1.6",
    "ifAdminStatus": "1.3.6.1.2.1.2.2.1.7",
    "ifOperStatus": "1.3.6.1.2.1.2.2.1.8",
    "ifInOctets": "1.3.6.1.2.1.2.2.1.10",
    "ifInDiscards": "1.3.6.1.2.1.2.2.1.13",
    "ifInErrors": "1.3.6.1.2.1.2.2.1.14",
    "ifOutOctets": "1.3.6.1.2.1.2.2.1.16",
    "ifOutDiscards": "1.3.6.1.2.1.2.2.1.19",
    "ifOutErrors": "1.3.6.1.2.1.2.2.1.20",
}
IF_X_TABLE_COLUMNS: Final[dict[str, str]] = {
    "ifName": "1.3.6.1.2.1.31.1.1.1.1",
    "ifInMulticastPkts": "1.3.6.1.2.1.31.1.1.1.2",
    "ifInBroadcastPkts": "1.3.6.1.2.1.31.1.1.1.3",
    "ifHCInOctets": "1.3.6.1.2.1.31.1.1.1.6",
    "ifHCInMulticastPkts": "1.3.6.1.2.1.31.1.1.1.8",
    "ifHCInBroadcastPkts": "1.3.6.1.2.1.31.1.1.1.9",
    "ifHCOutOctets": "1.3.6.1.2.1.31.1.1.1.10",
    "ifHighSpeed": "1.3.6.1.2.1.31.1.1.1.15",
    "ifConnectorPresent": "1.3.6.1.2.1.31.1.1.1.17",
    "ifAlias": "1.3.6.1.2.1.31.1.1.1.18",
}

# Static poll (every ~10 min): names, types, speeds, MACs, connector flag.
STATIC_SCALARS: Final = (
    *SYSTEM_OIDS.values(),
    IF_NUMBER_OID,
    DOT1D_BASE_BRIDGE_ADDRESS_OID,
)
STATIC_IF_COLUMNS: Final = ("ifDescr", "ifType", "ifSpeed", "ifPhysAddress")
STATIC_IF_X_COLUMNS: Final = (
    "ifName",
    "ifHighSpeed",
    "ifConnectorPresent",
    "ifAlias",
)
# Counter poll (every ~30 s): state and counters.
COUNTER_SCALARS: Final = (SYSTEM_OIDS["sysUpTime"],)
COUNTER_IF_COLUMNS: Final = (
    "ifAdminStatus",
    "ifOperStatus",
    "ifInDiscards",
    "ifInErrors",
    "ifOutDiscards",
    "ifOutErrors",
)
OCTETS_32: Final = ("ifInOctets", "ifOutOctets")
OCTETS_64: Final = ("ifHCInOctets", "ifHCOutOctets")
# In-broadcast/-multicast packets (1.55.0, storm detection): the 64-bit pair
# on a switch with 64-bit counters, else the 32-bit pair. Only the incoming
# direction: a storm shows at the port it enters; outgoing broadcast is the
# same flood on every port.
PKTS_64: Final = ("ifHCInBroadcastPkts", "ifHCInMulticastPkts")
PKTS_32: Final = ("ifInBroadcastPkts", "ifInMulticastPkts")
PACKET_COLUMN_NAMES: Final = frozenset((*PKTS_64, *PKTS_32))


def poll_budget(columns: int, scalars: int) -> int:
    """Varbinds one poll may receive: every column read to the row cap."""
    return columns * VARBINDS_PER_COLUMN + scalars


# Static: 8 columns, 6 scalars -> 526.
STATIC_POLL_BUDGET: Final = poll_budget(
    len(STATIC_IF_COLUMNS) + len(STATIC_IF_X_COLUMNS), len(STATIC_SCALARS)
)
# Counter: 6 state/error columns plus the 64-bit AND the 32-bit octet pair
# (walked on a 32-bit switch, or fetched per interface by GET when a 64-bit
# switch lacks them on some interfaces), one packet pair (1.55.0), sysUpTime
# and the one-row probe for 64-bit counters -> 12 columns, 2 scalars -> 782.
COUNTER_POLL_BUDGET: Final = poll_budget(
    len(COUNTER_IF_COLUMNS) + len(OCTETS_64) + len(OCTETS_32) + len(PKTS_64),
    len(COUNTER_SCALARS) + 1,
)
MAX_VARBINDS_PER_POLL: Final = max(STATIC_POLL_BUDGET, COUNTER_POLL_BUDGET)

# --- private polls (1.55.0) ---------------------------------------------------
# Read-only objects of the TL-SG3424's private MIB (TP-Link, v150713 MIBs;
# values verified against read-only dumps of the owner's switch). The
# firmware of 2013 is known to crash on a walk over some subtrees, so a
# private poll reads ONLY these named scalars and columns, one column per
# GETBULK with max-repetitions <= PRIVATE_MAX_REPETITIONS, with a pause of
# PRIVATE_PAUSE_S before every request: exactly the conditions of a read of
# the whole private tree that ran without a crash. Several of these objects
# are read-write on the switch (loopbackDetectionState, ...): this client can
# only encode GET and GETBULK, so reading them never changes anything.

TPLINK_SG3424_BASE: Final = "1.3.6.1.4.1.11863.1.1.3"
_TP: Final = TPLINK_SG3424_BASE
PRIVATE_LOOP_STATE: Final = "loop_state"
PRIVATE_PROTECTION: Final = "protection"
PRIVATE_KINDS: Final = (PRIVATE_LOOP_STATE, PRIVATE_PROTECTION)
PRIVATE_MAX_REPETITIONS: Final = 10
PRIVATE_PAUSE_S: Final = 0.1
# Rows per private column: the measured table sizes (24 ports, 8 DoS
# types). A walk asks for one row more than its cap, so no GETBULK of these
# polls reads more than one object past the end of a column; more rows than
# the cap mark the column incomplete (its values are not used). The MAC table
# pages below are the exception: their size is not known in advance, so a
# page reads up to PRIVATE_MAX_REPETITIONS (10, one whole request) objects
# past the end of the port column, at most PRIVATE_FDB_PAGE_ROWS (32) objects
# per page in all; those objects end the page and are never kept.
PRIVATE_PORT_ROWS: Final = 24
PRIVATE_DOS_ROWS: Final = 8
PRIVATE_SCALARS: Final[dict[str, dict[str, str]]] = {
    PRIVATE_LOOP_STATE: {},
    PRIVATE_PROTECTION: {
        "loopbackDetectionEnable": f"{_TP}.2.1.5.1.0",
        "loopbackDetectionInterval": f"{_TP}.2.1.5.2.0",
        "loopbackDetectionRecoveryTime": f"{_TP}.2.1.5.3.0",
        "stpEnable": f"{_TP}.4.1.1.1.0",
        "rstpEnable": f"{_TP}.4.1.1.2.0",
        "mstpEnable": f"{_TP}.4.1.1.3.0",
        "stpEnableStatus": f"{_TP}.4.1.3.1.0",
        "stpMode": f"{_TP}.4.1.3.2.0",
        "dosDefendGlobalEnable": f"{_TP}.8.4.1.1.0",
        # public BRIDGE-MIB, read with the private scalars (one GET)
        "dot1dStpTopChanges": "1.3.6.1.2.1.17.2.4.0",
    },
}
PRIVATE_COLUMNS: Final[dict[str, dict[str, str]]] = {
    PRIVATE_LOOP_STATE: {
        # No scalars: always "supported"; empty columns mean "no data"
        # (unmeasured how the firmware answers with LD off globally).
        "loopbackDetectionLoopState": f"{_TP}.2.1.5.4.1.5",
        "loopbackDetectionBlockState": f"{_TP}.2.1.5.4.1.6",
    },
    PRIVATE_PROTECTION: {
        "loopbackDetectionState": f"{_TP}.2.1.5.4.1.2",
        "loopbackDetectionProcessMode": f"{_TP}.2.1.5.4.1.3",
        "loopbackDetectionRecoverMode": f"{_TP}.2.1.5.4.1.4",
        "stormControlBroadCastRate": f"{_TP}.6.2.2.1.1.2",
        "stormControlMultiCastRate": f"{_TP}.6.2.2.1.1.3",
        "stormControlULRate": f"{_TP}.6.2.2.1.1.4",
        "dosDefendListType": f"{_TP}.8.4.2.1.1.2",
        "dosDefendListEntryEnable": f"{_TP}.8.4.2.1.1.3",
    },
}


PRIVATE_COLUMN_ROWS: Final[dict[str, int]] = {
    "dosDefendListType": PRIVATE_DOS_ROWS,
    "dosDefendListEntryEnable": PRIVATE_DOS_ROWS,
}


def private_rows(name: str) -> int:
    """Row cap of one private column (``PRIVATE_PORT_ROWS`` by default)."""
    return PRIVATE_COLUMN_ROWS.get(name, PRIVATE_PORT_ROWS)


def private_budget(kind: str) -> int:
    """Varbinds one private poll of ``kind`` may receive."""
    return sum(private_rows(name) + 1 for name in PRIVATE_COLUMNS[kind]) + len(
        PRIVATE_SCALARS[kind]
    )


# --- MAC address table (1.57.0) -----------------------------------------------
# The TL-SG3424's private MAC table (tpl2BridgeManageDynAddrCtrlEntry, index:
# six MAC bytes + VLAN id; measured read-only 2026-12-04, plan
# docs/plans/2026-12-04-switch-port-assignment.md). Only the port column is
# read (MAC and VLAN are in the index), in pages of at most
# PRIVATE_FDB_PAGE_ROWS objects with the rules of the private polls (one
# column per GETBULK, max-repetitions <= 10, the private pause before every
# request). The status column (.5) is writable on the switch; this client
# cannot encode a SET, so nothing is ever written.
# 1.57.1: the real TL-SG3424 does NOT walk this column in lexicographic OID
# order (raw walk of 2026-12-01: 78 rows, no duplicate, the end is reached,
# about 40 steps back, the first between rows 2 and 3). GETNEXT/GETBULK from
# the last OID read goes on in the switch's own order. So a page never
# compares OIDs: progress is an OID not read before in this round (the
# caller hands in the round's OIDs, ``seen``), the end is the first object
# outside the port column or endOfMibView.
FDB_TABLE_BASE: Final = f"{_TP}.2.3.2.2.1"
FDB_PORT_COLUMN: Final = f"{FDB_TABLE_BASE}.3"
PRIVATE_FDB_PAGE_ROWS: Final = 32
FDB_INDEX_PARTS: Final = 7  # six MAC bytes + VLAN id
_FDB_PORT_BASE: Final = tuple(int(p) for p in FDB_PORT_COLUMN.split("."))
STOP_PAGE: Final = "page"  # the page is full; more rows may follow

# Only these PDUs can be encoded at all: the client never writes.
_ENCODABLE_PDUS: Final = frozenset({"get", "getbulk"})

# --- errors -------------------------------------------------------------------


class SnmpError(Exception):
    """Base class of every error raised by this module."""


class SnmpTimeoutError(SnmpError):
    """No valid answer: switch down, SNMP off, or wrong community.

    SNMP v2c agents drop requests with a wrong community silently, so these
    three causes cannot be told apart. Also raised when the host name cannot
    be resolved or the switch's port is unreachable (ICMP).
    """


class SnmpResponseError(SnmpError):
    """The switch answered, but the answer is broken or reports an error."""


class SnmpNoSuchObject(SnmpError):
    """The switch does not have the requested object(s)."""

    def __init__(self, message: str, oids: tuple[str, ...]) -> None:
        super().__init__(message)
        self.oids = oids


class _TooBig(SnmpResponseError):
    """errorStatus tooBig: the caller may retry with fewer repetitions."""


# --- values -------------------------------------------------------------------

_KIND_BY_TAG: Final[dict[Any, str]] = {
    v2c.Integer.tagSet: "integer",
    v2c.OctetString.tagSet: "octets",
    v2c.ObjectIdentifier.tagSet: "oid",
    v2c.IpAddress.tagSet: "ipaddress",
    v2c.Counter32.tagSet: "counter32",
    v2c.Gauge32.tagSet: "gauge32",
    v2c.TimeTicks.tagSet: "timeticks",
    v2c.Opaque.tagSet: "opaque",
    v2c.Counter64.tagSet: "counter64",
    v2c.Null.tagSet: "null",
    rfc1905.NoSuchObject.tagSet: "nosuchobject",
    rfc1905.NoSuchInstance.tagSet: "nosuchinstance",
    rfc1905.EndOfMibView.tagSet: "endofmibview",
}
_INT_KINDS: Final = frozenset(
    {"integer", "counter32", "gauge32", "timeticks", "counter64"}
)
_MISSING_KINDS: Final = frozenset({"nosuchobject", "nosuchinstance", "endofmibview"})
_ERROR_NAMES: Final = {
    1: "tooBig",
    2: "noSuchName",
    3: "badValue",
    4: "readOnly",
    5: "genErr",
    6: "noAccess",
    16: "authorizationError",
}


@dataclass(frozen=True, slots=True)
class SnmpValue:
    """One raw SNMP value.

    ``kind`` is one of: integer, octets, oid, ipaddress, counter32, gauge32,
    timeticks, opaque, counter64, null, nosuchobject, nosuchinstance,
    endofmibview. ``value`` is an ``int`` for the integer kinds (range already
    checked by the decoder: Counter32/Gauge32/TimeTicks 0..2**32-1, Counter64
    0..2**64-1, Integer -2**31..2**31-1), ``bytes`` for octets/opaque (at most
    ``MAX_OCTETS``), a dotted ``str`` for oid/ipaddress and ``None`` otherwise.
    Plausibility (absurd counters, resets) is the model's job.
    """

    kind: str
    value: int | bytes | str | None

    def text(self, limit: int = 255) -> str:
        """Printable text: UTF-8 with replacement, control characters removed."""
        if isinstance(self.value, bytes):
            raw = self.value.decode("utf-8", "replace")
        elif self.value is None:
            raw = ""
        else:
            raw = str(self.value)
        return "".join(ch for ch in raw if ch.isprintable()).strip()[:limit]


VarBind = tuple[str, SnmpValue]


@dataclass(frozen=True, slots=True)
class SnmpWalkResult:
    """Result of ``async_bulk_walk``.

    ``stop`` says why the walk ended: ``"end"`` (left the subtree or
    endOfMibView: all rows are there), ``"row_cap"`` (more rows exist than
    ``max_rows``), ``"not_advancing"`` (the agent repeated or went back) or
    ``"budget"`` (the varbind budget ran out). Only ``"end"`` is complete.
    """

    rows: list[VarBind]
    stop: str

    @property
    def complete(self) -> bool:
        """True when every row of the subtree was read."""
        return self.stop == STOP_END


@dataclass(frozen=True, slots=True)
class SnmpDeviceInfo:
    """Result of ``async_test_connection``."""

    sys_descr: str
    sys_object_id: str | None
    sys_name: str
    sys_uptime: int | None  # TimeTicks (1/100 s)
    if_number: int | None
    has_if_x_table: bool
    has_hc_counters: bool


@dataclass(frozen=True, slots=True)
class SnmpPollResult:
    """Raw result of one ``async_poll``.

    ``if_table`` / ``if_x_table``: column name -> {ifIndex: value}. Only the
    columns of the poll kind are present; a column that was walked but had no
    rows is an empty dict. ``incomplete_columns`` names every column whose walk
    did not end cleanly (row cap, budget, agent not advancing); ``truncated``
    is True when that list names a column other than the packet columns
    (``PACKET_COLUMN_NAMES``) or a cap cut anything else. An incomplete
    packet column only costs the packet rates, never the 1.54.0 bit rates.

    ``octet_width`` (counter poll only, else empty): ifIndex -> 64 when the
    interface's octets are in ``if_x_table["ifHCInOctets"/"ifHCOutOctets"]``,
    32 when they are in ``if_table["ifInOctets"/"ifOutOctets"]``. On a switch
    with 64-bit counters an interface without them (e.g. a VLAN interface)
    falls back to its 32-bit counters. Interfaces with neither are absent.
    """

    static: bool
    system: dict[str, SnmpValue]
    if_number: SnmpValue | None
    if_table: dict[str, dict[int, SnmpValue]]
    if_x_table: dict[str, dict[int, SnmpValue]]
    bridge_address: SnmpValue | None
    has_hc_counters: bool | None
    octet_width: dict[int, int]
    incomplete_columns: tuple[str, ...]
    varbinds: int
    requests: int
    truncated: bool
    duration: float
    # column name -> walk stop reason ("end", "row_cap", "not_advancing",
    # "budget"); added in package 2, every walked column is present.
    stop_reasons: dict[str, str] = field(default_factory=dict)
    # 1.55.0, counter poll only: 64 when the packet columns are PKTS_64
    # (Counter64), 32 when they are PKTS_32 (Counter32); None for a static
    # poll. The packet columns are in ``if_x_table`` (absent rows: unknown).
    packet_width: int | None = None


@dataclass(frozen=True, slots=True)
class SnmpPrivateResult:
    """Raw result of one ``async_poll_private`` (1.55.0).

    ``scalars``: name of ``PRIVATE_SCALARS[kind]`` -> value; objects the
    switch does not have are left out and named in ``missing``. ``columns``:
    name of ``PRIVATE_COLUMNS[kind]`` -> {index: value} (the index is the
    port number, or the DoS type number); a column that was not read
    (``supported`` False) is absent. ``supported`` is False when the switch
    has none of the kind's private objects: no private scalar answered
    (protection). ``loop_state`` has no scalars and is always supported:
    empty columns mean "no data", never "switch it off" (unmeasured how the
    firmware answers with loopback detection off globally).
    """

    kind: str
    supported: bool
    scalars: dict[str, SnmpValue]
    columns: dict[str, dict[int, SnmpValue]]
    missing: tuple[str, ...]
    incomplete_columns: tuple[str, ...]
    varbinds: int
    requests: int
    duration: float

    @property
    def complete(self) -> bool:
        """Every scalar answered and every column read to its end."""
        return (
            self.supported
            and not self.missing
            and not self.incomplete_columns
            and set(self.columns) == set(PRIVATE_COLUMNS[self.kind])
        )


@dataclass(frozen=True, slots=True)
class SnmpFdbPage:
    """Result of ``async_read_fdb_page`` (1.57.0): one page of the MAC table.

    ``rows``: ``(mac, vlan, port value)`` per row with a valid 7-part index,
    in walk order (``mac`` as ``aa:bb:cc:dd:ee:ff``). The MACs are client
    data: never log them, never put them into a snapshot (hence no repr).
    ``dropped`` counts rows of the column with another index shape.
    ``next_cursor`` is the OID of the last row read (inside the column),
    ``None`` when the page read nothing. ``stop``: ``"end"`` (the column
    ended, ``done``), ``"page"`` (the page is full, more rows may follow) or
    ``"not_advancing"`` (the switch answered nothing, the OID asked for, or
    an OID already read in this round: a repeat or a loop, the round is
    unusable). ``read_oids`` (1.57.1): the OIDs of every row read, in walk
    order, for the round's set of read OIDs (they hold MAC bytes: no repr).
    """

    rows: tuple[tuple[str, int, SnmpValue], ...] = field(repr=False)
    next_cursor: str | None = field(repr=False)
    done: bool
    stop: str
    dropped: int
    requests: int
    varbinds: int
    duration: float
    read_oids: tuple[str, ...] = field(default=(), repr=False)


@dataclass(slots=True)
class _Budget:
    limit: int = MAX_VARBINDS_PER_POLL
    used: int = 0
    requests: int = 0
    truncated: bool = False
    max_reps: int = MAX_VARBINDS_PER_REQUEST  # lowered after tooBig
    pause: float = 0.0  # seconds before every request (private polls)

    @property
    def remaining(self) -> int:
        return max(0, self.limit - self.used)


@dataclass(slots=True)
class _Column:
    base: tuple[int, ...]
    cursor: tuple[int, ...]
    rows: list[tuple[tuple[int, ...], SnmpValue]] = field(default_factory=list)
    stop: str | None = None


@dataclass(frozen=True, slots=True)
class _Peek:
    version: int
    community: bytes
    pdu_tag: int
    request_id: int
    varbinds: int  # capped at limit + 1


# --- helpers --------------------------------------------------------------------


def _parse_oid(oid: str) -> tuple[int, ...]:
    """Parse a numeric dotted OID; raise ValueError for anything else.

    Only shapes the BER encoder accepts pass: 2 to 128 arcs, each
    0..2**32-1, first arc 0, 1 or 2, second arc below 40 under arcs 0 and 1.
    """
    if not isinstance(oid, str):
        raise TypeError("OID must be a string")
    parts = oid.split(".")
    if not 2 <= len(parts) <= MAX_OID_LENGTH:
        raise ValueError("OID has a bad length")
    out: list[int] = []
    for part in parts:
        if not part.isdigit() or not part.isascii() or len(part) > 10:
            raise ValueError("OID must be numeric")
        sub = int(part)
        if sub > _MAX_SUBID:
            raise ValueError("OID sub-identifier out of range")
        out.append(sub)
    if out[0] > 2:
        raise ValueError("OID must start with 0, 1 or 2")
    if out[0] < 2 and out[1] >= 40:
        raise ValueError("second OID arc must be below 40 under 0 and 1")
    return tuple(out)


def _oid_str(oid: tuple[int, ...]) -> str:
    return ".".join(str(sub) for sub in oid)


def _convert_value(val: Any) -> SnmpValue | None:
    """Turn a decoded pyasn1 value into an SnmpValue; None = not acceptable."""
    kind = _KIND_BY_TAG.get(val.tagSet)
    if kind is None:
        return None
    if kind in _INT_KINDS:
        return SnmpValue(kind, int(val))
    if kind in ("octets", "opaque"):
        raw = bytes(val.asOctets())
        return SnmpValue(kind, raw) if len(raw) <= MAX_OCTETS else None
    if kind == "ipaddress":
        raw = bytes(val.asOctets())
        if len(raw) != 4:
            return None
        return SnmpValue(kind, ".".join(str(b) for b in raw))
    if kind == "oid":
        sub = tuple(int(x) for x in val)
        if not 1 <= len(sub) <= MAX_OID_LENGTH:
            return None
        return SnmpValue(kind, _oid_str(sub))
    return SnmpValue(kind, None)


def _tlv(buf: bytes, pos: int, end: int) -> tuple[int, int, int] | None:
    """Read one definite-length BER TLV header: (tag, value start, value end)."""
    if pos + 2 > end:
        return None
    tag = buf[pos]
    if tag & 0x1F == 0x1F:
        return None  # multi-byte tags do not occur in SNMP
    first = buf[pos + 1]
    pos += 2
    if first < 0x80:
        length = first
    else:
        count = first & 0x7F
        if not 1 <= count <= 4 or pos + count > end:
            return None  # indefinite or absurd length
        length = int.from_bytes(buf[pos : pos + count], "big")
        pos += count
    if pos + length > end:
        return None
    return tag, pos, pos + length


def _peek(raw: bytes, limit: int) -> _Peek | None:
    """Read the SNMP envelope with plain length arithmetic, no value decoding.

    Returns None when the datagram is not a well-formed v1/v2c message.
    Counts the varbinds without decoding them (stops counting above limit).
    """
    outer = _tlv(raw, 0, len(raw))
    if outer is None or outer[0] != 0x30 or outer[2] != len(raw):
        return None
    _, pos, end = outer
    fields: list[tuple[int, int, int]] = []
    for want in (0x02, 0x04, None):
        item = _tlv(raw, pos, end)
        if item is None or (want is not None and item[0] != want):
            return None
        fields.append(item)
        pos = item[2]
    (_, vs, ve), (_, cs, ce), (pdu_tag, ps, pe) = fields
    if not 1 <= ve - vs <= 5:
        return None
    pos = ps
    ints: list[int] = []
    for _ in range(3):
        item = _tlv(raw, pos, pe)
        if item is None or item[0] != 0x02 or not 1 <= item[2] - item[1] <= 5:
            return None
        ints.append(int.from_bytes(raw[item[1] : item[2]], "big", signed=True))
        pos = item[2]
    vbl = _tlv(raw, pos, pe)
    if vbl is None or vbl[0] != 0x30:
        return None
    count = 0
    pos = vbl[1]
    while pos < vbl[2] and count <= limit:
        item = _tlv(raw, pos, vbl[2])
        if item is None or item[0] != 0x30:
            return None
        count += 1
        pos = item[2]
    return _Peek(
        version=int.from_bytes(raw[vs:ve], "big", signed=True),
        community=raw[cs:ce],
        pdu_tag=pdu_tag,
        request_id=ints[0],
        varbinds=count,
    )


class _Secret:
    """Holds the community; its repr never shows the value."""

    __slots__ = ("value",)

    def __init__(self, value: bytes) -> None:
        self.value = value

    def __repr__(self) -> str:
        return "<hidden>"

    __str__ = __repr__


class _ReplyProtocol(asyncio.DatagramProtocol):
    """Collects datagrams from the connected peer into a small queue.

    A socket error (ICMP port unreachable on a connected socket) is queued as
    ``(None, None)`` so the waiting request ends at once.
    """

    def __init__(self) -> None:
        self.queue: asyncio.Queue[tuple[bytes | None, Any]] = asyncio.Queue(_QUEUE_SIZE)
        self.failed = False

    def datagram_received(self, data: bytes, addr: Any) -> None:
        try:
            self.queue.put_nowait((data, addr))
        except asyncio.QueueFull:
            pass  # flooding: drop

    def error_received(self, exc: Exception) -> None:
        _LOGGER.debug("SNMP socket error: %s", type(exc).__name__)
        self.failed = True
        try:
            self.queue.put_nowait((None, None))
        except asyncio.QueueFull:
            pass  # self.failed is checked as well


# --- client ---------------------------------------------------------------------


class SnmpSwitchClient:
    """Read-only SNMP v2c client for one switch."""

    def __init__(
        self,
        host: str,
        port: int,
        community: str,
        *,
        timeout: float = 2.0,
        retries: int = 1,
        private_pause: float = PRIVATE_PAUSE_S,
    ) -> None:
        if not isinstance(host, str) or not host or len(host) > 253:
            raise ValueError("bad host")
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError("bad port")
        if not isinstance(community, str):
            raise TypeError("community must be a string")
        secret = community.encode("utf-8")
        if not 1 <= len(secret) <= MAX_COMMUNITY_BYTES:
            raise ValueError("community must have 1 to 255 bytes")
        if not 0 < timeout <= 60:
            raise ValueError("bad timeout")
        if not 0 <= retries <= 5:
            raise ValueError("bad retries")
        if not 0 <= private_pause <= 1:
            raise ValueError("bad private pause")
        self._private_pause = float(private_pause)
        self._host = host
        self._port = port
        self._target = f"{host}:{port}"
        self.__secret = _Secret(secret)  # never logged or shown
        self._timeout = float(timeout)
        self._retries = retries
        self._lock = asyncio.Lock()
        self._has_hc: bool | None = None
        self._address: tuple[int, tuple[str, int]] | None = None

    def __repr__(self) -> str:
        return f"SnmpSwitchClient(host={self._host!r}, port={self._port})"

    __str__ = __repr__

    @property
    def host(self) -> str:
        """Switch host."""
        return self._host

    @property
    def port(self) -> int:
        """Switch UDP port."""
        return self._port

    # -- public API ----------------------------------------------------------

    async def async_get(
        self, oids: Sequence[str], *, allow_missing: bool = False
    ) -> dict[str, SnmpValue]:
        """GET up to ``MAX_VARBINDS_PER_REQUEST`` OIDs in one request.

        Returns {oid: value} in request order. Objects the switch does not
        have raise ``SnmpNoSuchObject``, or are left out with
        ``allow_missing=True``.
        """
        return await self._async_get(oids, allow_missing, _Budget())

    async def async_bulk_walk(
        self, base_oid: str, max_rows: int = MAX_ROWS_PER_TABLE
    ) -> SnmpWalkResult:
        """Walk the subtree below ``base_oid`` with GETBULK.

        At most ``min(max_rows, MAX_ROWS_PER_TABLE)`` rows; ``stop`` and
        ``complete`` of the result say whether the walk was cut off.
        """
        base = _parse_oid(base_oid)
        rows = max(1, min(int(max_rows), MAX_ROWS_PER_TABLE))
        col = (await self._async_walk_columns([base], rows, _Budget()))[0]
        return SnmpWalkResult(
            rows=[(_oid_str(oid), val) for oid, val in col.rows],
            stop=col.stop or STOP_BUDGET,
        )

    async def async_test_connection(self) -> SnmpDeviceInfo:
        """Read identity and capabilities (3 requests at most)."""
        budget = _Budget()
        values = await self._async_get(
            [
                SYSTEM_OIDS["sysDescr"],
                SYSTEM_OIDS["sysObjectID"],
                SYSTEM_OIDS["sysUpTime"],
                SYSTEM_OIDS["sysName"],
                IF_NUMBER_OID,
            ],
            True,
            budget,
        )
        oid_val = values.get(SYSTEM_OIDS["sysObjectID"])
        uptime = values.get(SYSTEM_OIDS["sysUpTime"])
        if_number = values.get(IF_NUMBER_OID)
        ifx = await self._async_walk_columns(
            [_parse_oid(IF_X_ENTRY_OID)], 1, budget, probe=True
        )
        has_ifx = bool(ifx[0].rows)
        has_hc = await self._async_probe_hc(budget) if has_ifx else False
        if_count = (
            int(if_number.value)  # type: ignore[arg-type]
            if if_number is not None and if_number.kind == "integer"
            else None
        )
        info = SnmpDeviceInfo(
            sys_descr=_text(values.get(SYSTEM_OIDS["sysDescr"])),
            sys_object_id=str(oid_val.value)
            if oid_val is not None and oid_val.kind == "oid"
            else None,
            sys_name=_text(values.get(SYSTEM_OIDS["sysName"])),
            sys_uptime=int(uptime.value)  # type: ignore[arg-type]
            if uptime is not None and uptime.kind == "timeticks"
            else None,
            if_number=if_count
            if if_count is not None and 0 <= if_count <= 100_000
            else None,
            has_if_x_table=has_ifx,
            has_hc_counters=has_hc,
        )
        _LOGGER.debug(
            "SNMP %s: test ok, ifXTable=%s, 64-bit counters=%s",
            self._target,
            has_ifx,
            has_hc,
        )
        return info

    async def async_poll(self, *, static: bool = False) -> SnmpPollResult:
        """One poll, at most ``STATIC_POLL_BUDGET`` / ``COUNTER_POLL_BUDGET``
        varbinds received.

        ``static=False`` (every ~30 s): sysUpTime, admin/oper state, error and
        discard counters, octet counters (64-bit when the switch has them,
        detected once and remembered, with a per-interface 32-bit fallback),
        in-broadcast/-multicast packet counters (``PKTS_64`` with 64-bit
        counters, else ``PKTS_32``; ``packet_width`` says which).
        ``static=True`` (every ~10 min): system group, ifNumber,
        dot1dBaseBridgeAddress, ifDescr/ifType/ifSpeed/ifPhysAddress,
        ifName/ifHighSpeed/ifConnectorPresent/ifAlias.
        """
        started = time.monotonic()
        budget = _Budget(STATIC_POLL_BUDGET if static else COUNTER_POLL_BUDGET)
        if static:
            scalars = list(STATIC_SCALARS)
            if_cols: tuple[str, ...] = STATIC_IF_COLUMNS
            ifx_cols: tuple[str, ...] = STATIC_IF_X_COLUMNS
        else:
            scalars = list(COUNTER_SCALARS)
            if_cols = COUNTER_IF_COLUMNS
            ifx_cols = ()

        values = await self._async_get(scalars, True, budget)
        has_hc = self._has_hc
        if not static:
            if has_hc is None:
                has_hc = await self._async_probe_hc(budget)
            if has_hc:
                ifx_cols = (*OCTETS_64, *PKTS_64)
            else:
                if_cols = (*if_cols, *OCTETS_32)
                ifx_cols = PKTS_32

        names = [*if_cols, *ifx_cols]
        bases = [
            _parse_oid(IF_TABLE_COLUMNS.get(name) or IF_X_TABLE_COLUMNS[name])
            for name in names
        ]
        cut_before = budget.truncated
        columns = await self._async_walk_columns(bases, MAX_ROWS_PER_TABLE, budget)
        # A column the walk cut off is named in ``incomplete``; whether that
        # truncates the poll is decided below (packet columns do not).
        budget.truncated = cut_before
        if_table: dict[str, dict[int, SnmpValue]] = {}
        if_x_table: dict[str, dict[int, SnmpValue]] = {}
        incomplete: list[str] = []
        stops: dict[str, str] = {}
        for name, col in zip(names, columns, strict=True):
            stops[name] = col.stop or STOP_END
            if col.stop != STOP_END:
                incomplete.append(name)
            table = if_table if name in IF_TABLE_COLUMNS else if_x_table
            table[name] = _rows_by_index(col)
        if static and not any(if_x_table.values()):
            if_x_table = {}

        octet_width: dict[int, int] = {}
        if not static:
            if has_hc:
                octet_width = await self._async_octet_fallback(
                    if_table, if_x_table, budget
                )
            else:
                # Without 64-bit counters only the 32-bit packet pair is
                # kept, and only when the switch has it (no ifXTable: {}).
                if_x_table = {
                    name: rows
                    for name, rows in if_x_table.items()
                    if name in PKTS_32 and rows
                }
                octet_width = _widths(if_table, OCTETS_32, 32)

        system = {
            name: values[oid] for name, oid in SYSTEM_OIDS.items() if oid in values
        }
        result = SnmpPollResult(
            static=static,
            system=system,
            if_number=values.get(IF_NUMBER_OID),
            if_table=if_table,
            if_x_table=if_x_table,
            bridge_address=values.get(DOT1D_BASE_BRIDGE_ADDRESS_OID),
            has_hc_counters=has_hc,
            octet_width=octet_width,
            incomplete_columns=tuple(incomplete),
            varbinds=budget.used,
            requests=budget.requests,
            truncated=budget.truncated
            or any(name not in PACKET_COLUMN_NAMES for name in incomplete),
            duration=time.monotonic() - started,
            stop_reasons=stops,
            packet_width=None if static else (64 if has_hc else 32),
        )
        _LOGGER.debug(
            "SNMP %s: %s poll, %d requests, %d varbinds, incomplete=%s, %.3f s",
            self._target,
            "static" if static else "counter",
            result.requests,
            result.varbinds,
            ",".join(incomplete) or "-",
            result.duration,
        )
        return result

    async def async_poll_private(self, kind: str) -> SnmpPrivateResult:
        """One private poll of ``kind`` (``PRIVATE_KINDS``), read-only.

        Reads only the named scalars (one GET) and columns of the kind, one
        column per GETBULK with max-repetitions <= ``PRIVATE_MAX_REPETITIONS``
        and the client's private pause before every request; at most
        ``private_rows(name)`` rows per column, so no request reads more than
        one object past a column's end (see the section comment).
        Which switch may be asked is the caller's decision (profile by
        sysObjectID). Errors are those of every request (``SnmpError``); the
        caller bounds the poll's total time.
        """
        if kind not in PRIVATE_KINDS:
            raise ValueError("unknown private poll kind")
        started = time.monotonic()
        budget = _Budget(
            private_budget(kind),
            max_reps=PRIVATE_MAX_REPETITIONS,
            pause=self._private_pause,
        )
        scalar_oids = PRIVATE_SCALARS[kind]
        scalars: dict[str, SnmpValue] = {}
        supported = True
        if scalar_oids:
            got = await self._async_get(list(scalar_oids.values()), True, budget)
            scalars = {
                name: got[oid] for name, oid in scalar_oids.items() if oid in got
            }
            supported = any(
                scalar_oids[name].startswith(f"{TPLINK_SG3424_BASE}.")
                for name in scalars
            )
        columns: dict[str, dict[int, SnmpValue]] = {}
        incomplete: list[str] = []
        if supported:
            for name, oid in PRIVATE_COLUMNS[kind].items():
                col = (
                    await self._async_walk_columns(
                        [_parse_oid(oid)], private_rows(name), budget
                    )
                )[0]
                if col.stop != STOP_END:
                    incomplete.append(name)
                columns[name] = _rows_by_index(col)
        result = SnmpPrivateResult(
            kind=kind,
            supported=supported,
            scalars=scalars,
            columns=columns,
            missing=tuple(name for name in scalar_oids if name not in scalars),
            incomplete_columns=tuple(incomplete),
            varbinds=budget.used,
            requests=budget.requests,
            duration=time.monotonic() - started,
        )
        _LOGGER.debug(
            "SNMP %s: private %s poll, supported=%s, %d requests, %d varbinds, "
            "incomplete=%s, %.3f s",
            self._target,
            kind,
            supported,
            result.requests,
            result.varbinds,
            ",".join(incomplete) or "-",
            result.duration,
        )
        return result

    async def async_read_fdb_page(
        self, cursor: str | None, seen: AbstractSet[str] = frozenset()
    ) -> SnmpFdbPage:
        """Read one page of the MAC table's port column (1.57.0), read-only.

        ``cursor`` is ``None`` for the start of the column, else the OID of
        the last row of the previous page; a cursor outside the port column
        raises ``ValueError`` (a caller's bug can never start a walk
        elsewhere). ``seen`` (1.57.1) holds the OIDs the round has read on
        its earlier pages; it is only read. The switch walks the column in
        its own order, not in OID order (see the module notes above
        ``FDB_TABLE_BASE``): a row counts when its OID was not read before in
        this round, the OID asked for or an OID read before ends the page as
        ``not_advancing``; the first object outside the column or
        endOfMibView ends it as ``end``, whatever its position in OID order.
        At most ``PRIVATE_FDB_PAGE_ROWS`` objects per page: one
        column per GETBULK with max-repetitions <= ``PRIVATE_MAX_REPETITIONS``
        (10, 10, 10, 2) and the private pause before every request. The last
        request may read up to 10 objects past the end of the port column
        (one whole request when the column ends at a request boundary; still
        at most 32 in all); they end the page and are not kept. Which
        switch may be asked is the caller's decision. Errors are those of
        every request (``SnmpError``); the caller bounds the page's time.
        """
        if cursor is None:
            start = _FDB_PORT_BASE
        else:
            start = _parse_oid(cursor)
            if (
                len(start) <= len(_FDB_PORT_BASE)
                or start[: len(_FDB_PORT_BASE)] != _FDB_PORT_BASE
            ):
                raise ValueError("cursor outside the MAC table's port column")
        started = time.monotonic()
        budget = _Budget(
            PRIVATE_FDB_PAGE_ROWS,
            max_reps=PRIVATE_MAX_REPETITIONS,
            pause=self._private_pause,
        )
        read: list[tuple[tuple[int, ...], SnmpValue]] = []
        read_oids: list[str] = []
        # The start never counts as progress: neither the column itself
        # (the first page) nor the cursor (already read on the last page).
        page_seen: set[str] = {_oid_str(start)}
        current = start
        stop: str | None = None
        while stop is None:
            want = PRIVATE_FDB_PAGE_ROWS - budget.used
            if want < 1:
                stop = STOP_PAGE
                break
            reps = min(budget.max_reps, want)
            varbinds = await self._async_bulk([current], reps, budget)
            if not varbinds:
                stop = STOP_NOT_ADVANCING
                break
            for oid, val in varbinds:
                if val.kind == "endofmibview":
                    stop = STOP_END  # carries the OID asked for: no repeat
                    break
                text = _oid_str(oid)
                if text in page_seen or text in seen:
                    # the OID asked for, or one read before: a repeat or a
                    # loop of the switch, never progress (checked before the
                    # column test, so a loop on the column itself is caught)
                    stop = STOP_NOT_ADVANCING
                    break
                size = len(_FDB_PORT_BASE)
                if len(oid) <= size or oid[:size] != _FDB_PORT_BASE:
                    stop = STOP_END  # left the column: in any order
                    break
                read.append((oid, val))
                read_oids.append(text)
                page_seen.add(text)
                current = oid
        rows: list[tuple[str, int, SnmpValue]] = []
        for oid, val in read:
            parsed = _fdb_index(oid[len(_FDB_PORT_BASE) :])
            if parsed is not None:
                rows.append((parsed[0], parsed[1], val))
        page = SnmpFdbPage(
            rows=tuple(rows),
            next_cursor=read_oids[-1] if read_oids else None,
            done=stop == STOP_END,
            stop=stop,
            dropped=len(read) - len(rows),
            requests=budget.requests,
            varbinds=budget.used,
            duration=time.monotonic() - started,
            read_oids=tuple(read_oids),
        )
        _LOGGER.debug(
            "SNMP %s: MAC table page, %d rows, %d dropped, stop=%s, %d requests, "
            "%.3f s",
            self._target,
            len(rows),
            page.dropped,
            stop,
            page.requests,
            page.duration,
        )
        return page

    # -- internals -----------------------------------------------------------

    async def _async_octet_fallback(
        self,
        if_table: dict[str, dict[int, SnmpValue]],
        if_x_table: dict[str, dict[int, SnmpValue]],
        budget: _Budget,
    ) -> dict[int, int]:
        """64-bit octets where present, else GET the 32-bit pair per interface."""
        hc_in = if_x_table.get("ifHCInOctets", {})
        hc_out = if_x_table.get("ifHCOutOctets", {})
        widths: dict[int, int] = {}
        missing: list[int] = []
        for index in sorted(if_table.get("ifOperStatus", {})):
            if index in hc_in and index in hc_out:
                widths[index] = 64
            else:
                hc_in.pop(index, None)
                hc_out.pop(index, None)
                missing.append(index)
        if not missing:
            return widths
        oct_in: dict[int, SnmpValue] = if_table.setdefault("ifInOctets", {})
        oct_out: dict[int, SnmpValue] = if_table.setdefault("ifOutOctets", {})
        per_get = MAX_VARBINDS_PER_REQUEST // 2
        for start in range(0, len(missing), per_get):
            chunk = missing[start : start + per_get]
            if budget.remaining < 2 * len(chunk):
                budget.truncated = True
                break
            oids: list[str] = []
            for index in chunk:
                oids.append(f"{IF_TABLE_COLUMNS['ifInOctets']}.{index}")
                oids.append(f"{IF_TABLE_COLUMNS['ifOutOctets']}.{index}")
            got = await self._async_get(oids, True, budget)
            for index, in_oid, out_oid in zip(
                chunk, oids[::2], oids[1::2], strict=True
            ):
                if in_oid in got and out_oid in got:
                    oct_in[index] = got[in_oid]
                    oct_out[index] = got[out_oid]
                    widths[index] = 32
        return widths

    async def _async_probe_hc(self, budget: _Budget) -> bool:
        probe = await self._async_walk_columns(
            [_parse_oid(IF_X_TABLE_COLUMNS["ifHCInOctets"])], 1, budget, probe=True
        )
        rows = probe[0].rows
        self._has_hc = bool(rows) and rows[0][1].kind == "counter64"
        return self._has_hc

    async def _async_get(
        self, oids: Sequence[str], allow_missing: bool, budget: _Budget
    ) -> dict[str, SnmpValue]:
        if isinstance(oids, str) or not 1 <= len(oids) <= MAX_VARBINDS_PER_REQUEST:
            raise ValueError("give 1 to 32 OIDs")
        parsed = [_parse_oid(oid) for oid in oids]
        varbinds = await self._async_request("get", parsed, 0, budget)
        if [oid for oid, _ in varbinds] != parsed:
            raise SnmpResponseError(f"{self._target}: reply OIDs do not match")
        out: dict[str, SnmpValue] = {}
        missing: list[str] = []
        for oid, val in varbinds:
            if val.kind in _MISSING_KINDS:
                missing.append(_oid_str(oid))
            else:
                out[_oid_str(oid)] = val
        if missing and not allow_missing:
            raise SnmpNoSuchObject(
                f"{self._target}: no such object: {', '.join(missing)}",
                tuple(missing),
            )
        return out

    async def _async_walk_columns(
        self,
        bases: list[tuple[int, ...]],
        max_rows: int,
        budget: _Budget,
        *,
        probe: bool = False,
    ) -> list[_Column]:
        """Walk several columns side by side with GETBULK.

        A walk asks for one row more than it keeps, so it can tell "exactly
        ``max_rows`` rows" (``stop == "end"``) from "cut off" (``"row_cap"``).
        A ``probe`` only wants to know whether a first row exists and asks for
        no spare row. Every column ends with a ``stop`` reason.
        """
        spare = 0 if probe else 1
        columns = [_Column(base, base) for base in bases]
        while True:
            active = [col for col in columns if col.stop is None]
            if not active:
                return columns
            active = active[:MAX_VARBINDS_PER_REQUEST]
            n = len(active)
            need = max_rows - min(len(col.rows) for col in active) + spare
            reps = min(budget.max_reps // n, need, budget.remaining // n)
            if reps < 1:
                for col in columns:
                    if col.stop is None:
                        col.stop = STOP_BUDGET
                budget.truncated = True
                return columns
            varbinds = await self._async_bulk(
                [col.cursor for col in active], reps, budget
            )
            advanced = False
            for i, (oid, val) in enumerate(varbinds):
                col = active[i % n]
                if col.stop is not None:
                    continue
                if val.kind == "endofmibview":
                    col.stop = STOP_END
                elif oid <= col.cursor:
                    _LOGGER.debug(
                        "SNMP %s: walk of %s did not advance, stopped",
                        self._target,
                        _oid_str(col.base),
                    )
                    col.stop = STOP_NOT_ADVANCING
                elif len(oid) <= len(col.base) or oid[: len(col.base)] != col.base:
                    col.stop = STOP_END
                elif len(col.rows) >= max_rows:
                    col.stop = STOP_ROW_CAP  # a row beyond the cap exists
                else:
                    col.rows.append((oid, val))
                    col.cursor = oid
                    advanced = True
                    if probe and len(col.rows) >= max_rows:
                        col.stop = STOP_END  # the probe has its answer
            if not advanced:
                # No column got a new row: an agent that keeps answering
                # without progress would loop forever otherwise.
                for col in active:
                    if col.stop is None:
                        col.stop = STOP_NOT_ADVANCING
            if any(col.stop not in (None, STOP_END) for col in active):
                budget.truncated = budget.truncated or not probe

    async def _async_bulk(
        self, oids: list[tuple[int, ...]], reps: int, budget: _Budget
    ) -> list[tuple[tuple[int, ...], SnmpValue]]:
        """GETBULK; on tooBig halve max-repetitions and keep the lower value."""
        n = len(oids)
        while True:
            try:
                return await self._async_request("getbulk", oids, reps, budget)
            except _TooBig:
                pass
            if reps <= 1:
                raise SnmpResponseError(
                    f"{self._target}: reply too big even for one row"
                )
            reps //= 2
            budget.max_reps = max(1, min(budget.max_reps, reps * n))

    async def _async_request(
        self,
        kind: str,
        oids: list[tuple[int, ...]],
        reps: int,
        budget: _Budget,
    ) -> list[tuple[tuple[int, ...], SnmpValue]]:
        """Send one request and wait for its valid answer (with retries)."""
        request_id = secrets.randbelow(2**31 - 1) + 1
        data = self._encode_or_fail(kind, request_id, oids, reps)
        expected = len(oids) * reps if kind == "getbulk" else len(oids)
        async with self._lock:
            if budget.pause > 0:
                # Private polls: a gap before every request, also after the
                # last request of another poll (the lock keeps the order).
                await asyncio.sleep(budget.pause)
            budget.requests += 1
            varbinds = await self._async_exchange(kind, request_id, data, expected)
        budget.used += len(varbinds)
        if kind == "get" and len(varbinds) != len(oids):
            raise SnmpResponseError(f"{self._target}: wrong number of varbinds")
        return varbinds

    def _encode_or_fail(
        self, kind: str, request_id: int, oids: list[tuple[int, ...]], reps: int
    ) -> bytes:
        data: bytes | None
        try:
            data = self._encode(kind, request_id, oids, reps)
        except Exception:  # noqa: BLE001 - library text may quote the community
            data = None
        if data is None:  # raised outside the except block: nothing chained
            raise SnmpError(f"{self._target}: cannot encode request")
        return data

    def _encode(
        self, kind: str, request_id: int, oids: list[tuple[int, ...]], reps: int
    ) -> bytes:
        if kind not in _ENCODABLE_PDUS:
            # Read-only client: a SET (or anything else) cannot be encoded.
            raise ValueError("only GET and GETBULK can be encoded")
        if kind == "get":
            pdu = v2c.GetRequestPDU()
            v2c.apiPDU.set_defaults(pdu)
        else:
            pdu = v2c.GetBulkRequestPDU()
            v2c.apiBulkPDU.set_defaults(pdu)
            v2c.apiBulkPDU.set_non_repeaters(pdu, 0)
            v2c.apiBulkPDU.set_max_repetitions(pdu, reps)
        v2c.apiPDU.set_request_id(pdu, request_id)
        v2c.apiPDU.set_varbinds(
            pdu, [(v2c.ObjectIdentifier(oid), v2c.null) for oid in oids]
        )
        msg = v2c.Message()
        v2c.apiMessage.set_defaults(msg)
        v2c.apiMessage.set_community(msg, self.__secret.value)
        v2c.apiMessage.set_pdu(msg, pdu)
        return bytes(_ber_encoder.encode(msg))

    async def _async_address(self) -> tuple[int, tuple[str, int]]:
        """(family, (ip, port)), resolved once; IPv4 preferred."""
        if self._address is not None:
            return self._address
        try:
            literal = ipaddress.ip_address(self._host)
        except ValueError:
            literal = None
        if literal is not None:
            family = socket.AF_INET6 if literal.version == 6 else socket.AF_INET
            self._address = (family, (self._host, self._port))
            return self._address
        infos: list[Any] = []
        try:
            async with asyncio.timeout(self._timeout):
                infos = await asyncio.get_running_loop().getaddrinfo(
                    self._host,
                    self._port,
                    type=socket.SOCK_DGRAM,
                    proto=socket.IPPROTO_UDP,
                )
        except (OSError, TimeoutError):
            infos = []
        pick = next((i for i in infos if i[0] == socket.AF_INET), None) or next(
            (i for i in infos if i[0] == socket.AF_INET6), None
        )
        if pick is None:
            raise SnmpTimeoutError(f"{self._target}: cannot resolve host")
        self._address = (pick[0], (str(pick[4][0]), int(pick[4][1])))
        return self._address

    async def _async_exchange(
        self, kind: str, request_id: int, data: bytes, expected: int
    ) -> list[tuple[tuple[int, ...], SnmpValue]]:
        family, address = await self._async_address()
        loop = asyncio.get_running_loop()
        endpoint: tuple[Any, _ReplyProtocol] | None
        try:
            endpoint = await loop.create_datagram_endpoint(
                _ReplyProtocol, remote_addr=address, family=family
            )
        except OSError:
            endpoint = None
        if endpoint is None:
            raise SnmpTimeoutError(f"{self._target}: cannot open a socket to it")
        transport, proto = endpoint
        ignored = 0
        unreachable = False
        try:
            attempts = self._retries + 1
            for attempt in range(attempts):
                try:
                    transport.sendto(data)
                except OSError:
                    unreachable = True
                    break
                try:
                    async with asyncio.timeout(self._timeout):
                        while not proto.failed:
                            raw, _addr = await proto.queue.get()
                            if raw is None:
                                break
                            # No source check needed here: the socket is
                            # connected, the kernel delivers only datagrams
                            # from the switch's address and port.
                            reply = self._check_reply(raw, kind, request_id, expected)
                            if reply is None:
                                ignored += 1
                                continue
                            _LOGGER.debug(
                                "SNMP %s: %s answered, %d varbinds",
                                self._target,
                                kind,
                                len(reply),
                            )
                            return reply
                except TimeoutError:
                    _LOGGER.debug(
                        "SNMP %s: %s attempt %d/%d without answer",
                        self._target,
                        kind,
                        attempt + 1,
                        attempts,
                    )
                if proto.failed:
                    unreachable = True
                    break
        finally:
            transport.close()
        if unreachable:
            raise SnmpTimeoutError(f"{self._target}: no answer (port unreachable)")
        raise SnmpTimeoutError(
            f"{self._target}: no answer after {attempts} attempt(s), "
            f"{ignored} datagram(s) ignored"
        )

    def _check_reply(
        self, raw: bytes, kind: str, request_id: int, expected: int
    ) -> list[tuple[tuple[int, ...], SnmpValue]] | None:
        """Validate one datagram. None = not the reply in flight, ignore it."""
        if len(raw) > MAX_REPLY_BYTES:
            _LOGGER.debug("SNMP %s: oversized datagram ignored", self._target)
            return None
        limit = min(expected, MAX_VARBINDS_PER_REQUEST)
        peek = _peek(raw, limit)
        if peek is None:
            _LOGGER.debug("SNMP %s: malformed datagram ignored", self._target)
            return None
        if (
            peek.version != 1
            or peek.pdu_tag != _RESPONSE_PDU_TAG
            or peek.request_id != request_id
            or not hmac.compare_digest(peek.community, self.__secret.value)
        ):
            _LOGGER.debug("SNMP %s: datagram for another request ignored", self._target)
            return None
        # From here on the datagram is our reply: broken content is an error.
        if peek.varbinds > limit:
            raise SnmpResponseError(f"{self._target}: too many varbinds")
        problem: str | None = None
        status = index = 0
        varbinds: list[tuple[tuple[int, ...], SnmpValue]] = []
        try:
            msg, rest = _ber_decoder.decode(raw, asn1Spec=v2c.Message())
            pdu = v2c.apiMessage.get_pdu(msg)
            status = int(v2c.apiPDU.get_error_status(pdu))
            index = int(v2c.apiPDU.get_error_index(pdu))
            if rest:
                problem = "trailing bytes"
            for oid, val in v2c.apiPDU.get_varbinds(pdu):
                sub = tuple(int(x) for x in oid)
                value = _convert_value(val)
                if not 1 <= len(sub) <= MAX_OID_LENGTH or value is None:
                    problem = "unacceptable varbind"
                    break
                varbinds.append((sub, value))
        except Exception:  # noqa: BLE001 - untrusted bytes, any failure
            problem = "malformed reply"
        if problem is not None:  # raised outside the except block
            raise SnmpResponseError(f"{self._target}: {problem}")
        if len(varbinds) > limit:
            raise SnmpResponseError(f"{self._target}: too many varbinds")
        if status:
            name = _ERROR_NAMES.get(status, "error")
            if status == 1 and kind == "getbulk":
                raise _TooBig(f"{self._target}: tooBig")
            raise SnmpResponseError(
                f"{self._target}: switch reported {name} ({min(status, 99)}) "
                f"at index {max(0, min(index, 999))}"
            )
        return varbinds


def _rows_by_index(col: _Column) -> dict[int, SnmpValue]:
    rows: dict[int, SnmpValue] = {}
    for oid, val in col.rows:
        suffix = oid[len(col.base) :]
        if len(suffix) == 1 and 1 <= suffix[0] <= 2**31 - 1:
            rows[suffix[0]] = val
    return rows


def _fdb_index(suffix: tuple[int, ...]) -> tuple[str, int] | None:
    """(mac, vlan) of a 7-part MAC table index, else None."""
    if len(suffix) != FDB_INDEX_PARTS:
        return None
    octets, vlan = suffix[:6], suffix[6]
    if any(o > 255 for o in octets) or not 1 <= vlan <= 4094:
        return None
    return ":".join(f"{o:02x}" for o in octets), vlan


def _widths(
    if_table: dict[str, dict[int, SnmpValue]], names: tuple[str, str], width: int
) -> dict[int, int]:
    first, second = (if_table.get(name, {}) for name in names)
    return {index: width for index in sorted(first) if index in second}


def _text(value: SnmpValue | None) -> str:
    return value.text() if value is not None else ""
