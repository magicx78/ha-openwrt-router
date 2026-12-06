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

import copy
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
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
from custom_components.openwrt_router.const import CONF_HOST, DATA_NET_DIAGNOSTICS
from custom_components.openwrt_router.dhcp_health import (
    DnsDependency,
    parse_dns_dependency,
)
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
# documentation addresses (RFC 5737): the AP and the gateway
AP_ADDR = "192.0.2.3"
GW_ADDR = "192.0.2.1"
# ``uci get dhcp`` of a dumb AP (pool ignored, odhcpd off) and of the
# gateway neighbour (a pool handing out itself as DNS), through the real
# parser of the coordinator
AP_UCI_DHCP: dict[str, Any] = {
    "cfg01411c": {".type": "dnsmasq", "domain": "lan"},
    "lan": {
        ".type": "dhcp",
        "interface": "lan",
        "ignore": "1",
        "ra": "disabled",
        "dhcpv6": "disabled",
    },
}
GW_UCI_DHCP: dict[str, Any] = {
    "cfg01411c": {".type": "dnsmasq", "domain": "lan"},
    "lan": {
        ".type": "dhcp",
        "interface": "lan",
        "start": "100",
        "limit": "150",
        "dhcp_option": ["6," + GW_ADDR],
    },
}
DISABLED = {"dnsmasq": {"start": 19, "enabled": False}}
DNSMASQ_SECTION: dict[str, Any] = {".type": "dnsmasq", "domain": "lan"}


def _with_dnsmasq(**sections: dict[str, Any]) -> dict[str, Any]:
    """A ``uci get dhcp`` with the dnsmasq section a real one always has
    (without it the dependency is incomplete, review 4 P3-2)."""
    return {"cfg01411c": DNSMASQ_SECTION, **sections}


class Live:
    """Router model, coordinator, NI, diagnostics and the engine."""

    def __init__(self, world: World, coordinator: Any, calls: list[Any]) -> None:
        self.world = world
        self.coordinator = coordinator
        self.calls = calls
        self.ni: net_engine.NetIntelligence = world.ni
        self.diag: diag_runtime.NetDiagnostics | None = None
        self.now = time.time()
        self.ap = False
        self.other: Any = None

    def as_ap(self) -> Any:
        """Router 1 becomes an AP (no WAN, no active DHCP pool); router 2
        is a neighbour whose poll names only the gateway as resolver.
        Returns the neighbour's poll data (to change its resolvers)."""
        hass = self.world.hass
        hass.config_entries.async_get_entry(E1).data[CONF_HOST] = AP_ADDR
        other = hass.config_entries.async_get_entry(E2)
        other.data[CONF_HOST] = GW_ADDR
        self.other = SimpleNamespace(
            last_seen=datetime.fromtimestamp(self.now, UTC),
            wan_status={"diag_facts": {"dns_servers": [{"address": GW_ADDR}]}},
            dhcp_dns_servers=frozenset(),
            dhcp_dns_dependency=parse_dns_dependency(GW_UCI_DHCP),
        )
        other.runtime_data = SimpleNamespace(
            coordinator=SimpleNamespace(data=self.other, active_dhcp_pool_count=0),
            api=None,
        )
        self.ni.register(E2)
        self.ap = True
        return self.other

    def _ap_poll(self, data: Any) -> None:
        """Router 1's poll as an AP. The first time, the neighbour's poll
        (the gateway model as it is, WAN up, dnsmasq running) goes to NI
        once, so NI's own router tree has the gateway; the AP's LLDP names
        it. ``dependants`` (routers behind the AP) then comes from NI's
        topology, as in operation - nothing is set by hand."""
        if E2 not in self.ni._last_data:
            self.ni.ingest(E2, copy.copy(data), self.now, host=GW_ADDR, interval=60.0)
        data.wan_status = dict(data.wan_status, wan_found=False, connected=False)
        data.lldp_neighbors = [{"management_ip": GW_ADDR, "local_interface": "lan1"}]
        # an AP without a pool hands out no leases (review P1-2: the model
        # must not keep the gateway's leases)
        data.dhcp_leases = {}
        data.dhcp_dns_dependency = parse_dns_dependency(AP_UCI_DHCP)
        self.coordinator._dhcp_pools = []
        self.other.last_seen = data.last_seen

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
            if self.ap:
                self._ap_poll(data)
            if adjust is not None:
                adjust(data)
            self.coordinator.data = data
            self.ni.ingest(
                E1, data, self.now, host=AP_ADDR if self.ap else None, interval=60.0
            )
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


