"""Router log, Self-Healing, channel choice, night rest: 20 rounds each (Q12.2).

The four modules have one instance per Home Assistant. Routers come and
go; the instance and what it shares (one timer, one listener, one UDP
receiver) stays. Counted here per round: before the setup, after it,
after the unload and after time went on. What may stay is said at each
test; nothing may grow from round to round, and nothing may reach a
router whose entry is unloaded.

The worlds come from the tests of each module, so the engines run on the
same simulated routers as there. Only the timers and bus listeners are
recorded here instead of being mocked away.
"""

from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import llm_kit
import pytest
import test_heal_engine_v1530 as heal_kit
import test_night_rest as night_kit
import test_router_log_engine as log_kit
import test_wifi_auto_channel_v1680 as wifi_kit
from core_testkit import FakeEntry, make_hass
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from llm_kit import E1
from test_heal_engine_v1530 import disks  # noqa: F401 - fixture

from custom_components.openwrt_router import follow_engine as fe
from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import night_engine as ne
from custom_components.openwrt_router import router_log_engine as rl
from custom_components.openwrt_router import security_center
from custom_components.openwrt_router import wifi_tune_engine as wt
from custom_components.openwrt_router.const import (
    DATA_SELF_HEALING_ENGINE,
    DOMAIN,
    EVENT_INCIDENT,
)

ROUNDS = 20


class Subscriptions:
    """Stands in for a ``async_track_*`` helper: what is still subscribed."""

    def __init__(self) -> None:
        self.active: list[Any] = []
        self.made = 0

    def __call__(self, hass: Any, action: Any, *args: Any, **kwargs: Any) -> Any:
        item = [action]
        self.active.append(item)
        self.made += 1

        def cancel() -> None:
            self.active.remove(item)

        return cancel

    async def fire(self, now: Any = None) -> None:
        for (action,) in list(self.active):
            result = action(now)
            if asyncio.iscoroutine(result):
                await result


def own_handlers() -> int:
    return len(
        [
            h
            for h in logging.getLogger(rl.OWN_LOGGER).handlers
            if isinstance(h, rl._OwnHandler)
        ]
    )


def unfinished(tasks: list[Any]) -> int:
    return len([t for t in tasks if not t.done()])


# ======================================================================================
# Router log
# ======================================================================================


@pytest.fixture
async def log_world(tmp_path):
    """The world of ``test_router_log_engine`` with counted timer and bus."""
    w = await llm_kit.make_world()
    w.hass.config.path = lambda *parts: str(tmp_path.joinpath(*parts))
    w.hass.loop = asyncio.get_running_loop()
    w.hass.http = None
    w.background: list[asyncio.Task[Any]] = []

    def background(coro: Any, _name: str) -> Any:
        task = w.hass.async_create_task(coro)
        w.background.append(task)
        return task

    w.hass.async_create_background_task = background
    w.now = log_kit.T0
    log_kit.FakeStore.disk = {}
    w.center = SimpleNamespace(
        syslog=None, settings={"syslog_port": 0, "syslog_host": "127.0.0.1"}
    )
    w.timers = Subscriptions()
    w.bus = heal_kit.Bus()
    w.hass.bus.async_listen = w.bus.async_listen
    clock = SimpleNamespace(time=lambda: w.now, monotonic=lambda: w.now)
    with (
        llm_kit.patched_core(w),
        patch.object(rl, "Store", log_kit.FakeStore),
        patch.object(rl, "time", clock),
        patch.object(rl, "async_track_time_interval", w.timers),
        patch.object(security_center, "async_get_security_center", lambda _h: w.center),
    ):
        yield w
        log = w.hass.data.get(rl.DATA_KEY)
        if isinstance(log, rl.RouterLog):
            await log.async_close()


