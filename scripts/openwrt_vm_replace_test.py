#!/usr/bin/env python3
"""Test replace_shell.py and replace_model.py on real OpenWrt.

Boots the official x86-64 image in QEMU as a factory-new router and lets it take
over the tasks of a main router of another model, with simulated radios
(mac80211_hwsim) and a device on the home network that uses the internet. The
commands are exactly those Home Assistant uses, over the router's SSH server.
No real router and no real network is touched.

Needs root, qemu-system-x86_64, /dev/net/tun and ``pip install pyroute2``:

    sudo python3 scripts/openwrt_vm_replace_test.py [--image openwrt-….img]

Exit code 0 when every check passed.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
import time
import types
from pathlib import Path
from typing import Any

import openwrt_vm_firmware_test as fwt
import openwrt_vm_test as vmt
from pyroute2 import netns

PACKAGE = Path(__file__).resolve().parent.parent / "custom_components/openwrt_router"
WINDOW = 80
WIFI_KEY = "it's $(reboot) \"\\ `id` %s"
ADDRESS = "192.0.2.1"

# The main router that broke: other sockets, other radios.
OLD = {
    "system": """
config system
	option hostname 'old-gateway'
	option timezone 'CET-1CEST,M3.5.0,M10.5.0/3'
	option zonename 'Europe/Berlin'
""",
    "network": """
config globals 'globals'
	option ula_prefix 'fd00:2::/48'

config device
	option name 'br-lan'
	option type 'bridge'
	list ports 'lan1'
	list ports 'lan2'

config interface 'lan'
	option device 'br-lan'
	option proto 'static'
	option ipaddr '192.0.2.1'
	option netmask '255.255.255.0'

config interface 'wan'
	option device 'eth9'
	option proto 'static'
	option ipaddr '198.51.100.1'
	option netmask '255.255.255.0'
	option gateway '198.51.100.2'

config device
	option name 'br-guest'
	option type 'bridge'
	option bridge_empty '1'

config interface 'guest'
	option device 'br-guest'
	option proto 'static'
	option ipaddr '203.0.113.1'
	option netmask '255.255.255.0'
""",
    "wireless": f"""
config wifi-device 'radio0'
	option path 'pci/old5'
	option band '5g'
	option channel '36'
	option htmode 'VHT80'
	option country 'DE'

config wifi-device 'radio1'
	option path 'pci/old2'
	option band '2g'
	option channel '6'
	option country 'DE'

config wifi-iface 'home5'
	option device 'radio0'
	option network 'lan'
	option mode 'ap'
	option ssid 'Home'
	option encryption 'sae-mixed'
	option key '{WIFI_KEY.replace("'", "'" + chr(92) + "''")}'

config wifi-iface 'home2'
	option device 'radio1'
	option network 'lan'
	option mode 'ap'
	option ssid 'Home'
	option encryption 'psk2'
	option key 'plain-password'

config wifi-iface 'guest2'
	option device 'radio1'
	option network 'guest'
	option mode 'ap'
	option ssid 'Guests'
	option encryption 'psk2'
	option key 'guest-password'
""",
    "dhcp": """
config dnsmasq
	option domain 'home'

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
	option output 'ACCEPT'
	option forward 'REJECT'

config zone
	option name 'lan'
	list network 'lan'
	option input 'ACCEPT'
	option output 'ACCEPT'
	option forward 'ACCEPT'

config zone
	option name 'wan'
	list network 'wan'
	option input 'REJECT'
	option output 'ACCEPT'
	option forward 'REJECT'
	option masq '1'

config forwarding
	option src 'lan'
	option dest 'wan'

config redirect
	option name 'Web'
	option target 'DNAT'
	option src 'wan'
	option src_dport '8443'
	option dest 'lan'
	option dest_ip '192.0.2.11'
	option dest_port '80'
