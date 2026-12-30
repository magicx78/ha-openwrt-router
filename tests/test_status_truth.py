"""What the panel may claim after a failed poll of the main router (case A).

The internet test (``ping_ms``) is measured by Home Assistant in every
router's poll. When the main router's poll fails, its stored value is old:
the snapshot must not pass it on as current. A value from the current poll
of another router is a real measurement and stays visible.
"""

from __future__ import annotations

from tests.test_topology_roles import (
    AP_IP,
    AP_MAC,
    GW_IP,
    GW_MAC,
    LAN_POOL,
    NO_WAN,
    _fake_entry,
    _fake_hass,
    _lan_iface,
    _router,
    _router_node,
    _wan_up,
)

from custom_components.openwrt_router.topology_mesh import build_mesh_snapshot


def _fleet(*, gw_online: bool, gw_ping, ap_ping, ap_checked: bool = True, ap_online=True):
    gw = _router(
        GW_MAC,
        "gw",
        wan_status=_wan_up(),
        dhcp_pools=[LAN_POOL],
        network_interfaces=[_lan_iface(GW_IP)],
        dhcp_leases={AP_MAC.upper(): {"ip": AP_IP, "hostname": "ap"}},
    )
    gw.ping_ms, gw.ping_checked = gw_ping, True
    ap = _router(AP_MAC, "ap", wan_status=NO_WAN)
    ap.ping_ms, ap.ping_checked = ap_ping, ap_checked
    snap = build_mesh_snapshot(
        _fake_hass(
            [
                _fake_entry("e1", GW_IP, gw, online=gw_online),
                _fake_entry("e2", AP_IP, ap, online=ap_online),
            ]
        )
    )
    return _router_node(snap, GW_MAC)["attributes"]


def test_reachable_gateway_keeps_its_own_measurement() -> None:
    attrs = _fleet(gw_online=True, gw_ping=14.0, ap_ping=30.0)
    assert attrs["node_status"] == "online"
    assert attrs["ping_ms"] == 14.0
    assert "ping_source" not in attrs
    assert "ping_stale" not in attrs


def test_failed_poll_takes_the_current_answer_of_another_router() -> None:
    attrs = _fleet(gw_online=False, gw_ping=14.0, ap_ping=30.0)
    assert attrs["node_status"] == "offline"
    assert attrs["ping_ms"] == 30.0
    assert attrs["ping_source"] == "fleet"
    assert "ping_stale" not in attrs


def test_failed_poll_and_no_answer_anywhere_is_a_measurement_too() -> None:
    attrs = _fleet(gw_online=False, gw_ping=14.0, ap_ping=None)
    assert attrs["ping_ms"] is None
    assert attrs["ping_source"] == "fleet"


def test_failed_poll_without_any_current_test_marks_the_old_value() -> None:
    # the other router has not tested yet (first poll) ...
    attrs = _fleet(gw_online=False, gw_ping=14.0, ap_ping=None, ap_checked=False)
    assert attrs["ping_ms"] == 14.0
    assert attrs["ping_stale"] is True
    assert "ping_source" not in attrs
    # ... or does not answer either
    attrs = _fleet(gw_online=False, gw_ping=14.0, ap_ping=30.0, ap_online=False)
    assert attrs["ping_stale"] is True
    assert "ping_source" not in attrs
