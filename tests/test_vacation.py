"""Holiday mode (vacation_model, vacation_engine, vacation_views, vacation_entities).

The simulated routers of the night rest test, with port forwards next to them:
a ``PortController`` whose api keeps what really holds on the router. A
"restart" is new controllers on the same stores.
"""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_testkit import MemoryStore
from homeassistant.components.http import (
    KEY_AUTHENTICATED,
    KEY_HASS,
    KEY_HASS_USER,
)
from homeassistant.exceptions import HomeAssistantError
from test_night_rest import GUEST, SavingStore, World, client, radio

from custom_components.openwrt_router import fleet
from custom_components.openwrt_router import night_engine as ne
from custom_components.openwrt_router import remote_ports as rp
from custom_components.openwrt_router import vacation_engine as ve
from custom_components.openwrt_router import vacation_entities as vs
from custom_components.openwrt_router import vacation_model as vm
from custom_components.openwrt_router import vacation_views as vv
from custom_components.openwrt_router.topology_panel import _PANEL_ACCESS_KEY

PHONE = "service:mobile_app_phone"
AWAY = vm.VacationConfig(networks=("Gast",))


class Ports:
    """The port forwards of one router, as ``PortController`` shows them."""

    def __init__(self, world: Trip, entry_id: str, rows: dict[str, bool]) -> None:
        self.world, self.entry_id, self.truth = world, entry_id, dict(rows)
        self.fail: Exception | None = None
        self.readable = True
        self.writes: list[tuple[str, bool]] = []
        self.more: dict[str, dict[str, Any]] = {}

    @property
    def rows(self) -> dict[str, dict[str, Any]]:
        return {
            key: {
                "key": key,
                "kind": "redirect",
                "name": f"N-{key}",
                "enabled": on,
                "to": ["10.0.0.9"],
                "ports": [(5000, 5000)],
                **self.more.get(key, {}),
            }
            for key, on in self.truth.items()
        }

    async def async_set(self, key: str, enabled: bool, context: Any) -> None:
        self.writes.append((key, enabled))
        if self.fail is not None:
            raise self.fail
        if key not in self.truth:
            raise rp.PortRuleGoneError("gone")
        self.truth[key] = enabled


class Trip(World):
    """The routers of the night rest test and a holiday."""

    def __init__(self) -> None:
        super().__init__()
        self.vstore = SavingStore()
        self.trip: ve.Vacation = None  # type: ignore[assignment]
        self.epoch = 1_800_000_000.0
        self.ports: dict[str, Ports] = {}
        self.sent: list[tuple[str, dict[str, Any]]] = []
        self.send_error: Exception | None = None
        self.internet: dict[str, Any] | None = None
        self.shown: list[str] = []
        self.hass.config.external_url = None
        self.hass.config.components = set()
        self.hass.services = MagicMock()
        self.hass.services.async_services_for_domain.return_value = {
            "mobile_app_phone": None,
            "persistent_notification": None,
        }
        self.hass.services.async_call = AsyncMock(side_effect=self._send)
        self.hass.states = MagicMock()
        self.hass.states.async_all.return_value = []

    async def _send(self, _domain: str, name: str, data: Any, blocking: bool) -> None:
        if self.send_error is not None:
            raise self.send_error
        self.sent.append((name, data))

    async def start(self, config: Any = None) -> None:
        self.issues.clear()  # repair hints do not outlive a restart
        self.trip = self.hass.data[ve.DATA_KEY] = ve.Vacation(
            self.hass,
            store=self.vstore,
            monotonic=lambda: self.mono,
            now=lambda: self.epoch,
        )
        await self.trip.async_start()
        await super().start(config)
        self.night.own_ip = "10.0.0.2"

    def with_ports(self, entry_id: str, **rows: bool) -> Ports:
        ports = self.ports[entry_id] = Ports(self, entry_id, rows)
        self.hass.data.setdefault(rp._DATA_KEY, {})[entry_id] = ports
        return ports

    async def minute(self, *offline: str) -> None:
        await super().minute(*offline)
        self.trip._on_minute()
        await self.settle()

    async def wait(self, minutes: int, *offline: str) -> None:
        for _ in range(minutes):
            self.epoch += 60
            await super().wait(1, *offline)

    async def go(self, hour: int, minute: int = 0, *offline: str) -> None:
        before = self.when
        await super().go(hour, minute, *offline)
        self.epoch += (self.when - before).total_seconds()

    async def leave(
        self, config: vm.VacationConfig = AWAY, until: float | None = None
    ) -> None:
        await self.trip.async_begin(config, until)
        await self.settle()
        await self.wait(1)

    async def back(self) -> None:
        self.trip.end()
        await self.settle()
        await self.wait(1)

    def port(self, key: str, entry_id: str = "gw") -> vm.PortRef:
        return vm.PortRef(entry_id, key, f"N-{key}")

    @property
    def kinds(self) -> list[str]:
        return [n.kind for n in self.trip.news]


