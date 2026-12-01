"""1.55.0 (package W0): the measured private objects of the TL-SG3424.

``tests/fixtures/tl_sg3424_private_v1550.json`` holds the objects the switch
warnings read, copied from read-only dumps of the owner's switch (plan
``docs/plans/2026-12-01-switch-warnungen.md``, section 3). These tests pin
what the simulated switch (``tests/snmp_switch_kit.py``, variant
``tl_sg3424_measured``) answers from it, and that nothing private is in it:
no MAC address, no IP address, no community.
"""

from __future__ import annotations

import re

from pysnmp.proto.api import v2c

from tests.snmp_switch_kit import (
    IFX_ENTRY,
    KIT_COMMUNITY,
    LD_PORT_ENTRY,
    PRIVATE_FIXTURE,
    STORM_ENTRY,
    TPLINK,
    build_oid_table,
    load_private_fixture,
)

ALLOWED_PREFIXES = (
    f"{TPLINK}.2.1.5.",  # loopbackDetection
    f"{TPLINK}.4.1.1.",  # stpEnable, rstpEnable, mstpEnable
    f"{TPLINK}.4.1.3.",  # stpEnableStatus, stpMode, stpTopologyChangeCounter
    f"{TPLINK}.6.2.2.",  # stormControl
    f"{TPLINK}.8.4.",  # dosPrevention
    "1.3.6.1.2.1.17.2.4.0",  # dot1dStpTopChanges
)
LD_ON_PORTS = {8, 9, *range(12, 25)}  # measured: loopback detection per port


def _oid(text: str) -> tuple[int, ...]:
    return tuple(int(p) for p in text.split("."))


def test_fixture_holds_nothing_private() -> None:
    text = PRIVATE_FIXTURE.read_text(encoding="utf-8")
    # no MAC address in any notation, no dotted IPv4 address, no community
    assert not re.search(r"\b([0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}\b", text)
    assert not re.search(r"\b0x[0-9a-fA-F]{12}\b", text)
    assert not re.search(r"(?<![\d.])(\d{1,3}\.){3}\d{1,3}(?![\d.])", text)
    assert KIT_COMMUNITY not in text
    assert "community" not in text.replace("no community", "")
    data = load_private_fixture()
    assert set(data) == {"_source", "objects", "packet_counters"}
    for oid in data["objects"]:
        assert oid.startswith(ALLOWED_PREFIXES), oid
    # no MAC address table (package C is not part of 1.55.0)
    assert not any(oid.startswith(f"{TPLINK}.2.3.") for oid in data["objects"])


def test_measured_protection_values() -> None:
    table = build_oid_table("tl_sg3424_measured")
    tp = TPLINK
    assert int(table[_oid(f"{tp}.2.1.5.1.0")]) == 1  # LD global on
    assert int(table[_oid(f"{tp}.2.1.5.2.0")]) == 30  # interval s
    assert int(table[_oid(f"{tp}.2.1.5.3.0")]) == 3  # recovery intervals
    on = {n for n in range(1, 25) if int(table[_oid(f"{LD_PORT_ENTRY}.2.{n}")]) == 1}
    assert on == LD_ON_PORTS
    mode = {n for n in range(1, 25) if int(table[_oid(f"{LD_PORT_ENTRY}.3.{n}")])}
    assert mode == LD_ON_PORTS  # port based where on
    for n in range(1, 25):
        assert int(table[_oid(f"{LD_PORT_ENTRY}.4.{n}")]) == 0  # recover auto
        for column in (5, 6, 7):  # Loop/Block/LagState
            value = table[_oid(f"{LD_PORT_ENTRY}.{column}.{n}")]
            assert isinstance(value, v2c.OctetString)
            assert bytes(value) == b"---"
        for column in (2, 3, 4):  # storm control off
            assert int(table[_oid(f"{STORM_ENTRY}.{column}.{n}")]) == 0
    for oid in ("4.1.1.1.0", "4.1.1.2.0", "4.1.1.3.0", "4.1.3.1.0", "4.1.3.2.0"):
        assert int(table[_oid(f"{tp}.{oid}")]) == 0  # STP off, mode 0
    assert int(table[_oid(f"{tp}.8.4.1.1.0")]) == 0  # DoS off
    names = [bytes(table[_oid(f"{tp}.8.4.2.1.1.2.{n}")]).decode() for n in range(1, 9)]
    assert names[0] == "Land Attack" and len(names) == 8
    top_changes = table[_oid("1.3.6.1.2.1.17.2.4.0")]
    assert isinstance(top_changes, v2c.Counter32) and int(top_changes) == 0


def test_measured_packet_counters_and_normal_level() -> None:
    """The two samples are ~30 s apart; the normal level is ~20 pkt/s."""
    table = build_oid_table("tl_sg3424_measured")
    samples = load_private_fixture()["packet_counters"]
    first = samples["a"]["ifHCInBroadcastPkts"]
    assert int(table[_oid(f"{IFX_ENTRY}.9.2")]) == first["2"][1]
    assert isinstance(table[_oid(f"{IFX_ENTRY}.9.2")], v2c.Counter64)
    assert isinstance(table[_oid(f"{IFX_ENTRY}.3.2")], v2c.Counter32)
    second = samples["b"]["ifHCInBroadcastPkts"]
    delta = {int(k): second[k][1] - first[k][1] for k in first}
    assert delta[2] == 601  # uplink port: ~20 broadcast/s
    assert all(d >= 0 for d in delta.values())
    assert max(d for k, d in delta.items() if k != 2) <= 67  # <= ~2.3/s


def test_other_variants_have_no_private_objects() -> None:
    for variant in ("tl_sg3424", "no_ifx"):
        table = build_oid_table(variant)
        assert not any(oid[: len(_oid(TPLINK))] == _oid(TPLINK) for oid in table)
    assert _oid(f"{IFX_ENTRY}.9.1") in build_oid_table("tl_sg3424")
    assert _oid(f"{IFX_ENTRY}.9.1") not in build_oid_table("no_ifx")
