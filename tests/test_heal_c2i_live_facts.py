"""Self-Healing, package C2-I: the facts of Playbook A in live operation.

Before C2-I the production facts source never filled the DNS, chain and WAN
evidence and left ``temporal_only`` unknown, so a dnsmasq restart was never
proposed outside tests that set those facts by hand. Here every fact comes
from where it comes from in Home Assistant:

* the router: the real api and coordinator over the router model of
  ``full_router_kit`` (procd ``service list`` with dnsmasq ``running``
  false, as after procd gave up a crash loop);
* Network Intelligence: the real engine ingests those polls
  (``detect_services``) and announces the incident on the bus;
* network diagnostics: the real module evaluates the router's chain from the
  same poll and one Home Assistant round measures the internet;
* Self-Healing: the production decider
  (``PolicyDecider(MemoryFactsProvider(hass))``).

Covered (plan ``docs/plans/2026-12-06-self-healing-c2-schreibweg.md``,
C2-I, I1-I4): the proposal ``service.restart dnsmasq`` from those sources
alone; no proposal without the measurement, with the internet failed, with
the WAN down, with only IPv6 measured or with a dnsmasq switched off on
purpose; zero router calls by the facts; the chain helper of the diagnostics
module; the candidate decided again before a call (review P2-2).

Limits of this path (review P3-4): the Home Assistant round is applied
directly (``_apply_ha_round``) with an unregistered target id, so the rule
"only confirmed targets run periodically" is not exercised here (it is in
``test_diag_runtime``); the poll observer that feeds the diagnostics module
(``add_poll_observer``) is rebuilt by hand in the ``ingest`` hook; the
capability registry and the Security Center are the stubs of the engine
tests (``core``, ``quiet_security``).

Router names are roles; addresses are documentation values.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import full_router_kit as kit
import pytest
from core_testkit import FakeDisks
from test_diag_runtime import disk, ni_disks
from test_heal_c2_facts import RecordingApi, core
from test_heal_engine_v1530 import (
    E1,
    E2,
    Registry,
    World,
    heal_hass,
    make_entries,
    patched,
)
from test_heal_store_v1530 import R1, R2, Clock, disks
from test_heal_x_engine_v1530 import quiet_security

from custom_components.openwrt_router import diag_runtime, net_engine
from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_policy as hp
from custom_components.openwrt_router import heal_preflight as hpf
from custom_components.openwrt_router.const import DATA_NET_DIAGNOSTICS
from custom_components.openwrt_router.diag_model import (
    AddressFamily,
    MeasurementPoint,
    ProbeKind,
    ProbeOutcome,
    ProbeResult,
    Stage,
)

__all__ = ["core", "disk", "disks", "ni_disks", "quiet_security"]

S = hm.ActionState
STOPPED = {"dnsmasq": {"instances": {"cfg01411c": {"running": False}}}}
DISABLED = {"dnsmasq": {"start": 19, "enabled": False}}


class Live:
    """Router model, coordinator, NI, diagnostics and the engine."""

    def __init__(self, world: World, coordinator: Any, calls: list[Any]) -> None:
        self.world = world
        self.coordinator = coordinator
        self.calls = calls
        self.ni: net_engine.NetIntelligence = world.ni
        self.diag: diag_runtime.NetDiagnostics | None = None
        self.now = time.time()

    @property
    def engine(self) -> he.HealEngine:
        assert self.world.engine is not None
        return self.world.engine

    async def polls(
        self, adjust: Callable[[Any], None] | None = None, **overrides: Any
    ) -> None:
        """Two polls of the router model, each ingested by NI and the
        diagnostics module like the coordinator listeners do. ``adjust``
        changes a poll's data first (a WAN that is down, an AP)."""
        service_list = dict(kit.SERVICE_LIST, **overrides.get("services", {}))
        rc_list = dict(kit.RC_LIST, **overrides.get("rc", {}))

        def ingest(data: Any, _n: int) -> None:
            self.now += 60.0
            # one time for all: the poll's stamp, NI, diagnostics, engine
            data.last_seen = datetime.fromtimestamp(self.now, UTC)
            if adjust is not None:
                adjust(data)
            self.coordinator.data = data
            self.ni.ingest(E1, data, self.now, interval=60.0)
            if self.diag is not None:
                self.diag.on_poll(
                    SimpleNamespace(router=E1, now=self.now, interval=60.0)
                )

        with (
            patch.dict(kit.SERVICE_LIST, service_list, clear=True),
            patch.dict(kit.RC_LIST, rc_list, clear=True),
        ):
            await kit.full_polls(self.coordinator, on_poll=ingest)
        self.world.clock.now = self.now + 1

    async def diagnostics(self) -> diag_runtime.NetDiagnostics:
        """The real module, switched on, with the router's id."""
        hass = self.world.hass
        diag = diag_runtime.NetDiagnostics(hass)
        diag.router_id_of = {E1: R1, E2: R2}.get
        diag.clock = lambda: self.now
        diag.store.clock = diag.clock
        hass.data[DATA_NET_DIAGNOSTICS] = diag
        await diag.async_load()
        diag.add_entry(E1, self.coordinator)
        diag.store.settings = diag_runtime.merge_settings(
            diag.settings, {"enabled": True}
        )
        diag._rebuild_registry()
        await diag.async_activate()
        self.diag = diag
        return diag

    def internet(
        self,
        outcome: ProbeOutcome = ProbeOutcome.OK,
        *,
        stage: Stage = Stage.INTERNET,
        family: AddressFamily = AddressFamily.IPV4,
    ) -> None:
        """One Home Assistant round to a confirmed target (internet stage,
        IPv4 by default, as ``api._diag_family`` always sets one)."""
        assert self.diag is not None
        probe = ProbeResult(
            point=MeasurementPoint.ha(),
            target_id="t1",
            kind=ProbeKind.TCP,
            stage=stage,
            family=family,
            outcome=outcome,
            timestamp=self.now,
            rtt_ms=12.0 if outcome is ProbeOutcome.OK else None,
        )
        self.diag._apply_ha_round([probe], "c2i")

    def dns_records(self) -> list[hm.RemediationAction]:
        return [
            r
            for r in self.engine.store.actions.values()
            if r.router_id == R1 and r.incident_type == "system_service_restart"
        ]

    def candidate(self) -> Any:
        records = self.dns_records()
        assert records, "NI announced no dnsmasq incident"
        return he.MemoryExecutionSource().candidate(self.engine, records[-1])


