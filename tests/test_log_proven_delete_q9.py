"""Log page, second look at Q9: a no and a deletion are only confirmed when proven.

Found by the independent check of 1.87.0 and fixed with these tests (all with
invented data and clock, all files below the folder of the test):

* A settings file that could not be looked for was taken for one that does not
  exist. A switch taken back in that moment answered 200, and after a restart
  the old yes was in force again.
* "Delete everything" and the removal of a router hid files that refused.
* A row that was deleted before it was written came back after a crash: the
  stored position was still before it, and the router still had the line.
* A row written between the two looks of the summary counted twice.
"""
# ruff: noqa: F811 - the fixture ``world`` is imported and then asked for by name

from __future__ import annotations

import os
import shutil
import stat
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util.file import WriteError
from llm_kit import E1, E2
from test_log_durable_q9 import (
    FLAGS,
    MAC2,
    NOW,
    TODAY,
    broken,
    came,
    crash,
    lose_the_settings,
    post,
    psk,
    settings_page,
    works,
)
from test_log_privacy_q5 import restart, stored
from test_router_log_engine import (  # noqa: F401 - fixtures
    MAC,
    T0,
    said,
    start,
    world,
)

from custom_components.openwrt_router import log_views, tm_engine
from custom_components.openwrt_router import router_log_engine as mod
from custom_components.openwrt_router import router_log_store as files_mod
from custom_components.openwrt_router.router_log_model import device_ref
from custom_components.openwrt_router.router_log_store import LogFiles, NotDeleted

ALL = {"all": True}


def texts(body: dict[str, Any]) -> list[str]:
    return sorted(m["text"] or m["code"] for m in body["marks"])


@contextmanager
def unreachable(folder: Path, how: str):
    """Nobody can look into ``folder`` for a while; then it is back as it was."""
    if how == "rights":
        mode = stat.S_IMODE(folder.stat().st_mode)
        folder.chmod(0)
        try:
            yield
        finally:
            folder.chmod(mode)
        return
    aside = folder.with_name(folder.name + "-aside")
    folder.rename(aside)
    if how == "loop":
        folder.symlink_to(folder.name)
    elif how == "file":
        folder.write_text("")
    try:
        yield
    finally:
        if how == "gone":
            shutil.rmtree(folder, ignore_errors=True)  # made anew meanwhile
        else:
            folder.unlink()
        aside.rename(folder)


ROOT = not hasattr(os, "geteuid") or os.geteuid() == 0
# "rights" is what the check used; the others say the same to root as well.
HOW = [
    "loop",
    "file",
    "gone",
    pytest.param("rights", marks=pytest.mark.skipif(ROOT, reason="not as root")),
]


@pytest.fixture
async def real(world, tmp_path):
    """The log on the real ``Store`` of Home Assistant; gives its folder."""
    home = HomeAssistant(str(tmp_path / "ha"))
    world.hass.config.path = home.config.path
    await world.log.async_close()
    refuse = WriteError("no folder")
    try:
        with patch.object(mod, "Store", lambda _h, *a, **kw: Store(home, *a, **kw)):
            world.log = await start(world)
            folder = Path(world.log._store.path).parent
            assert folder.is_relative_to(tmp_path)

            @contextmanager
            def away(how: str):
                # Home Assistant would make a missing folder anew
                storage = "homeassistant.helpers.storage."
                with (
                    unreachable(folder, how),
                    patch(storage + "write_utf8_file_atomic", side_effect=refuse),
                    patch(storage + "write_utf8_file", side_effect=refuse),
                ):
                    yield

            world.away = away
            yield world
    finally:
        await world.log.async_close()
        await home.async_stop(force=True)
        world.log = await start(world)


# --- a settings file that nobody can look for ------------------------------------------


@pytest.mark.parametrize("how", HOW)
@pytest.mark.parametrize("flag", FLAGS)
async def test_a_no_is_not_confirmed_while_nobody_can_look(real, flag, how) -> None:
    w = real
    assert await w.log.async_set(dict.fromkeys(FLAGS, True)) is None
    assert await works(w, flag)
    with w.away(how):
        status, body = await post(w, log_views.LogSettingsView, {flag: False})
        assert (status, body["code"]) == (507, "not_stored")
        assert body["details"] == {"reason": "off_not_stored"}
        assert body["state"]["not_stored"] == [flag]
        assert "settings_not_stored" in body["state"]["problems"]
        assert body["state"][flag] is False and not await works(w, flag)
        # the next round finds it no better, and the page still says so
        await w.log.async_flush()
        assert (await settings_page(w))["not_stored"] == [flag]
    # back: the no of then is written and read back
    await w.log.async_flush()
    healed = await settings_page(w)
    assert healed["not_stored"] == [] and healed["problems"] == []
    crash(w)
    w.log = await start(w)
    assert w.log.settings == {**dict.fromkeys(FLAGS, True), flag: False}
    assert not await works(w, flag)


