"""Shell commands for remote access (docs/remote-access.md). No Home Assistant import.

Used by api.py when the login may not do the same over ubus. Run on real
OpenWrt by scripts/openwrt_vm_remote_test.py.
"""

from __future__ import annotations

import re
import shlex
from typing import Final

INTERFACE_NAME_RE: Final = re.compile(r"[A-Za-z0-9_]{1,32}")
FIREWALL_SECTION_RE: Final = re.compile(
    r"@(?:redirect|rule)\[\d{1,3}\]|[A-Za-z0-9_]{1,64}"
)
RC_UNSAVED_CHANGES: Final = 9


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
