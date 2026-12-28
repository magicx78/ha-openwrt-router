"""Replace a broken router: what the new one takes over (pure logic).

The backup of another router must never be restored as it is: the names of
sockets and radios, the switch and the defaults belong to the hardware. This
module therefore starts from the configuration the *new* router came with and
moves the **tasks** of the old one onto it: name, address, networks, Wi-Fi,
firewall, DHCP. Whatever depends on the old hardware is translated (sockets,
radios) or left out and named, never copied blindly.

Input and output are parsed uci configs (``config_snapshot.parse_uci_file``).
They hold passwords: nothing here logs, and :class:`Item` carries only names.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

Section = dict[str, Any]
Config = dict[str, Section]

# Item states
TAKEN: Final = "taken"
CHANGED: Final = "changed"  # taken over, but not one to one
MISSING: Final = "missing"  # not taken over; a person has to look

# Why it cannot be done at all
BLOCK_TOO_OLD: Final = "new_too_old"
BLOCK_SAME: Final = "already_there"
BLOCK_INCOMPLETE: Final = "backup_incomplete"
BLOCK_PORTS: Final = "bad_ports"

# Configs of extra packages that hold tasks, with the package they need.
OPTIONAL: Final[Mapping[str, str]] = {
    "ddns": "ddns-scripts",
    "sqm": "sqm-scripts",
    "usteer": "usteer",
    "upnpd": "miniupnpd-nftables",
    "mwan3": "mwan3",
}
# Belongs to the device or to its web interface; nobody misses it.
_DEVICE_CONFIGS: Final = frozenset(
    {
        "luci",
        "ucitrack",
        "ubootenv",
        "fstab",
        "luci_statistics",
        "rpcd",
        "attendedsysupgrade",
        "lldpd",
    }
)
# Ways into the router: a wrong value locks everybody out.
_ACCESS_CONFIGS: Final = frozenset({"dropbear", "uhttpd"})
_CORE: Final = ("system", "network", "wireless", "dhcp", "firewall")

# Protocols netifd knows without a script
_BUILTIN_PROTOS: Final = frozenset({"none", "static"})
_PROTO_PACKAGES: Final[Mapping[str, str]] = {
    "wireguard": "wireguard-tools",
    "pppoe": "ppp-mod-pppoe",
    "qmi": "uqmi",
    "mbim": "umbim",
    "ncm": "comgt-ncm",
    "3g": "comgt",
    "modemmanager": "modemmanager",
    "batadv": "batctl-default",
    "batadv_hardif": "batctl-default",
    "gre": "gre",
    "vxlan": "vxlan",
    "relay": "relayd",
}
_SYSTEM_OPTIONS: Final = (
    "hostname",
    "description",
    "notes",
    "timezone",
    "zonename",
    "log_size",
    "log_ip",
    "log_port",
    "log_proto",
    "log_remote",
    "cronloglevel",
    "conloglevel",
)
_RADIO_OPTIONS: Final = ("country", "channel", "channels", "disabled", "legacy_rates")
# Files and paths that differ between releases
_DNS_FILES: Final = ("resolvfile", "leasefile")
_DNS_EXTRA_FILES: Final = (
    "serversfile",
    "confdir",
    "conffile",
    "addnhosts",
    "hostsfile",
)
_META: Final = (".type", ".name", ".anonymous", ".index")
_NAME: Final = re.compile(r"[A-Za-z0-9_-]+")
_PORT: Final = re.compile(r"[A-Za-z0-9_-]{1,15}")


@dataclass(frozen=True, slots=True)
class Facts:
    """The new router's hardware and software, from the router itself."""

    lan_ports: tuple[str, ...]
    wan_port: str | None
    protos: frozenset[str]
    mesh: bool
    sae: bool
    release: str = ""
    model: str = ""
    board: str = ""


@dataclass(frozen=True, slots=True)
class Item:
    """One line of the preview: a fixed code, a state and names."""

    code: str
    state: str
    names: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PortRow:
    """One socket of the old router and where its job goes."""

    old: str
    new: str | None
    job: str  # "wan", "lan" or "vlan"


@dataclass(slots=True)
class Takeover:
    """The result. ``configs`` holds only what changes on the new router."""

    configs: dict[str, Config] = field(default_factory=dict, repr=False)
    items: list[Item] = field(default_factory=list)
    ports: list[PortRow] = field(default_factory=list)
    new_ports: tuple[str, ...] = ()
    # True: the sockets of the old router differ, so the choice matters
    ports_matter: bool = False
    address: str | None = None
    gateway: bool = False
    access_points: int = 0
    block: str | None = None

    def note(self, code: str, state: str, names: Iterable[str] = ()) -> None:
        """Add a line once; an empty list of names is a line without names."""
        item = Item(code, state, tuple(dict.fromkeys(names)))
        if item not in self.items:
            self.items.append(item)


