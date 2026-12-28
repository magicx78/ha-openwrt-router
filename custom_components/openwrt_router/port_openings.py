"""Which doors into the home network are open? Pure logic, no I/O.

Reads the firewall configuration of an internet router (``uci get firewall``)
and the list of ports devices opened themselves (UPnP, NAT-PMP) and turns them
into one list of openings with a risk. The rules follow OpenWrt's ``fw4``
(section ``redirect``: target defaults to DNAT and needs a source zone;
protocol defaults to TCP and UDP; ``enabled`` defaults to on).

What it cannot see is reported, never guessed: own rule files (``include``)
and blocking rules are counted, not evaluated. See docs/port-openings.md.
"""

from __future__ import annotations

import hashlib
import ipaddress
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any, Final

HIGH: Final = "high"
MEDIUM: Final = "medium"
LOW: Final = "low"
_RANK: Final = {LOW: 0, MEDIUM: 1, HIGH: 2}

MAX_OPENINGS: Final = 200
MANY_PORTS: Final = 100
_TEXT_MAX: Final = 120
_ALL_PORTS: Final = (1, 65535)
_WAN_NAMES: Final = frozenset({"wan", "wan6", "wwan"})
_ICMP: Final = frozenset({"icmp", "icmpv6", "ipv6-icmp", "igmp", "1", "2", "58"})
_ANY_PROTO: Final = frozenset({"all", "any", "*", "0"})
_PROTO_NUMBERS: Final = {"6": "tcp", "17": "udp", "47": "gre", "50": "esp", "51": "ah"}
_VPN_PROTOS: Final = frozenset({"gre", "esp", "ah"})
_PORT_RE: Final = re.compile(r"(\d{1,5})(?:[-:](\d{1,5}))?")
_CGNAT: Final = ipaddress.ip_network("100.64.0.0/10")
# DS-Lite: the line has IPv6 only, IPv4 is shared at the provider (RFC 6333)
_DS_LITE: Final = ipaddress.ip_network("192.0.0.0/29")

# port -> (kind, usual name, risk when it is open to the internet). A port is a
# strong hint, no proof: the panel says "probably".
_SERVICES: Final[Mapping[int, tuple[str, str, str]]] = {
    21: ("files", "FTP", HIGH),
    22: ("shell", "SSH", MEDIUM),
    23: ("shell_plain", "Telnet", HIGH),
    25: ("mail", "SMTP", MEDIUM),
    53: ("dns", "DNS", HIGH),
    69: ("files", "TFTP", HIGH),
    80: ("web_plain", "HTTP", MEDIUM),
    110: ("mail", "POP3", MEDIUM),
    111: ("files", "NFS", HIGH),
    135: ("files", "Windows", HIGH),
    137: ("files", "Windows", HIGH),
    138: ("files", "Windows", HIGH),
    139: ("files", "Windows", HIGH),
    143: ("mail", "IMAP", MEDIUM),
    161: ("admin", "SNMP", HIGH),
    389: ("admin", "LDAP", HIGH),
    443: ("web", "HTTPS", MEDIUM),
    445: ("files", "Windows", HIGH),
    465: ("mail", "SMTP", MEDIUM),
    500: ("vpn", "IPsec", LOW),
    515: ("printer", "LPD", HIGH),
    548: ("files", "AFP", HIGH),
    554: ("camera", "RTSP", HIGH),
    587: ("mail", "SMTP", MEDIUM),
    631: ("printer", "IPP", HIGH),
    873: ("files", "rsync", HIGH),
    993: ("mail", "IMAP", MEDIUM),
    995: ("mail", "POP3", MEDIUM),
    1194: ("vpn", "OpenVPN", LOW),
    1433: ("database", "SQL Server", HIGH),
    1701: ("vpn", "L2TP", LOW),
    1723: ("vpn_old", "PPTP", HIGH),
    1883: ("smart_home", "MQTT", HIGH),
    2049: ("files", "NFS", HIGH),
    2375: ("admin", "Docker", HIGH),
    2376: ("admin", "Docker", HIGH),
    3306: ("database", "MySQL", HIGH),
    3389: ("remote_desktop", "RDP", HIGH),
    4500: ("vpn", "IPsec", LOW),
    5000: ("web_plain", "NAS", MEDIUM),
    5001: ("web", "NAS", MEDIUM),
    5432: ("database", "PostgreSQL", HIGH),
    5555: ("admin", "ADB", HIGH),
    5900: ("remote_desktop", "VNC", HIGH),
    5901: ("remote_desktop", "VNC", HIGH),
    6379: ("database", "Redis", HIGH),
    7547: ("admin", "TR-069", HIGH),
    8000: ("web_plain", "HTTP", MEDIUM),
    8006: ("admin", "Proxmox", HIGH),
    8080: ("web_plain", "HTTP", MEDIUM),
    8123: ("home_assistant", "Home Assistant", MEDIUM),
    8291: ("admin", "Winbox", HIGH),
    8443: ("web", "HTTPS", MEDIUM),
    8883: ("smart_home", "MQTT", MEDIUM),
    9100: ("printer", "JetDirect", HIGH),
    9200: ("database", "Elasticsearch", HIGH),
    10000: ("admin", "Webmin", HIGH),
    11211: ("database", "Memcached", HIGH),
    27017: ("database", "MongoDB", HIGH),
    32400: ("media", "Plex", MEDIUM),
    51820: ("vpn", "WireGuard", LOW),
}
# Services that (also) answer over UDP. An opening for UDP only cannot reach the
# others: a phone's voice ports 10000-20000 are not "Webmin".
_UDP_PORTS: Final = frozenset(
    {53, 69, 111, 137, 138, 161, 389, 500, 1194, 1701, 2049, 3389, 4500, 51820}
)
# On the router itself these are its own administration, not just a service.
_ROUTER_ADMIN_KINDS: Final = frozenset({"shell", "web", "web_plain"})


