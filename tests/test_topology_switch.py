"""Pure topology logic for a managed (SNMP) switch (package 5a).

Rules: docs/plans/2026-11-30-managed-switch.md section 4 and contract 7.4/7.6.
The fixtures mirror what topology_mesh.build_mesh_snapshot holds after
_detect_switch_nodes (node/edge shapes of topology_mesh.py:891-908,
1266-1323 and the LLDP edge of 701-755).
"""

from __future__ import annotations

import ast
import copy
import random
from pathlib import Path
from typing import Any

import pytest

from custom_components.openwrt_router import topology_switch as ts
from custom_components.openwrt_router.topology_switch import build_switch_topology

GW = "aa:00:00:00:00:01"
AP1 = "aa:00:00:00:00:02"
AP2 = "aa:00:00:00:00:03"
AP3 = "aa:00:00:00:00:04"
SW_MAC = "c0:4a:00:11:22:33"
SW_HOST = "10.10.10.10"
SID = "switch:managed:sw1"
LAN2 = {SW_MAC: "lan2"}  # FDB that anchors the switch on gateway lan2
MESH = "ha-openwrt.mesh_aggregator"


# --- builders -------------------------------------------------------------------------


def router(
    rid: str,
    *,
    role: str = "ap",
    online: bool = True,
    ports: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": rid,
        "type": "router",
        "label": rid,
        "role": role,
        "inferred": False,
        "attributes": {
            "node_status": "online" if online else "offline",
            "port_stats": [
                {"name": name, "up": True, "speed_mbps": speed}
                for name, speed in (ports or {}).items()
            ],
        },
    }


def gw_edge(
    ap: str, port: str | None, method: str = "arp_port", ap_port: str = "wan"
) -> dict[str, Any]:
    return {
        "id": f"{GW}--uplink--{ap}",
        "from": GW,
        "to": ap,
        "relationship": "lan_uplink",
        "source": MESH,
        "inferred": False,
        "inference_reason": None,
        "attributes": {
            "link_type": "lan",
            "detection_method": method,
            "gateway_port": port,
            "ap_port": ap_port,
            "vlan_tags": [],
        },
    }


def lldp_edge(
    ap: str, port: str, to_port: str = "lan1", *, wifi: bool = False, src: str = GW
) -> dict[str, Any]:
    return {
        "id": f"{src}--uplink--{ap}",
        "from": src,
        "to": ap,
        "relationship": "router_uplink",
        "source": MESH,
        "inferred": False,
        "inference_reason": None,
        "attributes": {
            "link_type": "wifi" if wifi else "lan",
            "detection_method": "lldp",
            "from_port": port,
            "to_port": to_port,
            "gateway_port": None if wifi or src != GW else port,
            "ap_port": None if wifi or src != GW else to_port,
            "conflicts": [],
        },
    }


def wifi_edge(ap: str, src: str = GW) -> dict[str, Any]:
    return {
        "id": f"{src}--uplink--{ap}",
        "from": src,
        "to": ap,
        "relationship": "wifi_uplink",
        "source": MESH,
        "inferred": False,
        "attributes": {"link_type": "wifi", "detection_method": "wifi_client_mac"},
    }


def client_edge(ap: str, mac: str) -> dict[str, Any]:
    return {
        "id": f"{ap}--client--{mac}",
        "from": ap,
        "to": f"client:{mac}",
        "relationship": "has_client",
        "attributes": {},
    }


def inferred_switch(port: str, aps: list[str]) -> tuple[dict, list[dict]]:
    """Exactly what _detect_switch_nodes emits (topology_mesh.py:1265-1323)."""
    sid = f"switch:{GW}:{port}"
    node = {
        "id": sid,
        "type": "switch",
        "label": f"Switch ({port.upper()})",
        "source": MESH,
        "inferred": True,
        "inference_reason": f"multiple_aps_on_{port}",
        "role": "switch",
        "attributes": {"gateway_port": port, "ap_count": len(aps)},
    }
    edges = [
        {
            "id": f"{GW}--switch--{sid}",
            "from": GW,
            "to": sid,
            "relationship": "lan_uplink",
            "source": MESH,
            "inferred": True,
            "inference_reason": f"switch_inferred_{port}",
            "attributes": {
                "link_type": "lan",
                "detection_method": "fdb_multi_ap",
                "gateway_port": port,
            },
        }
    ]
    edges += [
        {
            "id": f"{sid}--trunk--{ap}",
            "from": sid,
            "to": ap,
            "relationship": "lan_uplink",
            "source": MESH,
            "inferred": True,
            "inference_reason": "switch_inferred",
            "attributes": {"link_type": "lan", "detection_method": "fdb_multi_ap"},
        }
        for ap in aps
    ]
    return node, edges


def port(
    idx: int,
    oper: str | None = "up",
    speed: Any = None,
    *,
    admin: str | None = "up",
    mac: str | None = None,
) -> dict[str, Any]:
    return {
        "if_index": idx,
        "name": f"port {idx}: Gigabit Copper",
        "descr": f"port {idx}",
        "alias": None,
        "if_type": 6,
        "mac": mac,
        "admin_state": admin,
        "oper_state": oper,
        "speed_mbps": speed,
        "counter_width": 64,
        "counters": {},
        "rx_bps": 1000.0,
        "tx_bps": 2000.0,
    }


def snapshot(
    entry: str = "sw1",
    *,
    reachable: bool = True,
    ports: list[dict] | None = None,
    bridge_mac: str | None = SW_MAC,
    host: str = SW_HOST,
) -> dict[str, Any]:
    return {
        "entry_id": entry,
        "host": host,
        "reachable": reachable,
        "polled_at": "2026-11-30T12:00:00+00:00",
        "device": {
            "sys_name": "TL-SG3424",
            "sys_descr": "24G Managed Switch",
            "sys_object_id": "1.3.6.1.4.1.11863.1.1.3",
            "enterprise_id": 11863,
            "model": "TL-SG3424",
            "uptime_s": 1000.0,
            "bridge_mac": bridge_mac,
            "counter_width": 64,
        },
        "ports": ports if ports is not None else [port(i) for i in range(1, 9)],
    }


def switch(
    snap: dict | None = None,
    port_map: dict | None = None,
    gateway_port: str | None = None,
) -> dict[str, Any]:
    return {
        "snapshot": snap if snap is not None else snapshot(),
        "port_map": port_map or {},
        "gateway_port": gateway_port,
    }


def base_nodes(**kw: Any) -> list[dict]:
    return [
        router(GW, role="gateway", ports={"lan2": 1000, "lan3": 1000}),
        router(
            AP1, ports={"wan": kw.get("ap1_speed", 1000)}, online=kw.get("ap1_on", True)
        ),
        router(AP2, ports={"wan": 1000}),
        router(AP3, ports={"wan": 1000}),
    ]


def run(nodes, edges, switches, *, fdb=None, trunk=None, gateway_id=GW):
    return build_switch_topology(
        nodes,
        edges,
        gateway_id=gateway_id,
        gateway_fdb=fdb,
        gateway_trunk_map=trunk,
        switches=switches,
    )


