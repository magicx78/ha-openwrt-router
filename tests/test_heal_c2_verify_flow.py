"""Self-Healing C2-D2: verification after the call, the end with its
outcome, and the opened write path (plan 2026-12-06 C2, section C2-D2).

AK5 (HA restart in every phase, twice in VERIFYING, with the real store),
AK7 (end and ``apply_outcome`` in one durable write), the router offline
during the verification, "unknown is never success", and the hard
conditions of opening the write path:

(a) after the update every router stays in Observe (E1);
(b) only a router an admin set to Approval, one approval per execution,
    never Auto-Heal for a write (E4);
(c) dnsmasq only (E4);
(d) the confirmation "the saved configuration is the running one" (E3);
(e) the only way to an approval: the admin routes of C2-E (E5);
(f) exactly one call, never SSH, never a retry; maintenance, an open
    breaker, another repair and a security finding of ``warning`` block.

Nothing here talks to a real router: the router is ``full_router_kit``.
"""

from __future__ import annotations

import ast
import asyncio
import dataclasses
from pathlib import Path
from typing import Any

import full_router_kit as kit
import pytest
from test_heal_c2_executor import (
    ADMIN,
    RESTART,
    SESSION,
    Flow,
    Source,
    _call_reason,
)
from test_heal_guard_buttons_v1530 import _no_ssh
from test_heal_policy_v1530 import M, P, allow, dinput
from test_heal_policy_v1530 import gate as policy_gate
from test_heal_store_v1530 import advance, disks
from test_heal_verify_v1530 import GREEN_AFTER, GREEN_BEFORE, _wrap, u

from custom_components.openwrt_router import config_views as cv
from custom_components.openwrt_router import heal_catalog as hc
from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_executor as hexe
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_policy as hp
from custom_components.openwrt_router import heal_preflight as hpf
from custom_components.openwrt_router import heal_store as hs
from custom_components.openwrt_router import heal_verify as hv
from custom_components.openwrt_router import heal_views as hviews

__all__ = ["disks"]  # fixture used here

S = hm.ActionState


@pytest.fixture(autouse=True)
def released(monkeypatch: pytest.MonkeyPatch) -> None:
    """The delivery latch on for these flows (its default stays off, see
    ``test_heal_c2_release_gate.py``)."""
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", True)


PKG = Path(__file__).resolve().parents[1] / "custom_components" / "openwrt_router"


class VSource(Source):
    """Source of the approval path plus the verification snapshots.

    ``next``: the facts of the next snapshot (the before-snapshot is taken
    with GREEN_BEFORE); ``none``: no snapshot at all; ``fail``: raises.
    """

    def __init__(self, flow: Flow) -> None:
        super().__init__(flow)
        self.next: dict[str, Any] = dict(GREEN_BEFORE)
        self.none = False
        self.fail = False
        self.taken: list[float] = []
        self.first: float | None = None

    def verify_snapshot(
        self, engine: Any, record: Any, *, safe_now: float, wall_now: float
    ) -> hv.VerifySnapshot | None:
        self.taken.append(safe_now)
        if self.fail:
            raise RuntimeError("source down")
        if self.none:
            return None
        if self.first is None:
            self.first = safe_now
        values = dict(self.next)
        if "uptime_s" in values and not isinstance(values["uptime_s"], hpf.Fact):
            # the router kept running: its uptime moved with the clock
            values["uptime_s"] = 5000 + int(safe_now - self.first)
        return hv.VerifySnapshot(
            router_id=record.router_id,
            incident_id=record.incident_id,
            taken_at=safe_now,
            wall_at=wall_now,
            **{n: _wrap(v) for n, v in values.items()},
        )


async def _vflow(mode: hm.HealMode = hm.HealMode.APPROVAL) -> tuple[Flow, VSource]:
    flow = Flow()
    source = VSource(flow)
    flow.source = source
    await flow.start(mode=mode)
    return flow, source


async def _verifying(flow: Flow) -> hm.RemediationAction:
    """Approve and execute once: the record is in VERIFYING."""
    record = await flow.waiting()
    with _no_ssh():
        result = await flow.approve(record)
        assert result.ok, result.code
        await flow.idle()
    after = flow.store.get(record.action_id)
    assert after.state is S.VERIFYING, after.history[-1].reason
    return after


