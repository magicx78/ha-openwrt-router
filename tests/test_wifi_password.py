"""Wi-Fi password on all routers: rules, router commands, the run, the routes.

The routers are simulated at the SSH command: :class:`SimRouter` answers the
commands of ``wifi_pass_shell`` the way OpenWrt does (checked on a real system
by ``scripts/openwrt_vm_wifi_password_test.py``). The repair lock and the audit
are the real enterprise core.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import subprocess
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
from homeassistant.components.http import (
    KEY_AUTHENTICATED,
    KEY_HASS,
    KEY_HASS_USER,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError

from custom_components.openwrt_router import wifi_pass_engine as we
from custom_components.openwrt_router import wifi_pass_model as wm
from custom_components.openwrt_router import wifi_pass_shell as ws
from custom_components.openwrt_router import wifi_pass_views as wv
from custom_components.openwrt_router.api import (
    OpenWrtAPI,
    OpenWrtAuthError,
    OpenWrtConnectionError,
    async_wifi_password_command,
)
from custom_components.openwrt_router.topology_panel import _PANEL_VIEW_DISABLED_KEY

NET, OTHER = "Home Net", "Guests"
OLD_KEY, NEW_KEY = "old-Secret-17", "new-Secret-42"
PHONE, TABLET, TV = "02:00:00:00:01:01", "02:00:00:00:01:02", "02:00:00:00:01:03"


def iface(ssid: str = NET, key: str | None = OLD_KEY, **more: Any) -> dict[str, Any]:
    section = {".type": "wifi-iface", "ssid": ssid, "encryption": "psk2+ccmp", **more}
    return section if key is None else {**section, "key": key}


# --- which sections change --------------------------------------------------------


def test_every_access_point_of_the_network_and_nothing_else() -> None:
    plan = wm.plan_change(
        {
            "a": {
                "radio0": {".type": "wifi-device"},
                "main2": iface(mode="ap"),
                "main5": iface(encryption="sae-mixed"),
                "guest": iface(OTHER, OLD_KEY),
                "mesh": iface("link", OLD_KEY, mode="mesh"),
            },
            "b": {"wifinet1": iface(disabled="1")},
            "c": {"guest": iface(OTHER, "another-key")},
        },
        NET,
    )
    assert plan.block is None
    assert plan.sections == {"a": ("main2", "main5"), "b": ("wifinet1",)}
    assert plan.same_elsewhere == (OTHER,)


@pytest.mark.parametrize(
    ("section", "block"),
    [
        (iface(mode="sta"), "link"),
        (iface(mode="mesh"), "link"),
        (iface(wds="1"), "link"),
        (iface(encryption="none"), "no_password"),
        (iface(encryption="owe"), "no_password"),
        ({".type": "wifi-iface", "ssid": NET}, "no_password"),
        (iface(encryption="wep-open"), "special_security"),
        (iface(encryption="wpa2+ccmp"), "special_security"),
        (iface(key=None), "special_security"),
        (iface(sae_password=["x"]), "special_security"),
        (iface(wpa_psk_file="/etc/psk"), "special_security"),
        (iface(ppsk="1"), "special_security"),
    ],
)
def test_what_makes_a_change_impossible(section: dict[str, Any], block: str) -> None:
    plan = wm.plan_change({"good": {"a": iface()}, "bad": {"b": section}}, NET)
    assert (plan.block, plan.block_entry, plan.sections) == (block, "bad", {})


def test_one_password_per_device_and_an_unknown_network() -> None:
    configs = {"a": {"x": iface(), "s": {".type": "wifi-station", "key": "k"}}}
    assert wm.plan_change(configs, NET).block == "special_security"
    assert wm.plan_change({"a": {"x": iface()}}, "nope").block == "not_found"


# --- the commands on the router ---------------------------------------------------


@pytest.mark.parametrize(
    ("value", "good"),
    [
        ("12345678", True),
        ("a" * 63, True),
        (" '\"$(reboot)`\\ ", True),
        ("1234567", False),
        ("a" * 64, False),
        ("passwörter", False),
        ("12345678\n", False),
        ("1234\n5678", False),
        ("1234\x005678", False),
        (None, False),
        (12345678, False),
    ],
)
def test_what_a_password_may_be(value: Any, good: bool) -> None:
    assert ws.valid_password(value) is good
    if not good:
        with pytest.raises(ValueError):
            ws.secret_input(NET, value)


@pytest.mark.parametrize("ssid", ["", "a\nb", "a\0b"])
def test_what_a_network_name_may_not_be(ssid: str) -> None:
    with pytest.raises(ValueError):
        ws.secret_input(ssid, NEW_KEY)


@pytest.mark.parametrize(
    "sections", [[], ["a; reboot"], ["$(x)"], ["a b"], [""], ["a\nb"], ["ok", "../x"]]
)
def test_only_section_names_reach_the_shell(sections: list[str]) -> None:
    with pytest.raises(ValueError):
        ws.arm_command(sections)


def _commands() -> list[str]:
    return [
        ws.probe_command(),
        ws.arm_command(["default_radio0", "@wifi-iface[1]"]),
        ws.apply_command(),
        ws.status_command(),
        ws.confirm_command(),
        ws.cancel_command(),
        ws.wake_command(),
    ]


@pytest.mark.skipif(not shutil.which("sh"), reason="needs a Unix shell")
def test_the_commands_are_valid_shell() -> None:
    for command in _commands():
        done = subprocess.run(["sh", "-n", "-c", command], check=False)
        assert done.returncode == 0


def test_only_confirming_and_going_back_save() -> None:
    saving = [c for c in _commands() if "uci -q commit" in c]
    # apply carries the way back, which saves the old password again
    assert saving == [ws.apply_command(), ws.confirm_command(), ws.cancel_command()]


FAKE_ROUTER = {
    "sleep": "",
    "uci": """case "$*" in
        *show*) echo "wireless.radio0=wifi-device"; echo "wireless.main=wifi-iface"
                echo "wireless.cfg073579=wifi-iface"; echo "wireless.main.device=x";;
        *main.device*) echo radio0;; *cfg073579.device*) echo radio1;; esac""",
    # the interface is named after its section
    "ubus": 'echo "$*"',
    "jsonfilter": """cat >/dev/null; case "$*" in
        *section*) echo "if-$(echo "$*" | sed 's/.*section=.\\([a-z0-9]*\\).*/\\1/')";;
        *) echo ENABLED;; esac""",
    "iw": """[ "$2" = "if-$(cat "$ROOT/silent")" ] || echo "channel 11 (2462 MHz)" """,
    "wifi": """echo "$*" >>"$ROOT/calls"; : >"$ROOT/silent" """,
}


@pytest.mark.skipif(not shutil.which("sh"), reason="needs a Unix shell")
@pytest.mark.parametrize(
    ("silent", "calls"),
    [("", ""), ("main", "up radio0\n"), ("cfg073579", "up radio1\n")],
)
def test_the_watch_restarts_only_the_radio_of_a_silent_access_point(
    tmp_path: Any, silent: str, calls: str
) -> None:
    for name, body in FAKE_ROUTER.items():
        (tmp_path / name).write_text(f"#!/bin/sh\n{body}\n")
        (tmp_path / name).chmod(0o755)
    (tmp_path / "silent").write_text(silent)
    (tmp_path / "calls").write_text("")
    env = {"PATH": f"{tmp_path}:{os.environ['PATH']}", "ROOT": str(tmp_path)}
    command = ws.wake_command().replace("/tmp/ha-wifi-wake", f"{tmp_path}/wake")
    # "wait" only here: on the router the watch goes on by itself
    done = subprocess.run(
        ["sh", "-c", command + " wait"], env=env, check=False, timeout=30
    )
    assert done.returncode == 0
    assert (tmp_path / "calls").read_text() == calls
    assert not list(tmp_path.glob("wake.*"))


def test_reading_an_answer() -> None:
    reply = ws.parse_output(
        "motd\nHA_WP state applied\nHA_WP state none\n"
        "HA_WP radio ENABLED yes\nHA_WP radio DFS yes\nHA_WP ok\nHA_WPX no\n"
    )
    assert (reply.ok, reply.state, reply.on_air) == (True, "applied", True)
    for line in ("radio gone yes", "radio silent yes", "radio ENABLED no", "radio COUNTRY_UPDATE yes"):
        assert ws.parse_output(f"HA_WP {line}\nHA_WP ok").on_air is False
    refused = ws.parse_output("HA_WP error busy\nHA_WP ok\n")
    assert (refused.ok, refused.error) == (False, "busy")
    assert ws.parse_output("").values == {}


# --- simulated routers --------------------------------------------------------------


class SimRouter:
    """The router's side of a change, in memory."""

    def __init__(self, name: str, log: list[tuple[str, str]]) -> None:
        self.name = name
        self.log = log
        self.config: dict[str, Any] = {"main": iface(), "guest": iface(OTHER, "g" * 8)}
        self.live = self.saved = OLD_KEY
        self.new = ""
        self.state = ws.STATE_NONE
        self.down = False
        self.refuse: dict[str, str] = {}  # command -> error
        self.on: dict[str, Callable[[], None]] = {}
        self.radio = "ENABLED yes"
        self.watched = 1  # access points that sent when it was prepared
        self.inputs: list[bytes | None] = []
        self.commands: list[str] = []

    def go_back(self) -> None:
        self.live, self.state = self.saved, ws.STATE_REVERTED

    def answer(self, command: str, data: bytes | None, window: int) -> str:
        kind = {
            ws.probe_command(): "probe",
            ws.apply_command(window): "apply",
            ws.status_command(): "status",
            ws.confirm_command(): "confirm",
            ws.cancel_command(): "cancel",
        }.get(command, "arm")
        self.commands.append(command)
        self.inputs.append(data)
        self.log.append((self.name, kind))
        if self.down:
            raise OpenWrtConnectionError("no answer")
        self.on.get(kind, lambda: None)()
        if kind in self.refuse:
            lines = [f"error {self.refuse[kind]}"]
        else:
            lines = getattr(self, f"_{kind}")(data)
        if self.down:  # it went away before the answer
            raise OpenWrtConnectionError("no answer")
        return "".join(f"HA_WP {line}\n" for line in lines)

    def _probe(self, _data: Any) -> list[str]:
        return [f"state {self.state}", "ok"]

    def _arm(self, data: bytes) -> list[str]:
        ssid, self.new, _end = data.decode().split("\n")
        assert ssid == NET
        self.state = ws.STATE_ARMED
        return [
            f"changes {'no' if self.new == self.saved else 'yes'}",
            f"watched {self.watched if self.radio else 0}",
            "ok",
        ]

    def _apply(self, _data: Any) -> list[str]:
        if self.state != ws.STATE_ARMED:
            return ["error not_armed"]
        self.live, self.state = self.new, ws.STATE_APPLIED
        return ["ok"]

    def _status(self, _data: Any) -> list[str]:
        radio = [f"radio {self.radio}"] if self.radio else []
        if self.state != ws.STATE_APPLIED:
            radio = []
        return [f"state {self.state}", *radio, "ok"]

    def _confirm(self, _data: Any) -> list[str]:
        if self.state == ws.STATE_APPLIED:
            self.saved, self.state = self.new, ws.STATE_CONFIRMED
        return ["ok"] if self.state == ws.STATE_CONFIRMED else ["error not_applied"]

    def _cancel(self, _data: Any) -> list[str]:
        if self.state == ws.STATE_APPLIED:
            self.go_back()
        elif self.state == ws.STATE_ARMED:
            self.state = ws.STATE_NONE
        return ["ok"]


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


