"""Does the DDNS name point at this home? (docs/remote-access.md)

Every half hour the address the router found for the name is compared with
the address of the line. That one is known when the router itself has a public
address. Behind another router (a provider's box) public_ip.py is asked, but
only while Home Assistant is in a network of this router: a router at another
place has another address. Three differences in a row, about an hour, are a
problem: until then the provider and the name servers may need the time.

Only IPv4, option ``ddns_address_check``, no router call.
"""

from __future__ import annotations

import ipaddress
import logging
import time
from collections.abc import Callable, Mapping
from datetime import timedelta
from typing import Any, Final

from homeassistant.components import network
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_call_later, async_track_time_interval

from .const import DEFAULT_DDNS_ADDRESS_CHECK, DOMAIN, OPTION_DDNS_ADDRESS_CHECK
from .public_ip import async_public_ipv4
from .remote_model import (
    PRIVATE_ADDRESS,
    RUNNING,
    WRONG_ADDRESS,
    ddns_entries,
    ddns_entry_state,
)

_LOGGER = logging.getLogger(__name__)

CHECK_EVERY: Final = timedelta(minutes=30)
FIRST_CHECK_S: Final = 180
FAILS_FOR_PROBLEM: Final = 3
# Three checks missed: the address may be another one by now.
PUBLIC_KEEP_S: Final = 3 * CHECK_EVERY.total_seconds()
# ip_source values of ddns-scripts that read the router's own interface
_OWN_SOURCES: Final = frozenset({"network", "interface"})
_DATA_KEY: Final = f"{DOMAIN}_ddns_address"

SAME: Final = "same"
UNKNOWN: Final = "unknown"


# --- rules (pure) -------------------------------------------------------------


