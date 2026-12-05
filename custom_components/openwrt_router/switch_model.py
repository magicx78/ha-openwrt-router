"""Port model of the managed SNMP switch (pure: no Home Assistant, no network).

``SwitchModel`` takes the raw poll results of ``snmp_api.SnmpSwitchClient``
(``SnmpPollResult``) and keeps the little state needed between polls. Its
``snapshot()`` is the switch snapshot of contract section 7.3 in
``docs/plans/2026-11-30-managed-switch.md``: a plain JSON-able dict.

Truth or unknown
----------------
Unknown is always ``None``, never ``0`` and never ``""``. Every value from
the switch is untrusted: a wrong kind, a missing column, a row for an
unknown ifIndex or an absurd number gives ``None`` and never raises. The
model reads the poll result by duck typing (``kind``/``value`` of each
value), so it needs no import of ``snmp_api``.

Times are injected by the caller: ``mono`` is a monotonic clock in seconds
(the coordinator passes ``time.monotonic()`` taken right after the poll),
``wall`` an aware datetime used only for the ISO time stamps. The model never
reads a clock itself.

Rates (``rx_bps`` / ``tx_bps``, bit/s) come from two consecutive successful
counter polls, A (earlier) and B (now), per port and direction:

1. A exists, and ``elapsed = mono_B - mono_A`` is finite, > 0 and at most
   ``MAX_RATE_WINDOW_S`` (900 s; a longer average is not "the rate").
2. ``sysUpTime`` is known in A and B, did not go backwards, and its advance
   matches ``elapsed`` within ``max(5 s, 10 %)``. sysUpTime wraps at 2**32
   hundredths (~497 days): going "backwards" is no restart when the advance
   modulo 2**32 matches ``elapsed``. Otherwise the switch
   rebooted (or its clock is not trustworthy): every rate of B is ``None``
   and ``CounterOutcome.reboot`` is True when it is a reboot (uptime went
   backwards or jumped). Missing uptime gives ``None`` rates but no reboot.
3. The port's octet width (``octet_width``) is the same in A and B, and both
   values are of the counter kind of that width (Counter64 for 64, Counter32
   for 32) and inside its range. A value from a column in
   ``incomplete_columns`` is no value (neither shown nor a baseline).
4. 64-bit: ``delta = B - A``; ``B < A`` gives ``None`` (no wrap within
   2**64 is possible in practice, so going back is a reset).
   32-bit: only when the port's ``oper_state`` is "up" in A AND in B (a link
   change can come with a counter reset), and not for a port whose ifSpeed is
   the sentinel 4294967295 without a usable ifHighSpeed ("too fast for
   32-bit"). Then ``delta = (B - A) mod 2**32``, i.e. at most ONE wrap. That
   is only provable when the port cannot move 2**32 bytes in ``elapsed``:
   ``elapsed * line_bps / 8 < 2**32`` with ``line_bps = max(known speed,
   1 Gbit/s)`` (``MAX_32BIT_GAP_UNKNOWN_SPEED_S`` = 34.359738368 s at
   1 Gbit/s; RFC 2863 requires 64-bit counters above 650 Mbit/s, so a
   conforming interface with only 32-bit counters is not faster).
   LIMIT: counters cleared by hand on an up port between A and B, with B
   below A, read as one wrap; the ceiling of rule 5 catches most of them.
5. ``rate = delta * 8 / elapsed``. Nothing is clamped: a rate above
   1.5 x the known port speed is ``None``; with unknown speed the ceiling is
   1 Gbit/s for 32-bit counters and 1 Tbit/s for 64-bit counters.
6. No rate for a port whose ifIndex was renumbered (its name changed between
   two static polls) until two counter polls after that, and no rate at all
   in a counter poll whose ifOperStatus names another set of interfaces than
   the previous counter poll.
7. In the snapshot every rate is ``None`` while the snapshot is not
   ``complete`` (contract 7.3) or the switch is not ``reachable``.

A failed poll (``mark_unreachable``) keeps the baseline; the next successful
counter poll is judged by the same rules (a 64-bit delta across a missed poll
is a true average; a reboot in the gap is caught by rule 2).

Ports: an interface with ifType in ``PORT_IF_TYPES`` whose
ifConnectorPresent is not false(2). A device without that column (or a row
without a value) is judged by ifType alone. Measured: the TL-SG3424's
"Vlan-interface10" has ifType 6 but ifConnectorPresent 2.

Cut-off static poll: rows that were read are taken as they are; for an
ifIndex beyond the last row read of a cut-off column the previous static
poll's value is kept (a walk is in ifIndex order, so an index after the last
row read was not reached, it did not vanish). The snapshot is then not
``complete`` and ``incomplete`` names the cut-off columns. On the very first
static poll there is nothing to keep: what was read is listed.

ifIndex stability: the first static poll that names a port fixes its identity
(ifName, else ifDescr). A later static poll that shows another name for the
same ifIndex sets ``ports_renumbered`` and lists the index in
``renumbered_if_indexes``; the data stays at its ifIndex and the counter
baseline of that index is dropped. Raising a Repairs issue is package 4's job.

Switch warnings (1.55.0, contract 7.11)
---------------------------------------
Packet rates (``in_bcast_pps`` / ``in_mcast_pps``, packets/s) follow the
rules of the bit rates above, from the same two counter polls. The value
kind must match the poll's ``packet_width``. 32-bit: link up in both polls,
not "too fast for 32-bit", and at most one provable wrap
(``elapsed * max(speed, 1 Gbit/s) / 672 bit < 2**32``). A rate above
1.5 x the line rate in minimal frames (``speed_bps / 672``; unknown speed:
1 Gbit/s) is ``None``. The packet rates of every port feed the storm
detection of ``switch_storm`` (unknown while the snapshot would not be
``complete``); a restart or an unreachable switch makes every storm state
``None``.

The private protection data (``switch_protection``) is only taken for a
switch whose sysObjectID is in ``PRIVATE_PROFILES``. ``apply_private`` takes
one private poll; the coordinator reports failures and suspensions with
``set_private_status``. A failed, suspended or unsupported kind shows
``None`` values. R1 (``no_loop_protection``) comes from the last complete
protection poll.

MAC table (1.57.0, contract 7.12)
---------------------------------
Pages of the private MAC table go to ``apply_fdb_page``; the rounds are
assembled by ``switch_fdb.FdbAssembler`` with the port numbers of the last
static poll (``PORTn`` -> ifIndex). The snapshot's ``fdb`` block holds
counts only; the MAC -> ifIndex table leaves the model only through
``fdb_table(mono)``. ``valid`` in the block is judged against the newest
monotonic time the model was given (the last poll).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Final

from .switch_fdb import FdbAssembler
from .switch_protection import (
    PROFILE_TPLINK_SG3424,
    LoopState,
    ProtectionState,
    loop_detected,
    no_loop_protection,
    parse_loop_state,
    parse_protection,
    port_map,
    port_number,
)
from .switch_storm import BROADCAST, MULTICAST, StormDetector

_LOGGER = logging.getLogger(__name__)

# ethernetCsmacd, gigabitEthernet, fastEther, fastEtherFX
PORT_IF_TYPES: Final = frozenset({6, 117, 62, 69})
CONNECTOR_PRESENT: Final[dict[int, bool]] = {1: True, 2: False}  # TruthValue
OPER_STATES: Final[dict[int, str]] = {
    1: "up",
    2: "down",
    3: "testing",
    4: "unknown",
    5: "dormant",
    6: "not_present",
    7: "lower_layer_down",
}
ADMIN_STATES: Final[dict[int, str]] = {1: "up", 2: "down", 3: "testing"}
# Manufacturer by private enterprise number (sysObjectID 1.3.6.1.4.1.<n>).
# Deliberately tiny and model-free; anything else is None.
MANUFACTURERS: Final[dict[int, str]] = {11863: "TP-Link"}
ENTERPRISES: Final = (1, 3, 6, 1, 4, 1)
# Model by exact sysObjectID. Data, not code: add a line per verified model.
# sysName is NOT the model: the owner can rename the switch.
MODELS: Final[dict[str, str]] = {"1.3.6.1.4.1.11863.1.1.3": "TL-SG3424"}
# Private MIB profile by exact sysObjectID (1.55.0). Only a switch listed here
# is asked for its private objects; the profile names the OID set.
PRIVATE_PROFILES: Final[dict[str, str]] = {
    "1.3.6.1.4.1.11863.1.1.3": PROFILE_TPLINK_SG3424
}
PRIVATE_KIND_NAMES: Final = ("protection", "loop_state")
PRIVATE_STATUSES: Final = frozenset(
    {"pending", "ok", "failed", "unsupported", "suspended", "off"}
)

SPEED_SENTINEL: Final = 4_294_967_295  # ifSpeed "too fast for this column"
COUNTER32_MOD: Final = 2**32
COUNTER64_MOD: Final = 2**64
UNKNOWN_SPEED_BPS: Final = 1_000_000_000
MAX_32BIT_GAP_UNKNOWN_SPEED_S: Final = COUNTER32_MOD * 8 / UNKNOWN_SPEED_BPS
ABSURD_SPEED_FACTOR: Final = 1.5
ABSURD_BPS_UNKNOWN_SPEED: Final = 1e12  # 64-bit, speed unknown
ABSURD_BPS_UNKNOWN_SPEED_32: Final = UNKNOWN_SPEED_BPS  # 32-bit, speed unknown
SYS_UPTIME_MOD: Final = 2**32  # TimeTicks wrap
MAX_RATE_WINDOW_S: Final = 900.0
UPTIME_TOLERANCE_S: Final = 5.0
UPTIME_TOLERANCE_RATIO: Final = 0.1
MAX_TEXT: Final = 255
_MAX_IF_INDEX: Final = 2**31 - 1
_MAX_U32: Final = 2**32 - 1

OCTET_COLUMNS: Final[dict[int, tuple[str, str]]] = {
    64: ("ifHCInOctets", "ifHCOutOctets"),
    32: ("ifInOctets", "ifOutOctets"),
}
_OCTET_KIND: Final[dict[int, str]] = {64: "counter64", 32: "counter32"}
ERROR_COLUMNS: Final[dict[str, str]] = {
    "in_errors": "ifInErrors",
    "out_errors": "ifOutErrors",
    "in_discards": "ifInDiscards",
    "out_discards": "ifOutDiscards",
}
COUNTER_KEYS: Final = (
    "in_octets",
    "out_octets",
    "in_errors",
    "out_errors",
    "in_discards",
    "out_discards",
)
# 1.55.0: in-broadcast / in-multicast packets (``PKTS_64`` / ``PKTS_32``)
PACKET_COLUMNS: Final[dict[int, tuple[str, str]]] = {
    64: ("ifHCInBroadcastPkts", "ifHCInMulticastPkts"),
    32: ("ifInBroadcastPkts", "ifInMulticastPkts"),
}
PACKET_KEYS: Final = ("in_broadcast_pkts", "in_multicast_pkts")
_PACKET_COLUMN_NAMES: Final = frozenset(n for c in PACKET_COLUMNS.values() for n in c)
ALL_COUNTER_KEYS: Final = (*COUNTER_KEYS, *PACKET_KEYS)
MIN_FRAME_BITS: Final = 672  # 64-byte frame + preamble + inter-frame gap


# --- value helpers ------------------------------------------------------------


def _kind(value: Any) -> str | None:
    kind = getattr(value, "kind", None)
    return kind if isinstance(kind, str) else None


def _int(
    value: Any, kinds: frozenset[str] | tuple[str, ...], lo: int, hi: int
) -> int | None:
    """The int of an SNMP value of one of ``kinds`` inside [lo, hi], else None."""
    if _kind(value) not in kinds:
        return None
    raw = getattr(value, "value", None)
    if type(raw) is not int or not lo <= raw <= hi:
        return None
    return raw


def _text(value: Any) -> str | None:
    """Printable text of an OCTET STRING; "" and anything broken are None."""
    if _kind(value) != "octets" or not isinstance(getattr(value, "value", None), bytes):
        return None
    try:
        text = value.text(MAX_TEXT)
    except Exception:  # noqa: BLE001 - untrusted object, never raise
        return None
    if not isinstance(text, str):
        return None
    text = text.strip()
    return text or None


def _mac(value: Any) -> str | None:
    """Exactly 6 raw bytes, not all zero, as "aa:bb:cc:dd:ee:ff"; else None."""
    if _kind(value) != "octets":
        return None
    raw = getattr(value, "value", None)
    if not isinstance(raw, bytes) or len(raw) != 6 or not any(raw):
        return None
    return ":".join(f"{b:02x}" for b in raw)


def _oid(value: Any) -> tuple[str, tuple[int, ...]] | None:
    """A dotted numeric OID as (text, arcs); anything else None."""
    if _kind(value) != "oid":
        return None
    raw = getattr(value, "value", None)
    if not isinstance(raw, str) or not raw or len(raw) > 1400:
        return None
    arcs: list[int] = []
    for part in raw.split("."):
        if not part.isascii() or not part.isdigit() or len(part) > 10:
            return None
        arc = int(part)
        if arc > _MAX_U32:
            return None
        arcs.append(arc)
    return raw, tuple(arcs)


def _speed_mbps(if_speed: Any, high_speed: Any) -> int | None:
    """ifHighSpeed when > 0, else ifSpeed / 1e6 when plausible, else None."""
    kinds = ("gauge32", "integer")
    high = _int(high_speed, kinds, 0, _MAX_U32)
    if high is not None and high > 0:
        return high
    low = _int(if_speed, kinds, 0, _MAX_U32)
    if low is None or low <= 0 or low >= SPEED_SENTINEL:
        return None
    mbps = round(low / 1_000_000)
    return mbps if mbps >= 1 else None


def _too_fast_32(if_speed: Any, high_speed: Any) -> bool:
    """ifSpeed is the sentinel and ifHighSpeed gives no usable speed."""
    kinds = ("gauge32", "integer")
    high = _int(high_speed, kinds, 0, _MAX_U32)
    return _int(if_speed, kinds, 0, _MAX_U32) == SPEED_SENTINEL and not high


def _connector(value: Any) -> bool | None:
    """ifConnectorPresent: true(1) / false(2); anything else unknown."""
    raw = _int(value, ("integer",), 1, 2)
    return CONNECTOR_PRESENT[raw] if raw is not None else None


def _column(table: Any, name: str) -> dict[int, Any]:
    """{ifIndex: value} of one column; bad tables, keys and indexes dropped."""
    if not isinstance(table, Mapping):
        return {}
    col = table.get(name)
    if not isinstance(col, Mapping):
        return {}
    return {
        key: val
        for key, val in col.items()
        if type(key) is int and 1 <= key <= _MAX_IF_INDEX
    }


def _scalar(system: Any, name: str) -> Any:
    return system.get(name) if isinstance(system, Mapping) else None


def _incomplete(result: Any) -> tuple[frozenset[str], bool]:
    """(incomplete column names, truncated). Unreadable means truncated.

    An incomplete packet column does not truncate the poll: it only makes
    the packet rates unknown (its values are dropped like any incomplete
    column's), the bit rates of 1.54.0 stay.
    """
    raw = getattr(result, "incomplete_columns", None)
    truncated = getattr(result, "truncated", True)
    bad = not isinstance(raw, (tuple, list, set, frozenset))
    names = (
        frozenset() if bad else frozenset(c for c in raw if isinstance(c, str) and c)
    )
    if bad or len(names) != len(raw) or truncated is not False:
        return names, True
    return names, bool(names - _PACKET_COLUMN_NAMES)


def _finite(value: Any) -> float | None:
    if type(value) not in (int, float) or not math.isfinite(value):
        return None
    return float(value)


def _iso(wall: Any) -> str | None:
    if not isinstance(wall, datetime):
        return None
    if wall.tzinfo is None:
        wall = wall.replace(tzinfo=UTC)
    return wall.astimezone(UTC).isoformat()


def _is_poll(result: Any) -> bool:
    return all(
        hasattr(result, name) for name in ("system", "if_table", "if_x_table")
    ) and not isinstance(result, (str, bytes, Mapping))


# --- state --------------------------------------------------------------------


@dataclass(slots=True)
class _Interface:
    if_type: int | None
    name: str | None
    descr: str | None
    alias: str | None
    mac: str | None
    speed_mbps: int | None
    too_fast_32: bool = False
    connector: bool | None = None  # ifConnectorPresent; None: not reported

    @property
    def is_port(self) -> bool:
        return self.if_type in PORT_IF_TYPES and self.connector is not False


@dataclass(slots=True)
class _Static:
    polled_at: str | None
    sys_name: str | None
    sys_descr: str | None
    sys_object_id: str | None
    enterprise_id: int | None
    bridge_address: str | None
    interfaces: dict[int, _Interface]
    incomplete: frozenset[str]
    truncated: bool


@dataclass(slots=True)
class _PortCounters:
    admin: str | None
    oper: str | None
    width: int | None
    counters: dict[str, int | None]
    pkt_width: int | None = None


@dataclass(slots=True)
class _Counter:
    polled_at: str | None
    mono: float | None
    uptime_ticks: int | None
    counter_width: int | None
    duration: float | None
    ports: dict[int, _PortCounters]
    oper_indexes: frozenset[int] | None  # None: column incomplete
    incomplete: frozenset[str]
    truncated: bool
    rates: dict[int, tuple[float | None, float | None]] = field(default_factory=dict)
    pps: dict[int, tuple[float | None, float | None]] = field(default_factory=dict)
    elapsed: float | None = None  # window of the rates; None: no rates


@dataclass(frozen=True, slots=True)
class StaticOutcome:
    """What a static poll changed. ``renumbered``: indexes with a new name."""

    renumbered: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class CounterOutcome:
    """What a counter poll found.

    ``reboot``: sysUpTime went backwards or jumped against the clock.
    ``interfaces_changed``: the complete ifOperStatus column names another
    set of interfaces than the previous counter poll's complete column (a
    lasting difference to the static poll's list is not reported again).
    The coordinator answers both with a static poll (see its rate limit).
    ``storm_started``: at least one port's storm state became active (the
    coordinator then reads the loop state early).
    """

    reboot: bool = False
    interfaces_changed: bool = False
    storm_started: bool = False


# --- model ----------------------------------------------------------------------


class SwitchModel:
    """Merges static and counter polls into the contract 7.3 snapshot."""

    def __init__(self, entry_id: str, host: str) -> None:
        self._entry_id = entry_id
        self._host = host
        self._static: _Static | None = None
        self._counter: _Counter | None = None
        self._reachable = False
        self._identity: dict[int, str] = {}  # ifIndex -> first name seen
        self._renumbered: tuple[int, ...] = ()
        self._no_baseline: set[int] = set()  # renumbered since the last counter poll
        self._last_names: dict[int, str] = {}  # ifIndex -> name at the last static
        self._storm = StormDetector()
        self._kinds: dict[str, str] = dict.fromkeys(PRIVATE_KIND_NAMES, "pending")
        self._protection: ProtectionState | None = None
        self._protection_at: str | None = None
        self._r1: bool | None = None  # from the last complete protection poll
        self._loop: LoopState | None = None
        self._loop_at: str | None = None
        self._fdb = FdbAssembler()
        self._now: float | None = None  # newest monotonic time seen

    # -- input -----------------------------------------------------------------

    def apply_static(self, result: Any, *, mono: Any, wall: Any) -> StaticOutcome:
        """Take one successful static poll (``SnmpPollResult``, static=True).

        ``mono`` only advances the model's clock (validity of the MAC table).
        Anything that is not a poll result is ignored.
        """
        self._tick(mono)
        if not _is_poll(result):
            _LOGGER.debug("Switch %s: static poll result unusable, ignored", self._host)
            return StaticOutcome()
        incomplete, truncated = _incomplete(result)
        if_table = getattr(result, "if_table", None)
        if_x_table = getattr(result, "if_x_table", None)
        horizons: dict[str, int | None] = {}

        def col(table: Any, name: str) -> dict[int, Any]:
            rows = _column(table, name)
            # Cut off: rows up to the last one read are real, beyond unknown.
            horizons[name] = max(rows, default=0) if name in incomplete else None
            return rows

        def read(index: int, *names: str) -> bool:
            for name in names:
                horizon = horizons[name]
                if horizon is not None and index > horizon:
                    return False
            return True

        types = col(if_table, "ifType")
        descr = col(if_table, "ifDescr")
        if_speed = col(if_table, "ifSpeed")
        phys = col(if_table, "ifPhysAddress")
        names = col(if_x_table, "ifName")
        high = col(if_x_table, "ifHighSpeed")
        alias = col(if_x_table, "ifAlias")
        connector = col(if_x_table, "ifConnectorPresent")

        previous = self._static.interfaces if self._static is not None else {}
        indexes = set(types) | {i for i in previous if not read(i, "ifType")}
        interfaces: dict[int, _Interface] = {}
        for index in sorted(indexes):
            old = previous.get(index)
            info = _Interface(
                if_type=_int(types.get(index), ("integer",), 1, 2**31 - 1),
                name=_text(names.get(index)),
                descr=_text(descr.get(index)),
                alias=_text(alias.get(index)),
                mac=_mac(phys.get(index)),
                speed_mbps=_speed_mbps(if_speed.get(index), high.get(index)),
                too_fast_32=_too_fast_32(if_speed.get(index), high.get(index)),
                connector=_connector(connector.get(index)),
            )
            if old is not None:
                # Keep what this poll did not reach.
                if not read(index, "ifType"):
                    info.if_type = old.if_type
                if not read(index, "ifName"):
                    info.name = old.name
                if not read(index, "ifDescr"):
                    info.descr = old.descr
                if not read(index, "ifAlias"):
                    info.alias = old.alias
                if not read(index, "ifPhysAddress"):
                    info.mac = old.mac
                if not read(index, "ifSpeed", "ifHighSpeed"):
                    info.speed_mbps = old.speed_mbps
                    info.too_fast_32 = old.too_fast_32
                if not read(index, "ifConnectorPresent"):
                    info.connector = old.connector
            elif not read(index, "ifSpeed", "ifHighSpeed"):
                info.speed_mbps = None
                info.too_fast_32 = False
            interfaces[index] = info

        system = getattr(result, "system", None)
        oid = _oid(_scalar(system, "sysObjectID"))
        enterprise: int | None = None
        if (
            oid is not None
            and len(oid[1]) > len(ENTERPRISES)
            and oid[1][: len(ENTERPRISES)] == ENTERPRISES
        ):
            enterprise = oid[1][len(ENTERPRISES)]
        self._static = _Static(
            polled_at=_iso(wall),
            sys_name=_text(_scalar(system, "sysName")),
            sys_descr=_text(_scalar(system, "sysDescr")),
            sys_object_id=oid[0] if oid is not None else None,
            enterprise_id=enterprise,
            bridge_address=_mac(getattr(result, "bridge_address", None)),
            interfaces=interfaces,
            incomplete=incomplete,
            truncated=truncated,
        )
        self._reachable = True
        renumbered = self._check_identity(
            names_known="ifName" not in incomplete and "ifDescr" not in incomplete
        )
        return StaticOutcome(renumbered=renumbered)

    def apply_counter(self, result: Any, *, mono: Any, wall: Any) -> CounterOutcome:
        """Take one successful counter poll and compute the rates (see module doc)."""
        self._tick(mono)
        if not _is_poll(result):
            _LOGGER.debug(
                "Switch %s: counter poll result unusable, ignored", self._host
            )
            return CounterOutcome()
        incomplete, truncated = _incomplete(result)
        if_table = getattr(result, "if_table", None)
        if_x_table = getattr(result, "if_x_table", None)

        def col(table: Any, name: str) -> dict[int, Any]:
            return {} if name in incomplete else _column(table, name)

        widths = self._widths(getattr(result, "octet_width", None))
        admin = col(if_table, "ifAdminStatus")
        oper = col(if_table, "ifOperStatus")
        errors = {key: col(if_table, name) for key, name in ERROR_COLUMNS.items()}
        octet_cols = {
            width: (
                col(if_x_table if width == 64 else if_table, in_name),
                col(if_x_table if width == 64 else if_table, out_name),
            )
            for width, (in_name, out_name) in OCTET_COLUMNS.items()
        }

        pkt_raw = getattr(result, "packet_width", None)
        pkt_width = (
            pkt_raw if type(pkt_raw) is int and pkt_raw in PACKET_COLUMNS else None
        )
        pkt_cols: tuple[dict[int, Any], ...] = (
            tuple(col(if_x_table, name) for name in PACKET_COLUMNS[pkt_width])
            if pkt_width is not None
            else ({}, {})
        )

        indexes = set(admin) | set(oper) | set(widths)
        for values in errors.values():
            indexes |= set(values)
        ports: dict[int, _PortCounters] = {}
        for index in indexes:
            width = widths.get(index)
            counters: dict[str, int | None] = dict.fromkeys(ALL_COUNTER_KEYS)
            if width is not None:
                kind = _OCTET_KIND[width]
                in_col, out_col = octet_cols[width]
                top = (COUNTER64_MOD if width == 64 else COUNTER32_MOD) - 1
                counters["in_octets"] = _int(in_col.get(index), (kind,), 0, top)
                counters["out_octets"] = _int(out_col.get(index), (kind,), 0, top)
            for key, values in errors.items():
                counters[key] = _int(
                    values.get(index), ("counter32", "counter64"), 0, COUNTER64_MOD - 1
                )
            if pkt_width is not None:
                kind = _OCTET_KIND[pkt_width]
                top = (COUNTER64_MOD if pkt_width == 64 else COUNTER32_MOD) - 1
                for key, values in zip(PACKET_KEYS, pkt_cols, strict=True):
                    counters[key] = _int(values.get(index), (kind,), 0, top)
            admin_raw = _int(admin.get(index), ("integer",), -(2**31), 2**31 - 1)
            oper_raw = _int(oper.get(index), ("integer",), -(2**31), 2**31 - 1)
            ports[index] = _PortCounters(
                admin=ADMIN_STATES.get(admin_raw) if admin_raw is not None else None,
                oper=OPER_STATES.get(oper_raw) if oper_raw is not None else None,
                width=width,
                counters=counters,
                pkt_width=pkt_width,
            )

        hc = getattr(result, "has_hc_counters", None)
        duration = _finite(getattr(result, "duration", None))
        current = _Counter(
            polled_at=_iso(wall),
            mono=_finite(mono),
            uptime_ticks=_int(
                _scalar(getattr(result, "system", None), "sysUpTime"),
                ("timeticks",),
                0,
                _MAX_U32,
            ),
            counter_width=64 if hc is True else 32 if hc is False else None,
            duration=duration if duration is not None and duration >= 0 else None,
            ports=ports,
            oper_indexes=None if "ifOperStatus" in incomplete else frozenset(oper),
            incomplete=incomplete,
            truncated=truncated,
        )
        prev = self._counter
        changed = (
            prev is not None
            and prev.oper_indexes is not None
            and current.oper_indexes is not None
            and prev.oper_indexes != current.oper_indexes
        )
        # No rate across a change of the interface set (renumbering).
        reboot = self._compute_rates(prev, current, rates=not changed)
        self._no_baseline.clear()
        self._counter = current
        self._reachable = True
        storm_started = self._feed_storm(current, reboot=reboot)
        if changed:
            _LOGGER.info("Switch %s: the set of interfaces changed", self._host)
        if reboot:
            _LOGGER.info("Switch %s: sysUpTime says it restarted", self._host)
            # A MAC table round across the restart mixes two tables: drop it,
            # keep the last complete round (it ages out with its hold time).
            if self._fdb.discard_running():
                _LOGGER.debug("Switch %s: running MAC table round dropped", self._host)
        return CounterOutcome(
            reboot=reboot, interfaces_changed=changed, storm_started=storm_started
        )

    def mark_unreachable(self) -> None:
        """The last poll got no (usable) answer. Values stay, rates show None."""
        self._reachable = False
        self._storm.invalidate()

    def apply_private(self, kind: str, result: Any, *, mono: Any, wall: Any) -> None:
        """Take one finished private poll (``SnmpPrivateResult``) of ``kind``.

        ``supported`` False marks the kind "unsupported". ``mono`` only
        advances the model's clock.
        """
        self._tick(mono)
        if kind not in PRIVATE_KIND_NAMES:
            raise ValueError(f"unknown private kind {kind!r}")
        if getattr(result, "supported", None) is not True:
            self.set_private_status(kind, "unsupported")
            return
        ports = self._port_numbers()
        if kind == "protection":
            state = parse_protection(result, ports)
            self._protection = state
            self._protection_at = _iso(wall)
            if state.complete:
                self._r1 = no_loop_protection(state)
        else:
            self._loop = parse_loop_state(result, ports)
            self._loop_at = _iso(wall)
        self._kinds[kind] = "ok"

    def set_private_status(self, kind: str, status: str) -> None:
        """Report the state of a private kind; any but "ok"/"pending" clears it."""
        if kind not in PRIVATE_KIND_NAMES or status not in PRIVATE_STATUSES:
            raise ValueError(f"bad private status {kind!r}/{status!r}")
        self._kinds[kind] = status
        if status in ("ok", "pending"):
            return
        if kind == "protection":
            self._protection = None
            self._r1 = None
        else:
            self._loop = None

    # -- MAC table (1.57.0) ----------------------------------------------------

    @property
    def fdb(self) -> FdbAssembler:
        """Round state of the MAC table (cursor, running round, status)."""
        return self._fdb

    def apply_fdb_page(self, page: Any, *, mono: Any, wall: Any) -> str:
        """Take one page of the MAC table; return the page outcome.

        Outcomes: ``switch_fdb.PAGE_RUNNING`` / ``PAGE_DONE`` /
        ``PAGE_TOO_LARGE`` / ``PAGE_TOO_SLOW`` / ``PAGE_FAILED``.
        """
        self._tick(mono)
        now = _finite(mono)
        if now is None:
            raise ValueError("MAC table page without a time")
        return self._fdb.add_page(page, self._port_numbers(), mono=now, wall=wall)

    def set_fdb_status(self, status: str, *, failure: str | None = None) -> None:
        """Report a failed, suspended or switched-off MAC table poll.

        ``failure`` (1.57.1, ``switch_fdb.FDB_FAILURES``) is the reason of a
        failed poll; it becomes the block's ``last_failure``.
        """
        self._fdb.drop(status, failure=failure)

    def fdb_table(self, mono: Any) -> Mapping[str, int] | None:
        """MAC -> ifIndex of the valid round (``None``: no valid round)."""
        if self.private_profile is None:
            return None
        return self._fdb.table(_finite(mono))

    def _tick(self, mono: Any) -> None:
        now = _finite(mono)
        if now is not None and (self._now is None or now > self._now):
            self._now = now

    @property
    def private_profile(self) -> str | None:
        """The private MIB profile of the switch, from the static poll."""
        if self._static is None or self._static.sys_object_id is None:
            return None
        return PRIVATE_PROFILES.get(self._static.sys_object_id)

    # -- output ----------------------------------------------------------------

    @property
    def reachable(self) -> bool:
        """True when the last poll of either kind succeeded."""
        return self._reachable

    def snapshot(self) -> dict[str, Any]:
        """The contract 7.3 snapshot (a new dict every call)."""
        static, counter = self._static, self._counter
        complete = (
            static is not None
            and counter is not None
            and not static.truncated
            and not counter.truncated
        )
        incomplete: set[str] = set()
        for part in (static, counter):
            if part is not None:
                incomplete |= part.incomplete
        show_rates = complete and self._reachable

        profile = self.private_profile
        prot, loop = self._protection, self._loop
        ports: list[dict[str, Any]] = []
        interfaces = static.interfaces if static is not None else {}
        for index in sorted(interfaces):
            info = interfaces[index]
            if not info.is_port:
                continue
            pc = counter.ports.get(index) if counter is not None else None
            rx, tx = (
                counter.rates.get(index, (None, None))
                if counter is not None and show_rates
                else (None, None)
            )
            bcast, mcast = (
                counter.pps.get(index, (None, None))
                if counter is not None and show_rates
                else (None, None)
            )
            ports.append(
                {
                    "if_index": index,
                    "name": info.name,
                    "descr": info.descr,
                    "alias": info.alias,
                    "if_type": info.if_type,
                    "mac": info.mac,
                    "admin_state": pc.admin if pc else None,
                    "oper_state": pc.oper if pc else None,
                    "speed_mbps": info.speed_mbps,
                    "counter_width": pc.width if pc else None,
                    "counters": dict(pc.counters)
                    if pc
                    else dict.fromkeys(ALL_COUNTER_KEYS),
                    "rx_bps": rx,
                    "tx_bps": tx,
                    "in_bcast_pps": bcast,
                    "in_mcast_pps": mcast,
                    "storm": self._storm.state(index),
                    "protection": _port_protection(index, prot, loop)
                    if profile is not None
                    else None,
                }
            )

        bridge = static.bridge_address if static is not None else None
        if bridge is None:
            bridge = next((p["mac"] for p in ports if p["mac"] is not None), None)
        enterprise = static.enterprise_id if static is not None else None
        times = [
            t
            for t in (
                static.polled_at if static else None,
                counter.polled_at if counter else None,
            )
            if t is not None
        ]
        uptime = counter.uptime_ticks if counter is not None else None
        # A port in a storm makes the list. Without one the list is None
        # while no port has a known state, or while a port with an unknown
        # state has an on streak running: a storm that runs on through a
        # restart must not read as "no storm" for a window (review 1).
        storm_states = [p["storm"]["active"] for p in ports]
        storm_if_indexes: list[int] | None = [
            p["if_index"] for p in ports if p["storm"]["active"] is True
        ]
        if not storm_if_indexes and (
            all(s is None for s in storm_states)
            or any(self._storm.undecided(p["if_index"]) for p in ports)
        ):
            storm_if_indexes = None
        return {
            "entry_id": self._entry_id,
            "host": self._host,
            "reachable": self._reachable,
            "complete": complete,
            "incomplete": sorted(incomplete),
            "polled_at": max(times) if times else None,
            "static_polled_at": static.polled_at if static else None,
            "counter_polled_at": counter.polled_at if counter else None,
            "ports_renumbered": bool(self._renumbered),
            "renumbered_if_indexes": list(self._renumbered),
            "storm_if_indexes": storm_if_indexes,
            "device": {
                "sys_name": static.sys_name if static else None,
                "sys_descr": static.sys_descr if static else None,
                "sys_object_id": static.sys_object_id if static else None,
                "enterprise_id": enterprise,
                "manufacturer": MANUFACTURERS.get(enterprise)
                if enterprise is not None
                else None,
                "model": MODELS.get(static.sys_object_id or "") if static else None,
                "uptime_s": uptime / 100 if uptime is not None else None,
                "bridge_mac": bridge,
                "counter_width": counter.counter_width if counter else None,
                "poll_duration_s": counter.duration if counter else None,
                "private_profile": profile,
            },
            "protection": self._protection_snapshot(profile, ports),
            "fdb": self._fdb.snapshot(supported=profile is not None, mono=self._now),
            "ports": ports,
        }

    # -- internals ---------------------------------------------------------------

    def _port_numbers(self) -> dict[int, int]:
        """{port number: ifIndex} of the ports of the last static poll."""
        if self._static is None:
            return {}
        pairs: list[tuple[int, str | None]] = []
        for index, info in self._static.interfaces.items():
            if not info.is_port:
                continue
            name = info.name if port_number(info.name) is not None else info.descr
            pairs.append((index, name))
        return port_map(pairs)

    def _protection_snapshot(
        self, profile: str | None, ports: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """The ``protection`` block of contract 7.11."""
        prot = self._protection if profile is not None else None
        loop = self._loop if profile is not None else None
        kinds = (
            dict(self._kinds)
            if profile is not None
            else dict.fromkeys(PRIVATE_KIND_NAMES, "off")
        )
        ld_ports: list[int] | None = None
        storm_ports: list[int] | None = None
        unprotected: list[int] | None = None
        if prot is not None:
            if prot.ld_known:
                ld_ports = sorted(i for i, p in prot.ports.items() if p.ld_enabled)
                oper = {p["if_index"]: p["oper_state"] for p in ports}
                if self._counter is not None:
                    unprotected = sorted(
                        i
                        for i, p in prot.ports.items()
                        if p.ld_enabled is False and oper.get(i) == "up"
                    )
            if any(p.storm_control_known for p in prot.ports.values()):
                storm_ports = sorted(
                    i
                    for i, p in prot.ports.items()
                    if any(v is not None for v in p.storm_control.values())
                )
        loop_ports = (
            sorted(
                i
                for i, p in loop.ports.items()
                if p.looped is True or p.blocked is True
            )
            if loop is not None
            else None
        )
        return {
            "supported": profile is not None,
            "polled_at": self._protection_at if prot is not None else None,
            "loop_polled_at": self._loop_at if loop is not None else None,
            "complete": prot is not None and prot.complete,
            "kinds": kinds,
            "loop_detection": {
                "enabled": prot.ld_enabled if prot else None,
                "interval_s": prot.ld_interval_s if prot else None,
                "recovery_intervals": prot.ld_recovery_intervals if prot else None,
            },
            "stp": {
                "enabled": prot.stp_enabled if prot else None,
                "mode": prot.stp_mode if prot else None,
                "topology_changes": prot.topology_changes if prot else None,
            },
            "dos_prevention": {
                "enabled": prot.dos_enabled if prot else None,
                "types": [dict(t) for t in prot.dos_types] if prot else [],
            },
            "ld_if_indexes": ld_ports,
            "storm_control_if_indexes": storm_ports,
            "unprotected_if_indexes_with_link": unprotected,
            "loop_if_indexes": loop_ports,
            "loop_detected": loop_detected(loop),
            "no_loop_protection": self._r1 if profile is not None else None,
        }

    def _feed_storm(self, current: _Counter, *, reboot: bool) -> bool:
        """Give every port's packet rates to the storm detection."""
        if reboot:
            self._storm.invalidate()
            return False
        static = self._static
        if static is None:
            return False
        usable = not static.truncated and not current.truncated
        started = False
        for index, info in static.interfaces.items():
            if not info.is_port:
                continue
            bcast, mcast = (
                current.pps.get(index, (None, None)) if usable else (None, None)
            )
            change = self._storm.update(
                index,
                {BROADCAST: bcast, MULTICAST: mcast},
                current.elapsed if usable else None,
                wall=current.polled_at,
            )
            if change is not None and change.started:
                started = True
        return started

    @staticmethod
    def _widths(raw: Any) -> dict[int, int]:
        if not isinstance(raw, Mapping):
            return {}
        return {
            index: width
            for index, width in raw.items()
            if type(index) is int
            and 1 <= index <= _MAX_IF_INDEX
            and type(width) is int
            and width in OCTET_COLUMNS
        }

    def _check_identity(self, *, names_known: bool) -> tuple[int, ...]:
        """Compare port names with the first ones seen; learn new ports."""
        static = self._static
        if static is None or not names_known:
            # Unknown is not a mismatch: keep the earlier verdict.
            return ()
        mismatched: list[int] = []
        moved: list[int] = []
        for index, info in static.interfaces.items():
            if not info.is_port:
                continue
            name = info.name or info.descr
            if name is None:
                continue
            known = self._identity.setdefault(index, name)
            if known != name:
                mismatched.append(index)
            last = self._last_names.get(index)
            if last is not None and last != name:
                moved.append(index)
            self._last_names[index] = name
        renumbered = tuple(sorted(mismatched))
        # No rate across a renumbering: drop the shown rate and the baseline
        # of every index whose name changed since the previous static poll.
        self._no_baseline.update(moved)
        self._storm.forget(set(moved))
        if self._counter is not None:
            for index in moved:
                self._counter.rates.pop(index, None)
                self._counter.pps.pop(index, None)
        if renumbered != self._renumbered:
            if renumbered:
                _LOGGER.warning(
                    "Switch %s: ports %s report other names than before "
                    "(interfaces renumbered?)",
                    self._host,
                    ", ".join(str(i) for i in renumbered),
                )
            self._renumbered = renumbered
        return renumbered

    def _compute_rates(
        self, prev: _Counter | None, cur: _Counter, *, rates: bool = True
    ) -> bool:
        """Fill ``cur.rates``; return True when the uptime says "rebooted"."""
        if prev is None:
            return False
        reboot = False
        up0, up1 = prev.uptime_ticks, cur.uptime_ticks
        elapsed = (
            cur.mono - prev.mono
            if cur.mono is not None and prev.mono is not None
            else None
        )
        if up0 is not None and up1 is not None:
            tolerance = (
                max(UPTIME_TOLERANCE_S, UPTIME_TOLERANCE_RATIO * elapsed)
                if elapsed is not None
                else None
            )
            ticks = up1 - up0
            if (
                ticks < 0
                and elapsed is not None
                and tolerance is not None
                and abs((ticks % SYS_UPTIME_MOD) / 100 - elapsed) <= tolerance
            ):
                ticks %= SYS_UPTIME_MOD  # sysUpTime wrapped, no restart
            advance = ticks / 100
            # Backwards, or out of step with the clock: a restart.
            reboot = advance < 0 or (
                elapsed is not None
                and tolerance is not None
                and abs(advance - elapsed) > tolerance
            )
        if (
            not rates
            or reboot
            or up0 is None
            or up1 is None
            or elapsed is None
            or not 0 < elapsed <= MAX_RATE_WINDOW_S
        ):
            return reboot
        interfaces = self._static.interfaces if self._static is not None else {}
        cur.elapsed = elapsed
        for index in cur.ports:
            self._packet_rates(prev, cur, index, elapsed, interfaces.get(index))
        for index, now in cur.ports.items():
            before = prev.ports.get(index)
            if (
                index in self._no_baseline
                or before is None
                or now.width is None
                or before.width != now.width
            ):
                continue
            info = interfaces.get(index)
            speed = info.speed_mbps if info is not None else None
            if now.width == 32 and (
                before.oper != "up"
                or now.oper != "up"
                or (info is not None and info.too_fast_32)
            ):
                # A link change may reset a 32-bit counter, which would read
                # as a wrap; a "too fast" port can wrap more than once.
                cur.rates[index] = (None, None)
                continue
            cur.rates[index] = (
                _rate(
                    before.counters["in_octets"],
                    now.counters["in_octets"],
                    now.width,
                    elapsed,
                    speed,
                ),
                _rate(
                    before.counters["out_octets"],
                    now.counters["out_octets"],
                    now.width,
                    elapsed,
                    speed,
                ),
            )
        return False

    def _packet_rates(
        self,
        prev: _Counter,
        cur: _Counter,
        index: int,
        elapsed: float,
        info: _Interface | None,
    ) -> None:
        """Fill ``cur.pps[index]`` (same gates as the bit rates)."""
        now = cur.ports[index]
        before = prev.ports.get(index)
        if (
            index in self._no_baseline
            or before is None
            or now.pkt_width is None
            or before.pkt_width != now.pkt_width
        ):
            return
        if now.pkt_width == 32 and (
            before.oper != "up"
            or now.oper != "up"
            or (info is not None and info.too_fast_32)
        ):
            cur.pps[index] = (None, None)
            return
        speed = info.speed_mbps if info is not None else None
        cur.pps[index] = (
            _pps(
                before.counters["in_broadcast_pkts"],
                now.counters["in_broadcast_pkts"],
                now.pkt_width,
                elapsed,
                speed,
            ),
            _pps(
                before.counters["in_multicast_pkts"],
                now.counters["in_multicast_pkts"],
                now.pkt_width,
                elapsed,
                speed,
            ),
        )


