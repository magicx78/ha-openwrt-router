"""„Mein Internet geht nicht“: one button, one sentence (docs/internet-help.md).

``POST /api/openwrt_topology/internet_help`` checks the device that asks, the
Wi-Fi, the routers and the internet, and names one cause. The body may carry
``{"device_online": true|false}``: whether the browser itself just reached the
internet. Everybody who may see the panel may ask.

First half: the rules (pure). Nothing is claimed without evidence: Home
Assistant without internet is not "the internet is gone" as long as the
router itself still gets an answer, and what could not be checked is
``unknown``. Second half: collecting the facts. Only while somebody asks, at
most once per :data:`CACHE_S`; reads only, nothing on a router is changed.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from aiohttp import web
from homeassistant.config_entries import SOURCE_IGNORE, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers.network import is_cloud_connection

from .api import (
    async_help_dns,
    async_help_internet,
    async_help_reaches,
    async_help_router_internet,
)
from .const import (
    CLIENT_KEY_IP,
    CLIENT_KEY_MAC,
    CLIENT_KEY_SIGNAL,
    CLIENT_KEY_SSID,
    CONF_HOST,
    CONF_PORT,
    DEFAULT_PORT,
    DOMAIN,
    NON_AP_RADIO_MODES,
    RADIO_KEY_ENABLED,
    RADIO_KEY_SSID,
    is_switch_entry,
)
from .firmware_engine import updating_routers
from .internet_log_engine import async_get_internet_log
from .pause_engine import async_get_pause_controller
from .pause_model import PauseState
from .topology_mesh import gateway_keys
from .topology_panel import KEY_HASS, _IntelView
from .wifi_clients import mode_of

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_topology/internet_help"
CACHE_S: Final = 5.0
WAN_TIMEOUT_S: Final = 12.0
RECENT_S: Final = 2 * 3600.0
# Same limits as the panel: "schwach" and "reagiert langsam".
WEAK_DBM: Final = -75
SLOW_MS: Final = 100.0

# state of one step
OK: Final = "ok"
WARN: Final = "warn"
BAD: Final = "bad"
UNKNOWN: Final = "unknown"

# where the asking device is
WIFI: Final = "wifi"
HOME: Final = "home"  # known at home, but not on a Wi-Fi of these routers
OUTSIDE: Final = "outside"


# --- rules (pure) -------------------------------------------------------------


@dataclass(frozen=True)
class RouterFact:
    """One router; ``main`` has the internet line."""

    name: str
    main: bool
    reachable: bool


@dataclass(frozen=True)
class House:
    """What is true for everybody at home."""

    routers: tuple[RouterFact, ...] = ()
    # Is a Wi-Fi network switched on? None: no router with Wi-Fi, or not known.
    wifi_on: bool | None = None
    # The main router's own connection to the provider.
    line_up: bool | None = None
    ha_ms: float | None = None
    # Did this test ever work here? Otherwise its silence proves nothing.
    ha_test_works: bool = True
    router_online: bool | None = None
    dns_ok: bool | None = None
    outage: Mapping[str, Any] | None = None
    # Routers that install new firmware right now: silent on purpose.
    updating: tuple[str, ...] = ()

    @property
    def internet(self) -> bool | None:
        """Is there internet at home?"""
        if self.ha_ms is not None or self.router_online:
            return True
        if self.router_online is False or self.line_up is False or self.ha_test_works:
            return False
        return None


@dataclass(frozen=True)
class Device:
    """The device whose browser asks."""

    place: str = UNKNOWN
    router: str | None = None
    signal: int | None = None
    paused: bool = False
    online: bool | None = None
    # Only an answer from before a failed poll knows this device: where it was
    # and how it received then. Never a cause of today's trouble.
    stale: bool = False
    last_signal: int | None = None

    @property
    def weak(self) -> bool:
        """Poor reception."""
        return self.signal is not None and self.signal < WEAK_DBM


# Causes that name routers which do not answer.
_SILENT_ROUTER: Final = ("main_down", "all_routers_down", "router_down", "main_silent")
# Causes whose advice is to restart the modem and then the main router.
_RESTART_ADVICE: Final = ("line_down", "provider", "no_answer", "unclear")


def _names(routers: Iterable[RouterFact]) -> list[str]:
    return [router.name for router in routers]


def _without_internet(house: House) -> tuple[str, list[str]]:
    """Why nobody at home has internet."""
    down = [r for r in house.routers if not r.reachable]
    mains = [r for r in house.routers if r.main]
    if len(down) == len(house.routers) > 1:
        return "all_routers_down", _names(down)
    if mains and all(not r.reachable for r in mains):
        return "main_down", _names(mains)
    if len(down) == len(house.routers):
        return "main_down", _names(down)
    if house.line_up is False:
        return "line_down", []
    if house.internet is None:
        return "unclear", []
    return ("provider" if house.line_up else "no_answer"), []


def _with_internet(house: House, device: Device) -> tuple[str, list[str]]:
    """The internet is there: what else can it be?"""
    down = [r for r in house.routers if not r.reachable]
    if device.paused:
        return "paused", []
    if device.place == OUTSIDE:
        return "outside", []
    # A device that gets through has names and Wi-Fi.
    if device.online is not True:
        if house.dns_ok is False:
            return "dns", []
        if house.wifi_on is False:
            return "wifi_off", []
    access_points = [r for r in down if not r.main]
    if access_points:
        return "router_down", _names(access_points)
    if device.weak:
        return "weak", [device.router] if device.router else []
    if device.online is False:
        return "device", []
    if house.ha_ms is None and house.ha_test_works:
        return "ha_offline", []
    if down:
        return "main_silent", _names(down)
    if house.ha_ms is not None and house.ha_ms > SLOW_MS:
        return "slow", []
    return "ok", []


def _device_step(device: Device) -> dict[str, Any]:
    state = UNKNOWN
    if device.paused or device.online is False:
        state = BAD
    elif device.weak or device.place == OUTSIDE:
        state = WARN
    elif (device.place != UNKNOWN and not device.stale) or device.online:
        state = OK
    return {
        "id": "device",
        "state": state,
        "place": device.place,
        "router": device.router,
        "weak": device.weak,
        "paused": device.paused,
        "online": device.online,
        "stale": device.stale,
        "last_signal": device.last_signal,
    }


def _router_step(house: House) -> dict[str, Any]:
    down = [r for r in house.routers if not r.reachable]
    if not down:
        state = OK
    elif any(r.main for r in down) or len(down) == len(house.routers):
        state = BAD
    else:
        state = WARN
    return {
        "id": "router",
        "state": state,
        "down": _names(down),
        "total": len(house.routers),
    }


def _internet_step(house: House, code: str) -> dict[str, Any]:
    state = {True: OK, False: BAD, None: UNKNOWN}[house.internet]
    if house.internet:
        value = "ok"
        if house.dns_ok is False:
            state, value = WARN, "no_names"
        elif house.ha_ms is None:
            value = "router_only" if house.ha_test_works else "ok"
        elif house.ha_ms > SLOW_MS:
            state, value = WARN, "slow"
    elif code in ("main_down", "all_routers_down", "update_running"):
        # Behind a silent router nobody can look.
        state, value = UNKNOWN, "hidden"
    else:
        value = code
    return {"id": "internet", "state": state, "value": value}


def conclude(house: House, device: Device) -> dict[str, Any]:
    """The answer: one cause, and what every step found."""
    if not house.routers:
        code, names = "no_router", []
    elif house.internet:
        code, names = _with_internet(house, device)
    else:
        code, names = _without_internet(house)
    if code in _SILENT_ROUTER:
        # A router that installs firmware must not lose power: that comes
        # before any advice to restart it.
        busy = [name for name in names if name in house.updating]
        if busy:
            code, names = "update_running", busy
    elif code in _RESTART_ADVICE:
        # These causes advise to restart the main router. One that still
        # answers while it writes its firmware must not lose power either.
        busy = [r.name for r in house.routers if r.main and r.name in house.updating]
        if busy:
            code, names = "update_running", busy
    wifi = {True: OK, False: WARN, None: UNKNOWN}[house.wifi_on]
    return {
        "cause": code,
        "names": names,
        "steps": [
            _device_step(device),
            {"id": "wifi", "state": BAD if code == "wifi_off" else wifi},
            _router_step(house),
            _internet_step(house, code),
        ]
        if house.routers
        else [],
        "outage": house.outage,
    }


def wifi_state(data: Any) -> bool | None:
    """Is a Wi-Fi network of this router on? None: it has none."""
    networks = [
        radio
        for radio in getattr(data, "wifi_radios", None) or ()
        if isinstance(radio, dict)
        and radio.get(RADIO_KEY_SSID)
        and mode_of(radio, getattr(data, "ap_interfaces", None))
        not in NON_AP_RADIO_MODES
    ]
    if not networks:
        return None
    return any(radio.get(RADIO_KEY_ENABLED) is not False for radio in networks)


def line_state(wan: Any) -> bool | None:
    """The WAN of a fresh answer; "not connected" only when a WAN was found."""
    if not isinstance(wan, Mapping):
        return None
    if wan.get("connected") is True:
        return True
    return False if wan.get("wan_found") is True else None


# --- collecting -----------------------------------------------------------------


@dataclass
class _Router:
    entry: Any
    coordinator: Any = None
    data: Any = None
    main: bool = False

    @property
    def host(self) -> str:
        return str(self.entry.data.get(CONF_HOST, ""))

    @property
    def current(self) -> bool:
        """Is ``data`` from the last poll? A failed one keeps the old answer."""
        return self.data is not None and (
            getattr(self.coordinator, "last_update_success", False) is True
        )


def _routers(hass: HomeAssistant) -> list[_Router]:
    """Every router that is set up, also one that does not load just now."""
    found = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        if (
            is_switch_entry(entry)
            or entry.disabled_by is not None
            or entry.source == SOURCE_IGNORE
        ):
            continue
        router = _Router(entry)
        if entry.state is ConfigEntryState.LOADED:
            runtime = getattr(entry, "runtime_data", None)
            router.coordinator = getattr(runtime, "coordinator", None)
            router.data = getattr(router.coordinator, "data", None)
        found.append(router)
    mains = gateway_keys(
        (r.entry.entry_id, r.host, r.data) for r in found if r.data is not None
    )
    # A router without data has no node in the topology; the log knows it by entry.
    log = async_get_internet_log(hass)
    known = log.log.gateways if log else {}
    for router in found:
        rid = router.entry.entry_id
        router.main = rid in (known if router.data is None else mains)
    return found


async def _line(router: _Router) -> bool | None:
    try:
        async with asyncio.timeout(WAN_TIMEOUT_S):
            return line_state(await router.coordinator.api.get_wan_status())
    except Exception as err:  # noqa: BLE001 - "not known" is an answer here
        _LOGGER.debug("WAN status not read (%s)", type(err).__name__)
        return None


def _any(values: Iterable[bool | None]) -> bool | None:
    """True if one is, False if all known ones are not, None: nothing known."""
    known = [value for value in values if value is not None]
    return any(known) if known else None


async def _router_online(mains: list[_Router]) -> bool | None:
    results = []
    for router in mains:
        try:
            async with asyncio.timeout(WAN_TIMEOUT_S):
                results.append(await async_help_router_internet(router.coordinator.api))
        except Exception as err:  # noqa: BLE001 - see _line
            _LOGGER.debug("Test from the router failed (%s)", type(err).__name__)
    return _any(results)


def _outage(hass: HomeAssistant, now: float) -> dict[str, Any] | None:
    """The outage of now, or the last one of the past two hours."""
    log = async_get_internet_log(hass)
    outages = log.report(now - RECENT_S, now)["outages"] if log else []
    if not outages:
        return None
    last = max(outages, key=lambda outage: outage["start"])
    return {key: last[key] for key in ("start", "end", "ongoing")}


async def _collect(hass: HomeAssistant) -> House:
    routers = _routers(hass)
    if not routers:
        return House()
    ha_ms, *answers = await asyncio.gather(
        async_help_internet(),
        *(
            async_help_reaches(r.host, r.entry.data.get(CONF_PORT, DEFAULT_PORT))
            for r in routers
        ),
    )
    up = [router for router, ms in zip(routers, answers, strict=True) if ms is not None]
    mains = [r for r in up if r.main and r.coordinator is not None]
    log = async_get_internet_log(hass)
    line: bool | None = None
    router_online: bool | None = None
    dns_ok: bool | None = None
    if ha_ms is None:
        line = _any(await asyncio.gather(*(_line(r) for r in mains)))
        if line is not False:
            router_online = await _router_online(mains)
    if ha_ms is not None or router_online:
        dns_ok = _any(await asyncio.gather(*(async_help_dns(r.host) for r in mains)))
    wifi = [
        wifi_state(r.data) if r.current and any(r is x for x in up) else None
        for r in routers
    ]
    wifi_on = _any(wifi)
    if wifi_on is False and (
        len(up) < len(routers) or not all(r.current for r in routers)
    ):
        wifi_on = None  # a router without a current answer may have one
    return House(
        routers=tuple(
            RouterFact(str(r.entry.title), r.main, any(r is x for x in up))
            for r in routers
        ),
        wifi_on=wifi_on,
        line_up=line,
        ha_ms=ha_ms,
        ha_test_works=log is None or log.log.ever_ok,
        router_online=router_online,
        dns_ok=dns_ok,
        outage=_outage(hass, time.time()),
        updating=tuple(
            str(r.entry.title)
            for r in routers
            if r.entry.entry_id in updating_routers(hass)
        ),
    )


@dataclass
class _Cache:
    """Several people pressing the button cost one round."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    at: float | None = None
    house: House = field(default_factory=House)


