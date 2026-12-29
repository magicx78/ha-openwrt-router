"""Discovery of OpenWrt devices, the shared logic (plan 2026-12-01-discovery).

Home Assistant's own discovery (``dhcp`` and ``zeroconf`` matchers in the
manifest) and, from 1.56.0 package P3, the integration's own look at the LAN
clients its routers already know both end in the config flow. Before a card
appears the flow must know whether the address belongs to a device that is
already set up. This module answers that from data Home Assistant already
holds, without any network call:

* :class:`KnownFleet` - hosts of all entries of the domain (routers and
  switches, loaded or not), interface IPv4 addresses and own MACs of the
  loaded routers, the bridge MAC of each switch, the MACs stored as
  discovery keys, and the merged ARP tables (to look up the MAC of a
  zeroconf hit, which carries none);
* :func:`discovery_enabled` - the switch for all routers;
* :func:`known_fleet` - builds it from ``hass.config_entries``;
* :func:`normalize_mac` / :func:`discoverable_ipv4` - the input checks.

The entry unique_id stays ``<host>_<port>`` (decision "variant A"); the
discovery *flow* uses the MAC, so "ignore" works per device.
"""

from __future__ import annotations

import ipaddress
import logging
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .const import (
    CONF_SWITCH_BRIDGE_MAC,
    DOMAIN,
    LLDP_KEY_CHASSIS_ID,
    LLDP_KEY_MGMT_IP,
    OPTION_DISCOVERY_AUTO,
    is_switch_entry,
)

_LOGGER = logging.getLogger(__name__)

# Flow unique_id when the discovery carries no MAC (zeroconf without an ARP
# hit). The prefix collides neither with "<host>_<port>" nor with "snmp_...".
DISCOVERED_IP_PREFIX = "discovered_"

_HEX12 = re.compile(r"^[0-9a-f]{12}$")
_ZERO_MAC = "00:00:00:00:00:00"


def normalize_mac(value: Any) -> str | None:
    """``aa:bb:cc:dd:ee:ff`` for any common MAC spelling, else None.

    Accepts colons, dashes, dots or no separators (Home Assistant's DHCP
    discovery sends ``aabbccddeeff``). The all-zero and the broadcast MAC
    are no device identity and give None.
    """
    if not isinstance(value, str):
        return None
    raw = re.sub(r"[:\-.]", "", value.strip().lower())
    if not _HEX12.match(raw):
        return None
    mac = ":".join(raw[i : i + 2] for i in range(0, 12, 2))
    if mac in (_ZERO_MAC, "ff:ff:ff:ff:ff:ff"):
        return None
    return mac


def discoverable_ipv4(value: Any) -> str | None:
    """The address as a string when discovery may act on it, else None.

    Only private IPv4 unicast addresses qualify: no loopback, link-local,
    multicast, unspecified or public address, and no IPv6 (the routers this
    integration talks to are set up by their LAN IPv4 address).
    """
    try:
        addr = ipaddress.ip_address(str(value).strip())
    except ValueError:
        return None
    if not isinstance(addr, ipaddress.IPv4Address):
        return None
    if (
        addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_unspecified
        or not addr.is_private
    ):
        return None
    return str(addr)


@dataclass
class KnownFleet:
    """What the integration already knows about its own devices."""

    # host (lower case) -> entry_id, for every router and switch entry
    hosts: dict[str, str] = field(default_factory=dict)
    # interface IPv4 of loaded routers -> entry_id
    ips: dict[str, str] = field(default_factory=dict)
    # own MACs (board, BSSIDs, STA interfaces), switch bridge MACs and
    # MACs stored as discovery keys -> entry_id
    macs: dict[str, str] = field(default_factory=dict)
    # merged ARP tables of the loaded routers: MAC -> IPv4
    arp: dict[str, str] = field(default_factory=dict)
    # every MAC the loaded routers see at an address (ARP, leases, LLDP):
    # one router shows up under its bridge, WAN or LLDP chassis MAC
    macs_at: dict[str, set[str]] = field(default_factory=dict)
    # unique_ids of the devices the user chose to ignore
    ignored: set[str] = field(default_factory=set)

    def entry_for(self, ip: str | None, mac: str | None) -> str | None:
        """entry_id of the device behind ``ip``/``mac``, or None if unknown."""
        if ip:
            for table in (self.hosts, self.ips):
                if ip in table:
                    return table[ip]
        if mac and mac in self.macs:
            return self.macs[mac]
        return None

    def is_ignored(self, ip: str, mac: str | None) -> bool:
        """Whether the user ignored the device, under any of its MACs."""
        names = {f"{DISCOVERED_IP_PREFIX}{ip}", *self.macs_at.get(ip, ())}
        if mac:
            names.add(mac)
        return not names.isdisjoint(self.ignored)

    def mac_for_ip(self, ip: str) -> str | None:
        """MAC that one of the loaded routers sees at ``ip`` (ARP), if any."""
        macs = sorted(mac for mac, addr in self.arp.items() if addr == ip)
        # Two MACs on one IP (proxy ARP, a changed device): no guess.
        return macs[0] if len(macs) == 1 else None


def _add(table: dict[str, str], key: str | None, entry_id: str) -> None:
    if key and key not in table:
        table[key] = entry_id


