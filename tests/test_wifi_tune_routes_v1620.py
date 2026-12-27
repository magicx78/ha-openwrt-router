"""Routes of the fleet Wi-Fi tuning (1.62.0): who may read, who may scan."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_testkit import ADMIN_ID, USER_ID
from homeassistant.helpers.http import KEY_HASS
from test_rf_views import Http, _auth_middleware, disk, seeded  # noqa: F401

from custom_components.openwrt_router import rf_views as rv


@asynccontextmanager
async def http(hass: Any) -> AsyncIterator[Http]:
    app = web.Application(middlewares=[_auth_middleware(hass)])
    app[KEY_HASS] = hass
    for view_class in rv.TUNING_VIEWS:
        view_class().register(hass, app, app.router)
    async with TestClient(TestServer(app)) as test_client:
        yield Http(test_client)


def test_the_rf_routes_stay_read_only_and_the_tuning_routes_are_two():
    assert not any("scan" in v.url or "tuning" in v.url for v in rv.RF_VIEWS)
    assert [v.url for v in rv.TUNING_VIEWS] == [
        rv.BASE_URL + "/tuning",
        rv.BASE_URL + "/neighbours/scan",
    ]
    assert all(v.requires_auth is True for v in rv.TUNING_VIEWS)
    for method in ("post", "put", "patch", "delete"):
        assert not hasattr(rv.RfTuningView, method)
    for method in ("get", "put", "patch", "delete"):
        assert not hasattr(rv.RfNeighbourScanView, method)


async def test_tuning_is_read_like_the_channel_plan(disk) -> None:  # noqa: F811
    hass, _center, _c = await seeded()
    async with http(hass) as h:
        assert (await h.get("/tuning", user=None)).status == 401
        assert (await h.get("/tuning", user=USER_ID)).status == 403
        res = await h.get("/tuning")
        assert res.status == 200
        assert res.data["automation"] == {
            "released": False,
            "writer": False,
            "state": "locked",
        }
        assert res.data["can_scan"] is True
        assert res.data["neighbours"]["scan"]["running"] is False
        assert (await h.get("/tuning", params={"x": "1"})).status == 400


async def test_only_an_admin_starts_a_scan(disk) -> None:  # noqa: F811
    hass, _center, _c = await seeded()
    with patch(
        "custom_components.openwrt_router.wifi_scan.async_start_scan",
        return_value={"started": True, "reason": None},
    ) as start:
        async with http(hass) as h:
            assert (await h.call("post", "/neighbours/scan", user=None)).status == 401
            res = await h.call("post", "/neighbours/scan", user=USER_ID, json={})
            assert res.status == 403
            start.assert_not_called()
            assert (await h.get("/neighbours/scan")).status == 405
            res = await h.call("post", "/neighbours/scan", user=ADMIN_ID, json={})
            assert res.status == 200 and res.data["started"] is True
            start.assert_called_once()
            assert start.call_args.kwargs == {"is_admin": True}
