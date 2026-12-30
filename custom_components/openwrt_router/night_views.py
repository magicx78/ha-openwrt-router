"""Wi-Fi night rest: what the panel shows, and its routes.

``GET /api/openwrt_router/night_rest`` for everyone who may see the panel;
settings and devices only for administrators. ``POST …/settings`` saves,
``POST …/skip`` leaves the running night out (administrators only).

Everything is read from the last polls; no route calls a router. A network
with devices that should work at night (cameras, sensors, …) is saved only
with ``confirmed``, and so is the network the asking device itself uses. A
blocked network (a link between routers, Home Assistant's own) is refused.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any, Final

from aiohttp import web
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .device_lookup import entry_ids_of, registered_devices
from .device_records import async_get_device_records
from .guest_wifi import looks_like_guest
from .night_engine import NightRest, async_get_night_rest
from .night_model import (
    NightConfig,
    clean_days,
    clean_networks,
    end_of,
    next_start,
    night_of,
    parse_time,
)
from .oui import lookup_vendor
from .security_views import NO_STORE, RequestError, error_response, read_body
from .topology_panel import _PANEL_VIEW_DISABLED_KEY, _panel_open_to_all

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_router/night_rest"

# Kinds of the device record that should work while people sleep.
_NIGHT_KINDS: Final = frozenset(
    {"camera", "smart_home", "printer", "server", "network"}
)
# Integrations that register every device of the network, phones included:
# being known to them says nothing about the device.
_LISTING_DOMAINS: Final = frozenset(
    {
        DOMAIN,
        "asuswrt",
        "fritz",
        "huawei_lte",
        "keenetic_ndms2",
        "mikrotik",
        "mobile_app",
        "netgear",
        "nmap_tracker",
        "tplink_omada",
        "unifi",
        "wake_on_lan",
    }
)
# Makers of chips and devices for the smart home (start of the IEEE name).
_SMART_HOME_VENDORS: Final = (
    "allterco",
    "dahua",
    "espressif",
    "eq-3",
    "hangzhou hikvision",
    "reolink",
    "ring llc",
    "shelly",
    "signify",
    "tuya",
)

WHY_RECORD: Final = "record"
WHY_HOME_ASSISTANT: Final = "home_assistant"
WHY_VENDOR: Final = "vendor"


def _known_macs(hass: HomeAssistant) -> set[str]:
    """MACs another integration of Home Assistant works with."""
    found: set[str] = set()
    for device in registered_devices(dr.async_get(hass)):
        domains = set()
        for entry_id in entry_ids_of(device):
            entry = hass.config_entries.async_get_entry(entry_id)
            if entry is not None:
                domains.add(entry.domain)
        if domains - _LISTING_DOMAINS:
            found |= {
                value.lower()
                for kind, value in device.connections
                if kind == dr.CONNECTION_NETWORK_MAC
            }
    return found


def night_devices(hass: HomeAssistant, engine: NightRest) -> dict[str, dict[str, Any]]:
    """SSID -> connected devices, and those that should work at night."""
    records = async_get_device_records(hass)
    known = _known_macs(hass)
    out: dict[str, dict[str, Any]] = {}
    done: set[str] = set()
    for entry_id in engine.router_ids:
        for client in getattr(engine.data_of(entry_id), "clients", None) or ():
            mac = str(client.get("mac") or "").lower()
            ssid = client.get("ssid")
            if not mac or mac in done or not isinstance(ssid, str) or not ssid:
                continue
            done.add(mac)
            row = out.setdefault(ssid, {"count": 0, "night": [], "ips": set()})
            row["count"] += 1
            if client.get("ip"):
                row["ips"].add(client["ip"])
            record = None if records is None else records.get(mac)
            vendor = lookup_vendor(mac)
            why = None
            if record is not None and record.kind is not None:
                # what the user entered decides, also against the guesses
                why = WHY_RECORD if record.kind in _NIGHT_KINDS else None
            elif mac in known:
                why = WHY_HOME_ASSISTANT
            elif vendor and vendor.lower().startswith(_SMART_HOME_VENDORS):
                why = WHY_VENDOR
            if why is not None:
                name = (record.name if record else None) or client.get("hostname")
                row["night"].append({"name": str(name or vendor or mac), "why": why})
    for row in out.values():
        row["night"].sort(key=lambda d: d["name"].lower())
    return out


def _iso(value: Any) -> str | None:
    """A local wall-clock moment with its offset."""
    if value is None:
        return None
    return value.replace(tzinfo=dt_util.get_default_time_zone()).isoformat()


def overview(
    hass: HomeAssistant, engine: NightRest, *, admin: bool, remote: str | None = None
) -> dict[str, Any]:
    """Body of ``GET``."""
    config, now = engine.config, dt_util.now()
    clock = night_of(config, now) if engine.is_night else None
    begin = next_start(config, now)
    if not config.active:
        state = "off"
    elif engine.night is not None:
        state = "resting"
    else:
        state = "waiting"
    rows: dict[str, dict[str, Any]] = {}
    for entry_id, net in engine.networks():
        if not net.ssid:
            continue
        row = rows.setdefault(
            net.ssid,
            {
                "ssid": net.ssid,
                "selected": net.ssid in config.networks,
                "guest": False,
                "on": False,
                "routers": set(),
                "fixed": set(),
            },
        )
        row["guest"] |= net.is_guest
        row["on"] |= net.transmits
        row["routers"].add(entry_id)
        if not net.switchable:
            row["fixed"].add(engine.title_of(entry_id))
    for ssid in config.networks:
        rows.setdefault(
            ssid,
            {
                "ssid": ssid,
                "selected": True,
                "guest": looks_like_guest(ssid),
                "on": None,
                "routers": set(),
                "fixed": set(),
            },
        )
    devices = night_devices(hass, engine) if admin else {}
    blocked = engine.blocked()
    networks = []
    for ssid, row in sorted(rows.items(), key=lambda i: (not i[1]["guest"], i[0])):
        if not admin and not row["selected"]:
            continue
        item = {
            "ssid": ssid,
            "selected": row["selected"],
            "guest": row["guest"],
            "on": row["on"],
        }
        if admin:
            found = devices.get(ssid, {"count": 0, "night": [], "ips": set()})
            item |= {
                "routers": len(row["routers"]),
                "blocked": blocked.get(ssid),
                "not_switchable": sorted(row["fixed"]),
                "devices": found["count"],
                "night_devices": found["night"],
                "own_device": remote is not None and remote in found["ips"],
            }
        networks.append(item)
    return {
        "state": state,
        "enabled": config.enabled,
        "start": config.start,
        "end": config.end,
        "days": list(config.days),
        "networks": networks,
        # the clock says night: until when, and whether the user skips it
        "until": _iso(end_of(config, clock)) if clock is not None else None,
        "skipped": clock is not None and engine.skipped == clock,
        "next_start": _iso(begin),
        # networks that should be on again and are not yet
        "waking": [
            {
                "ssid": h.ssid,
                "router": engine.title_of(h.entry_id),
                "late": engine.is_late(h),
            }
            for h in engine.waking
        ],
        "can_manage": admin,
    }


# --- requests ---------------------------------------------------------------------------


def _refuse(code: str, networks: list[str]) -> web.Response:
    message = {
        "blocked": "This network must stay on",
        "confirm_required": "Devices that work at night use this network",
        "empty": "Choose a network, a day and two different times",
    }[code]
    return HomeAssistantView.json(
        {"message": message, "code": code, "networks": networks},
        409,
        headers=dict(NO_STORE),
    )


def _engine(request: web.Request, *, write: bool = False) -> tuple[NightRest, bool]:
    """Check the rights; the controller and whether an administrator asks."""
    hass: HomeAssistant = request.app[KEY_HASS]
    user = request.get(KEY_HASS_USER)
    admin = user is not None and getattr(user, "is_admin", False) is True
    if user is None or (not admin and (write or not _panel_open_to_all(hass))):
        raise RequestError(403, "authorization_denied")
    if hass.data.get(_PANEL_VIEW_DISABLED_KEY):
        raise RequestError(410, "integration_not_loaded")
    engine = async_get_night_rest(hass)
    if engine is None:
        raise RequestError(503, "internal")
    return engine, admin


def _checked(field: str, check: Any) -> Any:
    def run(value: Any) -> Any:
        found = check(value)
        if found is None:
            raise RequestError(400, "invalid_request", field=field, reason="invalid")
        return found

    return run


def _clock(value: Any) -> str | None:
    return value if parse_time(value) is not None else None


def _flag(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


_FIELDS: Final[Mapping[str, Any]] = {
    "enabled": _checked("enabled", _flag),
    "networks": _checked("networks", clean_networks),
    "start": _checked("start", _clock),
    "end": _checked("end", _clock),
    "days": _checked("days", clean_days),
    "confirmed": _checked("confirmed", _flag),
}


def _failed(err: Exception) -> web.Response:
    _LOGGER.warning("Night rest request failed: %s", type(err).__name__)
    return error_response(RequestError(500, "internal"))


class NightRestView(HomeAssistantView):
    """Settings and state."""

    url = URL
    name = "api:openwrt_router:night_rest"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        """Return what the card shows."""
        try:
            engine, admin = _engine(request)
            body = overview(
                request.app[KEY_HASS], engine, admin=admin, remote=request.remote
            )
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(err)
        return self.json(body, headers=dict(NO_STORE))


class NightRestSettingsView(HomeAssistantView):
    """Save the settings (administrators only)."""

    url = f"{URL}/settings"
    name = "api:openwrt_router:night_rest:settings"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """Check, save, then answer like ``GET``."""
        try:
            engine, _ = _engine(request, write=True)
            data = await read_body(
                request,
                _FIELDS,
                required=("enabled", "networks", "start", "end", "days"),
            )
            confirmed = data.pop("confirmed", False)
            hass: HomeAssistant = request.app[KEY_HASS]
            config = NightConfig(**data)
            if config.enabled:
                if not config.active:
                    return _refuse("empty", [])
                blocked = engine.blocked()
                if bad := [s for s in config.networks if s in blocked]:
                    return _refuse("blocked", bad)
                found = night_devices(hass, engine)
                risky = [
                    s
                    for s in config.networks
                    if s in found
                    and (found[s]["night"] or request.remote in found[s]["ips"])
                ]
                if risky and not confirmed:
                    return _refuse("confirm_required", risky)
            engine.set_config(config)
            body = overview(hass, engine, admin=True, remote=request.remote)
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(err)
        return self.json(body, headers=dict(NO_STORE))


class NightRestSkipView(HomeAssistantView):
    """Leave the running night out, or take that back (administrators only)."""

    url = f"{URL}/skip"
    name = "api:openwrt_router:night_rest:skip"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """``{"skip": bool}``, then answer like ``GET``."""
        try:
            engine, _ = _engine(request, write=True)
            data = await read_body(
                request, {"skip": _checked("skip", _flag)}, required=("skip",)
            )
            engine.set_skipped(data["skip"])
            body = overview(
                request.app[KEY_HASS], engine, admin=True, remote=request.remote
            )
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(err)
        return self.json(body, headers=dict(NO_STORE))


@callback
def async_register_night_views(hass: HomeAssistant) -> None:
    """Register the routes (called once per Home Assistant instance)."""
    if getattr(hass, "http", None) is None:
        return
    for view in (NightRestView(), NightRestSettingsView(), NightRestSkipView()):
        hass.http.register_view(view)
