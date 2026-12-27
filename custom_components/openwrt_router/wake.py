"""Wake a device (Wake-on-LAN), sent by Home Assistant.

ONLY place that sends the wake signal: one UDP broadcast per network, never a
call to a router. Nothing answers it, so "sent" does not mean "awake".
"""

from __future__ import annotations

import logging
import socket
from collections.abc import Iterable
from ipaddress import AddressValueError, IPv4Address, IPv4Interface
from typing import Any, Final

from homeassistant.components import network
from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

PORT: Final = 9
EVERYWHERE: Final = IPv4Address("255.255.255.255")


def magic_packet(mac: str) -> bytes:
    """Six times ff, then the address 16 times. ``mac`` is a ``mac_key``."""
    return b"\xff" * 6 + bytes.fromhex(mac.replace(":", "")) * 16


def targets(
    adapters: Iterable[Any], ip: str | None
) -> tuple[list[IPv4Address], bool | None]:
    """Where to send, and whether the device is in a network of Home Assistant.

    The networks enabled in Home Assistant, and the network of the device even
    if it is not enabled there. ``None``: its address is not known.
    """
    try:
        device = IPv4Address(ip) if ip else None
    except AddressValueError:
        device = None
    found = {EVERYWHERE}
    near = False
    for adapter in adapters:
        for address in adapter["ipv4"]:
            net = IPv4Interface(
                f"{address['address']}/{address['network_prefix']}"
            ).network
            if net.is_loopback or net.prefixlen > 30:
                continue
            here = device is not None and device in net
            near = near or here
            if here or adapter["enabled"]:
                found.add(net.broadcast_address)
    return sorted(found), near if device is not None else None


def send(packet: bytes, addresses: Iterable[IPv4Address]) -> int:
    """Send to every address; how many took it. Blocking."""
    sent = 0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for address in addresses:
            try:
                sock.sendto(packet, (str(address), PORT))
                sent += 1
            except OSError as err:
                _LOGGER.debug("Wake signal not sent: %s", type(err).__name__)
    return sent


async def async_wake(
    hass: HomeAssistant, mac: str, ip: str | None
) -> tuple[bool, bool | None]:
    """Send the wake signal: (was it sent, is the device in our network)."""
    addresses, near = targets(await network.async_get_adapters(hass), ip)
    sent = await hass.async_add_executor_job(send, magic_packet(mac), addresses)
    return sent > 0, near
