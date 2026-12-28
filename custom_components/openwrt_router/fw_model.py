"""Firewall in plain terms: who may go where, is it safe, what to change.

Pure logic, no I/O (docs/firewall.md). Follows OpenWrt's ``fw4``: rules are
read in their order, rules for every source first; then the zone forwardings;
then the policy. A rule with a condition (address, port, time, ...) decides
only part of the traffic and is reported as an exception, never as a yes or no.

Port forwards and rules that let the internet in belong to port_openings.py;
here they are only shown and never changed.

A change is a list of small operations on a copy of the configuration
(:func:`apply_ops`). :func:`judge` compares before and after and refuses what
would lock Home Assistant out or open the network to the internet.
"""

from __future__ import annotations

import copy
import hashlib
import ipaddress
import json
import re
from collections.abc import Callable, Iterable, Mapping
from typing import Any, Final

from .port_openings import (
    _ICMP,
    _family,
    _internet_zones,
    _on,
    _port_text,
    _ports,
    _protocols,
    _standard,
    _text,
    _words,
    internet_interfaces,
)

Section = dict[str, Any]
Config = list[Section]

ROUTER: Final = "router"  # "to the router itself" where a zone could stand
PREFIX: Final = "ha_fw_"

# What a network is for. Guessed from its name; an administrator can say it.
INTERNET: Final = "internet"
HOME: Final = "home"
GUEST: Final = "guest"
IOT: Final = "iot"
SEPARATE: Final = "separate"  # tenants, office
VPN: Final = "vpn"
UNKNOWN: Final = "unknown"
CHOOSABLE: Final = frozenset({HOME, GUEST, IOT, SEPARATE, VPN})
_KEPT_APART: Final = frozenset({GUEST, IOT, SEPARATE})
_ROLE_WORDS: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    (GUEST, re.compile(r"guest|gast|gaest|gäst|visitor|besuch")),
    (IOT, re.compile(r"iot|smart|things|camera|kamera|geraete|geräte")),
    (VPN, re.compile(r"vpn|wireguard|^wg|tailscale|zerotier|^tun")),
    (SEPARATE, re.compile(r"tenant|mieter|firma|office|work|buero|büro|dmz")),
    (HOME, re.compile(r"^lan|home|heim|privat|haupt")),
)
_VPN_PROTOS: Final = frozenset({"wireguard", "openvpn", "amneziawg", "tailscale"})

ACCEPT: Final = "ACCEPT"
_VERDICTS: Final = frozenset({ACCEPT, "REJECT", "DROP"})
_CONDITIONS: Final = (
    "src_ip",
    "src_mac",
    "src_port",
    "dest_ip",
    "dest_port",
    "ipset",
    "device",
    "helper",
    "mark",
    "dscp",
    "icmp_type",
    "limit",
    "start_time",
    "stop_time",
    "start_date",
    "stop_date",
    "weekdays",
    "monthdays",
    "family",
    "extra",
)
# Conditions the form of the panel knows; a rule with others keeps them.
_FORM: Final = (
    "name",
    "src",
    "dest",
    "target",
    "proto",
    "src_ip",
    "src_mac",
    "dest_ip",
    "dest_port",
    "family",
    "weekdays",
    "start_time",
    "stop_time",
    "enabled",
)
_LISTS: Final = frozenset({"proto", "src_ip", "src_mac", "dest_ip", "dest_port"})
MAX_SECTIONS: Final = 1000
MAX_OPS: Final = 20

