"""Replace a broken router: what the new one takes over (replace_model)."""

from __future__ import annotations

from typing import Any

import pytest

from custom_components.openwrt_router import replace_model as rm
from custom_components.openwrt_router.config_snapshot import parse_uci_file

FACTS = rm.Facts(
    lan_ports=("lan1", "lan2", "lan3", "lan4"),
    wan_port="wan",
    protos=frozenset({"dhcp", "dhcpv6", "ppp", "pppoe"}),
    mesh=True,
    sae=True,
    release="25.12.7",
    model="New Router",
)

NEW = {
    "system": """
config system
	option hostname 'OpenWrt'
	option timezone 'GMT0'
	option compat_version '1.2'

config led 'led_wan'
	option name 'wan'
	option dev 'wan'
""",
    "network": """
config interface 'loopback'
	option device 'lo'
	option proto 'static'
	list ipaddr '127.0.0.1/8'

config globals 'globals'
	option ula_prefix 'fd00:1::/48'

config device
	option name 'br-lan'
	option type 'bridge'
	list ports 'lan1'
	list ports 'lan2'
	list ports 'lan3'
	list ports 'lan4'

config device
	option name 'wan'
	option macaddr '02:00:00:00:00:99'

config interface 'lan'
	option device 'br-lan'
	option proto 'static'
	list ipaddr '192.168.1.1/24'

config interface 'wan'
	option device 'wan'
	option proto 'dhcp'
""",
    "wireless": """
config wifi-device 'radio0'
	option type 'mac80211'
	option path 'platform/new0'
	option band '2g'
	option channel '1'
	option htmode 'HE20'
	option disabled '1'

config wifi-iface 'default_radio0'
	option device 'radio0'
	option network 'lan'
	option mode 'ap'
	option ssid 'OpenWrt'
	option encryption 'none'

config wifi-device 'radio1'
	option type 'mac80211'
	option path 'platform/new1'
	option band '5g'
	option channel '36'
	option htmode 'HE80'
	option disabled '1'
""",
    "dhcp": """
config dnsmasq
	option resolvfile '/tmp/resolv.conf.d/resolv.conf.auto'

config dhcp 'lan'
	option interface 'lan'
	option start '100'
	option limit '150'

config odhcpd 'odhcpd'
	option maindhcp '0'
""",
    "firewall": """
config defaults
	option input 'REJECT'
""",
}

GATEWAY = {
    "system": """
config system
	option hostname 'gateway'
	option timezone 'CET-1CEST,M3.5.0,M10.5.0/3'
	option zonename 'Europe/Berlin'
	option compat_version '1.0'
""",
    "network": """
config globals 'globals'
	option ula_prefix 'fd00:2::/48'

config device
	option name 'br-lan'
	option type 'bridge'
	list ports 'eth0'
	list ports 'eth1'

config device
	option name 'br-guest'
	option type 'bridge'
	option bridge_empty '1'

config interface 'lan'
	option device 'br-lan'
	option proto 'static'
	option ipaddr '192.0.2.1'
	option netmask '255.255.255.0'

config interface 'wan'
	option device 'eth4.7'
	option proto 'pppoe'
	option username 'user@example'
	option password 'pppoe-Secret'
	option macaddr '02:00:00:00:00:04'

config interface 'guest'
	option device 'br-guest'
	option proto 'static'
	option ipaddr '198.51.100.1'
	option netmask '255.255.255.0'

config interface 'wg0'
	option proto 'wireguard'
	option private_key 'wg-Secret'

config wireguard_wg0
	option public_key 'abc'

config route
	option interface 'lan'
	option target '203.0.113.0/24'
""",
    "wireless": """
config wifi-device 'radio0'
	option path 'pci/old5'
	option hwmode '11a'
	option channel '100'
	option htmode 'VHT160'
	option country 'DE'
	option txpower '23'

config wifi-device 'radio1'
	option path 'pci/old2'
	option hwmode '11g'
	option channel '6'
	option country 'DE'

config wifi-device 'radio2'
	option path 'pci/old6'
	option band '6g'
	option channel '37'

config wifi-iface 'home5'
	option device 'radio0'
	option network 'lan'
	option mode 'ap'
	option ssid 'Home'
	option encryption 'sae-mixed'
	option key 'wifi-Secret'
	option macaddr '02:00:00:00:00:05'
	option ieee80211r '1'

config wifi-iface 'home2'
	option device 'radio1'
	option network 'lan'
	option mode 'ap'
	option ssid 'Home'
	option key 'wifi-Secret'
	option encryption 'psk2'

config wifi-iface 'fast'
	option device 'radio2'
	option network 'lan'
	option mode 'ap'
	option ssid 'Fast'
	option encryption 'sae'
	option key 'x'
""",
    "dhcp": """
config dnsmasq
	option domain 'home'
	option resolvfile '/tmp/resolv.conf.auto'

config dhcp 'lan'
	option interface 'lan'
	option start '50'
	option limit '100'

config host
	option name 'printer'
	option mac '02:00:00:00:00:10'
	option ip '192.0.2.10'
""",
    "firewall": """
config defaults
	option input 'REJECT'
	option flow_offloading '1'
	option flow_offloading_hw '1'

config redirect
	option name 'Web'
	option src 'wan'
	option src_dport '443'

config include
	option path '/etc/firewall.user'
""",
    "ddns": """
config service 'home'
	option enabled '1'
	option password 'ddns-Secret'
""",
    "adblock": """
config adblock 'global'
	option enabled '1'
""",
    "dropbear": """
config dropbear
	option Port '22'
""",
    "luci": """
config core 'main'
	option lang 'auto'
""",
}

