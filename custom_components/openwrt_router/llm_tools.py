"""LLM connector v1: the seven read-only tools (no ``homeassistant.helpers.llm``).

Plan 2026-12-07, concept section 4. One function per tool, each reading
only what Home Assistant already holds: ``coordinator.data`` of the loaded
router entries (never ``runtime_data.api``, never a refresh), the core's
router registry, and the read functions of the running modules (Network
Intelligence, Security Center, network diagnostics, Self-Healing, channel
plan, topology). Nothing here writes, starts a measurement or calls a
router.

Every value that leaves goes through a positive list: no dict of another
module is passed on, so a field added there later never reaches the LLM.
Routers are named by their core ``router_id`` (never an entry_id), clients
by ``device_ref`` (llm_output), foreign text only under ``untrusted``.

:func:`async_run_tool` is the one entry point (used by llm_api.py): it
checks the user (exists, active, admin), the rate limit and the arguments
(own checks with hard limits, no schema library), runs the tool, finishes
the answer (llm_output.finalize) and books it in the audit. Errors are
fixed codes; an exception is logged by type only. ``llm_actions`` hands its
own table to the same entry point; those tools additionally pass the limit
for actions and leave one audit entry each.
"""

from __future__ import annotations

import ipaddress
import logging
import math
import re
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, tzinfo
from typing import Any, Final

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import llm_output as out
from .const import (
    DOMAIN,
    OPTION_TRAFFIC_ENABLED,
    OPTION_WIFI_RF_ENABLED,
    is_switch_entry,
)
from .wifi_clients import service_running

_LOGGER = logging.getLogger(__name__)

# --- fixed error codes ------------------------------------------------------------------
ERROR_BAD_ARGUMENT: Final = "bad_argument"
ERROR_UNKNOWN_ROUTER: Final = "unknown_router"
ERROR_UNKNOWN_TOOL: Final = "unknown_tool"
ERROR_CORE_NOT_READY: Final = "core_not_ready"
ERROR_NOT_AUTHORIZED: Final = "not_authorized"
ERROR_RATE_LIMITED: Final = "rate_limited"
ERROR_ACTION_LIMIT: Final = "action_limit"
ERROR_INTERNAL: Final = "internal"

BANDS: Final = ("2.4g", "5g", "6g")
SEVERITIES: Final = ("info", "warning", "critical")
INCIDENT_SOURCES: Final = ("all", "network", "security", "diagnostics")
_SEVERITY_RANK: Final = {name: rank for rank, name in enumerate(SEVERITIES)}
_UPLINK_RELATIONSHIPS: Final = (
    "router_uplink",
    "lan_uplink",
    "wifi_uplink",
    "mesh_member",
)
# a code: no space, no sentence; anything else is dropped
_CODE_RE: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:+@/()-]{0,47}")
_ROUTER_ID_RE: Final = re.compile(r"rtr_[0-9a-f]{32}")
_MAC_RE: Final = re.compile(
    r"[0-9A-Fa-f]{2}(?:([:-])[0-9A-Fa-f]{2})(?:\1[0-9A-Fa-f]{2}){4}"
)
# looks like the start of a MAC: never a partial MAC search (concept 4.2)
_PARTIAL_MAC_RE: Final = re.compile(r"[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{0,2}){1,5}")
# a search of hex digits only (4 or more, separators allowed) could find a
# device by a piece of the MAC inside its host name: refused
_HEX_SEARCH_RE: Final = re.compile(r"(?:[0-9A-Fa-f][:\-._ ]*){3,}[0-9A-Fa-f]")
# digits and dots with at least one dot, up to three octets: an IPv4 prefix
_IPV4_PREFIX_RE: Final = re.compile(r"\d{1,3}(?:\.\d{1,3}){0,2}\.?")
_MAX_PORTS: Final = 24
_MAX_SERVICES: Final = 40
_MAX_RADIOS: Final = 16
_MAX_FINDINGS: Final = 8
_SOURCE_SCAN_LIMIT: Final = 200


