"""Log page: a yes that was refused stays a no after a crash.

Found by the repository check of 2027-01-02 and fixed with these tests. The
yes was written in one step. Written, but not read back, it was answered with
"not switched on" (507), and when Home Assistant ended before the next write,
the restart found the yes in the file: the assistant could read the log.

Now the wish is stored next to the switches first and the yes only after that
was read back. The tests run on the real ``Store`` of Home Assistant in the
folder of the test, with invented data. They end the program before and after
every single access to the file, and let every access fail in every mix.
"""
# ruff: noqa: F811 - the fixtures are imported and then asked for by name

from __future__ import annotations

import asyncio
import itertools
import json
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.const import EVENT_HOMEASSISTANT_FINAL_WRITE
from homeassistant.core import CoreState
from homeassistant.util.file import WriteError
from test_log_durable_q9 import FLAGS, NOW, broken, crash, post, settings_page, works
from test_log_proven_delete_q9 import real  # noqa: F401 - fixture
from test_router_log_engine import start, world  # noqa: F401 - fixtures

from custom_components.openwrt_router import log_views, store_guard
from custom_components.openwrt_router import router_log_engine as mod

# How a write goes wrong: dropped without a word (until 2026.12), refused
# aloud (from 2027.1), or refused although the file was replaced.
WRITES = ("silent", "raises", "taken")


class Cut(BaseException):
    """The program ends right here; nothing after it runs."""


def on_disk(w: Any) -> dict[str, Any]:
    return json.loads(Path(w.log._store.path).read_text())["data"]


@contextmanager
def accesses(w: Any, act: Any):
    """Ask ``act(number, "write"/"read", do)`` at every access to the file."""
    count = itertools.count()
    save, read = w.log._store.async_save, store_guard._async_on_disk

    async def saving(data: Any) -> None:
        await act(next(count), "write", lambda: save(data))

    async def reading(store: Any) -> Any:
        return await act(next(count), "read", lambda: read(store))

    with (
        patch.object(w.log._store, "async_save", saving),
        patch.object(store_guard, "_async_on_disk", reading),
    ):
        yield


async def again(w: Any) -> None:
    """Home Assistant ends without a last word and starts."""
    crash(w)
    w.log = await start(w)


async def begin(w: Any, flag: str, on: bool) -> None:
    """Every switch but ``flag`` is on, as somebody left it, and proven."""
    assert await w.log.async_set({**dict.fromkeys(FLAGS, True), flag: on}) is None
    assert w.log.settings[flag] is on


# --- the finding ---------------------------------------------------------------------


@pytest.mark.parametrize("flag", FLAGS)
async def test_written_but_not_read_back_and_then_a_crash(real, flag) -> None:
    w = real
    await begin(w, flag, False)
    with broken(w, "unreadable"):
        status, body = await post(w, log_views.LogSettingsView, {flag: True})
        assert not await works(w, flag)
    assert (status, body["code"]) == (507, "not_stored")
    assert body["details"] == {"reason": "not_switched_on"}
    await again(w)
    assert w.log.settings == {**dict.fromkeys(FLAGS, True), flag: False}
    assert not await works(w, flag)
    # the wish is not kept either, and the next one is done
    assert "asked" not in on_disk(w)
    status, _body = await post(w, log_views.LogSettingsView, {flag: True})
    assert status == 200 and await works(w, flag)
    await again(w)
    assert await works(w, flag)


# --- the end at every access ------------------------------------------------------------

# A yes: wish written, read back, yes written, read back.
# A no: written, read back. True: what a restart finds.
ENDS_ON = {
    (0, "before"): False,
    (0, "after"): False,
    (1, "before"): False,
    (1, "after"): False,
    (2, "before"): False,
    (2, "after"): True,  # asked for, in the file, and nobody was told otherwise
    (3, "before"): True,
    (3, "after"): True,
}
ENDS_OFF = {
    (0, "before"): True,  # nothing was answered yet
    (0, "after"): False,
    (1, "before"): False,
    (1, "after"): False,
}


