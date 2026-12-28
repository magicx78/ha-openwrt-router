#!/usr/bin/env python3
"""Test dhcp_shell.py on real OpenWrt in a virtual machine.

Boots the official x86-64 image in QEMU. The device in one simulated network
asks for addresses like a real one; the network on the internet side runs a
small foreign DHCP server. The commands are exactly those Home Assistant
uses, over the router's SSH server. No real router and no real network is
touched.

Needs root, qemu-system-x86_64, /dev/net/tun and ``pip install pyroute2``:

    sudo python3 scripts/openwrt_vm_dhcp_test.py [--image openwrt-….img]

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

import openwrt_vm_test as vmt
from pyroute2 import netns

SHELL_MODULE = (
    Path(__file__).resolve().parent.parent
    / "custom_components/openwrt_router/dhcp_shell.py"
)
WINDOW = 25
MAC = "02:00:00:00:00:02"
NASTY = "252,text $(reboot) `id` 'x\" \\ ;"

# Asks for an address like a device: discover, request; prints what it got.
DHCP_CLIENT = """
import json, os, socket, struct, sys, time
mac = bytes.fromhex(sys.argv[1].replace(":", "")); xid = os.urandom(4)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(1, 2, 1); s.setsockopt(1, 6, 1)
s.setsockopt(1, 25, b"eth0"); s.bind(("0.0.0.0", 68)); s.settimeout(6)
def send(*options):
    head = struct.pack("!4B4sHH16s16s", 1, 1, 6, 0, xid, 0, 0x8000, b"", mac)
    s.sendto(head + bytes(192) + b"c\\x82Sc" + b"".join(bytes([c, len(v)]) + v
        for c, v in options) + b"\\xff", ("255.255.255.255", 67))
def receive(kind):
    end = time.time() + 6
    while time.time() < end:
        d = s.recv(2000)
        if d[4:8] != xid: continue
        o, i = {}, 240
        while d[i] != 255:
            if d[i] == 0: i += 1; continue
            o[d[i]] = d[i + 2:i + 2 + d[i + 1]]; i += 2 + d[i + 1]
        if o[53][0] == kind: return socket.inet_ntoa(d[16:20]), o
want = (55, bytes([1, 3, 6, 51, 42]))
try:
    send((53, b"\\x01"), want); ip, o = receive(2)
    send((53, b"\\x03"), (50, socket.inet_aton(ip)), (54, o[54]), want)
    ip, o = receive(5)
except (OSError, TypeError):
    print("null"); sys.exit()
ips = lambda c: [socket.inet_ntoa(o[c][i:i + 4]) for i in range(0, len(o.get(c, b"")), 4)]
print(json.dumps({"ip": ip, "server": ips(54), "router": ips(3), "dns": ips(6),
    "ntp": ips(42), "lease": int.from_bytes(o[51], "big")}))
"""

# A foreign server: offers 198.51.100.77 to everybody, like a second router.
DHCP_SERVER = """
import socket, struct
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(1, 2, 1); s.setsockopt(1, 6, 1); s.setsockopt(1, 25, b"eth0")
s.bind(("0.0.0.0", 67)); me = socket.inet_aton("198.51.100.2")
while 1:
    d, _ = s.recvfrom(2000); i, kind = 240, 0
    while i < len(d) and d[i] != 255:
        if d[i] == 0: i += 1; continue
        if d[i] == 53: kind = d[i + 2]
        i += 2 + d[i + 1]
    if kind not in (1, 3): continue
    head = b"\\x02" + d[1:4] + d[4:8] + bytes(2) + b"\\x80\\x00" + bytes(4)
    head += socket.inet_aton("198.51.100.77") + me + bytes(4) + d[28:44] + bytes(192)
    options = bytes([53, 1, 2 if kind == 1 else 5, 54, 4]) + me
    options += bytes([51, 4, 0, 0, 14, 16, 1, 4, 255, 255, 255, 0, 255])
    s.sendto(head + b"c\\x82Sc" + options, ("255.255.255.255", 68))
