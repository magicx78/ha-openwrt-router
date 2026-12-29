"""The walk with a phone: routes, rights, router calls (placement.py).

Routers are simulated; names and addresses are invented.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_testkit import ADMIN_ID, USER_ID, make_hass
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.http import KEY_HASS
from test_traffic_views import _auth_middleware, users

from custom_components.openwrt_router import placement as pl
from custom_components.openwrt_router.api import RfReadError
from custom_components.openwrt_router.const import DATA_PLACEMENT
from custom_components.openwrt_router.topology_panel import _PANEL_ACCESS_KEY

ADMIN = {"X-Test-User": ADMIN_ID}
USER = {"X-Test-User": USER_ID}
PHONE = "02:00:00:00:00:0b"


class Fleet:
    """Two routers; ``heard`` says who lists the phone, how loud, how old."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.calls: list[tuple[str, str]] = []
        self.heard: dict[tuple[str, str], Any] = {}
        self.usteer: Any = {}
        self.others: list[dict[str, Any]] = []
        self.rates: dict[str, Any] = {}

    def clock(self) -> float:
        return self.now

    async def read(self, api: Any, ifname: str) -> dict[str, Any]:
        self.calls.append((api.name, ifname))
        self.now += 0.05
        got = self.heard.get((api.name, ifname))
        if isinstance(got, Exception):
            raise got
        if got is None:
            return {"results": []}
        signal, inactive, joined = got
        row = {"signal": signal, "inactive": inactive, "connected_time": joined}
        row.update(self.rates)
        return {"results": [{"mac": PHONE.upper(), **row}, *self.others]}

    def entry(self, name: str, host: str) -> Any:
        api = SimpleNamespace(
            name=name, get_usteer_clients=AsyncMock(side_effect=lambda: self.usteer)
        )
        ifaces = [
            {"ifname": "phy0-ap0", "ssid": "Beispiel", "band": "2.4g"},
            {"ifname": "phy1-ap0", "ssid": "Beispiel", "band": "5g"},
        ]
        data = SimpleNamespace(ap_interfaces=ifaces, clients=[], dhcp_leases={})
        coordinator = SimpleNamespace(api=api, data=data, last_update_success=True)
        return SimpleNamespace(
            entry_id=name,
            title=name.title(),
            data={"host": host},
            options={},
            source="user",
            disabled_by=None,
            state=ConfigEntryState.LOADED,
            runtime_data=SimpleNamespace(coordinator=coordinator, api=api),
        )


@pytest.fixture
async def home():
    fleet = Fleet()
    entries = [fleet.entry("gateway", "192.0.2.1"), fleet.entry("dach", "192.0.2.2")]
    hass = make_hass(entries)
    hass.config_entries.async_loaded_entries.return_value = entries
    users(hass)
    store = SimpleNamespace(
        async_load=AsyncMock(return_value=None), async_save=AsyncMock()
    )
    placement = pl.Placement(hass, store=store, clock=fleet.clock, read=fleet.read)
    hass.data[DATA_PLACEMENT] = placement
    await placement.async_load()
    app = web.Application(middlewares=[_auth_middleware(hass)])
    app[KEY_HASS] = hass
    for view in pl.VIEWS:
        view().register(hass, app, app.router)
    areas = SimpleNamespace(
        async_list_areas=lambda: [SimpleNamespace(name="Küche")],
    )

    def known(_hass: Any, _entries: Any) -> dict[str, Any]:
        return {PHONE.upper(): {"ha_name": "Handy"}}

    with (
        patch.object(pl.ar, "async_get", return_value=areas),
        patch.object(pl, "_known_devices", side_effect=known),
    ):
        async with TestClient(TestServer(app)) as client:
            client.fleet, client.placement, client.hass = fleet, placement, hass
            client.store, client.entries = store, entries
            yield client


async def sample(home: Any, times: int = 1, **body: Any) -> dict[str, Any]:
    answer: dict[str, Any] = {}
    for _ in range(times):
        home.fleet.now += 1
        response = await home.post(
            f"{pl.URL}/sample", json={"mac": PHONE, **body}, headers=ADMIN
        )
        assert response.status == 200
        answer = await response.json()
    return answer