""",
}
CORE = tuple(OLD)
PACKAGES = "kmod-mac80211-hwsim wpad-mbedtls iw"


def _modules() -> tuple[Any, Any, Any]:
    """The modules without the package around them, which needs Home Assistant."""
    stub = types.ModuleType("owrt")
    stub.__path__ = [str(PACKAGE)]
    sys.modules["owrt"] = stub
    return tuple(  # type: ignore[return-value]
        importlib.import_module(f"owrt.{name}")
        for name in ("replace_model", "replace_shell", "config_snapshot")
    )


class ReplaceChecks(vmt.Checks):
    """Start file, take over, go back by itself, power cut, confirm, undo."""

    def install(self) -> None:
        """Two simulated radios, there from the start of the router on."""
        vm = self.vm
        vm.sh(
            f"sed -i 's#{fwt.UPSTREAM}#{fwt.RELAY}/up#' "
            "/etc/apk/repositories.d/distfeeds.list"
        )
        out = vm.sh(f"apk update >/dev/null 2>&1; apk add {PACKAGES} 2>&1", 300)
        if "wpad-mbedtls" not in vm.sh("cat /etc/apk/world"):
            raise vmt.VmError(out[-400:])
        vm.sh(
            "rm -f /etc/modules.d/*hwsim*; "
            "echo 'mac80211_hwsim radios=2' >/etc/modules.d/zz-hwsim"
        )
        radios = "".join(
            f"\nconfig wifi-device 'radio{n}'\n\toption type 'mac80211'\n"
            f"\toption path 'virtual/mac80211_hwsim/hwsim{n}'\n\toption band '{band}'\n"
            f"\toption channel '{channel}'\n\toption htmode 'HT20'\n\toption disabled '1'\n"
            for n, band, channel in ((0, "2g", 1), (1, "5g", 36))
        )
        vm.put(radios.encode(), "/etc/config/wireless")

    def ask(self, command: str, data: bytes = b"") -> Any:
        """One command over SSH with standard input, as Home Assistant does."""
        vm = self.vm
        vm.put(command.encode(), "/tmp/command")
        vm.put(data or b"\n", "/tmp/input")
        out = vm.sh(
            f'dbclient -y -y root@{ADDRESS} "$(cat /tmp/command)" </tmp/input '
            ">/tmp/answer 2>/tmp/err; cat /tmp/answer; rm -f /tmp/input"
        )
        reply = self.shell.parse_output(out.encode())
        if not reply.values:
            raise vmt.VmError(f"no answer: {out[-300:]!r} {vm.sh('cat /tmp/err')!r}")
        return reply

    def configs(self) -> dict[str, str]:
        """Checksums of the files on the router."""
        out = self.vm.sh("cd /etc/config; sha256sum " + " ".join(CORE) + "; cd /")
        return {n: s for s, n in (line.split() for line in out.splitlines())}

    def left(self) -> str:
        """What is left of the way back."""
        shell = self.shell
        return self.vm.sh(f"ls -d {shell.GUARD} {shell._LINK} 2>/dev/null")

    def status(self) -> Any:
        return self.ask(self.shell.status_command())

    def has(self, address: str, device: str) -> bool:
        """The address is there, at the latest after half a minute."""
        out = self.vm.sh(
            f"n=0; until ip -4 addr show {device} 2>/dev/null | grep -q 'inet {address}'; do "
            "sleep 2; n=$((n+1)); [ $n -lt 15 ] || break; done; "
            f"ip -4 addr show {device} | grep -c 'inet {address}'"
        )
        return out == "1"

    def internet(self) -> bool:
        """The firewall learns its networks one by one after a start."""
        for _ in range(20):
            if self._reach(vmt.KID_NS, vmt.TCP_CLIENT, "198.51.100.2"):
                return True
            time.sleep(3)
        return False

    def booted(self) -> None:
        self.vm._booted()
        self.vm.sh("sleep 5")

    def start_file(self) -> None:
        """The new router moves to the address of the old one."""
        vm = self.vm
        old = {n: self.parse(t) for n, t in OLD.items()}
        start = self.model.plan_start(old, ADDRESS)
        data = self.shell.start_archive(
            self.model.START_PATH, self.model.start_script(start)
        )
        vm.put(data, "/tmp/start.tar.gz")
        # the web page checks and restores a file with exactly these commands
        listed = vm.sh("tar -tzf /tmp/start.tar.gz")
        self.expect("the web page can read the start file", listed, self.model.START_PATH)
        vm.sh("uci delete network.lan.ipaddr; uci set network.lan.ipaddr=192.168.1.1/24")
        vm.sh("uci delete network.wan; uci set network.wan=interface")
        vm.sh("uci set network.wan.device=eth1; uci set network.wan.proto=dhcp")
        vm.sh("uci commit network; sysupgrade --restore-backup /tmp/start.tar.gz")
        vm.power_cycle()
        self.booted()
        self.expect(
            "it stands at the address of the old router",
            self.has("192.0.2.1/24", "br-lan"),
            True,
        )
        self.expect("the start file is gone", vm.sh("ls /etc/uci-defaults"), "")

    def access_point_start_file(self) -> None:
        """Only read back: every socket in one bridge, no addresses handed out."""
        vm = self.vm
        script = self.model.start_script(
            self.model.Start("192.0.2.1", "255.255.255.0", "192.0.2.254", ("192.0.2.254",), False)
        )
        vm.sh("mkdir /tmp/c; cp /etc/config/network /etc/config/dhcp /tmp/c/")
        vm.put(script.encode(), "/tmp/start")
        vm.sh("sh /tmp/start")
        network = self.parse(vm.sh("cat /etc/config/network"))
        bridge = next(s for s in network.values() if s.get("name") == "br-lan")
        self.expect(
            "start file of an access point",
            (bridge["ports"][-1], "wan" in network, network["lan"].get("gateway"),
             vm.sh("uci get dhcp.lan.ignore")),
            ("eth1", False, "192.0.2.254", "1"),
        )
        vm.sh("cp /tmp/c/* /etc/config/")

    def plan(self) -> tuple[dict[str, str], dict[str, str]]:
        """Read the router and make the new files."""
        reply = self.ask(self.shell.read_command())
        self.expect("read", (reply.ok, reply.state), (True, "none"))
        board = json.loads(reply.files.pop(self.shell.BOARD))
        facts = self.model.read_facts(
            board,
            reply.values["release"],
            reply.values["protos"].split(),
            reply.values["features"].split(),
        )
        print("     ", facts)
        self.expect(
            "sockets and features",
            (facts.lan_ports, facts.wan_port, facts.release, facts.mesh, facts.sae),
            (("eth0",), "eth1", vmt.OPENWRT_VERSION, True, True),
        )
        self.expect("protocols", {"dhcp", "pppoe"} <= facts.protos, True)
        new = {n: self.parse(d.decode()) for n, d in reply.files.items()}
        takeover = self.model.plan_takeover(
            {n: self.parse(t) for n, t in OLD.items()}, new, facts, ADDRESS
        )
        for item in takeover.items:
            print("     ", item)
        self.expect("nothing speaks against it", takeover.block, None)
        files = {n: self.model.render_uci(c) for n, c in takeover.configs.items()}
        self.networks = takeover.access_points
        sums = self.configs()
        self.expect(
            "the files came over whole",
            {n: self.shell.digest(reply.files[n] ) for n in files if n in sums},
            sums,
        )
        return files, {n: sums[n] for n in files}

    def works(self, name: str) -> None:
        """The new router does the job of the old one."""
        vm = self.vm
        got = (
            vm.sh("uci get system.@system[0].hostname; cat /proc/sys/kernel/hostname"),
            self.has("192.0.2.1/24", "br-lan"),
            self.has("203.0.113.1/24", "br-guest"),
            self.internet(),
        )
        if not got[-1]:
            print(vm.sh("ip addr; ip route; nft list chain inet fw4 forward; logread | tail -20"))
        self.expect(name, got, ("old-gateway\nold-gateway", True, True, True))

    def wait_wifi(self) -> int:
        for _ in range(12):
            found = int(self.status().values["wifi"])
            if found >= self.networks:
                break
            time.sleep(3)
        return found

    def take_over(self, files: dict[str, str], sums: dict[str, str]) -> None:
        shell = self.shell
        reply = self.ask(shell.arm_command(sums), shell.pack(files))
        self.expect("arm", reply.error, None)
        self.expect(
            "only root reads the files", self.vm.sh(f"ls -ld {shell.WORK_DIR}")[:10], "drwx------"
        )
        self.expect("apply", self.ask(shell.apply_command(WINDOW)).error, None)
        self.vm.wait_restart(90)
        self.booted()
        # On a slow machine the guard starts long after the shell answers. Without
        # it, a confirmation would never meet the sleeping guard.
        guard = self.vm.sh(
            f"n=0; until ps w | grep -q '[s]leep {WINDOW}'; do sleep 1; "
            "n=$((n+1)); [ $n -lt 60 ] || break; done; "
            f"ps w | grep -c '[s]leep {WINDOW}'"
        )
        self.expect("the guard counts down", guard, "1")

    def run(self) -> None:
        self.model, self.shell, snapshot = _modules()
        self.parse = snapshot.parse_uci_file
        shell, vm = self.shell, self.vm
        self.start_file()
        self.access_point_start_file()
        files, sums = self.plan()
        before = self.configs()

        wrong = {**sums, "network": "0" * 64}
        reply = self.ask(shell.arm_command(wrong), shell.pack(files))
        self.expect("a changed configuration stops it", reply.error, "config_changed")
        broken = {**files, "network": "config interface 'x\n\toption"}
        reply = self.ask(shell.arm_command(sums), shell.pack(broken))
        self.expect("a broken file stops it", reply.error, "bad_config")
        reply = self.ask(shell.arm_command(sums), shell.pack({"system": files["system"]}))
        self.expect("a missing file stops it", reply.error, "not_written")
        reply = self.ask(shell.apply_command(WINDOW))
        self.expect("apply without arm", reply.error, "not_armed")
        self.expect("nothing changed so far", (self.configs(), self.left()), (before, ""))

        # nobody confirms, and the power fails once in between
        self.take_over(files, sums)
        self.expect("the router waits", self.status().state, "applied")
        self.works("it does the work of the old router")
        self.expect("all Wi-Fis send", self.wait_wifi(), self.networks)
        key = vm.sh("uci get wireless.home5.key")
        self.expect("a password with odd characters", key, WIFI_KEY)
        reply = self.ask(shell.arm_command(sums), shell.pack(files))
        self.expect("a second one is refused", reply.error, "busy")
        vm.power_cycle()
        self.booted()
        self.expect("after a power cut it still waits", self.status().state, "applied")
        vm.wait_restart(WINDOW + 60)
        self.booted()
        self.expect("goes back by itself", self.status().state, "reverted")
        self.expect("with its former files", (self.configs(), self.left()), (before, ""))
        reply = self.ask(shell.confirm_command())
        self.expect("confirming is too late", reply.error, "not_applied")

        # confirmed, and taken back later
        self.take_over(files, sums)
        self.expect("confirm", self.ask(shell.confirm_command()).error, None)
        self.expect("confirm twice", self.ask(shell.confirm_command()).error, None)
        time.sleep(WINDOW + 10)
        self.expect("it stays", (self.status().state, self.left()), ("confirmed", ""))
        self.works("it still does the work")
        self.expect("undo", self.ask(shell.undo_command()).error, None)
        vm.wait_restart(90)
        self.booted()
        self.expect("undone", (self.status().state, self.configs()), ("reverted", before))

        # finished
        self.take_over(files, sums)
        self.expect("confirm again", self.ask(shell.confirm_command()).error, None)
        self.expect("forget", self.ask(shell.forget_command()).error, None)
        left = vm.sh(f"ls -d {shell.WORK_DIR} 2>/dev/null")
        self.expect("no copy is left", (left, self.left()), ("", ""))
        reply = self.ask(shell.undo_command())
        self.expect("nothing to take back", reply.error, "nothing_to_undo")
        vm.power_cycle()
        self.booted()
        self.works("after a restart it works all the same")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", type=Path)
    image = parser.parse_args().image or vmt.download()
    for name in vmt.NAMESPACES:
        if name in netns.listnetns():
            netns.remove(name)
    vm = vmt.Vm(image)
    try:
        vm.setup()
        fwt._relay()
        checks = ReplaceChecks(vm)
        checks.install()
        checks.run()
    finally:
        vm.close()
    print(f"{checks.failed} failed" if checks.failed else "all passed")
    return 1 if checks.failed else 0


if __name__ == "__main__":
    sys.exit(main())