@pytest.fixture
def trip() -> Iterator[Trip]:
    world = Trip()

    async def no_pause(_seconds: float) -> None:
        return None

    log = SimpleNamespace(report=lambda *_: world.internet)
    with (
        patch.object(ne, "local_macs", return_value=frozenset()),
        patch.object(ne, "_async_pause", no_pause),
        patch(
            "custom_components.openwrt_router.night_views.dr.async_get",
            return_value=SimpleNamespace(devices=[]),
        ),
        patch.object(ne, "async_track_time_change"),
        patch.object(ve, "async_track_time_change"),
        patch.object(ve, "async_dispatcher_send"),
        patch.object(
            ne,
            "async_raise_issue",
            side_effect=lambda _h, i, *a: world.issues.update({i: a[-1]}),
        ),
        patch.object(
            ve,
            "async_raise_issue",
            side_effect=lambda _h, i, *a: world.issues.update({i: a[-1]}),
        ),
        patch.object(
            ne, "async_clear_issue", side_effect=lambda _h, i: world.issues.pop(i, 0)
        ),
        patch.object(
            ve, "async_clear_issue", side_effect=lambda _h, i: world.issues.pop(i, 0)
        ),
        patch.object(ve.Vacation, "_show", lambda _s, _t, _x, i: world.shown.append(i)),
        patch(
            "custom_components.openwrt_router.internet_log_engine.async_get_internet_log",
            side_effect=lambda _h: None if world.internet is None else log,
        ),
        patch(
            "homeassistant.components.network.async_get_source_ip",
            AsyncMock(return_value="10.0.0.2"),
        ),
    ):
        yield world


async def two_routers(trip: Trip, config: Any = None) -> None:
    trip.router("gw", radio("g1"), radio("h1", "Heim"))
    trip.router("ap", radio("g2"), radio("h2", "Heim"))
    await trip.start(config)


def all_on(trip: Trip) -> bool:
    return all(r["enabled"] for radios in trip.truth.values() for r in radios)


# --- networks ---------------------------------------------------------------------------


async def test_nothing_happens_without_a_holiday(trip: Trip) -> None:
    await two_routers(trip)
    await trip.wait(3)
    assert trip.writes == [] and trip.trip.config is None and trip.trip.news == []


async def test_only_the_chosen_network_is_off_until_the_return(trip: Trip) -> None:
    await two_routers(trip)
    await trip.leave()
    assert not trip.on("gw", "g1") and not trip.on("ap", "g2")
    assert trip.on("gw", "h1") and trip.on("ap", "h2")
    await trip.wait(60)
    assert not trip.on("gw", "g1")
    assert len(trip.writes) == 2
    await trip.back()
    await trip.wait(2)
    assert all_on(trip)
    assert trip.night.held == {}


async def test_restart_and_power_cut_on_the_day_of_return(trip: Trip) -> None:
    await two_routers(trip)
    await trip.leave(until=trip.epoch + 3600)
    trip.epoch += 7200
    trip.mono += 7200
    await trip.start()  # Home Assistant was off when the holiday ended
    assert trip.trip.active
    await trip.wait(3, "ap")
    assert not trip.trip.active
    assert trip.on("gw", "g1") and not trip.on("ap", "g2")
    await trip.start()  # and once more before the last router is back
    await trip.wait(20, "ap")
    assert not trip.on("ap", "g2")
    await trip.wait(20)
    assert all_on(trip)


