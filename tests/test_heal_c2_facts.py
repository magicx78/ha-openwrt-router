"""Self-Healing, package C2-C: the facts source behind the decision interface.

``MemoryFactsProvider`` feeds the policy from what Home Assistant already
holds in memory: the preflight collector (package E), the link to the
Configuration Manager (package G, the stored comparison is NOT read here:
the change stays ``diff_not_read``) and the playbooks (package F). The
engine still stops at PROPOSED and nothing is executable; the ``plans``
route now names the real preflight reasons for the action that would run.

Covered here:

* known facts from a full memory (role, reachability, the service, the
  playbook) and unknown (None) facts when a source is missing (core off, no
  Security Center, an old poll, a collector that raises) - never harmless;
* ``plans`` (``plan_for`` and the route) carries a ``preflight`` block with
  the real blocking checks (``config_captured`` for a dnsmasq restart of
  Playbook A); ``executable`` stays False, ``no_write_path`` and
  ``mode_observe`` stay;
* ``config_captured`` stays strict: ``service_config_unapplied`` is unknown;
* zero router calls on the api object of the router entry (recorded);
* AK1: no record reaches PREFLIGHT, the mode stays Observe;
* two collections without a change give the same fingerprint;
* a failing source counts ``facts_failed`` and decides like
  ``UnknownFactsProvider``.

Router names are roles; no address, hostname or client name.
"""

from __future__ import annotations

import dataclasses
import json
import time
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import full_router_kit as kit
import pytest
from core_testkit import FakeDisks
from test_heal_engine_v1530 import (
    E1,
    E2,
    FakeNI,
    Registry,
    World,
    heal_hass,
    make_entries,
    patched,
)
from test_heal_preflight_v1530 import FakeRegistry
from test_heal_store_v1530 import R1, R2, Clock, disks
from test_heal_x_engine_v1530 import measured, quiet_security

from custom_components.openwrt_router import enterprise_core, heal_views
from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_playbooks as hb
from custom_components.openwrt_router import heal_preflight as hpf
from custom_components.openwrt_router import heal_verify as hv

__all__ = ["disks", "measured", "quiet_security"]  # fixtures used here

S = hm.ActionState
PLANNING = {S.DETECTED, S.ANALYZED, S.PROPOSED, S.CANCELLED}
DNSMASQ_INCIDENT: dict[str, Any] = {
    "type": "system_service_restart",
    "scope": "router",
    "scope_key": "gw:service:dnsmasq",
}


# --- stand-ins --------------------------------------------------------------------------


class RecordingApi:
    """The router entry's api object: every attribute read is recorded.

    Any method or attribute that could lead to a router call goes through
    ``__getattr__`` and lands in ``seen``; the real api below records its
    HTTP calls in the kit's call list."""

    def __init__(self, api: Any) -> None:
        object.__setattr__(self, "_real", api)
        object.__setattr__(self, "seen", [])

    def __getattr__(self, name: str) -> Any:
        self.seen.append(name)
        return getattr(self._real, name)

    def __setattr__(self, name: str, value: Any) -> None:
        self.seen.append(f"set:{name}")
        setattr(self._real, name, value)


# Memory-only reads of the collector on the api (heal_preflight._rights_facts:
# the configured user name and the ACL cache; api.py says: no network call).
MEMORY_READS = {"config_ssh_user_is_root", "_acl_blocked"}


def fake_core() -> Any:
    """The core as far as the collector and the config link read it."""
    return SimpleNamespace(
        loaded=True,
        closed=False,
        registry=FakeRegistry({E1: R1, E2: R2}),
        versions=SimpleNamespace(loaded=True, records=lambda rid: ()),
        manager=SimpleNamespace(locked=lambda rid: False),
    )


