"""The router positions of the topology, saved for everyone.

An administrator moves the router cards and saves the arrangement; every
browser without an arrangement of its own shows it. One store of Home
Assistant, no router call.

``GET /api/openwrt_router/layout`` for everyone who may see the panel,
``POST`` for administrators: ``{"offsets": {<node id>: {"x", "y"}}}``; an
empty object puts every card back to its place.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping
from typing import Any, Final

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DATA_PANEL_LAYOUT, PANEL_LAYOUT_STORE_KEY
from .security_views import NO_STORE, RequestError, error_response, read_body
from .usage_views import _check

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_router/layout"
STORE_VERSION: Final = 1
MAX_NODES: Final = 50
ID_MAX: Final = 128
LIMIT: Final = 20_000  # logical pixels, as in nodeOffsets.ts


def _pixels(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if not math.isfinite(value) or abs(value) > LIMIT:
        return None
    return round(value)


def _offset(node_id: Any, raw: Any) -> dict[str, int] | None:
    """One checked position, or None."""
    if not isinstance(node_id, str) or not 0 < len(node_id) <= ID_MAX:
        return None
    if not isinstance(raw, Mapping) or set(raw) != {"x", "y"}:
        return None
    x, y = _pixels(raw["x"]), _pixels(raw["y"])
    return None if x is None or y is None else {"x": x, "y": y}


def clean_offsets(raw: Any) -> dict[str, dict[str, int]]:
    """All positions, checked; one bad value refuses the request."""
    if not isinstance(raw, Mapping):
        raise RequestError(400, "invalid_request", field="offsets", reason="invalid")
    if len(raw) > MAX_NODES:
        raise RequestError(400, "invalid_request", field="offsets", reason="too_many")
    out: dict[str, dict[str, int]] = {}
    for node_id, value in raw.items():
        if (offset := _offset(node_id, value)) is None:
            raise RequestError(
                400, "invalid_request", field="offsets", reason="invalid"
            )
        if offset["x"] or offset["y"]:
            out[node_id] = offset
    return out


class PanelLayout:
    """The saved arrangement of this Home Assistant instance."""

    def __init__(self, hass: HomeAssistant, *, store: Any = None) -> None:
        self._store = store or Store(hass, STORE_VERSION, PANEL_LAYOUT_STORE_KEY)
        self.offsets: dict[str, dict[str, int]] = {}
        self.loaded = False

    async def async_load(self) -> None:
        """Read the store; an unusable position is left out."""
        raw = await self._store.async_load()
        items = raw.get("offsets") if isinstance(raw, Mapping) else None
        for node_id, value in (items if isinstance(items, Mapping) else {}).items():
            if (offset := _offset(node_id, value)) is not None:
                self.offsets[node_id] = offset
        self.loaded = True

    async def async_save(self, offsets: dict[str, dict[str, int]]) -> None:
        """Keep this arrangement for everyone."""
        await self._store.async_save({"offsets": offsets})
        self.offsets = offsets


def _failed(err: Exception) -> web.Response:
    _LOGGER.warning("Panel layout request failed: %s", type(err).__name__)
    return error_response(RequestError(500, "internal"))


class PanelLayoutView(HomeAssistantView):
    """Read and save the arrangement of the router cards."""

    url = URL
    name = "api:openwrt_router:layout"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        """``{"offsets"}``: empty as long as nobody saved one."""
        try:
            layout = _layout(_check(request))
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(err)
        return self.json({"offsets": layout.offsets}, headers=dict(NO_STORE))

    async def post(self, request: web.Request) -> web.Response:
        """Save the arrangement for everyone (administrators only)."""
        try:
            layout = _layout(_check(request, write=True))
            body = await read_body(
                request, {"offsets": clean_offsets}, required=("offsets",)
            )
            await layout.async_save(body["offsets"])
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(err)
        return self.json({"offsets": layout.offsets}, headers=dict(NO_STORE))


def _layout(hass: HomeAssistant) -> PanelLayout:
    layout = hass.data.get(DATA_PANEL_LAYOUT)
    if not isinstance(layout, PanelLayout) or not layout.loaded:
        raise RequestError(503, "not_running")
    return layout


async def async_setup_panel_layout(hass: HomeAssistant) -> None:
    """Read the store and register the route, once per Home Assistant."""
    if DATA_PANEL_LAYOUT in hass.data:
        return
    layout = hass.data[DATA_PANEL_LAYOUT] = PanelLayout(hass)
    if getattr(hass, "http", None) is not None:
        hass.http.register_view(PanelLayoutView())
    await layout.async_load()