async def judge(flow: Flow) -> None:
    """One tick's verification (the engine's own entry)."""
    flow.engine._verify_due()
    await flow.idle()


def later(flow: Flow, seconds: float) -> None:
    advance(flow.store, flow.w.clock, seconds)


async def _judge_until_end(flow: Flow, action_id: str, limit: float = 5400) -> Any:
    """Tick every 300 s until the record ends (fails, never loops); the
    judgements the engine planned around the end of the window run at their
    safety-clock time, as its timers would."""
    spent = 0.0
    while spent <= limit:
        await judge(flow)
        record = flow.store.get(action_id)
        if record.state not in (S.VERIFYING, S.FAILED):
            return record
        step = 300.0
        for at in list(flow.engine._verify_wakes.get(action_id, [])):
            wait = at - flow.store.now()
            if 0 <= wait < step:
                later(flow, wait)
                step -= wait
                spent += wait
                flow.engine._verify_wake(action_id)
                await flow.idle()
                record = flow.store.get(action_id)
                if record.state not in (S.VERIFYING, S.FAILED):
                    return record
        later(flow, step)
        spent += step
    raise AssertionError("no end")


async def _reloaded(flow: Flow) -> hs.SelfHealingStore:
    """The store as the disk holds it (a new HA start)."""
    store = hs.SelfHealingStore(
        flow.engine.hass, clock=flow.w.clock, monotonic=flow.w.clock.mono
    )
    await store.async_load()
    return store


async def _restarted(flow: Flow) -> he.HealEngine:
    """HA restarts: the engine stops, a new one loads the store from disk."""
    await flow.engine.async_stop()
    store = await _reloaded(flow)
    engine = he.HealEngine(
        flow.engine.hass, clock=flow.w.clock, monotonic=flow.w.clock.mono, store=store
    )
    engine.loaded = True
    engine._api = flow.w.api
    engine.execution_source = flow.source
    engine.router_api = flow.engine.router_api
    flow.w.engine = engine
    return engine


def _held(flow: Flow) -> hm.RouterHold | None:
    return flow.store.loop.hold_on(flow.rid, flow.store.now())


# --- the verification and the end (AK7) ------------------------------------------------


async def test_a_good_verification_resolves_with_credit_and_its_outcome(
    disks: Any,
) -> None:
    flow, source = await _vflow()
    record = await _verifying(flow)
    v = record.verify
    assert v.before is not None and v.before["form"] == hv.STORABLE_FORM
    assert v.started_at is not None and v.final is False
    # too early: nothing ends before the settle time
    await judge(flow)
    assert flow.store.get(record.action_id).state is S.VERIFYING
    later(flow, 700)
    source.next = dict(GREEN_AFTER)
    await judge(flow)
    done = flow.store.get(record.action_id)
    assert done.state is S.RESOLVED
    assert done.history[-1].reason == "verified_repaired_by_action"
    assert done.verify.final and done.verify.credited_to_action
    assert done.verify.verdict == "repaired_by_action"
    assert done.verification.result is hm.VerificationResult.RESOLVED
    assert done.verify.outcome_at is not None
    assert _held(flow) is None
    # AK7: the disk holds the end WITH its outcome (one durable write)
    disk = (await _reloaded(flow)).get(record.action_id)
    assert disk.state is S.RESOLVED
    assert disk.verify.outcome_at == done.verify.outcome_at
    assert flow.writes() == [RESTART]


async def test_the_tick_judges_and_mode_observe_does_not_stop_the_verification(
    disks: Any,
) -> None:
    flow, source = await _vflow()
    record = await _verifying(flow)
    flow.set_mode(hm.HealMode.OBSERVE)  # an admin switched back meanwhile
    later(flow, 700)
    source.next = dict(GREEN_AFTER)
    runs = flow.engine.counters["verify_runs"]
    flow.engine.tick()
    await flow.idle()
    assert flow.engine.counters["verify_runs"] == runs + 1
    assert flow.store.get(record.action_id).state is S.RESOLVED
    assert flow.writes() == [RESTART]


