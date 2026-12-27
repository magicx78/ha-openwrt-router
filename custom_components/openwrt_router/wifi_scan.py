"""Neighbour scan of the fleet, started by an administrator (1.62.0).

Developer document: ``docs/wifi-tuning.md``. A scan is not a read: the radio
may leave its channel for a moment. So

* nothing here runs on its own: only the admin route starts a scan;
* :func:`rf_scan_policy.decide_scan` decides per radio, strictly: never a
  radio that carries an uplink or a proven mesh link, never a 5 GHz radio on
  a radar channel (its channel check state is not known), at most once an
  hour per radio and one radio per router at a time with a pause between;
* one scan at a time in the whole fleet, in a background task;
* the answer is reduced at once to channel and signal of foreign networks
  (:func:`wifi_neighbours.reduce_scan`): no name and no MAC address of a
  neighbour is kept or logged. While the Security Center runs, a foreign
  station that sends one of the *own* network names is reported to it; it
  keeps only a keyed mark of that station.

A radio whose router says it cannot scan (many drivers refuse a scan on a
sending access point) is marked and not tried again until Home Assistant
restarts; a timeout only counts for the rate limit.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Iterable
from typing import Any, Final

from homeassistant.core import HomeAssistant, callback

from .api import RfReadError, async_rf_scan
from .channel_plan import BAND_5, Radio, is_dfs, phy_of
from .const import (
    DOMAIN,
    RADIO_KEY_BSSID,
    RADIO_KEY_IFNAME,
    RADIO_KEY_PHY,
    RADIO_KEY_SSID,
    is_switch_entry,
)
from .fleet import _fleet_radios, async_get_neighbour_store
from .rf_models import CapabilityState
from .rf_scan_policy import (
    ScanPolicy,
    ScanReason,
    ScanRequest,
    ScanState,
    decide_scan,
)
from .security_center import async_get_security_center
from .wifi_neighbours import (
    NeighbourStore,
    foreign_with_own_name,
    own_index,
    own_marks,
    reduce_own,
    reduce_scan,
)

_LOGGER = logging.getLogger(__name__)

_STATUS_KEY: Final = f"{DOMAIN}_wifi_scan_status"
MAX_ROUNDS: Final = 4
REASON_NO_INTERFACE: Final = "no_interface"
REASON_FAILED_BEFORE: Final = "failed_before"
REASON_ROUNDS: Final = "not_reached"

Scan = Callable[[Any, str], Awaitable[list[Any]]]


def _sources(hass: HomeAssistant) -> dict[str, Any]:
    return {
        e.entry_id: e.runtime_data
        for e in hass.config_entries.async_loaded_entries(DOMAIN)
        if getattr(e, "runtime_data", None) is not None
    }


def _ap_ifaces(runtime: Any) -> list[dict[str, Any]]:
    data = getattr(getattr(runtime, "coordinator", None), "data", None)
    return list(getattr(data, "ap_interfaces", None) or [])


def _device(runtime: Any, radio: Radio) -> str | None:
    """The kernel interface of an access point on ``radio``."""
    for iface in _ap_ifaces(runtime):
        ifname = str(iface.get(RADIO_KEY_IFNAME) or "")
        if ifname and str(iface.get(RADIO_KEY_PHY) or phy_of(ifname)) == radio.phy:
            return ifname
    return None


def _unaddressed(ifaces: list[dict[str, Any]]) -> bool:
    """True if an access point of this router does not report its address."""
    return any(
        iface.get(RADIO_KEY_SSID) and not own_marks([iface.get(RADIO_KEY_BSSID)])
        for iface in ifaces
    )


def _names(ifaces: Iterable[dict[str, Any]]) -> frozenset[str]:
    found = (iface.get(RADIO_KEY_SSID) for iface in ifaces)
    return frozenset(name for name in found if isinstance(name, str) and name)


def _own_names(hass: HomeAssistant, sources: dict[str, Any]) -> frozenset[str]:
    """The fleet's network names; empty while a router's own list is missing
    or has no addresses (its access points would look like foreign ones)."""
    names: set[str] = set()
    for entry in hass.config_entries.async_entries(DOMAIN):
        if is_switch_entry(entry) or entry.disabled_by is not None:
            continue
        runtime = sources.get(entry.entry_id)
        coordinator = getattr(runtime, "coordinator", None)
        if getattr(coordinator, "last_update_success", False) is not True:
            return frozenset()
        ifaces = _ap_ifaces(runtime)
        if _unaddressed(ifaces):
            return frozenset()
        names |= _names(ifaces)
    return frozenset(names)


def _decide(
    radio: Radio, mesh_keys: frozenset[Any], store: NeighbourStore, now: float
) -> ScanReason:
    uplink = radio.backhaul or radio.key in mesh_keys
    radar = radio.band == BAND_5 and is_dfs(radio.subchannels())
    mine = {k[1]: t for k, t in store.at.items() if k[0] == radio.entry_id}
    return decide_scan(
        ScanRequest(radio.phy, now, manual=True, is_admin=True),
        capability=CapabilityState.NO_DATA,
        uplink=uplink,
        cac_active=None if radar else False,
        state=ScanState(mine, None),
        policy=ScanPolicy(),
    ).reason


@callback
def scan_status(hass: HomeAssistant) -> dict[str, Any]:
    """Whether a scan runs and what the last one did per radio (codes only)."""
    status = hass.data.get(_STATUS_KEY) or {}
    return {
        "running": status.get("running") is True,
        "started_at": status.get("started_at"),
        "radios": list(status.get("radios", [])),
    }


@callback
def async_start_scan(hass: HomeAssistant, *, is_admin: bool) -> dict[str, Any]:
    """Start one fleet scan in the background; a running one is kept."""
    if is_admin is not True:
        return {"started": False, "reason": ScanReason.NOT_ADMIN.value}
    status = hass.data.setdefault(_STATUS_KEY, {})
    if status.get("running") is True:
        return {"started": False, "reason": "already_running"}
    status.update(running=True, started_at=time.time(), radios=[])
    hass.async_create_background_task(
        _async_guarded(hass, status), name="openwrt_router Wi-Fi neighbour scan"
    )
    return {"started": True, "reason": None}


async def _async_guarded(hass: HomeAssistant, status: dict[str, Any]) -> None:
    try:
        status["radios"] = await async_scan_fleet(hass)
    except Exception as err:  # noqa: BLE001 - a scan must never take HA down
        _LOGGER.warning("Wi-Fi neighbour scan failed: %s", type(err).__name__)
    finally:
        status["running"] = False


async def async_scan_fleet(
    hass: HomeAssistant,
    *,
    scan: Scan = async_rf_scan,
    sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    clock: Callable[[], float] = time.time,
) -> list[dict[str, Any]]:
    """Scan every allowed radio, one at a time; the outcome per radio.

    Each round takes at most one radio per router; between rounds it waits
    the router pause of the policy. ``outcome``: ``scanned``, a refusal of
    the policy, ``no_interface``, ``failed_before`` or the read error.
    """
    store = async_get_neighbour_store(hass)
    sources = _sources(hass)
    radios, mesh = _fleet_radios(hass)
    mesh_keys = frozenset(k for pair in mesh for k in pair)
    bssids = [
        (iface.get(RADIO_KEY_BSSID), entry_id)
        for entry_id, runtime in sources.items()
        for iface in _ap_ifaces(runtime)
    ]
    own = own_marks(b for b, _e in bssids)
    index = own_index(bssids)
    center = async_get_security_center(hass)
    own_names = _own_names(hass, sources) if center and center.wants_scan else None
    unaddressed = [r for r in map(_ap_ifaces, sources.values()) if _unaddressed(r)]
    by_name = _names(iface for ifaces in unaddressed for iface in ifaces)
    outcome: dict[Any, str] = {}
    pending = sorted(radios, key=lambda r: (r.router, r.band, r.phy))
    for round_no in range(MAX_ROUNDS):
        waiting: list[Radio] = []
        busy: set[str] = set()
        for radio in pending:
            if radio.key in store.failed:
                outcome[radio.key] = REASON_FAILED_BEFORE
                continue
            if radio.entry_id in busy:
                waiting.append(radio)
                continue
            reason = _decide(radio, mesh_keys, store, clock())
            if reason is ScanReason.RATE_LIMIT_ROUTER:
                waiting.append(radio)
                continue
            if reason is not ScanReason.ALLOWED:
                outcome[radio.key] = reason.value
                continue
            runtime = sources.get(radio.entry_id)
            api = getattr(runtime, "api", None)
            device = _device(runtime, radio)
            if device is None or api is None:
                outcome[radio.key] = REASON_NO_INTERFACE
                continue
            busy.add(radio.entry_id)
            try:
                found = await scan(api, device)
            except RfReadError as err:
                if err.unsupported:
                    store.fail(radio.key, err.reason, clock())
                else:  # transient: only the rate limit remembers it
                    store.at[radio.key] = clock()
                outcome[radio.key] = err.reason
                continue
            if own_names:
                center.note_scan(
                    radio.entry_id, foreign_with_own_name(found, own, own_names)
                )
            store.put(
                radio.key,
                reduce_scan(found, radio.band, own, by_name),
                clock(),
                tuple(
                    (e, sig)
                    for e, sig in reduce_own(found, radio.band, index)
                    if e != radio.entry_id
                ),
            )
            outcome[radio.key] = "scanned"
        pending = waiting
        if not pending:
            break
        if round_no < MAX_ROUNDS - 1:
            await sleep(ScanPolicy().min_gap_per_router_s + 1)
    for radio in pending:
        outcome[radio.key] = REASON_ROUNDS
    done = sum(1 for o in outcome.values() if o == "scanned")
    _LOGGER.info("Wi-Fi neighbour scan: %d of %d radios scanned", done, len(radios))
    return [
        {"router": r.router, "radio": r.phy, "band": r.band, "outcome": outcome[r.key]}
        for r in sorted(radios, key=lambda r: (r.router, r.band, r.phy))
        if r.key in outcome
    ]
