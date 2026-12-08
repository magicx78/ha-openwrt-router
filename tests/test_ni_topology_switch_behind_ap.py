"""Network Intelligence places routers behind an inferred uplink by LLDP.

The fleet of ``fleet_switch_behind_ap_case`` (a managed switch hides the
gateway's LLDP; rebuilt from a fleet that was only read, every value made
up): before the fix ``ap-b`` had no place in the tree (Self-Healing then
knew neither its dependants nor the related repairs: ``context_missing``)
and ``ap-c`` hung on the gateway by inference.

Covered: the tree of the case (also with other names and with the edges of
the old tree remembered), its stability over polls, and the whole
Self-Healing path of ``ap-b`` with the real Network Intelligence, the real
diagnostics module and the production decider (``test_heal_c2i_live_facts``)
up to the gate before the approval request: the proposal ``service.restart
dnsmasq`` is ``requires_approval`` and the admin's preflight (session check
granted) passes every check but the missing approval. The steps after it
(backup, guard request, WAITING_APPROVAL) do not read the topology and are
covered by ``test_heal_c2_executor`` with the write path opened by a test
switch; this file leaves ``WRITE_PATH_RELEASED`` as it is.

Router names are roles; addresses are documentation values.
"""

from __future__ import annotations

import copy
import json
import dataclasses
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import fleet_switch_behind_ap_case as case
import pytest
from core_testkit import FakeEntry
from homeassistant.config_entries import ConfigEntryState
from test_heal_c2i_live_facts import (
    AP_ADDR,
    AP_UCI_DHCP,
    GW_ADDR,
    Live,
    _blocking,
    _verdict,
    dnsmasq_fails,
    live,
)
from test_heal_c2i_live_facts import core as core  # fixture
from test_heal_c2i_live_facts import disk as disk  # fixture
from test_heal_c2i_live_facts import disks as disks  # fixture
from test_heal_c2i_live_facts import ni_disks as ni_disks  # fixture
from test_heal_c2i_live_facts import quiet_security as quiet_security  # fixture
from test_heal_engine_v1530 import E1, E2
from test_heal_store_v1530 import R1, R2

from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_preflight as hpf
from custom_components.openwrt_router.dhcp_health import parse_dns_dependency
from custom_components.openwrt_router.net_rules import Uplink, build_topology

__all__ = ["live"]  # fixture used here

T0 = 1_763_280_000.0


def _tree(links: dict[str, Any], previous: Any = None, now: float = T0) -> Any:
    return build_topology(links, previous, now)


def _edges(topo: Any) -> dict[str, tuple[str, str | None, str | None, bool]]:
    return {
        c: (u.parent, u.port, u.local_port, u.observed) for c, u in topo.uplinks.items()
    }


# --- the tree of the case -----------------------------------------------------------


def test_the_case_tree_places_ap_b_and_ap_c_behind_ap_a() -> None:
    topo = _tree(case.router_links())
    assert _edges(topo) == case.EXPECTED
    assert case.AP_F not in topo.uplinks  # no traces: no place
    assert topo.chain(case.AP_B) == [case.AP_A, case.GW]
    assert topo.behind(case.AP_A) == [case.AP_B, case.AP_C]
    assert topo.behind(case.AP_B) == []
    assert topo.ports_of(case.AP_A) == {"wan", "lan1", "lan3"}


def test_the_case_tree_does_not_depend_on_the_names() -> None:
    """Other keys (sorting differently) give the same tree."""
    ids = {r: f"{9 - i}-{r}" for i, r in enumerate(case.ROUTERS)}
    topo = _tree(case.router_links(ids))
    back = {v: k for k, v in ids.items()}
    renamed = {
        back[c]: (back[p], port, local, seen)
        for c, (p, port, local, seen) in _edges(topo).items()
    }
    assert renamed == case.EXPECTED