@pytest.mark.parametrize("flag", FLAGS)
@pytest.mark.parametrize(
    ("to", "where", "found"),
    [(True, k, v) for k, v in ENDS_ON.items()]
    + [(False, k, v) for k, v in ENDS_OFF.items()],
)
async def test_the_end_at_each_access(real, flag, to, where, found) -> None:
    w = real
    await begin(w, flag, not to)
    kinds: list[str] = []

    async def act(number: int, kind: str, do: Any) -> Any:
        kinds.append(kind)
        if (number, "before") == where:
            raise Cut
        answer = await do()
        if (number, "after") == where:
            raise Cut
        return answer

    with accesses(w, act), pytest.raises(Cut):
        await w.log.async_set({flag: to})
    assert kinds == ["write", "read", "write", "read"][: where[0] + 1]
    assert w.log.settings[flag] is False, "a yes never holds before it is proven"
    await again(w)
    assert w.log.settings == {**dict.fromkeys(FLAGS, True), flag: found}
    assert await works(w, flag) is found
    assert (await settings_page(w))["not_stored"] == []


# --- every mix of accesses that fail ----------------------------------------------------


@pytest.mark.parametrize("how", WRITES)
@pytest.mark.parametrize("flag", FLAGS)
@pytest.mark.parametrize("to", [True, False], ids=["on", "off"])
async def test_an_answer_is_never_contradicted_by_a_restart(
    real, flag, to, how
) -> None:
    """After any answer the program ends at once; what was said has to hold."""
    w = real
    await begin(w, flag, not to)
    before = Path(w.log._store.path).read_bytes()
    told: set[str | None] = set()
    # wish, yes, taking back: a write and a look each; a no has one pair
    for bad in itertools.product((False, True), repeat=6 if to else 2):

        async def act(number: int, kind: str, do: Any, bad: Any = bad) -> Any:
            if not bad[number]:
                return await do()
            if kind == "read":
                return store_guard._NOTHING
            if how == "taken":
                await do()
            if how != "silent":
                raise WriteError("invented")
            return None

        with accesses(w, act):
            reason = await w.log.async_set({flag: to})
        told.add(reason)
        unsure = flag in w.log.not_stored
        assert w.log.settings[flag] is (to and reason is None)
        await again(w)
        found = w.log.settings[flag]
        case = (bad, reason, unsure, found)
        if reason is None:
            assert found is to and not unsure, case
        elif reason == mod.REFUSED_ON:
            assert found is False and not unsure, case
        else:
            assert reason == (mod.REFUSED_UNCLEAR if to else mod.REFUSED_OFF), case
            assert unsure, case  # either may be found, and that was said
        # back to where it began
        crash(w)
        Path(w.log._store.path).write_bytes(before)
        w.log = await start(w)
        assert w.log.settings[flag] is not to
    assert told == (
        {None, mod.REFUSED_ON, mod.REFUSED_UNCLEAR} if to else {None, mod.REFUSED_OFF}
    )


@pytest.mark.parametrize("heals", [True, False])
async def test_a_yes_nobody_could_check_is_told_as_it_is(real, heals) -> None:
    """The wish was proven, the yes was not, and it could not be taken back."""
    w = real
    await begin(w, "assistant", False)

    async def act(number: int, kind: str, do: Any) -> Any:
        if number == 3:
            return store_guard._NOTHING
        if number == 4:
            raise WriteError("invented")
        return await do()

    with accesses(w, act):
        # the last look works: the yes is really there
        status, body = await post(w, log_views.LogSettingsView, {"assistant": True})
    assert (status, body["code"]) == (507, "on_unclear")
    assert body["details"] == {"reason": "on_unclear"}
    state = body["state"]
    assert state["assistant"] is False and state["not_stored"] == ["assistant"]
    assert "settings_not_stored" in state["problems"]
    assert not await works(w, "assistant")
    if heals:
        await w.log.async_flush()
        assert (await settings_page(w))["problems"] == []
    await again(w)
    assert await works(w, "assistant") is not heals


@pytest.mark.parametrize("flag", FLAGS)
async def test_a_wish_while_home_assistant_stops_is_not_granted(real, flag) -> None:
    """It only notes writes then and does them last, without asking anybody."""
    w = real
    await begin(w, flag, False)
    home = w.log._store.hass
    home.set_state(CoreState.stopping)
    status, body = await post(w, log_views.LogSettingsView, {flag: True})
    assert status == 507 and body["details"] == {"reason": "not_switched_on"}
    home.set_state(CoreState.final_write)
    home.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
    await home.async_block_till_done()
    assert on_disk(w)["asked"] == [flag], "it did write"
    home.set_state(CoreState.running)
    await again(w)
    assert w.log.settings[flag] is False


# --- stores of before, and the way back ---------------------------------------------------