async def test_a_restart_in_the_middle_switches_nothing(trip: Trip) -> None:
    await two_routers(trip)
    await trip.leave()
    trip.writes.clear()
    await trip.start()
    await trip.wait(10)
    assert trip.writes == []
    assert not trip.on("gw", "g1")


async def test_a_lost_store_brings_the_networks_back(trip: Trip) -> None:
    await two_routers(trip)
    await trip.leave()
    trip.vstore = SavingStore()
    await trip.start()
    await trip.wait(5)
    assert all_on(trip)


async def test_nothing_is_switched_when_the_holiday_cannot_be_saved(trip: Trip) -> None:
    await two_routers(trip)
    trip.vstore.broken = True
    with pytest.raises(OSError):
        await trip.trip.async_begin(AWAY, None)
    await trip.wait(3)
    assert not trip.trip.active and trip.writes == []


async def test_what_was_off_before_stays_off(trip: Trip) -> None:
    trip.router("gw", radio("g1", on=False), radio("h1", "Heim"))
    await trip.start()
    await trip.leave()
    await trip.wait(5)
    await trip.start()
    await trip.back()
    await trip.wait(5)
    assert trip.writes == []


async def test_switched_on_by_hand_stays_on(trip: Trip) -> None:
    await two_routers(trip)
    await trip.leave()
    await trip.wait(6)
    trip.by_hand("gw", "g1", True)
    trip.set("ap", "g2", True)  # at the router itself
    await trip.wait(30)
    assert all_on(trip)
    await trip.start()
    await trip.wait(5)
    assert all_on(trip)


async def test_together_with_the_night_rest(trip: Trip) -> None:
    await two_routers(trip, GUEST)
    await trip.go(20)
    await trip.leave()
    await trip.go(23)
    await trip.go(7)
    assert not trip.on("gw", "g1")  # the morning does not end the holiday
    await trip.go(23, 30)
    await trip.back()
    await trip.wait(3)
    assert not trip.on("gw", "g1")  # the return does not end the night
    await trip.go(7)
    assert all_on(trip)
    assert trip.night.held == {}


async def test_switched_on_for_the_holiday_still_rests_at_night(trip: Trip) -> None:
    await two_routers(trip, GUEST)
    await trip.leave()
    await trip.wait(6)
    trip.by_hand("gw", "g1", True)
    await trip.wait(3)
    await trip.go(23)
    assert not trip.on("gw", "g1")
    await trip.go(7)
    assert trip.on("gw", "g1") and not trip.on("ap", "g2")


# --- port forwards ----------------------------------------------------------------------


async def test_ports_close_and_open_again(trip: Trip) -> None:
    await two_routers(trip)
    ports = trip.with_ports("gw", nas=True, cam=True, old=False)
    chosen = (trip.port("nas"), trip.port("old"))
    await trip.leave(vm.VacationConfig(ports=chosen))
    assert ports.truth == {"nas": False, "cam": True, "old": False}
    await trip.start()
    await trip.wait(5)
    assert ports.writes == [("nas", False)]
    await trip.back()
    assert ports.truth == {"nas": True, "cam": True, "old": False}
    assert trip.trip.held == {}


async def test_a_port_is_opened_until_it_works(trip: Trip) -> None:
    await two_routers(trip)
    ports = trip.with_ports("gw", nas=True)
    await trip.leave(vm.VacationConfig(ports=(trip.port("nas"),)))
    ports.fail = HomeAssistantError("no")
    await trip.back()
    await trip.wait(20)
    assert trip.issues[ve.ISSUE_PORTS_CLOSED] == {"ports": "N-nas (T-gw)"}
    await trip.start()
    ports.fail = None
    await trip.wait(20)
    assert ports.truth["nas"] and trip.trip.held == {}
    assert ve.ISSUE_PORTS_CLOSED not in trip.issues


async def test_a_crash_between_record_and_write_of_a_port(trip: Trip) -> None:
    await two_routers(trip)
    ports = trip.with_ports("gw", nas=True)
    ports.fail = RuntimeError("cut off")
    await trip.leave(vm.VacationConfig(ports=(trip.port("nas"),)))
    ports.truth["nas"] = False  # it arrived all the same
    ports.fail = None
    await trip.start()
    await trip.back()
    assert ports.truth["nas"]


