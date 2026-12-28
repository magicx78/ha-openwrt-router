"""DHCP of all routers: the rules (``dhcp_model``) and the commands (``dhcp_shell``)."""

from __future__ import annotations

import shutil
import subprocess
from ipaddress import IPv4Address
from typing import Any

import pytest
from dhcp_kit import SimHome, SimRouter, host, pool

from custom_components.openwrt_router import dhcp_model as dm
from custom_components.openwrt_router import dhcp_shell as ds
from custom_components.openwrt_router.config_snapshot import parse_uci_show

PHONE, TV, BOX = "00:11:22:00:01:01", "00:11:22:00:01:02", "00:11:22:00:01:03"
PRIVATE = "02:11:22:00:01:04"
LAN = {"interface": "lan", "router": "gw"}


def reading(router: SimRouter) -> dm.Reading:
    parts = ds.split_parts(router.answer(ds.read_command(), None, 0))
    assert parts is not None
    return dm.parse_reading(parts, parse_uci_show(parts["dhcp"], "dhcp"))


def home(**more: Any) -> tuple[SimHome, SimRouter, SimRouter]:
    """A gateway that serves two networks and an access point in one of them."""
    sim = SimHome()
    gw = SimRouter(
        sim,
        "gw",
        {"lan": ("br-lan", "192.0.2.1/24"), "guest": ("br-guest", "198.18.3.1/24")},
        {"lan": pool("lan", **more), "guest": pool("guest", leasetime="1h")},
        gateway=True,
    )
    ap = SimRouter(
        sim, "ap", {"lan": ("br-lan", "192.0.2.2/24")}, {"lan": pool("lan", ignore="1")}
    )
    gw.leases = [(PHONE, "192.0.2.110", "phone"), (TV, "192.0.2.111", "")]
    return sim, gw, ap


def networks(sim: SimHome) -> list[dm.Network]:
    return dm.group_networks(
        [
            dm.RouterInput(n, f"Router {n}", r.gateway, reading(r))
            for n, r in sim.routers.items()
        ]
    )


def findings(sim: SimHome, foreign: Any = None) -> dict[str, dm.Finding]:
    network = networks(sim)[0]
    found = dm.findings_of(network, dm.devices_of(network, {}), foreign)
    return {f.kind: f for f in found}


def plan(sim: SimHome, foreign: Any = None, /, **change: Any) -> dm.Plan:
    return dm.plan_change(networks(sim), change, foreign)


def refused(sim: SimHome, foreign: Any = None, /, **change: Any) -> str:
    with pytest.raises(dm.ChangeRefused) as err:
        plan(sim, foreign, **change)
    return err.value.reason


# --- the networks -------------------------------------------------------------------


def test_the_same_network_of_two_routers_is_one() -> None:
    sim, _, _ = home()
    lan, guest = networks(sim)
    assert (str(lan.subnet), str(guest.subnet)) == ("192.0.2.0/24", "198.18.3.0/24")
    assert [n.router.entry_id for n in lan.nets] == ["gw", "ap"]
    assert lan.sure and [n.router.entry_id for n in lan.servers] == ["gw"]
    # the side to the internet is no home network
    assert all(n.interface != "wan" for w in (lan, guest) for n in w.nets)
    assert (str(lan.main.first), str(lan.main.last)) == ("192.0.2.100", "192.0.2.249")


def test_the_same_addresses_in_two_homes_stay_apart() -> None:
    _sim, gw, _ = home()
    gw.nets.pop("guest")
    far = SimHome()
    other = SimRouter(
        far,
        "far",
        {"lan": ("br-lan", "192.0.2.1/24")},
        {"lan": pool("lan")},
        gateway=True,
    )
    routers = [
        dm.RouterInput("gw", "a", True, reading(gw)),
        dm.RouterInput("far", "b", True, reading(other)),
    ]
    assert len(dm.group_networks(routers)) == 2