def log_counts(w: Any, log: rl.RouterLog) -> dict[str, Any]:
    receiver = log._own_receiver
    return {
        "timers": len(w.timers.active),
        "stop_listeners": len(
            [1 for kind, _ in w.bus.listeners if kind == EVENT_HOMEASSISTANT_STOP]
        ),
        "handlers": own_handlers(),
        "receivers_listening": int(receiver is not None and receiver.listening),
        "feeding_routers": len(log._coordinators),
        "known_routers": len(log._routers),
        "write_tasks": unfinished(w.background),
    }


def log_entries(w: Any) -> dict[str, FakeEntry]:
    """Entries with real unload hooks for the routers of the world."""
    entries = {}
    for entry_id, coordinator in w.coordinators.items():
        coordinator.attach_log_observer = MagicMock()
        entries[entry_id] = FakeEntry(entry_id)
    return entries


async def test_router_log_twenty_rounds_of_routers_coming_and_going(log_world):
    """The log is on. One timer, one stop listener and one handler stay while
    Home Assistant runs (the module has one instance per HA and no unload).
    The UDP receiver listens only while a router is loaded: the last router
    frees the port at once, the next one opens it again. Per round nothing
    is added."""
    w = log_world
    before = {
        "timers": 0,
        "stop_listeners": 0,
        "handlers": own_handlers(),
        "receivers": 0,
    }
    assert before["handlers"] == 0
    await rl.async_setup_router_log(w.hass)
    log = rl.async_get_router_log(w.hass)
    await log.async_set({"enabled": True})
    entries = log_entries(w)
    empty = log_counts(w, log)
    assert empty == {
        "timers": 1,
        "stop_listeners": 1,
        "handlers": 1,
        "receivers_listening": 0,  # no router yet: nothing to listen to
        "feeding_routers": 0,
        "known_routers": 0,
        "write_tasks": 0,
    }
    assert log._own_receiver is None
    receivers = []
    lines = 0
    for round_no in range(ROUNDS):
        for entry_id, entry in entries.items():
            await rl.async_attach_router(w.hass, entry, w.coordinators[entry_id])
        loaded = log_counts(w, log)
        listening = {**empty, "receivers_listening": 1, "feeding_routers": 2}
        assert loaded == {**listening, "known_routers": 0} or (
            round_no > 0 and loaded == {**listening, "known_routers": 2}
        ), (round_no, loaded)
        receiver = log._own_receiver
        receivers.append(receiver)
        w.now += 60
        for entry_id in entries:
            # each router counts its own lines: 1, 2, 3, ... without a gap
            log.observe(
                entry_id,
                log_kit.said(f"foo[1]: round {round_no}", at=w.now, first=round_no + 1),
            )
            lines += 1
        await w.timers.fire()
        assert sorted(receiver._senders) == ["10.0.0.2", "192.0.2.1"]

        for entry in entries.values():
            await entry.run_on_unload()
        unloaded = log_counts(w, log)
        assert unloaded == {**empty, "known_routers": 2}, (round_no, unloaded)
        # the port is free with the last router, not ten minutes later
        assert log._own_receiver is None and not receiver.listening, round_no
        # time goes on without routers: the timer writes, nobody is asked
        # and the port stays free
        w.now += 300
        await w.timers.fire()
        assert log_counts(w, log) == unloaded, round_no
        assert log._own_receiver is None
        assert w.calls == []  # no router call at all
    # one socket per round, never two at the same time
    assert len(set(map(id, receivers))) == ROUNDS
    assert [r.listening for r in receivers] == [False] * ROUNDS
    assert w.timers.made == 1
    marks = (await log_kit.page(w, limit=500))["marks"]
    assert len(marks) == lines  # every line once: no round fed the log twice

    await log.async_close()
    closed = log_counts(w, log)
    assert closed == {
        **empty,
        "timers": 0,
        "stop_listeners": 0,
        "handlers": 0,
        "known_routers": 2,
    }
    print(f"\nQ12 router log: empty={empty} loaded={loaded} closed={closed}")


