"""Internet pause: installing and removing the plugin.

The shell commands run for real in a temporary folder; the guard, the audit
and the SSH host-key pin are the real enterprise core. Only the SSH
connection is simulated.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from core_test_provider import (
    short_tmp_path,  # noqa: F401 - short tmp_path (Windows path limit)
    start_env,
    stop_env,
)
from core_testkit import ADMIN_ID, OTHER_ADMIN_ID, USER_ID, FakeDisks, user_actor
from pause_router import PauseRouter
from test_ssh_hostkey_pinning import KEY_A, KEY_B, FakeRouter, _patched

from custom_components.openwrt_router import pause_engine as pe
from custom_components.openwrt_router import pause_files as pf
from custom_components.openwrt_router import pause_install as pi
from custom_components.openwrt_router.api import INTERNET_PAUSE_OBJECT
from custom_components.openwrt_router.core_models import AuditRing

ADMIN = user_actor(ADMIN_ID)
MAC = "02:00:00:00:00:0a"
FILES = pf.load_router_files()

needs_shell = pytest.mark.skipif(
    os.name == "nt" or not shutil.which("sha256sum"), reason="needs a Unix shell"
)


# --- the commands, in a temporary folder --------------------------------------


class Shell:
    """``sh`` with stand-ins for the router's programs."""

    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path / "router"
        self.bin = tmp_path / "bin"
        self.root.mkdir()
        self.bin.mkdir()
        self.program("nft", "exit 1")
        self.program("fw4", "exit 0")
        self.program("ip", f"echo '192.0.2.5 dev br-lan lladdr {MAC} REACHABLE'")
        self.plugin = Path(f"{self.root}{pf.PLUGIN_PATH}")
        self.acl = Path(f"{self.root}{pf.ACL_PATH}")

    def program(self, name: str, body: str) -> None:
        path = self.bin / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def run(self, command: str) -> pi.InstallResult:
        done = subprocess.run(
            ["sh", "-c", command],
            capture_output=True,
            text=True,
            check=False,
            env={
                "PATH": f"{self.bin}:/usr/bin:/bin",
                "SSH_CLIENT": "192.0.2.5 5000 22",
            },
        )
        return pi.parse_output(done.stdout)

    def install(self, files: pf.RouterFiles = FILES) -> pi.InstallResult:
        return self.run(pf.install_command(files, root=str(self.root)))

    def remove(self) -> pi.InstallResult:
        return self.run(pf.remove_command(root=str(self.root)))

    def files(self) -> set[Path]:
        return {p for p in self.root.rglob("*") if p.is_file()}


@pytest.fixture
def shell(tmp_path: Path) -> Shell:
    return Shell(tmp_path)


@needs_shell
def test_install_writes_exactly_two_files(shell: Shell) -> None:
    assert shell.install().client_macs == (MAC,)
    assert shell.files() == {shell.plugin, shell.acl}
    assert shell.plugin.read_text() == FILES.plugin
    assert shell.plugin.stat().st_mode & 0o777 == 0o755
    assert shell.acl.stat().st_mode & 0o777 == 0o644
    shell.install()  # again (an update) is fine
    assert shell.files() == {shell.plugin, shell.acl}


@needs_shell
def test_remove_deletes_both_files(shell: Shell) -> None:
    shell.install()
    shell.remove()
    assert shell.files() == set()
    shell.remove()  # nothing there is fine


@needs_shell
def test_a_foreign_file_is_never_touched(shell: Shell) -> None:
    shell.acl.parent.mkdir(parents=True)
    shell.acl.write_text("someone else's")
    for step in (shell.install, shell.remove):
        with pytest.raises(pi.PauseInstallError, match="foreign_file"):
            step()
    assert shell.files() == {shell.acl}
    assert shell.acl.read_text() == "someone else's"


@needs_shell
def test_a_router_without_fw4_is_refused(shell: Shell) -> None:
    (shell.bin / "fw4").unlink()
    with pytest.raises(pi.PauseInstallError, match="unsupported"):
        shell.install()
    assert shell.files() == set()


@needs_shell
def test_a_damaged_copy_keeps_the_old_plugin(shell: Shell) -> None:
    shell.install()
    shell.program("sha256sum", "exit 1")
    with pytest.raises(pi.PauseInstallError, match="not_written"):
        shell.install(pf.RouterFiles(FILES.plugin + "#", FILES.acl))
    assert shell.files() == {shell.plugin, shell.acl}
    assert shell.plugin.read_text() == FILES.plugin