@pytest.fixture
async def live(
    disks: FakeDisks, core: list[Any], disk: Any, ni_disks: Any
) -> Iterator[Live]:
    hass = heal_hass(make_entries(E1, E2))
    ni = net_engine.NetIntelligence(hass)
    await ni.async_load()
    ni.register(E1)
    world = World(hass, Clock(time.time()), ni, Registry({E1: R1, E2: R2}))
    # NI announces on the bus the engine listens to
    hass.bus.async_fire = lambda t, d=None, **kw: world.bus.fire(t, d)
    calls: list[Any] = []
    real = kit.make_api(calls)
    coordinator = kit.make_coordinator(hass, real)
    coordinator.async_request_refresh = AsyncMock()
    coordinator.async_refresh = AsyncMock()
    api = RecordingApi(real)
    for entry in hass.entries:
        entry.runtime_data = SimpleNamespace(coordinator=coordinator, api=api)
    env = Live(world, coordinator, calls)
    with patched(ni, world.registry, world.ticks):
        await world.start(decider=he.PolicyDecider(he.MemoryFactsProvider(hass)))
        yield env
        if world.engine is not None and not world.engine.closed:
            await world.engine.async_stop()
        if env.diag is not None:
            await env.diag.async_close()


# ---------------------------------------------------------------------------
# I1: from the polls to the proposal
# ---------------------------------------------------------------------------