def client(mac: str, ssid: str = NET, **more: Any) -> dict[str, Any]:
    return {"mac": mac, "ssid": ssid, "hostname": "", **more}


class World:
    """e1 and e2 have the network, e3 only the one for guests."""

    def __init__(self, env: Any) -> None:
        self.env, self.hass = env, env.hass
        self.log: list[tuple[str, str]] = []
        self.routers = {
            e.entry_id: SimRouter(e.entry_id, self.log) for e in env.entries
        }
        self.routers["e3"].config = {"guest": iface(OTHER, "g" * 8)}
        self.coords = {}
        self.store = Store()
        self.hass.async_create_background_task = lambda coro, _name: (
            self.hass.async_create_task(coro)
        )
        for entry, coord in zip(env.entries, env.coords.values(), strict=True):
            name = entry.entry_id
            entry.state, entry.source = ConfigEntryState.LOADED, "user"
            entry.disabled_by = None
            ssids = [
                s["ssid"] for s in self.routers[name].config.values() if "ssid" in s
            ]
            coord.data.wifi_radios = [
                {"ssid": s, "mode": "ap", "enabled": True} for s in ssids
            ]
            coord.data.clients = []
            coord.last_update_success = True
            coord.async_refresh = AsyncMock()
            api = SimpleNamespace(
                name=name,
                async_read_wireless_secrets=AsyncMock(
                    side_effect=lambda n=name: self.routers[n].config
                ),
            )
            entry.runtime_data = SimpleNamespace(coordinator=coord, api=api)
            self.coords[name] = coord
        self.coords["e1"].data.clients = [client(PHONE, hostname="phone")]
        self.coords["e2"].data.clients = [
            client(TABLET),
            client(TV, OTHER),
        ]
        # no waiting between two looks, but long limits; hurry() ends them
        self.engine = self.new_engine()

    def new_engine(self) -> we.WifiPassword:
        fast = we.Timing(60, 0, 0.002, 60, 0, 0.002, 60)
        return we.WifiPassword(self.hass, store=self.store, timing=fast)

    def hurry(self, **limits: float) -> None:
        self.engine.timing = replace(self.engine.timing, **limits)

    async def command(self, api: Any, command: str, data: bytes | None = None) -> str:
        await asyncio.sleep(0)
        return self.routers[api.name].answer(command, data, self.engine.timing.window)

    async def idle(self) -> None:
        for task in list(self.hass.tasks):
            await task

    async def change(self, *skip: str, password: str = NEW_KEY) -> we.Run:
        self.engine.start(NET, password, skip, ADMIN_ID)
        await self.idle()
        assert self.engine.run is not None
        return self.engine.run

    def states(self) -> dict[str, tuple[str, str | None]]:
        return {r.entry_id: (r.state, r.reason) for r in self.engine.run.routers}

    def kinds(self, name: str) -> list[str]:
        return [kind for who, kind in self.log if who == name]

    def silence(self, *names: str) -> None:
        for entry in self.env.entries:
            if entry.entry_id in names:
                read = entry.runtime_data.api.async_read_wireless_secrets
                read.side_effect = OSError("x")

    def reads(self) -> int:
        """How often a router was asked for its wireless config."""
        return sum(
            e.runtime_data.api.async_read_wireless_secrets.await_count
            for e in self.env.entries
        )

    def keys(self) -> set[tuple[str, str]]:
        return {(r.live, r.saved) for n, r in self.routers.items() if n != "e3"}


