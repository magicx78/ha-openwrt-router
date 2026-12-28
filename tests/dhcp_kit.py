"""Simulated routers for DHCP (tests and the browser check).

:class:`SimRouter` answers the commands of ``dhcp_shell`` the way OpenWrt does
(checked on a real system by ``scripts/openwrt_vm_dhcp_test.py``): it keeps a
``/etc/config/dhcp``, takes steps unsaved, refuses what dnsmasq would refuse
and goes back. :class:`SimHome` is the network between them: who answers when
a router asks for an address.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Callable
from ipaddress import IPv4Address, IPv4Interface
from typing import Any

from custom_components.openwrt_router import dhcp_shell as ds
from custom_components.openwrt_router.api import OpenWrtConnectionError

NOW = 1_798_440_000


def pool(interface: str, start: int = 100, limit: int = 150, **more: Any) -> dict:
    return {
        ".type": "dhcp",
        "interface": interface,
        "start": str(start),
        "limit": str(limit),
        "leasetime": "12h",
        **more,
    }


def host(mac: str, ip: str, **more: Any) -> dict:
    return {".type": "host", "mac": mac, "ip": ip, **more}


def show(config: dict[str, dict[str, Any]]) -> str:
    """``uci show dhcp``."""

    def quoted(value: Any) -> str:
        items = value if isinstance(value, list) else [value]
        return " ".join("'" + str(i).replace("'", "'\\''") + "'" for i in items)

    lines = []
    for name, section in config.items():
        lines.append(f"dhcp.{name}={section['.type']}")
        lines += [
            f"dhcp.{name}.{k}={quoted(v)}"
            for k, v in section.items()
            if not k.startswith(".")
        ]
    return "\n".join(lines)


class SimHome:
    """The cables: every router with the same subnet hears the others."""

    def __init__(self) -> None:
        self.routers: dict[str, SimRouter] = {}
        self.foreign: dict[str, str] = {}  # subnet -> a server nobody knows
        self.log: list[tuple[str, str]] = []

    def answer(self, asking: SimRouter, device: str) -> str:
        """Who gives this router an address on ``device``."""
        subnet = asking.nets[asking.interface_of(device)][1].network
        if str(subnet) in self.foreign:
            return self.foreign[str(subnet)]
        for router in self.routers.values():
            if router is asking or router.down:
                continue
            for name, (_, address, _) in router.nets.items():
                if address.network == subnet and name in router.serving():
                    return str(address.ip)
        return ""


class SimRouter:
    """One router: configuration, leases and the state of a change."""

    def __init__(
        self,
        home: SimHome,
        name: str,
        nets: dict[str, tuple[str, str]],
        config: dict[str, dict[str, Any]],
        *,
        gateway: bool = False,
    ) -> None:
        number = len(home.routers) + 1
        self.home, self.name = home, name
        # interface -> (device, address, protocol)
        self.nets = {
            k: (dev, IPv4Interface(a), "static") for k, (dev, a) in nets.items()
        }
        self.macs = {
            dev: f"94:83:C4:00:{number:02X}:{i:02X}"
            for i, (dev, _) in enumerate(nets.values())
        }
        self.saved = {"@dnsmasq[0]": {".type": "dnsmasq", "domain": "lan"}, **config}
        self.live = copy.deepcopy(self.saved)
        self.gateway = gateway
        self.leases: list[tuple[str, str, str]] = []  # MAC, IP, name
        self.seen: list[tuple[str, str, str]] = []  # IP, device, MAC
        self.paused: set[str] = set()
        self.state = ds.STATE_NONE
        self.up = "wait"
        self.unsaved = ""
        self.down = False
        self.ssh = True
        self.uptime = 30 * 86400
        self.refuse: dict[str, str] = {}
        self.on: dict[str, Callable[[], None]] = {}
        self.drop_range = False  # OpenWrt silently leaves the range out
        self.inputs: list[bytes] = []
        home.routers[name] = self

    # --- what runs ------------------------------------------------------------

    def interface_of(self, device: str) -> str:
        return next(k for k, (dev, _, _) in self.nets.items() if dev == device)

    def healthy(self) -> bool:
        """dnsmasq refuses two hosts with one address and odd names."""
        hosts = [s for s in self.live.values() if s[".type"] == "host"]
        ips = [s["ip"] for s in hosts if s.get("ip")]
        return len(ips) == len(set(ips))

    def ranges(self) -> dict[str, str]:
        found = {}
        for section in self.live.values():
            name = section.get("interface")
            if section[".type"] != "dhcp" or name not in self.nets:
                continue
            device, address, _ = self.nets[name]
            if section.get("ignore") == "1" or section.get("dhcpv4") == "disabled":
                continue
            if device in self.paused or self.drop_range:
                continue
            first = int(address.network.network_address) + int(section["start"])
            top = int(address.network.broadcast_address) - 1
            last = min(top, first + int(section["limit"]) - 1)
            if first <= int(address.ip) <= last:
                continue
            found[name] = (
                f"dhcp-range=set:{name},{IPv4Address(first)},{IPv4Address(last)},"
                f"{address.netmask},{section.get('leasetime', '12h')}"
            )
        return found

    def serving(self) -> set[str]:
        return set(self.ranges()) if self.healthy() else set()

    def file_hash(self) -> str:
        return hashlib.md5(show(self.saved).encode()).hexdigest()

    # --- the commands -----------------------------------------------------------

    def answer(self, command: str, data: bytes | None, window: int) -> str:
        if self.down or not self.ssh:
            raise OpenWrtConnectionError("no answer")
        kind = {
            ds.read_command(): "read",
            ds.status_command(): "status",
            ds.confirm_command(): "confirm",
            ds.cancel_command(): "cancel",
        }.get(command) or ("search" if "udhcpc" in command else "apply")
        self.home.log.append((self.name, kind))
        self.on.get(kind, lambda: None)()
        if self.down:
            raise OpenWrtConnectionError("no answer")
        if kind == "read":
            return self._read()
        if kind in self.refuse:
            lines = [f"error {self.refuse[kind]}"]
        elif kind == "search":
            device = re.search(r" -i (\S+) ", command)
            assert device is not None
            lines = [f"server {self.home.answer(self, device[1])}", "ok"]
        elif kind == "apply":
            lines = self._apply(command, data or b"", window)
        else:
            lines = getattr(self, f"_{kind}")()
        if self.down:  # it went away before the answer
            raise OpenWrtConnectionError("no answer")
        return "".join(f"{ds.REPLY} {line}\n" for line in lines)

    def _read(self) -> str:
        interfaces = [
            {
                "interface": name,
                "up": True,
                "proto": proto,
                "l3_device": dev,
                "ipv4-address": [{"address": str(a.ip), "mask": a.network.prefixlen}],
                "ipv6-prefix-assignment": [{"address": "fd00:1::", "mask": 60}],
                "route": [],
            }
            for name, (dev, a, proto) in self.nets.items()
        ]
        if self.gateway:
            interfaces.append(
                {
                    "interface": "wan",
                    "proto": "static",
                    "l3_device": "eth1",
                    "ipv4-address": [{"address": "198.51.100.2", "mask": 24}],
                    "route": [{"target": "0.0.0.0", "mask": 0}],
                }
            )
        seen = list(self.seen)
        for other in self.home.routers.values():
            for dev, address, _ in other.nets.values():
                for mine, (own, here, _) in self.nets.items():
                    if other is not self and here.network == address.network:
                        assert mine
                        seen.append((str(address.ip), own, other.macs[dev]))
        parts = {
            "hash": self.file_hash(),
            "unsaved": self.unsaved,
            "dhcp": show(self.live),
            "interfaces": json.dumps({"interface": interfaces}),
            "links": "\n".join(
                f"{i}: {dev}: <UP> mtu 1500 \\    link/ether {mac.lower()} brd x"
                for i, (dev, mac) in enumerate(self.macs.items(), 1)
            ),
            "leases": "\n".join(
                f"{NOW + 3600} {mac.lower()} {ip} {name or '*'} *"
                for mac, ip, name in self.leases
            ),
            "odhcpd": json.dumps({"device": {"br-lan": {"leases": [{}, {}]}}}),
            "neighbours": "\n".join(
                f"{ip} dev {dev} lladdr {mac.lower()} ref 1 used 0/0/0 probes 1 STALE"
                for ip, dev, mac in seen
            ),
            "ranges": "\n".join(self.ranges().values()),
            "stamps": "\n".join(
                f"/var/run/dnsmasq.cfg01411c.{d}.dhcp" for d in self.paused
            ),
            "service": "/etc/init.d/dnsmasq\n" + ("123 122" if self.healthy() else ""),
            "ethers": "",
            "uptime": str(self.uptime),
        }
        body = "".join(f"{ds.REPLY} part {p}\n{parts[p]}\n" for p in ds.PARTS)
        return body + f"{ds.REPLY} part end\n"

    def _apply(self, command: str, data: bytes, window: int) -> list[str]:
        if self.state == ds.STATE_APPLIED:
            return ["error busy"]
        if self.unsaved:
            return ["error unsaved_changes"]
        if command != ds.apply_command(self.file_hash(), window):
            return ["error config_changed"]
        self.inputs.append(data)
        words = data.decode().splitlines()
        live = copy.deepcopy(self.saved)
        for action, text in zip(words[::2], words[1::2], strict=True):
            target, _, value = text.partition("=")
            path = target.removeprefix("dhcp.").split(".")
            if len(path) == 1:
                if action == ds.DELETE:
                    del live[path[0]]
                else:
                    live[path[0]] = {".type": value}
            elif action == ds.DELETE:
                del live[path[0]][path[1]]
            elif action == ds.SET:
                live[path[0]][path[1]] = value
            else:
                old = live[path[0]].get(path[1], [])
                old = old if isinstance(old, list) else [old]
                live[path[0]][path[1]] = [*old, value]
        self.live, self.state = live, ds.STATE_APPLIED
        self.up = "yes" if self.healthy() else "no"
        if self.up == "no":
            self.go_back()
        return ["ok"]

    def go_back(self) -> None:
        self.live, self.state = copy.deepcopy(self.saved), ds.STATE_REVERTED

    def _status(self) -> list[str]:
        return [f"state {self.state}", f"up {self.up}", "healthy yes", "ok"]

    def _confirm(self) -> list[str]:
        if self.state == ds.STATE_APPLIED:
            self.saved, self.state = copy.deepcopy(self.live), ds.STATE_CONFIRMED
        return ["ok"] if self.state == ds.STATE_CONFIRMED else ["error not_applied"]

    def _cancel(self) -> list[str]:
        if self.state == ds.STATE_APPLIED:
            self.go_back()
        return ["ok"]