async def test_a_port_opened_meanwhile_stays_open(trip: Trip) -> None:
    await two_routers(trip)
    ports = trip.with_ports("gw", nas=True)
    await trip.leave(vm.VacationConfig(ports=(trip.port("nas"),)))
    ports.truth["nas"] = True
    await trip.wait(10)
    assert ports.truth["nas"] and ports.writes == [("nas", False)]


async def test_a_deleted_port_is_told_and_forgotten(trip: Trip) -> None:
    await two_routers(trip)
    ports = trip.with_ports("gw", nas=True)
    await trip.leave(vm.VacationConfig(ports=(trip.port("nas"),)))
    del ports.truth["nas"]
    await trip.back()
    assert trip.trip.held == {} and vm.NEWS_PORT_GONE in trip.kinds


async def test_a_port_that_became_needed_is_not_closed(trip: Trip) -> None:
    await two_routers(trip)
    ports = trip.with_ports("gw", nas=True)
    ports.more["nas"] = {"to": ["10.0.0.2"]}
    await trip.leave(vm.VacationConfig(ports=(trip.port("nas"),)))
    assert ports.writes == []


async def test_a_removed_router_gets_its_ports_back(trip: Trip) -> None:
    await two_routers(trip)
    trip.with_ports("gw", nas=True)
    await trip.leave(vm.VacationConfig(ports=(trip.port("nas"),)))
    with patch.object(rp.PortController, "async_set", AsyncMock()) as put:
        await trip.trip.async_forget_router("gw", MagicMock())
    put.assert_awaited_once_with("nas", True, None)
    assert trip.trip.held == {} and trip.shown == []


@pytest.mark.parametrize(
    ("row", "url", "why"),
    [
        ({}, None, None),
        ({"kind": "rule"}, None, "router"),
        ({"to": []}, None, "router"),
        ({"to": ["10.0.0.2"]}, None, "home_assistant"),
        ({"ports": [(443, 443)]}, None, "home_assistant"),
        ({"ports": [(443, 443)]}, "https://a.example:8443", None),
        ({"ports": [(8000, 9000)]}, "https://a.example:8443", "home_assistant"),
        ({"ports": [(443, 443)]}, "https://a.example", "home_assistant"),
        ({"ports": None}, None, "home_assistant"),
        ({"ports": [(5000, 5000)]}, "http://[broken", None),
        ({"ports": [(80, 80)]}, "https://a.example", "certificate"),
        ({"ports": [(80, 80)]}, "http://a.example", "home_assistant"),
    ],
)
def test_the_way_home_stays_open(row: Any, url: str | None, why: str | None) -> None:
    base = {"kind": "redirect", "to": ["10.0.0.9"], "ports": [(5000, 5000)]}
    assert vm.port_block({**base, **row}, "10.0.0.2", url) == why


def test_without_the_own_address_no_port_closes() -> None:
    row = {"kind": "redirect", "to": ["10.0.0.9"], "ports": [(5000, 5000)]}
    assert vm.port_block(row, None, None) == "home_assistant"


# --- messages ---------------------------------------------------------------------------


def down(trip: Trip, *routers: str, minutes: int = 0, all_: bool = False) -> None:
    since = ve.dt_util.utc_from_timestamp(trip.epoch - 60 * minutes)
    view = fleet.OutageView(
        fleet_since=since if all_ else None,
        down={r: fleet.RouterOutage(since, "timeout", True) for r in routers},
    )
    tracker = SimpleNamespace(snapshot=lambda: view)
    trip.hass.data[fleet._DATA_KEY] = tracker


async def test_a_router_is_told_once_and_when_it_is_back(trip: Trip) -> None:
    await two_routers(trip)
    await trip.leave(vm.VacationConfig(notify=(PHONE,)))
    down(trip, "ap", minutes=5)
    await trip.wait(1, "ap")
    assert trip.sent == []
    down(trip, "ap", minutes=20)
    await trip.wait(2, "ap")
    assert [d["title"] for _, d in trip.sent] == ["Router antwortet nicht"]
    assert "T-ap" in trip.sent[0][1]["message"]
    down(trip)  # a restart forgets who was down
    await trip.start()
    await trip.wait(2, "ap")
    assert len(trip.sent) == 1
    await trip.wait(2)
    assert [d["title"] for _, d in trip.sent][1:] == ["Router läuft wieder"]


