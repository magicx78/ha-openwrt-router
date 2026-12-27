"""Fleet maintenance over ``intelligence/settings`` in the audit log.

The real settings route and Network Intelligence engine against the real
enterprise core of ``core_testkit`` (FakeDisks): one entry per start, move
and end (who, when, scope, duration), none when nothing changed, and the
maintenance applies even when the entry cannot be written.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from core_testkit import (
    ADMIN_ID,
    FakeDisks,
    FakeEntry,
    add_users,
    bus_events,
    core_of,
    make_hass,
    router_data,
    setup_router,
)
from homeassistant.components.http import KEY_HASS_USER
from test_net_correlation import Clock
from test_net_engine import FakeDisk, FakeStore
from test_net_panel_api import Req

from custom_components.openwrt_router import net_audit, net_engine, topology_panel
from custom_components.openwrt_router.net_audit import (
    EVENT_MAINTENANCE_ENDED,
    EVENT_MAINTENANCE_SET,
    fleet_maintenance_event,
)
from custom_components.openwrt_router.net_engine import NetIntelligence
from custom_components.openwrt_router.topology_panel import OpenWrtIntelSettingsView

T0 = 1_763_280_000.0


@pytest.fixture
async def world() -> Any:
    clock = Clock()
    clock.now = T0
    disk = FakeDisk()
    with (
        FakeDisks().patch(),
        patch.object(net_engine, "time", clock),
        patch.object(topology_panel, "time", clock),
        patch.object(net_engine, "async_call_later", lambda *a: lambda: None),
        patch.object(net_engine, "Store", lambda *a, **kw: FakeStore(disk, *a, **kw)),
    ):
        hass = make_hass()
        add_users(hass)
        await setup_router(hass, FakeEntry("e1"), router_data())
        engine = NetIntelligence(hass)
        await engine.async_load()
        hass.data[net_engine._DATA_KEY] = engine
        yield SimpleNamespace(hass=hass, engine=engine, clock=clock)


async def _post(world: Any, patch_: Any, *, admin: bool = True) -> int:
    request = Req(world.hass, body=patch_)
    request[KEY_HASS_USER] = SimpleNamespace(is_admin=admin, id=ADMIN_ID)
    return (await OpenWrtIntelSettingsView().post(request)).status


async def _fleet_until(world: Any, until: float | None) -> int:
    return await _post(world, {"maintenance": {"fleet_until": until}})


def _entries(world: Any) -> list[Any]:
    return list(
        core_of(world.hass).audit.events(
            types=[EVENT_MAINTENANCE_SET, EVENT_MAINTENANCE_ENDED]
        )
    )


async def test_start_move_and_end_write_one_entry_each(world: Any) -> None:
    assert await _fleet_until(world, T0 + 3600) == 200
    world.clock.now = T0 + 600
    assert await _fleet_until(world, T0 + 7200) == 200
    world.clock.now = T0 + 1200
    assert await _fleet_until(world, None) == 200

    entries = _entries(world)
    assert [(e.type, e.data) for e in entries] == [
        (
            EVENT_MAINTENANCE_SET,
            {
                "scope": "fleet",
                "until": T0 + 3600,
                "duration_s": 3600,
                "previous_until": None,
            },
        ),
        (
            EVENT_MAINTENANCE_SET,
            {
                "scope": "fleet",
                "until": T0 + 7200,
                "duration_s": 6600,
                "previous_until": T0 + 3600,
            },
        ),
        (
            EVENT_MAINTENANCE_ENDED,
            {"scope": "fleet", "planned_until": T0 + 7200, "remaining_s": 6000},
        ),
    ]
    for entry in entries:
        assert entry.actor.kind.value == "user"
        assert entry.actor.user_id == ADMIN_ID
        assert entry.router_id is None and entry.entry_id is None  # the fleet
        assert entry.ts is not None
        assert entry.result.value == "success"


async def test_the_bus_never_carries_the_user_id(world: Any) -> None:
    await _fleet_until(world, T0 + 3600)
    published = bus_events(world.hass, EVENT_MAINTENANCE_SET)
    assert len(published) == 1
    assert ADMIN_ID not in json.dumps(published, default=str)


async def test_nothing_is_written_when_the_maintenance_does_not_change(
    world: Any,
) -> None:
    assert await _post(world, {"max_events": 100}) == 200
    assert await _fleet_until(world, None) == 200  # none was running
    assert await _fleet_until(world, T0 - 60) == 200  # already over
    assert _entries(world) == []
    await _fleet_until(world, T0 + 3600)
    await _fleet_until(world, T0 + 3600)  # the same end again
    assert len(_entries(world)) == 1
    world.clock.now = T0 + 4000  # ran out by itself, then cleared
    await _fleet_until(world, None)
    assert len(_entries(world)) == 1


async def test_refused_changes_write_nothing(world: Any) -> None:
    assert await _fleet_until(world, "tomorrow") == 400  # type: ignore[arg-type]
    change = {"maintenance": {"fleet_until": T0 + 3600}}
    assert await _post(world, change, admin=False) == 403
    assert _entries(world) == []


async def test_without_a_core_the_maintenance_still_applies(
    world: Any, caplog: pytest.LogCaptureFixture
) -> None:
    core_of(world.hass).close()
    assert await _fleet_until(world, T0 + 3600) == 200
    assert world.engine.fleet_maintenance_until() == T0 + 3600
    assert "audit entry not written (ConfigApiError)" in caplog.text


async def test_the_event_prefix_is_released_again(world: Any) -> None:
    await _fleet_until(world, T0 + 3600)
    assert net_audit.MODULE not in core_of(world.hass).audit.registered_modules()


def test_a_huge_end_stays_a_float() -> None:
    """An int beyond 64 bit could not be written to the audit store."""
    change = fleet_maintenance_event(None, 10**30, T0)
    assert change is not None
    assert isinstance(change[1]["until"], float)
    assert isinstance(change[1]["duration_s"], float)
