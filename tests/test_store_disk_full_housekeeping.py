"""Stores that touch no router, on a disk that does not write (HA 2027.1).

Until Home Assistant 2026.12 ``Store.async_save`` logged a failed write, from
2027.1 it raises. What that means depends on who waits for the write:

- the last write of a module (unload, removal, timer): nobody can act on it,
  so it is logged and the module goes on as it did before 2027.1;
- something a person typed (a device's name, the traffic settings): the
  request fails, and then nothing of it counts in memory either;
- the release check: a write that failed is no failed check and must not ask
  openwrt.org again earlier;
- the log: a position that cannot be stored shows as the log's own problem,
  and what was deleted stays deleted.

The store here raises like 2027.1 does. Names and addresses are invented.
"""

from __future__ import annotations

import json
import logging
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
import test_release_check as release_kit
import test_router_log_engine as log_kit
import test_traffic_engine as traffic_kit
from core_testkit import FakeDisks
from homeassistant.util.file import WriteError
from test_router_log_engine import world  # noqa: F401 - fixture
from test_traffic_engine import _reset_pending, disks  # noqa: F401 - fixtures

from custom_components.openwrt_router import (
    client_engine,
    core_audit,
    device_records,
    diag_store,
    emergency_sheet,
    internet_log_engine,
    net_engine,
    panel_layout,
    placement,
    release_monitor,
    rf_store,
    router_registry,
    security_center,
    version_store,
)

MAC = "02:00:00:00:00:20"


class FullDisk:
    """Every write is refused, as ``Store.async_save`` tells from 2027.1."""

    def __init__(self) -> None:
        self.tried = 0
        self.later: list[Any] = []

    async def async_save(self, _data: Any) -> None:
        self.tried += 1
        raise WriteError("disk full")

    def async_delay_save(self, data_func: Any, _delay: float = 0) -> None:
        self.later.append(data_func)


async def _in_executor(func: Any, *args: Any) -> Any:
    return func(*args)


# --- the last write of a module ---------------------------------------------------------


def _flushing(cls: type, attr: str = "_store", **more: Any) -> tuple[Any, FullDisk]:
    """An object of ``cls`` that has just what its ``async_flush`` reads."""
    disk = FullDisk()
    it = cls.__new__(cls)
    it.__dict__.update(
        {attr: disk, "_data_to_save": lambda: {"k": 1}, "_data": lambda: {"k": 1}},
        **more,
    )
    return it, disk


