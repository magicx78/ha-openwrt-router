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
* the DHCP pool fact (preflight, candidate, coordinator; since C2-I it no
  longer blocks a restart) and the conservative outage estimate and
  verification window.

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
from custom_components.openwrt_router import heal_views as hviews
from custom_components.openwrt_router.api import OpenWrtMethodNotFoundError
from custom_components.openwrt_router.core_models import MODULE_EVENT_PREFIXES
from custom_components.openwrt_router.dhcp_health import DnsDependency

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


def test_c2i_no_restart_needs_a_dhcp_pool() -> None:
    """C2-I (user's decision "Ja, auch ohne Pool"): the pool count blocks
    no restart any more, known, zero or unknown."""
    assert hpf.DHCP_POOL_SERVICES == frozenset()
    unknown = hpf.dhcp_pool_fact(None)
    none = hpf.dhcp_pool_fact(type("C", (), {"active_dhcp_pool_count": 0})())
    one = hpf.dhcp_pool_fact(type("C", (), {"active_dhcp_pool_count": 1})())
    for service in ("dnsmasq", "odhcpd", "firewall", None):
        for fact in (unknown, none, one):
            assert hpf.dhcp_pool_blocker(service, fact) is None


@pytest.mark.parametrize(
    "pools",
    [1, 3, 0, hpf.unknown(hpf.REASON_DHCP_POOL_UNKNOWN, hpf.DHCP_POOL_SOURCE)],
)
def test_c2i_the_preflight_passes_without_a_pool(pools: Any) -> None:
    c = run("service.restart", DNSMASQ, dhcp_pools_active=pools).check(
        "components_known"
    )
    assert (c.status, c.reason) == (CS.PASS, "service_known_enabled")
    assert "dhcp_pools_active" not in c.facts_used


@pytest.mark.parametrize(
    ("row", "status", "reason"),
    [
        (("dnsmasq", False, False), CS.FAIL, "service_disabled_on_purpose"),
        (("dnsmasq", False, None), CS.UNKNOWN, "service_enabled_unknown"),
        (("odhcpd", True, True), CS.UNKNOWN, "service_not_in_poll"),
    ],
)
def test_c2i_what_guards_a_restart_without_a_pool(
    row: tuple[str, bool, Any], status: CS, reason: str
) -> None:
    """The safety condition instead of the pool (C2-I): dnsmasq in the
    fresh poll, ``enabled`` known and True. A dnsmasq switched off on
    purpose (the smallest AP) fails, an unknown one blocks."""
    c = run(
        "service.restart",
        DNSMASQ,
        dhcp_pools_active=0,
        services=hpf.known((row,), "coordinator.data.services"),
    ).check("components_known")
    assert (c.status, c.reason) == (status, reason)
    assert c.blocks


def test_the_pool_count_is_part_of_the_fingerprint() -> None:
    assert "dhcp_pools_active" in hpf.FINGERPRINT_FACTS


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_c2i_a_dnsmasq_restart_is_proposed_without_a_pool(env: Any) -> None:
    """C2-I: the production source proposes the dnsmasq restart with any
    pool count, also none or unknown (an AP)."""
    engine = await start(env, Diagnosed(env.world.hass))
    env.dnsmasq_down()
    record = env.open_dns()
    coordinator = env.coordinator
    assert coordinator.active_dhcp_pool_count >= 1
    source = he.MemoryExecutionSource()
    recorded = list(env.calls)
    assert source.candidate(engine, record) is not None
    coordinator._dhcp_pools = []
    assert coordinator.active_dhcp_pool_count == 0
    assert source.candidate(engine, record) is not None
    coordinator._dhcp_config_known = False
    assert coordinator.active_dhcp_pool_count is None
    assert source.candidate(engine, record) is not None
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


# --- review of C2-H ---------------------------------------------------------------------


async def test_p2_1_the_call_is_journaled_without_a_tick(
    disks: Any, opened: None
) -> None:
    """After the router call the journal writes the steps at once (not with
    the next tick, which is up to 300 s away)."""
    flow = await Flow().start()
    engine = flow.engine
    journal = hj.HealJournal(
        engine.hass, clock=flow.w.clock, monotonic=flow.w.clock.mono
    )
    journal.start(flow.store.actions, [])
    journal.bind(flow.w.api)
    engine.journal = journal
    record = await flow.waiting()
    with _no_ssh():
        await flow.approve(record)
        await flow.idle()
    assert flow.writes()
    kinds = [str(e.type) for e in flow.w.api.events(limit=500)]
    assert "self_healing.action_executing" in kinds
    assert "self_healing.action_verifying" in kinds