def test_devices_with_their_kind() -> None:
    sim, gw, _ = home()
    gw.saved["h"] = gw.live["h"] = host(TV, "192.0.2.50", name="tv")
    gw.seen = [("192.0.2.20", "br-lan", BOX), ("198.18.3.9", "br-guest", PRIVATE)]
    network = networks(sim)[0]
    kinds = {d.mac: d.kind for d in dm.devices_of(network, {})}
    assert kinds[PHONE] == dm.LEASE and kinds[TV] == dm.FIXED and kinds[BOX] == dm.SELF
    assert PRIVATE not in kinds  # another network
    assert sorted(kinds.values()).count(dm.ROUTER) == 2
    tv = next(d for d in dm.devices_of(network, {}) if d.mac == TV)
    assert (str(tv.ip), str(tv.reserved), tv.name) == (
        "192.0.2.111",
        "192.0.2.50",
        "tv",
    )


def test_without_ssh_the_ranges_come_from_the_configuration() -> None:
    options = {"start": "250", "limit": "50"}
    net = dm.IPv4Network("192.0.2.0/24")
    assert dm.span(net, options) == (
        IPv4Address("192.0.2.250"),
        IPv4Address("192.0.2.254"),
    )
    assert dm.span(net, {}) == (IPv4Address("192.0.2.100"), IPv4Address("192.0.2.249"))


# --- problems ------------------------------------------------------------------------


def test_a_healthy_home_has_no_problem() -> None:
    sim, _, _ = home()
    assert findings(sim) == {}


def test_two_servers_and_the_way_out() -> None:
    sim, _, ap = home()
    ap.live["lan"].pop("ignore")
    found = findings(sim)["two_servers"]
    assert found.tone == "bad" and found.data["sure"] is True
    assert found.fix == {
        "kind": "server",
        "router": "ap",
        "interface": "lan",
        "on": False,
    }
    done = plan(sim, **found.fix)
    assert done.entry_id == "ap" and not done.confirm and done.warnings == ()


def test_a_server_nobody_knows() -> None:
    sim, gw, _ = home()
    stranger = {("gw", "lan"): "192.0.2.77"}
    assert findings(sim, stranger)["foreign_server"].tone == "bad"
    assert findings(sim, {("ap", "lan"): "192.0.2.1"}) == {}  # that is us
    gw.live["lan"]["ignore"] = "1"
    assert findings(sim, stranger)["served_elsewhere"].tone == "info"
    assert findings(sim)["no_server"].tone == "info"


def test_a_router_that_stays_silent() -> None:
    sim, gw, _ = home()
    gw.paused = {"br-lan"}
    assert list(findings(sim)) == ["paused"]
    gw.paused, gw.drop_range = set(), True
    assert list(findings(sim)) == ["not_serving"]


def test_a_full_range_and_a_larger_one() -> None:
    sim, gw, _ = home(limit=4)
    gw.live["lan"]["limit"] = "4"
    gw.leases = [(f"00:11:22:00:02:0{i}", f"192.0.2.10{i}", "") for i in range(4)]
    found = findings(sim)["full"]
    assert (found.tone, found.data["used"], found.data["size"]) == ("bad", 4, 4)
    assert found.fix is not None
    assert plan(sim, **found.fix).lines[0][0] == "range"
    gw.live["lan"].update(limit="5", start="99")
    gw.leases = gw.leases[1:] + [("00:11:22:00:02:09", "192.0.2.99", "")]
    assert "nearly_full" not in findings(sim)  # 4 of 5
    gw.live["lan"].update(limit="7", start="97")
    gw.leases += [("00:11:22:00:02:0A", "192.0.2.98", ""), (PHONE, "192.0.2.97", "")]
    assert findings(sim)["nearly_full"].tone == "warn"


def test_no_larger_range_over_an_address_set_by_hand() -> None:
    sim, gw, _ = home()
    gw.live["lan"].update(start="100", limit="4")
    gw.seen = [("192.0.2.104", "br-lan", BOX), ("192.0.2.99", "br-lan", TV)]
    network = networks(sim)[0]
    assert dm.suggest_range(network.main, dm.devices_of(network, {})) is None


def test_addresses_given_twice() -> None:
    sim, gw, _ = home()
    gw.live["h1"] = host(PHONE, "192.0.2.111")  # the TV has it right now
    found = findings(sim)["address_taken"]
    assert (found.data["mac"], found.data["other"]) == (PHONE, TV)
    gw.live["h2"] = host(BOX, "192.0.2.111")
    double = findings(sim)["double_reserved"]
    assert double.fix == {"kind": "release", "router": "gw", "section": "h2"}
    assert plan(sim, **double.fix).edit.section == "h2"


