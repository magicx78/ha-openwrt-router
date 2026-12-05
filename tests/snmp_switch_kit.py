"""Simulated SNMP v2c agent for the managed-switch tests (package 1).

The agent listens on 127.0.0.1 with an ephemeral UDP port (an asyncio datagram
endpoint) and answers GET, GETNEXT and GETBULK from an OID dictionary. Messages
are decoded and encoded with pysnmp's protocol API (``pysnmp.proto.api.v2c``)
and pyasn1's BER codec: the same codec the client uses, so the kit exercises
our transport and walk logic, not a second hand-written BER parser. The few
deliberately broken replies of the ``garbage`` variant are built by patching
valid encodings byte by byte.

Like the real TL-SG3424 it sends NO answer at all to a wrong community.

Variants:

``tl_sg3424``
    27 interfaces like the real switch: ports 1-24 ``port N: Gigabit Copper``,
    25-26 SFP ``port N: Gigabit Fiber``, 27 ``Vlan-interface1`` (ifType 136).
    Measured on the real switch (plan, last section): sysName, sysDescr,
    sysObjectID, ifNumber 27, ifName.1, Counter64 ifHCInOctets,
    dot1dBaseBridgeAddress present. MODELLED, not measured: the names and
    types of interfaces 25-27, which ports are up, the counter values, the MAC
    value, ifSpeed/ifHighSpeed 0 on every interface (on the real switch only
    down ports report 0, see ``tl_sg3424_measured``). No dot1dTpFdb /
    dot1qTpFdb (GET answers noSuchObject).
``tl_sg3424_measured`` (added in package 2)
    The interface layout and speeds measured read-only on 2026-11-30: ports
    1-24 (ifType 6) plus three non-port interfaces with ifIndex 52800, 52801
    and 52804. Up at 1000 Mbit: ports 2, 4, 10, 11; up at 100 Mbit: ports 8,
    9, 14 (ifHighSpeed 1000/100, ifSpeed 1e9/1e8); every down port 0/0. The
    non-port interfaces are up with ifHighSpeed 0, one with ifSpeed 1e7.
    Measured as well (fix round of PR #95): 52800 "AUX" (ifType 23),
    52801 "Loopback" (ifType 24), 52804 "Vlan-interface10" (ifType 6!,
    ifSpeed 1e7, same ifPhysAddress as the ports); ifConnectorPresent
    (ifXTable .17) is 1 on ports 1-24 and 2 on the three non-ports; every
    interface has Counter64 ifHCIn/OutOctets, 0 on the non-ports; ifAlias is
    empty. MODELLED: counters of the ports, MACs, which non-port is up.
    Added in 1.55.0 (fixture ``tests/fixtures/tl_sg3424_private_v1550.json``,
    measured read-only): the private TP-Link objects the integration reads
    (loopback detection, spanning tree state, storm control, DoS prevention),
    ``dot1dStpTopChanges`` and the in-broadcast/-multicast packet counters
    (64-bit ``ifHCIn*Pkts`` and 32-bit ``ifIn*Pkts``) of the first sample.
    Added in 1.57.0 (fixture ``tests/fixtures/tl_sg3424_fdb_v1570.json``):
    the private MAC address table (aging time ``.2.3.2.1.0`` and the five
    columns ``.2.3.2.2.1.1-5`` with the 7-part index MAC + VLAN) in the shape
    measured on 2026-12-04; every MAC is a locally administered replacement.
``no_ifx``
    Same, but without ifXTable: only 32-bit counters.
``slow``
    Same data, every answer is sent ``delay`` seconds late.
``garbage``
    Same data, but the reply is spoiled according to ``garbage_mode``
    (see ``GARBAGE_MODES``).
``loop``
    GETNEXT / GETBULK always answer with the OID that was asked for, so a
    walk never advances.
``backwards``
    Normal data, but inside the ifTable / ifXTable the successor of row 5 is
    row 2 again: a walk that does not advance, inside its subtree.
``unordered`` (added in 1.57.1)
    The data of ``tl_sg3424_measured``, but GETNEXT / GETBULK walk the MAC
    table's port column in a fixed order that is NOT the lexicographic OID
    order, like the real TL-SG3424 (raw walk of 2026-12-01: 78 rows, no
    duplicate, the end of the column is reached, about 40 steps back, the
    first one between rows 2 and 3). Resuming from the last OID read goes on
    in that order. The order is a CRC-32 bucket order of the index
    (``fdb_walk_order``): 40 steps back, the first between rows 2 and 3.
    After the last row of that order comes the first object past the column.
``unordered_loop`` (added in 1.57.1)
    Like ``unordered``, but the successor of row ``UNORDERED_LOOP_FROM`` (40,
    on the second page) is row ``UNORDERED_LOOP_TO`` (5, on the first page)
    again: a real loop; a walk sees an OID a second time.

Every variant with ifXTable has in-broadcast/-multicast packet counters
(MODELLED values except in ``tl_sg3424_measured``); only
``tl_sg3424_measured`` answers the private TP-Link objects, the other variants
answer them with noSuchObject like a switch without that MIB.

Options: ``interfaces`` (number of interfaces), ``hc_missing`` (ifIndexes
without ifHCIn/OutOctets rows, like a VLAN interface on some firmware),
``too_big_over`` (GETBULK with more max-repetitions than this gets tooBig).

Every request is recorded in ``SimulatedSwitch.requests`` (PDU type, OIDs,
loop time of arrival and of the answer) so tests can assert sequence and count.
"""

