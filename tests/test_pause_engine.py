"""Internet pause: the controller against a simulated gateway.

The real ``OpenWrtAPI`` talks to ``pause_router.PauseRouter`` over a fake HTTP
session: login, renewal, refusals, lost answers, reboot and Home Assistant
outages, all on one simulated clock.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from core_testkit import FakeCoordinator, FakeEntry, make_hass
from homeassistant.exceptions import HomeAssistantError
from pause_router import PauseRouter

from custom_components.openwrt_router import heal_guard
from custom_components.openwrt_router import pause_engine as pe
from custom_components.openwrt_router.const import (
    OPTION_INTERNET_PAUSE_DEVICES,
    OPTION_INTERNET_PAUSE_ENABLED,
    OPTION_INTERNET_PAUSE_OWN_MACS,
)
from custom_components.openwrt_router.pause_model import PauseDevice, PauseState

A, B, C = "02:00:00:00:00:0a", "02:00:00:00:00:0b", "02:00:00:00:00:0c"
TABLET = PauseDevice("tablet", "Tablet", (A, B))
CONSOLE = PauseDevice("console", "Konsole", (C,))


class SaveStore:
    """An HA ``Store`` that outlives the controller."""

    def __init__(self) -> None:
        self.data: Any = None

    async def async_load(self) -> Any:
        return self.data

    async def async_save(self, data: Any) -> None:
        self.data = data


class World:
    """One gateway, one Home Assistant that can be restarted."""

    def __init__(self) -> None:
        self.router = PauseRouter()
        self.store = SaveStore()
        self.protected: set[str] = set()
        self.start()

    def start(self) -> None:
        self.c = pe.PauseController(
            make_hass(),
            "gw",
            self.router.api(),
            (TABLET, CONSOLE),
            protected=lambda: frozenset(self.protected),
            store=self.store,
            now=self.router.now,
        )

    async def restart(self) -> None:
        self.start()
        await self.c.async_load()
        await self.c.async_sync()

    async def run(self, seconds: int, *, poll: int = 60) -> None:
        for _ in range(0, seconds, poll):
            self.router.clock += poll
            await self.c.async_sync()

    def states(self) -> tuple[PauseState, PauseState]:
        return self.c.state("tablet"), self.c.state("console")


@pytest.fixture
async def world() -> World:
    w = World()
    await w.restart()
    return w


ONLINE, PAUSED, UNKNOWN = PauseState.ONLINE, PauseState.PAUSED, PauseState.UNKNOWN


async def test_pause_and_resume(world: World) -> None:
    changes: list[int] = []
    world.c.async_add_listener(lambda: changes.append(1))
    assert world.states() == (ONLINE, ONLINE)
    await world.c.async_set("tablet", True)
    assert world.router.active() == {A, B}
    assert world.states() == (PAUSED, ONLINE)
    assert world.store.data == {"paused": ["tablet"]}
    await world.c.async_set("tablet", False)
    assert world.router.active() == set()
    assert world.states() == (ONLINE, ONLINE)
    assert world.store.data == {"paused": []}
    assert len(changes) == 2


async def test_without_a_pause_no_call_per_poll(world: World) -> None:
    assert world.router.calls == [("status", "")]
    await world.run(3600)
    assert world.router.calls == [("status", "")]
    assert world.states() == (ONLINE, ONLINE)


async def test_a_pause_is_renewed_for_as_long_as_wished(world: World) -> None:
    await world.c.async_set("console", True)
    for _ in range(12):
        await world.run(3600, poll=300)
        assert world.router.active() == {C}
        assert world.c.state("console") is PAUSED
    renewals = world.router.calls.count(("pause", C))
    assert 12 * 5 <= renewals <= 12 * 7  # about every ten minutes


async def test_home_assistant_gone_gives_the_internet_back(world: World) -> None:
    await world.c.async_set("console", True)
    world.router.clock += 1801  # nobody renews
    assert world.router.active() == set()


async def test_a_restart_keeps_the_pause(world: World) -> None:
    await world.c.async_set("console", True)
    world.router.clock += 120
    await world.restart()
    assert world.c.state("console") is PAUSED
    await world.run(3600)
    assert world.router.active() == {C}


async def test_a_router_reboot_is_repaired_on_the_next_poll(world: World) -> None:
    await world.c.async_set("console", True)
    world.router.reboot()
    assert world.router.active() == set()
    await world.run(60)
    assert world.router.active() == {C}
    assert world.c.state("console") is PAUSED


async def test_offline_pause_fails_and_is_no_wish(world: World) -> None:
    world.router.faults["pause"] = "offline"
    with pytest.raises(pe.PauseError, match="no_answer"):
        await world.c.async_set("console", True)
    assert not world.c.wished("console")
    assert world.c.state("console") is UNKNOWN
    world.router.faults.clear()
    await world.run(60)
    assert world.router.active() == set()
    assert world.c.state("console") is ONLINE
    assert world.c.last_error is None


async def test_a_lost_answer_does_not_leave_a_secret_pause(world: World) -> None:
    world.router.faults["pause"] = "lost"
    with pytest.raises(pe.PauseError):
        await world.c.async_set("tablet", True)
    assert world.router.active() == {A}  # carried out, but nobody knows
    assert world.c.state("tablet") is UNKNOWN
    await world.run(60)
    assert world.router.active() == set()
    assert world.c.state("tablet") is ONLINE


async def test_a_failed_resume_is_repeated(world: World) -> None:
    await world.c.async_set("console", True)
    world.router.faults["resume"] = "offline"
    with pytest.raises(pe.PauseError):
        await world.c.async_set("console", False)
    assert world.c.state("console") is UNKNOWN
    assert world.store.data == {"paused": []}  # also after a restart
    await world.run(120)
    assert world.c.last_error == "no_answer"
    world.router.faults.clear()
    await world.run(60)
    assert world.router.active() == set()
    assert world.c.state("console") is ONLINE


async def test_an_old_answer_proves_nothing(world: World) -> None:
    await world.c.async_set("console", True)
    world.router.faults["status"] = "offline"
    await world.run(900)
    assert world.c.state("console") is PAUSED
    await world.run(60)
    assert world.c.state("console") is UNKNOWN


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda r: setattr(r, "installed", False), "not_installed"),
        (lambda r: setattr(r, "allowed", False), "not_installed"),
        (
            lambda r: r.faults.update(pause={"ok": False, "error": "no_wan"}),
            "no_wan",
        ),
        (lambda r: r.faults.update(pause={"ok": True}), "bad_answer"),
        (
            lambda r: r.faults.update(
                pause={"ok": True, "api": 1, "wan": [], "paused": []}
            ),
            "not_confirmed",
        ),
    ],
)
async def test_refusals_are_visible(world: World, change: Any, reason: str) -> None:
    change(world.router)
    with pytest.raises(pe.PauseError, match=reason):
        await world.c.async_set("console", True)
    assert world.c.last_error == reason
    assert not world.c.wished("console")


async def test_protected_addresses(world: World) -> None:
    world.protected = {B}
    with pytest.raises(pe.PauseError, match="protected"):
        await world.c.async_set("tablet", True)
    assert ("pause", A) not in world.router.calls
    # a paused device that turns out to be a router is lifted
    await world.c.async_set("console", True)
    world.protected = {C}
    await world.run(60)
    assert world.router.active() == set()


async def test_clear_lifts_everything(world: World) -> None:
    await world.c.async_set("tablet", True)
    await world.c.async_set("console", True)
    await world.c.async_clear()
    assert world.router.active() == set()
    assert world.states() == (ONLINE, ONLINE)
    await world.run(3600)
    assert world.router.active() == set()


async def test_unknown_device(world: World) -> None:
    with pytest.raises(pe.PauseError, match="unknown_device"):
        await world.c.async_set("nobody", True)
    assert world.c.state("nobody") is UNKNOWN


async def test_a_wish_for_a_removed_device_is_forgotten(world: World) -> None:
    world.store.data = {"paused": ["gone", 3, "console"]}
    await world.restart()
    assert world.router.active() == {C}


@pytest.mark.parametrize(
    ("method", "args"),
    [
        ("reboot", {}),
        ("status", {"mac": A}),
        ("pause", {"mac": A}),
        ("resume", {}),
        ("clear", {"seconds": 5}),
    ],
)
async def test_the_api_sends_only_the_four_calls(method: str, args: dict) -> None:
    router = PauseRouter()
    with pytest.raises(ValueError):
        await router.api().async_internet_pause(method, **args)
    assert router.calls == []


# --- wiring -----------------------------------------------------------------


def _entry(router: PauseRouter, options: dict[str, Any]) -> Any:
    entry = FakeEntry("gw", options=options)
    coordinator = FakeCoordinator(SimpleNamespace())
    coordinator.api = router.api()
    entry.runtime_data = SimpleNamespace(coordinator=coordinator)
    return entry


ON = {
    OPTION_INTERNET_PAUSE_ENABLED: True,
    OPTION_INTERNET_PAUSE_DEVICES: [{"id": "console", "name": "K", "macs": [C]}],
}


@pytest.mark.parametrize(
    ("released", "options"),
    [(False, ON), (True, {}), (True, ON | {OPTION_INTERNET_PAUSE_ENABLED: "yes"})],
)
async def test_off_means_no_store_and_no_call(released: bool, options: dict) -> None:
    router = PauseRouter()
    entry = _entry(router, options)
    hass = make_hass([entry])
    with (
        patch.object(pe, "PAUSE_RELEASED", released),
        patch.object(pe, "Store", side_effect=AssertionError("no store")),
    ):
        assert await pe.async_setup_pause(hass, entry) is None
    entry.runtime_data.coordinator.poll()
    assert router.calls == []
    assert pe.async_get_pause_controller(hass, "gw") is None


def test_the_release_latch_is_closed() -> None:
    assert pe.PAUSE_RELEASED is False


async def test_setup_syncs_after_every_good_poll_until_unload() -> None:
    router = PauseRouter()
    entry = _entry(router, ON)
    hass = make_hass([entry])
    jobs: list[Any] = []
    hass.async_create_background_task = lambda coro, name: (
        jobs.append(hass.async_create_task(coro)) or jobs[-1]
    )
    unload: list[Any] = []
    entry.async_on_unload = unload.append
    with (
        patch.object(pe, "PAUSE_RELEASED", True),
        patch.object(pe, "Store", return_value=SaveStore()),
    ):
        controller = await pe.async_setup_pause(hass, entry)
    assert controller is pe.async_get_pause_controller(hass, "gw")
    await jobs[-1]
    assert router.calls == [("status", "")]
    with patch.object(controller, "async_sync", AsyncMock()) as sync:
        entry.runtime_data.coordinator.poll(success=False)
        assert sync.await_count == 0
        entry.runtime_data.coordinator.poll()
        await jobs[-1]
        assert sync.await_count == 1
    for release in unload:
        release()
    assert pe.async_get_pause_controller(hass, "gw") is None
    assert entry.runtime_data.coordinator.listener_count == 0


# --- Home Assistant itself, repair lock and audit -----------------------------


def test_local_network_cards(tmp_path: Any) -> None:
    for card, text in (("eth0", A), ("lo", "00:00:00:00:00:00"), ("tun0", "")):
        (tmp_path / card).mkdir()
        (tmp_path / card / "address").write_text(f"{text}\n")
    (tmp_path / "bonding_masters").write_text("")
    assert pe.local_macs(tmp_path) == {A}
    assert pe.local_macs(tmp_path / "none") == frozenset()


async def test_home_assistant_is_protected() -> None:
    hass = make_hass()
    entry = FakeEntry("gw", options={OPTION_INTERNET_PAUSE_OWN_MACS: [B.upper(), 5]})
    with patch.object(pe, "local_macs", return_value=frozenset({A})):
        own = await pe.async_own_macs(hass, entry)
    assert own == {A, B}
    assert pe.protected_macs(hass, own) >= {A, B}


async def test_a_repair_stops_a_pause_but_never_giving_back() -> None:
    world = World()
    await world.c.async_set("console", True)
    store = MagicMock()
    store.loop.lock_holder.return_value = None
    engine = MagicMock(loaded=True, store=store)
    engine.module_enabled.return_value = True
    store.loop.repair_active.return_value = True
    with patch.object(heal_guard, "_running_engine", return_value=engine):
        with pytest.raises(HomeAssistantError):
            await world.c.async_set("tablet", True)
        await world.c.async_set("console", False)
    assert world.states() == (PauseState.ONLINE, PauseState.ONLINE)
    assert world.router.active() == set()


async def test_every_switching_is_audited() -> None:
    world = World()
    with patch.object(heal_guard, "_emit") as emit:
        await world.c.async_set("console", True)
        world.router.faults["pause"] = "offline"
        with pytest.raises(pe.PauseError):
            await world.c.async_set("tablet", True)
        await world.c.async_clear()
    got = [(str(c.args[0].action), str(c.args[3])) for c in emit.call_args_list]
    assert got == [
        ("internet.pause", "ok"),
        ("internet.pause", "failed"),
        ("internet.resume", "ok"),
    ]