# --- uci values -----------------------------------------------------------------


def _text(value: Any) -> str:
    return value.strip()[:_TEXT_MAX] if isinstance(value, str) else ""


def _words(value: Any) -> list[str]:
    """A uci option or list as its words."""
    items = value if isinstance(value, list | tuple) else [value]
    return [
        w[:_TEXT_MAX]
        for item in items
        if isinstance(item, str | int)
        for w in str(item).split()
    ][:MAX_OPENINGS]


def _on(value: Any, default: bool = True) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "yes", "on", "true", "enabled"}


def _sections(config: Mapping[str, Any], kind: str) -> list[tuple[str, Mapping]]:
    found = [
        (name, section)
        for name, section in config.items()
        if isinstance(section, Mapping) and section.get(".type") == kind
    ]

    def index(item: tuple[str, Mapping]) -> int:
        value = item[1].get(".index")
        return value if isinstance(value, int) else 0

    return sorted(found, key=index)


def _protocols(value: Any) -> list[str]:
    """Protocols of a section; ``["all"]`` for any, TCP and UDP by default."""
    found: list[str] = []
    for word in (w.lower() for w in _words(value)):
        if word in _ANY_PROTO:
            return ["all"]
        names = ["tcp", "udp"] if word == "tcpudp" else [_PROTO_NUMBERS.get(word, word)]
        found += [n for n in names if n not in found]
    return found or ["tcp", "udp"]


def _ports(value: Any) -> list[tuple[int, int]] | None:
    """Port ranges; None = every port (none given, negated or unreadable)."""
    ranges = []
    for word in _words(value):
        match = _PORT_RE.fullmatch(word)
        if match is None:
            return None  # "!80" opens all the others; never show less than is open
        first = int(match[1])
        ranges.append((first, int(match[2] or first)))
    return ranges or None


def _port_text(ranges: list[tuple[int, int]] | None) -> str | None:
    if ranges is None or _ALL_PORTS in ranges or (0, 65535) in ranges:
        return None
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in ranges)


# --- risk -----------------------------------------------------------------------


