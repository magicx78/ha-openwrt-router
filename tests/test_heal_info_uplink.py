"""Self-Healing: an info incident on an uplink router does not block.

The second acceptance run of 2026-12-07 never reached the approval: about
five seconds before the first preflight of the dnsmasq restart on ``ap3``
Network Intelligence opened ``wifi_weak_clients`` (severity info) on
``ap2`` again, and ``no_critical_state`` failed with
``incident_on_uplink``. Such incidents open all the time in a real
network, so Self-Healing would almost never run.

The rule (``heal_preflight.uplink_incident_blocks``):

* an incident of a type in ``UPLINK_INFO_IGNORABLE_TYPES`` with severity
  info is ignored - shown in the facts route (``uplink_incidents_ignored``,
  ``type|router_id``) and as the pass reason ``uplink_info_ignored``, never
  bound into the fingerprint;
* warning and critical block as before;
* a type of the management path (``UPLINK_PATH_INCIDENT_TYPES``) blocks
  whatever its severity; an unknown type or severity blocks (fail-closed);
* one device that keeps reconnecting (``wifi_reconnect_storm`` of one client,
  not critical) does not block while the way up is proven to be cable.

Also covered: a blocked first preflight keeps its checks in the record, so
the tab can say why it was cancelled.

Router names are roles; addresses are documentation values.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import fleet_real_net_case as case
import pytest
from test_heal_c2i_live_facts import core as core  # fixture
from test_heal_c2i_live_facts import disk as disk  # fixture
from test_heal_c2i_live_facts import disks as disks  # fixture
from test_heal_c2i_live_facts import dnsmasq_fails
from test_heal_c2i_live_facts import live as live  # fixture
from test_heal_c2i_live_facts import ni_disks as ni_disks  # fixture
from test_heal_c2i_live_facts import quiet_security as quiet_security  # fixture
from test_heal_store_v1530 import R1
from test_ni_topology_real_net import ENTRY, FACTS_URL, OTHERS, RID, Fleet
from test_ni_topology_real_net import facts_http as facts_http  # fixture
from test_ni_topology_real_net import fleet as fleet  # fixture

from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_preflight as hpf
from custom_components.openwrt_router.net_events import Scope, Severity
from custom_components.openwrt_router.net_rules import (
    DEFAULT_SETTINGS,
    DIAG_CHANGE_TYPES,
    Evidence,
)

AP2 = ENTRY[case.AP2]
AP2_RID = RID[AP2]

# --- the classification -----------------------------------------------------------


def _ni_types() -> set[str]:
    """Every incident type Network Intelligence can open."""
    rules = {
        t
        for t, rule in DEFAULT_SETTINGS["thresholds"].items()
        if isinstance(rule, dict) and "mode" in rule
    }
    return rules | set(DIAG_CHANGE_TYPES)


def test_every_ni_incident_type_is_classified_exactly_once() -> None:
    """A new NI type fails here until it is put into one of the two sets."""
    path = hpf.UPLINK_PATH_INCIDENT_TYPES
    ignorable = hpf.UPLINK_INFO_IGNORABLE_TYPES
    assert not path & ignorable
    assert path | ignorable == _ni_types()
    assert hpf.DEPENDANT_INFO_IGNORABLE_TYPES < ignorable
    assert "wifi_weak_clients" in ignorable
    for t in (
        "router_unreachable",
        "lan_unreachable",
        "lan_uplink_down",
        "wan_down",
        "wifi_auth_failures",
        "wifi_radio_change",
        "wan_gateway_changed",
        "dns_server_changed",
    ):
        assert t in path


@pytest.mark.parametrize(
    ("type_", "severity", "blocks"),
    [
        ("wifi_weak_clients", "info", False),
        ("wifi_weak_clients", Severity.INFO, False),
        ("wifi_weak_clients", "warning", True),
        ("wifi_weak_clients", "critical", True),
        ("dhcp_pool_full", "info", False),
        ("dhcp_pool_full", "warning", True),
        # the management path blocks whatever its severity
        ("wifi_radio_change", "info", True),
        ("wifi_channel_busy", "info", True),  # review of PR #154, P2
        ("lan_lldp_change", "info", True),
        ("wan_ip_changed", "info", True),
        ("router_unreachable", "info", True),
        # fail-closed
        ("brand_new_type", "info", True),
        ("wifi_weak_clients", None, True),
        ("wifi_weak_clients", "bogus", True),
        ("wifi_weak_clients", "INFO", True),
        (None, "info", True),
    ],
)
def test_which_uplink_incident_blocks(type_: Any, severity: Any, blocks: bool) -> None:
    assert hpf.uplink_incident_blocks(type_, severity) is blocks


def test_the_ignored_set_is_out_of_the_fingerprint() -> None:
    """The flapping info incidents never invalidate an approval; what blocks
    stays bound through ``uplink_incidents``."""
    assert "uplink_incidents_ignored" in hpf.VOLATILE_FACTS
    assert "uplink_incidents_ignored" not in hpf.FINGERPRINT_FACTS
    assert "uplink_incidents" in hpf.FINGERPRINT_FACTS


# --- the real case: ap3's dnsmasq restart, ap2 above it ---------------------------


async def _ap3_record(fleet: Fleet) -> hm.RemediationAction:
    """ap3's proposed dnsmasq restart (as in the acceptance run)."""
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
    own = engine._candidate_record(incident_record, candidate)
    assert own is not None and own.action_type == "service.restart"
    engine.router_api = lambda rid: type(
        "Api", (), {"async_session_access": AsyncMock(return_value=True)}
    )()
    return own