# --- small helpers -----------------------------------------------------------------


def is_on(value: Any) -> bool:
    """A uci switch that is on."""
    return str(value).strip().lower() in {"1", "yes", "on", "true", "enabled"}


def _of(config: Mapping[str, Section], kind: str) -> list[tuple[str, Section]]:
    return [(n, s) for n, s in config.items() if s.get(".type") == kind]


def _words(value: Any) -> list[str]:
    """A list option, or one written as text with blanks."""
    if isinstance(value, list):
        return [str(v) for v in value]
    return str(value).split() if value not in (None, "") else []


def _device_of(section: Mapping[str, Any]) -> str:
    """The device of an interface; ``ifname`` is the name before 21.02."""
    words = _words(section.get("device") or section.get("ifname"))
    return words[0] if words else ""


def addresses(section: Mapping[str, Any]) -> list[str]:
    """IPv4 addresses of an interface without the prefix."""
    found = []
    for word in _words(section.get("ipaddr")):
        try:
            found.append(str(ipaddress.IPv4Interface(word).ip))
        except ValueError:
            continue
    return found


def netmask(section: Mapping[str, Any]) -> str:
    """The netmask of the first address."""
    words = _words(section.get("ipaddr"))
    if words and "/" in words[0]:
        try:
            return str(ipaddress.IPv4Interface(words[0]).netmask)
        except ValueError:
            pass
    mask = str(section.get("netmask") or "255.255.255.0")
    try:
        return str(ipaddress.IPv4Network(f"0.0.0.0/{mask}").netmask)
    except ValueError:
        return "255.255.255.0"


def find_management(network: Mapping[str, Section], host: str) -> str | None:
    """The interface Home Assistant used: the one with ``host``, else ``lan``."""
    for name, section in _of(network, "interface"):
        if host in addresses(section):
            return name
    lan = network.get("lan")
    return "lan" if lan is not None and lan.get(".type") == "interface" else None


def serves_dhcp(dhcp: Mapping[str, Section], interface: str) -> bool:
    """The router hands out addresses on this interface."""
    return any(
        s.get("interface", n) == interface
        and not is_on(s.get("ignore"))
        and s.get("dhcpv4") != "disabled"
        and "start" in s
        for n, s in _of(dhcp, "dhcp")
    )


def band_of(section: Mapping[str, Any]) -> str:
    """``2g``, ``5g``, ``6g``, ``60g``; older releases only say ``hwmode``."""
    band = str(section.get("band") or "").lower()
    if band:
        return band
    mode = str(section.get("hwmode") or "").lower()
    if mode:
        return "60g" if "ad" in mode else "5g" if "a" in mode else "2g"
    channel = str(section.get("channel") or "")
    return "5g" if channel.isdigit() and int(channel) > 14 else "2g"


def read_facts(
    board: Mapping[str, Any],
    release: str,
    protos: Iterable[str],
    features: Iterable[str],
) -> Facts:
    """From ``/etc/board.json`` and the lists of :mod:`replace_shell`."""

    def part(value: Any, key: str) -> Mapping[str, Any]:
        found = value.get(key) if isinstance(value, Mapping) else None
        return found if isinstance(found, Mapping) else {}

    network = part(board, "network")
    lan, wan = part(network, "lan"), part(network, "wan")
    lan_ports = _words(lan.get("ports")) or _words(lan.get("device"))
    wan_ports = _words(wan.get("ports")) or _words(wan.get("device"))
    model = part(board, "model")
    has = frozenset(features)
    return Facts(
        lan_ports=tuple(p for p in lan_ports if p not in wan_ports),
        wan_port=wan_ports[0] if wan_ports else None,
        protos=frozenset(protos),
        mesh="mesh" in has,
        sae="sae" in has,
        release=release,
        model=str(model.get("name") or ""),
        board=str(model.get("id") or ""),
    )


# --- network -------------------------------------------------------------------------