async def dnsmasq_fails(live: Live, **kw: Any) -> None:
    """dnsmasq runs, then procd gives up (running false) and it stays so
    past NI's settle time; ``kw`` goes to every poll (api.py keeps the
    ``rc list`` answer for a while, so ``rc`` must hold from the start)."""
    await live.polls(**kw)
    await live.polls(services=STOPPED, **kw)
    await live.polls(services=STOPPED, **kw)


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_polls_lead_to_the_playbook_candidate(live: Live) -> None:
    """I1: router model -> coordinator -> NI and diagnostics -> the
    production decider; no fact is set by hand, no router call is made.

    What C2-I reaches: Playbook A proposes ``service.restart dnsmasq`` and
    the evidence gates of the policy it fills now pass (root, cause on the
    router, more than time, fresh, direct target fact). What it does NOT
    reach (pinned here on purpose, see ``docs/self-healing.md`` 18.9): the
    policy still decides ``insufficient_evidence``, because Network
    Intelligence names no cause for a service incident (hypothesis, no
    source family, score below 60) and two context facts of
    ``service.restart`` are unknown in operation. Such a candidate record
    is cancelled; nothing can be approved yet."""
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    [record] = live.dns_records()
    assert record.state is S.PROPOSED  # Observe: nothing runs
    before = list(live.calls)
    candidate = live.candidate()
    assert candidate is not None
    assert candidate.action.action_type == "service.restart"
    assert dict(candidate.action.params) == {"service": "dnsmasq"}
    assert candidate.proposal.playbook_id == "dns_recovery"
    assert live.calls == before  # I4: the facts are memory only
    provider = live.engine.decider.provider
    facts = provider.facts(live.engine.context_for(record))
    assert facts.candidate_action == "service.restart"
    assert facts.incident is not None
    assert facts.incident.cause_outside_router is False
    assert facts.incident.temporal_only is False
    ctx = live.engine.context_for(record)
    snap = provider.collect(ctx)
    decision_input = live.engine.decider.decision_input(ctx, snap.facts)
    verdict = live.engine.decider._gate(decision_input, ctx)
    assert verdict.decision is not None
    assert verdict.decision.outcome is hp.DecisionOutcome.INSUFFICIENT_EVIDENCE
    blocking = {
        h.code
        for h in verdict.decision.hits
        if h.outcome is hp.DecisionOutcome.INSUFFICIENT_EVIDENCE
    }
    # C2-I's evidence is in place ...
    assert not blocking & {
        "root_unknown",
        "cause_location_unknown",
        "temporal_correlation_only",
        "evidence_stale",
        "no_direct_target_fact",
    }
    # ... and exactly this is still open (a later package or a policy
    # decision, never a silent loosening)
    assert blocking == {
        "context_missing",
        "hypothesis_single_source",
        "score_below_threshold",
    }
    assert set(verdict.decision.risk.missing) == {
        "service_config_unapplied",
        "service_dependant_routers",
    }


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_without_a_measured_internet_no_proposal(live: Live) -> None:
    """I2: the diagnostics module runs, but no Home Assistant round
    measured the internet: the outside is unknown, recommendation only."""
    await live.diagnostics()
    await dnsmasq_fails(live)
    assert live.candidate() is None


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_without_the_diagnostics_module_no_proposal(live: Live) -> None:
    await dnsmasq_fails(live)
    assert live.candidate() is None


