"""Presence of devices on a network cable: the rules (pure, no HA).

Source is the bridge forwarding table each poll already reads
(``data.port_fdb_map``: MAC -> physical port), so no router call is added.
The bridge drops a MAC about five minutes after its last packet, and at once
when the port loses its link. ARP and DHCP leases only add name and address:
both keep devices that left long ago and prove nothing about presence.

A gateway sees the Wi-Fi clients behind its access points on a cable port,
too. A MAC any router lists as a Wi-Fi client is therefore never "wired".
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from .const import (
    CLIENT_KEY_MAC,
    DEFAULT_WIRED_PRESENCE_AWAY_MIN,
    OPTION_WIRED_PRESENCE_AWAY_MIN,
    OPTION_WIRED_PRESENCE_DEVICES,
    WIRED_PRESENCE_AWAY_MIN_MAX,
    WIRED_PRESENCE_AWAY_MIN_MIN,
)
from .mac_utils import is_mac


@dataclass(frozen=True)
class WiredSighting:
    """Where a device hangs on a cable: router (entry_id) and its port."""

    router_id: str
    port: str


def normalize_mac(value: object) -> str | None:
    """``AA:BB:CC:DD:EE:FF`` for any common spelling of a device MAC.

    None for anything else, also for multicast and all-zero addresses.
    """
    if not isinstance(value, str) or not is_mac(value):
        return None
    digits = "".join(c for c in value.upper() if c in "0123456789ABCDEF")
    if int(digits[:2], 16) & 0x01 or not int(digits, 16):
        return None
    return ":".join(digits[i : i + 2] for i in range(0, 12, 2))


def normalize_selection(values: object) -> tuple[list[str], list[str]]:
    """(MACs without duplicates, entries that are no device MAC)."""
    macs: list[str] = []
    invalid: list[str] = []
    for value in values if isinstance(values, (list, tuple)) else ():
        mac = normalize_mac(value)
        if mac is None:
            invalid.append(str(value))
        elif mac not in macs:
            macs.append(mac)
    return macs, invalid


def selected_macs(options: Mapping[str, Any]) -> list[str]:
    """The devices the user chose on one router entry."""
    return normalize_selection(options.get(OPTION_WIRED_PRESENCE_DEVICES))[0]


def away_after_minutes(options: Mapping[str, Any]) -> int:
    """Minutes without a sighting until "away"; odd values fall back."""
    value = options.get(OPTION_WIRED_PRESENCE_AWAY_MIN)
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not WIRED_PRESENCE_AWAY_MIN_MIN <= value <= WIRED_PRESENCE_AWAY_MIN_MAX
    ):
        return DEFAULT_WIRED_PRESENCE_AWAY_MIN
    return value


def _fdb(data: Any) -> dict[str, str]:
    fdb = getattr(data, "port_fdb_map", None)
    return fdb if isinstance(fdb, dict) else {}


def has_port_table(routers: Iterable[tuple[str, Any]]) -> bool:
    """True if any router reports at least one device on a cable port.

    An empty table is no proof of absence: a failed read looks the same.
    """
    return any(_fdb(data) for _router_id, data in routers)


def wifi_macs(routers: Iterable[tuple[str, Any]]) -> set[str]:
    """MACs of all Wi-Fi clients the routers list right now."""
    found: set[str] = set()
    for _router_id, data in routers:
        for client in getattr(data, "clients", None) or ():
            mac = normalize_mac(client.get(CLIENT_KEY_MAC))
            if mac:
                found.add(mac)
    return found


def wired_devices(
    routers: Collection[tuple[str, Any]], exclude: Collection[str] = ()
) -> dict[str, WiredSighting]:
    """MAC -> sighting of every device on a cable right now.

    ``routers`` are (router id, coordinator data) of the routers whose data is
    current; ``exclude`` are normalised MACs to leave out, such as the routers
    themselves. Every router on the way sees the device; the port with the
    fewest devices behind it is the one closest to it (an uplink carries all).
    """
    skip = wifi_macs(routers) | set(exclude)
    best: dict[str, tuple[int, WiredSighting]] = {}
    for router_id, data in routers:
        fdb = _fdb(data)
        load = Counter(fdb.values())
        for raw, port in fdb.items():
            mac = normalize_mac(raw)
            if mac is None or mac in skip:
                continue
            if mac not in best or load[port] < best[mac][0]:
                best[mac] = (load[port], WiredSighting(router_id, port))
    return {mac: sighting for mac, (_load, sighting) in best.items()}


def address_book(
    routers: Collection[tuple[str, Any]],
) -> dict[str, tuple[str | None, str | None]]:
    """MAC -> (host name, IP address) from the leases and ARP tables."""
    book: dict[str, tuple[str | None, str | None]] = {}
    for _router_id, data in routers:
        leases = getattr(data, "dhcp_leases", None)
        for raw, lease in (leases if isinstance(leases, dict) else {}).items():
            mac = normalize_mac(raw)
            if mac is None or not isinstance(lease, Mapping):
                continue
            name = str(lease.get("hostname") or "").strip()
            old = book.get(mac, (None, None))
            book[mac] = (
                old[0] or (name if name != "*" else None) or None,
                old[1] or str(lease.get("ip") or "").strip() or None,
            )
    for _router_id, data in routers:
        arp = getattr(data, "arp_table", None)
        for raw, ip in (arp if isinstance(arp, dict) else {}).items():
            mac = normalize_mac(raw)
            if mac is not None and ip:
                name, known = book.get(mac, (None, None))
                book[mac] = (name, known or str(ip))
    return book
