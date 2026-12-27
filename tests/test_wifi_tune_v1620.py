"""Fleet Wi-Fi tuning (1.62.0): safe order, classes, neighbours, locked run.

Everything that would write runs against the simulated fleet of
``wifi_tune_sim`` only. Not proven here: any behaviour of a real router
(there is no writer for real routers in this release), and what a real
``iwinfo scan`` returns on a sending access point.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_channel_plan_mesh_v15912 import _Fleet, _real_fleet
from wifi_tune_sim import MESH, PROTECTED, SimFleet, radio

from custom_components.openwrt_router import heal_engine, wifi_tune_run
from custom_components.openwrt_router.api import RfReadError, async_rf_scan
from custom_components.openwrt_router.channel_suggest import fleet_plan
from custom_components.openwrt_router.fleet import (
    async_get_neighbour_store,
    channel_plan_output,
    wifi_tuning_output,
)
from custom_components.openwrt_router.wifi_neighbours import (
    NeighbourStore,
    overview,
    own_marks,
    reduce_scan,
)
from custom_components.openwrt_router.wifi_scan import (
    async_scan_fleet,
    async_start_scan,
    scan_status,
)
from custom_components.openwrt_router.wifi_tune import (
    CLASS_ADMIN,
    CLASS_AUTO,
    CLASS_NEVER,
    R_DFS,
    R_HELD,
    R_MESH,
    R_NEIGHBOURS_WORSE,
    R_PARENT,
    R_WHOLE_PLAN,
    SOURCE_NEIGHBOURS,
    Step,
    _Counter,
    _order_auto,
    load,
    tuning_output,
    tuning_steps,
)
from custom_components.openwrt_router.wifi_tune_run import async_run

BASE = Path(__file__).resolve().parents[1] / "custom_components" / "openwrt_router"


THREE_ON_ONE = tuple((name, "phy0", "2.4g", 1, 20, False) for name in "abc")


async def _no_sleep(_s: float) -> None:
    return None


def _yes() -> bool:
    return True


def _auto(steps):
    return [s for s in steps if s.cls == CLASS_AUTO]


# --- the plan ------------------------------------------------------------------


def test_auto_steps_never_touch_mesh_or_uplink_radios():
    sim = SimFleet()
    steps = sim.steps()
    assert _auto(steps), "the simulated fleet has something safe to do"
    for step in _auto(steps):
        assert step.radio.key not in PROTECTED
        assert not step.reasons
    for step in steps:
        if step.radio.key in PROTECTED:
            assert step.cls == CLASS_NEVER


def test_order_never_adds_a_conflict_and_ends_lower():
    sim = SimFleet()
    auto = _auto(sim.steps())
    assert [s.order for s in auto] == list(range(1, len(auto) + 1))
    for step in auto:
        assert step.conflicts_after <= step.conflicts_before
    assert auto[-1].conflicts_after < auto[0].conflicts_before


def test_radio_next_to_a_repeater_uplink_goes_to_the_admin():
    """gateway/ap2 5 GHz share channel 36 with ap5's uplink: one is its parent."""
    steps = SimFleet().steps()
    five = [s for s in steps if s.radio.band == "5g" and s.radio.width == 80]
    assert five
    for step in five:
        assert step.cls == CLASS_ADMIN
        assert R_PARENT in step.reasons or R_DFS in step.reasons


def test_held_router_is_not_changed_automatically():
    sim = SimFleet()
    free = {s.radio.entry_id for s in _auto(sim.steps())}
    held = sorted(free)[0]
    steps = sim.steps(held={held})
    assert all(s.radio.entry_id != held for s in _auto(steps))
    assert any(R_HELD in s.reasons for s in steps if s.radio.entry_id == held)


def test_mesh_radio_is_never():
    a, b = radio("a", "phy0", "2.4g", 1), radio("b", "phy0", "2.4g", 1)
    c = radio("c", "phy0", "2.4g", 1)
    mesh = frozenset({frozenset({a.key, b.key})})
    plan = fleet_plan([a, b, c], mesh_pairs=mesh)
    steps = tuning_steps(plan, [a, b, c], mesh_pairs=mesh)
    for step in steps:
        if step.radio.key in (a.key, b.key):
            assert step.cls == CLASS_NEVER and R_MESH in step.reasons


