"""Help with placing the routers: the walk with a phone (docs/router-placement.md).

For administrators only. While the walk runs, the panel on the phone asks for
one reading after the other. Each request is itself a frame from the phone, so
the level the router then reports belongs to the present place.

* ``GET  /api/openwrt_router/placement``         devices, rooms, advice; memory only
* ``POST /api/openwrt_router/placement/sample``  one reading, read-only calls
* ``POST /api/openwrt_router/placement/room``    keep the readings as a room
* ``POST /api/openwrt_router/placement/near``    which measured room is next door
* ``POST /api/openwrt_router/placement/remove``  forget one room, or all

The only router calls are ``iwinfo assoclist`` and, once per weak room, the
``usteer`` client list. Nothing is changed on a router, nothing runs without
an open walk, and the store keeps rooms only: no device and no address.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import time
from collections.abc import Callable
from dataclasses import asdict, replace
from typing import Any, Final
from uuid import uuid4

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers.storage import Store

from .api import RfReadError, async_rf_assoclist
from .client_stability import iface_band, parse_usteer_clients, sticky_candidates
from .const import (
    CLIENT_KEY_IP,
    CLIENT_KEY_MAC,
    CLIENT_KEY_RADIO,
    CONF_HOST,
    DATA_PLACEMENT,
    PLACEMENT_STORE_KEY,
    RADIO_KEY_IFNAME,
)
from .fleet import usteer_node_info
from .placement_model import (
    MAX_ROOMS,
    MAX_SAMPLES,
    MIN_SAMPLES,
    POOR,
    Reading,
    Room,
    advice,
    clean_name,
    current_run,
    is_confirmed,
    is_fresh,
    pick_station,
    room_from_store,
    room_level,
    with_room,
    without_room,
)
from .rf_clients import AssocCounters, assoc_counters_from_assoclist
from .security_views import NO_STORE, RequestError, error_response, read_body
from .topology import _signal_quality
from .usage_views import _check, _entries, _known_devices

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_router/placement"
STORE_VERSION: Final = 1
READ_TIMEOUT_S: Final = 4.0
# Two open panels, or a hasty one, do not multiply the router calls.
MIN_GAP_S: Final = 0.7
MAX_DEVICES: Final = 200

Point = tuple[str, str]  # config entry id, interface


def _routers(hass: HomeAssistant) -> dict[str, tuple[Any, Any]]:
    """Entry id -> (entry, coordinator) of every router that answers."""
    out: dict[str, tuple[Any, Any]] = {}
    for entry in _entries(hass):
        if entry.state is not ConfigEntryState.LOADED:
            continue
        coordinator = getattr(getattr(entry, "runtime_data", None), "coordinator", None)
        if getattr(coordinator, "data", None) is None:
            continue
        if coordinator.last_update_success is True:
            out[entry.entry_id] = (entry, coordinator)
    return out


def _ifaces(coordinator: Any) -> dict[str, dict[str, Any]]:
    """Access point interfaces of a router, also those only clients name."""
    data = coordinator.data
    out = {
        str(iface[RADIO_KEY_IFNAME]): iface
        for iface in getattr(data, "ap_interfaces", None) or ()
        if isinstance(iface, dict) and iface.get(RADIO_KEY_IFNAME)
    }
    for client in getattr(data, "clients", None) or ():
        if ifname := client.get(CLIENT_KEY_RADIO):
            out.setdefault(str(ifname), {})
    return out


def _mac(value: Any) -> str:
    text = value.lower() if isinstance(value, str) else ""
    parts = text.split(":")
    if len(parts) != 6 or any(
        len(p) != 2 or not set(p) <= set("0123456789abcdef") for p in parts
    ):
        raise RequestError(400, "invalid_request", field="mac", reason="invalid")
    return text


def _name(value: Any) -> str:
    if (name := clean_name(value)) is None:
        raise RequestError(400, "invalid_request", field="name", reason="invalid")
    return name


def _bool(value: Any) -> bool:
    if not isinstance(value, bool):
        raise RequestError(400, "invalid_request", field="restart", reason="invalid")
    return value


def _id(value: Any) -> str | None:
    if value is not None and not (isinstance(value, str) and 0 < len(value) <= 64):
        raise RequestError(400, "invalid_request", field="id", reason="invalid")
    return value


class Placement:
    """The rooms of this home and the readings of the running walk."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        store: Any = None,
        clock: Callable[[], float] = time.monotonic,
        read: Callable[[Any, str], Any] = async_rf_assoclist,
    ) -> None:
        self._hass = hass
        self._store = store or Store(hass, STORE_VERSION, PLACEMENT_STORE_KEY)
        self._clock = clock
        self._read = read
        self._lock = asyncio.Lock()
        self._mac: str | None = None
        self._readings: list[Reading] = []
        self._last: tuple[float, dict[str, Any]] | None = None
        self._point: Point | None = None
        self.rooms: list[Room] = []
        self.loaded = False

    async def async_load(self) -> None:
        """Read the store; an unusable room is left out."""
        raw = await self._store.async_load()
        items = raw.get("rooms") if isinstance(raw, dict) else None
        rooms = [room_from_store(r) for r in (items if isinstance(items, list) else [])]
        self.rooms = [r for r in rooms if r is not None][:MAX_ROOMS]
        self.loaded = True

    async def _save(self, rooms: list[Room]) -> None:
        await self._store.async_save({"rooms": [asdict(r) for r in rooms]})
        self.rooms = rooms

    def overview(self, remote: str | None) -> dict[str, Any]:
        """Everything the card shows, from memory."""
        hass = self._hass
        routers = _routers(hass)
        known = _known_devices(hass, _entries(hass))
        devices: dict[str, dict[str, Any]] = {}
        mine: str | None = None
        for _entry, coordinator in routers.values():
            for client in getattr(coordinator.data, "clients", None) or ():
                mac = str(client.get(CLIENT_KEY_MAC) or "").lower()
                if not mac or not client.get(CLIENT_KEY_RADIO):
                    continue
                attrs = known.get(mac.upper()) or {}
                name = attrs.get("ha_name") or attrs.get("hostname")
                devices[mac] = {"mac": mac, "name": name or None}
                if _same_address(client.get(CLIENT_KEY_IP), remote):
                    mine = mac
        rows = sorted(
            devices.values(), key=lambda d: (d["name"] is None, d["name"] or d["mac"])
        )
        areas = ar.async_get(hass).async_list_areas()
        return {
            "device": mine,
            "devices": rows[:MAX_DEVICES],
            "areas": sorted(area.name for area in areas),
            "routers": len(routers),
            "rooms": [room.as_dict() for room in self.rooms],
            "advice": advice(self.rooms),
        }

    async def async_sample(self, mac: str, restart: bool) -> dict[str, Any]:
        """One reading of the phone; ``restart`` begins a new room."""
        async with self._lock:
            now = self._clock()
            if mac != self._mac:
                self._mac, self._point, self._last = mac, None, None
                restart = True
            if restart:
                self._readings = []
            elif self._last is not None and now - self._last[0] < MIN_GAP_S:
                return self._last[1]
            answer = await self._sample(mac)
            self._last = (self._clock(), answer)
            return answer

    async def _sample(self, mac: str) -> dict[str, Any]:
        routers = _routers(self._hass)
        found: list[tuple[Point, AssocCounters]] = []
        failed = 0
        if self._point is not None:
            found, _failed = await self._ask(routers, mac, [self._point])
        if not found or not is_fresh(found[0][1]):
            points = [
                (entry_id, ifname)
                for entry_id, (_e, coordinator) in routers.items()
                for ifname in _ifaces(coordinator)
            ]
            found, failed = await self._ask(routers, mac, points)
        best = pick_station(found)
        if best is None:
            self._point = None
            return {
                "status": "not_found",
                "unreadable": failed,
                "samples": 0,
                "needed": MIN_SAMPLES,
            }
        point, station = best
        self._point = point
        entry, coordinator = routers[point[0]]
        now = self._clock()
        fresh = is_fresh(station)
        if fresh and station.signal_dbm is not None:
            self._readings.append(
                Reading(now, *point, station.signal_dbm, station.connected_time_s)
            )
            del self._readings[:-MAX_SAMPLES]
        signal = station.signal_dbm
        return {
            "status": "ok" if fresh else "stale",
            "signal": signal,
            "quality": _signal_quality(signal),
            "age_ms": station.inactive_ms,
            "router": entry.title,
            "band": iface_band(_ifaces(coordinator).get(point[1], {})),
            "samples": len(current_run(self._readings, now)),
            "needed": MIN_SAMPLES,
        }

    async def _ask(
        self, routers: dict[str, tuple[Any, Any]], mac: str, points: list[Point]
    ) -> tuple[list[tuple[Point, AssocCounters]], int]:
        """Where the phone is listed, and how many routers did not answer.

        Routers in parallel, the interfaces of one router in turn.
        """
        by_router: dict[str, list[str]] = {}
        for entry_id, ifname in points:
            if entry_id in routers:
                by_router.setdefault(entry_id, []).append(ifname)

        async def one(
            entry_id: str, ifnames: list[str]
        ) -> tuple[list[tuple[Point, AssocCounters]], bool]:
            hits: list[tuple[Point, AssocCounters]] = []
            bad = False
            api = routers[entry_id][1].api
            try:
                async with asyncio.timeout(READ_TIMEOUT_S):
                    for ifname in ifnames:
                        try:
                            raw = await self._read(api, ifname)
                        except RfReadError:
                            bad = True
                            continue
                        station = assoc_counters_from_assoclist(raw).get(mac)
                        if station is not None:
                            hits.append(((entry_id, ifname), station))
            except TimeoutError:
                bad = True
            return hits, bad

        answers = await asyncio.gather(*(one(e, i) for e, i in by_router.items()))
        return [h for hits, _bad in answers for h in hits], sum(b for _h, b in answers)

    async def async_keep(self, mac: str, name: str) -> None:
        """The readings since the last restart become a room."""
        async with self._lock:
            run = current_run(self._readings, self._clock())
            level = room_level(run) if mac == self._mac else None
            if level is None:
                raise RequestError(409, "refused", reason="too_few")
            routers = _routers(self._hass)
            last = run[-1]
            if last.router_id not in routers:
                raise RequestError(409, "refused", reason="too_few")
            entry, coordinator = routers[last.router_id]
            better = None
            if _signal_quality(level) == POOR:
                better = await self._better(mac, coordinator)
            room = Room(
                id=uuid4().hex,
                name=name,
                signal=level,
                router_id=last.router_id,
                router=entry.title,
                band=iface_band(_ifaces(coordinator).get(last.ifname, {})),
                at=time.time(),
                confirmed=is_confirmed(run, len(routers)),
                better=better,
            )
            rooms = with_room(self.rooms, room)
            if len(rooms) > MAX_ROOMS:
                raise RequestError(409, "refused", reason="too_many")
            await self._save(rooms)
            self._readings = []

    async def _better(self, mac: str, coordinator: Any) -> str | None:
        """Another router that hears the phone clearly better, from usteer.

        Same rule as the client stability; a router without usteer says
        nothing, which is not a finding.
        """
        try:
            async with asyncio.timeout(READ_TIMEOUT_S):
                raw = await coordinator.api.get_usteer_clients()
        except Exception as err:  # noqa: BLE001 - only a hint, the room counts
            _LOGGER.debug("usteer not read (%s)", type(err).__name__)
            return None
        info: dict[str, Any] = {
            f"hostapd.{ifname}": (iface_band(iface), iface.get("ssid") or None)
            for ifname, iface in _ifaces(coordinator).items()
        }
        info.update(usteer_node_info(self._hass))
        hit = sticky_candidates(parse_usteer_clients(raw), info).get(mac.upper())
        if hit is None:
            return None
        host = str(hit["better_node"]).partition("#")[0]
        for entry in _entries(self._hass):
            if entry.data.get(CONF_HOST) == host:
                return str(entry.title)
        return None

    async def async_near(self, room_id: str | None, near: str | None) -> None:
        """Name the measured room next to a room (None: not known)."""
        async with self._lock:
            ids = {room.id for room in self.rooms}
            if room_id not in ids or near == room_id or (near and near not in ids):
                raise RequestError(404, "invalid_request", field="id", reason="unknown")
            await self._save(
                [replace(r, near=near) if r.id == room_id else r for r in self.rooms]
            )

    async def async_remove(self, room_id: str | None) -> None:
        """Forget one room, or with None all of them."""
        async with self._lock:
            await self._save(
                [] if room_id is None else without_room(self.rooms, room_id)
            )


