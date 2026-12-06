"""Self-Healing C2-F: the manual presses get their own audit module (K1-7).

Plan ``docs/plans/2026-12-06-self-healing-c2-schreibweg.md`` section 7: the
presses of the existing buttons and switches (``heal_guard``) write under
the module ``self_healing_manual`` with the prefix ``self_healing_manual.``
instead of sharing the module ``self_healing`` with the engine's journal.
Both audit rings grow by one module share so no owner's guaranteed share
gets smaller (general ring 1100 -> 1200, eight shares of 100, core 400;
module entries of the security ring 500 -> 800 = 8 x 100).

Old entries (``self_healing.manual.action`` of the module ``self_healing``)
stay readable: they are restored unchanged, counted for their old owner and
the Time Machine still files them as audit marks.

K1-6 (Security veto from severity ``warning``) is tested here for the
preflight fact as well; the engine's count is in
``tests/test_heal_events_audit_v1530.py::test_which_findings_count``.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from core_testkit import FakeDisks, make_hass

from custom_components.openwrt_router import core_models as cm
from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_guard as hg
from custom_components.openwrt_router import heal_journal as hj
from custom_components.openwrt_router import heal_preflight as hpf
from custom_components.openwrt_router import tm_sources as src
from custom_components.openwrt_router.core_audit import AuditLog
from custom_components.openwrt_router.core_models import AuditRing, CoreEventType
from custom_components.openwrt_router.router_identity import router_id_for_entry

R1 = router_id_for_entry("e1")
LEGACY_TYPE = "self_healing.manual.action"
# every module that writes to the audit since C2-F, with its prefix
EIGHT_MODULES = (
    ("config_manager", "config_manager."),
    ("net_diagnostics", "net_diagnostics."),
    ("security_center", "security_center."),
    ("time_machine", "time_machine."),
    ("traffic_analytics", "traffic_analytics."),
    ("wifi_rf", "wifi_rf."),
    (hj.MODULE, hj.EVENT_PREFIX),
    (hg.AUDIT_MODULE, hg.AUDIT_PREFIX),
)


@pytest.fixture
def disks():
    with FakeDisks().patch() as fake:
        yield fake


async def _log(hass=None) -> AuditLog:
    log = AuditLog(hass or make_hass())
    await log.async_load()
    return log


def _emit(
    log: AuditLog, module: str, prefix: str, count: int, *, security: bool = False
) -> list[str]:
    event_type = hg.EVENT_MANUAL_ACTION if module == hg.AUDIT_MODULE else None
    event_type = event_type or f"{prefix}sample"
    return [
        log.emit(
            event_type,
            source=module,
            router_id=R1,
            data={"i": i},
            security_relevant=security,
        ).event.event_id
        for i in range(count)
    ]


def _ids(log: AuditLog, ring: AuditRing, source: str) -> set[str]:
    return {e.event_id for e in log.events(ring=ring) if e.source == source}


# -- names -------------------------------------------------------------------------


def test_presses_have_their_own_module_and_prefix() -> None:
    assert hg.AUDIT_MODULE == "self_healing_manual"
    assert hg.AUDIT_PREFIX == "self_healing_manual."
    assert hg.EVENT_MANUAL_ACTION == "self_healing_manual.action"
    assert hg.EVENT_MANUAL_ACTION.startswith(hg.AUDIT_PREFIX)
    # not the engine's module, not below the engine's prefix (K1-4 ready:
    # ``self_healing.`` can become the engine's fixed prefix without
    # making the presses throw)
    assert hg.AUDIT_MODULE != hj.MODULE
    assert not hg.AUDIT_PREFIX.startswith(hj.EVENT_PREFIX)
    assert not hj.EVENT_PREFIX.startswith(hg.AUDIT_PREFIX)
    # the old type is kept as a name so readers can still file it
    assert hg.LEGACY_EVENT_MANUAL_ACTION == LEGACY_TYPE
    assert LEGACY_TYPE.startswith(hj.EVENT_PREFIX)


def test_ring_sizes_fit_eight_module_shares() -> None:
    assert cm.AUDIT_MODULE_SHARE == 100
    assert cm.AUDIT_SHARED_MODULES == 8
    assert cm.AUDIT_CORE_SHARE == 400  # the core's share is unchanged
    assert cm.AUDIT_MAX_EVENTS == 1200
    assert cm.AUDIT_CORE_SHARE + cm.AUDIT_SHARED_MODULES * cm.AUDIT_MODULE_SHARE == (
        cm.AUDIT_MAX_EVENTS
    )
    assert cm.SECURITY_AUDIT_MAX_EVENTS == 500  # core entries: unchanged
    assert cm.SECURITY_MODULE_QUOTA == 100
    assert cm.SECURITY_MODULE_MAX_EVENTS == 800
    assert cm.SECURITY_MODULE_MAX_EVENTS == (
        cm.AUDIT_SHARED_MODULES * cm.SECURITY_MODULE_QUOTA
    )
    assert len(EIGHT_MODULES) == cm.AUDIT_SHARED_MODULES


# -- security ring -----------------------------------------------------------------


async def test_security_ring_presses_and_engine_keep_their_own_quota(disks) -> None:
    """A flood of presses costs only the presses' own oldest entries: the
    engine's security entries (EXECUTING and friends) and the core stay."""
    log = await _log()
    log.register_event_prefix(hj.EVENT_PREFIX, module=hj.MODULE)
    log.register_event_prefix(hg.AUDIT_PREFIX, module=hg.AUDIT_MODULE)
    core = {
        log.emit(
            CoreEventType.ROUTER_REGISTERED, router_id=R1, security_relevant=True
        ).event.event_id
        for _ in range(5)
    }
    engine = set(_emit(log, hj.MODULE, hj.EVENT_PREFIX, 100, security=True))
    presses = _emit(log, hg.AUDIT_MODULE, hg.AUDIT_PREFIX, 150, security=True)
    assert _ids(log, AuditRing.SECURITY, hj.MODULE) == engine
    assert _ids(log, AuditRing.SECURITY, hg.AUDIT_MODULE) == set(presses[50:])
    assert core <= {e.event_id for e in log.events(ring=AuditRing.SECURITY)}
    assert log.summary()["security_module_evicted"] == {hg.AUDIT_MODULE: 50}
    # and the other way round: the engine's flood never takes a press
    kept = _ids(log, AuditRing.SECURITY, hg.AUDIT_MODULE)
    _emit(log, hj.MODULE, hj.EVENT_PREFIX, 300, security=True)
    assert _ids(log, AuditRing.SECURITY, hg.AUDIT_MODULE) == kept