def test_the_old_tree_remembered_changes_ap_c_once() -> None:
    """The tree of the release before (``ap-c`` inferred on the gateway,
    ``ap-b`` without a place) as memory: the observed edge replaces it at
    once; later polls keep the same tree (no flapping)."""
    old = {
        case.AP_A: Uplink(case.GW, "lan1", "wan", False, T0 - 60),
        case.AP_C: Uplink(case.GW, "lan1", "wan", False, T0 - 60),
        case.AP_D: Uplink(case.GW, "lan1", "wan", False, T0 - 60),
        case.AP_E: Uplink(case.GW, "lan2", "wan", False, T0 - 60),
    }
    links = case.router_links()
    first = _tree(links, old, T0)
    assert _edges(first) == case.EXPECTED
    later = first
    for i in range(1, 4):
        later = _tree(links, later.uplinks, T0 + 60 * i)
        assert _edges(later) == case.EXPECTED


def _quiet(links: dict[str, Any]) -> dict[str, Any]:
    """ap-a's LLDP list empty (a failed read is cached for one refresh)."""
    out = dict(links)
    out[case.AP_A] = dataclasses.replace(links[case.AP_A], lldp=())
    return out


def test_a_poll_without_ap_a_lldp_keeps_the_tree() -> None:
    """Review P2: ap-a's LLDP list is empty for a while. ap-b keeps its
    remembered edge; ap-c too, although the fresh inference names the
    gateway - an ancestor of its observed parent - so ``behind(ap-a)``
    and Self-Healing's dependants do not drop for those polls."""
    links = case.router_links()
    tree = _tree(links, None, T0)
    quiet = _quiet(links)
    for i in range(1, 11):  # ten polls, one LLDP refresh with an error
        tree = _tree(quiet, tree.uplinks, T0 + 60 * i)
        for child in (case.AP_B, case.AP_C):
            assert tree.uplinks[child].parent == case.AP_A
            assert tree.uplinks[child].remembered
        assert tree.behind(case.AP_A) == [case.AP_B, case.AP_C]
    # LLDP back: observed again
    tree = _tree(links, tree.uplinks, T0 + 660)
    assert _edges(tree) == case.EXPECTED


def test_the_grace_holds_while_ap_a_itself_is_only_remembered() -> None:
    """Review P3a (round 3): in the same poll ap-a's LLDP list is empty and
    ap-a aged out of the gateway's FDB (only its remembered edge is left).
    ap-c still stays on ap-a: the grace looks at ap-a's place after the
    remembered edges filled in."""
    links = case.router_links()
    tree = _tree(links, None, T0)
    quiet = _quiet(links)
    trunk = dict(case.TRUNK[case.GW])
    trunk.pop(case.HOST[case.AP_A])
    quiet[case.GW] = dataclasses.replace(links[case.GW], trunk=trunk)
    tree = _tree(quiet, tree.uplinks, T0 + 60)
    assert tree.uplinks[case.AP_A].parent == case.GW
    assert tree.uplinks[case.AP_A].remembered
    for child in (case.AP_B, case.AP_C):
        assert tree.uplinks[child].parent == case.AP_A
        assert tree.uplinks[child].remembered
    assert tree.behind(case.AP_A) == [case.AP_B, case.AP_C]


def test_a_remembered_lldp_edge_yields_after_its_grace() -> None:
    """After ``TOPOLOGY_LLDP_GRACE`` without LLDP the fresh inference wins
    again (ap-c moved to the gateway for real); ap-b, with no fresh edge,
    keeps its memory up to ``TOPOLOGY_MEMORY``."""
    from custom_components.openwrt_router.const import LLDP_REFRESH_INTERVAL
    from custom_components.openwrt_router.net_rules import TOPOLOGY_LLDP_GRACE

    assert TOPOLOGY_LLDP_GRACE >= 2 * LLDP_REFRESH_INTERVAL
    links = case.router_links()
    tree = _tree(links, None, T0)
    quiet = _quiet(links)
    tree = _tree(quiet, tree.uplinks, T0 + TOPOLOGY_LLDP_GRACE)
    assert tree.uplinks[case.AP_C].parent == case.AP_A
    tree = _tree(quiet, tree.uplinks, T0 + TOPOLOGY_LLDP_GRACE + 60)
    assert tree.uplinks[case.AP_C] == Uplink(
        case.GW, "lan1", "wan", False, T0 + TOPOLOGY_LLDP_GRACE + 60
    )
    assert tree.uplinks[case.AP_B].parent == case.AP_A