def _same_address(ip: Any, remote: str | None) -> bool:
    try:
        theirs = ipaddress.ip_address(remote or "")
        mapped = getattr(theirs, "ipv4_mapped", None)
        return ipaddress.ip_address(ip or "") == (mapped or theirs)
    except ValueError:
        return False


def _placement(hass: HomeAssistant) -> Placement:
    placement = hass.data.get(DATA_PLACEMENT)
    if not isinstance(placement, Placement) or not placement.loaded:
        raise RequestError(503, "not_running")
    return placement


class _PlacementView(HomeAssistantView):
    """Common part: administrators only, errors by type."""

    requires_auth = True

    async def _run(self, request: web.Request, work: Any) -> web.Response:
        try:
            # Where a phone is, is nobody else's business: also reading is
            # for administrators.
            placement = _placement(_check(request, write=True))
            body = await work(placement)
            if body is None:
                body = placement.overview(request.remote)
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            _LOGGER.warning("Router placement failed: %s", type(err).__name__)
            return error_response(RequestError(500, "internal"))
        return self.json(body, headers=dict(NO_STORE))


class PlacementOverviewView(_PlacementView):
    """Devices, rooms and advice."""

    url = URL
    name = "api:openwrt_router:placement"

    async def get(self, request: web.Request) -> web.Response:
        """No router call."""

        async def work(_placement: Placement) -> None:
            return None

        return await self._run(request, work)


