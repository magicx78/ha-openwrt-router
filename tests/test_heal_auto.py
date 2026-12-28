"""Self-Healing without asking (docs/self-healing.md section 19).

* the rules (``heal_auto``): every fact that is wrong or unknown refuses;
* delivered locked: ``AUTO_HEAL_RELEASED`` is a code constant, off; with
  either latch closed the automatic never writes to a router;
* the dry run from real polls (router model, NI, diagnostics, the production
  facts source), memory only;
* the whole path with both latches opened by the test: exactly one restart
  on a simulated router, one try per fault, limits, restart, breaker, hold,
  fleet pause, maintenance;
* the choice for the whole home: rights, token, consent, latch, route.

Nothing here talks to a real router.
"""

from __future__ import annotations

import ast
import dataclasses
from pathlib import Path
from typing import Any

import pytest
from core_testkit import USER_ID
from test_diag_runtime import disk, ni_disks
from test_heal_c2_executor import ADMIN, PLAIN, RESTART, SESSION, Flow, opened
from test_heal_c2_facts import core
from test_heal_c2_verify_flow import (
    VSource,
    _held,
    _judge_until_end,
    _reloaded,
    _restarted,
    later,
)
from test_heal_c2_write_routes import Http, http
from test_heal_c2i_live_facts import STOPPED, Live, dnsmasq_fails, live
from test_heal_guard_buttons_v1530 import _no_ssh
from test_heal_preflight_v1530 import facts as pf_facts
from test_heal_store_v1530 import disks
from test_heal_verify_v1530 import GREEN_AFTER, u
from test_heal_x_engine_v1530 import quiet_security

from custom_components.openwrt_router import heal_auto as ha
from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_preflight as hpf
from custom_components.openwrt_router import heal_views as hv

__all__ = [
    "core",
    "disk",
    "disks",
    "http",
    "live",
    "ni_disks",
    "opened",
    "quiet_security",
]

S = hm.ActionState
M = hm.HealMode
PKG = Path(he.__file__).parent
AUTOMATION = hv.SelfHealingAutomationView.url

GREEN: dict[str, Any] = {
    "action_type": "service.restart",
    "params": {"service": "dnsmasq"},
    "requires_approval": True,
    "risk_class": 2,
    "risk_reasons": ("clients_affected",),
    "service_fault": True,
    "dependant_routers": 0,
    "dependant_clients": 0,
    "dependants_behind": 0,
    "routers_to_confirm": 0,
    "dhcp_pools": 0,
    "config_unapplied": None,
    "config_change_24h": None,
    "in_maintenance": False,
    "fault_age_s": 1200.0,
    "manual_write": False,
    "other_routers_same_fault": 0,
    "repair_running": False,
    "tried": False,
    "router_24h": 0,
    "fleet_24h": 0,
    "loop_blocked": False,
    "findings": 0,
    "blocking_checks": (),
}


# --- the rules -------------------------------------------------------------------------


def test_everything_known_and_harmless_is_allowed() -> None:
    v = ha.verdict(ha.AutoFacts(**GREEN))
    assert v.allowed and v.outcome == ha.WOULD_REPAIR


