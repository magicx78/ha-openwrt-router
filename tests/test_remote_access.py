"""Remote access: state and switches of WireGuard, DDNS and port forwards.

The router is a small rpcd model behind the real ``OpenWrtAPI``; it keeps what
is written. Names and addresses are invented.
"""

from __future__ import annotations

import asyncio
import copy
import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from core_testkit import (
    ADMIN_ID,
    USER_ID,
    FakeCoordinator,
    FakeEntry,
    MemoryStore,
    add_users,
    make_hass,
)
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from test_port_openings import DEFAULTS, LAN, WAN, forward, rule, uci

from custom_components.openwrt_router import api as api_module
from custom_components.openwrt_router import change_log as cl
from custom_components.openwrt_router import port_openings as po
from custom_components.openwrt_router import remote_entities as re_
from custom_components.openwrt_router import remote_model as rm
from custom_components.openwrt_router import remote_peers as rpe
from custom_components.openwrt_router import remote_ports as rp
from custom_components.openwrt_router import remote_shell
from custom_components.openwrt_router import remote_timer as rt
from custom_components.openwrt_router import vpn_status as vs
from custom_components.openwrt_router.api import (
    OpenWrtAPI,
    OpenWrtResponseError,
    OpenWrtTimeoutError,
)

NOW = 1_800_000_000
PHONE = "P" * 43 + "="
HOUSE = "H" * 43 + "="
DENIED = "denied"
MISSING = "missing"
BROKEN = "broken"


class Router:
    """rpcd with ``refuse`` = {(object, method): DENIED | MISSING | BROKEN}."""

    def __init__(self, *forwards: Any) -> None:
        self.firewall = uci(*DEFAULTS, *forwards)
        self.staged: dict[str, dict[str, str]] = {}
        self.refuse: dict[tuple[str, str], str] = {}
        self.calls: list[tuple[str, str]] = []
        self.commands: list[str] = []
        self.handshake = 0
        self.keep_old = False
        self.shell_rc = 0
        self.peers: dict[str, dict[str, str]] = {}  # section -> options
        self.peers_rc = 0

    def answer(self, obj: str, method: str, args: dict[str, Any]) -> Any:
        if obj == "network.interface" and method == "dump":
            return {"interface": [LAN, WAN]}
        if obj == "luci.wireguard":
            peer = {
                "name": "Handy",
                "public_key": PHONE,
                "latest_handshake": str(self.handshake),
            }
            return {"wg0": {"name": "wg0", "peers": [peer]}}
        if obj == "uci" and method == "get":
            return {"values": copy.deepcopy(self.firewall)}
        if obj == "uci" and method == "set":
            self.staged[args["section"]] = args["values"]
        elif obj == "uci" and method == "commit":
            if not self.keep_old:
                for section, values in self.staged.items():
                    self.firewall[section].update(values)
            self.staged.clear()
        elif obj == "uci" and method == "revert":
            self.staged.clear()
        return {}

    def post(self, url: str, json: Any = None, **kwargs: Any) -> Any:
        obj, method, args = json["params"][1:4]
        body: dict[str, Any] = {"jsonrpc": "2.0", "id": 1}
        if (obj, method) == ("session", "login"):
            body["result"] = [0, {"ubus_rpc_session": "a" * 32, "timeout": 300}]
        else:
            self.calls.append((obj, method))
            refused = self.refuse.get((obj, method))
            if refused == DENIED:
                body["error"] = {"code": -32002, "message": "Access denied"}
            elif refused == MISSING:
                body["error"] = {"code": -32000, "message": "Object not found"}
            elif refused == BROKEN:
                body["error"] = {"code": -32603, "message": "Internal error"}
            else:
                body["result"] = [0, self.answer(obj, method, args)]
        resp = AsyncMock()
        resp.status = 200
        resp.json = AsyncMock(return_value=body)
        cm = AsyncMock()
        cm.__aenter__ = AsyncMock(return_value=resp)
        cm.__aexit__ = AsyncMock(return_value=False)
        return cm

    async def shell(self, command: str, **kwargs: Any) -> tuple[int, str, bytes]:
        if command == remote_shell.peers_command():
            self.peer_reads += 1
            return self.peers_rc, "" if self.peers_rc else self.show_peers(), b""
        self.commands.append(command)
        for peer in self.peers.values():
            for on in (True, False):
                wanted = ("wg0", peer["public_key"].strip("'"), on)
                if not self.keep_old and command == remote_shell.peer_command(*wanted):
                    peer["disabled"] = "'0'" if on else "'1'"
        return self.shell_rc, "", b""

    peer_reads = 0

    def show_peers(self) -> str:
        """As ``uci -X show`` prints it."""
        lines = []
        for section, options in self.peers.items():
            lines.append(f"network.{section}=wireguard_wg0")
            lines += [f"network.{section}.{k}={v}" for k, v in options.items()]
        return "\n".join(lines) + "\n"

    def api(self) -> OpenWrtAPI:
        session = MagicMock()
        session.post = MagicMock(side_effect=self.post)
        api = OpenWrtAPI(
            host="192.0.2.1",
            port=80,
            username="root",
            password="pw",
            session=session,
            protocol="http",
        )
        api._asyncssh_run = AsyncMock(side_effect=self.shell)
        return api


