"""Network Intelligence's router tree from the raw data of the real fleet.

The fleet of ``fleet_real_net_case`` (rebuilt from raw data that was only
read; every value made up). After 1.59.5 the real tree held the gateway
only: Network Intelligence never got a router's address, because the
coordinator listener read ``CONF_HOST`` only from a ``dict`` and a config
entry's data is a ``MappingProxyType``. Without the address no trunk map
entry and no LLDP management IP names a router (the board MACs are empty,
the BSSIDs are in no LLDP record), so no access point got a place.

Covered:

* the listener takes the address from a read-only mapping;
* the tree of the case through the real listener (every router as Home
  Assistant hands it over), and the observed picture without addresses;
* ``ap5`` (after 1.59.6): its own LLDP names ``ap2`` on its way up and ``ap2``'s
  bridge FDB sees its MAC on ``lan2`` (named by the gateway's ARP table,
  ``fleet_trunk_maps``): observed on ``ap2``; without that FDB entry it
  stays inferred on the gateway (no proof of the direction);
* ``ap6`` (after 1.59.6): an observed 802.11s mesh peer edge on ``ap4``;
* the Self-Healing path of ``ap3`` (dnsmasq stopped) with the real Network
  Intelligence, diagnostics module and production decider up to
  ``requires_approval`` and an admin preflight that blocks only on the
  missing approval; the facts route shows ``ap3`` in the tree.

Router names are roles; addresses are documentation values.
"""

from __future__ import annotations

import copy
import dataclasses
from datetime import timedelta
from types import MappingProxyType, SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import fleet_real_net_case as case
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
from test_net_engine import make_hass

from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_preflight as hpf
from custom_components.openwrt_router.dhcp_health import parse_dns_dependency
from custom_components.openwrt_router.net_engine import NetIntelligence
from custom_components.openwrt_router.net_rules import (
    Topology,
    build_topology,
    fleet_trunk_maps,
)

T0 = 1_796_000_000.0


def _edges(topo: Topology) -> dict[str, tuple[str, str | None, str | None, bool]]:
    return {
        c: (u.parent, u.port, u.local_port, u.observed) for c, u in topo.uplinks.items()
    }


# --- the listener -------------------------------------------------------------------


def _poll(router: str) -> SimpleNamespace:
    """One poll of ``router`` with what NI's tree reads."""
    return SimpleNamespace(
        router_info={"mac": "", "hostname": f"router-{router}"},
        ap_interfaces=case.ap_interfaces(router),
        sta_interfaces=[],
        lldp_neighbors=copy.deepcopy(case.LLDP[router]),
        trunk_port_map=dict(case.TRUNK[router]),
        port_fdb_map=dict(case.FDB[router]),
        arp_table=dict(case.ARP[router]),
        mesh_peers=copy.deepcopy(case.MESH.get(router, [])),
    )


def _coordinator(router: str, data: Any) -> SimpleNamespace:
    """What the listener gets: the coordinator with its config entry, whose
    data is read only as in Home Assistant."""
    return SimpleNamespace(
        data=data,
        config_entry=SimpleNamespace(data=case.entry_data(router)),
        update_interval=timedelta(seconds=60),
    )


def _intel() -> NetIntelligence:
    intel = NetIntelligence(make_hass())
    for router in case.ROUTERS:
        intel.register(router)
    intel._wan_gateways.add(case.GW)
    return intel


def test_a_config_entrys_data_is_read_only_in_home_assistant() -> None:
    """The premise of the listener test: Home Assistant wraps the data."""
    from homeassistant.config_entries import ConfigEntry

    entry = ConfigEntry(
        data={"host": case.HOST[case.AP3]},
        discovery_keys=MappingProxyType({}),
        domain="openwrt_router",
        minor_version=1,
        options={},
        source="user",
        subentries_data=None,
        title="ap3",
        unique_id=None,
        version=1,
    )
    assert isinstance(entry.data, MappingProxyType)
    assert not isinstance(entry.data, dict)


def test_the_listener_takes_the_address_from_a_read_only_mapping() -> None:
    intel = _intel()
    intel.async_ingest_coordinator(case.AP3, _coordinator(case.AP3, _poll(case.AP3)))
    assert intel._hosts[case.AP3] == case.HOST[case.AP3]
    assert case.HOST[case.AP3] in intel._identity[case.AP3]
    assert set(case.BSSIDS[case.AP3]) <= intel._identity[case.AP3]


