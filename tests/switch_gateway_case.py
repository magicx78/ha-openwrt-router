"""The owner's fleet of 2026-12-06 as build_switch_topology input (anonymised).

Measured read-only on the routers and in the snapshot of the real instance
(v1.59.2): the managed switch hangs on gateway ``lan3`` with its port 2; the
switch's own MAC and IP never show up in the gateway's bridge FDB or ARP
table, only the end devices behind it do (nine of them on ``lan3``). Every
router is learned at the switch's port 2, none hangs on the switch. Router
wiring as in 1.59.2: gateway lan1 -> AP-C wan, gateway lan2 -> AP-W wan,
AP-C lan3 -> AP-F wan (LLDP), AP-C lan2 -> AP-E lan1 (LLDP), AP-G over the
mesh on AP-W.

Replacement values only: local-admin MACs (``aa:``/``02:``), documentation
IPs, no host names. Plain data, no Home Assistant import, so the same input
also runs against older releases of ``topology_switch``.
"""

from __future__ import annotations

import copy
from typing import Any

MESH = "ha-openwrt.mesh_aggregator"

GW = "aa:00:00:00:01:01"
GW_LAN = "aa:00:00:00:01:02"  # second MAC of the gateway (LAN bridge)
AP_C = "aa:00:00:00:02:01"  # first AP behind gateway lan1
AP_F = "aa:00:00:00:03:01"  # behind AP_C lan3 (LLDP)
AP_W = "aa:00:00:00:04:01"  # gateway lan2
AP_E = "aa:00:00:00:05:01"  # behind AP_C lan2 (LLDP), no WAN port
AP_G = "aa:00:00:00:06:01"  # mesh child of AP_W
ROUTERS = (GW, AP_C, AP_F, AP_W, AP_E, AP_G)

SW_MAC = "02:5a:00:00:00:01"  # never in the gateway tables
SW_HOST = "192.0.2.10"
SID = "switch:managed:sw1"
SWITCH_UPLINK = 2
GATEWAY_PORT = "lan3"

# End devices behind the switch: switch port -> how many (HA, hypervisor and
# its guests, workstation, printer ...). Nine MACs, all on gateway lan3.
DEVICE_PORTS = (4, 8, 9, 10, 10, 10, 11, 14, 14)
DEVICES = tuple(f"02:00:00:00:d0:{i:02x}" for i in range(1, len(DEVICE_PORTS) + 1))
WIFI_CLIENTS = ("02:00:00:00:e0:01", "02:00:00:00:e0:02")  # WiFi of AP_W / AP_C

UP_PORTS = {2: 1000, 4: 1000, 8: 100, 9: 100, 10: 1000, 11: 1000, 14: 100}


def router(rid: str, role: str, ports: dict[str, int]) -> dict[str, Any]:
    return {
        "id": rid,
        "type": "router",
        "label": rid,
        "role": role,
        "inferred": False,
        "attributes": {
            "node_status": "online",
            "port_stats": [
                {"name": name, "up": True, "speed_mbps": speed}
                for name, speed in ports.items()
            ],
        },
    }


def _edge(
    src: str, dst: str, relationship: str, attributes: dict[str, Any]
) -> dict[str, Any]:
    return {
        "id": f"{src}--uplink--{dst}",
        "from": src,
        "to": dst,
        "relationship": relationship,
        "source": MESH,
        "inferred": False,
        "inference_reason": None,
        "attributes": attributes,
    }


def nodes() -> list[dict[str, Any]]:
    return [
        router(GW, "gateway", {"lan1": 1000, "lan2": 1000, "lan3": 1000}),
        router(AP_C, "ap", {"wan": 1000, "lan2": 1000, "lan3": 1000}),
        router(AP_F, "ap", {"wan": 1000}),
        router(AP_W, "ap", {"wan": 1000}),
        router(AP_E, "ap", {"lan1": 1000}),
        router(AP_G, "ap", {}),
    ]


