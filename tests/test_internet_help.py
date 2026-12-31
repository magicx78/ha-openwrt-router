"""The button "Mein Internet geht nicht" (internet_help.py).

First the rules, then the probes of ``api.py`` on a fake transport, then the
route with simulated routers. Names and addresses are invented.
"""

from __future__ import annotations

import json
import re
import struct
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.http import KEY_HASS

from custom_components.openwrt_router import api as api_mod
from custom_components.openwrt_router import internet_help as ih
from custom_components.openwrt_router import internet_log_engine
from custom_components.openwrt_router.api import DiagRouterPing, DiagTransport
from custom_components.openwrt_router.const import DATA_INTERNET_PAUSE
from custom_components.openwrt_router.internet_log import InternetLog
from custom_components.openwrt_router.pause_model import PauseState
from custom_components.openwrt_router.topology_panel import (
    _PANEL_ACCESS_KEY,
    _PANEL_VIEW_DISABLED_KEY,
    _api_views,
)

MAIN = ih.RouterFact("Hauptrouter", True, True)
FLOOR = ih.RouterFact("Flur", False, True)
MAIN_DOWN = ih.RouterFact("Hauptrouter", True, False)
FLOOR_DOWN = ih.RouterFact("Flur", False, False)


def house(*routers: ih.RouterFact, **facts: Any) -> ih.House:
    values: dict[str, Any] = {"ha_ms": 12.0, "wifi_on": True, "dns_ok": True, **facts}
    return ih.House(routers=routers or (MAIN, FLOOR), **values)


def cause(home: ih.House, **device: Any) -> str:
    return ih.conclude(home, ih.Device(**device))["cause"]


def step(home: ih.House, name: str, **device: Any) -> dict[str, Any]:
    steps = ih.conclude(home, ih.Device(**device))["steps"]
    return next(s for s in steps if s["id"] == name)


# --- rules ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("home", "expected"),
    [
        (ih.House(), "no_router"),
        (house(MAIN_DOWN, FLOOR, ha_ms=None), "main_down"),
        (house(MAIN_DOWN, ha_ms=None), "main_down"),
        (house(MAIN_DOWN, FLOOR_DOWN, ha_ms=None), "all_routers_down"),
        (house(ha_ms=None, line_up=False), "line_down"),
        (house(ha_ms=None, line_up=True, router_online=False), "provider"),
        (house(ha_ms=None, line_up=True), "provider"),
        (house(FLOOR, ha_ms=None), "no_answer"),
        # the test never worked here and the router cannot tell either
        (house(ha_ms=None, line_up=True, ha_test_works=False), "unclear"),
        (
            house(ha_ms=None, line_up=True, ha_test_works=False, router_online=False),
            "provider",
        ),
    ],
)
def test_no_internet_names_the_place(home: ih.House, expected: str) -> None:
    assert cause(home) == expected
    # a phone on mobile data changes nothing about the home
    assert cause(home, online=True) == expected


@pytest.mark.parametrize(
    ("home", "device", "expected"),
    [
        (house(), {}, "ok"),
        (house(), {"online": True, "place": "wifi", "signal": -55}, "ok"),
        (house(), {"online": False}, "device"),
        (house(), {"online": False, "paused": True}, "paused"),
        (house(), {"online": True, "place": "outside"}, "outside"),
        (house(), {"place": "wifi", "signal": -76, "router": "Flur"}, "weak"),
        (house(), {"place": "wifi", "signal": -75, "router": "Flur"}, "ok"),
        (house(wifi_on=False), {}, "wifi_off"),
        (house(wifi_on=False), {"online": True}, "ok"),
        (house(dns_ok=False), {"online": False}, "dns"),
        # the router's name service is not the one this device uses
        (house(dns_ok=False), {"online": True}, "ok"),
        (house(MAIN, FLOOR_DOWN), {}, "router_down"),
        (house(MAIN_DOWN, FLOOR), {}, "main_silent"),
        (house(ha_ms=None, line_up=True, router_online=True), {}, "ha_offline"),
        (
            house(ha_ms=None, router_online=True, ha_test_works=False),
            {},
            "ok",
        ),
        (house(ha_ms=140.0), {}, "slow"),
    ],
)
def test_with_internet_the_rest_is_checked(
    home: ih.House, device: dict[str, Any], expected: str
) -> None:
    assert cause(home, **device) == expected