def wg(name: str = "wg0", status: str = "up", autostart: Any = True) -> dict[str, Any]:
    return {
        "logical_name": name,
        "proto": "wireguard",
        "status": status,
        "autostart": autostart,
    }


def ddns(section: str = "duck1", **changes: Any) -> dict[str, Any]:
    return {
        "section": section,
        "service_name": "duckdns.org",
        "domain": "invented.example.org",
        "enabled": True,
        "ip": "198.51.100.7",
        "last_update": NOW - 3600,
        "never_updated": False,
        "force_s": 72 * 3600,
        "status": "ok",
        **changes,
    }


def poll(
    *entries: dict[str, Any],
    interfaces: Any = (),
    running: Any = ("duck1", "duck2"),
    uptime: int = 100_000,
) -> SimpleNamespace:
    instances = (
        None if running is None else {"ddns": {n: {"running": True} for n in running}}
    )
    return SimpleNamespace(
        ddns_status=list(entries),
        network_interfaces=list(interfaces),
        service_instances=instances,
        uptime=uptime,
        localtime=NOW,
        localtime_at=float(NOW),
    )


# --- the state of a service ---------------------------------------------------


@pytest.mark.parametrize(
    ("interface", "state", "reason"),
    [
        (wg(), "running", None),
        (wg(status="down"), "problem", "not_up"),
        (wg(status="down", autostart=False), "off", None),
        (wg(status="down", autostart=None), "off", None),
    ],
)
def test_tunnel_state(interface: Any, state: str, reason: str | None) -> None:
    found = rm.tunnels(poll(interfaces=[interface, {"logical_name": "lan"}, "x"]))
    assert found == {"wg0": rm.ServiceState(state, reason)}


@pytest.mark.parametrize(
    ("entry", "kwargs", "state", "reason"),
    [
        (ddns(), {}, "running", None),
        (ddns(), {"running": ()}, "off", None),
        (ddns(status="error"), {}, "problem", "transfer_failed"),
        (ddns(never_updated=True, last_update=None), {}, "problem", "never_accepted"),
        (
            ddns(never_updated=True, last_update=None),
            {"uptime": 60},
            "running",
            None,
        ),
        (ddns(last_update=NOW - 79 * 3600), {}, "problem", "overdue"),
        (ddns(last_update=NOW - 77 * 3600), {}, "running", None),
        (ddns(last_update=NOW - 900 * 3600, force_s=0), {}, "running", None),
        # procd did not say: only a good result proves that it runs
        (ddns(), {"running": None}, "running", None),
        (ddns(status="unknown"), {"running": None}, None, None),
    ],
)
def test_ddns_state(entry: Any, kwargs: Any, state: Any, reason: Any) -> None:
    assert rm.ddns_state(poll(entry, **kwargs), NOW) == rm.ServiceState(state, reason)


def test_ddns_updater_given_up_by_procd() -> None:
    data = poll(ddns())
    data.service_instances["ddns"]["duck1"] = {"running": False}
    assert rm.ddns_state(data, NOW).reason == "crashed"
    # an entry that runs once and ends did not crash
    data.ddns_status = [ddns(force_s=0)]
    assert rm.ddns_state(data, NOW).state == "running"


def test_several_entries_one_state_and_those_that_are_off() -> None:
    good, bad = ddns(), ddns("duck2", status="error")
    assert rm.ddns_state(poll(good, bad), NOW).state == "problem"
    off = ddns("duck3", enabled=False)
    assert rm.ddns_state(poll(good, off), NOW).state == "running"
    assert rm.ddns_state(poll(off), NOW).state == "off"
    assert rm.ddns_state(None, NOW).state is None


def test_name_of_the_ddns_service() -> None:
    other = ddns(service_name="example.net")
    assert rm.ddns_name([ddns(), ddns("b")]) == "DuckDNS"
    assert rm.ddns_name([ddns(), other]) == "DynDNS"


@pytest.mark.parametrize(
    ("text", "failed"),
    [
        ("", False),
        (None, False),
        (
            '2026-01-01 10:00:00 URL:https://e.example/?t=x [2/2] -> "/v/x.dat" [1]\n',
            False,
        ),
        ("wget: bad address 'e.example'\n", True),
        ("curl: (6) Could not resolve host\n", True),
    ],
)
def test_wget_writes_success_to_the_error_file(text: Any, failed: bool) -> None:
    assert api_module._ddns_failed(text) is failed


@pytest.mark.parametrize(
    ("section", "seconds"),
    [
        ({}, 72 * 3600),
        ({"force_interval": "3", "force_unit": "days"}, 3 * 86400),
        ({"force_interval": "0"}, 0),
        ({"force_interval": "x"}, 72 * 3600),
    ],
)
def test_force_interval(section: Any, seconds: int) -> None:
    assert api_module._ddns_force_seconds(section) == seconds


# --- which port forwards can be switched ------------------------------------------