async def test_security_ring_holds_eight_full_module_quotas(disks) -> None:
    log = await _log()
    ids = {}
    for module, prefix in EIGHT_MODULES:
        log.register_event_prefix(prefix, module=module)
        ids[module] = set(_emit(log, module, prefix, 100, security=True))
    assert log.summary()["security_module_total"] == cm.SECURITY_MODULE_MAX_EVENTS
    assert log.summary()["security_module_evicted"] == {}
    for module, _prefix in EIGHT_MODULES:
        assert _ids(log, AuditRing.SECURITY, module) == ids[module]


# -- general ring ------------------------------------------------------------------


async def test_general_ring_holds_core_and_eight_full_shares(disks) -> None:
    log = await _log()
    core = {
        log.emit(CoreEventType.ROUTER_REGISTERED, router_id=R1).event.event_id
        for _ in range(cm.AUDIT_CORE_SHARE)
    }
    ids = {}
    for module, prefix in EIGHT_MODULES:
        log.register_event_prefix(prefix, module=module)
        ids[module] = set(_emit(log, module, prefix, cm.AUDIT_MODULE_SHARE))
    assert log.ring_size(AuditRing.GENERAL) == cm.AUDIT_MAX_EVENTS
    assert log.stats["evicted_general"] == 0  # exactly full: nothing went
    # the engine writes on: only its own oldest go, never a press
    _emit(log, hj.MODULE, hj.EVENT_PREFIX, 30)
    assert log.summary()["general_evicted"] == {hj.MODULE: 30}
    assert _ids(log, AuditRing.GENERAL, hg.AUDIT_MODULE) == ids[hg.AUDIT_MODULE]
    assert core <= {e.event_id for e in log.events(ring=AuditRing.GENERAL)}
    # presses write on: only their own oldest go, never the engine's
    engine = _ids(log, AuditRing.GENERAL, hj.MODULE)
    _emit(log, hg.AUDIT_MODULE, hg.AUDIT_PREFIX, 10)
    assert _ids(log, AuditRing.GENERAL, hj.MODULE) == engine
    assert log.summary()["general_evicted"] == {hj.MODULE: 30, hg.AUDIT_MODULE: 10}