async def keep(home: Any, name: str) -> Any:
    return await home.post(
        f"{pl.URL}/room", json={"mac": PHONE, "name": name}, headers=ADMIN
    )


async def test_administrators_only_also_for_reading(home) -> None:
    home.hass.data[_PANEL_ACCESS_KEY] = {"e1": True}  # panel open to all
    assert (await home.get(pl.URL, headers=USER)).status == 403
    for path, body in (
        ("sample", {"mac": PHONE}),
        ("room", {"mac": PHONE, "name": "Bad"}),
        ("near", {"id": "a", "near": None}),
        ("remove", {"id": None}),
        ("address", {"address": PHONE}),
    ):
        response = await home.post(f"{pl.URL}/{path}", json=body, headers=USER)
        assert response.status == 403
    assert (await home.get(f"{pl.URL}/load?bytes=9", headers=USER)).status == 403
    assert home.fleet.calls == []


async def test_the_overview_finds_the_phone_by_its_address_without_a_call(home) -> None:
    client = {"mac": PHONE.upper(), "ip": "127.0.0.1", "radio": "phy0-ap0"}
    home.entries[0].runtime_data.coordinator.data.clients.append(client)
    body = await (await home.get(pl.URL, headers=ADMIN)).json()
    assert body["device"] == PHONE
    assert body["devices"] == [
        {
            "mac": PHONE,
            "name": "Handy",
            "vendor": None,
            "private": True,
            "router": "Gateway",
            "quality": "unknown",
            "group": "carried",
        }
    ]
    assert (body["areas"], body["routers"], body["rooms"]) == (["Küche"], 2, [])
    client["ip"] = "192.0.2.50"  # opened from somewhere else
    body = await (await home.get(pl.URL, headers=ADMIN)).json()
    assert body["device"] is None
    assert home.fleet.calls == []


IPHONE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 19_1 like Mac OS X) HomeAssistant"


def join(home: Any, router: int, mac: str, signal: int = -60) -> None:
    client = {"mac": mac.upper(), "radio": "phy0-ap0", "signal": signal}
    home.entries[router].runtime_data.coordinator.data.clients.append(client)


async def test_the_phone_is_found_by_the_address_the_main_router_gave_it(home) -> None:
    """An access point knows no addresses; the lease of the gateway does."""
    join(home, 1, PHONE)
    known = {PHONE.upper(): {"hostname": "Handy", "ip": "127.0.0.1"}}
    with patch.object(pl, "_known_devices", return_value=known):
        body = await (await home.get(pl.URL, headers=ADMIN)).json()
    assert body["device"] == PHONE
    assert "127.0.0.1" not in json.dumps(body)


async def test_phones_come_first_and_name_the_router_that_hears_them_best(home) -> None:
    lamp, iphone, other = "f0:00:5e:00:53:01", "02:00:00:00:00:21", "02:00:00:00:00:22"
    join(home, 0, lamp)
    join(home, 0, other)
    join(home, 0, iphone, -90)  # left behind there some minutes ago
    join(home, 1, iphone, -52)
    known = {
        lamp.upper(): {"hostname": "abc-lampe"},
        iphone.upper(): {"hostname": "iPhone"},
    }
    with patch.object(pl, "_known_devices", return_value=known):
        headers = {**ADMIN, "User-Agent": IPHONE_UA}
        body = await (await home.get(pl.URL, headers=headers)).json()
    assert [(d["mac"], d["group"]) for d in body["devices"]] == [
        (iphone, "likely"),
        (other, "carried"),
        (lamp, "other"),
    ]
    assert (body["devices"][0]["router"], body["devices"][0]["quality"]) == (
        "Dach",
        "good",
    )
    assert body["device"] is None  # there may be more than one iPhone at home


