"""Port forwards made, changed and removed in the panel (port_edit.py).

The router is simulated and keeps what the shell commands write; what they do
on real OpenWrt is tested by scripts/openwrt_vm_remote_test.py. Names and
addresses are invented.
"""

from __future__ import annotations

import itertools
import json
import re
import shlex
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from core_testkit import ADMIN_ID, USER_ID
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.http import KEY_HASS
from test_port_openings import DEFAULTS, LAN, WAN, forward, rule, uci
from test_remote_access import (  # noqa: F401 - the fixture is used by itself
    MemoryStore,
    Router,
    World,
    answering,
    poll,
)

from custom_components.openwrt_router import change_log as cl
from custom_components.openwrt_router import port_assist as pa
from custom_components.openwrt_router import port_edit as pe
from custom_components.openwrt_router import port_openings_views as views
from custom_components.openwrt_router import remote_ports as rp
from custom_components.openwrt_router import remote_shell
from custom_components.openwrt_router import remote_timer as rt
from custom_components.openwrt_router.api import OpenWrtTimeoutError

MAC = "02:00:00:00:00:20"
EDIT = re.compile(r"uci (?:-q )?(set|add_list|delete) ('(?:[^']|'\"'\"')*'|[^\s;)}]+)")


class Shell(Router):
    """Runs the ``uci`` commands of a firewall edit on its settings."""

    timeout = False

    async def shell(self, command: str, **kwargs: Any) -> tuple[int, str, bytes]:
        if "uci commit firewall" not in command:
            return 1, "", b""
        self.commands.append(command)
        if self.shell_rc:
            return self.shell_rc, "", b""
        edits = command.split("|| exit 1; { ", 1)[1].split("uci commit")[0]
        for verb, quoted in EDIT.findall(edits):
            [word] = shlex.split(quoted)
            path, _, value = word.partition("=")
            _, section, *option = path.split(".")
            if verb == "delete" and not option:
                del self.firewall[section]
            elif verb == "delete":
                self.firewall[section].pop(option[0], None)
            elif not option:
                self.firewall[section] = {".type": value, ".index": len(self.firewall)}
            elif verb == "add_list":
                self.firewall[section].setdefault(option[0], []).append(value)
            else:
                self.firewall[section][option[0]] = value
        if self.timeout:
            raise OpenWrtTimeoutError("no answer")
        return 0, "", b""


@pytest.fixture(autouse=True)
def quiet() -> Any:
    with (
        patch.object(pe, "Store", MemoryStore),
        patch.object(pe, "_answers", AsyncMock(return_value=True)),
        patch.object(rt.RemoteTimers, "attached", return_value=True),
        patch.object(
            views,
            "_devices",
            return_value={"192.168.1.20": {"mac": MAC, "hostname": "kiste"}},
        ),
        patch.object(
            pe,
            "_devices",
            return_value={"192.168.1.20": {"mac": MAC, "hostname": "kiste"}},
        ),
        patch.object(pe, "_gateways", lambda loaded: loaded),
    ):
        yield


async def make(*forwards: Any, option: bool = True) -> World:
    world = World(Shell(*forwards), poll(), port_switches=option)
    world.entry.state = ConfigEntryState.LOADED
    world.hass.config = SimpleNamespace(
        components=set(),
        api=SimpleNamespace(local_ip="192.168.1.20", port=8123, use_ssl=False),
    )
    await world.setup()
    return world


async def ask(
    world: World, action: str | None, *, admin: bool = True, **body: Any
) -> tuple[int, dict[str, Any]]:
    user = SimpleNamespace(id=ADMIN_ID if admin else USER_ID, is_admin=admin)
    request = MagicMock()
    request.app = {KEY_HASS: world.hass}
    request.get = {KEY_HASS_USER: user}.get
    if action is None:
        answer = await pe.OpenWrtPortEditView().get(request)
    else:
        request.json = AsyncMock(
            return_value={"action": action, "router": "gw", **body}
        )
        answer = await pe.OpenWrtPortEditView().post(request)
    return answer.status, json.loads(answer.body)


def wish(
    outside: Any = "8123", *protocols: str, inside: Any = None, **extra: Any
) -> dict[str, Any]:
    part = {"protocols": list(protocols or ("tcp",)), "outside": outside}
    if inside:
        part["inside"] = inside
    return {"name": "Zuhause", "ip": "192.168.1.20", "parts": [part], **extra}


