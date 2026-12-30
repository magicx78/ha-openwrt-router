"""Pure helpers of the guided router setup (config_flow, docs/setup-guide.md).

No network and no Home Assistant state: reading what a person typed as the
router address, sorting the result of the rights check into "works / works
partly / important things missing", and the texts that are shown as values
inside a translated dialog (feature names, shell commands).

Home Assistant translates the dialogs themselves; values put into them it
cannot translate, so the feature names exist here in German and English and
follow the language set for the Home Assistant server.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, NamedTuple
from urllib.parse import urlsplit

from .const import (
    CAPABILITY_NO_WIFI,
    PROTOCOL_HTTP,
    PROTOCOL_HTTPS_INSECURE,
)

# capability of OpenWrtAPI.check_capabilities -> (German, English) name
FEATURE_NAMES: dict[str, tuple[str, str]] = {
    "system_info": (
        "Auslastung, Speicher und Laufzeit",
        "Load, memory and uptime",
    ),
    "network_dump": (
        "Internet- und Netzwerkanschlüsse",
        "Internet and network connections",
    ),
    "network_wireless": ("WLAN-Status", "Wi-Fi status"),
    "hostapd_clients": ("Verbundene WLAN-Geräte", "Connected Wi-Fi devices"),
    "iwinfo": ("WLAN-Signalstärke", "Wi-Fi signal strength"),
    "luci_rpc_dhcp": (
        "Namen und IP-Adressen der Geräte (DHCP)",
        "Names and IP addresses of devices (DHCP)",
    ),
    "uci_get": ("Einstellungen lesen (UCI)", "Reading settings (UCI)"),
    "file_read": ("Systeminformationen lesen", "Reading system information"),
    "lldp_neighbors": (
        "Verkabelung zwischen Routern (LLDP, optional)",
        "Cabling between routers (LLDP, optional)",
    ),
}

# LLDP needs an extra package, not a right: a miss is shown but never counts.
OPTIONAL_FEATURE = "lldp_neighbors"
WIFI_DEVICES_FEATURE = "hostapd_clients"
NO_WIFI_NOTE = (
    " (das WLAN des Routers ist aus, oder er hat keins)",
    " (the Wi-Fi of the router is off, or it has none)",
)

# Without these the integration cannot do its basic job.
REQUIRED_FEATURES: frozenset[str] = frozenset(
    {"system_info", "network_dump", "network_wireless"}
)

_STANDARD_PORTS = (80, 443)


class TypedAddress(NamedTuple):
    """A router address as typed; ``port``/``protocol`` only when unusual."""

    host: str
    port: int | None = None
    protocol: str | None = None


def parse_address(raw: str) -> TypedAddress | None:
    """Read an address the way people copy it from the browser.

    ``192.168.1.1``, ``http://192.168.1.1/cgi-bin/luci/`` and
    ``router.lan:8080`` all work. A user name or password inside the
    address is dropped. None: not readable, or IPv6 (the integration
    reaches routers by IPv4 address or name). The caller still checks the
    host itself.
    """
    text = raw.strip()
    if not text:
        return None
    try:
        parts = urlsplit(text if "://" in text else f"//{text}")
        host = parts.hostname
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("", "http", "https") or not host or ":" in host:
        return None
    if port is None or port in _STANDARD_PORTS:
        return TypedAddress(host)
    https = parts.scheme == "https" or (not parts.scheme and port % 1000 == 443)
    return TypedAddress(host, port, PROTOCOL_HTTPS_INSECURE if https else PROTOCOL_HTTP)


# A router password is typed rarely and kept for years: length beats rules.
MIN_PASSWORD_LENGTH = 10
ERROR_PASSWORD_SHORT = "password_short"
ERROR_PASSWORD_MISMATCH = "password_mismatch"
ERROR_PASSWORD_SIMPLE = "password_simple"
ERROR_PASSWORD_NOT_SET = "password_not_set"
ERROR_PASSWORD_STILL_MISSING = "password_still_missing"


# rows people type when asked for "any" password
_RUNS = (
    "0123456789" * 3,
    "abcdefghijklmnopqrstuvwxyz" * 2,
    "qwertzuiopasdfghjklyxcvbnm",
    "qwertyuiopasdfghjklzxcvbnm",
)


def password_problem(new: str, repeat: str) -> str | None:
    """Why a new router password is refused; None when it is fine.

    Deliberately few rules: long enough, typed twice the same, and not one
    character repeated or a plain run like ``1234567890``.
    """
    if new != repeat:
        return ERROR_PASSWORD_MISMATCH
    if len(new) < MIN_PASSWORD_LENGTH:
        return ERROR_PASSWORD_SHORT
    low = new.lower()
    if len(set(low)) < 4 or any(low in run or low in run[::-1] for run in _RUNS):
        return ERROR_PASSWORD_SIMPLE
    return None


def missing_features(capabilities: Mapping[str, bool]) -> frozenset[str]:
    """Features that do not work, without the optional LLDP.

    Without any Wi-Fi interface nobody can be connected: nothing is missing.
    """
    return frozenset(
        cap
        for cap in FEATURE_NAMES
        if cap != OPTIONAL_FEATURE
        and not capabilities.get(cap)
        and not (cap == WIFI_DEVICES_FEATURE and capabilities.get(CAPABILITY_NO_WIFI))
    )


def feature_list(capabilities: Mapping[str, bool], language: Any) -> str:
    """One Markdown line per feature with its state."""
    index = 0 if str(language).lower().startswith("de") else 1
    missing = missing_features(capabilities)
    lines = []
    for cap, names in FEATURE_NAMES.items():
        if capabilities.get(cap):
            icon = "✅"
        elif cap == OPTIONAL_FEATURE:
            icon = "ℹ️"
        else:
            icon = "❌"
        note = ""
        if cap == WIFI_DEVICES_FEATURE and cap not in missing and icon == "❌":
            icon, note = "ℹ️", NO_WIFI_NOTE[index]
        lines.append(f"- {icon} {names[index]}{note}")
    return "\n".join(lines)


def system_name(board_info: Mapping[str, Any]) -> str:
    """``OpenWrt 24.10.0`` from the board info, "OpenWrt" when unknown."""
    release = board_info.get("release")
    release = release if isinstance(release, Mapping) else {}
    name = f"{release.get('distribution') or 'OpenWrt'} {release.get('version') or ''}"
    return name.strip()


def install_commands() -> str:
    """Packages the integration talks to, for both package managers."""
    packages = (
        "uhttpd uhttpd-mod-ubus rpcd rpcd-mod-file rpcd-mod-iwinfo "
        "rpcd-mod-luci rpcd-mod-rpcsys"
    )
    return (
        "```\n"
        "# OpenWrt 25.12 or newer\n"
        f"apk update && apk add {packages}\n"
        "# OpenWrt 24.10 or older\n"
        f"opkg update && opkg install {packages}\n"
        "\n"
        "service rpcd restart && service uhttpd restart\n"
        "```"
    )


def acl_commands() -> str:
    """The rights file as a copy-and-paste command, from the real content."""
    from .acl_provisioning import ACL_FILE_PATH, RPCD_ACL_CONTENT

    return (
        "```\n"
        f"cat > {ACL_FILE_PATH} <<'EOF'\n"
        f"{json.dumps(RPCD_ACL_CONTENT, indent=2)}\n"
        "EOF\n"
        "service rpcd restart\n"
        "```"
    )
