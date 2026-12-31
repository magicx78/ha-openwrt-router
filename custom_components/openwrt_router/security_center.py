"""Security Center wiring (release 1.46.0, part 1; plan 2026-11-17).

One fleet-wide center per Home Assistant instance. It connects the pure
``security_*`` modules to data the integration already has; it makes no
router call of its own and adds none to a poll.

Inputs (all read-only):

* Network intelligence: the center is a ``PollObserver`` of the engine
  (like client stability). Per poll it feeds the Wi-Fi lines and the
  inferred NI events to the detectors, the router uptime (restart guard),
  and the clients of the poll (with the live state of client stability) to
  the trust book. NI incidents are read with ``machine.peek()`` and only
  ever *linked* by their id (``correlate``), never changed or suppressed.
* Enterprise core: core events through ``api.subscribe`` (drift,
  ``router.forgotten``, new backup versions, Traffic Analytics indicators),
  capabilities through the
  registry and ``api.capability``, the module key through
  ``api.async_get_module_key``. The configuration areas of a drift come
  from comparing two *stored* versions (``api.async_compare`` with the
  module actor): no router contact.

Traffic Analytics indicators (wish W2, 1.49.1): ``traffic_analytics.indicator``
core events (schema v1) are checked strictly (:func:`traffic_indicator_hint`)
and become one ``traffic_indicator`` timeline note each, with the
``evidence_ref`` Traffic resolves. Limits: at most
:data:`SEC_TRAFFIC_PER_HOUR` per hour (the rest counted), each evidence
reference once. A traffic indicator is a statistical deviation: it never
opens an incident. Those that describe connections (not volumes) count as a
device trust indicator when the running Traffic engine recognises its own
pseudonym in a device the trust book knows; the pseudonym and the point id
are not kept.

Outputs: own ``sec_*`` incidents (own counters, cap 100), a timeline,
events on the core bus only through ``api.emit`` (security ring), and a
masked overview. Manual actions go through the core guard (admin users
only) and are audited.

Default off: without ``enabled`` the center only reads its store. It
registers no observer and no listener, writes nothing and emits nothing.
Every entry point catches its own errors (logged without identities) so a
poll, a core event or a setup never fails because of the center.

Part 2: the syslog receiver (``security_syslog``) runs only while the center
is on and ``log_path`` is ``syslog``; its records pass the ``Deduper`` (one
for all paths, marks kept across path changes) before the detectors see
them, and ``Liveness`` turns them into the firewall/DNS log source states.
The sender allowlist comes from the core's router registry.

Built-in collector (``security_polllog``, the default ``log_path``): the
firewall and DNS lines of the log read the coordinator does anyway, no socket
and no further call. Login lines (SSH, LuCI) come from that read whatever the
log path is; syslog datagrams never feed them.

Findings of other readers (both only while somebody uses them): a new port
opening (:meth:`SecurityCenter.note_openings`, called when the openings were
read for the panel) and a foreign station with an own network name
(:meth:`SecurityCenter.note_scan`, called by the administrator's scan).

After each poll
the center publishes a counts-only ``fleet_view`` for the fleet sensors
(``security_entities``) and signals ``SIGNAL_SECURITY_CENTER``.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import math
import re
import time
from collections import deque
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from types import SimpleNamespace
from typing import Any, Final

import voluptuous as vol
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.json import prepare_save_json
from homeassistant.helpers.storage import Store

from .const import (
    DATA_SECURITY_CENTER,
    SEC_COUNT_WINDOW_SECONDS,
    SEC_DEFAULT_SYSLOG_PORT,
    SEC_DRIFT_HINT_WINDOW_SECONDS,
    SEC_DRIFT_RESOLVE_WINDOW_SECONDS,
    SEC_DRIFT_RETRY_SECONDS,
    SEC_INCIDENT_AUTO_RESOLVE_SECONDS,
    SEC_INCIDENT_CAP,
    SEC_SAVE_DELAY_SECONDS,
    SEC_STORE_KEY,
    SEC_STORE_MAX_BYTES,
    SEC_STORE_MINOR_VERSION,
    SEC_STORE_VERSION,
    SEC_SYSLOG_BIND_HOST,
    SEC_SYSLOG_BUFFER_MAX,
    SEC_SYSLOG_RESOLVE_EVERY_S,
    SEC_SYSLOG_RETRY_SECONDS,
    SEC_TIMELINE_DAYS,
    SEC_TIMELINE_MAX,
    SEC_TIMELINE_TRAFFIC_MAX,
    SIGNAL_SECURITY_CENTER,
)
from .core_errors import AuthorizationError
from .core_masking import MASK, pseudonymise_fields
from .core_models import (
    FLEET_ROUTER_ID,
    ActionClass,
    Actor,
    ActorKind,
    Capability,
    CoreEvent,
    CoreEventType,
    EventResult,
    InstallationKeyState,
    Severity,
    VerifiedActor,
)
from .device_names import names_by_ip
from .device_records import async_get_device_records
from .oui import lookup_vendor
from .router_log_engine import async_release_log_port
from .security_baseline import BaselineBook
from .security_logfmt import FMT_DNS_QUERY, FMT_DNS_REPLY, FMT_FW4, FORMAT_CONFIRMED
from .security_logsrc import (
    KIND_SOURCES,
    Deduper,
    KeyAssigner,
    Liveness,
    NullLogSource,
    SecLogRecord,
)
from .security_model import (
    AUDIT_MANDATORY_TYPES,
    EVENT_PREFIX,
    IDENTITY_KEY_PURPOSE,
    INCIDENT_PREFIX,
    MODULE_SOURCE,
    Assessment,
    Availability,
    DataSource,
    LogPath,
    SecCategory,
    SecurityEvent,
    SourceStatus,
    check_module_key,
    client_ref,
    event_actor,
    event_type,
    forget_router,
    forgotten_router_id,
    keyed_id,
    make_dedup_key,
    make_event_id,
    mask_identities,
    normalize_mac,
    sealed_event,
    source_status,
    status_from_capability,
    valid_router_id,
)
from .security_polllog import AUTH_KINDS, LOG_KINDS, poll_records, zone_offset
from .security_rules import (
    AUTH_FAIL_KINDS,
    DNS_MAX_RESOLVERS,
    DRIFT_KIND,
    SUCCESS_KINDS,
    DetectorResult,
    DetectorSet,
    DnsPolicy,
    FirewallMgmtAccessDetector,
    IncidentRef,
    check_sources,
    correlate,
    default_detectors,
    is_loopback_client,
    make_dns_policy,
    results_events,
)
from .security_score import (
    FACTOR_ACTIVITY,
    FACTOR_AUTH,
    FACTOR_CONFIG,
    FACTOR_INCIDENTS,
    FACTOR_SEGMENTATION,
    FACTOR_UNKNOWN,
    compute_score,
    device_load,
    incident_load,
)
from .security_syslog import (
    REASON_NOT_STARTED,
    REASON_RATE_LIMITED,
    SyslogReceiver,
    async_resolve_host,
    sender_address,
)
from .security_trust import Indicator, NoticeKind, TrustBook, TrustNotice, TrustState
from .security_zones import ZoneBook
from .store_guard import async_save_quietly

_LOGGER = logging.getLogger(__name__)

_FLUSH_KEY = f"{DATA_SECURITY_CENTER}_flush"
_DAY = 86400.0

# --- incidents and statuses ----------------------------------------------------------

STATUS_OPEN = "open"
STATUS_RESOLVED = "resolved"
STATUS_CONFIRMED = "confirmed"
INCIDENT_STATUSES = (STATUS_OPEN, STATUS_RESOLVED, STATUS_CONFIRMED)
_ACTIVE_STATUSES = frozenset({STATUS_OPEN, STATUS_CONFIRMED})

# Full store (review 2, M3): open and confirmed hints are never evicted for
# new ones; a new hint that finds no room is dropped and counted, with at
# most one timeline note per window. Core events of new hints are limited
# to SEC_EVENT_BURST per SEC_EVENT_BURST_WINDOW_SECONDS (the rest counted),
# so a flood of findings cannot fill the core's security ring.
SEC_CAP_NOTE_WINDOW_SECONDS = 3600.0
SEC_EVENT_BURST = 20
SEC_EVENT_BURST_WINDOW_SECONDS = 600.0
TEXT_CAP_REACHED = (
    "Obergrenze erreicht: neue Hinweise werden nicht gespeichert, bis "
    "erledigte Hinweise Platz machen (offene und bestätigte bleiben)"
)
# Two fixed quotas of the store (review 4, #1; replaces the displacement of
# review 3). Hints from the syslog receiver (firewall and DNS logs; senders
# can be forged by UDP in the LAN) and hints of all other sources (Wi-Fi,
# drift, device trust ...; Wi-Fi findings can be caused over the air) each
# get at most 50 places. A full class drops its own new hint (counted, one
# timeline note per window); the other class is never touched. The class
# comes from the detector's data source, never from line content. Within a
# class resolved hints make room, oldest first; open and confirmed hints are
# never removed for a new one, and confirmed hints count in their class.
SEC_LOG_INCIDENT_QUOTA = 50
SEC_OTHER_INCIDENT_QUOTA = 50
# Reserve inside the "other" class (1.46.2): 10 of its 50 places are only for
# non-Wi-Fi sources (drift, device trust), so Wi-Fi hints get at most 40 and
# a Wi-Fi flood (over the air) cannot block a drift or trust hint. No
# displacement: a full Wi-Fi share drops its own new hint (counted, one
# timeline note per window); resolved Wi-Fi hints make room, but only if that
# is enough. The share comes from the detector's data source.
SEC_OTHER_RESERVED_NON_WIFI = 10
# Traffic Analytics indicators (W2): accepted per hour at most, evidence
# references remembered for the "once only" rule (memory only).
TRAFFIC_EVENT_TYPE = "traffic_analytics.indicator"
TRAFFIC_EVENT_SOURCE = "traffic_analytics"
TRAFFIC_SCHEMA_VERSION = 1
TRAFFIC_INDICATORS: frozenset[str] = frozenset(
    {
        "unusual_outbound_connections",
        "unusual_traffic_volume",
        "new_communication_destinations",
        "changed_protocol_distribution",
        "unusual_inter_vlan_traffic",
        "suspicious_connection_rate",
    }
)
TRAFFIC_COVERAGES: frozenset[str] = frozenset(
    {"full", "partial", "estimated", "unavailable", "unknown"}
)
SEC_TRAFFIC_PER_HOUR = 20
SEC_TRAFFIC_REFS_MAX = 200
TEXT_TRAFFIC_INDICATOR = (
    "Traffic-Auffälligkeit (statistische Abweichung, kein Beleg für einen Angriff)"
)
SEC_WIFI_INCIDENT_QUOTA = SEC_OTHER_INCIDENT_QUOTA - SEC_OTHER_RESERVED_NON_WIFI
LOG_DATA_SOURCES: frozenset[str] = frozenset(
    {DataSource.FIREWALL_LOG.value, DataSource.DNS_QUERY_LOG.value}
)
# Hints that share the quota of the log class: whoever is in the home network
# can cause as many login hints as it has addresses.
LOG_CLASS_SOURCES: frozenset[str] = LOG_DATA_SOURCES | {
    DataSource.ADMIN_LOGIN_LOG.value
}
# Fleet sources (1.46.2): available once ONE router delivers lines; only the
# gateway logs firewall and DNS traffic, access points never do.
FLEET_SOURCES: frozenset[str] = LOG_DATA_SOURCES
_LOG_CATEGORIES = frozenset({"firewall", "dns"})  # stores before review 3
TEXT_LOG_QUOTA = (
    "Obergrenze für Hinweise aus Logzeilen erreicht: neue Hinweise aus "
    "Logzeilen werden nicht gespeichert, bis erledigte Platz machen"
)
TEXT_OTHER_QUOTA = (
    "Obergrenze für Hinweise aus WLAN, Konfiguration und Geräten erreicht: "
    "neue Hinweise dieser Quellen werden nicht gespeichert, bis erledigte "
    "Platz machen"
)
TEXT_WIFI_QUOTA = (
    "Obergrenze für WLAN-Hinweise erreicht: neue WLAN-Hinweise werden nicht "
    "gespeichert, bis erledigte Platz machen; 10 Plätze bleiben für "
    "Konfiguration und Geräte frei"
)
TEXT_SEEN_AGAIN = "Erneut beobachtet (Hinweis ist bestätigt)"
# Module key (review 4, #4): while an active center has none, the poll asks
# the core again at this fixed interval (no router call; memory only).
SEC_MODULE_KEY_RETRY_SECONDS = 300.0
# Core binding (1.46.2): missing at start (no API, or the event registration
# failed) -> the poll tries again at the same interval, one WARNING per state.
SEC_CORE_RETRY_SECONDS = SEC_MODULE_KEY_RETRY_SECONDS
# Devices that became suspicious while the key was missing: their hint is
# caught up once the key is there (memory only, at most this many devices).
SEC_MISSED_SUSPICIOUS_MAX = 256
# Not ready (review 3, #6): no hint is recorded before the core hands out
# the module key; counts and score are unknown until then.
REASON_MODULE_KEY_MISSING = "module_key_missing"
# A core AuthorizationError of the guard (review 3, #4): a refusal, no details.
REASON_AUTHORIZATION_FAILED = "authorization_failed"

# Availability of one detection in the overview.
DETECTION_AVAILABLE = "available"
DETECTION_NOT_AVAILABLE = "not_available"
DETECTION_LIMITED = "limited"

# Reasons of the off-router log path. The syslog receiver adds its own
# (``security_syslog.REASON_*``: port in use, permission denied, ...).
# Built-in collector: this router's log was not read lately.
REASON_LOG_NOT_READ = "log_not_read"
# The router's management address is no IP literal, or no router sends from
# it: its lines cannot be told apart from foreign ones, so none are taken.
REASON_SENDER_UNKNOWN = "sender_not_allowed"
REASON_NO_CORE = "no_core"
REASON_NO_ENGINE = "no_engine"

# Guard actions (registered on first use; admin users only).
ACTION_CONFIRM_DEVICE = f"{MODULE_SOURCE}.confirm_device"
_ACTION_TEXT: Final = {
    "confirmed": "Gerät bestätigt",
    "unconfirmed": "Bestätigung zurückgenommen",
    "renamed": "Gerät benannt",
}
ACTION_SET_DEVICE_NAME = f"{MODULE_SOURCE}.set_device_name"
ACTION_SET_INCIDENT_STATUS = f"{MODULE_SOURCE}.set_incident_status"
ACTION_UPDATE_SETTINGS = f"{MODULE_SOURCE}.update_settings"
_ACTIONS = (
    ACTION_CONFIRM_DEVICE,
    ACTION_SET_DEVICE_NAME,
    ACTION_SET_INCIDENT_STATUS,
    ACTION_UPDATE_SETTINGS,
)
EVENT_INCIDENT_STATUS = event_type("incident_status_changed")
EVENT_SETTINGS = event_type("settings_changed")

# Detector -> trust indicator of the client it names. Only Wi-Fi findings
# name a device (MAC); firewall and DNS findings name an IP address and no
# IP is looked up to a MAC, so they mark no device (review 3, #2).
INDICATOR_OF: Mapping[str, Indicator] = {
    "wifi_auth_repeat": Indicator.LOGIN_FAILURES,
    "wifi_multi_ap_auth": Indicator.MULTI_AP_AUTH,
    "wifi_assoc_burst": Indicator.ASSOC_BURST,
}
# Traffic indicators that say something about a device's connections. Volumes
# and new destinations are everyday life (an update, a new game) and would
# only turn harmless devices into suspicious ones.
TRAFFIC_DEVICE_INDICATORS: frozenset[str] = frozenset(
    {
        "unusual_outbound_connections",
        "unusual_inter_vlan_traffic",
        "suspicious_connection_rate",
    }
)
# The same MAC in the client list of two routers for this long without a
# break: roaming takes seconds, a forgotten entry at the old access point a
# few minutes. Only an indicator, at most once per device in the window.
SEC_SAME_MAC_SECONDS = 900.0
SEC_SAME_MAC_REPEAT_SECONDS = 3600.0
SEC_SAME_MAC_FRESH_SECONDS = 600.0
SEC_OPENINGS_KNOWN_MAX = 400  # remembered openings per router
_UPNP_PREFIX = "u:"
SEC_SCAN_HINTS_MAX = 5  # foreign stations with an own name, per scan
# Plan D-REUSE: NI incident types that already cover a finding. With an
# open linked NI incident of the counterpart type no sec_* incident is
# opened; the finding is linked in the timeline instead.
REUSED_NI_TYPES: frozenset[str] = frozenset(
    {
        "system_reboot",
        "wifi_auth_failures",
        "wifi_auth_wave",
        "wifi_mass_disconnect",
        "dhcp_conflict",
        "system_conntrack_jump",
    }
)
NI_COUNTERPART: Mapping[str, str] = {
    "wifi_auth_repeat": "wifi_auth_failures",
    "wifi_auth_many_clients": "wifi_auth_wave",
    "wifi_deauth_cluster": "wifi_mass_disconnect",
}
_NI_OPEN = frozenset({"active", "acknowledged"})

# Score factor -> detectors whose limitations make it partial.
_FACTOR_DETECTORS: Mapping[str, tuple[str, ...]] = {
    FACTOR_AUTH: ("wifi_auth_repeat", "wifi_multi_ap_auth"),
    FACTOR_ACTIVITY: (
        "fw_blocked",
        "fw_port_scan_hint",
        "fw_mgmt_access",
        "dns_rate",
        "dns_nxdomain_cluster",
        "dns_many_domains",
        "dns_tunnel_hint",
        "admin_login_repeat",
    ),
    FACTOR_SEGMENTATION: ("vlan_segmentation_drift", "fw_inter_vlan"),
}

# German texts (plan D-WORDING: "Hinweis" / "Hypothese"; a configuration
# change is never called an attack).
TITLES: Mapping[str, str] = {
    "wifi_auth_repeat": "Wiederholte WLAN-Anmeldefehler eines Geräts",
    "wifi_auth_many_clients": "Anmeldefehler vieler Geräte an einem Zugangspunkt",
    "wifi_assoc_burst": "Auffällig viele WLAN-Verbindungsversuche",
    "wifi_deauth_cluster": "Gehäufte WLAN-Abmeldungen",
    "wifi_multi_ap_auth": "Anmeldefehler eines Geräts an mehreren Zugangspunkten",
    "fw_blocked": "Ungewöhnlich viele blockierte Verbindungen",
    "fw_port_scan_hint": "Hinweis auf eine Port-Abfrage",
    "fw_mgmt_access": "Zugriffsversuche auf die Router-Verwaltung",
    "fw_inter_vlan": "Verbindungsversuche zwischen Netzsegmenten",
    "vlan_segmentation_drift": "Segmentierungsrelevante Konfigurationsänderung",
    "dns_rate": "Ungewöhnlich viele DNS-Anfragen",
    "dns_nxdomain_cluster": "Gehäufte DNS-Anfragen an nicht vorhandene Namen",
    "dns_many_domains": "Auffällig viele verschiedene DNS-Namen",
    "dns_tunnel_hint": "Hinweis auf ungewöhnliche DNS-Namen",
    "trust_suspicious": "Gerät mit mehreren Auffälligkeiten",
    "admin_login_repeat": "Wiederholt falsches Passwort an der Router-Verwaltung",
    "admin_login_public": "Anmeldung an der Router-Verwaltung aus dem Internet",
    "port_opening_new": "Neuer offener Zugang aus dem Internet",
    "own_ssid_foreign": "Eigener WLAN-Name von einem unbekannten Sender",
}
HINTS: Mapping[str, str] = {
    "wifi_assoc_burst": (
        "Das Gerät verbindet sich immer wieder neu. Meist ist der Empfang "
        "schlecht, oder es springt zwischen zwei Funkmodulen hin und her."
    ),
    "fw_blocked": (
        "Die Firewall hat gearbeitet und die Verbindungen blockiert. Meist "
        "sucht ein Gerät etwas, das es in seinem Netz nicht erreichen darf."
    ),
    "dns_rate": (
        "Ein Gerät fragt deutlich mehr Internetadressen ab als sonst. Meist "
        "steckt ein Update, ein Neustart oder ein Programm dahinter, das "
        "eine Adresse nicht erreicht."
    ),
    "dns_nxdomain_cluster": (
        "Ein Gerät sucht viele Adressen, die es nicht gibt. Meist ist ein "
        "Programm falsch eingestellt oder sucht ein Gerät, das nicht mehr da ist."
    ),
    "trust_suspicious": (
        "Bei diesem Gerät kamen in kurzer Zeit mehrere Auffälligkeiten "
        "zusammen. Welche das sind, steht unter „Belege“."
    ),
    "admin_login_repeat": (
        "Bitte prüfen, wem die Adresse gehört. Oft ist es ein gespeichertes "
        "altes Passwort, auch bei Home Assistant selbst (SSH-Zugang)."
    ),
    "admin_login_public": (
        "Wer sich hier angemeldet hat, kannte die Zugangsdaten. Warst du das "
        "nicht, ändere das Passwort des Routers und schließe den Zugang."
    ),
    "port_opening_new": (
        "Seit dem letzten Blick auf die Portfreigaben neu. Bitte prüfen, ob "
        "die Freigabe gewollt ist."
    ),
    "own_ssid_foreign": (
        "Ein Sender, den Home Assistant nicht kennt, nutzt einen deiner "
        "WLAN-Namen. Ein eigener Zugangspunkt oder Repeater, der nicht in "
        "Home Assistant steht, ist harmlos; dann den Hinweis bestätigen."
    ),
}
HINT_DEFAULT = "Hinweis zur Prüfung; kein Beleg für eine Ursache."
HINT_DRIFT = (
    "Konfigurationsänderung in einem segmentierungsrelevanten Bereich ({areas}). "
    "Bitte prüfen, ob die Änderung geplant war."
)
HINT_DRIFT_BEFORE = (
    "Kurz vorher gab es eine Konfigurationsänderung an diesem Router "
    "(zeitlicher Zusammenhang, keine belegte Ursache)."
)
TEXT_DRIFT_SEEN = "Konfigurationsänderung erkannt"
TEXT_REUSED = "Bereits durch einen vorhandenen Netzwerk-Vorfall abgedeckt"
NOTICE_TEXTS: Mapping[str, str] = {
    NoticeKind.NEW_DEVICE: "Neues Gerät",
    NoticeKind.PRIVATE_MAC: "Neues Gerät mit privater MAC-Adresse",
    NoticeKind.INCOMPLETE: "Gerät ohne Verlaufsdaten",
    NoticeKind.IP_CHURN: "Gerät wechselt häufig die IP-Adresse",
    NoticeKind.SUSPICIOUS: "Gerät mit mehreren Auffälligkeiten",
    NoticeKind.CAPACITY: "Geräteliste voll",
}

_COUNTERS = (
    "polls",
    "polls_unmapped",
    "findings",
    "findings_not_ready",
    "incidents_opened",
    "incidents_merged",
    "incidents_reopened",
    "incidents_resolved",
    "incidents_dropped",
    "incidents_cap_dropped",
    "incidents_log_quota_dropped",
    "incidents_other_quota_dropped",
    "incidents_wifi_quota_dropped",
    "incidents_reused",
    "notices",
    "drifts_seen",
    "drifts_resolved",
    "drifts_area_unknown",
    "events_emitted",
    "events_failed",
    "events_throttled",
    "actions",
    "actions_denied",
    "routers_forgotten",
    "errors",
    "load_errors",
    "store_trimmed",
    "log_records",
    "syslog_starts",
    "traffic_indicators",
    "traffic_indicators_invalid",
    "traffic_indicators_limited",
    "traffic_indicators_duplicate",
    "traffic_indicators_device",
    "poll_log_records",
    "poll_log_gaps",
    "same_mac_seen",
    "openings_new",
    "foreign_stations",
)


class _HourCount:
    """Count per minute over the last ``SEC_COUNT_WINDOW_SECONDS`` (memory only).

    At most one bucket per minute of the window, so the size stays bounded
    whatever the input rate; times outside the window are not counted.
    """

    __slots__ = ("_buckets",)

    def __init__(self) -> None:
        self._buckets: dict[int, int] = {}

    def add(self, ts: float, now: float, n: int = 1) -> None:
        if (
            n <= 0
            or not math.isfinite(ts)
            or not 0 <= now - ts < SEC_COUNT_WINDOW_SECONDS
        ):
            return
        minute = int(ts // 60)
        self._buckets[minute] = self._buckets.get(minute, 0) + n
        self._prune(now)

    def total(self, now: float) -> int:
        self._prune(now)
        return sum(self._buckets.values())

    def _prune(self, now: float) -> None:
        oldest = int((now - SEC_COUNT_WINDOW_SECONDS) // 60)
        newest = int(now // 60)
        for minute in [m for m in self._buckets if m <= oldest or m > newest]:
            del self._buckets[minute]

    def clear(self) -> None:
        self._buckets.clear()


class SecurityCenterError(HomeAssistantError):
    """A refused or impossible Security Center action (``reason`` says why)."""

    def __init__(self, reason: str, message: str | None = None) -> None:
        """Error with a machine reason."""
        super().__init__(message or f"Security Center: {reason}")
        self.reason = reason


# --- settings --------------------------------------------------------------------------


def default_settings() -> dict[str, Any]:
    """The center is off (plan D-OFF); once on, the built-in collector reads
    the log lines the poll has anyway (no socket, nothing to set up)."""
    return {
        "enabled": False,
        "log_path": LogPath.COLLECTOR.value,
        # address the syslog receiver listens on (only log_path "syslog")
        "syslog_host": SEC_SYSLOG_BIND_HOST,
        "syslog_port": SEC_DEFAULT_SYSLOG_PORT,
        "thresholds": {},
        "subnet_zones": {},
        # Known DNS resolvers/forwarders besides those DHCP hands out
        # (option 6, found automatically); 1.58.0
        "dns_resolvers": [],
    }


_DETECTOR_IDS = frozenset(d.id for d in default_detectors().detectors)


def _threshold_map(value: Any) -> dict[str, float]:
    if not isinstance(value, Mapping):
        raise vol.Invalid("thresholds must be a mapping")
    out: dict[str, float] = {}
    for key, number in value.items():
        if key not in _DETECTOR_IDS:
            raise vol.Invalid("unknown detector")
        if (
            isinstance(number, bool)
            or not isinstance(number, int | float)
            or not 1 <= number <= 100000
        ):
            raise vol.Invalid("threshold must be a number from 1 to 100000")
        out[str(key)] = number
    return out


def _zone_map(value: Any) -> dict[str, str]:
    if not isinstance(value, Mapping):
        raise vol.Invalid("subnet_zones must be a mapping")
    if len(value) > 64:
        raise vol.Invalid("at most 64 subnets")
    out: dict[str, str] = {}
    for cidr, zone in value.items():
        try:
            net = ipaddress.ip_network(str(cidr), strict=False)
        except ValueError as err:
            raise vol.Invalid("invalid subnet") from err
        if (
            not isinstance(zone, str)
            or not 1 <= len(zone) <= 32
            or not all(c.isalnum() or c in "_-" for c in zone)
        ):
            raise vol.Invalid("invalid zone name")
        out[str(net)] = zone.lower()
    return out


def _resolver_list(value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > DNS_MAX_RESOLVERS:
        raise vol.Invalid(
            f"dns_resolvers must be a list of at most {DNS_MAX_RESOLVERS}"
        )
    out: list[str] = []
    for item in value:
        try:
            addr = ipaddress.ip_address(item.strip() if isinstance(item, str) else "")
        except ValueError as err:
            raise vol.Invalid("dns_resolvers: not an IP address") from err
        if isinstance(addr, ipaddress.IPv6Address) and addr.scope_id:
            # a zone (fe80::53%br-lan) never matches a log line's address
            raise vol.Invalid("dns_resolvers: no IPv6 zone allowed")
        out.append(addr.compressed)
    return list(dict.fromkeys(out))


def _bind_host(value: Any) -> str:
    address = sender_address(value)
    if address is None or ipaddress.ip_address(address).is_multicast:
        raise vol.Invalid("syslog_host must be an IP address of Home Assistant")
    return address


SETTINGS_SCHEMA = vol.Schema(
    {
        vol.Required("enabled"): bool,
        vol.Required("log_path"): vol.In([p.value for p in LogPath]),
        vol.Required("syslog_port"): vol.All(
            vol.Coerce(int), vol.Range(min=1024, max=65535)
        ),
        vol.Required("syslog_host"): _bind_host,
        vol.Required("thresholds"): _threshold_map,
        vol.Required("subnet_zones"): _zone_map,
        vol.Required("dns_resolvers"): _resolver_list,
    },
    extra=vol.PREVENT_EXTRA,
)


def merge_settings(current: Mapping[str, Any], update: Any) -> dict[str, Any]:
    """``current`` with ``update`` applied; vol.Invalid if the result is bad."""
    if not isinstance(update, Mapping):
        raise vol.Invalid("settings update must be a mapping")
    return SETTINGS_SCHEMA({**current, **update})


def settings_from_store(raw: Any) -> dict[str, Any]:
    """Stored settings, every unusable value back at its default.

    Keys that are no longer settings (``keep_dns_names`` before 1.46.0) are
    dropped: only the default keys are read.
    """
    settings = default_settings()
    if not isinstance(raw, Mapping):
        return settings
    for key in settings:
        if key not in raw:
            continue
        try:
            settings = SETTINGS_SCHEMA({**settings, key: raw[key]})
        except vol.Invalid:
            continue
    return settings


# --- small helpers -----------------------------------------------------------------------


def _client_ip(value: Any) -> str | None:
    """Plain IP of a log finding's client; None for a MAC or no address.

    Firewall and DNS findings name their client by IP (the log line has no
    MAC); the MAC pseudonym ``client_ref`` cannot hold it (1.58.0).
    """
    if not isinstance(value, str) or len(value) > 45 or normalize_mac(value):
        return None
    try:
        return ipaddress.ip_address(value.strip()).compressed
    except ValueError:
        return None


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


_EVIDENCE_REF = re.compile(r"evr_[0-9a-f]{16}")
_TRAFFIC_KIND = re.compile(r"[a-z0-9_]{1,48}")


def traffic_indicator_hint(event: Any) -> dict[str, Any] | None:
    """The checked content of a Traffic indicator event (None: refused).

    Schema v1 of ``traffic_analytics.indicator``: source and type exact,
    a contract router id, a known indicator name, an ``evr_`` evidence
    reference, a short kind token, finite numbers or None. Only these fields
    are kept: no ``client_ref``, no point id, no free text.
    """
    if getattr(event, "source", None) != TRAFFIC_EVENT_SOURCE:
        return None
    if str(getattr(event, "type", "")) != TRAFFIC_EVENT_TYPE:
        return None
    rid = valid_router_id(getattr(event, "router_id", None))
    ts = _ts(getattr(event, "ts", None))
    data = getattr(event, "data", None)
    if rid is None or ts is None or not isinstance(data, Mapping):
        return None
    version = data.get("v")
    if isinstance(version, bool) or version != TRAFFIC_SCHEMA_VERSION:
        return None
    indicator, ref, kind = (
        data.get("indicator"),
        data.get("evidence_ref"),
        data.get("kind"),
    )
    if indicator not in TRAFFIC_INDICATORS:
        return None
    if not isinstance(ref, str) or _EVIDENCE_REF.fullmatch(ref) is None:
        return None
    if not isinstance(kind, str) or _TRAFFIC_KIND.fullmatch(kind) is None:
        return None
    numbers: dict[str, float | None] = {}
    for name in ("observed", "threshold"):
        raw = data.get(name)
        if raw is not None and _num(raw) is None:
            return None
        numbers[name] = _num(raw)
    window = data.get("window_s")
    if window is not None and (
        _num(window) is None or not 0 < float(window) <= 30 * 86400
    ):
        return None
    coverage = data.get("coverage")
    if coverage is not None and coverage not in TRAFFIC_COVERAGES:
        return None
    confidence = _num(getattr(event, "confidence", None))
    if confidence is not None and not 0.0 <= confidence <= 1.0:
        confidence = None
    return {
        "ts": ts,
        "router_id": rid,
        "indicator": indicator,
        "evidence_ref": ref,
        "kind": kind,
        "observed": numbers["observed"],
        "threshold": numbers["threshold"],
        "window_s": None if window is None else float(window),
        "coverage": coverage,
        "confidence": confidence,
    }


def _severity(value: Any) -> Severity:
    try:
        return Severity(value)
    except ValueError:
        return Severity.WARNING


def _evidence_value(event: SecurityEvent, name: str) -> str | None:
    prefix = f"{name}="
    for item in event.evidence:
        if item.startswith(prefix):
            return item[len(prefix) :]
    return None


def _ts(value: Any) -> float | None:
    """Epoch seconds of a datetime (or a number), else None."""
    stamp = getattr(value, "timestamp", None)
    if callable(stamp):
        try:
            return float(stamp())
        except (TypeError, ValueError, OverflowError):
            return None
    return _num(value)


def _is_admin(actor: Any) -> bool:
    """A verified, fresh admin user (the only one who sees plain identities)."""
    if not isinstance(actor, VerifiedActor):
        return False
    try:
        return (
            actor.actor.kind is ActorKind.USER and actor.is_admin and actor.is_fresh()
        )
    except Exception:  # noqa: BLE001 - a broken actor is no admin
        return False


@dataclass(slots=True)
class DriftNote:
    """One drift of one router as the core reported it (no values inside)."""

    router_id: str
    drift_id: str
    ts: float
    baseline: str | None
    critical: bool = False
    areas: list[str] | None = None
    state: str = "pending"  # pending | resolved | unknown
    fed: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Store form."""
        return {
            "router_id": self.router_id,
            "drift_id": self.drift_id,
            "ts": self.ts,
            "baseline": self.baseline,
            "critical": self.critical,
            "areas": self.areas,
            "state": self.state,
            "fed": self.fed,
        }

    @classmethod
    def from_dict(cls, data: Any) -> DriftNote | None:
        """Lenient inverse of :meth:`to_dict`."""
        if not isinstance(data, Mapping):
            return None
        rid = valid_router_id(data.get("router_id"))
        drift_id = data.get("drift_id")
        ts = _num(data.get("ts"))
        if rid is None or not isinstance(drift_id, str) or not drift_id or ts is None:
            return None
        areas = data.get("areas")
        baseline = data.get("baseline")
        state = data.get("state")
        return cls(
            router_id=rid,
            drift_id=drift_id[:128],
            ts=ts,
            baseline=baseline if isinstance(baseline, str) else None,
            critical=data.get("critical") is True,
            areas=[str(a)[:32] for a in areas] if isinstance(areas, list) else None,
            state=state if state in ("pending", "resolved", "unknown") else "pending",
            fed=data.get("fed") is True,
        )