@pytest.fixture
async def world(tmp_path: Path) -> AsyncIterator[World]:
    with FakeDisks().patch() as disks:
        env = await start_env(disks, tmp_path, routers=3)
        world = World(env)
        with (
            patch.object(we, "WIFI_PASSWORD_RELEASED", True),
            patch.object(we, "async_wifi_password_command", world.command),
            patch.object(we, "async_track_time_interval") as world.timer,
            patch(
                "homeassistant.components.persistent_notification.async_create"
            ) as world.note,
        ):
            yield world
        await stop_env(env)


UNTOUCHED = {(OLD_KEY, OLD_KEY)}


# --- the run ------------------------------------------------------------------------


async def test_all_routers_take_the_new_password(world: World) -> None:
    run = await world.change()
    assert (run.state, run.reason) == ("done", None)
    assert world.keys() == {(NEW_KEY, NEW_KEY)}
    assert world.states() == {
        "e1": ("saved", None),
        "e2": ("saved", None),
        "e3": ("without", None),
    }
    # the one without the network is asked, never changed
    assert set(world.kinds("e3")) == {"probe", "status"}
    # nothing is applied before every router is prepared, nothing saved before
    # every router was seen twice
    kinds = [kind for _, kind in world.log]
    assert max(i for i, k in enumerate(kinds) if k == "arm") < kinds.index("apply")
    seen = [
        who for who, kind in world.log[: kinds.index("confirm")] if kind == "status"
    ]
    assert all(seen.count(name) >= 2 for name in ("e1", "e2", "e3"))
    assert "2 routers" in world.note.call_args.args[1]