class PlacementSampleView(_PlacementView):
    """One reading."""

    url = f"{URL}/sample"
    name = "api:openwrt_router:placement:sample"

    async def post(self, request: web.Request) -> web.Response:
        """``{"mac", "restart"?}``."""

        async def work(placement: Placement) -> dict[str, Any]:
            body = await read_body(
                request, {"mac": _mac, "restart": _bool}, required=("mac",)
            )
            return await placement.async_sample(
                body["mac"], body.get("restart") is True
            )

        return await self._run(request, work)


class PlacementRoomView(_PlacementView):
    """Keep a room."""

    url = f"{URL}/room"
    name = "api:openwrt_router:placement:room"

    async def post(self, request: web.Request) -> web.Response:
        """``{"mac", "name"}``; answers with the overview."""

        async def work(placement: Placement) -> None:
            body = await read_body(
                request, {"mac": _mac, "name": _name}, required=("mac", "name")
            )
            await placement.async_keep(body["mac"], body["name"])

        return await self._run(request, work)


class PlacementNearView(_PlacementView):
    """The room next door."""

    url = f"{URL}/near"
    name = "api:openwrt_router:placement:near"

    async def post(self, request: web.Request) -> web.Response:
        """``{"id", "near"}``; answers with the overview."""

        async def work(placement: Placement) -> None:
            body = await read_body(
                request, {"id": _id, "near": _id}, required=("id", "near")
            )
            await placement.async_near(body["id"], body["near"])

        return await self._run(request, work)


class PlacementRemoveView(_PlacementView):
    """Forget rooms."""

    url = f"{URL}/remove"
    name = "api:openwrt_router:placement:remove"

    async def post(self, request: web.Request) -> web.Response:
        """``{"id"}``; ``null`` forgets every room."""

        async def work(placement: Placement) -> None:
            body = await read_body(request, {"id": _id}, required=("id",))
            await placement.async_remove(body["id"])

        return await self._run(request, work)


VIEWS: Final = (
    PlacementOverviewView,
    PlacementSampleView,
    PlacementRoomView,
    PlacementNearView,
    PlacementRemoveView,
)


async def async_setup_placement(hass: HomeAssistant) -> None:
    """Read the store and register the routes, once per Home Assistant."""
    if DATA_PLACEMENT in hass.data:
        return
    placement = hass.data[DATA_PLACEMENT] = Placement(hass)
    if getattr(hass, "http", None) is not None:
        for view in VIEWS:
            hass.http.register_view(view())
    await placement.async_load()
