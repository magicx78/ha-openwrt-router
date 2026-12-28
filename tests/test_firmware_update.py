"""Firmware updates: rules, router commands, the run and the routes.

The routers are simulated at the SSH connection: :class:`SimRouter` answers the
commands of ``firmware_shell`` the way OpenWrt does (checked on a real system
by ``scripts/openwrt_vm_firmware_test.py``). Guard, approvals, audit and the
SSH host-key pin are the real enterprise core.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from collections.abc import AsyncIterator, Callable
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import asyncssh
import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_test_provider import (
    approve_as,
    short_tmp_path,  # noqa: F401 - short tmp_path (Windows path limit)
    start_env,
    stop_env,
)
from core_testkit import ADMIN_ID, OTHER_ADMIN_ID, USER_ID, FakeDisks, user_actor
from homeassistant.exceptions import HomeAssistantError
from homeassistant.components.http import (
    KEY_AUTHENTICATED,
    KEY_HASS,
    KEY_HASS_USER,
)
from homeassistant.config_entries import ConfigEntryState
from test_ssh_hostkey_pinning import KEY_A, KEY_B, FakeProcess, FakeRouter

from custom_components.openwrt_router import firmware_engine as fe
from custom_components.openwrt_router import firmware_model as fm
from custom_components.openwrt_router import firmware_shell as fs
from custom_components.openwrt_router import firmware_views as fv
from custom_components.openwrt_router.api import OpenWrtAPI
from custom_components.openwrt_router.core_models import VersionStatus
from custom_components.openwrt_router.release_check import RouterFacts, Verdict
from custom_components.openwrt_router.topology_diagnostic import router_node_id
from custom_components.openwrt_router.topology_panel import _PANEL_VIEW_DISABLED_KEY

OLD, NEW = "25.12.1", "25.12.7"
ADMIN = user_actor(ADMIN_ID)


# --- rules ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("version", "status", "latest", "online", "blocked"),
    [
        (OLD, "outdated", NEW, True, None),
        (OLD, "outdated", NEW, False, "offline"),
        (NEW, "current", NEW, True, "current"),
        ("24.10.2", "outdated", NEW, True, "new_series"),
        ("24.10.2", "outdated", "24.10.5", True, "too_old"),
        ("SNAPSHOT", "unknown", None, True, "snapshot"),
    ],
)
def test_who_may_be_updated(
    version: str, status: str, latest: str | None, online: bool, blocked: str | None
) -> None:
    facts = RouterFacts.from_router_info({"release": {"version": version}})
    verdict = Verdict(status=status, latest=latest, reason="snapshot")
    assert fm.judge(facts, verdict, online) == blocked


def _candidate(name: str) -> fm.Candidate:
    return fm.Candidate(name, name, OLD, NEW, None)


def _snapshot(links: list[tuple[str, str]], gateway: str = "gw") -> dict[str, Any]:
    names = {name for link in links for name in link}
    return {
        "nodes": [
            {
                "id": name,
                "type": "switch" if name.startswith("sw") else "router",
                "role": "gateway" if name == gateway else "ap",
            }
            for name in names
        ],
        "edges": [{"from": a, "to": b} for a, b in links],
    }


def test_the_farthest_goes_first_and_the_gateway_last() -> None:
    # gw - sw - a - mesh - repeater (one link the other way round), and b
    links = [("gw", "sw"), ("sw", "a"), ("mesh", "a"), ("mesh", "rep"), ("gw", "b")]
    names = ["gw", "a", "b", "mesh", "rep", "lost"]
    placed = fm.place(
        [_candidate(n) for n in names], {n: n for n in names}, _snapshot(links)
    )
    assert [c.entry_id for c in placed] == ["lost", "rep", "mesh", "a", "b", "gw"]
    assert [c.gateway for c in placed] == [False] * 5 + [True]
    assert placed[0].hops is None


@pytest.mark.parametrize("snapshot", [None, {}, {"nodes": None, "edges": None}])
def test_without_a_network_map_the_place_is_unknown(snapshot: Any) -> None:
    (one,) = fm.place([_candidate("a")], {"a": "a"}, snapshot)
    assert one.hops is None and one.gateway is False


# --- the commands on the router ---------------------------------------------------


@pytest.mark.parametrize("bad", ["25.12", "25.12.7; reboot", "$(x)", "", None, "a"])
def test_only_release_numbers_reach_the_shell(bad: Any) -> None:
    for command in (fs.check_command, fs.download_command, fs.install_command):
        with pytest.raises(ValueError):
            command(bad)


def test_nothing_is_forced_and_settings_are_kept() -> None:
    every = [
        fs.state_command(),
        fs.check_command(NEW),
        fs.download_command(NEW),
        fs.download_status_command(),
        fs.install_command(OLD),
        fs.cleanup_command(),
        fs.prepare_command(),
    ]
    for command in every:
        assert not re.search(r"--force|sysupgrade[^;|]* -[nF]\b", command)
    writing = [c for c in every if 'sysupgrade "$I"' in c]
    assert writing == [fs.install_command(OLD)]


@pytest.mark.skipif(not shutil.which("sh"), reason="needs a Unix shell")
def test_the_commands_are_valid_shell() -> None:
    for command in (
        fs.state_command(),
        fs.check_command(NEW),
        fs.download_command(NEW),
        fs.download_status_command(),
        fs.install_command("25.12.0-rc2"),
        fs.cleanup_command(),
        fs.prepare_command(),
    ):
        done = subprocess.run(["sh", "-n", "-c", command], check=False)
        assert done.returncode == 0


def test_reading_an_answer() -> None:
    reply = fs.parse_output(
        "motd\nHA_FW version 25.12.1\nHA_FW version 1\nHA_FW lost /root/a b\n"
        'HA_FW packages {"packages":{"nano":"1","b\\u0000d":"1"}}\n'
        "HA_FW log one\nHA_FW log  two\nHA_FW ok\nHA_FWX no\n"
    )
    assert reply.values == {"version": "25.12.1", "ok": ""}
    assert reply.lost == ("/root/a b",)
    assert reply.packages == {"nano"}
    assert reply.log == "one\n two"
    for broken in ("", "{", "[]", '{"packages":{}}'):
        assert fs.parse_output(f"HA_FW packages {broken}").packages is None


# --- simulated routers --------------------------------------------------------------


class SimRouter(FakeRouter):
    """One router with owut and sysupgrade behind an SSH server."""

    def __init__(self, name: str, log: list[tuple[str, str]]) -> None:
        super().__init__(KEY_A)
        self.name = name
        self.log = log
        self.version = OLD
        self.boot = "boot-1"
        self.packages = {"base-files", "owut", "nano"}
        self.free = 90_000
        self.image = False
        self.check_error: str | None = None
        self.prepare_error: str | None = None
        self.build = ["running", "done"]
        self.install_error: str | None = None
        self.after: Callable[[], None] = lambda: None  # changes the update
        self.lose_answer = False
        self.failed: str | None = None
        self.down = 0  # connections refused while it restarts
        self.on: dict[str, Callable[[], None]] = {}

    async def connect(self, host: str, **kw: Any) -> Any:
        if self.down:
            self.down -= 1
            raise ConnectionRefusedError
        conn = await super().connect(host, **kw)

        async def create_process(command: str, **_: Any) -> FakeProcess:
            return FakeProcess(self.answer(command).encode(), b"", 0)

        conn.create_process = create_process
        return conn

    def answer(self, command: str) -> str:
        kinds = {
            fs.state_command(): "state",
            fs.check_command(NEW): "check",
            fs.download_command(NEW): "download",
            fs.download_status_command(): "status",
            fs.install_command(OLD): "install",
            fs.cleanup_command(): "cleanup",
            fs.prepare_command(): "prepare",
        }
        kind = kinds.get(command)
        if kind is None:
            return ""
        self.log.append((self.name, kind))
        self.on.get(kind, lambda: None)()
        lines = getattr(self, f"_{kind}")()
        if self.lose_answer and kind == "install":
            raise asyncssh.ConnectionLost("gone")
        return "".join(f"HA_FW {line}\n" for line in lines)

    def _facts(self) -> list[str]:
        return [f"version {self.version}", "target x/y", f"boot {self.boot}"]

    def _state(self) -> list[str]:
        failed = [f"sysupgrade {self.failed}"] if self.failed else []
        packages = json.dumps({"packages": dict.fromkeys(self.packages, "1")})
        return [*self._facts(), *failed, f"packages {packages}", "ok"]

    def _prepare(self) -> list[str]:
        if self.prepare_error:
            return ["log apk says no", f"error {self.prepare_error}"]
        self.packages.add("owut")
        return ["ok"]

    def _check(self) -> list[str]:
        if "owut" not in self.packages:
            return [*self._facts(), "error no_owut"]
        lines = [*self._facts(), f"free {self.free}", "memory 90000"]
        lines += ["lost /root/own.sh", "log all fine"]
        return [*lines, f"error {self.check_error}" if self.check_error else "ok"]

    def _download(self) -> list[str]:
        return ["ok"]

    def _status(self) -> list[str]:
        state = self.build.pop(0) if len(self.build) > 1 else self.build[0]
        self.image = state == "done"
        return [f"state {state}", "log from owut", "ok"]

    def _install(self) -> list[str]:
        if self.install_error:
            return [f"error {self.install_error}"]
        assert self.image
        self.version, self.boot, self.down = NEW, "boot-2", 2
        self.after()
        return ["ok"]

    def _cleanup(self) -> list[str]:
        self.image = False
        return ["ok"]


class Store:
    """Storage in memory."""

    def __init__(self) -> None:
        self.data: Any = None

    async def async_load(self) -> Any:
        return self.data

    async def async_save(self, data: Any) -> None:
        self.data = json.loads(json.dumps(data))


class World:
    """Three routers: e1 the gateway, e2 behind it, e3 behind e2 (mesh)."""

    def __init__(self, env: Any) -> None:
        self.env, self.hass = env, env.hass
        self.log: list[tuple[str, str]] = []
        self.routers = {
            e.entry_id: SimRouter(e.entry_id, self.log) for e in env.entries
        }
        self.snapshot: Any = {}
        self.targets: dict[str, tuple[str, str | None]] = {}
        self.store = Store()
        self.hass.async_create_background_task = self._background
        names = {}
        for entry, coord in zip(env.entries, env.coords.values(), strict=True):
            entry.state = ConfigEntryState.LOADED
            coord.router_info = {"mac": f"02:00:00:00:00:0{entry.entry_id[1]}"}
            coord.data.wan_connected = entry.entry_id == "e1"
            coord.request_board_refresh = MagicMock()
            coord.async_refresh = AsyncMock()
            coord.api = OpenWrtAPI(
                host=entry.data["host"],
                port=80,
                username="root",
                password="x",
                session=MagicMock(),
            )
            entry.runtime_data = SimpleNamespace(coordinator=coord, api=coord.api)
            names[entry.entry_id] = router_node_id(
                coord.router_info, entry.data["host"]
            )
        self.snapshot = _snapshot(
            [(names["e1"], names["e2"]), (names["e2"], names["e3"])], names["e1"]
        )
        self.updater = self.new_updater()
        self.monitor = SimpleNamespace(verdict=self._verdict)

    def new_updater(self) -> fe.FirmwareUpdater:
        # no waiting between two looks, but real limits: a short stall of the
        # test machine must not end a build (hurry() for tests that wait)
        fast = fe.Timing(60, 60, 0, 60, 0, 0, 60, 0, 60)
        return fe.FirmwareUpdater(self.hass, store=self.store, timing=fast)

    def hurry(self) -> None:
        """From now on every limit runs out after a moment."""
        self.updater.timing = replace(
            self.updater.timing, build_max=0.2, restart_max=0.2, answer_max=0.2
        )

    def _background(self, coro: Any, _name: str) -> Any:
        return self.hass.async_create_task(coro)

    def _verdict(self, _info: Any) -> Verdict:
        return Verdict(status="outdated", latest=NEW)

    async def connect(self, host: str, **kw: Any) -> Any:
        return await self.routers[f"e{host[-1]}"].connect(host, **kw)

    async def idle(self) -> None:
        for task in list(self.hass.tasks):
            await task

    async def pin(self) -> None:
        for rid in self.env.rids:
            approval = await self.env.api.async_request_ssh_pin_confirm(
                rid, actor=ADMIN
            )
            await approve_as(self.env, approval.approval_id, ADMIN_ID)
            await self.env.api.async_confirm_ssh_pin(approval.approval_id, actor=ADMIN)

    async def check(self, *names: str, backup: bool = True) -> fe.Check:
        self.updater.start_check(names or ("e1", "e2", "e3"), backup, ADMIN)
        await self.idle()
        assert self.updater.check is not None
        return self.updater.check

    async def update(self, *names: str, backup: bool = True) -> fe.Run:
        check = await self.check(*names, backup=backup)
        assert check.approval_id
        self.log.clear()
        await self.updater.async_start(check.approval_id, ADMIN)
        await self.idle()
        assert self.updater.run is not None
        return self.updater.run

    def steps(self) -> dict[str, tuple[str, str | None, str | None]]:
        run = self.updater.run
        return {i.entry_id: (str(i.step), i.failed_at, i.reason) for i in run.items}


@pytest.fixture
async def world(tmp_path: Path) -> AsyncIterator[World]:
    with FakeDisks().patch() as disks:
        env = await start_env(disks, tmp_path, routers=3)
        world = World(env)
        facts = RouterFacts.from_router_info({"release": {"version": OLD}})
        with (
            patch.object(fe, "FIRMWARE_RELEASED", True),
            patch.object(fe, "async_get_release_monitor", return_value=world.monitor),
            patch.object(fe, "build_mesh_snapshot", lambda _: world.snapshot),
            patch.object(fe.RouterFacts, "from_router_info", return_value=facts),
            patch(
                "custom_components.openwrt_router.api.asyncssh.connect",
                AsyncMock(side_effect=world.connect),
            ),
            patch(
                "homeassistant.components.persistent_notification.async_create"
            ) as world.note,
        ):
            yield world
        await stop_env(env)


@pytest.fixture
async def ready(world: World) -> World:
    """The routers' host keys are confirmed."""
    first = await world.check()
    assert {i.error for i in first.items} == {"host_key_pending"}
    assert first.approval_id is None
    assert all(r.auth_attempts == [] for r in world.routers.values())
    await world.pin()
    return world


