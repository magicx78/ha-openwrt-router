"""A small fleet for ``topology_mesh.build_mesh_snapshot`` with and without a
managed switch entry (package 5b of docs/plans/2026-11-30-managed-switch.md).

Fleet (documentation addresses, no real device):

* gateway ``GW`` (WAN up), ports wan/lan1..lan4; its address table puts the
  APs ``AP1`` and ``AP2`` and the switch MAC on ``lan2`` and a wired client on
  ``lan3``; the DHCP/ARP tables know the switch's IP ``SW_HOST``;
* ``AP1`` and ``AP2`` behind ``lan2`` (two APs on one gateway port: today's
  code infers an unmanaged switch ``switch:<GW>:lan2``);
* ``AP3`` cabled to ``lan4``, verified by LLDP from both sides;
* WiFi clients on the gateway and on AP1.

``switch_entry`` builds a loaded managed-switch entry the way
``switch_setup`` leaves it: ``runtime_data.switch_coordinator.data`` is the
snapshot of contract 7.3 and there is NO ``coordinator`` attribute.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from custom_components.openwrt_router.coordinator import OpenWrtCoordinatorData
from custom_components.openwrt_router.switch_setup import SwitchRuntimeData

GW = "02:00:00:00:00:01"
AP1 = "02:00:00:00:00:02"
AP2 = "02:00:00:00:00:03"
AP3 = "02:00:00:00:00:04"
GW_IP = "192.0.2.1"
AP1_IP = "192.0.2.2"
AP2_IP = "192.0.2.3"
AP3_IP = "192.0.2.4"

SW_MAC = "c0:4a:00:11:22:33"
SW_PORT_MAC = "c0:4a:00:11:22:34"  # another port MAC of the switch
SW_HOST = "192.0.2.10"
SW_ENTRY = "switch_entry_1"
SW_NODE = f"switch:managed:{SW_ENTRY}"

WIRED_CLIENT = "02:00:00:00:bb:01"
GW_WIFI_CLIENT = "02:00:00:00:aa:01"
AP1_WIFI_CLIENT = "02:00:00:00:aa:02"

ENTRY_IDS = {GW: "entry_gw", AP1: "entry_ap1", AP2: "entry_ap2", AP3: "entry_ap3"}


def _port(name: str, up: bool, speed: int) -> dict[str, Any]:
    return {"name": name, "up": up, "speed_mbps": speed if up else 0}


def _lldp(local: str, chassis: str, name: str, ip: str, port_id: str) -> dict:
    return {
        "local_interface": local,
        "chassis_id": chassis,
        "chassis_name": name,
        "management_ip": ip,
        "port_id": port_id,
        "port_descr": port_id,
        "capabilities": ["bridge", "router"],
    }


def _router(mac: str, hostname: str, ip: str) -> OpenWrtCoordinatorData:
    data = OpenWrtCoordinatorData()
    data.router_info = {"mac": mac, "hostname": hostname, "model": "Test"}
    data.wan_status = {"connected": False, "proto": "dhcp", "wan_found": False}
    data.wan_connected = False
    data.network_interfaces = [
        {"logical_name": "lan", "interface": "br-lan", "ipv4_addr": ip, "prefix_len": 24}
    ]
    return data


def gateway() -> OpenWrtCoordinatorData:
    data = _router(GW, "gw", GW_IP)
    data.wan_status = {
        "connected": True,
        "interface": "wan",
        "ipv4": "198.51.100.7",
        "proto": "dhcp",
        "wan_found": True,
    }
    data.wan_connected = True
    data.port_stats = [
        _port("wan", True, 1000),
        _port("lan1", False, 1000),
        _port("lan2", True, 1000),
        _port("lan3", True, 100),
        _port("lan4", True, 1000),
    ]
    data.port_fdb_map = {
        AP1: "lan2",
        AP2: "lan2",
        SW_MAC: "lan2",
        WIRED_CLIENT: "lan3",
        AP3: "lan4",
    }
    data.trunk_port_map = {AP1_IP: "lan2", AP2_IP: "lan2", SW_HOST: "lan2"}
    data.dhcp_leases = {
        AP1: {"ip": AP1_IP, "hostname": "ap1"},
        AP2: {"ip": AP2_IP, "hostname": "ap2"},
        AP3: {"ip": AP3_IP, "hostname": "ap3"},
        SW_MAC: {"ip": SW_HOST, "hostname": "TL-SG3424"},
        WIRED_CLIENT: {"ip": "192.0.2.50", "hostname": "nas"},
        GW_WIFI_CLIENT: {"ip": "192.0.2.51", "hostname": "phone"},
        AP1_WIFI_CLIENT: {"ip": "192.0.2.52", "hostname": "tablet"},
    }
    data.arp_table = {
        AP1: AP1_IP,
        AP2: AP2_IP,
        AP3: AP3_IP,
        SW_MAC: SW_HOST,
        WIRED_CLIENT: "192.0.2.50",
    }
    data.clients = [
        {
            "mac": GW_WIFI_CLIENT.upper(),
            "ip": "192.0.2.51",
            "hostname": "phone",
            "signal": -55,
            "radio": "phy0-ap0",
        }
    ]
    data.lldp_neighbors = [_lldp("lan4", AP3, "ap3", AP3_IP, "wan")]
    return data


def ap1() -> OpenWrtCoordinatorData:
    data = _router(AP1, "ap1", AP1_IP)
    data.port_stats = [_port("wan", True, 1000), _port("lan1", False, 1000)]
    data.clients = [
        {
            "mac": AP1_WIFI_CLIENT.upper(),
            "ip": "",
            "hostname": "",
            "signal": -60,
            "radio": "phy1-ap0",
        }
    ]
    return data


def ap2() -> OpenWrtCoordinatorData:
    data = _router(AP2, "ap2", AP2_IP)
    data.port_stats = [_port("wan", True, 100)]
    return data


def ap3() -> OpenWrtCoordinatorData:
    data = _router(AP3, "ap3", AP3_IP)
    data.port_stats = [_port("wan", True, 1000)]
    data.lldp_neighbors = [_lldp("wan", GW, "gw", GW_IP, "lan4")]
    return data


def router_entry(entry_id: str, host: str, data: OpenWrtCoordinatorData) -> Any:
    coordinator = SimpleNamespace(data=data, last_update_success=True)
    return SimpleNamespace(
        entry_id=entry_id,
        data={"host": host, "port": 443},
        options={},
        title=data.router_info.get("hostname") or host,
        runtime_data=SimpleNamespace(coordinator=coordinator),
    )


def router_entries() -> list[Any]:
    return [
        router_entry(ENTRY_IDS[GW], GW_IP, gateway()),
        router_entry(ENTRY_IDS[AP1], AP1_IP, ap1()),
        router_entry(ENTRY_IDS[AP2], AP2_IP, ap2()),
        router_entry(ENTRY_IDS[AP3], AP3_IP, ap3()),
    ]


def switch_port(
    if_index: int,
    *,
    oper: str = "up",
    speed: int | None = 1000,
    mac: str | None = None,
) -> dict[str, Any]:
    return {
        "if_index": if_index,
        "name": f"port {if_index}: Gigabit Copper",
        "descr": f"port {if_index}",
        "alias": None,
        "if_type": 6,
        "mac": mac,
        "admin_state": "up",
        "oper_state": oper,
        "speed_mbps": speed if oper == "up" else None,
        "counter_width": 64,
        "counters": {},
        "rx_bps": 1000.0 if oper == "up" else None,
        "tx_bps": 2000.0 if oper == "up" else None,
    }


def switch_snapshot(
    *,
    entry_id: str = SW_ENTRY,
    host: str = SW_HOST,
    reachable: bool = True,
    bridge_mac: str | None = SW_MAC,
) -> dict[str, Any]:
    ports = [switch_port(i, oper="down") for i in range(1, 25)]
    for idx, speed in ((1, 1000), (2, 1000), (3, 100), (4, 1000)):
        ports[idx - 1] = switch_port(idx, speed=speed)
    ports[0]["mac"] = SW_PORT_MAC
    return {
        "entry_id": entry_id,
        "host": host,
        "reachable": reachable,
        "complete": True,
        "incomplete": [],
        "polled_at": "2026-11-30T10:00:00+00:00",
        "static_polled_at": "2026-11-30T10:00:00+00:00",
        "counter_polled_at": "2026-11-30T10:00:00+00:00",
        "ports_renumbered": False,
        "renumbered_if_indexes": [],
        "device": {
            "sys_name": "TL-SG3424",
            "sys_descr": "24G Managed Switch",
            "sys_object_id": "1.3.6.1.4.1.11863.1.1.3",
            "enterprise_id": 11863,
            "manufacturer": "TP-Link",
            "model": "TL-SG3424",
            "uptime_s": 1000.0,
            "bridge_mac": bridge_mac,
            "counter_width": 64,
            "poll_duration_s": 0.4,
        },
        "ports": ports,
    }


def switch_entry(
    snapshot: dict[str, Any] | None = None,
    options: dict[str, Any] | None = None,
    *,
    entry_id: str = SW_ENTRY,
    host: str = SW_HOST,
    loaded: bool = True,
) -> Any:
    runtime = None
    if loaded:
        coordinator = SimpleNamespace(
            data=snapshot if snapshot is not None else switch_snapshot(),
            last_update_success=True,
        )
        runtime = SwitchRuntimeData(switch_coordinator=coordinator)  # type: ignore[arg-type]
    return SimpleNamespace(
        entry_id=entry_id,
        data={
            "device_kind": "snmp_switch",
            "host": host,
            "port": 161,
            "community": "secret-community",
            "snmp_version": "2c",
        },
        options=options or {},
        title="TL-SG3424",
        runtime_data=runtime,
    )


def fake_hass(entries: list[Any]) -> Any:
    return SimpleNamespace(
        config_entries=SimpleNamespace(async_entries=lambda _domain=None: entries)
    )
