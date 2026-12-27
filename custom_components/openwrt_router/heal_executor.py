"""Self-Healing, package C2-D1: the one router write of an approved action.

The executor is the ONLY place in Self-Healing that calls a router to change
something (plan ``docs/plans/2026-12-06-self-healing-c2-schreibweg.md``,
section 2). A static test holds that no other ``heal_*`` module calls
``restart_service_typed``.

* Only the engine builds an :class:`ExecutionTicket` (a module-private
  sentinel, like the guard's minted authorizations). It carries the record,
  the router, the catalog-validated action, the approval binding, the
  fingerprint of the last preflight and the consumed guard authorization.
* :func:`async_execute` checks the ticket against the store: the record is
  in EXECUTING, its intent is on disk (``intent_written_at``), the binding is
  the approved one and no call was made yet. Only then it calls the router
  exactly once through a fixed table (``service.restart`` ->
  ``api.restart_service_typed``); every other action id is refused before
  any call. Never a retry, never SSH.
* The call's result is written durably before anything else: ``ok`` and
  ``inconclusive`` go to VERIFYING, ``rejected`` (refused before any change)
  to FAILED. A failed durable write falls back to the normal write; if that
  fails too the record stays in EXECUTING and the restart rule makes it
  VERIFYING ``interrupted`` - never a second call.

Since package C2-D2 the write path is open for ``service.restart`` of
dnsmasq only: ``heal_engine.WRITE_PATH_AVAILABLE`` and
``heal_catalog.EXECUTABLE_IN_RELEASE`` both say so (:func:`write_path_open`
reads them at call time). Only the engine's approval path builds a ticket.

Nothing here logs or stores an address, a host name or a token: only codes.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final

from . import heal_catalog as hc
from .heal_model import (
    ActionState,
    Actor,
    CallResult,
    RemediationAction,
)

_LOGGER = logging.getLogger(__name__)

# E4 (plan C2): executable first is the restart of dnsmasq only.
EXECUTABLE_SERVICES: Final = frozenset({"dnsmasq"})

# The fixed table: action id -> the api method it calls (the only writes).
_SERVICE_RESTART: Final = "service.restart"


def _restart_service(api: Any, action: hc.ValidatedAction) -> Awaitable[Any]:
    return api.restart_service_typed(action.params["service"])


ROUTER_CALLS: Final[
    Mapping[str, Callable[[Any, hc.ValidatedAction], Awaitable[Any]]]
] = MappingProxyType({_SERVICE_RESTART: _restart_service})

# api.ServiceCallOutcome value -> the record's call result
_OUTCOMES: Final[Mapping[str, CallResult]] = MappingProxyType(
    {
        "ok": CallResult.OK,
        "rejected": CallResult.REJECTED,
        "inconclusive": CallResult.INCONCLUSIVE,
    }
)


class ExecutionRefused(StrEnum):
    """Why :func:`async_execute` made no router call (fixed codes)."""

    NOT_A_TICKET = "not_a_ticket"
    WRITE_PATH_CLOSED = "write_path_closed"
    NOT_EXECUTABLE = "action_not_executable"
    UNKNOWN_RECORD = "record_unknown"
    NOT_EXECUTING = "record_not_executing"
    NO_INTENT = "intent_not_written"
    ALREADY_CALLED = "already_called"
    BINDING_CHANGED = "binding_changed"
    OTHER_ACTION = "ticket_for_other_action"
    NOT_BOUND = "ticket_not_bound"
    # C2-H: the executor reads the delivery latch itself, not only through
    # the gate the engine hands in
    NOT_RELEASED = "write_path_not_released"


# Refusals that can meet a record of this ticket that is durably in
# EXECUTING with no call made (C2-H, review of C2-E P3-3): the engine
# settles its own record with :func:`async_settle_unsent` as FAILED
# ``call_not_sent_<code>`` (then ESCALATED ``call_not_sent``) instead of
# leaving it in EXECUTING. Never for a refusal that says the record is not
# this ticket's or was called; never for a ticket the engine did not hand
# in itself (a refused stray ticket changes nothing).
SETTLED_REFUSALS: Final = frozenset(
    {
        ExecutionRefused.WRITE_PATH_CLOSED,
        ExecutionRefused.NOT_RELEASED,
        ExecutionRefused.NOT_EXECUTABLE,
        ExecutionRefused.BINDING_CHANGED,
        ExecutionRefused.NOT_BOUND,
    }
)


# api codes of a call that was never sent (``ServiceCallCode``, "rejected:
# never sent"); with the gate's codes and a missing api they make a record
# FAILED ``call_not_sent_<code>`` without a call start, which the loop
# protection does not count as a failure (C2-E, P3-2)
NOT_SENT_CODES: Final = frozenset(
    {"api_closing", "busy", "auth_backoff", "login_failed"}
)


def write_path_open(action_type: str) -> bool:
    """The write path is open for ``action_type`` in this build.

    Both switches must be on: ``heal_engine.WRITE_PATH_AVAILABLE`` and the
    action in ``heal_catalog.EXECUTABLE_IN_RELEASE``; and the action must be
    in the fixed table. Read at call time (C2-D2 sets them; a test patches
    them). Since C2-D2: True for ``service.restart`` only.
    """
    from . import heal_engine as he

    return (
        he.WRITE_PATH_AVAILABLE is True
        and type(action_type) is str
        and action_type in ROUTER_CALLS
        and action_type in hc.EXECUTABLE_IN_RELEASE
    )


_ENGINE_KEY: Final = object()


@dataclass(frozen=True, kw_only=True, slots=True)
class ExecutionTicket:
    """The engine's permission to call the router once for one record.

    Built only by the engine (``heal_engine`` passes the module-private
    key); immutable. ``authorization``: the guard authorization the engine
    consumed right before the durable step (kept for the audit trail).
    """

    key: object = field(repr=False)
    action_id: str
    router_id: str
    action: hc.ValidatedAction
    binding_hash: str
    fingerprint: str
    authorization_id: str
    # the durable EXECUTING step the ticket is bound to (C2-E, P3-6): its
    # write sequence number and the attempt it booked; 0 = not bound yet
    # (the engine builds the ticket before the step and binds it after)
    write_seq: int = 0
    attempt_no: int = 0

    def __post_init__(self) -> None:
        """Refuse a ticket that the engine did not build."""
        if self.key is not _ENGINE_KEY:
            raise TypeError("only the engine builds an execution ticket")
        if type(self.action) is not hc.ValidatedAction:
            raise TypeError("not a catalog action")
        for name in (
            "action_id",
            "router_id",
            "binding_hash",
            "fingerprint",
            "authorization_id",
        ):
            if type(getattr(self, name)) is not str or not getattr(self, name):
                raise TypeError(f"ticket {name} invalid")
        for name in ("write_seq", "attempt_no"):
            if type(getattr(self, name)) is not int or getattr(self, name) < 0:
                raise TypeError(f"ticket {name} invalid")


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    """What the executor did: ``called`` is True when the router was called.

    ``call_result`` / ``code``: the call's result and its fixed code (also
    when the result could not be written); ``refused``: why no call was
    made; ``written``: the result is on the record (durably or not).
    """

    called: bool
    call_result: CallResult | None = None
    code: str | None = None
    refused: ExecutionRefused | None = None
    written: bool = False
    durable: bool = False
    action: RemediationAction | None = None


def _check(
    ticket: Any, store: Any, released: bool = False
) -> tuple[RemediationAction | None, ExecutionRefused | None]:
    """The record the ticket may act on, or why not (no call either way)."""
    if type(ticket) is not ExecutionTicket:
        return None, ExecutionRefused.NOT_A_TICKET
    action_type = ticket.action.action_type
    from . import heal_engine as he

    # ``released``: the engine's answer for this router (a router on trial)
    if not (he.write_path_released() or released is True):
        return None, ExecutionRefused.NOT_RELEASED
    if not write_path_open(action_type):
        return None, ExecutionRefused.WRITE_PATH_CLOSED
    if (
        action_type != _SERVICE_RESTART
        or ticket.action.params.get("service") not in EXECUTABLE_SERVICES
    ):
        return None, ExecutionRefused.NOT_EXECUTABLE
    record = store.get(ticket.action_id)
    if record is None:
        return None, ExecutionRefused.UNKNOWN_RECORD
    if (
        record.router_id != ticket.router_id
        or record.action_type != action_type
        or dict(record.params) != dict(ticket.action.params)
    ):
        return None, ExecutionRefused.OTHER_ACTION
    if record.state is not ActionState.EXECUTING:
        return None, ExecutionRefused.NOT_EXECUTING
    execution = record.execution
    if execution.intent_written_at is None:
        return None, ExecutionRefused.NO_INTENT
    if (
        execution.call_result is not None
        or execution.call_started_at is not None
        or record.flags.interrupted
    ):
        return None, ExecutionRefused.ALREADY_CALLED
    if (
        record.approval.binding_hash != ticket.binding_hash
        or record.state_fingerprint != ticket.fingerprint
    ):
        return None, ExecutionRefused.BINDING_CHANGED
    durable_seq = getattr(store, "durable_seq_of", None)
    if (
        ticket.write_seq < 1
        or ticket.attempt_no < 1
        or durable_seq is None
        or durable_seq(ticket.action_id) != ticket.write_seq
        or execution.attempt_no != ticket.attempt_no
    ):
        return None, ExecutionRefused.NOT_BOUND
    return record, None


def _result_of(raw: Any) -> tuple[CallResult, str]:
    """(call result, code) of the api's answer; anything else is unknown."""
    outcome = getattr(getattr(raw, "outcome", None), "value", None)
    code = getattr(getattr(raw, "code", None), "value", None)
    result = _OUTCOMES.get(outcome) if isinstance(outcome, str) else None
    if result is None:
        return CallResult.INCONCLUSIVE, "unexpected_result"
    if not isinstance(code, str) or not code.isidentifier():
        code = outcome
    return result, code


