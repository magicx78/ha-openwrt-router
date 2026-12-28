"""A new device for WireGuard (vpn_devices.py): rules, secrecy, router commands.

The router is simulated; what the shell commands do on real OpenWrt is tested
by scripts/openwrt_vm_remote_test.py. Names, keys and addresses are invented.
"""

from __future__ import annotations

import base64
import json
import logging
import re
from ipaddress import IPv4Interface, IPv4Network
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from core_testkit import ADMIN_ID, USER_ID
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.http import KEY_HASS
from test_remote_access import MemoryStore, Router, World, ddns, poll, wg

from custom_components.openwrt_router import remote_shell
from custom_components.openwrt_router import vpn_devices as vd
from custom_components.openwrt_router.topology_panel import _api_views

SERVER = "c2VydmVyLXB1YmxpYy1rZXktaW52ZW50ZWQtMDAwMDA="
HOST = "haus.example.org"


class Shell(Router):
    """SSH answers the facts; other commands end with ``shell_rc``."""

    facts = f"{SERVER}\n51820\n203.0.113.2/32\n(none)\n'203.0.113.3/32' 'fd00::3/128'\n"

    async def shell(self, command: str, **kwargs: Any) -> tuple[int, str, bytes]:
        rc, _out, err = await super().shell(command, **kwargs)
        if "listen-port" in command:
            return (0, self.facts, err) if self.facts else (1, "", err)
        return rc, "", err


def world(**options: Any) -> World:
    row = wg()
    row.update(ipv4_addr="203.0.113.1", prefix_len=24)
    lan = {"logical_name": "lan", "proto": "static", "status": "up"}
    lan.update(ipv4_addr="192.0.2.1", prefix_len=24)
    found = World(
        Shell(),
        poll(ddns(domain=HOST), interfaces=[row, lan]),
        **{"vpn_add_devices": True, **options},
    )
    found.entry.state = ConfigEntryState.LOADED
    return found


@pytest.fixture(autouse=True)
def store() -> Any:
    MemoryStore.saved = None
    with patch.object(vd, "Store", MemoryStore):
        yield


async def ask(
    env: World, body: Any, *, view: Any = vd.OpenWrtVpnDevicesView, admin: bool = True
) -> tuple[int, dict[str, Any], Any]:
    user = SimpleNamespace(id=ADMIN_ID if admin else USER_ID, is_admin=admin)
    request = MagicMock()
    request.app = {KEY_HASS: env.hass}
    request.get = {KEY_HASS_USER: user}.get
    request.json = AsyncMock(
        side_effect=ValueError if body is None else None, return_value=body
    )
    answer = await view().post(request)
    return answer.status, json.loads(answer.body), answer


def new(**changes: Any) -> dict[str, Any]:
    return {"router": "gw", "tunnel": "wg0", "name": "Handy", "host": HOST, **changes}


def writes(env: World) -> list[str]:
    return [c for c in env.router.commands if "commit" in c]


async def test_a_phone_gets_in_and_its_key_stays_nowhere(caplog: Any) -> None:
    caplog.set_level(logging.DEBUG)
    env = world()
    status, body, answer = await ask(env, new())
    assert (status, answer.headers["Cache-Control"]) == (200, "no-store")
    private = re.search(r"PrivateKey = (\S+)", body["config"])[1]
    assert body["config"] == (
        f"[Interface]\nPrivateKey = {private}\nAddress = 203.0.113.4/32\n\n"
        f"[Peer]\nPublicKey = {SERVER}\nAllowedIPs = 192.0.2.0/24, 203.0.113.0/24\n"
        f"Endpoint = {HOST}:51820\n"
    )
    raw = base64.b64decode(private)
    key = X25519PrivateKey.from_private_bytes(raw).public_key().public_bytes_raw()
    public = base64.b64encode(key).decode()
    [command] = writes(env)
    assert public in command
    assert "203.0.113.4/32" in command
    [(section, kept)] = MemoryStore.saved["gw"].items()
    assert (section, kept["name"], kept["tunnel"]) == (body["id"], "Handy", "wg0")
    everywhere = " ".join(
        [*env.router.commands, json.dumps(MemoryStore.saved), caplog.text]
    )
    assert private not in everywhere
    assert private not in str(env.hass.mock_calls)


async def test_everything_through_home() -> None:
    _, body, _ = await ask(world(), new(everything=True, host=f"{HOST}:5555"))
    assert "AllowedIPs = 0.0.0.0/0, ::/0\n" in body["config"]
    assert "DNS = 203.0.113.1\n" in body["config"]
    assert f"Endpoint = {HOST}:5555\n" in body["config"]


@pytest.mark.parametrize(
    ("body", "code", "status"),
    [
        (None, "invalid_request", 400),
        ([], "invalid_request", 400),
        (new(extra=1), "invalid_request", 400),
        (new(name=""), "invalid_request", 400),
        (new(name="x" * 41), "invalid_request", 400),
        (new(name="a'; reboot '"), "invalid_request", 400),
        (new(name="a\x00b"), "invalid_request", 400),
        (new(host="nur-ein-wort"), "invalid_request", 400),
        (new(host=f"{HOST}:99999"), "invalid_request", 400),
        (new(host=f"{HOST}\nPostUp = x"), "invalid_request", 400),
        (new(router="other"), "not_found", 404),
        (new(tunnel="lan"), "not_found", 404),
        (new(tunnel=["wg0"]), "invalid_request", 400),
    ],
)
async def test_odd_requests_never_reach_the_router(
    body: Any, code: str, status: int
) -> None:
    env = world()
    got, answer, _ = await ask(env, body)
    assert (got, answer["code"]) == (status, code)
    assert env.router.commands == []