def test_a_remembered_lldp_edge_never_beats_another_branch() -> None:
    """A fresh inference that is no ancestor of the remembered parent (ap-c
    now on the gateway's ``lan2``, behind ap-e) wins at once; an inferred
    edge from memory never beats a fresh one either."""
    links = case.router_links()
    tree = _tree(links, None, T0)
    moved = _quiet(links)
    moved[case.GW] = dataclasses.replace(
        links[case.GW], trunk={**case.TRUNK[case.GW], case.HOST[case.AP_C]: "lan2"}
    )
    moved[case.AP_E] = dataclasses.replace(
        links[case.AP_E],
        trunk={**case.TRUNK[case.AP_E], case.HOST[case.AP_C]: "lan1"},
    )
    tree = _tree(moved, tree.uplinks, T0 + 60)
    assert tree.uplinks[case.AP_C] == Uplink(case.AP_E, "lan1", "wan", False, T0 + 60)
    # ap-d (inferred on the gateway) is not kept on a remembered parent
    old = {case.AP_D: Uplink(case.AP_A, "lan2", "wan", False, T0)}
    assert _tree(links, old, T0 + 60).uplinks[case.AP_D].parent == case.GW


# --- the Self-Healing path of ap-b --------------------------------------------------

# ap-b is the router model of ``full_router_kit`` (entry E1, address of the
# c2i test), the gateway is E2; the other APs are entries with a poll that
# carries what NI and the DNS dependants read
OTHERS = (case.AP_A, case.AP_C, case.AP_D, case.AP_E, case.AP_F)
ENTRY = {case.AP_B: E1, case.GW: E2, **{r: f"e-{r}" for r in OTHERS}}
RID = {
    E1: R1,
    E2: R2,
    **{ENTRY[r]: "rtr_" + f"{i + 3}" * 32 for i, r in enumerate(OTHERS)},
}


class Fleet(Live):
    """The c2i world with the seven routers of the case."""

    def as_ap(self) -> Any:
        assert case.HOST[case.AP_B] == AP_ADDR and case.HOST[case.GW] == GW_ADDR
        other = super().as_ap()
        hass = self.world.hass
        self.extra: dict[str, Any] = {}
        for r in OTHERS:
            eid = ENTRY[r]
            entry = FakeEntry(eid, host=case.HOST[r])
            # a real router entry is LOADED; one without a state blocks
            # Self-Healing (docs 18.10)
            entry.state = ConfigEntryState.LOADED
            data = SimpleNamespace(
                last_seen=other.last_seen,
                wan_status={"diag_facts": {"dns_servers": [{"address": GW_ADDR}]}},
                dhcp_dns_servers=frozenset(),
                dhcp_dns_dependency=parse_dns_dependency(AP_UCI_DHCP),
                lldp_neighbors=copy.deepcopy(case.LLDP[r]),
                trunk_port_map=dict(case.TRUNK[r]),
            )
            entry.runtime_data = SimpleNamespace(
                coordinator=SimpleNamespace(data=data, active_dhcp_pool_count=0),
                api=None,
            )
            hass.entries.append(entry)
            self.extra[eid] = data
            self.ni.register(eid)
        self.world.registry.routers.update(RID)
        return other

    def _ap_poll(self, data: Any) -> None:
        """ap-b's poll as in the case; the first time the gateway (the
        router model with WAN up, its trunk map of the case, no LLDP) and
        the other APs go to NI once."""
        if E2 not in self.ni._last_data:
            gw = copy.copy(data)
            gw.lldp_neighbors = []
            gw.trunk_port_map = dict(case.TRUNK[case.GW])
            self.ni.ingest(E2, gw, self.now, host=GW_ADDR, interval=60.0)
            for r in OTHERS:
                eid = ENTRY[r]
                self.ni.ingest(
                    eid, self.extra[eid], self.now, host=case.HOST[r], interval=60.0
                )
        data.wan_status = dict(data.wan_status, wan_found=False, connected=False)
        data.lldp_neighbors = copy.deepcopy(case.LLDP[case.AP_B])
        data.trunk_port_map = dict(case.TRUNK[case.AP_B])
        data.dhcp_leases = {}
        data.dhcp_dns_dependency = parse_dns_dependency(AP_UCI_DHCP)
        self.coordinator._dhcp_pools = []
        self.other.last_seen = data.last_seen
        for extra in self.extra.values():
            extra.last_seen = data.last_seen


