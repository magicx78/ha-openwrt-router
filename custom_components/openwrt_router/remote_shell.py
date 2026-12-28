"""Shell commands for remote access (docs/remote-access.md). No Home Assistant import.

Used by api.py when the login may not do the same over ubus. Run on real
OpenWrt by scripts/openwrt_vm_remote_test.py.
"""

from __future__ import annotations

import ipaddress
import re
import shlex
from typing import Final

INTERFACE_NAME_RE: Final = re.compile(r"[A-Za-z0-9_]{1,32}")
FIREWALL_SECTION_RE: Final = re.compile(
    r"@(?:redirect|rule)\[\d{1,3}\]|[A-Za-z0-9_]{1,64}"
)
RC_UNSAVED_CHANGES: Final = 9
RC_ADDRESS_IN_USE: Final = 10
RC_NOT_THERE: Final = 11
# Peers made by Home Assistant; no command here touches another one.
PEER_SECTION_PREFIX: Final = "ha_vpn_"
_PEER_SECTION_RE: Final = re.compile(rf"{PEER_SECTION_PREFIX}[0-9a-f]{{8}}")
_PUBLIC_KEY_RE: Final = re.compile(r"[A-Za-z0-9+/]{43}=")


def tunnel_command(interface: str, up: bool) -> str:
    """Start or stop one network interface; ValueError for an odd name."""
    if not INTERFACE_NAME_RE.fullmatch(interface):
        raise ValueError("not an interface name")
    return f"ubus call network.interface.{interface} {'up' if up else 'down'}"


def ddns_command(running: bool) -> str:
    """Start or stop the DDNS service."""
    return f"/etc/init.d/ddns {'start' if running else 'stop'}"


def firewall_command(section: str, enabled: bool) -> str:
    """Save ``enabled`` of one redirect or rule and load the firewall again.

    Ends with RC_UNSAVED_CHANGES, and changes nothing, when somebody left
    changes unsaved on the router: saving would save theirs as well.
    """
    if not FIREWALL_SECTION_RE.fullmatch(section):
        raise ValueError("not a firewall section")
    option = shlex.quote(f"firewall.{section}.enabled={'1' if enabled else '0'}")
    return (
        f'[ -z "$(uci -q changes firewall)" ] || exit {RC_UNSAVED_CHANGES}; '
        f"uci set {option} && uci commit firewall && /etc/init.d/firewall reload"
    )


def tunnel_facts_command(interface: str) -> str:
    """Print public key, port and the networks the peers have; nothing secret.

    Also the peers that are switched off. The configuration is filtered on the
    router: it holds the private key.
    """
    if not INTERFACE_NAME_RE.fullmatch(interface):
        raise ValueError("not an interface name")
    return (
        f"wg show {interface} public-key && wg show {interface} listen-port && "
        f"wg show {interface} allowed-ips | cut -f2- && uci -q show network | "
        f"""awk -F= '$2=="wireguard_{interface}"{{s=$1"."}} """
        """s!="" && index($0,s"allowed_ips=")==1{print substr($0,length(s)+13)}'"""
    )


def add_peer_command(
    interface: str, section: str, public_key: str, address: str, name: str
) -> str:
    """Save one new peer and let it in at once; nobody is cut off.

    RC_UNSAVED_CHANGES as above, RC_ADDRESS_IN_USE when another peer has the
    address. Nothing stays behind when a step fails.
    """
    if not (
        INTERFACE_NAME_RE.fullmatch(interface)
        and _PEER_SECTION_RE.fullmatch(section)
        and _PUBLIC_KEY_RE.fullmatch(public_key)
    ):
        raise ValueError("not a peer")
    net = f"{ipaddress.IPv4Address(address)}/32"
    sec = f"network.{section}"
    return (
        f"wg show {interface} public-key >/dev/null || exit 1; "
        f'[ -z "$(uci -q changes network)" ] || exit {RC_UNSAVED_CHANGES}; '
        f"{{ wg show {interface} allowed-ips; uci -q show network | "
        rf"""grep '\.allowed_ips='; }} | tr "'" ' ' | grep -qwF '{net}' """
        f"&& exit {RC_ADDRESS_IN_USE}; "
        f"uci set {sec}=wireguard_{interface} && "
        f"uci set {shlex.quote(f'{sec}.public_key={public_key}')} && "
        f"uci set {shlex.quote(f'{sec}.description={name}')} && "
        f"uci add_list {sec}.allowed_ips={net} && uci commit network && "
        f"wg set {interface} peer '{public_key}' allowed-ips {net} && exit 0; "
        f"uci -q revert network; uci -q delete {sec} && uci commit network; exit 1"
    )


def remove_peer_command(interface: str, section: str) -> str:
    """Take a peer made by Home Assistant away, at once and for good.

    RC_NOT_THERE when it is gone already.
    """
    if not INTERFACE_NAME_RE.fullmatch(interface) or not _PEER_SECTION_RE.fullmatch(
        section
    ):
        raise ValueError("not a peer")
    sec = f"network.{section}"
    return (
        f'[ -z "$(uci -q changes network)" ] || exit {RC_UNSAVED_CHANGES}; '
        f'[ "$(uci -q get {sec})" = wireguard_{interface} ] || exit {RC_NOT_THERE}; '
        f"key=$(uci -q get {sec}.public_key); "
        f"uci delete {sec} && uci commit network || exit 1; "
        f"wg show {interface} public-key >/dev/null 2>&1 || exit 0; "
        f'wg set {interface} peer "$key" remove'
    )