@dataclass(slots=True)
class _Binding:
    """What the center holds of the running core (released on deactivate)."""

    core: Any = None
    api: Any = None
    removers: list[Callable[[], None]] = field(default_factory=list)
    events_ok: bool = False
    # remover of the event prefix: the proof the core asks for a module key
    registration: Callable[[], None] | None = None
    actions_ok: bool = False


# --- life cycle --------------------------------------------------------------------------


@callback
def async_get_security_center(hass: HomeAssistant) -> SecurityCenter | None:
    """The running Security Center, or None."""
    center = hass.data.get(DATA_SECURITY_CENTER)
    return center if isinstance(center, SecurityCenter) else None


async def async_setup_security_center(
    hass: HomeAssistant, entry: Any, coordinator: Any
) -> SecurityCenter:
    """Create/load the per-HA center once and add this entry to it.

    Runs after network intelligence, client stability and the configuration
    manager are set up for the entry. Off by default: then only the store
    is read.
    """
    center = async_get_security_center(hass)
    if center is None:
        center = SecurityCenter(hass)
        hass.data[DATA_SECURITY_CENTER] = center
    await center.async_load()
    center.add_entry(entry.entry_id, coordinator)
    if center.enabled:
        await center.async_activate()
        center._stage("publish", center._publish, center._now())
    # part 2: HTTP routes (once per HA run) and the fleet sensors
    center._stage("http routes", _register_views, hass)
    center._sync_entities()
    return center


def _register_views(hass: HomeAssistant) -> None:
    from .security_views import async_register_security_views

    async_register_security_views(hass)


async def async_release_security_center(hass: HomeAssistant, entry_id: str) -> None:
    """Drop the entry; after the last one stop and write the store now."""
    center = async_get_security_center(hass)
    if center is None:
        return
    center.remove_entry(entry_id)
    try:
        from .security_entities import async_entry_unloaded

        # the fleet sensors move to another entry if this one hosted them
        async_entry_unloaded(hass, entry_id, last=not center.entry_count)
    except Exception as err:  # noqa: BLE001 - the unload goes on
        center._fail("sensor release", err)
    if center.entry_count:
        if center.syslog is not None:
            center._stage("log senders", center._refresh_senders)
        return
    hass.data.pop(DATA_SECURITY_CENTER, None)
    center.close()
    claim: asyncio.Future[None] = asyncio.get_running_loop().create_future()
    hass.data[_FLUSH_KEY] = claim
    try:
        if center.dirty:
            await center.async_flush()
    finally:
        claim.set_result(None)
        if hass.data.get(_FLUSH_KEY) is claim:
            hass.data.pop(_FLUSH_KEY, None)


def _store_size(payload: dict[str, Any]) -> int:
    """Bytes of the store file exactly as HA's ``Store`` writes it."""
    wrapped = {
        "version": SEC_STORE_VERSION,
        "minor_version": SEC_STORE_MINOR_VERSION,
        "key": SEC_STORE_KEY,
        "data": payload,
    }
    _mode, data = prepare_save_json(wrapped)
    return len(data.encode("utf-8") if isinstance(data, str) else data)


def _backup_file(path: Any) -> bool:
    from .net_engine import _backup_file as backup

    return backup(path)


KIND_TRAFFIC_NOTE: Final = "traffic_indicator"
# What blocks a new hint (SecurityCenter._plan_room).
_ROOM_WIFI: Final = "wifi_quota"
_ROOM_CLASS: Final = "class_quota"
_ROOM_CAP: Final = "cap"