async def test_all_routers_down_is_one_message(trip: Trip) -> None:
    await two_routers(trip)
    await trip.leave()
    down(trip, "gw", "ap", minutes=30, all_=True)
    await trip.wait(3, "gw", "ap")
    assert trip.kinds == [vm.NEWS_ALL_DOWN]
    down(trip)
    await trip.wait(2)
    assert trip.kinds == [vm.NEWS_ALL_DOWN, vm.NEWS_ALL_BACK]
    assert trip.shown == [
        f"{ve.NOTIFICATION_ID}_all_down",
        f"{ve.NOTIFICATION_ID}_all_back",
    ]


async def test_internet_messages_wait_until_it_is_back(trip: Trip) -> None:
    await two_routers(trip)
    await trip.leave(vm.VacationConfig(notify=(PHONE,)))
    outage = {"start": trip.epoch, "end": None, "offline_s": 60}
    trip.internet = {"now": "offline", "outages": [outage]}
    trip.trip._tell(vm.NEWS_SECURITY, {"title": "X"})
    await trip.wait(8)
    assert trip.sent == []
    outage.update(end=trip.epoch, offline_s=480)
    trip.internet["now"] = "online"
    trip.internet["outages"].append(
        {"start": trip.epoch + 1, "end": trip.epoch + 60, "offline_s": 59}
    )
    await trip.wait(3)
    assert [d["title"] for _, d in trip.sent] == [
        "Sicherheit: bitte ansehen",
        "Internet war weg",
    ]
    assert "etwa 8 min" in trip.sent[1][1]["message"]


async def test_a_message_is_tried_again(trip: Trip) -> None:
    await two_routers(trip)
    trip.send_error = HomeAssistantError("no")
    await trip.leave(vm.VacationConfig(notify=(PHONE,)))
    trip.trip._tell(vm.NEWS_SECURITY, {"title": "X"})
    await trip.wait(5)
    trip.send_error = None
    await trip.start()
    await trip.wait(1)
    assert len(trip.sent) == 1
    await trip.wait(20)
    assert len(trip.sent) == 1


async def test_new_devices_are_told_but_not_all_day(trip: Trip) -> None:
    await two_routers(trip)
    event = SimpleNamespace(
        data={"hostname": None, "vendor": None, "ssid": "Heim", "router": "T-gw"}
    )
    trip.trip._on_new_device(event)
    assert trip.trip.news == []  # nobody is away
    await trip.leave(vm.VacationConfig(notify=(PHONE,)))
    for _ in range(vm.NEW_DEVICES_PER_DAY + 3):
        trip.trip._on_new_device(event)
    await trip.settle()
    await trip.wait(1)
    assert len(trip.sent) == vm.NEW_DEVICES_PER_DAY
    assert trip.sent[0][1]["message"].startswith("Ein Gerät ohne Namen")
    await trip.back()
    assert trip.trip.last["devices"] == vm.NEW_DEVICES_PER_DAY + 3


async def test_only_new_serious_hints(trip: Trip) -> None:
    await two_routers(trip)

    def hint(severity: str, title: str) -> dict[str, str]:
        return {"status": "open", "severity": severity, "title": title}

    center = SimpleNamespace(enabled=True, incidents={"a": hint("critical", "alt")})
    with patch(
        "custom_components.openwrt_router.security_center.async_get_security_center",
        return_value=center,
    ):
        await trip.leave()
        await trip.wait(2)
        assert trip.kinds == []
        center.incidents |= {"b": hint("warning", "w"), "c": hint("critical", "neu")}
        await trip.wait(3)
    assert [n.data["title"] for n in trip.trip.news] == ["neu"]


@pytest.mark.parametrize("language", ["de", "en"])
def test_every_message_has_words(language: str) -> None:
    kinds = [v for k, v in vars(vm).items() if k.startswith("NEWS_")]
    assert set(kinds) == set(vm._TEXT[language])
    for kind in kinds:
        title, text = vm.message(vm.News(0, kind, {}), language, None)
        assert title and "{" not in text


# --- others that look ---------------------------------------------------------------------