@pytest.mark.parametrize("line_up", [False, True, None])
def test_a_main_router_that_answers_during_its_update_is_not_restarted(
    line_up: bool | None,
) -> None:
    """Without internet the advice is "restart modem, then main router": not now."""
    home = house(MAIN, FLOOR, ha_ms=None, line_up=line_up, updating=("Hauptrouter",))
    answer = ih.conclude(home, ih.Device())
    assert (answer["cause"], answer["names"]) == ("update_running", ["Hauptrouter"])
    # an access point in an update does not hide the cause
    other = house(MAIN, FLOOR, ha_ms=None, line_up=line_up, updating=("Flur",))
    assert ih.conclude(other, ih.Device())["cause"] != "update_running"


@pytest.mark.parametrize(
    ("home", "names"),
    [
        (house(MAIN_DOWN, FLOOR, ha_ms=None, updating=("Hauptrouter",)), ["Hauptrouter"]),
        (house(MAIN_DOWN, FLOOR, updating=("Hauptrouter",)), ["Hauptrouter"]),
        (house(MAIN, FLOOR_DOWN, updating=("Flur",)), ["Flur"]),
        (
            house(MAIN_DOWN, FLOOR_DOWN, ha_ms=None, updating=("Flur",)),
            ["Flur"],
        ),
    ],
)
def test_a_silent_router_in_a_firmware_update_is_never_unplugged(
    home: ih.House, names: list[str]
) -> None:
    """A router that installs firmware is silent on purpose: wait, never pull the plug."""
    answer = ih.conclude(home, ih.Device())
    assert (answer["cause"], answer["names"]) == ("update_running", names)


def test_an_update_of_another_router_explains_nothing() -> None:
    assert cause(house(MAIN_DOWN, FLOOR, ha_ms=None, updating=("Flur",))) == "main_down"
    # a device's own trouble still comes first
    home = house(MAIN, FLOOR_DOWN, updating=("Flur",))
    assert cause(home, online=False, paused=True) == "paused"
    assert step(house(MAIN_DOWN, ha_ms=None, updating=("Hauptrouter",)), "internet")[
        "value"
    ] == "hidden"


def test_steps_claim_nothing_that_was_not_seen() -> None:
    home = house(MAIN_DOWN, FLOOR, ha_ms=None, wifi_on=None, dns_ok=None)
    assert [s["state"] for s in ih.conclude(home, ih.Device())["steps"]] == [
        "unknown",
        "unknown",
        "bad",
        "unknown",
    ]
    assert step(home, "internet")["value"] == "hidden"
    assert step(home, "router") == {
        "id": "router",
        "state": "bad",
        "down": ["Hauptrouter"],
        "total": 2,
    }
    assert step(house(MAIN, FLOOR_DOWN), "router")["state"] == "warn"
    assert step(house(), "router")["state"] == "ok"


def test_the_panel_has_a_text_for_every_cause() -> None:
    root = Path(ih.__file__).parent
    source = (root / "internet_help.py").read_text(encoding="utf-8")
    rules = source.split("# --- rules (pure)")[1].split("def _device_step")[0]
    causes = set(re.findall(r'(?:return \(?|else )"([a-z_]+)"', rules)) | {"no_router"}
    assert len(causes) == 18
    model = (root / "frontend/topology/src/helpcheck/helpModel.ts").read_text(
        encoding="utf-8"
    )
    assert [c for c in sorted(causes) if f"\n    case '{c}':" not in model] == []


# --- probes ---------------------------------------------------------------------


def answer(payload: bytes, rcode: int) -> bytes:
    return payload[:2] + struct.pack("!HHHHH", 0x8180 | rcode, 1, 0, 0, 0)


def transport(**parts: Any) -> DiagTransport:
    return DiagTransport(**parts)


@pytest.mark.parametrize("error", [OSError, ConnectionRefusedError])
async def test_internet_needs_two_silent_servers_twice(error: type[OSError]) -> None:
    """A firewall that rejects in the server's name is no internet."""
    asked: list[str] = []

    async def connect(host: str, port: int) -> Any:
        asked.append(host)
        raise error

    assert (
        await api_mod.async_help_internet(transport=transport(open_connection=connect))
        is None
    )
    assert asked == ["8.8.8.8", "1.1.1.1"] * 2

    async def second(host: str, port: int) -> Any:
        if host == "8.8.8.8":
            raise TimeoutError
        return MagicMock(), MagicMock(wait_closed=AsyncMock())

    good = await api_mod.async_help_internet(transport=transport(open_connection=second))
    assert good is not None


