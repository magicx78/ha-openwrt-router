"""One router of several unloads: nothing of it stays behind (Q12.1).

Two routers, A and B. The probe of A waits for the router when A's entry
unloads. After the unload A has no probe in the air and none waiting, a
late answer of the old call changes nothing (not even after A was set up
again under the same entry id), and B works on as before.

The provider of these tests holds a probe per router and stamps every
answer with a label taken when the call started, so a result can be told
from an older one.
"""

from __future__ import annotations

import asyncio
import dataclasses
from typing import Any

import pytest
from config_manager_kit import (
    CmEnv,
    attach_entry,
    cm_env,
    drain,
    macs,
    unload_entry,
)
from core_test_provider import FakeConfigProvider
from core_testkit import FakeDisks, core_of, router_data, setup_router
from test_background_leftovers_q2 import (
    Handed,
    assert_nothing_left,
    settle,
    unload_entry_without_drain,
)

from custom_components.openwrt_router.enterprise_core import (
    async_unload_entry_core,
)


@pytest.fixture
def disks() -> Any:
    with FakeDisks().patch() as disks:
        yield disks


class HeldProvider(FakeConfigProvider):
    """Probes wait per router; ``stubborn`` ones do not stop on a cancel."""

    def __init__(self) -> None:
        super().__init__()
        self.hold: dict[str, asyncio.Event] = {}
        self.stubborn: dict[str, asyncio.Event] = {}
        self.label = "first"
        self.in_air: dict[str, int] = {}
        self.cancelled: list[str] = []
        self.returned: list[tuple[str, str]] = []
        self.coordinators: list[tuple[str, Any]] = []
        self.started: list[str] = []

    async def async_probe(self, conn: Any, ctx: Any) -> Any:
        rid = conn.router_id
        label = self.label
        self.started.append(rid)
        self.coordinators.append((rid, conn.coordinator))
        self.in_air[rid] = self.in_air.get(rid, 0) + 1
        try:
            gate = self.hold.get(rid)
            if gate is not None:
                try:
                    await gate.wait()
                except asyncio.CancelledError:
                    self.cancelled.append(rid)
                    late = self.stubborn.get(rid)
                    if late is None:
                        raise
                    # an operation that cannot be stopped any more: it goes
                    # on and answers when the router finally does
                    await late.wait()
            result = await super().async_probe(conn, ctx)
        finally:
            self.in_air[rid] -= 1
        self.returned.append((rid, label))
        return {
            name: dataclasses.replace(status, source=f"provider:{label}")
            for name, status in result.items()
        }

    def probes_of(self, rid: str) -> int:
        """Probe calls that reached the provider (counted when they start)."""
        return self.started.count(rid)


def stored_labels(env: CmEnv, rid: str) -> set[str]:
    """Labels of the probe results the core holds for ``rid``."""
    return {s.source for s in env.core.manager._probes.get(rid, {}).values()}


async def two_routers(disks: Any, tmp_path: Any) -> tuple[CmEnv, Handed, HeldProvider]:
    provider = HeldProvider()
    env = await cm_env(disks, tmp_path, routers=2, provider=provider, attach=False)
    handed = Handed(env.hass)
    for entry in env.entries:
        await attach_entry(env, entry)
    assert stored_labels(env, env.rids[0]) == {"provider:first"}
    assert stored_labels(env, env.rids[1]) == {"provider:first"}
    return env, handed, provider


async def hold_probe_of_a(env: CmEnv, provider: HeldProvider) -> None:
    """A probe of A is at the router, a second one waits behind it."""
    rid_a = env.rids[0]
    manager = env.core.manager
    provider.hold[rid_a] = asyncio.Event()
    provider.label = "held"
    assert manager.request_probe(rid_a, "test") is True
    manager._schedule_probe(rid_a, "again")
    await settle()
    assert provider.in_air[rid_a] == 1
    assert rid_a in manager._probe_again
    provider.label = "later"


async def set_up_again(env: CmEnv, index: int = 0) -> Any:
    """The same entry id comes back (reload) with a new coordinator."""
    entry = env.entries[index]
    coord = await setup_router(
        env.hass, entry, router_data(hostname=f"r{index + 1}", macs=macs(index))
    )
    rid = core_of(env.hass).registry.get_by_entry(entry.entry_id).router_id
    assert rid == env.rids[index]
    env.coords[rid] = coord
    return coord


def b_still_works(env: CmEnv, provider: HeldProvider) -> None:
    rid_b = env.rids[1]
    assert env.coords[rid_b].listener_count > 0
    assert env.core.registry.attached(rid_b) is not None
    assert stored_labels(env, rid_b) != set()
    assert len(env.timers.active) == 1


# -- step 1 and 2: unload A while its probe waits ---------------------------------


