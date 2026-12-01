"""Setup and unload of a managed-switch config entry (1.54.0, package 3).

``__init__.py`` sends every entry with ``data["device_kind"] ==
"snmp_switch"`` here (outermost dispatch wrapper); router entries never
come here, and switch entries never reach the router chain or any of the
Enterprise modules.

Runtime data
------------
``SwitchRuntimeData`` carries the coordinator under ``switch_coordinator``
(``switch_coordinator.RUNTIME_ATTR``) and deliberately has NO
``coordinator`` attribute: the loops over all entries of the domain
(topology mesh, fleet, device tracker, traffic topology, Time Machine,
Self-Healing, ...) read ``getattr(runtime, "coordinator", None)`` and so
skip the switch without being touched (contract 7.5;
``tests/test_switch_dispatch.py`` pins that).

Polling
-------
Home Assistant schedules a coordinator's next refresh only while something
listens to it. The entities (package 4, ``switch_entities.py``) and the
Repairs listener below listen, so the switch is polled every
``scan_interval`` (capped at 25 s while a port has only 32-bit counters).

Repairs
-------
While the snapshot says ``ports_renumbered`` (a port reports another name
than when it was first seen), the issue ``switch_ports_renumbered_<entry>``
names the affected ifIndexes; it is cleared when the flag clears and on
unload (Home Assistant runs the entry's unload callbacks). Nothing is moved:
the values stay at their ifIndex and the port entities of those indexes are
unavailable meanwhile.

1.55.0: ``switch_alerts.SwitchAlerts`` listens as well; it fires the storm
event and syncs the issues R1-R3, and clears them on unload.

Options
-------
No update listener: ``SwitchOptionsFlow`` is an ``OptionsFlowWithReload``,
so Home Assistant reloads the entry only when its options really changed.
The fleet switches written through to every entry (Time Machine,
Self-Healing) therefore never reload a switch.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryError

from .issues import (
    async_clear_issue,
    async_sync_switch_renumbered_issue,
    switch_ports_renumbered_issue_id,
)
from .switch_alerts import SwitchAlerts
from .switch_coordinator import RUNTIME_ATTR, SwitchCoordinator

_LOGGER = logging.getLogger(__name__)

# Platforms of a switch entry (package 4); sensor.py and binary_sensor.py
# send switch entries to switch_entities.py.
SWITCH_PLATFORMS: Final[list[Platform]] = [Platform.BINARY_SENSOR, Platform.SENSOR]


@dataclass
class SwitchRuntimeData:
    """Runtime data of a switch entry (no ``coordinator`` attribute!)."""

    switch_coordinator: SwitchCoordinator  # name == RUNTIME_ATTR (test pins it)


async def async_setup_switch_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Create the coordinator, poll once, store the runtime data.

    A switch that does not answer makes the first refresh raise
    ``ConfigEntryNotReady`` (Home Assistant retries later). Unusable stored
    data (cannot happen through the config flow) is a ``ConfigEntryError``;
    its text names no value.
    """
    try:
        coordinator = SwitchCoordinator(hass, entry)
    except (TypeError, ValueError) as err:
        raise ConfigEntryError(
            f"Switch entry data unusable ({type(err).__name__})"
        ) from None
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        # no timer or debouncer of a coordinator that never ran stays behind
        await coordinator.async_shutdown()
        raise
    entry.runtime_data = SwitchRuntimeData(switch_coordinator=coordinator)

    raised: list[bool] = [False]  # the issue is open (only then clear it)

    @callback
    def _sync_renumbered_issue() -> None:
        data = coordinator.data
        flagged = isinstance(data, Mapping) and data.get("ports_renumbered") is True
        indexes = data.get("renumbered_if_indexes") if flagged else None
        valid = sorted(i for i in indexes or [] if type(i) is int)
        if not valid and not raised[0]:
            return
        async_sync_switch_renumbered_issue(hass, entry.entry_id, entry.title, valid)
        raised[0] = bool(valid)

    @callback
    def _clear_renumbered_issue() -> None:
        if raised[0]:
            async_clear_issue(hass, switch_ports_renumbered_issue_id(entry.entry_id))
            raised[0] = False

    _sync_renumbered_issue()
    entry.async_on_unload(coordinator.async_add_listener(_sync_renumbered_issue))
    entry.async_on_unload(_clear_renumbered_issue)

    alerts = SwitchAlerts(hass, entry.entry_id, entry.title)

    @callback
    def _sync_alerts() -> None:
        alerts.async_update(coordinator.data)

    _sync_alerts()
    entry.async_on_unload(coordinator.async_add_listener(_sync_alerts))
    entry.async_on_unload(alerts.async_clear)
    await hass.config_entries.async_forward_entry_setups(entry, SWITCH_PLATFORMS)
    return True


async def async_unload_switch_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the platforms, then stop the coordinator (no timer left).

    The SNMP client opens one socket per request and closes it before the
    request returns, so a stopped coordinator leaves no socket behind.
    """
    unload_ok = await hass.config_entries.async_unload_platforms(
        entry, SWITCH_PLATFORMS
    )
    if unload_ok:
        runtime = getattr(entry, "runtime_data", None)
        coordinator = getattr(runtime, RUNTIME_ATTR, None)
        if coordinator is not None:
            await coordinator.async_shutdown()
    return unload_ok


async def async_remove_switch_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Nothing to delete: a switch entry stores nothing outside its entry."""
    _LOGGER.debug("Switch entry %s removed", entry.entry_id)