def _ipv4(value: Any) -> ipaddress.IPv4Address | None:
    try:
        return ipaddress.IPv4Address(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _rows(data: Any) -> list[tuple[ipaddress.IPv4Address, Any]]:
    """Addresses of the router's running interfaces; a VPN is not the line."""
    return [
        (address, row.get("prefix_len"))
        for row in getattr(data, "network_interfaces", None) or []
        if isinstance(row, Mapping)
        and row.get("status") == "up"
        and row.get("proto") != "wireguard"
        and (address := _ipv4(row.get("ipv4_addr"))) is not None
    ]


def own_public(data: Any) -> set[str]:
    """Public addresses the router itself has."""
    return {str(address) for address, _ in _rows(data) if address.is_global}


def in_router_network(data: Any, address: Any) -> bool:
    """Whether an address is in a network of the router."""
    wanted = _ipv4(address)
    if wanted is None or wanted.is_loopback:
        return False
    return any(
        isinstance(prefix, int)
        and 8 <= prefix <= 32
        and not own.is_loopback
        and wanted in ipaddress.IPv4Network((own, prefix), strict=False)
        for own, prefix in _rows(data)
    )


def judge(entry: Mapping[str, Any], actual: set[str], own: bool) -> str:
    """SAME, UNKNOWN or the reason of a problem.

    ``own``: the router itself has a public address.
    """
    registered = _ipv4(entry.get("ip"))
    if registered is None:
        return UNKNOWN
    if not registered.is_global:
        # A name the router's own DNS answers with a home address may be fine
        # from outside; an entry that reports such an address is not.
        reports_own = entry.get("ip_source") in _OWN_SOURCES
        return PRIVATE_ADDRESS if reports_own and not own else UNKNOWN
    if not actual:
        return UNKNOWN
    return SAME if str(registered) in actual else WRONG_ADDRESS


# --- Home Assistant side --------------------------------------------------------


def address_check_enabled(options: Any) -> bool:
    """On unless an administrator switched it off."""
    value = (options or {}).get(OPTION_DDNS_ADDRESS_CHECK, DEFAULT_DDNS_ADDRESS_CHECK)
    return value is not False


class AddressWatch:
    """What the checks of one router found."""

    def __init__(self, hass: HomeAssistant, entry: Any) -> None:
        """No request yet."""
        self.hass = hass
        self._entry = entry
        # section -> (address of the name at that check, verdict, how often)
        self._found: dict[str, tuple[Any, str, int]] = {}
        self._listeners: list[Callable[[], None]] = []
        self._public: tuple[str, float] | None = None

    def public_address(self) -> dict[str, Any] | None:
        """Address of the line found by the last checks, with its time.

        Only for showing; nothing is asked here.
        """
        if self._public is None or not address_check_enabled(self._entry.options):
            return None
        address, at = self._public
        if time.time() - at > PUBLIC_KEEP_S:
            return None
        return {"ip": address, "checked_at": round(at)}

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener`` after every check."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def verdict(self, entry: Mapping[str, Any]) -> str:
        """Last verdict on one entry; a new address of the name starts anew."""
        address, found, _ = self._found.get(
            str(entry.get("section")), (None, UNKNOWN, 0)
        )
        return found if address == entry.get("ip") else UNKNOWN

    def reasons(self, data: Any) -> dict[str, str]:
        """Section -> reason, for the entries that count as a problem."""
        if not address_check_enabled(self._entry.options):
            return {}
        found = {}
        for entry in ddns_entries(data):
            verdict = self.verdict(entry)
            section = str(entry.get("section"))
            if (
                verdict in (WRONG_ADDRESS, PRIVATE_ADDRESS)
                and self._found[section][2] >= FAILS_FOR_PROBLEM
            ):
                found[section] = verdict
        return found

    async def async_check(self, *_: Any) -> None:
        """One comparison; never raises."""
        try:
            await self._check()
        except Exception as err:  # noqa: BLE001 - tried again at the next turn
            _LOGGER.debug("DDNS address not checked (%s)", type(err).__name__)
        for listener in tuple(self._listeners):
            listener()

    async def _check(self) -> None:
        coordinator = self._entry.runtime_data.coordinator
        data = coordinator.data
        if not address_check_enabled(self._entry.options):
            self._found.clear()
            return
        if coordinator.last_update_success is not True:
            return
        now = time.time()
        entries = [
            e
            for e in ddns_entries(data)
            # stopped or not working for another reason: that one is told
            if ddns_entry_state(e, data, now).state == RUNNING
        ]
        own = own_public(data)
        actual = set(own)
        to_compare = any(judge(e, {""}, False) == WRONG_ADDRESS for e in entries)
        if not own and to_compare and await self._at_home(data):
            public = await async_public_ipv4(self.hass)
            if public is None:
                return  # the service did not answer: keep what is known
            actual = {public}
            self._public = (public, time.time())
        before, self._found = self._found, {}
        for entry in entries:
            section = str(entry.get("section"))
            verdict = judge(entry, actual, bool(own))
            count = 1
            if (old := before.get(section)) and old[1] == verdict:
                count = old[2] + 1
            self._found[section] = (entry.get("ip"), verdict, count)

    async def _at_home(self, data: Any) -> bool:
        """Whether Home Assistant uses the same line as this router."""
        host = self._entry.data.get("host")
        source = await network.async_get_source_ip(self.hass, host)
        return in_router_network(data, source)


def address_watch(hass: HomeAssistant, entry_id: str) -> AddressWatch | None:
    """The running checks of a router."""
    return hass.data.get(_DATA_KEY, {}).get(entry_id)


def address_reasons(hass: HomeAssistant, entry_id: str, data: Any) -> dict[str, str]:
    """Section -> reason of the names that point elsewhere."""
    watch = address_watch(hass, entry_id)
    return {} if watch is None else watch.reasons(data)


@callback
def async_setup_address_watch(hass: HomeAssistant, entry: Any) -> AddressWatch:
    """Start the checks; the first one some minutes later."""
    if (running := address_watch(hass, entry.entry_id)) is not None:
        return running
    watch = AddressWatch(hass, entry)
    hass.data.setdefault(_DATA_KEY, {})[entry.entry_id] = watch

    @callback
    def _gone() -> None:
        hass.data.get(_DATA_KEY, {}).pop(entry.entry_id, None)

    entry.async_on_unload(_gone)
    entry.async_on_unload(async_call_later(hass, FIRST_CHECK_S, watch.async_check))
    entry.async_on_unload(
        async_track_time_interval(hass, watch.async_check, CHECK_EVERY)
    )
    return watch
