"""Issue and repair dialog of a router that is read over SSH."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import issue_registry as ir

from custom_components.openwrt_router import repairs
from custom_components.openwrt_router.acl_provisioning import AclDeployError
from test_poll_schedule import _coord_with

ENSURE = "custom_components.openwrt_router.repairs.ensure_acl_respecting_offer"


@pytest.mark.asyncio
async def test_issue_opens_once_and_clears_when_ubus_works_again():
    coord, api = _coord_with(cpu=10.0, ssh=True)
    coord._entry = MagicMock(entry_id="e1", title="Router A")
    with patch("custom_components.openwrt_router.issues.ir") as registry:
        registry.IssueSeverity = ir.IssueSeverity
        await coord._async_update_data()
        await coord._async_update_data()
        (call,) = registry.async_create_issue.call_args_list
        assert call.args[2] == "ssh_fallback_e1"
        assert call.kwargs["is_fixable"] is True
        assert call.kwargs["data"] == {"entry_id": "e1"}
        assert call.kwargs["translation_placeholders"]["minutes"] == "5"

        api.uses_ssh_fallback = False
        await coord._async_update_data()
        cleared = [c.args[2] for c in registry.async_delete_issue.call_args_list]
        assert "ssh_fallback_e1" in cleared


def _hass(state=ConfigEntryState.LOADED):
    entry = MagicMock(entry_id="e1", title="Router A", state=state)
    hass = SimpleNamespace(config_entries=MagicMock())
    hass.config_entries.async_get_entry.return_value = entry
    return hass, entry


async def _flow(hass):
    flow = await repairs.async_create_fix_flow(
        hass, "ssh_fallback_e1", {"entry_id": "e1"}
    )
    flow.hass = hass
    flow.flow_id = "f"
    flow.handler = "openwrt_router"
    return flow


@pytest.mark.asyncio
async def test_nothing_is_written_before_the_confirmation():
    hass, entry = _hass()
    with patch(ENSURE, AsyncMock(return_value=True)) as ensure:
        flow = await _flow(hass)
        assert (await flow.async_step_init())["type"] == "form"
        ensure.assert_not_awaited()
        assert (await flow.async_step_confirm({}))["type"] == "create_entry"
    ensure.assert_awaited_once_with(entry.runtime_data.api)
    hass.config_entries.async_schedule_reload.assert_called_once_with("e1")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("ensure", "reason"),
    [
        ({"return_value": False}, "already_current"),
        ({"side_effect": AclDeployError("write_blocked", "x")}, "write_failed"),
        ({"side_effect": OSError("x")}, "write_failed"),
    ],
)
async def test_failures_are_told_and_nothing_reloads(ensure, reason):
    hass, _entry = _hass()
    with patch(ENSURE, AsyncMock(**ensure)):
        result = await (await _flow(hass)).async_step_confirm({})
    assert result["type"] == "abort" and result["reason"] == reason
    hass.config_entries.async_schedule_reload.assert_not_called()


@pytest.mark.asyncio
async def test_router_that_is_not_loaded_is_not_touched():
    hass, _entry = _hass(ConfigEntryState.SETUP_RETRY)
    with patch(ENSURE, AsyncMock()) as ensure:
        result = await (await _flow(hass)).async_step_confirm({})
    assert result["reason"] == "not_loaded"
    ensure.assert_not_awaited()
