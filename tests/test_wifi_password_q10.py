"""Wi-Fi password, Q10: a network that still starts, and answers that get lost.

The run with simulated routers of ``test_wifi_password`` (its ``World``). What
the router itself does with a starting access point is in
``test_wifi_pass_shell_q10``.
"""

from __future__ import annotations


import pytest
from homeassistant.config_entries import ConfigEntryState
from test_wifi_password import (  # noqa: F401 - world is a fixture
    NEW_KEY,
    OLD_KEY,
    UNTOUCHED,
    World,
    world,
)

from custom_components.openwrt_router import wifi_pass_shell as ws


def per_router(world: World, *kinds: str) -> dict[str, list[int]]:
    return {
        name: [world.kinds(name).count(kind) for kind in kinds] for name in ("e1", "e2")
    }


async def test_a_network_that_still_starts_stops_it_before_anything_changes(
    world: World,
) -> None:
    world.routers["e2"].refuse["arm"] = "wifi_starting"
    run = await world.change()
    assert (run.state, run.phase, run.reason) == ("failed", "preparing", "router_check")
    # the router and its reason are named, the others are not blamed
    assert world.states() == {
        "e1": ("ready", None),
        "e2": ("error", "wifi_starting"),
        "e3": ("without", None),
    }
    # asked once, nothing set, the prepared router tidied up
    assert per_router(world, "arm", "apply", "confirm") == {
        "e1": [1, 0, 0],
        "e2": [1, 0, 0],
    }
    assert world.kinds("e1")[-1] == "cancel"
    assert world.routers["e1"].state == ws.STATE_NONE
    assert world.keys() == UNTOUCHED
    assert "not changed" in world.note.call_args.args[1]
    stored = world.store.all[-1]
    assert NEW_KEY not in stored and OLD_KEY not in stored


async def test_a_router_that_does_not_say_what_sends_stops_it_too(world: World) -> None:
    world.routers["e2"].refuse["arm"] = "wifi_unclear"
    run = await world.change()
    assert (run.state, run.phase, run.reason) == ("failed", "preparing", "router_check")
    assert world.states()["e2"] == ("error", "wifi_unclear")
    assert per_router(world, "arm", "apply") == {"e1": [1, 0], "e2": [1, 0]}
    assert world.keys() == UNTOUCHED


@pytest.mark.parametrize("watched", [0, 2])
async def test_an_answer_about_other_access_points_than_prepared_is_no_proof(
    world: World, watched: int
) -> None:
    """"All of them send" says nothing when one is missing from the list."""
    world.routers["e2"].watched = watched
    world.hurry(verify=0.05)
    run = await world.change()
    assert run.state == "reverted"
    assert per_router(world, "confirm") == {"e1": [0], "e2": [0]}
    assert world.keys() == UNTOUCHED


async def test_it_is_not_tried_again_by_itself_but_works_when_asked_again(
    world: World,
) -> None:
    world.routers["e2"].refuse["arm"] = "wifi_starting"
    await world.change()
    sent = len(world.log)
    await world.idle()
    assert len(world.log) == sent  # nothing more without the administrator
    # a minute later the network sends
    world.routers["e2"].refuse.clear()
    run = await world.change()
    assert run.state == "done"
    assert world.keys() == {(NEW_KEY, NEW_KEY)}
    assert per_router(world, "arm", "apply", "confirm") == {
        "e1": [2, 1, 1],
        "e2": [2, 1, 1],
    }


async def test_a_lost_answer_while_preparing_changes_nothing(world: World) -> None:
    """The router prepared, its answer never arrived."""
    router = world.routers["e2"]

    def lost() -> None:
        router.state = ws.STATE_ARMED
        router.down = True

    router.on["arm"] = lost
    run = await world.change()
    assert (run.state, run.reason) == ("failed", "router_check")
    assert world.states()["e2"] == ("error", "no_answer")
    # no second "arm", no "apply" anywhere; every router is asked to forget
    assert per_router(world, "arm", "apply") == {"e1": [1, 0], "e2": [1, 0]}
    assert world.kinds("e1")[-1] == world.kinds("e2")[-1] == "cancel"
    # prepared only: the router's Wi-Fi was never touched
    assert world.keys() == UNTOUCHED


async def test_each_router_is_told_apart_when_one_answer_never_comes(
    world: World,
) -> None:
    """Confirmed on one, silent for good on the other: nothing is repeated."""
    router = world.routers["e2"]
    router.on["confirm"] = lambda: setattr(router, "down", True)
    world.hurry(window=0, save_margin=-0.05, settle=0.05)
    run = await world.change()
    assert (run.state, run.reason) == ("mixed", "not_saved")
    assert world.states() == {
        "e1": ("saved", None),
        "e2": ("unclear", "no_answer"),
        "e3": ("without", None),
    }
    assert per_router(world, "arm", "apply") == {"e1": [1, 1], "e2": [1, 1]}
    assert "repeat" in world.note.call_args.args[1]


async def test_a_router_reloaded_in_home_assistant_meanwhile_is_not_guessed(
    world: World,
) -> None:
    """Its entry is unloaded after the change was set: nobody can ask it."""
    entry = next(e for e in world.env.entries if e.entry_id == "e2")

    def unload() -> None:
        entry.state = ConfigEntryState.NOT_LOADED

    world.routers["e2"].on["status"] = unload
    world.hurry(verify=0.05, window=0, settle=0.05)
    run = await world.change()
    # e1 was asked to go back and said so; e2 goes back by itself, unseen
    assert run.state == "mixed"
    assert world.states()["e1"] == ("old", None)
    assert world.states()["e2"] == ("unclear", "no_answer")
    assert per_router(world, "apply", "confirm") == {"e1": [1, 0], "e2": [1, 0]}
    assert world.routers["e1"].saved == OLD_KEY and world.routers["e2"].saved == OLD_KEY