def own_macs_of(data: Any) -> set[str]:
    """Normalised MACs a router's poll data shows as its own.

    Board MAC, the MAC of every network interface that reports one, the
    BSSID/MAC of each AP interface and the MAC of each STA interface. The
    BSSID a STA is associated to belongs to a peer and is left out.
    """
    own: set[str] = set()
    router_info = getattr(data, "router_info", None) or {}
    if isinstance(router_info, Mapping):
        mac = normalize_mac(router_info.get("mac"))
        if mac:
            own.add(mac)
    for iface in getattr(data, "network_interfaces", None) or []:
        if isinstance(iface, Mapping):
            for key in ("mac", "macaddr"):
                mac = normalize_mac(iface.get(key))
                if mac:
                    own.add(mac)
    for ap in getattr(data, "ap_interfaces", None) or []:
        if isinstance(ap, Mapping):
            for key in ("bssid", "mac"):
                mac = normalize_mac(ap.get(key))
                if mac:
                    own.add(mac)
    for sta in getattr(data, "sta_interfaces", None) or []:
        if isinstance(sta, Mapping):
            mac = normalize_mac(sta.get("mac"))
            if mac:
                own.add(mac)
    return own


def interface_ips_of(data: Any) -> set[str]:
    """IPv4 addresses of a router's own network interfaces."""
    ips: set[str] = set()
    for iface in getattr(data, "network_interfaces", None) or []:
        if isinstance(iface, Mapping):
            for ip in (iface.get("ipv4_addr"), *(iface.get("ipv4_further") or ())):
                if isinstance(ip, str) and ip:
                    ips.add(ip.strip())
    return ips


def router_data_of(entry: Any) -> Any:
    """Coordinator data of a loaded router entry, or None."""
    if is_switch_entry(entry):
        return None
    runtime = getattr(entry, "runtime_data", None)
    coordinator = getattr(runtime, "coordinator", None)
    return getattr(coordinator, "data", None)


def discovery_enabled(entries: Iterable[Any]) -> bool:
    """The switch for all routers: on unless a router entry stores ``False``.

    Without any router entry it is on, so the very first router is found
    too. The former per-router option ``discovery_suggest`` is not read.
    """
    for entry in entries:
        options = getattr(entry, "options", None)
        if (
            isinstance(options, Mapping)
            and options.get(OPTION_DISCOVERY_AUTO) is False
            and not is_switch_entry(entry)
        ):
            return False
    return True


def _seen_addresses(data: Any) -> Iterable[tuple[str, str]]:
    """(MAC, IPv4) pairs from a router's ARP table, leases and LLDP."""
    pairs: list[tuple[Any, Any]] = []
    arp = getattr(data, "arp_table", None)
    if isinstance(arp, Mapping):
        pairs.extend(arp.items())
    leases = getattr(data, "dhcp_leases", None)
    if isinstance(leases, Mapping):
        pairs.extend(
            (mac, lease.get("ip"))
            for mac, lease in leases.items()
            if isinstance(lease, Mapping)
        )
    neighbors = getattr(data, "lldp_neighbors", None)
    if isinstance(neighbors, list):
        pairs.extend(
            (n.get(LLDP_KEY_CHASSIS_ID), n.get(LLDP_KEY_MGMT_IP))
            for n in neighbors
            if isinstance(n, Mapping)
        )
    for raw_mac, ip in pairs:
        mac = normalize_mac(raw_mac)
        if mac and isinstance(ip, str) and ip:
            yield mac, ip


def _discovery_key_macs(entry: Any) -> Iterable[str]:
    """MACs Home Assistant stored as discovery keys on an entry."""
    keys = getattr(entry, "discovery_keys", None)
    if not isinstance(keys, Mapping):
        return []
    found: list[str] = []
    for domain_keys in keys.values():
        for key in domain_keys or ():
            mac = normalize_mac(getattr(key, "key", None))
            if mac:
                found.append(mac)
    return found


def build_known_fleet(entries: Iterable[Any]) -> KnownFleet:
    """Collect what the given config entries already cover.

    Ignored entries (source ``ignore``) carry no data; only their unique_id
    (a MAC or ``discovered_<ip>``) is kept.
    """
    fleet = KnownFleet()
    for entry in entries:
        if getattr(entry, "source", None) == "ignore":
            unique_id = getattr(entry, "unique_id", None)
            if isinstance(unique_id, str):
                fleet.ignored.add(unique_id)
            continue
        entry_id = str(getattr(entry, "entry_id", ""))
        data = getattr(entry, "data", None)
        if isinstance(data, Mapping):
            host = data.get("host")
            if isinstance(host, str) and host.strip():
                _add(fleet.hosts, host.strip().lower(), entry_id)
            if is_switch_entry(entry):
                _add(
                    fleet.macs,
                    normalize_mac(data.get(CONF_SWITCH_BRIDGE_MAC)),
                    entry_id,
                )
        for mac in _discovery_key_macs(entry):
            _add(fleet.macs, mac, entry_id)
        router = router_data_of(entry)
        if router is None:
            continue
        for ip in interface_ips_of(router):
            _add(fleet.ips, ip, entry_id)
        for mac in own_macs_of(router):
            _add(fleet.macs, mac, entry_id)
        for mac, ip in _seen_addresses(router):
            fleet.macs_at.setdefault(ip, set()).add(mac)
        arp = getattr(router, "arp_table", None)
        if isinstance(arp, Mapping):
            for raw_mac, ip in arp.items():
                mac = normalize_mac(raw_mac)
                if mac and isinstance(ip, str):
                    fleet.arp.setdefault(mac, ip)
    return fleet


def known_fleet(hass: Any) -> KnownFleet:
    """:func:`build_known_fleet` over all entries of this domain."""
    return build_known_fleet(hass.config_entries.async_entries(DOMAIN))