def by_id(items: list[dict]) -> dict[str, dict]:
    return {i["id"]: i for i in items}


def switch_edges(result) -> list[dict]:
    return [e for e in result.edges if SID in (e.get("from"), e.get("to"))]


def node_of(result, nid: str = SID) -> dict:
    return by_id(result.nodes)[nid]


# --- the plan's named cases ----------------------------------------------------------


def test_no_evidence_no_edge():
    nodes = base_nodes()
    edges = [gw_edge(AP1, "lan2"), gw_edge(AP2, "lan3")]
    res = run(nodes, edges, [switch()])
    node = node_of(res)
    assert node["type"] == "switch"
    assert node["managed"] is True and node["inferred"] is False
    assert node["attributes"]["entry_id"] == "sw1"
    assert node["attributes"]["gateway_port"] is None  # "Anschluss unbekannt"
    assert node["attributes"]["uplink"] is None
    assert node["attributes"]["ap_count"] == 0
    assert switch_edges(res) == []
    assert res.edges == edges  # AP edges untouched
    assert res.removed_edge_ids == () and res.removed_node_ids == ()


def test_no_switch_returns_input_unchanged():
    nodes, edges = base_nodes(), [gw_edge(AP1, "lan2")]
    res = run(nodes, edges, [])
    assert res.nodes == nodes and res.edges == edges
    assert res.nodes is not nodes  # a new list, the caller's list is not reused


def test_fdb_anchors_gateway_port():
    nodes = base_nodes()
    edges = [gw_edge(AP1, "lan2"), gw_edge(AP2, "lan3")]
    res = run(nodes, edges, [switch()], fdb={SW_MAC.upper(): "lan2"})
    up = by_id(res.edges)[f"{GW}--switch--{SID}"]
    assert up["from"] == GW and up["to"] == SID
    assert up["relationship"] == "lan_uplink"
    assert up["inferred"] is False
    a = up["attributes"]
    assert a["detection_method"] == "fdb"
    assert a["provenance"] == "observed"
    assert a["gateway_port"] == "lan2"
    assert a["switch_port"] is None  # owner did not say which switch port
    assert a["conflict"] is None
    node = node_of(res)
    assert node["attributes"]["gateway_port"] == "lan2"
    assert node["attributes"]["uplink"]["provenance"] == "observed"
    # AP1 is on lan2 by the gateway table only: behind the switch, port unknown.
    e1 = by_id(res.edges)[f"{SID}--trunk--{AP1}"]
    assert e1["inferred"] is True
    assert e1["inference_reason"] == "behind_managed_switch"
    assert e1["attributes"]["provenance"] == "inferred"
    assert e1["attributes"]["switch_port"] is None
    assert e1["attributes"]["detection_method"] == "gateway_port_shared"
    assert e1["attributes"]["ap_port"] is None  # "wan" is an assumption
    assert f"{GW}--uplink--{AP1}" in res.removed_edge_ids
    # AP2 on lan3 keeps its own edge.
    assert by_id(res.edges)[f"{GW}--uplink--{AP2}"] == gw_edge(AP2, "lan3")
    assert node["attributes"]["ap_count"] == 1


def test_trunk_map_anchor_is_observed_arp_port():
    res = run(base_nodes(), [], [switch()], trunk={SW_HOST: "LAN2"})
    a = by_id(res.edges)[f"{GW}--switch--{SID}"]["attributes"]
    assert (a["detection_method"], a["provenance"], a["gateway_port"]) == (
        "arp_port",
        "observed",
        "LAN2",  # the source's spelling is kept
    )


def test_port_mac_also_anchors():
    snap = snapshot(bridge_mac=None, ports=[port(1, mac="C0-4A-00-11-22-44")])
    res = run(base_nodes(), [], [switch(snap)], fdb={"c0:4a:00:11:22:44": "lan2"})
    assert by_id(res.edges)[f"{GW}--switch--{SID}"]["attributes"]["gateway_port"] == (
        "lan2"
    )


def test_manual_map_marked_configured():
    nodes = base_nodes()
    edges = [gw_edge(AP1, "lan2"), gw_edge(AP2, "lan3")]
    res = run(
        nodes,
        edges,
        [switch(port_map={GW: 1, AP1: 5}, gateway_port="lan2")],
    )
    up = by_id(res.edges)[f"{GW}--switch--{SID}"]
    assert up["inferred"] is False
    assert up["attributes"]["detection_method"] == "manual"
    assert up["attributes"]["provenance"] == "configured"
    assert up["attributes"]["gateway_port"] == "lan2"
    assert up["attributes"]["switch_port"] == 1
    e1 = by_id(res.edges)[f"{SID}--trunk--{AP1}"]
    assert e1["inferred"] is False
    assert e1["attributes"]["detection_method"] == "manual"
    assert e1["attributes"]["provenance"] == "configured"
    assert e1["attributes"]["switch_port"] == 5
    assert e1["attributes"]["ap_port"] is None
    assert e1["attributes"]["conflict"] is None
    # One parent per router: AP1's direct gateway edge is gone.
    assert f"{GW}--uplink--{AP1}" not in by_id(res.edges)
    node = node_of(res)
    assert node["attributes"]["uplink"] == {
        "gateway_port": "lan2",
        "switch_port": 1,
        "provenance": "configured",
        "conflict": None,
    }
    ports = {p["if_index"]: p for p in node["attributes"]["ports"]}
    assert ports[5]["routers"] == [AP1]
    assert ports[1]["routers"] == [GW]


def test_gateway_switch_port_alone_is_configured_without_gateway_port():
    res = run(base_nodes(), [gw_edge(AP1, "lan2")], [switch(port_map={GW: 1})])
    up = by_id(res.edges)[f"{GW}--switch--{SID}"]
    assert up["attributes"]["provenance"] == "configured"
    assert up["attributes"]["gateway_port"] is None
    # No anchor port: nothing on lan2 is routed through the switch.
    assert by_id(res.edges)[f"{GW}--uplink--{AP1}"] == gw_edge(AP1, "lan2")


def test_observed_wins_and_differing_owner_port_is_a_conflict():
    res = run(
        base_nodes(),
        [],
        [switch(gateway_port="lan3")],
        fdb={SW_MAC: "lan2"},
    )
    a = by_id(res.edges)[f"{GW}--switch--{SID}"]["attributes"]
    assert a["provenance"] == "observed" and a["gateway_port"] == "lan2"
    assert a["conflict"] == [
        {"reason": "gateway_port_differs", "observed": ["lan2"], "configured": "lan3"}
    ]


def test_speed_mismatch_sets_conflict():
    snap = snapshot(ports=[port(1), port(5, speed=100)])
    res = run(
        base_nodes(),
        [lldp_edge(AP1, "lan2", to_port="wan")],  # measured router port
        [switch(snap, port_map={AP1: 5})],
        fdb=LAN2,
    )
    e1 = by_id(res.edges)[f"{SID}--trunk--{AP1}"]
    assert e1["attributes"]["provenance"] == "configured"  # edge kept
    assert e1["attributes"]["conflict"] == [
        {
            "reason": "speed_mismatch",
            "switch_mbps": 100,
            "router_mbps": 1000,
            "router_port": "wan",
        }
    ]