async def test_a_refused_connection_is_an_answer() -> None:
    async def refuse(host: str, port: int) -> Any:
        raise ConnectionRefusedError

    ms = await api_mod.async_help_reaches(
        "192.0.2.1", 443, transport=transport(open_connection=refuse)
    )
    assert ms is not None


@pytest.mark.parametrize(
    ("local", "outside", "expected"),
    [
        (0, 3, True),
        (0, 0, True),
        (0, 2, False),  # SERVFAIL
        (0, 5, False),  # REFUSED: dnsmasq without a server to ask
        (0, None, False),
        (None, 3, None),  # no resolver there (or not for us)
        (3, 3, True),
    ],
)
async def test_dns_tells_no_resolver_from_a_silent_one(
    local: int | None, outside: int | None, expected: bool | None
) -> None:
    names: list[bytes] = []

    async def exchange(host: str, port: int, payload: bytes, timeout: float) -> bytes:
        assert (host, port) == ("192.0.2.1", 53)
        names.append(payload[12:-5])
        code = local if b"localhost" in payload else outside
        if code is None:
            raise TimeoutError
        return answer(payload, code)

    result = await api_mod.async_help_dns(
        "192.0.2.1", transport=transport(exchange_datagram=exchange)
    )
    assert result is expected
    assert all(b"localhost" in n or b"\x07example\x03com" in n for n in names)


@pytest.mark.parametrize(
    ("pings", "expected"),
    [
        ([DiagRouterPing(sent=3), DiagRouterPing(sent=3, rtts_ms=(9.0,))], True),
        ([DiagRouterPing(sent=3), DiagRouterPing(sent=3)], False),
        ([DiagRouterPing(reason="no_permission")] * 2, None),
    ],
)
async def test_the_router_tests_for_itself(
    monkeypatch: pytest.MonkeyPatch, pings: list[DiagRouterPing], expected: bool | None
) -> None:
    ping = AsyncMock(side_effect=pings)
    monkeypatch.setattr(api_mod, "async_diag_router_ping", ping)
    assert await api_mod.async_help_router_internet(MagicMock()) is expected


# --- route ----------------------------------------------------------------------

WAN_UP = {"connected": True, "wan_found": True, "proto": "dhcp", "ipv4": "203.0.113.9"}
WAN_DOWN = {**WAN_UP, "connected": False, "ipv4": ""}
PHONE = {"mac": "02:00:00:00:00:01", "ip": "192.0.2.50", "ssid": "Test", "signal": -50}


def make_entry(
    rid: str, title: str, host: str, *, wan: Any = None, loaded: bool = True, **data: Any
) -> SimpleNamespace:
    values = {
        "router_info": {"hostname": title},
        "wan_status": wan or {"wan_found": False},
        "clients": [],
        "dhcp_leases": {},
        "arp_table": {},
        "ap_interfaces": [],
        "wifi_radios": [{"ssid": "Test", "enabled": True, "mode": "ap"}],
        **data,
    }
    coordinator = SimpleNamespace(
        api=SimpleNamespace(get_wan_status=AsyncMock(return_value=wan)),
        data=SimpleNamespace(**values),
        last_update_success=True,
    )
    return SimpleNamespace(
        entry_id=rid,
        title=title,
        data={"host": host, "port": 443},
        options={},
        disabled_by=None,
        source="user",
        state=ConfigEntryState.LOADED if loaded else ConfigEntryState.SETUP_RETRY,
        runtime_data=SimpleNamespace(coordinator=coordinator),
    )


def make_hass(*entries: SimpleNamespace, open_to_all: bool = True) -> MagicMock:
    hass = MagicMock()
    hass.data = {_PANEL_ACCESS_KEY: {"a": open_to_all}}
    hass.config.components = set()
    hass.config_entries.async_entries.return_value = list(entries)
    return hass


