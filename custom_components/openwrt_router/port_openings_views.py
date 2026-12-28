"""Open ports of the internet router: reading on demand and the route.

``GET /api/openwrt_topology/port_openings`` (administrators only, also while
the panel is open to all: the list says where the home network can be reached).
Reads the internet router when somebody looks at it, never in a poll, and keeps
the answer in memory for ten minutes; ``?refresh=1`` reads again. Changes
nothing on a router and stores nothing. A running Security Center compares the
list with the last reading (it keeps keyed marks, no address). Rules:
``port_openings``.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Final

from aiohttp import web
from homeassistant.components.http import KEY_HASS
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback

from .api import OpenWrtResponseError
from .const import CONF_HOST, DOMAIN, is_switch_entry
from .oui import lookup_vendor
from .port_openings import analyse
from .remote_address import address_watch
from .security_center import async_get_security_center
from .topology_mesh import _GATEWAY_MEMORY, _apply_ha_names, _resolve_router_roles
from .topology_panel import _IntelView

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_topology/port_openings"
NO_STORE: Final = {"Cache-Control": "no-store"}
KEEP_S: Final = 600.0
KEEP_FAILED_S: Final = 60.0
# Two impatient clicks are one read.
REFRESH_MIN_S: Final = 5.0
READ_TIMEOUT_S: Final = 40
_FAILED: Final = frozenset({"unreadable", "unreachable"})
_CACHE_KEY: Final = f"{DOMAIN}_port_openings"
_LOCK_KEY: Final = f"{DOMAIN}_port_openings_lock"


def _loaded(hass: HomeAssistant) -> list[tuple[Any, Any]]:
    """(entry, coordinator) of every running router with data."""
    found = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        if is_switch_entry(entry) or entry.state is not ConfigEntryState.LOADED:
            continue
        coordinator = getattr(getattr(entry, "runtime_data", None), "coordinator", None)
        if getattr(coordinator, "data", None) is not None:
            found.append((entry, coordinator))
    return found


def _gateways(loaded: list[tuple[Any, Any]]) -> list[tuple[Any, Any]]:
    """The routers with the internet line, decided as in the topology."""
    fleet = [(e.entry_id, str(e.data.get(CONF_HOST, "")), c.data) for e, c in loaded]
    roles = _resolve_router_roles(fleet, _GATEWAY_MEMORY)
    return [item for item in loaded if roles.get(item[0].entry_id) == "gateway"]


@callback
def async_forget_openings(hass: HomeAssistant, entry_id: str) -> None:
    """The kept answer is out of date: a port forward was switched."""
    hass.data.get(_CACHE_KEY, {}).pop(entry_id, None)


async def _read(coordinator: Any) -> dict[str, Any]:
    """The report of one router; a failure is a state, never "nothing open"."""
    try:
        async with asyncio.timeout(READ_TIMEOUT_S):
            return analyse(await coordinator.api.async_read_port_openings())
    except OpenWrtResponseError:
        return {"state": "unreadable"}
    except Exception as err:  # noqa: BLE001 - the panel says "not reachable"
        _LOGGER.debug("Port openings not read (%s)", type(err).__name__)
        return {"state": "unreachable"}


def _devices(hass: HomeAssistant, loaded: list[tuple[Any, Any]]) -> dict[str, dict]:
    """IP address -> what the panel shows of the device behind it."""
    by_mac: dict[str, dict[str, Any]] = {}
    mac_of: dict[str, str] = {}

    def note(mac: Any, ip: Any, hostname: Any = None) -> None:
        if not isinstance(mac, str) or not mac:
            return
        attrs = by_mac.setdefault(mac.upper(), {"mac": mac.upper(), "hostname": None})
        attrs["hostname"] = attrs["hostname"] or hostname or None
        if isinstance(ip, str) and ip:
            attrs.setdefault("ip", ip)
            mac_of.setdefault(ip, mac.upper())

    for _entry, coordinator in loaded:
        data = coordinator.data
        for client in getattr(data, "clients", None) or ():
            note(client.get("mac"), client.get("ip"), client.get("hostname"))
        for mac, lease in (getattr(data, "dhcp_leases", None) or {}).items():
            note(mac, lease.get("ip"), lease.get("hostname"))
    for _entry, coordinator in loaded:
        for mac, ip in (getattr(coordinator.data, "arp_table", None) or {}).items():
            note(mac, ip)
    nodes = [{"type": "client", "attributes": attrs} for attrs in by_mac.values()]
    _apply_ha_names(hass, nodes, [entry for entry, _ in loaded])
    return {ip: by_mac[mac] for ip, mac in mac_of.items()}


def _internet_address(
    hass: HomeAssistant, entry_id: str, report: dict[str, Any], read_at: float
) -> dict[str, Any] | None:
    """The address of the line: the router's own, else from the DDNS check."""
    if own := report.get("public_ip"):
        return {"ip": own, "checked_at": round(read_at)}
    watch = address_watch(hass, entry_id)
    return None if watch is None else watch.public_address()


