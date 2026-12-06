"""Self-Healing package I: escalation, breaker, cooldown, fleet pause
(heal_escalation.py) and its Observe-only wiring.

Hard rules of the package, each pinned below:

* only an outcome with ``counts_as_failure`` counts: a read-only action, a
  proposal, a rejection, a cancellation, an open record never count; a
  credited success is RESOLVED + write + call OK + verification resolved;
* a breaker opens by a counted failure and closes only by an admin; no
  clock (backwards or forwards) opens or closes it; half-open is the
  probation after an acknowledgement;
* the fleet pause and the cooldown end on the safety clock only;
* the view is derived from stored records and loop state (restart safe,
  no store change) and never laxer than the stored state;
* nothing is written: the engine shows "would be blocked" in a plan, the
  overview shows the escalation block to admins only.

Closed sets are pinned by literal lists; the random test has its own
reference model written from the docs (§10.2, §10.4), not from the module.
"""

from __future__ import annotations

import ast
import dataclasses
import json
import pathlib
import random
from typing import Any

import pytest
from test_heal_engine_v1530 import World, world
from test_heal_store_v1530 import disks
from test_heal_x_engine_v1530 import quiet_security

from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_escalation as he_
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_policy as hp
from custom_components.openwrt_router import heal_views as hv

S = hm.ActionState
EV = hp.OutcomeEvent
P = he_.BreakerPhase
K = he_.EscalationKind
E, A, R = hm.Actor.ENGINE, hm.Actor.ADMIN, hm.Actor.RECOVERY
R1 = "rtr_" + "1" * 32
R2 = "rtr_" + "2" * 32
T0 = 1_790_000_000.0  # a safety-clock time
DNSMASQ = {"service": "dnsmasq"}
ODHCPD = {"service": "odhcpd"}
LIMITS = hm.LoopLimits()
MODULE = pathlib.Path(he_.__file__)

__all__ = ["disks", "quiet_security", "world"]


# ---------------------------------------------------------------------------
# Record builders (the model's own transitions; nothing hand-made)
# ---------------------------------------------------------------------------


def _executing(
    router: str = R1,
    action: str = "service.restart",
    params: dict[str, Any] | None = None,
    *,
    manual: bool = False,
    playbook: str | None = None,
) -> hm.RemediationAction:
    if params is None:
        params = DNSMASQ if action == "service.restart" else {}
    a = hm.RemediationAction.new(
        router_id=router, action_type=action, ts=T0, params=params
    )
    a = hm.transition(a, S.ANALYZED, actor=E, ts=T0, reason="s")
    a = hm.transition(
        a, S.PROPOSED, actor=E, ts=T0, reason="s", changes={"playbook_id": playbook}
    )
    a = hm.transition(a, S.PREFLIGHT, actor=E, ts=T0, reason="s")
    if manual:
        a = hm.transition(a, S.WAITING_APPROVAL, actor=E, ts=T0, reason="s")
        a = hm.transition(a, S.APPROVED, actor=A, ts=T0, reason="s")
    else:
        a = hm.transition(a, S.APPROVED, actor=E, ts=T0, reason="s")
    return hm.transition(a, S.EXECUTING, actor=E, ts=T0, reason="s")


ENDS = (
    "credited",
    "resolved_unconfirmed",
    "manual_recovery_required",
    "escalated",
    "failed_escalated",
    "rejected",
    "rolled_back",
    "interrupted_resolved",
)


def ended(end: str, **kw: Any) -> hm.RemediationAction:
    """A record that reached EXECUTING and ended as ``end``."""
    a = _executing(**kw)
    if end in ("rejected", "not_sent"):
        # a sent call the router refused carries its call times; one that
        # was never sent has none (C2-E, P3-2)
        ex = dataclasses.replace(a.execution, call_result=hm.CallResult.REJECTED)
        if end == "rejected":
            ex = dataclasses.replace(ex, call_started_at=T0, call_finished_at=T0)
        a = hm.transition(
            a, S.FAILED, actor=E, ts=T0, reason="s", changes={"execution": ex}
        )
        return hm.transition(a, S.ESCALATED, actor=E, ts=T0, reason="s")
    if end == "interrupted_resolved":
        a = hm.apply_restart_recovery(a, ts=T0)
        return hm.transition(a, S.RESOLVED, actor=E, ts=T0, reason="s")
    ex = dataclasses.replace(a.execution, call_result=hm.CallResult.OK)
    a = hm.transition(
        a, S.VERIFYING, actor=E, ts=T0, reason="s", changes={"execution": ex}
    )
    if end == "credited":
        ver = hm.Verification(result=hm.VerificationResult.RESOLVED)
        return hm.transition(
            a, S.RESOLVED, actor=E, ts=T0, reason="s", changes={"verification": ver}
        )
    if end == "resolved_unconfirmed":
        return hm.transition(a, S.RESOLVED, actor=E, ts=T0, reason="s")
    if end in ("manual_recovery_required", "escalated"):
        return hm.transition(a, S(end), actor=E, ts=T0, reason="s")
    a = hm.transition(a, S.FAILED, actor=E, ts=T0, reason="s")
    if end == "failed_escalated":
        return hm.transition(a, S.ESCALATED, actor=E, ts=T0, reason="s")
    assert end == "rolled_back"
    for to in (S.ROLLBACK_PENDING, S.ROLLING_BACK, S.ROLLED_BACK):
        a = hm.transition(a, to, actor=E, ts=T0, reason="s")
    return a


def edited(a: hm.RemediationAction, **parts: Any) -> hm.RemediationAction:
    """A stored record with some parts changed (as a file could hold it)."""
    data = a.to_dict()
    data.update(parts)
    return hm.RemediationAction.from_dict(data)


def key_of(a: hm.RemediationAction) -> hm.LoopKey:
    [key] = a.loop_keys
    return key


def view(
    actions: list[hm.RemediationAction],
    loop: hm.LoopState | None = None,
    *,
    ended_at: dict[str, float] | None = None,
    safe: float = T0 + 100,
    limits: hm.LoopLimits = LIMITS,
) -> he_.EscalationView:
    loop = loop if loop is not None else hm.LoopState()
    for a in actions:
        if a.is_terminal and ended_at is not None and a.action_id in ended_at:
            loop.terminal_at[a.action_id] = ended_at[a.action_id]
        elif a.is_terminal:
            loop.terminal_at.setdefault(a.action_id, T0)
    return he_.build_view(actions, loop, limits, safe_now=safe)


# ---------------------------------------------------------------------------
# Module shape
# ---------------------------------------------------------------------------


