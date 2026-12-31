"""Self-Healing, package C2-D1: the executor up to the router call.

The write path stays switched off in production (``WRITE_PATH_AVAILABLE``
and ``EXECUTABLE_IN_RELEASE`` unchanged); only a switch of the test
environment opens it here.

Covered here:

* review of C2-C, P2-2: maintenance, breaker and concurrent repair take the
  stricter of engine and facts source;
* the write path stays closed in this release (constants, every entry
  point, the executor) and only ``heal_executor`` calls the typed restart;
* the approval path: candidate record, backup, first preflight, guard
  request, approval bound to binding and fingerprint, last preflight,
  redeem and consume, durable EXECUTING, exactly one call (AK3, AK4);
* the call's result (AK6), a restart during the call, the lock against
  buttons (AK8), the audit with codes only (AK9), E2 and E3;

Router names are roles; no address, hostname or client name.
"""

from __future__ import annotations

import ast
import asyncio
import dataclasses
import json
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock

import full_router_kit as kit
import pytest
from core_testkit import ADMIN_ID, SECRET, USER_ID, add_user
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from test_heal_engine_v1530 import World, world
from test_heal_guard_buttons_v1530 import TITLE, _no_ssh
from test_heal_guard_buttons_v1530 import World as GuardWorld
from test_heal_preflight_v1530 import BKP
from test_heal_preflight_v1530 import facts as pf_facts
from test_heal_store_v1530 import disks
from test_heal_x_engine_v1530 import GOOD_CONTEXT

from custom_components.openwrt_router import heal_catalog as hc
from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_executor as hexe
from custom_components.openwrt_router import heal_journal as hj
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_preflight as hpf
from custom_components.openwrt_router import heal_store as hs
from custom_components.openwrt_router.core_models import Actor as CoreActor
from custom_components.openwrt_router.core_models import ActorKind, CapabilityState

__all__ = ["disks", "world"]  # fixtures used here


# --- P2-2: the stricter of engine and source -------------------------------------------


class Says:
    """A facts source that states the three blocking flags."""

    def __init__(self, value: bool | None) -> None:
        self.value = value

    def facts(self, context: he.DecisionContext) -> he.HealFacts:
        return he.HealFacts(
            context=dataclasses.replace(
                GOOD_CONTEXT,
                in_maintenance=self.value,
                breaker_open=self.value,
                concurrent_repair=self.value,
            )
        )


@pytest.mark.parametrize(
    ("engine", "source", "expected"),
    [
        (False, True, True),  # the source adds a block: it stands
        (None, True, True),
        (True, False, True),  # the source cannot lift the engine's block
        (True, None, True),
        (False, False, False),
        (False, None, False),  # a silent source changes nothing
        (None, False, None),  # unknown stays unknown, never "clear"
        (None, None, None),
    ],
)
def test_the_stricter_flag_of_engine_and_source(
    engine: bool | None, source: bool | None, expected: bool | None
) -> None:
    assert he._stricter(engine, source) is expected


async def test_a_source_block_is_not_overwritten_by_the_engine(
    world: World,
) -> None:
    engine = await world.start(decider=he.PolicyDecider())
    world.open("inc-1")
    [record] = world.records()
    context = dataclasses.replace(
        engine.context_for(record),
        in_maintenance=False,
        maintenance_known=True,
        concurrent_repair=False,
    )
    assert context.concurrent_repair is False
    decider = he.PolicyDecider(Says(True))
    inp = decider.decision_input(context, decider._facts(context))
    assert inp.context.in_maintenance is True
    assert inp.context.concurrent_repair is True
    assert inp.context.breaker_open is True
    # and a source saying "clear" never lifts an engine block
    blocked = dataclasses.replace(context, in_maintenance=True, concurrent_repair=True)
    decider = he.PolicyDecider(Says(False))
    inp = decider.decision_input(blocked, decider._facts(blocked))
    assert inp.context.in_maintenance is True
    assert inp.context.concurrent_repair is True


# --- C2-D1: the approval path up to the one router call -------------------------------
#
# A real core (registry, guard, audit) with one router and an admin user, a
# real store on the fake disk, the router model of ``full_router_kit`` (its
# api records every ubus call) and a facts source that answers green
# preflight facts. The write path is opened only by the fixture ``opened``.

RESTART = ("rc", "init", {"name": "dnsmasq", "action": "restart"})
ADMIN = CoreActor(kind=ActorKind.USER, user_id=ADMIN_ID)
PLAIN = CoreActor(kind=ActorKind.USER, user_id=USER_ID)
# the token type of a browser login (C2-E, E5: a long-lived token never decides)
SESSION = he.TOKEN_TYPE_SESSION
S = hm.ActionState


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> None:
    """The switch of the test environment: both constants and the delivery
    latch on (the latch's default stays off, see
    ``test_heal_c2_release_gate.py``)."""
    monkeypatch.setattr(he, "WRITE_PATH_AVAILABLE", True)
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", True)
    monkeypatch.setattr(
        hc,
        "EXECUTABLE_IN_RELEASE",
        frozenset({"observe.evaluate", "service.restart"}),
    )


def _decision() -> hm.Decision:
    return hm.Decision(
        outcome=hm.DecisionOutcome.REQUIRES_APPROVAL,
        score=0.8,
        factors=(hm.Factor(factor="policy", value=0.8, reason="test"),),
        why="risk_requires_approval",
        why_not=None,
    )


