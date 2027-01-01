"""Holiday mode, new devices, weekly report, internet log, master router:
20 rounds each (Q12, the modules the first count left out).

Three of them have one instance per Home Assistant that never ends (holiday
mode, new devices, weekly report): one timer and one bus listener, whatever
the routers do. Two live with their routers (internet log, master router):
the last router takes them along. Counted per round: what is subscribed,
what runs, and how much every container of the instance holds. Nothing may
grow from round to round, and a poll that ends after the unload may not
bring a router back.

The worlds come from the tests of each module.
"""

from __future__ import annotations

import dataclasses
from collections.abc import AsyncIterator, Iterator
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import test_follow_engine as follow_kit
import test_internet_log_engine as ilog_kit
import test_new_devices as new_kit
import test_vacation as trip_kit
import test_weekly_report as week_kit
from core_testkit import FakeEntry, MemoryStore, make_hass
from homeassistant.core import HomeAssistant
from homeassistant.helpers import frame
from test_internet_log_engine import clock  # noqa: F401 - fixture
from test_new_devices import world  # noqa: F401 - fixture
from test_unload_counts_engines_q12 import ROUNDS, Subscriptions, unfinished
from test_vacation import trip  # noqa: F401 - fixture

from custom_components.openwrt_router import follow_engine as fe
from custom_components.openwrt_router import internet_log_engine as il
from custom_components.openwrt_router import newcomer_engine as ne
from custom_components.openwrt_router import vacation_engine as ve
from custom_components.openwrt_router import vacation_model as vm
from custom_components.openwrt_router import weekly_engine as we
from custom_components.openwrt_router.const import (
    DATA_FOLLOW_CONTROLLER,
    DATA_NEWCOMERS,
    DATA_WEEKLY_REPORT,
    EVENT_NEW_DEVICE,
)


def sizes(obj: Any) -> dict[str, int]:
    """How much every container of an instance holds."""
    if dataclasses.is_dataclass(obj):
        names = [f.name for f in dataclasses.fields(obj)]
    else:
        names = list(vars(obj))
    found = {}
    for name in names:
        value = getattr(obj, name, None)
        if isinstance(value, (dict, list, set, frozenset, tuple)):
            found[name] = len(value)
    return found


def listens(hass: Any) -> int:
    return hass.bus.async_listen.call_count


# ======================================================================================
# Holiday mode
# ======================================================================================


async def test_holiday_mode_is_set_up_once_whatever_the_routers_do() -> None:
    """Every router's set-up asks for it: one controller, one minute timer,
    one listener for new devices, the routes once."""
    hass = make_hass()
    timers = Subscriptions()
    routes = MagicMock()
    with (
        patch.object(ve, "async_track_time_change", timers),
        patch.object(ve, "Store", lambda *_: MemoryStore()),
        patch(
            "custom_components.openwrt_router.vacation_views."
            "async_register_vacation_views",
            routes,
        ),
    ):
        for _ in range(ROUNDS):
            await ve.async_setup_vacation(hass)
    engine = ve.async_get_vacation(hass)
    assert engine is not None
    assert timers.made == 1 and len(timers.active) == 1
    assert listens(hass) == 1 and routes.call_count == 1
    print(f"\nQ12 holiday mode: timers=1 listeners=1 sizes={sizes(engine)}")


async def test_holiday_mode_twenty_times_a_router_is_removed(trip: Any) -> None:
    """A holiday with one closed port forward on the main router. The access
    point is removed twenty times: the closed one stays closed and stays
    remembered, nothing is written to a router, nothing grows."""
    await trip_kit.two_routers(trip)
    ports = trip.with_ports("gw", nas=True, cam=True)
    await trip.leave(vm.VacationConfig(ports=(trip.port("nas"),)))
    assert ports.truth == {"nas": False, "cam": True}
    steady = sizes(trip.trip)
    assert steady["held"] == 1
    writes = list(ports.writes)
    for round_no in range(ROUNDS):
        await trip.trip.async_forget_router("ap", None)
        await trip.wait(1)
        assert sizes(trip.trip) == steady, round_no
    assert ports.writes == writes
    assert trip.shown == []
    # the main router itself: its forward opens once, then it is forgotten
    await trip.trip.async_forget_router("gw", MagicMock())
    assert trip.trip.held == {}
    await trip.trip.async_forget_router("gw", MagicMock())
    assert trip.trip.held == {}
    print(f"\nQ12 holiday mode removed router: steady={steady}")


