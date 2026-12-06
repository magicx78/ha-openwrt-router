"""DHCP health checks (pure functions, no HA).

- ``parse_dhcp_config``: pools (``config dhcp``) and static hosts
  (``config host``) from ``uci get dhcp``.
- ``pool_usage``: per active pool the share of its range covered by leases.
- ``client_dhcp_status``: whether an associated Wi-Fi client got an address.

Router output is untrusted: every field is validated, nothing is executed.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from datetime import datetime
from typing import Any

DHCP_OK = "ok"
DHCP_PENDING = "pending"
DHCP_MISSING = "dhcp_missing"
DHCP_STATIC_NO_LEASE = "static_no_lease"

# A client must be associated this long before a missing lease counts.
DHCP_MISSING_AFTER_SECONDS = 180


@dataclass(frozen=True)
class Pool:
    """One DHCP pool (uci ``config dhcp`` section)."""

    name: str
    interface: str
    start: int
    limit: int


def parse_dhcp_config(values: Any) -> tuple[list[Pool], frozenset[str]]:
    """Return (active IPv4 pools, MACs of static hosts) from ``uci get dhcp``.

    A pool is active unless ``ignore`` is set or ``dhcpv4`` is ``disabled``.
    Static host MACs may be a list or a space separated string; they are
    upper-cased. Broken sections are skipped.
    """
    pools: list[Pool] = []
    static: set[str] = set()
    if not isinstance(values, dict):
        return pools, frozenset()
    for name, section in values.items():
        if not isinstance(section, dict):
            continue
        kind = section.get(".type")
        if kind == "dhcp":
            if _truthy(section.get("ignore")) or section.get("dhcpv4") == "disabled":
                continue
            interface = section.get("interface")
            start = _as_int(section.get("start"), 100)
            limit = _as_int(section.get("limit"), 150)
            if (
                not isinstance(interface, str)
                or not interface
                or limit <= 0
                or start < 0
            ):
                continue
            # Anonymous sections get a hash name (cfgXXXXXX) that changes
            # with their options: name them after the interface instead.
            pool_name = (
                interface
                if _truthy(section.get(".anonymous"))
                else str(section.get(".name") or name)
            )
            pools.append(Pool(pool_name, interface, start, limit))
        elif kind == "host":
            macs = section.get("mac")
            if isinstance(macs, str):
                macs = macs.split()
            if isinstance(macs, list):
                static.update(m.upper() for m in macs if isinstance(m, str) and m)
    return pools, frozenset(static)


# dnsmasq names of the DNS-server option (DHCPv4 option 6, DHCPv6 option 23)
_DNS_OPTION_NAMES = frozenset(
    {"6", "option:6", "option:dns-server", "option6:23", "option6:dns-server"}
)
# leading dnsmasq qualifiers of a ``dhcp-option`` before the option itself
_OPTION_QUALIFIERS = ("tag:", "net:", "encap:", "vi-encap:", "vendor:")
MAX_DHCP_DNS_SERVERS = 32


def _dns_servers_of(option: Any) -> list[str]:
    """Addresses of one ``dhcp_option`` value if it is the DNS-server option."""
    if not isinstance(option, str):
        return []
    tokens = [t.strip() for t in option.split(",")]
    while tokens and tokens[0].lower().startswith(_OPTION_QUALIFIERS):
        tokens.pop(0)
    if not tokens or tokens[0].lower() not in _DNS_OPTION_NAMES:
        return []
    found = []
    for token in tokens[1:]:
        try:
            addr = ipaddress.ip_address(token.strip("[]"))
        except ValueError:
            continue
        if not addr.is_unspecified:  # 0.0.0.0 = "the router itself"
            found.append(addr.compressed)
    return found


def parse_dhcp_dns(values: Any) -> tuple[frozenset[str], tuple[str, ...]]:
    """Return (DNS servers handed out by DHCP, local domains) from ``uci get dhcp``.

    DNS servers come from ``dhcp_option``/``dhcp_option_force`` (option 6 /
    ``option:dns-server``, also the DHCPv6 forms) of every DHCP section that
    is not ``ignore``d; the local domains from the ``domain`` option of the
    ``dnsmasq`` sections (lower case). Broken values are skipped.
    """
    servers: set[str] = set()
    domains: list[str] = []
    if not isinstance(values, dict):
        return frozenset(), ()
    for section in values.values():
        if not isinstance(section, dict):
            continue
        kind = section.get(".type")
        if kind == "dhcp" and not _truthy(section.get("ignore")):
            for key in ("dhcp_option", "dhcp_option_force"):
                options = section.get(key)
                for option in [options] if isinstance(options, str) else options or ():
                    servers.update(_dns_servers_of(option))
        elif kind == "dnsmasq":
            domain = section.get("domain")
            if isinstance(domain, str) and domain.strip():
                domains.append(domain.strip().rstrip(".").lower())
    limited = frozenset(sorted(servers)[:MAX_DHCP_DNS_SERVERS])
    return limited, tuple(dict.fromkeys(domains))


@dataclass(frozen=True)
class DnsDependency:
    """Who may use another router's DNS, from one ``uci get dhcp`` (C2-I).

    ``uses``: addresses this router hands out as DNS (option 6/23 of any
    section with ``dhcp_option``/``dhcp_option_force``, also ``tag``,
    ``mac``, ``vendorclass`` sections, several options in one value), hands
    out by odhcpd (``dns`` of a ``dhcp`` section) or forwards to
    (``server``/``local`` of the ``dnsmasq`` sections, forms ``addr``,
    ``addr#port``, ``/dom/addr``).
    ``serves_dns_v6``: a ``dhcp`` section runs odhcpd as router
    advertisement or DHCPv6 server/hybrid, which announces this router's
    own address as DNS. ``complete``: every value was read; anything not
    readable makes it False (the caller treats it as unknown). No limit on
    the number of addresses (Self-Healing must not drop one).
    """

    uses: frozenset[str]
    serves_dns_v6: bool
    complete: bool


_ODHCPD_SERVING = frozenset({"server", "hybrid"})


def _server_target(value: Any) -> tuple[str | None, bool]:
    """(address, readable) of one dnsmasq ``server`` value."""
    if not isinstance(value, str) or not value.strip():
        return None, False
    raw = value.strip()
    if raw.startswith("/"):
        # /domain/[addr]: a domain-only (local) rule has no address
        raw = raw.rsplit("/", 1)[1]
        if raw in ("", "#"):
            return None, True
    raw = raw.split("#", 1)[0].split("@", 1)[0].strip()
    try:
        return ipaddress.ip_address(raw.strip("[]")).compressed, True
    except ValueError:
        return None, False


def _is_dns_option(name: str) -> bool | None:
    """Whether a ``dhcp_option`` option field is the DNS-server option
    (4: ``6``, ``option:6``, ``option:dns-server``; 6: ``option6:23``,
    ``option6:dns-server``); None: not a readable option field."""
    low = name.strip().lower()
    for prefix, number in (("option6:", 23), ("option:", 6), ("", 6)):
        if prefix and not low.startswith(prefix):
            continue
        rest = low[len(prefix) :]
        if prefix and rest == "dns-server":
            return True
        try:
            return int(rest) == number
        except ValueError:
            # a named option other than dns-server is readable
            return False if prefix and rest else None
    return None


def _dns_option_complete(option: Any) -> tuple[list[str], bool]:
    """Addresses of the DNS-server options in one ``dhcp_option`` value and
    whether every part was readable (other options: nothing, readable).

    A value may hold several options separated by whitespace (the init
    script splits it, e.g. ``'3,192.0.2.1 6,192.0.2.5'``). An option field
    that is neither a number nor ``option:``/``option6:`` makes it
    unreadable (unknown qualifier, typo), and so does an unreadable address.
    """
    if not isinstance(option, str) or not option.strip():
        return [], False
    found: list[str] = []
    for part in option.split():
        tokens = [t.strip() for t in part.split(",")]
        while tokens and tokens[0].lower().startswith(_OPTION_QUALIFIERS):
            tokens.pop(0)
        if not tokens:
            return found, False
        is_dns = _is_dns_option(tokens[0])
        if is_dns is None:
            return found, False
        if not is_dns:
            continue
        for token in tokens[1:]:
            try:
                addr = ipaddress.ip_address(token.strip("[]"))
            except ValueError:
                return found, False
            if not addr.is_unspecified:
                found.append(addr.compressed)
    return found, True


def _values(raw: Any) -> list[Any]:
    if raw is None:
        return []
    return (
        [raw] if isinstance(raw, str) else list(raw) if isinstance(raw, list) else [raw]
    )


# resolv files dnsmasq reads by default on OpenWrt (current, older)
_DEFAULT_RESOLVFILES = frozenset(
    {"/tmp/resolv.conf.d/resolv.conf.auto", "/tmp/resolv.conf.auto"}
)


def _address_list(raw: Any, uses: set[str]) -> bool:
    """Add the addresses of an odhcpd ``dns`` list; False if unreadable."""
    ok = True
    for value in _values(raw):
        if not isinstance(value, str):
            ok = False
            continue
        for token in value.split():
            try:
                addr = ipaddress.ip_address(token.strip("[]"))
            except ValueError:
                ok = False
                continue
            if not addr.is_unspecified:
                uses.add(addr.compressed)
    return ok


def parse_dns_dependency(values: Any) -> DnsDependency | None:
    """The :class:`DnsDependency` of one ``uci get dhcp`` (None: unreadable).

    Incomplete (``complete=False``) when anything that may point a client
    or a resolver at another address cannot be read: an unreadable
    ``dhcp_option``, ``server``/``local`` or odhcpd ``dns`` value, a
    ``serversfile``, ``rev_server`` or odhcpd ``dnr``, a ``resolvfile``
    other than the default, no
    ``dnsmasq`` section at all. Not covered: ``confdir`` and
    ``/etc/dnsmasq.conf`` (not part of ``uci get dhcp``).
    """
    if not isinstance(values, dict):
        return None
    uses: set[str] = set()
    complete = True
    serves_v6 = False
    seen_dnsmasq = False
    for section in values.values():
        if not isinstance(section, dict):
            complete = False
            continue
        kind = section.get(".type")
        for key in ("dhcp_option", "dhcp_option_force"):
            for option in _values(section.get(key)):
                found, ok = _dns_option_complete(option)
                uses.update(found)
                complete = complete and ok
        if kind == "dnsmasq":
            seen_dnsmasq = True
            for key in ("server", "local"):
                for server in _values(section.get(key)):
                    addr, ok = _server_target(server)
                    complete = complete and ok
                    if addr is not None:
                        uses.add(addr)
            # forwards the parser does not read (file, reverse zones)
            for key in ("serversfile", "rev_server"):
                if section.get(key) not in (None, "", []):
                    complete = False
            resolvfile = section.get("resolvfile")
            if resolvfile not in (None, "") and (
                not isinstance(resolvfile, str)
                or resolvfile.strip() not in _DEFAULT_RESOLVFILES
            ):
                complete = False
        elif kind == "dhcp":
            # odhcpd as server announces this router's own address as DNS
            # (RA, DHCPv6 and its own DHCPv4 server)
            for key in ("ra", "dhcpv6", "dhcpv4"):
                mode = section.get(key)
                if mode is None:
                    continue
                if not isinstance(mode, str):
                    complete = False
                elif mode.strip().lower() in _ODHCPD_SERVING:
                    serves_v6 = True
            complete = _address_list(section.get("dns"), uses) and complete
            if section.get("dnr") not in (None, "", []):
                # RFC 9463 DNR entries of newer odhcpd: not read
                complete = False
    if not seen_dnsmasq:
        complete = False
    return DnsDependency(frozenset(uses), serves_v6, complete)


def pool_usage(
    pools: list[Pool],
    network_interfaces: list[dict[str, Any]],
    leases: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return usage per pool whose interface has an IPv4 subnet.

    The pool range is ``network + start … + limit - 1`` (clamped to the
    subnet), usage = leases with an IP in that range / range size.
    """
    subnets: dict[str, ipaddress.IPv4Network] = {}
    for iface in network_interfaces or []:
        if not isinstance(iface, dict):
            continue
        name = iface.get("logical_name")
        addr = iface.get("ipv4_addr")
        prefix = iface.get("prefix_len")
        if not isinstance(name, str) or not isinstance(addr, str):
            continue
        try:
            subnets[name] = ipaddress.IPv4Network(f"{addr}/{int(prefix)}", strict=False)
        except (TypeError, ValueError):
            continue

    lease_ips: list[ipaddress.IPv4Address] = []
    for lease in (leases or {}).values():
        ip = lease.get("ip") if isinstance(lease, dict) else None
        try:
            lease_ips.append(ipaddress.IPv4Address(ip))
        except (ipaddress.AddressValueError, ValueError, TypeError):
            continue

    result: list[dict[str, Any]] = []
    for pool in pools:
        net = subnets.get(pool.interface)
        if net is None or net.num_addresses < 4:
            continue
        first = int(net.network_address) + pool.start
        last = min(first + pool.limit - 1, int(net.broadcast_address) - 1)
        if first > last:
            continue
        size = last - first + 1
        used = sum(1 for ip in lease_ips if first <= int(ip) <= last)
        result.append(
            {
                "name": pool.name,
                "interface": pool.interface,
                "size": size,
                "leases": used,
                "usage_pct": round(used / size * 100, 1),
            }
        )
    return result


def client_dhcp_status(
    mac: str,
    connected_since: Any,
    now: datetime,
    lease_macs: frozenset[str] | set[str],
    arp_macs: frozenset[str] | set[str],
    static_macs: frozenset[str] | set[str],
) -> str:
    """Classify whether an associated Wi-Fi client has an address.

    ``dhcp_missing`` only if all apply: associated for at least
    DHCP_MISSING_AFTER_SECONDS, no lease on any router, not in the ARP table
    of any router and not a static host. A static host without lease is
    ``static_no_lease``. All MAC sets must be upper case.
    """
    mac = mac.upper()
    if mac in lease_macs:
        return DHCP_OK
    since = _parse_time(connected_since)
    settled = (
        since is not None
        and (now - since).total_seconds() >= DHCP_MISSING_AFTER_SECONDS
    )
    if mac in static_macs:
        return DHCP_STATIC_NO_LEASE if settled else DHCP_PENDING
    if mac in arp_macs:
        return DHCP_OK  # address configured on the device itself
    return DHCP_MISSING if settled else DHCP_PENDING


def _parse_time(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else None
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else None


def _truthy(value: Any) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _as_int(value: Any, default: int) -> int:
    if value is None:
        return default
    try:
        return int(str(value).strip())
    except ValueError:
        return default