def test_speed_mismatch_on_gateway_uplink():
    snap = snapshot(ports=[port(1, speed=100)])
    res = run(
        base_nodes(),
        [],
        [switch(snap, port_map={GW: 1})],
        fdb={SW_MAC: "lan2"},
    )
    a = by_id(res.edges)[f"{GW}--switch--{SID}"]["attributes"]
    assert a["conflict"] == [
        {
            "reason": "speed_mismatch",
            "switch_mbps": 100,
            "router_mbps": 1000,
            "router_port": "lan2",
        }
    ]
    assert node_of(res)["attributes"]["uplink"]["conflict"] == a["conflict"]


@pytest.mark.parametrize(
    ("switch_speed", "router_speed"),
    [(0, 1000), (None, 1000), (1000, 0), (1000, None), (0, 0), (100.0, 100)],
)
def test_speed_zero_is_unknown_no_conflict(switch_speed, router_speed):
    snap = snapshot(ports=[port(5, speed=switch_speed)])
    res = run(
        base_nodes(ap1_speed=router_speed),
        [lldp_edge(AP1, "lan2", to_port="wan")],
        [switch(snap, port_map={AP1: 5})],
        fdb=LAN2,
    )
    assert by_id(res.edges)[f"{SID}--trunk--{AP1}"]["attributes"]["conflict"] is None
    shown = node_of(res)["attributes"]["ports"][0]["speed_mbps"]
    assert shown == (int(switch_speed) if switch_speed else None)  # never 0


def test_speed_unknown_router_port_no_conflict():
    snap = snapshot(ports=[port(5, speed=100)])
    edge = lldp_edge(AP1, "lan2", to_port="lan4")  # AP has no stats for lan4
    res = run(base_nodes(), [edge], [switch(snap, port_map={AP1: 5})], fdb=LAN2)
    assert by_id(res.edges)[f"{SID}--trunk--{AP1}"]["attributes"]["conflict"] is None


def test_port_down_router_online_conflict():
    snap = snapshot(ports=[port(5, oper="down")])
    res = run(
        base_nodes(),
        [gw_edge(AP1, "lan2")],
        [switch(snap, port_map={AP1: 5})],
        fdb={SW_MAC: "lan2"},
    )
    e1 = by_id(res.edges)[f"{SID}--trunk--{AP1}"]
    assert e1["attributes"]["conflict"] == [
        {"reason": "port_down_router_online", "if_index": 5}
    ]
    assert e1["attributes"]["provenance"] == "configured"


@pytest.mark.parametrize("state", ["lower_layer_down", "not_present"])
def test_port_down_variants_count_as_down(state):
    snap = snapshot(ports=[port(5, oper=state)])
    res = run(
        base_nodes(),
        [gw_edge(AP1, "lan2")],
        [switch(snap, port_map={AP1: 5})],
        fdb=LAN2,
    )
    reasons = [
        c["reason"]
        for c in by_id(res.edges)[f"{SID}--trunk--{AP1}"]["attributes"]["conflict"]
    ]
    assert reasons == ["port_down_router_online"]


def test_port_down_router_offline_no_conflict():
    snap = snapshot(ports=[port(5, oper="down")])
    res = run(
        base_nodes(ap1_on=False),
        [gw_edge(AP1, "lan2")],
        [switch(snap, port_map={AP1: 5})],
        fdb={SW_MAC: "lan2"},
    )
    assert by_id(res.edges)[f"{SID}--trunk--{AP1}"]["attributes"]["conflict"] is None


def test_port_down_switch_unreachable_no_conflict():
    snap = snapshot(reachable=False, ports=[port(5, oper="down", speed=100)])
    res = run(
        base_nodes(),
        [gw_edge(AP1, "lan2")],
        [switch(snap, port_map={AP1: 5})],
        fdb=LAN2,
    )
    assert by_id(res.edges)[f"{SID}--trunk--{AP1}"]["attributes"]["conflict"] is None
    node = node_of(res)
    assert node["attributes"]["node_status"] == "offline"
    assert node["attributes"]["reachable"] is False
    p = node["attributes"]["ports"][0]
    assert (p["oper_up"], p["admin_up"], p["speed_mbps"], p["rx_bps"], p["tx_bps"]) == (
        None,
        None,
        None,
        None,
        None,
    )


def test_port_down_router_only_on_wifi_other_uplink_conflict():
    snap = snapshot(ports=[port(5, oper="down")])
    res = run(base_nodes(), [wifi_edge(AP1)], [switch(snap, port_map={AP1: 5})])
    e1 = by_id(res.edges)[f"{SID}--trunk--{AP1}"]
    # Online over WLAN, not over wire: no port-down conflict, but the owner's
    # entry contradicts the kept wireless uplink.
    assert e1["attributes"]["conflict"] == [
        {"reason": "router_has_other_uplink", "edge_id": f"{GW}--uplink--{AP1}"}
    ]
    assert f"{GW}--uplink--{AP1}" in by_id(res.edges)  # wireless edge kept


def test_port_down_router_chained_by_wire_conflicts():
    snap = snapshot(ports=[port(5, oper="down")])
    chain = lldp_edge(AP1, "lan3", src=AP2)
    res = run(base_nodes(), [chain], [switch(snap, port_map={AP1: 5})])
    reasons = sorted(
        c["reason"]
        for c in by_id(res.edges)[f"{SID}--trunk--{AP1}"]["attributes"]["conflict"]
    )
    assert reasons == ["port_down_router_online", "router_has_other_uplink"]


def test_port_up_and_admin_states_in_node():
    snap = snapshot(
        ports=[port(1), port(2, oper="down", admin="down"), port(3, oper="dormant")]
    )
    ports = node_of(run(base_nodes(), [], [switch(snap)]))["attributes"]["ports"]
    assert [(p["oper_up"], p["admin_up"]) for p in ports] == [
        (True, True),
        (False, False),
        (None, True),
    ]


def test_configured_router_on_other_gateway_port_conflict():
    res = run(
        base_nodes(),
        [gw_edge(AP2, "lan3")],
        [switch(port_map={AP2: 6})],
        fdb={SW_MAC: "lan2"},
    )
    e2 = by_id(res.edges)[f"{SID}--trunk--{AP2}"]
    assert [c["reason"] for c in e2["attributes"]["conflict"]] == [
        "replaces_observed_uplink"
    ]
    assert f"{GW}--uplink--{AP2}" in res.removed_edge_ids