@pytest.fixture
def fleet(live: Live, core: list[Any]) -> Fleet:
    live.__class__ = Fleet
    core[0].registry.routers = dict(RID)
    return live  # type: ignore[return-value]


@pytest.mark.usefixtures("quiet_security")
async def test_ap_b_gets_an_approvable_proposal_and_a_clear_preflight(
    fleet: Fleet,
) -> None:
    fleet.as_ap()
    await fleet.diagnostics()
    await dnsmasq_fails(fleet)
    fleet.internet()
    # NI's own tree from the polls
    topo = fleet.ni.topology
    by_entry = {v: k for k, v in ENTRY.items()}
    edges = {
        by_entry[c]: (by_entry[u.parent], u.port, u.local_port, u.observed)
        for c, u in topo.uplinks.items()
    }
    assert edges == case.EXPECTED
    # no maintenance anywhere, Approval for ap-b
    assert fleet.ni.in_maintenance(E1) is False
    engine = fleet.engine
    engine.store.set_settings(
        hm.HealSettings(routers={R1: hm.RouterSettings(mode=hm.HealMode.APPROVAL)})
    )
    [record] = fleet.dns_records()
    before = list(fleet.calls)
    candidate = fleet.candidate()
    assert candidate is not None
    assert candidate.action.action_type == "service.restart"
    assert dict(candidate.action.params) == {"service": "dnsmasq"}
    assert candidate.proposal.playbook_id == "dns_recovery"
    snap, inp, verdict = _verdict(fleet, record)
    pf = snap.preflight_facts
    assert pf.dependants.value == 0 and pf.dependants.known
    assert pf.upstream_hops.value == 2 and pf.upstream_hops.known
    assert pf.related_repairs.known and pf.related_repairs.value == 0
    assert pf.uplink_incidents.value == 0
    assert pf.ni_maintenance.value is False
    assert pf.run_path.value == "approval"
    assert inp.context.service_dependant_routers == 0
    assert inp.context.service_dependant_clients == 0
    assert _blocking(verdict) == set()
    assert verdict.decision.risk.missing == ()
    assert verdict.decision.outcome is hm.DecisionOutcome.REQUIRES_APPROVAL
    assert fleet.calls == before  # the facts are memory only
    # the admin asks for the preflight: the candidate becomes its own
    # record (as ``async_request_preflight`` does), the session check is
    # granted, every check passes but the approval that does not exist yet
    assert engine._close(record, he.SUPERSEDED)
    own = engine._candidate_record(record, candidate)
    assert own is not None and own.state is hm.ActionState.PROPOSED
    engine.router_api = lambda rid: SimpleNamespace(
        async_session_access=AsyncMock(return_value=True)
    )
    facts = await engine._preflight_facts(own)
    assert facts.session_access.value is True
    result = hpf.run_preflight(facts, own.action_type, dict(own.params))
    assert result.blocking == ("approval_valid",), [
        f"{c.check}:{c.reason}" for c in result.checks if c.blocks
    ]
    assert result.check("approval_valid").reason == "no_approval"
    assert he._first_clear(result)
    assert he.WRITE_PATH_RELEASED is True  # acceptance build: latch open


@pytest.mark.usefixtures("quiet_security")
async def test_without_the_fix_ap_b_would_lack_its_context(fleet: Fleet) -> None:
    """The counter-check: with ap-a's LLDP of ap-b gone, ap-b has no place
    and the proposal is ``insufficient_evidence`` (``context_missing``),
    as in the real fleet before the fix."""
    case_lldp = case.LLDP[case.AP_A]
    fleet.as_ap()
    fleet.extra[ENTRY[case.AP_A]].lldp_neighbors = [
        r for r in case_lldp if r.get("management_ip") != case.HOST[case.AP_B]
    ]
    await fleet.diagnostics()
    await dnsmasq_fails(fleet)
    fleet.internet()
    assert E1 not in fleet.ni.topology.uplinks
    [record] = fleet.dns_records()
    snap, _inp, verdict = _verdict(fleet, record)
    assert snap.preflight_facts.dependants.reason == "router_not_in_topology"
    assert snap.preflight_facts.related_repairs.reason == "topology_unknown"
    assert verdict.decision.outcome is hm.DecisionOutcome.INSUFFICIENT_EVIDENCE
    assert "context_missing" in _blocking(verdict)