# ======================================================================================
# New devices
# ======================================================================================


async def test_new_devices_are_set_up_once_whatever_the_routers_do() -> None:
    hass = make_hass()
    timers = Subscriptions()
    routes = MagicMock()
    with (
        patch.object(ne, "async_track_time_interval", timers),
        patch.object(ne, "Store", lambda *_: new_kit.Disk()),
        patch.object(ne, "local_macs", return_value=frozenset()),
        patch(
            "custom_components.openwrt_router.newcomer_views."
            "async_register_newcomer_views",
            routes,
        ),
    ):
        for _ in range(ROUNDS):
            await ne.async_setup_newcomers(hass)
    engine = hass.data[DATA_NEWCOMERS]
    assert ne.async_get_newcomers(hass) is engine
    assert timers.made == 1 and len(timers.active) == 1
    assert listens(hass) == 1 and routes.call_count == 1
    print(f"\nQ12 new devices: timers=1 listeners=1 sizes={sizes(engine)}")


async def test_new_devices_twenty_times_a_router_is_removed_and_back(
    world: Any,  # noqa: F811 - fixture
) -> None:
    """A router is removed and added again twenty times, its devices with it:
    it is learned anew each time, no message goes out, the book does not grow."""
    world.join(new_kit.OLD, "alt", router="gw")
    world.join(new_kit.CABLE, "kabel", router="ap")
    await world.start()
    steady = (sizes(world.engine), sizes(world.engine.book))
    assert steady[1]["routers"] == 2
    for round_no in range(ROUNDS):
        world.engine.forget_router("ap")
        assert len(world.engine.book.routers) == 1, round_no
        world.engine.forget_router("ap")  # a second removal changes nothing
        await world.later(11)  # back: learned within ten minutes
        assert (sizes(world.engine), sizes(world.engine.book)) == steady, round_no
    assert world.questions() == [] and world.notes == {}
    print(f"\nQ12 new devices removed router: steady={steady}")


# ======================================================================================
# Weekly report
# ======================================================================================


@pytest.fixture
async def week(tmp_path, monkeypatch) -> AsyncIterator[Any]:
    """The world of ``test_weekly_report`` with a counted timer, not started."""
    monkeypatch.setattr(frame._hass, "hass", frame._hass.hass)
    hass = HomeAssistant(str(tmp_path))
    env = week_kit.Env(hass, week_kit.Clock(week_kit.at(0, 9)))
    env.timers = Subscriptions()
    hass.config_entries = SimpleNamespace(async_entries=lambda _domain: env.entries)
    with (
        patch(
            "custom_components.openwrt_router.net_engine.async_get_engine",
            env.net_engine,
        ),
        patch.object(we, "async_track_time_interval", env.timers),
    ):
        yield env
    await hass.async_stop(force=True)


def new_device_listeners(hass: HomeAssistant) -> int:
    return hass.bus.async_listeners().get(EVENT_NEW_DEVICE, 0)


async def test_weekly_report_is_set_up_once_whatever_the_routers_do(week: Any) -> None:
    routes = MagicMock()
    with patch(
        "custom_components.openwrt_router.weekly_views.async_register_weekly_views",
        routes,
    ):
        for _ in range(ROUNDS):
            await we.async_setup_weekly_report(week.hass)
    engine = week.hass.data[DATA_WEEKLY_REPORT]
    assert we.async_get_weekly_report(week.hass) is engine
    assert week.timers.made == 1 and len(week.timers.active) == 1
    assert new_device_listeners(week.hass) == 1 and routes.call_count == 1
    print(f"\nQ12 weekly report: timers=1 listeners=1 summary={engine.summary()}")