# --- check --------------------------------------------------------------------------


async def test_the_check_changes_nothing(ready: World) -> None:
    check = await ready.check()
    assert {kind for _, kind in ready.log} == {"check"}
    assert [i.entry_id for i in check.items] == ["e3", "e2", "e1"]
    assert [i.lost for i in check.items] == [["/root/own.sh"]] * 3
    assert check.approval_id and check.state == "ready"
    assert ready.env.provider.ops("collect") == []


async def test_only_good_routers_are_in_the_approval(ready: World) -> None:
    ready.routers["e1"].free = 1000
    ready.routers["e2"].check_error = "check_failed"
    check = await ready.check()
    errors = {i.entry_id: i.error for i in check.items}
    assert errors == {"e1": "no_space", "e2": "check_failed", "e3": None}
    await ready.updater.async_start(check.approval_id, ADMIN)
    await ready.idle()
    assert ready.steps() == {"e3": ("done", None, None)}


async def test_owut_is_installed_only_when_asked(ready: World) -> None:
    ready.routers["e2"].packages.discard("owut")
    check = await ready.check("e2")
    assert check.items[0].error == "no_owut" and check.approval_id is None
    assert {kind for _, kind in ready.log} == {"check"}
    ready.updater.stop()
    ready.log.clear()
    ready.updater.start_check(["e2", "e3"], True, ADMIN, prepare=True)
    await ready.idle()
    assert ready.updater.check.approval_id
    assert [kind for name, kind in ready.log if name == "e2"] == [
        "check",
        "prepare",
        "check",
    ]
    assert [kind for name, kind in ready.log if name == "e3"] == ["check"]


