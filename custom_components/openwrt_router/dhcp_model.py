"""DHCP of all routers: what is there, what is wrong, what a change does.

Pure logic without Home Assistant and without a router call (docs/dhcp.md).
:func:`parse_reading` reads the answer of ``dhcp_shell.read_command``,
:func:`group_networks` puts the networks of all routers together and finds the
problems, :func:`plan_change` checks a change and says what it does. Router
output is untrusted: every value is checked, nothing is executed.

A change is one :class:`Edit`: one section of ``/etc/config/dhcp`` before and
after. Taking it back is the same edit the other way round.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from ipaddress import AddressValueError, IPv4Address, IPv4Network, NetmaskValueError
from typing import Any, Final

from .dhcp_shell import ADD, DELETE, SET, Step
from .mac_utils import is_locally_administered, is_mac

# Kinds of a change
RESERVE: Final = "reserve"
RELEASE: Final = "release"
POOL: Final = "pool"
SERVER: Final = "server"

# What an address of a device is
FIXED: Final = "fixed"  # reserved on the router
LEASE: Final = "lease"  # given out for a while
SELF: Final = "self"  # set on the device itself
# The router restarted less than a lease time ago. Its list of leases is gone,
# so it cannot say whether the address came from it.
UNSURE: Final = "unsure"
ROUTER: Final = "router"  # one of our own routers

NEARLY_FULL_PCT: Final = 85
DEFAULT_LEASE: Final = "12h"
MIN_LEASE_S: Final = 120
MAX_OPTIONS: Final = 32

_LEASE_TIME: Final = re.compile(r"(\d{1,8})([smhdw]?)")
_UNIT_S: Final = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
_HOSTNAME: Final = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")
_HOSTID: Final = re.compile(r"[0-9a-fA-F]{1,8}")
_OPTION: Final = re.compile(
    r"(?:(?:tag|net):!?[A-Za-z0-9_-]{1,32},)*"
    r"(?:\d{1,3}|option6?:[a-z0-9-]{1,40})(?:,[\x20-\x7e]{0,200})?"
)
_SECTION_OK: Final = re.compile(r"[A-Za-z0-9_]{1,32}")
_LISTS: Final = frozenset(
    {"dhcp_option", "dhcp_option_force", "ra_flags", "dns", "domain", "tag"}
    | {"match_tag", "interface_name"}
)
# Options of a host section that only say who gets which address.
_PLAIN_HOST: Final = frozenset({"mac", "ip", "name", "dns", "leasetime", "hostid"})
_IPV6_MODES: Final = ("server", "relay", "hybrid", "disabled")
_NEIGHBOUR_USED: Final = frozenset({"REACHABLE", "STALE", "DELAY", "PROBE"})


class ChangeRefused(Exception):
    """A change that must not be made; ``reason`` is a fixed code."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


# --- reading one router ----------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Lease:
    """One address the router gave out."""

    mac: str
    ip: IPv4Address
    name: str | None
    expires: int | None  # None: never


@dataclass(frozen=True, slots=True)
class Reading:
    """What one router says about DHCP."""

    file_hash: str | None  # None: read without SSH, cannot be changed
    unsaved: bool
    config: Mapping[str, Mapping[str, Any]]
    interfaces: tuple[Mapping[str, Any], ...]
    links: Mapping[str, str]  # device -> MAC
    leases: tuple[Lease, ...]
    leases6: Mapping[str, int]  # device -> devices with an IPv6 lease
    neighbours: tuple[tuple[IPv4Address, str, str], ...]  # ip, device, MAC
    ranges: tuple[tuple[IPv4Address, IPv4Address | None], ...] | None
    paused_on: frozenset[str]  # devices where another server answered at start
    running: bool | None
    ethers: tuple[tuple[str, IPv4Address], ...] = ()
    uptime: int | None = None  # seconds since the router started


def _mac(value: Any) -> str | None:
    return value.strip().upper().replace("-", ":") if is_mac(value) else None


def _ip(value: Any) -> IPv4Address | None:
    try:
        return IPv4Address(str(value).strip())
    except (AddressValueError, ValueError):
        return None


def as_list(value: Any) -> list[str]:
    """A uci value that may be a list or one text."""
    if value is None:
        return []
    return [str(v) for v in value] if isinstance(value, list | tuple) else [str(value)]


def _true(value: Any) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "on", "enabled")


def parse_leases(text: str) -> tuple[Lease, ...]:
    """The lease file of dnsmasq; IPv6 lines and broken ones are left out."""
    found = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 4 or not parts[0].isdigit():
            continue
        mac, ip = _mac(parts[1]), _ip(parts[2])
        if mac and ip:
            name = parts[3] if parts[3] != "*" else None
            found.append(Lease(mac, ip, name, int(parts[0]) or None))
    return tuple(found)


def _neighbours(text: str) -> tuple[tuple[IPv4Address, str, str], ...]:
    found = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 5 or "lladdr" not in parts or "dev" not in parts[:-1]:
            continue
        ip, mac = _ip(parts[0]), _mac(parts[parts.index("lladdr") + 1 :][0])
        if ip and mac and parts[-1] in _NEIGHBOUR_USED:
            found.append((ip, parts[parts.index("dev") + 1], mac))
    return tuple(found)


def _links(text: str) -> dict[str, str]:
    found = {}
    for line in text.splitlines():
        match = re.match(r"\d+: ([^:@\s]+).*link/ether ([0-9a-fA-F:]{17})", line)
        if match and (mac := _mac(match.group(2))):
            found[match.group(1)] = mac
    return found