@pytest.mark.parametrize(
    ("cls", "attr", "more"),
    [
        (client_engine.ClientStability, "_store", {}),
        (core_audit.AuditLog, "_store", {}),
        (diag_store.DiagStore, "_store", {}),
        (net_engine.NetIntelligence, "_store", {}),
        (router_registry.RouterRegistry, "_store", {}),
        (security_center.SecurityCenter, "_store", {}),
        (
            rf_store.RfStore,
            "_store",
            {"hass": SimpleNamespace(async_add_executor_job=_in_executor)},
        ),
        (version_store.VersionStore, "_catalog", {"loaded": True}),
        (
            internet_log_engine.InternetLogEngine,
            "_store",
            {"_unsub_stop": None, "log": SimpleNamespace(dump=lambda: {"k": 1})},
        ),
    ],
)
async def test_the_last_write_of_a_module_never_raises(
    cls: type, attr: str, more: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    it, disk = _flushing(cls, attr, **more)
    with caplog.at_level(logging.WARNING):
        await it.async_flush()
    assert disk.tried == 1
    assert "could not be stored (WriteError)" in caplog.text
    assert "disk full" not in caplog.text


# --- what a person typed ------------------------------------------------------------------


def _records() -> tuple[device_records.DeviceRecords, FullDisk]:
    records = device_records.DeviceRecords.__new__(device_records.DeviceRecords)
    disk = FullDisk()
    records.__dict__.update(
        _store=disk, _records={}, _now=lambda: 1000.0, _security_name=lambda _m: None
    )
    records.get = lambda _mac: None  # type: ignore[method-assign]
    return records, disk


async def test_a_name_that_is_not_on_disk_does_not_count() -> None:
    records, _ = _records()
    with pytest.raises(WriteError):
        await records.async_update(MAC, {"name": "Drucker"})
    assert records._records == {}


async def test_a_name_that_is_not_on_disk_leaves_the_one_before() -> None:
    records, disk = _records()
    working = MagicMock(async_save=AsyncMock())
    records._store = working
    await records.async_update(MAC, {"name": "Drucker"})
    [before] = records._records.values()
    records._store = disk
    with pytest.raises(WriteError):
        await records.async_update(MAC, {"name": "Scanner"})
    assert list(records._records.values()) == [before]
    with pytest.raises(WriteError):
        await records.async_update(MAC, {"name": None})
    assert list(records._records.values()) == [before]


async def test_the_security_center_keeps_its_name_all_the_same(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    records, _ = _records()
    monkeypatch.setattr(
        security_center, "async_get_device_records", lambda _hass: records
    )
    center = security_center.SecurityCenter.__new__(security_center.SecurityCenter)
    center.hass = None
    await center._async_store_name(MAC, "Drucker")
    assert records._records == {}


async def test_notes_and_positions_that_are_not_on_disk_do_not_count() -> None:
    """Unchanged code: these two write first and take over afterwards."""
    sheet = emergency_sheet.EmergencySheet(None, store=FullDisk())  # type: ignore[arg-type]
    before = dict(sheet.notes)
    with pytest.raises(WriteError):
        await sheet.async_save({"router": "Flur"})
    assert sheet.notes == before
    layout = panel_layout.PanelLayout(None, store=FullDisk())  # type: ignore[arg-type]
    with pytest.raises(WriteError):
        await layout.async_save({"gw": {"x": 1, "y": 2}})
    assert layout.offsets == {}


async def test_rooms_that_are_not_on_disk_do_not_count() -> None:
    """Unchanged code: the rooms are taken over after the write."""
    walk = placement.Placement.__new__(placement.Placement)
    walk.__dict__.update(_store=FullDisk(), rooms=[])
    with pytest.raises(WriteError):
        await walk._save([])
    assert walk.rooms == []


async def test_traffic_settings_that_are_not_on_disk_do_not_count(
    disks: FakeDisks,  # noqa: F811
) -> None:
    hass = traffic_kit.make_hass()
    traffic_kit.enabled(disks)
    engine, _coord = await traffic_kit.start(hass)
    engine.store._coarse.async_save = AsyncMock(side_effect=WriteError("disk full"))
    with pytest.raises(WriteError):
        await engine.async_update_settings({"client_sensors": [traffic_kit.CLIENT_A]})
    assert engine.settings == traffic_kit.default_settings()
    assert engine.store.settings == traffic_kit.default_settings()


# --- the release check ----------------------------------------------------------------------


async def test_a_check_that_is_not_stored_is_no_failed_check() -> None:
    fleet = release_kit.Fleet()
    fleet.add("a", release_kit.info("24.10.5"))
    refused = AsyncMock(side_effect=WriteError("disk full"))
    fleet.monitor._store.async_save = refused
    assert len(await fleet.poll()) == 3
    refused.assert_awaited_once()
    assert fleet.verdict(release_kit.info("24.10.5")).reason != "source_unavailable"
    # not asked again after the six hours of a failed check, only after a day
    assert await fleet.poll(release_monitor.RETRY_S) == []
    assert await fleet.poll(release_kit.DAY) == [("index", '"i"')]


# --- the log ----------------------------------------------------------------------------------


async def test_a_position_that_is_not_stored_is_the_logs_problem(
    world: Any,  # noqa: F811
) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(log_kit.E1, log_kit.said("foo: a"))
    working = world.log._store.async_save
    world.log._store.async_save = AsyncMock(side_effect=WriteError("disk full"))
    await world.log.async_flush()
    assert world.log.problem == "write_failed"
    assert (await world.log.async_status())["problem"] == "write_failed"
    world.log._store.async_save = working
    await world.log.async_flush()
    assert world.log.problem is None


async def test_what_was_deleted_from_the_log_stays_deleted(
    world: Any,  # noqa: F811
) -> None:
    await world.log.async_set({"enabled": True})
    for entry in (log_kit.E1, log_kit.E2):
        world.log.observe(entry, log_kit.said("foo: a"))
    await world.log.async_flush()
    later: list[Any] = []
    world.log._store.async_save = AsyncMock(side_effect=WriteError("disk full"))
    world.log._store.async_delay_save = lambda func, _delay=0: later.append(func)
    await world.log.async_forget_router(log_kit.E1)
    assert world.log.files.routers() == [log_kit.E2]
    await world.log.async_clear()
    assert world.log.files.routers() == []
    assert (await world.log.async_status())["bytes"] == 0
    assert len(later) == 2
    assert f'"{log_kit.E1}"' not in json.dumps(later[-1]())