class _Network:
    """Moves the networks onto the sockets of the new router."""

    def __init__(
        self,
        old: Mapping[str, Section],
        new: Mapping[str, Section],
        facts: Facts,
        choice: Mapping[str, str | None] | None,
        out: Takeover,
    ) -> None:
        self.old, self.new, self.facts, self.out = old, new, facts, out
        self.old_switch = bool(_of(old, "switch") or _of(old, "switch_vlan"))
        self.new_switch = bool(_of(new, "switch") or _of(new, "switch_vlan"))
        # Old style switches name VLANs, not sockets: nothing to translate.
        self.simple = self.old_switch or self.new_switch
        self.bridges = {
            str(s["name"]): s
            for _n, s in _of(old, "device")
            if s.get("type") == "bridge" and s.get("name")
        }
        self.switch_vlans = {
            str(s.get("vid") or s.get("vlan")) for _n, s in _of(old, "switch_vlan")
        }
        self.internet = {"wan"} | {
            _device_of(s)
            for n, s in _of(old, "interface")
            if n in ("wan", "wan6") and _device_of(s)
        }
        self.lan_bridge = self._lan_bridge()
        self.old_wan = self._old_wan()
        self.map = self._map_ports(choice or {})

    def _lan_bridge(self) -> str:
        lan = self.old.get("lan") or {}
        name = _device_of(lan).split(".")[0]
        return name if name in self.bridges else "br-lan"

    def _old_wan(self) -> str | None:
        """The socket to the internet: of the interface ``wan``, else none."""
        for name in ("wan", "wan6"):
            section = self.old.get(name)
            if section is not None and section.get(".type") == "interface":
                device = _device_of(section)
                base = device.split(".")[0]
                if base and not base.startswith("@") and base not in self.bridges:
                    return base
        return "wan" if "wan" in self._physical() else None

    def _physical(self) -> list[str]:
        """Sockets the old configuration names, in its order."""
        found: list[str] = []
        for section in self.bridges.values():
            found += [p.split(".")[0] for p in _words(section.get("ports"))]
        for _n, section in _of(self.old, "bridge-vlan"):
            found += [p.split(":")[0] for p in _words(section.get("ports"))]
        for _n, section in _of(self.old, "device"):
            if section.get("type") in ("8021q", "8021ad", "macvlan"):
                found += [w.split(".")[0] for w in _words(section.get("ifname"))[:1]]
        for _n, section in _of(self.old, "interface"):
            words = _words(section.get("device") or section.get("ifname"))
            found += [w.split(".")[0] for w in words if not w.startswith("@")]
        own = {str(s.get("name")) for _n, s in _of(self.old, "device") if s.get("type")}
        return [
            p
            for p in dict.fromkeys(found)
            if p
            and p not in own
            and p not in self.bridges
            and not re.match(
                r"(lo$|br-|bat|wg|tun|tap|phy|wlan|ath\d|ra\d|dsl|ppp|dummy)", p
            )
        ]

    def _job(self, port: str) -> str:
        if port == self.old_wan and not self._in_lan_bridge(port):
            return "wan"
        filtered = {str(s.get("device")) for _n, s in _of(self.old, "bridge-vlan")}
        lan = self.bridges.get(self.lan_bridge, {})
        plain = [p for p in _words(lan.get("ports")) if "." not in p]
        return "lan" if port in plain and self.lan_bridge not in filtered else "vlan"

    def _in_lan_bridge(self, port: str) -> bool:
        lan = self.bridges.get(self.lan_bridge, {})
        return port in _words(lan.get("ports"))

    def _map_ports(self, choice: Mapping[str, str | None]) -> dict[str, str | None]:
        facts = self.facts
        targets = [*facts.lan_ports, *([facts.wan_port] if facts.wan_port else [])]
        self.out.new_ports = tuple(targets)
        if self.simple:
            # Only the socket to the internet is known for sure.
            return {self.old_wan: facts.wan_port} if self.old_wan else {}
        ports = self._physical()
        found: dict[str, str | None] = {}
        for port in ports:
            if port in choice:
                found[port] = choice[port]
        used = {v for v in found.values() if v}
        if len(used) != sum(1 for v in found.values() if v) or not used <= set(targets):
            self.out.block = BLOCK_PORTS
            return {p: None for p in ports}

        def give(port: str, target: str | None) -> None:
            if port not in found and target in targets and target not in used:
                found[port] = target
                used.add(target)

        if self.old_wan:
            give(self.old_wan, facts.wan_port)
        for port in ports:
            give(port, port)
        # Sockets that carry something special first, plain ones after them.
        for port in sorted(ports, key=lambda p: self._job(p) == "lan"):
            free = [t for t in facts.lan_ports if t not in used]
            give(port, free[0] if free else None)
        for port in ports:
            found.setdefault(port, None)
        jobs = {p: self._job(p) for p in ports}
        self.out.ports = [PortRow(p, found[p], jobs[p]) for p in ports]
        self.out.ports_matter = "vlan" in jobs.values()
        lost = [p for p in ports if found[p] is None and jobs[p] != "lan"]
        if lost:
            self.out.note("socket_missing", MISSING, lost)
        elif sum(j == "lan" for j in jobs.values()) > len(facts.lan_ports):
            self.out.note("fewer_sockets", CHANGED)
        return found

    def device(self, name: str) -> str | None:
        """An old device name on the new router; None: it does not exist there."""
        if not name or name.startswith("@"):
            return name or None
        base, dot, vid = name.partition(".")
        if base in self.bridges or base.startswith("br-"):
            return None if self.simple and dot else name
        if self.simple:
            if self.old_wan is not None and base == self.old_wan:
                if not dot or not self.facts.wan_port:
                    return self.facts.wan_port if not dot else None
                if name not in self.internet:
                    return None  # another network behind the same cable
                if vid in self.switch_vlans:  # eth0.2 of an old switch is a socket
                    return self.facts.wan_port
                if self.new_switch:
                    self.out.note("provider_vlan", MISSING, [vid])
                    return self.facts.wan_port
                return f"{self.facts.wan_port}.{vid}"
            return None if self._is_socket(base) else name
        if base in self.map:
            target = self.map[base]
            return f"{target}{dot}{vid}" if target else None
        return name

    @staticmethod
    def _is_socket(base: str) -> bool:
        return re.match(r"(eth|lan|wan|switch|sw)\d*$", base) is not None

    def build(self) -> Config:
        """The whole new network config."""
        out: Config = {}
        shared = _of(self.old, "globals") or _of(self.new, "globals")
        out.update({n: dict(s) for n, s in shared})
        loopback = self.new.get("loopback") or self.old.get("loopback")
        if loopback:
            out["loopback"] = dict(loopback)
        self._hardware(out)
        self._devices(out)
        self._interfaces(out)
        known = {
            "globals",
            "device",
            "interface",
            "bridge-vlan",
            "switch",
            "switch_vlan",
            "switch_port",
        }
        for name, section in self.old.items():
            kind = str(section.get(".type"))
            if kind in ("atm-bridge", "dsl"):
                self.out.note("dsl_modem", MISSING)
            elif kind not in known:
                _put(out, name, dict(section))
        return out

    def _hardware(self, out: Config) -> None:
        """Sections that describe the new device stay as they are."""
        for name, section in self.new.items():
            kind = section.get(".type")
            if kind in (
                "switch",
                "switch_vlan",
                "switch_port",
                "atm-bridge",
                "dsl",
            ) or (kind == "device" and not section.get("type")):
                _put(out, name, dict(section))
        if self.old_switch and len(_of(self.old, "switch_vlan")) > 2:
            self.out.note("old_switch", MISSING)

    def _lan_ports(self) -> list[str]:
        """Sockets of the LAN bridge: all that have no other job."""
        facts = self.facts
        if self.new_switch:
            return next(
                (
                    _words(s.get("ports"))
                    for _n, s in _of(self.new, "device")
                    if s.get("name") == "br-lan"
                ),
                [],
            )
        old = _words(self.bridges.get(self.lan_bridge, {}).get("ports"))
        elsewhere = {
            target
            for port, target in self.map.items()
            if target and port not in old and target != facts.wan_port
        }
        ports = [p for p in facts.lan_ports if p not in elsewhere]
        # A pure access point often uses the internet socket as one more socket.
        for word in old:
            target = self.device(word)
            if target and target not in ports:
                ports.append(target)
        return ports

    def _devices(self, out: Config) -> None:
        lan_done = False
        for name, section in _of(self.old, "device"):
            item = {k: v for k, v in section.items() if k != "macaddr"}
            label = str(section.get("name") or "")
            if section.get("type") == "bridge":
                old_ports = _words(section.get("ports"))
                if label == self.lan_bridge:
                    lan_done = True
                    ports = self._lan_ports()
                    # A filtering bridge carries exactly the sockets it names.
                    if self._filtered(label):
                        ports = [t for t in map(self.device, old_ports) if t]
                        ports += [p for p in self._vlan_ports(label) if p not in ports]
                else:
                    ports = [t for t in map(self.device, old_ports) if t]
                    if len(ports) < len(old_ports) and self.simple:
                        self.out.note("wifi_only", MISSING, [label])
                item.pop("ports", None)
                if ports:
                    item["ports"] = ports
                else:
                    item["bridge_empty"] = "1"
                _put(out, name, item)
                continue
            if section.get("type"):
                if section.get("ifname"):
                    target = self.device(_words(section["ifname"])[0])
                    if target is None:
                        self.out.note("device_missing", MISSING, [label])
                        continue
                    item["ifname"] = target
                    base = _words(section["ifname"])[0]
                    if label.startswith(f"{base}."):
                        item["name"] = target + label[len(base) :]
                _put(out, name, item)
                continue
            # Settings of one socket (MTU, ...): added to the new one's section.
            target = self.device(label)
            extra = {k: v for k, v in item.items() if k not in (*_META, "name")}
            if target is None or not extra:
                continue
            for _n, there in _of(out, "device"):
                if there.get("name") == target and not there.get("type"):
                    there.update(extra)
                    break
            else:
                _put(out, name, {**item, "name": target})
        if not lan_done:
            _put(
                out,
                "ha_lan_bridge",
                {
                    ".type": "device",
                    "name": "br-lan",
                    "type": "bridge",
                    "ports": self._lan_ports(),
                },
            )
        for name, section in _of(self.old, "bridge-vlan"):
            if self.simple:
                self.out.note("old_switch", MISSING)
                break
            ports = []
            for word in _words(section.get("ports")):
                port, colon, flags = word.partition(":")
                target = self.device(port)
                if target:
                    ports.append(f"{target}{colon}{flags}")
            item = {k: v for k, v in section.items() if k != "ports"}
            if ports:
                item["ports"] = ports
            _put(out, name, item)

    def _filtered(self, bridge: str) -> bool:
        return not self.simple and any(
            s.get("device") == bridge for _n, s in _of(self.old, "bridge-vlan")
        )

    def _vlan_ports(self, bridge: str) -> list[str]:
        found = []
        for _n, section in _of(self.old, "bridge-vlan"):
            if section.get("device") == bridge:
                names = (w.split(":")[0] for w in _words(section.get("ports")))
                found += [t for t in map(self.device, names) if t]
        return list(dict.fromkeys(found))

    def _interfaces(self, out: Config) -> None:
        taken, no_proto = [], {}
        for name, section in _of(self.old, "interface"):
            if name == "loopback":
                continue
            item = {
                k: v
                for k, v in section.items()
                if k not in ("ifname", "device", "macaddr", "type")
            }
            device = _device_of(section)
            if section.get("type") == "bridge":  # before 21.02
                target = self._old_bridge(out, name, section)
            elif name == "lan" and (self.simple or not device):
                target = "br-lan" if self.lan_bridge == "br-lan" else self.lan_bridge
            else:
                target = self.device(device)
                if device and target is None:
                    self.out.note("network_no_socket", MISSING, [name])
                    if device.startswith("dsl"):
                        self.out.note("dsl_modem", MISSING)
            if device.startswith("dsl"):
                self.out.note("dsl_modem", MISSING)
                target = None
            if target:
                item["device"] = target
            _put(out, name, item)
            taken.append(name)
            proto = str(section.get("proto") or "none")
            if proto not in _BUILTIN_PROTOS and proto not in self.facts.protos:
                no_proto[_PROTO_PACKAGES.get(proto, proto)] = name
        self.out.note("networks", TAKEN, taken)
        if no_proto:
            self.out.note("package", MISSING, no_proto)

    def _old_bridge(self, out: Config, name: str, section: Section) -> str:
        """``option type bridge`` in the interface: its own device today."""
        label = f"br-{name}"
        if label != "br-lan" and not any(
            s.get("name") == label for _n, s in _of(out, "device")
        ):
            words = _words(section.get("ifname"))
            ports = [t for t in map(self.device, words) if t]
            item: Section = {".type": "device", "name": label, "type": "bridge"}
            if ports:
                item["ports"] = ports
            else:
                item["bridge_empty"] = "1"
            if len(ports) < len(words):
                self.out.note("wifi_only", MISSING, [name])
            _put(out, f"ha_{name}_bridge", item)
        return label


