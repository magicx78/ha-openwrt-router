"""Discovery, way 2: the runtime part (plan 2026-12-01-discovery, package P3).

After every poll of any router the scout looks at the poll data of all
loaded routers whose option "suggest further OpenWrt devices" is on
(:data:`OPTION_DISCOVERY_SUGGEST`, default on) and hands new candidates to
the config flow as ``integration_discovery``. It makes no network call:
the flow probes each candidate once, anonymously, before a card appears.

Each candidate is handed over at most once per Home Assistant run, so a
device that is no OpenWrt (or that the user ignores) costs one probe per
run at most. Home Assistant itself keeps one flow per MAC
(``already_in_progress``) and remembers "ignore" per MAC.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import (
    SOURCE_INTEGRATION_DISCOVERY,
    ConfigEntryState,
    DiscoveryKey,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import discovery_flow

from .const import DEFAULT_DISCOVERY_SUGGEST, DOMAIN, OPTION_DISCOVERY_SUGGEST
from .discovery_candidates import Candidate, find_candidates
from .discovery_model import build_known_fleet, router_data_of

_LOGGER = logging.getLogger(__name__)

_SCOUT_KEY = f"{DOMAIN}_discovery_scout"

# Keys of the integration_discovery payload the config flow reads.
DISCOVERY_HOST = "host"
DISCOVERY_MAC = "mac"
DISCOVERY_NAME = "name"
DISCOVERY_SIGNAL = "signal"


def suggest_enabled(entry: Any) -> bool:
    """The router's option "suggest further OpenWrt devices" (default on)."""
    options = getattr(entry, "options", None) or {}
    try:
        value = options.get(OPTION_DISCOVERY_SUGGEST, DEFAULT_DISCOVERY_SUGGEST)
    except AttributeError:
        return DEFAULT_DISCOVERY_SUGGEST
    return value is not False


class DiscoveryScout:
    """Fleet-wide, one per Home Assistant run."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Start with nothing reported."""
        self._hass = hass
        self._reported: set[str] = set()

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
        fleet = build_known_fleet(entries)
        sources = [
            data
            for entry in entries
            if getattr(entry, "state", None) is ConfigEntryState.LOADED
            and suggest_enabled(entry)
            and (data := router_data_of(entry)) is not None
        ]
        if not sources:
            return
        for cand in find_candidates(sources, fleet):
            if cand.key in self._reported:
                continue
            self._reported.add(cand.key)
            self._start_flow(cand)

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