@needs_shell
def test_remove_keeps_the_files_when_the_pauses_stay(shell: Shell) -> None:
    shell.install()
    shell.program("nft", '[ "$1" = list ]')  # there, but cannot be deleted
    with pytest.raises(pi.PauseInstallError, match="not_cleared"):
        shell.remove()
    assert shell.files() == {shell.plugin, shell.acl}


@pytest.mark.parametrize("text", ["", "HA_PAUSE", "ok", "HA_PAUSE client " + MAC])
def test_an_unclear_answer_is_a_failure(text: str) -> None:
    with pytest.raises(pi.PauseInstallError, match="no_answer"):
        pi.parse_output(text)


def test_the_acl_grants_only_the_plugin() -> None:
    (group,) = json.loads(FILES.acl).values()
    assert group["read"] == {"ubus": {"ha_openwrt_pause": ["status"]}}
    assert group["write"] == {
        "ubus": {"ha_openwrt_pause": ["pause", "resume", "clear"]}
    }
    assert pf.PLUGIN_PATH.endswith(f"/{INTERNET_PAUSE_OBJECT}")
    assert pf.OWNER_MARK in FILES.acl and pf.OWNER_MARK in FILES.plugin


def test_the_checksum_covers_both_files() -> None:
    sums = {
        FILES.checksum,
        pf.RouterFiles(FILES.plugin + " ", FILES.acl).checksum,
        pf.RouterFiles(FILES.plugin, FILES.acl + " ").checksum,
    }
    assert len(sums) == 3


# --- guard, host key and audit --------------------------------------------------


class World:
    """The enterprise core with one router; its SSH answers are simulated."""

    def __init__(self, env: Any) -> None:
        self.env = env
        self.router = PauseRouter()
        self.ssh = FakeRouter(
            KEY_A, stdout=f"HA_PAUSE ok\nHA_PAUSE client {MAC}\n".encode()
        )
        api = self.router.api()
        env.coords[env.rid].api = api
        self.installer = pi.PauseInstaller(env.hass, "e1", api)

    async def pin(self) -> None:
        with pytest.raises(pi.PauseInstallError, match="host_key_pending"):
            await self.installer.async_request(pi.PauseAction.INSTALL, actor=ADMIN)
        assert self.ssh.auth_attempts == []  # no password to an unknown router
        with pytest.raises(pi.PauseInstallError, match="host_key_changed"):
            await self.installer.async_confirm_host_key("SHA256:x", actor=ADMIN)
        shown = self.installer.pending_fingerprint()
        assert shown == KEY_A.get_fingerprint("sha256")
        await self.installer.async_confirm_host_key(shown, actor=ADMIN)

    async def request(self, action: pi.PauseAction = pi.PauseAction.INSTALL) -> str:
        return await self.installer.async_request(action, actor=ADMIN)

    def commands(self) -> list[str]:
        return [c.create_process.await_args.args[0] for c in self.ssh.conns]

    def audit(self) -> list[tuple[str, str, str]]:
        events = self.env.api.events(
            types=[a.value for a in pi.PauseAction], ring=AuditRing.SECURITY
        )
        return [(e.type, str(e.result), e.data["reason"]) for e in events]


@pytest.fixture
async def world(tmp_path: Path) -> Any:
    with FakeDisks().patch() as disks:
        env = await start_env(disks, tmp_path)
        world = World(env)
        with (
            patch.object(pe, "PAUSE_RELEASED", True),
            patch.object(pi, "_CONFIRM_DELAYS_S", (0, 0)),
            _patched(world.ssh),
        ):
            yield world
        await stop_env(env)


async def test_install_after_the_administrator_agreed(world: World) -> None:
    await world.pin()
    approval = await world.request()
    assert world.commands() == []  # asking writes nothing
    action, result = await world.installer.async_run(approval, actor=ADMIN)
    assert action is pi.PauseAction.INSTALL
    assert result.client_macs == (MAC,)
    assert world.commands() == [pf.install_command(FILES)]
    assert world.audit() == [("internet_pause.install", "success", "ok")]


