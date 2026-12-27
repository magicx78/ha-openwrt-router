"""1.59.3: the managed switch gets its gateway edge from both MAC tables.

The owner's case (``tests/switch_gateway_case.py``): the switch never talks to
the gateway, so its own MAC and IP are missing from the gateway's FDB and ARP
table and 1.57.0-1.59.2 drew no edge at all ("Anschluss unbekannt"). Its MAC
table still puts the gateway at port 2, and the nine end devices it learns
on other ports all stand on gateway ``lan3``. That agreement gives an
``inferred`` gateway edge lan3 <-> port 2; nothing behind the switch moves.
"""

from __future__ import annotations

import copy
from typing import Any

from custom_components.openwrt_router import topology_switch as ts
from tests import switch_gateway_case as case

GW_EDGE = f"{case.GW}--switch--{case.SID}"


def by_id(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {i["id"]: i for i in items}


def sw_attrs(result: Any) -> dict[str, Any]:
    return by_id(result.nodes)[case.SID]["attributes"]


def run(**switch_kw: Any) -> Any:
    return case.run(ts, **switch_kw)


def run_with(fdb: dict[str, str] | None = None, **switch_kw: Any) -> Any:
    kw = case.kwargs(**switch_kw)
    if fdb is not None:
        kw["gateway_fdb"] = fdb
    return ts.build_switch_topology(case.nodes(), case.edges(), **kw)


def test_real_case_gets_the_gateway_edge_lan3_port2() -> None:
    result = run()
    edge = by_id(result.edges)[GW_EDGE]
    assert (edge["from"], edge["to"]) == (case.GW, case.SID)
    a = edge["attributes"]
    assert a["gateway_port"] == case.GATEWAY_PORT
    assert a["switch_port"] == case.SWITCH_UPLINK
    assert a["switch_port_provenance"] == "observed"
    # honest provenance: derived from two tables, not the switch seen itself
    assert a["provenance"] == "inferred" and edge["inferred"] is True
    assert a["detection_method"] == "switch_fdb_devices"
    assert a["evidence_mac_count"] == len(case.DEVICES)
    assert a["conflict"] is None
    attrs = sw_attrs(result)
    assert attrs["gateway_port"] == case.GATEWAY_PORT
    assert attrs["uplink"]["switch_port"] == case.SWITCH_UPLINK
    assert attrs["uplink"]["provenance"] == "inferred"
    assert attrs["uplink_if_index"] == case.SWITCH_UPLINK
    assert attrs["hints"] == []


def test_nothing_behind_the_switch_is_moved() -> None:
    result = run()
    assert result.removed_edge_ids == () and result.removed_node_ids == ()
    others = [e for e in result.edges if e["id"] != GW_EDGE]
    assert others == case.edges()  # every router keeps its own uplink
    assert sw_attrs(result)["ap_count"] == 0


def test_owner_entry_keeps_precedence() -> None:
    same = by_id(run(gateway_port="lan3").edges)[GW_EDGE]["attributes"]
    assert (same["provenance"], same["detection_method"]) == ("configured", "manual")
    assert same["conflict"] is None
    other = by_id(run(gateway_port="lan4").edges)[GW_EDGE]["attributes"]
    assert (other["provenance"], other["gateway_port"]) == ("configured", "lan4")
    assert other["conflict"] == [
        {
            "reason": "derived_gateway_port_differs",
            "derived": "lan3",
            "configured": "lan4",
        }
    ]


def test_entered_link_without_gateway_port_gets_the_derived_one() -> None:
    """Only the switch port is entered: the MAC tables add the gateway port."""
    result = run(port_map={case.GW: case.SWITCH_UPLINK})
    a = by_id(result.edges)[GW_EDGE]["attributes"]
    assert (a["provenance"], a["gateway_port"]) == ("configured", "lan3")
    assert a["gateway_port_provenance"] == "inferred"
    assert a["evidence_mac_count"] == len(case.DEVICES)
    assert a["conflict"] is None
    # a derived port moves nothing behind the switch
    assert result.removed_edge_ids == () and result.removed_node_ids == ()
    entered = run(port_map={case.GW: case.SWITCH_UPLINK}, gateway_port="lan3")
    assert (
        "gateway_port_provenance" not in by_id(entered.edges)[GW_EDGE]["attributes"]
    )


def test_switch_that_learns_the_other_ones_mac_is_on_top() -> None:
    """Equal shares, but the first switch sees the second one's own MAC."""
    kw = case.kwargs()
    first = kw["switches"][0]
    second = _second_switch()
    first["fdb"] = {
        m: i for m, i in first["fdb"].items() if i == case.SWITCH_UPLINK
    } | {DEV2[0]: 5, DEV2[1]: 5, SW2_MAC: 5}
    kw["switches"].append(second)
    kw["gateway_fdb"] |= {DEV2[0]: "lan3", DEV2[1]: "lan3"}
    result = ts.build_switch_topology(case.nodes(), case.edges(), **kw)
    ids = by_id(result.edges)
    assert GW_EDGE in ids and f"{case.GW}--switch--{SID2}" not in ids
    [hint] = by_id(result.nodes)[SID2]["attributes"]["hints"]
    assert hint["via"] == "switch" and "order_unknown" not in hint


def test_switch_seen_by_the_gateway_stays_observed() -> None:
    fdb = case.gateway_fdb() | {case.SW_MAC: "lan3"}
    a = by_id(run_with(fdb=fdb).edges)[GW_EDGE]["attributes"]
    assert (a["provenance"], a["detection_method"]) == ("observed", "fdb")
    assert "evidence_mac_count" not in a


def test_devices_on_two_gateway_ports_give_no_edge_but_a_hint() -> None:
    fdb = case.gateway_fdb() | {case.DEVICES[0]: "lan1"}
    result = run_with(fdb=fdb)
    assert GW_EDGE not in by_id(result.edges)
    attrs = sw_attrs(result)
    assert attrs["gateway_port"] is None and attrs["uplink"] is None
    assert attrs["hints"] == [
        {
            "reason": "gateway_port_ambiguous",
            "gateway_ports": ["lan1", "lan3"],
            "uplink": case.SWITCH_UPLINK,
        }
    ]


def test_a_single_device_is_no_evidence() -> None:
    fdb = {
        mac: port
        for mac, port in case.gateway_fdb().items()
        if mac not in case.DEVICES[1:]
    }
    result = run_with(fdb=fdb)
    assert GW_EDGE not in by_id(result.edges)
    assert sw_attrs(result)["hints"] == [
        {"reason": "gateway_port_unknown", "uplink": case.SWITCH_UPLINK, "mac_count": 1}
    ]


def test_no_device_on_the_gateway_says_so() -> None:
    fdb = {m: p for m, p in case.gateway_fdb().items() if m not in case.DEVICES}
    result = run_with(fdb=fdb)
    assert GW_EDGE not in by_id(result.edges)
    assert sw_attrs(result)["hints"] == [
        {"reason": "gateway_port_unknown", "uplink": case.SWITCH_UPLINK, "mac_count": 0}
    ]


def test_without_switch_mac_table_output_is_unchanged() -> None:
    result = run(fdb=False)
    assert GW_EDGE not in by_id(result.edges)
    attrs = sw_attrs(result)
    assert attrs["gateway_port"] is None and "hints" not in attrs
    assert result.edges == case.edges()


def test_unknown_uplink_port_derives_nothing() -> None:
    kw = case.kwargs()
    sw = kw["switches"][0]
    # the switch has not learned the gateway: its uplink port is unknown
    sw["fdb"] = {m: i for m, i in sw["fdb"].items() if m not in (case.GW, case.GW_LAN)}
    result = ts.build_switch_topology(case.nodes(), copy.deepcopy(case.edges()), **kw)
    assert GW_EDGE not in by_id(result.edges)
    assert sw_attrs(result)["uplink_if_index"] is None


def test_derived_anchor_does_not_pull_a_router_behind_the_switch() -> None:
    """A router the gateway table alone puts on lan3 keeps its gateway edge."""
    nodes = case.nodes()
    extra = "aa:00:00:00:07:01"
    nodes.append(case.router(extra, "ap", {"wan": 1000}))
    edges = case.edges()
    edges.append(
        case._edge(
            case.GW,
            extra,
            "lan_uplink",
            {"link_type": "lan", "detection_method": "arp_port"}
            | {"gateway_port": "lan3", "ap_port": "wan"},
        )
    )
    result = ts.build_switch_topology(nodes, edges, **case.kwargs())
    ids = by_id(result.edges)
    assert GW_EDGE in ids
    assert f"{case.GW}--uplink--{extra}" in ids
    assert f"{case.SID}--trunk--{extra}" not in ids


def test_result_does_not_depend_on_table_order() -> None:
    kw = case.kwargs()
    kw["gateway_fdb"] = dict(reversed(list(kw["gateway_fdb"].items())))
    sw = kw["switches"][0]
    sw["fdb"] = dict(reversed(list(sw["fdb"].items())))
    result = ts.build_switch_topology(case.nodes(), case.edges(), **kw)
    assert result == run()


# --- review 1.59.3: cascades, a router between, ambiguous observation ---------------

SW2_MAC = "02:5a:00:00:00:02"
SID2 = "switch:managed:sw2"
DEV2 = ("02:00:00:00:d2:01", "02:00:00:00:d2:02")
EXTRA = "aa:00:00:00:07:01"


def _second_switch() -> dict[str, Any]:
    """A switch behind port 5 of the first one, its devices on ports 3/4."""
    item = case.switch_item()
    snap = item["snapshot"]
    snap["entry_id"], snap["host"] = "sw2", "192.0.2.11"
    snap["device"] = {**snap["device"], "bridge_mac": SW2_MAC}
    item["fdb"] = {
        **{m: 1 for m in (case.GW, case.GW_LAN, *case.ROUTERS[1:])},
        DEV2[0]: 3,
        DEV2[1]: 4,
    }
    return item


def _cascade(extra_router: bool = True) -> Any:
    kw = case.kwargs()
    first = kw["switches"][0]
    first["fdb"] |= {SW2_MAC: 5, DEV2[0]: 5, DEV2[1]: 5}
    kw["switches"].append(_second_switch())
    kw["gateway_fdb"] |= {case.SW_MAC: "lan3", DEV2[0]: "lan3", DEV2[1]: "lan3"}
    nodes, edges = case.nodes(), case.edges()
    if extra_router:
        nodes.append(case.router(EXTRA, "ap", {"wan": 1000}))
        edges.append(
            case._edge(
                case.GW,
                EXTRA,
                "lan_uplink",
                {"link_type": "lan", "detection_method": "arp_port"}
                | {"gateway_port": "lan3", "ap_port": "wan"},
            )
        )
    return ts.build_switch_topology(nodes, edges, **kw)


def test_cascade_second_switch_gets_no_direct_gateway_edge() -> None:
    result = _cascade()
    ids = by_id(result.edges)
    assert ids[GW_EDGE]["attributes"]["provenance"] == "observed"
    assert f"{case.GW}--switch--{SID2}" not in ids
    hints = by_id(result.nodes)[SID2]["attributes"]["hints"]
    assert hints == [
        {
            "reason": "gateway_not_direct",
            "via": "switch",
            "gateway_port": "lan3",
            "uplink": 1,
        }
    ]


def test_derived_switch_does_not_take_the_seen_switchs_port() -> None:
    """The switch seen on lan3 still takes the router the gateway puts there."""
    ids = by_id(_cascade().edges)
    assert f"{case.SID}--trunk--{EXTRA}" in ids
    assert f"{case.GW}--uplink--{EXTRA}" not in ids


def test_switch_behind_a_router_is_not_hung_on_the_gateway() -> None:
    """Devices on gateway lan1, where AP_C (at the switch's uplink) stands too."""
    fdb = case.gateway_fdb() | dict.fromkeys(case.DEVICES, "lan1")
    result = run_with(fdb=fdb)
    assert GW_EDGE not in by_id(result.edges)
    assert sw_attrs(result)["hints"] == [
        {
            "reason": "gateway_not_direct",
            "via": "router",
            "gateway_port": "lan1",
            "uplink": case.SWITCH_UPLINK,
        }
    ]


def test_switch_seen_on_two_ports_names_those_ports() -> None:
    kw = case.kwargs()
    kw["gateway_fdb"] |= {case.SW_MAC: "lan1"}
    kw["gateway_trunk_map"] |= {case.SW_HOST: "lan3"}
    result = ts.build_switch_topology(case.nodes(), case.edges(), **kw)
    assert GW_EDGE not in by_id(result.edges)
    assert sw_attrs(result)["hints"] == [
        {
            "reason": "gateway_port_ambiguous",
            "gateway_ports": ["lan1", "lan3"],
            "uplink": case.SWITCH_UPLINK,
        }
    ]


def test_cascade_of_two_derived_switches_keeps_the_upper_edge() -> None:
    """Neither switch talks to the gateway: the upper one keeps its edge."""
    kw = case.kwargs()
    first = kw["switches"][0]
    # the upper switch learns the lower one's devices at port 5, not its MAC
    first["fdb"] |= {DEV2[0]: 5, DEV2[1]: 5}
    kw["switches"].append(_second_switch())
    kw["gateway_fdb"] |= {DEV2[0]: "lan3", DEV2[1]: "lan3"}
    result = ts.build_switch_topology(case.nodes(), case.edges(), **kw)
    ids = by_id(result.edges)
    upper = ids[GW_EDGE]["attributes"]
    assert (upper["provenance"], upper["gateway_port"]) == ("inferred", "lan3")
    assert f"{case.GW}--switch--{SID2}" not in ids
    assert by_id(result.nodes)[SID2]["attributes"]["hints"] == [
        {
            "reason": "gateway_not_direct",
            "via": "switch",
            "gateway_port": "lan3",
            "uplink": 1,
        }
    ]
    assert sw_attrs(result)["hints"] == []
    # same result whatever order the switches come in
    kw["switches"].reverse()
    assert ts.build_switch_topology(case.nodes(), case.edges(), **kw) == result


def test_tie_of_two_derived_switches_gives_neither_a_direct_edge() -> None:
    """The upper switch has no devices of its own: which one is on top is unknown."""
    kw = case.kwargs()
    first = kw["switches"][0]
    first["fdb"] = {
        m: i for m, i in first["fdb"].items() if i == case.SWITCH_UPLINK
    } | {DEV2[0]: 5, DEV2[1]: 5}
    kw["switches"].append(_second_switch())
    kw["gateway_fdb"] |= {DEV2[0]: "lan3", DEV2[1]: "lan3"}
    result = ts.build_switch_topology(case.nodes(), case.edges(), **kw)
    ids = by_id(result.edges)
    assert GW_EDGE not in ids and f"{case.GW}--switch--{SID2}" not in ids
    for sid in (case.SID, SID2):
        hints = by_id(result.nodes)[sid]["attributes"]["hints"]
        assert [(h["reason"], h["via"]) for h in hints] == [
            ("gateway_not_direct", "switch")
        ]
        assert hints[0]["order_unknown"] is True


def test_one_stale_shared_device_does_not_block() -> None:
    """A single device a neighbour learned downstream is no cascade evidence."""
    kw = case.kwargs()
    other = _second_switch()
    other["fdb"] |= {case.DEVICES[0]: 3}
    kw["switches"].append(other)
    kw["gateway_fdb"] |= {DEV2[0]: "lan2", DEV2[1]: "lan2"}
    result = ts.build_switch_topology(case.nodes(), case.edges(), **kw)
    assert by_id(result.edges)[GW_EDGE]["attributes"]["gateway_port"] == "lan3"
