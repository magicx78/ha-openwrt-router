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


def test_the_rf_routes_stay_read_only_and_the_tuning_routes_are_six():
    assert not any("scan" in v.url or "tuning" in v.url for v in rv.RF_VIEWS)
    assert [v.url for v in rv.TUNING_VIEWS] == [
        rv.BASE_URL + "/tuning",
        rv.BASE_URL + "/router_choice",
        rv.BASE_URL + "/neighbours/scan",
        rv.BASE_URL + "/tuning/automation",
        rv.BASE_URL + "/tuning/automation/width",
        rv.BASE_URL + "/tuning/automation/run",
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
        auto = res.data["automation"]
        assert auto["released"] is True and auto["writer"] is True
        assert auto["state"] == "off" and auto["enabled"] is False
        assert auto["can_switch"] is True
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


class _Store:
    async def async_load(self) -> Any:
        return None

    def async_delay_save(self, _func: Any, _delay: float) -> None:
        return None


async def test_only_an_admin_switches_the_automatic_and_starts_a_run(disk) -> None:  # noqa: F811
    from custom_components.openwrt_router import wifi_tune_engine as eng

    hass, _center, _c = await seeded()
    engine = eng.AutoChannel(hass, store=_Store())
    with patch.object(eng, "async_track_time_change"):
        await engine.async_start()
    runs: list[str] = []

    async def run(trigger: str, _context: Any = None) -> dict[str, Any]:
        runs.append(trigger)
        return {}

    engine.async_run = run  # type: ignore[method-assign]
    hass.async_create_task = lambda coro, _name=None: (
        coro.close() or runs.append("task")
    )
    path = "/tuning/automation"
    async with http(hass) as h:
        # before the store is read there is nothing to switch
        res = await h.call("post", path, user=ADMIN_ID, json={"enabled": True})
        assert res.status == 503
        hass.data[eng.DATA_KEY] = engine
        assert (await h.call("post", path, user=None)).status == 401
        res = await h.call("post", path, user=USER_ID, json={"enabled": True})
        assert res.status == 403 and engine.enabled is False
        for body in ({}, {"enabled": "yes"}, {"enabled": True, "x": 1}):
            assert (await h.call("post", path, user=ADMIN_ID, json=body)).status == 400
        assert engine.enabled is False
        # switched off: a run is not started
        res = await h.call("post", path + "/run", user=ADMIN_ID, json={})
        assert res.status == 200 and res.data["started"] is False and runs == []
        res = await h.call("post", path, user=ADMIN_ID, json={"enabled": True})
        assert res.status == 200 and res.data["state"] == "on"
        assert (await h.get("/tuning")).data["automation"]["state"] == "on"
        res = await h.call("post", path + "/run", user=USER_ID, json={})
        assert res.status == 403 and runs == []
        res = await h.call("post", path + "/run", user=ADMIN_ID, json={})
        assert res.status == 200 and res.data["started"] is True
        assert runs == ["task"]
        # the channel width has its own switch
        assert (await h.get("/tuning")).data["automation"]["narrow"] is True
        res = await h.call("post", path + "/width", user=USER_ID, json={"enabled": False})
        assert res.status == 403 and engine.narrow is True
        res = await h.call("post", path + "/width", user=ADMIN_ID, json={"enabled": False})
        assert res.status == 200 and res.data["narrow"] is False
        assert res.data["enabled"] is True and eng.narrow_allowed(hass) is False
        res = await h.call("post", path, user=ADMIN_ID, json={"enabled": False})
        assert res.data["state"] == "off"
