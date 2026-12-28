"""DHCP of all routers: reading, the careful change, the way back, the routes."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import sys
from collections.abc import AsyncIterator, Callable
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_test_provider import (
    short_tmp_path,  # noqa: F401 - short tmp_path (Windows path limit)
    start_env,
    stop_env,
)
from core_testkit import ADMIN_ID, USER_ID, FakeDisks
from dhcp_kit import SimHome, SimRouter, host, pool
from homeassistant.components.http import KEY_AUTHENTICATED, KEY_HASS, KEY_HASS_USER
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError

from custom_components.openwrt_router import change_log as cl
from custom_components.openwrt_router import dhcp_engine as de
from custom_components.openwrt_router import dhcp_shell as ds
from custom_components.openwrt_router import dhcp_views as dv
from custom_components.openwrt_router.api import (
    OpenWrtAPI,
    OpenWrtAuthError,
    OpenWrtConnectionError,
    async_dhcp_command,
)
from custom_components.openwrt_router.topology_panel import _PANEL_VIEW_DISABLED_KEY

PHONE, TV = "00:11:22:00:01:01", "00:11:22:00:01:02"
LAN = {"router": "e1", "interface": "lan"}
RESERVE = {"kind": "reserve", "mac": PHONE}
RANGE = {"kind": "pool", **LAN, "first": "192.0.2.50", "last": "192.0.2.90"}


class Store:
    """Storage in memory."""

    def __init__(self) -> None:
        self.data: Any = None

    async def async_load(self) -> Any:
        return self.data

    async def async_save(self, data: Any) -> None:
        self.data = json.loads(json.dumps(data))


class World:
    """e1 is the gateway and serves, e2 is an access point in the same network."""

    def __init__(self, env: Any) -> None:
        self.env, self.hass = env, env.hass
        self.home = SimHome()
        self.gw = SimRouter(
            self.home,
            "e1",
            {"lan": ("br-lan", "192.0.2.1/24")},
            {"lan": pool("lan")},
            gateway=True,
        )
        self.ap = SimRouter(
            self.home,
            "e2",
            {"lan": ("br-lan", "192.0.2.2/24")},
            {"lan": pool("lan", ignore="1")},
        )
        self.gw.leases = [(PHONE, "192.0.2.110", "phone"), (TV, "192.0.2.111", "tv")]
        self.store = Store()
        self.audits: list[Any] = []
        self.hass.async_create_background_task = lambda coro, _name: (
            self.hass.async_create_task(coro)
        )
        for entry, coord in zip(env.entries, env.coords.values(), strict=True):
            entry.state, entry.source = ConfigEntryState.LOADED, "user"
            entry.disabled_by = None
            coord.data.clients = []
            coord.last_update_success = True
            api = SimpleNamespace(name=entry.entry_id)
            entry.runtime_data = SimpleNamespace(coordinator=coord, api=api)
        self.engine = self.new_engine()

    def new_engine(self) -> de.Dhcp:
        fast = de.Timing(window=60, poll=0, up=60, retry=0.002, settle=0)
        engine = de.Dhcp(self.hass, store=self.store, timing=fast)
        engine._gateways = lambda: {"e1"}  # type: ignore[method-assign]
        engine.enabled = True
        return engine

    def hurry(self, **limits: float) -> None:
        self.engine.timing = replace(self.engine.timing, **limits)

    async def command(self, api: Any, command: str, data: bytes | None = None) -> str:
        await asyncio.sleep(0)
        window = self.engine.timing.window
        return self.home.routers[api.name].answer(command, data, window)

    async def idle(self) -> None:
        for task in list(self.hass.tasks):
            await task

    async def change(self, change: dict[str, Any], **more: Any) -> de.Run:
        look = await self.engine.async_preview(change)
        await self.engine.async_start(change, look["hash"], user_id=ADMIN_ID, **more)
        await self.idle()
        assert self.engine.run is not None
        return self.engine.run

    def kinds(self, name: str = "e1") -> list[str]:
        return [kind for who, kind in self.home.log if who == name and kind != "read"]


@pytest.fixture
async def world(tmp_path: Path) -> AsyncIterator[World]:
    with FakeDisks().patch() as disks:
        env = await start_env(disks, tmp_path, routers=2)
        world = World(env)
        with (
            patch.object(de, "DHCP_CHANGES_RELEASED", True),
            patch.object(de, "async_dhcp_command", world.command),
            patch.object(
                de,
                "async_read_dhcp_over_ubus",
                AsyncMock(side_effect=OpenWrtConnectionError("no")),
            ) as world.ubus,
        ):
            yield world
        await stop_env(env)


async def refused(call: Any) -> str:
    with pytest.raises(de.DhcpError) as err:
        await call
    return err.value.reason


# --- what the panel shows ---------------------------------------------------------------


async def test_the_view(world: World) -> None:
    view = await world.engine.async_view()
    json.dumps(view)
    (network,) = view["networks"]
    assert (network["router"], network["served"]) == ("e1", True)
    assert [r["serves"] for r in network["routers"]] == [True, False]
    phone = next(d for d in network["devices"] if d["mac"] == PHONE)
    assert (phone["kind"], phone["ip"], phone["name"]) == (
        "lease",
        "192.0.2.110",
        "phone",
    )
    assert view["enabled"] and view["released"] and view["run"] is None


async def test_a_second_look_asks_nobody(world: World) -> None:
    await world.engine.async_view()
    asked = len(world.home.log)
    await world.engine.async_view()
    await world.engine.async_view(refresh=True)  # two impatient clicks
    assert len(world.home.log) == asked


async def test_a_router_without_ssh(world: World) -> None:
    world.gw.ssh = False
    config = {"lan": pool("lan", start=10, limit=5)}
    dump = {
        "interface": [
            {
                "interface": "lan",
                "proto": "static",
                "l3_device": "br-lan",
                "ipv4-address": [{"address": "192.0.2.1", "mask": 24}],
            }
        ]
    }
    world.ubus.side_effect = None
    world.ubus.return_value = (config, dump)
    view = await world.engine.async_view()
    assert {r["router"]: r["state"] for r in view["routers"]}["e1"] == "limited"
    net = view["networks"][0]["routers"][0]
    assert (net["last"], net["changeable"]) == ("192.0.2.14", False)
    change = {"kind": "pool", **LAN, "lease_time": "1h"}
    assert await refused(world.engine.async_preview(change)) == "needs_ssh"


async def test_a_router_that_does_not_answer(world: World) -> None:
    world.gw.down = True
    world.env.entries[1].state = ConfigEntryState.SETUP_RETRY
    view = await world.engine.async_view()
    assert {r["state"] for r in view["routers"]} == {"unreadable", "unreachable"}
    assert view["networks"] == []


async def test_for_other_modules(world: World) -> None:
    world.gw.saved["h"] = world.gw.live["h"] = host(TV, "192.0.2.60")
    world.gw.seen = [("192.0.2.33", "br-lan", "00:11:22:00:01:03")]
    assert await de.async_fixed_address(world.hass, PHONE) == {
        "state": "unknown",
        "ip": None,
    }
    world.hass.data[de.DATA_KEY] = world.engine
    for mac, expected in (
        (PHONE.lower(), ("changes", "192.0.2.110")),
        (TV, ("fixed", "192.0.2.60")),
        ("00:11:22:00:01:03", ("self", "192.0.2.33")),
        ("00:11:22:00:01:04", ("unknown", None)),
    ):
        found = await de.async_fixed_address(world.hass, mac)
        assert (found["state"], found["ip"]) == expected


# --- two switches before any change ----------------------------------------------------------


def test_the_latch_is_closed_and_the_switch_off() -> None:
    assert de.DHCP_CHANGES_RELEASED is False
    assert de.Dhcp(MagicMock(), store=Store()).enabled is False


async def test_a_closed_latch_stops_everything(world: World) -> None:
    look = await world.engine.async_preview(RESERVE)
    with patch.object(de, "DHCP_CHANGES_RELEASED", False):
        engine = world.engine
        assert (
            await refused(engine.async_start(RESERVE, look["hash"])) == "not_released"
        )
        assert await refused(engine.async_set_enabled(True)) == "not_released"
        assert (await engine.async_view())["enabled"] is False
        with pytest.raises(de._StopRun):
            await engine._async_ask("e1", ds.status_command())
    assert world.kinds() == []


async def test_a_router_on_trial_takes_fixed_addresses_only(world: World) -> None:
    """The latch stays closed for the range, the server and every other router."""
    trial = frozenset({hashlib.sha256(b"e1").hexdigest()})
    engine = world.engine
    fixed = await engine.async_preview(RESERVE)
    wide = await engine.async_preview(RANGE)
    with (
        patch.object(de, "DHCP_CHANGES_RELEASED", False),
        patch.object(de, "DHCP_TRIAL", trial),
    ):
        assert de.router_released("e1") and not de.router_released("e2")
        assert (await engine.async_view())["released"] is True
        assert await refused(engine.async_start(RANGE, wide["hash"])) == "not_released"
        with pytest.raises(de._StopRun):
            await engine._async_ask("e2", ds.status_command())
        assert engine.run is None and world.kinds() == []
        await engine.async_start(RESERVE, fixed["hash"])
        await world.idle()
        assert engine.run is not None and engine.run.state == de.DONE
        await engine.async_undo()
        await world.idle()
        assert engine.run.state == de.DONE and engine.run.undone


def test_the_trial_names_routers_only_as_hashes() -> None:
    assert len(de.DHCP_TRIAL) == 1
    assert all(re.fullmatch(r"[0-9a-f]{64}", h) for h in de.DHCP_TRIAL)


async def test_the_switch(world: World) -> None:
    await world.engine.async_set_enabled(False)
    look = await world.engine.async_preview(RESERVE)  # looking is free
    start = world.engine.async_start(RESERVE, look["hash"])
    assert await refused(start) == "switched_off"
    await world.engine.async_set_enabled(True)
    again = world.new_engine()
    again.enabled = False
    await again.async_load()
    assert again.enabled is True


# --- a change --------------------------------------------------------------------------------


async def test_always_the_same_address(world: World) -> None:
    look = await world.engine.async_preview(RESERVE)
    assert look["lines"] == [["address", None, "192.0.2.110"], ["name", None, "phone"]]
    run = await world.change(RESERVE)
    assert (run.state, run.reason, run.title) == ("done", None, "Router e1")
    assert world.gw.saved["ha_001122000101"]["ip"] == "192.0.2.110"
    assert world.kinds() == ["apply", "status", "confirm"]
    assert world.kinds("e2") == []  # no need to ask for an address
    device = (await world.engine.async_view())["networks"][0]["devices"]
    assert next(d for d in device if d["mac"] == PHONE)["kind"] == "fixed"


async def test_a_new_range_is_tried_by_another_router(world: World) -> None:
    run = await world.change(RANGE)
    assert (run.state, run.asked_through) == ("done", "Router e2")
    assert world.kinds("e2") == ["search", "search"]
    assert world.gw.saved["lan"]["start"] == "50"


async def test_and_goes_back_when_that_gets_no_address(world: World) -> None:
    before = world.gw.file_hash()

    def stranger() -> None:
        if world.gw.state == ds.STATE_APPLIED:
            world.home.foreign["192.0.2.0/24"] = "192.0.2.77"

    world.ap.on["search"] = stranger
    run = await world.change(RANGE)
    assert (run.state, run.reason) == ("reverted", "no_address")
    assert world.gw.live == world.gw.saved and world.gw.file_hash() == before


async def test_a_range_the_router_leaves_out(world: World) -> None:
    world.gw.on["apply"] = lambda: setattr(world.gw, "drop_range", True)
    world.gw.on["cancel"] = lambda: setattr(world.gw, "drop_range", False)
    run = await world.change(RANGE)
    assert (run.state, run.reason) == ("reverted", "not_serving")


async def test_the_service_does_not_come_up(world: World) -> None:
    world.gw.saved["x"] = world.gw.live["x"] = {
        ".type": "host",
        "mac": "00:11:22:00:01:09",
        "ip": "192.0.2.110",
        "enable": "0",  # our rules leave it out, this router does not
    }
    run = await world.change(RESERVE)
    assert (run.state, run.reason) == ("reverted", "service_failed")
    assert "ha_001122000101" not in world.gw.saved


async def test_a_change_meanwhile_stops_it(world: World) -> None:
    look = await world.engine.async_preview(RESERVE)
    world.gw.saved["lan"]["leasetime"] = world.gw.live["lan"]["leasetime"] = "1h"
    await world.engine.async_start(RESERVE, look["hash"])
    await world.idle()
    run = world.engine.run
    assert run is not None and (run.state, run.reason) == ("failed", "config_changed")
    assert world.kinds() == []


@pytest.mark.parametrize("error", ["unsaved_changes", "config_changed", "not_accepted"])
async def test_the_router_refuses(world: World, error: str) -> None:
    world.gw.refuse["apply"] = error
    run = await world.change(RESERVE)
    assert (run.state, run.reason) == ("failed", error)


async def test_a_lost_answer_is_looked_up(world: World) -> None:
    def lost() -> None:
        world.gw.down = True
        world.gw.on.clear()

    world.gw.on["apply"] = lost
    run_task = asyncio.ensure_future(world.change(RESERVE))
    while not world.gw.down:
        await asyncio.sleep(0)
    world.gw.down = False
    run = await run_task  # it never arrived: nothing was changed
    assert (run.state, run.reason) == ("failed", "no_answer")


async def test_the_router_is_gone_and_went_back(world: World) -> None:
    world.hurry(up=0.02)

    def gone() -> None:
        assert world.engine.run is not None
        world.gw.down = world.engine.run.phase == de.APPLYING
        if not world.gw.down:
            world.gw.go_back()

    # `down` is looked at before `on`, so it is opened again from outside
    original = world.gw.answer

    def answer(command: str, data: bytes | None, window: int) -> str:
        world.gw.down = False
        return original(command, data, window)

    world.gw.on["status"] = gone
    world.gw.answer = answer  # type: ignore[method-assign]
    run = await world.change(RESERVE)
    assert (run.state, run.reason) == ("reverted", "not_confirmed")


async def test_nobody_says_how_it_ended(world: World) -> None:
    world.hurry(window=0.05, up=0.02)
    world.gw.on["status"] = lambda: setattr(world.gw, "down", True)
    with patch.object(ds, "WINDOW_S", 0):
        run = await world.change(RESERVE)
    assert run.state == "unclear"


async def test_turning_a_second_server_off_and_on(world: World) -> None:
    world.ap.saved["lan"].pop("ignore")
    world.ap.live["lan"].pop("ignore")
    view = await world.engine.async_view()
    (finding,) = view["networks"][0]["findings"]
    run = await world.change(finding["fix"])
    assert (run.state, run.entry_id) == ("done", "e2")
    # asked before the change: e1 hears the access point answer, afterwards nobody
    assert world.kinds("e1") == ["search", "search"]
    back = {**finding["fix"], "on": True}
    assert await refused(world.engine.async_preview(back)) == "other_server"


async def test_a_server_is_not_turned_on_next_to_a_stranger(world: World) -> None:
    for router in (world.gw, world.ap):
        router.saved["lan"]["ignore"] = router.live["lan"]["ignore"] = "1"
    world.home.foreign["192.0.2.0/24"] = "192.0.2.77"
    run = await world.change({"kind": "server", **LAN, "on": True})
    assert (run.state, run.reason) == ("failed", "other_server")
    assert world.kinds() == ["search"]


async def test_the_last_server_needs_a_second_yes(world: World) -> None:
    off = {"kind": "server", **LAN, "on": False}
    look = await world.engine.async_preview(off)
    assert look["confirm"] is True
    assert await refused(world.engine.async_start(off, look["hash"])) == "needs_confirm"
    run = await world.change(off, confirmed=True)
    assert run.state == "done" and world.gw.saved["lan"]["ignore"] == "1"


# --- one at a time ----------------------------------------------------------------------------


async def test_only_one_change_at_a_time(world: World) -> None:
    look = await world.engine.async_preview(RESERVE)
    await world.engine.async_start(RESERVE, look["hash"])
    engine = world.engine
    for call in (
        engine.async_start(RESERVE, look["hash"]),
        engine.async_preview(RESERVE),
        engine.async_search(),
        engine.async_dismiss(),
        engine.async_undo(),
    ):
        assert await refused(call) == "busy"
    await world.idle()


async def test_not_during_a_router_update_or_a_repair(world: World) -> None:
    from custom_components.openwrt_router.firmware_engine import DATA_KEY

    world.hass.data[DATA_KEY] = SimpleNamespace(run=SimpleNamespace(state="running"))
    look = await world.engine.async_preview(RESERVE)
    start = world.engine.async_start(RESERVE, look["hash"])
    assert await refused(start) == "others_at_work"
    world.hass.data.pop(DATA_KEY)
    with patch.object(de, "async_manual_action", side_effect=HomeAssistantError("x")):
        run = await world.change(RESERVE)
    assert (run.state, run.reason) == ("failed", "repair_running")


# --- the way back --------------------------------------------------------------------------------


async def test_undo(world: World) -> None:
    before = world.gw.file_hash()
    await world.change(RANGE)
    assert (await world.engine.async_view())["run"]["can_undo"] is True
    await world.engine.async_undo(ADMIN_ID)
    await world.idle()
    run = world.engine.run
    assert run is not None and (run.state, run.kind, run.undone) == (
        "done",
        "undo",
        True,
    )
    assert world.gw.file_hash() == before
    assert await refused(world.engine.async_undo()) == "nothing_to_undo"


async def test_undo_leaves_a_later_change_alone(world: World) -> None:
    await world.change(RESERVE)
    for config in (world.gw.saved, world.gw.live):
        config["ha_001122000101"]["ip"] = "192.0.2.61"
    await world.engine.async_undo()
    await world.idle()
    run = world.engine.run
    assert run is not None and (run.state, run.reason) == ("failed", "changed_since")


@pytest.mark.parametrize(
    ("phase", "state"), [("applying", "interrupted"), ("saving", "unclear")]
)
async def test_a_restart_in_the_middle(world: World, phase: str, state: str) -> None:
    await world.change(RESERVE)
    world.store.data["run"].update(state="running", phase=phase)
    again = world.new_engine()
    await again.async_load()
    assert again.run is not None and again.run.state == state
    await again.async_dismiss()
    assert world.store.data["run"] is None


@pytest.fixture
def changes(world: World) -> cl.ChangeLog:
    """The real list of changes, with the DHCP module signed on."""
    store = SimpleNamespace(async_delay_save=lambda *_a: None)
    log = cl.ChangeLog(world.hass, store=store)
    world.hass.data[cl.DATA_KEY] = log
    de._register_undo(world.hass, world.engine)
    return log


async def test_a_change_is_listed_by_name_and_taken_back(
    world: World, changes: cl.ChangeLog
) -> None:
    await world.change(RESERVE)
    (item,) = changes.items
    assert (item.kind, item.name, item.before) == ("dhcp.fixed", "phone", None)
    assert item.after["ip"] == "192.0.2.110" and not item.final and item.ok
    await changes.async_undo(item.id, context=Context(user_id=ADMIN_ID), confirmed=True)
    assert not any(s[".type"] == "host" for s in world.gw.saved.values())
    assert [i.undo_of is not None for i in changes.items] == [False, True]
    with pytest.raises(cl.ChangeError):  # it is gone already
        await changes.async_undo(
            item.id, context=Context(user_id=ADMIN_ID), confirmed=True
        )


async def test_the_range_is_listed_and_taken_back(
    world: World, changes: cl.ChangeLog
) -> None:
    before = dict(world.gw.saved["lan"])
    await world.change(RANGE)
    (item,) = changes.items
    assert (item.kind, item.name) == ("dhcp.range", "lan")
    assert world.gw.saved["lan"] != before
    await changes.async_undo(item.id, context=Context(user_id=ADMIN_ID), confirmed=True)
    assert world.gw.saved["lan"] == before


async def test_the_list_cannot_go_around_the_switch(
    world: World, changes: cl.ChangeLog
) -> None:
    await world.change(RESERVE)
    saved = dict(world.gw.saved)
    world.engine.enabled = False
    with pytest.raises(HomeAssistantError):
        await changes.async_undo(
            changes.items[0].id, context=Context(user_id=ADMIN_ID), confirmed=True
        )
    assert world.gw.saved == saved


async def test_a_change_that_did_not_hold_is_not_offered(
    world: World, changes: cl.ChangeLog
) -> None:
    with patch.object(world.engine, "_async_locked", AsyncMock(return_value=de.FAILED)):
        await world.change(RESERVE)
    assert changes.items == []


# --- who else hands out addresses --------------------------------------------------------------------


async def test_the_search_finds_a_stranger(world: World) -> None:
    await world.engine.async_search()
    view = await world.engine.async_view()
    assert view["searched_at"] and view["networks"][0]["findings"] == []
    world.home.foreign["192.0.2.0/24"] = "192.0.2.77"
    await world.engine.async_search()
    (finding,) = (await world.engine.async_view())["networks"][0]["findings"]
    assert (finding["kind"], finding["data"]) == (
        "foreign_server",
        {"ip": "192.0.2.77"},
    )
    world.gw.refuse["search"] = "no_tools"
    assert await refused(world.engine.async_search()) == "no_answer"


# --- the ssh call -------------------------------------------------------------------------------------


async def test_the_values_travel_on_the_input(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    api = OpenWrtAPI("192.0.2.1", 80, "root", "x", MagicMock())
    with patch.object(
        api, "_asyncssh_run", AsyncMock(return_value=(0, b"hi", b""))
    ) as ssh:
        assert await async_dhcp_command(api, "cmd", b"data") == "hi"
        assert ssh.await_args.kwargs["data"] == b"data"
        ssh.return_value = (255, b"", b"Permission denied")
        with pytest.raises(OpenWrtAuthError):
            await async_dhcp_command(api, "cmd")
        ssh.return_value = (-1, b"", b"")
        with pytest.raises(OpenWrtConnectionError):
            await async_dhcp_command(api, "cmd")


# --- routes ------------------------------------------------------------------------------------------------


@pytest.fixture
async def client_of(world: World) -> AsyncIterator[Callable[[str | None], Any]]:
    world.hass.data[de.DATA_KEY] = world.engine
    world.hass.is_stopping = False
    clients: list[TestClient] = []

    async def make(user_id: str | None) -> TestClient:
        @web.middleware
        async def login(request: web.Request, handler: Any) -> web.StreamResponse:
            request[KEY_AUTHENTICATED] = user_id is not None
            if user_id is not None:
                request[KEY_HASS_USER] = SimpleNamespace(
                    id=user_id, is_admin=user_id == ADMIN_ID
                )
            return await handler(request)

        app = web.Application(middlewares=[login])
        app[KEY_HASS] = world.hass
        http = SimpleNamespace(
            register_view=lambda view: view.register(world.hass, app, app.router)
        )
        with patch.object(world.hass, "http", http, create=True):
            dv.async_register_dhcp_views(world.hass)
        found = TestClient(TestServer(app))
        await found.start_server()
        clients.append(found)
        return found

    yield make
    for found in clients:
        await found.close()


async def test_the_routes(world: World, client_of: Any) -> None:
    admin = await client_of(ADMIN_ID)

    async def post(path: str, body: Any, status: int = 200) -> Any:
        answer = await admin.post(f"{dv.URL}/{path}", json=body)
        assert answer.status == status, await answer.text()
        assert answer.headers["Cache-Control"] == "no-store"
        return await answer.json()

    look = await post("preview", {"change": RESERVE})
    state = await post("change", {"change": RESERVE, "hash": look["hash"]})
    assert state["run"]["kind"] == "reserve"
    await world.idle()
    state = await (await admin.get(f"{dv.URL}?refresh=1")).json()
    assert state["run"]["state"] == "done"
    assert (await post("undo", {}))["run"]["kind"] == "undo"
    await world.idle()
    assert (await post("dismiss", {}))["run"] is None
    assert (await post("search", {}))["searched_at"]
    assert (await post("settings", {"enabled": False}))["enabled"] is False
    body = {"change": RESERVE, "hash": look["hash"]}
    assert (await post("change", body, 409))["code"] == "switched_off"


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("preview", {}),
        ("preview", {"change": "reserve"}),
        ("preview", {"change": {"kind": "reboot"}}),
        ("preview", {"change": {**RESERVE, "extra": "x"}}),
        ("preview", {"change": {**RESERVE, "ip": {"a": 1}}}),
        ("preview", {"change": {**RESERVE, "ip": "1" * 300}}),
        ("change", {"change": RESERVE}),
        ("change", {"change": RESERVE, "hash": "x"}),
        ("change", {"change": RESERVE, "hash": "0" * 32, "confirmed": "yes"}),
        ("settings", {"enabled": 1}),
    ],
)
async def test_what_the_routes_refuse(client_of: Any, path: str, body: Any) -> None:
    admin = await client_of(ADMIN_ID)
    assert (await admin.post(f"{dv.URL}/{path}", json=body)).status == 400


async def test_only_administrators(world: World, client_of: Any) -> None:
    for user, status in ((USER_ID, 403), (None, 401)):
        client = await client_of(user)
        assert (await client.get(dv.URL)).status == status
        for path in ("preview", "change", "undo", "search", "settings", "dismiss"):
            assert (await client.post(f"{dv.URL}/{path}", json={})).status == status
    admin = await client_of(ADMIN_ID)
    world.hass.data[_PANEL_VIEW_DISABLED_KEY] = True
    assert (await admin.get(dv.URL)).status == 410