_ZONE_RE: Final = re.compile(r"[A-Za-z0-9_-]{1,32}")
_MAC_RE: Final = re.compile(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")
_TIME_RE: Final = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?")
_PORT_RE: Final = re.compile(r"(\d{1,5})(?:-(\d{1,5}))?")
_DAYS: Final = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_PROTOS: Final = frozenset({"tcp", "udp", "icmp", "all", "esp", "gre"})

_SHARED: Final = ipaddress.ip_network("100.64.0.0/10")  # the provider's own

# Services a network needs from the router to work at all.
_DNS: Final = ("udp", 53)
_DHCP: Final = ("udp", 67)
_ADMIN_PORTS: Final = (22, 80, 443)


class PlanError(Exception):
    """A change that is not made; ``code`` is fixed, ``detail`` a name."""

    def __init__(self, code: str, detail: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


# --- the configuration -----------------------------------------------------------


def _value(value: Any) -> str | list[str]:
    """Strings, and lists of more than one word (``uci show`` hides the rest)."""
    if isinstance(value, list | tuple):
        items = [str(v) for v in value]
        return items[0] if len(items) == 1 else items
    return str(value)


def load(raw: Mapping[str, Any]) -> Config:
    """The sections of ``uci get``/``uci show`` in their order."""
    found = []
    for name, section in raw.items():
        if not isinstance(section, Mapping) or ".type" not in section:
            continue
        options = {
            key: _value(value)
            for key, value in section.items()
            if not key.startswith(".")
        }
        index = section.get(".index")
        found.append(
            (
                index if isinstance(index, int) else 0,
                {".type": str(section[".type"]), ".name": str(name), **options},
            )
        )
    found.sort(key=lambda item: item[0])
    return [section for _, section in found][:MAX_SECTIONS]


def _content(section: Section) -> str:
    return json.dumps(
        [section[".type"], sorted((k, v) for k, v in section.items() if k[0] != ".")],
        ensure_ascii=False,
    )


def same(one: Config, other: Config) -> bool:
    """The same settings in the same order; section names do not count."""
    return [_content(s) for s in one] == [_content(s) for s in other]


def keyed(config: Config) -> dict[str, Section]:
    """key -> section. The key says what a section is, not what uci calls it.

    The name of an unnamed section changes with every edit. Two equal
    sections are told apart by their order.
    """
    found: dict[str, Section] = {}
    seen: dict[str, int] = {}
    for section in config:
        text = _content(section)
        seen[text] = seen.get(text, 0) + 1
        digest = hashlib.sha256(f"{text}|{seen[text]}".encode()).hexdigest()
        found[digest[:16]] = section
    return found


def _of(config: Config, kind: str) -> list[Section]:
    return [s for s in config if s[".type"] == kind]


def _defaults(config: Config) -> Section:
    return next(iter(_of(config, "defaults")), {})


def _zones(config: Config) -> dict[str, Section]:
    return {
        _text(z.get("name")): z
        for z in _of(config, "zone")
        if _on(z.get("enabled")) and _text(z.get("name"))
    }


def _policy(config: Config, zone: Section | None, key: str) -> str:
    value = _text((zone or {}).get(key) or _defaults(config).get(key)).upper()
    return value if value in _VERDICTS else "DROP"


def _internet(config: Config, interfaces: list[Mapping[str, Any]]) -> set[str]:
    zones = [(s[".name"], s) for s in _of(config, "zone") if _on(s.get("enabled"))]
    outer = _internet_zones(zones, internet_interfaces(interfaces))
    return {_text(z.get("name")) for z in outer}


# --- who may go where ---------------------------------------------------------------


def _limited(section: Section) -> bool:
    """The section decides only part of the traffic."""
    for key in _CONDITIONS:
        value = section.get(key)
        if value and not (
            key in ("src_ip", "dest_ip") and _words(value) == ["0.0.0.0/0"]
        ):
            return True
    if section[".type"] == "forwarding":
        return False
    protocols = _protocols(section.get("proto"))
    return protocols != ["all"] and not {"tcp", "udp"} <= set(protocols)


def _chain(config: Config, source: str, dest: str) -> list[tuple[Section, bool]]:
    """(section, allows) in the order the router asks them."""
    found: list[tuple[Section, bool]] = []
    for origin in ("*", source):
        for rule in _of(config, "rule"):
            verdict = _text(rule.get("target")).upper()
            to = _text(rule.get("dest"))
            fits = not to if dest == ROUTER else to in (dest, "*")
            if (
                _text(rule.get("src")) == origin
                and fits
                and _on(rule.get("enabled"))
                and verdict in _VERDICTS
            ):
                found.append((rule, verdict == ACCEPT))
        if dest == ROUTER:
            continue
        found += [
            (f, True)
            for f in _of(config, "forwarding")
            if _text(f.get("src")) == origin
            and _text(f.get("dest")) in (dest, "*")
            and _on(f.get("enabled"))
        ]
    return found


def decide(
    config: Config, source: str, dest: str
) -> tuple[bool, list[Section], Section | None]:
    """(allowed in general, exceptions, the section that decides).

    ``dest`` is a zone or :data:`ROUTER`. None as the last: the policy decides.
    """
    exceptions: list[tuple[Section, bool]] = []
    base: bool | None = None
    by: Section | None = None
    for section, allows in _chain(config, source, dest):
        if _limited(section):
            exceptions.append((section, allows))
            continue
        base, by = allows, section
        break
    if base is None:
        zone = _zones(config).get(source) if dest == ROUTER else None
        base = _policy(config, zone, "input" if dest == ROUTER else "forward") == ACCEPT
    return base, [s for s, allows in exceptions if allows != base], by


def _address_fits(value: Any, address: str) -> bool:
    words = _words(value)
    if not words:
        return True
    try:
        own = ipaddress.ip_address(address)
        plain = [w for w in words if not w.startswith("!")]
        denied = [w[1:] for w in words if w.startswith("!")]

        def hit(nets: list[str]) -> bool:
            return any(own in ipaddress.ip_network(n, strict=False) for n in nets)

        return (not plain or hit(plain)) and not hit(denied)
    except (ValueError, TypeError):
        return False


def admits(
    config: Config, source: str | None, proto: str, port: int, address: str = ""
) -> bool:
    """May ``address`` in zone ``source`` reach this port of the router?

    Careful: a rule with a condition that cannot be checked counts when it
    blocks and does not count when it allows.
    """
    for section, allows in _chain(config, source or "", ROUTER) if source else ():
        protocols = _protocols(section.get("proto"))
        if protocols != ["all"] and proto not in protocols:
            continue
        ranges = _ports(section.get("dest_port"))
        if ranges is not None and not any(a <= port <= b for a, b in ranges):
            continue
        rest = [k for k in _CONDITIONS if k not in ("dest_port", "src_ip", "limit")]
        unclear = any(section.get(key) for key in rest)
        if section.get("src_ip") and not (
            address and _address_fits(section["src_ip"], address)
        ):
            unclear = unclear or not address
            if address:
                continue
        if unclear and allows:
            continue
        return allows
    zone = _zones(config).get(source or "")
    return _policy(config, zone, "input") == ACCEPT


# --- networks ---------------------------------------------------------------------------


def _addresses(iface: Mapping[str, Any]) -> list[str]:
    found = []
    for key in ("ipv4-address", "ipv6-address"):
        for item in iface.get(key) or ():
            if isinstance(item, Mapping) and isinstance(item.get("address"), str):
                found.append(f"{item['address']}/{item.get('mask', 32)}")
    return found


def zone_interfaces(
    zone: Section, interfaces: Iterable[Mapping[str, Any]]
) -> list[Mapping[str, Any]]:
    """The interfaces of a zone, by network name or device."""
    names, devices = set(_words(zone.get("network"))), set(_words(zone.get("device")))
    return [
        i
        for i in interfaces
        if i.get("interface") in names
        or devices.intersection({i.get("l3_device"), i.get("device")} - {None})
    ]


def zone_of_device(
    config: Config, interfaces: list[Mapping[str, Any]], device: str
) -> str | None:
    """The zone of a network device such as ``br-lan``; None = in no zone."""
    for name, zone in _zones(config).items():
        if device in _words(zone.get("device")) or any(
            device in (i.get("l3_device"), i.get("device"))
            for i in zone_interfaces(zone, interfaces)
        ):
            return name
    return None


def guess_role(zone: Section, interfaces: Iterable[Mapping[str, Any]]) -> str:
    """What a network is for, from its names; UNKNOWN rather than a wild guess."""
    if any(i.get("proto") in _VPN_PROTOS for i in interfaces):
        return VPN
    names = [zone.get("name"), *_words(zone.get("network"))]
    for name in names:
        for role, pattern in _ROLE_WORDS:
            if pattern.search(_text(name).lower()):
                return role
    return UNKNOWN


# --- the report of one router --------------------------------------------------------------


def _owner(section: Section, outside: set[str]) -> str:
    """Who changes a section: ``firewall`` (here), ``ports``, ``standard``."""
    if section[".type"] == "redirect":
        return "ports"
    if section[".type"] != "rule" or _text(section.get("target")).upper() != ACCEPT:
        return "firewall"
    source, dest = _text(section.get("src")), _text(section.get("dest"))
    if source not in outside and source != "*":
        return "firewall"
    if dest in outside:
        return "firewall"
    protocols = _protocols(section.get("proto"))
    return "standard" if _standard(section, protocols) else "ports"


def _rule_view(key: str, rule: Section, outside: set[str]) -> dict[str, Any]:
    protocols = _protocols(rule.get("proto"))
    known = {*_FORM, "_name", "icmp_type", "limit"}
    return {
        "key": key,
        "name": _text(rule.get("name") or rule.get("_name")),
        "enabled": _on(rule.get("enabled")),
        "src": _text(rule.get("src")) or None,
        "dest": _text(rule.get("dest")) or None,
        "target": _text(rule.get("target")).upper() or "NONE",
        "proto": protocols,
        "src_ip": _words(rule.get("src_ip")),
        "src_mac": [m.upper() for m in _words(rule.get("src_mac"))],
        "dest_ip": _words(rule.get("dest_ip")),
        "dest_port": _port_text(_ports(rule.get("dest_port"))),
        "family": _family(rule),
        "weekdays": _words(rule.get("weekdays")),
        "start_time": _text(rule.get("start_time")) or None,
        "stop_time": _text(rule.get("stop_time")) or None,
        # conditions the panel names but does not edit
        "more": sorted(k for k in rule if k[0] != "." and k not in known),
        "owner": _owner(rule, outside),
    }


def _upstream_networks(interfaces: list[Mapping[str, Any]]) -> list[str]:
    """Private networks in front of the router, for example a FRITZ!Box."""
    found = []
    for iface in internet_interfaces(interfaces):
        for text in _addresses(iface):
            net = ipaddress.ip_interface(text).network
            if net.version != 4 or net.subnet_of(_SHARED):
                continue
            if net.is_private and net.prefixlen < 31:
                found.append(str(net))
    return found


def analyse(
    raw: Mapping[str, Any],
    roles: Mapping[str, str] | None = None,
    *,
    enabled: bool | None = None,
) -> dict[str, Any]:
    """The report of one router.

    ``raw``: ``interfaces`` and ``firewall`` of ``api.async_read_firewall``.
    ``roles``: zone name -> role as an administrator chose it. ``enabled``:
    False when the firewall service is switched off on the router.
    """
    interfaces = [i for i in raw.get("interfaces") or [] if isinstance(i, Mapping)]
    config = load(raw.get("firewall") or {})
    zones, outside = _zones(config), _internet(config, interfaces)
    keys = keyed(config)
    key_of = {id(section): key for key, section in keys.items()}
    if not zones:
        return {"state": "none", "networks": [], "access": [], "findings": []}

    networks = []
    for name, zone in zones.items():
        members = zone_interfaces(zone, interfaces)
        chosen = (roles or {}).get(name)
        internet = name in outside
        networks.append(
            {
                "zone": name,
                "key": key_of[id(zone)],
                "role": INTERNET if internet else chosen or guess_role(zone, members),
                "role_chosen": not internet and chosen is not None,
                "interfaces": _words(zone.get("network")),
                "devices": _words(zone.get("device")),
                "addresses": [a for i in members for a in _addresses(i)],
                # without the list of interfaces nobody knows: count it as live
                "live": not interfaces
                or any(i.get("up") and _addresses(i) for i in members),
                "input": _policy(config, zone, "input"),
                "output": _policy(config, zone, "output"),
                "forward": _policy(config, zone, "forward"),
                "masq": _on(zone.get("masq"), False),
            }
        )

    access = []
    for net in networks:
        if net["role"] == INTERNET:
            continue
        for dest in [n["zone"] for n in networks if n is not net] + [ROUTER]:
            allowed, exceptions, by = decide(config, net["zone"], dest)
            access.append(
                {
                    "src": net["zone"],
                    "dest": dest,
                    "allowed": allowed,
                    "exceptions": [key_of[id(s)] for s in exceptions],
                    "by": key_of[id(by)] if by is not None else None,
                    "needs_met": dest != ROUTER
                    or (
                        admits(config, net["zone"], *_DNS)
                        and admits(config, net["zone"], *_DHCP)
                    ),
                }
            )

    covered = {id(i) for z in zones.values() for i in zone_interfaces(z, interfaces)}
    return {
        "state": "off" if enabled is False else "ok",
        "internet_live": any(n["live"] for n in networks if n["role"] == INTERNET),
        "networks": networks,
        "access": access,
        "rules": [
            _rule_view(key, s, outside)
            for key, s in keys.items()
            if s[".type"] == "rule"
        ],
        "forwardings": [
            {
                "key": key,
                "src": _text(s.get("src")),
                "dest": _text(s.get("dest")),
                "enabled": _on(s.get("enabled")),
                "family": _family(s),
            }
            for key, s in keys.items()
            if s[".type"] == "forwarding"
        ],
        "defaults": {
            k: _policy(config, None, k) for k in ("input", "output", "forward")
        },
        "port_forwards": len(_of(config, "redirect")),
        "includes": [
            _text(s.get("path")) or s[".name"]
            for s in _of(config, "include")
            if _on(s.get("enabled"))
        ],
        "unassigned": sorted(
            str(i.get("interface"))
            for i in interfaces
            if id(i) not in covered
            and i.get("interface") != "loopback"
            and i.get("up")
            and _addresses(i)
        ),
        "findings": findings(config, networks, access, interfaces, enabled),
    }


# --- is it safe? ------------------------------------------------------------------------------


def findings(
    config: Config,
    networks: list[dict[str, Any]],
    access: list[dict[str, Any]],
    interfaces: list[Mapping[str, Any]],
    enabled: bool | None,
) -> list[dict[str, Any]]:
    """What deserves a look, worst first. ``ops`` empty = no change offered."""
    found: list[dict[str, Any]] = []
    role = {n["zone"]: n["role"] for n in networks}
    live = {n["zone"]: n["live"] for n in networks}

    def add(kind: str, level: str, ops: list[dict[str, Any]], **more: Any) -> None:
        names = [str(more[k]) for k in ("src", "dest") if more.get(k)]
        found.append(
            {
                "id": ":".join([kind, *names]),
                "kind": kind,
                "level": level,
                "ops": ops,
                "src": None,
                "dest": None,
                **more,
            }
        )

    apart = [z for z, r in role.items() if r in _KEPT_APART and live[z]]
    outer = [z for z, r in role.items() if r == INTERNET and live[z]]
    if enabled is False:
        if outer or apart:
            add("off", "bad" if outer else "warn", [])
        return found

    for zone in outer:
        if _policy(config, _zones(config)[zone], "input") == ACCEPT:
            ops = [{"op": "policy", "zone": zone, "input": "REJECT"}]
            add("internet_to_router", "bad", ops, src=zone)
        for dest in (z for z, r in role.items() if r != INTERNET and live[z]):
            allowed, _, by = decide(config, zone, dest)
            if not allowed:
                continue
            ops = [{"op": "access", "src": zone, "dest": dest, "allow": False}]
            if by is None or by[".type"] != "forwarding" or by.get("src") == "*":
                ops = []
            add("internet_to_network", "bad", ops, src=zone, dest=dest)
    if outer and _policy(config, None, "forward") == ACCEPT:
        ops = [{"op": "policy", "zone": None, "forward": "REJECT"}]
        add("all_forwarded", "bad", ops)

    for row in access:
        source, dest = row["src"], row["dest"]
        if source not in apart:
            continue
        if dest == ROUTER:
            if any(admits(config, source, "tcp", p) for p in _ADMIN_PORTS):
                ops = [{"op": "access", "src": source, "dest": ROUTER, "allow": False}]
                if not row["allowed"]:
                    ops = []  # a rule of its own opens it: somebody wanted that
                add("router_admin", "warn", ops, src=source, dest=ROUTER)
            elif not row["needs_met"]:
                ops = [{"op": "basics", "src": source}]
                add("no_basics", "warn", ops, src=source)
        elif role[dest] == HOME and live[dest] and row["allowed"]:
            if row["by"] is None:  # the general policy, reported once above
                continue
            level = "bad" if role[source] == GUEST else "warn"
            ops = [{"op": "access", "src": source, "dest": dest, "allow": False}]
            add("into_home", level, ops, src=source, dest=dest)
        elif role[dest] == INTERNET and row["allowed"] and live[dest]:
            for net in _upstream_networks(interfaces):
                if _blocks(config, source, dest, net):
                    continue
                ops = [{"op": "shield", "src": source, "dest": dest, "net": net}]
                add("upstream_open", "hint", ops, src=source, dest=dest, net=net)
    for net in networks:
        if net["role"] == UNKNOWN and net["live"]:
            add("role_unknown", "hint", [], src=net["zone"])
    order = {"bad": 0, "warn": 1, "hint": 2}
    return sorted(found, key=lambda f: order[f["level"]])


def _blocks(config: Config, source: str, dest: str, net: str) -> bool:
    """A rule closes the whole of ``net`` for ``source``."""
    want = ipaddress.ip_network(net)
    for section, allows in _chain(config, source, dest):
        if section[".type"] == "forwarding" or allows:
            continue
        if any(section.get(k) for k in _CONDITIONS if k not in ("dest_ip", "family")):
            continue
        for word in _words(section.get("dest_ip")):
            try:
                if want.subnet_of(ipaddress.ip_network(word, strict=False)):
                    return True
            except (ValueError, TypeError):
                continue
    return False


# --- changes -------------------------------------------------------------------------------------


def _words_of(value: Any, code: str, check: Callable[[str], bool]) -> list[str]:
    if not isinstance(value, list) or len(value) > 32:
        raise PlanError(code)
    if not all(isinstance(v, str) and check(v) for v in value):
        raise PlanError(code)
    return value


def _is_net(text: str) -> bool:
    try:
        ipaddress.ip_network(text.removeprefix("!"), strict=False)
    except ValueError:
        return False
    return True


def _is_port(text: str) -> bool:
    match = _PORT_RE.fullmatch(text)
    if match is None:
        return False
    first = int(match[1])
    return 0 < first <= int(match[2] or first) <= 65535


def rule_options(values: Mapping[str, Any], zones: Iterable[str]) -> dict[str, Any]:
    """The checked uci options of a rule from the form; PlanError otherwise."""
    if set(values) - set(_FORM):
        raise PlanError("bad_rule")
    out: dict[str, Any] = {}
    name = values.get("name")
    if (
        not isinstance(name, str)
        or not 0 < len(name.strip()) <= 60
        or not name.isprintable()
    ):
        raise PlanError("bad_name")
    out["name"] = name.strip()
    known = {*zones, "*"}
    if values.get("src") not in known:
        raise PlanError("bad_source")
    out["src"] = values["src"]
    if (dest := values.get("dest")) is not None:
        if dest not in known:
            raise PlanError("bad_dest")
        out["dest"] = dest
    if values.get("target") not in _VERDICTS:
        raise PlanError("bad_target")
    out["target"] = values["target"]
    protos = _words_of(
        values.get("proto") or ["all"], "bad_proto", _PROTOS.__contains__
    )
    out["proto"] = protos
    checks: dict[str, tuple[str, Callable[[str], bool]]] = {
        "src_ip": ("bad_address", _is_net),
        "dest_ip": ("bad_address", _is_net),
        "src_mac": ("bad_mac", lambda t: _MAC_RE.fullmatch(t) is not None),
        "dest_port": ("bad_port", _is_port),
        "weekdays": ("bad_time", _DAYS.__contains__),
    }
    for key, (code, check) in checks.items():
        if found := _words_of(values.get(key) or [], code, check):
            out[key] = " ".join(found) if key == "weekdays" else found
    if "dest_port" in out and not set(protos) <= {"tcp", "udp"}:
        raise PlanError("port_needs_protocol")
    if dest is None and "dest_ip" in out:
        raise PlanError("bad_dest")
    family = values.get("family") or "any"
    if family not in ("any", "ipv4", "ipv6"):
        raise PlanError("bad_rule")
    if family != "any":
        out["family"] = family
    for key in ("start_time", "stop_time"):
        if (text := values.get(key)) is not None:
            if not isinstance(text, str) or not _TIME_RE.fullmatch(text):
                raise PlanError("bad_time")
            out[key] = text
    if out.get("start_time") and out.get("start_time") == out.get("stop_time"):
        raise PlanError("bad_time")
    enabled = values.get("enabled", True)
    if not isinstance(enabled, bool):
        raise PlanError("bad_rule")
    if not enabled:
        out["enabled"] = "0"
    return {k: _value(v) for k, v in out.items()}


class _Editor:
    """The operations on a copy of one router's configuration."""

    def __init__(
        self, config: Config, outside: set[str], new_name: Callable[[], str]
    ) -> None:
        self.config = copy.deepcopy(config)
        self.outside = outside
        self._new_name = new_name
        # looked up in the state the person saw, not after an earlier operation
        self._keys = keyed(self.config)

    def _zone(self, name: Any) -> Section:
        zone = _zones(self.config).get(name) if isinstance(name, str) else None
        if zone is None:
            raise PlanError("unknown_network", name if isinstance(name, str) else None)
        return zone

    def _section(self, key: Any) -> Section:
        section = self._keys.get(key) if isinstance(key, str) else None
        if section is None or not any(s is section for s in self.config):
            raise PlanError("config_changed")
        if section[".type"] not in ("rule", "forwarding"):
            raise PlanError("not_editable")
        if _owner(section, self.outside) == "ports":
            raise PlanError("belongs_to_ports", _text(section.get("name")))
        return section

    def _add(self, kind: str, first: bool = False, **options: Any) -> Section:
        section: Section = {".type": kind, ".name": self._new_name(), **options}
        same_kind = [i for i, s in enumerate(self.config) if s[".type"] == kind]
        at = same_kind[0] if first and same_kind else len(self.config)
        self.config.insert(at, section)
        return section

    @staticmethod
    def _switch(section: Section, on: bool) -> None:
        if on:
            section.pop("enabled", None)
        elif _on(section.get("enabled")):
            section["enabled"] = "0"

    # each operation: op_<name>(self, op)

    def op_access(self, op: Mapping[str, Any]) -> None:
        """The switch in a row: may ``src`` reach ``dest`` in general?"""
        source, dest, allow = op.get("src"), op.get("dest"), op.get("allow")
        zone = self._zone(source)
        if not isinstance(allow, bool):
            raise PlanError("bad_rule")
        if dest == ROUTER:
            zone["input"] = ACCEPT if allow else "REJECT"
            if not allow:
                self.op_basics(op)
        else:
            self._zone(dest)
            if source == dest:
                raise PlanError("bad_dest")
            pairs = [
                f
                for f in _of(self.config, "forwarding")
                if (_text(f.get("src")), _text(f.get("dest"))) == (source, dest)
            ]
            if not allow:
                for forwarding in pairs:
                    self._switch(forwarding, False)
            elif whole := [f for f in pairs if not f.get("family")]:
                self._switch(whole[0], True)
            else:
                self._add("forwarding", src=source, dest=dest)
        allowed, _, by = decide(self.config, str(source), str(dest))
        if allowed is not allow:
            name = _text(by.get("name")) or None if by is not None else None
            raise PlanError(
                "rule_decides" if by is not None else "policy_decides", name
            )

    def op_basics(self, op: Mapping[str, Any]) -> None:
        """Name lookup and addresses from the router, which every network needs."""
        source = str(op.get("src"))
        self._zone(source)
        for label, (proto, port) in (("DNS", _DNS), ("DHCP", _DHCP)):
            if admits(self.config, source, proto, port):
                continue
            protocols = ["tcp", "udp"] if port == 53 else proto
            self._add(
                "rule",
                name=f"Allow-{label}-{source}",
                src=source,
                proto=protocols,
                dest_port=str(port),
                target=ACCEPT,
            )
            if not admits(self.config, source, proto, port):
                raise PlanError("rule_decides", label)

    def op_shield(self, op: Mapping[str, Any]) -> None:
        """Close the network in front of the router for ``src``."""
        source, dest, net = op.get("src"), op.get("dest"), op.get("net")
        self._zone(source)
        self._zone(dest)
        if not isinstance(net, str) or not _is_net(net):
            raise PlanError("bad_address")
        self._add(
            "rule",
            first=True,
            name=f"Block-{source}-upstream",
            src=source,
            dest=dest,
            dest_ip=net,
            proto="all",
            target="REJECT",
        )

    def op_policy(self, op: Mapping[str, Any]) -> None:
        """What happens when no rule fits; ``zone`` None = the defaults."""
        if op.get("zone") is None:
            section = _defaults(self.config)
            if not section:
                raise PlanError("not_editable")
        else:
            section = self._zone(op["zone"])
        fields = {k: op[k] for k in ("input", "output", "forward") if k in op}
        if not fields or not all(v in _VERDICTS for v in fields.values()):
            raise PlanError("bad_target")
        section.update(fields)

    def op_enable(self, op: Mapping[str, Any]) -> None:
        if not isinstance(op.get("on"), bool):
            raise PlanError("bad_rule")
        self._switch(self._section(op.get("key")), op["on"])

    def op_delete(self, op: Mapping[str, Any]) -> None:
        section = self._section(op.get("key"))
        if _owner(section, self.outside) == "standard":
            raise PlanError("standard_rule", _text(section.get("name")))
        self.config = [s for s in self.config if s is not section]

    def op_move(self, op: Mapping[str, Any]) -> None:
        """One place up or down among the rules; the first that fits decides."""
        section = self._section(op.get("key"))
        if section[".type"] != "rule" or op.get("to") not in ("up", "down"):
            raise PlanError("not_editable")
        places = [i for i, s in enumerate(self.config) if s[".type"] == "rule"]
        at = next(n for n, i in enumerate(places) if self.config[i] is section)
        other = at + (1 if op["to"] == "down" else -1)
        if not 0 <= other < len(places):
            raise PlanError("nothing_changes")
        self.config.insert(places[other], self.config.pop(places[at]))

    def op_rule(self, op: Mapping[str, Any]) -> None:
        """A new rule, or new values for the one with ``key``."""
        values = op.get("values")
        if not isinstance(values, Mapping):
            raise PlanError("bad_rule")
        options = rule_options(values, _zones(self.config))
        if op.get("key") is None:
            self._add("rule", first=op.get("first") is True, **options)
            return
        section = self._section(op["key"])
        if section[".type"] != "rule":
            raise PlanError("not_editable")
        if _owner(section, self.outside) == "standard":
            raise PlanError("standard_rule", _text(section.get("name")))
        for key in _FORM:
            section.pop(key, None)
        section.pop("_name", None)
        section.update(options)

    def op_forwarding(self, op: Mapping[str, Any]) -> None:
        """A new forwarding between two networks."""
        self.op_access({**op, "allow": True})


OPS: Final = frozenset(
    n.removeprefix("op_") for n in vars(_Editor) if n.startswith("op_")
)


def apply_ops(
    config: Config,
    interfaces: list[Mapping[str, Any]],
    ops: Iterable[Mapping[str, Any]],
    new_name: Callable[[], str],
) -> Config:
    """The configuration after the operations; PlanError when one is refused."""
    editor = _Editor(config, _internet(config, interfaces), new_name)
    for op in ops:
        if op.get("op") not in OPS:
            raise PlanError("bad_rule")
        getattr(editor, f"op_{op['op']}")(op)
    if same(config, editor.config):
        raise PlanError("nothing_changes")
    return editor.config


def _quoted(text: str) -> str:
    if any(ord(c) < 32 for c in text):
        raise PlanError("bad_rule")
    return "'" + text.replace("'", "'\\''") + "'"


def batch(old: Config, new: Config) -> str:
    """``uci batch`` lines that turn ``old`` into ``new``."""
    lines: list[str] = []
    before = {s[".name"]: s for s in old}
    kept = {s[".name"] for s in new}
    for name in before:
        if name not in kept:
            lines.append(f"delete firewall.{name}")
    for section in new:
        name = section[".name"]
        base = before.get(name)
        if base is None:
            lines.append(f"set firewall.{name}={section['.type']}")
        base = base or {}
        for option in {**base, **section}:
            if option.startswith(".") or base.get(option) == section.get(option):
                continue
            path = f"firewall.{name}.{option}"
            if option in base:
                lines.append(f"delete {path}")
            value = section.get(option)
            if isinstance(value, list):
                lines += [f"add_list {path}={_quoted(v)}" for v in value]
            elif value is not None:
                lines.append(f"set {path}={_quoted(value)}")
    order = [n for n in before if n in kept] + [
        s[".name"] for s in new if s[".name"] not in before
    ]
    want = [s[".name"] for s in new]
    lines += [f"reorder firewall.{name}={at}" for name, at in _moves(order, want)]
    return "".join(f"{line}\n" for line in lines)


def _moves(order: list[str], want: list[str]) -> list[tuple[str, int]]:
    """Few moves from one order to the other."""
    if order == want:
        return []
    for name in want:  # one section moved: the usual case
        if [n for n in order if n != name] == [n for n in want if n != name]:
            return [(name, want.index(name))]
    moves, now = [], list(order)
    for at, name in enumerate(want):
        if now[at] != name:
            now.remove(name)
            now.insert(at, name)
            moves.append((name, at))
    return moves


def judge(
    old: Config,
    new: Config,
    interfaces: list[Mapping[str, Any]],
    roles: Mapping[str, str],
    *,
    client: str,
    client_device: str,
    ports: Iterable[int],
) -> dict[str, Any]:
    """Refuse what is dangerous, name what changes.

    ``client``/``client_device``: the address Home Assistant comes from and
    the device it arrives on, both as the router sees them. ``ports``: what
    Home Assistant uses on the router (SSH and ubus).
    """
    outside = _internet(new, interfaces) | _internet(old, interfaces)
    zone = zone_of_device(new, interfaces, client_device)
    for port in ports:
        if not admits(new, zone, "tcp", port, client):
            raise PlanError("locks_out")
    inside = [z for z in _zones(new) if z not in outside]
    for source in sorted(outside):
        for dest in [*inside, ROUTER]:
            was = decide(old, source, dest)
            now = decide(new, source, dest)
            if now[0] and not was[0]:
                raise PlanError("opens_internet")
            had = {_content(s) for s in was[1]}
            if not now[0] and any(
                _content(s) not in had
                and _text(s.get("target")).upper() == ACCEPT
                and not (_standard(s, _protocols(s.get("proto"))))
                for s in now[1]
            ):
                raise PlanError("opens_internet")

    changes: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    def warn(code: str, src: str | None = None, dest: str | None = None) -> None:
        warnings.append({"code": code, "src": src, "dest": dest})

    role = {
        name: INTERNET
        if name in outside
        else roles.get(name) or guess_role(z, zone_interfaces(z, interfaces))
        for name, z in _zones(new).items()
    }
    for source in inside:
        for dest in [z for z in _zones(new) if z != source] + [ROUTER]:
            was, now = decide(old, source, dest), decide(new, source, dest)
            if was[0] != now[0]:
                changes.append({"src": source, "dest": dest, "allowed": now[0]})
                if dest != ROUTER and role[dest] == INTERNET and not now[0]:
                    warn("internet_lost", source, dest)
                if now[0] and role[source] in _KEPT_APART:
                    if dest == ROUTER:
                        warn("admin_open", source)
                    elif role[dest] == HOME:
                        warn("home_open", source, dest)
            if dest == ROUTER:
                for proto, port in (_DNS, _DHCP):
                    if admits(old, source, proto, port) and not admits(
                        new, source, proto, port
                    ):
                        warn("basics_lost", source)
                        break
                if role[source] == HOME and any(
                    admits(old, source, "tcp", p) and not admits(new, source, "tcp", p)
                    for p in _ADMIN_PORTS
                ):
                    warn("home_admin_lost", source)

    def active_standard(config: Config) -> set[str]:
        return {
            _text(s.get("name"))
            for s in _of(config, "rule")
            if _on(s.get("enabled")) and _owner(s, outside) == "standard"
        }

    for name in sorted(active_standard(old) - active_standard(new)):
        warnings.append({"code": "standard_off", "src": name, "dest": None})
    return {"changes": changes, "warnings": warnings}


def compare(reports: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Where routers with the same networks decide differently.

    ``reports``: router id -> :func:`analyse`. A row per pair of networks
    that at least two routers have, with the answer of each.
    """
    rows: dict[tuple[str, str], dict[str, bool]] = {}
    for router, report in reports.items():
        live = {n["zone"] for n in report.get("networks", ()) if n["live"]}
        for row in report.get("access", ()):
            if row["src"] in live and (row["dest"] in live or row["dest"] == ROUTER):
                answers = rows.setdefault((row["src"], row["dest"]), {})
                answers[router] = row["allowed"]
    return [
        {"src": src, "dest": dest, "answers": answers}
        for (src, dest), answers in rows.items()
        if len(set(answers.values())) > 1
    ]


def icmp_only(rule: Mapping[str, Any]) -> bool:
    """Only ping and control messages; of no interest to most people."""
    return set(rule["proto"]) <= _ICMP
