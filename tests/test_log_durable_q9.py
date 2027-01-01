"""Log page, quality check Q9: a no that holds, and rows that count once.

Found here and fixed with these tests (all with invented data and clock):

* A switch that was taken back while the disk did not write was answered
  with 200. After a restart the old yes was in force again and nobody had
  been told. Now off holds at once, the answer is 507 ``not_stored`` with
  the state as it is, the page keeps saying so, and the write is tried again
  until the file is read back as meant. A yes only counts once it is on disk.
* When the settings were lost the key for the device references was made
  anew without a word: "delete one device" then found nothing in older rows
  and said "nothing there".
* The limit of rows per router and day started at zero after every restart.
* When the rows were written and the position of the reader was not, a
  restart read the router's lines a second time; and a position stored by
  another action could be ahead of rows that were not written yet.

What stays (docs/log.md, "Grenzen beim Speichern"): if the disk refuses every
write until Home Assistant ends, the old file is all a restart has.
"""
# ruff: noqa: F811 - the fixture ``world`` is imported and then asked for by name

from __future__ import annotations

import asyncio
import json
import logging
import os
import stat
from contextlib import contextmanager
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from core_testkit import USER_ID
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util.file import WriteError
from llm_kit import E1, E2
from test_log_privacy_q5 import restart, stored
from test_router_log_engine import (  # noqa: F401 - fixtures
    MAC,
    T0,
    FakeStore,
    ask,
    codes,
    received,
    request,
    said,
    start,
    world,
)

from custom_components.openwrt_router import llm_log, log_views, store_guard
from custom_components.openwrt_router import router_log_engine as mod
from custom_components.openwrt_router import router_log_store as files_mod
from custom_components.openwrt_router.router_log_model import DAY_MS, device_ref
from custom_components.openwrt_router.router_log_store import (
    LogFiles,
    PartWritten,
    day_of,
)

MAC2 = "02:00:00:00:0b:02"
FLAGS = ("enabled", "presence", "assistant")
NOW = int(T0 * 1000)
TODAY = day_of(NOW)


def psk(mac: str) -> str:
    return f"hostapd: phy0-ap0: AP-STA-POSSIBLE-PSK-MISMATCH {mac}"


def came(mac: str) -> str:
    return f"hostapd: phy0-ap0: AP-STA-CONNECTED {mac} auth_alg=open"


def disk() -> dict[str, Any]:
    return FakeStore.disk[mod.STORAGE_KEY]


@contextmanager
def broken(world: Any, how: str):
    """A disk that does not take the settings.

    silent: Home Assistant until 2026.12 logs and returns. raises: from 2027.1.
    unreadable: the write went through, but nobody can read the file back.
    """
    if how == "unreadable":
        gone = AsyncMock(return_value=store_guard._NOTHING)
        with patch.object(store_guard, "_async_on_disk", gone):
            yield
        return
    save = (
        AsyncMock(return_value=None)
        if how == "silent"
        else AsyncMock(side_effect=WriteError("disk full"))
    )
    with patch.object(world.log._store, "async_save", save):
        yield


async def post(world: Any, view: Any, body: dict[str, Any]) -> tuple[int, dict]:
    answer = await view().post(request(world, body=body))
    return answer.status, json.loads(answer.text)


async def settings_page(world: Any) -> dict[str, Any]:
    answer = await log_views.LogSettingsView().get(request(world))
    assert answer.status == 200
    return json.loads(answer.text)


_probe = iter(range(10**6))


async def works(world: Any, flag: str) -> bool:
    """Does what the switch allows really happen right now?"""
    if flag == "assistant":
        open_at = [
            not (await ask(world, name, {}, tools))[1]
            for tools in (llm_log.TEXT_TOOLS, llm_log.CODE_TOOLS)
            for name in tools
        ]
        assert len(set(open_at)) == 1, "both addresses and both tools answer alike"
        return open_at[0]
    n = next(_probe)
    first = 500_000 + n
    if flag == "enabled":
        world.log.observe(E1, said(f"foo: probe {n} here", first=first))
        own = logging.getLogger(mod.OWN_LOGGER).handlers
        kept = f"probe {n} here" in str(await world.page())
        assert kept == (world.log._handler in own), "own warnings follow the switch"
        return kept
    before = sum(1 for c in codes(await world.page()) if c == "wifi.connected")
    world.log.observe(
        E1, said(came(f"02:00:00:00:{n // 256:02x}:{n % 256:02x}"), first=first)
    )
    return sum(1 for c in codes(await world.page()) if c == "wifi.connected") > before


# --- Q9.1 / Q9.2: a no holds, a yes needs the disk ---------------------------------------


