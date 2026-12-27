"""Update platform: is a newer OpenWrt release out for this router?

Shows only. There is no install function on purpose: a failed firmware
update can leave a router unusable.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.update import UpdateDeviceClass, UpdateEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import OpenWrtConfigEntry
from .const import DOMAIN, SUFFIX_OPENWRT_RELEASE, is_switch_entry
from .coordinator import OpenWrtCoordinator
from .release_check import RouterFacts, Verdict, changelog_url
from .release_monitor import async_get_release_monitor, release_check_enabled

# Read-only platform: nothing is sent to the router.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenWrtConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the release hint of a router (a managed switch has none)."""
    if is_switch_entry(entry):
        return
    async_add_entities([OpenWrtReleaseUpdate(hass, entry.runtime_data, entry)])


class OpenWrtReleaseUpdate(CoordinatorEntity[OpenWrtCoordinator], UpdateEntity):
    """Installed and newest OpenWrt release; state unknown if not proven."""

    _attr_has_entity_name = True
    _attr_translation_key = "openwrt_release"
    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_title = "OpenWrt"
    _unrecorded_attributes = frozenset({"checked_at"})

    def __init__(
        self, hass: HomeAssistant, runtime: Any, entry: OpenWrtConfigEntry
    ) -> None:
        """Read from the coordinator and the fleet's release monitor."""
        super().__init__(runtime.coordinator)
        self._entry = entry
        self._monitor = async_get_release_monitor(hass)
        self._attr_unique_id = f"{entry.entry_id}_{SUFFIX_OPENWRT_RELEASE}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})

    async def async_added_to_hass(self) -> None:
        """Also update when a check finished between two polls."""
        await super().async_added_to_hass()
        self._monitor.subscribe(self._entry.entry_id, self._checked)
        self.async_on_remove(lambda: self._monitor.unsubscribe(self._entry.entry_id))

    @callback
    def _checked(self) -> None:
        self.async_write_ha_state()

    @property
    def _verdict(self) -> Verdict:
        return self._monitor.verdict(self.coordinator.router_info)

    @property
    def available(self) -> bool:
        """Unavailable while the check is switched off for this router."""
        return super().available and release_check_enabled(self._entry)

    @property
    def installed_version(self) -> str | None:
        """Version from ``system board``."""
        return RouterFacts.from_router_info(self.coordinator.router_info).version

    @property
    def latest_version(self) -> str | None:
        """Newest release for this device; None makes the state unknown."""
        return self._verdict.latest

    @property
    def release_url(self) -> str | None:
        """Official change list."""
        return changelog_url(self._verdict.latest)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Why, and what else is known."""
        verdict = self._verdict
        return {
            "status": verdict.status,
            "reason": verdict.reason,
            "series_maintained": verdict.series_maintained,
            "newer_series_version": verdict.newer_series,
            "checked_at": self._monitor.checked_at,
        }