async def test_router_log_twenty_restarts_leave_nothing(log_world):
    """Close and a new instance, like a restart of Home Assistant."""
    w = log_world
    entries = log_entries(w)
    for round_no in range(ROUNDS):
        w.hass.data.pop(rl.DATA_KEY, None)
        await rl.async_setup_router_log(w.hass)
        log = rl.async_get_router_log(w.hass)
        await log.async_set({"enabled": True})
        for entry_id, entry in entries.items():
            await rl.async_attach_router(w.hass, entry, w.coordinators[entry_id])
        counts = log_counts(w, log)
        assert counts["timers"] == 1 and counts["stop_listeners"] == 1, round_no
        assert counts["handlers"] == 1 and counts["receivers_listening"] == 1
        receiver = log._own_receiver
        for entry in entries.values():
            await entry.run_on_unload()
        await log.async_close()
        counts = log_counts(w, log)
        assert counts["timers"] == 0 and counts["stop_listeners"] == 0, round_no
        assert counts["handlers"] == 0 and counts["receivers_listening"] == 0
        assert counts["write_tasks"] == 0 and counts["feeding_routers"] == 0
        assert not receiver.listening
    assert w.timers.made == ROUNDS and w.timers.active == []
    assert w.bus.listeners == []


async def test_router_log_shares_the_receiver_of_the_security_center(log_world):
    """With the Security Center's receiver the log opens none of its own,
    round after round, and gives the tap back when it is switched off."""
    w = log_world
    await rl.async_setup_router_log(w.hass)
    log = rl.async_get_router_log(w.hass)
    shared = rl.SyslogReceiver(port=0)  # never started: no socket in this test
    w.center.syslog = shared
    entries = log_entries(w)
    for round_no in range(ROUNDS):
        await log.async_set({"enabled": True})
        for entry_id, entry in entries.items():
            await rl.async_attach_router(w.hass, entry, w.coordinators[entry_id])
        assert log._own_receiver is None, round_no
        assert shared.tap == log.receive
        for entry in entries.values():
            await entry.run_on_unload()
        await w.timers.fire()
        assert log._own_receiver is None and shared.tap == log.receive
        await log.async_set({"enabled": False})
        assert shared.tap is None
        assert own_handlers() == 0
    assert len(w.timers.active) == 1


async def test_router_log_a_late_poll_of_an_unloaded_router(log_world):
    """Pins what holds today: the lines of a poll that ends after the unload
    are still kept (they are real lines of that router), nothing is asked of
    the router and nothing else is started."""
    w = log_world
    await rl.async_setup_router_log(w.hass)
    log = rl.async_get_router_log(w.hass)
    await log.async_set({"enabled": True})
    entries = log_entries(w)
    await rl.async_attach_router(w.hass, entries[E1], w.coordinators[E1])
    observer = w.coordinators[E1].attach_log_observer.call_args.args[0]
    await entries[E1].run_on_unload()
    before = log_counts(w, log)
    observer(log_kit.said("foo[1]: late", at=w.now))
    assert log_counts(w, log) == {**before, "known_routers": 1}
    assert w.calls == []
    texts = [m["text"] for m in (await log_kit.page(w))["marks"]]
    assert texts == ["late"]


# ======================================================================================
# Self-Healing
# ======================================================================================


@pytest.fixture
async def heal_world(disks):  # noqa: F811 - the fixture of the heal tests
    hass = heal_kit.heal_hass(heal_kit.make_entries(heal_kit.E1, heal_kit.E2))
    w = heal_kit.World(
        hass,
        heal_kit.Clock(),
        heal_kit.FakeNI(),
        heal_kit.Registry({heal_kit.E1: heal_kit.R1, heal_kit.E2: heal_kit.R2}),
    )
    w.later = Subscriptions()
    with (
        heal_kit.patched(w.ni, w.registry, w.ticks),
        patch.object(he, "async_call_later", w.later),
    ):
        yield w
        engine = he.async_get_self_healing(hass)
        if engine is not None:
            await engine.async_stop()


