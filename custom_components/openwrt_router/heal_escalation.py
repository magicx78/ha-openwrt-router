"""Self-Healing (Phase 7), package I: escalation, breaker, fleet pause.

Pure module (no Home Assistant import, no clock read, no router call, no
store write). Developer document: ``docs/self-healing.md`` §10.4.

It decides from what is already stored - the records (``RemediationAction``)
and the loop state (``LoopState``: breakers, attempts, fleet pause, holds,
the safety-clock time each record ended) - and from nothing else:

* :func:`outcome_of` - what the end of one record means for the loop
  protection: ``counts_as_failure`` (only a WRITING action that reached
  EXECUTING and did not end RESOLVED without interruption; a read-only
  action, a proposal, a rejection, a cancellation never count) and
  ``credited`` (RESOLVED, a write, the call OK, the verification
  ``resolved``: the only success that is the action's own).
* :func:`build_view` - the :class:`EscalationView` at one safety-clock time:
  per loop key (router, action type, component) the breaker phase
  (:class:`BreakerPhase`: ``closed``, ``open``, ``half_open``), the cooldown
  and the attempts in the sliding 24 h span; per router and per playbook the
  worst phase of their keys; the fleet pause; and every item that waits for
  a person (:class:`Escalation`).
* :meth:`EscalationView.verdict` - would one more attempt with some keys be
  blocked, and by what (``breaker_open``, ``fleet_paused``, ``cooling_down``,
  ``max_attempts``; ``heal_policy.loop_verdict`` on the stricter state).
* :func:`acknowledge` - an admin closes a breaker (the only way it closes;
  ``heal_policy.acknowledge_breaker``). :func:`apply_outcome` - the loop
  state after one record's end, for the package that executes (C2). Both
  return new copies; nothing here stores them (1.53.0 is Observe only).

**Derived and stored.** The store holds breakers and the fleet pause only
when someone called ``heal_policy.record_outcome`` - nobody does in 1.53.0,
and a record whose outcome was not booked before a restart (interrupted, or
a damaged ``loop`` section) would leave a breaker closed. So the view
replays the counted failures of the records themselves (in the order they
ended on the safety clock, from the last admin acknowledgement of the key
on) and takes the STRICTER of stored and derived: open if either is open,
paused until the later end. No store format changes; a restart rebuilds the
same view from the same file.

**Time.** Only the ``safe_now`` the caller passes (the safety clock,
docs §5.2) and stored safety times. A breaker never opens or closes by
time: it opens by a counted failure and closes only by an admin. Cooldown,
attempts and the fleet pause end on the safety clock. A record whose end
time is unknown counts as ending now (inside every window, after every
acknowledgement): unknown is never "long ago".

**Half-open** (package I, decided): an admin's acknowledgement closes a
breaker on probation. Until a credited success of that key, the next
counted failure opens it at once, whatever the count (a manual clean
refusal otherwise needs two). It blocks nothing by itself.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final

from . import heal_catalog as hc
from . import heal_policy as hp
from .heal_model import (
    FLEET_HOLD_KEY,
    TIME_MAX,
    ActionState,
    Actor,
    AttemptRecord,
    BreakerRecord,
    BreakerState,
    CallResult,
    FleetPause,
    LoopKey,
    LoopLimits,
    LoopState,
    RemediationAction,
    VerificationResult,
    hold_reason_for,
    never_sent,
)

_LOGGER = logging.getLogger(__name__)

ESCALATION_VERSION: Final = 1
FLEET_WINDOW_S: Final = hp.FLEET_WINDOW_S
ITEMS_MAX: Final = 200  # escalation items in one view (the rest is counted)
FAILURE_IDS_MAX: Final = 10  # action ids named per key / for the fleet
FLEET_FAILURES_REASON: Final = "fleet_failures"  # heal_policy.record_outcome's


class EscalationError(ValueError):
    """Invalid input (never raised for a record that is merely odd)."""


def _fail(what: str) -> EscalationError:
    return EscalationError(f"invalid {what}")


def _safe(value: Any, what: str = "safe_now") -> float:
    """A safety-clock time: a finite number in 0..TIME_MAX, never a bool."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise _fail(what)
    value = float(value)
    if not math.isfinite(value) or not 0.0 <= value <= TIME_MAX:
        raise _fail(what)
    return value


