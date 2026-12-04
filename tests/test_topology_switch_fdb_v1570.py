"""1.57.0 (package P4): port assignment from the switch's own MAC table.

Rules: docs/plans/2026-12-04-switch-port-assignment.md sections 6.3-6.7 and
contract 7.12 in docs/plans/2026-11-30-managed-switch.md. Pure topology
logic plus the mesh wiring; replacement MACs only (local-admin ``02:``/``aa:``).
"""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest

from custom_components.openwrt_router import topology_mesh
from custom_components.openwrt_router.switch_fdb import FDB_HOLD_S, FdbAssembler
from tests import mesh_switch_kit as kit
from tests.test_topology_switch import (
    AP1,
    AP2,
    AP3,
    GW,
    LAN2,
    SID,
    base_nodes,
    by_id,
    client_edge,
    gw_edge,
    inferred_switch,
    lldp_edge,
    run,
    snapshot,
    switch,
)

GW_LAN = "aa:00:00:00:10:01"  # a second MAC of the gateway (LAN bridge)
C_WIRED = "02:00:00:00:c0:01"  # wired client, DHCP lease on the gateway
C_AP1 = "02:00:00:00:c0:02"  # WiFi client of AP1
C_AP2 = "02:00:00:00:c0:03"  # WiFi client of AP2
UNKNOWN = "02:00:00:00:ee:01"  # neither router nor known client
ROUTER_MACS = {
    GW: frozenset({GW, GW_LAN}),
    AP1: frozenset({AP1}),
    AP2: frozenset({AP2}),
    AP3: frozenset({AP3}),
}


def client_node(mac: str) -> dict[str, Any]:
    return {
        "id": f"client:{mac}",
        "type": "client",
        "label": mac,
        "inferred": False,
        "attributes": {"mac": mac},
    }


def scene(
    *,
    with_inferred: bool = True,
) -> tuple[list[dict], list[dict]]:
    """Gateway with AP1/AP2 measured on lan2 (unmanaged switch inferred)."""
    nodes = base_nodes()
    edges = [gw_edge(AP1, "lan2", "fdb"), gw_edge(AP2, "lan2", "fdb")]
    if with_inferred:
        node, inferred = inferred_switch("lan2", [AP1, AP2])
        nodes.append(node)
        edges = inferred
    edges.append(gw_edge(AP3, "lan3", "fdb"))
    for mac, parent in ((C_WIRED, GW), (C_AP1, AP1), (C_AP2, AP2)):
        nodes.append(client_node(mac))
        edges.append(client_edge(parent, mac))
    return nodes, edges


PARENTS = {f"client:{C_WIRED}": GW, f"client:{C_AP1}": AP1, f"client:{C_AP2}": AP2}


def measured_run(
    fdb: dict[str, int] | None,
    *,
    nodes: list[dict] | None = None,
    edges: list[dict] | None = None,
    port_map: dict[str, int] | None = None,
    extra_switches: list[dict] | None = None,
) -> Any:
    if nodes is None or edges is None:
        nodes, edges = scene()
    item = switch(port_map=port_map)
    if fdb is not None:
        item["fdb"] = fdb
    from custom_components.openwrt_router.topology_switch import (
        build_switch_topology,
    )

    return build_switch_topology(
        nodes,
        edges,
        gateway_id=GW,
        gateway_fdb=LAN2,
        gateway_trunk_map=None,
        switches=[item, *(extra_switches or [])],
        router_macs=ROUTER_MACS,
        client_parents=PARENTS,
    )


def sw_node(result: Any, sid: str = SID) -> dict[str, Any]:
    return by_id(result.nodes)[sid]


def ports_of(result: Any, sid: str = SID) -> dict[int, dict[str, Any]]:
    return {p["if_index"]: p for p in sw_node(result, sid)["attributes"]["ports"]}


def trunk(result: Any, rid: str, sid: str = SID) -> dict[str, Any] | None:
    return by_id(result.edges).get(f"{sid}--trunk--{rid}")


def not_measured(edge: dict[str, Any] | None) -> bool:
    """No measured edge: none at all, or today's inferred one."""
    return edge is None or edge["attributes"]["provenance"] == "inferred"


def reasons(edge: dict[str, Any] | None) -> list[str]:
    assert edge is not None
    return [c["reason"] for c in edge["attributes"]["conflict"] or []]


