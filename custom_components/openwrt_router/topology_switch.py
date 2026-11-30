"""Managed (SNMP) switch in the mesh topology — pure logic, no I/O.

Contract: ``docs/plans/2026-11-30-managed-switch.md`` section 7.4 and 7.6.

Input: the mesh node and edge lists as ``topology_mesh.build_mesh_snapshot``
holds them after ``_detect_switch_nodes``, the gateway's address tables
(``port_fdb_map`` {mac -> port}, ``trunk_port_map`` {ip -> port}) and zero or
more switch snapshots with the owner's port map. Output: new node and edge
lists with the managed switch node(s) and their edges. Nothing here touches
``hass``, the network, the coordinator or the API, and the input is never
mutated.

"Truth or unknown": an edge is drawn as a fact only when it is observed (the
gateway's address table places the switch on a port) or configured by the
owner; every produced edge says which (``attributes.provenance``). A router
the gateway table only places behind the switch's gateway port gets an
``inferred`` edge without a switch port. Ambiguous input yields no edge.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

_LOGGER = logging.getLogger(__name__)

# Same values as topology_mesh.MESH_SOURCE, const.SOURCE_LLDP and
# const.CONNECTION_TYPE_ROUTER_UPLINK; duplicated so this module stays free of
# Home Assistant imports (a test pins them equal).
MESH_SOURCE = "ha-openwrt.mesh_aggregator"
SOURCE_LLDP = "lldp"
REL_ROUTER_UPLINK = "router_uplink"
REL_LAN_UPLINK = "lan_uplink"

PROVENANCE_OBSERVED = "observed"
PROVENANCE_CONFIGURED = "configured"
PROVENANCE_INFERRED = "inferred"

METHOD_FDB = "fdb"
METHOD_ARP_PORT = "arp_port"
METHOD_MANUAL = "manual"
METHOD_GATEWAY_PORT_SHARED = "gateway_port_shared"
METHOD_LLDP_VIA_SWITCH = "lldp_via_switch"

CONFLICT_PORT_DOWN = "port_down_router_online"
CONFLICT_SPEED = "speed_mismatch"
CONFLICT_GATEWAY_PORT = "gateway_port_differs"
CONFLICT_OTHER_UPLINK = "router_has_other_uplink"
CONFLICT_REPLACES = "replaces_observed_uplink"

INFERENCE_REASON = "behind_managed_switch"
NODE_ID_PREFIX = "switch:managed:"

# ifOperStatus values that mean "no link on this port".
_OPER_DOWN = frozenset({"down", "lower_layer_down", "not_present"})


@dataclass(frozen=True)
class SwitchTopologyResult:
    """Complete new node/edge lists plus what was taken out of the input."""

    nodes: list[Any]
    edges: list[Any]
    removed_node_ids: tuple[str, ...]
    removed_edge_ids: tuple[str, ...]


@dataclass(frozen=True)
class _Port:
    if_index: int
    name: str | None
    alias: str | None
    oper_state: str | None
    admin_state: str | None
    speed_mbps: int | None
    rx_bps: float | None
    tx_bps: float | None


@dataclass
class _Switch:
    entry_id: str
    node_id: str
    host: str | None
    reachable: bool
    device: Mapping[str, Any]
    ports: dict[int, _Port]
    macs: frozenset[str]
    port_map: dict[str, int]
    gateway_port: str | None


# ---------------------------------------------------------------------------
# Defensive readers
# ---------------------------------------------------------------------------


def _str(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _pos_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if value > 0 else None


def _speed(value: Any) -> int | None:
    """Known, non-zero speed in Mbit/s, else None (0 means unknown)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if math.isnan(value) or value <= 0:
        return None
    return int(value)


