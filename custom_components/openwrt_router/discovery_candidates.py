"""Discovery, way 2: OpenWrt candidates among the LAN clients our routers know.

Pure logic (plan 2026-12-01-discovery, package P3). The routers already poll
their DHCP leases, ARP table and LLDP neighbours; this module picks from that
data the devices that carry a *passive* OpenWrt signal and are not set up yet:

(a) the lease hostname (or the LLDP system name) starts with ``openwrt``;
(b) the LLDP chassis description contains ``OpenWrt`` (lldpd on OpenWrt
    announces ``OpenWrt <release> @ <hostname>``).

(c) a device in a router's ARP table whose MAC belongs to a maker of routers
    (:data:`ROUTER_VENDORS`). This finds a renamed router with a fixed address
    behind a switch that keeps LLDP to itself. The maker says nothing about
    the firmware, so these are asked far less often (``discovery_scout``).

Nothing else is a candidate: a device of any other maker is never asked. The
config flow probes each candidate anonymously before a card appears. No
network call happens here.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from ipaddress import IPv4Address
from typing import Any

from .const import (
    LLDP_KEY_CHASSIS_DESCR,
    LLDP_KEY_CHASSIS_ID,
    LLDP_KEY_CHASSIS_NAME,
    LLDP_KEY_MGMT_IP,
)
from .discovery_model import KnownFleet, discoverable_ipv4, normalize_mac
from .oui import lookup_vendor

_LOGGER = logging.getLogger(__name__)

SIGNAL_HOSTNAME = "hostname"
SIGNAL_LLDP = "lldp"
SIGNAL_VENDOR = "vendor"

# Makers of routers and access points OpenWrt runs on, as ``oui`` names them.
# Makers that mostly build other things (phones, PCs, boards) are left out on
# purpose: their devices must not be asked.
ROUTER_VENDORS = frozenset(
    {
        "8Devices",
        "AVM Electronics",
        "AVM FRITZ!",
        "Belkin International",
        "Buffalo",
        "CZ.NIC, z.s.p.o",
        "Compex",
        "Compex Systems",
        "Cudy",
        "D-Link",
        "EnGenius Technologies",
        "GL TECH",
        "GL.iNet",
        "Keenetic",
        "Lancom Systems",
        "Linksys USA",
        "Mercusys Technologies",
        "Netgear",
        "OpenWrt",
        "PC Engines",
        "Plasma Cloud",
        "Routerboard.com",
        "TP-Link",
        "Teltonika Networks UAB",
        "The Linksys Group",
        "Totolink Technology INT‘L",
        "UAB Teltonika Networks",
        "Ubiquiti",
        "Zioncom Electronics (Shenzhen)",
        "Zyxel Communications",
        "devolo",
    }
)

_HOSTNAME_PREFIX = "openwrt"
_LLDP_MARK = "openwrt"
_NAME_MAX = 63


@dataclass(frozen=True)
class Candidate:
    """A device that looks like OpenWrt and is not covered by any entry."""

    ip: str
    mac: str | None
    name: str
    signal: str

    @property
    def key(self) -> str:
        """Identity of the device for the scout: the MAC, else the IP."""
        return self.mac or self.ip


def _hostname_signal(name: Any) -> bool:
    return isinstance(name, str) and name.strip().lower().startswith(_HOSTNAME_PREFIX)


def _lldp_signal(descr: Any) -> bool:
    return isinstance(descr, str) and _LLDP_MARK in descr.lower()


def _name(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return "".join(ch for ch in value.strip() if ch.isprintable())[:_NAME_MAX]


def _arp_mac_for(arp: Mapping[str, str], ip: str) -> str | None:
    macs = {normalize_mac(mac) for mac, addr in arp.items() if addr == ip}
    macs.discard(None)
    return next(iter(macs)) if len(macs) == 1 else None


def candidates_of_router(data: Any) -> list[Candidate]:
    """Raw candidates from one router's poll data (before the fleet check)."""
    found: list[Candidate] = []
    arp = getattr(data, "arp_table", None)
    arp = arp if isinstance(arp, Mapping) else {}

    leases = getattr(data, "dhcp_leases", None)
    if isinstance(leases, Mapping):
        for raw_mac, lease in leases.items():
            if not isinstance(lease, Mapping):
                continue
            hostname = lease.get("hostname")
            if not _hostname_signal(hostname):
                continue
            mac = normalize_mac(raw_mac)
            ip = discoverable_ipv4(lease.get("ip"))
            if ip is None and mac is not None:
                ip = discoverable_ipv4(
                    next(
                        (a for m, a in arp.items() if normalize_mac(m) == mac),
                        None,
                    )
                )
            if ip is None:
                continue
            found.append(Candidate(ip, mac, _name(hostname), SIGNAL_HOSTNAME))

    for neighbor in getattr(data, "lldp_neighbors", None) or []:
        if not isinstance(neighbor, Mapping):
            continue
        name = neighbor.get(LLDP_KEY_CHASSIS_NAME)
        descr = neighbor.get(LLDP_KEY_CHASSIS_DESCR)
        if _lldp_signal(descr):
            signal = SIGNAL_LLDP
        elif _hostname_signal(name):
            signal = SIGNAL_HOSTNAME
        else:
            continue
        ip = discoverable_ipv4(neighbor.get(LLDP_KEY_MGMT_IP))
        if ip is None:
            continue
        mac = normalize_mac(neighbor.get(LLDP_KEY_CHASSIS_ID)) or _arp_mac_for(arp, ip)
        found.append(Candidate(ip, mac, _name(name), signal))
    return found


