"""Diagnostics support for the OpenWrt Router integration.

Provides a sanitised snapshot of the integration's current state for
troubleshooting.  Personal and network identifiers (host, username, MACs,
IPs, hostnames, SSIDs, DDNS domains) are redacted by exact key name the HA
way, secrets (passwords, session tokens) additionally by substring, and
per-client lists are reduced to counts before the data is returned.
"""

from __future__ import annotations

import logging
import secrets
import time
from collections import Counter
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import OpenWrtConfigEntry
from .client_engine import async_get_client_engine
from .const import (
    DIAGNOSTICS_CLIENT_LISTS,
    DIAGNOSTICS_REDACT_KEYS,
    DIAGNOSTICS_REDACTED,
    DIAGNOSTICS_TO_REDACT,
    DOMAIN,
    is_switch_entry,
)
from .core_masking import ACTOR_PSEUDONYM_PREFIX as _SHARED_PSEUDONYM_PREFIX
from .core_masking import pseudonymise_user_ids
from .mac_utils import is_mac
from .net_engine import async_get_engine
from .topology_ports import redacted_port_summary

_LOGGER = logging.getLogger(__name__)


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: OpenWrtConfigEntry,
) -> dict[str, Any]:
    """Return diagnostics for a config entry.

    Called by HA when the user downloads diagnostics from the UI.

    Returns a dict containing:
        - config: Entry configuration (password redacted).
        - coordinator_data: Last polled data snapshot (tokens redacted).
        - features: Detected feature flags.
        - router_info: Static board information.

    Args:
        hass: Home Assistant instance.
        entry: The config entry to diagnose.

    Returns:
        Sanitised diagnostics dict safe for sharing in bug reports.
    """
    coordinator = entry.runtime_data.coordinator

    # Deep-copy config data so we can safely redact in-place
    config_data = _redact(dict(entry.data))

    coordinator_data: dict[str, Any] = {}
    port_mapping: dict[str, Any] = {}
    if coordinator.data:
        coordinator_data = _redact(coordinator.data.as_dict())
        # DHCP leases are personally identifiable (MAC → IP → hostname for every
        # LAN client).  Replace the full list with a count so the diagnostics
        # export remains useful for troubleshooting without leaking PII.
        if "dhcp_leases" in coordinator_data:
            lease_count = len(coordinator.data.dhcp_leases)
            coordinator_data["dhcp_leases"] = f"<{lease_count} leases redacted>"
        # The ARP table is the same PII class (MAC → IP) — count only.
        if "arp_table" in coordinator_data:
            arp_count = len(coordinator.data.arp_table)
            coordinator_data["arp_table"] = f"<{arp_count} entries redacted>"
        # LLDP neighbors: keep the troubleshooting-relevant link facts (local
        # interface, ports, capabilities) but redact the neighbor's name
        # (usually its hostname), management IP and chassis-ID (MAC), and a
        # port ID that is a MAC (client NICs) — same PII class as ARP/DHCP.
        if "lldp_neighbors" in coordinator_data:
            coordinator_data["lldp_neighbors"] = [
                {
                    "local_interface": n.get("local_interface"),
                    "chassis_name": DIAGNOSTICS_REDACTED
                    if n.get("chassis_name")
                    else None,
                    "chassis_id": DIAGNOSTICS_REDACTED if n.get("chassis_id") else None,
                    "management_ip": DIAGNOSTICS_REDACTED
                    if n.get("management_ip")
                    else None,
                    "port_id": DIAGNOSTICS_REDACTED
                    if is_mac(n.get("port_id"))
                    else n.get("port_id"),
                    "port_descr": n.get("port_descr"),
                    "capabilities": n.get("capabilities"),
                }
                for n in coordinator.data.lldp_neighbors
            ]
        # Connected clients: counts and signal aggregates instead of one
        # record (MAC, IP, hostname, SSID) per device.
        if "clients" in coordinator_data:
            coordinator_data["clients"] = _client_summary(coordinator.data.clients)
        stability = coordinator_data.get("client_stability")
        if isinstance(stability, dict):
            for list_key in DIAGNOSTICS_CLIENT_LISTS:
                if isinstance(stability.get(list_key), list):
                    stability[list_key] = (
                        f"<{len(stability[list_key])} clients redacted>"
                    )
        # PII-free per-port mapping summary (counts, confidence, sources) —
        # the full raw mapping lives only in the auth-protected snapshot.
        port_mapping = redacted_port_summary(coordinator.data)

    diagnostics: dict[str, Any] = {
        "integration": DOMAIN,
        "entry_id": entry.entry_id,
        # Defaults to the router hostname or host (config_flow), so redacted.
        "entry_title": DIAGNOSTICS_REDACTED,
        "config": config_data,
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "update_interval_seconds": coordinator.update_interval.total_seconds()
            if coordinator.update_interval
            else None,
            "data": coordinator_data,
        },
        "features": _redact(coordinator.features),
        "router_info": _redact(coordinator.router_info),
        "port_mapping": port_mapping,
        # Counters, types and times only — no MAC, IP, SSID or names.
        "intelligence": _intelligence_summary(hass, entry.entry_id),
        # Client stability: fleet-wide counts only (no MAC, IP or hostname).
        "client_stability": _client_stability_summary(hass),
        # Enterprise core: registry counts, this router's record (no MAC,
        # host or hostname) and its last audit entries; masked twice.
        "enterprise_core": _enterprise_core_summary(hass, entry.entry_id),
        # --- configuration manager (plan 2026-11-18) ---------------------------
        # State and counters only: no note, no user id, no configuration.
        "config_manager": _config_manager_summary(hass, entry.entry_id),
        # --- end configuration manager -----------------------------------------
        # TODO: include bandwidth statistics once the bandwidth sensor is implemented
        # TODO: include traffic statistics once implemented
    }

    _LOGGER.debug("Diagnostics generated for entry %s", entry.entry_id)
    return diagnostics