async def test_the_password_is_nowhere_but_in_the_input(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    await world.change()
    secrets = (NEW_KEY, OLD_KEY)
    texts = [
        *world.store.all,
        json.dumps(world.engine.view()),
        repr(world.engine.run),
        str(world.note.call_args),
        caplog.text,
        *(c for r in world.routers.values() for c in r.commands),
    ]
    assert not [s for s in secrets for t in texts if s in t]
    assert NET not in str(world.note.call_args) + caplog.text
    given = [d for r in world.routers.values() for d in r.inputs if d]
    assert given == [f"{NET}\n{NEW_KEY}\n".encode()] * 2


async def test_a_silent_router_stops_it_before_anything_changes(world: World) -> None:
    world.routers["e2"].down = True
    run = await world.change()
    assert (run.state, run.reason) == ("failed", "router_check")
    assert world.states()["e2"] == ("error", "no_answer")
    assert {k for _, k in world.log} == {"probe"}
    assert world.keys() == UNTOUCHED

    run = await world.change("e2")
    assert run.state == "done"
    assert world.states()["e2"][0] == "skipped"
    assert world.routers["e1"].saved == NEW_KEY
    assert "Router e2" in world.note.call_args.args[1]


async def test_only_a_silent_router_can_be_left_out(world: World) -> None:
    run = await world.change("e2")  # it answers: it takes part
    assert run.state == "done" and world.states()["e2"][0] == "saved"
    world.routers["e2"].refuse["probe"] = "unsaved_changes"
    run = await world.change("e2", password="yet-Another-1")
    assert (run.state, world.states()["e2"]) == ("failed", ("error", "unsaved_changes"))


async def test_a_router_that_is_not_loaded(world: World) -> None:
    world.env.entries[1].state = ConfigEntryState.SETUP_RETRY
    run = await world.change()
    assert run.state == "failed" and world.states()["e2"] == ("error", "not_loaded")
    assert (await world.change("e2")).state == "done"


async def test_a_refused_login(world: World) -> None:
    def refuse() -> None:
        raise OpenWrtAuthError("no")

    world.routers["e1"].on["probe"] = refuse
    run = await world.change()
    assert run.state == "failed" and world.states()["e1"] == ("error", "login_refused")


async def test_a_link_between_routers_stops_it(world: World) -> None:
    world.routers["e3"].config["up"] = iface(mode="sta")
    run = await world.change()
    assert (run.state, run.reason) == ("failed", "link")
    assert world.states()["e3"] == ("error", "link")
    assert {k for _, k in world.log} == {"probe"}


async def test_one_router_cannot_be_prepared(world: World) -> None:
    world.routers["e2"].refuse["arm"] = "not_written"
    run = await world.change()
    assert (run.state, run.reason) == ("failed", "router_check")
    assert world.states()["e2"] == ("error", "not_written")
    assert world.routers["e1"].state == ws.STATE_NONE  # tidied up
    assert "apply" not in {k for _, k in world.log}


async def test_the_same_password_changes_nothing(world: World) -> None:
    run = await world.change(password=OLD_KEY)
    assert (run.state, run.reason) == ("failed", "same_password")
    assert "apply" not in {k for _, k in world.log}


async def test_only_one_router_still_has_the_old_one(world: World) -> None:
    world.routers["e1"].live = world.routers["e1"].saved = NEW_KEY
    assert (await world.change()).state == "done"
    assert world.keys() == {(NEW_KEY, NEW_KEY)}


@pytest.mark.parametrize("radio", ["gone yes", "silent yes", "ENABLED no"])
async def test_not_on_air_everywhere_takes_it_back(world: World, radio: str) -> None:
    world.routers["e2"].radio = radio
    world.hurry(verify=0.05)
    run = await world.change()
    assert (run.state, run.reason) == ("reverted", "not_confirmed")
    assert world.keys() == UNTOUCHED
    assert "confirm" not in {k for _, k in world.log}
    assert world.states()["e1"][0] == world.states()["e2"][0] == "old"


async def test_a_radar_channel_is_no_failure(world: World) -> None:
    world.routers["e2"].radio = "DFS yes"
    assert (await world.change()).state == "done"


async def test_a_network_the_night_rest_switched_off(world: World) -> None:
    """It is off on both routers: changed all the same, for the morning."""
    for name in ("e1", "e2"):
        world.routers[name].config["main"]["disabled"] = "1"
        world.routers[name].radio = ""
        for radio in world.coords[name].data.wifi_radios:
            radio["enabled"] = radio["ssid"] != NET
    assert world.engine.networks()[1]["active"] is False
    assert (await world.change()).state == "done"
    assert world.keys() == {(NEW_KEY, NEW_KEY)}


async def test_a_router_behind_a_lost_link_takes_it_back(world: World) -> None:
    """e3 does not have the network but is no longer reachable."""
    far = world.routers["e3"]
    world.routers["e1"].on["apply"] = lambda: setattr(far, "down", True)
    world.hurry(verify=0.05)
    run = await world.change()
    assert run.state == "reverted" and world.keys() == UNTOUCHED
    assert world.states()["e3"] == ("without", "not_confirmed")


async def test_a_router_that_vanishes_goes_back_by_itself(world: World) -> None:
    router = world.routers["e2"]
    router.on["status"] = lambda: setattr(router, "down", True)

    def window_over() -> None:
        router.on.clear()
        router.go_back()
        router.down = False

    world.routers["e1"].on["cancel"] = window_over
    world.hurry(verify=0.05)
    run = await world.change()
    assert run.state == "reverted" and world.keys() == UNTOUCHED


async def test_a_router_that_never_answers_again_is_unclear(world: World) -> None:
    router = world.routers["e2"]
    router.on["status"] = lambda: setattr(router, "down", True)
    world.hurry(window=0, verify=0.05, settle=0.1)
    run = await world.change()
    assert run.state == "mixed"
    assert world.states()["e2"] == ("unclear", "no_answer")
    assert world.states()["e1"][0] == "old"


async def test_the_old_password_does_not_come_back(world: World) -> None:
    router = world.routers["e2"]
    router.radio = "gone no"
    router.on["cancel"] = lambda: setattr(router, "state", ws.STATE_REVERT_FAILED)
    world.hurry(verify=0.05)
    run = await world.change()
    assert run.state == "mixed"
    assert world.states()["e2"] == ("unclear", "revert_failed")


async def test_a_lost_answer_to_apply_is_looked_up(world: World) -> None:
    router = world.routers["e2"]
    lost = OpenWrtConnectionError("lost")

    def once() -> None:
        router.on.clear()
        router._apply(None)
        raise lost

    router.on["apply"] = once
    run = await world.change()
    assert run.state == "done", world.states()
    # asked again it is refused; the state says that it runs
    assert world.kinds("e2").count("apply") == 2


async def test_apply_is_refused_on_one_router(world: World) -> None:
    world.routers["e2"].refuse["apply"] = "not_armed"
    run = await world.change()
    assert run.state == "reverted" and world.keys() == UNTOUCHED


async def test_saving_is_tried_again(world: World) -> None:
    router = world.routers["e2"]
    router.on["confirm"] = lambda: setattr(router, "down", True)
    lost: list[int] = []

    def back() -> None:
        lost.append(1)
        router.on.clear()
        router.down = False

    world.routers["e1"].on["confirm"] = lambda: asyncio.get_running_loop().call_later(
        0.02, back
    )
    assert (await world.change()).state == "done"
    assert lost and world.keys() == {(NEW_KEY, NEW_KEY)}


async def test_one_router_misses_the_save(world: World) -> None:
    router = world.routers["e2"]

    def gone() -> None:
        router.go_back()  # its window ended

    router.on["confirm"] = gone
    run = await world.change()
    assert (run.state, run.reason) == ("mixed", "not_saved")
    assert world.states() == {
        "e1": ("saved", None),
        "e2": ("old", None),
        "e3": ("without", None),
    }
    # doing it again with the same password puts it right
    router.on.clear()
    assert (await world.change()).state == "done"
    assert world.keys() == {(NEW_KEY, NEW_KEY)}


async def test_a_running_repair_is_not_disturbed(world: World) -> None:
    with patch.object(we, "async_manual_action", side_effect=HomeAssistantError):
        run = await world.change()
    assert (run.state, run.reason) == ("failed", "repair_running")
    assert {k for _, k in world.log} == {"probe"}


async def test_a_bug_never_reads_as_unchanged(world: World) -> None:
    with patch.object(world.engine, "_async_verify", side_effect=RuntimeError(NEW_KEY)):
        run = await world.change()
    assert (run.state, run.reason) == ("reverted", "internal")
    with patch.object(world.engine, "_async_store_all", side_effect=RuntimeError):
        run = await world.change()
    # still under way on the routers: refused, or not known
    assert run.state in ("mixed", "failed")


# --- refused requests ----------------------------------------------------------------


async def test_what_is_refused_at_once(world: World) -> None:
    start = world.engine.start
    for args, reason in (
        ((NET, "short", ()), "bad_password"),
        ((NET, "pässwörter", ()), "bad_password"),
        (("nope", NEW_KEY, ()), "not_found"),
        ((NET, NEW_KEY, ("e9",)), "unknown_router"),
    ):
        with pytest.raises(we.WifiPasswordError, match=reason):
            start(*args, ADMIN_ID)
    assert world.engine.run is None and world.log == []
    start(NET, NEW_KEY, (), ADMIN_ID)
    assert we.wifi_password_running(world.hass) is False  # not the one of this HA
    world.hass.data[we.DATA_KEY] = world.engine
    assert we.wifi_password_running(world.hass) is True
    with pytest.raises(we.WifiPasswordError, match="busy"):
        start(NET, NEW_KEY, (), ADMIN_ID)
    with pytest.raises(we.WifiPasswordError, match="busy"):
        await world.engine.async_dismiss()
    await world.idle()
    await world.engine.async_dismiss()
    assert world.engine.view()["run"] is None and world.store.data is None


async def test_not_during_an_update_or_a_channel_change(world: World) -> None:
    from custom_components.openwrt_router import firmware_engine, wifi_tune_engine

    run = SimpleNamespace(run=SimpleNamespace(state="running"))
    with patch.dict(world.hass.data, {firmware_engine.DATA_KEY: run}):
        with pytest.raises(we.WifiPasswordError, match="others_at_work"):
            world.engine.start(NET, NEW_KEY, (), ADMIN_ID)
    tuning = SimpleNamespace(running=True)
    with patch.object(wifi_tune_engine, "async_get_auto_channel", return_value=tuning):
        with pytest.raises(we.WifiPasswordError, match="others_at_work"):
            world.engine.start(NET, NEW_KEY, (), ADMIN_ID)
    assert world.log == []


def test_delivered_released() -> None:
    """Released with the owner's approval; back to False stops everything."""
    assert we.WIFI_PASSWORD_RELEASED is True


async def test_locked_nothing_reaches_a_router(world: World) -> None:
    with patch.object(we, "WIFI_PASSWORD_RELEASED", False):
        with pytest.raises(we.WifiPasswordError, match="not_released"):
            world.engine.start(NET, NEW_KEY, (), ADMIN_ID)
        with pytest.raises(we._StopRun, match="not_released"):
            await world.engine._async_ask("e1", ws.probe_command())
        view = world.engine.view()
    assert view["released"] is False and view["networks"] and world.log == []


# --- networks, missing devices, restart ------------------------------------------------


async def test_the_networks_to_choose_from(world: World) -> None:
    world.coords["e1"].data.wifi_radios.append(
        {"ssid": "link", "mode": "mesh", "enabled": True}
    )
    world.coords["e3"].data.wifi_radios.append({"ssid": "", "mode": "ap"})
    assert world.engine.networks() == [
        {"ssid": OTHER, "routers": 3, "active": True, "devices": 1},
        {"ssid": NET, "routers": 2, "active": True, "devices": 2},
    ]


async def test_which_devices_are_still_missing(world: World) -> None:
    def leave() -> None:
        world.coords["e1"].data.clients = []
        world.coords["e2"].data.clients = [client(TV, OTHER)]

    world.routers["e1"].on["confirm"] = leave
    run = await world.change()
    assert {d.mac: d.back for d in run.devices} == {PHONE: False, TABLET: False}
    assert run.devices[0].name == "phone"
    look = world.timer.call_args.args[1]

    # knocks with the old password, or sits in another network: not back
    world.coords["e2"].data.clients = [
        client(PHONE, unauthorized=True),
        client(TABLET, OTHER),
    ]
    look(None)
    assert not any(d.back for d in run.devices)
    # a router that did not answer its last poll says nothing
    world.coords["e2"].data.clients = [client(PHONE)]
    world.coords["e2"].last_update_success = False
    look(None)
    assert not any(d.back for d in run.devices)
    world.coords["e2"].last_update_success = True
    look(None)
    world.coords["e2"].data.clients = []
    look(None)
    await world.idle()
    assert [d.back for d in run.devices] == [True, False]  # once back stays back
    assert world.store.data["devices"][0]["back"] is True
    world.timer.return_value.assert_not_called()
    world.coords["e1"].data.clients = [client(TABLET)]
    look(None)
    world.timer.return_value.assert_called_once()


async def test_the_list_ends_after_a_week(world: World) -> None:
    await world.change()
    world.timer.return_value.reset_mock()
    world.coords["e1"].data.clients = world.coords["e2"].data.clients = []
    for device in world.engine.run.devices:
        device.back = False
    world.engine.run.finished_at -= we.FOLLOW_S + 60
    world.timer.call_args.args[1](None)
    world.timer.return_value.assert_called_once()


@pytest.mark.parametrize(
    ("phase", "state", "router"),
    [
        ("checking", "interrupted", "ready"),
        ("verifying", "interrupted", "old"),
        ("saving", "mixed", "unclear"),
    ],
)
async def test_a_restart_of_home_assistant(
    world: World, phase: str, state: str, router: str
) -> None:
    await world.change()
    data = world.store.data
    data.update(state="running", phase=phase, finished_at=None)
    data["routers"][0]["state"] = "ready" if phase == "checking" else "changed"
    world.log.clear()
    world.engine = world.new_engine()
    await world.engine.async_load()
    assert world.engine.run.state == state == world.store.data["state"]
    assert world.states()["e1"][0] == router
    assert world.log == []


@pytest.mark.parametrize("data", [None, [], {"routers": [{"x": 1}], "devices": []}])
async def test_a_damaged_store_is_ignored(world: World, data: Any) -> None:
    world.store.data = data
    await world.engine.async_load()
    assert world.engine.view()["run"] is None


@pytest.mark.parametrize(
    "state", ["done", "failed", "reverted", "mixed", "interrupted"]
)
def test_every_end_has_a_message(state: str) -> None:
    run = we.Run(NET, 0, [we.RouterItem("e1", "Attic", we.SAVED)], state=state)
    for german in (True, False):
        title, text = we.notification_text(run, german)
        assert title and text and NET not in text


# --- the channel choice waits --------------------------------------------------------


async def test_the_channel_choice_waits(world: World) -> None:
    from custom_components.openwrt_router import wifi_tune_engine as wte

    world.hass.data[we.DATA_KEY] = world.engine
    world.engine.run = we.Run(NET, 0, [])
    auto = wte.AutoChannel(world.hass, store=Store(), released=lambda: True)
    auto.enabled = True
    record = await auto.async_run("manual")
    assert record["result"] == wte.RESULT_BUSY


# --- SSH ------------------------------------------------------------------------------


def _api(run: AsyncMock) -> OpenWrtAPI:
    api = OpenWrtAPI("192.0.2.1", 80, "root", "x", MagicMock())
    api._asyncssh_run = run
    return api


async def test_the_command_gets_its_input() -> None:
    run = AsyncMock(return_value=(0, "HA_WP ok\n", b""))
    assert await async_wifi_password_command(_api(run), "cmd", b"in") == "HA_WP ok\n"
    assert run.await_args.args == ("cmd",) and run.await_args.kwargs["data"] == b"in"


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        ((255, "", b"Permission denied"), OpenWrtAuthError),
        ((-1, "", b"timeout"), OpenWrtConnectionError),
    ],
)
async def test_no_answer_over_ssh(answer: Any, error: type[Exception]) -> None:
    with pytest.raises(error) as caught:
        await async_wifi_password_command(
            _api(AsyncMock(return_value=answer)), "cmd", NEW_KEY.encode()
        )
    assert NEW_KEY not in str(caught.value)


