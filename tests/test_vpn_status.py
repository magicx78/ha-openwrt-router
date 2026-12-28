"""WireGuard status (vpn_status.py): rules, rights, secrecy, router calls.

Routers are simulated: the answer has the shape of ``luci.wireguard
getWgInstances`` (numbers as text, ``off`` and ``(none)``), sent through the
real ``OpenWrtAPI``. Names, keys and addresses are invented.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.http import KEY_HASS

from custom_components.openwrt_router import (
    remote_entities,
    remote_peers,
    vpn_devices,
)
from custom_components.openwrt_router import vpn_status as vs
from custom_components.openwrt_router.api import OpenWrtAPI
from custom_components.openwrt_router.topology_panel import (
    _PANEL_ACCESS_KEY,
    _PANEL_VIEW_DISABLED_KEY,
    _api_views,
)

NOW = 1_800_000_000
PHONE_KEY = "PHONEpublicKEYinventedAAAAAAAAAAAAAAAAAAAAA="
OFFICE_KEY = "OFFICEpublicKEYinventedAAAAAAAAAAAAAAAAAAAA="
SECRET = "SECRETprivateKEYinventedAAAAAAAAAAAAAAAAAAA="


def peer(**changes: Any) -> dict[str, Any]:
    return {
        "name": "Handy",
        "public_key": PHONE_KEY,
        "endpoint": "198.51.100.7:51820",
        "allowed_ips": ["192.0.2.10/32"],
        "latest_handshake": str(NOW - 40),
        "transfer_rx": "1500",
        "transfer_tx": "2500",
        "persistent_keepalive": "25",
        **changes,
    }


def instances(*peers: dict[str, Any], **changes: Any) -> dict[str, Any]:
    wg0 = {
        "name": "wg0",
        "public_key": "ROUTERpublicKEY",
        "listen_port": "51820",
        "fwmark": "off",
        "peers": list(peers) or [peer()],
        **changes,
    }
    return {"wg0": wg0}


def dump(*, up: bool = True, proto: Any = "wireguard") -> list[dict[str, Any]]:
    return [
        {"interface": "br-lan", "logical_name": "lan", "proto": "static"}
        | {"status": "up"},
        {"interface": "wg0", "logical_name": "wg0", "proto": proto}
        | {"status": "up" if up else "down"},
    ]


def make_api(answer: Any, calls: list | None = None) -> OpenWrtAPI:
    """Real client against an uhttpd/rpcd model.

    ``"missing"``: no such ubus object; ``"denied"``: refused by the rights.
    """

    def post(url, json=None, **kwargs):
        obj, method = json["params"][1:3]
        if calls is not None:
            calls.append((obj, method))
        body: dict[str, Any]
        if (obj, method) == ("session", "login"):
            body = {"result": [0, {"ubus_rpc_session": "a" * 32, "timeout": 300}]}
        elif (obj, method) != ("luci.wireguard", "getWgInstances"):
            raise AssertionError(f"unexpected call {obj}/{method}")
        elif answer == "missing":
            body = {"error": {"code": -32000, "message": "Object not found"}}
        elif answer == "denied":
            body = {"error": {"code": -32002, "message": "Access denied"}}
        elif answer == "broken":
            body = {"error": {"code": -32603, "message": SECRET}}
        else:
            body = {"result": [0, answer]}
        resp = AsyncMock()
        resp.status = 200
        resp.json = AsyncMock(return_value={"jsonrpc": "2.0", "id": 1, **body})
        cm = AsyncMock()
        cm.__aenter__ = AsyncMock(return_value=resp)
        cm.__aexit__ = AsyncMock(return_value=False)
        return cm

    session = MagicMock()
    session.post = MagicMock(side_effect=post)
    return OpenWrtAPI(
        host="192.0.2.1",
        port=80,
        username="root",
        password="pw",
        session=session,
        protocol="http",
    )


def make_entry(
    api: Any, interfaces: Any = None, *, fresh: bool = True, **data: Any
) -> SimpleNamespace:
    values = {"localtime": NOW + 3600, "localtime_at": float(NOW), **data}
    coordinator = SimpleNamespace(
        api=api,
        data=SimpleNamespace(
            network_interfaces=dump() if interfaces is None else interfaces, **values
        ),
        last_update_success=fresh,
    )
    return SimpleNamespace(
        entry_id="a",
        title="Hauptrouter",
        data={},
        options={},
        state=ConfigEntryState.LOADED,
        runtime_data=SimpleNamespace(coordinator=coordinator),
    )


def make_hass(*entries: SimpleNamespace, open_to_all: bool = True) -> MagicMock:
    hass = MagicMock()
    hass.data = {_PANEL_ACCESS_KEY: {"a": open_to_all}}
    hass.config_entries.async_entries.return_value = list(entries)
    return hass


class Req(dict):
    def __init__(self, hass: Any, admin: bool) -> None:
        super().__init__()
        self.app = {KEY_HASS: hass}
        self[KEY_HASS_USER] = SimpleNamespace(is_admin=admin, id="user-1")


async def get(hass: Any, *, admin: bool = True) -> Any:
    return await vs.OpenWrtVpnView().get(Req(hass, admin))


async def tunnel(answer: Any, *args: Any, admin: bool = True, **kwargs: Any) -> Any:
    hass = make_hass(make_entry(make_api(answer), *args, **kwargs))
    body = json.loads((await get(hass, admin=admin)).body)
    return body["routers"][0]["tunnels"][0]


@pytest.fixture(autouse=True)
def _clock(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = SimpleNamespace(time=lambda: float(NOW), monotonic=lambda: 1000.0)
    monkeypatch.setattr(vs, "time", fake)
    monkeypatch.setattr(remote_entities, "switch_entity_id", lambda _hass, uid: uid)
    store = SimpleNamespace(async_load=AsyncMock(return_value=None))
    monkeypatch.setattr(vpn_devices, "Store", lambda *_: store)


# --- rules ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("handshake", "connected", "last"),
    [
        (str(NOW), True, NOW),
        (str(NOW - 180), True, NOW - 180),
        (str(NOW - 181), False, NOW - 181),
        (NOW - 90_000, False, NOW - 90_000),
        ("0", False, None),
        (str(NOW + 10), True, NOW),  # clocks a little apart
        (str(NOW + 600), None, None),  # router clock is wrong
        ("", None, None),
        (None, None, None),
        ("-5", None, None),
    ],
)
def test_connected_only_with_a_recent_handshake(
    handshake: Any, connected: bool | None, last: int | None
) -> None:
    found = vs.parse_peer(peer(latest_handshake=handshake), 0.0, float(NOW))
    assert (found["connected"], found["last_handshake"]) == (connected, last)
    assert found["never"] is (handshake == "0")


@pytest.mark.parametrize("zone", [0, 3600, -12_600, 20_700, 50_400])
def test_clock_offset_ignores_the_time_zone(zone: int) -> None:
    assert vs.clock_offset(NOW + zone, float(NOW)) == 0
    assert vs.clock_offset(NOW + zone + 200, float(NOW)) == 200
    assert vs.clock_offset(NOW + zone - 200, float(NOW)) == -200


def test_clock_offset_of_a_clock_far_off_or_unknown() -> None:
    assert vs.clock_offset(1000, float(NOW)) == 1000 - NOW
    assert vs.clock_offset(None, None) == 0


def test_wrong_router_clock_does_not_change_the_age() -> None:
    raw = peer(latest_handshake=str(NOW - 40 - 300))  # router 300 s behind
    found = vs.parse_peer(raw, -300.0, float(NOW))
    assert (found["connected"], found["last_handshake"]) == (True, NOW - 40)


def test_odd_values_are_unknown_and_never_zero() -> None:
    found = vs.parse_peer(
        {
            "transfer_rx": "x",
            "transfer_tx": True,
            "persistent_keepalive": "off",
            "endpoint": "(none)",
            "allowed_ips": "nope",
            "name": "  \x07 ",
        },
        0.0,
        float(NOW),
    )
    assert found["allowed_ips"] == []
    for key in ("name", "rx", "tx", "keepalive", "endpoint", "key_hint", "connected"):
        assert found[key] is None, key


def test_connected_peers_come_first_then_the_latest() -> None:
    answer = instances(
        peer(name="nie", latest_handshake="0"),
        peer(name="alt", latest_handshake=str(NOW - 9000)),
        peer(name="neu", latest_handshake=str(NOW - 900)),
        peer(name="da"),
    )
    (found,) = vs.build_tunnels({"wg0": True}, vs.OK, answer, 0.0, float(NOW))
    assert [p["name"] for p in found["peers"]] == ["da", "neu", "alt", "nie"]


# --- router calls -----------------------------------------------------------------


async def test_full_answer_for_an_administrator() -> None:
    found = await tunnel(instances())
    assert found == {
        "name": "wg0",
        "up": True,
        "status": "ok",
        "listen_port": 51820,
        "problem": False,
        "switch": "a_remote_wg_wg0",
        "open_until": None,
        "access": None,
        "devices": {"allowed": False, "hosts": [], "made_here": []},
        "peers": [
            {
                "name": "Handy",
                "connected": True,
                "never": False,
                "last_handshake": NOW - 40,
                "rx": 1500,
                "tx": 2500,
                "keepalive": 25,
                "id": remote_peers.access_id("wg0", PHONE_KEY),
                "key_hint": "PHONEpub",
                "endpoint": "198.51.100.7:51820",
                "allowed_ips": ["192.0.2.10/32"],
            }
        ],
    }


async def test_router_without_wireguard_is_never_asked() -> None:
    calls: list = []
    hass = make_hass(make_entry(make_api({}, calls), dump(proto="static")))
    assert json.loads((await get(hass)).body)["routers"] == []
    assert calls == []


async def test_unknown_protocols_are_said_and_not_asked() -> None:
    calls: list = []
    interfaces = [{"interface": "wg0", "logical_name": "wg0", "status": "up"}]
    hass = make_hass(make_entry(make_api({}, calls), interfaces))
    (router,) = json.loads((await get(hass)).body)["routers"]
    assert router == {
        "id": "a",
        "name": "Hauptrouter",
        "known": False,
        "tunnels": [],
        "ddns": None,
    }
    assert calls == []


@pytest.mark.parametrize(
    ("answer", "status"),
    [("missing", "missing"), ("denied", "denied"), ("broken", "failed")],
)
async def test_refused_reads_are_told_apart(answer: str, status: str) -> None:
    found = await tunnel(answer)
    assert (found["status"], found["up"], found["peers"]) == (status, True, None)


async def test_unreachable_router_says_nothing_about_the_tunnel() -> None:
    calls: list = []
    for up in (True, False):
        hass = make_hass(make_entry(make_api({}, calls), dump(up=up), fresh=False))
        (router,) = json.loads((await get(hass)).body)["routers"]
        (found,) = router["tunnels"]
        assert (found["status"], found["up"]) == ("unreachable", None)
        assert found["peers"] is None
    assert calls == []


async def test_stopped_tunnel_has_no_peers_and_a_gap_is_unknown() -> None:
    down = await tunnel({}, dump(up=False))
    assert (down["up"], down["peers"]) == (False, [])
    gap = await tunnel({})  # up, but not in the answer
    assert (gap["up"], gap["peers"]) == (True, None)


async def test_several_viewers_cost_one_call(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list = []
    hass = make_hass(make_entry(make_api(instances(), calls)))
    await asyncio.gather(*(get(hass, admin=i % 2 == 0) for i in range(6)))
    assert calls.count(("luci.wireguard", "getWgInstances")) == 1
    monkeypatch.setattr(vs.time, "monotonic", lambda: 1000.0 + vs.CACHE_S)
    await get(hass)
    assert calls.count(("luci.wireguard", "getWgInstances")) == 2


async def test_api_keeps_the_protocol_of_an_interface() -> None:
    api = make_api({})
    raw = {"interface": [{"interface": "wg0", "up": True, "proto": "wireguard"}]}
    api._call = AsyncMock(return_value=raw)
    rows = await api.get_network_interfaces()
    data = SimpleNamespace(network_interfaces=rows)
    assert vs.wireguard_interfaces(data) == {"wg0": True}


# --- rights and secrecy --------------------------------------------------------------


async def test_other_users_get_no_addresses_and_no_key_hint() -> None:
    hass = make_hass(make_entry(make_api(instances(peer(), peer(name=None)))))
    text = (await get(hass, admin=False)).body.decode()
    (router,) = json.loads(text)["routers"]
    (found,) = router["tunnels"]
    assert "listen_port" not in found and "switch" not in found
    assert found["peers"][0]["name"] == "Handy"
    assert set(found["peers"][0]).isdisjoint({"endpoint", "allowed_ips", "key_hint"})
    for private in ("198.51.100.7", "192.0.2.10", "PHONEpub", "51820"):
        assert private not in text
    # the shared answer still has everything for an administrator
    assert "198.51.100.7" in (await get(hass)).body.decode()


async def test_no_key_ever_leaves_even_if_the_router_sends_one() -> None:
    answer = instances(
        peer(preshared_key=SECRET, private_key=SECRET),
        private_key=SECRET,
        qr_code=SECRET,
    )
    hass = make_hass(make_entry(make_api(answer)))
    for admin in (True, False):
        text = (await get(hass, admin=admin)).body.decode()
        assert SECRET not in text
        assert PHONE_KEY not in text
        assert "ROUTERpublicKEY" not in text


async def test_errors_are_logged_without_router_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level("DEBUG")
    await tunnel("broken")
    records = [r for r in caplog.records if r.name == vs.__name__]
    assert records
    assert all(SECRET not in r.getMessage() for r in records)


async def test_access_like_the_other_panel_routes() -> None:
    entry = make_entry(make_api(instances()))
    closed = make_hass(entry, open_to_all=False)
    assert (await get(closed, admin=False)).status == 403
    ok = await get(closed)
    assert ok.status == 200
    assert ok.headers["Cache-Control"] == "no-store"
    closed.data[_PANEL_VIEW_DISABLED_KEY] = True
    assert (await get(closed)).status == 410


def test_route_is_part_of_the_panel() -> None:
    assert vs.URL in [view.url for view in _api_views()]


def test_only_the_reading_method_is_used() -> None:
    from pathlib import Path

    source = Path(vs.__file__).parent
    for name in ("api.py", "vpn_status.py", "acl_provisioning.py"):
        text = (source / name).read_text()
        for method in ("generatePsk", "generateKeyPair", "FromPrivate", "wg showconf"):
            assert method not in text