def _open_on_ap2(
    fleet: Fleet, type_: str, *, severity: Severity | None = None, ago: float = 5.0
) -> None:
    """``type_`` opens on ap2's radio; the preflight comes ``ago`` seconds
    later (NI's clock never steps back, so the world's clock moves on).
    The rule's hold time (600 s of weak clients before it opens) is set to
    0 in this machine's private settings: the incident as it stands after
    the hold is what the preflight sees, the hold itself is NI's matter."""
    rule = fleet.ni.machine._settings["thresholds"][type_]
    assert rule is not DEFAULT_SETTINGS["thresholds"][type_]  # a private copy
    rule["hold"] = 0
    fleet.ni.machine.update(
        fleet.now,
        [
            Evidence(
                type=type_,
                scope_key=f"{AP2}:radio0",
                scope=Scope.RADIO,
                router=AP2,
                value=3,
                severity=severity,
            )
        ],
    )
    [inc] = [i for i in fleet.ni.machine.peek() if i.type == type_]
    assert inc.status == "active" and inc.parent_id is None
    assert AP2 in inc.routers
    fleet.now += ago


async def _preflight(fleet: Fleet, own: Any) -> hpf.PreflightResult:
    facts = await fleet.engine._preflight_facts(own)
    return hpf.run_preflight(facts, own.action_type, dict(own.params))


@pytest.mark.usefixtures("quiet_security")
async def test_info_weak_clients_on_ap2_five_seconds_before_does_not_block(
    fleet: Fleet,
) -> None:
    """The acceptance run: wifi_weak_clients/info on ap2 ~5 s before ap3's
    first preflight blocks no more and is shown as ignored."""
    own = await _ap3_record(fleet)
    _open_on_ap2(fleet, "wifi_weak_clients")
    facts = await fleet.engine._preflight_facts(own)
    assert facts.uplink_incidents.value == 0
    assert facts.uplink_incidents_ignored.value == (f"wifi_weak_clients|{AP2_RID}",)
    result = hpf.run_preflight(facts, own.action_type, dict(own.params))
    assert result.blocking == ("approval_valid",)
    check = result.check("no_critical_state")
    assert check.status is hpf.CheckStatus.PASS
    assert check.reason == "uplink_info_ignored"
    # display only: unknown, it would not stop the check
    assert "uplink_incidents_ignored" not in check.facts_used
    # no entry id, address or MAC in what an admin sees
    text = str(result.to_dict()) + str(facts.uplink_incidents_ignored.value)
    assert AP2 not in text
    for secret in (*case.HOST.values(), *case.CHASSIS.values()):
        assert secret not in text
    assert he.WRITE_PATH_RELEASED is False


@pytest.mark.usefixtures("quiet_security")
async def test_the_same_incident_as_warning_still_blocks(fleet: Fleet) -> None:
    own = await _ap3_record(fleet)
    _open_on_ap2(fleet, "wifi_weak_clients", severity=Severity.WARNING)
    result = await _preflight(fleet, own)
    check = result.check("no_critical_state")
    assert check.status is hpf.CheckStatus.FAIL
    assert check.reason == "incident_on_uplink"


@pytest.mark.usefixtures("quiet_security")
async def test_a_management_path_incident_with_info_still_blocks(
    fleet: Fleet,
) -> None:
    """A radio leaving its channel (DFS) is info but may take a wireless
    backhaul down: it blocks."""
    own = await _ap3_record(fleet)
    fleet.ni.machine.update(
        fleet.now,
        [
            Evidence(
                type="wifi_radio_change",
                scope_key=f"{AP2}:radio1",
                scope=Scope.RADIO,
                router=AP2,
                kind="wifi.radio_change",
                event_id="radio-1",
            )
        ],
    )
    [inc] = [i for i in fleet.ni.machine.peek() if i.type == "wifi_radio_change"]
    assert inc.severity == "info" and inc.status == "active"
    result = await _preflight(fleet, own)
    assert result.check("no_critical_state").reason == "incident_on_uplink"


