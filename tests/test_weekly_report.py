"""Weekly report: ledger, report, recorder, announcement and routes.

No router and no network: routers are plain config entries with a fake
coordinator, incidents come from a stand-in for the Network Intelligence
engine with real ``Incident`` objects. The recorder runs on a real Home
Assistant core (bus, store, notification). MACs are locally administered.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from homeassistant.components import persistent_notification as pn
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import frame
from homeassistant.helpers.http import KEY_AUTHENTICATED, KEY_HASS

from custom_components.openwrt_router import weekly_engine as we
from custom_components.openwrt_router import weekly_model as wm
from custom_components.openwrt_router import weekly_views as wv
from custom_components.openwrt_router.const import (
    DATA_WEEKLY_REPORT,
    EVENT_NEW_DEVICE,
    EVENT_UNUSUAL_USAGE,
    EVENT_WEEKLY_REPORT,
)
from custom_components.openwrt_router.net_events import (
    Incident,
    IncidentStatus,
    Scope,
    Severity,
)
from custom_components.openwrt_router.topology_panel import (
    _PANEL_ACCESS_KEY,
    _PANEL_VIEW_DISABLED_KEY,
)

TZ = ZoneInfo("Europe/Berlin")
MONDAY = date(2026, 12, 21)
NAMES = {"gw": "Router Test", "ap": "AP Test"}
MAC = "02:00:00:00:0A:01"


def at(day: int, hour: int = 0, minute: int = 0) -> datetime:
    """``day`` days after the Monday, local time."""
    return datetime(2026, 12, 21, hour, minute, tzinfo=TZ) + timedelta(days=day)


def report(ledger: wm.Ledger, now: datetime, start: date = MONDAY) -> dict[str, Any]:
    return wm.build_report(ledger, start, now=now.timestamp(), tz=TZ, names=NAMES)


def watch(ledger: wm.Ledger, day: int, seconds: float, **kw: Any) -> None:
    ledger.watch(
        MONDAY + timedelta(days=day),
        at(day, 12).timestamp(),
        seconds,
        kw.pop("routers", {"gw": True, "ap": True}),
        incidents=kw.pop("incidents", True),
        devices=kw.pop("devices", 5),
    )


def episode(key: str, start: datetime, end: datetime | None, **kw: Any) -> dict:
    return {
        "key": key,
        "type": "wan_down",
        "severity": "critical",
        "routers": ["gw"],
        "start": start.timestamp(),
        "end": end.timestamp() if end else None,
        "drop": False,
        **kw,
    }


# --- report -------------------------------------------------------------------


def test_no_data_is_unknown_and_never_fine() -> None:
    rep = report(wm.Ledger(), at(7))
    assert rep["final"] is True
    assert rep["coverage"] == {"ratio": 0.0, "incidents": 0.0}
    assert rep["incidents"] is None
    assert wm.problem_count(rep) is None
    assert rep["devices_peak"] is None
    # a router without a record is listed with coverage 0, not left out
    assert [(r["name"], r["ratio"], r["rx"]) for r in rep["routers"]] == [
        ("AP Test", 0.0, None),
        ("Router Test", 0.0, None),
    ]


def test_coverage_per_day_and_router() -> None:
    ledger = wm.Ledger()
    for day in range(7):
        if day != 2:
            watch(ledger, day, wm.DAY, routers={"gw": True, "ap": day != 3})
    rep = report(ledger, at(7))
    assert [d["ratio"] for d in rep["days"]] == [1.0, 1.0, 0.0, 1.0, 1.0, 1.0, 1.0]
    assert rep["coverage"]["ratio"] == pytest.approx(6 / 7, abs=1e-3)
    ap = next(r for r in rep["routers"] if r["id"] == "ap")
    assert (ap["up_s"], ap["down_s"]) == (5 * wm.DAY, wm.DAY)
    assert rep["days"][3]["down_s"] == wm.DAY
    assert rep["incidents"]["items"] == []  # watched, and nothing happened


def test_running_week_counts_only_what_has_passed() -> None:
    ledger = wm.Ledger()
    watch(ledger, 0, wm.DAY)
    watch(ledger, 1, wm.DAY / 2)
    rep = report(ledger, at(1, 12))
    assert rep["final"] is False
    assert len(rep["days"]) == 2
    assert rep["coverage"]["ratio"] == 1.0


def test_recorded_from_only_when_recording_began_inside_the_week() -> None:
    ledger = wm.Ledger()
    watch(ledger, 3, 60)
    assert report(ledger, at(7))["recorded_from"] == at(3, 12).timestamp()
    later = report(ledger, at(14), MONDAY + timedelta(days=7))
    assert later["recorded_from"] is None


def test_day_with_a_clock_change_is_complete_with_25_hours() -> None:
    start = date(2026, 10, 19)
    ledger = wm.Ledger()
    ledger.watch(
        date(2026, 10, 25), 1.0, 25 * 3600, {"gw": True}, incidents=True, devices=1
    )
    rep = report(ledger, datetime(2026, 10, 26, tzinfo=TZ), start)
    assert rep["days"][6]["ratio"] == 1.0


def test_incidents_are_clipped_to_the_week_and_grouped() -> None:
    ledger = wm.Ledger()
    watch(ledger, 0, wm.DAY)
    ledger.note_episodes(
        [
            episode("a:0", at(-1, 23), at(0, 1)),  # began on Sunday
            episode("a:1", at(2, 10), at(2, 10, 30)),
            episode("b:0", at(6, 23), at(7, 2), type="lan_unreachable"),
            episode("c:0", at(-3), at(-2)),  # over before
            episode("d:0", at(7, 1), None),  # next week
            episode("e:0", at(3), at(3, 1), type="wan_ip_changed", severity="info"),
        ],
        at(7, 3).timestamp(),
    )
    inc = report(ledger, at(7, 3))["incidents"]
    assert (inc["info"], inc["warning"], inc["critical"]) == (1, 0, 3)
    groups = {g["type"]: g for g in inc["groups"]}
    assert groups["wan_down"]["count"] == 2
    assert groups["wan_down"]["duration_s"] == 5400
    assert groups["lan_unreachable"]["open"] == 1  # the week ended before it did
    assert groups["lan_unreachable"]["duration_s"] == 3600
    assert groups["wan_down"]["routers"] == ["Router Test"]
    assert inc["groups"][-1]["severity"] == "info"


@pytest.mark.parametrize(
    ("start", "end", "before", "after"),
    [
        # (count, seconds) in the week before and in the week that begins at 0:00
        (at(-1, 23, 59), at(0) - timedelta(seconds=1), (1, 59), (0, 0)),
        (at(-1, 23, 59), at(0), (1, 60), (0, 0)),
        (at(-1, 23, 59), at(0) + timedelta(seconds=1), (1, 60), (1, 1)),
        (at(0), at(0, 1), (0, 0), (1, 3600)),
        (at(-1, 23), None, (1, 3600), (1, 3600)),  # still open at 1:00
        (at(0), at(0), (0, 0), (1, 0)),  # an event without duration
    ],
)
def test_an_incident_belongs_to_the_weeks_it_lasted_in(
    start: datetime, end: datetime | None, before: tuple, after: tuple
) -> None:
    ledger = wm.Ledger()
    watch(ledger, -1, 60)
    watch(ledger, 0, 60)
    ledger.note_episodes([episode("a:0", start, end)], at(0, 1).timestamp())
    for monday, expected in (
        (MONDAY - timedelta(days=7), before),
        (MONDAY, after),
    ):
        inc = report(ledger, at(0, 1), monday)["incidents"]
        count, seconds = expected
        assert (inc["critical"], inc["items_total"]) == (count, count)
        assert [i["duration_s"] for i in inc["items"]] == [seconds] * count
        assert [(g["count"], g["duration_s"]) for g in inc["groups"]] == (
            [(count, seconds)] if count else []
        )


def test_a_vanished_open_incident_ends_when_it_was_last_seen() -> None:
    ledger = wm.Ledger()
    seen = at(1, 8).timestamp()
    assert ledger.note_episodes([episode("a:0", at(1), None)], seen)
    assert not ledger.note_episodes([episode("a:0", at(1), None)], seen + 60)
    assert ledger.note_episodes([], seen + 600)
    assert ledger.episodes["a:0"]["end"] == seen + 60
    # ignored by the user: gone from the report
    ledger.note_episodes([episode("a:0", at(1), None, drop=True)], seen + 700)
    assert ledger.episodes == {}


def test_prune_keeps_the_last_week_whole() -> None:
    ledger = wm.Ledger()
    for day in range(-14, 8):
        watch(ledger, day, 60)
    ledger.note_episodes([episode("a:0", at(0), at(0, 1))], at(0, 2).timestamp())
    ledger.add_new_device({"ts": at(0).timestamp(), "mac": MAC})
    ledger.prune(MONDAY + timedelta(days=13), at(13, 23).timestamp())
    assert min(ledger.days) <= MONDAY.isoformat()
    assert ledger.episodes and ledger.new_devices
    ledger.prune(MONDAY + timedelta(days=30), at(30).timestamp())
    assert not ledger.days and not ledger.episodes and not ledger.new_devices


def test_ledger_survives_the_store_and_a_damaged_one() -> None:
    ledger = wm.Ledger()
    watch(ledger, 0, 600)
    ledger.add_traffic(MONDAY, "gw", 60, 1000, 200)
    ledger.add_new_device(
        {"ts": 5.0, "mac": MAC, "name": "tablet", "router": "gw", "private": True}
    )
    ledger.note_episodes([episode("a:0", at(0), None)], at(0, 1).timestamp())
    raw = json.loads(json.dumps(ledger.to_dict()))
    assert wm.Ledger.from_dict(raw).to_dict() == ledger.to_dict()
    for bad in (None, [], {"days": 3, "episodes": [], "new_devices": {}}):
        assert wm.Ledger.from_dict(bad).days == {}
    damaged = {
        "since": "x",
        "days": {"no-date": {}, "2026-12-21": {"ha": float("nan"), "routers": 1}},
        "episodes": {"a": {"type": "x", "severity": "huge", "start": 1}},
        "new_devices": [1, {"mac": 2}],
    }
    read = wm.Ledger.from_dict(damaged)
    assert read.days["2026-12-21"]["ha"] == 0.0
    assert not read.episodes and not read.new_devices and read.since is None


def test_forget_router_in_ledger_and_stored_report() -> None:
    ledger = wm.Ledger()
    watch(ledger, 0, wm.DAY)
    ledger.add_new_device({"ts": at(0, 5).timestamp(), "mac": MAC, "router": "ap"})
    ledger.note_episodes(
        [
            episode("a:0", at(0), at(0, 1), routers=["ap"]),
            episode("b:0", at(0), at(0, 1), routers=["ap", "gw"]),
        ],
        at(0, 2).timestamp(),
    )
    rep = report(ledger, at(7))
    assert wm.valid_report(rep)
    wm.forget_router_in_report(rep, "ap")
    assert "AP Test" not in json.dumps(rep) and MAC not in json.dumps(rep)
    assert rep["new_devices"]["count"] == 0
    ledger.forget_router("ap")
    assert "ap" not in json.dumps(ledger.to_dict())
    assert list(ledger.episodes) == ["b:0"]


def internet(**kw: Any) -> dict[str, Any]:
    return {
        "from": at(0).timestamp(),
        "online_s": 7 * wm.DAY - 700.0,
        "offline_s": 700.0,
        "availability_pct": 99.9,
        "outages": [
            {
                "start": at(1, 5).timestamp(),
                "end": at(1, 6).timestamp(),
                "offline_s": 700.0,
                "cause": "no_answer",
            }
        ],
        **kw,
    }


def test_internet_log_replaces_the_wan_incidents() -> None:
    ledger = wm.Ledger()
    watch(ledger, 0, wm.DAY)
    ledger.note_episodes(
        [
            episode("a:0", at(1, 5), at(1, 6)),
            episode("b:0", at(2), at(2, 1), type="lan_unreachable"),
        ],
        at(6).timestamp(),
    )

    def build(log: Any) -> dict[str, Any]:
        return wm.build_report(
            ledger, MONDAY, now=at(7).timestamp(), tz=TZ, names=NAMES, internet=log
        )

    rep = build(internet())
    groups = {g["type"]: g for g in rep["incidents"]["groups"]}
    assert set(groups) == {"internet_outage", "lan_unreachable"}
    assert groups["internet_outage"]["duration_s"] == 700
    assert rep["internet"] == {
        "ratio": 1.0,
        "offline_s": 700,
        "availability_pct": 99.9,
        "recorded_from": None,
    }
    late = build(internet(**{"from": at(4).timestamp(), "outages": None}))
    assert late["internet"]["recorded_from"] == at(4).timestamp()
    assert "internet_outage" not in json.dumps(late)
    # an outage before the log began is known from Network Intelligence only
    assert "wan_down" in json.dumps(late)
    # a log that measured nothing in this week takes nothing away
    empty = build(internet(online_s=0, offline_s=0, outages=[]))
    assert empty["internet"] is None and "wan_down" in json.dumps(empty)
    assert build(None)["internet"] is None


# --- recorder -------------------------------------------------------------------


class Clock:
    """Wall clock and monotonic clock, moved together."""

    def __init__(self, now: datetime) -> None:
        self.wall = now
        self.mono = 1000.0

    def now(self) -> datetime:
        return self.wall

    def monotonic(self) -> float:
        return self.mono

    def move(self, seconds: float) -> None:
        self.wall = datetime.fromtimestamp(self.wall.timestamp() + seconds, TZ)
        self.mono += seconds


def router(entry_id: str, **kw: Any) -> SimpleNamespace:
    data = SimpleNamespace(clients=[{"mac": MAC}], wan_status={}, wan_status_at=None)
    return SimpleNamespace(
        entry_id=entry_id,
        title=NAMES[entry_id],
        data={},
        disabled_by=None,
        source="user",
        state=kw.pop("state", ConfigEntryState.LOADED),
        runtime_data=SimpleNamespace(
            coordinator=SimpleNamespace(last_update_success=True, data=data)
        ),
    )


class Env:
    """A recorder on a real core with fake routers and incidents."""

    def __init__(self, hass: HomeAssistant, clock: Clock) -> None:
        self.hass = hass
        self.clock = clock
        self.entries = [router("gw"), router("ap")]
        self.incidents: list[Incident] | None = []
        self.engine: we.WeeklyReport = None  # type: ignore[assignment]
        self.events: list[dict[str, Any]] = []

    def net_engine(self, _hass: Any) -> Any:
        if self.incidents is None:
            return None
        machine = SimpleNamespace(peek=lambda: self.incidents, last_now=None)
        return SimpleNamespace(loaded=True, machine=machine)

    async def start(self) -> None:
        self.engine = we.WeeklyReport(
            self.hass, monotonic=self.clock.monotonic, now=self.clock.now
        )
        self.hass.data[DATA_WEEKLY_REPORT] = self.engine
        await self.engine.async_start()

    def run(self, seconds: float, step: float = 60.0) -> None:
        for _ in range(round(seconds / step)):
            self.clock.move(step)
            self.engine.tick()

    def coordinator(self, index: int) -> Any:
        return self.entries[index].runtime_data.coordinator

    async def saved(self) -> dict[str, Any]:
        await self.engine._store.async_save(self.engine._data())
        return await self.engine._store.async_load()


@pytest.fixture
async def env(tmp_path, monkeypatch) -> AsyncIterator[Env]:
    monkeypatch.setattr(frame._hass, "hass", frame._hass.hass)
    hass = HomeAssistant(str(tmp_path))
    e = Env(hass, Clock(at(0, 9)))
    hass.config_entries = SimpleNamespace(async_entries=lambda _domain: e.entries)
    hass.bus.async_listen(EVENT_WEEKLY_REPORT, lambda ev: e.events.append(ev.data))
    with patch(
        "custom_components.openwrt_router.net_engine.async_get_engine", e.net_engine
    ):
        await e.start()
        yield e
    await hass.async_stop(force=True)


async def test_recorder_counts_minutes_devices_and_downtime(env: Env) -> None:
    env.engine.tick()
    env.run(600)
    env.coordinator(1).last_update_success = False
    env.run(300)
    env.entries[1].state = ConfigEntryState.SETUP_RETRY
    env.run(60)
    rec = env.engine.ledger.days["2026-12-21"]
    assert (rec["ha"], rec["ni"], rec["peak"]) == (960, 960, 1)
    assert rec["routers"]["gw"]["up"] == 960
    assert (rec["routers"]["ap"]["up"], rec["routers"]["ap"]["down"]) == (600, 360)


async def test_a_stopped_home_assistant_leaves_a_gap(env: Env) -> None:
    env.engine.tick()
    env.run(600)
    env.clock.move(4 * 3600)  # suspended
    env.engine.tick()
    env.run(600)
    assert env.engine.ledger.days["2026-12-21"]["ha"] == 1200


async def test_without_network_intelligence_problems_stay_unknown(env: Env) -> None:
    env.incidents = None
    env.engine.tick()
    env.run(600)
    current = env.engine.view()["current"]
    assert current["incidents"] is None
    assert current["coverage"]["incidents"] == 0.0


async def test_wan_bytes_skip_resets_gaps_and_other_interfaces(env: Env) -> None:
    data = env.coordinator(0).data

    def read(rx: int, tx: int, dev: str = "wan", after: float = 60) -> None:
        env.clock.move(after)
        data.wan_status = {"rx_bytes": rx, "tx_bytes": tx, "l3_device": dev}
        data.wan_status_at = env.clock.wall.timestamp()
        env.engine.tick()
        env.engine.tick()  # the same read twice counts once

    read(1000, 100)  # base: what was counted before is not of this week
    read(3000, 300)
    read(50, 5)  # router restarted
    read(150, 25)
    read(900000, 9, "wwan")  # another interface
    read(900100, 19, "wwan")
    read(990000, 99, "wwan", after=2 * 3600)  # too far apart
    read(10**15, 99, "wwan")  # a counter that cannot be true
    values = env.engine.ledger.days["2026-12-21"]["routers"]["gw"]
    assert (values["rx"], values["tx"], values["wan"]) == (2200, 230, 180)


async def test_incidents_reopen_ignore_and_children(env: Env) -> None:
    now = env.clock.wall.timestamp()
    wan = Incident(
        "i1", "wan_down", Scope.ROUTER, "gw", severity=Severity.CRITICAL, routers=["gw"]
    )
    wan.first_seen = wan.last_seen = now
    child = Incident("i2", "wifi_no_ip", Scope.CLIENT, MAC, parent_id="i1")
    child.first_seen = child.last_seen = now
    ignored = Incident("i3", "wan_unstable", Scope.ROUTER, "gw")
    ignored.status = IncidentStatus.IGNORED
    ignored.first_seen = ignored.last_seen = now
    env.incidents = [wan, child, ignored]
    env.engine.tick()
    env.run(120)
    wan.status, wan.resolved_at = IncidentStatus.RESOLVED, now + 120
    env.run(60)
    wan.status, wan.resolved_at = IncidentStatus.ACTIVE, None
    wan.reopened_at, wan.reopen_count = now + 180, 1
    env.run(60)
    inc = env.engine.view()["current"]["incidents"]
    assert [(g["type"], g["count"], g["open"]) for g in inc["groups"]] == [
        ("wan_down", 2, 1)
    ]
    assert MAC not in json.dumps(inc)


async def test_recorder_reads_the_internet_log_if_there_is_one(env: Env) -> None:
    env.engine.tick()
    env.run(60)
    assert env.engine.view()["current"]["internet"] is None
    asked: list[tuple[float, float]] = []

    def read(since: float, until: float) -> dict[str, Any]:
        asked.append((since, until))
        return internet(outages=[])

    log = SimpleNamespace(report=read)
    name = "custom_components.openwrt_router.internet_log_engine"
    module = SimpleNamespace(async_get_internet_log=lambda _hass: log)
    with patch.dict("sys.modules", {name: module}):
        assert env.engine.view()["current"]["internet"]["offline_s"] == 700
        assert asked == [(at(0).timestamp(), env.clock.wall.timestamp())]
        log.report = None  # broken: the report still works
        assert env.engine.view()["current"]["internet"] is None


async def test_new_device_event_reaches_the_report(env: Env) -> None:
    payload = {
        "mac": MAC,
        "hostname": "tablet-test",
        "random_mac": True,
        "entry_id": "ap",
    }
    for _ in range(2):
        env.hass.bus.async_fire(EVENT_NEW_DEVICE, payload)
    env.clock.move(60)
    new = env.engine.view()["current"]["new_devices"]
    assert new["count"] == 1
    assert new["items"][0]["router"] == "AP Test"
    assert new["items"][0]["private"] is True


async def _finish_week(env: Env) -> None:
    env.engine.tick()
    env.run(6 * 60)
    env.clock.wall = at(7, 0, 5)
    env.engine.tick()
    assert env.engine.reports == []  # Sunday's last polls may still come in
    env.clock.wall = at(7, 0, 20)
    env.engine.tick()


async def test_week_is_closed_once_and_announced_in_the_morning(env: Env) -> None:
    await _finish_week(env)
    assert [r["start"] for r in env.engine.reports] == ["2026-12-21"]
    assert env.engine.reports[0]["final"] is True
    assert env.events == []
    env.clock.wall = at(7, 8, 1)
    env.engine.tick()
    env.engine.tick()
    await env.hass.async_block_till_done()
    assert len(env.events) == 1
    assert env.events[0]["start"] == "2026-12-21"
    assert env.events[0]["problems"] == 0
    assert env.events[0]["coverage"] < 0.01
    # off by default: no notification
    assert not env.hass.data.get(pn.DOMAIN)
    assert len(env.engine.reports) == 1


async def test_notification_only_when_switched_on(env: Env) -> None:
    env.engine.set_notify(True)
    await _finish_week(env)
    env.clock.wall = at(7, 8, 1)
    env.engine.tick()
    note = env.hass.data[pn.DOMAIN][we.NOTIFICATION_ID]
    assert "/openwrt-topology" in note["message"]
    assert "gaps" in note["message"]
    assert "Router Test" not in note["message"]


async def test_old_report_is_kept_but_not_announced(env: Env) -> None:
    env.engine.set_notify(True)
    env.engine.tick()
    env.run(120)
    env.clock.wall = at(20, 12)  # Home Assistant was off for two weeks
    env.engine.tick()
    await env.hass.async_block_till_done()
    assert [r["start"] for r in env.engine.reports] == ["2026-12-21"]
    assert env.events == []


async def test_restart_keeps_everything(env: Env) -> None:
    env.engine.set_notify(True)
    await _finish_week(env)
    raw = await env.saved()
    before = env.engine.view()
    await env.start()
    assert env.engine.view() == before
    assert raw["announce"] == "2026-12-21"
    await env.engine.async_forget_router("ap")
    assert "AP Test" not in json.dumps(env.engine.reports)


async def test_a_failing_tick_is_logged_by_type_only(env: Env, caplog) -> None:
    with patch.object(env.engine, "tick", side_effect=RuntimeError("192.0.2.7")):
        env.engine._on_tick()
    warnings = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert warnings == ["Weekly report not updated (RuntimeError)"]


@pytest.mark.parametrize(
    ("language", "words"), [("de", "Lücken"), ("en", "gaps"), ("fr", "gaps")]
)
def test_notification_text_names_gaps(language: str, words: str) -> None:
    title, message = we.notification_text(report(wm.Ledger(), at(7)), language)
    assert words in message
    assert "21" in title


# --- routes ---------------------------------------------------------------------


@asynccontextmanager
async def http(hass: Any) -> AsyncIterator[TestClient]:
    users = {
        "admin": SimpleNamespace(is_admin=True),
        "user": SimpleNamespace(is_admin=False),
    }

    @web.middleware
    async def login(request: web.Request, handler: Any) -> Any:
        name = request.headers.get("X-Test-User")
        if name:
            request[KEY_AUTHENTICATED] = True
            request[KEY_HASS_USER] = users[name]
        return await handler(request)

    app = web.Application(middlewares=[login])
    app[KEY_HASS] = hass
    for view in (wv.WeeklyReportView, wv.WeeklyReportSettingsView):
        view().register(hass, app, app.router)
    async with TestClient(TestServer(app)) as client:
        yield client


async def test_routes_rights_and_switch(env: Env) -> None:
    hass = env.hass
    admin, user = {"X-Test-User": "admin"}, {"X-Test-User": "user"}
    settings = f"{wv.URL}/settings"
    async with http(hass) as client:
        assert (await client.get(wv.URL)).status == 401
        assert (await client.get(wv.URL, headers=user)).status == 403
        resp = await client.get(wv.URL, headers=admin)
        body = await resp.json()
        assert resp.status == 200 and body["settings"] == {"notify": False}
        assert resp.headers["Cache-Control"] == "no-store"
        assert body["current"]["start"] == "2026-12-21"

        hass.data[_PANEL_ACCESS_KEY] = {"gw": True}  # panel open to all users
        assert (await client.get(wv.URL, headers=user)).status == 200
        on = {"notify": True}
        assert (await client.post(settings, headers=user, json=on)).status == 403
        assert env.engine.notify is False
        for bad in ({}, {"notify": 1}, {"notify": True, "x": 1}):
            resp = await client.post(settings, headers=admin, json=bad)
            assert resp.status == 400
        assert (await client.post(settings, headers=admin, json=on)).status == 200
        assert env.engine.notify is True

        hass.data[_PANEL_VIEW_DISABLED_KEY] = True
        assert (await client.get(wv.URL, headers=admin)).status == 410
        del hass.data[_PANEL_VIEW_DISABLED_KEY]
        env.engine.loaded = False
        assert (await client.get(wv.URL, headers=admin)).status == 503


async def test_unusual_usage_is_told_once_a_day_and_survives_a_restart(
    env: Env,
) -> None:
    told: list[dict[str, Any]] = []
    env.hass.bus.async_listen(
        EVENT_UNUSUAL_USAGE, callback(lambda ev: told.append(ev.data))
    )
    answer = {
        "state": "more",
        "reason": "day",
        "directions": ["down"],
        "today": {"down": 30, "up": 2},
        "limits": {"down": 20, "up": 9},
    }
    path = "custom_components.openwrt_router.usage_views.current_verdict"
    with patch(path, side_effect=lambda *_: answer):
        env.engine.tell_unusual_usage()
        env.engine.tell_unusual_usage()
        assert len(told) == 1
        assert told[0]["down_bytes"] == 30 and told[0]["down_limit_bytes"] == 20
        await env.saved()
        await env.start()
        env.engine.tell_unusual_usage()
        assert len(told) == 1  # the restart did not repeat it
        answer["directions"] = ["down", "up"]
        env.engine.tell_unusual_usage()
        assert told[1]["directions"] == ["up"]
        env.clock.move(86400)
        env.engine.tell_unusual_usage()
        assert told[2]["directions"] == ["down", "up"]
        answer["state"] = "usual"
        env.clock.move(86400)
        env.engine.tell_unusual_usage()
        assert len(told) == 3
