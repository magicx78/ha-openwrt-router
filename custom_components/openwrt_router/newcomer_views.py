"""New devices: the routes of the panel, administrators only.

``GET /api/openwrt_router/new_devices`` lists them with settings,
``POST …/settings`` saves those, ``POST …/decide`` allows, refuses or takes a
decision back, ``POST …/test`` sends a message to the chosen phones.

Only "block" and its way back reach a router, and only through the internet
pause. A device cannot block itself; when the asking device is not in the list
of devices (over the internet or a VPN) the panel has to confirm it.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, Final

from aiohttp import web
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.core import Context, HomeAssistant, callback

from .device_records import async_get_device_records
from .newcomer_engine import NewcomerError, Newcomers, async_get_newcomers
from .newcomer_model import OPEN, Item
from .oui import lookup_vendor
from .pause_views import is_paused
from .security_views import NO_STORE, RequestError, error_response, read_body
from .usage_views import _check

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_router/new_devices"
_STATUS: Final = {"not_found": 404, "invalid_name": 400}


def _row(
    hass: HomeAssistant, engine: Newcomers, item: Item, remote: str | None
) -> dict[str, Any]:
    records = async_get_device_records(hass)
    here = engine.here.get(item.mac)
    row: dict[str, Any] = {
        "id": item.id,
        "state": item.state,
        "name": engine.name_of(item),
        "named": bool(records and records.name_of(item.mac)),
        "vendor": lookup_vendor(item.mac),
        "mac": item.mac,
        "ip": item.ip,
        "private": item.private,
        "link": item.link,
        "router": item.router,
        "ssid": item.ssid,
        "first": round(item.first),
        "last": round(item.last),
        "decided": None if item.decided is None else round(item.decided),
        "here": here is not None,
        "own": here is not None and remote is not None and here.ip == remote,
        "like_blocked": item.like_blocked,
        "guess": None,
        # what the router confirmed, only for a device held off the internet
        "internet_off": is_paused(hass, item.mac) if item.paused else False,
    }
    if item.guess and item.state == OPEN:
        row["guess"] = (
            records.name_of(item.guess) if records else None
        ) or item.hostname
    return row


async def overview(
    hass: HomeAssistant, engine: Newcomers, remote: str | None
) -> dict[str, Any]:
    """Body of ``GET``."""
    engine.look()  # who is here right now, from memory
    phones = []
    for phone in engine.phones_offered():
        user = await hass.auth.async_get_user(phone["user"])
        if user is not None and user.is_active and user.is_admin:
            phones.append(
                {
                    "id": phone["id"],
                    "name": phone["name"],
                    "chosen": phone["id"] in engine.phones,
                }
            )
    rows = [_row(hass, engine, i, remote) for i in engine.book.items.values()]
    rows.sort(key=lambda r: (r["state"] != OPEN, -r["first"]))
    return {
        "enabled": engine.enabled,
        "strict": engine.strict,
        "phones": phones,
        "can_block": engine.can_block(),
        "devices": rows,
    }


def _flag(field: str) -> Callable[[Any], bool]:
    def check(value: Any) -> bool:
        if not isinstance(value, bool):
            raise RequestError(400, "invalid_request", field=field, reason="not_a_bool")
        return value

    return check


def _string(field: str, limit: int) -> Callable[[Any], str]:
    def check(value: Any) -> str:
        if not isinstance(value, str) or len(value) > limit:
            raise RequestError(400, "invalid_request", field=field, reason="invalid")
        return value

    return check


def _phones(value: Any) -> list[str]:
    if (
        not isinstance(value, list)
        or len(value) > 20
        or not all(isinstance(v, str) for v in value)
    ):
        raise RequestError(400, "invalid_request", field="phones", reason="invalid")
    return value


class _NewcomerView(HomeAssistantView):
    """Rights, errors and the answer, the same for all routes."""

    requires_auth = True

    async def _work(self, request: web.Request, engine: Newcomers) -> Any:
        """The route's own part; None: answer with the overview."""

    async def _answer(self, request: web.Request) -> web.Response:
        try:
            # Also reading: the list has the addresses of strangers.
            hass = _check(request, write=True)
            if (engine := async_get_newcomers(hass)) is None:
                raise RequestError(503, "not_running")
            body = await self._work(request, engine)
            if body is None:
                body = await overview(hass, engine, request.remote)
        except RequestError as err:
            return error_response(err)
        except NewcomerError as err:
            return self.json(
                {"message": f"Refused: {err.code}", "code": err.code},
                _STATUS.get(err.code, 409),
                headers=dict(NO_STORE),
            )
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            _LOGGER.warning("New devices request failed: %s", type(err).__name__)
            return error_response(RequestError(500, "internal"))
        return self.json(body, headers=dict(NO_STORE))