def _verdict(live: Live, record: Any) -> Any:
    """The production decider's gate verdict on ``record``'s candidate."""
    provider = live.engine.decider.provider
    context = live.engine.context_for(record)
    snap = provider.collect(context)
    inp = live.engine.decider.decision_input(context, snap.facts)
    return snap, inp, live.engine.decider._gate(inp, context)


def _blocking(verdict: Any) -> set[str]:
    return {
        h.code
        for h in verdict.decision.hits
        if h.outcome
        in (hp.DecisionOutcome.INSUFFICIENT_EVIDENCE, hp.DecisionOutcome.NOT_SAFE)
    }


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_an_ap_gets_an_approvable_proposal(live: Live) -> None:
    """I1/I6: router model -> coordinator -> NI and diagnostics -> the
    production decider, no fact set by hand, no router call. An AP (no
    WAN, no pool, no router using it for DNS) whose dnsmasq procd gave up
    gets a proposal the policy decides ``requires_approval``: the router's
    report is the confirmed cause (user's decision), the saved
    configuration is confirmed in the approval dialog (master's decision),
    "no dependant routers" is derived. Executable it is not: the latch."""
    live.as_ap()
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
    decision = candidate.proposal.decision
    snap, inp, verdict = _verdict(live, record)
    assert verdict.decision.risk.missing == ()
    assert decision.outcome is hm.DecisionOutcome.REQUIRES_APPROVAL
    assert live.calls == before  # I4: the facts are memory only
    assert snap.facts.service_fault is True
    assert inp.incident.cause_level is hp.CauseLevel.CONFIRMED
    assert inp.incident.cause_status is hp.CauseStatus.CONFIRMED
    assert inp.incident.source_families >= 1
    assert inp.incident.cause_outside_router is False
    assert inp.context.service_dependant_routers == 0
    assert live.coordinator.data.dhcp_leases == {}  # a real AP: no leases
    assert inp.context.service_dependant_clients == 0  # derived (master)
    assert inp.context.service_config_unapplied is None  # confirmed at approval
    assert verdict.decision.risk.missing == ()
    assert verdict.decision.score.total >= 60  # the threshold is unchanged
    assert verdict.executable_now is False
    # acceptance build: the latch is open, the proposal is still not
    # executable (the router stays in Observe until an admin changes it)
    assert he.WRITE_PATH_RELEASED is True
    # the candidate's own record is proposed, not cancelled
    assert live.engine._close(record, he.SUPERSEDED)
    own = live.engine._candidate_record(record, candidate)
    assert own is not None
    assert own.state is S.PROPOSED
    assert own.decision.outcome is hm.DecisionOutcome.REQUIRES_APPROVAL
    # the preflight on the approval path: the unknown saved configuration
    # is not critical there (confirmed in the dialog), a known drift is
    pf = replace(snap.preflight_facts, run_path=hpf.known("approval", "test"))
    check = hpf.run_preflight(pf, "service.restart", {"service": "dnsmasq"}).check(
        "config_captured"
    )
    assert check.blocks is False
    drift = replace(pf, service_config_unapplied=hpf.known(True, "test"))
    check = hpf.run_preflight(drift, "service.restart", {"service": "dnsmasq"}).check(
        "config_captured"
    )
    assert check.blocks is True


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_a_known_unapplied_config_stays_blocked(live: Live) -> None:
    """Only UNKNOWN is confirmed at approval; a known unapplied saved
    configuration still makes the restart HIGH risk, never approvable."""
    live.as_ap()
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    [record] = live.dns_records()
    inp = _verdict(live, record)[1]
    drift = replace(inp, context=replace(inp.context, service_config_unapplied=True))
    verdict = live.engine.decider._gate(drift, live.engine.context_for(record))
    assert verdict.decision.outcome is not hm.DecisionOutcome.REQUIRES_APPROVAL
    assert "service_config_unapplied" in verdict.decision.risk.reasons


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_a_gateway_with_pools_stays_blocked(live: Live) -> None:
    """The router model is a gateway with active pools: who depends on its
    dnsmasq is not derivable, so the fact stays unknown and blocks (the
    master's decision). The rest of the evidence is in place."""
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    [record] = live.dns_records()
    assert live.coordinator.active_dhcp_pool_count > 0
    candidate = live.candidate()
    assert candidate is not None  # the playbook proposes ...
    _snap, inp, verdict = _verdict(live, record)
    # ... the cause is confirmed, but the policy says: context missing
    assert inp.incident.cause_status is hp.CauseStatus.CONFIRMED
    assert verdict.decision.outcome is hm.DecisionOutcome.INSUFFICIENT_EVIDENCE
    assert _blocking(verdict) == {"context_missing"}
    assert verdict.decision.risk.missing == ("service_dependant_routers",)


