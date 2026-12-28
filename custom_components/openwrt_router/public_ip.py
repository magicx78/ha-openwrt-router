"""The address this home has in the internet (docs/remote-access.md).

The only place that asks for it: Home Assistant's own location service, the
one its first setup uses, over IPv4. The request says nothing about routers,
names or the user; of the answer only the address is used and nothing stored.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import socket
import time
from typing import Any, Final

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util.location import async_detect_location_info

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

KEEP_S: Final = 600.0
TIMEOUT_S: Final = 30
_KEY: Final = f"{DOMAIN}_public_ip"


class _Kept:
    """The last answer: several routers behind one line ask once."""

    def __init__(self) -> None:
        self.lock = asyncio.Lock()
        self.at: float | None = None
        self.address: str | None = None


async def async_public_ipv4(hass: HomeAssistant) -> str | None:
    """The public IPv4 address, None when it is not known."""
    kept: _Kept = hass.data.setdefault(_KEY, _Kept())
    async with kept.lock:
        now = time.monotonic()
        if kept.at is None or now - kept.at >= KEEP_S:
            kept.address = await _ask(hass)
            kept.at = time.monotonic()
        return kept.address


async def _ask(hass: HomeAssistant) -> str | None:
    info: Any = None
    try:
        session = async_get_clientsession(hass, family=socket.AF_INET)
        async with asyncio.timeout(TIMEOUT_S):
            info = await async_detect_location_info(session)
        address = ipaddress.ip_address(getattr(info, "ip", None) or "")
    except Exception as err:  # noqa: BLE001 - not known, asked again later
        _LOGGER.debug("Public address not known (%s)", type(err).__name__)
        return None
    return str(address) if address.version == 4 and address.is_global else None
