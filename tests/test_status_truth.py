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


def _fleet(
    *, gw_online: bool, gw_ping, ap_ping, ap_checked: bool = True, ap_online=True
):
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


def test_single_router_uses_the_test_home_assistant_ran_itself(monkeypatch) -> None:
    """One router only: after its failed poll Home Assistant tests by itself."""
    from custom_components.openwrt_router import internet_log_engine as engine_mod
    from custom_components.openwrt_router import topology_mesh

    gw = _router(
        GW_MAC,
        "gw",
        wan_status=_wan_up(),
        dhcp_pools=[LAN_POOL],
        network_interfaces=[_lan_iface(GW_IP)],
    )
    gw.ping_ms, gw.ping_checked = 14.0, True

    def attrs(current):
        engine = type("E", (), {"current_test": lambda self, now: current})()
        monkeypatch.setattr(engine_mod, "async_get_internet_log", lambda hass: engine)
        snap = build_mesh_snapshot(
            _fake_hass([_fake_entry("e1", GW_IP, gw, online=False)])
        )
        return _router_node(snap, GW_MAC)["attributes"]

    answered = attrs(19.0)
    assert (answered["ping_ms"], answered["ping_source"]) == (19.0, "home_assistant")
    silent = attrs(None)
    assert (silent["ping_ms"], silent["ping_source"]) == (None, "home_assistant")
    old = attrs(engine_mod.NO_TEST)
    assert old["ping_stale"] is True and "ping_source" not in old
    assert topology_mesh._NO_CURRENT_PING is not None


def test_four_routers_the_snapshot_asks_no_router(monkeypatch) -> None:
    """The display reads what the polls stored: no router call, no test of its own."""
    from unittest.mock import MagicMock

    from custom_components.openwrt_router import api as api_mod

    probe = MagicMock(side_effect=AssertionError("the snapshot must not test"))
    monkeypatch.setattr(api_mod, "async_help_internet", probe)
    gw = _router(
        GW_MAC,
        "gw",
        wan_status=_wan_up(),
        dhcp_pools=[LAN_POOL],
        network_interfaces=[_lan_iface(GW_IP)],
    )
    gw.ping_ms, gw.ping_checked = 14.0, True
    entries = [_fake_entry("e1", GW_IP, gw, online=False)]
    apis = []
    for n in (2, 3, 4):
        ap = _router(f"02:00:00:00:00:0{n}", f"ap{n}", wan_status=NO_WAN)
        ap.ping_ms, ap.ping_checked = 20.0 + n, True
        entries.append(_fake_entry(f"e{n}", f"192.0.2.{n}", ap, online=n != 3))
    for entry in entries:
        entry.runtime_data.coordinator.api = MagicMock()
        apis.append(entry.runtime_data.coordinator.api)

    for _ in range(3):  # the panel reloads: still nothing
        snap = build_mesh_snapshot(_fake_hass(entries))
    assert [api.mock_calls for api in apis] == [[], [], [], []]
    probe.assert_not_called()
    attrs = _router_node(snap, GW_MAC)["attributes"]
    # the fastest current answer of the two routers that did answer
    assert (attrs["ping_ms"], attrs["ping_source"]) == (22.0, "fleet")
    states = {
        n["id"]: n["attributes"]["node_status"]
        for n in snap["nodes"]
        if n.get("type") == "router"
    }
    assert sorted(states.values()) == ["offline", "offline", "online", "online"]