class Req(dict):
    def __init__(self, hass: Any, admin: bool, body: Any, remote: str) -> None:
        super().__init__()
        self.app = {KEY_HASS: hass}
        self[KEY_HASS_USER] = SimpleNamespace(is_admin=admin, id="user-1")
        self.remote = remote
        self.can_read_body = body is not None
        self._body = body

    async def json(self) -> Any:
        return json.loads(self._body)


async def post(
    hass: Any, body: str | None = None, *, admin: bool = False, remote: str = "::1"
) -> Any:
    return await ih.OpenWrtInternetHelpView().post(Req(hass, admin, body, remote))


@pytest.fixture
def net(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """The network around the simulated routers."""
    world = SimpleNamespace(
        internet=AsyncMock(return_value=12.0),
        reaches=AsyncMock(return_value=3.0),
        router=AsyncMock(return_value=None),
        dns=AsyncMock(return_value=True),
    )
    monkeypatch.setattr(ih, "async_help_internet", world.internet)
    monkeypatch.setattr(ih, "async_help_reaches", world.reaches)
    monkeypatch.setattr(ih, "async_help_router_internet", world.router)
    monkeypatch.setattr(ih, "async_help_dns", world.dns)
    return world


def two(**main: Any) -> tuple[SimpleNamespace, SimpleNamespace]:
    return (
        make_entry("a", "Hauptrouter", "192.0.2.1", **{"wan": WAN_UP, **main}),
        make_entry("b", "Flur", "192.0.2.2", clients=[dict(PHONE)]),
    )


async def test_all_well_and_the_device_is_found(net: SimpleNamespace) -> None:
    response = await post(
        make_hass(*two()), '{"device_online": true}', remote="192.0.2.50"
    )
    body = json.loads(response.body)
    assert response.headers["Cache-Control"] == "no-store"
    assert body["cause"] == "ok"
    assert body["steps"][0] == {
        "id": "device",
        "state": "ok",
        "place": "wifi",
        "router": "Flur",
        "weak": False,
        "paused": False,
        "online": True,
        "stale": False,
        "last_signal": None,
    }
    # with internet the routers are not asked at all
    net.router.assert_not_called()


async def test_line_down_is_read_fresh_and_the_router_need_not_test(
    net: SimpleNamespace,
) -> None:
    net.internet.return_value = None
    entries = two()
    # the last poll still said "connected"
    entries[0].runtime_data.coordinator.api.get_wan_status.return_value = WAN_DOWN
    body = json.loads((await post(make_hass(*entries))).body)
    assert body["cause"] == "line_down"
    net.router.assert_not_called()
    net.dns.assert_not_called()


async def test_home_assistant_alone_without_internet(net: SimpleNamespace) -> None:
    net.internet.return_value = None
    net.router.return_value = True
    body = json.loads((await post(make_hass(*two()))).body)
    assert body["cause"] == "ha_offline"
    assert body["steps"][3] == {
        "id": "internet",
        "state": "ok",
        "value": "router_only",
    }


async def test_silent_main_router_that_never_loaded(
    net: SimpleNamespace,
) -> None:
    net.internet.return_value = None
    net.reaches.side_effect = lambda host, port: None if host == "192.0.2.1" else 2.0
    entries = two(loaded=False)
    body = json.loads((await post(make_hass(*entries))).body)
    assert body["cause"] == "no_answer"
    assert body["steps"][2]["down"] == ["Hauptrouter"]
    # The internet log keeps the main router by its entry, over a restart too.
    hass = make_hass(*entries)
    log = InternetLog()
    log.gateway_ok("a", 1000.0, wan_up=True)
    hass.data[internet_log_engine._DATA_KEY] = SimpleNamespace(
        log=log, report=lambda since, until: log.report(since, until, until)
    )
    body = json.loads((await post(hass)).body)
    assert (body["cause"], body["names"]) == ("main_down", ["Hauptrouter"])


async def test_a_router_that_fails_to_answer_does_not_break_the_check(
    net: SimpleNamespace,
) -> None:
    net.internet.return_value = None
    net.router.side_effect = RuntimeError("secret")
    entries = two()
    entries[0].runtime_data.coordinator.api.get_wan_status.side_effect = OSError
    body = (await post(make_hass(*entries))).body
    assert json.loads(body)["cause"] == "no_answer"
    assert b"secret" not in body


async def test_several_presses_cost_one_round(net: SimpleNamespace) -> None:
    hass = make_hass(*two())
    await post(hass)
    await post(hass, remote="192.0.2.50")
    net.internet.assert_awaited_once()


@pytest.mark.parametrize(
    ("remote", "place"),
    [
        ("192.0.2.50", "wifi"),
        ("::ffff:192.0.2.50", "wifi"),
        ("192.0.2.60", "home"),
        ("192.0.2.61", "home"),
        ("8.8.4.4", "outside"),
        ("203.0.113.9", "unknown"),  # our own public address
        ("10.9.8.7", "unknown"),
        ("2001:4860:4860::8844", "unknown"),
        (None, "unknown"),
        ("junk", "unknown"),
    ],
)
def test_where_the_device_is(remote: str | None, place: str) -> None:
    hass = make_hass(
        *two(
            arp_table={"02:00:00:00:00:02": "192.0.2.60"},
            dhcp_leases={"02:00:00:00:00:03": {"ip": "192.0.2.61", "hostname": "x"}},
        )
    )
    assert ih.find_device(hass, remote, None).place == place


def test_after_roaming_the_fresh_router_counts() -> None:
    first, second = two(clients=[{**PHONE, "signal": -80}])
    first.runtime_data.coordinator.last_update_success = False
    for entries in ((first, second), (second, first)):
        device = ih.find_device(make_hass(*entries), "192.0.2.50", None)
        assert device.router == "Flur"


@pytest.mark.parametrize("old_first", [True, False])
def test_an_old_reading_is_history_and_no_cause(old_first: bool) -> None:
    """A failed poll keeps the old clients: they say where the device was."""
    old, other = two(clients=[{**PHONE, "signal": -87}])
    other.runtime_data.coordinator.data.clients = []
    coordinator = old.runtime_data.coordinator
    entries = (old, other) if old_first else (other, old)

    def look(online: bool | None = None) -> tuple[ih.Device, dict[str, Any]]:
        device = ih.find_device(make_hass(*entries), "192.0.2.50", online)
        return device, ih.conclude(house(MAIN, FLOOR, wifi_on=True, dns_ok=True), device)

    device, answer = look()
    assert (device.signal, device.stale) == (-87, False)
    assert (answer["cause"], answer["steps"][0]["state"]) == ("weak", "warn")

    coordinator.last_update_success = False
    device, answer = look()
    assert (device.signal, device.last_signal, device.stale) == (None, -87, True)
    assert answer["cause"] == "ok"
    first = answer["steps"][0]
    assert (first["state"], first["weak"]) == ("unknown", False)  # no all-clear either
    assert (first["stale"], first["last_signal"]) == (True, -87)
    # what the browser itself found out is current
    assert look(True)[1]["steps"][0]["state"] == "ok"
    assert look(False)[1]["cause"] == "device"

    # the device moved: only its new router counts
    other.runtime_data.coordinator.data.clients = [{**PHONE, "signal": -45}]
    device, answer = look()
    assert (device.router, device.signal, device.stale) == ("Flur", -45, False)
    assert answer["cause"] == "ok"

    # the next poll works again, without a reading
    other.runtime_data.coordinator.data.clients = []
    coordinator.last_update_success = True
    coordinator.data.clients = [{**PHONE, "signal": None}]
    device, answer = look()
    assert (device.signal, device.stale, answer["cause"]) == (None, False, "ok")


def test_a_pause_is_told_although_the_reading_is_old() -> None:
    old, other = two(clients=[{**PHONE, "signal": -87}])
    other.runtime_data.coordinator.data.clients = []
    old.runtime_data.coordinator.last_update_success = False
    hass = make_hass(old, other)
    controller = MagicMock()
    controller.devices = {"d": SimpleNamespace(device_id="d", macs=(PHONE["mac"],))}
    controller.state.return_value = PauseState.PAUSED
    hass.data[DATA_INTERNET_PAUSE] = {"a": controller}
    device = ih.find_device(hass, "192.0.2.50", None)
    assert ih.conclude(house(MAIN, FLOOR), device)["cause"] == "paused"


@pytest.mark.parametrize("table", ["arp_table", "dhcp_leases"])
def test_a_wired_device_from_an_old_answer_gets_no_all_clear(table: str) -> None:
    lines = {
        "arp_table": {"02:00:00:00:00:31": "192.0.2.51"},
        "dhcp_leases": {"02:00:00:00:00:31": {"ip": "192.0.2.51"}},
    }
    old, other = two(**{table: lines[table]})
    setattr(other.runtime_data.coordinator.data, table, {})
    hass = make_hass(old, other)

    def step() -> dict[str, Any]:
        return ih._device_step(ih.find_device(hass, "192.0.2.51", None))

    assert (step()["place"], step()["stale"], step()["state"]) == ("home", False, "ok")
    old.runtime_data.coordinator.last_update_success = False
    assert (step()["stale"], step()["state"]) == (True, "unknown")
    # another router sees it now
    setattr(other.runtime_data.coordinator.data, table, lines[table])
    assert (step()["stale"], step()["state"]) == (False, "ok")


def test_an_address_belongs_to_the_device_that_has_it_now() -> None:
    """The silent router still has the former device, which is paused."""
    old, other = two(clients=[PHONE])
    old.runtime_data.coordinator.last_update_success = False
    other.runtime_data.coordinator.data.clients = []
    other.runtime_data.coordinator.data.arp_table = {"02:00:00:00:00:31": PHONE["ip"]}
    hass = make_hass(old, other)
    controller = MagicMock()
    controller.devices = {"d": SimpleNamespace(device_id="d", macs=(PHONE["mac"],))}
    controller.state.return_value = PauseState.PAUSED
    hass.data[DATA_INTERNET_PAUSE] = {"a": controller}
    device = ih.find_device(hass, PHONE["ip"], None)
    assert (device.place, device.paused, device.stale) == ("home", False, False)


async def test_an_old_answer_does_not_say_the_wifi_is_off(net: SimpleNamespace) -> None:
    off = [{"ssid": "Test", "enabled": False, "mode": "ap"}]
    entries = two(wifi_radios=off)
    entries[1].runtime_data.coordinator.data.wifi_radios = off
    body = json.loads((await post(make_hass(*entries))).body)
    assert body["cause"] == "wifi_off"
    entries[1].runtime_data.coordinator.last_update_success = False
    body = json.loads((await post(make_hass(*entries))).body)
    assert (body["cause"], body["steps"][1]["state"]) == ("ok", "unknown")


def test_the_cloud_is_outside(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ih, "is_cloud_connection", lambda hass: True)
    assert ih.find_device(make_hass(*two()), "127.0.0.1", True).place == "outside"


def test_a_paused_device_is_told_so() -> None:
    hass = make_hass(*two())
    controller = MagicMock()
    controller.devices = {"d": SimpleNamespace(device_id="d", macs=(PHONE["mac"],))}
    controller.state.return_value = PauseState.PAUSED
    hass.data[DATA_INTERNET_PAUSE] = {"a": controller}
    assert ih.find_device(hass, "192.0.2.50", None).paused is True


def test_wifi_and_line_state() -> None:
    def radios(*rows: dict[str, Any]) -> SimpleNamespace:
        return SimpleNamespace(wifi_radios=list(rows), ap_interfaces=[])

    assert ih.wifi_state(radios()) is None
    assert ih.wifi_state(radios({"ssid": "x", "enabled": False})) is False
    assert ih.wifi_state(radios({"ssid": "x", "mode": "sta", "enabled": True})) is None
    both = radios({"ssid": "x", "enabled": False}, {"ssid": "y", "enabled": True})
    assert ih.wifi_state(both) is True
    # rights missing and no SSH: that is no "line down"
    assert ih.line_state({"connected": False, "proto": ""}) is None
    assert ih.line_state(None) is None


@pytest.mark.parametrize("body", ["[]", "nope", '{"device_online": "yes"}'])
async def test_a_bad_body_is_refused(net: SimpleNamespace, body: str) -> None:
    assert (await post(make_hass(*two()), body)).status == 400
    net.internet.assert_not_called()


async def test_rights_like_the_panel(net: SimpleNamespace) -> None:
    closed = make_hass(*two(), open_to_all=False)
    assert (await post(closed)).status == 403
    assert (await post(closed, admin=True)).status == 200
    closed.data[_PANEL_VIEW_DISABLED_KEY] = True
    assert (await post(closed, admin=True)).status == 410
    assert any(isinstance(v, ih.OpenWrtInternetHelpView) for v in _api_views())
