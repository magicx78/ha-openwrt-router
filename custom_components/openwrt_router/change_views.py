"""Routes of the list of changes (docs/changes.md), administrators only.

``GET /api/openwrt_router/changes`` reads memory only; ``POST …/undo`` takes
one row back and answers with the new list.
"""

from __future__ import annotations

import logging
from typing import Any, Final

from aiohttp import web
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from .change_log import ChangeError, ChangeLog, async_get_changes
from .security_views import NO_STORE, RequestError, error_response, read_body
from .topology_panel import _PANEL_VIEW_DISABLED_KEY

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_router/changes"


def _log(request: web.Request) -> tuple[ChangeLog, Any]:
    """Check the rights; the list and the administrator who asks."""
    hass: HomeAssistant = request.app[KEY_HASS]
    user = request.get(KEY_HASS_USER)
    if user is None or getattr(user, "is_admin", False) is not True:
        raise RequestError(403, "authorization_denied")
    if hass.data.get(_PANEL_VIEW_DISABLED_KEY):
        raise RequestError(410, "integration_not_loaded")
    log = async_get_changes(hass)
    if log is None:
        raise RequestError(503, "internal")
    return log, user


def _text(value: Any) -> str:
    if not isinstance(value, str) or not 0 < len(value) <= 64:
        raise RequestError(400, "invalid_request", field="id", reason="invalid")
    return value


def _flag(value: Any) -> bool:
    if not isinstance(value, bool):
        raise RequestError(400, "invalid_request", field="confirmed", reason="invalid")
    return value


def _failed(err: Exception) -> web.Response:
    _LOGGER.warning("Request for the changes failed: %s", type(err).__name__)
    return error_response(RequestError(500, "internal"))


class ChangesView(HomeAssistantView):
    """The list."""

    url = URL
    name = "api:openwrt_router:changes"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        """Return every row, newest first."""
        try:
            log, _ = _log(request)
            body = {"changes": await log.async_rows()}
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(err)
        return self.json(body, headers=dict(NO_STORE))


class ChangeUndoView(HomeAssistantView):
    """Take one change back."""

    url = f"{URL}/undo"
    name = "api:openwrt_router:changes:undo"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """``{"id", "confirmed"}``; the new list, or why nothing was done."""
        try:
            log, user = _log(request)
            data = await read_body(
                request, {"id": _text, "confirmed": _flag}, required=("id",)
            )
            context = Context(user_id=user.id)
            try:
                await log.async_undo(
                    data["id"], context, confirmed=data.get("confirmed", False)
                )
            except ChangeError as err:
                return self._refused(err.code)
            except HomeAssistantError as err:
                key = getattr(err, "translation_key", None)
                return self._refused(str(key or "action_failed"))
            body = {"changes": await log.async_rows()}
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(err)
        return self.json(body, headers=dict(NO_STORE))

    def _refused(self, code: str) -> web.Response:
        return self.json({"message": code, "code": code}, 409, headers=dict(NO_STORE))


@callback
def async_register_change_views(hass: HomeAssistant) -> None:
    """Register the routes (called once per Home Assistant instance)."""
    if getattr(hass, "http", None) is None:
        return
    for view in (ChangesView(), ChangeUndoView()):
        hass.http.register_view(view)