def _rate(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if math.isnan(value) or value < 0:
        return None
    return float(value)


def _mac(value: Any) -> str | None:
    """``aa:bb:cc:dd:ee:ff`` lower-case, or None when not a MAC."""
    if not isinstance(value, str):
        return None
    hexes = value.strip().lower().replace("-", ":").replace(".", "")
    parts = hexes.split(":") if ":" in hexes else []
    if not parts and len(hexes) == 12:
        parts = [hexes[i : i + 2] for i in range(0, 12, 2)]
    if len(parts) != 6 or any(len(p) != 2 for p in parts):
        return None
    try:
        octets = [int(p, 16) for p in parts]
    except ValueError:
        return None
    if not any(octets):
        return None
    return ":".join(f"{o:02x}" for o in octets)


def _port_name(value: Any) -> str | None:
    """Port name as the source spells it (compare with ``_same_port``)."""
    return _str(value)


def _port_key(port: str | None) -> str | None:
    return port.casefold() if port is not None else None


def _same_port(a: str | None, b: str | None) -> bool:
    """Case-insensitive port comparison; an unknown port matches nothing."""
    return a is not None and b is not None and a.casefold() == b.casefold()


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _attrs(item: Any) -> Mapping[str, Any]:
    return _mapping(_mapping(item).get("attributes"))


def _id(item: Any) -> str | None:
    return _str(_mapping(item).get("id"))


def _is_wired_uplink(edge: Mapping[str, Any]) -> bool:
    """Same rule as topology_mesh._is_wired_uplink_edge."""
    rel = edge.get("relationship")
    if rel == REL_LAN_UPLINK:
        return True
    return rel == REL_ROUTER_UPLINK and _attrs(edge).get("link_type") != "wifi"


def _is_uplink(edge: Mapping[str, Any]) -> bool:
    return edge.get("relationship") in (
        REL_LAN_UPLINK,
        REL_ROUTER_UPLINK,
        "wifi_uplink",
        "mesh_member",
    )


def _is_lldp(edge: Mapping[str, Any]) -> bool:
    return (
        edge.get("relationship") == REL_ROUTER_UPLINK
        and _attrs(edge).get("detection_method") == SOURCE_LLDP
    )


def _edge_gateway_port(edge: Mapping[str, Any]) -> str | None:
    attrs = _attrs(edge)
    port = _port_name(attrs.get("gateway_port"))
    if port is None and _is_lldp(edge):
        port = _port_name(attrs.get("from_port"))
    return port


def _edge_router_port(edge: Mapping[str, Any]) -> str | None:
    """Router-side port, only from LLDP ``to_port``.

    ``ap_port`` on DHCP/ARP gateway edges is the hard-coded assumption "wan"
    (topology_mesh.py:905, :948), not a measurement, so it is never used.
    """
    return _port_name(_attrs(edge).get("to_port")) if _is_lldp(edge) else None


# ---------------------------------------------------------------------------
# Input parsing
# ---------------------------------------------------------------------------


def _parse_ports(raw: Any) -> dict[int, _Port]:
    rows: dict[int, _Port] = {}
    duplicates: set[int] = set()
    for row in raw if isinstance(raw, (list, tuple)) else []:
        if not isinstance(row, Mapping):
            continue
        idx = _pos_int(row.get("if_index"))
        if idx is None:
            continue
        if idx in rows:
            duplicates.add(idx)
            continue
        rows[idx] = _Port(
            if_index=idx,
            name=_str(row.get("name")),
            alias=_str(row.get("alias")),
            oper_state=_str(row.get("oper_state")),
            admin_state=_str(row.get("admin_state")),
            speed_mbps=_speed(row.get("speed_mbps")),
            rx_bps=_rate(row.get("rx_bps")),
            tx_bps=_rate(row.get("tx_bps")),
        )
    for idx in duplicates:
        # Two rows for one ifIndex: neither can be trusted.
        _LOGGER.debug("Managed switch: duplicate ifIndex %s dropped", idx)
        del rows[idx]
    return dict(sorted(rows.items()))


def _port_macs(raw: Any) -> set[str]:
    macs: set[str] = set()
    for row in raw if isinstance(raw, (list, tuple)) else []:
        mac = _mac(_mapping(row).get("mac"))
        if mac:
            macs.add(mac)
    return macs


def _parse_port_map(raw: Any, ports: Mapping[int, _Port]) -> dict[str, int]:
    result: dict[str, int] = {}
    for key, value in _mapping(raw).items():
        rid = _str(key)
        idx = _pos_int(value)
        if rid is None or idx is None or idx not in ports:
            _LOGGER.debug("Managed switch: port map entry %r -> %r ignored", key, value)
            continue
        result[rid] = idx
    return result


def _parse_switch(raw: Any) -> _Switch | None:
    item = _mapping(raw)
    snap = _mapping(item.get("snapshot"))
    entry_id = _str(snap.get("entry_id"))
    if entry_id is None:
        return None
    ports = _parse_ports(snap.get("ports"))
    device = _mapping(snap.get("device"))
    macs = _port_macs(snap.get("ports"))
    bridge = _mac(device.get("bridge_mac"))
    if bridge:
        macs.add(bridge)
    return _Switch(
        entry_id=entry_id,
        node_id=f"{NODE_ID_PREFIX}{entry_id}",
        host=_str(snap.get("host")),
        reachable=snap.get("reachable") is True,
        device=device,
        ports=ports,
        macs=frozenset(macs),
        port_map=_parse_port_map(item.get("port_map"), ports),
        gateway_port=_port_name(item.get("gateway_port")),
    )


def switch_identity(snapshot: Any) -> tuple[frozenset[str], str | None]:
    """MACs (bridge MAC and port MACs, normalised) and host of a snapshot.

    ``topology_mesh`` uses them to keep the switch itself out of the client
    list (contract 7.8): the switch is a node, never a client.
    """
    snap = _mapping(snapshot)
    macs = _port_macs(snap.get("ports"))
    bridge = _mac(_mapping(snap.get("device")).get("bridge_mac"))
    if bridge:
        macs.add(bridge)
    return frozenset(macs), _str(snap.get("host"))


def _parse_switches(raw: Any, gateway_id: str | None) -> list[_Switch]:
    switches: dict[str, _Switch] = {}
    for item in raw if isinstance(raw, (list, tuple)) else []:
        sw = _parse_switch(item)
        if sw is None or sw.entry_id in switches:
            continue
        switches[sw.entry_id] = sw
    ordered = [switches[k] for k in sorted(switches)]
    # A router the owner placed on two switches has no known place. The
    # gateway is exempt: it may feed several switches, each naming its own
    # gateway-facing port (contract 7.2/7.4).
    seen: dict[str, int] = {}
    for sw in ordered:
        for rid in sw.port_map:
            seen[rid] = seen.get(rid, 0) + 1
    for sw in ordered:
        for rid in [r for r in sw.port_map if seen[r] > 1 and r != gateway_id]:
            _LOGGER.debug("Managed switch: %s mapped on several switches", rid)
            del sw.port_map[rid]
    return ordered


# ---------------------------------------------------------------------------
# Building blocks
# ---------------------------------------------------------------------------


def _router_port_speed(router: Mapping[str, Any], port: str | None) -> int | None:
    stats = _attrs(router).get("port_stats")
    for row in stats if isinstance(stats, (list, tuple)) else []:
        if _same_port(_port_name(_mapping(row).get("name")), port):
            return _speed(_mapping(row).get("speed_mbps"))
    return None


def _is_online(router: Mapping[str, Any]) -> bool:
    return _attrs(router).get("node_status") == "online"


def _sorted_conflicts(conflicts: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    if not conflicts:
        return None
    return sorted(conflicts, key=lambda c: (c["reason"], repr(sorted(c.items()))))


def _port_conflicts(
    sw: _Switch,
    if_index: int | None,
    router: Mapping[str, Any],
    router_port: str | None,
    *,
    wired: bool,
) -> list[dict[str, Any]]:
    """Port-down and speed contradictions for one router on one switch port.

    ``if_index`` comes from the parsed port map, which only keeps ports the
    switch reports, so it is either None or a key of ``sw.ports``.
    """
    if if_index is None or not sw.reachable:
        return []
    port = sw.ports[if_index]
    conflicts: list[dict[str, Any]] = []
    if port.oper_state in _OPER_DOWN and wired and _is_online(router):
        conflicts.append({"reason": CONFLICT_PORT_DOWN, "if_index": if_index})
    router_mbps = _router_port_speed(router, router_port)
    if (
        port.speed_mbps is not None
        and router_mbps is not None
        and port.speed_mbps != router_mbps
    ):
        conflicts.append(
            {
                "reason": CONFLICT_SPEED,
                "switch_mbps": port.speed_mbps,
                "router_mbps": router_mbps,
                "router_port": router_port,
            }
        )
    return conflicts


def _edge(
    edge_id: str,
    src: str,
    dst: str,
    *,
    method: str,
    provenance: str,
    switch_port: int | None,
    gateway_port: str | None,
    ap_port: str | None,
    conflicts: list[dict[str, Any]],
) -> dict[str, Any]:
    inferred = provenance == PROVENANCE_INFERRED
    return {
        "id": edge_id,
        "from": src,
        "to": dst,
        "relationship": REL_LAN_UPLINK,
        "source": MESH_SOURCE,
        "inferred": inferred,
        "inference_reason": INFERENCE_REASON if inferred else None,
        "attributes": {
            "link_type": "lan",
            "detection_method": method,
            "provenance": provenance,
            "switch_port": switch_port,
            "gateway_port": gateway_port,
            "ap_port": ap_port,
            "conflict": _sorted_conflicts(conflicts),
        },
    }


@dataclass
class _Anchor:
    gateway_port: str | None
    method: str
    provenance: str
    conflicts: list[dict[str, Any]]


def _observations(
    sw: _Switch,
    fdb: Mapping[str, str],
    trunk: Mapping[str, str],
    router_macs: frozenset[str],
) -> tuple[list[str], str]:
    """Gateway ports the address tables place the switch on, and the method.

    Ports are compared case-insensitively; the FDB spelling wins. A switch
    MAC that is also a router's id says nothing about the switch.
    """
    ports: dict[str, str] = {}
    for mac in sorted(sw.macs - router_macs):
        if mac in fdb:
            ports.setdefault(fdb[mac].casefold(), fdb[mac])
    method = METHOD_FDB if ports else METHOD_ARP_PORT
    trunk_port = trunk.get(sw.host) if sw.host else None
    if trunk_port:
        ports.setdefault(trunk_port.casefold(), trunk_port)
    if len(ports) > 1:
        _LOGGER.debug(
            "Managed switch %s: address tables disagree (%s) — no anchor",
            sw.entry_id,
            sorted(ports),
        )
    return [ports[k] for k in sorted(ports)], method


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def build_switch_topology(
    nodes: Sequence[Any],
    edges: Sequence[Any],
    *,
    gateway_id: str | None,
    gateway_fdb: Mapping[str, Any] | None,
    gateway_trunk_map: Mapping[str, Any] | None,
    switches: Sequence[Any],
) -> SwitchTopologyResult:
    """Add managed switch nodes and their edges to a mesh snapshot.

    Rules (plan section 4, contract 7.4):

    - a switch node is always present for every valid switch snapshot;
    - gateway -> switch only when observed (switch MAC in the gateway FDB,
      or its IP in the trunk map) or configured by the owner, else no edge;
    - switch -> router with the switch port when the owner entered it;
      ``inferred`` without a port when only the gateway table (or LLDP)
      puts the router behind the switch's anchored gateway port;
    - the managed switch replaces the inferred ``switch:{gw}:{port}`` node
      only when anchored on that port;
    - contradictions keep the edge and set ``attributes.conflict``.
    """
    node_list = list(nodes) if isinstance(nodes, (list, tuple)) else []
    edge_list = list(edges) if isinstance(edges, (list, tuple)) else []
    parsed = _parse_switches(switches, _str(gateway_id))
    if not parsed:
        return SwitchTopologyResult(node_list, edge_list, (), ())

    routers: dict[str, Mapping[str, Any]] = {}
    node_by_id: dict[str, Mapping[str, Any]] = {}
    for node in node_list:
        nid = _id(node)
        if nid is None or nid in node_by_id:
            continue
        node_by_id[nid] = node
        if node.get("type") == "router":
            routers[nid] = node

    gw = _str(gateway_id)
    if gw not in routers:
        gw = None
    fdb = _parse_fdb(gateway_fdb)
    router_macs = frozenset(m for rid in routers if (m := _mac(rid)))
    trunk = {
        k: p
        for k, v in _mapping(gateway_trunk_map).items()
        if isinstance(k, str) and (p := _port_name(v))
    }

    # Uplink edges per target router (input order).
    uplinks: dict[str, list[Mapping[str, Any]]] = {}
    for edge in edge_list:
        if isinstance(edge, Mapping) and _is_uplink(edge) and _id(edge):
            dst = edge.get("to")
            if isinstance(dst, str) and dst in routers:
                uplinks.setdefault(dst, []).append(edge)

    # 1. Anchor of every switch on the gateway.
    anchors: dict[str, _Anchor | None] = {}
    for sw in parsed:
        anchors[sw.entry_id] = _anchor(sw, gw, routers, fdb, trunk, router_macs)
    port_claims: dict[str, int] = {}
    for claim in anchors.values():
        key = _port_key(claim.gateway_port) if claim is not None else None
        if key:
            port_claims[key] = port_claims.get(key, 0) + 1

    removed_nodes: set[str] = set()
    removed_edges: set[str] = set()
    new_nodes: dict[str, dict[str, Any]] = {}
    new_edges: dict[str, dict[str, Any]] = {}
    configured_anywhere = {rid for sw in parsed for rid in sw.port_map}

    for sw in parsed:
        anchor = anchors[sw.entry_id]
        anchor_port = anchor.gateway_port if anchor else None
        sole_anchor = port_claims.get(_port_key(anchor_port) or "", 0) == 1
        if anchor is not None and gw is not None:
            gw_edge = _edge(
                f"{gw}--switch--{sw.node_id}",
                gw,
                sw.node_id,
                method=anchor.method,
                provenance=anchor.provenance,
                switch_port=sw.port_map.get(gw),
                gateway_port=anchor_port,
                ap_port=None,
                conflicts=anchor.conflicts,
            )
            new_edges[gw_edge["id"]] = gw_edge

        behind: dict[str, tuple[str, Mapping[str, Any] | None]] = {}
        if sole_anchor and gw is not None:
            prefix = f"switch:{gw}:"
            inferred_id = next(
                (
                    nid
                    for nid, node in node_by_id.items()
                    if nid.startswith(prefix)
                    and _same_port(nid[len(prefix) :], anchor_port)
                    and node.get("type") == "switch"
                    and node.get("inferred") is True
                ),
                None,
            )
            if inferred_id is not None:
                removed_nodes.add(inferred_id)
                for edge in edge_list:
                    if not isinstance(edge, Mapping) or not _id(edge):
                        continue
                    if inferred_id not in (edge.get("from"), edge.get("to")):
                        continue
                    removed_edges.add(_id(edge))
                    dst = edge.get("to")
                    if edge.get("from") == inferred_id and dst in routers:
                        behind.setdefault(dst, (METHOD_GATEWAY_PORT_SHARED, edge))
            for rid, rid_edges in uplinks.items():
                for edge in rid_edges:
                    if (
                        edge.get("from") == gw
                        and _is_wired_uplink(edge)
                        and _same_port(_edge_gateway_port(edge), anchor_port)
                    ):
                        method = (
                            METHOD_LLDP_VIA_SWITCH
                            if _is_lldp(edge)
                            else METHOD_GATEWAY_PORT_SHARED
                        )
                        behind.setdefault(rid, (method, edge))

        # 2. Routers the owner put on a port of this switch.
        for rid, if_index in sorted(sw.port_map.items()):
            if rid == gw or rid not in routers:
                continue
            router = routers[rid]
            replaced: list[Mapping[str, Any]] = []
            others: list[Mapping[str, Any]] = []
            for edge in uplinks.get(rid, []):
                src = edge.get("from")
                from_gw = src == gw or (
                    isinstance(src, str) and src.startswith(f"switch:{gw}:")
                )
                if edge.get("relationship") == "mesh_member" or (
                    from_gw and _is_wired_uplink(edge)
                ):
                    replaced.append(edge)
                elif src != sw.node_id:
                    others.append(edge)
            conflicts: list[dict[str, Any]] = []
            router_port: str | None = None
            for edge in replaced:
                removed_edges.add(_id(edge))
                router_port = router_port or _edge_router_port(edge)
                seen_port = _edge_gateway_port(edge)
                # The owner's entry wins, but a measured or LLDP edge it
                # replaces stays visible unless it agrees with the anchor.
                if edge.get("inferred") is not True and not _same_port(
                    seen_port, anchor_port
                ):
                    conflicts.append(
                        {
                            "reason": CONFLICT_REPLACES,
                            "edge_id": _id(edge),
                            "detection_method": _str(
                                _attrs(edge).get("detection_method")
                            ),
                            "gateway_port": seen_port,
                            "anchor_port": anchor_port,
                        }
                    )
            for edge in others:
                conflicts.append(
                    {"reason": CONFLICT_OTHER_UPLINK, "edge_id": _id(edge)}
                )
            wired = any(_is_wired_uplink(e) for e in uplinks.get(rid, []))
            conflicts.extend(
                _port_conflicts(sw, if_index, router, router_port, wired=wired)
            )
            edge = _edge(
                f"{sw.node_id}--trunk--{rid}",
                sw.node_id,
                rid,
                method=METHOD_MANUAL,
                provenance=PROVENANCE_CONFIGURED,
                switch_port=if_index,
                gateway_port=None,
                ap_port=router_port,
                conflicts=conflicts,
            )
            new_edges[edge["id"]] = edge

        # 3. Routers only the gateway table / LLDP places behind the anchor.
        for rid in sorted(behind):
            method, source_edge = behind[rid]
            if rid in configured_anywhere:
                continue
            removed_edges.add(_id(source_edge))
            edge = _edge(
                f"{sw.node_id}--trunk--{rid}",
                sw.node_id,
                rid,
                method=method,
                provenance=PROVENANCE_INFERRED,
                switch_port=None,
                gateway_port=None,
                ap_port=_edge_router_port(source_edge) if source_edge else None,
                conflicts=[],
            )
            new_edges[edge["id"]] = edge

        new_nodes[sw.node_id] = _node(sw, anchor, gw, new_edges)

    out_nodes = [
        n for n in node_list if _id(n) not in removed_nodes and _id(n) not in new_nodes
    ]
    out_nodes.extend(new_nodes[k] for k in sorted(new_nodes))
    out_edges = [
        e for e in edge_list if _id(e) not in removed_edges and _id(e) not in new_edges
    ]
    out_edges.extend(new_edges[k] for k in sorted(new_edges))
    return SwitchTopologyResult(
        out_nodes,
        out_edges,
        tuple(sorted(removed_nodes)),
        tuple(sorted(removed_edges)),
    )


def _parse_fdb(raw: Any) -> dict[str, str]:
    """{mac: port}; a MAC whose spellings name different ports is dropped."""
    fdb: dict[str, str] = {}
    bad: set[str] = set()
    for key, value in _mapping(raw).items():
        mac, port = _mac(key), _port_name(value)
        if mac is None or port is None:
            continue
        if mac in fdb and not _same_port(fdb[mac], port):
            bad.add(mac)
        fdb.setdefault(mac, port)
    for mac in bad:
        _LOGGER.debug("Managed switch: %s on several gateway ports — ignored", mac)
        del fdb[mac]
    return fdb


def _anchor(
    sw: _Switch,
    gw: str | None,
    routers: Mapping[str, Mapping[str, Any]],
    fdb: Mapping[str, str],
    trunk: Mapping[str, str],
    router_macs: frozenset[str],
) -> _Anchor | None:
    """Gateway -> switch link: observed, configured, or None (no edge)."""
    if gw is None:
        return None
    observed, method = _observations(sw, fdb, trunk, router_macs)
    gw_switch_port = sw.port_map.get(gw)
    owner_port = sw.gateway_port
    conflicts: list[dict[str, Any]] = []
    port: str | None
    if len(observed) == 1:
        port, provenance = observed[0], PROVENANCE_OBSERVED
        differs = owner_port is not None and not _same_port(owner_port, port)
    elif gw_switch_port is not None or owner_port is not None:
        port, method, provenance = owner_port, METHOD_MANUAL, PROVENANCE_CONFIGURED
        # Ambiguous observation: flag an owner port that none of them names.
        differs = (
            owner_port is not None
            and bool(observed)  # here: none, or several ports
            and not any(_same_port(owner_port, o) for o in observed)
        )
    else:
        return None
    if differs:
        conflicts.append(
            {
                "reason": CONFLICT_GATEWAY_PORT,
                "observed": observed,
                "configured": owner_port,
            }
        )
    conflicts.extend(_port_conflicts(sw, gw_switch_port, routers[gw], port, wired=True))
    return _Anchor(port, method, provenance, conflicts)


def _node(
    sw: _Switch,
    anchor: _Anchor | None,
    gw: str | None,
    edges: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    on_port: dict[int, list[str]] = {}
    for rid, idx in sw.port_map.items():
        on_port.setdefault(idx, []).append(rid)
    children = sorted(
        {e["to"] for e in edges.values() if e["from"] == sw.node_id and e["to"] != gw}
    )
    trusted = sw.reachable

    def _state(value: str | None) -> bool | None:
        if not trusted or value is None:
            return None
        if value == "up":
            return True
        return False if value in _OPER_DOWN else None

    ports = [
        {
            "if_index": p.if_index,
            "name": p.name,
            "alias": p.alias,
            "oper_up": _state(p.oper_state),
            "admin_up": _state(p.admin_state),
            "speed_mbps": p.speed_mbps if trusted else None,
            "rx_bps": p.rx_bps if trusted else None,
            "tx_bps": p.tx_bps if trusted else None,
            "routers": sorted(on_port.get(p.if_index, [])),
        }
        for p in sw.ports.values()
    ]
    uplink = None
    if anchor is not None:
        uplink = {
            "gateway_port": anchor.gateway_port,
            "switch_port": sw.port_map.get(gw) if gw else None,
            "provenance": anchor.provenance,
            "conflict": _sorted_conflicts(list(anchor.conflicts)),
        }
    sys_name = _str(sw.device.get("sys_name"))
    return {
        "id": sw.node_id,
        "type": "switch",
        "label": sys_name or sw.host or sw.entry_id,
        "source": MESH_SOURCE,
        "inferred": False,
        "inference_reason": None,
        "managed": True,
        "role": "switch",
        "attributes": {
            "entry_id": sw.entry_id,
            "host": sw.host,
            "model": _str(sw.device.get("model")),
            "sys_name": sys_name,
            "sys_object_id": _str(sw.device.get("sys_object_id")),
            "bridge_mac": _mac(sw.device.get("bridge_mac")),
            "reachable": sw.reachable,
            "node_status": "online" if sw.reachable else "offline",
            "gateway_port": anchor.gateway_port if anchor else None,
            "uplink": uplink,
            "ap_count": len(children),
            "ports": ports,
        },
    }
