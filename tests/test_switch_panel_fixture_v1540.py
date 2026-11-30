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


def test_no_secret_in_fixture() -> None:
    """The community never reaches the topology, so never the sample file."""
    text = _text()
    assert "secret-community" not in text
    assert "community" not in text
    # documentation addresses only (RFC 5737); SNMP OIDs are longer and skipped
    allowed = ("192.0.2.", "198.51.100.", "203.0.113.")
    for ip in re.findall(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])", text):
        assert ip.startswith(allowed), ip