from __future__ import annotations

import asyncio
import json
import zlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

from pyasn1.codec.ber import decoder, encoder
from pysnmp.proto import rfc1905
from pysnmp.proto.api import v2c

HOST = "127.0.0.1"
KIT_COMMUNITY = "kit-Secret-c0mmunity"

VARIANTS = (
    "tl_sg3424",
    "tl_sg3424_measured",
    "no_ifx",
    "slow",
    "garbage",
    "loop",
    "backwards",
    "unordered",
    "unordered_loop",
)
# Variants with the data of tl_sg3424_measured (1.57.1: the unordered ones).
MEASURED_VARIANTS = ("tl_sg3424_measured", "unordered", "unordered_loop")
UNORDERED_VARIANTS = ("unordered", "unordered_loop")
UNORDERED_SALT = 50  # picks the order; pinned by test_switch_fdb_unordered_v1571
UNORDERED_LOOP_FROM = 40  # 0-based positions in the walk order
UNORDERED_LOOP_TO = 5

GARBAGE_MODES = (
    "malformed",  # bytes that are no BER at all
    "truncated",  # a valid reply cut in half
    "oversized",  # a 40 000 byte datagram
    "huge_value",  # valid BER, but every OCTET STRING has 4 000 bytes
    "negative_counter",  # small Counter32 values encoded as -1
    "wrong_type",  # sysUpTime answered as OCTET STRING
    "non_utf8",  # sysName / sysDescr are not valid UTF-8
    "wrong_request_id",  # only a reply with the wrong request-id
    "wrong_request_id_then_ok",  # wrong request-id first, then the right one
    "wrong_source",  # only a reply from another UDP port
    "wrong_source_then_ok",  # a reply from another port first, then the right one
    "wrong_community_reply",  # reply carries another community
    "wrong_oid",  # every varbind answered with a different OID
    "too_many_varbinds",  # every varbind twice
    "error_status",  # every reply carries errorStatus genErr
    "malformed_then_ok",  # a datagram that is no BER first, then the right reply
    "big_values",  # every OCTET STRING has 1 010 bytes (valid, under MAX_OCTETS)
    "varbind_flood",  # 800 small varbinds, right request-id and community
)

# --- OIDs -------------------------------------------------------------------

SYS = "1.3.6.1.2.1.1"
IF_NUMBER = "1.3.6.1.2.1.2.1.0"
IF_ENTRY = "1.3.6.1.2.1.2.2.1"
IFX_ENTRY = "1.3.6.1.2.1.31.1.1.1"
DOT1D_BASE_BRIDGE_ADDRESS = "1.3.6.1.2.1.17.1.1.0"
DOT1D_TP_FDB_ADDRESS = "1.3.6.1.2.1.17.4.3.1.1"
DOT1Q_TP_FDB_PORT = "1.3.6.1.2.1.17.7.1.2.2.1.2"