class Diagnosed(he.MemoryFactsProvider):
    """A later package's evidence (network diagnostics): the local resolver
    fails while the upstream one answers, and the incident is more than a
    link by time. C2-C itself leaves both unknown (no restart proposed)."""

    def evidence(self, *args: Any, **kwargs: Any) -> hb.Evidence:
        ev = super().evidence(*args, **kwargs)
        return dataclasses.replace(ev, dns=hb.DnsFact(local_ok=False, upstream_ok=True))

    def incident_input(self, *args: Any, **kwargs: Any) -> hb.IncidentInput:
        inc = super().incident_input(*args, **kwargs)
        return dataclasses.replace(inc, temporal_only=False)


class Env:
    """A world with a polled router, the core and a recording api."""

    def __init__(self, world: World, calls: list[Any], api: RecordingApi) -> None:
        self.world = world
        self.calls = calls
        self.api = api
        self.coordinator: Any = None

    @property
    def engine(self) -> he.HealEngine:
        assert self.world.engine is not None
        return self.world.engine

    def dnsmasq_down(self) -> None:
        """The last poll shows dnsmasq enabled and not running."""
        services = [
            dict(s, running=False) if s.get("name") == "dnsmasq" else dict(s)
            for s in self.coordinator.data.services
        ]
        self.coordinator.data.services = services

    def open_dns(self, iid: str = "inc-1") -> hm.RemediationAction:
        self.world.open(iid, router=E1, **DNSMASQ_INCIDENT)
        return self.world.of(iid)


@pytest.fixture
def core() -> Iterator[list[Any]]:
    """The running core the collector sees: ``core[0]`` (None: not running)."""
    holder: list[Any] = [fake_core()]
    with patch.object(enterprise_core, "async_get_core", lambda hass: holder[0]):
        yield holder


@pytest.fixture
async def env(disks: FakeDisks, core: list[Any]) -> Any:
    hass = heal_hass(make_entries(E1, E2))
    world = World(hass, Clock(time.time()), FakeNI(), Registry({E1: R1, E2: R2}))
    calls: list[Any] = []
    real = kit.make_api(calls)
    coordinator = kit.make_coordinator(hass, real)
    await kit.full_polls(coordinator)
    world.clock.now = time.time() + 1  # the polls just ran: fresh data
    coordinator.async_request_refresh = AsyncMock()
    coordinator.async_refresh = AsyncMock()
    api = RecordingApi(real)
    for entry in hass.entries:
        entry.runtime_data = SimpleNamespace(coordinator=coordinator, api=api)
    e = Env(world, calls, api)
    e.coordinator = coordinator
    with patched(world.ni, world.registry, world.ticks):
        yield e
        if world.engine is not None and not world.engine.closed:
            await world.engine.async_stop()


async def start(env: Env, provider: Any = None) -> he.HealEngine:
    engine = await env.world.start()
    provider = provider or he.MemoryFactsProvider(env.world.hass)
    engine.decider = he.PolicyDecider(provider)
    return engine


def provider_of(engine: he.HealEngine) -> he.MemoryFactsProvider:
    provider = getattr(engine.decider, "provider", None)
    assert isinstance(provider, he.MemoryFactsProvider)
    return provider


# ---------------------------------------------------------------------------
# The provider: known facts from memory, unknown without a source
# ---------------------------------------------------------------------------


def test_the_memory_provider_is_a_facts_provider() -> None:
    assert isinstance(he.MemoryFactsProvider(MagicMock()), he.HealFactsProvider)


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_a_full_memory_gives_known_facts(env: Env) -> None:
    engine = await start(env)
    env.dnsmasq_down()
    record = env.open_dns()
    facts = provider_of(engine).facts(engine.context_for(record))
    ctx = facts.context
    assert ctx is not None
    assert ctx.role == "gateway"
    assert ctx.reachable is True
    assert ctx.service_enabled is True  # dnsmasq, read by Playbook A
    assert ctx.clients_on_router is not None
    assert facts.playbook_id == "dns_recovery" and facts.playbook_version == 1
    assert facts.incident is not None
    # without network diagnostics the location of the fault is unknown: no
    # proposal, recommendation only (never a guess)
    assert facts.incident.cause_outside_router is None
    assert facts.candidate_action is None
    # the stored comparison is not read in C2-C: no change is "known"
    assert facts.config_change_24h is None
    snap = provider_of(engine).last_for(record.action_id)
    assert snap is not None
    assert snap.preflight_facts.backups.value == ()
    assert snap.preflight_facts.service_config_unapplied.value is None
    assert (
        snap.preflight_facts.service_config_unapplied.reason
        == "running_config_not_tracked"
    )


