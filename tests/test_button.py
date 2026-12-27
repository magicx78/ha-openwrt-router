"""Tests for the OpenWrt Button platform (button.py)."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.exceptions import HomeAssistantError

from tests.device_info_kit import info_dict
from custom_components.openwrt_router.button import (
    BUTTON_DESCRIPTIONS,
    OpenWrtButtonEntity,
)
from custom_components.openwrt_router.const import (
    DOMAIN,
    SUFFIX_CHECK_UPDATES,
    SUFFIX_REBOOT,
    SUFFIX_RELOAD_WIFI,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_button(
    mock_coordinator,
    mock_config_entry,
    key: str,
    api: AsyncMock | None = None,
) -> OpenWrtButtonEntity:
    """Create a button entity for a given description key."""
    desc = next(d for d in BUTTON_DESCRIPTIONS if d.key == key)
    if api is None:
        api = AsyncMock()
        api.reload_wifi = AsyncMock(return_value=True)
        api.reboot = AsyncMock(return_value=True)
    return OpenWrtButtonEntity(
        coordinator=mock_coordinator,
        api=api,
        entry=mock_config_entry,
        description=desc,
    )


# =====================================================================
# Entity Creation
# =====================================================================

class TestButtonCreation:
    def test_three_buttons_defined(self):
        # reload_wifi, check_updates, reboot — no "install updates" (E3)
        assert len(BUTTON_DESCRIPTIONS) == 3

    def test_reload_wifi_unique_id(self, mock_coordinator, mock_config_entry):
        btn = _make_button(mock_coordinator, mock_config_entry, SUFFIX_RELOAD_WIFI)
        assert btn.unique_id == f"test_entry_id_{SUFFIX_RELOAD_WIFI}"

    def test_check_updates_unique_id(self, mock_coordinator, mock_config_entry):
        btn = _make_button(mock_coordinator, mock_config_entry, SUFFIX_CHECK_UPDATES)
        assert btn.unique_id == f"test_entry_id_{SUFFIX_CHECK_UPDATES}"

    def test_reboot_unique_id(self, mock_coordinator, mock_config_entry):
        btn = _make_button(mock_coordinator, mock_config_entry, SUFFIX_REBOOT)
        assert btn.unique_id == f"test_entry_id_{SUFFIX_REBOOT}"

    def test_device_info(self, mock_coordinator, mock_config_entry):
        btn = _make_button(mock_coordinator, mock_config_entry, SUFFIX_RELOAD_WIFI)
        info = info_dict(btn.device_info)
        assert (DOMAIN, "test_entry_id") in info["identifiers"]
        assert info["manufacturer"] == "OpenWrt"


# =====================================================================
# Press Handlers
# =====================================================================

class TestReloadWifiButton:
    @pytest.mark.asyncio
    async def test_press_calls_reload(self, mock_coordinator, mock_config_entry):
        api = AsyncMock()
        api.reload_wifi = AsyncMock(return_value=True)
        btn = _make_button(mock_coordinator, mock_config_entry, SUFFIX_RELOAD_WIFI, api=api)
        await btn.async_press()
        api.reload_wifi.assert_awaited_once()
        mock_coordinator.async_request_refresh.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_press_failure_is_shown(self, mock_coordinator, mock_config_entry):
        api = AsyncMock()
        api.reload_wifi = AsyncMock(return_value=False)
        btn = _make_button(mock_coordinator, mock_config_entry, SUFFIX_RELOAD_WIFI, api=api)
        with pytest.raises(HomeAssistantError):
            await btn.async_press()
        mock_coordinator.async_request_refresh.assert_awaited_once()


# Check-for-updates press handling: see test_package_updates.py


class TestRebootButton:
    @pytest.mark.asyncio
    async def test_press_calls_reboot(self, mock_coordinator, mock_config_entry):
        api = AsyncMock()
        api.reboot = AsyncMock(return_value=True)
        btn = _make_button(mock_coordinator, mock_config_entry, SUFFIX_REBOOT, api=api)
        await btn.async_press()
        api.reboot.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_press_does_not_refresh_coordinator(
        self, mock_coordinator, mock_config_entry
    ):
        # The router is going down — polling it again would only time out.
        api = AsyncMock()
        api.reboot = AsyncMock(return_value=True)
        btn = _make_button(mock_coordinator, mock_config_entry, SUFFIX_REBOOT, api=api)
        await btn.async_press()
        mock_coordinator.async_request_refresh.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_press_failure_is_shown(self, mock_coordinator, mock_config_entry):
        api = AsyncMock()
        api.reboot = AsyncMock(return_value=False)
        btn = _make_button(mock_coordinator, mock_config_entry, SUFFIX_REBOOT, api=api)
        with pytest.raises(HomeAssistantError):
            await btn.async_press()

    @pytest.mark.asyncio
    async def test_press_error_is_shown(self, mock_coordinator, mock_config_entry):
        api = AsyncMock()
        api.reboot = AsyncMock(side_effect=Exception("boom"))
        btn = _make_button(mock_coordinator, mock_config_entry, SUFFIX_REBOOT, api=api)
        with pytest.raises(HomeAssistantError):
            await btn.async_press()