def _port_protection(
    index: int, prot: ProtectionState | None, loop: LoopState | None
) -> dict[str, Any]:
    """``ports[].protection`` of contract 7.11 (unknown: None)."""
    pp = prot.ports.get(index) if prot is not None else None
    lp = loop.ports.get(index) if loop is not None else None
    return {
        "ld_enabled": pp.ld_enabled if pp else None,
        "ld_mode": pp.ld_mode if pp else None,
        "ld_recover": pp.ld_recover if pp else None,
        "loop_state": lp.loop_state if lp else None,
        "block_state": lp.block_state if lp else None,
        "looped": lp.looped if lp else None,
        "blocked": lp.blocked if lp else None,
        "storm_control": dict(pp.storm_control)
        if pp
        else {"broadcast": None, "multicast": None, "unknown_unicast": None},
    }


def _pps(
    before: int | None,
    now: int | None,
    width: int,
    elapsed: float,
    speed_mbps: int | None,
) -> float | None:
    """Packets/s between two packet counter readings, or None (module doc)."""
    if before is None or now is None:
        return None
    line_bps = speed_mbps * 1_000_000 if speed_mbps else UNKNOWN_SPEED_BPS
    if width == 64:
        if now < before:
            return None
        delta = now - before
    else:
        wrap_bps = max(line_bps, UNKNOWN_SPEED_BPS)
        if elapsed * wrap_bps / MIN_FRAME_BITS >= COUNTER32_MOD:
            return None
        delta = (now - before) % COUNTER32_MOD
    pps = delta / elapsed
    return pps if pps <= ABSURD_SPEED_FACTOR * line_bps / MIN_FRAME_BITS else None


def _rate(
    before: int | None,
    now: int | None,
    width: int,
    elapsed: float,
    speed_mbps: int | None,
) -> float | None:
    """Bit/s between two counter readings, or None when not provable."""
    if before is None or now is None:
        return None
    if width == 64:
        if now < before:
            return None
        delta = now - before
        unknown_ceiling = ABSURD_BPS_UNKNOWN_SPEED
    else:
        # Wrap bound: never assume a port slower than 1 Gbit/s here, a wrong
        # (low) ifSpeed must not make a double wrap look provable.
        line_bps = max(speed_mbps * 1_000_000 if speed_mbps else 0, UNKNOWN_SPEED_BPS)
        if elapsed * line_bps / 8 >= COUNTER32_MOD:
            return None
        delta = (now - before) % COUNTER32_MOD
        unknown_ceiling = ABSURD_BPS_UNKNOWN_SPEED_32
    bps = delta * 8 / elapsed
    ceiling = (
        speed_mbps * 1_000_000 * ABSURD_SPEED_FACTOR if speed_mbps else unknown_ceiling
    )
    return bps if bps <= ceiling else None
