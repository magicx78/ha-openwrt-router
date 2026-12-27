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

1.57.0 (contract 7.12): a switch item may carry ``fdb`` (MAC -> ifIndex of
the switch's own MAC table, the last valid round). With it the switch's
uplink port, the routers directly behind a port (``observed``, method
``switch_fdb``) and the known end devices per port are measured; the
owner's entry keeps precedence and every contradiction is a conflict.
Without ``fdb`` the output is exactly the one of 1.56.0.

1.59.3: a switch that never talks to the gateway itself (its MAC and IP
absent from the gateway's tables) still gets its gateway edge when both MAC
tables agree: the end devices the switch learns on its non-uplink ports all
stand on one gateway port. That edge is ``inferred`` (method
``switch_fdb_devices``) and moves nothing behind the switch; the owner's entry
keeps precedence. Without such agreement there is no edge, and the switch
node says why (hint ``gateway_port_unknown`` / ``gateway_port_ambiguous``).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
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
METHOD_SWITCH_FDB = "switch_fdb"  # 1.57.0: the switch's own MAC table
# 1.59.3: gateway port derived from both MAC tables (devices behind the switch)
METHOD_SWITCH_FDB_DEVICES = "switch_fdb_devices"

CONFLICT_PORT_DOWN = "port_down_router_online"
CONFLICT_SPEED = "speed_mismatch"
CONFLICT_GATEWAY_PORT = "gateway_port_differs"
CONFLICT_OTHER_UPLINK = "router_has_other_uplink"
CONFLICT_REPLACES = "replaces_observed_uplink"
# 1.57.0 (contract 7.12)
CONFLICT_UPLINK_PORT = "uplink_port_differs"
CONFLICT_FDB_PORT = "fdb_port_differs"
CONFLICT_FDB_AT_UPLINK = "fdb_seen_at_uplink"
HINT_UPLINK_AMBIGUOUS = "uplink_ambiguous"
HINT_ROUTER_AMBIGUOUS = "router_ambiguous"
HINT_SHARED_PORT = "shared_port"
# 1.59.3: why a switch has no gateway edge, and a derived port the owner's
# entry contradicts
HINT_GATEWAY_PORT_UNKNOWN = "gateway_port_unknown"
HINT_GATEWAY_PORT_AMBIGUOUS = "gateway_port_ambiguous"
# the devices name one gateway port, but a router or another switch stands
# between: the switch is behind it, not directly on the gateway
HINT_GATEWAY_NOT_DIRECT = "gateway_not_direct"
CONFLICT_DERIVED_GATEWAY_PORT = "derived_gateway_port_differs"
# 1.59.3: at least this many devices behind the switch must name one gateway
# port before it counts (a single stale FDB entry is no evidence)
MIN_DERIVED_MACS = 2
# 1.57.2: at most this many named end devices per switch port in the snapshot
MAX_PORT_DEVICES = 64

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
    fdb: dict[str, int] | None = None  # 1.57.0: MAC -> ifIndex, None = no round
    fdb_status: str | None = None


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
    # an LLDP link of unknown direction (direction_known False) names no parent
    return (
        edge.get("relationship")
        in (
            REL_LAN_UPLINK,
            REL_ROUTER_UPLINK,
            "wifi_uplink",
            "mesh_member",
        )
        and _attrs(edge).get("direction_known") is not False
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


def _parse_fdb_table(raw: Any, ports: Mapping[int, _Port]) -> dict[str, int] | None:
    """MAC -> ifIndex of a switch's MAC table; None when there is none.

    Rows with an unknown MAC spelling or a port the switch does not report
    are dropped; a MAC whose spellings name two ports is dropped too.
    """
    if not isinstance(raw, Mapping):
        return None
    table: dict[str, int] = {}
    bad: set[str] = set()
    for key, value in raw.items():
        mac, idx = _mac(key), _pos_int(value)
        if mac is None or idx is None or idx not in ports:
            continue
        if mac in table and table[mac] != idx:
            bad.add(mac)
        table.setdefault(mac, idx)
    for mac in bad:
        del table[mac]
    return table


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
        fdb=_parse_fdb_table(item.get("fdb"), ports),
        fdb_status=_str(_mapping(snap.get("fdb")).get("status")),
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


def _no_anchor_hint(
    meas: _Measured, derived: _Derived | None, observed: Sequence[str]
) -> dict[str, Any]:
    """Why a switch with a MAC table has no gateway edge (1.59.3)."""
    if len(observed) > 1:  # the switch itself on several gateway ports
        return {
            "reason": HINT_GATEWAY_PORT_AMBIGUOUS,
            "gateway_ports": list(observed),
            "uplink": meas.uplink,
        }
    if derived is not None and derived.via is not None:
        return {
            "reason": HINT_GATEWAY_NOT_DIRECT,
            "via": derived.via,
            "gateway_port": derived.ports[0],
            "uplink": meas.uplink,
            **({"order_unknown": True} if derived.order_unknown else {}),
        }
    if derived is not None and len(derived.ports) > 1:
        return {
            "reason": HINT_GATEWAY_PORT_AMBIGUOUS,
            "gateway_ports": list(derived.ports),
            "uplink": meas.uplink,
        }
    return {
        "reason": HINT_GATEWAY_PORT_UNKNOWN,
        "uplink": meas.uplink,
        "mac_count": derived.mac_count if derived is not None else 0,
    }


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
    # entered link whose gateway port the owner left out: the port comes from
    # both MAC tables and, like a derived anchor, claims nothing
    port_derived: bool = False

    @property
    def claims_port(self) -> bool:
        return self.provenance != PROVENANCE_INFERRED and not self.port_derived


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
# Measured placement from the switch's own MAC table (1.57.0, plan 6.3-6.7)
# ---------------------------------------------------------------------------


@dataclass
class _Measured:
    """What one switch's MAC table says; only built when ``fdb`` is valid."""

    uplink: int | None  # configured before observed
    uplink_provenance: str | None
    uplink_observed: int | None
    uplink_conflict: dict[str, Any] | None
    # configured and observed uplink port: both stay uplinks when they differ
    uplink_ports: frozenset[int]
    hints: list[dict[str, Any]]
    at_port: dict[str, int]  # router -> non-uplink port (unambiguous)
    at_uplink: set[str]  # routers whose MACs stand only at the uplink
    edges: dict[str, int]  # routers that get a measured port edge
    clients: dict[int, list[str]]
    unknown: dict[int, int | None]
    # 1.57.2: end devices per judged port with a name or IP (DHCP lease, ARP)
    # or at least a manufacturer (from the MAC)
    devices: dict[int, list[dict[str, Any]]] = field(default_factory=dict)


def _router_mac_sets(
    routers: Mapping[str, Mapping[str, Any]], raw: Any
) -> dict[str, frozenset[str]]:
    """Router id -> its MACs (the id itself when it is a MAC, plus the index)."""
    given = _mapping(raw)
    out: dict[str, frozenset[str]] = {}
    for rid in routers:
        macs: set[str] = set()
        if own := _mac(rid):
            macs.add(own)
        extra = given.get(rid)
        if isinstance(extra, (set, frozenset, list, tuple)):
            macs.update(m for v in extra if (m := _mac(v)))
        out[rid] = frozenset(macs)
    return out


def _device_names(raw: Any) -> dict[str, tuple[str | None, str | None]]:
    """MAC -> (name, ip) of the naming input (1.57.2); odd rows are dropped."""
    out: dict[str, tuple[str | None, str | None]] = {}
    for key, value in sorted(_mapping(raw).items(), key=lambda kv: str(kv[0])):
        mac = _mac(key)
        info = _mapping(value)
        name, ip = _str(info.get("name")), _str(info.get("ip"))
        if mac is None or (name is None and ip is None) or mac in out:
            continue
        out[mac] = (name, ip)
    return out


def _ip_sort_key(ip: str | None) -> tuple[int, ...]:
    """Numeric order for IPv4 text; anything else after it."""
    parts = (ip or "").split(".")
    if len(parts) == 4 and all(p.isdigit() for p in parts):
        return (0, *(int(p) for p in parts))
    return (1,)


def _client_parents(raw: Any) -> dict[str, tuple[str, str | None]]:
    """MAC -> (client node id, parent router id) for ``client:<mac>`` ids."""
    out: dict[str, tuple[str, str | None]] = {}
    for cid, parent in sorted(_mapping(raw).items()):
        if not isinstance(cid, str) or not cid.startswith("client:"):
            continue
        mac = _mac(cid[len("client:") :])
        if mac is not None and mac not in out:
            out[mac] = (cid, _str(parent))
    return out


def _measure(
    sw: _Switch,
    gw: str | None,
    router_macs: Mapping[str, frozenset[str]],
) -> _Measured | None:
    """Uplink and router ports of one switch (plan 6.3 and the first table)."""
    table = sw.fdb
    if table is None:
        return None
    hints: list[dict[str, Any]] = []
    configured = sw.port_map.get(gw) if gw is not None else None
    observed: int | None = None
    if gw is not None:
        gw_ports = sorted({table[m] for m in router_macs.get(gw, ()) if m in table})
        if len(gw_ports) == 1:
            observed = gw_ports[0]
        elif gw_ports:
            hints.append({"reason": HINT_UPLINK_AMBIGUOUS, "if_indexes": gw_ports})
    uplink = configured if configured is not None else observed
    provenance = (
        PROVENANCE_CONFIGURED
        if configured is not None
        else PROVENANCE_OBSERVED
        if observed is not None
        else None
    )
    conflict = None
    if configured is not None and observed is not None and configured != observed:
        conflict = {
            "reason": CONFLICT_UPLINK_PORT,
            "observed": observed,
            "configured": configured,
        }
    # On a conflict the observed port still carries the gateway's MACs, so a
    # router seen there stands behind the uplink, not on a port of its own.
    uplink_ports = frozenset(p for p in (configured, observed) if p is not None)
    at_port: dict[str, int] = {}
    at_uplink: set[str] = set()
    if uplink is not None:
        for rid in sorted(router_macs):
            if rid == gw:
                continue
            seen = sorted({table[m] for m in router_macs[rid] if m in table})
            if not seen:
                continue
            if set(seen) <= uplink_ports:
                at_uplink.add(rid)
            elif len(seen) == 1:
                at_port[rid] = seen[0]
            else:
                hints.append(
                    {"reason": HINT_ROUTER_AMBIGUOUS, "router": rid, "if_indexes": seen}
                )
    return _Measured(
        uplink=uplink,
        uplink_provenance=provenance,
        uplink_observed=observed,
        uplink_conflict=conflict,
        uplink_ports=uplink_ports,
        hints=hints,
        at_port=at_port,
        at_uplink=at_uplink,
        edges={},
        clients={},
        unknown={},
    )


def _measured_edges(
    sw: _Switch,
    meas: _Measured,
    gw: str | None,
    uplinks: Mapping[str, Sequence[Mapping[str, Any]]],
    configured_anywhere: set[str],
) -> None:
    """Pick the routers that get a measured port edge (topmost rule, 6.5)."""
    by_port: dict[int, set[str]] = {}
    for rid, idx in meas.at_port.items():
        by_port.setdefault(idx, set()).add(rid)
    for rid, idx in sw.port_map.items():
        if rid != gw and idx in by_port:
            by_port[idx].add(rid)
    for idx, members in sorted(by_port.items()):
        top = sorted(
            rid
            for rid in members
            if not any(e.get("from") in members for e in uplinks.get(rid, ()))
        )
        if len(top) != 1:
            meas.hints.append(
                {
                    "reason": HINT_SHARED_PORT,
                    "if_index": idx,
                    "routers": sorted(members),
                }
            )
            continue
        rid = top[0]
        if meas.at_port.get(rid) == idx and rid not in configured_anywhere:
            meas.edges[rid] = idx


def _measured_clients(
    sw: _Switch,
    meas: _Measured,
    gw: str | None,
    all_router_macs: frozenset[str],
    clients: Mapping[str, tuple[str, str | None]],
    names: Mapping[str, tuple[str | None, str | None]],
    vendor_of: Callable[[str], str | None] | None,
) -> None:
    """Known end devices and unknown MAC counts per port (6.5, second part)."""
    table = sw.fdb or {}
    per_port: dict[int, int] = {}
    for idx in table.values():
        per_port[idx] = per_port.get(idx, 0) + 1
    owners: dict[int, set[str]] = {}
    for rid, idx in meas.at_port.items():
        owners.setdefault(idx, set()).add(rid)
    for rid, idx in sw.port_map.items():
        if rid != gw:
            owners.setdefault(idx, set()).add(rid)
    for idx in sw.ports:
        if idx in meas.uplink_ports or (meas.uplink is None and per_port.get(idx) != 1):
            meas.unknown[idx] = None
            continue
        meas.clients[idx] = []
        meas.unknown[idx] = 0
    for mac, idx in sorted(table.items()):
        if meas.unknown.get(idx) is None or mac in all_router_macs or mac in sw.macs:
            continue
        known = clients.get(mac)
        cid: str | None = None
        if known is None:
            meas.unknown[idx] = (meas.unknown[idx] or 0) + 1
        else:
            cid, parent = known
            if parent is not None and parent in owners.get(idx, ()):
                continue  # a client of the router on this port
            meas.clients[idx].append(cid)
        name, ip = names.get(mac, (None, None))
        vendor = vendor_of(mac) if vendor_of is not None else None
        if name is None and ip is None and vendor is None:
            continue
        # never the MAC itself: the switch node adds no MAC (contract 7.12)
        device: dict[str, Any] = {"name": name, "ip": ip}
        if vendor is not None:
            device["vendor"] = vendor
        if cid is not None:
            device["client"] = cid
        meas.devices.setdefault(idx, []).append(device)
    for ids in meas.clients.values():
        ids.sort()
    for found in meas.devices.values():
        found.sort(
            key=lambda d: (
                d["name"] is None,
                str(d["name"] or "").casefold(),
                _ip_sort_key(d["ip"]),
                d.get("vendor") or "",
            )
        )
        del found[MAX_PORT_DEVICES:]


def _measure_all(
    parsed: Sequence[_Switch],
    gw: str | None,
    routers: Mapping[str, Mapping[str, Any]],
    router_macs_raw: Any,
    client_parents_raw: Any,
    uplinks: Mapping[str, Sequence[Mapping[str, Any]]],
    configured_anywhere: set[str],
    device_names_raw: Any = None,
    vendor_of: Callable[[str], str | None] | None = None,
) -> dict[str, _Measured]:
    if all(sw.fdb is None for sw in parsed):
        return {}
    router_macs = _router_mac_sets(routers, router_macs_raw)
    all_router_macs = frozenset(m for macs in router_macs.values() for m in macs)
    clients = _client_parents(client_parents_raw)
    names = _device_names(device_names_raw)
    out: dict[str, _Measured] = {}
    for sw in parsed:
        meas = _measure(sw, gw, router_macs)
        if meas is not None:
            out[sw.entry_id] = meas
    # 6.6: a router measured on non-uplink ports of two switches is unclear.
    count: dict[str, int] = {}
    for meas in out.values():
        for rid in meas.at_port:
            count[rid] = count.get(rid, 0) + 1
    for meas in out.values():
        for rid in [r for r in meas.at_port if count[r] > 1]:
            del meas.at_port[rid]
            meas.hints.append({"reason": HINT_ROUTER_AMBIGUOUS, "router": rid})
    for sw in parsed:
        meas = out.get(sw.entry_id)
        if meas is None:
            continue
        _measured_edges(sw, meas, gw, uplinks, configured_anywhere)
        _measured_clients(sw, meas, gw, all_router_macs, clients, names, vendor_of)
    return out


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
    router_macs: Mapping[str, Any] | None = None,
    client_parents: Mapping[str, Any] | None = None,
    device_names: Mapping[str, Any] | None = None,
    vendor_of: Callable[[str], str | None] | None = None,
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
    - contradictions keep the edge and set ``attributes.conflict``;
    - 1.57.0: with a switch item's ``fdb`` (contract 7.12) the uplink port,
      routers measured behind a port (method ``switch_fdb``) and known end
      devices per port are added; ``router_macs`` (router id -> MACs) and
      ``client_parents`` (``client:<mac>`` -> router id) feed that step;
    - 1.57.2: ``device_names`` (MAC -> ``{"name", "ip"}``, from the fleet's
      DHCP leases and ARP tables) names the end devices of a judged port in
      ``devices``, so the switch card can show which device sits where.
      ``vendor_of`` (MAC -> manufacturer) adds ``vendor``, also for a device
      without a name and IP.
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
    router_id_macs = frozenset(m for rid in routers if (m := _mac(rid)))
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

    removed_nodes: set[str] = set()
    removed_edges: set[str] = set()
    new_nodes: dict[str, dict[str, Any]] = {}
    new_edges: dict[str, dict[str, Any]] = {}
    configured_anywhere = {rid for sw in parsed for rid in sw.port_map}
    measured = _measure_all(
        parsed,
        gw,
        routers,
        router_macs,
        client_parents,
        uplinks,
        configured_anywhere,
        device_names,
        vendor_of,
    )
    measured_anywhere = {rid for m in measured.values() for rid in m.edges}

    # 1. Anchor of every switch on the gateway (1.59.3: after the MAC tables,
    # which may derive the gateway port from the devices behind the switch).
    mac_sets = _router_mac_sets(routers, router_macs)
    gateway_macs = mac_sets.get(gw, frozenset()) if gw is not None else frozenset()

    downs = {sw.entry_id: _down_macs(sw, measured.get(sw.entry_id)) for sw in parsed}
    evidences = {
        sw.entry_id: _evidence(sw, downs[sw.entry_id], fdb, gateway_macs)
        for sw in parsed
    }
    derived: dict[str, _Derived | None] = {
        sw.entry_id: _derive_gateway_port(
            sw,
            measured.get(sw.entry_id),
            fdb,
            evidences[sw.entry_id],
            downs[sw.entry_id],
            mac_sets,
            [
                (o.macs, other_down, evidences[o.entry_id])
                for o in parsed
                if o is not sw and (other_down := downs[o.entry_id]) is not None
            ],
        )
        for sw in parsed
    }
    anchors: dict[str, _Anchor | None] = {}
    for sw in parsed:
        anchors[sw.entry_id] = _anchor(
            sw, gw, routers, fdb, trunk, router_id_macs, derived[sw.entry_id]
        )
    # A derived anchor claims no port: it must not take the replacement of
    # the inferred switch node away from a switch seen there itself.
    port_claims: dict[str, int] = {}
    for claim in anchors.values():
        key = (
            _port_key(claim.gateway_port)
            if claim is not None and claim.claims_port
            else None
        )
        if key:
            port_claims[key] = port_claims.get(key, 0) + 1

    for sw in parsed:
        anchor = anchors[sw.entry_id]
        meas = measured.get(sw.entry_id)
        if meas is not None and meas.uplink_conflict is not None:
            if anchor is not None:
                anchor = _Anchor(
                    anchor.gateway_port,
                    anchor.method,
                    anchor.provenance,
                    [*anchor.conflicts, meas.uplink_conflict],
                    anchor.port_derived,
                )
            else:
                meas.hints.append(meas.uplink_conflict)
        anchor_port = anchor.gateway_port if anchor else None
        # A derived anchor (1.59.3) draws the gateway edge only: nothing on
        # that gateway port is moved behind the switch on its strength.
        sole_anchor = (
            port_claims.get(_port_key(anchor_port) or "", 0) == 1
            and anchor is not None
            and anchor.claims_port
        )
        if anchor is None and meas is not None:
            seen = _observations(sw, fdb, trunk, router_id_macs)[0]
            meas.hints.append(_no_anchor_hint(meas, derived[sw.entry_id], seen))
        if anchor is not None and gw is not None:
            gw_edge = _edge(
                f"{gw}--switch--{sw.node_id}",
                gw,
                sw.node_id,
                method=anchor.method,
                provenance=anchor.provenance,
                switch_port=meas.uplink if meas else sw.port_map.get(gw),
                gateway_port=anchor_port,
                ap_port=None,
                conflicts=anchor.conflicts,
            )
            if meas is not None:
                gw_edge["attributes"]["switch_port_provenance"] = meas.uplink_provenance
            if anchor.port_derived:
                gw_edge["attributes"]["gateway_port_provenance"] = PROVENANCE_INFERRED
            if (
                anchor.method == METHOD_SWITCH_FDB_DEVICES or anchor.port_derived
            ) and derived[sw.entry_id]:
                # how many devices behind the switch name this gateway port
                gw_edge["attributes"]["evidence_mac_count"] = derived[
                    sw.entry_id
                ].mac_count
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

        def _port_edge(
            rid: str,
            if_index: int,
            method: str,
            provenance: str,
            extra: list[dict[str, Any]],
            sw: _Switch = sw,
            anchor_port: str | None = anchor_port,
        ) -> dict[str, Any]:
            """Switch -> router edge on a port; replaces gateway-side edges."""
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
            return _edge(
                f"{sw.node_id}--trunk--{rid}",
                sw.node_id,
                rid,
                method=method,
                provenance=provenance,
                switch_port=if_index,
                gateway_port=None,
                ap_port=router_port,
                conflicts=conflicts + extra,
            )

        # 2. Routers the owner put on a port of this switch.
        for rid, if_index in sorted(sw.port_map.items()):
            if rid == gw or rid not in routers:
                continue
            method, provenance = METHOD_MANUAL, PROVENANCE_CONFIGURED
            extra: list[dict[str, Any]] = []
            matches = False
            if meas is not None:
                seen = meas.at_port.get(rid)
                if seen == if_index:
                    method, provenance = METHOD_SWITCH_FDB, PROVENANCE_OBSERVED
                    matches = True
                elif seen is not None:
                    extra.append(
                        {
                            "reason": CONFLICT_FDB_PORT,
                            "observed": seen,
                            "configured": if_index,
                        }
                    )
                elif rid in meas.at_uplink:
                    extra.append(
                        {"reason": CONFLICT_FDB_AT_UPLINK, "uplink": meas.uplink}
                    )
            edge = _port_edge(rid, if_index, method, provenance, extra)
            if matches:
                edge["attributes"]["configured_matches"] = True
            new_edges[edge["id"]] = edge

        # 2b. Routers the switch's MAC table measures behind a port (1.57.0).
        for rid, if_index in sorted(meas.edges.items() if meas else ()):
            if rid not in routers:
                continue
            edge = _port_edge(rid, if_index, METHOD_SWITCH_FDB, PROVENANCE_OBSERVED, [])
            new_edges[edge["id"]] = edge

        # 3. Routers only the gateway table / LLDP places behind the anchor.
        for rid in sorted(behind):
            method, source_edge = behind[rid]
            if rid in configured_anywhere or rid in measured_anywhere:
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
                conflicts=(
                    [{"reason": CONFLICT_FDB_AT_UPLINK, "uplink": meas.uplink}]
                    if meas is not None and rid in meas.at_uplink
                    else []
                ),
            )
            new_edges[edge["id"]] = edge

        new_nodes[sw.node_id] = _node(sw, anchor, gw, new_edges, meas)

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


@dataclass(frozen=True)
class _Derived:
    """Gateway port of a switch from both MAC tables (1.59.3)."""

    port: str | None  # None: no agreement (or not direct, see ``via``)
    mac_count: int  # devices behind the switch found on the gateway
    ports: tuple[str, ...]  # every gateway port they stand on
    via: str | None = None  # "router" / "switch": something stands between
    order_unknown: bool = False  # two switches: which one is on top is open


def _down_macs(sw: _Switch, meas: _Measured | None) -> frozenset[str] | None:
    """MACs the switch learns on its non-uplink ports; None without a table."""
    if sw.fdb is None or meas is None or meas.uplink is None:
        return None
    return frozenset(m for m, i in sw.fdb.items() if i not in meas.uplink_ports)


def _evidence(
    sw: _Switch,
    down: frozenset[str] | None,
    fdb: Mapping[str, str],
    gateway_macs: frozenset[str],
) -> frozenset[str]:
    """Devices behind the switch that the gateway's FDB also places."""
    if down is None:
        return frozenset()
    return frozenset(
        m for m in down if m in fdb and m not in gateway_macs and m not in sw.macs
    )


def _cover(macs: frozenset[str], down: frozenset[str]) -> float:
    return len(macs & down) / len(macs) if macs else 0.0


def _derive_gateway_port(
    sw: _Switch,
    meas: _Measured | None,
    fdb: Mapping[str, str],
    evidence: frozenset[str],
    down: frozenset[str] | None,
    router_macs: Mapping[str, frozenset[str]],
    others: Sequence[tuple[frozenset[str], frozenset[str], frozenset[str]]],
) -> _Derived | None:
    """Gateway port the devices behind the switch's non-uplink ports stand on.

    Needs a valid switch MAC table with a known uplink port: a MAC the switch
    learns on another port is behind the switch, so wherever the gateway's
    FDB places it is the gateway port facing the switch. Only an agreement of
    at least ``MIN_DERIVED_MACS`` devices (``evidence``) on a single gateway
    port counts. None: nothing to compare.

    The derived port only says "behind that gateway port". It is no direct
    link when a router the switch learns at its uplink stands on the same
    gateway port, or when the switch hangs behind another switch: that one
    learns this switch's own MACs on a non-uplink port, or shares at least
    ``MIN_DERIVED_MACS`` devices and covers at least the share of this
    switch's devices that this switch covers of its own (the upper switch of
    a cascade sees the lower one's devices, not the other way round; a tie
    leaves both without a direct edge, ``order_unknown``). A switch that learns
    the other one's own MACs on a non-uplink port is above it. ``others``:
    (own MACs, down MACs, evidence) of every other switch with a table. Then
    ``port`` stays None and ``via`` says why.
    """
    if down is None or meas is None:
        return None
    ports: dict[str, str] = {}
    for mac in sorted(evidence):
        ports.setdefault(fdb[mac].casefold(), fdb[mac])
    count = len(evidence)
    names = tuple(ports[k] for k in sorted(ports))
    port = names[0] if len(names) == 1 and count >= MIN_DERIVED_MACS else None
    if port is None:
        return _Derived(None, count, names)
    tie = False
    for other_macs, other_down, other_evidence in others:
        if sw.macs & other_down:
            return _Derived(None, count, names, via="switch")
        if other_macs & down or len(evidence & other_down) < MIN_DERIVED_MACS:
            continue
        # equal shares (an upper switch without devices of its own) cannot
        # tell which one is on top: neither gets a direct edge
        mine, theirs = _cover(evidence, other_down), _cover(other_evidence, down)
        if mine > theirs:
            return _Derived(None, count, names, via="switch")
        tie = tie or mine == theirs
    if tie:
        return _Derived(None, count, names, via="switch", order_unknown=True)
    for rid in sorted(meas.at_uplink):
        if any(m in fdb and _same_port(fdb[m], port) for m in router_macs.get(rid, ())):
            return _Derived(None, count, names, via="router")
    return _Derived(port, count, names)


def _anchor(
    sw: _Switch,
    gw: str | None,
    routers: Mapping[str, Mapping[str, Any]],
    fdb: Mapping[str, str],
    trunk: Mapping[str, str],
    router_macs: frozenset[str],
    derived: _Derived | None = None,
) -> _Anchor | None:
    """Gateway -> switch link: observed, configured, derived or None (no edge).

    Order: the switch itself in the gateway's tables (observed), the owner's
    entry (configured), then the gateway port both MAC tables agree on for
    the devices behind the switch (inferred, 1.59.3).
    """
    if gw is None:
        return None
    observed, method = _observations(sw, fdb, trunk, router_macs)
    gw_switch_port = sw.port_map.get(gw)
    owner_port = sw.gateway_port
    derived_port = derived.port if derived is not None else None
    conflicts: list[dict[str, Any]] = []
    port: str | None
    port_derived = False
    if len(observed) == 1:
        port, provenance = observed[0], PROVENANCE_OBSERVED
        differs = owner_port is not None and not _same_port(owner_port, port)
    elif gw_switch_port is not None or owner_port is not None:
        port, method, provenance = owner_port, METHOD_MANUAL, PROVENANCE_CONFIGURED
        if port is None and not observed and derived_port is not None:
            port, port_derived = derived_port, True
        # Ambiguous observation: flag an owner port that none of them names.
        differs = (
            owner_port is not None
            and bool(observed)  # here: none, or several ports
            and not any(_same_port(owner_port, o) for o in observed)
        )
        if (
            not observed
            and owner_port is not None
            and derived_port is not None
            and not _same_port(owner_port, derived_port)
        ):
            conflicts.append(
                {
                    "reason": CONFLICT_DERIVED_GATEWAY_PORT,
                    "derived": derived_port,
                    "configured": owner_port,
                }
            )
    elif not observed and derived_port is not None:
        port, method = derived_port, METHOD_SWITCH_FDB_DEVICES
        provenance, differs = PROVENANCE_INFERRED, False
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
    return _Anchor(port, method, provenance, conflicts, port_derived)


def _node(
    sw: _Switch,
    anchor: _Anchor | None,
    gw: str | None,
    edges: Mapping[str, Mapping[str, Any]],
    meas: _Measured | None = None,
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
    if meas is not None:
        observed_on: dict[int, list[str]] = {}
        for rid, idx in meas.at_port.items():
            observed_on.setdefault(idx, []).append(rid)
        for port in ports:
            idx = port["if_index"]
            port["uplink"] = idx == meas.uplink
            port["clients"] = list(meas.clients.get(idx, []))
            port["unknown_mac_count"] = meas.unknown.get(idx)
            port["routers_observed"] = sorted(observed_on.get(idx, []))
            port["devices"] = [dict(d) for d in meas.devices.get(idx, [])]
    uplink = None
    if anchor is not None:
        switch_port = sw.port_map.get(gw) if gw else None
        uplink = {
            "gateway_port": anchor.gateway_port,
            "switch_port": meas.uplink if meas else switch_port,
            "provenance": anchor.provenance,
            "conflict": _sorted_conflicts(list(anchor.conflicts)),
        }
    sys_name = _str(sw.device.get("sys_name"))
    node: dict[str, Any] = {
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
    if meas is not None:
        node["attributes"].update(
            {
                "uplink_if_index": meas.uplink,
                "uplink_provenance": meas.uplink_provenance,
                "fdb_status": sw.fdb_status,
                "hints": sorted(
                    meas.hints, key=lambda h: (h["reason"], repr(sorted(h.items())))
                ),
            }
        )
    return node
