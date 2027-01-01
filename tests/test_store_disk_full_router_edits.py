"""Port forwards, VPN devices and "open for a time" on a disk that does not write.

Until Home Assistant 2026.12 ``Store.async_save`` logged a failed write, from
2027.1 it raises. These three modules change the router and keep a record
next to it. Two rules hold on every version:

- A record that is the way back (the end of a limited time, the copy of a
  removed forward, the entry of a new VPN device) is written *before* the
  router is touched. If that write is refused, the router is not touched and
  the panel says why (``not_stored``).
- A write *after* the router changed never turns the router's answer into an
  error. It is logged and tried once more a minute later.

The disk here raises like 2027.1 does; the last test asks the real ``Store``
what the installed Home Assistant does. Routers, names and addresses are
invented.
"""

from __future__ import annotations

import copy
import logging
from typing import Any, ClassVar
from unittest.mock import AsyncMock, patch

import pytest
import test_port_edit as tp
import test_vpn_devices as tv
from core_testkit import make_hass
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util.file import WriteError
from test_port_edit import quiet  # noqa: F401 - fixture
from test_port_openings import forward
from test_remote_access import answering, peers_world  # noqa: F401 - fixture

from custom_components.openwrt_router import port_edit as pe
from custom_components.openwrt_router import remote_timer as rt
from custom_components.openwrt_router import store_guard
from custom_components.openwrt_router import vpn_devices as vd


class Disk:
    """A store per key; ``left`` writes still work, None: all of them."""

    left: ClassVar[int | None] = None
    saved: ClassVar[dict[str, Any]] = {}
    refused: ClassVar[int] = 0
    later: ClassVar[list[tuple[str, Any, float]]] = []

    def __init__(self, _hass: Any, _version: int, key: str, **_: Any) -> None:
        self.key = key

    async def async_load(self) -> Any:
        return copy.deepcopy(Disk.saved.get(self.key))

    async def async_save(self, data: Any) -> None:
        if Disk.left == 0:
            Disk.refused += 1
            raise WriteError("disk full")
        if Disk.left is not None:
            Disk.left -= 1
        Disk.saved[self.key] = copy.deepcopy(data)

    def async_delay_save(self, data_func: Any, delay: float = 0) -> None:
        Disk.later.append((self.key, data_func, delay))


@pytest.fixture(autouse=True)
def disk(quiet: Any, answering: Any) -> Any:  # noqa: F811
    Disk.left, Disk.saved, Disk.refused, Disk.later = None, {}, 0, []
    with (
        patch.object(pe, "Store", Disk),
        patch.object(rt, "Store", Disk),
        patch.object(vd, "Store", Disk),
    ):
        yield Disk


def commits(world: Any) -> list[str]:
    return [c for c in world.router.commands if "commit" in c]


def kept(world: Any) -> list[Any]:
    return pe.removed_ports(world.hass)._items.get("gw", [])


# --- the helpers ------------------------------------------------------------------------


async def test_a_write_after_the_change_is_tried_again_later(
    caplog: pytest.LogCaptureFixture,
) -> None:
    Disk.left = 0
    store = Disk(None, 1, "probe")
    data = {"a": [1]}
    with caplog.at_level(logging.WARNING):
        assert await store_guard.async_save_or_later(store, data, "A record") is False
    [(key, again, delay)] = Disk.later
    assert (key, delay) == ("probe", store_guard.RETRY_S)
    data["a"].append(2)  # what is written later is what was meant then
    assert again() == {"a": [1]}
    assert "A record could not be stored (WriteError)" in caplog.text
    Disk.left = None
    assert await store_guard.async_save_or_later(store, data, "A record") is True
    assert len(Disk.later) == 1


async def test_a_write_before_the_change_refuses(
    caplog: pytest.LogCaptureFixture,
) -> None:
    Disk.left = 0
    with (
        caplog.at_level(logging.WARNING),
        pytest.raises(store_guard.NotStoredError) as err,
    ):
        await store_guard.async_save_surely(Disk(None, 1, "probe"), {}, "A record")
    assert err.value.translation_key == "not_stored"
    assert isinstance(err.value, HomeAssistantError)
    assert Disk.later == []
    assert "disk full" not in caplog.text


async def test_the_helpers_hide_no_bug() -> None:
    class Buggy:
        async def async_save(self, _data: Any) -> None:
            raise TypeError("a bug")

    with pytest.raises(TypeError):
        await store_guard.async_save_or_later(Buggy(), {}, "A record")
    with pytest.raises(TypeError):
        await store_guard.async_save_surely(Buggy(), {}, "A record")


# --- port forwards ------------------------------------------------------------------------


async def test_no_forward_opens_for_a_time_nobody_stored() -> None:
    world = await tp.make()
    Disk.left = 0
    status, body = await tp.ask(world, "create", **tp.wish(hours=4))
    assert (status, body["code"]) == (507, "not_stored")
    assert commits(world) == [] and tp.added(world) == {}
    assert rt.async_timers(world.hass)._until == {}