BRIDGE_MAC = bytes.fromhex("c04a00a1b2c3")  # modelled; real prefix c0:4a:00
UP_PORTS = frozenset({1, 2, 5, 9, 17, 24})  # modelled; port 1 faces the gateway
# Measured 2026-11-30 (read-only): speed in Mbit/s of the up ports.
MEASURED_UP_SPEEDS = {2: 1000, 4: 1000, 10: 1000, 11: 1000, 8: 100, 9: 100, 14: 100}
MEASURED_NON_PORTS = (52800, 52801, 52804)
# Measured: (ifIndex, ifName/ifDescr, ifType, ifSpeed bit/s) of the non-ports.
MEASURED_NON_PORT_ROWS = (
    (52800, "AUX", 23, 0),
    (52801, "Loopback", 24, 0),
    (52804, "Vlan-interface10", 6, 10_000_000),
)


# 1.55.0: measured private objects and packet counters (see the fixture's
# "_source"). TPLINK is the private subtree of the TL-SG3424.
TPLINK = "1.3.6.1.4.1.11863.1.1.3"
LD_PORT_ENTRY = f"{TPLINK}.2.1.5.4.1"  # loopbackDetectionPortConfigEntry
STORM_ENTRY = f"{TPLINK}.6.2.2.1.1"  # stormControlEntry
PRIVATE_FIXTURE = (
    Path(__file__).resolve().parent / "fixtures" / "tl_sg3424_private_v1550.json"
)
# 1.57.0: private MAC address table (tpl2BridgeManageDynAddrCtrlEntry).
FDB_AGING = f"{TPLINK}.2.3.2.1.0"
FDB_ENTRY = f"{TPLINK}.2.3.2.2.1"
FDB_PORT_COLUMN = f"{FDB_ENTRY}.3"
FDB_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "tl_sg3424_fdb_v1570.json"
# ifXTable packet columns: 64-bit (.9 broadcast, .8 multicast), 32-bit (.3, .2)
PKT_COLUMNS = {
    "ifHCInBroadcastPkts": 9,
    "ifHCInMulticastPkts": 8,
    "ifInBroadcastPkts": 3,
    "ifInMulticastPkts": 2,
}
_KINDS: dict[str, Any] = {
    "integer": v2c.Integer,
    "octets": lambda value: v2c.OctetString(value.encode()),
    "counter32": v2c.Counter32,
    "counter64": v2c.Counter64,
}


@cache
def _fixture_text() -> str:
    return PRIVATE_FIXTURE.read_text(encoding="utf-8")


def load_private_fixture() -> dict[str, Any]:
    """The measured private objects and packet counter samples (a new dict)."""
    return json.loads(_fixture_text())


@cache
def _fdb_text() -> str:
    return FDB_FIXTURE.read_text(encoding="utf-8")


def load_fdb_fixture() -> dict[str, Any]:
    """The MAC address table in the measured shape (a new dict)."""
    return json.loads(_fdb_text())


def fdb_index(mac: str, vlan: int) -> str:
    """The 7-part index of a MAC table row: six MAC bytes and the VLAN."""
    return ".".join([*(str(int(part, 16)) for part in mac.split(":")), str(vlan)])


def put_fdb_rows(
    table: dict[tuple[int, ...], Any], rows: list[list[Any]] | list[tuple[Any, ...]]
) -> None:
    """Put MAC table rows ``[mac, vlan, port text]`` into an OID table."""
    for mac, vlan, port in rows:
        index = fdb_index(mac, vlan)
        raw = bytes(int(part, 16) for part in mac.split(":"))
        table[_oid_tuple(f"{FDB_ENTRY}.1.{index}")] = v2c.OctetString(raw)
        table[_oid_tuple(f"{FDB_ENTRY}.2.{index}")] = v2c.Integer(vlan)
        table[_oid_tuple(f"{FDB_ENTRY}.3.{index}")] = v2c.OctetString(port.encode())
        table[_oid_tuple(f"{FDB_ENTRY}.4.{index}")] = v2c.Integer(1)
        table[_oid_tuple(f"{FDB_ENTRY}.5.{index}")] = v2c.Integer(1)