def added(world: World) -> dict[str, dict[str, Any]]:
    return {k: v for k, v in world.router.firewall.items() if k.startswith("ha_port_")}


async def test_a_forward_is_made_and_can_be_switched() -> None:
    world = await make()
    status, body = await ask(world, "create", **wish("8443", "tcp", inside="8123"))
    assert status == 200
    [(section, values)] = added(world).items()
    assert section == f"{body['group']}_0"
    assert {k: v for k, v in values.items() if k[0] != "."} == {
        "name": "Zuhause",
        "src": "wan",
        "dest": "lan",
        "target": "DNAT",
        "family": "ipv4",
        "proto": ["tcp"],
        "src_dport": "8443",
        "dest_ip": "192.168.1.20",
        "dest_port": "8123",
    }
    [row] = pe.async_get_ports(world.hass, "gw").panel_rows()
    assert row["enabled"] is True
    assert row["group"] == body["group"]
    assert row["form"] == {
        "ip": "192.168.1.20",
        "protocols": ["tcp"],
        "outside": "8443",
        "inside": "8123",
        "source": "",
    }


async def test_several_ports_are_one_group_made_and_removed_together() -> None:
    world = await make()
    parts = [
        {"protocols": ["udp"], "outside": "9987"},
        {"protocols": ["tcp"], "outside": "30033"},
    ]
    body = {"name": "Sprache", "ip": "192.168.1.20", "parts": parts}
    assert (await ask(world, "create", **body))[0] == 200
    assert len(world.router.commands) == 1
    names = [v["name"] for v in added(world).values()]
    assert names == ["Sprache 9987 UDP", "Sprache 30033 TCP"]
    status, _ = await ask(world, "remove", sections=list(added(world)), name="Sprache")
    assert (status, added(world)) == (200, {})
    info = (await ask(world, None))[1]
    [kept] = info["routers"][0]["removed"]
    assert kept["name"] == "Sprache"
    assert (await ask(world, "restore", id=kept["id"]))[0] == 200
    assert [v["name"] for v in added(world).values()] == names
    assert (await ask(world, None))[1]["routers"][0]["removed"] == []


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"name": ""}, "invalid_name"),
        ({"name": "a'b"}, "invalid_name"),
        ({"name": "a\nb`c"}, "invalid_name"),
        ({"ip": "10.9.9.9"}, "not_at_home"),
        ({"ip": "192.168.1.255"}, "not_at_home"),
        ({"ip": "192.168.1.1"}, "is_the_router"),
        ({"ip": "8.8.4.4"}, "is_the_router"),
        ({"ip": "fd00::1"}, "invalid_address"),
        ({"parts": []}, "invalid_request"),
        (wish("0"), "invalid_ports"),
        (wish("70000"), "invalid_ports"),
        (wish("80; reboot"), "invalid_ports"),
        (wish("1-65535"), "too_many_ports"),
        (wish("80-90", inside="8080"), "ports_do_not_match"),
        (wish("80", "icmp"), "invalid_request"),
        ({"source": "0.0.0.0/0"}, "invalid_source"),
        ({"source": "irgendwo"}, "invalid_source"),
        ({"hours": 0}, "invalid_request"),
        ({"hours": True}, "invalid_request"),
        ({"hours": 169}, "invalid_request"),
        ({"enabled": "1"}, "invalid_request"),
    ],
)
async def test_odd_requests_never_reach_the_router(
    change: dict[str, Any], code: str
) -> None:
    world = await make()
    status, body = await ask(world, "create", **{**wish(), **change})
    assert (status, body["code"]) == (pe._ERRORS[code], code)
    assert world.router.commands == []


async def test_only_administrators_and_only_with_the_option() -> None:
    world = await make()
    assert (await ask(world, "create", admin=False, **wish()))[0] == 403
    assert (await ask(world, None, admin=False))[0] == 403
    world = await make(option=False)
    for action, body in (
        ("create", wish()),
        ("change", {**wish(), "section": "x"}),
        ("remove", {"sections": ["x"]}),
        ("restore", {"id": "x"}),
    ):
        assert (await ask(world, action, **body))[1]["code"] == "not_allowed"
    assert (await ask(world, "check", **wish()))[0] == 200
    assert world.router.commands == []