@pytest.mark.parametrize("reason", ["owut_failed", "owut_changes", "no_flash"])
async def test_owut_that_cannot_be_installed(ready: World, reason: str) -> None:
    router = ready.routers["e2"]
    router.packages.discard("owut")
    router.prepare_error = reason
    ready.updater.start_check(["e2"], True, ADMIN, prepare=True)
    await ready.idle()
    (item,) = ready.updater.check.items
    assert (item.error, item.detail) == (reason, "apk says no")
    assert ready.updater.check.approval_id is None


async def test_owut_is_not_installed_during_a_repair(ready: World) -> None:
    ready.routers["e2"].packages.discard("owut")
    with patch.object(fe, "async_manual_action", side_effect=HomeAssistantError):
        ready.updater.start_check(["e2"], True, ADMIN, prepare=True)
        await ready.idle()
    assert ready.updater.check.items[0].error == "repair_running"
    assert "prepare" not in {kind for _, kind in ready.log}


async def test_who_cannot_go_is_refused_before_any_contact(world: World) -> None:
    with pytest.raises(fe.FirmwareError, match="unknown_router"):
        world.updater.start_check([], True, ADMIN)
    with pytest.raises(fe.FirmwareError, match="unknown_router"):
        world.updater.start_check(["e1", "x"], True, ADMIN)
    world.monitor.verdict = lambda _: Verdict(status="current", latest=NEW)
    with pytest.raises(fe.FirmwareError, match="not_updatable"):
        world.updater.start_check(["e1"], True, ADMIN)
    world.monitor.verdict = world._verdict
    world.snapshot = {}
    with pytest.raises(fe.FirmwareError, match="order_unknown"):
        world.updater.start_check(["e1", "e2"], True, ADMIN)
    assert all(r.connect_kwargs == [] for r in world.routers.values())