class Source:
    """Candidate service.restart/dnsmasq and green preflight facts."""

    def __init__(self, flow: Flow) -> None:
        self.flow = flow
        self.over: dict[str, Any] = {}
        self.backups: list[tuple[Any, ...]] = []
        self.candidate_action: Any = hc.validate(
            "service.restart", {"service": "dnsmasq"}
        )
        self.collected = 0

    def candidate(self, engine: Any, record: Any) -> he.Candidate | None:
        if self.candidate_action is None:
            return None
        return he.Candidate(
            action=self.candidate_action,
            proposal=he.Proposal(
                decision=_decision(),
                risk=hm.Risk(risk_class=hm.RiskClass.MEDIUM, reasons=("test",)),
            ),
        )

    def preflight_facts(self, engine: Any, record: Any) -> hpf.PreflightFacts:
        self.collected += 1
        over = {"login_is_root": True, **self.over}
        if self.backups:
            over["backups"] = tuple(self.backups)
        return pf_facts(
            router_id=record.router_id,
            safe_at=engine.store.now(),
            wall_at=engine.clock(),
            **over,
        )


class Flow:
    """The world of the approval path."""

    def __init__(self) -> None:
        self.w: Any = None
        self.gw: Any = None
        self.source: Source = Source(self)
        self.api_present = True

    async def start(self, *, mode: hm.HealMode = hm.HealMode.APPROVAL) -> Flow:
        self.w = await GuardWorld().start()
        # the guard dates its approvals with the real clock (as in HA); the
        # test clock stands still, a few seconds ahead of the request
        self.w.clock.now = time.time() + 5
        self.gw = await self.w.gateway()
        engine = self.engine
        hass = engine.hass
        hass.async_create_background_task = hass.async_create_task
        engine._register_guard_actions()
        engine.execution_source = self.source
        engine.router_api = lambda _rid: self.gw.api if self.api_present else None
        # the gate right before the call fails closed on unknown maintenance
        # or findings (review of C2-E, P3-2): a quiet NI and Security Center
        engine._ni_maintenance = lambda _rid: False
        engine.open_security_findings = lambda _rid: 0
        self.load_router()
        self.set_mode(mode)
        return self

    def load_router(self, loaded: bool = True) -> None:
        """The router's entry is (not) LOADED in HA and in the engine."""
        entry_id = self.engine.entry_for_router(self.rid)
        assert entry_id is not None
        entry = self.engine.hass.config_entries.async_get_entry(entry_id)
        entry.state = ConfigEntryState.LOADED if loaded else ConfigEntryState.NOT_LOADED
        if loaded:
            self.engine.add_entry(entry_id)
        else:
            self.engine.remove_entry(entry_id)

    @property
    def engine(self) -> he.HealEngine:
        return self.w.engine

    @property
    def store(self) -> Any:
        return self.w.store

    @property
    def rid(self) -> str:
        return self.w.rid

    def set_mode(self, mode: hm.HealMode) -> None:
        settings = self.store.settings
        self.store.set_settings(
            dataclasses.replace(
                settings, routers={self.rid: hm.RouterSettings(mode=mode)}
            )
        )

    def proposed(self, incident: str = "inc-1") -> str:
        """An observe record in PROPOSED, as the engine leaves it."""
        clock = self.engine.clock
        action = hm.RemediationAction.new(
            router_id=self.rid,
            action_type=he.OBSERVE_ACTION,
            ts=clock(),
            actor=hm.Actor.ENGINE,
            reason="incident_opened",
            params={"incident": incident},
            incident_id=incident,
            incident_type="system_service_restart",
        )
        aid = self.store.add(action).action.action_id
        for state in (S.ANALYZED, S.PROPOSED):
            self.store.apply(
                aid, state, actor=hm.Actor.ENGINE, ts=clock(), reason="step"
            )
        return aid

    def writes(self) -> list[Any]:
        """The router writes the model saw (``rc init``)."""
        return [c for c in self.gw.calls if c[0] == "rc" and c[1] == "init"]

    async def idle(self) -> None:
        await self.engine.async_flow_idle()

    async def waiting(self) -> hm.RemediationAction:
        """Observe record -> candidate in WAITING_APPROVAL."""
        source_id = self.proposed()
        result = await self.engine.async_request_preflight(
            source_id, ADMIN, token_type=SESSION
        )
        assert result.ok, result.code
        await self.idle()
        record = self.store.get(result.action.action_id)
        assert record.state is S.WAITING_APPROVAL, record.history[-1].reason
        return record

    async def approve(self, record: hm.RemediationAction) -> he.FlowResult:
        return await self.engine.async_approve(
            record.action_id,
            ADMIN,
            binding_hash=record.approval.binding_hash,
            fingerprint=record.state_fingerprint,
            token_type=SESSION,
            config_acknowledged=True,
        )

    def last_reason(self, action_id: str) -> str:
        return self.store.get(action_id).history[-1].reason


async def _flow(**kw: Any) -> Flow:
    return await Flow().start(**kw)


def _states(record: hm.RemediationAction) -> list[str]:
    return [h.to_state.value for h in record.history]


def _call_reason(record: hm.RemediationAction) -> str:
    """The reason of the step out of EXECUTING (the call's result)."""
    [step] = [h for h in record.history if h.from_state is S.EXECUTING]
    return step.reason


# --- the write path stays closed in this release ---------------------------------------