def _put(out: Config, name: str, section: Section) -> None:
    """Add a section under a free name; unnamed ones stay unnamed."""
    if name.startswith("@") or name in out:
        kind = section.get(".type")
        name = f"@{kind}[{sum(1 for s in out.values() if s.get('.type') == kind)}+]"
        while name in out:
            name += "+"
    out[name] = section


# --- Wi-Fi ---------------------------------------------------------------------------


def _wireless(old: Config, new: Config, facts: Facts, out: Takeover) -> Config:
    result: Config = {
        n: dict(s) for n, s in new.items() if s.get(".type") == "wifi-device"
    }
    free = {n: band_of(s) for n, s in result.items()}
    target: dict[str, str] = {}
    first: dict[str, str] = {}
    lost: list[str] = []
    for name, section in _of(old, "wifi-device"):
        band = band_of(section)
        match = next((n for n, b in free.items() if b == band), None)
        if match is not None:
            del free[match]
            first.setdefault(band, match)
            target[name] = match
            _radio(result[match], section, band)
        elif band in first:
            # Two radios of one band before, one now: they share it.
            target[name] = first[band]
        else:
            lost.append(band)
    for name in free:
        result[name]["disabled"] = "1"
    seen: set[tuple[Any, ...]] = set()
    taken: list[str] = []
    gone: list[str] = []
    needs: list[str] = []
    for name, section in _of(old, "wifi-iface"):
        label = str(section.get("ssid") or section.get("mesh_id") or name)
        radios = [target[d] for d in _words(section.get("device")) if d in target]
        if not radios:
            gone.append(label)
            continue
        mode = str(section.get("mode") or "ap").lower()
        item = {
            k: v
            for k, v in section.items()
            if k not in ("macaddr", "ifname") and not (k == "bssid" and mode == "ap")
        }
        if section.get("r0kh") or section.get("r1kh"):
            out.note("roaming_keys", MISSING, [label])
        if mode == "mesh" and not facts.mesh:
            needs.append("wpad-mesh-mbedtls")
        if "sae" in str(section.get("encryption")) and not facts.sae:
            needs.append("wpad-basic-mbedtls")
        taken.append(label)
        for radio in radios:
            key = (radio, mode, label, str(section.get("network")))
            if key in seen:  # two old radios became one
                continue
            seen.add(key)
            _put(result, name, {**item, "device": radio})
            radio_on = not is_on(result[radio].get("disabled"))
            if mode == "ap" and radio_on and not is_on(section.get("disabled")):
                out.access_points += 1
    for name, section in old.items():
        if section.get(".type") in ("wifi-vlan", "wifi-station"):
            _put(result, name, dict(section))
    if taken:
        out.note("wifi", TAKEN, taken)
    only_lost = [g for g in dict.fromkeys(gone) if g not in taken]
    if lost:
        out.note("band_missing", MISSING, sorted(set(lost)))
    if only_lost:
        out.note("wifi_missing", MISSING, only_lost)
    if needs:
        out.note("package", MISSING, needs)
    return result


