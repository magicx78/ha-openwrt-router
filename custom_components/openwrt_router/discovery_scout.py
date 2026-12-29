"""Discovery, way 2: the runtime part (plan 2026-12-01-discovery, package P3).

After every poll of any router the scout looks at the poll data of all
loaded routers and hands new candidates to the config flow as
``integration_discovery``. The switch for all routers
(``discovery_enabled``) turns it off. It makes no network call: the flow
probes each candidate anonymously before a card appears.

A router that is still starting, or whose web server is not reachable yet,
does not answer the first probe. So a candidate that stays visible without
an entry is handed over again after :data:`RETRY_DELAYS`, at most every six
hours in the end. While its card is open Home Assistant refuses the repeat
before any probe (``already_in_progress``), and a device the user ignored is
no candidate at all.

A candidate known only by its maker (:data:`SIGNAL_VENDOR`) is most likely a
device with the maker's own firmware. It is asked twice and then once a day
(:data:`VENDOR_RETRY_DELAYS`), and at most :data:`VENDOR_PER_SCAN` of them per
poll.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

from homeassistant.config_entries import (
    SOURCE_INTEGRATION_DISCOVERY,
    ConfigEntryState,
    DiscoveryKey,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import discovery_flow

from .const import DOMAIN, is_switch_entry
from .discovery_candidates import SIGNAL_VENDOR, Candidate, find_candidates
from .discovery_model import build_known_fleet, discovery_enabled, router_data_of

_LOGGER = logging.getLogger(__name__)

_SCOUT_KEY = f"{DOMAIN}_discovery_scout"

# Keys of the integration_discovery payload the config flow reads.
DISCOVERY_HOST = "host"
DISCOVERY_MAC = "mac"
DISCOVERY_NAME = "name"
DISCOVERY_SIGNAL = "signal"

# Seconds until the same candidate is handed over again; the last one repeats.
RETRY_DELAYS = (300, 900, 3600, 21600)
VENDOR_RETRY_DELAYS = (900, 86400)
VENDOR_PER_SCAN = 3
# How long after the start the scout waits for routers that are not loaded.
STARTUP_WAIT = 600


@dataclass(frozen=True)
class _Report:
    """When a candidate was handed over, and at which address."""

    ip: str
    tries: int
    next_at: float


def _not_loaded_yet(entry: Any) -> bool:
    """An enabled router entry whose own addresses are not known yet."""
    if (
        getattr(entry, "source", None) == "ignore"
        or getattr(entry, "disabled_by", None) is not None
        or is_switch_entry(entry)
    ):
        return False
    return (
        getattr(entry, "state", None) is not ConfigEntryState.LOADED
        or router_data_of(entry) is None
    )


class DiscoveryScout:
    """Fleet-wide, one per Home Assistant run."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Start with nothing reported."""
        self._hass = hass
        self._started = time.monotonic()
        self._reported: dict[str, _Report] = {}

    @property
    def reported(self) -> frozenset[str]:
        """Candidate keys handed to the config flow in this run."""
        return frozenset(self._reported)

    @callback
    def async_scan(self) -> None:
        """Coordinator listener: look for new candidates; never raises."""
        try:
            self._scan()
        except Exception:  # a listener must not break the poll
            _LOGGER.debug("Discovery scout: scan failed", exc_info=True)

    def _scan(self) -> None:
        entries = self._hass.config_entries.async_entries(DOMAIN)
        if not discovery_enabled(entries):
            return
        now = time.monotonic()
        waiting = [entry for entry in entries if _not_loaded_yet(entry)]
        if waiting and now - self._started < STARTUP_WAIT:
            # Its own MACs and further addresses are not known yet: another
            # router could show it as a stranger.
            return
        sources = [
            data
            for entry in entries
            if getattr(entry, "state", None) is ConfigEntryState.LOADED
            and (data := router_data_of(entry)) is not None
        ]
        if not sources:
            return
        waiting_names = {str(getattr(e, "title", "")).lower() for e in waiting}
        vendor_budget = VENDOR_PER_SCAN
        for cand in find_candidates(sources, build_known_fleet(entries)):
            name = cand.name.lower()
            if name in waiting_names and not name.startswith("openwrt"):
                continue  # one of our own, currently offline
            by_vendor = cand.signal == SIGNAL_VENDOR
            if by_vendor and not vendor_budget:
                continue
            if self._due(cand, now):
                vendor_budget -= by_vendor
                self._start_flow(cand)

    def _due(self, cand: Candidate, now: float) -> bool:
        """Whether to hand ``cand`` over now; notes when the next try is due."""
        delays, key = RETRY_DELAYS, cand.key
        if cand.signal == SIGNAL_VENDOR:
            # Per address: a device with several must not start over each time
            # another one of them shows up in the ARP tables.
            delays, key = VENDOR_RETRY_DELAYS, f"{SIGNAL_VENDOR}:{cand.key}:{cand.ip}"
        last = self._reported.get(key)
        tries = last.tries if last is not None and last.ip == cand.ip else 0
        if last is not None and tries and now < last.next_at:
            return False
        delay = delays[min(tries, len(delays) - 1)]
        self._reported[key] = _Report(cand.ip, tries + 1, now + delay)
        return True

    def _start_flow(self, cand: Candidate) -> None:
        _LOGGER.debug("Discovery scout: candidate via %s", cand.signal)
        discovery_flow.async_create_flow(
            self._hass,
            DOMAIN,
            context={"source": SOURCE_INTEGRATION_DISCOVERY},
            data={
                DISCOVERY_HOST: cand.ip,
                DISCOVERY_MAC: cand.mac,
                DISCOVERY_NAME: cand.name,
                DISCOVERY_SIGNAL: cand.signal,
            },
            discovery_key=DiscoveryKey(domain=DOMAIN, key=cand.key, version=1),
        )


@callback
def async_get_discovery_scout(hass: HomeAssistant) -> DiscoveryScout:
    """The scout of this Home Assistant run (created on first use)."""
    scout = hass.data.get(_SCOUT_KEY)
    if not isinstance(scout, DiscoveryScout):
        scout = DiscoveryScout(hass)
        hass.data[_SCOUT_KEY] = scout
    return scout