async def test_a_port_belongs_to_one() -> None:
    used = forward(name="Seite", src_dport="8123", enabled="0")
    world = await make(used, rule("Tunnel", "udp", dest_port="51820"))
    status, body = await ask(world, "check", **wish())
    assert status == 200
    assert body["conflicts"] == [
        {"name": "Seite", "origin": "redirect", "enabled": False, "ports": "8123"}
    ]
    assert body["free_port"] == 8124
    assert (await ask(world, "create", **wish()))[1]["code"] == "port_taken"
    # the router's own VPN must not lose its port; the other protocol is free
    assert (await ask(world, "create", **wish("51820", "udp")))[1]["code"] == (
        "port_taken"
    )
    assert (await ask(world, "create", **wish("51820", "tcp")))[0] == 200


async def test_the_check_says_what_else_matters() -> None:
    world = await make()
    status, body = await ask(world, "check", **wish())
    assert status == 200
    assert body == {
        "conflicts": [],
        "free_port": None,
        "fixed_address": {"state": "unknown", "ip": None},
        "answers": True,
        "upstream": "none",
        "wan_ip": "8.8.4.4",
    }
    engine = SimpleNamespace(
        async_fixed_address=AsyncMock(
            return_value={"state": "changes", "ip": "192.168.1.20"}
        )
    )
    name = "custom_components.openwrt_router.dhcp_engine"
    with patch.dict("sys.modules", {name: engine}):
        _, body = await ask(world, "check", **wish("5000", "udp"))
    assert body["fixed_address"] == {"state": "changes", "ip": "192.168.1.20"}
    assert body["answers"] is None
    assert world.router.commands == []


async def test_a_limited_time_is_stored_before_anything_opens() -> None:
    world = await make()
    order: list[str] = []
    timers = rt.async_timers(world.hass)
    plain_set, plain_shell = timers.async_set_end, world.router.shell

    async def set_end(uid: str, seconds: float) -> None:
        order.append(f"end {seconds}")
        await plain_set(uid, seconds)

    async def shell(command: str, **kwargs: Any) -> Any:
        if "commit" in command:
            order.append("open")
        return await plain_shell(command, **kwargs)

    world.entry.runtime_data.api._asyncssh_run = shell
    with patch.object(timers, "async_set_end", set_end):
        assert (await ask(world, "create", **wish(hours=4)))[0] == 200
    assert order == ["end 14400", "open"]
    [row] = pe.async_get_ports(world.hass, "gw").panel_rows()
    assert row["open_until"] is not None


@pytest.mark.parametrize(
    ("rc", "code"),
    [
        (1, "not_confirmed"),
        (9, "unsaved_changes"),
        (13, "firewall_trial"),
        (-2, "unreachable"),
    ],
)
async def test_a_refusal_leaves_nothing_behind(rc: int, code: str) -> None:
    world = await make(forward())
    world.router.shell_rc = rc
    assert (await ask(world, "create", **wish(hours=1)))[1]["code"] == code
    assert rt.async_timers(world.hass)._until == {}
    [section] = [
        k for k, v in world.router.firewall.items() if v[".type"] == "redirect"
    ]
    assert (await ask(world, "remove", sections=[section]))[1]["code"] == code
    kept = (await ask(world, None))[1]["routers"][0]["removed"]
    # without an answer it may be gone: the copy stays
    assert len(kept) == (1 if rc < 0 else 0)


async def test_nobody_writes_into_a_firewall_trial() -> None:
    """The firewall module goes back by itself only if its file is untouched."""
    world = await make(forward())
    run = SimpleNamespace(state="running", routers=[SimpleNamespace(entry_id="gw")])
    world.hass.data["openwrt_router_firewall"] = SimpleNamespace(run=run)
    before = json.dumps(world.router.firewall)
    assert (await ask(world, "create", **wish()))[1]["code"] == "firewall_trial"
    controller = pe.async_get_ports(world.hass, "gw")
    [key] = controller.rows
    with pytest.raises(HomeAssistantError) as err:
        await controller.async_set(key, False, None)
    assert err.value.translation_key == "firewall_trial"
    assert json.dumps(world.router.firewall) == before
    run.routers[0].entry_id = "another"
    assert (await ask(world, "create", **wish()))[0] == 200


