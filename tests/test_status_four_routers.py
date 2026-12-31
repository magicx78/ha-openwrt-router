"""Q4: four simulated routers through the outages of docs/status-claims.md.

One access point stops answering, the main router stops answering, the line
goes down, everything comes back. What ``topology_mesh`` hands to the panel
must stay true in each case: readings of a router without an answer are
marked as old, a network that is switched off stays told apart from one that
merely has no traffic, and the order of the interfaces changes nothing.
The same facts drive the network light (``lamp_model``).
"""

from __future__ import annotations

import pytest

from tests.test_topology_roles import (
    GW_IP,
    GW_MAC,
    LAN_POOL,
    NO_WAN,
    _fake_entry,
    _fake_hass,
    _lan_iface,
    _router,
    _router_node,
    _wan_down,
    _wan_up,
)

from custom_components.openwrt_router import lamp_model
from custom_components.openwrt_router.topology_mesh import build_mesh_snapshot

APS = [
    ("02:00:00:00:00:02", "192.0.2.2", "ap1"),
    ("02:00:00:00:00:03", "192.0.2.3", "ap2"),
    ("02:00:00:00:00:04", "192.0.2.4", "ap3"),
]
AP1 = APS[0][0]


def _ap_if(name: str, ssid: str, channel: int, **more: object) -> dict:
    return {
        "ifname": name,
        "ssid": ssid,
        "band": "5g",
        "mode": "Master",
        "channel": channel,
        "phy": "phy1",
        **more,
    }


def _client(mac: str) -> dict:
    return {"mac": mac, "ssid": "Home", "radio": "phy1-ap0", "signal": -55}


def _fleet(
    *,
    gw_online: bool = True,
    wan: bool = True,
    ap1_online: bool = True,
    gw_ping: float | None = 12.0,
    ap_ping: float | None = 15.0,
    reverse: bool = False,
) -> dict:
    def ordered(items: list) -> list:
        return items[::-1] if reverse else items

    gw = _router(
        GW_MAC,
        "gw",
        wan_status=_wan_up() if wan else _wan_down(),
        dhcp_pools=[LAN_POOL],
        network_interfaces=[_lan_iface(GW_IP)],
        dhcp_leases={m.upper(): {"ip": ip, "hostname": h} for m, ip, h in APS},
        ap_interfaces=ordered(
            [
                _ap_if("phy1-ap0", "Home", 36),
                _ap_if("phy1-ap1", "Guest", 36, enabled=False),
                # on, but nobody uses it: no traffic is not "off"
                _ap_if("phy1-ap2", "Quiet", 36, enabled=True),
            ]
        ),
        clients=[_client("02:00:00:00:aa:01")],
    )
    gw.ping_ms, gw.ping_checked = gw_ping, True
    entries = [_fake_entry("e1", GW_IP, gw, online=gw_online)]
    for i, (mac, ip, host) in enumerate(APS):
        ap = _router(
            mac,
            host,
            wan_status=NO_WAN,
            ap_interfaces=ordered(
                [
                    _ap_if("phy1-ap0", "Home", 44 + 4 * i),
                    _ap_if("phy1-ap1", "Guest", 44 + 4 * i, enabled=False),
                ]
            ),
            clients=[_client(f"02:00:00:00:aa:1{i}")],
        )
        ap.ping_ms, ap.ping_checked = ap_ping, True
        online = ap1_online if mac == AP1 else True
        entries.append(_fake_entry(f"e{i + 2}", ip, ap, online=online))
    return build_mesh_snapshot(_fake_hass(entries))


def _status(snap: dict) -> dict[str, str]:
    return {
        n["id"]: n["attributes"]["node_status"]
        for n in snap["nodes"]
        if n.get("type") == "router"
    }


def _stale_clients(snap: dict) -> set[str]:
    return {c["mac"] for c in snap["clients"] if c.get("stale") is True}


def _networks(snap: dict) -> set[tuple]:
    """(router, network, what the router says, status, warning) per interface."""
    return {
        (
            n["attributes"]["ap_mac"],
            n["attributes"]["ssid"],
            n["attributes"]["enabled"],
            n["status"],
            n["attributes"]["warning"],
        )
        for n in snap["nodes"]
        if n.get("type") == "interface"
    }


ORDERS = pytest.mark.parametrize("reverse", [False, True])