@pytest.mark.parametrize("how", HOW)
async def test_an_end_before_the_way_is_free_was_announced(real, how) -> None:
    """The old file is all a restart has; 200 would have been a lie."""
    w = real
    await w.log.async_set({"assistant": True})
    with w.away(how):
        status, body = await post(w, log_views.LogSettingsView, {"assistant": False})
        crash(w)
    w.log = await start(w)
    assert await works(w, "assistant")
    assert status == 507 and body["state"]["not_stored"] == ["assistant"]


async def test_the_no_is_tried_again_after_a_minute(real) -> None:
    w = real
    await w.log.async_set({"assistant": True})
    timers: list[Any] = []
    later = lambda _h, delay, action: timers.append((delay, action)) or MagicMock()  # noqa: E731
    with patch.object(mod, "async_call_later", later):
        with w.away("loop"):
            await w.log.async_set({"assistant": False})
        [(delay, action)] = timers
        assert delay == mod.RETRY_S
        await action(None)
    assert w.log.not_stored == []
    crash(w)
    w.log = await start(w)
    assert w.log.settings["assistant"] is False


async def test_settings_that_were_never_read_may_say_yes(real) -> None:
    w = real
    await w.log.async_set({"assistant": True})
    crash(w)
    with w.away("loop"):
        w.log = await start(w)
        assert w.log.settings == dict.fromkeys(FLAGS, False)
        status, body = await post(w, log_views.LogSettingsView, {"assistant": False})
        assert status == 507 and "assistant" in body["state"]["not_stored"]
    status, body = await post(w, log_views.LogSettingsView, {"assistant": False})
    assert (status, body["not_stored"]) == (200, [])


def test_only_no_such_file_is_absent(tmp_path) -> None:
    path = tmp_path / "file"
    assert mod._surely_absent(str(path))
    path.write_text("")
    assert not mod._surely_absent(str(path))
    assert not mod._surely_absent(str(path / "below"))  # a file, not a folder
    (tmp_path / "loop").symlink_to("loop")
    assert not mod._surely_absent(str(tmp_path / "loop" / "x"))
    with patch.object(mod.os, "lstat", side_effect=PermissionError):
        assert not mod._surely_absent(str(tmp_path / "x"))


# --- what refuses to be deleted ---------------------------------------------------------


@contextmanager
def keeps(*names: str):
    """These files cannot be removed or replaced."""
    unlink, replace = os.unlink, os.replace

    def refuse(path: Any, *args: Any, **more: Any) -> None:
        if os.path.basename(path) in names:
            raise PermissionError(13, "invented")
        unlink(path, *args, **more)

    def refuse_new(source: Any, target: Any, **more: Any) -> None:
        if os.path.basename(target) in names:
            raise PermissionError(13, "invented")
        replace(source, target, **more)

    with (
        patch.object(os, "unlink", refuse),
        patch.object(os, "replace", refuse_new),
    ):
        yield


NOTES = f"{TODAY}.m.jsonl"


async def test_delete_everything_names_what_is_left(world) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said("foo: stays", first=1) + said(psk(MAC), first=2))
    await world.log.async_flush()
    with keeps(NOTES):
        status, body = await post(world, log_views.LogDeleteView, ALL)
        assert (status, body["code"]) == (507, "files_left")
        assert body["complete"] is False
        assert body["state"]["bytes"] > 0
        assert body["state"]["problems"] == ["not_deleted"]
    assert texts(await world.page()) == ["stays"], "what could go is gone"
    # it is still said when the page is opened again, and new lines are kept
    world.log.observe(E1, said("foo: new", first=3))
    await world.log.async_flush()
    assert (await settings_page(world))["problems"] == ["not_deleted"]
    assert texts(await world.page()) == ["new", "stays"]
    status, body = await post(world, log_views.LogDeleteView, ALL)
    assert (status, body["complete"], body["bytes"]) == (200, True, 0)
    assert body["problems"] == [] and texts(await world.page()) == []


