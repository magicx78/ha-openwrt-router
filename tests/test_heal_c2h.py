"""Self-Healing, package C2-H: admin steps, rate limit, audit and the
hardware acceptance (DHCP pool, outage estimate, verification window).

The delivery latch stays closed in production (``WRITE_PATH_RELEASED``);
only the fixture ``opened`` of the test environment opens it here.

Covered here:

* the admin steps "acknowledge breaker", "release fleet hold" and
  "release stuck record" (engine and route), with their audit;
* the preflight rate limit (one per router and 30 s, route 429);
* the engine asks the loop protection itself before the durable step;
* ``consumed_unused`` and a repeated approval as audit entries;
* the executor checks the latch itself; a refusal after the durable
  EXECUTING step never leaves the record stuck;
* a JSON body with a repeated key is refused;
* ``blocked_by`` in the plans;
* the DHCP pool check (preflight, candidate, coordinator) and the
  conservative outage estimate and verification window.

Router names are roles; no address, hostname or client name.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any
from unittest.mock import AsyncMock

import pytest
from core_testkit import USER_ID, add_user
from test_heal_c2_executor import ADMIN, PLAIN, SESSION, Flow, _call_reason, opened
from test_heal_c2_facts import Diagnosed, core, env, start
from test_heal_c2_write_routes import (
    BREAKER_ACK,
    RELEASE,
    SETTINGS,
    _waiting,
    http,
    url,
)
from test_heal_guard_buttons_v1530 import _no_ssh
from test_heal_preflight_v1530 import DNSMASQ, run
from test_heal_store_v1530 import disks
from test_heal_x_engine_v1530 import measured, quiet_security

from custom_components.openwrt_router import const
from custom_components.openwrt_router import heal_catalog as hc
from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_escalation as hx
from custom_components.openwrt_router import heal_executor as hexe
from custom_components.openwrt_router import heal_journal as hj
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_preflight as hpf
from custom_components.openwrt_router import heal_verify as hvf
from custom_components.openwrt_router.core_models import MODULE_EVENT_PREFIXES

__all__ = [  # fixtures used here
    "core",
    "disks",
    "env",
    "http",
    "measured",
    "opened",
    "quiet_security",
]

S = hm.ActionState
CS = hpf.CheckStatus


async def _flow() -> Flow:
    flow = await Flow().start()
    # what the engine's journal registers when it binds to the core
    flow.w.api.register_event_prefix(hj.EVENT_PREFIX, module=hj.MODULE)
    flow.w.api.register_audit_mandatory_types(hj.MANDATORY_TYPES, module=hj.MODULE)
    return flow


def _events(flow: Flow, event_type: str) -> list[dict[str, Any]]:
    return [
        e.to_dict() for e in flow.w.api.events(limit=5000) if str(e.type) == event_type
    ]


def _open_breaker(flow: Flow, key: tuple[str, str, str]) -> None:
    flow.store.loop.breakers[key] = hm.BreakerRecord(
        state=hm.BreakerState.OPEN, opened_at=flow.store.now(), reason="t"
    )


def _fleet_hold(flow: Flow) -> None:
    flow.store.loop.place_hold(
        hm.RouterHold(
            router_id=None,
            reason=hm.HoldReason.STORE_LOST,
            since=flow.store.now(),
        )
    )


def _rate_reset(flow: Flow) -> None:
    """The guard forgets its calls (the 30 s of the rate limit passed)."""
    flow.w.api.guard._guard._calls.clear()


# --- K1-4: the module's event prefix --------------------------------------------------


def test_self_healing_has_its_event_prefix() -> None:
    assert MODULE_EVENT_PREFIXES["self_healing"] == "self_healing."
    for kind in (
        hj.AUDIT_ADMIN_STEP,
        hj.AUDIT_CONSUMED_UNUSED,
        hj.AUDIT_APPROVAL_REPEATED,
    ):
        assert kind.startswith("self_healing.")
        assert kind in hj.MANDATORY_TYPES


# --- hardware acceptance: an active DHCP pool ------------------------------------------


@pytest.mark.parametrize(
    ("count", "value", "reason"),
    [
        (None, None, hpf.REASON_DHCP_POOL_UNKNOWN),
        (True, None, hpf.REASON_DHCP_POOL_UNKNOWN),
        (-1, None, hpf.REASON_DHCP_POOL_UNKNOWN),
        ("1", None, hpf.REASON_DHCP_POOL_UNKNOWN),
        (0, 0, None),
        (2, 2, None),
    ],
)
def test_the_dhcp_pool_fact_comes_from_the_coordinator(
    count: Any, value: Any, reason: str | None
) -> None:
    fact = hpf.dhcp_pool_fact(type("C", (), {"active_dhcp_pool_count": count})())
    assert fact.value == value
    assert fact.source == hpf.DHCP_POOL_SOURCE
    if reason is not None:
        assert fact.reason == reason
    assert hpf.dhcp_pool_fact(None).value is None


def test_the_dhcp_pool_blocks_only_a_dnsmasq_restart() -> None:
    unknown = hpf.dhcp_pool_fact(None)
    none = hpf.dhcp_pool_fact(type("C", (), {"active_dhcp_pool_count": 0})())
    one = hpf.dhcp_pool_fact(type("C", (), {"active_dhcp_pool_count": 1})())
    assert hpf.dhcp_pool_blocker("dnsmasq", unknown) == "dhcp_pool_unknown"
    assert hpf.dhcp_pool_blocker("dnsmasq", none) == "no_active_dhcp_pool"
    assert hpf.dhcp_pool_blocker("dnsmasq", one) is None
    for other in ("odhcpd", "firewall", None):
        assert hpf.dhcp_pool_blocker(other, none) is None


@pytest.mark.parametrize(
    ("pools", "status", "reason"),
    [
        (1, CS.PASS, "service_known_enabled"),
        (3, CS.PASS, "service_known_enabled"),
        (0, CS.FAIL, "no_active_dhcp_pool"),
        (
            hpf.unknown(hpf.REASON_DHCP_POOL_UNKNOWN, hpf.DHCP_POOL_SOURCE),
            CS.UNKNOWN,
            "dhcp_pool_unknown",
        ),
    ],
)
def test_the_preflight_needs_an_active_dhcp_pool(
    pools: Any, status: CS, reason: str
) -> None:
    c = run("service.restart", DNSMASQ, dhcp_pools_active=pools).check(
        "components_known"
    )
    assert (c.status, c.reason) == (status, reason)
    assert "dhcp_pools_active" in c.facts_used
    if status is not CS.PASS:
        assert c.blocks


def test_the_pool_count_is_part_of_the_fingerprint() -> None:
    assert "dhcp_pools_active" in hpf.FINGERPRINT_FACTS


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_a_dnsmasq_restart_is_proposed_only_with_a_pool(env: Any) -> None:
    """The coordinator's last DHCP read (no extra router call) decides
    whether the production source proposes a dnsmasq restart at all."""
    engine = await start(env, Diagnosed(env.world.hass))
    env.dnsmasq_down()
    record = env.open_dns()
    coordinator = env.coordinator
    assert coordinator.active_dhcp_pool_count >= 1
    source = he.MemoryExecutionSource()
    recorded = list(env.calls)
    assert source.candidate(engine, record) is not None
    pools = coordinator._dhcp_pools
    coordinator._dhcp_pools = []
    assert coordinator.active_dhcp_pool_count == 0
    assert source.candidate(engine, record) is None
    coordinator._dhcp_pools = pools
    coordinator._dhcp_config_known = False
    assert coordinator.active_dhcp_pool_count is None
    assert source.candidate(engine, record) is None
    assert env.calls == recorded  # memory only


# --- hardware acceptance: outage estimate and verification window ---------------------


def test_the_outage_estimate_is_conservative() -> None:
    """Measured below one second on an AP; two seconds leave a margin for
    the gateway (not measured)."""
    assert hc.CATALOG["service.restart"].est_outage_s == 2


def test_the_verification_window_covers_two_polls() -> None:
    """Stable over two polls: the settle time covers two polls at every
    poll rate, the clear hold two at the normal and the throttled rate."""
    slowest = const.SSH_FALLBACK_INTERVAL_SECONDS
    throttled = const.THROTTLED_INTERVAL_SECONDS
    assert hvf.VERIFY_SETTLE_S >= 2 * slowest
    assert hvf.VERIFY_CLEAR_HOLD_S >= 2 * throttled
    assert hvf.VERIFY_MAX_WAIT_S >= hvf.VERIFY_SETTLE_S + hvf.VERIFY_CLEAR_HOLD_S


# --- preflight rate limit ----------------------------------------------------------------


async def test_one_preflight_per_router_and_30_seconds(
    disks: Any, opened: None
) -> None:
    assert he.PREFLIGHT_RATE_LIMIT.max_calls == 1
    assert he.PREFLIGHT_RATE_LIMIT.per.total_seconds() == 30
    flow = await _flow()
    first = await flow.waiting()
    await flow.engine.async_reject(first.action_id, ADMIN, token_type=SESSION)
    second = flow.proposed("inc-2")
    result = await flow.engine.async_request_preflight(
        second, ADMIN, token_type=SESSION
    )
    assert (result.ok, result.code) == (False, "preflight_rate_limited")
    assert flow.store.get(second).state is S.PROPOSED
    _rate_reset(flow)
    result = await flow.engine.async_request_preflight(
        second, ADMIN, token_type=SESSION
    )
    assert result.ok, result.code
    await flow.idle()


async def test_the_rate_limit_answers_429(http: Any) -> None:
    flow = http.flow
    first = await _waiting(http)
    status, _answer = await http.post(url(first.action_id, "reject"), {})
    assert status == 200
    second = flow.proposed("inc-2")
    audits = http.audits()
    status, answer = await http.post(url(second, "preflight"), {})
    assert status == 429, answer
    assert answer["code"] == "rate_limited"
    assert answer["details"]["reason"] == "preflight_rate_limited"
    assert http.audits() > audits
    assert flow.store.get(second).state is S.PROPOSED


# --- admin step: acknowledge a breaker -------------------------------------------------


async def test_an_admin_acknowledges_an_open_breaker(disks: Any, opened: None) -> None:
    flow = await _flow()
    record = await flow.waiting()
    key = record.loop_keys[0]
    engine = flow.engine
    result = await engine.async_acknowledge_breaker(*key, ADMIN, token_type=SESSION)
    assert result == he.FlowResult(ok=False, code="breaker_not_open")
    _open_breaker(flow, key)
    assert engine.escalation().phase(key) is hx.BreakerPhase.OPEN
    assert "breaker_open" in engine.plan_for(record).to_dict()["blocked_by"]
    result = await engine.async_acknowledge_breaker(*key, ADMIN, token_type=SESSION)
    assert result == he.FlowResult(ok=True, code="breaker_acknowledged")
    assert engine.escalation().phase(key) is not hx.BreakerPhase.OPEN
    assert "breaker_open" not in engine.plan_for(record).to_dict()["blocked_by"]
    [done] = _events(flow, hj.AUDIT_ADMIN_STEP)
    assert done["data"]["code"] == "breaker_acknowledged"
    again = await engine.async_acknowledge_breaker(*key, ADMIN, token_type=SESSION)
    assert again.code == "breaker_not_open"


async def test_only_an_admin_session_acknowledges(disks: Any, opened: None) -> None:
    flow = await _flow()
    record = await flow.waiting()
    key = record.loop_keys[0]
    _open_breaker(flow, key)
    add_user(flow.engine.hass, USER_ID, admin=False)
    engine = flow.engine
    plain = await engine.async_acknowledge_breaker(*key, PLAIN, token_type=SESSION)
    assert plain.code == "actor_not_admin"
    token = await engine.async_acknowledge_breaker(
        *key, ADMIN, token_type="long_lived_access_token"
    )
    assert not token.ok
    bad = await engine.async_acknowledge_breaker(
        "192.168.1.1", key[1], key[2], ADMIN, token_type=SESSION
    )
    assert bad.code == "unknown_router"
    assert engine.escalation().phase(key) is hx.BreakerPhase.OPEN


async def test_the_latch_refuses_every_admin_step(disks: Any) -> None:
    """Latch closed (production): every C2-H step is refused unchanged."""
    flow = await _flow()
    engine = flow.engine
    key = (flow.rid, "service.restart", "dns")
    _open_breaker(flow, key)
    _fleet_hold(flow)
    source = flow.proposed()
    results = [
        await engine.async_acknowledge_breaker(*key, ADMIN, token_type=SESSION),
        await engine.async_release_fleet_hold(ADMIN, token_type=SESSION),
        await engine.async_release_stuck(source, ADMIN, token_type=SESSION),
    ]
    assert {r.code for r in results} == {he.BLOCK_NOT_RELEASED}
    assert engine.escalation().phase(key) is hx.BreakerPhase.OPEN
    assert flow.store.loop.hold_on(flow.rid, flow.store.now()) is not None


async def test_the_breaker_route(http: Any) -> None:
    flow = http.flow
    record = await _waiting(http)
    rid, action_type, component = record.loop_keys[0]
    body = {"router_id": rid, "action_type": action_type, "component": component}
    status, answer = await http.post(BREAKER_ACK, body)
    assert (status, answer["details"]["reason"]) == (409, "breaker_not_open")
    _open_breaker(flow, (rid, action_type, component))
    status, answer = await http.post(BREAKER_ACK, body)
    assert status == 200 and answer["code"] == "breaker_acknowledged"
    for bad in (
        {**body, "component": "A B"},
        {**body, "x": 1},
        {"router_id": rid, "action_type": action_type},
    ):
        status, answer = await http.post(BREAKER_ACK, bad)
        assert status == 400, bad


# --- admin step: release the fleet hold ------------------------------------------------


async def test_an_admin_releases_the_fleet_hold(disks: Any, opened: None) -> None:
    flow = await _flow()
    engine = flow.engine
    result = await engine.async_release_fleet_hold(ADMIN, token_type=SESSION)
    assert result == he.FlowResult(ok=False, code="no_fleet_hold")
    _fleet_hold(flow)
    assert flow.store.loop.hold_on(flow.rid, flow.store.now()) is not None
    result = await engine.async_release_fleet_hold(ADMIN, token_type=SESSION)
    assert result == he.FlowResult(ok=True, code="fleet_hold_released")
    assert flow.store.loop.hold_on(flow.rid, flow.store.now()) is None
    [done] = _events(flow, hj.AUDIT_ADMIN_STEP)
    assert done["data"]["code"] == "fleet_hold_released"
    add_user(engine.hass, USER_ID, admin=False)
    _fleet_hold(flow)
    plain = await engine.async_release_fleet_hold(PLAIN, token_type=SESSION)
    assert plain.code == "actor_not_admin"
    assert flow.store.loop.hold_on(flow.rid, flow.store.now()) is not None


async def test_the_release_route_takes_a_router_or_the_fleet(http: Any) -> None:
    flow = http.flow
    for body in ({}, {"router_id": flow.rid, "fleet": True}):
        audits = http.audits()
        status, answer = await http.post(RELEASE, body)
        assert status == 400, body
        assert answer["details"]["reason"] == "router_id_or_fleet"
        assert http.audits() > audits
    status, answer = await http.post(RELEASE, {"fleet": False})
    assert status == 400
    _fleet_hold(flow)
    status, answer = await http.post(RELEASE, {"fleet": True})
    assert status == 200 and answer["code"] == "fleet_hold_released"
    status, answer = await http.post(RELEASE, {"fleet": True})
    assert status == 409 and answer["details"]["reason"] == "no_fleet_hold"


async def test_a_router_hold_release_is_audited(disks: Any, opened: None) -> None:
    flow = await _flow()
    flow.w.hold()
    result = await flow.engine.async_release_hold(flow.rid, ADMIN, token_type=SESSION)
    assert result.code == "hold_released"
    [done] = _events(flow, hj.AUDIT_ADMIN_STEP)
    assert done["data"]["code"] == "hold_released"


# --- admin step: release a stuck record ------------------------------------------------


async def test_an_admin_releases_a_stuck_record(disks: Any, opened: None) -> None:
    flow = await _flow()
    record = await flow.waiting()
    engine = flow.engine
    early = await engine.async_release_stuck(
        record.action_id, ADMIN, token_type=SESSION
    )
    assert early.code == "state_not_allowed"
    started = asyncio.Event()

    async def hang(name: str) -> Any:
        started.set()
        await asyncio.sleep(3600)

    flow.gw.api.restart_service_typed = hang
    with _no_ssh():
        await flow.approve(record)
        await asyncio.wait_for(started.wait(), 10)  # fails, never hangs
        assert flow.store.get(record.action_id).state is S.EXECUTING
        busy = await engine.async_release_stuck(
            record.action_id, ADMIN, token_type=SESSION
        )
        assert busy.code == "action_busy"
        # the step of this engine is gone (as after a restart of HA)
        engine._flow_busy = lambda _aid: False
        done = await engine.async_release_stuck(
            record.action_id, ADMIN, token_type=SESSION
        )
        assert done.ok and done.code == "stuck_released"
        after = flow.store.get(record.action_id)
        assert after.state is S.MANUAL_RECOVERY_REQUIRED
        assert flow.store.loop.hold_on(flow.rid, flow.store.now()) is not None
        [audit] = _events(flow, hj.AUDIT_ADMIN_STEP)
        assert audit["data"]["code"] == "stuck_released"
        await engine.async_stop()


async def test_the_stuck_route(http: Any) -> None:
    record = await _waiting(http)
    status, answer = await http.post(url(record.action_id, "release-stuck"), {})
    assert status == 409 and answer["details"]["reason"] == "state_not_allowed"
    status, answer = await http.post(url(record.action_id, "release-stuck"), {"x": 1})
    assert status == 400


# --- the engine asks the loop protection before the durable step ----------------------


@pytest.mark.parametrize("view", ["blocked", "unknown"])
async def test_the_engine_asks_the_loop_before_the_durable_step(
    disks: Any, opened: None, view: str
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    engine = flow.engine
    real = engine._loop_of
    durable = AsyncMock(wraps=flow.store.async_apply_durable)
    flow.store.async_apply_durable = durable

    def loop_of(action: hm.RemediationAction, v: Any) -> Any:
        if action.state is not S.APPROVED:
            return real(action, v)
        if view == "unknown":
            return None
        return {**(real(action, v) or {}), "blocked_by": "breaker_open"}

    engine._loop_of = loop_of
    with _no_ssh():
        await flow.approve(record)
        await flow.idle()
    after = flow.store.get(record.action_id)
    assert after.state is S.CANCELLED
    want = "breaker_open" if view == "blocked" else "loop_view_unknown"
    assert flow.last_reason(record.action_id) == want
    assert flow.writes() == []
    assert durable.await_count == 0
    assert engine.counters["consumed_unused"] == 0


# --- audit: consumed_unused and a repeated approval ------------------------------------


async def test_consumed_unused_has_its_own_audit_entry(
    disks: Any, opened: None
) -> None:
    from custom_components.openwrt_router import heal_store as hs

    flow = await _flow()
    record = await flow.waiting()
    flow.store.async_apply_durable = AsyncMock(side_effect=hs.HealStoreError("x"))
    await flow.approve(record)
    await flow.idle()
    assert flow.engine.counters["consumed_unused"] == 1
    [entry] = _events(flow, hj.AUDIT_CONSUMED_UNUSED)
    assert entry["result"] == "failure"
    assert entry["data"]["code"] == "not_durable"
    assert flow.writes() == []


async def test_a_repeated_approval_is_audited(disks: Any, opened: None) -> None:
    flow = await _flow()
    record = await flow.waiting()
    with _no_ssh():
        first = await flow.approve(record)
        await flow.idle()
        second = await flow.approve(record)
        await flow.idle()
        third = await flow.approve(record)
        await flow.idle()
    assert first.code == "approved"
    assert second.code == third.code == "already_approved"
    # never deduplicated: one entry per press
    assert len(_events(flow, hj.AUDIT_APPROVAL_REPEATED)) == 2


# --- the executor checks the latch; a refusal never leaves EXECUTING ------------------


async def test_the_executor_checks_the_latch_itself(
    disks: Any, opened: None, monkeypatch: pytest.MonkeyPatch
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
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", False)
    api = AsyncMock()
    result = await hexe.async_execute(ticket, flow.store, api)
    assert result.refused is hexe.ExecutionRefused.NOT_RELEASED
    assert not result.called
    api.restart_service_typed.assert_not_called()
    # a record outside EXECUTING is never settled
    assert (
        await hexe.async_settle_unsent(
            ticket, flow.store, hexe.ExecutionRefused.NOT_RELEASED
        )
        is None
    )
    assert flow.store.get(record.action_id).state is S.WAITING_APPROVAL
    # nor a refusal that is not a settled one
    assert (
        await hexe.async_settle_unsent(
            ticket, flow.store, hexe.ExecutionRefused.NOT_EXECUTING
        )
        is None
    )


async def test_a_refusal_after_the_durable_step_never_sticks(
    disks: Any, opened: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The latch closes while the durable EXECUTING step awaits the disk:
    the executor refuses, the record ends as "not sent" (no hold, the
    breaker does not count it) instead of hanging in EXECUTING."""
    flow = await _flow()
    record = await flow.waiting()
    store = flow.store
    real = store.async_apply_durable

    async def meanwhile(*args: Any, **kw: Any) -> Any:
        result = await real(*args, **kw)
        if args[1] is S.EXECUTING:
            monkeypatch.setattr(he, "WRITE_PATH_RELEASED", False)
        return result

    store.async_apply_durable = meanwhile
    with _no_ssh():
        await flow.approve(record)
        await flow.idle()
    after = store.get(record.action_id)
    assert after.state is not S.EXECUTING
    assert _call_reason(after) == "call_not_sent_write_path_not_released"
    assert after.execution.call_result is hm.CallResult.REJECTED
    assert after.execution.call_started_at is None
    assert hx.outcome_of(after).counts_as_failure is False
    assert flow.writes() == []


