"""Nothing of the configuration manager stays behind after an unload (Q2).

Every coroutine handed to ``hass.async_create_task`` or
``hass.async_create_background_task`` is recorded. After each scenario
(unload at once, two entries, reload, the last unload, each repeated) the
tests count what is left: coroutines that never got a step (the source of
"coroutine '..._async_probe_loop' was never awaited"), unfinished tasks,
timers, coordinator listeners, and provider or router calls that still
happen afterwards.
"""

from __future__ import annotations

import asyncio
import inspect
import warnings
from typing import Any

import pytest
from config_manager_kit import (
    CmEnv,
    attach_entry,
    cm_env,
    drain,
    factory_of,
    restart,
    stop,
    unload_entry,
)
from core_testkit import FakeDisks, core_of, router_data, setup_router

from custom_components.openwrt_router import config_manager as cm
from custom_components.openwrt_router.enterprise_core import async_get_core

ROUNDS = 5


@pytest.fixture
def disks() -> Any:
    with FakeDisks().patch() as disks:
        yield disks


class Handed:
    """Every coroutine the integration handed to Home Assistant, with its task."""

    def __init__(self, hass: Any) -> None:
        self.items: list[tuple[Any, asyncio.Task[Any]]] = []
        for name in ("async_create_task", "async_create_background_task"):
            setattr(hass, name, self._recording(getattr(hass, name)))

    def _recording(self, create: Any) -> Any:
        def record(coro: Any, *args: Any, **kwargs: Any) -> Any:
            task = create(coro, *args, **kwargs)
            self.items.append((coro, task))
            return task

        return record

    def never_started(self) -> list[str]:
        return [
            coro.__qualname__
            for coro, _ in self.items
            if inspect.getcoroutinestate(coro) == inspect.CORO_CREATED
        ]

    def unfinished(self) -> list[str]:
        return [coro.__qualname__ for coro, task in self.items if not task.done()]


async def tracked_env(disks: Any, tmp_path: Any, **kwargs: Any) -> tuple[CmEnv, Handed]:
    """``cm_env`` with nothing attached yet, so the recorder sees every task."""
    env = await cm_env(disks, tmp_path, attach=False, **kwargs)
    return env, Handed(env.hass)


async def settle() -> None:
    """Let the loop run what is ready (cancelled tasks need a step to end)."""
    for _ in range(5):
        await asyncio.sleep(0)


async def assert_nothing_left(env: CmEnv, handed: Handed) -> None:
    """After the last unload: no task, timer or listener, and nothing later."""
    await settle()
    assert handed.never_started() == []
    assert handed.unfinished() == []
    assert env.timers.active == []
    assert [c.listener_count for c in env.coords.values()] == [0] * len(env.coords)
    assert async_get_core(env.hass) is None
    assert cm.async_get_runtime(env.hass) is None
    # what would still fire later: a poll of every router and a timer tick
    calls = list(env.provider.calls)
    for coord in env.coords.values():
        coord.poll()
    await env.tick()
    await settle()
    assert env.provider.calls == calls
    assert env.router_calls() == []
    assert handed.unfinished() == []


async def test_unload_at_once_cancels_the_running_probe(disks, tmp_path):
    """The probe waits for the router; the unload must not wait for it."""
    env, handed = await tracked_env(disks, tmp_path)
    env.provider.gates["probe"] = asyncio.Event()  # the router never answers
    entry = env.entries[0]
    with pytest.MonkeyPatch.context() as patcher:
        patcher.setattr(cm, "async_track_time_interval", env.timers, raising=False)
        await cm.async_setup_config_manager(
            env.hass, entry, env.coords[env.rid], provider_factory=factory_of(env)
        )
    assert env.provider.ops("probe") == [("probe", env.rid)]
    assert handed.unfinished() != []  # the probe is in the air
    await unload_entry_without_drain(env, entry)
    await settle()
    assert env.provider.active == 0  # the call was cancelled, not left waiting
    env.hass.tasks.clear()
    await assert_nothing_left(env, handed)


async def unload_entry_without_drain(env: CmEnv, entry: Any) -> None:
    from custom_components.openwrt_router.enterprise_core import (
        async_unload_entry_core,
    )

    cm.async_release_config_manager(env.hass, entry.entry_id)
    await async_unload_entry_core(env.hass, entry)
    await entry.run_on_unload()


async def test_unload_before_the_probe_got_a_step(disks, tmp_path):
    """Provider registered and dropped in the same step of the loop.

    The probe tasks are cancelled before they ran once. They still have to
    end as tasks: a coroutine that is never stepped is what Python reports
    as "was never awaited".
    """
    env, handed = await tracked_env(disks, tmp_path, routers=2)
    manager = env.core.manager
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        unregister = manager.register_provider(env.provider)
        assert len(handed.items) == 2 and len(handed.never_started()) == 2
        unregister()
        await settle()
        assert handed.never_started() == []
        assert handed.unfinished() == []
    assert env.provider.calls == []
    assert manager.summary()["probes_running"] == 0