def _intelligence_summary(hass: HomeAssistant, entry_id: str) -> dict[str, Any]:
    """Engine summary for one router; never fails the diagnostics download."""
    engine = async_get_engine(hass)
    if engine is None:
        return {"loaded": False}
    try:
        return engine.diagnostics(entry_id, time.time())
    except Exception:
        _LOGGER.debug("Network intelligence diagnostics failed", exc_info=True)
        return {"loaded": engine.loaded, "error": True}


def _client_stability_summary(hass: HomeAssistant) -> dict[str, Any]:
    """Client stability counts; never fails the diagnostics download."""
    cs = async_get_client_engine(hass)
    if cs is None:
        return {"loaded": False}
    try:
        return cs.diagnostics()
    except Exception:
        _LOGGER.debug("Client stability diagnostics failed", exc_info=True)
        return {"loaded": cs.loaded, "error": True}


ENTERPRISE_CORE_AUDIT_ENTRIES = 20
# Actor user ids in the audit entries are replaced by a pseudonym: same user
# -> same pseudonym inside ONE download (a fresh random salt per download),
# never the Home Assistant user id (security review 2026-11-18, #11). The
# helper is shared with the core bus event (core_masking owns the prefix).
ACTOR_PSEUDONYM_PREFIX = _SHARED_PSEUDONYM_PREFIX


def _pseudonymise_actors(
    entries: list[dict[str, Any]], salt: bytes
) -> list[dict[str, Any]]:
    """Copy of ``entries`` with every ``user_id`` (actor included) replaced."""
    return [pseudonymise_user_ids(entry, salt) for entry in entries]


def _enterprise_core_summary(hass: HomeAssistant, entry_id: str) -> dict[str, Any]:
    """Registry summary + last audit entries; never fails the download.

    Goes through core_masking (secrets in keys and free text) and then
    through the integration's own ``_redact`` (keys like host/mac/ip).
    Actor user ids become per-download pseudonyms (``usr_<12 hex>``). The
    record summary and the event data hold no MACs, hosts or hostnames
    (only counts, flags and field names).
    """
    try:
        from .core_masking import mask_for_output
        from .enterprise_core import async_get_core

        core = async_get_core(hass)
        if core is None:
            return {"loaded": False}
        registry = core.registry
        router_id = registry.router_id_for_entry(entry_id)
        summary: dict[str, Any] = {
            "loaded": core.loaded,
            **core.summary(),
            "router_record": None,
            "audit_entries": [],
        }
        if router_id is not None:
            summary["router_record"] = registry.record_summary(router_id)
            summary["audit_entries"] = _pseudonymise_actors(
                [
                    event.to_dict()
                    for event in core.audit.events(
                        router_id=router_id, limit=ENTERPRISE_CORE_AUDIT_ENTRIES
                    )
                ],
                secrets.token_bytes(16),
            )
        return _redact(mask_for_output(summary, macs=True))
    except Exception:
        _LOGGER.debug("Enterprise core diagnostics failed", exc_info=True)
        return {"loaded": False, "error": True}