@pytest.mark.parametrize("data", [None, MappingProxyType({}), {"host": 3}])
def test_the_listener_without_an_address(data: Any) -> None:
    """No entry data, no host key or no text: the router is ingested
    without an address (its BSSIDs still name it)."""
    intel = _intel()
    coordinator = _coordinator(case.AP3, _poll(case.AP3))
    coordinator.config_entry = SimpleNamespace(data=data)
    intel.async_ingest_coordinator(case.AP3, coordinator)
    assert case.AP3 in intel._last_data
    assert case.AP3 not in intel._hosts
    assert intel._identity[case.AP3] == frozenset(case.BSSIDS[case.AP3])


def test_the_real_fleet_through_the_listener_gets_its_tree() -> None:
    intel = _intel()
    for router in case.ROUTERS:
        intel.async_ingest_coordinator(router, _coordinator(router, _poll(router)))
    tree = intel._build_topology(T0)
    assert _edges(tree) == case.EXPECTED
    assert tree.uplinks[case.AP6].mesh and not tree.uplinks[case.AP5].mesh
    assert tree.chain(case.AP3) == [case.AP2, case.GW]
    assert tree.chain(case.AP6) == [case.AP4, case.GW]
    assert tree.behind(case.AP2) == [case.AP3, case.AP5, case.AP7]
    assert tree.behind(case.AP4) == [case.AP6]
    assert tree.behind(case.GW) == [
        case.AP2,
        case.AP3,
        case.AP4,
        case.AP5,
        case.AP6,
        case.AP7,
    ]
    assert tree.behind(case.AP3) == []
    rows = intel.topology_rows()
    assert rows[case.AP6]["link"] == "mesh"
    assert rows[case.AP6]["edge"] == "observed"
    assert rows[case.AP5]["link"] is None
    # stable over polls (the remembered edges of the last tree go in)
    for router in case.ROUTERS:
        intel.async_ingest_coordinator(router, _coordinator(router, _poll(router)))
    assert _edges(intel._build_topology(T0 + 60)) == case.EXPECTED


def test_without_addresses_only_the_gateway_has_a_place() -> None:
    """The picture of the real fleet after 1.59.5: no router address in
    NI, so only the gateway is in the tree."""
    intel = _intel()
    for router in case.ROUTERS:
        intel.ingest(router, _poll(router), T0, host=None, interval=60.0)
    tree = intel._build_topology(T0)
    assert tree.gateways == frozenset({case.GW})
    assert tree.uplinks == {}


def test_the_case_tree_does_not_depend_on_the_names() -> None:
    ids = {r: f"entry-{9 - i}" for i, r in enumerate(case.ROUTERS)}
    back = {v: k for k, v in ids.items()}
    edges = _edges(build_topology(case.router_links(ids), None, T0))
    assert {
        back[c]: (back[p], port, local, obs)
        for c, (p, port, local, obs) in edges.items()
    } == case.EXPECTED


# --- ap5 and ap6 (after 1.59.6) -------------------------------------------------------


def test_until_1_59_6_ap5_hung_too_high_and_ap6_had_no_place() -> None:
    """Without the fleet's ARP / FDB join and the mesh peers: ``ap5`` only
    inferred on the gateway, ``ap6`` without a place."""
    tree = build_topology(case.router_links(fleet=False), None, T0)
    assert _edges(tree) == case.EXPECTED_1_59_6
    assert case.AP6 not in tree.uplinks


def test_the_fleet_join_adds_ap5_to_ap2s_trunk_map_only() -> None:
    trunks = {r: link.trunk for r, link in case.router_links().items()}
    assert trunks[case.AP2] == {**case.TRUNK[case.AP2], case.HOST[case.AP5]: "lan2"}
    for r in case.ROUTERS:
        if r != case.AP2:
            assert trunks[r] == case.TRUNK[r], r


def test_ap5_without_its_lldp_hangs_inferred_on_ap2() -> None:
    """``ap2``'s FDB alone gives the inferred edge (step 2); only with
    ``ap5``'s LLDP record of ``ap2`` on its own way up is it observed."""
    links = dict(case.router_links())
    links[case.AP5] = dataclasses.replace(links[case.AP5], lldp=())
    assert _edges(build_topology(links, None, T0))[case.AP5] == (
        case.AP2,
        "lan2",
        "lan1",
        False,
    )


def test_ap5_without_ap2s_fdb_entry_stays_inferred_on_the_gateway() -> None:
    """``ap5``'s LLDP alone is no proof of the direction (``ap2`` and
    ``ap5`` could sit side by side behind the switch on the gateway's
    ``lan1``, which may pass LLDP on; #147, review P1-2)."""
    fdb = {r: dict(m) for r, m in case.FDB.items()}
    del fdb[case.AP2][case.LAN_MAC[case.AP5]]
    links = dict(case.router_links())
    links[case.AP2] = dataclasses.replace(
        links[case.AP2],
        trunk=fleet_trunk_maps(
            case.TRUNK,
            fdb,
            case.ARP,
            {r: case.own_ids(r) for r in case.ROUTERS},
            case.HOST,
        )[case.AP2],
    )
    assert _edges(build_topology(links, None, T0))[case.AP5] == (
        case.GW,
        "lan1",
        "lan1",
        False,
    )


