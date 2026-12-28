"""New port forwards: what is asked for, may it be, how it is written. No I/O.

The rules for the assistant and the form of the panel (docs/port-openings.md):
which addresses are devices at home, which ports are taken, and the options of
OpenWrt's ``redirect`` section. port_edit.py reads and writes.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from .port_openings import (
    _ICMP,
    _addresses,
    _internet_zones,
    _on,
    _port_text,
    _ports,
    _protocols,
    _sections,
    _standard,
    _text,
    _words,
    internet_interfaces,
    switch_key,
)

MAX_NAME: Final = 40
MAX_PARTS: Final = 8
# More than any service needs; "all ports" is no port forward any more.
MAX_PORTS: Final = 20_000
_RANGE_RE: Final = re.compile(r"(\d{1,5})(?:-(\d{1,5}))?")

Range = tuple[int, int]


class PortEditError(Exception):
    """A refused request; ``code`` is what the panel translates."""

    def __init__(self, code: str) -> None:
        """Keep the code."""
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Part:
    """One ``redirect``: OpenWrt takes a single port or range in each."""

    protocols: tuple[str, ...]
    outside: Range
    inside: Range


@dataclass(frozen=True)
class Forward:
    """What somebody asks for; several parts belong together."""

    name: str
    ip: str
    parts: tuple[Part, ...]
    source: str | None = None


def _range_text(ports: Range) -> str:
    return _port_text([ports]) or "1-65535"


# --- the request ------------------------------------------------------------------


def parse_name(value: Any) -> str:
    """A name for people; it is also the name in the router's settings."""
    name = " ".join(value.split()) if isinstance(value, str) else ""
    if (
        not 0 < len(name) <= MAX_NAME
        or not name.isprintable()
        or set(name) & set("'\"\\`$")
    ):
        raise PortEditError("invalid_name")
    return name


def _parse_range(value: Any) -> Range:
    text = str(value).strip().replace(" ", "") if isinstance(value, str | int) else ""
    match = _RANGE_RE.fullmatch(text)
    if match is None:
        raise PortEditError("invalid_ports")
    first, last = int(match[1]), int(match[2] or match[1])
    if not 0 < first <= last < 65536:
        raise PortEditError("invalid_ports")
    if last - first >= MAX_PORTS:
        raise PortEditError("too_many_ports")
    return first, last


def _parse_part(value: Any) -> Part:
    if not isinstance(value, dict) or set(value) - {"protocols", "outside", "inside"}:
        raise PortEditError("invalid_request")
    protocols = value.get("protocols")
    if (
        not isinstance(protocols, list)
        or not protocols
        or any(p not in ("tcp", "udp") for p in protocols)
    ):
        raise PortEditError("invalid_request")
    outside = _parse_range(value.get("outside"))
    inside = _parse_range(value["inside"]) if value.get("inside") else outside
    if outside[1] - outside[0] != inside[1] - inside[0]:
        raise PortEditError("ports_do_not_match")
    return Part(tuple(p for p in ("tcp", "udp") if p in protocols), outside, inside)


def parse_forward(body: Mapping[str, Any]) -> Forward:
    """The request in one piece; raises PortEditError."""
    raw = body.get("parts")
    if not isinstance(raw, list) or not 0 < len(raw) <= MAX_PARTS:
        raise PortEditError("invalid_request")
    parts = tuple(_parse_part(part) for part in raw)
    for i, part in enumerate(parts):
        if any(_overlap(part, other) for other in parts[:i]):
            raise PortEditError("invalid_ports")
    try:
        ip = str(ipaddress.IPv4Address(str(body.get("ip") or "").strip()))
    except ValueError:
        raise PortEditError("invalid_address") from None
    source = None
    if text := str(body.get("source") or "").strip():
        try:
            net = ipaddress.IPv4Network(text, strict=False)
        except ValueError:
            raise PortEditError("invalid_source") from None
        if net.prefixlen == 0:
            raise PortEditError("invalid_source")
        source = str(net) if net.prefixlen < 32 else str(net.network_address)
    return Forward(parse_name(body.get("name")), ip, parts, source)


