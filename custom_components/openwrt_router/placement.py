"""Help with placing the routers: the walk with a phone (docs/router-placement.md).

For administrators only. While the walk runs, the panel on the phone asks for
one reading after the other. Each request is itself a frame from the phone, so
the level the router then reports belongs to the present place.

* ``GET  /api/openwrt_router/placement``         devices, rooms, advice; memory only
* ``POST /api/openwrt_router/placement/find``    who has just joined the Wi-Fi
* ``POST /api/openwrt_router/placement/address`` the phone by its typed address
* ``GET  /api/openwrt_router/placement/load``    filler bytes to time a download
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
import os
import time
from collections.abc import Callable
from dataclasses import asdict, replace
from typing import Any, Final
from uuid import uuid4

from aiohttp import web
from homeassistant.components.http import KEY_HASS_USER, HomeAssistantView
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store

from .api import RfReadError, async_rf_assoclist
from .client_stability import iface_band, parse_usteer_clients, sticky_candidates
from .const import (
    CLIENT_KEY_IP,
    CLIENT_KEY_MAC,
    CLIENT_KEY_RADIO,
    CLIENT_KEY_SIGNAL,
    CONF_HOST,
    DATA_PLACEMENT,
    DOMAIN,
    PLACEMENT_STORE_KEY,
    RADIO_KEY_IFNAME,
    RADIO_KEY_SSID,
)
from .device_records import async_get_device_records, mac_key
from .fleet import usteer_node_info
from .mac_utils import is_locally_administered
from .oui import lookup_vendor
from .placement_model import (
    CARRIED,
    JUST_JOINED_S,
    LIKELY,
    MAX_ROOMS,
    MAX_SAMPLES,
    MIN_SAMPLES,
    NO_LEVEL_DBM,
    OTHER,
    POOR,
    Reading,
    Room,
    advice,
    clean_name,
    current_run,
    device_group,
    is_confirmed,
    is_fresh,
    link_mbps,
    parse_address,
    pick_station,
    room_from_store,
    room_level,
    unsteady_level,
    valid_measure,
    valid_signal,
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
MAX_FOUND: Final = 8
# One timed download. Random, so that nothing on the way makes it smaller.
LOAD_MAX_BYTES: Final = 4 * 1024 * 1024
LOAD_BLOCK: Final = os.urandom(64 * 1024)
LOAD_TIMEOUT_S: Final = 10.0
_GROUP_ORDER: Final = {LIKELY: 0, CARRIED: 1, OTHER: 2}

TEMPO_KEYS: Final = ("speed_mbps", "ping_ms", "jitter_ms")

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


def _points(routers: dict[str, tuple[Any, Any]]) -> list[Point]:
    """Every access point interface of every router that answers."""
    return [
        (entry_id, ifname)
        for entry_id, (_entry, coordinator) in routers.items()
        for ifname in _ifaces(coordinator)
    ]


def _device_order(row: dict[str, Any]) -> tuple[int, bool, str]:
    """Phones first, devices without a name last."""
    name = row["name"]
    return (_GROUP_ORDER[row["group"]], name is None, (name or row["mac"]).casefold())


def _trackers_of(hass: HomeAssistant, user_id: str | None) -> list[str]:
    """MACs of this integration's trackers that belong to the reader's person."""
    if user_id is None:
        return []
    registry = er.async_get(hass)
    macs: list[str] = []
    for person in hass.states.async_all("person"):
        if person.attributes.get("user_id") != user_id:
            continue
        for entity_id in person.attributes.get("device_trackers") or ():
            entity = registry.async_get(entity_id)
            if entity is None or entity.platform != DOMAIN:
                continue
            if mac := mac_key(entity.unique_id.rsplit("_", 1)[-1]):
                macs.append(mac)
    return list(dict.fromkeys(macs))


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


def _address(value: Any) -> tuple[str, str]:
    if (address := parse_address(value)) is None:
        raise RequestError(400, "invalid_request", field="address", reason="invalid")
    return address


def _measure(value: Any) -> float | None:
    if value is not None and valid_measure(value) is None:
        raise RequestError(400, "invalid_request", field="measure", reason="invalid")
    return valid_measure(value)


def _bool(value: Any) -> bool:
    if not isinstance(value, bool):
        raise RequestError(400, "invalid_request", field="flag", reason="invalid")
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
        self._found: tuple[float, dict[str, Any]] | None = None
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

    def overview(
        self, remote: str | None, user_id: str | None = None, user_agent: str = ""
    ) -> dict[str, Any]:
        """Everything the card shows, from memory."""
        hass = self._hass
        routers = _routers(hass)
        rows = self._devices(routers, user_agent)
        by_address = [m for m, row in rows.items() if _same_address(row["ip"], remote)]
        owned = [m for m in _trackers_of(hass, user_id) if m in rows]
        # The person's own device counts when it is of the kind the browser
        # names: the tracker of the iPhone says nothing about the iPad.
        fitting = [m for m in owned if rows[m]["group"] == LIKELY]
        mine = next(
            (found[0] for found in (by_address, fitting) if len(found) == 1), None
        )
        for mac in owned:
            if rows[mac]["group"] == CARRIED:
                rows[mac]["group"] = LIKELY
        areas = ar.async_get(hass).async_list_areas()
        return {
            "device": mine,
            "devices": [
                {k: v for k, v in row.items() if k != "ip"}
                for row in sorted(rows.values(), key=_device_order)[:MAX_DEVICES]
            ],
            "areas": sorted(area.name for area in areas),
            "routers": len(routers),
            "rooms": [room.as_dict() for room in self.rooms],
            "advice": advice(self.rooms),
        }

    def _devices(
        self, routers: dict[str, tuple[Any, Any]], user_agent: str
    ) -> dict[str, dict[str, Any]]:
        """Every device in the Wi-Fi with what helps to recognise it."""
        known = _known_devices(self._hass, _entries(self._hass))
        records = async_get_device_records(self._hass)
        heard: dict[str, tuple[int, Any, dict[str, Any]]] = {}
        for entry, coordinator in routers.values():
            for client in getattr(coordinator.data, "clients", None) or ():
                mac = str(client.get(CLIENT_KEY_MAC) or "").lower()
                if not mac or not client.get(CLIENT_KEY_RADIO):
                    continue
                # A router left behind lists the device for some minutes
                # more: the one that hears it best has it.
                level = valid_signal(client.get(CLIENT_KEY_SIGNAL)) or -121
                if mac not in heard or level > heard[mac][0]:
                    heard[mac] = (level, entry, client)
        rows: dict[str, dict[str, Any]] = {}
        for mac, (level, entry, client) in heard.items():
            attrs = known.get(mac.upper()) or {}
            record = None if records is None else records.get(mac)
            private = attrs.get("random_mac")
            if not isinstance(private, bool):
                private = is_locally_administered(mac)
            name = attrs.get("ha_name") or attrs.get("hostname") or None
            rows[mac] = {
                "mac": mac,
                "name": name,
                "vendor": attrs.get("ha_manufacturer") or lookup_vendor(mac),
                "private": private,
                "router": entry.title,
                "quality": _signal_quality(level if level > -121 else None),
                "group": device_group(
                    name,
                    record_kind=None if record is None else record.kind,
                    private=private,
                    user_agent=user_agent,
                ),
                "ip": client.get(CLIENT_KEY_IP) or attrs.get("ip"),
            }
        return rows

    async def async_find(self, user_agent: str) -> dict[str, Any]:
        """Who has just joined? The user switched the phone's Wi-Fi off and on."""
        async with self._lock:
            now = self._clock()
            if self._found is not None and now - self._found[0] < MIN_GAP_S:
                return self._found[1]
            routers = _routers(self._hass)
            found, failed = await self._read_all(routers, _points(routers))
            joined: dict[str, tuple[int, str]] = {}
            for (entry_id, _ifname), stations in found:
                for mac, station in stations.items():
                    seconds = station.connected_time_s
                    if seconds is None or not 0 <= seconds <= JUST_JOINED_S:
                        continue
                    if mac not in joined or seconds < joined[mac][0]:
                        joined[mac] = (seconds, entry_id)
            rows = self._devices(routers, user_agent)
            devices = []
            for mac, (seconds, entry_id) in joined.items():
                private = is_locally_administered(mac)
                # The last poll may be older than the phone's return.
                row = rows.get(mac) or {
                    "mac": mac,
                    "name": None,
                    "vendor": lookup_vendor(mac),
                    "private": private,
                    "quality": "unknown",
                    "group": CARRIED if private else OTHER,
                }
                devices.append(
                    {
                        **{k: v for k, v in row.items() if k != "ip"},
                        "router": routers[entry_id][0].title,
                        "joined_s": seconds,
                    }
                )
            devices.sort(key=lambda d: (_GROUP_ORDER[d["group"]], d["joined_s"]))
            answer = {"devices": devices[:MAX_FOUND], "unreadable": failed}
            self._found = (self._clock(), answer)
            return answer

    def resolve(self, address: tuple[str, str]) -> str:
        """The MAC of the phone whose address the user typed; no router call.

        A MAC is taken as it is: the readings tell whether a router sees it.
        """
        kind, value = address
        if kind == "mac":
            return value
        known = _known_devices(self._hass, _entries(self._hass))
        hits = [
            m.lower() for m, a in known.items() if _same_address(a.get("ip"), value)
        ]
        if not hits:
            raise RequestError(
                404, "invalid_request", field="address", reason="unknown"
            )
        # An old lease may name the same address: who is in the Wi-Fi now wins.
        present = self._devices(_routers(self._hass), "")
        return next((m for m in hits if m in present), hits[0])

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
            found, failed = await self._ask(routers, mac, _points(routers))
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
        iface = _ifaces(coordinator).get(point[1], {})
        return {
            "status": "ok" if fresh else "stale",
            "signal": signal,
            "quality": _signal_quality(signal),
            "age_ms": station.inactive_ms,
            "router": entry.title,
            "band": iface_band(iface),
            "ssid": iface.get(RADIO_KEY_SSID) or None,
            "down_mbps": link_mbps(station.tx_rate_kbps),
            "up_mbps": link_mbps(station.rx_rate_kbps),
            "samples": len(current_run(self._readings, now)),
            "needed": MIN_SAMPLES,
        }

    async def _ask(
        self, routers: dict[str, tuple[Any, Any]], mac: str, points: list[Point]
    ) -> tuple[list[tuple[Point, AssocCounters]], int]:
        """Where the phone is listed, and how many routers did not answer."""
        found, failed = await self._read_all(routers, points)
        return [(p, stations[mac]) for p, stations in found if mac in stations], failed

    async def _read_all(
        self, routers: dict[str, tuple[Any, Any]], points: list[Point]
    ) -> tuple[list[tuple[Point, dict[str, AssocCounters]]], int]:
        """Who is listed where; routers in parallel, their interfaces in turn."""
        by_router: dict[str, list[str]] = {}
        for entry_id, ifname in points:
            if entry_id in routers:
                by_router.setdefault(entry_id, []).append(ifname)

        async def one(
            entry_id: str, ifnames: list[str]
        ) -> tuple[list[tuple[Point, dict[str, AssocCounters]]], bool]:
            lists: list[tuple[Point, dict[str, AssocCounters]]] = []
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
                        stations = assoc_counters_from_assoclist(raw)
                        lists.append(((entry_id, ifname), stations))
            except TimeoutError:
                bad = True
            return lists, bad

        answers = await asyncio.gather(*(one(e, i) for e, i in by_router.items()))
        return [x for lists, _bad in answers for x in lists], sum(
            b for _l, b in answers
        )

    async def async_keep(
        self, mac: str, name: str, tempo: dict[str, float | None] | None = None
    ) -> None:
        """The readings since the last restart become a room.

        ``tempo`` is what the browser timed there; it is shown, not judged.
        """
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
                **(tempo or {}),
            )
            await self._keep(room)

    async def _keep(self, room: Room) -> None:
        rooms = with_room(self.rooms, room)
        if len(rooms) > MAX_ROOMS:
            raise RequestError(409, "refused", reason="too_many")
        await self._save(rooms)
        self._readings = []

    async def async_keep_unsteady(self, mac: str, name: str) -> None:
        """A room where no measurement came about, which is a result too.

        The panel says so after some time without enough readings, if need be
        later, once the phone has Wi-Fi again. The level is still only what
        the routers heard.
        """
        async with self._lock:
            heard = self._readings if mac == self._mac else []
            level = unsteady_level(heard, self._clock())
            lost = level is None or _signal_quality(level) == POOR
            routers = _routers(self._hass)
            last = heard[-1] if level is not None else None
            known = last is not None and last.router_id in routers
            await self._keep(
                Room(
                    id=uuid4().hex,
                    name=name,
                    signal=NO_LEVEL_DBM if level is None else level,
                    router_id=last.router_id if known else "",
                    router=routers[last.router_id][0].title if known else "",
                    band=None,
                    at=time.time(),
                    confirmed=True,
                    lost=lost,
                )
            )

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


