"""test_rf_load_pause_v15912.py — WiFi RF rests earlier and starts later.

1.59.12 (plan docs/plans/2026-12-21-wlan-funkanalyse-last.md, V6 + V7):

* The extra RF reads of a router rest while its load is elevated, well
  below the 100 % at which the coordinator throttles the poll: from
  ``RF_PAUSE_LOAD_5MIN_PERCENT`` (5 min value) or
  ``RF_PAUSE_LOAD_1MIN_PERCENT`` (1 min value) on, and only again below
  the lower ``RF_RESUME_*`` values (hysteresis, no flapping).
* A round starts ``RF_ROUND_START_DELAY_S`` after the poll, not at once, so
  the poll's own calls and the extra reads do not hit rpcd together.
* RF off: no task, no delay, no read (the call list of the poll is
  unchanged; ``test_wifi_switch_ids_v1492.py`` holds the poll itself).

Fake coordinator, fake reads, fake sleep: no router, no Home Assistant.
Not proven here: how much a real router's load drops.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from rf_center_kit import (
    FakeCoordinator,
    entry,
    new_center,
    options,
    poll,
    poll_data,
    rf_disk,
    rf_hass,
)

from custom_components.openwrt_router import const

STATUS = {"airtime": {"time": 1, "time_busy": 0}}


@pytest.fixture
def disk() -> Any:
    with rf_disk() as fake:
        yield fake


def _data(uptime: float, load1: float, load5: float) -> Any:
    data = poll_data(uptime=uptime)
    data.cpu_load = load1
    data.cpu_load_5min = load5
    return data


async def _router(opts: dict[str, Any]) -> Any:
    coordinator = FakeCoordinator()
    center, clock, reader = await new_center(
        rf_hass(), (entry("e1", opts), coordinator)
    )
    reader.answers[("get_status", "phy1-ap0")] = STATUS
    return center, clock, reader, coordinator


class TestThresholds:
    def test_constants_have_a_gap_and_stay_below_throttling(self):
        assert const.RF_RESUME_LOAD_5MIN_PERCENT < const.RF_PAUSE_LOAD_5MIN_PERCENT
        assert const.RF_RESUME_LOAD_1MIN_PERCENT < const.RF_PAUSE_LOAD_1MIN_PERCENT
        # the coordinator throttles (and RF rests) only above 100 %
        assert const.RF_PAUSE_LOAD_1MIN_PERCENT < 100
        assert const.RF_PAUSE_LOAD_5MIN_PERCENT < 100
        # a round (at most WIFI_RF_ROUND_TIMEOUT_S) still ends before the next poll
        assert (
            const.RF_ROUND_START_DELAY_S + const.WIFI_RF_ROUND_TIMEOUT_S
            < const.SCAN_INTERVAL_SECONDS
        )
        assert const.RF_ROUND_START_DELAY_S > 0

    def test_hysteresis(self):
        from custom_components.openwrt_router.rf_center import load_paused

        p1, p5 = const.RF_PAUSE_LOAD_1MIN_PERCENT, const.RF_PAUSE_LOAD_5MIN_PERCENT
        r1, r5 = const.RF_RESUME_LOAD_1MIN_PERCENT, const.RF_RESUME_LOAD_5MIN_PERCENT
        cases = [
            (False, 10.0, 10.0, False),
            (False, 10.0, p5, True),
            (False, p1, 10.0, True),
            # between the two values: keeps the previous state
            (True, 10.0, r5 + 1, True),
            (False, 10.0, r5 + 1, False),
            (True, r1 + 1, 10.0, True),
            (True, 10.0, 10.0, False),
            # no load value: never a reason to rest
            (False, None, None, False),
            (True, None, None, False),
        ]
        for was, load1, load5, paused in cases:
            assert load_paused(was, load1, load5) is paused, (was, load1, load5)


class TestCenter:
    async def test_reads_rest_at_elevated_load_and_resume_below(self, disk):
        center, clock, reader, coord = await _router(options("get_status"))
        # 1.59.12 values (55 / 40 / 30 with pause 50, resume 35)
        high, middle, low = 55.0, 40.0, 30.0
        for step, load5 in enumerate((high, middle)):
            await poll(center, coord, _data(1000 + 300 * step, 5.0, load5))
            clock.advance(300)
        assert reader.calls == []
        assert center.counters.get("polls_paused_load") == 2
        await poll(center, coord, _data(2000, 5.0, low))
        assert reader.calls == [("get_status", "phy1-ap0")]

    async def test_round_starts_after_the_delay(self, disk):
        center, _clock, reader, coord = await _router(options("get_status"))
        slept: list[float] = []

        async def fake_sleep(seconds: float) -> None:
            slept.append(seconds)
            assert reader.calls == []  # nothing read before the delay

        center.round_delay_s = 20.0
        center.sleep = fake_sleep
        await poll(center, coord, _data(1000, 5.0, 5.0))
        assert slept == [20.0]
        assert reader.calls == [("get_status", "phy1-ap0")]

    async def test_rf_off_no_task_no_delay_no_read(self, disk):
        center, _clock, reader, coord = await _router(options(enabled=False))
        slept: list[float] = []

        async def fake_sleep(seconds: float) -> None:
            slept.append(seconds)

        center.round_delay_s = 20.0
        center.sleep = fake_sleep
        await poll(center, coord, _data(1000, 95.0, 95.0))
        assert slept == [] and reader.calls == []
        assert center.counters.get("polls_paused_load", 0) == 0


# --- review of PR #160: background task, visible rest -------------------------------


def _recording_hass() -> tuple[Any, list[str], list[asyncio.Task[Any]]]:
    """rf_hass that tells tracked tasks from background tasks.

    Home Assistant waits for tracked tasks (``async_create_task``) at start
    and stop; background tasks (``async_create_background_task``) it does
    not wait for and cancels when it stops (homeassistant/core.py, stage 2
    of ``async_stop``: "Cancel all background tasks").
    """
    hass = rf_hass()
    tracked: list[str] = []
    background: list[asyncio.Task[Any]] = []

    def create_task(coro: Any, name: str | None = None, **_kw: Any) -> Any:
        tracked.append(name or "")
        return asyncio.get_running_loop().create_task(coro, name=name)

    def create_background_task(coro: Any, name: str, **_kw: Any) -> Any:
        task = asyncio.get_running_loop().create_task(coro, name=name)
        background.append(task)
        return task

    hass.async_create_task = create_task
    hass.async_create_background_task = create_background_task
    return hass, tracked, background


async def _waiting_router() -> Any:
    """A center whose round waits in its start delay (a real, long wait)."""
    hass, tracked, background = _recording_hass()
    coordinator = FakeCoordinator()
    center, _clock, reader = await new_center(
        hass, (entry("e1", options("get_status")), coordinator)
    )
    reader.answers[("get_status", "phy1-ap0")] = STATUS
    center.round_delay_s = 3600.0
    coordinator.poll(_data(1000, 5.0, 5.0))
    await asyncio.sleep(0)
    return center, reader, tracked, background


class TestRoundTask:
    async def test_round_runs_as_background_task(self, disk):
        center, reader, tracked, background = await _waiting_router()
        assert "openwrt_router wifi rf round" not in tracked
        assert [t.get_name() for t in background] == ["openwrt_router wifi rf round"]
        assert not background[0].done() and reader.calls == []
        center.close()
        await asyncio.gather(*background, return_exceptions=True)

    async def test_unload_cancels_the_waiting_round(self, disk):
        center, reader, _tracked, background = await _waiting_router()
        [task] = background
        center.remove_entry("e1")  # entry unload
        await asyncio.gather(task, return_exceptions=True)
        assert task.cancelled() and reader.calls == []

    async def test_ha_stop_cancels_the_waiting_round(self, disk):
        center, reader, _tracked, background = await _waiting_router()
        [task] = background
        state = center.routers["e1"]
        for t in background:  # what Home Assistant does with background tasks
            t.cancel("Home Assistant is stopping")
        await asyncio.gather(task, return_exceptions=True)
        assert task.cancelled() and reader.calls == []
        assert state.collector.busy is False


class TestVisibleRest:
    async def test_route_shows_since_when_a_router_rests(self, disk):
        from custom_components.openwrt_router.rf_output import overview

        center, clock, reader, coord = await _router(options("get_status"))
        center.mask = lambda out: out
        await poll(center, coord, _data(1000, 5.0, 55.0))  # one peak: rests
        since = clock()
        [row] = overview(center)["routers"]
        assert row["paused_load_since"] == since
        clock.advance(300)
        await poll(center, coord, _data(1300, 5.0, 40.0))  # between: still rests
        [row] = overview(center)["routers"]
        assert row["paused_load_since"] == since  # the start, not the last poll
        await poll(center, coord, _data(1600, 5.0, 30.0))  # below: reads again
        [row] = overview(center)["routers"]
        assert row["paused_load_since"] is None
        assert reader.calls == [("get_status", "phy1-ap0")]