def _service(
    ranges: list[tuple[int, int]], protocols: Iterable[str]
) -> tuple[str, str, str] | None:
    """The riskiest known service inside the open ports."""
    tcp = "tcp" in protocols or "all" in protocols
    hits = [
        service
        for port, service in _SERVICES.items()
        if any(a <= port <= b for a, b in ranges) and (tcp or port in _UDP_PORTS)
    ]
    return max(hits, key=lambda s: _RANK[s[2]], default=None)


def _opening(
    *,
    origin: str,
    section: str,
    name: str,
    protocols: list[str],
    outside: list[tuple[int, int]] | None,
    inside: list[tuple[int, int]] | None,
    target: str,
    ip: str | None,
    family: str,
    sources: list[str] | None = None,
    conditions: list[str] | None = None,
    expires: int | None = None,
) -> dict[str, Any]:
    """One opening with its risk and the reasons for it."""
    tunnel = bool(protocols) and set(protocols) <= _VPN_PROTOS
    every = not tunnel and (inside is None or _port_text(inside) is None)
    service = None if every or tunnel else _service(inside or [], protocols)
    reasons: list[str] = []
    if tunnel:
        service = ("vpn", "/".join(p.upper() for p in protocols), LOW)
    if every:
        risk = HIGH
        reasons.append("all_ports")
    elif service is not None:
        risk = service[2]
        reasons.append("service")
        if target == "router" and service[0] in _ROUTER_ADMIN_KINDS:
            risk = HIGH
            reasons.append("router_admin")
    elif origin == "upnp":
        risk = LOW
    else:
        risk = MEDIUM
        reasons.append("unknown_service")
    if (
        not every
        and sum(b - a + 1 for a, b in inside or []) > MANY_PORTS
        and origin != "upnp"
    ):
        reasons.append("many_ports")
        risk = max(risk, MEDIUM, key=_RANK.__getitem__)
    if target == "network" and not tunnel:
        reasons.append("whole_network")
        risk = max(risk, MEDIUM, key=_RANK.__getitem__)
    if origin == "upnp":
        reasons.append("self_opened")
    if sources:
        reasons.append("restricted")
        risk = {HIGH: MEDIUM, MEDIUM: LOW, LOW: LOW}[risk]
    return {
        "id": f"{origin}:{section}",
        "origin": origin,
        "section": section,
        "name": name,
        "protocols": protocols,
        "outside_ports": None if tunnel else _port_text(outside),
        "inside_ports": None if tunnel else _port_text(inside),
        "target": target,
        "ip": ip,
        "family": family,
        "sources": sources or [],
        "conditions": conditions or [],
        "expires_s": expires,
        "service": service and {"kind": service[0], "name": service[1]},
        "risk": risk,
        "reasons": reasons,
    }


# --- the firewall ---------------------------------------------------------------


def _family(section: Mapping[str, Any], *addresses: str) -> str:
    value = _text(section.get("family")).lower()
    if value in ("ipv4", "4", "inet"):
        return "ipv4"
    if value in ("ipv6", "6", "inet6") or any(":" in a for a in addresses):
        return "ipv6"
    return "ipv4" if any("." in a for a in addresses) else "any"


def _sources(section: Mapping[str, Any]) -> list[str]:
    """Addresses the opening is limited to; empty = the whole internet."""
    words = _words(section.get("src_ip"))
    # "!1.2.3.4" (everyone but one) and /0 are no limit
    if any(w.startswith("!") or w.endswith("/0") for w in words):
        return []
    return words


def _conditions(section: Mapping[str, Any]) -> list[str]:
    keys = {
        "src_mac": "mac",
        "ipset": "ipset",
        "src_port": "source_port",
        "src_dip": "outside_address",
        "mark": "mark",
        "limit": "limit",
        "start_time": "time",
        "stop_time": "time",
        "start_date": "time",
        "stop_date": "time",
        "weekdays": "time",
        "monthdays": "time",
    }
    return sorted({label for key, label in keys.items() if section.get(key)})


