"""Open ports (port_openings.py): rules, reading, rights.

Routers are simulated: ``uci get`` answers like rpcd through the real
``OpenWrtAPI``; the SSH way answers ``uci show``. The default configuration is
the one OpenWrt ships (package firewall4, 24.10). Names and addresses are
invented.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.http import KEY_HASS

from custom_components.openwrt_router import port_openings as po
from custom_components.openwrt_router import port_openings_views as views
from custom_components.openwrt_router.api import (
    OpenWrtAPI,
    OpenWrtResponseError,
    OpenWrtTimeoutError,
)
from custom_components.openwrt_router.topology_panel import (
    _PANEL_ACCESS_KEY,
    _PANEL_VIEW_DISABLED_KEY,
)


def uci(*sections: tuple[str, dict[str, Any]]) -> dict[str, Any]:
    return {
        f"cfg{i:02x}": {".type": kind, ".index": i, **options}
        for i, (kind, options) in enumerate(sections)
    }


def rule(name: str, proto: str, **extra: Any) -> tuple[str, dict[str, Any]]:
    options = {
        "name": name,
        "src": "wan",
        "proto": proto,
        "target": "ACCEPT",
        **extra,
    }
    return "rule", {k: v for k, v in options.items() if v is not None}


def forward(**extra: Any) -> tuple[str, dict[str, Any]]:
    options = {
        "name": "Beispiel",
        "src": "wan",
        "dest": "lan",
        "target": "DNAT",
        "proto": "tcp",
        "src_dport": "40000",
        "dest_ip": "192.168.1.20",
        **extra,
    }
    return "redirect", {k: v for k, v in options.items() if v is not None}


DEFAULTS = (
    ("defaults", {"input": "REJECT", "output": "ACCEPT", "forward": "REJECT"}),
    (
        "zone",
        {"name": "lan", "network": ["lan"], "input": "ACCEPT", "forward": "ACCEPT"},
    ),
    (
        "zone",
        {
            "name": "wan",
            "network": ["wan", "wan6"],
            "input": "REJECT",
            "forward": "REJECT",
            "masq": "1",
        },
    ),
    ("forwarding", {"src": "lan", "dest": "wan"}),
    rule("Allow-DHCP-Renew", "udp", dest_port="68", family="ipv4"),
    rule("Allow-Ping", "icmp", icmp_type="echo-request", family="ipv4"),
    rule("Allow-IGMP", "igmp", family="ipv4"),
    rule("Allow-DHCPv6", "udp", dest_port="546", family="ipv6"),
    rule("Allow-MLD", "icmp", src_ip="fe80::/10", family="ipv6"),
    rule("Allow-ICMPv6-Input", "icmp", family="ipv6", limit="1000/sec"),
    rule("Allow-ICMPv6-Forward", "icmp", dest="*", family="ipv6"),
    rule("Allow-IPSec-ESP", "esp", dest="lan"),
    rule("Allow-ISAKMP", "udp", dest="lan", dest_port="500"),
)
LAN = {
    "interface": "lan",
    "l3_device": "br-lan",
    "ipv4-address": [{"address": "192.168.1.1", "mask": 24}],
}
WAN = {
    "interface": "wan",
    "l3_device": "pppoe-wan",
    "ipv4-address": [{"address": "8.8.4.4", "mask": 32}],
    "route": [{"target": "0.0.0.0", "mask": 0}],
}
UPNPD = uci(
    (
        "upnpd",
        {
            "enabled": "1",
            "secure_mode": "1",
            "upnp_lease_file": "/var/run/miniupnpd.leases",
        },
    )
)


def report(*sections: tuple[str, dict[str, Any]], wan: Any = WAN) -> dict[str, Any]:
    return po.analyse_firewall(uci(*DEFAULTS, *sections), [LAN, wan])


def one(*sections: tuple[str, dict[str, Any]]) -> dict[str, Any]:
    (opening,) = report(*sections)["openings"]
    return opening


# --- rules ----------------------------------------------------------------------


def test_openwrt_defaults_open_nothing() -> None:
    found = report()
    assert found["state"] == "ok"
    assert found["zones"] == ["wan"]
    assert found["openings"] == []
    assert len(found["standard"]) == 9
    assert found["upstream"] == "none"


def test_forward_to_a_device() -> None:
    opening = one(forward(name="Kamera", src_dport="9554", dest_port="554"))
    assert opening["target"] == "device"
    assert opening["ip"] == "192.168.1.20"
    assert (opening["outside_ports"], opening["inside_ports"]) == ("9554", "554")
    assert opening["service"] == {"kind": "camera", "name": "RTSP"}
    assert opening["risk"] == "high"
    assert opening["family"] == "ipv4"


def test_forward_defaults_follow_fw4() -> None:
    # no target: DNAT; no protocol: TCP and UDP; no inner port: the outer one
    opening = one(forward(target=None, proto=None))
    assert opening["protocols"] == ["tcp", "udp"]
    assert opening["inside_ports"] == "40000"
    assert (opening["risk"], opening["reasons"]) == ("medium", ["unknown_service"])


@pytest.mark.parametrize("off", ["0", "no", "off", "false"])
def test_disabled_is_not_open(off: str) -> None:
    found = report(forward(enabled=off), rule("x", "tcp", dest_port="22", enabled=off))
    assert found["openings"] == []
    assert found["disabled"] == 2
    # listed apart with everything a line needs, and the switch finds its line
    assert [(o["origin"], o["inside_ports"]) for o in found["closed"]] == [
        ("redirect", "40000"),
        ("rule", "22"),
    ]


def test_a_switch_and_its_line_have_the_same_key() -> None:
    sections = [
        forward(),
        forward(name=None, src_dport="41000", enabled="0"),
        rule("Allow-Test", "tcp udp icmp", dest_port="22"),
    ]
    found = report(*sections)
    lines = found["openings"] + found["closed"]
    rows = po.switchable(uci(*DEFAULTS, *sections), [LAN, WAN])
    assert len(rows) == 3
    assert {r["key"]: r["enabled"] for r in rows} == {
        o["key"]: o in found["openings"] for o in lines
    }


@pytest.mark.parametrize(
    "extra",
    [
        {"target": "SNAT"},
        {"src": "lan"},
        {"src": None},
        {"src": "*"},  # fw4 skips a DNAT section without a definite source
        {"proto": "icmp"},
    ],
)
def test_forwards_that_open_nothing(extra: dict[str, Any]) -> None:
    assert report(forward(**extra))["openings"] == []


def test_all_ports_to_one_device() -> None:
    opening = one(forward(src_dport=None, proto="all"))
    assert opening["inside_ports"] is None
    assert (opening["risk"], opening["reasons"]) == ("high", ["all_ports"])
    assert one(forward(src_dport="1-65535"))["risk"] == "high"
    # a negated port opens all the others
    assert one(forward(src_dport="!80"))["risk"] == "high"


def test_port_ranges_name_the_riskiest_service() -> None:
    opening = one(forward(src_dport="3000-4000"))
    assert opening["service"]["name"] in ("RDP", "MySQL")
    assert opening["reasons"] == ["service", "many_ports"]
    assert one(forward(src_dport="40000:40010"))["inside_ports"] == "40000-40010"


def test_known_senders_lower_the_risk() -> None:
    opening = one(forward(dest_port="3389", src_ip="203.0.113.7"))
    assert (opening["risk"], opening["sources"]) == ("medium", ["203.0.113.7"])
    for everyone in ("0.0.0.0/0", "!203.0.113.7"):
        assert one(forward(dest_port="3389", src_ip=everyone))["risk"] == "high"


def test_router_administration_is_high_and_vpn_is_low() -> None:
    for port in ("22", "80", "443"):
        opening = one(rule("Fernwartung", "tcp", dest_port=port))
        assert (opening["target"], opening["risk"]) == ("router", "high")
        assert "router_admin" in opening["reasons"]
    vpn = one(rule("VPN", "udp", dest_port="51820"))
    assert (vpn["risk"], vpn["service"]["name"]) == ("low", "WireGuard")
    # forwards to the router itself, with and without its address
    for ip in (None, "192.168.1.1"):
        assert one(forward(dest_ip=ip, dest_port="22"))["target"] == "router"


def test_udp_only_is_no_web_or_ssh() -> None:
    assert one(rule("x", "udp", dest_port="443"))["service"] is None


def test_udp_voice_ports_are_no_webmin() -> None:
    voice = one(rule("x", "udp", dest_port="10000-20000"))
    assert (voice["service"], voice["risk"]) == (None, "medium")
    assert voice["reasons"] == ["unknown_service", "many_ports"]
    known = one(rule("x", "udp", dest_port="10000-20000", src_ip="203.0.113.7"))
    assert known["risk"] == "low"
    # over TCP it may be Webmin; services that do speak UDP stay recognised
    assert one(rule("x", "tcp", dest_port="10000"))["service"]["name"] == "Webmin"
    assert one(rule("x", "udp", dest_port="161"))["service"]["name"] == "SNMP"


def test_ipv6_rules_reach_devices_or_the_whole_network() -> None:
    device = one(rule("NAS", "tcp", dest="lan", dest_port="445", dest_ip="2001:db8::5"))
    assert (device["target"], device["family"]) == ("device", "ipv6")
    everyone = one(rule("Web", "tcp", dest="lan", dest_port="40000"))
    assert everyone["target"] == "network"
    assert "whole_network" in everyone["reasons"]


def test_open_zones_and_forwardings() -> None:
    config = uci(
        ("zone", {"name": "wan", "network": "wan", "input": "ACCEPT"}),
        ("forwarding", {"src": "wan", "dest": "lan"}),
    )
    found = po.analyse_firewall(config, [LAN, WAN])["openings"]
    assert [(o["target"], o["risk"]) for o in found] == [
        ("router", "high"),
        ("network", "high"),
    ]
    # the zone inherits the default policy
    inherits = uci(
        ("defaults", {"input": "ACCEPT", "forward": "ACCEPT"}),
        ("zone", {"name": "wan", "network": "wan"}),
    )
    assert len(po.analyse_firewall(inherits, [WAN])["openings"]) == 2


def test_internet_zone_is_found_by_route_and_never_lan() -> None:
    config = uci(
        ("zone", {"name": "aussen", "network": ["glasfaser"], "input": "REJECT"}),
        ("zone", {"name": "lan", "network": ["lan"], "input": "ACCEPT"}),
        forward(src="aussen"),
    )
    fibre = {**WAN, "interface": "glasfaser"}
    lan = {**LAN, "route": [{"target": "0.0.0.0", "mask": 0}]}
    found = po.analyse_firewall(config, [lan, fibre])
    assert (found["zones"], len(found["openings"])) == (["aussen"], 1)
    unknown = po.analyse_firewall(config, [lan])
    assert unknown["state"] == "no_internet_zone"
    assert po.analyse_firewall({}, [])["state"] == "no_firewall"


@pytest.mark.parametrize(
    ("address", "expected"),
    [("192.168.178.20", "router"), ("100.72.1.2", "cgnat"), ("8.8.4.4", "none")],
)
def test_who_is_in_front_of_the_router(address: str, expected: str) -> None:
    wan = {**WAN, "ipv4-address": [{"address": address}]}
    assert report(wan=wan)["upstream"] == expected
    assert report(wan={**WAN, "ipv4-address": []})["upstream"] == "unknown"


def test_what_is_not_evaluated_is_reported() -> None:
    found = report(
        rule("Sperre", "all", target="DROP", src_ip="203.0.113.0/24"),
        ("include", {"path": "/etc/firewall.user"}),
        ("include", {"path": "/etc/aus.sh", "enabled": "0"}),
    )
    assert found["blocking"] == 1
    assert found["includes"] == ["/etc/firewall.user"]


def test_hostile_values_do_not_break_it() -> None:
    config = {
        "a": None,
        "b": {".type": "zone", "name": "wan", "network": {"x": 1}},
        "c": {".type": "redirect", "src": "wan", "src_dport": ["x", None, 7]},
        "d": {".type": "rule", "src": "wan", "target": "ACCEPT", "name": "n" * 999},
    }
    found = po.analyse({"firewall": config, "interfaces": [None, {"route": [1]}]})
    assert len(found["openings"]) == 2
    assert max(len(o["name"]) for o in found["openings"]) == 120
    json.dumps(found)


# --- UPnP -----------------------------------------------------------------------


def lease(**extra: Any) -> dict[str, Any]:
    return {
        "proto": "UDP",
        "extport": 41000,
        "intaddr": "192.168.1.30",
        "intport": 3074,
        "descr": "Spiel",
        "expires": 3600,
        **extra,
    }


def test_upnp_states() -> None:
    assert po.analyse_upnp(None, None)["state"] == "absent"
    off = uci(("upnpd", {"enabled": "0"}))
    assert po.analyse_upnp(off, None) == {
        "state": "off",
        "readable": True,
        "secure": True,
        "openings": [],
    }
    unread = po.analyse_upnp(UPNPD, None)
    assert (unread["state"], unread["readable"]) == ("on", False)
    found = po.analyse_upnp(UPNPD, [lease(), None, {"extport": "x"}])
    (opening,) = found["openings"]
    assert (opening["risk"], opening["name"]) == ("low", "Spiel")
    assert opening["reasons"] == ["self_opened"]
    assert opening["expires_s"] == 3600


def test_upnp_can_be_risky_too() -> None:
    (opening,) = po.analyse_upnp(UPNPD, [lease(proto="TCP", intport=3389)])["openings"]
    assert opening["risk"] == "high"


def test_lease_file() -> None:
    text = "TCP:41000:192.168.1.30:80:2000:a:b\nkaputt\nUDP:1:192.168.1.31:2:0:\n"
    first, second = po.parse_leases(text, 1500.0)
    assert (first["expires"], first["descr"]) == (500, "a:b")
    assert second["expires"] is None


PINHOLES = (
    "TCP;2001:db8::30;8123;;0;1;2000;Haus;Technik\n"
    "kaputt;x\n"
    "UDP;2001:db8::31;3074;2001:db8:9::1;0;2;0;\n"
    "TCP;2001:db8::32;0;*;0;3;0;alles\n"
)


def test_ipv6_pinholes() -> None:
    config = uci(("upnpd", {"enabled": "1", "enable_upnp": "1"}))
    rules = po.parse_leases6(PINHOLES, 1500.0)
    openings = po.analyse_upnp(config, [], rules)["openings"]
    assert [o["family"] for o in openings] == ["ipv6"] * 3
    home, game, every = openings
    assert (home["outside_ports"], home["ip"]) == ("8123", "2001:db8::30")
    assert (home["name"], home["expires_s"]) == ("Haus;Technik", 500)
    assert game["sources"] == ["2001:db8:9::1"] and game["expires_s"] is None
    assert every["outside_ports"] is None and every["risk"] == "high"
    assert every["sources"] == []


def test_unread_pinhole_list_is_said_only_where_one_exists() -> None:
    old = {"enabled": "1", "enable_upnp": "1"}
    new = {**old, "upnp_lease_file6": "/var/run/miniupnpd.leases6"}
    assert po.analyse_upnp(uci(("upnpd", old)), [], None)["readable"] is True
    assert po.analyse_upnp(uci(("upnpd", new)), [], None)["readable"] is False
    assert po.analyse_upnp(uci(("upnpd", new)), [], [])["readable"] is True


# --- reading the router -----------------------------------------------------------


def make_api(answers: dict[tuple[str, str], Any], calls: list | None = None) -> Any:
    """Real API client against an rpcd model. Missing: "not found" (4)."""

    def post(url: str, json: Any = None, **kwargs: Any) -> Any:
        obj, method, args = json["params"][1:4]
        key = (obj, args.get("config", method))
        if calls is not None and obj != "session":
            calls.append(key)
        answer: dict[str, Any] = {"jsonrpc": "2.0", "id": 1}
        if (obj, method) == ("session", "login"):
            answer["result"] = [0, {"ubus_rpc_session": "a" * 32, "timeout": 300}]
        elif answers.get(key) == "denied":
            answer["error"] = {"code": -32002, "message": "Access denied"}
        else:
            answer["result"] = [0, answers[key]] if key in answers else [4]
        resp = AsyncMock()
        resp.status = 200
        resp.json = AsyncMock(return_value=answer)
        cm = AsyncMock()
        cm.__aenter__ = AsyncMock(return_value=resp)
        cm.__aexit__ = AsyncMock(return_value=False)
        return cm

    session = MagicMock()
    session.post = MagicMock(side_effect=post)
    api = OpenWrtAPI(
        host="192.0.2.1",
        port=80,
        username="root",
        password="pw",
        session=session,
        protocol="http",
    )
    api._asyncssh_run = AsyncMock(return_value=(1, "", b""))
    return api


def answers(**extra: Any) -> dict[tuple[str, str], Any]:
    return {
        ("network.interface", "dump"): {"interface": [LAN, WAN]},
        ("uci", "firewall"): {"values": uci(*DEFAULTS, forward())},
        **extra,
    }


async def test_reading_over_ubus_only_reads() -> None:
    calls: list[tuple[str, str]] = []
    model = answers()
    model["uci", "upnpd"] = {"values": UPNPD}
    model["luci.upnp", "get_status"] = {"rules": [lease()]}
    api = make_api(model, calls)
    found = po.analyse(await api.async_read_port_openings())
    assert [o["origin"] for o in found["openings"]] == ["redirect", "upnp"]
    assert calls == [
        ("network.interface", "dump"),
        ("uci", "firewall"),
        ("uci", "upnpd"),
        ("luci.upnp", "get_status"),
    ]
    api._asyncssh_run.assert_not_awaited()


async def test_without_upnp_nothing_else_is_asked() -> None:
    api = make_api(answers())
    raw = await api.async_read_port_openings()
    assert raw["upnpd"] is None
    assert po.analyse(raw)["upnp"]["state"] == "absent"
    api._asyncssh_run.assert_not_awaited()


async def test_ssh_when_rpcd_refuses() -> None:
    model = {("uci", "firewall"): "denied", ("uci", "upnpd"): "denied"}
    api = make_api(model)
    shell = {
        "uci show firewall": (
            0,
            "firewall.@zone[0]=zone\nfirewall.@zone[0].name='wan'\n"
            "firewall.@zone[0].network='wan' 'wan6'\nfirewall.r=redirect\n"
            "firewall.r.src='wan'\nfirewall.r.src_dport='3389'\n"
            "firewall.r.dest_ip='192.168.1.9'\n",
            b"",
        ),
        "uci show upnpd": (
            0,
            "upnpd.config=upnpd\nupnpd.config.enabled='1'\n"
            "upnpd.config.upnp_lease_file='/var/run/x y.leases'\n"
            "upnpd.config.upnp_lease_file6='/var/run/x.leases6'\n",
            b"",
        ),
        "date +%s && head -c 65536 /var/run/x.leases6": (
            0,
            "1000\nTCP;2001:db8::30;8123;;0;1;1600;Haus\n",
            b"",
        ),
        "date +%s && head -c 65536 '/var/run/x y.leases'": (
            0,
            "1000\nUDP:41000:192.168.1.30:3074:1600:Spiel\n",
            b"",
        ),
    }

    async def run(command: str, **kwargs: Any) -> Any:
        return shell[command]

    api._asyncssh_run = AsyncMock(side_effect=run)
    found = po.analyse(await api.async_read_port_openings())
    assert [(o["origin"], o["risk"]) for o in found["openings"]] == [
        ("redirect", "high"),
        ("upnp", "medium"),
        ("upnp", "low"),
    ]
    assert found["openings"][1]["expires_s"] == 600


async def test_unreadable_is_an_error_not_an_empty_list() -> None:
    api = make_api({("uci", "firewall"): "denied"})
    with pytest.raises(OpenWrtResponseError):
        await api.async_read_port_openings()
    api = make_api({("uci", "firewall"): "denied"})
    api._asyncssh_run = AsyncMock(return_value=(-1, "", b""))
    with pytest.raises((OpenWrtResponseError, OpenWrtTimeoutError)):
        await api.async_read_port_openings()


# --- the route --------------------------------------------------------------------


def make_entry(entry_id: str, api: Any, *, gateway: bool = True) -> SimpleNamespace:
    wan = {"wan_found": gateway, "connected": gateway, "proto": "pppoe"}
    data = SimpleNamespace(
        router_info={"hostname": f"router-{entry_id}"},
        wan_status=wan if gateway else {"wan_found": False},
        clients=[],
        dhcp_leases={
            "02:00:00:00:00:20": {"ip": "192.168.1.20", "hostname": "beispiel-nas"}
        },
        arp_table={},
    )
    return SimpleNamespace(
        entry_id=entry_id,
        title=f"Router {entry_id}",
        data={"host": "192.0.2.1"},
        options={},
        state=ConfigEntryState.LOADED,
        runtime_data=SimpleNamespace(coordinator=SimpleNamespace(api=api, data=data)),
    )


def make_hass(*entries: SimpleNamespace) -> MagicMock:
    hass = MagicMock()
    hass.data = {_PANEL_ACCESS_KEY: {"a": True}}
    hass.config_entries.async_entries.return_value = list(entries)
    return hass


async def get(hass: Any, *, admin: bool = True, **query: str) -> Any:
    request = MagicMock()
    request.app = {KEY_HASS: hass}
    request.query = query
    request.get = {KEY_HASS_USER: SimpleNamespace(is_admin=admin, id="u")}.get
    return await views.OpenWrtPortOpeningsView().get(request)


def counting_api(result: Any) -> SimpleNamespace:
    mock = (
        AsyncMock(side_effect=result)
        if isinstance(result, Exception)
        else AsyncMock(return_value=result)
    )
    return SimpleNamespace(async_read_port_openings=mock)


RAW = {
    "interfaces": [LAN, WAN],
    "firewall": uci(*DEFAULTS, forward()),
    "upnpd": None,
    "upnp_rules": None,
}


async def test_route_reads_the_internet_router_only_and_names_devices() -> None:
    gateway, ap = counting_api(RAW), counting_api(RAW)
    hass = make_hass(make_entry("a", gateway), make_entry("b", ap, gateway=False))
    response = await get(hass)
    assert response.headers["Cache-Control"] == "no-store"
    (router,) = json.loads(response.body)["routers"]
    assert (router["name"], router["state"]) == ("Router a", "ok")
    assert router["openings"][0]["device"]["hostname"] == "beispiel-nas"
    ap.async_read_port_openings.assert_not_awaited()


async def test_route_is_for_administrators_even_if_the_panel_is_open() -> None:
    api = counting_api(RAW)
    hass = make_hass(make_entry("a", api))
    assert (await get(hass, admin=False)).status == 403
    api.async_read_port_openings.assert_not_awaited()
    hass.data[_PANEL_VIEW_DISABLED_KEY] = True
    assert (await get(hass)).status == 410


async def test_route_keeps_the_answer_and_reads_again_on_request(monkeypatch) -> None:
    clock = [1000.0]
    monkeypatch.setattr(views.time, "monotonic", lambda: clock[0])
    api = counting_api(RAW)
    hass = make_hass(make_entry("a", api))
    read = api.async_read_port_openings
    await get(hass)
    await get(hass)
    await get(hass, refresh="1")  # within five seconds: still one read
    assert read.await_count == 1
    clock[0] += 6
    await get(hass)
    assert read.await_count == 1
    await get(hass, refresh="1")
    assert read.await_count == 2
    clock[0] += views.KEEP_S
    await get(hass)
    assert read.await_count == 3


@pytest.mark.parametrize(
    ("error", "state"),
    [
        (OpenWrtResponseError("x"), "unreadable"),
        (OpenWrtTimeoutError("x"), "unreachable"),
    ],
)
async def test_route_says_when_it_does_not_know(error: Exception, state: str) -> None:
    hass = make_hass(make_entry("a", counting_api(error)))
    (router,) = json.loads((await get(hass)).body)["routers"]
    assert router["state"] == state
    assert router["openings"] == []


async def test_route_without_an_internet_router() -> None:
    hass = make_hass(make_entry("b", counting_api(RAW), gateway=False))
    assert json.loads((await get(hass)).body) == {"routers": []}


DHCP_WAN = {
    "interface": "wan",
    "proto": "dhcp",
    "ipv4-address": [{"address": "192.168.178.2", "mask": 24}],
}
WAN6 = {"interface": "wan6", "proto": "dhcpv6", "up": False, "autostart": True}


@pytest.mark.parametrize(
    ("interfaces", "state"),
    [
        ([], "unknown"),
        ([LAN], "off"),
        ([LAN, DHCP_WAN], "not_set"),
        ([LAN, DHCP_WAN, {**WAN6, "autostart": False}], "not_set"),
        ([LAN, DHCP_WAN, WAN6], "no_answer"),
        ([LAN, {**DHCP_WAN, "proto": "pppoe"}], "off"),
        (
            [DHCP_WAN, {**WAN6, "ipv6-address": [{"address": "fe80::1"}]}],
            "no_answer",
        ),
        (
            [DHCP_WAN, {**WAN6, "ipv6-address": [{"address": "2606:4700::1"}]}],
            "router_only",
        ),
        (
            [
                {**DHCP_WAN, "proto": "pppoe"},
                {
                    **WAN6,
                    "interface": "wan_6",
                    "ipv6-prefix": [{"address": "2606:4700:1::", "mask": 56}],
                },
            ],
            "on",
        ),
    ],
)
def test_how_far_ipv6_gets(interfaces: list[Any], state: str) -> None:
    assert po.ipv6_state(interfaces) == state


async def test_route_tells_the_internet_address_without_asking(monkeypatch) -> None:
    hass = make_hass(make_entry("a", counting_api(RAW)))
    (router,) = json.loads((await get(hass)).body)["routers"]
    assert router["internet_address"]["ip"] == "8.8.4.4"

    behind = {**RAW, "interfaces": [LAN, DHCP_WAN]}
    hass = make_hass(make_entry("a", counting_api(behind)))
    (router,) = json.loads((await get(hass)).body)["routers"]
    assert router["internet_address"] is None

    known = {"ip": "8.8.8.8", "checked_at": 5}
    watch = SimpleNamespace(public_address=lambda: known)
    monkeypatch.setattr(views, "address_watch", lambda *_: watch)
    hass = make_hass(make_entry("a", counting_api(behind)))
    (router,) = json.loads((await get(hass)).body)["routers"]
    assert router["internet_address"] == known
    assert router["upstream"] == "router"
