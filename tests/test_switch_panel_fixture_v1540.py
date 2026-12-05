"""Switch package 6: the panel's switch samples are real mesh snapshots.

The frontend tests (``frontend/topology/src/switch/switch.test.mjs``) and the
dev page (``?switchmock=<scenario>``) read ``switchFixture.json``. It is not
written by hand: this test builds the mesh snapshot of the fleet in
``tests/mesh_switch_kit.py`` with ``topology_mesh.build_mesh_snapshot`` (the
code the panel's snapshot route runs) and compares it with the checked-in
file, one snapshot per scenario:

* ``anchored``: the switch MAC is in the gateway's address table on lan2
  (observed uplink, switch port 1 entered for the gateway), AP1 entered on
  port 2 (configured), AP2 only behind lan2 (inferred, port unknown);
* ``conflict``: as above, plus contradictions — the owner names lan3 for the
  switch, AP1 entered on a port without link, AP3 entered on a 100 Mbit port
  while LLDP sees it on gateway port lan4;
* ``unreachable``: the last switch poll failed (port values unknown);
* ``unanchored``: nothing places the switch (no gateway edge, "Anschluss
  unbekannt"), the inferred switch on lan2 stays next to it;
* ``configured_gateway``: the same, but the owner entered lan3 (configured
  uplink, speed contradiction);
* ``inferred_only``: no switch entry at all (today's inferred switch).

1.57.0 (port assignment from the switch's MAC table, contract 7.12):

* ``fdb_direct``: the MAC table puts the gateway on port 1 (uplink), AP1 on
  port 2 as entered ("gemessen, bestätigt Eintragung"), AP2 on port 4 with
  no entry (measured edge) and, on port 3, the gateway's known client plus
  two MACs without a client node (the lease-only wired client and an unknown
  one: counted only);
* ``fdb_uplink_only``: the owner's case, every router at the uplink port 1:
  no measured router edge, the guessed edges carry ``fdb_seen_at_uplink``;
* ``fdb_conflict``: the owner entered switch port 2 for the gateway (MAC
  table: 1), AP1 on port 3 (MAC table: 4) and AP3 on port 4 (MAC table:
  the uplink).

Addresses are documentation addresses of the kit; no real device.

Regenerate after a deliberate change of the topology output::

    SWITCH_WRITE_FIXTURE=1 python -m pytest tests/test_switch_panel_fixture_v1540.py
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import mesh_switch_kit as kit
import pytest

from custom_components.openwrt_router import topology_mesh

FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "openwrt_router"
    / "frontend"
    / "topology"
    / "src"
    / "switch"
    / "switchFixture.json"
)

E = kit.ENTRY_IDS
OTHER_MAC = "c0:4a:00:99:99:99"
OTHER_HOST = "192.0.2.99"


@pytest.fixture(autouse=True)
def _fresh_role_memory(monkeypatch):
    monkeypatch.setattr(topology_mesh, "_GATEWAY_MEMORY", {})


def _mesh(entries: list[Any]) -> dict[str, Any]:
    snap = topology_mesh.build_mesh_snapshot(kit.fake_hass(entries))
    snap["generated_at"] = "2026-11-30T10:00:00+00:00"
    return snap


def _unplaced_snapshot() -> dict[str, Any]:
    """A switch whose MACs and address no gateway table knows."""
    snap = kit.switch_snapshot(bridge_mac=OTHER_MAC, host=OTHER_HOST)
    snap["ports"][0]["mac"] = None
    return snap


UNKNOWN_MAC = "02:00:00:00:ee:01"  # neither router nor known client


def _fdb_entry(table: dict[str, int], options: dict[str, Any]) -> Any:
    """A loaded switch entry whose coordinator holds a valid MAC table round."""
    snap = kit.switch_snapshot()
    per_port: dict[str, int] = {}
    for idx in table.values():
        per_port[str(idx)] = per_port.get(str(idx), 0) + 1
    snap["fdb"] = {
        "supported": True,
        "status": "ok",
        "polled_at": "2026-11-30T09:59:00+00:00",
        "valid": True,
        "rows": len(table),
        "macs": len(table),
        "unmapped": 0,
        "ambiguous": 0,
        "pages": 1,
        "per_port": per_port,
        "busiest_if_index": None,
    }
    entry = kit.switch_entry(snapshot=snap, options=options)
    entry.runtime_data.switch_coordinator.fdb_table = lambda: dict(table)
    return entry


def _scenarios() -> dict[str, dict[str, Any]]:
    routers = kit.router_entries
    return {
        "anchored": _mesh(
            [
                *routers(),
                kit.switch_entry(
                    options={"switch_port_map": {E[kit.GW]: 1, E[kit.AP1]: 2}}
                ),
            ]
        ),
        "conflict": _mesh(
            [
                *routers(),
                kit.switch_entry(
                    options={
                        "switch_port_map": {E[kit.GW]: 1, E[kit.AP1]: 6, E[kit.AP3]: 3},
                        "switch_gateway_port": "lan3",
                    }
                ),
            ]
        ),
        "unreachable": _mesh(
            [
                *routers(),
                kit.switch_entry(
                    snapshot=kit.switch_snapshot(reachable=False),
                    options={"switch_port_map": {E[kit.AP1]: 2}},
                ),
            ]
        ),
        "unanchored": _mesh(
            [
                *routers(),
                kit.switch_entry(
                    snapshot=_unplaced_snapshot(),
                    host=OTHER_HOST,
                    options={"switch_port_map": {E[kit.AP1]: 2}},
                ),
            ]
        ),
        "configured_gateway": _mesh(
            [
                *routers(),
                kit.switch_entry(
                    snapshot=_unplaced_snapshot(),
                    host=OTHER_HOST,
                    options={
                        "switch_port_map": {E[kit.GW]: 1, E[kit.AP1]: 2},
                        "switch_gateway_port": "lan3",
                    },
                ),
            ]
        ),
        "inferred_only": _mesh(routers()),
        "fdb_direct": _mesh(
            [
                *routers(),
                _fdb_entry(
                    {
                        kit.GW: 1,
                        kit.AP1: 2,
                        kit.AP1_WIFI_CLIENT: 2,
                        kit.GW_WIFI_CLIENT: 3,
                        kit.WIRED_CLIENT: 3,
                        UNKNOWN_MAC: 3,
                        kit.AP2: 4,
                    },
                    {"switch_port_map": {E[kit.GW]: 1, E[kit.AP1]: 2}},
                ),
            ]
        ),
        "fdb_uplink_only": _mesh(
            [
                *routers(),
                _fdb_entry(
                    {
                        kit.GW: 1,
                        kit.AP1: 1,
                        kit.AP2: 1,
                        kit.AP3: 1,
                        kit.WIRED_CLIENT: 3,
                    },
                    {},
                ),
            ]
        ),
        "fdb_conflict": _mesh(
            [
                *routers(),
                _fdb_entry(
                    {kit.GW: 1, kit.AP1: 4, kit.AP3: 2},
                    {
                        "switch_port_map": {
                            E[kit.GW]: 2,
                            E[kit.AP1]: 3,
                            E[kit.AP3]: 4,
                        }
                    },
                ),
            ]
        ),
    }


def _text() -> str:
    return json.dumps(_scenarios(), indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def test_fixture_is_current() -> None:
    text = _text()
    if os.environ.get("SWITCH_WRITE_FIXTURE") == "1":
        FIXTURE.write_text(text, encoding="utf-8")
    assert FIXTURE.read_text(encoding="utf-8") == text, (
        "switchFixture.json is out of date; regenerate with SWITCH_WRITE_FIXTURE=1"
    )


def test_scenarios_cover_every_line_style_and_state() -> None:
    """The samples the frontend tests rely on really contain each case."""
    snaps = _scenarios()

    def switch_edges(name: str) -> list[dict[str, Any]]:
        return [e for e in snaps[name]["edges"] if "switch" in e["id"]]

    provenances = {
        (e.get("attributes") or {}).get("provenance") for e in switch_edges("conflict")
    }
    assert provenances == {"observed", "configured", "inferred"}
    reasons = {
        c["reason"]
        for e in switch_edges("conflict")
        for c in (e["attributes"].get("conflict") or [])
    }
    assert reasons == {
        "gateway_port_differs",
        "port_down_router_online",
        "replaces_observed_uplink",
        "speed_mismatch",
    }
    unreachable = next(n for n in snaps["unreachable"]["nodes"] if n.get("managed"))
    assert unreachable["attributes"]["reachable"] is False
    assert all(p["oper_up"] is None for p in unreachable["attributes"]["ports"])
    assert not any(e["to"] == kit.SW_NODE for e in snaps["unanchored"]["edges"]), (
        "unanchored: no gateway edge into the managed switch"
    )
    gw = next(e for e in snaps["configured_gateway"]["edges"] if e["to"] == kit.SW_NODE)
    assert gw["attributes"]["provenance"] == "configured"
    assert not any(n.get("managed") for n in snaps["inferred_only"]["nodes"])

    # 1.57.0: the MAC table scenarios.
    def trunk(name: str, rid: str) -> dict[str, Any] | None:
        return next(
            (
                e
                for e in snaps[name]["edges"]
                if e["id"] == f"{kit.SW_NODE}--trunk--{rid}"
            ),
            None,
        )

    def switch_node(name: str) -> dict[str, Any]:
        return next(n for n in snaps[name]["nodes"] if n.get("managed"))

    ap1 = trunk("fdb_direct", kit.AP1)["attributes"]
    assert ap1["provenance"] == "observed" and ap1["configured_matches"] is True
    ap2 = trunk("fdb_direct", kit.AP2)["attributes"]
    assert ap2["detection_method"] == "switch_fdb" and ap2["switch_port"] == 4
    ports = {p["if_index"]: p for p in switch_node("fdb_direct")["attributes"]["ports"]}
    assert ports[1]["uplink"] is True
    assert ports[3]["clients"] == [f"client:{kit.GW_WIFI_CLIENT}"]
    assert ports[3]["unknown_mac_count"] == 2
    assert ports[2]["clients"] == []  # AP1's own WiFi client
    # 1.57.2: the wired NAS is named from the gateway's DHCP lease.
    assert ports[3]["devices"] == [
        {"name": "nas", "ip": "192.0.2.50"},
        {"name": "phone", "ip": "192.0.2.51", "client": f"client:{kit.GW_WIFI_CLIENT}"},
    ]
    assert ports[1]["devices"] == []
    assert switch_node("fdb_direct")["attributes"]["fdb_status"] == "ok"

    assert not any(
        (e.get("attributes") or {}).get("detection_method") == "switch_fdb"
        for e in snaps["fdb_uplink_only"]["edges"]
    )
    seen = {
        c["reason"]
        for e in switch_edges("fdb_uplink_only")
        for c in (e["attributes"].get("conflict") or [])
    }
    assert seen == {"fdb_seen_at_uplink"}

    reasons = {
        c["reason"]
        for e in switch_edges("fdb_conflict")
        for c in (e["attributes"].get("conflict") or [])
    }
    assert {"uplink_port_differs", "fdb_port_differs", "fdb_seen_at_uplink"} <= reasons


def test_no_secret_in_fixture() -> None:
    """The community never reaches the topology, so never the sample file."""
    text = _text()
    assert "secret-community" not in text
    assert "community" not in text
    # documentation addresses only (RFC 5737); SNMP OIDs are longer and skipped
    allowed = ("192.0.2.", "198.51.100.", "203.0.113.")
    for ip in re.findall(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])", text):
        assert ip.startswith(allowed), ip
