"""Self-Healing C2-E: the engine side of the writing routes.

* E5 / P3-1: every admin entry point takes the token type as a mandatory
  parameter; only a session token ("normal") decides, never a long-lived
  access token.
* P3-2: a call that was never sent ends ``call_not_sent`` and is no failure
  for the loop protection; a sent call with an unclear outcome still counts.
* P3-4: the gate right before the call also checks maintenance, an open
  breaker and a Security Center veto (synchronously, from memory).
* P3-6: the execution ticket is bound to the durable EXECUTING step (its
  write sequence number and booked attempt).
* P3-8: mode, preflight and approval only for a router that is loaded.
"""

from __future__ import annotations

import dataclasses
import inspect
from typing import Any
from unittest.mock import AsyncMock

import pytest
from core_testkit import USER_ID, add_user
from test_heal_c2_executor import (
    ADMIN,
    PLAIN,
    SESSION,
    Flow,
    _call_reason,
    opened,
)
from test_heal_guard_buttons_v1530 import _no_ssh
from test_heal_store_v1530 import disks

from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_escalation as hx
from custom_components.openwrt_router import heal_executor as hexe
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router.api import (
    ServiceCallCode,
    ServiceCallOutcome,
    ServiceCallResult,
)

__all__ = ["disks", "opened"]  # fixtures used here

S = hm.ActionState
LONG_LIVED = "long_lived_access_token"


async def _flow() -> Flow:
    return await Flow().start()


def _answer(outcome: ServiceCallOutcome, code: ServiceCallCode) -> AsyncMock:
    return AsyncMock(
        return_value=ServiceCallResult(
            outcome=outcome, code=code, service="dnsmasq", action="restart"
        )
    )


def _held(flow: Flow) -> bool:
    return flow.store.loop.hold_on(flow.rid, flow.store.now()) is not None


# --- E5 / P3-1: the token type is mandatory -----------------------------------------------


def test_every_admin_entry_point_requires_the_token_type() -> None:
    """A keyword without default: a caller that forgets it fails loudly."""
    for name in (
        "async_request_preflight",
        "async_approve",
        "async_reject",
        "async_cancel",
        "async_escalate",
        "async_set_mode",
        "async_release_hold",
    ):
        param = inspect.signature(getattr(he.HealEngine, name)).parameters["token_type"]
        assert param.kind is inspect.Parameter.KEYWORD_ONLY, name
        assert param.default is inspect.Parameter.empty, name


@pytest.mark.parametrize("token", [LONG_LIVED, None, "", "Normal", 1])
async def test_a_long_lived_token_never_decides(
    disks: Any, opened: None, token: Any
) -> None:
    flow = await _flow()
    engine = flow.engine
    source = flow.proposed()
    pre = await engine.async_request_preflight(source, ADMIN, token_type=token)
    assert pre == he.FlowResult(ok=False, code=he.TOKEN_TYPE_NOT_ALLOWED)
    assert flow.store.get(source).state is S.PROPOSED
    ok = await engine.async_request_preflight(source, ADMIN, token_type=SESSION)
    assert ok.ok
    await flow.idle()
    record = flow.store.get(ok.action.action_id)
    assert record.state is S.WAITING_APPROVAL
    before = dict(flow.store.actions)
    settings = flow.store.settings
    results = [
        await engine.async_approve(
            record.action_id,
            ADMIN,
            binding_hash=record.approval.binding_hash,
            fingerprint=record.state_fingerprint,
            token_type=token,
            config_acknowledged=True,
        ),
        await engine.async_reject(record.action_id, ADMIN, token_type=token),
        await engine.async_cancel(record.action_id, ADMIN, token_type=token),
        await engine.async_escalate(record.action_id, ADMIN, token_type=token),
        await engine.async_set_mode(
            flow.rid, hm.HealMode.OBSERVE, ADMIN, token_type=token
        ),
        await engine.async_release_hold(flow.rid, ADMIN, token_type=token),
    ]
    await flow.idle()
    assert {r.code for r in results} == {he.TOKEN_TYPE_NOT_ALLOWED}
    assert not any(r.ok or r.action for r in results)  # nothing told
    assert dict(flow.store.actions) == before
    assert flow.store.settings == settings
    assert flow.writes() == []