# -- old entries -------------------------------------------------------------------


async def test_old_press_entries_stay_readable(disks) -> None:
    """A store written before C2-F holds presses as ``self_healing.manual.``
    entries of the module ``self_healing``: they are restored unchanged,
    counted for their old owner and nothing is dropped on load."""
    hass = make_hass()
    log = await _log(hass)
    log.register_event_prefix("self_healing.manual.", module=hj.MODULE)
    old = log.emit(
        LEGACY_TYPE, source=hj.MODULE, router_id=R1, security_relevant=True
    ).event.to_dict()
    stored = {
        "general": [],
        "security": [{**old, "event_id": f"evt_{i:032x}"} for i in range(60)],
    }
    again = AuditLog(hass)
    again._restore(stored)
    restored = again.events(ring=AuditRing.SECURITY, types=[LEGACY_TYPE], limit=None)
    assert len(restored) == 60
    assert {e.source for e in restored} == {hj.MODULE}
    assert again.stats["module_security_evicted"] == 0
    # new presses go under the new module beside them and, over their
    # quota, push out only their own oldest: the old ones stay
    again.register_event_prefix(hg.AUDIT_PREFIX, module=hg.AUDIT_MODULE)
    _emit(again, hg.AUDIT_MODULE, hg.AUDIT_PREFIX, 150, security=True)
    assert again.summary()["security_module_evicted"] == {hg.AUDIT_MODULE: 50}
    assert (
        len(again.events(ring=AuditRing.SECURITY, types=[LEGACY_TYPE], limit=None))
        == 60
    )


def test_time_machine_files_old_and_new_press_types() -> None:
    assert ("self_healing.", "audit_event") in src._MODULE_KINDS
    assert ("self_healing_manual.", "audit_event") in src._MODULE_KINDS
    assert src.audit_kind(hg.EVENT_MANUAL_ACTION) == "audit_event"
    assert src.audit_kind(LEGACY_TYPE) == "audit_event"
    assert src.audit_kind("self_healing.action_proposed") == "audit_event"


def test_press_entry_carries_no_network_identity() -> None:
    """Closed codes and flags only (AK9): no MAC, IP or host name keys."""
    press = SimpleNamespace(
        action=hg.ManualAction.SERVICE_RESTART,
        target="dnsmasq",
        on_hold=False,
        hold_reason=None,
        lock=hg.LockMode.TAKEN,
        interrupted=False,
    )
    data = hg.audit_data(press, hg.ManualResult.OK)  # type: ignore[arg-type]
    banned = {"mac", "ip", "ipaddr", "host", "hostname", "address", "token"}
    assert not banned & {k.lower() for k in data}


# -- K1-6: the preflight fact counts findings from severity warning ----------------


def _center(**incidents):
    return SimpleNamespace(enabled=True, ready=True, incidents=incidents)


def _finding(severity, router_id=R1, status="open"):
    inc = {"router_id": router_id, "status": status}
    if severity is not ...:
        inc["severity"] = severity
    return inc


@pytest.mark.parametrize(
    ("severity", "counted"),
    [
        ("info", 0),
        ("warning", 1),
        ("critical", 1),
        (..., 1),  # no severity: unknown, still a veto
        (None, 1),
        ("bogus", 1),  # unknown severity: still a veto
    ],
    ids=["info", "warning", "critical", "missing", "none", "unknown"],
)
def test_preflight_security_fact_from_warning(severity, counted) -> None:
    sources = SimpleNamespace(security=_center(a=_finding(severity)))
    fact = hpf._security_fact(sources, R1)
    assert fact.value == counted


def test_engine_and_preflight_count_alike() -> None:
    """The engine's fact is never laxer than the preflight's (K1-6): the
    same findings give the same count in both."""
    incidents = {
        "a": _finding("info"),
        "b": _finding("warning"),
        "c": _finding("critical", router_id=None),
        "d": _finding(...),
        "e": _finding("bogus"),
        "f": _finding("info", router_id=None),
        "g": _finding("critical", status="resolved"),
    }
    center = SimpleNamespace(loaded=True, enabled=True, ready=True, incidents=incidents)
    engine = SimpleNamespace(_security_center=lambda: center)
    counted = he.HealEngine.open_security_findings(engine, R1)  # type: ignore[arg-type]
    fact = hpf._security_fact(SimpleNamespace(security=center), R1)
    assert counted == fact.value == 4
