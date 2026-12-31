"""Network light: rules, board, sensor and host (docs/network-light.md)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.config_entries import ConfigEntryState

from custom_components.openwrt_router import lamp_entities as le
from custom_components.openwrt_router import lamp_model as lm
from custom_components.openwrt_router.internet_log import STATE_OF, InternetLog
from custom_components.openwrt_router.lamp_model import (
    GREEN,
    RED,
    YELLOW,
    Board,
    Facts,
    Finding,
    assess,
)

PACKAGE = Path(le.__file__).parent
MAIN, FLOOR = "Hauptrouter", "Flur"


def facts(**values: Any) -> Facts:
    base = {"routers": (MAIN, FLOOR), "main": (MAIN,), "internet": "online"}
    return Facts(**{**base, **values})


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (Facts(), None),
        (facts(), (GREEN, "ok")),
        (facts(internet="wan"), (RED, "line_down")),
        (facts(internet="no_answer"), (RED, "no_answer")),
        (facts(internet="unreachable", down=(MAIN,)), (RED, "main_down")),
        (facts(internet="unreachable", down=(MAIN, FLOOR)), (RED, "all_routers_down")),
        # access points only: nobody feeds the log any more
        (facts(internet=None, main=(), down=(MAIN, FLOOR)), (RED, "all_routers_down")),
        (facts(internet="restart"), (YELLOW, "main_restart")),
        # the internet still answers: never red
        (facts(down=(MAIN, FLOOR)), (YELLOW, "router_down")),
        (facts(down=(FLOOR,)), (YELLOW, "router_down")),
        (facts(internet=None, down=(FLOOR,)), (YELLOW, "router_down")),
        (facts(wifi_off=True), (YELLOW, "wifi_off")),
        (facts(refused=(FLOOR,)), (YELLOW, "router_refused")),
        (facts(slow=True), (YELLOW, "slow")),
        # the test never worked here: the line is up, the internet is not proven
        (facts(internet="no_test"), None),
        (facts(internet="no_test", down=(FLOOR,)), (YELLOW, "router_down")),
        (facts(internet="no_test", main=()), None),
        (facts(internet="unclear"), (GREEN, "ok")),
        (facts(internet=None), None),
    ],
)
def test_assess(now: Facts, expected: tuple[str, str] | None) -> None:
    found = assess(now)
    assert (found and (found.colour, found.reason)) == expected


def test_two_routers_with_one_name_are_two() -> None:
    now = facts(routers=("AP", "AP"), down=("AP",), internet=None)
    assert assess(now).colour == YELLOW  # type: ignore[union-attr]


def test_slow_is_measured_against_this_line() -> None:
    assert lm.is_slow(150, 20)
    assert lm.is_slow(150, None)
    assert not lm.is_slow(90, 20)
    assert not lm.is_slow(650, 600)  # satellite: always like this
    assert not lm.is_slow(None, 20)


OK = Finding(GREEN, "ok")
GONE = Finding(RED, "no_answer")
PART = Finding(YELLOW, "router_down", (FLOOR,))


def play(board: Board, *steps: tuple[float, Finding | None]) -> list[str | None]:
    shown = []
    for at, finding in steps:
        now = board.step(finding, at)
        shown.append(now.colour if now else None)
    return shown


def test_short_dropouts_do_not_flicker() -> None:
    board = Board()
    steps = []
    for n in range(20):  # 100 s bad, 20 s good, again and again
        steps += [(n * 120.0, OK), (n * 120.0 + 20, GONE), (n * 120.0 + 119, GONE)]
    assert set(play(board, *steps)) == {GREEN}


def test_trouble_shows_after_two_minutes_and_goes_after_one() -> None:
    board = Board()
    assert play(
        board, (0, OK), (20, GONE), (139, GONE), (140, GONE), (200, OK), (259, OK)
    ) == [GREEN, GREEN, GREEN, RED, RED, RED]
    assert board.shown_since == 20
    assert play(board, (260, OK)) == [GREEN]
    assert board.shown_since == 200


def test_time_already_waited_elsewhere_counts() -> None:
    late = Finding(RED, "line_down", since=5)
    assert play(Board(), (0, OK), (125, late)) == [GREEN, RED]


def test_yellow_to_red_counts_from_the_start_of_the_trouble() -> None:
    assert play(Board(), (0, OK), (20, PART), (100, GONE), (140, GONE))[-1] == RED


def test_first_trouble_after_a_start_waits_too() -> None:
    assert play(Board(), (0, GONE), (60, GONE), (120, GONE)) == [None, None, RED]


def test_reason_may_change_without_changing_the_light() -> None:
    board = Board()
    play(board, (0, PART), (120, PART), (140, Finding(YELLOW, "slow")))
    assert board.shown == Finding(YELLOW, "slow")


def test_without_measurement_the_light_ends() -> None:
    board = Board()
    assert play(board, (0, OK), (20, None), (599, None), (600, None)) == [
        GREEN,
        GREEN,
        GREEN,
        None,
    ]
    # nobody looked for a long time
    assert play(board, (700, OK), (9000, GONE)) == [GREEN, None]


def test_trouble_ends_without_a_colour_where_the_internet_cannot_be_tested() -> None:
    """The router is back, so yellow must go; nothing proves green."""
    board = Board()
    play(board, (0, PART), (120, PART))
    quiet = facts(internet="no_test")
    shown = [board.step(assess(quiet), at, lm.untested(quiet)) for at in (180, 239, 240)]
    assert shown == [PART, PART, None]
    # without any measurement the last colour stays for a while, as before
    nothing = facts(internet=None)
    assert not lm.untested(nothing)


def test_restore_keeps_only_trouble() -> None:
    board = Board()
    board.restore(GREEN, "ok", [], None)
    assert board.shown is None
    board.restore(RED, "no_answer", None, 5.0)
    assert play(board, (100, None), (120, OK), (180, OK)) == [RED, RED, GREEN]


def test_messages_name_the_router_in_both_languages() -> None:
    assert lm.message(PART, "de-DE").endswith("keine Antwort von: Flur.")
    assert lm.message(PART, "en").endswith("no answer from: Flur.")
    for reason in lm.REASONS:
        for language in ("de", "fr"):
            for names in ((), ("A", "B")):
                text = lm.message(Finding(RED, reason, names), language)
                assert text and "{" not in text


def test_every_code_and_colour_is_translated() -> None:
    for name in ("strings.json", "translations/de.json", "translations/en.json"):
        texts = json.loads((PACKAGE / name).read_text())["entity"]["sensor"]
        light = texts["network_light"]
        assert set(light["state"]) == set(lm.COLOURS)
        assert set(light["state_attributes"]["reason"]["state"]) == set(lm.REASONS)


def test_internet_log_says_what_is_true_now() -> None:
    log = InternetLog()
    assert log.state_at(0) == (None, None)
    log.gateway_ok("e1", 10, wan_up=True)
    log.sample(10, True, 100)
    assert log.state_at(20) == ("online", None)
    assert log.state_at(111) == (None, None)
    log.gateway_ok("e1", 70, wan_up=False)
    log.sample(70, False, 100)
    assert log.state_at(71) == ("wan", 70)
    # every code of the log leads to a judgement or to "not known"
    for code in STATE_OF:
        assess(facts(internet=code))


# --- sensor ---------------------------------------------------------------------


NOW = 1_800_000_000.0


class Home:
    """Simulated router entries with everything the sensor reads."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.now = NOW
        self.hass = MagicMock()
        self.hass.data = {}
        self.hass.config.language = "de"
        self.routers: list[Any] = []
        self.outages: dict[str, Any] = {}
        self.log = InternetLog()
        self.night: Any = None
        monkeypatch.setattr(le, "fleet_routers", lambda _h: self.routers)
        monkeypatch.setattr(
            le,
            "async_get_outage_tracker",
            lambda _h: SimpleNamespace(
                snapshot=lambda: SimpleNamespace(down=self.outages)
            ),
        )
        monkeypatch.setattr(
            le, "async_get_internet_log", lambda _h: SimpleNamespace(log=self.log)
        )
        monkeypatch.setattr(le, "async_get_night_rest", lambda _h: self.night)
        monkeypatch.setattr(
            le.dt_util, "utcnow", lambda: datetime.fromtimestamp(self.now, UTC)
        )
        self.add("e1", MAIN, main=True)
        self.add("e2", FLOOR)

    def add(self, entry_id: str, title: str, main: bool = False) -> None:
        entry = SimpleNamespace(
            entry_id=entry_id, title=title, state=ConfigEntryState.LOADED
        )
        data = SimpleNamespace(
            ping_ms=12.0,
            wifi_radios=[{"ssid": "Test", "enabled": True, "mode": "Master"}],
            ap_interfaces=[],
        )
        self.routers.append(
            SimpleNamespace(
                entry=entry,
                main=main,
                data=data,
                coordinator=SimpleNamespace(last_update_success=True),
            )
        )

    def facts(self, light: Any) -> Facts:
        return le.collect(self.hass, light, self.now)

    def wifi(self, on: bool) -> None:
        for router in self.routers:
            router.data.wifi_radios[0]["enabled"] = on