async def test_no_answer_but_done_is_done() -> None:
    world = await make()
    world.router.timeout = True
    assert (await ask(world, "create", **wish(hours=1)))[0] == 200
    assert len(rt.async_timers(world.hass)._until) == 1


async def test_changing_keeps_the_rest_and_the_end() -> None:
    world = await make(forward(reflection="0", enabled="1"))
    controller = pe.async_get_ports(world.hass, "gw")
    [(key, row)] = controller.rows.items()
    timers = rt.async_timers(world.hass)
    await timers.async_set_end(pe._port_uid(world.entry, key), 3600)
    body = {**wish("40001", "udp", source="203.0.113.7"), "section": row["section"]}
    assert (await ask(world, "change", **body))[0] == 200
    values = world.router.firewall[row["section"]]
    assert values["reflection"] == "0"
    assert (values["name"], values["proto"], values["src_dport"]) == (
        "Zuhause",
        ["udp"],
        "40001",
    )
    assert values["src_ip"] == "203.0.113.7"
    [new] = controller.rows
    assert list(timers._until) == [pe._port_uid(world.entry, new)]


async def test_a_change_never_loses_a_condition() -> None:
    world = await make(forward(src_mac=MAC))
    [row] = pe.async_get_ports(world.hass, "gw").panel_rows()
    assert row["form"] is None
    body = {**wish(), "section": row["section"]}
    assert (await ask(world, "change", **body))[1]["code"] == "too_special"
    assert world.router.commands == []


async def test_only_port_forwards_can_be_removed() -> None:
    world = await make(rule("Sperre", "tcp", target="DROP", dest_port="22"))
    for section, values in world.router.firewall.items():
        assert (await ask(world, "remove", sections=[section]))[1]["code"] == "gone", (
            values
        )
    several = ["cfg00", "cfg01"]
    assert (await ask(world, "remove", sections=several))[1]["code"] == (
        "invalid_request"
    )
    assert world.router.commands == []


async def test_what_comes_back_has_every_setting() -> None:
    before = forward(src_mac=MAC, limit="10/sec", enabled="0")
    world = await make(before)
    [row] = pe.async_get_ports(world.hass, "gw").panel_rows()
    assert (await ask(world, "remove", sections=[row["section"]]))[0] == 200
    [item] = (await ask(world, None))[1]["routers"][0]["removed"]
    assert item["name"] == "Beispiel"
    assert (await ask(world, "restore", id=item["id"]))[0] == 200
    [values] = added(world).values()
    assert {k: v for k, v in values.items() if k[0] != "."} == before[1]


async def test_what_comes_back_does_not_take_a_port_away() -> None:
    world = await make(forward())
    [row] = pe.async_get_ports(world.hass, "gw").panel_rows()
    await ask(world, "remove", sections=[row["section"]])
    await ask(world, "create", **wish("40000"))
    [item] = (await ask(world, None))[1]["routers"][0]["removed"]
    assert (await ask(world, "restore", id=item["id"]))[1]["code"] == "port_taken"


@pytest.mark.parametrize("over", [False, True])
async def test_what_comes_back_keeps_its_end(over: bool) -> None:
    world = await make()
    assert (await ask(world, "create", **wish(hours=4)))[0] == 200
    timers = rt.async_timers(world.hass)
    [(uid, until)] = timers._until.items()
    [section] = added(world)
    assert (await ask(world, "remove", sections=[section]))[0] == 200
    assert timers._until == {}
    [item] = (await ask(world, None))[1]["routers"][0]["removed"]
    now = until + 5 if over else until - 4 * 3600
    with patch.object(pe, "time", SimpleNamespace(time=lambda: now)):
        assert (await ask(world, "restore", id=item["id"]))[0] == 200
    [values] = added(world).values()
    if over:
        assert values["enabled"] == "0"
        assert timers._until == {}
    else:
        assert values.get("enabled", "1") == "1"
        assert timers._until[uid] == pytest.approx(until, abs=5)