async def test_a_failed_deletion_does_not_end_the_lost_mapping(world) -> None:
    await lose_the_settings(world, "gone")
    with keeps(NOTES):
        status, body = await post(world, log_views.LogDeleteView, ALL)
        assert (status, body["state"]["unmapped_until"]) == (507, TODAY)
        assert body["state"]["problems"] == ["mapping_lost", "not_deleted"]
    status, body = await post(world, log_views.LogDeleteView, ALL)
    assert (status, body["unmapped_until"], body["problems"]) == (200, None, [])


@pytest.mark.parametrize("body", [ALL, {"mac": MAC}], ids=["all", "device"])
async def test_a_folder_nobody_can_look_into_is_not_empty(world, body) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said(psk(MAC), first=1))
    await world.log.async_flush()
    # a loop in place of the folder of this router: it cannot be listed
    wiped = files_mod._left_below
    with (
        patch.object(files_mod.os, "listdir", side_effect=PermissionError(13, "no")),
        patch.object(files_mod.shutil, "rmtree"),
    ):
        assert wiped(world.log.files.base) == 1
        status, answer = await post(world, log_views.LogDeleteView, body)
        assert (status, answer["code"]) == (507, "files_left")
        assert answer["state"]["bytes"] is None, "unknown is not nothing"
    assert len((await world.page())["marks"]) == 1
    status, answer = await post(world, log_views.LogDeleteView, body)
    assert (status, answer["complete"], answer["problems"]) == (200, True, [])
    assert (await world.page())["marks"] == []


async def test_deleted_but_the_position_is_not_stored(world) -> None:
    """The files are gone; the router still has the lines and the store forgot."""
    await world.log.async_set({"enabled": True})
    lines = said("foo: a", first=1)
    world.log.observe(E1, lines)
    with broken(world, "silent"):
        world.log._store.async_delay_save = MagicMock()
        status, body = await post(world, log_views.LogDeleteView, ALL)
        assert (status, body["code"]) == (507, "may_return")
        assert body["state"]["bytes"] == 0
        assert "write_failed" in body["state"]["problems"]
    # the next round stores it: from then on nothing comes back
    await world.log.async_flush()
    assert (await settings_page(world))["problems"] == []
    crash(world)
    world.log = await start(world)
    world.log.observe(E1, lines)
    assert (await world.page())["marks"] == []


async def test_one_device_goes_on_after_a_file_that_refuses(world) -> None:
    await world.log.async_set({"enabled": True, "presence": True})
    world.log.observe(E1, said(psk(MAC), came(MAC), psk(MAC2), "foo: x", first=1))
    await world.log.async_flush()
    with keeps(f"{TODAY}.c.jsonl"):
        status, body = await post(world, log_views.LogDeleteView, {"mac": MAC})
        assert (status, body["code"], body["deleted"]) == (507, "files_left", 1)
        assert body["state"]["problems"] == ["not_deleted"]
        # another device is another matter, and is done
        status, other = await post(world, log_views.LogDeleteView, {"mac": MAC2})
        assert (status, other["deleted"]) == (200, 1)
        assert other["problems"] == ["not_deleted"]
    assert stored(world).count(device_ref(MAC, world.log.key)) == 1
    status, body = await post(world, log_views.LogDeleteView, {"mac": MAC})
    assert (status, body["deleted"], body["problems"]) == (200, 1, [])
    assert texts(await world.page()) == ["x"]


async def test_the_hint_ends_with_the_last_row(world) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said("foo: a", first=1))
    await world.log.async_flush()
    with keeps(NOTES):
        assert await world.log.async_clear() == mod.FILES_LEFT
    assert world.log.problems == ["not_deleted"]
    world.now = T0 + 40 * 86400
    await world.log.async_flush()
    assert world.log.problems == []


async def test_a_removed_router_is_tried_again_until_it_is_gone(world) -> None:
    await world.log.async_set({"enabled": True})
    for router in (E1, E2):
        world.log.observe(router, said("foo: a", first=1))
    await world.log.async_flush()
    late = world.coordinators[E1].attach_log_observer.call_args.args[0]
    with keeps(NOTES):
        await world.log.async_forget_router(E1)
        assert (await settings_page(world))["problems"] == ["not_deleted"]
        await world.log.async_flush()
        assert world.log.files.routers() == [E1, E2]
    # a poll that was under way does not bring it back
    late(said("foo: a", "foo: late", first=1))
    await world.log.async_flush()
    assert world.log.files.routers() == [E2]
    assert (await settings_page(world))["problems"] == []
    assert E1 not in world.log._routers