# --- uplink and routers ----------------------------------------------------------------


def test_all_routers_at_uplink_no_router_edge() -> None:
    """The owner's case: every router stands at the uplink port 2."""
    fdb = {GW: 2, GW_LAN: 2, AP1: 2, AP2: 2, AP3: 2, C_WIRED: 4}
    result = measured_run(fdb)
    node = sw_node(result)
    attrs = node["attributes"]
    assert attrs["uplink_if_index"] == 2
    assert attrs["uplink_provenance"] == "observed"
    assert attrs["hints"] == []
    ports = ports_of(result)
    assert ports[2]["uplink"] is True and ports[2]["clients"] == []
    assert ports[2]["unknown_mac_count"] is None
    assert all(p["routers_observed"] == [] for p in ports.values())
    for edge in result.edges:
        assert edge["attributes"].get("detection_method") != "switch_fdb"
        if edge.get("from") == SID:
            assert edge["attributes"]["provenance"] != "observed"
    # The anchor edge gets the measured switch port.
    gw = by_id(result.edges)[f"{GW}--switch--{SID}"]
    assert gw["attributes"]["switch_port"] == 2
    assert gw["attributes"]["switch_port_provenance"] == "observed"
    assert attrs["uplink"]["switch_port"] == 2
    # Routers the gateway table puts behind the switch stay inferred, but the
    # MAC table contradicts that: they are in front of the switch.
    for rid in (AP1, AP2):
        edge = trunk(result, rid)
        assert edge["attributes"]["provenance"] == "inferred"
        assert reasons(edge) == ["fdb_seen_at_uplink"]
        assert edge["attributes"]["conflict"][0]["uplink"] == 2


def test_router_direct_on_port_observed() -> None:
    result = measured_run({GW: 2, AP1: 5})
    edge = trunk(result, AP1)
    assert edge is not None
    attrs = edge["attributes"]
    assert attrs["detection_method"] == "switch_fdb"
    assert attrs["provenance"] == "observed"
    assert attrs["switch_port"] == 5
    assert attrs["conflict"] is None
    assert "configured_matches" not in attrs
    assert edge["inferred"] is False
    # The inferred trunk edge behind the gateway port is replaced.
    ids = {e["id"] for e in result.edges}
    assert f"switch:{GW}:lan2--trunk--{AP1}" not in ids
    assert ports_of(result)[5]["routers_observed"] == [AP1]
    assert ports_of(result)[5]["routers"] == []
    # AP2 (not in the table) keeps today's inferred edge, without conflict.
    ap2 = trunk(result, AP2)
    assert ap2["attributes"]["provenance"] == "inferred"
    assert ap2["attributes"]["conflict"] is None


def test_endpoint_on_port_listed() -> None:
    result = measured_run({GW: 2, C_WIRED: 4, UNKNOWN: 4, C_AP2: 6})
    ports = ports_of(result)
    assert ports[4]["clients"] == [f"client:{C_WIRED}"]
    assert ports[4]["unknown_mac_count"] == 1
    assert ports[6]["clients"] == [f"client:{C_AP2}"]
    assert ports[7]["clients"] == [] and ports[7]["unknown_mac_count"] == 0
    # No new MAC anywhere in the output: only existing node ids.
    text = json.dumps(sw_node(result))
    assert UNKNOWN not in text


def test_wifi_clients_of_router_on_same_port_not_endpoints() -> None:
    result = measured_run({GW: 2, AP1: 5, C_AP1: 5, C_AP2: 5})
    ports = ports_of(result)
    # C_AP1 belongs to AP1 on the same port; C_AP2's router is elsewhere.
    assert ports[5]["clients"] == [f"client:{C_AP2}"]
    assert ports[5]["unknown_mac_count"] == 0
    # The same holds for a router the owner entered on that port.
    result = measured_run({GW: 2, C_AP1: 5}, port_map={AP1: 5})
    assert ports_of(result)[5]["clients"] == []