async def test_the_readers_own_tracker_picks_the_phone_but_not_the_tablet(home) -> None:
    join(home, 0, PHONE)
    person = SimpleNamespace(
        attributes={"user_id": ADMIN_ID, "device_trackers": ["device_tracker.p"]}
    )
    entity = SimpleNamespace(platform="openwrt_router", unique_id=PHONE.upper())
    registry = SimpleNamespace(async_get=lambda _entity_id: entity)
    home.hass.states = SimpleNamespace(async_all=lambda _domain: [person])
    known = {PHONE.upper(): {"hostname": "iPhone"}}
    with (
        patch.object(pl, "_known_devices", return_value=known),
        patch.object(pl.er, "async_get", return_value=registry),
    ):
        for agent, device in ((IPHONE_UA, PHONE), ("Mozilla/5.0 (iPad)", None)):
            headers = {**ADMIN, "User-Agent": agent}
            body = await (await home.get(pl.URL, headers=headers)).json()
            assert body["device"] == device


async def test_find_lists_who_joined_just_now_phones_first(home) -> None:
    assert (await home.post(f"{pl.URL}/find", headers=USER)).status == 403
    home.fleet.others = [
        {"mac": "F0:00:5E:00:53:01", "signal": -50, "connected_time": 3},
        {"mac": "F0:00:5E:00:53:02", "signal": -50, "connected_time": 9000},
    ]
    home.fleet.heard = {
        ("gateway", "phy0-ap0"): (-80, 9000, 4000),  # the entry left behind
        ("dach", "phy1-ap0"): (-55, 100, 8),
    }
    body = await (await home.post(f"{pl.URL}/find", headers=ADMIN)).json()
    assert [(d["mac"], d["router"], d["joined_s"]) for d in body["devices"]] == [
        (PHONE, "Dach", 8),
        ("f0:00:5e:00:53:01", "Gateway", 3),
    ]
    assert body["unreadable"] == 0
    calls = len(home.fleet.calls)
    assert calls == 4  # once per access point
    await home.post(f"{pl.URL}/find", headers=ADMIN)  # a second tap at once
    assert len(home.fleet.calls) == calls
    home.fleet.now += 5
    home.fleet.heard["dach", "phy1-ap0"] = RfReadError("x", unsupported=False)
    body = await (await home.post(f"{pl.URL}/find", headers=ADMIN)).json()
    assert body["unreadable"] == 1


async def test_first_all_routers_then_only_the_one_that_serves_the_phone(home) -> None:
    home.fleet.heard = {("dach", "phy1-ap0"): (-58, 100, 900)}
    answer = await sample(home)
    assert (answer["status"], answer["signal"], answer["router"], answer["band"]) == (
        "ok",
        -58,
        "Dach",
        "5g",
    )
    assert len(home.fleet.calls) == 4
    home.fleet.calls.clear()
    await sample(home)
    assert home.fleet.calls == [("dach", "phy1-ap0")]


async def test_after_a_change_of_router_the_old_entry_does_not_count(home) -> None:
    home.fleet.heard = {("gateway", "phy0-ap0"): (-70, 100, 900)}
    await sample(home, 3)
    home.fleet.heard = {
        ("gateway", "phy0-ap0"): (-70, 9000, 909),
        ("dach", "phy1-ap0"): (-55, 100, 2),
    }
    answer = await sample(home)
    assert (answer["router"], answer["signal"], answer["samples"]) == ("Dach", -55, 1)


async def test_an_old_level_is_shown_as_old_and_never_kept(home) -> None:
    home.fleet.heard = {("gateway", "phy0-ap0"): (-60, 30_000, 900)}
    answer = await sample(home, 8)
    assert (answer["status"], answer["samples"]) == ("stale", 0)
    assert (await keep(home, "Bad")).status == 409
    home.store.async_save.assert_not_awaited()


async def test_a_silent_router_is_counted_and_the_other_still_answers(home) -> None:
    down = RfReadError("unreachable", unsupported=False)
    home.fleet.heard = {("dach", f"phy{i}-ap0"): down for i in (0, 1)}
    answer = await sample(home)
    assert (answer["status"], answer["unreadable"]) == ("not_found", 1)
    home.fleet.heard["gateway", "phy1-ap0"] = (-60, 10, 5)
    assert (await sample(home))["status"] == "ok"


async def test_hasty_requests_get_the_last_answer(home) -> None:
    home.fleet.heard = {("gateway", "phy0-ap0"): (-60, 10, 900)}
    await sample(home)
    count = len(home.fleet.calls)
    body = {"mac": PHONE}
    again = await home.post(f"{pl.URL}/sample", json=body, headers=ADMIN)
    assert (await again.json())["samples"] == 1
    assert len(home.fleet.calls) == count