# --- configuration manager (plan 2026-11-18) -----------------------------------------


def _iso_or_none(value: Any) -> str | None:
    return value.isoformat() if hasattr(value, "isoformat") else None


def _config_manager_summary(hass: HomeAssistant, entry_id: str) -> dict[str, Any]:
    """Backup state of this router; never fails the download.

    Memory of the runtime only (no store read, no router call). Leaves out
    notes, user ids, drift ids and every configuration value; masked with
    the configuration manager's masker (core plus bridge names) and redacted
    like the core summary.
    """
    try:
        from .config_const import config_mask_for_output
        from .config_manager import async_get_runtime

        runtime = async_get_runtime(hass)
        if runtime is None:
            return {"loaded": False}
        summary: dict[str, Any] = {
            "loaded": True,
            "provider_registered": runtime.provider_registered,
            "provider_conflict": runtime.provider_conflict,
            "stats": dict(runtime.stats),
            "backup": None,
        }
        state = runtime.state_for_entry(entry_id)
        if state is not None:
            rid = state.router_id
            drift = state.drift or {}
            summary["backup"] = {
                "enabled": runtime.enabled(rid),
                "schedule_daily": runtime.schedule_daily(rid),
                "drift_check": runtime.drift_check_enabled(rid),
                "status": runtime.status(rid),
                "error_class": runtime.error_class(rid),
                "running": state.running,
                "version_count": state.version_count,
                "last_backup_at": _iso_or_none(state.last_backup_at),
                "last_attempt_at": _iso_or_none(state.last_attempt_at),
                "next_run_at": _iso_or_none(runtime.next_run_at(rid)),
                "drift": {
                    "state": drift.get("state"),
                    "critical_count": drift.get("critical_count"),
                    "unknown_count": drift.get("unknown_count"),
                    "highest_risk": drift.get("highest_risk"),
                    "own_count": drift.get("own_count"),
                    "comparison": drift.get("comparison"),
                    "checked_at": _iso_or_none(drift.get("checked_at")),
                }
                if drift
                else None,
            }
        return _redact(config_mask_for_output(summary, macs=True))
    except Exception as err:  # noqa: BLE001 - the download must not fail
        _LOGGER.debug(
            "Configuration manager diagnostics failed: %s", type(err).__name__
        )
        return {"loaded": False, "error": True}


# --- end configuration manager -------------------------------------------------------


def _client_summary(clients: list[dict[str, Any]]) -> dict[str, Any]:
    """Reduce the client list to counts and signal aggregates.

    Args:
        clients: Normalised client dicts from the coordinator.

    Returns:
        Count, count per connection type and min/max/avg signal (dBm).
    """
    clients = [c for c in clients if isinstance(c, dict)]
    # type() instead of isinstance(): a bool is an int but not a signal.
    signals = [
        c["signal"]
        for c in clients
        if type(c.get("signal")) is int and c["signal"] != 0
    ]
    by_type = Counter(str(c.get("connection_type") or "unknown") for c in clients)
    return {
        "count": len(clients),
        "by_connection_type": dict(sorted(by_type.items())),
        "signal_min": min(signals) if signals else None,
        "signal_max": max(signals) if signals else None,
        "signal_avg": round(sum(signals) / len(signals), 1) if signals else None,
    }


def _redact(data: Any) -> Any:
    """Recursively redact personal data and secrets from a data structure.

    First pass: HA's ``async_redact_data`` over the exact key names in
    DIAGNOSTICS_TO_REDACT.  Second pass: any key whose lowercase name
    contains one of DIAGNOSTICS_REDACT_KEYS (passwords, tokens, ...).

    Args:
        data: Any JSON-serialisable structure (dict, list, scalar).

    Returns:
        A new structure with sensitive values replaced.
    """
    return _redact_secrets(async_redact_data(data, DIAGNOSTICS_TO_REDACT))