@ORDERS
def test_off_and_no_traffic_stay_apart_in_either_order(reverse: bool) -> None:
    nets = _networks(_fleet(reverse=reverse))
    # the router's own word: switched off
    assert (GW_MAC, "Guest", False, "inactive", "disabled") in nets
    # on without traffic: never "disabled", never enabled False
    assert {n for n in nets if n[1] == "Quiet"} == {
        (GW_MAC, "Quiet", True, "active", None)
    }
    # the order of the router's interfaces changes nothing
    assert nets == _networks(_fleet(reverse=not reverse))
    assert len(nets) == 3 + 2 * len(APS)


@ORDERS
def test_one_access_point_without_an_answer(reverse: bool) -> None:
    snap = _fleet(ap1_online=False, reverse=reverse)
    status = _status(snap)
    assert status.pop(AP1) == "offline"
    assert set(status.values()) == {"online"}
    # only its device is old; nobody else's is touched
    assert _stale_clients(snap) == {"02:00:00:00:aa:10"}
    # the main router's own test stays the measurement
    gw = _router_node(snap, GW_MAC)["attributes"]
    assert gw["ping_ms"] == 12.0 and "ping_source" not in gw
    # what it said about its networks is still told apart (the panel marks
    # the router itself as not answering)
    assert (AP1, "Guest", False, "inactive", "disabled") in _networks(snap)


@ORDERS
def test_main_router_without_an_answer(reverse: bool) -> None:
    snap = _fleet(gw_online=False, reverse=reverse)
    status = _status(snap)
    assert status.pop(GW_MAC) == "offline"
    assert set(status.values()) == {"online"}
    gw = _router_node(snap, GW_MAC)["attributes"]
    # the current answer of another router, named as such
    assert (gw["ping_ms"], gw["ping_source"]) == (15.0, "fleet")
    assert "ping_stale" not in gw
    assert _stale_clients(snap) == {"02:00:00:00:aa:01"}
    # nobody has an answer: that is a measurement too, not the old value
    silent = _router_node(_fleet(gw_online=False, ap_ping=None), GW_MAC)
    assert silent["attributes"]["ping_ms"] is None
    assert silent["attributes"]["ping_source"] == "fleet"


@ORDERS
def test_line_down_is_the_routers_own_word(reverse: bool) -> None:
    snap = _fleet(wan=False, gw_ping=None, ap_ping=None, reverse=reverse)
    assert set(_status(snap).values()) == {"online"}
    gw = _router_node(snap, GW_MAC)["attributes"]
    assert gw["wan_connected"] is False and gw["ping_ms"] is None
    assert _stale_clients(snap) == set()


def test_after_the_outage_nothing_old_is_left() -> None:
    def view(snap: dict) -> tuple:
        gw = _router_node(snap, GW_MAC)["attributes"]
        return (
            _status(snap),
            _stale_clients(snap),
            _networks(snap),
            gw["ping_ms"],
            gw.get("ping_source"),
            gw.get("ping_stale"),
        )

    before = view(_fleet())
    for outage in (
        {"ap1_online": False},
        {"gw_online": False},
        {"wan": False, "gw_ping": None, "ap_ping": None},
    ):
        assert view(_fleet(**outage)) != before
        assert view(_fleet()) == before


ROUTERS = ("gw", "ap1", "ap2", "ap3")


@pytest.mark.parametrize(
    ("facts", "colour", "reason"),
    [
        ({"internet": "online"}, lamp_model.GREEN, "ok"),
        # one access point is down: the internet works, so never red
        ({"internet": "online", "down": ("ap1",)}, lamp_model.YELLOW, "router_down"),
        # the main router does not answer, Home Assistant still gets an answer
        ({"internet": "online", "down": ("gw",)}, lamp_model.YELLOW, "router_down"),
        # ... and its own test stays silent too
        ({"internet": "unreachable", "down": ("gw",)}, lamp_model.RED, "main_down"),
        # the router reports the line as down
        ({"internet": "wan"}, lamp_model.RED, "line_down"),
    ],
)
def test_network_light_of_the_same_outages(
    facts: dict, colour: str, reason: str
) -> None:
    finding = lamp_model.assess(
        lamp_model.Facts(routers=ROUTERS, main=("gw",), **facts)
    )
    assert finding is not None
    assert (finding.colour, finding.reason) == (colour, reason)


def test_network_light_without_a_measurement_shows_nothing() -> None:
    facts = lamp_model.Facts(routers=ROUTERS, main=("gw",), internet=None)
    assert lamp_model.assess(facts) is None