def _addresses(interfaces: Iterable[Mapping[str, Any]], key: str) -> list[str]:
    found = []
    for iface in interfaces:
        for item in iface.get(key) or ():
            address = item.get("address") if isinstance(item, Mapping) else None
            if isinstance(address, str):
                found.append(address)
    return found


def _default_route(iface: Mapping[str, Any]) -> bool:
    return any(
        isinstance(r, Mapping)
        and r.get("target") in ("0.0.0.0", "::")
        and r.get("mask") == 0
        for r in iface.get("route") or ()
    )


def internet_interfaces(interfaces: Iterable[Mapping[str, Any]]) -> list[Mapping]:
    """The interfaces that lead to the internet; never ``lan``."""
    return [
        i
        for i in interfaces
        if i.get("interface") not in ("lan", "loopback")
        and (i.get("interface") in _WAN_NAMES or _default_route(i))
    ]


def _internet_zones(
    zones: list[tuple[str, Mapping]], wans: Iterable[Mapping[str, Any]]
) -> list[Mapping[str, Any]]:
    names = _WAN_NAMES | {str(i.get("interface")) for i in wans}
    devices = {d for i in wans for d in (i.get("l3_device"), i.get("device")) if d}
    return [
        z
        for _, z in zones
        if _text(z.get("name")).lower() != "lan"
        and (
            _text(z.get("name")).lower() == "wan"
            or names.intersection(_words(z.get("network")))
            or devices.intersection(_words(z.get("device")))
        )
    ]


def _standard(section: Mapping[str, Any], protocols: list[str]) -> bool:
    """Needed for a working connection and part of OpenWrt's own defaults."""
    if set(protocols) <= _ICMP:
        return True
    if section.get("dest_ip"):
        return False
    to_router = not _text(section.get("dest"))
    port = _port_text(_ports(section.get("dest_port")))
    if to_router:
        return protocols == ["udp"] and port in ("68", "546")
    return protocols == ["esp"] or (protocols == ["udp"] and port == "500")


def _upstream(wans: list[Mapping[str, Any]]) -> str:
    """Who is in front of the router for IPv4?"""
    found = []
    for text in _addresses(wans, "ipv4-address"):
        try:
            address = ipaddress.ip_address(text)
        except ValueError:
            continue
        if address.version == 4:
            found.append(address)
    if not found:
        return "unknown"
    if any(a.is_global for a in found):
        return "none"
    shared = any(a in net for a in found for net in (_CGNAT, _DS_LITE))
    return "cgnat" if shared else "router"


def _key(kind: str, values: Mapping[str, Any]) -> str:
    """What names a port forward: the name of its section can change."""
    port = _ports(values.get("src_dport" if kind == "redirect" else "dest_port"))
    name = _text(values.get("name") or values.get("_name"))
    return switch_key(kind, name, _protocols(values.get("proto")), _port_text(port))


_IPV6_PROTOS: Final = frozenset({"dhcpv6", "6in4", "6to4", "6rd"})


def ipv6_state(interfaces: list[Mapping[str, Any]]) -> str:
    """How far IPv6 from the internet gets.

    ``on``: also into the home network, ``router_only``: no networks for the
    home, ``no_answer``: the router asks for it and gets nothing, ``not_set``:
    it does not ask, ``off``: none, reason not known, ``unknown``: the interfaces were not readable.
    """
    if not interfaces:
        return "unknown"
    # PPPoE makes an interface of its own for it ("wan_6")
    outer = internet_interfaces(interfaces)
    outer += [
        i for i in interfaces if i.get("proto") in _IPV6_PROTOS and i not in outer
    ]
    if any(i.get("ipv6-prefix") for i in outer):
        return "on"
    for text in _addresses(outer, "ipv6-address"):
        try:
            if ipaddress.ip_address(text).is_global:
                return "router_only"
        except ValueError:
            continue
    asks = any(
        i.get("proto") in _IPV6_PROTOS and i.get("autostart") is not False
        for i in outer
    )
    if asks:
        return "no_answer"
    # PPPoE and mobile links ask by themselves: no interface proves nothing
    if outer and all(
        i.get("proto") in {"dhcp", "static", *_IPV6_PROTOS} for i in outer
    ):
        return "not_set"
    return "off"


