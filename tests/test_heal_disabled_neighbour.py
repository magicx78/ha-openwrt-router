"""Self-Healing: a router entry Home Assistant holds no data of (docs 18.10).

Before this fix every disabled router entry made the DNS dependants of every
other router unknown (C2-I review P0-1), so one router switched off for good
stopped Self-Healing for the whole fleet. Now such a neighbour (disabled, or
an entry in a known state other than LOADED) is still unknown, but it no
longer blocks outright:

* the derivation returns "0 dependant routers, n to confirm" when every
  LOADED neighbour is clean and each neighbour without data is listed in
  the preflight facts (``dns_neighbours_unconfirmed``, neighbour tokens);
* the policy raises the restart to at least MEDIUM with the reason
  ``service_neighbours_unconfirmed`` (never without a person);
* the state fingerprint binds a non-empty set (an empty set keeps every
  earlier fingerprint);
* the engine approves only when the admin confirmed exactly the tokens of
  the neighbours without data at that moment
  (``neighbours_not_acknowledged``; the reason is then
  ``approved_neighbours_acknowledged``);
* the action view names them (a plain name or None, never an address);
  the approve route takes ``neighbours_confirmed``.

What still blocks: a LOADED neighbour with a short poll gap (under
``NEIGHBOUR_UNREACHABLE_AFTER_S``) or without readable last data, a
neighbour that uses or hands out the router's address (also in its last
data), an entry in a passing state (setup or unload in progress, failed
unload, unknown), a neighbour without data that the preflight facts do not
list, an unreadable entry list.

Review of the fix (P1-1 … P3): a LOADED neighbour without a successful poll
for 30 minutes whose last data are readable and do not name the router is
confirmed like a disabled one; the approval stores the confirmed set and the
execution needs exactly that set in the last preflight facts and live right
before the call (``neighbours_changed``); names come from the device
registry first and are made unique.

Router names are roles; addresses are documentation values.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from core_testkit import FakeEntry
from homeassistant.config_entries import ConfigEntryState
from test_heal_c2_executor import ADMIN, SESSION, Flow, opened
from test_heal_c2_write_routes import Http, _approve_body, _waiting, http, url
from test_diag_runtime import disk, ni_disks
from test_heal_c2_facts import core
from test_heal_c2i_live_facts import (
    AP_ADDR,
    E1,
    E2,
    R1,
    Live,
    _verdict,
    dnsmasq_fails,
    live,
)
from test_heal_guard_buttons_v1530 import _no_ssh
from test_heal_preflight_v1530 import facts as pf_facts
from test_heal_store_v1530 import disks
from test_heal_x_engine_v1530 import quiet_security

from custom_components.openwrt_router import heal_catalog as hc
from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_policy as hp
from custom_components.openwrt_router import heal_preflight as hpf
from custom_components.openwrt_router import heal_views as hv
from custom_components.openwrt_router.net_rules import Topology, Uplink

# fixtures used here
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
TOKEN_RE = hpf.NEIGHBOUR_TOKEN_RE


# ---------------------------------------------------------------------------
# the derivation on the live path (router model, NI, diagnostics, decider)
# ---------------------------------------------------------------------------


async def _ap_with_neighbour(live: Live, how: str) -> Any:
    """The AP of the C2-I tests whose neighbour (E2) has no data: disabled
    by the user, or an entry in the state ``how`` (``setup_retry`` …)."""
    live.as_ap()
    neighbour = live.world.hass.config_entries.async_get_entry(E2)
    if how == "disabled":
        neighbour.disabled_by = "user"
    else:
        neighbour.state = ConfigEntryState(how)
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    [record] = live.dns_records()
    return record


@pytest.mark.usefixtures("quiet_security")
@pytest.mark.parametrize(
    "how", ["disabled", "setup_retry", "not_loaded", "setup_error", "migration_error"]
)
async def test_a_neighbour_without_data_is_confirmed_not_blocking(
    live: Live, how: str
) -> None:
    record = await _ap_with_neighbour(live, how)
    snap, inp, verdict = _verdict(live, record)
    token = hpf.neighbour_token(E2)
    assert TOKEN_RE.fullmatch(token)
    assert snap.preflight_facts.dns_neighbours_unconfirmed.value == (token,)
    assert inp.context.service_dependant_routers == 0
    assert inp.context.service_neighbours_unconfirmed == 1
    assert inp.context.service_dependant_clients == 0
    assert verdict.decision.risk.missing == ()
    assert "service_neighbours_unconfirmed" in verdict.decision.risk.reasons
    assert verdict.decision.outcome is hp.DecisionOutcome.REQUIRES_APPROVAL
    assert verdict.decision.impact["service_neighbours_unconfirmed"] == 1
    assert verdict.executable_now is False


@pytest.mark.usefixtures("quiet_security")
async def test_a_clean_fleet_confirms_nobody(live: Live) -> None:
    """Every neighbour loaded and clean: nothing to confirm."""
    live.as_ap()
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    [record] = live.dns_records()
    snap, inp, verdict = _verdict(live, record)
    assert snap.preflight_facts.dns_neighbours_unconfirmed.value == ()
    assert inp.context.service_neighbours_unconfirmed == 0
    assert "service_neighbours_unconfirmed" not in verdict.decision.risk.reasons
    assert verdict.decision.outcome is hp.DecisionOutcome.REQUIRES_APPROVAL


@pytest.mark.usefixtures("quiet_security")
@pytest.mark.parametrize(
    "listed",
    [
        hpf.unknown("neighbours_unknown", "test"),
        hpf.known((), "test"),
        hpf.known(("n0000000000000000",), "test"),
    ],
)
async def test_a_neighbour_the_facts_do_not_list_still_blocks(
    live: Live, listed: hpf.Fact
) -> None:
    """The decision counts a neighbour without data only when the preflight
    facts (bound by the fingerprint) list it."""
    record = await _ap_with_neighbour(live, "disabled")
    snap, _inp, _v = _verdict(live, record)
    pf = replace(snap.preflight_facts, dns_neighbours_unconfirmed=listed)
    assert he._dns_dependant_routers(live.world.hass, R1, pf) == (None, None)


@pytest.mark.usefixtures("quiet_security")
@pytest.mark.parametrize("case", ["stale", "no_runtime_data"])
async def test_a_loaded_neighbour_with_a_gap_still_blocks(
    live: Live, case: str
) -> None:
    """A LOADED neighbour (the live world's entries are LOADED) whose poll
    is old or missing is a temporary gap: it blocks as before (no
    confirmation is offered)."""
    other = live.as_ap()
    neighbour = live.world.hass.config_entries.async_get_entry(E2)
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    if case == "no_runtime_data":
        neighbour.runtime_data = None
    else:
        assert neighbour.state is ConfigEntryState.LOADED
        other.last_seen = datetime.fromtimestamp(
            live.now - he.DNS_DEPENDANTS_POLL_MAX_AGE_S - 120, UTC
        )
    [record] = live.dns_records()
    snap, inp, verdict = _verdict(live, record)
    assert snap.preflight_facts.dns_neighbours_unconfirmed.value == ()
    assert inp.context.service_dependant_routers is None
    assert inp.context.service_neighbours_unconfirmed is None
    assert verdict.decision.outcome is hp.DecisionOutcome.INSUFFICIENT_EVIDENCE


@pytest.mark.usefixtures("quiet_security")
async def test_a_neighbour_without_data_beside_one_using_the_ap_blocks(
    live: Live,
) -> None:
    """The confirmation never covers a neighbour whose data shows it uses
    the router: a second, loaded neighbour naming the AP still blocks."""
    record = await _ap_with_neighbour(live, "disabled")
    third = FakeEntry("e-third", host="192.0.2.30")
    third.runtime_data = live.world.hass.config_entries.async_get_entry(
        E2
    ).runtime_data
    live.other.wan_status = {"diag_facts": {"dns_servers": [{"address": AP_ADDR}]}}
    live.world.hass.entries.append(third)
    _snap, inp, verdict = _verdict(live, record)
    assert inp.context.service_dependant_routers is None
    assert verdict.decision.outcome is hp.DecisionOutcome.INSUFFICIENT_EVIDENCE


@pytest.mark.usefixtures("quiet_security")
async def test_a_switch_or_ignored_entry_without_data_is_no_neighbour(
    live: Live,
) -> None:
    from custom_components.openwrt_router.const import (
        CONF_DEVICE_KIND,
        DEVICE_KIND_SNMP_SWITCH,
    )

    live.as_ap()
    switch = FakeEntry("e-switch", host="192.0.2.10")
    switch.data[CONF_DEVICE_KIND] = DEVICE_KIND_SNMP_SWITCH
    switch.disabled_by = "user"
    ignored = FakeEntry("e-ignored", host="192.0.2.11")
    ignored.source = "ignore"
    ignored.state = ConfigEntryState.NOT_LOADED
    live.world.hass.entries.extend([switch, ignored])
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    [record] = live.dns_records()
    snap, inp, _v = _verdict(live, record)
    assert snap.preflight_facts.dns_neighbours_unconfirmed.value == ()
    assert inp.context.service_neighbours_unconfirmed == 0


def test_the_entry_classification() -> None:
    """Review P2-2: only a disabled entry or one in a settled state
    without data is confirmable; a passing or unknown state is not."""
    entry = FakeEntry("e-x")
    assert he.is_unconfirmed_neighbour(entry) is False  # no state: not judged
    entry.state = ConfigEntryState.LOADED
    assert he.is_unconfirmed_neighbour(entry) is False
    for state in (
        ConfigEntryState.NOT_LOADED,
        ConfigEntryState.SETUP_RETRY,
        ConfigEntryState.SETUP_ERROR,
        ConfigEntryState.MIGRATION_ERROR,
    ):
        entry.state = state
        assert he.is_unconfirmed_neighbour(entry) is True, state
    for state in (
        ConfigEntryState.SETUP_IN_PROGRESS,
        ConfigEntryState.UNLOAD_IN_PROGRESS,
        ConfigEntryState.FAILED_UNLOAD,
        "not_loaded",  # not the enum: unknown
        None,
    ):
        entry.state = state
        assert he.is_unconfirmed_neighbour(entry) is False, state
    entry.state = ConfigEntryState.LOADED
    entry.disabled_by = "user"
    assert he.is_unconfirmed_neighbour(entry) is True
    entry.state = ConfigEntryState.SETUP_IN_PROGRESS
    assert he.is_unconfirmed_neighbour(entry) is True  # disabled wins


@pytest.mark.usefixtures("quiet_security")
@pytest.mark.parametrize(
    "state",
    [
        ConfigEntryState.SETUP_IN_PROGRESS,
        ConfigEntryState.UNLOAD_IN_PROGRESS,
        ConfigEntryState.FAILED_UNLOAD,
        None,
    ],
    ids=["setup_in_progress", "unload_in_progress", "failed_unload", "unknown"],
)
async def test_a_neighbour_in_a_passing_state_still_blocks(
    live: Live, state: Any
) -> None:
    """Review P2-2: a state on its way somewhere is no lasting fact: it
    blocks and is not offered for confirmation."""
    live.as_ap()
    neighbour = live.world.hass.config_entries.async_get_entry(E2)
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    neighbour.state = state
    [record] = live.dns_records()
    snap, inp, verdict = _verdict(live, record)
    assert snap.preflight_facts.dns_neighbours_unconfirmed.value == ()
    assert inp.context.service_dependant_routers is None
    assert inp.context.service_neighbours_unconfirmed is None
    assert verdict.decision.outcome is hp.DecisionOutcome.INSUFFICIENT_EVIDENCE


# ---------------------------------------------------------------------------
# review P1-2: a LOADED neighbour that has not answered for a long time
# ---------------------------------------------------------------------------


def _unreachable(live: Live, *, age: float | None = None) -> None:
    """The neighbour (E2) stays LOADED, its last successful poll is
    ``age`` seconds old (default: just past the threshold); its last data
    stay in memory."""
    if age is None:
        age = he.NEIGHBOUR_UNREACHABLE_AFTER_S + 60
    wall = live.engine.clock()
    live.other.last_seen = datetime.fromtimestamp(wall - age, UTC)


async def _ap_ready(live: Live) -> Any:
    live.as_ap()
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    [record] = live.dns_records()
    return record


def test_the_unreachable_threshold_is_thirty_minutes() -> None:
    assert he.NEIGHBOUR_UNREACHABLE_AFTER_S == 1800.0
    assert he.NEIGHBOUR_UNREACHABLE_AFTER_S > he.DNS_DEPENDANTS_POLL_MAX_AGE_S


@pytest.mark.usefixtures("quiet_security")
async def test_an_unreachable_neighbour_with_clean_last_data_is_confirmed(
    live: Live,
) -> None:
    record = await _ap_ready(live)
    _unreachable(live)
    snap, inp, verdict = _verdict(live, record)
    token = hpf.neighbour_token(E2)
    assert snap.preflight_facts.dns_neighbours_unconfirmed.value == (token,)
    assert inp.context.service_dependant_routers == 0
    assert inp.context.service_neighbours_unconfirmed == 1
    assert "service_neighbours_unconfirmed" in verdict.decision.risk.reasons
    assert verdict.decision.outcome is hp.DecisionOutcome.REQUIRES_APPROVAL
    # token, name and route come from the same set
    hass, engine = live.world.hass, live.engine
    wall = engine.clock()
    assert he.unconfirmed_neighbour_tokens(hass, E1, wall=wall) == (token,)
    names = he.unconfirmed_neighbour_names(hass, E1, wall=wall)
    assert [t for t, _entry in names or ()] == [token]
    restart: Any = SimpleNamespace(
        router_id=R1, action_type="service.restart", params={"service": "dnsmasq"}
    )
    assert engine.neighbours_to_confirm(restart) == frozenset({token})
    listed = hv.neighbours_to_confirm(hass, engine, restart)
    assert [n["token"] for n in listed or ()] == [token]


@pytest.mark.usefixtures("quiet_security")
async def test_an_unreachable_neighbour_naming_the_router_blocks(
    live: Live,
) -> None:
    """Its last data say it uses the AP for DNS: a known dependant, no
    confirmation can cover it."""
    record = await _ap_ready(live)
    live.other.wan_status = {"diag_facts": {"dns_servers": [{"address": AP_ADDR}]}}
    _unreachable(live)
    snap, inp, verdict = _verdict(live, record)
    assert snap.preflight_facts.dns_neighbours_unconfirmed.value == ()
    assert inp.context.service_dependant_routers is None
    assert verdict.decision.outcome is hp.DecisionOutcome.INSUFFICIENT_EVIDENCE


@pytest.mark.usefixtures("quiet_security")
@pytest.mark.parametrize("gap", ["no_dependency", "no_pool_count", "no_data"])
async def test_an_unreachable_neighbour_without_readable_last_data_blocks(
    live: Live, gap: str
) -> None:
    record = await _ap_ready(live)
    _unreachable(live)
    neighbour = live.world.hass.config_entries.async_get_entry(E2)
    if gap == "no_dependency":
        live.other.dhcp_dns_dependency = None
    elif gap == "no_pool_count":
        neighbour.runtime_data.coordinator.active_dhcp_pool_count = None
    else:
        neighbour.runtime_data.coordinator.data = None
    snap, inp, verdict = _verdict(live, record)
    assert snap.preflight_facts.dns_neighbours_unconfirmed.value == ()
    assert inp.context.service_dependant_routers is None
    assert verdict.decision.outcome is hp.DecisionOutcome.INSUFFICIENT_EVIDENCE


@pytest.mark.usefixtures("quiet_security")
async def test_a_clock_set_back_never_makes_a_silent_neighbour_clear(
    live: Live,
) -> None:
    """Second review P2-1: the neighbour has been silent for 40 minutes;
    then the host's wall clock is set back by 35 minutes. Measured against
    the wall clock alone its last poll looks 5 minutes old ("clear", no
    confirmation); measured against the safety clock's mark (never
    lowered, as for the router's own poll) it stays unreachable."""
    await _ap_ready(live)
    _unreachable(live, age=40 * 60)
    engine, hass = live.engine, live.world.hass
    engine.store.now()  # the mark sees the wall time before the step
    token = hpf.neighbour_token(E2)
    live.world.clock.now -= 35 * 60
    wall = engine.clock()
    rows = he.classified_neighbours(hass, E1, wall=wall)
    assert rows is not None
    [(row_token, _entry, kind)] = rows
    assert row_token == token
    assert kind != he.NEIGHBOUR_CLEAR
    assert kind == he.NEIGHBOUR_UNCONFIRMED
    restart: Any = SimpleNamespace(
        router_id=R1, action_type="service.restart", params={"service": "dnsmasq"}
    )
    assert engine.neighbours_to_confirm(restart) == frozenset({token})


def test_without_the_safety_clock_a_loaded_neighbour_blocks() -> None:
    """No running engine, no mark: a loaded neighbour is never clear or
    confirmable; a disabled one stays confirmable."""
    loaded = FakeEntry("e-loaded")
    loaded.state = ConfigEntryState.LOADED
    off = FakeEntry("e-off")
    off.disabled_by = "user"
    hass: Any = _Hass([loaded, off])
    rows = he.classified_neighbours(hass, "own", wall=1_800_000_000.0)
    kinds = {token: kind for token, _entry, kind in rows or ()}
    assert kinds == {
        hpf.neighbour_token("e-loaded"): he.NEIGHBOUR_BLOCKS,
        hpf.neighbour_token("e-off"): he.NEIGHBOUR_UNCONFIRMED,
    }


@pytest.mark.usefixtures("quiet_security")
@pytest.mark.parametrize(
    "age",
    [he.DNS_DEPENDANTS_POLL_MAX_AGE_S + 1, he.NEIGHBOUR_UNREACHABLE_AFTER_S - 1],
    ids=["just_stale", "just_under"],
)
async def test_a_short_gap_of_a_loaded_neighbour_still_blocks(
    live: Live, age: float
) -> None:
    record = await _ap_ready(live)
    _unreachable(live, age=age)
    snap, inp, _v = _verdict(live, record)
    assert snap.preflight_facts.dns_neighbours_unconfirmed.value == ()
    assert inp.context.service_dependant_routers is None


def test_the_token_is_a_code_without_the_entry_id() -> None:
    token = hpf.neighbour_token("01JABCDEFGHIJKLMNOPQRSTUVW")
    assert TOKEN_RE.fullmatch(token)
    assert "01jab" not in token
    assert token == hpf.neighbour_token("01JABCDEFGHIJKLMNOPQRSTUVW")
    assert token != hpf.neighbour_token("01JABCDEFGHIJKLMNOPQRSTUVX")


class _Entries:
    def __init__(self, entries: list[Any] | None) -> None:
        self.entries = entries

    def async_entries(self, _domain: str) -> list[Any]:
        if self.entries is None:
            raise RuntimeError("down")
        return self.entries


class _Hass:
    def __init__(self, entries: list[Any] | None) -> None:
        self.config_entries = _Entries(entries)


def test_an_unreadable_or_too_long_entry_list_is_unknown() -> None:
    broken: Any = _Hass(None)
    assert he.unconfirmed_neighbour_tokens(broken, "own", wall=0.0) is None
    assert he.unconfirmed_neighbour_names(broken, "own", wall=0.0) is None
    many = [FakeEntry(f"e-{i}") for i in range(hpf.NEIGHBOURS_MAX + 1)]
    for entry in many:
        entry.disabled_by = "user"
    crowded: Any = _Hass(many)
    assert he.unconfirmed_neighbour_tokens(crowded, "own", wall=0.0) is None
    assert he.unconfirmed_neighbour_names(crowded, "own", wall=0.0) is None
    fits: Any = _Hass(many[:-1])
    assert (
        len(he.unconfirmed_neighbour_tokens(fits, "own", wall=0.0) or ())
        == len(many) - 1
    )


# ---------------------------------------------------------------------------
# the fingerprint and the fact
# ---------------------------------------------------------------------------


def test_only_an_empty_set_is_left_out_of_the_fingerprint() -> None:
    """An empty set keeps the fingerprints of before this fix; a set to
    confirm and an unknown set (review P3: its own mark) are other states."""
    unknown = pf_facts(
        dns_neighbours_unconfirmed=hpf.unknown("neighbours_unknown", "t")
    )
    empty = pf_facts(dns_neighbours_unconfirmed=())
    one = pf_facts(dns_neighbours_unconfirmed=("n0000000000000001",))
    other = pf_facts(dns_neighbours_unconfirmed=("n0000000000000002",))
    two = pf_facts(
        dns_neighbours_unconfirmed=("n0000000000000001", "n00000000000000a2")
    )
    fp = hpf.state_fingerprint
    # the fingerprint of before this fix: the fact did not enter at all
    with patch.object(hpf, "FINGERPRINT_IF_SET", frozenset()):
        before = fp(empty)
    assert fp(empty) == before
    assert fp(empty) == fp(pf_facts())  # the green facts confirm nobody
    not_collected = pf_facts(dns_neighbours_unconfirmed=hpf._nc())
    assert fp(not_collected) == fp(unknown)
    assert len({fp(unknown), fp(empty), fp(one), fp(other), fp(two)}) == 5


@pytest.mark.parametrize(
    "tokens",
    [
        None,
        ("n00000000000000",),  # too short
        ("N0000000000000001",),
        ("n0000000000000001", "n0000000000000001"),  # repeated
        tuple(f"n{i:016x}" for i in range(hpf.NEIGHBOURS_MAX + 1)),
        ["n0000000000000001"],  # not a tuple
    ],
)
def test_odd_tokens_make_the_fact_unknown(tokens: Any) -> None:
    src = hpf.FactSources(store=None, unconfirmed_neighbours=tokens)
    fact = hpf._neighbours_fact(src)
    assert fact.value is None
    assert fact.reason == "neighbours_unknown"


def test_the_fact_is_sorted() -> None:
    src = hpf.FactSources(
        store=None, unconfirmed_neighbours=("n00000000000000b2", "n00000000000000a1")
    )
    assert hpf._neighbours_fact(src).value == (
        "n00000000000000a1",
        "n00000000000000b2",
    )


# ---------------------------------------------------------------------------
# the policy
# ---------------------------------------------------------------------------


def test_the_policy_names_the_neighbours_and_never_lowers_the_risk() -> None:
    va = hc.validate("service.restart", {"service": "dnsmasq"})
    base = hp.RiskContext(service_neighbours_unconfirmed=0)
    plain = hp.classify_risk(va, base)
    raised = hp.classify_risk(va, replace(base, service_neighbours_unconfirmed=2))
    assert "service_neighbours_unconfirmed" not in plain.reasons
    assert "service_neighbours_unconfirmed" in raised.reasons
    assert raised.risk_class >= hm.RiskClass.MEDIUM
    assert raised.risk_class > hm.AUTO_HEAL_MAX_RISK  # never without a person


@pytest.mark.parametrize("bad", [-1, True, 1.5, "1"])
def test_the_count_is_validated(bad: Any) -> None:
    with pytest.raises(hp.PolicyError):
        hp.RiskContext(service_neighbours_unconfirmed=bad)


# ---------------------------------------------------------------------------
# the approval (engine)
# ---------------------------------------------------------------------------

NEIGHBOUR = "e-neighbour"


def _tree(flow: Flow) -> None:
    """The tree of Network Intelligence as the flow's engine reads it: the
    router and every neighbour Home Assistant holds data of hang observed
    on a gateway outside Home Assistant; a neighbour without data has no
    place, so it might hang behind the router (docs 18.12) and is to be
    confirmed for that too - with the same token, one list."""
    hass = flow.engine.hass

    def placement(own: str) -> tuple[str, ...] | None:
        placed = [
            e.entry_id
            for e in hass.entries
            if e.entry_id != own and not he.is_unconfirmed_neighbour(e)
        ]
        topo = Topology(
            uplinks={r: Uplink("gw", observed=True) for r in (own, *placed)},
            gateways=frozenset({"gw"}),
        )
        return hpf.placement_tokens(topo, own, he.neighbour_entry_ids(hass, own))

    flow.engine._placement_tokens = placement


def _neighbour(
    flow: Flow,
    *,
    title: str = "Laden-AP",
    entry_id: str = NEIGHBOUR,
    host: str = "192.0.2.70",
) -> str:
    """A further router entry, disabled by the user; its token. The flow's
    facts source lists every such entry like the collector does."""
    entry = FakeEntry(entry_id, host=host, title=title)
    entry.disabled_by = "user"
    flow.engine.hass.entries.append(entry)
    token = hpf.neighbour_token(entry_id)
    for fact in ("dns_neighbours_unconfirmed", "dependants_unconfirmed"):
        listed = flow.source.over.get(fact, ())
        flow.source.over[fact] = tuple(sorted({*listed, token}))
    _tree(flow)
    return token


def _entry(flow: Flow, entry_id: str) -> Any:
    return flow.engine.hass.config_entries.async_get_entry(entry_id)


async def _approve(flow: Flow, record: Any, neighbours: Any) -> he.FlowResult:
    return await flow.engine.async_approve(
        record.action_id,
        ADMIN,
        binding_hash=record.approval.binding_hash,
        fingerprint=record.state_fingerprint,
        token_type=SESSION,
        config_acknowledged=True,
        neighbours_confirmed=neighbours,
    )


@pytest.mark.usefixtures("opened")
async def test_the_approval_needs_each_neighbour_confirmed(disks: Any) -> None:
    flow = await Flow().start()
    token = _neighbour(flow)
    record = await flow.waiting()
    for given in (
        None,
        frozenset(),
        frozenset({"n0000000000000000"}),
        frozenset({token, "n0000000000000000"}),
        {token},  # not a frozenset: nothing confirmed
    ):
        result = await _approve(flow, record, given)
        assert result.code == "neighbours_not_acknowledged", given
    await flow.idle()
    assert flow.store.get(record.action_id).state is S.WAITING_APPROVAL
    assert flow.writes() == []
    with _no_ssh():
        result = await _approve(flow, record, frozenset({token}))
        assert result.ok, result.code
        await flow.idle()
    done = flow.store.get(record.action_id)
    [step] = [h for h in done.history if h.to_state is S.APPROVED]
    assert step.reason == "approved_neighbours_acknowledged"
    assert len(flow.writes()) == 1


@pytest.mark.usefixtures("opened")
async def test_without_neighbours_the_old_approval_holds(disks: Any) -> None:
    flow = await Flow().start()
    record = await flow.waiting()
    result = await _approve(flow, record, frozenset({"n0000000000000000"}))
    assert result.code == "neighbours_not_acknowledged"
    with _no_ssh():
        result = await flow.approve(record)  # without the new argument
        assert result.ok, result.code
        await flow.idle()
    done = flow.store.get(record.action_id)
    [step] = [h for h in done.history if h.to_state is S.APPROVED]
    assert step.reason == "approved_config_acknowledged"


@pytest.mark.usefixtures("opened")
async def test_an_unreadable_neighbour_list_refuses_the_approval(
    disks: Any,
) -> None:
    flow = await Flow().start()
    record = await flow.waiting()
    with patch.object(he, "unconfirmed_neighbour_tokens", return_value=None):
        result = await _approve(flow, record, frozenset())
    assert result.code == "neighbours_unknown"
    assert flow.store.get(record.action_id).state is S.WAITING_APPROVAL


@pytest.mark.usefixtures("opened")
async def test_a_neighbour_back_before_the_call_cancels(disks: Any) -> None:
    """The set changes between the approval and the call (the neighbour is
    enabled again): the last preflight's fingerprint differs - no call."""
    flow = await Flow().start()
    token = _neighbour(flow)
    record = await flow.waiting()
    with _no_ssh():
        result = await _approve(flow, record, frozenset({token}))
        assert result.ok, result.code
        flow.source.over["dns_neighbours_unconfirmed"] = ()
        await flow.idle()
    done = flow.store.get(record.action_id)
    assert done.state is S.CANCELLED
    assert done.history[-1].reason == "binding_changed"
    assert flow.writes() == []


@pytest.mark.usefixtures("opened")
async def test_a_neighbour_disabled_after_the_preflight_cancels(
    disks: Any,
) -> None:
    """A router switched off after the preflight: the approval without it is
    refused, and one that names it is bound to the old fingerprint and
    ends before any call."""
    flow = await Flow().start()
    record = await flow.waiting()
    token = _neighbour(flow)  # disabled after the preflight
    result = await _approve(flow, record, frozenset())
    assert result.code == "neighbours_not_acknowledged"
    with _no_ssh():
        result = await _approve(flow, record, frozenset({token}))
        assert result.ok, result.code
        await flow.idle()
    done = flow.store.get(record.action_id)
    assert done.state is S.CANCELLED
    assert done.history[-1].reason == "binding_changed"
    assert flow.writes() == []


@pytest.mark.usefixtures("opened")
async def test_the_approval_keeps_the_confirmed_set(disks: Any) -> None:
    """Review P2-1: the set the admin confirmed is stored with the
    approval (tokens only, sorted)."""
    flow = await Flow().start()
    a = _neighbour(flow, entry_id="e-neighbour-a", host="192.0.2.71")
    b = _neighbour(flow, entry_id="e-neighbour-b", host="192.0.2.72")
    record = await flow.waiting()
    with patch.object(he.HealEngine, "_async_execute", _no_execute):
        result = await _approve(flow, record, frozenset({a, b}))
        assert result.ok, result.code
    approved = flow.store.get(record.action_id)
    assert approved.state is S.APPROVED
    assert approved.approval.neighbours_confirmed == tuple(sorted((a, b)))
    stored = approved.to_dict()["approval"]
    assert stored["neighbours_confirmed"] == sorted((a, b))
    assert hm.RemediationAction.from_dict(approved.to_dict()) == approved


def test_an_approval_without_neighbours_is_stored_as_before() -> None:
    """No key for an empty set: a file of before this fix loads, and the
    files of records without neighbours stay as they were."""
    assert "neighbours_confirmed" not in hm.Approval().to_dict()
    assert hm.Approval.from_dict({}).neighbours_confirmed == ()
    token = hpf.neighbour_token("e-x")
    kept = hm.Approval(neighbours_confirmed=[token])
    assert kept.neighbours_confirmed == (token,)


@pytest.mark.parametrize(
    "bad",
    [
        ("n000000000000000",),  # too short
        ("n0000000000000002", "n0000000000000001"),  # not sorted
        ("n0000000000000001", "n0000000000000001"),  # repeated
        tuple(f"n{i:016x}" for i in range(hpf.NEIGHBOURS_MAX + 1)),
        "n0000000000000001",
        (1,),
    ],
)
def test_a_damaged_confirmed_set_is_refused(bad: Any) -> None:
    with pytest.raises(hm.HealModelError):
        hm.Approval(neighbours_confirmed=bad)


async def _no_execute(self: Any, action_id: str) -> None:
    """The execution step left out: the record stays APPROVED."""


@pytest.mark.usefixtures("opened")
async def test_a_neighbour_back_and_off_again_after_the_approval_stops(
    disks: Any,
) -> None:
    """Review P2-1: A and B are off at the preflight. B comes back, the
    admin confirms only A (exactly the live set then), B goes off again
    before the call: the last preflight's fingerprint is the one of the
    preflight again, but the admin never confirmed B - no restart."""
    flow = await Flow().start()
    a = _neighbour(flow, entry_id="e-neighbour-a", host="192.0.2.71")
    b = _neighbour(flow, entry_id="e-neighbour-b", host="192.0.2.72")
    record = await flow.waiting()
    entry_b = _entry(flow, "e-neighbour-b")
    entry_b.disabled_by = None
    entry_b.state = ConfigEntryState.SETUP_IN_PROGRESS  # B comes back
    with _no_ssh():
        result = await _approve(flow, record, frozenset({a}))
        assert result.ok, result.code
        entry_b.disabled_by = "user"  # and is off again before the call
        await flow.idle()
    assert b in flow.source.over["dns_neighbours_unconfirmed"]
    done = flow.store.get(record.action_id)
    assert done.state is S.CANCELLED
    assert done.history[-1].reason == "neighbours_changed"
    assert flow.writes() == []


@pytest.mark.usefixtures("opened")
async def test_an_unknown_set_at_the_last_preflight_stops(disks: Any) -> None:
    """Review P2-1: the last preflight must know the set; unknown is
    never "the same"."""
    flow = await Flow().start()
    flow.source.over["dns_neighbours_unconfirmed"] = hpf.unknown(
        "neighbours_unknown", "test"
    )
    record = await flow.waiting()
    with _no_ssh():
        result = await _approve(flow, record, frozenset())
        assert result.ok, result.code
        await flow.idle()
    done = flow.store.get(record.action_id)
    assert done.state is S.CANCELLED
    assert done.history[-1].reason == "neighbours_changed"
    assert flow.writes() == []


@pytest.mark.usefixtures("opened")
async def test_the_gate_right_before_the_call_compares_the_live_set(
    disks: Any,
) -> None:
    """Review P2-1: the gate the executor asks with nothing awaited
    before the call compares the confirmed set with the live one."""
    flow = await Flow().start()
    a = _neighbour(flow, entry_id="e-neighbour-a", host="192.0.2.71")
    record = await flow.waiting()
    with patch.object(he.HealEngine, "_async_execute", _no_execute):
        result = await _approve(flow, record, frozenset({a}))
        assert result.ok, result.code
    engine = flow.engine
    assert engine._call_gate(flow.rid, record.action_id) is None
    later = FakeEntry("e-neighbour-b", host="192.0.2.72", title="Garten-AP")
    later.disabled_by = "user"
    engine.hass.entries.append(later)
    assert engine._call_gate(flow.rid, record.action_id) == "neighbours_changed"
    later.disabled_by = None
    later.state = ConfigEntryState.LOADED  # loaded, no data: blocks, not listed
    assert engine._call_gate(flow.rid, record.action_id) == "neighbour_blocks"
    with patch.object(he, "classified_neighbours", return_value=None):
        assert engine._call_gate(flow.rid, record.action_id) == "neighbours_changed"


@pytest.mark.usefixtures("opened")
@pytest.mark.parametrize("turn", ["setup_in_progress", "loaded_without_data"])
async def test_a_neighbour_that_blocks_at_the_gate_stops_the_call(
    disks: Any, turn: str
) -> None:
    """Second review P2-2: a neighbour that turns from "clear" or
    "confirmed" to "blocks" after the last preflight stops the call at the
    gate, even though the set to confirm stayed the same; the record ends
    as ``call_not_sent_neighbour_blocks`` without a router call."""
    flow = await Flow().start()
    a = _neighbour(flow, entry_id="e-neighbour-a", host="192.0.2.71")
    record = await flow.waiting()
    entry = _entry(flow, "e-neighbour-a")
    real_gate = he.HealEngine._call_gate

    def gate(self: Any, router_id: str, action_id: str | None = None) -> Any:
        # the turn happens after every await, right before the call
        entry.disabled_by = None
        entry.state = (
            ConfigEntryState.SETUP_IN_PROGRESS
            if turn == "setup_in_progress"
            else ConfigEntryState.LOADED
        )
        return real_gate(self, router_id, action_id)

    with _no_ssh(), patch.object(he.HealEngine, "_call_gate", gate):
        result = await _approve(flow, record, frozenset({a}))
        assert result.ok, result.code
        await flow.idle()
    done = flow.store.get(record.action_id)
    reasons = [h.reason for h in done.history]
    assert "call_not_sent_neighbour_blocks" in reasons, reasons
    assert flow.writes() == []


def test_only_an_observed_dns_restart_asks_for_neighbours() -> None:
    """The neighbours without data are asked for an observed DNS restart
    only; the routers that might hang behind (docs 18.12) for every action
    that needs the count of routers behind; any other action asks none."""
    engine: Any = he.HealEngine.__new__(he.HealEngine)

    def rec(action_type: str, **params: str) -> Any:
        return type("R", (), {"action_type": action_type, "params": params})()

    dnsmasq, odhcpd = (
        rec("service.restart", service="dnsmasq"),
        rec("service.restart", service="odhcpd"),
    )
    assert he._asks_neighbours(dnsmasq)
    assert not he._asks_neighbours(odhcpd)
    for record in (dnsmasq, odhcpd, rec("router.reboot")):
        assert he._asks_placement(record)
    radio = rec("wifi.radio_restart", radio="radio0")
    assert not he._asks_neighbours(radio) and not he._asks_placement(radio)
    assert he.HealEngine.neighbours_to_confirm(engine, radio) == frozenset()
    # asked, but nothing readable (no hass): unknown, never "none"
    assert he.HealEngine.neighbours_to_confirm(engine, odhcpd) is None


# ---------------------------------------------------------------------------
# the routes
# ---------------------------------------------------------------------------


async def test_the_action_view_names_the_neighbours(http: Http) -> None:
    token = _neighbour(http.flow)
    record = await _waiting(http)
    status, body = await http.get(f"{hv.BASE_URL}/actions/{record.action_id}")
    assert status == 200
    assert body["neighbours_to_confirm"] == [
        {"token": token, "name": "Laden-AP", "reasons": ["dns", "placement"]}
    ]


@pytest.mark.parametrize("title", ["192.0.2.70", "ap7.lan", "Router e-neighbour"])
async def test_an_address_like_name_is_left_out(http: Http, title: str) -> None:
    token = _neighbour(http.flow, title=title)
    record = await _waiting(http)
    _status, body = await http.get(f"{hv.BASE_URL}/actions/{record.action_id}")
    assert body["neighbours_to_confirm"] == [
        {"token": token, "name": None, "reasons": ["dns", "placement"]}
    ]


async def test_the_device_name_is_the_neighbour_name(http: Http) -> None:
    """Review P2-3: the same sources as the router name, best first: the
    name the user gave the device, the device's name, the entry title."""
    token = _neighbour(http.flow, title="Router-Titel")
    record = await _waiting(http)
    path = f"{hv.BASE_URL}/actions/{record.action_id}"
    for device, name in (
        (SimpleNamespace(name_by_user="Laden", name="aP6"), "Laden"),
        (SimpleNamespace(name_by_user=None, name="aP6"), "aP6"),
        (
            SimpleNamespace(name_by_user="192.0.2.70", name="ap6.example"),
            "Router-Titel",
        ),
        (None, "Router-Titel"),
    ):
        with patch.object(
            hv,
            "device_for_entry",
            lambda _reg, eid, d=device: d if eid == NEIGHBOUR else None,
        ):
            _status, body = await http.get(path)
        assert body["neighbours_to_confirm"] == [
            {"token": token, "name": name, "reasons": ["dns", "placement"]}
        ]


async def test_equal_neighbour_names_get_their_short_code(http: Http) -> None:
    """Review P2-3: two routers of the same name are told apart by the
    start of their token; a unique name stays as it is."""
    flow = http.flow
    a = _neighbour(flow, title="AP", entry_id="e-neighbour-a", host="192.0.2.71")
    b = _neighbour(flow, title="AP", entry_id="e-neighbour-b", host="192.0.2.72")
    c = _neighbour(flow, title="Garten", entry_id="e-neighbour-c", host="192.0.2.73")
    record = await _waiting(http)
    _status, body = await http.get(f"{hv.BASE_URL}/actions/{record.action_id}")
    names = {n["token"]: n["name"] for n in body["neighbours_to_confirm"]}
    assert names[c] == "Garten"
    assert names[a] != names[b]
    for token in (a, b):
        assert names[token].startswith("AP (")
        assert token[:6] in names[token]
        assert len(names[token]) <= hv.ROUTER_NAME_MAX


def test_long_equal_names_stay_within_the_limit() -> None:
    long = "x" * hv.ROUTER_NAME_MAX
    rows = [("n00000000000000a1", long), ("n00000000000000b2", long)]
    out = hv._unique_names(rows)
    assert len(set(out)) == 2
    assert all(n is not None and len(n) <= hv.ROUTER_NAME_MAX for n in out)
    # the same short start: a longer piece of the token tells them apart
    same = [("n0000000000000001", "AP"), ("n0000000000000002", "AP")]
    assert len(set(hv._unique_names(same))) == 2
    assert hv._unique_names([("n0000000000000001", None)] * 1) == [None]


async def test_without_neighbours_the_view_lists_none(http: Http) -> None:
    record = await _waiting(http)
    _status, body = await http.get(f"{hv.BASE_URL}/actions/{record.action_id}")
    assert body["neighbours_to_confirm"] == []


@pytest.mark.parametrize(
    "value",
    [
        "n0000000000000001",
        [1],
        ["n000000000000001"],
        ["n0000000000000001", "n0000000000000001"],
        [f"n{i:016x}" for i in range(hpf.NEIGHBOURS_MAX + 1)],
    ],
)
async def test_the_route_checks_the_confirmed_tokens(http: Http, value: Any) -> None:
    flow = http.flow
    _neighbour(flow)
    record = await _waiting(http)
    body = dict(_approve_body(record), neighbours_confirmed=value)
    status, _answer = await http.post(url(record.action_id, "approve"), body)
    assert status == 400
    await flow.idle()
    assert flow.writes() == []


async def test_the_route_approves_with_the_confirmed_neighbours(http: Http) -> None:
    flow = http.flow
    token = _neighbour(flow)
    record = await _waiting(http)
    path = url(record.action_id, "approve")
    status, answer = await http.post(path, _approve_body(record))
    assert status == 409
    assert answer["details"]["reason"] == "neighbours_not_acknowledged"
    with _no_ssh():
        status, answer = await http.post(
            path, dict(_approve_body(record), neighbours_confirmed=[token])
        )
        assert status == 200 and answer["code"] == "approved", answer
        await flow.idle()
    assert len(flow.writes()) == 1
