"""Wake-on-LAN: packet, targets and route. Nothing leaves the test machine."""

from __future__ import annotations

import socket
from ipaddress import IPv4Address
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_testkit import make_hass as core_make_hass
from homeassistant.helpers.http import KEY_HASS
from test_device_records import ADMIN, OLD, PC, PHONE, USER, entry, fleet, make_records
from test_traffic_views import _auth_middleware, users

from custom_components.openwrt_router import device_views as dv
from custom_components.openwrt_router import wake


def adapter(address: str, prefix: int, *, enabled: bool = True) -> dict[str, Any]:
    return {
        "enabled": enabled,
        "ipv4": [{"address": address, "network_prefix": prefix}],
    }


LAN = adapter("192.0.2.5", 24)
IOT = adapter("198.51.100.5", 25, enabled=False)
LOOP = adapter("127.0.0.1", 8)
TUNNEL = adapter("203.0.113.1", 32)


def test_the_packet() -> None:
    packet = wake.magic_packet(PC)
    assert len(packet) == 102
    assert packet == b"\xff" * 6 + bytes([0, 0, 0x5E, 0, 0x53, 2]) * 16


@pytest.mark.parametrize(
    ("ip", "expected", "near"),
    [
        ("192.0.2.20", ["192.0.2.255"], True),
        # The network of the device counts, enabled in Home Assistant or not.
        ("198.51.100.9", ["192.0.2.255", "198.51.100.127"], True),
        ("203.0.113.77", ["192.0.2.255"], False),
        (None, ["192.0.2.255"], None),
        ("fe80::1", ["192.0.2.255"], None),
    ],
)
def test_targets(ip: str | None, expected: list[str], near: bool | None) -> None:
    found, is_near = wake.targets([LAN, IOT, LOOP, TUNNEL], ip)
    assert [str(a) for a in found] == [*expected, "255.255.255.255"]
    assert is_near is near


def test_one_refused_network_does_not_stop_the_others(monkeypatch) -> None:
    sock = MagicMock()
    sock.__enter__.return_value = sock
    sock.sendto.side_effect = [OSError("unreachable"), 102]
    monkeypatch.setattr(wake.socket, "socket", MagicMock(return_value=sock))
    lan = IPv4Address("192.0.2.255")
    assert wake.send(b"x", [lan, wake.EVERYWHERE]) == 1
    sock.setsockopt.assert_called_once_with(
        socket.SOL_SOCKET, socket.SO_BROADCAST, 1
    )
    assert sock.sendto.call_args.args == (b"x", ("255.255.255.255", 9))


@pytest.fixture
async def client(monkeypatch):
    hass = core_make_hass([entry(**fleet())])
    hass.is_stopping = False
    users(hass)
    await make_records(hass)

    async def run(func, *args):
        return func(*args)

    hass.async_add_executor_job = run
    sender = MagicMock(return_value=2)
    monkeypatch.setattr(wake, "send", sender)
    monkeypatch.setattr(
        wake.network, "async_get_adapters", AsyncMock(return_value=[LAN])
    )
    app = web.Application(middlewares=[_auth_middleware(hass)])
    app[KEY_HASS] = hass
    dv.DeviceWakeView().register(hass, app, app.router)
    async with TestClient(TestServer(app)) as test_client:
        test_client.sender = sender
        yield test_client


URL = f"{dv.URL}/wake"


async def test_an_administrator_wakes_a_known_device(client) -> None:
    answer = await client.post(URL, json={"mac": OLD.upper()}, headers=ADMIN)
    assert (answer.status, await answer.json()) == (200, {"near": True})
    packet, addresses = client.sender.call_args.args
    assert packet == wake.magic_packet(OLD)
    assert [str(a) for a in addresses] == ["192.0.2.255", "255.255.255.255"]


async def test_a_device_known_only_by_its_record(client) -> None:
    mac = "00:00:5e:00:53:44"
    body = {"mac": mac}
    assert (await client.post(URL, json=body, headers=ADMIN)).status == 404
    client.sender.assert_not_called()
    records = dv.async_get_device_records(client.app[KEY_HASS])
    await records.async_update(mac, {"name": "NAS"})
    answer = await client.post(URL, json=body, headers=ADMIN)
    assert (answer.status, await answer.json()) == (200, {"near": None})


@pytest.mark.parametrize(
    ("body", "headers", "status"),
    [
        ({"mac": PC}, USER, 403),
        ({"mac": "x"}, ADMIN, 400),
        ({}, ADMIN, 400),
        ({"mac": PC, "ip": "192.0.2.1"}, ADMIN, 400),
    ],
)
async def test_refused_requests_send_nothing(
    client, body: dict, headers: dict, status: int
) -> None:
    assert (await client.post(URL, json=body, headers=headers)).status == status
    client.sender.assert_not_called()


async def test_nothing_sent_is_an_error(client) -> None:
    client.sender.return_value = 0
    answer = await client.post(URL, json={"mac": PHONE}, headers=ADMIN)
    assert answer.status == 503
    assert (await answer.json())["code"] == "not_sent"
