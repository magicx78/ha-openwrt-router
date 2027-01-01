"""Routes of the log page (docs/log.md), administrators only.

``GET /api/openwrt_router/log`` one page of the list, ``GET``/``POST
…/settings`` the switches and the size, ``POST …/delete`` everything or one
device. No route calls a router.

A change of the switches that is not on disk answers 507 with the code
``not_stored``, a reason and the state as it is now: a switch that could not
be stored is not switched on, and one that was switched off stays off but may
be on again after a restart. The page must never show such a change as done.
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
from .router_log_engine import (
    REFUSED_OFF,
    REFUSED_ON,
    SETTINGS,
    RouterLog,
    async_get_router_log,
)
from .security_views import NO_STORE, RequestError, error_response, read_body
from .tm_query import QUERY_VALUE_MAX, QueryError
from .topology_panel import _PANEL_VIEW_DISABLED_KEY

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_router/log"
NOT_STORED: Final = "not_stored"
NOT_STORED_STATUS: Final = 507
_NOT_STORED_MESSAGE: Final = {
    REFUSED_ON: "Not switched on: the setting could not be stored",
    REFUSED_OFF: "Switched off, but not stored: it may be on again after a restart",
}


class _NotStored(Exception):
    """A change of the switches is not on disk; carries the state as it is."""

    def __init__(self, reason: str, state: dict[str, Any]) -> None:
        super().__init__(reason)
        self.reason = reason
        self.state = state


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
        except _NotStored as err:
            return self.json(
                {
                    "message": _NOT_STORED_MESSAGE[err.reason],
                    "code": NOT_STORED,
                    "details": {"reason": err.reason},
                    "state": err.state,
                },
                NOT_STORED_STATUS,
                headers=dict(NO_STORE),
            )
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
            refused = await log.async_set(changes)
            state = await log.async_status()
            if refused is not None:
                raise _NotStored(refused, state)
            return state

        return await self._answer(request, work)


class LogDeleteView(_LogBase):
    """Delete everything, or what names one device."""

    url = f"{URL}/delete"
    name = "api:openwrt_router:log:delete"

    async def post(self, request: web.Request) -> web.Response:
        """``{"all": true}`` or ``{"mac": "…"}``; the new state.

        ``complete`` is False when rows may be left that nobody can match to
        the device any more (the key they were written with is lost).
        """

        async def work(_hass: HomeAssistant, log: RouterLog) -> dict[str, Any]:
            data = await read_body(request, {"all": _flag, "mac": _mac})
            if ("mac" in data) == (data.get("all") is True):
                raise _bad("body", "one_of")
            deleted = None
            if "mac" in data:
                deleted = await log.async_forget_device(data["mac"])
            else:
                await log.async_clear()
            state = await log.async_status()
            return {
                **state,
                "deleted": deleted,
                "complete": deleted is None or state["unmapped_until"] is None,
            }

        return await self._answer(request, work)


@callback
def async_register_log_views(hass: HomeAssistant) -> None:
    """Register the routes (called once per Home Assistant instance)."""
    if getattr(hass, "http", None) is None:
        return
    for view in (LogView(), LogSettingsView(), LogDeleteView()):
        hass.http.register_view(view)
