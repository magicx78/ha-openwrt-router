"""Holiday mode: what the panel shows, and its routes.

``GET /api/openwrt_router/vacation`` for everyone who may see the panel; the
choice, devices and news only for administrators. ``POST …/start`` begins a
holiday or changes the running one, ``…/stop`` ends it, ``…/dismiss`` puts
the look back away, ``…/test`` sends a test message.

Everything is read from the last polls; no route calls a router. What has to
work while nobody is at home is refused, not only warned about: networks with
cameras, sensors or other smart home devices, Home Assistant's own network,
links between routers, and port forwards that may lead to Home Assistant.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Final

from aiohttp import web
from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .night_engine import NightRest
from .night_model import clean_networks
from .night_views import _checked, night_devices
from .night_views import _engine as _night_engine
from .remote_model import OFF, PROBLEM, RUNNING, tunnels
from .remote_ports import async_get_ports
from .security_views import NO_STORE, RequestError, error_response, read_body
from .vacation_engine import Vacation, async_get_vacation
from .vacation_model import (
    PortRef,
    VacationConfig,
    clean_ports,
    clean_targets,
)

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_router/vacation"
MIN_AHEAD_S: Final = 600.0
MAX_AHEAD_S: Final = 366 * 86400.0

BLOCK_DEVICES: Final = "devices"
BLOCK_OWN_DEVICE: Final = "own_device"


def network_rows(
    hass: HomeAssistant, night: NightRest, remote: str | None = None
) -> list[dict[str, Any]]:
    """Every network and whether it may be off while nobody is at home."""
    rows: dict[str, dict[str, Any]] = {}
    for entry_id, net in night.networks():
        if not net.ssid:
            continue
        row = rows.setdefault(
            net.ssid,
            {"ssid": net.ssid, "guest": False, "on": False, "not_switchable": set()},
        )
        row["guest"] |= net.is_guest
        row["on"] |= net.transmits
        if not net.switchable:
            row["not_switchable"].add(night.title_of(entry_id))
    devices, blocked = night_devices(hass, night), night.blocked()
    for ssid, row in rows.items():
        found = devices.get(ssid, {"count": 0, "night": [], "ips": set()})
        why = blocked.get(ssid)
        if why is None and found["night"]:
            why = BLOCK_DEVICES
        if why is None and remote is not None and remote in found["ips"]:
            why = BLOCK_OWN_DEVICE
        row["blocked"] = why
        row["devices"] = found["count"]
        row["needed"] = [d["name"] for d in found["night"]]
        row["not_switchable"] = sorted(row["not_switchable"])
    return sorted(rows.values(), key=lambda r: (not r["guest"], r["ssid"]))


def port_rows(
    hass: HomeAssistant, engine: Vacation
) -> tuple[list[dict[str, Any]], bool]:
    """Port forwards that are open, and whether any router can switch them."""
    rows, option = [], False
    for entry in hass.config_entries.async_entries(DOMAIN):
        ports = async_get_ports(hass, entry.entry_id)
        if ports is None:
            continue
        option = True
        for key, row in ports.rows.items():
            held = (entry.entry_id, key) in engine.held
            if row["enabled"] or held:
                rows.append(
                    {
                        "entry_id": entry.entry_id,
                        "key": key,
                        "name": row["name"],
                        "router": entry.title,
                        "closed": not row["enabled"],
                        "blocked": engine.port_block(row),
                    }
                )
    return rows, option


def _vpn(night: NightRest) -> str:
    """The way home over WireGuard: running, problem, off or none."""
    states = {
        state.state
        for entry_id in night.router_ids
        for state in tunnels(night.data_of(entry_id)).values()
    }
    return next((s for s in (RUNNING, PROBLEM, OFF) if s in states), "none")


def _cloud(hass: HomeAssistant) -> bool:
    """Signed in to Home Assistant Cloud (only a hint for the card)."""
    return getattr(hass.data.get("cloud"), "is_logged_in", False) is True


def _iso(value: float | None) -> str | None:
    if value is None:
        return None
    return dt_util.as_local(dt_util.utc_from_timestamp(value)).isoformat()


def overview(
    hass: HomeAssistant,
    engine: Vacation,
    night: NightRest,
    *,
    admin: bool,
    remote: str | None = None,
) -> dict[str, Any]:
    """Body of ``GET``."""
    waking = [] if engine.active else night.waking
    opening = [] if engine.active else list(engine.held.values())
    body: dict[str, Any] = {
        "active": engine.active,
        "since": _iso(engine.since),
        "until": _iso(engine.until),
        "waking": bool(waking or opening) and engine.last is not None,
        "can_manage": admin,
    }
    if not admin:
        return body
    from .security_center import async_get_security_center
    from .wifi_tune_engine import async_get_auto_channel

    config = engine.config
    ports, option = port_rows(hass, engine)
    center, tune = async_get_security_center(hass), async_get_auto_channel(hass)
    chosen = config or VacationConfig()
    known = engine.targets()
    return {
        **body,
        "set_up": config is not None,
        "networks": network_rows(hass, night, remote),
        "ports": ports,
        "ports_option": option,
        "targets": [{"id": t["id"], "name": t["name"]} for t in known],
        "chosen": {
            "networks": list(chosen.networks),
            "ports": [{"entry_id": p.entry_id, "key": p.key} for p in chosen.ports],
            # a phone that is gone would only fail
            "notify": [t for t in chosen.notify if t in {k["id"] for k in known}],
        },
        "vpn": _vpn(night),
        "cloud": _cloud(hass),
        "external_url": bool(hass.config.external_url),
        "security": center is not None and center.enabled,
        "auto_channel": tune is not None and tune.enabled,
        "night_rest": night.config.active,
        # what is off right now for the holiday
        "off": {
            "networks": sorted(
                {h.ssid for h in night.held.values() if h.off} & night.away
            ),
            "ports": sorted(
                h.ref.name for h in engine.held.values() if h.closed and engine.active
            ),
        },
        # what should be back and is not yet
        "late": sorted(
            [
                f"{h.ssid} ({night.title_of(h.entry_id)})"
                for h in waking
                if night.is_late(h)
            ]
            + [
                f"{h.ref.name} ({engine.title_of(h.ref.entry_id)})"
                for h in opening
                if engine.is_late(h)
            ]
        ),
        "news": [
            {"at": n.at, "kind": n.kind, "data": n.data, "sent": not n.pending}
            for n in reversed(engine.news)
        ],
        "last": engine.last,
    }


def check_config(
    rows: list[dict[str, Any]], ports: list[dict[str, Any]], config: VacationConfig
) -> tuple[str, list[str]] | None:
    """Why this holiday cannot start: code and names, None = fine."""
    blocked = {r["ssid"] for r in rows if r["blocked"]}
    if bad := [s for s in config.networks if s in blocked]:
        return "blocked", bad
    stay = {(p["entry_id"], p["key"]): p["name"] for p in ports if p["blocked"]}
    if bad := [stay[k] for p in config.ports if (k := (p.entry_id, p.key)) in stay]:
        return "blocked", bad
    home = [r["ssid"] for r in rows if not r["guest"] and r["on"]]
    if home and all(ssid in config.networks for ssid in home):
        return "last_network", home
    return None


def without_blocked(
    hass: HomeAssistant, engine: Vacation, night: NightRest, config: VacationConfig
) -> VacationConfig:
    """The stored choice for a start without the panel: what is needed stays on."""
    rows = network_rows(hass, night)
    blocked = {r["ssid"] for r in rows if r["blocked"]}
    networks = tuple(s for s in config.networks if s not in blocked)
    fixed = VacationConfig(networks, config.ports, config.notify)
    if check_config(rows, [], fixed) is not None:
        guests = {r["ssid"] for r in rows if r["guest"]}
        networks = tuple(s for s in networks if s in guests)
    stay = {
        (p["entry_id"], p["key"]) for p in port_rows(hass, engine)[0] if p["blocked"]
    }
    ports = tuple(p for p in config.ports if (p.entry_id, p.key) not in stay)
    return VacationConfig(networks, ports, config.notify)


# --- requests ---------------------------------------------------------------------------


def _parts(request: web.Request, *, write: bool = False) -> tuple[Any, Any, bool]:
    night, admin = _night_engine(request, write=write)
    engine = async_get_vacation(request.app[KEY_HASS])
    if engine is None:
        raise RequestError(503, "internal")
    return engine, night, admin


def _until(value: Any) -> float | None:
    """A moment ahead of now, or None for "until I end it"."""
    if value is None:
        return None
    parsed = dt_util.parse_datetime(value) if isinstance(value, str) else None
    if parsed is None:
        raise RequestError(400, "invalid_request", field="until", reason="invalid")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_util.get_default_time_zone())
    at = parsed.timestamp()
    if not MIN_AHEAD_S <= at - time.time() <= MAX_AHEAD_S:
        raise RequestError(400, "invalid_request", field="until", reason="range")
    return at


_FIELDS: Final = {
    "networks": _checked("networks", clean_networks),
    "ports": _checked("ports", clean_ports),
    "notify": _checked("notify", clean_targets),
    "until": _until,
}


class _View(HomeAssistantView):
    requires_auth = True

    def _answer(self, request: web.Request, parts: tuple[Any, Any, bool]) -> Any:
        engine, night, admin = parts
        body = overview(
            request.app[KEY_HASS], engine, night, admin=admin, remote=request.remote
        )
        return self.json(body, headers=dict(NO_STORE))


def _guarded(handler: Any) -> Any:
    """Known refusals as they are, everything else a logged 500."""

    async def run(self: Any, request: web.Request) -> web.Response:
        try:
            return await handler(self, request)
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            _LOGGER.warning("Holiday mode request failed: %s", type(err).__name__)
            return error_response(RequestError(500, "internal"))

    return run


class VacationView(_View):
    """State, and for administrators everything that can be chosen."""

    url = URL
    name = "api:openwrt_router:vacation"

    @_guarded
    async def get(self, request: web.Request) -> web.Response:
        """Return what the card shows."""
        return self._answer(request, _parts(request))


class VacationStartView(_View):
    """Begin a holiday or change the running one (administrators only)."""

    url = f"{URL}/start"
    name = "api:openwrt_router:vacation:start"

    @_guarded
    async def post(self, request: web.Request) -> web.Response:
        """Check the choice, start, then answer like ``GET``."""
        parts = engine, night, _ = _parts(request, write=True)
        data = await read_body(
            request, _FIELDS, required=("networks", "ports", "notify", "until")
        )
        hass: HomeAssistant = request.app[KEY_HASS]
        ports, _option = port_rows(hass, engine)
        names = {(p["entry_id"], p["key"]): p["name"] for p in ports}
        config = VacationConfig(
            data["networks"],
            tuple(
                PortRef(p.entry_id, p.key, names[(p.entry_id, p.key)])
                for p in data["ports"]
                if (p.entry_id, p.key) in names
            ),
            data["notify"],
        )
        refused = check_config(network_rows(hass, night, request.remote), ports, config)
        if refused is not None:
            code, what = refused
            return self.json(
                {"message": "This has to stay on", "code": code, "names": what},
                409,
                headers=dict(NO_STORE),
            )
        await engine.async_begin(config, data["until"])
        return self._answer(request, parts)


class VacationStopView(_View):
    """Back home (administrators only)."""

    url = f"{URL}/stop"
    name = "api:openwrt_router:vacation:stop"

    @_guarded
    async def post(self, request: web.Request) -> web.Response:
        """End the holiday, then answer like ``GET``."""
        parts = _parts(request, write=True)
        parts[0].end()
        return self._answer(request, parts)


class VacationDismissView(_View):
    """Put the look back away (administrators only)."""

    url = f"{URL}/dismiss"
    name = "api:openwrt_router:vacation:dismiss"

    @_guarded
    async def post(self, request: web.Request) -> web.Response:
        """Forget the look back, then answer like ``GET``."""
        parts = _parts(request, write=True)
        parts[0].dismiss()
        return self._answer(request, parts)


class VacationTestView(_View):
    """Send a test message (administrators only)."""

    url = f"{URL}/test"
    name = "api:openwrt_router:vacation:test"

    @_guarded
    async def post(self, request: web.Request) -> web.Response:
        """``{"notify": [...]}``; ``{"ok": bool}``."""
        engine, _, _ = _parts(request, write=True)
        data = await read_body(
            request, {"notify": _FIELDS["notify"]}, required=("notify",)
        )
        known = {t["id"] for t in engine.targets()}
        ok = all(t in known for t in data["notify"]) and await engine.async_test(
            data["notify"]
        )
        return self.json({"ok": ok}, headers=dict(NO_STORE))


@callback
def async_register_vacation_views(hass: HomeAssistant) -> None:
    """Register the routes (called once per Home Assistant instance)."""
    if getattr(hass, "http", None) is None:
        return
    for view in (
        VacationView(),
        VacationStartView(),
        VacationStopView(),
        VacationDismissView(),
        VacationTestView(),
    ):
        hass.http.register_view(view)