def test_the_module_imports_nothing_from_home_assistant_or_a_clock() -> None:
    tree = ast.parse(MODULE.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            names = (
                [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else [n.name for n in node.names]
            )
            for mod in names:
                assert not mod.startswith(("homeassistant", "aiohttp", "asyncssh")), mod
                assert mod.split(".")[0] not in (
                    "time",
                    "datetime",
                    "socket",
                    "subprocess",
                ), mod
                assert not mod.endswith(("api", "heal_store", "heal_engine")), mod
        if isinstance(node, ast.Await | ast.AsyncFunctionDef):
            pytest.fail("no async in a pure module")


def test_the_closed_sets_are_pinned() -> None:
    assert [p.value for p in he_.BreakerPhase] == ["closed", "open", "half_open"]
    assert [k.value for k in he_.EscalationKind] == [
        "breaker_open",
        "outcome_needs_admin",
        "router_held",
        "fleet_held",
        "fleet_paused",
    ]
    assert he_.ITEMS_MAX == 200 and he_.FAILURE_IDS_MAX == 10
    assert he_.FLEET_WINDOW_S == 86400 == hp.FLEET_WINDOW_S
    assert he_.FLEET_FAILURES_REASON == "fleet_failures"
    assert he_.ESCALATION_VERSION == 1


def test_worst_phase() -> None:
    assert he_.worst([]) is P.CLOSED
    assert he_.worst([P.CLOSED, P.HALF_OPEN]) is P.HALF_OPEN
    assert he_.worst([P.OPEN, P.HALF_OPEN, P.CLOSED]) is P.OPEN
    assert he_.worst([P.HALF_OPEN, P.OPEN]) is P.OPEN


# ---------------------------------------------------------------------------
# counts_as_failure and credited (table)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("end", "event", "failure", "credited"),
    [
        ("credited", EV.RESOLVED, False, True),
        ("resolved_unconfirmed", EV.RESOLVED, False, False),
        ("manual_recovery_required", EV.UNKNOWN, True, False),
        ("escalated", EV.ESCALATED, True, False),
        ("failed_escalated", EV.ESCALATED, True, False),
        ("rejected", EV.REJECTED, True, False),
        # C2-E, P3-2: a call that never left HA is no failure for the breaker
        ("not_sent", EV.REJECTED, False, False),
        ("rolled_back", EV.ROLLED_BACK, True, False),
        ("interrupted_resolved", EV.UNKNOWN, True, False),
    ],
)
def test_outcome_of_a_write(
    end: str, event: Any, failure: bool, credited: bool
) -> None:
    o = he_.outcome_of(ended(end), ended_at=T0 + 5)
    assert (o.event, o.counts_as_failure, o.credited) == (event, failure, credited)
    assert o.ended_at == T0 + 5 and o.router_id == R1
    assert o.keys == (key_of(ended(end)),)


@pytest.mark.parametrize("end", ENDS)
@pytest.mark.parametrize(
    "action", ["observe.evaluate", "diag.refresh", "diag.ha_probes"]
)
def test_a_read_only_action_never_counts_and_is_never_credited(
    end: str, action: str
) -> None:
    o = he_.outcome_of(ended(end, action=action))
    assert (o.counts_as_failure, o.credited) == (False, False)


def test_never_executed_or_open_records_have_no_outcome() -> None:
    a = hm.RemediationAction.new(
        router_id=R1, action_type="service.restart", ts=T0, params=DNSMASQ
    )
    assert he_.outcome_of(a).event is None
    for to, actor in ((S.CANCELLED, E),):
        b = hm.transition(a, to, actor=actor, ts=T0, reason="s")
        assert he_.outcome_of(b).counts_as_failure is False
    p = hm.transition(a, S.ANALYZED, actor=E, ts=T0, reason="s")
    p = hm.transition(p, S.PROPOSED, actor=E, ts=T0, reason="s")
    for to in (S.REJECTED, S.ESCALATED):
        b = hm.transition(p, to, actor=A, ts=T0, reason="s")
        o = he_.outcome_of(b)
        assert (o.event, o.counts_as_failure, o.credited) == (None, False, False)
    # still in flight: no outcome yet
    o = he_.outcome_of(_executing())
    assert (o.event, o.counts_as_failure) == (None, False)


def test_an_unknown_action_counts_as_a_write_but_is_never_credited() -> None:
    assert he_.writes("x.unknown") is True
    assert he_.writes("service.restart") is True
    assert he_.writes("diag.refresh") is False
    o = he_.outcome_of(ended("manual_recovery_required", action="x.unknown"))
    assert o.counts_as_failure is True
    o = he_.outcome_of(ended("credited", action="x.unknown"))
    assert (o.credited, o.counts_as_failure) == (False, False)


def test_credited_needs_call_ok_and_a_resolved_verification() -> None:
    a = ended("credited")
    assert he_.outcome_of(a).credited is True
    ex = {**a.execution.to_dict(), "call_result": "inconclusive"}
    assert he_.outcome_of(edited(a, execution=ex)).credited is False
    other = edited(a, verification={**a.verification.to_dict(), "result": "partial"})
    assert he_.outcome_of(other).credited is False


def test_automatic_is_read_from_the_history() -> None:
    assert he_.automatic(_executing()) is True
    assert he_.automatic(_executing(manual=True)) is False
    fresh = hm.RemediationAction.new(
        router_id=R1, action_type="service.restart", ts=T0, params=DNSMASQ
    )
    assert he_.automatic(fresh) is True  # unknown: the strict threshold


def test_bad_inputs_are_refused() -> None:
    with pytest.raises(he_.EscalationError):
        he_.outcome_of("x")  # type: ignore[arg-type]
    for bad in (True, float("nan"), -1.0, hm.TIME_MAX + 1, "1"):
        with pytest.raises(he_.EscalationError):
            he_.outcome_of(ended("rejected"), ended_at=bad)  # type: ignore[arg-type]
        with pytest.raises(he_.EscalationError):
            he_.build_view([], hm.LoopState(), LIMITS, safe_now=bad)  # type: ignore[arg-type]
    with pytest.raises(he_.EscalationError):
        he_.build_view([], {}, LIMITS, safe_now=T0)  # type: ignore[arg-type]
    with pytest.raises(he_.EscalationError):
        he_.build_view([], hm.LoopState(), {}, safe_now=T0)  # type: ignore[arg-type]
    with pytest.raises(he_.EscalationError):
        he_.build_view(
            [],
            hm.LoopState(),
            LIMITS,
            safe_now=T0,
            policy=object(),  # type: ignore[arg-type]
        )
    with pytest.raises(he_.EscalationError):
        he_.build_view(["x"], hm.LoopState(), LIMITS, safe_now=T0)  # type: ignore[list-item]


# ---------------------------------------------------------------------------
# Breaker per key
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "end",
    ["manual_recovery_required", "escalated", "rolled_back", "interrupted_resolved"],
)
def test_a_failure_that_opens_at_once_opens_the_derived_breaker(end: str) -> None:
    a = ended(end)
    v = view([a])
    st = v.keys[key_of(a)]
    assert st.phase is P.OPEN and st.derived_open and not st.stored_open
    assert st.opened_at == T0 and st.reason.startswith("outcome_")
    assert st.failure_ids == (a.action_id,)
    assert v.router_phase(R1) is P.OPEN and v.router_phase(R2) is P.CLOSED
    assert v.verdict([key_of(a)]).reason == "breaker_open"