async def test_standard_input_only_when_there_is_one() -> None:
    api = OpenWrtAPI("192.0.2.1", 80, "root", "x", MagicMock())
    conn = SimpleNamespace(run=AsyncMock())
    api._asyncssh_get_connection = AsyncMock(return_value=conn)
    await api._asyncssh_exec_once("a", None)
    assert "input" not in conn.run.await_args.kwargs
    await api._asyncssh_exec_once("a", None, b"x")
    assert conn.run.await_args.kwargs["input"] == b"x"


# --- the present password ---------------------------------------------------------------


async def test_show_the_present_password(world: World) -> None:
    assert await world.engine.async_current(NET, ADMIN_ID) == {
        "passwords": [{"password": OLD_KEY, "routers": ["Router e1", "Router e2"]}],
        "silent": [],
    }
    assert world.log == []  # read only, no command on a router


async def test_routers_that_disagree_or_are_silent(world: World) -> None:
    world.routers["e2"].config["main"] = iface(key="other-Key-9")
    world.silence("e3")
    answer = await world.engine.async_current(NET, ADMIN_ID)
    assert answer == {
        "passwords": [
            {"password": OLD_KEY, "routers": ["Router e1"]},
            {"password": "other-Key-9", "routers": ["Router e2"]},
        ],
        "silent": ["Router e3"],
    }