def test_switchable_also_lists_those_that_are_off() -> None:
    config = uci(
        *DEFAULTS,
        forward(name="Web", dest_port="80"),
        forward(name="Aus", src_dport="41000", enabled="0"),
        rule("Router-VPN", "udp", dest_port="51820"),
        forward(name="innen", src="lan"),
        rule("zu", "tcp", dest_port="22", target="REJECT"),
        forward(name=None, src_dport="42000-42010", proto="tcp udp"),
    )
    rows = po.switchable(config, [LAN, WAN])
    assert [(r["name"], r["enabled"], r["probe"]) for r in rows] == [
        ("Web", True, ("192.168.1.20", 80)),
        ("Aus", False, ("192.168.1.20", 41000)),
        ("TCP/UDP 42000-42010", True, None),
        ("Router-VPN", True, None),
    ]


def test_the_key_survives_edits_and_twins_are_left_out() -> None:
    config = uci(*DEFAULTS, forward(name="Web"), forward(name="Web", dest_ip="1.2.3.4"))
    assert po.switchable(config, [LAN, WAN]) == []
    alone = po.switchable(uci(*DEFAULTS, forward()), [LAN, WAN])[0]
    moved = uci(*DEFAULTS, forward(name="neu", src_dport="1"), forward(enabled="0"))
    assert alone["key"] in {r["key"] for r in po.switchable(moved, [LAN, WAN])}


# --- writing ----------------------------------------------------------------------


async def test_tunnel_over_ubus_and_over_ssh() -> None:
    router = Router()
    api = router.api()
    await api.async_set_tunnel("wg0", False)
    await api.async_set_tunnel("wg0", True)
    assert router.calls == [
        ("network.interface.wg0", "down"),
        ("network.interface.wg0", "up"),
    ]
    assert router.commands == []
    router.refuse["network.interface.wg1", "down"] = DENIED
    await api.async_set_tunnel("wg1", False)
    assert router.commands == ["ubus call network.interface.wg1 down"]
    with pytest.raises(ValueError):
        await api.async_set_tunnel("wg0; reboot", False)


async def test_ddns_over_ssh_and_a_failure_is_said() -> None:
    router = Router()
    router.refuse["rc", "init"] = DENIED
    api = router.api()
    await api.async_set_ddns(False)
    assert router.commands == ["/etc/init.d/ddns stop"]
    router.shell_rc = 1
    with pytest.raises(OpenWrtResponseError):
        await api.async_set_ddns(True)
    router.shell_rc = api_module.SUBPROCESS_RC_TIMEOUT
    with pytest.raises(OpenWrtTimeoutError):
        await api.async_set_ddns(True)


async def test_firewall_writes_one_option_and_saves() -> None:
    router = Router(forward())
    section = next(k for k, v in router.firewall.items() if v[".type"] == "redirect")
    before = copy.deepcopy(router.firewall)
    await router.api().async_set_firewall_enabled(section, False)
    before[section]["enabled"] = "0"
    assert router.firewall == before
    # the right to save is asked before anything is staged
    assert router.calls == [("uci", "commit"), ("uci", "set"), ("uci", "commit")]


async def test_firewall_over_ssh_when_saving_is_not_allowed() -> None:
    router = Router(forward())
    router.refuse["uci", "commit"] = DENIED
    api = router.api()
    await api.async_set_firewall_enabled("@redirect[0]", True)
    assert ("uci", "set") not in router.calls
    (command,) = router.commands
    assert "uci set 'firewall.@redirect[0].enabled=1'" in command
    assert command.index("uci -q changes firewall") < command.index("uci set")
    router.shell_rc = 9
    with pytest.raises(OpenWrtResponseError, match="unsaved"):
        await api.async_set_firewall_enabled("@redirect[0]", True)
    for bad in ("@zone[0]", "a b", "x;y", ""):
        with pytest.raises(ValueError):
            await api.async_set_firewall_enabled(bad, True)


async def test_a_refused_write_leaves_nothing_staged() -> None:
    router = Router(forward())
    router.refuse["uci", "set"] = BROKEN
    with pytest.raises(OpenWrtResponseError):
        await router.api().async_set_firewall_enabled("x", False)
    assert router.calls[-1] == ("uci", "revert")


# --- entities -----------------------------------------------------------------------


class MemoryStore:
    """Store of remote_timer that survives a new RemoteTimers."""

    saved: Any = None

    def __init__(self, *_: Any) -> None:
        pass

    async def async_load(self) -> Any:
        return copy.deepcopy(MemoryStore.saved)

    async def async_save(self, data: Any) -> None:
        MemoryStore.saved = copy.deepcopy(data)


class Later:
    """async_call_later by hand: ``waits`` are the open ones."""

    def __init__(self) -> None:
        self.waits: list[tuple[float, Any]] = []

    def __call__(self, _hass: Any, seconds: float, action: Any) -> Any:
        item = (seconds, action)
        self.waits.append(item)
        return lambda: item in self.waits and self.waits.remove(item)

    async def run(self) -> None:
        """The next one is due."""
        await self.waits.pop(0)[1](None)


