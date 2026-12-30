"""Internet log in Home Assistant: polls in, store, route."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.openwrt_router import internet_log_engine as mod
from custom_components.openwrt_router import topology_panel
from custom_components.openwrt_router.api import OpenWrtTimeoutError
from custom_components.openwrt_router.coordinator import (
    OpenWrtCoordinator,
    OpenWrtCoordinatorData,
)
from custom_components.openwrt_router.topology_panel import (
    KEY_HASS,
    KEY_HASS_USER,
    OpenWrtInternetLogView,
)

T0 = 1_800_000_000.0
STRONG = {"connected": True, "wan_found": True, "interface": "wan", "proto": "dhcp"}


class FakeStore:
    disk: dict[str, Any] = {}
    delayed: list[tuple[Any, float]] = []

    def __init__(self, _hass: Any, _version: int, key: str) -> None:
        self.key = key

    async def async_load(self) -> Any:
        return self.disk.get(self.key)

    async def async_save(self, data: Any) -> None:
        self.disk[self.key] = json.loads(json.dumps(data))

    def async_delay_save(self, build: Any, delay: float) -> None:
        self.delayed.append((build, delay))


@pytest.fixture
def clock():
    FakeStore.disk, FakeStore.delayed = {}, []
    now = SimpleNamespace(t=T0)
    utc = SimpleNamespace(
        utcnow=lambda: SimpleNamespace(timestamp=lambda: now.t),
    )
    with (
        patch.object(mod, "Store", FakeStore),
        patch.object(mod, "dt_util", utc),
        patch.object(mod, "time", SimpleNamespace(monotonic=lambda: now.t)),
    ):
        yield now


def make_hass(*entries: str) -> MagicMock:
    hass = MagicMock()
    hass.data = {}
    hass.async_create_background_task = lambda coro, name: asyncio.ensure_future(coro)
    hass.config_entries.async_entries.return_value = [
        SimpleNamespace(entry_id=e, disabled_by=None) for e in entries
    ]
    return hass


def entry(entry_id: str) -> Any:
    return SimpleNamespace(entry_id=entry_id, data={"host": "192.0.2.1"})


def poll(ping: float | None, wan: dict[str, Any] | None = None, checked: bool = True):
    data = OpenWrtCoordinatorData()
    data.ping_ms, data.ping_checked = ping, checked
    data.wan_status = STRONG if wan is None else wan
    data.wan_connected = bool(data.wan_status.get("connected"))
    data.uptime = 1_000_000
    return data


def coordinator() -> Any:
    coord = SimpleNamespace(data=None, update_interval=None, observer=None)
    coord.attach_poll_observer = lambda cb: setattr(coord, "observer", cb)
    return coord


async def test_polls_store_and_reload(clock: Any) -> None:
    hass, coord = make_hass("gw"), coordinator()
    coord.data = poll(None, checked=False)  # the first refresh tests nothing
    await mod.async_setup_internet_log(hass, entry("gw"), coord)
    log = mod.async_get_internet_log(hass)
    assert log is not None and log.log.since is None
    for ping in (12.0, 12.0, None, None, 12.0):
        clock.t += 60
        coord.observer(poll(ping))
    with patch.object(mod, "async_help_internet", AsyncMock(return_value=None)):
        for _ in range(2):
            clock.t += 60
            coord.observer(None)  # the main router is silent
            await log.async_settle()
    report = log.report(0, clock.t)
    assert (report["offline_s"], report["router_s"]) == (120, 60)

    await mod.async_unload_internet_log(hass, "gw")
    assert mod.async_get_internet_log(hass) is None
    clock.t += 500
    coord = coordinator()
    await mod.async_setup_internet_log(hass, entry("gw"), coord)
    coord.observer(poll(12.0))
    report = mod.async_get_internet_log(hass).report(0, clock.t)
    assert (report["offline_s"], report["unmeasured_s"]) == (120, 500)
    assert (report["response"]["tests"], report["response"]["missed"]) == (6, 2)
    assert report["response"]["avg_ms"] == 12


async def test_a_silent_main_router_is_no_proof_of_an_outage(clock: Any) -> None:
    """The poll failed, so nobody tested the internet: Home Assistant tests itself."""
    hass, coord = make_hass("gw"), coordinator()
    await mod.async_setup_internet_log(hass, entry("gw"), coord)
    engine = mod.async_get_internet_log(hass)
    coord.observer(poll(12.0))
    with patch.object(mod, "async_help_internet", AsyncMock(return_value=18.0)) as test:
        for _ in range(3):
            clock.t += 60
            coord.observer(None)
            await engine.async_settle()
    assert test.await_count == 3, "one test per failed poll, no loop of its own"
    report = engine.report(0, clock.t)
    # the internet answered all the time: neither an outage nor "router"
    assert (report["offline_s"], report["router_s"]) == (0, 0)
    assert engine.log.state_at(clock.t)[0] == "online"
    assert engine.current_test(clock.t) == 18.0
    # the measurement ages: later it is no current one any more
    assert engine.current_test(clock.t + mod.ALONE_VALID_S + 1) is mod.NO_TEST


async def test_a_silent_main_router_without_internet_is_booked(clock: Any) -> None:
    hass, coord = make_hass("gw"), coordinator()
    await mod.async_setup_internet_log(hass, entry("gw"), coord)
    engine = mod.async_get_internet_log(hass)
    coord.observer(poll(12.0))
    with patch.object(mod, "async_help_internet", AsyncMock(return_value=None)):
        for _ in range(2):
            clock.t += 60
            coord.observer(None)
            await engine.async_settle()
    assert engine.report(0, clock.t)["router_s"] == 60
    assert engine.log.state_at(clock.t)[0] == "unreachable"
    assert engine.current_test(clock.t) is None, "tested, no answer"


async def test_router_silent_first_then_no_internet_is_no_proven_outage(
    clock: Any,
) -> None:
    """The log forgot the silent router while the internet answered. When the
    answers stop, the router is still silent: "not reachable", no outage."""
    hass, coord = make_hass("gw"), coordinator()
    await mod.async_setup_internet_log(hass, entry("gw"), coord)
    engine = mod.async_get_internet_log(hass)
    coord.observer(poll(12.0))
    for answer, polls in ((18.0, 3), (None, 3)):
        with patch.object(mod, "async_help_internet", AsyncMock(return_value=answer)):
            for _ in range(polls):
                clock.t += 60
                coord.observer(None)
                await engine.async_settle()
    report = engine.report(0, clock.t)
    assert report["offline_s"] == 0
    assert engine.log.state_at(clock.t)[0] == "unreachable"


async def test_a_broken_own_test_is_no_current_result(clock: Any) -> None:
    hass, coord = make_hass("gw"), coordinator()
    await mod.async_setup_internet_log(hass, entry("gw"), coord)
    engine = mod.async_get_internet_log(hass)
    coord.observer(poll(12.0))
    for answer in (AsyncMock(return_value=18.0), AsyncMock(side_effect=RuntimeError)):
        with patch.object(mod, "async_help_internet", answer):
            clock.t += 60
            coord.observer(None)
            await engine.async_settle()
    assert engine.current_test(clock.t) is mod.NO_TEST


async def test_silent_access_point_books_nothing(clock: Any) -> None:
    hass, coord = make_hass("ap"), coordinator()
    await mod.async_setup_internet_log(hass, entry("ap"), coord)
    coord.observer(poll(12.0, wan={"wan_found": False}))
    clock.t += 60
    coord.observer(None)
    log = mod.async_get_internet_log(hass).log
    assert log.last_at == T0 and log.gateways == {}


async def test_one_router_less_keeps_the_log(clock: Any) -> None:
    hass = make_hass("gw", "ap")
    for name in ("gw", "ap"):
        await mod.async_setup_internet_log(hass, entry(name), coordinator())
    await mod.async_unload_internet_log(hass, "gw")
    assert mod.async_get_internet_log(hass) is not None
    assert FakeStore.disk == {}


async def test_writes_are_throttled_and_stop_writes_the_last_state(clock: Any) -> None:
    hass, coord = make_hass("gw"), coordinator()
    await mod.async_setup_internet_log(hass, entry("gw"), coord)
    for _ in range(60):
        coord.observer(poll(12.0))
        clock.t += 60
    assert len(FakeStore.delayed) <= 7
    stop = hass.bus.async_listen_once.call_args[0][1]
    stop(None)
    build, delay = FakeStore.delayed[-1]
    assert delay == 0 and build()["last_at"] == clock.t - 60


async def test_coordinator_reports_every_poll_also_repeated_failures() -> None:
    coord = OpenWrtCoordinator.__new__(OpenWrtCoordinator)
    coord.name, coord.api, coord.poll_running = "x", SimpleNamespace(), False
    seen: list[Any] = []
    coord.attach_poll_observer(seen.append)
    good = OpenWrtCoordinatorData()
    results = [good, UpdateFailed("a"), OpenWrtTimeoutError("b")]

    async def one() -> Any:
        result = results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    coord._async_poll = one
    assert await coord._async_update_data() is good
    for error in (UpdateFailed, OpenWrtTimeoutError):
        with pytest.raises(error):
            await coord._async_update_data()
    assert seen == [good, None, None]

    # a broken observer never costs a poll
    coord.attach_poll_observer(MagicMock(side_effect=ValueError))
    results.append(good)
    assert await coord._async_update_data() is good


class Req(dict):
    def __init__(self, hass: Any, admin: bool = True, **query: str) -> None:
        super().__init__()
        self.app = {KEY_HASS: hass}
        self[KEY_HASS_USER] = SimpleNamespace(is_admin=admin)
        self.query = query


async def test_route(clock: Any) -> None:
    view = OpenWrtInternetLogView()
    assert view.name in {v.name for v in topology_panel._api_views()}
    hass, coord = make_hass("gw"), coordinator()
    assert (await view.get(Req(hass))).status == 503
    await mod.async_setup_internet_log(hass, entry("gw"), coord)
    coord.observer(poll(12.0))
    clock.t += 60
    coord.observer(poll(12.0))
    with patch.object(topology_panel, "time", SimpleNamespace(time=lambda: clock.t)):
        answer = await view.get(Req(hass, days="7"))
        assert answer.status == 200
        assert json.loads(answer.body)["online_s"] == 60
        # no address, name or id of a router in it
        assert b"192.0.2" not in answer.body and b"gw" not in answer.body
        assert (await view.get(Req(hass, admin=False))).status == 403
        for bad in ("0", "401", "x", "-1", "²", "9" * 50):
            assert (await view.get(Req(hass, days=bad))).status == 400