def heal_counts(w: Any) -> dict[str, Any]:
    engine = w.hass.data.get(DATA_SELF_HEALING_ENGINE)
    running = isinstance(engine, he.HealEngine) and not engine.closed
    return {
        "engines": int(running),
        "incident_listeners": len(
            [1 for kind, _ in w.bus.listeners if kind == EVENT_INCIDENT]
        ),
        "bus_listeners": len(w.bus.listeners),
        "ticks": len([u for u in w.ticks.unsubs if not u.called]),
        "later_timers": len(w.later.active),
        "entries": len(engine.entries) if running else 0,
        "flow_tasks": len(engine._flow_tasks) if running else 0,
        "verify_timers": len(engine._verify_timers) if running else 0,
        "tasks": unfinished(w.hass.tasks),
    }


async def test_self_healing_twenty_rounds(heal_world):
    """Setup of two routers, an incident, unload of one, then of the last.

    After the last unload the engine is gone with its listener and tick;
    while one router stays, an incident of the unloaded one makes no new
    record.
    """
    w = heal_world
    hass = w.hass
    e1, e2 = hass.entries
    nothing = heal_counts(w)
    assert nothing == {
        "engines": 0,
        "incident_listeners": 0,
        "bus_listeners": 0,
        "ticks": 0,
        "later_timers": 0,
        "entries": 0,
        "flow_tasks": 0,
        "verify_timers": 0,
        "tasks": 0,
    }
    records = 0
    for round_no in range(ROUNDS):
        await he.async_setup_self_healing(hass, e1)
        await he.async_setup_self_healing(hass, e2)
        engine = he.async_get_self_healing(hass)
        w.engine = engine
        running = heal_counts(w)
        assert running["engines"] == 1 and running["entries"] == 2, round_no
        assert running["incident_listeners"] == 1 and running["ticks"] == 1
        if round_no == 0:
            first = running
        assert running == first, (round_no, running)

        w.open(f"inc-{round_no}-a", router=heal_kit.E1)
        w.tick()
        assert w.of(f"inc-{round_no}-a").router_id == heal_kit.R1
        made = len(engine.store.actions)
        assert made > records  # one more; the store keeps the earlier ones
        records = made

        # one router unloads: the engine stays for the other
        await he.async_release_self_healing(hass, heal_kit.E1)
        one = heal_counts(w)
        assert one == {**running, "entries": 1}, (round_no, one)
        w.open(f"inc-{round_no}-late", router=heal_kit.E1)
        w.tick()
        late = [
            a
            for a in engine.store.actions.values()
            if a.incident_id == f"inc-{round_no}-late"
        ]
        assert late == []  # nothing new for a router that is not loaded
        assert heal_counts(w) == one, round_no

        # the last one: everything goes
        await he.async_release_self_healing(hass, heal_kit.E2)
        assert he.async_get_self_healing(hass) is None
        assert engine.closed
        assert heal_counts(w) == nothing, round_no
        # time goes on, an incident is announced: nobody listens
        w.clock.now += 3600
        w.ticks.fire()
        w.bus.fire(EVENT_INCIDENT, heal_kit.payload(f"inc-{round_no}-gone"))
        await w.later.fire()
        assert heal_counts(w) == nothing, round_no
        for incident_id in list(w.ni.incidents):
            w.resolve(incident_id)
    assert len(w.ticks.calls) == ROUNDS  # one tick per engine, each one removed
    assert all(u.called for u in w.ticks.unsubs)
    print(f"\nQ12 self-healing: running={first} after_last_unload={nothing}")