def test_an_own_address_inside_the_range() -> None:
    sim, gw, _ = home()
    gw.seen = [("192.0.2.150", "br-lan", BOX)]
    found = findings(sim)["self_in_range"]
    assert found.tone == "info" and found.fix is not None
    assert plan(sim, **found.fix).edit.after == {"mac": BOX, "ip": "192.0.2.150"}


def test_after_a_restart_nobody_is_blamed_for_a_missing_lease() -> None:
    sim, gw, _ = home()
    gw.seen = [("192.0.2.150", "br-lan", BOX), ("192.0.2.20", "br-lan", PRIVATE)]
    gw.uptime = 4000  # the leases last 12 hours
    assert "self_in_range" not in findings(sim)
    network = networks(sim)[0]
    kinds = {d.mac: d.kind for d in dm.devices_of(network, {})}
    # outside the range the router never gave the address
    assert (kinds[BOX], kinds[PRIVATE]) == (dm.UNSURE, dm.SELF)
    gw.uptime = 12 * 3600
    assert "self_in_range" in findings(sim)


def test_a_router_on_its_own_reservation_is_no_stranger() -> None:
    sim, gw, ap = home()
    gw.live["h1"] = host(BOX, "192.0.2.2", name="ROUTER-ap")  # another MAC of it
    network = networks(sim)[0]

    def taken(own: dict[str, str]) -> bool:
        found = dm.findings_of(network, dm.devices_of(network, own))
        return "address_taken" in [f.kind for f in found]

    bridge = ap.macs["br-lan"]
    assert not taken({bridge: "Router-ap"})  # told by its name
    assert not taken({bridge: "Kitchen", BOX: "Kitchen"})  # told by its MACs
    assert taken({bridge: "Kitchen"})


def test_a_reservation_that_fits_no_network() -> None:
    _, gw, _ = home()
    gw.live["h1"] = host(PHONE, "10.9.9.9")
    router = dm.RouterInput("gw", "x", True, reading(gw))
    assert [str(h.ip) for h in dm.outside_reservations(router)] == ["10.9.9.9"]


# --- always the same address -----------------------------------------------------------


def test_one_click_keeps_the_address_and_the_name() -> None:
    sim, _, _ = home()
    done = plan(sim, kind="reserve", mac=PHONE.lower())
    assert done.entry_id == "gw" and done.interface == "lan"
    assert done.edit.after == {"mac": PHONE, "ip": "192.0.2.110", "name": "phone"}
    assert (done.warnings, done.confirm) == ((), False)
    assert dm.steps_of(done.edit, reading(sim.routers["gw"])) == [
        ("set", "dhcp.ha_001122000101=host"),
        ("set", f"dhcp.ha_001122000101.mac={PHONE}"),
        ("set", "dhcp.ha_001122000101.ip=192.0.2.110"),
        ("set", "dhcp.ha_001122000101.name=phone"),
    ]


def test_a_random_mac_and_another_address_are_said() -> None:
    sim, gw, _ = home()
    gw.leases.append((PRIVATE, "192.0.2.120", ""))
    done = plan(sim, kind="reserve", mac=PRIVATE, ip="192.0.2.9")
    assert [w["code"] for w in done.warnings] == ["private_mac", "new_address"]


def test_a_reservation_that_is_there_is_changed_not_doubled() -> None:
    sim, gw, _ = home()
    gw.live["tv"] = host(TV, "192.0.2.50", name="tv", leasetime="infinite")
    done = plan(sim, kind="reserve", mac=TV, ip="192.0.2.51", name="", hostid="A1")
    assert done.edit.section == "tv"
    assert done.edit.after == {
        "mac": TV, "ip": "192.0.2.51", "leasetime": "infinite", "hostid": "a1",
    }  # fmt: skip
    assert refused(sim, kind="reserve", mac=TV) == "nothing_to_do"


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"mac": "nonsense"}, "bad_mac"),
        ({"mac": "01:00:5E:00:00:01"}, "bad_mac"),
        ({"mac": BOX}, "device_unknown"),
        ({"mac": BOX, **LAN}, "address_unknown"),
        ({"mac": PHONE, "ip": "x"}, "bad_address"),
        ({"mac": PHONE, "ip": "10.0.0.1"}, "outside_network"),
        ({"mac": PHONE, "ip": "192.0.2.255"}, "outside_network"),
        ({"mac": PHONE, "ip": "192.0.2.1"}, "router_address"),
        ({"mac": PHONE, "ip": "192.0.2.2"}, "router_address"),
        ({"mac": PHONE, "ip": "192.0.2.111"}, "address_in_use"),
        ({"mac": PHONE, "ip": "192.0.2.60"}, "address_reserved"),
        ({"mac": PHONE, "name": "two words"}, "bad_name"),
        ({"mac": PHONE, "name": "BOX"}, "name_taken"),
        ({"mac": PHONE, "hostid": "xyz"}, "bad_hostid"),
        ({"mac": PHONE, "router": "gw", "interface": "wan"}, "not_found"),
    ],
)
def test_what_is_no_reservation(change: dict[str, Any], code: str) -> None:
    sim, gw, _ = home()
    gw.live["b"] = host("00:11:22:00:01:99", "192.0.2.60", name="box")
    assert refused(sim, kind="reserve", **change) == code