def test_replaces_inferred_switch_on_same_port():
    inode, iedges = inferred_switch("lan2", [AP1, AP2])
    nodes = [*base_nodes(), inode]
    edges = [*iedges, gw_edge(AP3, "lan3")]
    res = run(nodes, edges, [switch()], fdb={SW_MAC: "lan2"})
    ids = by_id(res.nodes)
    assert inode["id"] not in ids
    assert res.removed_node_ids == (inode["id"],)
    assert set(res.removed_edge_ids) == {e["id"] for e in iedges}
    for ap in (AP1, AP2):
        e = by_id(res.edges)[f"{SID}--trunk--{ap}"]
        assert e["inferred"] is True
        assert e["attributes"]["provenance"] == "inferred"
        assert e["attributes"]["switch_port"] is None
        assert e["attributes"]["detection_method"] == "gateway_port_shared"
        assert e["attributes"]["ap_port"] is None  # the inferred edge had none
    assert node_of(res)["attributes"]["ap_count"] == 2
    assert not any(inode["id"] in (e["from"], e["to"]) for e in res.edges)
    assert f"{GW}--uplink--{AP3}" in by_id(res.edges)


def test_replaced_inferred_switch_with_owner_entry_gets_configured_edge():
    inode, iedges = inferred_switch("lan2", [AP1, AP2])
    res = run(
        [*base_nodes(), inode],
        iedges,
        [switch(port_map={AP1: 3})],
        fdb={SW_MAC: "lan2"},
    )
    e1 = by_id(res.edges)[f"{SID}--trunk--{AP1}"]
    e2 = by_id(res.edges)[f"{SID}--trunk--{AP2}"]
    assert (e1["attributes"]["provenance"], e1["attributes"]["switch_port"]) == (
        "configured",
        3,
    )
    assert e2["attributes"]["provenance"] == "inferred"


def test_unanchored_keeps_inferred_switch():
    inode, iedges = inferred_switch("lan2", [AP1, AP2])
    nodes = [*base_nodes(), inode]
    res = run(nodes, list(iedges), [switch()])
    assert inode["id"] in by_id(res.nodes)
    assert SID in by_id(res.nodes)
    assert [e for e in res.edges if e["id"] in {x["id"] for x in iedges}] == iedges
    assert switch_edges(res) == []
    # Anchored on another port: the lan2 inference stays as well.
    res3 = run(nodes, list(iedges), [switch()], fdb={SW_MAC: "lan3"})
    assert inode["id"] in by_id(res3.nodes)
    assert res3.removed_node_ids == ()


def test_configured_anchor_without_port_keeps_inferred_switch():
    inode, iedges = inferred_switch("lan2", [AP1, AP2])
    res = run([*base_nodes(), inode], iedges, [switch(port_map={GW: 1})])
    assert inode["id"] in by_id(res.nodes)


def test_lldp_edge_on_anchored_port_routed_via_switch():
    lldp1 = lldp_edge(AP1, "lan2", to_port="lan1")
    lldp3 = lldp_edge(AP3, "lan3", to_port="wan")
    res = run(base_nodes(), [lldp1, lldp3], [switch()], fdb={SW_MAC: "lan2"})
    assert lldp1["id"] in res.removed_edge_ids
    e1 = by_id(res.edges)[f"{SID}--trunk--{AP1}"]
    assert e1["inferred"] is True
    assert e1["attributes"]["detection_method"] == "lldp_via_switch"
    assert e1["attributes"]["provenance"] == "inferred"
    assert e1["attributes"]["switch_port"] is None  # switch port unknown
    assert e1["attributes"]["ap_port"] == "lan1"  # AP-side port stays true
    assert by_id(res.edges)[lldp3["id"]] == lldp3  # other port untouched


def test_lldp_from_port_only_still_routed():
    edge = lldp_edge(AP1, "lan2")
    edge["attributes"]["gateway_port"] = None
    edge["attributes"]["ap_port"] = None
    res = run(base_nodes(), [edge], [switch()], fdb={SW_MAC: "lan2"})
    e1 = by_id(res.edges)[f"{SID}--trunk--{AP1}"]
    assert e1["attributes"]["ap_port"] == "lan1"


def test_lldp_wifi_and_chained_edges_not_routed():
    wifi = lldp_edge(AP1, "lan2", wifi=True)
    chain = lldp_edge(AP2, "lan2", src=AP3)
    res = run(base_nodes(), [wifi, chain], [switch()], fdb={SW_MAC: "lan2"})
    assert by_id(res.edges)[wifi["id"]] == wifi
    assert by_id(res.edges)[chain["id"]] == chain
    assert [e["id"] for e in switch_edges(res)] == [f"{GW}--switch--{SID}"]


def test_lldp_edge_with_owner_entry_becomes_configured():
    res = run(
        base_nodes(),
        [lldp_edge(AP1, "lan2", to_port="lan1")],
        [switch(port_map={AP1: 4})],
        fdb={SW_MAC: "lan2"},
    )
    a = by_id(res.edges)[f"{SID}--trunk--{AP1}"]["attributes"]
    assert (a["provenance"], a["switch_port"], a["ap_port"]) == (
        "configured",
        4,
        "lan1",
    )


# --- every edge says where it comes from ---------------------------------------------


def _full_scene():
    inode, iedges = inferred_switch("lan2", [AP1, AP2])
    nodes = [*base_nodes(), inode]
    edges = [*iedges, lldp_edge(AP3, "lan2"), client_edge(AP1, "11:22:33:44:55:66")]
    switches = [switch(port_map={GW: 1, AP2: 7}, gateway_port="lan2")]
    return nodes, edges, switches


def test_every_produced_edge_carries_a_provenance():
    nodes, edges, switches = _full_scene()
    res = run(nodes, edges, switches, fdb={SW_MAC: "lan2"})
    produced = [e for e in res.edges if e["id"] not in {x["id"] for x in edges}]
    assert len(produced) == 4  # gateway->switch, AP1, AP2, AP3
    for e in produced:
        a = e["attributes"]
        assert a["provenance"] in ("observed", "configured", "inferred")
        assert e["inferred"] is (a["provenance"] == "inferred")
        assert e["source"] == MESH
        assert e["relationship"] == "lan_uplink"
        assert a["link_type"] == "lan"
        for key in ("switch_port", "gateway_port", "ap_port", "conflict"):
            assert key in a
        if a["provenance"] == "inferred":
            assert a["switch_port"] is None
        if a["provenance"] == "configured":
            assert a["detection_method"] == "manual"


def test_no_inferred_fact_without_inference_flag():
    """Nothing guessed is drawn as fact: inferred edges are exactly the
    ones without an observation or an owner entry behind them."""
    nodes, edges, switches = _full_scene()
    res = run(nodes, edges, switches, fdb={SW_MAC: "lan2"})
    facts = {e["to"] for e in switch_edges(res) if not e["inferred"]}
    assert facts == {SID, AP2}


# --- determinism and purity -----------------------------------------------------------


def test_input_is_not_mutated():
    nodes, edges, switches = _full_scene()
    snap = (copy.deepcopy(nodes), copy.deepcopy(edges), copy.deepcopy(switches))
    fdb, trunk = {SW_MAC: "lan2"}, {SW_HOST: "lan2"}
    res = run(nodes, edges, switches, fdb=fdb, trunk=trunk)
    assert (nodes, edges, switches) == snap
    assert fdb == {SW_MAC: "lan2"} and trunk == {SW_HOST: "lan2"}
    # The produced items are new objects, not aliases of the input.
    for e in res.edges:
        if e["id"].startswith(SID) or e["id"].endswith(SID):
            assert all(e is not x for x in edges)