async def test_what_the_assistant_gets() -> None:
    world = await make()
    _, info = await ask(world, None)
    assert info["home_assistant"] == {
        "ip": "192.168.1.20",
        "port": 8123,
        "https": False,
        "cloud": False,
    }
    assert [(d["ip"], d["hostname"]) for d in info["devices"]] == [
        ("192.168.1.20", "kiste")
    ]
    assert (info["routers"][0]["allowed"], info["routers"][0]["vpn"]) == (True, False)
    with patch.object(pe, "get_url", return_value="https://beispiel.ui.nabu.casa"):
        _, info = await ask(world, None)
    assert info["home_assistant"]["cloud"] is True


async def test_allowing_starts_the_switches_without_loading_again() -> None:
    """Loading the entry again would take the open panel away for a moment."""
    world = await make(forward(name="Web"), option=False)
    assert not world.made

    def update(entry: Any, *, options: dict[str, Any]) -> None:
        entry.options = options

    world.hass.config_entries.async_update_entry = update
    world.hass.config_entries.async_reload = AsyncMock()
    with patch.object(rp, "async_track_time_interval", return_value=lambda: None):
        assert (await ask(world, "allow"))[0] == 200
    assert world.entry.options["port_switches"] is True
    key = next(iter(rp.async_get_ports(world.hass, "gw").rows))
    assert {e.unique_id for e in world.made} == {
        "gw_remote_ports_status",
        f"gw_remote_port_{key}",
    }
    world.hass.config_entries.async_reload.assert_not_called()
    world.hass.config_entries.async_schedule_reload.assert_not_called()

    assert (await ask(world, "allow"))[0] == 200
    assert len(world.made) == 2


def test_the_zone_of_a_device() -> None:
    iot = {
        "interface": "iot",
        "l3_device": "br-iot",
        "ipv4-address": [{"address": "192.168.7.1", "mask": 24}],
    }
    config = uci(
        *DEFAULTS, ("zone", {"name": "smart", "network": ["iot"], "input": "REJECT"})
    )
    home = pa.home_of(config, [LAN, iot, WAN])
    assert pa.zone_of(home, "192.168.7.5") == "smart"
    assert pa.zone_of(home, "192.168.1.5") == "lan"
    with pytest.raises(pa.PortEditError, match="no_internet_zone"):
        pa.home_of({}, [LAN])


def test_commands_refuse_odd_values() -> None:
    values = {"name": "Test", "target": "DNAT"}
    for sections in (
        {},
        {"a;b": ("redirect", values)},
        {"@redirect[0]": ("redirect", values)},
        {"x": ("zone", values)},
        {"x": ("redirect", {"name": "a\nb"})},
        {"x": ("redirect", {"na me": "a"})},
    ):
        with pytest.raises(ValueError):
            remote_shell.add_forwards_command(sections)
    with pytest.raises(ValueError):
        remote_shell.remove_forwards_command({"@rule[0]": {}, "@rule[1]": {}})
    command = remote_shell.add_forwards_command(
        {"x": ("redirect", {"name": "$(reboot)"})}
    )
    assert "'firewall.x.name=$(reboot)'" in command


# --- the list of changes ---------------------------------------------------------------


async def make_listed(*forwards: Any) -> tuple[World, cl.ChangeLog]:
    """A router whose writes go to the list of changes."""
    world = await make(*forwards)
    world.hass.config_entries.async_get_entry = lambda _id: world.entry
    world.entry.domain = cl.DOMAIN
    world.hass.auth.async_get_user = AsyncMock(return_value=None)
    clock = itertools.count(1_000_000, 1000)  # never "just written"
    log = cl.ChangeLog(world.hass, store=MemoryStore(), clock=lambda: next(clock))
    world.hass.data[cl.DATA_KEY] = log
    pe.async_register_port_undo(world.hass)
    return world, log


async def take_back(log: cl.ChangeLog, row: dict[str, Any]) -> None:
    await log.async_undo(row["id"], Context(user_id=ADMIN_ID), confirmed=True)


def status(rows: list[dict[str, Any]]) -> list[str]:
    return [r["status"] for r in rows]