@pytest.mark.usefixtures("quiet_security")
@pytest.mark.parametrize(
    "case",
    [
        "uses_the_ap",
        "hands_it_out",
        "hands_it_out_by_tag",
        "hands_it_out_in_one_text",
        "hands_it_out_over_odhcpd",
        "local_rule_to_it",
        "forwards_to_it",
        "dependency_incomplete",
        "dependency_unread",
        "resolvers_at_the_limit",
        "stale",
        "unknown",
        "dhcp_config_unread",
        "odd_handed_out_address",
        # a disabled entry is confirmed by name since the fix of the
        # disabled neighbour (tests/test_heal_disabled_neighbour.py)
        "no_runtime_data",
    ],
)
async def test_c2i_a_neighbour_that_may_use_the_ap_blocks(
    live: Live, case: str
) -> None:
    """Another router that names the AP as its resolver or as its DHCP DNS
    option, or whose resolvers are not known from a fresh poll: the
    dependants stay unknown and block."""
    other = live.as_ap()
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    if case == "uses_the_ap":
        other.wan_status = {"diag_facts": {"dns_servers": [{"address": AP_ADDR}]}}
    elif case == "hands_it_out":
        other.dhcp_dns_dependency = parse_dns_dependency(
            _with_dnsmasq(lan={".type": "dhcp", "dhcp_option": ["6," + AP_ADDR]})
        )
    elif case == "hands_it_out_by_tag":
        # review follow-up P2-2: a tag section (e.g. kids' devices)
        other.dhcp_dns_dependency = parse_dns_dependency(
            _with_dnsmasq(kids={".type": "tag", "dhcp_option": ["6," + AP_ADDR]})
        )
    elif case == "hands_it_out_in_one_text":
        # review 4 P2-a: several options in one value, split by whitespace
        other.dhcp_dns_dependency = parse_dns_dependency(
            _with_dnsmasq(
                lan={
                    ".type": "dhcp",
                    "dhcp_option": "3," + GW_ADDR + " 6," + AP_ADDR,
                }
            )
        )
    elif case == "hands_it_out_over_odhcpd":
        # review 4 P2-d: odhcpd ``dns`` list of a dhcp section
        other.dhcp_dns_dependency = parse_dns_dependency(
            _with_dnsmasq(lan={".type": "dhcp", "dns": [AP_ADDR]})
        )
    elif case == "local_rule_to_it":
        # review 4 P2-b: dnsmasq ``local`` takes the same forms as ``server``
        other.dhcp_dns_dependency = parse_dns_dependency(
            {"d": {".type": "dnsmasq", "local": ["/lan/" + AP_ADDR]}}
        )
    elif case == "forwards_to_it":
        # review follow-up P2-1: a dnsmasq ``server`` forward
        other.dhcp_dns_dependency = parse_dns_dependency(
            {"d": {".type": "dnsmasq", "server": ["/lan/" + AP_ADDR + "#53"]}}
        )
    elif case == "dependency_incomplete":
        other.dhcp_dns_dependency = DnsDependency(frozenset(), False, False)
    elif case == "dependency_unread":
        other.dhcp_dns_dependency = None
    elif case == "resolvers_at_the_limit":
        other.wan_status = {
            "diag_facts": {
                "dns_servers": [{"address": f"192.0.2.{20 + i}"} for i in range(8)]
            }
        }
    elif case == "stale":
        other.last_seen = datetime.fromtimestamp(
            live.now - he.DNS_DEPENDANTS_POLL_MAX_AGE_S - 120, UTC
        )
    elif case == "dhcp_config_unread":
        # review P0-2: an unread config leaves an empty set, not "none"
        neighbour = live.world.hass.config_entries.async_get_entry(E2)
        neighbour.runtime_data.coordinator.active_dhcp_pool_count = None
    elif case == "odd_handed_out_address":
        other.dhcp_dns_dependency = parse_dns_dependency(
            _with_dnsmasq(lan={".type": "dhcp", "dhcp_option": ["6,not-an-address"]})
        )
    elif case == "no_runtime_data":
        live.world.hass.config_entries.async_get_entry(E2).runtime_data = None
    else:
        other.wan_status = {}
    [record] = live.dns_records()
    _snap, inp, verdict = _verdict(live, record)
    assert inp.context.service_dependant_routers is None
    assert inp.context.service_dependant_clients is None  # not derived either
    assert verdict.decision.outcome is hm.DecisionOutcome.INSUFFICIENT_EVIDENCE
    assert set(verdict.decision.risk.missing) == {
        "service_dependant_routers",
        "service_dependant_clients",
    }


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_a_deliberate_stop_creates_nothing(live: Live) -> None:
    """``/etc/init.d/dnsmasq stop``: procd drops the service from its list.
    Network Intelligence does not report that on purpose; no incident, no
    record, no proposal (the detection is not loosened)."""
    live.as_ap()
    await live.diagnostics()
    await live.polls()
    gone = {k: v for k, v in kit.SERVICE_LIST.items() if k != "dnsmasq"}
    with patch.dict(kit.SERVICE_LIST, gone, clear=True):
        await live.polls()
        await live.polls()
    live.internet()
    assert live.dns_records() == []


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