def _redact_secrets(data: Any) -> Any:
    """Recursively replace values of keys that look like secrets (substring)."""
    if isinstance(data, dict):
        return {
            key: DIAGNOSTICS_REDACTED
            if _is_sensitive_key(key)
            else _redact_secrets(value)
            for key, value in data.items()
        }

    if isinstance(data, list):
        return [_redact_secrets(item) for item in data]

    # Scalars are returned as-is
    return data


def _is_sensitive_key(key: str) -> bool:
    """Return True if the key name indicates a sensitive value.

    Args:
        key: Dict key string.

    Returns:
        True if any redact keyword is a substring of the lowercase key.
    """
    key_lower = key.lower()
    return any(sensitive in key_lower for sensitive in DIAGNOSTICS_REDACT_KEYS)


# --- Security Center (release 1.46.0, part 2) ---
# The fleet-wide center's counters as a last block ("security_center"):
# counts, states and reasons only (no MAC, address, host name, user id or
# key), masked by the core masker and redacted like the other blocks. The
# function above stays as it is; a failure here never fails the download.
from functools import wraps as _sec_wraps

_async_get_config_entry_diagnostics_base = async_get_config_entry_diagnostics


def _security_center_summary(hass: HomeAssistant) -> dict[str, Any]:
    """Security Center counters; never fails the download."""
    try:
        from .core_masking import mask_for_output
        from .security_center import async_get_security_center

        center = async_get_security_center(hass)
        if center is None:
            return {"loaded": False}
        return _redact(mask_for_output(center.diagnostics()))
    except Exception as err:  # noqa: BLE001 - the download must not fail
        _LOGGER.debug("Security Center diagnostics failed: %s", type(err).__name__)
        return {"loaded": False, "error": True}


@_sec_wraps(_async_get_config_entry_diagnostics_base)
async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: OpenWrtConfigEntry,
) -> dict[str, Any]:
    """Diagnostics of the entry plus the Security Center block."""
    diagnostics = await _async_get_config_entry_diagnostics_base(hass, entry)
    diagnostics["security_center"] = _security_center_summary(hass)
    return diagnostics


# --- end Security Center

# --- Network Diagnostics (release 1.47.0, part 2) ---
# The fleet-wide module's status as a last block ("network_diagnostics"):
# states, reasons, router ids, target ids and counters only. The new address
# fields of the poll (next hop, DNS servers in ``wan_status.diag_facts``) are
# already covered by the shared exact key "address"; this block adds a
# second, own redaction pass over them and over the new block (the shared
# DIAGNOSTICS_TO_REDACT list is NOT edited). A failure here never fails the
# download.
_async_get_config_entry_diagnostics_sc = async_get_config_entry_diagnostics

DIAG_REDACT_KEYS = frozenset(
    {
        "address",
        "dns_servers",
        "gateway",
        "host",
        "hosts",
        "internal_networks",
        "ipv4_gateway",
        "ipv6_gateway",
        "local_domains",
        "next_hop",
        "dns_query_name",
        "http_path",
    }
)


def _net_diagnostics_summary(hass: HomeAssistant) -> dict[str, Any]:
    """Network diagnostics status; never fails the download."""
    try:
        from .core_masking import mask_for_output
        from .diag_runtime import async_get_net_diagnostics

        diag = async_get_net_diagnostics(hass)
        if diag is None:
            return {"loaded": False}
        status = diag.status()
        status.pop("ha", None)  # per-series detail is in the routes
        return _redact(
            async_redact_data(mask_for_output(status, macs=True), DIAG_REDACT_KEYS)
        )
    except Exception as err:  # noqa: BLE001 - the download must not fail
        _LOGGER.debug("Network diagnostics summary failed: %s", type(err).__name__)
        return {"loaded": False, "error": True}


@_sec_wraps(_async_get_config_entry_diagnostics_sc)
async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: OpenWrtConfigEntry,
) -> dict[str, Any]:
    """Diagnostics of the entry plus the network diagnostics block."""
    diagnostics = await _async_get_config_entry_diagnostics_sc(hass, entry)
    try:
        wan = diagnostics["coordinator"]["data"].get("wan_status")
        if isinstance(wan, dict) and isinstance(wan.get("diag_facts"), dict):
            wan["diag_facts"] = async_redact_data(wan["diag_facts"], DIAG_REDACT_KEYS)
    except (KeyError, TypeError, AttributeError):
        pass  # no poll data yet
    diagnostics["network_diagnostics"] = _net_diagnostics_summary(hass)
    return diagnostics