AP = {
    **GATEWAY,
    "network": """
config device
	option name 'br-lan'
	option type 'bridge'
	option vlan_filtering '1'
	list ports 'lan1'
	list ports 'lan5'
	list ports 'wan'

config bridge-vlan
	option device 'br-lan'
	option vlan '1'
	list ports 'lan1:u*'
	list ports 'wan:t'

config bridge-vlan
	option device 'br-lan'
	option vlan '30'
	list ports 'lan5:u*'
	list ports 'wan:t'

config interface 'lan'
	option device 'br-lan.1'
	option proto 'static'
	option ipaddr '192.0.2.5'
	option netmask '255.255.255.0'
	option gateway '192.0.2.1'
	list dns '192.0.2.1'

config interface 'iot'
	option device 'br-lan.30'
	option proto 'none'
""",
}


def configs(texts: dict[str, str]) -> dict[str, Any]:
    return {name: parse_uci_file(text) for name, text in texts.items()}


def plan(old: dict[str, str], host: str = "192.0.2.1", **more: Any) -> rm.Takeover:
    new = more.pop("new", NEW)
    facts = more.pop("facts", FACTS)
    return rm.plan_takeover(configs(old), configs(new), facts, host, **more)


def items(result: rm.Takeover) -> dict[str, tuple[str, tuple[str, ...]]]:
    return {i.code: (i.state, i.names) for i in result.items}


def devices(config: rm.Config) -> dict[str, dict[str, Any]]:
    return {s["name"]: s for s in config.values() if s[".type"] == "device"}


def ifaces(config: rm.Config) -> dict[str, dict[str, Any]]:
    return {n: s for n, s in config.items() if s[".type"] == "interface"}


# --- a main router of another model ------------------------------------------------


def test_the_networks_move_to_the_sockets_of_the_new_router() -> None:
    result = plan(GATEWAY)
    assert result.block is None
    network = result.configs["network"]
    found = devices(network)
    assert found["br-lan"]["ports"] == ["lan1", "lan2", "lan3", "lan4"]
    assert found["br-guest"]["bridge_empty"] == "1"
    # the VLAN of the provider moves along, the MAC address does not
    wan = ifaces(network)["wan"]
    assert (wan["device"], wan["proto"]) == ("wan.7", "pppoe")
    assert (wan["username"], wan["password"]) == ("user@example", "pppoe-Secret")
    assert "macaddr" not in wan
    # what describes the new hardware stays
    assert found["wan"]["macaddr"] == "02:00:00:00:00:99"
    assert set(ifaces(network)) == {"loopback", "lan", "wan", "guest", "wg0"}
    assert ifaces(network)["lan"]["ipaddr"] == "192.0.2.1"
    kinds = [s[".type"] for s in network.values()]
    assert kinds.count("route") == 1
    assert kinds.count("wireguard_wg0") == 1
    assert (result.address, result.gateway, result.ports_matter) == ("192.0.2.1", True, False)


