"""Configuration manager: what is left after 20 rounds, and under load (Q12.2).

Counted before the setup, after it, after the unload and after time went
on: tasks, timers, coordinator listeners, probes (running, waiting,
stored), locks and the calls that still reach the provider. The other
modules (router log, Self-Healing, channel choice, night rest) are counted
in ``test_unload_counts_engines_q12.py``.

``ROUNDS`` is 20 here; the two older tests of ``test_background_leftovers_q2``
keep their short 5 rounds and are repeated with 20 below.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
import test_background_leftovers_q2 as q2
from config_manager_kit import CmEnv, attach_entry, drain, unload_entry
from core_testkit import FakeDisks
from test_background_leftovers_q2 import Handed, assert_nothing_left, settle
from test_unload_one_router_q12 import set_up_again, two_routers

ROUNDS = 20
LONG_ROUNDS = 120


@pytest.fixture
def disks() -> Any:
    with FakeDisks().patch() as disks:
        yield disks


def counts(env: CmEnv, handed: Handed) -> dict[str, Any]:
    """What the configuration manager holds right now."""
    manager = env.core.manager
    runtime = env.runtime
    return {
        "tasks_unfinished": len(handed.unfinished()),
        "tasks_never_started": len(handed.never_started()),
        "timers": len(env.timers.active),
        "listeners": sorted(c.listener_count for c in env.coords.values()),
        "probes_running": manager.summary()["probes_running"],
        "probes_waiting": len(manager._probe_again),
        "probe_tasks_kept": len(manager._probe_tasks),
        "probed_routers": len(manager._probes),
        "core_locks": len(manager._locks),
        "core_locks_held": manager.summary()["routers_locked"],
        "runtime_tasks": len(runtime._tasks),
        "runtime_routers": len(runtime.routers),
        "runtime_locks": len(runtime._router_locks),
        "runtime_queue": len(runtime._queue),
        "runtime_refresh_waiting": len(runtime._refresh_pending),
    }


# -- the two older tests, 20 rounds each (taken over from the review package) --------


async def test_reload_twenty_times_adds_nothing(monkeypatch, disks, tmp_path):
    monkeypatch.setattr(q2, "ROUNDS", ROUNDS)
    await q2.test_reload_again_and_again_adds_nothing(disks, tmp_path)


async def test_last_unload_twenty_times_leaves_nothing(monkeypatch, disks, tmp_path):
    monkeypatch.setattr(q2, "ROUNDS", ROUNDS)
    await q2.test_last_unload_again_and_again_leaves_nothing(disks, tmp_path)


# -- one router unloads while its probe waits, 20 rounds ------------------------------


async def test_twenty_unloads_of_one_router_with_a_probe_in_the_air(disks, tmp_path):
    env, handed, provider = await two_routers(disks, tmp_path)
    rid_a, rid_b = env.rids
    manager = env.core.manager
    steady = steady_counts(env, handed)
    assert steady["tasks_unfinished"] == 0
    assert steady["timers"] == 1
    assert steady["probed_routers"] == 2
    assert steady["probe_tasks_kept"] == 0  # a finished probe forgets its task
    b_probes = provider.probes_of(rid_b)
    for round_no in range(ROUNDS):
        provider.hold[rid_a] = asyncio.Event()
        provider.label = f"held {round_no}"
        assert manager.request_probe(rid_a, "test") is True
        manager._schedule_probe(rid_a, "again")
        await settle()
        assert provider.in_air[rid_a] == 1
        in_the_air = counts(env, handed)
        assert in_the_air["probes_running"] == 1
        assert in_the_air["probes_waiting"] == 1

        await q2.unload_entry_without_drain(env, env.entries[0])
        await settle()
        after = steady_counts(env, handed)
        assert provider.in_air[rid_a] == 0
        assert after == {
            **steady,
            "listeners": sorted([0, steady["listeners"][1]]),
            "probed_routers": 1,
            "runtime_routers": 1,
        }, round_no

        # time goes on: a tick and a late poll of the unloaded router
        env.clock.advance(minutes=5)
        env.coords[rid_a].poll()
        await env.tick()
        await settle()
        assert steady_counts(env, handed) == after, round_no

        provider.hold.pop(rid_a)
        provider.label = f"round {round_no}"
        await set_up_again(env)
        await attach_entry(env, env.entries[0])
        assert steady_counts(env, handed) == steady, round_no
        assert q2_labels(env, rid_a) == {f"provider:round {round_no}"}
    # B was never asked again because of A
    assert provider.probes_of(rid_b) == b_probes
    assert provider.probes_of(rid_a) == 1 + 2 * ROUNDS  # held + new, per round
    assert len(provider.cancelled) == ROUNDS
    assert manager.stats["probes_void"] == 0  # every call stopped on the cancel
    made = len(handed.items)
    for entry in env.entries:
        await unload_entry(env, entry)
    await assert_nothing_left(env, handed)
    print(f"\nQ12 one router, {ROUNDS} rounds: steady={steady} tasks_made={made}")


def steady_counts(env: CmEnv, handed: Handed) -> dict[str, Any]:
    """``counts`` without the lock tables, which only their bound is asked of.

    A lock is made on the first use of a router and stays (one per router
    id, in the core and in the runtime): that is a fixed size, not growth.
    """
    out = counts(env, handed)
    for name in ("core_locks", "runtime_locks"):
        assert out.pop(name) <= len(env.rids), name
    return out


def q2_labels(env: CmEnv, rid: str) -> set[str]:
    return {s.source for s in env.core.manager._probes.get(rid, {}).values()}


# -- a longer run: routers come and go, answer or not -----------------------------------


async def test_a_long_run_with_changing_reachability(disks, tmp_path):
    """120 rounds of polls, ticks, probes, reloads; A is flaky, B is steady.

    The highest values during the run (peak) and what stays after each
    clean-up are kept apart: the peak may be more than the steady state,
    the rest after a clean-up may not grow.
    """
    env, handed, provider = await two_routers(disks, tmp_path)
    rid_a, rid_b = env.rids
    manager = env.core.manager
    steady = steady_counts(env, handed)
    peak = {"tasks_unfinished": 0, "probes_running": 0, "provider_in_air": 0}
    reloads = unloads_in_the_air = stubborn_rounds = 0

    def look() -> None:
        peak["tasks_unfinished"] = max(
            peak["tasks_unfinished"], len(handed.unfinished())
        )
        peak["probes_running"] = max(
            peak["probes_running"], manager.summary()["probes_running"]
        )
        peak["provider_in_air"] = max(
            peak["provider_in_air"], sum(provider.in_air.values())
        )

    for round_no in range(LONG_ROUNDS):
        provider.label = f"round {round_no}"
        env.clock.advance(minutes=5)
        # A answers two polls of three, B always
        env.coords[rid_a].poll(success=round_no % 3 != 1)
        env.coords[rid_b].poll()
        if round_no % 4 == 0:
            manager.request_probe(rid_b, "load")
        hold = round_no % 5 == 0
        stubborn = round_no % 15 == 0  # always a round with a reload
        if hold:
            provider.hold[rid_a] = asyncio.Event()
            if stubborn:
                provider.stubborn[rid_a] = asyncio.Event()
                stubborn_rounds += 1
            manager.request_probe(rid_a, "load")
            manager._schedule_probe(rid_a, "load again")
            await settle()
            look()
        if round_no % 3 == 0:
            # reload A, with its probe in the air on every fifth round
            unloads_in_the_air += 1 if stubborn else 0
            await q2.unload_entry_without_drain(env, env.entries[0])
            await settle()
            look()
            late = provider.stubborn.pop(rid_a, None)
            provider.hold.pop(rid_a, None)
            await set_up_again(env)
            if late is not None:
                late.set()  # the old call answers into the new instance
                await settle()
            await attach_entry(env, env.entries[0])
            reloads += 1
        else:
            if (gate := provider.hold.pop(rid_a, None)) is not None:
                gate.set()
            if (late := provider.stubborn.pop(rid_a, None)) is not None:
                late.set()
        look()
        await env.tick()
        await drain(env.hass)
        await settle()
        after = steady_counts(env, handed)
        assert after == steady, (round_no, after)
        assert sum(provider.in_air.values()) == 0, round_no
        if stubborn:
            # the old call answered after the reload: only the new result
            # is kept (A did not answer its poll, so there may be none)
            assert q2_labels(env, rid_a) <= {f"provider:round {round_no}"}
            assert "provider:held" not in q2_labels(env, rid_a)

    assert reloads == LONG_ROUNDS // 3
    assert peak["probes_running"] <= 2  # never more than one per router
    assert peak["provider_in_air"] <= 2
    assert manager.stats["probes_void"] == stubborn_rounds  # late answers, dropped
    assert unloads_in_the_air == stubborn_rounds
    print(
        f"\nQ12 long run: rounds={LONG_ROUNDS} reloads={reloads} "
        f"probes={manager.stats['probes']} void={manager.stats['probes_void']} "
        f"coalesced={manager.stats['probes_coalesced']} peak={peak} "
        f"steady={steady} tasks_made={len(handed.items)}"
    )
    for entry in env.entries:
        await unload_entry(env, entry)
    await assert_nothing_left(env, handed)