class _Inc:
    def __init__(self, type_: Any, severity: Any) -> None:
        self.type = type_
        self.severity = severity
        self.status = "active"
        self.parent_id = None
        self.routers = [AP2]


@pytest.mark.parametrize(
    ("type_", "severity"),
    [("brand_new_type", "info"), ("wifi_weak_clients", None), (None, "info")],
)
@pytest.mark.usefixtures("quiet_security")
async def test_an_unknown_type_or_severity_blocks(
    fleet: Fleet, type_: Any, severity: Any
) -> None:
    own = await _ap3_record(fleet)
    machine = fleet.ni.machine
    real = machine.peek
    machine.peek = lambda: [*real(), _Inc(type_, severity)]
    result = await _preflight(fleet, own)
    assert result.check("no_critical_state").reason == "incident_on_uplink"


@pytest.mark.usefixtures("quiet_security")
async def test_the_ignored_incident_does_not_change_the_fingerprint(
    fleet: Fleet,
) -> None:
    """The approval stays bound while info incidents come and go."""
    own = await _ap3_record(fleet)
    before = await _preflight(fleet, own)
    _open_on_ap2(fleet, "wifi_weak_clients")
    after = await _preflight(fleet, own)
    assert after.check("no_critical_state").reason == "uplink_info_ignored"
    assert before.fingerprint == after.fingerprint


@pytest.mark.usefixtures("quiet_security")
async def test_the_facts_route_shows_the_ignored_incident(
    fleet: Fleet, facts_http: Any
) -> None:
    from core_testkit import ADMIN_ID

    fleet.as_ap()
    for r in OTHERS:
        fleet.world.hass.config_entries.async_get_entry(ENTRY[r]).title = r
    await fleet.engine.async_add_entries(ENTRY[r] for r in OTHERS)
    await fleet.diagnostics()
    await dnsmasq_fails(fleet)
    fleet.internet()
    _open_on_ap2(fleet, "wifi_weak_clients")
    status, body = await facts_http.get(f"{FACTS_URL}?router_id={R1}", user=ADMIN_ID)
    assert status == 200, body
    [ap3] = body["routers"]
    facts = ap3["facts"]
    assert facts["uplink_incidents"] == {"value": 0, "reason": None}
    assert facts["uplink_incidents_ignored"] == {
        "value": [f"wifi_weak_clients|{AP2_RID}"],
        "reason": None,
    }
    text = str(body)
    assert AP2 not in text


# --- the same rule behind the target (degraded_dependants) -----------------------


def _ni_world(*incidents: Any) -> Any:
    """target ``t`` on gateway ``gw``, router ``d`` behind it."""
    from types import SimpleNamespace

    from custom_components.openwrt_router.net_rules import Topology, Uplink

    topo = Topology(
        uplinks={"t": Uplink("gw", observed=True), "d": Uplink("t", observed=True)},
        gateways=frozenset({"gw"}),
    )
    machine = SimpleNamespace(last_now=1000.0, peek=lambda: list(incidents))
    ni = SimpleNamespace(
        loaded=True, machine=machine, topology=topo, in_maintenance=lambda e: False
    )
    return SimpleNamespace(ni=ni, entry_id="t", fleet=("gw", "d"))


class _At(_Inc):
    def __init__(self, type_: Any, severity: Any, router: str) -> None:
        super().__init__(type_, severity)
        self.routers = [router]
        self.id = f"inc-{router}-{type_}-{severity}"


RIDS = {"gw": "rtr_" + "a" * 32, "d": "rtr_" + "d" * 32, "t": "rtr_" + "c" * 32}


@pytest.mark.parametrize(
    ("type_", "severity", "degraded", "ignored"),
    [
        ("wifi_weak_clients", "info", 0, ("wifi_weak_clients|" + RIDS["d"],)),
        ("wifi_weak_clients", "warning", 1, ()),
        ("wifi_radio_change", "info", 1, ()),
        ("brand_new_type", "info", 1, ()),
        # a broken DHCP on the target shows behind it (review of PR #154, P2)
        ("wifi_no_ip", "info", 1, ()),
        ("dhcp_pool_full", "info", 1, ()),
    ],
)
def test_the_rule_holds_for_routers_behind_the_target(
    type_: str, severity: str, degraded: int, ignored: tuple[str, ...]
) -> None:
    src = _ni_world(_At(type_, severity, "d"))
    out, _related = hpf._ni_facts(src, RIDS["t"], 1000.0, RIDS.get)
    assert out["degraded_dependants"].value == degraded
    assert out["degraded_dependants_ignored"].value == ignored
    assert out["uplink_incidents"].value == 0
    assert "degraded_dependants_ignored" in hpf.VOLATILE_FACTS


