"""802.11s mesh peers for Network Intelligence's router tree (1.59.7).

``api.get_mesh_peers`` reads, for the mesh interfaces of the STA details
only, ``iwinfo assoclist`` (established peers) and ``network.device
status`` (the interface's own MAC), at most every
``MESH_PEERS_REFRESH_INTERVAL`` seconds. A router without a mesh interface
makes no call: the recorded poll of the gateway model is unchanged.

The emulator answers like rpcd on a router with a mesh interface whose UCI
section name differs from its kernel name (as on the real fleet). Every
value is made up (locally administered MACs).
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import full_router_kit as kit

from custom_components.openwrt_router import api as api_module
from custom_components.openwrt_router.api import OpenWrtAPI
from custom_components.openwrt_router.const import MESH_PEERS_REFRESH_INTERVAL

UBUS_OK = 0
UBUS_INVALID_ARGUMENT = 2
UBUS_METHOD_NOT_FOUND = 3

OWN = "02:00:00:00:05:e0"
PEER = "02:00:00:00:07:e0"
STRANGER = "02:00:00:00:09:e0"

# UCI wireless: an AP and a mesh interface (section "mesh_x", kernel "mesh-x")
UCI_WIRELESS = {
    "radio0": {".type": "wifi-device", "band": "2g"},
    "default_radio0": {
        ".type": "wifi-iface",
        "device": "radio0",
        "mode": "ap",
        "ssid": "net",
    },
    "mesh_x": {
        ".type": "wifi-iface",
        "device": "radio0",
        "mode": "mesh",
        "mesh_id": "m",
        "ifname": "mesh-x",
    },
}
ASSOCLIST = {
    "results": [
        {"mac": PEER.upper(), "signal": -56, "mesh plink": "ESTAB"},
        {"mac": STRANGER.upper(), "signal": -80, "mesh plink": "LISTEN"},
    ]
}


def _api(
    calls: list[tuple[str, str, dict]],
    *,
    uci: dict[str, Any] | None = None,
    devices: list[str] | None = None,
    fail: set[tuple[str, str]] | None = None,
) -> OpenWrtAPI:
    def answer(obj: str, method: str, args: dict) -> list[Any]:
        if (obj, method) in (fail or set()):
            return [UBUS_METHOD_NOT_FOUND]
        if (obj, method) == ("session", "login"):
            return [UBUS_OK, {"ubus_rpc_session": "a" * 32, "timeout": 300}]
        if (obj, method) == ("iwinfo", "info"):
            return [UBUS_INVALID_ARGUMENT]  # rpcd without a device
        if (obj, method) == ("uci", "get") and args.get("config") == "wireless":
            return [UBUS_OK, {"values": uci if uci is not None else UCI_WIRELESS}]
        if (obj, method) == ("iwinfo", "devices"):
            return [UBUS_OK, {"devices": devices or ["phy0-ap0", "mesh-x"]}]
        if (obj, method) == ("iwinfo", "assoclist"):
            return [UBUS_OK, ASSOCLIST]
        if (obj, method) == ("network.device", "status"):
            return [UBUS_OK, {"macaddr": OWN.upper()}]
        return [UBUS_METHOD_NOT_FOUND]

    def post(url: str, json: Any = None, **kwargs: Any) -> Any:
        params = (json or {}).get("params", [None, "", "", {}])
        obj, method = params[1], params[2]
        args = params[3] if len(params) > 3 and isinstance(params[3], dict) else {}
        if (obj, method) != ("session", "login"):
            calls.append((obj, method, dict(args)))
        resp = AsyncMock()
        resp.status = 200
        resp.json = AsyncMock(
            return_value={
                "jsonrpc": "2.0",
                "id": 1,
                "result": answer(obj, method, args),
            }
        )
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


async def test_the_uci_fallback_names_the_kernel_device_of_a_mesh_interface() -> None:
    api = _api([])
    sta = await api.get_sta_interface_details()
    assert sta == [
        {
            "ifname": "mesh_x",
            "mode": "mesh",
            "ssid": "",
            "bssid": "",
            "mac": "",
            "signal": None,
            "device": "mesh-x",
        }
    ]


async def test_a_mesh_interface_gives_its_established_peers() -> None:
    calls: list = []
    api = _api(calls)
    sta = await api.get_sta_interface_details()
    calls.clear()
    peers = await api.get_mesh_peers(sta)
    assert peers == [{"ifname": "mesh-x", "mac": OWN, "peers": [PEER]}]
    assert calls == [
        ("iwinfo", "assoclist", {"device": "mesh-x"}),
        ("network.device", "status", {"name": "mesh-x"}),
    ]


async def test_without_a_mesh_interface_no_call() -> None:
    calls: list = []
    api = _api(calls)
    sta = [{"ifname": "wwan", "mode": "sta", "mac": "", "bssid": "", "signal": None}]
    assert await api.get_mesh_peers(sta) == []
    assert await api.get_mesh_peers([]) == []
    assert await api.get_mesh_peers(None) == []
    assert calls == []


async def test_the_peers_are_read_every_refresh_interval_only() -> None:
    calls: list = []
    api = _api(calls)
    sta = [{"ifname": "mesh-x", "mode": "Mesh Point", "mac": OWN}]
    now = 1_000.0
    with patch.object(api_module.time, "monotonic", lambda: now):
        first = await api.get_mesh_peers(sta)
        assert calls == [("iwinfo", "assoclist", {"device": "mesh-x"})]
        first[0]["peers"].append("changed")  # a caller's copy
        now += MESH_PEERS_REFRESH_INTERVAL - 1
        assert await api.get_mesh_peers(sta) == [
            {"ifname": "mesh-x", "mac": OWN, "peers": [PEER]}
        ]
        assert len(calls) == 1
        now += 1
        await api.get_mesh_peers(sta)
        assert len(calls) == 2


async def test_without_a_kernel_name_the_openwrt_mesh_names_are_asked() -> None:
    calls: list = []
    api = _api(calls, devices=["phy0-ap0", "phy1-mesh0", "mesh-other"])
    sta = [{"ifname": "wifinet2", "mode": "mesh", "mac": "", "device": ""}]
    peers = await api.get_mesh_peers(sta)
    assert [p["ifname"] for p in peers] == ["phy1-mesh0"]
    assert calls[0] == ("iwinfo", "devices", {})
    assert ("iwinfo", "assoclist", {"device": "phy1-mesh0"}) in calls


async def test_a_failing_interface_is_skipped() -> None:
    calls: list = []
    api = _api(calls, fail={("iwinfo", "assoclist")})
    sta = [{"ifname": "mesh_x", "mode": "mesh", "mac": "", "device": "mesh-x"}]
    assert await api.get_mesh_peers(sta) == []


async def test_when_every_interface_fails_the_last_answer_stays() -> None:
    """Review P3-1: a failed read does not wipe the peers for 10 minutes;
    the next read comes after the interval, not every poll."""
    calls: list = []
    api = _api(calls)
    sta = [{"ifname": "mesh-x", "mode": "mesh", "mac": OWN}]
    now = 1_000.0
    with patch.object(api_module.time, "monotonic", lambda: now):
        good = await api.get_mesh_peers(sta)
        api_fail = _api(calls, fail={("iwinfo", "assoclist")})
        api._session = api_fail._session
        now += MESH_PEERS_REFRESH_INTERVAL
        assert await api.get_mesh_peers(sta) == good
        n = len(calls)
        now += 1
        assert await api.get_mesh_peers(sta) == good
        assert len(calls) == n


# --- the recorded poll of the gateway model ---------------------------------------


async def test_the_gateway_poll_makes_no_new_call() -> None:
    """The gateway model has no mesh interface: its two full polls make
    exactly the calls they make without ``get_mesh_peers``."""
    from test_unique_ids_snapshot_v1494 import _registry

    async def polls(*, mesh: bool) -> tuple[list, list]:
        hass, _, _ = await _registry()
        hass.async_create_task = MagicMock(
            side_effect=lambda coro, *a, **k: coro.close()
        )
        calls: list = []
        api = kit.make_api(calls)
        if not mesh:
            api.get_mesh_peers = AsyncMock(return_value=[])  # type: ignore[method-assign]
        coordinator = kit.make_coordinator(hass, api)
        data = await kit.full_polls(coordinator)
        return calls, [d.mesh_peers for d in data]

    with_mesh, peers = await polls(mesh=True)
    without, _ = await polls(mesh=False)
    assert with_mesh == without
    assert peers == [[], []]