def _trim_timeline(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Apply both timeline caps (1.49.3), oldest first, order kept.

    Traffic notes: at most SEC_TIMELINE_TRAFFIC_MAX. All entries: at most
    SEC_TIMELINE_MAX, and the room is made by Traffic notes first, so a
    Traffic note never displaces a security entry.
    """
    traffic = sum(1 for t in rows if t.get("kind") == KIND_TRAFFIC_NOTE)
    drop_traffic = max(0, traffic - SEC_TIMELINE_TRAFFIC_MAX)
    over = len(rows) - drop_traffic - SEC_TIMELINE_MAX
    if over > 0:
        drop_traffic = min(traffic, drop_traffic + over)
    if drop_traffic:
        kept = []
        for row in rows:
            if drop_traffic and row.get("kind") == KIND_TRAFFIC_NOTE:
                drop_traffic -= 1
                continue
            kept.append(row)
        rows = kept
    return rows[-SEC_TIMELINE_MAX:] if len(rows) > SEC_TIMELINE_MAX else rows


class SecurityCenter:
    """Fleet-wide Security Center: detectors, trust book, incidents, store."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Empty center; ``async_load`` reads the store."""
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(
            hass,
            SEC_STORE_VERSION,
            SEC_STORE_KEY,
            minor_version=SEC_STORE_MINOR_VERSION,
            private=True,
        )
        self._lock = asyncio.Lock()
        self.loaded = False
        self.load_failed = False
        self.dirty = False
        self._save_pending = False
        self._closed = False
        self.settings: dict[str, Any] = default_settings()
        self.trust = TrustBook()
        self.baseline = BaselineBook()
        # interface -> zone for fw_inter_vlan; memory only, kept across
        # detector rebuilds (1.46.2)
        self.zones = ZoneBook()
        self.detectors: DetectorSet = default_detectors(
            baseline=self.baseline, zone_book=self.zones
        )
        self.log_source = NullLogSource()
        self.deduper = Deduper()
        # part 2: syslog receiver (None unless on and log_path "syslog")
        self.liveness = Liveness()
        self.syslog: SyslogReceiver | None = None
        self._syslog_bind: tuple[Any, Any] | None = None  # (address, port)
        self._syslog_tried: float | None = None  # monotonic
        # routers entered by name: host -> address (_async_resolve_hosts)
        self.resolve_host: Callable[[str], Awaitable[str | None]] = async_resolve_host
        self._host_addresses: dict[str, str] = {}
        self._hosts_tried: float | None = None  # monotonic
        # one start/stop of the receiver at a time (1.57.2: startup race)
        self._syslog_lock = asyncio.Lock()
        self._key_tried: float | None = None  # monotonic, module key retry
        self._key_warned = False  # one WARNING per "not ready" state
        self._core_tried: float | None = None  # monotonic, core binding retry
        self._core_warned = False  # one WARNING per "not bound" state
        # Key return (1.46.2): a gap = active without the key; the poll time
        # of the first housekeeping with the key again starts the quiet day
        # of the auto-resolve. Memory only.
        self._key_gap = False
        self._key_since: float | None = None
        # mac -> suspicious notice dropped while not ready (memory only)
        self._missed: dict[str, TrustNotice] = {}
        self._fw_events = _HourCount()
        self._auth_failures = _HourCount()
        # Built-in collector: identical lines in one second, the last batch
        # taken per router, and when the current log path was chosen (lines
        # older than that may have come over the other path already).
        self._poll_assigner = KeyAssigner()
        self._poll_batch: dict[str, Any] = {}
        self._log_path_since: float | None = None
        self._tz_offsets: dict[str, float] = {}  # router id -> seconds
        # router id -> (time of the last list, MAC -> seen without a break)
        self._present: dict[str, tuple[float, dict[str, float]]] = {}
        self._same_mac: dict[str, float] = {}  # MAC -> last indicator
        # router id -> keyed ids of the port openings already seen (stored)
        self.openings: dict[str, list[str]] = {}
        self.fleet_view: dict[str, Any] | None = None
        self.incidents: dict[str, dict[str, Any]] = {}
        self._by_scope: dict[str, str] = {}
        self.timeline: list[dict[str, Any]] = []
        self.drifts: dict[tuple[str, str], DriftNote] = {}
        self.counters: dict[str, int] = dict.fromkeys(_COUNTERS, 0)
        self.last_now: float | None = None
        self._noted: dict[str, float] = {}  # note kind -> time, memory only
        self._emit_times: deque[float] = deque()  # monotonic, memory only
        # Traffic indicators (W2): accept times (monotonic) and the evidence
        # references already taken; memory only.
        self._traffic_times: deque[float] = deque()
        self._traffic_refs: dict[str, None] = {}
        self.last_save_bytes: int | None = None
        # memory only
        self._entries: dict[str, Any] = {}  # entry id -> coordinator
        self._rid_cache: dict[str, str] = {}
        self._seen: dict[str, dict[str, float]] = {}  # router id -> source -> time
        self._results: dict[tuple[str, str], DetectorResult] = {}
        self._statuses: dict[str, dict[str, SourceStatus]] = {}
        self._ni_refs: list[IncidentRef] = []
        self._ni_open: dict[str, tuple[str, str | None]] = {}  # id -> (type, sev)
        self._binding = _Binding()
        self._engine: Any = None
        self._engine_unsub: Callable[[], None] | None = None
        # Key of every id and pseudonym; without it no hint is recorded
        # (review 3, #6: no random key per run any more).
        self._module_key: bytes | None = None
        self._drift_task: asyncio.Task[Any] | None = None
        self._drift_again = False
        self._drift_tried: float | None = None
        self._core_now: float | None = None
        self.active = False
        # Test seams: entry id -> contract router id; drift note -> areas;
        # management address -> router id (allowlist); receiver factory.
        self.router_id_of: Callable[[str], str | None] = self._registry_router_id
        self.drift_areas_of: Callable[[DriftNote], Any] = self._async_drift_areas
        self.senders_of: Callable[[], Mapping[str, str]] = self._registry_senders
        self.syslog_factory: Callable[..., SyslogReceiver] = SyslogReceiver

    # -- properties ---------------------------------------------------------------

    @property
    def enabled(self) -> bool:
        """The ``enabled`` setting."""
        return self.settings.get("enabled") is True

    @property
    def entry_count(self) -> int:
        """Number of entries using the center."""
        return len(self._entries)

    @property
    def module_key_available(self) -> bool:
        """True once the core handed out the module key."""
        return self._module_key is not None

    @property
    def ready(self) -> bool:
        """Active with the module key: hints are recorded (review 3, #6)."""
        return self.active and self._module_key is not None

    @property
    def not_ready_reason(self) -> str | None:
        """Why an active center records nothing yet (None if ready or off)."""
        if self.active and self._module_key is None:
            return REASON_MODULE_KEY_MISSING
        return None

    def _now(self) -> float:
        """Time of actions and views: never behind the wall clock.

        ``last_now`` is the time of the newest poll (NI's clock) or, after a
        restart, of the last save; actions and views before the first poll
        must not get that old time (review 2, N2). A poll clock ahead of the
        wall clock is kept. Detectors use the poll's own time, not this, so
        the clock-shift handling (``on_clock_shift``) is unchanged.
        """
        wall = time.time()
        return wall if self.last_now is None else max(wall, self.last_now)

    # -- entries ------------------------------------------------------------------------

    @callback
    def add_entry(self, entry_id: str, coordinator: Any) -> None:
        """Remember the entry's coordinator (uptime is read from its data)."""
        self._entries[entry_id] = coordinator

    @callback
    def remove_entry(self, entry_id: str) -> None:
        """Forget the entry (its router data stays until router.forgotten).

        The router leaves the source statuses, the score and the coverage at
        once (review 2, H1); its hints, timeline and baselines stay.
        """
        rid = self._rid_cache.get(entry_id) if entry_id in self._entries else None
        if rid is None and entry_id in self._entries:
            try:
                rid = self._rid(entry_id)
            except Exception:  # noqa: BLE001 - unknown router: nothing to drop
                rid = None
        self._entries.pop(entry_id, None)
        self._rid_cache.pop(entry_id, None)
        if rid is not None and rid not in self._rid_cache.values():
            self._drop_router_memory(rid)

    def _drop_router_memory(self, rid: str) -> None:
        """Statuses and results of a router without a loaded entry (memory)."""
        self._seen.pop(rid, None)
        self._statuses.pop(rid, None)
        self._poll_batch.pop(rid, None)
        self._tz_offsets.pop(rid, None)
        self._present.pop(rid, None)
        for key in [k for k in self._results if k[1] == rid]:
            del self._results[key]

    def _registry_router_id(self, entry_id: str) -> str | None:
        api = self._binding.api
        if api is None:
            return None
        try:
            return valid_router_id(api.registry.get_by_entry(entry_id).router_id)
        except Exception:  # noqa: BLE001 - unknown entry: no router id yet
            return None

    def _registry_senders(self) -> dict[str, str]:
        """Allowlist of the syslog receiver: management address -> router id.

        Only routers of loaded entries. A host name counts with the address
        found by ``_async_resolve_hosts``; without the core the list is empty.
        """
        api = self._binding.api
        if api is None:
            return {}
        out: dict[str, str] = {}
        ambiguous: set[str] = set()
        for record in api.registry.list():
            if record.entry_id not in self._entries:
                continue
            rid = valid_router_id(record.router_id)
            host = getattr(record.connection, "host", None)
            address = sender_address(host) or self._host_addresses.get(host)
            if rid is None or address is None:
                continue
            if out.get(address, rid) != rid:
                ambiguous.add(address)  # two routers, one address: neither
            out[address] = rid
        for address in ambiguous:
            del out[address]
        return out

    def _rid(self, entry_id: str) -> str | None:
        rid = self._rid_cache.get(entry_id)
        if rid is None:
            rid = valid_router_id(self.router_id_of(entry_id))
            if rid is not None:
                self._rid_cache[entry_id] = rid
        return rid

    # -- errors -----------------------------------------------------------------------

    def _fail(self, stage: str, err: BaseException) -> None:
        """Log an error of the center without identities; never raise."""
        self.counters["errors"] += 1
        _LOGGER.warning(
            "Security Center: %s failed (%s); the routers keep working",
            stage,
            type(err).__name__,
        )
        _LOGGER.debug("Security Center %s error", stage, exc_info=err)

    # -- store ----------------------------------------------------------------------------

    async def async_load(self) -> None:
        """Read the store once; a damaged store is kept as ``.bak``."""
        async with self._lock:
            if self.loaded:
                return
            pending = self.hass.data.get(_FLUSH_KEY)
            if isinstance(pending, asyncio.Future) and not pending.done():
                await pending
            try:
                stored = await self._store.async_load()
            except Exception as err:  # noqa: BLE001 - start empty, keep a copy
                self._fail("store load", err)
                stored = None
                self.load_failed = True
            if stored is not None and not isinstance(stored, dict):
                _LOGGER.warning("Security Center store has an unknown format")
                stored = None
                self.load_failed = True
            if stored:
                self._restore(stored)
            if self.load_failed:
                await self._async_backup()
            self.loaded = True

    def _restore(self, stored: Mapping[str, Any]) -> None:
        """Every section on its own: a broken one starts empty."""
        sections: tuple[tuple[str, Callable[[Any], None]], ...] = (
            ("settings", self._restore_settings),
            ("trust", self._restore_trust),
            ("baseline", self._restore_baseline),
            ("incidents", self._restore_incidents),
            ("timeline", self._restore_timeline),
            ("drifts", self._restore_drifts),
            ("log_marks", self._restore_marks),
            ("openings", self._restore_openings),
            ("counters", self._restore_counters),
        )
        for name, restore in sections:
            try:
                restore(stored.get(name))
            except Exception as err:  # noqa: BLE001 - tolerant per section
                self.counters["load_errors"] += 1
                _LOGGER.warning(
                    "Security Center store section %s unreadable (%s); empty",
                    name,
                    type(err).__name__,
                )
        saved = _num(stored.get("saved_at"))
        if saved is not None:
            self.last_now = saved

    def _restore_settings(self, raw: Any) -> None:
        self.settings = settings_from_store(raw)
        self._rebuild_detectors()

    def _restore_trust(self, raw: Any) -> None:
        if raw is not None:
            self.trust = TrustBook.from_dict(raw)

    def _restore_baseline(self, raw: Any) -> None:
        if raw is not None:
            self.baseline = BaselineBook.from_dict(raw)
            self._rebuild_detectors()

    def _restore_incidents(self, raw: Any) -> None:
        for item in raw if isinstance(raw, list) else ():
            inc = _incident_from_store(item)
            if inc is None or inc["id"] in self.incidents:
                continue
            self.incidents[inc["id"]] = inc
            self._by_scope[inc["scope"]] = inc["id"]
        self._enforce_cap()

    def _restore_timeline(self, raw: Any) -> None:
        rows = [
            dict(row)
            for row in (raw if isinstance(raw, list) else ())
            if isinstance(row, Mapping) and _num(row.get("ts")) is not None
        ]
        self.timeline = _trim_timeline(rows)

    def _restore_drifts(self, raw: Any) -> None:
        for item in raw if isinstance(raw, list) else ():
            note = DriftNote.from_dict(item)
            if note is not None:
                self.drifts[(note.router_id, note.drift_id)] = note

    def _restore_marks(self, raw: Any) -> None:
        self.deduper = Deduper.from_dict(raw)

    def _restore_openings(self, raw: Any) -> None:
        for rid, ids in raw.items() if isinstance(raw, Mapping) else ():
            if valid_router_id(rid) is not None and isinstance(ids, list):
                known = [i for i in ids if isinstance(i, str) and len(i) <= 64]
                self.openings[rid] = known[-SEC_OPENINGS_KNOWN_MAX:]

    def _restore_counters(self, raw: Any) -> None:
        if not isinstance(raw, Mapping):
            return
        for key in _COUNTERS:
            value = raw.get(key)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                self.counters[key] = value

    async def _async_backup(self) -> None:
        path = getattr(self._store, "path", None)
        try:
            copied = await self.hass.async_add_executor_job(_backup_file, path)
        except Exception as err:  # noqa: BLE001 - the next save replaces it
            self._fail("store backup", err)
            return
        if copied:
            _LOGGER.warning("Security Center kept a copy of its unreadable store")

    @callback
    def schedule_save(self) -> None:
        """Mark a change; write at most ``SEC_SAVE_DELAY_SECONDS`` from now."""
        if not self.enabled and not self._save_pending:
            # Off: nothing is written (plan D-OFF); settings changes call
            # _schedule_save_now themselves.
            return
        self._schedule_save_now()

    def _schedule_save_now(self) -> None:
        self.dirty = True
        if self._save_pending or self._closed:
            return
        self._save_pending = True
        self._store.async_delay_save(self._data_to_save, SEC_SAVE_DELAY_SECONDS)

    async def async_flush(self) -> None:
        """Write the store now."""
        # At the end of a module nobody can act on a refused write.
        await async_save_quietly(
            self._store, self._data_to_save(), "The Security Center"
        )

    @callback
    def _data_to_save(self) -> dict[str, Any]:
        """Store payload, trimmed to ``SEC_STORE_MAX_BYTES``."""
        self._save_pending = False
        self.dirty = False
        payload = self._payload()
        size = _store_size(payload)
        if size > SEC_STORE_MAX_BYTES:
            payload, size = self._trimmed_payload(payload, size)
            self.counters["store_trimmed"] += 1
            _LOGGER.warning(
                "Security Center store trimmed to %d bytes (limit %d)",
                size,
                SEC_STORE_MAX_BYTES,
            )
        self.last_save_bytes = size
        return payload

    def _payload(self) -> dict[str, Any]:
        now = self._now()
        return {
            "settings": dict(self.settings),
            "trust": self.trust.to_dict(),
            "baseline": self.baseline.to_dict(),
            "incidents": list(self.incidents.values()),
            "timeline": list(self.timeline),
            "drifts": [n.to_dict() for n in self.drifts.values() if now - n.ts <= _DAY],
            "log_marks": self.deduper.to_dict(),
            "openings": {rid: list(ids) for rid, ids in self.openings.items()},
            "counters": dict(self.counters),
            "saved_at": self.last_now,
        }

    def _trimmed_payload(
        self, payload: dict[str, Any], size: int
    ) -> tuple[dict[str, Any], int]:
        """Order: timeline, resolved incidents, baselines, oldest devices."""
        limit = SEC_STORE_MAX_BYTES
        timeline = payload["timeline"]
        while size > limit and timeline:
            timeline = timeline[len(timeline) // 2 + 1 :] if len(timeline) > 1 else []
            payload["timeline"] = timeline
            size = _store_size(payload)
        if size > limit:
            payload["incidents"] = [
                i for i in payload["incidents"] if i.get("status") != STATUS_RESOLVED
            ]
            size = _store_size(payload)
        if size > limit:
            payload["baseline"] = BaselineBook().to_dict()
            size = _store_size(payload)
        records = list(payload["trust"].get("records", []))
        fixed = [r for r in records if r.get("confirmed_at") is not None]
        rest = [r for r in records if r.get("confirmed_at") is None]
        while size > limit and rest:
            rest = rest[len(rest) // 4 + 1 :]
            payload["trust"] = {**payload["trust"], "records": [*fixed, *rest]}
            size = _store_size(payload)
        return payload, size

    # -- activation -------------------------------------------------------------------------

    async def async_activate(self) -> None:
        """Bind the core and the engine (enabled only); errors stay here."""
        if self._closed or not self.enabled:
            return
        self.active = True
        try:
            await self._async_bind_core()
        except Exception as err:  # noqa: BLE001 - runs without the core
            self._core_failed(err)
        try:
            self._attach_engine()
        except Exception as err:  # noqa: BLE001 - runs without the engine
            self._fail("engine binding", err)
        await self.async_sync_log_source()

    # -- syslog receiver (part 2) -------------------------------------------------------

    def _wants_syslog(self) -> bool:
        return (
            self.active
            and not self._closed
            and self.enabled
            and self.settings.get("log_path") == LogPath.SYSLOG.value
        )

    async def async_sync_log_source(self, *, retry: bool = False) -> None:
        """Start, keep, restart or stop the receiver to match the settings.

        Binds only while the center is on and ``log_path`` is ``syslog``;
        otherwise no socket exists. Never raises: a bind error leaves a
        receiver that is not listening and says why. ``retry`` (the timed
        retry only) also rebinds a receiver whose bind failed.
        """
        try:
            await self._async_sync_log_source(retry=retry)
        except Exception as err:  # noqa: BLE001 - never fails a setup
            self._fail("syslog receiver", err)

    async def _async_sync_log_source(self, *, retry: bool = False) -> None:
        # One caller at a time (1.57.2): every router entry activates the
        # shared center at startup; a second caller must wait until the first
        # bind is done and then find the listening receiver. Never nested.
        async with self._syslog_lock:
            await self._async_sync_log_source_locked(retry)

    async def _async_sync_log_source_locked(self, retry: bool) -> None:
        want = self._wants_syslog()
        port = self.settings.get("syslog_port", SEC_DEFAULT_SYSLOG_PORT)
        host = self.settings.get("syslog_host", SEC_SYSLOG_BIND_HOST)
        bind = (host, port)
        receiver = self.syslog
        if receiver is not None and self._syslog_stale(receiver, want, bind, retry):
            self._stop_syslog()
            receiver = None
        if not want:
            return
        await self._async_resolve_hosts()
        if receiver is not None:
            self._refresh_senders()
            return
        await async_release_log_port(self.hass)
        receiver = self.syslog_factory(
            port=port,
            host=host,
            tz_offset_of=self._tz_offsets.get,
            on_backlog=self._on_log_backlog,
        )
        self.syslog = receiver
        self._syslog_bind = bind
        self._syslog_tried = time.monotonic()
        self.counters["syslog_starts"] += 1
        self._refresh_senders()
        await receiver.async_start()
        if self.syslog is not receiver:  # stopped while binding
            receiver.close()

    def _syslog_stale(
        self, receiver: SyslogReceiver, want: bool, bind: tuple[Any, Any], retry: bool
    ) -> bool:
        """Does the running receiver have to be closed (and maybe remade)?

        A changed address or port or a path/switch change always does. A receiver that
        lost its socket after it worked does too. One whose bind FAILED is
        left to the timed retry, so a foreign port holder is one warning
        per retry, not one per router entry.
        """
        if not want or self._syslog_bind != bind:
            return True
        if receiver.listening:
            return False
        return retry or not receiver.bind_failed

    def _stop_syslog(self) -> None:
        """Take what is buffered, then close the socket (no socket stays)."""
        receiver = self.syslog
        self.syslog = None
        self._syslog_bind = None
        if receiver is None:
            return
        try:
            self._drain_from(receiver)
        except Exception as err:  # noqa: BLE001 - closing goes on
            self._fail("log drain", err)
        receiver.close()

    def _host_names(self) -> set[str]:
        """Management hosts of loaded routers that are no address."""
        api = self._binding.api
        if api is None:
            return set()
        hosts = {
            getattr(record.connection, "host", None)
            for record in api.registry.list()
            if record.entry_id in self._entries
        }
        return {h for h in hosts if isinstance(h, str) and sender_address(h) is None}

    async def _async_resolve_hosts(self) -> None:
        """Look up the routers entered by name; a failed lookup keeps the old
        address, so a short DNS outage does not mute a router."""
        self._hosts_tried = time.monotonic()
        names = self._host_names()
        found = dict(
            zip(
                names,
                await asyncio.gather(*(self.resolve_host(h) for h in names)),
                strict=True,
            )
        )
        self._host_addresses = {
            host: address
            for host in names
            if (address := found[host] or self._host_addresses.get(host))
        }

    def _refresh_senders(self) -> None:
        self._refresh_mgmt_addrs()
        receiver = self.syslog
        if receiver is not None:
            receiver.set_senders(self.senders_of())

    def _on_log_backlog(self) -> None:
        """The receiver's buffer fills up: drain before the next poll."""
        if self.active and not self._closed:
            self._stage("log drain", self._drain_logs)

    def _drain_logs(self) -> None:
        receiver = self.syslog
        if receiver is not None:
            self._drain_from(receiver)

    def _drain_from(self, receiver: SyslogReceiver) -> None:
        """Receiver -> Deduper -> Liveness, detectors and the hour counts."""
        records = receiver.drain(SEC_SYSLOG_BUFFER_MAX)
        now = receiver.now()
        # Logins count from the router's own log only (see _feed_poll_log).
        fresh = [
            r
            for r in self.deduper.filter(records, now)  # also releases held runs
            if not (r.kind or "").startswith(AUTH_KINDS)
        ]
        if fresh:
            self._take_records(fresh, now)

    def _take_records(self, fresh: list[SecLogRecord], now: float) -> None:
        """New firewall/DNS records of either path."""
        self.liveness.observe(fresh)
        self.detectors.feed_records(fresh)
        self.counters["log_records"] += len(fresh)
        blocked = sum(
            1
            for r in fresh
            if r.kind in KIND_SOURCES
            and KIND_SOURCES[r.kind] == DataSource.FIREWALL_LOG.value
            and r.fields.get("ts_future") is not True
        )
        self._fw_events.add(now, now, blocked)

    def _feed_poll_log(self, rid: str, facts: Any, now: float) -> None:
        """Lines of this poll's log read (built-in collector, logins)."""
        data = getattr(self._entries.get(facts.router), "data", None)
        batch = getattr(data, "new_log_batch", None)
        lines = getattr(data, "new_log_lines", None)
        fetched = _num(getattr(batch, "fetched_at", None))
        if fetched is None or not isinstance(lines, tuple):
            return  # no log read in this poll
        if self._poll_batch.get(rid) == fetched:
            return  # the coordinator answered with the same data again
        self._poll_batch[rid] = fetched
        missed = getattr(batch, "missed", 0)
        if isinstance(missed, int) and missed > 0:
            self.counters["poll_log_gaps"] += 1
            self.detectors.note_log_gap(rid, now, missed)
        collecting = self.settings.get("log_path") == LogPath.COLLECTOR.value
        records = poll_records(
            lines,
            router=rid,
            recv=now,
            assigner=self._poll_assigner,
            kinds=AUTH_KINDS + LOG_KINDS if collecting else AUTH_KINDS,
        )
        if not records:
            return
        self.counters["poll_log_records"] += len(records)
        logins = [r for r in records if (r.kind or "").startswith(AUTH_KINDS)]
        since = self._log_path_since
        others = [
            r
            for r in records
            if not (r.kind or "").startswith(AUTH_KINDS)
            and (since is None or r.ts >= since)
        ]
        if logins:
            self.detectors.feed_records(logins)
        if others:
            self._take_records(others, now)

    def _maybe_retry_syslog(self) -> None:
        """A receiver that could not bind is tried again now and then."""
        receiver = self.syslog
        if receiver is None or not self._wants_syslog():
            return
        if receiver.listening:
            due = self._hosts_tried
            if (
                due is not None
                and time.monotonic() - due >= SEC_SYSLOG_RESOLVE_EVERY_S
                and self._host_names()
            ):
                self._hosts_tried = time.monotonic()
                self.hass.async_create_task(
                    self.async_sync_log_source(),
                    name="openwrt_router security log senders",
                )
            return
        tried = self._syslog_tried
        if tried is not None and time.monotonic() - tried < SEC_SYSLOG_RETRY_SECONDS:
            return
        self._syslog_tried = time.monotonic()
        self.hass.async_create_task(
            self.async_sync_log_source(retry=True),
            name="openwrt_router security syslog",
        )

    async def _async_bind_core(self) -> None:
        from .config_api import async_get_configuration_api
        from .enterprise_core import async_get_core

        core = async_get_core(self.hass)
        if core is None or getattr(core, "closed", False):
            self._unbind_core()
            return
        self._core_tried = time.monotonic()
        binding = self._binding
        if binding.core is core and binding.api is not None and binding.events_ok:
            await self._async_fetch_module_key()
            self._stage("forgotten routers", self._forget_unknown_routers)
            return
        self._unbind_core()
        api = await async_get_configuration_api(self.hass, 1)
        binding = _Binding(core=core, api=api)
        self._binding = binding
        self._rid_cache.clear()
        try:
            binding.registration = api.register_event_prefix(
                EVENT_PREFIX, module=MODULE_SOURCE
            )
            binding.removers.append(binding.registration)
            binding.removers.append(
                api.register_audit_mandatory_types(
                    sorted(AUDIT_MANDATORY_TYPES), module=MODULE_SOURCE
                )
            )
            binding.events_ok = True
        except (TypeError, ValueError) as err:
            # Not bound: the poll tries again (1.46.2), one WARNING per state.
            self.counters["errors"] += 1
            _LOGGER.debug("Security Center event registration", exc_info=err)
            self._core_missing(f"event registration {type(err).__name__}")
        binding.removers.append(api.subscribe(self._on_core_event))
        if binding.events_ok:
            self._core_warned = False  # a later loss warns again
        await self._async_fetch_module_key()
        self._stage("forgotten routers", self._forget_unknown_routers)

    def _core_failed(self, err: BaseException) -> None:
        """A failed core binding: counted, one WARNING per state, never raised."""
        self.counters["errors"] += 1
        _LOGGER.debug("Security Center core binding error", exc_info=err)
        self._core_missing(type(err).__name__)

    def _core_missing(self, reason: str) -> None:
        """One WARNING per "not bound" state; the reason names no identity."""
        if self._core_warned:
            return
        self._core_warned = True
        _LOGGER.warning(
            "Security Center not bound to the core (%s); nothing is recorded, "
            "retrying every %d s",
            reason[:64],
            SEC_CORE_RETRY_SECONDS,
        )

    def _maybe_retry_core(self) -> None:
        """Bind the core again from the poll at a fixed interval (1.46.2).

        Only while the center is active, a core runs and the binding is
        missing or incomplete (no API, event registration failed). No router
        is contacted; the attempt runs as its own task, so an error never
        reaches the poll.
        """
        from .enterprise_core import async_get_core

        binding = self._binding
        if not self.active or self._closed:
            return
        if binding.api is not None and binding.events_ok:
            return
        core = async_get_core(self.hass)
        if core is None or getattr(core, "closed", False):
            return
        tried = self._core_tried
        clock = time.monotonic()
        if tried is not None and 0 <= clock - tried < SEC_CORE_RETRY_SECONDS:
            return
        self._core_tried = clock
        self.hass.async_create_task(
            self._async_retry_core(), name="openwrt_router security core"
        )

    async def _async_retry_core(self) -> None:
        try:
            await self._async_bind_core()
        except Exception as err:  # noqa: BLE001 - never disturbs the poll
            self._core_failed(err)

    def _stored_router_ids(self) -> set[str]:
        """Router ids the center keeps state of (store sections)."""
        rids = {i.get("router_id") for i in self.incidents.values()}
        rids |= {t.get("router_id") for t in self.timeline}
        rids |= {rid for rid, _drift in self.drifts}
        rids |= set(self.deduper.to_dict().get("hwm", {}))
        return {r for r in rids if isinstance(r, str) and valid_router_id(r)}

    def _forget_unknown_routers(self) -> None:
        """Catch up on ``router.forgotten`` the core sent before we listened.

        The core forgets aged orphans while it loads (``prune_orphans``),
        before any center subscribes, and the bus keeps nothing (review 2,
        M1). On every bind of an active center the stored router ids are
        compared with the registry (read only, orphaned records included);
        what the registry no longer knows is forgotten here. Unknown is not
        forgotten: without a loaded registry (not loaded, load failed, empty)
        nothing is dropped.
        """
        if not self.active or self._closed:
            return
        binding = self._binding
        core, api = binding.core, binding.api
        if core is None or api is None or getattr(core, "loaded", False) is not True:
            return
        registry = getattr(core, "registry", None)
        if (
            getattr(registry, "loaded", False) is not True
            or getattr(registry, "load_failed", True) is not False
        ):
            return
        known = {
            r.router_id for r in api.registry.list(include_orphaned=True) if r.router_id
        }
        if not known:
            return
        for rid in sorted(self._stored_router_ids() - known):
            self._forget_router(rid)

    async def _async_fetch_module_key(self) -> None:
        binding = self._binding
        if self._module_key is not None or not binding.events_ok:
            return
        if not self.active:
            # Off (e.g. an admin changes a setting): never create the
            # installation key for it (review 2, N6).
            return
        self._key_tried = time.monotonic()
        try:
            state = binding.api.installation_key_state
            if state not in (
                InstallationKeyState.OK,
                InstallationKeyState.UNINITIALISED,
            ):
                self._key_missing(f"key state {getattr(state, 'value', state)}")
                return
            key = await binding.api.async_get_module_key(
                MODULE_SOURCE,
                purpose=IDENTITY_KEY_PURPOSE,
                registration=binding.registration,
            )
            self._module_key = check_module_key(key)
        except Exception as err:  # noqa: BLE001 - pseudonyms then become MASK
            _LOGGER.debug("Security Center: no module key (%s)", type(err).__name__)
            self._key_missing(type(err).__name__)
            return
        self._key_warned = False  # a later loss of the key warns again

    def _key_missing(self, reason: str) -> None:
        """One WARNING per "not ready" state; the reason names no identity."""
        self._key_gap = True
        if self._key_warned:
            return
        self._key_warned = True
        _LOGGER.warning(
            "Security Center not ready: no module key from the core (%s); "
            "nothing is recorded, retrying every %d s",
            reason[:64],
            SEC_MODULE_KEY_RETRY_SECONDS,
        )

    def _maybe_retry_module_key(self) -> None:
        """Ask the core again for the module key at a fixed interval (review 4, #4).

        Only while the center is active, bound to the core and without a
        key; no router is contacted. The attempt runs as its own task, so
        an error never reaches the poll.
        """
        binding = self._binding
        if (
            self._module_key is not None
            or not self.active
            or self._closed
            or binding.api is None
            or not binding.events_ok
        ):
            return
        tried = self._key_tried
        clock = time.monotonic()
        if tried is not None and 0 <= clock - tried < SEC_MODULE_KEY_RETRY_SECONDS:
            return
        self._key_tried = clock
        self.hass.async_create_task(
            self._async_retry_module_key(), name="openwrt_router security key"
        )

    async def _async_retry_module_key(self) -> None:
        try:
            await self._async_fetch_module_key()
        except Exception as err:  # noqa: BLE001 - never disturbs the poll
            _LOGGER.debug("Security Center: key retry (%s)", type(err).__name__)
            self._key_missing(type(err).__name__)

    def _unbind_core(self) -> None:
        binding = self._binding
        self._binding = _Binding()
        if self._module_key is not None:
            self._key_gap = True  # the key is lost: its return waits a day
        self._module_key = None
        for remove in reversed(binding.removers):
            try:
                remove()
            except Exception:
                _LOGGER.debug("Security Center: remover raised", exc_info=True)

    def _attach_engine(self) -> None:
        from .net_engine import async_get_engine

        engine = async_get_engine(self.hass)
        if engine is self._engine:
            return
        self._detach_engine()
        if engine is not None:
            self._engine = engine
            self._engine_unsub = engine.add_poll_observer(self)

    def _detach_engine(self) -> None:
        if self._engine_unsub is not None:
            self._engine_unsub()
        self._engine_unsub = None
        self._engine = None

    @callback
    def deactivate(self) -> None:
        """Stop observing and listening (data stays); no socket stays bound."""
        self.active = False
        try:
            self._stop_syslog()
        except Exception as err:  # noqa: BLE001 - deactivation goes on
            self._fail("syslog stop", err)
        self._detach_engine()
        self._unbind_core()
        if self._drift_task is not None and not self._drift_task.done():
            self._drift_task.cancel()
        self._drift_task = None
        if self.fleet_view is not None:
            self.fleet_view = None
            self._signal()

    @callback
    def close(self) -> None:
        """Stop for good; no writes are scheduled after this."""
        self.deactivate()
        self._closed = True

    # -- core events ------------------------------------------------------------------------

    @property
    def accepts_traffic_indicators(self) -> bool:
        """True while Traffic Analytics indicators reach the center (W2)."""
        return self.active and not self._closed and self._binding.api is not None

    @callback
    def _on_core_event(self, event: CoreEvent) -> None:
        """Core listener (sync, short); never raises."""
        if not self.active or self._closed:
            return
        try:
            if event.source == MODULE_SOURCE:
                return
            if str(event.type) == TRAFFIC_EVENT_TYPE:
                self._note_traffic_indicator(event)
                return
            ts = _ts(event.ts)
            if ts is not None:
                self._core_now = max(self._core_now or ts, ts)
            forgotten = forgotten_router_id(event)
            if forgotten is not None:
                self._forget_router(forgotten)
                return
            kind = str(event.type)
            if kind in (
                CoreEventType.DRIFT_DETECTED.value,
                CoreEventType.CHANGE_CRITICAL.value,
            ):
                self._note_drift(event, kind, ts)
            elif kind == CoreEventType.BACKUP_CREATED.value:
                rid = valid_router_id(event.router_id)
                if rid is not None and any(
                    n.router_id == rid and n.state == "pending"
                    for n in self.drifts.values()
                ):
                    self._schedule_drift_resolution()
        except Exception as err:  # noqa: BLE001 - the core isolates us too
            self._fail("core event", err)

    def _note_traffic_indicator(self, event: CoreEvent) -> None:
        """One Traffic indicator: a timeline note with its evidence_ref (W2).

        Never an incident of its own; at most one trust indicator of a known
        device (see the module docstring). Refused, over the hourly limit or seen before, it is only
        counted.
        """
        hint = traffic_indicator_hint(event)
        if hint is None:
            self.counters["traffic_indicators_invalid"] += 1
            return
        ref = hint["evidence_ref"]
        if ref in self._traffic_refs:
            self.counters["traffic_indicators_duplicate"] += 1
            return
        clock = time.monotonic()
        times = self._traffic_times
        while times and clock - times[0] >= 3600.0:
            times.popleft()
        if len(times) >= SEC_TRAFFIC_PER_HOUR:
            self.counters["traffic_indicators_limited"] += 1
            return
        times.append(clock)
        self._traffic_refs[ref] = None
        while len(self._traffic_refs) > SEC_TRAFFIC_REFS_MAX:
            del self._traffic_refs[next(iter(self._traffic_refs))]
        self.counters["traffic_indicators"] += 1
        mac = self._traffic_device(event)
        if mac is not None and hint["indicator"] in TRAFFIC_DEVICE_INDICATORS:
            self.counters["traffic_indicators_device"] += 1
            self._device_indicator(mac, Indicator.TRAFFIC_ANOMALY, hint["ts"])
        self._timeline(
            hint["ts"],
            KIND_TRAFFIC_NOTE,
            category="system",
            severity=Severity.INFO,
            router_id=hint["router_id"],
            client=mac,
            text=TEXT_TRAFFIC_INDICATOR,
            type_=hint["indicator"],
            evidence_ref=ref,
        )
        self.schedule_save()

    def _traffic_device(self, event: CoreEvent) -> str | None:
        """The known device behind Traffic's pseudonym (in process only)."""
        ref = getattr(event, "client_ref", None)
        if not isinstance(ref, str) or not ref or self._module_key is None:
            return None
        from .traffic_engine import async_get_traffic_engine

        engine = async_get_traffic_engine(self.hass)
        if engine is None:
            return None
        for row in self.trust.to_dict()["records"]:
            if engine.client_ref(row["mac"]) == ref:
                return row["mac"]
        return None

    def _device_indicator(self, mac: str, kind: Indicator, now: float) -> None:
        """One trust indicator that comes from no detector."""
        if self._module_key is None:
            return
        notices = self.trust.add_indicator(mac, kind, now)
        for event in self._apply_notices(notices, None, now):
            self._record(event, now)

    def _note_drift(self, event: CoreEvent, kind: str, ts: float | None) -> None:
        rid = valid_router_id(event.router_id)
        data = event.data if isinstance(event.data, Mapping) else {}
        drift_id = data.get("drift_id") or event.dedup_key
        if rid is None or ts is None or not isinstance(drift_id, str) or not drift_id:
            return
        critical = kind == CoreEventType.CHANGE_CRITICAL.value or (
            isinstance(data.get("critical_count"), int) and data["critical_count"] > 0
        )
        key = (rid, drift_id[:128])
        note = self.drifts.get(key)
        if note is None:
            baseline = data.get("baseline_version_id")
            note = DriftNote(
                router_id=rid,
                drift_id=drift_id[:128],
                ts=ts,
                baseline=baseline if isinstance(baseline, str) else None,
                critical=critical,
            )
            self.drifts[key] = note
            self.counters["drifts_seen"] += 1
            self._timeline(
                ts,
                "drift",
                category="config",
                severity=Severity.WARNING if critical else Severity.INFO,
                router_id=rid,
                text=TEXT_DRIFT_SEEN,
                drift_id=note.drift_id,
            )
            self.schedule_save()
        elif critical and not note.critical:
            note.critical = True
        self._schedule_drift_resolution()

    def _schedule_drift_resolution(self) -> None:
        if self._drift_task is not None and not self._drift_task.done():
            self._drift_again = True
            return
        self._drift_again = False
        self._drift_task = self.hass.async_create_task(
            self._async_resolve_drifts(), name="openwrt_router security drift areas"
        )

    async def _async_resolve_drifts(self) -> None:
        """Look up the areas of pending drifts, feed them, evaluate."""
        await asyncio.sleep(0)  # never inside the core's emit
        try:
            while True:
                self._drift_again = False
                fed = await self._async_resolve_pending()
                if fed:
                    self._evaluate_drift(fed)
                if not self._drift_again or not self.active:
                    break
        except asyncio.CancelledError:
            raise
        except Exception as err:  # noqa: BLE001 - never fails anything
            self._fail("drift areas", err)

    async def _async_resolve_pending(self) -> list[DriftNote]:
        now = self._core_now if self._core_now is not None else self._now()
        self._drift_tried = now
        fed: list[DriftNote] = []
        for note in list(self.drifts.values()):
            if note.fed or note.state != "pending":
                continue
            areas = None
            if note.baseline is not None:
                try:
                    areas = await self.drift_areas_of(note)
                except Exception as err:  # noqa: BLE001 - areas stay unknown
                    _LOGGER.debug(
                        "Security Center: drift areas not readable (%s)",
                        type(err).__name__,
                    )
                    areas = None
            if areas is not None:
                note.areas = sorted({str(a)[:32] for a in areas})
                note.state = "resolved"
                self.counters["drifts_resolved"] += 1
            elif (
                note.baseline is None
                or now - note.ts > SEC_DRIFT_RESOLVE_WINDOW_SECONDS
            ):
                note.state = "unknown"
                self.counters["drifts_area_unknown"] += 1
            else:
                continue
            fed.append(note)
        return fed

    async def _async_drift_areas(self, note: DriftNote) -> list[str] | None:
        """Areas of a drift from two stored versions (no router contact).

        The comparison runs between the drift's baseline version and the
        first version the store saw after the baseline (the configuration
        manager stores one per new drift id; a dedup hit moves the
        ``last_seen_at`` of an existing one). None while there is none yet,
        or while a change carries no area and no known segmentation area is
        among them (then the areas are not known).
        """
        from .core_models import ConfigRef

        api = self._binding.api
        if api is None:
            return None
        records = list(await api.async_list_backups(note.router_id, limit=20))
        base = next((r for r in records if r.backup_id == note.baseline), None)
        base_ts = _ts(getattr(base, "created_at", None)) if base else None
        if base_ts is None:
            return None
        candidates = []
        for record in records:
            # Times of the version store only (one clock): a version first
            # stored or last seen after the baseline shows the drifted state.
            when = max(
                (
                    t
                    for t in (
                        _ts(getattr(record, "created_at", None)),
                        _ts(getattr(record, "last_seen_at", None)),
                    )
                    if t is not None
                ),
                default=None,
            )
            if (
                when is None
                or when <= base_ts
                or record.backup_id == note.baseline
                or not getattr(record, "usable", True)
            ):
                continue
            candidates.append((when, record.backup_id))
        if not candidates:
            return None
        other = min(candidates)[1]
        diff = await api.async_compare(
            ConfigRef.backup(str(note.baseline)),
            ConfigRef.backup(other),
            actor=Actor.for_module(MODULE_SOURCE),
        )
        changes = getattr(diff, "comparable_changes", None)
        if changes is None:
            changes = getattr(diff, "changes", ())
        areas = {c.area for c in changes if isinstance(c.area, str) and c.area}
        unknown = any(not (isinstance(c.area, str) and c.area) for c in changes)
        relevant = areas & {"vlan", "firewall", "interface"}
        if unknown and not relevant:
            return None
        return sorted(areas)

    def _evaluate_drift(self, notes: list[DriftNote]) -> None:
        """Feed resolved drifts and evaluate the drift detector only."""
        records = []
        for note in notes:
            note.fed = True
            records.append(
                {
                    "router": note.router_id,
                    "ts": note.ts,
                    "recv": note.ts,
                    "kind": DRIFT_KIND,
                    "fields": {
                        "drift_id": note.drift_id,
                        "areas": note.areas if note.state == "resolved" else None,
                        "critical": note.critical,
                    },
                }
            )
        self.detectors.feed_drift(records)
        now = max(
            [n.ts for n in notes]
            + ([self._core_now] if self._core_now is not None else [])
        )
        routers = sorted({n.router_id for n in notes} | set(self._seen))
        statuses = {rid: self._router_statuses(rid, now) for rid in routers}
        results: list[DetectorResult] = []
        for det in self.detectors.detectors:
            if det.input_kind == "drift":
                results.extend(det.evaluate(now, statuses))
        self._keep_results(results)
        self._apply_results(results, now)
        self.schedule_save()

    # -- poll observer ----------------------------------------------------------------------

    def on_poll(self, facts: Any) -> None:
        """One NI poll of one router (read only); never raises."""
        if not self.active or self._closed:
            return
        try:
            self._on_poll(facts)
        except Exception as err:  # noqa: BLE001 - the poll goes on
            self._fail("poll", err)

    def _on_poll(self, facts: Any) -> None:
        rid = self._rid(facts.router)
        if rid is None:
            self.counters["polls_unmapped"] += 1
            return
        now = float(facts.now)
        self.last_now = now
        self.counters["polls"] += 1
        self._stage("sources", self._note_sources, rid, facts, now)
        self._stage("wifi feed", self._feed_wifi, rid, facts)
        self._stage("trust", self._observe_clients, rid, facts, now)
        self._stage("same mac", self._watch_same_mac, rid, facts, now)
        self._stage("ni incidents", self._read_ni, now)
        self._stage("log senders", self._refresh_senders)
        self._stage("dns policy", self._apply_dns_policy)
        self._stage("log drain", self._drain_logs)
        self._stage("poll log", self._feed_poll_log, rid, facts, now)
        self._stage("syslog retry", self._maybe_retry_syslog)
        self._stage("core retry", self._maybe_retry_core)
        self._stage("module key retry", self._maybe_retry_module_key)
        self._stage("evaluate", self._evaluate, now)
        self._stage("housekeeping", self._housekeeping, now)
        self._stage("publish", self._publish, now)
        if any(n.state == "pending" for n in self.drifts.values()) and (
            self._drift_tried is None
            or now - self._drift_tried >= SEC_DRIFT_RETRY_SECONDS
            or now < self._drift_tried
        ):
            self._drift_tried = now
            self._core_now = max(self._core_now or now, now)
            self._stage("drift retry", self._schedule_drift_resolution)
        self.schedule_save()

    def _stage(self, name: str, func: Callable[..., Any], *args: Any) -> None:
        try:
            func(*args)
        except Exception as err:  # noqa: BLE001 - one stage, not the poll
            self._fail(name, err)

    def _note_sources(self, rid: str, facts: Any, now: float) -> None:
        seen = self._seen.setdefault(rid, {})
        seen[DataSource.NI_INCIDENTS] = now
        if facts.log_ok:
            seen[DataSource.WIFI_EVENTS] = now
            seen[DataSource.ADMIN_LOGIN_LOG] = now  # the same read
        if facts.fresh_clients:
            seen[DataSource.HOSTAPD_CLIENTS] = now
            if self._client_stability() is not None:
                seen[DataSource.CLIENT_HISTORY] = now
        coordinator = self._entries.get(facts.router)
        data = getattr(coordinator, "data", None)
        offset = zone_offset(
            getattr(data, "localtime", None), getattr(data, "localtime_at", None)
        )
        if offset is not None:
            self._tz_offsets[rid] = offset  # else the last known one stays
        uptime = _num(getattr(data, "uptime", None))
        if uptime is not None and uptime > 0:
            seen[DataSource.ROUTER_UPTIME] = now
            self.detectors.note_uptime(rid, uptime)

    def _feed_wifi(self, rid: str, facts: Any) -> None:
        excluded = {normalize_mac(m) for m in facts.exclude}
        items = [*facts.wifi_lines]
        for event in facts.stored_events:
            origin = getattr(event.origin, "value", event.origin)
            source = getattr(event.source, "value", event.source)
            if origin == "observed" and source == "log":
                continue  # the same line is in wifi_lines already
            items.append(event)

        def wanted(item: Any) -> bool:
            mac = getattr(item, "mac", None)
            if mac is None:
                subject = getattr(item, "subject", None)
                mac = subject.get("mac") if isinstance(subject, Mapping) else None
            return mac is None or normalize_mac(mac) not in excluded

        self.detectors.feed_wifi([i for i in items if wanted(i)], router_id=rid)
        # Fleet sensor: failed Wi-Fi authentications of the fresh lines only
        # (each line is in exactly one poll; stored events would repeat).
        now = float(facts.now)
        failures = sum(
            1
            for line in facts.wifi_lines
            if f"{getattr(line, 'category', '')}.{getattr(line, 'kind', '')}"
            in AUTH_FAIL_KINDS
            and wanted(line)
        )
        self._auth_failures.add(now, now, failures)

    def _client_stability(self) -> Any:
        from .client_engine import async_get_client_engine

        cs = async_get_client_engine(self.hass)
        if cs is None or not cs.settings.get("enabled", False):
            return None
        return cs

    def _observe_clients(self, rid: str, facts: Any, now: float) -> None:
        clients = facts.context.clients
        if not clients:
            return
        excluded = {normalize_mac(m) for m in facts.exclude}
        cs = self._client_stability()
        notices: list[TrustNotice] = []
        for mac, row in clients.items():
            if normalize_mac(mac) in excluded:
                continue
            obs = cs.history.live(mac) if cs is not None else None
            if obs is None:
                row = row if isinstance(row, Mapping) else {}
                obs = SimpleNamespace(
                    mac=mac,
                    private_mac=None,
                    first_seen=None,
                    last_seen=now,
                    ip=row.get("ip") if isinstance(row.get("ip"), str) else None,
                    hostname=row.get("hostname")
                    if isinstance(row.get("hostname"), str)
                    else None,
                )
            notices.extend(self.trust.observe(obs, now))
        self._apply_notices(notices, rid, now)

    def _watch_same_mac(self, rid: str, facts: Any, now: float) -> None:
        """One MAC at two routers for a long time (indicator, never a hint).

        A device is connected to one access point at a time. Counted is an
        unbroken presence in the client lists of both routers. A router keeps
        a device that left for some minutes, so a phone that jumps back and
        forth stands in both lists all the time: a new connection at either
        router starts the time again.
        """
        clients = facts.context.clients
        if not facts.fresh_clients or clients is None:
            return
        excluded = {normalize_mac(m) for m in facts.exclude}
        before = dict(self._present.get(rid, (now, {}))[1])
        for line in facts.wifi_lines:
            kind = f"{getattr(line, 'category', '')}.{getattr(line, 'kind', '')}"
            mac = normalize_mac(getattr(line, "mac", None))
            if kind in SUCCESS_KINDS and mac in before:
                before[mac] = now
        here = {
            mac: min(before.get(mac, now), now)
            for raw in clients
            if (mac := normalize_mac(raw)) is not None and mac not in excluded
        }
        self._present[rid] = (now, here)
        for mac in [
            m
            for m, at in self._same_mac.items()
            if not 0 <= now - at < SEC_SAME_MAC_REPEAT_SECONDS
        ]:
            del self._same_mac[mac]
        for other, (at, there) in self._present.items():
            if other == rid or not 0 <= now - at <= SEC_SAME_MAC_FRESH_SECONDS:
                continue
            for mac in here.keys() & there.keys():
                if mac in self._same_mac:
                    continue
                if now - max(here[mac], there[mac]) >= SEC_SAME_MAC_SECONDS:
                    self._same_mac[mac] = now
                    self.counters["same_mac_seen"] += 1
                    self._device_indicator(mac, Indicator.MAC_SPOOF, now)

    def _read_ni(self, now: float) -> None:
        """Open NI incidents of the reused types, as references (read only)."""
        self._ni_refs = []
        self._ni_open = {}
        engine = self._engine
        if engine is None:
            return
        for inc in engine.machine.peek():
            status = getattr(inc.status, "value", inc.status)
            if inc.type not in REUSED_NI_TYPES or status not in _NI_OPEN:
                continue
            routers = tuple(
                r for r in (self._rid(str(x)) for x in inc.routers) if r is not None
            )
            scope = getattr(inc.scope, "value", inc.scope)
            mac = normalize_mac(inc.scope_key) if scope == "client" else None
            self._ni_open[inc.id] = (
                inc.type,
                getattr(inc.severity, "value", inc.severity),
            )
            self._ni_refs.append(
                IncidentRef(
                    incident_id=inc.id,
                    start=float(inc.first_seen or inc.last_seen or now),
                    end=None,
                    router_ids=routers,
                    clients=(mac,) if mac else (),
                )
            )

    # -- statuses ---------------------------------------------------------------------------

    def _router_statuses(self, rid: str, now: float) -> dict[str, SourceStatus]:
        seen = self._seen.get(rid, {})
        out: dict[str, SourceStatus] = {}
        for source in (
            DataSource.WIFI_EVENTS,
            DataSource.NI_INCIDENTS,
            DataSource.ROUTER_UPTIME,
            DataSource.ADMIN_LOGIN_LOG,
        ):
            out[source] = source_status(
                source,
                now=now,
                last_ok=seen.get(source),
                enabled=self._engine is not None,
            )
        cs_on = self._client_stability() is not None
        out[DataSource.CLIENT_HISTORY] = source_status(
            DataSource.CLIENT_HISTORY,
            now=now,
            last_ok=seen.get(DataSource.CLIENT_HISTORY),
            enabled=cs_on,
        )
        out[DataSource.HOSTAPD_CLIENTS] = self._hostapd_status(rid, now, seen)
        out[DataSource.CONFIG_DRIFT] = self._drift_status(rid, now)
        for source in (DataSource.FIREWALL_LOG, DataSource.DNS_QUERY_LOG):
            out[source] = self._path_status(source, now, rid)
        self._statuses[rid] = out
        return out

    def _hostapd_status(
        self, rid: str, now: float, seen: Mapping[str, float]
    ) -> SourceStatus:
        last_ok = seen.get(DataSource.HOSTAPD_CLIENTS)
        api = self._binding.api
        if api is not None:
            try:
                caps = api.registry.capabilities(rid)
                cap = caps.get(DataSource.HOSTAPD_CLIENTS)
                if cap is not None:
                    return status_from_capability(cap, now=now, last_ok=last_ok)
            except Exception:  # noqa: BLE001 - unknown router: by deliveries
                _LOGGER.debug("Security Center: capabilities not readable")
        return source_status(DataSource.HOSTAPD_CLIENTS, now=now, last_ok=last_ok)

    def _drift_status(self, rid: str, now: float) -> SourceStatus:
        api = self._binding.api
        if api is None:
            return SourceStatus(
                source=DataSource.CONFIG_DRIFT,
                availability=Availability.NOT_AVAILABLE,
                reason=REASON_NO_CORE,
            )
        try:
            cap = api.capability(rid, Capability.CONFIG_DRIFT)
        except Exception:  # noqa: BLE001 - unknown router
            return SourceStatus(
                source=DataSource.CONFIG_DRIFT,
                availability=Availability.NOT_AVAILABLE,
                reason="not_reported",
            )
        status = status_from_capability(cap, now=now, last_ok=now)
        if not status.usable:
            return status
        from .config_manager import async_get_runtime

        runtime = async_get_runtime(self.hass)
        try:
            checking = runtime is not None and runtime.drift_check_enabled(rid)
        except Exception:  # noqa: BLE001 - unknown router in the runtime
            checking = False
        return source_status(
            DataSource.CONFIG_DRIFT, now=now, last_ok=now, enabled=checking
        )

    def _path_status(
        self, source: str, now: float, rid: str | None = None
    ) -> SourceStatus:
        """Status of a log-path source of one router (``rid``) or the fleet.

        Syslog: not available while the receiver does not listen (with its
        reason) or the router is not on the allowlist; otherwise by the
        receive time of the newest record of that source (never "fine" by
        silence: ``no_data_yet`` until one arrived, ``stale`` later).
        Built-in collector: the same rule for every router whose log the
        poll reads.
        """
        path = self.settings.get("log_path", LogPath.OFF.value)
        if path == LogPath.COLLECTOR.value:
            return self._collector_status(source, now, rid)
        if path != LogPath.SYSLOG.value:
            return self.log_source.status(source, now=now)
        receiver = self.syslog
        if receiver is None and not self.active:
            return self.log_source.status(source, now=now)  # off: "disabled"
        if receiver is None or not receiver.listening:
            reason = receiver.reason if receiver is not None else None
            return self._not_available(source, reason or REASON_NOT_STARTED)
        if rid is not None:
            if rid not in receiver.router_ids:
                return self._not_available(source, REASON_SENDER_UNKNOWN)
            return self.liveness.status(rid, source, now=now)
        times = [
            t
            for r in receiver.router_ids
            if (t := self.liveness.last_ok(r, source)) is not None
        ]
        return source_status(
            source,
            now=now,
            last_ok=max(times) if times else None,
            stale_after_s=self.liveness.stale_after_s,
        )

    def _collector_status(
        self, source: str, now: float, rid: str | None
    ) -> SourceStatus:
        if not self.active:
            return self.log_source.status(source, now=now)  # off: "disabled"
        reading = {
            r
            for r in self._current_routers()
            if source_status(
                DataSource.ADMIN_LOGIN_LOG,
                now=now,
                last_ok=self._seen.get(r, {}).get(DataSource.ADMIN_LOGIN_LOG),
            ).usable
        }
        if rid is not None:
            if rid not in reading:
                return self._not_available(source, REASON_LOG_NOT_READ)
            return self.liveness.status(rid, source, now=now)
        if not reading:
            return self._not_available(source, REASON_LOG_NOT_READ)
        times = [self.liveness.last_ok(r, source) for r in reading]
        return source_status(
            source,
            now=now,
            last_ok=max((t for t in times if t is not None), default=None),
            stale_after_s=self.liveness.stale_after_s,
        )

    @staticmethod
    def _not_available(source: str, reason: str) -> SourceStatus:
        return SourceStatus(
            source=source, availability=Availability.NOT_AVAILABLE, reason=reason
        )

    def _current_routers(self) -> set[str]:
        """Router ids of the loaded entries (the fleet the score is about)."""
        return {rid for rid in (self._rid(e) for e in list(self._entries)) if rid}

    def _all_statuses(self, now: float) -> dict[str, dict[str, SourceStatus]]:
        # Only routers of loaded entries count (review 2, H1): an unloaded or
        # removed router must not keep the coverage low or the score capped.
        routers = self._current_routers()
        for rid in [r for r in self._statuses if r not in routers]:
            del self._statuses[rid]
        return {rid: self._router_statuses(rid, now) for rid in sorted(routers)}

    @staticmethod
    def _flat(statuses: Mapping[str, Mapping[str, SourceStatus]]) -> dict[str, Any]:
        """Fleet status of every source (for the score and the coverage).

        The worst status over all routers, except for the fleet sources
        (firewall and DNS log, 1.46.2): they sit at the gateway and access
        points never deliver them, so the best status counts. A router
        counts as delivering only after lines of that source arrived
        (``Liveness``: never "available" by configuration or silence).
        """
        rank = {
            Availability.AVAILABLE: 0,
            Availability.STALE: 1,
            Availability.NOT_AVAILABLE: 2,
        }
        out: dict[str, SourceStatus] = {}
        for per_router in statuses.values():
            for source, status in per_router.items():
                old = out.get(source)
                if old is None:
                    out[source] = status
                    continue
                new, cur = rank[status.availability], rank[old.availability]
                if new < cur if source in FLEET_SOURCES else new > cur:
                    out[source] = status
        return out

    def _fleet_flat(
        self, statuses: Mapping[str, Mapping[str, SourceStatus]]
    ) -> dict[str, Any]:
        """``_flat`` plus "limited": a rate-limited supplier of a fleet source.

        Lines are being lost there, so the source stays available but says
        ``rate_limited`` (review 3, #8; 1.46.2).
        """
        flat = self._flat(statuses)
        limited = self._log_limited_routers()
        for source in FLEET_SOURCES:
            status = flat.get(source)
            if status is None or not status.usable:
                continue
            if any(
                rid in limited and (st := per.get(source)) is not None and st.usable
                for rid, per in statuses.items()
            ):
                flat[source] = replace(status, reason=REASON_RATE_LIMITED)
        return flat

    def _fleet_sources(
        self, statuses: Mapping[str, Mapping[str, SourceStatus]]
    ) -> dict[str, dict[str, int]]:
        """Of how many current routers each fleet source comes (N of M)."""
        limited = self._log_limited_routers()
        out: dict[str, dict[str, int]] = {}
        for source in sorted(FLEET_SOURCES):
            delivering = {
                rid
                for rid, per in statuses.items()
                if (st := per.get(source)) is not None and st.usable
            }
            out[source] = {
                "routers_delivering": len(delivering),
                "routers": len(statuses),
                "rate_limited": len(delivering & limited),
            }
        return out

    # -- evaluation -------------------------------------------------------------------------

    def _evaluate(self, now: float) -> None:
        statuses = self._all_statuses(now)
        results = self.detectors.evaluate(now, statuses)
        self._keep_results(results)
        self._apply_results(results, now)

    def _keep_results(self, results: Iterable[DetectorResult]) -> None:
        for result in results:
            self._results[(result.detector_id, result.router_id or "-")] = result

    def _apply_results(self, results: Iterable[DetectorResult], now: float) -> None:
        events = results_events(results)
        self.counters["findings"] += len(events)
        extra: list[SecurityEvent] = []
        for event in events:
            indicator = INDICATOR_OF.get(event.name)
            if (
                indicator is Indicator.ASSOC_BURST
                and _evidence_value(event, "rejected") is None
            ):
                # Every attempt succeeded: the device knows the password and
                # only has bad reception, which is no sign against it.
                indicator = None
            if indicator is not None and event.client and self._module_key is not None:
                # Not ready: no indicator, so the state change and its hint
                # still happen once the key is there (review 4, #5).
                notices = self.trust.add_indicator(event.client, indicator, now)
                extra.extend(self._apply_notices(notices, event.router_id, now))
        groups = correlate([*events, *extra], incidents=self._ni_refs)
        for group in groups:
            for event in group.events:
                self._record(event, now)

    def _apply_notices(
        self,
        notices: Iterable[TrustNotice],
        rid: str | None,
        now: float,
        *,
        late: bool = False,
    ) -> list[SecurityEvent]:
        """Timeline entries; a suspicious device becomes an event to record.

        ``late``: notices caught up after the key arrived (already counted).
        """
        out: list[SecurityEvent] = []
        for notice in notices:
            if not late:
                self.counters["notices"] += 1
            if self._module_key is None:
                # Not ready: no entry with an unkeyed device reference; the
                # trust book keeps the device (review 3, #6). A suspicious
                # device gets its hint once the key is there (1.46.2).
                self._key_gap = True
                if notice.kind is NoticeKind.SUSPICIOUS and notice.mac:
                    self._missed.pop(notice.mac, None)
                    self._missed[notice.mac] = notice
                    while len(self._missed) > SEC_MISSED_SUSPICIOUS_MAX:
                        del self._missed[next(iter(self._missed))]
                continue
            self._timeline(
                notice.at,
                "notice",
                category="device",
                severity=notice.severity,
                router_id=rid,
                client=notice.mac,
                text=NOTICE_TEXTS.get(notice.kind, notice.kind.value),
                type_=f"trust_{notice.kind.value}",
            )
            if notice.kind is NoticeKind.SUSPICIOUS and notice.mac:
                out.append(notice.to_event(router_id=None))
        return out

    # -- incidents --------------------------------------------------------------------------

    def _record(self, event: SecurityEvent, now: float) -> None:
        key = self._module_key
        if key is None:
            # Not ready: ids and device references need the module key
            # (review 3, #6). Counted; the overview says "not ready".
            self.counters["findings_not_ready"] += 1
            self._key_gap = True
            return
        event = sealed_event(event, key)
        counterpart = NI_COUNTERPART.get(event.name)
        if counterpart is not None:
            reused = [
                link
                for link in event.linked_incident_ids
                if self._ni_open.get(link, ("", None))[0] == counterpart
            ]
            if reused:
                self.counters["incidents_reused"] += 1
                self._timeline(
                    event.ts,
                    "reused",
                    category=event.category.value,
                    severity=event.severity,
                    router_id=event.router_id,
                    client=event.client,
                    text=TEXT_REUSED,
                    type_=event.name,
                    linked=reused,
                )
                return
        scope = "|".join(event.dedup_scope)
        inc_id = self._by_scope.get(scope)
        inc = self.incidents.get(inc_id) if inc_id else None
        if inc is not None and inc["status"] in _ACTIVE_STATUSES:
            previous = inc["last_seen"]
            rose = event.severity.rank > _severity(inc["severity"]).rank
            self._merge(inc, event)
            self.counters["incidents_merged"] += 1
            if inc["status"] == STATUS_CONFIRMED and (
                rose
                or (
                    event.ts - previous > SEC_INCIDENT_AUTO_RESOLVE_SECONDS
                    and self._seen_again_free(inc, now)
                )
            ):
                # A confirmed hint seen again after a quiet time (an open one
                # would have been resolved by then): one entry (review 3, #5),
                # at most one per window and hint (event times come from log
                # lines and can jump); a rising severity always gets one
                # (review 4, #2).
                inc["seen_again_at"] = now
                self._timeline(
                    event.ts,
                    "incident_seen_again",
                    category=inc["category"],
                    severity=event.severity,
                    router_id=event.router_id,
                    client=event.client,
                    text=f"{TEXT_SEEN_AGAIN}: {inc['title']}",
                    incident_id=inc["id"],
                )
            return
        if inc is not None:
            self._merge(inc, event)
            inc["status"] = STATUS_OPEN
            inc["resolved_at"] = None
            self.counters["incidents_reopened"] += 1
            self._timeline(
                event.ts,
                "incident_reopened",
                category=inc["category"],
                severity=event.severity,
                router_id=event.router_id,
                client=event.client,
                text=inc["title"],
                incident_id=inc["id"],
            )
            self._emit_event(event, inc["id"], limited=True)
            return
        # The class comes from the detector's data source (review 4, #1),
        # and so does the Wi-Fi share of the other class (1.46.2).
        from_logs = event.data_source in LOG_CLASS_SOURCES
        # 1.49.3: all three checks are computed first and hints are deleted
        # only when the new one is kept; before, the Wi-Fi share could drop
        # resolved Wi-Fi hints for a hint the full class then refused.
        blocked, victims = self._plan_room(
            event.data_source == DataSource.WIFI_EVENTS, from_logs
        )
        if blocked == _ROOM_WIFI:
            self._wifi_quota_reached(now)
            return
        if blocked == _ROOM_CLASS:
            self._quota_reached(from_logs, now)
            return
        if blocked == _ROOM_CAP:
            self._cap_reached(now)
            return
        for victim in victims:
            self._drop_incident(victim)
            self.counters["incidents_dropped"] += 1
        inc = self._new_incident(event, scope)
        self.counters["incidents_opened"] += 1
        self._timeline(
            event.ts,
            "incident_opened",
            category=inc["category"],
            severity=event.severity,
            router_id=event.router_id,
            client=event.client,
            text=inc["title"],
            incident_id=inc["id"],
            linked=list(inc["linked_incident_ids"]),
        )
        self._emit_event(event, inc["id"], limited=True)

    def _new_incident(self, event: SecurityEvent, scope: str) -> dict[str, Any]:
        key = self._module_key
        if key is None:  # _record checked it; never an unkeyed id
            raise SecurityCenterError(REASON_MODULE_KEY_MISSING)
        inc_id = INCIDENT_PREFIX + keyed_id(key, "incident", scope, 8)
        name = event.name
        drift_refs: list[str] = []
        hints: list[str] = []
        if name == "vlan_segmentation_drift":
            drift_id = _evidence_value(event, "drift_id")
            if drift_id:
                drift_refs.append(drift_id)
            areas = (_evidence_value(event, "areas") or "").replace("+", ", ")
            hints.append(HINT_DRIFT.format(areas=areas or "unbekannt"))
        else:
            hints.append(HINTS.get(name, HINT_DEFAULT))
            if event.router_id is not None:
                before = self._drifts_before(event.router_id, event.ts)
                if before:
                    drift_refs.extend(before)
                    hints.append(HINT_DRIFT_BEFORE)
        inc: dict[str, Any] = {
            "id": inc_id,
            "type": event.incident_type,
            "detector": name,
            "event_id": event.event_id,
            "scope": scope,
            "category": event.category.value,
            "severity": event.severity.value,
            "assessment": event.assessment.value,
            "status": STATUS_OPEN,
            "router_id": event.router_id,
            "client_ref": self._client_ref(event.client),
            "has_client": event.client is not None,
            "first_seen": event.ts,
            "last_seen": event.last_ts or event.ts,
            "count": event.count,
            "evidence": mask_identities(list(event.evidence)),
            "linked_incident_ids": list(event.linked_incident_ids),
            "drift_refs": drift_refs,
            "correlation_id": event.correlation_id,
            "from_logs": event.data_source in LOG_CLASS_SOURCES,
            "from_wifi": event.data_source == DataSource.WIFI_EVENTS,
            "title": TITLES.get(name, name),
            "hint": " ".join(hints),
            "resolved_at": None,
            "seen_again_at": None,
        }
        ip = _client_ip(event.client)
        if ip is not None:
            inc["client_ip"] = ip  # admins only (_incident_view)
        self.incidents[inc_id] = inc
        self._by_scope[scope] = inc_id
        return inc

    def _drifts_before(self, rid: str, ts: float) -> list[str]:
        """Example E: drifts of the router shortly before ``ts`` (link only)."""
        return sorted(
            n.drift_id
            for n in self.drifts.values()
            if n.router_id == rid and 0 <= ts - n.ts <= SEC_DRIFT_HINT_WINDOW_SECONDS
        )

    @staticmethod
    def _merge(inc: dict[str, Any], event: SecurityEvent) -> None:
        inc["last_seen"] = max(inc["last_seen"], event.last_ts or event.ts)
        ip = _client_ip(event.client)
        if ip is not None:
            inc["client_ip"] = ip  # seen again: the address is current again
        inc["count"] = int(inc.get("count", 1)) + event.count
        # The numbers belong to "last seen", not to the first finding.
        if event.evidence:
            inc["evidence"] = mask_identities(list(event.evidence))
        if event.name in HINTS:
            before = HINT_DRIFT_BEFORE in str(inc.get("hint") or "")
            inc["hint"] = HINTS[event.name] + (
                f" {HINT_DRIFT_BEFORE}" if before else ""
            )
        if event.severity.rank > _severity(inc["severity"]).rank:
            inc["severity"] = event.severity.value
        try:
            rank = Assessment(inc["assessment"]).rank
        except ValueError:
            rank = -1
        if event.assessment.rank > rank:
            inc["assessment"] = event.assessment.value
        links = list(inc.get("linked_incident_ids", []))
        for link in event.linked_incident_ids:
            if link not in links:
                links.append(link)
        inc["linked_incident_ids"] = links[:16]

    @staticmethod
    def _seen_again_free(inc: Mapping[str, Any], now: float) -> bool:
        """True if the hint had no "seen again" entry within the window."""
        last = _num(inc.get("seen_again_at"))
        return last is None or abs(now - last) >= SEC_INCIDENT_AUTO_RESOLVE_SECONDS

    def _class_hints(self, from_logs: bool) -> list[dict[str, Any]]:
        """The hints of one class (syslog receiver or all other sources)."""
        return [
            i
            for i in self.incidents.values()
            if (i.get("from_logs") is True) is from_logs
        ]

    def _wifi_hints(self) -> list[dict[str, Any]]:
        """The Wi-Fi hints (a share of the other class, 1.46.2)."""
        return [i for i in self.incidents.values() if i.get("from_wifi") is True]

    def _plan_room(self, wifi: bool, from_logs: bool) -> tuple[str | None, list[str]]:
        """Which resolved hints must go for a new hint, or which limit blocks it.

        Nothing is deleted here. Returns (None, victims in order) when the
        new hint fits, else (``_ROOM_WIFI`` / ``_ROOM_CLASS`` / ``_ROOM_CAP``,
        []). The three rules, in this order:

        * Wi-Fi share (``SEC_WIFI_INCIDENT_QUOTA``): resolved Wi-Fi hints go,
          oldest first, but only if that makes room -- an old store above the
          share (open hints) loses nothing for a hint that would be dropped.
        * Class quota (review 4, #1): resolved hints of the new hint's class
          go, oldest first; blocked if the class is full of open and
          confirmed hints. The other class is never touched.
        * ``SEC_INCIDENT_CAP`` (only tight after an old store): resolved
          hints make room, those of the other class first (it can only be
          above its quota here); open and confirmed hints never go (review 2,
          M3).
        """
        gone: list[str] = []

        def alive(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
            return [i for i in rows if i["id"] not in gone]

        def take_oldest_resolved(rows: Iterable[dict[str, Any]]) -> bool:
            resolved = [i for i in alive(rows) if i["status"] == STATUS_RESOLVED]
            if not resolved:
                return False
            gone.append(min(resolved, key=lambda i: i["last_seen"])["id"])
            return True

        if wifi:
            hints = self._wifi_hints()
            need = len(hints) - SEC_WIFI_INCIDENT_QUOTA + 1
            if need > 0:
                resolved = sorted(
                    (i for i in hints if i["status"] == STATUS_RESOLVED),
                    key=lambda i: i["last_seen"],
                )
                if len(resolved) < need:
                    return _ROOM_WIFI, []
                gone.extend(i["id"] for i in resolved[:need])
        quota = SEC_LOG_INCIDENT_QUOTA if from_logs else SEC_OTHER_INCIDENT_QUOTA
        while len(alive(self._class_hints(from_logs))) >= quota:
            if not take_oldest_resolved(self._class_hints(from_logs)):
                return _ROOM_CLASS, []
        while len(self.incidents) - len(gone) >= SEC_INCIDENT_CAP:
            if not (
                take_oldest_resolved(self._class_hints(not from_logs))
                or take_oldest_resolved(self._class_hints(from_logs))
            ):
                return _ROOM_CAP, []
        return None, gone

    def _wifi_quota_reached(self, now: float) -> None:
        """A new Wi-Fi hint found its share full: count it, note it once."""
        self.counters["incidents_wifi_quota_dropped"] += 1
        self._note_once("wifi_quota_reached", now, TEXT_WIFI_QUOTA)

    def _cap_reached(self, now: float) -> None:
        """A new hint found no room: count it, note it once per window."""
        self.counters["incidents_cap_dropped"] += 1
        self._note_once("cap_reached", now, TEXT_CAP_REACHED)

    def _quota_reached(self, from_logs: bool, now: float) -> None:
        """A new hint found its class full: count it, note it once per window."""
        if from_logs:
            self.counters["incidents_log_quota_dropped"] += 1
            self._note_once("log_quota_reached", now, TEXT_LOG_QUOTA)
        else:
            self.counters["incidents_other_quota_dropped"] += 1
            self._note_once("other_quota_reached", now, TEXT_OTHER_QUOTA)

    def _note_once(self, kind: str, now: float, text: str) -> None:
        """One system entry of ``kind`` per SEC_CAP_NOTE_WINDOW_SECONDS."""
        last = self._noted.get(kind)
        if last is not None and abs(now - last) < SEC_CAP_NOTE_WINDOW_SECONDS:
            return
        self._noted[kind] = now
        self._timeline(
            now,
            kind,
            category="system",
            severity=Severity.WARNING,
            router_id=None,
            text=text,
        )
        self.schedule_save()

    def _enforce_cap(self) -> None:
        """A loaded store above ``SEC_INCIDENT_CAP`` (cap lowered, edited file).

        Only above the total cap: a store with more than its quota in one
        class but within the cap keeps every hint (review 4, #1). Above it
        resolved go first, then open, confirmed last (an administrator's
        confirmation is kept longest); within each, hints of a class above
        its quota first, then oldest first.
        """
        order = {STATUS_RESOLVED: 0, STATUS_OPEN: 1, STATUS_CONFIRMED: 2}
        while len(self.incidents) > SEC_INCIDENT_CAP:
            over = {
                flag
                for flag, quota in (
                    (True, SEC_LOG_INCIDENT_QUOTA),
                    (False, SEC_OTHER_INCIDENT_QUOTA),
                )
                if len(self._class_hints(flag)) > quota
            }
            victim = min(
                self.incidents.values(),
                key=lambda i: (
                    order.get(i["status"], 0),
                    (i.get("from_logs") is True) not in over,
                    i["last_seen"],
                ),
            )
            self._drop_incident(victim["id"])
            self.counters["incidents_dropped"] += 1

    def _catch_up_suspicious(self, now: float) -> None:
        """Hints of devices that became suspicious while the key was missing.

        Once, at the first housekeeping with the key (1.46.2): a device that
        is still suspicious gets the hint its notice would have made; one
        that is no longer suspicious gets none.
        """
        missed, self._missed = self._missed, {}
        notices = [
            notice
            for mac, notice in missed.items()
            if self.trust.state(mac, now) is TrustState.SUSPICIOUS
        ]
        if not notices:
            return
        events = self._apply_notices(notices, None, now, late=True)
        for group in correlate(events, incidents=self._ni_refs):
            for event in group.events:
                self._record(event, now)

    def _drop_incident(self, inc_id: str) -> None:
        inc = self.incidents.pop(inc_id, None)
        if inc is not None and self._by_scope.get(inc["scope"]) == inc_id:
            del self._by_scope[inc["scope"]]

    def _housekeeping(self, now: float) -> None:
        # Without the module key nothing is recorded, so a quiet hint is not
        # proof of calm: no auto-resolve while blind (review 4, #3), and after
        # the key returns a hint needs a quiet day since then (1.46.2).
        blind = self._module_key is None
        if blind:
            self._key_gap = True
        elif self._key_gap:
            self._key_gap = False
            self._key_since = now
            self._stage("missed device hints", self._catch_up_suspicious, now)
        if self._key_since is not None and self._key_since > now:
            self._key_since = now  # the poll clock went back
        since = self._key_since
        for inc in self.incidents.values():
            quiet_from = (
                inc["last_seen"] if since is None else max(inc["last_seen"], since)
            )
            if (
                not blind
                and inc["status"] == STATUS_OPEN
                and now - quiet_from > SEC_INCIDENT_AUTO_RESOLVE_SECONDS
            ):
                inc["status"] = STATUS_RESOLVED
                inc["resolved_at"] = now
                self.counters["incidents_resolved"] += 1
                self._timeline(
                    now,
                    "incident_resolved",
                    category=inc["category"],
                    severity=Severity.INFO,
                    router_id=inc["router_id"],
                    text=inc["title"],
                    incident_id=inc["id"],
                    client_ref=inc.get("client_ref"),
                )
        cut = now - SEC_TIMELINE_DAYS * _DAY
        self.timeline = _trim_timeline([t for t in self.timeline if t["ts"] >= cut])
        # The plain client IP of a hint lives as long as the timeline: gone
        # once the hint was last seen before the timeline's cut (1.58.0).
        for inc in self.incidents.values():
            if "client_ip" in inc and inc["last_seen"] < cut:
                del inc["client_ip"]
        for key in [k for k, n in self.drifts.items() if now - n.ts > 2 * _DAY]:
            del self.drifts[key]

    # -- timeline ---------------------------------------------------------------------------

    def _client_ref(self, mac: str | None) -> str | None:
        if mac is None or self._module_key is None:
            return None
        return client_ref(mac, self._module_key)

    def client_ref_for_mac(self, mac: Any) -> str | None:
        """The Security Center's own ``client_ref`` of a MAC, in process only
        (1.52.0, Time Machine Phase E): the caller attributes entries of this
        module to a client without comparing pseudonyms of other modules.
        Read only (no state changes); None without the module key or for
        something that is no MAC."""
        if not isinstance(mac, str):
            return None
        try:
            return self._client_ref(mac)
        except (TypeError, ValueError):
            return None

    def _timeline(
        self,
        ts: float,
        kind: str,
        *,
        category: str,
        severity: Severity | str,
        router_id: str | None,
        text: str,
        client: str | None = None,
        client_ref: str | None = None,
        incident_id: str | None = None,
        type_: str | None = None,
        drift_id: str | None = None,
        linked: Iterable[str] = (),
        evidence_ref: str | None = None,
    ) -> None:
        entry = {
            "ts": ts,
            "kind": kind,
            "category": category,
            "severity": _severity(severity).value,
            "router_id": router_id,
            "client_ref": client_ref or self._client_ref(client),
            "has_client": client is not None or client_ref is not None,
            "incident_id": incident_id,
            "type": type_,
            "drift_id": drift_id,
            "linked": list(linked)[:16],
            "text": text,
        }
        if evidence_ref is not None:
            entry["evidence_ref"] = evidence_ref
        ip = _client_ip(client)
        if ip is not None:
            entry["client_ip"] = ip  # admins only (_timeline_view)
        self.timeline.append(entry)
        if kind == KIND_TRAFFIC_NOTE or len(self.timeline) > SEC_TIMELINE_MAX:
            self.timeline = _trim_timeline(self.timeline)

    # -- events ---------------------------------------------------------------------------

    def _emit_budget(self) -> bool:
        """True while fewer than SEC_EVENT_BURST hint events left in the window."""
        clock = time.monotonic()
        times = self._emit_times
        while times and clock - times[0] >= SEC_EVENT_BURST_WINDOW_SECONDS:
            times.popleft()
        if len(times) >= SEC_EVENT_BURST:
            return False
        times.append(clock)
        return True

    def _emit_event(
        self, event: SecurityEvent, incident_id: str | None, *, limited: bool = False
    ) -> None:
        """One security event on the core bus (security ring), never raises.

        ``limited``: an event of a new or reopened hint (rate limited, the
        rest counted as ``events_throttled``); manual actions are not.
        """
        binding = self._binding
        if not self.active or binding.api is None or not binding.events_ok:
            return
        if limited and not self._emit_budget():
            self.counters["events_throttled"] += 1
            return
        try:
            core = event.to_core_event(module_key=self._module_key)
            binding.api.emit(
                core.type,
                source=MODULE_SOURCE,
                router_id=core.router_id,
                entry_id=core.entry_id,
                severity=core.severity,
                result=core.result,
                actor=core.actor,
                correlation_id=core.correlation_id,
                dedup_key=core.dedup_key,
                data=core.data,
                security_relevant=True,
                client_ref=core.client_ref,
                confidence=core.confidence,
                classification=core.classification,
                incident_ref=incident_id or core.incident_ref,
            )
            self.counters["events_emitted"] += 1
        except Exception as err:  # noqa: BLE001 - counted, never fatal
            self.counters["events_failed"] += 1
            _LOGGER.debug("Security Center event not emitted (%s)", type(err).__name__)

    def _emit_plain(
        self,
        name: str,
        *,
        router_id: str | None,
        actor: Actor | None,
        data: Mapping[str, Any],
        incident_id: str | None = None,
    ) -> None:
        binding = self._binding
        if binding.api is None or not binding.events_ok:
            return
        try:
            binding.api.emit(
                name,
                source=MODULE_SOURCE,
                router_id=router_id,
                severity=Severity.INFO,
                result=EventResult.SUCCESS,
                actor=event_actor(actor),
                data=dict(data),
                security_relevant=True,
                incident_ref=incident_id,
            )
            self.counters["events_emitted"] += 1
        except Exception as err:  # noqa: BLE001 - counted, never fatal
            self.counters["events_failed"] += 1
            _LOGGER.debug("Security Center event not emitted (%s)", type(err).__name__)

    # -- forgetting, clock --------------------------------------------------------------

    def _forget_router(self, rid: str) -> None:
        """Core ``router.forgotten``: drop every piece of that router's state."""
        holders: list[Any] = [self.detectors, self.deduper, self.liveness]
        if self.syslog is not None:
            holders.append(self.syslog)
        forget_router(rid, tuple(holders))
        self._poll_assigner.forget_router(rid)
        self.openings.pop(rid, None)
        for key in [k for k in self.drifts if k[0] == rid]:
            del self.drifts[key]
        for inc_id in [
            i for i, inc in self.incidents.items() if inc["router_id"] == rid
        ]:
            self._drop_incident(inc_id)
        self.timeline = [t for t in self.timeline if t.get("router_id") != rid]
        self._drop_router_memory(rid)
        for entry_id in [e for e, r in self._rid_cache.items() if r == rid]:
            del self._rid_cache[entry_id]
        self.counters["routers_forgotten"] += 1
        self.schedule_save()

    def on_clock_shift(self, delta: float) -> None:
        """The NI clock jumped back: move stored times, restart the windows."""
        if not self.active or self._closed:
            return
        try:
            for inc in self.incidents.values():
                for key in ("first_seen", "last_seen", "resolved_at", "seen_again_at"):
                    if _num(inc.get(key)) is not None:
                        inc[key] = inc[key] + delta
            for entry in self.timeline:
                entry["ts"] = entry["ts"] + delta
            for note in self.drifts.values():
                note.ts += delta
            for rid in list(self._seen):
                self.detectors.reset_router(rid)
            self._seen.clear()
            self._present.clear()
            self._same_mac.clear()
            self._log_path_since = None
            self.last_now = None
            self.schedule_save()
        except Exception as err:  # noqa: BLE001 - never fatal
            self._fail("clock shift", err)

    def on_router_removed(self, router: str) -> None:
        """NI removes an entry's data: drop the memory of its sources."""
        try:
            rid = self._rid_cache.get(router)
            if rid is not None:
                self._drop_router_memory(rid)
        except Exception as err:  # noqa: BLE001 - never fatal
            self._fail("router removed", err)

    # -- settings ---------------------------------------------------------------------------

    def _refresh_mgmt_addrs(self) -> None:
        """Blocked attempts on another router's management count as well."""
        if getattr(self._binding.api, "registry", None) is None:
            return
        for det in self.detectors.detectors:
            if isinstance(det, FirewallMgmtAccessDetector):
                det.mgmt_addrs = frozenset(self._registry_senders())

    def _rebuild_detectors(self) -> None:
        """New detector set from the settings; baseline and zone book stay."""
        dest = self.settings.get("subnet_zones") or None
        detectors = default_detectors(
            dest_subnets=dest,
            baseline=self.baseline,
            zone_book=self.zones,
            dns_policy=self._dns_policy(),
        )
        for det in detectors.detectors:
            value = self.settings.get("thresholds", {}).get(det.id)
            if value is not None:
                det.threshold = (
                    max(2, value) if det.id == "wifi_multi_ap_auth" else value
                )
        self.detectors = detectors
        self._refresh_mgmt_addrs()
        self._results.clear()

    def _dhcp_dns(self) -> tuple[list[str], list[str]]:
        """DNS servers handed out by DHCP and local domains of every router
        (read from the coordinators' last ``uci get dhcp``; no router call)."""
        servers: set[str] = set()
        domains: list[str] = []
        for coordinator in self._entries.values():
            data = getattr(coordinator, "data", None)
            found = getattr(data, "dhcp_dns_servers", None)
            if isinstance(found, frozenset | set | tuple | list):
                servers.update(x for x in found if isinstance(x, str))
            local = getattr(data, "dhcp_local_domains", None)
            if isinstance(local, tuple | list):
                domains.extend(x for x in local if isinstance(x, str))
        return sorted(servers), domains

    def _dns_policy(self) -> DnsPolicy:
        """Resolvers = the setting + DHCP option 6 of any router (1.58.0).

        The setting comes first, so it survives the policy's cap.
        """
        servers, domains = self._dhcp_dns()
        configured = self.settings.get("dns_resolvers") or []
        return make_dns_policy([*configured, *servers], domains)

    def _apply_dns_policy(self) -> None:
        """Hand the DNS rules the current policy (their windows stay)."""
        self.detectors.set_dns_policy(self._dns_policy())

    # -- manual actions -----------------------------------------------------------------

    def _require_api(self) -> Any:
        api = self._binding.api
        if api is None:
            raise SecurityCenterError(
                REASON_NO_CORE, "The enterprise core is not running"
            )
        return api

    async def _async_api(self) -> Any:
        if self._binding.api is None:
            try:
                await self._async_bind_core()
            except Exception as err:  # noqa: BLE001 - refused below
                self._core_failed(err)
        return self._require_api()

    async def _async_authorize(
        self, action: str, router_id: str, actor: Any
    ) -> VerifiedActor:
        """Guard check (admin users only, audited) and one-time use."""
        api = await self._async_api()
        if not self._binding.actions_ok:
            for name in _ACTIONS:
                api.guard.register_action(
                    name,
                    ActionClass.MUTATING,
                    module=MODULE_SOURCE,
                    admin_user_only=True,
                )
            self._binding.actions_ok = True
        try:
            if isinstance(actor, VerifiedActor):
                verified = actor
            elif isinstance(actor, Actor):
                verified = await api.guard.async_verify_actor(actor)
            else:
                raise SecurityCenterError("actor_required", "An actor is required")
            decision = api.guard.authorize(action, router_id, verified)
            if not decision.approved:
                self.counters["actions_denied"] += 1
                raise SecurityCenterError(str(decision.reason or "denied"))
            api.guard.consume(
                decision.authorization, action=action, router_id=router_id
            )
        except AuthorizationError:
            # The guard refused (unknown user, used or expired authorization
            # ...): a refusal, never an internal error, and no core details
            # leave the center (review 3, #4).
            self.counters["actions_denied"] += 1
            raise SecurityCenterError(REASON_AUTHORIZATION_FAILED) from None
        self.counters["actions"] += 1
        return verified

    async def _async_require_module_key(self) -> None:
        """Device actions seal their events with the module key (review 3, #6)."""
        await self._async_api()
        if self._module_key is None:
            await self._async_fetch_module_key()
        if self._module_key is None:
            raise SecurityCenterError(
                REASON_MODULE_KEY_MISSING, "The Security Center is not ready"
            )

    def _require_enabled(self) -> None:
        if not self.enabled:
            raise SecurityCenterError("disabled", "The Security Center is off")

    async def async_confirm_device(
        self,
        mac: str,
        *,
        actor: Any,
        name: str | None = None,
        now: float | None = None,
    ) -> None:
        """Mark a device as known (trust book), audited; no quarantine."""
        self._require_enabled()
        key = normalize_mac(mac)
        if key is None:
            raise SecurityCenterError("invalid_mac")
        await self._async_require_module_key()
        verified = await self._async_authorize(
            ACTION_CONFIRM_DEVICE, FLEET_ROUTER_ID, actor
        )
        when = self._now() if now is None else now
        action = self.trust.confirm(key, when, name=name, actor=verified.actor)
        if action is None:
            raise SecurityCenterError("refused")
        if name is not None:
            await self._async_store_name(key, name)
        self._action_done(action.to_event(router_id=None), "confirmed", when)

    async def async_unconfirm_device(
        self, mac: str, *, actor: Any, now: float | None = None
    ) -> None:
        """Take "I know this device" back (docs/new-devices.md), audited."""
        self._require_enabled()
        key = normalize_mac(mac)
        if key is None:
            raise SecurityCenterError("invalid_mac")
        await self._async_require_module_key()
        verified = await self._async_authorize(
            ACTION_CONFIRM_DEVICE, FLEET_ROUTER_ID, actor
        )
        when = self._now() if now is None else now
        action = self.trust.unconfirm(key, when, actor=verified.actor)
        if action is None:
            raise SecurityCenterError("unknown_device")
        self._action_done(action.to_event(router_id=None), "unconfirmed", when)

    async def async_set_device_name(
        self, mac: str, name: str | None, *, actor: Any, now: float | None = None
    ) -> None:
        """Give a tracked device a display name (None clears it), audited."""
        self._require_enabled()
        key = normalize_mac(mac)
        if key is None:
            raise SecurityCenterError("invalid_mac")
        if self.trust.get(key) is None:
            raise SecurityCenterError("unknown_device")
        await self._async_require_module_key()
        verified = await self._async_authorize(
            ACTION_SET_DEVICE_NAME, FLEET_ROUTER_ID, actor
        )
        when = self._now() if now is None else now
        action = self.trust.set_name(key, name, actor=verified.actor, now=when)
        if action is None:
            raise SecurityCenterError("unknown_device")
        await self._async_store_name(key, name)
        self._action_done(action.to_event(router_id=None), "renamed", when)

    def _action_done(self, event: SecurityEvent, what: str, when: float) -> None:
        key = self._module_key
        if key is not None:
            event = sealed_event(event, key)
        self._timeline(
            when,
            "action",
            category="device",
            severity=Severity.INFO,
            router_id=None,
            client=event.client,
            text=_ACTION_TEXT[what],
            type_=event.name,
        )
        if key is not None:  # never an unkeyed id on the bus (review 3, #6)
            self._emit_event(event, None)
        self.schedule_save()
        self._stage("publish", self._publish, when)

    async def async_set_incident_status(
        self, incident_id: str, status: str, *, actor: Any, now: float | None = None
    ) -> dict[str, Any]:
        """Set open / resolved / confirmed of an own incident, audited."""
        self._require_enabled()
        if status not in INCIDENT_STATUSES:
            raise SecurityCenterError("invalid_status")
        inc = self.incidents.get(incident_id)
        if inc is None:
            raise SecurityCenterError("unknown_incident")
        router = inc.get("router_id") or FLEET_ROUTER_ID
        verified = await self._async_authorize(
            ACTION_SET_INCIDENT_STATUS, router, actor
        )
        when = self._now() if now is None else now
        previous = inc["status"]
        inc["status"] = status
        inc["resolved_at"] = when if status == STATUS_RESOLVED else None
        if status != STATUS_RESOLVED:
            inc["last_seen"] = max(inc["last_seen"], when)
        self._timeline(
            when,
            "status",
            category=inc["category"],
            severity=Severity.INFO,
            router_id=inc.get("router_id"),
            client_ref=inc.get("client_ref"),
            text=f"Status: {status}",
            incident_id=incident_id,
        )
        self._emit_plain(
            EVENT_INCIDENT_STATUS,
            router_id=inc.get("router_id"),
            actor=verified.actor,
            data={"incident_id": incident_id, "status": status, "previous": previous},
            incident_id=incident_id,
        )
        self.schedule_save()
        self._stage("publish", self._publish, when)
        return self._incident_view(inc, admin=True, macs=None)

    async def async_update_settings(
        self, update: Mapping[str, Any], *, actor: Any
    ) -> dict[str, Any]:
        """Change settings (admin, audited); turning on activates the center."""
        try:
            new = merge_settings(self.settings, update)
        except vol.Invalid as err:
            raise SecurityCenterError("invalid_settings", str(err)) from None
        try:
            verified = await self._async_authorize(
                ACTION_UPDATE_SETTINGS, FLEET_ROUTER_ID, actor
            )
        except Exception:
            if not self.active:
                self._unbind_core()  # a refused change leaves nothing bound
            raise
        old = self.settings
        self.settings = new
        changed = sorted(k for k in new if new[k] != old.get(k))
        if "log_path" in changed:
            self._log_path_since = self._now()
        if any(k in changed for k in ("thresholds", "subnet_zones")):
            self._rebuild_detectors()
        elif "dns_resolvers" in changed:
            self._apply_dns_policy()
        if new["enabled"] and not self.active:
            await self.async_activate()
        if new["enabled"] or old.get("enabled"):
            self._emit_plain(
                EVENT_SETTINGS,
                router_id=None,
                actor=verified.actor,
                data={
                    "enabled": new["enabled"],
                    "log_path": new["log_path"],
                    "changed": changed,
                },
            )
        if not new["enabled"]:
            # off again (or still off): no listener, no observer stays bound
            self.deactivate()
        else:
            # log path or port changed: (re)bind or close the receiver
            await self.async_sync_log_source()
            self._stage("publish", self._publish, self._now())
        self._schedule_save_now()
        self._sync_entities()
        return dict(self.settings)

    # -- findings of other readers ------------------------------------------------------

    def _found(
        self,
        name: str,
        *,
        router_id: str,
        identity: str,
        now: float,
        severity: Severity,
        category: SecCategory,
        data_source: str,
        evidence: Iterable[str],
    ) -> None:
        """Record one finding that comes from no detector."""
        self._record(
            SecurityEvent(
                event_id=make_event_id(name, router_id, identity, now),
                ts=now,
                type=event_type(name),
                category=category,
                router_id=router_id,
                severity=severity,
                assessment=Assessment.NOTICEABLE,
                data_source=data_source,
                dedup_key=make_dedup_key(name, identity),
                evidence=tuple(evidence),
            ),
            now,
        )

    @callback
    def note_openings(self, entry_id: str, report: Any) -> None:
        """Compare a router's port openings with those of the last reading.

        Called when the openings were read for somebody (never in a poll).
        The first reading only learns. A new opening of high risk is a
        warning, of medium risk an information. Devices open ports over UPnP
        again and again: such an opening is known by its device, and only
        one of high risk is reported. Never raises.
        """
        try:
            self._note_openings(entry_id, report)
        except Exception as err:  # noqa: BLE001 - the panel shows the list
            self._fail("port openings", err)

    def _note_openings(self, entry_id: str, report: Any) -> None:
        key = self._module_key
        rid = self._rid(entry_id) if self.active else None
        if key is None or rid is None or not isinstance(report, Mapping):
            return
        if report.get("state") != "ok" or report.get("not_shown"):
            return  # not (completely) read: nothing to compare
        now = self._now()
        known = self.openings.get(rid)
        ids: list[str] = []
        for opening in report.get("openings") or ():
            upnp = opening.get("origin") == "upnp"
            identity = (
                f"upnp|{opening.get('ip')}"
                if upnp
                else "|".join(
                    str(opening.get(k))
                    for k in (
                        "origin",
                        "protocols",
                        "outside_ports",
                        "inside_ports",
                        "target",
                        "ip",
                    )
                )
            )
            risk = opening.get("risk")
            ref = keyed_id(key, "opening", f"{identity}|{risk}", 8)
            if upnp:
                ref = _UPNP_PREFIX + ref
            if ref in ids:
                continue
            ids.append(ref)
            if known is None or ref in known or risk not in ("high", "medium"):
                continue
            if upnp and risk != "high":
                continue
            self.counters["openings_new"] += 1
            service = opening.get("service") or {}
            name = service.get("name") if isinstance(service, Mapping) else None
            self._found(
                "port_opening_new",
                router_id=rid,
                identity=ref,
                now=now,
                severity=Severity.WARNING if risk == "high" else Severity.INFO,
                category=SecCategory.CONFIG,
                data_source=DataSource.NETWORK_UCI,
                evidence=(
                    f"risk={risk}",
                    f"origin={opening.get('origin')}",
                    *([f"service={name}"] if isinstance(name, str) else []),
                ),
            )
        # A device's UPnP opening comes and goes: it stays known. A removed
        # rule is forgotten, so setting it up again is news.
        kept = [i for i in known or () if i.startswith(_UPNP_PREFIX) and i not in ids]
        merged = [*kept, *ids][-SEC_OPENINGS_KNOWN_MAX:]
        if merged != known:
            self.openings[rid] = merged
            self.schedule_save()

    @property
    def wants_scan(self) -> bool:
        """True while a scan's stations are of interest (:meth:`note_scan`)."""
        return self.ready

    @callback
    def note_scan(self, entry_id: str, stations: Iterable[tuple[Any, Any]]) -> None:
        """Stations unknown to the fleet that send an own network name.

        ``stations``: (identity of the sender, signal). The caller already
        left out every other network; the identity is only hashed.
        """
        try:
            rid = self._rid(entry_id) if self.ready else None
            if rid is None:
                return
            now = self._now()
            for identity, signal in list(stations)[:SEC_SCAN_HINTS_MAX]:
                self.counters["foreign_stations"] += 1
                self._found(
                    "own_ssid_foreign",
                    router_id=rid,
                    identity=str(identity),
                    now=now,
                    severity=Severity.INFO,
                    category=SecCategory.WIFI,
                    data_source=DataSource.WIFI_SCAN,
                    evidence=(f"signal={signal}",) if signal is not None else (),
                )
        except Exception as err:  # noqa: BLE001 - the scan goes on
            self._fail("scan stations", err)

    def marks(self) -> dict[str, dict[str, dict[str, int]]]:
        """Open hints per router entry, MAC and address, for the topology.

        ``{"routers": {entry id: counts}, "macs": …, "ips": …}`` with counts
        by severity. In process only (plain MACs and addresses); confirmed
        and resolved hints and pure information do not count.
        """
        out: dict[str, dict[str, dict[str, int]]] = {
            "routers": {},
            "macs": {},
            "ips": {},
        }
        rows = [
            i
            for i in self.incidents.values()
            if i["status"] == STATUS_OPEN and i["severity"] in ("warning", "critical")
        ]
        if not self.active or not rows:
            return out
        entry_of = {self._rid(e): e for e in self._entries}
        macs = self._macs_by_ref()

        def add(kind: str, name: str | None, severity: str) -> None:
            if name is not None:
                counts = out[kind].setdefault(name, {"critical": 0, "warning": 0})
                counts[severity] += 1

        for inc in rows:
            add("routers", entry_of.get(inc.get("router_id")), inc["severity"])
            add("macs", macs.get(inc.get("client_ref") or ""), inc["severity"])
            add("ips", _client_ip(inc.get("client_ip")), inc["severity"])
        return out

    # -- overview -----------------------------------------------------------------------

    def _macs_by_ref(self) -> dict[str, str]:
        key = self._module_key
        if key is None:
            return {}
        out: dict[str, str] = {}
        for row in self.trust.to_dict()["records"]:
            ref = client_ref(row["mac"], key)
            if ref is not None:
                out[ref] = row["mac"]
        return out

    def _device_name(self, mac: str) -> str | None:
        """The name of the device record; without one the trust book's."""
        if (records := async_get_device_records(self.hass)) is not None:
            return records.name_of(mac)
        record = self.trust.get(mac)
        return record.name if record else None

    def _ip_role(self, client: str | None) -> str | None:
        """``router``, ``own_router`` or ``home_assistant`` for our own address.

        127.0.0.1 is the router that wrote the log line. Without this the
        user looks for a device that is no foreign one.
        """
        if client is None:
            return None
        if is_loopback_client(client):
            return "router"
        api = getattr(getattr(self.hass, "config", None), "api", None)
        own = {
            _client_ip(getattr(api, "local_ip", None)),
            _client_ip(self.settings.get("syslog_host")),
        }
        if _client_ip(client) in own - {None}:
            return "home_assistant"
        return "own_router" if self._own_router(client) is not None else None

    def _own_router(self, ip: str | None) -> Any:
        """The coordinator of our router at ``ip`` (a finding of another router)."""
        if (wanted := _client_ip(ip)) is None:
            return None
        for coordinator in self._entries.values():
            host = getattr(getattr(coordinator, "api", None), "_host", None)
            if isinstance(host, str) and _client_ip(host) == wanted:
                return coordinator
        return None

    def _ip_name(self, ip: str | None) -> str | None:
        """Name of the device at ``ip`` (from memory): its DHCP lease, else
        the name it tells the home network."""
        if ip is None:
            return None
        if (router := self._own_router(ip)) is not None:
            title = getattr(getattr(router, "config_entry", None), "title", None)
            if isinstance(title, str) and title:
                return title
        for coordinator in self._entries.values():
            leases = getattr(getattr(coordinator, "data", None), "dhcp_leases", None)
            for mac, lease in (leases if isinstance(leases, Mapping) else {}).items():
                if not isinstance(lease, Mapping) or lease.get("ip") != ip:
                    continue
                host = lease.get("hostname")
                known = normalize_mac(mac)
                name = (self._device_name(known) if known else None) or (
                    host if isinstance(host, str) and host not in ("", "*") else None
                )
                return name or self._told_name(ip)
        return self._told_name(ip)

    def _told_name(self, ip: str) -> str | None:
        """The name a device tells the home network; our own address has a role."""
        if self._ip_role(ip) is not None:
            return None
        return names_by_ip(self.hass).get(ip)

    async def _async_store_name(self, mac: str, name: str | None) -> None:
        """Keep the name in the device record too: one name everywhere."""
        records = async_get_device_records(self.hass)
        if records is None:
            return
        try:
            await records.async_update(mac, {"name": name})
        except (ValueError, HomeAssistantError, OSError) as err:
            # also a disk that refuses: the name here is kept all the same
            _LOGGER.debug("Name not kept in the record: %s", type(err).__name__)

    def _device_view(
        self,
        row: Mapping[str, Any],
        *,
        admin: bool,
        now: float,
        by_ip: Mapping[str, str],
    ) -> dict:
        state = self.trust.state(row["mac"], now).value
        indicators = sorted(
            {k for k, ts in row.get("indicators", []) if now - ts <= _DAY}
        )
        view = {
            "mac": row["mac"],
            "ip": row.get("ip"),
            "hostname": row.get("hostname"),
            "name": self._device_name(row["mac"]),
            "state": state,
            "first_seen": row.get("first_seen"),
            "last_seen": row.get("last_seen"),
            "private_mac": row.get("private_mac") is True,
            "vendor": lookup_vendor(row["mac"]) if admin else None,
            "confirmed": row.get("confirmed_at") is not None,
            "observed": row.get("observed") is not False,
            "indicators": indicators,
        }
        if admin:
            # ``name`` stays the one given here: the panel offers it for editing.
            view["hostname"] = view["hostname"] or by_ip.get(view["ip"] or "")
            return view
        view["name_set"] = view["name"] is not None
        view["name"] = None
        if self._module_key is not None:
            return pseudonymise_fields(
                view,
                self._module_key,
                {"mac": "client", "ip": "ip", "hostname": "hostname"},
            )
        for name in ("mac", "ip", "hostname"):
            if view[name] is not None:
                view[name] = MASK
        return view

    def _incident_view(
        self, inc: Mapping[str, Any], *, admin: bool, macs: Mapping[str, str] | None
    ) -> dict[str, Any]:
        view = {k: v for k, v in inc.items() if k not in ("scope", "client_ip")}
        view["linked_incident_ids"] = list(inc.get("linked_incident_ids", []))
        view["drift_refs"] = list(inc.get("drift_refs", []))
        view["evidence"] = list(inc.get("evidence", []))
        if admin and macs is not None:
            mac = macs.get(inc.get("client_ref") or "")
            # a MAC from the trust book, else the IP of a log finding
            view["client"] = mac or _client_ip(inc.get("client_ip"))
            view["client_name"] = (
                self._device_name(mac) if mac else self._ip_name(view["client"])
            )
            view["client_role"] = self._ip_role(view["client"])
        elif inc.get("has_client") and not inc.get("client_ref"):
            view["client_ref"] = MASK
        return view

    def overview(
        self,
        *,
        actor: Any = None,
        since: float | None = None,
        until: float | None = None,
        router_id: str | None = None,
        client: str | None = None,
        category: str | None = None,
        severity: str | None = None,
        limit: int = 200,
        now: float | None = None,
    ) -> dict[str, Any]:
        """Masked overview; plain device data only for a verified admin user."""
        admin = _is_admin(actor)
        when = self._now() if now is None else now
        statuses = self._all_statuses(when)
        flat = self._fleet_flat(statuses)
        macs = self._macs_by_ref() if admin else None
        ref = self._client_filter(client, admin)
        min_rank = _severity(severity).rank if severity else None

        def keep(item: Mapping[str, Any], ts_key: str) -> bool:
            ts = _num(item.get(ts_key))
            if since is not None and (ts is None or ts < since):
                return False
            if until is not None and (ts is None or ts > until):
                return False
            if router_id is not None and item.get("router_id") != router_id:
                return False
            if client is not None and (ref is None or item.get("client_ref") != ref):
                return False
            if category is not None and item.get("category") != category:
                return False
            return min_rank is None or _severity(item.get("severity")).rank >= min_rank

        incidents = [
            self._incident_view(i, admin=admin, macs=macs)
            for i in sorted(
                self.incidents.values(), key=lambda i: i["last_seen"], reverse=True
            )
            if keep(i, "last_seen")
        ][: max(0, limit)]
        timeline = [
            self._timeline_view(t, admin=admin, macs=macs)
            for t in reversed(self.timeline)
            if keep(t, "ts")
        ][: max(0, limit)]
        by_ip = names_by_ip(self.hass) if admin else {}
        devices = [
            self._device_view(row, admin=admin, now=when, by_ip=by_ip)
            for row in self.trust.to_dict()["records"]
        ]
        score = self._score(when, statuses, flat)
        reason = self.not_ready_reason
        if reason is not None:
            # Not ready (review 3, #6): no score, never "keine Befunde".
            score["score"] = None
            score["reason"] = f"not ready: {reason}"
        return {
            "enabled": self.enabled,
            "active": self.active,
            "ready": reason is None,
            "not_ready_reason": reason,
            "admin_view": admin,
            "score": score,
            "coverage": {
                "value": score["coverage"],
                "available": sorted(
                    s
                    for s, st in flat.items()
                    if st.availability is Availability.AVAILABLE
                ),
                "stale": sorted(
                    s for s, st in flat.items() if st.availability is Availability.STALE
                ),
                "missing": sorted(
                    s
                    for s, st in flat.items()
                    if st.availability is Availability.NOT_AVAILABLE
                ),
                # fleet sources (1.46.2): from how many current routers
                "fleet": self._fleet_sources(statuses),
            },
            "incidents": incidents,
            "timeline": timeline,
            "devices": devices,
            "device_counts": self.trust.counts(when),
            "detections": self._detections(),
            "log_path": self._log_path_view(when, statuses),
            "subnet_map": (
                {"state": "configured", "subnets": len(self.settings["subnet_zones"])}
                if self.settings.get("subnet_zones")
                else {"state": "omitted", "subnets": 0}
            ),
            "module_key": self._module_key is not None,
            "limits": {
                "incident_cap": SEC_INCIDENT_CAP,
                "incidents_cap_dropped": self.counters["incidents_cap_dropped"],
                "log_incident_quota": SEC_LOG_INCIDENT_QUOTA,
                "log_incidents": len(self._class_hints(True)),
                "incidents_log_quota_dropped": self.counters[
                    "incidents_log_quota_dropped"
                ],
                "other_incident_quota": SEC_OTHER_INCIDENT_QUOTA,
                "other_incidents": len(self._class_hints(False)),
                "incidents_other_quota_dropped": self.counters[
                    "incidents_other_quota_dropped"
                ],
                "wifi_incident_quota": SEC_WIFI_INCIDENT_QUOTA,
                "other_reserved_non_wifi": SEC_OTHER_RESERVED_NON_WIFI,
                "wifi_incidents": len(self._wifi_hints()),
                "incidents_wifi_quota_dropped": self.counters[
                    "incidents_wifi_quota_dropped"
                ],
                "events_throttled": self.counters["events_throttled"],
            },
        }

    def _client_filter(self, client: str | None, admin: bool) -> str | None:
        if client is None:
            return None
        if client.startswith("cli_"):
            return client
        if not admin or self._module_key is None:
            return None  # a non-admin filters by pseudonym only
        return client_ref(client, self._module_key)

    def _timeline_view(
        self, entry: Mapping[str, Any], *, admin: bool, macs: Mapping[str, str] | None
    ) -> dict[str, Any]:
        view = {k: v for k, v in entry.items() if k != "client_ip"}
        view["linked"] = list(entry.get("linked", []))
        if admin and macs is not None:
            view["client"] = macs.get(entry.get("client_ref") or "") or _client_ip(
                entry.get("client_ip")
            )
        elif entry.get("has_client") and not entry.get("client_ref"):
            view["client_ref"] = MASK
        return view

    def _log_limited_routers(self) -> frozenset[str]:
        """Current routers whose log lines the receiver lost to a limit.

        Rate limits or the full buffer within the receiver's hold time
        (``RATE_LIMITED_HOLD_S``, review 3, #8); empty off the syslog path.
        """
        receiver = self.syslog
        if (
            receiver is None
            or not receiver.listening
            or self.settings.get("log_path") != LogPath.SYSLOG.value
        ):
            return frozenset()
        return receiver.limited_routers() & self._current_routers()

    def _detections(self) -> list[dict[str, Any]]:
        out = []
        rate_limited = bool(self._log_limited_routers())
        for det in self.detectors.detectors:
            results = [r for (d, _r), r in self._results.items() if d == det.id]
            available = [r for r in results if r.available]
            limitations = sorted({x for r in available for x in r.limitations})
            missing = sorted({m for r in results if not r.available for m in r.missing})
            reasons = sorted(
                {
                    st.reason
                    for per in self._statuses.values()
                    for s, st in per.items()
                    if s in det.sources and not st.usable
                }
            )
            if not results:
                availability, reason, missing = self._unevaluated(det)
            elif available and (limitations or len(available) < len(results)):
                availability, reason = (
                    DETECTION_LIMITED,
                    ",".join(limitations or reasons),
                )
            elif available:
                availability, reason = DETECTION_AVAILABLE, ""
            else:
                availability, reason = DETECTION_NOT_AVAILABLE, ",".join(reasons)
            if (
                rate_limited
                and availability != DETECTION_NOT_AVAILABLE
                and any(s in LOG_DATA_SOURCES for s in det.sources)
            ):
                # Lines are being lost: never "available" (review 3, #8).
                availability = DETECTION_LIMITED
                limitations = sorted({*limitations, REASON_RATE_LIMITED})
                reason = ",".join(
                    sorted({*filter(None, reason.split(",")), REASON_RATE_LIMITED})
                )
            if det.id.startswith("fw_"):
                unconfirmed = not FORMAT_CONFIRMED[FMT_FW4]
            elif det.id.startswith("dns_"):
                unconfirmed = not (
                    FORMAT_CONFIRMED[FMT_DNS_QUERY] and FORMAT_CONFIRMED[FMT_DNS_REPLY]
                )
            else:
                unconfirmed = False
            out.append(
                {
                    "id": det.id,
                    "description": det.describe(),
                    "availability": availability,
                    "reason": reason,
                    "missing": missing,
                    "limitations": limitations,
                    "learning": any(r.learning for r in available),
                    "format_unconfirmed": unconfirmed,
                }
            )
        return out

    def _unevaluated(self, det: Any) -> tuple[str, str, list[str]]:
        """Availability of a detector that has not run yet (from statuses)."""
        if not self._statuses:
            return DETECTION_NOT_AVAILABLE, "no_router", []
        missing: set[str] = set()
        reasons: set[str] = set()
        for per_router in self._statuses.values():
            status, lacking = check_sources(det.sources, per_router)
            if status is Availability.AVAILABLE:
                return DETECTION_AVAILABLE, "", []
            missing.update(lacking)
            reasons.update(per_router[s].reason for s in lacking if s in per_router)
        return DETECTION_NOT_AVAILABLE, ",".join(sorted(reasons)), sorted(missing)

    def _score(
        self,
        now: float,
        statuses: Mapping[str, Mapping[str, SourceStatus]],
        flat: Mapping[str, SourceStatus],
    ) -> dict[str, Any]:
        # A hint somebody has checked is no open point any more. A critical one
        # stays in the score until it is resolved.
        active = [
            i
            for i in self.incidents.values()
            if i["status"] == STATUS_OPEN
            or (
                i["status"] == STATUS_CONFIRMED
                and i["severity"] == Severity.CRITICAL.value
            )
        ]
        severities = [i["severity"] for i in active]
        severities += [sev for _type, sev in self._ni_open.values() if sev]
        suspicious, unrecognized = self.trust.score_counts(now, _DAY)
        values: dict[str, float | None] = {
            FACTOR_INCIDENTS: incident_load(severities),
            FACTOR_CONFIG: float(
                sum(
                    1
                    for n in self.drifts.values()
                    if n.critical and 0 <= now - n.ts <= _DAY
                )
            ),
            FACTOR_AUTH: float(
                sum(
                    1
                    for i in active
                    if i["detector"] == "wifi_auth_repeat"
                    and now - i["last_seen"] <= 3600
                )
            ),
            FACTOR_ACTIVITY: incident_load(
                i["severity"] for i in active if i["category"] in ("firewall", "dns")
            ),
            FACTOR_UNKNOWN: device_load(suspicious, unrecognized),
            FACTOR_SEGMENTATION: float(
                sum(1 for i in active if i["category"] == "vlan")
            ),
        }
        limitations = {
            factor: sorted(
                {
                    x
                    for (d, _r), r in self._results.items()
                    if d in detectors and r.available
                    for x in r.limitations
                }
            )
            for factor, detectors in _FACTOR_DETECTORS.items()
        }
        if self._log_limited_routers():
            # Log lines lost to a limit: the log factors are partial and the
            # coverage drops (review 3, #8).
            log_ids = {
                d.id
                for d in self.detectors.detectors
                if any(s in LOG_DATA_SOURCES for s in d.sources)
            }
            for factor, detectors in _FACTOR_DETECTORS.items():
                if log_ids.intersection(detectors):
                    limitations[factor] = sorted(
                        {*limitations[factor], REASON_RATE_LIMITED}
                    )
        result = compute_score(values, flat, limitations=limitations)
        out = result.to_dict()
        out["routers"] = len(statuses)
        out["unrecognized_recent"] = unrecognized
        return out

    def _log_path_view(
        self,
        now: float,
        statuses: Mapping[str, Mapping[str, SourceStatus]] | None = None,
    ) -> dict[str, Any]:
        """Setting, fleet status of the log sources, receiver counters.

        The status comes from the same fleet rule as the coverage list
        (``_fleet_flat``, 1.46.2), with "N of M routers" beside it, so both
        views always agree.
        """
        receiver = self.syslog
        statuses = statuses or {}
        flat = self._fleet_flat(statuses) if statuses else {}
        fleet = self._fleet_sources(statuses)
        out_status = []
        for source in (DataSource.FIREWALL_LOG, DataSource.DNS_QUERY_LOG):
            st = flat.get(source) or self._path_status(source, now)
            out_status.append({**st.to_dict(), **fleet[source.value]})
        return {
            "setting": self.settings.get("log_path"),
            "status": out_status,
            "receiver": receiver.status() if receiver is not None else None,
            "rate_limited_routers": len(self._log_limited_routers()),
            "dedup": self.deduper.stats().to_dict(),
        }

    # -- views of the HTTP routes (part 2) ------------------------------------------

    async def async_viewer(self, actor: Any) -> Any:
        """The actor for reading: verified by the core guard while on.

        Plain identities need a fresh verified admin user; without the core
        (or while off: nothing is bound then) the unverified actor is
        returned and the output stays pseudonymised.
        """
        if not self.active or self._binding.api is None:
            return actor
        try:
            return await self._binding.api.guard.async_verify_actor(actor)
        except Exception as err:  # noqa: BLE001 - unverified: pseudonyms
            _LOGGER.debug(
                "Security Center: viewer not verified (%s)", type(err).__name__
            )
            return actor

    def incident_detail(
        self, incident_id: str, *, actor: Any = None, now: float | None = None
    ) -> dict[str, Any] | None:
        """One own incident with its timeline entries; None if unknown."""
        inc = self.incidents.get(incident_id)
        if inc is None:
            return None
        admin = _is_admin(actor)
        macs = self._macs_by_ref() if admin else None
        when = self._now() if now is None else now
        return {
            "admin_view": admin,
            "incident": self._incident_view(inc, admin=admin, macs=macs),
            "timeline": [
                self._timeline_view(t, admin=admin, macs=macs)
                for t in reversed(self.timeline)
                if t.get("incident_id") == incident_id
            ][:200],
            "now": when,
        }

    def detections_view(self, now: float | None = None) -> dict[str, Any]:
        """Availability of every detection and of the log path (no identities)."""
        when = self._now() if now is None else now
        statuses = self._all_statuses(when)
        return {
            "enabled": self.enabled,
            "active": self.active,
            "detections": self._detections(),
            "sources": {
                rid: {s: st.to_dict() for s, st in sorted(per.items())}
                for rid, per in statuses.items()
            },
            "log_path": self._log_path_view(when, statuses),
        }

    def settings_view(self, *, admin: bool) -> dict[str, Any]:
        """Settings; for non-admins the subnet map and resolvers only as counts."""
        settings = dict(self.settings)
        settings["thresholds"] = dict(settings.get("thresholds") or {})
        zones = dict(settings.get("subnet_zones") or {})
        settings["subnet_zones"] = zones if admin else {}
        # resolver addresses only for admins, otherwise as a count
        settings["dns_resolvers"] = (
            list(settings.get("dns_resolvers") or []) if admin else []
        )
        if not admin:
            settings["syslog_host"] = None  # an address of Home Assistant
        detected = self._dhcp_dns()[0]
        receiver = self.syslog
        return {
            "settings": settings,
            "subnet_zone_count": len(zones),
            "dns_resolvers_detected": detected if admin else [],
            "dns_resolver_count": len(self._dns_policy().resolvers),
            "active": self.active,
            "can_edit": admin,
            "receiver": receiver.status() if receiver is not None else None,
        }

    # -- fleet sensors (part 2) -----------------------------------------------------

    def _publish(self, now: float) -> None:
        """Rebuild ``fleet_view`` and tell the sensors."""
        self.fleet_view = self._fleet_view(now) if self.active else None
        self._signal()

    def _signal(self) -> None:
        try:
            from homeassistant.helpers.dispatcher import async_dispatcher_send

            async_dispatcher_send(self.hass, SIGNAL_SECURITY_CENTER)
        except Exception as err:  # noqa: BLE001 - the sensors catch up later
            _LOGGER.debug("Security Center: no sensor update (%s)", type(err).__name__)

    def _sync_entities(self) -> None:
        """Create or remove the fleet sensors to match ``enabled``."""
        try:
            from .security_entities import async_sync_security_entities

            async_sync_security_entities(self.hass)
        except Exception as err:  # noqa: BLE001 - never fails a setup or action
            self._fail("sensor sync", err)

    def _fleet_view(self, now: float) -> dict[str, Any] | None:
        """Counts for the fleet sensors; None (unknown) before any router.

        A count whose source no router delivers is None, never 0: no data
        is not "nothing happened".
        """
        statuses = self._all_statuses(now)
        if not statuses:
            return None
        reason = self.not_ready_reason
        if reason is not None:
            # Not ready (review 3, #6): every value unknown, never 0.
            return {
                "ready": False,
                "not_ready_reason": reason,
                "score": None,
                "score_cap": None,
                "score_reason": f"not ready: {reason}",
                "coverage": None,
                "routers": len(statuses),
                "missing": [],
                "stale": [],
                "hints_active": None,
                "hints_critical": None,
                "unknown_devices": None,
                "device_counts": {},
                "firewall_events_1h": None,
                "wifi_auth_failures_1h": None,
            }

        def delivered(*sources: str) -> bool:
            return any(
                st.usable
                for per in statuses.values()
                for s, st in per.items()
                if s in sources
            )

        flat = self._fleet_flat(statuses)
        score = self._score(now, statuses, flat)
        active = [i for i in self.incidents.values() if i["status"] in _ACTIVE_STATUSES]
        # No usable source anywhere (coverage 0): the hint counts are not
        # known either (review 2, N1); "keine Daten", never 0.
        any_source = any(st.usable for per in statuses.values() for st in per.values())
        counts = self.trust.counts(now)
        unknown = sum(
            counts.get(s.value, 0)
            for s in (TrustState.NEW, TrustState.UNRECOGNIZED, TrustState.SUSPICIOUS)
        )
        return {
            "ready": True,
            "not_ready_reason": None,
            "score": score["score"],
            "score_cap": score.get("cap"),
            "score_reason": score.get("reason"),
            "coverage": score["coverage"],
            "routers": len(statuses),
            "missing": sorted(
                s
                for s, st in flat.items()
                if st.availability is Availability.NOT_AVAILABLE
            ),
            "stale": sorted(
                s for s, st in flat.items() if st.availability is Availability.STALE
            ),
            "hints_active": len(active) if any_source else None,
            "hints_critical": sum(
                1 for i in active if i["severity"] == Severity.CRITICAL.value
            )
            if any_source
            else None,
            "unknown_devices": unknown
            if delivered(DataSource.HOSTAPD_CLIENTS, DataSource.CLIENT_HISTORY)
            else None,
            "device_counts": counts,
            "firewall_events_1h": self._fw_events.total(
                self.syslog.now() if self.syslog is not None else now
            )
            if delivered(DataSource.FIREWALL_LOG)
            else None,
            "wifi_auth_failures_1h": self._auth_failures.total(now)
            if delivered(DataSource.WIFI_EVENTS)
            else None,
        }

    def diagnostics(self) -> dict[str, Any]:
        """Counts only (no identities)."""
        return {
            "enabled": self.enabled,
            "active": self.active,
            "loaded": self.loaded,
            "load_failed": self.load_failed,
            "entries": len(self._entries),
            "routers": len(self._seen),
            "incidents": len(self.incidents),
            "open_incidents": sum(
                1 for i in self.incidents.values() if i["status"] in _ACTIVE_STATUSES
            ),
            "timeline": len(self.timeline),
            "devices": len(self.trust),
            "baselines": len(self.baseline),
            "drifts": len(self.drifts),
            "detector_state": self.detectors.state_size(),
            "interface_zones": self.zones.stats(),
            "module_key": self._module_key is not None,
            "not_ready_reason": self.not_ready_reason,
            "log_incidents": len(self._class_hints(True)),
            "other_incidents": len(self._class_hints(False)),
            "wifi_incidents": len(self._wifi_hints()),
            "missed_device_hints": len(self._missed),
            "log_rate_limited_routers": len(self._log_limited_routers()),
            "events_registered": self._binding.events_ok,
            "last_save_bytes": self.last_save_bytes,
            "counters": dict(self.counters),
            "log_path": self.settings.get("log_path"),
            "syslog": (
                {
                    k: v
                    for k, v in self.syslog.status().items()
                    if k in ("listening", "reason", "port", "senders", "buffered")
                }
                | {
                    "stats": self.syslog.stats().to_dict(),
                    "footprint": self.syslog.footprint(),
                }
                if self.syslog is not None
                else None
            ),
            "dedup": self.deduper.stats().to_dict() | self.deduper.footprint(),
            "fleet_view": self.fleet_view is not None,
        }


def _incident_from_store(item: Any) -> dict[str, Any] | None:
    """A stored incident with checked types, else None."""
    if not isinstance(item, Mapping):
        return None
    inc_id = item.get("id")
    scope = item.get("scope")
    first = _num(item.get("first_seen"))
    last = _num(item.get("last_seen"))
    if (
        not isinstance(inc_id, str)
        or not inc_id.startswith(INCIDENT_PREFIX)
        or not isinstance(scope, str)
        or first is None
        or last is None
        or item.get("status") not in INCIDENT_STATUSES
    ):
        return None
    router = item.get("router_id")
    if router is not None and valid_router_id(router) is None:
        return None
    # Origin of the hint (review 3, #1); stores before it: by category
    # (firewall and DNS hints only ever came from log lines).
    from_logs = (
        item["from_logs"]
        if isinstance(item.get("from_logs"), bool)
        else str(item.get("category") or "") in _LOG_CATEGORIES
    )
    inc = {
        "id": inc_id[:64],
        "type": str(item.get("type") or "")[:96],
        "detector": str(item.get("detector") or "")[:64],
        "event_id": str(item.get("event_id") or "")[:96],
        "scope": scope[:400],
        "category": str(item.get("category") or "system")[:16],
        "severity": _severity(item.get("severity")).value,
        "assessment": str(item.get("assessment") or "noticeable")[:16],
        "status": item["status"],
        "router_id": router,
        "client_ref": item.get("client_ref")
        if isinstance(item.get("client_ref"), str)
        else None,
        "has_client": item.get("has_client") is True,
        "first_seen": first,
        "last_seen": last,
        "count": max(1, int(_num(item.get("count")) or 1)),
        "evidence": mask_identities(
            [str(x) for x in item.get("evidence", []) if isinstance(x, str)][:8]
        ),
        "linked_incident_ids": [
            str(x)[:96]
            for x in item.get("linked_incident_ids", [])
            if isinstance(x, str)
        ][:16],
        "drift_refs": [
            str(x)[:128] for x in item.get("drift_refs", []) if isinstance(x, str)
        ][:8],
        "correlation_id": item.get("correlation_id")
        if isinstance(item.get("correlation_id"), str)
        else None,
        "from_logs": from_logs,
        # Wi-Fi share of the other class (1.46.2); stores before it: by
        # category (Wi-Fi hints only ever came from the Wi-Fi detectors).
        "from_wifi": item["from_wifi"]
        if isinstance(item.get("from_wifi"), bool)
        else not from_logs and str(item.get("category") or "") == "wifi",
        "title": mask_identities(str(item.get("title") or "")),
        "hint": mask_identities(str(item.get("hint") or "")),
        "resolved_at": _num(item.get("resolved_at")),
        # Time of the last "seen again" entry (review 4, #2); older stores
        # have none.
        "seen_again_at": _num(item.get("seen_again_at")),
    }
    ip = _client_ip(item.get("client_ip"))
    if ip is not None:
        inc["client_ip"] = ip
    return inc


__all__ = [
    "DriftNote",
    "SecurityCenter",
    "SecurityCenterError",
    "async_get_security_center",
    "async_release_security_center",
    "async_setup_security_center",
    "default_settings",
    "merge_settings",
    "settings_from_store",
]