def test_nothing_is_reserved_while_two_routers_serve() -> None:
    sim, _, ap = home()
    ap.live["lan"].pop("ignore")
    assert refused(sim, kind="reserve", mac=PHONE) == "two_servers"


def test_letting_go() -> None:
    sim, gw, _ = home()
    gw.live["tv"] = host(TV, "192.0.2.111")
    gw.live["pc"] = host([PHONE, BOX], "192.0.2.110", tag="work")
    assert plan(sim, kind="release", mac=TV).edit.after is None
    done = plan(sim, kind="release", mac=BOX)
    # the entry does more than the address: only the address goes
    assert done.edit.after == {"mac": [PHONE, BOX], "tag": "work"}
    assert done.warnings[0]["code"] == "several_devices"
    assert refused(sim, kind="release", mac=PRIVATE) == "not_found"


# --- range, lease time, options, server ---------------------------------------------------


def test_a_new_range_says_who_moves() -> None:
    sim, gw, _ = home()
    gw.seen = [("192.0.2.20", "br-lan", BOX)]
    done = plan(sim, kind="pool", **LAN, first="192.0.2.10", last="192.0.2.50")
    assert done.edit.after is not None
    assert (done.edit.after["start"], done.edit.after["limit"]) == ("10", "41")
    assert {w["code"]: w["count"] for w in done.warnings} == {
        "devices_move": 2,
        "self_in_range": 1,
    }


def test_options_in_plain_words() -> None:
    sim, gw, _ = home()
    gw.live["lan"]["dhcp_option"] = ["6,192.0.2.5", "42,192.0.2.6"]
    done = plan(
        sim, kind="pool", **LAN, lease_time="30m", dns=["9.9.9.9", "1.1.1.1"],
        gateway="192.0.2.9", ra="server",
    )  # fmt: skip
    assert done.edit.after is not None
    assert done.edit.after["dhcp_option"] == [
        "6,9.9.9.9,1.1.1.1",
        "3,192.0.2.9",
        "42,192.0.2.6",
    ]
    assert [line[0] for line in done.lines] == ["lease_time", "dns", "gateway", "ra"]
    gone = plan(sim, kind="pool", **LAN, dns=[], options=[])
    assert gone.edit.after is not None and "dhcp_option" not in gone.edit.after


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"first": "192.0.2.50", "last": "192.0.2.10"}, "bad_range"),
        ({"first": "192.0.2.0"}, "bad_range"),
        ({"last": "10.0.0.9"}, "bad_range"),
        ({"first": "x"}, "bad_address"),
        ({"first": "192.0.2.1"}, "router_in_range"),
        ({"lease_time": "5"}, "bad_lease_time"),
        ({"lease_time": "soon"}, "bad_lease_time"),
        ({"dns": ["x"]}, "bad_dns"),
        ({"dns": "9.9.9.9"}, "bad_dns"),
        ({"gateway": "x"}, "bad_gateway"),
        ({"options": ["999,x"]}, "bad_option"),
        ({"options": ["$(reboot)"]}, "bad_option"),
        ({"options": ["42,a\nb"]}, "bad_option"),
        ({"ra": "maybe"}, "bad_ipv6_mode"),
        ({"lease_time": "12h"}, "nothing_to_do"),
        ({}, "nothing_to_do"),
    ],
)
def test_what_is_no_range(change: dict[str, Any], code: str) -> None:
    sim, _, _ = home()
    assert refused(sim, kind="pool", **LAN, **change) == code


