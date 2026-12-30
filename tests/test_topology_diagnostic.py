"""Tests for topology_diagnostic.py — HA-side topology snapshot builder."""
from __future__ import annotations

import pytest

from custom_components.openwrt_router.coordinator import OpenWrtCoordinatorData
from custom_components.openwrt_router.topology_diagnostic import (
    build_topology_snapshot,
    get_topology_status,
)


def _make_data(
    router_info: dict | None = None,
    wan_status: dict | None = None,
    clients: list | None = None,
    ap_interfaces: list | None = None,
    network_interfaces: list | None = None,
) -> OpenWrtCoordinatorData:
    """Create minimal OpenWrtCoordinatorData for topology tests."""
    data = OpenWrtCoordinatorData()
    data.router_info = router_info or {}
    data.wan_status = wan_status or {}
    data.clients = clients or []
    data.ap_interfaces = ap_interfaces or []
    data.network_interfaces = network_interfaces or []
    return data


# =====================================================================
# Fix 5: Router-ID hostname fallback when MAC is absent
# =====================================================================

class TestRouterIdFallback:
    """Fix 5: Router-ID uses hostname fallback when MAC is missing."""

    def test_mac_used_when_present(self):
        """Standard case: MAC available → use MAC as router node ID."""
        data = _make_data(router_info={
            "mac": "AA:BB:CC:DD:EE:FF",
            "hostname": "my-router",
        })
        snapshot = build_topology_snapshot(data)
        router_node = next(n for n in snapshot["nodes"] if n["type"] == "router")
        assert router_node["id"] == "AA:BB:CC:DD:EE:FF"

    def test_hostname_used_when_mac_absent(self):
        """Fix 5: No MAC field → fall back to hostname."""
        data = _make_data(router_info={
            "hostname": "Beispiel-gateway",
        })
        snapshot = build_topology_snapshot(data)
        router_node = next(n for n in snapshot["nodes"] if n["type"] == "router")
        assert router_node["id"] == "Beispiel-gateway"

    def test_hostname_used_when_mac_empty_string(self):
        """Fix 5: Empty MAC string → fall back to hostname, not empty string."""
        data = _make_data(router_info={
            "mac": "",
            "hostname": "Beispiel-gateway",
        })
        snapshot = build_topology_snapshot(data)
        router_node = next(n for n in snapshot["nodes"] if n["type"] == "router")
        assert router_node["id"] == "Beispiel-gateway"
        # Must not be empty string — that would break all edges
        assert router_node["id"] != ""

    def test_router_literal_used_when_both_absent(self):
        """Fix 5: Neither MAC nor hostname → fall back to 'router' literal."""
        data = _make_data(router_info={})
        snapshot = build_topology_snapshot(data)
        router_node = next(n for n in snapshot["nodes"] if n["type"] == "router")
        assert router_node["id"] == "router"

    def test_edges_use_correct_router_id(self):
        """Fix 5: AP-interface edges must reference the correct router_id."""
        data = _make_data(
            router_info={"hostname": "my-ap"},
            ap_interfaces=[
                {"ifname": "phy0-ap0", "ssid": "TestNet", "band": "2.4g",
                 "mode": "Master", "channel": 6},
            ],
        )
        snapshot = build_topology_snapshot(data)
        router_node = next(n for n in snapshot["nodes"] if n["type"] == "router")
        router_id = router_node["id"]
        assert router_id == "my-ap"

        # Every edge that leads to the router must use the correct ID
        router_edges = [e for e in snapshot["edges"] if e.get("to") == router_id
                        or e.get("from") == router_id]
        assert len(router_edges) > 0, "At least one edge should connect to router"
        for edge in router_edges:
            assert edge.get("from") == router_id or edge.get("to") == router_id


# =====================================================================
# Snapshot schema sanity
# =====================================================================