def _ranges(text: str) -> tuple[tuple[IPv4Address, IPv4Address | None], ...]:
    found = []
    for line in text.splitlines():
        addresses = [_ip(p) for p in line.partition("=")[2].split(",")]
        known = [a for a in addresses if a]
        if known:
            # start, end, netmask; "static" instead of the end
            static = ",static," in line
            found.append((known[0], None if static else known[1 if known[1:] else 0]))
    return tuple(found)


def _json(text: str) -> Mapping[str, Any]:
    try:
        value = json.loads(text)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _leases6(text: str) -> dict[str, int]:
    devices = _json(text).get("device")
    if not isinstance(devices, dict):
        return {}
    return {
        str(name): len(item["leases"])
        for name, item in devices.items()
        if isinstance(item, dict) and isinstance(item.get("leases"), list)
    }


def interface_list(dump: Any) -> tuple[Mapping[str, Any], ...]:
    """The interfaces of ``network.interface dump``."""
    found = dump.get("interface") if isinstance(dump, Mapping) else None
    return tuple(i for i in found or () if isinstance(i, dict))


def parse_reading(
    parts: Mapping[str, str], config: Mapping[str, Mapping[str, Any]]
) -> Reading:
    """One router's answer; ``config`` is the parsed ``uci show dhcp``."""
    ethers = []
    for line in parts["ethers"].splitlines():
        words = line.split("#", 1)[0].split()
        if len(words) == 2 and (mac := _mac(words[0])) and (ip := _ip(words[1])):
            ethers.append((mac, ip))
    service = parts["service"].split()
    return Reading(
        file_hash=parts["hash"] or None,
        unsaved=bool(parts["unsaved"]),
        config=config,
        interfaces=interface_list(_json(parts["interfaces"])),
        links=_links(parts["links"]),
        leases=parse_leases(parts["leases"]),
        leases6=_leases6(parts["odhcpd"]),
        neighbours=_neighbours(parts["neighbours"]),
        ranges=_ranges(parts["ranges"]),
        paused_on=frozenset(
            name.removesuffix(".dhcp").split(".", 3)[-1]
            for name in parts["stamps"].splitlines()
        ),
        # not installed counts as "not running", which is right: nobody serves
        running=any(word.isdigit() for word in service),
        ethers=tuple(ethers),
        uptime=int(up) if (up := parts["uptime"].strip()).isdigit() else None,
    )


# --- the networks of one router ---------------------------------------------------


@dataclass(frozen=True, slots=True)
class RouterInput:
    """One router of the fleet; ``reading`` None: it did not answer."""

    entry_id: str
    title: str
    gateway: bool
    reading: Reading | None


@dataclass(frozen=True, slots=True)
class Host:
    """One reserved address."""

    section: str | None  # None: from /etc/ethers, not changeable here
    macs: tuple[str, ...]
    ip: IPv4Address | None
    name: str | None
    options: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class RouterNet:
    """One network on one router."""

    router: RouterInput
    interface: str
    device: str
    proto: str
    address: IPv4Address
    subnet: IPv4Network
    section: str | None
    options: Mapping[str, Any]
    active: bool  # set up to hand out addresses
    serves: bool  # really does
    first: IPv4Address
    last: IPv4Address
    prefixes: tuple[str, ...]

    @property
    def reading(self) -> Reading:
        """The answer this network comes from."""
        assert self.router.reading is not None
        return self.router.reading

    @property
    def paused(self) -> bool:
        """It found another server when it started and stays silent."""
        return self.active and not self.serves and self.device in self.reading.paused_on

    @property
    def size(self) -> int:
        """Number of addresses it hands out."""
        return max(0, int(self.last) - int(self.first) + 1)

    @property
    def forgot_leases(self) -> bool:
        """Restarted less than a lease time ago: not every device is back in its list."""
        up = self.reading.uptime
        lease = lease_seconds(self.options.get("leasetime") or DEFAULT_LEASE)
        # 0 is "infinite": such a device never asks again
        return up is not None and lease is not None and (lease == 0 or up < lease)

    def inside(self, ip: IPv4Address) -> bool:
        """``ip`` is in the range that is handed out."""
        return self.first <= ip <= self.last


def options_of(section: Mapping[str, Any]) -> dict[str, Any]:
    """The options of a section without uci's own fields."""
    return {k: v for k, v in section.items() if not k.startswith(".")}


def hosts_of(reading: Reading) -> list[Host]:
    """The reserved addresses that are in force on this router."""
    found = [
        Host(
            name,
            tuple(
                m
                for value in as_list(section.get("mac"))
                for word in value.split()
                if (m := _mac(word))
            ),
            _ip(section["ip"]) if section.get("ip") else None,
            str(section["name"]) if section.get("name") else None,
            options_of(section),
        )
        for name, section in reading.config.items()
        if section.get(".type") == "host" and _true(section.get("enable", "1"))
    ]
    return found + [Host(None, (mac,), ip, None) for mac, ip in reading.ethers]


def _offset(value: Any, default: int) -> int:
    text = str(value if value is not None else default).strip()
    return int(text) if text.isdigit() else default


def span(
    subnet: IPv4Network, options: Mapping[str, Any]
) -> tuple[IPv4Address, IPv4Address]:
    """First and last address of a range as OpenWrt works it out."""
    low, high = int(subnet.network_address) + 1, int(subnet.broadcast_address) - 1
    first = int(subnet.network_address) + _offset(options.get("start"), 100)
    last = first + _offset(options.get("limit"), 150) - 1
    first = min(max(first, low), high)
    return IPv4Address(first), IPv4Address(max(first - 1, min(last, high)))


def _is_uplink(interface: Mapping[str, Any], gateway: bool) -> bool:
    if str(interface.get("interface", "")).lower().startswith("wan"):
        return True
    return gateway and any(
        isinstance(r, dict) and r.get("target") == "0.0.0.0" and r.get("mask") == 0
        for r in interface.get("route") or ()
    )