def test_step_that_only_pays_off_with_the_whole_plan_goes_to_the_admin():
    """a and b swap places: each move alone adds a conflict with c or d."""
    a, b = radio("a", "p", "2.4g", 1), radio("b", "p", "2.4g", 6)
    c, d = radio("c", "p", "2.4g", 6), radio("d", "p", "2.4g", 11)
    radios = [a, b, c, d]
    to_six = Step(a, radio("a", "p", "2.4g", 6), CLASS_AUTO, (), "fleet")
    to_eleven = Step(b, radio("b", "p", "2.4g", 11), CLASS_AUTO, (), "fleet")
    state = {r.key: r for r in radios}
    ordered, deferred = _order_auto(
        [to_six, to_eleven], state, "2.4g", _Counter(radios, frozenset(), None)
    )
    assert ordered == []
    assert {s.reasons for s in deferred} == {(R_WHOLE_PLAN,)}
    assert all(s.cls == CLASS_ADMIN for s in deferred)
    assert state == {r.key: r for r in radios}, "nothing stays half applied"


def test_real_fleet_numbers_match_the_channel_plan():
    fleet = _Fleet()
    try:
        _real_fleet(fleet)
        out = wifi_tuning_output(fleet.hass, now=1000.0)
        plan = channel_plan_output(fleet.hass)
    finally:
        fleet.stop()
    assert out["conflicts"] == plan["conflicts"] == 11
    assert out["routers"] == 7
    assert out["state"] == "improvable_auto"
    assert out["counts"] == {"auto": 4, "admin": 2, "never": 0}
    assert {tuple(s["reasons"]) for s in out["steps"]} == {(R_DFS,), ()}
    assert {s["kind"] for s in out["steps"] if s["class"] == "auto"} == {"width"}
    assert out["after_auto"] == 7 and out["after_all"] == 7
    assert out["automation"]["state"] == "off"  # off until an admin switches it on
    assert out["neighbours"]["known"] is False
    text = json.dumps(out)
    assert "entry_id" not in text and "ssid" not in text and "02:00" not in text


def test_states():
    assert tuning_output({"bands": []}, [])["state"] == "unknown"
    a, b = radio("a", "p", "2.4g", 1), radio("b", "p", "2.4g", 6)
    assert tuning_output(fleet_plan([a, b]), [a, b])["state"] == "tuned"
    sim = SimFleet()
    plan = fleet_plan(sim.list(), mesh_pairs=MESH)
    out = tuning_output(plan, sim.list(), mesh_pairs=MESH)
    assert out["state"] == "improvable_auto"
    assert out["after_all"] <= out["after_auto"] < out["conflicts"]


# --- neighbours ----------------------------------------------------------------


def test_scan_is_reduced_to_channel_and_signal_without_names():
    own = own_marks(["02:AA:BB:CC:DD:01", None, "junk"])
    scan = [
        {"bssid": "06:aa:bb:cc:dd:02", "ssid": "own-guest", "channel": 1, "mhz": 2412},
        {
            "bssid": "12:34:56:78:9a:bc",
            "ssid": "Nachbar",
            "channel": 6,
            "mhz": 2437,
            "signal": -60,
        },
        {
            "bssid": "12:34:56:78:9a:bd",
            "ssid": "x",
            "channel": 36,
            "mhz": 5180,
            "signal": -70,
        },
        {"ssid": "no bssid", "channel": 6, "mhz": 2437},
        {"bssid": "22:34:56:78:9a:bc", "channel": True, "mhz": 2437},
        "junk",
    ]
    assert reduce_scan(scan, "2.4g", own) == ((6, -60),)
    assert reduce_scan(None, "2.4g", own) == ()
    store = NeighbourStore()
    r = radio("a", "p", "2.4g", 6)
    store.put(r.key, reduce_scan(scan, "2.4g", own), 100.0)
    text = json.dumps(overview(store, [r], 200.0))
    assert "Nachbar" not in text and "12:34" not in text and "bssid" not in text
    assert overview(store, [r], 200.0)["bands"][0]["channels"] == [
        {"channel": 6, "networks": 1, "strongest_dbm": -60, "points": 3}
    ]