async def test_one_that_is_off_does_not_confuse(world: World) -> None:
    off = iface(key="forgotten-1", disabled="1")
    world.routers["e2"].config["main"] = off
    answer = await world.engine.async_current(NET, ADMIN_ID)
    assert [p["password"] for p in answer["passwords"]] == [OLD_KEY]
    # but a change would set it, too: not "the same everywhere"
    assert await world.engine.async_compare(NET, OLD_KEY) == {"same": "some"}
    world.routers["e1"].config = {"r0": {"disabled": "1"}, "m": iface(device="r0")}
    answer = await world.engine.async_current(NET, ADMIN_ID)
    assert len(answer["passwords"]) == 2  # all off: every one counts


async def test_compare_asks_the_routers_once(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    compare = world.engine.async_compare
    assert await compare(NET, NEW_KEY) == {"same": "none"}
    assert await compare(NET, OLD_KEY) == {"same": "all"}
    assert world.reads() == 3  # one per router
    assert OLD_KEY not in repr(world.engine._hashes) + caplog.text
    # after a change the new one is the present one
    await world.change()
    assert world.engine._hashes == {}
    for name in ("e1", "e2"):
        world.routers[name].config["main"] = iface(key=NEW_KEY)
    world.engine.run = None
    assert await compare(NET, OLD_KEY) == {"same": "none"}
    assert await compare(NET, NEW_KEY) == {"same": "all"}


async def test_compare_is_read_again_after_a_while(world: World) -> None:
    await world.engine.async_compare(NET, OLD_KEY)
    with patch.object(we, "COMPARE_S", -1):
        await world.engine.async_compare(NET, OLD_KEY)
    assert world.reads() == 6


async def test_a_silent_router_leaves_it_open(world: World) -> None:
    world.silence("e2")
    assert await world.engine.async_compare(NET, OLD_KEY) == {"same": "some"}


async def test_when_there_is_nothing_to_show(world: World) -> None:
    async def code(ssid: str = NET) -> str:
        with pytest.raises(we.WifiPasswordError) as err:
            await world.engine.async_current(ssid, ADMIN_ID)
        return err.value.reason

    assert await code("nope") == "not_found"
    for name in ("e1", "e2"):
        world.routers[name].config["main"] = iface(encryption="none")
    assert await code() == "no_password"
    for name in ("e1", "e2"):
        world.routers[name].config["main"] = iface(encryption="wpa2")
    assert await code() == "special_security"
    world.silence("e1", "e2", "e3")
    assert await code() == "unreachable"
    reads = world.reads()
    world.engine.run = we.Run(NET, 0.0, [])
    assert await code() == "busy"
    world.engine.run = None
    with patch.object(we, "WIFI_PASSWORD_RELEASED", False):
        assert await code() == "not_released"
    assert world.reads() == reads


async def test_showing_is_audited_without_the_password(
    world: World, client_of: Any
) -> None:
    admin = await client_of(ADMIN_ID)
    with patch(
        "custom_components.openwrt_router.guest_wifi.async_audit", AsyncMock()
    ) as audit:
        answer = await admin.post(f"{wv.URL}/current", json={"ssid": NET})
    assert answer.status == 200 and answer.headers["Cache-Control"] == "no-store"
    assert (await answer.json())["passwords"][0]["password"] == OLD_KEY
    audit.assert_awaited_once_with(
        world.hass, "wifi_password.shown", ADMIN_ID, {}, "wifi_password"
    )
    answer = await admin.post(
        f"{wv.URL}/compare", json={"ssid": NET, "password": OLD_KEY}
    )
    assert await answer.json() == {"same": "all"}
    for path in ("current", "compare"):
        assert (await admin.post(f"{wv.URL}/{path}", json={})).status == 400


async def test_the_audit_log_takes_the_entry(world: World) -> None:
    from custom_components.openwrt_router import guest_wifi

    with patch.object(guest_wifi, "_LOGGER") as log:
        await world.engine.async_current(NET, ADMIN_ID)
    log.warning.assert_not_called()


# --- routes ---------------------------------------------------------------------------


@pytest.fixture
async def client_of(world: World) -> AsyncIterator[Callable[[str | None], Any]]:
    world.hass.data[we.DATA_KEY] = world.engine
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
        for view in (
            wv.WifiPasswordStateView(),
            wv.WifiPasswordChangeView(),
            wv.WifiPasswordDismissView(),
            wv.WifiPasswordCurrentView(),
            wv.WifiPasswordCompareView(),
        ):
            view.register(world.hass, app, app.router)
        found = TestClient(TestServer(app))
        await found.start_server()
        clients.append(found)
        return found

    yield make
    for found in clients:
        await found.close()


async def test_the_routes(world: World, client_of: Any) -> None:
    admin = await client_of(ADMIN_ID)
    body = {"ssid": NET, "password": NEW_KEY}
    answer = await admin.post(f"{wv.URL}/change", json=body)
    assert answer.status == 200 and answer.headers["Cache-Control"] == "no-store"
    assert (await answer.json())["run"]["ssid"] == NET
    await world.idle()
    answer = await admin.get(wv.URL)
    text = await answer.text()
    assert json.loads(text)["run"]["state"] == "done"
    assert NEW_KEY not in text and OLD_KEY not in text
    answer = await admin.post(f"{wv.URL}/dismiss", json={})
    assert (await answer.json())["run"] is None


async def test_a_refusal_has_a_code_and_no_password(
    world: World, client_of: Any
) -> None:
    admin = await client_of(ADMIN_ID)
    answer = await admin.post(
        f"{wv.URL}/change", json={"ssid": NET, "password": "kurz-ü-Secret"}
    )
    assert answer.status == 409
    assert (await answer.json())["code"] == "bad_password"
    assert "Secret" not in await answer.text()


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"ssid": NET},
        {"ssid": "", "password": NEW_KEY},
        {"ssid": "x" * 33, "password": NEW_KEY},
        {"ssid": NET, "password": 12345678},
        {"ssid": NET, "password": "p" * 129},
        {"ssid": NET, "password": NEW_KEY, "skip": "e1"},
        {"ssid": NET, "password": NEW_KEY, "skip": [1]},
        {"ssid": NET, "password": NEW_KEY, "more": 1},
    ],
)
async def test_a_bad_request(world: World, client_of: Any, body: Any) -> None:
    answer = await (await client_of(ADMIN_ID)).post(f"{wv.URL}/change", json=body)
    assert answer.status == 400 and NEW_KEY not in await answer.text()
    assert world.log == []