async def test_a_non_admin_is_refused_before_the_token_type(
    disks: Any, opened: None
) -> None:
    flow = await _flow()
    add_user(flow.engine.hass, USER_ID, admin=False)
    result = await flow.engine.async_set_mode(
        flow.rid, hm.HealMode.OBSERVE, PLAIN, token_type=LONG_LIVED
    )
    assert result == he.FlowResult(ok=False, code="actor_not_admin")


# --- P3-8: only a loaded router -----------------------------------------------------------


async def test_mode_preflight_and_approval_need_a_loaded_router(
    disks: Any, opened: None
) -> None:
    first = await _flow()
    source = first.proposed()
    first.load_router(loaded=False)
    pre = await first.engine.async_request_preflight(source, ADMIN, token_type=SESSION)
    assert pre.code == "router_not_loaded"
    assert first.store.get(source).state is S.PROPOSED
    flow = await _flow()
    record = await flow.waiting()
    flow.load_router(loaded=False)
    engine = flow.engine
    mode = await engine.async_set_mode(
        flow.rid, hm.HealMode.OBSERVE, ADMIN, token_type=SESSION
    )
    assert mode.code == "router_not_loaded"
    assert flow.store.settings.router(flow.rid).mode is hm.HealMode.APPROVAL
    approved = await flow.approve(record)
    assert approved.code == "router_not_loaded"
    await flow.idle()
    assert flow.store.get(record.action_id).state is S.WAITING_APPROVAL
    assert flow.writes() == []
    # a router the core does not know at all
    other = "rtr_" + "0" * 32
    unknown = await engine.async_set_mode(
        other, hm.HealMode.APPROVAL, ADMIN, token_type=SESSION
    )
    assert unknown.code == "router_not_loaded"
    assert other not in flow.store.settings.routers


# --- P3-6: the ticket is bound to the durable step ----------------------------------------