async def test_only_an_administrator_can_check(ready: World) -> None:
    ready.log.clear()
    ready.updater.start_check(["e1"], True, user_actor(USER_ID))
    await ready.idle()
    assert ready.updater.check.approval_id is None
    assert ready.updater.check.items[0].error
    assert ready.log == []


# --- the run ------------------------------------------------------------------------


async def test_all_routers_one_after_the_other(ready: World) -> None:
    run = await ready.update()
    assert run.state == "done"
    assert [i.entry_id for i in run.items] == ["e3", "e2", "e1"]
    assert [name for name, kind in ready.log if kind == "install"] == ["e3", "e2", "e1"]
    seen = [name for name, _ in ready.log]
    assert seen == sorted(seen, reverse=True)  # never two at the same time
    assert len(ready.env.provider.ops("collect")) == 3
    assert {r.version for r in ready.routers.values()} == {NEW}
    assert ready.note.call_args.args[1].startswith("3 of 3")


async def test_one_router_without_a_backup(ready: World) -> None:
    run = await ready.update("e2", backup=False)
    assert run.state == "done" and ready.steps() == {"e2": ("done", None, None)}
    assert ready.env.provider.ops("collect") == []
    assert ready.routers["e1"].version == OLD


async def test_an_approval_is_personal_and_works_once(ready: World) -> None:
    check = await ready.check("e2")
    approval = check.approval_id
    for other in (USER_ID, OTHER_ADMIN_ID):
        with pytest.raises(fe.FirmwareError, match="other_person"):
            await ready.updater.async_start(approval, user_actor(other))
    with pytest.raises(fe.FirmwareError, match="no_check"):
        await ready.updater.async_start("apr_other", ADMIN)
    assert ready.updater.run is None
    await ready.updater.async_start(approval, ADMIN)
    with pytest.raises(fe.FirmwareError, match="busy"):
        await ready.updater.async_start(approval, ADMIN)
    with pytest.raises(fe.FirmwareError, match="busy"):
        ready.updater.start_check(["e1"], True, ADMIN)
    await ready.idle()
    with pytest.raises(fe.FirmwareError, match="no_check"):
        await ready.updater.async_start(approval, ADMIN)