# --- end Network Diagnostics


# --- WiFi RF Intelligence (release 1.48.0, part 1) ---
# The fleet-wide RF center's counters as one more block ("wifi_rf"): counts,
# states, reasons and the switches only (no router id, radio name, MAC,
# SSID or key), masked by the RF masker and redacted like the other blocks.
# A failure here never fails the download.
_async_get_config_entry_diagnostics_sec = async_get_config_entry_diagnostics


def _wifi_rf_summary(hass: HomeAssistant) -> dict[str, Any]:
    """WiFi RF center counters; never fails the download."""
    try:
        from .rf_center import async_get_rf_center

        center = async_get_rf_center(hass)
        if center is None:
            return {"loaded": False}
        return _redact(center.mask(center.diagnostics()))
    except Exception as err:  # noqa: BLE001 - the download must not fail
        _LOGGER.debug("WiFi RF diagnostics failed: %s", type(err).__name__)
        return {"loaded": False, "error": True}


@_sec_wraps(_async_get_config_entry_diagnostics_sec)
async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: OpenWrtConfigEntry,
) -> dict[str, Any]:
    """Diagnostics of the entry plus the WiFi RF block."""
    diagnostics = await _async_get_config_entry_diagnostics_sec(hass, entry)
    diagnostics["wifi_rf"] = _wifi_rf_summary(hass)
    return diagnostics


# --- end WiFi RF Intelligence


# --- Traffic Analytics (Phase 5) ---
# The fleet-wide traffic engine as one more block ("traffic_analytics"):
# switch, counts, quota and drop counters, store sizes and this router's
# capability states (Bauplan §11). No MAC, IP, host name, client id or
# collector user id; redacted like the other blocks. Off: only the switch
# state (nothing else is read). A failure here never fails the download.
_async_get_config_entry_diagnostics_rf = async_get_config_entry_diagnostics


def _traffic_summary(hass: HomeAssistant, entry_id: str) -> dict[str, Any]:
    """Traffic engine counters; never fails the download."""
    try:
        from .traffic_engine import async_get_traffic_engine

        engine = async_get_traffic_engine(hass)
        if engine is None:
            return {"loaded": False}
        block: dict[str, Any] = {
            "loaded": True,
            "entry_enabled": engine.entry_enabled(entry_id),
        }
        if not engine.active:
            block["active"] = False
            return block
        block.update(engine.summary())
        router_id = engine.router_id_for_entry(entry_id)
        if router_id is not None and engine.entry_enabled(entry_id):
            block["capabilities"] = engine.capabilities(router_id)
        return _redact(block)
    except Exception as err:  # noqa: BLE001 - the download must not fail
        _LOGGER.debug("Traffic diagnostics failed: %s", type(err).__name__)
        return {"loaded": False, "error": True}


@_sec_wraps(_async_get_config_entry_diagnostics_rf)
async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: OpenWrtConfigEntry,
) -> dict[str, Any]:
    """Diagnostics of the entry plus the Traffic Analytics block."""
    diagnostics = await _async_get_config_entry_diagnostics_rf(hass, entry)
    diagnostics["traffic_analytics"] = _traffic_summary(hass, entry.entry_id)
    return diagnostics


# --- Ende Traffic Analytics ---


# --- Network Time Machine (Phase A) ---
# The fleet-wide timeline as one more block ("time_machine"): the switch,
# this entry's option, the fixed limits, per source the state, reason and
# mark count of the last 24 h (an admin read through the Phase A adapters;
# the marks are counted and dropped here, never shown or written) and the
# in-memory request counters. No mark, text, router id, MAC, IP, host name,
# SSID or netdev name. Off: only the switch, no source is read. A failure
# here never fails the download.
_async_get_config_entry_diagnostics_traffic = async_get_config_entry_diagnostics


