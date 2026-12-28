"""Self-Healing: when a repair may run without asking (docs/self-healing.md §19).

Pure logic: no Home Assistant, no router, no store. ``heal_engine`` collects
:class:`AutoFacts` from memory, asks :func:`verdict` and - only with BOTH code
latches open (``WRITE_PATH_RELEASED`` and ``AUTO_HEAL_RELEASED``) and the
router set to Auto-Heal by an admin - starts the same guarded path an approved
repair takes. With a latch closed the verdict is only logged ("dry run").

The policy gate and its allowlist stay as they are (Q7: no entry above Risk
1). The automatic does not lower a risk class: it takes a repair the gate
decides ``requires_approval`` and replaces the single approval by the admin's
standing consent, for ONE closed kind of repair in the narrowest situation:
a stopped dnsmasq on a router nobody else depends on. Every fact that is
unknown refuses; a refusal always means "ask a person", never "try anyway".
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Final

# The repairs the automatic may run: action type and exact params. Closed on
# purpose; a new row needs its own review and its own hardware acceptance.
AUTO_REPAIRS: Final = (("service.restart", MappingProxyType({"service": "dnsmasq"})),)

# the fault must have lasted this long (nobody is working on it, no restart)
MIN_FAULT_AGE_S: Final = 600.0
# a manual write this long before the fault, or since: a person is at work
MANUAL_QUIET_S: Final = 1800.0
WINDOW_S: Final = 86400.0
MAX_PER_ROUTER_24H: Final = 1
MAX_FLEET_24H: Final = 2
# Why the policy may have raised the risk and the automatic still acts.
# ``dependants_lower_bound``: a router whose place in the tree is only inferred
# might hang behind this one. A restart of dnsmasq cuts no path, so that place
# does not matter; who uses the service does, and that is proven router by
# router (``dependant_routers``, ``routers_to_confirm``). Docs 19.3.
TOLERATED_RISK_REASONS: Final = frozenset(
    {"clients_affected", "dependants_lower_bound"}
)
MEDIUM: Final = 2
LOG_MAX: Final = 50
LOG_REASONS_MAX: Final = 16

# Refusals, in the order they are reported.
NO_REPAIR: Final = "auto_no_repair"
NOT_IN_SET: Final = "auto_not_in_set"
NOT_APPROVABLE: Final = "auto_not_approvable"
RISK_RAISED: Final = "auto_risk_raised"
FAULT_UNPROVEN: Final = "auto_fault_unproven"
OTHERS_DEPEND: Final = "auto_others_depend"
ROUTERS_UNCLEAR: Final = "auto_routers_unclear"
DHCP_SERVER: Final = "auto_dhcp_server"
CONFIG_CHANGED: Final = "auto_config_changed"
MAINTENANCE: Final = "auto_maintenance"
MANUAL_CHANGE: Final = "auto_manual_change"
SEVERAL_ROUTERS: Final = "auto_several_routers"
REPAIR_RUNNING: Final = "auto_repair_running"
TRIED_ALREADY: Final = "auto_tried_already"
LIMIT_ROUTER: Final = "auto_limit_router"
LIMIT_FLEET: Final = "auto_limit_fleet"
LOOP_BLOCKED: Final = "auto_loop_blocked"
SECURITY: Final = "auto_security_finding"
CHECK_BLOCKED: Final = "auto_check_blocked"
TOO_YOUNG: Final = "auto_too_young"
REASONS: Final = (
    NO_REPAIR,
    NOT_IN_SET,
    NOT_APPROVABLE,
    RISK_RAISED,
    FAULT_UNPROVEN,
    OTHERS_DEPEND,
    ROUTERS_UNCLEAR,
    DHCP_SERVER,
    CONFIG_CHANGED,
    MAINTENANCE,
    MANUAL_CHANGE,
    SEVERAL_ROUTERS,
    REPAIR_RUNNING,
    TRIED_ALREADY,
    LIMIT_ROUTER,
    LIMIT_FLEET,
    LOOP_BLOCKED,
    SECURITY,
    CHECK_BLOCKED,
    TOO_YOUNG,
)

# Outcomes of the dry run
WOULD_REPAIR: Final = "would_repair"
WAITING: Final = "waiting"
ASK: Final = "ask"
STARTED: Final = "started"
GONE: Final = "gone"  # the fault ended before it was old enough to act
OUTCOMES: Final = frozenset({WOULD_REPAIR, WAITING, ASK, STARTED, GONE})


@dataclass(frozen=True, kw_only=True, slots=True)
class AutoFacts:
    """What is known about one possible automatic repair (None: unknown)."""

    action_type: str | None = None
    params: Mapping[str, Any] = field(default_factory=dict)
    requires_approval: bool = False  # exactly this decision of the gate
    risk_class: int | None = None
    risk_reasons: tuple[str, ...] = ()
    service_fault: bool | None = None  # enabled and not running, fresh poll
    dependant_routers: int | None = None
    dependant_clients: int | None = None
    dependants_behind: int | None = None
    # routers without current data: whether they use the service is not proven
    routers_to_confirm: int | None = None
    dhcp_pools: int | None = None  # active pools in the saved configuration
    config_unapplied: bool | None = None
    config_change_24h: bool | None = None
    in_maintenance: bool | None = None
    fault_age_s: float | None = None
    manual_write: bool | None = None
    other_routers_same_fault: int | None = None
    repair_running: bool | None = None
    tried: bool | None = None
    router_24h: int | None = None
    fleet_24h: int | None = None
    loop_blocked: bool | None = None
    findings: int | None = None
    blocking_checks: tuple[str, ...] | None = None


@dataclass(frozen=True, kw_only=True, slots=True)
class AutoVerdict:
    """``reasons`` empty: the automatic may repair."""

    reasons: tuple[str, ...]
    checks: tuple[str, ...] = ()  # the preflight checks that block

    @property
    def allowed(self) -> bool:
        """Nothing speaks against it."""
        return not self.reasons

    @property
    def outcome(self) -> str:
        """What the dry run says: only the fault's age is worth waiting for."""
        if self.allowed:
            return WOULD_REPAIR
        return WAITING if self.reasons == (TOO_YOUNG,) else ASK