async def test_a_forward_without_a_time_needs_no_disk() -> None:
    world = await tp.make()
    Disk.left = 0
    assert (await tp.ask(world, "create", **tp.wish()))[0] == 200
    assert len(tp.added(world)) == 1


async def test_nothing_is_removed_whose_copy_nobody_stored() -> None:
    world = await tp.make(forward())
    before = copy.deepcopy(world.router.firewall)
    [row] = pe.async_get_ports(world.hass, "gw").panel_rows()
    Disk.left = 0
    status, body = await tp.ask(world, "remove", sections=[row["section"]])
    assert (status, body["code"]) == (507, "not_stored")
    assert commits(world) == [] and world.router.firewall == before
    assert kept(world) == []
    assert (await tp.ask(world, None))[1]["routers"][0]["removed"] == []


async def test_a_removed_forward_is_removed_whatever_the_disk_says_then() -> None:
    world = await tp.make(forward())
    [row] = pe.async_get_ports(world.hass, "gw").panel_rows()
    Disk.left = 1  # the copy is stored, nothing after it
    status, _ = await tp.ask(world, "remove", sections=[row["section"]])
    assert status == 200
    assert len(commits(world)) == 1
    assert not [v for v in world.router.firewall.values() if v[".type"] == "redirect"]
    [item] = kept(world)
    assert Disk.saved[pe.STORE_KEY]["gw"][0]["id"] == item["id"]
    assert [key for key, *_ in Disk.later] == [pe.STORE_KEY]


async def test_a_removed_forward_with_a_time_is_removed_as_well() -> None:
    world = await tp.make()
    assert (await tp.ask(world, "create", **tp.wish(hours=4)))[0] == 200
    [section] = tp.added(world)
    Disk.left = 1
    assert (await tp.ask(world, "remove", sections=[section]))[0] == 200
    assert tp.added(world) == {}
    assert rt.async_timers(world.hass)._until == {}
    assert {key for key, *_ in Disk.later} == {pe.STORE_KEY, rt.STORE_KEY}


async def test_a_refused_removal_is_still_the_routers_refusal() -> None:
    world = await tp.make(forward())
    [row] = pe.async_get_ports(world.hass, "gw").panel_rows()
    world.router.shell_rc = 9
    Disk.left = 1
    status, body = await tp.ask(world, "remove", sections=[row["section"]])
    assert (status, body["code"]) == (409, "unsaved_changes")
    assert kept(world) == []


async def test_what_comes_back_is_back_whatever_the_disk_says_then() -> None:
    world = await tp.make(forward())
    [row] = pe.async_get_ports(world.hass, "gw").panel_rows()
    assert (await tp.ask(world, "remove", sections=[row["section"]]))[0] == 200
    [item] = kept(world)
    Disk.left = 0
    assert (await tp.ask(world, "restore", id=item["id"]))[0] == 200
    assert len(tp.added(world)) == 1
    assert kept(world) == []
    assert [key for key, *_ in Disk.later] == [pe.STORE_KEY]


async def test_nothing_comes_back_for_a_time_nobody_stored() -> None:
    world = await tp.make()
    assert (await tp.ask(world, "create", **tp.wish(hours=4)))[0] == 200
    [section] = tp.added(world)
    assert (await tp.ask(world, "remove", sections=[section]))[0] == 200
    [item] = kept(world)
    done = len(commits(world))
    Disk.left = 0
    status, body = await tp.ask(world, "restore", id=item["id"])
    assert (status, body["code"]) == (507, "not_stored")
    assert len(commits(world)) == done and tp.added(world) == {}
    assert rt.async_timers(world.hass)._until == {}
    assert kept(world) == [item]


# --- the end of a limited time ---------------------------------------------------------------


async def timers_with_one() -> tuple[rt.RemoteTimers, AsyncMock]:
    timers = rt.RemoteTimers(make_hass())
    close = AsyncMock()
    with patch.object(rt.RemoteTimers, "attached", return_value=True):
        await timers.async_attach("uid", "Zuhause", close)
    return timers, close


async def test_an_end_nobody_stored_is_no_end() -> None:
    timers, _ = await timers_with_one()
    Disk.left = 0
    with pytest.raises(store_guard.NotStoredError):
        await timers.async_set_end("uid", 3600)
    assert timers.until("uid") is None
    assert rt.async_call_later.waits == []


async def test_an_end_nobody_stored_keeps_the_one_before() -> None:
    timers, _ = await timers_with_one()
    await timers.async_set_end("uid", 3600)
    before = timers.until("uid")
    Disk.left = 0
    with pytest.raises(store_guard.NotStoredError):
        await timers.async_set_end("uid", 7200)
    assert timers.until("uid") == before
    assert [seconds for seconds, _ in rt.async_call_later.waits] == [3600]