async def test_changed_terms_void_the_approval(ready: World) -> None:
    check = await ready.check("e2")
    check.backup = False
    with pytest.raises(fe.FirmwareError):
        await ready.updater.async_start(check.approval_id, ADMIN)
    assert ready.updater.run is None


async def test_an_old_check_is_forgotten(ready: World) -> None:
    check = await ready.check("e2")
    check.ready_at -= 16 * 60
    assert ready.updater.view()["check"] is None
    with pytest.raises(fe.FirmwareError, match="no_check"):
        await ready.updater.async_start(check.approval_id, ADMIN)


def _break(world: World, how: str) -> None:
    router = world.routers["e2"]
    router.on["state"] = lambda: None
    if how in ("build_timeout", "not_back", "not_polled"):
        # only now, with this router's turn: the others keep their time
        kind = "download" if how == "build_timeout" else "install"
        router.on[kind] = world.hurry

    def after(**changes: Any) -> Callable[[], None]:
        return lambda: [setattr(router, k, v) for k, v in changes.items()]

    match how:
        case "version_changed":
            router.on["state"] = after(version="25.12.5")
        case "backup_failed":
            world.env.provider.collect_status = VersionStatus.PARTIAL
        case "build_failed":
            router.build = ["running", "failed"]
        case "build_timeout":
            router.build = ["running"]
        case "bad_image":
            router.install_error = "bad_image"
        case "install_refused":
            router.after = after(version=OLD, boot="boot-1", failed="1")
        case "old_version":
            router.after = after(version=OLD)
        case "not_back":
            router.after = after(down=10**9)
        case "host_key":
            router.after = after(host_keys=[KEY_B])
        case "packages_missing":
            router.after = after(packages={"base-files"})
        case "not_polled":
            coord = world.env.entries[1].runtime_data.coordinator
            router.after = lambda: setattr(coord, "last_update_success", False)