@pytest.mark.usefixtures("measured")
async def test_missing_sources_stay_unknown(env: Env, core: list[Any]) -> None:
    engine = await start(env)
    record = env.open_dns()
    provider = provider_of(engine)
    # core off: no registry, no entry, no poll data
    core[0] = None
    facts = provider.facts(engine.context_for(record))
    ctx = facts.context
    assert ctx is not None
    assert ctx.role is None and ctx.identity_confirmed is None
    assert ctx.reachable is None and ctx.clients_on_router is None
    assert ctx.service_enabled is None
    # no Security Center running: the engine's fact is unknown, never 0
    assert engine.context_for(record).open_security_findings is None
    assert ctx.open_security_findings is None
    assert facts.candidate_action is None
    # an old poll: nothing of it is used
    core[0] = fake_core()
    env.world.clock.now += 3600
    facts = provider.facts(engine.context_for(record))
    assert facts.context is not None
    assert facts.context.reachable is None
    assert facts.context.service_enabled is None
    assert facts.context.role == "gateway"  # the registry is memory too
    snap = provider.last_for(record.action_id)
    assert snap is not None and snap.preflight_facts.services.value is None


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_a_raising_collector_counts_and_decides_like_unknown(env: Env) -> None:
    engine = await start(env)
    record = env.open_dns()
    decider = engine.decider
    assert isinstance(decider, he.PolicyDecider)
    context = engine.context_for(record)
    with patch.object(
        hpf, "collect_preflight_facts", MagicMock(side_effect=RuntimeError("gone"))
    ):
        before = decider.counters["facts_failed"]
        proposal = decider.propose(context)
        assert decider.counters["facts_failed"] == before + 1
        plan = engine.plan_for(record)
    expected = he.PolicyDecider(he.UnknownFactsProvider()).propose(context)
    assert proposal.decision == expected.decision
    assert proposal.risk == expected.risk
    assert proposal.executable is False
    body = plan.to_dict()
    assert body["executable"] is False
    pre = body["preflight"]
    assert pre["verdict"] == "unknown" and pre["reason"] == "facts_failed"
    assert pre["checks"] == [] and pre["fingerprint"] is None


async def test_a_plan_without_the_memory_source_says_unknown(env: Env) -> None:
    engine = await env.world.start(decider=he.PolicyDecider())
    record = env.open_dns()
    pre = engine.plan_for(record).to_dict()["preflight"]
    assert pre["verdict"] == "unknown" and pre["reason"] == "no_facts_source"