async def test_a_store_of_1_87_0_is_read_as_before(real) -> None:
    w = real
    await w.log.async_close()
    path = Path(w.log._store.path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = {
        "settings": {"enabled": True, "presence": False, "assistant": True},
        "key": "5a" * 32,
        "since": NOW / 1000 - 50,
        "key_lost": None,
        "routers": {},
        "counts": {},
    }
    path.write_text(
        json.dumps(
            {"version": 1, "minor_version": 1, "key": mod.STORAGE_KEY, "data": raw}
        )
    )
    was = path.read_bytes()
    w.log = await start(w)
    assert w.log.settings == raw["settings"] and w.log.problems == []
    assert path.read_bytes() == was, "nothing is moved or written at the start"
    assert await w.log.async_set({"assistant": False}) is None
    assert await w.log.async_set({"presence": True}) is None
    # settled, the file has the fields of 1.87.0 and no other
    assert set(on_disk(w)) == set(raw)
    assert on_disk(w)["settings"] == {
        "enabled": True,
        "presence": True,
        "assistant": False,
    }


async def test_between_the_steps_an_older_version_reads_a_no(real) -> None:
    """It knows only ``settings``; the wish is next to it."""
    w = real
    await begin(w, "assistant", False)
    seen: list[dict[str, Any]] = []

    async def act(number: int, kind: str, do: Any) -> Any:
        answer = await do()
        if number == 1:
            seen.append(on_disk(w))
        return answer

    with accesses(w, act):
        assert await w.log.async_set({"assistant": True}) is None
    assert seen[0]["settings"]["assistant"] is False
    assert seen[0]["asked"] == ["assistant"]


# --- two changes at once ------------------------------------------------------------------


@pytest.mark.parametrize("number", [0, 1, 2, 3])
@pytest.mark.parametrize("other", ["assistant", "enabled"])
async def test_a_no_while_the_yes_is_on_its_way(real, number, other) -> None:
    w = real
    await begin(w, "assistant", False)
    reached, go = asyncio.Event(), asyncio.Event()

    async def act(at: int, kind: str, do: Any) -> Any:
        if at == number:
            reached.set()
            await go.wait()
        return await do()

    with accesses(w, act):
        yes = asyncio.ensure_future(w.log.async_set({"assistant": True}))
        await asyncio.wait_for(reached.wait(), 5)
        no = asyncio.ensure_future(w.log.async_set({other: False}))
        await asyncio.sleep(0)
        assert w.log.settings[other] is False
        seen = []
        sync = w.log._sync_handler
        with patch.object(
            w.log,
            "_sync_handler",
            lambda: (seen.append(w.log.settings[other]), sync()),
        ):
            go.set()
            assert await yes is None and await no is None
    assert seen and not any(seen), "not even for a moment is it on again"
    want = {**dict.fromkeys(FLAGS, True), other: False}
    assert w.log.settings == want
    await again(w)
    assert w.log.settings == want


async def test_a_yes_that_is_given_up_in_the_middle(real) -> None:
    """The request is cancelled while the yes is written: said, and taken back."""
    w = real
    await begin(w, "assistant", False)
    reached = asyncio.Event()

    async def act(at: int, kind: str, do: Any) -> Any:
        answer = await do()
        if at == 2:
            reached.set()
            await asyncio.sleep(60)
        return answer

    timers: list[Any] = []
    later = lambda _h, _s, action: timers.append(action) or MagicMock()
    with patch.object(mod, "async_call_later", later):
        with accesses(w, act):
            yes = asyncio.ensure_future(w.log.async_set({"assistant": True}))
            await asyncio.wait_for(reached.wait(), 5)
            yes.cancel()
            with pytest.raises(asyncio.CancelledError):
                await yes
        assert w.log.settings["assistant"] is False
        assert (await settings_page(w))["not_stored"] == ["assistant"]
        [retry] = timers
        await retry(None)
    assert w.log.problems == []
    await again(w)
    assert w.log.settings["assistant"] is False


async def test_the_start_of_the_recording_belongs_to_a_yes_that_holds(real) -> None:
    w = real
    w.log.async_sync_receiver = AsyncMock()
    assert await w.log.async_set({"presence": True}) is None
    for bad in range(4):

        async def act(at: int, kind: str, do: Any, bad: int = bad) -> Any:
            if at == bad:
                if kind == "read":
                    return store_guard._NOTHING
                raise WriteError("invented")
            return await do()

        with accesses(w, act):
            assert await w.log.async_set({"enabled": True}) == mod.REFUSED_ON
        assert w.log.since is None and on_disk(w)["since"] is None
    assert await w.log.async_set({"enabled": True}) is None
    assert w.log.since == w.now == on_disk(w)["since"]