def _granted(flow: Flow) -> int:
    """Grants of the preflight's guard action (its rate window)."""
    calls = flow.w.api.guard._guard._calls.get((he.GUARD_PREFLIGHT, flow.rid))
    return 0 if calls is None else len(calls)


async def test_p3_1_a_rate_refusal_books_nothing(disks: Any, opened: None) -> None:
    flow = await _flow()
    first = await flow.waiting()
    granted = _granted(flow)
    assert granted == 1
    guard = flow.w.api.guard
    assert guard.rate_retry_after(he.GUARD_PREFLIGHT, flow.rid) is not None
    await flow.engine.async_reject(first.action_id, ADMIN, token_type=SESSION)
    second = flow.proposed("inc-2")
    stats = dict(flow.w.api.guard._guard.stats)
    events = len(list(flow.w.api.events(limit=5000)))
    for _ in range(3):
        result = await flow.engine.async_request_preflight(
            second, ADMIN, token_type=SESSION
        )
        assert result.code == "preflight_rate_limited"
    # asked before the admin check: no decision, no grant, no audit entry
    assert _granted(flow) == granted
    assert dict(flow.w.api.guard._guard.stats) == stats
    assert len(list(flow.w.api.events(limit=5000))) == events
    assert flow.store.get(second).state is S.PROPOSED


async def test_p3_1_no_candidate_uses_no_window(disks: Any, opened: None) -> None:
    """``nothing_executable`` and ``not_in_planning`` leave the 30 s free."""
    flow = await _flow()
    engine = flow.engine
    source_id = flow.proposed()
    flow.source.candidate_action = None
    result = await engine.async_request_preflight(source_id, ADMIN, token_type=SESSION)
    assert result.code == he.BLOCK_NOT_EXECUTABLE
    assert flow.w.api.guard.rate_retry_after(he.GUARD_PREFLIGHT, flow.rid) is None
    assert _granted(flow) == 0
    flow.source.candidate_action = hc.validate(
        "service.restart", {"service": "dnsmasq"}
    )
    # the same record right away: the window was left free
    result = await engine.async_request_preflight(source_id, ADMIN, token_type=SESSION)
    assert result.ok, result.code
    await flow.idle()
    assert _granted(flow) == 1
    # the superseded observe record: not in planning, nothing booked
    _rate_reset(flow)
    result = await engine.async_request_preflight(source_id, ADMIN, token_type=SESSION)
    assert result.code == he.BLOCK_NOT_PLANNING
    assert _granted(flow) == 0


async def test_p3_1_racing_requests_get_one_grant(disks: Any, opened: None) -> None:
    """The peek is read only; the grant still enforces the limit."""
    flow = await _flow()
    engine = flow.engine
    engine._preflight_rate_peek = lambda _rid: False  # both pass the peek
    first = await flow.waiting()
    verified = await engine._verified(ADMIN)
    assert (
        engine._preflight_rate(verified, flow.rid, first.action_id)
        == "preflight_rate_limited"
    )


@pytest.mark.parametrize("code", ["no_active_dhcp_pool", "dhcp_pool_unknown"])
async def test_p3_2_the_pool_refusal_reaches_the_route(
    disks: Any, opened: None, code: str
) -> None:
    flow = await _flow()
    flow.source.candidate_action = None
    flow.source.refusal = lambda _engine, _record: code
    source_id = flow.proposed()
    result = await flow.engine.async_request_preflight(
        source_id, ADMIN, token_type=SESSION
    )
    assert (result.ok, result.code) == (False, code)
    # any other answer of the source stays the generic code
    flow.source.refusal = lambda _engine, _record: "192.168.1.1"
    result = await flow.engine.async_request_preflight(
        source_id, ADMIN, token_type=SESSION
    )
    assert result.code == he.BLOCK_NOT_EXECUTABLE


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_c2i_the_plan_names_no_pool_blocker(env: Any) -> None:
    """C2-I: neither a missing nor an unknown pool is a blocker of the
    plan or a refusal of the source."""
    engine = await start(env, Diagnosed(env.world.hass))
    env.dnsmasq_down()
    record = env.open_dns()
    source = he.MemoryExecutionSource()
    coordinator = env.coordinator
    restart = hm.RemediationAction.new(
        router_id=record.router_id,
        action_type="service.restart",
        ts=engine.clock(),
        actor=hm.Actor.ENGINE,
        reason="t",
        params={"service": "dnsmasq"},
    )
    for setup in ("pools", "none", "unknown"):
        if setup == "none":
            coordinator._dhcp_pools = []
        if setup == "unknown":
            coordinator._dhcp_config_known = False
        plan = engine.plan_for(record)
        assert "no_active_dhcp_pool" not in plan.blockers
        assert "dhcp_pool_unknown" not in plan.blockers
        assert source.refusal(engine, record) is None
        assert source.refusal(engine, restart) is None


