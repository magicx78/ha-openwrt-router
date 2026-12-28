"""Which devices are not on their best router (pure logic, router_choice)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from custom_components.openwrt_router import fleet
from custom_components.openwrt_router.client_stability import NodeSignal
from custom_components.openwrt_router.router_choice import RouterView, router_choice

MAC = "02:00:00:00:00:01"
NET = {"phy0-ap0": ("2.4g", "Home"), "phy1-ap0": ("5g", "Home")}


def view(eid: str, **kw) -> RouterView:
    kw.setdefault("interfaces", NET)
    kw.setdefault("steering", "ok")
    return RouterView(entry_id=eid, name=eid.upper(), host=f"192.0.2.{eid[-1]}", **kw)


def client(signal: int, radio: str = "phy1-ap0", mac: str = MAC) -> dict:
    return {"mac": mac, "signal": signal, "radio": radio}


def heard(node: str, signal: int, connected: bool = False) -> NodeSignal:
    return NodeSignal(node, "#" not in node, connected, signal)


def only(out: dict) -> dict:
    assert len(out["devices"]) == 1
    return out["devices"][0]


def test_a_stronger_router_is_named_with_both_values():
    a = view(
        "r1",
        clients=[client(-80)],
        sticky=frozenset({MAC}),
        heard={MAC: [heard("192.0.2.2#hostapd.phy1-ap0", -60)]},
        hints={"Home": True},
    )
    out = router_choice([a, view("r2")], names={MAC: "Tablet"})
    d = only(out)
    assert (d["kind"], d["router"], d["better_router"]) == ("better", "R1", "R2")
    assert (d["signal_dbm"], d["better_dbm"]) == (-80, -60)
    assert (d["name"], d["id"], d["cause"]) == ("Tablet", "00:01", "device")
    assert out["state"] == "hints" and out["compared"] == 1
    assert MAC not in repr(out)


def test_a_router_without_steering_is_compared_through_the_others():
    a = view("r1", steering="not_available", clients=[client(-80)], weak={MAC})
    b = view("r2", heard={MAC: [heard("hostapd.phy1-ap0", -61)]})
    out = router_choice([a, b])
    d = only(out)
    assert d["better_router"] == "R2"
    assert (d["cause"], d["cause_router"]) == ("no_steering", "R1")
    assert out["gaps"]["no_steering"] == ["R1"]


def test_other_band_other_network_unknown_router_and_short_dips_do_not_count():
    nodes = [
        heard("192.0.2.2#hostapd.phy0-ap0", -40),  # other band
        heard("192.0.2.2#hostapd.phy9-ap0", -40),  # unknown interface
        heard("192.0.2.9#hostapd.phy1-ap0", -40),  # unknown router
        heard("hostapd.phy0-ap0", -40),  # its own router
    ]
    a = view("r1", clients=[client(-80)], sticky={MAC}, weak={MAC}, heard={MAC: nodes})
    d = only(router_choice([a, view("r2")]))
    assert d["kind"] == "weak" and d["compared"] is False
    guest = view("r2", interfaces={"phy1-ap0": ("5g", "Guest")})
    louder = {MAC: [heard("192.0.2.2#hostapd.phy1-ap0", -40)]}
    a = view("r1", clients=[client(-80)], sticky={MAC}, heard=louder)
    assert router_choice([a, guest])["devices"] == []
    a = view("r1", clients=[client(-80)], heard=louder)  # not held yet
    assert router_choice([a, view("r2")])["state"] == "ok"


def test_seven_db_are_not_enough():
    a = view(
        "r1",
        clients=[client(-80)],
        weak={MAC},
        heard={MAC: [heard("192.0.2.2#hostapd.phy1-ap0", -73)]},
    )
    d = only(router_choice([a, view("r2")]))
    assert d["kind"] == "weak" and d["compared"] is True


def test_restless_counts_over_all_routers_and_names_the_double_radio():
    twice = {"phy1-ap0": ("5g", "Home"), "phy2-ap0": ("5g", "Home")}
    a = view("r1", interfaces=twice, sign_ins={MAC: 15}, clients=[client(-75)])
    b = view("r2", sign_ins={MAC: 5}, clients=[client(-73)])
    out = router_choice([a, b])
    d = only(out)
    assert (d["kind"], d["sign_ins_24h"], d["routers"]) == (
        "restless",
        20,
        ["R1", "R2"],
    )
    assert d["router"] == "R2"  # listed twice: the stronger entry
    assert (d["cause"], d["cause_router"]) == ("two_radios", "R1")
    assert out["gaps"]["two_radios"] == ["R1"] and out["total"] == 1
    b = view("r2", sign_ins={MAC: 4}, clients=[client(-73)])
    assert router_choice([a, b])["devices"] == []


def test_networks_without_a_hint_are_named_and_unknown_stays_unknown():
    base = {
        "clients": [client(-80)],
        "sticky": {MAC},
        "heard": {MAC: [heard("192.0.2.2#hostapd.phy1-ap0", -60)]},
    }
    a = view("r1", hints={"Home": False}, **base)
    assert only(router_choice([a, view("r2")]))["cause"] == "no_hint"
    assert only(router_choice([view("r1", **base), view("r2")]))["cause"] == "unknown"


def test_states_without_a_finding():
    assert router_choice([])["state"] == "single"
    assert router_choice([view("r1", clients=[client(-80)])])["state"] == "single"
    assert router_choice([view("r1"), view("r2")])["state"] == "unknown"
    a = view("r1", clients=[client(-80)], weak={MAC})
    assert router_choice([a, view("r2")])["state"] == "weak_only"


def test_no_steering_anywhere_is_its_own_answer():
    gaps = router_choice(
        [view("r1", steering="not_available"), view("r2", steering="not_available")]
    )["gaps"]
    assert gaps["steering_nowhere"] is True and gaps["no_steering"] == []
    # a pending or unread status is not "missing"
    gaps = router_choice([view("r1"), view("r2", steering="pending")])["gaps"]
    assert gaps["steering_nowhere"] is False and gaps["no_steering"] == []


def _coordinator(wifi, *, usteer, heard_map=None, ok=True, **stability):
    ifaces = [
        {"ifname": "phy1-ap0", "ssid": "Home", "band": "5g", "frequency": 5180},
    ]
    data = SimpleNamespace(
        clients=wifi,
        ap_interfaces=ifaces,
        wifi_radios=[],
        dhcp_leases={},
        arp_table={},
        client_stability={"usteer": usteer, **stability},
    )
    return SimpleNamespace(
        data=data, last_update_success=ok, usteer_heard=heard_map or {}
    )


def test_fleet_collects_the_routers_and_leaves_out_a_failed_one():
    a = _coordinator(
        [client(-80)],
        usteer="not_available",
        weak=[{"mac": MAC}],
        clients={MAC: {"associations_24h": 3, "reconnects_24h": 1}},
    )
    b = _coordinator([], usteer="ok", heard_map={MAC: [heard("hostapd.phy1-ap0", -60)]})
    c = _coordinator([client(-30)], usteer="ok", ok=False)
    entries = {
        "a": SimpleNamespace(data={"host": "192.0.2.1"}),
        "b": SimpleNamespace(data={"host": "192.0.2.2"}),
        "c": SimpleNamespace(data={"host": "192.0.2.3"}),
    }
    hass = SimpleNamespace(
        data={},
        config_entries=SimpleNamespace(
            async_get_entry=entries.get, async_loaded_entries=lambda _d: []
        ),
    )
    sources = [("a", "Flur", a), ("b", "Büro", b), ("c", "Keller", c)]
    with patch.object(fleet, "_plan_sources", return_value=sources):
        out = fleet.router_choice_output(hass)
    d = only(out)
    assert out["routers"] == 2
    assert (d["router"], d["better_router"], d["better_dbm"]) == ("Flur", "Büro", -60)
    assert d["sign_ins_24h"] == 3 and d["cause"] == "no_steering"


def test_80211v_is_bss_transition_and_not_the_unknown_ieee80211v():
    from custom_components.openwrt_router.api import _roaming_settings

    assert _roaming_settings({"bss_transition": "1"})["v"] is True
    assert _roaming_settings({"ieee80211v": "1"})["v"] is False