async def _async_time_machine_summary(
    hass: HomeAssistant, entry: OpenWrtConfigEntry
) -> dict[str, Any]:
    """Time Machine switch, source states and counters; never fails."""
    try:
        from collections.abc import Mapping

        from .const import (
            DATA_TIME_MACHINE_STATS,
            OPTION_TIME_MACHINE_CLIENTS,
            OPTION_TIME_MACHINE_ENABLED,
        )
        from .tm_engine import async_get_time_machine, fleet_option
        from .tm_marks import CLIENT_DAY_CAP, MAX_MARKS, QUOTAS, RETENTION_S
        from .tm_query import (
            API_VERSION,
            DEFAULT_LIMIT,
            DEFAULT_WINDOW_S,
            MAX_LIMIT,
            MAX_WINDOW_S,
            Stats,
            time_machine_enabled,
        )
        from .tm_sources import (
            ALL_SOURCE_IDS,
            SOURCE_BUDGET_S,
            ReadRequest,
            async_read_source,
            build_router_map,
        )

        if not time_machine_enabled(hass):
            return {"enabled": False}
        options = getattr(entry, "options", None)
        now = time.time()
        req = ReadRequest(now - DEFAULT_WINDOW_S, now, True, now)
        routers = build_router_map(hass)
        sources: dict[str, Any] = {}
        for source in ALL_SOURCE_IDS:
            result = await async_read_source(hass, source, req, routers)
            sources[source] = {
                "state": result.state,
                "reason": result.reason,
                "count": len(result.marks),
                "truncated": result.truncated,
                "omitted_client_marks": result.omitted_client,
            }
        engine = async_get_time_machine(hass)
        # counts and sizes only: no mark, no id, no pseudonym
        index = engine.stats() if engine is not None else {"loaded": False}
        if engine is not None and engine.recorder is not None:
            index["clients"] = engine.recorder.stats()
        stats = hass.data.get(DATA_TIME_MACHINE_STATS)
        if not isinstance(stats, Stats):
            stats = Stats()
        return _redact(
            {
                "enabled": True,
                "entry_enabled": isinstance(options, Mapping)
                and options.get(OPTION_TIME_MACHINE_ENABLED) is True,
                "clients_enabled": fleet_option(hass, OPTION_TIME_MACHINE_CLIENTS),
                "entry_clients_enabled": isinstance(options, Mapping)
                and options.get(OPTION_TIME_MACHINE_CLIENTS) is True,
                "api_version": API_VERSION,
                "window_s": DEFAULT_WINDOW_S,
                "limits": {
                    "default_window_s": DEFAULT_WINDOW_S,
                    "max_window_s": MAX_WINDOW_S,
                    "default_limit": DEFAULT_LIMIT,
                    "max_limit": MAX_LIMIT,
                    "source_budget_s": SOURCE_BUDGET_S,
                    "retention_s": RETENTION_S,
                    "max_marks": MAX_MARKS,
                    "quotas": dict(QUOTAS),
                    "client_day_cap": CLIENT_DAY_CAP,
                },
                "sources": sources,
                "index": index,
                "counters": stats.as_dict(),
            }
        )
    except Exception as err:  # noqa: BLE001 - the download must not fail
        _LOGGER.debug("Time Machine diagnostics failed: %s", type(err).__name__)
        return {"loaded": False, "error": True}


def _router_log_summary(
    hass: HomeAssistant, entry: OpenWrtConfigEntry
) -> dict[str, Any]:
    """Lines and bytes per program of this router, no text; never fails."""
    try:
        from .router_log_engine import async_get_router_log

        log = async_get_router_log(hass)
        return {"loaded": False} if log is None else log.diagnostics(entry.entry_id)
    except Exception as err:  # noqa: BLE001 - the download must not fail
        _LOGGER.debug("Router log diagnostics failed: %s", type(err).__name__)
        return {"loaded": False, "error": True}


@_sec_wraps(_async_get_config_entry_diagnostics_traffic)
async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: OpenWrtConfigEntry,
) -> dict[str, Any]:
    """Diagnostics of the entry plus the Network Time Machine block."""
    diagnostics = await _async_get_config_entry_diagnostics_traffic(hass, entry)
    diagnostics["time_machine"] = await _async_time_machine_summary(hass, entry)
    diagnostics["router_log"] = _router_log_summary(hass, entry)
    return diagnostics


# --- Ende Network Time Machine ---


# --- Self-Healing (Phase 7, package C1) ---
# The fleet-wide engine as one more block ("self_healing"): the switch, the
# release mode, counts per state and mode, the fixed limits, the safety
# clock (jumps, last tick), the holds (reason, fleet or router, end) and
# the fleet pause, plus the engine and store counters. No router id, action
# id, incident id, entry id, name or address; redacted like the other
# blocks. Off: only the switch, nothing is read. A failure here never fails
# the download.
_async_get_config_entry_diagnostics_tm = async_get_config_entry_diagnostics


