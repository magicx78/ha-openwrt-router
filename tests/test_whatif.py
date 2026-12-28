"""What stops working without one router (whatif_model, whatif_views).

First the rules on small invented fleets, then the collector on the simulated
fleet of ``mesh_switch_kit``. No router is called anywhere.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import mesh_switch_kit as kit
import pytest
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.helpers.http import KEY_HASS

from custom_components.openwrt_router import whatif_views as wv
from custom_components.openwrt_router.client_stability import NodeSignal
from custom_components.openwrt_router.topology_panel import (
    _PANEL_ACCESS_KEY,
    _api_views,
)
from custom_components.openwrt_router.whatif_model import (
    Device,
    Router,
    best_order,
    routers_behind,
    what_if,
)

HOME = {"phy1-ap0": ("5g", "Home")}
PHONE = "02:00:00:00:cc:01"
NAS = "02:00:00:00:cc:02"


def router(rid: str, **kw: Any) -> Router:
    kw.setdefault("interfaces", HOME)
    kw.setdefault("macs", frozenset({f"02:00:00:00:00:{rid}"}))
    kw.setdefault("host", f"192.0.2.{int(rid)}")
    return Router(id=rid, name=f"R{rid}", **kw)


def mac(rid: str) -> str:
    return f"02:00:00:00:00:{rid}"


def link(a: str, b: str, method: str = "lldp", **kw: Any) -> dict[str, Any]:
    attrs = {"detection_method": method, **kw.pop("attributes", {})}
    kw.setdefault("relationship", "lan_uplink")
    return {"id": f"{a}-{b}", "from": a, "to": b, "attributes": attrs, **kw}


def net(*edges: dict[str, Any], nodes: str = "01 02 03 04 05") -> dict[str, Any]:
    return {
        "nodes": [
            {"id": n, "type": "switch" if n.startswith("sw") else "router"}
            for n in nodes.split()
        ],
        "edges": list(edges),
    }


def ask(routers, snapshot, clients=(), top="02", **kw) -> dict[str, Any]:
    answer = what_if(routers, snapshot, clients, **kw)
    return next(r for r in answer["routers"] if r["id"] == top)


def fates(out: dict[str, Any]) -> dict[str, tuple[str, bool]]:
    return {r["id"]: (r["fate"], r["sure"]) for r in out["routers"]}


def phone(at: str, network: str | None = "Home") -> Device:
    return Device(PHONE, at, wifi=True, network=network)


MAIN = router("01", main=True, dhcp=True)


# --- routers behind it ------------------------------------------------------------


def test_a_measured_chain_is_sure_and_the_rest_stays():
    out = ask(
        [MAIN, router("02"), router("03"), router("04")],
        net(link("01", "02"), link("02", "03"), link("01", "04")),
    )
    assert fates(out) == {"03": ("cut", True)}
    assert out["internet"] == "stays" and out["unsure"] == []


def test_a_derived_link_is_only_likely():
    out = ask(
        [MAIN, router("02"), router("03")],
        net(link("01", "02"), link("02", "03", "dhcp_ip")),
    )
    assert fates(out) == {"03": ("cut", False)}


def test_everything_below_is_found_through_a_switch():
    out = ask(
        [MAIN, router("02"), router("03"), router("04")],
        net(
            link("01", "02"),
            link("02", "sw1", "manual"),
            link("sw1", "03", "switch_fdb"),
            link("03", "04"),
            nodes="01 02 sw1 03 04",
        ),
    )
    assert fates(out) == {"03": ("cut", True), "04": ("cut", True)}


def test_the_port_table_beats_a_guess():
    guess = link("01", "03", "subnet_fallback", relationship="mesh_member")
    guess["inferred"] = True
    snapshot = net(link("01", "02"), guess)
    behind = router("02", fdb={mac("01"): "wan", mac("03"): "lan1"})
    assert fates(ask([MAIN, behind, router("03")], snapshot)) == {"03": ("cut", True)}
    beside = router("02", fdb={mac("01"): "wan", mac("03"): "wan"})
    out = ask([MAIN, beside, router("03")], snapshot)
    assert out["routers"] == [] and out["unsure"] == []
    blind = ask([MAIN, router("02"), router("03")], snapshot)
    assert blind["routers"] == [] and blind["unsure"] == ["R03"]


def test_a_chain_that_looks_like_a_switch_is_told_by_the_port_tables():
    """Found with simulated routers: two access points on one port of the main
    router look like neighbours at a switch, but one hangs behind the other."""
    switch = [
        link(a, b, "fdb", inferred=True)
        for a, b in (("01", "sw"), ("sw", "02"), ("sw", "03"))
    ]
    fleet = [
        router("01", main=True, fdb={mac("02"): "lan1", mac("03"): "lan1"}),
        router("02", fdb={mac("01"): "lan1", mac("03"): "lan2", NAS: "lan2"}),
        router("03", fdb={mac("01"): "lan1", mac("02"): "lan1", NAS: "lan2"}),
    ]
    snapshot = net(*switch, nodes="01 sw 02 03")
    main = ask(fleet, snapshot, top="01")
    assert fates(main) == {"02": ("cut", True), "03": ("cut", True)}
    assert [r["via"] for r in main["routers"]] == [None, "R02"]
    assert fates(ask(fleet, snapshot)) == {"03": ("cut", True)}
    # the device belongs to the router at the end, not to the one in between
    assert [d["fate"] for d in ask(fleet, snapshot, top="03")["devices"]] == ["lost"]
    # and that router is restarted first, whatever the links suggest
    assert best_order(what_if(fleet, snapshot, []), ["02", "03", "01"]) == [
        "03",
        "02",
        "01",
    ]
    # the updates of all routers use the same count
    assert routers_behind(fleet, snapshot) == {"01": 2, "02": 1, "03": 0}


def test_a_link_of_unknown_direction_is_named_as_unsure():
    open_link = link("02", "03", attributes={"direction_known": False})
    out = ask(
        [MAIN, router("02"), router("03")],
        net(link("01", "02"), link("01", "03", "dhcp_ip"), open_link),
    )
    assert out["unsure"] == ["R03"] and out["routers"] == []


def test_a_mesh_link_is_never_sure_and_another_peer_is_another_way():
    mesh = link("02", "03", "wifi_client_mac", relationship="wifi_uplink")
    snapshot = net(link("01", "02"), mesh, link("03", "05"), link("01", "04"))
    alone = router("03", peers=frozenset({mac("02")}))
    rest = [MAIN, router("02"), router("04"), router("05")]
    out = ask([*rest, alone], snapshot)
    assert fates(out) == {"03": ("cut", False), "05": ("cut", False)}
    two = router("03", peers=frozenset({mac("02"), mac("04")}))
    out = ask([*rest, two], snapshot, [phone("05")])
    assert fates(out) == {"03": ("moves", False), "05": ("moves", False)}
    assert [r["via"] for r in out["routers"]] == ["R04", "R03"]
    assert out["devices"] == []
    # the other peer does not answer: no way to count on
    rest[2] = router("04", online=False)
    assert fates(ask([*rest, two], snapshot))["03"] == ("cut", False)


def test_the_main_router_takes_the_internet_and_every_router_with_it():
    peers = frozenset({mac("03")})
    out = ask(
        [MAIN, router("02", peers=peers), router("03")],
        net(link("01", "02", "dhcp_ip"), link("01", "03")),
        top="01",
    )
    # a mesh between the two does not bring the internet back
    assert fates(out) == {"02": ("cut", True), "03": ("cut", True)}
    assert (out["internet"], out["dhcp"]) == ("gone", True)


def test_without_or_with_two_main_routers_the_internet_is_not_guessed():
    assert ask([router("01"), router("02")], net(link("01", "02")))["internet"] == (
        "unknown"
    )
    second = router("02", main=True)
    out = ask([MAIN, second, router("03")], net(link("01", "03")), top="01")
    assert out["internet"] == "part" and fates(out) == {"03": ("cut", True)}


def test_a_router_that_does_not_answer_makes_nothing_sure():
    out = ask(
        [MAIN, router("02", online=False), router("03")],
        net(link("01", "02"), link("02", "03")),
        [phone("02", "Only here")],
    )
    assert fates(out) == {"03": ("cut", False)}
    assert out["online"] is False and out["devices"][0]["sure"] is False


def test_a_loop_in_the_links_ends():
    out = ask(
        [MAIN, router("02"), router("03")], net(link("02", "03"), link("03", "02"))
    )
    assert "03" in fates(out)


# --- devices ----------------------------------------------------------------------

STAR = net(link("01", "02"), link("01", "03"))


def seen(signal: int, node: str = "192.0.2.3#hostapd.phy1-ap0") -> dict[str, Any]:
    return {PHONE.upper(): [NodeSignal(node, "#" not in node, False, signal)]}


def device(routers, clients, **kw) -> dict[str, Any]:
    (row,) = ask(routers, STAR, clients, **kw)["devices"]
    return row


def test_a_network_that_nobody_else_sends_is_surely_lost():
    lonely = router("02", interfaces={"phy1-ap0": ("5g", "Shed")})
    row = device([MAIN, lonely, router("03")], [phone("02", "Shed")])
    assert (row["fate"], row["sure"]) == ("lost", True)
    out = ask([MAIN, lonely, router("03")], STAR)
    assert out["only_here"] == ["Shed"]
    # a router without data could send it too
    row = device([MAIN, lonely], [phone("02", "Shed")], complete=False)
    assert (row["fate"], row["sure"]) == ("lost", False)


def test_another_router_that_hears_it_is_a_likely_move():
    row = device([MAIN, router("02", heard=seen(-60)), router("03")], [phone("02")])
    assert (row["fate"], row["to"], row["dbm"]) == ("moves", "R03", -60)
    assert row["sure"] is False
    # the other router's own list counts as well
    row = device(
        [MAIN, router("02"), router("03", heard=seen(-61, "hostapd.phy1-ap0"))],
        [phone("02")],
    )
    assert (row["to"], row["dbm"]) == ("R03", -61)


@pytest.mark.parametrize("signal", [-81, None])
def test_too_weak_or_unmeasured_stays_a_maybe(signal):
    row = device([MAIN, router("02", heard=seen(signal)), router("03")], [phone("02")])
    assert (row["fate"], row["to"]) == ("maybe", None)


def test_a_sign_in_of_the_last_day_is_evidence():
    before = router("03", sign_ins={PHONE.upper(): 2})
    row = device([MAIN, router("02"), before], [phone("02")])
    assert (row["fate"], row["to"], row["why"]) == ("moves", "R03", "before")
    # but not at a router that is off
    gone = router("03", sign_ins={PHONE.upper(): 2}, online=False)
    assert device([MAIN, router("02"), gone], [phone("02")])["fate"] == "maybe"


def test_a_router_that_is_cut_off_too_is_no_way_out():
    chain = net(link("01", "02"), link("02", "03"))
    main = router("01", main=True, interfaces={})
    out = ask([main, router("02", heard=seen(-50)), router("03")], chain, [phone("02")])
    assert out["devices"][0]["fate"] == "lost"


def test_devices_of_a_cut_router_are_cut_not_lost():
    chain = net(link("01", "02"), link("02", "03"))
    out = ask([MAIN, router("02"), router("03")], chain, [phone("03")])
    assert [(d["fate"], d["sure"], d["here"]) for d in out["devices"]] == [
        ("cut", True, False)
    ]
    assert out["routers"][0]["devices"] == 1 and out["counts"]["cut"] == 1


def test_an_unknown_network_is_never_a_sure_loss():
    row = device([MAIN, router("02"), router("03")], [phone("02", None)])
    assert (row["fate"], row["sure"]) == ("maybe", False)


def test_cable_devices_belong_to_the_lowest_router_that_sees_them():
    main = router("01", main=True, fdb={mac("02"): "lan1", NAS: "lan1"})
    ap = router("02", fdb={mac("01"): "wan", NAS: "lan2", PHONE: "wan"})
    routers = [main, ap, router("03")]
    (row,) = ask(routers, STAR)["devices"]
    assert (row["fate"], row["sure"], row["wifi"]) == ("lost", True, False)
    # it goes with the main router as well, but only as a part of that one
    out = ask(routers, STAR, top="01")
    assert [(d["id"], d["fate"]) for d in out["devices"]] == [("CC:02", "cut")]


def test_what_is_no_device_is_not_listed():
    fdb = {mac("01"): "wan", mac("03"): "lan1", "01:00:5e:00:00:01": "lan1"}
    ap = router("02", fdb={**fdb, NAS: "lan2", PHONE: "lan1"})
    out = ask([MAIN, ap, router("03")], STAR, [phone("03")], skip={NAS})
    # the phone once, at its Wi-Fi; no router, no multicast, not the switch
    assert [(d["id"], d["wifi"], d["fate"]) for d in out["devices"]] == [
        ("CC:01", True, "cut")
    ]


def test_ports_of_a_router_are_known_or_named_as_unknown():
    assert ask([MAIN, router("02")], STAR)["cable_known"] is False
    lost = router("02", fdb={NAS: "lan1"})  # which port leads up?
    out = ask([MAIN, lost], STAR)
    assert out["cable_known"] is False and out["devices"] == []
    # with a wireless way up every port leads away
    air = net(link("01", "02", "wifi_client_mac", relationship="wifi_uplink"))
    out = ask([MAIN, lost], air)
    assert out["cable_known"] is True and out["devices"][0]["fate"] == "lost"


def test_a_switch_on_the_main_router_keeps_its_devices_together():
    main = router("01", main=True, fdb={NAS: "lan1", PHONE: "lan2", mac("02"): "lan2"})
    out = ask([main, router("02")], STAR, top="01")
    assert {d["id"]: d["fate"] for d in out["devices"]} == {
        "CC:02": "lost",
        "CC:01": "cut",
    }


# --- Home Assistant ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("top", "place", "expected"),
    [("02", "02", "lost"), ("02", "03", "stays"), ("01", "02", "maybe")],
)
def test_home_assistant_goes_with_its_router(top, place, expected):
    rows = {mac("01"): "wan", NAS: "lan1"}
    routers = [MAIN, *(router(r, fdb=rows if r == place else {}) for r in ("02", "03"))]
    assert ask(routers, STAR, top=top, ha_mac=NAS)["ha"] == expected
    assert ask(routers, STAR, top="02", ha_mac=NAS)["ha_sure"] is (place == "02")


def test_an_unknown_place_of_home_assistant_is_said():
    assert ask([MAIN, router("02")], STAR, ha_mac=NAS)["ha"] == "unknown"
    assert ask([MAIN, router("02")], STAR)["ha"] == "unknown"


# --- the collector and the route on the simulated fleet ---------------------------


def fleet(ha_ip: str = "192.0.2.50", entries: list[Any] | None = None) -> dict:
    hass = kit.fake_hass(entries or kit.router_entries())
    return wv.what_if_output(hass, {ha_ip})


def by_name(out: dict[str, Any], name: str) -> dict[str, Any]:
    return next(r for r in out["routers"] if r["name"] == name)


def test_the_simulated_fleet():
    out = fleet()
    main, ap = by_name(out, "gw"), by_name(out, "ap1")
    assert main["internet"] == "gone" and len(main["routers"]) == 3
    assert main["ha"] == "lost"  # its address belongs to the device on lan3
    assert {d["name"] for d in main["devices"]} == {
        "nas",
        "phone",
        "tablet",
        "TL-SG3424",  # without its own entry the switch is a device like any other
    }
    assert [d["name"] for d in ap["devices"]] == ["tablet"]
    assert ap["ha"] == "stays" and ap["routers"] == []
    assert out["order"][-1] == main["id"] and out["order_known"] is True


def test_no_full_mac_and_no_address_of_a_device_leaves_the_server():
    text = json.dumps(fleet())
    for secret in (kit.WIRED_CLIENT, kit.GW_WIFI_CLIENT, kit.AP1_WIFI_CLIENT):
        assert secret not in text.lower()
    assert "192.0.2." not in text


def test_the_switch_is_no_device_and_a_router_without_data_is_named():
    entries = [*kit.router_entries(), kit.switch_entry()]
    entries.append(
        SimpleNamespace(
            entry_id="x", title="Attic", data={}, options={}, runtime_data=None
        )
    )
    out = fleet(entries=entries)
    assert out["missing"] == ["Attic"]
    assert "TL-SG3424" not in json.dumps(out)


async def test_the_route_reads_only_and_keeps_the_panel_rights():
    view = next(v for v in _api_views() if isinstance(v, wv.OpenWrtWhatIfView))
    hass = kit.fake_hass(kit.router_entries())
    hass.data = {_PANEL_ACCESS_KEY: {}}

    def request(admin: bool) -> Any:
        found = MagicMock()
        found.app = {KEY_HASS: hass}
        found.get = {KEY_HASS_USER: SimpleNamespace(is_admin=admin)}.get
        return found

    adapters = [{"enabled": True, "ipv4": [{"address": "192.0.2.50"}]}]
    with patch.object(
        wv.network, "async_get_adapters", AsyncMock(return_value=adapters)
    ):
        assert (await view.get(request(False))).status == 403
        answer = await view.get(request(True))
    assert answer.status == 200 and answer.headers["Cache-Control"] == "no-store"
    assert by_name(json.loads(answer.body), "gw")["ha"] == "lost"
    assert not hasattr(view, "post")
    with patch.object(wv.network, "async_get_adapters", side_effect=RuntimeError):
        assert await wv._ha_addresses(hass) == set()