class World:
    def __init__(self, router: Router, data: Any, **options: Any) -> None:
        self.router = router
        self.coordinator = FakeCoordinator(data)
        self.coordinator.api = router.api()
        self.coordinator.async_request_refresh = AsyncMock()
        self.entry = FakeEntry("gw", title="Gateway", options=options)
        self.entry.runtime_data = SimpleNamespace(
            coordinator=self.coordinator, api=self.coordinator.api
        )
        self.entry.async_create_background_task = lambda _hass, coro, _name: (
            self.tasks.append(asyncio.ensure_future(coro))
        )
        self.tasks: list[Any] = []
        self.hass = make_hass([self.entry])
        add_users(self.hass)
        self.registry = MagicMock()
        self.old: list[Any] = []
        self.made: list[Any] = []

    async def setup(self) -> tuple[dict[str, Any], dict[str, Any]]:
        sensors: list[Any] = []
        switches: list[Any] = []
        with (
            patch.object(re_.er, "async_get", return_value=self.registry),
            patch.object(
                re_.er, "async_entries_for_config_entry", return_value=self.old
            ),
            patch.object(rp, "async_track_time_interval", return_value=lambda: None),
        ):

            def add(kind: list[Any]) -> Any:
                def _add(found: Any) -> None:
                    new = list(found)
                    kind.extend(new)
                    self.made.extend(new)

                return _add

            re_.async_setup_remote_sensors(self.hass, self.entry, add(sensors))
            re_.async_setup_remote_switches(self.hass, self.entry, add(switches))
            await asyncio.gather(*self.tasks)
        for entity in (*sensors, *switches):
            entity.hass = self.hass
            entity._context = None
        return (
            {e.unique_id: e for e in sensors},
            {e.unique_id: e for e in switches},
        )


@pytest.fixture(autouse=True)
def answering() -> Any:
    """What the devices behind the forwards say: (address, port) -> bool."""
    silent: set[tuple[str, int]] = set()

    async def ask(address: str, port: int) -> bool:
        return (address, port) not in silent

    fake = SimpleNamespace(time=lambda: float(NOW), monotonic=time.monotonic)
    MemoryStore.saved = None
    with (
        patch.object(rt, "Store", MemoryStore),
        patch.object(rt, "async_call_later", Later()),
        patch.object(rt, "ir", MagicMock()),
        patch.object(rt, "time", fake),
        patch.object(rp, "_answers", ask),
        patch.object(re_, "time", fake),
        patch.object(vs, "time", fake),
        patch.object(re_.er, "async_get", MagicMock()),
        patch.object(re_.er, "async_entries_for_config_entry", return_value=[]),
    ):
        yield silent


async def test_entities_of_a_router_with_everything() -> None:
    world = World(
        Router(forward(name="Web")),
        poll(ddns(), ddns("duck2"), interfaces=[wg(), wg("wg1", "down")]),
        port_switches=True,
    )
    sensors, switches = await world.setup()
    key = next(iter(rp.async_get_ports(world.hass, "gw").rows))
    assert {uid: s.native_value for uid, s in sensors.items()} == {
        "gw_remote_ddns_status": "running",
        "gw_remote_wg_wg0_status": "running",
        "gw_remote_wg_wg1_status": "problem",
        "gw_remote_ports_status": "running",
    }
    assert {uid: s.is_on for uid, s in switches.items()} == {
        "gw_remote_ddns": True,
        "gw_remote_ddnsentry_duck1": True,
        "gw_remote_ddnsentry_duck2": True,
        "gw_remote_wg_wg0": True,
        "gw_remote_wg_wg1": True,
        f"gw_remote_port_{key}": True,
    }
    details = sensors["gw_remote_ddns_status"].extra_state_attributes
    assert details == {
        "reason": None,
        "entries": {"duck1": "running", "duck2": "running"},
    }
    assert sensors["gw_remote_wg_wg1_status"].extra_state_attributes == {
        "reason": "not_up"
    }
    names = [s._attr_translation_placeholders for s in switches.values()]
    assert {"service": "DuckDNS"} in names and {"name": "Web"} in names


async def test_nothing_set_up_means_no_entity_and_no_router_call() -> None:
    world = World(Router(forward()), poll())
    assert await world.setup() == ({}, {})
    assert world.router.calls == []


async def test_a_service_found_by_a_later_poll_gets_its_entities() -> None:
    world = World(Router(), poll())
    found: list[Any] = []
    re_.async_setup_remote_switches(world.hass, world.entry, found.extend)
    world.coordinator.poll(data=poll(interfaces=[wg()]))
    world.coordinator.poll(data=poll(interfaces=[wg()]))
    assert [e.unique_id for e in found] == ["gw_remote_wg_wg0"]


async def test_who_may_switch() -> None:
    world = World(Router(), poll(ddns()))
    switch = (await world.setup())[1]["gw_remote_ddns"]
    for user in (USER_ID, "gone"):
        switch._context = Context(user_id=user)
        with pytest.raises(HomeAssistantError) as err:
            await switch.async_turn_off()
        assert err.value.translation_key == "remote_not_allowed"
    assert world.router.calls == []
    for context in (Context(user_id=ADMIN_ID), Context(), None):
        switch._context = context
        await switch.async_turn_off()
    assert world.router.calls == [("rc", "init")] * 3
    assert world.coordinator.async_request_refresh.await_count == 3


