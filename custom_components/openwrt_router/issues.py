"""Repairs issues raised by the OpenWrt Router integration.

Thin wrapper around HA's issue registry so every issue of this integration is
created the same way: not fixable (except ``ssh_fallback`` and ``link_off_blocked``, see repairs.py),
not persisted across restarts (the state is
re-derived from live polling after a restart) and translated via the
``issues`` section of strings.json.
"""

from __future__ import annotations

from collections.abc import Sequence

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN

ISSUE_ACL_BASE_RIGHTS_MISSING = "acl_base_rights_missing"
ISSUE_CHANNEL_PLAN_CONFLICT = "channel_plan_conflict"
# Translation key of the same issue when a band has no proven minimum (1.59.13).
ISSUE_CHANNEL_PLAN_UNPROVEN = "channel_plan_conflict_unproven"
ISSUE_LAN_UNREACHABLE = "lan_unreachable"
ISSUE_LINK_OFF_BLOCKED = "link_off_blocked"
ISSUE_RAM_HIGH = "ram_high"
ISSUE_ROUTER_UNREACHABLE = "router_unreachable"
ISSUE_SSH_FALLBACK = "ssh_fallback"
ISSUE_SWITCH_PORTS_RENUMBERED = "switch_ports_renumbered"


def router_unreachable_issue_id(entry_id: str) -> str:
    """Return the issue id of the per-router outage issue."""
    return f"{ISSUE_ROUTER_UNREACHABLE}_{entry_id}"


def ram_high_issue_id(entry_id: str) -> str:
    """Return the issue id of the per-router RAM pressure issue."""
    return f"{ISSUE_RAM_HIGH}_{entry_id}"


def acl_base_rights_issue_id(entry_id: str) -> str:
    """Return the issue id of the per-router "kept ACL lacks rights" issue."""
    return f"{ISSUE_ACL_BASE_RIGHTS_MISSING}_{entry_id}"


def ssh_fallback_issue_id(entry_id: str) -> str:
    """Return the issue id of the per-router "read over SSH" issue."""
    return f"{ISSUE_SSH_FALLBACK}_{entry_id}"


@callback
def async_sync_ssh_fallback_issue(
    hass: HomeAssistant, entry_id: str, title: str, *, active: bool, minutes: int
) -> None:
    """Open the fixable issue while a router is read over SSH, else clear it."""
    issue_id = ssh_fallback_issue_id(entry_id)
    if not active:
        async_clear_issue(hass, issue_id)
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        data={"entry_id": entry_id},
        is_fixable=True,
        is_persistent=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=ISSUE_SSH_FALLBACK,
        translation_placeholders={"router": title, "minutes": str(minutes)},
    )


def link_off_blocked_issue_id(entry_id: str) -> str:
    """Return the issue id of the per-router "link switch kept on" issue."""
    return f"{ISSUE_LINK_OFF_BLOCKED}_{entry_id}"


@callback
def async_raise_link_off_blocked(
    hass: HomeAssistant, entry_id: str, title: str, network: str
) -> None:
    """Tell the owner that an automation could not switch a link off."""
    ir.async_create_issue(
        hass,
        DOMAIN,
        link_off_blocked_issue_id(entry_id),
        data={
            "entry_id": entry_id,
            "kind": ISSUE_LINK_OFF_BLOCKED,
            "network": network,
        },
        is_fixable=True,
        is_persistent=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=ISSUE_LINK_OFF_BLOCKED,
        translation_placeholders={"router": title, "network": network},
    )


def switch_ports_renumbered_issue_id(entry_id: str) -> str:
    """Return the issue id of a switch whose ports report other names."""
    return f"{ISSUE_SWITCH_PORTS_RENUMBERED}_{entry_id}"


@callback
def async_sync_switch_renumbered_issue(
    hass: HomeAssistant, entry_id: str, title: str, if_indexes: Sequence[int]
) -> None:
    """Open the issue while ``if_indexes`` is not empty, clear it otherwise.

    The switch model keeps every value at its ifIndex; the issue tells the
    owner that the data of these ifIndexes may now belong to other ports
    (1.54.0, package 4).
    """
    issue_id = switch_ports_renumbered_issue_id(entry_id)
    if not if_indexes:
        async_clear_issue(hass, issue_id)
        return
    async_raise_issue(
        hass,
        issue_id,
        ISSUE_SWITCH_PORTS_RENUMBERED,
        ir.IssueSeverity.WARNING,
        {"switch": title, "if_indexes": ", ".join(str(i) for i in if_indexes)},
    )


# Rights listed in the issue text; the count is always complete.
_ACL_RIGHTS_LISTED = 10


@callback
def async_sync_acl_base_rights_issue(
    hass: HomeAssistant,
    entry_id: str,
    title: str,
    missing: Sequence[str] | None,
    acl_path: str,
) -> None:
    """Open or clear the fixable issue for a kept tiered ACL without base rights.

    ``missing`` None = unknown (the ACL was not read): nothing changes.
    Empty = the deployed ACL grants every base read right: cleared.
    """
    if missing is None:
        return
    issue_id = acl_base_rights_issue_id(entry_id)
    if not missing:
        async_clear_issue(hass, issue_id)
        return
    listed = [f"- `{right}`" for right in missing[:_ACL_RIGHTS_LISTED]]
    if len(missing) > _ACL_RIGHTS_LISTED:
        listed.append(f"- … (+{len(missing) - _ACL_RIGHTS_LISTED})")
    placeholders = {
        "router": title,
        "count": str(len(missing)),
        "rights": "\n".join(listed),
        "path": acl_path,
    }
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        data={
            "entry_id": entry_id,
            "kind": ISSUE_ACL_BASE_RIGHTS_MISSING,
            **placeholders,
        },
        is_fixable=True,
        is_persistent=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=ISSUE_ACL_BASE_RIGHTS_MISSING,
        translation_placeholders=placeholders,
    )


@callback
def async_raise_issue(
    hass: HomeAssistant,
    issue_id: str,
    translation_key: str,
    severity: ir.IssueSeverity,
    placeholders: dict[str, str],
) -> None:
    """Create (or update) a non-fixable, non-persistent issue."""
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        is_fixable=False,
        is_persistent=False,
        severity=severity,
        translation_key=translation_key,
        translation_placeholders=placeholders,
    )


@callback
def async_clear_issue(hass: HomeAssistant, issue_id: str) -> None:
    """Delete an issue; no-op if it does not exist."""
    ir.async_delete_issue(hass, DOMAIN, issue_id)