@pytest.mark.parametrize(
    ("reason", "step", "written"),
    [
        ("version_changed", "checking", False),
        ("backup_failed", "backup", False),
        ("build_failed", "building", False),
        ("build_timeout", "building", False),
        ("bad_image", "installing", False),
        ("install_refused", "restarting", True),
        ("old_version", "restarting", True),
        ("not_back", "restarting", True),
        ("host_key", "restarting", True),
        ("packages_missing", "verifying", True),
        ("not_polled", "verifying", True),
    ],
)
async def test_the_first_failure_ends_the_run(
    ready: World, reason: str, step: str, written: bool
) -> None:
    await ready.check()
    if reason == "backup_failed":  # e3 has its backup already
        ready.updater.stop()
        check = await ready.check("e2", "e1")
    else:
        check = ready.updater.check
    _break(ready, reason)
    ready.log.clear()
    await ready.updater.async_start(check.approval_id, ADMIN)
    await ready.idle()
    steps = ready.steps()
    assert steps["e2"] == ("failed", step, reason)
    assert steps["e1"] == ("skipped", None, "failed")
    assert steps.get("e3", ("done",))[0] == "done"
    assert ready.updater.run.state == "failed"
    assert not [kind for name, kind in ready.log if name == "e1"]
    installs = ready.log.count(("e2", "install"))
    assert installs == (1 if written or reason == "bad_image" else 0)
    if step == "building":
        assert ready.log[-1] == ("e2", "cleanup")
    assert "Router e2" in ready.note.call_args.args[1]


async def test_the_gateway_must_have_its_internet_back(ready: World) -> None:
    data = ready.env.entries[0].runtime_data.coordinator.data
    ready.routers["e1"].on["install"] = ready.hurry
    ready.routers["e1"].after = lambda: setattr(data, "wan_connected", False)
    await ready.update("e1")
    assert ready.steps() == {"e1": ("failed", "verifying", "no_internet")}


async def test_a_lost_answer_to_the_install_is_no_failure(ready: World) -> None:
    ready.routers["e2"].lose_answer = True
    assert (await ready.update("e2")).state == "done"


async def test_a_short_drop_while_building_is_tolerated(ready: World) -> None:
    router = ready.routers["e2"]
    router.build = ["running", "running", "done"]
    router.on["download"] = lambda: setattr(router, "down", 3)
    assert (await ready.update("e2")).state == "done"


async def test_stop_before_the_image_is_written(ready: World) -> None:
    ready.routers["e2"].on["download"] = ready_stop = lambda: ready.updater.stop()
    assert ready_stop
    run = await ready.update()
    assert run.state == "stopped"
    assert {k: v[0] for k, v in ready.steps().items()} == {
        "e3": "done",
        "e2": "skipped",
        "e1": "skipped",
    }
    assert ready.routers["e2"].version == OLD


async def test_a_router_being_written_is_finished_first(ready: World) -> None:
    ready.routers["e3"].on["install"] = lambda: ready.updater.stop()
    await ready.update()
    assert {k: v[0] for k, v in ready.steps().items()} == {
        "e3": "done",
        "e2": "skipped",
        "e1": "skipped",
    }


async def test_a_running_repair_is_not_disturbed(ready: World) -> None:
    from homeassistant.exceptions import HomeAssistantError

    with patch.object(fe, "async_manual_action", side_effect=HomeAssistantError):
        await ready.update("e2")
    assert ready.steps()["e2"][2] == "repair_running"
    assert ready.log == []


async def test_a_restart_of_home_assistant_ends_the_run(ready: World) -> None:
    await ready.update()
    data = ready.store.data
    data["state"], data["finished_at"] = "running", None
    data["items"][1]["step"] = "restarting"
    data["items"][2]["step"] = "waiting"
    ready.log.clear()
    ready.updater = ready.new_updater()
    await ready.updater.async_load()
    assert ready.updater.run.state == "interrupted"
    assert ready.steps() == {
        "e3": ("done", None, None),
        "e2": ("failed", "restarting", "interrupted"),
        "e1": ("skipped", None, "interrupted"),
    }
    assert ready.log == [] and ready.store.data["state"] == "interrupted"


async def test_a_damaged_store_is_ignored(world: World) -> None:
    world.store.data = {"items": [{"x": 1}]}
    await world.updater.async_load()
    assert world.updater.view()["run"] is None


@pytest.mark.parametrize(
    ("tmpfs", "blocked"),
    [
        ({"total_mb": 27.3}, "no_memory"),
        ({"total_mb": 32.0}, None),
        ({"total_mb": 0}, None),  # not known: the check on the router decides
        ({}, None),
        (None, None),
    ],
)
async def test_too_little_memory_is_said_at_once(
    world: World, tmpfs: Any, blocked: str | None
) -> None:
    world.env.coords[world.env.rids[2]].data.tmpfs = tmpfs
    with (
        patch.object(fe, "FIRMWARE_RELEASED", False),
        patch.object(
            fe, "FIRMWARE_TRIAL", frozenset({hashlib.sha256(b"e2").hexdigest()})
        ),
    ):
        found = {c.entry_id: c.blocked for c in world.updater.candidates()}
    # an update that never comes is not "not released yet"
    assert found["e3"] == (blocked or "not_released")
    if blocked:
        with pytest.raises(fe.FirmwareError, match="not_updatable"):
            world.updater.start_check(["e3"], True, ADMIN)
    assert world.routers["e3"].connect_kwargs == []