def _restart_record(live: Live, record: Any, candidate: Any) -> Any:
    """The candidate's own record, as the preflight route adds it (without
    its decision transitions: they cancel an insufficient decision); the
    observe record makes way first, as there."""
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
    return restart


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_the_candidate_is_decided_again_before_the_call(
    live: Live,
) -> None:
    """Review P2-2: the evidence is not in the preflight facts, so the
    engine decides the candidate again right before a call; an outside
    cause measured after the approval stops it. The AP (no pool, no
    router using it) is approvable, so the candidate counts."""
    live.as_ap()
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    [record] = live.dns_records()
    candidate = live.candidate()
    assert candidate is not None
    restart = _restart_record(live, record, candidate)
    assert live.engine._still_proposed_now(restart) is True
    live.internet(ProbeOutcome.TIMEOUT)
    assert live.engine._still_proposed_now(restart) is False
    # the observe record itself is never "the same action"
    live.internet()
    assert live.engine._still_proposed_now(record) is False


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_a_candidate_that_is_not_approvable_now_stops_the_call(
    live: Live,
) -> None:
    """Review of the disabled-neighbour fix, P1-1: the check right before
    the call also needs the decision to be ``requires_approval``. At the
    gateway with pools the playbook still proposes the same restart, but
    who depends on its DNS is unknown (``insufficient_evidence``): the
    hard stops of the decision hold at the last check too."""
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    [record] = live.dns_records()
    candidate = live.candidate()
    assert candidate is not None  # same type and parameters ...
    assert candidate.action.action_type == "service.restart"
    assert (
        candidate.proposal.decision.outcome
        is hm.DecisionOutcome.INSUFFICIENT_EVIDENCE
    )
    restart = _restart_record(live, record, candidate)
    # ... but not approvable now: no call
    assert live.engine._still_proposed_now(restart) is False