def test_ap5_on_ap2s_own_way_up_is_no_proof() -> None:
    """``ap2``'s FDB shows ``ap5`` on ``wan`` (its own way up): ``ap5`` may
    sit beside or above ``ap2``, never placed below it."""
    links = dict(case.router_links())
    links[case.AP2] = dataclasses.replace(
        links[case.AP2], trunk={**case.TRUNK[case.AP2], case.HOST[case.AP5]: "wan"}
    )
    edge = _edges(build_topology(links, None, T0))[case.AP5]
    assert edge[0] == case.GW and edge[3] is False


def test_ap6_needs_ap4s_own_view_of_the_mesh() -> None:
    """Only ``ap6`` reports the peer: ``ap6`` sees ``ap4`` on its mesh
    interface, but all mesh peers share that one interface - no proof of
    the direction, ``ap6`` stays without a place."""
    links = dict(case.router_links())
    links[case.AP4] = dataclasses.replace(links[case.AP4], mesh=())
    tree = build_topology(links, None, T0)
    assert case.AP6 not in tree.uplinks
    # only ap4 reports it: ap4's own view on a port off its way up
    links = dict(case.router_links())
    links[case.AP6] = dataclasses.replace(links[case.AP6], mesh=())
    edge = build_topology(links, None, T0).uplinks[case.AP6]
    assert (edge.parent, edge.port, edge.observed, edge.mesh) == (
        case.AP4,
        case.MESH_IF,
        True,
        True,
    )


def test_a_mesh_peer_on_the_walking_routers_way_up_is_no_child() -> None:
    """``ap4`` reaches the gateway over its mesh interface (its trunk map
    shows the gateway there): ``ap6`` on that interface may be beside or
    above it, no place."""
    links = dict(case.router_links())
    links[case.AP4] = dataclasses.replace(
        links[case.AP4], trunk={case.HOST[case.GW]: case.MESH_IF}
    )
    links[case.GW] = dataclasses.replace(links[case.GW], trunk={})
    tree = build_topology(links, None, T0)
    assert case.AP6 not in tree.uplinks


def _mesh(links: dict, a: str, b: str) -> None:
    """Make ``a`` and ``b`` established mesh peers (both sides report)."""
    mac = {r: f"02:00:00:00:{i + 1:02x}:e1" for i, r in enumerate(case.ROUTERS)}
    for x, y in ((a, b), (b, a)):
        links[x] = dataclasses.replace(
            links[x],
            ids=links[x].ids | {mac[x]},
            mesh=(
                *links[x].mesh,
                {"ifname": "mesh1", "mac": mac[x], "peers": [mac[y]]},
            ),
        )


def test_mesh_as_a_backup_next_to_a_cable_moves_nobody() -> None:
    """Review P1: ``ap3`` hangs by cable on ``ap2`` and is also a mesh peer
    of ``ap4``; its trunk map shows the gateway on ``wan``. It keeps its
    place under ``ap2``, and ``ap2``'s list stays as it was."""
    links = dict(case.router_links())
    _mesh(links, case.AP3, case.AP4)
    tree = build_topology(links, None, T0)
    assert _edges(tree) == case.EXPECTED
    assert not tree.uplinks[case.AP3].mesh
    fleet = [r for r in case.ROUTERS if r != case.AP4]
    assert case.AP3 not in tree.behind(case.AP4)
    assert tree.unsure_of(case.AP4, fleet) == [
        case.AP2,
        case.AP3,
        case.AP5,
        case.AP7,
    ]


def test_a_gateways_mesh_peer_with_a_cable_stays_where_its_cable_is() -> None:
    """Review P1: the first walk from the gateways took every neighbour;
    ``ap7`` (cable on ``ap2``, way up ``lan1``) as a mesh peer of the
    gateway must not hang on the gateway."""
    links = dict(case.router_links())
    _mesh(links, case.GW, case.AP7)
    tree = build_topology(links, None, T0)
    assert _edges(tree) == case.EXPECTED


def test_a_pure_mesh_node_hangs_on_the_gateway_it_meshes_with() -> None:
    """``ap6`` meshed with the gateway itself: every port of a gateway is
    downstream, ``ap6`` has no other way up."""
    links = dict(case.router_links())
    for r in (case.AP4, case.AP6):
        links[r] = dataclasses.replace(links[r], mesh=())
    _mesh(links, case.GW, case.AP6)
    edge = build_topology(links, None, T0).uplinks[case.AP6]
    assert (edge.parent, edge.port, edge.observed, edge.mesh) == (
        case.GW,
        "mesh1",
        True,
        True,
    )