def test_uplink_configured_wins_conflict() -> None:
    result = measured_run({GW: 2, AP1: 5}, port_map={GW: 3})
    attrs = sw_node(result)["attributes"]
    assert attrs["uplink_if_index"] == 3
    assert attrs["uplink_provenance"] == "configured"
    gw = by_id(result.edges)[f"{GW}--switch--{SID}"]
    assert gw["attributes"]["switch_port"] == 3
    assert gw["attributes"]["switch_port_provenance"] == "configured"
    conflict = [
        c for c in gw["attributes"]["conflict"] if c["reason"] == "uplink_port_differs"
    ]
    assert conflict == [
        {"reason": "uplink_port_differs", "observed": 2, "configured": 3}
    ]
    assert attrs["uplink"]["conflict"] == gw["attributes"]["conflict"]
    ports = ports_of(result)
    assert ports[3]["uplink"] is True and ports[2]["uplink"] is False


def test_uplink_conflict_observed_port_is_no_router_port() -> None:
    """Review P1-1: the observed uplink stays an uplink on a conflict.

    GW and AP1 both stand at port 2, the owner entered port 3 for the gateway.
    Port 2 carries the gateway's MACs, so AP1 is behind the uplink there and
    must not get a measured edge on port 2.
    """
    result = measured_run({GW: 2, AP1: 2, C_WIRED: 2}, port_map={GW: 3})
    edge = trunk(result, AP1)
    assert not_measured(edge)
    assert all(
        e["attributes"].get("detection_method") != "switch_fdb" for e in result.edges
    )
    assert "fdb_seen_at_uplink" in reasons(edge)
    ports = ports_of(result)
    assert ports[2]["routers_observed"] == []
    # Both uplink ports report no devices and no MAC count.
    for idx in (2, 3):
        assert ports[idx]["clients"] == [] and ports[idx]["unknown_mac_count"] is None
    attrs = sw_node(result)["attributes"]
    assert attrs["uplink_if_index"] == 3
    assert attrs["uplink_provenance"] == "configured"


def test_uplink_ambiguous_no_assignment() -> None:
    result = measured_run({GW: 2, GW_LAN: 6, AP1: 5, C_WIRED: 4})
    attrs = sw_node(result)["attributes"]
    assert attrs["uplink_if_index"] is None
    assert attrs["uplink_provenance"] is None
    assert attrs["hints"] == [{"reason": "uplink_ambiguous", "if_indexes": [2, 6]}]
    assert trunk(result, AP1)["attributes"]["provenance"] == "inferred"
    ports = ports_of(result)
    assert all(p["routers_observed"] == [] for p in ports.values())
    # Without an uplink only ports with exactly one MAC report devices.
    assert ports[4]["clients"] == [f"client:{C_WIRED}"]
    gw = by_id(result.edges)[f"{GW}--switch--{SID}"]
    assert gw["attributes"]["switch_port"] is None
    assert gw["attributes"]["switch_port_provenance"] is None


def test_busiest_port_never_uplink() -> None:
    crowd = {f"02:00:00:00:dd:{i:02x}": 7 for i in range(1, 11)}
    crowd[C_AP2] = 7
    result = measured_run({**crowd, AP1: 5, C_WIRED: 4})
    attrs = sw_node(result)["attributes"]
    assert attrs["uplink_if_index"] is None
    assert trunk(result, AP1)["attributes"]["provenance"] == "inferred"
    ports = ports_of(result)
    assert ports[7]["uplink"] is False
    assert ports[7]["clients"] == [] and ports[7]["unknown_mac_count"] is None
    assert ports[4]["clients"] == [f"client:{C_WIRED}"]


# --- merge with the owner's entry (6.7) -------------------------------------------------


def test_configured_equals_observed_matches() -> None:
    result = measured_run({GW: 2, AP1: 5}, port_map={AP1: 5})
    attrs = trunk(result, AP1)["attributes"]
    assert attrs["provenance"] == "observed"
    assert attrs["detection_method"] == "switch_fdb"
    assert attrs["configured_matches"] is True
    assert attrs["switch_port"] == 5
    ports = ports_of(result)
    assert ports[5]["routers"] == [AP1] and ports[5]["routers_observed"] == [AP1]


def test_configured_differs_conflict() -> None:
    result = measured_run({GW: 2, AP1: 6}, port_map={AP1: 5})
    edge = trunk(result, AP1)
    attrs = edge["attributes"]
    assert attrs["provenance"] == "configured"
    assert attrs["detection_method"] == "manual"
    assert attrs["switch_port"] == 5
    assert "configured_matches" not in attrs
    assert {"reason": "fdb_port_differs", "observed": 6, "configured": 5} in attrs[
        "conflict"
    ]
    # A measured edge never replaces an entered one.
    assert sum(1 for e in result.edges if e["to"] == AP1 and e["from"] == SID) == 1