def test_a_clean_refusal_opens_after_one_automatic_or_two_manual() -> None:
    a = ended("rejected")
    assert view([a]).phase(key_of(a)) is P.OPEN
    m1 = ended("rejected", manual=True)
    assert view([m1]).phase(key_of(m1)) is P.CLOSED
    assert view([m1]).keys[key_of(m1)].failures == 1
    m2 = ended("rejected", manual=True)
    v = view([m1, m2], ended_at={m1.action_id: T0, m2.action_id: T0 + 10})
    assert v.phase(key_of(m1)) is P.OPEN
    assert v.keys[key_of(m1)].opened_at == T0 + 10


def test_a_success_never_closes_an_open_breaker_or_resets_the_count() -> None:
    bad, good = ended("escalated"), ended("credited")
    v = view([bad, good], ended_at={bad.action_id: T0, good.action_id: T0 + 50})
    assert v.phase(key_of(bad)) is P.OPEN
    m1, ok, m2 = (
        ended("rejected", manual=True),
        ended("credited"),
        ended("rejected", manual=True),
    )
    v = view(
        [m1, ok, m2],
        ended_at={m1.action_id: T0, ok.action_id: T0 + 1, m2.action_id: T0 + 2},
    )
    assert v.phase(key_of(m1)) is P.OPEN  # manual refusals around a success


def test_the_stored_breaker_wins_when_stricter() -> None:
    a = ended("credited")
    loop = hm.LoopState()
    loop.breakers[key_of(a)] = hm.BreakerRecord(
        state=hm.BreakerState.OPEN,
        opened_at=T0 - 5,
        reason="outcome_unknown",
        failures=3,
    )
    st = view([a], loop).keys[key_of(a)]
    assert st.phase is P.OPEN and st.stored_open and not st.derived_open
    assert (st.opened_at, st.reason, st.failures) == (T0 - 5, "outcome_unknown", 3)
    # stored closed with a count: the higher count is kept
    loop.breakers[key_of(a)] = hm.BreakerRecord(failures=4)
    m = ended("rejected", manual=True)
    st = view([m], loop).keys[key_of(m)]
    assert st.phase is P.CLOSED and st.failures == 4


def test_an_admin_acknowledgement_closes_on_probation() -> None:
    a = ended("escalated")
    key = key_of(a)
    loop = hm.LoopState()
    assert view([a], loop).phase(key) is P.OPEN
    loop.breakers = he_.acknowledge(loop.breakers, key, actor=A, safe_now=T0 + 60)
    v = view([a], loop)
    assert v.phase(key) is P.HALF_OPEN
    assert v.keys[key].acknowledged_at == T0 + 60 and v.keys[key].failures == 0
    assert v.verdict([key]).allowed  # half-open blocks nothing by itself
    # a manual refusal after it opens at once (normally two are needed)
    m = ended("rejected", manual=True)
    v = view([a, m], loop, ended_at={a.action_id: T0, m.action_id: T0 + 70})
    assert v.phase(key) is P.OPEN and v.keys[key].failure_ids == (m.action_id,)
    # a credited success after it ends the probation
    ok = ended("credited")
    v = view([a, ok], loop, ended_at={a.action_id: T0, ok.action_id: T0 + 70})
    assert v.phase(key) is P.CLOSED
    # ... then a manual refusal needs two again
    v = view(
        [a, ok, m],
        loop,
        ended_at={a.action_id: T0, ok.action_id: T0 + 70, m.action_id: T0 + 80},
    )
    assert v.phase(key) is P.CLOSED


def test_a_success_before_the_acknowledgement_or_of_unknown_time_ends_nothing() -> None:
    a, ok = ended("escalated"), ended("credited")
    key = key_of(a)
    loop = hm.LoopState()
    loop.breakers = he_.acknowledge(loop.breakers, key, actor=A, safe_now=T0 + 60)
    v = view([a, ok], loop, ended_at={a.action_id: T0, ok.action_id: T0 + 30})
    assert v.phase(key) is P.HALF_OPEN
    loop.terminal_at.clear()
    loop.terminal_at[a.action_id] = T0
    v = he_.build_view([a, ok], loop, LIMITS, safe_now=T0 + 100)
    assert v.phase(key) is P.HALF_OPEN  # unknown end of the success


def test_a_failure_at_the_acknowledgement_or_of_unknown_time_still_counts() -> None:
    a = ended("escalated")
    key = key_of(a)
    loop = hm.LoopState()
    loop.breakers = he_.acknowledge(loop.breakers, key, actor=A, safe_now=T0)
    assert view([a], loop, ended_at={a.action_id: T0}).phase(key) is P.OPEN
    assert view([a], loop, ended_at={a.action_id: T0 - 0.001}).phase(key) is P.HALF_OPEN
    loop.terminal_at.clear()
    v = he_.build_view([a], loop, LIMITS, safe_now=T0 + 500)
    assert v.phase(key) is P.OPEN  # unknown end: counts as now
    # an odd stamp is an unknown one
    loop.terminal_at[a.action_id] = float("inf")
    assert he_.build_view([a], loop, LIMITS, safe_now=T0 + 500).phase(key) is P.OPEN


def test_acknowledge_is_admin_only_and_copies() -> None:
    a = ended("escalated")
    key = key_of(a)
    before: dict[hm.LoopKey, hm.BreakerRecord] = {}
    for actor in (E, R):
        with pytest.raises(he_.EscalationError):
            he_.acknowledge(before, key, actor=actor, safe_now=T0)
    with pytest.raises(he_.EscalationError):
        he_.acknowledge(before, key, actor=A, safe_now=float("nan"))
    after = he_.acknowledge(before, key, actor=A, safe_now=T0)
    assert before == {} and after[key].state is hm.BreakerState.CLOSED
    stored = {
        key: hm.BreakerRecord(state=hm.BreakerState.OPEN, opened_at=T0, failures=2)
    }
    out = he_.acknowledge(stored, key, actor=A, safe_now=T0 + 9)
    assert stored[key].state is hm.BreakerState.OPEN
    assert (out[key].state, out[key].failures, out[key].acknowledged_at) == (
        hm.BreakerState.CLOSED,
        0,
        T0 + 9,
    )


def test_no_clock_jump_opens_or_closes_a_breaker() -> None:
    """The phase never depends on ``safe_now``: far back, far forward."""
    cases = [
        [ended("escalated")],
        [ended("rejected", manual=True)],
        [ended("credited")],
    ]
    for actions in cases:
        phases = {
            view(list(actions), safe=s).phase(key_of(actions[0]))
            for s in (0.0, T0 - 10**6, T0, T0 + 1, T0 + 10**7, hm.TIME_MAX)
        }
        assert len(phases) == 1, phases