def test_wifi_goes_by_band_not_by_the_number_of_the_radio() -> None:
    result = plan(GATEWAY)
    wireless = result.configs["wireless"]
    assert wireless["home5"]["device"] == "radio1"
    assert wireless["home2"]["device"] == "radio0"
    five, two = wireless["radio1"], wireless["radio0"]
    assert (five["path"], five["htmode"], five["channel"], five["country"]) == (
        "platform/new1",
        "HE80",
        "100",
        "DE",
    )
    assert "txpower" not in five
    assert "disabled" not in five
    assert "disabled" not in two
    assert "macaddr" not in wireless["home5"]
    assert wireless["home5"]["key"] == "wifi-Secret"
    assert "default_radio0" not in wireless
    assert "fast" not in wireless
    assert result.access_points == 2
    found = items(result)
    assert found["wifi"] == ("taken", ("Home",))
    assert found["band_missing"] == ("missing", ("6g",))
    assert found["wifi_missing"] == ("missing", ("Fast",))


def test_the_rest_and_what_is_named_as_missing() -> None:
    result = plan(GATEWAY, files=("etc/dropbear/authorized_keys", "etc/crontabs/root"))
    system = [s for s in result.configs["system"].values() if s[".type"] == "system"][0]
    assert (system["hostname"], system["zonename"]) == ("gateway", "Europe/Berlin")
    assert system["compat_version"] == "1.2"  # says which hardware layout it is
    assert "led_wan" in result.configs["system"]
    dhcp = result.configs["dhcp"]
    dns = [s for s in dhcp.values() if s[".type"] == "dnsmasq"][0]
    assert dns["domain"] == "home"
    assert dns["resolvfile"] == "/tmp/resolv.conf.d/resolv.conf.auto"
    assert "odhcpd" in dhcp
    defaults = [s for s in result.configs["firewall"].values() if s[".type"] == "defaults"][0]
    assert defaults["flow_offloading"] == "1"
    assert "flow_offloading_hw" not in defaults
    found = items(result)
    assert found["package"] == ("missing", ("wireguard-tools", "ddns-scripts"))
    assert found["other_configs"] == ("missing", ("adblock",))
    assert found["port_forwards"] == ("taken", ("Web",))
    assert found["fixed_addresses"] == ("taken", ("printer",))
    for code in ("access", "ssh_keys", "cron", "firewall_files", "hardware_offload"):
        assert found[code][0] == "missing", code
    # what a person has to do comes first
    states = [i.state for i in result.items]
    assert states == sorted(states, key=["missing", "changed", "taken"].index)
    assert set(result.configs) == {"system", "network", "wireless", "dhcp", "firewall"}


def test_no_password_is_in_the_preview() -> None:
    result = plan(GATEWAY)
    assert "Secret" not in repr(result)
    assert "Secret" not in repr(result.items)


def test_an_extra_package_is_taken_over_when_it_is_installed() -> None:
    result = plan(GATEWAY, new={**NEW, "ddns": "config ddns 'global'\n\toption x '1'\n"})
    assert result.configs["ddns"]["home"]["password"] == "ddns-Secret"
    assert items(result)["extra"] == ("taken", ("ddns-scripts",))


# --- an access point with VLANs ------------------------------------------------------


def test_an_access_point_with_vlans() -> None:
    result = plan(AP, "192.0.2.5")
    network = result.configs["network"]
    assert set(ifaces(network)) == {"loopback", "lan", "iot"}
    vlans = {s["vlan"]: s["ports"] for s in network.values() if s[".type"] == "bridge-vlan"}
    # lan5 does not exist: its job goes to the first free socket
    assert vlans == {"1": ["lan1:u*", "wan:t"], "30": ["lan2:u*", "wan:t"]}
    assert devices(network)["br-lan"]["ports"] == ["lan1", "lan2", "wan"]
    assert result.ports_matter
    assert {(p.old, p.new) for p in result.ports} == {
        ("lan1", "lan1"),
        ("lan5", "lan2"),
        ("wan", "wan"),
    }
    assert not result.gateway


def test_the_administrator_chooses_the_sockets() -> None:
    result = plan(AP, "192.0.2.5", ports={"lan5": "lan4", "lan1": None})
    vlans = {
        s["vlan"]: s["ports"]
        for s in result.configs["network"].values()
        if s[".type"] == "bridge-vlan"
    }
    assert vlans == {"1": ["wan:t"], "30": ["lan4:u*", "wan:t"]}
    assert items(result)["socket_missing"] == ("missing", ("lan1",))