def test_output_order_is_deterministic():
    nodes, edges, switches = _full_scene()
    second = switch(snapshot("sw0", bridge_mac="c0:4a:00:00:00:99"), port_map={AP3: 2})
    first = run(nodes, edges, [*switches, second], fdb={SW_MAC: "lan2"})
    for seed in range(5):
        sw = [*switches, second]
        random.Random(seed).shuffle(sw)
        again = run(nodes, edges, sw, fdb={SW_MAC: "lan2"})
        assert again == first
    new_nodes = [n["id"] for n in first.nodes if n.get("managed")]
    assert new_nodes == sorted(new_nodes)
    new_edges = [
        e["id"] for e in first.edges if e["id"] not in {x["id"] for x in edges}
    ]
    assert new_edges == sorted(new_edges)
    kept = [e["id"] for e in first.edges if e["id"] in {x["id"] for x in edges}]
    assert kept == [x["id"] for x in edges if x["id"] in kept]  # input order


def test_running_twice_adds_nothing():
    nodes, edges, switches = _full_scene()
    once = run(nodes, edges, switches, fdb={SW_MAC: "lan2"})
    twice = run(once.nodes, once.edges, switches, fdb={SW_MAC: "lan2"})
    assert [n["id"] for n in twice.nodes] == [n["id"] for n in once.nodes]
    assert sorted(e["id"] for e in twice.edges) == sorted(e["id"] for e in once.edges)


def test_module_is_pure():
    src = Path(ts.__file__).read_text(encoding="utf-8")
    tree = ast.parse(src)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "no relative imports (no coordinator/api/const)"
            imported.add((node.module or "").split(".")[0])
    assert imported <= {
        "__future__",
        "collections",
        "dataclasses",
        "logging",
        "math",
        "typing",
    }
    assert src.splitlines()[0].startswith('"""')
    assert "from __future__ import annotations" in src
    assert "_LOGGER = logging.getLogger(__name__)" in src


def test_constants_match_the_mesh():
    from custom_components.openwrt_router import const, topology_mesh

    assert ts.MESH_SOURCE == topology_mesh.MESH_SOURCE
    assert ts.SOURCE_LLDP == const.SOURCE_LLDP
    assert ts.REL_ROUTER_UPLINK == const.CONNECTION_TYPE_ROUTER_UPLINK


def test_node_shape_matches_contract():
    node = node_of(run(base_nodes(), [], [switch()], fdb={SW_MAC: "lan2"}))
    assert node["id"] == "switch:managed:sw1"
    assert node["label"] == "TL-SG3424"
    assert node["source"] == MESH and node["role"] == "switch"
    assert node["inference_reason"] is None
    a = node["attributes"]
    assert a["host"] == SW_HOST
    assert a["model"] == "TL-SG3424"
    assert a["sys_object_id"] == "1.3.6.1.4.1.11863.1.1.3"
    assert a["bridge_mac"] == SW_MAC
    assert a["node_status"] == "online"
    assert [p["if_index"] for p in a["ports"]] == list(range(1, 9))
    assert a["ports"][0] == {
        "if_index": 1,
        "name": "port 1: Gigabit Copper",
        "alias": None,
        "oper_up": True,
        "admin_up": True,
        "speed_mbps": None,
        "rx_bps": 1000.0,
        "tx_bps": 2000.0,
        "routers": [],
    }


def test_label_falls_back_to_host_then_entry():
    snap = snapshot()
    snap["device"]["sys_name"] = "  "
    assert node_of(run([], [], [switch(snap)]))["label"] == SW_HOST
    snap2 = snapshot()
    snap2["device"] = None
    snap2["host"] = None
    assert node_of(run([], [], [switch(snap2)]))["label"] == "sw1"


# --- ambiguity and garbage never become a fact ---------------------------------------


def test_fdb_and_trunk_disagree_no_anchor():
    res = run(
        base_nodes(), [], [switch()], fdb={SW_MAC: "lan2"}, trunk={SW_HOST: "lan3"}
    )
    assert switch_edges(res) == []


def test_switch_macs_on_two_ports_no_anchor():
    snap = snapshot(ports=[port(1, mac="c0:4a:00:11:22:44")])
    res = run(
        base_nodes(),
        [],
        [switch(snap)],
        fdb={SW_MAC: "lan2", "c0:4a:00:11:22:44": "lan3"},
    )
    assert switch_edges(res) == []


def test_two_switches_on_one_gateway_port_replace_nothing():
    inode, iedges = inferred_switch("lan2", [AP1, AP2])
    other = snapshot("sw2", bridge_mac="c0:4a:00:00:00:99")
    res = run(
        [*base_nodes(), inode],
        iedges,
        [switch(), switch(other)],
        fdb={SW_MAC: "lan2", "c0:4a:00:00:00:99": "lan2"},
    )
    assert inode["id"] in by_id(res.nodes)
    assert res.removed_edge_ids == ()
    ups = sorted(e["id"] for e in res.edges if e["from"] == GW and "managed" in e["to"])
    assert ups == [
        f"{GW}--switch--switch:managed:sw1",
        f"{GW}--switch--switch:managed:sw2",
    ]
    assert not any(e["from"].startswith("switch:managed") for e in res.edges)


def test_router_mapped_on_two_switches_is_dropped():
    other = snapshot("sw2", bridge_mac=None)
    res = run(
        base_nodes(),
        [gw_edge(AP1, "lan2")],
        [switch(port_map={AP1: 3}), switch(other, port_map={AP1: 4})],
    )
    assert not any(
        e["to"] == AP1 and e["from"].startswith("switch:") for e in res.edges
    )
    assert f"{GW}--uplink--{AP1}" in by_id(res.edges)
    for n in res.nodes:
        if n.get("managed"):
            assert all(p["routers"] == [] for p in n["attributes"]["ports"])


@pytest.mark.parametrize(
    "value", [[3, 4], (3,), "3", 3.0, True, 0, -1, 99, None, {"port": 3}]
)
def test_bad_port_map_values_are_ignored(value):
    res = run(base_nodes(), [gw_edge(AP1, "lan2")], [switch(port_map={AP1: value})])
    assert switch_edges(res) == []
    assert f"{GW}--uplink--{AP1}" in by_id(res.edges)


def test_unknown_router_in_port_map_is_ignored():
    res = run(base_nodes(), [], [switch(port_map={"bb:bb:bb:bb:bb:bb": 3, "": 2})])
    assert switch_edges(res) == []


def test_duplicate_if_index_rows_are_dropped():
    snap = snapshot(ports=[port(1), port(5, oper="down"), port(5, oper="up"), port(2)])
    res = run(base_nodes(), [gw_edge(AP1, "lan2")], [switch(snap, port_map={AP1: 5})])
    assert [p["if_index"] for p in node_of(res)["attributes"]["ports"]] == [1, 2]
    assert switch_edges(res) == []  # port 5 no longer exists: no fact