async def test_a_new_forward_can_be_taken_back_and_made_again() -> None:
    world, log = await make_listed()
    parts = [
        {"protocols": ["udp"], "outside": "9987"},
        {"protocols": ["tcp"], "outside": "30033"},
    ]
    wanted = {"name": "Sprache", "ip": "192.168.1.20", "parts": parts}
    assert (await ask(world, "create", **wanted))[0] == 200
    made = added(world)
    [row] = await log.async_rows()
    assert (row["kind"], row["name"], row["status"]) == (
        "port.rule",
        "Sprache",
        "undoable",
    )
    assert (row["confirm"], row["before"], len(row["after"])) == (True, None, 2)

    await take_back(log, row)
    assert added(world) == {}
    rows = await log.async_rows()
    assert status(rows) == ["undoable", "back"]
    assert (await ask(world, None))[1]["routers"][0]["removed"][0]["name"] == "Sprache"

    await take_back(log, rows[0])
    assert added(world).keys() == made.keys()
    assert (await ask(world, None))[1]["routers"][0]["removed"] == []


async def test_deleting_can_be_taken_back_in_either_place() -> None:
    world, log = await make_listed()
    await ask(world, "create", **wish())
    await ask(world, "remove", sections=list(added(world)))
    [row, _] = await log.async_rows()
    assert (row["after"], row["status"]) == (None, "undoable")
    [kept] = (await ask(world, None))[1]["routers"][0]["removed"]
    assert (await ask(world, "restore", id=kept["id"]))[0] == 200
    assert "back" in status(await log.async_rows())
    with pytest.raises(cl.ChangeError):
        await take_back(log, row)
    assert len(added(world)) == 1


async def test_one_made_on_the_router_comes_back_from_the_list() -> None:
    world, log = await make_listed(forward(src_dport="8080", enabled="0"))
    [section] = [k for k, v in world.router.firewall.items() if v.get("dest_ip")]
    assert (await ask(world, "remove", sections=[section]))[0] == 200
    [row] = await log.async_rows()
    await take_back(log, row)
    [values] = added(world).values()
    assert (values["src_dport"], values["enabled"]) == ("8080", "0")
    assert "back" in status(await log.async_rows())


async def test_a_change_goes_back_to_the_old_settings() -> None:
    world, log = await make_listed()
    await ask(world, "create", **wish("8443", "tcp", inside="8123"))
    [section] = added(world)
    old = dict(added(world)[section])
    body = wish("8444", "tcp", "udp")
    assert (await ask(world, "change", section=section, **body))[0] == 200
    [row, first] = await log.async_rows()
    assert (row["status"], first["status"]) == ("undoable", "superseded")
    await take_back(log, row)
    now = added(world)[section]
    assert {k: now.get(k) for k in pe._CHANGED} == {k: old.get(k) for k in pe._CHANGED}
    # the one before is next in line
    await take_back(log, (await log.async_rows())[-1])
    assert added(world) == {}


async def test_what_was_changed_on_the_router_meanwhile_stays() -> None:
    world, log = await make_listed()
    await ask(world, "create", **wish())
    [section] = added(world)
    await ask(world, "change", section=section, **wish("8200"))
    [row, _] = await log.async_rows()
    world.router.firewall[section]["dest_ip"] = "192.168.1.30"
    with pytest.raises(cl.ChangeError, match="is_changed"):
        await take_back(log, row)
    assert added(world)[section]["src_dport"] == "8200"


async def test_switching_a_new_forward_does_not_end_its_way_back() -> None:
    world, log = await make_listed()
    await ask(world, "create", **wish())
    [section] = added(world)
    world.router.firewall[section]["enabled"] = "0"
    await pe.async_get_ports(world.hass, "gw").async_edit(AsyncMock(return_value=0))
    assert status(await log.async_rows()) == ["undoable"]


async def test_a_refused_way_back_says_why() -> None:
    world, log = await make_listed()
    await ask(world, "create", **wish())
    await ask(world, "remove", sections=list(added(world)))
    [row, _] = await log.async_rows()
    await ask(world, "create", **wish())  # the same port again
    with pytest.raises(cl.ChangeError, match="port_taken"):
        await take_back(log, row)


@pytest.mark.parametrize(
    ("reserved", "state"), [("192.168.1.20", "fixed"), ("192.168.1.77", "other")]
)
async def test_a_reservation_counts_only_for_the_chosen_address(
    reserved: str, state: str
) -> None:
    world = await make()
    found = AsyncMock(return_value={"state": "fixed", "ip": reserved})
    with patch(
        "custom_components.openwrt_router.dhcp_engine.async_fixed_address", found
    ):
        body = (await ask(world, "check", **wish()))[1]
    assert body["fixed_address"] == {"state": state, "ip": reserved}