async def test_switching_by_hand_works_on_a_full_disk() -> None:
    timers, _ = await timers_with_one()
    await timers.async_set_end("uid", 3600)
    Disk.left = 0
    await timers.async_drop_end("uid")
    assert timers.until("uid") is None
    assert rt.async_call_later.waits == []
    [(key, again, _)] = Disk.later
    assert (key, again()) == (rt.STORE_KEY, {})


async def test_the_time_is_over_on_a_full_disk() -> None:
    timers, close = await timers_with_one()
    await timers.async_set_end("uid", 3600)
    Disk.left = 0
    await rt.async_call_later.run()
    close.assert_awaited_once()
    assert timers.until("uid") is None
    assert rt.async_call_later.waits == []  # closed: not tried again


async def test_a_switch_does_not_open_for_a_time_nobody_stored() -> None:
    world, phone, *_ = await peers_world(disabled="'1'")
    await rt.async_timers(world.hass).async_attach(
        phone.unique_id, "x", phone._async_time_is_over
    )
    done = len(world.router.commands)
    Disk.left = 0
    with pytest.raises(HomeAssistantError) as err:
        await phone.async_open_for(3600)
    assert err.value.translation_key == "not_stored"
    assert phone.is_on is False
    assert len(world.router.commands) == done
    assert phone.extra_state_attributes["open_until"] is None


async def test_a_switch_is_switched_whatever_the_disk_says_then() -> None:
    world, phone, *_ = await peers_world(disabled="'1'")
    await rt.async_timers(world.hass).async_attach(
        phone.unique_id, "x", phone._async_time_is_over
    )
    await phone.async_open_for(3600)
    Disk.left = 0
    await phone.async_turn_off()  # by hand: the end is dropped, on disk later
    assert phone.is_on is False
    assert phone.extra_state_attributes["open_until"] is None


# --- VPN devices --------------------------------------------------------------------------------


async def test_no_vpn_device_is_made_that_nobody_stored() -> None:
    env = tv.world()
    Disk.left = 0
    status, body, _ = await tv.ask(env, tv.new())
    assert (status, body["code"]) == (507, "not_stored")
    assert "config" not in body
    assert tv.writes(env) == []
    assert await vd.device_list(env.hass).async_items("gw") == {}


async def test_a_refused_vpn_device_is_still_the_routers_refusal() -> None:
    env = tv.world()
    env.router.shell_rc = 1
    Disk.left = 1  # the entry is stored, taking it out again is not
    status, body, _ = await tv.ask(env, tv.new())
    assert (status, body["code"]) == (502, "not_confirmed")
    assert await vd.device_list(env.hass).async_items("gw") == {}
    [(key, again, _)] = Disk.later
    assert (key, again()) == (vd.STORE_KEY, {})


async def test_a_vpn_device_is_taken_off_whatever_the_disk_says_then() -> None:
    env = tv.world()
    _, made, _ = await tv.ask(env, tv.new())
    Disk.left = 0
    status, _, _ = await tv.ask(
        env, {"router": "gw", "id": made["id"]}, view=vd.OpenWrtVpnDeviceRemoveView
    )
    assert status == 200
    assert len(tv.writes(env)) == 2
    assert await vd.device_list(env.hass).async_items("gw") == {}
    assert [key for key, *_ in Disk.later] == [vd.STORE_KEY]


# --- what the installed Home Assistant does ---------------------------------------------------------


def _broken(*_args: Any, **_kwargs: Any) -> None:
    raise WriteError("disk full")


async def test_what_the_installed_home_assistant_does_with_a_failed_write(
    tmp_path: Any,
) -> None:
    """Only Home Assistant's own behaviour: from 2027.1 it raises, before it logs.

    Nothing of the integration depends on which one it is; the test after
    this one holds on both.
    """
    home = HomeAssistant(str(tmp_path))
    try:
        with (
            patch("homeassistant.helpers.storage.write_utf8_file_atomic", _broken),
            patch("homeassistant.helpers.storage.write_utf8_file", _broken),
        ):
            store: Any = Store(home, 1, "openwrt_router.probe")
            try:
                await store.async_save({})
            except WriteError:
                pass  # 2027.1 and later
            assert not (tmp_path / ".storage" / "openwrt_router.probe").exists()
    finally:
        await home.async_stop(force=True)


async def test_the_real_store_never_gives_an_end_that_is_not_on_disk(
    tmp_path: Any,
) -> None:
    """The aim of the integration, the same on every Home Assistant version.

    More cases with the real store: tests/test_timed_access_proven_q8.py.
    """
    home = HomeAssistant(str(tmp_path))
    try:
        with (
            patch("homeassistant.helpers.storage.write_utf8_file_atomic", _broken),
            patch("homeassistant.helpers.storage.write_utf8_file", _broken),
            patch.object(rt, "Store", Store),
        ):
            timers = rt.RemoteTimers(home)
            with pytest.raises(store_guard.NotStoredError):
                await timers.async_set_end("uid", 3600)
            assert timers.until("uid") is None
            await timers.async_drop_end("uid")  # never raises
            assert timers.until("uid") is None
    finally:
        await home.async_stop(force=True)
