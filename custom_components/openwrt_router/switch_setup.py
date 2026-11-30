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
listens to it. Until package 4 adds the entities, a switch entry is
therefore polled once, at setup (that poll decides ConfigEntryNotReady).

Options
-------
No update listener: ``SwitchOptionsFlow`` is an ``OptionsFlowWithReload``,
so Home Assistant reloads the entry only when its options really changed.
The fleet switches written through to every entry (Time Machine,
Self-Healing) therefore never reload a switch.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Final

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError

from .switch_coordinator import RUNTIME_ATTR, SwitchCoordinator

_LOGGER = logging.getLogger(__name__)

# Platforms of a switch entry. Package 4 adds Platform.SENSOR and
# Platform.BINARY_SENSOR (with the switch branches in those platforms).
SWITCH_PLATFORMS: Final[list[Platform]] = []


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
