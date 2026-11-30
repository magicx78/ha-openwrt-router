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
  touches the disk after import, so there is no executor job at all; the
  module imports pysnmp at import time, which Home Assistant runs in its
  executor (``tests/test_snmp_api.py::test_engine_built_in_executor``).
* Transport: one asyncio datagram endpoint per request, CONNECTED to the
  switch (``remote_addr``). The kernel drops datagrams from other sources;
  the protocol checks the source again. A late reply to a timed-out request
  reaches a closed socket.
* Requests run strictly one after another per client (``asyncio.Lock``).
* Hard caps: at most ``MAX_ROWS_PER_TABLE`` rows per column/walk,
  ``MAX_VARBINDS_PER_POLL`` varbinds received per poll, and
  ``MAX_VARBINDS_PER_REQUEST`` varbinds asked for per GETBULK. A walk stops
  when it leaves its base OID, reaches endOfMibView or does not advance.
* Numeric OIDs only, no MIB lookup.
* Every byte from the network is untrusted. Anything wrong in a reply from
  the switch's address raises ``SnmpResponseError``; replies with a wrong
  request-id, community or source are ignored (so they end in
  ``SnmpTimeoutError`` if nothing valid follows).
* The community never appears in a log line, an exception text or a repr.
  Library exceptions are not chained (``from None``), because pyasn1 error
  texts can quote the raw message, which contains the community.