@pytest.mark.parametrize("how", ["silent", "raises"])
@pytest.mark.parametrize("flag", FLAGS)
async def test_a_no_holds_at_once_and_says_that_it_is_not_stored(
    world, flag, how
) -> None:
    assert await world.log.async_set(dict.fromkeys(FLAGS, True)) is None
    await restart(world)
    assert world.log.settings == dict.fromkeys(FLAGS, True)
    assert await works(world, flag)
    with broken(world, how):
        status, body = await post(world, log_views.LogSettingsView, {flag: False})
        assert (status, body["code"]) == (507, "not_stored")
        assert body["details"] == {"reason": "off_not_stored"}
        state = body["state"]
        # what runs and what is confirmed, apart
        assert state[flag] is False
        assert state["not_stored"] == [flag]
        assert "settings_not_stored" in state["problems"]
        assert not await works(world, flag)
        # the card is opened again, and the timer comes round: still said
        await world.log.async_flush()
        again = await settings_page(world)
        assert again[flag] is False and again["not_stored"] == [flag]
        assert disk()["settings"][flag] is True  # what a restart would read
    # the disk writes again: the wish of now is stored and read back
    await world.log.async_flush()
    healed = await settings_page(world)
    assert healed["not_stored"] == [] and healed["problems"] == []
    assert disk()["settings"][flag] is False
    await restart(world)
    assert world.log.settings[flag] is False
    assert not await works(world, flag)
    others = [f for f in FLAGS if f != flag]
    assert all(world.log.settings[f] for f in others), "only what was taken back"


@pytest.mark.parametrize("flag", FLAGS)
async def test_the_limit_a_disk_that_refuses_until_the_end_keeps_the_old_file(
    world, flag
) -> None:
    """Nothing can be proven from an old file alone; the answer said so (507)."""
    await world.log.async_set(dict.fromkeys(FLAGS, True))
    with broken(world, "raises"):
        status, body = await post(world, log_views.LogSettingsView, {flag: False})
        assert status == 507 and body["state"]["not_stored"] == [flag]
        await world.log.async_close()
    world.log = await start(world)
    assert world.log.settings[flag] is True
    # and then nothing pretends otherwise
    assert (await settings_page(world))["not_stored"] == []
    assert await works(world, flag)


@pytest.mark.parametrize("how", ["silent", "raises", "unreadable"])
@pytest.mark.parametrize("flag", FLAGS)
async def test_a_yes_that_is_not_on_disk_switches_nothing_on(world, flag, how) -> None:
    # A store is there already, as on every installation that was used once.
    await world.log.async_set({"enabled": flag != "enabled"})
    since = world.log.since
    with broken(world, how):
        status, body = await post(world, log_views.LogSettingsView, {flag: True})
        assert (status, body["code"]) == (507, "not_stored")
        assert body["details"] == {"reason": "not_switched_on"}
        assert body["state"][flag] is False
        assert world.log.since == since
        assert not await works(world, flag)
        # Only when nobody can read the file may it hold the refused yes.
        assert body["state"]["not_stored"] == ([flag] if how == "unreadable" else [])
        assert disk()["settings"][flag] is (how == "unreadable")
    await world.log.async_flush()
    assert disk()["settings"][flag] is False, "the file follows what is in force"
    assert (await settings_page(world))["not_stored"] == []
    await restart(world)
    assert world.log.settings[flag] is False and not await works(world, flag)
    # with a disk that writes, the same request is done
    status, body = await post(world, log_views.LogSettingsView, {flag: True})
    assert (status, body[flag], body["not_stored"]) == (200, True, [])
    assert await works(world, flag)
    await restart(world)
    assert world.log.settings[flag] is True


async def test_the_new_answer_is_for_administrators_only(world) -> None:
    await world.log.async_set({"enabled": True, "assistant": True})
    with broken(world, "raises"):
        for user in (USER_ID, None):
            answer = await log_views.LogSettingsView().post(
                request(world, user=user, body={"assistant": False})
            )
            body = json.loads(answer.text)
            assert answer.status == 403 and "state" not in body
    assert world.log.settings["assistant"] is True


async def test_one_request_with_a_no_and_a_yes_does_only_the_no(world) -> None:
    await world.log.async_set({"enabled": True, "assistant": True})
    with broken(world, "silent"):
        status, body = await post(
            world, log_views.LogSettingsView, {"assistant": False, "presence": True}
        )
    assert status == 507 and body["details"] == {"reason": "not_switched_on"}
    state = body["state"]
    assert (state["assistant"], state["presence"]) == (False, False)
    assert state["not_stored"] == ["assistant"]


