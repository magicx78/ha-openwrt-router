"""One uplink per router, measured before derived, never a loop (1.59.2).

Characterisation of a real six-router fleet (read from the live instance's
topology snapshot on 2026-12-06, anonymised: no MAC, IP or hostname of the
real devices). The browser check of 1.59.1 showed three wrong uplinks:

* ``ap-c`` (cabled to gateway port lan2) and ``ap-e`` (shop AP, hangs on
  ``ap-c`` over an 802.11s mesh) both list the other as a mesh client, so the
  mesh produced ``wifi_uplink`` edges in BOTH directions: a loop, and ``ap-c``
  got a second parent that the panel picked ("WiFi Mesh").
* ``ap-d`` (a repeater without WAN port, cabled lan1 -> ``ap-x`` lan2) runs
  lldpd; ``ap-x`` does not report it back. lldpd on ``ap-x`` sends its MAC as
  port id and "lan2" as port description, so the edge carried a MAC as port,
  the orientation fell back to sorting the router ids and pointed
  ``ap-d -> ap-x``, and the gateway's ARP table added "gateway lan1 -> ap-d
  wan" (``ap-d`` is behind ``ap-x`` on the same gateway port).

Fleet as cabled: gateway lan1 -> ap-x wan; ap-x lan3 -> ap-b wan (LLDP both
ways); gateway lan2 -> ap-c wan; ap-x lan2 -> ap-d lan1 (LLDP one way);
ap-c ~mesh~ ap-e.
"""

from __future__ import annotations

import re

from custom_components.openwrt_router.coordinator import OpenWrtCoordinatorData
from custom_components.openwrt_router.topology_mesh import _detect_inter_router_edges

GW, A, B, C, D, E = (
    "gw_192.0.2.1",
    "ap-x_192.0.2.2",
    "ap-b_192.0.2.3",
    "ap-c_192.0.2.4",
    "ap-d_192.0.2.5",
    "ap-e_192.0.2.6",
)
HOST = {
    GW: "192.0.2.1",
    A: "192.0.2.2",
    B: "192.0.2.3",
    C: "192.0.2.4",
    D: "192.0.2.5",
    E: "192.0.2.6",
}
MAC = {
    GW: "02:00:00:00:00:01",
    A: "02:00:00:00:00:02",
    B: "02:00:00:00:00:03",
    C: "02:00:00:00:00:04",
    D: "02:00:00:00:00:05",
    E: "02:00:00:00:00:06",
}
MESH_MAC_C = "06:00:00:00:00:04"
MESH_MAC_E = "06:00:00:00:00:06"
_MAC_RE = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$", re.IGNORECASE)
_ROUTER_RELS = {"lan_uplink", "wifi_uplink", "mesh_member", "router_uplink"}


def _port(name: str, carrier: bool, speed: int | None = 1000) -> dict:
    # netifd keeps an unplugged DSA port "up" (bridge member); carrier is the link
    return {
        "name": name,
        "up": True,
        "carrier": carrier,
        "speed_mbps": speed if carrier else None,
    }


def _lldp(local: str, peer: str, port_id: str, port_descr: str) -> dict:
    return {
        "local_interface": local,
        "chassis_id": MAC[peer],
        "chassis_name": peer.split("_")[0],
        "management_ip": HOST[peer],
        "port_id": port_id,
        "port_descr": port_descr,
        "capabilities": ["Bridge", "Router"],
    }


def _router(rid: str, **kw) -> OpenWrtCoordinatorData:
    data = OpenWrtCoordinatorData()
    data.router_info = {"mac": MAC[rid], "hostname": rid.split("_")[0]}
    data.wan_status = kw.get("wan_status") or {"wan_found": False}
    data.wan_connected = bool(kw.get("wan_connected"))
    data.lldp_neighbors = kw.get("lldp") or []
    data.clients = kw.get("clients") or []
    data.sta_interfaces = kw.get("sta") or []
    data.port_stats = kw.get("ports") or []
    data.trunk_port_map = kw.get("trunk") or {}
    data.port_vlan_map = kw.get("vlans") or {}
    data.port_fdb_map = {}
    data.dhcp_leases = {}
    return data