@pytest.mark.usefixtures("quiet_security")
@pytest.mark.parametrize("ap", [False, True], ids=["gateway", "ap"])
async def test_c2i_a_dnsmasq_switched_off_on_purpose_is_never_proposed(
    live: Live, ap: bool
) -> None:
    """Switched off (``rc`` enabled false) and stopped: no candidate, also
    on the AP where a crashed dnsmasq would be approvable; the procd cause
    needs enabled and not running."""
    if ap:
        live.as_ap()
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
    assert snap.facts.service_fault is not True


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


# ---------------------------------------------------------------------------
# The procd cause on its own (C2-I extension)
# ---------------------------------------------------------------------------

_OWN = hp.IncidentFacts(
    incident_type="system_service_restart",
    source_families=1,
    is_root=True,
    temporal_only=False,
    target_fact=hp.TargetFact.DIRECT,
    cause_outside_router=False,
)
_ROOT = hp.IncidentFacts(incident_type="system_service_restart", is_root=True)


def _facts(**kw: Any) -> he.HealFacts:
    base: dict[str, Any] = {"incident": _OWN, "service_fault": True}
    base.update(kw)
    return he.HealFacts(**base)


def test_c2i_procd_cause_holds_with_complete_evidence() -> None:
    assert he._procd_cause("service.restart", {"service": "dnsmasq"}, _facts(), _ROOT)


@pytest.mark.parametrize(
    ("action", "params", "facts", "root"),
    [
        ("service.restart", {"service": "odhcpd"}, _facts(), _ROOT),
        ("network.reload", {"service": "dnsmasq"}, _facts(), _ROOT),
        ("service.restart", {"service": "dnsmasq"}, _facts(service_fault=None), _ROOT),
        ("service.restart", {"service": "dnsmasq"}, _facts(service_fault=False), _ROOT),
        ("service.restart", {"service": "dnsmasq"}, _facts(incident=None), _ROOT),
        (
            "service.restart",
            {"service": "dnsmasq"},
            _facts(incident=replace(_OWN, temporal_only=True)),
            _ROOT,
        ),
        (
            "service.restart",
            {"service": "dnsmasq"},
            _facts(incident=replace(_OWN, cause_outside_router=True)),
            _ROOT,
        ),
        (
            "service.restart",
            {"service": "dnsmasq"},
            _facts(incident=replace(_OWN, cause_outside_router=None)),
            _ROOT,
        ),
        (
            "service.restart",
            {"service": "dnsmasq"},
            _facts(incident=replace(_OWN, target_fact=hp.TargetFact.LOG_ONLY)),
            _ROOT,
        ),
        (
            "service.restart",
            {"service": "dnsmasq"},
            _facts(incident=replace(_OWN, source_families=0)),
            _ROOT,
        ),
        (
            "service.restart",
            {"service": "dnsmasq"},
            _facts(),
            replace(_ROOT, is_root=False),
        ),
    ],
    ids=[
        "other_service",
        "other_action",
        "fault_unknown",
        "it_runs",
        "no_evidence",
        "only_time",
        "cause_outside",
        "outside_unknown",
        "target_log_only",
        "no_family",
        "not_root",
    ],
)
def test_c2i_procd_cause_needs_every_piece(
    action: str, params: dict[str, str], facts: he.HealFacts, root: Any
) -> None:
    assert not he._procd_cause(action, params, facts, root)


def test_c2i_only_the_saved_config_is_confirmed_at_approval() -> None:
    """Master's decision: only ``service_config_unapplied`` of a service
    restart is left to the approval dialog; nothing else."""
    assert dict(hp.CONFIRMED_AT_APPROVAL) == {
        "service.restart": frozenset({"service_config_unapplied"})
    }