async def test_one_more_try_after_a_minute_and_then_with_every_flush(world) -> None:
    await world.log.async_set({"enabled": True, "assistant": True})
    timers: list[tuple[float, Any]] = []

    def later(_hass: Any, delay: float, action: Any) -> Any:
        timers.append((delay, action))
        return MagicMock()

    with patch.object(mod, "async_call_later", later):
        with broken(world, "raises"):
            assert await world.log.async_set({"assistant": False}) == "off_not_stored"
            assert [delay for delay, _ in timers] == [store_guard.RETRY_S]
            await world.log.async_flush()
            assert len(timers) == 1, "no timer per failed try"
        assert world.log.not_stored == ["assistant"]
        await timers[0][1](None)
    assert world.log.not_stored == [] and world.log.problem is None
    assert disk()["settings"]["assistant"] is False


async def test_a_write_under_way_neither_delays_nor_undoes_a_no(world) -> None:
    await world.log.async_set({"enabled": True, "assistant": True})
    world.log.observe(E1, said("foo: a", first=1))
    saved: list[bool] = []
    real_save = world.log._store.async_save

    async def save(data: Any) -> None:
        saved.append(data["settings"]["assistant"])
        await real_save(data)

    entered, go = asyncio.Event(), asyncio.Event()
    real_job = world.hass.async_add_executor_job

    async def job(func: Any, *args: Any) -> Any:
        if getattr(func, "__name__", "") == "_write":
            entered.set()
            await go.wait()
        return await real_job(func, *args)

    with (
        patch.object(world.log._store, "async_save", save),
        patch.object(world.hass, "async_add_executor_job", job),
    ):
        flush = asyncio.ensure_future(world.log.async_flush())
        await entered.wait()
        # the rows are being written, the store was not written yet
        revoke = asyncio.ensure_future(world.log.async_set({"assistant": False}))
        await asyncio.sleep(0)
        assert world.log.settings["assistant"] is False
        assert not await works(world, "assistant")
        go.set()
        await asyncio.gather(flush, revoke)
    assert saved and not any(saved), "no write after the no still says yes"
    assert disk()["settings"]["assistant"] is False
    assert "foo" in stored(world) and (await world.page())["marks"]


async def test_a_yes_being_stored_does_not_outlive_a_later_no(world) -> None:
    await world.log.async_set({"enabled": True})
    entered, go = asyncio.Event(), asyncio.Event()
    real_save = world.log._store.async_save
    first = True

    async def save(data: Any) -> None:
        nonlocal first
        if first:
            first = False
            entered.set()
            await go.wait()
        await real_save(data)

    with patch.object(world.log._store, "async_save", save):
        yes = asyncio.ensure_future(world.log.async_set({"assistant": True}))
        await entered.wait()
        no = asyncio.ensure_future(world.log.async_set({"assistant": False}))
        await asyncio.sleep(0)
        go.set()
        assert await yes is None and await no is None
    assert world.log.settings["assistant"] is False
    assert disk()["settings"]["assistant"] is False
    assert not await works(world, "assistant")


@pytest.mark.parametrize("tools", [llm_log.TEXT_TOOLS, llm_log.CODE_TOOLS])
async def test_an_answer_being_read_while_the_yes_is_taken_back_does_not_leave(
    world, tools
) -> None:
    await world.log.async_set({"enabled": True, "assistant": True})
    world.log.observe(E1, said("foo: secret enough", first=1))
    real_tally = world.log.async_tally
    real_page = llm_log.async_log_page

    async def tally(*args: Any, **more: Any) -> Any:
        found = await real_tally(*args, **more)
        await world.log.async_set({"assistant": False})
        return found

    async def page(*args: Any, **more: Any) -> Any:
        found = await real_page(*args, **more)
        await world.log.async_set({"assistant": False})
        return found

    with patch.object(world.log, "async_tally", tally):
        body, error = await ask(world, "log_summary", {}, tools)
    assert error and body["error"] == "switched_off" and "items" not in body
    await world.log.async_set({"assistant": True})
    with patch.object(llm_log, "async_log_page", page):
        body, error = await ask(world, "log_search", {}, tools)
    assert error and body["error"] == "switched_off" and "items" not in body
    assert "secret" not in json.dumps(body)


async def test_stopping_claims_nothing_and_warns_nobody(world, caplog) -> None:
    await world.log.async_set({"enabled": True, "assistant": True})
    world.log.observe(E1, said("foo: last words", first=1))
    # Home Assistant only notes a write while it stops; nothing can be read back
    with (
        patch.object(world.log._store, "async_save", AsyncMock(return_value=None)),
        caplog.at_level(logging.WARNING),
    ):
        await world.log._on_stop(None)
    assert "not on disk" not in caplog.text
    assert world.log.problems == []
    assert "last words" in stored(world)


@pytest.mark.parametrize(
    "key", [None, "zz", "ab" * 31, 7], ids=["none", "no hex", "short", "number"]
)
async def test_a_store_without_a_whole_key_gives_no_yes(world, key) -> None:
    await world.log.async_set(dict.fromkeys(FLAGS, True))
    await world.log.async_close()
    raw = disk()
    if key is None:
        del raw["key"]
    else:
        raw["key"] = key
    world.log = await start(world)
    assert world.log.settings == dict.fromkeys(FLAGS, False)
    assert not await works(world, "assistant")