@pytest.fixture(params=["engine_switch", "catalog_switch"])
def closed(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Either switch alone closes the write path (C2-D2 opened both); the
    delivery latch is on, so the switch under test is the one that shuts."""
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", True)
    if request.param == "engine_switch":
        monkeypatch.setattr(he, "WRITE_PATH_AVAILABLE", False)
    else:
        monkeypatch.setattr(
            hc, "EXECUTABLE_IN_RELEASE", frozenset({"observe.evaluate"})
        )


async def test_either_closed_switch_closes_the_write_path(
    disks: Any, closed: None
) -> None:
    """With one switch off no entry point reaches a router write.

    Every entry point of the approval path refuses before it touches a
    record, the guard or a router; the executor refuses even a ticket the
    engine built.
    """
    assert hexe.write_path_open("service.restart") is False
    flow = await _flow()
    source_id = flow.proposed()
    before = flow.store.get(source_id)
    events = len(list(flow.w.api.events(limit=500)))
    engine = flow.engine
    with _no_ssh():
        results = [
            await engine.async_request_preflight(source_id, ADMIN, token_type=SESSION),
            await engine.async_approve(
                source_id,
                ADMIN,
                binding_hash="0" * 64,
                fingerprint="0" * 64,
                token_type=SESSION,
                config_acknowledged=True,
            ),
            await engine.async_reject(source_id, ADMIN, token_type=SESSION),
            await engine.async_cancel(source_id, ADMIN, token_type=SESSION),
            await engine.async_escalate(source_id, ADMIN, token_type=SESSION),
            await engine.async_set_mode(
                flow.rid, hm.HealMode.APPROVAL, ADMIN, token_type=SESSION
            ),
            await engine.async_release_hold(flow.rid, ADMIN, token_type=SESSION),
        ]
        await flow.idle()
    assert {r.code for r in results} == {he.BLOCK_NO_WRITE_PATH}
    assert not any(r.ok for r in results)
    assert flow.store.get(source_id) == before
    assert len(flow.store.actions) == 1
    assert flow.gw.calls == []
    assert len(list(flow.w.api.events(limit=500))) == events
    # a ticket (only the engine holds the key) is refused before any call
    ticket = hexe.ExecutionTicket(
        key=hexe._ENGINE_KEY,
        action_id=source_id,
        router_id=flow.rid,
        action=hc.validate("service.restart", {"service": "dnsmasq"}),
        binding_hash="0" * 64,
        fingerprint="0" * 64,
        authorization_id="auth",
    )
    api = AsyncMock()
    result = await hexe.async_execute(ticket, flow.store, api)
    assert result.refused is hexe.ExecutionRefused.WRITE_PATH_CLOSED
    assert not result.called
    api.restart_service_typed.assert_not_called()
    # the plans route still names the closed write path
    assert he.BLOCK_NO_WRITE_PATH in engine.plan_for(before).blockers


def test_only_the_executor_calls_the_typed_restart() -> None:
    """A source scan: ``restart_service_typed`` is called in heal_executor
    only (api.py defines it); no other module of the integration names it."""
    root = Path(he.__file__).parent
    callers: set[str] = set()
    for path in sorted(root.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr == "restart_service_typed":
                callers.add(path.name)
            if isinstance(node, ast.Constant) and node.value == "restart_service_typed":
                callers.add(path.name)
    assert callers == {"heal_executor.py"}
    assert list(hexe.ROUTER_CALLS) == ["service.restart"]
    assert hexe.EXECUTABLE_SERVICES == frozenset({"dnsmasq"})


def test_only_the_engine_builds_a_ticket() -> None:
    with pytest.raises(TypeError):
        hexe.ExecutionTicket(
            key=object(),
            action_id="act_x",
            router_id="rtr_x",
            action=hc.validate("service.restart", {"service": "dnsmasq"}),
            binding_hash="b",
            fingerprint="f",
            authorization_id="a",
        )


# --- the whole path: exactly one call, in order ----------------------------------------


async def test_the_path_ends_in_exactly_one_router_call(
    disks: Any, opened: None
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    assert record.action_type == "service.restart"
    assert dict(record.params) == {"service": "dnsmasq"}
    assert record.approval.status is hm.ApprovalStatus.PENDING
    assert record.approval.requested_by is hm.Actor.ENGINE
    assert record.backup_ref.reason == hm.BACKUP_NOT_AVAILABLE  # option off
    assert flow.writes() == []  # nothing before the approval
    with _no_ssh():
        result = await flow.approve(record)
        assert result.ok and result.code == "approved"
        await flow.idle()
    done = flow.store.get(record.action_id)
    assert done.state is S.VERIFYING
    assert _states(done)[-5:] == [
        "preflight",
        "waiting_approval",
        "approved",
        "executing",
        "verifying",
    ]
    ex = done.execution
    assert ex.call_result is hm.CallResult.OK
    assert ex.intent_written_at is not None
    assert ex.intent_written_at <= ex.call_started_at <= ex.call_finished_at
    assert done.history[-1].reason == "call_ok_ok"
    assert flow.writes() == [RESTART]
    # the guard approval was redeemed and used once
    approval = flow.w.api.guard.get_approval(done.approval.guard_approval_id)
    assert str(approval.status) == "used"
    # the observe record was superseded by its candidate
    [observe] = [
        a for a in flow.store.actions.values() if a.action_type == "observe.evaluate"
    ]
    assert observe.state is S.CANCELLED
    assert he._superseded(observe)
    assert flow.engine.counters["router_calls"] == 1


async def test_the_durable_record_is_on_disk_before_the_call(
    disks: Any, opened: None
) -> None:
    """The intent is written (and read back from disk) before the call."""
    flow = await _flow()
    record = await flow.waiting()
    seen: list[Any] = []
    api = flow.gw.api
    real = api.restart_service_typed

    async def spy(name: str) -> Any:
        reloaded = hs.SelfHealingStore(
            flow.engine.hass, clock=flow.w.clock, monotonic=flow.w.clock.mono
        )
        load = await reloaded.async_load()
        seen.append((reloaded.get(record.action_id), load))
        return await real(name)

    api.restart_service_typed = spy
    await flow.approve(record)
    await flow.idle()
    [(on_disk, load)] = seen
    # the restart rule of a store loaded meanwhile: never a second call
    assert on_disk.state is S.VERIFYING
    assert on_disk.flags.interrupted is True
    assert on_disk.execution.intent_written_at is not None
    assert [r[0] for r in load.recovered] == [record.action_id]
    assert flow.writes() == [RESTART]


async def test_a_restart_during_the_call_makes_no_second_call(
    disks: Any, opened: None
) -> None:
    """HA stops while the call runs: the record is VERIFYING interrupted
    after the next start, and nothing calls the router again."""
    flow = await _flow()
    record = await flow.waiting()
    api = flow.gw.api
    started = asyncio.Event()

    async def hang(name: str) -> Any:
        flow.gw.calls.append(RESTART)  # it was sent
        started.set()
        await asyncio.sleep(3600)

    api.restart_service_typed = hang
    await flow.approve(record)
    await asyncio.wait_for(started.wait(), 10)  # fails, never hangs
    await flow.engine.async_stop()  # HA stops; the call task is cancelled
    store = hs.SelfHealingStore(
        flow.engine.hass, clock=flow.w.clock, monotonic=flow.w.clock.mono
    )
    load = await store.async_load()
    after = store.get(record.action_id)
    assert after.state is S.VERIFYING
    assert after.flags.interrupted is True
    assert after.execution.call_result is None  # unknown, not guessed
    assert [r[0] for r in load.recovered] == [record.action_id]
    engine = he.HealEngine(
        flow.engine.hass, clock=flow.w.clock, monotonic=flow.w.clock.mono, store=store
    )
    engine.loaded = True
    engine._api = flow.w.api
    engine.execution_source = flow.source
    engine.router_api = lambda _rid: api
    again = await engine.async_approve(
        record.action_id,
        ADMIN,
        binding_hash=record.approval.binding_hash,
        fingerprint=record.state_fingerprint,
        token_type=SESSION,
        config_acknowledged=True,
    )
    await engine.async_flow_idle()
    assert again.code in ("already_approved", he.BLOCK_NO_WRITE_PATH)
    assert flow.writes() == [RESTART]


# --- AK4: a repeated approval ----------------------------------------------------------


async def test_a_repeated_approval_never_calls_twice(disks: Any, opened: None) -> None:
    flow = await _flow()
    record = await flow.waiting()
    first, second = await asyncio.gather(flow.approve(record), flow.approve(record))
    await flow.idle()
    third = await flow.approve(record)
    await flow.idle()
    assert {first.code, second.code} == {"approved", "already_approved"}
    assert third.ok and third.code == "already_approved"
    assert third.action.action_id == record.action_id
    assert flow.writes() == [RESTART]


# --- AK3: every condition before the call ----------------------------------------------


async def test_the_preflight_needs_the_approval_mode(disks: Any, opened: None) -> None:
    flow = await _flow(mode=hm.HealMode.OBSERVE)
    source_id = flow.proposed()
    result = await flow.engine.async_request_preflight(
        source_id, ADMIN, token_type=SESSION
    )
    assert result.code == "mode_not_approval"
    assert flow.store.get(source_id).state is S.PROPOSED
    assert flow.writes() == []


async def test_only_a_verified_admin_starts_the_preflight(
    disks: Any, opened: None
) -> None:
    flow = await _flow()
    add_user(flow.engine.hass, USER_ID, admin=False)
    source_id = flow.proposed()
    for actor in (PLAIN, CoreActor.for_module("self_healing"), None):
        result = await flow.engine.async_request_preflight(
            source_id, actor, token_type=SESSION
        )
        assert not result.ok
    assert flow.store.get(source_id).state is S.PROPOSED
    assert len(flow.store.actions) == 1


async def test_a_blocked_first_preflight_cancels_without_a_request(
    disks: Any, opened: None
) -> None:
    flow = await _flow()
    flow.source.over = {"poll_ok": False}
    source_id = flow.proposed()
    seen: list[Any] = []
    flow.engine.reconcile = lambda: seen.append(
        flow.store.get(result.action.action_id).state
    )
    result = await flow.engine.async_request_preflight(
        source_id, ADMIN, token_type=SESSION
    )
    await flow.idle()
    record = flow.store.get(result.action.action_id)
    assert record.state is S.CANCELLED
    assert flow.last_reason(record.action_id) == "preflight_blocked"
    # looked at again at once (the fault is still there), after the record ended
    assert seen == [S.CANCELLED]
    # the checks stay in the record: the tab says why it was cancelled
    assert record.preflight
    assert any(c.outcome is not hm.CheckOutcome.PASS for c in record.preflight)
    assert all(c.reason for c in record.preflight)
    assert record.approval.guard_approval_id is None
    assert flow.w.api.guard.pending_approvals() == ()
    assert flow.writes() == []


async def test_a_reason_with_a_colon_still_ends_the_record(
    disks: Any, opened: None
) -> None:
    """``capability_unavailable:<cap>`` has no stored form (no ``:`` in a
    model code): the record still ends, the check is kept without its
    reason (review of PR #154, P1)."""
    flow = await _flow()
    caps = {c: "available" for c in hpf.CAPABILITIES_READ}
    flow.source.over = {
        "capabilities": tuple(sorted({**caps, "transport.ubus": "unavailable"}.items()))
    }
    source_id = flow.proposed()
    result = await flow.engine.async_request_preflight(
        source_id, ADMIN, token_type=SESSION
    )
    await flow.idle()
    record = flow.store.get(result.action.action_id)
    assert record.state is S.CANCELLED
    assert flow.last_reason(record.action_id) == "preflight_blocked"
    [check] = [c for c in record.preflight if c.check == "action_supported"]
    assert check.outcome is hm.CheckOutcome.FAIL and check.reason is None
    assert flow.engine.counters.get("errors", 0) == 0


async def test_no_candidate_no_record(disks: Any, opened: None) -> None:
    flow = await _flow()
    flow.source.candidate_action = hc.validate("service.restart", {"service": "odhcpd"})
    source_id = flow.proposed()
    result = await flow.engine.async_request_preflight(
        source_id, ADMIN, token_type=SESSION
    )
    assert result.code == he.BLOCK_NOT_EXECUTABLE  # E4: dnsmasq only
    assert flow.store.get(source_id).state is S.PROPOSED
    flow.source.candidate_action = None
    # C2-H: one preflight per router and 30 s; a new window for the next ask
    flow.w.api.guard._guard._calls.clear()
    result = await flow.engine.async_request_preflight(
        source_id, ADMIN, token_type=SESSION
    )
    assert result.code == he.BLOCK_NOT_EXECUTABLE
    assert len(flow.store.actions) == 1


async def test_the_approval_is_bound_to_what_the_admin_saw(
    disks: Any, opened: None
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    for binding, fingerprint in (
        ("0" * 64, record.state_fingerprint),
        (record.approval.binding_hash, "0" * 64),
    ):
        result = await flow.engine.async_approve(
            record.action_id,
            ADMIN,
            binding_hash=binding,
            fingerprint=fingerprint,
            token_type=SESSION,
            config_acknowledged=True,
        )
        assert result.code == "binding_changed"
    add_user(flow.engine.hass, USER_ID, admin=False)
    result = await flow.engine.async_approve(
        record.action_id,
        PLAIN,
        binding_hash=record.approval.binding_hash,
        fingerprint=record.state_fingerprint,
        token_type=SESSION,
    )
    assert result.code == "actor_not_admin"  # checked before the guard
    await flow.idle()
    assert flow.store.get(record.action_id).state is S.WAITING_APPROVAL
    assert flow.writes() == []


async def test_a_changed_state_after_the_approval_cancels(
    disks: Any, opened: None
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    flow.source.over = {"role": "dumb_ap"}  # in the fingerprint
    await flow.approve(record)
    await flow.idle()
    after = flow.store.get(record.action_id)
    assert after.state is S.CANCELLED
    assert flow.last_reason(record.action_id) == "binding_changed"
    assert after.approval.status is hm.ApprovalStatus.INVALIDATED
    assert flow.writes() == []


async def test_an_expired_approval_never_executes(disks: Any, opened: None) -> None:
    flow = await _flow()
    record = await flow.waiting()
    flow.w.clock.now = record.approval.expires_at + 1
    await flow.approve(record)
    await flow.idle()
    assert flow.store.get(record.action_id).state is S.CANCELLED
    assert flow.last_reason(record.action_id) == "last_preflight_blocked"
    assert flow.writes() == []


async def test_missing_rights_block_the_last_preflight(
    disks: Any, opened: None
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    flow.gw.api.async_session_access = AsyncMock(return_value=False)
    await flow.approve(record)
    await flow.idle()
    assert flow.store.get(record.action_id).state is S.CANCELLED
    assert flow.last_reason(record.action_id) == "last_preflight_blocked"
    assert flow.writes() == []


async def test_an_admin_cancel_during_the_last_preflight_wins(
    disks: Any, opened: None
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    real = flow.gw.api.async_session_access

    async def cancel_meanwhile(*args: Any) -> Any:
        result = await flow.engine.async_cancel(
            record.action_id, ADMIN, token_type=SESSION
        )
        assert result.ok
        return await real(*args)

    flow.gw.api.async_session_access = cancel_meanwhile
    await flow.approve(record)
    await flow.idle()
    after = flow.store.get(record.action_id)
    assert after.state is S.CANCELLED
    assert flow.last_reason(record.action_id) == "cancelled_by_admin"
    assert after.execution.intent_written_at is None
    assert flow.writes() == []


async def test_observe_between_approval_and_call_stops_it(
    disks: Any, opened: None
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    real = flow.gw.api.async_session_access

    async def observe_meanwhile(*args: Any) -> Any:
        result = await flow.engine.async_set_mode(
            flow.rid, hm.HealMode.OBSERVE, ADMIN, token_type=SESSION
        )
        assert result.ok
        return await real(*args)

    flow.gw.api.async_session_access = observe_meanwhile
    await flow.approve(record)
    await flow.idle()
    assert flow.store.get(record.action_id).state is S.CANCELLED
    assert flow.last_reason(record.action_id) == "mode_changed"
    assert flow.writes() == []


async def test_a_held_router_gets_no_call(disks: Any, opened: None) -> None:
    flow = await _flow()
    record = await flow.waiting()
    await flow.approve(record)
    flow.w.hold()  # before the background step runs
    await flow.idle()
    assert flow.store.get(record.action_id).state is S.CANCELLED
    assert flow.writes() == []


def _backup_on(_api: Any, _rid: str, _capability: str) -> Any:
    """The option ``config_backup_enabled`` on: the capability is known on
    first use."""
    return SimpleNamespace(state=CapabilityState.UNKNOWN)


async def test_the_backup_comes_before_the_fingerprint(
    disks: Any, opened: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Backup option on: the new version is in the facts of both preflights,
    so it never ends in a false ``binding_changed``."""
    flow = await _flow()
    api = flow.w.api
    made: list[str] = []

    async def backup(_api: Any, router_id: str, **kw: Any) -> Any:
        assert kw["reason"].value == "pre_change"
        assert kw["actor"].module == "self_healing"
        made.append(router_id)
        flow.source.backups.append((BKP, int(flow.w.clock.now), "ok", "valid", True))
        return SimpleNamespace(record=SimpleNamespace(backup_id=BKP), created=True)

    monkeypatch.setattr(type(api), "capability", _backup_on)
    monkeypatch.setattr(type(api), "async_create_backup", backup)
    record = await flow.waiting()
    assert made == [flow.rid]
    assert record.backup_ref.version_id == BKP
    await flow.approve(record)
    await flow.idle()
    assert flow.store.get(record.action_id).state is S.VERIFYING
    assert flow.writes() == [RESTART]


async def test_a_failed_backup_cancels(
    disks: Any, opened: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    flow = await _flow()
    api = flow.w.api
    monkeypatch.setattr(type(api), "capability", _backup_on)
    monkeypatch.setattr(
        type(api), "async_create_backup", AsyncMock(side_effect=TimeoutError)
    )
    source_id = flow.proposed()
    result = await flow.engine.async_request_preflight(
        source_id, ADMIN, token_type=SESSION
    )
    await flow.idle()
    assert flow.store.get(result.action.action_id).state is S.CANCELLED
    assert flow.last_reason(result.action.action_id) == hm.BACKUP_FAILED
    assert flow.writes() == []


# --- AK6: the call's result --------------------------------------------------------------


@pytest.mark.parametrize(
    ("fault", "state", "result", "reason"),
    [
        ("timeout", S.VERIFYING, hm.CallResult.INCONCLUSIVE, "call_inconclusive_"),
        ("disconnect", S.VERIFYING, hm.CallResult.INCONCLUSIVE, "call_inconclusive_"),
        (("status", 6), S.FAILED, hm.CallResult.REJECTED, "call_rejected_"),
    ],
)
async def test_the_call_result_decides_the_next_state(
    disks: Any,
    opened: None,
    monkeypatch: pytest.MonkeyPatch,
    fault: Any,
    state: hm.ActionState,
    result: hm.CallResult,
    reason: str,
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    monkeypatch.setitem(kit.RPC_FAULTS, ("rc", "init"), fault)
    with _no_ssh():
        await flow.approve(record)
        await flow.idle()
    after = flow.store.get(record.action_id)
    # C2-D2: FAILED is no end; with no rollback the engine escalates at once
    assert after.state is (S.ESCALATED if state is S.FAILED else state)
    assert _states(after)[-1 - (state is S.FAILED)] == state.value
    assert after.execution.call_result is result
    assert _call_reason(after).startswith(reason)
    assert len(flow.writes()) <= 1  # never a retry


async def test_a_router_gone_offline_is_not_called(disks: Any, opened: None) -> None:
    flow = await _flow()
    record = await flow.waiting()
    flow.api_present = False  # the entry was unloaded
    await flow.approve(record)
    await flow.idle()
    after = flow.store.get(record.action_id)
    assert after.state in (S.CANCELLED, S.FAILED)
    assert flow.writes() == []


async def test_a_raising_call_is_inconclusive_and_never_retried(
    disks: Any, opened: None
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    calls: list[str] = []

    async def boom(name: str) -> Any:
        calls.append(name)
        raise OSError("gone")

    flow.gw.api.restart_service_typed = boom
    await flow.approve(record)
    await flow.idle()
    after = flow.store.get(record.action_id)
    assert calls == ["dnsmasq"]
    assert after.state is S.VERIFYING
    assert after.execution.call_result is hm.CallResult.INCONCLUSIVE
    assert flow.last_reason(record.action_id) == "call_inconclusive_call_error"


# --- AK8: buttons and switches during the repair -----------------------------------------


async def test_a_button_is_refused_while_the_repair_runs(
    disks: Any, opened: None
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    api = flow.gw.api
    real = api.restart_service_typed
    refused: list[Any] = []

    async def press_meanwhile(name: str) -> Any:
        assert flow.store.get(record.action_id).state is S.EXECUTING
        with pytest.raises(HomeAssistantError) as err:
            await flow.gw.entities["service_dnsmasq_restart"].async_press()
        refused.append(err.value.translation_key)
        return await real(name)

    api.restart_service_typed = press_meanwhile
    with _no_ssh():
        await flow.approve(record)
        await flow.idle()
    assert refused == ["repair_running"]
    assert flow.writes() == [RESTART]  # the engine's call only
    [event] = flow.w.audits()
    assert dict(event.data)["result"] == "refused_busy"


# --- AK9: audit with codes only -------------------------------------------------------------


async def test_the_audit_holds_codes_only(disks: Any, opened: None) -> None:
    flow = await _flow()
    record = await flow.waiting()
    await flow.approve(record)
    await flow.idle()
    done = flow.store.get(record.action_id)
    text = json.dumps(
        [e.to_dict() for e in flow.w.api.events(limit=500)], default=str
    ) + json.dumps(done.to_dict(), default=str)
    for secret in ("192.0.2.1", TITLE, SECRET, "dnsmasq.lan"):
        assert secret not in text
    kinds = {str(e.type) for e in flow.w.api.events(limit=500)}
    assert any("self_healing.service.restart" in k or "approval" in k for k in kinds)
    # the journal's audit facts carry the call result on the step out of
    # EXECUTING only
    facts = [hj._facts(done, entry, True) for entry in done.history]
    assert [f["call_result"] for f in facts][-2:] == [None, "ok"]
    assert set(facts[-1]) <= set(hj.AUDIT_DATA_KEYS)


# --- admin steps -----------------------------------------------------------------------------


async def test_reject_and_escalate_end_a_waiting_record(
    disks: Any, opened: None
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    result = await flow.engine.async_reject(record.action_id, ADMIN, token_type=SESSION)
    assert result.ok
    after = flow.store.get(record.action_id)
    assert after.state is S.REJECTED
    assert after.approval.status is hm.ApprovalStatus.REJECTED
    assert flow.writes() == []
    # a rejected record cannot be approved any more
    again = await flow.approve(record)
    assert not again.ok


async def test_set_mode_refuses_auto_heal(disks: Any, opened: None) -> None:
    flow = await _flow()
    result = await flow.engine.async_set_mode(
        flow.rid, hm.HealMode.AUTO_HEAL, ADMIN, token_type=SESSION
    )
    assert result.code == "mode_not_allowed"
    result = await flow.engine.async_set_mode(
        flow.rid, hm.HealMode.OBSERVE, ADMIN, token_type=SESSION
    )
    assert result.ok
    assert flow.store.settings.router(flow.rid).mode is hm.HealMode.OBSERVE


async def test_release_hold_needs_an_admin(disks: Any, opened: None) -> None:
    flow = await _flow()
    flow.w.hold()
    add_user(flow.engine.hass, USER_ID, admin=False)
    assert not (
        await flow.engine.async_release_hold(flow.rid, PLAIN, token_type=SESSION)
    ).ok
    assert flow.store.loop.hold_on(flow.rid, flow.store.now()) is not None
    result = await flow.engine.async_release_hold(flow.rid, ADMIN, token_type=SESSION)
    assert result.ok and result.code == "hold_released"


# --- the executor itself ---------------------------------------------------------------------


async def test_the_executor_refuses_a_record_not_in_executing(
    disks: Any, opened: None
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    ticket = hexe.ExecutionTicket(
        key=hexe._ENGINE_KEY,
        action_id=record.action_id,
        router_id=flow.rid,
        action=hc.validate("service.restart", {"service": "dnsmasq"}),
        binding_hash=record.approval.binding_hash,
        fingerprint=record.state_fingerprint,
        authorization_id="auth",
    )
    result = await hexe.async_execute(ticket, flow.store, flow.gw.api)
    assert result.refused is hexe.ExecutionRefused.NOT_EXECUTING
    other = dataclasses.replace(
        ticket, action=hc.validate("service.restart", {"service": "odhcpd"})
    )
    result = await hexe.async_execute(other, flow.store, flow.gw.api)
    assert result.refused is hexe.ExecutionRefused.NOT_EXECUTABLE
    assert flow.writes() == []


async def test_the_executor_never_calls_twice_for_one_record(
    disks: Any, opened: None
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    await flow.approve(record)
    await flow.idle()
    done = flow.store.get(record.action_id)
    ticket = hexe.ExecutionTicket(
        key=hexe._ENGINE_KEY,
        action_id=record.action_id,
        router_id=flow.rid,
        action=hc.validate("service.restart", {"service": "dnsmasq"}),
        binding_hash=done.approval.binding_hash,
        fingerprint=done.state_fingerprint,
        authorization_id="auth",
    )
    result = await hexe.async_execute(ticket, flow.store, flow.gw.api)
    assert result.refused is hexe.ExecutionRefused.NOT_EXECUTING
    assert flow.writes() == [RESTART]


# --- E3 / E2 in the preflight ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("action", "params", "run_path", "blocks"),
    [
        ("service.restart", {"service": "dnsmasq"}, "approval", False),
        ("service.restart", {"service": "dnsmasq"}, "auto", True),
        ("router.reboot", None, "approval", True),
    ],
)
def test_e3_an_unknown_saved_config_is_confirmable_on_the_approval_path(
    action: str, params: Any, run_path: str, blocks: bool
) -> None:
    unknown = hpf.unknown("drift_unknown", "test")
    result = hpf.run_preflight(
        pf_facts(service_config_unapplied=unknown, run_path=run_path), action, params
    )
    check = result.check("config_captured")
    assert check.blocks is blocks


@pytest.mark.parametrize(
    ("access", "status", "reason"),
    [
        (False, "fail", "session_access_denied"),
        (True, "pass", None),
    ],
)
def test_e2_the_session_check_decides_the_rights(
    access: bool, status: str, reason: str | None
) -> None:
    result = hpf.run_preflight(
        pf_facts(login_is_root=True, session_access=access),
        "service.restart",
        {"service": "dnsmasq"},
    )
    check = result.check("permissions_present")
    assert check.status.value == status
    if reason is not None:
        assert check.reason == reason


def test_the_session_check_is_not_in_the_fingerprint() -> None:
    a = hpf.run_preflight(
        pf_facts(login_is_root=True, session_access=True),
        "service.restart",
        {"service": "dnsmasq"},
    )
    b = hpf.run_preflight(
        pf_facts(login_is_root=True, session_access=False),
        "service.restart",
        {"service": "dnsmasq"},
    )
    assert a.fingerprint == b.fingerprint


# --- review of C2-D1 --------------------------------------------------------------------------


@pytest.mark.parametrize("change", ["observe", "hold"])
async def test_observe_or_a_hold_during_the_durable_step_stops_the_call(
    disks: Any, opened: None, change: str
) -> None:
    """P1-1: the durable step awaits the disk; an admin who sets Observe or
    a hold meanwhile stops the call (the gate right before it)."""
    flow = await _flow()
    record = await flow.waiting()
    store = flow.store
    real = store.async_apply_durable

    async def meanwhile(*args: Any, **kw: Any) -> Any:
        result = await real(*args, **kw)
        if change == "observe":
            assert (
                await flow.engine.async_set_mode(
                    flow.rid, hm.HealMode.OBSERVE, ADMIN, token_type=SESSION
                )
            ).ok
        else:
            flow.w.hold()
        return result

    store.async_apply_durable = meanwhile
    with _no_ssh():
        await flow.approve(record)
        await flow.idle()
    after = store.get(record.action_id)
    assert flow.writes() == []
    assert after.state is S.ESCALATED  # C2-D2: FAILED, then escalated
    assert after.execution.call_result is hm.CallResult.REJECTED
    assert _call_reason(after) == "call_not_sent_mode_changed"
    # never sent (C2-E, P3-2): its own end reason, no call times
    assert flow.last_reason(record.action_id) == "call_not_sent"
    assert after.execution.call_started_at is None


async def test_a_repeated_approval_tells_nothing_to_a_non_admin(
    disks: Any, opened: None
) -> None:
    """P2-2: the caller is checked before anything about the record."""
    flow = await _flow()
    record = await flow.waiting()
    await flow.approve(record)
    await flow.idle()
    add_user(flow.engine.hass, USER_ID, admin=False)
    for actor in (PLAIN, CoreActor.for_module("self_healing"), None):
        result = await flow.engine.async_approve(
            record.action_id,
            actor,
            binding_hash=record.approval.binding_hash,
            fingerprint=record.state_fingerprint,
            token_type=SESSION,
        )
        assert result == he.FlowResult(ok=False, code="actor_not_admin")
        for call in (flow.engine.async_cancel, flow.engine.async_reject):
            assert (
                await call(record.action_id, actor, token_type=SESSION)
            ).code == "actor_not_admin"
    assert flow.writes() == [RESTART]


async def test_a_store_error_in_the_durable_step_never_leaves_approved(
    disks: Any, opened: None
) -> None:
    """P2-4: a store error that is not an admin's cancel ends the record."""
    flow = await _flow()
    record = await flow.waiting()
    flow.store.async_apply_durable = AsyncMock(side_effect=hs.HealStoreError("x"))
    await flow.approve(record)
    await flow.idle()
    assert flow.store.get(record.action_id).state is S.CANCELLED
    assert flow.last_reason(record.action_id) == "not_durable"
    assert flow.engine.counters["consumed_unused"] == 1
    assert flow.writes() == []


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        ("raises", "write_failed"),  # HA's Store from 2027.1 on, full disk
        ("swallowed", "not_durable"),  # HA's Store up to 2026.12, full disk
        ("read_back", "not_durable"),  # written, the read-back fails
    ],
)
async def test_a_write_that_is_not_on_disk_never_reaches_the_router(
    disks: Any, opened: None, failure: str, reason: str
) -> None:
    """The step out of APPROVED fails on the disk, either way: no router
    call, no lock left, also not after a restart; once the disk works, a
    new approval makes exactly one call."""
    flow = await _flow()
    record = await flow.waiting()
    api = flow.gw.api
    real_restart = api.restart_service_typed
    restarts: list[str] = []

    async def counted(name: str) -> Any:
        restarts.append(name)
        return await real_restart(name)

    api.restart_service_typed = counted
    saves = flow.store._store.async_save
    if failure == "raises":
        flow.store._store.async_save = AsyncMock(side_effect=OSError("disk full"))
    elif failure == "swallowed":
        flow.store._store.async_save = AsyncMock(return_value=None)
    read = hs._read_store_file
    if failure == "read_back":
        hs._read_store_file = Mock(side_effect=OSError("gone"))
    try:
        result = await flow.approve(record)
        assert result.ok and result.code == "approved"
        await flow.idle()
    finally:
        hs._read_store_file = read
        flow.store._store.async_save = saves
    after = flow.store.get(record.action_id)
    assert after.state is S.CANCELLED
    assert flow.last_reason(record.action_id) == reason
    assert "executing" not in _states(after)
    assert after.execution.intent_written_at is None
    assert restarts == [] and flow.writes() == []
    assert flow.engine.counters["router_calls"] == 0
    assert flow.engine.counters["consumed_unused"] == 1
    assert flow.store.counters["durable_failed"] == 1
    assert not flow.store.loop.repair_active(flow.rid)
    assert flow.rid not in flow.store.loop.locks
    # the approval is spent: asking again calls nothing
    again = await flow.approve(record)
    await flow.idle()
    assert not again.ok
    assert restarts == []
    # a restart: the file never said EXECUTING, nothing to recover or lock
    await flow.store.async_flush()
    reloaded = hs.SelfHealingStore(
        flow.engine.hass, clock=flow.w.clock, monotonic=flow.w.clock.mono
    )
    load = await reloaded.async_load()
    assert reloaded.get(record.action_id).state is S.CANCELLED
    assert load.recovered == []
    assert flow.rid not in reloaded.loop.locks
    assert restarts == []
    # the disk works again: a new record, a new approval, exactly one call
    source_id = flow.proposed("inc-2")
    request = await flow.engine.async_request_preflight(
        source_id, ADMIN, token_type=SESSION
    )
    # not at once: one preflight per router and 30 s
    assert (request.ok, request.code) == (False, he.BLOCK_PREFLIGHT_RATE_LIMITED)
    flow.w.api.guard._guard._calls.clear()  # the 30 s passed
    request = await flow.engine.async_request_preflight(
        source_id, ADMIN, token_type=SESSION
    )
    assert request.ok, request.code
    await flow.idle()
    second = flow.store.get(request.action.action_id)
    assert second.action_id != record.action_id
    assert second.state is S.WAITING_APPROVAL, second.history[-1].reason
    with _no_ssh():
        assert (await flow.approve(second)).ok
        await flow.idle()
        await flow.approve(second)
        await flow.idle()
    assert flow.store.get(second.action_id).state is S.VERIFYING
    assert restarts == ["dnsmasq"] and flow.writes() == [RESTART]
    assert flow.engine.counters["router_calls"] == 1


async def test_a_gate_that_fails_never_lets_the_call_through(
    disks: Any, opened: None
) -> None:
    flow = await _flow()
    record = await flow.waiting()

    def broken(*_args: Any) -> str | None:
        raise RuntimeError

    flow.engine._call_gate = broken
    await flow.approve(record)
    await flow.idle()
    assert flow.writes() == []
    assert _call_reason(flow.store.get(record.action_id)) == "call_not_sent_gate_failed"