def test_gateway_unknown_or_missing():
    # No gateway: node present, no gateway edge, owner entries still drawn.
    res = run(
        base_nodes(),
        [],
        [switch(port_map={AP1: 5})],
        fdb={SW_MAC: "lan2"},
        gateway_id=None,
    )
    assert [e["id"] for e in switch_edges(res)] == [f"{SID}--trunk--{AP1}"]
    # A gateway id that is no router node counts as unknown.
    res2 = run(base_nodes(), [], [switch()], fdb={SW_MAC: "lan2"}, gateway_id="nope")
    assert switch_edges(res2) == []


def test_duplicate_switch_entries_first_wins():
    a = switch(port_map={AP1: 5})
    b = switch(snapshot(bridge_mac=None), port_map={AP1: 6})
    res = run(base_nodes(), [], [a, b])
    assert [n["id"] for n in res.nodes if n.get("managed")] == [SID]
    assert by_id(res.edges)[f"{SID}--trunk--{AP1}"]["attributes"]["switch_port"] == 5


GARBAGE_SWITCHES: list[Any] = [
    None,
    "switch",
    [None, 1, "x", {}],
    [{"snapshot": None}],
    [{"snapshot": {"entry_id": ""}}],
    [{"snapshot": {"entry_id": 5}}],
    [{"snapshot": {"entry_id": "g", "ports": "abc", "device": [], "reachable": "yes"}}],
    [
        {
            "snapshot": {
                "entry_id": "g",
                "host": 7,
                "ports": [
                    None,
                    "p",
                    {"if_index": True},
                    {"if_index": "1"},
                    {
                        "if_index": 2,
                        "speed_mbps": "fast",
                        "rx_bps": -1,
                        "tx_bps": float("nan"),
                        "oper_state": 3,
                        "mac": "zz:zz:zz:zz:zz:zz",
                    },
                    {
                        "if_index": 3,
                        "speed_mbps": float("nan"),
                        "mac": "00:00:00:00:00:00",
                    },
                ],
                "device": {"bridge_mac": "not-a-mac", "sys_name": 4},
            },
            "port_map": {None: 2, 5: 3, AP1: "3", GW: [2]},
            "gateway_port": 9,
        }
    ],
    [
        {
            "snapshot": {"entry_id": "g", "ports": [{"if_index": 1}]},
            "port_map": [("a", 1)],
        }
    ],
]

GARBAGE_GRAPHS: list[tuple[Any, Any]] = [
    (None, None),
    ("nodes", 5),
    (
        [
            None,
            3,
            {"id": 4},
            {"type": "router"},
            {"id": GW, "type": "router", "attributes": "x"},
        ],
        [
            None,
            "e",
            {"id": None},
            {"id": "e1", "attributes": []},
            {"id": "e2", "from": GW, "to": AP1},
        ],
    ),
    (
        base_nodes(),
        [
            {
                "id": "x",
                "relationship": "lan_uplink",
                "from": GW,
                "to": AP1,
                "attributes": None,
            }
        ],
    ),
    ([{"id": GW, "type": "router"}, {"id": GW, "type": "client"}], []),
]


@pytest.mark.parametrize("switches", GARBAGE_SWITCHES)
@pytest.mark.parametrize(("nodes", "edges"), GARBAGE_GRAPHS)
@pytest.mark.parametrize(
    ("fdb", "trunk"),
    [
        (None, None),
        ("x", 3),
        ({5: "lan2", "bad": None, SW_MAC: 3}, {None: "lan2", 1: "x"}),
    ],
)
def test_garbage_never_raises_and_never_yields_a_fact(
    switches, nodes, edges, fdb, trunk
):
    res = build_switch_topology(
        nodes,
        edges,
        gateway_id=GW,
        gateway_fdb=fdb,
        gateway_trunk_map=trunk,
        switches=switches,
    )
    # Garbage may never produce an observed or configured edge.
    produced = [
        e
        for e in res.edges
        if isinstance(e, dict) and "switch:managed:" in f"{e.get('from')} {e.get('to')}"
    ]
    assert produced == []
    assert res.removed_edge_ids == () and res.removed_node_ids == ()
    # Whatever the caller passed in is handed back untouched, garbage included.
    if isinstance(nodes, list):
        assert [
            n for n in res.nodes if not (isinstance(n, dict) and n.get("managed"))
        ] == [n for n in nodes]


def test_garbage_port_values_are_unknown_not_zero():
    snap = {**GARBAGE_SWITCHES[7][0]["snapshot"], "reachable": True}
    res = run(base_nodes(), [], [{"snapshot": snap}])
    ports = node_of(res, "switch:managed:g")["attributes"]["ports"]
    assert [p["if_index"] for p in ports] == [2, 3]
    for p in ports:
        assert p["speed_mbps"] is None
        assert p["rx_bps"] is None and p["tx_bps"] is None
        assert p["oper_up"] is None
    node = node_of(res, "switch:managed:g")
    assert node["attributes"]["bridge_mac"] is None
    assert node["attributes"]["reachable"] is True
    garbled = {**snap, "reachable": "yes"}
    again = node_of(run([], [], [{"snapshot": garbled}]), "switch:managed:g")
    assert again["attributes"]["reachable"] is False  # only True is True


def test_mac_forms_are_normalised():
    for raw in (
        "C0:4A:00:11:22:33",
        "c0-4a-00-11-22-33",
        "c04a.0011.2233",
        "c04a00112233",
    ):
        res = run(base_nodes(), [], [switch()], fdb={raw: "lan2"})
        assert by_id(res.edges)[f"{GW}--switch--{SID}"]["attributes"][
            "gateway_port"
        ] == ("lan2"), raw
    for bad in ("c0:4a:00:11:22", "c0:4a:00:11:22:3g", "c0:4a:00:11:22:333", 12):
        res = run(base_nodes(), [], [switch()], fdb={bad: "lan2"})
        assert switch_edges(res) == [], bad


# --- pinned by the mutation loop ------------------------------------------------------


def test_result_is_frozen():
    import dataclasses

    res = run(base_nodes(), [], [switch()])
    with pytest.raises(dataclasses.FrozenInstanceError):
        res.nodes = []  # type: ignore[misc]


@pytest.mark.parametrize(
    "raw",
    [
        "c0:4a:00:11:22",  # five octets
        "c0:4a:00:11:22:33:44",  # seven
        "c0:4a:00:11:22:333",  # six parts, one too long
        "c0:4a:00:11:2:333",
        "c0:4a:00:11:22:3g",
        "00:00:00:00:00:00",  # all zero: no device
        "c04a0011223",
        "",
        None,
        12,
    ],
)
def test_mac_rejects_non_macs(raw):
    assert ts._mac(raw) is None


def test_mac_accepts_mac_forms():
    for raw in (
        "C0:4A:00:11:22:33",
        "c0-4a-00-11-22-33",
        "c04a.0011.2233",
        "c04a00112233",
    ):
        assert ts._mac(raw) == SW_MAC, raw


def test_zero_if_index_row_is_dropped_and_rate_zero_is_kept():
    rows = [port(0), {**port(1), "rx_bps": 0, "tx_bps": 0.0}, {"if_index": None}]
    ports = node_of(run([], [], [switch(snapshot(ports=rows))]))["attributes"]["ports"]
    assert [p["if_index"] for p in ports] == [1]
    assert (ports[0]["rx_bps"], ports[0]["tx_bps"]) == (0.0, 0.0)  # idle, not unknown