@pytest.mark.parametrize("removed", [True, False], ids=["removed", "unknown"])
async def test_a_folder_without_a_router_is_shown_and_never_deleted(
    world, removed
) -> None:
    """After a restart nobody can prove that a deletion was asked for."""
    await world.log.async_set({"enabled": True})
    for router in (E1, E2):
        world.log.observe(router, said("foo: a", first=1))
    world.log.note_own("x.custom", 30, "own words")
    await world.log.async_flush()
    if removed:
        with keeps(NOTES):
            await world.log.async_forget_router(E1)
    crash(world)
    del world.coordinators[E1]
    every = world.hass.config_entries.async_entries
    rest = lambda *a: [e for e in every(*a) if e.entry_id != E1]  # noqa: E731
    with patch.object(world.hass.config_entries, "async_entries", rest):
        world.log = await start(world)
        kept = (world.log.files.base / E1 / NOTES).read_bytes()
        for _ in range(3):
            assert (await settings_page(world))["problems"] == ["router_gone"]
            await world.log.async_flush()
            await restart(world)
        assert (world.log.files.base / E1 / NOTES).read_bytes() == kept
        # the person deletes: that is an order, and it ends the hint
        status, body = await post(world, log_views.LogDeleteView, ALL)
        assert (status, body["problems"]) == (200, [])
        assert world.log.files.routers() == []


async def test_the_hint_of_a_router_that_is_gone_ends_with_its_rows(world) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said("foo: a", first=1))
    await world.log.async_flush()
    world.log._orphans = {E1}
    assert world.log.problems == ["router_gone"]
    world.now = T0 + 40 * 86400
    await world.log.async_flush()
    assert world.log.problems == []


def test_the_files_say_what_is_left(tmp_path) -> None:
    files = LogFiles(tmp_path / "log")
    files.clear()  # nothing there is nothing left
    files.forget_router("gw")
    for name in ("gw", "ap"):
        files.append(
            name, [{"i": 1, "t": NOW, "c": "m", "p": "foo"}], TODAY, position={"seq": 1}
        )
    with keeps(NOTES):
        with pytest.raises(NotDeleted) as one:
            files.forget_router("gw")
        with pytest.raises(NotDeleted) as both:
            files.clear()
    assert (one.value.left, both.value.left) == (1, 2)
    files.clear()
    assert not files.base.exists()


async def test_the_time_machine_names_the_log_when_rows_may_be_left(world) -> None:
    engine = MagicMock(loaded=True)
    engine.recorder.forget_client.return_value = 0
    engine.store.async_remove_copies = AsyncMock()
    engine.async_module_key = AsyncMock(return_value=bytes(32))
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said(psk(MAC), first=1))
    await world.log.async_flush()

    async def forget() -> list[str]:
        with patch.object(tm_engine, "async_get_time_machine", lambda _h: engine):
            answer = await tm_engine.async_forget_client(world.hass, MAC)
        return answer["not_deleted_in"]

    with keeps(f"{TODAY}.d.jsonl", f"{TODAY}.w.jsonl"):
        assert "router_log" in await forget()
    assert "router_log" not in await forget()


# --- deleted before it was written --------------------------------------------------------


@pytest.mark.parametrize("earlier", [False, True], ids=["first", "later"])
@pytest.mark.parametrize("others", [False, True], ids=["alone", "with others"])
async def test_a_row_deleted_before_it_was_written_stays_away(
    world, others, earlier
) -> None:
    await world.log.async_set({"enabled": True, "presence": True})
    lines = said("foo: before", first=1)
    world.log.observe(E1, lines)
    if earlier:
        await world.log.async_flush()
    lines += said(came(MAC), *([came(MAC2), "foo: other"] if others else []), first=2)
    world.log.observe(E1, lines)
    world.log.observe(E2, said(came(MAC), "foo: there", first=1))
    status, body = await post(world, log_views.LogDeleteView, {"mac": MAC})
    assert (status, body["complete"], body["deleted"]) == (200, True, 2)
    # a new message after that, then the end without a last word
    world.log.observe(E2, said(psk(MAC2), first=3))
    crash(world)
    world.log = await start(world)
    lines += said("foo: after", first=lines[-1]["id"] + 1)
    for _ in range(2):  # twice: what was read again must not come twice either
        world.log.observe(E1, lines)
        world.log.observe(E2, said(came(MAC), "foo: there", psk(MAC2), first=1))
        await world.log.async_flush()
    want = ["after", "before", "there", "wifi.psk_mismatch"]
    want += ["other", "wifi.connected"] if others else []
    assert texts(await world.page()) == sorted(want)
    assert device_ref(MAC, world.log.key) not in stored(world)
    # the device is not forbidden: what it does from now on is kept
    world.log.observe(E1, said(came(MAC), first=90))
    assert texts(await world.page()).count("wifi.connected") == 1 + others