async def async_execute(
    ticket: ExecutionTicket,
    store: Any,
    api: Any,
    *,
    clock: Callable[[], float] = time.time,
    gate: Callable[[], str | None] | None = None,
    released: bool = False,
) -> ExecutionResult:
    """Call the router once for ``ticket`` and write the result durably.

    ``api``: the router entry's api object (None: no call, ``rejected``
    with code ``api_unavailable`` - nothing was sent). ``gate``: asked
    right before the call, nothing awaited in between; a code means "not
    now" (the mode left Approval, a hold, maintenance, an open breaker,
    the engine stopped): no call, ``rejected`` with that code.

    A call that was never sent (gate, no api, ``NOT_SENT_CODES``) is
    written without call times and with the reason ``call_not_sent_<code>``;
    a sent call keeps its times (C2-E, P3-2).
    """
    record, refused = _check(ticket, store, released)
    if record is None:
        _LOGGER.warning("Self-Healing: no router call (%s)", refused)
        return ExecutionResult(called=False, refused=refused)
    started = clock()
    called = False
    stop: str | None
    try:
        stop = None if gate is None else gate()
    except Exception:  # noqa: BLE001 - an unknown gate never lets a call through
        stop = "gate_failed"
    if stop is not None:
        result = CallResult.REJECTED
        code = stop if isinstance(stop, str) and stop.isidentifier() else "gate_closed"
    elif api is None:
        result, code = CallResult.REJECTED, "api_unavailable"
    else:
        call = ROUTER_CALLS[ticket.action.action_type]
        called = True
        try:
            raw = await call(api, ticket.action)
        except Exception as err:  # noqa: BLE001 - the call may have arrived
            _LOGGER.warning(
                "Self-Healing: router call ended unclear (%s)", type(err).__name__
            )
            result, code = CallResult.INCONCLUSIVE, "call_error"
        else:
            result, code = _result_of(raw)
    finished = clock()
    to_state = (
        ActionState.FAILED if result is CallResult.REJECTED else ActionState.VERIFYING
    )
    not_sent = result is CallResult.REJECTED and (not called or code in NOT_SENT_CODES)
    if not_sent:
        execution = replace(record.execution, call_result=result)
        reason = f"call_not_sent_{code}"[:96]
    else:
        execution = replace(
            record.execution,
            call_started_at=started,
            call_finished_at=max(finished, started),
            call_result=result,
        )
        reason = f"call_{result.value}_{code}"[:96]
    changes: dict[str, Any] = {"execution": execution}
    if to_state is ActionState.VERIFYING:
        # the verification's window starts at the call's end (safety clock)
        try:
            changes["verify"] = replace(record.verify, started_at=store.now())
        except Exception as err:  # noqa: BLE001 - the engine starts it later
            _LOGGER.debug("Self-Healing: no verify start (%s)", type(err).__name__)
    kw: dict[str, Any] = {
        "actor": Actor.ENGINE,
        "ts": finished,
        "reason": reason,
        "changes": changes,
    }
    written = durable = False
    action: RemediationAction | None = None
    try:
        res = await store.async_apply_durable(ticket.action_id, to_state, **kw)
    except Exception as err:  # noqa: BLE001 - the fallback below writes it
        _LOGGER.warning(
            "Self-Healing: call result not written (%s)", type(err).__name__
        )
        res = None
    if res is not None and res.ok:
        written = durable = True
        action = res.action
    else:
        if res is not None:
            _LOGGER.warning("Self-Healing: call result not durable (%s)", res.reason)
        # memory now, file after the delay; else the record stays EXECUTING
        # and the restart rule makes it VERIFYING interrupted (no new call)
        try:
            action = store.apply(ticket.action_id, to_state, **kw)
            written = True
        except Exception as err:  # noqa: BLE001 - reported, never retried
            _LOGGER.warning(
                "Self-Healing: call result kept in EXECUTING (%s)",
                type(err).__name__,
            )
    return ExecutionResult(
        called=called,
        call_result=result,
        code=code,
        written=written,
        durable=durable,
        action=action,
    )


