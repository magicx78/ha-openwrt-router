"""Router positions saved for everyone: store, rights and checks."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_testkit import ADMIN_ID, USER_ID, make_hass
from homeassistant.helpers.http import KEY_HASS
from test_traffic_views import _auth_middleware, users

from custom_components.openwrt_router import panel_layout as pl
from custom_components.openwrt_router.const import DATA_PANEL_LAYOUT
from custom_components.openwrt_router.topology_panel import _PANEL_ACCESS_KEY

ADMIN = {"X-Test-User": ADMIN_ID}
USER = {"X-Test-User": USER_ID}


def fake_store(stored: Any = None) -> Any:
    return SimpleNamespace(
        async_load=AsyncMock(return_value=stored), async_save=AsyncMock()
    )


@pytest.fixture
async def client():
    hass = make_hass([])
    users(hass)
    layout = hass.data[DATA_PANEL_LAYOUT] = pl.PanelLayout(hass, store=fake_store())
    await layout.async_load()
    app = web.Application(middlewares=[_auth_middleware(hass)])
    app[KEY_HASS] = hass
    pl.PanelLayoutView().register(hass, app, app.router)
    async with TestClient(TestServer(app)) as test_client:
        test_client.hass = hass
        test_client.layout = layout
        yield test_client


async def test_an_administrator_saves_and_everyone_reads(client) -> None:
    body = {"offsets": {"gw": {"x": 40.4, "y": -10}, "ap": {"x": 0, "y": 0}}}
    assert (await client.post(pl.URL, json=body, headers=USER)).status == 403
    assert (await client.get(pl.URL, headers=USER)).status == 403
    answer = await client.post(pl.URL, json=body, headers=ADMIN)
    assert answer.status == 200
    saved = {"offsets": {"gw": {"x": 40, "y": -10}}}
    assert await answer.json() == saved
    client.layout._store.async_save.assert_awaited_once_with(saved)

    client.hass.data[_PANEL_ACCESS_KEY] = {"e1": True}
    assert await (await client.get(pl.URL, headers=USER)).json() == saved
    assert (await client.post(pl.URL, json=body, headers=USER)).status == 403

    await client.post(pl.URL, json={"offsets": {}}, headers=ADMIN)
    assert client.layout.offsets == {}


@pytest.mark.parametrize(
    "offsets",
    [
        None,
        [],
        {"gw": {"x": 1}},
        {"gw": {"x": 1, "y": True}},
        {"gw": {"x": 1, "y": 20_001}},
        {"gw": {"x": 1, "y": 1, "z": 1}},
        {"": {"x": 1, "y": 1}},
        {"g" * 129: {"x": 1, "y": 1}},
        {str(i): {"x": 1, "y": 1} for i in range(51)},
    ],
)
async def test_bad_positions_change_nothing(client, offsets: Any) -> None:
    client.layout.offsets = {"gw": {"x": 5, "y": 5}}
    answer = await client.post(pl.URL, json={"offsets": offsets}, headers=ADMIN)
    assert answer.status == 400
    assert client.layout.offsets == {"gw": {"x": 5, "y": 5}}


async def test_not_read_yet_is_a_503(client) -> None:
    client.layout.loaded = False
    assert (await client.get(pl.URL, headers=ADMIN)).status == 503


async def test_a_failed_write_keeps_the_old_arrangement(client) -> None:
    client.layout._store.async_save.side_effect = OSError
    body = {"offsets": {"gw": {"x": 1, "y": 1}}}
    assert (await client.post(pl.URL, json=body, headers=ADMIN)).status == 500
    assert client.layout.offsets == {}


async def test_unusable_stored_positions_are_left_out() -> None:
    stored = {"offsets": {"gw": {"x": 3, "y": 4}, "ap": {"x": "a", "y": 1}}}
    layout = pl.PanelLayout(SimpleNamespace(), store=fake_store(stored))
    await layout.async_load()
    assert layout.offsets == {"gw": {"x": 3, "y": 4}}