def _prefixes(interface: Mapping[str, Any]) -> tuple[str, ...]:
    found = []
    for item in interface.get("ipv6-prefix-assignment") or ():
        if isinstance(item, dict) and item.get("address"):
            found.append(f"{item['address']}/{item.get('mask', 64)}")
    return tuple(found)


def nets_of(router: RouterInput) -> list[RouterNet]:
    """The home networks of one router, never the side to the internet."""
    reading = router.reading
    if reading is None:
        return []
    found: list[RouterNet] = []
    for interface in reading.interfaces:
        name = str(interface.get("interface", ""))
        proto = str(interface.get("proto", ""))
        addresses = interface.get("ipv4-address") or ()
        if proto not in ("static", "dhcp") or _is_uplink(interface, router.gateway):
            continue
        if not addresses or not isinstance(addresses[0], dict):
            continue
        try:
            address = IPv4Address(addresses[0].get("address"))
            subnet = IPv4Network((address, int(addresses[0].get("mask"))), strict=False)
        except (AddressValueError, NetmaskValueError, ValueError, TypeError):
            continue
        if address.is_loopback or subnet.prefixlen > 30:
            continue
        section, options = next(
            (
                (key, options_of(value))
                for key, value in reading.config.items()
                if value.get(".type") == "dhcp" and value.get("interface") == name
            ),
            (None, {}),
        )
        active = (
            section is not None
            and proto == "static"
            and not _true(options.get("ignore", "0"))
            and options.get("dhcpv4") != "disabled"
        )
        first, last = span(subnet, options)
        serves = active and reading.running is not False
        if reading.ranges is not None:
            real = next((r for r in reading.ranges if r[0] in subnet), None)
            serves = serves and real is not None
            if serves and real is not None and real[1] is not None:
                first, last = real[0], real[1]
        found.append(
            RouterNet(
                router=router,
                interface=name,
                device=str(interface.get("l3_device") or interface.get("device") or ""),
                proto=proto,
                address=address,
                subnet=subnet,
                section=section,
                options=options,
                active=active,
                serves=serves,
                first=first,
                last=last,
                prefixes=_prefixes(interface),
            )
        )
    return found


# --- the networks of all routers -----------------------------------------------------


@dataclass(slots=True)
class Network:
    """One home network with every router that is in it."""

    subnet: IPv4Network
    nets: list[RouterNet]
    sure: bool = True  # the routers have seen each other in this network

    @property
    def servers(self) -> list[RouterNet]:
        """Who hands out addresses here."""
        return [n for n in self.nets if n.serves]

    @property
    def main(self) -> RouterNet:
        """The router that matters: it serves, else it could, gateway first."""
        return min(
            self.nets,
            key=lambda n: (not n.serves, not n.active, not n.router.gateway, n.address),
        )

    @property
    def id(self) -> str:
        """Stable as long as the network keeps its address and gateway."""
        first = min(self.nets, key=lambda n: (not n.router.gateway, n.router.entry_id))
        return f"{self.subnet.network_address}-{first.router.entry_id}"


def sees(a: RouterNet, b: RouterNet) -> bool:
    """One of the two routers has seen the other in this network."""

    def seen(one: RouterNet, other: RouterNet) -> bool:
        macs = set(other.reading.links.values())
        return any(
            ip == other.address and dev == one.device and mac in macs
            for ip, dev, mac in one.reading.neighbours
        )

    return seen(a, b) or seen(b, a)


def group_networks(routers: Sequence[RouterInput]) -> list[Network]:
    """Put the same network of several routers together.

    Same addresses are the same network when the routers have seen each other
    in it. Without that proof it is assumed (``sure`` False) unless there are
    several internet routers, which may be different homes.
    """
    homes = sum(r.gateway for r in routers)
    networks: list[Network] = []
    for net in (n for r in routers for n in nets_of(r)):
        matching = [w for w in networks if w.subnet == net.subnet]
        linked = [w for w in matching if any(sees(net, n) for n in w.nets)]
        if linked:
            home = linked[0]
            home.nets.append(net)
            for other in linked[1:]:
                home.nets += other.nets
                networks.remove(other)
        elif matching and homes <= 1:
            matching[0].nets.append(net)
        else:
            networks.append(Network(net.subnet, [net]))
    for network in networks:
        reached = {0}
        grew = True
        while grew:
            more = {
                j
                for i in reached
                for j in range(len(network.nets))
                if j not in reached and sees(network.nets[i], network.nets[j])
            }
            grew = bool(more)
            reached |= more
        network.sure = len(reached) == len(network.nets)
    return sorted(
        networks, key=lambda n: (n.main.interface != "lan", n.subnet.network_address)
    )


@dataclass(slots=True)
class Device:
    """One device in a network."""

    mac: str
    ip: IPv4Address | None
    kind: str
    name: str | None = None  # what the device calls itself, or the host entry
    reserved: IPv4Address | None = None
    host: Host | None = None
    entry_id: str | None = None  # the router with the reservation
    expires: int | None = None


