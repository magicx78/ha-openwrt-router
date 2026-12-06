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

What still blocks: a LOADED neighbour with a stale or missing poll, a
neighbour that uses or hands out the router's address, a neighbour without
data that the preflight facts do not list, an unreadable entry list.

Router names are roles; addresses are documentation values.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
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
    by the user, or a setup that keeps failing (``setup_retry``)."""
    live.as_ap()
    neighbour = live.world.hass.config_entries.async_get_entry(E2)
    if how == "disabled":
        neighbour.disabled_by = "user"
    else:
        neighbour.state = ConfigEntryState.SETUP_RETRY
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    [record] = live.dns_records()
    return record


@pytest.mark.usefixtures("quiet_security")
@pytest.mark.parametrize("how", ["disabled", "setup_retry"])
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
@pytest.mark.parametrize("case", ["stale", "no_runtime_data", "loaded_stale"])
async def test_a_loaded_neighbour_with_a_gap_still_blocks(
    live: Live, case: str
) -> None:
    """A LOADED neighbour whose poll is old or missing is a temporary gap:
    it blocks as before (no confirmation is offered)."""
    other = live.as_ap()
    neighbour = live.world.hass.config_entries.async_get_entry(E2)
    await live.diagnostics()
    await dnsmasq_fails(live)
    live.internet()
    if case == "no_runtime_data":
        neighbour.runtime_data = None
    else:
        if case == "loaded_stale":
            neighbour.state = ConfigEntryState.LOADED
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
        assert he.is_unconfirmed_neighbour(entry) is True
    entry.state = ConfigEntryState.LOADED
    entry.disabled_by = "user"
    assert he.is_unconfirmed_neighbour(entry) is True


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
    assert he.unconfirmed_neighbour_tokens(broken, "own") is None
    assert he.unconfirmed_neighbour_names(broken, "own") is None
    many = [FakeEntry(f"e-{i}") for i in range(hpf.NEIGHBOURS_MAX + 1)]
    for entry in many:
        entry.disabled_by = "user"
    crowded: Any = _Hass(many)
    assert he.unconfirmed_neighbour_tokens(crowded, "own") is None
    assert he.unconfirmed_neighbour_names(crowded, "own") is None
    fits: Any = _Hass(many[:-1])
    assert len(he.unconfirmed_neighbour_tokens(fits, "own") or ()) == len(many) - 1


# ---------------------------------------------------------------------------
# the fingerprint and the fact
# ---------------------------------------------------------------------------


def test_only_a_set_to_confirm_enters_the_fingerprint() -> None:
    unknown = pf_facts(
        dns_neighbours_unconfirmed=hpf.unknown("neighbours_unknown", "t")
    )
    empty = pf_facts(dns_neighbours_unconfirmed=())
    one = pf_facts(dns_neighbours_unconfirmed=("n0000000000000001",))
    other = pf_facts(dns_neighbours_unconfirmed=("n0000000000000002",))
    two = pf_facts(
        dns_neighbours_unconfirmed=("n0000000000000001", "n00000000000000a2")
    )
    before = pf_facts()  # the facts of before this fix (field not collected)
    fp = hpf.state_fingerprint
    assert fp(unknown) == fp(empty) == fp(before)
    assert len({fp(empty), fp(one), fp(other), fp(two)}) == 4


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


def _neighbour(flow: Flow, *, title: str = "Laden-AP") -> str:
    """A second router entry, disabled by the user; its token. The flow's
    facts source lists it like the collector does."""
    entry = FakeEntry(NEIGHBOUR, host="192.0.2.70", title=title)
    entry.disabled_by = "user"
    flow.engine.hass.entries.append(entry)
    token = hpf.neighbour_token(NEIGHBOUR)
    flow.source.over["dns_neighbours_unconfirmed"] = (token,)
    return token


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


def test_only_an_observed_dns_restart_asks_for_neighbours() -> None:
    engine: Any = he.HealEngine.__new__(he.HealEngine)
    record: Any = type(
        "R", (), {"action_type": "service.restart", "params": {"service": "odhcpd"}}
    )()
    assert he.HealEngine.neighbours_to_confirm(engine, record) == frozenset()
    record.action_type = "router.reboot"
    record.params = {}
    assert he.HealEngine.neighbours_to_confirm(engine, record) == frozenset()


# ---------------------------------------------------------------------------
# the routes
# ---------------------------------------------------------------------------


async def test_the_action_view_names_the_neighbours(http: Http) -> None:
    token = _neighbour(http.flow)
    record = await _waiting(http)
    status, body = await http.get(f"{hv.BASE_URL}/actions/{record.action_id}")
    assert status == 200
    assert body["neighbours_to_confirm"] == [{"token": token, "name": "Laden-AP"}]


@pytest.mark.parametrize("title", ["192.0.2.70", "ap7.lan", "Router e-neighbour"])
async def test_an_address_like_name_is_left_out(http: Http, title: str) -> None:
    token = _neighbour(http.flow, title=title)
    record = await _waiting(http)
    _status, body = await http.get(f"{hv.BASE_URL}/actions/{record.action_id}")
    assert body["neighbours_to_confirm"] == [{"token": token, "name": None}]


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