def test_p3_3_an_unknown_loop_view_stops_the_execution() -> None:
    for code in (
        he.BLOCK_HISTORY_UNKNOWN,
        hpf.REASON_NO_DHCP_POOL,
        hpf.REASON_DHCP_POOL_UNKNOWN,
    ):
        assert code in he.EXECUTION_STOPPERS


def test_p3_4_breaker_parts_follow_the_model_tokens() -> None:
    assert hviews._KEY_PART.pattern == hm._TOKEN_RE.pattern
    check = hviews._key_part("component")
    for good in ("dnsmasq", "eth0.1@br-lan", "Radio0", "wan:6"):
        assert check(good) == good
    for bad in ("", "A B", "-x", "x" * 65, 1, None, "a/b"):
        with pytest.raises(hviews.RequestError):
            check(bad)


async def test_p3_4_the_route_takes_a_token_component(http: Any) -> None:
    flow = http.flow
    body = {
        "router_id": flow.rid,
        "action_type": "service.restart",
        "component": "eth0.1@br-lan",
    }
    status, answer = await http.post(BREAKER_ACK, body)
    assert (status, answer["details"]["reason"]) == (409, "breaker_not_open")


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_p3_5_an_unreadable_dhcp_config_is_unknown(env: Any) -> None:
    coordinator = env.coordinator
    assert coordinator.active_dhcp_pool_count is not None
    coordinator.api.get_dhcp_config = AsyncMock(
        side_effect=OpenWrtMethodNotFoundError("uci")
    )
    await coordinator._fetch_dhcp_config()
    assert coordinator.active_dhcp_pool_count is None
    # an ordinary failure keeps the last known pools (as before)
    coordinator._dhcp_config_known = True
    coordinator.api.get_dhcp_config = AsyncMock(side_effect=RuntimeError("x"))
    await coordinator._fetch_dhcp_config()
    assert coordinator.active_dhcp_pool_count is not None


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_c2i_the_dns_dependency_does_not_outlive_a_failed_read(
    env: Any,
) -> None:
    """C2-I review 4 P3-1/P3-4: the DNS dependency is proof for
    Self-Healing; after any failed read it is unknown (the pools are kept
    as before)."""
    coordinator = env.coordinator
    good = {
        "d": {".type": "dnsmasq"},
        "lan": {".type": "dhcp", "interface": "lan", "ignore": "1"},
    }
    coordinator.api.get_dhcp_config = AsyncMock(return_value=good)
    await coordinator._fetch_dhcp_config()
    assert coordinator._dhcp_dns_dependency == DnsDependency(
        frozenset(), False, True
    )
    coordinator.api.get_dhcp_config = AsyncMock(side_effect=RuntimeError("x"))
    await coordinator._fetch_dhcp_config()
    assert coordinator._dhcp_dns_dependency is None
    assert coordinator._dhcp_config_known is True  # pools kept
    # kept, but not for ever: two missed reads in a row and the count is unknown
    assert coordinator.active_dhcp_pool_count is not None
    polls = coordinator._board_poll_count
    coordinator._board_poll_count = polls + 2 * const.DHCP_CONFIG_RETRY_CYCLES + 1
    assert coordinator.active_dhcp_pool_count is None
    coordinator._board_poll_count = polls
    coordinator.api.get_dhcp_config = AsyncMock(return_value=good)
    await coordinator._fetch_dhcp_config()
    coordinator.api.get_dhcp_config = AsyncMock(
        side_effect=OpenWrtMethodNotFoundError("uci")
    )
    await coordinator._fetch_dhcp_config()
    # not readable any more: the poll publishes no dependency
    # (data.dhcp_dns_dependency is gated on _dhcp_config_known)
    assert coordinator._dhcp_config_known is False