async def test_the_ticket_is_bound_to_its_durable_step(
    disks: Any, opened: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    real = hexe.async_execute
    seen: list[Any] = []

    async def spy(ticket: Any, store: Any, api: Any, **kw: Any) -> Any:
        seen.append(ticket)
        assert ticket.write_seq == store.durable_seq_of(ticket.action_id) > 0
        assert ticket.attempt_no == store.get(ticket.action_id).execution.attempt_no
        assert ticket.attempt_no >= 1
        for bad in (
            dataclasses.replace(ticket, write_seq=ticket.write_seq + 1),
            dataclasses.replace(ticket, write_seq=0),
            dataclasses.replace(ticket, attempt_no=ticket.attempt_no + 1),
            dataclasses.replace(ticket, attempt_no=0),
        ):
            refused = await real(bad, store, api, **kw)
            assert refused.refused is hexe.ExecutionRefused.NOT_BOUND
            assert not refused.called
        assert flow.writes() == []
        return await real(ticket, store, api, **kw)

    monkeypatch.setattr(hexe, "async_execute", spy)
    with _no_ssh():
        await flow.approve(record)
        await flow.idle()
    assert len(seen) == 1
    assert len(flow.writes()) == 1


def test_a_ticket_refuses_a_negative_binding() -> None:
    from custom_components.openwrt_router import heal_catalog as hc

    for field, value in (("write_seq", -1), ("attempt_no", -1), ("write_seq", 1.0)):
        with pytest.raises(TypeError):
            hexe.ExecutionTicket(
                key=hexe._ENGINE_KEY,
                action_id="rem_x",
                router_id="rtr_x",
                action=hc.validate("service.restart", {"service": "dnsmasq"}),
                binding_hash="b",
                fingerprint="f",
                authorization_id="a",
                **{field: value},
            )


# --- P3-2: never sent is no failure; sent and unclear counts --------------------------------


@pytest.mark.parametrize(
    "code",
    [
        ServiceCallCode.API_CLOSING,
        ServiceCallCode.BUSY,
        ServiceCallCode.AUTH_BACKOFF,
        ServiceCallCode.LOGIN_FAILED,
    ],
)
async def test_a_call_that_was_never_sent_is_no_failure(
    disks: Any, opened: None, code: ServiceCallCode
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    flow.gw.api.restart_service_typed = _answer(ServiceCallOutcome.REJECTED, code)
    await flow.approve(record)
    await flow.idle()
    after = flow.store.get(record.action_id)
    assert after.state is S.ESCALATED
    assert _call_reason(after) == f"call_not_sent_{code.value}"
    assert flow.last_reason(record.action_id) == "call_not_sent"
    assert after.execution.call_started_at is None
    assert after.execution.call_result is hm.CallResult.REJECTED
    assert hm.never_sent(after)
    outcome = hx.outcome_of(after)
    assert outcome.counts_as_failure is False
    assert not _held(flow)
    # the attempt stays booked (strict): the attempt number was counted
    assert after.execution.attempt_no == 1
    view = flow.engine.escalation()
    assert all(view.phase(k) is hx.BreakerPhase.CLOSED for k in after.loop_keys)


async def test_no_api_is_never_sent(disks: Any, opened: None) -> None:
    flow = await _flow()
    record = await flow.waiting()
    store = flow.store
    real = store.async_apply_durable

    async def meanwhile(*args: Any, **kw: Any) -> Any:
        result = await real(*args, **kw)
        flow.api_present = False  # the entry went away during the step
        return result

    store.async_apply_durable = meanwhile
    await flow.approve(record)
    await flow.idle()
    after = flow.store.get(record.action_id)
    assert _call_reason(after) == "call_not_sent_api_unavailable"
    assert hx.outcome_of(after).counts_as_failure is False


@pytest.mark.parametrize(
    "code", [ServiceCallCode.PERMISSION_DENIED, ServiceCallCode.INVALID_ARGUMENT]
)
async def test_a_sent_call_the_router_refused_still_counts(
    disks: Any, opened: None, code: ServiceCallCode
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    flow.gw.api.restart_service_typed = _answer(ServiceCallOutcome.REJECTED, code)
    await flow.approve(record)
    await flow.idle()
    after = flow.store.get(record.action_id)
    assert after.state is S.ESCALATED
    assert _call_reason(after) == f"call_rejected_{code.value}"
    assert flow.last_reason(record.action_id) == "failed_no_rollback"
    assert after.execution.call_started_at is not None
    assert not hm.never_sent(after)
    assert hx.outcome_of(after).counts_as_failure is True


@pytest.mark.parametrize(
    "code", [ServiceCallCode.TIMEOUT, ServiceCallCode.CONNECTION_LOST]
)
async def test_a_sent_call_with_an_unclear_outcome_counts_strictly(
    disks: Any, opened: None, code: ServiceCallCode
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    flow.gw.api.restart_service_typed = _answer(ServiceCallOutcome.INCONCLUSIVE, code)
    await flow.approve(record)
    await flow.idle()
    after = flow.store.get(record.action_id)
    assert after.state is S.VERIFYING
    assert after.execution.call_result is hm.CallResult.INCONCLUSIVE
    assert after.execution.call_started_at is not None
    assert not hm.never_sent(after)
    # whatever end it reaches without a resolved verification, it counts
    for end in (S.MANUAL_RECOVERY_REQUIRED, S.ESCALATED):
        ended = hm.transition(
            after, end, actor=hm.Actor.ENGINE, ts=flow.engine.clock(), reason="t"
        )
        assert hx.outcome_of(ended).counts_as_failure is True


def test_a_never_sent_record_that_was_interrupted_still_counts() -> None:
    """A restart between the durable step and the result: unknown, strict."""
    from test_heal_escalation_v1530 import ended

    record = ended("not_sent")
    assert hm.never_sent(record)
    interrupted = dataclasses.replace(
        record, flags=dataclasses.replace(record.flags, interrupted=True)
    )
    assert not hm.never_sent(interrupted)
    assert hx.outcome_of(interrupted).counts_as_failure is True


# --- P3-4: the gate right before the call ----------------------------------------------------


@pytest.mark.parametrize(
    "change",
    [
        "maintenance",
        "ni_maintenance",
        "ni_unknown",
        "no_ni",
        "breaker",
        "veto",
        "security_unknown",
    ],
)
async def test_the_gate_stops_the_call(
    disks: Any, opened: None, change: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Maintenance, an open breaker or a Security Center finding that
    appears while the durable step awaits the disk stops the call."""
    flow = await _flow()
    record = await flow.waiting()
    store = flow.store
    engine = flow.engine
    real = store.async_apply_durable

    async def meanwhile(*args: Any, **kw: Any) -> Any:
        result = await real(*args, **kw)
        if change == "maintenance":
            store.update_flags(record.action_id, in_maintenance=True)
        elif change in ("ni_maintenance", "ni_unknown", "no_ni"):
            # the real lookup through NI (the world's quiet NI is removed)
            monkeypatch.delattr(engine, "_ni_maintenance")
            answer = {"ni_maintenance": True, "ni_unknown": "yes"}.get(change)
            ni = type("NI", (), {"in_maintenance": lambda _s, _e: answer})()
            monkeypatch.setattr(
                engine, "_ni", lambda: None if change == "no_ni" else ni
            )
        elif change == "security_unknown":
            monkeypatch.setattr(engine, "open_security_findings", lambda _rid: None)
        elif change == "breaker":
            key = store.get(record.action_id).loop_keys[0]
            store.loop.breakers[key] = hm.BreakerRecord(
                state=hm.BreakerState.OPEN, opened_at=store.now(), reason="t"
            )
        else:
            monkeypatch.setattr(engine, "open_security_findings", lambda _rid: 1)
        return result

    store.async_apply_durable = meanwhile
    with _no_ssh():
        await flow.approve(record)
        await flow.idle()
    after = store.get(record.action_id)
    code = {
        "maintenance": he.BLOCK_IN_MAINTENANCE,
        "ni_maintenance": he.BLOCK_IN_MAINTENANCE,
        "ni_unknown": "maintenance_unknown",
        "no_ni": "maintenance_unknown",
        "breaker": "breaker_open",
        "veto": "security_veto",
        "security_unknown": "security_unknown",
    }[change]
    assert flow.writes() == []
    assert _call_reason(after) == f"call_not_sent_{code}"
    assert flow.last_reason(record.action_id) == "call_not_sent"
    assert hx.outcome_of(after).counts_as_failure is False
    assert not _held(flow)


async def test_an_unknown_loop_view_stops_the_call(
    disks: Any, opened: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    store = flow.store
    real = store.async_apply_durable

    async def meanwhile(*args: Any, **kw: Any) -> Any:
        result = await real(*args, **kw)
        monkeypatch.setattr(flow.engine, "escalation", lambda: None)
        return result

    store.async_apply_durable = meanwhile
    with _no_ssh():
        await flow.approve(record)
        await flow.idle()
    assert flow.writes() == []
    assert (
        _call_reason(store.get(record.action_id)) == "call_not_sent_loop_view_unknown"
    )


async def test_the_gate_lets_a_clean_call_through(disks: Any, opened: None) -> None:
    flow = await _flow()
    record = await flow.waiting()
    with _no_ssh():
        await flow.approve(record)
        await flow.idle()
    assert len(flow.writes()) == 1
    assert flow.store.get(record.action_id).state is S.VERIFYING