def _self_healing_summary(hass: HomeAssistant, entry_id: str) -> dict[str, Any]:
    """Self-Healing counts, limits, safety clock and holds; never fails."""
    try:
        from .heal_engine import (
            TICK_S,
            WRITE_PATH_AVAILABLE,
            async_get_self_healing,
            count_by_state,
            self_healing_enabled,
            write_path_released,
        )
        from .heal_model import FLEET_HOLD_KEY, HealMode
        from .heal_store import (
            MAX_ACTIONS,
            MAX_OPEN_PER_ROUTER,
            STORE_MAX_BYTES,
            TERMINAL_RETENTION_S,
        )

        enabled = self_healing_enabled(hass)
        engine = async_get_self_healing(hass)
        if not enabled or engine is None:
            return {"enabled": enabled, "running": False}
        store = engine.store
        safe = store.now()
        holds = [
            {
                "reason": hold.reason.value,
                "fleet": key == FLEET_HOLD_KEY,
                "no_end": hold.until is None,
                "remaining_s": None
                if hold.until is None
                else max(0, round(hold.until - safe)),
            }
            for key, hold in sorted(store.loop.holds.items())
            if hold.active(safe)
        ]
        router_ids = engine.router_ids()
        modes = dict.fromkeys((m.value for m in HealMode), 0)
        for rid in router_ids:
            modes[engine.effective_mode(rid).value] += 1
        own = engine.router_id_for_entry(entry_id)
        fleet = store.loop.fleet
        paused = fleet.paused(safe)
        return _redact(
            {
                "enabled": True,
                "running": True,
                "release_mode": "observe_only",
                # the same meaning as the panel's read routes (C2-G): the
                # write path counts only while the delivery latch is open
                "write_path": WRITE_PATH_AVAILABLE and write_path_released(entry_id),
                "write_path_released": write_path_released(entry_id),
                "module_enabled_in_store": engine.module_enabled(),
                "this_router_held": own is not None
                and store.loop.hold_on(own, safe) is not None,
                "effective_modes": modes,
                "records_by_state": count_by_state(store.actions.values()),
                "holds": holds,
                "fleet_pause": {
                    "paused": paused,
                    "reason": fleet.reason if paused else None,
                    "remaining_s": max(0, round(fleet.paused_until - safe))
                    if paused and fleet.paused_until is not None
                    else None,
                },
                "safety_clock": {
                    "tick_s": TICK_S,
                    "last_tick_s_ago": engine.stats()["last_tick_s_ago"],
                    "jumps_ahead": store.loop.clock.jumps_ahead,
                    "jumps_back": store.loop.clock.jumps_back,
                },
                "limits": {
                    "max_actions": MAX_ACTIONS,
                    "max_open_per_router": MAX_OPEN_PER_ROUTER,
                    "store_max_bytes": STORE_MAX_BYTES,
                    "terminal_retention_s": TERMINAL_RETENTION_S,
                    "loop": store.settings.limits.to_dict(),
                },
                "store": store.stats(),
                "engine": engine.stats(),
            }
        )
    except Exception as err:  # noqa: BLE001 - the download must not fail
        _LOGGER.debug("Self-Healing diagnostics failed: %s", type(err).__name__)
        return {"loaded": False, "error": True}


@_sec_wraps(_async_get_config_entry_diagnostics_tm)
async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: OpenWrtConfigEntry,
) -> dict[str, Any]:
    """Diagnostics of the entry plus the Self-Healing block.

    A managed-switch entry (1.54.0) returns its own small dump here, before
    any router block is built (the router chain reads
    ``runtime_data.coordinator``, which a switch entry does not have).
    """
    if is_switch_entry(entry):
        return _switch_diagnostics(entry)
    diagnostics = await _async_get_config_entry_diagnostics_tm(hass, entry)
    diagnostics["self_healing"] = _self_healing_summary(hass, entry.entry_id)
    return diagnostics


# --- end Self-Healing ---


