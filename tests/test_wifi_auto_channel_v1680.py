"""Automatic channel choice on real routers (1.68.0): call list, writer, switch.

Every router here is simulated; nothing in this file reaches a network.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from wifi_tune_sim import LAYOUT_2026_12_27, MESH_2026_12_27, SimFleet

from custom_components.openwrt_router import wifi_tune_engine as eng
from custom_components.openwrt_router.api import (
    TUNE_CHANNELS,
    OpenWrtResponseError,
    async_read_radio_sections,
    async_set_radio_channel,
)
from custom_components.openwrt_router.channel_plan import is_dfs
from custom_components.openwrt_router.channel_suggest import fleet_plan
from custom_components.openwrt_router.heal_guard import ManualOutcome
from custom_components.openwrt_router.wifi_tune import (
    CLASS_AUTO,
    tuning_output,
    tuning_steps,
)

BASE = Path(__file__).resolve().parents[1] / "custom_components" / "openwrt_router"
THREE_ON_ONE = tuple((name, "phy0", "2.4g", 1, 20, False) for name in "abc")


# --- the two router calls ---------------------------------------------------------------


class _Api:
    """rpcd as far as the two calls need it."""

    def __init__(self, wireless: dict[str, Any] | None = None) -> None:
        self.calls: list[tuple[str, str, dict[str, Any]]] = []
        self.fail: set[str] = set()
        self.wireless = wireless or {}
        self.wifi_actions: dict[str, float] = {}
        self.reverted = 0
        self.reloads = 0

    async def _call(self, obj: str, method: str, params: dict[str, Any]) -> Any:
        self.calls.append((obj, method, params))
        if method in self.fail:
            raise OpenWrtResponseError("refused")
        return {}

    async def get_uci_wireless(self) -> dict[str, Any]:
        self.calls.append(("uci", "get", {"config": "wireless"}))
        if "get" in self.fail:
            raise OpenWrtResponseError("refused")
        return self.wireless

    async def reload_wifi(self, *, applied_by_commit: bool = False) -> bool:
        assert applied_by_commit is True
        self.reloads += 1
        return True

    async def _revert_staged_wireless(self) -> None:
        self.reverted += 1

    def _invalidate_hostapd_cache(self) -> None:
        pass


async def test_a_channel_change_is_exactly_set_and_commit_of_one_value():
    api = _Api()
    assert await async_set_radio_channel(api, "radio0", 6) is True
    assert api.calls == [
        (
            "uci",
            "set",
            {"config": "wireless", "section": "radio0", "values": {"channel": "6"}},
        ),
        ("uci", "commit", {"config": "wireless"}),
    ]
    assert api.reloads == 1 and api.reverted == 0
    assert "set_radio_channel" in api.wifi_actions


def test_only_channels_allowed_everywhere_and_never_a_radar_channel():
    assert frozenset({1, 6, 11, 36, 40, 44, 48}) == TUNE_CHANNELS
    assert not is_dfs(c for c in TUNE_CHANNELS if c > 14)


@pytest.mark.parametrize(
    ("section", "channel"),
    [
        ("radio0", 52),  # radar
        ("radio0", 13),
        ("radio0", 149),
        ("radio0", True),
        ("radio0", "6"),
        ("radio0; reboot", 6),
        ("", 6),
        (None, 6),
    ],
)
async def test_anything_else_is_refused_without_a_call(section, channel):
    api = _Api()
    assert await async_set_radio_channel(api, section, channel) is False
    assert api.calls == []


async def test_a_refused_commit_takes_the_staged_value_back():
    api = _Api()
    api.fail.add("commit")
    assert await async_set_radio_channel(api, "radio1", 36) is False
    assert api.reverted == 1 and api.reloads == 0
    api = _Api()
    api.fail.add("set")
    assert await async_set_radio_channel(api, "radio1", 36) is False
    assert [c[1] for c in api.calls] == ["set"]
    assert api.reverted == 0


WIRELESS = {
    "radio0": {".type": "wifi-device", "band": "2g", "channel": "1"},
    "radio1": {".type": "wifi-device", "band": "5g", "channel": "36"},
    "radio2": {".type": "wifi-device", "hwmode": "11a", "channel": "auto"},
    "off": {".type": "wifi-device", "band": "2g", "channel": "1", "disabled": "1"},
    "default_radio0": {
        ".type": "wifi-iface",
        "device": "radio0",
        "ssid": "made-up",
        "key": "made-up-key",
    },
}


async def test_reading_the_radio_sections_keeps_no_name_and_no_key():
    api = _Api(WIRELESS)
    sections = await async_read_radio_sections(api)
    assert sections == [
        {"section": "radio0", "band": "2g", "channel": "1", "disabled": "0"},
        {"section": "radio1", "band": "5g", "channel": "36", "disabled": "0"},
        {"section": "radio2", "band": "5g", "channel": "auto", "disabled": "0"},
        {"section": "off", "band": "2g", "channel": "1", "disabled": "1"},
    ]
    assert "made-up" not in repr(sections)
    api.fail.add("get")
    assert await async_read_radio_sections(api) is None


def test_the_two_calls_have_one_caller():
    for name in ("async_set_radio_channel", "async_read_radio_sections"):
        users = sorted(
            p.name for p in BASE.glob("*.py") if name in p.read_text(encoding="utf-8")
        )
        assert users == ["api.py", "wifi_tune_engine.py"], name
    writers = sorted(
        p.name
        for p in BASE.glob("*.py")
        if "async def set_channel" in p.read_text(encoding="utf-8")
    )
    # the protocol in wifi_tune_run and the one writer for real routers
    assert writers == ["wifi_tune_engine.py", "wifi_tune_run.py"]


# --- the writer for real routers --------------------------------------------------------


def _iface(phy: str, channel: int, band: str) -> dict[str, Any]:
    return {
        "ifname": f"{phy}-ap0",
        "phy": phy,
        "mode": "Master",
        "channel": channel,
        "band": band,
        "htmode": "HT20",
        "enabled": True,
    }


class _Router:
    """One simulated router behind hass.config_entries."""

    def __init__(self, wireless: dict[str, Any], ifaces: list[dict[str, Any]]) -> None:
        self.api = _Api(wireless)
        self.ifaces = ifaces
        self.polls = 0
        self.answers = True
        router = self

        class _Coordinator:
            last_update_success = True
            data = SimpleNamespace(ap_interfaces=ifaces, sta_interfaces=[])

            async def async_refresh(self) -> None:
                router.polls += 1
                self.last_update_success = router.answers

        self.coordinator = _Coordinator()
        self.entry = SimpleNamespace(
            entry_id="e1",
            domain="openwrt_router",
            title="router",
            runtime_data=SimpleNamespace(api=self.api, coordinator=self.coordinator),
        )
        self.hass = MagicMock()
        self.hass.config_entries.async_get_entry = lambda entry_id: (
            self.entry if entry_id == "e1" else None
        )


@asynccontextmanager
async def _open_guard(*_args: Any, **_kwargs: Any):
    yield ManualOutcome()


@asynccontextmanager
async def _busy_guard(*_args: Any, **_kwargs: Any):
    raise HomeAssistantError("repair_running")
    yield  # pragma: no cover


GUARD = "custom_components.openwrt_router.heal_guard.async_manual_action"


async def test_writer_reads_by_a_fresh_poll_and_writes_the_one_matching_section():
    router = _Router(WIRELESS, [_iface("phy0", 1, "2.4g"), _iface("phy1", 36, "5g")])
    writer = eng.RouterWriter(router.hass)
    assert await writer.read_channel("e1", "phy0") == 1
    assert router.polls == 1
    with patch(GUARD, _open_guard):
        assert await writer.set_channel("e1", "phy0", 6) is True
    sets = [c for c in router.api.calls if c[1] == "set"]
    assert sets == [
        (
            "uci",
            "set",
            {"config": "wireless", "section": "radio0", "values": {"channel": "6"}},
        )
    ]
    # the way back reaches the same section, whatever the radio shows now
    router.ifaces[0]["channel"] = 0
    with patch(GUARD, _open_guard):
        assert await writer.set_channel("e1", "phy0", 1) is True
    assert [c[2]["section"] for c in router.api.calls if c[1] == "set"] == [
        "radio0",
        "radio0",
    ]


async def test_writer_writes_nothing_when_the_section_is_not_certain():
    two = {**WIRELESS, "radio9": {".type": "wifi-device", "band": "2g", "channel": "1"}}
    auto = {"radio0": {".type": "wifi-device", "band": "2g", "channel": "auto"}}
    for wireless in (two, auto, {}):
        router = _Router(wireless, [_iface("phy0", 1, "2.4g")])
        writer = eng.RouterWriter(router.hass)
        assert await writer.read_channel("e1", "phy0") == 1
        with patch(GUARD, _open_guard):
            assert await writer.set_channel("e1", "phy0", 6) is False
        assert not [c for c in router.api.calls if c[1] in ("set", "commit")]


async def test_writer_never_writes_unread_unknown_or_across_bands():
    router = _Router(WIRELESS, [_iface("phy0", 1, "2.4g")])
    writer = eng.RouterWriter(router.hass)
    with patch(GUARD, _open_guard):
        assert await writer.set_channel("e1", "phy0", 6) is False  # not read yet
        assert await writer.set_channel("nobody", "phy0", 6) is False
        assert await writer.read_channel("e1", "phy0") == 1
        assert await writer.set_channel("e1", "phy0", 36) is False  # other band
    assert await writer.read_channel("e1", "phy7") is None
    assert await writer.read_channel("nobody", "phy0") is None
    assert not [c for c in router.api.calls if c[1] in ("set", "commit")]


async def test_writer_reports_a_router_that_does_not_answer():
    router = _Router(WIRELESS, [_iface("phy0", 1, "2.4g")])
    router.answers = False
    assert await eng.RouterWriter(router.hass).read_channel("e1", "phy0") is None


async def test_writer_does_not_write_while_self_healing_works_on_the_router():
    router = _Router(WIRELESS, [_iface("phy0", 1, "2.4g")])
    writer = eng.RouterWriter(router.hass)
    await writer.read_channel("e1", "phy0")
    with patch(GUARD, _busy_guard):
        assert await writer.set_channel("e1", "phy0", 6) is False
    assert not [c for c in router.api.calls if c[1] in ("set", "commit")]


# --- switch, night, pause ---------------------------------------------------------------


class _Store:
    def __init__(self, data: Any = None) -> None:
        self.data = data
        self.saved: Any = None

    async def async_load(self) -> Any:
        return self.data

    def async_delay_save(self, func: Any, _delay: float) -> None:
        self.saved = func()


async def _no_sleep(_s: float) -> None:
    return None


class _Bench:
    """An AutoChannel over a simulated fleet."""

    def __init__(self, layout=THREE_ON_ONE, store: Any = None) -> None:
        self.fleet = SimFleet(layout)
        self.complete = True
        self.released = True
        self.store = store or _Store()
        self.hass = MagicMock()
        self.hass.config.language = "de"
        self.notes: list[tuple[str, str]] = []
        self.auto = eng.AutoChannel(
            self.hass,
            store=self.store,
            writer=lambda _context: self.fleet,
            released=lambda: self.released,
            sleep=_no_sleep,
            clock=lambda: 1_000,
        )

    async def start(self) -> _Bench:
        with patch.object(eng, "async_track_time_change") as track:
            await self.auto.async_start()
        self.track = track
        return self

    async def run(self, trigger: str = eng.TRIGGER_NIGHT) -> dict[str, Any]:
        def note(_hass, text, title, _id):
            self.notes.append((title, text))

        with (
            patch(
                "custom_components.openwrt_router.fleet.wifi_tuning_steps",
                lambda _hass: self.fleet.steps(),
            ),
            patch(
                "custom_components.openwrt_router.fleet.fleet_complete",
                lambda _hass: self.complete,
            ),
            patch(
                "homeassistant.components.persistent_notification.async_create", note
            ),
        ):
            return await self.auto.async_run(trigger)


def test_the_latch_is_a_code_constant_and_open():
    assert eng.WIFI_AUTO_RELEASED is True
    assert eng.wifi_auto_released() is True


async def test_off_on_delivery_and_then_no_router_is_called():
    bench = await _Bench().start()
    assert bench.auto.status()["state"] == "off"
    assert bench.auto.status()["enabled"] is False
    assert (await bench.run())["result"] == eng.RESULT_OFF
    await bench.auto._on_night()
    assert bench.fleet.calls == []
    assert bench.track.call_args.kwargs == {"hour": 3, "minute": 30, "second": 0}


async def test_closed_latch_wins_over_the_switch():
    bench = await _Bench().start()
    bench.auto.set_enabled(True)
    bench.released = False
    assert bench.auto.status()["state"] == "locked"
    assert (await bench.run())["result"] == "write_path_not_released"
    assert bench.fleet.calls == []


async def test_one_change_a_night_until_nothing_is_left():
    bench = await _Bench().start()
    bench.auto.set_enabled(True)
    before = bench.fleet.conflicts()
    first = await bench.run()
    assert first["result"] == "done" and first["applied"] == 1
    assert len(bench.fleet.writes) == 1
    assert bench.fleet.conflicts() < before
    assert bench.notes and "umgestellt" in bench.notes[0][1]
    await bench.run()
    assert len(bench.fleet.writes) == 2 and bench.fleet.conflicts() == 0
    calls = len(bench.fleet.calls)
    for _ in range(3):
        assert (await bench.run())["result"] == "nothing_to_do"
    assert len(bench.fleet.calls) == calls
    # quiet nights do not fill the history
    assert [r["result"] for r in bench.auto.runs] == ["nothing_to_do", "done", "done"]
    assert bench.store.saved["enabled"] is True


async def test_a_missing_router_stops_the_run_before_any_call():
    bench = await _Bench().start()
    bench.auto.set_enabled(True)
    bench.complete = False
    assert (await bench.run())["result"] == eng.RESULT_INCOMPLETE
    assert bench.fleet.calls == []
    assert bench.auto.paused is None


@pytest.mark.parametrize(
    ("fault", "result"),
    [
        ("stuck", "rolled_back"),
        ("refuse", "write_refused"),
        ("no_way_back", "rollback_failed"),
    ],
)
async def test_a_failed_change_pauses_until_an_admin_switches_on_again(fault, result):
    bench = await _Bench().start()
    bench.auto.set_enabled(True)
    step = next(s for s in bench.fleet.steps() if s.cls == CLASS_AUTO)
    getattr(bench.fleet, fault).add(step.radio.entry_id)
    if fault == "no_way_back":
        # takes the change, shows another channel, then takes nothing more
        original = bench.fleet.set_channel

        async def odd(entry_id, phy, channel):
            done = await original(entry_id, phy, channel)
            key = (entry_id, phy)
            bench.fleet.radios[key] = replace(
                bench.fleet.radios[key], channel=3, center=3
            )
            return done

        bench.fleet.set_channel = odd
    record = await bench.run()
    assert record["result"] == result
    assert bench.auto.paused == result
    assert bench.auto.status()["state"] == "paused"
    assert "pausiert" in bench.notes[-1][1]
    calls = len(bench.fleet.calls)
    assert (await bench.run())["result"] == eng.RESULT_PAUSED
    await bench.auto._on_night()
    assert len(bench.fleet.calls) == calls
    assert bench.auto.set_enabled(True)["state"] == "on"


async def test_a_channel_changed_elsewhere_does_not_pause():
    bench = await _Bench().start()
    bench.auto.set_enabled(True)
    steps = bench.fleet.steps()
    step = next(s for s in steps if s.cls == CLASS_AUTO)
    with (
        patch(
            "custom_components.openwrt_router.fleet.wifi_tuning_steps",
            lambda _hass: steps,
        ),
        patch(
            "custom_components.openwrt_router.fleet.fleet_complete", lambda _hass: True
        ),
        patch("homeassistant.components.persistent_notification.async_create"),
    ):
        await bench.fleet.set_channel(step.radio.entry_id, step.radio.phy, 11)
        bench.fleet.calls.clear()
        record = await bench.auto.async_run(eng.TRIGGER_NIGHT)
    assert record["result"] == "state_changed"
    assert bench.fleet.writes == [] and bench.auto.paused is None


async def test_switch_and_pause_survive_a_restart():
    stored = {
        "enabled": True,
        "paused": "rolled_back",
        "runs": [{"at": 5, "result": "rolled_back", "journal": []}, "junk"],
    }
    bench = await _Bench(store=_Store(stored)).start()
    assert bench.auto.status()["state"] == "paused"
    assert len(bench.auto.runs) == 1
    await bench.auto._on_night()
    assert bench.fleet.calls == []


async def test_only_one_run_at_a_time():
    bench = await _Bench().start()
    bench.auto.set_enabled(True)
    bench.auto.running = True
    assert (await bench.run())["result"] == eng.RESULT_BUSY
    assert bench.fleet.calls == []


def test_notification_names_router_and_channels_in_both_languages():
    record = {
        "result": "done",
        "journal": [
            {"router": "ap3", "radio": "phy0", "from": 1, "to": 6, "outcome": "applied"}
        ],
    }
    assert "ap3: Kanal 1 auf Kanal 6" in eng.notification_text(record, "de")[1]
    assert (
        "ap3: channel 1 changed to channel 6" in eng.notification_text(record, "en")[1]
    )


# --- what it would do on the real installation today ------------------------------------


def test_todays_real_channels_leave_nothing_for_the_automatic():
    """2.4 GHz is at its minimum; 5 GHz only improves over radar channels."""
    fleet = SimFleet(LAYOUT_2026_12_27)
    plan = fleet_plan(fleet.list(), mesh_pairs=MESH_2026_12_27)
    out = tuning_output(plan, fleet.list(), mesh_pairs=MESH_2026_12_27)
    assert out["state"] == "improvable_admin"
    assert (out["conflicts"], out["after_auto"], out["after_all"]) == (11, 11, 9)
    assert out["counts"] == {"auto": 0, "admin": 2, "never": 0}
    assert all(s["reasons"] == ["dfs_target"] for s in out["steps"])
    band24 = next(b for b in plan["bands"] if b["band"] == "2.4g")
    assert band24["conflicts"] == band24["minimum"] == 4


async def test_and_a_night_on_it_calls_no_router():
    bench = _Bench(LAYOUT_2026_12_27)
    bench.fleet.steps = lambda: tuning_steps(  # type: ignore[method-assign]
        fleet_plan(bench.fleet.list(), mesh_pairs=MESH_2026_12_27),
        bench.fleet.list(),
        mesh_pairs=MESH_2026_12_27,
    )
    await bench.start()
    bench.auto.set_enabled(True)
    assert (await bench.run())["result"] == "nothing_to_do"
    assert bench.fleet.calls == []