class TestRouterRoleAndHostIp:
    """Tests for the new role and host_ip parameters."""

    def test_default_role_is_unknown(self):
        """Default role is 'unknown' when not specified."""
        data = _make_data(router_info={"hostname": "test"})
        snapshot = build_topology_snapshot(data)
        router_node = next(n for n in snapshot["nodes"] if n["type"] == "router")
        assert router_node["role"] == "unknown"

    def test_explicit_gateway_role(self):
        """Explicit role='gateway' is set on the router node."""
        data = _make_data(router_info={"hostname": "gw"})
        snapshot = build_topology_snapshot(data, role="gateway", host_ip="10.10.10.1")
        router_node = next(n for n in snapshot["nodes"] if n["type"] == "router")
        assert router_node["role"] == "gateway"
        assert router_node["attributes"]["host_ip"] == "10.10.10.1"

    def test_explicit_ap_role(self):
        """Explicit role='ap' is set on the router node."""
        data = _make_data(router_info={"hostname": "ap2"})
        snapshot = build_topology_snapshot(data, role="ap", host_ip="10.10.10.2")
        router_node = next(n for n in snapshot["nodes"] if n["type"] == "router")
        assert router_node["role"] == "ap"

    def test_host_ip_used_as_fallback_ip(self):
        """host_ip used as node IP when WAN ipv4 is absent."""
        data = _make_data(router_info={"hostname": "ap2"}, wan_status={})
        snapshot = build_topology_snapshot(data, host_ip="10.10.10.2")
        router_node = next(n for n in snapshot["nodes"] if n["type"] == "router")
        assert router_node["ip"] == "10.10.10.2"

    def test_wan_attributes_present(self):
        """Router node includes wan_proto and wan_connected in attributes."""
        data = _make_data(
            router_info={"hostname": "gw"},
            wan_status={"proto": "dhcp", "ipv4": "185.1.1.1"},
        )
        data.wan_connected = True
        snapshot = build_topology_snapshot(data, role="gateway")
        router_node = next(n for n in snapshot["nodes"] if n["type"] == "router")
        assert router_node["attributes"]["wan_proto"] == "dhcp"
        assert router_node["attributes"]["wan_connected"] is True


class TestSnapshotSchema:
    """Validate the top-level snapshot structure."""

    def test_schema_version_present(self):
        data = _make_data()
        snapshot = build_topology_snapshot(data)
        assert snapshot["meta"]["schema_version"] == "1.0"

    def test_source_present(self):
        data = _make_data()
        snapshot = build_topology_snapshot(data)
        assert snapshot["meta"]["source"] == "ha-openwrt.coordinator"

    def test_nodes_edges_interfaces_clients_keys_present(self):
        data = _make_data()
        snapshot = build_topology_snapshot(data)
        assert "nodes" in snapshot
        assert "edges" in snapshot
        assert "interfaces" in snapshot
        assert "clients" in snapshot

    def test_always_has_one_router_node(self):
        data = _make_data(router_info={"hostname": "test-router"})
        snapshot = build_topology_snapshot(data)
        router_nodes = [n for n in snapshot["nodes"] if n["type"] == "router"]
        assert len(router_nodes) == 1

    def test_no_empty_router_id(self):
        """Router node ID must never be an empty string."""
        data = _make_data(router_info={"mac": "", "hostname": ""})
        snapshot = build_topology_snapshot(data)
        router_node = next(n for n in snapshot["nodes"] if n["type"] == "router")
        assert router_node["id"]  # truthy — not empty string


# =====================================================================
# AP interface nodes
# =====================================================================

class TestAPInterfaceNodes:
    def test_ap_interface_creates_node(self):
        data = _make_data(
            router_info={"hostname": "test-router"},
            ap_interfaces=[
                {"ifname": "phy0-ap0", "ssid": "HomeNet", "band": "2.4g",
                 "mode": "Master", "channel": 6},
            ],
        )
        snapshot = build_topology_snapshot(data)
        iface_nodes = [n for n in snapshot["nodes"] if n["type"] != "router" and n["type"] != "client"]
        assert any("phy0-ap0" in n.get("id", "") or n.get("label") == "phy0-ap0"
                   for n in snapshot["nodes"])

    def test_client_creates_node(self):
        from custom_components.openwrt_router.const import (
            CLIENT_KEY_MAC, CLIENT_KEY_IP, CLIENT_KEY_SIGNAL, CLIENT_KEY_RADIO,
        )
        data = _make_data(
            router_info={"hostname": "test-router"},
            clients=[
                {
                    CLIENT_KEY_MAC: "11:22:33:44:55:66",
                    CLIENT_KEY_IP: "192.168.1.50",
                    CLIENT_KEY_SIGNAL: -60,
                    CLIENT_KEY_RADIO: "phy0-ap0",
                },
            ],
        )
        snapshot = build_topology_snapshot(data)
        client_nodes = [n for n in snapshot["nodes"] if n.get("type") == "client"]
        assert len(client_nodes) == 1
        # Client node id is "client:{mac_lowercase}"
        assert client_nodes[0]["id"] == "client:11:22:33:44:55:66"


# =====================================================================
# Server-side client enrichment must survive into the panel payload
# =====================================================================