async def test_only_administrators_and_only_with_the_option() -> None:
    env = world()
    for view in (vd.OpenWrtVpnDevicesView, vd.OpenWrtVpnDeviceRemoveView):
        assert (await ask(env, new(), view=view, admin=False))[0] == 403
    env = world(vpn_add_devices=False)
    assert (await ask(env, new()))[1]["code"] == "switched_off"
    assert env.router.commands == []


@pytest.mark.parametrize(
    ("facts", "code"),
    [
        ("", "tunnel_off"),
        ("nonsense\n1\n", "not_confirmed"),
        (f"{SERVER}\n0\n", "not_confirmed"),
        (f"{SERVER}\n51820\n0.0.0.0/0 ::/0\n", "tunnel_is_client"),
        (f"{SERVER}\n51820\n203.0.113.0/24\n", "no_address"),
    ],
)
async def test_tunnels_a_phone_cannot_join(facts: str, code: str) -> None:
    env = world()
    env.router.facts = facts
    assert (await ask(env, new()))[1]["code"] == code
    assert writes(env) == []
    assert MemoryStore.saved is None


@pytest.mark.parametrize(
    ("rc", "code"), [(9, "unsaved_changes"), (10, "no_address"), (1, "not_confirmed")]
)
async def test_a_refusal_of_the_router_leaves_no_record(rc: int, code: str) -> None:
    env = world()
    env.router.shell_rc = rc
    assert (await ask(env, new()))[1]["code"] == code
    assert MemoryStore.saved == {}


async def test_without_an_answer_the_record_stays() -> None:
    env = world()
    env.router.shell_rc = -1  # timeout: it may be on the router
    status, body, _ = await ask(env, new())
    assert (status, body["code"]) == (502, "not_confirmed")
    assert len(MemoryStore.saved["gw"]) == 1


async def test_remove_and_the_list_for_the_panel() -> None:
    env = world()
    section = (await ask(env, new()))[1]["id"]
    assert (await ask(env, new()))[1]["code"] == "name_used"
    data = env.coordinator.data
    info = await vd.async_devices(env.hass, env.entry, "wg0", data)
    assert (info["allowed"], info["hosts"]) == (True, [HOST])
    assert [d["name"] for d in info["made_here"]] == ["Handy"]
    other = await vd.async_devices(env.hass, env.entry, "wg1", data)
    assert other["made_here"] == []
    # also with the option off, or when it is gone on the router already
    env.entry.options = {}
    remove = vd.OpenWrtVpnDeviceRemoveView
    for bad in ("ha_vpn_ffffffff", None, ["x"]):
        body = {"router": "gw", "id": bad}
        assert (await ask(env, body, view=remove))[1]["code"] == "not_found"
    body = {"router": "gw", "id": section}
    env.router.shell_rc = 9
    assert (await ask(env, body, view=remove))[1]["code"] == "unsaved_changes"
    assert section in MemoryStore.saved["gw"]
    env.router.shell_rc = 11
    assert (await ask(env, body, view=remove))[0] == 200
    assert MemoryStore.saved == {}


def test_addresses() -> None:
    own = IPv4Interface("203.0.113.1/29")
    used = [IPv4Network(f"203.0.113.{n}/32") for n in (2, 3, 4, 5)]
    assert str(vd.free_address(own, used)) == "203.0.113.6"
    for bad in (None, IPv4Interface("203.0.113.1/32"), IPv4Interface("10.0.0.1/8")):
        with pytest.raises(vd.VpnDeviceError):
            vd.free_address(bad, [])
    with pytest.raises(vd.VpnDeviceError):
        vd.free_address(own, [*used, IPv4Network("203.0.113.6/32")])


def test_a_key_is_a_wireguard_key_and_new_every_time() -> None:
    first, second = vd.new_key(), vd.new_key()
    assert first != second
    raw = base64.b64decode(first[0])
    assert (len(raw), raw[0] & 7, raw[31] >> 6) == (32, 0, 1)


def test_commands_refuse_odd_values_and_touch_own_sections_only() -> None:
    good = ("wg0", "ha_vpn_0123abcd", SERVER, "203.0.113.4", "x")
    remote_shell.add_peer_command(*good)
    for index, value in enumerate(("wg0;x", "wg0", "key", "203.0.113")):
        bad = [*good]
        bad[index] = value
        with pytest.raises(ValueError):
            remote_shell.add_peer_command(*bad)
    for section in ("wg0", "@wireguard_wg0[0]", "ha_vpn_0123abcd2"):
        with pytest.raises(ValueError):
            remote_shell.remove_peer_command("wg0", section)
    with pytest.raises(ValueError):
        remote_shell.tunnel_facts_command("wg0 x")
    assert "private" not in remote_shell.tunnel_facts_command("wg0")


def test_the_routes_are_registered() -> None:
    urls = {view.url for view in _api_views()}
    assert {vd.URL, f"{vd.URL}/remove"} <= urls


def test_the_name_that_points_home_comes_first() -> None:
    data = poll(ddns(domain="b.example.org"), ddns("duck2", domain=HOST))
    assert vd._hosts(None, data) == ["b.example.org", HOST]
    watch = SimpleNamespace(
        verdict=lambda e: "same" if e["domain"] == HOST else "wrong_address"
    )
    assert vd._hosts(watch, data) == [HOST, "b.example.org"]