def test_the_case_keeps_to_documentation_values() -> None:
    """No real address in the case: TEST-NET-1 and locally administered
    MACs only."""
    for host in case.HOST.values():
        assert host.startswith("192.0.2.")
    for mac in case.CHASSIS.values():
        assert int(mac.split(":")[0], 16) & 0x02


# --- the readable view: NI diagnostics ----------------------------------------------

DIAG_IDS = {r: f"entry-{i:02d}" for i, r in enumerate(case.ROUTERS)}


def _intel_with_case() -> Any:
    from test_net_engine import make_hass

    from custom_components.openwrt_router.net_engine import NetIntelligence

    intel = NetIntelligence(make_hass())
    for eid in DIAG_IDS.values():
        intel.register(eid)
    intel._topology = build_topology(case.router_links(DIAG_IDS), None, T0)
    return intel


def test_ni_diagnostics_show_the_tree_without_ids() -> None:
    intel = _intel_with_case()
    block = intel.diagnostics(DIAG_IDS[case.AP_B], T0)["topology"]
    rows = block["routers"]
    assert [r["index"] for r in rows] == list(range(len(case.ROUTERS)))
    index = {r: i for i, r in enumerate(case.ROUTERS)}  # ids sort like the roles
    mine = [r for r in rows if r["this_router"]]
    assert mine == [
        {
            "index": index[case.AP_B],
            "this_router": True,
            "in_topology": True,
            "role": "child",
            "parent": index[case.AP_A],
            "edge": "observed",
            "link": None,
            "depth": 2,
            "behind": 0,
        }
    ]
    by = {r["index"]: r for r in rows}
    assert by[index[case.GW]] | {"this_router": None} == {
        "index": index[case.GW],
        "this_router": None,
        "in_topology": True,
        "role": "gateway",
        "parent": None,
        "edge": None,
        "link": None,
        "depth": 0,
        "behind": 5,
    }
    assert by[index[case.AP_A]]["edge"] == "inferred"
    assert by[index[case.AP_A]]["behind"] == 2
    assert by[index[case.AP_F]] | {"this_router": None} == {
        "index": index[case.AP_F],
        "this_router": None,
        "in_topology": False,
        "role": None,
        "parent": None,
        "edge": None,
        "link": None,
        "depth": None,
        "behind": 0,
    }
    assert block["routers_without_place"] == 1
    assert block["gateways"] == 1
    dump = json.dumps(block)
    for secret in (*DIAG_IDS.values(), *case.HOST.values(), *case.CHASSIS.values()):
        assert secret not in dump
    for role in case.ROUTERS:
        assert f'"{role}"' not in dump


def test_ni_diagnostics_mark_remembered_edges_and_survive_an_empty_tree() -> None:
    intel = _intel_with_case()
    prev = intel._topology.uplinks
    links = case.router_links(DIAG_IDS)
    links[DIAG_IDS[case.AP_A]] = dataclasses.replace(
        links[DIAG_IDS[case.AP_A]], lldp=()
    )
    intel._topology = build_topology(links, prev, T0 + 60)
    rows = intel.diagnostics(DIAG_IDS[case.AP_B], T0 + 60)["topology"]["routers"]
    assert [r["edge"] for r in rows if r["this_router"]] == ["remembered"]
    intel._topology = build_topology({}, None, T0)
    block = intel.diagnostics(DIAG_IDS[case.AP_B], T0)["topology"]
    assert block["routers_without_place"] == len(case.ROUTERS)
    assert block["gateways"] == 0


# --- the readable view: the admin route ``facts`` ------------------------------------

FACTS_URL = "/api/openwrt_router/enterprise/selfhealing/v1/facts"


@pytest.fixture
async def facts_http(fleet: Fleet) -> Any:
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer
    from core_testkit import add_users
    from homeassistant.helpers.http import KEY_HASS
    from test_heal_views_v1530 import Http, _auth_middleware

    from custom_components.openwrt_router import heal_views as hv

    hass = fleet.world.hass
    add_users(hass)
    hass.is_stopping = False
    app = web.Application(middlewares=[_auth_middleware(hass)])
    app[KEY_HASS] = hass
    for view_class in hv.SELF_HEALING_VIEWS:
        view_class().register(hass, app, app.router)
    async with TestClient(TestServer(app)) as client:
        yield Http(client)