@lru_cache(maxsize=4096)
def _by_router_maker(mac: str) -> bool:
    return lookup_vendor(mac) in ROUTER_VENDORS


def _subnet(ip: str) -> str:
    return ip.rpartition(".")[0]


def vendor_candidates(routers: Iterable[Any], fleet: KnownFleet) -> list[Candidate]:
    """Devices of a router maker in the ARP tables, not covered by an entry.

    One address per device: one next to the configured routers first, then
    the lowest, so the choice stays the same from poll to poll.
    """
    # The MAC at an own address gives an own router away at any other one.
    own = {
        mac for ip in (*fleet.hosts, *fleet.ips) for mac in fleet.macs_at.get(ip, ())
    }
    near = {_subnet(host) for host in fleet.hosts if discoverable_ipv4(host)}
    addresses: dict[str, set[str]] = {}
    names: dict[str, str] = {}
    for data in routers:
        arp = getattr(data, "arp_table", None)
        for raw_mac, raw_ip in arp.items() if isinstance(arp, Mapping) else ():
            mac, ip = normalize_mac(raw_mac), discoverable_ipv4(raw_ip)
            if mac is None or ip is None or mac in own:
                continue
            if not _by_router_maker(mac):
                continue
            addresses.setdefault(mac, set()).add(ip)
        leases = getattr(data, "dhcp_leases", None)
        for raw_mac, lease in leases.items() if isinstance(leases, Mapping) else ():
            mac = normalize_mac(raw_mac)
            if (
                mac
                and isinstance(lease, Mapping)
                and (n := _name(lease.get("hostname")))
            ):
                names.setdefault(mac, n)
    found: list[Candidate] = []
    for mac, ips in addresses.items():
        # one known address is enough: the device is one of ours
        if any(fleet.entry_for(ip, mac) or fleet.is_ignored(ip, mac) for ip in ips):
            continue
        ip = min(ips, key=lambda a: (_subnet(a) not in near, IPv4Address(a)))
        found.append(Candidate(ip, mac, names.get(mac, ""), SIGNAL_VENDOR))
    return found


def find_candidates(routers: Iterable[Any], fleet: KnownFleet) -> list[Candidate]:
    """Candidates across the given routers' poll data, minus known devices.

    ``routers`` are the coordinator data objects of the loaded routers. A
    device covered by ``fleet`` (host, interface IP, own MAC, switch bridge
    MAC, discovery key) or ignored by the user is never a candidate. Each device appears once (by MAC, else IP);
    the first router that reports it gives its name and signal. A sign of
    OpenWrt itself goes before the mere maker.
    """
    routers = list(routers)
    result: dict[str, Candidate] = {}
    seen_ips: set[str] = set()
    for data in routers:
        for cand in candidates_of_router(data):
            if fleet.entry_for(cand.ip, cand.mac) is not None:
                continue
            if fleet.is_ignored(cand.ip, cand.mac):
                continue
            if cand.key in result or cand.ip in seen_ips:
                continue
            result[cand.key] = cand
            seen_ips.add(cand.ip)
    for cand in vendor_candidates(routers, fleet):
        if cand.key not in result and cand.ip not in seen_ips:
            result[cand.key] = cand
            seen_ips.add(cand.ip)
    return list(result.values())