# ---------------------------------------------------------------------------
# plans: the real reasons
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_plans_name_the_real_preflight_reasons(env: Env) -> None:
    engine = await start(env, Diagnosed(env.world.hass))
    env.dnsmasq_down()
    record = env.open_dns()
    assert record.state is S.PROPOSED
    body = engine.plan_for(record).to_dict()
    assert body["executable"] is False
    assert "mode_observe" in body["blockers"]  # C2-D2: the write path is open
    assert "no_write_path" not in body["blockers"]
    pre = body["preflight"]
    assert pre["source"] == "playbook"
    assert pre["playbook_id"] == "dns_recovery"
    assert pre["action_type"] == "service.restart"
    assert pre["params"] == {"service": "dnsmasq"}
    assert pre["verdict"] == "blocked"
    assert "config_captured" in pre["blocking"]
    captured = next(c for c in pre["checks"] if c["check"] == "config_captured")
    assert captured["status"] == "unknown" and captured["blocks"] is True
    assert captured["reason"] == "running_config_not_tracked"
    assert captured["detail"] == ["running_config_not_tracked"]
    assert [c["check"] for c in pre["checks"]] == list(hpf.PREFLIGHT_CHECK_IDS)
    assert len(pre["fingerprint"]) == 64
    # the candidate is the playbook's, decided but never the record's
    candidate = body["explanation"]["candidate"]
    assert candidate["action_type"] == "service.restart"
    assert candidate["playbook_id"] == "dns_recovery"
    assert body["decision"]["outcome"] == "recommended"
    assert body["proposed_action_type"] == "observe.evaluate"
    json.dumps(body)


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_without_a_candidate_the_records_own_action_is_checked(
    env: Env,
) -> None:
    engine = await start(env)
    record = env.open_dns()
    pre = engine.plan_for(record).to_dict()["preflight"]
    assert pre["source"] == "record"
    assert pre["action_type"] == "observe.evaluate"
    assert pre["playbook_id"] == "dns_recovery"
    assert pre["reason"] is None and len(pre["fingerprint"]) == 64
    # a read-only evaluation without a router call: only the catalog check
    # applies, and it passes; every other check is not applicable
    assert pre["verdict"] == "clear" and pre["blocking"] == []
    status = {c["check"]: (c["status"], c["reason"]) for c in pre["checks"]}
    assert status.pop("action_supported") == (
        "pass",
        "catalog_ready_capabilities_present",
    )
    assert {st for st, _reason in status.values()} == {"not_applicable"}
    assert status["config_captured"] == ("not_applicable", "action_changes_no_config")
    assert status["approval_valid"] == ("not_applicable", "no_approval_needed")


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_config_captured_stays_strict_for_a_service_restart(
    env: Env,
) -> None:
    engine = await start(env, Diagnosed(env.world.hass))
    env.dnsmasq_down()
    record = env.open_dns()
    snap = provider_of(engine).facts(engine.context_for(record))
    assert snap.candidate_action == "service.restart"
    assert snap.context is not None
    assert snap.context.service_config_unapplied is None
    last = provider_of(engine).last_for(record.action_id)
    assert last is not None and last.preflight is not None
    check = last.preflight.check("config_captured")
    assert check.blocks is True and check.status is hpf.CheckStatus.UNKNOWN
    # the candidate is not acting on an unknown fact
    candidate = engine.plan_for(record).to_dict()["explanation"]["candidate"]
    assert candidate["outcome"] != "recommended"
    assert candidate["gate"]["executable_now"] is False


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_the_plans_route_shows_the_preflight_and_no_address(
    env: Env,
) -> None:
    engine = await start(env, Diagnosed(env.world.hass))
    env.dnsmasq_down()
    record = env.open_dns()
    view = heal_views.SelfHealingPlansView()
    request = MagicMock()
    request.app = {"hass": env.world.hass}
    request.query = {}
    request.content_length = None
    request.body_exists = False
    request.can_read_body = False
    with (
        patch.object(heal_views, "_admin", lambda req: env.world.hass),
        patch.object(heal_views, "_engine", lambda hass: engine),
        patch.object(heal_views, "read_body", AsyncMock(return_value={})),
    ):
        response = await view.get(request)
    assert response.status == 200
    text = response.body.decode()
    [plan] = json.loads(text)["plans"]
    assert plan["action_id"] == record.action_id
    assert plan["executable"] is False
    assert "mode_observe" in plan["blockers"]  # C2-D2: the write path is open
    assert "config_captured" in plan["preflight"]["blocking"]
    for needle in ("192.0.2.1", kit.CLIENT_MAC, "pw", '"e1"', '"e2"'):
        assert needle not in text, needle