def _fleet(
    gateway_sees_e: bool = False,
) -> list[tuple[str, str, OpenWrtCoordinatorData]]:
    trunk = {HOST[A]: "lan1", HOST[B]: "lan1", HOST[C]: "lan2", HOST[D]: "lan1"}
    if gateway_sees_e:
        trunk[HOST[E]] = "lan2"
    routers = {
        GW: _router(
            GW,
            wan_status={"connected": True, "proto": "pppoe", "wan_found": True},
            wan_connected=True,
            ports=[
                _port("wan", True),
                _port("lan1", True),
                _port("lan2", True),
                _port("lan3", False),
            ],
            trunk=trunk,
            vlans={"lan1": [10, 20, 30, 40], "lan2": [10, 20, 30, 40]},
        ),
        A: _router(
            A,
            ports=[
                _port("wan", True),
                _port("lan1", False),
                _port("lan2", True),
                _port("lan3", True),
            ],
            lldp=[_lldp("lan3", B, MAC[B][:-1] + "4", "wan")],
            vlans={"lan2": [10, 20, 30, 40, 99], "lan3": [10, 20, 30, 40]},
        ),
        B: _router(
            B,
            ports=[
                _port("wan", True),
                _port("lan1", True, 100),
                _port("lan2", False),
                _port("lan3", False),
            ],
            lldp=[_lldp("wan", A, MAC[A][:-1] + "9", "lan3")],
        ),
        C: _router(
            C,
            ports=[
                _port("wan", True),
                _port("lan1", False),
                _port("lan2", True),
                _port("lan3", False),
            ],
            sta=[{"ifname": "mesh-shop", "mode": "mesh", "mac": MESH_MAC_C}],
            clients=[{"mac": MESH_MAC_E.upper(), "signal": -65}],
        ),
        # repeater: only LAN ports, lldpd reports ap-x's port as MAC + description
        D: _router(
            D,
            ports=[_port("lan1", True), _port("lan2", False)],
            lldp=[_lldp("lan1", A, MAC[A], "lan2")],
        ),
        # shop AP: one socket, nothing plugged in, mesh backhaul to ap-c
        E: _router(
            E,
            ports=[_port("eth0", False)],
            sta=[{"ifname": "mesh-shop", "mode": "mesh", "mac": MESH_MAC_E}],
            clients=[{"mac": MESH_MAC_C.upper(), "signal": -55}],
        ),
    }
    return [(rid, HOST[rid], data) for rid, data in routers.items()]