def fdb_walk_order(oids: list[tuple[int, ...]]) -> list[tuple[int, ...]]:
    """Rows of the port column in the order of the ``unordered`` variants.

    A fixed bucket order (CRC-32 of the 7-part index and a salt), not the
    lexicographic one; the same on every Python version.
    """
    size = len(_oid_tuple(FDB_PORT_COLUMN))

    def bucket(oid: tuple[int, ...]) -> tuple[int, tuple[int, ...]]:
        index = oid[size:]
        raw = bytes(min(part, 255) for part in index[:6])
        raw += (index[6] if len(index) > 6 else 0).to_bytes(2, "big")
        return zlib.crc32(raw + bytes([UNORDERED_SALT])), oid

    return sorted(oids, key=bucket)


def snmp_value(kind: str, value: Any) -> Any:
    """A pysnmp value from a fixture pair [kind, value]."""
    return _KINDS[kind](value)


def _oid_tuple(oid: str) -> tuple[int, ...]:
    return tuple(int(part) for part in oid.split("."))


def build_oid_table(
    variant: str = "tl_sg3424",
    interfaces: int = 27,
    hc_missing: frozenset[int] = frozenset(),
) -> dict[tuple[int, ...], Any]:
    """Return {oid tuple: pysnmp value}, sorted, for one variant."""
    table: dict[tuple[int, ...], Any] = {}

    def put(oid: str, value: Any) -> None:
        table[_oid_tuple(oid)] = value

    put(f"{SYS}.1.0", v2c.OctetString(b"24G Managed Switch"))
    put(f"{SYS}.2.0", v2c.ObjectIdentifier("1.3.6.1.4.1.11863.1.1.3"))
    put(f"{SYS}.3.0", v2c.TimeTicks(123456789))
    put(f"{SYS}.4.0", v2c.OctetString(b"www.tp-link.com"))
    put(f"{SYS}.5.0", v2c.OctetString(b"TL-SG3424"))
    put(f"{SYS}.6.0", v2c.OctetString(b"SHENZHEN"))
    count = 27 if variant in MEASURED_VARIANTS else interfaces
    put(IF_NUMBER, v2c.Integer(count))

    # (ifIndex, name, ifType, up, ifSpeed bit/s, ifHighSpeed Mbit/s)
    rows: list[tuple[int, str, int, bool, int, int]] = []
    if variant in MEASURED_VARIANTS:
        for idx in range(1, 25):
            mbps = MEASURED_UP_SPEEDS.get(idx, 0)
            rows.append(
                (idx, f"port {idx}: Gigabit Copper", 6, mbps > 0, mbps * 10**6, mbps)
            )
        for idx, name, if_type, speed in MEASURED_NON_PORT_ROWS:
            rows.append((idx, name, if_type, True, speed, 0))
    else:
        for idx in range(1, interfaces + 1):
            if idx <= 24 or interfaces != 27:
                name, if_type = f"port {idx}: Gigabit Copper", 6
            elif idx <= 26:
                name, if_type = f"port {idx}: Gigabit Fiber", 6
            else:
                name, if_type = "Vlan-interface1", 136
            rows.append((idx, name, if_type, idx in UP_PORTS, 0, 0))

    measured = variant in MEASURED_VARIANTS
    for idx, name, if_type, up, if_speed, high_speed in rows:
        hc_in = 5_000_000_000 + idx * 1_234_567 if up else idx
        hc_out = 7_000_000_000 + idx * 7_654_321 if up else 2 * idx
        non_port = measured and idx in MEASURED_NON_PORTS
        if non_port:
            hc_in = hc_out = 0
        mac = BRIDGE_MAC if idx == 1 else BRIDGE_MAC[:5] + bytes([idx % 256])
        put(f"{IF_ENTRY}.1.{idx}", v2c.Integer(idx))
        put(f"{IF_ENTRY}.2.{idx}", v2c.OctetString(name.encode()))
        put(f"{IF_ENTRY}.3.{idx}", v2c.Integer(if_type))
        put(f"{IF_ENTRY}.4.{idx}", v2c.Integer(1500))
        put(f"{IF_ENTRY}.5.{idx}", v2c.Gauge32(if_speed))
        put(f"{IF_ENTRY}.6.{idx}", v2c.OctetString(mac))
        put(f"{IF_ENTRY}.7.{idx}", v2c.Integer(1))
        put(f"{IF_ENTRY}.8.{idx}", v2c.Integer(1 if up else 2))
        put(f"{IF_ENTRY}.9.{idx}", v2c.TimeTicks(100 * idx))
        put(f"{IF_ENTRY}.10.{idx}", v2c.Counter32(hc_in % 2**32))
        put(f"{IF_ENTRY}.13.{idx}", v2c.Counter32(idx % 3))
        put(f"{IF_ENTRY}.14.{idx}", v2c.Counter32(idx % 2))
        put(f"{IF_ENTRY}.16.{idx}", v2c.Counter32(hc_out % 2**32))
        put(f"{IF_ENTRY}.19.{idx}", v2c.Counter32(0))
        put(f"{IF_ENTRY}.20.{idx}", v2c.Counter32(idx % 5))
        if variant != "no_ifx":
            put(f"{IFX_ENTRY}.1.{idx}", v2c.OctetString(name.encode()))
            if idx not in hc_missing:
                put(f"{IFX_ENTRY}.6.{idx}", v2c.Counter64(hc_in))
                put(f"{IFX_ENTRY}.10.{idx}", v2c.Counter64(hc_out))
            put(f"{IFX_ENTRY}.15.{idx}", v2c.Gauge32(high_speed))
            if measured:  # ifConnectorPresent: true(1) / false(2)
                put(f"{IFX_ENTRY}.17.{idx}", v2c.Integer(2 if non_port else 1))
            put(f"{IFX_ENTRY}.18.{idx}", v2c.OctetString(b""))

    if variant != "no_ifx":
        fixture = load_private_fixture() if measured else None
        sample = fixture["packet_counters"]["a"] if fixture else {}
        for idx, *_ in rows:
            for name, column in PKT_COLUMNS.items():
                pair = sample.get(name, {}).get(str(idx))
                if pair is not None:
                    value = snmp_value(*pair)
                elif name.startswith("ifHC"):  # modelled
                    value = v2c.Counter64(1000 * idx * (column - 7))
                else:
                    value = v2c.Counter32(1000 * idx * (column - 1))
                put(f"{IFX_ENTRY}.{column}.{idx}", value)
    if measured:
        for oid, (kind, value) in load_private_fixture()["objects"].items():
            put(oid, snmp_value(kind, value))
        fdb = load_fdb_fixture()
        put(FDB_AGING, v2c.Integer(fdb["aging_s"]))
        put_fdb_rows(table, fdb["rows"])

    put(DOT1D_BASE_BRIDGE_ADDRESS, v2c.OctetString(BRIDGE_MAC))
    return dict(sorted(table.items()))