async def test_the_channel_choice_waits(trip: Trip) -> None:
    from custom_components.openwrt_router import wifi_tune_engine as wt

    await two_routers(trip)
    choice = wt.AutoChannel(trip.hass, store=MemoryStore())
    choice.enabled = True
    with patch.object(choice, "_released", return_value=True):
        await trip.leave()
        found = await choice.async_run(wt.TRIGGER_NIGHT)
    assert found["result"] == wt.RESULT_VACATION


# --- the panel --------------------------------------------------------------------------


@pytest.fixture
async def panel(trip: Trip) -> Any:
    @web.middleware
    async def login(request: web.Request, handler: Any) -> Any:
        request[KEY_AUTHENTICATED] = True
        request[KEY_HASS_USER] = SimpleNamespace(
            is_admin="user" not in request.headers, id="u"
        )
        return await handler(request)

    app = web.Application(middlewares=[login])
    app[KEY_HASS] = trip.hass
    views: list[Any] = []
    trip.hass.http = SimpleNamespace(register_view=views.append)
    vv.async_register_vacation_views(trip.hass)
    for view in views:
        view.register(trip.hass, app, app.router)
    async with TestClient(TestServer(app)) as http:
        yield http


BODY = {"networks": ["Gast"], "ports": [], "notify": [], "until": None}


async def test_routes(trip: Trip, panel: Any) -> None:
    await two_routers(trip)
    ports = trip.with_ports("gw", nas=True, web=True)
    ports.more["web"] = {"ports": [(443, 443)]}
    found = await (await panel.get(vv.URL)).json()
    assert not found["active"] and not found["set_up"]
    assert [(n["ssid"], n["blocked"]) for n in found["networks"]] == [
        ("Gast", None),
        ("Heim", None),
    ]
    assert [(p["key"], p["blocked"]) for p in found["ports"]] == [
        ("nas", None),
        ("web", "home_assistant"),
    ]
    assert found["targets"] == [{"id": PHONE, "name": "phone"}]
    assert found["vpn"] == "none"

    body = {**BODY, "ports": [{"entry_id": "gw", "key": "nas"}], "notify": [PHONE]}
    found = await (await panel.post(f"{vv.URL}/start", json=body)).json()
    assert found["active"]
    await trip.settle()
    await trip.wait(1)
    found = await (await panel.get(vv.URL)).json()
    assert found["off"] == {"networks": ["Gast"], "ports": ["N-nas"]}
    trip.hass.data[_PANEL_ACCESS_KEY] = {"gw": True}  # panel open to all
    seen = await (await panel.get(vv.URL, headers={"user": "1"})).json()
    assert set(seen) == {"active", "since", "until", "waking", "can_manage"}

    found = await (await panel.post(f"{vv.URL}/stop")).json()
    assert not found["active"] and found["waking"] and found["last"]["internet"] == 0
    await trip.settle()
    await trip.wait(2)
    found = await (await panel.get(vv.URL)).json()
    assert not found["waking"]
    assert found["chosen"]["networks"] == ["Gast"]
    found = await (await panel.post(f"{vv.URL}/dismiss")).json()
    assert found["last"] is None and found["news"] == []


async def test_what_must_run_is_refused(trip: Trip, panel: Any) -> None:
    trip.router(
        "gw",
        radio("g1"),
        radio("h1", "Heim"),
        radio("i1", "IoT"),
        clients=[
            client("aa:bb:cc:00:00:01", "IoT", hostname="cam"),
            client("aa:bb:cc:00:00:02", "Gast", ip="127.0.0.1"),
        ],
    )
    ports = trip.with_ports("gw", web=True)
    ports.more["web"] = {"to": ["10.0.0.2"]}
    await trip.start()

    async def refused(**more: Any) -> tuple[int, Any]:
        answer = await panel.post(f"{vv.URL}/start", json={**BODY, **more})
        body = await answer.json()
        return answer.status, (body.get("code"), body.get("names"))

    with patch.object(
        vv,
        "night_devices",
        return_value={
            "IoT": {"count": 1, "night": [{"name": "cam", "why": "x"}], "ips": set()},
            "Gast": {"count": 1, "night": [], "ips": {"127.0.0.1"}},
        },
    ):
        assert await refused(networks=["IoT"]) == (409, ("blocked", ["IoT"]))
        assert await refused() == (409, ("blocked", ["Gast"]))
        key = [{"entry_id": "gw", "key": "web"}]
        assert await refused(networks=[], ports=key) == (409, ("blocked", ["N-web"]))
    assert await refused(networks=["Heim", "IoT"]) == (
        409,
        ("last_network", ["Heim", "IoT"]),
    )
    assert (await refused(until="2020-01-01T00:00:00"))[0] == 400
    assert (await refused(until="soon"))[0] == 400
    answer = await panel.post(f"{vv.URL}/start", json=BODY, headers={"user": "1"})
    assert answer.status == 403
    assert not trip.trip.active and trip.writes == []


