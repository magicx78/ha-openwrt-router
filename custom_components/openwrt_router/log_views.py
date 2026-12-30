"""Routes of the log page (docs/log.md), administrators only.

``GET /api/openwrt_router/log`` one page of the list, ``GET``/``POST
…/settings`` the switches and the size, ``POST …/delete`` everything or one
device. No route calls a router.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any, Final

from aiohttp import web
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.core import HomeAssistant, callback

from .device_records import mac_key
from .log_query import MATCH_CHARS, QUERY_KEYS, async_log_page, parse_log_query
from .router_log_engine import SETTINGS, RouterLog, async_get_router_log
from .security_views import NO_STORE, RequestError, error_response, read_body
from .tm_query import QUERY_VALUE_MAX, QueryError
from .topology_panel import _PANEL_VIEW_DISABLED_KEY

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_router/log"


def _bad(field: str, reason: str = "invalid") -> RequestError:
    return RequestError(400, "invalid_request", field=field, reason=reason)


def _query(request: web.Request) -> dict[str, str]:
    found: dict[str, str] = {}
    for key, value in request.query.items():
        if key not in QUERY_KEYS:
            raise _bad("query", "unknown_key")
        if key in found:
            raise _bad(key, "repeated")
        if len(value) > (MATCH_CHARS if key == "match" else max(QUERY_VALUE_MAX, 400)):
            raise _bad(key, "too_long")
        found[key] = value
    return found


def _flag(value: Any) -> bool:
    if not isinstance(value, bool):
        raise _bad("body")
    return value


def _mac(value: Any) -> str:
    mac = mac_key(value)
    if mac is None:
        raise _bad("mac")
    return mac


class _LogBase(HomeAssistantView):
    requires_auth = True

    async def _answer(
        self,
        request: web.Request,
        work: Callable[[HomeAssistant, RouterLog], Awaitable[dict[str, Any]]],
    ) -> web.Response:
        """Rights first, then the work; errors as fixed codes."""
        try:
            hass: HomeAssistant = request.app[KEY_HASS]
            user = request.get(KEY_HASS_USER)
            if user is None or getattr(user, "is_admin", False) is not True:
                raise RequestError(403, "authorization_denied")
            if hass.data.get(_PANEL_VIEW_DISABLED_KEY):
                raise RequestError(410, "integration_not_loaded")
            log = async_get_router_log(hass)
            if log is None:
                raise RequestError(503, "not_running")
            body = await work(hass, log)
        except QueryError as err:
            return error_response(_bad(err.field, err.reason))
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - only the type: it may be a line
            _LOGGER.warning("Request for the log failed: %s", type(err).__name__)
            return error_response(RequestError(500, "internal"))
        return self.json(body, headers=dict(NO_STORE))


class LogView(_LogBase):
    """The list."""

    url = URL
    name = "api:openwrt_router:log"

    async def get(self, request: web.Request) -> web.Response:
        """One page, newest first."""

        async def work(hass: HomeAssistant, log: RouterLog) -> dict[str, Any]:
            now = time.time()
            query = parse_log_query(_query(request), now)
            body = await async_log_page(hass, query, now=now)
            return {**body, "recording": log.settings["enabled"]}

        return await self._answer(request, work)


class LogSettingsView(_LogBase):
    """Switches, size and age."""

    url = f"{URL}/settings"
    name = "api:openwrt_router:log:settings"

    async def get(self, request: web.Request) -> web.Response:
        """Read them."""

        async def work(_hass: HomeAssistant, log: RouterLog) -> dict[str, Any]:
            return await log.async_status()

        return await self._answer(request, work)

    async def post(self, request: web.Request) -> web.Response:
        """Change switches; the new state."""

        async def work(_hass: HomeAssistant, log: RouterLog) -> dict[str, Any]:
            changes = await read_body(request, dict.fromkeys(SETTINGS, _flag))
            if not changes:
                raise _bad("body", "empty")
            await log.async_set(changes)
            return await log.async_status()

        return await self._answer(request, work)


class LogDeleteView(_LogBase):
    """Delete everything, or what names one device."""

    url = f"{URL}/delete"
    name = "api:openwrt_router:log:delete"

    async def post(self, request: web.Request) -> web.Response:
        """``{"all": true}`` or ``{"mac": "…"}``; the new state."""

        async def work(_hass: HomeAssistant, log: RouterLog) -> dict[str, Any]:
            data = await read_body(request, {"all": _flag, "mac": _mac})
            if ("mac" in data) == (data.get("all") is True):
                raise _bad("body", "one_of")
            deleted = None
            if "mac" in data:
                deleted = await log.async_forget_device(data["mac"])
            else:
                await log.async_clear()
            return {**await log.async_status(), "deleted": deleted}

        return await self._answer(request, work)


@callback
def async_register_log_views(hass: HomeAssistant) -> None:
    """Register the routes (called once per Home Assistant instance)."""
    if getattr(hass, "http", None) is None:
        return
    for view in (LogView(), LogSettingsView(), LogDeleteView()):
        hass.http.register_view(view)