def _radio(there: Section, section: Section, band: str) -> None:
    """Country and channel; width and power stay what the new radio likes."""
    for option in _RADIO_OPTIONS:
        if option in section:
            there[option] = section[option]
    if "disabled" not in section:
        there.pop("disabled", None)
    channel = str(section.get("channel") or "auto")
    allowed = channel.isdigit() and (
        band != "5g"
        or 36 <= int(channel) <= 144
        or int(channel) in (149, 153, 157, 161)
    )
    if not allowed:
        there["channel"] = "auto"


# --- the other configs -----------------------------------------------------------------


def _system(old: Config, new: Config, out: Takeover) -> Config:
    result = {n: dict(s) for n, s in new.items() if s.get(".type") != "timeserver"}
    source = next((s for _n, s in _of(old, "system")), {})
    for _name, section in _of(result, "system"):
        section.update({k: source[k] for k in _SYSTEM_OPTIONS if k in source})
        break
    for name, section in _of(old, "timeserver") or _of(new, "timeserver"):
        _put(result, name, dict(section))
    out.note("name", TAKEN, [str(source.get("hostname") or "OpenWrt")])
    return result


def _dhcp(old: Config, new: Config, out: Takeover) -> Config:
    result: Config = {}
    defaults = next((s for _n, s in _of(new, "dnsmasq")), {})
    files = []
    for name, section in old.items():
        item = dict(section)
        if section.get(".type") == "odhcpd":
            continue
        if section.get(".type") == "dnsmasq":
            for option in _DNS_FILES:
                item.pop(option, None)
                if option in defaults:
                    item[option] = defaults[option]
            for option in _DNS_EXTRA_FILES:
                if item.pop(option, None):
                    files.append(option)
        _put(result, name, item)
    for name, section in _of(new, "odhcpd"):
        _put(result, name, dict(section))
    if files:
        out.note("dns_files", MISSING)
    hosts = [str(s.get("name") or s.get("mac") or n) for n, s in _of(old, "host")]
    if hosts:
        out.note("fixed_addresses", TAKEN, hosts)
    if any("start" in s and not is_on(s.get("ignore")) for _n, s in _of(old, "dhcp")):
        out.note("dhcp", TAKEN)
    return result