def test_old_scans_no_longer_count_and_a_router_can_be_forgotten():
    store = NeighbourStore()
    store.put(("a", "p"), ((1, -50),), 0.0)
    assert store.fresh(8 * 24 * 3600.0) == {}
    store.forget("a")
    assert not store.heard and not store.at


def test_load_counts_overlapping_channels():
    r = radio("a", "p", "2.4g", 6)
    assert load(r, None) is None
    assert (
        load(r, ((6, -60), (8, -70), (11, -50), (2, -90), (4, None))) == 3 + 2 + 0 + 1
    )
    five = radio("a", "q", "5g", 36, 80)
    assert load(five, ((44, -60), (52, -40))) == 3


def test_crowded_target_goes_to_the_admin():
    sim = SimFleet(THREE_ON_ONE)
    step = next(
        s for s in _auto(sim.steps()) if abs(s.target.channel - s.radio.channel) > 4
    )
    crowd = {step.radio.key: tuple((step.target.channel, -50) for _ in range(4))}
    steps = sim.steps(neighbours=crowd)
    same = next(
        s for s in steps if s.radio.key == step.radio.key and s.source == "fleet"
    )
    assert same.cls == CLASS_ADMIN and R_NEIGHBOURS_WORSE in same.reasons


def test_quieter_channel_becomes_an_automatic_step_without_a_fleet_conflict():
    a, b = radio("a", "p", "2.4g", 1), radio("b", "p", "2.4g", 6)
    plan = fleet_plan([a, b])
    heard = {a.key: ((1, -50), (1, -55), (2, -60), (6, -80))}
    steps = tuning_steps(plan, [a, b], neighbours=heard)
    assert len(steps) == 1
    step = steps[0]
    assert (step.cls, step.source, step.order) == (CLASS_AUTO, SOURCE_NEIGHBOURS, 1)
    assert step.target.channel == 11, "6 is b's channel, 11 is free and quiet"
    assert (step.load_now, step.load_target) == (9, 0)
    # a little quieter is not worth a change
    assert tuning_steps(plan, [a, b], neighbours={a.key: ((1, -80),)}) == []


# --- the run, against simulated routers only ---------------------------------------


async def test_closed_latch_means_no_call_at_all():
    sim = SimFleet()
    assert heal_engine.WRITE_PATH_RELEASED is False
    result = await async_run(
        sim.steps(), sim, released=heal_engine.write_path_released, sleep=_no_sleep
    )
    assert result.result == "write_path_not_released"
    assert sim.calls == []


async def test_no_writer_and_nothing_to_do():
    sim = SimFleet()
    result = await async_run(sim.steps(), None, released=_yes, sleep=_no_sleep)
    assert result.result == "no_writer"
    result = await async_run([], sim, released=_yes, sleep=_no_sleep)
    assert result.result == "nothing_to_do" and sim.calls == []


async def test_one_step_per_run_by_default():
    sim = SimFleet()
    before = sim.conflicts()
    result = await async_run(sim.steps(), sim, released=_yes, sleep=_no_sleep)
    assert (result.result, result.applied) == ("done", 1)
    assert len(sim.writes) == 1
    assert sim.conflicts() <= before


async def test_night_after_night_until_tuned_never_worse_never_protected():
    sim = SimFleet()
    start = {k: sim.radios[k] for k in PROTECTED}
    seen = [sim.conflicts()]
    for _night in range(20):
        steps = sim.steps()
        if not _auto(steps):
            break
        result = await async_run(steps, sim, released=_yes, sleep=_no_sleep)
        assert result.result == "done"
        seen.append(sim.conflicts())
    else:
        pytest.fail("the run never came to an end")
    assert seen == sorted(seen, reverse=True) and seen[-1] < seen[0]
    assert {k: sim.radios[k] for k in PROTECTED} == start
    assert all((c[1], c[2]) not in PROTECTED for c in sim.writes)
    assert not _auto(sim.steps())


async def test_latch_is_asked_before_every_step():
    sim = SimFleet(THREE_ON_ONE)
    assert len(_auto(sim.steps())) == 2
    answers = iter([True, False])
    result = await async_run(
        sim.steps(), sim, released=lambda: next(answers), max_steps=5, sleep=_no_sleep
    )
    assert (result.result, result.applied) == ("write_path_not_released", 1)
    assert len(sim.writes) == 1