def _device(attrs: dict[str, Any] | None) -> dict[str, Any] | None:
    if attrs is None:
        return None
    return {
        "mac": attrs["mac"],
        "ha_name": attrs.get("ha_name"),
        "hostname": attrs.get("hostname"),
        "manufacturer": attrs.get("ha_manufacturer") or lookup_vendor(attrs["mac"]),
    }


async def async_port_openings(
    hass: HomeAssistant, *, refresh: bool = False
) -> dict[str, Any]:
    """Body of the route: one report per internet router."""
    cache: dict[str, tuple[float, float, dict[str, Any]]]
    cache = hass.data.setdefault(_CACHE_KEY, {})
    lock: asyncio.Lock = hass.data.setdefault(_LOCK_KEY, asyncio.Lock())
    async with lock:
        gateways = _gateways(_loaded(hass))
        ids = {entry.entry_id for entry, _ in gateways}
        for gone in set(cache) - ids:
            del cache[gone]

        def due(entry_id: str) -> bool:
            if (kept := cache.get(entry_id)) is None:
                return True
            keep = KEEP_FAILED_S if kept[2]["state"] in _FAILED else KEEP_S
            age = time.monotonic() - kept[0]
            return age >= (REFRESH_MIN_S if refresh else keep)

        todo = [(e, c) for e, c in gateways if due(e.entry_id)]
        reports = await asyncio.gather(*(_read(c) for _, c in todo))
        for (entry, _), report in zip(todo, reports, strict=True):
            cache[entry.entry_id] = (time.monotonic(), time.time(), report)
        # Kept answers count too: a center switched on a moment ago learns from them.
        if (center := async_get_security_center(hass)) is not None:
            for entry, _ in gateways:
                center.note_openings(entry.entry_id, cache[entry.entry_id][2])
        answers = [(entry, *cache[entry.entry_id][1:]) for entry, _ in gateways]

    from .remote_ports import async_get_ports

    devices = _devices(hass, _loaded(hass))
    return {
        "routers": [
            {
                **report,
                # None = the switches are off for this router (option)
                "switches": None
                if (ports := async_get_ports(hass, entry.entry_id)) is None
                else ports.panel_rows(),
                "id": entry.entry_id,
                "name": entry.title,
                "read_at": read_at,
                "internet_address": _internet_address(
                    hass, entry.entry_id, report, read_at
                ),
                **{
                    part: [
                        {**o, "device": _device(devices.get(o["ip"] or ""))}
                        for o in report.get(part, ())
                    ]
                    for part in ("openings", "closed")
                },
            }
            for entry, read_at, report in answers
        ]
    }


class OpenWrtPortOpeningsView(_IntelView):
    """What can be reached from the internet (administrators only)."""

    url = URL
    name = "api:openwrt_topology:port_openings"

    async def get(self, request: web.Request) -> web.Response:
        """Return the list; ``?refresh=1`` asks the router again."""
        if (blocked := self._check(request)) is not None:
            return blocked
        if not self._is_admin(request):
            return self.json_message(
                "Open ports are available to administrators only", status_code=403
            )
        body = await async_port_openings(
            request.app[KEY_HASS], refresh=request.query.get("refresh") == "1"
        )
        return self.json(body, headers=NO_STORE)
