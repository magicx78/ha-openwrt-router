"""Fleet-wide state across all OpenWrt router config entries.

Outage tracking: each coordinator reports its router as down (after
NOTIFICATION_FAILURE_THRESHOLD failed polls) or up. The tracker waits a short
settle window and then classifies the outage:

- every loaded router (at least two) is down for a connection/timeout-type
  reason → ONE ``lan_unreachable`` Repairs issue. Several routers failing at
  the same moment almost always points at the HA host or the LAN, not at
  each router individually;
- otherwise → one ``router_unreachable_<entry_id>`` issue per down router.

Both start and end are also fired as ``openwrt_router_outage_event``.
Auth errors are never bundled — they are a per-router credential problem.
Observers (the network intelligence engine) follow every start and end via
``add_listener`` and read the state with ``snapshot``; neither changes the
tracker's behaviour.

Channel plan: ``fleet_channel_plan`` gathers the radios and the 802.11s mesh
interfaces of all reachable routers from their last poll (no extra call) and
hands them to ``channel_suggest.fleet_plan``: mesh partners on one channel are
no conflict, and the conflicts of each band are counted as "at least m
unavoidable, so up to n-m avoidable" against a computed per-band suggestion
(display only, nothing is ever applied). ``ChannelPlanMonitor`` raises one
``channel_plan_conflict`` issue, counting the avoidable conflicts and listing
every pair of a band that has some, once a router saw itself in one on two
polls in a row.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import SOURCE_IGNORE, ConfigEntryState
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .channel_plan import (
    _BAND_LABELS,
    MeshIface,
    MeshPairs,
    PairEvidence,
    Radio,
    format_finding,
    mesh_ifaces_from_data,
    mesh_pairs,
    phy_of,
    radios_from_ap_interfaces,
    rf_downgraded,
)
from .channel_suggest import fleet_plan, format_move
from .client_stability import iface_band
from .const import (
    DOMAIN,
    ERROR_TYPE_AUTH,
    EVENT_OUTAGE,
    RADIO_KEY_BAND,
    RADIO_KEY_ENABLED,
    RADIO_KEY_MODE,
    RADIO_KEY_ROAMING,
    RADIO_KEY_SSID,
    is_switch_entry,
)
from .issues import (
    ISSUE_CHANNEL_PLAN_CONFLICT,
    ISSUE_CHANNEL_PLAN_UNPROVEN,
    ISSUE_LAN_UNREACHABLE,
    ISSUE_ROUTER_UNREACHABLE,
    async_clear_issue,
    async_raise_issue,
    router_unreachable_issue_id,
)
from .router_choice import RouterView, better_routers, router_choice
from .wifi_balance import balance_output
from .wifi_neighbours import NeighbourStore
from .wifi_neighbours import mutual as neighbour_mutual
from .wifi_neighbours import overview as neighbour_overview
from .wifi_tune import Step, tuning_output, tuning_steps

_LOGGER = logging.getLogger(__name__)

_DATA_KEY = f"{DOMAIN}_fleet_outage_tracker"
_CHANNEL_PLAN_KEY = f"{DOMAIN}_channel_plan_monitor"

# Added to the slowest poll interval before an outage is classified, so that
# staggered coordinators (poll offsets 0/20/40 s) all get a chance to report.
OUTAGE_SETTLE_SECONDS = 30

SCOPE_FLEET = "fleet"
SCOPE_ROUTER = "router"

# A router must see itself in a channel conflict on this many consecutive
# polls before the Repairs issue is raised (channel changes, DFS CAC).
CHANNEL_CONFLICT_POLLS = 2


@dataclass
class _Router:
    title: str
    interval: Callable[[], timedelta | None]


@dataclass
class _Outage:
    since: datetime
    error_type: str | None
    reported: bool = False  # per-router issue + "down" event already emitted


@dataclass(frozen=True)
class RouterOutage:
    """Read-only copy of one router's outage (``FleetOutageTracker.snapshot``)."""

    since: datetime
    error_type: str | None
    reported: bool


@dataclass(frozen=True)
class OutageView:
    """Read-only state of the tracker: the fleet outage start (None when
    there is none) and the routers past the failure threshold."""

    fleet_since: datetime | None
    down: Mapping[str, RouterOutage]


@callback
def async_get_outage_tracker(hass: HomeAssistant) -> FleetOutageTracker:
    """Return the per-HA-instance tracker, creating it on first use."""
    tracker = hass.data.get(_DATA_KEY)
    if tracker is None:
        tracker = hass.data[_DATA_KEY] = FleetOutageTracker(hass)
    return tracker