@pytest.mark.usefixtures("quiet_security")
@pytest.mark.parametrize("kind", ["switch", "ignored"])
async def test_c2i_a_switch_or_ignored_entry_is_no_neighbour(
    live: Live, kind: str
) -> None:
    """Review P1-1: a managed-switch entry is no router (it has no router
    coordinator) and an ignored discovery is not managed; neither keeps the
    dependants unknown."""
    from core_testkit import FakeEntry

    from custom_components.openwrt_router.const import (
        CONF_DEVICE_KIND,
        DEVICE_KIND_SNMP_SWITCH,
    )

    live.as_ap()
    extra = FakeEntry("e-extra", host="192.0.2.10")
    if kind == "switch":
        extra.data[CONF_DEVICE_KIND] = DEVICE_KIND_SNMP_SWITCH
        extra.runtime_data = SimpleNamespace(switch_coordinator=object())
    else:
        extra.source = "ignore"
    live.world.hass.entries.append(extra)
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    [record] = live.dns_records()
    _snap, inp, _v = _verdict(live, record)
    assert inp.context.service_dependant_routers == 0


@pytest.mark.usefixtures("quiet_security")
@pytest.mark.parametrize("case", ["own_config_unread", "stale_poll"])
async def test_c2i_the_ap_clients_stay_unknown_without_the_proof(
    live: Live, case: str
) -> None:
    """Master's decision, the other direction: without a read DHCP config of
    the AP itself or with a stale own poll, ``service_dependant_clients``
    (and the routers) stay unknown and block."""
    live.as_ap()
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    if case == "own_config_unread":
        live.coordinator._dhcp_config_known = False
    else:
        live.world.clock.now = live.now + 3600
    [record] = live.dns_records()
    _snap, inp, verdict = _verdict(live, record)
    assert inp.context.service_dependant_clients is None
    assert inp.context.service_dependant_routers is None
    assert verdict.decision.outcome is not hm.DecisionOutcome.REQUIRES_APPROVAL
    if case == "own_config_unread":
        assert "service_dependant_clients" in verdict.decision.risk.missing
    else:  # a stale poll: the playbook proposes nothing at all
        assert verdict.decision.action_type == he.OBSERVE_ACTION


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_an_ap_announcing_itself_over_ipv6_keeps_clients_unknown(
    live: Live,
) -> None:
    """Review follow-up P2-3: odhcpd as RA/DHCPv6 server on the AP announces
    its own address as DNS to IPv6 clients although no IPv4 pool is active;
    the clients stay unknown (the routers may still be 0)."""
    live.as_ap()
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    own = dict(AP_UCI_DHCP)
    own["lan"] = dict(own["lan"], ra="server", dhcpv6="server")
    live.coordinator.data.dhcp_dns_dependency = parse_dns_dependency(own)
    [record] = live.dns_records()
    _snap, inp, verdict = _verdict(live, record)
    assert inp.context.service_dependant_routers == 0
    assert inp.context.service_dependant_clients is None
    assert verdict.decision.risk.missing == ("service_dependant_clients",)


@pytest.mark.usefixtures("quiet_security")
async def test_c2i_a_foreign_provider_never_gets_the_procd_cause(live: Live) -> None:
    """Review follow-up P3-2: with the same facts, a provider handed in (here
    a subclass of the memory provider) does not lift the cause; only the
    engine's own MemoryFactsProvider does."""

    class Foreign(he.MemoryFactsProvider):
        pass

    live.as_ap()
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    [record] = live.dns_records()
    snap, own, _v = _verdict(live, record)
    assert own.incident.cause_status is hp.CauseStatus.CONFIRMED
    context = live.engine.context_for(record)
    foreign = he.PolicyDecider(Foreign(live.world.hass))
    inp = foreign.decision_input(context, snap.facts)
    assert inp.incident.cause_status is not hp.CauseStatus.CONFIRMED
    assert inp.incident.cause_level is not hp.CauseLevel.CONFIRMED