def test_the_after_check_uses_the_same_rule() -> None:
    """``heal_verify`` counts degraded dependants before and after the
    repair with the preflight's rule: a weak-clients hint behind the
    target does not make the result worse."""
    from custom_components.openwrt_router import heal_verify as hv

    for incs, expected in (
        ((_At("wifi_weak_clients", "info", "d"),), 0),
        ((_At("wifi_weak_clients", "warning", "d"),), 1),
        ((_At("router_unreachable", "info", "d"),), 1),
        ((_At("wifi_no_ip", "info", "d"),), 1),
    ):
        src = _ni_world(*incs)
        out = hv._ni(src, "inc-none", 1000.0, 60.0)
        assert out["dependants_degraded"].value == expected, incs[0].type


# --- one device that keeps reconnecting (2026-12-29) ------------------------------


def _reconnecting(fleet: Fleet, *, scope: Scope = Scope.CLIENT) -> None:
    """One phone with weak signal on ap2, as on the real gateway for hours."""
    fleet.ni.machine.update(
        fleet.now,
        [
            Evidence(
                type="wifi_reconnect_storm",
                scope_key="02:00:5e:00:53:77",
                scope=scope,
                router=AP2,
                kind="wifi.reconnect",
                event_id="storm-1",
                count=6,
            )
        ],
    )
    [inc] = [i for i in fleet.ni.machine.peek() if i.type == "wifi_reconnect_storm"]
    assert (inc.severity, inc.status) == ("warning", "active")


@pytest.mark.usefixtures("quiet_security")
async def test_one_reconnecting_device_on_a_wired_way_up_does_not_block(
    fleet: Fleet,
) -> None:
    own = await _ap3_record(fleet)
    _reconnecting(fleet)
    facts = await fleet.engine._preflight_facts(own)
    assert facts.uplink_incidents.value == 0
    assert facts.uplink_incidents_ignored.value == (f"wifi_reconnect_storm|{AP2_RID}",)
    result = hpf.run_preflight(facts, own.action_type, dict(own.params))
    assert result.blocking == ("approval_valid",)


@pytest.mark.usefixtures("quiet_security")
async def test_a_storm_that_is_not_about_one_device_blocks(fleet: Fleet) -> None:
    own = await _ap3_record(fleet)
    _reconnecting(fleet, scope=Scope.RADIO)
    result = await _preflight(fleet, own)
    assert result.check("no_critical_state").reason == "incident_on_uplink"


@pytest.mark.parametrize(
    ("change", "blocks"),
    [
        ({"port": "lan1"}, False),
        ({"port": "eth0.1"}, False),
        ({"port": "phy0-ap0"}, True),
        ({"port": "wlan0"}, True),
        ({"port": "br-lan"}, True),
        ({"port": None}, True),
        ({"port": "lan1", "mesh": True}, True),
    ],
)
def test_only_a_way_up_proven_as_cable_lets_it_pass(
    change: dict[str, Any], blocks: bool
) -> None:
    import dataclasses

    inc = _At("wifi_reconnect_storm", "warning", "gw")
    inc.scope = Scope.CLIENT
    src = _ni_world(inc)
    ups = dict(src.ni.topology.uplinks)
    ups["t"] = dataclasses.replace(ups["t"], **change)
    src.ni.topology = dataclasses.replace(src.ni.topology, uplinks=ups)
    out, _related = hpf._ni_facts(src, RIDS["t"], 1000.0, RIDS.get)
    assert out["uplink_incidents"].value == int(blocks)


@pytest.mark.parametrize(
    ("type_", "severity"),
    [("wifi_reconnect_storm", "critical"), ("wifi_auth_failures", "warning")],
)
def test_a_critical_one_and_other_types_still_block(type_: str, severity: str) -> None:
    import dataclasses

    inc = _At(type_, severity, "gw")
    inc.scope = Scope.CLIENT
    src = _ni_world(inc)
    ups = dict(src.ni.topology.uplinks)
    ups["t"] = dataclasses.replace(ups["t"], port="lan1")
    src.ni.topology = dataclasses.replace(src.ni.topology, uplinks=ups)
    out, _related = hpf._ni_facts(src, RIDS["t"], 1000.0, RIDS.get)
    assert out["uplink_incidents"].value == 1


def test_behind_the_target_it_still_counts() -> None:
    inc = _At("wifi_reconnect_storm", "warning", "d")
    inc.scope = Scope.CLIENT
    out, _related = hpf._ni_facts(_ni_world(inc), RIDS["t"], 1000.0, RIDS.get)
    assert out["degraded_dependants"].value == 1