# --- strict bodies ----------------------------------------------------------------------


async def test_a_repeated_json_key_is_refused(http: Any) -> None:
    flow = http.flow
    raw = json.dumps({"router_id": flow.rid, "mode": "observe"})[:-1]
    raw += ', "mode": "approval"}'
    audits = http.audits()
    status, answer = await http.post(SETTINGS, raw=raw.encode())
    assert status == 400
    assert answer["details"] == {"field": "body", "reason": "duplicate_key"}
    assert http.audits() > audits
    assert flow.store.settings.router(flow.rid).mode is hm.HealMode.APPROVAL


# --- blocked_by in the plans ------------------------------------------------------------


async def test_the_plan_names_what_stops_the_execution(
    disks: Any, opened: None
) -> None:
    flow = await _flow()
    record = await flow.waiting()
    engine = flow.engine
    plan = engine.plan_for(record).to_dict()
    assert plan["blocked_by"] == []
    flow.w.hold()
    plan = engine.plan_for(record).to_dict()
    assert plan["blocked_by"] == [he.BLOCK_ROUTER_HELD]
    assert set(plan["blocked_by"]) <= set(plan["blockers"])
    assert set(he.EXECUTION_STOPPERS) >= {
        he.BLOCK_NOT_RELEASED,
        "breaker_open",
        he.BLOCK_ROUTER_HELD,
    }