@pytest.mark.parametrize("what", ["store", "rows"])
async def test_a_deletion_that_a_crash_would_undo_is_not_confirmed(world, what) -> None:
    await world.log.async_set({"enabled": True, "presence": True})
    lines = said(came(MAC), "foo: other", first=1)
    world.log.observe(E1, lines)
    full = patch.object(world.log.files, "append", side_effect=OSError(28, "full"))
    with broken(world, "raises") if what == "store" else full:
        status, body = await post(world, log_views.LogDeleteView, {"mac": MAC})
        assert (status, body["code"], body["deleted"]) == (507, "may_return", 1)
        assert "write_failed" in body["state"]["problems"]
        assert texts(await world.page()) == ["other"]
    await world.log.async_flush()
    assert (await settings_page(world))["problems"] == []
    crash(world)
    world.log = await start(world)
    world.log.observe(E1, lines)
    await world.log.async_flush()
    assert texts(await world.page()) == ["other"]


# --- one row, counted once -----------------------------------------------------------------


@pytest.mark.parametrize("at", ["before", "after"])
async def test_a_write_during_the_summary_counts_nothing_twice(world, at) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said("foo: one", first=1))
    world.log.observe(E1, said("foo: two", first=2))
    world.log.observe(E2, said("foo: one", "foo: one", first=1))
    real_job = world.hass.async_add_executor_job

    async def job(func: Any, *args: Any) -> Any:
        if func.__name__ != "read":
            return await real_job(func, *args)
        if at == "before":
            # the row grows before it is written: the file knows best
            world.log.observe(E2, said("foo: one", first=3))
            await world.log.async_flush()
        found = await real_job(func, *args)
        if at == "after":
            await world.log.async_flush()
        return found

    def sums(tally: Any) -> tuple[int, int]:
        return tally.rows, sum(tally.by.values())

    first = sums(await world.log.async_tally(NOW - 1000, NOW + 1))
    assert first == (3, 4)
    with patch.object(world.hass, "async_add_executor_job", job):
        during = sums(await world.log.async_tally(NOW - 1000, NOW + 1))
    grown = (3, 5) if at == "before" else (3, 4)
    assert during == grown == sums(await world.log.async_tally(NOW - 1000, NOW + 1))
    only = await world.log.async_tally(NOW - 1000, NOW + 1, [E1])
    assert sums(only) == (2, 2)


async def test_two_messages_with_one_number_are_two(world) -> None:
    """After lost settings and a lost position the numbers begin again."""
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said("foo: old", first=1))
    await world.log.async_flush()
    world.log._routers[E1] = mod._Router()
    world.log.observe(E1, said("foo: new", first=1))
    assert (await world.log.async_tally(NOW - 1000, NOW + 1)).rows == 2
    assert texts(await world.page()) == ["new", "old"]


# --- a late answer of before a reload ---------------------------------------------------------


async def test_an_old_poll_after_a_reload_reads_nothing_twice(world) -> None:
    await world.log.async_set({"enabled": True})
    old = world.coordinators[E1].attach_log_observer.call_args.args[0]
    old(said("foo: a", first=1))
    world.log.detach(E1)
    fresh = SimpleNamespace(data=None, _entry=None, attach_log_observer=MagicMock())
    world.log.attach(E1, fresh)
    new = fresh.attach_log_observer.call_args.args[0]
    new(said("foo: a", "foo: b", first=1))
    old(said("foo: a", first=1))
    new(said("foo: a", "foo: b", "foo: c", first=1))
    assert texts(await world.page()) == ["a", "b", "c"]