# ---------------------------------------------------------------------------
# Production wiring, zero router calls, AK1
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_the_running_engine_uses_the_memory_source_with_zero_router_calls(
    env: Env,
) -> None:
    hass = env.world.hass
    recorded = list(env.calls)
    assert recorded
    env.dnsmasq_down()
    for entry in hass.entries:
        await he.async_setup_self_healing(hass, entry)
    engine = he.async_get_self_healing(hass)
    assert engine is not None
    env.world.engine = engine
    provider_of(engine)  # the production decider has the memory source
    record = env.open_dns()
    env.world.open("inc-2", router=E2, cause="dns_upstream", cause_status="confirmed")
    for _ in range(3):
        env.world.tick()
    for rec in env.world.records():
        engine.plan_for(rec).to_dict()
    assert record.state is S.PROPOSED
    # not one router call; on the api object only the two memory reads
    assert env.calls == recorded
    assert set(env.api.seen) <= MEMORY_READS
    env.coordinator.async_request_refresh.assert_not_awaited()
    env.coordinator.async_refresh.assert_not_awaited()
    # AK1: Observe, nothing past PROPOSED, nothing executable
    for rid in (R1, R2):
        assert engine.effective_mode(rid) is hm.HealMode.OBSERVE
    for rec in env.world.records():
        assert rec.state in PLANNING
        assert engine.plan_for(rec).executable is False
    assert engine.decider.counters["facts_failed"] == 0  # type: ignore[attr-defined]
    hass.services.async_call.assert_not_called()
    await he.async_release_self_healing(hass, E1)
    await he.async_release_self_healing(hass, E2)


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_no_record_reaches_preflight_even_with_a_candidate(env: Env) -> None:
    engine = await start(env, Diagnosed(env.world.hass))
    env.dnsmasq_down()
    env.open_dns()
    for _ in range(4):
        env.world.tick()
    for rec in env.world.records():
        assert rec.state in PLANNING
        assert rec.action_type == "observe.evaluate"
        assert engine.plan_for(rec).executable is False
    assert engine.effective_mode(R1) is hm.HealMode.OBSERVE
    assert set(env.api.seen) <= MEMORY_READS


# ---------------------------------------------------------------------------
# Same memory, same fingerprint
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_two_collections_without_a_change_have_one_fingerprint(
    env: Env,
) -> None:
    engine = await start(env, Diagnosed(env.world.hass))
    env.dnsmasq_down()
    record = env.open_dns()
    provider = provider_of(engine)
    provider.facts(engine.context_for(record))
    first = provider.last_for(record.action_id)
    env.world.clock.now += 5  # only the poll's age moves (volatile)
    provider.facts(engine.context_for(record))
    second = provider.last_for(record.action_id)
    assert first is not None and second is not None
    assert first.preflight is not None and second.preflight is not None
    assert first.preflight.fingerprint == second.preflight.fingerprint
    assert hpf.state_fingerprint(first.preflight_facts) == hpf.state_fingerprint(
        second.preflight_facts
    )
    # a relevant change (dnsmasq back up) is another state
    env.coordinator.data.services = [
        dict(s, running=True) for s in env.coordinator.data.services
    ]
    provider.facts(engine.context_for(record))
    third = provider.last_for(record.action_id)
    assert third is not None and third.preflight is not None
    assert third.preflight.fingerprint != first.preflight.fingerprint


# ---------------------------------------------------------------------------
# The wiring only reads (master's condition for the changed L1 guards)
# ---------------------------------------------------------------------------

# Names whose use in the facts source would mean a router call, a store
# write or a step towards the write path.
_WRITE_NAMES = frozenset(
    {
        "apply",
        "async_apply",
        "async_apply_durable",
        "async_save",
        "async_delay_save",
        "set_settings",
        "async_config_link_for",
        "async_read_stored_diff",
        "async_compare",
        "async_create_backup",
        "control_service",
        "restart_service_typed",
        "async_call",
        "async_request_refresh",
        "async_refresh",
        "authorize",
        "consume",
        "emit",
        "async_fire",
    }
)
_FACTS_SOURCE = (
    "FactsSnapshot",
    "_incident_start",
    "_service_of",
    "MemoryFactsProvider",
    "_preflight_block",
    "_wan_up",  # C2-I
    "_diag_chain",  # C2-I
)


