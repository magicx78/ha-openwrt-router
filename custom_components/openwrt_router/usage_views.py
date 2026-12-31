"""Internet usage in plain terms: collecting, the routes and the switch.

``GET /api/openwrt_router/usage`` for everyone who may see the panel. It
reads memory only (coordinators, weekly ledger, Traffic Analytics) and never
calls a router. ``POST /api/openwrt_router/usage/enable`` (administrators)
switches Traffic Analytics on for every router: the same option as in the
integration's settings, nothing is changed on a router.

Traffic Analytics knows devices as pseudonyms only. Here the pseudonyms are
matched, for this one answer, with the devices the panel's snapshot shows to
the same user anyway. The pseudonym itself is not part of the answer and
nothing is stored.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Final

from aiohttp import web
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.config_entries import SOURCE_IGNORE, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import (
    CONF_HOST,
    DOMAIN,
    OPTION_TRAFFIC_ENABLED,
    OPTION_TRAFFIC_HISTORY_PROFILE,
    is_switch_entry,
)
from .oui import lookup_vendor
from .security_views import NO_STORE, RequestError, error_response, read_body
from .topology_mesh import _apply_ha_names, gateway_keys
from .topology_panel import _PANEL_VIEW_DISABLED_KEY, _panel_open_to_all
from .traffic_const import HISTORY_PROFILE_STANDARD
from .traffic_model import Scope
from .usage_model import cause, day_rows, day_usage, more_directions, verdict

_LOGGER = logging.getLogger(__name__)

URL = "/api/openwrt_router/usage"
# A rate older than this is not "now" (polls are up to 300 s apart).
NOW_MAX_AGE_S: Final = 900.0
MAX_DEVICES: Final = 200
WINDOWS: Final = {"1h": 3600, "24h": 86400, "7d": 7 * 86400}


def _entries(hass: HomeAssistant) -> list[Any]:
    """The router entries Home Assistant uses."""
    return [
        e
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.disabled_by is None
        and e.source != SOURCE_IGNORE
        and not is_switch_entry(e)
    ]


def _coordinator(entry: Any) -> Any:
    if entry.state is not ConfigEntryState.LOADED:
        return None
    return getattr(getattr(entry, "runtime_data", None), "coordinator", None)


def _gateways(entries: list[Any]) -> list[str]:
    """The routers with the internet line, decided as in the topology."""
    return gateway_keys(
        (e.entry_id, str(e.data.get(CONF_HOST, "")), c.data)
        for e in entries
        if (c := _coordinator(e)) is not None and c.data is not None
    )


def _wan_now(
    entries: list[Any], gateways: list[str], now: float
) -> dict[str, float | None]:
    """WAN rate of the last poll; None as soon as one gateway has none."""
    down = up = 0.0
    known = False
    for entry in entries:
        if entry.entry_id not in gateways:
            continue
        coordinator = _coordinator(entry)
        traffic = coordinator.data.wan_traffic or {}
        try:
            sampled = datetime.fromisoformat(traffic["sampled_at"]).timestamp()
            rates = float(traffic["downstream_bps"]), float(traffic["upstream_bps"])
        except (KeyError, TypeError, ValueError):
            return {"down_bps": None, "up_bps": None}
        if not coordinator.last_update_success or now - sampled > NOW_MAX_AGE_S:
            return {"down_bps": None, "up_bps": None}
        down, up, known = down + rates[0], up + rates[1], True
    return {"down_bps": down if known else None, "up_bps": up if known else None}


def _known_devices(hass: HomeAssistant, entries: list[Any]) -> dict[str, dict]:
    """MAC -> what the panel shows of a device; leases cover absent ones."""
    found: dict[str, dict[str, Any]] = {}
    for entry in entries:
        coordinator = _coordinator(entry)
        data = getattr(coordinator, "data", None)
        for mac, lease in (getattr(data, "dhcp_leases", None) or {}).items():
            attrs = found.setdefault(mac.upper(), {})
            attrs.setdefault("hostname", lease.get("hostname"))
            attrs.setdefault("ip", lease.get("ip"))
        for client in getattr(data, "clients", None) or ():
            mac = client.get("mac")
            if not isinstance(mac, str) or not mac:
                continue
            attrs = found.setdefault(mac.upper(), {})
            for key in ("hostname", "random_mac", "ip"):
                if client.get(key):
                    attrs[key] = client[key]
    nodes = [
        {"type": "client", "attributes": {**attrs, "mac": mac}}
        for mac, attrs in found.items()
    ]
    _apply_ha_names(hass, nodes, entries)
    return {n["attributes"]["mac"]: n["attributes"] for n in nodes}


def _devices(
    hass: HomeAssistant, engine: Any, entries: list[Any], now: float
) -> tuple[list[dict[str, Any]], float]:
    """Wi-Fi devices with names and amounts; and how long is measured."""
    by_ref = {
        ref: attrs
        for mac, attrs in _known_devices(hass, entries).items()
        if (ref := engine.client_ref(mac)) is not None
    }
    routers = {engine.router_id_for_entry(e.entry_id): e.title for e in entries}
    unusual: dict[str, list[str]] = {}
    for item in engine.anomalies.book.candidates(state="open"):
        if item.client_ref:
            unusual.setdefault(item.client_ref, []).append(item.kind)
    views = {v.client_ref: v for v in engine.client_views() if v.link == "wifi"}
    recorded = {
        p.client_ref
        for p in engine.history_source.points()
        if p.scope is Scope.CLIENT and p.client_ref
    }
    rows: list[dict[str, Any]] = []
    measured = 0.0
    for ref in sorted(recorded | set(views)):
        windows: dict[str, dict[str, int | None]] = {}
        for name, seconds in WINDOWS.items():
            totals = engine.clients.windows.client_window(ref, seconds)
            windows[name] = {
                "down": None if totals is None else totals.down_bytes,
                "up": None if totals is None else totals.up_bytes,
            }
            if name == "24h" and totals is not None:
                measured = max(measured, totals.covered_s)
        view = views.get(ref)
        seen = None if view is None else view.last_seen_wall
        fresh = seen is not None and now - seen <= NOW_MAX_AGE_S
        attrs = by_ref.get(ref) or {}
        rows.append(
            {
                "mac": attrs.get("mac"),
                "ha_name": attrs.get("ha_name"),
                "hostname": attrs.get("hostname"),
                "manufacturer": attrs.get("ha_manufacturer"),
                "vendor": lookup_vendor(attrs.get("mac")),
                "random_mac": attrs.get("random_mac"),
                "router": None if view is None else routers.get(view.router_id),
                "last_seen": seen,
                "down_bps": view.down_bps if view and fresh else None,
                "up_bps": view.up_bps if view and fresh else None,
                "unusual": more_directions(unusual.get(ref, ())),
                "windows": windows,
            }
        )

    def amount(row: dict[str, Any]) -> float:
        day = row["windows"]["24h"]
        return (day["down"] or 0) + (day["up"] or 0)

    rows.sort(key=lambda r: (-amount(r), r["mac"] or "~"))
    return rows[:MAX_DEVICES], measured


def _all_wifi(engine: Any, entries: list[Any]) -> bool:
    """Are the Wi-Fi devices of every router measured?"""
    for entry in entries:
        coordinator = _coordinator(entry)
        status = engine.status.get(engine.router_id_for_entry(entry.entry_id))
        if (
            coordinator is None
            or not coordinator.last_update_success
            or not engine.entry_enabled(entry.entry_id)
            or status is None
            or status.stations is None
            or status.stations_without_bytes
            or status.stations_dropped
        ):
            return False
    return bool(entries)


def _wan_unusual(engine: Any) -> list[str]:
    """Directions in which the WAN is above its baseline for this hour."""
    wan = {p.point_id for p in engine.history_source.points() if p.scope is Scope.WAN}
    return more_directions(
        c.kind
        for c in engine.anomalies.book.candidates(state="open")
        if c.point_id in wan
    )


def current_verdict(hass: HomeAssistant, now: datetime) -> dict[str, Any]:
    """Only the one answer, without the devices; memory only."""
    from .traffic_engine import async_get_traffic_engine
    from .weekly_engine import async_get_weekly_report

    entries = _entries(hass)
    weekly = async_get_weekly_report(hass)
    day = (
        None
        if weekly is None
        else day_usage(
            day_rows(
                weekly.ledger.days,
                _gateways(entries),
                now.date(),
                dt_util.get_default_time_zone(),
            )
        )
    )
    engine = async_get_traffic_engine(hass)
    on = any((e.options or {}).get(OPTION_TRAFFIC_ENABLED) is True for e in entries)
    running = on and engine is not None and engine.active
    return {
        **verdict(day, _wan_unusual(engine) if running else []),
        "today": None if day is None else day["days"][-1],
        "limits": None if day is None else {k: day[k]["limit"] for k in ("down", "up")},
    }


def usage(hass: HomeAssistant) -> dict[str, Any]:
    """The whole answer; memory only."""
    from .traffic_engine import async_get_traffic_engine
    from .weekly_engine import async_get_weekly_report

    now = dt_util.now()
    stamp = now.timestamp()
    entries = _entries(hass)
    gateways = _gateways(entries)
    weekly = async_get_weekly_report(hass)
    day = (
        None
        if weekly is None
        else day_usage(
            day_rows(
                weekly.ledger.days,
                gateways,
                now.date(),
                dt_util.get_default_time_zone(),
            )
        )
    )
    current = _wan_now(entries, gateways, stamp)
    engine = async_get_traffic_engine(hass)
    on = [e for e in entries if (e.options or {}).get(OPTION_TRAFFIC_ENABLED) is True]
    devices: list[dict[str, Any]] = []
    state, measured, all_wifi, wan_more = "off", 0.0, False, []
    if on:
        state = "starting"
        if engine is not None and engine.active and engine.module_key_available:
            devices, measured = _devices(hass, engine, entries, stamp)
            all_wifi = _all_wifi(engine, entries)
            wan_more = _wan_unusual(engine)
            state = "ready" if measured > 0 else "starting"
    return {
        "v": 1,
        "generated_at": round(stamp),
        "verdict": verdict(day, wan_more),
        "now": {
            **current,
            "cause": cause(
                current["down_bps"], current["up_bps"], devices, all_wifi=all_wifi
            ),
        },
        "day": day,
        "devices": {
            "state": state,
            "routers_on": len(on),
            "routers": len(entries),
            "all_wifi": all_wifi,
            "measured_s": round(measured),
            "rows": devices,
        },
    }


async def async_enable(hass: HomeAssistant) -> None:
    """Switch Traffic Analytics on for every router (no reload).

    A router without a chosen history depth gets the deeper one: with the
    compact one a device is never known long enough to say what is usual.
    """
    from .traffic_engine import async_apply_traffic_options

    for entry in _entries(hass):
        options = dict(entry.options or {})
        if options.get(OPTION_TRAFFIC_ENABLED) is True:
            continue
        options[OPTION_TRAFFIC_ENABLED] = True
        options.setdefault(OPTION_TRAFFIC_HISTORY_PROFILE, HISTORY_PROFILE_STANDARD)
        hass.config_entries.async_update_entry(entry, options=options)
        await async_apply_traffic_options(hass, entry.entry_id, options)


def _check(request: web.Request, *, write: bool = False) -> HomeAssistant:
    """Check the rights as in the sister routes (``weekly_views``)."""
    hass: HomeAssistant = request.app[KEY_HASS]
    user = request.get(KEY_HASS_USER)
    admin = user is not None and getattr(user, "is_admin", False) is True
    if user is None or (not admin and (write or not _panel_open_to_all(hass))):
        raise RequestError(403, "authorization_denied")
    if hass.data.get(_PANEL_VIEW_DISABLED_KEY):
        raise RequestError(410, "integration_not_loaded")
    return hass


def _failed(err: Exception) -> web.Response:
    # Only the type: the message may carry router data.
    _LOGGER.warning("Internet usage request failed: %s", type(err).__name__)
    return error_response(RequestError(500, "internal"))


class UsageView(HomeAssistantView):
    """Internet usage: verdict, today, right now and the Wi-Fi devices."""

    url = URL
    name = "api:openwrt_router:usage"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        """Return everything the panel shows."""
        try:
            body = usage(_check(request))
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(err)
        return self.json(body, headers=dict(NO_STORE))


class UsageEnableView(HomeAssistantView):
    """Switch the measuring per device on (administrators only)."""

    url = f"{URL}/enable"
    name = "api:openwrt_router:usage:enable"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """Switch on, then answer like ``GET``."""
        try:
            hass = _check(request, write=True)
            await read_body(request, {})
            await async_enable(hass)
            body = usage(hass)
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(err)
        return self.json(body, headers=dict(NO_STORE))


@callback
def async_register_usage_views(hass: HomeAssistant) -> None:
    """Register both routes (called once per Home Assistant instance)."""
    if getattr(hass, "http", None) is None:
        return
    hass.http.register_view(UsageView())
    hass.http.register_view(UsageEnableView())
