"""Wi-Fi password: which sections change, and what makes it impossible (pure).

A network is one name (SSID) over all routers. Its password changes on every
access point of that name, on every router, and nowhere else: not in another
network, not in a mesh and not in a link between routers.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

BLOCK_NOT_FOUND: Final = "not_found"
BLOCK_LINK: Final = "link"
BLOCK_NO_PASSWORD: Final = "no_password"
BLOCK_SPECIAL: Final = "special_security"

# With one of these the password of the section is not the only one.
_EXTRA_SECRETS: Final = ("sae_password", "wpa_psk_file", "sae_password_file", "ppsk")


@dataclass(frozen=True, slots=True)
class Plan:
    """Router -> its sections of the network. ``block``: not possible, why."""

    sections: Mapping[str, tuple[str, ...]]
    block: str | None = None
    block_entry: str | None = None
    # Other networks with the same password: they keep it.
    same_elsewhere: tuple[str, ...] = ()


def is_on(value: Any) -> bool:
    """A uci switch that is on."""
    return str(value).strip().lower() in {"1", "yes", "on", "true", "enabled"}


def _ifaces(config: Mapping[str, Any]) -> Iterable[tuple[str, Mapping[str, Any]]]:
    for name, section in config.items():
        if isinstance(section, Mapping) and section.get(".type") == "wifi-iface":
            yield name, section


def _is_link(section: Mapping[str, Any]) -> bool:
    mode = str(section.get("mode") or "ap").lower()
    return mode != "ap" or is_on(section.get("wds"))


def _own_passwords_per_device(config: Mapping[str, Any]) -> bool:
    """``wifi-station`` sections: a password for one device each."""
    return any(
        isinstance(s, Mapping) and s.get(".type") == "wifi-station"
        for s in config.values()
    )


def _block_of(section: Mapping[str, Any]) -> str | None:
    raw = section.get("encryption")
    kind = raw.split("+")[0].strip().lower() if isinstance(raw, str) else ""
    if kind in ("", "none", "owe"):
        return BLOCK_NO_PASSWORD
    if not kind.startswith(("psk", "sae")):  # WEP, WPA-Enterprise
        return BLOCK_SPECIAL
    if any(section.get(option) for option in _EXTRA_SECRETS):
        return BLOCK_SPECIAL
    key = section.get("key")
    return None if isinstance(key, str) and key else BLOCK_SPECIAL


@dataclass(frozen=True, slots=True)
class Key:
    """The password of one access point. It stays out of ``repr``."""

    entry_id: str
    value: str = field(repr=False)
    active: bool


def keys_of(configs: Mapping[str, Mapping[str, Any]], ssid: str) -> list[Key]:
    """Every password in use for the network, one per access point.

    Raises:
        ValueError: there is none to show; the text is a ``BLOCK_*`` code.
    """
    found: list[Key] = []
    block = BLOCK_NOT_FOUND
    for entry_id, config in configs.items():
        for _name, section in _ifaces(config):
            if section.get("ssid") != ssid or _is_link(section):
                continue
            reason = _block_of(section)
            if reason is None and _own_passwords_per_device(config):
                reason = BLOCK_SPECIAL
            if reason is not None:
                block = reason
                continue
            radio = config.get(str(section.get("device")))
            off = is_on(section.get("disabled")) or (
                isinstance(radio, Mapping) and is_on(radio.get("disabled"))
            )
            found.append(Key(entry_id, section["key"], not off))
    if not found:
        raise ValueError(block)
    return found


def plan_change(configs: Mapping[str, Mapping[str, Any]], ssid: str) -> Plan:
    """The sections to change, from the wireless config of every router.

    A link between routers that uses this very network (a repeater joined to
    it, or WDS) stops the whole change: its other end would lose the
    connection while the routers disagree.
    """
    found: dict[str, tuple[str, ...]] = {}
    keys: set[str] = set()
    for entry_id, config in configs.items():
        names: list[str] = []
        for name, section in _ifaces(config):
            if section.get("ssid") != ssid:
                continue
            if _is_link(section):
                return Plan({}, BLOCK_LINK, entry_id)
            block = _block_of(section)
            if block is None and _own_passwords_per_device(config):
                block = BLOCK_SPECIAL
            if block is not None:
                return Plan({}, block, entry_id)
            names.append(name)
            keys.add(section["key"])
        if names:
            found[entry_id] = tuple(names)
    if not found:
        return Plan({}, BLOCK_NOT_FOUND)
    same = {
        str(section["ssid"])
        for config in configs.values()
        for _name, section in _ifaces(config)
        if section.get("ssid")
        and section.get("ssid") != ssid
        and not _is_link(section)
        and section.get("key") in keys
    }
    return Plan(found, same_elsewhere=tuple(sorted(same)))