async def test_a_tunnel_in_use_needs_a_second_press() -> None:
    world = World(Router(), poll(interfaces=[wg()]))
    world.router.handshake = NOW - 30
    switch = (await world.setup())[1]["gw_remote_wg_wg0"]
    switch._context = Context(user_id=ADMIN_ID)
    with pytest.raises(ServiceValidationError) as err:
        await switch.async_turn_off()
    assert err.value.translation_key == "tunnel_in_use"
    down = ("network.interface.wg0", "down")
    assert down not in world.router.calls
    await switch.async_turn_off()
    assert world.router.calls.count(down) == 1
    # the confirmation counts once
    with pytest.raises(ServiceValidationError):
        await switch.async_turn_off()


async def test_the_second_press_has_to_come_within_a_minute() -> None:
    world = World(Router(), poll(interfaces=[wg()]))
    world.router.handshake = NOW - 30
    switch = (await world.setup())[1]["gw_remote_wg_wg0"]
    switch._context = Context(user_id=ADMIN_ID)
    with pytest.raises(ServiceValidationError):
        await switch.async_turn_off()
    switch._refused_at -= re_.CONFIRM_S + 1
    with pytest.raises(ServiceValidationError):
        await switch.async_turn_off()


async def test_an_automation_never_cuts_a_tunnel_in_use() -> None:
    world = World(Router(), poll(interfaces=[wg()]))
    world.router.handshake = NOW - 30
    switch = (await world.setup())[1]["gw_remote_wg_wg0"]
    for _ in range(3):
        with pytest.raises(ServiceValidationError) as err:
            await switch.async_turn_off()
        assert err.value.translation_key == "tunnel_in_use_automation"
    world.router.handshake = NOW - 4000
    await switch.async_turn_off()
    assert ("network.interface.wg0", "down") in world.router.calls


async def test_a_tunnel_whose_use_is_unknown() -> None:
    world = World(Router(), poll(interfaces=[wg()]))
    switch = (await world.setup())[1]["gw_remote_wg_wg0"]
    world.router.refuse["luci.wireguard", "getWgInstances"] = BROKEN
    with pytest.raises(HomeAssistantError):
        await switch.async_turn_off()
    assert ("network.interface.wg0", "down") not in world.router.calls
    await switch.async_turn_on()  # switching on never asks


async def test_a_router_that_never_tells_who_is_connected() -> None:
    world = World(Router(), poll(interfaces=[wg()]))
    world.router.refuse["luci.wireguard", "getWgInstances"] = MISSING
    switch = (await world.setup())[1]["gw_remote_wg_wg0"]
    await switch.async_turn_off()
    assert ("network.interface.wg0", "down") in world.router.calls


# --- one of several ---------------------------------------------------------------


async def test_one_ddns_entry_leaves_the_others_alone() -> None:
    world = World(Router(), poll(ddns(), ddns("duck2")))
    switches = (await world.setup())[1]
    one = switches["gw_remote_ddnsentry_duck2"]
    assert one._attr_translation_placeholders == {"service": "DuckDNS", "name": "duck2"}
    await one.async_turn_off()
    await one.async_turn_on()
    assert world.router.commands == [
        remote_shell.ddns_entry_command("duck2", False),
        remote_shell.ddns_entry_command("duck2", True),
    ]
    assert world.router.calls == []
    assert world.coordinator.async_request_refresh.await_count == 2
    world.coordinator.data = poll(
        ddns(), ddns("duck2", enabled=False), running=("duck1",)
    )
    assert (one.is_on, switches["gw_remote_ddns"].is_on) == (False, True)
    world.router.shell_rc = 9
    with pytest.raises(HomeAssistantError) as err:
        await one.async_turn_on()
    assert err.value.translation_key == "action_failed"


async def test_all_entries_off_one_by_one() -> None:
    world = World(Router(), poll(ddns(enabled=False), running=()))
    switch = (await world.setup())[1]["gw_remote_ddns"]
    assert switch.is_on is False
    with pytest.raises(ServiceValidationError) as err:
        await switch.async_turn_on()
    assert err.value.translation_key == "ddns_all_entries_off"
    assert world.router.calls == world.router.commands == []


@pytest.mark.parametrize("name", ["", "a b", "x;reboot", "$(x)", "a" * 65])
def test_odd_names_never_reach_the_shell(name: str) -> None:
    with pytest.raises(ValueError, match="not a"):
        remote_shell.ddns_entry_command(name, True)
    for args in ((name, PHONE), ("wg0", name)):
        with pytest.raises(ValueError, match="not a"):
            remote_shell.peer_command(*args, True)


def peers(**phone: str) -> dict[str, dict[str, str]]:
    return {
        "cfg01": {"public_key": f"'{PHONE}'", "description": "'Handy'", **phone},
        "cfg02": {
            "public_key": f"'{HOUSE}'",
            "allowed_ips": "'192.0.2.9/32' '198.51.100.0/24'",
            "route_allowed_ips": "'1'",
        },
    }