@pytest.fixture
def home(monkeypatch: pytest.MonkeyPatch) -> Home:
    return Home(monkeypatch)


def test_collect_names_what_is_down_and_what_refuses(home: Home) -> None:
    home.outages = {"e1": SimpleNamespace(error_type="timeout")}
    home.routers[1].entry.state = ConfigEntryState.SETUP_ERROR
    found = home.facts(le._Light())
    assert (found.down, found.refused, found.main) == ((MAIN,), (FLOOR,), (MAIN,))
    home.outages = {"e1": SimpleNamespace(error_type="auth")}
    home.routers[1].entry.state = ConfigEntryState.SETUP_RETRY
    found = home.facts(le._Light())
    assert (found.down, found.refused) == ((FLOOR,), (MAIN,))


def test_wifi_off_counts_only_after_it_was_on(home: Home) -> None:
    light = le._Light()
    home.wifi(False)
    assert not home.facts(light).wifi_off  # a router without Wi-Fi in use
    home.wifi(True)
    assert not home.facts(light).wifi_off
    home.wifi(False)
    assert home.facts(light).wifi_off
    home.night = SimpleNamespace(held={"x": 1})
    assert not home.facts(light).wifi_off  # wanted: the night rest
    home.night = None
    home.routers[1].data = None
    assert not home.facts(light).wifi_off  # that one may be on