async def test_weekly_report_twenty_times_a_router_is_removed_and_back(
    week: Any,
) -> None:
    """The access point is removed and added again twenty times within one
    day: its records go each time and come back, nothing piles up."""
    await week.start()
    week.run(600)
    steady = (sizes(week.engine), sizes(week.engine.ledger), week.engine.summary())
    for round_no in range(ROUNDS):
        await week.engine.async_forget_router("ap")
        gone = sizes(week.engine)
        assert gone["_wan"] <= steady[0]["_wan"], round_no
        await week.engine.async_forget_router("ap")  # twice changes nothing
        assert sizes(week.engine) == gone, round_no
        week.run(600)
        now = (sizes(week.engine), sizes(week.engine.ledger), week.engine.summary())
        assert now == steady, round_no
    assert week.timers.made == 1 and new_device_listeners(week.hass) == 1
    print(f"\nQ12 weekly report removed router: steady={steady}")


# ======================================================================================
# Internet log
# ======================================================================================


def ilog_hass(*entries: str) -> Any:
    hass = ilog_kit.make_hass(*entries)
    hass.stops = []

    def listen_once(_event: str, _action: Any) -> Any:
        cancel = MagicMock()
        hass.stops.append(cancel)
        return cancel

    hass.bus.async_listen_once = MagicMock(side_effect=listen_once)
    return hass


async def test_internet_log_twenty_rounds_of_all_routers(clock: Any) -> None:  # noqa: F811
    """Both routers load and unload twenty times: the last one writes the log
    and takes the engine along, its stop listener is removed, no test runs on."""
    hass = ilog_hass("gw", "ap")
    engines = []
    for round_no in range(ROUNDS):
        coords = {name: ilog_kit.coordinator() for name in ("gw", "ap")}
        for name, coord in coords.items():
            await il.async_setup_internet_log(hass, ilog_kit.entry(name), coord)
            await il.async_setup_internet_log(hass, ilog_kit.entry(name), coord)
        engine = il.async_get_internet_log(hass)
        engines.append(engine)
        assert engine.entries == {"gw", "ap"}, round_no
        coords["gw"].observer(ilog_kit.poll(12.0))
        coords["ap"].observer(ilog_kit.poll(12.0, wan={}))
        clock.t += 60
        assert len(hass.stops) == round_no + 1
        await il.async_unload_internet_log(hass, "gw")
        assert il.async_get_internet_log(hass) is engine, round_no
        assert engine._mains == set() and "gw" not in engine.log.gateways
        await il.async_unload_internet_log(hass, "ap")
        await il.async_unload_internet_log(hass, "ap")  # twice changes nothing
        assert il.async_get_internet_log(hass) is None, round_no
        hass.stops[-1].assert_called_once()
        assert engine._alone_task is None or engine._alone_task.done()
    assert len(set(map(id, engines))) == ROUNDS
    assert len(hass.stops) == ROUNDS
    assert list(ilog_kit.FakeStore.disk) == [il.STORAGE_KEY]
    print(f"\nQ12 internet log: rounds={ROUNDS} stop_listeners_left=0")


async def test_internet_log_a_late_poll_of_an_unloaded_router(clock: Any) -> None:  # noqa: F811
    """A poll of the main router ends after its unload. It does not make the
    router a main router again, and no test of Home Assistant starts for it."""
    hass = ilog_hass("gw", "ap")
    coords = {name: ilog_kit.coordinator() for name in ("gw", "ap")}
    for name, coord in coords.items():
        await il.async_setup_internet_log(hass, ilog_kit.entry(name), coord)
    engine = il.async_get_internet_log(hass)
    coords["gw"].observer(ilog_kit.poll(12.0))
    late = coords["gw"].observer
    await il.async_unload_internet_log(hass, "gw")
    before = (sizes(engine), sizes(engine.log), len(ilog_kit.FakeStore.delayed))
    clock.t += 60
    with patch.object(il, "async_help_internet", AsyncMock(return_value=None)) as test:
        late(ilog_kit.poll(12.0))
        late(None)
        await engine.async_settle()
    assert test.await_count == 0
    assert engine._mains == set() and "gw" not in engine.log.gateways
    assert (sizes(engine), sizes(engine.log), len(ilog_kit.FakeStore.delayed)) == before