# ---------------------------------------------------------------------------
# Cooldown and attempts (stored, safety clock)
# ---------------------------------------------------------------------------


def test_cooldown_and_attempts_come_from_the_stored_record() -> None:
    a = ended("credited")
    key = key_of(a)
    loop = hm.LoopState()
    att = hp.book_attempt(None, LIMITS, T0)
    loop.attempts[key] = att
    v = view([a], loop, safe=T0 + 10)
    st = v.keys[key]
    assert st.cooling_until == T0 + 1800 and st.attempts_24h == 1
    assert st.attempts_retry_at is None
    assert v.verdict([key]) == hp.LoopVerdict(
        allowed=False, reason="cooling_down", retry_at=T0 + 1800
    )
    # boundary: at the end the cooldown is over
    assert view([a], loop, safe=T0 + 1800).keys[key].cooling_until is None
    # two attempts: max attempts until the first leaves the 24 h span
    loop.attempts[key] = hp.book_attempt(att, LIMITS, T0 + 2000)
    st = view([a], loop, safe=T0 + 9000).keys[key]
    assert st.attempts_24h == 2 and st.cooling_until is None
    assert st.attempts_retry_at == T0 + 86400
    assert view([a], loop, safe=T0 + 9000).verdict([key]).reason == "max_attempts"
    assert view([a], loop, safe=T0 + 86400).keys[key].attempts_24h == 1


def test_the_verdict_order_is_the_policy_order() -> None:
    a = ended("escalated")
    key = key_of(a)
    loop = hm.LoopState()
    loop.attempts[key] = hp.book_attempt(None, LIMITS, T0)
    loop.fleet = hm.FleetPause(paused_until=T0 + 5000, since=T0, reason="store_lost")
    v = view([a], loop)
    assert v.verdict([key]).reason == "breaker_open"
    v = view([], loop)
    assert v.verdict([key]) == hp.LoopVerdict(
        allowed=False, reason="fleet_paused", retry_at=T0 + 5000
    )
    loop.fleet = hm.FleetPause()
    assert view([], loop).verdict([key]).reason == "cooling_down"
    assert view([], hm.LoopState()).verdict([key]).allowed


# ---------------------------------------------------------------------------
# Fleet pause
# ---------------------------------------------------------------------------


def _fails(times: list[float], router: str = R1) -> tuple[list[Any], dict[str, float]]:
    acts = [ended("escalated", router=router) for _ in times]
    return acts, {a.action_id: t for a, t in zip(acts, times, strict=True)}


def test_three_failures_in_24h_pause_the_fleet_for_24h() -> None:
    acts, at = _fails([T0, T0 + 100, T0 + 200])
    v = view(acts, ended_at=at, safe=T0 + 300)
    f = v.fleet
    assert f.paused and f.derived_paused and not f.stored_paused
    assert (f.paused_until, f.since, f.reason) == (
        T0 + 200 + 86400,
        T0 + 200,
        "fleet_failures",
    )
    assert f.failures_24h == 3 and f.threshold == 3
    assert (
        v.verdict([("rtr_" + "3" * 32, "service.restart", "x")]).reason
        == "fleet_paused"
    )
    # boundary: exactly at its end the pause is over
    assert not view(acts, ended_at=at, safe=T0 + 200 + 86400).fleet.paused
    assert view(acts, ended_at=at, safe=T0 + 200 + 86399).fleet.paused


def test_failures_24h_apart_do_not_pause() -> None:
    acts, at = _fails([T0, T0 + 100, T0 + 86400])
    assert not view(acts, ended_at=at, safe=T0 + 86401).fleet.paused
    acts, at = _fails([T0, T0 + 100, T0 + 86399.5])
    assert view(acts, ended_at=at, safe=T0 + 86401).fleet.paused


def test_read_only_and_credited_ends_never_count_for_the_fleet() -> None:
    acts = [ended("escalated", action="diag.refresh") for _ in range(5)]
    acts += [ended("credited") for _ in range(5)]
    v = view(acts)
    assert not v.fleet.paused and v.fleet.failures_24h == 0


def test_a_stored_pause_counts_and_the_later_end_wins() -> None:
    loop = hm.LoopState()
    loop.fleet = hm.FleetPause(paused_until=T0 + 10**6, since=T0, reason="store_lost")
    acts, at = _fails([T0, T0 + 1, T0 + 2])
    f = view(acts, loop, ended_at=at).fleet
    assert (f.paused_until, f.reason, f.stored_paused) == (
        T0 + 10**6,
        "store_lost",
        True,
    )
    loop.fleet = hm.FleetPause(paused_until=T0 + 10, since=T0, reason="store_damaged")
    f = view(acts, loop, ended_at=at, safe=T0 + 5).fleet
    assert (f.paused_until, f.reason) == (T0 + 2 + 86400, "fleet_failures")


def test_fleet_failures_of_unknown_time_count_as_now() -> None:
    acts, _ = _fails([0, 0, 0])
    loop = hm.LoopState()
    v = he_.build_view(acts, loop, LIMITS, safe_now=T0 + 7)
    # counted as now, so the pause has no end of its own (review P3-1)
    assert v.fleet.paused and v.fleet.paused_until is None and v.fleet.end_unknown
    assert v.fleet_pause().paused(hm.TIME_MAX - 1)  # still blocks


def test_the_fleet_threshold_and_pause_follow_the_limits() -> None:
    limits = hm.LoopLimits(fleet_failure_threshold=1, fleet_pause_s=3600)
    acts, at = _fails([T0])
    f = view(acts, ended_at=at, limits=limits).fleet
    assert f.paused and f.paused_until == T0 + 3600 and f.threshold == 1


# ---------------------------------------------------------------------------
# Escalation items
# ---------------------------------------------------------------------------


def test_items_name_breakers_ends_holds_and_the_pause() -> None:
    a = ended("escalated", router=R1)
    loop = hm.LoopState()
    loop.place_hold(
        hm.RouterHold(
            router_id=R2, reason=hm.HoldReason.STORE_LOST, since=T0, until=T0 + 500
        )
    )
    loop.place_hold(
        hm.RouterHold(router_id=None, reason=hm.HoldReason.LOCK_FORCED, since=T0)
    )
    loop.fleet = hm.FleetPause(paused_until=T0 + 900, since=T0, reason="store_lost")
    v = view([a], loop)
    kinds = [(i.kind, i.router_id, i.reason, i.admin_only) for i in v.items]
    assert kinds == [
        (K.BREAKER_OPEN, R1, "outcome_escalated", True),
        (K.OUTCOME_NEEDS_ADMIN, R1, "outcome_escalated", True),
        (K.ROUTER_HELD, R2, "store_lost", False),
        (K.FLEET_HELD, None, "lock_forced", True),
        (K.FLEET_PAUSED, None, "store_lost", False),
    ]
    d = v.to_dict()
    json.dumps(d)
    assert d["items"][2]["remaining_s"] == 400 and d["items"][2]["since_s_ago"] == 100
    assert d["items"][0]["action_type"] == "service.restart"
    assert d["counts"] == {
        "breakers_open": 1,
        "breakers_half_open": 0,
        "keys_cooling_down": 0,
        "fleet_failures_24h": 1,
        "items": 5,
        "admin_only": 3,
    }
    # per router: its keys and items plus the fleet's
    d1 = v.to_dict(R2)
    assert d1["keys"] == [] and [i["kind"] for i in d1["items"]] == [
        "router_held",
        "fleet_held",
        "fleet_paused",
    ]