@pytest.mark.usefixtures("quiet_security")
@pytest.mark.parametrize("outcome", [ProbeOutcome.TIMEOUT, ProbeOutcome.REFUSED])
async def test_c2i_a_failed_internet_is_no_proposal(
    live: Live, outcome: ProbeOutcome
) -> None:
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet(outcome)
    assert live.candidate() is None


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_a_wan_that_is_down_is_no_proposal(live: Live) -> None:
    """The router's own WAN down is an outside signal (even with the
    internet measured healthy a moment before)."""

    def wan_down(data: Any) -> None:
        data.wan_status = dict(data.wan_status, connected=False)

    await live.diagnostics()
    await live.polls()
    live.internet()
    await live.polls(wan_down, services=STOPPED)
    await live.polls(wan_down, services=STOPPED)
    live.internet()
    provider = live.engine.decider.provider
    [record] = live.dns_records()
    pf_wan = he._wan_up(
        live.world.hass,
        R1,
        provider.collect(live.engine.context_for(record)).preflight_facts,
    )
    assert pf_wan is False
    assert live.candidate() is None


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_only_ipv6_measured_is_no_proposal(live: Live) -> None:
    """Review P3-3: the chain is IPv4; an IPv6-only internet measurement
    leaves the outside unknown."""
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet(family=AddressFamily.IPV6)
    assert "internet" not in live.diag.heal_chain(R1, live.now)
    assert live.candidate() is None


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_the_wan_fact_alone_stops_a_proposal(live: Live) -> None:
    """Review P3-2: even if the chain said the outside is healthy, a WAN
    that the poll reports down is an outside signal of its own."""

    def wan_down(data: Any) -> None:
        data.wan_status = dict(data.wan_status, connected=False)

    healthy = {"router": "healthy", "wan": "healthy", "internet": "healthy"}
    await dnsmasq_fails(live)
    with patch.object(he, "_diag_chain", lambda *_a: dict(healthy)):
        assert live.candidate() is not None  # the chain alone would do
        await live.polls(wan_down, services=STOPPED)
        assert live.candidate() is None


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_the_candidate_is_decided_again_before_the_call(
    live: Live,
) -> None:
    """Review P2-2: the evidence is not in the preflight facts, so the
    engine decides the candidate again right before a call; an outside
    cause measured after the approval stops it."""
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    [record] = live.dns_records()
    candidate = live.candidate()
    assert candidate is not None
    # the candidate's own record, as the preflight route adds it (without
    # its decision transitions: they cancel an insufficient decision); the
    # observe record makes way first, as there
    assert live.engine._close(record, he.SUPERSEDED)
    restart = hm.RemediationAction.new(
        router_id=record.router_id,
        action_type=candidate.action.action_type,
        ts=live.engine.clock(),
        actor=hm.Actor.ENGINE,
        reason="candidate_of_record",
        params=dict(candidate.action.params),
        incident_id=record.incident_id,
        incident_type=record.incident_type,
        incident_reopen=record.incident_reopen,
    )
    assert live.engine.store.add(restart).created
    assert live.engine._still_proposed_now(restart) is True
    live.internet(ProbeOutcome.TIMEOUT)
    assert live.engine._still_proposed_now(restart) is False
    # the observe record itself is never "the same action"
    live.internet()
    assert live.engine._still_proposed_now(record) is False


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_an_ap_without_pool_or_wan_gets_the_proposal(live: Live) -> None:
    """User's decision "Ja, auch ohne Pool": an AP (no WAN, no active
    pool) with an enabled dnsmasq gets the proposal; its WAN is unknown,
    the internet is measured from Home Assistant."""

    def ap(data: Any) -> None:
        data.wan_status = dict(data.wan_status, wan_found=False, connected=False)

    await live.diagnostics()
    await live.polls(ap)
    await live.polls(ap, services=STOPPED)
    await live.polls(ap, services=STOPPED)
    live.coordinator._dhcp_pools = []
    assert live.coordinator.active_dhcp_pool_count == 0
    live.internet()
    [record] = live.dns_records()
    snap = live.engine.decider.provider.collect(live.engine.context_for(record))
    assert he._wan_up(live.world.hass, R1, snap.preflight_facts) is None
    candidate = live.candidate()
    assert candidate is not None
    assert dict(candidate.action.params) == {"service": "dnsmasq"}
    check = snap.preflight.check("components_known")
    assert check.reason == "service_known_enabled"


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_a_dnsmasq_switched_off_on_purpose_is_never_proposed(
    live: Live,
) -> None:
    await live.diagnostics()
    await dnsmasq_fails(live, rc=DISABLED)
    live.internet()
    [record] = live.dns_records()  # NI reports the stop (it ignores rc)
    assert live.coordinator.data.services
    assert {s["name"]: s.get("enabled") for s in live.coordinator.data.services}[
        "dnsmasq"
    ] is False
    assert live.candidate() is None  # Playbook A: nothing to repair
    snap = live.engine.decider.provider.collect(live.engine.context_for(record))
    # and a restart would not pass the preflight there either
    check = hpf.run_preflight(
        snap.preflight_facts, "service.restart", {"service": "dnsmasq"}
    ).check("components_known")
    assert (check.reason, check.blocks) == ("service_disabled_on_purpose", True)