async def test_a_store_of_1_86_2_is_read_as_before(world) -> None:
    """No new field is needed; the way back is the same file."""
    key = "5a" * 32
    FakeStore.disk[mod.STORAGE_KEY] = {
        "settings": {"enabled": True, "presence": False, "assistant": True},
        "key": key,
        "since": T0 - 50,
        "routers": {E1: {"cursor": [7, NOW - 5000, NOW - 5000], "seq": 3}},
        "counts": {TODAY: {E1: {"lines": 7, "dns": 2}}},
    }
    world.log = await start(world)
    assert world.log.settings == {"enabled": True, "presence": False, "assistant": True}
    assert world.log.key.hex() == key and world.log.since == T0 - 50
    assert world.log.problems == []
    world.log.observe(
        E1,
        [
            {"id": 7, "time": NOW - 5000, "msg": "foo: old", "source": 1},
            {"id": 8, "time": NOW, "msg": "foo: new", "source": 1},
        ],
    )
    assert [m["text"] for m in (await world.page())["marks"]] == ["new"]
    await world.log.async_flush()
    assert world.log.counted(NOW, NOW + 1)[E1] == {"lines": 8, "dns": 2}
    # what 1.86.2 reads from the file is still there, in its form
    now = disk()
    assert now["key"] == key and now["settings"]["assistant"] is True
    assert now["routers"][E1]["cursor"][0] == 8 and now["routers"][E1]["seq"] == 4
    assert now["counts"][TODAY][E1]["lines"] == 8


@pytest.mark.parametrize("flag", ["assistant", "enabled"])
async def test_with_the_store_of_home_assistant_itself(world, tmp_path, flag) -> None:
    """The real ``Store``, its real file, a write refused below it."""
    home = HomeAssistant(str(tmp_path / "ha"))
    refuse = WriteError("disk full")
    try:
        await world.log.async_close()
        with patch.object(mod, "Store", lambda _h, *a, **kw: Store(home, *a, **kw)):
            world.log = await start(world)
            assert (
                await world.log.async_set({"enabled": True, "assistant": True}) is None
            )
            await restart(world)
            assert world.log.settings[flag] is True
            with (
                patch(
                    "homeassistant.helpers.storage.write_utf8_file_atomic",
                    side_effect=refuse,
                ),
                patch(
                    "homeassistant.helpers.storage.write_utf8_file", side_effect=refuse
                ),
            ):
                status, body = await post(
                    world, log_views.LogSettingsView, {flag: False}
                )
                assert status == 507 and body["state"]["not_stored"] == [flag]
                assert world.log.settings[flag] is False
                other = "enabled" if flag == "assistant" else "assistant"
                status, body = await post(
                    world, log_views.LogSettingsView, {"presence": True}
                )
                assert status == 507 and body["state"]["presence"] is False
                assert body["state"][other] is True
            # the disk writes again
            await world.log.async_flush()
            assert world.log.not_stored == []
            await restart(world)
            assert world.log.settings[flag] is False
            assert world.log.settings["presence"] is False
    finally:
        await world.log.async_close()
        await home.async_stop(force=True)
        world.log = await start(world)


async def test_a_first_yes_on_a_new_installation_that_cannot_write(
    world, tmp_path
) -> None:
    """No file yet and none written: a restart reads nothing, so nothing is said."""
    home = HomeAssistant(str(tmp_path / "ha"))
    refuse = WriteError("disk full")
    try:
        await world.log.async_close()
        with patch.object(mod, "Store", lambda _h, *a, **kw: Store(home, *a, **kw)):
            world.log = await start(world)
            with (
                patch(
                    "homeassistant.helpers.storage.write_utf8_file_atomic",
                    side_effect=refuse,
                ),
                patch(
                    "homeassistant.helpers.storage.write_utf8_file", side_effect=refuse
                ),
            ):
                status, body = await post(
                    world, log_views.LogSettingsView, {"enabled": True}
                )
                assert status == 507 and body["details"] == {
                    "reason": "not_switched_on"
                }
                assert body["state"]["enabled"] is False
                assert body["state"]["not_stored"] == []
                assert not os.path.exists(world.log._store.path)
            await restart(world)
            assert world.log.settings["enabled"] is False
    finally:
        await world.log.async_close()
        await home.async_stop(force=True)
        world.log = await start(world)


# --- Q9.3: when nobody knows any more which rows are about a device ------------------------