def test_a_released_or_expired_hold_is_no_item() -> None:
    a = ended("escalated")
    released = edited(a, flags={**a.flags.to_dict(), "hold_released": True})
    assert [i.kind for i in view([released]).items] == [K.BREAKER_OPEN]
    loop = hm.LoopState()
    loop.place_hold(
        hm.RouterHold(
            router_id=R2, reason=hm.HoldReason.STORE_LOST, since=T0, until=T0 + 50
        )
    )
    assert view([], loop).items == ()
    # a clean refusal holds nothing
    assert [i.kind for i in view([ended("rejected")]).items] == [K.BREAKER_OPEN]


def test_items_are_bounded_and_counted() -> None:
    acts = [ended("escalated", router="rtr_" + f"{i:032x}") for i in range(150)]
    v = view(acts)
    # 150 breakers, 150 ends that hold, one fleet pause
    assert len(v.items) == he_.ITEMS_MAX and v.items_dropped == 101
    assert v.counts()["items"] == 301
    assert all(i.kind is K.BREAKER_OPEN for i in v.items[:150])


def test_playbook_phase_is_the_worst_of_its_keys() -> None:
    a = ended("escalated", playbook="pb_a")
    b = ended("credited", router=R2, playbook="pb_a")
    # no components on these records: every service.restart of a router
    # shares the key (router, service.restart, router:router)
    c = ended("credited", router=R2, params=ODHCPD, playbook="pb_b")
    v = view([a, b, c])
    assert dict(v.playbooks) == {
        (R1, "pb_a"): P.OPEN,
        (R2, "pb_a"): P.CLOSED,
        (R2, "pb_b"): P.CLOSED,
    }
    assert v.router_phase(R1) is P.OPEN  # one open key


def test_a_record_that_never_executed_names_no_playbook() -> None:
    """Mutation 23: a proposal cancelled before EXECUTING is no outcome."""
    a = hm.RemediationAction.new(
        router_id=R1, action_type="service.restart", ts=T0, params=DNSMASQ
    )
    a = hm.transition(a, S.ANALYZED, actor=E, ts=T0, reason="s")
    a = hm.transition(
        a, S.PROPOSED, actor=E, ts=T0, reason="s", changes={"playbook_id": "pb_a"}
    )
    a = hm.transition(a, S.CANCELLED, actor=E, ts=T0, reason="s")
    assert a.is_terminal and not a.entered_executing
    v = view([a])
    assert dict(v.playbooks) == {} and dict(v.keys) == {}


def test_the_fleet_count_window_is_open_at_its_start() -> None:
    """Mutation 19: a failure exactly 24 h old is out of ``failures_24h``."""
    acts, at = _fails([T0])
    assert view(acts, ended_at=at, safe=T0 + 86399).fleet.failures_24h == 1
    assert view(acts, ended_at=at, safe=T0 + 86400).fleet.failures_24h == 0


def test_an_expired_stored_pause_has_no_remaining_time() -> None:
    """Mutation 31: remaining_s only while the pause runs."""
    loop = hm.LoopState()
    loop.fleet = hm.FleetPause(paused_until=T0 + 50, since=T0, reason="store_lost")
    fleet = view([], loop, safe=T0 + 100).to_dict()["fleet"]
    assert fleet["paused"] is False and fleet["remaining_s"] is None
    fleet = view([], loop, safe=T0 + 20).to_dict()["fleet"]
    assert fleet["paused"] is True and fleet["remaining_s"] == 30


def test_derived_from_records_only_when_the_store_does_not_say_open() -> None:
    """Mutation 32: a breaker open in the store is not 'derived'."""
    a = ended("escalated")
    (entry,) = view([a]).to_dict()["keys"]
    assert entry["phase"] == "open" and entry["derived_from_records"] is True
    loop = hm.LoopState()
    loop.breakers[key_of(a)] = hm.BreakerRecord(
        state=hm.BreakerState.OPEN, opened_at=T0, reason="outcome_escalated", failures=1
    )
    (entry,) = view([a], loop).to_dict()["keys"]
    assert entry["phase"] == "open" and entry["derived_from_records"] is False


def test_an_admin_approval_from_another_state_cannot_be_loaded() -> None:
    """Mutation 1 is equivalent: the model refuses a history in which an
    admin approved anything but WAITING_APPROVAL, so ``automatic`` never
    sees one."""
    data = _executing(manual=True).to_dict()
    for h in data["history"]:
        if h["to_state"] == "approved":
            h["from_state"] = "preflight"
    with pytest.raises(hm.HealModelError):
        hm.RemediationAction.from_dict(data)


def test_the_view_changes_nothing_it_reads() -> None:
    acts = [ended(e) for e in ENDS]
    loop = hm.LoopState()
    loop.attempts[key_of(acts[0])] = hp.book_attempt(None, LIMITS, T0)
    loop.fleet = hm.FleetPause(paused_until=T0 + 9, since=T0, reason="store_lost")
    view(acts, loop)  # the helper stamps terminal_at
    before = (loop.to_dict(), [a.to_dict() for a in acts])
    v = he_.build_view(acts, loop, LIMITS, safe_now=T0 + 100)
    v.to_dict()
    v.verdict(a.loop_keys[0] for a in acts)
    v.effective_breakers()
    assert (loop.to_dict(), [a.to_dict() for a in acts]) == before
    with pytest.raises(TypeError):
        v.keys[("a", "b", "c")] = None  # type: ignore[index]


def test_effective_breakers_add_derived_open_ones() -> None:
    a, ok = ended("escalated"), ended("credited", router=R2)
    eff = view([a, ok]).effective_breakers()
    assert eff[key_of(a)].state is hm.BreakerState.OPEN
    assert eff[key_of(ok)].state is hm.BreakerState.CLOSED
    assert set(view([a, ok]).effective_breakers(R2)) == {key_of(ok)}


# ---------------------------------------------------------------------------
# Restart safety: the same file gives the same view
# ---------------------------------------------------------------------------