async def test_unload_of_a_ends_its_probe_and_the_waiting_one(disks, tmp_path):
    env, handed, provider = await two_routers(disks, tmp_path)
    rid_a, rid_b = env.rids
    manager = env.core.manager
    await hold_probe_of_a(env, provider)
    calls_a = provider.probes_of(rid_a)

    await unload_entry_without_drain(env, env.entries[0])
    await settle()

    assert provider.in_air[rid_a] == 0  # the call was stopped, not left waiting
    assert provider.cancelled == [rid_a]
    assert handed.unfinished() == []
    assert rid_a not in manager._probe_tasks
    assert rid_a not in manager._probe_again
    assert rid_a not in manager._probes
    assert manager.summary()["probes_running"] == 0
    assert manager.summary()["probed_routers"] == 1

    # B goes on: a new probe runs and its result is kept
    b_still_works(env, provider)
    calls_b = provider.probes_of(rid_b)
    assert manager.request_probe(rid_b, "test") is True
    await drain(env.hass)
    assert provider.probes_of(rid_b) == calls_b + 1
    assert stored_labels(env, rid_b) == {"provider:later"}

    # nothing of A comes later: not with the gate open, a poll or a tick
    provider.hold.pop(rid_a).set()
    env.coords[rid_a].poll()
    await env.tick()
    await settle()
    assert provider.probes_of(rid_a) == calls_a
    assert rid_a not in manager._probes
    assert manager.request_probe(rid_a, "test") is True  # asked for, but
    await drain(env.hass)
    assert provider.probes_of(rid_a) == calls_a  # no entry, no router call

    await unload_entry(env, env.entries[1])
    await assert_nothing_left(env, handed)


async def test_unload_of_a_before_its_probe_got_a_step(disks, tmp_path):
    """Scheduled and unloaded in the same step: the task ends, no call."""
    env, handed, provider = await two_routers(disks, tmp_path)
    rid_a = env.rids[0]
    manager = env.core.manager
    calls_a = provider.probes_of(rid_a)
    assert manager.request_probe(rid_a, "test") is True
    assert "ConfigurationManager._async_probe_loop" in handed.never_started()
    # no await between the request and the release
    env.runtime.release(env.entries[0].entry_id)
    core_of(env.hass).forget_entry(env.entries[0].entry_id)
    await settle()
    assert handed.never_started() == []
    assert handed.unfinished() == []
    assert provider.probes_of(rid_a) == calls_a
    assert manager.summary()["probes_running"] == 0
    b_still_works(env, provider)
    await env.entries[0].run_on_unload()
    await unload_entry(env, env.entries[1])
    await assert_nothing_left(env, handed)


async def test_failed_setup_of_a_ends_its_probe(disks, tmp_path):
    """Setup of A breaks after the core hook: only HA's unload hooks run."""
    env, handed, provider = await two_routers(disks, tmp_path)
    rid_a = env.rids[0]
    manager = env.core.manager
    await unload_entry(env, env.entries[0])
    provider.hold[rid_a] = asyncio.Event()
    provider.label = "retry"
    await set_up_again(env)  # the core hook attaches and asks for a probe
    await settle()
    assert provider.in_air[rid_a] == 1
    # setup fails here: no async_unload_entry, HA only runs the hooks
    await env.entries[0].run_on_unload()
    await settle()
    assert provider.in_air[rid_a] == 0
    assert handed.unfinished() == []
    assert rid_a not in manager._probe_tasks
    assert rid_a not in manager._probes
    b_still_works(env, provider)
    await unload_entry(env, env.entries[1])
    await assert_nothing_left(env, handed)


# -- step 3: the old answer comes late ---------------------------------------------


async def test_late_answer_of_an_unloaded_router_is_void(disks, tmp_path):
    """The old call cannot be stopped; its answer must not be kept."""
    env, handed, provider = await two_routers(disks, tmp_path)
    rid_a = env.rids[0]
    manager = env.core.manager
    late = provider.stubborn[rid_a] = asyncio.Event()
    await hold_probe_of_a(env, provider)
    calls_a = provider.probes_of(rid_a)

    await unload_entry_without_drain(env, env.entries[0])
    await settle()
    assert provider.cancelled == [rid_a]
    assert provider.in_air[rid_a] == 1  # this one really goes on
    # still: the core does not count or keep anything of A any more
    assert rid_a not in manager._probe_tasks
    assert rid_a not in manager._probe_again
    assert manager.summary()["probes_running"] == 0

    late.set()
    await settle()
    assert provider.returned[-1] == (rid_a, "held")  # the answer did arrive
    assert rid_a not in manager._probes
    assert manager.summary()["probed_routers"] == 1
    assert provider.probes_of(rid_a) == calls_a  # the waiting probe never ran
    assert handed.unfinished() == []
    b_still_works(env, provider)
    await unload_entry(env, env.entries[1])
    await assert_nothing_left(env, handed)