async def lose_the_settings(world: Any, how: str) -> tuple[str, str]:
    await world.log.async_set({"enabled": True, "presence": True, "assistant": True})
    world.log.observe(E1, said(psk(MAC), psk(MAC2), "foo: hello", first=1))
    world.log.observe(E2, said(came(MAC), psk(MAC2), first=1))
    await world.log.async_close()
    old = device_ref(MAC, world.log.key), device_ref(MAC2, world.log.key)
    assert stored(world).count(old[0]) == 2 and stored(world).count(old[1]) == 2
    if how == "gone":
        FakeStore.disk.pop(mod.STORAGE_KEY)
    else:
        disk()["key"] = "damaged"
    world.log = await start(world)
    return old


@pytest.mark.parametrize("how", ["gone", "damaged"])
async def test_lost_settings_are_said_and_a_delete_claims_no_more_than_it_did(
    world, how
) -> None:
    old = await lose_the_settings(world, how)
    assert world.log.settings == dict.fromkeys(FLAGS, False), "no yes from nowhere"
    state = await settings_page(world)
    assert state["unmapped_until"] == TODAY
    assert state["problems"] == ["mapping_lost"]
    status, body = await post(world, log_views.LogDeleteView, {"mac": MAC})
    assert (status, body["deleted"], body["complete"]) == (200, 0, False)
    assert all(ref in stored(world) for ref in old), "nothing was guessed or wiped"
    # also at the second start, when the store is there again
    await restart(world)
    assert (await settings_page(world))["unmapped_until"] == TODAY
    # rows of now are found and deleted, of this device only
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said(psk(MAC), psk(MAC2), "foo: later", first=50))
    received(world, f"hostapd: about {MAC}", T0)
    new = device_ref(MAC, world.log.key), device_ref(MAC2, world.log.key)
    assert not set(new) & set(old)
    await world.log.async_flush()
    status, body = await post(world, log_views.LogDeleteView, {"mac": MAC})
    assert (status, body["deleted"], body["complete"]) == (200, 1, False)
    text = stored(world)
    assert new[0] not in text and new[1] in text and "later" in text
    assert all(ref in text for ref in old)
    assert not world.log._routers[E1].received, "lines still to come are dropped"
    # "delete everything" ends it: no row is left that the old key named
    status, body = await post(world, log_views.LogDeleteView, {"all": True})
    assert (status, body["unmapped_until"], body["problems"]) == (200, None, [])
    assert body["complete"] is True
    status, body = await post(world, log_views.LogDeleteView, {"mac": MAC})
    assert (body["deleted"], body["complete"]) == (0, True)
    await restart(world)
    assert (await settings_page(world))["unmapped_until"] is None


async def test_the_limit_ends_when_the_old_rows_have_run_out(world) -> None:
    await lose_the_settings(world, "gone")
    assert world.log.unmapped
    world.now = T0 + 20 * 86400
    world.log._tidied = None
    await world.log.async_flush()
    assert world.log.unmapped, "warnings of then are still there"
    world.now = T0 + 95 * 86400
    world.log._tidied = None
    await world.log.async_flush()
    assert not world.log.unmapped
    assert (await settings_page(world))["problems"] == []


async def test_with_the_key_in_hand_no_hit_is_a_whole_answer(world) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said(psk(MAC2), first=1))
    await restart(world)
    status, body = await post(world, log_views.LogDeleteView, {"mac": MAC})
    assert (status, body["deleted"], body["complete"]) == (200, 0, True)
    assert body["unmapped_until"] is None
    assert device_ref(MAC2, world.log.key) in stored(world)


async def test_a_new_home_assistant_has_lost_nothing(world) -> None:
    assert world.log.key_lost is None and world.log.problems == []
    await restart(world)
    assert world.log.key_lost is None
    assert (await settings_page(world))["unmapped_until"] is None


# --- Q9.4: the limit of a day is the limit of a day -------------------------------------------


def of(body: dict[str, Any], router: str) -> list[str]:
    return [m["code"] for m in body["marks"] if m["router_name"] == router]


async def test_the_limit_of_a_day_holds_over_restarts(world, monkeypatch) -> None:
    monkeypatch.setattr(mod, "DAY_ROWS_MAX", 5)
    await world.log.async_set({"enabled": True})
    words = [f"foo: w{chr(97 + i)}" for i in range(26)]
    world.log.observe(E1, said(*words[:6], first=1))
    world.log.observe(E2, said(*words[:3], first=1))
    await restart(world)
    world.log.observe(E1, said(*words[6:8], first=7))
    world.log.observe(E2, said(*words[3:6], first=4))
    await restart(world)
    world.log.observe(E1, said(words[8], first=9))
    body = await world.page()
    for router in ("Gateway Office", "AP Hall"):
        assert of(body, router).count("message") == 5, router
        assert "log.capped" in of(body, router)
    counted = world.log.counted(NOW, NOW + 1)
    assert (counted[E1]["capped"], counted[E2]["capped"]) == (4, 1)
    # a warning is never capped
    world.log.observe(E1, said("foo: it burns", first=10, pri=3))
    assert "it burns" in str(await world.page())
    # the next day in UTC starts anew
    world.now = T0 + 86400
    await restart(world)
    world.log.observe(E1, said(*words[10:17], at=world.now, first=11))
    body = await world.page(**{"from": world.now - 3600})
    fresh = [m for m in body["marks"] if m["ts"] >= world.now - 1 and m["text"]]
    assert len(fresh) == 5