# --- Managed SNMP switch (1.54.0, package 3) ---
# Entry data and options plus the coordinator snapshot (contract 7.3) when
# loaded, redacted like the router dump: community, bridge MAC, port MACs
# and the address by the shared exact keys, secrets by substring. The owner's
# texts (switch name, port aliases) are redacted here as well; the shared
# DIAGNOSTICS_TO_REDACT list is not widened for that.
_SWITCH_REDACT_KEYS = frozenset({"alias", "sys_name", "title"})


def _switch_diagnostics(entry: Any) -> dict[str, Any]:
    """Diagnostics of a switch entry (never raises for a half-loaded entry)."""
    coordinator = getattr(
        getattr(entry, "runtime_data", None), "switch_coordinator", None
    )
    data = getattr(coordinator, "data", None)
    return {
        "entry": {
            "device_kind": entry.data.get("device_kind"),
            "data": _redact(dict(entry.data)),
            "options": _redact(dict(entry.options)),
        },
        "loaded": coordinator is not None,
        "snapshot": async_redact_data(_redact(data), _SWITCH_REDACT_KEYS)
        if isinstance(data, dict)
        else None,
    }


# --- end managed SNMP switch


# --- Master router (plan 2026-12-01, package P4) ---
# One more block ("follow") for a router entry: its role (master, follower,
# none) and counts only: chosen and effective followers and networks, results
# and catch-ups by kind, the repair issue. No SSID, no router title, no other
# entry_id; redacted like the other blocks. Without a controller (no router
# loaded) only {"loaded": False}. A failure here never fails the download.
_async_get_config_entry_diagnostics_heal = async_get_config_entry_diagnostics


def _follow_summary(hass: HomeAssistant, entry_id: str) -> dict[str, Any]:
    """Master router counts of one router entry; never fails."""
    try:
        from .follow_engine import async_get_follow_controller

        controller = async_get_follow_controller(hass)
        if controller is None:
            return {"loaded": False}
        return _redact(controller.diagnostics(entry_id))
    except Exception as err:  # noqa: BLE001 - the download must not fail
        _LOGGER.debug("Master router diagnostics failed: %s", type(err).__name__)
        return {"loaded": False, "error": True}


@_sec_wraps(_async_get_config_entry_diagnostics_heal)
async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: OpenWrtConfigEntry,
) -> dict[str, Any]:
    """Diagnostics of the entry plus the master router block (routers only)."""
    diagnostics = await _async_get_config_entry_diagnostics_heal(hass, entry)
    if not is_switch_entry(entry):
        diagnostics["follow"] = _follow_summary(hass, entry.entry_id)
    return diagnostics


# --- end master router


# --- LLM connector (v1, read only; plan 2026-12-07) ---
# One more block ("llm_connector") for a router entry: flags (enabled,
# capable, registered) and counters only. No user, no tool argument, no
# router id. A failure here never fails the download.
_async_get_config_entry_diagnostics_follow = async_get_config_entry_diagnostics


def _llm_connector_summary(hass: HomeAssistant) -> dict[str, Any]:
    """Flags and counters of the LLM connector; never fails."""
    try:
        from .llm_setup import diagnostics_summary

        return diagnostics_summary(hass)
    except Exception as err:  # noqa: BLE001 - the download must not fail
        _LOGGER.debug("LLM connector diagnostics failed: %s", type(err).__name__)
        return {"error": True}


@_sec_wraps(_async_get_config_entry_diagnostics_follow)
async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: OpenWrtConfigEntry,
) -> dict[str, Any]:
    """Diagnostics of the entry plus the LLM connector block (routers only)."""
    diagnostics = await _async_get_config_entry_diagnostics_follow(hass, entry)
    if not is_switch_entry(entry):
        diagnostics["llm_connector"] = _llm_connector_summary(hass)
    return diagnostics


# --- end LLM connector


# --- Weekly report: flags and counters only
_async_get_config_entry_diagnostics_llm = async_get_config_entry_diagnostics


@_sec_wraps(_async_get_config_entry_diagnostics_llm)
async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: OpenWrtConfigEntry,
) -> dict[str, Any]:
    """Diagnostics of the entry plus the weekly report block (routers only)."""
    diagnostics = await _async_get_config_entry_diagnostics_llm(hass, entry)
    if not is_switch_entry(entry):
        from .weekly_engine import async_get_weekly_report

        weekly = async_get_weekly_report(hass)
        diagnostics["weekly_report"] = weekly.summary() if weekly else None
    return diagnostics


# --- end weekly report
