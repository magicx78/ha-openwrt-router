"""Devices that keep dropping out (trouble_devices.py, docs/trouble-devices.md).

Three layers: the rules on plain data, the drop count of the history, and a
simulated week of two routers through the engine's public poll observer up to
the panel route. MACs are locally administered test values.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from test_client_engine import client, finding
from test_client_routes import NAMES, poll
from test_net_engine import FakeDisk, FakeStore, make_hass
from test_net_panel_api import Req, body

from custom_components.openwrt_router import client_engine, client_views, fleet
from custom_components.openwrt_router.client_engine import ClientStability
from custom_components.openwrt_router.client_history import (
    EV_DISCONNECT,
    EV_RECONNECT,
    ClientEvent,
    ClientHistory,
    ClientObs,
    PollInput,
)
from custom_components.openwrt_router.client_views import OpenWrtClientTroubleView
from custom_components.openwrt_router.net_rules import WIFI_RECONNECT_KIND
from custom_components.openwrt_router.router_choice import RouterView, better_routers
from custom_components.openwrt_router.trouble_devices import (
    DeviceWeek,
    trouble_output,
)

T0 = 1_800_000_000.0
HOUR = 3600
DAY = 86400
H = int(T0 // HOUR)
M = "02:00:5E:10:00:01"


def week(mac: str = M, drops: Any = None, **kw: Any) -> DeviceWeek:
    """A device on r1 all week; by default 12 drops on four days."""
    if drops is None:
        drops = [(H - 24 * k - 2 * j, "r1", 1) for k in range(4) for j in range(3)]
    base: dict[str, Any] = {
        "router": "r1",
        "online": True,
        "last_seen": T0,
        "observed_s": 6 * DAY,
        "online_at": {"r1": 6 * DAY},
        "rssi_mean": -55.0,
        "weak_share": 0.0,
    }
    return DeviceWeek(mac=mac, drops=drops, **{**base, **kw})


def out(*devices: DeviceWeek, since: float | None = T0 - 7 * DAY) -> dict[str, Any]:
    return trouble_output(devices, now=T0, since=since, tz=UTC)


def reason(*devices: DeviceWeek) -> tuple[str, str]:
    row = out(*devices)["devices"][0]
    return row["reason"], row["certainty"]


# --- who is listed ------------------------------------------------------------------


def test_a_device_that_drops_again_and_again_is_listed() -> None:
    answer = out(week())
    assert answer["state"] == "hints"
    row = answer["devices"][0]
    assert (row["drops"], row["days"]) == (12, 4)


@pytest.mark.parametrize(
    "drops",
    [
        [(H - 24 * k, "r1", 1) for k in range(5)],  # too few
        [(H - 1, "r1", 40)],  # one bad day
        [(H - 72 - 24 * k, "r1", 5) for k in range(4)],  # over for three days
    ],
)
def test_few_one_day_or_past_drops_are_not_listed(drops: Any) -> None:
    assert out(week(drops=drops))["state"] == "ok"


def test_sleeping_devices_are_counted_not_listed() -> None:
    marked = week(asleep=True)
    wakes = week("02:00:5E:10:00:02", online_at={"r1": 0.05 * DAY})
    answer = out(marked, wakes)
    assert answer["devices"] == []
    assert answer["asleep"] == 2


def test_little_online_time_with_errors_is_no_sleep() -> None:
    assert out(week(online_at={"r1": 0.05 * DAY}, errors=3))["total"] == 1


def test_a_stranger_failing_to_log_in_is_not_listed() -> None:
    today = int(T0 // DAY)
    fails = {"login": {today - k: 9 for k in range(4)}}
    assert out(week(drops=(), online_at={}, fails=fails))["state"] == "empty"


def test_nothing_found_needs_three_days_of_counting() -> None:
    quiet = week(drops=())
    assert out(quiet, since=T0 - 2 * DAY)["state"] == "learning"
    assert out(quiet, since=None)["state"] == "learning"
    assert out(quiet, since=T0 - 3 * DAY)["state"] == "ok"


def test_weak_all_week_without_drops_stands_apart() -> None:
    answer = out(week(drops=(), weak_share=0.8, rssi_mean=-79.0))
    assert answer["state"] == "ok"
    assert [w["mac"] for w in answer["weak"]] == [M]
    assert out(week(weak_share=0.8))["weak"] == []  # listed above already


# --- reasons --------------------------------------------------------------------------


def test_log_facts_are_measured_everything_else_a_guess() -> None:
    today = int(T0 // DAY)
    fails = {today - k: 2 for k in range(4)}
    assert reason(week(fails={"no_address": fails})) == ("no_address", "measured")
    assert reason(week(fails={"login": fails})) == ("login", "measured")
    assert reason(week(fails={"refused": fails})) == ("refused", "measured")
    # weak reception explains a broken-off login
    assert reason(week(fails={"login": fails}, weak_share=0.6)) == ("weak", "guess")
    assert reason(week(better="Flur", weak_share=0.6)) == ("better_router", "guess")
    assert reason(week()) == ("unknown", "unknown")


def test_three_devices_at_one_router_point_at_the_router() -> None:
    three = [week(f"02:00:5E:10:00:0{i}") for i in range(1, 4)]
    assert {r["reason"] for r in out(*three)["devices"]} == {"shared"}
    assert {r["reason"] for r in out(*three[:2])["devices"]} == {"unknown"}


def test_fine_at_another_router() -> None:
    both = week(online_at={"r1": 3 * DAY, "r2": 3 * DAY})
    row = out(both)["devices"][0]
    assert (row["reason"], row["about"]) == ("one_router", "r1")
    assert reason(week(online_at={"r1": 3 * DAY, "r2": HOUR}))[0] == "unknown"


def test_always_at_the_same_hour() -> None:
    row = out(week(drops=[(H - 24 * k, "r1", 3) for k in range(4)]))["devices"][0]
    assert row["reason"] == "time"
    assert row["hour"] == H % 24


# --- what counts as a drop --------------------------------------------------------------


def _run(away_s: int, reason_: str | None, **kw: Any) -> int:
    """Online, gone for ``away_s`` with that log reason, back; drops counted."""
    hist = ClientHistory()
    now = T0
    left = T0 + 600
    while now <= left + away_s + 300:
        here = now < left or now >= left + away_s
        events: tuple[ClientEvent, ...] = ()
        if now == left and reason_ is not None:
            events = (ClientEvent(M, EV_DISCONNECT, now, "r1", reason=reason_),)
        clients = (ClientObs(mac=M, rssi=-55),) if here else ()
        hist.ingest(
            PollInput("r1", now, 60.0, True, clients=clients, events=events, **kw)
        )
        now += 60
    return sum(n for _h, _r, n in hist.drops(M, 0))


@pytest.mark.parametrize(
    ("away_s", "why", "expected"),
    [
        (300, "missing_acks", 1),
        (300, None, 1),  # the router names no reason
        (300, "inactivity", 0),  # slept
        (300, "leave", 0),  # switched off
        (3600, "missing_acks", 0),  # left the house
        (60, None, 0),  # missing in one poll
    ],
)
def test_only_a_short_unwanted_loss_is_a_drop(
    away_s: int, why: str | None, expected: int
) -> None:
    assert _run(away_s, why) == expected


def test_a_router_outage_is_no_drop() -> None:
    assert _run(300, "missing_acks", infra={"r1": "reboot"}) == 0


def test_roaming_is_no_drop() -> None:
    hist = ClientHistory()
    for i in range(60):
        at = "r1" if i // 5 % 2 else "r2"
        for router in ("r1", "r2"):
            clients = (ClientObs(mac=M, rssi=-55),) if router == at else ()
            hist.ingest(PollInput(router, T0 + 60 * i, 60.0, True, clients=clients))
    assert hist.drops(M, 0) == []


@pytest.mark.parametrize(
    ("reasons", "count", "drops"),
    [
        (["none"], 3, 3),
        (["missing_acks"], 2, 2),
        (["inactivity"], 3, 0),
        (["local_request"], 1, 0),  # steered by the router
        (["inactivity", "none"], 3, 2),
    ],
)
def test_reconnects_without_sleep_and_steering(
    reasons: list[str], count: int, drops: int
) -> None:
    f = finding(WIFI_RECONNECT_KIND, count=count, params={"reasons": reasons})
    facts = replace(poll("r1", T0), findings=(f,))
    assert client_engine._finding_events(facts, {})[0].drops == drops
    assert client_engine._finding_events(facts, {"r1": "x"})[0].drops == 0


def test_drops_survive_a_restart_age_out_and_ignore_damage() -> None:
    hist = ClientHistory()
    seen = (ClientObs(mac=M, rssi=-55),)
    ev = ClientEvent(M, EV_RECONNECT, T0, "r1", count=2, drops=2)
    hist.ingest(PollInput("r1", T0, 60.0, True, clients=seen, events=(ev,)))
    data = json.loads(json.dumps(hist.to_dict()))
    again = ClientHistory.from_dict(data)
    assert again.drops(M, 0) == hist.drops(M, 0) == [(H, "r1", 2)]
    assert again.drops_since == T0
    data["clients"][M]["dr"] = ["x", 5, "1:99:1", "1:0:-4", None]
    assert ClientHistory.from_dict(data).drops(M, 0) == []
    # a file of an older version: counting starts with the next poll
    del data["clients"][M]["dr"], data["drops_since"]
    assert ClientHistory.from_dict(data).drops_since is None
    hist.ingest(PollInput("r1", T0 + 8 * DAY, 60.0, True, clients=seen))
    assert hist.drops(M, 0) == []


def test_better_router_uses_the_rule_of_router_choice() -> None:
    from custom_components.openwrt_router.client_stability import NodeSignal

    net = {"phy0-ap0": ("5g", "home")}
    here = RouterView(
        "e1",
        "Gateway",
        host="192.0.2.1",
        interfaces=net,
        clients=[{"mac": M, "signal": -80, "radio": "phy0-ap0"}],
        weak=frozenset({M}),
        heard={
            M: [
                NodeSignal(
                    node="192.0.2.2#hostapd.phy0-ap0",
                    local=False,
                    connected=False,
                    signal=-60,
                )
            ]
        },
    )
    other = RouterView("e2", "Flur", host="192.0.2.2", interfaces=net)
    assert better_routers([here, other]) == {M: "Flur"}
    assert better_routers([replace(here, weak=frozenset()), other]) == {}


# --- a simulated week up to the route ------------------------------------------------------

TV = "02:00:5E:10:00:0A"  # weak, thrown out four times a day
PHONE = "02:00:5E:10:00:0B"  # roams all day, out of the house for hours
SENSOR = "02:00:5E:10:00:0C"  # battery, wakes for two minutes every hour
LAMP = "02:00:5E:10:00:0D"  # always there


@pytest.fixture(scope="module")
def simulated() -> tuple[ClientStability, float]:
    hass = make_hass()
    hass.config_entries.async_get_entry.side_effect = lambda i: SimpleNamespace(
        title=NAMES.get(i)
    )
    hass.config_entries.async_entries.return_value = []
    with patch.object(
        client_engine, "Store", lambda *a, **kw: FakeStore(FakeDisk(), *a, **kw)
    ):
        cs = ClientStability(hass)
    cs.loaded = True
    step = 120
    now = T0
    with patch.object(client_engine, "async_dispatcher_send", lambda *a: None):
        for i in range(5 * DAY // step):
            now = T0 + i * step
            minute = i * 2 % 1440
            r1, r2 = [client(LAMP, signal=-50)], []
            if not (minute % 360 >= 354 and minute % 360 < 360):
                r2.append(client(TV, radio="phy0-ap0", signal=-81, hostname="tv"))
            if not 480 <= minute < 900:  # at work
                (r1 if minute // 30 % 2 else r2).append(client(PHONE, signal=-60))
            if minute % 60 < 4:
                r1.append(client(SENSOR, signal=-60))
            for router, seen in (("r1", r1), ("r2", r2)):
                cs.on_poll(replace(poll(router, now, *seen), interval=float(step)))
    hass.data[client_engine._DATA_KEY] = cs
    return cs, now


async def test_the_route_finds_the_one_device_in_trouble(
    simulated: tuple[ClientStability, float],
) -> None:
    cs, now = simulated
    with (
        patch.object(client_views, "time", SimpleNamespace(time=lambda: now)),
        patch.object(fleet, "better_router_names", return_value={}),
    ):
        response = await OpenWrtClientTroubleView().get(Req(cs.hass))
    assert response.status == 200
    answer = body(response)
    assert [d["mac"] for d in answer["devices"]] == [TV]
    row = answer["devices"][0]
    assert (row["name"], row["router_name"]) == ("tv", NAMES["r2"])
    assert (row["reason"], row["certainty"]) == ("weak", "guess")
    assert row["drops"] >= 15
    assert answer["asleep"] == 1
    assert answer["watched"] == 4


async def test_switched_off_says_so(simulated: tuple[ClientStability, float]) -> None:
    cs, _now = simulated
    with patch.dict(cs.settings, {"enabled": False}):
        response = await OpenWrtClientTroubleView().get(Req(cs.hass))
    assert body(response) == {"state": "off"}