# ---------------------------------------------------------------------------
# The pieces: the chain helper, the WAN, "more than time"
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_heal_chain_is_unknown_when_stale_or_off(live: Live) -> None:
    diag = await live.diagnostics()
    assert diag.heal_chain(R1, live.now) == {}  # nothing polled yet
    await live.polls()
    live.internet()
    chain = diag.heal_chain(R1, live.now)
    assert chain["internet"] == "healthy"
    assert chain["router"] == "healthy"
    # review P1-1: a router without its own chain gets no HA stage either
    assert diag.heal_chain(R2, live.now) == {}
    # the router's poll goes stale: nothing at all, not the HA measurement
    assert diag.heal_chain(R1, live.now + 3600.0) == {}
    # review P2-1: an HA measurement older than the Self-Healing window
    # (tighter than the display's hour) no longer counts
    diag._ha_last = dict(
        diag._ha_last, ts=live.now - diag_runtime.HEAL_HA_MAX_AGE_SECONDS - 1
    )
    chain = diag.heal_chain(R1, live.now)
    assert "internet" not in chain
    assert chain["router"] == "healthy"
    diag.active = False
    assert diag.heal_chain(R1, live.now) == {}


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_heal_chain_keeps_the_worse_state(live: Live) -> None:
    diag = await live.diagnostics()
    await live.polls()
    live.internet()
    assert diag.heal_chain(R1, live.now)["wan"] == "healthy"

    def wan_down(data: Any) -> None:
        data.wan_status = dict(data.wan_status, connected=False)

    await live.polls(wan_down)
    # review P3-1: the same stage in both chains, HA says healthy, the
    # router's own chain says the WAN is down: the worse state wins
    live.internet(stage=Stage.WAN)
    assert diag._ha_current(live.now) is not None
    assert diag.heal_chain(R1, live.now)["wan"] in ("failed", "degraded")


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_heal_chain_never_raises(live: Live) -> None:
    diag = await live.diagnostics()

    def boom(*_a: Any) -> Any:
        raise RuntimeError("192.0.2.1")

    diag._ha_current = boom  # type: ignore[method-assign]
    assert diag.heal_chain(R1, live.now) == {}


def _context(incident_type: str, *, root: Any) -> Any:
    return SimpleNamespace(
        action=SimpleNamespace(incident_type=incident_type),
        cause=None,
        incident_is_root=root,
        severity="warning",
        source_families=(),
    )


@pytest.mark.parametrize(
    ("incident_type", "scope_key", "root", "families", "expected"),
    [
        ("system_service_restart", "gw:service:dnsmasq", True, ("log",), False),
        ("system_service_restart", "gw:service:dnsmasq", True, ("poll",), False),
        # only the link to a root: time only (the playbooks force True)
        ("system_service_restart", "gw:service:dnsmasq", True, ("correlation",), True),
        ("system_service_restart", "gw:service:dnsmasq", True, (), True),
        # not a root, or root unknown
        ("system_service_restart", "gw:service:dnsmasq", False, ("log",), None),
        ("system_service_restart", "gw:service:dnsmasq", None, ("log",), None),
        # no watched service named, or another incident type
        ("system_service_restart", "gw:service:uhttpd", True, ("log",), None),
        # review P3-6: a watched service other than dnsmasq stays unknown
        ("system_service_restart", "gw:service:odhcpd", True, ("log",), None),
        ("system_service_restart", None, True, ("log",), None),
        ("dns_failure", "gw:service:dnsmasq", True, ("log",), None),
    ],
)
def test_c2i_temporal_only_only_for_an_observed_service(
    incident_type: str,
    scope_key: Any,
    root: Any,
    families: tuple[str, ...],
    expected: Any,
) -> None:
    provider = he.MemoryFactsProvider(SimpleNamespace(data={}))
    inc = SimpleNamespace(scope="router", scope_key=scope_key)
    pf = SimpleNamespace(incident_fresh=SimpleNamespace(value=True))
    with patch.object(
        he.MemoryFactsProvider, "_ni_view", lambda self, ctx: (inc, families)
    ):
        got = provider.incident_input(
            _context(incident_type, root=root),
            pf,
            None,  # type: ignore[arg-type]
        )
    assert got.temporal_only is expected
