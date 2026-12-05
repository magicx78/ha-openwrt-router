"""1.57.2: the switch card names the end devices per port.

Owner's finding (2026-12-05, 1.57.1 live): the MAC table was valid, but the
switch card showed no port assignment. Wired devices never become client
nodes (clients are WiFi stations), so every device on a switch port was only
an ``unknown_mac_count``. Ports now carry ``devices`` named from the fleet's
DHCP leases and ARP tables; no MAC enters the switch node. Replacement MACs
only (local-admin ``02:``/``aa:``).
"""

from __future__ import annotations

import json
from typing import Any

from custom_components.openwrt_router import topology_mesh
from custom_components.openwrt_router.topology_switch import (
    MAX_PORT_DEVICES,
    build_switch_topology,
)
from tests.test_topology_switch import GW, LAN2, switch
from tests.test_topology_switch_fdb_v1570 import (
    C_AP1,
    C_WIRED,
    GW_LAN,
    PARENTS,
    ROUTER_MACS,
    UNKNOWN,
    measured_run,
    ports_of,
    scene,
    sw_node,
)

NAS = "02:00:00:00:d0:01"  # wired, DHCP lease with a hostname
STATIC = "02:00:00:00:d0:02"  # wired, static IP: only in the ARP table
NONAME = "02:00:00:00:d0:03"  # wired, lease without hostname ("*")


def named_run(fdb: dict[str, int], names: dict[str, Any] | None) -> Any:
    nodes, edges = scene()
    item = switch()
    item["fdb"] = fdb
    return build_switch_topology(
        nodes,
        edges,
        gateway_id=GW,
        gateway_fdb=LAN2,
        gateway_trunk_map=None,
        switches=[item],
        router_macs=ROUTER_MACS,
        client_parents=PARENTS,
        device_names=names,
    )


NAMES = {
    NAS.upper(): {"name": "nas", "ip": "192.0.2.20"},
    STATIC: {"name": None, "ip": "192.0.2.9"},
    NONAME: {"name": None, "ip": "192.0.2.150"},
    C_WIRED: {"name": "printer", "ip": "192.0.2.30"},
    GW_LAN: {"name": "gateway", "ip": "192.0.2.1"},
}


def test_owner_case_devices_named_per_port() -> None:
    """Uplink 2 with every router, wired devices on 4, 6 and 7."""
    fdb = {GW: 2, GW_LAN: 2, NAS: 4, STATIC: 6, UNKNOWN: 7, NONAME: 7}
    ports = ports_of(named_run(fdb, NAMES))
    assert ports[2]["uplink"] is True
    assert ports[2]["devices"] == []  # the uplink is never judged
    assert ports[4]["devices"] == [{"name": "nas", "ip": "192.0.2.20"}]
    assert ports[4]["unknown_mac_count"] == 1
    assert ports[6]["devices"] == [{"name": None, "ip": "192.0.2.9"}]
    # The unnamed MAC stays a count only; the named one is listed.
    assert ports[7]["devices"] == [{"name": None, "ip": "192.0.2.150"}]
    assert ports[7]["unknown_mac_count"] == 2
    assert ports[5]["devices"] == []


def test_known_client_keeps_its_node_id() -> None:
    ports = ports_of(named_run({GW: 2, C_WIRED: 4}, NAMES))
    assert ports[4]["clients"] == [f"client:{C_WIRED}"]
    assert ports[4]["devices"] == [
        {"name": "printer", "ip": "192.0.2.30", "client": f"client:{C_WIRED}"}
    ]


def test_router_and_own_wifi_client_are_no_devices() -> None:
    names = {GW_LAN: {"name": "gw", "ip": "192.0.2.1"}, C_AP1: {"name": "phone"}}
    result = named_run({GW: 2, GW_LAN: 7, C_AP1: 2}, names)
    ports = ports_of(result)
    # The gateway's second MAC on port 7 is a router MAC, never a device.
    assert ports[7]["devices"] == []


def test_no_mac_in_switch_node() -> None:
    fdb = {GW: 2, NAS: 4, STATIC: 6, NONAME: 7, UNKNOWN: 7}
    text = json.dumps(sw_node(named_run(fdb, NAMES))).lower()
    for mac in (NAS, STATIC, NONAME, UNKNOWN):
        assert mac not in text


def test_without_names_ports_list_no_devices() -> None:
    """Callers of 1.57.0/1.57.1 (no ``device_names``) get empty lists."""
    ports = ports_of(measured_run({GW: 2, C_WIRED: 4, UNKNOWN: 4}))
    assert ports[4]["devices"] == []
    assert ports[4]["clients"] == [f"client:{C_WIRED}"]
    assert ports[4]["unknown_mac_count"] == 1


def test_without_mac_table_no_device_field() -> None:
    nodes, edges = scene()
    result = build_switch_topology(
        nodes,
        edges,
        gateway_id=GW,
        gateway_fdb=LAN2,
        gateway_trunk_map=None,
        switches=[switch()],
        device_names=NAMES,
    )
    for port in sw_node(result)["attributes"]["ports"]:
        assert "devices" not in port


def test_devices_sorted_named_first_and_capped() -> None:
    macs = [f"02:00:00:01:{i // 256:02x}:{i % 256:02x}" for i in range(80)]
    names = {m: {"name": None, "ip": f"198.51.100.{i + 1}"} for i, m in enumerate(macs)}
    names[macs[50]] = {"name": "Zeta", "ip": None}
    names[macs[60]] = {"name": "alpha", "ip": "198.51.100.99"}
    fdb = {GW: 2, **dict.fromkeys(macs, 6)}
    devices = ports_of(named_run(fdb, names))[6]["devices"]
    assert len(devices) == MAX_PORT_DEVICES
    assert devices[0]["name"] == "alpha" and devices[1]["name"] == "Zeta"
    ips = [d["ip"] for d in devices[2:]]
    assert ips[:3] == ["198.51.100.1", "198.51.100.2", "198.51.100.3"]  # numeric order


def test_odd_name_rows_ignored() -> None:
    names: dict[Any, Any] = {
        "not-a-mac": {"name": "x", "ip": "1.2.3.4"},
        NAS: "nas",
        STATIC: {"name": "", "ip": ""},
        7: {"name": "y"},
    }
    ports = ports_of(named_run({GW: 2, NAS: 4, STATIC: 6}, names))
    assert ports[4]["devices"] == [] and ports[6]["devices"] == []


# --- mesh wiring -------------------------------------------------------------------


def test_switch_device_names_from_leases_and_arp() -> None:
    leases = {
        "02:00:00:00:D0:01": {"ip": "192.0.2.20", "hostname": "nas"},
        "02:00:00:00:D0:03": {"ip": "192.0.2.150", "hostname": "*"},
        "bad": "row",
    }
    arp = {
        "02:00:00:00:d0:02": "192.0.2.9",
        "02:00:00:00:d0:01": "192.0.2.21",  # the lease's IP wins
        "02:00:00:00:d0:04": "",
    }
    names = topology_mesh._switch_device_names(leases, arp)
    assert names == {
        "02:00:00:00:d0:01": {"name": "nas", "ip": "192.0.2.20"},
        "02:00:00:00:d0:03": {"name": None, "ip": "192.0.2.150"},
        "02:00:00:00:d0:02": {"name": None, "ip": "192.0.2.9"},
    }
