"""1.57.0 (package P0): the measured shape of the TL-SG3424's MAC table.

``tests/fixtures/tl_sg3424_fdb_v1570.json`` holds the private MAC address
table in the shape measured read-only on 2026-12-04 (plan
``docs/plans/2026-12-04-switch-port-assignment.md``, section 3.3): rows per
port and per VLAN, MACs in two VLANs, the port text ``PORTn``. Every MAC is a
locally administered replacement. These tests pin that shape and what the
simulated switch (variant ``tl_sg3424_measured``) answers from it.
"""

from __future__ import annotations

import re
from collections import Counter

from tests.snmp_switch_kit import (
    FDB_AGING,
    FDB_ENTRY,
    FDB_FIXTURE,
    FDB_PORT_COLUMN,
    KIT_COMMUNITY,
    SimulatedSwitch,
    build_oid_table,
    fdb_index,
    load_fdb_fixture,
)

MAC_RE = re.compile(r"\b([0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}\b")


def _oid(text: str) -> tuple[int, ...]:
    return tuple(int(p) for p in text.split("."))


def test_distribution_is_the_measured_one() -> None:
    rows = load_fdb_fixture()["rows"]
    assert len(rows) == 78
    macs = Counter(mac for mac, _vlan, _port in rows)
    assert len(macs) == 75
    assert sum(1 for count in macs.values() if count == 2) == 3
    # a MAC in two VLANs stays on one port; no MAC on two ports
    ports_of: dict[str, set[str]] = {}
    for mac, _vlan, port in rows:
        ports_of.setdefault(mac, set()).add(port)
    assert all(len(ports) == 1 for ports in ports_of.values())
    per_port = Counter(port for _mac, _vlan, port in rows)
    assert per_port == {
        "PORT2": 66,
        "PORT11": 4,
        "PORT10": 3,
        "PORT4": 1,
        "PORT8": 1,
        "PORT9": 1,
        "PORT13": 1,
        "PORT14": 1,
    }
    per_vlan = Counter(vlan for _mac, vlan, _port in rows)
    assert per_vlan == {1: 1, 10: 72, 20: 1, 30: 3, 40: 1}


def test_every_mac_is_a_locally_administered_replacement() -> None:
    data = load_fdb_fixture()
    macs = {mac for mac, _vlan, _port in data["rows"]}
    macs |= {data["gateway_mac"], *data["router_macs"]}
    for mac in macs:
        first = int(mac.split(":")[0], 16)
        assert first & 0x02, mac  # locally administered
        assert not first & 0x01, mac  # unicast
    # the gateway and every router of the kit sit on the uplink, port 2
    port_of = {mac: port for mac, _vlan, port in data["rows"]}
    assert data["gateway_mac"] in data["router_macs"]
    assert {port_of[mac] for mac in data["router_macs"]} == {"PORT2"}


def test_fixture_holds_no_secret_and_no_address() -> None:
    text = FDB_FIXTURE.read_text(encoding="utf-8")
    assert KIT_COMMUNITY not in text
    assert "community" not in text
    assert not re.search(
        r"(?<![\d.])(\d{1,3}\.){3}\d{1,3}(?![\d.])",
        text.replace("1.3.6.1.4.1.11863.1.1.3.2.3.2.2.1", ""),
    )
    data = load_fdb_fixture()
    assert set(data) == {"_source", "aging_s", "gateway_mac", "router_macs", "rows"}
    # only replacement MACs (02:...) in the whole file
    for match in MAC_RE.finditer(text):
        assert match.group(0).startswith("02:"), match.group(0)


def test_kit_answers_the_table_with_a_seven_part_index() -> None:
    table = build_oid_table("tl_sg3424_measured")
    data = load_fdb_fixture()
    assert int(table[_oid(FDB_AGING)]) == 300
    for mac, vlan, port in data["rows"]:
        index = fdb_index(mac, vlan)
        assert bytes(table[_oid(f"{FDB_ENTRY}.1.{index}")].asOctets()) == bytes(
            int(p, 16) for p in mac.split(":")
        )
        assert int(table[_oid(f"{FDB_ENTRY}.2.{index}")]) == vlan
        assert bytes(table[_oid(f"{FDB_ENTRY}.3.{index}")].asOctets()) == port.encode()
        assert int(table[_oid(f"{FDB_ENTRY}.4.{index}")]) == 1
        assert int(table[_oid(f"{FDB_ENTRY}.5.{index}")]) == 1
    column = [
        k for k in table if k[: len(_oid(FDB_PORT_COLUMN))] == _oid(FDB_PORT_COLUMN)
    ]
    assert len(column) == 78
    assert all(len(k) - len(_oid(FDB_PORT_COLUMN)) == 7 for k in column)
    # no column .6: the next object after the table lies outside it
    other = build_oid_table("tl_sg3424")
    assert not any(k[: len(_oid(FDB_ENTRY))] == _oid(FDB_ENTRY) for k in other)


def test_kit_walks_the_column_across_page_boundaries() -> None:
    """GETNEXT from any row of the port column gives the next row in order."""
    kit = SimulatedSwitch(variant="tl_sg3424_measured")
    base = _oid(FDB_PORT_COLUMN)
    expected = sorted(k for k in kit.table if k[: len(base)] == base)
    seen: list[tuple[int, ...]] = []
    cursor = base
    while True:
        oid, _value = kit._next(cursor)
        if oid[: len(base)] != base:
            break
        seen.append(oid)
        cursor = oid
    assert seen == expected
    # resuming after row 32 and 64 (the page boundaries) continues in order
    assert kit._next(expected[31])[0] == expected[32]
    assert kit._next(expected[63])[0] == expected[64]
    assert kit._next(expected[-1])[0][: len(base)] != base
