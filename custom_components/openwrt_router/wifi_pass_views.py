"""Wi-Fi password: the HTTP routes of the panel (administrators only).

``GET  /api/openwrt_router/wifi_password``: networks, the running or last change.
``POST /api/openwrt_router/wifi_password/change`` ``{"ssid", "password", "skip"?}``
``POST /api/openwrt_router/wifi_password/dismiss`` clears a result
``POST /api/openwrt_router/wifi_password/current`` ``{"ssid"}``: the present
password, the only answer that holds one
``POST /api/openwrt_router/wifi_password/compare`` ``{"ssid", "password"}``:
whether that is the present password already

The first three answer with the same body. A refusal is a 409 with the fixed
``code``. The last two only read; they are POST so that no address holds a name
or a password.
"""

from __future__ import annotations

import logging
from typing import Any

from aiohttp import web
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.core import HomeAssistant, callback

from .security_views import NO_STORE, RequestError, error_response, read_body
from .topology_panel import _PANEL_VIEW_DISABLED_KEY
from .wifi_pass_engine import WifiPassword, WifiPasswordError, async_get_wifi_password

_LOGGER = logging.getLogger(__name__)

URL = "/api/openwrt_router/wifi_password"
_MAX_ROUTERS = 64


def _ssid(value: Any) -> str:
    if not isinstance(value, str) or not 0 < len(value.encode(errors="replace")) <= 32:
        raise RequestError(400, "invalid_request", field="ssid", reason="invalid")
    return value


def _password(value: Any) -> str:
    """Only the kind here; the engine checks the rules. Never echoed."""
    if not isinstance(value, str) or len(value) > 128:
        raise RequestError(400, "invalid_request", field="password", reason="invalid")
    return value


def _skip(value: Any) -> list[str]:
    if (
        not isinstance(value, list)
        or len(value) > _MAX_ROUTERS
        or not all(isinstance(v, str) and 0 < len(v) <= 64 for v in value)
    ):
        raise RequestError(400, "invalid_request", field="skip", reason="invalid")
    return value


class _WifiPasswordView(HomeAssistantView):
    """Rights and errors of all routes."""

    requires_auth = True

    async def _answer(self, request: web.Request) -> web.Response:
        hass: HomeAssistant = request.app[KEY_HASS]
        user = request.get(KEY_HASS_USER)
        try:
            if user is None or getattr(user, "is_admin", False) is not True:
                raise RequestError(403, "authorization_denied")
            engine = async_get_wifi_password(hass)
            if engine is None or hass.data.get(_PANEL_VIEW_DISABLED_KEY):
                raise RequestError(410, "integration_not_loaded")
            body = await self._act(request, engine, user.id)
            if body is None:
                body = engine.view()
            return self.json(body, headers=dict(NO_STORE))
        except RequestError as err:
            return error_response(err)
        except WifiPasswordError as err:
            body = {"message": "The change was refused.", "code": err.reason}
            return self.json(body, 409, headers=dict(NO_STORE))
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            _LOGGER.warning("Wi-Fi password request failed: %s", type(err).__name__)
            return error_response(RequestError(500, "internal"))

    async def _act(
        self, request: web.Request, engine: WifiPassword, user_id: str
    ) -> dict[str, Any] | None:
        """What the route does; its answer, or None for the state."""
        return None


class WifiPasswordStateView(_WifiPasswordView):
    """Networks and the last change."""

    url = URL
    name = "api:openwrt_router:wifi_password"

    async def get(self, request: web.Request) -> web.Response:
        """Return the state."""
        return await self._answer(request)


class WifiPasswordChangeView(_WifiPasswordView):
    """Begin a change."""

    url = f"{URL}/change"
    name = "api:openwrt_router:wifi_password:change"

    async def post(self, request: web.Request) -> web.Response:
        """Check the request and start in the background."""
        return await self._answer(request)

    async def _act(
        self, request: web.Request, engine: WifiPassword, user_id: str
    ) -> None:
        body = await read_body(
            request,
            {"ssid": _ssid, "password": _password, "skip": _skip},
            required=("ssid", "password"),
        )
        engine.start(body["ssid"], body["password"], body.get("skip", []), user_id)


class WifiPasswordDismissView(_WifiPasswordView):
    """Clear the result."""

    url = f"{URL}/dismiss"
    name = "api:openwrt_router:wifi_password:dismiss"

    async def post(self, request: web.Request) -> web.Response:
        """Forget the last change."""
        return await self._answer(request)

    async def _act(
        self, request: web.Request, engine: WifiPassword, user_id: str
    ) -> None:
        await engine.async_dismiss()


class WifiPasswordCurrentView(_WifiPasswordView):
    """Show the present password."""

    url = f"{URL}/current"
    name = "api:openwrt_router:wifi_password:current"

    async def post(self, request: web.Request) -> web.Response:
        """Read it from the routers."""
        return await self._answer(request)

    async def _act(
        self, request: web.Request, engine: WifiPassword, user_id: str
    ) -> dict[str, Any]:
        body = await read_body(request, {"ssid": _ssid}, required=("ssid",))
        return await engine.async_current(body["ssid"], user_id)


class WifiPasswordCompareView(_WifiPasswordView):
    """Say whether a typed password is the present one."""

    url = f"{URL}/compare"
    name = "api:openwrt_router:wifi_password:compare"

    async def post(self, request: web.Request) -> web.Response:
        """Compare; the answer holds no password."""
        return await self._answer(request)

    async def _act(
        self, request: web.Request, engine: WifiPassword, user_id: str
    ) -> dict[str, Any]:
        body = await read_body(
            request,
            {"ssid": _ssid, "password": _password},
            required=("ssid", "password"),
        )
        return await engine.async_compare(body["ssid"], body["password"])


@callback
def async_register_wifi_password_views(hass: HomeAssistant) -> None:
    """Register the routes (called once per Home Assistant instance)."""
    if getattr(hass, "http", None) is None:
        return
    for view in (
        WifiPasswordStateView(),
        WifiPasswordChangeView(),
        WifiPasswordDismissView(),
        WifiPasswordCurrentView(),
        WifiPasswordCompareView(),
    ):
        hass.http.register_view(view)