def _below(value: Any, limit: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < limit


def in_set(action_type: Any, params: Any) -> bool:
    """The repair is one of :data:`AUTO_REPAIRS`, params exactly."""
    return isinstance(params, Mapping) and any(
        action_type == kind and dict(params) == dict(want)
        for kind, want in AUTO_REPAIRS
    )


def verdict(f: AutoFacts) -> AutoVerdict:
    """Every reason against an automatic repair (unknown always refuses)."""
    if f.action_type is None:
        return AutoVerdict(reasons=(NO_REPAIR,))
    ok = {
        NOT_IN_SET: in_set(f.action_type, f.params),
        NOT_APPROVABLE: f.requires_approval is True,
        RISK_RAISED: f.risk_class == MEDIUM
        and set(f.risk_reasons) <= TOLERATED_RISK_REASONS,
        FAULT_UNPROVEN: f.service_fault is True,
        OTHERS_DEPEND: all(
            _below(n, 1)
            for n in (f.dependant_routers, f.dependant_clients, f.dependants_behind)
        ),
        ROUTERS_UNCLEAR: _below(f.routers_to_confirm, 1),
        DHCP_SERVER: _below(f.dhcp_pools, 1),
        # both are "changed" or "not known" in operation: a known change
        # refuses, an unknown one is covered by the empty pool list (a
        # restart puts no DHCP server into the network) and by nobody
        # depending on the service
        CONFIG_CHANGED: f.config_unapplied is not True
        and f.config_change_24h is not True,
        MAINTENANCE: f.in_maintenance is False,
        MANUAL_CHANGE: f.manual_write is False,
        SEVERAL_ROUTERS: _below(f.other_routers_same_fault, 1),
        REPAIR_RUNNING: f.repair_running is False,
        TRIED_ALREADY: f.tried is False,
        LIMIT_ROUTER: _below(f.router_24h, MAX_PER_ROUTER_24H),
        LIMIT_FLEET: _below(f.fleet_24h, MAX_FLEET_24H),
        LOOP_BLOCKED: f.loop_blocked is False,
        SECURITY: _below(f.findings, 1),
        CHECK_BLOCKED: f.blocking_checks == (),
        TOO_YOUNG: f.fault_age_s is not None and f.fault_age_s >= MIN_FAULT_AGE_S,
    }
    return AutoVerdict(
        reasons=tuple(r for r in REASONS if ok.get(r, True) is not True),
        checks=f.blocking_checks or (),
    )


def _code_ok(value: Any) -> bool:
    return isinstance(value, str) and 0 < len(value) <= 96 and value.isascii()


def clean_entry(raw: Any) -> dict[str, Any] | None:
    """One row of the dry-run log as stored (None: damaged, dropped)."""
    if not isinstance(raw, Mapping):
        return None
    first, last = raw.get("first_at"), raw.get("last_at")
    if any(
        isinstance(t, bool) or not isinstance(t, int | float) or not 0 < t < 1e11
        for t in (first, last)
    ):
        return None
    if raw.get("outcome") not in OUTCOMES or not all(
        _code_ok(raw.get(k)) for k in ("key", "router_id")
    ):
        return None
    lists: dict[str, list[str]] = {}
    for name in ("reasons", "checks"):
        value = raw.get(name)
        if not isinstance(value, list) or not all(_code_ok(v) for v in value):
            return None
        lists[name] = value[:LOG_REASONS_MAX]
    repair = raw.get("repair_id")
    if repair is not None and not _code_ok(repair):
        return None
    return {
        "key": raw["key"],
        "router_id": raw["router_id"],
        "outcome": raw["outcome"],
        **lists,
        "first_at": first,
        "last_at": last,
        "repair_id": repair,
    }


def clean_log(raw: Any) -> list[dict[str, Any]]:
    """The readable rows, the newest :data:`LOG_MAX`."""
    if not isinstance(raw, Iterable) or isinstance(raw, str | bytes | Mapping):
        return []
    rows = [row for row in map(clean_entry, raw) if row is not None]
    return rows[-LOG_MAX:]


def note(
    log: list[dict[str, Any]],
    *,
    key: str,
    router_id: str,
    result: AutoVerdict,
    now: float,
    started: str | None = None,
) -> bool:
    """Write ``result`` of one fault (``key``) into the log, one row per
    fault; True when a row changed (a repeat of the same answer does not)."""
    new = {
        "outcome": STARTED if started is not None else result.outcome,
        "reasons": list(result.reasons)[:LOG_REASONS_MAX],
        "checks": list(result.checks)[:LOG_REASONS_MAX],
    }
    for row in log:
        if row["key"] != key:
            continue
        if row["outcome"] == STARTED:
            return False  # what really happened stays
        if all(row[k] == v for k, v in new.items()):
            return False
        row.update(new, last_at=now, repair_id=started)
        return True
    log.append(
        {
            "key": key,
            "router_id": router_id,
            **new,
            "first_at": now,
            "last_at": now,
            "repair_id": started,
        }
    )
    del log[:-LOG_MAX]
    return True


def close_waiting(log: list[dict[str, Any]], open_keys: set[str], now: float) -> bool:
    """Rows still "waiting" whose fault is over; True when one changed."""
    changed = False
    for row in log:
        if row["outcome"] == WAITING and row["key"] not in open_keys:
            row.update(outcome=GONE, last_at=now)
            changed = True
    return changed