# --- the router -------------------------------------------------------------------


@dataclass
class Home:
    """The router's networks, as far as a port forward needs them."""

    internet_zone: str
    zones: dict[str, str] = field(default_factory=dict)  # network -> zone
    own: set[str] = field(default_factory=set)


def home_of(config: Mapping[str, Any], interfaces: list[Mapping[str, Any]]) -> Home:
    """Internet zone and home networks; PortEditError without an internet zone."""
    zones = [z for z in _sections(config, "zone") if _on(z[1].get("enabled"))]
    outer = _internet_zones(zones, internet_interfaces(interfaces))
    names = [_text(z.get("name")) for z in outer]
    if not names:
        raise PortEditError("no_internet_zone")
    home = Home("wan" if "wan" in names else names[0])
    for iface in interfaces:
        home.own.update(_addresses([iface], "ipv4-address"))
        zone = next(
            (
                _text(z.get("name"))
                for _, z in zones
                if iface.get("interface") in _words(z.get("network"))
                or (iface.get("l3_device") or iface.get("device"))
                in _words(z.get("device"))
            ),
            None,
        )
        if not zone or zone in names:
            continue
        for item in iface.get("ipv4-address") or ():
            address, mask = item.get("address"), item.get("mask")
            try:
                network = ipaddress.IPv4Network(f"{address}/{mask}", strict=False)
            except ValueError:
                continue
            home.zones[str(network)] = zone
    return home


def zone_of(home: Home, ip: str) -> str:
    """The zone the device is in; refuses what is no device at home."""
    if ip in home.own:
        raise PortEditError("is_the_router")
    address = ipaddress.IPv4Address(ip)
    for text, zone in home.zones.items():
        network = ipaddress.IPv4Network(text)
        if address in network:
            if address in (network.network_address, network.broadcast_address):
                break
            return zone
    raise PortEditError("not_at_home")


def _overlap(one: Part, two: Part) -> bool:
    return bool(set(one.protocols) & set(two.protocols)) and (
        one.outside[0] <= two.outside[1] and two.outside[0] <= one.outside[1]
    )


def taken(
    config: Mapping[str, Any],
    interfaces: list[Mapping[str, Any]],
    upnp: Iterable[Mapping[str, Any]] = (),
    ignore: Iterable[str] = (),
) -> list[tuple[Part, dict[str, Any]]]:
    """Ports of the internet side somebody uses already, and who.

    Also port forwards that are off (switched on they would fight), the
    router's own services (its VPN) and what devices opened themselves.
    """
    zones = [z for z in _sections(config, "zone") if _on(z[1].get("enabled"))]
    outside = {
        _text(z.get("name"))
        for z in _internet_zones(zones, internet_interfaces(interfaces))
    }
    skip = set(ignore)
    found: list[tuple[Part, dict[str, Any]]] = []

    def note(protocols: list[str], ranges: Any, who: dict[str, Any]) -> None:
        kept = tuple(p for p in ("tcp", "udp") if p in protocols or "all" in protocols)
        for ports in ranges if ranges is not None else [(1, 65535)]:
            if kept:
                found.append((Part(kept, ports, ports), who))

    for kind in ("redirect", "rule"):
        for section, values in _sections(config, kind):
            protocols = _protocols(values.get("proto"))
            on = _on(values.get("enabled"))
            verdict = _text(values.get("target")).upper()
            if section in skip or set(protocols) <= _ICMP:
                continue
            who = {
                "name": _text(values.get("name") or values.get("_name")),
                "origin": kind,
                "enabled": on,
            }
            if kind == "redirect":
                # one for a single outside address leaves the others free, but
                # which one the line has is not known: better ask
                if verdict != "SNAT" and _text(values.get("src")) in outside:
                    note(protocols, _ports(values.get("src_dport")), who)
            elif (
                on
                and verdict == "ACCEPT"
                and _text(values.get("src")) in outside
                and not _text(values.get("dest"))
                and values.get("dest_port")
                and not _standard(values, protocols)
            ):
                note(protocols, _ports(values.get("dest_port")), who)
    for item in upnp:
        ranges = _ports(item.get("outside_ports"))
        who = {"name": item.get("name") or "", "origin": "upnp", "enabled": True}
        note(list(item.get("protocols") or ()), ranges, who)
    return found