async def test_the_test_message(trip: Trip, panel: Any) -> None:
    await two_routers(trip)

    async def test(*targets: str) -> bool:
        answer = await panel.post(f"{vv.URL}/test", json={"notify": targets})
        return (await answer.json())["ok"]

    assert await test(PHONE)
    assert trip.sent[0][0] == "mobile_app_phone"
    assert not await test("service:something_else")
    assert not await test()
    trip.send_error = HomeAssistantError("no")
    assert not await test(PHONE)


async def test_each_phone_is_offered_once(trip: Trip) -> None:
    await two_routers(trip)
    trip.hass.services.async_services_for_domain.return_value = {
        "mobile_app_my_phone": None,
        "mobile_app_tab": None,
        "telegram": None,
    }
    names = {
        "notify.my_phone": "My Phone",
        "notify.tab": "Tab",
        "notify.tab_2": "Tab",
        "notify.bot": "Bot",
    }
    trip.hass.states.async_all.return_value = [
        SimpleNamespace(entity_id=key, name=name) for key, name in names.items()
    ]
    entities, devices = MagicMock(), MagicMock()
    entities.async_get.side_effect = lambda key: SimpleNamespace(
        platform="telegram_bot" if key == "notify.bot" else "mobile_app", device_id=key
    )
    devices.async_get.side_effect = lambda key: SimpleNamespace(name=names[key])

    def offered() -> list[tuple[str, str]]:
        with (
            patch.object(ve.er, "async_get", return_value=entities),
            patch.object(ve.dr, "async_get", return_value=devices),
        ):
            return [(t["id"], t["name"]) for t in trip.trip.targets()]

    others = [
        ("entity:notify.tab", "Tab"),
        ("entity:notify.tab_2", "Tab #2"),
        ("entity:notify.bot", "Bot"),
        ("service:telegram", "telegram"),
    ]
    assert offered() == [("entity:notify.my_phone", "My Phone"), *others]
    # what was chosen before keeps its row
    trip.trip.config = vm.VacationConfig(notify=("service:mobile_app_my_phone",))
    assert offered() == [("service:mobile_app_my_phone", "my phone"), *others]
    # its service is gone: the phone itself is still offered
    del trip.hass.services.async_services_for_domain.return_value["mobile_app_my_phone"]
    assert offered() == [("entity:notify.my_phone", "My Phone"), *others]


# --- the switch -------------------------------------------------------------------------


async def test_the_switch_uses_the_stored_choice(trip: Trip) -> None:
    await two_routers(trip)
    added: list[Any] = []
    entry = SimpleNamespace(entry_id="gw", async_on_unload=lambda _f: None)
    with patch.object(vs, "async_dispatcher_connect"):
        vs.async_setup_vacation_switch(trip.hass, entry, added.extend)
        assert added == []  # nothing before the first holiday
        trip.trip.config = vm.VacationConfig(networks=("Gast", "Heim"))
        vs.async_setup_vacation_switch(trip.hass, entry, added.extend)
    (switch,) = added
    switch.hass = trip.hass
    assert switch.is_on is False
    await switch.async_turn_on()
    # both networks: the last one of the home stays on
    assert trip.trip.networks == {"Gast"}
    assert switch.is_on
    await switch.async_turn_off()
    assert not trip.trip.active


async def test_the_switch_needs_a_choice(trip: Trip) -> None:
    await two_routers(trip)
    switch = vs.VacationSwitch()
    switch.hass = trip.hass
    with pytest.raises(HomeAssistantError):
        await switch.async_turn_on()