@dataclass
class KitRequest:
    """One request the kit received."""

    pdu: str  # "get" | "getnext" | "getbulk" | "other"
    oids: tuple[str, ...]
    request_id: int
    received_at: float
    community_ok: bool
    non_repeaters: int = 0
    max_repetitions: int = 0
    answered_at: float | None = None
    answer_varbinds: int = 0
    answer_bytes: int = 0


class _AgentProtocol(asyncio.DatagramProtocol):
    def __init__(self, kit: SimulatedSwitch) -> None:
        self.kit = kit
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self.kit._handle(data, addr)


class _SilentProtocol(asyncio.DatagramProtocol):
    """Second socket of the kit, used only to send from a wrong source port."""


@dataclass
class SimulatedSwitch:
    """A simulated SNMP v2c agent on 127.0.0.1."""

    variant: str = "tl_sg3424"
    community: str = KIT_COMMUNITY
    delay: float = 0.0
    garbage_mode: str = "malformed"
    interfaces: int = 27
    hc_missing: frozenset[int] = frozenset()
    too_big_over: int | None = None
    requests: list[KitRequest] = field(default_factory=list)
    port: int = 0
    host: str = HOST

    def __post_init__(self) -> None:
        if self.variant not in VARIANTS:
            raise ValueError(f"unknown variant {self.variant!r}")
        self.table = build_oid_table(self.variant, self.interfaces, self.hc_missing)
        self._keys = list(self.table)
        self._reorder()
        self._proto: _AgentProtocol | None = None
        self._other: asyncio.DatagramTransport | None = None
        self._pending: set[asyncio.TimerHandle] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    # -- lifecycle -----------------------------------------------------------

    async def start(self) -> None:
        loop = asyncio.get_running_loop()
        self._loop = loop
        transport, proto = await loop.create_datagram_endpoint(
            lambda: _AgentProtocol(self), local_addr=(HOST, 0)
        )
        self._proto = proto
        self.port = transport.get_extra_info("sockname")[1]
        other, _ = await loop.create_datagram_endpoint(
            _SilentProtocol, local_addr=(HOST, 0)
        )
        self._other = other

    async def stop(self) -> None:
        for handle in self._pending:
            handle.cancel()
        self._pending.clear()
        if self._proto and self._proto.transport:
            self._proto.transport.close()
        if self._other:
            self._other.close()
        await asyncio.sleep(0)

    # -- helpers for tests ---------------------------------------------------

    def pdus(self) -> list[str]:
        """PDU types received, in order."""
        return [req.pdu for req in self.requests]

    def put(self, oid: str | tuple[int, ...], value: Any) -> None:
        """Set or add one object (keeps the walk order). Added in package 2."""
        key = _oid_tuple(oid) if isinstance(oid, str) else tuple(oid)
        self.table[key] = value
        self.table = dict(sorted(self.table.items()))
        self._keys = list(self.table)
        self._reorder()

    def remove(self, oid: str | tuple[int, ...]) -> None:
        """Drop one object if present. Added in the fix round of PR #95."""
        key = _oid_tuple(oid) if isinstance(oid, str) else tuple(oid)
        self.table.pop(key, None)
        self._keys = list(self.table)
        self._reorder()

    def answered_varbinds(self) -> int:
        """Total number of varbinds the kit put into answers."""
        return sum(req.answer_varbinds for req in self.requests)

    def fdb_walk(self) -> list[tuple[int, ...]]:
        """Rows of the port column in the order this kit walks them."""
        return list(self._fdb_order)

    def _reorder(self) -> None:
        base = _oid_tuple(FDB_PORT_COLUMN)
        column = [
            k for k in self._keys if len(k) > len(base) and k[: len(base)] == base
        ]
        if self.variant in UNORDERED_VARIANTS:
            self._fdb_order = fdb_walk_order(column)
        else:
            self._fdb_order = column
        self._fdb_next: dict[tuple[int, ...], tuple[int, ...] | None] = {}
        for i, oid in enumerate(self._fdb_order):
            after = self._fdb_order[i + 1] if i + 1 < len(self._fdb_order) else None
            self._fdb_next[oid] = after
        if (
            self.variant == "unordered_loop"
            and len(self._fdb_order) > UNORDERED_LOOP_FROM
        ):
            self._fdb_next[self._fdb_order[UNORDERED_LOOP_FROM]] = self._fdb_order[
                UNORDERED_LOOP_TO
            ]

    def _next_unordered(
        self, oid: tuple[int, ...]
    ) -> tuple[tuple[int, ...], Any] | None:
        """Successor in the unordered port column; None: use the sorted walk."""
        base = _oid_tuple(FDB_PORT_COLUMN)
        if oid == base and self._fdb_order:
            first = self._fdb_order[0]
            return first, self.table[first]
        if oid not in self._fdb_next:
            return None
        after = self._fdb_next[oid]
        if after is not None:
            return after, self.table[after]
        last = max(self._fdb_order)  # the first object past the column
        for key in self._keys:
            if key > last and key[: len(base)] != base:
                return key, self.table[key]
        return oid, rfc1905.endOfMibView

    # -- MIB access ----------------------------------------------------------

    def _get(self, oid: tuple[int, ...]) -> Any:
        if oid in self.table:
            return self.table[oid]
        parent = oid[:-1]
        if any(key[: len(parent)] == parent for key in self._keys):
            return rfc1905.noSuchInstance
        return rfc1905.noSuchObject

    def _next(self, oid: tuple[int, ...]) -> tuple[tuple[int, ...], Any]:
        if self.variant == "loop":
            return oid, v2c.Integer(1)
        if self.variant in UNORDERED_VARIANTS:
            found = self._next_unordered(oid)
            if found is not None:
                return found
        table_prefixes = (_oid_tuple(IF_ENTRY), _oid_tuple(IFX_ENTRY))
        if self.variant == "backwards" and oid[:-2] in table_prefixes and oid[-1] == 5:
            back = oid[:-1] + (2,)
            return back, self.table[back]
        for key in self._keys:
            if key > oid:
                return key, self.table[key]
        return oid, rfc1905.endOfMibView

    # -- request handling ----------------------------------------------------

    def _handle(self, data: bytes, addr: tuple[str, int]) -> None:
        assert self._loop is not None
        try:
            msg, _rest = decoder.decode(data, asn1Spec=v2c.Message())
            pdu = v2c.apiMessage.get_pdu(msg)
            community = bytes(v2c.apiMessage.get_community(msg))
            request_id = int(v2c.apiPDU.get_request_id(pdu))
            req_oids = [
                tuple(int(x) for x in oid) for oid, _ in v2c.apiPDU.get_varbinds(pdu)
            ]
        except Exception:  # noqa: BLE001 - a broken request is simply ignored
            return
        kind = {
            v2c.GetRequestPDU.tagSet: "get",
            v2c.GetNextRequestPDU.tagSet: "getnext",
            v2c.GetBulkRequestPDU.tagSet: "getbulk",
        }.get(pdu.tagSet, "other")
        record = KitRequest(
            pdu=kind,
            oids=tuple(".".join(map(str, o)) for o in req_oids),
            request_id=request_id,
            received_at=self._loop.time(),
            community_ok=community == self.community.encode(),
        )
        if kind == "getbulk":
            record.non_repeaters = int(v2c.apiBulkPDU.get_non_repeaters(pdu))
            record.max_repetitions = int(v2c.apiBulkPDU.get_max_repetitions(pdu))
        self.requests.append(record)
        if not record.community_ok or kind == "other":
            return  # like the real device: silence

        varbinds: list[tuple[tuple[int, ...], Any]]
        if kind == "get":
            varbinds = [(oid, self._get(oid)) for oid in req_oids]
        elif kind == "getnext":
            varbinds = [self._next(oid) for oid in req_oids]
        else:
            n = max(0, min(record.non_repeaters, len(req_oids)))
            varbinds = [self._next(oid) for oid in req_oids[:n]]
            cursors = list(req_oids[n:])
            for _ in range(max(0, record.max_repetitions)):
                if not cursors:
                    break
                round_ = [self._next(oid) for oid in cursors]
                varbinds.extend(round_)
                cursors = [oid for oid, _ in round_]
                if all(val is rfc1905.endOfMibView for _, val in round_):
                    break

        varbinds = self._spoil_varbinds(varbinds)
        if (
            kind == "getbulk"
            and self.too_big_over is not None
            and record.max_repetitions > self.too_big_over
        ):
            varbinds = []  # tooBig: no varbinds
            replies = [("main", self._encode(request_id, [], None, 1, 0))]
        else:
            replies = self._encode_replies(request_id, varbinds)
        record.answer_varbinds = len(varbinds)
        record.answer_bytes = max((len(data) for _, data in replies), default=0)
        delay = self.delay if self.variant == "slow" else 0.0
        handle = self._loop.call_later(delay, self._send, record, replies, addr)
        self._pending.add(handle)

    def _spoil_varbinds(self, varbinds: list) -> list:
        if self.variant != "garbage":
            return varbinds
        mode = self.garbage_mode
        if mode == "too_many_varbinds":
            return varbinds + varbinds
        if mode == "wrong_oid":
            return [(oid + (99,), val) for oid, val in varbinds]
        if mode == "wrong_type":
            uptime = _oid_tuple(f"{SYS}.3.0")
            return [
                (oid, v2c.OctetString(b"not-ticks")) if oid == uptime else (oid, val)
                for oid, val in varbinds
            ]
        if mode == "non_utf8":
            texts = {_oid_tuple(f"{SYS}.1.0"), _oid_tuple(f"{SYS}.5.0")}
            return [
                (oid, v2c.OctetString(b"\xff\xfeTL-\x00SG\xc3(3424\x1b[31m"))
                if oid in texts
                else (oid, val)
                for oid, val in varbinds
            ]
        if mode == "varbind_flood":
            return [(_oid_tuple(f"{SYS}.3.0"), v2c.Integer(1))] * 800
        if mode == "big_values":
            return [
                (oid, v2c.OctetString(b"y" * 1010))
                if isinstance(val, v2c.OctetString)
                else (oid, val)
                for oid, val in varbinds
            ]
        if mode == "huge_value":
            return [
                (oid, v2c.OctetString(b"x" * 4000))
                if isinstance(val, v2c.OctetString)
                else (oid, val)
                for oid, val in varbinds
            ]
        return varbinds

    def _encode(
        self,
        request_id: int,
        varbinds: list[tuple[tuple[int, ...], Any]],
        community: bytes | None = None,
        error_status: int = 0,
        error_index: int = 0,
    ) -> bytes:
        rsp = v2c.ResponsePDU()
        v2c.apiPDU.set_defaults(rsp)
        v2c.apiPDU.set_request_id(rsp, request_id)
        v2c.apiPDU.set_error_status(rsp, error_status)
        v2c.apiPDU.set_error_index(rsp, error_index)
        v2c.apiPDU.set_varbinds(
            rsp, [(v2c.ObjectIdentifier(oid), val) for oid, val in varbinds]
        )
        out = v2c.Message()
        v2c.apiMessage.set_defaults(out)
        v2c.apiMessage.set_community(
            out, community if community is not None else self.community.encode()
        )
        v2c.apiMessage.set_pdu(out, rsp)
        return encoder.encode(out)

    def _encode_replies(
        self, request_id: int, varbinds: list
    ) -> list[tuple[str, bytes]]:
        """Return [(socket, datagram)]; socket is "main" or "other"."""
        good = self._encode(request_id, varbinds)
        if self.variant != "garbage":
            return [("main", good)]
        mode = self.garbage_mode
        wrong_id = self._encode((request_id + 1) % 2**31, varbinds)
        replies: dict[str, list[tuple[str, bytes]]] = {
            "malformed": [("main", b"\x30\x82\xff\xff\x02\x01\x01garbage-not-ber")],
            "truncated": [("main", good[: len(good) // 2])],
            "oversized": [("main", b"\x30" + b"\x00" * 40_000)],
            "negative_counter": [
                (
                    "main",
                    good.replace(b"\x41\x01\x00", b"\x41\x01\xff").replace(
                        b"\x41\x01\x01", b"\x41\x01\xff"
                    ),
                )
            ],
            "wrong_request_id": [("main", wrong_id)],
            "wrong_request_id_then_ok": [("main", wrong_id), ("main", good)],
            "wrong_source": [("other", good)],
            "wrong_source_then_ok": [("other", good), ("main", good)],
            "wrong_community_reply": [
                ("main", self._encode(request_id, varbinds, b"other"))
            ],
            "error_status": [("main", self._encode(request_id, varbinds, None, 5, 1))],
            "malformed_then_ok": [("main", b"\x30\x03\x02\x01"), ("main", good)],
        }
        return replies.get(mode, [("main", good)])

    def _send(
        self, record: KitRequest, replies: list[tuple[str, bytes]], addr: Any
    ) -> None:
        assert self._loop is not None
        for sock, data in replies:
            transport = (
                self._proto.transport if sock == "main" and self._proto else self._other
            )
            if transport is not None and not transport.is_closing():
                transport.sendto(data, addr)
        record.answered_at = self._loop.time()


@asynccontextmanager
async def running_switch(
    variant: str = "tl_sg3424", **kwargs: Any
) -> AsyncIterator[SimulatedSwitch]:
    """Start a simulated switch for the duration of an ``async with`` block."""
    kit = SimulatedSwitch(variant=variant, **kwargs)
    await kit.start()
    try:
        yield kit
    finally:
        await kit.stop()
