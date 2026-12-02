"""Master router (P2): the router calls, recorded against rpcd-faithful routers.

Plan docs/plans/2026-12-01-master-router.md, test 5. Three routers of
``full_router_kit`` (real ``OpenWrtAPI`` and ``OpenWrtCoordinator``, Wi-Fi
answered like rpcd: ``iwinfo info {}`` -> status 2, no ``network.wireless``,
radios from ``uci get wireless``): a gateway that is an active master for
"Home" and two followers. ``tests/test_wifi_switch_ids_v1492.py`` stays
unchanged (its poll list is the 1.47.1 one).

* Poll: with the feature on (controller registered, its listener run after
  every poll) each router makes exactly the calls it makes with the feature
  off - the controller reads coordinator data only.
* Switch: "Home (5 GHz)" off at the master through the real switch entity.
  The master makes exactly the calls of 1.54.0 (``EXPECTED_MAIN`` of
  ``test_heal_guard_buttons_v1530``, recorded from main: ``uci set``,
  ``uci commit``, ``network reload``, refresh), and each follower exactly
  the calls of a manual click on its own switch, for ``lan_5g`` only: the
  master has Home on 2.4 GHz too, so the follower's 2.4 GHz Home stays (F10).
"""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import full_router_kit as kit
import pytest
from core_testkit import drain, make_hass
from test_heal_guard_buttons_v1530 import EXPECTED_MAIN, REFRESH, _answer, _no_ssh

from custom_components.openwrt_router import OpenWrtRuntimeData
from custom_components.openwrt_router import follow_engine as fe
from custom_components.openwrt_router import switch as switch_platform
from custom_components.openwrt_router.const import (
    DATA_FOLLOW_CONTROLLER,
    OPTION_FOLLOW_FOLLOWERS,
    OPTION_FOLLOW_MASTER_ENABLED,
    OPTION_FOLLOW_NETWORKS,
)

NAMES = ("gw", "ap1", "ap2")
MASTER_OPTIONS = {
    OPTION_FOLLOW_MASTER_ENABLED: True,
    OPTION_FOLLOW_FOLLOWERS: ["ap1", "ap2"],
    OPTION_FOLLOW_NETWORKS: ["Home"],
}


@pytest.fixture(autouse=True)
def write_answers() -> Any:
    """The kit accepts the Wi-Fi writes (uci set/commit, network reload)."""

    async def no_pause(_seconds: float) -> None:
        return None

    with (
        patch.object(kit, "answer", _answer),
        patch.object(fe, "_async_pause", no_pause),
    ):
        yield


class Router:
    def __init__(self, name: str, options: dict[str, Any]) -> None:
        self.calls: list[tuple[str, str, dict]] = []
        self.api = kit.make_api(self.calls)
        self.coordinator = kit.make_coordinator(MagicMock(), self.api)
        self.entry = MagicMock()
        self.entry.entry_id = name
        self.entry.title = name.upper()
        self.entry.options = options
        self.entry.data = {"host": "192.0.2.1", "port": 80}
        self.entry.runtime_data = OpenWrtRuntimeData(
            api=self.api, coordinator=self.coordinator
        )


def _hass(routers: list[Router]) -> Any:
    hass = make_hass([r.entry for r in routers])

    def background(coro: Any, name: str, eager_start: bool = True) -> Any:
        task = asyncio.get_running_loop().create_task(coro, name=name)
        hass.tasks.append(task)
        return task

    hass.async_create_background_task = MagicMock(side_effect=background)
    return hass


async def _poll_calls(*, feature: bool) -> tuple[list[list[tuple]], Any]:
    routers = [
        Router(n, dict(MASTER_OPTIONS) if feature and n == "gw" else {}) for n in NAMES
    ]
    hass = _hass(routers)
    controller = None
    if feature:
        controller = fe.FollowController(hass)
        hass.data[DATA_FOLLOW_CONTROLLER] = controller
        for r in routers:
            controller.register(r.entry, r.api, r.coordinator)
    for r in routers:
        await kit.full_polls(
            r.coordinator,
            on_poll=lambda _d, _n, r=r: r.coordinator.async_update_listeners(),
        )
    await drain(hass)
    return [r.calls for r in routers], controller


async def test_the_poll_calls_are_the_same_with_the_feature_on() -> None:
    off, _ = await _poll_calls(feature=False)
    on, controller = await _poll_calls(feature=True)
    assert all(off) and on == off
    # the controller did run on every poll: the master's base is set
    assert set(controller._last_seen) == {
        ("gw", "Home", "2.4g"),
        ("gw", "Home", "5g"),
    }


async def _switch_home_5g_off() -> tuple[list, list, list, Any]:
    routers = [Router(n, dict(MASTER_OPTIONS) if n == "gw" else {}) for n in NAMES]
    hass = _hass(routers)
    controller = fe.FollowController(hass)
    hass.data[DATA_FOLLOW_CONTROLLER] = controller
    for r in routers:
        await kit.full_polls(r.coordinator)
        r.coordinator.async_request_refresh = AsyncMock(
            side_effect=lambda r=r: r.calls.append(REFRESH)
        )
        controller.register(r.entry, r.api, r.coordinator)
    gw = routers[0]
    added: list[Any] = []
    await switch_platform.async_setup_entry(
        hass, gw.entry, lambda ents, *a, **k: added.extend(ents)
    )
    lan_5g = next(e for e in added if e.unique_id == "gw_wifi_ssid_lan_5g")
    lan_5g.hass = hass
    for r in routers:
        r.calls.clear()
    with _no_ssh():
        await lan_5g.async_turn_off()
        await drain(hass)
    return gw.calls, routers[1].calls, routers[2].calls, controller


async def test_switching_at_the_master_makes_the_calls_of_manual_clicks() -> None:
    master, ap1, ap2, controller = await _switch_home_5g_off()
    click = EXPECTED_MAIN["switch.wifi.lan_5g.off"]
    assert master == click  # unchanged from 1.54.0
    assert ap1 == click and ap2 == click  # lan_5g only, never lan_2g
    assert {k[1]: v.value for k, v in controller._results.items()} == {
        "ap1": "ok",
        "ap2": "ok",
    }
