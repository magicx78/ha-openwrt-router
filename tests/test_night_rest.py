"""Wi-Fi night rest (night_model, night_engine, night_views).

Simulated routers with the real follow controller next to the night rest:
an api whose ``set_wifi_state`` changes what the router's next poll shows,
a clock that only moves when a test moves it, and a store that survives a
"restart" (a new controller on the same data).
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator, Iterator
from dataclasses import replace
from datetime import date, datetime, timedelta
from functools import partial
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_testkit import FakeCoordinator, FakeEntry, MemoryStore, make_hass
from homeassistant.components.http import (
    KEY_AUTHENTICATED,
    KEY_HASS,
    KEY_HASS_USER,
)
from homeassistant.exceptions import HomeAssistantError

from custom_components.openwrt_router import follow_engine as fe
from custom_components.openwrt_router import night_engine as ne
from custom_components.openwrt_router import night_model as nm
from custom_components.openwrt_router import night_views as nv
from custom_components.openwrt_router import wifi_pass_engine as we
from custom_components.openwrt_router.const import (
    DATA_FOLLOW_CONTROLLER,
    OPTION_FOLLOW_FOLLOWERS,
    OPTION_FOLLOW_MASTER_ENABLED,
    OPTION_FOLLOW_NETWORKS,
)
from custom_components.openwrt_router.topology_panel import (
    _PANEL_ACCESS_KEY,
    _PANEL_VIEW_DISABLED_KEY,
)

BERLIN = ZoneInfo("Europe/Berlin")
MON = datetime(2026, 12, 28, 12, 0, tzinfo=BERLIN)  # a Monday
GUEST = nm.NightConfig(enabled=True, networks=("Gast",))


def radio(
    section: str, ssid: str = "Gast", band: str = "2.4g", on: bool = True, **more: Any
) -> dict[str, Any]:
    return {
        "uci_section": section,
        "ifname": "",
        "ssid": ssid,
        "band": band,
        "enabled": on,
        "is_guest": ssid == "Gast",
        "mode": "ap",
        **more,
    }


def client(mac: str, ssid: str, ip: str = "", hostname: str = "") -> dict[str, Any]:
    return {"mac": mac, "ssid": ssid, "ip": ip, "hostname": hostname}


class SavingStore(MemoryStore):
    """A store whose immediate save can fail."""

    broken = False

    async def async_save(self, data: Any) -> None:
        if self.broken:
            raise OSError("disk full")
        self.async_delay_save(lambda: data)


class World:
    """Simulated routers, one clock, the real controllers."""

    def __init__(self) -> None:
        self.hass = make_hass()
        self.hass.config.language = "de"
        self.hass.is_stopping = False
        self.hass.async_create_background_task = MagicMock(side_effect=self._task)
        self.tasks: list[asyncio.Task[Any]] = []
        self.when = MON
        self.mono = 1000.0
        self.store = SavingStore()
        self.truth: dict[str, list[dict[str, Any]]] = {}
        self.coords: dict[str, FakeCoordinator] = {}
        self.apis: dict[str, Any] = {}
        self.entries: dict[str, FakeEntry] = {}
        self.writes: list[tuple[str, str, bool]] = []
        self.fail: dict[str, Any] = {}
        self.issues: dict[str, dict[str, str]] = {}
        self.hass.data[fe.DATA_FOLLOW_STORE] = fe._UplinkMemory(
            MemoryStore(), loaded=True
        )
        self.follow = fe.FollowController(self.hass, now=lambda: self.mono)
        self.hass.data[DATA_FOLLOW_CONTROLLER] = self.follow
        self.night: ne.NightRest = None  # type: ignore[assignment]

    def _task(self, coro: Any, name: str, eager_start: bool = True) -> Any:
        task = asyncio.get_running_loop().create_task(coro, name=name)
        self.tasks.append(task)
        return task

    async def start(self, config: nm.NightConfig | None = None) -> None:
        """(Re)start Home Assistant: a new controller on the stored data."""
        for coord in self.coords.values():
            coord._listeners.clear()
        self.night = self.hass.data[ne.DATA_KEY] = ne.NightRest(
            self.hass,
            store=self.store,
            monotonic=lambda: self.mono,
            now=lambda: self.when,
        )
        await self.night.async_start()
        for entry_id in self.entries:
            self._register(entry_id)
        if config is not None:
            self.night.set_config(config)
        await self.settle()

    def _register(self, entry_id: str) -> None:
        args = self.entries[entry_id], self.apis[entry_id], self.coords[entry_id]
        self.follow.register(*args)
        if self.night is not None:
            self.night.register(*args)

    def router(self, entry_id: str, *radios: dict[str, Any], **kw: Any) -> None:
        entry = FakeEntry(entry_id, title=f"T-{entry_id}", options=kw.get("options"))
        self.hass.entries.append(entry)
        self.truth[entry_id] = [dict(r) for r in radios]
        coord = FakeCoordinator(
            SimpleNamespace(
                wifi_radios=[dict(r) for r in radios],
                ap_interfaces=[],
                sta_interfaces=list(kw.get("sta", ())),
                clients=list(kw.get("clients", ())),
            )
        )
        coord.async_request_refresh = AsyncMock(
            side_effect=partial(self.poll, entry_id)
        )
        api = MagicMock()
        api.set_wifi_state = AsyncMock(side_effect=partial(self._write, entry_id))
        api.async_close = AsyncMock()
        self.entries[entry_id], self.coords[entry_id] = entry, coord
        self.apis[entry_id] = api
        self._register(entry_id)

    async def _write(self, entry_id: str, section: str, enabled: bool) -> bool:
        self.writes.append((entry_id, section, enabled))
        if (behaviour := self.fail.get(entry_id)) is not None:
            if isinstance(behaviour, Exception):
                raise behaviour
            return behaviour
        self.set(entry_id, section, enabled)
        return True

    def set(self, entry_id: str, section: str, enabled: bool) -> None:
        """What really holds on the router; the next poll shows it."""
        for r in self.truth[entry_id]:
            if r["uci_section"] == section:
                r["enabled"] = enabled

    def on(self, entry_id: str, section: str) -> bool:
        return next(
            r["enabled"] for r in self.truth[entry_id] if r["uci_section"] == section
        )

    async def poll(self, entry_id: str, success: bool = True) -> None:
        coord = self.coords[entry_id]
        if success:
            coord.data.wifi_radios = [dict(r) for r in self.truth[entry_id]]
        coord.poll(success=success)

    async def settle(self) -> None:
        while self.tasks:
            await self.tasks.pop(0)

    async def minute(self, *offline: str) -> None:
        for entry_id in self.entries:
            await self.poll(entry_id, entry_id not in offline)
        self.night._on_minute()
        await self.settle()

    async def go(self, hour: int, minute: int = 0, *offline: str) -> None:
        """Move to the next ``hour:minute`` and let ten minutes pass there."""
        target = self.when.replace(hour=hour, minute=minute)
        if target <= self.when:
            target += timedelta(days=1)
        self.mono += (target - self.when).total_seconds()
        self.when = target
        for _ in range(3):
            await self.minute(*offline)

    async def wait(self, minutes: int, *offline: str) -> None:
        for _ in range(minutes):
            self.mono += 60
            self.when += timedelta(minutes=1)
            await self.minute(*offline)

    def by_hand(self, entry_id: str, section: str, enabled: bool) -> None:
        """What the Wi-Fi switch of Home Assistant does after its write."""
        self.set(entry_id, section, enabled)
        r = next(r for r in self.truth[entry_id] if r["uci_section"] == section)
        fe.async_after_manual_switch(
            self.hass, entry_id, r["ssid"], r["band"], enabled, None
        )
        ne.async_night_after_switch(
            self.hass, entry_id, section, r["ssid"], r["band"], enabled
        )


@pytest.fixture
def world() -> Iterator[World]:
    w = World()

    async def no_pause(_seconds: float) -> None:
        return None

    with (
        patch.object(ne, "async_track_time_change"),
        patch.object(ne, "local_macs", return_value=frozenset()),
        patch.object(ne, "_async_pause", no_pause),
        patch.object(fe, "_async_pause", no_pause),
        patch.object(
            ne,
            "async_raise_issue",
            lambda _h, iid, _k, _s, ph: w.issues.update({iid: ph}),
        ),
        patch.object(ne, "async_clear_issue", lambda _h, iid: w.issues.pop(iid, None)),
        patch.object(fe, "async_raise_issue"),
        patch.object(fe, "async_clear_issue"),
        patch(
            "homeassistant.components.network.async_get_source_ip",
            AsyncMock(return_value="192.0.2.5"),
        ),
    ):
        yield w


# --- the clock ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("start", "end", "clock", "night"),
    [
        ("23:00", "06:00", "22:59", None),
        ("23:00", "06:00", "23:00", "2026-12-28"),
        ("23:00", "06:00", "05:59", "2026-12-27"),
        ("23:00", "06:00", "06:00", None),
        ("01:00", "05:00", "00:59", None),
        ("01:00", "05:00", "01:00", "2026-12-28"),
        ("01:00", "05:00", "05:00", None),
    ],
)
def test_night_of(start: str, end: str, clock: str, night: str | None) -> None:
    cfg = nm.NightConfig(True, ("x",), start, end)
    hour, minute = map(int, clock.split(":"))
    found = nm.night_of(cfg, MON.replace(hour=hour, minute=minute))
    assert found == (date.fromisoformat(night) if night else None)


def test_the_day_is_the_one_the_night_begins_on() -> None:
    cfg = nm.NightConfig(True, ("x",), days=(4,))  # Friday
    friday = datetime(2027, 1, 1, 23, 30)
    assert nm.night_of(cfg, friday) == friday.date()
    assert nm.night_of(cfg, friday + timedelta(hours=3)) == friday.date()
    assert nm.night_of(cfg, friday + timedelta(days=1)) is None
    assert nm.next_start(cfg, MON) == datetime(2027, 1, 1, 23, 0)
    assert nm.end_of(cfg, friday.date()) == datetime(2027, 1, 2, 6, 0)


@pytest.mark.parametrize(
    "raw",
    [
        None,
        [],
        {},
        {**GUEST.to_dict(), "start": "24:00"},
        {**GUEST.to_dict(), "end": "6:00"},
        {**GUEST.to_dict(), "days": [7]},
        {**GUEST.to_dict(), "days": [True]},
        {**GUEST.to_dict(), "networks": [""]},
        {**GUEST.to_dict(), "networks": ["x" * 33]},
        {**GUEST.to_dict(), "enabled": "yes"},
    ],
)
def test_unusable_settings_mean_off(raw: Any) -> None:
    assert nm.config_from(raw).active is False


def test_settings_survive_the_store() -> None:
    assert nm.config_from(GUEST.to_dict()) == GUEST
    assert nm.NightConfig().enabled is False
    assert nm.NightConfig(True, ("x",), "06:00", "06:00").active is False


# --- nights and mornings ----------------------------------------------------------------


async def test_off_by_default_does_nothing(world: World) -> None:
    world.router("gw", radio("g"))
    await world.start()
    await world.go(23)
    await world.go(6)
    assert world.writes == [] and world.store.saved == []


async def test_only_chosen_networks_go_off_and_come_back(world: World) -> None:
    world.router("gw", radio("g"), radio("h", "Heim"), radio("g5", band="5g"))
    world.router("ap", radio("g"))
    await world.start(GUEST)
    await world.go(22, 59)
    assert world.writes == []
    await world.go(23)
    assert sorted(world.writes) == [
        ("ap", "g", False),
        ("gw", "g", False),
        ("gw", "g5", False),
    ]
    await world.go(5, 59)
    assert len(world.writes) == 3 and world.on("gw", "h")
    await world.go(6)
    assert len(world.writes) == 6
    assert all(world.on(*k) for k in (("gw", "g"), ("gw", "g5"), ("ap", "g")))
    assert world.night.held == {} and world.issues == {}


async def test_a_network_that_was_off_stays_off(world: World) -> None:
    world.router("gw", radio("g", on=False), radio("g5", band="5g"))
    await world.start(GUEST)
    await world.go(23)
    await world.go(6)
    assert world.writes == [("gw", "g5", False), ("gw", "g5", True)]
    assert not world.on("gw", "g")


async def test_switched_off_just_before_the_night_with_an_old_poll(
    world: World,
) -> None:
    world.router("gw", radio("g"))
    await world.start(GUEST)
    await world.go(22, 59)
    world.by_hand("gw", "g", False)  # no poll since then
    world.when = world.when.replace(hour=23, minute=0)
    world.night._on_minute()
    await world.settle()
    await world.go(6)
    assert world.writes == [] and not world.on("gw", "g")


async def test_switched_on_in_the_night_stays_on(world: World) -> None:
    world.router("gw", radio("g"))
    world.router("ap", radio("g"))
    await world.start(GUEST)
    await world.go(23)
    world.by_hand("gw", "g", True)  # in Home Assistant
    world.set("ap", "g", True)  # at the router itself
    await world.wait(20)
    await world.start()  # also after a restart
    await world.wait(20)
    assert world.on("gw", "g") and world.on("ap", "g")
    await world.go(6)
    assert len(world.writes) == 2
    await world.go(23)  # the next night is a new one
    assert not world.on("gw", "g") and not world.on("ap", "g")


async def test_switched_off_by_hand_in_the_night_stays_off(world: World) -> None:
    world.router("gw", radio("g"))
    await world.start(GUEST)
    await world.go(23)
    world.by_hand("gw", "g", False)
    await world.go(6)
    assert world.writes == [("gw", "g", False)] and not world.on("gw", "g")


# --- restarts and outages ----------------------------------------------------------------


async def test_home_assistant_restarts_in_the_night(world: World) -> None:
    world.router("gw", radio("g"))
    await world.start(GUEST)
    await world.go(23)
    await world.start()
    await world.wait(5)
    assert world.writes == [("gw", "g", False)]
    await world.go(6)
    assert world.on("gw", "g")


async def test_home_assistant_is_away_in_the_morning(world: World) -> None:
    world.router("gw", radio("g"))
    await world.start(GUEST)
    await world.go(23)
    world.when += timedelta(hours=10)
    await world.start()
    assert world.on("gw", "g")


async def test_home_assistant_is_away_until_the_next_night(world: World) -> None:
    world.router("gw", radio("g"))
    await world.start(GUEST)
    await world.go(23)
    world.when += timedelta(days=1)
    await world.start()
    assert world.writes == [("gw", "g", False)]
    await world.go(6)
    assert world.on("gw", "g") and world.night.held == {}


async def test_a_crash_between_record_and_write(world: World) -> None:
    world.router("gw", radio("g"))
    await world.start(GUEST)
    await world.go(23)
    world.set("gw", "g", True)  # as if the write had never reached the router
    world.coords["gw"].data.wifi_radios[0]["enabled"] = True
    world.store.data["held"][0]["off"] = False
    await world.start()
    await world.wait(1)
    assert not world.on("gw", "g")
    await world.go(6)
    assert world.on("gw", "g")


async def test_the_router_is_away_in_the_morning(world: World) -> None:
    world.router("gw", radio("g"))
    await world.start(GUEST)
    await world.go(23)
    await world.go(6, 0, "gw")
    assert world.issues == {}
    await world.wait(20, "gw")
    assert world.issues == {ne.ISSUE_STILL_OFF: {"networks": "Gast (T-gw)"}}
    await world.wait(2)
    assert world.on("gw", "g") and world.issues == {} and world.night.held == {}


async def test_the_router_comes_back_in_the_middle_of_the_night(world: World) -> None:
    world.router("gw", radio("g"))
    await world.start(GUEST)
    await world.go(23, 0, "gw")
    assert world.writes == []
    await world.wait(2)
    assert not world.on("gw", "g")
    await world.go(6)
    assert world.on("gw", "g")


@pytest.mark.parametrize(
    "failure", [False, RuntimeError("x"), HomeAssistantError("busy")]
)
async def test_the_morning_is_tried_until_it_works(world: World, failure: Any) -> None:
    world.router("gw", radio("g"))
    await world.start(GUEST)
    await world.go(23)
    world.fail["gw"] = failure
    await world.go(6)
    await world.wait(120)
    tries = len(world.writes) - 1
    assert 8 <= tries <= 13  # not every minute: each write reloads the Wi-Fi
    assert ne.ISSUE_STILL_OFF in world.issues
    world.fail.clear()
    await world.wait(16)
    assert world.on("gw", "g") and world.issues == {}


async def test_switching_off_gives_up_for_the_night(world: World) -> None:
    world.router("gw", radio("g"))
    await world.start(GUEST)
    world.fail["gw"] = False
    await world.go(23)
    await world.wait(180)
    assert len(world.writes) == nm.OFF_TRIES
    world.fail.clear()
    await world.go(6)
    assert len(world.writes) == nm.OFF_TRIES and world.night.held == {}


async def test_nothing_goes_off_when_the_record_cannot_be_saved(world: World) -> None:
    world.router("gw", radio("g"))
    await world.start(GUEST)
    world.store.broken = True
    await world.go(23)
    assert world.writes == [] and world.night.held == {}
    world.store.broken = False
    await world.wait(1)
    assert not world.on("gw", "g")


async def test_a_router_that_hides_a_disabled_network(world: World) -> None:
    """netifd need not list a disabled network: missing is not switched on."""
    world.router("gw", radio("g"), radio("h", "Heim"))
    await world.start(GUEST)
    real = world.poll

    async def poll(entry_id: str, success: bool = True) -> None:
        await real(entry_id, success)
        data = world.coords[entry_id].data
        data.wifi_radios = [r for r in data.wifi_radios if r["enabled"]]

    world.poll = poll  # type: ignore[method-assign]
    world.coords["gw"].async_request_refresh = AsyncMock(
        side_effect=partial(poll, "gw")
    )
    await world.go(23)
    await world.wait(10)
    await world.go(6)
    assert world.writes == [("gw", "g", False), ("gw", "g", True)]
    assert world.on("gw", "g") and world.night.held == {}


async def test_a_deleted_network_is_given_up(world: World) -> None:
    world.router("gw", radio("g"), radio("h", "Heim"))
    await world.start(GUEST)
    await world.go(23)
    world.truth["gw"] = world.truth["gw"][1:]
    world.fail["gw"] = False
    await world.go(6)
    await world.wait(400)
    assert world.night.held == {} and world.issues == {}


async def test_a_removed_router_gets_its_network_back(world: World) -> None:
    world.router("gw", radio("g"))
    world.router("ap", radio("g"))
    await world.start(GUEST)
    await world.go(23)
    for entry_id in ("gw", "ap"):
        world.night.unregister(entry_id)
    world.fail["ap"] = RuntimeError("away")
    with patch(
        "homeassistant.components.persistent_notification.async_create"
    ) as notice:
        await world.night.async_forget_router("gw")
        notice.assert_not_called()
        await world.night.async_forget_router("ap")
        assert "Gast" in notice.call_args[0][1]
    assert world.on("gw", "g") and world.night.held == {}


# --- settings in the middle of a night --------------------------------------------------------


async def test_switching_the_night_rest_off_brings_networks_back(world: World) -> None:
    world.router("gw", radio("g"))
    await world.start(GUEST)
    await world.go(23)
    world.night.set_config(nm.NightConfig(False, ("Gast",)))
    await world.settle()
    assert world.on("gw", "g")
    world.night.set_config(GUEST)  # and on again at once: off again
    await world.wait(6)
    assert not world.on("gw", "g")
    await world.go(6)
    assert world.on("gw", "g")


async def test_taking_a_network_out_brings_it_back(world: World) -> None:
    world.router("gw", radio("g"), radio("h", "Heim"))
    await world.start(nm.NightConfig(True, ("Gast", "Heim")))
    await world.go(23)
    assert not world.on("gw", "g") and not world.on("gw", "h")
    world.night.set_config(nm.NightConfig(True, ("Heim",)))
    await world.wait(1)
    assert world.on("gw", "g") and not world.on("gw", "h")
    await world.go(6)
    assert world.on("gw", "h")


async def test_skip_this_night(world: World) -> None:
    world.router("gw", radio("g"))
    await world.start(GUEST)
    await world.go(23)
    world.night.set_skipped(True)
    await world.wait(3)
    assert world.on("gw", "g")
    await world.start()  # the wish survives a restart
    await world.wait(3)
    assert world.on("gw", "g")
    await world.go(23)
    assert not world.on("gw", "g")


async def test_a_repeated_hour_does_not_begin_the_night_again(world: World) -> None:
    world.when = datetime(2026, 10, 24, 20, 0, tzinfo=BERLIN)
    world.router("gw", radio("g"))
    await world.start(nm.NightConfig(True, ("Gast",), "23:00", "02:30"))
    await world.go(23)
    await world.go(2, 30)
    assert world.on("gw", "g")
    world.when = world.when.replace(hour=2, minute=5, fold=1)
    await world.minute()
    assert world.on("gw", "g") and len(world.writes) == 2


# --- never a link between routers ------------------------------------------------------------


async def test_links_and_uplinks_are_never_switched(world: World) -> None:
    cfg = nm.NightConfig(True, ("Netz", "Mesh", "WAN", "Rätsel"))
    world.router(
        "gw",
        radio("a", "Netz"),
        radio("m", "Mesh", mode="mesh"),
        radio("s", "WAN", mode="sta"),
        radio("u", "Rätsel", mode=""),
    )
    # a repeater that hangs on "Netz", away since the start of the night
    world.router("rep", radio("r", "Heim"), sta=({"ssid": "Netz", "ifname": "x"},))
    await world.start(cfg)
    await world.go(23, 0, "rep")
    assert world.writes == []
    assert world.night.blocked()["Netz"] == ne.BLOCK_UPLINK


async def test_the_network_of_home_assistant_and_routers_stays_on(
    world: World,
) -> None:
    world.router(
        "gw",
        radio("g"),
        radio("h", "Heim"),
        radio("i", "IoT"),
        clients=(
            client("02:00:00:00:00:01", "Gast", "192.0.2.5"),
            client("02:00:00:00:00:02", "Heim"),
        ),
    )
    with patch.object(
        ne,
        "build_known_fleet",
        return_value=SimpleNamespace(macs={"02:00:00:00:00:02": "ap"}),
    ):
        await world.start(nm.NightConfig(True, ("Gast", "Heim", "IoT")))
        await world.go(23)
    assert world.writes == [("gw", "i", False)]
    assert world.night.blocked() == {"Gast": ne.BLOCK_HOME_ASSISTANT}


# --- master router ------------------------------------------------------------------------------


def master(world: World, *followers: str) -> dict[str, Any]:
    return {
        OPTION_FOLLOW_MASTER_ENABLED: True,
        OPTION_FOLLOW_FOLLOWERS: list(followers),
        OPTION_FOLLOW_NETWORKS: ["Gast"],
    }


async def test_master_and_followers_come_back_as_they_were(world: World) -> None:
    world.router("gw", radio("g"), options=master(world, "ap", "off"))
    world.router("ap", radio("g"))
    world.router("off", radio("g", on=False))  # off by hand before the night
    await world.start(GUEST)
    await world.go(23)
    await world.wait(10)
    await world.go(6)
    await world.wait(10)
    assert sorted(world.writes) == [
        ("ap", "g", False),
        ("ap", "g", True),
        ("gw", "g", False),
        ("gw", "g", True),
    ]
    assert not world.on("off", "g")


async def test_off_by_hand_at_the_master_counts_for_its_followers(
    world: World,
) -> None:
    world.router("gw", radio("g"), options=master(world, "ap"))
    world.router("ap", radio("g"), radio("g5", band="5g"))
    await world.start(GUEST)
    await world.go(23)
    world.by_hand("gw", "g", False)
    await world.go(6)
    assert not world.on("gw", "g")
    assert not world.on("ap", "g") and not world.on("ap", "g5")


async def test_on_by_hand_at_the_master_wakes_its_followers(world: World) -> None:
    world.router("gw", radio("g"), options=master(world, "ap"))
    world.router("ap", radio("g"))
    await world.start(GUEST)
    await world.go(23)
    world.by_hand("gw", "g", True)
    await world.wait(20)
    assert world.on("gw", "g") and world.on("ap", "g")


async def test_a_follower_that_still_owes_an_off_stays_off(world: World) -> None:
    world.router("gw", radio("g"), options=master(world, "ap"))
    world.router("ap", radio("g"))
    await world.start(GUEST)
    await world.go(22, 50, "ap")
    world.by_hand("gw", "g", False)
    await world.go(23, 0, "ap")
    await world.wait(5)  # back in the night: the master's change arrives first
    assert not world.on("ap", "g")
    await world.go(6)
    assert not world.on("ap", "g") and not world.on("gw", "g")


# --- automatic channel choice ----------------------------------------------------------------------


async def test_a_silent_radio_is_told_to_the_channel_choice(world: World) -> None:
    world.router("gw", radio("g"), radio("h", "Heim"), radio("g5", band="5g"))
    await world.start(GUEST)
    assert ne.night_rest_dark(world.hass) is False
    await world.go(23)
    assert ne.night_rest_dark(world.hass) is True  # 5 GHz sends nothing now
    await world.go(6)
    assert ne.night_rest_dark(world.hass) is False


# --- routes --------------------------------------------------------------------------------------------


@contextlib.asynccontextmanager
async def http(hass: Any) -> AsyncIterator[TestClient]:
    users = {n: SimpleNamespace(is_admin=n == "admin") for n in ("admin", "user")}

    @web.middleware
    async def login(request: web.Request, handler: Any) -> Any:
        if name := request.headers.get("X-Test-User"):
            request[KEY_AUTHENTICATED] = True
            request[KEY_HASS_USER] = users[name]
        return await handler(request)

    app = web.Application(middlewares=[login])
    app[KEY_HASS] = hass
    for view in (nv.NightRestView, nv.NightRestSettingsView, nv.NightRestSkipView):
        view().register(hass, app, app.router)
    async with TestClient(TestServer(app)) as test_client:
        yield test_client


ADMIN, USER = {"X-Test-User": "admin"}, {"X-Test-User": "user"}
CAM = "02:00:00:00:00:0c"


async def test_routes(world: World) -> None:
    world.router(
        "gw",
        radio("g"),
        radio("h", "Heim"),
        radio("i", "IoT"),
        radio("n", "Netz"),
        clients=(
            client(CAM, "IoT", hostname="cam"),
            client("02:00:00:00:00:0d", "Heim", "127.0.0.1"),
        ),
        sta=({"ssid": "Netz", "ifname": "x"},),
    )
    await world.start()
    hass = world.hass
    settings, skip = f"{nv.URL}/settings", f"{nv.URL}/skip"
    want = {
        "enabled": True,
        "networks": ["Gast"],
        "start": "23:00",
        "end": "06:00",
        "days": [0, 1, 2, 3, 4, 5, 6],
    }
    with (
        patch.object(nv, "_known_macs", return_value={CAM}),
        patch.object(nv.dt_util, "now", lambda: world.when),
        patch.object(nv.dt_util, "get_default_time_zone", lambda: BERLIN),
    ):
        async with http(hass) as web_client:
            assert (await web_client.get(nv.URL)).status == 401
            assert (await web_client.get(nv.URL, headers=USER)).status == 403
            body = await (await web_client.get(nv.URL, headers=ADMIN)).json()
            assert body["state"] == "off" and body["enabled"] is False
            by_name = {n["ssid"]: n for n in body["networks"]}
            assert body["networks"][0]["ssid"] == "Gast"  # guest first
            assert by_name["IoT"]["night_devices"] == [
                {"name": "cam", "why": "home_assistant"}
            ]
            assert by_name["Netz"]["blocked"] == "uplink"
            assert by_name["Heim"]["own_device"] is True

            for bad in (
                {},
                {**want, "start": "25:00"},
                {**want, "days": [9]},
                {**want, "networks": "Gast"},
                {**want, "x": 1},
            ):
                resp = await web_client.post(settings, headers=ADMIN, json=bad)
                assert resp.status == 400, bad
            for change, code in (
                ({"networks": []}, "empty"),
                ({"networks": ["Netz"], "confirmed": True}, "blocked"),
                ({"networks": ["IoT"]}, "confirm_required"),
                ({"networks": ["Heim"]}, "confirm_required"),
            ):
                resp = await web_client.post(
                    settings, headers=ADMIN, json={**want, **change}
                )
                assert resp.status == 409
                assert (await resp.json())["code"] == code
            assert world.night.config.enabled is False
            assert (
                await web_client.post(settings, headers=USER, json=want)
            ).status == 403

            resp = await web_client.post(settings, headers=ADMIN, json=want)
            body = await resp.json()
            assert resp.status == 200 and body["state"] == "waiting"
            assert body["next_start"] == "2026-12-28T23:00:00+01:00"

            await world.go(23)
            body = await (await web_client.get(nv.URL, headers=ADMIN)).json()
            assert body["state"] == "resting"
            assert body["until"] == "2026-12-29T06:00:00+01:00"
            resp = await web_client.post(skip, headers=ADMIN, json={"skip": True})
            body = await resp.json()
            assert body["skipped"] is True and body["state"] == "waiting"
            await world.settle()
            assert world.on("gw", "g")

            hass.data[_PANEL_ACCESS_KEY] = {"gw": True}  # panel open to all
            body = await (await web_client.get(nv.URL, headers=USER)).json()
            assert body["can_manage"] is False
            assert body["networks"] == [
                {"ssid": "Gast", "selected": True, "guest": True, "on": True}
            ]
            hass.data[_PANEL_VIEW_DISABLED_KEY] = True
            assert (await web_client.get(nv.URL, headers=ADMIN)).status == 410


async def test_a_router_without_an_answer_since_the_start_keeps_name_and_guest_mark(
    world: World,
) -> None:
    """Seen in a test Home Assistant: the page showed the id of the entry."""
    world.router("r1", radio("guest0", "Beispiel-Gast"))
    await world.start(nm.NightConfig(enabled=True, networks=("Beispiel-Gast",)))
    await world.go(23)
    assert world.writes == [("r1", "guest0", False)]
    left = world.entries.pop("r1")
    await world.start()  # Home Assistant restarts, the router is down
    world.entries["r1"] = left
    await world.go(6)
    with (
        patch.object(nv.dt_util, "now", lambda: world.when),
        patch.object(nv, "night_devices", return_value={}),
    ):
        body = nv.overview(world.hass, world.night, admin=True)
    assert body["waking"] == [{"ssid": "Beispiel-Gast", "router": "T-r1", "late": False}]
    assert body["networks"][0]["guest"] is True
    assert body["networks"][0]["on"] is None


def _end_by_skip(world: World) -> None:
    world.night.set_skipped(True)


def _end_by_switching_off(world: World) -> None:
    world.night.set_config(replace(GUEST, enabled=False))


def _end_by_other_networks(world: World) -> None:
    world.night.set_config(replace(GUEST, networks=("Heim",)))


async def _off_without_a_new_poll(world: World) -> None:
    """23:00: switched off, but the coordinator still has the poll from before."""
    world.router("gw", radio("g"))
    await world.start(GUEST)
    world.coords["gw"].async_request_refresh = AsyncMock()  # debounced
    world.when = world.when.replace(hour=23)
    world.night.check()
    await world.settle()
    assert world.writes == [("gw", "g", False)]


@pytest.mark.parametrize(
    "end", [_end_by_skip, _end_by_switching_off, _end_by_other_networks]
)
async def test_an_old_poll_does_not_end_the_record(world: World, end: Any) -> None:
    """Found in the review: the network stayed off for good."""
    await _off_without_a_new_poll(world)
    end(world)
    await world.settle()
    await world.wait(20)
    assert world.writes == [("gw", "g", False), ("gw", "g", True)]
    assert world.on("gw", "g") and world.night.held == {}


async def test_an_old_poll_and_a_router_that_refuses_at_first(world: World) -> None:
    await _off_without_a_new_poll(world)
    world.fail["gw"] = False
    world.night.set_skipped(True)
    await world.settle()
    await world.wait(3)
    assert not world.on("gw", "g") and world.night.held
    del world.fail["gw"]
    await world.wait(20)
    assert world.on("gw", "g") and world.night.held == {}


async def test_a_restart_before_the_new_poll(world: World) -> None:
    await _off_without_a_new_poll(world)
    await world.start()  # the poll it starts with still says "on"
    world.night.set_skipped(True)
    await world.settle()
    await world.wait(20)
    assert world.on("gw", "g") and world.night.held == {}


async def test_a_crash_before_the_command_ends_in_the_morning(world: World) -> None:
    """The record exists, the router never heard of it and refuses writes."""
    await _off_without_a_new_poll(world)
    world.set("gw", "g", True)
    world.fail["gw"] = False
    await world.start()
    world.night.set_skipped(True)
    await world.settle()
    await world.wait(14)
    assert world.on("gw", "g") and world.night.held == {} and world.issues == {}


# --- the Wi-Fi password changes at the same time ---------------------------------


async def test_the_night_waits_for_a_password_change(world: World) -> None:
    """No switching of the night rest while the routers change a password."""
    change = we.WifiPassword(world.hass, store=MemoryStore())
    world.hass.data[we.DATA_KEY] = change
    world.router("gw", radio("g"), radio("g5", band="5g"))
    await world.start(GUEST)
    change.run = we.Run("Gast", 0, [])
    await world.go(23)
    assert world.writes == []
    change.run.state = we.DONE
    await world.wait(3)
    assert not world.on("gw", "g") and not world.on("gw", "g5")

    # and in the morning: off, but not forgotten
    world.writes.clear()
    change.run = we.Run("Gast", 0, [])
    await world.go(6)
    assert world.writes == [] and world.night.held
    change.run.state = we.REVERTED
    await world.wait(3)
    assert world.on("gw", "g") and world.on("gw", "g5")
    assert world.night.held == {}


async def test_a_night_under_way_stops_for_a_password_change(world: World) -> None:
    """At most the write that already runs; the rest comes afterwards."""
    change = we.WifiPassword(world.hass, store=MemoryStore())
    world.hass.data[we.DATA_KEY] = change
    world.router("gw", radio("g"), radio("g5", band="5g"))
    await world.start(GUEST)
    write = world.apis["gw"].set_wifi_state.side_effect

    async def begins(section: str, enabled: bool) -> bool:
        change.run = we.Run("Gast", 0, [])
        return await write(section, enabled)

    world.apis["gw"].set_wifi_state.side_effect = begins
    await world.go(23)
    assert len(world.writes) == 1
    world.apis["gw"].set_wifi_state.side_effect = write
    change.run.state = we.DONE
    await world.wait(3)
    assert not world.on("gw", "g") and not world.on("gw", "g5")


# --- the device registry on old and new cores ---------------------------------------


class _NewEntry:
    """A device entry of HA 2026.12+: one config entry, the old name is deprecated."""

    connections = {("mac", CAM.upper())}
    config_entry_id = "tuya_entry"

    @property
    def config_entries(self) -> set[str]:
        raise AssertionError("deprecated, stops working in 2027.10")


class _NewDevices:
    """``DeviceRegistry.devices`` of HA 2026.12+: iterable, no mapping any more."""

    def __iter__(self) -> Iterator[Any]:
        return iter([_NewEntry()])


def test_known_macs_reads_the_registry_of_old_and_new_cores() -> None:
    old = SimpleNamespace(
        connections={("mac", CAM.upper())}, config_entries={"tuya_entry"}
    )
    registries = (
        SimpleNamespace(devices=_NewDevices()),
        SimpleNamespace(devices={"dev1": old}, async_get={"dev1": old}.get),
    )
    hass = MagicMock()
    for domain, want in (("tuya", {CAM.lower()}), ("openwrt_router", set())):
        hass.config_entries.async_get_entry.return_value = SimpleNamespace(
            domain=domain
        )
        for registry in registries:
            with patch.object(nv.dr, "async_get", return_value=registry):
                assert nv._known_macs(hass) == want