def devices_of(network: Network, own: Mapping[str, str]) -> list[Device]:
    """Everything with an address here; ``own``: MAC -> title of our routers."""
    found: dict[str, Device] = {}
    main = network.main
    serving = network.servers or [main]
    for net in serving:
        for lease in net.reading.leases:
            if lease.ip in network.subnet:
                found[lease.mac] = Device(
                    lease.mac, lease.ip, LEASE, lease.name, expires=lease.expires
                )
    for net in network.nets:
        for ip, device, mac in net.reading.neighbours:
            if device == net.device and ip in network.subnet and mac not in found:
                found[mac] = Device(mac, ip, SELF)
    for net in network.nets:
        for mac in (net.reading.links.get(net.device),):
            if mac:
                found[mac] = Device(mac, net.address, ROUTER)
    for mac, device in found.items():
        if mac in own and device.kind == SELF:
            device.kind = ROUTER
        elif device.kind == SELF and any(
            n.forgot_leases and n.inside(device.ip) for n in serving
        ):
            device.kind = UNSURE
    for net in serving:
        for host in hosts_of(net.reading):
            if host.ip is None or host.ip not in network.subnet or not host.macs:
                continue
            seen = next((m for m in host.macs if m in found), host.macs[0])
            device = found.setdefault(seen, Device(seen, None, FIXED))
            if device.kind != ROUTER:
                device.kind = FIXED
            device.reserved, device.host = host.ip, host
            device.entry_id = net.router.entry_id
            device.name = own.get(seen) or device.name or host.name
    for mac, device in found.items():
        if device.kind == ROUTER and not device.name:
            device.name = own.get(mac)
    return sorted(
        found.values(), key=lambda d: int(d.ip or d.reserved or IPv4Address(0))
    )


@dataclass(frozen=True, slots=True)
class Finding:
    """One problem; the panel writes the words. ``fix`` is a ready change."""

    kind: str
    tone: str  # bad, warn, info
    data: Mapping[str, Any]
    fix: Mapping[str, Any] | None = None


def _used(network: Network, net: RouterNet, devices: Iterable[Device]) -> int:
    """Addresses of the range that are taken or kept for somebody."""
    taken = {d.ip for d in devices if d.ip and net.inside(d.ip)}
    taken |= {d.reserved for d in devices if d.reserved and net.inside(d.reserved)}
    return len(taken)