"""


def _shell() -> Any:
    spec = importlib.util.spec_from_file_location("dhcp_shell", SHELL_MODULE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class DhcpChecks(vmt.Checks):
    """Read, change, confirm, go back by itself, go back on request, power cut."""

    def raw(self, command: str, data: bytes = b"") -> str:
        """One command over SSH with standard input, as Home Assistant does."""
        self.vm.put(command.encode(), "/tmp/command")
        self.vm.put(data or b"\n", "/tmp/input")
        return self.vm.sh(
            'dbclient -y -y root@192.0.2.1 "$(cat /tmp/command)" </tmp/input '
            ">/tmp/answer 2>/tmp/err; cat /tmp/answer",
            90,
        )

    def ask(self, command: str, data: bytes = b"") -> dict[str, str]:
        out = self.raw(command, data)
        reply = self.sh.parse_output(out)
        if not reply:
            raise vmt.VmError(f"no answer: {out!r} {self.vm.sh('cat /tmp/err')!r}")
        return reply

    def read(self) -> dict[str, str]:
        parts = self.sh.split_parts(self.raw(self.sh.read_command()))
        if parts is None:
            raise vmt.VmError("the reading was cut off")
        return parts

    def device(self, mac: str = MAC) -> dict[str, Any]:
        """What a device gets that asks for an address now."""
        child = vmt.subprocess.run(
            vmt._in_ns(vmt.OTHER_NS, DHCP_CLIENT, mac),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        return json.loads(child.stdout or "null") or {}

    def apply(self, *steps: tuple[str, str]) -> dict[str, str]:
        return self.ask(
            self.sh.apply_command(self.read()["hash"], WINDOW),
            self.sh.steps_input(steps),
        )

    def wait(self, key: str, *wanted: str, tries: int = 30) -> str:
        """The value of ``key`` as soon as it is one of ``wanted``."""
        value = ""
        for _ in range(tries):
            value = self.ask(self.sh.status_command()).get(key, "")
            if value in wanted:
                break
            time.sleep(1)
        return value

    def saved(self) -> str:
        """The file on the router; ``uci get`` would mix in unsaved changes."""
        return self.vm.sh("cat /etc/config/dhcp")

    def change(self, name: str, *steps: tuple[str, str]) -> None:
        self.expect(f"{name}: accepted", self.apply(*steps).get("error"), None)
        self.expect(f"{name}: comes up", self.wait("up", "yes", "no"), "yes")

    def run(self) -> None:
        self.sh = sh = _shell()
        self.wait("healthy", "yes")  # the network was just set up
        first = self.saved()
        parts = self.read()
        self.expect("read: hash", len(parts["hash"]), 32)
        self.expect("read: nothing unsaved", parts["unsaved"], "")
        self.expect("read: a range runs", "192.0.2.100" in parts["ranges"], True)
        self.expect("read: the file", "dhcp.lan=dhcp" in parts["dhcp"], True)
        lan = json.loads(parts["interfaces"])["interface"]
        self.expect("read: netifd", any(i["interface"] == "lan" for i in lan), True)
        self.expect("read: running", len(parts["service"].split()) >= 2, True)
        self.expect("state before", self.wait("state", "none", tries=1), "none")

        got = self.device()
        self.expect("a device gets an address", got.get("server"), ["192.0.2.1"])
        self.expect("the lease is read", MAC in self.read()["leases"], True)

        # a fixed address, confirmed
        host = "dhcp.ha_020000000002"
        steps = [
            (sh.SET, f"{host}=host"),
            (sh.SET, f"{host}.mac={MAC}"),
            (sh.SET, f"{host}.ip=192.0.2.50"),
            (sh.SET, f"{host}.name=tv"),
        ]
        self.change("fixed address", *steps)
        self.expect("not saved yet", self.saved(), first)
        self.expect("second change waits", self.apply_raw("0" * 32), "busy")
        self.expect("the device has it", self.device().get("ip"), "192.0.2.50")
        self.expect("confirm", self.ask(sh.confirm_command()).get("error"), None)
        self.expect("confirm twice", self.ask(sh.confirm_command()).get("error"), None)
        self.expect("saved", "192.0.2.50" in self.saved(), True)
        self.expect("backup", self.vm.sh(f"cat {sh.BACKUP_FILE}"), first)
        time.sleep(WINDOW + 5)
        self.expect("it stays", "192.0.2.50" in self.read()["dhcp"], True)
        good = self.saved()

        # refused, nothing changes
        self.expect("old reading", self.apply_raw("0" * 32), "config_changed")
        self.vm.sh("uci set dhcp.lan.limit=9")
        self.expect(
            "unsaved",
            self.apply((sh.SET, "dhcp.lan.start=5")).get("error"),
            "unsaved_changes",
        )
        self.vm.sh("uci revert dhcp")
        reply = self.apply((sh.SET, "dhcp.lan.start=7"), (sh.DELETE, "dhcp.nope"))
        self.expect("a step fails", reply.get("error"), "not_accepted")
        self.expect("nothing left", (self.saved(), self.read()["unsaved"]), (good, ""))

        # dnsmasq does not start with this: back at once
        clash = [
            (sh.SET, "dhcp.twice=host"),
            (sh.SET, "dhcp.twice.mac=02:00:00:00:00:77"),
            (sh.SET, "dhcp.twice.ip=192.0.2.50"),
        ]
        self.expect("a clash is taken", self.apply(*clash).get("error"), None)
        self.expect("it does not come up", self.wait("up", "yes", "no"), "no")
        self.expect("back at once", self.wait("state", "reverted"), "reverted")
        self.expect("healthy again", self.wait("healthy", "yes"), "yes")
        self.expect("same file", self.saved(), good)
        self.expect(
            "confirm refused",
            self.ask(sh.confirm_command()).get("error"),
            "not_applied",
        )
        self.expect("devices are served", self.device().get("ip"), "192.0.2.50")

        # range, time, options; nobody confirms
        self.change(
            "range and options",
            (sh.SET, "dhcp.lan.start=20"),
            (sh.SET, "dhcp.lan.limit=3"),
            (sh.SET, "dhcp.lan.leasetime=30m"),
            (sh.ADD, "dhcp.lan.dhcp_option=6,192.0.2.9,192.0.2.8"),
            (sh.ADD, "dhcp.lan.dhcp_option=42,192.0.2.7"),
        )
        got = self.device("02:00:00:00:00:55")
        last = got.get("ip", "0").split(".")[-1]
        self.expect("address of the new range", 20 <= int(last) <= 22, True)
        self.expect("new time", got.get("lease"), 1800)
        self.expect("new DNS", got.get("dns"), ["192.0.2.9", "192.0.2.8"])
        self.expect("another option", got.get("ntp"), ["192.0.2.7"])
        self.expect(
            "goes back alone", self.wait("state", "reverted", tries=60), "reverted"
        )
        self.wait("healthy", "yes")
        last = self.device("02:00:00:00:00:56").get("ip", "0").split(".")[-1]
        self.expect("old range again", int(last) >= 100, True)
        self.expect("same file again", self.saved(), good)

        # a value is never code; taken back on request
        self.expect(
            "odd value",
            self.apply((sh.ADD, f"dhcp.lan.dhcp_option={NASTY}")).get("error"),
            None,
        )
        kept = self.vm.sh("uci get dhcp.lan.dhcp_option")
        self.expect("kept as text", kept.strip(), "'" + NASTY.replace("'", "'\\''") + "'")
        self.expect("cancel", self.ask(sh.cancel_command()).get("error"), None)
        self.expect("taken back", self.wait("state", "reverted"), "reverted")
        self.expect("same file still", self.saved(), good)
        self.wait("healthy", "yes")

        # somebody saves in the middle (LuCI): the way back still works
        self.change("saved by others", (sh.SET, "dhcp.lan.limit=11"))
        self.vm.sh("uci commit dhcp")
        self.ask(sh.cancel_command())
        self.wait("state", "reverted")
        self.expect("the old file is back", self.saved(), good)
        self.wait("healthy", "yes")

        # server off, and who else is there
        self.change("off", (sh.SET, "dhcp.lan.ignore=1"))
        self.expect("nobody hands out", self.device(), {})
        self.expect("no range", self.read()["ranges"], "")
        self.ask(sh.cancel_command())
        self.wait("state", "reverted")
        self.wait("healthy", "yes")
        reply = self.ask(sh.search_command("br-lan", give_back=True))
        self.expect("own server is not heard", reply.get("server"), "")
        self.vm.python(vmt.NET_NS, DHCP_SERVER)
        time.sleep(1)
        reply = self.ask(sh.search_command("eth1", give_back=True))
        self.expect("a foreign one is found", reply.get("server"), "198.51.100.2")
        address = self.vm.sh("ip -4 addr show eth1")
        self.expect("the address is not used", "100.77" in address, False)
        self.expect("tidy", self.vm.sh("ls /tmp | grep -c ha-dhcp-ask"), "0")

        # power cut before the confirmation
        self.change("before the cut", (sh.SET, "dhcp.lan.limit=12"))
        self.vm.power_cycle()
        for _ in range(60):
            if self.vm.sh("pidof dnsmasq"):
                break
            time.sleep(1)
        time.sleep(3)
        self.expect("a power cut drops it", self.saved(), good)
        self.expect("state after it", self.wait("state", "none", tries=1), "none")
        for _ in range(6):  # the network comes up after the service
            if got := self.device():
                break
        self.expect("served after it", got.get("ip"), "192.0.2.50")

    def apply_raw(self, file_hash: str) -> str | None:
        steps = self.sh.steps_input([(self.sh.SET, "dhcp.lan.limit=1")])
        return self.ask(self.sh.apply_command(file_hash, WINDOW), steps).get("error")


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
        checks = DhcpChecks(vm)
        checks.run()
    finally:
        vm.close()
    print(f"{checks.failed} failed" if checks.failed else "all passed")
    return 1 if checks.failed else 0


if __name__ == "__main__":
    sys.exit(main())