def test_restart_gives_the_same_view_and_an_interrupted_record_opens() -> None:
    a = _executing()
    a = hm.apply_restart_recovery(a, ts=T0 + 1)
    assert a.state is S.VERIFYING and a.flags.interrupted
    a = hm.transition(a, S.MANUAL_RECOVERY_REQUIRED, actor=R, ts=T0 + 2, reason="s")
    loop = hm.LoopState()
    loop.terminal_at[a.action_id] = T0 + 2
    v1 = he_.build_view([a], loop, LIMITS, safe_now=T0 + 10)
    again = hm.LoopState.from_dict(json.loads(json.dumps(loop.to_dict())))
    rec = hm.RemediationAction.from_dict(json.loads(json.dumps(a.to_dict())))
    v2 = he_.build_view([rec], again, LIMITS, safe_now=T0 + 10)
    assert v1.to_dict() == v2.to_dict()
    assert v1.phase(key_of(a)) is P.OPEN
    assert v1.keys[key_of(a)].reason == "outcome_unknown"


# ---------------------------------------------------------------------------
# apply_outcome (for the executing package; never called in 1.53.0)
# ---------------------------------------------------------------------------


def test_apply_outcome_books_only_failures_and_credited_successes() -> None:
    loop = hm.LoopState()
    for a in (ended("escalated", action="diag.refresh"), _executing()):
        assert (
            he_.apply_outcome(a, actions=[], loop=loop, limits=LIMITS, safe_now=T0)
            is None
        )
    assert (
        he_.apply_outcome(
            ended("resolved_unconfirmed"),
            actions=[],
            loop=loop,
            limits=LIMITS,
            safe_now=T0,
        )
        is None
    )
    ok = ended("credited")
    loop.attempts[key_of(ok)] = hp.book_attempt(None, LIMITS, T0)
    up = he_.apply_outcome(ok, actions=[], loop=loop, limits=LIMITS, safe_now=T0 + 1)
    assert up is not None and up.opened == () and not up.fleet_paused_now
    assert up.attempts[key_of(ok)].last_result == "resolved"
    bad = ended("escalated")
    up = he_.apply_outcome(bad, actions=[], loop=loop, limits=LIMITS, safe_now=T0 + 1)
    assert up is not None and up.opened == (key_of(bad),)
    assert loop.breakers == {}  # nothing stored here


def test_apply_outcome_on_probation_opens_at_the_first_manual_refusal() -> None:
    m = ended("rejected", manual=True)
    key = key_of(m)
    loop = hm.LoopState()
    up = he_.apply_outcome(m, actions=[], loop=loop, limits=LIMITS, safe_now=T0)
    assert up is not None and up.breakers[key].state is hm.BreakerState.CLOSED
    loop.breakers = he_.acknowledge(loop.breakers, key, actor=A, safe_now=T0)
    up = he_.apply_outcome(m, actions=[m], loop=loop, limits=LIMITS, safe_now=T0 + 5)
    assert up is not None and up.breakers[key].state is hm.BreakerState.OPEN


def test_apply_outcome_matches_the_view_after_storing() -> None:
    """Booked and derived agree: store the update, rebuild the view."""
    rng = random.Random(9)
    for _ in range(60):
        loop = hm.LoopState()
        done: list[hm.RemediationAction] = []
        t = T0
        for _step in range(rng.randint(1, 6)):
            t += rng.choice([1, 100, 40000])
            a = ended(rng.choice(ENDS), manual=rng.random() < 0.5)
            up = he_.apply_outcome(
                a, actions=done, loop=loop, limits=LIMITS, safe_now=t
            )
            if up is not None:
                loop.attempts, loop.breakers, loop.fleet = (
                    up.attempts,
                    up.breakers,
                    up.fleet,
                )
            loop.terminal_at[a.action_id] = t
            done.append(a)
        v = he_.build_view(done, loop, LIMITS, safe_now=t)
        derived = he_.build_view(
            done, hm.LoopState(terminal_at=dict(loop.terminal_at)), LIMITS, safe_now=t
        )
        key = key_of(done[0])
        assert v.phase(key) is derived.phase(key)
        assert v.fleet.paused is derived.fleet.paused


# ---------------------------------------------------------------------------
# Random scenarios against an independent reference model
# ---------------------------------------------------------------------------


OPENS_AT_ONCE_REF = {
    "manual_recovery_required",
    "escalated",
    "failed_escalated",
    "rolled_back",
    "interrupted_resolved",
}


def _reference(
    events: list[tuple[float, str, bool, str]],
    ack: float | None,
) -> tuple[str, int]:
    """Docs §10.2/§10.4 from the inputs: (phase, failures).

    events: (time, end, manual, action). Read-only actions and credited
    successes never count; a failure at or after the acknowledgement
    counts; an open-at-once end opens; a clean refusal opens at 1
    (automatic) or 2 (manual) counted failures; after an acknowledgement
    the first counted failure opens, a credited success ends the probation.
    """
    phase = "closed" if ack is None else "half_open"
    failures = 0
    # at equal time a failure comes before a success (the strict side)
    for t, end, manual, action in sorted(
        events, key=lambda e: (e[0], e[1] == "credited")
    ):
        if ack is not None and t < ack:
            continue
        if action != "service.restart":
            continue
        if end == "credited":
            if phase == "half_open":
                phase = "closed"
            continue
        if end == "resolved_unconfirmed":
            continue
        failures += 1
        if phase == "open":
            continue
        if (
            phase == "half_open"
            or end in OPENS_AT_ONCE_REF
            or failures >= (2 if manual else 1)
        ):
            phase = "open"
    return phase, failures


def _fleet_reference(times: list[float], safe: float) -> bool:
    times = sorted(times)
    for i in range(2, len(times)):
        if times[i] - times[i - 2] < 86400 and safe < times[i] + 86400:
            return True
    return False


@pytest.mark.parametrize("seed", range(6))
def test_random_scenarios_match_the_reference_model(seed: int) -> None:
    rng = random.Random(seed)
    for _ in range(150):
        events: list[tuple[float, str, bool, str]] = []
        acts: list[hm.RemediationAction] = []
        at: dict[str, float] = {}
        for _n in range(rng.randint(0, 7)):
            t = T0 + rng.choice([0, 1, 50, 3600, 86399, 86400, 90000, 200000])
            end = rng.choice(ENDS)
            manual = rng.random() < 0.5
            action = rng.choice(["service.restart", "service.restart", "diag.refresh"])
            a = ended(end, manual=manual, action=action)
            if action == "diag.refresh":
                a = ended(end, manual=manual, action=action)
            events.append((t, end, manual, action))
            acts.append(a)
            at[a.action_id] = t
        ack = rng.choice([None, None, T0 + 50, T0 + 86400])
        loop = hm.LoopState()
        key = (R1, "service.restart", "router:router")
        if ack is not None:
            loop.breakers = he_.acknowledge({}, key, actor=A, safe_now=ack)
        # equal times: order by action id like the module; the reference
        # sorts stably by time only, so make times unique
        for i, a in enumerate(acts):
            at[a.action_id] += i * 1e-3
            t, e, m, ac = events[i]
            events[i] = (t + i * 1e-3, e, m, ac)
        # the safety clock is never behind a stamp it wrote (an end after
        # now counts as unknown, review P3-5: tested on its own)
        latest = max([T0, *at.values(), *([] if ack is None else [ack])])
        safe = latest + rng.choice([0, 100, 86000, 300000, 10**7])
        v = view(acts, loop, ended_at=at, safe=safe)
        phase, failures = _reference(events, ack)
        assert v.phase(key).value == phase, (events, ack)
        if key in v.keys:
            assert v.keys[key].failures == failures
        fails = [
            t
            for t, e, _m, ac in events
            if ac == "service.restart" and e not in ("credited", "resolved_unconfirmed")
        ]
        assert v.fleet.paused is _fleet_reference(fails, safe), (fails, safe)
        # the phase never depends on how far the clock ran on
        later = view(acts, loop, ended_at=at, safe=safe + 10**8)
        assert later.phase(key) is v.phase(key)