def test_a_mesh_peer_with_a_router_off_its_mesh_port_is_not_placed() -> None:
    """Review P2: ``ap6``'s trunk map shows the gateway on a cable port:
    it has another way up, the mesh proves no direction."""
    links = dict(case.router_links())
    links[case.AP6] = dataclasses.replace(
        links[case.AP6], trunk={case.HOST[case.GW]: "lan1"}
    )
    tree = build_topology(links, None, T0)
    assert case.AP6 not in tree.uplinks or not tree.uplinks[case.AP6].mesh


def test_a_mesh_node_with_a_child_on_a_cable_still_hangs_on_its_peer() -> None:
    """Re-review P2: ``ap6``'s trunk map shows a router below it on
    ``lan1`` (its own child): that is no other way up, ``ap6`` keeps its
    observed mesh edge on ``ap4``."""
    links = dict(case.router_links())
    links[case.AP6] = dataclasses.replace(
        links[case.AP6], trunk={case.HOST[case.AP7]: "lan1"}
    )
    edge = build_topology(links, None, T0).uplinks[case.AP6]
    assert (edge.parent, edge.observed, edge.mesh) == (case.AP4, True, True)


def test_another_router_on_the_fdb_port_without_word_of_ap5_blocks() -> None:
    """Review P3-2: a router with FDB data on ``ap2``'s ``lan2`` that has
    no entry for ``ap5`` may be nearer: ``ap5`` is not observed on ``ap2``."""
    links = dict(case.router_links())
    links[case.AP2] = dataclasses.replace(
        links[case.AP2], trunk={**links[case.AP2].trunk, case.HOST[case.AP4]: "lan2"}
    )
    edge = build_topology(links, None, T0).uplinks.get(case.AP5)
    assert edge is None or not edge.observed


def test_the_mesh_mac_alone_keeps_the_known_identity() -> None:
    """Review P2-2: a poll without own MACs (AP read failed) keeps the
    known ones; the mesh MAC comes on top."""
    intel = _intel()
    intel.async_ingest_coordinator(case.AP4, _coordinator(case.AP4, _poll(case.AP4)))
    known = intel._identity[case.AP4]
    poll = _poll(case.AP4)
    poll.ap_interfaces = []
    intel.async_ingest_coordinator(case.AP4, _coordinator(case.AP4, poll))
    assert intel._identity[case.AP4] == known
    assert case.MESH_MAC[case.AP4] in known


def test_a_mesh_mac_two_routers_claim_names_nobody() -> None:
    links = dict(case.router_links())
    links[case.AP7] = dataclasses.replace(
        links[case.AP7], ids=links[case.AP7].ids | {case.MESH_MAC[case.AP6]}
    )
    assert case.AP6 not in build_topology(links, None, T0).uplinks


def test_an_lldp_record_of_the_pair_beats_the_mesh_peer() -> None:
    """LLDP over the mesh interface: the pair is an LLDP edge, not mesh."""
    links = dict(case.router_links())
    lldp = {
        "local_interface": case.MESH_IF,
        "chassis_name": "router-ap6",
        "chassis_id": case.CHASSIS[case.AP6],
        "management_ip": case.HOST[case.AP6],
        "port_id": case.MESH_IF,
        "port_descr": None,
        "capabilities": ["bridge", "router", "wlan"],
    }
    links[case.AP4] = dataclasses.replace(links[case.AP4], lldp=(lldp,))
    edge = build_topology(links, None, T0).uplinks[case.AP6]
    assert (edge.parent, edge.observed, edge.mesh) == (case.AP4, True, False)


# --- the Self-Healing path of ap3 ---------------------------------------------------


# ap3 is the router model of ``full_router_kit`` (entry E1, address of the
# c2i test), the gateway is E2; the other APs are entries with a poll that
# carries what NI and the DNS dependants read. Every router but ap3 goes to
# NI through the real listener with read-only entry data.
def _case_topology() -> Topology:
    return build_topology(case.router_links(), None, 1_000.0)


def test_the_count_behind_ap3_is_a_lower_bound_because_of_ap4_ap6() -> None:
    """Master's decision after 1.59.5: ``ap2`` is an observed ancestor of
    ``ap3`` (sure); ``ap5`` and ``ap7`` hang observed below ``ap2`` (sure,
    outside ``ap3``'s subtree). ``ap4`` hangs only inferred on the gateway,
    so it might hang behind ``ap3``; ``ap6`` hangs observed on ``ap4``, but
    if ``ap4`` were behind ``ap3`` so would ``ap6`` be: unsure as long as
    ``ap4``'s edge is (after 1.59.6: ``ap5`` and the missing place of ``ap6`` are
    gone from the list, ``ap4``'s inferred edge keeps ``ap6`` on it)."""
    topo = _case_topology()
    fleet = [r for r in case.ROUTERS if r != case.AP3]
    assert topo.behind(case.AP3) == []
    assert topo.unsure_of(case.AP3, fleet) == [case.AP4, case.AP6]


