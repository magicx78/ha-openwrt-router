"""Self-Healing: what it would know for a dnsmasq restart, per router.

The body of the admin route ``facts`` (``heal_views.SelfHealingFactsView``):
per router its place in Network Intelligence's tree and the facts
Self-Healing derives for ``service.restart`` of ``dnsmasq`` (the one
executable action) - each as its value or ``"unknown"`` with the reason
code. Built from what Home Assistant holds in memory
(``heal_preflight.collect_preflight_facts``, the pure ``run_preflight``,
``heal_engine.service_dependants``): no router call, no record, no state
change, nothing written. Router ids and the names the caller passes in
(``heal_views.router_name``: never an address) are the only identifiers;
no entry id, address or host name.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping
from typing import Any, Final

from homeassistant.core import HomeAssistant

from . import heal_preflight as hpf
from .heal_engine import HealEngine, service_dependants

_LOGGER = logging.getLogger(__name__)

PREVIEW_ACTION: Final = "service.restart"
PREVIEW_SERVICE: Final = "dnsmasq"
UNKNOWN: Final = "unknown"
# the preflight facts shown as they are (value or unknown + reason)
FACT_NAMES: Final = (
    "dependants",
    "upstream_hops",
    "related_repairs",
    "uplink_incidents",
    "uplink_incidents_ignored",
    "degraded_dependants",
    "degraded_dependants_ignored",
    "ni_maintenance",
    "component_windows",
    "held",
    "fleet_paused",
)


def _shown(value: Any, reason: str | None) -> dict[str, Any]:
    """A value, or ``"unknown"`` with its reason code."""
    if value is None:
        return {"value": UNKNOWN, "reason": reason or "unknown"}
    if isinstance(value, tuple):
        value = list(value)
    return {"value": value, "reason": None}


def _fact(fact: hpf.Fact) -> dict[str, Any]:
    return _shown(fact.value, fact.reason)


def _lower_bound(
    fact: hpf.Fact, token_names: Mapping[str, str | None]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """``dependants_sure`` (True: a sure count, False: a lower bound) and
    ``dependants_unconfirmed`` (the routers that make it a lower bound, by
    name; docs 18.12), each as a value or unknown with its reason."""
    tokens = fact.value
    if not isinstance(tokens, tuple):
        return _shown(None, fact.reason), _shown(None, fact.reason)
    return (
        _shown(not tokens, None),
        _shown([{"token": t, "name": token_names.get(t)} for t in tokens], None),
    )


def router_facts(
    hass: HomeAssistant,
    router_id: str,
    token_names: Mapping[str, str | None] | None = None,
) -> dict[str, Any]:
    """The facts of ``router_id`` for a dnsmasq restart (memory only);
    ``token_names``: the display name of each router token (never an
    address)."""
    try:
        pf = hpf.collect_preflight_facts(hass, router_id)
    except hpf.PreflightError:
        return {"error": "facts_unavailable"}
    out = {name: _fact(getattr(pf, name)) for name in FACT_NAMES}
    out["dependants_sure"], out["dependants_unconfirmed"] = _lower_bound(
        pf.dependants_unconfirmed, token_names or {}
    )
    params = {"service": PREVIEW_SERVICE}
    try:
        risk = hpf.risk_context_for(pf, PREVIEW_ACTION, params)
        routers, unconfirmed, clients, why = service_dependants(
            hass, router_id, pf, risk.service_dependant_clients
        )
        result = hpf.run_preflight(pf, PREVIEW_ACTION, params)
    except Exception as err:  # noqa: BLE001 - shown as unknown, never raised
        _LOGGER.debug("Self-Healing preview: %s", type(err).__name__)
        return {**out, "error": "derivation_failed"}
    out["service_dependant_routers"] = _shown(routers, why)
    out["service_neighbours_unconfirmed"] = _shown(unconfirmed, why)
    out["service_dependant_clients"] = _shown(
        clients,
        "dependant_routers_unknown" if routers is None else "own_dns_role_unknown",
    )
    mgmt = result.check("management_path_available")
    out["management_path_available"] = {
        "value": mgmt.status.value,
        "reason": mgmt.reason,
    }
    return {
        "facts": out,
        "preflight_blocking": [
            f"{c.check}:{c.reason}" for c in result.checks if c.blocks
        ],
    }


def _topology(
    ni: Any, rid_of: Callable[[str], str | None], names: Mapping[str, str | None]
) -> tuple[dict[str, Any], dict[str, dict[str, Any]] | None]:
    """The summary and the rows by router id (None without a loaded NI)."""
    if ni is None or not getattr(ni, "loaded", False):
        return {"loaded": False}, None
    rows = ni.topology_rows()
    by_rid: dict[str, dict[str, Any]] = {}
    without_id = 0
    for entry_id, row in rows.items():
        rid = rid_of(entry_id)
        if rid is None:
            without_id += 1
            continue
        parent = row["parent"]
        parent_rid = None if parent is None else rid_of(parent)
        by_rid[rid] = {
            "known_to_ni": True,
            **row,
            "parent": None
            if parent is None
            else {"router_id": parent_rid, "name": names.get(parent_rid or "")},
        }
    summary = {
        "loaded": True,
        "routers": len(rows),
        "routers_without_place": sum(1 for r in rows.values() if not r["in_topology"]),
        "gateways": sum(1 for r in rows.values() if r["role"] == "gateway"),
        "routers_without_id": without_id,
    }
    return summary, by_rid


_NOT_IN_NI: Final[Mapping[str, Any]] = {
    "known_to_ni": False,
    "in_topology": False,
    "role": None,
    "parent": None,
    "edge": None,
    "depth": None,
    "behind": 0,
}


def facts_preview(
    hass: HomeAssistant,
    engine: HealEngine,
    router_ids: Iterable[str],
    names: Mapping[str, str | None],
    token_names: Mapping[str, str | None] | None = None,
) -> dict[str, Any]:
    """The route's body (without version and time)."""
    from .net_engine import async_get_engine  # looked up at call time

    ni = async_get_engine(hass)
    summary, rows = _topology(ni, engine.router_id_for_entry, names)
    ni_fleet: Any = UNKNOWN
    if rows is not None:
        ni_fleet = bool(ni.fleet_in_maintenance())
    routers = []
    for rid in router_ids:
        topology = None if rows is None else dict(rows.get(rid, _NOT_IN_NI))
        routers.append(
            {
                "router_id": rid,
                "name": names.get(rid),
                "topology": topology,
                **router_facts(hass, rid, token_names),
            }
        )
    return {
        "action": {"type": PREVIEW_ACTION, "service": PREVIEW_SERVICE},
        "topology": summary,
        "fleet": {
            "ni_fleet_maintenance": ni_fleet,
            "self_healing_fleet_paused": engine.fleet_paused(),
        },
        "routers": routers,
    }


__all__ = ["FACT_NAMES", "PREVIEW_ACTION", "PREVIEW_SERVICE", "facts_preview"]