def _agent(request: web.Request) -> str:
    return request.headers.get("User-Agent", "")[:500]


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
                user = request.get(KEY_HASS_USER)
                body = placement.overview(
                    request.remote, getattr(user, "id", None), _agent(request)
                )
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


class PlacementFindView(_PlacementView):
    """The phone whose Wi-Fi was just switched off and on."""

    url = f"{URL}/find"
    name = "api:openwrt_router:placement:find"

    async def post(self, request: web.Request) -> web.Response:
        """No body; reads each router's Wi-Fi list once."""

        async def work(placement: Placement) -> dict[str, Any]:
            return await placement.async_find(_agent(request))

        return await self._run(request, work)


class PlacementAddressView(_PlacementView):
    """The phone by hand, when the card does not recognise it."""

    url = f"{URL}/address"
    name = "api:openwrt_router:placement:address"

    async def post(self, request: web.Request) -> web.Response:
        """``{"address"}``, an IP or MAC address; answers ``{"mac"}``."""

        async def work(placement: Placement) -> dict[str, Any]:
            body = await read_body(
                request, {"address": _address}, required=("address",)
            )
            return {"mac": placement.resolve(body["address"])}

        return await self._run(request, work)


class PlacementLoadView(HomeAssistantView):
    """Filler bytes: the browser times how fast they arrive.

    Nothing is read or kept, no router is asked. One byte is the answer time.
    """

    url = f"{URL}/load"
    name = "api:openwrt_router:placement:load"
    requires_auth = True

    async def get(self, request: web.Request) -> web.StreamResponse:
        """``?bytes=N``, at most LOAD_MAX_BYTES."""
        try:
            _check(request, write=True)
            text = request.query.get("bytes", "1")
            if not (text.isascii() and text.isdigit() and len(text) <= 9):
                raise RequestError(
                    400, "invalid_request", field="bytes", reason="invalid"
                )
        except RequestError as err:
            return error_response(err)
        size = min(max(int(text), 1), LOAD_MAX_BYTES)
        response = web.StreamResponse(headers=dict(NO_STORE))
        response.content_type = "application/octet-stream"
        response.content_length = size
        try:
            async with asyncio.timeout(LOAD_TIMEOUT_S):
                await response.prepare(request)
                for start in range(0, size, len(LOAD_BLOCK)):
                    await response.write(LOAD_BLOCK[: size - start])
                await response.write_eof()
        except (TimeoutError, ConnectionError) as err:
            # The phone lost its Wi-Fi or had seen enough.
            _LOGGER.debug("Timed download ended early: %s", type(err).__name__)
            response.force_close()
        return response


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
        """``{"mac", "name", "unsteady"?, measures?}``; answers with the overview."""

        async def work(placement: Placement) -> None:
            body = await read_body(
                request,
                {
                    "mac": _mac,
                    "name": _name,
                    "unsteady": _bool,
                    **dict.fromkeys(TEMPO_KEYS, _measure),
                },
                required=("mac", "name"),
            )
            if body.get("unsteady") is True:
                await placement.async_keep_unsteady(body["mac"], body["name"])
            else:
                tempo = {key: body.get(key) for key in TEMPO_KEYS}
                await placement.async_keep(body["mac"], body["name"], tempo)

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
    PlacementFindView,
    PlacementAddressView,
    PlacementLoadView,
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