async def _fleet_with_incident(fleet: Fleet) -> None:
    fleet.as_ap()
    for r in OTHERS:  # titles the admin sees (role names, no address)
        fleet.world.hass.config_entries.async_get_entry(ENTRY[r]).title = r
    await fleet.engine.async_add_entries(ENTRY[r] for r in OTHERS)
    await fleet.diagnostics()
    await dnsmasq_fails(fleet)
    fleet.internet()


def _secrets() -> list[str]:
    from core_testkit import SECRET

    return [
        SECRET,
        *case.HOST.values(),
        *case.CHASSIS.values(),
        *(f'"{e}"' for e in ENTRY.values()),
    ]


@pytest.mark.usefixtures("quiet_security")
async def test_the_facts_route_shows_place_and_derived_facts(
    fleet: Fleet, facts_http: Any
) -> None:
    from core_testkit import ADMIN_ID

    await _fleet_with_incident(fleet)
    before = list(fleet.calls)
    status, body = await facts_http.get(FACTS_URL, user=ADMIN_ID)
    assert status == 200, body
    assert fleet.calls == before  # memory only: no router call
    assert body["action"] == {"type": "service.restart", "service": "dnsmasq"}
    assert body["topology"] == {
        "loaded": True,
        "routers": 7,
        "routers_without_place": 1,
        "gateways": 1,
        "routers_without_id": 0,
    }
    assert body["fleet"] == {
        "ni_fleet_maintenance": False,
        "self_healing_fleet_paused": False,
    }
    rows = {r["router_id"]: r for r in body["routers"]}
    assert set(rows) == set(RID.values())
    ap_b = rows[R1]
    assert ap_b["topology"] == {
        "known_to_ni": True,
        "in_topology": True,
        "role": "child",
        "parent": {"router_id": RID[ENTRY[case.AP_A]], "name": case.AP_A},
        "edge": "observed",
        "link": None,
        "depth": 2,
        "behind": 0,
    }
    facts = ap_b["facts"]
    assert facts["dependants"] == {"value": 0, "reason": None}
    assert facts["upstream_hops"] == {"value": 2, "reason": None}
    assert facts["related_repairs"] == {"value": 0, "reason": None}
    assert facts["service_dependant_routers"] == {"value": 0, "reason": None}
    assert facts["service_dependant_clients"] == {"value": 0, "reason": None}
    assert facts["management_path_available"] == {
        "value": "pass",
        "reason": "service_restart_keeps_paths",
    }
    assert facts["ni_maintenance"] == {"value": False, "reason": None}
    assert facts["held"] == {"value": False, "reason": None}
    assert facts["component_windows"] == {"value": [], "reason": None}
    assert all(":" in code for code in ap_b["preflight_blocking"])
    # ap-f has no place: unknown with the reason
    ap_f = rows[RID[ENTRY[case.AP_F]]]
    assert ap_f["name"] == case.AP_F
    assert ap_f["topology"]["in_topology"] is False
    assert ap_f["topology"]["parent"] is None
    assert ap_f["facts"]["dependants"] == {
        "value": "unknown",
        "reason": "router_not_in_topology",
    }
    assert ap_f["facts"]["related_repairs"] == {
        "value": "unknown",
        "reason": "topology_unknown",
    }
    # the gateway (a stand-in coordinator without poll times here): its DNS
    # dependants are unknown, with the reason
    gw = rows[R2]
    assert gw["topology"]["role"] == "gateway"
    assert gw["topology"]["behind"] == 5
    assert gw["facts"]["service_dependant_routers"] == {
        "value": "unknown",
        "reason": "poll_not_fresh",
    }
    text = json.dumps(body)
    for secret in _secrets():
        assert secret not in text, secret


