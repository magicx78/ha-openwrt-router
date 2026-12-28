"""Replace a broken router: the HTTP routes of the panel (administrators only).

Base ``/api/openwrt_router/replace``:

``GET  ``            routers with their backups, the running or last replacement
``POST /preview``    ``{"old", "target", "ports"?}`` what would be taken over
``POST /start_file`` ``{"old"}`` the start file for a factory-new router
``POST /start``      ``{"preview_id"}`` carry out exactly that preview
``POST /undo``       take a finished replacement back
``POST /close``      done: delete the way back, or clear a failed run

No answer holds a password. A refusal is a 409 with the fixed ``code``.
"""

from __future__ import annotations

import base64
import logging
from typing import Any, ClassVar

from aiohttp import web
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.core import HomeAssistant, callback

from .replace_engine import ReplaceError, ReplaceRouter, async_get_replace_router
from .replace_model import valid_ports
from .security_views import NO_STORE, RequestError, error_response, read_body
from .topology_panel import _PANEL_VIEW_DISABLED_KEY

_LOGGER = logging.getLogger(__name__)

URL = "/api/openwrt_router/replace"
FILE_NAME = "openwrt-startdatei.tar.gz"


def _identifier(value: Any) -> str:
    if not isinstance(value, str) or not 0 < len(value) <= 64:
        raise RequestError(400, "invalid_request", reason="invalid")
    return value


def _ports(value: Any) -> dict[str, str | None]:
    if not valid_ports(value):
        raise RequestError(400, "invalid_request", field="ports", reason="invalid")
    return value


class _ReplaceView(HomeAssistantView):
    """Rights and errors of all routes."""

    requires_auth = True
    fields: ClassVar[dict[str, Any]] = {}
    required: ClassVar[tuple[str, ...]] = ()

    async def _answer(self, request: web.Request, *, body: bool) -> web.Response:
        hass: HomeAssistant = request.app[KEY_HASS]
        user = request.get(KEY_HASS_USER)
        try:
            if user is None or getattr(user, "is_admin", False) is not True:
                raise RequestError(403, "authorization_denied")
            engine = async_get_replace_router(hass)
            if engine is None or hass.data.get(_PANEL_VIEW_DISABLED_KEY):
                raise RequestError(410, "integration_not_loaded")
            data = (
                await read_body(request, self.fields, required=self.required)
                if body
                else {}
            )
            await engine.async_ready()
            answer = await self._act(engine, data, user.id)
            return self.json(
                engine.view() if answer is None else answer, headers=dict(NO_STORE)
            )
        except RequestError as err:
            return error_response(err)
        except ReplaceError as err:
            refusal = {"message": "The request was refused.", "code": err.reason}
            return self.json(refusal, 409, headers=dict(NO_STORE))
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            _LOGGER.warning("Replace request failed: %s", type(err).__name__)
            return error_response(RequestError(500, "internal"))

    async def _act(
        self, engine: ReplaceRouter, data: dict[str, Any], user_id: str
    ) -> dict[str, Any] | None:
        """What the route does; None answers with the state."""
        return None


class ReplaceStateView(_ReplaceView):
    """Routers, backups and the last run."""

    url = URL
    name = "api:openwrt_router:replace"

    async def get(self, request: web.Request) -> web.Response:
        """Return the state."""
        return await self._answer(request, body=False)


class _ReplacePost(_ReplaceView):
    async def post(self, request: web.Request) -> web.Response:
        """Act and answer."""
        return await self._answer(request, body=True)


class ReplacePreviewView(_ReplacePost):
    """What the new router would take over."""

    url = f"{URL}/preview"
    name = "api:openwrt_router:replace:preview"
    fields: ClassVar = {"old": _identifier, "target": _identifier, "ports": _ports}
    required = ("old", "target")

    async def _act(
        self, engine: ReplaceRouter, data: dict[str, Any], user_id: str
    ) -> dict[str, Any]:
        return await engine.async_preview(
            data["old"], data["target"], data.get("ports")
        )


class ReplaceStartFileView(_ReplacePost):
    """The start file, base64 in JSON like every other answer."""

    url = f"{URL}/start_file"
    name = "api:openwrt_router:replace:start_file"
    fields: ClassVar = {"old": _identifier}
    required = ("old",)

    async def _act(
        self, engine: ReplaceRouter, data: dict[str, Any], user_id: str
    ) -> dict[str, Any]:
        content = await engine.async_start_file(data["old"])
        return {"name": FILE_NAME, "content": base64.b64encode(content).decode()}


class ReplaceStartView(_ReplacePost):
    """Begin."""

    url = f"{URL}/start"
    name = "api:openwrt_router:replace:start"
    fields: ClassVar = {"preview_id": _identifier}
    required = ("preview_id",)

    async def _act(
        self, engine: ReplaceRouter, data: dict[str, Any], user_id: str
    ) -> None:
        engine.start(data["preview_id"], user_id)


class ReplaceUndoView(_ReplacePost):
    """Back to the state before."""

    url = f"{URL}/undo"
    name = "api:openwrt_router:replace:undo"

    async def _act(
        self, engine: ReplaceRouter, data: dict[str, Any], user_id: str
    ) -> None:
        engine.undo(user_id)


class ReplaceCloseView(_ReplacePost):
    """Everything works, or the result was read."""

    url = f"{URL}/close"
    name = "api:openwrt_router:replace:close"

    async def _act(
        self, engine: ReplaceRouter, data: dict[str, Any], user_id: str
    ) -> None:
        await engine.async_close()


@callback
def async_register_replace_views(hass: HomeAssistant) -> None:
    """Register the routes (called once per Home Assistant instance)."""
    if getattr(hass, "http", None) is None:
        return
    for view in (
        ReplaceStateView,
        ReplacePreviewView,
        ReplaceStartFileView,
        ReplaceStartView,
        ReplaceUndoView,
        ReplaceCloseView,
    ):
        hass.http.register_view(view())