@pytest.mark.parametrize("ports", [{"lan1": "lan9"}, {"lan1": "lan3", "lan5": "lan3"}])
def test_a_choice_that_cannot_work(ports: dict[str, str | None]) -> None:
    result = plan(AP, "192.0.2.5", ports=ports)
    assert (result.block, result.configs) == ("bad_ports", {})


def test_a_plain_access_point_uses_the_internet_socket_too() -> None:
    old = {
        **GATEWAY,
        "network": """
config device
	option name 'br-lan'
	option type 'bridge'
	list ports 'lan1'
	list ports 'wan'

config interface 'lan'
	option device 'br-lan'
	option proto 'dhcp'
""",
    }
    result = plan(old, "192.0.2.5")
    found = devices(result.configs["network"])["br-lan"]
    assert found["ports"] == ["lan1", "lan2", "lan3", "lan4", "wan"]
    assert set(ifaces(result.configs["network"])) == {"loopback", "lan"}
    assert result.address is None
    assert items(result)["address_by_dhcp"][0] == "changed"


def test_a_router_from_the_time_of_the_old_switch() -> None:
    old = {
        **GATEWAY,
        "network": """
config interface 'lan'
	option type 'bridge'
	option ifname 'eth0.1'
	option proto 'static'
	option ipaddr '192.0.2.1'
	option netmask '255.255.255.0'

config interface 'wan'
	option ifname 'eth0.2'
	option proto 'dhcp'

config interface 'guest'
	option type 'bridge'
	option ifname 'eth0.3'
	option proto 'static'
	option ipaddr '198.51.100.1'

config switch
	option name 'switch0'

config switch_vlan
	option vlan '1'
	option ports '1 2 6t'

config switch_vlan
	option vlan '2'
	option ports '0 6t'

config switch_vlan
	option vlan '3'
	option ports '3 6t'
""",
    }
    result = plan(old)
    network = result.configs["network"]
    assert devices(network)["br-lan"]["ports"] == ["lan1", "lan2", "lan3", "lan4"]
    assert ifaces(network)["lan"]["device"] == "br-lan"
    assert ifaces(network)["wan"]["device"] == "wan"  # not wan.2
    assert ifaces(network)["guest"]["device"] == "br-guest"
    assert not any(s[".type"].startswith("switch") for s in network.values())
    assert "ifname" not in str(network)
    found = items(result)
    assert found["old_switch"][0] == "missing"
    assert found["wifi_only"] == ("missing", ("guest",))


def test_the_provider_vlan_beside_an_old_switch() -> None:
    old = {
        **GATEWAY,
        "network": """
config device
	option name 'br-lan'
	option type 'bridge'
	list ports 'eth0.1'

config interface 'lan'
	option device 'br-lan'
	option proto 'static'
	option ipaddr '192.0.2.1'

config interface 'wan'
	option device 'eth0.2'
	option proto 'dhcp'

config switch_vlan
	option vlan '1'

config switch_vlan
	option vlan '2'
""",
    }
    network = plan(old).configs["network"]
    # the internet socket must never end up in the home network
    assert devices(network)["br-lan"]["ports"] == ["lan1", "lan2", "lan3", "lan4"]
    assert ifaces(network)["wan"]["device"] == "wan"
    tagged = {**old, "network": old["network"].replace("eth0.2", "eth1.7")}
    assert ifaces(plan(tagged).configs["network"])["wan"]["device"] == "wan.7"


def test_dsl_is_named() -> None:
    old = {**GATEWAY, "network": GATEWAY["network"].replace("eth4.7", "dsl0.7") + "\nconfig dsl 'dsl'\n\toption annex 'b'\n"}
    result = plan(old)
    assert items(result)["dsl_modem"][0] == "missing"
    assert "device" not in ifaces(result.configs["network"])["wan"]


# --- when it is not possible -----------------------------------------------------------


def test_blocks() -> None:
    old_release = rm.Facts(("lan1",), "wan", frozenset(), False, False, "19.07.10")
    assert plan(GATEWAY, facts=old_release).block == "new_too_old"
    assert plan({"system": GATEWAY["system"]}).block == "backup_incomplete"
    assert plan(GATEWAY, new=GATEWAY).block == "already_there"


def test_own_networks_of_the_new_router_are_named() -> None:
    new = {**NEW, "wireless": NEW["wireless"].replace("'OpenWrt'", "'Workshop'")}
    assert items(plan(GATEWAY, new=new))["replaced_wifi"] == ("changed", ("Workshop",))


