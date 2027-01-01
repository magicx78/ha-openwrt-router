"""Q10.4, a fixed address (the only released DHCP change): set once, told as it is.

What is checked elsewhere (``test_dhcp_engine``, ``test_dhcp_model``): only
administrators, the latch and the switch, the preview, what is no reservation,
a router that refuses, a restart of Home Assistant, the way back, undo.
"""

from __future__ import annotations

import asyncio
from typing import Any

from core_testkit import ADMIN_ID
from test_dhcp_engine import (  # noqa: F401 - world is a fixture
    PHONE,
    RESERVE,
    TV,
    World,
    world,
)

from custom_components.openwrt_router import dhcp_engine as de
from custom_components.openwrt_router import dhcp_shell as ds
from custom_components.openwrt_router.api import OpenWrtConnectionError


def hosts(world: World) -> list[str]:
    return [name for name in world.gw.saved if name.startswith("ha_")]


def lose_answer_to(world: World, kind: str) -> None:
    """The router does what it was asked; its first answer never arrives."""
    original = world.gw.answer
    lost: list[str] = []

    def answer(command: str, data: bytes | None, window: int) -> str:
        text = original(command, data, window)
        if world.gw.home.log[-1] == ("e1", kind) and not lost:
            lost.append(kind)
            raise OpenWrtConnectionError("no answer")
        return text

    world.gw.answer = answer  # type: ignore[method-assign]


async def test_a_double_tap_sets_one_address(world: World) -> None:
    look = await world.engine.async_preview(RESERVE)
    answers = await asyncio.gather(
        world.engine.async_start(RESERVE, look["hash"], user_id=ADMIN_ID),
        world.engine.async_start(RESERVE, look["hash"], user_id=ADMIN_ID),
        return_exceptions=True,
    )
    await world.idle()
    refused = [a for a in answers if isinstance(a, de.DhcpError)]
    assert [a.reason for a in refused] == ["busy"] and len(answers) == 2
    assert world.engine.run is not None and world.engine.run.state == "done"
    assert world.kinds().count("apply") == 1
    assert len(hosts(world)) == 1


async def test_a_lost_answer_to_the_change_is_looked_up_not_sent_again(
    world: World,
) -> None:
    lose_answer_to(world, "apply")
    run = await world.change(RESERVE)
    assert (run.state, run.reason) == ("done", None)
    assert world.kinds() == ["apply", "status", "status", "confirm"]
    assert len(hosts(world)) == 1


async def test_a_lost_answer_to_the_saving_is_asked_again_and_saved_once(
    world: World,
) -> None:
    lose_answer_to(world, "confirm")
    run = await world.change(RESERVE)
    assert (run.state, run.reason) == ("done", None)
    kinds = world.kinds()
    assert (kinds.count("apply"), kinds.count("confirm")) == (1, 2)
    assert world.gw.state == ds.STATE_CONFIRMED and len(hosts(world)) == 1


async def test_an_address_somebody_else_got_meanwhile_stops_it_before_the_router(
    world: World,
) -> None:
    look = await world.engine.async_preview(RESERVE)
    # between the preview and the tap the television is given that address
    world.gw.leases = [(PHONE, "192.0.2.110", "phone"), (TV, "192.0.2.110", "tv")]
    await world.engine.async_start(RESERVE, look["hash"], user_id=ADMIN_ID)
    await world.idle()
    run: Any = world.engine.run
    assert (run.state, run.reason) == ("failed", "address_in_use")
    assert world.kinds() == [] and hosts(world) == []


async def test_what_ended_is_not_done_again_after_a_reload(world: World) -> None:
    await world.change(RESERVE)
    sent = list(world.home.log)
    again = world.new_engine()
    await again.async_load()
    await world.idle()
    assert again.run is not None and again.run.state == "done"
    assert world.home.log == sent