def _uplinks(edges: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for edge in edges:
        if edge["relationship"] in _ROUTER_RELS:
            out.setdefault(edge["to"], []).append(edge)
    return out


def _edges(**kw) -> list[dict]:
    return _detect_inter_router_edges([], _fleet(**kw))


def test_every_ap_has_exactly_one_uplink():
    ups = _uplinks(_edges())
    assert GW not in ups
    assert {rid: len(es) for rid, es in ups.items()} == {A: 1, B: 1, C: 1, D: 1, E: 1}


def test_parents_follow_the_cabling_and_the_mesh():
    ups = _uplinks(_edges())
    parent = {rid: es[0]["from"] for rid, es in ups.items()}
    assert parent == {A: GW, B: A, C: GW, D: A, E: C}
    assert ups[C][0]["relationship"] == "lan_uplink"
    assert ups[C][0]["attributes"]["gateway_port"] == "lan2"
    assert ups[E][0]["relationship"] == "wifi_uplink"


def test_mesh_pair_is_not_a_loop():
    edges = [e for e in _edges() if e["relationship"] in _ROUTER_RELS]
    pairs = {(e["from"], e["to"]) for e in edges}
    assert not any((to, frm) in pairs for frm, to in pairs)


def test_one_way_lldp_with_mac_port_id_uses_the_port_description():
    edge = _uplinks(_edges())[D][0]
    attrs = edge["attributes"]
    assert edge["relationship"] == "router_uplink"
    assert (attrs["from_port"], attrs["to_port"]) == ("lan2", "lan1")
    assert attrs["vlan_tags"] == [10, 20, 30, 40, 99]


def test_no_edge_names_a_port_the_device_lacks():
    fleet = {rid: data for rid, _h, data in _fleet()}
    for edge in _edges():
        if edge["relationship"] not in _ROUTER_RELS:
            continue
        attrs = edge["attributes"]
        for key in ("from_port", "to_port", "gateway_port", "ap_port"):
            value = attrs.get(key)
            assert not (value and _MAC_RE.match(str(value))), (edge["id"], key)
        ap_port = attrs.get("ap_port") or attrs.get("to_port")
        if ap_port:
            names = {p["name"] for p in fleet[edge["to"]].port_stats}
            assert ap_port in names, (edge["id"], ap_port)


def test_gateway_arp_for_the_shop_ap_does_not_win_over_the_mesh():
    # the gateway's ARP sees ap-e behind lan2 (it hangs behind ap-c there)
    ups = _uplinks(_edges(gateway_sees_e=True))
    assert len(ups[E]) == 1
    assert ups[E][0]["from"] == C


# --- direction evidence (review P1) ------------------------------------------
# LLDP proves that two routers are cabled, not which one is upstream. Without
# evidence for the direction (WAN/uplink port side, gateway reachability, hop
# depth) the edge is a measured link of unknown direction: it stays in the
# snapshot, flagged, and never pushes aside an uplink whose direction is backed.


def _unanchored_pair(
    rid_p: str, rid_q: str
) -> list[tuple[str, str, OpenWrtCoordinatorData]]:
    """Gateway ARP sees both APs on lan1; the APs see each other on lan2 only."""
    hosts = {rid_p: "192.0.2.21", rid_q: "192.0.2.22"}
    macs = {rid_p: "02:00:00:00:00:21", rid_q: "02:00:00:00:00:22"}

    def ap(rid: str, peer: str) -> OpenWrtCoordinatorData:
        data = OpenWrtCoordinatorData()
        data.router_info = {"mac": macs[rid], "hostname": rid}
        data.wan_status = {"wan_found": False}
        data.lldp_neighbors = [
            {
                "local_interface": "lan2",
                "chassis_id": macs[peer],
                "chassis_name": peer,
                "management_ip": hosts[peer],
                "port_id": "lan2",
                "port_descr": "lan2",
                "capabilities": ["Bridge"],
            }
        ]
        data.port_stats = [_port("lan1", True), _port("lan2", True)]
        return data

    gw = _router(
        GW,
        wan_status={"connected": True, "proto": "pppoe", "wan_found": True},
        wan_connected=True,
        ports=[_port("wan", True), _port("lan1", True)],
        trunk={hosts[rid_p]: "lan1", hosts[rid_q]: "lan1"},
    )
    return [
        (GW, HOST[GW], gw),
        (rid_p, hosts[rid_p], ap(rid_p, rid_q)),
        (rid_q, hosts[rid_q], ap(rid_q, rid_p)),
    ]


def test_lldp_link_without_direction_evidence_keeps_the_backed_uplinks():
    # red with the first 1.59.2 draft: the LLDP edge (rank 5) oriented by id
    # order pushed the gateway's ARP uplink of one AP aside
    edges = _detect_inter_router_edges([], _unanchored_pair("ap-p", "ap-q"))
    parents = {e["to"]: e["from"] for e in edges if e["relationship"] == "lan_uplink"}
    assert parents == {"ap-p": GW, "ap-q": GW}
    link = next(e for e in edges if e["relationship"] == "router_uplink")
    assert link["attributes"]["direction_known"] is False


def test_unknown_direction_does_not_follow_the_id_order():
    for names in (("ap-p", "ap-q"), ("ap-q", "ap-p"), ("zz", "aa")):
        edges = _detect_inter_router_edges([], _unanchored_pair(*names))
        backed = [
            e
            for e in edges
            if e["relationship"] in _ROUTER_RELS
            and e["attributes"].get("direction_known") is not False
        ]
        assert {(e["from"], e["to"]) for e in backed} == {
            (GW, names[0]),
            (GW, names[1]),
        }


def test_real_fleet_lldp_links_have_a_backed_direction():
    # aP5 <-> aPclient1 is anchored by aPclient1's WAN link, aP3 by its WAN port
    edges = _edges()
    for edge in edges:
        if edge["relationship"] == "router_uplink":
            assert edge["attributes"].get("direction_known") is not False, edge["id"]
    ups = _uplinks(edges)
    assert all(len(es) == 1 for es in ups.values())


def test_ap_port_is_the_socket_with_link_not_an_empty_wan():
    from custom_components.openwrt_router.topology_mesh import _ap_uplink_port

    data = _router(
        D, ports=[_port("wan", False), _port("lan1", True), _port("lan2", False)]
    )
    assert _ap_uplink_port(data) == "lan1"
    data = _router(D, ports=[_port("wan", True), _port("lan1", True)])
    assert _ap_uplink_port(data) == "wan"
    data = _router(D, ports=[_port("lan1", True), _port("lan2", True)])
    assert _ap_uplink_port(data) is None


def test_unknown_direction_leaves_no_router_without_its_fallback():
    # review P1: gateway ARP does not see the pair, so only the subnet
    # fallback can attach them; the undirected LLDP link must not block it
    fleet = _unanchored_pair("ap-p", "ap-q")
    fleet[0][2].trunk_port_map = {}
    edges = _detect_inter_router_edges([], fleet)
    parents = {
        e["to"]: e["from"]
        for e in edges
        if e["relationship"] in _ROUTER_RELS
        and e["attributes"].get("direction_known") is not False
    }
    assert parents == {"ap-p": GW, "ap-q": GW}


def test_unknown_direction_pair_is_no_switch_in_either_id_order():
    # review P2: a cabled pair on one gateway port is no proof of a switch,
    # and the outcome must not depend on which id sorts first
    from custom_components.openwrt_router.topology_mesh import _detect_switch_nodes

    for names in (("ap-p", "ap-q"), ("ap-q", "ap-p")):
        fleet = _unanchored_pair(*names)
        edges = _detect_inter_router_edges([], fleet)
        roles = {GW: "gateway", names[0]: "ap", names[1]: "ap"}
        switches, _new, replaced = _detect_switch_nodes(edges, fleet, roles)
        assert switches == []
        assert replaced == set()
    # a third AP on the same port: neither pair member may join its switch
    # just because its id sorts first
    for names in (("ap-p", "ap-q"), ("ap-q", "ap-p")):
        fleet = _unanchored_pair(*names)
        third = _router(GW)
        third.router_info = {"mac": "02:00:00:00:00:23", "hostname": "ap-r"}
        third.port_stats = [_port("wan", True)]
        fleet[0][2].trunk_port_map["192.0.2.23"] = "lan1"
        fleet.append(("ap-r", "192.0.2.23", third))
        edges = _detect_inter_router_edges([], fleet)
        roles = {GW: "gateway", "ap-p": "ap", "ap-q": "ap", "ap-r": "ap"}
        _sw, _new, replaced = _detect_switch_nodes(edges, fleet, roles)
        rerouted = {e["to"] for e in edges if e["id"] in replaced}
        assert not rerouted & {"ap-p", "ap-q"}