async def test_the_end_is_written_again_when_the_durable_write_fails(
    disks: Any,
) -> None:
    flow, source = await _vflow()
    record = await _verifying(flow)
    later(flow, 700)
    source.next = dict(GREEN_AFTER)
    real = flow.store.async_apply_durable_end
    refused: list[str] = []

    async def once(*args: Any, **kw: Any) -> Any:
        if not refused:
            refused.append(args[0])
            return hs.DurableResult(False, flow.store.get(args[0]), "write_failed")
        return await real(*args, **kw)

    flow.store.async_apply_durable_end = once
    await judge(flow)
    assert flow.store.get(record.action_id).state is S.VERIFYING  # never half
    assert flow.engine.counters["verify_end_failed"] == 1
    await judge(flow)
    assert flow.store.get(record.action_id).state is S.RESOLVED
    assert flow.writes() == [RESTART]


# --- unknown is never a success; router offline (AK6) ----------------------------------


async def test_a_router_offline_during_the_verification_is_never_a_success(
    disks: Any,
) -> None:
    flow, source = await _vflow()
    record = await _verifying(flow)
    source.next = {n: u("poll_failed") for n in hv.SNAPSHOT_FACTS}
    done = await _judge_until_end(flow, record.action_id)
    assert done.state in (S.MANUAL_RECOVERY_REQUIRED, S.ESCALATED)
    assert done.verify.credited_to_action is False
    assert _held(flow) is not None  # the router waits for a person
    assert flow.writes() == [RESTART]  # never a retry


@pytest.mark.parametrize("how", ["no_snapshot", "source_fails"])
async def test_no_measurement_after_the_call_needs_a_person(
    disks: Any, how: str
) -> None:
    flow, source = await _vflow()
    record = await _verifying(flow)
    if how == "no_snapshot":
        source.none = True
    else:
        source.fail = True
    done = await _judge_until_end(flow, record.action_id)
    assert done.state is S.MANUAL_RECOVERY_REQUIRED
    assert done.history[-1].reason == "verified_cannot_tell"
    assert done.verify.credited_to_action is False
    assert _held(flow).reason is hm.HoldReason.OUTCOME_UNKNOWN
    assert flow.writes() == [RESTART]


async def test_no_measurement_before_the_call_is_never_credited(disks: Any) -> None:
    flow, source = await _vflow()
    source.none = True  # the before-snapshot is missing
    record = await _verifying(flow)
    assert record.verify.before is None
    source.none = False
    source.next = dict(GREEN_AFTER)
    done = await _judge_until_end(flow, record.action_id)
    assert done.state is S.MANUAL_RECOVERY_REQUIRED
    assert done.verify.credited_to_action is False