async def peers_world(**phone: str) -> tuple[World, Any, Any, Any]:
    router = Router()
    router.peers = peers(**phone)
    world = World(router, poll(interfaces=[wg()]))
    switches = (await world.setup())[1]
    found = [s for uid, s in switches.items() if "_remote_wgpeer_" in uid]
    assert len(found) == 2
    return world, *found, rpe.async_get_peers(world.hass, "gw")


def test_which_accesses_can_be_switched() -> None:
    router = Router()
    router.peers = {
        **peers(disabled="'1'", description="'Zoë'\\''s   Handy'"),
        "cfg03": {"public_key": f"'{'A' * 43}='", "allowed_ips": "'0.0.0.0/0'"},
        "cfg04": {
            "public_key": f"'{'B' * 43}='",
            "allowed_ips": "'0.0.0.0/0'",
            "route_allowed_ips": "'1'",
        },
        "cfg05": {"public_key": "'kaputt'"},
        "cfg06": {"public_key": f"'{'C' * 43}='"},
        "cfg07": {"public_key": f"'{'C' * 43}='"},
    }
    text = router.show_peers() + "network.lan=interface\nnetwork.lan.disabled='1'\n'"
    rows = rpe.parse_peers(text)
    assert [(r["name"], r["enabled"]) for r in rows.values()] == [
        ("Zoë's Handy", False),
        ("wg0 HHHHHHHH", True),
        ("wg0 AAAAAAAA", True),
    ]


async def test_one_vpn_access_off_and_on() -> None:
    world, phone, house, controller = await peers_world()
    assert (phone.is_on, house.is_on, phone.available) == (True, True, True)
    assert phone._attr_translation_placeholders == {"name": "Handy"}
    await phone.async_turn_off()
    assert (phone.is_on, house.is_on) == (False, True)
    await phone.async_turn_on()
    assert phone.is_on is True
    assert world.router.commands == [
        remote_shell.peer_command("wg0", PHONE, on) for on in (False, True)
    ]
    with patch.object(re_, "switch_entity_id", lambda _hass, uid: uid):
        rows = controller.panel_rows("wg0")
    assert [(r["name"], r["enabled"]) for r in rows] == [
        ("Handy", True),
        ("wg0 HHHHHHHH", True),
    ]
    assert PHONE not in str(rows) and controller.panel_rows("wg1") == []


async def test_single_switches_write_the_list_of_changes() -> None:
    world, phone, *_ = await peers_world()
    log = world.hass.data[cl.DATA_KEY] = cl.ChangeLog(world.hass, store=MemoryStore())
    await phone.async_turn_off()
    item = log.items[-1]
    assert (item.kind, item.ref, item.name) == ("vpn.access", phone.unique_id, "Handy")
    assert (item.before, item.after, item.final) == (True, False, False)
    assert cl._switch_confirm(item) is True  # lets somebody in again

    world = World(Router(), poll(ddns(), ddns("duck2")))
    one = (await world.setup())[1]["gw_remote_ddnsentry_duck2"]
    log = world.hass.data[cl.DATA_KEY] = cl.ChangeLog(world.hass, store=MemoryStore())
    await one.async_turn_off()
    item = log.items[-1]
    assert (item.kind, item.ref, item.name) == ("ddns", one.unique_id, "DuckDNS: duck2")
    assert (item.before, item.after) == (True, False)


async def test_networks_of_an_access_that_never_connected() -> None:
    _, _, _, controller = await peers_world(allowed_ips="'192.0.2.9'")
    # luci.wireguard: no endpoint yet, so it leaves the networks out
    raw = {"public_key": PHONE, "endpoint": "(none)", "allowed_ips": []}
    phone = {"id": rpe.access_id("wg0", PHONE), **vs.parse_peer(raw, 0.0, 0.0)}
    seen = {"id": phone["id"], "allowed_ips": ["192.0.2.77/32"]}
    unknown = {"id": "x", "allowed_ips": []}
    controller.fill_networks([phone, seen, unknown])
    assert (phone["endpoint"], phone["allowed_ips"]) == (None, ["192.0.2.9/32"])
    assert (seen["allowed_ips"], unknown["allowed_ips"]) == (["192.0.2.77/32"], [])


async def test_only_the_access_in_use_is_protected() -> None:
    world, phone, house, _ = await peers_world()
    world.router.handshake = NOW - 30  # the phone
    await house.async_turn_off()
    with pytest.raises(ServiceValidationError) as err:
        await phone.async_turn_off()
    assert err.value.translation_key == "vpn_access_in_use_automation"
    phone._context = Context(user_id=ADMIN_ID)
    with pytest.raises(ServiceValidationError) as err:
        await phone.async_turn_off()
    assert err.value.translation_key == "vpn_access_in_use"
    assert phone.is_on is True
    await phone.async_turn_off()
    assert phone.is_on is False