# ---------------------------------------------------------------------------
# The strict DNS-dependency parser (dhcp_health.parse_dns_dependency)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("server", "address"),
    [
        ("192.0.2.3", "192.0.2.3"),
        ("192.0.2.3#5353", "192.0.2.3"),
        ("/lan/192.0.2.3", "192.0.2.3"),
        ("/example.org/192.0.2.3#53", "192.0.2.3"),
        ("2001:db8::3", "2001:db8::3"),
        ("192.0.2.3@lan", "192.0.2.3"),
    ],
)
def test_c2i_dnsmasq_forwards_are_read(server: str, address: str) -> None:
    dep = parse_dns_dependency({"d": {".type": "dnsmasq", "server": [server]}})
    assert dep is not None and dep.complete
    assert dep.uses == frozenset({address})


@pytest.mark.parametrize("server", ["/lan/", "/lan/#"])
def test_c2i_a_local_domain_rule_is_no_forward(server: str) -> None:
    dep = parse_dns_dependency({"d": {".type": "dnsmasq", "server": server}})
    assert dep is not None and dep.complete and dep.uses == frozenset()


@pytest.mark.parametrize(
    "values",
    [
        {"d": {".type": "dnsmasq", "server": ["upstream.example"]}},
        {"d": {".type": "dnsmasq", "server": [""]}},
        _with_dnsmasq(l={".type": "dhcp", "dhcp_option": ["6,192.0.2.1,bad"]}),
        _with_dnsmasq(l={".type": "dhcp", "dhcp_option": [7]}),
        _with_dnsmasq(l={".type": "dhcp", "ra": ["server"]}),
        _with_dnsmasq(l={".type": "dhcp", "dnr": ["100 dns.example 192.0.2.3"]}),
        {"d": {".type": "dnsmasq", "rev_server": ["10.0.0.0/8,192.0.2.3"]}},
        {"x": "not a section"},
    ],
)
def test_c2i_anything_unreadable_is_incomplete(values: dict[str, Any]) -> None:
    dep = parse_dns_dependency(values)
    assert dep is not None and dep.complete is False


@pytest.mark.parametrize(
    ("section", "serves"),
    [
        ({"ra": "server"}, True),
        ({"dhcpv6": "hybrid"}, True),
        ({"ignore": "1", "ra": "server"}, True),
        ({"ra": "relay", "dhcpv6": "relay"}, False),
        ({"ra": "disabled", "dhcpv6": "disabled"}, False),
        ({"ignore": "1"}, False),
        ({"dhcpv4": "server"}, True),
        ({"dhcpv4": "disabled"}, False),
    ],
)
def test_c2i_odhcpd_serving_dns_is_seen(section: dict[str, str], serves: bool) -> None:
    dep = parse_dns_dependency({"lan": {".type": "dhcp", **section}})
    assert dep is not None and dep.serves_dns_v6 is serves


def test_c2i_no_dns_option_is_dropped() -> None:
    """Unlike the Security Center's set (32 at most), nothing is cut."""
    opts = [f"tag:t{i},6,198.51.100.{i}" for i in range(1, 60)]
    dep = parse_dns_dependency(_with_dnsmasq(m={".type": "mac", "dhcp_option": opts}))
    assert dep is not None and dep.complete and len(dep.uses) == 59
    assert parse_dns_dependency(None) is None


def test_c2i_the_resolver_limit_matches_the_api() -> None:
    from custom_components.openwrt_router.api import DIAG_MAX_DNS_SERVERS

    assert he.DIAG_DNS_SERVERS_LIMIT == DIAG_MAX_DNS_SERVERS


# review 4: the parser reads every place that may point at another address


