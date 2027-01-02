"""Routes of the log page (docs/log.md), administrators only.

``GET /api/openwrt_router/log`` one page of the list, ``GET``/``POST
…/settings`` the switches and the size, ``POST …/delete`` everything or one
device. No route calls a router.

A change of the switches that is not on disk answers 507 with the code
``not_stored``, a reason and the state as it is now: a switch that could not
be stored is not switched on, and one that was switched off stays off but may
be on again after a restart. When the yes may be in the file although it was
not given, the code is ``on_unclear``: off now, unknown after a restart. The
page must never show such a change as done.

A deletion that cannot be confirmed answers 507 as well, with the code
``files_left`` (something is still there) or ``may_return`` (gone, but a
restart would read it from the router again), the state and what did go.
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
    FILES_LEFT,
    MAY_RETURN,
    REFUSED_OFF,
    REFUSED_ON,
    REFUSED_UNCLEAR,
    SETTINGS,
    DeleteUnproven,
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
    REFUSED_UNCLEAR: "Not switched on, but it may be on after a restart",
    REFUSED_OFF: "Switched off, but not stored: it may be on again after a restart",
}


_NOT_DELETED_MESSAGE: Final = {
    FILES_LEFT: "Not everything could be deleted",
    MAY_RETURN: "Deleted, but it may come back after a restart",
}


class _Refused(Exception):
    """Not done, or not on disk; carries the whole answer with the state as it is."""

    def __init__(self, body: dict[str, Any]) -> None:
        super().__init__(body["code"])
        self.body = body


def _not_stored(reason: str, state: dict[str, Any]) -> _Refused:
    return _Refused(
        {
            "message": _NOT_STORED_MESSAGE[reason],
            # A code of its own: the page reads only the code of an error.
            "code": reason if reason == REFUSED_UNCLEAR else NOT_STORED,
            "details": {"reason": reason},
            "state": state,
        }
    )


def _not_deleted(reason: str, state: dict[str, Any], deleted: int | None) -> _Refused:
    return _Refused(
        {
            "message": _NOT_DELETED_MESSAGE[reason],
            "code": reason,
            "deleted": deleted,
            "complete": False,
            "state": state,
        }
    )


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
        except _Refused as err:
            return self.json(err.body, NOT_STORED_STATUS, headers=dict(NO_STORE))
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
                raise _not_stored(refused, state)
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
            deleted = why = None
            try:
                if "mac" in data:
                    deleted = await log.async_forget_device(data["mac"])
                else:
                    why = await log.async_clear()
            except DeleteUnproven as err:
                why, deleted = err.reason, err.gone
            state = await log.async_status()
            if why is not None:
                raise _not_deleted(why, state, deleted)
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
