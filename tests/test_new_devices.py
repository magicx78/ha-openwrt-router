"""New devices (newcomer_model, newcomer_engine, newcomer_views).

Simulated routers whose polls a test changes, phones as config entries of the
companion app, and for "block" the real pause controller against
``pause_router.PauseRouter``. MACs and names are invented.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_testkit import ADMIN_ID, USER_ID, FakeCoordinator, FakeEntry, make_hass
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context
from homeassistant.helpers.http import KEY_HASS
from pause_router import PauseRouter
from test_traffic_views import _auth_middleware, users

from custom_components.openwrt_router import device_records as dr
from custom_components.openwrt_router import newcomer_engine as ne
from custom_components.openwrt_router import newcomer_model as nm
from custom_components.openwrt_router import newcomer_views as nv
from custom_components.openwrt_router import pause_engine as pe
from custom_components.openwrt_router import pause_entities as pent
from custom_components.openwrt_router import pause_views as pv
from custom_components.openwrt_router.const import (
    DATA_DEVICE_RECORDS,
    DATA_NEWCOMERS,
    DATA_SECURITY_CENTER,
    DOMAIN,
    OPTION_INTERNET_PAUSE_DEVICES,
    OPTION_INTERNET_PAUSE_ENABLED,
)
from custom_components.openwrt_router.security_trust import TrustBook, TrustState

OLD = "00:00:5e:00:53:01"
NEW = "00:00:5e:00:53:02"
CABLE = "00:00:5e:00:53:03"
HOME = "00:00:5e:00:53:99"
PRIV_A, PRIV_B, PRIV_C = (f"02:00:00:00:00:0{n}" for n in (1, 2, 3))
ME = "127.0.0.1"
MIN = 60.0
CTX = Context(user_id=ADMIN_ID)


class Disk:
    def __init__(self) -> None:
        self.data: Any = None

    async def async_load(self) -> Any:
        return self.data

    async def async_save(self, data: Any) -> None:
        self.data = data

    def async_delay_save(self, func: Any, delay: float = 0) -> None:
        self.data = func()


class World:
    """Two routers; the first one is the gateway."""

    def __init__(self) -> None:
        self.when = 1_800_000_000.0
        self.disk = Disk()
        self.sent: list[tuple[str, dict[str, Any]]] = []
        self.notes: dict[str, str] = {}
        self.phones: list[Any] = []
        self.plugin = PauseRouter()
        self.coords: dict[str, FakeCoordinator] = {}
        self.routers = [self._router("gw"), self._router("ap")]
        self.hass = make_hass(self.routers)
        users(self.hass)
        self.hass.is_stopping = False
        self.hass.config.language = "de"
        self.hass.config_entries.async_entries = MagicMock(side_effect=self._entries)
        self.hass.config_entries.async_update_entry = MagicMock(side_effect=self._save)
        self.hass.config_entries.async_reload = AsyncMock(side_effect=self._reload)
        self.hass.services.has_service = MagicMock(
            side_effect=lambda d, s: s.startswith("mobile_app_")
        )
        self.hass.services.async_call = AsyncMock(side_effect=self._call)
        self.engine: ne.Newcomers = None  # type: ignore[assignment]

    def _router(self, entry_id: str) -> FakeEntry:
        entry = FakeEntry(entry_id, title=entry_id.upper(), options={})
        entry.state = ConfigEntryState.LOADED
        entry.disabled_by = None
        entry.source = "user"
        data = SimpleNamespace(
            clients=[],
            dhcp_leases={},
            arp_table={},
            port_fdb_map={},
            port_stats=[{"name": "lan1"}],
            router_info={},
            network_interfaces=[],
            ap_interfaces=[],
            sta_interfaces=[],
            wifi_radios=[],
        )
        coordinator = FakeCoordinator(data)
        coordinator.last_update_success = True
        coordinator.api = self.plugin.api()
        entry.runtime_data = SimpleNamespace(coordinator=coordinator)
        self.coords[entry_id] = coordinator
        return entry

    def _entries(self, domain: str | None = None) -> list[Any]:
        return list(self.phones if domain == "mobile_app" else self.routers)

    @staticmethod
    def _save(entry: Any, *, options: dict[str, Any]) -> None:
        entry.options = options

    async def _reload(self, entry_id: str) -> bool:
        entry = next(e for e in self.routers if e.entry_id == entry_id)
        with (
            patch.object(pent.er, "async_get"),
            patch.object(pent.er, "async_entries_for_config_entry", return_value=[]),
        ):
            await pent.async_setup_pause_switches(self.hass, entry, lambda _: None)
        return True

    async def _call(
        self, domain: str, service: str, data: dict[str, Any], **_: Any
    ) -> None:
        assert domain == "notify"
        self.sent.append((service, data))

    # --- what a test does ----------------------------------------------------

    def phone(self, name: str = "Handy", user: str = ADMIN_ID) -> str:
        entry_id = f"app-{name}"
        self.phones.append(
            SimpleNamespace(
                entry_id=entry_id,
                title=name,
                data={"device_name": name, "user_id": user},
            )
        )
        return entry_id

    async def start(self, *, on: bool = True, **settings: Any) -> None:
        self.engine = ne.Newcomers(self.hass, store=self.disk, now=lambda: self.when)
        self.hass.data[DATA_NEWCOMERS] = self.engine
        await self.engine.async_start()
        if on and not self.engine.enabled:
            self.engine.async_configure(
                **{"enabled": True, "strict": False, "phones": [], **settings}
            )
            await self.later(11)  # the routers are learned

    async def later(self, minutes: float = 1) -> None:
        """Time passes, one look per minute (at most twenty)."""
        steps = min(20, max(1, round(minutes)))
        for _ in range(steps):
            self.when += minutes * MIN / steps
            await self.engine._async_tick()

    def join(self, mac: str, name: str | None = None, router: str = "ap", **kw: Any):
        self.leave(mac)
        self.coords[router].data.clients.append(
            {"mac": mac.upper(), "hostname": name or "", "ssid": "Heim", "ip": "", **kw}
        )

    def leave(self, mac: str) -> None:
        for coordinator in self.coords.values():
            coordinator.data.clients = [
                c for c in coordinator.data.clients if c["mac"].lower() != mac
            ]

    def questions(self) -> list[dict[str, Any]]:
        return [
            d for _s, d in self.sent if d.get("message") != "clear_notification"
        ]

    def item(self, mac: str) -> nm.Item:
        found = self.engine.book.by_mac(mac)
        assert found is not None
        return found

    async def records(self) -> dr.DeviceRecords:
        store = SimpleNamespace(
            async_load=AsyncMock(return_value=None), async_save=AsyncMock()
        )
        records = dr.DeviceRecords(self.hass, store=store)
        await records.async_load()
        self.hass.data[DATA_DEVICE_RECORDS] = records
        return records

    async def with_pause(self) -> None:
        self.routers[0].options = {OPTION_INTERNET_PAUSE_ENABLED: True}
        await self._reload("gw")


@pytest.fixture
def world() -> Iterator[World]:
    registry = SimpleNamespace(entities={})
    made = World()
    with (
        patch.object(ne, "local_macs", return_value=frozenset({HOME})),
        patch.object(pe, "local_macs", return_value=frozenset({HOME})),
        patch.object(ne.er, "async_get", return_value=registry),
        patch.object(ne, "_known_macs", return_value=set()),
        patch.object(ne, "async_track_time_interval"),
        patch.object(pe, "Store", side_effect=lambda *_: Disk()),
        patch(
            "homeassistant.components.persistent_notification.async_create",
            side_effect=lambda _h, text, _t, nid: made.notes.__setitem__(nid, text),
        ),
        patch(
            "homeassistant.components.persistent_notification.async_dismiss",
            side_effect=lambda _h, nid: made.notes.pop(nid, None),
        ),
    ):
        made.registry = registry
        yield made


# --- what is new -----------------------------------------------------------------------


async def test_off_does_nothing(world: World) -> None:
    await world.start(on=False)
    world.join(NEW, "drucker")
    await world.later(20)
    assert world.engine.book.items == {} and world.sent == [] and world.notes == {}


async def test_one_message_for_a_new_device_and_none_for_the_old_ones(
    world: World,
) -> None:
    world.join(OLD, "alt")
    # away while it is switched on, but known by its lease or its tracker
    world.coords["gw"].data.dhcp_leases[CABLE.upper()] = {"hostname": "nas"}
    world.registry.entities["x"] = SimpleNamespace(
        platform=DOMAIN, domain="device_tracker", unique_id=PRIV_A.upper()
    )
    phone = world.phone()
    await world.start(phones=[phone])
    world.join(CABLE, "nas")
    world.join(PRIV_A)
    world.join(NEW, "Drucker")
    await world.later(5)
    (message,) = world.questions()
    assert "„Drucker“ ist neu im WLAN (AP)" in message["message"]
    assert NEW not in str(message).lower() and "Heim" not in message["message"]
    assert [i.mac for i in world.engine.book.items.values()] == [NEW]


async def test_a_device_without_a_name_gets_two_minutes_to_say_it(world: World) -> None:
    await world.start(phones=[world.phone()])
    world.join(NEW)
    await world.later(1)
    assert world.questions() == []
    world.join(NEW, "Kamera")
    await world.later(1)
    assert "Kamera" in world.questions()[0]["message"]
    world.join(PRIV_A)
    await world.later(3)
    assert "vermutlich ein Handy" in world.questions()[1]["message"]


async def test_an_added_router_brings_no_flood(world: World) -> None:
    await world.start(phones=[world.phone()])
    added = world._router("neu")
    world.routers.append(added)
    for n in range(8):
        world.join(f"00:00:5e:00:53:1{n}", f"g{n}", router="neu")
    await world.later(9)
    assert world.engine.book.items == {}
    # taken away and added again it learns again
    world.engine.forget_router("neu")
    assert "neu" not in world.engine.book.routers


async def test_a_name_a_confirmation_or_an_integration_makes_it_known(
    world: World,
) -> None:
    records = await world.records()
    await records.async_update(OLD, {"name": "Fernseher"})
    await world.start(phones=[world.phone()])
    await records.async_update(NEW, {"name": "Neuer Drucker"})
    world.join(NEW, "prn")
    with patch.object(ne, "_known_macs", return_value={CABLE}):
        world.join(CABLE, "esp")
        await world.later(3)
        assert world.engine.book.items == {} and world.questions() == []
    world.join(PRIV_A, "Annas-Handy")
    await world.later(2)
    assert world.item(PRIV_A).state == nm.OPEN
    await records.async_update(PRIV_A, {"name": "Anna"})
    await world.later(1)
    assert world.item(PRIV_A).state == nm.ALLOWED


async def test_guests_and_routers_are_not_reported(world: World) -> None:
    await world.start(phones=[world.phone()])
    world.join(NEW, "gast", ssid="Heim-Gast")
    world.join(HOME, "homeassistant")
    await world.later(5)
    assert world.engine.book.items == {}
    # the same device later in the home network is new there
    world.join(NEW, "gast")
    await world.later(2)
    assert world.item(NEW).state == nm.OPEN


async def test_a_cable_counts_only_while_every_router_answers(world: World) -> None:
    await world.start(phones=[world.phone()])
    world.coords["gw"].data.port_fdb_map[CABLE] = "lan1"
    world.coords["ap"].last_update_success = False
    await world.later(5)
    assert world.engine.book.items == {}
    world.coords["ap"].last_update_success = True
    await world.later(3)
    assert "am Kabel (GW)" in world.questions()[0]["message"]
    # no guest Wi-Fi for a cable device
    titles = [a["title"] for a in world.questions()[0]["data"]["actions"]]
    assert titles == ["Erlauben", "Nicht erlauben"]


async def test_many_at_once_are_one_message(world: World) -> None:
    await world.start(phones=[world.phone()])
    for n in range(5):
        world.join(f"00:00:5e:00:53:2{n}", f"g{n}")
    await world.later(1)
    (message,) = world.questions()
    assert message["message"].startswith("5 Geräte")
    assert "actions" not in message["data"]


async def test_the_messages_of_a_day_are_limited(world: World) -> None:
    await world.start(phones=[world.phone()])
    for n in range(14):
        world.join(f"00:00:5e:00:53:{0x30 + n:02x}", f"g{n}")
        await world.later(1)
    assert len(world.questions()) == nm.MAX_TOLD_PER_DAY
    assert len(world.engine.book.items) == 14
    world.join(NEW, "morgen")
    await world.later(24 * 60 + 1)
    world.join(CABLE, "neuer tag")
    await world.later(1)
    assert "neuer tag" in world.questions()[-1]["message"]


# --- private addresses ----------------------------------------------------------------


async def test_a_known_phone_with_a_new_address_brings_no_message(world: World) -> None:
    records = await world.records()
    world.join(PRIV_A, "Annas-Handy")
    await records.async_update(PRIV_A, {"name": "Anna", "owner": "Anna"})
    await world.start(phones=[world.phone()])
    world.leave(PRIV_A)
    world.join(PRIV_B, "annas-handy")
    await world.later(10)
    assert world.questions() == []
    item = world.item(PRIV_B)
    assert (item.state, item.guess) == (nm.OPEN, PRIV_A)
    await world.engine.async_allow(item.id, CTX, same=True)
    assert records.get(PRIV_B).owner == "Anna"  # type: ignore[union-attr]
    # and from the new one to the next
    world.leave(PRIV_B)
    world.join(PRIV_C, "Annas-Handy")
    await world.later(5)
    assert world.questions() == [] and world.item(PRIV_C).guess is not None


async def test_a_known_name_that_is_present_twice_is_a_stranger(world: World) -> None:
    world.join(PRIV_A, "Annas-Handy")
    await world.start(phones=[world.phone()])
    world.join(PRIV_B, "Annas-Handy")
    await world.later(2)
    assert len(world.questions()) == 1 and world.item(PRIV_B).guess is None


async def test_strict_tells_probably_known_ones_too(world: World) -> None:
    world.join(PRIV_A, "Annas-Handy")
    await world.start(phones=[world.phone()], strict=True)
    world.leave(PRIV_A)
    world.join(PRIV_B, "Annas-Handy")
    await world.later(2)
    assert len(world.questions()) == 1


@pytest.mark.parametrize("name", ["iPhone", None, "Galaxy-S23"])
async def test_a_common_name_is_no_proof_and_told_once_a_day(
    world: World, name: str | None
) -> None:
    world.join(PRIV_A, name)
    await world.start(phones=[world.phone()])
    world.leave(PRIV_A)
    for mac in (PRIV_B, PRIV_C):
        world.join(mac, name)
        await world.later(5)
        world.leave(mac)
    assert len(world.questions()) == 1
    assert world.item(PRIV_C).guess is None
    await world.later(24 * 60 + 5)
    world.join("02:00:00:00:00:04", name)
    await world.later(5)
    assert len(world.questions()) == 2


async def test_an_undecided_phone_keeps_one_entry(world: World) -> None:
    await world.start(phones=[world.phone()])
    world.join(PRIV_A, "Toms-Handy")
    await world.later(3)
    world.leave(PRIV_A)
    world.join(PRIV_B, "Toms-Handy")
    await world.later(3)
    (item,) = world.engine.book.items.values()
    assert item.mac == PRIV_B and len(world.questions()) == 1


@pytest.mark.parametrize(
    ("name", "common"),
    [("iPhone", True), ("Pixel-7", True), ("android-1a2b", True), ("", True)]
    + [("Annas-iPhone", False), ("Drucker", False)],
)
def test_common_names(name: str, common: bool) -> None:
    assert nm.common_name(name) is common


# --- messages ----------------------------------------------------------------------------


async def test_the_question_has_three_answers(world: World) -> None:
    world.coords["gw"].data.wifi_radios = [
        {"ssid": "Heim-Gast", "is_guest": True, "enabled": True, "mode": "ap"}
    ]
    await world.start(phones=[world.phone("Mein Handy")])
    world.join(NEW, "Tablet")
    await world.later(1)
    ((service, message),) = world.sent
    assert service == "mobile_app_mein_handy"
    item = world.item(NEW)
    allow, guest, block = message["data"]["actions"]
    assert allow["action"] == f"{ne.ACTION_ALLOW}{item.id}"
    assert allow["authenticationRequired"] is True
    assert guest["uri"] == f"/openwrt-topology?new={item.id}&do=guest"
    # refusing opens the panel, which asks first
    assert (block["action"], block["title"]) == ("URI", "Nicht erlauben")


async def test_without_a_phone_home_assistant_shows_it(world: World) -> None:
    world.hass.config.language = "en"
    await world.start()
    world.join(NEW, "Tablet")
    await world.later(1)
    item = world.item(NEW)
    assert '"Tablet" is new on your Wi-Fi' in world.notes[f"{ne.TAG}{item.id}"]
    await world.engine.async_clear_message(item.id)
    assert world.notes == {}


async def test_a_phone_that_fails_does_not_stop_the_other(world: World) -> None:
    first, second = world.phone("Eins"), world.phone("Zwei")
    await world.start(phones=[first, second])
    good = world.hass.services.async_call.side_effect

    async def call(domain: str, service: str, data: Any, **kw: Any) -> None:
        if service.endswith("eins"):
            raise RuntimeError("push")
        await good(domain, service, data, **kw)

    world.hass.services.async_call.side_effect = call
    world.join(NEW, "Tablet")
    await world.later(1)
    assert [s for s, _ in world.sent] == ["mobile_app_zwei"]


async def tap(world: World, item_id: str, user: str | None) -> None:
    world.engine._on_phone(
        SimpleNamespace(
            data={"action": f"{ne.ACTION_ALLOW}{item_id}"},
            context=Context(user_id=user),
        )
    )
    while world.hass.tasks:
        await world.hass.tasks.pop()


async def test_allow_on_the_phone_of_an_administrator_only(world: World) -> None:
    await world.start(phones=[world.phone()])
    world.join(NEW, "Tablet")
    await world.later(1)
    item = world.item(NEW)
    for user in (USER_ID, None, "nobody"):
        await tap(world, item.id, user)
        assert world.item(NEW).state == nm.OPEN
    await tap(world, item.id, ADMIN_ID)
    assert world.item(NEW).state == nm.ALLOWED
    assert world.sent[-1][1]["title"] == "Gerät erlaubt"
    # answered before: the old message goes, nothing changes
    await world.engine.async_block(item.id, CTX)
    await tap(world, item.id, ADMIN_ID)
    assert world.item(NEW).state == nm.BLOCKED
    assert world.sent[-1][1]["message"] == "clear_notification"
    await tap(world, "gone", ADMIN_ID)


# --- decisions ----------------------------------------------------------------------------


async def test_allow_names_it_and_can_be_taken_back(world: World) -> None:
    records = await world.records()
    center = MagicMock(enabled=True, trust=TrustBook())

    async def confirm(mac: str, *, actor: Any) -> None:
        assert actor.user_id == ADMIN_ID
        center.trust.confirm(mac, world.when)

    async def unconfirm(mac: str, *, actor: Any) -> None:
        assert center.trust.unconfirm(mac, world.when) is not None

    center.async_confirm_device, center.async_unconfirm_device = confirm, unconfirm
    with patch.object(ne, "async_get_security_center", return_value=center):
        await world.start(phones=[world.phone()])
        world.join(NEW, "prn")
        await world.later(1)
        item = world.item(NEW)
        with pytest.raises(ne.NewcomerError, match="invalid_name"):
            await world.engine.async_allow(item.id, CTX, name="x" * 65)
        assert world.item(NEW).state == nm.OPEN
        await world.engine.async_allow(item.id, CTX, name="Drucker")
        assert records.name_of(NEW) == "Drucker"
        assert center.trust.state(NEW, world.when) is TrustState.KNOWN
        await world.engine.async_reopen(item.id, CTX)
        assert center.trust.state(NEW, world.when) is not TrustState.KNOWN
        await world.later(3)  # its name alone does not close it again
        assert world.item(NEW).state == nm.OPEN
        # known there before: taking it back here leaves that alone
        center.trust.confirm(NEW, world.when)
        await world.engine.async_allow(item.id, CTX)
        await world.engine.async_reopen(item.id, CTX)
        assert center.trust.state(NEW, world.when) is TrustState.KNOWN


async def test_refused_without_the_pause_is_noted_and_told_when_it_returns(
    world: World,
) -> None:
    await world.start(phones=[world.phone()])
    world.join(PRIV_A, "Toms-Handy")
    await world.later(1)
    item = world.item(PRIV_A)
    await world.engine.async_block(item.id, CTX)
    assert (world.item(PRIV_A).state, world.item(PRIV_A).paused) == (nm.BLOCKED, False)
    await world.later(30)
    assert len(world.questions()) == 1  # it is still there: nothing to tell
    world.leave(PRIV_A)
    await world.later(25 * 60)
    world.join(PRIV_A, "Toms-Handy")
    await world.later(3)
    assert len(world.questions()) == 2
    assert world.questions()[1]["title"] == "Nicht erlaubtes Gerät ist wieder da"
    world.leave(PRIV_A)
    world.join(PRIV_B, "Toms-Handy")  # a new address does not hide it
    await world.later(3)
    assert "nicht erlaubt hast" in world.questions()[2]["message"]


async def test_block_and_give_back_with_the_internet_pause(world: World) -> None:
    with patch.object(pe, "PAUSE_RELEASED", True):
        await world.with_pause()
        await world.start(phones=[world.phone()])
        world.join(NEW, "Fremd")
        await world.later(1)
        item = world.item(NEW)
        assert world.questions()[0]["data"]["actions"][-1]["title"] == "Sperren"
        await world.engine.async_block(item.id, CTX)
        assert world.plugin.active() == {NEW}
        assert pv.is_paused(world.hass, NEW) is True
        assert world.item(NEW).paused is True
        await world.engine.async_reopen(item.id, CTX)
        assert world.plugin.active() == set()
        assert world.routers[0].options[OPTION_INTERNET_PAUSE_DEVICES] == []
        assert world.item(NEW).state == nm.OPEN


async def test_a_device_with_its_own_switch_keeps_it(world: World) -> None:
    mine = {"id": "t1", "name": "Tablet", "macs": [NEW]}
    with patch.object(pe, "PAUSE_RELEASED", True):
        world.routers[0].options[OPTION_INTERNET_PAUSE_DEVICES] = [mine]
        await world.with_pause()
        world.routers[0].options[OPTION_INTERNET_PAUSE_DEVICES] = [mine]
        await world._reload("gw")
        await pv.async_add_and_pause(world.hass, NEW, "x", CTX)
        assert world.plugin.active() == {NEW}
        await pv.async_resume_and_remove(world.hass, NEW, CTX)
        assert world.routers[0].options[OPTION_INTERNET_PAUSE_DEVICES] == [mine]


async def test_a_router_that_does_not_answer_changes_nothing(world: World) -> None:
    with patch.object(pe, "PAUSE_RELEASED", True):
        await world.with_pause()
        await world.start(phones=[world.phone()])
        world.join(NEW, "Fremd")
        await world.later(1)
        item = world.item(NEW)
        world.plugin.faults["pause"] = "offline"
        with pytest.raises(ne.NewcomerError, match="no_answer"):
            await world.engine.async_block(item.id, CTX)
        assert world.item(NEW).state == nm.OPEN
        world.plugin.faults.clear()
        await world.engine.async_block(item.id, CTX)
        # giving back fails: it stays refused, nothing is claimed
        world.plugin.faults["resume"] = "offline"
        with pytest.raises(ne.NewcomerError, match="no_answer"):
            await world.engine.async_allow(item.id, CTX)
        assert world.item(NEW).state == nm.BLOCKED
        world.plugin.faults.clear()
        await world.engine.async_allow(item.id, CTX)
        assert world.plugin.active() == set()


async def test_home_assistant_and_routers_are_never_blocked(world: World) -> None:
    await world.start()
    world.engine.book.put(nm.Item(id="x", mac=HOME, first=1.0, last=1.0))
    with pytest.raises(ne.NewcomerError, match="protected"):
        await world.engine.async_block("x", CTX)
    with (
        patch.object(pe, "PAUSE_RELEASED", True),
        pytest.raises(pv.PauseRequestError, match="protected"),
    ):
        await world.with_pause()
        await pv.async_add_and_pause(world.hass, HOME, "HA", CTX)


# --- store ----------------------------------------------------------------------------------


async def test_a_restart_keeps_everything(world: World) -> None:
    world.join(OLD, "alt")
    phone = world.phone()
    await world.start(phones=[phone])
    world.join(NEW, "Tablet")
    await world.later(1)
    before = world.engine.book.to_dict()
    world.disk.data = world.engine._data()
    await world.start()
    assert world.engine.book.to_dict() == before
    assert (world.engine.enabled, world.engine.phones) == (True, [phone])
    await world.later(5)
    assert len(world.questions()) == 1


def test_a_broken_store_loses_only_its_broken_parts() -> None:
    assert nm.Book.from_dict("x").to_dict() == nm.Book().to_dict()
    good = {"id": "a", "mac": NEW, "first": 5.0, "last": 6.0, "state": "open"}
    book = nm.Book.from_dict(
        {
            "known": {OLD: [1, None], NEW: "x"},
            "routers": {"gw": "x", "ap": 5.0},
            "items": [good, {**good, "state": "?"}, 3, {**good, "first": True}],
            "messages": [[1.0, "sent"], 4],
        }
    )
    assert list(book.known) == [OLD] and book.routers == {"ap": 5.0}
    assert list(book.items) == ["a"] and book.messages == [(1.0, "sent")]


async def test_off_and_on_learns_anew_and_keeps_decisions(world: World) -> None:
    await world.start(phones=[world.phone()])
    world.join(NEW, "Fremd")
    world.join(CABLE, "offen")
    await world.later(1)
    await world.engine.async_block(world.item(NEW).id, CTX)
    world.engine.async_configure(enabled=False, strict=False, phones=[])
    world.engine.async_configure(enabled=True, strict=False, phones=["nix"])
    assert world.engine.phones == []
    assert [i.mac for i in world.engine.book.items.values()] == [NEW]
    assert CABLE in world.engine.book.known and NEW not in world.engine.book.known


def test_the_lists_stay_small() -> None:
    book = nm.Book()
    for n in range(nm.MAX_ITEMS + 5):
        state = nm.BLOCKED if n < 3 else nm.OPEN
        book.put(nm.Item(id=str(n), mac=str(n), first=9.0, last=float(n), state=state))
    book.observe({}, 10.0, lambda _m: False)
    assert len(book.items) == nm.MAX_ITEMS and {"0", "1", "2"} <= set(book.items)
    book.learn({str(n): None for n in range(nm.MAX_KNOWN + 9)}, 10.0)
    assert len(book.known) == nm.MAX_KNOWN


# --- routes ------------------------------------------------------------------------------------


@pytest.fixture
async def client(world: World) -> AsyncIterator[Any]:
    app = web.Application(middlewares=[_auth_middleware(world.hass)])
    app[KEY_HASS] = world.hass
    for view in (
        nv.NewcomersView(),
        nv.NewcomersSettingsView(),
        nv.NewcomersDecideView(),
        nv.NewcomersTestView(),
    ):
        view.register(world.hass, app, app.router)
    async with TestClient(TestServer(app)) as test_client:
        yield test_client


ADMIN = {"X-Test-User": ADMIN_ID}
USER = {"X-Test-User": USER_ID}


async def test_routes_for_administrators_only(world: World, client: Any) -> None:
    assert (await client.get(nv.URL, headers=ADMIN)).status == 503
    mine, theirs = world.phone("Meins"), world.phone("Kind", user=USER_ID)
    await world.start(on=False)
    assert (await client.get(nv.URL, headers=USER)).status == 403
    body = {"enabled": True, "strict": False, "phones": [mine, theirs]}
    url = f"{nv.URL}/settings"
    assert (await client.post(url, json=body, headers=USER)).status == 403
    answer = await client.post(url, json=body, headers=ADMIN)
    assert answer.status == 200 and answer.headers["Cache-Control"] == "no-store"
    data = await answer.json()
    # only phones of administrators: the others could not answer
    assert data["phones"] == [{"id": mine, "name": "Meins", "chosen": True}]
    assert data["enabled"] is True and data["can_block"] is False
    answer = await client.post(f"{nv.URL}/test", json={}, headers=ADMIN)
    assert await answer.json() == {"sent": 1}


@pytest.mark.parametrize(
    ("route", "body"),
    [
        ("settings", {"enabled": 1, "strict": False, "phones": []}),
        ("settings", {"enabled": True, "strict": False, "phones": "x"}),
        ("decide", {"id": "x"}),
        ("decide", {"id": "x", "decision": "delete"}),
        ("decide", {"id": 3, "decision": "allow"}),
    ],
)
async def test_bad_requests(world: World, client: Any, route: str, body: dict) -> None:
    await world.start()
    answer = await client.post(f"{nv.URL}/{route}", json=body, headers=ADMIN)
    assert answer.status == 400


async def test_the_asking_device_cannot_block_itself(world: World, client: Any) -> None:
    await world.start()
    world.join(NEW, "Mein-Neues", ip=ME)
    await world.later(1)
    item = world.item(NEW)

    async def decide(**body: Any) -> tuple[int, Any]:
        answer = await client.post(
            f"{nv.URL}/decide", json={"id": item.id, **body}, headers=ADMIN
        )
        return answer.status, await answer.json()

    (row,) = (await (await client.get(nv.URL, headers=ADMIN)).json())["devices"]
    assert row["own"] is True and row["here"] is True
    status, body = await decide(decision="block", not_mine=True)
    assert (status, body["code"]) == (409, "own_device")
    # asked from outside: nobody knows which device it is
    world.join(NEW, "Mein-Neues", ip="192.0.2.8")
    with patch.object(ne.Newcomers, "can_block", return_value=True):
        status, body = await decide(decision="block")
    assert (status, body["code"]) == (409, "confirm_required")
    # without the pause it is only a note and needs no second yes
    status, body = await decide(decision="block")
    assert (status, body["devices"][0]["state"]) == (200, "blocked")
    status, body = await decide(decision="open")
    assert body["devices"][0]["state"] == "open"
    status, body = await decide(decision="guest")
    assert body["devices"][0]["state"] == "guest"
    status, body = await decide(decision="allow", name="Laptop")
    assert body["devices"][0]["state"] == "allowed"
    answer = await client.post(
        f"{nv.URL}/decide", json={"id": "?", "decision": "allow"}, headers=ADMIN
    )
    assert answer.status == 404
