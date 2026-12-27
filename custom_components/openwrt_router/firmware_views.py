"""Firmware updates: the HTTP routes of the panel (administrators only).

``GET  /api/openwrt_router/firmware``: routers, the check and the run.
``POST /api/openwrt_router/firmware/check`` ``{"routers": [entry id], "backup"}``;
     with ``"prepare": true`` it installs ``owut`` where it is missing
``POST /api/openwrt_router/firmware/start`` ``{"approval_id"}``
``POST /api/openwrt_router/firmware/stop`` ``{"dismiss": true}`` clears an old result

Each answers with the same body as GET. A refusal is a 409 with the fixed
``code``; while :data:`firmware_engine.FIRMWARE_RELEASED` is False that is
``not_released`` for every POST and nothing is sent to a router.
"""

from __future__ import annotations

import logging
from typing import Any

from aiohttp import web
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.core import HomeAssistant, callback

from .core_models import Actor, ActorKind
from .firmware_engine import MODULE, FirmwareError, FirmwareUpdater, async_get_updater
from .security_views import NO_STORE, RequestError, error_response, read_body
from .topology_panel import _PANEL_VIEW_DISABLED_KEY

_LOGGER = logging.getLogger(__name__)

URL = "/api/openwrt_router/firmware"
_MAX_ROUTERS = 64


def _routers(value: Any) -> list[str]:
    if (
        not isinstance(value, list)
        or not 0 < len(value) <= _MAX_ROUTERS
        or not all(isinstance(v, str) and 0 < len(v) <= 64 for v in value)
    ):
        raise RequestError(400, "invalid_request", field="routers", reason="invalid")
    return value


def _flag(value: Any) -> bool:
    if not isinstance(value, bool):
        raise RequestError(400, "invalid_request", field="body", reason="not_a_bool")
    return value


def _text(value: Any) -> str:
    if not isinstance(value, str) or not 0 < len(value) <= 64:
        raise RequestError(400, "invalid_request", field="approval_id")
    return value


class _FirmwareView(HomeAssistantView):
    """Rights and errors of all four routes."""

    requires_auth = True

    async def _answer(self, request: web.Request) -> web.Response:
        hass: HomeAssistant = request.app[KEY_HASS]
        user = request.get(KEY_HASS_USER)
        try:
            if user is None or getattr(user, "is_admin", False) is not True:
                raise RequestError(403, "authorization_denied")
            if hass.data.get(_PANEL_VIEW_DISABLED_KEY):
                raise RequestError(410, "integration_not_loaded")
            updater = await async_get_updater(hass)
            actor = Actor(kind=ActorKind.USER, user_id=user.id, module=MODULE)
            await self._act(request, updater, actor)
            return self.json(updater.view(), headers=dict(NO_STORE))
        except RequestError as err:
            return error_response(err)
        except FirmwareError as err:
            body = {"message": "The update was refused.", "code": err.reason}
            return self.json(body, 409, headers=dict(NO_STORE))
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            _LOGGER.warning("Firmware request failed: %s", type(err).__name__)
            return error_response(RequestError(500, "internal"))

    async def _act(
        self, request: web.Request, updater: FirmwareUpdater, actor: Actor
    ) -> None:
        """What the route does before it answers with the state."""


class FirmwareView(_FirmwareView):
    """Routers, check and run."""

    url = URL
    name = "api:openwrt_router:firmware"

    async def get(self, request: web.Request) -> web.Response:
        """Return the state."""
        return await self._answer(request)


class FirmwareCheckView(_FirmwareView):
    """Step 1: may these routers be updated? Changes nothing without ``prepare``."""

    url = f"{URL}/check"
    name = "api:openwrt_router:firmware:check"

    async def post(self, request: web.Request) -> web.Response:
        """Start the check in the background."""
        return await self._answer(request)

    async def _act(
        self, request: web.Request, updater: FirmwareUpdater, actor: Actor
    ) -> None:
        body = await read_body(
            request,
            {"routers": _routers, "backup": _flag, "prepare": _flag},
            required=("routers", "backup"),
        )
        updater.start_check(
            body["routers"],
            body["backup"],
            actor,
            prepare=body.get("prepare", False),
        )


class FirmwareStartView(_FirmwareView):
    """Step 2: the administrator agreed to what the check showed."""

    url = f"{URL}/start"
    name = "api:openwrt_router:firmware:start"

    async def post(self, request: web.Request) -> web.Response:
        """Redeem the approval and start the run."""
        return await self._answer(request)

    async def _act(
        self, request: web.Request, updater: FirmwareUpdater, actor: Actor
    ) -> None:
        body = await read_body(
            request, {"approval_id": _text}, required=("approval_id",)
        )
        await updater.async_start(body["approval_id"], actor)


class FirmwareStopView(_FirmwareView):
    """Drop the check, or end the run before the next image is written."""

    url = f"{URL}/stop"
    name = "api:openwrt_router:firmware:stop"

    async def post(self, request: web.Request) -> web.Response:
        """Ask for the stop."""
        return await self._answer(request)

    async def _act(
        self, request: web.Request, updater: FirmwareUpdater, actor: Actor
    ) -> None:
        body = await read_body(request, {"dismiss": _flag})
        if body.get("dismiss"):
            await updater.async_dismiss()
        else:
            updater.stop()


@callback
def async_register_firmware_views(hass: HomeAssistant) -> None:
    """Register the routes (called once per Home Assistant instance)."""
    if getattr(hass, "http", None) is None:
        return
    for view in (
        FirmwareView(),
        FirmwareCheckView(),
        FirmwareStartView(),
        FirmwareStopView(),
    ):
        hass.http.register_view(view)
