"""Q10.4, port forwards: no double rule, no lost copy, no blind repeat.

The matrix of docs/plans (permission, preview, old input, double tap, stop
before the hand-over, lost answer, disk, reload, later look). What is checked
elsewhere: permission and option (``test_port_edit``), a refusal and a lost
answer with a time limit (``test_port_edit``), the disk
(``test_store_disk_full_router_edits``, ``test_timed_access_proven_q8``).
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

from homeassistant.config_entries import ConfigEntryState
from test_port_edit import (  # noqa: F401 - quiet and answering are fixtures
    Shell,
    added,
    answering,
    ask,
    make,
    quiet,
    wish,
)
from test_remote_access import World, poll

from custom_components.openwrt_router import port_edit as pe


def writes(world: World) -> int:
    return len(world.router.commands)


async def removed(world: World) -> list[dict[str, Any]]:
    return (await ask(world, None))[1]["routers"][0]["removed"]


async def test_a_double_tap_makes_one_forward() -> None:
    world = await make()
    first, second = await asyncio.gather(
        ask(world, "create", **wish("8443")), ask(world, "create", **wish("8443"))
    )
    assert first[0] == 200
    assert (second[0], second[1]["code"]) == (409, "port_taken")
    assert writes(world) == 1 and len(added(world)) == 1


async def test_a_double_tap_removes_once_and_keeps_one_copy() -> None:
    world = await make()
    await ask(world, "create", **wish("8443"))
    sections = list(added(world))
    first, second = await asyncio.gather(
        ask(world, "remove", sections=sections, name="Zuhause"),
        ask(world, "remove", sections=sections, name="Zuhause"),
    )
    assert first[0] == 200
    assert (second[0], second[1]["code"]) == (409, "gone")
    assert writes(world) == 2 and added(world) == {}
    assert len(await removed(world)) == 1


async def test_a_double_tap_brings_one_back() -> None:
    world = await make()
    await ask(world, "create", **wish("8443"))
    await ask(world, "remove", sections=list(added(world)), name="Zuhause")
    [copy] = await removed(world)
    first, second = await asyncio.gather(
        ask(world, "restore", id=copy["id"]), ask(world, "restore", id=copy["id"])
    )
    assert first[0] == 200
    assert (second[0], second[1]["code"]) == (404, "not_found")
    assert writes(world) == 3 and len(added(world)) == 1
    assert await removed(world) == []


async def test_what_the_panel_still_shows_but_is_gone_reaches_no_router() -> None:
    """A list from before somebody removed the forward on the router."""
    world = await make()
    for action, body in (
        ("change", {**wish("8444"), "section": "ha_port_00000000_0"}),
        ("remove", {"sections": ["ha_port_00000000_0"]}),
    ):
        status, answer = await ask(world, action, **body)
        assert (status, answer["code"]) == (409, "gone")
    status, answer = await ask(world, "restore", id="rm_unknown")
    assert (status, answer["code"]) == (404, "not_found")
    assert writes(world) == 0


async def test_a_lost_answer_is_looked_up_and_never_sent_twice() -> None:
    """The router did it, the answer was lost: one command, one rule."""
    world = await make()
    world.router.timeout = True
    assert (await ask(world, "create", **wish("8443")))[0] == 200
    assert writes(world) == 1 and len(added(world)) == 1
    # the same wish again is a refusal, not a second rule
    world.router.timeout = False
    status, answer = await ask(world, "create", **wish("8443"))
    assert (status, answer["code"]) == (409, "port_taken")
    assert writes(world) == 1 and len(added(world)) == 1


async def test_no_answer_and_not_done_says_so_and_sends_once() -> None:
    world = await make()
    world.router.shell_rc = -1
    status, answer = await ask(world, "create", **wish("8443"))
    assert (status, answer["code"]) == (502, "unreachable")
    assert writes(world) == 1 and added(world) == {}
    await asyncio.sleep(0)
    assert writes(world) == 1  # nothing tries again by itself


async def test_a_removal_nobody_confirmed_keeps_its_copy_until_it_is_clear() -> None:
    world = await make()
    await ask(world, "create", **wish("8443"))
    sections = list(added(world))
    world.router.shell_rc = -1
    status, answer = await ask(world, "remove", sections=sections, name="Zuhause")
    assert (status, answer["code"]) == (502, "unreachable")
    # still open on the router, and the copy is there in case it was removed
    assert len(added(world)) == 1 and len(await removed(world)) == 1
    # the copy cannot put a second rule beside the one that is still there
    world.router.shell_rc = 0
    [copy] = await removed(world)
    status, answer = await ask(world, "restore", id=copy["id"])
    assert (status, answer["code"]) == (409, "port_taken")
    assert len(added(world)) == 1


async def test_the_copy_of_a_removed_forward_survives_a_reload() -> None:
    world = await make()
    await ask(world, "create", **wish("8443"))
    await ask(world, "remove", sections=list(added(world)), name="Zuhause")
    # the integration is loaded again: new controllers, the same router and disk
    again = World(world.router, poll(), port_switches=True)
    again.entry.state = ConfigEntryState.LOADED
    again.hass.config = SimpleNamespace(
        components=set(),
        api=SimpleNamespace(local_ip="192.168.1.20", port=8123, use_ssl=False),
    )
    await again.setup()
    assert isinstance(again.router, Shell)
    [copy] = await removed(again)
    before = writes(again)
    assert (await ask(again, "restore", id=copy["id"]))[0] == 200
    assert writes(again) == before + 1 and len(added(again)) == 1
    assert pe.async_get_ports(again.hass, "gw").rows


async def test_a_second_removal_after_a_lost_answer_keeps_one_copy() -> None:
    """Found in Q10: the copy of the unconfirmed removal stayed beside the new one."""
    world = await make()
    await ask(world, "create", **wish("8443"))
    sections = list(added(world))
    world.router.shell_rc = -1
    await ask(world, "remove", sections=sections, name="Zuhause")
    assert len(added(world)) == 1 and len(await removed(world)) == 1
    world.router.shell_rc = 0
    status, _ = await ask(world, "remove", sections=sections, name="Zuhause")
    assert status == 200 and added(world) == {}
    [copy] = await removed(world)
    status, _ = await ask(world, "restore", id=copy["id"])
    assert status == 200 and len(added(world)) == 1
    assert await removed(world) == []