def test_the_facts_source_only_reads_static() -> None:
    """No await, no async function and no write, router or guard name in
    the code of the facts source (C2-C wires reading only)."""
    import ast
    import inspect

    tree = ast.parse(inspect.getsource(he))
    nodes = [
        n
        for n in tree.body
        if isinstance(n, ast.ClassDef | ast.FunctionDef) and n.name in _FACTS_SOURCE
    ]
    assert {n.name for n in nodes} == set(_FACTS_SOURCE)
    for node in nodes:
        for sub in ast.walk(node):
            assert not isinstance(sub, ast.Await | ast.AsyncFunctionDef), node.name
            name = (
                sub.attr
                if isinstance(sub, ast.Attribute)
                else sub.id
                if isinstance(sub, ast.Name)
                else None
            )
            assert name not in _WRITE_NAMES, (node.name, name)


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_collecting_facts_changes_nothing_in_the_store(env: Env) -> None:
    """Collecting and planning leave the store's write sequence and every
    record exactly as they were, and call no router."""
    engine = await start(env)
    env.dnsmasq_down()
    record = env.open_dns()
    env.world.tick()
    store = engine.store
    before_seq = (store._seq, store._pending)
    before = [r.to_dict() for r in env.world.records()]
    calls = list(env.calls)
    provider = provider_of(engine)
    for rec in env.world.records():
        provider.facts(engine.context_for(rec))
        engine.plan_for(rec).to_dict()
    assert (store._seq, store._pending) == before_seq
    assert [r.to_dict() for r in env.world.records()] == before
    assert env.calls == calls
    assert record.state is S.PROPOSED


# ---------------------------------------------------------------------------
# Review of C2-C: kept facts, a bad incident start, the version index
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_a_failing_gate_drops_the_kept_facts(env: Env) -> None:
    """P3-1: facts collected, but the gate raises: the engine falls back, and
    the plan shows no preflight of facts the decision did not use."""
    engine = await start(env, Diagnosed(env.world.hass))
    env.dnsmasq_down()
    record = env.open_dns()
    with patch.object(he.hp, "gate", MagicMock(side_effect=RuntimeError("x"))):
        before = engine.counters["decider_failed"]
        body = engine.plan_for(record).to_dict()
        assert engine.counters["decider_failed"] == before + 1
    assert provider_of(engine).last_for(record.action_id) is None
    pre = body["preflight"]
    assert pre["verdict"] == "unknown" and pre["reason"] == "facts_failed"
    assert pre["checks"] == [] and body["executable"] is False
    # the next decision that succeeds shows its preflight again
    assert engine.plan_for(record).to_dict()["preflight"]["verdict"] == "blocked"


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_an_error_after_the_gate_drops_the_kept_facts(env: Env) -> None:
    """Review follow-up of P3-1: an error while building the proposal after
    the gate (here the planned changes) drops the kept facts too."""
    engine = await start(env, Diagnosed(env.world.hass))
    env.dnsmasq_down()
    record = env.open_dns()
    with patch.object(he, "_explanation", MagicMock(side_effect=RuntimeError("x"))):
        before = engine.counters["decider_failed"]
        body = engine.plan_for(record).to_dict()
        assert engine.counters["decider_failed"] == before + 1
    assert provider_of(engine).last_for(record.action_id) is None
    pre = body["preflight"]
    assert pre["verdict"] == "unknown" and pre["reason"] == "facts_failed"
    assert body["executable"] is False


class Invalid(he.MemoryFactsProvider):
    """Collects (and keeps), then hands back something that is no HealFacts."""

    def facts(self, context: he.DecisionContext) -> Any:
        super().facts(context)
        return object()


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_invalid_facts_drop_the_kept_facts(env: Env) -> None:
    engine = await start(env, Invalid(env.world.hass))
    record = env.open_dns()
    decider = engine.decider
    assert isinstance(decider, he.PolicyDecider)
    before = decider.counters["facts_invalid"]
    pre = engine.plan_for(record).to_dict()["preflight"]
    assert decider.counters["facts_invalid"] == before + 1
    assert pre["verdict"] == "unknown" and pre["reason"] == "facts_failed"


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_an_invalid_first_seen_is_facts_failed_and_unknown(env: Env) -> None:
    """A start beyond the model's time range: the config link refuses it, the
    source fails, the decision knows nothing (never a guess)."""
    engine = await start(env)
    record = env.open_dns()
    bad = dataclasses.replace(
        record,
        params={"incident": record.incident_id, "first_seen": hm.TIME_MAX * 10},
    )
    decider = engine.decider
    assert isinstance(decider, he.PolicyDecider)
    before = decider.counters["facts_failed"]
    plan = engine.plan_for(bad)
    assert decider.counters["facts_failed"] == before + 1
    context = engine.context_for(bad)
    expected = he.PolicyDecider(he.UnknownFactsProvider()).propose(context)
    assert plan.proposal.decision == expected.decision
    assert plan.proposal.risk == expected.risk
    body = plan.to_dict()
    assert body["executable"] is False
    pre = body["preflight"]
    assert pre["verdict"] == "unknown" and pre["reason"] == "facts_failed"