async def test_self_healing_a_failed_setup_leaves_no_engine(heal_world):
    """An entry that never got LOADED is no router to add, 20 times."""
    w = heal_world
    hass = w.hass
    entry = hass.entries[0]
    for state in (ConfigEntryState.SETUP_ERROR, ConfigEntryState.SETUP_RETRY):
        entry.state = state
        for _ in range(ROUNDS // 2):
            await he.async_setup_self_healing(hass, entry)
            await he.async_release_self_healing(hass, entry.entry_id)
    assert he.async_get_self_healing(hass) is None
    assert heal_counts(w)["bus_listeners"] == 0
    assert w.ticks.calls == []


# ======================================================================================
# Automatic channel choice
# ======================================================================================


class WifiBench:
    """One controller over entries that can be loaded or not."""

    def __init__(self) -> None:
        self.hass = make_hass()
        self.hass.config.language = "de"
        self.timers = Subscriptions()
        self.writers = 0
        self.stores: list[Any] = []

    def store(self, *_args: Any) -> Any:
        store = wifi_kit._Store({"enabled": True})
        store.saves = 0
        delay = store.async_delay_save

        def counted(func: Any, wait: float) -> None:
            store.saves += 1
            delay(func, wait)

        store.async_delay_save = counted
        self.stores.append(store)
        return store

    def writer(self, _context: Any) -> Any:
        self.writers += 1
        return MagicMock()

    def router(self, entry_id: str, *, loaded: bool) -> Any:
        entry = FakeEntry(entry_id)
        entry.domain = DOMAIN
        entry.source = "user"
        entry.disabled_by = None
        entry.state = ConfigEntryState.LOADED if loaded else ConfigEntryState.NOT_LOADED
        entry.api = MagicMock()
        entry.api.calls = []
        if loaded:
            entry.runtime_data = SimpleNamespace(
                api=entry.api,
                coordinator=SimpleNamespace(
                    last_update_success=True,
                    data=None,
                    async_request_refresh=AsyncMock(),
                ),
            )
        self.hass.entries.append(entry)
        return entry


@pytest.fixture
def wifi_bench():
    bench = WifiBench()
    with (
        patch.object(wt, "async_track_time_change", bench.timers),
        patch.object(wt, "Store", bench.store),
    ):
        yield bench


async def test_channel_choice_is_set_up_once_whatever_the_routers_do(wifi_bench):
    """Twenty set-ups: one controller, one store read, one nightly timer."""
    bench = wifi_bench
    for _ in range(ROUNDS):
        await wt.async_setup_auto_channel(bench.hass)
    engine = wt.async_get_auto_channel(bench.hass)
    assert engine is not None
    assert len(bench.timers.active) == 1 and bench.timers.made == 1
    assert len(bench.stores) == 1


async def test_channel_choice_twenty_nights_without_a_loaded_router(wifi_bench):
    """Switched on and allowed (in this test only), but every router is
    unloaded: the night comes, no writer is made, no router is asked, and
    nothing is kept or saved, night after night."""
    bench = wifi_bench
    await wt.async_setup_auto_channel(bench.hass)
    engine = wt.async_get_auto_channel(bench.hass)
    engine._released = lambda: True  # the double of this test, not the latch
    engine._writer = bench.writer
    entries = [bench.router("e1", loaded=False), bench.router("e2", loaded=False)]
    assert engine.enabled is True
    saves = bench.stores[0].saves
    for night in range(ROUNDS):
        await bench.timers.fire()
        assert engine.runs == [], night
        assert engine.running is False
    assert bench.stores[0].saves == saves
    assert bench.writers == 0
    assert [e.api.mock_calls for e in entries] == [[], []]
    assert len(bench.timers.active) == 1
    # no entry at all (the last router was removed): the same
    bench.hass.entries.clear()
    await bench.timers.fire()
    assert engine.runs == [] and bench.stores[0].saves == saves
    assert bench.writers == 0
    # asked by hand it still says why nothing happens
    record = await engine.async_run(wt.TRIGGER_ADMIN)
    assert record["result"] == wt.RESULT_INCOMPLETE and engine.runs == []


async def test_channel_choice_keeps_the_night_a_loaded_router_did_not_answer(
    wifi_bench,
):
    """One router is loaded but its last poll failed: that night is kept,
    so the panel can say why nothing was changed."""
    bench = wifi_bench
    await wt.async_setup_auto_channel(bench.hass)
    engine = wt.async_get_auto_channel(bench.hass)
    engine._released = lambda: True  # the double of this test, not the latch
    engine._writer = bench.writer
    entry = bench.router("e1", loaded=True)
    entry.runtime_data.coordinator.last_update_success = False
    await bench.timers.fire()
    assert [run["result"] for run in engine.runs] == [wt.RESULT_INCOMPLETE]
    assert bench.writers == 0


async def test_channel_choice_switched_off_does_nothing_at_night(wifi_bench):
    """The switch is off (as delivered): a night makes no writer, keeps no
    run and saves nothing, with a loaded router or without."""
    bench = wifi_bench
    await wt.async_setup_auto_channel(bench.hass)
    engine = wt.async_get_auto_channel(bench.hass)
    engine._writer = bench.writer
    engine.enabled = False
    entry = bench.router("e1", loaded=True)
    for _ in range(ROUNDS):
        await bench.timers.fire()
    assert bench.writers == 0 and engine.runs == []
    assert bench.stores[0].saves == 0
    assert entry.api.mock_calls == []


async def test_the_writer_reaches_no_unloaded_router(wifi_bench):
    """A run that is under way when a router unloads: its next write and
    its next read find no api and no coordinator, so nothing is sent."""
    bench = wifi_bench
    entry = bench.router("e1", loaded=True)
    writer = wt.RouterWriter(bench.hass)
    # the unload: Home Assistant drops the runtime data
    del entry.runtime_data
    entry.state = ConfigEntryState.NOT_LOADED
    assert await writer.read_channel("e1", "phy0") is None
    assert await writer.set_channel("e1", "phy0", 6) is False
    assert await writer.set_width("e1", "phy0", 80) is False
    assert entry.api.mock_calls == []


# ======================================================================================
# Wi-Fi night rest
# ======================================================================================


@pytest.fixture
def night_world():
    """The world of ``test_night_rest`` with a counted minute timer."""
    w = night_kit.World()
    w.timers = Subscriptions()

    async def no_pause(_seconds: float) -> None:
        return None

    with (
        patch.object(ne, "async_track_time_change", w.timers),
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


def night_counts(w: Any) -> dict[str, Any]:
    night = w.night
    return {
        "timers": len(w.timers.active),
        "routers": len(night._routers),
        "apis_kept": len(night._apis),
        "listeners": sorted(c.listener_count for c in w.coords.values()),
        "worker_running": int(night._worker is not None and not night._worker.done()),
        "tasks": unfinished(w.tasks),
        "held": len(night.held),
    }


def night_unload(w: Any, entry_id: str) -> None:
    """What the unload of an entry does for the two controllers."""
    w.night.unregister(entry_id)
    w.follow.unregister(entry_id)


async def test_night_rest_twenty_rounds_by_day(night_world):
    """Routers unload and come back during the day: one minute timer, one
    listener per loaded router, no write."""
    w = night_world
    w.router("r1", night_kit.radio("guest"))
    w.router("r2", night_kit.radio("guest"))
    await w.start(night_kit.GUEST)
    steady = night_counts(w)
    assert steady["timers"] == 1 and steady["routers"] == 2
    assert steady["worker_running"] == 0 and steady["held"] == 0
    for round_no in range(ROUNDS):
        night_unload(w, "r1")
        one = night_counts(w)
        assert one["routers"] == 1 and one["timers"] == 1, round_no
        assert one["listeners"][0] == steady["listeners"][0] - 2  # both gone
        await w.wait(1)
        assert night_counts(w) == one, round_no
        w._register("r1")
        w._register("r1")  # a second set-up without an unload adds nothing
        await w.settle()
        assert night_counts(w) == steady, round_no
    assert w.writes == []
    assert w.timers.made == 1
    for _ in range(ROUNDS):
        await ne.async_setup_night_rest(w.hass)  # set up again: the same one
    assert ne.async_get_night_rest(w.hass) is w.night and w.timers.made == 1
    print(f"\nQ12 night rest by day: steady={steady} one_unloaded={one}")


async def test_night_rest_brings_a_network_back_once_after_reloads(night_world):
    """A network is off for the night. Its router unloads and loads 20 times
    during the night and once more in the morning: no write while it is
    unloaded, and exactly one "on" when it is back in the morning."""
    w = night_world
    w.router("r1", night_kit.radio("guest"))
    w.router("r2", night_kit.radio("guest"))
    await w.start(night_kit.GUEST)
    await w.go(23, 5)
    assert sorted(w.writes) == [("r1", "guest", False), ("r2", "guest", False)]
    w.writes.clear()
    held = night_counts(w)
    assert held["held"] == 2
    for round_no in range(ROUNDS):
        night_unload(w, "r1")
        await w.wait(1, "r1")
        assert w.writes == [], round_no
        w._register("r1")
        await w.wait(1)
        assert w.writes == [], round_no  # still night: it stays off
        assert night_counts(w) == held, round_no
    # the morning comes while r1 is unloaded
    night_unload(w, "r1")
    await w.go(6, 5, "r1")
    assert w.writes == [("r2", "guest", True)]  # nothing for the unloaded one
    assert w.on("r1", "guest") is False
    for _ in range(5):
        await w.wait(1, "r1")
    assert w.writes == [("r2", "guest", True)]
    # it loads again, several times in a row: one "on", not one per set-up
    for _ in range(3):
        w._register("r1")
    await w.wait(3)
    assert w.writes == [("r2", "guest", True), ("r1", "guest", True)]
    assert w.on("r1", "guest") is True
    end = night_counts(w)
    assert end["held"] == 0 and end["worker_running"] == 0 and end["tasks"] == 0
    assert w.timers.made == 1


async def test_night_rest_a_write_under_way_when_its_router_unloads(night_world):
    """The one write that is already at the router ends by itself (it is not
    cancelled); the worker then starts nothing else for that router, not
    even a poll of the coordinator that was unloaded."""
    w = night_world
    w.router("r1", night_kit.radio("guest"))
    await w.start(night_kit.GUEST)
    gate = asyncio.Event()
    arrived = asyncio.Event()

    async def slow(section: str, enabled: bool) -> bool:
        w.writes.append(("r1", section, enabled))
        arrived.set()
        await gate.wait()
        w.set("r1", section, enabled)
        return True

    w.apis["r1"].set_wifi_state = AsyncMock(side_effect=slow)
    w.mono += 11 * 3600 + 300
    w.when = w.when.replace(hour=23, minute=5)
    await w.poll("r1")
    w.night._on_minute()
    await arrived.wait()
    assert w.writes == [("r1", "guest", False)]
    night_unload(w, "r1")
    refreshes = w.coords["r1"].async_request_refresh.await_count
    assert night_counts(w)["worker_running"] == 1  # it waits for the router
    gate.set()
    await w.settle()
    assert w.writes == [("r1", "guest", False)]  # no second write
    # and no poll is asked of the coordinator that was unloaded
    assert w.coords["r1"].async_request_refresh.await_count == refreshes
    assert night_counts(w)["worker_running"] == 0
    # minutes go by: nothing more for the unloaded router
    w.night._on_minute()
    await w.settle()
    assert w.writes == [("r1", "guest", False)]
    assert w.coords["r1"].async_request_refresh.await_count == refreshes