def test_slow_needs_five_minutes(home: Home) -> None:
    light = le._Light()
    for router in home.routers:
        router.data.ping_ms = 300.0
    assert not home.facts(light).slow
    home.now += lm.SLOW_S
    assert home.facts(light).slow
    # this line is always that slow
    day = datetime.fromtimestamp(NOW, UTC) - timedelta(days=2)
    home.log.note_response(day.date().isoformat(), 280.0)
    assert not home.facts(light).slow


async def test_sensor_shows_restores_and_writes_only_changes(
    home: Home, monkeypatch: pytest.MonkeyPatch
) -> None:
    ticks: list[Any] = []
    monkeypatch.setattr(
        le,
        "async_track_time_interval",
        lambda _h, action, _i, **_k: ticks.append(action) or (lambda: None),
    )
    sensor = le.NetworkLightSensor(le._Light())
    sensor.hass = home.hass
    monkeypatch.setattr(le.RestoreEntity, "async_added_to_hass", AsyncMock())
    monkeypatch.setattr(sensor, "async_write_ha_state", MagicMock())
    monkeypatch.setattr(
        sensor,
        "async_get_last_state",
        AsyncMock(
            return_value=SimpleNamespace(
                state="red",
                attributes={
                    "reason": "main_down",
                    "routers": [MAIN],
                    "since": "2027-01-15T07:00:00+00:00",
                },
            )
        ),
    )
    await sensor.async_added_to_hass()
    assert sensor.native_value == RED
    assert sensor.extra_state_attributes == {
        "message": "Kein Internet: Der Hauptrouter antwortet nicht (Hauptrouter).",
        "reason": "main_down",
        "routers": [MAIN],
        "since": "2027-01-15T07:00:00+00:00",
    }
    for _ in range(6):
        home.now += le.TICK_S
        home.log.gateway_ok("e1", home.now, wan_up=True)
        home.log.sample(home.now, True, 100)
        ticks[0](None)
    assert sensor.native_value == GREEN
    assert sensor.icon == "mdi:check-network"
    assert sensor.async_write_ha_state.call_count >= 1
    calls = sensor.async_write_ha_state.call_count
    for _ in range(5):
        home.now += 1
        ticks[0](None)
    assert sensor.async_write_ha_state.call_count == calls


def test_sensor_ends_a_trouble_where_the_internet_cannot_be_tested(home: Home) -> None:
    sensor = le.NetworkLightSensor(le._Light())
    sensor.hass = home.hass

    def minutes(count: int) -> None:
        for _ in range(count):
            home.now += 60
            home.log.gateway_ok("e1", home.now, wan_up=True)
            home.log.sample(home.now, False, 100)
            sensor._look()

    home.outages = {"e2": SimpleNamespace(error_type="timeout")}
    minutes(4)
    assert sensor.native_value == YELLOW
    home.outages = {}
    minutes(2)
    assert sensor.native_value is None


def test_another_router_takes_the_sensor_over() -> None:
    hass = MagicMock()
    hass.data = {}
    adders = {name: MagicMock() for name in ("b", "a")}
    for name, adder in adders.items():
        le.async_setup_network_light(hass, SimpleNamespace(entry_id=name), adder)
    assert (adders["b"].call_count, adders["a"].call_count) == (1, 0)
    board = hass.data[le.DATA_KEY].board
    le.async_unload_network_light(hass, "b")
    assert adders["a"].call_args.args[0][0]._light.board is board
    le.async_unload_network_light(hass, "a")
    assert le.DATA_KEY not in hass.data
    le.async_unload_network_light(hass, "a")