async def test_an_agreement_works_once_and_for_its_person(world: World) -> None:
    await world.pin()
    approval = await world.request()
    with pytest.raises(pi.PauseInstallError):
        await world.installer.async_run(approval, actor=user_actor(USER_ID))
    with pytest.raises(pi.PauseInstallError):
        await world.installer.async_run(approval, actor=user_actor(OTHER_ADMIN_ID))
    assert world.commands() == []


async def test_the_approval_of_another_module_is_refused(world: World) -> None:
    await world.pin()
    approval = await world.request()
    guard = world.installer._core()[1].guard
    other = SimpleNamespace(action="config.restore")
    with (
        patch.object(type(guard), "get_approval", return_value=other),
        pytest.raises(pi.PauseInstallError, match="not_allowed"),
    ):
        await world.installer.async_run(approval, actor=ADMIN)
    assert world.commands() == []


async def test_a_used_agreement_is_refused(world: World) -> None:
    await world.pin()
    approval = await world.request()
    await world.installer.async_run(approval, actor=ADMIN)
    with pytest.raises(pi.PauseInstallError):
        await world.installer.async_run(approval, actor=ADMIN)
    assert len(world.commands()) == 1


async def test_changed_files_need_a_new_agreement(world: World) -> None:
    await world.pin()
    approval = await world.request()
    changed = pf.RouterFiles(FILES.plugin + "#", FILES.acl)
    with (
        patch.object(pi, "load_router_files", return_value=changed),
        pytest.raises(pi.PauseInstallError, match="checksum"),
    ):
        await world.installer.async_run(approval, actor=ADMIN)
    assert world.commands() == []


async def test_only_an_administrator_may_ask(world: World) -> None:
    with pytest.raises(pi.PauseInstallError):
        await world.installer.async_request(
            pi.PauseAction.INSTALL, actor=user_actor(USER_ID)
        )
    assert world.ssh.connect_kwargs == []  # not even a first contact


async def test_another_host_key_is_refused(world: World) -> None:
    await world.pin()
    approval = await world.request()
    world.ssh.host_keys = [KEY_B]
    with pytest.raises(pi.PauseInstallError, match="host_key"):
        await world.installer.async_run(approval, actor=ADMIN)
    assert world.commands() == []
    assert world.audit() == [("internet_pause.install", "failure", "host_key")]


async def test_a_plugin_that_does_not_answer_is_no_success(world: World) -> None:
    await world.pin()
    world.router.installed = False
    approval = await world.request()
    with pytest.raises(pi.PauseInstallError, match="not_confirmed"):
        await world.installer.async_run(approval, actor=ADMIN)
    assert world.audit() == [("internet_pause.install", "failure", "not_confirmed")]


async def test_the_routers_refusal_reaches_the_person(world: World) -> None:
    await world.pin()
    world.ssh.stdout = b"HA_PAUSE error foreign_file\n"
    approval = await world.request()
    with pytest.raises(pi.PauseInstallError, match="foreign_file"):
        await world.installer.async_run(approval, actor=ADMIN)


async def test_remove(world: World) -> None:
    await world.pin()
    approval = await world.request(pi.PauseAction.REMOVE)
    await world.installer.async_run(approval, actor=ADMIN)
    assert world.commands() == [pf.remove_command()]
    assert world.audit() == [("internet_pause.remove", "success", "ok")]


async def test_locked_release_does_nothing(world: World) -> None:
    with (
        patch.object(pe, "PAUSE_RELEASED", False),
        pytest.raises(pi.PauseInstallError, match="not_released"),
    ):
        await world.request()
    assert world.ssh.connect_kwargs == []


async def test_a_locked_release_still_removes(world: World) -> None:
    await world.pin()
    with patch.object(pe, "PAUSE_RELEASED", False):
        approval = await world.request(pi.PauseAction.REMOVE)
        action, _ = await world.installer.async_run(approval, actor=ADMIN)
    assert action is pi.PauseAction.REMOVE


async def test_without_the_core_nothing_is_sent() -> None:
    installer = pi.PauseInstaller(AsyncMock(data={}), "e1", None)
    with (
        patch.object(pe, "PAUSE_RELEASED", True),
        pytest.raises(pi.PauseInstallError, match="core_not_running"),
    ):
        await installer.async_request(pi.PauseAction.INSTALL, actor=ADMIN)