VERSIONS = 1000


def version(n: int, *, validation: str = "valid") -> Any:
    """One version as the core's index holds it (newest last)."""
    from datetime import UTC, datetime

    created = time.time() - 30 * 86400 + n * 60
    return SimpleNamespace(
        backup_id=f"bkp_{n:032x}",
        router_id=R1,
        created_at=datetime.fromtimestamp(created, UTC),
        last_seen_at=None,
        status=SimpleNamespace(value="ok"),
        validation=SimpleNamespace(status=SimpleNamespace(value=validation)),
        sha256="a" * 64,
        uci_hash=f"{n:064x}",
        backup_type=SimpleNamespace(value="full_archive"),
    )


class Versions:
    """The core's version store as the facts source reads it."""

    def __init__(self, count: int) -> None:
        self.loaded = True
        self.rows = [version(n) for n in range(count)]
        self.reads = 0

    def records(self, router_id: str) -> tuple[Any, ...]:
        self.reads += 1
        return tuple(r for r in self.rows if r.router_id == router_id)


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_the_version_index_is_normalised_once_per_change(
    env: Env, core: list[Any]
) -> None:
    """P2-1 (rule 10): 1000 versions, many plans; the index is normalised
    once and again only after it changed (also when neither the count nor
    the newest version moves: a validation result of an old version)."""
    from custom_components.openwrt_router import heal_config_link as hcl

    versions = Versions(VERSIONS)
    core[0].versions = versions
    engine = await start(env)
    provider = provider_of(engine)
    spy = MagicMock(side_effect=hcl.knowledge_from_versions)
    with patch.object(hcl, "knowledge_from_versions", spy):
        record = env.open_dns()
        for _ in range(5):
            engine.plan_for(record).to_dict()
        assert spy.call_count == 1
        # the records are looked at on every decision (a memory tuple, checked
        # by identity; the preflight collector reads them for the backups too)
        assert versions.reads == 2 * 6
        kept = provider._index[R1].knowledge
        assert kept.rows is not None and len(kept.rows) == VERSIONS
        # a validation result of an old version: count and newest unchanged
        versions.rows[10] = version(10, validation="failed")
        engine.plan_for(record)
        assert spy.call_count == 2
        row = next(
            r
            for r in provider._index[R1].knowledge.rows
            if r.backup_id == f"bkp_{10:032x}"
        )
        assert row.validation == "failed"
        engine.plan_for(record)
        assert spy.call_count == 2
        # a new version
        versions.rows.append(version(VERSIONS))
        engine.plan_for(record)
        assert spy.call_count == 3
        snap = provider.last_for(record.action_id)
        assert snap is not None
        assert snap.preflight_facts.backups.value[0][0] == f"bkp_{VERSIONS:032x}"
        # another store (the core restarted): read again
        core[0].versions = Versions(3)
        engine.plan_for(record)
        assert spy.call_count == 4
        assert len(provider._index[R1].knowledge.rows) == 3


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_the_kept_index_is_unknown_when_the_store_is_not_readable(
    env: Env, core: list[Any]
) -> None:
    versions = Versions(3)
    core[0].versions = versions
    engine = await start(env)
    provider = provider_of(engine)
    record = env.open_dns()
    assert R1 in provider._index
    versions.loaded = False
    engine.plan_for(record)
    snap = provider.last_for(record.action_id)
    assert snap is not None
    assert snap.preflight_facts.backups.value is None
    assert snap.preflight_facts.backups.reason == "versions_not_loaded"
    assert R1 not in provider._index  # nothing kept, never stale as known
    versions.loaded = True
    versions.records = MagicMock(side_effect=RuntimeError("damaged"))  # type: ignore[method-assign]
    engine.plan_for(record)
    snap = provider.last_for(record.action_id)
    assert snap is not None and snap.preflight_facts.backups.reason == "source_error"
    assert R1 not in provider._index
    core[0] = None
    engine.plan_for(record)
    snap = provider.last_for(record.action_id)
    assert (
        snap is not None and snap.preflight_facts.backups.reason == "core_not_running"
    )


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_the_kept_index_holds_only_the_engines_routers(
    env: Env, core: list[Any]
) -> None:
    versions = Versions(3)
    core[0].versions = versions
    engine = await start(env)
    provider = provider_of(engine)
    gone = "rtr_" + "9" * 32
    provider._index[gone] = provider._index.get(R1)  # type: ignore[assignment]
    record = env.open_dns()
    assert set(provider._index) <= set(engine.router_ids())
    assert gone not in provider._index
    versions.rows.append(version(3))
    engine.plan_for(record)
    assert set(provider._index) == {R1}


