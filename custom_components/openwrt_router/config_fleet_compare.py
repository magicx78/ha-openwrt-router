"""Comparison of two routers: which differences are normal (pure logic).

Two routers never have the same configuration: name, address, radio channel
and the names of the network ports differ by design. The panel separates
these *usual* differences from the ones worth a look, for example an
encryption mode, a firewall rule or a DHCP option that only one router has.

"Usual" is only a sorting hint, never a statement that a value is right: the
panel shows both groups. No Home Assistant import, no network, no values in
logs.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

# config -> options that belong to one single router or device
_USUAL_OPTIONS: Final[Mapping[str, frozenset[str]]] = {
    "system": frozenset({"hostname", "description", "notes"}),
    "network": frozenset(
        {
            "ipaddr",
            "ip6addr",
            "ip6prefix",
            "macaddr",
            "ula_prefix",
            "ports",
            "device",
            "ifname",
        }
    ),
    "wireless": frozenset(
        {
            "channel",
            "path",
            "phy",
            "macaddr",
            "bssid",
            "nasid",
            "ifname",
            "device",
            "txpower",
            "cell_density",
        }
    ),
    "uhttpd": frozenset({"cert", "key", "commonname"}),
}
# config -> section types that only describe the hardware or this router
_USUAL_SECTIONS: Final[Mapping[str, frozenset[str]]] = {
    "network": frozenset({"switch", "switch_vlan", "switch_port"}),
    "dhcp": frozenset({"host"}),  # fixed addresses of this router's devices
}
# whole configurations about lights and hardware only
_USUAL_CONFIGS: Final = frozenset({"ubootenv", "ucitrack", "luci_statistics"})


def usual_difference(config: Any, section_type: Any, option: Any) -> bool:
    """True for a difference two routers normally have."""
    if not isinstance(config, str):
        return False
    if config in _USUAL_CONFIGS or section_type in _USUAL_SECTIONS.get(
        config, frozenset()
    ):
        return True
    if config == "system" and section_type == "led":
        return True
    return isinstance(option, str) and option in _USUAL_OPTIONS.get(config, frozenset())


def pick_version(records: Any) -> Any | None:
    """Newest usable version with a readable configuration, else None."""
    usable = [r for r in records if r.usable and r.artifacts]
    # "uci" can be compared without opening an encrypted archive
    usable.sort(key=lambda r: ("uci" in r.artifacts, r.created_at))
    return usable[-1] if usable else None


__all__ = ["pick_version", "usual_difference"]
