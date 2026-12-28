#!/usr/bin/env python3
"""Test fw_shell.py and fw_model.py on real OpenWrt in a virtual machine.

Makes a guest network beside the LAN and changes the firewall over the router's
SSH server with the commands Home Assistant uses. After every change it compares
three things: what fw_model says, what the router has loaded, and which of the
simulated devices really reach each other. No real router is touched.

Needs root, qemu-system-x86_64, /dev/net/tun and ``pip install pyroute2``:

    sudo python3 scripts/openwrt_vm_firewall_test.py [--image openwrt-….img]

Exit code 0 when every check passed.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import itertools
import json
import re
import shlex
import sys
import time
import types
from pathlib import Path
from typing import Any

import openwrt_vm_test as vmt
from pyroute2 import NetNS, netns

PACKAGE = Path(__file__).resolve().parent.parent / "custom_components/openwrt_router"
HA = "192.0.2.10"  # the device in the LAN stands for Home Assistant
GUEST, INTERNET = "203.0.113.10", "198.51.100.2"
ALL_ON = {"guest>net": True, "guest>lan": False, "lan>guest": False, "lan>net": True}
SHOW = re.compile(r"firewall\.([^.=]+)(?:\.([^=]+))?=(.*)")


def _module(name: str) -> Any:
    """A module of the integration; the package itself needs Home Assistant."""
    if "owrt" not in sys.modules:
        package = types.ModuleType("owrt")
        package.__path__ = [str(PACKAGE)]
        sys.modules["owrt"] = package
    return importlib.import_module(f"owrt.{name}")


def parse_show(text: str) -> dict[str, Any]:
    """``uci show`` in the shape of ``uci get``, as api.py reads it."""
    found: dict[str, Any] = {}
    for line in text.splitlines():
        if (match := SHOW.fullmatch(line)) is None:
            continue
        section = found.setdefault(match[1], {".index": len(found)})
        words = shlex.split(match[3])
        value: Any = words[0] if len(words) == 1 else words
        section[match[2] or ".type"] = value
    return found


class FirewallChecks(vmt.Checks):
    """Every way a change can go."""

    def ssh(self, command: str, data: str = "") -> Any:
        """One command as Home Assistant sends it, with standard input."""
        self.vm.put(command.encode(), "/tmp/command")
        self.vm.put((data or "\n").encode(), "/tmp/data")
        self.vm.sh(
            'dbclient -y -y root@192.0.2.1 "$(cat /tmp/command)" </tmp/data '
            ">/tmp/answer 2>/tmp/errors"
        )
        text = self.vm.sh("cat /tmp/answer")
        reply = self.shell.parse_output(text)
        if not reply.ok and not reply.error:
            print("    ", text[-500:], self.vm.sh("cat /tmp/errors"))
        return reply

    def read(self) -> Any:
        """The saved state as the engine reads it before a preview."""
        reply = self.ssh(self.shell.read_command())
        self.config = self.model.load(parse_show(reply.show))
        self.md5 = reply.values["md5"]
        dump = json.loads(self.vm.sh("ubus call network.interface dump"))
        self.interfaces = dump["interface"]
        return reply

    def change(self, *ops: dict[str, Any], window: int = 180) -> tuple[Any, Any]:
        """Plan like the engine, try it on the router; (reply, wanted)."""
        self.read()
        names = (f"ha_fw_{next(self.numbers):08x}" for _ in itertools.count())
        want = self.model.apply_ops(
            self.config, self.interfaces, ops, lambda: next(names)
        )
        command = self.shell.apply_command(self.md5, window_s=window)
        reply = self.ssh(command, self.model.batch(self.config, want))
        time.sleep(4)
        return reply, want

    def loaded(self, name: str, want: Any) -> None:
        """The router has exactly what the plan said, not more."""
        reply = self.ssh(self.shell.status_command())
        now = self.model.load(parse_show(reply.show))
        self.expect(f"{name}: the plan is loaded", self.model.same(now, want), True)

    def reach(self) -> dict[str, bool]:
        """Who really reaches whom (new TCP connections)."""
        tries = {
            "guest>net": (vmt.OTHER_NS, INTERNET),
            "guest>lan": (vmt.OTHER_NS, HA),
            "lan>guest": (vmt.KID_NS, GUEST),
            "lan>net": (vmt.KID_NS, INTERNET),
        }
        running = {
            name: self.vm.python(ns, vmt.TCP_CLIENT, address)
            for name, (ns, address) in tries.items()
        }
        return {name: child.wait(20) == 0 for name, child in running.items()}

    def router(self, ns: str, address: str, port: int = 22) -> bool:
        """Is a port of the router open for this device?"""
        code = vmt.TCP_CLIENT.replace("80)", f"{port})").split(";")[0]
        return self.vm.python(ns, code, address).wait(15) == 0

    def agree(self, name: str, **want: bool) -> None:
        """Real traffic as wanted, and the model says the same."""
        self.expect(name, self.reach(), {**ALL_ON, **want})
        reply = self.ssh(self.shell.status_command())
        config = self.model.load(parse_show(reply.show))
        zones = {"net": "wan", "lan": "lan", "guest": "guest"}
        said = {
            pair: self.model.decide(config, *(zones[z] for z in pair.split(">")))[0]
            for pair in ALL_ON
        }
        self.expect(f"{name}: the model agrees", said, {**ALL_ON, **want})

    def prepare(self) -> None:
        """A guest network on the third card, with an echo server in the LAN."""
        for line in (
            "uci del_list network.@device[0].ports=eth2",
            "uci set network.guest=interface",
            "uci set network.guest.device=eth2",
            "uci set network.guest.proto=static",
            "uci set network.guest.ipaddr=203.0.113.1/24",
            "uci commit network",
            "uci set firewall.guestzone=zone",
            "uci set firewall.guestzone.name=guest",
            "uci add_list firewall.guestzone.network=guest",
            "uci set firewall.guestzone.input=ACCEPT",
            "uci set firewall.guestzone.output=ACCEPT",
            "uci set firewall.guestzone.forward=REJECT",
            "uci set firewall.guestnet=forwarding",
            "uci set firewall.guestnet.src=guest",
            "uci set firewall.guestnet.dest=wan",
            "uci commit firewall",
            "service network restart >/dev/null 2>&1; sleep 7",
            "service firewall restart >/dev/null 2>&1; sleep 2",
        ):
            self.vm.sh(line)
        ns = NetNS(vmt.OTHER_NS)
        index = ns.link_lookup(ifname="eth0")[0]
        ns.flush_addr(index=index)
        ns.addr("add", index=index, address=GUEST, prefixlen=24)
        ns.route("add", dst="0.0.0.0/0", gateway="203.0.113.1")
        ns.close()
        self.vm.python(vmt.KID_NS, vmt.ECHO_SERVER)
        time.sleep(1)

    def run(self) -> None:
        self.shell, self.model = _module("fw_shell"), _module("fw_model")
        self.numbers = itertools.count(1)
        self.prepare()
        for step in (
            self.reading,
            self.keeping,
            self.going_back,
            self.refusing,
            self.rules,
            self.restarting,
        ):
            print(f"--- {step.__name__}", flush=True)
            step()

    # --- the steps

    def reading(self) -> None:
        reply = self.read()
        got = {
            k: reply.values.get(k) for k in ("state", "running", "unsaved", "client")
        }
        want = {
            "state": "none",
            "running": "yes",
            "unsaved": "no",
            "client": "192.0.2.1",
        }
        self.expect("read", got, want)
        self.expect("the SSH port", reply.values.get("sshport"), "22")
        self.expect("a device is named", bool(reply.values.get("device")), True)
        same = hashlib.md5(reply.file.encode()).hexdigest() == reply.values.get("md5")
        self.expect("the file arrives whole", same, True)
        self.agree("at the start")
        report = self.model.analyse(
            {"firewall": parse_show(reply.show), "interfaces": self.interfaces}
        )
        kinds = {f["kind"] for f in report["findings"]}
        self.expect("guests can open the router: found", "router_admin" in kinds, True)
        self.expect("and it is true", self.router(vmt.OTHER_NS, "203.0.113.1"), True)

    def keeping(self) -> None:
        before = self.vm.sh("md5sum </etc/config/firewall")
        ops = [
            {"op": "access", "src": "guest", "dest": "router", "allow": False},
            {"op": "access", "src": "lan", "dest": "guest", "allow": True},
        ]
        reply, want = self.change(*ops)
        self.expect("tried", (reply.ok, reply.error), (True, None))
        self.loaded("tried", want)
        self.agree("on trial", **{"lan>guest": True})
        self.expect("guests: no SSH", self.router(vmt.OTHER_NS, "203.0.113.1"), False)
        dns = self.router(vmt.OTHER_NS, "203.0.113.1", 53)
        self.expect("guests: names still work", dns, True)
        self.expect(
            "nothing is saved yet",
            self.vm.sh("md5sum </etc/config/firewall") == before,
            True,
        )
        second = self.ssh(self.shell.apply_command(self.md5), "x")
        self.expect("one change at a time", second.error, "busy")
        reply = self.ssh(self.shell.confirm_command())
        self.expect("confirmed", (reply.ok, reply.error), (True, None))
        self.expect("again is fine", self.ssh(self.shell.confirm_command()).ok, True)
        self.vm.sh("service firewall restart >/dev/null 2>&1; sleep 2")
        self.loaded("after a restart of the firewall", want)
        self.agree("kept", **{"lan>guest": True})

    def going_back(self) -> None:
        off = {"op": "access", "src": "lan", "dest": "guest", "allow": False}
        old = self.read().file
        old_md5 = self.md5
        reply, _ = self.change(off)
        self.agree("closed on trial")
        reply = self.ssh(self.shell.cancel_command())
        self.expect("cancelled", reply.state, "reverted")
        self.agree("taken back", **{"lan>guest": True})
        self.expect("as before", self.vm.sh("uci changes firewall"), "")

        # The worst case: a change that locks the LAN out of the router.
        # The plan would refuse it (judge), so it is sent by hand.
        self.read()
        zone = next(s for s in self.config if s.get("name") == "lan")[".name"]
        lock = f"set firewall.{zone}.input='DROP'\nset firewall.{zone}.output='DROP'\n"
        self.ssh(self.shell.apply_command(self.md5, window_s=25), lock)
        time.sleep(4)
        self.expect("locked out", self.router(vmt.KID_NS, "192.0.2.1"), False)
        time.sleep(30)
        self.expect("the router goes back", self.router(vmt.KID_NS, "192.0.2.1"), True)
        reply = self.ssh(self.shell.confirm_command())
        self.expect("too late to save", reply.error, "not_applied")
        self.expect("state", self.ssh(self.shell.status_command()).state, "reverted")

        self.change(off)
        self.ssh(self.shell.confirm_command())
        self.agree("closed and saved")
        md5 = self.read().values["md5"]
        reply = self.ssh(self.shell.apply_command(md5, restore=True), old)
        time.sleep(4)
        self.expect("undo runs", (reply.ok, reply.error), (True, None))
        self.agree("undone", **{"lan>guest": True})
        self.ssh(self.shell.cancel_command())
        self.agree("the undo taken back")
        self.expect("the file, too", self.read().values["md5"], md5)
        self.ssh(self.shell.apply_command(md5, restore=True), old)
        time.sleep(4)
        reply = self.ssh(self.shell.confirm_command())
        self.expect("undo saved", (reply.ok, reply.values.get("md5")), (True, old_md5))
        self.agree("undone for good", **{"lan>guest": True})

    def refusing(self) -> None:
        self.read()
        line = "set firewall.ha_fw_x=rule\n"
        reply = self.ssh(self.shell.apply_command("0" * 32), line)
        self.expect("another file", reply.error, "config_changed")
        self.vm.sh("uci set firewall.guestnet.enabled=0")
        reply = self.ssh(self.shell.apply_command(self.md5), line)
        self.expect("somebody's unsaved change", reply.error, "unsaved_changes")
        self.vm.sh("uci revert firewall")
        for name, data in {
            "unknown zone": line + "set firewall.ha_fw_x.src=nowhere\n",
            "odd port": line
            + "set firewall.ha_fw_x.src=lan\nset firewall.ha_fw_x.proto=tcp\n"
            + "set firewall.ha_fw_x.dest_port=abc\nset firewall.ha_fw_x.target=ACCEPT\n",
        }.items():
            reply = self.ssh(self.shell.apply_command(self.md5), data)
            self.expect(f"{name} is refused", reply.error, "bad_rules")
            self.expect(f"{name}: clean", self.vm.sh("uci changes firewall"), "")
        self.change({"op": "access", "src": "lan", "dest": "guest", "allow": False})
        self.vm.sh("echo '# somebody' >>/etc/config/firewall")
        reply = self.ssh(self.shell.confirm_command())
        self.expect("changed meanwhile: not saved", reply.error, "config_changed")
        self.agree("changed meanwhile", **{"lan>guest": True})
        self.expect(
            "their change stays",
            self.vm.sh("tail -1 /etc/config/firewall"),
            "# somebody",
        )

    def rules(self) -> None:
        rule = {
            "name": "Gäste's Drucker",
            "src": "guest",
            "dest": "lan",
            "target": "ACCEPT",
            "proto": ["tcp", "udp"],
            "dest_ip": [HA, "192.0.2.77"],
            "dest_port": ["80", "9100-9101"],
        }
        _, want = self.change({"op": "rule", "values": rule})
        self.loaded("new rule", want)
        got = self.reach()
        self.expect("the rule lets them in", got["guest>lan"], True)
        self.ssh(self.shell.confirm_command())

        # A blocking rule at the end does nothing, one place further up it does.
        block = {
            "name": "Zu",
            "src": "guest",
            "dest": "lan",
            "target": "REJECT",
            "proto": ["all"],
        }
        _, want = self.change({"op": "rule", "values": block})
        self.expect("behind the other one", self.reach()["guest>lan"], True)
        self.ssh(self.shell.confirm_command())
        self.read()
        key = next(
            k for k, s in self.model.keyed(self.config).items() if s.get("name") == "Zu"
        )
        _, want = self.change({"op": "move", "key": key, "to": "up"})
        self.loaded("moved", want)
        self.expect("in front of it", self.reach()["guest>lan"], False)
        self.ssh(self.shell.confirm_command())

        self.read()
        keys = self.model.keyed(self.config)
        key = next(k for k, s in keys.items() if s.get("name") == "Zu")
        ping = next(k for k, s in keys.items() if s.get("name") == "Allow-Ping")
        _, want = self.change(
            {"op": "delete", "key": key}, {"op": "enable", "key": ping, "on": False}
        )
        self.loaded("deleted and switched off", want)
        self.expect("open again", self.reach()["guest>lan"], True)
        self.ssh(self.shell.confirm_command())
        self.read()
        self.expect("the saved file, too", self.model.same(self.config, want), True)

        self.change({"op": "access", "src": "guest", "dest": "lan", "allow": True})
        self.agree("open for guests", **{"guest>lan": True, "lan>guest": True})
        self.ssh(self.shell.cancel_command())
        shield = {
            "op": "shield",
            "src": "guest",
            "dest": "wan",
            "net": "198.51.100.0/24",
        }
        _, want = self.change(shield)
        self.loaded("shield", want)
        got = self.reach()
        self.expect(
            "the network in front is closed for guests only",
            (got["guest>net"], got["lan>net"]),
            (False, True),
        )
        self.ssh(self.shell.cancel_command())

    def restarting(self) -> None:
        saved = self.vm.sh("md5sum </etc/config/firewall")
        self.change({"op": "access", "src": "lan", "dest": "wan", "allow": False})
        self.expect("internet off on trial", self.reach()["lan>net"], False)
        self.vm.power_cycle()
        self.vm.sh("sleep 20")
        self.expect("a restart drops the trial", self.reach()["lan>net"], True)
        now = self.vm.sh("md5sum </etc/config/firewall")
        self.expect("the file is untouched", now == saved, True)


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
        checks = FirewallChecks(vm)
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
