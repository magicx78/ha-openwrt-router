"""Entries of the emergency sheet: store, rights, checks and rooms."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_testkit import ADMIN_ID, USER_ID, make_hass
from homeassistant.helpers.http import KEY_HASS
from test_traffic_views import _auth_middleware, users

from custom_components.openwrt_router import emergency_sheet as es
from custom_components.openwrt_router.const import DATA_EMERGENCY_SHEET
from custom_components.openwrt_router.topology_panel import _PANEL_ACCESS_KEY

ADMIN = {"X-Test-User": ADMIN_ID}
USER = {"X-Test-User": USER_ID}
NOTES = {
    "places": {"e1": "Flur"},
    "no_modem": False,
    "modem_place": "Keller",
    "provider": "Beispiel-Netz",
    "provider_phone": "0800 0000000",
    "helper": "Alex Beispiel",
    "helper_phone": "",
}


def fake_store(stored: Any = None) -> Any:
    return SimpleNamespace(
        async_load=AsyncMock(return_value=stored), async_save=AsyncMock()
    )


@pytest.fixture
async def client():
    hass = make_hass([])
    users(hass)
    sheet = es.EmergencySheet(hass, store=fake_store())
    hass.data[DATA_EMERGENCY_SHEET] = sheet
    await sheet.async_load()
    app = web.Application(middlewares=[_auth_middleware(hass)])
    app[KEY_HASS] = hass
    es.EmergencySheetView().register(hass, app, app.router)
    with patch.object(es, "areas", return_value={"e1": "Büro"}):
        async with TestClient(TestServer(app)) as test_client:
            test_client.hass = hass
            test_client.sheet = sheet
            yield test_client


async def test_an_administrator_saves_and_panel_users_read(client) -> None:
    assert (await client.post(es.URL, json=NOTES, headers=USER)).status == 403
    assert (await client.get(es.URL, headers=USER)).status == 403
    answer = await client.post(es.URL, json=NOTES, headers=ADMIN)
    assert answer.status == 200
    assert await answer.json() == {
        "notes": NOTES,
        "areas": {"e1": "Büro"},
        "can_edit": True,
    }
    client.sheet._store.async_save.assert_awaited_once_with(NOTES)

    client.hass.data[_PANEL_ACCESS_KEY] = {"e1": True}
    answer = await client.get(es.URL, headers=USER)
    assert answer.headers["Cache-Control"] == "no-store"
    assert (await answer.json())["can_edit"] is False
    assert (await client.post(es.URL, json=NOTES, headers=USER)).status == 403


async def test_texts_become_one_line_and_empty_places_go(client) -> None:
    body = {**NOTES, "helper": " Alex\n Beispiel ", "places": {"e1": " ", "e2": "Bad"}}
    answer = await client.post(es.URL, json=body, headers=ADMIN)
    notes = (await answer.json())["notes"]
    assert notes["helper"] == "Alex Beispiel"
    assert notes["places"] == {"e2": "Bad"}


@pytest.mark.parametrize(
    "change",
    [
        {"places": []},
        {"places": {"": "x"}},
        {"places": {"e1": 1}},
        {"places": {str(i): "x" for i in range(51)}},
        {"no_modem": "yes"},
        {"provider": "x" * 61},
        {"helper": None},
        {"password": "x"},
    ],
)
async def test_bad_entries_change_nothing(client, change: dict[str, Any]) -> None:
    answer = await client.post(es.URL, json={**NOTES, **change}, headers=ADMIN)
    assert answer.status == 400
    assert client.sheet.notes == es.empty_notes()
    client.sheet._store.async_save.assert_not_awaited()


async def test_a_missing_field_is_refused(client) -> None:
    answer = await client.post(es.URL, json={"places": {}}, headers=ADMIN)
    assert answer.status == 400


async def test_a_failed_write_keeps_the_old_entries(client) -> None:
    client.sheet._store.async_save.side_effect = OSError
    assert (await client.post(es.URL, json=NOTES, headers=ADMIN)).status == 500
    assert client.sheet.notes == es.empty_notes()


async def test_not_read_yet_is_a_503(client) -> None:
    client.sheet.loaded = False
    assert (await client.get(es.URL, headers=ADMIN)).status == 503


async def test_an_unusable_stored_field_stays_empty() -> None:
    stored = {**NOTES, "provider": 5, "places": {"e1": "Flur"}}
    sheet = es.EmergencySheet(SimpleNamespace(), store=fake_store(stored))
    await sheet.async_load()
    assert sheet.notes == {**NOTES, "provider": ""}


def test_rooms_come_from_home_assistant() -> None:
    entries = [
        SimpleNamespace(entry_id="e1", disabled_by=None, source="user"),
        SimpleNamespace(entry_id="e2", disabled_by=None, source="user"),
        SimpleNamespace(entry_id="e3", disabled_by="user", source="user"),
    ]
    hass = SimpleNamespace(
        config_entries=SimpleNamespace(async_entries=lambda _domain: entries)
    )
    rooms = SimpleNamespace(
        async_get_area=lambda _id: SimpleNamespace(name="Dachboden")
    )
    found = {"e1": "roof", "e2": None, "e3": "roof"}
    with (
        patch.object(es.dr, "async_get"),
        patch.object(es.ar, "async_get", return_value=rooms),
        patch.object(
            es,
            "device_for_entry",
            side_effect=lambda _reg, eid: SimpleNamespace(area_id=found[eid]),
        ),
    ):
        assert es.areas(hass) == {"e1": "Dachboden"}
