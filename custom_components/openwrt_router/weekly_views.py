"""Weekly report: the HTTP routes of the panel.

``GET /api/openwrt_router/weekly`` for everyone who may see the panel,
``POST /api/openwrt_router/weekly/settings`` (``{"notify": bool}``) for
administrators. Checks and errors as in the sister routes (``tm_views``):
403 without rights, 410 while the panel view is disabled, 503 until the
store is read; a failure is a 500 whose log line names the type only.
"""

from __future__ import annotations

import logging
from typing import Any

from aiohttp import web
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.core import HomeAssistant, callback

from .device_records import async_get_device_records
from .security_views import NO_STORE, RequestError, error_response, read_body
from .topology_panel import _PANEL_VIEW_DISABLED_KEY, _panel_open_to_all
from .weekly_engine import WeeklyReport, async_get_weekly_report

_LOGGER = logging.getLogger(__name__)

URL = "/api/openwrt_router/weekly"


def _engine(request: web.Request, *, write: bool = False) -> WeeklyReport:
    """Check the rights, then return the running recorder."""
    hass: HomeAssistant = request.app[KEY_HASS]
    user = request.get(KEY_HASS_USER)
    admin = user is not None and getattr(user, "is_admin", False) is True
    if user is None or (not admin and (write or not _panel_open_to_all(hass))):
        raise RequestError(403, "authorization_denied")
    if hass.data.get(_PANEL_VIEW_DISABLED_KEY):
        raise RequestError(410, "integration_not_loaded")
    engine = async_get_weekly_report(hass)
    if engine is None:
        raise RequestError(503, "not_running")
    return engine


def _bool(value: Any) -> bool:
    if not isinstance(value, bool):
        raise RequestError(400, "invalid_request", field="notify", reason="not_a_bool")
    return value


def _failed(err: Exception) -> web.Response:
    _LOGGER.warning("Weekly report request failed: %s", type(err).__name__)
    return error_response(RequestError(500, "internal"))


def _with_names(hass: HomeAssistant, body: dict[str, Any]) -> dict[str, Any]:
    """New devices under the name they have today; stored reports stay as is."""
    records = async_get_device_records(hass)
    if records is None:
        return body

    def renamed(report: dict[str, Any]) -> dict[str, Any]:
        new = report["new_devices"]
        items = [
            {**d, "name": records.name_of(d.get("mac")) or d.get("name")}
            for d in new["items"]
        ]
        return {**report, "new_devices": {**new, "items": items}}

    return {
        **body,
        "current": renamed(body["current"]),
        "reports": [renamed(r) for r in body["reports"]],
    }


class WeeklyReportView(HomeAssistantView):
    """The running week and the stored reports."""

    url = URL
    name = "api:openwrt_router:weekly"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        """Return everything the panel shows."""
        try:
            body = _with_names(request.app[KEY_HASS], _engine(request).view())
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(err)
        return self.json(body, headers=dict(NO_STORE))


class WeeklyReportSettingsView(HomeAssistantView):
    """The notification switch (administrators only)."""

    url = f"{URL}/settings"
    name = "api:openwrt_router:weekly:settings"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """Switch the notification on or off."""
        try:
            engine = _engine(request, write=True)
            data = await read_body(request, {"notify": _bool}, required=("notify",))
            engine.set_notify(data["notify"])
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(err)
        return self.json({"notify": engine.notify}, headers=dict(NO_STORE))


@callback
def async_register_weekly_views(hass: HomeAssistant) -> None:
    """Register both routes (called once per Home Assistant instance)."""
    if getattr(hass, "http", None) is None:
        return
    hass.http.register_view(WeeklyReportView())
    hass.http.register_view(WeeklyReportSettingsView())
