"""Q10.4, router update: an image is written once, whatever gets lost.

What is checked elsewhere (``test_firmware_update``): who may start, the check
that changes nothing, the approval, the backup, the order, every way a router
can fail, a restart of Home Assistant.
"""

from __future__ import annotations

import pytest
from test_firmware_update import (  # noqa: F401 - world and ready are fixtures
    ADMIN,
    NEW,
    OLD,
    World,
    _break,
    ready,
    world,
)

from custom_components.openwrt_router import firmware_engine as fe


def installs(world: World) -> dict[str, int]:
    return {
        name: world.log.count((name, "install"))
        for name in world.routers
        if (name, "install") in world.log
    }


async def test_a_double_tap_writes_every_router_once(ready: World) -> None:
    check = await ready.check()
    ready.log.clear()
    await ready.updater.async_start(check.approval_id, ADMIN)
    with pytest.raises(fe.FirmwareError, match="busy"):
        await ready.updater.async_start(check.approval_id, ADMIN)
    await ready.idle()
    assert ready.updater.run.state == "done"
    assert installs(ready) == {"e1": 1, "e2": 1, "e3": 1}
    # the approval is used up: the same tap later starts nothing
    with pytest.raises(fe.FirmwareError, match="no_check"):
        await ready.updater.async_start(check.approval_id, ADMIN)
    assert installs(ready) == {"e1": 1, "e2": 1, "e3": 1}


async def test_a_lost_answer_to_the_writing_is_not_a_second_writing(
    ready: World,
) -> None:
    ready.routers["e2"].lose_answer = True
    run = await ready.update("e2")
    assert run.state == "done" and ready.routers["e2"].version == NEW
    assert installs(ready) == {"e2": 1}


async def test_a_router_that_does_not_come_back_is_named_and_left_alone(
    ready: World,
) -> None:
    """Away during the restart is waited for; away for good ends the run."""
    await ready.check()
    _break(ready, "not_back")
    check = ready.updater.check
    ready.log.clear()
    ready.hurry()
    await ready.updater.async_start(check.approval_id, ADMIN)
    await ready.idle()
    assert ready.updater.run.state == "failed"
    assert ready.steps()["e2"] == ("failed", "restarting", "not_back")
    assert ready.steps()["e1"] == ("skipped", None, "failed")
    # written once, never again, and nobody else is touched afterwards
    assert installs(ready) == {"e3": 1, "e2": 1}
    assert not [kind for name, kind in ready.log if name == "e1"]
    sent = len(ready.log)
    await ready.idle()
    assert len(ready.log) == sent
    with pytest.raises(fe.FirmwareError):
        await ready.updater.async_start(check.approval_id, ADMIN)
    assert installs(ready) == {"e3": 1, "e2": 1}


async def test_a_short_absence_during_the_restart_is_no_failure(ready: World) -> None:
    router = ready.routers["e2"]
    original = router.after if hasattr(router, "after") else None

    def away_for_a_moment() -> None:
        if original:
            original()
        router.down = 3  # refuses three connections, then it is back

    router.after = away_for_a_moment
    run = await ready.update("e2")
    assert run.state == "done", ready.steps()
    assert installs(ready) == {"e2": 1}
    assert ready.routers["e2"].version != OLD