async def test_an_inconclusive_call_is_never_credited(
    disks: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    flow, source = await _vflow()
    monkeypatch.setitem(kit.RPC_FAULTS, ("rc", "init"), "timeout")
    record = await _verifying(flow)
    assert record.execution.call_result is hm.CallResult.INCONCLUSIVE
    later(flow, 700)
    source.next = dict(GREEN_AFTER)  # it looks good, but the call is unclear
    done = await _judge_until_end(flow, record.action_id)
    assert done.state is S.MANUAL_RECOVERY_REQUIRED
    assert done.history[-1].reason == "verified_repaired_execution_unconfirmed"
    assert done.verify.credited_to_action is False
    assert _held(flow) is not None
    assert len(flow.writes()) <= 1


async def test_a_new_fault_escalates_and_holds_the_router(disks: Any) -> None:
    flow, source = await _vflow()
    record = await _verifying(flow)
    later(flow, 700)
    source.next = {**GREEN_AFTER, "clients": 0}
    done = await _judge_until_end(flow, record.action_id)
    assert done.state is S.ESCALATED
    assert done.verify.escalate is True
    assert _held(flow).reason is hm.HoldReason.OUTCOME_ESCALATED
    assert flow.writes() == [RESTART]


async def test_a_repair_that_did_not_help_fails_then_escalates_with_its_outcome(
    disks: Any,
) -> None:
    flow, source = await _vflow()
    record = await _verifying(flow)
    later(flow, 700)
    source.next = {
        **GREEN_AFTER,
        "incident_status": "active",
        "incident_resolve_reason": "open",
        "incident_resolved_age_s": u("incident_not_resolved"),
    }
    done = await _judge_until_end(flow, record.action_id)
    assert done.state is S.ESCALATED
    states = [h.to_state for h in done.history]
    assert states[-2:] == [S.FAILED, S.ESCALATED]
    assert done.history[-2].reason.startswith("verified_")
    assert done.verify.outcome_at is not None  # the outcome with the end
    assert (await _reloaded(flow)).get(record.action_id).verify.outcome_at
    assert flow.writes() == [RESTART]


async def test_a_refused_call_ends_escalated_with_its_outcome_and_no_hold(
    disks: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    flow, _source = await _vflow()
    monkeypatch.setitem(kit.RPC_FAULTS, ("rc", "init"), ("status", 6))
    record = await flow.waiting()
    await flow.approve(record)
    await flow.idle()
    done = flow.store.get(record.action_id)
    assert done.state is S.ESCALATED
    assert _call_reason(done).startswith("call_rejected_")
    assert done.history[-1].reason == "failed_no_rollback"
    assert done.verify.outcome_at is not None
    assert _held(flow) is None  # a clean refusal changed nothing
    assert len(flow.writes()) == 1


async def test_a_verification_that_keeps_failing_ends_overdue(
    disks: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    flow, _source = await _vflow()
    record = await _verifying(flow)

    def broken(**_kw: Any) -> Any:
        raise hv.VerifyError("broken")

    monkeypatch.setattr(hv, "verify", broken)
    await judge(flow)
    assert flow.store.get(record.action_id).state is S.VERIFYING
    later(flow, he.VERIFY_OVERDUE_S + 1)
    await judge(flow)
    done = flow.store.get(record.action_id)
    assert done.state is S.MANUAL_RECOVERY_REQUIRED
    assert done.history[-1].reason == "verify_overdue"
    assert _held(flow) is not None


# --- AK5: HA restart in every phase ----------------------------------------------------


async def test_a_restart_before_the_durable_step_cancels_without_a_call(
    disks: Any,
) -> None:
    flow, _source = await _vflow()
    record = await flow.waiting()
    flow.engine._spawn = lambda *_a: _a[1].close()  # the step never runs
    result = await flow.approve(record)
    assert result.ok
    assert flow.store.get(record.action_id).state is S.APPROVED
    await flow.store.async_flush() if hasattr(flow.store, "async_flush") else None
    engine = await _restarted(flow)
    after = engine.store.get(record.action_id)
    assert after.state is S.CANCELLED
    assert after.approval.status is hm.ApprovalStatus.INVALIDATED
    engine._verify_due()
    await engine.async_flow_idle()
    assert flow.writes() == []


async def test_two_restarts_in_verifying_never_credit_and_never_call_again(
    disks: Any,
) -> None:
    flow, source = await _vflow()
    record = await _verifying(flow)
    engine = await _restarted(flow)
    once = engine.store.get(record.action_id)
    assert once.state is S.VERIFYING and once.flags.interrupted
    engine._verify_due()
    await engine.async_flow_idle()
    engine = await _restarted(flow)  # the second restart adds nothing
    twice = engine.store.get(record.action_id)
    assert twice.state is S.VERIFYING and twice.flags.interrupted
    later(flow, 700)
    source.next = dict(GREEN_AFTER)  # the measurement looks good
    done = await _judge_until_end(flow, record.action_id)
    assert done.state is S.MANUAL_RECOVERY_REQUIRED  # never resolved
    assert done.verify.credited_to_action is False
    assert _held(flow).reason is hm.HoldReason.OUTCOME_UNKNOWN
    # the breaker of the key is open after the interruption
    view = engine.escalation()
    assert view is not None
    assert view.router_phase(flow.rid) is not hm.BreakerState.CLOSED
    assert str(view.router_phase(flow.rid)) != "closed"
    assert flow.writes() == [RESTART]


async def test_a_restart_during_the_call_needs_a_person(disks: Any) -> None:
    flow, source = await _vflow()
    record = await flow.waiting()
    api = flow.gw.api
    started = asyncio.Event()

    async def hang(name: str) -> Any:
        flow.gw.calls.append(RESTART)  # it was sent
        started.set()
        await asyncio.sleep(3600)

    api.restart_service_typed = hang
    await flow.approve(record)
    await asyncio.wait_for(started.wait(), 10)
    engine = await _restarted(flow)
    after = engine.store.get(record.action_id)
    assert after.state is S.VERIFYING and after.flags.interrupted
    assert after.execution.call_result is None
    source.next = dict(GREEN_AFTER)
    done = await _judge_until_end(flow, record.action_id)
    assert done.state is S.MANUAL_RECOVERY_REQUIRED
    assert done.verify.credited_to_action is False
    assert flow.writes() == [RESTART]


async def test_the_engine_start_judges_what_a_restart_left(
    disks: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    flow, _source = await _vflow()
    record = await _verifying(flow)
    engine = await _restarted(flow)
    seen: list[str] = []
    monkeypatch.setattr(engine, "_verify_due", lambda: seen.append("due"))
    monkeypatch.setattr(engine, "async_bind_core", _noop)
    await engine.async_start()
    assert seen == ["due"]
    assert engine.store.get(record.action_id).state is S.VERIFYING
    await engine.async_stop()


async def _noop() -> None:
    return None


# --- (a) after the update every router stays in Observe (E1) ----------------------------


async def test_a_after_the_update_every_router_stays_in_observe(disks: Any) -> None:
    assert hm.HealSettings().router("rtr_" + "0" * 32).mode is hm.HealMode.OBSERVE
    flow, _source = await _vflow(mode=hm.HealMode.OBSERVE)
    # a store without router settings, as 1.59.1 left it: Observe
    flow.store.set_settings(dataclasses.replace(flow.store.settings, routers={}))
    assert flow.engine.effective_mode(flow.rid) is hm.HealMode.OBSERVE
    source_id = flow.proposed()
    with _no_ssh():
        result = await flow.engine.async_request_preflight(
            source_id, ADMIN, token_type=SESSION
        )
        flow.engine.tick()
        await flow.idle()
    assert result.code == "mode_not_approval"
    assert [a.state for a in flow.store.actions.values()] == [S.PROPOSED]
    assert flow.writes() == []
    # the plan of an Observe router names the mode, not a closed path
    plan = flow.engine.plan_for(flow.store.get(source_id))
    assert he.BLOCK_MODE_OBSERVE in plan.blockers
    assert he.BLOCK_NO_WRITE_PATH not in plan.blockers


# --- (b) only an admin's Approval mode, one approval per execution (E4) ----------------


async def test_b_auto_heal_never_runs_a_write(disks: Any) -> None:
    flow, _source = await _vflow(mode=hm.HealMode.AUTO_HEAL)  # a hand-edited file
    source_id = flow.proposed()
    result = await flow.engine.async_request_preflight(
        source_id, ADMIN, token_type=SESSION
    )
    assert result.code == "mode_not_approval"
    assert (
        await flow.engine.async_set_mode(
            flow.rid, hm.HealMode.AUTO_HEAL, ADMIN, token_type=SESSION
        )
    ).code == "mode_not_allowed"
    flow.engine.tick()
    await flow.idle()
    assert flow.writes() == []
    # the policy: Risk 2 never runs by itself, even with a crafted entry
    crafted = dataclasses.replace(allow("diag.refresh"), action_type="service.restart")
    v = policy_gate(dinput(), mode=M.AUTO_HEAL, allowlist=(crafted,))
    assert v.permission is P.NEEDS_APPROVAL and not v.executable_now
    refused = hp.validate_allowlist(
        [{"action_type": "service.restart", "params": {"service": "dnsmasq"}}]
    )
    assert not refused.ok


async def test_b_only_the_approval_path_reaches_the_executor() -> None:
    """Static: the executor runs only in ``_async_execute``, and that only
    from ``async_approve`` or, for an automatic record approved by standing
    consent (docs section 19, both latches), at the end of its preflight."""
    tree = ast.parse((PKG / "heal_engine.py").read_text())
    callers: dict[str, set[str]] = {}
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        for node in ast.walk(fn):
            if isinstance(node, ast.Attribute) and node.attr in (
                "async_execute",
                "_async_execute",
            ):
                callers.setdefault(node.attr, set()).add(fn.name)
    assert callers == {
        "async_execute": {"_async_execute"},
        "_async_execute": {"async_approve", "_async_first_preflight"},
    }


async def test_b_every_execution_needs_its_own_approval(disks: Any) -> None:
    flow, source = await _vflow()
    first = await _verifying(flow)
    later(flow, 700)
    source.next = dict(GREEN_AFTER)
    await _judge_until_end(flow, first.action_id)
    # the same approval again: the record is done, no second call
    again = await flow.approve(first)
    await flow.idle()
    assert not again.ok or again.code == "already_approved"
    assert flow.writes() == [RESTART]


# --- (c) dnsmasq only (E4) -------------------------------------------------------------


async def test_c_only_dnsmasq_is_executable(disks: Any) -> None:
    assert (
        frozenset({"observe.evaluate", "service.restart"}) == hc.EXECUTABLE_IN_RELEASE
    )
    assert frozenset({"dnsmasq"}) == hexe.EXECUTABLE_SERVICES
    for action in ("router.reboot", "wifi.radio_restart", "config.restore"):
        assert hexe.write_path_open(action) is False
    flow, source = await _vflow()
    source.candidate_action = hc.validate("service.restart", {"service": "odhcpd"})
    source_id = flow.proposed()
    result = await flow.engine.async_request_preflight(
        source_id, ADMIN, token_type=SESSION
    )
    assert result.code == he.BLOCK_NOT_EXECUTABLE
    assert flow.writes() == []


# --- (d) the confirmation of the saved configuration (E3) ------------------------------


async def test_d_the_approval_needs_the_config_confirmation(disks: Any) -> None:
    flow, _source = await _vflow()
    record = await flow.waiting()
    for ack in (False, None, "yes", 1):
        result = await flow.engine.async_approve(
            record.action_id,
            ADMIN,
            binding_hash=record.approval.binding_hash,
            fingerprint=record.state_fingerprint,
            token_type=SESSION,
            config_acknowledged=ack,
        )
        assert result.code == "config_not_acknowledged"
    await flow.idle()
    assert flow.store.get(record.action_id).state is S.WAITING_APPROVAL
    assert flow.writes() == []
    await flow.approve(record)
    await flow.idle()
    done = flow.store.get(record.action_id)
    [step] = [h for h in done.history if h.to_state is S.APPROVED]
    assert step.reason == "approved_config_acknowledged"
    assert flow.writes() == [RESTART]


# --- (e) the only way to an approval: the admin routes (C2-E) --------------------------

_ENTRY_POINTS = (
    "async_request_preflight",
    "async_approve",
    "async_reject",
    "async_cancel",
    "async_escalate",
    "async_set_mode",
    "async_set_automation",
    "async_release_hold",
)


# The Configuration Manager's own approval chain (core API -> manager), which
# never reaches a Self-Healing record. The Internet pause approves only the
# SSH key request it created one line earlier.
_CORE_APPROVALS = {
    ("config_views.py", "ctx.api"),
    ("config_api.py", "self._m"),
    ("pause_install.py", "api"),
}


def test_e_only_the_admin_routes_reach_its_entry_points() -> None:
    """Since C2-E the writing routes of ``heal_views`` call the engine's
    entry points (admins with a login session only; E5); no service, entity
    or other module does. The Configuration Manager's own approve and
    reject act on the core API (``ctx.api``) and only on its own actions
    (``PANEL_ACTIONS``), never on a Self-Healing approval."""
    found: list[str] = []
    for path in sorted(PKG.glob("*.py")):
        if path.name in ("heal_engine.py", "heal_views.py"):
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Attribute) and node.attr in _ENTRY_POINTS:
                owner = ast.unparse(node.value)
                if (path.name, owner) in _CORE_APPROVALS:
                    continue
                found.append(f"{path.name}:{node.lineno}:{owner}.{node.attr}")
            if isinstance(node, ast.Constant) and node.value in _ENTRY_POINTS:
                found.append(f"{path.name}:{node.lineno}:{node.value}")
    assert found == []
    assert not any(str(a).startswith("self_healing") for a in cv.PANEL_ACTIONS)
    # in heal_views only the ``act`` of a writing route calls one
    tree = ast.parse((PKG / "heal_views.py").read_text())
    for cls in ast.walk(tree):
        if not isinstance(cls, ast.ClassDef):
            continue
        for fn in cls.body:
            if not isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            names = {
                n.attr if isinstance(n, ast.Attribute) else n.value
                for n in ast.walk(fn)
                if isinstance(n, ast.Attribute | ast.Constant)
            }
            if names & set(_ENTRY_POINTS):
                assert fn.name == "act", f"{cls.name}.{fn.name}"
            if fn.name == "act" and cls.name != "_WriteView":  # abstract there
                assert cls.name.startswith("Self") or cls.name == "_EndView"


def test_e_self_healing_registers_no_service_and_writes_through_admin_routes() -> None:
    """No service; the only POST routes are the writing routes of C2-E (all
    of ``_WriteView``: admins with a login session), no PUT/PATCH/DELETE."""
    for path in sorted(PKG.glob("heal_*.py")):
        text = path.read_text()
        assert "services.async_register" not in text, path.name
    posts = {v.url for v in hviews.SELF_HEALING_VIEWS if hasattr(v, "post")}
    assert posts == set(hviews.WRITE_ROUTES)
    for view in hviews.SELF_HEALING_VIEWS:
        for method in ("put", "patch", "delete"):
            assert not hasattr(view, method), (view.__name__, method)
        if hasattr(view, "post"):
            assert issubclass(view, hviews._WriteView), view.__name__


# --- (f) one call; maintenance, breaker, another repair, security veto ------------------


@pytest.mark.parametrize(
    ("over", "check"),
    [
        ({"ni_maintenance": True}, "maintenance_window_ok"),
        ({"component_windows": ("service:dnsmasq",)}, "maintenance_window_ok"),
        (
            {"loop_blocks": ("service.restart|service:dnsmasq|breaker_open",)},
            "no_concurrent_repair",
        ),
        ({"lock_holder": "engine"}, "no_concurrent_repair"),
        ({"router_repairs": 1}, "no_concurrent_repair"),
        ({"security_findings": 1}, "no_critical_state"),
    ],
)
async def test_f_a_blocking_fact_stops_the_path_before_any_call(
    disks: Any, over: dict[str, Any], check: str
) -> None:
    flow, source = await _vflow()
    source.over = over
    source_id = flow.proposed()
    result = await flow.engine.async_request_preflight(
        source_id, ADMIN, token_type=SESSION
    )
    await flow.idle()
    if result.ok:
        record = flow.store.get(result.action.action_id)
        assert record.state is S.CANCELLED
        assert record.approval.status is not hm.ApprovalStatus.PENDING
    pf = hpf.run_preflight(
        source.preflight_facts(flow.engine, flow.store.get(source_id)),
        "service.restart",
        {"service": "dnsmasq"},
    )
    assert check in pf.blocking
    assert flow.writes() == []


async def test_f_maintenance_after_the_approval_stops_the_call(disks: Any) -> None:
    flow, source = await _vflow()
    record = await flow.waiting()
    source.over = {"ni_maintenance": True}
    await flow.approve(record)
    await flow.idle()
    after = flow.store.get(record.action_id)
    assert after.state is S.CANCELLED
    assert after.history[-1].reason in ("binding_changed", "last_preflight_blocked")
    assert flow.writes() == []


async def test_f_a_second_repair_waits_while_one_verifies(disks: Any) -> None:
    """While a repair verifies, the store hands back the open record for
    the same router and component: no second record, no second call."""
    flow, _source = await _vflow()
    record = await _verifying(flow)
    second = hm.RemediationAction.new(
        router_id=flow.rid,
        action_type=he.OBSERVE_ACTION,
        ts=flow.engine.clock(),
        actor=hm.Actor.ENGINE,
        reason="incident_opened",
        params={"incident": "inc-2"},
        incident_id="inc-2",
        incident_type="system_service_restart",
    )
    added = flow.store.add(second)
    assert added.created is False
    assert added.action.action_id == record.action_id
    assert flow.store.get(record.action_id).state is S.VERIFYING
    assert flow.writes() == [RESTART]


async def test_restarts_cannot_keep_a_record_verifying_forever(disks: Any) -> None:
    """Review C2-D2 P3-3: without a stored start the window lives in memory;
    the wall time since the written intent still bounds it."""
    flow, _source = await _vflow()
    record = await flow.waiting()
    api = flow.gw.api
    started = asyncio.Event()

    async def hang(name: str) -> Any:
        flow.gw.calls.append(RESTART)
        started.set()
        await asyncio.sleep(3600)

    api.restart_service_typed = hang
    await flow.approve(record)
    await asyncio.wait_for(started.wait(), 10)
    await _restarted(flow)
    later(flow, he.VERIFY_OVERDUE_S + 60)
    await _restarted(flow)  # a fresh memory: the window would start again
    await judge(flow)
    done = flow.store.get(record.action_id)
    assert done.state is S.MANUAL_RECOVERY_REQUIRED
    assert done.history[-1].reason == "verify_overdue"
    assert done.verify.credited_to_action is False
    assert flow.writes() == [RESTART]