async def test_equal_lines_are_one_row_of_the_limit(world, monkeypatch) -> None:
    monkeypatch.setattr(mod, "DAY_ROWS_MAX", 5)
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said(*["foo: same again"] * 40, first=1))
    world.log.observe(E1, said(*(f"foo: x{c}" for c in "abcde"), first=41))
    body = await world.page()
    assert codes(body).count("message") == 5 and "log.capped" in codes(body)
    same = next(m for m in body["marks"] if m["text"] == "same again")
    assert same["log"]["count"] == 40


async def test_a_store_without_the_number_counts_the_day_once(
    world, monkeypatch
) -> None:
    monkeypatch.setattr(mod, "DAY_ROWS_MAX", 5)
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said(*(f"foo: x{c}" for c in "abcde"), first=1))
    await world.log.async_close()
    # as 1.86.2 left it: no day in the store, no position beside the rows
    for saved in disk()["routers"].values():
        del saved["day"], saved["day_rows"]
    for path in world.log.files.base.rglob("position.json"):
        path.unlink()
    with patch.object(
        LogFiles, "count_rows", autospec=True, side_effect=LogFiles.count_rows
    ) as count:
        world.log = await start(world)
        assert [c.args[1:] for c in count.call_args_list] == [(E1, TODAY)]
        world.log.observe(E1, said("foo: one more", first=6))
        assert codes(await world.page()).count("message") == 5
        # from now on the number is stored: nothing is counted again
        await restart(world)
        assert count.call_count == 1
    world.log.observe(E1, said("foo: and another", first=7))
    assert codes(await world.page()).count("message") == 5


async def test_a_poll_reads_no_file(world, monkeypatch) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said("foo: a", first=1))
    await world.log.async_flush()
    with patch.object(files_mod, "_rows", side_effect=AssertionError("read")):
        world.log.observe(E1, said("foo: b", first=2))
        await world.log.async_flush()


async def test_a_late_line_of_yesterday_does_not_open_the_day_anew(
    world, monkeypatch
) -> None:
    monkeypatch.setattr(mod, "DAY_ROWS_MAX", 5)
    midnight = (int(T0) // 86400 + 1) * 86400
    world.now = midnight + 30
    await world.log.async_set({"enabled": True})
    world.log.observe(
        E1, said(*(f"foo: x{c}" for c in "abcde"), at=midnight + 10, first=1)
    )
    world.log.observe(E1, said("foo: straggler", at=midnight - 20, first=6))
    world.log.observe(E1, said("foo: after", at=midnight + 25, first=7))
    body = await world.page(**{"from": midnight - 3600})
    assert "straggler" in str(body) or codes(body).count("log.capped")
    assert "after" not in str(body)


# --- Q9.5: every line of a router counts once ---------------------------------------------------


def crash(world: Any) -> None:
    """Home Assistant ends without a last word."""
    for unsub in world.log._unsub:
        unsub()
    world.log._remove_handler()
    world.log._close_receiver()


async def test_rows_on_disk_and_a_lost_position_are_not_read_again(world) -> None:
    await world.log.async_set({"enabled": True})
    lines = said(
        "foo: only once",
        "foo: twin",
        "foo: twin",
        "dnsmasq: query[A] x.example from 10.0.0.9",
        first=1,
    )
    for router in (E1, E2):
        world.log.observe(router, lines)
    with broken(world, "silent"):
        await world.log.async_flush()
        assert world.log.problem == "write_failed"
        await world.log.async_close()
    assert "routers" not in disk() or E1 not in disk()["routers"]
    world.log = await start(world)
    # the routers still have all of it, and one line more
    for router in (E1, E2):
        world.log.observe(router, [*lines, *said("foo: fresh", first=5)])
    await world.log.async_flush()
    text = stored(world)
    assert text.count("only once") == 2, "once per router"
    assert text.count('"x":"twin"') == 2 and text.count("fresh") == 2
    body = await world.page()
    for router in ("Gateway Office", "AP Hall"):
        got = {
            m["text"]: m["log"]["count"]
            for m in body["marks"]
            if m["router_name"] == router
        }
        # two lines that really said the same stay two; none became four
        assert got == {"only once": 1, "twin": 2, "fresh": 1}, router
    assert len({m["id"] for m in body["marks"]}) == 6, "no number is used twice"
    for router in (E1, E2):
        assert world.log.counted(NOW, NOW + 1)[router] == {"lines": 5, "dns": 1}


async def test_a_position_is_never_stored_ahead_of_its_rows(world) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said("foo: not written yet", first=1))
    # something else stores meanwhile
    await world.log.async_forget_router(E2)
    assert E1 not in disk()["routers"]
    crash(world)
    world.log = await start(world)
    world.log.observe(E1, said("foo: not written yet", first=1))
    assert [m["text"] for m in (await world.page())["marks"]] == ["not written yet"]
    await world.log.async_flush()
    assert stored(world).count("not written yet") == 1
    assert disk()["routers"][E1]["cursor"][0] == 1


