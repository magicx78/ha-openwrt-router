"""Internet usage in plain terms: comparison, cause, collecting and routes.

The traffic engine is the real one on FakeDisks with FakeCoordinator polls
(as in ``test_traffic_engine``); no router, no network. MACs are locally
administered, names are invented.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta, tzinfo
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_testkit import ADMIN_ID, USER_ID, FakeDisks, add_users, drain
from core_testkit import make_hass as core_make_hass
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.http import KEY_HASS
from homeassistant.util import dt as dt_util
from test_traffic_engine import (
    KEY,
    MAC1,
    MAC2,
    RID,
    _reset_pending,  # noqa: F401 - autouse fixture
    enabled,
    poll_data,
    start,
    station,
)
from test_traffic_views import _auth_middleware, users

from custom_components.openwrt_router import usage_model as um
from custom_components.openwrt_router import usage_views as uv
from custom_components.openwrt_router import weekly_engine as we
from custom_components.openwrt_router.const import (
    DATA_WEEKLY_REPORT,
    OPTION_TRAFFIC_ENABLED,
    OPTION_TRAFFIC_HISTORY_PROFILE,
)
from custom_components.openwrt_router.topology_panel import (
    _PANEL_ACCESS_KEY,
    _PANEL_VIEW_DISABLED_KEY,
)

GB = 1_000_000_000
TODAY = date(2026, 12, 27)


def ledger(
    amounts: list[float], today: float | None, *, up: float = GB, wan: float = um.DAY
) -> dict[str, Any]:
    """Days before ``TODAY`` (oldest first) and today, download in GB."""
    days = {}
    values = [*amounts, today]
    for back, value in zip(range(len(values) - 1, -1, -1), values, strict=True):
        if value is None:
            continue
        days[(TODAY - timedelta(days=back)).isoformat()] = {
            "routers": {"gw": {"wan": wan, "rx": value * GB, "tx": up}}
        }
    return days


def judged(days: dict[str, Any], gateways: tuple[str, ...] = ("gw",)) -> dict[str, Any]:
    return um.day_usage(um.day_rows(days, gateways, TODAY, UTC))


# --- is it usual? ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("past", "today", "state"),
    [
        ([20] * 4, 500, "learning"),  # too few days: never "usual", never "more"
        ([20] * 5, 21, "usual"),
        ([20] * 5, 0.1, "usual"),  # the morning: nothing to report yet
        ([20] * 5, 31, "more"),
        ([20, 20, 60, 20, 20], 50, "usual"),  # was as high only days ago
        ([20, 20, 60, 20, 20], 61, "more"),
        ([1] * 7, 5, "usual"),  # five times a tiny amount is still little
        ([1] * 7, 7, "more"),
    ],
)
def test_today_against_the_days_before(past: list, today: float, state: str) -> None:
    assert judged(ledger(past, today))["down"]["state"] == state


def test_upload_is_judged_on_its_own() -> None:
    days = ledger([20] * 6, 20)
    days[TODAY.isoformat()]["routers"]["gw"]["tx"] = 4 * GB
    day = judged(days)
    assert (day["down"]["state"], day["up"]["state"]) == ("usual", "more")
    assert um.verdict(day, []) == {
        "state": "more",
        "reason": "day",
        "directions": ["up"],
    }


def test_incomplete_days_do_not_count_and_missing_ones_are_not_zero() -> None:
    day = judged(ledger([20] * 6, 21, wan=um.DAY / 2))
    assert day["down"] == {
        "state": "learning",
        "days": 0,
        "median": None,
        "highest": None,
        "limit": None,
    }
    day = judged(ledger([20] * 6, None))
    assert day["down"]["state"] == "unmeasured"
    assert day["days"][-1]["down"] is None
    assert um.verdict(day, [])["state"] == "unmeasured"
    assert um.verdict(None, [])["state"] == "unmeasured"


BERLIN = ZoneInfo("Europe/Berlin")


@pytest.mark.parametrize(
    ("day", "zone", "seconds", "complete"),
    [
        (date(2026, 3, 29), BERLIN, 19 * 3600, True),  # 23 hours
        (date(2026, 10, 25), BERLIN, 19.5 * 3600, False),  # 25 hours
        (date(2026, 10, 25), BERLIN, 20 * 3600, True),  # exactly 80 %
        (date(2026, 10, 25), BERLIN, 20 * 3600 - 1, False),
        (date(2026, 12, 20), BERLIN, 0.8 * um.DAY, True),
        (date(2026, 12, 20), BERLIN, 0.8 * um.DAY - 1, False),
        (date(2026, 3, 29), UTC, 19 * 3600, False),  # no clock change there
        (date(2026, 10, 25), UTC, 19.5 * 3600, True),
    ],
)
def test_a_day_is_as_long_as_it_is_at_home(
    day: date, zone: tzinfo, seconds: float, complete: bool
) -> None:
    days = {day.isoformat(): {"routers": {"gw": {"wan": seconds, "rx": 3, "tx": 1}}}}
    rows = um.day_rows(days, ["gw"], day + timedelta(days=1), zone)
    assert rows[-2]["complete"] is complete
    assert um.day_usage(rows)["down"]["days"] == int(complete)
    # the running day is never complete, one router short is not either
    assert um.day_rows(days, ["gw"], day, zone)[-1]["complete"] is False
    days[day.isoformat()]["routers"]["gw2"] = {"wan": 3600, "rx": 1, "tx": 1}
    rows = um.day_rows(days, ["gw", "gw2"], day + timedelta(days=1), zone)
    assert rows[-2]["complete"] is False


@pytest.mark.parametrize(("zone", "days"), [("Europe/Berlin", 1), ("UTC", 0)])
async def test_the_days_of_home_assistants_time_zone_count(
    disks: FakeDisks, monkeypatch: pytest.MonkeyPatch, zone: str, days: int
) -> None:
    """Both answers, the route's and the event's, ask for the same day length."""
    monkeypatch.setattr(
        uv.dt_util, "get_default_time_zone", lambda: ZoneInfo(zone)
    )
    now = datetime(2026, 3, 30, 12, tzinfo=ZoneInfo(zone))
    monkeypatch.setattr(uv.dt_util, "now", lambda: now)
    hass = core_make_hass()
    _engine, coord = await start(hass)
    with_entry(hass, coord)
    gateway(coord, 1, [station(MAC1, 1, 1)], 100.0)
    record = {"routers": {"e1": {"wan": 19 * 3600, "rx": 3, "tx": 1}}}
    report = we.WeeklyReport(hass, store=MagicMock())
    report.loaded = True
    report.ledger.days = {"2026-03-29": record}
    hass.data[DATA_WEEKLY_REPORT] = report
    assert uv.usage(hass)["day"]["down"]["days"] == days
    asked = []
    monkeypatch.setattr(
        uv, "day_rows", lambda *args: asked.append(args) or um.day_rows(*args)
    )
    uv.current_verdict(hass, now)
    assert asked[0][3] == ZoneInfo(zone)


def test_only_the_gateway_counts() -> None:
    days = ledger([20] * 6, 21)
    for rec in days.values():
        rec["routers"]["ap"] = {"wan": um.DAY, "rx": 900 * GB, "tx": 0}
    assert judged(days)["days"][-1]["down"] == 21 * GB
    # a gateway without any counter does not hide the other one ...
    assert judged(days, ("gw", "gw2"))["down"]["state"] == "usual"
    # ... one that lost it for a day does
    days[(TODAY - timedelta(days=1)).isoformat()]["routers"].pop("ap")
    assert judged(days, ("gw", "ap"))["down"]["days"] == 5


def test_verdict_uses_the_hourly_baseline_after_the_day() -> None:
    usual = judged(ledger([20] * 6, 21))
    assert um.verdict(usual, [])["state"] == "usual"
    assert um.verdict(usual, ["down"]) == {
        "state": "more",
        "reason": "now",
        "directions": ["down"],
    }
    kinds = ["upload_night_activity", "download_drop", "download_bursts", "rx_spike"]
    assert um.more_directions(kinds) == ["up"]


# --- who is it? -----------------------------------------------------------------


def dev(down: float | None, up: float | None = None) -> dict[str, Any]:
    return {"down_bps": down, "up_bps": up}


@pytest.mark.parametrize(
    ("down", "up", "devices", "all_wifi", "expected"),
    [
        (1e6, 1e5, [dev(1e6)], True, None),  # quiet: nobody is blamed
        (None, None, [dev(9e7)], True, None),
        (4e7, 1e5, [dev(1e6), dev(3e7)], True, ("down", "device", 1)),
        (4e7, 1e5, [dev(15e6), dev(15e6)], True, ("down", "several", None)),
        (4e7, 1e5, [dev(1e6)], True, ("down", "not_wifi", None)),
        (4e7, 1e5, [dev(1e6)], False, ("down", "unclear", None)),
        (4e7, 1e5, [], False, ("down", "unclear", None)),
        (4e7, 1e5, [dev(15e6)], True, ("down", "unclear", None)),
        (6e6, 2e7, [dev(6e6, 0), dev(0, 2e7)], True, ("up", "device", 1)),
    ],
)
def test_cause(down, up, devices, all_wifi, expected) -> None:
    found = um.cause(down, up, devices, all_wifi=all_wifi)
    if expected is None:
        assert found is None
    else:
        assert (found["direction"], found["who"], found["device"]) == expected


# --- collecting -----------------------------------------------------------------


@pytest.fixture
def disks():
    with FakeDisks().patch() as fake:
        yield fake


def with_entry(hass: Any, coord: Any, **options: Any) -> Any:
    """One loaded router entry over ``coord`` whose options can be changed."""
    entry = SimpleNamespace(
        entry_id="e1",
        title="Router Test",
        data={"host": "192.0.2.1"},
        options=options,
        disabled_by=None,
        source="user",
        state=ConfigEntryState.LOADED,
        runtime_data=SimpleNamespace(coordinator=coord),
    )
    hass.config_entries.async_entries = MagicMock(return_value=[entry])
    hass.config_entries.async_update_entry = lambda e, options: setattr(
        e, "options", options
    )
    return entry


def with_ledger(hass: Any, past: float, today: float) -> None:
    report = we.WeeklyReport(hass, store=MagicMock())
    report.loaded = True
    now = dt_util.now()
    for back in range(6, -1, -1):
        report.ledger.add_traffic(
            now.date() - timedelta(days=back),
            "e1",
            um.DAY,
            round((past if back else today) * GB),
            GB,
        )
    hass.data[DATA_WEEKLY_REPORT] = report


def gateway(coord: Any, down: int, clients: list[dict[str, Any]], mono: float) -> None:
    data = poll_data(mono, clients=clients)
    data.wan_status = {**data.wan_status, "connected": True, "proto": "dhcp"}
    data.wan_traffic = {
        "downstream_bps": down,
        "upstream_bps": 1000,
        "interval_s": 60,
        "sampled_at": datetime.now(UTC).isoformat(),
    }
    data.dhcp_leases = {MAC1.upper(): {"ip": "192.0.2.9", "hostname": "fernseher"}}
    coord.poll(data=data)


async def measured(disks: FakeDisks) -> tuple[Any, Any, Any]:
    """Two devices on the Wi-Fi, one of them loads 40 of 50 Mbit/s."""
    hass = core_make_hass()
    add_users(hass)
    enabled(disks)
    engine, coord = await start(hass)
    engine._module_key = KEY
    # The wall clock moves with the polls and ends now; standing still, an interval
    # across a 5-minute bucket would reach back before the first bucket.
    began, offset = engine.clock.t, datetime.now(UTC).timestamp() - 60
    engine.wall = lambda: offset + engine.clock.t - began
    with_entry(hass, coord, **{OPTION_TRAFFIC_ENABLED: True})
    gateway(coord, 0, [station(MAC1, 0, 0), station(MAC2, 0, 0)], 100.0)
    await drain(hass)
    engine.clock.t += 60
    second = [station(MAC1, 1000, 300_000_000), station(MAC2, 500, 7000)]
    gateway(coord, 50_000_000, second, 160.0)
    await drain(hass)
    return hass, engine, coord


async def test_the_loading_device_is_named(disks: FakeDisks) -> None:
    hass, _engine, coord = await measured(disks)
    with_ledger(hass, 20, 21)
    calls = len(coord.router_calls())
    out = uv.usage(hass)
    assert len(coord.router_calls()) == calls  # memory only
    assert out["verdict"]["state"] == "usual"
    assert out["devices"]["state"] == "ready"
    assert out["devices"]["measured_s"] == pytest.approx(60, abs=1)
    first, second = out["devices"]["rows"]
    assert (first["mac"], first["hostname"]) == (MAC1.upper(), "fernseher")
    assert first["windows"]["24h"] == {"down": 300_000_000, "up": 1000}
    assert first["router"] == "Router Test"
    assert second["mac"] == MAC2.upper()
    assert out["now"]["cause"] == {"direction": "down", "who": "device", "device": 0}
    assert "cli_" not in json.dumps(out)  # the pseudonym stays inside


async def test_an_old_rate_is_not_now(disks: FakeDisks) -> None:
    hass, _engine, coord = await measured(disks)
    old = datetime.now(UTC) - timedelta(hours=1)
    coord.data.wan_traffic["sampled_at"] = old.isoformat()
    now = uv.usage(hass)["now"]
    assert now == {"down_bps": None, "up_bps": None, "cause": None}


async def test_amounts_work_while_the_analysis_is_off(disks: FakeDisks) -> None:
    hass = core_make_hass()
    _engine, coord = await start(hass)
    with_entry(hass, coord)
    gateway(coord, 50_000_000, [station(MAC1, 1, 1)], 100.0)
    with_ledger(hass, 20, 90)
    out = uv.usage(hass)
    assert out["verdict"] == {
        "state": "more",
        "reason": "day",
        "directions": ["down"],
    }
    assert out["devices"]["state"] == "off" and out["devices"]["rows"] == []
    short = uv.current_verdict(hass, dt_util.now())  # the event's short way
    assert {k: short[k] for k in out["verdict"]} == out["verdict"]
    assert short["today"]["down"] > short["limits"]["down"]
    assert out["now"]["cause"]["who"] == "unclear"


async def test_enable_uses_the_router_options_and_keeps_a_chosen_depth(
    disks: FakeDisks,
) -> None:
    hass = core_make_hass()
    engine, coord = await start(hass)
    entry = with_entry(hass, coord, scan="kept")
    await uv.async_enable(hass)
    assert entry.options == {
        "scan": "kept",
        OPTION_TRAFFIC_ENABLED: True,
        OPTION_TRAFFIC_HISTORY_PROFILE: "standard",
    }
    assert engine.active and engine.history_profile == "standard"
    entry = with_entry(hass, coord, **{OPTION_TRAFFIC_HISTORY_PROFILE: "compact"})
    await uv.async_enable(hass)
    assert entry.options[OPTION_TRAFFIC_HISTORY_PROFILE] == "compact"
    assert engine.router_options(RID) == {
        "station_detail": False,
        "sysfs_fallback": False,
        "offload_probe": False,
    }


# --- routes ---------------------------------------------------------------------


async def test_routes_rights_and_switch(disks: FakeDisks) -> None:
    hass = users(core_make_hass())
    engine, coord = await start(hass)
    with_entry(hass, coord)
    app = web.Application(middlewares=[_auth_middleware(hass)])
    app[KEY_HASS] = hass
    for view in (uv.UsageView, uv.UsageEnableView):
        view().register(hass, app, app.router)
    async with TestClient(TestServer(app)) as client:

        async def call(method: str, path: str = "", user: str = ADMIN_ID, **kw: Any):
            resp = await client.request(
                method, uv.URL + path, headers={"X-Test-User": user}, **kw
            )
            return resp.status, resp

        assert (await client.get(uv.URL)).status == 401
        assert (await call("GET", user=USER_ID))[0] == 403
        hass.data[_PANEL_ACCESS_KEY] = {"e1": True}
        assert (await call("GET", user=USER_ID))[0] == 200
        # an open panel lets others read, never switch
        assert (await call("POST", "/enable", user=USER_ID))[0] == 403
        assert not engine.active
        assert (await call("POST", "/enable", json={"off": True}))[0] == 400
        status, resp = await call("POST", "/enable", json={})
        assert status == 200 and engine.active
        assert resp.headers["Cache-Control"] == "no-store"
        assert (await resp.json())["devices"]["state"] == "starting"
        hass.data[_PANEL_VIEW_DISABLED_KEY] = True
        assert (await call("GET"))[0] == 410