def test_snapshot_without_entry_id_gives_no_node():
    snap = snapshot()
    del snap["entry_id"]
    res = run(base_nodes(), [], [switch(snap)], fdb={SW_MAC: "lan2"})
    assert not any(n.get("managed") for n in res.nodes)
    assert res.edges == []


def test_non_lldp_edge_does_not_borrow_lldp_ports():
    # A plain lan_uplink whose gateway_port is unknown but which happens to
    # carry from_port/to_port keys is NOT placed on lan2 by them.
    edge = gw_edge(AP1, None)
    edge["attributes"].update({"from_port": "lan2", "to_port": "lan1", "ap_port": None})
    res = run(base_nodes(), [edge], [switch()], fdb={SW_MAC: "lan2"})
    assert by_id(res.edges)[edge["id"]] == edge
    # With an owner entry the router port stays unknown (not "lan1").
    res2 = run(base_nodes(), [edge], [switch(port_map={AP1: 3})], fdb={SW_MAC: "lan2"})
    assert by_id(res2.edges)[f"{SID}--trunk--{AP1}"]["attributes"]["ap_port"] is None


def test_router_uplink_without_lldp_counts_as_gateway_table():
    edge = lldp_edge(AP1, "lan2")
    edge["attributes"]["detection_method"] = "something_else"
    res = run(base_nodes(), [edge], [switch()], fdb={SW_MAC: "lan2"})
    a = by_id(res.edges)[f"{SID}--trunk--{AP1}"]["attributes"]
    assert a["detection_method"] == "gateway_port_shared"


def test_unknown_router_port_ignores_nameless_stats_rows():
    snap = snapshot(ports=[port(5, speed=100)])
    nodes = base_nodes()
    nodes[1]["attributes"]["port_stats"].append({"speed_mbps": 1000})  # no name
    edge = lldp_edge(AP1, "lan2")
    edge["attributes"]["to_port"] = None
    res = run(nodes, [edge], [switch(snap, port_map={AP1: 5})], fdb=LAN2)
    assert by_id(res.edges)[f"{SID}--trunk--{AP1}"]["attributes"]["conflict"] is None


def test_two_switches_each_keep_their_own_anchor():
    other = snapshot("zz", bridge_mac="c0:4a:00:00:00:99")
    res = run(
        base_nodes(),
        [gw_edge(AP2, "lan3")],
        [switch(), switch(other)],
        fdb={SW_MAC: "lan2", "c0:4a:00:00:00:99": "lan3"},
    )
    ups = {
        e["to"]: e["attributes"]["gateway_port"]
        for e in res.edges
        if e["from"] == GW and e["to"].startswith("switch:managed:")
    }
    assert ups == {SID: "lan2", "switch:managed:zz": "lan3"}
    assert (
        by_id(res.edges)[f"switch:managed:zz--trunk--{AP2}"]["attributes"]["provenance"]
        == "inferred"
    )
    other_first = snapshot("aa", bridge_mac=None)
    res2 = run(base_nodes(), [], [switch(), switch(other_first)], fdb={SW_MAC: "lan2"})
    assert node_of(res2)["attributes"]["gateway_port"] == "lan2"
    assert node_of(res2, "switch:managed:aa")["attributes"]["gateway_port"] is None


def test_gateway_port_down_on_switch_is_a_conflict():
    snap = snapshot(ports=[port(1, oper="down")])
    res = run(base_nodes(), [], [switch(snap, port_map={GW: 1})], fdb={SW_MAC: "lan2"})
    a = by_id(res.edges)[f"{GW}--switch--{SID}"]["attributes"]
    assert a["conflict"] == [{"reason": "port_down_router_online", "if_index": 1}]


def test_inferred_switch_with_odd_edges():
    inode, iedges = inferred_switch("lan2", [AP1])
    odd = [
        None,
        "edge",
        {"from": inode["id"], "to": AP2, "relationship": "lan_uplink"},  # no id
        {
            "id": "c1",
            "from": inode["id"],
            "to": "client:aa",
            "relationship": "has_client",
        },
    ]
    nodes = [*base_nodes(), inode, {"id": "client:aa", "type": "client"}]
    res = run(nodes, [*iedges, *odd], [switch()], fdb={SW_MAC: "lan2"})
    assert all(isinstance(i, str) for i in res.removed_edge_ids)
    assert "c1" in res.removed_edge_ids  # dangling edge of the removed node
    # Only routers get an edge from the managed switch, never a client.
    targets = {
        e["to"] for e in res.edges if isinstance(e, dict) and e.get("from") == SID
    }
    assert targets == {AP1}
    assert None in res.edges and "edge" in res.edges  # foreign items passed through


@pytest.mark.parametrize("bad", ["7", None, True, 0, -3, 2.0])
def test_single_bad_if_index_row_is_dropped(bad):
    rows = [{**port(1), "if_index": bad}, port(4)]
    ports = node_of(run([], [], [switch(snapshot(ports=rows))]))["attributes"]["ports"]
    assert [p["if_index"] for p in ports] == [4]


# --- review round of PR #92 (items 7-10) ---------------------------------------------


def test_two_switches_both_naming_the_gateway_keep_their_gateway_edges():
    # Item 7: the gateway may be on several switches (each names its own
    # gateway-facing port); only other routers are dropped when doubled.
    other = snapshot("sw2", bridge_mac="c0:4a:00:00:00:99")
    res = run(
        base_nodes(),
        [],
        [
            switch(port_map={GW: 1}, gateway_port="lan2"),
            switch(other, port_map={GW: 3}, gateway_port="lan3"),
        ],
    )
    ups = {
        e["to"]: (e["attributes"]["switch_port"], e["attributes"]["gateway_port"])
        for e in res.edges
        if e["from"] == GW
    }
    assert ups == {SID: (1, "lan2"), "switch:managed:sw2": (3, "lan3")}
    assert node_of(res)["attributes"]["ports"][0]["routers"] == [GW]


def test_configured_entry_replacing_lldp_edge_keeps_it_visible_as_conflict():
    # Item 8: AP1 is LLDP-verified directly on gateway lan3, the owner puts it
    # on switch port 2, the switch has no anchor. The entry stays, the LLDP
    # fact is shown in the conflict instead of vanishing silently.
    lldp = lldp_edge(AP1, "lan3", to_port="lan1")
    res = run(base_nodes(), [lldp], [switch(port_map={AP1: 2})])
    edge = by_id(res.edges)[f"{SID}--trunk--{AP1}"]
    assert edge["attributes"]["provenance"] == "configured"
    assert edge["attributes"]["switch_port"] == 2
    assert edge["attributes"]["conflict"] == [
        {
            "reason": "replaces_observed_uplink",
            "edge_id": lldp["id"],
            "detection_method": "lldp",
            "gateway_port": "lan3",
            "anchor_port": None,
        }
    ]
    assert lldp["id"] in res.removed_edge_ids