class FleetOutageTracker:
    """Bundle simultaneous router outages into a single Repairs issue."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._routers: dict[str, _Router] = {}
        self._down: dict[str, _Outage] = {}
        self._fleet_since: datetime | None = None
        self._cancel_eval: CALLBACK_TYPE | None = None
        self._listeners: list[Callable[[], None]] = []

    # ------------------------------------------------------------------
    # Coordinator / setup interface
    # ------------------------------------------------------------------

    @callback
    def register(
        self,
        entry_id: str,
        title: str,
        interval: Callable[[], timedelta | None],
    ) -> None:
        """Add a router; ``interval`` returns its current poll interval."""
        self._routers[entry_id] = _Router(title=title, interval=interval)

    @callback
    def unregister(self, entry_id: str) -> None:
        """Remove a router (entry unloaded) and drop its issues silently."""
        self._routers.pop(entry_id, None)
        outage = self._down.pop(entry_id, None)
        if outage is not None and outage.reported:
            async_clear_issue(self.hass, router_unreachable_issue_id(entry_id))
        if self._fleet_since is not None and not self._all_down():
            self._fleet_since = None
            async_clear_issue(self.hass, ISSUE_LAN_UNREACHABLE)
            if self._down:
                self._schedule_evaluation()
        if not self._down:
            self._cancel_pending()

    @callback
    def report_down(
        self, entry_id: str, error_type: str | None, since: datetime
    ) -> None:
        """Router crossed the failure threshold (called on every failed poll)."""
        if entry_id not in self._routers:
            return
        outage = self._down.get(entry_id)
        if outage is None:
            self._down[entry_id] = _Outage(since=since, error_type=error_type)
            self._schedule_evaluation()
            return
        outage.error_type = error_type

    @callback
    def report_up(self, entry_id: str) -> None:
        """Router answered a poll again."""
        outage = self._down.pop(entry_id, None)
        if outage is None:
            return
        now = dt_util.utcnow()
        if self._fleet_since is not None:
            self._end_fleet_outage(now)
            # Routers still down get a fresh settle window: staggered
            # recoveries after a LAN outage must not spawn N single issues.
            if self._down:
                self._schedule_evaluation()
        elif outage.reported:
            async_clear_issue(self.hass, router_unreachable_issue_id(entry_id))
            self._fire(
                SCOPE_ROUTER,
                "up",
                [entry_id],
                outage.since,
                now,
                outage.error_type,
            )
            _LOGGER.info("%s is reachable again", self._title(entry_id))
        if not self._down:
            self._cancel_pending()

    # ------------------------------------------------------------------
    # Observers (read-only; no behaviour change)
    # ------------------------------------------------------------------

    @callback
    def add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Call ``listener`` after every outage start and end (each
        ``openwrt_router_outage_event``); return the function that removes
        it. A failing listener is logged and never reaches the tracker."""
        self._listeners.append(listener)

        @callback
        def remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return remove

    def snapshot(self) -> OutageView:
        """Copy of the current outage state."""
        return OutageView(
            fleet_since=self._fleet_since,
            down={
                entry_id: RouterOutage(o.since, o.error_type, o.reported)
                for entry_id, o in self._down.items()
            },
        )

    # ------------------------------------------------------------------
    # Classification
    # ------------------------------------------------------------------

    def _all_down(self) -> bool:
        return (
            len(self._routers) >= 2
            and set(self._routers) <= set(self._down)
            and all(o.error_type != ERROR_TYPE_AUTH for o in self._down.values())
        )

    @callback
    def _schedule_evaluation(self) -> None:
        if self._cancel_eval is not None:
            return
        intervals = [
            iv.total_seconds()
            for r in self._routers.values()
            if (iv := r.interval()) is not None
        ]
        delay = max(intervals, default=0) + OUTAGE_SETTLE_SECONDS
        self._cancel_eval = async_call_later(self.hass, delay, self._evaluate)

    @callback
    def _cancel_pending(self) -> None:
        if self._cancel_eval is not None:
            self._cancel_eval()
            self._cancel_eval = None

    @callback
    def _evaluate(self, _now: datetime | None = None) -> None:
        self._cancel_eval = None
        if self._all_down():
            if self._fleet_since is None:
                self._start_fleet_outage()
            return
        for entry_id, outage in self._down.items():
            if outage.reported:
                continue
            outage.reported = True
            title = self._title(entry_id)
            async_raise_issue(
                self.hass,
                router_unreachable_issue_id(entry_id),
                ISSUE_ROUTER_UNREACHABLE,
                ir.IssueSeverity.WARNING,
                {
                    "router": title,
                    "since": _fmt(outage.since),
                    "error_type": outage.error_type or "unknown",
                },
            )
            self._fire(
                SCOPE_ROUTER, "down", [entry_id], outage.since, None, outage.error_type
            )
            _LOGGER.warning(
                "%s unreachable since %s (%s)",
                title,
                _fmt(outage.since),
                outage.error_type,
            )

    @callback
    def _start_fleet_outage(self) -> None:
        self._fleet_since = min(o.since for o in self._down.values())
        # Fold already raised single issues into the fleet issue.
        for entry_id, outage in self._down.items():
            if outage.reported:
                async_clear_issue(self.hass, router_unreachable_issue_id(entry_id))
                outage.reported = False
        entry_ids = sorted(self._down)
        titles = ", ".join(self._title(e) for e in entry_ids)
        async_raise_issue(
            self.hass,
            ISSUE_LAN_UNREACHABLE,
            ISSUE_LAN_UNREACHABLE,
            ir.IssueSeverity.ERROR,
            {
                "count": str(len(entry_ids)),
                "routers": titles,
                "since": _fmt(self._fleet_since),
            },
        )
        self._fire(
            SCOPE_FLEET,
            "down",
            entry_ids,
            self._fleet_since,
            None,
            self._fleet_error_type(),
        )
        _LOGGER.warning(
            "All %d OpenWrt routers unreachable since %s (%s) — likely a problem "
            "between Home Assistant and the LAN, not in the routers",
            len(entry_ids),
            _fmt(self._fleet_since),
            titles,
        )

    @callback
    def _end_fleet_outage(self, now: datetime) -> None:
        since = self._fleet_since
        if since is None:
            return
        self._fleet_since = None
        async_clear_issue(self.hass, ISSUE_LAN_UNREACHABLE)
        self._fire(SCOPE_FLEET, "up", sorted(self._routers), since, now, None)
        _LOGGER.info(
            "OpenWrt routers reachable again (LAN outage since %s)", _fmt(since)
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _fleet_error_type(self) -> str | None:
        types = {o.error_type for o in self._down.values()}
        return types.pop() if len(types) == 1 else "mixed"

    def _title(self, entry_id: str) -> str:
        router = self._routers.get(entry_id)
        return router.title if router else entry_id

    @callback
    def _fire(
        self,
        scope: str,
        state: str,
        entry_ids: list[str],
        since: datetime,
        until: datetime | None,
        error_type: str | None,
    ) -> None:
        payload: dict[str, Any] = {
            "scope": scope,
            "state": state,
            "entry_ids": entry_ids,
            "routers": [self._title(e) for e in entry_ids],
            "since": since.isoformat(),
            "duration_s": int((until - since).total_seconds()) if until else None,
            "error_type": error_type,
        }
        self.hass.bus.async_fire(EVENT_OUTAGE, payload)
        for listener in list(self._listeners):
            try:
                listener()
            except Exception:
                _LOGGER.exception("Outage observer failed")


def _fmt(ts: datetime) -> str:
    return dt_util.as_local(ts).strftime("%Y-%m-%d %H:%M")


# ----------------------------------------------------------------------
# Channel plan
# ----------------------------------------------------------------------


def radios_of(entry_id: str, title: str, coordinator: Any) -> list[Radio]:
    """Return the radios of one router; [] if its last poll failed."""
    if coordinator is None or not coordinator.last_update_success:
        return []
    data = coordinator.data
    if data is None:
        return []
    return radios_from_ap_interfaces(
        entry_id,
        title,
        getattr(data, "ap_interfaces", []),
        getattr(data, "sta_interfaces", []),
    )


@callback
def collect_radios(hass: HomeAssistant) -> list[Radio]:
    """Return one Radio per physical radio of every reachable loaded router.

    Routers whose last poll failed are skipped: their radio data is stale.
    """
    radios: list[Radio] = []
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        runtime = getattr(entry, "runtime_data", None)
        radios.extend(
            radios_of(
                entry.entry_id, entry.title, getattr(runtime, "coordinator", None)
            )
        )
    return radios


def mesh_ifaces_of(
    entry_id: str, coordinator: Any, radios: list[Radio]
) -> list[MeshIface]:
    """The 802.11s mesh interfaces of one router from its last poll.

    Only what the poll already holds (``mesh_peers``, ``wifi_radios``), no
    extra call; [] if the poll failed or the data is missing.
    """
    if coordinator is None or not coordinator.last_update_success:
        return []
    data = coordinator.data
    if data is None:
        return []
    return mesh_ifaces_from_data(
        entry_id,
        getattr(data, "mesh_peers", None),
        getattr(data, "wifi_radios", None),
        radios,
    )


# A shared title gets the end of the config entry id (random, not a MAC or an
# address); a longer end only if two entries still look alike.
_NAME_SUFFIX_LENGTHS = (4, 6, 8)


def channel_plan_names(sources: Iterable[tuple[str, str]]) -> dict[str, str]:
    """Display name per entry_id for the channel plan: unique across the fleet.

    Two routers of one title ("OpenWrt" is the factory default) would be
    one name in the issue, the sensors and the panel (review of PR #161);
    they become e.g. "OpenWrt #0A1B". A unique title stays as it is.
    """
    pairs = list(sources)
    by_title: dict[str, list[str]] = {}
    for entry_id, title in pairs:
        by_title.setdefault(title, []).append(entry_id)
    names = {entry_id: title for entry_id, title in pairs}
    # a made-up name must not be any router's real title either
    taken = set(by_title)
    for title, ids in by_title.items():
        if len(ids) < 2:
            continue
        for n in (*_NAME_SUFFIX_LENGTHS, max(len(i) for i in ids)):
            made = {i: f"{title} #{i[-n:]}" for i in ids}
            if len(set(made.values())) == len(ids) and not taken & set(made.values()):
                break
        names.update(made)
        taken |= set(made.values())
    return names


def _plan_sources(
    hass: HomeAssistant, own: tuple[str, str, Any] | None = None
) -> list[tuple[str, str, Any]]:
    """(entry_id, display name, coordinator) of every loaded router."""
    sources: list[tuple[str, str, Any]] = []
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        runtime = getattr(entry, "runtime_data", None)
        sources.append(
            (entry.entry_id, entry.title, getattr(runtime, "coordinator", None))
        )
    if own is not None:
        sources = [s for s in sources if s[0] != own[0]] + [own]
    names = channel_plan_names((s[0], s[1]) for s in sources)
    return [(eid, names[eid], coordinator) for eid, _title, coordinator in sources]


@callback
def channel_plan_name(hass: HomeAssistant, own: tuple[str, str, Any]) -> str:
    """The display name of one router in the fleet channel plan."""
    return next(name for eid, name, _c in _plan_sources(hass, own) if eid == own[0])


@callback
def fleet_channel_plan(
    hass: HomeAssistant,
    *,
    own: tuple[str, str, Any] | None = None,
    exclude: str | None = None,
) -> dict[str, Any]:
    """Channel plan of the fleet: findings, counts, suggestions (1.59.12).

    One evaluation for the Repairs issue, the sensors and the panel, so
    their numbers match. ``own`` = (entry_id, title, coordinator) adds a
    router that is not LOADED yet (sensor during setup); ``exclude`` leaves
    a router out (entry unloading). Display only: nothing here talks to a
    router or changes a channel.
    """
    radios, mesh = _fleet_radios(hass, own=own, exclude=exclude)
    return fleet_plan(
        radios,
        mesh_pairs=mesh,
        rf=rf_pair_evidence(hass),
        allowed=rf_allowed_channels(hass, radios),
    )


def _fleet_radios(
    hass: HomeAssistant,
    *,
    own: tuple[str, str, Any] | None = None,
    exclude: str | None = None,
) -> tuple[list[Radio], MeshPairs]:
    """The radios of every loaded router and the proven mesh pairs."""
    radios: list[Radio] = []
    ifaces: list[MeshIface] = []
    for entry_id, title, coordinator in _plan_sources(hass, own):
        if entry_id == exclude:
            continue
        mine = radios_of(entry_id, title, coordinator)
        radios.extend(mine)
        ifaces.extend(mesh_ifaces_of(entry_id, coordinator, mine))
    return radios, mesh_pairs(ifaces, radios)


@callback
def fleet_mesh_pairs(hass: HomeAssistant) -> MeshPairs:
    """The proven mesh pairs of the fleet, as the channel plan uses them."""
    return _fleet_radios(hass)[1]


_NEIGHBOURS_KEY = f"{DOMAIN}_wifi_neighbours"


@callback
def async_get_neighbour_store(hass: HomeAssistant) -> NeighbourStore:
    """The per-HA-instance neighbour store (memory only), created on first use."""
    store = hass.data.get(_NEIGHBOURS_KEY)
    if store is None:
        store = hass.data[_NEIGHBOURS_KEY] = NeighbourStore()
    return store


def _tuning_inputs(
    hass: HomeAssistant, now: float
) -> tuple[dict[str, Any], list[Radio], dict[str, Any]]:
    """Plan, radios and the keyword arguments of :func:`wifi_tune.tuning_steps`."""
    from .net_engine import async_get_engine
    from .wifi_tune_engine import narrow_allowed

    radios, mesh = _fleet_radios(hass)
    rf = rf_pair_evidence(hass)
    plan = fleet_plan(
        radios, mesh_pairs=mesh, rf=rf, allowed=rf_allowed_channels(hass, radios)
    )
    engine = async_get_engine(hass)
    held = {r.entry_id for r in radios if engine and engine.in_maintenance(r.entry_id)}
    return (
        plan,
        radios,
        {
            "mesh_pairs": mesh,
            "rf": rf,
            "neighbours": async_get_neighbour_store(hass).fresh(now),
            "held": held,
            "narrow": narrow_allowed(hass),
        },
    )


@callback
def wifi_tuning_steps(hass: HomeAssistant, now: float | None = None) -> list[Step]:
    """The steps the panel shows, as objects (for the automatic run)."""
    plan, radios, kwargs = _tuning_inputs(hass, time.time() if now is None else now)
    return tuning_steps(plan, radios, **kwargs)


@callback
def fleet_complete(hass: HomeAssistant) -> bool:
    """True when every loaded router answered its last poll.

    A router that does not answer is missing in the plan: its channels
    would look free. The automatic run does nothing then.
    """
    seen = False
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.disabled_by is not None or entry.source == SOURCE_IGNORE:
            continue
        if is_switch_entry(entry):
            continue
        coordinator = getattr(getattr(entry, "runtime_data", None), "coordinator", None)
        if (
            entry.state is not ConfigEntryState.LOADED
            or coordinator is None
            or not coordinator.last_update_success
        ):
            return False
        seen = True
    return seen


def fleet_loaded(hass: HomeAssistant) -> bool:
    """True when at least one router is loaded (answering or not)."""
    return any(
        entry.state is ConfigEntryState.LOADED and not is_switch_entry(entry)
        for entry in hass.config_entries.async_entries(DOMAIN)
    )


@callback
def wifi_tuning_output(hass: HomeAssistant, now: float | None = None) -> dict[str, Any]:
    """The panel answer of the fleet Wi-Fi tuning (route ``tuning``).

    The channel plan's evaluation (same numbers as the Repairs issue) turned
    into ordered, classified steps (:mod:`wifi_tune`), with the neighbour
    networks of the last scans. Router names are the entries' titles; no
    MAC, no address, no SSID. ``automation`` is the state of the automatic
    channel choice (:mod:`wifi_tune_engine`).
    Display only: nothing here talks to a router.
    """
    now = time.time() if now is None else now
    plan, radios, kwargs = _tuning_inputs(hass, now)
    store = async_get_neighbour_store(hass)
    out = tuning_output(plan, radios, **kwargs)
    out["neighbours"] = neighbour_overview(store, radios, now)
    txpower: dict[tuple[str, str], Any] = {}
    usteer: dict[str, tuple[str, Any]] = {}
    networks: dict[str, list[tuple[str, Any]]] = {}
    with_radio = {r.entry_id for r in radios}
    for entry_id, title, coordinator in _plan_sources(hass):
        data = getattr(coordinator, "data", None)
        if data is None or entry_id not in with_radio:
            continue
        for iface in getattr(data, "ap_interfaces", None) or []:
            ifname = str(iface.get("ifname") or "")
            phy = str(iface.get("phy") or phy_of(ifname))
            if phy and iface.get("txpower") is not None:
                txpower.setdefault((entry_id, phy), iface.get("txpower"))
        for ap in getattr(data, "wifi_radios", None) or []:
            if ap.get(RADIO_KEY_ENABLED) and isinstance(
                ap.get(RADIO_KEY_ROAMING), Mapping
            ):
                networks.setdefault(str(ap.get(RADIO_KEY_SSID)), []).append(
                    (title, ap[RADIO_KEY_ROAMING])
                )
        stability = getattr(data, "client_stability", None)
        status = stability.get("usteer") if isinstance(stability, Mapping) else None
        usteer[entry_id] = (title, status)
    out.update(
        balance_output(
            plan,
            radios,
            txpower=txpower,
            usteer=usteer,
            networks=networks,
            mutual=lambda a, b: neighbour_mutual(store, a, b, now),
        )
    )
    from .wifi_tune_engine import automation_status

    out["automation"] = automation_status(hass)
    return out


_AP_MODES = frozenset({"", "ap", "master"})


@callback
def roaming_check_results(hass: HomeAssistant) -> list[dict[str, Any]]:
    """The roaming check of every network two or more routers send.

    From the Wi-Fi config and the steering status of the last polls
    (:mod:`roaming_check`); no router call. The results carry network names
    and entry ids: :func:`roaming_check_output` is the panel answer.
    """
    from .roaming_check import Sender, check_networks

    networks: dict[str, list[Sender]] = {}
    usteer: dict[str, Any] = {}
    for entry_id, title, coordinator in _plan_sources(hass):
        data = getattr(coordinator, "data", None)
        if data is None or not coordinator.last_update_success:
            continue
        stability = getattr(data, "client_stability", None)
        usteer[entry_id] = (
            stability.get("usteer") if isinstance(stability, Mapping) else None
        )
        for ap in getattr(data, "wifi_radios", None) or []:
            ssid = str(ap.get(RADIO_KEY_SSID) or "")
            mode = str(ap.get(RADIO_KEY_MODE) or "").lower()
            if not ssid or not ap.get(RADIO_KEY_ENABLED) or mode not in _AP_MODES:
                continue
            flags = ap.get(RADIO_KEY_ROAMING)
            networks.setdefault(ssid, []).append(
                Sender(
                    entry_id=entry_id,
                    router=title,
                    band=str(ap.get(RADIO_KEY_BAND) or ""),
                    flags=flags if isinstance(flags, Mapping) else None,
                )
            )
    return check_networks(networks, usteer)


@callback
def roaming_check_output(hass: HomeAssistant, *, names: bool) -> dict[str, Any]:
    """The panel answer of the roaming check; network names only for admins."""
    from .roaming_check import public

    return public(roaming_check_results(hass), names=names)


@callback
def roaming_faults(hass: HomeAssistant) -> dict[str, bool]:
    """Entry id -> a roaming setting of the router does not fit (Self-Healing)."""
    from .roaming_check import faults

    return faults(roaming_check_results(hass))


def _choice_views(
    hass: HomeAssistant,
) -> tuple[list[RouterView], dict[str, str | None], dict[str, str | None]]:
    """What the last polls said per router, and vendor and host name per MAC."""
    from .oui import lookup_vendor

    views: list[RouterView] = []
    vendors: dict[str, str | None] = {}
    hosts: dict[str, str | None] = {}
    for entry_id, title, coordinator in _plan_sources(hass):
        data = getattr(coordinator, "data", None)
        if data is None or not coordinator.last_update_success:
            continue
        entry = hass.config_entries.async_get_entry(entry_id)
        stability = getattr(data, "client_stability", None) or {}
        clients = getattr(data, "clients", None) or []
        hints: dict[str, bool] = {}
        for ap in getattr(data, "wifi_radios", None) or []:
            flags = ap.get(RADIO_KEY_ROAMING)
            if ap.get(RADIO_KEY_ENABLED) and isinstance(flags, Mapping):
                ssid = str(ap.get(RADIO_KEY_SSID))
                hints[ssid] = hints.get(ssid, True) and flags.get("v") is True
        for client in clients:
            mac = str(client.get("mac") or "").upper()
            hosts[mac] = hosts.get(mac) or client.get("hostname") or None
            vendors.setdefault(mac, lookup_vendor(mac))
        views.append(
            RouterView(
                entry_id=entry_id,
                name=title,
                host=(getattr(entry, "data", None) or {}).get("host"),
                steering=stability.get("usteer"),
                interfaces={
                    str(iface["ifname"]): (iface_band(iface), iface.get("ssid") or None)
                    for iface in getattr(data, "ap_interfaces", None) or []
                    if iface.get("ifname")
                },
                clients=clients,
                heard=coordinator.usteer_heard,
                sticky=frozenset(c["mac"] for c in stability.get("sticky") or ()),
                weak=frozenset(c["mac"] for c in stability.get("weak") or ()),
                sign_ins={
                    mac: int(c.get("associations_24h", 0))
                    for mac, c in (stability.get("clients") or {}).items()
                },
                hints=hints,
            )
        )
    return views, vendors, hosts


@callback
def better_router_names(hass: HomeAssistant) -> dict[str, str]:
    """MAC -> name of a router that hears the device clearly better now."""
    return better_routers(_choice_views(hass)[0])


@callback
def router_choice_output(hass: HomeAssistant) -> dict[str, Any]:
    """The panel answer "which device is not on its best router".

    Only what the last polls said (:mod:`router_choice`); no router call. A
    device is named like everywhere else (own name, host name, the name it
    tells the home network, manufacturer)
    and carries the last two groups of its MAC, never the whole address.
    """
    from .device_names import names_by_ip
    from .device_records import async_get_device_records

    views, vendors, hosts = _choice_views(hass)
    records = async_get_device_records(hass)
    leases = fleet_client_names(hass)
    by_ip = names_by_ip(hass)
    names = {
        mac: name
        for mac in vendors
        if (
            name := (records.name_of(mac) if records else None)
            or leases.get(mac, (None, None))[0]
            or hosts.get(mac)
            or by_ip.get(leases.get(mac, (None, None))[1] or "")
            or vendors[mac]
        )
    }
    return router_choice(views, names=names)


# Keys a finding keeps in the panel answer (no entry ids, no RF evidence).
_PANEL_FINDING_KEYS = ("type", "band", "radios", "band_at_minimum", "in_suggestion")


@callback
def channel_plan_output(hass: HomeAssistant) -> dict[str, Any]:
    """The panel answer of the fleet channel plan (route ``channel_plan``).

    The numbers are those of the Repairs issue (same evaluation). Router
    names are the entries' titles, as in the sensor attributes; no MAC, no
    address, no SSID. ``rf_downgraded`` marks a pair WiFi RF measured
    harmless (its evidence itself stays in the RF routes).
    """
    plan = fleet_channel_plan(hass)
    findings = [
        {
            **{k: f[k] for k in _PANEL_FINDING_KEYS if k in f},
            "rf_downgraded": rf_downgraded(f),
        }
        for f in plan["findings"]
    ]
    return {
        "conflicts": plan["conflicts"],
        "avoidable": plan["avoidable"],
        "unavoidable": plan["unavoidable"],
        "bands": plan["bands"],
        "findings": findings,
        "mesh_pairs": plan["mesh_pairs"],
        "measured": False,
        "neighbours": False,
    }


def _lines(items: Iterable[str]) -> str:
    """Issue placeholder lines ("- …"), "–" when there is none."""
    out = "\n".join(f"- {item}" for item in items)
    return out or "–"


@callback
def rf_pair_evidence(hass: HomeAssistant) -> PairEvidence | None:
    """WiFi RF evidence for channel plan pairs; None while RF is off.

    Release 1.48.0, part 2 (``rf_bridge``). Off, or on any error, the
    channel plan runs exactly as before (no evidence, no downgrade).
    """
    try:
        from .rf_bridge import channel_plan_evidence_of

        return channel_plan_evidence_of(hass)
    except Exception as err:  # noqa: BLE001 - the plan works without RF
        _LOGGER.debug("Wi-Fi channel plan: no RF evidence (%s)", type(err).__name__)
        return None


@callback
def rf_allowed_channels(
    hass: HomeAssistant, radios: list[Radio]
) -> dict[tuple[str, str, str], frozenset[int]]:
    """The channels each radio reported as allowed; empty while RF is off.

    From WiFi RF's memory (``rf_bridge.allowed_channels``), no router call. A
    radio that is missing here keeps the usual channel list ("not verified").
    """
    try:
        from .rf_bridge import allowed_channels

        return allowed_channels(hass, radios)
    except Exception as err:  # noqa: BLE001 - the plan works without RF
        _LOGGER.debug("Wi-Fi channel plan: no channel lists (%s)", type(err).__name__)
        return {}


@callback
def dhcp_context(
    hass: HomeAssistant,
) -> tuple[frozenset[str], frozenset[str], frozenset[str]] | None:
    """Return upper-case MACs (with lease, in an ARP table, static host).

    Over all loaded routers. None (status unknown) when no router reports
    any lease, or when a router serving a DHCP pool is unreachable or reports
    no leases: its lease table is then stale or unreadable, and a missing
    lease would be a false alarm.
    """
    leases: set[str] = set()
    arp: set[str] = set()
    static: set[str] = set()
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        runtime = getattr(entry, "runtime_data", None)
        coordinator = getattr(runtime, "coordinator", None)
        data = getattr(coordinator, "data", None)
        if data is None:
            continue
        if getattr(data, "dhcp_pools", None) and (
            not coordinator.last_update_success
            or not getattr(data, "dhcp_leases", None)
        ):
            return None
        leases.update(
            str(m).upper() for m in (getattr(data, "dhcp_leases", None) or {})
        )
        arp.update(str(m).upper() for m in (getattr(data, "arp_table", None) or {}))
        static.update(getattr(data, "dhcp_static_macs", None) or ())
    if not leases:
        return None
    return frozenset(leases), frozenset(arp), frozenset(static)


@callback
def fleet_client_names(
    hass: HomeAssistant,
) -> dict[str, tuple[str | None, str | None]]:
    """Upper-case MAC -> (host name, IP) over all loaded routers.

    Only the router that serves DHCP knows both: a client at an access point
    has neither in that access point's own client list. Leases come first, an
    ARP table only adds an address.
    """
    found: dict[str, tuple[str | None, str | None]] = {}
    tables: list[Mapping[str, Any]] = []
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        coordinator = getattr(getattr(entry, "runtime_data", None), "coordinator", None)
        data = getattr(coordinator, "data", None)
        leases = getattr(data, "dhcp_leases", None)
        for mac, lease in (leases if isinstance(leases, dict) else {}).items():
            if isinstance(lease, dict):
                host, ip = found.get(str(mac).upper(), (None, None))
                found[str(mac).upper()] = (
                    host or lease.get("hostname") or None,
                    ip or lease.get("ip") or None,
                )
        arp = getattr(data, "arp_table", None)
        if isinstance(arp, dict):
            tables.append(arp)
    for table in tables:
        for mac, address in table.items():
            host, ip = found.get(str(mac).upper(), (None, None))
            found[str(mac).upper()] = (host, ip or address or None)
    return found


@callback
def usteer_node_info(hass: HomeAssistant) -> dict[str, tuple[str | None, str | None]]:
    """Map usteer remote node names (``<host>#hostapd.<ifname>``) to (band, ssid).

    Built from the configured host and AP interfaces of every loaded router;
    a router configured by hostname instead of IP simply stays unknown.
    """
    info: dict[str, tuple[str | None, str | None]] = {}
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        host = (getattr(entry, "data", None) or {}).get("host")
        runtime = getattr(entry, "runtime_data", None)
        data = getattr(getattr(runtime, "coordinator", None), "data", None)
        if not host or data is None:
            continue
        for iface in getattr(data, "ap_interfaces", None) or []:
            if isinstance(iface, dict) and iface.get("ifname"):
                info[f"{host}#hostapd.{iface['ifname']}"] = (
                    iface_band(iface),
                    iface.get("ssid") or None,
                )
    return info


@callback
def client_counts(hass: HomeAssistant, mac: str) -> dict[str, int] | None:
    """Sum a client's 24 h associations/reconnects over all routers."""
    mac = mac.upper()
    total: dict[str, int] | None = None
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        runtime = getattr(entry, "runtime_data", None)
        data = getattr(getattr(runtime, "coordinator", None), "data", None)
        stability = getattr(data, "client_stability", None) or {}
        counts = (stability.get("clients") or {}).get(mac)
        if not counts:
            continue
        if total is None:
            total = {"associations_24h": 0, "reconnects_24h": 0}
        for key in total:
            total[key] += int(counts.get(key, 0))
    return total


@callback
def async_get_channel_plan_monitor(hass: HomeAssistant) -> ChannelPlanMonitor:
    """Return the per-HA-instance channel plan monitor, creating it on first use."""
    monitor = hass.data.get(_CHANNEL_PLAN_KEY)
    if monitor is None:
        monitor = hass.data[_CHANNEL_PLAN_KEY] = ChannelPlanMonitor(hass)
    return monitor


class ChannelPlanMonitor:
    """Raise one Repairs issue for avoidable channel conflicts of all routers.

    ``evaluate`` runs after every coordinator update of a router (listener
    wired in __init__). DFS findings never count as a conflict, nor do the
    pairs of a proven 802.11s mesh link. Since 1.59.12 the issue counts the
    avoidable conflicts only: a band already at its minimum (for example
    seven radios on three 2.4 GHz channels) is information, shown in the
    sensors and the panel (:func:`fleet_channel_plan`). A failed poll changes
    nothing; a raised issue is only cleared after CHANNEL_CONFLICT_POLLS
    evaluations without avoidable conflicts in a row, so one partial poll
    without radio data does not drop (and re-raise) it.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._streak: dict[str, int] = {}
        self._clean_streak = 0
        self._summary: str | None = None  # findings text of the raised issue

    @callback
    def evaluate(self, entry_id: str, coordinator: Any = None) -> None:
        """Re-check the fleet after ``entry_id`` finished a poll."""
        if coordinator is not None and not coordinator.last_update_success:
            return
        conflicts, plan = self._conflicts()
        if not conflicts:
            self._streak.clear()
            self._clean_streak += 1
            if self._clean_streak >= CHANNEL_CONFLICT_POLLS:
                self._clear()
            return
        self._clean_streak = 0
        involved = any(entry_id in f["entry_ids"] for f in conflicts)
        self._streak[entry_id] = self._streak.get(entry_id, 0) + 1 if involved else 0
        if self._summary is None and (
            max(self._streak.values(), default=0) < CHANNEL_CONFLICT_POLLS
        ):
            return
        self._raise(conflicts, plan)

    @callback
    def unregister(self, entry_id: str) -> None:
        """Forget a router (entry unloaded) and re-check a raised issue."""
        self._streak.clear()
        self._clean_streak = 0
        if self._summary is None:
            return
        conflicts, plan = self._conflicts(exclude=entry_id)
        if conflicts:
            self._raise(conflicts, plan)
        else:
            self._clear()

    def _conflicts(
        self, exclude: str | None = None
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """(all conflicts of the bands with avoidable ones, the whole plan).

        All pairs of such a band are AFFECTED; which of them are the
        avoidable ones is not defined (1.59.13), the suggestion shows what
        it resolves and adds. WiFi RF on: a pair measured harmless is info
        only (rf_downgraded); RF off, rf_pair_evidence is None: as before.
        """
        plan = fleet_channel_plan(self.hass, exclude=exclude)
        if not plan["avoidable"]:
            return [], plan
        bands = {b["band"] for b in plan["bands"] if b["avoidable"]}
        return [
            f for f in plan["findings"] if f["band"] in bands and "band_at_minimum" in f
        ], plan

    @callback
    def _raise(self, conflicts: list[dict[str, Any]], plan: dict[str, Any]) -> None:
        avoidable, unavoidable = plan["avoidable"], plan["unavoidable"]
        total = plan["conflicts"]
        bands = [b for b in plan["bands"] if b["avoidable"]]
        # No proven minimum in a band of the issue (search budget, or 6 GHz
        # without a search): no "at least 0 remain" (review of PR #161).
        unproven = ", ".join(
            f"{_BAND_LABELS.get(b['band'], b['band'])} ({b['minimum_unknown']})"
            for b in bands
            if b.get("minimum_unknown")
        )
        # "leaves {left} of them" refers to {total} of the whole fleet: every
        # band with conflicts counts, as in the panel (review of PR #161)
        left = sum(b["left"] for b in plan["bands"] if b["conflicts"])
        placeholders = {
            "total": str(total),
            "findings": _lines(format_finding(f) for f in conflicts),
            "suggestion": _lines(
                format_move(b["band"], move)
                for b in bands
                for move in (b["suggestion"] or {}).get("radios", [])
                if move.get("changed")
            ),
            "resolved": _lines(
                format_finding(f) for b in bands for f in b.get("resolved", [])
            ),
            "added": _lines(
                format_finding(f) for b in bands for f in b.get("added", [])
            ),
        }
        if unproven:
            key = ISSUE_CHANNEL_PLAN_UNPROVEN
            placeholders |= {"unproven": unproven, "left": str(left)}
        else:
            key = ISSUE_CHANNEL_PLAN_CONFLICT
            placeholders |= {"count": str(avoidable), "unavoidable": str(unavoidable)}
        summary = "\n".join(
            f"{k}={v}" for k, v in sorted({**placeholders, "key": key}.items())
        )
        if summary == self._summary:
            return
        first = self._summary is None
        self._summary = summary
        async_raise_issue(
            self.hass,
            ISSUE_CHANNEL_PLAN_CONFLICT,
            key,
            ir.IssueSeverity.WARNING,
            placeholders,
        )
        if first and unproven:
            _LOGGER.warning(
                "Wi-Fi channel plan: %d conflict(s) across OpenWrt routers;"
                " minimum not computed for %s, the best suggestion found leaves %d",
                total,
                unproven,
                left,
            )
        elif first:
            # 1.59.13: says what it counts (1.59.12: "2 conflict(s)" for 11)
            _LOGGER.warning(
                "Wi-Fi channel plan: %d avoidable of %d conflict(s) across"
                " OpenWrt routers (at least %d remain with the usual channel list)",
                avoidable,
                total,
                unavoidable,
            )

    @callback
    def _clear(self) -> None:
        if self._summary is None:
            return
        self._summary = None
        async_clear_issue(self.hass, ISSUE_CHANNEL_PLAN_CONFLICT)
        _LOGGER.info("Wi-Fi channel plan: conflicts resolved")