class NewcomersView(_NewcomerView):
    """The list and the settings."""

    url = URL
    name = "api:openwrt_router:new_devices"

    async def get(self, request: web.Request) -> web.Response:
        """Return what the card shows."""
        return await self._answer(request)


class NewcomersSettingsView(_NewcomerView):
    """Switch on or off, choose the phones."""

    url = f"{URL}/settings"
    name = "api:openwrt_router:new_devices:settings"

    async def post(self, request: web.Request) -> web.Response:
        """``{enabled, strict, phones}``, then answer like ``GET``."""
        return await self._answer(request)

    async def _work(self, request: web.Request, engine: Newcomers) -> Any:
        data = await read_body(
            request,
            {"enabled": _flag("enabled"), "strict": _flag("strict"), "phones": _phones},
            required=("enabled", "strict", "phones"),
        )
        hass: HomeAssistant = request.app[KEY_HASS]
        allowed = {p["id"] for p in (await overview(hass, engine, None))["phones"]}
        data["phones"] = [p for p in data["phones"] if p in allowed]
        engine.async_configure(**data)


class NewcomersDecideView(_NewcomerView):
    """Allow, guest network, refuse, or take it back."""

    url = f"{URL}/decide"
    name = "api:openwrt_router:new_devices:decide"

    async def post(self, request: web.Request) -> web.Response:
        """``{id, decision, name?, same?, not_mine?}``, then like ``GET``."""
        return await self._answer(request)

    async def _work(self, request: web.Request, engine: Newcomers) -> Any:
        data = await read_body(
            request,
            {
                "id": _string("id", 64),
                "decision": _string("decision", 16),
                "name": _string("name", 200),
                "same": _flag("same"),
                "not_mine": _flag("not_mine"),
            },
            required=("id", "decision"),
        )
        item_id, decision = data["id"], data["decision"]
        context = Context(user_id=str(getattr(request.get(KEY_HASS_USER), "id", "")))
        if decision == "allow":
            await engine.async_allow(
                item_id, context, name=data.get("name"), same=data.get("same", False)
            )
        elif decision == "guest":
            await engine.async_guest(item_id, context)
        elif decision == "block":
            self._not_oneself(request, engine, item_id, data.get("not_mine", False))
            await engine.async_block(item_id, context)
        elif decision == "open":
            await engine.async_reopen(item_id, context)
        else:
            raise RequestError(
                400, "invalid_request", field="decision", reason="invalid"
            )
        await engine.async_clear_message(item_id)

    @staticmethod
    def _not_oneself(
        request: web.Request, engine: Newcomers, item_id: str, sure: bool
    ) -> None:
        item = engine.book.items.get(item_id)
        engine.look()
        asking = [m for m, s in engine.here.items() if s.ip == request.remote]
        if item is not None and item.mac in asking:
            raise NewcomerError("own_device")
        # Without the pause it is only a note, which harms nobody.
        if not asking and not sure and engine.can_block():
            raise NewcomerError("confirm_required")


class NewcomersTestView(_NewcomerView):
    """Send a message to try the phones."""

    url = f"{URL}/test"
    name = "api:openwrt_router:new_devices:test"

    async def post(self, request: web.Request) -> web.Response:
        """``{}`` -> ``{"sent": number of phones}``."""
        return await self._answer(request)

    async def _work(self, request: web.Request, engine: Newcomers) -> Any:
        await read_body(request, {})
        return {"sent": await engine.async_test()}


@callback
def async_register_newcomer_views(hass: HomeAssistant) -> None:
    """Register the routes (called once per Home Assistant instance)."""
    if getattr(hass, "http", None) is None:
        return
    for view in (
        NewcomersView(),
        NewcomersSettingsView(),
        NewcomersDecideView(),
        NewcomersTestView(),
    ):
        hass.http.register_view(view)