async def test_a_room_is_kept_without_the_phone_and_restart_begins_anew(home) -> None:
    home.fleet.heard = {("gateway", "phy1-ap0"): (-62, 10, 900)}
    await sample(home, 5)
    assert (await keep(home, "Bad")).status == 409
    assert (await sample(home, restart=True))["samples"] == 1
    assert (await sample(home, 5))["samples"] == 6
    body = await (await keep(home, " Bad ")).json()
    [room] = body["rooms"]
    assert (room["name"], room["signal"], room["quality"]) == ("Bad", -62, "good")
    [saved] = home.store.async_save.await_args.args[0]["rooms"]
    assert PHONE not in json.dumps(saved).lower()
    # the same readings never count for the next room
    assert (await keep(home, "Flur")).status == 409


async def test_weak_room_first_measured_again_then_a_place(home) -> None:
    home.fleet.heard = {("gateway", "phy1-ap0"): (-64, 10, 900)}
    await sample(home, 6)
    flur = (await (await keep(home, "Flur")).json())["rooms"][0]["id"]
    home.fleet.heard = {("gateway", "phy1-ap0"): (-82, 10, 960)}
    home.fleet.usteer = {
        PHONE: {
            "hostapd.phy1-ap0": {"connected": True, "signal": -82},
            "192.0.2.2#hostapd.phy1-ap0": {"connected": False, "signal": -60},
        }
    }
    await sample(home, 6, restart=False)
    body = await (await keep(home, "Bad")).json()
    bad = body["rooms"][1]
    assert (bad["better"], bad["confirmed"]) == ("Dach", False)
    assert [a["kind"] for a in body["advice"]] == ["recheck"]

    home.fleet.heard = {("gateway", "phy1-ap0"): (-80, 10, 20)}  # joined anew
    home.fleet.usteer = {}
    await sample(home, 6)
    body = await (await keep(home, "Bad")).json()
    assert [a["kind"] for a in body["advice"]] == ["place_between"]
    near = {"id": bad["id"], "near": flur}
    body = await (await home.post(f"{pl.URL}/near", json=near, headers=ADMIN)).json()
    assert body["advice"][0] == {
        "kind": "place_in",
        "rooms": [bad["id"]],
        "place": flur,
        "router": "Gateway",
    }
    gone = await home.post(f"{pl.URL}/remove", json={"id": None}, headers=ADMIN)
    assert (await gone.json())["rooms"] == []


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("sample", {}),
        ("sample", {"mac": "x"}),
        ("sample", {"mac": PHONE, "restart": 1}),
        ("room", {"mac": PHONE, "name": " "}),
        ("room", {"mac": PHONE, "name": "a", "signal": -30}),
        ("room", {"mac": PHONE, "name": "a", "unsteady": 1}),
        ("remove", {}),
        ("remove", {"id": ""}),
    ],
)
async def test_bad_requests_reach_no_router(home, path, body) -> None:
    response = await home.post(f"{pl.URL}/{path}", json=body, headers=ADMIN)
    assert response.status == 400
    assert home.fleet.calls == []


async def test_unknown_neighbours_are_refused(home) -> None:
    body = {"id": "a", "near": "b"}
    response = await home.post(f"{pl.URL}/near", json=body, headers=ADMIN)
    assert response.status == 404


async def unsteady(home: Any, name: str) -> dict[str, Any]:
    body = {"mac": PHONE, "name": name, "unsteady": True}
    response = await home.post(f"{pl.URL}/room", json=body, headers=ADMIN)
    assert response.status == 200
    return (await response.json())["rooms"][-1]


async def test_a_place_without_wifi_is_kept_as_a_result(home) -> None:
    await sample(home, 3)  # nobody hears the phone
    room = await unsteady(home, "Laube")
    assert (room["lost"], room["quality"], room["router"]) == (True, "poor", "")
    saved = home.store.async_save.await_args.args[0]["rooms"]
    assert PHONE not in json.dumps(saved).lower()