def test_an_unsure_place_in_the_tree_does_not_stop_a_dnsmasq_restart() -> None:
    reasons = ("clients_affected", "dependants_lower_bound")
    assert ha.verdict(ha.AutoFacts(**{**GREEN, "risk_reasons": reasons})).allowed
    # who uses the service is another question and still refuses
    for name in ("dependant_routers", "dependants_behind", "routers_to_confirm"):
        facts = {**GREEN, "risk_reasons": reasons, name: 1}
        assert not ha.verdict(ha.AutoFacts(**facts)).allowed


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("action_type", "router.reboot", ha.NOT_IN_SET),
        ("params", {"service": "network"}, ha.NOT_IN_SET),
        ("params", {"service": "dnsmasq", "x": 1}, ha.NOT_IN_SET),
        ("requires_approval", False, ha.NOT_APPROVABLE),
        ("risk_class", 3, ha.RISK_RAISED),
        ("risk_reasons", ("clients_affected", "is_gateway"), ha.RISK_RAISED),
        ("service_fault", False, ha.FAULT_UNPROVEN),
        ("dependant_routers", 1, ha.OTHERS_DEPEND),
        ("dependant_clients", 3, ha.OTHERS_DEPEND),
        ("dependants_behind", 1, ha.OTHERS_DEPEND),
        ("routers_to_confirm", 1, ha.ROUTERS_UNCLEAR),
        ("dhcp_pools", 1, ha.DHCP_SERVER),
        ("config_unapplied", True, ha.CONFIG_CHANGED),
        ("config_change_24h", True, ha.CONFIG_CHANGED),
        ("in_maintenance", True, ha.MAINTENANCE),
        ("fault_age_s", 599.0, ha.TOO_YOUNG),
        ("manual_write", True, ha.MANUAL_CHANGE),
        ("other_routers_same_fault", 1, ha.SEVERAL_ROUTERS),
        ("repair_running", True, ha.REPAIR_RUNNING),
        ("tried", True, ha.TRIED_ALREADY),
        ("router_24h", 1, ha.LIMIT_ROUTER),
        ("fleet_24h", 2, ha.LIMIT_FLEET),
        ("loop_blocked", True, ha.LOOP_BLOCKED),
        ("findings", 1, ha.SECURITY),
        ("blocking_checks", ("backup_present",), ha.CHECK_BLOCKED),
    ],
)
def test_each_fact_alone_refuses(field: str, value: Any, reason: str) -> None:
    v = ha.verdict(ha.AutoFacts(**{**GREEN, field: value}))
    assert v.reasons == (reason,)
    assert v.outcome == (ha.WAITING if reason == ha.TOO_YOUNG else ha.ASK)


@pytest.mark.parametrize(
    "field",
    sorted(
        set(GREEN)
        - {"params", "requires_approval", "risk_reasons"}
        # the two that operation never knows: the empty pool list covers them
        - {"config_unapplied", "config_change_24h"}
    ),
)
def test_each_unknown_fact_refuses(field: str) -> None:
    assert not ha.verdict(ha.AutoFacts(**{**GREEN, field: None})).allowed


def test_nothing_known_is_no_repair() -> None:
    assert ha.verdict(ha.AutoFacts()).reasons == (ha.NO_REPAIR,)


def test_the_log_keeps_one_row_per_fault_and_is_bounded() -> None:
    log: list[dict[str, Any]] = []
    young = ha.AutoVerdict(reasons=(ha.TOO_YOUNG,))
    yes = ha.AutoVerdict(reasons=())

    def note(key: str, v: ha.AutoVerdict, now: float, **kw: Any) -> bool:
        return ha.note(log, key=key, router_id="r", result=v, now=now, **kw)

    assert note("a", young, 1.0) and not note("a", young, 2.0)
    assert note("a", yes, 3.0)
    assert (log[0]["outcome"], log[0]["first_at"], log[0]["last_at"]) == (
        ha.WOULD_REPAIR,
        1.0,
        3.0,
    )
    assert note("a", yes, 4.0, started="rem_x")
    assert not note("a", young, 5.0)  # what really happened stays
    assert log[0]["outcome"] == ha.STARTED
    assert note("b", young, 6.0)
    assert ha.close_waiting(log, {"b"}, 7.0) is False
    assert ha.close_waiting(log, set(), 7.0) is True
    assert log[1]["outcome"] == ha.GONE
    for n in range(60):
        note(f"k{n}", yes, 8.0)
    assert len(log) == ha.LOG_MAX
    assert ha.clean_log(log) == log
    assert ha.clean_log([*log[:1], {"key": 1}, None, "x"]) == log[:1]
    assert ha.clean_log("damaged") == ha.clean_log(None) == []