async def async_settle_unsent(
    ticket: ExecutionTicket,
    store: Any,
    refused: ExecutionRefused,
    *,
    clock: Callable[[], float] = time.time,
) -> tuple[RemediationAction, bool] | None:
    """FAILED ``call_not_sent_<code>`` for this ticket's record when it is
    durably in EXECUTING and no call was made (C2-H, review of C2-E P3-3);
    None when the record is not in that state (nothing is written). The
    loop protection does not count it (``heal_model.never_sent``). Only
    for the refusals in :data:`SETTLED_REFUSALS`."""
    if type(ticket) is not ExecutionTicket or refused not in SETTLED_REFUSALS:
        return None
    record = store.get(ticket.action_id)
    if (
        record is None
        or record.state is not ActionState.EXECUTING
        or record.router_id != ticket.router_id
        or record.action_type != ticket.action.action_type
        or dict(record.params) != dict(ticket.action.params)
        or record.execution.intent_written_at is None
        or record.execution.call_result is not None
        or record.execution.call_started_at is not None
        or record.flags.interrupted
    ):
        return None
    kw: dict[str, Any] = {
        "actor": Actor.ENGINE,
        "ts": clock(),
        "reason": f"call_not_sent_{refused.value}"[:96],
        "changes": {
            "execution": replace(record.execution, call_result=CallResult.REJECTED)
        },
    }
    try:
        res = await store.async_apply_durable(
            ticket.action_id, ActionState.FAILED, **kw
        )
    except Exception as err:  # noqa: BLE001 - the fallback below writes it
        _LOGGER.warning("Self-Healing: refusal not written (%s)", type(err).__name__)
        res = None
    if res is not None and res.ok:
        return res.action, True
    try:
        return store.apply(ticket.action_id, ActionState.FAILED, **kw), False
    except Exception as err:  # noqa: BLE001 - the restart rule takes over
        _LOGGER.warning(
            "Self-Healing: refusal kept in EXECUTING (%s)", type(err).__name__
        )
        return None


__all__ = [
    "EXECUTABLE_SERVICES",
    "NOT_SENT_CODES",
    "ROUTER_CALLS",
    "SETTLED_REFUSALS",
    "ExecutionRefused",
    "ExecutionResult",
    "ExecutionTicket",
    "async_execute",
    "async_settle_unsent",
    "write_path_open",
]