def test_configured_entry_on_other_port_than_anchor_conflicts():
    res = run(
        base_nodes(),
        [gw_edge(AP2, "lan3")],
        [switch(port_map={AP2: 6})],
        fdb={SW_MAC: "lan2"},
    )
    assert by_id(res.edges)[f"{SID}--trunk--{AP2}"]["attributes"]["conflict"] == [
        {
            "reason": "replaces_observed_uplink",
            "edge_id": f"{GW}--uplink--{AP2}",
            "detection_method": "arp_port",
            "gateway_port": "lan3",
            "anchor_port": "lan2",
        }
    ]


def test_configured_entry_refining_an_edge_on_the_anchor_port_is_no_conflict():
    res = run(
        base_nodes(),
        [gw_edge(AP1, "LAN2"), lldp_edge(AP2, "lan2")],
        [switch(port_map={AP1: 5, AP2: 6})],
        fdb={SW_MAC: "lan2"},
    )
    for ap in (AP1, AP2):
        assert by_id(res.edges)[f"{SID}--trunk--{ap}"]["attributes"]["conflict"] is None


def test_configured_entry_replacing_an_inferred_edge_is_no_conflict():
    inode, iedges = inferred_switch("lan3", [AP1, AP2])
    res = run([*base_nodes(), inode], iedges, [switch(port_map={AP1: 5})])
    assert by_id(res.edges)[f"{SID}--trunk--{AP1}"]["attributes"]["conflict"] is None


def test_mac_spellings_naming_different_ports_give_no_anchor():
    # Item 9: two spellings of the switch MAC, two ports: the MAC is dropped.
    fdb = {"C0:4A:00:11:22:33": "lan2", "c0-4a-00-11-22-33": "lan3"}
    res = run(base_nodes(), [], [switch()], fdb=fdb)
    assert switch_edges(res) == []
    same = {"C0:4A:00:11:22:33": "lan2", "c0-4a-00-11-22-33": "LAN2"}
    res2 = run(base_nodes(), [], [switch()], fdb=same)  # same port: fine
    assert len(switch_edges(res2)) == 1


def test_switch_mac_equal_to_a_router_id_is_ignored():
    snap = snapshot(bridge_mac=AP1)
    res = run(base_nodes(), [], [switch(snap)], fdb={AP1: "lan2"})
    assert switch_edges(res) == []


def test_port_names_keep_their_spelling():
    inode, iedges = inferred_switch("LAN2", [AP1, AP2])
    res = run([*base_nodes(), inode], iedges, [switch()], fdb={SW_MAC: "lan2"})
    assert inode["id"] in res.removed_node_ids  # matched case-insensitively
    assert node_of(res)["attributes"]["gateway_port"] == "lan2"  # FDB spelling
    res2 = run(base_nodes(), [gw_edge(AP1, "LAN2")], [switch()], fdb={SW_MAC: "LAN2"})
    up = by_id(res2.edges)[f"{GW}--switch--{SID}"]
    assert up["attributes"]["gateway_port"] == "LAN2"
    assert f"{SID}--trunk--{AP1}" in by_id(res2.edges)


def test_mesh_member_edge_is_replaced_without_conflict():
    mesh = {
        "id": f"{GW}--mesh--{AP1}",
        "from": GW,
        "to": AP1,
        "relationship": "mesh_member",
        "inferred": True,
        "attributes": {"link_type": "unknown", "detection_method": "subnet_fallback"},
    }
    res = run(base_nodes(), [mesh], [switch(port_map={AP1: 5})])
    assert mesh["id"] in res.removed_edge_ids
    assert by_id(res.edges)[f"{SID}--trunk--{AP1}"]["attributes"]["conflict"] is None


def test_owner_port_outside_an_ambiguous_observation_conflicts():
    res = run(
        base_nodes(),
        [],
        [switch(gateway_port="lan4")],
        fdb={SW_MAC: "lan2"},
        trunk={SW_HOST: "lan3"},
    )
    a = by_id(res.edges)[f"{GW}--switch--{SID}"]["attributes"]
    assert (a["provenance"], a["gateway_port"]) == ("configured", "lan4")
    assert a["conflict"] == [
        {
            "reason": "gateway_port_differs",
            "observed": ["lan2", "lan3"],
            "configured": "lan4",
        }
    ]
    res2 = run(
        base_nodes(),
        [],
        [switch(gateway_port="LAN3")],
        fdb={SW_MAC: "lan2"},
        trunk={SW_HOST: "lan3"},
    )
    a2 = by_id(res2.edges)[f"{GW}--switch--{SID}"]["attributes"]
    assert (a2["provenance"], a2["conflict"]) == ("configured", None)


def test_assumed_wan_port_is_not_compared_or_copied():
    # "wan" on DHCP/ARP gateway edges is hard-coded (topology_mesh.py:905).
    snap = snapshot(ports=[port(5, speed=100)])
    res = run(
        base_nodes(),
        [gw_edge(AP1, "lan2")],
        [switch(snap, port_map={AP1: 5})],
        fdb=LAN2,
    )
    a = by_id(res.edges)[f"{SID}--trunk--{AP1}"]["attributes"]
    assert a["ap_port"] is None
    assert a["conflict"] is None


def test_unanchored_switch_never_reroutes_edges_without_gateway_port():
    # Item 10: anchor without a port (owner named only the switch port), an
    # inferred lan2 switch present: an edge without gateway_port stays put.
    inode, iedges = inferred_switch("lan2", [AP1, AP2])
    loose = gw_edge(AP3, None)
    res = run([*base_nodes(), inode], [*iedges, loose], [switch(port_map={GW: 1})])
    assert by_id(res.edges)[loose["id"]] == loose
    assert inode["id"] in by_id(res.nodes)
    assert not any(e["from"] == SID for e in res.edges)
    res2 = run([*base_nodes(), inode], [*iedges, loose], [switch()])
    assert by_id(res2.edges)[loose["id"]] == loose


def test_fdb_rows_without_a_usable_port_are_skipped():
    res = run(base_nodes(), [], [switch()], fdb={SW_MAC: "  "}, trunk={SW_HOST: "lan3"})
    a = by_id(res.edges)[f"{GW}--switch--{SID}"]["attributes"]
    assert (a["detection_method"], a["gateway_port"]) == ("arp_port", "lan3")


# --- switch_identity (package 5b: the switch is never a client) ---------------------


def test_switch_identity() -> None:
    snap = {
        "host": " 10.10.10.10 ",
        "device": {"bridge_mac": "C0-4A-00-11-22-33"},
        "ports": [
            {"if_index": 1, "mac": "c0:4a:00:11:22:34"},
            {"if_index": 2, "mac": "00:00:00:00:00:00"},
            {"if_index": 3, "mac": None},
            "garbage",
        ],
    }
    assert ts.switch_identity(snap) == (
        frozenset({"c0:4a:00:11:22:33", "c0:4a:00:11:22:34"}),
        "10.10.10.10",
    )
    for odd in (None, [], "x", {"ports": "x", "device": 3, "host": 5}):
        assert ts.switch_identity(odd) == (frozenset(), None)
