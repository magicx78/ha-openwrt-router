"""What only the household knows, for the printed emergency sheet.

The panel builds the sheet (docs/emergency-sheet.md); the routers and their
order come from its snapshot. This store keeps the rest: where each device
stands, where the modem is, whom to call. No router call, and there is no
field for a password or a customer number: those are blanks on the paper.

``GET /api/openwrt_router/emergency_sheet`` for everyone who may see the
panel, ``POST`` for administrators: all of :data:`FIELDS`, it replaces what
was stored.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any, Final

from aiohttp import web
from homeassistant.components.http import KEY_HASS_USER, HomeAssistantView
from homeassistant.config_entries import SOURCE_IGNORE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.storage import Store

from .const import DATA_EMERGENCY_SHEET, DOMAIN, EMERGENCY_SHEET_STORE_KEY
from .device_lookup import device_for_entry
from .security_views import NO_STORE, RequestError, error_response, read_body
from .usage_views import _check

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_router/emergency_sheet"
STORE_VERSION: Final = 1
TEXT_MAX: Final = 60
MAX_PLACES: Final = 50
ID_MAX: Final = 128
TEXTS: Final = (
    "modem_place",
    "provider",
    "provider_phone",
    "helper",
    "helper_phone",
)


def _line(value: Any) -> str | None:
    """A text in one line, possibly empty; None if unusable."""
    if not isinstance(value, str):
        return None
    text = " ".join("".join(c if c.isprintable() else " " for c in value).split())
    return text if len(text) <= TEXT_MAX else None


def _invalid(field: str) -> RequestError:
    return RequestError(400, "invalid_request", field=field, reason="invalid")


def _text(field: str) -> Any:
    def check(value: Any) -> str:
        if (text := _line(value)) is None:
            raise _invalid(field)
        return text

    return check


def _flag(value: Any) -> bool:
    if not isinstance(value, bool):
        raise _invalid("no_modem")
    return value


def _places(value: Any) -> dict[str, str]:
    """Config entry id -> place; an empty place is left out."""
    if not isinstance(value, Mapping) or len(value) > MAX_PLACES:
        raise _invalid("places")
    out: dict[str, str] = {}
    for key, raw in value.items():
        text = _line(raw)
        if not isinstance(key, str) or not 0 < len(key) <= ID_MAX or text is None:
            raise _invalid("places")
        if text:
            out[key] = text
    return out


FIELDS: Final = {
    "places": _places,
    "no_modem": _flag,
    **{field: _text(field) for field in TEXTS},
}


def empty_notes() -> dict[str, Any]:
    """Nothing entered yet."""
    return {"places": {}, "no_modem": False, **dict.fromkeys(TEXTS, "")}


class EmergencySheet:
    """The entries of this Home Assistant instance."""

    def __init__(self, hass: HomeAssistant, *, store: Any = None) -> None:
        self._store = store or Store(hass, STORE_VERSION, EMERGENCY_SHEET_STORE_KEY)
        self.notes = empty_notes()
        self.loaded = False

    async def async_load(self) -> None:
        """Read the store; an unusable field stays empty."""
        raw = await self._store.async_load()
        for field, check in FIELDS.items():
            if isinstance(raw, Mapping) and field in raw:
                try:
                    self.notes[field] = check(raw[field])
                except RequestError:
                    _LOGGER.warning("Emergency sheet: stored %s is unusable", field)
        self.loaded = True

    async def async_save(self, notes: dict[str, Any]) -> None:
        """Replace the entries."""
        await self._store.async_save(notes)
        self.notes = notes


def areas(hass: HomeAssistant) -> dict[str, str]:
    """Config entry id -> the room Home Assistant has for the router or switch."""
    devices, rooms = dr.async_get(hass), ar.async_get(hass)
    out: dict[str, str] = {}
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.disabled_by is not None or entry.source == SOURCE_IGNORE:
            continue
        device = device_for_entry(devices, entry.entry_id)
        area_id = getattr(device, "area_id", None)
        area = rooms.async_get_area(area_id) if area_id else None
        if area is not None:
            out[entry.entry_id] = area.name
    return out


def _sheet(hass: HomeAssistant) -> EmergencySheet:
    sheet = hass.data.get(DATA_EMERGENCY_SHEET)
    if not isinstance(sheet, EmergencySheet) or not sheet.loaded:
        raise RequestError(503, "not_running")
    return sheet


class EmergencySheetView(HomeAssistantView):
    """Read and save the entries."""

    url = URL
    name = "api:openwrt_router:emergency_sheet"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        """``{"notes", "areas", "can_edit"}``; memory only."""
        return await self._answer(request, write=False)

    async def post(self, request: web.Request) -> web.Response:
        """Replace the entries (administrators only)."""
        return await self._answer(request, write=True)

    async def _answer(self, request: web.Request, *, write: bool) -> web.Response:
        try:
            hass = _check(request, write=write)
            sheet = _sheet(hass)
            if write:
                await sheet.async_save(
                    await read_body(request, FIELDS, required=tuple(FIELDS))
                )
            body = {
                "notes": sheet.notes,
                "areas": areas(hass),
                "can_edit": request[KEY_HASS_USER].is_admin is True,
            }
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            _LOGGER.warning("Emergency sheet request failed: %s", type(err).__name__)
            return error_response(RequestError(500, "internal"))
        return self.json(body, headers=dict(NO_STORE))


async def async_setup_emergency_sheet(hass: HomeAssistant) -> None:
    """Read the store and register the route, once per Home Assistant."""
    if DATA_EMERGENCY_SHEET in hass.data:
        return
    sheet = hass.data[DATA_EMERGENCY_SHEET] = EmergencySheet(hass)
    if getattr(hass, "http", None) is not None:
        hass.http.register_view(EmergencySheetView())
    await sheet.async_load()
