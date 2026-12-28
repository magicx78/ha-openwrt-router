#!/usr/bin/env python3
"""Test remote_shell.py on real OpenWrt in a virtual machine.

Adds a device to a WireGuard tunnel, switches the tunnel, the DDNS service and a
port forward off and on, makes, changes and removes port forwards, over the router's SSH server with the commands Home Assistant uses and over
ubus, and looks at what the router then reports. The DDNS provider is a small
web server in the simulated internet. Packages come from the official server:
this script passes the machine's requests on, the machine itself has no
connection to the outside. No real router is touched.

Needs root, qemu-system-x86_64, /dev/net/tun and ``pip install pyroute2``:

    sudo python3 scripts/openwrt_vm_remote_test.py [--image openwrt-….img]

Exit code 0 when every check passed.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path
from typing import Any

import openwrt_vm_firmware_test as fwt
import openwrt_vm_test as vmt
from pyroute2 import netns

SHELL_MODULE = (
    Path(__file__).resolve().parent.parent
    / "custom_components/openwrt_router/remote_shell.py"
)
ROUTER = "198.51.100.1"
NAME = "beispiel.test"
PACKAGES = "kmod-wireguard luci-proto-wireguard ddns-scripts"
# Exit code 0 when the running connection still works after ten seconds.
LASTING_CLIENT = """
import socket, sys, time
s = socket.create_connection((sys.argv[1], 8080), 3); s.settimeout(3); end = time.time() + 10
while time.time() < end: s.sendall(b"x"); assert s.recv(9); time.sleep(.2)
"""
FORWARD_CLIENT = vmt.TCP_CLIENT.replace("80)", "8080)")


def _shell() -> Any:
    spec = importlib.util.spec_from_file_location("remote_shell", SHELL_MODULE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class Provider(fwt.Relay):
    """The relay, and a DDNS provider on ``/ddns``."""

    accept = True
    updates = 0

    def do_GET(self) -> None:
        if not self.path.startswith("/ddns"):
            self._pass_on()
            return
        Provider.updates += 1
        data = b"OK\n" if Provider.accept else b"KO\n"
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class RemoteChecks(vmt.Checks):
    """The three services, each off and on."""

    def ssh(self, command: str) -> int:
        """Exit code of one command over SSH."""
        out = self.vm.over_ssh(f"( {command} ) >/dev/null 2>&1; echo rc=$?")
        return int(out.rpartition("rc=")[2])

    def wait(self, name: str, ask: Any, want: object, seconds: int = 30) -> None:
        end = time.monotonic() + seconds
        while (got := ask()) != want and time.monotonic() < end:
            time.sleep(1)
        self.expect(name, got, want)

    # --- WireGuard

    def tunnel(self) -> tuple[bool, bool]:
        """(up, autostart) as Home Assistant reads it."""
        # empty while netifd starts
        dump = json.loads(
            self.vm.sh("ubus call network.interface dump 2>/dev/null") or "{}"
        )
        for row in dump.get("interface", ()):
            if row["interface"] == "wg0":
                return row["up"], row["autostart"]
        return False, False

    def wireguard(self) -> None:
        vm, shell = self.vm, self.shell
        for line in (
            "uci set network.wg0=interface",
            "uci set network.wg0.proto=wireguard",
            'uci set network.wg0.private_key="$(wg genkey)"',
            "uci add_list network.wg0.addresses=203.0.113.1/24",
            "uci commit network",
            # netifd learns the new protocol only when it starts
            "service network restart >/dev/null 2>&1",
        ):
            vm.sh(line)
        self.wait("tunnel runs", self.tunnel, (True, True), 60)
        vm.sh("sleep 5")
        self.expect("down over SSH", self.ssh(shell.tunnel_command("wg0", False)), 0)
        self.wait("off: down, no autostart", self.tunnel, (False, False))
        vm.sh("service network reload >/dev/null 2>&1; sleep 5")
        self.expect("off stays off after a reload", self.tunnel(), (False, False))
        self.expect("up over SSH", self.ssh(shell.tunnel_command("wg0", True)), 0)
        self.wait("on again", self.tunnel, (True, True))
        vm.sh("ubus call network.interface.wg0 down")
        vm.power_cycle()
        self.wait("a restart brings it back", self.tunnel, (True, True), 90)
        self.devices()
        vm.sh("uci set network.wg0.private_key=falsch; uci commit network")
        vm.sh("service network reload >/dev/null 2>&1")
        self.wait("broken: down, but autostart", self.tunnel, (False, True), 60)

    def allowed(self) -> set[str]:
        """The networks the running tunnel lets in."""
        return set(self.vm.sh("wg show wg0 allowed-ips | cut -f2-").split())

    def devices(self) -> None:
        """A new device: added, survives everything, removed."""
        vm, shell = self.vm, self.shell
        phone = "xTIBA5rboUvnH4htodjb6e697QjLERt1NAB4mZqp8Dg="
        spare = "gN61RkIlcePhQFWcTV5GrDFMqkvWDsXoXx5BcSUnwEw="
        old = "TrMvSoP4jYQlY6RIzBgbssQqY3vxI2Pi+y71lOWWXX0="
        for line in (
            "uci add network wireguard_wg0",
            f"uci set network.@wireguard_wg0[0].public_key={old}",
            "uci add_list network.@wireguard_wg0[0].allowed_ips=203.0.113.2/32",
            "uci add network wireguard_wg0",
            "uci set network.@wireguard_wg0[1].disabled=1",
            f"uci set network.@wireguard_wg0[1].public_key={spare}",
            "uci add_list network.@wireguard_wg0[1].allowed_ips=203.0.113.3/32",
            "uci commit network; ifup wg0",
        ):
            vm.sh(line)
        self.wait("the old peer runs", self.allowed, {"203.0.113.2/32"}, 60)
        facts = vm.over_ssh(shell.tunnel_facts_command("wg0")).split()
        key = vm.sh("wg show wg0 public-key")
        self.expect("facts: key", facts[0], key)
        self.expect(
            "facts: also the peer that is off",
            {w.strip("'") for w in facts[2:]},
            {"203.0.113.2/32", "203.0.113.3/32"},
        )
        secret = vm.sh("uci get network.wg0.private_key")
        self.expect("facts: no private key", secret in " ".join(facts), False)

        self.one_by_one(old, spare, secret)

        section = shell.PEER_SECTION_PREFIX + "0123abcd"
        name = "Handy von Zoë & Co (neu)"

        def add(address: str) -> int:
            return self.ssh(
                shell.add_peer_command("wg0", section, phone, address, name)
            )

        for taken in ("203.0.113.2", "203.0.113.3"):
            self.expect("a taken address is refused", add(taken), 10)
        vm.sh("uci set network.wg0.mtu=1400")
        self.expect("somebody's unsaved change stops it", add("203.0.113.4"), 9)
        vm.sh("uci revert network")
        self.expect("nothing was saved", vm.sh(f"uci -q get network.{section}"), "")
        both = {"203.0.113.2/32", "203.0.113.4/32"}
        started = vm.sh("ubus call network.interface.wg0 status | grep uptime")
        self.expect("added over SSH", add("203.0.113.4"), 0)
        self.expect("in at once", self.allowed(), both)
        print(
            "     uptime:",
            started,
            vm.sh("ubus call network.interface.wg0 status | grep uptime"),
        )
        got = vm.sh(f"uci get network.{section}.description")
        self.expect("the name arrives", got, name)
        vm.sh("reload_config; sleep 8")
        self.expect("still in after a reload", self.allowed(), both)
        vm.power_cycle()
        self.wait("still in after a restart", self.allowed, both, 90)
        remove = shell.remove_peer_command("wg0", section)
        self.expect("removed over SSH", self.ssh(remove), 0)
        self.expect("out at once", self.allowed(), {"203.0.113.2/32"})
        self.expect("a second time: not there", self.ssh(remove), 11)
        self.expect("added while up", add("203.0.113.4"), 0)
        self.ssh(shell.tunnel_command("wg0", False))
        self.wait("tunnel off", self.tunnel, (False, False))
        self.expect("adding needs the tunnel", add("203.0.113.5"), 1)
        self.expect("removing does not", self.ssh(remove), 0)
        self.ssh(shell.tunnel_command("wg0", True))
        self.wait("only the old one", self.allowed, {"203.0.113.2/32"}, 30)

    def one_by_one(self, first: str, second: str, secret: str) -> None:
        """Each peer off and on, with everything a peer can have."""
        vm, shell = self.vm, self.shell
        psk = vm.sh("wg genpsk")
        for line in (
            "uci set network.@wireguard_wg0[0].description='Zweites Haus'",
            f"uci set network.@wireguard_wg0[0].preshared_key={psk}",
            "uci add_list network.@wireguard_wg0[0].allowed_ips=192.168.77.0/24",
            "uci set network.@wireguard_wg0[0].route_allowed_ips=1",
            "uci set network.@wireguard_wg0[0].endpoint_host=198.51.100.9",
            "uci set network.@wireguard_wg0[0].endpoint_port=51999",
            "uci set network.@wireguard_wg0[0].persistent_keepalive=25",
            "uci commit network; ifdown wg0; sleep 2; ifup wg0",
        ):
            vm.sh(line)
        full = {"203.0.113.2/32", "192.168.77.0/24"}
        self.wait("a peer with everything runs", self.allowed, full, 60)
        listed = vm.over_ssh(shell.peers_command())
        self.expect("list: both peers", listed.count("=wireguard_wg0"), 2)
        self.expect("list: names", "description='Zweites Haus'" in listed, True)
        self.expect("list: off is said", listed.count(".disabled='1'"), 1)
        self.expect("list: no secret", secret in listed or psk in listed, False)

        def state() -> str:
            """The peer as the router runs it, and its route."""
            line = vm.sh(f"wg show wg0 dump | grep -F '{first}'").split()
            return " ".join([*line[1:4], *line[7:]])

        def route() -> str:
            return vm.sh("ip route show 192.168.77.0/24 | cut -d' ' -f1-3")

        def switch(key: str, on: bool) -> int:
            return self.ssh(shell.peer_command("wg0", key, on))

        before = state()
        self.expect("it has its secret", before.startswith(psk), True)
        self.expect("it has its route", route(), "192.168.77.0/24 dev wg0")
        self.expect("one peer off", switch(first, False), 0)
        self.expect("out at once", self.allowed(), set())
        self.expect("a second time is fine", switch(first, False), 0)
        self.expect("the other peer on", switch(second, True), 0)
        self.expect("only that one is in", self.allowed(), {"203.0.113.3/32"})
        vm.sh("reload_config; sleep 8")
        self.expect("so also after a reload", self.allowed(), {"203.0.113.3/32"})
        vm.power_cycle()
        self.wait("and after a restart", self.allowed, {"203.0.113.3/32"}, 90)
        self.expect("no route for the one that is off", route(), "")
        self.expect("on again", switch(first, True), 0)
        self.expect("as it was", state(), before)
        self.expect("with its route", route(), "192.168.77.0/24 dev wg0")
        self.expect("the other off again", switch(second, False), 0)
        self.expect("only the first", self.allowed(), full)
        twin = "uci {} network.@wireguard_wg0[1].allowed_ips=203.0.113.2"
        vm.sh(f"{twin.format('add_list')}; uci commit network")
        self.expect("same address as a running one", switch(second, True), 10)
        self.expect("that one keeps it", self.allowed(), full)
        self.expect("first off, then on", switch(first, False), 0)
        self.expect("now it may", switch(second, True), 0)
        self.expect("the way back is refused", switch(first, True), 10)
        self.expect("until the other is off", switch(second, False), 0)
        self.expect("first on again", switch(first, True), 0)
        self.expect("all its networks", self.allowed(), full)
        vm.sh(f"{twin.format('del_list')}; uci commit network")
        self.expect("an unknown key", switch(first[:20][::-1] + first[20:], True), 11)
        vm.sh("uci set network.wg0.mtu=1400")
        self.expect("somebody's unsaved change stops it", switch(first, False), 9)
        vm.sh("uci revert network")
        self.expect("still in", self.allowed(), full)
        bad = "uci set network.@wireguard_wg0[0].endpoint_host"
        vm.sh(f"{bad}=gibt-es-nicht.invalid; uci commit network")
        switch(first, False)
        self.expect("a name nobody knows is an error", switch(first, True), 1)
        self.expect("and it stays off", self.allowed(), set())
        vm.sh(f"{bad}=198.51.100.9; uci commit network")
        self.ssh(shell.tunnel_command("wg0", False))
        self.wait("tunnel off", self.tunnel, (False, False))
        self.expect("on while the tunnel is off", switch(first, True), 0)
        self.ssh(shell.tunnel_command("wg0", True))
        self.wait("counts when it starts", self.allowed, full, 30)
        vm.sh(
            "uci del_list network.@wireguard_wg0[0].allowed_ips=192.168.77.0/24;"
            " uci commit network; ifdown wg0; sleep 2; ifup wg0"
        )
        self.wait("back to before", self.allowed, {"203.0.113.2/32"}, 60)

    # --- DDNS

    def instances(self) -> dict[str, Any]:
        """The updaters as procd lists them."""
        text = self.vm.sh("""ubus call service list '{"name":"ddns"}'""")
        return json.loads(text or "{}").get("ddns", {}).get("instances", {})

    def updater(self, name: str = "probe") -> str:
        """What procd says about the entry: running, ended or none."""
        found = self.instances()
        if name not in found:
            return "none"
        return "running" if found[name].get("running") else "ended"

    def file(self, ending: str) -> bool:
        return self.vm.sh(f"[ -e /var/run/ddns/probe.{ending} ] && echo ja") == "ja"

    def ddns(self) -> None:
        vm, shell = self.vm, self.shell
        vm.sh(f"echo '{ROUTER} {NAME}' >>/etc/hosts; service dnsmasq restart")
        url = f"{fwt.RELAY}/ddns?name=[DOMAIN]&ip=[IP]"
        # like the package's own duckdns.org.json: only an "OK" is an accepted update
        provider = json.dumps({"name": "probe", "ipv4": {"url": url, "answer": "OK"}})
        vm.sh(
            "mkdir -p /usr/share/ddns/custom;"
            f" echo '{provider}' >/usr/share/ddns/custom/probe.json"
        )
        vm.sh("while uci -q delete ddns.@service[0]; do :; done")
        vm.sh("uci set ddns.probe=service")
        for key, value in {
            "enabled": "1",
            "lookup_host": NAME,
            "domain": NAME,
            "username": "x",
            "password": "x",
            "service_name": "probe",
            "ip_source": "network",
            "ip_network": "wan",
            "interface": "wan",
        }.items():
            vm.sh(f"uci set ddns.probe.{key}='{value}'")
        vm.sh("uci commit ddns; service ddns enable; service ddns restart")
        self.wait("updater runs", self.updater, "running")
        self.wait("an accepted update is noted", lambda: self.file("update"), True, 60)
        print("     .err:", repr(vm.sh("cat /var/run/ddns/probe.err")))
        self.expect("the provider was asked", Provider.updates > 0, True)
        self.expect("stop over SSH", self.ssh(shell.ddns_command(False)), 0)
        self.wait("off: procd keeps no instance", self.updater, "none")
        self.expect("start over SSH", self.ssh(shell.ddns_command(True)), 0)
        self.wait("on again", self.updater, "running")
        self.ssh(shell.ddns_command(False))
        vm.sh("ifdown wan; sleep 2; ifup wan")
        self.wait("a new connection starts it again", self.updater, "running", 60)

        vm.sh("uci set ddns.zwei=service")
        for line in vm.sh("uci show ddns.probe | grep '^ddns.probe[.]'").splitlines():
            vm.sh("uci set " + line.replace("ddns.probe.", "ddns.zwei.", 1))
        vm.sh("uci commit ddns; service ddns restart")
        both = lambda: (self.updater(), self.updater("zwei"))  # noqa: E731
        self.wait("two entries run", both, ("running", "running"))
        # procd's own number: pgrep also finds helpers of the updater, or nothing
        # in the moment before the new process has its name
        pid = lambda: self.instances().get("zwei", {}).get("pid")  # noqa: E731
        kept = pid()
        off = shell.ddns_entry_command("probe", False)
        self.expect("one entry off", self.ssh(off), 0)
        self.wait("only that one stopped", both, ("none", "running"))
        self.expect("the other one has a process", kept is not None, True)
        self.expect("the other one was not touched", pid(), kept)
        vm.sh("ifdown wan; sleep 2; ifup wan; sleep 15")
        self.wait("off also with a new connection", both, ("none", "running"), 60)
        self.expect(
            "one entry on", self.ssh(shell.ddns_entry_command("probe", True)), 0
        )
        self.wait("both run again", both, ("running", "running"))
        vm.sh("uci set ddns.zwei.enabled=0")
        self.expect("somebody's unsaved change stops it", self.ssh(off), 9)
        vm.sh("uci revert ddns")
        gone = shell.ddns_entry_command("drei", False)
        self.expect("an entry that is not there", self.ssh(gone), 11)
        self.ssh(shell.ddns_command(False))
        self.wait("all off", both, ("none", "none"))
        self.expect(
            "on for one only", self.ssh(shell.ddns_entry_command("zwei", True)), 0
        )
        self.wait("the other stays off", both, ("none", "running"))
        vm.sh("uci delete ddns.zwei; uci commit ddns; service ddns restart")

        Provider.accept = False
        answer = "cat /var/run/ddns/probe.dat 2>/dev/null"
        self.ssh(shell.ddns_command(False))
        vm.sh("rm -rf /var/run/ddns/*")
        before = Provider.updates
        self.ssh(shell.ddns_command(True))
        self.wait("asked again", lambda: Provider.updates > before, True, 60)
        self.wait("the refusal arrived", lambda: "KO" in vm.sh(answer), True)
        vm.sh("sleep 5")  # time to note it, if it did
        self.expect("a refused update is not noted", self.file("update"), False)
        print("     .err:", repr(vm.sh("cat /var/run/ddns/probe.err")))
        Provider.accept = True

    # --- port forwards

    def reach(self) -> bool:
        """The internet side gets through the port forward."""
        return self._reach(vmt.NET_NS, FORWARD_CLIENT, ROUTER)

    def option(self) -> str:
        return self.vm.sh("uci -q get firewall.@redirect[-1].enabled")

    def firewall(self) -> None:
        vm, shell = self.vm, self.shell
        vm.sh("uci add firewall redirect")
        for option in (
            "name=Probe",
            "src=wan",
            "dest=lan",
            "target=DNAT",
            "proto=tcp",
            "src_dport=8080",
            "dest_ip=192.0.2.11",
            "dest_port=80",
        ):
            vm.sh(f"uci set firewall.@redirect[-1].{option}")
        vm.sh("uci commit firewall; service firewall restart >/dev/null 2>&1")
        self.wait("port forward works", self.reach, True)
        values = json.loads(vm.sh("""ubus call uci get '{"config":"firewall"}'"""))
        cfg = next(
            k for k, v in values["values"].items() if v.get(".type") == "redirect"
        )
        for section in ("@redirect[0]", cfg):
            command = shell.firewall_command(section, False)
            self.expect(f"off over SSH ({section[:4]}…)", self.ssh(command), 0)
            self.wait("closed", self.reach, False)
            command = shell.firewall_command(section, True)
            self.expect("on over SSH", self.ssh(command), 0)
            self.wait("open", self.reach, True)

        client = vm.python(vmt.NET_NS, LASTING_CLIENT, ROUTER)
        time.sleep(2)
        self.ssh(shell.firewall_command(cfg, False))
        lasting = client.wait(30) == 0
        print("     a running connection survives closing:", lasting)
        self.expect("new ones do not get in", self.reach(), False)
        vm.power_cycle()
        vm.sh("sleep 15")
        self.expect(
            "closed also after a restart", (self.reach(), self.option()), (False, "0")
        )

        vm.sh("uci set firewall.@defaults[0].synflood_protect=0")
        command = shell.firewall_command(cfg, True)
        self.expect("somebody's unsaved change stops it", self.ssh(command), 9)
        self.expect("nothing was saved", self.option(), "0")
        vm.sh("uci revert firewall")

        # over ubus, as with a login that may save
        self.over_ubus(cfg, "1")
        self.wait("on over ubus, without a reload of our own", self.reach, True)
        self.over_ubus(cfg, "0")
        self.wait("off over ubus", self.reach, False)

    def forwards(self) -> None:
        """Port forwards made, changed, removed and put back."""
        vm, shell = self.vm, self.shell
        vm.sh("while uci -q delete firewall.@redirect[0]; do :; done")
        vm.sh("uci commit firewall; service firewall restart >/dev/null 2>&1")
        before = vm.sh("uci show firewall | md5sum")
        mode = "ls -l /etc/config/firewall | cut -c1-10"
        kept = vm.sh(mode)
        name = "Zuhause für Zoë & Co (neu)"
        web = {
            "name": f"{name} 8080 TCP",
            "src": "wan",
            "dest": "lan",
            "target": "DNAT",
            "family": "ipv4",
            "proto": ["tcp"],
            "src_dport": "8080",
            "dest_ip": "192.0.2.11",
            "dest_port": "80",
        }
        game = {**web, "name": f"{name} 9000-9002 TCP/UDP", "proto": ["tcp", "udp"]}
        game.update(src_dport="9000-9002", dest_port="7000-7002")
        first, second = "ha_port_0123abcd_0", "ha_port_0123abcd_1"
        both = {first: ("redirect", web), second: ("redirect", game)}

        def show(option: str, section: str = first) -> str:
            return vm.sh(f"uci -q get firewall.{section}.{option}")

        def rules(text: str) -> int:
            return int(vm.sh(f"nft list table inet fw4 | grep -c '{text}'"))

        add = shell.add_forwards_command
        vm.sh("uci set firewall.@defaults[0].synflood_protect=0")
        self.expect("unsaved change: nothing made", self.ssh(add(both)), 9)
        vm.sh("uci revert firewall")
        # a firewall change on trial (fw_shell.py): nobody else writes
        vm.sh("mkdir -p /tmp/ha-firewall/applied")
        self.expect("a trial runs: nothing made", self.ssh(add(both)), 13)
        switch = shell.firewall_command("@rule[0]", False)
        self.expect("a trial runs: no switch", self.ssh(switch), 13)
        vm.sh("echo confirmed >/tmp/ha-firewall/result")
        self.expect("nothing changed so far", vm.sh("uci show firewall | md5sum"), before)
        self.expect("closed before", self.reach(), False)
        self.expect("two made over SSH", self.ssh(add(both)), 0)
        self.wait("open", self.reach, True)
        self.expect("the name arrives", show("name"), web["name"])
        self.expect("a range keeps its order", rules("192.0.2.11:7000-7002") > 0, True)
        vm.sh("rm -rf /tmp/ha-firewall")
        self.expect("a second time: the name is taken", self.ssh(add(both)), 12)

        # one part OpenWrt does not understand: none of it stays
        bad = {**web, "name": "Kaputt", "src_dport": "80 443"}
        third = "ha_port_0123abce_0"
        self.expect("not understood", self.ssh(add({third: ("redirect", bad)})), 1)
        self.expect("nothing of it stays", show("name", third), "")
        self.expect("the others still work", self.reach(), True)
        self.expect("the file keeps its rights", vm.sh(mode), kept)
        self.expect("no copy is left", vm.sh("ls /tmp/tmp.* 2>/dev/null"), "")

        seen = {k: web.get(k, "") for k in (*web, "limit")}
        new = {"name": "Neu", "src_dport": "8081", "proto": ["tcp"], "dest_port": "80"}
        change = shell.change_forward_command
        old = change(first, {**seen, "name": "Anders"}, new, True)
        self.expect("not what was seen: no change", self.ssh(old), 11)
        self.expect("changed", self.ssh(change(first, seen, new, True)), 0)
        self.expect("one protocol, not two", show("proto"), "tcp")
        self.wait("the old port is closed", self.reach, False)
        self.expect("the new one is there", rules("dport 8081") > 0, True)
        now = {**seen, **new}
        broken = change(first, now, {"src_dport": "x"}, True)
        self.expect("a bad change is taken back", self.ssh(broken), 1)
        self.expect("as before", show("src_dport"), "8081")
        self.expect("also in the running rules", rules("dport 8081") > 0, True)
        back = {"name": web["name"], "src_dport": "8080", "src_ip": "203.0.113.0/24"}
        self.expect("limited to a sender", self.ssh(change(first, now, back, True)), 0)
        self.expect("others stay out", self.reach(), False)
        now = {**now, **back}
        free = change(first, now, {"src_ip": None}, True)
        self.expect("and free again", self.ssh(free), 0)
        self.wait("open again", self.reach, True)
        vm.power_cycle()
        self.wait("open after a restart", self.reach, True, 90)

        remove = shell.remove_forwards_command
        gone = {first: {"name": web["name"]}, second: {"name": "Anders"}}
        self.expect("one is not what was seen", self.ssh(remove(gone)), 11)
        self.expect("so both stay", show("name"), web["name"])
        gone[second] = {"name": game["name"], "proto": ["tcp", "udp"]}
        self.expect("both removed", self.ssh(remove(gone)), 0)
        self.wait("closed again", self.reach, False)
        after = vm.sh("uci show firewall | md5sum")
        self.expect("the settings are as before", after, before)
        self.expect("a second time: not there", self.ssh(remove(gone)), 11)

        # an unnamed one, as LuCI makes it
        vm.sh("uci add firewall redirect; uci set firewall.@redirect[0].name=LuCI")
        vm.sh("uci set firewall.@redirect[0].src=wan; uci commit firewall")
        one = remove({"@redirect[0]": {"name": "LuCI", "dest_ip": ""}})
        self.expect("an unnamed one removed", self.ssh(one), 0)
        after = vm.sh("uci show firewall | md5sum")
        self.expect("as before again", after, before)

    def over_ubus(self, section: str, value: str) -> None:
        """uci set and commit in a session of its own."""
        login = json.loads(self.vm.sh("ubus call session create"))
        sid = login["ubus_rpc_session"]
        self.vm.sh(
            "ubus call session grant '"
            + json.dumps(
                {
                    "ubus_rpc_session": sid,
                    "scope": "uci",
                    "objects": [["firewall", "read"], ["firewall", "write"]],
                }
            )
            + "'"
        )
        base = {"config": "firewall", "ubus_rpc_session": sid}
        change = {**base, "section": section, "values": {"enabled": value}}
        for method, args in (("commit", base), ("set", change), ("commit", base)):
            out = self.vm.sh(f"ubus call uci {method} '{json.dumps(args)}' 2>&1")
            self.expect(f"ubus uci {method}", out, "")

    def run(self) -> None:
        self.shell = _shell()
        vm = self.vm
        vm.sh(
            "sed -i 's#https://downloads.openwrt.org#"
            f"{fwt.RELAY}/up#' /etc/apk/repositories.d/*.list"
        )
        out = vm.sh(
            f"apk update >/dev/null 2>&1; apk add {PACKAGES} 2>&1 | tail -1", 300
        )
        self.expect("packages installed", out.startswith("OK"), True)
        print("    ", out)
        self.wireguard()
        self.ddns()
        self.firewall()
        self.forwards()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", type=Path)
    image = parser.parse_args().image or vmt.download()
    for name in vmt.NAMESPACES:
        if name in netns.listnetns():
            netns.remove(name)
    vm: vmt.Vm | None = None
    try:
        vm = vmt.Vm(image)
        vm.setup()
        fwt.Relay = Provider
        fwt._relay()
        checks = RemoteChecks(vm)
        checks.run()
    finally:
        if vm is not None:
            vm.close()
        for name in vmt.NAMESPACES:
            if name in netns.listnetns():
                netns.remove(name)
    print(f"{checks.failed} failed")
    return 1 if checks.failed else 0


if __name__ == "__main__":
    sys.exit(main())