# ---------------------------------------------------------------------------
# C2-D2: the production execution source on real playbook data
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("quiet_security", "measured")
async def test_the_memory_execution_source_reads_the_playbook_without_a_router_call(
    env: Env,
) -> None:
    """``MemoryExecutionSource`` (the source the running engine uses):
    candidate from the real dnsmasq playbook, preflight facts and the
    verification snapshot, all from memory, with no router call and nothing
    on the api but its memory reads."""
    engine = await start(env, Diagnosed(env.world.hass))
    env.dnsmasq_down()
    record = env.open_dns()
    assert record.state is S.PROPOSED
    recorded = list(env.calls)
    source = he.MemoryExecutionSource()
    candidate = source.candidate(engine, record)
    assert candidate is not None
    assert candidate.action.action_type == "service.restart"
    assert dict(candidate.action.params) == {"service": "dnsmasq"}
    assert candidate.proposal.playbook_id
    facts = source.preflight_facts(engine, record)
    assert isinstance(facts, hpf.PreflightFacts)
    snap = source.verify_snapshot(
        engine, record, safe_now=engine.store.now(), wall_now=engine.clock()
    )
    assert type(snap) is hv.VerifySnapshot
    assert snap.router_id == record.router_id
    assert snap.incident_id == record.incident_id
    assert snap.services.value is not None  # the poll's services are known
    # memory only: no router call, only the memory reads on the api
    assert env.calls == recorded
    assert set(env.api.seen) <= MEMORY_READS
    # the record itself is untouched (still a planning observe record)
    assert record.state in PLANNING


class Drifted(Diagnosed):
    """The saved DNS configuration has an unreviewed change."""

    def evidence(self, *args: Any, **kwargs: Any) -> hb.Evidence:
        return dataclasses.replace(
            super().evidence(*args, **kwargs),
            config=hb.ConfigFact(diff_proven=True, changed_areas=("dns",)),
        )


@pytest.mark.usefixtures("quiet_security", "measured")
@pytest.mark.parametrize(
    ("provider_type", "expected"), [(Diagnosed, None), (Drifted, True)]
)
async def test_a_saved_unreviewed_change_reaches_the_facts_as_not_applied(
    env: Env, provider_type: type[he.MemoryFactsProvider], expected: bool | None
) -> None:
    """collect(): the drift reason of the finding sets the policy fact True."""
    provider = provider_type(env.world.hass)
    await start(env, provider)
    env.dnsmasq_down()
    record = env.open_dns()
    snap = provider.last_for(record.action_id)
    assert snap is not None and snap.facts.context is not None
    assert snap.facts.context.service_config_unapplied is expected