async def test_a_router_on_the_cable_of_another_goes_first(world: World) -> None:
    """The links show e2 and e3 side by side; the port table of e2 knows better."""
    macs = [f"02:00:00:00:00:0{n}" for n in (1, 2, 3)]
    ids = {
        name: router_node_id({"mac": mac}, "")
        for name, mac in zip(("e1", "e2", "e3"), macs, strict=True)
    }
    world.snapshot = _snapshot(
        [(ids["e1"], ids["e2"]), (ids["e1"], ids["e3"])], ids["e1"]
    )
    for rid, mac in zip(world.env.rids, macs, strict=True):
        world.env.coords[rid].data.router_info = {"mac": mac}
    order = lambda: [c.entry_id for c in world.updater.candidates()]  # noqa: E731
    assert order() == ["e2", "e3", "e1"]
    data = world.env.coords[world.env.rids[1]].data
    data.port_fdb_map = {macs[0]: "lan1", macs[2]: "lan2"}
    assert order() == ["e3", "e2", "e1"]


async def test_a_small_router_may_be_tried_with_its_own_limit(ready: World) -> None:
    ready.updater.stop()
    ready.env.coords[ready.env.rids[2]].data.tmpfs = {"total_mb": 27.3}
    small = frozenset({hashlib.sha256(b"e3").hexdigest()})
    with patch.object(fe, "FIRMWARE_SMALL_MEMORY", small):
        ready.routers["e3"].free = 16 * 1024 - 1
        check = await ready.check("e3")
        assert check.items[0].error == "no_space"
        ready.updater.stop()
        ready.routers["e3"].free = 19_000
        assert (await ready.update("e3")).state == "done"
        ready.routers["e2"].free = 19_000  # nobody else profits from it
        assert (await ready.check("e2")).items[0].error == "no_space"


# --- locked -------------------------------------------------------------------------


def test_delivered_locked() -> None:
    assert fe.FIRMWARE_RELEASED is False
    assert len(fe.FIRMWARE_TRIAL) == 6  # one more only after its owner's yes
    assert len(fe.FIRMWARE_SMALL_MEMORY) == 1
    assert fe.FIRMWARE_SMALL_MEMORY < fe.FIRMWARE_TRIAL


async def test_locked_nothing_reaches_a_router(ready: World) -> None:
    check = await ready.check("e2")
    ready.log.clear()
    before = [len(r.connect_kwargs) for r in ready.routers.values()]
    with patch.object(fe, "FIRMWARE_RELEASED", False):
        with pytest.raises(fe.FirmwareError, match="not_released"):
            ready.updater.start_check(["e2"], True, ADMIN)
        with pytest.raises(fe.FirmwareError, match="not_released"):
            await ready.updater.async_start(check.approval_id, ADMIN)
        with pytest.raises(fe.FirmwareError, match="not_released"):
            await ready.updater._async_ask(ready.env.rids[0], "true")
        view = ready.updater.view()
    assert view["released"] is False
    assert [r["entry_id"] for r in view["routers"]] == ["e3", "e2", "e1"]
    assert [len(r.connect_kwargs) for r in ready.routers.values()] == before


async def test_a_first_run_opens_one_router_with_backup(ready: World) -> None:
    trial = frozenset({hashlib.sha256(b"e2").hexdigest()})
    before = [len(ready.routers[e].connect_kwargs) for e in ("e1", "e3")]
    with (
        patch.object(fe, "FIRMWARE_RELEASED", False),
        patch.object(fe, "FIRMWARE_TRIAL", trial),
    ):
        ready.updater.stop()
        view = ready.updater.view()
        assert view["released"] is True and view["trial"] is True
        assert {r["entry_id"]: r["blocked"] for r in view["routers"]} == {
            "e1": "not_released",
            "e2": None,
            "e3": "not_released",
        }
        for names in (["e1"], ["e1", "e2"], ["x"]):
            with pytest.raises(fe.FirmwareError, match="not_released"):
                ready.updater.start_check(names, True, ADMIN)
        with pytest.raises(fe.FirmwareError, match="trial_backup"):
            ready.updater.start_check(["e2"], False, ADMIN)
        for rid in (ready.env.rids[0], ready.env.rids[2]):
            with pytest.raises(fe.FirmwareError, match="not_released"):
                await ready.updater._async_ask(rid, "true")
        run = await ready.update("e2")
        assert run.state == "done" and run.backup is True
    assert ready.steps() == {"e2": ("done", None, None)}
    after = [len(ready.routers[e].connect_kwargs) for e in ("e1", "e3")]
    assert after == before


