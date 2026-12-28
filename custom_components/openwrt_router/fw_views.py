"""Firewall: the HTTP routes of the panel (administrators only).

``GET  /api/openwrt_router/firewall``: every router, the last change;
``?refresh=1`` asks the routers again, ``?status=1`` only the running change.
``POST …/firewall/settings`` ``{"enabled"?, "roles"?}``
``POST …/firewall/preview`` ``{"routers", "ops"}``: what a change would do
``POST …/firewall/apply`` ``{"token", "title"?}`` tries a previewed change
``POST …/firewall/decide`` ``{"run", "keep"}``
``POST …/firewall/undo``, ``…/firewall/dismiss``

A refusal is a 409 with the fixed ``code``.
"""

from __future__ import annotations

import logging
from typing import Any

from aiohttp import web
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.core import Context, HomeAssistant, callback

from .fw_engine import Firewall, FirewallError, async_get_firewall
from .fw_model import CHOOSABLE, MAX_OPS
from .security_views import NO_STORE, RequestError, error_response, read_body
from .topology_panel import _PANEL_VIEW_DISABLED_KEY

_LOGGER = logging.getLogger(__name__)

URL = "/api/openwrt_router/firewall"
_MAX_ROUTERS = 64


def _bad(field: str) -> RequestError:
    return RequestError(400, "invalid_request", field=field, reason="invalid")


def _flag(field: str) -> Any:
    def check(value: Any) -> bool:
        if not isinstance(value, bool):
            raise _bad(field)
        return value

    return check


def _word(field: str) -> Any:
    def check(value: Any) -> str:
        if not isinstance(value, str) or not 0 < len(value) <= 64:
            raise _bad(field)
        return value

    return check


def _title(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 200 or not value.isprintable():
        raise _bad("title")
    return value


def _roles(value: Any) -> dict[str, str | None]:
    if not isinstance(value, dict) or len(value) > 64:
        raise _bad("roles")
    for zone, role in value.items():
        if not 0 < len(zone) <= 32 or (role is not None and role not in CHOOSABLE):
            raise _bad("roles")
    return value


def _routers(value: Any) -> list[str]:
    if not isinstance(value, list) or not 0 < len(value) <= _MAX_ROUTERS:
        raise _bad("routers")
    if not all(isinstance(v, str) and 0 < len(v) <= 64 for v in value):
        raise _bad("routers")
    return value


def _ops(value: Any) -> list[dict[str, Any]]:
    """Only the shape; fw_model checks every value."""
    if not isinstance(value, list) or not 0 < len(value) <= MAX_OPS:
        raise _bad("ops")
    if not all(isinstance(op, dict) and isinstance(op.get("op"), str) for op in value):
        raise _bad("ops")
    return value


class _FirewallView(HomeAssistantView):
    """Rights and errors of all routes."""

    requires_auth = True

    async def _answer(self, request: web.Request) -> web.Response:
        hass: HomeAssistant = request.app[KEY_HASS]
        user = request.get(KEY_HASS_USER)
        try:
            if user is None or getattr(user, "is_admin", False) is not True:
                raise RequestError(403, "authorization_denied")
            engine = async_get_firewall(hass)
            if engine is None or hass.data.get(_PANEL_VIEW_DISABLED_KEY):
                raise RequestError(410, "integration_not_loaded")
            body = await self._act(request, engine, Context(user_id=user.id))
            return self.json(body, headers=dict(NO_STORE))
        except RequestError as err:
            return error_response(err)
        except FirewallError as err:
            body = {"message": "The change was refused.", "code": err.reason}
            return self.json(body, 409, headers=dict(NO_STORE))
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            _LOGGER.warning("Firewall request failed: %s", type(err).__name__)
            return error_response(RequestError(500, "internal"))

    async def _act(
        self, request: web.Request, engine: Firewall, context: Context
    ) -> dict[str, Any]:
        """What the route does; its answer."""
        raise NotImplementedError


class FirewallStateView(_FirewallView):
    """All routers and the last change."""

    url = URL
    name = "api:openwrt_router:firewall"

    async def get(self, request: web.Request) -> web.Response:
        """Return the state."""
        return await self._answer(request)

    async def _act(
        self, request: web.Request, engine: Firewall, context: Context
    ) -> dict[str, Any]:
        if request.query.get("status") == "1":
            return engine.status()
        return await engine.async_view(refresh=request.query.get("refresh") == "1")


class _Post(_FirewallView):
    async def post(self, request: web.Request) -> web.Response:
        """Do it and return the answer."""
        return await self._answer(request)


class FirewallSettingsView(_Post):
    """Allow changes; say what a network is for."""

    url = f"{URL}/settings"
    name = "api:openwrt_router:firewall:settings"

    async def _act(
        self, request: web.Request, engine: Firewall, context: Context
    ) -> dict[str, Any]:
        fields = {"enabled": _flag("enabled"), "roles": _roles}
        await engine.async_settings(**await read_body(request, fields))
        return await engine.async_view()


class FirewallPreviewView(_Post):
    """What a change would do. Changes nothing."""

    url = f"{URL}/preview"
    name = "api:openwrt_router:firewall:preview"

    async def _act(
        self, request: web.Request, engine: Firewall, context: Context
    ) -> dict[str, Any]:
        fields = {"routers": _routers, "ops": _ops}
        body = await read_body(
            request, fields, required=("routers", "ops"), max_depth=5
        )
        return await engine.async_preview(body["routers"], body["ops"])


class FirewallApplyView(_Post):
    """Try a previewed change."""

    url = f"{URL}/apply"
    name = "api:openwrt_router:firewall:apply"

    async def _act(
        self, request: web.Request, engine: Firewall, context: Context
    ) -> dict[str, Any]:
        fields = {"token": _word("token"), "title": _title}
        body = await read_body(request, fields, required=("token",))
        engine.start(body["token"], context, body.get("title", ""))
        return engine.status()


class FirewallDecideView(_Post):
    """Keep the change on trial, or take it back."""

    url = f"{URL}/decide"
    name = "api:openwrt_router:firewall:decide"

    async def _act(
        self, request: web.Request, engine: Firewall, context: Context
    ) -> dict[str, Any]:
        fields = {"run": _word("run"), "keep": _flag("keep")}
        body = await read_body(request, fields, required=("run", "keep"))
        engine.decide(body["run"], body["keep"])
        return engine.status()


class FirewallUndoView(_Post):
    """Try the rules from before the last change."""

    url = f"{URL}/undo"
    name = "api:openwrt_router:firewall:undo"

    async def _act(
        self, request: web.Request, engine: Firewall, context: Context
    ) -> dict[str, Any]:
        await read_body(request, {})
        await engine.async_undo(context)
        return engine.status()


class FirewallDismissView(_Post):
    """Clear the result."""

    url = f"{URL}/dismiss"
    name = "api:openwrt_router:firewall:dismiss"

    async def _act(
        self, request: web.Request, engine: Firewall, context: Context
    ) -> dict[str, Any]:
        await read_body(request, {})
        await engine.async_dismiss()
        return engine.status()


@callback
def async_register_firewall_views(hass: HomeAssistant) -> None:
    """Register the routes (called once per Home Assistant instance)."""
    if getattr(hass, "http", None) is None:
        return
    for view in (
        FirewallStateView,
        FirewallSettingsView,
        FirewallPreviewView,
        FirewallApplyView,
        FirewallDecideView,
        FirewallUndoView,
        FirewallDismissView,
    ):
        hass.http.register_view(view())
