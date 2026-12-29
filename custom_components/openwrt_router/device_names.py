"""Names for devices whose router names none (docs/device-records.md).

Last resort of ``topology_mesh._apply_ha_names``, the one name source of the
panel, and of the places that build their own rows (``names_by_ip``): Client
Stability, router choice, Security Center and the router and switch ports.
Only a device without any name so far gets one here, best first:

* the host name the router gave earlier (Client Stability remembers it; a
  router drops it with the DHCP lease),
* the name a cast device tells the home network itself ("Wohnzimmer"), read
  from what Home Assistant's zeroconf already holds in memory,
* "Home Assistant" for the address of this very installation.

Nothing is sent to the network or a router.
"""

from __future__ import annotations

import ipaddress
import logging
from collections.abc import Iterable, Iterator
from typing import Any, Final

from homeassistant.core import HomeAssistant

from .client_engine import async_get_client_engine
from .device_records import mac_key
from .mac_utils import is_mac

_LOGGER = logging.getLogger(__name__)

NAME_MAX: Final = 64
_CAST: Final = "_googlecast._tcp.local."
# A speaker group is advertised with the address of one of its members.
_CAST_GROUP: Final = "google cast group"


def _clean(value: Any) -> str | None:
    """One printable line, or None for nothing, ``*`` (dnsmasq) and a MAC."""
    if not isinstance(value, str):
        return None
    text = " ".join("".join(c if c.isprintable() else " " for c in value).split())
    return None if text in ("", "*") or is_mac(text) else text[:NAME_MAX]


def _txt(data: Any) -> dict[str, str]:
    """The ``key=value`` strings of a DNS TXT record."""
    out: dict[str, str] = {}
    pos = 0
    while isinstance(data, bytes) and pos < len(data):
        end = pos + 1 + data[pos]
        key, sep, value = data[pos + 1 : end].partition(b"=")
        if sep:
            out[key.decode("utf-8", "replace").lower()] = value.decode(
                "utf-8", "replace"
            )
        pos = end
    return out


def _cast_names(cache: Any) -> dict[str, str]:
    """IP -> name of every cast device in the zeroconf cache."""

    def values(name: str, field: str) -> Iterator[Any]:
        for record in cache.entries_with_name(name):
            if (value := getattr(record, field, None)) is not None:
                yield value

    names: dict[str, str] = {}
    for service in set(values(_CAST, "alias")):
        facts: dict[str, str] = {}
        for text in values(service, "text"):
            facts.update(_txt(text))
        name = _clean(facts.get("fn"))
        if name is None or facts.get("md", "").lower() == _CAST_GROUP:
            continue
        for server in values(service, "server"):
            for address in values(server, "address"):
                names[str(ipaddress.ip_address(address))] = name
    return names


def names_by_ip(hass: HomeAssistant) -> dict[str, str]:
    """IP -> name of cast devices and of Home Assistant; empty on an error.

    For callers that name several devices: read it once, not per device.
    """
    if not isinstance(getattr(hass, "data", None), dict):
        return {}
    try:
        return _names_by_ip(hass)
    except Exception as err:  # noqa: BLE001 - a name is a nicety, logged by type
        _LOGGER.debug("Further device names unavailable (%s)", type(err).__name__)
        return {}


def _names_by_ip(hass: HomeAssistant) -> dict[str, str]:
    names: dict[str, str] = {}
    # The shared instance, only when Home Assistant already runs one.
    if (zeroconf := getattr(hass.data.get("zeroconf"), "zeroconf", None)) is not None:
        names.update(_cast_names(zeroconf.cache))
    local = getattr(getattr(hass.config, "api", None), "local_ip", None)
    if isinstance(local, str) and local:
        names[local] = "Home Assistant"
    return names


def fill_missing_names(hass: HomeAssistant, devices: Iterable[dict[str, Any]]) -> None:
    """Name the devices nobody named so far; an error leaves them as they are."""
    unnamed = [
        attrs
        for attrs in devices
        if not attrs.get("ha_name") and _clean(attrs.get("hostname")) is None
    ]
    if not unnamed or not isinstance(getattr(hass, "data", None), dict):
        return
    try:
        stability = async_get_client_engine(hass)
        by_ip: dict[str, str] | None = None
        for attrs in unnamed:
            key = mac_key(attrs.get("mac"))
            if key is None:
                continue
            live = None if stability is None else stability.history.live(key)
            if live is not None and (name := _clean(live.hostname)):
                attrs["hostname"] = name
                continue
            if by_ip is None:
                by_ip = _names_by_ip(hass)
            ip = attrs.get("ip") or getattr(live, "ip", None)
            if ip and (name := by_ip.get(ip)):
                attrs["ha_name"], attrs["ha_name_source"] = name, "device"
    except Exception as err:  # noqa: BLE001 - a name is a nicety, logged by type
        _LOGGER.debug("Further device names unavailable (%s)", type(err).__name__)