def test_a_mesh_needs_its_package() -> None:
    old = {
        **GATEWAY,
        "wireless": GATEWAY["wireless"]
        + "\nconfig wifi-iface 'mesh'\n\toption device 'radio0'\n\toption mode 'mesh'\n\toption mesh_id 'link'\n",
    }
    without = rm.Facts(("lan1",), "wan", FACTS.protos, False, True, "25.12.7")
    assert "wpad-mesh-mbedtls" in items(plan(old, facts=without))["package"][1]
    assert "link" in items(plan(old))["wifi"][1]


# --- text and hardware ----------------------------------------------------------------


def test_the_written_file_reads_back_the_same() -> None:
    config = configs({"wireless": "config wifi-iface 'a'\n\toption key 'x'\n\nconfig wifi-iface\n\tlist l 'b'\n"})["wireless"]
    config["a"]["key"] = "it's $(reboot) \"\\ `x`\nsecond"
    again = parse_uci_file(rm.render_uci(config))
    assert again["a"]["key"] == config["a"]["key"]
    assert again["@wifi-iface[1]"]["l"] == ["b"]


@pytest.mark.parametrize(
    "config",
    [
        {"a b": {".type": "x"}},
        {"a": {".type": "x'y"}},
        {"a": {".type": "x", "o'p": "1"}},
        {"a": {".type": "x", "o": "\0"}},
    ],
)
def test_nothing_odd_is_written(config: rm.Config) -> None:
    with pytest.raises(ValueError):
        rm.render_uci(config)


def test_every_planned_config_can_be_written_and_read() -> None:
    for old in (GATEWAY, AP):
        for name, config in plan(old, "192.0.2.5").configs.items():
            again = parse_uci_file(rm.render_uci(config))
            assert len(again) == len(config), name


def test_hardware_from_board_json() -> None:
    facts = rm.read_facts(
        {
            "model": {"id": "x,y", "name": "Box"},
            "network": {"lan": {"ports": ["lan1", "lan2"]}, "wan": {"device": "eth1"}},
        },
        "25.12.7",
        ["dhcp"],
        ["sae"],
    )
    assert (facts.lan_ports, facts.wan_port) == (("lan1", "lan2"), "eth1")
    assert (facts.mesh, facts.sae, facts.model) == (False, True, "Box")
    odd = rm.read_facts({"network": []}, "", [], [])
    assert (odd.lan_ports, odd.wan_port) == ((), None)


def test_a_new_router_is_recognised() -> None:
    assert rm.looks_new(configs(NEW))
    assert not rm.looks_new(configs(GATEWAY))


# --- the start file ---------------------------------------------------------------------


def test_the_start_file_of_a_main_router() -> None:
    start = rm.plan_start(configs(GATEWAY), "192.0.2.1")
    assert start == rm.Start("192.0.2.1", "255.255.255.0", None, (), True)
    script = rm.start_script(start)
    assert "192.0.2.1" in script
    assert "dhcp" not in script
    assert "Secret" not in script


def test_the_start_file_of_an_access_point() -> None:
    old = {**AP, "dhcp": "config dhcp 'lan'\n\toption interface 'lan'\n\toption ignore '1'\n"}
    start = rm.plan_start(configs(old), "192.0.2.5")
    assert start == rm.Start("192.0.2.5", "255.255.255.0", "192.0.2.1", ("192.0.2.1",), False)
    script = rm.start_script(start)
    assert "dhcp.lan.ignore='1'" in script
    assert "network.lan.gateway='192.0.2.1'" in script


def test_no_start_file_when_the_address_is_not_known() -> None:
    by_dhcp = AP["network"].replace("'static'", "'dhcp'")
    assert rm.plan_start(configs({**AP, "network": by_dhcp}), "x") == "address_by_dhcp"
    tagged = AP["network"].replace("lan1:u*", "lan1:t")
    assert rm.plan_start(configs({**AP, "network": tagged}), "192.0.2.5") == "address_tagged"


def test_a_switched_off_program_is_not_named_as_missing() -> None:
    """The Wi-Fi package brings /etc/config/radius along, off as delivered."""
    off = "config radius\n\toption disabled '1'\n\toption auth_port '1812'\n"
    found = items(plan({**GATEWAY, "radius": off}))
    assert found["other_configs"] == ("missing", ("adblock",))
    found = items(plan({**GATEWAY, "radius": off.replace("'1'\n", "'0'\n", 1)}))
    assert found["other_configs"] == ("missing", ("adblock", "radius"))