def _public_ip(wans: Iterable[Mapping[str, Any]]) -> str | None:
    """The router's own public IPv4 address."""
    for text in _addresses(wans, "ipv4-address"):
        try:
            if ipaddress.IPv4Address(text).is_global:
                return text
        except ValueError:
            continue
    return None


def analyse_firewall(
    config: Mapping[str, Any], interfaces: list[Mapping[str, Any]]
) -> dict[str, Any]:
    """Openings the firewall configuration of one internet router makes."""
    wans = internet_interfaces(interfaces)
    zones = [z for z in _sections(config, "zone") if _on(z[1].get("enabled"))]
    outer = _internet_zones(zones, wans)
    outside = {_text(z.get("name")) for z in outer}
    report: dict[str, Any] = {
        "state": "ok" if outer else ("no_internet_zone" if zones else "no_firewall"),
        "zones": sorted(outside),
        "openings": [],
        # the same for port forwards that are switched off
        "closed": [],
        "standard": [],
        "disabled": 0,
        "blocking": 0,
        "includes": [],
        "upstream": _upstream(wans),
        "public_ip": _public_ip(wans),
        "ipv6_state": ipv6_state(interfaces),
        "ipv6": bool(_addresses(wans, "ipv6-address"))
        or any(i.get("ipv6-prefix") for i in wans),
    }
    if not outer:
        return report
    own = {
        *_addresses(interfaces, "ipv4-address"),
        *_addresses(interfaces, "ipv6-address"),
    }
    defaults: Mapping[str, Any] = {}
    for _, section in _sections(config, "defaults"):
        defaults = section
        break
    openings: list[dict[str, Any]] = report["openings"]

    def whole(origin: str, section: str, name: str, target: str) -> None:
        openings.append(
            _opening(
                origin=origin,
                section=section,
                name=name,
                protocols=["all"],
                outside=None,
                inside=None,
                target=target,
                ip=None,
                family="any" if target == "router" else "ipv6",
            )
        )

    def policy(section: Mapping[str, Any], key: str) -> bool:
        return _text(section.get(key) or defaults.get(key)).upper() == "ACCEPT"

    for zone in outer:
        if policy(zone, "input"):
            whole("zone", _text(zone.get("name")), _text(zone.get("name")), "router")
    if policy({}, "forward"):
        whole("defaults", "forward", "", "network")
    for key, section in _sections(config, "forwarding"):
        if not _on(section.get("enabled")):
            continue
        source, dest = _text(section.get("src")), _text(section.get("dest"))
        if (source in outside or source == "*") and dest not in outside:
            whole("forwarding", key, f"{source} → {dest}", "network")

    for key, section in _sections(config, "redirect"):
        if _text(section.get("target")).upper() == "SNAT":
            continue
        if _text(section.get("src")) not in outside:
            continue
        enabled = _on(section.get("enabled"))
        report["disabled"] += not enabled
        ip = _text(section.get("dest_ip")) or None
        protocols = _protocols(section.get("proto"))
        if set(protocols) <= _ICMP:
            continue
        ports = _ports(section.get("src_dport"))
        (openings if enabled else report["closed"]).append(
            {"key": _key("redirect", section)}
            | _opening(
                origin="redirect",
                section=key,
                name=_text(section.get("name") or section.get("_name")),
                protocols=protocols,
                outside=ports,
                inside=_ports(section.get("dest_port"))
                if section.get("dest_port")
                else ports,
                target="router" if ip is None or ip in own else "device",
                ip=ip,
                family=_family(section, ip or ""),
                sources=_sources(section),
                conditions=_conditions(section),
            )
        )

    for key, section in _sections(config, "rule"):
        source, dest = _text(section.get("src")), _text(section.get("dest"))
        if (source not in outside and source != "*") or dest in outside:
            continue
        verdict = _text(section.get("target")).upper()
        if verdict in ("DROP", "REJECT"):
            report["blocking"] += _on(section.get("enabled"))
            continue
        if verdict != "ACCEPT":
            continue
        name = _text(section.get("name") or section.get("_name")) or key
        enabled = _on(section.get("enabled"))
        report["disabled"] += not enabled
        protocols = _protocols(section.get("proto"))
        if _standard(section, protocols):
            if enabled:
                report["standard"].append(name)
            continue
        ips = _words(section.get("dest_ip"))
        ports = _ports(section.get("dest_port"))
        (openings if enabled else report["closed"]).append(
            {"key": _key("rule", section)}
            | _opening(
                origin="rule",
                section=key,
                name=name,
                protocols=[p for p in protocols if p not in _ICMP],
                outside=ports,
                inside=ports,
                target="router" if not dest else "device" if ips else "network",
                ip=", ".join(ips)[:_TEXT_MAX] or None,
                family=_family(section, *ips),
                sources=_sources(section),
                conditions=_conditions(section),
            )
        )

    report["includes"] = [
        _text(section.get("path")) or key
        for key, section in _sections(config, "include")
        if _on(section.get("enabled"))
    ]
    return report