def suggest_range(
    net: RouterNet, devices: Iterable[Device]
) -> tuple[IPv4Address, IPv4Address] | None:
    """A larger range without an address somebody has set by hand."""
    blocked = {int(d.ip) for d in devices if d.ip and d.kind in (SELF, UNSURE, ROUTER)}
    blocked.add(int(net.address))
    first, last = int(net.first), int(net.last)
    top, bottom = (
        int(net.subnet.broadcast_address) - 1,
        int(net.subnet.network_address) + 2,
    )
    while last < top and last + 1 not in blocked:
        last += 1
    while last - first + 1 < 2 * net.size and first > bottom:
        if first - 1 in blocked:
            break
        first -= 1
    if last - first + 1 < net.size + max(5, net.size // 4):
        return None
    return IPv4Address(first), IPv4Address(last)


def _server_findings(
    network: Network, foreign: Mapping[tuple[str, str], str]
) -> list[Finding]:
    found: list[Finding] = []
    servers = network.servers
    if len(servers) > 1:
        extra = max(servers, key=lambda n: (not n.router.gateway, n.address))
        found.append(
            Finding(
                "two_servers",
                "bad" if network.sure else "warn",
                {"routers": [n.router.title for n in servers], "sure": network.sure},
                {
                    "kind": SERVER,
                    "router": extra.router.entry_id,
                    "interface": extra.interface,
                    "on": False,
                },
            )
        )
    own = {str(n.address) for n in servers}
    for net in network.nets:
        ip = foreign.get((net.router.entry_id, net.interface))
        if not ip or ip in own:
            continue
        # nobody of ours serves: then it is simply the one who does
        kind = "foreign_server" if servers else "served_elsewhere"
        found.append(Finding(kind, "bad" if servers else "info", {"ip": ip}))
        break
    for net in network.nets:
        data = {"router": net.router.title}
        if net.active and net.reading.running is False:
            found.append(Finding("stopped", "bad", data))
        elif net.paused:
            found.append(Finding("paused", "warn", data))
        elif net.active and not net.serves:
            found.append(Finding("not_serving", "bad", data))
    if not any(n.active for n in network.nets) and not found:
        found.append(Finding("no_server", "info", {}))
    return found


def _same_router(device: Device, holder: Device) -> bool:
    """One of our routers sits on its own reservation, with another of its MACs."""
    return (
        holder.kind == ROUTER
        and bool(holder.name and device.name)
        and str(holder.name).casefold() == str(device.name).casefold()
    )


def _address_findings(network: Network, devices: list[Device]) -> list[Finding]:
    found: list[Finding] = []
    for net in network.servers:
        used = _used(network, net, devices)
        pct = round(100 * used / net.size) if net.size else 100
        if pct >= NEARLY_FULL_PCT:
            larger = suggest_range(net, devices)
            fix = larger and {
                "kind": POOL,
                "router": net.router.entry_id,
                "interface": net.interface,
                "first": str(larger[0]),
                "last": str(larger[1]),
            }
            full = used >= net.size
            found.append(
                Finding(
                    "full" if full else "nearly_full",
                    "bad" if full else "warn",
                    {"used": used, "size": net.size, "router": net.router.title},
                    fix or None,
                )
            )
    by_ip: dict[tuple[str, IPv4Address], list[Host]] = {}
    for net in network.servers or [network.main]:
        for host in hosts_of(net.reading):
            if host.ip in network.subnet and host.section:
                by_ip.setdefault((net.router.entry_id, host.ip), []).append(host)
    for (entry_id, ip), hosts in by_ip.items():
        if len(hosts) > 1:
            found.append(
                Finding(
                    "double_reserved",
                    "bad",
                    {"ip": str(ip), "macs": [m for h in hosts for m in h.macs]},
                    {
                        "kind": RELEASE,
                        "router": entry_id,
                        "section": hosts[-1].section,
                    },
                )
            )
    holders = {d.ip: d for d in devices if d.ip}
    for device in devices:
        holder = holders.get(device.reserved) if device.reserved else None
        macs = device.host.macs if device.host else ()
        if holder and holder.mac not in macs and not _same_router(device, holder):
            found.append(
                Finding(
                    "address_taken",
                    "warn",
                    {
                        "ip": str(device.reserved),
                        "mac": device.mac,
                        "other": holder.mac,
                    },
                )
            )
    for net in network.servers:
        found += [
            Finding(
                "self_in_range",
                "info",
                {"ip": str(d.ip), "mac": d.mac},
                {
                    "kind": RESERVE,
                    "router": net.router.entry_id,
                    "interface": net.interface,
                    "mac": d.mac,
                    "ip": str(d.ip),
                },
            )
            for d in devices
            if d.kind in (SELF, ROUTER)
            and d.ip
            and d.ip != net.address
            and d.reserved is None
            and net.inside(d.ip)
        ]
    return found


def findings_of(
    network: Network,
    devices: list[Device],
    foreign: Mapping[tuple[str, str], str] | None = None,
) -> list[Finding]:
    """Everything worth a word, the worst first."""
    order = {"bad": 0, "warn": 1, "info": 2}
    found = _server_findings(network, foreign or {})
    found += _address_findings(network, devices)
    return sorted(found, key=lambda f: order[f.tone])


def outside_reservations(router: RouterInput) -> list[Host]:
    """Reserved addresses that fit no network of a router that serves."""
    nets = nets_of(router)
    if not any(n.serves for n in nets) or router.reading is None:
        return []
    return [
        h
        for h in hosts_of(router.reading)
        if h.section and h.ip and not any(h.ip in n.subnet for n in nets)
    ]


# --- options in plain form --------------------------------------------------------------


def split_options(
    options: Mapping[str, Any],
) -> tuple[list[str], str | None, list[str]]:
    """(DNS servers, gateway, the rest) of ``dhcp_option``."""
    dns: list[str] = []
    gateway: str | None = None
    rest: list[str] = []
    for value in as_list(options.get("dhcp_option")):
        code, _, data = value.partition(",")
        addresses = [str(a) for a in map(_ip, data.split(",")) if a]
        whole = len(addresses) == len(data.split(","))
        if code in ("6", "option:dns-server") and whole and not dns:
            dns = addresses
        elif code in ("3", "option:router") and whole and len(addresses) == 1:
            gateway = addresses[0]
        else:
            rest.append(value)
    return dns, gateway, rest


def lease_seconds(value: Any) -> int | None:
    """Seconds of a lease time, 0 for "infinite", None when it is no time."""
    text = str(value).strip().lower()
    if text == "infinite":
        return 0
    match = _LEASE_TIME.fullmatch(text)
    return int(match[1]) * _UNIT_S[match[2]] if match else None


# --- changes ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Edit:
    """One section before and after; None: it is not there."""

    type: str  # host or dhcp
    key: str  # MAC of the host, interface of the range
    section: str | None  # its name in the configuration the edit was made for
    before: Mapping[str, Any] | None
    after: Mapping[str, Any] | None

    def reversed(self) -> Edit:
        """The way back."""
        return replace(self, before=self.after, after=self.before)

    def to_dict(self) -> dict[str, Any]:
        """The store form."""
        return {
            "type": self.type,
            "key": self.key,
            "section": self.section,
            "before": None if self.before is None else dict(self.before),
            "after": None if self.after is None else dict(self.after),
        }


@dataclass(frozen=True, slots=True)
class Plan:
    """A checked change of one router."""

    entry_id: str
    interface: str
    edit: Edit
    # what the person sees: (what, before, after)
    lines: tuple[tuple[str, str | None, str | None], ...]
    warnings: tuple[Mapping[str, Any], ...] = ()
    confirm: bool = False  # needs a second yes


def _norm(value: Any) -> Any:
    """``'a'`` and ``['a']`` are the same thing in ``uci show``."""
    items = as_list(value)
    return items[0] if len(items) == 1 else items


def plain(section: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """A section in one form, whichever way it was read."""
    return None if section is None else {k: _norm(v) for k, v in section.items()}


def same_section(a: Mapping[str, Any] | None, b: Mapping[str, Any] | None) -> bool:
    """Both hold the same."""
    return plain(a) == plain(b)


def find_section(
    reading: Reading, kind: str, key: str
) -> tuple[str | None, dict[str, Any] | None]:
    """The section of a host (by MAC) or a range (by interface) today."""
    for name, section in reading.config.items():
        if section.get(".type") != kind:
            continue
        if kind == "dhcp":
            match = section.get("interface") == key
        else:
            words = " ".join(as_list(section.get("mac"))).split()
            match = key in (_mac(w) for w in words) and _true(
                section.get("enable", "1")
            )
        if match:
            return name, options_of(section)
    return None, None


def current_edit(reading: Reading, edit: Edit) -> Edit:
    """The same edit for the configuration of today.

    Raises:
        ChangeRefused: the section is no longer what the edit starts from.
    """
    name, today = find_section(reading, edit.type, edit.key)
    if not same_section(today, edit.before):
        raise ChangeRefused("changed_since")
    return replace(edit, section=name)


def _new_name(edit: Edit, taken: Iterable[str]) -> str:
    base = (
        f"ha_{edit.key.replace(':', '').lower()}" if edit.type == "host" else edit.key
    )
    if not _SECTION_OK.fullmatch(base):
        base = "ha_dhcp"
    names, name, number = set(taken), base, 2
    while name in names:
        name, number = f"{base}_{number}", number + 1
    return name


def steps_of(edit: Edit, reading: Reading) -> list[Step]:
    """What the router has to do; empty when nothing changes."""
    if edit.after is None:
        return [(DELETE, f"dhcp.{edit.section}")] if edit.before is not None else []
    steps: list[Step] = []
    before = edit.before
    name = edit.section
    if before is None:
        name = _new_name(edit, reading.config)
        steps.append((SET, f"dhcp.{name}={edit.type}"))
        before = {}
    steps += [
        (DELETE, f"dhcp.{name}.{option}")
        for option in before
        if option not in edit.after
    ]
    for option, value in edit.after.items():
        if option in before and _norm(before[option]) == _norm(value):
            continue
        items = as_list(value)
        if option in _LISTS or len(items) != 1:
            if option in before:
                steps.append((DELETE, f"dhcp.{name}.{option}"))
            steps += [(ADD, f"dhcp.{name}.{option}={item}") for item in items]
        else:
            steps.append((SET, f"dhcp.{name}.{option}={items[0]}"))
    return steps


def _find_net(
    networks: Iterable[Network], entry_id: Any, interface: Any
) -> tuple[Network, RouterNet]:
    for network in networks:
        for net in network.nets:
            if net.router.entry_id == entry_id and net.interface == interface:
                return network, net
    raise ChangeRefused("not_found")


def _text(value: Any, code: str) -> str:
    if not isinstance(value, str):
        raise ChangeRefused(code)
    return value.strip()


def home_of(networks: Iterable[Network], mac: str) -> tuple[Network, RouterNet] | None:
    """Where a device belongs: its network and the router that serves it.

    A reservation counts most, then a lease, then where it was seen.
    """
    best: tuple[int, Network] | None = None
    for network in networks:
        for device in devices_of(network, {}):
            macs = device.host.macs if device.host else (device.mac,)
            if mac not in macs:
                continue
            rank = {FIXED: 0, LEASE: 1}.get(device.kind, 2)
            if best is None or rank < best[0]:
                best = rank, network
    return None if best is None else (best[1], best[1].main)


def _plan_reserve(networks: Sequence[Network], change: Mapping[str, Any]) -> Plan:
    mac = _mac(change.get("mac"))
    if mac is None or int(mac[:2], 16) & 1:
        raise ChangeRefused("bad_mac")
    if change.get("router") is None:
        home = home_of(networks, mac)
        if home is None:
            raise ChangeRefused("device_unknown")
        network, net = home
    else:
        network, net = _find_net(networks, change["router"], change.get("interface"))
    if not net.active:
        raise ChangeRefused("no_server")
    if len(network.servers) > 1:
        raise ChangeRefused("two_servers")
    devices = devices_of(network, {})
    device = next(
        (d for d in devices if mac in ((d.host.macs if d.host else ()) or (d.mac,))),
        None,
    )
    now = device.ip if device else None
    wanted = change.get("ip")
    ip = _ip(wanted) if wanted else (device and (device.reserved or device.ip))
    if ip is None:
        raise ChangeRefused("bad_address" if wanted else "address_unknown")
    if ip not in net.subnet or ip in (
        net.subnet.network_address,
        net.subnet.broadcast_address,
    ):
        raise ChangeRefused("outside_network")
    if any(
        ip == n.address and mac not in n.reading.links.values() for n in network.nets
    ):
        raise ChangeRefused("router_address")
    hosts = hosts_of(net.reading)
    mine = next((h for h in hosts if mac in h.macs), None)
    if mine is not None and mine.section is None:
        raise ChangeRefused("in_ethers")
    if any(h.ip == ip and h is not mine for h in hosts):
        raise ChangeRefused("address_reserved")
    macs = mine.macs if mine else (mac,)
    if any(d.ip == ip and d.mac not in macs for d in devices):
        raise ChangeRefused("address_in_use")

    before = dict(mine.options) if mine else None
    after = {**(before or {"mac": mac}), "ip": str(ip)}
    if "name" in change:
        name = _text(change["name"], "bad_name") if change["name"] else ""
        if name and not _HOSTNAME.fullmatch(name):
            raise ChangeRefused("bad_name")
        after.pop("name", None)
        if name:
            after["name"] = name
    elif before is None and device and _HOSTNAME.fullmatch(device.name or ""):
        after["name"] = str(device.name)
    clash = (after.get("name") or "").lower()
    if clash and any((h.name or "").lower() == clash for h in hosts if h is not mine):
        if "name" in change:
            raise ChangeRefused("name_taken")
        after.pop("name")
    if "hostid" in change:
        hostid = _text(change["hostid"], "bad_hostid") if change["hostid"] else ""
        if hostid and not _HOSTID.fullmatch(hostid):
            raise ChangeRefused("bad_hostid")
        after.pop("hostid", None)
        if hostid:
            after["hostid"] = hostid.lower()

    warnings: list[dict[str, Any]] = []
    if is_locally_administered(mac):
        warnings.append({"code": "private_mac"})
    if now is not None and now != ip:
        warnings.append({"code": "new_address", "from": str(now), "to": str(ip)})
    old = mine.ip if mine else None
    lines = [("address", str(old) if old else None, str(ip))]
    lines += [
        (what, (before or {}).get(what), after.get(what))
        for what in ("name", "hostid")
        if (before or {}).get(what) != after.get(what)
    ]
    if mine is not None and mine.section and same_section(before, after):
        raise ChangeRefused("nothing_to_do")
    edit = Edit("host", mac, mine.section if mine else None, before, after)
    return Plan(net.router.entry_id, net.interface, edit, tuple(lines), tuple(warnings))


def _plan_release(networks: Sequence[Network], change: Mapping[str, Any]) -> Plan:
    mac = _mac(change.get("mac"))
    entry_id = change.get("router")
    if entry_id is None and mac:
        home = home_of(networks, mac)
        if home is None:
            raise ChangeRefused("not_found")
        entry_id = home[1].router.entry_id
    net = next(
        (n for w in networks for n in w.nets if n.router.entry_id == entry_id), None
    )
    if net is None:
        raise ChangeRefused("not_found")
    section = change.get("section")
    host = next(
        (
            h
            for h in hosts_of(net.reading)
            if (h.section == section if section else mac in h.macs) and h.ip
        ),
        None,
    )
    if host is None:
        raise ChangeRefused("not_found")
    if host.section is None:
        raise ChangeRefused("in_ethers")
    before = dict(host.options)
    after = None
    if set(before) - _PLAIN_HOST:  # somebody uses the entry for more
        after = {k: v for k, v in before.items() if k != "ip"}
    warnings = (
        [{"code": "several_devices", "count": len(host.macs)}]
        if len(host.macs) > 1
        else []
    )
    edit = Edit("host", host.macs[0] if host.macs else "", host.section, before, after)
    return Plan(
        net.router.entry_id,
        net.interface,
        edit,
        (("address", str(host.ip), None),),
        tuple(warnings),
    )


def _checked_options(value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > MAX_OPTIONS:
        raise ChangeRefused("bad_option")
    options = []
    for item in value:
        text = _text(item, "bad_option")
        if not _OPTION.fullmatch(text):
            raise ChangeRefused("bad_option")
        code = re.split(r"[,]", text)[0]
        if code.isdigit() and not 1 <= int(code) <= 254:
            raise ChangeRefused("bad_option")
        options.append(text)
    return options


def _plan_pool(networks: Sequence[Network], change: Mapping[str, Any]) -> Plan:
    network, net = _find_net(networks, change.get("router"), change.get("interface"))
    if net.proto != "static":
        raise ChangeRefused("needs_static")
    before = dict(net.options) if net.section else None
    after: dict[str, Any] = {**(before or {"interface": net.interface, "ignore": "1"})}
    first, last = net.first, net.last
    warnings: list[dict[str, Any]] = []
    lines: list[tuple[str, str | None, str | None]] = []
    devices = devices_of(network, {})
    if "first" in change or "last" in change:
        new_first, new_last = (
            _ip(change.get("first") or first),
            _ip(change.get("last") or last),
        )
        if new_first is None or new_last is None:
            raise ChangeRefused("bad_address")
        low, high = net.subnet.network_address, net.subnet.broadcast_address
        if not low < new_first <= new_last < high:
            raise ChangeRefused("bad_range")
        if new_first <= net.address <= new_last:
            raise ChangeRefused("router_in_range")
        if (new_first, new_last) != (first, last):
            lines.append(("range", f"{first} – {last}", f"{new_first} – {new_last}"))
            after["start"] = str(int(new_first) - int(low))
            after["limit"] = str(int(new_last) - int(new_first) + 1)
            moved = [
                d
                for d in devices
                if d.kind == LEASE and d.ip and not new_first <= d.ip <= new_last
            ]
            if moved and net.serves:
                warnings.append({"code": "devices_move", "count": len(moved)})
            holders = [d for d in devices if d.kind != ROUTER]
            if int(new_last) - int(new_first) + 1 < len(holders):
                warnings.append({"code": "too_small", "count": len(holders)})
            own = [
                d
                for d in devices
                if d.kind in (SELF, ROUTER)
                and d.reserved is None
                and d.ip
                and new_first <= d.ip <= new_last
            ]
            if own:
                warnings.append({"code": "self_in_range", "count": len(own)})
    if "lease_time" in change:
        lease = _text(change["lease_time"], "bad_lease_time").lower()
        seconds = lease_seconds(lease)
        if seconds is None or 0 < seconds < MIN_LEASE_S or seconds > 0xFFFFFFFE:
            raise ChangeRefused("bad_lease_time")
        old = str(after.get("leasetime") or DEFAULT_LEASE)
        if lease != old:
            after["leasetime"] = lease
            lines.append(("lease_time", old, lease))
    _plan_options(change, after, lines)
    for what in ("ra", "dhcpv6"):
        if what not in change:
            continue
        mode = change[what]
        if mode not in _IPV6_MODES:
            raise ChangeRefused("bad_ipv6_mode")
        old = str(after.get(what) or "disabled")
        if mode != old:
            after[what] = mode
            lines.append((what, old, mode))
    if not lines:
        raise ChangeRefused("nothing_to_do")
    edit = Edit("dhcp", net.interface, net.section, before, after)
    return Plan(net.router.entry_id, net.interface, edit, tuple(lines), tuple(warnings))


def _plan_options(
    change: Mapping[str, Any],
    after: dict[str, Any],
    lines: list[tuple[str, str | None, str | None]],
) -> None:
    """DNS, gateway and free options: all three share ``dhcp_option``."""
    dns, gateway, rest = split_options(after)
    new_dns, new_gateway, new_rest = dns, gateway, rest
    if "dns" in change:
        value = change["dns"]
        if not isinstance(value, list) or len(value) > 4:
            raise ChangeRefused("bad_dns")
        addresses = [_ip(v) for v in value]
        if not all(addresses):
            raise ChangeRefused("bad_dns")
        new_dns = [str(a) for a in addresses]
    if "gateway" in change:
        address = _ip(change["gateway"]) if change["gateway"] else None
        if change["gateway"] and address is None:
            raise ChangeRefused("bad_gateway")
        new_gateway = str(address) if address else None
    if "options" in change:
        new_rest = _checked_options(change["options"])
    if (new_dns, new_gateway, new_rest) == (dns, gateway, rest):
        return
    values = [f"6,{','.join(new_dns)}"] if new_dns else []
    values += [f"3,{new_gateway}"] if new_gateway else []
    values += new_rest
    after.pop("dhcp_option", None)
    if values:
        after["dhcp_option"] = values
    for what, old, new in (
        ("dns", ", ".join(dns), ", ".join(new_dns)),
        ("gateway", gateway, new_gateway),
        ("options", " | ".join(rest), " | ".join(new_rest)),
    ):
        if (old or None) != (new or None):
            lines.append((what, old or None, new or None))


def _plan_server(
    networks: Sequence[Network],
    change: Mapping[str, Any],
    foreign: Mapping[tuple[str, str], str],
) -> Plan:
    network, net = _find_net(networks, change.get("router"), change.get("interface"))
    wanted = change.get("on")
    if not isinstance(wanted, bool):
        raise ChangeRefused("bad_request")
    if wanted == net.active:
        raise ChangeRefused("nothing_to_do")
    others = [n for n in network.nets if n is not net and n.serves]
    strangers = [
        ip
        for n in network.nets
        if (ip := foreign.get((n.router.entry_id, n.interface)))
        and ip != str(net.address)
    ]
    before = dict(net.options) if net.section else None
    after: dict[str, Any] = dict(before or {"interface": net.interface})
    warnings: list[dict[str, Any]] = []
    confirm = False
    if wanted:
        if net.proto != "static":
            raise ChangeRefused("needs_static")
        if others or strangers:
            raise ChangeRefused("other_server")
        first, last = span(net.subnet, after)
        if first <= net.address <= last:
            raise ChangeRefused("router_in_range")
        after.pop("ignore", None)
        after["dhcpv4"] = "server"
        after.setdefault("start", "100")
        after.setdefault("limit", "150")
        after.setdefault("leasetime", DEFAULT_LEASE)
    else:
        after["ignore"] = "1"
        if not others and not strangers:
            warnings.append({"code": "last_server"})
            confirm = True
        modes = {str(net.options.get(k) or "disabled") for k in ("ra", "dhcpv6")}
        if modes & {"server", "hybrid", "relay"}:
            warnings.append({"code": "ipv6_too"})
    edit = Edit("dhcp", net.interface, net.section, before, after)
    line = ("server", "on" if net.active else "off", "on" if wanted else "off")
    return Plan(
        net.router.entry_id, net.interface, edit, (line,), tuple(warnings), confirm
    )


def plan_change(
    networks: Sequence[Network],
    change: Mapping[str, Any],
    foreign: Mapping[tuple[str, str], str] | None = None,
) -> Plan:
    """Check a change.

    Raises:
        ChangeRefused: it must not or need not be made.
    """
    match change.get("kind"):
        case "reserve":
            plan = _plan_reserve(networks, change)
        case "release":
            plan = _plan_release(networks, change)
        case "pool":
            plan = _plan_pool(networks, change)
        case "server":
            plan = _plan_server(networks, change, foreign or {})
        case _:
            raise ChangeRefused("bad_request")
    reading = next(
        n.reading
        for w in networks
        for n in w.nets
        if n.router.entry_id == plan.entry_id
    )
    check_writable(reading)
    return plan


def check_writable(reading: Reading) -> None:
    """Raises ``ChangeRefused`` when this router cannot be changed from here."""
    if reading.file_hash is None:
        raise ChangeRefused("needs_ssh")
    if reading.unsaved:
        raise ChangeRefused("unsaved_changes")
    main = next((s for s in reading.config.values() if s.get(".type") == "odhcpd"), {})
    if _true(main.get("maindhcp", "0")):
        raise ChangeRefused("special_setup")


# --- what the panel shows ------------------------------------------------------------------


def network_view(
    network: Network,
    devices: list[Device],
    findings: list[Finding],
    names: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """One network for the panel; ``names``: MAC -> name, manufacturer."""
    main = network.main
    return {
        "id": network.id,
        "interface": main.interface,
        "subnet": str(network.subnet),
        "sure": network.sure,
        "router": main.router.entry_id if main.active else None,
        "served": bool(network.servers),
        "routers": [_net_view(network, n, devices) for n in network.nets],
        "devices": [_device_view(d, names) for d in devices],
        "findings": [
            {"kind": f.kind, "tone": f.tone, "data": dict(f.data), "fix": f.fix}
            for f in findings
        ],
    }


def _net_view(
    network: Network, net: RouterNet, devices: list[Device]
) -> dict[str, Any]:
    dns, gateway, rest = split_options(net.options)
    return {
        "router": net.router.entry_id,
        "title": net.router.title,
        "gateway": net.router.gateway,
        "interface": net.interface,
        "address": str(net.address),
        "proto": net.proto,
        "active": net.active,
        "serves": net.serves,
        "paused": net.paused,
        "first": str(net.first),
        "last": str(net.last),
        "size": net.size,
        "used": _used(network, net, devices),
        "lease_time": str(net.options.get("leasetime") or DEFAULT_LEASE),
        "dns": dns,
        "gateway_option": gateway,
        "options": rest,
        "ra": str(net.options.get("ra") or "disabled"),
        "dhcpv6": str(net.options.get("dhcpv6") or "disabled"),
        "prefixes": list(net.prefixes),
        "leases6": net.reading.leases6.get(net.device, 0),
        "changeable": net.reading.file_hash is not None,
    }


def _device_view(
    device: Device, names: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    known = names.get(device.mac, {})
    options = device.host.options if device.host else {}
    return {
        "mac": device.mac,
        "ip": str(device.ip) if device.ip else None,
        "kind": device.kind,
        "name": known.get("name") or device.name,
        "hostname": device.name,
        "manufacturer": known.get("manufacturer"),
        "reserved": str(device.reserved) if device.reserved else None,
        "changeable": device.host is None or device.host.section is not None,
        "router": device.entry_id,
        "host_name": options.get("name"),
        "hostid": options.get("hostid"),
        "expires": device.expires,
        "private_mac": is_locally_administered(device.mac),
    }
