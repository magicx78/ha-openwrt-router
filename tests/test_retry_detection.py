"""Wi-Fi and services are asked for again after a failed first detection."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.openwrt_router import button, switch
from custom_components.openwrt_router.api import OpenWrtMethodNotFoundError
from custom_components.openwrt_router.const import FEATURE_HAS_SERVICES
from custom_components.openwrt_router.retry_gate import (
    RETRY_FIRST_S,
    RETRY_MAX_S,
    RetryGate,
)

from test_api import _ssh_only_api
from test_coordinator import _make_coordinator

SERVICES = [{"name": "dnsmasq", "running": True, "enabled": True}]
UCI = {
    "radio0": {".type": "wifi-device", "band": "2g"},
    "default_radio0": {
        ".type": "wifi-iface",
        "device": "radio0",
        "ssid": "Example-Net",
    },
}


def _due(gate: RetryGate) -> None:
    gate._next = 0.0


def test_gate_waits_longer_each_time_and_resets():
    gate = RetryGate()
    assert gate.is_due(0.0)
    gate.failed(0.0)
    assert not gate.is_due(RETRY_FIRST_S - 1)
    assert gate.is_due(RETRY_FIRST_S)
    gate.failed(100.0)
    assert not gate.is_due(100.0 + RETRY_FIRST_S * 2 - 1)
    for _ in range(20):
        gate.failed(0.0)
    assert gate.is_due(RETRY_MAX_S)
    gate.reset()
    assert gate.is_due(0.0)


class TestWifi:
    @pytest.mark.asyncio
    async def test_wifi_is_found_again_after_a_failed_first_poll(self):
        api, ssh = _ssh_only_api()
        ssh.return_value = (1, "", b"connection lost")
        assert await api.get_wifi_status() == []
        calls = api._call.await_count
        # Not due yet: no router call.
        assert await api.get_wifi_status() == []
        assert api._call.await_count == calls

        api.get_uci_wireless = AsyncMock(return_value=UCI)
        _due(api._wifi_retry)
        (radio,) = await api.get_wifi_status()
        assert radio["ssid"] == "Example-Net"
        assert api._wifi_method == "uci"

    @pytest.mark.asyncio
    async def test_router_without_wifi_is_not_on_ssh_fallback(self, caplog):
        api, ssh = _ssh_only_api()
        ssh.return_value = (1, "", b"uci: Entry not found")
        assert await api.get_wifi_status() == []
        assert api.uses_ssh_fallback is False
        assert not [r for r in caplog.records if r.levelname == "ERROR"]

    @pytest.mark.asyncio
    async def test_wifi_over_ssh_still_counts_as_fallback(self):
        api, _ssh = _ssh_only_api()
        assert await api.get_wifi_status()
        assert api.uses_ssh_fallback is True


class TestServices:
    @pytest.mark.asyncio
    async def test_services_appear_after_a_failed_detection(self):
        coord, api = _make_coordinator()
        api.get_services = AsyncMock(return_value=[])
        coord.data = await coord._async_update_data()
        assert coord.data.features[FEATURE_HAS_SERVICES] is False
        assert api.get_services.await_count == 1

        api.get_services.return_value = SERVICES
        coord.data = await coord._async_update_data()
        assert coord.data.services == []  # still waiting, no extra call
        assert api.get_services.await_count == 1

        _due(coord._services_retry)
        coord.data = await coord._async_update_data()
        assert coord.data.services == SERVICES
        assert coord.data.features[FEATURE_HAS_SERVICES] is True
        coord.data = await coord._async_update_data()
        assert coord.data.services == SERVICES

    @pytest.mark.asyncio
    async def test_missing_service_list_warns_once(self, caplog):
        api, _ssh = _ssh_only_api()
        api._call = AsyncMock(side_effect=OpenWrtMethodNotFoundError("ACL"))
        await api.get_services()
        await api.get_services()
        assert len([r for r in caplog.records if r.levelname == "WARNING"]) == 1

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("platform", "cls"),
        [
            (switch, switch.OpenWrtServiceSwitch),
            (button, button.OpenWrtServiceRestartButton),
        ],
    )
    async def test_entities_are_added_once_when_services_appear(self, platform, cls):
        coordinator = MagicMock()
        coordinator.data.services = []
        coordinator.data.wifi_radios = []
        entry = MagicMock(entry_id="e1")
        entry.runtime_data.coordinator = coordinator
        added: list = []
        await platform.async_setup_entry(MagicMock(), entry, added.extend)
        listeners = [c.args[0] for c in coordinator.async_add_listener.call_args_list]
        assert not [e for e in added if isinstance(e, cls)]

        coordinator.data.services = SERVICES
        for _ in range(2):
            for listener in listeners:
                listener()
        assert [e._service_name for e in added if isinstance(e, cls)] == ["dnsmasq"]