def _firewall(old: Config, new: Config, out: Takeover) -> Config:
    result: Config = {}
    for name, section in old.items():
        if section.get(".type") == "include":
            if not any(_same(section, s) for _n, s in _of(new, "include")):
                out.note("firewall_files", MISSING)
            continue
        item = dict(section)
        if section.get(".type") == "defaults" and item.pop("flow_offloading_hw", None):
            out.note("hardware_offload", MISSING)
        _put(result, name, item)
    for name, section in _of(new, "include"):
        _put(result, name, dict(section))
    out.note("firewall", TAKEN)
    forwards = [str(s.get("name") or n) for n, s in _of(old, "redirect")]
    if forwards:
        out.note("port_forwards", TAKEN, forwards)
    return result


def _same(one: Section, two: Section) -> bool:
    return one.get("path") == two.get("path")


def _optional(
    old: Mapping[str, Config], new: Mapping[str, Config], net: _Network, out: Takeover
) -> None:
    missing = []
    for name, package in OPTIONAL.items():
        if name not in old or not any(old[name].values()):
            continue
        if name not in new:
            missing.append(package)
            continue
        config = {n: dict(s) for n, s in old[name].items()}
        if name == "sqm":
            for section in config.values():
                target = net.device(str(section.get("interface") or ""))
                if target:
                    section["interface"] = target
        out.configs[name] = config
        out.note("extra", TAKEN, [package])
    if missing:
        out.note("package", MISSING, missing)
    skip = {*_CORE, *OPTIONAL, *_DEVICE_CONFIGS, *_ACCESS_CONFIGS}
    # A file whose sections are all switched off is what a package brings along.
    others = [
        name
        for name, config in old.items()
        if name not in skip
        and any(s and not is_on(s.get("disabled")) for s in config.values())
    ]
    if others:
        out.note("other_configs", MISSING, sorted(others))
    if _ACCESS_CONFIGS & set(old):
        out.note("access", MISSING)


