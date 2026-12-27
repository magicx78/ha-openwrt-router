"""Repair dialog for the issues a click can fix."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.components.repairs import RepairsFlow
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult

from .acl_provisioning import AclDeployError, ensure_acl_respecting_offer

_LOGGER = logging.getLogger(__name__)

GUIDE_URL = (
    "https://github.com/magicx78/ha-openwrt-router/blob/main/docs/setup-guide.md"
)


class SshFallbackRepairFlow(RepairsFlow):
    """Write the rights file to the router after the owner confirmed it."""

    def __init__(self, entry_id: str | None) -> None:
        """Remember which router the issue belongs to."""
        self._entry_id = entry_id

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Start with the confirmation."""
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Write the file, then reload the router entry with a new session."""
        entry = (
            self.hass.config_entries.async_get_entry(self._entry_id)
            if self._entry_id
            else None
        )
        if entry is None or entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="not_loaded")
        placeholders = {"router": entry.title, "guide_url": GUIDE_URL}
        if user_input is None:
            return self.async_show_form(
                step_id="confirm",
                data_schema=vol.Schema({}),
                description_placeholders=placeholders,
            )
        try:
            written = await ensure_acl_respecting_offer(entry.runtime_data.api)
        except AclDeployError:
            return self.async_abort(
                reason="write_failed", description_placeholders=placeholders
            )
        except Exception as err:  # noqa: BLE001 - by type only, may hold router data
            _LOGGER.warning("Rights repair failed (%s)", type(err).__name__)
            return self.async_abort(
                reason="write_failed", description_placeholders=placeholders
            )
        if not written:
            return self.async_abort(
                reason="already_current", description_placeholders=placeholders
            )
        self.hass.config_entries.async_schedule_reload(entry.entry_id)
        return self.async_create_entry(title="", data={})


async def async_create_fix_flow(
    hass: HomeAssistant,
    issue_id: str,
    data: dict[str, str | int | float | None] | None,
) -> RepairsFlow:
    """Return the dialog of a fixable issue (only ``ssh_fallback``)."""
    entry_id = (data or {}).get("entry_id")
    return SshFallbackRepairFlow(entry_id if isinstance(entry_id, str) else None)