async def test_a_crash_before_the_write_loses_and_doubles_nothing(world) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said("foo: a", first=1))
    await world.log.async_flush()
    world.log.observe(E1, said("foo: b", "foo: c", first=2))
    crash(world)
    world.log = await start(world)
    world.log.observe(E1, said("foo: a", "foo: b", "foo: c", first=1))
    await world.log.async_flush()
    assert sorted(m["text"] for m in (await world.page())["marks"]) == ["a", "b", "c"]
    assert world.log.counted(NOW, NOW + 1)[E1]["lines"] == 3


async def test_a_write_that_stops_half_way_writes_the_rest_only(world) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said("foo: plain", first=1))
    world.log.observe(E1, said("foo: loud", first=2, pri=3))
    real_add, calls = files_mod._add, []

    def add(path: Any, blob: bytes) -> None:
        calls.append(path.name)
        if len(calls) == 2:
            raise OSError(28, "full")
        real_add(path, blob)

    with patch.object(files_mod, "_add", add):
        await world.log.async_flush()
    assert world.log.problem == "write_failed"
    first = stored(world)
    assert first.count("plain") + first.count("loud") == 1
    assert not list(world.log.files.base.rglob("position.json*"))
    assert E1 not in disk()["routers"], "the position waits for the rest"
    assert len((await world.page())["marks"]) == 2, "the page shows both, once"
    await world.log.async_flush()
    assert world.log.problem is None
    text = stored(world)
    assert (text.count("plain"), text.count("loud")) == (1, 1)
    assert len((await world.page())["marks"]) == 2
    assert disk()["routers"][E1]["cursor"][0] == 2
    await restart(world)
    world.log.observe(
        E1, said("foo: plain", first=1) + said("foo: loud", first=2, pri=3)
    )
    await world.log.async_flush()
    text = stored(world)
    assert (text.count("plain"), text.count("loud")) == (1, 1)


async def test_a_router_that_restarted_after_a_lost_position(world) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said("foo: before", first=40))
    with broken(world, "raises"):
        await world.log.async_close()
    world.log = await start(world)
    # its numbers start again: these are new lines, whatever they are called
    world.now = T0 + 120
    world.log.observe(E1, said("foo: before", "foo: booted", at=T0 + 100, first=1))
    await world.log.async_flush()
    body = await world.page()
    assert codes(body).count("log.restart") == 1
    assert sorted(m["text"] for m in body["marks"] if m["text"]) == [
        "before",
        "before",
        "booted",
    ]


async def test_lines_that_filled_a_gap_are_not_filled_in_again(world) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said("foo[1]: a", first=1))
    received(world, "lost one", T0 + 5)
    world.now = T0 + 60
    late = said("foo[1]: z", at=T0 + 60, first=4)
    world.log.observe(E1, late)
    with broken(world, "silent"):
        await world.log.async_close()
    world.log = await start(world)
    received(world, "lost one", T0 + 61)  # sent again, or forged
    world.log.observe(E1, late)
    await world.log.async_flush()
    body = await world.page()
    assert sorted(m["text"] or m["code"] for m in body["marks"]) == [
        "a",
        "log.gap",
        "lost one",
        "z",
    ]
    assert stored(world).count("lost one") == 1


async def test_a_damaged_position_is_not_followed(world) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said("foo: a", first=1))
    await world.log.async_flush()
    world.log.observe(E1, said("foo: b", first=2))
    with broken(world, "silent"):
        await world.log.async_close()
    path = world.log.files.base / E1 / "position.json"
    good = json.loads(path.read_text())
    assert (good["seq"], good["cursor"][0]) == (2, 2)
    path.write_text(json.dumps({**good, "cursor": "nonsense"}))
    world.log = await start(world)
    # the store's older position: "b" may come twice, but "a" is not read again
    assert world.log._routers[E1].cursor.last_id == 1


