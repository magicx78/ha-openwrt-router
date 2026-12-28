"""Event platform: who connects over WireGuard (docs/remote-access.md)."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import is_switch_entry
from .remote_visits import async_setup_visits


async def async_setup_entry(
    hass: HomeAssistant, entry: Any, async_add_entities: AddEntitiesCallback
) -> None:
    """Only with the option ``vpn_events``."""
    if not is_switch_entry(entry):
        async_setup_visits(hass, entry, async_add_entities)