async def test_internet_log_a_late_poll_after_the_last_router(clock: Any) -> None:  # noqa: F811
    """The engine is gone with the last router. A poll that ends later writes
    nothing: a new engine may already own the store."""
    hass = ilog_hass("gw")
    coord = ilog_kit.coordinator()
    await il.async_setup_internet_log(hass, ilog_kit.entry("gw"), coord)
    coord.observer(ilog_kit.poll(12.0))
    await il.async_unload_internet_log(hass, "gw")
    written = dict(ilog_kit.FakeStore.disk)
    delayed = len(ilog_kit.FakeStore.delayed)
    clock.t += 3600
    with patch.object(il, "async_help_internet", AsyncMock(return_value=None)) as test:
        coord.observer(ilog_kit.poll(None))
        coord.observer(None)
    assert test.await_count == 0
    assert len(ilog_kit.FakeStore.delayed) == delayed
    assert ilog_kit.FakeStore.disk == written


# ======================================================================================
# Master router
# ======================================================================================


@pytest.fixture
def follow_fleet() -> Iterator[Any]:
    with follow_kit.fleet_world() as made:
        made.hass.data.pop(DATA_FOLLOW_CONTROLLER)  # set-up creates its own
        yield made


def follow_entry(fleet: Any, entry_id: str, options: dict[str, Any] | None) -> Any:
    """A loaded router as ``async_setup_follow`` wants it."""
    radio = follow_kit.radio("g24", "Gast", "2.4g")
    coord = fleet.router(entry_id, radio, options=options, register=False)
    entry = fleet.entry(entry_id)
    entry.runtime_data = SimpleNamespace(api=fleet.apis[entry_id], coordinator=coord)
    return entry


async def test_master_router_twenty_rounds_of_all_routers(follow_fleet: Any) -> None:
    """Master and follower load and unload twenty times: the last one takes
    the controller along, no listener and no task stays, nothing is written."""
    f = follow_fleet
    gw = follow_entry(f, "gw", follow_kit.master_opts("ap"))
    ap = follow_entry(f, "ap", None)
    seen = []
    for round_no in range(ROUNDS):
        for entry in (gw, ap, ap):  # a second set-up of one router adds nothing
            fe.async_setup_follow(f.hass, entry)
        controller = fe.async_get_follow_controller(f.hass)
        seen.append(controller)
        steady = sizes(controller)
        assert steady["_routers"] == 2, round_no
        assert [f.coords[n].listener_count for n in ("gw", "ap")] == [1, 1]
        for coord in f.coords.values():
            coord.poll()
        assert sizes(controller) == steady, round_no
        ap.on_unload = ap.on_unload[-1:]  # HA runs the one of the last set-up
        await ap.run_on_unload()
        assert fe.async_get_follow_controller(f.hass) is controller
        assert [f.coords[n].listener_count for n in ("gw", "ap")] == [1, 0]
        await gw.run_on_unload()
        assert fe.async_get_follow_controller(f.hass) is None, round_no
        assert [f.coords[n].listener_count for n in ("gw", "ap")] == [0, 0]
        assert unfinished(f.hass.tasks) == 0, round_no
        left = {k: v for k, v in sizes(controller).items() if v}
        assert left == {}, (round_no, left)
    assert len(set(map(id, seen))) == ROUNDS
    assert f.writes == [] and f.issues == {}
    print(f"\nQ12 master router: rounds={ROUNDS} steady={steady}")


async def test_master_router_the_follower_comes_and_goes(follow_fleet: Any) -> None:
    """Only the follower unloads, twenty times, while the master stays: one
    controller, one listener each, the same sizes after every return."""
    f = follow_fleet
    gw = follow_entry(f, "gw", follow_kit.master_opts("ap"))
    ap = follow_entry(f, "ap", None)
    fe.async_setup_follow(f.hass, gw)
    fe.async_setup_follow(f.hass, ap)
    controller = fe.async_get_follow_controller(f.hass)
    steady = sizes(controller)
    for round_no in range(ROUNDS):
        await ap.run_on_unload()
        assert f.coords["ap"].listener_count == 0, round_no
        f.coords["gw"].poll()
        fe.async_setup_follow(f.hass, ap)
        f.coords["ap"].poll()
        assert fe.async_get_follow_controller(f.hass) is controller
        assert sizes(controller) == steady, round_no
        assert [f.coords[n].listener_count for n in ("gw", "ap")] == [1, 1]
        assert unfinished(f.hass.tasks) == 0, round_no
    assert f.writes == []
    assert isinstance(gw, FakeEntry)