"""

from __future__ import annotations

import asyncio
import hmac
import logging
import secrets
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from pyasn1.codec.ber import decoder as _ber_decoder
from pyasn1.codec.ber import encoder as _ber_encoder
from pysnmp.proto import rfc1905
from pysnmp.proto.api import v2c

_LOGGER = logging.getLogger(__name__)

# --- limits -----------------------------------------------------------------

MAX_ROWS_PER_TABLE: Final = 64
MAX_VARBINDS_PER_POLL: Final = 256
MAX_VARBINDS_PER_REQUEST: Final = 32
MAX_REPLY_BYTES: Final = 16_384
MAX_OCTETS: Final = 1_024
MAX_OID_LENGTH: Final = 128
MAX_COMMUNITY_BYTES: Final = 255
_MAX_SUBID: Final = 2**32 - 1
_QUEUE_SIZE: Final = 16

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
    "ifHCInOctets": "1.3.6.1.2.1.31.1.1.1.6",
    "ifHCOutOctets": "1.3.6.1.2.1.31.1.1.1.10",
    "ifHighSpeed": "1.3.6.1.2.1.31.1.1.1.15",
    "ifAlias": "1.3.6.1.2.1.31.1.1.1.18",
}

# Static poll (every ~10 min): names, types, speeds, MACs.
STATIC_IF_COLUMNS: Final = ("ifDescr", "ifType", "ifSpeed", "ifPhysAddress")
STATIC_IF_X_COLUMNS: Final = ("ifName", "ifHighSpeed", "ifAlias")
# Counter poll (every ~30 s): state and counters.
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

# --- errors -------------------------------------------------------------------


class SnmpError(Exception):
    """Base class of every error raised by this module."""


class SnmpTimeoutError(SnmpError):
    """No valid answer: switch down, SNMP off, or wrong community.

    SNMP v2c agents drop requests with a wrong community silently, so these
    three causes cannot be told apart.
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
    rows is an empty dict. ``truncated`` is True when a cap stopped the poll
    (rows or varbinds), so some rows may be missing.
    """

    static: bool
    system: dict[str, SnmpValue]
    if_number: SnmpValue | None
    if_table: dict[str, dict[int, SnmpValue]]
    if_x_table: dict[str, dict[int, SnmpValue]]
    bridge_address: SnmpValue | None
    has_hc_counters: bool | None
    varbinds: int
    requests: int
    truncated: bool
    duration: float


@dataclass(slots=True)
class _Budget:
    limit: int = MAX_VARBINDS_PER_POLL
    used: int = 0
    requests: int = 0
    truncated: bool = False

    @property
    def remaining(self) -> int:
        return max(0, self.limit - self.used)


@dataclass(slots=True)
class _Column:
    base: tuple[int, ...]
    cursor: tuple[int, ...]
    rows: list[tuple[tuple[int, ...], SnmpValue]] = field(default_factory=list)
    done: bool = False


# --- helpers --------------------------------------------------------------------


def _parse_oid(oid: str) -> tuple[int, ...]:
    """Parse a numeric dotted OID; raise ValueError for anything else."""
    if not isinstance(oid, str):
        raise TypeError("OID must be a string")
    parts = oid.split(".")
    if not 2 <= len(parts) <= MAX_OID_LENGTH:
        raise ValueError("OID has a bad length")
    out: list[int] = []
    for part in parts:
        if not part.isdigit() or not part.isascii():
            raise ValueError("OID must be numeric")
        sub = int(part)
        if sub > _MAX_SUBID:
            raise ValueError("OID sub-identifier out of range")
        out.append(sub)
    if out[0] > 2:
        raise ValueError("OID must start with 0, 1 or 2")
    return tuple(out)


def _oid_str(oid: tuple[int, ...]) -> str:
    return ".".join(str(sub) for sub in oid)


def _convert_value(val: Any) -> SnmpValue:
    """Turn a decoded pyasn1 value into an SnmpValue (raises on anything odd)."""
    kind = _KIND_BY_TAG.get(val.tagSet)
    if kind is None:
        raise SnmpResponseError("unsupported value type")
    if kind in _INT_KINDS:
        return SnmpValue(kind, int(val))
    if kind in ("octets", "opaque"):
        raw = bytes(val.asOctets())
        if len(raw) > MAX_OCTETS:
            raise SnmpResponseError("value too long")
        return SnmpValue(kind, raw)
    if kind == "ipaddress":
        raw = bytes(val.asOctets())
        if len(raw) != 4:
            raise SnmpResponseError("bad IpAddress")
        return SnmpValue(kind, ".".join(str(b) for b in raw))
    if kind == "oid":
        sub = tuple(int(x) for x in val)
        if not 1 <= len(sub) <= MAX_OID_LENGTH:
            raise SnmpResponseError("bad OID value")
        return SnmpValue(kind, _oid_str(sub))
    return SnmpValue(kind, None)


class _Secret:
    """Holds the community; its repr never shows the value."""

    __slots__ = ("value",)

    def __init__(self, value: bytes) -> None:
        self.value = value

    def __repr__(self) -> str:
        return "<hidden>"

    __str__ = __repr__


class _ReplyProtocol(asyncio.DatagramProtocol):
    """Collects datagrams from the connected peer into a small queue."""

    def __init__(self) -> None:
        self.queue: asyncio.Queue[tuple[bytes, Any]] = asyncio.Queue(_QUEUE_SIZE)

    def datagram_received(self, data: bytes, addr: Any) -> None:
        try:
            self.queue.put_nowait((data, addr))
        except asyncio.QueueFull:
            pass  # flooding: drop

    def error_received(self, exc: Exception) -> None:
        # e.g. ICMP port unreachable on a connected socket: same as no answer.
        _LOGGER.debug("SNMP socket error: %s", type(exc).__name__)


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
        self._host = host
        self._port = port
        self._target = f"{host}:{port}"
        self.__secret = _Secret(secret)  # never logged or shown
        self._timeout = float(timeout)
        self._retries = retries
        self._lock = asyncio.Lock()
        self._has_hc: bool | None = None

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
    ) -> list[VarBind]:
        """Walk the subtree below ``base_oid`` with GETBULK.

        At most ``min(max_rows, MAX_ROWS_PER_TABLE)`` rows. Stops when the
        walk leaves the subtree, reaches endOfMibView or does not advance.
        """
        base = _parse_oid(base_oid)
        rows = max(1, min(int(max_rows), MAX_ROWS_PER_TABLE))
        result = await self._async_walk_columns([base], rows, _Budget())
        return [(_oid_str(oid), val) for oid, val in result[0].rows]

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
        info = SnmpDeviceInfo(
            sys_descr=_text(values.get(SYSTEM_OIDS["sysDescr"])),
            sys_object_id=str(oid_val.value)
            if oid_val is not None and oid_val.kind == "oid"
            else None,
            sys_name=_text(values.get(SYSTEM_OIDS["sysName"])),
            sys_uptime=int(uptime.value)  # type: ignore[arg-type]
            if uptime is not None and uptime.kind == "timeticks"
            else None,
            if_number=int(if_number.value)  # type: ignore[arg-type]
            if if_number is not None
            and if_number.kind == "integer"
            and 0 <= int(if_number.value) <= 100_000  # type: ignore[arg-type]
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
        """One poll, at most ``MAX_VARBINDS_PER_POLL`` varbinds received.

        ``static=False`` (every ~30 s): sysUpTime, admin/oper state, error and
        discard counters, octet counters (64-bit when the switch has them,
        detected once and remembered). ``static=True`` (every ~10 min): system
        group, ifNumber, dot1dBaseBridgeAddress, ifDescr/ifType/ifSpeed/
        ifPhysAddress, ifName/ifHighSpeed/ifAlias.
        """
        started = time.monotonic()
        budget = _Budget()
        if static:
            scalars = [*SYSTEM_OIDS.values(), IF_NUMBER_OID]
            scalars.append(DOT1D_BASE_BRIDGE_ADDRESS_OID)
            if_cols: tuple[str, ...] = STATIC_IF_COLUMNS
            ifx_cols: tuple[str, ...] = STATIC_IF_X_COLUMNS
        else:
            scalars = [SYSTEM_OIDS["sysUpTime"]]
            if_cols = COUNTER_IF_COLUMNS
            ifx_cols = ()

        values = await self._async_get(scalars, True, budget)
        has_hc = self._has_hc
        if not static:
            if has_hc is None:
                has_hc = await self._async_probe_hc(budget)
            if has_hc:
                ifx_cols = OCTETS_64
            else:
                if_cols = (*if_cols, *OCTETS_32)

        names = [*if_cols, *ifx_cols]
        bases = [
            _parse_oid(IF_TABLE_COLUMNS.get(name) or IF_X_TABLE_COLUMNS[name])
            for name in names
        ]
        columns = await self._async_walk_columns(bases, MAX_ROWS_PER_TABLE, budget)
        if_table: dict[str, dict[int, SnmpValue]] = {}
        if_x_table: dict[str, dict[int, SnmpValue]] = {}
        for name, col in zip(names, columns, strict=True):
            rows: dict[int, SnmpValue] = {}
            for oid, val in col.rows:
                suffix = oid[len(col.base) :]
                if len(suffix) == 1 and 1 <= suffix[0] <= 2**31 - 1:
                    rows[suffix[0]] = val
            if name in IF_TABLE_COLUMNS:
                if_table[name] = rows
            else:
                if_x_table[name] = rows
        if static and not any(if_x_table.values()):
            if_x_table = {}
        if not static and not has_hc:
            if_x_table = {}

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
            varbinds=budget.used,
            requests=budget.requests,
            truncated=budget.truncated,
            duration=time.monotonic() - started,
        )
        _LOGGER.debug(
            "SNMP %s: %s poll, %d requests, %d varbinds, truncated=%s, %.3f s",
            self._target,
            "static" if static else "counter",
            result.requests,
            result.varbinds,
            result.truncated,
            result.duration,
        )
        return result

    # -- internals -----------------------------------------------------------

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
        ``max_rows`` rows" from "cut off" (``budget.truncated``). A ``probe``
        only wants to know whether a first row exists and asks for no spare.
        """
        spare = 0 if probe else 1
        columns = [_Column(base, base) for base in bases]
        while True:
            active = [col for col in columns if not col.done]
            if not active:
                return columns
            active = active[:MAX_VARBINDS_PER_REQUEST]
            n = len(active)
            need = max_rows - min(len(col.rows) for col in active) + spare
            reps = min(MAX_VARBINDS_PER_REQUEST // n, need, budget.remaining // n)
            if reps < 1:
                budget.truncated = True
                return columns
            varbinds = await self._async_bulk(
                [col.cursor for col in active], reps, budget
            )
            advanced = False
            for i, (oid, val) in enumerate(varbinds):
                col = active[i % n]
                if col.done:
                    continue
                if (
                    val.kind == "endofmibview"
                    or len(oid) <= len(col.base)
                    or oid[: len(col.base)] != col.base
                ):
                    col.done = True
                elif oid <= col.cursor:
                    _LOGGER.debug(
                        "SNMP %s: walk of %s did not advance, stopped",
                        self._target,
                        _oid_str(col.base),
                    )
                    col.done = True
                elif len(col.rows) >= max_rows:
                    col.done = True  # a row beyond the cap exists
                    budget.truncated = True
                else:
                    col.rows.append((oid, val))
                    col.cursor = oid
                    advanced = True
                    if probe and len(col.rows) >= max_rows:
                        col.done = True
            if not advanced:
                for col in active:
                    col.done = True

    async def _async_bulk(
        self, oids: list[tuple[int, ...]], reps: int, budget: _Budget
    ) -> list[tuple[tuple[int, ...], SnmpValue]]:
        while True:
            try:
                return await self._async_request("getbulk", oids, reps, budget)
            except _TooBig:
                if reps <= 1:
                    raise SnmpResponseError(
                        f"{self._target}: reply too big even for one row"
                    ) from None
                reps //= 2

    async def _async_request(
        self,
        kind: str,
        oids: list[tuple[int, ...]],
        reps: int,
        budget: _Budget,
    ) -> list[tuple[tuple[int, ...], SnmpValue]]:
        """Send one request and wait for its valid answer (with retries)."""
        request_id = secrets.randbelow(2**31 - 1) + 1
        data = self._encode(kind, request_id, oids, reps)
        expected = len(oids) * reps if kind == "getbulk" else len(oids)
        async with self._lock:
            budget.requests += 1
            varbinds = await self._async_exchange(kind, request_id, data, expected)
        budget.used += len(varbinds)
        if kind == "get" and len(varbinds) != len(oids):
            raise SnmpResponseError(f"{self._target}: wrong number of varbinds")
        return varbinds

    def _encode(
        self, kind: str, request_id: int, oids: list[tuple[int, ...]], reps: int
    ) -> bytes:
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

    async def _async_exchange(
        self, kind: str, request_id: int, data: bytes, expected: int
    ) -> list[tuple[tuple[int, ...], SnmpValue]]:
        loop = asyncio.get_running_loop()
        try:
            transport, proto = await loop.create_datagram_endpoint(
                _ReplyProtocol, remote_addr=(self._host, self._port)
            )
        except OSError as exc:
            raise SnmpTimeoutError(
                f"{self._target}: cannot reach ({type(exc).__name__})"
            ) from None
        try:
            peer = transport.get_extra_info("peername")
            attempts = self._retries + 1
            for attempt in range(attempts):
                try:
                    transport.sendto(data)
                except OSError:
                    continue
                try:
                    async with asyncio.timeout(self._timeout):
                        while True:
                            raw, addr = await proto.queue.get()
                            reply = self._check_reply(
                                raw, addr, peer, kind, request_id, expected
                            )
                            if reply is not None:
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
            raise SnmpTimeoutError(
                f"{self._target}: no answer after {attempts} attempt(s)"
            )
        finally:
            transport.close()

    def _check_reply(
        self,
        raw: bytes,
        addr: Any,
        peer: Any,
        kind: str,
        request_id: int,
        expected: int,
    ) -> list[tuple[tuple[int, ...], SnmpValue]] | None:
        """Validate one datagram. None = not ours, ignore it."""
        if peer is not None and (
            not isinstance(addr, tuple) or tuple(addr[:2]) != tuple(peer[:2])
        ):
            _LOGGER.debug("SNMP %s: datagram from another source ignored", self._target)
            return None
        if len(raw) > MAX_REPLY_BYTES:
            raise SnmpResponseError(f"{self._target}: reply too large")
        try:
            msg, rest = _ber_decoder.decode(raw, asn1Spec=v2c.Message())
            if rest:
                raise ValueError
            version = int(msg["version"])
            community = bytes(v2c.apiMessage.get_community(msg))
            pdu = v2c.apiMessage.get_pdu(msg)
            is_response = pdu.tagSet == v2c.ResponsePDU.tagSet
            reply_id = int(v2c.apiPDU.get_request_id(pdu)) if is_response else None
        except Exception:  # noqa: BLE001 - untrusted bytes, any failure
            raise SnmpResponseError(f"{self._target}: malformed reply") from None
        if version != 1 or not hmac.compare_digest(community, self.__secret.value):
            _LOGGER.debug("SNMP %s: reply with another version/community", self._target)
            return None
        if not is_response or reply_id != request_id:
            _LOGGER.debug("SNMP %s: reply for another request ignored", self._target)
            return None
        try:
            status = int(v2c.apiPDU.get_error_status(pdu))
            index = int(v2c.apiPDU.get_error_index(pdu))
            raw_varbinds = list(v2c.apiPDU.get_varbinds(pdu))
            if len(raw_varbinds) > min(expected, MAX_VARBINDS_PER_REQUEST):
                raise SnmpResponseError(f"{self._target}: too many varbinds")
            varbinds: list[tuple[tuple[int, ...], SnmpValue]] = []
            for oid, val in raw_varbinds:
                sub = tuple(int(x) for x in oid)
                if not 1 <= len(sub) <= MAX_OID_LENGTH:
                    raise SnmpResponseError(f"{self._target}: bad OID in reply")
                varbinds.append((sub, _convert_value(val)))
        except SnmpResponseError as exc:
            text = str(exc)
            if not text.startswith(self._target):
                text = f"{self._target}: {text}"
            raise SnmpResponseError(text) from None
        except Exception:  # noqa: BLE001 - untrusted bytes, any failure
            raise SnmpResponseError(f"{self._target}: malformed varbinds") from None
        if status:
            name = _ERROR_NAMES.get(status, "error")
            if status == 1 and kind == "getbulk":
                raise _TooBig(f"{self._target}: tooBig")
            raise SnmpResponseError(
                f"{self._target}: switch reported {name} ({min(status, 99)}) "
                f"at index {max(0, min(index, 999))}"
            )
        return varbinds


def _text(value: SnmpValue | None) -> str:
    return value.text() if value is not None else ""
