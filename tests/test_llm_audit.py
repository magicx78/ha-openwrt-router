"""LLM connector v1: audit and rate limit (llm_audit.py).

Against the real enterprise core of ``core_testkit`` (FakeDisks): calls are
summed per tool, user and hour into ``llm_connector.usage_hourly``; only
refusals and failures are single entries; 30 calls per minute and user.
The module key for ``device_ref`` belongs to ``llm_connector`` alone.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from core_testkit import (
    ADMIN_ID,
    OTHER_ADMIN_ID,
    USER_ID,
    FakeDisks,
    FakeEntry,
    add_users,
    core_of,
    make_hass,
    router_data,
    setup_router,
)

from custom_components.openwrt_router import llm_audit
from custom_components.openwrt_router.config_api import async_get_configuration_api

HOUR = 1_800_000_000.0 - (1_800_000_000.0 % 3600)


class Clock:
    def __init__(self) -> None:
        self.t = HOUR + 10.0
        self.mono = 500.0

    def wall(self) -> float:
        return self.t

    def monotonic(self) -> float:
        return self.mono

    def advance(self, seconds: float) -> None:
        self.t += seconds
        self.mono += seconds


@pytest.fixture
def disks() -> Any:
    with FakeDisks().patch() as fake:
        yield fake


async def _world(disks: Any) -> tuple[Any, Any, Clock]:
    hass = make_hass()
    add_users(hass)
    await setup_router(hass, FakeEntry("e1"), router_data())
    clock = Clock()
    audit = llm_audit.LlmAudit(hass, clock=clock.wall, monotonic=clock.monotonic)
    assert await audit.async_bind() is True
    return hass, audit, clock


def _events(hass: Any, event_type: str) -> list[Any]:
    return list(core_of(hass).audit.events(types=[event_type]))


async def test_calls_are_summed_per_tool_user_and_hour(disks) -> None:
    hass, audit, clock = await _world(disks)
    for size in (100, 200, 300):
        audit.record("network_overview", ADMIN_ID, size=size)
    audit.record("network_overview", ADMIN_ID, size=50, error="unknown_router")
    audit.record("find_device", OTHER_ADMIN_ID, size=40)
    assert _events(hass, llm_audit.EVENT_USAGE_HOURLY) == []
    assert audit.summary()["calls_this_hour"] == 5

    clock.advance(3600)
    audit.record("find_device", ADMIN_ID, size=10)
    events = _events(hass, llm_audit.EVENT_USAGE_HOURLY)
    by_tool = {(e.data["tool"], e.actor.user_id): e for e in events}
    assert set(by_tool) == {
        ("network_overview", ADMIN_ID),
        ("find_device", OTHER_ADMIN_ID),
    }
    overview = by_tool[("network_overview", ADMIN_ID)]
    assert overview.data == {
        "tool": "network_overview",
        "hour": "2027-01-15T08:00:00+00:00",
        "calls": 4,
        "errors": 1,
        "bytes": 650,
    }
    assert overview.source == llm_audit.MODULE
    assert audit.summary()["calls_this_hour"] == 1
    audit.close()
    assert len(_events(hass, llm_audit.EVENT_USAGE_HOURLY)) == 3


async def test_the_tick_writes_a_finished_hour_without_a_new_call(disks) -> None:
    hass, audit, clock = await _world(disks)
    audit.record("radio_plan", ADMIN_ID, size=10)
    audit.flush()
    assert _events(hass, llm_audit.EVENT_USAGE_HOURLY) == []  # hour still open
    clock.advance(3600)
    audit.flush()
    [usage] = _events(hass, llm_audit.EVENT_USAGE_HOURLY)
    assert usage.data["calls"] == 1 and audit.summary()["calls_this_hour"] == 0


async def test_refusals_and_failures_are_single_entries(disks) -> None:
    hass, audit, _clock = await _world(disks)
    audit.refused("router_detail", USER_ID, "not_authorized")
    audit.refused("router_detail", USER_ID, "not_authorized")  # deduplicated
    audit.failed("incidents", ADMIN_ID, "internal")
    [refused] = _events(hass, llm_audit.EVENT_CALL_REFUSED)
    assert refused.data == {"tool": "router_detail", "reason": "not_authorized"}
    assert refused.actor.user_id == USER_ID and refused.severity.value == "warning"
    [failed] = _events(hass, llm_audit.EVENT_CALL_FAILED)
    assert failed.data == {"tool": "incidents", "reason": "internal"}
    summary = audit.summary()
    assert summary["refused"] == 2 and summary["failed"] == 1
    assert _events(hass, llm_audit.EVENT_USAGE_HOURLY) == []


async def test_rate_limit_is_thirty_per_minute_and_user(disks) -> None:
    _hass, audit, clock = await _world(disks)
    assert all(audit.allow(ADMIN_ID) for _ in range(30))
    assert audit.allow(ADMIN_ID) is False
    assert audit.allow(OTHER_ADMIN_ID) is True  # per user
    clock.advance(30)
    assert audit.allow(ADMIN_ID) is False
    clock.advance(31)
    assert audit.allow(ADMIN_ID) is True
    assert audit.summary()["rate_limited"] == 2
    # a call without a user shares one bucket and is limited as well
    assert all(audit.allow(None) for _ in range(30))
    assert audit.allow(None) is False


async def test_module_key_is_its_own(disks) -> None:
    hass, audit, _clock = await _world(disks)
    key = await audit.async_device_key()
    assert isinstance(key, bytes) and len(key) == 32
    assert await audit.async_device_key() == key
    api = await async_get_configuration_api(hass, 1)
    reg = api.register_event_prefix("time_machine.", module="time_machine")
    tm_key = await api.async_get_module_key(
        "time_machine", "pseudonym", registration=reg
    )
    assert tm_key != key
    assert llm_audit.MODULE in core_of(hass).audit.registered_modules()


async def test_close_releases_the_prefix(disks) -> None:
    hass, audit, _clock = await _world(disks)
    audit.record("radio_plan", ADMIN_ID, size=10)
    audit.close()
    assert llm_audit.MODULE not in core_of(hass).audit.registered_modules()
    [usage] = _events(hass, llm_audit.EVENT_USAGE_HOURLY)
    assert usage.data["calls"] == 1
    # after close nothing is written and nothing raises
    audit.record("radio_plan", ADMIN_ID, size=10)
    audit.refused("radio_plan", ADMIN_ID, "rate_limited")
    audit.close()
    assert len(core_of(hass).audit.events(types=[llm_audit.EVENT_CALL_REFUSED])) == 0


async def test_without_a_core_nothing_raises() -> None:
    hass = make_hass()
    audit = llm_audit.LlmAudit(hass)
    assert await audit.async_bind() is False
    assert await audit.async_device_key() is None
    audit.record("network_overview", ADMIN_ID, size=1)
    audit.refused("network_overview", None, "not_authorized")
    audit.failed("network_overview", None, "internal")
    assert audit.allow(ADMIN_ID) is True
    audit.close()
    summary = audit.summary()
    assert summary["audit_bound"] is False and summary["refused"] == 1


async def test_audit_entries_hold_ids_and_counts_only(disks) -> None:
    hass, audit, clock = await _world(disks)
    audit.record("find_device", ADMIN_ID, size=123)
    audit.refused("find_device", USER_ID, "rate_limited")
    clock.advance(3600)
    audit.close()
    stored = json.dumps(
        [e.to_dict() for e in core_of(hass).audit.events()], default=str
    )
    for needle in ("02:00:00", "192.0.2.", "hostname", "query"):
        assert needle not in stored


# --- review P2-4 / P2-3: the open hour on stop, and a closed core -------------------------


async def test_flush_open_writes_the_running_hour(disks) -> None:
    hass, audit, _clock = await _world(disks)
    audit.record("radio_plan", ADMIN_ID, size=10)
    audit.flush_open()
    [usage] = _events(hass, llm_audit.EVENT_USAGE_HOURLY)
    assert usage.data["calls"] == 1
    audit.record("radio_plan", ADMIN_ID, size=10)  # still works afterwards
    assert audit.summary()["calls_this_hour"] == 1


async def test_nothing_is_counted_as_written_into_a_closed_core(disks) -> None:
    hass, audit, _clock = await _world(disks)
    audit.record("radio_plan", ADMIN_ID, size=10)
    core_of(hass).close()
    audit.close()
    summary = audit.summary()
    assert summary["hourly_written"] == 0 and summary["audit_unavailable"] == 1


async def test_the_last_hour_reaches_the_store_when_the_last_router_unloads(
    disks,
) -> None:
    """Real order: the LLM wrapper releases the connector BEFORE the inner
    unload closes the core, so the hourly summary is stored."""
    from unittest.mock import AsyncMock, MagicMock, patch

    from homeassistant.config_entries import ConfigEntryState

    import custom_components.openwrt_router as integration
    from custom_components.openwrt_router import enterprise_core, llm_setup
    from custom_components.openwrt_router.const import (
        DATA_LLM_CONNECTOR,
        OPTION_LLM_CONNECTOR_ENABLED,
    )

    hass = make_hass()
    add_users(hass)
    entry = FakeEntry("e1", options={OPTION_LLM_CONNECTOR_ENABLED: True})
    entry.state = ConfigEntryState.LOADED
    await setup_router(hass, entry, router_data())
    hass.config_entries.async_loaded_entries = MagicMock(
        side_effect=lambda _d=None: [
            e for e in hass.entries if e.state is ConfigEntryState.LOADED
        ]
    )

    async def inner_unload(h: Any, e: Any) -> bool:
        await enterprise_core.async_unload_entry_core(h, e)  # closes the core
        return True

    with (
        patch.object(llm_setup, "llm_capable", return_value=True),
        patch.object(llm_setup, "_register_api", AsyncMock(return_value=lambda: None)),
        patch.object(llm_setup, "_track_flush", return_value=lambda: None),
        patch.object(integration, "_async_unload_entry_follow", inner_unload),
    ):
        assert await llm_setup.async_setup_llm_connector(hass, entry) is True
        audit = hass.data[DATA_LLM_CONNECTOR].audit
        audit.record("network_overview", ADMIN_ID, size=10)
        entry.state = ConfigEntryState.UNLOAD_IN_PROGRESS  # as Home Assistant does
        assert await integration.async_unload_entry(hass, entry) is True
    assert audit.summary()["hourly_written"] == 1
    stored = json.dumps([d.data for d in disks.disks.values()], default=str)
    assert llm_audit.EVENT_USAGE_HOURLY in stored