def test_switching_a_server() -> None:
    sim, gw, _ = home(ra="server")
    off = plan(sim, kind="server", **LAN, on=False)
    assert off.confirm and [w["code"] for w in off.warnings] == [
        "last_server",
        "ipv6_too",
    ]
    on = {"kind": "server", "router": "ap", "interface": "lan", "on": True}
    assert refused(sim, **on) == "other_server"
    gw.live["lan"]["ignore"] = "1"
    assert refused(sim, {("ap", "lan"): "192.0.2.77"}, **on) == "other_server"
    done = plan(sim, **on)
    assert done.edit.after is not None and "ignore" not in done.edit.after
    assert refused(sim, kind="server", **LAN, on=False) == "nothing_to_do"
    assert refused(sim, kind="server", **LAN, on="yes") == "bad_request"
    assert refused(sim, kind="reboot") == "bad_request"


def test_routers_that_cannot_be_changed() -> None:
    sim, gw, _ = home()
    gw.unsaved = "dhcp.lan.start='5'"
    assert refused(sim, kind="reserve", mac=PHONE) == "unsaved_changes"
    gw.unsaved = ""
    gw.live["odhcpd"] = {".type": "odhcpd", "maindhcp": "1"}
    assert refused(sim, kind="reserve", mac=PHONE) == "special_setup"


def test_the_way_back_only_from_what_was_set() -> None:
    sim, gw, _ = home()
    done = plan(sim, kind="reserve", mac=PHONE)
    back = done.edit.reversed()
    with pytest.raises(dm.ChangeRefused):
        dm.current_edit(reading(gw), back)
    gw.live["other_name"] = {".type": "host", **(done.edit.after or {})}
    today = dm.current_edit(reading(gw), back)
    assert dm.steps_of(today, reading(gw)) == [("delete", "dhcp.other_name")]
    assert dm.Edit(**done.edit.to_dict()) == done.edit


# --- the commands ----------------------------------------------------------------------------


def _commands() -> list[str]:
    return [
        ds.read_command(),
        ds.apply_command("0" * 32),
        ds.status_command(),
        ds.confirm_command(),
        ds.cancel_command(),
        ds.search_command("br-lan.20", give_back=True),
    ]


@pytest.mark.skipif(not shutil.which("sh"), reason="needs a Unix shell")
def test_the_commands_are_valid_shell() -> None:
    for command in _commands():
        assert subprocess.run(["sh", "-n", "-c", command], check=False).returncode == 0


def test_only_confirming_saves() -> None:
    saving = [c for c in _commands() if "uci -q commit" in c]
    assert saving == [ds.confirm_command()]


@pytest.mark.parametrize(
    "steps",
    [
        [],
        [("set", "network.lan.ipaddr=1.2.3.4")],
        [("set", "dhcp.lan")],
        [("delete", "dhcp.lan=x")],
        [("batch", "dhcp.lan.start=1")],
        [("set", "dhcp.lan.start=1\nset")],
        [("set", "dhcp.$(x).start=1")],
    ],
)
def test_only_steps_in_the_dhcp_configuration(steps: Any) -> None:
    with pytest.raises(ValueError):
        ds.steps_input(steps)


def test_only_names_and_hashes_reach_the_shell() -> None:
    with pytest.raises(ValueError):
        ds.search_command("br-lan; reboot", give_back=True)
    with pytest.raises(ValueError):
        ds.apply_command("$(reboot)")


def test_reading_an_answer() -> None:
    reply = ds.parse_output(
        "motd\nHA_DHCP state applied\nHA_DHCP state none\nHA_DHCP ok\n"
    )
    assert reply == {"state": "applied", "ok": ""}
    assert ds.split_parts("HA_DHCP part hash\nx\n") is None


def test_broken_router_output_is_left_out() -> None:
    parts = dict.fromkeys(ds.PARTS, "garbage\n{]\ndhcp-range=")
    found = dm.parse_reading(parts, {})
    assert (found.leases, found.neighbours, found.interfaces) == ((), (), ())
    assert (found.links, found.leases6, found.ranges) == ({}, {}, ())