# --- the whole thing --------------------------------------------------------------------


def _version(text: str) -> tuple[int, int] | None:
    match = re.match(r"(\d+)\.(\d+)", text)
    return (int(match[1]), int(match[2])) if match else None


def plan_takeover(
    old: Mapping[str, Config],
    new: Mapping[str, Config],
    facts: Facts,
    host: str,
    *,
    files: Iterable[str] = (),
    ports: Mapping[str, str | None] | None = None,
) -> Takeover:
    """What the new router looks like afterwards.

    ``old``: the configs of the backup. ``new``: the ones on the new router now.
    ``host``: the address Home Assistant knew the old router by. ``files``:
    paths in the backup, only to name what is not taken over. ``ports``: an
    administrator's choice, old socket to new socket or None.
    """
    out = Takeover()
    version = _version(facts.release)
    if version is not None and version < (21, 2):
        out.block = BLOCK_TOO_OLD
        return out
    if any(name not in old for name in ("network", "system")) or "network" not in new:
        out.block = BLOCK_INCOMPLETE
        return out
    if _looks_like(old, new):
        out.block = BLOCK_SAME
        return out
    net = _Network(old["network"], new["network"], facts, ports, out)
    out.configs["system"] = _system(old["system"], new.get("system", {}), out)
    network = out.configs["network"] = net.build()
    if out.block:
        out.configs.clear()
        return out
    management = find_management(old["network"], host)
    lan = old["network"].get(management or "", {})
    if lan.get("proto") == "static" and addresses(lan):
        known = addresses(lan)
        out.address = host if host in known else known[0]
        out.note("address", TAKEN, [out.address])
    else:
        out.note("address_by_dhcp", CHANGED)
    out.gateway = any(
        n in ("wan", "wwan") and s.get("proto") not in (None, "none")
        for n, s in _of(network, "interface")
    )
    if "wireless" in old:
        if _of(new.get("wireless", {}), "wifi-device"):
            out.configs["wireless"] = _wireless(
                old["wireless"], new["wireless"], facts, out
            )
        elif _of(old["wireless"], "wifi-iface"):
            out.note("no_radio", MISSING)
    for name, build in (("dhcp", _dhcp), ("firewall", _firewall)):
        if name not in old:
            continue
        if name in new:
            out.configs[name] = build(old[name], new[name], out)
        else:
            out.note("package", MISSING, ["dnsmasq" if name == "dhcp" else "firewall4"])
    _optional(old, new, net, out)
    paths = tuple(files)
    if any(p.endswith("etc/dropbear/authorized_keys") for p in paths):
        out.note("ssh_keys", MISSING)
    if any("etc/crontabs/" in p for p in paths):
        out.note("cron", MISSING)
    own = _own_networks(new, old)
    if own:
        out.note("replaced_wifi", CHANGED, own)
    order = {MISSING: 0, CHANGED: 1, TAKEN: 2}
    out.items = _merge(out.items)
    out.items.sort(key=lambda i: order[i.state])
    return out


def _merge(items: list[Item]) -> list[Item]:
    """One line per code: the names of several findings together."""
    found: dict[tuple[str, str], list[str]] = {}
    for item in items:
        found.setdefault((item.code, item.state), []).extend(item.names)
    return [Item(c, s, tuple(dict.fromkeys(n))) for (c, s), n in found.items()]


def _names(configs: Mapping[str, Config]) -> set[str]:
    return {
        str(s.get("ssid"))
        for _n, s in _of(configs.get("wireless", {}), "wifi-iface")
        if s.get("ssid") and not is_on(s.get("disabled"))
    }


def _own_networks(new: Mapping[str, Config], old: Mapping[str, Config]) -> list[str]:
    """Wi-Fi networks somebody made on the new router; they go away."""
    return sorted(_names(new) - _names(old) - {"OpenWrt"})


def _looks_like(old: Mapping[str, Config], new: Mapping[str, Config]) -> bool:
    """The router has the old one's name already: it is that router."""

    def name(configs: Mapping[str, Config]) -> Any:
        return next(
            (s.get("hostname") for _n, s in _of(configs.get("system", {}), "system")),
            None,
        )

    return (
        name(old) == name(new) and name(new) != "OpenWrt" and _names(old) == _names(new)
    )