def test_configured_seen_at_uplink_conflict() -> None:
    result = measured_run({GW: 2, AP1: 2}, port_map={AP1: 5})
    attrs = trunk(result, AP1)["attributes"]
    assert attrs["provenance"] == "configured"
    assert {"reason": "fdb_seen_at_uplink", "uplink": 2} in attrs["conflict"]


def test_shared_port_topmost_only() -> None:
    nodes, edges = scene(with_inferred=False)
    # AP2 hangs on AP1 (LLDP from AP1), both measured behind port 5.
    edges = [e for e in edges if e["id"] != f"{GW}--uplink--{AP2}"]
    edges.append(lldp_edge(AP2, "lan2", src=AP1))
    result = measured_run({GW: 2, AP1: 5, AP2: 5}, nodes=nodes, edges=edges)
    assert trunk(result, AP1)["attributes"]["detection_method"] == "switch_fdb"
    assert trunk(result, AP2) is None
    assert by_id(result.edges)[f"{AP1}--uplink--{AP2}"]["from"] == AP1
    assert ports_of(result)[5]["routers_observed"] == [AP1, AP2]
    assert sw_node(result)["attributes"]["hints"] == []
    # No unique topmost router: no edge, hint shared_port.
    nodes, edges = scene(with_inferred=False)
    result = measured_run({GW: 2, AP1: 6, AP3: 6}, nodes=nodes, edges=edges)
    assert not_measured(trunk(result, AP1))
    assert not_measured(trunk(result, AP3))
    assert sw_node(result)["attributes"]["hints"] == [
        {"reason": "shared_port", "if_index": 6, "routers": sorted([AP1, AP3])}
    ]
    assert f"{GW}--uplink--{AP3}" in by_id(result.edges)  # lan3, not the anchor


def test_router_on_two_switches_ignored() -> None:
    sid2 = "switch:managed:sw2"
    second = switch(snapshot("sw2", bridge_mac="c0:4a:00:11:22:99", host="10.10.10.11"))
    second["fdb"] = {GW: 1, AP1: 3}
    result = measured_run({GW: 2, AP1: 5}, extra_switches=[second])
    for sid in (SID, sid2):
        assert not_measured(trunk(result, AP1, sid))
        hints = sw_node(result, sid)["attributes"]["hints"]
        assert {"reason": "router_ambiguous", "router": AP1} in hints
        ports = ports_of(result, sid)
        assert all(p["routers_observed"] == [] for p in ports.values())


def test_router_ambiguous_on_one_switch() -> None:
    """A router with MACs at the uplink and at port 7 is unclear."""
    nodes, edges = scene(with_inferred=False)
    router_macs = dict(ROUTER_MACS)
    router_macs[AP3] = frozenset({AP3, "aa:00:00:00:10:04"})
    from custom_components.openwrt_router.topology_switch import (
        build_switch_topology,
    )

    item = switch()
    item["fdb"] = {GW: 2, AP3: 2, "aa:00:00:00:10:04": 7}
    result = build_switch_topology(
        nodes,
        edges,
        gateway_id=GW,
        gateway_fdb=LAN2,
        gateway_trunk_map=None,
        switches=[item],
        router_macs=router_macs,
        client_parents=PARENTS,
    )
    assert not_measured(trunk(result, AP3))
    assert sw_node(result)["attributes"]["hints"] == [
        {"reason": "router_ambiguous", "router": AP3, "if_indexes": [2, 7]}
    ]


# --- no measurement: today's output ----------------------------------------------------


def _plain(nodes: list[dict], edges: list[dict]) -> Any:
    return run(nodes, edges, [switch()], fdb=LAN2)