class ToolError(Exception):
    """A tool answer that is a fixed error code, with a reason code if any."""

    def __init__(self, code: str, reason: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.reason = reason


@dataclass(frozen=True)
class Param:
    """One tool parameter (also the source of the probatio schema)."""

    name: str
    kind: str  # "text" | "int" | "choice"
    description: str
    required: bool = False
    default: Any = None
    minimum: int = 1
    maximum: int = 64
    choices: tuple[str, ...] = ()


@dataclass(frozen=True)
class ToolContext:
    """What a tool gets besides its arguments."""

    key: bytes | None
    wall: float
    tz: tzinfo
    user_id: str | None = None
    # an action notes here what it did, for its audit entry
    trace: dict[str, str] = field(default_factory=dict)


ToolFunc = Callable[[HomeAssistant, dict[str, Any], ToolContext], Awaitable[dict]]


@dataclass(frozen=True)
class ToolSpec:
    """Name, texts, parameters and function of one tool."""

    name: str
    title: str
    description: str
    params: tuple[Param, ...]
    run: ToolFunc
    needs_key: bool = False
    # an action (llm_actions): changes something or makes a router work
    action: bool = False
    # an action that can cut connections or replace something
    destructive: bool = False


# --- routers ------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Router:
    router_id: str
    entry: Any
    coordinator: Any
    data: Any
    record: Any

    @property
    def online(self) -> bool:
        return (
            self.data is not None
            and getattr(self.coordinator, "last_update_success", False) is True
        )

    @property
    def info(self) -> Mapping[str, Any]:
        info = getattr(self.data, "router_info", None)
        return info if isinstance(info, Mapping) else {}


@dataclass
class _Answer:
    """Sources and gaps collected while a tool runs."""

    sources: set[str] = field(default_factory=lambda: {"router_polls", "core_registry"})
    gaps: set[str] = field(default_factory=set)


def _fleet(hass: HomeAssistant) -> tuple[list[_Router], set[str]]:
    """The loaded router entries with their core router id, sorted by id.

    ToolError ``core_not_ready`` without a running core. Only the
    coordinator is read from ``runtime_data``.
    """
    from . import enterprise_core

    core = enterprise_core.async_get_core(hass)
    if core is None or getattr(core, "closed", False):
        raise ToolError(ERROR_CORE_NOT_READY)
    registry = core.registry
    gaps: set[str] = set()
    routers: list[_Router] = []
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        if is_switch_entry(entry):
            continue
        runtime = getattr(entry, "runtime_data", None)
        coordinator = getattr(runtime, "coordinator", None)
        router_id = registry.router_id_for_entry(entry.entry_id)
        if not isinstance(router_id, str) or not router_id:
            gaps.add("router_without_id")
            continue
        routers.append(
            _Router(
                router_id=router_id,
                entry=entry,
                coordinator=coordinator,
                data=getattr(coordinator, "data", None),
                record=registry.find(router_id),
            )
        )
    routers.sort(key=lambda r: r.router_id)
    return routers, gaps


def _online(routers: Iterable[_Router]) -> list[_Router]:
    """Routers whose last poll succeeded; their client data is current."""
    return [r for r in routers if r.online]


def _mark_offline(routers: Iterable[_Router], answer: _Answer) -> None:
    """Gap ``router_offline:<router_id>`` for every router with old data."""
    for router in routers:
        if router.data is not None and not router.online:
            answer.gaps.add(f"router_offline:{router.router_id}")


def _find_router(routers: list[_Router], wanted: str) -> _Router:
    """By router id, else by entry title, else by the title's last words.

    Upper and lower case do not matter. The last words ("ap3" for "Office-AP3")
    count only when exactly one router has them, so an action never picks one
    of several.
    """
    for router in routers:
        if router.router_id == wanted:
            return router
    titles = [
        (router, _words(getattr(router.entry, "title", None))) for router in routers
    ]
    folded = wanted.strip().casefold()
    for router, _title in titles:
        title = getattr(router.entry, "title", None)
        if isinstance(title, str) and title.strip().casefold() == folded:
            return router
    if words := _words(wanted):
        found = [r for r, title in titles if title[-len(words) :] == words]
        if len(found) == 1:
            return found[0]
    raise ToolError(ERROR_UNKNOWN_ROUTER)


def _words(value: Any) -> list[str]:
    return re.findall(r"[^\W_]+", value.casefold()) if isinstance(value, str) else []


# --- small value helpers -------------------------------------------------------------------


def _int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return int(value) if math.isfinite(value) else None


def _num(value: Any, digits: int = 1) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return round(float(value), digits) if math.isfinite(value) else None


def _code(value: Any) -> str | None:
    """A short machine code (state, type, version); anything else is None."""
    if not isinstance(value, str) or out.has_mac_shape(value):
        return None
    return value if _CODE_RE.fullmatch(value) else None


def _flag(value: Any) -> bool:
    return value is True


def _ip(value: Any) -> str | None:
    """IPv4 only: an IPv6 address may carry the MAC (EUI-64)."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return ipaddress.IPv4Address(value.strip()).compressed
    except ValueError:
        return None


def _mac(value: Any) -> str | None:
    """Lower-case ``aa:bb:…`` or None."""
    if not isinstance(value, str) or _MAC_RE.fullmatch(value.strip()) is None:
        return None
    return value.strip().lower().replace("-", ":")


def _known_rid(value: Any, known: set[str]) -> str | None:
    return value if isinstance(value, str) and value in known else None


def _band(ap: Mapping[str, Any] | None) -> str | None:
    if not isinstance(ap, Mapping):
        return None
    band = ap.get("band")
    if band in BANDS:
        return band
    from .wifi_band import band_from_frequency

    band = band_from_frequency(ap.get("frequency"))
    return band if band in BANDS else None


def _aps(data: Any) -> dict[str, Mapping[str, Any]]:
    """AP interfaces by ifname (Master/AP mode only)."""
    found: dict[str, Mapping[str, Any]] = {}
    for ap in getattr(data, "ap_interfaces", None) or []:
        if not isinstance(ap, Mapping) or not isinstance(ap.get("ifname"), str):
            continue
        if str(ap.get("mode") or "master").lower() not in ("master", "ap"):
            continue
        found[ap["ifname"]] = ap
    return found


def _clients(data: Any) -> list[Mapping[str, Any]]:
    return [c for c in getattr(data, "clients", None) or [] if isinstance(c, Mapping)]


def _role(router: _Router) -> str:
    role = getattr(getattr(router.record, "identity", None), "role", None)
    return str(getattr(role, "value", role) or "unknown")


def _router_names(router: _Router) -> dict[str, Any]:
    return out.untrusted(
        name=getattr(router.entry, "title", None),
        hostname=router.info.get("hostname"),
        model=router.info.get("model"),
    )


def _wan(data: Any) -> dict[str, Any] | None:
    """WAN state without any address."""
    status = getattr(data, "wan_status", None)
    if not isinstance(status, Mapping) or not status:
        return None
    return {
        "found": _flag(status.get("wan_found")) if "wan_found" in status else None,
        "connected": _flag(status.get("connected")),
        "proto": _code(status.get("proto")),
    }


def _as_of(routers: Iterable[_Router], ctx: ToolContext) -> datetime:
    """The oldest poll the answer is built from (now without one)."""
    polls = [
        seen
        for r in routers
        if r.online and isinstance(seen := getattr(r.data, "last_seen", None), datetime)
    ]
    oldest = min(polls) if polls else dt_util.utc_from_timestamp(ctx.wall)
    return oldest.astimezone(ctx.tz)


def _finish(
    items: Iterable[Mapping[str, Any]],
    answer: _Answer,
    routers: Iterable[_Router],
    ctx: ToolContext,
    summary: Mapping[str, Any] | None = None,
    found: int | None = None,
) -> dict[str, Any]:
    """The envelope; ``found`` above the number of items marks it as cut."""
    data = out.envelope(
        items,
        as_of=_as_of(routers, ctx),
        sources=answer.sources,
        gaps=answer.gaps,
        summary=summary,
    )
    if found is not None and found > len(data["items"]):
        data |= {"truncated": True, "hint": out.TRUNCATED_HINT}
    return data


def _guard(
    what: str,
    func: Callable[[], Any],
    default: Any = None,
    answer: _Answer | None = None,
) -> Any:
    """Run a read of another module; on any error log the type, name the gap
    ``<what>_unreadable`` and give ``default``."""
    try:
        return func()
    except Exception as err:  # noqa: BLE001 - one source failing is a gap
        _LOGGER.debug("LLM connector: %s not read (%s)", what, type(err).__name__)
        if answer is not None:
            answer.gaps.add(f"{what}_unreadable")
        return default


# --- module sources (read only) --------------------------------------------------------------


def _ni(hass: HomeAssistant, answer: _Answer, ctx: ToolContext) -> tuple[Any, float]:
    from . import net_engine, net_query

    engine = net_engine.async_get_engine(hass)
    if engine is None or not getattr(engine, "loaded", False):
        answer.gaps.add("network_intelligence_unavailable")
        return None, ctx.wall
    answer.sources.add("network_intelligence")
    return engine, net_query.engine_now(engine, ctx.wall)


def _security(hass: HomeAssistant, answer: _Answer) -> list[Mapping[str, Any]] | None:
    """Open Security Center incidents (masked non-admin view) or None."""
    from . import security_center

    center = security_center.async_get_security_center(hass)
    if center is None or not getattr(center, "enabled", False):
        answer.gaps.add("security_center_off")
        return None
    view = center.overview(actor=None, limit=_SOURCE_SCAN_LIMIT)
    if view.get("ready") is False:
        answer.gaps.add("security_center_not_ready")
    answer.sources.add("security_center")
    found = view.get("incidents") or []
    if len(found) >= _SOURCE_SCAN_LIMIT:
        # the overview cuts before any status filter: open ones may be missing
        answer.gaps.add("security_incidents_limited")
    return [
        inc
        for inc in found
        if isinstance(inc, Mapping) and inc.get("status") != "resolved"
    ]


def _diagnostics(hass: HomeAssistant, answer: _Answer) -> Mapping[str, Any] | None:
    """The overview of network diagnostics (never a run) or None."""
    from . import diag_runtime

    diag = diag_runtime.async_get_net_diagnostics(hass)
    if diag is None:
        answer.gaps.add("diagnostics_unavailable")
        return None
    view = diag.overview()
    if view.get("state") == "off" or not isinstance(view.get("routers"), Mapping):
        answer.gaps.add("diagnostics_off")
        return None
    answer.sources.add("diagnostics")
    return view


def _severity_counts(values: Iterable[Any]) -> dict[str, int]:
    counts = dict.fromkeys(SEVERITIES, 0)
    for value in values:
        name = str(getattr(value, "value", value))
        if name in counts:
            counts[name] += 1
    return counts


# --- tool 1: network_overview ----------------------------------------------------------------


async def network_overview(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """Every router: role, online, load, clients, WAN, uplink, NI incidents."""
    routers, gaps = _fleet(hass)
    answer = _Answer(gaps=gaps)
    uplinks = _uplinks(hass, routers, answer)
    engine, badges, network_totals = _guard(
        "network_intelligence",
        lambda: _ni_counts(hass, answer, ctx),
        (None, None, None),
        answer,
    )
    items = []
    for router in routers:
        data = router.data
        item: dict[str, Any] = {
            "router_id": router.router_id,
            "role": _role(router),
            "online": router.online,
        }
        if data is None:
            answer.gaps.add("router_data_missing")
        else:
            pressure = getattr(data, "memory_pressure", None) or {}
            item.update(
                {
                    "polled_at": out.iso_time(getattr(data, "last_seen", None), ctx.tz),
                    "uptime_s": _int(getattr(data, "uptime", None)),
                    "cpu_usage_pct": _num(getattr(data, "cpu_usage", None)),
                    "cpu_load_pct": _num(getattr(data, "cpu_load", None)),
                    "memory_pressure_pct": _num(pressure.get("pressure_pct")),
                    "clients": _int(getattr(data, "client_count", None)),
                    "wan": _wan(data),
                }
            )
        item["uplink"] = uplinks.get(router.router_id)
        item["incidents"] = (
            None if badges is None else _badge(badges.get(router.entry.entry_id))
        )
        item["untrusted"] = _router_names(router)
        items.append(item)
    security = _guard("security_center", lambda: _security(hass, answer), None, answer)
    diagnostics = _guard(
        "diagnostics", lambda: _diagnostics(hass, answer), None, answer
    )
    summary = {
        "routers": len(routers),
        "routers_online": sum(1 for r in routers if r.online),
        "modules": _modules(hass, routers, engine),
        "incidents": {
            "network": network_totals,
            "security": None
            if security is None
            else _severity_counts(i.get("severity") for i in security),
            "diagnostics_findings": None
            if diagnostics is None
            else sum(
                1
                for rv in diagnostics["routers"].values()
                if isinstance(rv, Mapping) and rv.get("finding")
            ),
        },
    }
    return _finish(items, answer, routers, ctx, summary)


def _badge(counts: Any) -> dict[str, int]:
    """Counts per severity from a badge, known keys and numbers only."""
    badge = dict.fromkeys(SEVERITIES, 0)
    if isinstance(counts, Mapping):
        for severity in SEVERITIES:
            value = _int(counts.get(severity))
            if value is not None:
                badge[severity] = value
    return badge


def _ni_counts(
    hass: HomeAssistant, answer: _Answer, ctx: ToolContext
) -> tuple[Any, Mapping[str, Mapping[str, int]] | None, dict[str, int] | None]:
    """(engine, counted incidents per entry, fleet totals by severity)."""
    engine, now = _ni(hass, answer, ctx)
    if engine is None:
        return None, None, None
    from .net_query import router_badges
    from .net_rules import counted_incidents

    incidents = engine.machine.peek()
    totals = _severity_counts(inc.severity for inc in counted_incidents(incidents, now))
    return engine, router_badges(incidents, now), totals


def _uplinks(
    hass: HomeAssistant, routers: list[_Router], answer: _Answer
) -> dict[str, dict[str, Any]]:
    """Uplink of each router from ONE mesh snapshot (the panel's builder)."""
    from . import topology_mesh
    from .topology_diagnostic import router_node_id

    snapshot = _guard("topology", lambda: topology_mesh.build_mesh_snapshot(hass))
    if not isinstance(snapshot, Mapping):
        answer.gaps.add("uplinks_unavailable")
        return {}
    answer.sources.add("topology")
    node_rid: dict[str, str] = {}
    for router in routers:
        if router.data is not None:
            host = str((getattr(router.entry, "data", None) or {}).get("host", ""))
            node_rid[router_node_id(dict(router.info), host)] = router.router_id
    found: dict[str, dict[str, Any]] = {}
    for edge in snapshot.get("edges") or []:
        if not isinstance(edge, Mapping):
            continue
        relationship = edge.get("relationship")
        lower = node_rid.get(str(edge.get("to")))
        if relationship not in _UPLINK_RELATIONSHIPS or lower is None or lower in found:
            continue
        attrs = (
            edge.get("attributes")
            if isinstance(edge.get("attributes"), Mapping)
            else {}
        )
        upper = node_rid.get(str(edge.get("from")))
        confidence = attrs.get("confidence")
        found[lower] = {
            "peer_router_id": upper,
            "peer": "router" if upper else "other",
            "relationship": relationship,
            "link_type": _code(attrs.get("link_type")),
            "method": _code(attrs.get("detection_method")),
            "confidence": _code(confidence) or _num(confidence, 2),
        }
    return found


def _modules(
    hass: HomeAssistant, routers: list[_Router], engine: Any
) -> dict[str, Any]:
    """Which modules run (True/False; None when unknown)."""
    from . import diag_runtime, heal_engine, security_center, tm_query
    from .core_models import OPTION_CONFIG_BACKUP_ENABLED

    def any_option(key: str) -> bool:
        return any(
            isinstance(r.entry.options, Mapping) and r.entry.options.get(key) is True
            for r in routers
        )

    center = _guard(
        "security_center", lambda: security_center.async_get_security_center(hass)
    )
    diag = _guard("diagnostics", lambda: diag_runtime.async_get_net_diagnostics(hass))
    return {
        "network_intelligence": engine is not None,
        "security_center": center is not None
        and _flag(getattr(center, "enabled", None)),
        "diagnostics": diag is not None and _flag(getattr(diag, "enabled", None)),
        "self_healing": _guard(
            "self_healing", lambda: heal_engine.self_healing_enabled(hass)
        ),
        "time_machine": _guard(
            "time_machine", lambda: tm_query.time_machine_enabled(hass)
        ),
        "wifi_rf": any_option(OPTION_WIFI_RF_ENABLED),
        "traffic": any_option(OPTION_TRAFFIC_ENABLED),
        "config_backup": any_option(OPTION_CONFIG_BACKUP_ENABLED),
    }


# --- tool 2: router_detail -------------------------------------------------------------------


async def router_detail(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """One router: firmware, load, WAN (no address), ports, radios, services."""
    routers, gaps = _fleet(hass)
    answer = _Answer(gaps=gaps)
    router = _find_router(routers, args["router"])
    data = router.data
    item: dict[str, Any] = {
        "router_id": router.router_id,
        "role": _role(router),
        "online": router.online,
        "stale": not router.online,
        "firmware": _firmware(router),
    }
    _mark_offline([router], answer)
    if data is None:
        answer.gaps.add("router_data_missing")
    else:
        pressure = getattr(data, "memory_pressure", None) or {}
        load = getattr(data, "load_average", None) or []
        item.update(
            {
                "polled_at": out.iso_time(getattr(data, "last_seen", None), ctx.tz),
                "uptime_s": _int(getattr(data, "uptime", None)),
                "cpu_usage_pct": _num(getattr(data, "cpu_usage", None)),
                "cpu_load_pct": _num(getattr(data, "cpu_load", None)),
                "load_average": [_num(v, 2) for v in list(load)[:3]],
                "memory_pressure_pct": _num(pressure.get("pressure_pct")),
                "memory_available_mb": _num(pressure.get("available_mb")),
                "clients": _int(getattr(data, "client_count", None)),
                "wan": _wan(data),
                "ports": _ports(data),
                "radios": _radios(data),
                "services": _services(data),
            }
        )
    item["untrusted"] = out.untrusted(
        name=getattr(router.entry, "title", None),
        hostname=router.info.get("hostname"),
        model=router.info.get("model"),
        board=router.info.get("board_name"),
    )
    return _finish([item], answer, [router], ctx)


def _firmware(router: _Router) -> dict[str, Any]:
    firmware = getattr(router.record, "firmware", None)
    release = router.info.get("release")
    release = release if isinstance(release, Mapping) else {}
    return {
        "distribution": _code(getattr(firmware, "distribution", None))
        or _code(release.get("distribution")),
        "version": _code(getattr(firmware, "version", None))
        or _code(release.get("version")),
        "revision": _code(getattr(firmware, "revision", None)),
        "target": _code(getattr(firmware, "target", None)),
        "kernel": _code(getattr(firmware, "kernel", None)),
    }


def _ports(data: Any) -> list[dict[str, Any]]:
    return [
        {
            "name": _code(port.get("name")),
            "up": _flag(port.get("up")),
            "carrier": port.get("carrier")
            if isinstance(port.get("carrier"), bool)
            else None,
            "speed_mbps": _int(port.get("speed_mbps")),
        }
        for port in (getattr(data, "port_stats", None) or [])[:_MAX_PORTS]
        if isinstance(port, Mapping)
    ]


def _sends(ap: Mapping[str, Any]) -> bool:
    """False only when the router says the network is switched off.

    The flag comes from the router's configuration (UCI); iwinfo lists
    running interfaces only and sets none. Traffic is no evidence here: a
    network nobody uses is still on.
    """
    return ap.get("enabled") is not False


def _radios(data: Any) -> list[dict[str, Any]]:
    from .channel_plan import htmode_width

    # sending networks first: one that is off never pushes one out of the limit
    aps = sorted(_aps(data).items(), key=lambda item: not _sends(item[1]))
    return [
        {
            "interface": _code(name),
            "enabled": _sends(ap),
            "band": _band(ap),
            "channel": _int(ap.get("channel")),
            "width_mhz": htmode_width(ap.get("htmode")),
            "htmode": _code(ap.get("htmode")),
            "txpower_dbm": _int(ap.get("txpower")),
            "noise_dbm": _int(ap.get("noise")),
            "untrusted": out.untrusted(ssid=ap.get("ssid")),
        }
        for name, ap in aps[:_MAX_RADIOS]
    ]


def _services(data: Any) -> list[dict[str, Any]]:
    return [
        {
            "name": _code(svc.get("name")),
            "running": service_running(data, str(svc.get("name")), svc),
            "enabled": _flag(svc.get("enabled")),
        }
        for svc in (getattr(data, "services", None) or [])[:_MAX_SERVICES]
        if isinstance(svc, Mapping)
    ]


# --- clients and devices ---------------------------------------------------------------------


@dataclass
class _Device:
    mac: str
    hostname: str | None = None
    ip: str | None = None
    seen: set[str] = field(default_factory=set)
    wifi: list[tuple[_Router, Mapping[str, Any], Mapping[str, Any] | None]] = field(
        default_factory=list
    )


def _devices(routers: list[_Router]) -> dict[str, _Device]:
    """Every MAC the fleet knows: Wi-Fi clients, DHCP leases, ARP entries."""
    devices: dict[str, _Device] = {}

    def device(mac: str) -> _Device:
        return devices.setdefault(mac, _Device(mac=mac))

    for router in routers:
        data = router.data
        if data is None:
            continue
        aps = _aps(data)
        for client in _clients(data):
            mac = _mac(client.get("mac"))
            if mac is None:
                continue
            dev = device(mac)
            dev.seen.add("wifi")
            dev.wifi.append((router, client, aps.get(str(client.get("radio")))))
            dev.hostname = dev.hostname or _text(client.get("hostname"))
            dev.ip = dev.ip or _ip(client.get("ip"))
    for router in routers:
        data = router.data
        leases = getattr(data, "dhcp_leases", None) or {}
        for raw, lease in leases.items() if isinstance(leases, Mapping) else ():
            mac = _mac(raw)
            if mac is None or not isinstance(lease, Mapping):
                continue
            dev = device(mac)
            dev.seen.add("dhcp_lease")
            dev.hostname = dev.hostname or _text(lease.get("hostname"))
            dev.ip = dev.ip or _ip(lease.get("ip"))
        arp = getattr(data, "arp_table", None) or {}
        for raw, ip in arp.items() if isinstance(arp, Mapping) else ():
            mac = _mac(raw)
            if mac is None:
                continue
            dev = device(mac)
            dev.seen.add("arp")
            dev.ip = dev.ip or _ip(ip)
    return devices


def _key(ctx: ToolContext) -> bytes:
    if ctx.key is None:
        raise ToolError(ERROR_CORE_NOT_READY)
    return ctx.key


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _signal(entry: tuple[_Router, Mapping[str, Any], Any]) -> int:
    value = _int(entry[1].get("signal"))
    return -999 if value is None else value


def _wifi_fields(
    router: _Router, client: Mapping[str, Any], ap: Mapping[str, Any] | None, tz: tzinfo
) -> dict[str, Any]:
    return {
        "router_id": router.router_id,
        "band": _band(ap),
        "channel": _int(ap.get("channel")) if isinstance(ap, Mapping) else None,
        "signal_dbm": _int(client.get("signal")),
        "connected_since": out.iso_time(client.get("connected_since"), tz),
        "last_seen": out.iso_time(client.get("last_seen"), tz),
        "confidence": _code(client.get("confidence")),
    }


async def find_device(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """Devices by host name part, exact IP or full MAC."""
    key = _key(ctx)
    kind, needle = _query(args["query"])
    routers, gaps = _fleet(hass)
    answer = _Answer(gaps=gaps)
    _mark_offline(routers, answer)
    matched = [
        dev
        for dev in _devices(_online(routers)).values()
        if _matches(dev, kind, needle)
    ]
    matched.sort(key=lambda d: (not d.wifi, (d.hostname or "").casefold(), d.ip or ""))
    items = []
    for dev in matched[: args["limit"]]:
        item: dict[str, Any] = {
            "device_ref": out.device_ref(dev.mac, key),
            "ip": dev.ip,
            "connection": "wifi" if dev.wifi else "not_on_wifi",
            "seen_in": sorted(dev.seen),
        }
        ssid = None
        if dev.wifi:
            best = max(dev.wifi, key=_signal)
            router, client, ap = best
            item.update(_wifi_fields(router, client, ap, ctx.tz))
            others = sorted(
                {r.router_id for r, _c, _a in dev.wifi} - {router.router_id}
            )
            if others:
                item["also_seen_on"] = others
            ssid = client.get("ssid")
        else:
            answer.gaps.add("location_unknown_without_wifi")
        item["untrusted"] = out.untrusted(hostname=dev.hostname, ssid=ssid)
        items.append(item)
    summary = {"matches": len(matched), "query_kind": kind}
    return _finish(items, answer, routers, ctx, summary, len(matched))


def _query(text: str) -> tuple[str, str]:
    """(kind, needle): a full MAC, an IP, an IPv4 prefix ("10.0.0", matched
    octet by octet) or a host name part."""
    mac = _mac(text)
    if mac is not None:
        return "mac", mac
    ip = _ip(text)
    if ip is not None:
        return "ip", ip
    if "." in text and _IPV4_PREFIX_RE.fullmatch(text):
        return "ip_prefix", text.rstrip(".") + "."
    if _PARTIAL_MAC_RE.fullmatch(text) or _HEX_SEARCH_RE.fullmatch(text):
        raise ToolError(ERROR_BAD_ARGUMENT)
    return "name", text.casefold()


def _matches(dev: _Device, kind: str, needle: str) -> bool:
    if kind == "mac":
        return dev.mac == needle
    if kind == "ip":
        return dev.ip == needle
    if kind == "ip_prefix":
        return dev.ip is not None and dev.ip.startswith(needle)
    # against the cleaned name: a MAC inside it is "[mac]" and never found
    names = [dev.hostname, *(c.get("hostname") for _r, c, _a in dev.wifi)]
    return any(
        (clean := out.clean_text(n)) is not None and needle in clean.casefold()
        for n in names
        if isinstance(n, str)
    )


async def list_clients(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """Wi-Fi clients of the fleet or one router, weakest signal first."""
    key = _key(ctx)
    routers, gaps = _fleet(hass)
    answer = _Answer(gaps=gaps)
    chosen = (
        routers if args["router"] is None else [_find_router(routers, args["router"])]
    )
    _mark_offline(chosen, answer)
    names = {mac: dev.hostname for mac, dev in _devices(_online(routers)).items()}
    rows = []
    for router in _online(chosen):
        aps = _aps(router.data)
        for client in _clients(router.data):
            mac = _mac(client.get("mac"))
            ap = aps.get(str(client.get("radio")))
            if mac is None or (args["band"] is not None and _band(ap) != args["band"]):
                continue
            rows.append((router, client, ap, mac))
    rows.sort(key=lambda row: (_int(row[1].get("signal")) is None, _signal(row[:3])))
    items = [
        {
            "device_ref": out.device_ref(mac, key),
            "ip": _ip(client.get("ip")),
            **_wifi_fields(router, client, ap, ctx.tz),
            "untrusted": out.untrusted(
                hostname=_text(client.get("hostname")) or names.get(mac),
                ssid=client.get("ssid"),
            ),
        }
        for router, client, ap, mac in rows[: args["limit"]]
    ]
    return _finish(items, answer, chosen, ctx, {"total": len(rows)}, len(rows))


# --- tool 5: radio_plan ------------------------------------------------------------------------


async def radio_plan(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """Radios of the fleet and the channel plan findings between them."""
    from . import channel_plan, fleet

    routers, gaps = _fleet(hass)
    answer = _Answer(gaps=gaps)
    answer.sources.add("channel_plan")
    by_entry = {r.entry.entry_id: r for r in routers}
    radios = [
        replace(radio, router=by_entry[radio.entry_id].router_id)
        for radio in fleet.collect_radios(hass)
        if radio.entry_id in by_entry
        and (args["band"] is None or radio.band == args["band"])
    ]
    evidence = fleet.rf_pair_evidence(hass)
    if evidence is None:
        answer.gaps.add("rf_evidence_off")
    else:
        answer.sources.add("wifi_rf")
    # the same mesh pairs as the panel and the Repairs issue: two radios a
    # proven mesh link ties to one channel are no conflict
    findings = channel_plan.analyze(
        radios, rf=evidence, mesh_pairs=fleet.fleet_mesh_pairs(hass)
    )
    items = [_radio_item(radio, by_entry[radio.entry_id]) for radio in radios]
    summary = {
        "radios": len(items),
        "findings_total": len(findings),
        "findings": [_finding(f) for f in findings[:_MAX_FINDINGS]],
    }
    return _finish(items, answer, routers, ctx, summary)


def _radio_item(radio: Any, router: _Router) -> dict[str, Any]:
    from .channel_plan import phy_of

    aps = [
        (name, ap)
        for name, ap in _aps(router.data).items()
        if str(ap.get("phy") or phy_of(name)) == radio.phy
        and _band(ap) == radio.band
        and _sends(ap)
    ]
    names = {name for name, _ap in aps}
    power = next(
        (_int(ap.get("txpower")) for _n, ap in aps if _int(ap.get("txpower"))), None
    )
    return {
        "router_id": router.router_id,
        "radio": _code(radio.phy),
        "band": radio.band,
        "channel": radio.channel,
        "width_mhz": radio.width,
        "center_channel": radio.center,
        "backhaul": radio.backhaul,
        "txpower_dbm": power,
        "clients": sum(
            1 for c in _clients(router.data) if str(c.get("radio")) in names
        ),
        "untrusted": out.untrusted(
            ssids=sorted({str(ap.get("ssid") or "") for _n, ap in aps})
        ),
    }


def _finding(finding: Mapping[str, Any]) -> dict[str, Any]:
    rf = finding.get("rf_status")
    return {
        "type": _code(finding.get("type")),
        "band": _code(finding.get("band")),
        "radios": [
            {
                "router_id": r.get("router"),
                "radio": _code(r.get("radio")),
                "channel": _int(r.get("channel")),
                "width_mhz": _int(r.get("width_mhz")),
            }
            for r in finding.get("radios") or []
            if isinstance(r, Mapping)
        ],
        "rf": None
        if not isinstance(rf, Mapping)
        else {
            "status": _code(rf.get("status")),
            "downgraded": _flag(rf.get("downgraded")),
            "reason": _code(rf.get("reason")),
        },
    }


# --- tool 6: incidents -------------------------------------------------------------------------


async def incidents(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """Open incidents of Network Intelligence, Security Center, diagnostics."""
    routers, gaps = _fleet(hass)
    answer = _Answer(gaps=gaps)
    known = {r.router_id for r in routers}
    rid_of = {r.entry.entry_id: r.router_id for r in routers}
    source = args["source"]
    rows: list[tuple[int, float, dict[str, Any]]] = []
    if source in ("all", "network"):
        rows += _guard(
            "network_intelligence",
            lambda: _network_rows(hass, answer, ctx, rid_of),
            [],
            answer,
        )
    if source in ("all", "security"):
        rows += _guard(
            "security_center",
            lambda: _security_rows(hass, answer, ctx, known),
            [],
            answer,
        )
    if source in ("all", "diagnostics"):
        rows += _guard(
            "diagnostics", lambda: _diagnostic_rows(hass, answer, known), [], answer
        )
    minimum = _SEVERITY_RANK[args["min_severity"]]
    rows = [row for row in rows if row[0] >= minimum]
    rows.sort(key=lambda row: (-row[0], -row[1]))
    items = [row[2] for row in rows[: args["limit"]]]
    return _finish(items, answer, routers, ctx, {"total": len(rows)}, len(rows))


def _rank(value: Any) -> int:
    return _SEVERITY_RANK.get(str(getattr(value, "value", value)), 0)


def _network_rows(
    hass: HomeAssistant, answer: _Answer, ctx: ToolContext, rid_of: Mapping[str, str]
) -> list[tuple[int, float, dict[str, Any]]]:
    from .net_events import IncidentStatus
    from .net_query import incidents_page

    engine, now = _ni(hass, answer, ctx)
    if engine is None:
        return []
    page = incidents_page(
        engine,
        lambda _router: None,
        {
            "limit": _SOURCE_SCAN_LIMIT,
            "status": {IncidentStatus.ACTIVE, IncidentStatus.ACKNOWLEDGED},
        },
        now,
    )
    rows = []
    for inc in page.get("incidents") or []:
        if not isinstance(inc, Mapping) or inc.get("child") is True:
            continue  # a silent child counts with its root (as in the overview)
        item = {
            "source": "network",
            "id": _code(inc.get("id")),
            "type": _code(inc.get("type")),
            "severity": _code(inc.get("severity")),
            "status": _code(inc.get("status")),
            "cause": _code(inc.get("cause")),
            "cause_level": _code(inc.get("cause_level")),
            "recommendation_key": _code(inc.get("recommendation_key")),
            "evidence_count": _int(inc.get("evidence_count")),
            "duration_s": _num(inc.get("duration_s")),
            "first_seen": out.iso_time(inc.get("first_seen"), ctx.tz),
            "last_seen": out.iso_time(inc.get("last_seen"), ctx.tz),
            "router_ids": sorted(
                {rid_of[e] for e in inc.get("routers") or [] if e in rid_of}
            ),
        }
        rows.append(
            (_rank(inc.get("severity")), _num(inc.get("last_seen")) or 0.0, item)
        )
    return rows


def _security_rows(
    hass: HomeAssistant, answer: _Answer, ctx: ToolContext, known: set[str]
) -> list[tuple[int, float, dict[str, Any]]]:
    rows = []
    for inc in _security(hass, answer) or []:
        rid = _known_rid(inc.get("router_id"), known)
        item = {
            "source": "security",
            "id": _code(inc.get("id")),
            "type": _code(inc.get("type")),
            "category": _code(inc.get("category")),
            "severity": _code(inc.get("severity")),
            "status": _code(inc.get("status")),
            "count": _int(inc.get("count")),
            "first_seen": out.iso_time(inc.get("first_seen"), ctx.tz),
            "last_seen": out.iso_time(inc.get("last_seen"), ctx.tz),
            "router_ids": [rid] if rid else [],
            "title": out.clean_text(inc.get("title")),
        }
        rows.append(
            (_rank(inc.get("severity")), _num(inc.get("last_seen")) or 0.0, item)
        )
    return rows


def _diagnostic_rows(
    hass: HomeAssistant, answer: _Answer, known: set[str]
) -> list[tuple[int, float, dict[str, Any]]]:
    view = _diagnostics(hass, answer)
    if view is None:
        return []
    found: list[tuple[str | None, Any, Any]] = [
        (rid, rv.get("state"), rv.get("finding"))
        for rid, rv in view["routers"].items()
        if isinstance(rv, Mapping)
    ]
    ha = view.get("ha")
    if isinstance(ha, Mapping):
        found.append((None, ha.get("state"), ha.get("finding")))
    rows = []
    for rid, state, finding in found:
        if not isinstance(finding, Mapping):
            continue
        router = _known_rid(rid, known)
        item = {
            "source": "diagnostics",
            "scope": "router" if rid is not None else "home_assistant",
            "router_ids": [router] if router else [],
            "state": _code(state),
            "severity": _code(finding.get("severity")),
            "type": _code(finding.get("classification")),
            "cause_class": _code(finding.get("cause_class")),
            "stage": _code(finding.get("stage")),
            "summary": _code(finding.get("summary")),
            "recommendation_key": _code(finding.get("recommendation")),
        }
        rows.append((_rank(finding.get("severity")), 0.0, item))
    return rows


# --- tool 7: self_healing_status -------------------------------------------------------------


async def self_healing_status(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """Mode, holds and counts of Self-Healing (read only, no escalation)."""
    from . import heal_engine, heal_views

    routers, gaps = _fleet(hass)
    answer = _Answer(gaps=gaps)
    if not heal_engine.self_healing_enabled(hass):
        answer.gaps.add("self_healing_off")
        return _finish([], answer, routers, ctx, {"enabled": False})
    engine = heal_engine.async_get_self_healing(hass)
    if engine is None:
        answer.gaps.add("self_healing_not_running")
        return _finish([], answer, routers, ctx, {"enabled": True, "running": False})
    answer.sources.add("self_healing")
    answer.gaps.add("escalation_not_included")
    body = heal_views.overview_body(engine, admin=True, now=ctx.wall, names=None)
    fleet_view = body.get("fleet") if isinstance(body.get("fleet"), Mapping) else {}
    counts = body.get("counts") if isinstance(body.get("counts"), Mapping) else {}
    by_state = (
        counts.get("by_state") if isinstance(counts.get("by_state"), Mapping) else {}
    )
    summary = {
        "enabled": True,
        "running": True,
        "status": _code(body.get("status")),
        "release_mode": _code(body.get("release_mode")),
        "write_path": _flag(body.get("write_path")),
        "write_path_released": _flag(body.get("write_path_released")),
        "fleet": {
            "paused": _flag(fleet_view.get("paused")),
            "held": _flag(fleet_view.get("held")),
        },
        "counts": {
            **{
                key: _int(counts.get(key))
                for key in ("total", "open", "routers", "routers_held")
            },
            "by_state": {
                state: _int(n)
                for state, n in by_state.items()
                if _code(state) is not None and _int(n) is not None
            },
        },
        "last_activity": out.iso_time(body.get("last_activity"), ctx.tz),
        "pending_incidents": _int(body.get("pending_incidents")),
    }
    titles = {r.router_id: getattr(r.entry, "title", None) for r in routers}
    items = [
        {
            "router_id": rid,
            "loaded": _flag(row.get("loaded")),
            "configured_mode": _code(row.get("configured_mode")),
            "effective_mode": _code(row.get("effective_mode")),
            "held": _flag(row.get("held")),
            "open": _int(row.get("open")),
            "untrusted": out.untrusted(name=titles.get(rid)),
        }
        for row in body.get("routers") or []
        if isinstance(row, Mapping)
        and isinstance(rid := row.get("router_id"), str)
        and _ROUTER_ID_RE.fullmatch(rid)
    ]
    return _finish(items, answer, routers, ctx, summary)


# --- the tool table ----------------------------------------------------------------------------

_ROUTER_TEXT = (
    "Router id (rtr_…) as listed by network_overview, or the router name; "
    "its last word is enough when only one router has it."
)
_LIMIT = "Maximum number of items."

TOOLS: Final[dict[str, ToolSpec]] = {
    spec.name: spec
    for spec in (
        ToolSpec(
            "network_overview",
            "Network overview",
            "Read-only overview of all OpenWrt routers: role, online state, uptime, "
            "CPU and memory load, client count, WAN state, uplink with its evidence, "
            "open incident counts and which analysis modules are active. Data comes "
            "from the last poll; no router is contacted.",
            (),
            network_overview,
        ),
        ToolSpec(
            "router_detail",
            "Router detail",
            "Read-only detail of one router: firmware, load, WAN state without "
            "addresses, ports, Wi-Fi interfaces and services.",
            (Param("router", "text", _ROUTER_TEXT, required=True),),
            router_detail,
        ),
        ToolSpec(
            "find_device",
            "Find device",
            "Read-only search for a network device by part of its host name, its "
            "exact IPv4 address, an IPv4 prefix such as 10.0.0, or its complete "
            "MAC address. Devices are returned with a pseudonymous device_ref, "
            "the IP address and their current Wi-Fi location when known. Partial "
            "MAC addresses and queries made only of hex digits are refused.",
            (
                Param(
                    "query",
                    "text",
                    "Host name part, exact IPv4 address, IPv4 prefix, or complete "
                    "MAC address.",
                    required=True,
                ),
                Param("limit", "int", _LIMIT, default=5, maximum=5),
            ),
            find_device,
            needs_key=True,
        ),
        ToolSpec(
            "list_clients",
            "List Wi-Fi clients",
            "Read-only list of associated Wi-Fi clients, weakest signal first, "
            "with band, channel, signal and connection time.",
            (
                Param("router", "text", _ROUTER_TEXT),
                Param("band", "choice", "Wi-Fi band.", choices=BANDS),
                Param("limit", "int", _LIMIT, default=20, maximum=50),
            ),
            list_clients,
            needs_key=True,
        ),
        ToolSpec(
            "radio_plan",
            "Radio plan",
            "Read-only Wi-Fi channel plan: every radio with band, channel, width, "
            "transmit power and client count, and the computed same-channel, "
            "overlap, non-standard 2.4 GHz and DFS findings.",
            (Param("band", "choice", "Wi-Fi band.", choices=BANDS),),
            radio_plan,
        ),
        ToolSpec(
            "incidents",
            "Open incidents",
            "Read-only list of open incidents from Network Intelligence, the "
            "Security Center and network diagnostics, most severe first.",
            (
                Param(
                    "source",
                    "choice",
                    "Which module the incidents come from.",
                    default="all",
                    choices=INCIDENT_SOURCES,
                ),
                Param(
                    "min_severity",
                    "choice",
                    "Lowest severity included.",
                    default="info",
                    choices=SEVERITIES,
                ),
                Param("limit", "int", _LIMIT, default=10, maximum=20),
            ),
            incidents,
        ),
        ToolSpec(
            "self_healing_status",
            "Self-Healing status",
            "Read-only state of the Self-Healing module: release mode, mode per "
            "router, holds, fleet pause and record counts.",
            (),
            self_healing_status,
        ),
    )
}


# --- argument check ----------------------------------------------------------------------------


def validate_args(spec: ToolSpec, args: Any) -> dict[str, Any]:
    """Arguments with defaults; ToolError ``bad_argument`` for anything else."""
    if args is None:
        args = {}
    if not isinstance(args, Mapping):
        raise ToolError(ERROR_BAD_ARGUMENT)
    params = {p.name: p for p in spec.params}
    if any(name not in params for name in args):
        raise ToolError(ERROR_BAD_ARGUMENT)
    checked: dict[str, Any] = {}
    for param in spec.params:
        value = args.get(param.name)
        if value is None:
            if param.required:
                raise ToolError(ERROR_BAD_ARGUMENT)
            checked[param.name] = param.default
            continue
        checked[param.name] = _check(param, value)
    return checked


def _check(param: Param, value: Any) -> Any:
    if param.kind == "text":
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= param.maximum:
            raise ToolError(ERROR_BAD_ARGUMENT)
        return value.strip()
    if param.kind == "int":
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or not param.minimum <= value <= param.maximum
        ):
            raise ToolError(ERROR_BAD_ARGUMENT)
        return value
    if value not in param.choices:
        raise ToolError(ERROR_BAD_ARGUMENT)
    return value


# --- the runner -----------------------------------------------------------------------------------


async def async_user_is_admin(hass: HomeAssistant, user_id: Any) -> bool:
    """The second check after HA's: the user exists, is active and admin and
    is no system user (e.g. the Supervisor)."""
    if not isinstance(user_id, str) or not user_id:
        return False
    try:
        user = await hass.auth.async_get_user(user_id)
    except Exception as err:  # noqa: BLE001 - unknown means no
        _LOGGER.debug("LLM connector: user not read (%s)", type(err).__name__)
        return False
    return (
        user is not None
        and getattr(user, "is_active", False) is True
        and getattr(user, "is_admin", False) is True
        and getattr(user, "system_generated", False) is not True
    )


async def async_run_tool(
    hass: HomeAssistant,
    name: str,
    args: Any,
    *,
    user_id: str | None,
    audit: Any,
    tools: Mapping[str, ToolSpec] = TOOLS,
) -> tuple[dict[str, Any], bool]:
    """Run one tool for ``user_id``: (answer, is_error). Never raises."""
    spec = tools.get(name)
    if spec is None:
        return {"error": ERROR_UNKNOWN_TOOL}, True
    trace: dict[str, str] = {}
    reason: str | None = None
    try:
        await audit.async_bind()
        if not await async_user_is_admin(hass, user_id):
            audit.refused(name, user_id, ERROR_NOT_AUTHORIZED)
            return {"error": ERROR_NOT_AUTHORIZED}, True
        if not audit.allow(user_id):
            audit.refused(name, user_id, ERROR_RATE_LIMITED)
            return {"error": ERROR_RATE_LIMITED}, True
        params = validate_args(spec, args)
        if spec.action and not audit.allow_action(user_id):
            audit.refused(name, user_id, ERROR_ACTION_LIMIT)
            return {"error": ERROR_ACTION_LIMIT}, True
        key = await audit.async_device_key() if spec.needs_key else None
        if spec.needs_key and key is None:
            raise ToolError(ERROR_CORE_NOT_READY)
        ctx = ToolContext(
            key=key,
            wall=time.time(),
            tz=dt_util.get_default_time_zone(),
            user_id=user_id,
            trace=trace,
        )
        data, size = out.finalize(await spec.run(hass, params, ctx))
    except (ToolError, out.OutputError) as err:
        code = err.code
        reason = _code(getattr(err, "reason", None))
    except Exception as err:  # noqa: BLE001 - only a fixed code leaves
        _LOGGER.warning("LLM connector: tool %s failed (%s)", name, type(err).__name__)
        code = ERROR_INTERNAL
    else:
        _guard("audit", lambda: audit.record(name, user_id, size=size))
        if spec.action:
            _guard("audit", lambda: audit.acted(name, user_id, trace))
        return data, False
    answer = {"error": code} if reason is None else {"error": code, "reason": reason}
    if spec.action:
        outcome = {**trace, "result": reason or code}
        _guard("audit", lambda: audit.acted(name, user_id, outcome))
    _guard(
        "audit",
        lambda: audit.record(name, user_id, size=out.encoded_size(answer), error=code),
    )
    _guard("audit", lambda: audit.failed(name, user_id, code))
    return answer, True


__all__ = [
    "BANDS",
    "ERROR_ACTION_LIMIT",
    "INCIDENT_SOURCES",
    "SEVERITIES",
    "TOOLS",
    "Param",
    "ToolContext",
    "ToolError",
    "ToolSpec",
    "async_run_tool",
    "async_user_is_admin",
    "validate_args",
]