async def test_an_access_for_some_time_ends_also_in_use() -> None:
    world, phone, *_ = await peers_world(disabled="'1'")
    await rt.async_timers(world.hass).async_attach(
        phone.unique_id, "x", phone._async_time_is_over
    )
    await phone.async_open_for(3600)
    assert phone.is_on is True and phone.extra_state_attributes["open_until"]
    world.router.handshake = NOW - 30
    await rt.async_call_later.run()
    assert phone.is_on is False


async def test_an_access_that_is_gone_or_did_not_change() -> None:
    world, phone, house, _ = await peers_world()
    world.router.keep_old = True
    with pytest.raises(HomeAssistantError) as err:
        await phone.async_turn_off()
    assert err.value.translation_key == "action_failed"
    del world.router.peers["cfg01"]
    with (
        patch.object(re_.er, "async_get", return_value=world.registry),
        patch.object(re_.er, "async_entries_for_config_entry", return_value=[]),
        pytest.raises(HomeAssistantError) as err,
    ):
        await phone.async_turn_off()
    assert err.value.translation_key == "vpn_access_gone"
    assert (phone.available, house.available) == (False, True)


async def test_two_accesses_with_one_address() -> None:
    world, phone, _, controller = await peers_world(allowed_ips="'192.0.2.9'")
    with patch.object(re_, "switch_entity_id", lambda _hass, uid: uid):
        rows = controller.panel_rows("wg0")
    assert [(r["same_address_as"], r["no_address"]) for r in rows] == [
        ("wg0 HHHHHHHH", False),
        ("Handy", False),
    ]
    world.router.shell_rc = remote_shell.RC_ADDRESS_IN_USE
    with pytest.raises(HomeAssistantError) as err:
        await phone.async_turn_on()
    assert err.value.translation_key == "vpn_access_same_address"


async def test_the_switches_follow_the_router() -> None:
    world, phone, house, controller = await peers_world()
    entries = [
        SimpleNamespace(unique_id=e.unique_id, entity_id=f"switch.{n}")
        for e, n in ((phone, "phone"), (house, "house"))
    ]
    del world.router.peers["cfg01"]
    with (
        patch.object(re_.er, "async_get", return_value=world.registry),
        patch.object(re_.er, "async_entries_for_config_entry", return_value=entries),
    ):
        world.router.peers_rc = 1
        await controller.async_refresh()
        world.registry.async_remove.assert_not_called()  # not read is not gone
        assert house.available is False
        world.router.peers_rc = 0
        await controller.async_refresh()
    world.registry.async_remove.assert_called_once_with("switch.phone")


async def test_when_the_router_is_asked() -> None:
    world, *_, controller = await peers_world()
    router = world.router
    assert router.peer_reads == 1
    world.coordinator.poll()
    await asyncio.gather(*world.tasks)
    assert router.peer_reads == 1  # ten minutes
    controller._next = 0.0
    router.peers_rc = 255
    for _ in range(3):
        world.coordinator.poll()
        await asyncio.gather(*world.tasks)
    assert router.peer_reads == 2  # refused: not again at once
    without = World(Router(), poll(ddns()))
    await without.setup()
    assert without.router.peer_reads == 0


# --- port forwards --------------------------------------------------------------------


async def ports_world(*forwards: Any) -> tuple[World, Any, dict[str, Any], Any]:
    world = World(Router(*forwards), poll(), port_switches=True)
    sensors, switches = await world.setup()
    controller = rp.async_get_ports(world.hass, "gw")
    return world, sensors["gw_remote_ports_status"], switches, controller


async def test_switching_a_port_forward_off_and_on() -> None:
    world, status, switches, _ = await ports_world(forward(), forward(name="b"))
    switch = next(iter(switches.values()))
    world.router.calls.clear()
    await switch.async_turn_off()
    assert (switch.is_on, status.native_value) == (False, "running")
    values = [v for v in world.router.firewall.values() if v[".type"] == "redirect"]
    assert [v.get("enabled") for v in values] == ["0", None]
    await switch.async_turn_on()
    assert switch.is_on is True and values[0]["enabled"] == "1"
    # already on: read, nothing written
    world.router.calls.clear()
    await switch.async_turn_on()
    assert ("uci", "set") not in world.router.calls


async def test_the_entry_is_found_after_the_router_renumbered_it() -> None:
    world, _, switches, _ = await ports_world(forward())
    world.router.firewall = uci(*DEFAULTS, forward(name="neu"), forward())
    await next(iter(switches.values())).async_turn_off()
    values = [v for v in world.router.firewall.values() if v[".type"] == "redirect"]
    assert [v.get("enabled") for v in values] == [None, "0"]


async def test_a_port_forward_that_is_gone() -> None:
    world, _, switches, _ = await ports_world(forward())
    switch = next(iter(switches.values()))
    world.router.firewall = uci(*DEFAULTS)
    with pytest.raises(HomeAssistantError) as err:
        await switch.async_turn_off()
    assert err.value.translation_key == "port_forward_gone"
    assert switch.available is False
    assert ("uci", "set") not in world.router.calls


