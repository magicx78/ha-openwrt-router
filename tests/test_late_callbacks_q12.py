"""A poll of an earlier instance ends after the router was set up again.

A reload keeps the ``entry_id`` and makes a new coordinator. The old poll may
still be on its way; whatever it reports belongs to nobody any more. Nothing
here asks the internet or a router: the own test is simulated.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import test_internet_log_engine as kit
from test_coordinator import _make_coordinator

from custom_components.openwrt_router import coordinator as coordinator_mod
from custom_components.openwrt_router import internet_log_engine as il
from custom_components.openwrt_router.api import OpenWrtConnectionError
from custom_components.openwrt_router.fleet import FleetOutageTracker

clock = kit.clock
ROUNDS = 20


def picture(engine: Any, now: float) -> dict[str, Any]:
    """Everything a poll can change, without the engine's own clocks."""
    log = engine.log
    return {
        "state": log.state_at(now)[0],
        "gateways": {k: dict(vars(v)) for k, v in log.gateways.items()},
        "mains": set(engine._mains),
        "last_at": log.last_at,
        "spans": [dict(vars(s)) for s in log.spans],
        "days": {k: list(v) for k, v in log.days.items()},
        "stored": len(kit.FakeStore.delayed),
        "own_test": engine.current_test(now),
    }


@pytest.mark.parametrize("sibling", [False, True])
async def test_twenty_reloads_each_with_a_late_answer_of_the_old_one(
    clock: Any,
    sibling: bool,
) -> None:
    """Late failure and late success of every earlier instance change nothing."""
    hass = kit.make_hass("gw", "ap") if sibling else kit.make_hass("gw")
    if sibling:
        await il.async_setup_internet_log(hass, kit.entry("ap"), kit.coordinator())
    current = kit.coordinator()
    await il.async_setup_internet_log(hass, kit.entry("gw"), current)
    current.observer(kit.poll(12.0))
    late: list[Any] = []
    with patch.object(il, "async_help_internet", AsyncMock(return_value=None)) as test:
        for round_no in range(ROUNDS):
            late.append(current.observer)
            await il.async_unload_internet_log(hass, "gw")
            current = kit.coordinator()
            await il.async_setup_internet_log(hass, kit.entry("gw"), current)
            clock.t += 60
            current.observer(kit.poll(12.0))
            clock.t += 1
            engine = il.async_get_internet_log(hass)
            before = picture(engine, clock.t)
            assert before["state"] == "online"
            for old in late:
                old(None)
                old(kit.poll(None))
                old(kit.poll(12.0, wan={}))  # "no main router any more"
            await engine.async_settle()
            assert picture(engine, clock.t) == before, round_no
            assert engine.entries == ({"gw", "ap"} if sibling else {"gw"})
        assert test.await_count == 0
        # the control: the same failure from the current instance counts
        clock.t += 60
        current.observer(None)
        await engine.async_settle()
        assert test.await_count == 1


async def test_a_running_own_test_ends_with_its_router(clock: Any) -> None:
    """The gateway fails, is reloaded while Home Assistant tests the internet.
    The old test books nothing, and the new instance gets its own test."""
    hass = kit.make_hass("gw", "ap")
    old, new = kit.coordinator(), kit.coordinator()
    await il.async_setup_internet_log(hass, kit.entry("gw"), old)
    await il.async_setup_internet_log(hass, kit.entry("ap"), kit.coordinator())
    engine = il.async_get_internet_log(hass)
    old.observer(kit.poll(12.0))
    gate = asyncio.Event()
    asked: list[int] = []

    async def slow() -> None:
        asked.append(1)
        await gate.wait()

    clock.t += 60
    with patch.object(il, "async_help_internet", slow):
        old.observer(None)
        await asyncio.sleep(0)
        assert len(asked) == 1
        await il.async_unload_internet_log(hass, "gw")
        await il.async_setup_internet_log(hass, kit.entry("gw"), new)
        new.observer(kit.poll(12.0))
        before = picture(engine, clock.t)
        clock.t += 60
        new.observer(None)
        await asyncio.sleep(0)
        assert len(asked) == 2, "the old test kept the new one from starting"
        assert engine.current_test(clock.t) is il.NO_TEST
        gate.set()
        await engine.async_settle()
        await asyncio.sleep(0)
    assert before["own_test"] is il.NO_TEST
    assert engine.current_test(clock.t) is None  # the new one's: no answer
    assert engine.log.last_at == clock.t