# --- delivered locked -------------------------------------------------------------------


def test_the_second_latch_is_off_and_a_code_constant() -> None:
    """Do not change this to make another test pass: opening it needs its own
    acceptance on a router and the user's explicit yes."""
    assert he.AUTO_HEAL_RELEASED is False
    assert he.auto_heal_released() is False
    found = []
    for path in sorted(PKG.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Name)
                and node.id == "AUTO_HEAL_RELEASED"
                and isinstance(node.ctx, ast.Store)
            ) or (
                isinstance(node, ast.Constant) and node.value == "AUTO_HEAL_RELEASED"
            ):
                found.append(path.name)
    assert found == ["heal_engine.py"]


def test_the_automatic_needs_both_latches(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(he, "AUTO_HEAL_RELEASED", True)
    assert he.auto_heal_released() is False
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", True)
    assert he.auto_heal_released() is True


# --- the dry run from real polls ----------------------------------------------------------


@pytest.mark.usefixtures("quiet_security")
async def test_the_dry_run_judges_real_polls_without_a_router_call(
    live: Live,
) -> None:
    """Router model -> coordinator -> NI and diagnostics -> the production
    facts: an AP nobody depends on whose dnsmasq procd gave up. First too
    young, then "would have repaired"; Observe, no router call, nothing
    started, and the log survives a restart of Home Assistant."""
    live.as_ap()
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    engine = live.engine
    calls = list(live.calls)
    engine.tick()
    [row] = engine.store.auto_log
    assert row["outcome"] == ha.WAITING, row
    for _ in range(6):
        await live.polls(services=STOPPED)
    live.internet()
    calls = list(live.calls)
    engine.tick()
    [row] = engine.store.auto_log
    assert (row["outcome"], row["reasons"], row["checks"]) == (ha.WOULD_REPAIR, [], [])
    assert live.calls == calls  # memory only
    assert {a.action_type for a in engine.store.actions.values()} == {he.OBSERVE_ACTION}
    body = hv.automation_body(engine, admin=True, now=1.0)
    assert body["choice"] == "watch" and body["auto_released"] is False
    assert [f["outcome"] for f in body["faults"]] == [ha.WOULD_REPAIR]


@pytest.mark.usefixtures("quiet_security")
async def test_the_dry_run_never_would_restart_a_dhcp_gateway(live: Live) -> None:
    await live.diagnostics()
    await dnsmasq_fails(live)
    for _ in range(6):
        await live.polls(services=STOPPED)
    live.internet()
    live.engine.tick()
    [row] = live.engine.store.auto_log
    assert row["outcome"] == ha.ASK
    assert {ha.DHCP_SERVER, ha.OTHERS_DEPEND} <= set(row["reasons"])


# --- the whole path, both latches opened by the test ----------------------------------------


@pytest.fixture
def unlocked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", True)
    monkeypatch.setattr(he, "AUTO_HEAL_RELEASED", True)


class AutoSource(VSource):
    """The facts of a stopped dnsmasq on an AP nobody depends on."""

    def __init__(self, flow: Flow) -> None:
        super().__init__(flow)
        self.auto: dict[str, Any] = {}
        self.over = {"dhcp_pools_active": 0}

    def auto_facts(self, engine: Any, record: Any) -> ha.AutoFacts:
        known = {
            k: v
            for k, v in GREEN.items()
            if k
            not in {
                # what the engine adds itself
                "in_maintenance",
                "fault_age_s",
                "manual_write",
                "other_routers_same_fault",
                "repair_running",
                "tried",
                "router_24h",
                "fleet_24h",
                "loop_blocked",
                "findings",
            }
        }
        return ha.AutoFacts(**{**known, **self.auto})

    def preflight_facts(self, engine: Any, record: Any) -> hpf.PreflightFacts:
        pf = super().preflight_facts(engine, record)
        # like the collector: the path follows the router's mode
        return dataclasses.replace(
            pf, run_path=hpf._run_path(engine.store, record.router_id)
        )


async def _aflow(mode: hm.HealMode = M.AUTO_HEAL) -> tuple[Flow, AutoSource]:
    flow = Flow()
    source = AutoSource(flow)
    flow.source = source
    await flow.start(mode=mode)
    return flow, source


def fault(flow: Flow, incident: str = "inc-1", age: float = 1200.0) -> str:
    """The observe record of a dnsmasq fault that began ``age`` s ago."""
    now = flow.engine.clock()
    action = hm.RemediationAction.new(
        router_id=flow.rid,
        action_type=he.OBSERVE_ACTION,
        ts=now,
        actor=hm.Actor.ENGINE,
        reason="incident_opened",
        params={"incident": incident, "first_seen": now - age},
        incident_id=incident,
        incident_type=he.AUTO_INCIDENT,
    )
    aid = flow.store.add(action).action.action_id
    for state in (S.ANALYZED, S.PROPOSED):
        flow.store.apply(aid, state, actor=hm.Actor.ENGINE, ts=now, reason="step")
    return aid


async def tick(flow: Flow) -> None:
    with _no_ssh():
        flow.engine.tick()
        await flow.idle()


def repairs(flow: Flow) -> list[hm.RemediationAction]:
    return [
        a for a in flow.store.actions.values() if a.action_type == he.SERVICE_RESTART
    ]


@pytest.mark.usefixtures("unlocked")
async def test_a_safe_fault_is_repaired_once_and_verified(disks: Any) -> None:
    flow, source = await _aflow()
    fault(flow)
    await tick(flow)
    assert flow.writes() == [RESTART]
    [record] = repairs(flow)
    assert record.state is S.VERIFYING, record.history[-1].reason
    assert he.is_automatic(record)
    [step] = [h for h in record.history if h.to_state is S.APPROVED]
    assert (step.from_state, step.actor, step.reason) == (
        S.PREFLIGHT,
        hm.Actor.ENGINE,
        he.AUTO_APPROVED,
    )
    assert record.approval.guard_approval_id is None
    assert record.approval.decided_by is hm.Actor.ENGINE
    audit = [e for e in flow.w.api.events(limit=500) if he.GUARD_AUTO_RESTART in str(e)]
    assert audit, "the core audited the automatic grant"
    assert flow.store.auto_log[-1]["outcome"] == ha.STARTED
    assert flow.store.auto_log[-1]["repair_id"] == record.action_id
    later(flow, 700)
    source.next = dict(GREEN_AFTER)
    done = await _judge_until_end(flow, record.action_id)
    assert done.state is S.RESOLVED
    assert flow.writes() == [RESTART]


@pytest.mark.parametrize("latch", ["WRITE_PATH_RELEASED", "AUTO_HEAL_RELEASED"])
@pytest.mark.usefixtures("unlocked")
async def test_one_closed_latch_means_no_write(
    disks: Any, monkeypatch: pytest.MonkeyPatch, latch: str
) -> None:
    """Also with a hand-edited ``auto_heal`` in the file."""
    monkeypatch.setattr(he, latch, False)
    flow, _source = await _aflow()
    fault(flow)
    await tick(flow)
    assert flow.writes() == [] and repairs(flow) == []
    assert flow.store.auto_log[-1]["outcome"] == ha.WOULD_REPAIR


@pytest.mark.parametrize("mode", [M.OBSERVE, M.APPROVAL])
@pytest.mark.usefixtures("unlocked")
async def test_only_a_router_on_automatic_is_repaired(
    disks: Any, mode: hm.HealMode
) -> None:
    flow, _source = await _aflow(mode)
    fault(flow)
    await tick(flow)
    assert flow.writes() == [] and repairs(flow) == []


@pytest.mark.parametrize(
    "case",
    ["young", "maintenance", "maintenance_unknown", "finding", "held", "paused"]
    + ["manual_write", "depends", "module_off"],
)
@pytest.mark.usefixtures("unlocked")
async def test_whatever_speaks_against_it_leaves_it_to_a_person(
    disks: Any, case: str
) -> None:
    flow, source = await _aflow()
    engine, now = flow.engine, flow.engine.clock()
    fault(flow, age=100.0 if case == "young" else 1200.0)
    if case.startswith("maintenance"):
        value = None if case.endswith("unknown") else True
        engine._ni_maintenance = lambda _rid: value
    elif case == "finding":
        engine.open_security_findings = lambda _rid: 1
    elif case == "held":
        flow.store.loop.holds[flow.rid] = hm.RouterHold(
            router_id=flow.rid,
            reason=hm.HoldReason.OUTCOME_UNKNOWN,
            since=flow.store.now(),
        )
    elif case == "paused":
        flow.store.loop.fleet = dataclasses.replace(
            flow.store.loop.fleet, paused_until=flow.store.now() + 9000, reason="x"
        )
    elif case == "manual_write":
        flow.store.record_external_write(
            hm.ExternalWrite(
                router_id=flow.rid, source="switch.service", target="dnsmasq", ts=now
            )
        )
    elif case == "depends":
        source.auto = {"dependant_clients": 2}
    elif case == "module_off":
        flow.store.set_settings(dataclasses.replace(flow.store.settings, enabled=False))
    await tick(flow)
    assert flow.writes() == [] and repairs(flow) == []


@pytest.mark.usefixtures("unlocked")
async def test_a_change_between_start_and_call_stops_it(disks: Any) -> None:
    """The verdict is asked again right before the call."""
    flow, source = await _aflow()
    fault(flow)
    real = source.preflight_facts

    def meanwhile(engine: Any, record: Any) -> Any:
        if source.collected >= 1:  # the last preflight
            source.auto = {"dependant_clients": 1}
        return real(engine, record)

    source.preflight_facts = meanwhile  # type: ignore[method-assign]
    await tick(flow)
    [record] = repairs(flow)
    assert flow.last_reason(record.action_id) == he.AUTO_NOT_SAFE
    assert record.approval.status is hm.ApprovalStatus.INVALIDATED
    assert flow.writes() == []


@pytest.mark.usefixtures("unlocked")
async def test_an_admin_switching_back_stops_it(disks: Any) -> None:
    flow, source = await _aflow()
    fault(flow)
    real = source.preflight_facts

    def meanwhile(engine: Any, record: Any) -> Any:
        flow.set_mode(M.APPROVAL)
        return real(engine, record)

    source.preflight_facts = meanwhile  # type: ignore[method-assign]
    await tick(flow)
    [record] = repairs(flow)
    assert flow.last_reason(record.action_id) == "mode_changed"
    assert flow.writes() == []


@pytest.mark.usefixtures("unlocked")
async def test_a_blocked_preflight_is_no_second_automatic_try(disks: Any) -> None:
    flow, source = await _aflow()
    fault(flow)
    source.over = {"dhcp_pools_active": 0, "lock_holder": "engine"}
    await tick(flow)
    [record] = repairs(flow)
    assert flow.last_reason(record.action_id) == "preflight_blocked"
    source.over = {"dhcp_pools_active": 0}
    fault(flow)  # the reconcile adopts the open fault again
    await tick(flow)
    assert flow.writes() == [] and len(repairs(flow)) == 1
    # ... but a person can still have it repaired, on the same router mode
    [open_fault] = [
        a for a in flow.store.open_actions() if a.action_type == he.OBSERVE_ACTION
    ]
    result = await flow.engine.async_request_preflight(
        open_fault.action_id, ADMIN, token_type=SESSION
    )
    assert result.ok, result.code
    await flow.idle()
    record = flow.store.get(result.action.action_id)
    assert record.state is S.WAITING_APPROVAL, record.history[-1].reason
    assert (await flow.approve(record)).ok
    await flow.idle()
    assert flow.writes() == [RESTART]


@pytest.mark.usefixtures("unlocked")
async def test_a_failed_automatic_repair_stops_the_automatic(disks: Any) -> None:
    flow, source = await _aflow()
    fault(flow)
    await tick(flow)
    [record] = repairs(flow)
    source.next = {n: u("poll_failed") for n in GREEN_AFTER}
    done = await _judge_until_end(flow, record.action_id)
    assert done.state in (S.MANUAL_RECOVERY_REQUIRED, S.ESCALATED)
    assert _held(flow) is not None  # the router waits for a person
    fault(flow, "inc-2")
    await tick(flow)
    assert flow.writes() == [RESTART]


@pytest.mark.usefixtures("unlocked")
async def test_a_second_fault_within_a_day_asks(disks: Any) -> None:
    flow, source = await _aflow()
    fault(flow)
    await tick(flow)
    [record] = repairs(flow)
    later(flow, 700)
    source.next = dict(GREEN_AFTER)
    await _judge_until_end(flow, record.action_id)
    later(flow, 30000)
    fault(flow, "inc-2")
    await tick(flow)
    assert flow.writes() == [RESTART]
    assert ha.LIMIT_ROUTER in flow.store.auto_log[-1]["reasons"]


@pytest.mark.usefixtures("unlocked")
async def test_a_restart_during_the_call_never_repeats_it(disks: Any) -> None:
    flow, _source = await _aflow()
    fault(flow)
    await tick(flow)
    assert flow.writes() == [RESTART]
    engine = await _restarted(flow)
    engine._ni_maintenance = lambda _rid: False
    engine.open_security_findings = lambda _rid: 0
    [record] = repairs(flow)
    assert record.flags.interrupted and he.is_automatic(record)
    await tick(flow)
    assert flow.writes() == [RESTART]


async def test_the_log_survives_a_restart(disks: Any) -> None:
    flow, _source = await _aflow(M.OBSERVE)
    fault(flow)
    await tick(flow)
    log = list(flow.store.auto_log)
    assert log
    await flow.engine.async_stop()
    assert (await _reloaded(flow)).auto_log == log


# --- the preflight on the path "auto" ----------------------------------------------------


def _config_check(**over: Any) -> Any:
    values = {"run_path": "auto", "service_config_unapplied": None, **over}
    pf = pf_facts(**{k: u("t") if v is None else v for k, v in values.items()})
    return hpf.run_preflight(pf, "service.restart", {"service": "dnsmasq"}).check(
        "config_captured"
    )


def test_an_unknown_config_state_blocks_unless_no_pool_is_saved() -> None:
    assert _config_check(dhcp_pools_active=0).blocks is False
    assert _config_check(dhcp_pools_active=1).blocks is True
    assert _config_check(dhcp_pools_active=None).blocks is True
    assert (
        _config_check(dhcp_pools_active=0, service_config_unapplied=True).blocks is True
    )
    assert _config_check(dhcp_pools_active=0, run_path="observe").blocks is True


@pytest.mark.usefixtures("unlocked")
async def test_no_approval_without_guard_outside_the_automatic(disks: Any) -> None:
    """The standing consent counts only on the path "auto" and only for the
    engine's own step from the preflight."""
    flow, _source = await _aflow()
    fault(flow)
    seen: list[Any] = []
    real = hpf.run_preflight

    def spy(facts: Any, *a: Any, approval: Any = None, **kw: Any) -> Any:
        if approval is not None:
            seen.append((facts, approval))
        return real(facts, *a, approval=approval, **kw)

    he.hpf.run_preflight = spy
    try:
        await tick(flow)
    finally:
        he.hpf.run_preflight = real
    [(facts, record)] = seen
    args = (record.action_type, dict(record.params))
    assert real(facts, *args, approval=record).clear
    manual = dataclasses.replace(facts, run_path=hpf.known("approval", "t"))
    check = real(manual, *args, approval=record).check("approval_valid")
    assert (check.blocks, check.reason) == (True, "approval_not_from_guard")
    forged = dataclasses.replace(
        record,
        approval=dataclasses.replace(record.approval, decided_by=hm.Actor.ADMIN),
    )
    check = real(facts, *args, approval=forged).check("approval_valid")
    assert check.reason == "approval_not_from_guard"


# --- the choice for the whole home ----------------------------------------------------------


async def test_the_choice_is_refused_while_locked(disks: Any) -> None:
    flow, _source = await _aflow(M.OBSERVE)
    before = flow.store.settings
    for mode in M:
        result = await flow.engine.async_set_automation(
            mode, ADMIN, token_type=SESSION, standing_consent=True
        )
        assert (result.ok, result.code) == (False, he.BLOCK_NOT_RELEASED)
    assert flow.store.settings == before


async def test_ask_opens_with_the_first_latch_automatic_does_not(
    disks: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", True)
    flow, _source = await _aflow(M.OBSERVE)
    engine = flow.engine
    result = await engine.async_set_automation(
        M.AUTO_HEAL, ADMIN, token_type=SESSION, standing_consent=True
    )
    assert result.code == he.AUTO_NOT_RELEASED
    assert (await engine.async_set_automation(M.APPROVAL, ADMIN, token_type=SESSION)).ok
    assert flow.store.settings.router(flow.rid).mode is M.APPROVAL


@pytest.mark.usefixtures("unlocked")
async def test_automatic_needs_admin_session_and_consent(disks: Any) -> None:
    flow, _source = await _aflow(M.OBSERVE)
    engine = flow.engine

    async def choose(actor: Any = ADMIN, token: str = SESSION, **kw: Any) -> str:
        return (
            await engine.async_set_automation(
                M.AUTO_HEAL, actor, token_type=token, **kw
            )
        ).code

    assert await choose(PLAIN, standing_consent=True) == "actor_not_admin"
    assert (
        await choose(token="long_lived_access_token", standing_consent=True)
        == he.TOKEN_TYPE_NOT_ALLOWED
    )
    assert await choose() == "consent_missing"
    assert flow.store.settings.router(flow.rid).mode is M.OBSERVE
    assert await choose(standing_consent=True) == "mode_auto_heal"
    assert flow.store.settings.router(flow.rid).mode is M.AUTO_HEAL


async def test_the_route(http: Http, monkeypatch: pytest.MonkeyPatch) -> None:
    """``http`` runs with the first latch open."""
    flow = http.flow
    for body, code in (
        ({"choice": "auto", "standing_consent": True}, 409),
        ({"choice": "now"}, 400),
        ({"choice": "auto", "standing_consent": False}, 400),
        ({}, 400),
    ):
        status, _answer = await http.post(AUTOMATION, body)
        assert status == code, body
    status, _answer = await http.post(AUTOMATION, {"choice": "watch"})
    assert status == 200
    assert flow.store.settings.router(flow.rid).mode is M.OBSERVE
    status, _answer = await http.post(
        AUTOMATION, {"choice": "ask"}, user=USER_ID, token="t-user"
    )
    assert status == 403
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", False)
    status, answer = await http.post(AUTOMATION, {"choice": "ask"})
    assert (status, answer["code"]) == (403, he.BLOCK_NOT_RELEASED)


async def test_a_reader_gets_the_choice_and_counts_only(disks: Any) -> None:
    flow, _source = await _aflow(M.OBSERVE)
    fault(flow)
    await tick(flow)
    body = hv.automation_body(flow.engine, admin=False, now=1.0)
    assert flow.rid not in str(body)
    assert not {"routers", "faults", "repairs", "dry_run"} & set(body)
    assert body["choice"] == "watch"
    assert body["counts"]["faults"] == 1