def test_stale_round_ignored() -> None:
    asm = FdbAssembler()
    asm.start(0.0)
    from custom_components.openwrt_router.snmp_api import SnmpFdbPage, SnmpValue

    page = SnmpFdbPage(
        rows=((AP1, 10, SnmpValue("octets", b"PORT5")),),
        next_cursor=None,
        done=True,
        stop="end",
        dropped=0,
        requests=1,
        varbinds=1,
        duration=0.1,
    )
    asm.add_page(page, {n: n for n in range(1, 9)}, mono=0.0, wall=None)  # type: ignore[arg-type]
    assert asm.table(0.0) == {AP1: 5}
    stale = asm.table(FDB_HOLD_S + 1.0)
    assert stale is None
    nodes, edges = scene()
    result = measured_run(stale, nodes=copy.deepcopy(nodes), edges=copy.deepcopy(edges))
    plain = _plain(nodes, edges)
    assert result == plain


@pytest.mark.parametrize("fdb", [None, "absent"])
def test_no_fdb_output_identical(fdb: Any) -> None:
    nodes, edges = scene()
    before = copy.deepcopy((nodes, edges))
    item = switch(port_map={AP1: 2})
    if fdb is None:
        item["fdb"] = None
    from custom_components.openwrt_router.topology_switch import (
        build_switch_topology,
    )

    result = build_switch_topology(
        nodes,
        edges,
        gateway_id=GW,
        gateway_fdb=LAN2,
        gateway_trunk_map=None,
        switches=[item],
        router_macs=ROUTER_MACS,
        client_parents=PARENTS,
    )
    plain = run(nodes, edges, [switch(port_map={AP1: 2})], fdb=LAN2)
    assert result == plain
    assert (nodes, edges) == before
    text = json.dumps(result.nodes) + json.dumps(result.edges)
    for key in ("uplink_if_index", "fdb_status", "hints", "routers_observed"):
        assert key not in text


def test_input_never_mutated_with_fdb() -> None:
    nodes, edges = scene()
    before = copy.deepcopy((nodes, edges))
    fdb = {GW: 2, AP1: 5, C_WIRED: 4}
    measured_run(dict(fdb), nodes=nodes, edges=edges, port_map={AP2: 6})
    assert (nodes, edges) == before


# --- mesh wiring -----------------------------------------------------------------------


@pytest.fixture
def fresh_role_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    """The process-wide gateway memory must not leak between tests."""
    monkeypatch.setattr(topology_mesh, "_GATEWAY_MEMORY", {})


@pytest.mark.usefixtures("fresh_role_memory")
def test_mesh_passes_the_table_and_assigns() -> None:
    entry = kit.switch_entry()
    table = {kit.GW: 1, kit.AP1: 2, kit.AP1_WIFI_CLIENT: 2, kit.WIRED_CLIENT: 3}
    entry.runtime_data.switch_coordinator.fdb_table = lambda: dict(table)
    snap = topology_mesh.build_mesh_snapshot(
        kit.fake_hass([*kit.router_entries(), entry])
    )
    node = next(n for n in snap["nodes"] if n["id"] == kit.SW_NODE)
    attrs = node["attributes"]
    assert attrs["uplink_if_index"] == 1
    assert attrs["uplink_provenance"] == "observed"
    assert attrs["fdb_status"] is None  # the kit snapshot has no fdb block
    ports = {p["if_index"]: p for p in attrs["ports"]}
    assert ports[2]["routers_observed"] == [kit.AP1]
    # AP1's WiFi client belongs to AP1 on the same port.
    assert ports[2]["clients"] == []
    edge = next(
        e for e in snap["edges"] if e["id"] == f"{kit.SW_NODE}--trunk--{kit.AP1}"
    )
    assert edge["attributes"]["detection_method"] == "switch_fdb"
    assert edge["attributes"]["switch_port"] == 2
    client_ids = {n["id"] for n in snap["nodes"] if n.get("type") == "client"}
    for ids in (p["clients"] for p in ports.values()):
        assert set(ids) <= client_ids


@pytest.mark.usefixtures("fresh_role_memory")
def test_mesh_without_table_has_no_new_keys() -> None:
    entry = kit.switch_entry()
    entry.runtime_data.switch_coordinator.fdb_table = lambda: None
    with_none = topology_mesh.build_mesh_snapshot(
        kit.fake_hass([*kit.router_entries(), entry])
    )
    plain = topology_mesh.build_mesh_snapshot(
        kit.fake_hass([*kit.router_entries(), kit.switch_entry()])
    )
    with_none["generated_at"] = plain["generated_at"] = "FIXED"
    assert with_none == plain
