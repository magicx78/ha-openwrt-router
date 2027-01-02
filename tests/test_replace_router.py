"""Replace a broken router: router commands, the run, the way back, the routes.

The routers are simulated at the SSH command (:class:`SimRouter`); the same
commands run on real OpenWrt in ``scripts/openwrt_vm_replace_test.py``. The
rules of the preview are tested in ``test_replace_model.py``.
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import shutil
import subprocess
import tarfile
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_test_provider import (
    short_tmp_path,  # noqa: F401 - short tmp_path (Windows path limit)
    start_env,
    stop_env,
)
from core_testkit import ADMIN_ID, USER_ID, FakeDisks
from homeassistant.components.http import (
    KEY_AUTHENTICATED,
    KEY_HASS,
    KEY_HASS_USER,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from test_replace_model import AP, GATEWAY, NEW

from custom_components.openwrt_router import firmware_engine as fe
from custom_components.openwrt_router import replace_engine as re_
from custom_components.openwrt_router import replace_shell as rs
from custom_components.openwrt_router import replace_views as rv
from custom_components.openwrt_router.api import (
    ADDRESS_OPENWRT,
    OpenWrtAPI,
    OpenWrtAuthError,
    OpenWrtConnectionError,
    async_replace_command,
)
from custom_components.openwrt_router.config_snapshot import parse_uci_file
from custom_components.openwrt_router.core_errors import ArchiveLockedError
from custom_components.openwrt_router.replace_model import START_PATH
from custom_components.openwrt_router.topology_panel import _PANEL_VIEW_DISABLED_KEY
from custom_components.openwrt_router.wifi_pass_engine import WifiPassword

OLD_ADDRESS, NEW_ADDRESS = "192.0.2.1", "192.0.2.77"
HA_PASSWORD, OWN_PASSWORD = "ha-Secret-1", "own-Secret-2"
SECRETS = (HA_PASSWORD, OWN_PASSWORD, "wifi-Secret", "pppoe-Secret", "wg-Secret")
BOARD = {
    "model": {"id": "acme,new", "name": "New Router"},
    "network": {
        "lan": {"ports": ["lan1", "lan2", "lan3", "lan4"], "protocol": "static"},
        "wan": {"device": "wan", "protocol": "dhcp"},
    },
}


def archive(texts: dict[str, str]) -> bytes:
    """A ``sysupgrade -b`` archive."""
    files = {f"etc/config/{n}": t.encode() for n, t in texts.items()}
    files["etc/passwd"] = b"root:x:0:0:root:/root:/bin/ash\n"
    files["etc/shadow"] = b"root:shadow-Secret:0:0:99999:7:::\n"
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), 0o600
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


# --- the commands on the router -----------------------------------------------------


def commands() -> list[str]:
    return [
        rs.read_command(),
        rs.arm_command({"network": "0" * 64, "wireless": "f" * 64}),
        rs.apply_command(),
        rs.status_command(),
        rs.confirm_command(),
        rs.undo_command(),
        rs.forget_command(),
    ]


@pytest.mark.skipif(not shutil.which("sh"), reason="needs a Unix shell")
def test_the_commands_are_valid_shell() -> None:
    for command in commands():
        assert subprocess.run(["sh", "-n", "-c", command], check=False).returncode == 0
    script = rs.apply_command().split("<<'HA_END'\n")[1].split("HA_END\n")[0]
    assert "@" not in script
    assert subprocess.run(["sh", "-n", "-c", script], check=False).returncode == 0


@pytest.mark.parametrize(
    "expected",
    [{}, {"a;reboot": "0" * 64}, {"../passwd": "0" * 64}, {"network": "$(reboot)"}],
)
def test_only_config_names_reach_the_shell(expected: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        rs.arm_command(expected)


def test_reading_an_answer() -> None:
    raw = b"motd\nHA_RR state none\nHA_RR file a 9\nHA_RR ok\nHA_RR file b 0\n\nHA_RR ok\n"
    reply = rs.parse_output(raw)
    # a line inside a file is content, not an answer
    assert (reply.ok, reply.files) == (True, {"a": b"HA_RR ok\n", "b": b""})
    assert "HA_RR" not in repr(reply)
    # cut off, inside a file or between two lines
    assert not rs.parse_output(raw[:45]).values
    assert not rs.parse_output(raw[:-6]).ok
    refused = rs.parse_output(b"HA_RR error busy\nHA_RR ok\n")
    assert (refused.ok, refused.error) == (False, "busy")


# --- simulated routers -----------------------------------------------------------------


class SimRouter:
    """An OpenWrt router with a clock that only the test moves."""

    def __init__(self, net: Net, address: str, texts: dict[str, str]) -> None:
        self.net, self.address = net, address
        self.config = dict(texts)
        self.password: str | None = None
        self.state = rs.STATE_NONE
        self.before: dict[str, str] = {}
        self.new: dict[str, str] = {}
        self.wifi = 2
        self.web = True
        self.uptime = 0
        self.down = False
        self.refuse: dict[str, str] = {}
        self.on: dict[str, Callable[[], None]] = {}
        self.moved: str | None = None  # address of the new settings
        self.home = address

    def restart(self) -> None:
        self.uptime = 0

    def go_back(self) -> None:
        self.config, self.state = {**self.config, **self.before}, rs.STATE_REVERTED
        self.address = self.home
        self.restart()

    def answer(self, command: str, data: bytes | None, window: int) -> bytes:
        kind = {
            rs.read_command(): "read",
            rs.apply_command(window): "apply",
            rs.status_command(): "status",
            rs.confirm_command(): "confirm",
            rs.undo_command(): "undo",
            rs.forget_command(): "forget",
        }.get(command, "arm")
        self.net.log.append((self.home, kind))
        self.net.commands.append(command)
        self.on.get(kind, lambda: None)()
        if self.down:
            raise OpenWrtConnectionError("no answer")
        if kind in self.refuse:
            return f"HA_RR error {self.refuse[kind]}\n".encode()
        found = getattr(self, f"_{kind}")(command, data)
        if isinstance(found, bytes):
            return found
        return "".join(f"HA_RR {line}\n" for line in found).encode()

    def _read(self, _command: str, _data: Any) -> bytes:
        out = b"HA_RR state " + self.state.encode()
        out += b"\nHA_RR release 25.12.7\nHA_RR protos dhcp ppp pppoe\nHA_RR features sae\n"
        files = {rs.BOARD: json.dumps(BOARD), **self.config}
        for name, text in files.items():
            raw = text.encode()
            out += f"HA_RR file {name} {len(raw)}\n".encode() + raw
        return out + b"\nHA_RR ok\n"

    def _arm(self, command: str, data: bytes) -> list[str]:
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            files = {m.name: tar.extractfile(m).read().decode() for m in tar}  # type: ignore[union-attr]
        for name in files:
            if rs.digest(self.config[name].encode()) not in command:
                return ["error config_changed"]
        self.new, self.before = files, {n: self.config[n] for n in files}
        self.state = rs.STATE_ARMED
        return ["ok"]

    def _apply(self, _command: str, _data: Any) -> list[str]:
        if self.state != rs.STATE_ARMED:
            return ["error not_armed"]
        self.config.update(self.new)
        self.state = rs.STATE_APPLIED
        lan = parse_uci_file(self.config["network"])["lan"]
        self.address = str(lan.get("ipaddr", self.moved or self.home))
        self.restart()
        return ["ok"]

    def _status(self, _command: str, _data: Any) -> list[str]:
        return [f"state {self.state}", f"uptime {self.uptime}", f"wifi {self.wifi}", "ok"]

    def _confirm(self, _command: str, _data: Any) -> list[str]:
        if self.state not in (rs.STATE_APPLIED, rs.STATE_CONFIRMED):
            return ["error not_applied"]
        self.state = rs.STATE_CONFIRMED
        return ["ok"]

    def _undo(self, _command: str, _data: Any) -> list[str]:
        if self.state != rs.STATE_CONFIRMED:
            return ["error nothing_to_undo"]
        self.go_back()
        return ["ok"]

    def _forget(self, _command: str, _data: Any) -> list[str]:
        self.state, self.before = rs.STATE_NONE, {}
        return ["ok"]


class Net:
    """The home network: who answers at which address."""

    def __init__(self) -> None:
        self.routers: list[SimRouter] = []
        self.log: list[tuple[str, str]] = []
        self.commands: list[str] = []
        self.wifi_password_given: list[str] = []

    def at(self, address: str) -> SimRouter | None:
        return next(
            (r for r in self.routers if r.address == address and not r.down), None
        )


class FakeApi:
    """The few calls of ``OpenWrtAPI`` the engine makes itself."""

    net: Net

    def __init__(self, *, host: str, password: str, **_more: Any) -> None:
        self.host, self.password = host, password

    def router(self) -> SimRouter:
        found = self.net.at(self.host)
        if found is None:
            raise OpenWrtConnectionError("no answer")
        return found

    def check(self) -> SimRouter:
        router = self.router()
        if router.password not in (None, self.password):
            raise OpenWrtAuthError("refused")
        return router

    async def login(self) -> str:
        if not self.check().web:
            raise OpenWrtConnectionError("no web")
        return "token"

    async def async_accepts_any_password(self) -> bool:
        return self.router().password is None

    async def async_set_login_password(self, password: str) -> None:
        self.check().password = password

    async def async_release_ssh(self) -> None: ...

    async def async_close(self) -> None: ...


class Store:
    """Storage in memory; keeps every version that was written."""

    def __init__(self) -> None:
        self.data: Any = None
        self.all: list[str] = []

    async def async_load(self) -> Any:
        return self.data

    async def async_save(self, data: Any) -> None:
        self.all.append(json.dumps(data))
        self.data = json.loads(self.all[-1])


class Versions:
    """The backups of the old router, newest last."""

    loaded = True

    def __init__(self) -> None:
        self.stored: list[tuple[Any, bytes]] = []
        self.locked = False

    def add(self, router_id: str, data: bytes, *, artifacts: tuple[str, ...] = ("archive",)) -> None:
        number = len(self.stored)
        record = SimpleNamespace(
            backup_id=f"b{number}",
            router_id=router_id,
            created_at=datetime(2026, 12, 1, tzinfo=UTC) + timedelta(days=number),
            usable=True,
            artifacts=artifacts,
            hardware_model="Old Router",
        )
        self.stored.append((record, data))

    def records(self, router_id: str) -> list[Any]:
        return [r for r, _d in self.stored if r.router_id == router_id]

    def require_readable(self, _backup_id: str, _kinds: Any) -> None:
        if self.locked:
            raise ArchiveLockedError("locked")

    async def async_read_artifact(self, backup_id: str, _kind: str) -> bytes:
        return next(d for r, d in self.stored if r.backup_id == backup_id)


class World:
    """e1 is the broken main router, e2 a new one, already in Home Assistant."""

    def __init__(self, env: Any) -> None:
        self.env, self.hass = env, env.hass
        self.net, self.store, self.versions = Net(), Store(), Versions()
        self.old, self.extra = env.entries
        for entry, host, password in (
            (self.old, OLD_ADDRESS, HA_PASSWORD),
            (self.extra, NEW_ADDRESS, ""),
        ):
            entry.state = ConfigEntryState.LOADED
            entry.runtime_data = SimpleNamespace(
                coordinator=SimpleNamespace(last_update_success=True)
            )
            entry.data = {**entry.data, "host": host, "port": 80, "protocol": "http"}
            entry.data["password"] = password
        self.versions.add(env.rids[0], archive(GATEWAY))
        self.new = SimRouter(self.net, NEW_ADDRESS, NEW)
        self.net.routers.append(self.new)
        entries = self.hass.config_entries

        def update(entry: Any, **changes: Any) -> None:
            for key, value in changes.items():
                setattr(entry, key, value)

        async def disable(entry_id: str, by: Any) -> None:
            entries.async_get_entry(entry_id).disabled_by = by

        async def remove(entry_id: str) -> None:
            self.hass.entries.remove(entries.async_get_entry(entry_id))

        entries.async_update_entry = update
        entries.async_set_disabled_by = AsyncMock(side_effect=disable)
        entries.async_remove = AsyncMock(side_effect=remove)
        entries.async_reload = AsyncMock()
        self.hass.async_create_background_task = lambda coro, _name: (
            self.hass.async_create_task(coro)
        )
        self.engine = self.new_engine()

    def new_engine(self, **limits: float) -> re_.ReplaceRouter:
        fast = {"first_look": 0, "poll": 0.001, "back": 0.3, "wifi": 0.02, "settle": 0.3}
        timing = re_.Timing(window=60, margin=5, **{**fast, **limits})
        engine = re_.ReplaceRouter(self.hass, store=self.store, timing=timing)
        core = engine._core()
        engine._core = lambda: SimpleNamespace(  # type: ignore[method-assign]
            registry=core.registry, versions=self.versions, pins=core.pins
        )
        return engine

    async def command(self, api: FakeApi, command: str, data: bytes | None = None) -> bytes:
        await asyncio.sleep(0)
        return api.check().answer(command, data, self.engine.timing.window)

    async def address(self, _session: Any, host: str) -> Any:
        router = self.net.at(host)
        state = ADDRESS_OPENWRT if router and router.web else "silent"
        return SimpleNamespace(state=state, port=80, protocol="http")

    async def preview(self, target: str = "e2", **more: Any) -> dict[str, Any]:
        return await self.engine.async_preview("e1", target, **more)

    async def idle(self) -> None:
        for task in list(self.hass.tasks):
            await task

    async def replace(self, target: str = "e2") -> re_.Run:
        shown = await self.preview(target)
        self.engine.start(shown["preview_id"], ADMIN_ID)
        await self.idle()
        assert self.engine.run is not None
        return self.engine.run

    def goes_back_in(self, phase: str) -> None:
        """The router goes back by itself when the run reaches ``phase``.

        An event, never a moment: after a fixed time a busy computer sees the
        router return before the run has found out what is wrong with it.
        """
        enter = self.engine._async_phase

        async def then_back(run: re_.Run, name: str) -> None:
            await enter(run, name)
            if name == phase:
                self.new.go_back()

        self.engine._async_phase = then_back  # type: ignore[method-assign]

    def at_the_old_address(self) -> None:
        """The start file was used: the new router stands where the old one was."""
        self.new.address = self.new.home = OLD_ADDRESS
        self.hass.entries.remove(self.extra)

    def kinds(self) -> list[str]:
        return [kind for _who, kind in self.net.log]


@pytest.fixture
async def world(tmp_path: Path) -> AsyncIterator[World]:
    with FakeDisks().patch() as disks:
        env = await start_env(disks, tmp_path, routers=2)
        world = World(env)
        api = type("Api", (FakeApi,), {"net": world.net})
        with (
            patch.object(re_, "REPLACE_RELEASED", True),
            patch.object(re_, "OpenWrtAPI", api),
            patch.object(re_, "async_replace_command", world.command),
            patch.object(re_, "async_check_address", world.address),
            patch.object(re_, "async_get_clientsession"),
            patch(
                "homeassistant.components.persistent_notification.async_create"
            ) as world.note,
        ):
            yield world
        await stop_env(env)


def refusal(reason: str) -> Any:
    return pytest.raises(re_.ReplaceError, match=f"^{reason}$")


# --- the preview -----------------------------------------------------------------------------


async def test_the_preview_changes_nothing(world: World) -> None:
    before = dict(world.new.config)
    shown = await world.preview()
    assert shown["old_model"] == "Old Router"
    assert (shown["new_model"], shown["gateway"]) == ("New Router", True)
    assert shown["address"] == OLD_ADDRESS
    assert {i["code"] for i in shown["items"]} >= {"networks", "wifi", "package"}
    assert not [s for s in SECRETS if s in json.dumps(shown)]
    assert world.kinds() == ["read"]
    assert (world.new.config, world.new.password) == (before, None)


async def test_the_preview_also_works_while_the_latch_is_closed(world: World) -> None:
    with patch.object(re_, "REPLACE_RELEASED", False):
        shown = await world.preview()
        with refusal("not_released"):
            world.engine.start(shown["preview_id"], ADMIN_ID)
        with refusal("not_released"):
            await world.engine.async_start_file("e1")
        with refusal("not_released"):
            world.engine.undo(ADMIN_ID)
        assert world.engine.view()["released"] is False
    assert world.kinds() == ["read"]


def test_it_is_delivered_closed() -> None:
    assert re_.REPLACE_RELEASED is False


async def test_the_old_router_still_works(world: World) -> None:
    world.net.routers.append(SimRouter(world.net, OLD_ADDRESS, GATEWAY))
    with refusal("old_alive"):
        await world.preview()


async def test_backups(world: World) -> None:
    states = lambda: {r["entry_id"]: r["backup"] for r in world.engine.view()["routers"]}  # noqa: E731
    assert states() == {"e1": "ready", "e2": "none"}
    with refusal("backup_none"):
        await world.engine.async_preview("e2", "e1")
    world.versions.locked = True
    assert states()["e1"] == "locked"
    with refusal("backup_locked"):
        await world.preview()
    world.versions.locked = False
    world.versions.stored = [(world.versions.stored[0][0], b"broken")]
    with refusal("backup_damaged"):
        await world.preview()
    world.versions.stored = []
    world.versions.add(world.env.rids[0], b"", artifacts=("uci",))
    assert states()["e1"] == "no_archive"


async def test_a_backup_of_the_empty_new_router_is_passed_over(world: World) -> None:
    world.versions.add(world.env.rids[0], archive(NEW))
    shown = await world.preview()
    assert shown["backup_at"].startswith("2026-12-01")


async def test_a_router_that_cannot_be_read(world: World) -> None:
    world.new.refuse["read"] = "unsaved_changes"
    with refusal("unsaved_changes"):
        await world.preview()
    world.new.down = True
    with refusal("no_answer"):
        await world.preview()
    with refusal("unknown_router"):
        await world.preview("e9")


# --- the run: a router of its own ----------------------------------------------------------------


async def test_a_router_of_its_own_takes_over(world: World) -> None:
    run = await world.replace()
    assert (run.state, run.reason, run.warnings) == ("done", None, [])
    router = world.new
    assert router.state == rs.STATE_CONFIRMED
    assert router.address == OLD_ADDRESS
    assert parse_uci_file(router.config["system"])["@system[0]"]["hostname"] == "gateway"
    assert "wifi-Secret" in router.config["wireless"]
    # it had no password: it got the one Home Assistant uses, before the settings
    assert router.password == HA_PASSWORD
    # the entry of the old router means the new one now, the other one rests
    assert world.old.data["host"] == OLD_ADDRESS
    assert world.old.data["password"] == HA_PASSWORD
    assert world.extra.disabled_by is not None
    assert world.extra.unique_id == "replaced_e2"
    kinds = world.kinds()
    assert kinds.index("arm") < kinds.index("apply") < kinds.index("confirm")
    assert "Router e1" in world.note.call_args.args[1]

    await world.engine.async_close()
    assert world.new.state == rs.STATE_NONE
    assert world.hass.entries == [world.old]
    assert world.engine.view()["run"] is None


async def test_its_own_password_stays(world: World) -> None:
    world.new.password = OWN_PASSWORD
    world.extra.data["password"] = OWN_PASSWORD
    assert (await world.replace()).state == "done"
    assert world.new.password == OWN_PASSWORD
    assert world.old.data["password"] == OWN_PASSWORD


async def test_no_password_shows_anywhere(world: World, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    world.new.password = OWN_PASSWORD
    world.extra.data["password"] = OWN_PASSWORD
    await world.replace()
    texts = [
        *world.store.all,
        *world.net.commands,
        json.dumps(world.engine.view()),
        repr(world.engine.run),
        repr(world.engine._prepared),
        str(world.note.call_args),
        caplog.text,
    ]
    assert not [s for s in SECRETS for t in texts if s in t]


async def test_undo_brings_everything_back(world: World) -> None:
    before = dict(world.new.config)
    await world.replace()
    world.engine.undo(ADMIN_ID)
    assert world.engine.view()["run"]["phase"] == "going_back"
    await world.idle()
    assert world.engine.run.state == "reverted"
    assert (world.new.config, world.new.address) == (before, NEW_ADDRESS)
    assert world.extra.disabled_by is None
    assert (world.extra.data["host"], world.old.data["host"]) == (NEW_ADDRESS, OLD_ADDRESS)
    assert world.old.data["password"] == HA_PASSWORD
    assert world.extra.unique_id == f"{NEW_ADDRESS}_80"
    # with the password it was given it stays reachable
    assert world.extra.data["password"] == HA_PASSWORD
    await world.engine.async_close()
    assert len(world.hass.entries) == 2


async def test_a_second_one_only_after_the_first_is_finished(world: World) -> None:
    await world.replace()
    world.engine._prepared = SimpleNamespace(preview_id="x")  # type: ignore[assignment]
    with refusal("finish_first"):
        world.engine.start("x", ADMIN_ID)


async def test_closing_needs_the_router(world: World) -> None:
    await world.replace()
    world.new.down = True
    with refusal("no_answer"):
        await world.engine.async_close()
    assert world.engine.run is not None
    assert world.extra in world.hass.entries


# --- the run: at the old address -----------------------------------------------------------------


async def test_the_start_file_then_the_rest(world: World) -> None:
    data = await world.engine.async_start_file("e1")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        assert tar.getnames() == [START_PATH]
        script = tar.extractfile(START_PATH).read().decode()  # type: ignore[union-attr]
    assert OLD_ADDRESS in script
    assert not [s for s in (*SECRETS, "shadow-Secret") if s in script]

    world.at_the_old_address()
    run = await world.replace("e1")
    assert run.state == "done"
    assert world.new.password == HA_PASSWORD
    assert not world.engine.view()["run"]["extra_entry"]
    world.engine.undo(ADMIN_ID)
    await world.idle()
    assert world.engine.run.state == "reverted"
    assert world.old.data["host"] == OLD_ADDRESS


async def test_no_start_file_without_a_known_address(world: World) -> None:
    by_dhcp = {**AP, "network": AP["network"].replace("'static'", "'dhcp'")}
    world.versions.add(world.env.rids[0], archive(by_dhcp))
    with refusal("address_by_dhcp"):
        await world.engine.async_start_file("e1")


# --- what goes wrong ----------------------------------------------------------------------------------


async def test_the_configuration_changed_since_the_preview(world: World) -> None:
    shown = await world.preview()
    world.new.config["network"] += "\nconfig interface 'x'\n"
    world.engine.start(shown["preview_id"], ADMIN_ID)
    await world.idle()
    assert (world.engine.run.state, world.engine.run.reason) == ("failed", "config_changed")
    assert "apply" not in world.kinds()
    with refusal("preview_gone"):
        world.engine.start(shown["preview_id"], ADMIN_ID)


async def test_a_preview_gets_too_old(world: World) -> None:
    shown = await world.preview()
    world.engine._clock = lambda: 9e12
    with refusal("preview_gone"):
        world.engine.start(shown["preview_id"], ADMIN_ID)


async def test_a_lost_answer_does_not_start_it_twice(world: World) -> None:
    seen: list[int] = []

    def lose() -> None:
        seen.append(1)
        if len(seen) == 1:
            world.new._apply("", None)
            raise OpenWrtConnectionError("lost")

    world.new.on["apply"] = lose
    assert (await world.replace()).state == "done"
    assert len(seen) == 1


async def test_it_does_not_come_back(world: World) -> None:
    """The router is gone after the restart and returns by itself."""

    def vanish() -> None:
        world.new._apply("", None)
        world.new.address = "nowhere"
        raise OpenWrtConnectionError("lost")

    before = dict(world.new.config)
    world.new.on["apply"] = vanish
    world.goes_back_in(re_.GOING_BACK)
    run = await world.replace()
    assert (run.state, run.reason) == ("reverted", "not_back")
    assert world.new.config == before
    assert world.old.data["host"] == OLD_ADDRESS
    assert world.extra.disabled_by is None


async def test_it_never_answers_again(world: World) -> None:
    def vanish() -> None:
        world.new.address = "nowhere"
        raise OpenWrtConnectionError("lost")

    world.new.on["apply"] = vanish
    world.engine.timing = re_.Timing(1, 0, 0.001, 0.05, 0.01, 0, 0)
    run = await world.replace()
    assert (run.state, run.reason) == ("unclear", "not_back")


async def test_without_its_web_page_nothing_is_kept(world: World) -> None:
    """The run gives up first, then the router goes back."""
    world.new.on["apply"] = lambda: setattr(world.new, "web", False)
    world.goes_back_in(re_.GOING_BACK)
    run = await world.replace()
    assert (run.state, run.reason) == ("reverted", "no_web")
    assert "confirm" not in world.kinds()


async def test_a_router_that_went_back_early_is_not_confirmed(world: World) -> None:
    """The router goes back first, while the run still waits for its web page."""
    before = dict(world.new.config)
    # So long that the run itself cannot give up first, however slow it is here.
    world.engine = world.new_engine(wifi=3600)
    world.new.on["apply"] = lambda: setattr(world.new, "web", False)
    world.goes_back_in(re_.VERIFYING)
    run = await world.replace()
    assert (run.state, run.reason) == ("reverted", "not_confirmed")
    assert "confirm" not in world.kinds()
    assert world.new.config == before
    assert world.old.data["host"] == OLD_ADDRESS
    assert world.extra.disabled_by is None


async def test_a_wifi_that_does_not_send_is_a_warning(world: World) -> None:
    world.new.wifi = 1
    run = await world.replace()
    assert (run.state, run.warnings, run.wifi, run.wifi_expected) == (
        "done",
        ["wifi_silent"],
        1,
        2,
    )


async def test_the_confirmation_is_refused(world: World) -> None:
    world.new.on["confirm"] = world.new.go_back
    run = await world.replace()
    assert (run.state, run.reason) == ("reverted", "not_saved")
    assert world.extra.disabled_by is None


async def test_no_password_at_all(world: World) -> None:
    world.old.data["password"] = ""
    run = await world.replace()
    assert (run.state, run.reason) == ("failed", "no_password")
    assert "arm" not in world.kinds()


async def test_a_confirmed_ssh_key_is_named(world: World) -> None:
    core = world.engine._core()
    core.pins = SimpleNamespace(pin=lambda _rid: "key")
    world.engine._core = lambda: core  # type: ignore[method-assign]
    assert (await world.replace()).warnings == ["ssh_key"]


async def test_a_repair_is_running(world: World) -> None:
    with patch.object(re_, "async_manual_action", side_effect=HomeAssistantError("busy")):
        run = await world.replace()
    assert (run.state, run.reason) == ("failed", "repair_running")


async def test_one_thing_at_a_time(world: World) -> None:
    shown = await world.preview()
    world.hass.data["openwrt_router_firmware"] = None
    with patch(
        "custom_components.openwrt_router.wifi_pass_engine.wifi_password_running",
        return_value=True,
    ), refusal("others_at_work"):
        world.engine.start(shown["preview_id"], ADMIN_ID)
    world.engine.start(shown["preview_id"], ADMIN_ID)
    with refusal("busy"):
        await world.preview()
    with refusal("busy"):
        await world.engine.async_close()
    world.hass.data[re_.DATA_KEY] = world.engine
    assert re_.replace_running(world.hass)
    assert WifiPassword(world.hass, store=Store())._others_at_work()
    with (
        patch.object(fe, "FIRMWARE_RELEASED", True),
        pytest.raises(fe.FirmwareError, match="router_replaced"),
    ):
        fe.FirmwareUpdater(world.hass)._must_be_free({"e1"}, True)
    await world.idle()
    assert not re_.replace_running(world.hass)


@pytest.mark.parametrize(
    ("phase", "state"),
    [
        ("preparing", "failed"),
        ("restarting", "interrupted"),
        ("verifying", "interrupted"),
        ("saving", "unclear"),
    ],
)
async def test_home_assistant_restarts(world: World, phase: str, state: str) -> None:
    await world.replace()
    world.store.data = {**world.store.data, "state": "running", "phase": phase}
    engine = world.new_engine()
    await engine.async_load()
    assert engine.run is not None
    assert engine.run.state == state
    world.store.data = {"unknown": 1}
    engine = world.new_engine()
    await engine.async_load()
    assert engine.run is None


# --- the SSH command ----------------------------------------------------------------------------------


async def test_the_ssh_command() -> None:
    api = OpenWrtAPI.__new__(OpenWrtAPI)
    with patch.object(api, "_asyncssh_run", AsyncMock(return_value=(0, b"\x00x", b""))) as run:
        assert await async_replace_command(api, "cmd", b"secret") == b"\x00x"
        assert run.call_args.args == ("cmd",)
        assert run.call_args.kwargs["data"] == b"secret"
        run.return_value = (255, b"", b"Permission denied")
        with pytest.raises(OpenWrtAuthError):
            await async_replace_command(api, "cmd")
        run.return_value = (-1, b"", b"timeout")
        with pytest.raises(OpenWrtConnectionError):
            await async_replace_command(api, "cmd")


# --- the routes -----------------------------------------------------------------------------------------


@pytest.fixture
async def client_of(world: World) -> AsyncIterator[Callable[[str | None], Any]]:
    world.hass.data[re_.DATA_KEY] = world.engine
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
        world.hass.http.register_view = lambda view: view.register(
            world.hass, app, app.router
        )
        rv.async_register_replace_views(world.hass)
        found = TestClient(TestServer(app))
        await found.start_server()
        clients.append(found)
        return found

    yield make
    for found in clients:
        await found.close()


async def test_the_routes(world: World, client_of: Any) -> None:
    admin = await client_of(ADMIN_ID)
    answer = await admin.get(rv.URL)
    assert answer.headers["Cache-Control"] == "no-store"
    assert [r["entry_id"] for r in (await answer.json())["routers"]] == ["e1", "e2"]
    answer = await admin.post(f"{rv.URL}/start_file", json={"old": "e1"})
    found = await answer.json()
    assert found["name"].endswith(".tar.gz")
    assert base64.b64decode(found["content"])[:2] == b"\x1f\x8b"
    body = {"old": "e1", "target": "e2", "ports": {}}
    answer = await admin.post(f"{rv.URL}/preview", json=body)
    preview_id = (await answer.json())["preview_id"]
    answer = await admin.post(f"{rv.URL}/start", json={"preview_id": preview_id})
    assert (await answer.json())["run"]["state"] == "running"
    await world.idle()
    answer = await admin.post(f"{rv.URL}/undo", json={})
    assert (await answer.json())["run"]["phase"] == "going_back"
    await world.idle()
    answer = await admin.post(f"{rv.URL}/close", json={})
    assert (await answer.json())["run"] is None


async def test_what_the_routes_refuse(world: World, client_of: Any) -> None:
    admin, person, nobody = [await client_of(u) for u in (ADMIN_ID, USER_ID, None)]
    for path in ("preview", "start", "start_file", "undo", "close"):
        assert (await person.post(f"{rv.URL}/{path}", json={})).status == 403
        assert (await nobody.post(f"{rv.URL}/{path}", json={})).status == 401
    assert (await person.get(rv.URL)).status == 403
    assert world.net.log == []
    for body in ({}, {"old": 1, "target": "e2"}, {"old": "e1", "target": "e2", "x": 1},
                 {"old": "e1", "target": "e2", "ports": {"lan1": 5}}):
        assert (await admin.post(f"{rv.URL}/preview", json=body)).status == 400
    answer = await admin.post(f"{rv.URL}/start", json={"preview_id": "x"})
    assert (answer.status, (await answer.json())["code"]) == (409, "preview_gone")
    world.hass.data[_PANEL_VIEW_DISABLED_KEY] = True
    assert (await admin.get(rv.URL)).status == 410


@pytest.mark.skipif(shutil.which("sh") is None, reason="needs a shell")
@pytest.mark.parametrize("confirmed", [True, False])
def test_the_guard_leaves_a_confirmed_router_alone(tmp_path: Path, confirmed: bool) -> None:
    """The guard still sleeps when somebody confirms, and wakes up later."""
    work, config, tools = tmp_path / "work", tmp_path / "config", tmp_path / "bin"
    (work / "before").mkdir(parents=True)
    config.mkdir()
    tools.mkdir()
    (work / "before" / "network").write_text("old")
    (config / "network").write_text("new")
    (work / "state").write_text("applied\n")
    for name, line in {"reboot": f"touch {tmp_path}/rebooted", "id": "echo 0"}.items():
        (tools / name).write_text(f"#!/bin/sh\n{line}\n")
        (tools / name).chmod(0o755)

    def run(command: str) -> str:
        for old, new in (
            (rs.WORK_DIR, work),
            (rs.GUARD, tmp_path / "guard"),
            (rs._LINK, tmp_path / "link"),
            ("/etc/config/", f"{config}/"),
        ):
            command = command.replace(old, str(new))
        env = {"PATH": f"{tools}:/usr/bin:/bin"}
        return subprocess.run(
            ["sh", "-c", command], env=env, check=True, capture_output=True, text=True
        ).stdout

    guard = rs._GUARD_SCRIPT.replace("@W@", rs.WORK_DIR).replace("@WINDOW@", "1")
    guard = guard.replace("@LINK@", rs._LINK).replace("@GUARD@", rs.GUARD)
    # In front, not in the background: "wait" ends when the guard has decided.
    confirm = f"( {rs.confirm_command()} )\n" if confirmed else ""
    run(f"{guard}\nstart\n{confirm}wait")

    left = ("confirmed", "new", False) if confirmed else ("reverted", "old", True)
    state = (work / "state").read_text().strip()
    assert (state, (config / "network").read_text(), (tmp_path / "rebooted").exists()) == left
    assert not (work / "decided").exists()
