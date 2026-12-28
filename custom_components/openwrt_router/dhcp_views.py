"""DHCP: the HTTP routes of the panel (administrators only).

``GET  /api/openwrt_router/dhcp``: networks, devices, problems, last change;
``?refresh=1`` asks the routers again
``POST /api/openwrt_router/dhcp/preview`` ``{"change"}``: what it would do
``POST /api/openwrt_router/dhcp/change`` ``{"change", "hash", "confirmed"?}``
``POST /api/openwrt_router/dhcp/undo``: the last change
``POST /api/openwrt_router/dhcp/search``: who else hands out addresses
``POST /api/openwrt_router/dhcp/settings`` ``{"enabled"}``
``POST /api/openwrt_router/dhcp/dismiss`` clears a result

All but the preview answer with the body of GET. A refusal is a 409 with the
fixed ``code``. What a ``change`` may hold: ``dhcp_model.plan_change``.
"""

from __future__ import annotations

import logging
from typing import Any, Final

from aiohttp import web
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.core import HomeAssistant, callback

from .dhcp_engine import Dhcp, DhcpError, async_get_dhcp
from .security_views import NO_STORE, RequestError, error_response, read_body
from .topology_panel import _PANEL_VIEW_DISABLED_KEY

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_router/dhcp"
# What each kind of change may hold, besides ``kind``.
_FIELDS: Final = {
    "reserve": {"router", "interface", "mac", "ip", "name", "hostid"},
    "release": {"router", "mac", "section"},
    "pool": {"router", "interface", "first", "last", "lease_time", "dns"}
    | {"gateway", "options", "ra", "dhcpv6"},
    "server": {"router", "interface", "on"},
}


def _bad(field: str) -> RequestError:
    return RequestError(400, "invalid_request", field=field, reason="invalid")


def _change(value: Any) -> dict[str, Any]:
    """Known keys and simple values; the model checks what they say."""
    if not isinstance(value, dict) or value.get("kind") not in _FIELDS:
        raise _bad("change")
    if set(value) - {"kind"} - _FIELDS[value["kind"]]:
        raise _bad("change")
    for item in value.values():
        texts = item if isinstance(item, list) else [item]
        if len(texts) > 64 or not all(
            t is None or isinstance(t, bool) or (isinstance(t, str) and len(t) <= 256)
            for t in texts
        ):
            raise _bad("change")
    return value


def _hash(value: Any) -> str:
    if not isinstance(value, str) or len(value) != 32:
        raise _bad("hash")
    return value


def _flag(value: Any) -> bool:
    if not isinstance(value, bool):
        raise _bad("flag")
    return value


class _DhcpView(HomeAssistantView):
    """Rights and errors of all routes."""

    requires_auth = True

    async def _answer(self, request: web.Request) -> web.Response:
        hass: HomeAssistant = request.app[KEY_HASS]
        user = request.get(KEY_HASS_USER)
        try:
            if user is None or getattr(user, "is_admin", False) is not True:
                raise RequestError(403, "authorization_denied")
            engine = async_get_dhcp(hass)
            if engine is None or hass.data.get(_PANEL_VIEW_DISABLED_KEY):
                raise RequestError(410, "integration_not_loaded")
            body = await self._act(request, engine, user.id)
            if body is None:
                body = await engine.async_view()
            return self.json(body, headers=dict(NO_STORE))
        except RequestError as err:
            return error_response(err)
        except DhcpError as err:
            refusal = {"message": "The change was refused.", "code": err.reason}
            return self.json(refusal, 409, headers=dict(NO_STORE))
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            _LOGGER.warning("DHCP request failed: %s", type(err).__name__)
            return error_response(RequestError(500, "internal"))

    async def _act(
        self, request: web.Request, engine: Dhcp, user_id: str
    ) -> dict[str, Any] | None:
        """What the route does; its own answer, or None for the state."""
        raise NotImplementedError


class DhcpStateView(_DhcpView):
    """Networks, devices, problems and the last change."""

    url = URL
    name = "api:openwrt_router:dhcp"

    async def get(self, request: web.Request) -> web.Response:
        """Return the state."""
        return await self._answer(request)

    async def _act(
        self, request: web.Request, engine: Dhcp, user_id: str
    ) -> dict[str, Any] | None:
        return await engine.async_view(refresh=request.query.get("refresh") == "1")


class _DhcpPost(_DhcpView):
    async def post(self, request: web.Request) -> web.Response:
        """Do it and answer."""
        return await self._answer(request)


class DhcpPreviewView(_DhcpPost):
    """What a change would do."""

    url = f"{URL}/preview"
    name = "api:openwrt_router:dhcp:preview"

    async def _act(
        self, request: web.Request, engine: Dhcp, user_id: str
    ) -> dict[str, Any] | None:
        body = await read_body(request, {"change": _change}, required=("change",))
        return await engine.async_preview(body["change"])


class DhcpChangeView(_DhcpPost):
    """Begin a change."""

    url = f"{URL}/change"
    name = "api:openwrt_router:dhcp:change"

    async def _act(
        self, request: web.Request, engine: Dhcp, user_id: str
    ) -> dict[str, Any] | None:
        body = await read_body(
            request,
            {"change": _change, "hash": _hash, "confirmed": _flag},
            required=("change", "hash"),
        )
        await engine.async_start(
            body["change"],
            body["hash"],
            confirmed=body.get("confirmed", False),
            user_id=user_id,
        )
        return None


class DhcpUndoView(_DhcpPost):
    """Take the last change back."""

    url = f"{URL}/undo"
    name = "api:openwrt_router:dhcp:undo"

    async def _act(
        self, request: web.Request, engine: Dhcp, user_id: str
    ) -> dict[str, Any] | None:
        await engine.async_undo(user_id)
        return None


class DhcpSearchView(_DhcpPost):
    """Ask the networks who else hands out addresses."""

    url = f"{URL}/search"
    name = "api:openwrt_router:dhcp:search"

    async def _act(
        self, request: web.Request, engine: Dhcp, user_id: str
    ) -> dict[str, Any] | None:
        await engine.async_search()
        return None


class DhcpSettingsView(_DhcpPost):
    """The switch "Ändern erlauben"."""

    url = f"{URL}/settings"
    name = "api:openwrt_router:dhcp:settings"

    async def _act(
        self, request: web.Request, engine: Dhcp, user_id: str
    ) -> dict[str, Any] | None:
        body = await read_body(request, {"enabled": _flag}, required=("enabled",))
        await engine.async_set_enabled(body["enabled"])
        return None


class DhcpDismissView(_DhcpPost):
    """Clear the result."""

    url = f"{URL}/dismiss"
    name = "api:openwrt_router:dhcp:dismiss"

    async def _act(
        self, request: web.Request, engine: Dhcp, user_id: str
    ) -> dict[str, Any] | None:
        await engine.async_dismiss()
        return None


@callback
def async_register_dhcp_views(hass: HomeAssistant) -> None:
    """Register the routes (called once per Home Assistant instance)."""
    if getattr(hass, "http", None) is None:
        return
    for view in (
        DhcpStateView(),
        DhcpPreviewView(),
        DhcpChangeView(),
        DhcpUndoView(),
        DhcpSearchView(),
        DhcpSettingsView(),
        DhcpDismissView(),
    ):
        hass.http.register_view(view)