def looks_new(configs: Mapping[str, Config]) -> bool:
    """A router nobody has set up yet: the default name and no Wi-Fi of its own."""
    system = next((s for _n, s in _of(configs.get("system", {}), "system")), {})
    return str(system.get("hostname") or "OpenWrt") == "OpenWrt" and not (
        _names(configs) - {"OpenWrt"}
    )


# --- text ---------------------------------------------------------------------------------


def render_uci(config: Mapping[str, Section]) -> str:
    """A config file as uci reads it."""
    lines: list[str] = []
    for name, section in config.items():
        kind = str(section[".type"])
        if not _NAME.fullmatch(kind):
            raise ValueError("not a section type")
        named = not name.startswith("@") and not section.get(".anonymous")
        if named and not _NAME.fullmatch(name):
            raise ValueError("not a section name")
        lines.append(f"\nconfig {kind} {_quote(name)}" if named else f"\nconfig {kind}")
        for option, value in section.items():
            if option in _META:
                continue
            if not _NAME.fullmatch(option):
                raise ValueError("not an option name")
            if isinstance(value, list):
                lines += [f"\tlist {option} {_quote(v)}" for v in value]
            else:
                lines.append(f"\toption {option} {_quote(value)}")
    return "\n".join(lines) + "\n"


def _quote(value: Any) -> str:
    text = str(value)
    if "\0" in text:
        raise ValueError("not a uci value")
    return "'" + text.replace("'", "'\\''") + "'"


def valid_ports(value: Any) -> bool:
    """A socket choice from the panel: names to names or None."""
    return (
        isinstance(value, dict)
        and len(value) <= 64
        and all(
            isinstance(k, str)
            and _PORT.fullmatch(k)
            and (v is None or (isinstance(v, str) and _PORT.fullmatch(v)))
            for k, v in value.items()
        )
    )


# --- the start file ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Start:
    """How the new router gets onto the network, before anything else."""

    address: str
    netmask: str
    gateway: str | None
    dns: tuple[str, ...]
    is_gateway: bool


def plan_start(old: Mapping[str, Config], host: str) -> Start | str:
    """The address for the start file, or a code why there is none."""
    network = old.get("network", {})
    name = find_management(network, host)
    section = network.get(name or "", {})
    known = addresses(section)
    if section.get("proto") != "static" or not known:
        return "address_by_dhcp"
    device = _device_of(section)
    bridge, dot, vid = device.partition(".")
    if dot and vid.isdigit():
        for _n, vlan in _of(network, "bridge-vlan"):
            if vlan.get("device") == bridge and str(vlan.get("vlan")) == vid:
                words = _words(vlan.get("ports"))
                if words and all(w.partition(":")[2].startswith("t") for w in words):
                    return "address_tagged"
    gateway = str(section.get("gateway") or "")
    dns = []
    for word in _words(section.get("dns")):
        try:
            dns.append(str(ipaddress.IPv4Address(word)))
        except ValueError:
            continue
    try:
        gateway = str(ipaddress.IPv4Address(gateway))
    except ValueError:
        gateway = ""
    return Start(
        host if host in known else known[0],
        netmask(section),
        gateway or None,
        tuple(dns),
        serves_dhcp(old.get("dhcp", {}), name or "lan"),
    )


START_PATH: Final = "etc/uci-defaults/99-ha-start"


def start_script(start: Start) -> str:
    """Runs once at the next start of the new router. Holds no password.

    A router that is not the main one uses every socket for the home network
    and hands out no addresses, so any cable into any socket works.
    """
    lines = [
        "uci -q delete network.lan.ipaddr",
        "uci -q delete network.lan.netmask",
        "uci set network.lan.proto='static'",
        f"uci set network.lan.ipaddr='{ipaddress.IPv4Address(start.address)}'",
        f"uci set network.lan.netmask='{ipaddress.IPv4Address(start.netmask)}'",
    ]
    if not start.is_gateway:
        if start.gateway:
            lines.append(
                f"uci set network.lan.gateway='{ipaddress.IPv4Address(start.gateway)}'"
            )
        lines += [
            f"uci add_list network.lan.dns='{ipaddress.IPv4Address(d)}'"
            for d in start.dns
        ]
        lines += [
            "uci -q set dhcp.lan.ignore='1'",
            "w=$(uci -q get network.wan.device)",
            "b=$(uci -q show network | sed -n \"s/^network\\.\\(.*\\)\\.name='br-lan'$/\\1/p\" | head -n1)",
            '[ -z "$w" ] || [ -z "$b" ] || {',
            '\tuci add_list "network.$b.ports=$w"',
            "\tuci -q delete network.wan",
            "\tuci -q delete network.wan6",
            "}",
            "uci -q commit dhcp",
        ]
    return "\n".join([*lines, "uci commit network", "exit 0", ""])