async def test_a_check_from_before_the_latch_does_not_start(ready: World) -> None:
    trial = frozenset({hashlib.sha256(b"e2").hexdigest()})
    for names, backup, reason in (
        (("e1", "e2"), True, "not_released"),
        (("e2",), False, "trial_backup"),
    ):
        ready.updater.stop()
        check = await ready.check(*names, backup=backup)
        with (
            patch.object(fe, "FIRMWARE_RELEASED", False),
            patch.object(fe, "FIRMWARE_TRIAL", trial),
            pytest.raises(fe.FirmwareError, match=reason),
        ):
            await ready.updater.async_start(check.approval_id, ADMIN)


# --- routes -------------------------------------------------------------------------


async def test_routes(ready: World) -> None:
    hass = ready.hass
    hass.is_stopping = False
    hass.data[fe.DATA_KEY] = ready.updater
    users = {
        ADMIN_ID: SimpleNamespace(id=ADMIN_ID, is_admin=True),
        USER_ID: SimpleNamespace(id=USER_ID, is_admin=False),
    }

    @web.middleware
    async def login(request: web.Request, handler: Any) -> Any:
        if name := request.headers.get("X-Test-User"):
            request[KEY_AUTHENTICATED] = True
            request[KEY_HASS_USER] = users[name]
        return await handler(request)

    app = web.Application(middlewares=[login])
    app[KEY_HASS] = hass
    hass.http.register_view = lambda view: view.register(hass, app, app.router)
    fv.async_register_firmware_views(hass)
    admin, user = {"X-Test-User": ADMIN_ID}, {"X-Test-User": USER_ID}
    good = {"routers": ["e2"], "backup": False}
    async with TestClient(TestServer(app)) as client:
        assert (await client.get(fv.URL)).status == 401
        assert (await client.get(fv.URL, headers=user)).status == 403
        for path, body in (("check", good), ("start", {}), ("stop", {})):
            url = f"{fv.URL}/{path}"
            assert (await client.post(url, headers=user, json=body)).status == 403
        for bad in (
            {},
            {"routers": ["e2"]},
            {"routers": [], "backup": True},
            {"routers": ["e2"], "backup": 1},
            {"routers": "e2", "backup": True},
            {"routers": ["e2"], "backup": True, "prepare": 1},
        ):
            resp = await client.post(f"{fv.URL}/check", headers=admin, json=bad)
            assert resp.status == 400
        ready.updater.stop()
        ready.log.clear()
        resp = await client.post(f"{fv.URL}/check", headers=admin, json=good)
        assert resp.status == 200
        assert (await resp.json())["check"]["state"] == "running"
        await ready.idle()
        resp = await client.get(fv.URL, headers=admin)
        check = (await resp.json())["check"]
        assert "user_id" not in check and resp.headers["Cache-Control"] == "no-store"
        approval = {"approval_id": check["approval_id"]}
        with patch.object(fe, "FIRMWARE_RELEASED", False):
            resp = await client.post(f"{fv.URL}/start", headers=admin, json=approval)
            assert resp.status == 409 and "not_released" in await resp.text()
        resp = await client.post(f"{fv.URL}/start", headers=admin, json=approval)
        assert (await resp.json())["run"]["state"] == "running"
        await ready.idle()
        body = await (await client.get(fv.URL, headers=admin)).json()
        assert body["run"]["state"] == "done" and body["check"] is None
        assert (await client.post(f"{fv.URL}/stop", headers=admin)).status == 200
        assert ready.updater.run is not None  # a stop that came too late
        resp = await client.post(
            f"{fv.URL}/stop", headers=admin, json={"dismiss": True}
        )
        assert (await resp.json())["run"] is None and ready.store.data is None
        hass.data[_PANEL_VIEW_DISABLED_KEY] = True
        assert (await client.get(fv.URL, headers=admin)).status == 410


@pytest.mark.parametrize("german", [True, False])
def test_the_message_names_the_router_that_stopped_it(german: bool) -> None:
    items = [fe.RunItem("a", "Attic", OLD, NEW, step="done")]
    items.append(fe.RunItem("b", "Cellar", OLD, NEW, step="failed"))
    _, text = fe.notification_text(fe.Run(True, 0.0, items, "failed"), german)
    assert "Cellar" in text and "Attic" not in text and "1" in text