async def test_the_store_wins_when_it_is_as_far_as_the_rows(world) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said("foo: a", first=1))
    await world.log.async_flush()
    # lines that only count move the position without a row
    world.log.observe(E1, said("dnsmasq: query[A] x.example from 10.0.0.9", first=2))
    await world.log.async_close()
    assert disk()["routers"][E1]["cursor"][0] == 2
    world.log = await start(world)
    assert world.log._routers[E1].cursor.last_id == 2
    assert world.log.counted(NOW, NOW + 1)[E1] == {"lines": 2, "dns": 1}


# --- the files -----------------------------------------------------------------------------------


def row(i: int, c: str = "m", t: int = NOW) -> dict[str, Any]:
    return {"i": i, "t": t, "c": c, "p": "foo", "x": f"text {i}"}


def test_a_position_goes_with_its_rows_and_is_private(tmp_path) -> None:
    files = LogFiles(tmp_path / "log")
    files.append("gw", [row(1)], TODAY, position={"seq": 1, "cursor": [1, 2, 3]})
    path = tmp_path / "log" / "gw" / "position.json"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert files.positions() == {"gw": {"seq": 1, "cursor": [1, 2, 3]}}
    # it is no row and no size of the log
    assert files.usage() == (
        (tmp_path / "log" / "gw" / f"{TODAY}.m.jsonl").stat().st_size,
        TODAY,
    )
    assert [r["i"] for _n, r in files.search(["gw"], 0, NOW + 1).rows] == [1]
    # broken, too big or a link: says nothing, breaks nothing
    path.write_text("{half")
    assert files.positions() == {}
    path.write_text("[1, 2]")
    assert files.positions() == {}
    path.unlink()
    os.symlink(tmp_path / "elsewhere", path)
    assert files.positions() == {}


def test_a_part_that_is_refused_leaves_the_file_as_it_was(tmp_path) -> None:
    files = LogFiles(tmp_path / "log")
    files.append("gw", [row(1)], TODAY, position={"seq": 1})
    plain = tmp_path / "log" / "gw" / f"{TODAY}.m.jsonl"
    before = plain.read_bytes()
    with (
        patch.object(files_mod.os, "fsync", side_effect=OSError(28, "full")),
        pytest.raises(OSError) as refused,
    ):
        files.append("gw", [row(2), row(3)], TODAY)
    assert not isinstance(refused.value, PartWritten)
    assert plain.read_bytes() == before, "no whole line of a refused part stays"
    # the first part got through, the second did not: only that is said
    real = files_mod._add

    def add(path: Any, blob: bytes) -> None:
        if ".w." in path.name:
            raise OSError(28, "full")
        real(path, blob)

    with patch.object(files_mod, "_add", add), pytest.raises(PartWritten) as part:
        files.append("gw", [row(4), row(5, "w")], TODAY, position={"seq": 5})
    assert part.value.done == {4}
    assert files.positions() == {"gw": {"seq": 1}}, "the old position stays"
    assert not list((tmp_path / "log").rglob("*.tmp"))
    # no room for the position: then no row is added either
    with (
        patch.object(files_mod, "_write", side_effect=OSError(28, "full")),
        pytest.raises(OSError) as early,
    ):
        files.append("gw", [row(6)], TODAY, position={"seq": 6})
    assert not isinstance(early.value, PartWritten)
    assert [r["i"] for _n, r in files.search(["gw"], 0, NOW + 1).rows] == [4, 1]


def test_a_position_without_rows_goes_with_them(tmp_path) -> None:
    files = LogFiles(tmp_path / "log")
    old = NOW - 100 * DAY_MS
    files.append("gw", [row(1, t=old)], TODAY, position={"seq": 1})
    files.append("ap", [row(1)], TODAY, position={"seq": 1})
    files.expire(NOW)
    assert files.routers() == ["ap"]
    assert set(files.positions()) == {"ap"}
    assert files.count_rows("ap", TODAY) == 1
    assert files.count_rows("ap", day_of(NOW - DAY_MS)) == 0


# --- Q9.6: the time limits, to the millisecond -----------------------------------------------


@pytest.mark.parametrize(("cls", "days"), [("w", 90), ("m", 30), ("d", 14), ("c", 7)])
def test_a_day_goes_exactly_one_day_after_its_time(tmp_path, cls, days) -> None:
    """Days run in UTC: a row stays its days and at most one day more."""
    files = LogFiles(tmp_path / "log")
    start_of_day = NOW - NOW % DAY_MS
    files.append(
        "gw", [row(1, cls, start_of_day), row(2, cls, start_of_day + DAY_MS - 1)], TODAY
    )
    edge = start_of_day + (days + 1) * DAY_MS
    assert files.expire(edge) == 0
    assert len(files.search(["gw"], 0, edge).rows) == 2
    assert files.expire(edge + 1) == 1
    assert files.search(["gw"], 0, edge).rows == []
    assert files.routers() == [], "an empty folder goes, too"