# ---------------------------------------------------------------------------
# Review of PR #91 (fix round)
# ---------------------------------------------------------------------------


def test_p2_1_an_evicted_record_takes_its_derived_breaker_with_it() -> None:
    """Known limit (docs §10.4): a breaker only the records show open ends
    when the record is evicted or pruned; a stored breaker stays. C2 must
    store ``apply_outcome`` in the same durable step as the end state."""
    a = ended("escalated")
    key = key_of(a)
    assert view([a]).phase(key) is P.OPEN
    # the store evicted / pruned the finished record
    assert view([]).phase(key) is P.CLOSED
    loop = hm.LoopState()
    loop.breakers[key] = hm.BreakerRecord(
        state=hm.BreakerState.OPEN, opened_at=T0, reason="outcome_escalated", failures=1
    )
    assert view([], loop).phase(key) is P.OPEN


def _no_end(n: int) -> tuple[list[hm.RemediationAction], hm.LoopState]:
    acts = [ended("escalated") for _ in range(n)]
    return acts, hm.LoopState()  # no terminal_at: the end time is unknown


def test_p3_1_a_pause_resting_on_unknown_end_times_never_ends_by_itself() -> None:
    acts, loop = _no_end(3)
    v = he_.build_view(acts, loop, LIMITS, safe_now=T0 + 7)
    assert v.fleet.paused and v.fleet.end_unknown
    fleet = v.to_dict()["fleet"]
    assert fleet["paused"] is True and fleet["remaining_s"] is None
    assert fleet["end_unknown"] is True
    (pause,) = [i for i in v.items if i.kind is K.FLEET_PAUSED]
    assert pause.admin_only is True and pause.until is None
    assert pause.to_dict(v.safe_now)["remaining_s"] is None
    # the same three with known end times end by themselves
    at = {a.action_id: T0 + i for i, a in enumerate(acts)}
    v = view(acts, ended_at=at, safe=T0 + 7)
    assert v.fleet.paused and not v.fleet.end_unknown
    (pause,) = [i for i in v.items if i.kind is K.FLEET_PAUSED]
    assert pause.admin_only is False and pause.until == T0 + 2 + 86400


def test_p3_1_a_breaker_resting_on_an_unknown_end_says_so() -> None:
    acts, loop = _no_end(1)
    v = he_.build_view(acts, loop, LIMITS, safe_now=T0 + 7)
    (entry,) = v.to_dict()["keys"]
    assert entry["phase"] == "open" and entry["end_unknown"] is True
    at = {acts[0].action_id: T0}
    (entry,) = view(acts, ended_at=at).to_dict()["keys"]
    assert entry["phase"] == "open" and entry["end_unknown"] is False


def test_p3_1_the_store_stamps_every_end_so_unknown_needs_a_broken_file() -> None:
    """The docstring of ``acknowledge`` says why an unknown end is not
    cleared by an acknowledgement (it counts as now, after every one)."""
    doc = he_.acknowledge.__doc__ or ""
    assert "end time" in doc and "stamps" in doc


@pytest.mark.parametrize("swap", [False, True])
def test_p3_2_at_equal_end_times_the_failure_comes_first(swap: bool) -> None:
    """After an acknowledgement, a credited success and a manual clean
    refusal ending at the same time: always open, whatever the ids."""
    for _ in range(20):  # random ids: both orders occur
        ok, bad = ended("credited"), ended("rejected", manual=True)
        if swap:
            ok, bad = bad, ok
        key = key_of(ok)
        loop = hm.LoopState()
        loop.breakers[key] = hm.BreakerRecord(acknowledged_at=T0)
        v = view(
            [ok, bad], loop, ended_at={ok.action_id: T0 + 5, bad.action_id: T0 + 5}
        )
        assert v.phase(key) is P.OPEN


def test_p3_5_an_end_time_after_now_counts_as_unknown() -> None:
    """A far-future end time on disk never gives a pause that 'ends by
    itself' in ~500 million seconds."""
    acts = [ended("escalated") for _ in range(3)]
    at = {a.action_id: hm.TIME_MAX - 1 for a in acts}
    v = view(acts, ended_at=at, safe=T0 + 7)
    assert v.fleet.paused and v.fleet.end_unknown
    assert v.fleet.paused_until is None
    assert v.to_dict()["fleet"]["remaining_s"] is None
    (pause,) = [i for i in v.items if i.kind is K.FLEET_PAUSED]
    assert pause.admin_only is True
    (entry,) = v.to_dict()["keys"]
    assert entry["end_unknown"] is True


def test_n6_the_last_ten_failure_ids_are_kept() -> None:
    acts = [ended("escalated") for _ in range(12)]
    at = {a.action_id: T0 + i for i, a in enumerate(acts)}
    v = view(acts, ended_at=at, safe=T0 + 50)
    last = tuple(a.action_id for a in acts[-he_.FAILURE_IDS_MAX :])
    assert v.fleet.failure_ids == last
    assert v.keys[key_of(acts[0])].failure_ids == last


def test_n9_attempts_free_up_when_the_oldest_counting_one_leaves() -> None:
    limits = hm.LoopLimits(max_attempts_24h=2)
    a = ended("credited")
    key = key_of(a)
    rec = None
    for t in (T0, T0 + 4000, T0 + 9000):
        rec = hp.book_attempt(rec, limits, t)
    loop = hm.LoopState()
    loop.attempts[key] = rec
    safe = T0 + 20000
    st = view([], loop, safe=safe, limits=limits).keys[key]
    times = rec.times_in_window(safe)
    assert st.attempts_24h == len(times) == 3
    # the oldest of the last two counting attempts leaves the span
    assert st.attempts_retry_at == times[1] + hp.ATTEMPT_WINDOW_S


