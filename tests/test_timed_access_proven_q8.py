"""Nothing opens for a time unless its end is proven to be on disk (Q8).

``openwrt_router.open_for`` opens remote access and Home Assistant closes it
again; the router knows nothing of the time. An end that only lives in memory
is lost with the next restart and the access stays open. So the end counts as
stored only when the file holds it, on every Home Assistant version:

- until 2026.12 ``Store.async_save`` logs a failed write and returns,
- from 2027.1 it raises,
- while Home Assistant stops it only notes the write for later.

The tests use Home Assistant's real ``Store`` in a temporary folder and the
router model of test_remote_access.py. "Opened" is counted on the router: an
``up`` of the tunnel or a ``uci set`` of the forward, never the switch alone
(a switch that opened and closed again would look the same). Names, keys and
addresses are invented.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
import test_remote_access as kit
from homeassistant.const import EVENT_HOMEASSISTANT_FINAL_WRITE
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util.file import WriteError
from test_port_edit import quiet  # noqa: F401 - fixture
from test_remote_access import NOW, Router, World, poll, wg

from custom_components.openwrt_router import port_edit as pe
from custom_components.openwrt_router import remote_entities as re_
from custom_components.openwrt_router import remote_timer as rt
from custom_components.openwrt_router import store_guard
from custom_components.openwrt_router.api import OpenWrtTimeoutError
from custom_components.openwrt_router import vpn_devices as vd

answering = kit.answering  # the clock, the timers and the devices of the model
pytestmark = pytest.mark.usefixtures("answering")

REAL_ON_DISK = store_guard._async_on_disk  # before the fixture of conftest swaps it
UP, DOWN = ("network.interface.wg0", "up"), ("network.interface.wg0", "down")
UID, OTHER = "gw_remote_wg_wg0", "gw_remote_other"
NAME = "Gateway: WireGuard wg0"


@pytest.fixture
async def home(tmp_path: Path) -> Any:
    """A Home Assistant that only owns a folder for its stores."""
    hass = HomeAssistant(str(tmp_path))
    yield hass
    await hass.async_stop(force=True)


def on_disk(home: HomeAssistant, key: str = rt.STORE_KEY) -> Any:
    """What a restart would read; None without a readable file."""
    path = Path(home.config.path(".storage", key))
    try:
        return json.loads(path.read_text(encoding="utf-8"))["data"]
    except (OSError, ValueError, KeyError):
        return None


def switched(world: World) -> list[Any]:
    """The commands that change the tunnel, without the reads around them."""
    return [c for c in world.router.calls if c in (UP, DOWN)]


def new_timers(home: HomeAssistant) -> rt.RemoteTimers:
    with patch.object(rt, "Store", Store):
        return rt.RemoteTimers(home)


async def tunnel(home: HomeAssistant) -> tuple[World, Any, rt.RemoteTimers]:
    """A closed tunnel whose ends are kept by the real store."""
    world = World(Router(), poll(interfaces=[wg()]))
    switch = (await world.setup())[1][UID]
    timers = world.hass.data[rt._DATA_KEY] = new_timers(home)
    await timers.async_attach(UID, switch._label, switch._async_time_is_over)
    return world, switch, timers


async def after_restart(home: HomeAssistant, switch: Any) -> rt.RemoteTimers:
    """New timers that only know the file."""
    timers = new_timers(home)
    await timers.async_attach(UID, switch._label, switch._async_time_is_over)
    return timers


# --- the ways a disk does not keep a write --------------------------------------------------
# Each one says whether its path was really taken (``hit``).


@contextmanager
def writer_fails() -> Iterator[Callable[[], bool]]:
    """The file writer of the installed Home Assistant fails (disk full)."""
    with (
        patch(
            "homeassistant.helpers.storage.write_utf8_file_atomic",
            side_effect=WriteError("disk full"),
        ) as atomic,
        patch(
            "homeassistant.helpers.storage.write_utf8_file",
            side_effect=WriteError("disk full"),
        ) as plain,
    ):
        yield lambda: atomic.called or plain.called


@contextmanager
def save_raises() -> Iterator[Callable[[], bool]]:
    """``async_save`` raises, as from Home Assistant 2027.1."""
    save = AsyncMock(side_effect=WriteError("disk full"))
    with patch.object(Store, "async_save", save):
        yield lambda: save.await_count > 0


@contextmanager
def save_is_silent() -> Iterator[Callable[[], bool]]:
    """``async_save`` returns and wrote nothing, as until 2026.12."""
    save = AsyncMock(return_value=None)
    with patch.object(Store, "async_save", save):
        yield lambda: save.await_count > 0


@contextmanager
def file_is_emptied() -> Iterator[Callable[[], bool]]:
    """The write leaves an empty file behind."""
    hits: list[str] = []

    def empty(path: str, *_: Any, **__: Any) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text("", encoding="utf-8")
        hits.append(path)

    with (
        patch("homeassistant.helpers.storage.write_utf8_file_atomic", empty),
        patch("homeassistant.helpers.storage.write_utf8_file", empty),
    ):
        yield lambda: bool(hits)


@contextmanager
def file_is_not_readable() -> Iterator[Callable[[], bool]]:
    """The file is written, reading it again fails: nobody knows."""
    read = AsyncMock(side_effect=OSError("input/output error"))
    with patch.object(store_guard, "_async_on_disk", read):
        yield lambda: read.await_count > 0


@contextmanager
def another_file_answers() -> Iterator[Callable[[], bool]]:
    """What is read back belongs to another store."""
    seen: list[Any] = []

    def other(path: Any) -> Any:
        seen.append(path)
        return {"version": 1, "key": "somebody.else", "data": {}}

    with patch.object(store_guard, "_read_store_file", other):
        yield lambda: bool(seen)


REFUSALS = [
    writer_fails,
    save_raises,
    save_is_silent,
    file_is_emptied,
    file_is_not_readable,
    another_file_answers,
]
ids = [f.__name__ for f in REFUSALS]


# --- the first opening ------------------------------------------------------------------------


async def test_a_proven_end_opens_once_and_survives_a_restart(home: Any) -> None:
    world, switch, timers = await tunnel(home)
    await switch.async_open_for(3600)
    assert world.router.calls == [UP]
    assert on_disk(home) == {UID: {"until": NOW + 3600, "name": NAME}}
    assert switch.extra_state_attributes == {"open_until": "2027-01-15T09:00:00+00:00"}
    timers.async_detach(UID)
    again = await after_restart(home, switch)
    assert again.until(UID) == NOW + 3600
    [(seconds, _)] = rt.async_call_later.waits
    assert seconds == 3600
    await rt.async_call_later.run()
    assert world.router.calls == [UP, DOWN]
    assert on_disk(home) == {}


@pytest.mark.parametrize("refusal", REFUSALS, ids=ids)
async def test_nothing_opens_without_a_proven_end(home: Any, refusal: Any) -> None:
    world, switch, timers = await tunnel(home)
    with refusal() as hit:
        with pytest.raises(HomeAssistantError) as err:
            await switch.async_open_for(3600)
        assert hit(), "the refusal under test was not reached"
    assert err.value.translation_key == "not_stored"
    assert world.router.calls == []  # no command at all, not open-then-closed
    assert timers.until(UID) is None
    assert switch.extra_state_attributes == {"open_until": None}
    assert rt.async_call_later.waits == []
    timers.async_detach(UID)
    assert (await after_restart(home, switch)).until(UID) is None or (
        # Written, but what was read back is no proof: the file may hold the
        # end. Nothing is open, so an end too many only closes what is closed.
        refusal in (file_is_not_readable, another_file_answers)
    )
    assert world.router.calls == []


@pytest.mark.parametrize("refusal", REFUSALS, ids=ids)
async def test_a_disk_that_works_again_opens_nothing_by_itself(
    home: Any, refusal: Any
) -> None:
    world, switch, timers = await tunnel(home)
    with (
        refusal(),
        patch.object(store_guard, "RETRY_S", 0),
        pytest.raises(HomeAssistantError),
    ):
        await switch.async_open_for(3600)
    # The write noted for later is what holds: no end. It never opens.
    await asyncio.sleep(0)
    await home.async_block_till_done()
    assert world.router.calls == []
    assert on_disk(home) in ({}, None)
    assert timers.until(UID) is None and rt.async_call_later.waits == []
    await switch.async_open_for(60)  # only a new order opens
    assert world.router.calls == [UP]
    assert on_disk(home) == {UID: {"until": NOW + 60, "name": NAME}}


# --- a longer time for something already open -------------------------------------------------


@pytest.mark.parametrize("refusal", REFUSALS, ids=ids)
async def test_a_refused_longer_time_keeps_the_old_end(home: Any, refusal: Any) -> None:
    world, switch, timers = await tunnel(home)
    await switch.async_open_for(600)
    kept = {UID: {"until": NOW + 600, "name": NAME}}
    with (
        refusal() as hit,
        patch.object(store_guard, "RETRY_S", 0),
    ):
        with pytest.raises(HomeAssistantError):
            await switch.async_open_for(7200)
        assert hit()
    assert world.router.calls == [UP]  # not opened a second time
    assert timers.until(UID) == NOW + 600
    assert [seconds for seconds, _ in rt.async_call_later.waits] == [600]
    # What holds is written again, so the file ends with the old end even
    # where the refused one reached it (written, not readable).
    await asyncio.sleep(0)
    await home.async_block_till_done()
    assert on_disk(home) == kept
    await rt.async_call_later.run()  # the old plan still closes
    assert world.router.calls == [UP, DOWN]


async def test_a_refused_end_is_not_written_when_home_assistant_stops(
    home: Any,
) -> None:
    """While it stops, Home Assistant notes a write and makes it at the very end."""
    world, switch, timers = await tunnel(home)
    await switch.async_open_for(600)
    home.set_state(CoreState.stopping)
    with pytest.raises(HomeAssistantError) as err:
        await switch.async_open_for(7200)
    assert err.value.translation_key == "not_stored"
    assert world.router.calls == [UP]
    assert timers.until(UID) == NOW + 600
    home.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
    await home.async_block_till_done()
    assert on_disk(home) == {UID: {"until": NOW + 600, "name": NAME}}


# --- a crash before the refused write is made up for --------------------------------------------
# RETRY_S stays at its real 60 seconds here: nothing repairs the file before the
# restart, and Home Assistant does not stop cleanly.


def crash(timers: rt.RemoteTimers, *uids: str) -> None:
    """The process is gone: its plans never run, nothing more is written."""
    for uid in uids or (UID,):
        timers.async_detach(uid)
    rt.async_call_later.waits.clear()


@contextmanager
def refused_after_the_first_step(refusal: Any) -> Iterator[list[Any]]:
    """The first write of an order is proven; then the disk refuses."""
    real, seen = rt.async_save_surely, []
    with ExitStack() as stack:

        async def surely(store: Any, data: Any, *rest: Any) -> None:
            await real(store, data, *rest)
            if not seen:
                seen.append(stack.enter_context(refusal()))

        stack.enter_context(patch.object(rt, "async_save_surely", surely))
        yield seen


@pytest.mark.parametrize("refusal", REFUSALS, ids=ids)
async def test_a_refused_longer_time_never_survives_a_crash(
    home: Any, refusal: Any
) -> None:
    world, switch, timers = await tunnel(home)
    await switch.async_open_for(600)
    with refusal() as hit:
        with pytest.raises(HomeAssistantError) as err:
            await switch.async_open_for(7200)
        assert hit() and err.value.translation_key == "not_stored"
    assert store_guard.RETRY_S == 60
    assert world.router.calls == [UP]  # no further opening
    assert timers.until(UID) == NOW + 600
    assert [seconds for seconds, _ in rt.async_call_later.waits] == [600]
    crash(timers)
    fresh = await after_restart(home, switch)
    if refusal is file_is_emptied:  # the whole file is gone, not one end of it
        assert fresh.until(UID) is None
        return
    assert fresh.until(UID) == NOW + 600
    await rt.async_call_later.run()
    assert world.router.calls == [UP, DOWN]


async def test_a_refused_longer_time_that_is_over_closes_after_a_crash(
    home: Any,
) -> None:
    world, switch, timers = await tunnel(home)
    await switch.async_open_for(600)
    with file_is_not_readable(), pytest.raises(HomeAssistantError):
        await switch.async_open_for(7200)
    crash(timers)
    with patch.object(rt.time, "time", lambda: float(NOW + 601)):
        await after_restart(home, switch)
        [(seconds, _)] = rt.async_call_later.waits
        assert seconds == 0
        await rt.async_call_later.run()
    assert world.router.calls == [UP, DOWN]
    assert on_disk(home) == {}


async def test_a_longer_time_is_written_next_to_the_old_one_first(home: Any) -> None:
    world, switch, timers = await tunnel(home)
    await switch.async_open_for(600)
    written: list[Any] = []
    real = Store.async_save

    async def save(store: Any, data: Any) -> None:
        await real(store, data)
        written.append(on_disk(home)[UID])

    with patch.object(Store, "async_save", save):
        await switch.async_open_for(7200)
    assert written == [
        {"until": NOW + 600, "name": NAME, "asked": NOW + 7200},
        {"until": NOW + 7200, "name": NAME},
    ]
    assert world.router.calls == [UP, UP]
    assert [seconds for seconds, _ in rt.async_call_later.waits] == [7200]
    crash(timers)
    assert (await after_restart(home, switch)).until(UID) == NOW + 7200


@pytest.mark.parametrize("refusal", REFUSALS, ids=ids)
async def test_a_longer_time_not_proven_in_its_place_holds_and_says_so(
    home: Any, refusal: Any
) -> None:
    """Past the first step nobody can refuse any more: the file may hold it."""
    world, switch, timers = await tunnel(home)
    await switch.async_open_for(600)
    with refused_after_the_first_step(refusal) as seen:
        with pytest.raises(HomeAssistantError) as err:
            await switch.async_open_for(7200)
        assert seen[0]()
    assert err.value.translation_key == "end_not_proven"
    assert world.router.calls == [UP, UP]
    assert timers.until(UID) == NOW + 7200
    assert [seconds for seconds, _ in rt.async_call_later.waits] == [7200]
    crash(timers)
    after = (await after_restart(home, switch)).until(UID)
    if refusal is file_is_emptied:
        assert after is None
    else:  # the old or the new end, never a later one
        assert after in (NOW + 600, NOW + 7200)


async def test_a_longer_time_not_proven_is_made_up_for(home: Any) -> None:
    _world, switch, timers = await tunnel(home)
    await switch.async_open_for(600)
    with (
        refused_after_the_first_step(save_is_silent),
        patch.object(store_guard, "RETRY_S", 0),
        pytest.raises(HomeAssistantError),
    ):
        await switch.async_open_for(7200)
    assert on_disk(home)[UID]["until"] == NOW + 600
    await asyncio.sleep(0)
    await home.async_block_till_done()
    assert on_disk(home) == {UID: {"until": NOW + 7200, "name": NAME}}
    assert timers.until(UID) == NOW + 7200


async def test_a_longer_time_cut_off_in_its_second_write_still_closes(
    home: Any,
) -> None:
    _world, switch, timers = await tunnel(home)
    await switch.async_open_for(600)
    gate = Gate()
    gate.count = -1  # the second write waits
    with patch.object(Store, "async_save", lambda s, d: gate.save(s, d)):
        longer = asyncio.ensure_future(switch.async_open_for(7200))
        await asyncio.wait_for(gate.reached.wait(), 5)
        longer.cancel()
        with pytest.raises(asyncio.CancelledError):
            await longer
    assert not timers._writing.locked() and not timers.order(UID).locked()
    # Memory and plan agree, and the file is not later than they are.
    assert timers.until(UID) == NOW + 7200
    assert [seconds for seconds, _ in rt.async_call_later.waits] == [7200]
    crash(timers)
    assert (await after_restart(home, switch)).until(UID) == NOW + 600


async def test_a_shorter_time_is_one_write(home: Any) -> None:
    world, switch, timers = await tunnel(home)
    await switch.async_open_for(7200)
    gate = Gate()
    gate.go.set()
    with patch.object(Store, "async_save", lambda s, d: gate.save(s, d)):
        await switch.async_open_for(600)
    assert gate.count == 1
    assert on_disk(home) == {UID: {"until": NOW + 600, "name": NAME}}
    assert [seconds for seconds, _ in rt.async_call_later.waits] == [600]
    crash(timers)
    assert (await after_restart(home, switch)).until(UID) == NOW + 600
    assert world.router.calls == [UP, UP]


@pytest.mark.parametrize("refusal", REFUSALS, ids=ids)
async def test_a_refused_shorter_time_never_ends_later(home: Any, refusal: Any) -> None:
    world, switch, timers = await tunnel(home)
    await switch.async_open_for(7200)
    with refusal() as hit:
        with pytest.raises(HomeAssistantError) as err:
            await switch.async_open_for(600)
        assert hit() and err.value.translation_key == "not_stored"
    assert world.router.calls == [UP]
    assert timers.until(UID) == NOW + 7200
    crash(timers)
    after = (await after_restart(home, switch)).until(UID)
    if refusal is file_is_emptied:
        assert after is None
    else:  # written but not proven: it may close at the sooner one
        assert after in (NOW + 600, NOW + 7200)


async def test_a_refused_longer_time_and_another_switch_in_a_crash(home: Any) -> None:
    """The end of the other switch is kept, the refused one is not carried along."""
    world, switch, timers = await tunnel(home)
    other = AsyncMock()
    await timers.async_attach(OTHER, "Other", other)
    await switch.async_open_for(600)
    await timers.async_set_end(OTHER, 900)
    with file_is_not_readable(), pytest.raises(HomeAssistantError):
        await switch.async_open_for(7200)
    # The next order for the other switch already writes what holds.
    assert on_disk(home)[UID]["asked"] == NOW + 7200
    assert await timers.async_set_end(OTHER, 1200) is True
    assert on_disk(home) == {
        UID: {"until": NOW + 600, "name": NAME},
        OTHER: {"until": NOW + 1200, "name": "Other"},
    }
    crash(timers, UID, OTHER)
    fresh = new_timers(home)
    await fresh.async_attach(UID, NAME, switch._async_time_is_over)
    await fresh.async_attach(OTHER, "Other", other)
    assert (fresh.until(UID), fresh.until(OTHER)) == (NOW + 600, NOW + 1200)
    assert world.router.calls == [UP]


async def test_two_longer_times_at_once_one_refused(home: Any) -> None:
    """The refused order leaves nothing behind for the one waiting after it."""
    world, switch, timers = await tunnel(home)
    await switch.async_open_for(600)
    real, answers = store_guard._async_on_disk, [OSError("input/output error")]

    async def once(store: Any) -> Any:
        if answers:
            raise answers.pop()
        return await real(store)

    with patch.object(store_guard, "_async_on_disk", once):
        done = await asyncio.gather(
            switch.async_open_for(7200),
            switch.async_open_for(1800),
            return_exceptions=True,
        )
    assert isinstance(done[0], store_guard.NotStoredError) and done[1] is None
    assert world.router.calls == [UP, UP]
    assert timers.until(UID) == NOW + 1800
    assert on_disk(home) == {UID: {"until": NOW + 1800, "name": NAME}}
    crash(timers)
    assert (await after_restart(home, switch)).until(UID) == NOW + 1800


# --- several orders ---------------------------------------------------------------------------


async def test_a_refusal_for_one_switch_keeps_the_end_of_another(home: Any) -> None:
    world, switch, timers = await tunnel(home)
    closed = AsyncMock()
    await timers.async_attach(OTHER, "Other", closed)
    await timers.async_set_end(OTHER, 900)
    with writer_fails(), pytest.raises(HomeAssistantError):
        await switch.async_open_for(3600)
    assert world.router.calls == []
    assert timers.until(OTHER) == NOW + 900
    assert on_disk(home) == {OTHER: {"until": NOW + 900, "name": "Other"}}
    await switch.async_open_for(3600)
    assert on_disk(home) == {
        OTHER: {"until": NOW + 900, "name": "Other"},
        UID: {"until": NOW + 3600, "name": NAME},
    }


class Gate:
    """Holds the first write of a real store until it is let go."""

    def __init__(self) -> None:
        self.reached, self.go = asyncio.Event(), asyncio.Event()
        self.real = Store.async_save
        self.count = 0

    async def save(self, store: Any, data: Any) -> None:
        self.count += 1
        if self.count == 1:
            self.reached.set()
            await self.go.wait()
        await self.real(store, data)


async def test_two_orders_for_one_switch_have_one_order(home: Any) -> None:
    world, switch, timers = await tunnel(home)
    gate = Gate()
    with patch.object(Store, "async_save", lambda s, d: gate.save(s, d)):
        first = asyncio.ensure_future(switch.async_open_for(600))
        await gate.reached.wait()
        second = asyncio.ensure_future(switch.async_open_for(7200))
        await asyncio.sleep(0)
        assert timers.until(UID) is None  # nothing shown that is not on disk
        assert world.router.calls == []
        gate.go.set()
        await asyncio.gather(first, second)
    # The later order is the later write and the only plan left.
    assert timers.until(UID) == NOW + 7200
    assert on_disk(home) == {UID: {"until": NOW + 7200, "name": NAME}}
    assert [seconds for seconds, _ in rt.async_call_later.waits] == [7200]
    assert world.router.calls == [UP, UP] and DOWN not in world.router.calls


async def test_two_switches_at_once_keep_both_ends(home: Any) -> None:
    _world, _switch, timers = await tunnel(home)
    await timers.async_attach(OTHER, "Other", AsyncMock())
    gate = Gate()
    with patch.object(Store, "async_save", lambda s, d: gate.save(s, d)):
        one = asyncio.ensure_future(timers.async_set_end(UID, 600))
        await gate.reached.wait()
        two = asyncio.ensure_future(timers.async_set_end(OTHER, 900))
        await asyncio.sleep(0)
        gate.go.set()
        await asyncio.gather(one, two)
    assert on_disk(home) == {
        UID: {"until": NOW + 600, "name": NAME},
        OTHER: {"until": NOW + 900, "name": "Other"},
    }


async def test_an_old_end_falling_due_does_not_close_a_new_order(home: Any) -> None:
    """The old plan runs while the new end is being stored."""
    world, switch, timers = await tunnel(home)
    await switch.async_open_for(60)
    _, old_plan = rt.async_call_later.waits.pop(0)  # it fires: no longer waiting
    gate = Gate()
    with patch.object(Store, "async_save", lambda s, d: gate.save(s, d)):
        longer = asyncio.ensure_future(switch.async_open_for(7200))
        await gate.reached.wait()
        closing = asyncio.ensure_future(old_plan(None))  # due right now
        await asyncio.sleep(0)
        gate.go.set()
        await asyncio.gather(longer, closing)
    # The old end waits for the order in flight, finds a newer end and
    # closes nothing: the longer time holds.
    assert world.router.calls == [UP, UP]
    assert timers.until(UID) == NOW + 7200
    assert on_disk(home) == {UID: {"until": NOW + 7200, "name": NAME}}
    assert [seconds for seconds, _ in rt.async_call_later.waits] == [7200]


async def test_switching_by_hand_while_an_end_is_stored_leaves_no_lock(
    home: Any,
) -> None:
    world, switch, timers = await tunnel(home)
    gate = Gate()
    with patch.object(Store, "async_save", lambda s, d: gate.save(s, d)):
        timed = asyncio.ensure_future(switch.async_open_for(600))
        await gate.reached.wait()
        by_hand = asyncio.ensure_future(switch.async_turn_off())
        await asyncio.sleep(0)
        gate.go.set()
        await asyncio.gather(timed, by_hand)
    assert not timers._writing.locked() and not timers.order(UID).locked()
    # One order after the other: opened for a time, then closed by hand.
    # Never the other way round on the router with the end already gone.
    assert switched(world) == [UP, DOWN]
    assert timers.until(UID) is None and on_disk(home) == {}
    assert rt.async_call_later.waits == []


# --- the router after the end is stored ----------------------------------------------------------


async def test_an_opening_nobody_confirmed_keeps_its_end_and_is_not_repeated(
    home: Any,
) -> None:
    world, switch, timers = await tunnel(home)

    async def lost(*_: Any) -> None:
        world.router.calls.append(UP)  # it went out
        raise OpenWrtTimeoutError("no answer")

    world.entry.runtime_data.api.async_set_tunnel = lost
    with pytest.raises(HomeAssistantError):
        await switch.async_open_for(600)
    assert world.router.calls == [UP]  # not tried a second time
    assert timers.until(UID) == NOW + 600  # perhaps open: it will be closed
    assert on_disk(home) == {UID: {"until": NOW + 600, "name": NAME}}
    assert len(rt.async_call_later.waits) == 1


async def test_an_end_that_passed_while_away_closes_on_return(home: Any) -> None:
    world, switch, timers = await tunnel(home)
    await switch.async_open_for(600)
    timers.async_detach(UID)
    with patch.object(rt.time, "time", lambda: float(NOW + 5000)):
        await after_restart(home, switch)
        [(seconds, _)] = rt.async_call_later.waits
        assert seconds == 0
        await rt.async_call_later.run()
    assert world.router.calls == [UP, DOWN]
    assert on_disk(home) == {}


async def test_closing_still_works_when_the_disk_does_not(home: Any) -> None:
    """A disk that refuses must never keep something open."""
    world, switch, timers = await tunnel(home)
    await switch.async_open_for(600)
    with writer_fails():
        await rt.async_call_later.run()
    assert world.router.calls == [UP, DOWN]
    assert timers.until(UID) is None and rt.async_call_later.waits == []


# --- a port forward for a time -----------------------------------------------------------------


@pytest.mark.parametrize("refusal", REFUSALS, ids=ids)
async def test_no_port_forward_opens_without_a_proven_end(
    home: Any, refusal: Any
) -> None:
    patch.object(re_, "switch_entity_id", return_value="switch.x").start()
    world, _status, switches, controller = await kit.ports_world(kit.forward())
    switch = next(iter(switches.values()))
    timers = world.hass.data[rt._DATA_KEY] = new_timers(home)
    await timers.async_attach(switch.unique_id, "Web", switch._async_time_is_over)
    await switch.async_turn_off()
    sets = world.router.calls.count(("uci", "set"))
    with refusal() as hit:
        with pytest.raises(HomeAssistantError) as err:
            await switch.async_open_for(60)
        assert hit()
    assert err.value.translation_key == "not_stored"
    assert world.router.calls.count(("uci", "set")) == sets
    assert not switch.is_on
    assert controller.panel_rows()[0]["open_until"] is None
    patch.stopall()


# --- the copy of a removed forward and the entry of a VPN device ------------------------------------


def real_store_for(module: Any, home: HomeAssistant) -> Any:
    return patch.object(module, "Store", lambda _h, *a, **k: Store(home, *a, **k))


@pytest.mark.parametrize("refusal", REFUSALS, ids=ids)
async def test_no_forward_is_removed_without_a_proven_copy(
    home: Any,
    refusal: Any,
    quiet: Any,  # noqa: F811
) -> None:
    import copy

    import test_port_edit as tp
    from test_port_openings import forward

    with real_store_for(pe, home):
        world = await tp.make(forward())
        before = copy.deepcopy(world.router.firewall)
        [row] = pe.async_get_ports(world.hass, "gw").panel_rows()
        with refusal() as hit:
            status, body = await tp.ask(world, "remove", sections=[row["section"]])
            assert hit()
        assert (status, body["code"]) == (507, "not_stored")
        assert [c for c in world.router.commands if "commit" in c] == []
        assert world.router.firewall == before
        assert pe.removed_ports(world.hass)._items.get("gw", []) == []
        # With a disk that works the same order removes it and keeps the copy.
        status, _ = await tp.ask(world, "remove", sections=[row["section"]])
        assert status == 200
        [item] = pe.removed_ports(world.hass)._items["gw"]
        assert on_disk(home, pe.STORE_KEY)["gw"][0]["id"] == item["id"]


@pytest.mark.parametrize("refusal", REFUSALS, ids=ids)
async def test_no_new_forward_opens_for_a_time_without_a_proven_end(
    home: Any,
    refusal: Any,
    quiet: Any,  # noqa: F811
) -> None:
    import test_port_edit as tp

    world = await tp.make()
    timers = world.hass.data[rt._DATA_KEY] = new_timers(home)
    with refusal() as hit:
        status, body = await tp.ask(world, "create", **tp.wish(hours=4))
        assert hit()
    assert (status, body["code"]) == (507, "not_stored")
    assert [c for c in world.router.commands if "commit" in c] == []
    assert tp.added(world) == {} and timers._until == {}
    # A forward without a time needs no end and is made all the same.
    with refusal():
        assert (await tp.ask(world, "create", **tp.wish()))[0] == 200
    assert len(tp.added(world)) == 1


@pytest.mark.parametrize("refusal", REFUSALS, ids=ids)
async def test_no_vpn_device_is_made_without_a_proven_entry(
    home: Any, refusal: Any
) -> None:
    import test_vpn_devices as tv

    with real_store_for(vd, home):
        env = tv.world()
        with refusal() as hit:
            status, body, _ = await tv.ask(env, tv.new())
            assert hit()
        assert (status, body["code"]) == (507, "not_stored")
        assert "config" not in body  # no key leaves for a device that is not made
        assert tv.writes(env) == []
        assert await vd.device_list(env.hass).async_items("gw") == {}
        status, made, _ = await tv.ask(env, tv.new())
        assert status == 200 and len(tv.writes(env)) == 1
        assert made["id"] in on_disk(home, vd.STORE_KEY)["gw"]


# --- the helper itself ------------------------------------------------------------------------------


async def test_a_store_that_cannot_be_read_back_proves_nothing() -> None:
    """Without the test fixture: a store with no file is never proof."""

    class NoFile:
        key = "x"
        later: Any = None

        async def async_save(self, _data: Any) -> None:
            return None

        def async_delay_save(self, func: Any, _delay: float = 0) -> None:
            self.later = func

    assert await REAL_ON_DISK(NoFile()) is store_guard._NOTHING


async def test_what_holds_is_asked_when_it_is_written_not_before(home: Any) -> None:
    store: Any = Store(home, 1, "openwrt_router.probe")
    state = {"n": 1}
    with (
        save_is_silent(),
        patch.object(store_guard, "RETRY_S", 0),
        pytest.raises(store_guard.NotStoredError),
    ):
        await store_guard.async_save_surely(store, {"n": 2}, "A record", lambda: state)
    state["n"] = 3  # changed after the refusal, before the later write
    await asyncio.sleep(0)
    await home.async_block_till_done()
    assert on_disk(home, "openwrt_router.probe") == {"n": 3}


async def test_a_write_after_a_change_that_is_lost_in_silence_is_made_up_for(
    home: Any,
) -> None:
    store: Any = Store(home, 1, "openwrt_router.probe")
    with save_is_silent(), patch.object(store_guard, "RETRY_S", 0):
        assert await store_guard.async_save_or_later(store, {"n": 1}, "A record") is (
            False
        )
    await asyncio.sleep(0)
    await home.async_block_till_done()
    assert on_disk(home, "openwrt_router.probe") == {"n": 1}
    assert await store_guard.async_save_or_later(store, {"n": 2}, "A record") is True
