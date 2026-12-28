"""Self-Healing (Phase 7), package C1: the engine skeleton (Observe only).

Developer document: ``docs/self-healing.md`` §2 (module layout), §5.2
(safety clock), §9 (decision), §11 (routes) and §15 (package C1).

**What it does.** One engine per HA instance, created with the first loaded
router entry while the fleet switch ``self_healing_enabled`` is on (the
default) and stopped with the last one (the lifecycle of the Time Machine
engine, ``tm_engine``). At start it loads ``heal_store`` (which applies the
restart rule before anything else: an interrupted action becomes "unknown,
needs verification" and is never executed), then listens to the incident
announcements of Network Intelligence (``EVENT_INCIDENT``, roots only, after
NI's settle time) with a ``@callback`` receiver, and ticks every
``TICK_S`` (5 minutes) to read the safety clock, prune and reconcile.

**The event is a trigger only.** Anyone inside HA can fire
``EVENT_INCIDENT`` (an automation, another integration); the REST and
WebSocket APIs fire with origin remote, which the engine ignores. Of a
local event only the incident id is used: state, routers, type and cause
are read from Network Intelligence's own incident. NI not loaded, or the
incident unknown to NI: nothing happens (counted). A new record needs NI's
own record that it announced the incident for its current open period
(``NetIntelligence.announced_reopen_count``); records close only when NI
shows the incident resolved, ignored, gone or a silent child.

An announced root incident on exactly one router that is in the engine,
enabled and LOADED (``ConfigEntryState``) with a router id becomes one
record per open period (``RemediationAction.new``, action
``observe.evaluate``, no router call) through ``SelfHealingStore.add``:
dedupe and limits are the store's job, refusals are counted here, never
raised. NI announces an incident once per open period and deferred
incidents live in memory only, so the start, every added router and every
tick also adopt announced roots without a record (at most
``RECONCILE_MAX`` per run, same path and guards). The record then moves
through the read-only part of the state machine only:

* DETECTED -> ANALYZED with the cause as Network Intelligence reported it
  (code, status, level, confidence, source families; never recomputed);
* ANALYZED -> PROPOSED with the outcome of the decision interface
  (:class:`HealDecider`). The default (:class:`ObserveOnlyDecider`)
  proposes nothing executable: ``insufficient_evidence`` with an
  unassessed risk. The engine clamps any decider: an incident whose cause
  is neither confirmed nor backed by two source families (time or a single
  indicator only) is ``insufficient_evidence``; with the write path closed
  nothing is executable (``no_write_path``). C2-D2 opens it for the
  dnsmasq restart on the admin approval path only.

On its own the engine never goes past PROPOSED: PREFLIGHT, approval and
the one router call happen only through the admin entry points of the
approval path (C2-D1/D2), never automatically; no HA service, no entity,
no bus event. A record
whose incident resolves (NI shows it resolved, ignored, gone or
re-parented as a child) is closed DETECTED /
ANALYZED / PROPOSED -> CANCELLED by the engine with the wall time at which
the engine saw it. Holds and the fleet pause of the store are respected
(the effective mode stays Observe) and shown (``heal_views``).

**Performance.** Event driven plus one tick every 5 minutes; reads only
memory (NI's incidents, the core's registry); store writes are the store's
delayed writes. No coordinator listener, no refresh, no poll.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import ipaddress
import logging
import math
import re
import time
from collections import OrderedDict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, fields, replace
from datetime import datetime, timedelta
from functools import partial
from types import MappingProxyType
from typing import Any, Final, Protocol, runtime_checkable

from homeassistant.config_entries import SOURCE_IGNORE, ConfigEntryState
from homeassistant.core import Event, EventOrigin, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later, async_track_time_interval

from . import heal_auto as ha
from . import heal_catalog as hc
from . import heal_config_link as hcl
from . import heal_escalation as hx
from . import heal_executor as hexe
from . import heal_playbooks as hb
from . import heal_policy as hp
from . import heal_preflight as hpf
from . import heal_verify as hv
from .const import (
    CONF_HOST,
    DATA_SELF_HEALING_ENGINE,
    DOMAIN,
    EVENT_INCIDENT,
    OPTION_SELF_HEALING_ENABLED,
    is_switch_entry,
)
from .core_models import (
    FLEET_ROUTER_ID,
    ROUTER_ID_PREFIX,
    ActionClass,
    ActorKind,
    BackupReason,
    CapabilityState,
    DecisionState,
    EventResult,
    RateLimit,
    Severity,
    is_valid_id,
)
from .core_models import Actor as CoreActor
from .dhcp_health import DnsDependency
from .heal_journal import (
    AUDIT_ADMIN_REFUSED,
    AUDIT_ADMIN_STEP,
    AUDIT_APPROVAL_REPEATED,
    AUDIT_CONSUMED_UNUSED,
    HealJournal,
    device_id_for_entry,
)
from .heal_model import (
    BACKUP_FAILED,
    BACKUP_NOT_AVAILABLE,
    IN_FLIGHT_STATES,
    LOCKING_STATES,
    ROUTER_COMPONENT,
    TERMINAL_STATES,
    TIME_MAX,
    ActionState,
    Actor,
    AllowEntry,
    Approval,
    ApprovalStatus,
    AttemptRecord,
    BackupRef,
    BreakerRecord,
    BreakerState,
    CallResult,
    Cause,
    CauseLevel,
    CauseStatus,
    Change,
    Check,
    CheckOutcome,
    Decision,
    DecisionOutcome,
    Factor,
    HealMode,
    HealModelError,
    HealSettings,
    Impact,
    LoopKey,
    RemediationAction,
    Risk,
    RiskClass,
    RouterHold,
    VerifyState,
    component_dedupe_id,
    component_ref,
    incident_dedupe_id,
    never_sent,
)
from .heal_store import HealStoreError, LoadResult, SelfHealingStore

_LOGGER = logging.getLogger(__name__)

MODULE: Final = "self_healing"
# The safety clock must be read at least every 5 minutes while HA runs
# (docs §5.2): a longer gap is capped at 900 s per observation.
TICK_S: Final = 300.0
# The one action type of this package: evaluate existing data (catalog
# row ``observe.evaluate``, design §7: no router call, Risk 0 by nature;
# the record still carries the decider's risk, unassessed by default).
OBSERVE_ACTION: Final = "observe.evaluate"
# C2-D2 opens the write path (plan 2026-12-06 C2): only ``service.restart``
# of dnsmasq, only for a router an admin set to Approval, only with one
# approval per execution. Every router stays in Observe after the update
# (E1), and in this build nothing outside Python code in HA's own process
# reaches the entry points (the routes come with C2-E).
WRITE_PATH_AVAILABLE: Final = True
# The delivery latch of the write path (C2 release gate): while False, every
# admin entry point (mode, preflight, approve, reject/cancel/escalate, hold
# release) refuses with ``write_path_not_released`` before it reads or
# writes anything, and the gate right before a router call stops it too.
# A code constant on purpose: no option, route or user can flip it at
# runtime. It is switched on only after the hardware acceptance and only
# with the user's explicit approval (plan 2026-12-06 C2, status header).
WRITE_PATH_RELEASED: Final = False
# The second latch, only for repairs nobody is asked about (docs section 19):
# the automatic runs with BOTH latches open and a router an admin set to
# Auto-Heal. While it is False the automatic only keeps a dry-run log (memory
# only, no router call) and Auto-Heal cannot be set. A code constant like the
# one above; opening it needs its own acceptance and the user's explicit yes.
AUTO_HEAL_RELEASED: Final = False
# The routers whose owner agreed to a supervised first run (docs section 19.2),
# as the SHA-256 of their config entry id (random, so it names nobody). For
# them, and only for them, both latches count as open. Their mode stays Observe
# until an admin changes it. A code constant like the latches.
HEAL_TRIAL: Final = frozenset(
    {"e691ea90a06d4b9371f557b68ed4a881b69fd9b4b0352259775f5555376bfdc1"}
)

# C2-I: the services whose own observed restart incident counts as more than
# a link in time (``temporal_only = False``). Only Playbook A's dnsmasq; a
# later playbook adds its service here on purpose.
OBSERVED_RESTART_SERVICES: Final[frozenset[str]] = frozenset({"dnsmasq"})
# The verification after a call (C2-D2): judged on the tick; a record that
# has no final result this long after its start ends as "needs a person".
VERIFY_OVERDUE_S: Final = (
    hv.VERIFY_MAX_WAIT_S + hv.VERIFY_LATE_CLEAR_EXTRA_S + 2 * TICK_S
)
# The tick does not meet the end of the window: a result that can still
# change becomes final only on evidence taken by the end and judged at or
# after it (heal_verify, AFTER_MAX_AGE_S 180 s). So when the end falls
# before the next tick, one judgement is planned this long before the end
# (its snapshot is kept in memory) and one this long after it.
VERIFY_END_LEAD_S: Final = 60
VERIFY_END_LAG_S: Final = 30
# Deferred root incidents (the store returned the router's open record):
# retried when that record closes or on the tick; the oldest drop first.
PENDING_MAX: Final = 200
# Announced root incidents without a record that one start or one tick
# turns into records (the rest follow on the next ticks).
RECONCILE_MAX: Final = 20
# Longest incident id taken from an event (NI's ids are ``inc-N``).
INCIDENT_ID_MAX: Final = 64
# Independent source families a hypothesis needs (design §9, NI's
# ``LIKELY_FAMILIES``): fewer is time or one indicator only.
EVIDENCE_FAMILIES_MIN: Final = 2
# Deferred incidents the reconcile need not look at again while their
# router's slot holder is unchanged (package X, c); the oldest drop first.
SKIP_MEMO_MAX: Final = 1000
# Open periods whose store-level dedupe was counted once (package X, b).
DEDUPE_SEEN_MAX: Final = 1000
# Incident ids unknown to NI that were counted once (review of PR #81).
UNKNOWN_SEEN_MAX: Final = 1000
# States of another record that mean a repair runs on the router now.
_BUSY_STATES: Final = IN_FLIGHT_STATES | LOCKING_STATES
# Record params that only tie an observe record to its incident period
# (``observe.evaluate`` itself takes none): incident id and first seen.
_BOOKKEEPING_PARAMS: Final = frozenset({"incident", "first_seen"})
# A provider's candidate: action and params within these bounds.
_CANDIDATE_ACTION_MAX: Final = 64
_CANDIDATE_PARAMS_MAX: Final = 8
_CANDIDATE_VALUE_MAX: Final = 64
_PARAM_KEY_RE: Final = re.compile(r"[a-z][a-z0-9_]{0,47}")
_PLAYBOOK_RE: Final = re.compile(r"[a-z][a-z0-9_.]{0,63}")
_PLAYBOOK_VERSION_MAX: Final = 1000
# Bounds of the explanation in a plan (plain JSON only).
_EXPLAIN_DEPTH: Final = 6
_EXPLAIN_ITEMS: Final = 64
_EXPLAIN_STR: Final = 256
# States the engine may close itself (engine-actor edges to CANCELLED that
# need no approval context): the planning part of this package.
_CLOSABLE: Final = frozenset(
    {ActionState.DETECTED, ActionState.ANALYZED, ActionState.PROPOSED}
)
# Event states that make the engine look at an incident (a trigger only).
_EVENT_STATES: Final = frozenset({"opened", "reopened", "resolved"})
_ACTIVE_STATUS: Final = "active"
# Security Center finding states that count as open (package K1; the same
# set as heal_preflight's security fact)
_SC_OPEN: Final = frozenset({"open", "confirmed"})
# NI incident status -> the reason its records close with
_CLOSED_STATUS: Final[Mapping[str, str]] = {
    "resolved": "incident_cleared",
    "ignored": "incident_ignored",
}

# Engine-side blocker codes of a plan (``plan_for``), always codes.
BLOCK_NO_WRITE_PATH: Final = "no_write_path"
BLOCK_NOT_RELEASED: Final = "write_path_not_released"
BLOCK_MODE_OBSERVE: Final = "mode_observe"
BLOCK_ROUTER_HELD: Final = "router_held"
BLOCK_FLEET_PAUSED: Final = "fleet_paused"
BLOCK_MODULE_DISABLED: Final = "module_disabled"
BLOCK_IN_MAINTENANCE: Final = "in_maintenance"
# the only token type an admin step accepts (C2-E, E5): a refresh token of a
# browser or app login; a long-lived access token never approves or decides
TOKEN_TYPE_SESSION: Final = "normal"
TOKEN_TYPE_NOT_ALLOWED: Final = "token_type_not_allowed"
BLOCK_IDENTITY: Final = "identity_not_confirmed"
BLOCK_ROUTER_NOT_LOADED: Final = "router_not_loaded"
BLOCK_EVIDENCE: Final = "insufficient_evidence_sources"
BLOCK_NOT_EXECUTABLE: Final = "nothing_executable"
# 1.59.10: why a playbook has no candidate when the outside of the router is
# not measured (its cause stays unknown, docs 18.13): network diagnostics run
# but have no fresh measurement of the internet yet (the first periodic round
# comes one interval after the start), or the module does not run at all
BLOCK_NETDIAG_PENDING: Final = "netdiag_not_measured"
BLOCK_NETDIAG_OFF: Final = "netdiag_not_running"
BLOCK_NOT_PLANNING: Final = "not_in_planning"
# package I: the loop state cannot be read (never "nothing blocks")
BLOCK_HISTORY_UNKNOWN: Final = "history_unknown"
# review P2-1 of the disabled-neighbour fix (docs 18.10): the neighbours to
# confirm are no longer exactly the set the admin confirmed (in the last
# preflight facts, unknown there, or live right before the call)
NEIGHBOURS_CHANGED: Final = "neighbours_changed"
# second review P2-2: right before the call a neighbour blocks (a fresh
# poll names the router, a passing state, loaded without data, ...); the
# record ends ``call_not_sent_neighbour_blocks``
NEIGHBOUR_BLOCKS_CALL: Final = "neighbour_blocks"

_COUNTERS: Final = (
    "incidents_seen",
    "records_created",
    "deduplicated",
    "deferred",
    "refused_capacity",
    "refused_invalid",
    "skipped_child",
    "skipped_no_single_router",
    "skipped_router_not_loaded",
    "skipped_router_disabled",
    "skipped_no_router_id",
    "skipped_module_disabled",
    "skipped_bad_event",
    "skipped_remote_event",
    "skipped_ni_unavailable",
    "skipped_unknown_incident",
    "skipped_not_announced",
    "reconciled",
    "analyzed",
    "proposed",
    "closed",
    "decider_failed",
    "decision_clamped",
    "decision_tampered",
    "ticks",
    "errors",
    "escalation_failed",
    # C2-D1: the approval path
    "flow_refused",
    "audit_refusal_failed",
    "flow_cancelled",
    "consumed_unused",
    "router_calls",
    "auto_started",
    # C2-D2: the verification after a call
    "verify_runs",
    "verify_ended",
    "verify_end_failed",
    "verify_errors",
)


# --- the decision interface (package D plugs in here) ---------------------------------


def _on_trial(entry_id: str | None) -> bool:
    """The config entry is in :data:`HEAL_TRIAL` (None: unknown, never)."""
    return (
        isinstance(entry_id, str)
        and hashlib.sha256(entry_id.encode()).hexdigest() in HEAL_TRIAL
    )


def write_path_released(entry_id: str | None = None) -> bool:
    """The delivery latch (:data:`WRITE_PATH_RELEASED`), read at call time;
    anything but ``True`` keeps the write path shut. With ``entry_id``: open
    for this router, which may also be on trial (:data:`HEAL_TRIAL`)."""
    return WRITE_PATH_RELEASED is True or _on_trial(entry_id)


def auto_heal_released(entry_id: str | None = None) -> bool:
    """Both delivery latches are open (for this router), read at call time."""
    return (WRITE_PATH_RELEASED is True and AUTO_HEAL_RELEASED is True) or _on_trial(
        entry_id
    )


@dataclass(frozen=True, slots=True)
class DecisionContext:
    """What a decider may read about one record (immutable; no router data
    beyond codes and counts, no entry id, no name)."""

    action: RemediationAction
    router_id: str
    configured_mode: HealMode
    effective_mode: HealMode
    hold: RouterHold | None
    fleet_paused: bool
    module_enabled: bool
    in_maintenance: bool
    router_loaded: bool
    identity_status: str | None  # core IdentityStatus value
    role: str | None  # core RouterRole value
    cause: Cause | None
    source_families: tuple[str, ...]
    # the cause is confirmed or backed by EVIDENCE_FAMILIES_MIN families
    evidence_sufficient: bool
    write_path_available: bool = WRITE_PATH_AVAILABLE
    # package X: what else the engine holds in memory (read-only copies)
    # Network Intelligence was asked about maintenance (else unknown)
    maintenance_known: bool = False
    # the record's incident is a root in NI now (None: NI does not say)
    incident_is_root: bool | None = None
    # the loop state on the safety clock: attempts and breakers per key
    attempts: Mapping[LoopKey, AttemptRecord] = field(
        default_factory=lambda: MappingProxyType({})
    )
    breakers: Mapping[LoopKey, BreakerRecord] = field(
        default_factory=lambda: MappingProxyType({})
    )
    safe_now: float | None = None
    allowlist: tuple[AllowEntry, ...] = ()
    # review of PR #81: NI's severity of the record's incident (None:
    # unknown) and whether a repair runs on the router now (the store's
    # repair lock or another record in flight; None: unknown)
    severity: str | None = None
    concurrent_repair: bool | None = None
    # package K1: open findings of the Security Center on this router plus
    # fleet-wide ones (None: the center is off, not loaded, not ready or
    # its findings cannot be read; never 0 then)
    open_security_findings: int | None = None


def _detached(context: DecisionContext) -> DecisionContext:
    """A deep copy of ``context`` that shares no record with the store.

    The record, its cause, the hold, the allowlist entries and the loop
    records are rebuilt from their JSON form (``to_dict``/``from_dict``),
    so even ``object.__setattr__`` on what a provider or decider is handed
    cannot reach the store (review of PR #81, P1).
    """
    return replace(
        context,
        action=RemediationAction.from_dict(context.action.to_dict()),
        hold=(
            None
            if context.hold is None
            else RouterHold.from_dict(context.hold.to_dict())
        ),
        cause=(
            None if context.cause is None else Cause.from_dict(context.cause.to_dict())
        ),
        source_families=tuple(str(f) for f in context.source_families),
        attempts=MappingProxyType(
            {
                tuple(k): AttemptRecord.from_dict(v.to_dict())
                for k, v in context.attempts.items()
            }
        ),
        breakers=MappingProxyType(
            {
                tuple(k): BreakerRecord.from_dict(v.to_dict())
                for k, v in context.breakers.items()
            }
        ),
        allowlist=tuple(AllowEntry.from_dict(e.to_dict()) for e in context.allowlist),
    )


@dataclass(frozen=True, slots=True)
class Proposal:
    """A decider's answer; the engine validates and clamps it."""

    decision: Decision
    risk: Risk = field(default_factory=Risk)
    playbook_id: str | None = None
    playbook_version: int | None = None
    prerequisites: tuple[str, ...] = ()
    planned_changes: tuple[Change, ...] = ()
    expected_impact: Impact | None = None
    # the decider would execute something; never honoured in 1.53.0
    executable: bool = False
    # the catalog action the decision is about (None: the record's own)
    action_type: str | None = None
    # plain JSON explaining the decision (shown by the plans route only)
    explanation: Mapping[str, Any] | None = None


@runtime_checkable
class HealDecider(Protocol):
    """Decision and risk for one record (package D: ``heal_policy``).

    Must be pure and fast: no I/O, no router call, no store change, no
    HA call; the engine calls it in the event loop, also for the read-only
    ``plans`` route. An exception is counted and the default is used.
    """

    def propose(self, context: DecisionContext) -> Proposal:
        """The proposal for ``context.action``."""


class ObserveOnlyDecider:
    """The default until package D: proposes nothing executable.

    ``insufficient_evidence`` with score 0 and an unassessed risk (the
    model's default: the highest class, so a record no one assessed never
    passes a hold as read-only).
    """

    def propose(self, context: DecisionContext) -> Proposal:
        """Always the same conservative answer."""
        del context
        return Proposal(
            decision=Decision(
                outcome=DecisionOutcome.INSUFFICIENT_EVIDENCE,
                score=0.0,
                factors=(
                    Factor(factor="policy", value=0.0, reason="no_decision_policy"),
                ),
                why=None,
                why_not="no_decision_policy",
            ),
            risk=Risk(risk_class=RiskClass.HIGH, reasons=("not_assessed",)),
        )


DEFAULT_DECIDER: Final[HealDecider] = ObserveOnlyDecider()

# Outcomes that never lead to a write (the clamp keeps these as they are).
_NON_ACTING: Final = frozenset(
    {
        DecisionOutcome.INSUFFICIENT_EVIDENCE,
        DecisionOutcome.UNSUPPORTED,
        DecisionOutcome.NOT_SAFE,
    }
)


# --- the policy of package D behind the decision interface (package X) ----------------


class HealFactsError(ValueError):
    """A provider's facts are not acceptable (the message names the field)."""


def _facts_fail(what: str) -> HealFactsError:
    return HealFactsError(f"invalid {what}")


def _candidate_params(value: Any) -> Mapping[str, Any]:
    """A read-only copy of a candidate's params (each value read once)."""
    if not isinstance(value, Mapping):
        raise _facts_fail("candidate_params")
    try:
        items = list(value.items())
    except Exception as err:  # anything odd is invalid
        raise _facts_fail("candidate_params") from err
    if len(items) > _CANDIDATE_PARAMS_MAX:
        raise _facts_fail("candidate_params")
    out: dict[str, Any] = {}
    for key, raw in items:
        if not isinstance(key, str) or _PARAM_KEY_RE.fullmatch(key) is None:
            raise _facts_fail("candidate_params")
        if (
            isinstance(raw, bool)
            or raw is None
            or isinstance(raw, int)
            and abs(raw) <= 2**53
            or isinstance(raw, float)
            and math.isfinite(raw)
            or isinstance(raw, str)
            and len(raw) <= _CANDIDATE_VALUE_MAX
        ):
            out[key] = raw
        else:
            raise _facts_fail("candidate_params")
    return MappingProxyType(out)


@dataclass(frozen=True, kw_only=True, slots=True)
class HealFacts:
    """What a facts provider knows beyond the engine (None: unknown).

    The seam for packages E (preflight facts) and F (playbooks): a provider
    may name a candidate action (shown in the plan's explanation, labelled
    as a candidate; the record keeps the decision of its own
    ``observe.evaluate``, review of PR #81) and the facts the engine does
    not hold - the
    router's reachability, clients, dependants, the target service, open
    findings, the evidence's freshness and target fact, a recent
    configuration change, the playbook. Validated on construction and again
    whenever the engine takes it (``replace``). Facts the engine holds win
    over the provider's (:class:`PolicyDecider`).
    """

    candidate_action: str | None = None
    candidate_params: Mapping[str, Any] | None = None
    context: hp.RiskContext | None = None
    incident: hp.IncidentFacts | None = None
    config_change_24h: bool | None = None
    playbook_id: str | None = None
    playbook_version: int | None = None
    # C2-I: the fresh poll says the candidate's service is enabled and not
    # running (procd gave up); False: it runs; None: unknown or no service
    service_fault: bool | None = None

    def __post_init__(self) -> None:
        """Validate; ``context`` and ``incident`` are checked again."""
        action = self.candidate_action
        if action is not None and (
            not isinstance(action, str) or not 0 < len(action) <= _CANDIDATE_ACTION_MAX
        ):
            raise _facts_fail("candidate_action")
        if self.candidate_params is not None:
            if action is None:
                raise _facts_fail("candidate_params")
            object.__setattr__(
                self, "candidate_params", _candidate_params(self.candidate_params)
            )
        try:
            if self.context is not None:
                if type(self.context) is not hp.RiskContext:
                    raise _facts_fail("context")
                object.__setattr__(self, "context", replace(self.context))
            if self.incident is not None:
                if type(self.incident) is not hp.IncidentFacts:
                    raise _facts_fail("incident")
                object.__setattr__(self, "incident", replace(self.incident))
        except HealFactsError:
            raise
        except Exception as err:  # anything odd is invalid
            raise _facts_fail("facts") from err
        if (
            self.config_change_24h is not None
            and type(self.config_change_24h) is not bool
        ):
            raise _facts_fail("config_change_24h")
        if self.service_fault is not None and type(self.service_fault) is not bool:
            raise _facts_fail("service_fault")
        if self.playbook_id is not None and (
            not isinstance(self.playbook_id, str)
            or _PLAYBOOK_RE.fullmatch(self.playbook_id) is None
        ):
            raise _facts_fail("playbook_id")
        version = self.playbook_version
        if version is not None and (
            type(version) is not int or not 1 <= version <= _PLAYBOOK_VERSION_MAX
        ):
            raise _facts_fail("playbook_version")


UNKNOWN_FACTS: Final = HealFacts()


@runtime_checkable
class HealFactsProvider(Protocol):
    """The seam for packages E and F: facts about one record's router.

    Called by :class:`PolicyDecider` for every decision (the plans route
    too), in the event loop: pure and fast, no I/O, no router call, no
    store change. It gets its own deep copy of the context (records
    rebuilt from their JSON form: changing it changes nothing in the store
    or in what the policy reads). Anything but a valid
    :class:`HealFacts` (an exception, another type, a value set after
    construction) counts as "nothing known" and is counted.
    """

    def facts(self, context: DecisionContext) -> HealFacts:
        """The facts for ``context.action``."""


class UnknownFactsProvider:
    """The default until packages E/F: knows nothing beyond the engine."""

    def facts(self, context: DecisionContext) -> HealFacts:
        """Every fact unknown; the candidate is the record's own action."""
        del context
        return UNKNOWN_FACTS


def _catalog_params(action: RemediationAction) -> Mapping[str, Any]:
    """The catalog params of a record's own action.

    An observe record carries its incident period as params (bookkeeping);
    ``observe.evaluate`` takes none. They map to ``{}`` only when they are
    exactly that bookkeeping of this record; anything else goes to the
    catalog as it is (and is refused there).
    """
    params = action.params
    if (
        action.action_type == OBSERVE_ACTION
        and set(params) <= _BOOKKEEPING_PARAMS
        and params.get("incident") == action.incident_id
    ):
        return {}
    return params


def _candidate_keys(
    router_id: str, action_type: Any, params: Mapping[str, Any]
) -> tuple[LoopKey, ...] | None:
    """The loop keys of a candidate (None: not a catalog action)."""
    va, _refusal = hc.try_validate(action_type, params)
    if va is None:
        return None
    return tuple(
        dict.fromkeys(
            (router_id, va.action_type, component_ref(c))
            for c in (tuple(va.components) or (ROUTER_COMPONENT,))
        )
    )


def _facts_known(inp: hp.DecisionInput) -> tuple[list[str], list[str]]:
    """Names of the facts the decision knew and did not know."""
    known: list[str] = []
    unknown: list[str] = []
    parts: list[Any] = [inp.context]
    if inp.incident is not None:
        parts.append(inp.incident)
    for part in parts:
        for f in fields(part):
            (unknown if getattr(part, f.name) is None else known).append(f.name)
    for name in ("prior_failed_attempts", "config_change_24h"):
        (unknown if getattr(inp, name) is None else known).append(name)
    return known, unknown


def _texts_de(codes: Iterable[Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for code in codes:
        if isinstance(code, str) and code in hp.REASON_TEXT_DE:
            out[code] = hp.REASON_TEXT_DE[code]
    return out


def _explanation(verdict: hp.GateVerdict, inp: hp.DecisionInput) -> dict[str, Any]:
    """The policy's explanation, the gate and the facts (plain JSON)."""
    decision = verdict.decision
    policy = decision.explanation() if decision is not None else None
    known, unknown = _facts_known(inp)
    codes: list[Any] = list(verdict.reasons)
    if policy is not None:
        codes += [policy["why"], policy["why_not"], policy.get("refusal")]
        codes += [r["code"] for r in policy["rules"]]
        for line in policy["score"]["contributions"]:
            codes += [line["factor"], line["reason"]]
        codes += policy["risk"]["reasons"]
    return {
        "policy": policy,
        "gate": {
            "permission": verdict.permission.value,
            "effective_mode": verdict.effective_mode.value,
            "reasons": list(verdict.reasons),
            "allowlisted": verdict.allowlisted,
            "in_release": verdict.in_release,
            # 1.53.0 executes nothing, whatever the gate would allow
            "executable_now": False,
        },
        "facts": {"known": known, "unknown": unknown},
        "texts_de": _texts_de(codes),
    }


def _stricter(engine: bool | None, source: bool | None) -> bool | None:
    """A blocking flag from the engine and from the facts source.

    ``True`` (blocks) from either side wins; otherwise the engine's value
    stands, also when it is unknown. A source's ``False`` or ``None`` never
    lifts what the engine holds (review of C2-C, P2-2).
    """
    if engine is True or source is True:
        return True
    return engine


class PolicyDecider:
    """The policy of package D (``heal_policy``) as the engine's decider.

    Maps the :class:`DecisionContext` to a ``heal_policy.DecisionInput``
    and asks :func:`heal_policy.gate`, which decides itself; the proposal is
    built from the gate's own decision and is never executable. Facts the
    engine holds in memory are filled and win over a provider's, also when
    the engine's value is unknown: role, identity confirmed, root or child,
    cause level, status and confidence, source families, incident type,
    severity, failed attempts in 24 h (loop state on the safety clock).
    Maintenance, breaker state and concurrent repair take the stricter of
    both: a provider's ``True`` adds a block (:func:`_stricter`). Mode, hold, fleet
    pause and the module switch go to the gate. Everything else comes from
    the facts provider (:class:`HealFactsProvider`) or stays unknown.
    One exception (C2-I, user's decision): with the engine's own
    :class:`MemoryFactsProvider`, a procd-reported service fault is the
    confirmed cause when NI names none (:func:`_procd_cause`).

    The proposal (what the record stores) is the decision of the record's
    own action. A provider's candidate is decided too, but only shown in
    the explanation under ``candidate`` (review of PR #81, P2b): a later
    package must make a candidate its own record, so that an approval binds
    the action that would really run.

    A policy error propagates: the engine counts it (``decider_failed``)
    and uses :class:`ObserveOnlyDecider` instead.
    """

    def __init__(
        self,
        provider: HealFactsProvider | None = None,
        *,
        limits: hp.PolicyLimits | None = None,
    ) -> None:
        """``provider`` None: :class:`UnknownFactsProvider`."""
        self.provider: HealFactsProvider = (
            provider if provider is not None else UnknownFactsProvider()
        )
        self.limits = hp.DEFAULT_POLICY_LIMITS if limits is None else limits
        self.counters: dict[str, int] = {
            "facts_failed": 0,
            "facts_invalid": 0,
            "candidate_failed": 0,
        }

    def _facts(self, context: DecisionContext) -> HealFacts:
        try:
            # its own deep copy: nothing it changes reaches the store or the
            # context the policy reads (review of PR #81, P1)
            raw = self.provider.facts(_detached(context))
        except Exception as err:  # noqa: BLE001 - nothing known instead
            self.counters["facts_failed"] += 1
            _LOGGER.debug("Self-Healing facts failed (%s)", type(err).__name__)
            return UNKNOWN_FACTS
        if type(raw) is not HealFacts:
            self.counters["facts_invalid"] += 1
            self._forget()
            return UNKNOWN_FACTS
        try:
            return replace(raw)  # validated again: a later change is refused
        except Exception as err:  # noqa: BLE001 - nothing known instead
            self.counters["facts_invalid"] += 1
            _LOGGER.debug("Self-Healing facts invalid (%s)", type(err).__name__)
            self._forget()
            return UNKNOWN_FACTS

    def _forget(self) -> None:
        """Drop what the memory source kept: the decision did not use it
        (review of C2-C, P3-1), so no plan may show it."""
        if isinstance(self.provider, MemoryFactsProvider):
            self.provider.forget()

    def decision_input(
        self, context: DecisionContext, facts: HealFacts
    ) -> hp.DecisionInput:
        """The policy's input: the engine's facts over the provider's."""
        action = context.action
        if facts.candidate_action is not None:
            action_type: Any = facts.candidate_action
            params: Mapping[str, Any] = facts.candidate_params or {}
        else:
            action_type, params = action.action_type, _catalog_params(action)
        keys = _candidate_keys(context.router_id, action_type, params)
        prior: int | None = None
        breaker_open: bool | None = None
        if keys is not None and context.safe_now is not None:
            prior = hp.prior_failed_attempts(keys, context.attempts, context.safe_now)
            breaker_open = any(
                (br := context.breakers.get(k)) is not None
                and br.state is BreakerState.OPEN
                for k in keys
            )
        identity = (
            None
            if context.identity_status is None
            else context.identity_status == "confirmed"
        )
        maintenance: bool | None = (
            True
            if context.in_maintenance is True
            else (False if context.maintenance_known else None)
        )
        source = facts.context or hp.RiskContext()
        risk_context = replace(
            source,
            role=context.role if context.role in hp.ROLES else None,
            identity_confirmed=identity,
            # the stricter of engine and source (review of C2-C, P2-2): a
            # source can only add a block, never lift the engine's value
            in_maintenance=_stricter(maintenance, source.in_maintenance),
            breaker_open=_stricter(breaker_open, source.breaker_open),
            concurrent_repair=_stricter(
                context.concurrent_repair, source.concurrent_repair
            ),
            # engine-owned (package K1): a provider cannot say "no findings"
            open_security_findings=context.open_security_findings,
        )
        incident: hp.IncidentFacts | None = None
        if action.incident_id is not None:
            cause = context.cause
            incident = replace(
                facts.incident or hp.IncidentFacts(),
                incident_type=action.incident_type,
                cause_level=cause.level if cause is not None else CauseLevel.UNKNOWN,
                cause_status=(
                    cause.status if cause is not None else CauseStatus.HYPOTHESIS
                ),
                confidence=cause.confidence if cause is not None else None,
                source_families=min(len(context.source_families), 64),
                is_root=context.incident_is_root,
                severity=(
                    context.severity if context.severity in hp.SEVERITIES else None
                ),
            )
            if (
                cause is None
                and type(self.provider) is MemoryFactsProvider
                and _procd_cause(action_type, params, facts, incident)
            ):
                # C2-I, user's decision of 2026-12-06 ("Ja"): the router's
                # own report "enabled, not running" is the confirmed cause
                # when NI names none; the families NI observed count. Only
                # the engine's own memory provider (review P3-1), never a
                # provider handed in
                observed = facts.incident.source_families if facts.incident else 0
                incident = replace(
                    incident,
                    cause_level=CauseLevel.CONFIRMED,
                    cause_status=CauseStatus.CONFIRMED,
                    source_families=min(max(observed, 0), 64),
                )
        return hp.DecisionInput(
            action_type=action_type,
            params=params,
            incident=incident,
            context=risk_context,
            prior_failed_attempts=prior,
            config_change_24h=facts.config_change_24h,
        )

    def _gate(self, inp: hp.DecisionInput, context: DecisionContext) -> hp.GateVerdict:
        verdict = hp.gate(
            inp,
            mode=context.configured_mode,
            allowlist=context.allowlist,
            module_enabled=context.module_enabled,
            held=context.hold is not None,
            fleet_paused=context.fleet_paused,
            guards_green=None,
            limits=self.limits,
        )
        if type(verdict) is not hp.GateVerdict:
            raise TypeError("not a gate verdict")
        return verdict

    def _candidate(self, context: DecisionContext, facts: HealFacts) -> dict[str, Any]:
        """The provider's candidate, decided and explained; never the
        record's outcome (review of PR #81, P2b)."""
        out: dict[str, Any] = {
            "label": "candidate",
            "note": "not_the_record_decision",
            "action_type": facts.candidate_action,
            # no params of the provider here: only the catalog-validated
            # ones under ``policy.params`` (second review of PR #81)
            "playbook_id": facts.playbook_id,
            "playbook_version": facts.playbook_version,
        }
        try:
            inp = self.decision_input(context, facts)
            verdict = self._gate(inp, context)
        except Exception as err:  # noqa: BLE001 - the record is not affected
            self.counters["candidate_failed"] += 1
            _LOGGER.debug("Self-Healing candidate failed (%s)", type(err).__name__)
            out["error"] = "candidate_failed"
            return out
        decision = verdict.decision
        out.update(_explanation(verdict, inp))
        out["outcome"] = None if decision is None else decision.outcome.value
        out["planned_changes"] = [
            c.to_dict() for c in (() if decision is None else _changes_of(decision))
        ]
        return out

    def propose(self, context: DecisionContext) -> Proposal:
        """The gate's decision on the record's own action as the proposal
        (never executable); a provider's candidate only in the explanation."""
        facts = self._facts(context)
        own = replace(
            facts,
            candidate_action=None,
            candidate_params=None,
            playbook_id=None,
            playbook_version=None,
        )
        try:
            return self._propose(context, facts, own)
        except Exception:
            self._forget()  # the engine falls back; these facts were not used
            raise

    def _propose(
        self, context: DecisionContext, facts: HealFacts, own: HealFacts
    ) -> Proposal:
        """The body of :meth:`propose`; any error in it drops the snapshot."""
        inp = self.decision_input(context, own)
        verdict = self._gate(inp, context)
        explanation = _explanation(verdict, inp)
        if facts.candidate_action is not None:
            explanation["candidate"] = self._candidate(context, facts)
        decision = verdict.decision
        if decision is None:
            # refused before deciding (module off): the safe default
            return replace(DEFAULT_DECIDER.propose(context), explanation=explanation)
        return Proposal(
            decision=decision.to_model(),
            risk=decision.risk.to_model(),
            planned_changes=_changes_of(decision),
            expected_impact=decision.to_impact() if decision.writes else None,
            executable=False,
            action_type=decision.action_type,
            explanation=explanation,
        )


def _pool_block(hass: Any, router_id: str, service: Any) -> str | None:
    """The DHCP pool blocker of restarting ``service`` (C2-H): memory
    only; a router without sources counts as unknown."""
    if service not in hpf.DHCP_POOL_SERVICES:
        return None
    try:
        _engine, src = hpf.fact_sources_for(hass, router_id)
        coordinator = src.coordinator
    except Exception as err:  # noqa: BLE001 - unknown, never "clear"
        _LOGGER.debug("Self-Healing: DHCP pool unknown (%s)", type(err).__name__)
        coordinator = None
    return hpf.dhcp_pool_blocker(service, hpf.dhcp_pool_fact(coordinator))


def _pool_refusal(engine: Any, router_id: str, action: Any) -> str | None:
    """The DHCP pool blocker of a validated catalog action (None: none)."""
    if action.action_type != SERVICE_RESTART:
        return None
    return _pool_block(engine.hass, router_id, action.params.get("service"))


def _changes_of(decision: hp.PolicyDecision) -> tuple[Change, ...]:
    """What a decision plans to change: only a writing decision that acts."""
    if (
        not decision.writes
        or decision.outcome in _NON_ACTING
        or decision.action_type is None
    ):
        return ()
    va = hc.validate(decision.action_type, decision.params)
    return tuple(
        Change(kind=c.kind.value, target=c.name, effect=va.action_type)
        for c in (tuple(va.components) or (ROUTER_COMPONENT,))
    )


# --- the facts from memory (package C2-C) -----------------------------------------------

# Why a plan's preflight is unknown (codes of the plan's ``preflight`` block).
PREFLIGHT_NO_SOURCE: Final = "no_facts_source"
PREFLIGHT_FACTS_FAILED: Final = "facts_failed"
PREFLIGHT_UNKNOWN: Final = "unknown"
# Core capability states as the playbooks read them (anything else: None).
_CAPABILITY_STATE: Final[Mapping[str, bool]] = MappingProxyType(
    {"available": True, "unavailable": False}
)
# A record's ``first_seen`` is rounded to the millisecond: one step back
# keeps "strictly before the incident" strict (docs §7.2, rule 9).
_FIRST_SEEN_STEP_S: Final = 0.001


@dataclass(frozen=True, slots=True)
class FactsSnapshot:
    """One collection of :class:`MemoryFactsProvider` for one record.

    ``action_type`` / ``params``: the action the preflight ran for (the
    playbook's proposal when ``from_playbook``, else the record's own)."""

    action_id: str
    facts: HealFacts
    preflight_facts: hpf.PreflightFacts
    preflight: hpf.PreflightResult
    action_type: str
    params: Mapping[str, Any]
    from_playbook: bool
    playbook_id: str | None
    playbook_version: int | None
    # 1.59.10: Playbook A would place the DNS fault on the router once the
    # internet stage is measured healthy (hb.dns_waits_for_internet)
    waits_for_internet: bool = False


def _incident_start(action: RemediationAction) -> float | None:
    """The incident's start (NI's ``first_seen`` on the record), one rounding
    step back; None when the record does not carry it."""
    raw = action.params.get("first_seen")
    if isinstance(raw, bool) or not isinstance(raw, int | float):
        return None
    if not math.isfinite(raw) or raw <= _FIRST_SEEN_STEP_S:
        return None
    return float(raw) - _FIRST_SEEN_STEP_S


def _service_of(inc: Any) -> str | None:
    """The watched service of NI's incident from its scope key
    (``net_rules.service_key``: ``<router>:service:<name>``); else None."""
    key = getattr(inc, "scope_key", None)
    if not isinstance(key, str):
        return None
    head, sep, name = key.rpartition(":service:")
    return name if sep and head and name in hb.WATCHED_SERVICES else None


def _procd_cause(
    action_type: Any,
    params: Mapping[str, Any],
    facts: HealFacts,
    incident: hp.IncidentFacts,
) -> bool:
    """Whether the router's own report is the confirmed cause (C2-I).

    Only for ``service.restart`` of a service in
    :data:`OBSERVED_RESTART_SERVICES` whose fresh poll says enabled and
    not running (``HealFacts.service_fault``), with the playbook's evidence
    complete: more than a link in time, the cause on this router, a direct
    target fact, a root incident and at least one observed source family.
    """
    if action_type != SERVICE_RESTART:
        return False
    if params.get("service") not in OBSERVED_RESTART_SERVICES:
        return False
    own = facts.incident
    return (
        facts.service_fault is True
        and own is not None
        and own.temporal_only is False
        and own.cause_outside_router is False
        and own.target_fact is hp.TargetFact.DIRECT
        and own.source_families >= 1
        and incident.is_root is True
    )


def _service_fault(pf: hpf.PreflightFacts, service: Any) -> bool | None:
    """Enabled and not running in a fresh poll: True; running: False;
    anything else (stale poll, unknown row or flag): None."""
    if not isinstance(service, str) or hpf._poll_fresh(pf)[0] is not True:
        return None
    row = hpf._service_row(pf, service)
    if row is None:
        return None
    running, enabled = row[1], row[2]
    if running is True:
        return False
    if running is False and enabled is True:
        return True
    return None


# C2-I: another router's resolvers count only from a poll this young
# (ten polls of 60 s, two of the 300 s SSH fallback); older or missing is
# unknown.
DNS_DEPENDANTS_POLL_MAX_AGE_S: Final = 600.0


# Fix of the disabled neighbour, review P1-2 (docs 18.10): a LOADED router
# entry without a successful poll for this long (thirty polls of 60 s, six
# of the 300 s SSH fallback) counts as unreachable. Its last data, still in
# ``coordinator.data``, decide: readable and not naming the router - it is
# confirmed by name like a disabled one; naming the router - a known
# dependant (blocks); not readable - blocks. A shorter gap (above
# ``DNS_DEPENDANTS_POLL_MAX_AGE_S``) is temporary and blocks.
NEIGHBOUR_UNREACHABLE_AFTER_S: Final = 1800.0

# How one neighbour counts for a DNS restart (:func:`neighbour_kind`)
NEIGHBOUR_CLEAR: Final = "clear"
NEIGHBOUR_UNCONFIRMED: Final = "unconfirmed"
NEIGHBOUR_BLOCKS: Final = "blocks"

# Review P2-2: the states of an entry Home Assistant holds no data of for
# a lasting reason (setup failed or retrying, not loaded, migration
# failed). Passing states (setup or unload in progress), a failed unload
# and anything unknown are no lasting fact: they block.
CONFIRMABLE_ENTRY_STATES: Final = frozenset(
    {
        ConfigEntryState.NOT_LOADED,
        ConfigEntryState.SETUP_ERROR,
        ConfigEntryState.SETUP_RETRY,
        ConfigEntryState.MIGRATION_ERROR,
    }
)


def _neighbour_entries(hass: HomeAssistant, own_entry_id: str) -> list[Any]:
    """The other router entries of this integration: managed-switch entries
    are no routers and ignored discoveries are not managed (like any router
    outside Home Assistant), both are left out."""
    out = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.entry_id == own_entry_id or is_switch_entry(entry):
            continue
        if getattr(entry, "source", None) == SOURCE_IGNORE:
            continue
        out.append(entry)
    return out


def neighbour_entry_ids(
    hass: HomeAssistant, own_entry_id: str
) -> tuple[str, ...] | None:
    """The entry ids of :func:`_neighbour_entries`, sorted: the fleet the
    tree of Network Intelligence is checked against for the routers behind
    (``heal_preflight.placement_tokens``). None when not readable. Memory
    only, never raises."""
    try:
        ids = [e.entry_id for e in _neighbour_entries(hass, own_entry_id)]
    except Exception as err:  # noqa: BLE001 - unknown
        _LOGGER.debug(
            "Self-Healing: router entries not readable (%s)", type(err).__name__
        )
        return None
    return tuple(sorted(ids)) if all(isinstance(e, str) for e in ids) else None


def placement_unsure_tokens(
    hass: HomeAssistant, own_entry_id: str
) -> tuple[str, ...] | None:
    """The sorted tokens of the other routers that might hang behind the
    router of ``own_entry_id`` although the tree of Network Intelligence
    does not put them there (no place, or only an inferred edge on their
    way up; master's decision after 1.59.5, docs 18.12): its count of
    routers behind is then a lower bound and the admin confirms each of
    them by name ("hangs not behind the target"). The same derivation as
    the preflight fact ``dependants_unconfirmed``. None when Network
    Intelligence, its tree, the router's place or the entries cannot be
    read. Without other router entries there is nothing to confirm, also
    without Network Intelligence (the count itself still needs it, the
    preflight fact ``dependants``). Memory only, never raises."""
    from .net_engine import async_get_engine

    fleet = neighbour_entry_ids(hass, own_entry_id)
    if fleet == ():
        return ()
    try:
        ni = async_get_engine(hass)
        if ni is None or not getattr(ni, "loaded", False):
            return None
        topo = ni.topology
    except Exception as err:  # noqa: BLE001 - unknown
        _LOGGER.debug("Self-Healing: topology not readable (%s)", type(err).__name__)
        return None
    return hpf.placement_tokens(topo, own_entry_id, fleet)


def is_unconfirmed_neighbour(entry: Any) -> bool:
    """Home Assistant holds no data of this router entry for a lasting
    reason: disabled, or in a state of :data:`CONFIRMABLE_ENTRY_STATES`
    (review P2-2). A LOADED entry is judged by its poll
    (:func:`neighbour_kind`); any other state is no lasting fact and
    blocks (docs 18.10)."""
    if getattr(entry, "disabled_by", None):
        return True
    return getattr(entry, "state", None) in CONFIRMABLE_ENTRY_STATES


def neighbour_kind(entry: Any, own: str | None, wall: float | None) -> str:
    """How one neighbour counts for a DNS restart of the router with the
    address ``own`` at wall time ``wall`` (docs 18.10).

    :data:`NEIGHBOUR_UNCONFIRMED`: no data for a lasting reason
    (:func:`is_unconfirmed_neighbour`), or LOADED without a successful poll
    for :data:`NEIGHBOUR_UNREACHABLE_AFTER_S` whose last data are readable
    and do not name ``own`` (review P1-2). :data:`NEIGHBOUR_CLEAR`: LOADED
    with a fresh poll (:data:`DNS_DEPENDANTS_POLL_MAX_AGE_S`) whose data do
    not name ``own``. Everything else :data:`NEIGHBOUR_BLOCKS`: a passing
    or unknown state, a short gap, data that name ``own`` or cannot be
    read, an unknown address or wall time. Memory only."""
    if is_unconfirmed_neighbour(entry):
        return NEIGHBOUR_UNCONFIRMED
    if getattr(entry, "state", None) is not ConfigEntryState.LOADED:
        return NEIGHBOUR_BLOCKS
    if own is None:
        return NEIGHBOUR_BLOCKS
    age = _poll_age_of(entry, wall)
    if age is None or age < 0:
        return NEIGHBOUR_BLOCKS
    used = _resolvers_in(entry)
    if used is None or own in used:
        return NEIGHBOUR_BLOCKS
    if age <= DNS_DEPENDANTS_POLL_MAX_AGE_S:
        return NEIGHBOUR_CLEAR
    if age >= NEIGHBOUR_UNREACHABLE_AFTER_S:
        return NEIGHBOUR_UNCONFIRMED
    return NEIGHBOUR_BLOCKS


def _own_address(hass: HomeAssistant, own_entry_id: str) -> str | None:
    """The address Home Assistant uses for the router of ``own_entry_id``
    (None: not readable, then no loaded neighbour is clear or
    confirmable)."""
    try:
        entry = hass.config_entries.async_get_entry(own_entry_id)
        data = getattr(entry, "data", None)
        return _ip_of(data.get(CONF_HOST)) if isinstance(data, Mapping) else None
    except Exception as err:  # noqa: BLE001 - unknown
        _LOGGER.debug("Self-Healing: own address not readable (%s)", type(err).__name__)
        return None


def _neighbour_now(hass: HomeAssistant, wall: float | None) -> float | None:
    """The time the neighbours' polls are aged against: ``wall``, raised to
    the highest wall time the safety clock ever observed
    (``SafetyClock.high``, never lowered; it also grows with the run time
    while the engine runs). The router's own poll is aged the same way
    (``heal_preflight._clock_fact`` / ``_poll_fresh``). None without the
    running engine or its mark: no loaded neighbour is then clear or
    confirmable (second review P2-1)."""
    if wall is None:
        return None
    try:
        engine = async_get_self_healing(hass)
        high = engine.store.loop.clock.high if engine is not None else None
    except Exception as err:  # noqa: BLE001 - unknown
        _LOGGER.debug(
            "Self-Healing: safety clock not readable (%s)", type(err).__name__
        )
        return None
    if isinstance(high, bool) or not isinstance(high, int | float):
        return None
    now = max(float(wall), float(high))
    return now if math.isfinite(now) else None


def classified_neighbours(
    hass: HomeAssistant, own_entry_id: str, *, wall: float | None
) -> list[tuple[str, Any, str]] | None:
    """(token, entry, kind) of every neighbour of ``own_entry_id``, sorted
    by token (:func:`neighbour_kind`) - the one place that decides which
    neighbours the admin confirms: the preflight fact, the derivation, the
    approval, the action view and the gate before the call all read it.

    The polls are aged against :func:`_neighbour_now`: ``wall``, but never
    below the safety clock's mark, so a wall clock set back cannot make a
    silent neighbour look fresh (second review P2-1). None when the
    entries cannot be read, two tokens collide or more than
    ``heal_preflight.NEIGHBOURS_MAX`` are to be confirmed. Memory only,
    never raises."""
    try:
        own = _own_address(hass, own_entry_id)
        now = _neighbour_now(hass, wall)
        rows = sorted(
            (
                (
                    hpf.neighbour_token(entry.entry_id),
                    entry,
                    neighbour_kind(entry, own, now),
                )
                for entry in _neighbour_entries(hass, own_entry_id)
            ),
            key=lambda row: row[0],
        )
    except Exception as err:  # noqa: BLE001 - unknown
        _LOGGER.debug(
            "Self-Healing: router entries not readable (%s)", type(err).__name__
        )
        return None
    tokens = [row[0] for row in rows]
    if len(set(tokens)) != len(tokens):
        return None
    if sum(row[2] == NEIGHBOUR_UNCONFIRMED for row in rows) > hpf.NEIGHBOURS_MAX:
        return None
    return rows


def unconfirmed_neighbour_tokens(
    hass: HomeAssistant, own_entry_id: str, *, wall: float | None
) -> tuple[str, ...] | None:
    """The sorted tokens of the neighbours the admin has to confirm
    (:data:`NEIGHBOUR_UNCONFIRMED` in :func:`classified_neighbours`); None
    like there. Memory only, never raises."""
    rows = classified_neighbours(hass, own_entry_id, wall=wall)
    if rows is None:
        return None
    return tuple(token for token, _entry, kind in rows if kind == NEIGHBOUR_UNCONFIRMED)


def unconfirmed_neighbour_names(
    hass: HomeAssistant, own_entry_id: str, *, wall: float | None
) -> list[tuple[str, Any]] | None:
    """(token, entry) of the same neighbours as
    :func:`unconfirmed_neighbour_tokens`, sorted by token (the approval
    dialog names them); None like there."""
    rows = classified_neighbours(hass, own_entry_id, wall=wall)
    if rows is None:
        return None
    return [
        (token, entry) for token, entry, kind in rows if kind == NEIGHBOUR_UNCONFIRMED
    ]


# Why the admin confirms a router (one list, docs 18.12): Home Assistant
# holds no current data of it for a DNS restart (:func:`neighbour_kind`),
# or it might hang behind the target (:func:`placement_unsure_tokens`)
CONFIRM_DNS: Final = "dns"
CONFIRM_PLACEMENT: Final = "placement"


def routers_to_confirm(
    hass: HomeAssistant,
    own_entry_id: str,
    *,
    wall: float | None,
    dns: bool,
    placement: bool,
    placement_of: Callable[[str], tuple[str, ...] | None] | None = None,
) -> list[tuple[str, Any, tuple[str, ...]]] | None:
    """(token, entry, reasons) of every router the admin confirms for an
    action on the router of ``own_entry_id``, sorted by token: the
    neighbours without current data when ``dns`` (a restart of an observed
    DNS service), the routers that might hang behind it when ``placement``
    (an action that needs the count of routers behind); a router in both
    is listed once with both reasons (:data:`CONFIRM_DNS`,
    :data:`CONFIRM_PLACEMENT`; ``placement_of``: the source of the second,
    default :func:`placement_unsure_tokens`). None when a needed part cannot be read or
    more than ``heal_preflight.NEIGHBOURS_MAX`` are to be confirmed.
    Memory only, never raises."""
    reasons: dict[str, set[str]] = {}
    if dns:
        tokens = unconfirmed_neighbour_tokens(hass, own_entry_id, wall=wall)
        if tokens is None:
            return None
        for token in tokens:
            reasons.setdefault(token, set()).add(CONFIRM_DNS)
    if placement:
        tokens = (
            placement_of(own_entry_id)
            if placement_of is not None
            else placement_unsure_tokens(hass, own_entry_id)
        )
        if tokens is None:
            return None
        for token in tokens:
            reasons.setdefault(token, set()).add(CONFIRM_PLACEMENT)
    if len(reasons) > hpf.NEIGHBOURS_MAX:
        return None
    if not reasons:
        return []
    try:
        by_token = {
            hpf.neighbour_token(entry.entry_id): entry
            for entry in _neighbour_entries(hass, own_entry_id)
        }
    except Exception as err:  # noqa: BLE001 - unknown
        _LOGGER.debug(
            "Self-Healing: router entries not readable (%s)", type(err).__name__
        )
        return None
    if any(token not in by_token for token in reasons):
        return None
    return [
        (token, by_token[token], tuple(sorted(reasons[token])))
        for token in sorted(reasons)
    ]


def _dns_dependant_routers(
    hass: HomeAssistant, router_id: str, pf: hpf.PreflightFacts
) -> tuple[int | None, int | None]:
    """Other routers that use this router for DNS (C2-I, master's
    decision), and how many of them the admin has to confirm.

    (0, n) when this router surely has no active DHCP pool and every other
    router entry is either clear (LOADED with a fresh poll whose resolvers,
    DHCP DNS options and dnsmasq forwards - config read completely - do not
    name this router's address) or one of the ``n`` the admin confirms by
    name in the approval dialog (:func:`neighbour_kind`: disabled, setup
    failed, or loaded but unreachable for
    :data:`NEIGHBOUR_UNREACHABLE_AFTER_S` with clean last data), never by
    an automatic path (docs 18.10; the policy raises the risk, the engine
    refuses an approval without the confirmation). Such a neighbour counts
    only when the preflight facts list it (the fingerprint binds that set).
    Everything else is (None, None): unknown, blocks - a router with pools
    (a gateway always), a neighbour with a short poll gap, unreadable data
    or a passing state, a neighbour that does use this router (only "no
    dependants" is derived, nothing is loosened), an unreadable neighbour
    list. Managed-switch entries and ignored discoveries are no
    neighbours. Memory only, never raises. Limit: only the address Home
    Assistant uses for the router is compared."""
    routers, unconfirmed, _why = _dns_dependants(hass, router_id, pf)
    return routers, unconfirmed


def _dns_dependants(
    hass: HomeAssistant, router_id: str, pf: hpf.PreflightFacts
) -> tuple[int | None, int | None, str | None]:
    """(routers, unconfirmed, reason of an unknown) - the one derivation
    behind :func:`_dns_dependant_routers` and :func:`service_dependants`.
    Reasons: ``dhcp_pools_unknown``, ``dhcp_pool_active``,
    ``poll_not_fresh``, ``own_address_unknown``, ``neighbours_unreadable``,
    ``neighbour_blocks``, ``neighbour_not_listed``, ``source_error``."""
    try:
        pools = pf.dhcp_pools_active.value
        if type(pools) is not int:
            return None, None, "dhcp_pools_unknown"
        if pools != 0:
            return None, None, "dhcp_pool_active"
        if hpf._poll_fresh(pf)[0] is not True:
            return None, None, "poll_not_fresh"
        _engine, src = hpf.fact_sources_for(hass, router_id)
        if not isinstance(src.entry_id, str):
            return None, None, "own_address_unknown"
        if _own_address(hass, src.entry_id) is None:
            return None, None, "own_address_unknown"
        rows = classified_neighbours(hass, src.entry_id, wall=pf.wall_at)
        if rows is None:
            return None, None, "neighbours_unreadable"
        listed = pf.dns_neighbours_unconfirmed.value
        unconfirmed = 0
        for token, _entry, kind in rows:
            if kind == NEIGHBOUR_BLOCKS:
                return None, None, "neighbour_blocks"
            if kind == NEIGHBOUR_UNCONFIRMED:
                # review P0-1 stays: nothing current is known of it - only
                # the admin's confirmation by name lets it pass
                if not isinstance(listed, tuple) or token not in listed:
                    return None, None, "neighbour_not_listed"
                unconfirmed += 1
        return 0, unconfirmed, None
    except Exception as err:  # noqa: BLE001 - unknown, never "none"
        _LOGGER.debug(
            "Self-Healing: DNS dependants not readable (%s)", type(err).__name__
        )
        return None, None, "source_error"


def service_dependants(
    hass: HomeAssistant,
    router_id: str,
    pf: hpf.PreflightFacts,
    clients: int | None,
) -> tuple[int | None, int | None, int | None, str | None]:
    """The DNS dependants of a dnsmasq restart (C2-I): the routers and the
    routers the admin confirms (:func:`_dns_dependant_routers`), the
    clients - ``clients`` (the lease lower bound or None), 0 when no router
    depends and the router hands out no DNS itself - and the reason code
    of unknown routers (:func:`_dns_dependants`; one derivation).

    C2-I, master's decision (from the user's "Ja, auch ohne Pool"): no
    active pool (config read), a fresh poll and no other router hands out
    this router's address as DNS - no client gets it from DHCP. The same
    strict derivation as for the routers; else unknown (blocks). Limit: a
    client with this address typed in as its DNS is not visible (docs
    18.9). Memory only, never raises."""
    routers, unconfirmed, why = _dns_dependants(hass, router_id, pf)
    if routers == 0 and clients is None and _hands_out_no_dns_itself(hass, router_id):
        clients = 0
    return routers, unconfirmed, clients, why


def _ip_of(raw: Any) -> str | None:
    try:
        return str(ipaddress.ip_address(str(raw).strip().strip("[]")))
    except ValueError:
        return None


def _poll_age_of(entry: Any, wall: float | None) -> float | None:
    """Seconds since the last successful poll of a router entry (the
    coordinator's ``data.last_seen``); None when unknown."""
    coordinator = getattr(getattr(entry, "runtime_data", None), "coordinator", None)
    seen = getattr(getattr(coordinator, "data", None), "last_seen", None)
    if wall is None or not isinstance(seen, datetime):
        return None
    return wall - seen.timestamp()


def _resolvers_in(entry: Any) -> frozenset[str] | None:
    """The addresses one router uses or hands out for DNS, from the data
    of its last successful poll whatever its age (None: not readable; the
    caller judges the age, :func:`neighbour_kind`)."""
    coordinator = getattr(getattr(entry, "runtime_data", None), "coordinator", None)
    data = getattr(coordinator, "data", None)
    if data is None:
        return None
    # the DNS it hands out or forwards to only counts when its DHCP config
    # was read completely (review P0-2, follow-up P2-1/P2-2/P3-1): every
    # section's DNS option, the dnsmasq ``server`` forwards, no value
    # dropped or unreadable
    if getattr(coordinator, "active_dhcp_pool_count", None) is None:
        return None
    dep = getattr(data, "dhcp_dns_dependency", None)
    if not isinstance(dep, DnsDependency) or dep.complete is not True:
        return None
    wan = getattr(data, "wan_status", None)
    diag = wan.get("diag_facts") if isinstance(wan, Mapping) else None
    servers = diag.get("dns_servers") if isinstance(diag, Mapping) else None
    if not isinstance(servers, list) or len(servers) >= DIAG_DNS_SERVERS_LIMIT:
        return None  # not read, or possibly cut at the limit
    out: set[str] = set()
    for row in servers:
        ip = _ip_of(row.get("address")) if isinstance(row, Mapping) else None
        if ip is None:
            return None
        out.add(ip)
    for raw in dep.uses:
        ip = _ip_of(raw)
        if ip is None:
            return None
        out.add(ip)
    return frozenset(out)


# the most resolvers api.py keeps in ``diag_facts`` (DIAG_MAX_DNS_SERVERS;
# not imported: the engine never imports api.py); a list this long may be
# cut, so it is unknown
DIAG_DNS_SERVERS_LIMIT: Final = 8


def _hands_out_no_dns_itself(hass: HomeAssistant, router_id: str) -> bool:
    """True only when this router's own DHCP config was read completely
    and no section runs odhcpd as RA/DHCPv6 server (which announces the
    router's own address as DNS to IPv6 clients; follow-up review P2-3).
    Memory only, never raises; anything unknown is False."""
    try:
        _engine, src = hpf.fact_sources_for(hass, router_id)
        data = getattr(src.coordinator, "data", None)
        dep = getattr(data, "dhcp_dns_dependency", None)
        return (
            isinstance(dep, DnsDependency)
            and dep.complete is True
            and dep.serves_dns_v6 is False
        )
    except Exception as err:  # noqa: BLE001 - unknown
        _LOGGER.debug("Self-Healing: own DNS role unknown (%s)", type(err).__name__)
        return False


def _wan_up(hass: HomeAssistant, router_id: str, pf: hpf.PreflightFacts) -> Any:
    """The router's own WAN from its last poll (C2-I): ``connected`` when
    the router has a WAN (``wan_found`` True) and the poll is fresh; else
    None (an AP, an old poll, no coordinator). Memory only, never raises."""
    if hpf._poll_fresh(pf)[0] is not True:
        return None
    try:
        _engine, src = hpf.fact_sources_for(hass, router_id)
        wan = getattr(getattr(src.coordinator, "data", None), "wan_status", None)
    except Exception as err:  # noqa: BLE001 - unknown, never "up"
        _LOGGER.debug("Self-Healing: WAN not readable (%s)", type(err).__name__)
        return None
    if not isinstance(wan, Mapping) or wan.get("wan_found") is not True:
        return None
    connected = wan.get("connected")
    return connected if isinstance(connected, bool) else None


def _roaming_settings_fit(
    hass: HomeAssistant, router_id: str, pf: hpf.PreflightFacts
) -> bool | None:
    """Whether the router's roaming settings fit those of the other routers.

    From the fleet's roaming check (:func:`fleet.roaming_faults`: the Wi-Fi
    config of the last polls). None: an old poll, or the router sends no
    network with roaming together with another router. Memory only, never
    raises."""
    if hpf._poll_fresh(pf)[0] is not True:
        return None
    try:
        from .fleet import roaming_faults

        _engine, src = hpf.fact_sources_for(hass, router_id)
        fault = roaming_faults(hass).get(src.entry_id) if src.entry_id else None
    except Exception as err:  # noqa: BLE001 - unknown, never "fits"
        _LOGGER.debug(
            "Self-Healing: roaming settings not readable (%s)", type(err).__name__
        )
        return None
    return None if fault is None else not fault


def _diag_chain(hass: HomeAssistant, router_id: str, wall: float) -> dict[str, str]:
    """Network diagnostics' stage states for ``router_id`` (C2-I); empty
    (unknown) without the running module. Memory only, never raises."""
    try:
        from .diag_runtime import async_get_net_diagnostics

        diag = async_get_net_diagnostics(hass)
        if diag is None:
            return {}
        chain = diag.heal_chain(router_id, wall)
    except Exception as err:  # noqa: BLE001 - unknown, never healthy
        _LOGGER.debug("Self-Healing: chain not readable (%s)", type(err).__name__)
        return {}
    return dict(chain) if isinstance(chain, Mapping) else {}


def _core_versions(hass: HomeAssistant) -> Any:
    """The running core's version store (None: no core; never raises)."""
    try:
        from .enterprise_core import async_get_core

        core = async_get_core(hass)
        if core is None or not getattr(core, "loaded", False) or core.closed:
            return None
        return core.versions
    except Exception as err:  # noqa: BLE001 - a broken core is "not running"
        _LOGGER.debug("Self-Healing: core not readable (%s)", type(err).__name__)
        return None


class _ReadRecords:
    """A version store that answers with records read once (memory)."""

    loaded = True

    def __init__(self, rows: tuple[Any, ...]) -> None:
        self._rows = rows

    def records(self, router_id: str) -> tuple[Any, ...]:
        """The records read before (whatever ``router_id``)."""
        del router_id
        return self._rows


@dataclass(frozen=True, slots=True)
class _KeptIndex:
    """The normalised version index of one router and what it was read from.

    The core's records are frozen and every change of the index puts a new
    record object in (``version_store``: add, validation, protection, prune,
    rollback), so the same store answering with the very same objects in the
    same order is the same index. The objects are held here, so their
    identity cannot be reused for another record."""

    versions: Any
    rows: tuple[Any, ...]
    knowledge: hcl.ConfigKnowledge

    def matches(self, versions: Any, rows: tuple[Any, ...]) -> bool:
        """The store answers with exactly the records kept."""
        return (
            self.versions is versions
            and len(self.rows) == len(rows)
            and all(a is b for a, b in zip(self.rows, rows, strict=True))
        )


class MemoryFactsProvider:
    """The facts of package C2-C from memory only (a :class:`HealFactsProvider`).

    Per call: the router's preflight snapshot (``heal_preflight``'s
    collector, the record itself excluded), the Configuration Manager's
    facts put into it (``heal_config_link.config_link_for``; the stored
    comparison is NOT read, so a change stays ``diff_not_read``) and the
    playbook's assessment (``heal_playbooks.assess``) over evidence filled
    from that snapshot. The candidate is the playbook's proposal, if any;
    the preflight runs for it, else for the record's own action.

    Synchronous, no I/O, no router call, no store change, nothing written.
    Any exception propagates: :class:`PolicyDecider` counts it
    (``facts_failed``) and knows nothing. What cannot be read stays None
    (unknown), never harmless. The last collection is kept (one), so
    :meth:`HealEngine.plan_for` shows the preflight of the very facts the
    decision used.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        """Nothing is read before the first call."""
        self.hass = hass
        self._last: FactsSnapshot | None = None
        # router id -> its normalised version index (docs §7.2, rule 10:
        # rebuilt only when the index changes; at most one per router of
        # the engine)
        self._index: dict[str, _KeptIndex] = {}

    def forget(self) -> None:
        """Drop the kept collection."""
        self._last = None

    def last_for(self, action_id: str) -> FactsSnapshot | None:
        """The kept collection if it is of ``action_id`` (else None)."""
        last = self._last
        return last if last is not None and last.action_id == action_id else None

    def facts(self, context: DecisionContext) -> HealFacts:
        """The facts for ``context.action`` (kept for the plan)."""
        self._last = None
        snap = self.collect(context)
        self._last = snap
        return snap.facts

    def collect(self, context: DecisionContext) -> FactsSnapshot:
        """Collect, link, assess and run the preflight (memory only)."""
        action = context.action
        rid = context.router_id
        pf = hpf.collect_preflight_facts(
            self.hass,
            rid,
            exclude_action_id=action.action_id,
            incident_id=action.incident_id,
        )
        start = _incident_start(action)
        # what ``heal_config_link.config_link_for`` builds, with the version
        # index normalised once per change of the index (rule 10)
        link = hcl.ConfigLink(
            knowledge=self.knowledge(rid), wall_at=pf.wall_at, before=start
        )
        pf = replace(pf, **link.preflight_overrides())
        own_type, own_params = action.action_type, _catalog_params(action)
        base = hpf.risk_context_for(pf, own_type, own_params)
        incident = (
            None
            if action.incident_id is None
            else self.incident_input(context, pf, start)
        )
        evidence = None if incident is None else self.evidence(context, pf, link, base)
        finding = (
            None
            if incident is None or evidence is None
            else hb.assess(incident, evidence).finding
        )
        proposal = finding.proposal if finding is not None else None
        # 1.59.10: Playbook A has no proposal only because the outside of the
        # router is not measured yet (the reason of a refusal, nothing more)
        waits = (
            proposal is None
            and finding is not None
            and finding.playbook_id == "dns_recovery"
            and incident is not None
            and evidence is not None
            and hb.dns_waits_for_internet(incident, evidence)
        )
        if proposal is not None:
            action_type = proposal.action_type
            params: Mapping[str, Any] = MappingProxyType(dict(proposal.params))
            risk = hpf.risk_context_for(pf, action_type, params)
        else:
            action_type, params, risk = own_type, own_params, base
        if finding is not None:
            risk = hb.merge_context(risk, finding.context_facts)
            if "drift_in_service_area" in finding.reasons:
                # an unreviewed saved change: not applied - True, not None,
                # since an unknown is confirmed at approval (C2-I review P2-3)
                risk = replace(risk, service_config_unapplied=True)
        service_fault: bool | None = None
        if proposal is not None and action_type == SERVICE_RESTART:
            service = params.get("service")
            service_fault = _service_fault(pf, service)
            if service in OBSERVED_RESTART_SERVICES:
                # C2-I, master's decision: derived where the data allows,
                # else unknown (blocks); replaces the lease lower bound
                routers, unconfirmed, clients, _why = service_dependants(
                    self.hass, rid, pf, risk.service_dependant_clients
                )
                risk = replace(
                    risk,
                    service_dependant_routers=routers,
                    service_neighbours_unconfirmed=unconfirmed,
                    service_dependant_clients=clients,
                )
        facts = HealFacts(
            candidate_action=None if proposal is None else action_type,
            candidate_params=None if proposal is None else params,
            context=risk,
            incident=(
                finding.incident_facts
                if finding is not None
                else hpf.incident_facts_for(pf, action_type, params)
            ),
            config_change_24h=(
                None
                if incident is None
                else link.config_change_24h(hb._areas_of(incident))
            ),
            playbook_id=None if finding is None else finding.playbook_id,
            playbook_version=None if finding is None else finding.playbook_version,
            service_fault=service_fault,
        )
        return FactsSnapshot(
            action_id=action.action_id,
            facts=facts,
            preflight_facts=pf,
            # no approval exists in Observe: the approval check says so
            preflight=hpf.run_preflight(pf, action_type, params),
            action_type=action_type,
            params=params,
            from_playbook=proposal is not None,
            playbook_id=facts.playbook_id,
            playbook_version=facts.playbook_version,
            waits_for_internet=waits,
        )

    def knowledge(self, router_id: str) -> hcl.ConfigKnowledge:
        """The router's version index from the core's memory.

        The records are read on every call (a tuple of objects in memory);
        they are normalised again only when the store answers with other
        objects. No store, an index not loaded or a read that fails: what
        ``heal_config_link`` says then (unknown), and nothing is kept."""
        versions = _core_versions(self.hass)
        if versions is None or getattr(versions, "loaded", True) is not True:
            self._index.pop(router_id, None)
            return hcl.knowledge_from_versions(versions, router_id)
        try:
            rows = tuple(versions.records(router_id))
        except Exception as err:  # noqa: BLE001 - an unreadable index is unknown
            _LOGGER.debug(
                "Self-Healing: version index not readable (%s)", type(err).__name__
            )
            self._index.pop(router_id, None)
            return hcl.ConfigKnowledge(router_id=router_id, reason="source_error")
        kept = self._index.get(router_id)
        if kept is not None and kept.matches(versions, rows):
            return kept.knowledge
        knowledge = hcl.knowledge_from_versions(_ReadRecords(rows), router_id)
        self._index[router_id] = _KeptIndex(versions, rows, knowledge)
        self._prune(router_id)
        return knowledge

    def _prune(self, keep: str) -> None:
        """Keep the index of the engine's routers only (``keep`` too)."""
        engine = async_get_self_healing(self.hass)
        wanted = set(engine.router_ids()) if engine is not None else set()
        wanted.add(keep)
        for rid in [r for r in self._index if r not in wanted]:
            del self._index[rid]

    def evidence(
        self,
        context: DecisionContext,
        pf: hpf.PreflightFacts,
        link: hcl.ConfigLink,
        base: hp.RiskContext,
    ) -> hb.Evidence:
        """The playbooks' evidence from the snapshot (None: unknown).

        Role, reachability (a fresh poll), the core's capabilities, the
        polled services (only from a fresh poll) and the Configuration
        Manager's fact. C2-I: the network diagnostics chain
        (:meth:`NetDiagnostics.heal_chain`: the router's passive stages and
        Home Assistant's measured internet) and the router's own WAN state
        from a fresh poll. DNS probes, radios, interfaces and clients are
        not read here: unknown."""
        caps = pf.capabilities.value
        services = pf.services.value
        return hb.Evidence(
            role=pf.role.value,
            reachable=base.reachable,
            wan_up=_wan_up(self.hass, context.router_id, pf),
            chain=_diag_chain(self.hass, context.router_id, pf.wall_at),
            capabilities=(
                None
                if caps is None
                else {name: _CAPABILITY_STATE.get(state) for name, state in caps}
            ),
            services=(
                None
                if services is None
                else {
                    name: hb.ServiceFact(running=running, enabled=enabled)
                    for name, running, enabled in services
                }
            ),
            config=link.config_fact,
            client=hb.ClientFact(
                roaming_settings_fit=_roaming_settings_fit(
                    self.hass, context.router_id, pf
                )
            ),
        )

    def incident_input(
        self, context: DecisionContext, pf: hpf.PreflightFacts, start: float | None
    ) -> hb.IncidentInput:
        """The record's incident as the playbooks read it (normalised there:
        anything outside their closed sets is None).

        ``temporal_only`` (C2-I): False only for a root
        ``system_service_restart`` incident of Network Intelligence that
        names dnsmasq (:data:`OBSERVED_RESTART_SERVICES`, review P3-6: no
        other service gets this by accident) and has at least one source family other
        than the link to a root: the service itself was observed, the link
        to the target is more than time. Otherwise unknown (the playbooks
        then never propose a service restart). Affected clients,
        occurrences and reopens are left unknown."""
        action, cause = context.action, context.cause
        inc, families = self._ni_view(context)
        service = _service_of(inc)
        observed = bool(frozenset(families) - hb.LINK_FAMILIES)
        temporal_only = (
            False
            if (
                action.incident_type == "system_service_restart"
                and service in OBSERVED_RESTART_SERVICES
                and context.incident_is_root is True
                and observed
            )
            else None
        )
        return hb.IncidentInput(
            incident_type=action.incident_type,
            scope=_value(getattr(inc, "scope", None)),
            service=service,
            temporal_only=temporal_only,
            cause=None if cause is None else cause.code,
            cause_status=None if cause is None else cause.status,
            cause_level=None if cause is None else cause.level,
            confidence=None if cause is None else cause.confidence,
            severity=context.severity,
            source_families=families,
            is_root=context.incident_is_root,
            evidence_fresh=pf.incident_fresh.value,
            started_at=start,
        )

    def _ni_view(self, context: DecisionContext) -> tuple[Any, tuple[str, ...]]:
        """NI's incident of the record and its source families now (memory);
        without them the families the record carries."""
        kept = tuple(context.source_families)
        engine = async_get_self_healing(self.hass)
        if engine is None:
            return None, kept
        ni = engine._ni()
        inc, _known = engine._ni_incident(ni, context.action)
        if inc is None:
            return None, kept
        _cause, families = engine._cause(ni, inc)
        return inc, families or kept


def _preflight_block(snap: FactsSnapshot | None, reason: str) -> dict[str, Any]:
    """A plan's ``preflight``: the checks for the action that would run, or
    ``unknown`` with ``reason`` (never an empty "clear")."""
    if snap is None:
        return {
            "source": None,
            "action_type": None,
            "params": {},
            "playbook_id": None,
            "playbook_version": None,
            "verdict": PREFLIGHT_UNKNOWN,
            "reason": reason,
            "blocking": [],
            "checks": [],
            "fingerprint": None,
        }
    res = snap.preflight
    return {
        "source": "playbook" if snap.from_playbook else "record",
        "action_type": snap.action_type,
        "params": dict(res.params) if res.catalog_refusal is None else {},
        "playbook_id": snap.playbook_id,
        "playbook_version": snap.playbook_version,
        "verdict": res.verdict.value,
        "reason": None,
        "blocking": list(res.blocking),
        "checks": [
            {
                "check": c.check,
                "status": c.status.value,
                "critical": c.critical,
                "blocks": c.blocks,
                "reason": c.reason,
                "detail": list(c.detail),
            }
            for c in res.checks
        ],
        "fingerprint": res.fingerprint,
    }


def _plain(value: Any, depth: int = 0) -> Any:
    """Plain, bounded JSON of an explanation (anything else: None)."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value if abs(value) <= 2**53 else None
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        return value[:_EXPLAIN_STR]
    if depth >= _EXPLAIN_DEPTH:
        return None
    if isinstance(value, Mapping):
        out: dict[str, Any] = {}
        try:
            items = list(value.items())[:_EXPLAIN_ITEMS]
        except Exception:  # noqa: BLE001 - an odd mapping shows nothing
            return None
        for key, item in items:
            if isinstance(key, str):
                out[key[:_EXPLAIN_STR]] = _plain(item, depth + 1)
        return out
    if isinstance(value, list | tuple):
        return [_plain(item, depth + 1) for item in value[:_EXPLAIN_ITEMS]]
    return None


@dataclass(frozen=True, slots=True)
class Plan:
    """What the ``plans`` route reports for one open record (read only)."""

    action: RemediationAction
    proposal: Proposal
    executable: bool
    blockers: tuple[str, ...]
    # package I: what the loop protection would block (None: unknown)
    loop: Mapping[str, Any] | None = None
    # package C2-C: the preflight of the action that would run, from the
    # facts the decision used (``verdict`` unknown when none were collected)
    preflight: Mapping[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """JSON form: codes, counts and ids only."""
        decision = self.proposal.decision
        explanation = (
            _plain(self.proposal.explanation)
            if isinstance(self.proposal.explanation, Mapping)
            else None
        )
        return {
            "action_id": self.action.action_id,
            "router_id": self.action.router_id,
            "state": self.action.state.value,
            "incident_id": self.action.incident_id,
            "incident_type": self.action.incident_type,
            "action_type": self.action.action_type,
            "decision": decision.to_dict(),
            "risk": self.proposal.risk.to_dict(),
            "playbook_id": self.proposal.playbook_id,
            "playbook_version": self.proposal.playbook_version,
            "proposed_action_type": _str(self.proposal.action_type),
            "planned_changes": [c.to_dict() for c in self.proposal.planned_changes],
            "executable": self.executable,
            "blockers": list(self.blockers),
            # C2-H: what stops an approval from running anyway (a subset of
            # ``blockers``, in that order; empty: nothing of that kind)
            "blocked_by": [b for b in self.blockers if b in EXECUTION_STOPPERS],
            "explanation": explanation if isinstance(explanation, dict) else None,
            # package I, beside the explanation: a plan without one keeps
            # ``explanation: null`` (the tab: "keine Erklärung vom Server")
            "loop": dict(self.loop) if self.loop is not None else None,
            "preflight": dict(self.preflight) if self.preflight is not None else None,
        }


# --- helpers ----------------------------------------------------------------------------


def _str(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _value(raw: Any) -> str | None:
    """An enum's value or a plain string."""
    return _str(getattr(raw, "value", raw))


def _confidence(raw: Any) -> float | None:
    if isinstance(raw, bool) or not isinstance(raw, int | float):
        return None
    value = float(raw)
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        return None
    return round(value, 4)


def _reopen(inc: Any) -> int:
    """The incident's reopen count (0 when missing or odd)."""
    value = getattr(inc, "reopen_count", 0)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return 0
    return value


def _seen_at(value: Any) -> float | None:
    """A first-seen time rounded to milliseconds (None: missing or odd)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if not math.isfinite(value) or not 0 < value <= TIME_MAX:
        return None
    return round(float(value), 3)


def _first_seen(inc: Any) -> float | None:
    """When NI first saw the incident (None: NI does not say)."""
    return _seen_at(getattr(inc, "first_seen", None))


def _same_incident(
    action: RemediationAction,
    first_seen: float | None,
    incident_type: str | None = None,
    router_id: str | None = None,
) -> bool:
    """The record belongs to this incident, not to an older one with the
    same id (NI numbers incidents again from 1 after its store was reset;
    package X, d).

    Another incident type or another router is another incident (review of
    PR #81, P2c). First seen: NI moves it back after a backward clock jump
    (``NetRules._shift``, only for steps back) and never forward, so there
    is no slack: a first seen even one second later is another incident.
    Unknown on either side: that part does not decide (records of C1 carry
    no first seen; the router id is unknown while the core is down).
    """
    if (
        incident_type is not None
        and action.incident_type is not None
        and action.incident_type != incident_type
    ):
        return False
    if router_id is not None and action.router_id != router_id:
        return False
    stored = _seen_at(action.params.get("first_seen"))
    return stored is None or first_seen is None or first_seen <= stored


def _event_incident_id(data: Any) -> str | None:
    """The incident id of a well-formed announcement, else None.

    Only the shape is checked (state, id, the router list); the values are
    never used beyond the id: the incident itself is read from NI.
    """
    if not isinstance(data, Mapping):
        return None
    try:
        state = data.get("state")
        incident_id = data.get("incident_id")
        entry_ids = data.get("entry_ids", [])
    except Exception:  # noqa: BLE001 - an odd mapping is a bad event
        return None
    if not isinstance(state, str) or state not in _EVENT_STATES:
        return None
    if not isinstance(incident_id, str) or not 0 < len(incident_id) <= INCIDENT_ID_MAX:
        return None
    if entry_ids is not None and (
        not isinstance(entry_ids, list)
        or not all(isinstance(e, str) for e in entry_ids)
    ):
        return None
    return incident_id


def _entries(hass: HomeAssistant) -> list[Any]:
    try:
        entries = hass.config_entries.async_entries(DOMAIN)
    except Exception:  # noqa: BLE001 - a broken registry is "no entries"
        return []
    return list(entries) if isinstance(entries, list) else []


def self_healing_enabled(hass: HomeAssistant) -> bool:
    """The fleet switch: on unless a router entry has it off.

    The options flow writes the value through to every entry, so all agree;
    should they not, any entry that says off switches the module off (the
    stricter reading). An entry without the option counts as on (default).
    """
    for entry in _entries(hass):
        options = getattr(entry, "options", None)
        if (
            isinstance(options, Mapping)
            and options.get(OPTION_SELF_HEALING_ENABLED) is False
        ):
            return False
    return True


def _read_only(proposal: Proposal, context: DecisionContext) -> bool:
    """The proposal is a Risk 0 read-only step (the C1 clamp lets it pass).

    Its action (the proposal's, else the record's) is in the catalog,
    writes nothing and has base risk 0, the proposed risk is 0 and nothing
    is planned to change. Anything else, an unknown action too, counts as
    a write (package X).
    """
    action_type = proposal.action_type or context.action.action_type
    found = hc.CATALOG.get(action_type) if isinstance(action_type, str) else None
    return (
        found is not None
        and not found.writes
        and found.base_risk is RiskClass.READ_ONLY
        and proposal.risk.risk_class is RiskClass.READ_ONLY
        and not proposal.planned_changes
    )


# --- the engine -------------------------------------------------------------------------


# --- C2-D1: the approval path (plan 2026-12-06-self-healing-c2-schreibweg) -------------

SERVICE_RESTART: Final = "service.restart"
# guard actions of the approval path (registered when the engine binds the core)
GUARD_DECIDE: Final = f"{MODULE}.decide"  # every admin step (MUTATING, admin only)
GUARD_SERVICE_RESTART: Final = f"{MODULE}.{SERVICE_RESTART}"  # CRITICAL
# C2-H (plan §7): asking for a preflight is an active step with its own
# rate limit, one per router and 30 s (only grants count)
GUARD_PREFLIGHT: Final = f"{MODULE}.preflight"
PREFLIGHT_RATE_LIMIT: Final = RateLimit(max_calls=1, per=timedelta(seconds=30))
BLOCK_PREFLIGHT_RATE_LIMITED: Final = "preflight_rate_limited"
# a repair on an admin's standing consent (docs section 19): granted to the
# engine itself and audited by the core, never asked for one by one
GUARD_AUTO_RESTART: Final = f"{MODULE}.auto.{SERVICE_RESTART}"
AUTO_PREFLIGHT: Final = "auto_preflight"  # marks an automatic record
AUTO_APPROVED: Final = "approved_by_standing_consent"
AUTO_NOT_SAFE: Final = "auto_not_safe"
AUTO_NOT_RELEASED: Final = "auto_heal_not_released"
AUTO_APPROVAL_TTL_S: Final = 300.0
AUTO_INCIDENT: Final = "system_service_restart"
# a repair on its way anywhere in the fleet
_REPAIR_OPEN: Final = _BUSY_STATES | {
    ActionState.PREFLIGHT,
    ActionState.WAITING_APPROVAL,
    ActionState.APPROVED,
}
GUARD_ACTIONS: Final = (
    (GUARD_DECIDE, ActionClass.MUTATING, True),
    (GUARD_SERVICE_RESTART, ActionClass.CRITICAL, False),
    (GUARD_PREFLIGHT, ActionClass.ACTIVE, True),
    (GUARD_AUTO_RESTART, ActionClass.MUTATING, False),
)
GUARD_RATE_LIMITS: Final = MappingProxyType({GUARD_PREFLIGHT: PREFLIGHT_RATE_LIMIT})
# C2-H: the blockers of a plan that stop an approval from running whatever
# the admin decides (the tab hides "approve" while one of them holds): an
# open breaker, a hold, the fleet pause, maintenance, a cooldown, the
# attempts of the last 24 h, the delivery latch; an unknown loop view
# (the engine refuses then, review of C2-H P3-3) and a router without an
# active DHCP pool for a dnsmasq restart (P3-2)
EXECUTION_STOPPERS: Final = (
    BLOCK_NOT_RELEASED,
    "breaker_open",
    BLOCK_ROUTER_HELD,
    BLOCK_FLEET_PAUSED,
    BLOCK_IN_MAINTENANCE,
    "cooling_down",
    "max_attempts",
    BLOCK_HISTORY_UNKNOWN,
    hpf.REASON_NO_DHCP_POOL,
    hpf.REASON_DHCP_POOL_UNKNOWN,
)
# the codes a source may give for "no candidate" (else nothing_executable)
_CANDIDATE_REFUSALS: Final = frozenset(
    {
        hpf.REASON_NO_DHCP_POOL,
        hpf.REASON_DHCP_POOL_UNKNOWN,
        BLOCK_NETDIAG_PENDING,
        BLOCK_NETDIAG_OFF,
    }
)
# whole time of the backup before the change (queue, router lock, collect)
BACKUP_TIMEOUT_S: Final = 420.0
# the right the restart needs, asked read only (``session access``; E2)
SESSION_ACCESS: Final = ("ubus", "rc", "init")
# reason of an observe record whose candidate became its own record
SUPERSEDED: Final = "superseded_by_candidate"
_FLOW_CANCELLABLE: Final = frozenset(
    {
        ActionState.PROPOSED,
        ActionState.PREFLIGHT,
        ActionState.WAITING_APPROVAL,
        ActionState.APPROVED,
    }
)
_CODE_RE: Final = re.compile(r"[a-z][a-z0-9_]{0,63}")


def _superseded(action: RemediationAction) -> bool:
    """An observe record closed because its candidate became a record: its
    period gets a new observe record once the candidate is closed (the
    store's dedupe keeps a second one out while the candidate is open)."""
    last = action.history[-1] if action.history else None
    return (
        action.state is ActionState.CANCELLED
        and last is not None
        and last.reason == SUPERSEDED
    )


def fault_key(record: RemediationAction) -> str:
    """One fault in the dry-run log: router, incident and its open period."""
    start = record.params.get("first_seen")
    return f"{record.router_id}|{record.incident_id}|{record.incident_reopen}|{start}"


def is_automatic(record: RemediationAction) -> bool:
    """The engine started this repair itself (read from the history, so it
    survives a restart)."""
    return any(
        h.to_state is ActionState.PREFLIGHT
        and h.actor is Actor.ENGINE
        and h.reason == AUTO_PREFLIGHT
        for h in record.history
    )


def _code(value: Any, default: str) -> str:
    """``value`` if it is a plain code, else ``default`` (logs and reasons)."""
    return value if isinstance(value, str) and _CODE_RE.fullmatch(value) else default


@dataclass(frozen=True, slots=True)
class FlowResult:
    """The answer of an entry point of the approval path (a code only)."""

    ok: bool
    code: str
    action: RemediationAction | None = None


@dataclass(frozen=True, slots=True)
class Candidate:
    """A catalog action the facts source proposes for a record, decided."""

    action: hc.ValidatedAction
    proposal: Proposal


class ExecutionSource(Protocol):
    """Where the approval path takes its candidate and preflight facts.

    The engine's own is :class:`MemoryExecutionSource` (memory only); a test
    injects another (``HealEngine.execution_source``)."""

    def candidate(
        self, engine: HealEngine, record: RemediationAction
    ) -> Candidate | None:
        """The candidate of ``record`` (None: none)."""

    def preflight_facts(
        self, engine: HealEngine, record: RemediationAction
    ) -> hpf.PreflightFacts:
        """The facts of a preflight of ``record`` (without the session check)."""

    def verify_snapshot(
        self,
        engine: HealEngine,
        record: RemediationAction,
        *,
        safe_now: float,
        wall_now: float,
    ) -> hv.VerifySnapshot | None:
        """The verification snapshot of ``record``'s router (None: none)."""


class MemoryExecutionSource:
    """Candidate and facts from the engine's memory facts source (C2-C)."""

    # 1.59.10: the collection of the last :meth:`candidate` that found none,
    # read once by :meth:`refusal` right after it (the preflight path), so
    # the reason is told from the very facts the refusal used
    _refused: FactsSnapshot | None = None

    def candidate(
        self, engine: HealEngine, record: RemediationAction
    ) -> Candidate | None:
        """The playbook's candidate, decided by the policy gate."""
        self._refused = None
        provider = engine._memory_provider()
        decider = engine.decider
        if provider is None or not isinstance(decider, PolicyDecider):
            return None
        context = engine.context_for(record)
        snap = provider.collect(context)
        if not snap.from_playbook or snap.action_type is None:
            self._refused = snap
            return None
        action = hc.validate(snap.action_type, dict(snap.params))
        if _pool_refusal(engine, record.router_id, action) is not None:
            # C2-H pool rule; since C2-I (DHCP_POOL_SERVICES empty) it
            # refuses nothing, the hook stays for the codes
            return None
        verdict = decider._gate(decider.decision_input(context, snap.facts), context)
        decision = verdict.decision
        if decision is None or decision.action_type != action.action_type:
            return None
        return Candidate(
            action=action,
            proposal=Proposal(
                decision=decision.to_model(),
                risk=decision.risk.to_model(),
                planned_changes=_changes_of(decision),
                expected_impact=decision.to_impact() if decision.writes else None,
                playbook_id=snap.playbook_id,
                playbook_version=snap.playbook_version,
                action_type=decision.action_type,
            ),
        )

    def auto_facts(self, engine: HealEngine, record: RemediationAction) -> ha.AutoFacts:
        """What the automatic must know about ``record``'s repair, as far as
        the facts source holds it (memory only; the engine adds the rest).
        The preflight is judged on the path "auto"."""
        provider = engine._memory_provider()
        decider = engine.decider
        if provider is None or not isinstance(decider, PolicyDecider):
            return ha.AutoFacts()
        context = engine.context_for(record)
        snap = provider.collect(context)
        if not snap.from_playbook or snap.action_type is None:
            return ha.AutoFacts()
        verdict = decider._gate(decider.decision_input(context, snap.facts), context)
        decision, risk = verdict.decision, snap.facts.context
        if decision is None or decision.action_type != snap.action_type or risk is None:
            return ha.AutoFacts()
        model_risk = decision.risk.to_model()
        # an unsure place in the tree does not matter for this repair (docs
        # 19.3), but an unreadable tree still refuses
        unconfirmed = (
            None
            if risk.dependants_unconfirmed is None
            else risk.service_neighbours_unconfirmed
        )
        pf = replace(snap.preflight_facts, run_path=hpf.known("auto", "heal_auto"))
        return ha.AutoFacts(
            action_type=snap.action_type,
            params=dict(snap.params),
            requires_approval=(
                decision.to_model().outcome is DecisionOutcome.REQUIRES_APPROVAL
            ),
            risk_class=int(model_risk.risk_class),
            risk_reasons=tuple(model_risk.reasons),
            service_fault=snap.facts.service_fault,
            dependant_routers=risk.service_dependant_routers,
            dependant_clients=risk.service_dependant_clients,
            dependants_behind=risk.dependants,
            routers_to_confirm=unconfirmed,
            dhcp_pools=pf.dhcp_pools_active.value,
            config_unapplied=risk.service_config_unapplied,
            config_change_24h=snap.facts.config_change_24h,
            blocking_checks=_auto_blocking(
                hpf.run_preflight(pf, snap.action_type, dict(snap.params))
            ),
        )

    def refusal(self, engine: HealEngine, record: RemediationAction) -> str | None:
        """Why :meth:`candidate` has none for a playbook action, or why a
        restart record would not run (review of C2-H, P3-2):
        ``no_active_dhcp_pool`` / ``dhcp_pool_unknown`` (since C2-I never,
        the pool set is empty); 1.59.10: ``netdiag_not_measured`` /
        ``netdiag_not_running`` when Playbook A would propose once the
        internet stage of network diagnostics is measured and it is still
        missing (:func:`_netdiag_refusal`); else None (the generic
        ``nothing_executable`` then). Only says why: the candidate stays
        refused either way."""
        if record.action_type == SERVICE_RESTART:
            # the record is the candidate already (it waits or runs)
            action = hc.validate(record.action_type, dict(record.params))
            return _pool_refusal(engine, record.router_id, action)
        provider = engine._memory_provider()
        if provider is None:
            return None
        # the facts just collected: by :meth:`candidate` (the preflight,
        # read once) or by a plan's decision; else collected now
        seen, self._refused = self._refused, None
        if seen is None or seen.action_id != record.action_id:
            seen = provider.last_for(record.action_id)
        snap = seen or provider.collect(engine.context_for(record))
        if not snap.from_playbook or snap.action_type is None:
            # the chain is read at the engine's time now, not the kept
            # facts' time: a measurement that came after them counts
            return _netdiag_refusal(
                engine.hass, record.router_id, snap, float(engine.clock())
            )
        action = hc.validate(snap.action_type, dict(snap.params))
        return _pool_refusal(engine, record.router_id, action)

    def preflight_facts(
        self, engine: HealEngine, record: RemediationAction
    ) -> hpf.PreflightFacts:
        """Collected from memory, with the configuration link."""
        rid = record.router_id
        pf = hpf.collect_preflight_facts(
            engine.hass,
            rid,
            exclude_action_id=record.action_id,
            incident_id=record.incident_id,
        )
        provider = engine._memory_provider()
        if provider is not None:
            link = hcl.ConfigLink(
                knowledge=provider.knowledge(rid),
                wall_at=pf.wall_at,
                before=_incident_start(record),
            )
            pf = replace(pf, **link.preflight_overrides())
        return pf

    def verify_snapshot(
        self,
        engine: HealEngine,
        record: RemediationAction,
        *,
        safe_now: float,
        wall_now: float,
    ) -> hv.VerifySnapshot | None:
        """From memory only (``heal_verify.snapshot_from_sources``)."""
        if record.incident_id is None:
            return None
        _engine, src = hpf.fact_sources_for(engine.hass, record.router_id)
        return hv.snapshot_from_sources(
            src,
            record.router_id,
            record.incident_id,
            safe_now=safe_now,
            wall_now=wall_now,
        )


def _netdiag_refusal(
    hass: HomeAssistant, router_id: str, snap: FactsSnapshot, wall: float
) -> str | None:
    """Why a playbook without a proposal could not tell the cause (1.59.10).

    Only when the collection found that Playbook A would propose once the
    internet stage is measured healthy (``waits_for_internet``, review P1-1:
    a disabled service, another playbook or a fault the measurement does not
    settle keep the generic code) and the chain at ``wall`` still has no
    ``internet`` stage: ``netdiag_not_running`` without the running
    module, else ``netdiag_not_measured`` (the module runs, but has no
    fresh measurement for this router at ``wall``, e.g. right after a
    restart). The plan shows the code through ``_plan_pool_blockers``.
    Anything else: None. Memory only, never raises."""
    try:
        if not snap.waits_for_internet:
            return None
        if "internet" in _diag_chain(hass, router_id, wall):
            return None
        from .diag_runtime import async_get_net_diagnostics

        diag = async_get_net_diagnostics(hass)
    except Exception as err:  # noqa: BLE001 - the generic code then
        _LOGGER.debug("Self-Healing: netdiag state (%s)", type(err).__name__)
        return None
    if diag is None or getattr(diag, "active", False) is not True:
        return BLOCK_NETDIAG_OFF
    return BLOCK_NETDIAG_PENDING


def _asks_placement(record: Any) -> bool:
    """An action whose risk needs the count of routers behind the target
    (``dependants`` in its catalog entry's ``needs_facts``): the admin
    confirms the routers that might hang behind unseen (docs 18.12)."""
    entry = hc.CATALOG.get(getattr(record, "action_type", None))
    return entry is not None and "dependants" in entry.needs_facts


def _asks_routers(record: Any) -> bool:
    """The admin confirms routers for ``record`` (one list, docs 18.12)."""
    return _asks_neighbours(record) or _asks_placement(record)


def _asks_neighbours(record: Any) -> bool:
    """A restart of an observed DNS service: the only action the admin
    confirms the neighbours without current data for (docs 18.10)."""
    params = getattr(record, "params", None)
    return (
        getattr(record, "action_type", None) == SERVICE_RESTART
        and isinstance(params, Mapping)
        and params.get("service") in OBSERVED_RESTART_SERVICES
    )


def _executable(action: Any) -> bool:
    """A candidate the executor of this build may call (E4: dnsmasq only)."""
    return (
        type(action) is hc.ValidatedAction
        and action.action_type == SERVICE_RESTART
        and action.params.get("service") in hexe.EXECUTABLE_SERVICES
        and hexe.write_path_open(action.action_type)
    )


async def _after(previous: asyncio.Task[Any], coro: Any) -> Any:
    """Run ``coro`` once ``previous`` has ended (in any way)."""
    await asyncio.wait({previous})
    return await coro


def _blocking(result: hpf.PreflightResult) -> str:
    """``check:reason`` of the blocking checks (codes only; for the log)."""
    return ",".join(f"{c}:{result.check(c).reason}" for c in result.blocking)


def _stored_checks(result: hpf.PreflightResult) -> dict[str, Any] | None:
    """The checks of a blocked first preflight for the record (``preflight``).

    A reason the model does not take (``capability_unavailable:<cap>``: no
    ``:`` in a stored code) is stored without its reason; nothing here may
    keep the record from ending (review of PR #154, P1)."""
    try:
        out: list[Check] = []
        for c in result.checks:
            if c.status is hpf.CheckStatus.NOT_APPLICABLE:
                continue
            try:
                out.append(c.to_model())
            except (HealModelError, hpf.PreflightError):
                out.append(Check(check=c.check, outcome=CheckOutcome(c.status.value)))
        return {"preflight": tuple(out)}
    except Exception as err:  # noqa: BLE001 - the record ends without them
        _LOGGER.debug("Self-Healing: checks not kept (%s)", type(err).__name__)
        return None


def _first_clear(result: hpf.PreflightResult) -> bool:
    """The first preflight passes: clear but for the approval that does not
    exist yet (``approval_valid`` / ``no_approval``)."""
    if result.clear:
        return True
    if tuple(result.blocking) != ("approval_valid",):
        return False
    return result.check("approval_valid").reason == "no_approval"


def _auto_blocking(result: hpf.PreflightResult) -> tuple[str, ...]:
    """The checks that block an automatic repair. Two are open by nature
    before it starts: the approval (it does not exist yet) and rpcd's answer
    about the rights (asked on the router only by the real preflight, which
    has no such exception)."""
    out = []
    for name in result.blocking:
        check = result.check(name)
        if name == "approval_valid" and check.reason == "no_approval":
            continue
        if name == "permissions_present" and check.reason == "root_rights_not_verified":
            continue
        out.append(name)
    return tuple(out)


def _already_approved(
    record: RemediationAction, binding_hash: Any
) -> FlowResult | None:
    """A repeated approval of the same binding: the record as it is (AK4)."""
    ap = record.approval
    if (
        ap.status is ApprovalStatus.APPROVED
        and ap.binding_hash is not None
        and ap.binding_hash == binding_hash
    ):
        return FlowResult(ok=True, code="already_approved", action=record)
    return None


class HealEngine:
    """The running Self-Healing engine of one HA instance (Observe by default;
    writes only on the admin approval path)."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] | None = time.monotonic,
        store: SelfHealingStore | None = None,
        decider: HealDecider | None = None,
        journal: HealJournal | None = None,
    ) -> None:
        """Nothing is read or attached before :meth:`async_start`.

        ``journal`` (package K1): audit entries, the bus event and the
        entity signal of every transition; None (the default) journals
        nothing. The running engine of an HA instance has one.
        """
        self.hass = hass
        self.clock = clock
        self.monotonic = monotonic
        self.store = store or SelfHealingStore(hass, clock=clock, monotonic=monotonic)
        self.decider: HealDecider = decider or DEFAULT_DECIDER
        self.journal: HealJournal | None = journal
        self.entries: set[str] = set()
        self.loaded = False
        self.closed = False
        self.load_result: LoadResult | None = None
        self.counters: dict[str, int] = dict.fromkeys(_COUNTERS, 0)
        self.last_tick_mono: float | None = None
        self._api: Any = None
        self._bind_task: asyncio.Task[Any] | None = None
        self._unsubs: list[Callable[[], None]] = []
        # incident id -> None: announced roots whose router had an open
        # record (oldest first; bounded)
        self._pending: OrderedDict[str, None] = OrderedDict()
        # (incident id, reopen, first seen) -> (router slot id, holder id):
        # deferred incidents not looked at again while the holder of their
        # router's slot is the same (bounded; package X, c)
        self._skip_memo: OrderedDict[tuple[str, int, float | None], tuple[str, str]] = (
            OrderedDict()
        )
        # open periods whose store-level dedupe was counted (package X, b)
        self._dedupe_seen: OrderedDict[tuple[str, int, float | None], None] = (
            OrderedDict()
        )
        # incident ids unknown to NI, counted once (review of PR #81)
        self._unknown_seen: OrderedDict[str, None] = OrderedDict()
        # C2-D1: candidate and preflight facts (None: from memory) and the
        # router api lookup (None: the loaded entry's api); tests inject them
        self.execution_source: ExecutionSource | None = None
        self.router_api: Callable[[str], Any] | None = None
        # action id -> the running background step of the approval path
        self._flow_tasks: dict[str, asyncio.Task[Any]] = {}
        # C2-D2, action id -> the last verification snapshot taken inside the
        # window (memory only), the planned extra judgements (safety-clock
        # times) and their timers
        self._verify_kept: dict[str, hv.VerifySnapshot] = {}
        self._verify_started: dict[str, float] = {}
        self._verify_wakes: dict[str, list[float]] = {}
        self._verify_timers: dict[str, list[Callable[[], None]]] = {}

    # -- start / stop ------------------------------------------------------------------

    async def async_start(self) -> None:
        """Load the store (restart rule first), then listen and tick."""
        self.load_result = await self.store.async_load()
        if self.load_result.recovered:
            _LOGGER.info(
                "Self-Healing: %d interrupted action(s) set to need verification "
                "after a restart; none is executed again",
                len(self.load_result.recovered),
            )
        self.loaded = True
        if self.journal is not None:
            self._guard(
                "journal start",
                self.journal.start,
                self.store.actions,
                [rec[0] for rec in self.load_result.recovered],
            )
        self._unsubs.append(
            self.hass.bus.async_listen(EVENT_INCIDENT, self._on_incident)
        )
        self._unsubs.append(
            async_track_time_interval(
                self.hass, self._on_tick, timedelta(seconds=TICK_S)
            )
        )
        await self.async_bind_core()
        self.last_tick_mono = self._mono()
        self._guard("start reconcile", self.reconcile)
        # records a restart left in VERIFYING are judged again, never run
        self._guard("start verification", self._verify_due)
        self._journal_sweep()

    async def async_stop(self) -> None:
        """Detach everything and write the store a last time."""
        self.closed = True
        for unsub in self._unsubs:
            with contextlib.suppress(Exception):
                unsub()
        self._unsubs.clear()
        for action_id in list(self._verify_timers):
            self._verify_forget(action_id)
        task, self._bind_task = self._bind_task, None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        tasks = list(self._flow_tasks.values())
        self._flow_tasks.clear()
        for flow in tasks:
            if not flow.done():
                flow.cancel()
        for flow in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await flow
        self._pending.clear()
        self._skip_memo.clear()
        self._dedupe_seen.clear()
        self._unknown_seen.clear()
        if self.journal is not None:
            self._journal_sweep()
            self._guard("journal close", self.journal.close)
        await self.store.async_close()

    async def async_bind_core(self) -> None:
        """The core's Configuration API (registry); None while it is down."""
        if self._api is not None or self.closed:
            return
        try:
            from .config_api import async_get_configuration_api

            self._api = await async_get_configuration_api(self.hass, 1)
        except Exception as err:  # noqa: BLE001 - runs on without router ids
            _LOGGER.debug("Self-Healing: no core yet (%s)", type(err).__name__)
            self._api = None
        if self._api is not None and self.journal is not None and not self.closed:
            self._guard("journal bind", self.journal.bind, self._api)
        if self._api is not None and not self.closed:
            self._guard("guard actions", self._register_guard_actions)

    def add_entry(self, entry_id: str) -> None:
        """A router entry is loaded."""
        self.entries.add(entry_id)

    async def async_add_entries(self, entry_ids: Iterable[str]) -> None:
        """Routers are (being) loaded: bind the core, then reconcile, so an
        announced incident of a router that is already LOADED gets its
        record now and not only on the next tick."""
        for entry_id in entry_ids:
            self.add_entry(entry_id)
        await self.async_bind_core()
        self._guard("reconcile", self.reconcile)
        self._journal_signal_unless_swept()

    def remove_entry(self, entry_id: str) -> None:
        """A router entry is unloaded (its records stay)."""
        self.entries.discard(entry_id)

    def _journal_signal_unless_swept(self) -> None:
        """Journal the new transitions; without one still tell the entities
        (review of PR #86, P3-1): the loaded routers changed, so the fleet
        mode did, and the next tick is up to 300 s away."""
        if self.journal is not None and not self._journal_sweep():
            self._guard("journal signal", self.journal.signal)

    # -- reading the world (memory only) -----------------------------------------------

    def _mono(self) -> float | None:
        return None if self.monotonic is None else float(self.monotonic())

    def _ni(self) -> Any:
        from .net_engine import async_get_engine

        engine = async_get_engine(self.hass)
        return engine if engine is not None and engine.loaded else None

    def _ni_maintenance(self, router_id: str) -> bool | None:
        """NI's maintenance answer for ``router_id`` (None: unknown, also
        without NI or a loaded entry; never raises)."""
        ni = self._ni()
        entry_id = self.entry_for_router(router_id)
        if ni is None or entry_id is None:
            return None
        return self._in_maintenance(ni, entry_id)

    def _incidents(self, ni: Any) -> dict[str, Any]:
        return {inc.id: inc for inc in ni.machine.peek()}

    def _record_of(self, entry_id: str) -> Any:
        if self._api is None:
            return None
        try:
            return self._api.registry.get_by_entry(entry_id)
        except Exception:  # noqa: BLE001 - not registered (yet)
            return None

    def router_id_for_entry(self, entry_id: str) -> str | None:
        """The core router id of an entry (Unified Router Identity)."""
        record = self._record_of(entry_id)
        rid = getattr(record, "router_id", None)
        if _value(getattr(record, "state", None)) not in (None, "active"):
            return None  # an orphaned record is no live router
        return rid if is_valid_id(rid, ROUTER_ID_PREFIX) else None

    def entry_for_router(self, router_id: str) -> str | None:
        """The entry id of a router id (None when the core does not know it)."""
        if self._api is None:
            return None
        try:
            record = self._api.registry.find(router_id)
        except Exception:  # noqa: BLE001
            return None
        return _str(getattr(getattr(record, "identity", None), "entry_id", None))

    def _identity(self, router_id: str) -> tuple[str | None, str | None]:
        """(identity status, role) as codes; (None, None) when unknown."""
        if self._api is None:
            return None, None
        try:
            from .core_models import primary_identity_status

            record = self._api.registry.find(router_id)
            identity = getattr(record, "identity", None)
            if identity is None:
                return None, None
            status = primary_identity_status(identity.identity_flags).value
            return status, _value(identity.role)
        except Exception:  # noqa: BLE001 - unknown identity
            return None, None

    def _entry_usable(self, entry_id: str) -> str | None:
        """None when the entry is in the engine, enabled and LOADED, else
        the counter. An entry still setting up, whose setup failed or whose
        unload failed is no router to act on (review of PR #78)."""
        if entry_id not in self.entries:
            return "skipped_router_not_loaded"
        try:
            entry = self.hass.config_entries.async_get_entry(entry_id)
        except Exception:  # noqa: BLE001
            entry = None
        if entry is None or getattr(entry, "disabled_by", None) is not None:
            return "skipped_router_disabled"
        if getattr(entry, "state", None) is not ConfigEntryState.LOADED:
            return "skipped_router_not_loaded"
        return None

    def router_loaded(self, router_id: str) -> bool:
        """The router's entry is in the engine, enabled and LOADED."""
        entry_id = self.entry_for_router(router_id)
        return entry_id is not None and self._entry_usable(entry_id) is None

    def released(self, router_id: str | None) -> bool:
        """The write path is delivered for this router (all, or on trial)."""
        return write_path_released(
            None if router_id is None else self.entry_for_router(router_id)
        )

    def auto_released(self, router_id: str) -> bool:
        """The automatic is delivered for this router (all, or on trial)."""
        return auto_heal_released(self.entry_for_router(router_id))

    def any_released(self) -> bool:
        """The write path is delivered for all, or for a loaded router."""
        return write_path_released() or any(map(write_path_released, self.entries))

    def on_trial(self) -> bool:
        """Only single routers are released, not the whole home."""
        return not write_path_released() and self.any_released()

    def _record_released(self, action_id: Any) -> bool:
        """The latch for a request about a record; an unknown record needs
        any released router (the caller then says ``unknown_action``)."""
        record = self.store.get(action_id) if self.loaded else None
        return (
            self.any_released() if record is None else self.released(record.router_id)
        )

    def module_enabled(self) -> bool:
        """The module switch of the store's settings (default on)."""
        return self.store.settings.enabled is True

    # -- journal (package K1) ----------------------------------------------------------

    def _device_id(self, router_id: str) -> str | None:
        return device_id_for_entry(self.hass, self.entry_for_router(router_id))

    def _journal_sweep(self) -> int:
        """Journal the new transitions (none without a journal); the count."""
        if self.journal is None:
            return 0
        found = self._guard(
            "journal", self.journal.sweep, self.store.actions, self._device_id
        )
        return found if isinstance(found, int) else 0

    # -- events ------------------------------------------------------------------------

    def _guard(self, name: str, func: Callable[..., Any], *args: Any) -> Any:
        try:
            return func(*args)
        except Exception as err:  # noqa: BLE001 - never breaks the caller
            self.counters["errors"] += 1
            _LOGGER.warning("Self-Healing %s failed (%s)", name, type(err).__name__)
            return None

    @callback
    def _on_incident(self, event: Event) -> None:
        """A Network Intelligence announcement: a trigger, nothing more.

        An event fired from outside HA (REST or WebSocket API: origin
        remote) is not even a trigger. Inside HA anyone can fire the event
        too (an automation, another integration), so its fields are never
        trusted: :meth:`handle_incident` reads the incident from Network
        Intelligence itself.
        """
        if self.closed or not self.loaded:
            return
        origin = getattr(event, "origin", EventOrigin.local)
        if origin is not EventOrigin.local:
            self.counters["skipped_remote_event"] += 1
            return
        self._guard("incident", self.handle_incident, getattr(event, "data", None))
        self._journal_sweep()

    def handle_incident(self, data: Any) -> None:
        """Bring one incident in line with Network Intelligence.

        The event names the incident and nothing else counts: its state,
        routers, type and cause come from NI's own incident. NI not loaded,
        or the incident unknown to NI: nothing (counted). Resolved or
        ignored in NI: its records close. Active in NI and announced by NI
        for its current open period: a record (:meth:`_detect`).
        """
        incident_id = _event_incident_id(data)
        if incident_id is None:
            self.counters["skipped_bad_event"] += 1
            return
        ni = self._ni()
        if ni is None:
            self.counters["incidents_seen"] += 1
            self.counters["skipped_ni_unavailable"] += 1
            return
        known = self._incidents(ni)
        inc = known.get(incident_id)
        if inc is None:
            # an id NI does not know: counted once per id (bounded), so
            # events with made-up ids cannot drive the counters (review of
            # PR #81)
            if incident_id not in self._unknown_seen:
                self._unknown_seen[incident_id] = None
                while len(self._unknown_seen) > UNKNOWN_SEEN_MAX:
                    self._unknown_seen.popitem(last=False)
                self.counters["incidents_seen"] += 1
                self.counters["skipped_unknown_incident"] += 1
            return
        self.counters["incidents_seen"] += 1
        status = _value(getattr(inc, "status", None))
        if status in _CLOSED_STATUS:
            self._pending.pop(incident_id, None)
            if self._close_incident(inc, _CLOSED_STATUS[status]):
                self._retry_pending(ni, known)
            return
        if status != _ACTIVE_STATUS:
            return  # acknowledged: no new record, an open one stays
        reopen = _reopen(inc)
        self._detect(
            inc,
            ni,
            known,
            reason="incident_reopened" if reopen else "incident_opened",
        )

    @callback
    def _on_tick(self, _now: Any = None) -> None:
        """Every ``TICK_S``: safety clock, prune, reconcile (memory only)."""
        if self.closed:
            return
        self.counters["ticks"] += 1
        self.last_tick_mono = self._mono()
        self._guard("tick", self.tick)
        # time-based values (30 days) and modes move without a change
        self._journal_signal_unless_swept()

    def tick(self) -> None:
        """Read the safety clock, prune, bind the core, reconcile."""
        self.store.now()
        self.store.prune()
        if self._api is None and (self._bind_task is None or self._bind_task.done()):
            self._bind_task = self.hass.async_create_task(
                self.async_bind_core(), name="openwrt_router self-healing core"
            )
        self.reconcile()
        self._verify_due()
        self._auto_due()

    # -- detect, analyse, propose ------------------------------------------------------

    @staticmethod
    def _announced(ni: Any, inc: Any) -> bool:
        """NI announced ``inc`` on the bus for its current open period.

        NI's own record of what it announced: a root at or above
        ``notify_min_severity``, after its settle time, not only on routers
        in maintenance (``NetIntelligence._announce``). Unknown: no.
        """
        getter = getattr(ni, "announced_reopen_count", None)
        if not callable(getter):
            return False
        try:
            count = getter(inc.id)
        except Exception:  # noqa: BLE001 - unknown is "not announced"
            return False
        return (
            isinstance(count, int)
            and not isinstance(count, bool)
            and count == _reopen(inc)
        )

    @staticmethod
    def _inc_entries(inc: Any) -> list[str]:
        """The router entries of an incident (the fleet pseudo-router out)."""
        from .net_engine import FLEET_ROUTER

        raw = getattr(inc, "routers", None)
        return [
            r
            for r in dict.fromkeys(
                r
                for r in (raw if isinstance(raw, list | tuple) else ())
                if isinstance(r, str)
            )
            if r != FLEET_ROUTER
        ]

    def _inc_router_id(self, inc: Any) -> str | None:
        """The router id of a single-router incident (None: unknown)."""
        entries = self._inc_entries(inc)
        return self.router_id_for_entry(entries[0]) if len(entries) == 1 else None

    def _matches(
        self, action: RemediationAction, inc: Any, router_id: str | None = None
    ) -> bool:
        """``action`` is a record of ``inc`` (id aside): same first seen
        rule, same type, same router (:func:`_same_incident`)."""
        return _same_incident(
            action,
            _first_seen(inc),
            _value(getattr(inc, "type", None)),
            router_id if router_id is not None else self._inc_router_id(inc),
        )

    def _periods(self) -> dict[str, list[RemediationAction]]:
        """Observe records by incident id (one pass over the store)."""
        index: dict[str, list[RemediationAction]] = {}
        for action in self.store.actions.values():
            if action.action_type == OBSERVE_ACTION and action.incident_id:
                index.setdefault(action.incident_id, []).append(action)
        return index

    def _recorded(
        self,
        inc: Any,
        router_id: str | None = None,
        index: Mapping[str, list[RemediationAction]] | None = None,
    ) -> bool:
        """An observe record of this incident's open period exists (in any
        state): one record per period, also after it closed. The same id
        with a later first seen, another type or on another router is
        another incident (package X, d; review of PR #81)."""
        found = (index if index is not None else self._periods()).get(inc.id, ())
        reopen = _reopen(inc)
        return any(
            a.incident_reopen == reopen
            and self._matches(a, inc, router_id)
            and not _superseded(a)
            for a in found
        )

    def _close_stale(self, inc: Any, router_id: str | None = None) -> None:
        """Close open records of another incident with the same id."""
        for action in self.store.open_actions():
            if (
                action.incident_id == inc.id
                and action.action_type == OBSERVE_ACTION
                and not self._matches(action, inc, router_id)
            ):
                self._close(action, "incident_gone")

    def _detect(
        self,
        inc: Any,
        ni: Any,
        known: Mapping[str, Any],
        *,
        reason: str,
        deferred: bool = False,
        count: bool = True,
        index: dict[str, list[RemediationAction]] | None = None,
    ) -> str:
        """One root incident of NI -> one record. Returns the outcome code.

        ``count`` False (the reconcile of every tick): skips are not counted,
        so the counters say what happened to announcements, not how often
        the tick looked. ``index``: the observe records by incident id of
        one reconcile (:meth:`_periods`), kept up to date here.
        """

        def skip(counter: str, outcome: str) -> str:
            if count:
                self.counters[counter] += 1
            return outcome

        incident_id = inc.id
        if not self.module_enabled():
            return skip("skipped_module_disabled", "module_disabled")
        if _value(getattr(inc, "status", None)) != _ACTIVE_STATUS:
            # resolved, ignored or acknowledged: never a new record, whatever
            # NI's announcement record says (package X, a)
            return "not_active"
        if not self._announced(ni, inc):
            return skip("skipped_not_announced", "not_announced")
        if self._is_child(ni, inc, known):
            return skip("skipped_child", "child")
        routers = self._inc_entries(inc)
        if len(routers) != 1:
            return skip("skipped_no_single_router", "no_single_router")
        entry_id = routers[0]
        skipped = self._entry_usable(entry_id)
        if skipped is not None:
            return skip(skipped, skipped)
        router_id = self.router_id_for_entry(entry_id)
        if router_id is None:
            return skip("skipped_no_router_id", "no_router_id")
        reopen = _reopen(inc)
        first_seen = _first_seen(inc)
        if self._recorded(inc, router_id, index):
            # a repeat of a recorded period (or an event reusing its id):
            # not counted, so no event can drive a counter (package X, b)
            return "deduplicated"
        # another incident with the same id (NI reset) still holds a record
        self._close_stale(inc, router_id)
        period = (incident_id, reopen, first_seen)
        slot = component_dedupe_id(router_id, ROUTER_COMPONENT)
        holder = self._slot_holder(slot, incident_id)
        if holder is not None:
            # the router's open record belongs to another incident: retry
            # when it closes (design §10: one open action per component),
            # without building a record each time (package X, c)
            return self._defer(period, slot, holder, deferred=deferred, count=count)
        params: dict[str, Any] = {"incident": incident_id}
        if first_seen is not None:
            params["first_seen"] = first_seen
        try:
            action = RemediationAction.new(
                router_id=router_id,
                action_type=OBSERVE_ACTION,
                ts=self.clock(),
                actor=Actor.ENGINE,
                reason=reason,
                params=params,
                incident_id=incident_id,
                incident_type=_str(getattr(inc, "type", None)),
                incident_reopen=reopen,
            )
        except HealModelError:
            return skip("refused_invalid", "invalid")
        try:
            result = self.store.add(action)
        except HealStoreError:
            return skip("refused_capacity", "refused")
        if not result.created:
            if (
                result.dedupe == "component"
                and result.action.incident_id != incident_id
            ):
                return self._defer(
                    period,
                    slot,
                    result.action.action_id,
                    deferred=deferred,
                    count=count,
                )
            if count and period not in self._dedupe_seen:
                # counted once per open period (package X, b)
                self._dedupe_seen[period] = None
                while len(self._dedupe_seen) > DEDUPE_SEEN_MAX:
                    self._dedupe_seen.popitem(last=False)
                self.counters["deduplicated"] += 1
            return "deduplicated"
        self.counters["records_created"] += 1
        self._skip_memo.pop(period, None)
        if index is not None:
            index.setdefault(incident_id, []).append(action)
        if self._in_maintenance(ni, entry_id) is True:
            with contextlib.suppress(HealStoreError, HealModelError):
                self.store.update_flags(action.action_id, in_maintenance=True)
        self._advance(action.action_id, inc, ni)
        return "created"

    def _slot_holder(self, slot: str, incident_id: str) -> str | None:
        """The open record of another incident that holds the router's slot
        (the store would answer "component"), or None.

        Only when no record holds this incident's own dedupe id: then the
        store's answer would be "incident" first, and that is not a deferral.
        """
        loop = self.store.loop
        holder = loop.component_dedupe.get(slot)
        if holder is None:
            return None
        if loop.incident_dedupe.get(incident_dedupe_id(incident_id)) is not None:
            return None
        held = self.store.get(holder)
        if held is None or held.incident_id == incident_id:
            return None
        return holder

    def _defer(
        self,
        period: tuple[str, int, float | None],
        slot: str,
        holder: str,
        *,
        deferred: bool,
        count: bool,
    ) -> str:
        incident_id = period[0]
        self._pending[incident_id] = None
        self._pending.move_to_end(incident_id)
        while len(self._pending) > PENDING_MAX:
            self._pending.popitem(last=False)
        self._skip_memo[period] = (slot, holder)
        self._skip_memo.move_to_end(period)
        while len(self._skip_memo) > SKIP_MEMO_MAX:
            self._skip_memo.popitem(last=False)
        if not deferred and count:
            self.counters["deferred"] += 1
        return "deferred"

    def _still_waiting(self, inc: Any) -> bool:
        """A deferred incident whose router slot has the same holder as when
        it was deferred: nothing to look at (package X, c; memory only)."""
        incident_id = getattr(inc, "id", None)
        if not isinstance(incident_id, str):
            return False
        found = self._skip_memo.get((incident_id, _reopen(inc), _first_seen(inc)))
        if found is None:
            return False
        slot, holder = found
        return self.store.loop.component_dedupe.get(slot) == holder

    def _is_child(self, ni: Any, inc: Any, known: Mapping[str, Any]) -> bool:
        if getattr(inc, "parent_id", None) is None:
            return False
        from .net_rules import suppressed_child

        return suppressed_child(inc, known, getattr(ni.machine, "last_now", None))

    @staticmethod
    def _in_maintenance(ni: Any, entry_id: str) -> bool | None:
        """NI's answer (None: unknown - an error or anything but a bool;
        review of PR #81, P2a)."""
        try:
            value = ni.in_maintenance(entry_id)
        except Exception:  # noqa: BLE001 - unknown, never "not in maintenance"
            return None
        return value if type(value) is bool else None

    def _cause(self, ni: Any, inc: Any) -> tuple[Cause | None, tuple[str, ...]]:
        """The cause as NI reports it (never recomputed) and its families."""
        if inc is None:
            return None, ()
        families: tuple[str, ...] = ()
        level: str | None = None
        try:
            from .net_rules import cause_families, events_by_id, incident_cause_level

            wanted = {e.get("id") for e in inc.evidence if isinstance(e, Mapping)}
            events = events_by_id(e for e in ni.ring if e.id in wanted)
            families = tuple(sorted(cause_families(inc, events)))
            level = incident_cause_level(inc, events).value
        except Exception as err:  # noqa: BLE001 - without families: unknown
            _LOGGER.debug("Self-Healing: no cause families (%s)", type(err).__name__)
        code = _str(getattr(inc, "cause", None))
        if code is None:
            return None, families
        try:
            cause = Cause(
                code=code,
                status=_value(getattr(inc, "cause_status", None))
                or CauseStatus.HYPOTHESIS,
                level=level or CauseLevel.UNKNOWN,
                confidence=_confidence(getattr(inc, "confidence", None)),
                source_families=families,
            )
        except HealModelError:
            return None, families
        return cause, families

    def _advance(self, action_id: str, inc: Any, ni: Any) -> None:
        """DETECTED -> ANALYZED -> PROPOSED, as far as the record is.

        A step the store or the model refuses is counted (``errors``) and
        the record stays where it is; the tick tries again.
        """
        try:
            self._advance_steps(action_id, inc, ni)
        except (HealStoreError, HealModelError) as err:
            self.counters["errors"] += 1
            _LOGGER.debug("Self-Healing: step refused (%s)", type(err).__name__)

    def _advance_steps(self, action_id: str, inc: Any, ni: Any) -> None:
        action = self.store.get(action_id)
        if action is None:
            return
        if action.state is ActionState.DETECTED:
            cause, _families = self._cause(ni, inc) if ni is not None else (None, ())
            action = self.store.apply(
                action_id,
                ActionState.ANALYZED,
                actor=Actor.ENGINE,
                ts=self.clock(),
                reason="cause_from_incident" if cause else "no_cause_reported",
                changes={"cause": cause},
            )
            self.counters["analyzed"] += 1
        if action.state is ActionState.ANALYZED:
            before = self._guarded(action)
            context = self.context_for(action)
            proposal, _clamped = self._decide(context)
            if not self._untouched(action_id, action, before):
                return
            changes: dict[str, Any] = {
                "decision": proposal.decision,
                "risk": proposal.risk,
                "playbook_id": proposal.playbook_id,
                "playbook_version": proposal.playbook_version,
                "prerequisites": proposal.prerequisites,
                "planned_changes": proposal.planned_changes,
            }
            if proposal.expected_impact is not None:
                changes["expected_impact"] = proposal.expected_impact
            try:
                self.store.apply(
                    action_id,
                    ActionState.PROPOSED,
                    actor=Actor.ENGINE,
                    ts=self.clock(),
                    reason=f"decision_{proposal.decision.outcome.value}",
                    changes=changes,
                )
            except HealModelError:
                # a decider value the model refuses: the safe default instead
                self.counters["decider_failed"] += 1
                fallback = DEFAULT_DECIDER.propose(context)
                self.store.apply(
                    action_id,
                    ActionState.PROPOSED,
                    actor=Actor.ENGINE,
                    ts=self.clock(),
                    reason=f"decision_{fallback.decision.outcome.value}",
                    changes={"decision": fallback.decision, "risk": fallback.risk},
                )
            self.counters["proposed"] += 1

    def _guarded(self, action: RemediationAction) -> dict[str, Any]:
        """What a decision must not change, in its JSON form: the record,
        every hold and the settings (module switch, limits, modes and
        allowlists; second review of PR #81)."""
        store = self.store
        return {
            "record": action.to_dict(),
            "holds": {k: h.to_dict() for k, h in store.loop.holds.items()},
            "settings": store.settings.to_dict(),
        }

    def _untouched(
        self, action_id: str, action: RemediationAction, before: dict[str, Any]
    ) -> bool:
        """The record, the holds and the settings are what they were
        before the decision. Else nothing is applied, all three are put
        back as they were and the case is counted (``decision_tampered``;
        review of PR #81, P1, and its second and third review). A record
        changed in place, replaced by another object or removed is put
        back under its id; an error while comparing counts as a change.

        A decider or provider never writes to the store; a write during a
        decision is refused like a tampering (docs §2.1)."""
        store = self.store
        live = store.get(action_id)
        try:
            record_same = live is action and live.to_dict() == before["record"]
        except Exception:  # noqa: BLE001 - a damaged record is a changed one
            record_same = False
        try:
            rest_same = (
                isinstance(store.settings, HealSettings)
                and store.settings.to_dict() == before["settings"]
                and {k: h.to_dict() for k, h in store.loop.holds.items()}
                == before["holds"]
            )
        except Exception:  # noqa: BLE001 - a damaged part is a changed one
            rest_same = False
        if record_same and rest_same:
            return True
        self.counters["decision_tampered"] += 1
        _LOGGER.warning(
            "Self-Healing: the store changed during a decision (%s)",
            "record" if not record_same else "holds or settings",
        )
        if not record_same:
            # whatever the store holds under the id now (the same object
            # changed, a new object or nothing at all): the last state the
            # store itself wrote, rebuilt from its JSON form, goes back
            # under its id (third review of PR #81)
            store.actions[action_id] = RemediationAction.from_dict(before["record"])
        # the holds and settings as before, rebuilt the same way (the
        # holds map is refilled in place)
        store.loop.holds.clear()
        store.loop.holds.update(
            {k: RouterHold.from_dict(v) for k, v in before["holds"].items()}
        )
        store.settings = HealSettings.from_dict(before["settings"])
        store.schedule()
        return False

    def effective_mode(self, router_id: str) -> HealMode:
        """The mode in force for anything that acts (Risk 1 or more), as
        the policy sees it (``heal_policy.effective_mode``): Observe with
        the module off, on a held router and during a fleet pause."""
        store = self.store
        safe = store.now()
        return hp.effective_mode(
            store.settings.router(router_id).mode,
            module_enabled=self.module_enabled(),
            held=store.loop.hold_on(router_id, safe) is not None,
            fleet_paused=self.fleet_paused(),
            risk=RiskClass.LOW,
        )

    def escalation(self) -> hx.EscalationView | None:
        """The escalation view (package I) of the stored records and loop
        state at the safety clock now; read only, nothing is stored.

        None when it cannot be built (counted as ``escalation_failed``):
        the callers then treat the loop protection as unknown, never as
        "nothing blocks"."""
        store = self.store
        try:
            return hx.build_view(
                list(store.actions.values()),
                store.loop,
                store.settings.limits,
                safe_now=store.now(),
            )
        except Exception as err:  # noqa: BLE001 - unknown, never "clear"
            self.counters["escalation_failed"] += 1
            _LOGGER.debug("Self-Healing: escalation unknown (%s)", type(err).__name__)
            return None

    def fleet_paused(self, view: hx.EscalationView | None = None) -> bool:
        """The fleet pause in force: the stored one or the one the records
        derive (package I, the stricter); without a view the stored one."""
        store = self.store
        if store.loop.fleet.paused(store.now()):
            return True
        view = view if view is not None else self.escalation()
        return view is not None and view.fleet.paused

    def _ni_incident(
        self, ni: Any, action: RemediationAction
    ) -> tuple[Any, Mapping[str, Any]]:
        """NI's incident of the record (None when NI does not know it or it
        is another incident with the same id) and NI's incidents."""
        if ni is None or action.incident_id is None:
            return None, {}
        known = self._incidents(ni)
        inc = known.get(action.incident_id)
        if inc is None or not self._matches(action, inc):
            return None, known
        return inc, known

    def _is_root_now(self, ni: Any, action: RemediationAction) -> bool | None:
        """The record's incident is a root in NI now (None: NI does not say)."""
        inc, known = self._ni_incident(ni, action)
        if inc is None:
            return None
        return not self._is_child(ni, inc, known)

    def _severity(self, ni: Any, action: RemediationAction) -> str | None:
        """NI's severity of the record's incident (None: unknown)."""
        inc, _known = self._ni_incident(ni, action)
        value = _value(getattr(inc, "severity", None)) if inc is not None else None
        return value if value in hp.SEVERITIES else None

    def _concurrent_repair(self, action: RemediationAction) -> bool:
        """A repair runs on the record's router now: its repair lock is held
        (any holder) or another record of it is in flight. The store is the
        only path to a repair in this integration (review of PR #81)."""
        rid = action.router_id
        if self.store.loop.lock_holder(rid) is not None:
            return True
        return any(
            a.action_id != action.action_id and a.state in _BUSY_STATES
            for a in self.store.open_actions(rid)
        )

    def _security_center(self) -> Any:
        try:
            from .security_center import async_get_security_center

            return async_get_security_center(self.hass)
        except Exception:  # noqa: BLE001 - no center: unknown
            return None

    def open_security_findings(self, router_id: str) -> int | None:
        """Open Security Center findings on ``router_id`` plus fleet-wide
        ones (package K1, memory only; never raises).

        Open means status ``open`` or ``confirmed``; counted from severity
        ``warning`` on, a missing or unknown severity counts too (K1-6,
        ``heal_policy.finding_vetoes``; the same count as ``heal_preflight``:
        the engine's fact is never laxer than a provider's). None, never 0, when the center is not running, not
        loaded, off or not ready, or when any finding cannot be read: a
        module that is off does not say "nothing found".
        """
        try:
            sc = self._security_center()
            if sc is None or getattr(sc, "loaded", None) is not True:
                return None
            if getattr(sc, "enabled", None) is not True:
                return None
            if getattr(sc, "ready", None) is not True:
                return None
            incidents = getattr(sc, "incidents", None)
            if not isinstance(incidents, Mapping):
                return None
            count = 0
            for inc in list(incidents.values()):
                if not isinstance(inc, Mapping):
                    return None  # an unreadable finding may be an open one
                rid = inc.get("router_id")
                if rid is not None and not isinstance(rid, str):
                    return None
                if (
                    rid in (router_id, None)
                    and inc.get("status") in _SC_OPEN
                    and hp.finding_vetoes(inc.get("severity"))
                ):
                    count += 1
            return count
        except Exception as err:  # noqa: BLE001 - unknown, never "no findings"
            _LOGGER.debug("Self-Healing: findings unknown (%s)", type(err).__name__)
            return None

    def context_for(self, action: RemediationAction) -> DecisionContext:
        """The decider's view of one record (reads the safety clock).

        A deep copy: record, cause, hold, allowlist and the router's loop
        records are rebuilt from their JSON form (:func:`_detached`)."""
        return self._context(action, self.escalation())

    def _context(
        self, action: RemediationAction, view: hx.EscalationView | None
    ) -> DecisionContext:
        """:meth:`context_for` with the escalation view already built."""
        rid = action.router_id
        store = self.store
        safe = store.now()
        entry_id = self.entry_for_router(rid)
        ni = self._ni()
        status, role = self._identity(rid)
        cause = action.cause
        families = cause.source_families if cause is not None else ()
        sufficient = cause is not None and (
            cause.status is CauseStatus.CONFIRMED
            or len(families) >= EVIDENCE_FAMILIES_MIN
        )
        hold = store.loop.hold_on(rid, safe)
        fleet_paused = self.fleet_paused(view)
        # the stricter of stored and derived breakers (package I)
        breakers = (
            view.effective_breakers(rid)
            if view is not None
            else {k: v for k, v in store.loop.breakers.items() if k[0] == rid}
        )
        module = self.module_enabled()
        configured = store.settings.router(rid).mode
        # NI's own answer; an error or anything but a bool stays unknown
        maintenance = (
            self._in_maintenance(ni, entry_id)
            if ni is not None and entry_id is not None
            else None
        )
        context = DecisionContext(
            action=action,
            router_id=rid,
            configured_mode=configured,
            effective_mode=hp.effective_mode(
                configured,
                module_enabled=module,
                held=hold is not None,
                fleet_paused=fleet_paused,
                risk=RiskClass.LOW,
            ),
            hold=hold,
            fleet_paused=fleet_paused,
            module_enabled=module,
            in_maintenance=bool(action.flags.in_maintenance or maintenance is True),
            router_loaded=entry_id is not None and self._entry_usable(entry_id) is None,
            identity_status=status,
            role=role,
            cause=cause,
            source_families=tuple(families),
            evidence_sufficient=sufficient,
            maintenance_known=maintenance is not None,
            incident_is_root=self._is_root_now(ni, action),
            # the loop records of this router only
            attempts=MappingProxyType(
                {k: v for k, v in store.loop.attempts.items() if k[0] == rid}
            ),
            breakers=MappingProxyType(dict(breakers)),
            safe_now=safe,
            allowlist=tuple(store.settings.router(rid).allowlist),
            severity=self._severity(ni, action),
            concurrent_repair=self._concurrent_repair(action),
            open_security_findings=self.open_security_findings(rid),
        )
        # a deep copy: nothing a decider changes reaches the store (P1)
        return _detached(context)

    def _decide(self, context: DecisionContext) -> tuple[Proposal, bool]:
        """The decider's proposal, validated and clamped. (proposal, clamped)"""
        try:
            proposal = self.decider.propose(context)
            if (
                not isinstance(proposal, Proposal)
                or not isinstance(proposal.decision, Decision)
                or not isinstance(proposal.risk, Risk)
            ):
                raise TypeError("not a Proposal")
        except Exception as err:  # noqa: BLE001 - the safe default instead
            self.counters["decider_failed"] += 1
            _LOGGER.debug("Self-Healing decider failed (%s)", type(err).__name__)
            proposal = DEFAULT_DECIDER.propose(context)
        clamped = False
        if (
            not context.evidence_sufficient
            and proposal.decision.outcome not in _NON_ACTING
            and not _read_only(proposal, context)
        ):
            # time or one indicator alone never leads to an acting outcome
            # (design §9: insufficient evidence)
            try:
                decision = Decision(
                    outcome=DecisionOutcome.INSUFFICIENT_EVIDENCE,
                    score=min(proposal.decision.score, 0.59),
                    factors=proposal.decision.factors,
                    why=None,
                    why_not=BLOCK_EVIDENCE,
                )
            except HealModelError:
                decision = DEFAULT_DECIDER.propose(context).decision
            proposal = replace(proposal, decision=decision, executable=False)
            clamped = True
        if clamped:
            self.counters["decision_clamped"] += 1
        return proposal, clamped

    def plan_for(self, action: RemediationAction) -> Plan:
        """What would be proposed and what would block, read only.

        Calls the decider on the current facts; creates nothing, changes no
        record, no approval. Executable is always False in 1.53.0.
        ``preflight`` (package C2-C): the checks of the action that would
        run, from the facts the decision used (memory only); ``unknown``
        when the decider has no memory source or it failed.
        """
        view = self.escalation()  # once per plan (review of PR #91, P3-4)
        context = self._context(action, view)
        provider = self._memory_provider()
        if provider is not None:
            provider.forget()  # the plan shows only what this decision used
        proposal, clamped = self._decide(context)
        loop = self._loop_of(action, view)
        blockers: list[str] = []
        if not hexe.write_path_open(SERVICE_RESTART):
            blockers.append(BLOCK_NO_WRITE_PATH)
        if not self.released(action.router_id):
            # C2-G: the delivery latch is shut, so nothing runs in this build
            blockers.append(BLOCK_NOT_RELEASED)
        if action.state not in _CLOSABLE:
            blockers.append(BLOCK_NOT_PLANNING)
        if not context.module_enabled:
            blockers.append(BLOCK_MODULE_DISABLED)
        if context.effective_mode is HealMode.OBSERVE:
            blockers.append(BLOCK_MODE_OBSERVE)
        if context.hold is not None:
            blockers.append(BLOCK_ROUTER_HELD)
        if context.fleet_paused:
            blockers.append(BLOCK_FLEET_PAUSED)
        if context.in_maintenance:
            blockers.append(BLOCK_IN_MAINTENANCE)
        if not context.router_loaded:
            blockers.append(BLOCK_ROUTER_NOT_LOADED)
        if context.identity_status != "confirmed":
            blockers.append(BLOCK_IDENTITY)
        if clamped or not context.evidence_sufficient:
            blockers.append(BLOCK_EVIDENCE)
        if not proposal.executable or proposal.decision.outcome in _NON_ACTING:
            blockers.append(BLOCK_NOT_EXECUTABLE)
        if loop is None:
            blockers.append(BLOCK_HISTORY_UNKNOWN)
        elif loop["blocked_by"] is not None:
            blockers.append(loop["blocked_by"])
        blockers.extend(self._plan_pool_blockers(action))
        return Plan(
            action=action,
            proposal=proposal,
            executable=False,
            blockers=tuple(dict.fromkeys(blockers)),
            loop=loop,
            preflight=(
                _preflight_block(None, PREFLIGHT_NO_SOURCE)
                if provider is None
                else _preflight_block(
                    provider.last_for(action.action_id), PREFLIGHT_FACTS_FAILED
                )
            ),
        )

    def _plan_pool_blockers(self, action: RemediationAction) -> list[str]:
        """A dnsmasq restart on a router without an active DHCP pool (review
        of C2-H, P3-2), as the execution source says it for the record (its
        own restart or the candidate of an observe record). Memory only."""
        if action.action_type not in (SERVICE_RESTART, OBSERVE_ACTION):
            return []
        if action.action_type == OBSERVE_ACTION and action.state not in _CLOSABLE:
            return []
        source = self.execution_source or MemoryExecutionSource()
        code = self._no_candidate_reason(source, action)
        return [] if code is None else [code]

    def _memory_provider(self) -> MemoryFactsProvider | None:
        """The decider's facts source of package C2-C, if it has that one."""
        provider = getattr(self.decider, "provider", None)
        return provider if isinstance(provider, MemoryFactsProvider) else None

    def _loop_of(
        self, action: RemediationAction, view: hx.EscalationView | None
    ) -> dict[str, Any] | None:
        """What the loop protection would say to one more attempt with the
        record's keys (package I, Observe: nothing is booked or blocked
        for real). None: the view is unknown."""
        if view is None:
            return None
        try:
            verdict = view.verdict(action.loop_keys)
        except (hx.EscalationError, HealModelError, ValueError) as err:
            self.counters["escalation_failed"] += 1
            _LOGGER.debug("Self-Healing: loop verdict unknown (%s)", type(err).__name__)
            return None
        reason = verdict.reason if not verdict.allowed else None
        retry = verdict.retry_at
        return {
            "blocked_by": reason,
            "retry_in_s": (
                max(0, math.ceil(retry - view.safe_now))
                if reason is not None and retry is not None
                else None
            ),
            "admin_only": reason is not None and retry is None,
            "router_phase": view.router_phase(action.router_id).value,
            "fleet_paused": view.fleet.paused,
        }

    # -- C2-D1: the approval path up to the one router call -----------------------------
    #
    # Every entry point refuses first when the write path is closed
    # (``heal_executor.write_path_open``). C2-D2 opened it for the dnsmasq
    # restart only; no route, service or entity calls these entry points
    # before C2-E.

    def _flow_refused(
        self, code: str, action: RemediationAction | None = None
    ) -> FlowResult:
        self.counters["flow_refused"] += 1
        _LOGGER.debug("Self-Healing: approval path refused (%s)", code)
        return FlowResult(ok=False, code=code, action=action)

    def audit_refusal(self, router_id: str | None, actor: Any, code: str) -> None:
        """An audit entry for an admin step a route refused (C2-E): every
        call of a writing route leaves one; a step that went through is
        audited by the guard itself (authorize, consume, approve). The type
        is audit-mandatory (never deduplicated); codes and ids only, the
        caller as a user without a claimed admin right; never raises."""
        api = self._api
        if api is None:
            return
        rid = router_id if is_valid_id(router_id, ROUTER_ID_PREFIX) else None
        who: CoreActor | None = None
        if isinstance(actor, CoreActor) and actor.kind is ActorKind.USER:
            who = CoreActor(kind=ActorKind.USER, user_id=actor.user_id)
        try:
            api.emit(
                AUDIT_ADMIN_REFUSED,
                source=MODULE,
                router_id=rid,
                severity=Severity.WARNING,
                result=EventResult.DENIED,
                actor=who,
                data={"code": _code(code, "refused")},
                security_relevant=True,
            )
        except Exception as err:  # noqa: BLE001 - counted, never the answer's problem
            self.counters["audit_refusal_failed"] += 1
            _LOGGER.debug("Self-Healing: refusal not audited (%s)", type(err).__name__)

    def _audit_step(
        self,
        event_type: str,
        router_id: str | None,
        actor: Any,
        data: Mapping[str, Any],
        *,
        result: EventResult = EventResult.SUCCESS,
        severity: Severity = Severity.INFO,
    ) -> None:
        """An audit entry of the approval path (C2-H): an admin step that
        went through, a repeated approval, a redeemed approval that never
        reached the router. Audit-mandatory types (never deduplicated);
        codes and ids only; never raises."""
        api = self._api
        if api is None:
            return
        rid = router_id if is_valid_id(router_id, ROUTER_ID_PREFIX) else None
        who = getattr(actor, "actor", actor)
        if isinstance(who, CoreActor) and who.kind is ActorKind.USER:
            who = CoreActor(kind=ActorKind.USER, user_id=who.user_id)
        elif not isinstance(who, CoreActor):
            who = None
        try:
            api.emit(
                event_type,
                source=MODULE,
                router_id=rid,
                severity=severity,
                result=result,
                actor=who,
                data=dict(data),
                security_relevant=True,
            )
        except Exception as err:  # noqa: BLE001 - counted, never the step's problem
            self.counters["audit_refusal_failed"] += 1
            _LOGGER.debug("Self-Healing: step not audited (%s)", type(err).__name__)

    def _consumed_unused(self, record: RemediationAction, code: str) -> None:
        """A redeemed approval that never reached the router: counted and
        audited as its own entry (C2-H; before: a counter and a log)."""
        self.counters["consumed_unused"] += 1
        self._audit_step(
            AUDIT_CONSUMED_UNUSED,
            record.router_id,
            CoreActor.for_module(MODULE),
            {"action_id": record.action_id, "code": _code(code, "not_durable")},
            result=EventResult.FAILURE,
            severity=Severity.WARNING,
        )

    def _guard_api(self) -> Any:
        """The core's guard, or None (no core: nothing on this path runs)."""
        api = self._api
        return None if api is None else getattr(api, "guard", None)

    def _register_guard_actions(self) -> None:
        """The guard actions of the approval path (idempotent)."""
        guard = self._guard_api()
        if guard is None:
            return
        for name, action_class, admin_only in GUARD_ACTIONS:
            guard.register_action(
                name,
                action_class,
                module=MODULE,
                admin_user_only=admin_only,
                rate_limit=GUARD_RATE_LIMITS.get(name),
            )

    async def _verified(self, actor: Any) -> Any:
        """``actor`` re-checked by the core (None: refused or no core)."""
        guard = self._guard_api()
        if guard is None or not isinstance(actor, CoreActor):
            return None
        try:
            return await guard.async_verify_actor(actor)
        except Exception as err:  # noqa: BLE001 - an unverified actor acts never
            _LOGGER.debug("Self-Healing: actor not verified (%s)", type(err).__name__)
            return None

    async def _admin(
        self, actor: Any, router_id: str, subject: str
    ) -> tuple[Any, str | None]:
        """(verified admin, None) or (None, refusal code): the guard action
        ``self_healing.decide`` (MUTATING, admin users only) is authorized
        and consumed, so every admin step is audited by the core."""
        verified = await self._verified(actor)
        if verified is None:
            return None, "actor_not_verified"
        guard = self._guard_api()
        try:
            decision = guard.authorize(
                GUARD_DECIDE, router_id, verified, subject_id=subject
            )
            if not decision.approved:
                return None, _code(decision.reason, "guard_denied")
            guard.consume(
                decision.authorization, action=GUARD_DECIDE, router_id=router_id
            )
        except Exception as err:  # noqa: BLE001 - refused, never acted
            _LOGGER.debug("Self-Healing: admin step refused (%s)", type(err).__name__)
            return None, "guard_failed"
        return verified, None

    async def _admin_user(self, actor: Any) -> Any:
        """``actor`` verified as an admin user, else None. Checked first in
        every entry point, so nothing is told about a record to anyone
        else (review of C2-D1, P2-2)."""
        verified = await self._verified(actor)
        if verified is None or verified.is_admin is not True:
            return None
        if verified.actor.kind is not ActorKind.USER:
            return None
        return verified

    async def _admin_session(
        self, actor: Any, token_type: Any
    ) -> tuple[Any, str | None]:
        """(verified admin user, None) or (None, refusal code), first in
        every admin entry point: an admin user (``actor_not_admin``) whose
        request came with a session token, never a long-lived access token
        (``token_type_not_allowed``; C2-E, E5/P3-1). ``token_type`` is the
        refresh token's type as the route read it from Home Assistant; it
        is a mandatory parameter of every admin entry point."""
        verified = await self._admin_user(actor)
        if verified is None:
            return None, "actor_not_admin"
        if type(token_type) is not str or token_type != TOKEN_TYPE_SESSION:
            return None, TOKEN_TYPE_NOT_ALLOWED
        return verified, None

    def _router_loaded(self, router_id: str) -> bool:
        """The core knows ``router_id`` and its entry is loaded now."""
        entry_id = self.entry_for_router(router_id)
        return entry_id is not None and self._entry_usable(entry_id) is None

    def _approval_mode(self, router_id: str) -> bool:
        """An admin can approve a repair on the router now (module on, not
        held): the mode is Approval, or Auto-Heal once that is released
        (what the automatic does not dare is still approved by hand)."""
        mode = self.effective_mode(router_id)
        return mode is HealMode.APPROVAL or (
            mode is HealMode.AUTO_HEAL and self.auto_released(router_id)
        )

    def _mode_permits(self, record: RemediationAction) -> bool:
        """The router's mode still allows ``record`` to run: an automatic
        repair needs Auto-Heal itself (not the fleet pause's Approval)."""
        if is_automatic(record):
            return (
                self.auto_released(record.router_id)
                and self.effective_mode(record.router_id) is HealMode.AUTO_HEAL
            )
        return self._approval_mode(record.router_id)

    def _transition(
        self,
        action_id: str,
        to_state: ActionState,
        actor: Actor,
        reason: str,
        changes: Mapping[str, Any] | None = None,
    ) -> RemediationAction | None:
        """A normal-path transition; None when the store refuses it."""
        try:
            return self.store.apply(
                action_id,
                to_state,
                actor=actor,
                ts=self.clock(),
                reason=reason,
                changes=changes,
            )
        except (HealStoreError, HealModelError) as err:
            _LOGGER.debug(
                "Self-Healing: %s refused (%s)", to_state.value, type(err).__name__
            )
            return None

    def _update(self, action_id: str, **changes: Any) -> RemediationAction | None:
        """Planning fields of a record; None when the model refuses them."""
        try:
            return self.store.update(action_id, **changes)
        except (HealStoreError, HealModelError) as err:
            _LOGGER.debug("Self-Healing: record not updated (%s)", type(err).__name__)
            return None

    def _cancel(
        self,
        action_id: str,
        reason: str,
        actor: Actor = Actor.ENGINE,
        extra: Mapping[str, Any] | None = None,
    ) -> None:
        """End a record; ``extra``: further fields of the transition (the
        checks of a blocked preflight, so the tab can say why)."""
        record = self.store.get(action_id)
        if record is None or record.state not in _FLOW_CANCELLABLE:
            return
        changes: dict[str, Any] = {}
        if record.approval.status in (ApprovalStatus.PENDING, ApprovalStatus.APPROVED):
            changes["approval"] = replace(
                record.approval, status=ApprovalStatus.INVALIDATED
            )
        done = self._transition(
            action_id,
            ActionState.CANCELLED,
            actor,
            reason,
            {**changes, **extra} if extra else changes or None,
        )
        if done is None and extra:
            # the extra fields refused: the record still ends, without them
            done = self._transition(
                action_id, ActionState.CANCELLED, actor, reason, changes or None
            )
        if done:
            self.counters["flow_cancelled"] += 1
        self._journal_signal_unless_swept()

    def _spawn(self, action_id: str, coro: Any) -> None:
        """One background step per record at a time: a step that comes
        while the previous one still runs waits for it (never dropped, so no
        record is left in APPROVED; never run twice in parallel)."""
        running = self._flow_tasks.get(action_id)
        if running is not None and not running.done():
            coro = _after(running, coro)
        task = self.hass.async_create_background_task(
            coro, f"{DOMAIN} self-healing {action_id}"
        )
        self._flow_tasks[action_id] = task
        task.add_done_callback(self._flow_done)

    @callback
    def _flow_done(self, task: asyncio.Task[Any]) -> None:
        """Forget a finished step (a newer one of the record stays)."""
        for action_id, running in list(self._flow_tasks.items()):
            if running is task:
                del self._flow_tasks[action_id]
        if not task.cancelled() and task.exception() is not None:
            self.counters["errors"] += 1
            _LOGGER.warning(
                "Self-Healing: approval step failed (%s)",
                type(task.exception()).__name__,
            )

    async def async_flow_idle(self) -> None:
        """Wait until no step of the approval path runs (tests, unload)."""
        while self._flow_tasks:
            await asyncio.gather(*self._flow_tasks.values(), return_exceptions=True)

    def _router_api(self, router_id: str) -> Any:
        """The router entry's api object (None: not loaded)."""
        if self.router_api is not None:
            return self.router_api(router_id)
        entry_id = self.entry_for_router(router_id)
        entry = (
            None
            if entry_id is None
            else self.hass.config_entries.async_get_entry(entry_id)
        )
        data = getattr(entry, "runtime_data", None)
        return getattr(data, "api", None)

    async def _preflight_facts(self, record: RemediationAction) -> hpf.PreflightFacts:
        """The facts of a preflight of ``record`` with the session check
        (``session access`` on ``rc``/``init``, read only; E2)."""
        source = self.execution_source or MemoryExecutionSource()
        facts = source.preflight_facts(self, record)
        api = self._router_api(record.router_id)
        access: bool | None = None
        if api is not None and hasattr(api, "async_session_access"):
            try:
                access = await api.async_session_access(*SESSION_ACCESS)
            except Exception as err:  # noqa: BLE001 - unknown, never granted
                _LOGGER.debug(
                    "Self-Healing: session access unknown (%s)", type(err).__name__
                )
                access = None
        fact = (
            hpf.known(access, "rpcd.session_access")
            if type(access) is bool
            else hpf.Fact(source="rpcd.session_access", reason="session_access_unknown")
        )
        if (
            facts.run_path.value == "auto"
            and self.auto_released(record.router_id)
            and not is_automatic(record)
        ):
            # an admin decides this one: the approval path, also on Auto-Heal
            facts = replace(facts, run_path=hpf.known("approval", "heal_engine"))
        return replace(facts, session_access=fact)

    async def async_request_preflight(
        self, action_id: str, actor: Any, *, token_type: str
    ) -> FlowResult:
        """An admin asks for the preflight of a proposed record (route C2-E).

        The record's candidate (a catalog action of the facts source) becomes
        its own record; the observe record closes as superseded. The backup,
        the facts and the first preflight run in the background; a clear
        result requests the guard approval and waits for the admin.
        """
        if not self._record_released(action_id):
            return self._flow_refused(BLOCK_NOT_RELEASED)
        if not hexe.write_path_open(SERVICE_RESTART):
            return self._flow_refused(BLOCK_NO_WRITE_PATH)
        _admin, refused = await self._admin_session(actor, token_type)
        if refused is not None:
            return self._flow_refused(refused)
        record = self.store.get(action_id) if self.loaded and not self.closed else None
        if record is None:
            return self._flow_refused("unknown_action")
        if (
            record.action_type != OBSERVE_ACTION
            or record.state is not ActionState.PROPOSED
        ):
            return self._flow_refused(BLOCK_NOT_PLANNING, record)
        rid = record.router_id
        if not self._approval_mode(rid):
            return self._flow_refused("mode_not_approval", record)
        if not self._router_loaded(rid):
            return self._flow_refused("router_not_loaded", record)
        # the rate limit asked first, read only (review of C2-H, P3-1): a
        # refusal books no grant and leaves no window behind
        if self._preflight_rate_peek(rid):
            return self._flow_refused(BLOCK_PREFLIGHT_RATE_LIMITED, record)
        verified, refused = await self._admin(actor, rid, action_id)
        if refused is not None:
            return self._flow_refused(refused, record)
        source = self.execution_source or MemoryExecutionSource()
        try:
            candidate = source.candidate(self, record)
        except Exception as err:  # noqa: BLE001 - no candidate
            _LOGGER.debug("Self-Healing: no candidate (%s)", type(err).__name__)
            candidate = None
        if not isinstance(candidate, Candidate) or not _executable(candidate.action):
            why = self._no_candidate_reason(source, record)
            return self._flow_refused(why or BLOCK_NOT_EXECUTABLE, record)
        record = self.store.get(action_id)  # after the awaits
        if (
            record is None
            or record.state is not ActionState.PROPOSED
            or not self._approval_mode(rid)
        ):
            return self._flow_refused(BLOCK_NOT_PLANNING, record)
        # booked only now that a candidate exists (the guard enforces the
        # limit again: two requests racing here get one grant)
        refused = self._preflight_rate(verified, rid, action_id)
        if refused is not None:
            return self._flow_refused(refused, record)
        return self._start_preflight(
            record, candidate, Actor.ADMIN, "preflight_requested"
        )

    def _start_preflight(
        self,
        record: RemediationAction,
        candidate: Candidate,
        actor: Actor,
        reason: str,
    ) -> FlowResult:
        """The candidate becomes its own record and its preflight starts."""
        if not self._close(record, SUPERSEDED):
            return self._flow_refused(BLOCK_NOT_PLANNING, record)
        new = self._candidate_record(record, candidate)
        if new is None:
            return self._flow_refused("candidate_refused")
        if (
            self._transition(new.action_id, ActionState.PREFLIGHT, actor, reason)
            is None
        ):
            self._cancel(new.action_id, "preflight_refused")
            return self._flow_refused(
                "preflight_refused", self.store.get(new.action_id)
            )
        self._journal_signal_unless_swept()
        self._spawn(new.action_id, self._async_first_preflight(new.action_id))
        return FlowResult(
            ok=True, code="preflight_started", action=self.store.get(new.action_id)
        )

    def _no_candidate_reason(
        self, source: Any, record: RemediationAction
    ) -> str | None:
        """Why the source has no candidate, when it says (P3-2)."""
        ask = getattr(source, "refusal", None)
        if ask is None:
            return None
        try:
            code = ask(self, record)
        except Exception as err:  # noqa: BLE001 - the generic code then
            _LOGGER.debug("Self-Healing: no refusal (%s)", type(err).__name__)
            return None
        return code if code in _CANDIDATE_REFUSALS else None

    def _preflight_rate_peek(self, router_id: str) -> bool:
        """The preflight's rate limit would refuse now (read only; a guard
        without the read answers "not limited": the grant still checks)."""
        peek = getattr(self._guard_api(), "rate_retry_after", None)
        if peek is None:
            return False
        try:
            return peek(GUARD_PREFLIGHT, router_id) is not None
        except Exception as err:  # noqa: BLE001 - the grant decides then
            _LOGGER.debug("Self-Healing: rate not read (%s)", type(err).__name__)
            return False

    def _preflight_rate(
        self, verified: Any, router_id: str, subject: str
    ) -> str | None:
        """The guard's rate limit of a preflight request (C2-H, plan §7):
        one per router and 30 s; None when granted (and redeemed)."""
        guard = self._guard_api()
        try:
            decision = guard.authorize(
                GUARD_PREFLIGHT, router_id, verified, subject_id=subject
            )
            if not decision.approved:
                if decision.reason == "rate_limited":
                    return BLOCK_PREFLIGHT_RATE_LIMITED
                return _code(decision.reason, "guard_denied")
            if decision.authorization is not None:
                guard.consume(
                    decision.authorization, action=GUARD_PREFLIGHT, router_id=router_id
                )
        except Exception as err:  # noqa: BLE001 - refused, never acted
            _LOGGER.debug(
                "Self-Healing: preflight not granted (%s)", type(err).__name__
            )
            return "guard_failed"
        return None

    def _candidate_record(
        self, source: RemediationAction, candidate: Candidate
    ) -> RemediationAction | None:
        """The candidate as its own record, analysed and proposed (or None)."""
        va, proposal = candidate.action, candidate.proposal
        try:
            action = RemediationAction.new(
                router_id=source.router_id,
                action_type=va.action_type,
                ts=self.clock(),
                actor=Actor.ENGINE,
                reason="candidate_of_record",
                params=dict(va.params),
                incident_id=source.incident_id,
                incident_type=source.incident_type,
                incident_reopen=source.incident_reopen,
            )
            result = self.store.add(action)
        except (HealStoreError, HealModelError) as err:
            _LOGGER.debug("Self-Healing: candidate refused (%s)", type(err).__name__)
            return None
        if not result.created:
            return None
        aid = action.action_id
        if (
            self._transition(
                aid,
                ActionState.ANALYZED,
                Actor.ENGINE,
                "cause_from_record",
                {"cause": source.cause},
            )
            is None
        ):
            return None
        changes: dict[str, Any] = {
            "decision": proposal.decision,
            "risk": proposal.risk,
            "playbook_id": proposal.playbook_id,
            "playbook_version": proposal.playbook_version,
            "prerequisites": proposal.prerequisites,
            "planned_changes": proposal.planned_changes,
        }
        if proposal.expected_impact is not None:
            changes["expected_impact"] = proposal.expected_impact
        outcome = proposal.decision.outcome
        if (
            self._transition(
                aid,
                ActionState.PROPOSED,
                Actor.ENGINE,
                f"decision_{outcome.value}",
                changes,
            )
            is None
        ):
            self._cancel(aid, "candidate_refused")
            return None
        if outcome is not DecisionOutcome.REQUIRES_APPROVAL:
            self._cancel(aid, f"decision_{outcome.value}")
            return None
        return self.store.get(aid)

    async def _async_backup(self, record: RemediationAction) -> BackupRef | None:
        """The backup before the change (None: it failed)."""
        api = self._api
        rid = record.router_id
        try:
            status = api.capability(rid, "config.backup")
            # option off (default) or not supported: no backup, the record
            # says so; unknown until the first use: try it
            off = status.state is CapabilityState.UNAVAILABLE
        except Exception:  # noqa: BLE001 - unknown: try, a failure cancels
            off = False
        if off:
            return BackupRef(reason=BACKUP_NOT_AVAILABLE)
        try:
            async with asyncio.timeout(BACKUP_TIMEOUT_S):
                result = await api.async_create_backup(
                    rid,
                    reason=BackupReason.PRE_CHANGE,
                    actor=CoreActor.for_module(MODULE),
                )
            return BackupRef(version_id=result.record.backup_id)
        except Exception as err:  # noqa: BLE001 - CANCELLED backup_failed
            _LOGGER.warning(
                "Self-Healing: backup before the change failed (%s)", type(err).__name__
            )
            return None

    def _still(self, action_id: str, state: ActionState) -> RemediationAction | None:
        """The record if it is still in ``state`` and its router's mode
        still allows it (:meth:`_mode_permits`)."""
        record = self.store.get(action_id)
        if (
            record is None
            or record.state is not state
            or self.closed
            or not self._mode_permits(record)
        ):
            return None
        return record

    def _end_preflight(
        self, action_id: str, reason: str, extra: Mapping[str, Any] | None = None
    ) -> None:
        """End a refused first preflight and show the fault again at once.

        The incident is still there; without this look its record only came
        back with the next tick (up to five minutes with nothing shown).
        Records only: an automatic repair still starts from the tick alone.
        """
        self._cancel(action_id, reason, extra=extra)
        self._guard("reconcile", self.reconcile)

    async def _async_first_preflight(self, action_id: str) -> None:
        """PREFLIGHT: backup, facts, first preflight, guard request, wait."""
        record = self.store.get(action_id)
        if record is None:
            return
        backup = await self._async_backup(record)
        if self._still(action_id, ActionState.PREFLIGHT) is None:
            self._cancel(action_id, "mode_changed")
            return
        if backup is None:
            self._end_preflight(action_id, BACKUP_FAILED)
            return
        if self._update(action_id, backup_ref=backup) is None:
            self._end_preflight(action_id, BACKUP_FAILED)
            return
        try:
            facts = await self._preflight_facts(self.store.get(action_id))
        except Exception as err:  # noqa: BLE001 - nothing known: blocked
            _LOGGER.debug(
                "Self-Healing: preflight facts failed (%s)", type(err).__name__
            )
            self._end_preflight(action_id, PREFLIGHT_FACTS_FAILED)
            return
        record = self._still(action_id, ActionState.PREFLIGHT)
        if record is None:
            self._cancel(action_id, "mode_changed")
            return
        result = hpf.run_preflight(facts, record.action_type, dict(record.params))
        if not _first_clear(result):
            _LOGGER.debug(
                "Self-Healing: first preflight blocked (%s)", _blocking(result)
            )
            self._end_preflight(action_id, "preflight_blocked", _stored_checks(result))
            return
        record = self._update(action_id, state_fingerprint=result.fingerprint)
        if record is None:
            self._cancel(action_id, "preflight_refused")
            return
        binding = hpf.expected_binding(record, result.fingerprint)
        verified = await self._verified(CoreActor.for_module(MODULE))
        record = self._still(action_id, ActionState.PREFLIGHT)
        if record is None or verified is None:
            self._cancel(
                action_id, "mode_changed" if verified else "engine_not_verified"
            )
            return
        if is_automatic(record):
            if self._auto_approve(record, binding, result):
                await self._async_execute(action_id)
            return
        try:
            decision = self._guard_api().authorize(
                GUARD_SERVICE_RESTART,
                record.router_id,
                verified,
                subject_id=action_id,
                checksum=binding,
            )
            request = decision.approval_request
            if decision.state is not DecisionState.PENDING or request is None:
                self._cancel(action_id, _code(decision.reason, "guard_denied"))
                return
        except Exception as err:  # noqa: BLE001 - no approval request
            _LOGGER.debug(
                "Self-Healing: approval not requested (%s)", type(err).__name__
            )
            self._cancel(action_id, "guard_failed")
            return
        approval = Approval(
            status=ApprovalStatus.PENDING,
            guard_approval_id=request.approval_id,
            binding_hash=binding,
            requested_by=Actor.ENGINE,
            expires_at=request.expires_at.timestamp(),
        )
        if (
            self._transition(
                action_id,
                ActionState.WAITING_APPROVAL,
                Actor.ENGINE,
                "preflight_clear",
                {"preflight": result.to_model_checks(), "approval": approval},
            )
            is None
        ):
            self._cancel(action_id, "preflight_refused")
        self._journal_signal_unless_swept()

    async def async_approve(
        self,
        action_id: str,
        actor: Any,
        *,
        binding_hash: str,
        fingerprint: str,
        token_type: str,
        config_acknowledged: bool = False,
        neighbours_confirmed: frozenset[str] | None = None,
    ) -> FlowResult:
        """An admin approves a waiting record (route C2-E).

        Bound to the binding and fingerprint the admin saw. Approving a
        record that is already approved with the same binding returns it
        unchanged: never a second execution (AK4). The engine redeems the
        approval and executes in the background. ``config_acknowledged``
        (E3): the admin confirmed that the saved configuration is the
        running one; without it nothing is approved (the history keeps the
        confirmation as the reason ``approved_config_acknowledged``).
        ``neighbours_confirmed`` (docs 18.10): the neighbour tokens the
        admin confirmed by name; a DNS restart is approved only when they
        are exactly the neighbours to confirm now
        (:meth:`neighbours_to_confirm`, ``neighbours_not_acknowledged``;
        the reason is then ``approved_neighbours_acknowledged``). The set
        is stored with the approval (``Approval.neighbours_confirmed``);
        the call runs only while it is still exactly that set
        (``neighbours_changed``, review P2-1).
        """
        if not self._record_released(action_id):
            return self._flow_refused(BLOCK_NOT_RELEASED)
        if not hexe.write_path_open(SERVICE_RESTART):
            return self._flow_refused(BLOCK_NO_WRITE_PATH)
        verified, refused = await self._admin_session(actor, token_type)
        if refused is not None:
            return self._flow_refused(refused)
        record = self.store.get(action_id) if self.loaded and not self.closed else None
        if record is None:
            return self._flow_refused("unknown_action")
        again = _already_approved(record, binding_hash)
        if again is not None:
            # review of C2-E P3-1: the repeat is audited too
            self._audit_step(
                AUDIT_APPROVAL_REPEATED,
                record.router_id,
                verified,
                {"action_id": record.action_id, "code": again.code},
                result=EventResult.INFO,
            )
            return again
        if record.state is not ActionState.WAITING_APPROVAL:
            return self._flow_refused("not_waiting_approval", record)
        if (
            binding_hash != record.approval.binding_hash
            or fingerprint != record.state_fingerprint
        ):
            return self._flow_refused("binding_changed", record)
        if not self._approval_mode(record.router_id):
            return self._flow_refused("mode_not_approval", record)
        if not self._router_loaded(record.router_id):
            return self._flow_refused("router_not_loaded", record)
        if config_acknowledged is not True:
            return self._flow_refused("config_not_acknowledged", record)
        expected = self.neighbours_to_confirm(record)
        if expected is None:
            return self._flow_refused("neighbours_unknown", record)
        confirmed = (
            neighbours_confirmed
            if isinstance(neighbours_confirmed, frozenset)
            else frozenset()
        )
        if confirmed != expected:
            return self._flow_refused("neighbours_not_acknowledged", record)
        try:
            self._guard_api().approve(record.approval.guard_approval_id, actor=verified)
        except Exception as err:  # noqa: BLE001 - not approved
            _LOGGER.debug(
                "Self-Healing: guard approval refused (%s)", type(err).__name__
            )
            return self._flow_refused("guard_refused", record)
        approved = self._transition(
            action_id,
            ActionState.APPROVED,
            Actor.ADMIN,
            (
                "approved_neighbours_acknowledged"
                if expected
                else "approved_config_acknowledged"
            ),
            {
                "approval": replace(
                    record.approval,
                    status=ApprovalStatus.APPROVED,
                    decided_by=Actor.ADMIN,
                    # review P2-1: the set confirmed, bound to the call
                    neighbours_confirmed=tuple(sorted(confirmed)),
                )
            },
        )
        if approved is None:
            return self._flow_refused("approval_refused", self.store.get(action_id))
        self._journal_signal_unless_swept()
        self._spawn(action_id, self._async_execute(action_id))
        return FlowResult(ok=True, code="approved", action=approved)

    def neighbours_to_confirm(self, record: RemediationAction) -> frozenset[str] | None:
        """The router tokens the admin must confirm for ``record`` now, one
        list (:func:`routers_to_confirm`): for a restart of an observed DNS
        service the neighbours :func:`classified_neighbours` marks
        unconfirmed (docs 18.10), for an action that needs the count of
        routers behind the routers that might hang behind unseen (docs
        18.12); none for any other action; None when they cannot be read.
        Memory only, never raises."""
        rows = self.routers_to_confirm(record)
        return None if rows is None else frozenset(row[0] for row in rows)

    def routers_to_confirm(
        self, record: RemediationAction
    ) -> list[tuple[str, Any, tuple[str, ...]]] | None:
        """(token, entry, reasons) of :meth:`neighbours_to_confirm` (the
        action view names them). Memory only, never raises."""
        if not _asks_routers(record):
            return []
        try:
            entry_id = self.entry_for_router(record.router_id)
            wall = float(self.clock())
        except Exception:  # noqa: BLE001 - unknown
            return None
        if not isinstance(entry_id, str):
            return None
        return routers_to_confirm(
            self.hass,
            entry_id,
            wall=wall,
            dns=_asks_neighbours(record),
            placement=_asks_placement(record),
            placement_of=self._placement_tokens,
        )

    def _placement_tokens(self, entry_id: str) -> tuple[str, ...] | None:
        """The routers that might hang behind the router of ``entry_id``
        (:func:`placement_unsure_tokens`; one place to read them)."""
        return placement_unsure_tokens(self.hass, entry_id)

    def _neighbours_changed(
        self, record: RemediationAction, facts: hpf.PreflightFacts | None = None
    ) -> bool:
        """Whether the neighbours to confirm are no longer exactly the set
        the admin confirmed with the approval (review P2-1, docs 18.10):
        in ``facts`` (the last preflight; unknown counts as changed) and
        live now. False for an action that asks for no neighbours.
        Memory only, never raises."""
        if not _asks_routers(record):
            return False
        confirmed = frozenset(record.approval.neighbours_confirmed)
        if facts is not None:
            listed: set[str] = set()
            for asks, fact in (
                (_asks_neighbours(record), facts.dns_neighbours_unconfirmed),
                (_asks_placement(record), facts.dependants_unconfirmed),
            ):
                if not asks:
                    continue
                if not isinstance(fact.value, tuple):
                    return True
                listed.update(fact.value)
            if frozenset(listed) != confirmed:
                return True
        return self.neighbours_to_confirm(record) != confirmed

    def _neighbour_gate(self, record: RemediationAction) -> str | None:
        """The neighbours right before the call (second review P2-2): none
        may block (:data:`NEIGHBOUR_BLOCKS_CALL`), and the ones to confirm
        must still be exactly the confirmed set (:data:`NEIGHBOURS_CHANGED`,
        also when they cannot be read). None: the call may go on; always
        None for an action that asks for no neighbours. Memory only."""
        if not _asks_routers(record):
            return None
        try:
            entry_id = self.entry_for_router(record.router_id)
            wall = float(self.clock())
        except Exception:  # noqa: BLE001 - unknown
            return NEIGHBOURS_CHANGED
        if not isinstance(entry_id, str):
            return NEIGHBOURS_CHANGED
        live: set[str] = set()
        if _asks_neighbours(record):
            rows = classified_neighbours(self.hass, entry_id, wall=wall)
            if rows is None:
                return NEIGHBOURS_CHANGED
            if any(kind == NEIGHBOUR_BLOCKS for _token, _entry, kind in rows):
                return NEIGHBOUR_BLOCKS_CALL
            live.update(
                token for token, _entry, kind in rows if kind == NEIGHBOUR_UNCONFIRMED
            )
        if _asks_placement(record):
            # docs 18.12: the routers that might hang behind, read again
            unsure = self._placement_tokens(entry_id)
            if unsure is None:
                return NEIGHBOURS_CHANGED
            live.update(unsure)
        if frozenset(live) != frozenset(record.approval.neighbours_confirmed):
            return NEIGHBOURS_CHANGED
        return None

    def _still_proposed_now(self, record: RemediationAction) -> bool:
        """Whether the facts source proposes ``record``'s action again now.

        Same type and parameters, decided by the policy gate on the
        current evidence, and that decision still ``requires_approval``
        (review of the disabled-neighbour fix, P1-1: an insufficient or
        unsafe decision - a neighbour found to depend on the router, a
        situation no longer readable - stops the call); any error or
        difference is no (C2-I)."""
        source = self.execution_source or MemoryExecutionSource()
        try:
            candidate = source.candidate(self, record)
        except Exception as err:  # noqa: BLE001 - no candidate, no call
            _LOGGER.debug("Self-Healing: no candidate (%s)", type(err).__name__)
            return False
        return (
            isinstance(candidate, Candidate)
            and candidate.action.action_type == record.action_type
            and dict(candidate.action.params) == dict(record.params)
            and candidate.proposal.decision.outcome is DecisionOutcome.REQUIRES_APPROVAL
        )

    async def _async_execute(self, action_id: str) -> None:
        """APPROVED: last preflight, redeem, durable EXECUTING, one call."""
        record = self._still(action_id, ActionState.APPROVED)
        if record is None:
            self._cancel(action_id, "mode_changed")
            return
        try:
            facts = await self._preflight_facts(record)
        except Exception as err:  # noqa: BLE001 - nothing known: no call
            _LOGGER.debug(
                "Self-Healing: last preflight facts failed (%s)", type(err).__name__
            )
            self._cancel(action_id, PREFLIGHT_FACTS_FAILED)
            return
        record = self._still(action_id, ActionState.APPROVED)
        if record is None:
            self._cancel(action_id, "mode_changed")
            return
        result = hpf.run_preflight(
            facts, record.action_type, dict(record.params), approval=record
        )
        if result.fingerprint != record.state_fingerprint:
            self._cancel(action_id, "binding_changed")
            return
        if not result.clear:
            _LOGGER.debug(
                "Self-Healing: last preflight blocked (%s)", _blocking(result)
            )
            self._cancel(action_id, "last_preflight_blocked")
            return
        if not self._still_proposed_now(record):
            # C2-I review P2-2: the evidence (chain, WAN, the incident) is
            # not in the preflight facts; decide the candidate again so an
            # outside cause found since the approval stops the call
            _LOGGER.debug("Self-Healing: last preflight blocked (no candidate)")
            self._cancel(action_id, "last_preflight_blocked")
            return
        automatic = is_automatic(record)
        if automatic and not self._auto_still_safe(record):
            return
        if self._neighbours_changed(record, facts):
            # review P2-1: the call runs only over exactly the neighbours
            # the admin confirmed (another set or an unknown one stops it)
            self._cancel(action_id, NEIGHBOURS_CHANGED)
            return
        verified = await self._verified(CoreActor.for_module(MODULE))
        record = self._still(action_id, ActionState.APPROVED)
        if record is None or verified is None:
            self._cancel(
                action_id, "mode_changed" if verified else "engine_not_verified"
            )
            return
        # C2-H: the loop protection asked by the engine too, before the
        # approval is redeemed (the store asks again in the durable step)
        loop = self._loop_of(record, self.escalation())
        if loop is None:
            self._cancel(action_id, "loop_view_unknown")
            return
        if loop["blocked_by"] is not None:
            self._cancel(action_id, _code(loop["blocked_by"], "loop_blocked"))
            return
        binding = record.approval.binding_hash
        guard = self._guard_api()
        # an automatic repair has its own guard action: no single approval to
        # redeem, the grant and its use are audited by the core all the same
        guard_action = GUARD_AUTO_RESTART if automatic else GUARD_SERVICE_RESTART
        try:
            decision = guard.authorize(
                guard_action,
                record.router_id,
                verified,
                subject_id=action_id,
                checksum=binding,
                approval_id=record.approval.guard_approval_id,
            )
            if not decision.approved or decision.authorization is None:
                self._cancel(action_id, _code(decision.reason, "guard_denied"))
                return
            authorization = decision.authorization
            guard.consume(
                authorization,
                action=guard_action,
                router_id=record.router_id,
                checksum=binding,
            )
        except Exception as err:  # noqa: BLE001 - not redeemed: no call
            _LOGGER.debug(
                "Self-Healing: approval not redeemed (%s)", type(err).__name__
            )
            self._cancel(action_id, "guard_failed")
            return
        try:
            ticket = hexe.ExecutionTicket(
                key=hexe._ENGINE_KEY,
                action_id=action_id,
                router_id=record.router_id,
                action=hc.validate(record.action_type, dict(record.params)),
                binding_hash=binding,
                fingerprint=record.state_fingerprint,
                authorization_id=str(authorization.authorization_id),
            )
        except Exception as err:  # noqa: BLE001 - no ticket: no durable step
            _LOGGER.warning(
                "Self-Healing: no execution ticket (%s)", type(err).__name__
            )
            self._consumed_unused(record, "no_ticket")
            self._cancel(action_id, "no_ticket")
            return
        # the measurement before the call (C2-D2), kept with the intent; a
        # missing one makes the verification "cannot tell", never a success
        before = self._verify_snapshot(record)
        try:
            durable = await self.store.async_apply_durable(
                action_id,
                ActionState.EXECUTING,
                actor=Actor.ENGINE,
                ts=self.clock(),
                reason="intent_written",
                changes={
                    "preflight": result.to_model_checks(),
                    "verify": VerifyState(
                        before=None if before is None else before.to_storable()
                    ),
                },
            )
        except (HealStoreError, HealModelError) as err:
            # an admin cancelled meanwhile: the consumed authorization
            # expires unused, no call
            self._consumed_unused(record, "not_durable")
            _LOGGER.warning(
                "Self-Healing: approval consumed unused (%s)", type(err).__name__
            )
            # nothing happens if an admin already ended the record
            self._cancel(action_id, "not_durable")
            return
        if not durable.ok:
            self._consumed_unused(record, _code(durable.reason, "not_durable"))
            _LOGGER.warning(
                "Self-Healing: approval consumed unused (%s)", durable.reason
            )
            self._cancel(action_id, _code(durable.reason, "not_durable"))
            return
        record = durable.action
        rid = record.router_id
        # bound to this durable step (C2-E, P3-6): its write sequence number
        # and the attempt it booked; the executor checks both on the store
        try:
            ticket = replace(
                ticket,
                write_seq=durable.seq if type(durable.seq) is int else 0,
                attempt_no=record.execution.attempt_no,
            )
        except Exception as err:  # noqa: BLE001 - unbound: the executor refuses
            _LOGGER.warning(
                "Self-Healing: execution ticket not bound (%s)", type(err).__name__
            )
        outcome = await hexe.async_execute(
            ticket,
            self.store,
            self._router_api(rid),
            released=self.released(rid),
            clock=self.clock,
            # asked right before the call: the durable step awaited the
            # disk, and an admin may have set Observe or a hold meanwhile
            # (review of C2-D1, P1-1)
            gate=lambda: self._call_gate(rid, action_id),
        )
        self.counters["router_calls"] += int(outcome.called)
        if not outcome.called and outcome.refused in hexe.SETTLED_REFUSALS:
            # C2-H (review of C2-E P3-3): the executor refused this engine's
            # own ticket after the durable step: FAILED call_not_sent, never
            # left in EXECUTING
            await hexe.async_settle_unsent(
                ticket, self.store, outcome.refused, clock=self.clock
            )
        # the call's result (and a settled refusal) into the journal now,
        # not with the next tick (review of C2-H, P2-1)
        self._journal_signal_unless_swept()
        after = self.store.get(action_id)
        if after is not None and after.state is ActionState.FAILED:
            await self._async_escalate_failed(action_id)

    # -- the automatic (docs section 19) ----------------------------------------------

    def _auto_due(self) -> None:
        """Judge every open dnsmasq fault for the automatic (every tick).

        Memory only. The answer goes into the dry-run log; a repair starts
        only with both latches open and the router on Auto-Heal.
        """
        if not self.loaded or self.closed or not self.module_enabled():
            return
        changed = False
        open_faults: set[str] = set()
        for record in list(self.store.open_actions()):
            if (
                record.action_type != OBSERVE_ACTION
                or record.state is not ActionState.PROPOSED
                or record.incident_type != AUTO_INCIDENT
            ):
                continue
            open_faults.add(fault_key(record))
            result = self.auto_verdict(record)
            started: str | None = None
            if (
                result.allowed
                and self.auto_released(record.router_id)
                and hexe.write_path_open(SERVICE_RESTART)
                and self.effective_mode(record.router_id) is HealMode.AUTO_HEAL
                and self._router_loaded(record.router_id)
            ):
                started = self._auto_start(record)
            changed |= ha.note(
                self.store.auto_log,
                key=fault_key(record),
                router_id=record.router_id,
                result=result,
                now=round(self.clock(), 3),
                started=started,
            )
        changed |= ha.close_waiting(
            self.store.auto_log, open_faults, round(self.clock(), 3)
        )
        if changed:
            self.store.schedule()

    def _auto_start(self, record: RemediationAction) -> str | None:
        """Start the guarded path without asking (the new record's id)."""
        source = self.execution_source or MemoryExecutionSource()
        try:
            candidate = source.candidate(self, record)
        except Exception as err:  # noqa: BLE001 - no candidate, no repair
            _LOGGER.debug("Self-Healing: no candidate (%s)", type(err).__name__)
            return None
        if not isinstance(candidate, Candidate) or not _executable(candidate.action):
            return None
        done = self._start_preflight(record, candidate, Actor.ENGINE, AUTO_PREFLIGHT)
        if not done.ok or done.action is None:
            return None
        self.counters["auto_started"] += 1
        return done.action.action_id

    def auto_verdict(self, record: RemediationAction) -> ha.AutoVerdict:
        """What speaks against repairing ``record``'s fault without asking
        (memory only, never raises; an error is "unknown", which refuses)."""
        try:
            return ha.verdict(self._auto_facts(record))
        except Exception as err:  # noqa: BLE001 - unknown: ask a person
            self.counters["errors"] += 1
            _LOGGER.debug("Self-Healing: automatic unknown (%s)", type(err).__name__)
            return ha.verdict(ha.AutoFacts())

    def _auto_facts(self, record: RemediationAction) -> ha.AutoFacts:
        source = self.execution_source or MemoryExecutionSource()
        ask = getattr(source, "auto_facts", None)
        facts = ha.AutoFacts() if ask is None else ask(self, record)
        if facts.action_type is None:
            return facts
        rid, now = record.router_id, self.clock()
        others = [
            a for a in self.store.actions.values() if a.action_id != record.action_id
        ]
        automatic = [a for a in others if is_automatic(a)]
        recent = [
            a
            for a in automatic
            if any(
                h.to_state is ActionState.EXECUTING and now - h.ts < ha.WINDOW_S
                for h in a.history
            )
        ]
        start = self._fault_start(record)
        view = self.escalation()
        probe = RemediationAction.new(
            router_id=rid,
            action_type=facts.action_type,
            ts=now,
            actor=Actor.ENGINE,
            reason="candidate_of_record",
            params=dict(facts.params),
        )
        loop = self._loop_of(probe, view)
        return replace(
            facts,
            in_maintenance=(
                True if record.flags.in_maintenance else self._ni_maintenance(rid)
            ),
            fault_age_s=None if start is None else now - start,
            manual_write=(
                None
                if start is None
                else any(
                    w.router_id == rid and w.ts >= start - ha.MANUAL_QUIET_S
                    for w in self.store.loop.external_writes
                )
            ),
            other_routers_same_fault=len(
                {
                    a.router_id
                    for a in others
                    if a.router_id != rid
                    and a.incident_type == record.incident_type
                    and a.state not in TERMINAL_STATES
                }
            ),
            repair_running=any(a.state in _REPAIR_OPEN for a in others),
            # one try per fault, whatever became of it
            tried=any(a.incident_id == record.incident_id for a in automatic),
            router_24h=sum(a.router_id == rid for a in recent),
            fleet_24h=len(recent),
            loop_blocked=(
                None
                if loop is None
                else loop["blocked_by"] is not None or loop["fleet_paused"] is True
            ),
            findings=self.open_security_findings(rid),
        )

    def _fault_start(self, record: RemediationAction) -> float | None:
        """When the fault began: from the record, else from the observe
        record of the same incident (a candidate carries only its params)."""
        own = _incident_start(record)
        if own is not None or record.incident_id is None:
            return own
        starts = [
            at
            for a in self.store.actions.values()
            if a.action_type == OBSERVE_ACTION
            and a.router_id == record.router_id
            and a.incident_id == record.incident_id
            and a.incident_reopen == record.incident_reopen
            and (at := _incident_start(a)) is not None
        ]
        return max(starts, default=None)

    def _auto_still_safe(self, record: RemediationAction) -> bool:
        """The verdict again, right before a step; ends the record if not
        (the fault then waits for a person, never for a second try)."""
        result = self.auto_verdict(record)
        if result.allowed:
            return True
        _LOGGER.debug("Self-Healing: automatic stopped (%s)", ",".join(result.reasons))
        self._cancel(record.action_id, AUTO_NOT_SAFE)
        return False

    def _auto_approve(
        self, record: RemediationAction, binding: str, result: hpf.PreflightResult
    ) -> bool:
        """PREFLIGHT -> APPROVED on the admin's standing consent: bound to
        the state just checked and valid for a few minutes only."""
        if not self._auto_still_safe(record):
            return False
        # Only routers with an unsure place can be in this set now (the
        # verdict just refused every other one); bound to the call like an
        # admin's confirmation, so a change until then still stops it.
        neighbours = self.neighbours_to_confirm(record)
        if neighbours is None:
            self._cancel(record.action_id, AUTO_NOT_SAFE)
            return False
        approval = Approval(
            status=ApprovalStatus.APPROVED,
            binding_hash=binding,
            requested_by=Actor.ENGINE,
            decided_by=Actor.ENGINE,
            expires_at=self.clock() + AUTO_APPROVAL_TTL_S,
            neighbours_confirmed=tuple(sorted(neighbours)),
        )
        done = self._transition(
            record.action_id,
            ActionState.APPROVED,
            Actor.ENGINE,
            AUTO_APPROVED,
            {"preflight": result.to_model_checks(), "approval": approval},
        )
        if done is None:
            self._cancel(record.action_id, "approval_refused")
            return False
        self._journal_signal_unless_swept()
        return True

    async def async_set_automation(
        self,
        mode: HealMode,
        actor: Any,
        *,
        token_type: str,
        router_id: str | None = None,
        standing_consent: bool = False,
    ) -> FlowResult:
        """One choice for every loaded router, or for one (docs section 19):
        only watch, ask first, or repair the safe thing automatically. The
        last one needs the second latch and the admin's standing consent."""
        if not (self.any_released() if router_id is None else self.released(router_id)):
            return self._flow_refused(BLOCK_NOT_RELEASED)
        if not hexe.write_path_open(SERVICE_RESTART):
            return self._flow_refused(BLOCK_NO_WRITE_PATH)
        _admin, refused = await self._admin_session(actor, token_type)
        if refused is not None:
            return self._flow_refused(refused)
        if type(mode) is not HealMode:
            return self._flow_refused("mode_not_allowed")
        wanted = self.router_ids() if router_id is None else [router_id]
        # on trial "every router" means every router on trial
        targets = [
            rid for rid in wanted if self._router_loaded(rid) and self.released(rid)
        ]
        if mode is HealMode.AUTO_HEAL:
            if not all(map(self.auto_released, targets or wanted)):
                return self._flow_refused(AUTO_NOT_RELEASED)
            if standing_consent is not True:
                return self._flow_refused("consent_missing")
        if not self.loaded or self.closed:
            return self._flow_refused("unknown_router")
        if not targets:
            return self._flow_refused("router_not_loaded")
        for rid in targets:
            # every router's change is its own audited admin step
            _verified, refused = await self._admin(actor, rid, rid)
            if refused is not None:
                return self._flow_refused(refused)
        settings = self.store.settings
        routers = dict(settings.routers)
        for rid in targets:
            routers[rid] = replace(settings.router(rid), mode=mode)
        try:
            self.store.set_settings(replace(settings, routers=routers))
        except (HealStoreError, HealModelError):
            return self._flow_refused("settings_refused")
        for rid in targets:
            self._audit_step(
                AUDIT_ADMIN_STEP, rid, _verified, {"code": f"mode_{mode.value}"}
            )
        self._journal_signal_unless_swept()
        return FlowResult(ok=True, code=f"mode_{mode.value}")

    # -- the verification after a call (C2-D2) ------------------------------------------

    def _verify_snapshot(self, record: RemediationAction) -> hv.VerifySnapshot | None:
        """The verification snapshot of ``record``'s router (memory only);
        None when the source has none or fails (never raises)."""
        source = self.execution_source or MemoryExecutionSource()
        take = getattr(source, "verify_snapshot", None)
        if take is None:
            return None
        try:
            snap = take(self, record, safe_now=self.store.now(), wall_now=self.clock())
        except Exception as err:  # noqa: BLE001 - no snapshot: "cannot tell"
            _LOGGER.debug(
                "Self-Healing: no verification snapshot (%s)", type(err).__name__
            )
            return None
        return snap if type(snap) is hv.VerifySnapshot else None

    def _verify_due(self) -> None:
        """Judge every record in VERIFYING (on start and every tick).

        Only judges: never a router call, never a new attempt. A record
        whose own step still runs (the call) waits for the next tick.
        """
        if not self.loaded or self.closed:
            return
        for action in list(self.store.actions.values()):
            if action.state is ActionState.VERIFYING:
                step = self._async_judge
            elif action.state is ActionState.FAILED:
                step = self._async_escalate_failed
            else:
                continue
            running = self._flow_tasks.get(action.action_id)
            if running is not None and not running.done():
                continue
            self._spawn(action.action_id, step(action.action_id))

    def _verify_inputs(
        self, record: RemediationAction, safe: float
    ) -> tuple[hv.VerifySnapshot | None, hv.VerifySnapshot | None, CallResult | None]:
        """(before, after, call result) for one judgement."""
        before: hv.VerifySnapshot | None = None
        if record.verify.before is not None:
            try:
                before = hv.VerifySnapshot.from_storable(dict(record.verify.before))
            except (hv.VerifyError, TypeError, ValueError):
                before = None  # a damaged measurement: "cannot tell"
        live = self._verify_snapshot(record)
        after = None if live is None else live.hashed()
        call = record.execution.call_result
        if call is None and hc.CATALOG[record.action_type].writes:
            # the call's result is not known (a restart): it may have run
            call = CallResult.INCONCLUSIVE
        return before, after, call

    def _verify_plan_end(self, action_id: str, safe: float, end: float) -> None:
        """Plan the judgements around the end of the window when the next
        tick would miss it (memory only; a restart judges on the tick and
        ends "cannot tell" at worst, never a success)."""
        left = end - safe
        if not 0 < left < TICK_S:
            return
        wakes = []
        if left > VERIFY_END_LEAD_S:
            wakes.append(end - VERIFY_END_LEAD_S)
        wakes.append(end + VERIFY_END_LAG_S)
        if self._verify_wakes.get(action_id) == wakes:
            return
        self._verify_forget(action_id, keep_snapshot=True)
        self._verify_wakes[action_id] = wakes
        self._verify_timers[action_id] = [
            async_call_later(
                self.hass,
                max(0.0, at - safe),
                partial(self._on_verify_wake, action_id),
            )
            for at in wakes
        ]

    @callback
    def _on_verify_wake(self, action_id: str, _now: Any = None) -> None:
        """A planned judgement around the end of the window."""
        self._guard("verification wake", self._verify_wake, action_id)

    def _verify_wake(self, action_id: str) -> None:
        """Judge ``action_id`` now unless its own step still runs."""
        if not self.loaded or self.closed:
            return
        record = self.store.get(action_id)
        if record is None or record.state is not ActionState.VERIFYING:
            self._verify_forget(action_id)
            return
        running = self._flow_tasks.get(action_id)
        if running is not None and not running.done():
            return
        self._spawn(action_id, self._async_judge(action_id))

    def _verify_forget(self, action_id: str, *, keep_snapshot: bool = False) -> None:
        """Drop the planned judgements (and the kept snapshot) of a record."""
        for unsub in self._verify_timers.pop(action_id, []):
            with contextlib.suppress(Exception):
                unsub()
        self._verify_wakes.pop(action_id, None)
        if not keep_snapshot:
            self._verify_kept.pop(action_id, None)
            self._verify_started.pop(action_id, None)

    async def _async_judge(self, action_id: str) -> None:
        """One judgement of a record in VERIFYING; a final one ends it.

        The end and its outcome (``heal_escalation.apply_outcome``) are one
        durable write (AK7). An interrupted record (a restart) is never
        credited and never resolved or failed: it ends needing a person or
        escalated, both with a hold (AK5). Unknown is never a success.
        """
        record = self.store.get(action_id)
        if record is None or record.state is not ActionState.VERIFYING or self.closed:
            self._verify_forget(action_id)
            return
        self.counters["verify_runs"] += 1
        safe = self.store.now()
        started = record.verify.started_at
        if started is None:
            # interrupted before the call's end was written: the window
            # starts at the first look after the restart (memory only; the
            # model changes ``verify`` with a transition only, so the start is
            # written with the end). Never credited: the result is unknown.
            started = self._verify_started.setdefault(action_id, safe)
            record = replace(record, verify=replace(record.verify, started_at=started))
            intent = record.execution.intent_written_at
            if intent is not None and self.clock() - intent > VERIFY_OVERDUE_S:
                # restarts kept moving the window (review C2-D2 P3-3): the
                # wall time since the intent bounds it; ends needing a person
                await self._async_end(
                    record,
                    ActionState.MANUAL_RECOVERY_REQUIRED,
                    "verify_overdue",
                    None,
                )
                return
        result: hv.VerifyResult | None
        try:
            before, after, call = self._verify_inputs(record, safe)

            def judged(snap: hv.VerifySnapshot | None) -> hv.VerifyResult:
                return hv.verify(
                    action_id=action_id,
                    action_type=record.action_type,
                    params=dict(record.params),
                    call_result=call,
                    before=before,
                    after=snap,
                    started_at=started,
                    judged_at=max(safe, started),
                )

            result = judged(after)
            kept = self._verify_kept.get(action_id)
            if (
                result.reasons == ("after_snapshot_beyond_max_wait",)
                and kept is not None
            ):
                # the end of the window passed between two looks: judge the
                # last evidence taken inside it (heal_verify checks its age)
                result = judged(kept)
            elif after is not None and after.taken_at <= result.max_wait_until:
                self._verify_kept[action_id] = after
        except Exception as err:  # noqa: BLE001 - judged as overdue below
            self.counters["verify_errors"] += 1
            _LOGGER.warning(
                "Self-Healing: verification failed (%s)", type(err).__name__
            )
            result = None
        if result is not None and not result.final:
            # not final yet: nothing is written (``verify`` changes only with
            # a transition); the next look judges again
            if safe - started <= VERIFY_OVERDUE_S:
                self._verify_plan_end(action_id, safe, result.max_wait_until)
                return
            result = None
        if result is None:
            if safe - started <= VERIFY_OVERDUE_S:
                return
            await self._async_end(
                record, ActionState.MANUAL_RECOVERY_REQUIRED, "verify_overdue", None
            )
            return
        planned = hv.planned_end(
            result,
            from_state=ActionState.VERIFYING,
            interrupted=record.flags.interrupted,
        )
        state = ActionState.MANUAL_RECOVERY_REQUIRED
        if planned is not None and planned.state is not None:
            state = planned.state
        if record.flags.interrupted and state is not ActionState.ESCALATED:
            # unclear whether the call ran: never resolved, never failed
            state = ActionState.MANUAL_RECOVERY_REQUIRED
        reason = f"verified_{result.verdict_key}"[:96]
        if state is ActionState.FAILED:
            # FAILED is no end: it is written, then escalated (no rollback
            # mechanism exists) together with the outcome
            failed = await self._async_failed(record, reason, result)
            if failed is not None:
                await self._async_escalate_failed(failed.action_id)
            return
        await self._async_end(record, state, reason, result)

    def _verified_changes(
        self,
        record: RemediationAction,
        result: hv.VerifyResult | None,
        *,
        credited: bool,
    ) -> dict[str, Any]:
        """The verification fields a final judgement writes."""
        verify = replace(
            record.verify,
            final=True,
            credited_to_action=credited,
            judged_at=self.store.now(),
        )
        changes: dict[str, Any] = {}
        if result is not None:
            verify = replace(
                verify,
                attribution=result.attribution.value,
                escalate=result.escalate,
                verdict=result.verdict_key,
                binding_hash=result.binding,
            )
            changes["verification"] = result.to_verification()
        changes["verify"] = verify
        return changes

    async def _async_failed(
        self, record: RemediationAction, reason: str, result: hv.VerifyResult
    ) -> RemediationAction | None:
        """VERIFYING -> FAILED with the verdict (durable; None: not written)."""
        try:
            durable = await self.store.async_apply_durable(
                record.action_id,
                ActionState.FAILED,
                actor=Actor.ENGINE,
                ts=self.clock(),
                reason=reason,
                changes=self._verified_changes(record, result, credited=False),
            )
        except (HealStoreError, HealModelError) as err:
            self.counters["verify_end_failed"] += 1
            _LOGGER.warning(
                "Self-Healing: verification end not written (%s)", type(err).__name__
            )
            return None
        if not durable.ok:
            self.counters["verify_end_failed"] += 1
            _LOGGER.warning(
                "Self-Healing: verification end not written (%s)", durable.reason
            )
            return None
        self._verify_forget(record.action_id)
        return durable.action

    async def _async_escalate_failed(self, action_id: str) -> None:
        """FAILED -> ESCALATED with the outcome in one durable write: there
        is no rollback mechanism (Phase 7); the router is held unless the
        router refused the call cleanly (``hold_reason_for``)."""
        record = self.store.get(action_id)
        if record is None or record.state is not ActionState.FAILED or self.closed:
            return
        # a call that was never sent ends with its own reason and is no
        # failure for the loop protection (C2-E, P3-2)
        reason = "call_not_sent" if never_sent(record) else "failed_no_rollback"
        await self._async_end(record, ActionState.ESCALATED, reason, None)

    async def _async_end(
        self,
        record: RemediationAction,
        state: ActionState,
        reason: str,
        result: hv.VerifyResult | None,
    ) -> None:
        """Write the end and its outcome in one durable write (I-2)."""
        credited = (
            result is not None
            and result.credited_to_action
            and state is ActionState.RESOLVED
            and not record.flags.interrupted
        )
        if result is None and record.verify.final:
            changes: dict[str, Any] = {}  # the verdict is already written
        else:
            changes = self._verified_changes(record, result, credited=credited)
        try:
            durable = await self.store.async_apply_durable_end(
                record.action_id,
                state,
                actor=Actor.ENGINE,
                ts=self.clock(),
                reason=reason,
                changes=changes,
            )
        except (HealStoreError, HealModelError) as err:
            self.counters["verify_end_failed"] += 1
            _LOGGER.warning(
                "Self-Healing: verification end not written (%s)", type(err).__name__
            )
            return
        if not durable.ok:
            # stays in VERIFYING: judged again on the next tick
            self.counters["verify_end_failed"] += 1
            _LOGGER.warning(
                "Self-Healing: verification end not written (%s)", durable.reason
            )
            return
        self._verify_forget(record.action_id)
        self.counters["verify_ended"] += 1
        self._journal_signal_unless_swept()

    def _call_gate(self, router_id: str, action_id: str | None = None) -> str | None:
        """Why the router must not be called now (None: it may).

        Synchronous and from memory only, asked right before the call with
        nothing awaited in between (C2-E, P3-4): the engine runs, the router
        is in Approval (no hold, no fleet pause), no neighbour blocks and
        the neighbours to confirm are still exactly the confirmed set
        (:meth:`_neighbour_gate`, docs 18.10), no maintenance is known,
        no breaker of the record's keys is open (stored or derived; an
        unknown loop view blocks) and no Security Center finding vetoes.
        Unknown maintenance or findings stop it too (fail closed, review of
        C2-E P3-2): the state may have changed since the last preflight.
        """
        if not self.released(router_id):
            return BLOCK_NOT_RELEASED
        if self.closed:
            return "engine_stopped"
        if action_id is None:
            return None if self._approval_mode(router_id) else "mode_changed"
        record = self.store.get(action_id)
        if record is None or record.router_id != router_id:
            return "record_gone"
        if not self._mode_permits(record):
            return "mode_changed"
        if record.flags.in_maintenance:
            return BLOCK_IN_MAINTENANCE
        neighbours = self._neighbour_gate(record)
        if neighbours is not None:
            return neighbours
        maintenance = self._ni_maintenance(router_id)
        if maintenance is None:
            return "maintenance_unknown"
        if maintenance:
            return BLOCK_IN_MAINTENANCE
        keys = tuple(record.loop_keys)
        stored = self.store.loop.breakers
        if any(
            (br := stored.get(k)) is not None and br.state is BreakerState.OPEN
            for k in keys
        ):
            return "breaker_open"
        view = self.escalation()
        if view is None:
            return "loop_view_unknown"
        if any(view.phase(k) is hx.BreakerPhase.OPEN for k in keys):
            return "breaker_open"
        findings = self.open_security_findings(router_id)
        if findings is None:
            return "security_unknown"
        if findings > 0:
            return "security_veto"
        return None

    async def async_reject(
        self, action_id: str, actor: Any, *, token_type: str
    ) -> FlowResult:
        """An admin rejects a waiting record (route C2-E)."""
        return await self._async_admin_end(
            action_id,
            actor,
            token_type,
            ActionState.REJECTED,
            (ActionState.WAITING_APPROVAL,),
            "rejected_by_admin",
        )

    async def async_cancel(
        self, action_id: str, actor: Any, *, token_type: str
    ) -> FlowResult:
        """An admin cancels a record before its call (route C2-E)."""
        return await self._async_admin_end(
            action_id,
            actor,
            token_type,
            ActionState.CANCELLED,
            tuple(_FLOW_CANCELLABLE),
            "cancelled_by_admin",
        )

    async def async_escalate(
        self, action_id: str, actor: Any, *, token_type: str
    ) -> FlowResult:
        """An admin hands a record to manual handling (route C2-E)."""
        return await self._async_admin_end(
            action_id,
            actor,
            token_type,
            ActionState.ESCALATED,
            (ActionState.PROPOSED, ActionState.WAITING_APPROVAL, ActionState.FAILED),
            "escalated_by_admin",
        )

    async def _async_admin_end(
        self,
        action_id: str,
        actor: Any,
        token_type: str,
        to_state: ActionState,
        allowed: tuple[ActionState, ...],
        reason: str,
    ) -> FlowResult:
        if not self._record_released(action_id):
            return self._flow_refused(BLOCK_NOT_RELEASED)
        if not hexe.write_path_open(SERVICE_RESTART):
            return self._flow_refused(BLOCK_NO_WRITE_PATH)
        _admin, refused = await self._admin_session(actor, token_type)
        if refused is not None:
            return self._flow_refused(refused)
        record = self.store.get(action_id) if self.loaded and not self.closed else None
        if record is None:
            return self._flow_refused("unknown_action")
        if record.state not in allowed:
            return self._flow_refused("state_not_allowed", record)
        verified, refused = await self._admin(actor, record.router_id, action_id)
        if refused is not None:
            return self._flow_refused(refused, record)
        record = self.store.get(action_id)
        if record is None or record.state not in allowed:
            return self._flow_refused("state_not_allowed", record)
        changes: dict[str, Any] | None = None
        ap = record.approval
        if ap.status is ApprovalStatus.PENDING and ap.guard_approval_id is not None:
            if to_state is ActionState.REJECTED:
                with contextlib.suppress(Exception):
                    self._guard_api().reject(ap.guard_approval_id, actor=verified)
            changes = {
                "approval": replace(
                    ap,
                    status=(
                        ApprovalStatus.REJECTED
                        if to_state is ActionState.REJECTED
                        else ApprovalStatus.INVALIDATED
                    ),
                    decided_by=Actor.ADMIN,
                )
            }
        elif ap.status is ApprovalStatus.APPROVED:
            changes = {"approval": replace(ap, status=ApprovalStatus.INVALIDATED)}
        done = self._transition(action_id, to_state, Actor.ADMIN, reason, changes)
        if done is None:
            return self._flow_refused("transition_refused", self.store.get(action_id))
        self._journal_signal_unless_swept()
        return FlowResult(ok=True, code=reason, action=done)

    async def async_set_mode(
        self, router_id: str, mode: HealMode, actor: Any, *, token_type: str
    ) -> FlowResult:
        """An admin sets a router's mode: Observe or Approval (route C2-E);
        Auto-Heal is refused in C2. Only for a router the core knows and
        whose entry is loaded now (P3-8)."""
        if not self.released(router_id):
            return self._flow_refused(BLOCK_NOT_RELEASED)
        if not hexe.write_path_open(SERVICE_RESTART):
            return self._flow_refused(BLOCK_NO_WRITE_PATH)
        _admin, refused = await self._admin_session(actor, token_type)
        if refused is not None:
            return self._flow_refused(refused)
        if mode not in (HealMode.OBSERVE, HealMode.APPROVAL):
            return self._flow_refused("mode_not_allowed")
        if (
            not is_valid_id(router_id, ROUTER_ID_PREFIX)
            or not self.loaded
            or self.closed
        ):
            return self._flow_refused("unknown_router")
        if not self._router_loaded(router_id):
            return self._flow_refused("router_not_loaded")
        _verified, refused = await self._admin(actor, router_id, router_id)
        if refused is not None:
            return self._flow_refused(refused)
        settings = self.store.settings
        routers = dict(settings.routers)
        routers[router_id] = replace(settings.router(router_id), mode=mode)
        try:
            self.store.set_settings(replace(settings, routers=routers))
        except (HealStoreError, HealModelError):
            return self._flow_refused("settings_refused")
        self._journal_signal_unless_swept()
        return FlowResult(ok=True, code=f"mode_{mode.value}")

    async def async_release_hold(
        self, router_id: str, actor: Any, *, token_type: str
    ) -> FlowResult:
        """An admin releases a router's hold (route C2-E; the fleet's hold
        stays with ``admin_release_stuck`` and the store until C2-H). A
        router that is no longer loaded can be released too (its hold must
        not outlive it)."""
        if not self.released(router_id):
            return self._flow_refused(BLOCK_NOT_RELEASED)
        if not hexe.write_path_open(SERVICE_RESTART):
            return self._flow_refused(BLOCK_NO_WRITE_PATH)
        _admin, refused = await self._admin_session(actor, token_type)
        if refused is not None:
            return self._flow_refused(refused)
        if (
            not self.loaded
            or self.closed
            or not is_valid_id(router_id, ROUTER_ID_PREFIX)
        ):
            return self._flow_refused("unknown_router")
        _verified, refused = await self._admin(actor, router_id, router_id)
        if refused is not None:
            return self._flow_refused(refused)
        try:
            released = self.store.release_hold(
                router_id, actor=Actor.ADMIN, ts=self.clock()
            )
        except (HealStoreError, HealModelError):
            return self._flow_refused("release_refused")
        if released:
            self._audit_step(
                AUDIT_ADMIN_STEP, router_id, _verified, {"code": "hold_released"}
            )
        self._journal_signal_unless_swept()
        return FlowResult(ok=released, code="hold_released" if released else "no_hold")

    async def _admin_loop_step(self, actor: Any, token_type: Any) -> str | None:
        """The common start of an admin step on the loop protection (C2-H):
        latch, write path, admin user with a login session, engine loaded."""
        if not self.any_released():
            return BLOCK_NOT_RELEASED
        if not hexe.write_path_open(SERVICE_RESTART):
            return BLOCK_NO_WRITE_PATH
        _admin, refused = await self._admin_session(actor, token_type)
        if refused is not None:
            return refused
        if not self.loaded or self.closed:
            return "not_running"
        return None

    async def async_release_fleet_hold(
        self, actor: Any, *, token_type: str
    ) -> FlowResult:
        """An admin releases the fleet-wide hold (C2-H; a damaged or lost
        store holds the fleet). The fleet pause of Auto-Heal ends on the
        safety clock by itself and is not released here."""
        refused = await self._admin_loop_step(actor, token_type)
        if refused is not None:
            return self._flow_refused(refused)
        verified, refused = await self._admin(actor, FLEET_ROUTER_ID, FLEET_ROUTER_ID)
        if refused is not None:
            return self._flow_refused(refused)
        try:
            released = self.store.release_hold(None, actor=Actor.ADMIN, ts=self.clock())
        except (HealStoreError, HealModelError):
            return self._flow_refused("release_refused")
        if not released:
            return FlowResult(ok=False, code="no_fleet_hold")
        self._audit_step(
            AUDIT_ADMIN_STEP, None, verified, {"code": "fleet_hold_released"}
        )
        self._journal_signal_unless_swept()
        return FlowResult(ok=True, code="fleet_hold_released")

    async def async_acknowledge_breaker(
        self,
        router_id: str,
        action_type: str,
        component: str,
        actor: Any,
        *,
        token_type: str,
    ) -> FlowResult:
        """An admin acknowledges an open breaker (C2-H; the only way a
        breaker closes). The key is (router, action, component) as the
        reading answers list it under ``escalation.keys``; only an open
        one (stored or derived from the records) is acknowledged. A router
        that is no longer loaded can be acknowledged too."""
        refused = await self._admin_loop_step(actor, token_type)
        if refused is not None:
            return self._flow_refused(refused)
        if not is_valid_id(router_id, ROUTER_ID_PREFIX):
            return self._flow_refused("unknown_router")
        key = (router_id, action_type, component)
        view = self.escalation()
        if view is None:
            return self._flow_refused("loop_view_unknown")
        if view.phase(key) is not hx.BreakerPhase.OPEN:
            return self._flow_refused("breaker_not_open")
        verified, refused = await self._admin(actor, router_id, router_id)
        if refused is not None:
            return self._flow_refused(refused)
        view = self.escalation()  # after the awaits
        if view is None or view.phase(key) is not hx.BreakerPhase.OPEN:
            return self._flow_refused("breaker_not_open")
        try:
            self.store.acknowledge_breaker(key, actor=Actor.ADMIN, ts=self.clock())
        except (HealStoreError, HealModelError, hx.EscalationError, ValueError):
            return self._flow_refused("acknowledge_refused")
        self._audit_step(
            AUDIT_ADMIN_STEP,
            router_id,
            verified,
            {
                "code": "breaker_acknowledged",
                "action_type": _code(action_type, "unknown"),
                "component": _code(component, "unknown"),
            },
        )
        self._journal_signal_unless_swept()
        return FlowResult(ok=True, code="breaker_acknowledged")

    async def async_release_stuck(
        self, action_id: str, actor: Any, *, token_type: str
    ) -> FlowResult:
        """An admin ends a record that hangs in EXECUTING, VERIFYING or
        ROLLING_BACK (C2-H): it becomes MANUAL_RECOVERY_REQUIRED (outcome
        unknown, never a success, never a new call) and the router stays
        held until an admin releases it. Refused while a step of the record
        still runs in this engine (``action_busy``)."""
        refused = await self._admin_loop_step(actor, token_type)
        if refused is not None:
            return self._flow_refused(refused)
        record = self.store.get(action_id)
        if record is None:
            return self._flow_refused("unknown_action")
        if record.state not in IN_FLIGHT_STATES:
            return self._flow_refused("state_not_allowed", record)
        if self._flow_busy(action_id):
            return self._flow_refused("action_busy", record)
        verified, refused = await self._admin(actor, record.router_id, action_id)
        if refused is not None:
            return self._flow_refused(refused, record)
        record = self.store.get(action_id)  # after the awaits
        if record is None or record.state not in IN_FLIGHT_STATES:
            return self._flow_refused("state_not_allowed", record)
        if self._flow_busy(action_id):
            return self._flow_refused("action_busy", record)
        try:
            done = self.store.admin_release_stuck(
                action_id, actor=Actor.ADMIN, ts=self.clock()
            )
        except (HealStoreError, HealModelError):
            return self._flow_refused("release_refused", self.store.get(action_id))
        self._verify_forget(action_id)
        self._audit_step(
            AUDIT_ADMIN_STEP,
            done.router_id,
            verified,
            {"code": "stuck_released", "action_id": action_id},
        )
        self._journal_signal_unless_swept()
        return FlowResult(ok=True, code="stuck_released", action=done)

    def _flow_busy(self, action_id: str) -> bool:
        """A background step of the record runs in this engine now."""
        running = self._flow_tasks.get(action_id)
        return running is not None and not running.done()

    # -- close and reconcile -----------------------------------------------------------

    def _close(self, action: RemediationAction, reason: str) -> bool:
        if action.state not in _CLOSABLE:
            return False
        try:
            self.store.apply(
                action.action_id,
                ActionState.CANCELLED,
                actor=Actor.ENGINE,
                ts=self.clock(),
                reason=reason,
            )
        except (HealStoreError, HealModelError) as err:
            _LOGGER.debug("Self-Healing: not closed (%s)", type(err).__name__)
            return False
        self.counters["closed"] += 1
        return True

    def _close_incident(self, inc: Any, reason: str) -> bool:
        """Close the open records of one incident; True if any closed.

        Only records of this incident: another incident with the same id
        (NI reset) is closed as gone by the reconcile (package X, d).
        """
        closed = False
        for action in self.store.open_actions():
            if (
                action.incident_id == inc.id
                and action.action_type == OBSERVE_ACTION
                and self._matches(action, inc)
            ):
                closed = self._close(action, reason) or closed
        return closed

    def reconcile(self) -> None:
        """Bring the open records in line with Network Intelligence.

        Without a loaded NI nothing is closed or made (unknown is not
        "cleared"). A record whose incident resolved, was ignored, is gone
        or became a silent child is closed; one left in DETECTED or
        ANALYZED (a restart between the steps) moves on. Deferred incidents
        are retried, then announced roots without a record are adopted.
        """
        ni = self._ni()
        if ni is None:
            return
        known = self._incidents(ni)
        for action in self.store.open_actions():
            if action.action_type != OBSERVE_ACTION or action.incident_id is None:
                continue
            if action.state not in _CLOSABLE:
                continue  # a later package's state: never touched here
            inc = known.get(action.incident_id)
            status = _value(getattr(inc, "status", None))
            if inc is None or not self._matches(action, inc):
                self._close(action, "incident_gone")
            elif status in _CLOSED_STATUS:
                self._close(action, _CLOSED_STATUS[status])
            elif self._is_child(ni, inc, known):
                self._close(action, "incident_now_child")
            elif action.state is not ActionState.PROPOSED:
                self._advance(action.action_id, inc, ni)
        index = self._periods()
        self._retry_pending(ni, known, index)
        self._adopt(ni, known, index)

    def _adopt(
        self,
        ni: Any,
        known: Mapping[str, Any],
        index: dict[str, list[RemediationAction]] | None = None,
    ) -> None:
        """Announced active roots on one loaded router without a record of
        their open period get one (review of PR #78).

        Deferred incidents are lost on a restart and NI announces an
        incident once per open period (stored), so without this an open
        incident would never get its record. The same path and guards as
        an announcement (:meth:`_detect`), at most ``RECONCILE_MAX`` new
        records per call, skips not counted. Memory only; an incident still
        waiting for the same holder is not looked at again (package X, c).
        """
        if not self.module_enabled():
            return
        if index is None:
            index = self._periods()
        created = 0
        for inc in known.values():
            if created >= RECONCILE_MAX:
                return
            incident_id = getattr(inc, "id", None)
            if not isinstance(incident_id, str) or incident_id in self._pending:
                continue
            if _value(getattr(inc, "status", None)) != _ACTIVE_STATUS:
                continue
            if self._recorded(inc, None, index):
                continue
            if self._still_waiting(inc):
                continue
            if not self._announced(ni, inc):
                continue
            outcome = self._detect(
                inc, ni, known, reason="incident_reconciled", count=False, index=index
            )
            if outcome == "created":
                created += 1
                self.counters["reconciled"] += 1

    def _retry_pending(
        self,
        ni: Any = None,
        known: Mapping[str, Any] | None = None,
        index: dict[str, list[RemediationAction]] | None = None,
    ) -> None:
        if not self._pending:
            return
        if ni is None:
            ni = self._ni()
            if ni is None:
                return
        if known is None:
            known = self._incidents(ni)
        if index is None:
            index = self._periods()
        for incident_id in list(self._pending):
            inc = known.get(incident_id)
            if inc is None or _value(getattr(inc, "status", None)) != _ACTIVE_STATUS:
                self._pending.pop(incident_id, None)
                continue
            if self._still_waiting(inc):
                continue  # same holder: nothing changed (package X, c)
            outcome = self._detect(
                inc, ni, known, reason="incident_deferred", deferred=True, index=index
            )
            if outcome != "deferred":
                self._pending.pop(incident_id, None)

    # -- reading for routes and diagnostics --------------------------------------------

    def router_ids(self) -> list[str]:
        """Loaded routers first, then routers that only have records."""
        out: dict[str, bool] = {}
        for entry_id in sorted(self.entries):
            rid = self.router_id_for_entry(entry_id)
            if rid is not None:
                out[rid] = True
        for action in self.store.actions.values():
            out.setdefault(action.router_id, False)
        for rid in self.store.settings.routers:
            out.setdefault(rid, False)
        return list(out)

    def last_activity(self) -> float | None:
        """Wall time of the newest transition of any record."""
        stamps = [a.updated_at for a in self.store.actions.values()]
        return max(stamps) if stamps else None

    def pending_count(self) -> int:
        """Deferred root incidents waiting for their router's record."""
        return len(self._pending)

    def stats(self) -> dict[str, Any]:
        """Counters and sizes (no ids)."""
        mono = self._mono()
        return {
            "loaded": self.loaded,
            "routers_loaded": len(self.entries),
            "core_bound": self._api is not None,
            "pending": len(self._pending),
            "tick_s": TICK_S,
            "last_tick_s_ago": (
                None
                if mono is None or self.last_tick_mono is None
                else round(max(0.0, mono - self.last_tick_mono), 1)
            ),
            "decider": type(self.decider).__name__,
            **self.counters,
            **(
                dict(self.decider.counters)
                if isinstance(self.decider, PolicyDecider)
                else {}
            ),
            **({"journal": self.journal.stats()} if self.journal is not None else {}),
        }


def count_by_state(actions: Iterable[RemediationAction]) -> dict[str, int]:
    """Records per state (every state listed, terminal ones too)."""
    counts = dict.fromkeys((s.value for s in ActionState), 0)
    for action in actions:
        counts[action.state.value] += 1
    return counts


def open_count(actions: Iterable[RemediationAction]) -> int:
    """Records not in a terminal state."""
    return sum(1 for a in actions if a.state not in TERMINAL_STATES)


# --- life cycle -------------------------------------------------------------------------

_LOCK_KEY: Final = f"{DOMAIN}_self_healing_lock"


@callback
def async_get_self_healing(hass: HomeAssistant) -> HealEngine | None:
    """The running engine, or None (off, or no router loaded)."""
    engine = hass.data.get(DATA_SELF_HEALING_ENGINE)
    return engine if isinstance(engine, HealEngine) and not engine.closed else None


def _lock(hass: HomeAssistant) -> asyncio.Lock:
    lock = hass.data.get(_LOCK_KEY)
    if not isinstance(lock, asyncio.Lock):
        lock = hass.data[_LOCK_KEY] = asyncio.Lock()
    return lock


# The states of an entry whose own setup calls async_setup_self_healing:
# SETUP_IN_PROGRESS while async_setup_entry runs, LOADED on a later call.
_SETUP_STATES: Final = (ConfigEntryState.SETUP_IN_PROGRESS, ConfigEntryState.LOADED)
_NO_CONFIG_DIR_KEY: Final = f"{DOMAIN}_self_healing_no_config_dir"


def _loaded_entry_ids(hass: HomeAssistant) -> list[str]:
    """Entries that are LOADED and have run their setup (runtime data with a
    coordinator). Runtime data alone is not enough: a setup that failed
    after setting it leaves it behind (review of PR #78)."""
    out: list[str] = []
    for entry in _entries(hass):
        if getattr(entry, "disabled_by", None) is not None:
            continue
        if getattr(entry, "state", None) is not ConfigEntryState.LOADED:
            continue
        runtime = getattr(entry, "runtime_data", None)
        if getattr(runtime, "coordinator", None) is not None:
            out.append(entry.entry_id)
    return out


def _config_dir_usable(hass: HomeAssistant) -> bool:
    """HA's Store writes below ``hass.config.config_dir``; without a real
    one (a mocked hass) it would write into the working directory. No
    engine then, said once per instance."""
    config_dir = getattr(getattr(hass, "config", None), "config_dir", None)
    if isinstance(config_dir, str) and config_dir:
        return True
    if not hass.data.get(_NO_CONFIG_DIR_KEY):
        hass.data[_NO_CONFIG_DIR_KEY] = True
        _LOGGER.warning("Self-Healing not started: no configuration directory")
    return False


async def _async_engine(hass: HomeAssistant) -> HealEngine | None:
    engine = async_get_self_healing(hass)
    if engine is None:
        if not _config_dir_usable(hass):
            return None
        # the policy of package D decides (package X) on the facts in memory
        # (package C2-C); the C1 default stays the fallback when it fails
        engine = HealEngine(
            hass,
            decider=PolicyDecider(MemoryFactsProvider(hass)),
            journal=HealJournal(hass),
        )
        hass.data[DATA_SELF_HEALING_ENGINE] = engine
        try:
            await engine.async_start()
        except Exception:
            hass.data.pop(DATA_SELF_HEALING_ENGINE, None)
            with contextlib.suppress(Exception):
                await engine.async_stop()
            raise
        from .heal_views import async_register_self_healing_views

        async_register_self_healing_views(hass)
        _sync_entities(hass)
    return engine


def _sync_entities(hass: HomeAssistant) -> None:
    """Create the read-only entities of package K1 (never raises)."""
    try:
        from .heal_entities import async_sync_heal_entities

        async_sync_heal_entities(hass)
    except Exception as err:  # noqa: BLE001 - the engine runs without them
        _LOGGER.warning("Self-Healing sensors not created (%s)", type(err).__name__)


def _entry_unloaded(hass: HomeAssistant, entry_id: str, *, last: bool) -> None:
    try:
        from .heal_entities import async_entry_unloaded

        async_entry_unloaded(hass, entry_id, last=last)
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Self-Healing sensors not moved (%s)", type(err).__name__)


def _remove_entities(hass: HomeAssistant) -> None:
    try:
        from .heal_entities import async_remove_heal_entities

        async_remove_heal_entities(hass)
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("Self-Healing sensors not removed (%s)", type(err).__name__)


async def async_setup_self_healing(hass: HomeAssistant, entry: Any) -> None:
    """Add a router at the end of its own setup; off, nothing is created
    (no store, no route).

    Called from the entry's ``async_setup_entry``, so the entry is still in
    SETUP_IN_PROGRESS (or LOADED on a later call); any other state is no
    router to add. The engine acts on it once it is LOADED. The switch is
    read again inside the lock: the options flow may have switched the
    module off while this setup waited (review of PR #78).
    """
    if not self_healing_enabled(hass):
        return
    if getattr(entry, "disabled_by", None) is not None:
        return
    if getattr(entry, "state", None) not in _SETUP_STATES:
        return
    async with _lock(hass):
        if not self_healing_enabled(hass):
            return
        engine = await _async_engine(hass)
        if engine is None:
            return
        await engine.async_add_entries([entry.entry_id])


async def async_release_self_healing(hass: HomeAssistant, entry_id: str) -> None:
    """Drop an unloaded router; after the last one stop and write."""
    async with _lock(hass):
        engine = async_get_self_healing(hass)
        if engine is None:
            # the entry that unloads is never "another loaded one", whatever
            # state HA shows for it during its own unload (review of PR #86)
            others = [e for e in _loaded_entry_ids(hass) if e != entry_id]
            _entry_unloaded(hass, entry_id, last=not others)
            return
        engine.remove_entry(entry_id)
        if engine.entries:
            _entry_unloaded(hass, entry_id, last=False)
            # one router fewer: the fleet values change now (P3-1)
            engine._journal_signal_unless_swept()
            return
        hass.data.pop(DATA_SELF_HEALING_ENGINE, None)
        await engine.async_stop()
        _entry_unloaded(hass, entry_id, last=True)


async def async_apply_self_healing_option(hass: HomeAssistant, *, on: bool) -> None:
    """The options flow changed the switch (no reload); never raises."""
    try:
        async with _lock(hass):
            engine = async_get_self_healing(hass)
            if not on:
                if engine is not None:
                    hass.data.pop(DATA_SELF_HEALING_ENGINE, None)
                    await engine.async_stop()
                # nothing is left behind (package K1)
                _remove_entities(hass)
                return
            loaded = _loaded_entry_ids(hass)
            if not loaded:
                return
            engine = await _async_engine(hass)
            if engine is None:
                return
            await engine.async_add_entries(loaded)
    except Exception as err:  # noqa: BLE001 - the form never fails because of it
        _LOGGER.warning("Self-Healing option not applied (%s)", type(err).__name__)


__all__ = [
    "DEDUPE_SEEN_MAX",
    "DEFAULT_DECIDER",
    "HEAL_TRIAL",
    "MODULE",
    "OBSERVE_ACTION",
    "PREFLIGHT_FACTS_FAILED",
    "PREFLIGHT_NO_SOURCE",
    "SKIP_MEMO_MAX",
    "TICK_S",
    "UNKNOWN_FACTS",
    "WRITE_PATH_AVAILABLE",
    "WRITE_PATH_RELEASED",
    "DecisionContext",
    "FactsSnapshot",
    "HealDecider",
    "HealEngine",
    "HealFacts",
    "HealFactsError",
    "HealFactsProvider",
    "MemoryFactsProvider",
    "ObserveOnlyDecider",
    "Plan",
    "PolicyDecider",
    "Proposal",
    "UnknownFactsProvider",
    "async_apply_self_healing_option",
    "async_get_self_healing",
    "async_release_self_healing",
    "async_setup_self_healing",
    "count_by_state",
    "open_count",
    "self_healing_enabled",
]