# ---------------------------------------------------------------------------
# Wiring (Observe only): engine plan, decider context, overview
# ---------------------------------------------------------------------------


def _content(engine: he.HealEngine) -> dict[str, Any]:
    """The store's content without the write stamp (payload() counts)."""
    data = engine.store.payload()
    return {k: v for k, v in data.items() if k not in ("saved_at", "write_seq")}


def _executed_in_store(
    engine: he.HealEngine, router: str, end: str
) -> hm.RemediationAction:
    a = ended(end, router=router)
    engine.store.actions[a.action_id] = a
    engine.store.loop.terminal_at[a.action_id] = engine.store.now()
    return a


async def test_the_plan_shows_what_the_loop_would_block(world: World) -> None:
    engine = await world.start()
    world.open("inc-1")
    record = world.of("inc-1")
    plan = engine.plan_for(record).to_dict()
    loop = plan["loop"]
    assert loop["blocked_by"] is None and loop["router_phase"] == "closed"
    assert loop["fleet_paused"] is False
    # the record's own key on cooldown: the plan says so, nothing changes
    engine.store.loop.attempts[record.loop_keys[0]] = hp.book_attempt(
        None, LIMITS, engine.store.now()
    )
    before = _content(engine)
    plan = engine.plan_for(record)
    assert "cooling_down" in plan.blockers and plan.executable is False
    assert plan.to_dict()["loop"]["blocked_by"] == "cooling_down"
    assert plan.to_dict()["loop"]["admin_only"] is False  # N8: ends by itself
    assert _content(engine) == before


async def test_a_failed_write_on_record_makes_the_router_phase_open(
    world: World,
) -> None:
    engine = await world.start()
    world.open("inc-1")
    record = world.of("inc-1")
    _executed_in_store(engine, R_of(world), "escalated")
    loop = engine.plan_for(record).to_dict()["loop"]
    assert loop["router_phase"] == "open"
    view_ = engine.escalation()
    assert view_ is not None and view_.counts()["breakers_open"] == 1
    # the decider context sees the derived breaker (stricter than stored)
    ctx = engine.context_for(record)
    assert any(b.state is hm.BreakerState.OPEN for b in ctx.breakers.values())
    assert engine.store.loop.breakers == {}  # never stored


def R_of(world: World) -> str:
    rid = world.engine.router_id_for_entry("e1")  # type: ignore[union-attr]
    assert rid is not None
    return rid


async def test_three_failed_writes_pause_the_fleet_in_engine_and_plan(
    world: World,
) -> None:
    engine = await world.start()
    world.open("inc-1")
    record = world.of("inc-1")
    rid = R_of(world)
    engine.store.set_settings(
        hm.HealSettings(routers={rid: hm.RouterSettings(mode=hm.HealMode.APPROVAL)})
    )
    assert engine.effective_mode(rid) is hm.HealMode.APPROVAL
    for _ in range(3):
        _executed_in_store(engine, rid, "escalated")
    assert engine.store.loop.fleet.paused(engine.store.now()) is False
    assert engine.fleet_paused() is True
    plan = engine.plan_for(record)
    assert "fleet_paused" in plan.blockers
    assert engine.context_for(record).fleet_paused is True
    assert engine.effective_mode(R_of(world)) is hm.HealMode.OBSERVE


async def test_the_overview_shows_escalation_to_admins_only(world: World) -> None:
    engine = await world.start()
    _executed_in_store(engine, R_of(world), "escalated")
    body = hv.overview_body(engine, admin=True, now=T0)
    esc = body["escalation"]
    assert esc["counts"]["breakers_open"] == 1
    assert [i["kind"] for i in esc["items"]] == ["breaker_open", "outcome_needs_admin"]
    json.dumps(body)
    assert "escalation" not in hv.overview_body(engine, admin=False, now=T0)


async def test_a_broken_view_blocks_and_is_counted(world: World, monkeypatch) -> None:
    engine = await world.start()
    world.open("inc-1")
    record = world.of("inc-1")

    def broken(*_a: Any, **_k: Any) -> Any:
        raise he_.EscalationError("x")

    monkeypatch.setattr(he_, "build_view", broken)
    assert engine.escalation() is None
    plan = engine.plan_for(record)
    assert "history_unknown" in plan.blockers
    assert plan.to_dict()["loop"] is None
    assert engine.counters["escalation_failed"] >= 1
    body = hv.overview_body(engine, admin=True, now=T0)
    assert body["escalation"] is None


async def test_module_off_writes_nothing_for_escalation(world: World) -> None:
    engine = await world.start()
    engine.store.set_settings(hm.HealSettings(enabled=False))
    before = engine.store.payload()
    engine.escalation()
    hv.overview_body(engine, admin=True, now=T0)
    assert engine.store.payload()["loop"] == before["loop"]


async def test_n8_a_plan_blocked_by_a_breaker_is_admin_only(world: World) -> None:
    engine = await world.start()
    world.open("inc-1")
    record = world.of("inc-1")
    engine.store.loop.breakers[record.loop_keys[0]] = hm.BreakerRecord(
        state=hm.BreakerState.OPEN, opened_at=engine.store.now(), failures=1
    )
    loop = engine.plan_for(record).to_dict()["loop"]
    assert loop["blocked_by"] == "breaker_open" and loop["admin_only"] is True
    assert loop["retry_in_s"] is None


class _OddMapping(dict):
    def items(self):  # type: ignore[override]
        raise RuntimeError("odd")


async def test_p3_3_an_odd_or_missing_explanation_stays_null(
    world: World,
) -> None:
    """main sent ``explanation: null`` for both; the tab then reads
    'keine Erklärung vom Server'. The loop block lives beside it."""
    engine = await world.start()
    world.open("inc-1")
    record = world.of("inc-1")
    base = engine.plan_for(record)
    for explanation in (None, _OddMapping(a=1), "text"):
        plan = dataclasses.replace(
            base,
            proposal=dataclasses.replace(base.proposal, explanation=explanation),
        )
        body = plan.to_dict()
        assert body["explanation"] is None
        assert body["loop"] is not None and body["loop"]["blocked_by"] is None
        json.dumps(body)
    # a real explanation is sent as before, without the loop inside
    plan = dataclasses.replace(
        base,
        proposal=dataclasses.replace(base.proposal, explanation={"policy": {"a": 1}}),
    )
    body = plan.to_dict()
    assert body["explanation"] == {"policy": {"a": 1}}
    assert body["loop"]["blocked_by"] is None


async def test_p3_4_one_view_per_plan(world: World, monkeypatch) -> None:
    engine = await world.start()
    world.open("inc-1")
    record = world.of("inc-1")
    calls: list[int] = []
    real = he_.build_view

    def counting(*a: Any, **k: Any) -> Any:
        calls.append(1)
        return real(*a, **k)

    monkeypatch.setattr(he_, "build_view", counting)
    engine.plan_for(record)
    assert len(calls) == 1