class TestClientEnrichmentReachesPanel:
    """api._enrich_client_metadata sets vendor/connection_type/confidence/…

    The panel reads those from the client node's ``attributes``. While the
    whitelist here dropped them, the frontend silently fell back to its own
    OUI table and the server-side lookup was dead code.
    """

    def _snapshot_client_attrs(self, extra: dict) -> dict:
        data = _make_data(
            router_info={"hostname": "test-router"},
            clients=[
                {
                    "mac": "11:22:33:44:55:66",
                    "ip": "192.168.1.50",
                    "signal": -60,
                    "radio": "phy0-ap0",
                    **extra,
                }
            ],
        )
        snapshot = build_topology_snapshot(data)
        nodes = [n for n in snapshot["nodes"] if n.get("type") == "client"]
        assert len(nodes) == 1
        return nodes[0]["attributes"]

    def test_enriched_fields_are_forwarded(self):
        attrs = self._snapshot_client_attrs(
            {
                "vendor": "Cudy",
                "connection_type": "wireless",
                "confidence": "high",
                "source": "hostapd",
                "web_url": "http://192.168.1.50",
                "last_seen": "2026-09-09T10:00:00+00:00",
            }
        )
        assert attrs["vendor"] == "Cudy"
        assert attrs["connection_type"] == "wireless"
        assert attrs["confidence"] == "high"
        assert attrs["source"] == "hostapd"
        assert attrs["web_url"] == "http://192.168.1.50"
        assert attrs["last_seen"] == "2026-09-09T10:00:00+00:00"

    def test_missing_enrichment_stays_none(self):
        attrs = self._snapshot_client_attrs({})
        for key in (
            "vendor",
            "connection_type",
            "confidence",
            "source",
            "web_url",
            "last_seen",
        ):
            assert attrs[key] is None


# =====================================================================
# Kernel names "wl0-ap0" (some OpenWrt 25.12 routers) are Wi-Fi like "phy0-ap0"
# =====================================================================

class TestWlInterfaceNames:
    """The panel counted these clients as cabled: type unknown, no band."""

    @staticmethod
    def _client(snapshot, mac):
        return next(n for n in snapshot["nodes"] if n["id"] == f"client:{mac}")

    def test_type_is_wifi_and_band_comes_from_the_ap_interface(self):
        data = _make_data(
            router_info={"hostname": "ap"},
            clients=[{"mac": "02:00:00:00:00:01", "radio": "wl1-ap0"}],
            ap_interfaces=[{"ifname": "wl1-ap0", "ssid": "Test", "band": "5g"}],
        )
        snapshot = build_topology_snapshot(data)
        assert snapshot["interfaces"][0]["interface_type"] == "wifi"
        client = self._client(snapshot, "02:00:00:00:00:01")
        assert client["attributes"]["band"] == "5g"

    def test_band_comes_from_the_radio_with_the_same_number(self):
        data = _make_data(
            router_info={"hostname": "ap"},
            clients=[{"mac": "02:00:00:00:00:01", "radio": "wl0-ap1"}],
        )
        data.wifi_radios = [{"name": "radio0", "ifname": "", "band": "2.4g"}]
        client = self._client(build_topology_snapshot(data), "02:00:00:00:00:01")
        assert client["attributes"]["band"] == "2.4g"

    def test_unknown_band_stays_empty(self):
        data = _make_data(
            router_info={"hostname": "ap"},
            clients=[{"mac": "02:00:00:00:00:01", "radio": "wl0-ap0"}],
            ap_interfaces=[{"ifname": "wl0-ap0", "band": "unknown"}],
        )
        client = self._client(build_topology_snapshot(data), "02:00:00:00:00:01")
        assert client["attributes"]["band"] == ""


class TestInterfaceSwitchedOff:
    """A network that is off in the config is not an active interface."""

    @staticmethod
    def _status(**extra) -> tuple[dict, dict]:
        ap = {"ifname": "guest_5g", "ssid": "Beispiel-Gast", "band": "5g", **extra}
        snapshot = build_topology_snapshot(_make_data(ap_interfaces=[ap]))
        return snapshot["interfaces"][0], get_topology_status(snapshot)

    def test_disabled_counts_as_inactive(self):
        """Radio or network off: no counters, but not active either."""
        iface, status = self._status(enabled=False)
        assert (iface["status"], iface["warning"]) == ("inactive", "disabled")
        assert (status["active_interfaces"], status["inactive_interfaces"]) == (0, 1)

    @pytest.mark.parametrize("extra", [{"enabled": True}, {}])
    def test_enabled_or_unknown_stays_active(self, extra):
        """iwinfo entries carry no ``enabled``: they are on air."""
        iface, status = self._status(**extra)
        assert (iface["status"], iface["warning"]) == ("active", None)
        assert status["active_interfaces"] == 1
