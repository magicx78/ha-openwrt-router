"""Kit for the LLM connector tests (1.60.0 candidate).

Two loaded router entries on a ``core_testkit.make_hass`` hass:

* ``e1``: the gateway of ``full_router_kit`` (real ``OpenWrtAPI`` and
  ``OpenWrtCoordinator`` after two full polls; every ubus call recorded in
  ``world.calls``);
* ``e2``: an access point built by hand with example data only
  (``02:00:00:…`` MACs, ``10.0.0.x`` addresses), its foreign texts settable.

Every entry gets ``runtime_data = SimpleNamespace(coordinator=…, api=…)``
with a MagicMock ``api`` that must never be touched, and the coordinators'
``async_request_refresh`` / ``async_refresh`` are AsyncMocks that must never
be awaited. The core is a small fake (registry: entry -> router id, record
with role and firmware); the network modules are absent unless a test
patches them in. ``FakeAudit`` stands in for ``llm_audit.LlmAudit``.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import full_router_kit as kit
from core_testkit import FakeEntry, add_user, add_users, make_hass
from homeassistant.config_entries import ConfigEntryState

from custom_components.openwrt_router import enterprise_core
from custom_components.openwrt_router.coordinator import OpenWrtCoordinatorData
from custom_components.openwrt_router.core_models import FirmwareInfo, RouterRole

KEY = b"C" * 32
E1, E2 = "e1", "e2"
R1, R2 = "rtr_" + "1" * 32, "rtr_" + "2" * 32
INACTIVE_ADMIN = "user-admin-off"
AP_MACS = ["02:00:00:00:0b:01", "02:00:00:00:0b:02", "02:00:00:00:0b:03"]
AP_ROUTER_MAC = "02:00:00:00:0b:00"
POLLED = datetime(2026, 12, 7, 9, 30, tzinfo=UTC)


def ap_client(mac: str, *, hostname: str, ip: str, signal: int, radio: str) -> dict:
    return {
        "mac": mac.upper(),
        "ip": ip,
        "hostname": hostname,
        "signal": signal,
        "ssid": "Home",
        "radio": radio,
        "connected_since": "2026-12-07T08:00:00+00:00",
        "last_seen": "2026-12-07T09:30:00+00:00",
        "connection_type": "wireless",
        "confidence": "high",
    }


def ap_data(clients: list[dict] | None = None) -> OpenWrtCoordinatorData:
    """An access point (no WAN) with two radios and three clients."""
    data = OpenWrtCoordinatorData()
    data.router_info = {
        "model": "Example AP 3000",
        "hostname": "ap-hall",
        "mac": AP_ROUTER_MAC,
        "board_name": "example,ap-3000",
        "release": {"distribution": "OpenWrt", "version": "24.10.1"},
    }
    data.uptime = 3600
    data.cpu_load = 12.5
    data.memory_pressure = {"pressure_pct": 31.0, "available_mb": 200.0}
    data.wan_status = {"wan_found": False}
    data.ap_interfaces = [
        {
            "ifname": "phy0-ap0",
            "ssid": "Home",
            "band": "2.4g",
            "mode": "Master",
            "bssid": "02:00:00:00:0b:10",
            "channel": 6,
            "frequency": 2437,
            "txpower": 18,
            "htmode": "HE20",
            "phy": "phy0",
        },
        {
            "ifname": "phy1-ap0",
            "ssid": "Home",
            "band": "5g",
            "mode": "Master",
            "bssid": "02:00:00:00:0b:11",
            "channel": 36,
            "frequency": 5180,
            "txpower": 22,
            "htmode": "HE80",
            "phy": "phy1",
        },
    ]
    data.sta_interfaces = []
    data.clients = (
        clients
        if clients is not None
        else [
            ap_client(
                AP_MACS[0],
                hostname="tablet",
                ip="10.0.0.21",
                signal=-70,
                radio="phy1-ap0",
            ),
            ap_client(
                AP_MACS[1],
                hostname="printer",
                ip="10.0.0.22",
                signal=-45,
                radio="phy0-ap0",
            ),
            ap_client(
                AP_MACS[2], hostname="", ip="10.0.0.23", signal=-60, radio="phy1-ap0"
            ),
        ]
    )
    data.client_count = len(data.clients)
    data.dhcp_leases = {}
    data.arp_table = {AP_MACS[0]: "10.0.0.21"}
    data.port_stats = [{"name": "lan", "up": True, "carrier": True, "speed_mbps": 1000}]
    data.services = [{"name": "dropbear", "running": True, "enabled": True}]
    data.last_seen = POLLED
    return data


class FakeRegistry:
    def __init__(self) -> None:
        self.map = {E1: R1, E2: R2}
        self.records = {
            R1: SimpleNamespace(
                identity=SimpleNamespace(router_id=R1, role=RouterRole.GATEWAY),
                firmware=FirmwareInfo(
                    distribution="OpenWrt",
                    version="24.10.0",
                    revision="r28427",
                    target="mediatek/filogic",
                    kernel="6.6.73",
                ),
            ),
            R2: SimpleNamespace(
                identity=SimpleNamespace(router_id=R2, role=RouterRole.ACCESS_POINT),
                firmware=FirmwareInfo(distribution="OpenWrt", version="24.10.1"),
            ),
        }

    def router_id_for_entry(self, entry_id: str) -> str | None:
        return self.map.get(entry_id)

    def find(self, router_id: str) -> Any:
        return self.records.get(router_id)


class FakeAudit:
    """The LlmAudit surface the tool runner uses."""

    def __init__(self, key: bytes | None = KEY) -> None:
        self.key = key
        self.allowed = True
        self.actions_allowed = True
        self.actions: list[tuple[str, str | None, dict]] = []
        self.records: list[tuple[str, str | None, int, str | None]] = []
        self.refusals: list[tuple[str, str | None, str]] = []
        self.failures: list[tuple[str, str | None, str]] = []

    async def async_bind(self) -> bool:
        return True

    async def async_device_key(self) -> bytes | None:
        return self.key

    def allow(self, user_id: str | None) -> bool:
        return self.allowed

    def allow_action(self, user_id: str | None) -> bool:
        return self.actions_allowed

    def acted(self, tool: str, user_id: str | None, trace: dict) -> None:
        self.actions.append((tool, user_id, dict(trace)))

    def record(
        self, tool: str, user_id: str | None, *, size: int, error: str | None = None
    ) -> None:
        self.records.append((tool, user_id, size, error))

    def refused(self, tool: str, user_id: str | None, reason: str) -> None:
        self.refusals.append((tool, user_id, reason))

    def failed(self, tool: str, user_id: str | None, reason: str) -> None:
        self.failures.append((tool, user_id, reason))


class LlmWorld:
    """Two routers, a fake core and a fake audit (see the module doc)."""

    def __init__(self) -> None:
        self.calls: list[Any] = []
        self.hass = make_hass()
        add_users(self.hass)
        add_user(self.hass, INACTIVE_ADMIN, admin=True, active=False)
        self.registry = FakeRegistry()
        self.core = SimpleNamespace(registry=self.registry, closed=False)
        self.audit = FakeAudit()
        self.entries: list[Any] = []
        self.coordinators: dict[str, Any] = {}
        self.apis: dict[str, MagicMock] = {}

    def add(self, entry_id: str, coordinator: Any, *, title: str, host: str) -> Any:
        entry = FakeEntry(entry_id, host=host, title=title)
        entry.state = ConfigEntryState.LOADED
        coordinator.async_request_refresh = AsyncMock()
        coordinator.async_refresh = AsyncMock()
        api = MagicMock(name=f"api-{entry_id}")
        entry.runtime_data = SimpleNamespace(coordinator=coordinator, api=api)
        self.entries.append(entry)
        self.hass.entries.append(entry)
        self.coordinators[entry_id] = coordinator
        self.apis[entry_id] = api
        return entry

    def ap(self) -> Any:
        return self.coordinators[E2].data

    def router_calls(self) -> list[Any]:
        """ubus calls of the real gateway since the polls, and any api use."""
        used = [c for api in self.apis.values() for c in api.mock_calls]
        refreshed = [
            name
            for coordinator in self.coordinators.values()
            for name in ("async_request_refresh", "async_refresh")
            if getattr(coordinator, name).await_count
        ]
        return [*self.calls, *used, *refreshed]


async def make_world() -> LlmWorld:
    world = LlmWorld()
    gateway = kit.make_coordinator(world.hass, kit.make_api(world.calls))
    await kit.full_polls(gateway)
    gateway.data.last_seen = POLLED
    world.calls.clear()
    world.add(E1, gateway, title="Gateway Office", host="192.0.2.1")
    ap = SimpleNamespace(data=ap_data(), last_update_success=True)
    world.add(E2, ap, title="AP Hall", host="10.0.0.2")
    world.hass.config_entries.async_loaded_entries = MagicMock(
        side_effect=lambda _domain=None: list(world.entries)
    )
    return world


@contextlib.contextmanager
def patched_core(world: LlmWorld, core: Any = ...) -> Iterator[None]:
    """``enterprise_core.async_get_core`` returns the world's fake core."""
    value = world.core if core is ... else core
    with patch.object(enterprise_core, "async_get_core", lambda _hass: value):
        yield