def conflicts(
    parts: Iterable[Part], used: list[tuple[Part, dict[str, Any]]]
) -> list[dict[str, Any]]:
    """Who has a port that is asked for."""
    found = []
    for part in parts:
        for other, who in used:
            if _overlap(part, other):
                item = {**who, "ports": _range_text(part.outside)}
                if item not in found:
                    found.append(item)
    return found


def free_port(part: Part, used: list[tuple[Part, dict[str, Any]]]) -> int | None:
    """The next free outside port, for a service that may have another one."""
    if part.outside[0] != part.outside[1]:
        return None
    start = part.outside[0] if part.outside[0] >= 1024 else part.outside[0] + 8000
    for port in range(start, min(start + 200, 65536)):
        wish = Part(part.protocols, (port, port), part.inside)
        if not any(_overlap(wish, other) for other, _ in used):
            return port
    return None


# --- the settings -----------------------------------------------------------------


def part_name(forward: Forward, part: Part) -> str:
    """Several parts need different names: each one gets its own switch."""
    if len(forward.parts) == 1:
        return forward.name
    kinds = "/".join(p.upper() for p in part.protocols)
    return f"{forward.name} {_range_text(part.outside)} {kinds}"


def section_values(
    forward: Forward, part: Part, internet: str, zone: str
) -> dict[str, str | list[str] | None]:
    """The options of the ``redirect``; None = not set."""
    return {
        "name": part_name(forward, part),
        "src": internet,
        "dest": zone,
        "target": "DNAT",
        "family": "ipv4",
        "proto": list(part.protocols),
        "src_dport": _range_text(part.outside),
        "dest_ip": forward.ip,
        "dest_port": None if part.inside == part.outside else _range_text(part.inside),
        "src_ip": forward.source,
    }


def part_key(forward: Forward, part: Part) -> str:
    """The key the switch of this part will have."""
    return switch_key(
        "redirect", part_name(forward, part), part.protocols, _range_text(part.outside)
    )


def section_parts(values: Mapping[str, Any]) -> list[Part]:
    """What a stored section takes from the internet side."""
    protocols = _protocols(values.get("proto"))
    kept = tuple(p for p in ("tcp", "udp") if p in protocols or "all" in protocols)
    ports = values.get("src_dport") or (
        values.get("dest_port") if values.get(".type") == "rule" else None
    )
    return [Part(kept, r, r) for r in _ports(ports) or [(1, 65535)]] if kept else []


def plain(values: Mapping[str, Any]) -> bool:
    """A port forward the form can show and change without losing anything."""
    known = {
        *("name", "src", "dest", "target", "family", "proto", "src_dport"),
        *("dest_ip", "dest_port", "src_ip", "enabled", "reflection"),
    }
    protocols = _protocols(values.get("proto"))
    ranges = _ports(values.get("src_dport"))
    inside = _ports(values.get("dest_port")) if values.get("dest_port") else ranges
    return (
        values.get(".type") == "redirect"
        and not {k for k in values if not k.startswith(".")} - known
        and set(protocols) <= {"tcp", "udp"}
        and bool(values.get("dest_ip"))
        and ranges is not None
        and inside is not None
        and len(ranges) == len(inside) == 1
        and ranges[0][1] - ranges[0][0] == inside[0][1] - inside[0][0]
        and len(_words(values.get("src_ip"))) <= 1
    )