async def test_channel_changed_by_someone_else_stops_the_run():
    sim = SimFleet()
    steps = sim.steps()
    first = _auto(steps)[0]
    await sim.set_channel(*first.radio.key, 13)
    sim.calls.clear()
    result = await async_run(steps, sim, released=_yes, sleep=_no_sleep)
    assert result.result == "state_changed" and sim.writes == []


async def test_silent_router_is_not_written_to():
    sim = SimFleet()
    steps = sim.steps()
    sim.silent.add(_auto(steps)[0].radio.entry_id)
    result = await async_run(steps, sim, released=_yes, sleep=_no_sleep)
    assert result.result == "state_changed" and sim.writes == []


async def test_refused_change_ends_the_run_on_the_old_channel():
    sim = SimFleet()
    steps = sim.steps()
    first = _auto(steps)[0]
    sim.refuse.add(first.radio.entry_id)
    result = await async_run(steps, sim, released=_yes, max_steps=5, sleep=_no_sleep)
    assert (result.result, result.applied) == ("write_refused", 0)
    assert sim.radios[first.radio.key].channel == first.radio.channel
    # the answer may have been lost: the old channel is written in any case
    assert [w[3] for w in sim.writes] == [first.target.channel, first.radio.channel]


async def test_radio_that_does_not_arrive_is_put_back():
    sim = SimFleet()
    steps = sim.steps()
    first = _auto(steps)[0]
    sim.stuck.add(first.radio.entry_id)
    result = await async_run(steps, sim, released=_yes, max_steps=5, sleep=_no_sleep)
    assert (result.result, result.applied) == ("rolled_back", 0)
    assert result.journal[-1]["outcome"] == "rolled_back"
    # the router may have saved the new channel without applying it
    assert [w[3] for w in sim.writes] == [first.target.channel, first.radio.channel]


async def test_wrong_channel_after_the_change_is_rolled_back():
    class Drifting(SimFleet):
        async def set_channel(self, entry_id, phy, channel):
            first = not self.writes
            ok = await super().set_channel(entry_id, phy, channel)
            if first:  # the router picks another channel on its own
                await SimFleet.set_channel(self, entry_id, phy, 13)
                self.calls.pop()
            return ok

    sim = Drifting()
    steps = sim.steps()
    first = _auto(steps)[0]
    result = await async_run(steps, sim, released=_yes, max_steps=5, sleep=_no_sleep)
    assert result.result == "rolled_back"
    assert sim.radios[first.radio.key].channel == first.radio.channel
    assert [c[3] for c in sim.writes] == [first.target.channel, first.radio.channel]


async def test_failed_rollback_asks_for_a_person():
    class Lost(SimFleet):
        async def set_channel(self, entry_id, phy, channel):
            ok = await super().set_channel(entry_id, phy, channel)
            if len(self.writes) == 1:
                await SimFleet.set_channel(self, entry_id, phy, 13)
                self.calls.pop()
                self.stuck.add(entry_id)
            return ok

    sim = Lost()
    result = await async_run(sim.steps(), sim, released=_yes, sleep=_no_sleep)
    assert result.result == "rollback_failed" and result.applied == 0


# --- locked on delivery --------------------------------------------------------------


def test_only_the_engine_starts_a_run():
    """Since 1.68.0 wifi_tune_engine runs the steps; nothing else does."""
    for path in BASE.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        if path.name in ("wifi_tune_run.py", "wifi_tune_engine.py"):
            continue
        assert "import wifi_tune_run" not in text, path.name
        assert "from .wifi_tune_run" not in text, path.name
        assert "async def set_channel" not in text, path.name
    assert wifi_tune_run.DEFAULT_MAX_STEPS == 1


def test_scan_call_has_one_caller():
    users = [
        p.name
        for p in BASE.glob("*.py")
        if "async_rf_scan" in p.read_text(encoding="utf-8")
    ]
    assert sorted(users) == ["api.py", "wifi_scan.py"]


def test_neighbour_store_is_one_per_instance():
    fleet = _Fleet()
    try:
        assert async_get_neighbour_store(fleet.hass) is async_get_neighbour_store(
            fleet.hass
        )
    finally:
        fleet.stop()


# --- the neighbour scan (a made-up scan function, no router) -------------------------


