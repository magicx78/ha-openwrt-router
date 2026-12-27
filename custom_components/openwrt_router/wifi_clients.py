"""Which clients hang on which Wi-Fi network, from the poll data only.

Pure logic, shared by the Wi-Fi switches and the LLM connector, so both
name the same number of devices before a network is switched off. Also the
running state of a service, for the same reason.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .const import (
    CLIENT_KEY_RADIO,
    CLIENT_KEY_SSID,
    NON_AP_RADIO_MODES,
    RADIO_KEY_BAND,
    RADIO_KEY_CHANNEL,
    RADIO_KEY_ENABLED,
    RADIO_KEY_IFNAME,
    RADIO_KEY_IFNAME_IS_SECTION,
    RADIO_KEY_MODE,
    RADIO_KEY_SSID,
    RADIO_KEY_UCI_CHANNEL,
    RADIO_KEY_UCI_SECTION,
)

# Services of DEFAULT_SERVICES that run no daemon.
_SERVICES_WITHOUT_DAEMON = frozenset({"firewall"})


def mode_of(radio: dict[str, Any], ap_interfaces: Any) -> str:
    """Lower-cased mode of a radio, else of its AP interface (same section).

    The SSH fallback's radios carry no mode; its AP list (built from the
    same ``uci show wireless``) does. Unknown stays "".
    """
    mode = str(radio.get(RADIO_KEY_MODE) or "").strip().lower()
    section = radio.get(RADIO_KEY_UCI_SECTION)
    if mode or not section or not isinstance(ap_interfaces, list):
        return mode
    for iface in ap_interfaces:
        if isinstance(iface, dict) and iface.get(RADIO_KEY_UCI_SECTION) == section:
            return str(iface.get(RADIO_KEY_MODE) or "").strip().lower()
    return ""


def kernel_ifname(radio: Mapping[str, Any]) -> str:
    """The kernel interface the radio itself names, "" if it names none."""
    if radio.get(RADIO_KEY_IFNAME_IS_SECTION):
        return ""
    return str(radio.get(RADIO_KEY_IFNAME) or "")


def clients_of_radio(data: Any, radio: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The polled clients of this interface, None if they cannot be told.

    Clients carry the kernel interface they are associated with
    (``radio``, from hostapd). Matching:

    1. The radio knows its kernel interface (network.wireless, iwinfo
       paths): exactly the clients on that interface.
    2. Otherwise (UCI path, ifname empty or a section name): SSID, and
       the band of the client's interface from ``ap_interfaces`` must
       not differ from this radio's band. Without per-device iwinfo
       data (UCI fallback, e.g. Cudy) that band is unknown and the
       SSID alone decides, as before 1.58.2.
    3. Another AP interface of this router has the same SSID on the same
       band and neither has a kernel interface: the fixed channels of the
       config name the interfaces when they are exactly the channels in
       use (:func:`_ifname_by_channel`), else None (no list) instead of a
       wrong one.
    """
    ssid = radio.get(RADIO_KEY_SSID, "")
    if not data or not ssid or radio.get(RADIO_KEY_ENABLED) is False:
        # A disabled interface serves nobody (its SSID twin may).
        return []
    band = radio.get(RADIO_KEY_BAND, "")
    known_band = band in ("2.4g", "5g", "6g")
    own_if = kernel_ifname(radio)
    band_of_if: dict[str, str] = {}
    ap_interfaces = getattr(data, "ap_interfaces", None)
    if not own_if:
        if _shares_ssid_and_band(radio, data, ssid, band):
            own_if = _ifname_by_channel(radio, data, ssid)
            if not own_if:
                return None
        elif isinstance(ap_interfaces, list):
            for iface in ap_interfaces:
                if not isinstance(iface, dict) or iface.get(
                    RADIO_KEY_IFNAME_IS_SECTION
                ):
                    continue
                name = iface.get(RADIO_KEY_IFNAME)
                if name:
                    band_of_if[str(name)] = str(iface.get(RADIO_KEY_BAND) or "")
    result = []
    for client in data.clients:
        if client.get(CLIENT_KEY_SSID) != ssid:
            continue
        client_if = str(client.get(CLIENT_KEY_RADIO) or "")
        if own_if:
            if client_if != own_if:
                continue
        elif known_band and band_of_if.get(client_if, band) not in (
            band,
            "",
            "unknown",
        ):
            continue
        result.append(client)
    return result


def _ifname_by_channel(radio: dict[str, Any], data: Any, ssid: str) -> str:
    """Kernel interface of ``radio`` by its fixed channel, "" if unsure.

    Every enabled AP interface of this SSID must have its own fixed
    channel, and these must be exactly the channels the kernel
    interfaces of the SSID use now: a radio on "auto", moved by DFS or
    not up yet makes the whole picture unsure.
    """
    ap_interfaces = getattr(data, "ap_interfaces", None)
    if not isinstance(ap_interfaces, list):
        return ""
    configured = [
        r.get(RADIO_KEY_UCI_CHANNEL)
        for r in data.wifi_radios
        if r.get(RADIO_KEY_SSID) == ssid
        and r.get(RADIO_KEY_ENABLED) is not False
        and mode_of(r, ap_interfaces) not in NON_AP_RADIO_MODES
    ]
    in_use = [
        (iface.get(RADIO_KEY_CHANNEL), iface.get(RADIO_KEY_IFNAME))
        for iface in ap_interfaces
        if isinstance(iface, dict)
        and iface.get(RADIO_KEY_SSID) == ssid
        and not iface.get(RADIO_KEY_IFNAME_IS_SECTION)
        and mode_of(iface, None) not in NON_AP_RADIO_MODES
    ]
    by_channel = dict(in_use)
    if (
        None in configured
        or len(set(configured)) != len(configured)
        or len(by_channel) != len(in_use)
        or set(by_channel) != set(configured)
    ):
        return ""
    return str(by_channel.get(radio.get(RADIO_KEY_UCI_CHANNEL)) or "")


def _shares_ssid_and_band(
    radio: dict[str, Any], data: Any, ssid: str, band: str
) -> bool:
    """True if another AP interface of this router has this SSID and band."""
    ap_interfaces = getattr(data, "ap_interfaces", None)
    section = radio.get(RADIO_KEY_UCI_SECTION)
    for other in data.wifi_radios:
        if other is radio or (section and other.get(RADIO_KEY_UCI_SECTION) == section):
            continue
        if other.get(RADIO_KEY_SSID) != ssid:
            continue
        if other.get(RADIO_KEY_ENABLED) is False:
            continue  # a disabled twin has no clients to confuse
        if mode_of(other, ap_interfaces) in NON_AP_RADIO_MODES:
            continue
        other_band = other.get(RADIO_KEY_BAND, "")
        if band in ("", "unknown") or other_band in ("", "unknown", band):
            return True
    return False


def service_running(data: Any, name: str, svc: Mapping[str, Any]) -> bool | None:
    """Whether the service is on, None if unknown.

    The firewall script loads its rules and ends, so procd never has a
    running instance; it lists the service (without instances) from its
    start until its stop. Without that list the state is unknown.
    """
    running = bool(svc.get("running", False))
    if running or name not in _SERVICES_WITHOUT_DAEMON:
        return running
    instances = getattr(data, "service_instances", None)
    return name in instances if isinstance(instances, dict) else None
