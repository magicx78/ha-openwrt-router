"""Repair dialog for the issues a click can fix."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.components.repairs import RepairsFlow
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import issue_registry as ir

from .acl_provisioning import (
    AclDeployError,
    async_add_missing_base_rights,
    ensure_acl_respecting_offer,
)
from .const import DOMAIN, OPTION_ALLOW_LINK_OFF
from .issues import (
    ISSUE_ACL_BASE_RIGHTS_MISSING,
    ISSUE_LINK_OFF_BLOCKED,
    acl_base_rights_issue_id,
    async_clear_issue,
)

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


class BaseRightsRepairFlow(RepairsFlow):
    """Add missing read rights to an approved rights file, tiers stay."""

    def __init__(self, entry_id: str | None, data: dict[str, Any]) -> None:
        """Remember the router and what the issue said."""
        self._entry_id = entry_id
        self._texts = {k: str(data.get(k) or "") for k in ("count", "rights", "path")}

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Start with the confirmation."""
        return await self.async_step_confirm()

    def _others(self) -> list[ConfigEntry]:
        """Other connected routers with the same open issue."""
        registry = ir.async_get(self.hass)
        found = []
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            if (
                entry.entry_id == self._entry_id
                or entry.state is not ConfigEntryState.LOADED
            ):
                continue
            issue = registry.async_get_issue(
                DOMAIN, acl_base_rights_issue_id(entry.entry_id)
            )
            if issue is not None and issue.active:
                found.append(entry)
        return found

    async def _async_add(self, entry: ConfigEntry) -> bool:
        """Write to one router; False = it did not work."""
        try:
            await async_add_missing_base_rights(entry.runtime_data.api)
        except Exception as err:  # noqa: BLE001 - by type only, may hold router data
            _LOGGER.warning(
                "Adding read rights on '%s' failed (%s)",
                entry.title,
                type(err).__name__,
            )
            return False
        self.hass.config_entries.async_schedule_reload(entry.entry_id)
        return True

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Write after the confirmation, one router after the other."""
        entry = (
            self.hass.config_entries.async_get_entry(self._entry_id)
            if self._entry_id
            else None
        )
        if entry is None or entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="not_loaded")
        others = self._others()
        if user_input is None:
            names = ", ".join(other.title for other in others)
            return self.async_show_form(
                step_id="confirm_all" if others else "confirm",
                data_schema=vol.Schema(
                    {vol.Required("all_routers", default=True): bool} if others else {}
                ),
                description_placeholders={
                    **self._texts,
                    "router": entry.title,
                    "others": names,
                },
            )
        failed = [] if await self._async_add(entry) else [entry.title]
        for other in others if user_input.get("all_routers") else ():
            if await self._async_add(other):
                async_clear_issue(self.hass, acl_base_rights_issue_id(other.entry_id))
            else:
                failed.append(other.title)
        if failed:
            return self.async_abort(
                reason="write_failed",
                description_placeholders={
                    "router": ", ".join(failed),
                    "guide_url": GUIDE_URL,
                },
            )
        return self.async_create_entry(title="", data={})

    async def async_step_confirm_all(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Answer of the form that also names the other routers."""
        return await self.async_step_confirm(user_input)


class LinkOffRepairFlow(RepairsFlow):
    """Allow a router's mesh and uplink switches to be turned off."""

    def __init__(self, entry_id: str | None, network: str) -> None:
        """Remember which router and network the issue is about."""
        self._entry_id = entry_id
        self._network = network

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Start with the confirmation."""
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Set the option; nothing is switched and no router is called."""
        entry = (
            self.hass.config_entries.async_get_entry(self._entry_id)
            if self._entry_id
            else None
        )
        if entry is None:
            return self.async_abort(reason="not_found")
        if user_input is None:
            return self.async_show_form(
                step_id="confirm",
                data_schema=vol.Schema({}),
                description_placeholders={
                    "router": entry.title,
                    "network": self._network,
                },
            )
        self.hass.config_entries.async_update_entry(
            entry, options={**entry.options, OPTION_ALLOW_LINK_OFF: True}
        )
        return self.async_create_entry(title="", data={})


async def async_create_fix_flow(
    hass: HomeAssistant,
    issue_id: str,
    data: dict[str, str | int | float | None] | None,
) -> RepairsFlow:
    """Return the dialog of a fixable issue."""
    raw = (data or {}).get("entry_id")
    entry_id = raw if isinstance(raw, str) else None
    if (data or {}).get("kind") == ISSUE_LINK_OFF_BLOCKED:
        return LinkOffRepairFlow(entry_id, str((data or {}).get("network") or ""))
    if (data or {}).get("kind") == ISSUE_ACL_BASE_RIGHTS_MISSING:
        return BaseRightsRepairFlow(entry_id, dict(data or {}))
    return SshFallbackRepairFlow(entry_id)