async def test_changing_routers_all_the_time_is_judged_by_what_was_heard(home) -> None:
    async def hop(levels: list[int]) -> None:
        await sample(home, restart=True)
        for i, level in enumerate(levels):
            router = ("gateway", "dach")[i % 2]
            home.fleet.heard = {(router, "phy1-ap0"): (level, 10, 1)}
            await sample(home)

    await hop([-78, -95, -84, -86])
    room = await unsteady(home, "Laube")
    assert (room["lost"], room["signal"], room["router"]) == (True, -85, "Dach")
    home.fleet.heard = {}
    await hop([-55, -60, -58, -57])  # between two good routers all is well
    room = await unsteady(home, "Diele")
    assert (room["lost"], room["quality"]) == (False, "good")


async def test_the_phone_by_its_typed_address(home) -> None:
    """An IP address is looked up in memory, a MAC is taken as it is."""

    async def typed(text: Any) -> tuple[int, dict[str, Any]]:
        response = await home.post(
            f"{pl.URL}/address", json={"address": text}, headers=ADMIN
        )
        return response.status, await response.json()

    old = "02:00:00:00:00:0c"
    known = {old.upper(): {"ip": "192.0.2.50"}, PHONE.upper(): {"ip": "192.0.2.50"}}
    join(home, 0, PHONE)
    with patch.object(pl, "_known_devices", return_value=known):
        # Two leases name the address: the device in the Wi-Fi is meant.
        assert await typed(" 192.0.2.50 ") == (200, {"mac": PHONE})
        assert (await typed("192.0.2.51"))[0] == 404
    assert await typed("02-00-00-00-00-0B") == (200, {"mac": PHONE})
    for bad in ("", "iPhone", "192.0.2", "01:00:5e:00:00:01", 5):
        assert (await typed(bad))[0] == 400
    assert home.fleet.calls == []


async def test_a_reading_names_the_wifi_and_the_link_rate(home) -> None:
    home.fleet.heard["gateway", "phy1-ap0"] = (-50, 10, 5)
    answer = await sample(home)
    assert (answer["ssid"], answer["down_mbps"], answer["up_mbps"]) == (
        "Beispiel",
        None,
        None,
    )
    home.fleet.rates = {"tx": {"rate": 866700}, "rx": {"rate": 6000}}
    answer = await sample(home)
    assert (answer["down_mbps"], answer["up_mbps"]) == (867, 6)


async def test_the_timed_download_has_a_limit_and_asks_no_router(home) -> None:
    for asked, got in (("1", 1), ("100000", 100000), ("99999999", pl.LOAD_MAX_BYTES)):
        response = await home.get(f"{pl.URL}/load?bytes={asked}", headers=ADMIN)
        assert (response.status, len(await response.read())) == (200, got)
        assert response.headers["Cache-Control"] == "no-store"
    for bad in ("-1", "x", "", "1234567890"):
        response = await home.get(f"{pl.URL}/load?bytes={bad}", headers=ADMIN)
        assert response.status == 400
    assert home.fleet.calls == []


async def test_a_room_keeps_what_was_timed_and_what_was_before(home) -> None:
    home.fleet.heard["gateway", "phy1-ap0"] = (-80, 10, 5)
    await sample(home, 6)
    body = {"mac": PHONE, "name": "Bad", "speed_mbps": 41.26, "ping_ms": 9}
    response = await home.post(f"{pl.URL}/room", json=body, headers=ADMIN)
    room = (await response.json())["rooms"][0]
    assert (room["speed_mbps"], room["ping_ms"], room["jitter_ms"]) == (41.3, 9.0, None)
    assert room["before"] is None and "change" not in room
    home.fleet.heard["gateway", "phy1-ap0"] = (-60, 10, 5)
    await sample(home, 6)
    room = (await (await keep(home, "Bad")).json())["rooms"][0]
    assert (room["signal"], room["before"]["signal"], room["change"]) == (
        -60,
        -80,
        "better",
    )
    assert (room["before"]["quality"], room["before"]["speed_mbps"]) == ("poor", 41.3)
    assert room["speed_mbps"] is None
    for bad in (-1, "5", True, 1e9):
        response = await home.post(
            f"{pl.URL}/room", json={**body, "ping_ms": bad}, headers=ADMIN
        )
        assert response.status == 400