@pytest.mark.parametrize(
    ("option", "uses"),
    [
        ("3,192.0.2.254 6,192.0.2.5", {"192.0.2.5"}),
        ("6,192.0.2.5\t6,192.0.2.6", {"192.0.2.5", "192.0.2.6"}),
        ("06,192.0.2.5", {"192.0.2.5"}),
        ("option:dns-server,192.0.2.5", {"192.0.2.5"}),
        ("option:6,192.0.2.5", {"192.0.2.5"}),
        ("option6:dns-server,[2001:db8::5]", {"2001:db8::5"}),
        ("option6:23,[2001:db8::5]", {"2001:db8::5"}),
        ("tag:a,tag:b,6,192.0.2.5", {"192.0.2.5"}),
        ("3,192.0.2.254", set()),
        ("option:router,192.0.2.254", set()),
        ("option6:24,example.org", set()),
        ("6,0.0.0.0", set()),
    ],
)
def test_c2i_dns_option_forms_are_read(option: str, uses: set[str]) -> None:
    dep = parse_dns_dependency(
        _with_dnsmasq(lan={".type": "dhcp", "dhcp_option": [option]})
    )
    assert dep is not None and dep.complete
    assert dep.uses == frozenset(uses)


@pytest.mark.parametrize(
    "option",
    ["lan,6,192.0.2.5", "option:,192.0.2.5", "", "   ", "tag:x", "dns,192.0.2.5"],
)
def test_c2i_an_unknown_option_field_is_incomplete(option: str) -> None:
    """Review 4 P3-3: an identifier without ``tag:`` or a typo is not read
    as "no DNS option" but as unreadable."""
    dep = parse_dns_dependency(
        _with_dnsmasq(lan={".type": "dhcp", "dhcp_option": [option]})
    )
    assert dep is not None and dep.complete is False


@pytest.mark.parametrize(
    ("local", "uses"),
    [("/lan/192.0.2.3", {"192.0.2.3"}), ("/lan/", set())],
)
def test_c2i_dnsmasq_local_is_read_like_server(local: str, uses: set[str]) -> None:
    dep = parse_dns_dependency({"d": {".type": "dnsmasq", "local": local}})
    assert dep is not None and dep.complete and dep.uses == frozenset(uses)


@pytest.mark.parametrize(
    ("extra", "complete"),
    [
        ({"serversfile": "/etc/dnsmasq.servers"}, False),
        ({"resolvfile": "/etc/my-resolv.conf"}, False),
        ({"resolvfile": ["/tmp/resolv.conf.auto"]}, False),
        ({"resolvfile": "/tmp/resolv.conf.d/resolv.conf.auto"}, True),
        ({"resolvfile": "/tmp/resolv.conf.auto"}, True),
        ({"serversfile": ""}, True),
    ],
)
def test_c2i_an_unseen_upstream_file_is_incomplete(
    extra: dict[str, Any], complete: bool
) -> None:
    """Review 4 P2-c: forwards from a file the poll does not read."""
    dep = parse_dns_dependency({"d": {".type": "dnsmasq", **extra}})
    assert dep is not None and dep.complete is complete


@pytest.mark.parametrize(
    ("dns", "uses", "complete"),
    [
        (["2001:db8::5"], {"2001:db8::5"}, True),
        ("192.0.2.5 2001:db8::6", {"192.0.2.5", "2001:db8::6"}, True),
        (["not-an-address"], set(), False),
        ([5], set(), False),
    ],
)
def test_c2i_odhcpd_dns_list_is_read(
    dns: Any, uses: set[str], complete: bool
) -> None:
    dep = parse_dns_dependency(_with_dnsmasq(lan={".type": "dhcp", "dns": dns}))
    assert dep is not None and dep.complete is complete
    assert dep.uses == frozenset(uses)


@pytest.mark.parametrize(
    "values",
    [{}, {"lan": {".type": "dhcp", "interface": "lan", "ignore": "1"}}],
)
def test_c2i_without_a_dnsmasq_section_it_is_incomplete(
    values: dict[str, Any],
) -> None:
    """Review 4 P3-2: an empty answer is no proof of "hands out nothing"."""
    dep = parse_dns_dependency(values)
    assert dep is not None and dep.complete is False