async def test_a_router_that_keeps_the_old_value_is_an_error() -> None:
    world, _, switches, _ = await ports_world(forward())
    world.router.keep_old = True
    switch = next(iter(switches.values()))
    with pytest.raises(HomeAssistantError) as err:
        await switch.async_turn_off()
    assert err.value.translation_key == "action_failed"
    assert switch.is_on is True


async def test_unreadable_is_not_available_and_never_off() -> None:
    world, status, switches, controller = await ports_world(forward())
    switch = next(iter(switches.values()))
    world.router.refuse["uci", "get"] = BROKEN
    world.router.shell_rc = 1
    await controller.async_refresh()
    assert (switch.available, status.available) == (False, False)
    assert status.native_value is None
    world.router.refuse.clear()
    await controller.async_refresh()
    assert (switch.available, status.native_value) == (True, "running")


async def test_a_service_that_went_silent_is_a_problem(answering: Any) -> None:
    target = ("192.168.1.20", 40000)
    _, status, _, controller = await ports_world(forward())
    answering.add(target)
    await controller.async_refresh()
    assert status.native_value == "running"
    await controller.async_refresh()
    assert status.native_value == "problem"
    assert status.extra_state_attributes == {
        "reason": "no_answer",
        "silent": ["Beispiel"],
    }
    answering.clear()
    await controller.async_refresh()
    assert status.native_value == "running"


async def test_a_service_that_never_answered_is_no_problem(answering: Any) -> None:
    answering.add(("192.168.1.20", 40000))
    _, status, _, controller = await ports_world(forward())
    for _ in range(3):
        await controller.async_refresh()
    assert status.native_value == "running"


async def test_switches_go_with_the_option_and_with_the_forward() -> None:
    world = World(Router(forward()), poll(), port_switches=True)
    gone = SimpleNamespace(unique_id="gw_remote_port_old", entity_id="switch.old")
    other = SimpleNamespace(unique_id="gw_remote_ddns", entity_id="switch.ddns")
    status = SimpleNamespace(
        unique_id="gw_remote_ports_status", entity_id="sensor.ports"
    )
    world.old = [gone, other, status]
    await world.setup()
    world.registry.async_remove.assert_called_once_with("switch.old")

    registry = MagicMock()
    with (
        patch.object(re_.er, "async_get", return_value=registry),
        patch.object(re_.er, "async_entries_for_config_entry", return_value=world.old),
    ):
        re_.async_remove_port_entities(world.hass, "gw")
    removed = [c.args[0] for c in registry.async_remove.call_args_list]
    assert removed == ["switch.old", "sensor.ports"]


async def test_the_real_question_opens_and_closes_a_connection() -> None:
    closed = asyncio.Event()

    async def serve(reader: Any, writer: Any) -> None:
        assert await reader.read() == b""
        writer.close()
        closed.set()

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    answers = REAL_ANSWERS
    assert await answers("127.0.0.1", port) is True
    await asyncio.wait_for(closed.wait(), 5)
    server.close()
    await server.wait_closed()
    assert await answers("127.0.0.1", port) is False


REAL_ANSWERS = rp._answers


# --- the panel's answer ----------------------------------------------------------


def test_ddns_for_the_panel() -> None:
    data = poll(ddns(), ddns("duck2", status="error"))
    found = vs.build_ddns(data, NOW)
    assert (found["name"], found["state"]) == ("DuckDNS", "problem")
    assert [(e["name"], e["state"]) for e in found["entries"]] == [
        ("duck1", "running"),
        ("duck2", "problem"),
    ]
    found["switch"] = "switch.x"
    body = {"routers": [{"ddns": found, "tunnels": []}]}
    (admin,) = vs.for_user(body, True)["routers"]
    assert admin["ddns"]["entries"][0]["domain"] == "invented.example.org"
    text = str(vs.for_user(body, False))
    for private in ("invented.example.org", "198.51.100.7", "switch.x"):
        assert private not in text


def test_an_entry_that_is_off_stays_in_sight() -> None:
    off = ddns("duck2", enabled=False)
    found = vs.build_ddns(poll(ddns(), off), NOW)
    assert found["state"] == "running"
    assert [(e["name"], e["enabled"], e["state"]) for e in found["entries"]] == [
        ("duck1", True, "running"),
        ("duck2", False, "off"),
    ]
    assert vs.build_ddns(poll(off), NOW)["state"] == "off"
    # what every router with the package has from the start is nobody's entry
    example = ddns("myddns_ipv4", enabled=False, domain="yourhost.example.com")
    assert vs.build_ddns(poll(example), NOW) is None
    # an entry that is off does not rename the service
    other = ddns("x", enabled=False, service_name="dyn.com")
    assert rm.ddns_service_name(poll(ddns(), other)) == "DuckDNS"


async def test_port_rows_for_the_panel() -> None:
    _, _, _, controller = await ports_world(forward(enabled="0"))
    with patch.object(re_, "switch_entity_id", lambda _hass, uid: uid):
        (row,) = controller.panel_rows()
    assert (row["origin"], row["name"], row["enabled"]) == (
        "redirect",
        "Beispiel",
        False,
    )
    assert row["switch"].startswith("gw_remote_port_")