def switch_key(kind: str, name: str, protocols: Iterable[str], port: str | None) -> str:
    """What a switch is known by."""
    identity = (kind, name, *sorted(protocols), port or "")
    return hashlib.sha256("|".join(identity).encode()).hexdigest()[:12]


def switchable(
    config: Mapping[str, Any], interfaces: list[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """The port forwards and rules a switch can turn on and off, also those off.

    The same entries :func:`analyse_firewall` lists as openings (origin
    ``redirect`` or ``rule``). ``key`` names an entry by what it is, because
    the name of an unnamed section can change with every edit; entries that
    cannot be told apart are left out, so a switch never hits the wrong one.
    """
    zones = [z for z in _sections(config, "zone") if _on(z[1].get("enabled"))]
    outer = _internet_zones(zones, internet_interfaces(interfaces))
    outside = {_text(z.get("name")) for z in outer}
    rows: list[dict[str, Any]] = []
    for kind in ("redirect", "rule"):
        for section, values in _sections(config, kind):
            protocols = _protocols(values.get("proto"))
            source, dest = _text(values.get("src")), _text(values.get("dest"))
            verdict = _text(values.get("target")).upper()
            if set(protocols) <= _ICMP:
                continue
            if kind == "redirect":
                if verdict == "SNAT" or source not in outside:
                    continue
                ports = _ports(values.get("src_dport"))
                inside = _ports(values.get("dest_port")) or ports
            else:
                if (source not in outside and source != "*") or dest in outside:
                    continue
                if verdict != "ACCEPT" or _standard(values, protocols):
                    continue
                ports = inside = _ports(values.get("dest_port"))
            port = _port_text(ports)
            name = _text(values.get("name") or values.get("_name"))
            ips = _words(values.get("dest_ip"))
            single = inside is not None and len(inside) == 1
            rows.append(
                {
                    "key": _key(kind, values),
                    "kind": kind,
                    "section": section,
                    "values": dict(values),
                    "name": name
                    or f"{'/'.join(p.upper() for p in protocols)} {port or ''}".strip(),
                    "enabled": _on(values.get("enabled")),
                    # where it leads and what it opens (holiday mode)
                    "to": ips,
                    "ports": ports,
                    # where a TCP service can be asked whether it answers
                    "probe": (ips[0], inside[0][0])
                    if single
                    and inside[0][0] == inside[0][1]
                    and len(ips) == 1
                    and "/" not in ips[0]
                    and "tcp" in protocols
                    else None,
                }
            )
    count = Counter(row["key"] for row in rows)
    return [row for row in rows if count[row["key"]] == 1][:MAX_OPENINGS]


# --- UPnP -----------------------------------------------------------------------


def _number(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def parse_leases(text: str, now: float) -> list[dict[str, Any]]:
    """miniupnpd's lease file, one ``PROTO:ext:ip:int:expiry:text`` per line."""
    rules = []
    for line in text.splitlines():
        parts = line.split(":", 5)
        if len(parts) < 6:
            continue
        end = _number(parts[4])
        rules.append(
            {
                "proto": parts[0],
                "extport": parts[1],
                "intaddr": parts[2],
                "intport": parts[3],
                "expires": int(end - now) if end else None,
                "descr": parts[5],
            }
        )
    return rules


def parse_leases6(text: str, now: float) -> list[dict[str, Any]]:
    """miniupnpd's list of IPv6 pinholes (its ``lease_file6``).

    One ``PROTO;device;port;sender;sender port;uid;expiry;text`` per line. A
    pinhole changes no port; port 0 stands for all of them.
    """
    rules = []
    for line in text.splitlines():
        parts = line.split(";", 7)
        if len(parts) < 8 or ":" not in parts[1]:
            continue
        end = _number(parts[6])
        sender = parts[3].strip()
        rules.append(
            {
                "proto": parts[0],
                "extport": parts[2],
                "intaddr": parts[1],
                "intport": parts[2],
                "expires": int(end - now) if end else None,
                "descr": parts[7],
                "all_ports": _number(parts[2]) == 0,
                "sender": sender if sender not in ("", "*", "::", "::/0") else None,
            }
        )
    return rules


def analyse_upnp(
    config: Mapping[str, Any] | None,
    rules: list[Any] | None,
    rules6: list[Any] | None = None,
) -> dict[str, Any]:
    """May devices open ports themselves, and which ones did?

    ``state``: ``absent`` (not installed), ``off``, ``on``. ``readable`` is
    False while it is on and the list could not be read. ``rules6``: the IPv6
    pinholes; None is only a failure if the router keeps such a list.
    """
    main: Mapping[str, Any] | None = None
    for _, section in _sections(config or {}, "upnpd"):
        main = section
        break
    if main is None:
        return {"state": "absent", "readable": True, "secure": True, "openings": []}
    on = _on(main.get("enabled")) and (
        _on(main.get("enable_upnp")) or _on(main.get("enable_natpmp"))
    )
    openings = []
    for rule in [*(rules or []), *(rules6 or [])] if on else []:
        if not isinstance(rule, Mapping):
            continue
        outside, inside = _number(rule.get("extport")), _number(rule.get("intport"))
        ip = _text(rule.get("intaddr"))
        every = rule.get("all_ports") is True
        if not ip or not (every or (outside and inside)):
            continue
        sender = _text(rule.get("sender"))
        proto = _text(rule.get("proto")).lower() or "tcp"
        openings.append(
            _opening(
                origin="upnp",
                section=f"{proto}-{outside}-{ip}" + (f"-{sender}" if sender else ""),
                name=_text(rule.get("descr")),
                protocols=[proto],
                outside=None if every else [(outside, outside)],
                inside=None if every else [(inside, inside)],
                target="device",
                ip=ip,
                family="ipv6" if ":" in ip else "ipv4",
                sources=[sender] if sender else None,
                expires=_number(rule.get("expires")),
            )
        )
    unread6 = rules6 is None and bool(_text(main.get("upnp_lease_file6")))
    return {
        "state": "on" if on else "off",
        "readable": not on or (rules is not None and not unread6),
        "secure": _on(main.get("secure_mode")),
        "openings": openings,
    }


def analyse(raw: Mapping[str, Any]) -> dict[str, Any]:
    """The report of one router from ``OpenWrtAPI.async_read_port_openings``."""
    interfaces = [i for i in raw.get("interfaces") or [] if isinstance(i, Mapping)]
    report = analyse_firewall(raw.get("firewall") or {}, interfaces)
    upnp = analyse_upnp(raw.get("upnpd"), raw.get("upnp_rules"), raw.get("upnp_rules6"))
    openings = report["openings"] + upnp.pop("openings")
    openings.sort(key=lambda o: -_RANK[o["risk"]])
    report["openings"] = openings[:MAX_OPENINGS]
    report["closed"] = report["closed"][:MAX_OPENINGS]
    report["not_shown"] = max(0, len(openings) - MAX_OPENINGS)
    report["upnp"] = upnp
    return report