async def test_two_entries_first_unload_keeps_only_the_other(disks, tmp_path):
    env, handed = await tracked_env(disks, tmp_path, routers=2)
    for entry in env.entries:
        await attach_entry(env, entry)
    first, second = env.entries
    rid_first, rid_second = env.rids
    assert len(env.timers.active) == 1
    await unload_entry(env, first)
    assert handed.unfinished() == []
    assert env.coords[rid_first].listener_count == 0
    assert env.coords[rid_second].listener_count > 0
    assert len(env.timers.active) == 1  # one timer for all routers
    calls = list(env.provider.calls)
    env.coords[rid_first].poll()  # a late poll of the unloaded router
    await env.tick()
    assert [c for c in env.provider.calls[len(calls) :] if c[1] == rid_first] == []
    await unload_entry(env, second)
    await assert_nothing_left(env, handed)


async def test_unload_of_one_entry_while_its_probe_runs(disks, tmp_path):
    """Two routers, the probe of the first is in the air when it unloads.

    Since Q12 the unload ends the call that is on its way (before, only
    the last unload cancelled probes and this one stayed until the router
    answered or the probe timeout). No second call to that router follows.
    More cases: ``test_unload_one_router_q12.py``.
    """
    env, handed = await tracked_env(disks, tmp_path, routers=2)
    for entry in env.entries:
        await attach_entry(env, entry)
    first, second = env.entries
    rid_first = env.rids[0]
    env.provider.gates["probe"] = asyncio.Event()
    manager = env.core.manager
    assert manager.request_probe(rid_first, "test") is True
    manager._schedule_probe(rid_first, "again")  # one more is waiting behind it
    await settle()
    assert env.provider.active == 1
    calls = list(env.provider.calls)
    await unload_entry_without_drain(env, first)
    await settle()
    assert env.provider.active == 0  # cancelled with the unload
    assert handed.unfinished() == []
    assert manager.summary()["probes_running"] == 0
    env.provider.gates.pop("probe").set()
    await drain(env.hass)
    assert handed.unfinished() == []
    assert env.provider.calls == calls  # the waiting probe made no router call
    assert manager.summary()["probes_running"] == 0
    await unload_entry(env, second)
    await assert_nothing_left(env, handed)


async def test_reload_again_and_again_adds_nothing(disks, tmp_path):
    env, handed = await tracked_env(disks, tmp_path, routers=2)
    for entry in env.entries:
        await attach_entry(env, entry)
    listeners = sorted(c.listener_count for c in env.coords.values())
    for _ in range(ROUNDS):
        entry = env.entries[0]
        await unload_entry(env, entry)
        coord = await setup_router(env.hass, entry, router_data(hostname="r1"))
        rid = core_of(env.hass).registry.get_by_entry(entry.entry_id).router_id
        assert rid == env.rids[0]  # the router keeps its id
        env.coords[rid] = coord
        coord.poll()
        await attach_entry(env, entry)
        assert handed.never_started() == []
        assert handed.unfinished() == []
        assert len(env.timers.active) == 1
        assert sorted(c.listener_count for c in env.coords.values()) == listeners
        assert env.core.manager.summary()["probes_running"] == 0
    await stop(env)
    await assert_nothing_left(env, handed)


async def test_last_unload_again_and_again_leaves_nothing(disks, tmp_path):
    env, handed = await tracked_env(disks, tmp_path, routers=2)
    for entry in env.entries:
        await attach_entry(env, entry)
    for _ in range(ROUNDS):
        env = await restart(env)  # stop everything, set the same entries up
        assert handed.never_started() == []
        assert handed.unfinished() == []
        assert len(env.timers.active) == 1
    probes = len(env.provider.ops("probe"))
    assert probes == 2 * (ROUNDS + 1)  # one per router and setup, never more
    await stop(env)
    await assert_nothing_left(env, handed)
    assert env.timers.cancelled == ROUNDS + 1


async def test_real_home_assistant_starts_the_probe_at_once(disks, tmp_path):
    """With the task factory of a real Home Assistant no probe waits unstarted.

    This is why the "never awaited" warning is a matter of the test doubles:
    ``HomeAssistant.async_create_task`` runs the coroutine up to its first
    wait before it returns, so the cancel of an unload always meets a
    started task.
    """
    from homeassistant.core import HomeAssistant

    env, _ = await tracked_env(disks, tmp_path, routers=2)
    real = HomeAssistant(str(tmp_path))
    try:
        env.hass.async_create_task = real.async_create_task
        handed = Handed(env.hass)
        env.provider.gates["probe"] = asyncio.Event()
        unregister = env.core.manager.register_provider(env.provider)
        # both probes are already at the router before the call returns
        assert handed.never_started() == []
        assert sorted(env.provider.ops("probe")) == sorted(
            ("probe", rid) for rid in env.rids
        )
        assert env.provider.active == 2
        unregister()
        await settle()
        assert env.provider.active == 0
        assert handed.unfinished() == []
        # the same for one router alone (Q12): its started probe is stopped
        env.core.manager.register_provider(env.provider)
        assert env.provider.active == 2
        env.core.forget_entry(env.entries[0].entry_id)
        await settle()
        assert env.provider.active == 1
        assert handed.unfinished() == ["ConfigurationManager._async_probe_loop"]
        env.core.forget_entry(env.entries[1].entry_id)
        await settle()
        assert env.provider.active == 0
        assert handed.unfinished() == []
    finally:
        await real.async_stop(force=True)