async def test_the_own_test_of_one_router_survives_the_unload_of_another(
    clock: Any,
) -> None:
    hass = kit.make_hass("gw", "ap")
    gw = kit.coordinator()
    await il.async_setup_internet_log(hass, kit.entry("gw"), gw)
    await il.async_setup_internet_log(hass, kit.entry("ap"), kit.coordinator())
    engine = il.async_get_internet_log(hass)
    gw.observer(kit.poll(12.0))
    gate = asyncio.Event()

    async def slow() -> float:
        await gate.wait()
        return 18.0

    clock.t += 60
    with patch.object(il, "async_help_internet", slow):
        gw.observer(None)
        await asyncio.sleep(0)
        await il.async_unload_internet_log(hass, "ap")
        gate.set()
        await engine.async_settle()
    assert engine.current_test(clock.t) == 18.0


# ======================================================================================
# The coordinator itself: whom a poll tells when its router was unloaded
# ======================================================================================


def _reporting(tracker: Any) -> tuple[Any, Any]:
    coord, api = _make_coordinator()
    coord._entry = MagicMock(entry_id="gw", title="gw")
    coord.attach_outage_tracker(tracker)
    coord.attach_poll_observer(MagicMock())
    coord.attach_log_observer(MagicMock())
    return coord, api


async def _fail(coord: Any) -> None:
    with pytest.raises(coordinator_mod.UpdateFailed):
        await coord._async_update_data()


async def test_a_late_poll_reports_no_outage_of_the_reloaded_router() -> None:
    """Two failures, reload, the third failure of the old poll arrives late."""
    hass = MagicMock()
    tracker = FleetOutageTracker(hass)
    with patch("custom_components.openwrt_router.fleet.async_call_later") as later:
        tracker.register("gw", "gw", lambda: timedelta(seconds=60))
        old, api = _reporting(tracker)
        poll_observer, log_observer = old._poll_observer, old._log_observer
        api.get_wan_status = AsyncMock(side_effect=OpenWrtConnectionError("down"))
        await _fail(old)
        await _fail(old)
        poll_observer.reset_mock()
        # unloaded and set up again under the same id
        tracker.unregister("gw")
        old.detach()
        tracker.register("gw", "gw", lambda: timedelta(seconds=60))
        new, _ = _reporting(tracker)
        new.data = await new._async_update_data()

        await _fail(old)
        old._notify_log([{"msg": "late"}])
        assert dict(tracker.snapshot().down) == {}
        later.assert_not_called()
        poll_observer.assert_not_called()
        log_observer.assert_not_called()

        # the control: the current instance still reports
        new.api.get_wan_status = AsyncMock(side_effect=OpenWrtConnectionError("down"))
        for _ in range(3):
            await _fail(new)
        assert list(tracker.snapshot().down) == ["gw"]
        # and a late success of the old one does not end that outage
        api.get_wan_status = AsyncMock(return_value={"connected": True})
        await old._async_update_data()
        assert list(tracker.snapshot().down) == ["gw"]


@pytest.mark.parametrize("unloaded", [False, True])
def test_a_late_poll_opens_no_repair_issue(unloaded: bool) -> None:
    """Issues are cleared with the unload; nobody would clear a later one."""
    coord, api = _reporting(MagicMock())
    data = coordinator_mod.OpenWrtCoordinatorData()
    data.memory_pressure = {
        "pressure_ratio": 0.99,
        "pressure_pct": 99.0,
        "available_bytes": 10,
        "available_mb": 0.0,
    }
    now = datetime.now(UTC)
    coord._mem_high_since = coord._mem_last_check = now - timedelta(days=1)
    coord.update_interval = timedelta(days=1)
    api.uses_ssh_fallback = True
    coord._ssh_fallback_notified = False
    if unloaded:
        coord.detach()
    with (
        patch.object(coordinator_mod, "async_raise_issue") as ram,
        patch.object(coordinator_mod, "async_sync_ssh_fallback_issue") as ssh,
    ):
        coord._check_memory_pressure(data, now)
        coord._sync_ssh_fallback_issue()
    assert (ram.called, ssh.called) == (not unloaded, not unloaded)