async def test_only_administrators(world: World, client_of: Any) -> None:
    body = {"ssid": NET, "password": NEW_KEY}
    for user, status in ((USER_ID, 403), (None, 401)):
        other = await client_of(user)
        assert (await other.get(wv.URL)).status == status
        assert (await other.post(f"{wv.URL}/change", json=body)).status == status
        assert (await other.post(f"{wv.URL}/dismiss", json={})).status == status
        for path, data in (("current", {"ssid": NET}), ("compare", body)):
            answer = await other.post(f"{wv.URL}/{path}", json=data)
            assert answer.status == status and OLD_KEY not in await answer.text()
    assert world.reads() == 0
    assert world.log == [] and world.engine.run is None


async def test_no_routes_without_the_integration(world: World, client_of: Any) -> None:
    admin = await client_of(ADMIN_ID)
    with patch.dict(world.hass.data, {_PANEL_VIEW_DISABLED_KEY: True}):
        assert (await admin.get(wv.URL)).status == 410


# --- Q3: rights, double taps, time limits, a save that fails half way -------------------


@pytest.mark.parametrize("answer", ["not_root", "no_tools", "unsaved_changes"])
async def test_a_router_that_may_not_ends_it_before_anything_changes(
    world: World, answer: str
) -> None:
    world.routers["e2"].refuse["probe"] = answer
    run = await world.change()
    assert (run.state, run.reason) == ("failed", "router_check")
    assert world.states()["e2"] == ("error", answer)
    assert {kind for _, kind in world.log} == {"probe"}
    assert world.keys() == UNTOUCHED