class _Time:
    """A clock that only moves when the scan waits."""

    def __init__(self) -> None:
        self.t = 1000.0

    def now(self) -> float:
        return self.t

    async def sleep(self, seconds: float) -> None:
        self.t += seconds


class _Scans:
    def __init__(self, fail=()):
        self.devices: list[str] = []
        self.fail = dict(fail)

    async def __call__(self, api, device):
        self.devices.append(device)
        if device in self.fail:
            raise RfReadError(self.fail[device], unsupported=True)
        return [
            {
                "bssid": "12:34:56:78:9a:bc",
                "ssid": "x",
                "channel": 6,
                "mhz": 2437,
                "signal": -60,
            },
            {
                "bssid": "12:34:56:78:9a:bd",
                "ssid": "y",
                "channel": 36,
                "mhz": 5180,
                "signal": -70,
            },
        ]


async def test_scan_leaves_out_mesh_uplink_and_radar_radios_and_keeps_no_names():
    fleet = _Fleet()
    try:
        _real_fleet(fleet)
        for entry in fleet.entries:
            entry.runtime_data.api = object()
        scans = _Scans()
        time = _Time()
        rows = await async_scan_fleet(
            fleet.hass, scan=scans, sleep=time.sleep, clock=time.now
        )
        out = wifi_tuning_output(fleet.hass, now=time.now())
    finally:
        fleet.stop()
    by = {(r["router"], r["radio"]): r["outcome"] for r in rows}
    # the 2.4 GHz mesh pair ap4/ap6 is never scanned
    assert by[("ap4", "phy0")] == by[("ap6", "phy1")] == "uplink_radio"
    # 160 MHz from channel 36 covers radar channels: the check state is unknown
    assert by[("gateway", "phy1")] == "cac_unknown"
    assert by[("gateway", "phy0")] == "scanned"
    # ap5 has two free radios besides: one per round, all reached
    assert by[("ap5", "phy1")] == by[("ap5", "phy0")] == "scanned"
    assert len(scans.devices) == sum(1 for o in by.values() if o == "scanned")
    assert out["neighbours"]["known"] is True
    text = json.dumps(out)
    assert "12:34" not in text and "ssid" not in text
    two_four = out["neighbours"]["bands"][0]
    assert two_four["band"] == "2.4g" and two_four["channels"][0]["channel"] == 6


async def test_scan_is_rate_limited_and_remembers_a_radio_that_cannot_scan():
    fleet = _Fleet()
    try:
        _real_fleet(fleet)
        for entry in fleet.entries:
            entry.runtime_data.api = object()
        scans = _Scans(fail={"phy0-ap0": "invalid_argument"})
        time = _Time()
        first = await async_scan_fleet(
            fleet.hass, scan=scans, sleep=time.sleep, clock=time.now
        )
        calls = len(scans.devices)
        second = await async_scan_fleet(
            fleet.hass, scan=scans, sleep=time.sleep, clock=time.now
        )
    finally:
        fleet.stop()
    assert {
        r["outcome"] for r in first if r["radio"] == "phy0" and r["band"] == "2.4g"
    } <= {
        "invalid_argument",
        "uplink_radio",
    }
    assert len(scans.devices) == calls, "nothing is scanned twice within the hour"
    outcomes = {r["outcome"] for r in second}
    assert "scanned" not in outcomes
    assert {"failed_before", "rate_limit_radio"} <= outcomes


def test_scan_start_needs_an_admin():
    fleet = _Fleet()
    try:
        assert async_start_scan(fleet.hass, is_admin=False) == {
            "started": False,
            "reason": "not_admin",
        }
        fleet.hass.async_create_background_task.assert_not_called()
        assert scan_status(fleet.hass)["running"] is False
    finally:
        fleet.stop()


async def test_scan_is_exactly_one_ubus_call_and_checks_the_device_name():
    calls = []

    class _Api:
        async def _call(self, obj, method, params):
            calls.append((obj, method, params))
            return {"results": [{"channel": 1}] * 3}

    assert len(await async_rf_scan(_Api(), "phy0-ap0")) == 3
    assert calls == [("iwinfo", "scan", {"device": "phy0-ap0"})]
    with pytest.raises(RfReadError):
        await async_rf_scan(_Api(), "phy0; reboot")
    assert len(calls) == 1