def test_the_count_behind_ap2_is_a_lower_bound_too() -> None:
    """``ap2`` hangs only inferred on the gateway: its own ancestor is no
    sure path, so ``ap4`` and ``ap6`` (behind ``ap4``) are unsure; ``ap3``,
    ``ap5`` and ``ap7`` are counted (behind it)."""
    topo = _case_topology()
    fleet = [r for r in case.ROUTERS if r != case.AP2]
    assert sorted(topo.behind(case.AP2)) == [case.AP3, case.AP5, case.AP7]
    assert topo.unsure_of(case.AP2, fleet) == [case.AP4, case.AP6]


def test_the_gateway_count_is_sure() -> None:
    """Every router has a place and is behind the gateway (counted): the
    gateway's count is no lower bound any more (after 1.59.6; ``ap6`` was)."""
    topo = _case_topology()
    fleet = [r for r in case.ROUTERS if r != case.GW]
    assert topo.unsure_of(case.GW, fleet) == []


def test_ap4s_count_takes_ap6() -> None:
    """``ap6`` hangs observed behind ``ap4``: counted, not unsure."""
    topo = _case_topology()
    assert topo.behind(case.AP4) == [case.AP6]
    assert case.AP6 not in topo.unsure_of(
        case.AP4, [r for r in case.ROUTERS if r != case.AP4]
    )


def test_a_chain_without_a_gateway_root_trusts_no_root() -> None:
    """Broken data (a cycle, no gateway at the root): only observed
    ancestors are sure, nothing else."""
    from custom_components.openwrt_router.net_rules import Uplink

    topo = Topology(
        uplinks={
            "a": Uplink("b", observed=True),
            "b": Uplink("a", observed=True),
            "c": Uplink("x", observed=False),
        },
        gateways=frozenset(),
    )
    unsure = topo.unsure_of("a", ["a", "b", "c", "x"])
    assert unsure is None or {"c", "x"} <= set(unsure)


def test_another_gateway_is_never_sure() -> None:
    """Review P2-1: a gateway never gets a parent, so a second gateway (a
    cascaded router once seen with a WAN) might hang behind the target;
    only the root of the target's own chain is sure. Routers that climb
    only to that other gateway are unsure as well."""
    from custom_components.openwrt_router.net_rules import Uplink

    topo = Topology(
        uplinks={
            "ap2": Uplink("gw", observed=True),
            "ap3": Uplink("ap2", observed=True),
            "r": Uplink("gw2", observed=True),
        },
        gateways=frozenset({"gw", "gw2"}),
    )
    assert topo.unsure_of("ap3", ["gw", "ap2", "gw2", "r"]) == ["gw2", "r"]
    assert topo.unsure_of("gw", ["ap2", "ap3", "gw2", "r"]) == ["gw2", "r"]
    assert topo.unsure_of("gw2", ["r", "gw", "ap2"]) == ["ap2", "gw"]


def test_a_router_without_a_place_has_no_unsure_list() -> None:
    topo = build_topology(case.router_links(fleet=False), None, 1_000.0)
    assert topo.unsure_of(case.AP6, [case.GW, case.AP3]) is None


def test_observed_all_the_way_up_is_sure() -> None:
    """A router whose whole way up to a gateway (or to an observed ancestor
    of the target) is observed cannot hang behind the target unseen."""
    from custom_components.openwrt_router.net_rules import Uplink

    topo = Topology(
        uplinks={
            "a": Uplink("gw", observed=True),
            "b": Uplink("gw", observed=True),
            "c": Uplink("b", observed=True),
            "d": Uplink("b", observed=False),
            "x": Uplink("a", observed=True),
        },
        gateways=frozenset({"gw"}),
    )
    assert topo.unsure_of("a", ["gw", "b", "c", "x"]) == []
    # an inferred edge anywhere on the way up makes a router unsure
    assert topo.unsure_of("a", ["d"]) == ["d"]
    # a router the tree does not know at all (no place) is unsure
    assert topo.unsure_of("a", ["nowhere"]) == ["nowhere"]
    # behind the target: counted, not unsure
    assert topo.unsure_of("b", ["c", "d"]) == []