async def test_a_double_tap_changes_once(world: World) -> None:
    world.engine.start(NET, NEW_KEY, (), ADMIN_ID)
    with pytest.raises(we.WifiPasswordError, match="busy"):
        world.engine.start(NET, NEW_KEY, (), ADMIN_ID)
    with pytest.raises(we.WifiPasswordError, match="busy"):
        world.engine.start(NET, "another-Secret-1", (), ADMIN_ID)
    await world.idle()
    assert world.engine.run.state == "done"
    assert world.keys() == {(NEW_KEY, NEW_KEY)}
    for name in ("e1", "e2"):
        kinds = world.kinds(name)
        assert [kinds.count(k) for k in ("arm", "apply", "confirm")] == [1, 1, 1]


def test_the_router_waits_four_minutes_and_home_assistant_less() -> None:
    timing = we.Timing()
    assert (ws.WINDOW_S, timing.window) == (240, 240)
    # Home Assistant decides first, so saving never races the router
    assert timing.verify < timing.window - timing.save_margin < timing.window
    assert 'while [ "$n" -lt 240 ]' in ws.apply_command()
    assert ws.apply_command() == ws.apply_command(timing.window)


async def test_without_a_confirmation_it_is_taken_back_and_never_saved(
    world: World,
) -> None:
    world.routers["e2"].radio = "gone no"  # never sends with the new password
    world.hurry(verify=0.05)
    run = await world.change()
    assert (run.state, run.reason) == ("reverted", "not_confirmed")
    for name in ("e1", "e2"):
        kinds = world.kinds(name)
        assert "confirm" not in kinds and kinds.count("apply") == 1
        assert kinds.index("cancel") > kinds.index("apply")
    assert world.keys() == UNTOUCHED
    assert "old one is active" in world.note.call_args.args[1]


async def test_an_apply_nobody_heard_of_is_taken_back_and_looked_up(
    world: World,
) -> None:
    """Every answer to "apply" and to the question after it is lost."""
    router = world.routers["e2"]

    def lost() -> None:
        router._apply(None)
        router.down = True

    router.on["apply"] = lost
    world.routers["e1"].on["cancel"] = lambda: (
        router.on.clear(),
        setattr(router, "down", False),
    )
    world.hurry(retry=0.001)
    run = await world.change()
    assert run.state == "reverted", world.states()
    assert world.states()["e2"][0] == "old" and world.keys() == UNTOUCHED
    kinds = world.kinds("e2")
    assert "confirm" not in kinds and "cancel" in kinds


async def test_a_mixed_end_is_told_per_router(world: World) -> None:
    router = world.routers["e2"]
    router.on["confirm"] = router.go_back  # its window ended
    kept: list[tuple[str, bool]] = []

    def record(_hass: Any, entry_id: str, *_a: Any, ok: bool = True, **_k: Any) -> None:
        kept.append((entry_id, ok))

    with patch(
        "custom_components.openwrt_router.change_log.async_record_change", record
    ):
        run = await world.change()
    assert (run.state, run.reason) == ("mixed", "not_saved")
    assert world.states() == {
        "e1": ("saved", None),
        "e2": ("old", None),
        "e3": ("without", None),
    }
    # the list of changes: the router with the new password has it, the other not
    assert sorted(kept) == [("e1", True), ("e2", False)]
    # nothing is done again by itself, and the message does not say "done"
    kinds = [kind for _, kind in world.log]
    assert (kinds.count("arm"), kinds.count("apply")) == (2, 2)
    assert "repeat" in world.note.call_args.args[1]
    assert world.store.data["state"] == "mixed"