def _stamp(value: Any) -> float | None:
    """A stored safety time, or None when it is missing or odd."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    value = float(value)
    if not math.isfinite(value) or not 0.0 <= value <= TIME_MAX:
        return None
    return value


def _ended(value: Any, safe_now: float) -> float | None:
    """A record's stored end time; None (unknown) when missing, odd or later
    than now - the safety clock never runs backwards, so an end after now
    is a damaged file, never a pause that ends in years (review P3-5)."""
    stamp = _stamp(value)
    return stamp if stamp is not None and stamp <= safe_now else None


# ---------------------------------------------------------------------------
# One record's end
# ---------------------------------------------------------------------------


def writes(action_type: str) -> bool:
    """The action writes to a router. An action the catalog does not know
    counts as a write (the strict reading: it may have changed something)."""
    found = hc.CATALOG.get(action_type)
    return True if found is None else found.writes


def automatic(action: RemediationAction) -> bool:
    """The record ran on Auto-Heal (no admin approved it).

    Read from the history (the truth): manual only when an admin moved it
    WAITING_APPROVAL -> APPROVED. Anything else - the engine's PREFLIGHT ->
    APPROVED, or no approval in the history - is automatic, the stricter
    threshold (``heal_policy.PolicyLimits.auto_failures_to_open``).
    """
    for h in action.history:
        if h.to_state is ActionState.APPROVED:
            return not (
                h.from_state is ActionState.WAITING_APPROVAL and h.actor is Actor.ADMIN
            )
    return True


@dataclass(frozen=True, kw_only=True, slots=True)
class RecordOutcome:
    """What one finished record means for breakers and the fleet pause."""

    action_id: str
    router_id: str
    action_type: str
    playbook_id: str | None
    keys: tuple[LoopKey, ...]
    event: hp.OutcomeEvent | None  # None: open, or never executed
    counts_as_failure: bool
    credited: bool
    automatic: bool
    ended_at: float | None  # safety-clock time it ended (None: unknown)

    def at(self, safe_now: float) -> float:
        """Its end on the safety clock; unknown counts as ``safe_now``."""
        return safe_now if self.ended_at is None else self.ended_at


def outcome_of(
    action: RemediationAction, *, ended_at: float | None = None
) -> RecordOutcome:
    """The meaning of a record's end (``ended_at``: ``loop.terminal_at``).

    ``counts_as_failure``: the record reached EXECUTING, ended, its action
    writes and its event (``heal_policy.outcome_event_for``) is not RESOLVED
    - an interrupted record is UNKNOWN whatever its end; a call that was
    never sent (``heal_model.never_sent``, C2-E P3-2) counts never. A read-only action
    never counts, whatever the incident did (docs §7.3, review 2 NEW-4).
    ``credited``: RESOLVED, not interrupted, a write the catalog knows, the
    call OK and the verification ``resolved`` (``repaired_by_action``, the
    only end that is the action's own success; docs §7.3).
    """
    if type(action) is not RemediationAction:
        raise _fail("action")
    stamp = None if ended_at is None else _safe(ended_at, "ended_at")
    event = hp.outcome_event_for(action)
    found = hc.CATALOG.get(action.action_type)
    counts = (
        event is not None
        and writes(action.action_type)
        and event is not hp.OutcomeEvent.RESOLVED
        and not never_sent(action)
    )
    credited = (
        event is hp.OutcomeEvent.RESOLVED
        and found is not None
        and found.writes
        and action.execution.call_result is CallResult.OK
        and action.verification.result is VerificationResult.RESOLVED
    )
    return RecordOutcome(
        action_id=action.action_id,
        router_id=action.router_id,
        action_type=action.action_type,
        playbook_id=action.playbook_id,
        keys=tuple(action.loop_keys),
        event=event,
        counts_as_failure=counts,
        credited=credited,
        automatic=automatic(action),
        ended_at=stamp,
    )


# ---------------------------------------------------------------------------
# Breakers per key
# ---------------------------------------------------------------------------


class BreakerPhase(StrEnum):
    """Phase of a breaker as the view sees it (never stored)."""

    CLOSED = "closed"
    OPEN = "open"  # blocks every attempt of the key; only an admin closes it
    HALF_OPEN = "half_open"  # closed by an admin, on probation


_PHASE_RANK: Final[Mapping[BreakerPhase, int]] = MappingProxyType(
    {BreakerPhase.CLOSED: 0, BreakerPhase.HALF_OPEN: 1, BreakerPhase.OPEN: 2}
)


def worst(phases: Iterable[BreakerPhase]) -> BreakerPhase:
    """The strictest phase (open over half-open over closed)."""
    out = BreakerPhase.CLOSED
    for phase in phases:
        if _PHASE_RANK[phase] > _PHASE_RANK[out]:
            out = phase
    return out


@dataclass(frozen=True, kw_only=True, slots=True)
class KeyState:
    """Breaker, cooldown and attempts of one loop key at ``safe_now``."""

    key: LoopKey
    phase: BreakerPhase
    failures: int  # counted failures since the last acknowledgement
    opened_at: float | None
    reason: str | None  # ``outcome_<event>`` of the opening failure
    acknowledged_at: float | None
    stored_open: bool
    derived_open: bool
    failure_ids: tuple[str, ...]  # records counted since the acknowledgement
    cooling_until: float | None  # a running cooldown ends then
    attempts_24h: int
    attempts_retry_at: float | None  # max attempts used: free again then
    # a counted failure since the acknowledgement has no known end time: an
    # acknowledgement cannot clear it (it counts as now), only a fixed file
    end_unknown: bool = False


def _replay(
    outcomes: Iterable[RecordOutcome],
    *,
    acknowledged_at: float | None,
    safe_now: float,
    policy: hp.PolicyLimits,
) -> tuple[BreakerPhase, int, float | None, str | None, tuple[str, ...], bool]:
    """The phase one key's records give, replayed in the order they ended.

    Only ends at or after the last acknowledgement count (an unknown end
    counts as now). At the same end time a failure comes before a success
    (review of PR #91, P3-2: the strict side, never the id's chance).
    Returns (phase, failures, opened_at, reason, ids, end_unknown).
    """
    phase = BreakerPhase.CLOSED if acknowledged_at is None else BreakerPhase.HALF_OPEN
    failures = 0
    opened_at: float | None = None
    reason: str | None = None
    ids: list[str] = []
    end_unknown = False
    for o in sorted(outcomes, key=lambda o: (o.at(safe_now), o.credited, o.action_id)):
        when = o.at(safe_now)
        if acknowledged_at is not None and when < acknowledged_at:
            continue  # the admin saw it and closed the breaker
        if o.credited:
            if phase is BreakerPhase.HALF_OPEN and o.ended_at is not None:
                phase = BreakerPhase.CLOSED  # probation passed
            continue
        if not o.counts_as_failure or o.event is None:
            continue
        failures = min(failures + 1, 1000)
        ids.append(o.action_id)
        end_unknown = end_unknown or o.ended_at is None
        if phase is BreakerPhase.OPEN:
            continue
        threshold = (
            policy.auto_failures_to_open
            if o.automatic
            else policy.manual_failures_to_open
        )
        if (
            phase is BreakerPhase.HALF_OPEN
            or hp.opens_at_once(o.event)
            or failures >= threshold
        ):
            phase = BreakerPhase.OPEN
            opened_at = when
            reason = f"outcome_{o.event.value}"
    return (
        phase,
        failures,
        opened_at,
        reason,
        tuple(ids[-FAILURE_IDS_MAX:]),
        end_unknown,
    )


def key_state(
    key: LoopKey,
    *,
    stored: BreakerRecord | None,
    attempt: AttemptRecord | None,
    outcomes: Iterable[RecordOutcome],
    limits: LoopLimits,
    safe_now: float,
    policy: hp.PolicyLimits = hp.DEFAULT_POLICY_LIMITS,
) -> KeyState:
    """The state of one key: the stricter of stored and derived breaker,
    the stored cooldown and attempts on the safety clock."""
    safe = _safe(safe_now)
    ack = None if stored is None else stored.acknowledged_at
    phase, failures, opened_at, reason, ids, end_unknown = _replay(
        outcomes, acknowledged_at=ack, safe_now=safe, policy=policy
    )
    derived_open = phase is BreakerPhase.OPEN
    stored_open = stored is not None and stored.state is BreakerState.OPEN
    if stored is not None:
        if stored_open:
            phase = BreakerPhase.OPEN
            opened_at, reason = stored.opened_at, stored.reason
        failures = max(failures, stored.failures)
    cooling: float | None = None
    used = 0
    retry: float | None = None
    if attempt is not None:
        if attempt.cooldown_until is not None and safe < attempt.cooldown_until:
            cooling = attempt.cooldown_until
        times = attempt.times_in_window(safe)
        used = len(times)
        n = limits.max_attempts_24h
        if used >= n:
            retry = times[used - n] + hp.ATTEMPT_WINDOW_S
    return KeyState(
        key=key,
        phase=phase,
        failures=failures,
        opened_at=opened_at,
        reason=reason,
        acknowledged_at=ack,
        stored_open=stored_open,
        derived_open=derived_open,
        failure_ids=ids,
        cooling_until=cooling,
        attempts_24h=used,
        attempts_retry_at=retry,
        end_unknown=derived_open and end_unknown,
    )


# ---------------------------------------------------------------------------
# Fleet pause
# ---------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True, slots=True)
class FleetState:
    """The fleet pause at ``safe_now``: the stricter of stored and derived."""

    paused: bool
    paused_until: float | None  # None while paused: no known end
    since: float | None
    reason: str | None
    stored_paused: bool
    derived_paused: bool
    failures_24h: int  # counted failures in the 24 h span ending now
    threshold: int
    failure_ids: tuple[str, ...]
    # the pause in force rests on a failure without a known end time: it
    # never ends by itself (review of PR #91, P3-1 / P3-5)
    end_unknown: bool = False


def _derived_pause(
    times: list[float], limits: LoopLimits
) -> tuple[float | None, float | None]:
    """(until, since) of the latest pause the sorted failure times give.

    ``fleet_failure_threshold`` failures within one 24 h span pause for
    ``fleet_pause_s`` from the failure that completed them - exactly
    ``heal_policy.record_outcome`` (window ``t_now - t < 24 h``).
    """
    n = limits.fleet_failure_threshold
    until: float | None = None
    since: float | None = None
    for i in range(n - 1, len(times)):
        if times[i] - times[i - n + 1] < FLEET_WINDOW_S:
            end = min(times[i] + limits.fleet_pause_s, TIME_MAX)
            if until is None or end > until:
                until, since = end, times[i]
    return until, since


def fleet_state(
    stored: FleetPause,
    outcomes: Iterable[RecordOutcome],
    *,
    limits: LoopLimits,
    safe_now: float,
) -> FleetState:
    """The fleet pause: stored (store loss, ``record_outcome``) or derived
    from the counted failures of every router; the later end wins."""
    safe = _safe(safe_now)
    failed = sorted(
        (o for o in outcomes if o.counts_as_failure),
        key=lambda o: (o.at(safe), o.action_id),
    )
    until, since = _derived_pause([o.at(safe) for o in failed], limits)
    derived = until is not None and safe < until
    stored_paused = stored.paused(safe)
    window = [o for o in failed if o.at(safe) > safe - FLEET_WINDOW_S]
    paused_until: float | None = None
    reason: str | None = None
    start: float | None = None
    if stored_paused:
        paused_until, reason, start = stored.paused_until, stored.reason, stored.since
    end_unknown = False
    if derived and (paused_until is None or until > paused_until):  # type: ignore[operator]
        paused_until, reason, start = until, FLEET_FAILURES_REASON, since
        # an unknown end counts as now, so such a pause moves with the
        # clock and never ends: no end to show, only an admin helps
        end_unknown = any(o.ended_at is None for o in failed)
        if end_unknown:
            paused_until = None
    return FleetState(
        paused=stored_paused or derived,
        paused_until=paused_until,
        since=start,
        reason=reason,
        stored_paused=stored_paused,
        derived_paused=derived,
        failures_24h=len(window),
        threshold=limits.fleet_failure_threshold,
        failure_ids=tuple(o.action_id for o in window)[-FAILURE_IDS_MAX:],
        end_unknown=end_unknown,
    )


# ---------------------------------------------------------------------------
# Escalation to a person
# ---------------------------------------------------------------------------


class EscalationKind(StrEnum):
    """What waits for a person (or for time)."""

    BREAKER_OPEN = "breaker_open"  # only an admin closes it
    OUTCOME_NEEDS_ADMIN = "outcome_needs_admin"  # an end that holds its router
    ROUTER_HELD = "router_held"
    FLEET_HELD = "fleet_held"
    FLEET_PAUSED = "fleet_paused"  # ends on the safety clock


_KIND_ORDER: Final[Mapping[EscalationKind, int]] = MappingProxyType(
    {kind: i for i, kind in enumerate(EscalationKind)}
)


@dataclass(frozen=True, kw_only=True, slots=True)
class Escalation:
    """One item for a person: ids and codes only, safety-clock times."""

    kind: EscalationKind
    reason: str | None
    router_id: str | None = None  # None: the whole fleet
    action_id: str | None = None
    key: LoopKey | None = None
    since: float | None = None
    until: float | None = None  # None: only an admin ends it
    admin_only: bool = True

    def sort_key(self) -> tuple[Any, ...]:
        """Kind, router, key, action (deterministic)."""
        return (
            _KIND_ORDER[self.kind],
            self.router_id or "",
            self.key or ("", "", ""),
            self.action_id or "",
        )

    def to_dict(self, safe_now: float) -> dict[str, Any]:
        """JSON form: codes, ids, seconds (no wall time)."""
        return {
            "kind": self.kind.value,
            "cause": self.reason,
            "router_id": self.router_id,
            "action_id": self.action_id,
            "action_type": None if self.key is None else self.key[1],
            "component": None if self.key is None else self.key[2],
            "since_s_ago": None
            if self.since is None
            else max(0, round(safe_now - self.since)),
            "remaining_s": None
            if self.until is None
            else max(0, round(self.until - safe_now)),
            "admin_only": self.admin_only,
        }


# ---------------------------------------------------------------------------
# The view
# ---------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True, slots=True)
class EscalationView:
    """Everything package I decides, at one safety-clock time (read only)."""

    safe_now: float
    limits: LoopLimits
    keys: Mapping[LoopKey, KeyState]
    attempts: Mapping[LoopKey, AttemptRecord]
    routers: Mapping[str, BreakerPhase]
    playbooks: Mapping[tuple[str, str], BreakerPhase]
    fleet: FleetState
    items: tuple[Escalation, ...]
    items_dropped: int = 0

    def phase(self, key: LoopKey) -> BreakerPhase:
        """The breaker phase of a key (no record: closed)."""
        state = self.keys.get(key)
        return BreakerPhase.CLOSED if state is None else state.phase

    def router_phase(self, router_id: str) -> BreakerPhase:
        """The worst phase of a router's keys."""
        return self.routers.get(router_id, BreakerPhase.CLOSED)

    def effective_breakers(
        self, router_id: str | None = None
    ) -> dict[LoopKey, BreakerRecord]:
        """Breaker records the policy can read: an OPEN record for every key
        that is open stored or derived, closed ones otherwise (never laxer
        than the store)."""
        out: dict[LoopKey, BreakerRecord] = {}
        for key, st in self.keys.items():
            if router_id is not None and key[0] != router_id:
                continue
            is_open = st.phase is BreakerPhase.OPEN
            out[key] = BreakerRecord(
                state=BreakerState.OPEN if is_open else BreakerState.CLOSED,
                opened_at=st.opened_at if is_open else None,
                reason=st.reason if is_open else None,
                failures=st.failures,
                acknowledged_at=st.acknowledged_at,
            )
        return out

    def fleet_pause(self) -> FleetPause:
        """The fleet pause in the policy's type (the stricter one)."""
        if not self.fleet.paused:
            return FleetPause()
        return FleetPause(
            # no known end: in force until an admin acts (never laxer)
            paused_until=TIME_MAX
            if self.fleet.paused_until is None
            else self.fleet.paused_until,
            since=self.fleet.since,
            reason=self.fleet.reason,
        )

    def verdict(self, keys: Iterable[LoopKey]) -> hp.LoopVerdict:
        """Would one more attempt with ``keys`` be blocked now, and by what
        (``heal_policy.loop_verdict`` on the stricter state)."""
        return hp.loop_verdict(
            tuple(keys),
            attempts=self.attempts,
            breakers=self.effective_breakers(),
            fleet=self.fleet_pause(),
            limits=self.limits,
            safe_now=self.safe_now,
        )

    def counts(self) -> dict[str, int]:
        """Numbers for an overview."""
        phases = [s.phase for s in self.keys.values()]
        return {
            "breakers_open": phases.count(BreakerPhase.OPEN),
            "breakers_half_open": phases.count(BreakerPhase.HALF_OPEN),
            "keys_cooling_down": sum(
                1 for s in self.keys.values() if s.cooling_until is not None
            ),
            "fleet_failures_24h": self.fleet.failures_24h,
            "items": len(self.items) + self.items_dropped,
            "admin_only": sum(1 for i in self.items if i.admin_only),
        }

    def to_dict(self, router_id: str | None = None) -> dict[str, Any]:
        """JSON form (codes, ids, counts, seconds; no wall time).
        ``router_id``: only its keys and items (fleet items stay)."""
        safe = self.safe_now
        fleet = self.fleet
        return {
            "v": ESCALATION_VERSION,
            "counts": self.counts(),
            "fleet": {
                "paused": fleet.paused,
                "cause": fleet.reason if fleet.paused else None,
                "remaining_s": None
                if not fleet.paused or fleet.paused_until is None
                else max(0, round(fleet.paused_until - safe)),
                "derived_from_records": fleet.derived_paused
                and not fleet.stored_paused,
                "end_unknown": fleet.end_unknown,
                "failures_24h": fleet.failures_24h,
                "threshold": fleet.threshold,
            },
            "routers": {
                rid: phase.value
                for rid, phase in sorted(self.routers.items())
                if router_id is None or rid == router_id
            },
            "playbooks": [
                {"router_id": rid, "playbook_id": pb, "phase": phase.value}
                for (rid, pb), phase in sorted(self.playbooks.items())
                if router_id is None or rid == router_id
            ],
            "keys": [
                {
                    "router_id": st.key[0],
                    "action_type": st.key[1],
                    "component": st.key[2],
                    "phase": st.phase.value,
                    "failures": st.failures,
                    "cause": st.reason,
                    "derived_from_records": st.derived_open and not st.stored_open,
                    "acknowledged": st.acknowledged_at is not None,
                    "end_unknown": st.end_unknown,
                    "cooldown_remaining_s": None
                    if st.cooling_until is None
                    else max(0, round(st.cooling_until - safe)),
                    "attempts_24h": st.attempts_24h,
                    "attempts_free_in_s": None
                    if st.attempts_retry_at is None
                    else max(0, round(st.attempts_retry_at - safe)),
                }
                for key, st in sorted(self.keys.items())
                if router_id is None or key[0] == router_id
            ],
            "items": [
                i.to_dict(safe)
                for i in self.items
                if router_id is None or i.router_id in (router_id, None)
            ],
            "items_dropped": self.items_dropped,
        }


def build_view(
    actions: Iterable[RemediationAction],
    loop: LoopState,
    limits: LoopLimits,
    *,
    safe_now: float,
    policy: hp.PolicyLimits = hp.DEFAULT_POLICY_LIMITS,
) -> EscalationView:
    """The view at ``safe_now`` from stored records and loop state only.

    Reads; never changes ``actions`` or ``loop`` (frozen records; the maps
    are copied).
    """
    safe = _safe(safe_now)
    if not isinstance(loop, LoopState):
        raise _fail("loop")
    if not isinstance(limits, LoopLimits):
        raise _fail("limits")
    if type(policy) is not hp.PolicyLimits:
        raise _fail("policy")
    records = list(actions)
    if any(type(a) is not RemediationAction for a in records):
        raise _fail("actions")
    outcomes = sorted(
        (
            outcome_of(a, ended_at=_ended(loop.terminal_at.get(a.action_id), safe))
            for a in records
            if a.is_terminal and a.entered_executing
        ),
        key=lambda o: o.action_id,
    )
    per_key: dict[LoopKey, list[RecordOutcome]] = {}
    for o in outcomes:
        for key in o.keys:
            per_key.setdefault(key, []).append(o)
    attempts = dict(loop.attempts)
    breakers = dict(loop.breakers)
    keys: dict[LoopKey, KeyState] = {
        key: key_state(
            key,
            stored=breakers.get(key),
            attempt=attempts.get(key),
            outcomes=per_key.get(key, ()),
            limits=limits,
            safe_now=safe,
            policy=policy,
        )
        for key in sorted({*per_key, *breakers, *attempts})
    }
    routers: dict[str, BreakerPhase] = {}
    for key, st in keys.items():
        routers[key[0]] = worst((routers.get(key[0], BreakerPhase.CLOSED), st.phase))
    playbooks: dict[tuple[str, str], BreakerPhase] = {}
    for o in outcomes:
        if o.playbook_id is not None:
            slot = (o.router_id, o.playbook_id)
            playbooks[slot] = worst(
                (
                    playbooks.get(slot, BreakerPhase.CLOSED),
                    *(keys[k].phase for k in o.keys),
                )
            )
    fleet = fleet_state(loop.fleet, outcomes, limits=limits, safe_now=safe)
    items = sorted(_items(records, loop, keys, fleet, safe), key=Escalation.sort_key)
    return EscalationView(
        safe_now=safe,
        limits=limits,
        keys=MappingProxyType(keys),
        attempts=MappingProxyType(attempts),
        routers=MappingProxyType(routers),
        playbooks=MappingProxyType(playbooks),
        fleet=fleet,
        items=tuple(items[:ITEMS_MAX]),
        items_dropped=max(0, len(items) - ITEMS_MAX),
    )


def _items(
    records: list[RemediationAction],
    loop: LoopState,
    keys: Mapping[LoopKey, KeyState],
    fleet: FleetState,
    safe: float,
) -> list[Escalation]:
    """Every item that waits for a person (or for time)."""
    items: list[Escalation] = [
        Escalation(
            kind=EscalationKind.BREAKER_OPEN,
            reason=st.reason,
            router_id=key[0],
            key=key,
            since=st.opened_at,
            action_id=st.failure_ids[-1] if st.failure_ids else None,
        )
        for key, st in keys.items()
        if st.phase is BreakerPhase.OPEN
    ]
    for a in records:
        if not a.is_terminal or a.flags.hold_released:
            continue
        held = hold_reason_for(a)
        if held is not None:
            items.append(
                Escalation(
                    kind=EscalationKind.OUTCOME_NEEDS_ADMIN,
                    reason=held.value,
                    router_id=a.router_id,
                    action_id=a.action_id,
                    since=_ended(loop.terminal_at.get(a.action_id), safe),
                )
            )
    for hold_key, hold in loop.holds.items():
        if not hold.active(safe):
            continue
        fleet_wide = hold_key == FLEET_HOLD_KEY or hold.router_id is None
        items.append(
            Escalation(
                kind=EscalationKind.FLEET_HELD
                if fleet_wide
                else EscalationKind.ROUTER_HELD,
                reason=hold.reason.value,
                router_id=None if fleet_wide else hold.router_id,
                action_id=hold.action_id,
                since=hold.since,
                until=hold.until,
                admin_only=hold.until is None,
            )
        )
    if fleet.paused:
        items.append(
            Escalation(
                kind=EscalationKind.FLEET_PAUSED,
                reason=fleet.reason,
                since=fleet.since,
                until=fleet.paused_until,
                admin_only=fleet.paused_until is None,
            )
        )
    return items


# ---------------------------------------------------------------------------
# What an admin and the executing package do (pure; nothing stores it here)
# ---------------------------------------------------------------------------


def acknowledge(
    breakers: Mapping[LoopKey, BreakerRecord],
    key: LoopKey,
    *,
    actor: Actor,
    safe_now: float,
) -> dict[LoopKey, BreakerRecord]:
    """The breakers after an admin closed ``key`` (only an admin can).

    A key only the records show open has no stored record yet: it gets a
    closed one whose ``acknowledged_at`` makes the view ignore every failure
    that ended before it. A failure without a known end time counts as now
    and so is never before an acknowledgement: it keeps the key open. The
    store stamps every finished record with its end time on the safety
    clock, so only a damaged or hand-edited file has such a failure.
    Returns a new map; the old one is unchanged.
    """
    if actor is not Actor.ADMIN:
        raise _fail("actor")
    safe = _safe(safe_now)
    out = dict(breakers)
    out[key] = hp.acknowledge_breaker(
        breakers.get(key) or BreakerRecord(), actor=actor, safe_now=safe
    )
    return out


def apply_outcome(
    action: RemediationAction,
    *,
    actions: Iterable[RemediationAction],
    loop: LoopState,
    limits: LoopLimits,
    safe_now: float,
    policy: hp.PolicyLimits = hp.DEFAULT_POLICY_LIMITS,
) -> hp.OutcomeUpdate | None:
    """The loop state after ``action`` ended at ``safe_now`` (None: nothing
    to book).

    For the package that executes (C2): only a counted failure or a
    credited success goes to ``heal_policy.record_outcome``; a read-only
    action, a record that never executed or is still open books nothing. A
    key on probation (half-open) opens at the first counted failure (the
    automatic threshold). ``actions``: the other records (for the phases).
    """
    safe = _safe(safe_now)
    o = outcome_of(action, ended_at=safe)
    if o.event is None or not (o.counts_as_failure or o.credited):
        return None
    others = [a for a in actions if a.action_id != action.action_id]
    view = build_view(others, loop, limits, safe_now=safe, policy=policy)
    half_open = any(view.phase(k) is BreakerPhase.HALF_OPEN for k in o.keys)
    return hp.record_outcome(
        o.keys,
        hp.OutcomeEvent.RESOLVED if o.credited else o.event,
        automatic=o.automatic or half_open,
        attempts=loop.attempts,
        breakers=loop.breakers,
        fleet=loop.fleet,
        limits=limits,
        safe_now=safe,
        policy=policy,
    )