def edges() -> list[dict[str, Any]]:
    """The router edges of the 1.59.2 snapshot (one uplink per router)."""
    lan = {"link_type": "lan", "vlan_tags": [10, 20]}
    return [
        _edge(
            GW,
            AP_C,
            "lan_uplink",
            {**lan, "detection_method": "arp_port", "gateway_port": "lan1"}
            | {"ap_port": "wan"},
        ),
        _edge(
            GW,
            AP_W,
            "lan_uplink",
            {**lan, "detection_method": "arp_port", "gateway_port": "lan2"}
            | {"ap_port": "wan"},
        ),
        _edge(
            AP_C,
            AP_F,
            "router_uplink",
            {**lan, "detection_method": "lldp", "from_port": "lan3", "to_port": "wan"},
        ),
        _edge(
            AP_C,
            AP_E,
            "router_uplink",
            {**lan, "detection_method": "lldp", "from_port": "lan2", "to_port": "lan1"},
        ),
        _edge(
            AP_W,
            AP_G,
            "wifi_uplink",
            {"link_type": "wifi", "detection_method": "wifi_client_mac", "signal": -60},
        ),
    ]


def gateway_fdb() -> dict[str, str]:
    """Gateway bridge FDB: routers on lan1/lan2, the devices on lan3."""
    fdb = {AP_C: "lan1", AP_F: "lan1", AP_E: "lan1", AP_W: "lan2", AP_G: "lan2"}
    fdb.update({WIFI_CLIENTS[0]: "lan2", WIFI_CLIENTS[1]: "lan1"})
    fdb.update(dict.fromkeys(DEVICES, GATEWAY_PORT))
    return fdb


def gateway_trunk() -> dict[str, str]:
    """ARP + FDB: the routers' IPs; the switch's IP is not in the ARP table."""
    return {
        "192.0.2.2": "lan1",
        "192.0.2.3": "lan1",
        "192.0.2.4": "lan2",
        "192.0.2.5": "lan1",
        "192.0.2.6": "lan2",
        "192.0.2.165": GATEWAY_PORT,
    }


def switch_fdb() -> dict[str, int]:
    """The switch's private MAC table: gateway and all routers at port 2."""
    fdb = {mac: SWITCH_UPLINK for mac in (GW, GW_LAN, *ROUTERS[1:], *WIFI_CLIENTS)}
    fdb.update(dict(zip(DEVICES, DEVICE_PORTS, strict=True)))
    return fdb


def ports() -> list[dict[str, Any]]:
    return [
        {
            "if_index": i,
            "name": f"port {i}: Gigabit Copper",
            "alias": None,
            "mac": None,
            "admin_state": "up",
            "oper_state": "up" if i in UP_PORTS else "down",
            "speed_mbps": UP_PORTS.get(i),
            "rx_bps": 0.0,
            "tx_bps": 0.0,
        }
        for i in range(1, 25)
    ]


def switch_item(
    *,
    fdb: bool = True,
    gateway_port: str | None = None,
    port_map: dict[str, int] | None = None,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "snapshot": {
            "entry_id": "sw1",
            "host": SW_HOST,
            "reachable": True,
            "device": {
                "sys_name": "TL-SG3424",
                "model": "TL-SG3424",
                "bridge_mac": SW_MAC,
            },
            "ports": ports(),
            "fdb": {"status": "ok"} if fdb else {},
        },
        "port_map": port_map or {},
        "gateway_port": gateway_port,
    }
    if fdb:
        item["fdb"] = switch_fdb()
    return item


def router_macs() -> dict[str, frozenset[str]]:
    macs = {rid: frozenset({rid}) for rid in ROUTERS}
    macs[GW] = frozenset({GW, GW_LAN})
    return macs


def kwargs(**switch_kw: Any) -> dict[str, Any]:
    """Keyword arguments of build_switch_topology (positional: nodes, edges)."""
    return {
        "gateway_id": GW,
        "gateway_fdb": gateway_fdb(),
        "gateway_trunk_map": gateway_trunk(),
        "switches": [switch_item(**switch_kw)],
        "router_macs": router_macs(),
        "client_parents": {},
    }


def run(module: Any, **switch_kw: Any) -> Any:
    """Run ``module.build_switch_topology`` on fresh copies of the case."""
    return module.build_switch_topology(
        copy.deepcopy(nodes()), copy.deepcopy(edges()), **kwargs(**switch_kw)
    )