OTHERS = (case.AP2, case.AP4, case.AP5, case.AP6, case.AP7)
ENTRY = {case.AP3: E1, case.GW: E2, **{r: f"e-{r}" for r in OTHERS}}
RID = {
    E1: R1,
    E2: R2,
    **{ENTRY[r]: "rtr_" + f"{i + 3}" * 32 for i, r in enumerate(OTHERS)},
}


class Fleet(Live):
    """The c2i world with the seven routers of the real fleet."""

    def as_ap(self) -> Any:
        assert case.HOST[case.AP3] == AP_ADDR and case.HOST[case.GW] == GW_ADDR
        other = super().as_ap()
        hass = self.world.hass
        self.extra: dict[str, Any] = {}
        for r in OTHERS:
            eid = ENTRY[r]
            entry = FakeEntry(eid, host=case.HOST[r])
            entry.state = ConfigEntryState.LOADED
            data = SimpleNamespace(
                **vars(_poll(r)),
                last_seen=other.last_seen,
                wan_status={"diag_facts": {"dns_servers": [{"address": GW_ADDR}]}},
                dhcp_dns_servers=frozenset(),
                dhcp_dns_dependency=parse_dns_dependency(AP_UCI_DHCP),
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
        """ap3's poll as in the case; the first time the gateway (the router
        model with WAN up and the case's trunk map and LLDP) and the other
        APs go to NI through the listener."""
        if E2 not in self.ni._last_data:
            gw = copy.copy(data)
            gw.lldp_neighbors = copy.deepcopy(case.LLDP[case.GW])
            gw.trunk_port_map = dict(case.TRUNK[case.GW])
            gw.port_fdb_map = dict(case.FDB[case.GW])
            gw.arp_table = dict(case.ARP[case.GW])
            gw.mesh_peers = []
            self.ni.async_ingest_coordinator(E2, _coordinator(case.GW, gw))
            for r in OTHERS:
                eid = ENTRY[r]
                self.ni.async_ingest_coordinator(eid, _coordinator(r, self.extra[eid]))
        data.wan_status = dict(data.wan_status, wan_found=False, connected=False)
        data.lldp_neighbors = copy.deepcopy(case.LLDP[case.AP3])
        data.trunk_port_map = dict(case.TRUNK[case.AP3])
        data.port_fdb_map = dict(case.FDB[case.AP3])
        data.arp_table = dict(case.ARP[case.AP3])
        data.mesh_peers = []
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
async def test_ap3_gets_an_approvable_proposal_and_a_clear_preflight(
    fleet: Fleet,
) -> None:
    fleet.as_ap()
    await fleet.diagnostics()
    await dnsmasq_fails(fleet)
    fleet.internet()
    topo = fleet.ni.topology
    by_entry = {v: k for k, v in ENTRY.items()}
    edges = {
        by_entry[c]: (by_entry[u.parent], u.port, u.local_port, u.observed)
        for c, u in topo.uplinks.items()
    }
    assert edges == case.EXPECTED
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
    snap, inp, verdict = _verdict(fleet, record)
    pf = snap.preflight_facts
    assert pf.dependants.value == 0 and pf.dependants.known
    # master's decision after 1.59.5: a lower bound; after 1.59.6: ap5 is sure
    # (observed on ap2), ap6 hangs on ap4, whose edge is only inferred
    unsure = _tokens(case.AP4, case.AP6)
    assert pf.dependants_unconfirmed.value == unsure
    assert inp.context.dependants == 0
    assert inp.context.dependants_unconfirmed == 2
    assert "dependants_lower_bound" in verdict.decision.risk.reasons
    assert verdict.decision.risk.risk_class > hm.AUTO_HEAL_MAX_RISK
    assert verdict.decision.impact["dependants_unconfirmed"] == 2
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
    assert engine._close(record, he.SUPERSEDED)
    own = engine._candidate_record(record, candidate)
    assert own is not None and own.state is hm.ActionState.PROPOSED
    # the approval dialog: one box per router, by name, "placement" only
    assert engine.neighbours_to_confirm(own) == frozenset(unsure)
    rows = engine.routers_to_confirm(own)
    assert [(t, e.entry_id, r) for t, e, r in rows] == sorted(
        (hpf.neighbour_token(ENTRY[x]), ENTRY[x], ("placement",))
        for x in (case.AP4, case.AP6)
    )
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
    assert he.WRITE_PATH_RELEASED is True  # acceptance build: latch open


def _tokens(*routers: str) -> tuple[str, ...]:
    return tuple(sorted(hpf.neighbour_token(ENTRY[r]) for r in routers))


@pytest.mark.usefixtures("quiet_security")
async def test_the_confirmed_set_binds_the_call_to_the_tree(fleet: Fleet) -> None:
    """The set confirmed with the approval holds the call: a router that
    gets a sure place (or loses it) before the call stops it
    (``neighbours_changed``), at the gate right before the call as at the
    last preflight; exactly the set lets it go on."""
    fleet.as_ap()
    await fleet.diagnostics()
    await dnsmasq_fails(fleet)
    fleet.internet()
    engine = fleet.engine
    engine.store.set_settings(
        hm.HealSettings(routers={R1: hm.RouterSettings(mode=hm.HealMode.APPROVAL)})
    )
    [incident_record] = fleet.dns_records()
    candidate = fleet.candidate()
    assert candidate is not None
    assert engine._close(incident_record, he.SUPERSEDED)
    record = engine._candidate_record(incident_record, candidate)
    assert record is not None and record.action_type == "service.restart"
    unsure = _tokens(case.AP4, case.AP6)

    def approved(tokens: tuple[str, ...]) -> Any:
        return dataclasses.replace(
            record,
            approval=dataclasses.replace(
                record.approval, neighbours_confirmed=tuple(sorted(tokens))
            ),
        )

    assert engine._neighbour_gate(approved(unsure)) is None
    assert not engine._neighbours_changed(approved(unsure))
    for wrong in ((), unsure[:1], (*unsure, hpf.neighbour_token(ENTRY[case.AP7]))):
        assert engine._neighbour_gate(approved(wrong)) == he.NEIGHBOURS_CHANGED
        assert engine._neighbours_changed(approved(wrong))
    # ap6 gets a sure place after the approval (ap4 observed): another set
    real = engine._placement_tokens
    engine._placement_tokens = lambda e: tuple(
        t for t in (real(e) or ()) if t != hpf.neighbour_token(ENTRY[case.AP6])
    )
    assert engine._neighbour_gate(approved(unsure)) == he.NEIGHBOURS_CHANGED
    # the tree not readable: never a call
    engine._placement_tokens = lambda e: None
    assert engine._neighbour_gate(approved(unsure)) == he.NEIGHBOURS_CHANGED
    assert engine.neighbours_to_confirm(record) is None


@pytest.mark.usefixtures("quiet_security")
async def test_ap2_counts_ap3_and_ap7_behind_it(fleet: Fleet) -> None:
    """``ap2``'s dependants in the live world: ``ap3``, ``ap5`` and ``ap7``
    (after 1.59.6: ``ap5`` on ``ap2``'s ``lan2``, see the case)."""
    fleet.as_ap()
    await fleet.diagnostics()
    await dnsmasq_fails(fleet)
    topo = fleet.ni.topology
    assert sorted(topo.behind(ENTRY[case.AP2])) == sorted(
        ENTRY[r] for r in (case.AP3, case.AP5, case.AP7)
    )
    assert topo.uplinks[ENTRY[case.AP6]].parent == ENTRY[case.AP4]
    # a lower bound: ap4 (inferred) and ap6 (behind ap4) might be behind
    fleet_ids = he.neighbour_entry_ids(fleet.world.hass, ENTRY[case.AP2])
    assert hpf.placement_tokens(topo, ENTRY[case.AP2], fleet_ids) == _tokens(
        case.AP4, case.AP6
    )


def test_the_case_keeps_to_documentation_values() -> None:
    """No real address in the case: documentation networks and locally
    administered MACs only."""
    for host in case.HOST.values():
        assert host.startswith("192.0.2.")
    for trunk in case.TRUNK.values():
        assert all(ip.startswith("192.0.2.") for ip in trunk)
    assert case.UPSTREAM_BOX.startswith("198.51.100.")
    macs = [
        *case.CHASSIS.values(),
        *(m for pair in case.BSSIDS.values() for m in pair),
        case.UPSTREAM_CHASSIS,
        *case.NAMELESS,
        *case.LAN_MAC.values(),
        *case.MESH_MAC.values(),
    ]
    for mac in macs:
        assert int(mac.split(":")[0], 16) & 0x02


# --- the facts route: what an admin checks after the release ------------------------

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


@pytest.mark.usefixtures("quiet_security")
async def test_the_facts_route_shows_ap3_behind_ap2(
    fleet: Fleet, facts_http: Any
) -> None:
    from core_testkit import ADMIN_ID

    fleet.as_ap()
    for r in OTHERS:  # titles the admin sees (role names, no address)
        fleet.world.hass.config_entries.async_get_entry(ENTRY[r]).title = r
    await fleet.engine.async_add_entries(ENTRY[r] for r in OTHERS)
    await fleet.diagnostics()
    await dnsmasq_fails(fleet)
    fleet.internet()
    status, body = await facts_http.get(f"{FACTS_URL}?router_id={R1}", user=ADMIN_ID)
    assert status == 200, body
    assert body["topology"]["routers_without_place"] == 0  # 1.59.6: ap6
    [ap3] = body["routers"]
    assert ap3["topology"] == {
        "known_to_ni": True,
        "in_topology": True,
        "role": "child",
        "parent": {"router_id": RID[ENTRY[case.AP2]], "name": case.AP2},
        "edge": "observed",
        "link": None,
        "depth": 2,
        "behind": 0,
    }
    facts = ap3["facts"]
    assert facts["dependants"] == {"value": 0, "reason": None}
    assert facts["dependants_sure"] == {"value": False, "reason": None}
    assert facts["dependants_unconfirmed"] == {
        "value": [
            {"token": t, "name": n}
            for t, n in sorted(
                (hpf.neighbour_token(ENTRY[r]), r) for r in (case.AP4, case.AP6)
            )
        ],
        "reason": None,
    }
    assert facts["upstream_hops"] == {"value": 2, "reason": None}
    assert facts["related_repairs"] == {"value": 0, "reason": None}
    assert facts["management_path_available"] == {
        "value": "pass",
        "reason": "service_restart_keeps_paths",
    }
    text = str(body)
    for secret in (*case.HOST.values(), *case.CHASSIS.values()):
        assert secret not in text


# --- the lower bound in the policy and the preflight (docs 18.12) ----------------


def test_the_policy_names_a_lower_bound_and_never_lowers_the_risk() -> None:
    from custom_components.openwrt_router import heal_catalog as hc
    from custom_components.openwrt_router import heal_policy as hp

    va = hc.validate("service.restart", {"service": "dnsmasq"})
    base = hp.RiskContext(dependants=0, dependants_unconfirmed=0)
    plain = hp.classify_risk(va, base)
    raised = hp.classify_risk(va, dataclasses.replace(base, dependants_unconfirmed=3))
    assert "dependants_lower_bound" not in plain.reasons
    assert "dependants_lower_bound" in raised.reasons
    assert raised.risk_class >= hm.RiskClass.MEDIUM
    assert raised.risk_class > hm.AUTO_HEAL_MAX_RISK  # never without a person
    assert hp.REASON_TEXT_DE["dependants_lower_bound"]
    # an action that does not need the count is not raised by it
    radio = hc.validate("wifi.radio_restart", {"radio": "radio0"})
    other = hp.classify_risk(
        radio, hp.RiskContext(dependants_unconfirmed=3, target_carries_dependants=False)
    )
    assert "dependants_lower_bound" not in other.reasons


@pytest.mark.parametrize("bad", [-1, True, 1.5, "1"])
def test_the_lower_bound_count_is_validated(bad: Any) -> None:
    from custom_components.openwrt_router import heal_policy as hp

    with pytest.raises(hp.PolicyError):
        hp.RiskContext(dependants_unconfirmed=bad)


def test_a_lower_bound_of_zero_is_no_sure_zero() -> None:
    """The context reads 0 routers behind as "carries none" only while no
    router might hang behind unseen; an unknown list leaves the count
    unknown (``context_missing``, never "none")."""
    from test_heal_preflight_v1530 import facts

    token = hpf.neighbour_token("e-ap6")
    sure = hpf.risk_context_for(facts(), "wifi.radio_restart", {"radio": "radio0"})
    assert sure.target_carries_dependants is False
    bound = hpf.risk_context_for(
        facts(dependants_unconfirmed=(token,)),
        "wifi.radio_restart",
        {"radio": "radio0"},
    )
    assert bound.target_carries_dependants is None
    assert bound.dependants_unconfirmed == 1
    unknown = hpf.risk_context_for(
        facts(dependants_unconfirmed=hpf.unknown("placement_unknown", "test")),
        "service.restart",
        {"service": "dnsmasq"},
    )
    assert unknown.dependants is None and unknown.dependants_unconfirmed is None
    result = hpf.run_preflight(
        facts(dependants_unconfirmed=(token,)),
        "wifi.radio_restart",
        {"radio": "radio0"},
    )
    assert result.check("management_path_available").reason != "radio_carries_no_path"


def test_the_fingerprint_binds_the_unsure_routers() -> None:
    """An empty list keeps every earlier fingerprint; a list or an unknown
    one is another state."""
    from test_heal_preflight_v1530 import facts

    def fp(**over: Any) -> str:
        return hpf.state_fingerprint(facts(**over))

    token = hpf.neighbour_token("e-ap6")
    without = facts()
    assert hpf.state_fingerprint(without) == fp(dependants_unconfirmed=())
    assert fp(dependants_unconfirmed=(token,)) != fp()
    assert fp(dependants_unconfirmed=hpf.unknown("x", "test")) != fp()
