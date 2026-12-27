"""Tests for topology_mesh.py — Multi-router mesh topology aggregator."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from custom_components.openwrt_router import topology_mesh
from custom_components.openwrt_router.coordinator import OpenWrtCoordinatorData
from custom_components.openwrt_router.topology_mesh import (
    _deduplicate_clients,
    _detect_inter_router_edges,
    _one_uplink_per_router,
    _detect_router_role,
    _has_active_sta_interface,
    _is_private_ip,
)
from tests import mesh_switch_kit as kit


def _make_data(
    router_info: dict | None = None,
    wan_status: dict | None = None,
    wan_connected: bool = False,
    clients: list | None = None,
    dhcp_leases: dict | None = None,
    sta_interfaces: list | None = None,
    port_vlan_map: dict | None = None,
    port_fdb_map: dict | None = None,
    trunk_port_map: dict | None = None,
    port_stats: list | None = None,
) -> OpenWrtCoordinatorData:
    """Create minimal OpenWrtCoordinatorData for mesh tests."""
    data = OpenWrtCoordinatorData()
    data.router_info = router_info or {}
    data.wan_status = wan_status or {}
    data.wan_connected = wan_connected
    data.clients = clients or []
    data.dhcp_leases = dhcp_leases or {}
    data.sta_interfaces = sta_interfaces or []
    data.port_vlan_map = port_vlan_map or {}
    data.port_fdb_map = port_fdb_map or {}
    data.trunk_port_map = trunk_port_map or {}
    data.port_stats = port_stats or []
    return data


# =====================================================================
# _is_private_ip
# =====================================================================

class TestIsPrivateIp:
    def test_private_10(self):
        assert _is_private_ip("10.10.10.1") is True

    def test_private_192(self):
        assert _is_private_ip("192.168.1.1") is True

    def test_public(self):
        assert _is_private_ip("185.220.100.1") is False

    def test_invalid(self):
        assert _is_private_ip("not-an-ip") is True

    def test_empty(self):
        assert _is_private_ip("") is True


# =====================================================================
# _detect_router_role
# =====================================================================

class TestDetectRouterRole:
    def test_gateway_with_public_wan_ip(self):
        """Gateway: WAN connected + dhcp proto + public IP."""
        data = _make_data(
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.220.100.1"},
            wan_connected=True,
        )
        assert _detect_router_role(data, "10.10.10.1") == "gateway"

    def test_gateway_with_different_private_wan_ip(self):
        """Gateway: WAN IP differs from host LAN IP (even if private)."""
        data = _make_data(
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "172.16.1.71"},
            wan_connected=True,
        )
        assert _detect_router_role(data, "10.10.10.1") == "gateway"

    def test_ap_no_wan(self):
        """AP: WAN not connected."""
        data = _make_data(
            wan_status={"connected": False, "proto": "none"},
            wan_connected=False,
        )
        assert _detect_router_role(data, "10.10.10.2") == "ap"

    def test_ap_empty_wan(self):
        """AP: Empty WAN status."""
        data = _make_data()
        assert _detect_router_role(data, "10.10.10.3") == "ap"

    def test_ap_wan_connected_but_same_ip(self):
        """AP: WAN says connected but IP equals host IP (loopback-like)."""
        data = _make_data(
            wan_status={"connected": True, "proto": "static", "ipv4": "10.10.10.2"},
            wan_connected=True,
        )
        assert _detect_router_role(data, "10.10.10.2") == "ap"

    def test_ap_wan_no_proto(self):
        """AP: WAN connected but proto not a WAN type."""
        data = _make_data(
            wan_status={"connected": True, "proto": "none", "ipv4": "10.10.10.2"},
            wan_connected=True,
        )
        assert _detect_router_role(data, "10.10.10.2") == "ap"

    def test_gateway_pppoe(self):
        """Gateway: PPPoE connection."""
        data = _make_data(
            wan_status={"connected": True, "proto": "pppoe", "ipv4": "95.90.100.1"},
            wan_connected=True,
        )
        assert _detect_router_role(data, "10.10.10.1") == "gateway"


# =====================================================================
# _detect_inter_router_edges
# =====================================================================

class TestDetectInterRouterEdges:
    def test_dhcp_ip_match(self):
        """Gateway's DHCP leases contain AP's host IP → LAN uplink edge."""
        gw_data = _make_data(
            router_info={"mac": "AA:BB:CC:DD:EE:01", "hostname": "gateway"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
            dhcp_leases={
                "AA:BB:CC:DD:EE:02": {"ip": "10.10.10.2", "hostname": "ap2"},
            },
        )
        ap_data = _make_data(
            router_info={"mac": "AA:BB:CC:DD:EE:02", "hostname": "ap2"},
        )
        router_data = [
            ("AA:BB:CC:DD:EE:01", "10.10.10.1", gw_data),
            ("AA:BB:CC:DD:EE:02", "10.10.10.2", ap_data),
        ]
        edges = _detect_inter_router_edges([], router_data)
        assert len(edges) == 1
        assert edges[0]["relationship"] == "lan_uplink"
        assert edges[0]["from"] == "AA:BB:CC:DD:EE:01"
        assert edges[0]["to"] == "AA:BB:CC:DD:EE:02"

    def test_dhcp_mac_match(self):
        """Gateway's DHCP leases contain AP's MAC → LAN uplink edge."""
        gw_data = _make_data(
            router_info={"mac": "GW:00:00:00:00:01"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
            dhcp_leases={
                "AP:00:00:00:00:02": {"ip": "10.10.10.99", "hostname": "ap2"},
            },
        )
        ap_data = _make_data(
            router_info={"mac": "AP:00:00:00:00:02"},
        )
        router_data = [
            ("GW:00:00:00:00:01", "10.10.10.1", gw_data),
            ("AP:00:00:00:00:02", "10.10.10.2", ap_data),
        ]
        edges = _detect_inter_router_edges([], router_data)
        assert len(edges) == 1
        assert edges[0]["relationship"] == "lan_uplink"

    def test_wifi_client_cross_reference(self):
        """AP's MAC appears as WiFi client on another router → WiFi uplink."""
        router1_data = _make_data(
            router_info={"mac": "R1:00:00:00:00:01"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
            clients=[
                {"mac": "R2:00:00:00:00:02", "signal": -55, "radio": "phy0-ap0"},
            ],
        )
        router2_data = _make_data(
            router_info={"mac": "R2:00:00:00:00:02"},
        )
        router_data = [
            ("R1:00:00:00:00:01", "10.10.10.1", router1_data),
            ("R2:00:00:00:00:02", "10.10.10.2", router2_data),
        ]
        edges = _detect_inter_router_edges([], router_data)
        wifi_edges = [e for e in edges if e["relationship"] == "wifi_uplink"]
        assert len(wifi_edges) == 1
        assert wifi_edges[0]["from"] == "R1:00:00:00:00:01"
        assert wifi_edges[0]["to"] == "R2:00:00:00:00:02"
        assert wifi_edges[0]["attributes"]["signal"] == -55

    def test_subnet_fallback(self):
        """Unconnected AP on same subnet → mesh_member (inferred)."""
        gw_data = _make_data(
            router_info={"mac": "GW:MAC"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
            dhcp_leases={},
        )
        ap_data = _make_data(
            router_info={"mac": "AP:MAC"},
        )
        router_data = [
            ("GW:MAC", "10.10.10.1", gw_data),
            ("AP:MAC", "10.10.10.5", ap_data),
        ]
        edges = _detect_inter_router_edges([], router_data)
        assert len(edges) == 1
        assert edges[0]["relationship"] == "mesh_member"
        assert edges[0]["inferred"] is True

    def test_no_duplicate_edges(self):
        """Same AP found via both DHCP and WiFi → only one edge."""
        gw_data = _make_data(
            router_info={"mac": "GW:00"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
            dhcp_leases={
                "AP:00": {"ip": "10.10.10.2", "hostname": "ap2"},
            },
            clients=[
                {"mac": "AP:00", "signal": -60, "radio": "phy0-ap0"},
            ],
        )
        ap_data = _make_data(router_info={"mac": "AP:00"})
        router_data = [
            ("GW:00", "10.10.10.1", gw_data),
            ("AP:00", "10.10.10.2", ap_data),
        ]
        edges = _detect_inter_router_edges([], router_data)
        # DHCP match wins (checked first), WiFi is skipped due to seen_edges
        assert len(edges) == 1

    def test_two_mesh_routers_that_only_see_each_other_keep_a_way_up(self):
        """Both list each other as clients: one of them hangs on the gateway."""
        gw_data = _make_data(
            router_info={"mac": "GW:00"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
        )
        a = _make_data(
            router_info={"mac": "AP:01"}, clients=[{"mac": "AP:02", "signal": -60}]
        )
        b = _make_data(
            router_info={"mac": "AP:02"}, clients=[{"mac": "AP:01", "signal": -61}]
        )
        edges = _detect_inter_router_edges(
            [],
            [
                ("GW:00", "10.10.10.1", gw_data),
                ("AP:01", "10.10.10.2", a),
                ("AP:02", "10.10.10.3", b),
            ],
        )
        parents = {e["to"]: e["from"] for e in edges}
        assert len(edges) == 2 and set(parents) == {"AP:01", "AP:02"}
        [top] = [ap for ap, parent in parents.items() if parent == "GW:00"]
        [guess] = [e for e in edges if e["to"] == top]
        assert guess["inferred"] is True  # a guess, never shown as measured
        assert guess["attributes"]["detection_method"] == "subnet_fallback"

    @pytest.mark.parametrize("reverse", [False, True])
    def test_measured_way_out_of_a_mesh_loop_is_kept(self, reverse):
        """B sees A strongly and the gateway weakly; A only sees B."""

        def _edge_of(frm, to, method, relationship="wifi_uplink"):
            return {
                "id": f"{frm}--uplink--{to}",
                "from": frm,
                "to": to,
                "relationship": relationship,
                "attributes": {"detection_method": method},
            }

        edges = [
            _edge_of("A", "B", "wifi_client_mac"),
            _edge_of("B", "A", "wifi_client_mac"),
            _edge_of("GW", "B", "sta_iface_fallback"),
        ]
        if reverse:
            edges.reverse()
        kept = _one_uplink_per_router(edges, {"GW": "gateway", "A": "ap", "B": "ap"})
        assert {e["to"]: e["from"] for e in kept} == {"A": "B", "B": "GW"}

    def test_multiple_aps(self):
        """Gateway with 3 APs → 3 uplink edges."""
        gw_data = _make_data(
            router_info={"mac": "GW:00"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
            dhcp_leases={
                "AP:01": {"ip": "10.10.10.2", "hostname": "ap2"},
                "AP:02": {"ip": "10.10.10.3", "hostname": "ap3"},
                "AP:03": {"ip": "10.10.10.4", "hostname": "ap4"},
            },
        )
        router_data = [
            ("GW:00", "10.10.10.1", gw_data),
            ("AP:01", "10.10.10.2", _make_data(router_info={"mac": "AP:01"})),
            ("AP:02", "10.10.10.3", _make_data(router_info={"mac": "AP:02"})),
            ("AP:03", "10.10.10.4", _make_data(router_info={"mac": "AP:03"})),
        ]
        edges = _detect_inter_router_edges([], router_data)
        assert len(edges) == 3
        assert all(e["from"] == "GW:00" for e in edges)

    # ---- WLAN-Repeater detection (sta_interfaces) -----------------------

    def test_sta_mac_added_to_lookup(self):
        """STA-MAC of repeater router is found in gateway client list →
        Method 2 produces a wifi_uplink edge even though the repeater's
        LAN MAC differs from the STA MAC."""
        gw_data = _make_data(
            router_info={"mac": "GW:LAN:00:00:00:01"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
            clients=[
                {"mac": "RP:STA:00:00:00:02", "signal": -58, "radio": "phy0-ap0"},
            ],
        )
        # Repeater's LAN MAC differs from its STA-mode wireless MAC
        rp_data = _make_data(
            router_info={"mac": "RP:LAN:00:00:00:02"},
            sta_interfaces=[
                {"ifname": "wlan1-sta", "mode": "sta",
                 "mac": "RP:STA:00:00:00:02", "bssid": "GW:AP:00:00:00:01",
                 "ssid": "sECUREaP", "signal": -58},
            ],
        )
        router_data = [
            ("GW:LAN:00:00:00:01", "10.10.10.1", gw_data),
            ("RP:LAN:00:00:00:02", "10.10.10.2", rp_data),
        ]
        edges = _detect_inter_router_edges([], router_data)
        assert len(edges) == 1
        assert edges[0]["relationship"] == "wifi_uplink"
        assert edges[0]["from"] == "GW:LAN:00:00:00:01"
        assert edges[0]["to"] == "RP:LAN:00:00:00:02"
        assert edges[0]["attributes"]["ap_port"] is None
        assert edges[0]["attributes"]["vlan_tags"] == []

    def test_repeater_override_promotes_lan_to_wifi_uplink(self):
        """When the gateway hands out a DHCP lease to a repeater router, an
        *associated* STA interface (bssid + signal present) without WAN-port
        carrier forces the edge to wifi_uplink."""
        gw_data = _make_data(
            router_info={"mac": "GW:00"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
            dhcp_leases={
                "RP:00": {"ip": "10.10.10.5", "hostname": "repeater"},
            },
            port_fdb_map={"rp:00": "lan3"},
            port_vlan_map={"lan3": [10, 20, 30]},
        )
        rp_data = _make_data(
            router_info={"mac": "RP:00"},
            # Real association: bssid + signal present
            sta_interfaces=[
                {"ifname": "wlan1-sta", "mode": "sta",
                 "mac": "RP:STA:00", "bssid": "GW:AP:00",
                 "ssid": "sECUREaP", "signal": -58},
            ],
            # WAN port without carrier → wireless backhaul
            port_stats=[
                {"name": "wan", "up": False, "speed_mbps": None},
                {"name": "lan1", "up": False, "speed_mbps": None},
            ],
        )
        router_data = [
            ("GW:00", "10.10.10.1", gw_data),
            ("RP:00", "10.10.10.5", rp_data),
        ]
        edges = _detect_inter_router_edges([], router_data)
        assert len(edges) == 1
        e = edges[0]
        assert e["relationship"] == "wifi_uplink"
        assert e["attributes"]["link_type"] == "wifi"
        assert e["attributes"]["ap_port"] is None
        assert e["attributes"]["vlan_tags"] == []
        # Override marker preserved for diagnostics
        assert "repeater_override" in e["attributes"]["detection_method"]
        # gateway_port stripped — wireless link has none
        assert "gateway_port" not in e["attributes"]

    def test_repeater_override_skipped_when_wan_carrier_up(self):
        """AP3 case: a router has a STA interface configured AND iwinfo data,
        but the WAN port is plugged in (carrier=True). Override must be
        skipped — physical Ethernet wins over wireless backhaul."""
        gw_data = _make_data(
            router_info={"mac": "GW:00"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
            dhcp_leases={
                "AP3:00": {"ip": "10.10.10.3", "hostname": "ap3"},
            },
            port_fdb_map={"ap3:00": "lan3"},
            port_vlan_map={"lan3": [10, 20, 30]},
        )
        ap3_data = _make_data(
            router_info={"mac": "AP3:00"},
            # Even associated STA: cable trumps wireless
            sta_interfaces=[
                {"ifname": "wlan1-sta", "mode": "sta",
                 "mac": "AP3:STA:00", "bssid": "GW:AP:00",
                 "ssid": "sECUREaP", "signal": -55},
            ],
            port_stats=[
                {"name": "wan", "up": True, "speed_mbps": 1000},
                {"name": "lan1", "up": False, "speed_mbps": None},
            ],
        )
        router_data = [
            ("GW:00", "10.10.10.1", gw_data),
            ("AP3:00", "10.10.10.3", ap3_data),
        ]
        edges = _detect_inter_router_edges([], router_data)
        assert len(edges) == 1
        e = edges[0]
        assert e["relationship"] == "lan_uplink", (
            "WAN-port carrier=True must keep the wired edge intact"
        )
        assert e["attributes"]["link_type"] == "lan"
        assert e["attributes"]["ap_port"] == "wan"
        assert e["attributes"]["gateway_port"] == "lan3"
        assert e["attributes"]["vlan_tags"] == [10, 20, 30]

    def test_repeater_override_skipped_when_sta_inactive(self):
        """A stale UCI sta-mode entry without iwinfo association (no bssid,
        no signal) must NOT trigger the repeater override."""
        gw_data = _make_data(
            router_info={"mac": "GW:00"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
            dhcp_leases={
                "AP:STALE": {"ip": "10.10.10.6", "hostname": "ap-stale"},
            },
            port_fdb_map={"ap:stale": "lan2"},
            port_vlan_map={"lan2": [20]},
        )
        ap_stale = _make_data(
            router_info={"mac": "AP:STALE"},
            # UCI-fallback shape: mode=sta but no association
            sta_interfaces=[
                {"ifname": "default_radio0", "mode": "sta",
                 "mac": "", "bssid": "", "ssid": "leftover", "signal": None},
            ],
            # port_stats omitted on purpose — even without WAN-carrier
            # information the inactive STA must still be ignored
        )
        router_data = [
            ("GW:00", "10.10.10.1", gw_data),
            ("AP:STALE", "10.10.10.6", ap_stale),
        ]
        edges = _detect_inter_router_edges([], router_data)
        assert len(edges) == 1
        e = edges[0]
        assert e["relationship"] == "lan_uplink"
        assert e["attributes"]["ap_port"] == "wan"
        assert e["attributes"]["gateway_port"] == "lan2"

    def test_repeater_override_active_when_sta_assoc_and_wan_down(self):
        """Regression guard: a genuine repeater (associated STA + WAN port
        without carrier) must still be promoted to wifi_uplink."""
        gw_data = _make_data(
            router_info={"mac": "GW:00"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
            dhcp_leases={
                "RP:GENUINE": {"ip": "10.10.10.50", "hostname": "openwrt"},
            },
            port_fdb_map={"rp:genuine": "lan1"},
            port_vlan_map={"lan1": [30]},
        )
        repeater = _make_data(
            router_info={"mac": "RP:GENUINE"},
            sta_interfaces=[
                {"ifname": "wlan0-sta", "mode": "sta",
                 "mac": "RP:STA:GENUINE", "bssid": "GW:AP:5G",
                 "ssid": "sECUREaP", "signal": -65},
            ],
            port_stats=[
                {"name": "wan", "up": False, "speed_mbps": None},
            ],
        )
        router_data = [
            ("GW:00", "10.10.10.1", gw_data),
            ("RP:GENUINE", "10.10.10.50", repeater),
        ]
        edges = _detect_inter_router_edges([], router_data)
        assert len(edges) == 1
        e = edges[0]
        assert e["relationship"] == "wifi_uplink"
        assert "repeater_override" in e["attributes"]["detection_method"]
        assert e["attributes"]["ap_port"] is None

    # ---- Mesh backhaul (802.11s) — the 10.10.30.50 case -----------------

    def test_mesh_ap_promoted_to_wifi_uplink(self):
        """A wirelessly-meshed AP (mode=mesh point, no client-style bssid/signal)
        that got a lan_uplink via ARP/FDB must be promoted to wifi_uplink — not
        left as 'Kabel'. Regression for the VLAN-30 mesh AP 10.10.30.50.
        """
        gw_data = _make_data(
            router_info={"mac": "GW:00"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
            # AP reached via the gateway's ARP+FDB trunk map (static IP, no DHCP).
            trunk_port_map={"10.10.30.50": "lan4"},
            port_vlan_map={"lan4": [30]},
        )
        mesh_ap = _make_data(
            router_info={"mac": "AP:MESH30"},
            # 802.11s backhaul: mode present, but NO client bssid/signal.
            sta_interfaces=[
                {"ifname": "mesh0", "mode": "mesh point",
                 "mac": "", "bssid": "", "ssid": "backhaul", "signal": None},
            ],
            # No 'wan'-named port with carrier → not a wired uplink.
            port_stats=[{"name": "lan1", "up": True, "speed_mbps": 1000}],
        )
        router_data = [
            ("GW:00", "10.10.10.1", gw_data),
            ("AP:MESH30", "10.10.30.50", mesh_ap),
        ]
        edges = _detect_inter_router_edges([], router_data)
        assert len(edges) == 1
        e = edges[0]
        assert e["relationship"] == "wifi_uplink"
        assert "repeater_override" in e["attributes"]["detection_method"]
        assert e["attributes"]["ap_port"] is None
        assert e["attributes"]["vlan_tags"] == []

    def test_mesh_ap_with_wan_carrier_stays_wired(self):
        """A mesh-capable device that IS cabled (wan port carrier up) must stay
        lan_uplink — a plugged cable still wins over a mesh iface."""
        gw_data = _make_data(
            router_info={"mac": "GW:00"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
            trunk_port_map={"10.10.30.51": "lan5"},
            port_vlan_map={"lan5": [30]},
        )
        cabled = _make_data(
            router_info={"mac": "AP:CABLED"},
            sta_interfaces=[
                {"ifname": "mesh0", "mode": "mesh point",
                 "mac": "", "bssid": "", "ssid": "backhaul", "signal": None},
            ],
            port_stats=[{"name": "wan", "up": True, "speed_mbps": 1000}],
        )
        router_data = [
            ("GW:00", "10.10.10.1", gw_data),
            ("AP:CABLED", "10.10.30.51", cabled),
        ]
        edges = _detect_inter_router_edges([], router_data)
        assert len(edges) == 1
        assert edges[0]["relationship"] == "lan_uplink"

    def test_cross_subnet_mesh_ap_gets_wifi_uplink_fallback(self):
        """A mesh AP on a DIFFERENT subnet/VLAN (no DHCP/trunk/subnet match) but
        with an active mesh iface must still get a wifi_uplink — not fall through
        to the frontend's 'wired' default. Cross-subnet mesh backhaul case."""
        gw_data = _make_data(
            router_info={"mac": "GW:00"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
            # No DHCP lease, no trunk_port_map entry for the AP.
        )
        mesh_ap = _make_data(
            router_info={"mac": "AP:MESH30"},
            sta_interfaces=[
                {"ifname": "mesh0", "mode": "mesh", "mac": "",
                 "bssid": "", "ssid": "backhaul", "signal": None},
            ],
            port_stats=[{"name": "lan1", "up": True, "speed_mbps": 1000}],
        )
        router_data = [
            ("GW:00", "10.10.10.1", gw_data),
            ("AP:MESH30", "10.10.30.50", mesh_ap),  # different /24
        ]
        edges = _detect_inter_router_edges([], router_data)
        assert len(edges) == 1
        e = edges[0]
        assert e["relationship"] == "wifi_uplink"
        assert e["attributes"]["detection_method"] == "sta_iface_fallback"
        assert e["inferred"] is True

    def test_cross_subnet_router_without_sta_gets_no_edge(self):
        """Regression guard: a plain router on a different subnet with NO wireless
        uplink iface still gets no inferred edge (unchanged behaviour)."""
        gw_data = _make_data(
            router_info={"mac": "GW:00"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
        )
        other = _make_data(router_info={"mac": "R:OTHER"})
        router_data = [
            ("GW:00", "10.10.10.1", gw_data),
            ("R:OTHER", "10.99.99.2", other),  # different /24, no sta iface
        ]
        edges = _detect_inter_router_edges([], router_data)
        assert edges == []


class TestHasActiveStaInterface:
    def test_mesh_point_counts_without_bssid_signal(self):
        data = _make_data(
            sta_interfaces=[
                {"ifname": "mesh0", "mode": "mesh point",
                 "mac": "", "bssid": "", "signal": None},
            ]
        )
        assert _has_active_sta_interface(data) is True

    def test_mesh_mode_variants_count(self):
        for mode in ("mesh", "mesh point", "mesh_point"):
            data = _make_data(
                sta_interfaces=[{"ifname": "m", "mode": mode, "signal": None}]
            )
            assert _has_active_sta_interface(data) is True, mode

    def test_associated_client_sta_counts(self):
        data = _make_data(
            sta_interfaces=[
                {"ifname": "wlan0", "mode": "sta",
                 "bssid": "AA:BB:CC:00:11:22", "signal": -60},
            ]
        )
        assert _has_active_sta_interface(data) is True

    def test_inactive_client_sta_does_not_count(self):
        data = _make_data(
            sta_interfaces=[
                {"ifname": "wlan0", "mode": "sta",
                 "bssid": "", "signal": None},
            ]
        )
        assert _has_active_sta_interface(data) is False

    def test_no_sta_interfaces(self):
        assert _has_active_sta_interface(_make_data()) is False

    # ---- Edge enrichment: ap_port + vlan_tags ---------------------------

    def test_lan_uplink_has_ap_port_and_vlan_tags(self):
        """A confirmed Ethernet uplink carries ap_port='wan' plus the VLAN
        tags of the gateway port (Trunk = >1 entries)."""
        gw_data = _make_data(
            router_info={"mac": "GW:01"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
            dhcp_leases={
                "AP:01": {"ip": "10.10.10.2", "hostname": "ap1"},
            },
            port_fdb_map={"ap:01": "lan3"},
            port_vlan_map={"lan3": [10, 20, 30]},
        )
        ap_data = _make_data(router_info={"mac": "AP:01"})
        router_data = [
            ("GW:01", "10.10.10.1", gw_data),
            ("AP:01", "10.10.10.2", ap_data),
        ]
        edges = _detect_inter_router_edges([], router_data)
        assert len(edges) == 1
        attrs = edges[0]["attributes"]
        assert attrs["gateway_port"] == "lan3"
        assert attrs["ap_port"] == "wan"
        assert attrs["vlan_tags"] == [10, 20, 30]

    def test_lan_uplink_without_vlan_data(self):
        """Without port_vlan_map, vlan_tags falls back to []."""
        gw_data = _make_data(
            router_info={"mac": "GW:02"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
            dhcp_leases={
                "AP:02": {"ip": "10.10.10.3", "hostname": "ap2"},
            },
            port_fdb_map={"ap:02": "lan2"},
            # No port_vlan_map provided
        )
        ap_data = _make_data(router_info={"mac": "AP:02"})
        router_data = [
            ("GW:02", "10.10.10.1", gw_data),
            ("AP:02", "10.10.10.3", ap_data),
        ]
        edges = _detect_inter_router_edges([], router_data)
        assert len(edges) == 1
        assert edges[0]["attributes"]["ap_port"] == "wan"
        assert edges[0]["attributes"]["vlan_tags"] == []

    def test_subnet_fallback_carries_empty_port_info(self):
        """mesh_member edges always have ap_port=None + vlan_tags=[]."""
        gw_data = _make_data(
            router_info={"mac": "GW:03"},
            wan_status={"connected": True, "proto": "dhcp", "ipv4": "185.1.1.1"},
            wan_connected=True,
        )
        ap_data = _make_data(router_info={"mac": "AP:03"})
        router_data = [
            ("GW:03", "10.10.10.1", gw_data),
            ("AP:03", "10.10.10.6", ap_data),
        ]
        edges = _detect_inter_router_edges([], router_data)
        assert len(edges) == 1
        assert edges[0]["relationship"] == "mesh_member"
        assert edges[0]["attributes"]["ap_port"] is None
        assert edges[0]["attributes"]["vlan_tags"] == []


# =====================================================================
# _deduplicate_clients
# =====================================================================

class TestDeduplicateClients:
    def test_no_duplicates(self):
        clients = [
            {"mac": "aa:bb:cc:dd:ee:01", "signal": -50},
            {"mac": "aa:bb:cc:dd:ee:02", "signal": -60},
        ]
        result = _deduplicate_clients(clients)
        assert len(result) == 2

    def test_duplicate_keeps_stronger_signal(self):
        """Same MAC on two APs — keep the one with stronger signal."""
        clients = [
            {"mac": "aa:bb:cc:dd:ee:01", "signal": -70, "ap_mac": "router1"},
            {"mac": "aa:bb:cc:dd:ee:01", "signal": -50, "ap_mac": "router2"},
        ]
        result = _deduplicate_clients(clients)
        assert len(result) == 1
        assert result[0]["signal"] == -50

    def test_duplicate_none_signal_loses(self):
        """One entry has signal, other has None — keep the one with signal."""
        clients = [
            {"mac": "aa:bb:cc:dd:ee:01", "signal": None},
            {"mac": "aa:bb:cc:dd:ee:01", "signal": -65},
        ]
        result = _deduplicate_clients(clients)
        assert len(result) == 1
        assert result[0]["signal"] == -65

    def test_empty_list(self):
        assert _deduplicate_clients([]) == []

    def test_no_mac_kept(self):
        """Clients without MAC are kept (can't deduplicate)."""
        clients = [
            {"mac": "", "signal": -50},
        ]
        result = _deduplicate_clients(clients)
        assert len(result) == 0  # Empty MAC is skipped


# =====================================================================
# Home Assistant registry names on client nodes
# =====================================================================

from types import SimpleNamespace  # noqa: E402
from unittest.mock import MagicMock, patch  # noqa: E402

from custom_components.openwrt_router.topology_mesh import _apply_ha_names  # noqa: E402

_MESH = "custom_components.openwrt_router.topology_mesh"
# hass.data with both registries present (the values are never read: the
# getters are patched)
_REGISTRIES_LOADED = {"device_registry": object(), "entity_registry": object()}


def _client_node(mac: str, hostname: str | None = None) -> dict:
    return {
        "id": f"client:{mac.lower()}",
        "type": "client",
        "label": hostname or mac,
        "attributes": {"mac": mac, "hostname": hostname},
    }


def _device(name=None, name_by_user=None, manufacturer=None, model=None):
    return SimpleNamespace(
        name=name, name_by_user=name_by_user, manufacturer=manufacturer, model=model
    )


def _tracker(unique_id: str, name: str | None):
    return SimpleNamespace(domain="device_tracker", unique_id=unique_id, name=name)


def _apply(nodes, devices=None, trackers=None):
    """Run _apply_ha_names against fake registries.

    devices: {normalised mac: device}, trackers: [registry entries].
    """
    devices = devices or {}

    def _get_device(connections):
        ((_kind, mac),) = connections
        return devices.get(mac)

    dev_reg = SimpleNamespace(async_get_device=_get_device)
    entries = [SimpleNamespace(entry_id="01ENTRY")]
    with (
        patch(f"{_MESH}.dr.async_get", return_value=dev_reg),
        patch(f"{_MESH}.er.async_get", return_value=object()),
        patch(
            f"{_MESH}.er.async_entries_for_config_entry",
            return_value=trackers or [],
        ),
    ):
        _apply_ha_names(SimpleNamespace(data=_REGISTRIES_LOADED), nodes, entries)
    return nodes


class TestApplyHaNames:
    MAC = "dc:e5:5b:44:8d:9f"

    def test_user_device_name_wins(self):
        node = _client_node(self.MAC, hostname="nest-hub")
        _apply(
            [node],
            devices={self.MAC: _device("Google Nest Hub", "Küche Display", "Google", "Nest Hub")},
            trackers=[_tracker(self.MAC.upper(), "Tracker-Name")],
        )
        attrs = node["attributes"]
        assert attrs["ha_name"] == "Küche Display"
        assert attrs["ha_name_source"] == "user"
        assert attrs["ha_manufacturer"] == "Google"
        assert attrs["ha_model"] == "Nest Hub"
        # Router data stays untouched
        assert attrs["hostname"] == "nest-hub"
        assert node["label"] == "nest-hub"

    def test_renamed_tracker_before_device_name(self):
        node = _client_node(self.MAC)
        _apply(
            [node],
            devices={self.MAC: _device("Google Nest Hub")},
            trackers=[_tracker("01ENTRY_tracker_dce55b448d9f", "Wohnzimmer Hub")],
        )
        assert node["attributes"]["ha_name"] == "Wohnzimmer Hub"
        assert node["attributes"]["ha_name_source"] == "user"

    def test_device_name_from_other_integration(self):
        node = _client_node(self.MAC)
        _apply([node], devices={self.MAC: _device("Shelly Plus 1", manufacturer="Shelly")})
        assert node["attributes"]["ha_name"] == "Shelly Plus 1"
        assert node["attributes"]["ha_name_source"] == "device"
        assert node["attributes"]["ha_manufacturer"] == "Shelly"

    def test_mac_spelling_is_normalised(self):
        node = _client_node("DC-E5-5B-44-8D-9F")
        _apply([node], devices={self.MAC: _device("Nest")})
        assert node["attributes"]["ha_name"] == "Nest"

    def test_tracker_without_user_name_is_ignored(self):
        node = _client_node(self.MAC)
        _apply([node], trackers=[_tracker(self.MAC, None)])
        assert "ha_name" not in node["attributes"]

    def test_no_match_adds_nothing(self):
        node = _client_node(self.MAC, hostname="tab")
        _apply([node])
        assert set(node["attributes"]) == {"mac", "hostname"}

    def test_router_nodes_are_skipped(self):
        router = {"id": "r1", "type": "router", "attributes": {"mac": self.MAC}}
        _apply([router], devices={self.MAC: _device("Gateway")})
        assert "ha_name" not in router["attributes"]

    def test_mac_like_device_name_does_not_win(self):
        node = _client_node(self.MAC, hostname="nest-hub")
        _apply([node], devices={self.MAC: _device("DC:E5:5B:44:8D:9F", manufacturer="Google")})
        assert "ha_name" not in node["attributes"]
        assert node["attributes"]["ha_manufacturer"] == "Google"

    def test_bare_hass_without_registries_is_a_no_op(self):
        node = _client_node(self.MAC)
        _apply_ha_names(SimpleNamespace(), [node], [])
        assert "ha_name" not in node["attributes"]

    def test_registries_not_loaded_are_not_created(self):
        """dr/er.async_get would create a registry — must not be called."""
        node = _client_node(self.MAC)
        with patch(f"{_MESH}.dr.async_get") as get_dr:
            _apply_ha_names(SimpleNamespace(data={}), [node], [])
        get_dr.assert_not_called()
        assert "ha_name" not in node["attributes"]


class TestApplyHaNamesRegistryApi:
    """HA 2026.8+ keeps one device per config entry: several integrations can
    register the same MAC. async_get_device is deprecated since 2026.10
    (ends 2027.8); async_get_devices returns every match. Cores below 2026.8
    (floor 2026.2) only have async_get_device.
    """

    MAC = "aa:bb:cc:dd:ee:ff"

    def _run(self, dev_reg, node):
        with (
            patch(f"{_MESH}.dr.async_get", return_value=dev_reg),
            patch(f"{_MESH}.er.async_get", return_value=object()),
            patch(f"{_MESH}.er.async_entries_for_config_entry", return_value=[]),
        ):
            _apply_ha_names(
                SimpleNamespace(data=_REGISTRIES_LOADED),
                [node],
                [SimpleNamespace(entry_id="01ENTRY")],
            )
        return node["attributes"]

    def _new_registry(self, devices):
        dev_reg = MagicMock(spec=["async_get_devices", "async_get_device"])
        dev_reg.async_get_devices.return_value = devices
        return dev_reg

    def test_new_api_is_used_instead_of_deprecated_lookup(self):
        dev_reg = self._new_registry([_device("Shelly Plus 1", manufacturer="Shelly")])
        attrs = self._run(dev_reg, _client_node(self.MAC.upper()))
        assert attrs["ha_name"] == "Shelly Plus 1"
        assert attrs["ha_name_source"] == "device"
        assert attrs["ha_manufacturer"] == "Shelly"
        dev_reg.async_get_devices.assert_called_once_with(
            connections={("mac", self.MAC)}
        )
        dev_reg.async_get_device.assert_not_called()

    def test_several_devices_prefer_the_user_name(self):
        dev_reg = self._new_registry(
            [
                _device("ESP Node", manufacturer="Espressif"),
                _device("Plug", name_by_user="Kitchen Plug", manufacturer="Shelly"),
            ]
        )
        attrs = self._run(dev_reg, _client_node(self.MAC))
        assert attrs["ha_name"] == "Kitchen Plug"
        assert attrs["ha_name_source"] == "user"
        assert attrs["ha_manufacturer"] == "Shelly"

    def test_several_devices_without_user_name_keep_the_first(self):
        dev_reg = self._new_registry(
            [_device("ESP Node", manufacturer="Espressif"), _device("Plug")]
        )
        attrs = self._run(dev_reg, _client_node(self.MAC))
        assert attrs["ha_name"] == "ESP Node"
        assert attrs["ha_manufacturer"] == "Espressif"

    def test_several_devices_prefer_a_real_name_over_a_mac_name(self):
        dev_reg = self._new_registry(
            [
                _device("AA:BB:CC:DD:EE:01", manufacturer="Generic"),
                _device("Plug", manufacturer="Shelly"),
            ]
        )
        attrs = self._run(dev_reg, _client_node(self.MAC))
        assert attrs["ha_name"] == "Plug"
        assert attrs["ha_manufacturer"] == "Shelly"

    def test_no_device_registered(self):
        attrs = self._run(self._new_registry([]), _client_node(self.MAC, "tab"))
        assert set(attrs) == {"mac", "hostname"}

    def test_falls_back_on_cores_without_async_get_devices(self):
        dev_reg = MagicMock(spec=["async_get_device"])
        dev_reg.async_get_device.return_value = _device("Nest", "Living Room Hub")
        attrs = self._run(dev_reg, _client_node(self.MAC))
        assert attrs["ha_name"] == "Living Room Hub"
        assert attrs["ha_name_source"] == "user"
        dev_reg.async_get_device.assert_called_once_with(
            connections={("mac", self.MAC)}
        )


# =====================================================================
# Managed switch wiring (package 5b, docs/plans/2026-11-30-managed-switch.md)
# =====================================================================

# build_mesh_snapshot of the kit fleet on main 8f99ec4 (before package 5b),
# generated_at replaced by "FIXED"; `vendor` of the port devices added later.
# Without a loaded switch entry the
# snapshot must stay byte-identical to it.
GOLDEN = Path(__file__).parent / "fixtures" / "mesh_no_switch_golden_v1540.json"


@pytest.fixture
def fresh_role_memory(monkeypatch):
    """The process-wide gateway memory must not leak between tests."""
    monkeypatch.setattr(topology_mesh, "_GATEWAY_MEMORY", {})


def _mesh(entries: list) -> dict:
    snap = topology_mesh.build_mesh_snapshot(kit.fake_hass(entries))
    snap["generated_at"] = "FIXED"
    return snap


def _text(snap: dict) -> str:
    return json.dumps(snap, indent=1, ensure_ascii=False) + "\n"


def _node(snap: dict, node_id: str) -> dict:
    return next(n for n in snap["nodes"] if n["id"] == node_id)


def _edge(snap: dict, edge_id: str) -> dict | None:
    return next((e for e in snap["edges"] if e["id"] == edge_id), None)


def _with_switch(options: dict | None = None, **kwargs) -> dict:
    return _mesh([*kit.router_entries(), kit.switch_entry(options=options, **kwargs)])


PORT_MAP = {kit.ENTRY_IDS[kit.GW]: 1, kit.ENTRY_IDS[kit.AP1]: 2}


@pytest.mark.usefixtures("fresh_role_memory")
class TestManagedSwitchWiring:
    def test_mesh_without_switch_entry_identical(self):
        assert _text(_mesh(kit.router_entries())) == GOLDEN.read_text(encoding="utf-8")

    @pytest.mark.parametrize(
        "switch",
        [
            pytest.param(lambda: kit.switch_entry(loaded=False), id="not_loaded"),
            pytest.param(lambda: kit.switch_entry(snapshot=None), id="no_snapshot"),
        ],
    )
    def test_switch_entry_without_snapshot_identical(self, switch):
        entry = switch()
        if entry.runtime_data is not None:
            entry.runtime_data.switch_coordinator.data = None
        snap = _mesh([*kit.router_entries(), entry])
        assert _text(snap) == GOLDEN.read_text(encoding="utf-8")

    def test_input_never_mutated(self):
        routers = kit.router_entries()
        switch = kit.switch_entry(options={"switch_port_map": dict(PORT_MAP)})
        before = copy.deepcopy(switch.runtime_data.switch_coordinator.data)
        options = copy.deepcopy(switch.options)
        _mesh([*routers, switch])
        assert switch.runtime_data.switch_coordinator.data == before
        assert switch.options == options

    def test_switch_replaces_inferred_and_carries_provenance(self):
        snap = _with_switch({"switch_port_map": dict(PORT_MAP)})
        ids = {n["id"] for n in snap["nodes"]}
        assert f"switch:{kit.GW}:lan2" not in ids
        node = _node(snap, kit.SW_NODE)
        assert node["managed"] is True and node["inferred"] is False
        attrs = node["attributes"]
        assert attrs["entry_id"] == kit.SW_ENTRY
        assert attrs["gateway_port"] == "lan2"
        assert attrs["uplink"] == {
            "gateway_port": "lan2",
            "switch_port": 1,
            "provenance": "observed",
            "conflict": None,
        }
        assert attrs["ap_count"] == 2
        ports = {p["if_index"]: p for p in attrs["ports"]}
        assert ports[1]["routers"] == [kit.GW]
        assert ports[2]["routers"] == [kit.AP1]

        gw_edge = _edge(snap, f"{kit.GW}--switch--{kit.SW_NODE}")
        assert gw_edge["inferred"] is False
        assert gw_edge["attributes"]["detection_method"] == "fdb"
        assert gw_edge["attributes"]["provenance"] == "observed"
        ap1 = _edge(snap, f"{kit.SW_NODE}--trunk--{kit.AP1}")
        assert ap1["attributes"]["provenance"] == "configured"
        assert ap1["attributes"]["switch_port"] == 2
        ap2 = _edge(snap, f"{kit.SW_NODE}--trunk--{kit.AP2}")
        assert ap2["inferred"] is True
        assert ap2["attributes"]["provenance"] == "inferred"
        assert ap2["attributes"]["switch_port"] is None
        # the old inferred switch edges are gone, the LLDP edge to AP3 stays
        assert not [e for e in snap["edges"] if f"switch:{kit.GW}:lan2" in e["id"]]
        lldp = _edge(snap, f"{kit.GW}--uplink--{kit.AP3}")
        assert lldp["attributes"]["detection_method"] == "lldp"
        # every edge of the switch says where it comes from
        for edge in snap["edges"]:
            if kit.SW_NODE in (edge["from"], edge["to"]):
                assert edge["attributes"]["provenance"] in {
                    "observed",
                    "configured",
                    "inferred",
                }
        assert snap["meta"]["inference_used"] is True
        assert snap["meta"]["node_count"] == len(snap["nodes"])
        assert snap["meta"]["edge_count"] == len(snap["edges"])

    def test_no_evidence_no_gateway_edge(self):
        """No switch MAC/IP in the gateway tables, no owner entry: node only."""
        routers = kit.router_entries()
        gw = routers[0].runtime_data.coordinator.data
        gw.port_fdb_map = {k: v for k, v in gw.port_fdb_map.items() if k != kit.SW_MAC}
        gw.trunk_port_map = {
            k: v for k, v in gw.trunk_port_map.items() if k != kit.SW_HOST
        }
        snap = _mesh([*routers, kit.switch_entry()])
        node = _node(snap, kit.SW_NODE)
        assert node["attributes"]["gateway_port"] is None
        assert node["attributes"]["uplink"] is None
        assert not [e for e in snap["edges"] if kit.SW_NODE in (e["from"], e["to"])]
        # nothing anchored: the inferred switch stays
        assert f"switch:{kit.GW}:lan2" in {n["id"] for n in snap["nodes"]}

    def test_owner_gateway_port_only_is_configured(self):
        routers = kit.router_entries()
        gw = routers[0].runtime_data.coordinator.data
        gw.port_fdb_map = {k: v for k, v in gw.port_fdb_map.items() if k != kit.SW_MAC}
        gw.trunk_port_map = {}
        snap = _mesh(
            [*routers, kit.switch_entry(options={"switch_gateway_port": "lan3"})]
        )
        edge = _edge(snap, f"{kit.GW}--switch--{kit.SW_NODE}")
        assert edge["attributes"]["detection_method"] == "manual"
        assert edge["attributes"]["provenance"] == "configured"
        assert edge["attributes"]["gateway_port"] == "lan3"

    def test_owner_gateway_port_differs_from_observed(self):
        snap = _with_switch({"switch_gateway_port": "lan3"})
        edge = _edge(snap, f"{kit.GW}--switch--{kit.SW_NODE}")
        assert edge["attributes"]["provenance"] == "observed"
        assert edge["attributes"]["conflict"] == [
            {"reason": "gateway_port_differs", "observed": ["lan2"], "configured": "lan3"}
        ]

    def test_port_map_keys_are_entry_ids(self):
        """Keys are router config entry_ids; node ids, the switch's own id,
        unknown ids and routers that are not loaded give no fact."""
        routers = kit.router_entries()
        routers[2].runtime_data = None  # AP2 not loaded
        options = {
            "switch_port_map": {
                kit.AP1: 3,  # a node id, not an entry_id
                kit.SW_ENTRY: 4,
                "deleted_router": 4,
                kit.ENTRY_IDS[kit.AP2]: 4,
                kit.ENTRY_IDS[kit.AP3]: 3,
            }
        }
        snap = _mesh([*routers, kit.switch_entry(options=options)])
        ports = {p["if_index"]: p["routers"] for p in _node(snap, kit.SW_NODE)["attributes"]["ports"]}
        assert ports[3] == [kit.AP3]
        assert ports[4] == []
        edge = _edge(snap, f"{kit.SW_NODE}--trunk--{kit.AP3}")
        assert edge["attributes"]["switch_port"] == 3
        # the owner's entry replaces AP3's LLDP edge on lan4 and says so
        assert _edge(snap, f"{kit.GW}--uplink--{kit.AP3}") is None
        reasons = [c["reason"] for c in edge["attributes"]["conflict"]]
        assert "replaces_observed_uplink" in reasons

    @pytest.mark.parametrize(
        "bad",
        [None, "x", ["a"], {"k": "v"}],
        ids=["none", "str", "list", "nonint_values"],
    )
    def test_odd_options_are_ignored(self, bad):
        snap = _with_switch({"switch_port_map": bad, "switch_gateway_port": 7})
        node = _node(snap, kit.SW_NODE)
        assert all(not p["routers"] for p in node["attributes"]["ports"])
        assert node["attributes"]["gateway_port"] == "lan2"  # observed

    def test_unreachable_switch_node_stays_offline(self):
        snapshot = kit.switch_snapshot(reachable=False)
        snap = _mesh([*kit.router_entries(), kit.switch_entry(snapshot=snapshot)])
        node = _node(snap, kit.SW_NODE)
        assert node["attributes"]["node_status"] == "offline"
        assert all(p["oper_up"] is None for p in node["attributes"]["ports"])

    def test_two_switches_sorted_and_separate(self):
        second = kit.switch_snapshot(
            entry_id="switch_entry_0", host="192.0.2.11", bridge_mac="c0:4a:00:99:99:99"
        )
        snap = _mesh(
            [
                *kit.router_entries(),
                kit.switch_entry(),
                kit.switch_entry(second, entry_id="switch_entry_0", host="192.0.2.11"),
            ]
        )
        managed = [n["id"] for n in snap["nodes"] if n.get("managed")]
        assert managed == ["switch:managed:switch_entry_0", kit.SW_NODE]
        # only the first switch is anchored (its MAC is in the gateway FDB)
        assert _node(snap, "switch:managed:switch_entry_0")["attributes"]["uplink"] is None

    def test_switch_is_never_a_client(self):
        """The switch's MAC (bridge or port MAC) or IP never shows up as a
        client, with its has_client edge gone too; other clients stay."""
        routers = kit.router_entries()
        gw = routers[0].runtime_data.coordinator.data
        gw.clients = [
            *gw.clients,
            {"mac": kit.SW_MAC.upper(), "ip": kit.SW_HOST, "signal": -40, "radio": "x"},
            {"mac": kit.SW_PORT_MAC.replace(":", "-"), "ip": "", "signal": -40, "radio": "x"},
            {"mac": "02:00:00:00:cc:01", "ip": kit.SW_HOST, "signal": -40, "radio": "x"},
        ]
        without = _mesh(copy.deepcopy(routers))
        with_switch = _mesh([*routers, kit.switch_entry()])

        def client_macs(snap):
            return {c["mac"] for c in snap["clients"]} | {
                n["attributes"]["mac"] for n in snap["nodes"] if n["type"] == "client"
            }

        gone = {kit.SW_MAC, kit.SW_PORT_MAC.replace(":", "-"), "02:00:00:00:cc:01"}
        assert gone <= client_macs(without)
        assert not gone & client_macs(with_switch)
        assert {kit.GW_WIFI_CLIENT, kit.AP1_WIFI_CLIENT} <= client_macs(with_switch)
        targets = {e["to"] for e in with_switch["edges"]}
        assert not {f"client:{m}" for m in gone} & targets
        node_ids = {n["id"] for n in with_switch["nodes"]}
        for edge in with_switch["edges"]:
            assert edge["from"] in node_ids and edge["to"] in node_ids
        assert with_switch["meta"]["client_count"] == without["meta"]["client_count"] - 3

    def test_only_a_switch_gives_an_empty_mesh(self):
        snap = _mesh([kit.switch_entry()])
        assert snap["nodes"] == [] and snap["edges"] == []

    def test_gateway_port_names(self):
        hass = kit.fake_hass([*kit.router_entries(), kit.switch_entry()])
        assert topology_mesh.gateway_port_names(hass) == [
            "lan1",
            "lan2",
            "lan3",
            "lan4",
            "wan",
        ]
        assert topology_mesh.gateway_port_names(kit.fake_hass([kit.switch_entry()])) == []

    def test_runtime_attr_pinned(self):
        from custom_components.openwrt_router.const import SWITCH_RUNTIME_ATTR
        from custom_components.openwrt_router.switch_coordinator import RUNTIME_ATTR

        assert SWITCH_RUNTIME_ATTR == RUNTIME_ATTR
