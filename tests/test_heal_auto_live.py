"""Self-Healing without asking, in one piece: from the polls of the router
model to one ``rc init dnsmasq restart`` on that same model and back.

``test_heal_auto`` covers both halves apart: the dry run with the production
facts, and the write path with facts set by hand. Here the facts, the guard,
the executor, the api and the verification are the production ones. Set by
hand: the two latches, the router's mode, and "no backup" (the factory
default). Simulated router only.
"""

from __future__ import annotations

import dataclasses
from types import SimpleNamespace
from typing import Any

import fleet_real_net_case as case
import pytest
from core_testkit import FakeDisks
from test_diag_runtime import disk, ni_disks
from test_heal_auto import repairs, unlocked
from test_heal_c2_executor import RESTART
from test_heal_c2_facts import core
from test_heal_c2i_live_facts import R1, STOPPED, Live, dnsmasq_fails, live
from test_heal_guard_buttons_v1530 import _no_ssh
from test_heal_store_v1530 import advance, disks
from test_heal_x_engine_v1530 import quiet_security
from test_ni_topology_real_net import Fleet, _tokens, fleet

from custom_components.openwrt_router import heal_auto as ha
from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router.core_audit import AuditLog
from custom_components.openwrt_router.core_guard import ActionGuard
from custom_components.openwrt_router.core_models import CapabilityState

__all__ = [
    "core",
    "disk",
    "disks",
    "fleet",
    "live",
    "ni_disks",
    "quiet_security",
    "unlocked",
]

S = hm.ActionState


async def _failed_on_an_ap(live: Live, disks: FakeDisks) -> None:
    """An AP nobody depends on whose dnsmasq procd gave up 8 polls ago."""
    engine = live.engine
    live.as_ap()
    await live.diagnostics()
    await dnsmasq_fails(live)
    for _ in range(6):
        await live.polls(services=STOPPED)
    live.internet()
    hass = engine.hass
    hass.async_create_background_task = hass.async_create_task
    audit = AuditLog(hass)
    await audit.async_load()
    api = engine._api
    api.guard = ActionGuard(hass, audit, router_known=lambda rid: rid == R1)
    api.capability = lambda _rid, _name: SimpleNamespace(
        state=CapabilityState.UNAVAILABLE
    )
    engine._register_guard_actions()
    engine.store.set_settings(
        dataclasses.replace(
            engine.store.settings,
            routers={R1: hm.RouterSettings(mode=hm.HealMode.AUTO_HEAL)},
        )
    )
    live.calls.clear()


async def _tick(live: Live) -> None:
    with _no_ssh():
        live.engine.tick()
        await live.engine.async_flow_idle()


def _writes(live: Live) -> list[Any]:
    return [c for c in live.calls if c[:2] == ("rc", "init")]


async def _next_polls(live: Live, **services: Any) -> None:
    """Two more polls, the engine's clocks moved by the same time, a tick."""
    clock = live.world.clock
    before = clock.now
    await live.polls(**services)
    live.internet()
    after, clock.now = clock.now, before
    advance(live.engine.store, clock, after - before)
    await _tick(live)


async def _until_judged(live: Live, **services: Any) -> hm.RemediationAction:
    for _ in range(40):
        await _next_polls(live, **services)
        [record] = repairs(live.engine)  # never a second one
        if record.state not in (S.VERIFYING, S.FAILED):
            return record
    raise AssertionError(f"no end: {record.state}")


@pytest.mark.usefixtures("quiet_security", "unlocked")
async def test_from_the_polls_to_the_restart_and_back(
    live: Live, disks: FakeDisks
) -> None:
    await _failed_on_an_ap(live, disks)
    await _tick(live)
    assert _writes(live) == [RESTART]
    [record] = repairs(live.engine)
    assert record.state is S.VERIFYING, record.history[-1].reason
    assert he.is_automatic(record)
    [row] = live.engine.store.auto_log
    assert (row["outcome"], row["repair_id"]) == (ha.STARTED, record.action_id)
    # dnsmasq runs again in the next polls: judged from those polls alone
    done = await _until_judged(live)
    assert (done.state, done.history[-1].reason) == (
        S.RESOLVED,
        "verified_repaired_by_action",
    )
    assert _writes(live) == [RESTART]


@pytest.mark.usefixtures("quiet_security", "unlocked")
async def test_a_restart_that_does_not_help_is_not_repeated(
    live: Live, disks: FakeDisks
) -> None:
    await _failed_on_an_ap(live, disks)
    await _tick(live)
    done = await _until_judged(live, services=STOPPED)
    assert done.state is not S.RESOLVED
    assert _writes(live) == [RESTART]


@pytest.mark.usefixtures("quiet_security")
async def test_as_delivered_the_same_fault_writes_nothing(
    live: Live, disks: FakeDisks
) -> None:
    await _failed_on_an_ap(live, disks)
    await _tick(live)
    assert _writes(live) == []
    assert repairs(live.engine) == []
    assert live.engine.store.auto_log[-1]["outcome"] == ha.WOULD_REPAIR


@pytest.mark.usefixtures("quiet_security", "unlocked")
async def test_in_the_real_fleet_an_unsure_place_is_no_obstacle(
    fleet: Fleet, disks: FakeDisks
) -> None:
    """The access point of the real fleet, beside two routers whose place in
    the tree is only inferred (ap4 and ap6). On the real router the automatic
    refused because of them (2026-12-28), and so it would have every time."""
    await _failed_on_an_ap(fleet, disks)
    await _tick(fleet)
    [row] = fleet.engine.store.auto_log
    assert row["outcome"] == ha.STARTED, row
    assert _writes(fleet) == [RESTART]
    [record] = repairs(fleet.engine)
    unsure = _tokens(case.AP4, case.AP6)
    assert record.approval.neighbours_confirmed == unsure


@pytest.mark.usefixtures("quiet_security", "unlocked")
@pytest.mark.parametrize("tree", [None, "changes"])
async def test_an_unreadable_or_changing_tree_still_stops_it(
    fleet: Fleet, disks: FakeDisks, monkeypatch: pytest.MonkeyPatch, tree: str | None
) -> None:
    await _failed_on_an_ap(fleet, disks)
    engine = fleet.engine
    seen: list[int] = []

    def tokens(_entry: str) -> tuple[str, ...] | None:
        seen.append(1)
        if tree is None:
            return None
        return _tokens(case.AP4, case.AP6) if len(seen) == 1 else _tokens(case.AP4)

    monkeypatch.setattr(engine, "_placement_tokens", tokens)
    await _tick(fleet)
    assert seen
    assert _writes(fleet) == []