_CACHE_KEY: Final = f"{DOMAIN}_internet_help"


async def async_house(hass: HomeAssistant) -> House:
    """The facts for everybody at home, measured now."""
    cache: _Cache = hass.data.setdefault(_CACHE_KEY, _Cache())
    async with cache.lock:
        if cache.at is None or time.monotonic() - cache.at >= CACHE_S:
            cache.house = await _collect(hass)
            cache.at = time.monotonic()
        return cache.house


def _paused(hass: HomeAssistant, routers: list[_Router], mac: str) -> bool:
    for router in routers:
        controller = async_get_pause_controller(hass, router.entry.entry_id)
        for device in controller.devices.values() if controller else ():
            if mac.upper() in {m.upper() for m in device.macs}:
                return controller.state(device.device_id) is PauseState.PAUSED
    return False


def find_device(hass: HomeAssistant, remote: str | None, online: bool | None) -> Device:
    """Where is the device with this address? From the last polls."""
    if is_cloud_connection(hass):
        return Device(place=OUTSIDE, online=online)
    try:
        address = ipaddress.ip_address((remote or "").split("%")[0])
    except ValueError:
        return Device(online=online)
    address = getattr(address, "ipv4_mapped", None) or address
    routers = _routers(hass)
    own = str(address)
    mac: str | None = None
    current = False
    wifi: tuple[_Router, Mapping[str, Any]] | None = None
    # Routers with a current answer first: an address can have a new owner.
    for router in sorted(routers, key=lambda r: not r.current):
        known = mac is not None
        if (getattr(router.data, "wan_status", None) or {}).get("ipv4") == own:
            # Home, but through the router's public address: which device is unknown.
            return Device(online=online)
        for client in getattr(router.data, "clients", None) or ():
            if client.get(CLIENT_KEY_IP) != own:
                continue
            mac = mac or client.get(CLIENT_KEY_MAC)
            other = str(client.get(CLIENT_KEY_MAC)).upper() != str(mac).upper()
            if known and other and not router.current:
                continue
            if client.get(CLIENT_KEY_SSID) and (router.current or wifi is None):
                wifi = router, client
        for table_mac, ip in (getattr(router.data, "arp_table", None) or {}).items():
            if ip == own:
                mac = mac or table_mac
        for lease_mac, lease in (
            getattr(router.data, "dhcp_leases", None) or {}
        ).items():
            if lease.get("ip") == own:
                mac = mac or lease_mac
        if mac is not None and not known:
            current = router.current
    if mac is None:
        # IPv6 addresses at home are public too, so only IPv4 tells.
        outside = address.version == 4 and address.is_global
        return Device(place=OUTSIDE if outside else UNKNOWN, online=online)
    paused = _paused(hass, routers, mac)
    if wifi is None:
        return Device(place=HOME, paused=paused, online=online, stale=not current)
    router, client = wifi
    signal = client.get(CLIENT_KEY_SIGNAL)
    measured = isinstance(signal, int) and not isinstance(signal, bool) and signal < 0
    value = signal if measured else None
    return Device(
        place=WIFI,
        router=str(router.entry.title),
        signal=value if router.current else None,
        paused=paused,
        online=online,
        stale=not router.current,
        last_signal=None if router.current else value,
    )


class OpenWrtInternetHelpView(_IntelView):
    """Check device, Wi-Fi, routers and internet now, and name one cause."""

    url = URL
    name = "api:openwrt_topology:internet_help"

    async def post(self, request: web.Request) -> web.Response:
        """Run the check (reads only, so every reader of the panel may)."""
        if (blocked := self._check(request)) is not None:
            return blocked
        try:
            body = await request.json() if request.can_read_body else {}
        except ValueError:
            body = None
        online = body.get("device_online") if isinstance(body, dict) else 0
        if online is not None and not isinstance(online, bool):
            return self.json_message(
                "device_online: true, false or null expected", status_code=400
            )
        hass: HomeAssistant = request.app[KEY_HASS]
        device = find_device(hass, request.remote, online)
        return self.json(
            conclude(await async_house(hass), device),
            headers={"Cache-Control": "no-store"},
        )
