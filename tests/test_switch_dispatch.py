"""Entry dispatch of the managed SNMP switch (package 3).

A switch entry (``data["device_kind"] == "snmp_switch"``) is set up by
``switch_setup.py`` through the outermost wrappers of ``__init__.py``; router
entries go through the unchanged chain. These tests prove:

* a switch entry never enters the router chain, and a switch entry being
  present changes no router call (recorded with ``full_router_kit``), no
  router unique_id (the 1.49.4 snapshot) and no router poll offset;
* every loop over all entries of the domain skips the switch (its runtime
  data has no ``coordinator`` attribute) or only reads option flags;
* setup raises ``ConfigEntryNotReady`` for a switch that does not answer,
  and unload stops the coordinator.

The device is the simulated switch on 127.0.0.1 (``tests/snmp_switch_kit.py``).
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import fields
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import full_router_kit as kit_router
import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import ConfigEntryNotReady
from test_traffic_engine import _reset_pending  # noqa: F401 - autouse fixture
from test_unique_ids_snapshot_v1494 import EXPECTED, _entry, _uid
from test_wifi_switch_ids_v1492 import _registry

import custom_components.openwrt_router as integration
from custom_components.openwrt_router import PLATFORMS, const, switch_setup
from custom_components.openwrt_router import switch_coordinator as sc
from custom_components.openwrt_router.switch_setup import (
    SWITCH_PLATFORMS,
    SwitchRuntimeData,
)
from tests.snmp_switch_kit import KIT_COMMUNITY, running_switch

SWITCH_ID = "b_switch"


def _switch_entry(host: str = "192.0.2.50", port: int = 161, **kw: Any) -> MagicMock:
    entry = MagicMock()
    entry.entry_id = SWITCH_ID
    entry.title = "TL-SG3424"
    entry.domain = const.DOMAIN
    entry.source = "user"
    entry.disabled_by = None
    entry.pref_disable_polling = False
    entry.state = ConfigEntryState.SETUP_IN_PROGRESS
    entry.data = {
        "device_kind": "snmp_switch",
        "host": host,
        "port": port,
        "community": kw.pop("community", KIT_COMMUNITY),
        "snmp_version": "2c",
    }
    entry.options = kw.pop("options", {})
    return entry


def _hass(loop: asyncio.AbstractEventLoop | None = None) -> MagicMock:
    hass = MagicMock()
    hass.data = {}
    if loop is not None:
        hass.loop = loop
    hass.config_entries.async_forward_entry_setups = AsyncMock()
    hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
    return hass


def _fast_coordinator(hass: Any, entry: Any) -> sc.SwitchCoordinator:
    return sc.SwitchCoordinator(hass, entry, timeout=0.3, retries=0)


# --- contract ----------------------------------------------------------------------------


def test_constants_match_the_switch_coordinator() -> None:
    assert const.CONF_HOST == sc.KEY_HOST
    assert const.CONF_PORT == sc.KEY_PORT
    assert const.CONF_COMMUNITY == sc.KEY_COMMUNITY
    assert const.OPTION_SWITCH_SCAN_INTERVAL == sc.KEY_SCAN_INTERVAL
    assert const.DEFAULT_SNMP_PORT == sc.DEFAULT_PORT
    assert const.DEFAULT_SWITCH_SCAN_INTERVAL == sc.DEFAULT_SCAN_INTERVAL_S
    assert const.SWITCH_SCAN_INTERVAL_MIN == sc.MIN_SCAN_INTERVAL_S
    assert const.SWITCH_SCAN_INTERVAL_MAX == sc.MAX_SCAN_INTERVAL_S
    assert [f.name for f in fields(SwitchRuntimeData)] == [sc.RUNTIME_ATTR]
    assert "coordinator" not in {f.name for f in fields(SwitchRuntimeData)}
    assert SWITCH_PLATFORMS == []  # package 4 adds sensor and binary_sensor
    assert {"community", "bridge_mac"} <= const.DIAGNOSTICS_TO_REDACT


def test_is_switch_entry() -> None:
    assert const.is_switch_entry(_switch_entry())
    for data in ({}, {"host": "x"}, {"device_kind": "router"}, None):
        assert not const.is_switch_entry(SimpleNamespace(data=data))
    assert not const.is_switch_entry(MagicMock())  # data is no mapping
    assert const.switch_unique_id(" Switch.LAN ", 161) == "snmp_switch.lan_161"


# --- dispatch ----------------------------------------------------------------------------


async def test_switch_entry_skips_router_chain() -> None:
    hass = _hass()
    router_chain = AsyncMock(side_effect=AssertionError("router chain entered"))
    async with running_switch("tl_sg3424") as kit:
        entry = _switch_entry(kit.host, kit.port)
        with (
            patch.object(integration, "_async_setup_entry_router", router_chain),
            patch.object(integration, "_async_unload_entry_router", router_chain),
            patch.object(integration, "_async_remove_entry_router", router_chain),
            patch.object(integration, "OpenWrtAPI", side_effect=AssertionError),
            patch.object(switch_setup, "SwitchCoordinator", _fast_coordinator),
        ):
            assert await integration.async_setup_entry(hass, entry) is True
            runtime = entry.runtime_data
            assert isinstance(runtime, SwitchRuntimeData)
            assert getattr(runtime, "coordinator", None) is None
            data = runtime.switch_coordinator.data
            assert data["reachable"] is True and data["complete"] is True
            assert await integration.async_unload_entry(hass, entry) is True
            await integration.async_remove_entry(hass, entry)
        assert set(kit.pdus()) <= {"get", "getnext", "getbulk"}
    router_chain.assert_not_called()
    hass.config_entries.async_forward_entry_setups.assert_awaited_once_with(entry, [])

    # A switch entry being present changes no router call: the recorded
    # ubus calls of two full router polls are the same with and without it.
    async def router_calls(entries: list[Any]) -> list[tuple[str, str, dict]]:
        hass_poll, _, _ = await _registry()
        hass_poll.config_entries.async_entries = MagicMock(return_value=entries)
        hass_poll.config_entries.async_loaded_entries = MagicMock(return_value=entries)
        calls: list[tuple[str, str, dict]] = []
        coordinator = kit_router.make_coordinator(hass_poll, kit_router.make_api(calls))
        await kit_router.full_polls(coordinator)
        return calls

    switch = _switch_entry()
    switch.runtime_data = SwitchRuntimeData(switch_coordinator=MagicMock())
    router = SimpleNamespace(entry_id="router", data={"host": "192.0.2.1"})
    without = await router_calls([router])
    with_switch = await router_calls([router, switch])
    assert without and with_switch == without


async def test_router_unique_ids_unchanged_with_switch_entry() -> None:
    """The 1.49.4 snapshot (109 ids, modules off) with a loaded switch entry."""
    hass, _, _ = await _registry()
    hass.async_create_task = MagicMock(side_effect=lambda coro, *a, **k: coro.close())
    api = kit_router.make_api()
    coordinator = kit_router.make_coordinator(hass, api)
    await kit_router.full_polls(coordinator)
    entry = _entry(api, coordinator, {})
    switch = _switch_entry()
    switch.state = ConfigEntryState.LOADED
    switch.runtime_data = SwitchRuntimeData(
        switch_coordinator=SimpleNamespace(data={"host": "192.0.2.50"})
    )
    hass.config_entries.async_entries = MagicMock(return_value=[entry, switch])
    hass.config_entries.async_loaded_entries = MagicMock(return_value=[entry, switch])
    found: dict[str, list[str]] = {}
    for platform in PLATFORMS:
        module = __import__(
            f"custom_components.openwrt_router.{platform.value}", fromlist=["x"]
        )
        added: list[Any] = []
        await module.async_setup_entry(
            hass, entry, lambda ents, *a, _into=added, **k: _into.extend(ents)
        )
        found[platform.value] = [_uid(e) for e in added]
    assert found == EXPECTED
    assert sum(len(v) for v in found.values()) == 109


async def test_router_poll_offsets_unchanged() -> None:
    def router(entry_id: str) -> MagicMock:
        entry = MagicMock()
        entry.entry_id = entry_id
        entry.title = entry_id
        entry.source = "user"
        entry.disabled_by = None
        entry.data = {
            "host": "192.0.2.1",
            "port": 80,
            "username": "root",
            "password": "pw",
            "protocol": "http",
        }
        return entry

    async def offset_of(target: Any, entries: list[Any]) -> int:
        hass = MagicMock()  # like tests/test_init.py (no real hass.data)
        hass.config_entries.async_forward_entry_setups = AsyncMock()
        hass.config_entries.async_entries = MagicMock(return_value=entries)
        coordinator = MagicMock()
        coordinator.async_config_entry_first_refresh = AsyncMock()
        api = AsyncMock()
        api.reset_acl_blocked = MagicMock()
        with (
            patch.object(integration, "async_get_clientsession"),
            patch.object(integration, "OpenWrtAPI", return_value=api),
            patch.object(
                integration, "OpenWrtCoordinator", return_value=coordinator
            ) as make,
            patch(
                "custom_components.openwrt_router.acl_provisioning."
                "ensure_acl_respecting_offer",
                AsyncMock(return_value=False),
            ),
        ):
            assert await integration.async_setup_entry(hass, target) is True
        return make.call_args.kwargs["poll_offset_seconds"]

    a, c = router("a_router"), router("c_router")
    switch = _switch_entry()  # "b_switch" sorts between the two routers
    for target in (a, c):
        assert await offset_of(target, [a, c]) == await offset_of(
            target, [a, switch, c]
        )
    assert await offset_of(c, [a, switch, c]) == 30  # 1 of 2 slots in 60 s


async def test_switch_not_ready_when_no_answer() -> None:
    hass = _hass()
    made: list[sc.SwitchCoordinator] = []

    def coordinator(h: Any, e: Any) -> sc.SwitchCoordinator:
        made.append(_fast_coordinator(h, e))
        return made[-1]

    async with running_switch("tl_sg3424") as kit:
        entry = _switch_entry(kit.host, kit.port, community="wrong-Comm-xyz")
        with (
            patch.object(switch_setup, "SwitchCoordinator", coordinator),
            pytest.raises(ConfigEntryNotReady) as err,
        ):
            await integration.async_setup_entry(hass, entry)
        assert kit.requests
    assert "wrong-Comm-xyz" not in str(err.value)
    assert made[0]._shutdown_requested is True
    hass.config_entries.async_forward_entry_setups.assert_not_called()


async def test_switch_unload_cleans_up() -> None:
    loop = asyncio.get_running_loop()
    hass = _hass(loop)
    tasks_before = asyncio.all_tasks()
    async with running_switch("tl_sg3424") as kit:
        entry = _switch_entry(kit.host, kit.port)
        with patch.object(switch_setup, "SwitchCoordinator", _fast_coordinator):
            assert await integration.async_setup_entry(hass, entry) is True
        coordinator = entry.runtime_data.switch_coordinator
        # No entities yet (package 4), so no listener: Home Assistant
        # schedules the next poll only once something listens.
        assert coordinator._unsub_refresh is None
        unsub = coordinator.async_add_listener(lambda: None)
        assert coordinator._unsub_refresh is not None  # next poll scheduled
        assert await integration.async_unload_entry(hass, entry) is True
    hass.config_entries.async_unload_platforms.assert_awaited_once_with(entry, [])
    assert coordinator._unsub_refresh is None
    assert coordinator._shutdown_requested is True
    unsub()
    await asyncio.sleep(0)
    assert asyncio.all_tasks() <= tasks_before | {asyncio.current_task()}


# --- fleet loops -------------------------------------------------------------------------


async def test_fleet_loops_skip_switch() -> None:
    """Every loop over all entries of the domain, with a loaded switch entry
    (and no router): nothing of the switch shows up, nothing fails."""
    from custom_components.openwrt_router import (
        device_tracker,
        enterprise_core,
        fleet,
        heal_engine,
        tm_engine,
        tm_query,
        tm_sources,
        tm_state,
        topology_mesh,
        traffic_entities,
        traffic_topology,
        wifi_rf_entities,
    )

    switch = _switch_entry()
    switch.state = ConfigEntryState.LOADED
    switch.runtime_data = SwitchRuntimeData(
        switch_coordinator=SimpleNamespace(
            data={"entry_id": SWITCH_ID, "host": "192.0.2.50", "ports": []},
            last_update_success=True,
        )
    )
    hass = _hass()
    hass.config_entries.async_entries = MagicMock(return_value=[switch])
    hass.config_entries.async_loaded_entries = MagicMock(return_value=[switch])

    # topology_mesh.build_mesh_snapshot: no node, edge or client of the switch
    mesh = topology_mesh.build_mesh_snapshot(hass)
    text = json.dumps(mesh, default=str)
    assert SWITCH_ID not in text and "192.0.2.50" not in text
    assert not mesh.get("nodes")

    # fleet.py: radios, DHCP context, usteer names, client counts
    assert fleet.collect_radios(hass) == []
    assert fleet.dhcp_context(hass) is None
    assert fleet.usteer_node_info(hass) == {}
    assert fleet.client_counts(hass, "aa:bb:cc:dd:ee:ff") is None

    # device_tracker: presence on the other routers
    tracker = SimpleNamespace(hass=hass, coordinator=object())
    assert device_tracker.OpenWrtClientTrackerEntity._other_coordinators(tracker) == []

    # traffic_topology: node id -> router id
    engine = MagicMock()
    engine.router_id_for_entry = MagicMock(return_value="rid")
    assert traffic_topology._entry_router_ids(hass, engine) == {}

    # tm_sources: router map (the registry has no router id for the switch)
    registry = MagicMock()
    registry.router_id_for_entry = MagicMock(return_value=None)
    with patch.object(
        enterprise_core,
        "async_get_core",
        return_value=SimpleNamespace(registry=registry),
    ):
        router_map = tm_sources.build_router_map(hass)
    assert dict(router_map.by_entry) == {}

    # enterprise_core: the switch id is only a "known" entry id (it keeps
    # router records from being orphaned; it creates none)
    assert [e.entry_id for e in enterprise_core._domain_entries(hass)] == [SWITCH_ID]

    # heal_engine: fleet switch (on by default) and loaded routers
    assert heal_engine.self_healing_enabled(hass) is True
    assert heal_engine._loaded_entry_ids(hass) == []

    # option flags only: the switch has none of them on
    assert wifi_rf_entities._entry_switches(hass) == {SWITCH_ID: False}
    assert traffic_entities._all_entries_off(hass) is True
    assert tm_query.time_machine_enabled(hass) is False
    assert tm_engine.fleet_option(hass, "time_machine_clients") is False
    assert await tm_state._versions(hass, True) == (
        None,
        tm_state.REASON_MODULE_OFF,
        False,
    )