@pytest.mark.usefixtures("quiet_security")
@pytest.mark.parametrize(
    "why", ["neighbour_blocks", "dhcp_pool_active", "own_address_unknown"]
)
async def test_the_facts_route_names_why_the_dns_dependants_are_unknown(
    fleet: Fleet, facts_http: Any, why: str
) -> None:
    """Review P3d (round 3): ap-b's DNS dependants turn unknown with the
    reason of ``heal_engine._dns_dependants``, shown by the route: a loaded
    neighbour (ap-a) uses ap-b's address as DNS, ap-b serves a DHCP pool,
    or ap-b's own address is not readable."""
    from core_testkit import ADMIN_ID
    from homeassistant.const import CONF_HOST

    await _fleet_with_incident(fleet)
    if why == "neighbour_blocks":
        fleet.extra[ENTRY[case.AP_A]].wan_status = {
            "diag_facts": {"dns_servers": [{"address": AP_ADDR}]}
        }
    elif why == "dhcp_pool_active":
        fleet.coordinator._dhcp_pools = [{"section": "lan"}]
    else:
        entry = fleet.world.hass.config_entries.async_get_entry(E1)
        entry.data = {**entry.data, CONF_HOST: "not-an-address"}
    status, body = await facts_http.get(
        FACTS_URL, user=ADMIN_ID, params={"router_id": R1}
    )
    assert status == 200, body
    [row] = body["routers"]
    facts = row["facts"]
    assert facts["service_dependant_routers"] == {"value": "unknown", "reason": why}
    assert facts["service_neighbours_unconfirmed"] == {
        "value": "unknown",
        "reason": why,
    }
    assert facts["service_dependant_clients"] == {
        "value": "unknown",
        "reason": "dependant_routers_unknown",
    }


@pytest.mark.usefixtures("quiet_security")
async def test_the_facts_route_is_for_admins_only(
    fleet: Fleet, facts_http: Any
) -> None:
    from core_testkit import ADMIN_ID, USER_ID

    from custom_components.openwrt_router.topology_panel import _PANEL_ACCESS_KEY

    await _fleet_with_incident(fleet)
    status, _ = await facts_http.get(FACTS_URL, user=None)
    assert status == 401
    for panel_open in (False, True):
        fleet.world.hass.data[_PANEL_ACCESS_KEY] = {E1: panel_open}
        status, body = await facts_http.get(FACTS_URL, user=USER_ID)
        assert status == 403 and body["code"] == "authorization_denied"
    status, _ = await facts_http.request("POST", FACTS_URL, user=ADMIN_ID, data="{}")
    assert status == 405
    # strict query: one router, an unknown one, a bad key
    status, body = await facts_http.get(
        FACTS_URL, user=ADMIN_ID, params={"router_id": R1}
    )
    assert status == 200 and [r["router_id"] for r in body["routers"]] == [R1]
    status, body = await facts_http.get(
        FACTS_URL, user=ADMIN_ID, params={"router_id": "rtr_" + "f" * 32}
    )
    assert status == 404 and body["code"] == "unknown_router"
    status, body = await facts_http.get(FACTS_URL, user=ADMIN_ID, params={"x": "1"})
    assert status == 400 and body["details"] == {
        "field": "query",
        "reason": "unknown_key",
    }
    for text in facts_http.texts:
        for secret in _secrets():
            assert secret not in text, secret


@pytest.mark.usefixtures("quiet_security")
async def test_the_facts_route_without_network_intelligence(
    fleet: Fleet, facts_http: Any
) -> None:
    from core_testkit import ADMIN_ID

    await _fleet_with_incident(fleet)
    fleet.ni._loaded = False
    status, body = await facts_http.get(FACTS_URL, user=ADMIN_ID)
    assert status == 200
    assert body["topology"] == {"loaded": False}
    assert body["fleet"]["ni_fleet_maintenance"] == "unknown"
    row = next(r for r in body["routers"] if r["router_id"] == R1)
    assert row["topology"] is None
    assert row["facts"]["dependants"] == {"value": "unknown", "reason": "ni_not_loaded"}


@pytest.mark.usefixtures("quiet_security")
async def test_the_preview_derives_the_dns_dependants_once(fleet: Fleet) -> None:
    """Review P3: one derivation per router (value and reason together)."""
    from unittest.mock import patch

    from custom_components.openwrt_router import heal_preview

    await _fleet_with_incident(fleet)
    real = he._dns_dependants
    calls: list[str] = []

    def counted(hass: Any, rid: str, pf: Any) -> Any:
        calls.append(rid)
        return real(hass, rid, pf)

    with patch.object(he, "_dns_dependants", counted):
        out = heal_preview.router_facts(fleet.world.hass, R1)
    assert calls == [R1]
    assert out["facts"]["service_dependant_routers"] == {"value": 0, "reason": None}