async def test_late_answer_after_reload_does_not_touch_the_new_instance(
    disks, tmp_path
):
    """A is set up again before the old answer: the new probe stands alone."""
    env, handed, provider = await two_routers(disks, tmp_path)
    rid_a = env.rids[0]
    manager = env.core.manager
    late = provider.stubborn[rid_a] = asyncio.Event()
    await hold_probe_of_a(env, provider)
    old_coordinator = env.coords[rid_a]
    calls_a = provider.probes_of(rid_a)

    await unload_entry_without_drain(env, env.entries[0])
    await settle()

    # the new instance: its own probe starts at once, held at the router too
    provider.label = "new"
    new_coordinator = await set_up_again(env)
    await settle()
    assert provider.coordinators[-1] == (rid_a, new_coordinator)
    assert provider.in_air[rid_a] == 2  # old (stubborn) and new
    new_task = manager._probe_tasks[rid_a]
    assert not new_task.done()
    manager._schedule_probe(rid_a, "second of the new instance")
    assert manager._probe_again[rid_a] == "second of the new instance"

    # now the old answer arrives, while the new probe is still in the air
    late.set()
    await settle()
    assert provider.returned[-1] == (rid_a, "held")
    assert stored_labels(env, rid_a) == set()  # nothing old was written
    assert manager._probe_tasks[rid_a] is new_task  # its task was not removed
    assert not new_task.done()
    assert manager._probe_again[rid_a] == "second of the new instance"

    # the new instance finishes by itself: first probe, then the waiting one
    provider.label = "newest"
    provider.hold.pop(rid_a).set()
    await drain(env.hass)
    await settle()
    assert stored_labels(env, rid_a) == {"provider:newest"}
    assert [c for r, c in provider.coordinators if r == rid_a][-2:] == [
        new_coordinator,
        new_coordinator,
    ]
    assert old_coordinator is not new_coordinator
    assert provider.probes_of(rid_a) == calls_a + 2
    assert manager.summary()["probes_running"] == 0
    assert handed.unfinished() == []

    await attach_entry(env, env.entries[0])
    for entry in env.entries:
        await unload_entry(env, entry)
    await assert_nothing_left(env, handed)


async def test_old_answer_first_then_the_new_probe(disks, tmp_path):
    """Reload, the old call is stopped: the new result is the only one."""
    env, handed, provider = await two_routers(disks, tmp_path)
    rid_a = env.rids[0]
    manager = env.core.manager
    await hold_probe_of_a(env, provider)
    await unload_entry_without_drain(env, env.entries[0])
    provider.hold.pop(rid_a)
    provider.label = "new"
    await set_up_again(env)  # no step of the loop since the unload
    await drain(env.hass)
    await settle()
    assert provider.cancelled == [rid_a]
    assert stored_labels(env, rid_a) == {"provider:new"}
    assert manager.summary()["probes_running"] == 0
    assert handed.unfinished() == []
    await attach_entry(env, env.entries[0])
    for entry in env.entries:
        await unload_entry(env, entry)
    await assert_nothing_left(env, handed)


# -- step 4: the last unload and shared things --------------------------------------


async def test_last_unload_with_probes_of_both_in_the_air(disks, tmp_path):
    env, handed, provider = await two_routers(disks, tmp_path)
    rid_a, rid_b = env.rids
    manager = env.core.manager
    await hold_probe_of_a(env, provider)
    provider.hold[rid_b] = asyncio.Event()
    assert manager.request_probe(rid_b, "test") is True
    await settle()
    assert provider.in_air == {rid_a: 1, rid_b: 1}

    await unload_entry_without_drain(env, env.entries[0])
    await settle()
    # shared things stay for B: provider, timer, and B's probe is untouched
    assert provider.in_air == {rid_a: 0, rid_b: 1}
    assert manager.provider_id is not None
    assert len(env.timers.active) == 1
    assert manager.summary()["probes_running"] == 1

    await unload_entry_without_drain(env, env.entries[1])
    await settle()
    assert provider.in_air == {rid_a: 0, rid_b: 0}
    assert sorted(provider.cancelled) == sorted([rid_a, rid_b])
    env.hass.tasks.clear()
    await assert_nothing_left(env, handed)


async def test_removing_an_entry_ends_its_probe_too(disks, tmp_path):
    """``async_remove_entry_core`` without an unload before (defensive)."""
    from custom_components.openwrt_router.enterprise_core import (
        async_remove_entry_core,
    )

    env, handed, provider = await two_routers(disks, tmp_path)
    rid_a = env.rids[0]
    await hold_probe_of_a(env, provider)
    env.runtime.release(env.entries[0].entry_id)
    assert await async_remove_entry_core(env.hass, env.entries[0]) == rid_a
    await settle()
    assert provider.in_air[rid_a] == 0
    assert rid_a not in env.core.manager._probe_tasks
    assert handed.unfinished() == []
    b_still_works(env, provider)
    await env.entries[0].run_on_unload()
    await async_unload_entry_core(env.hass, env.entries[0])  # idempotent
    await unload_entry(env, env.entries[1])
    await assert_nothing_left(env, handed)
