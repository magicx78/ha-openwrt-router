"""Internet pause: the panel's routes and the switches.

The router is ``pause_router.PauseRouter`` behind the real ``OpenWrtAPI``; the
installation itself is tested in test_pause_install.py and replaced here.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from core_testkit import (
    ADMIN_ID,
    USER_ID,
    FakeCoordinator,
    FakeEntry,
    add_users,
    make_hass,
)
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.http import KEY_HASS
from pause_router import PauseRouter

from custom_components.openwrt_router import pause_engine as pe
from custom_components.openwrt_router import pause_entities as pent
from custom_components.openwrt_router import pause_views as pv
from custom_components.openwrt_router.const import (
    OPTION_INTERNET_PAUSE_ALL_USERS,
    OPTION_INTERNET_PAUSE_DEVICES,
    OPTION_INTERNET_PAUSE_ENABLED,
    OPTION_INTERNET_PAUSE_OWN_MACS,
)
from custom_components.openwrt_router.pause_install import (
    InstallResult,
    PauseAction,
    PauseInstallError,
)
from custom_components.openwrt_router.topology_panel import _PANEL_ACCESS_KEY

TABLET, PHONE, HOME = "00:00:5e:00:53:01", "02:00:00:00:00:0b", "00:00:5e:00:53:99"
STORED = [{"id": "t1", "name": "Tablet", "macs": [TABLET]}]


class SaveStore:
    def __init__(self) -> None:
        self.data: Any = None
        self.removed = False

    async def async_load(self) -> Any:
        return self.data

    async def async_save(self, data: Any) -> None:
        self.data = data

    async def async_remove(self) -> None:
        self.removed = True


class World:
    def __init__(self, **options: Any) -> None:
        self.router = PauseRouter()
        self.store = SaveStore()
        self.entry = FakeEntry(
            "gw",
            title="Gateway",
            options={OPTION_INTERNET_PAUSE_ENABLED: True, **options},
        )
        self.entry.state = ConfigEntryState.LOADED
        data = SimpleNamespace(
            dhcp_leases={
                TABLET.upper(): {"ip": "192.0.2.10", "hostname": "Tablet"},
                PHONE.upper(): {"ip": "192.0.2.11", "hostname": "*"},
                HOME.upper(): {"ip": "192.0.2.5", "hostname": "homeassistant"},
            }
        )
        coordinator = FakeCoordinator(data)
        coordinator.api = self.router.api()
        coordinator.last_update_success = True
        self.entry.runtime_data = SimpleNamespace(coordinator=coordinator)
        self.hass = make_hass([self.entry])
        add_users(self.hass)
        self.hass.data[_PANEL_ACCESS_KEY] = {"gw": True}

        def update(entry: Any, *, options: dict[str, Any]) -> None:
            entry.options = options

        self.hass.config_entries.async_update_entry = MagicMock(side_effect=update)
        self.hass.config_entries.async_schedule_reload = MagicMock()

    async def start(self) -> list[pent.InternetPauseSwitch]:
        added: list[Any] = []
        with (
            patch.object(pent.er, "async_get"),
            patch.object(pent.er, "async_entries_for_config_entry", return_value=[]),
        ):
            await pent.async_setup_pause_switches(self.hass, self.entry, added.extend)
        controller = pe.async_get_pause_controller(self.hass, "gw")
        if controller is not None:
            await controller.async_sync()
        for switch in added:
            switch.hass = self.hass
        return added

    async def call(
        self, view: type, body: Any = None, *, user: str = ADMIN_ID
    ) -> tuple[int, Any]:
        request = MagicMock()
        request.app = {KEY_HASS: self.hass}
        person = SimpleNamespace(id=user, is_admin=user == ADMIN_ID)
        request.get = {KEY_HASS_USER: person}.get
        request.json = AsyncMock(return_value=body)
        handler = view().get if body is None else view().post
        answer = await handler(request)
        return answer.status, json.loads(answer.body)

    async def switch(self, paused: bool, **kw: Any) -> tuple[int, Any]:
        body = {"gateway": "gw", "device": "t1", "paused": paused}
        return await self.call(pv.OpenWrtInternetPauseSwitchView, body, **kw)

    async def choose(self, *devices: Any, **kw: Any) -> tuple[int, Any]:
        body = {"gateway": "gw", "devices": list(devices)}
        return await self.call(pv.OpenWrtInternetPauseDevicesView, body, **kw)

    async def setup(self, **body: Any) -> tuple[int, Any]:
        return await self.call(
            pv.OpenWrtInternetPauseSetupView, {"gateway": "gw", **body}
        )


@pytest.fixture(autouse=True)
def released() -> Any:
    with (
        patch.object(pe, "PAUSE_RELEASED", True),
        patch.object(pe, "local_macs", return_value=frozenset({HOME})),
        patch.object(pe, "Store", side_effect=lambda *_: SaveStore()),
    ):
        yield


# --- overview --------------------------------------------------------------------


async def test_locked_release_shows_and_does_nothing() -> None:
    world = World(**{OPTION_INTERNET_PAUSE_DEVICES: STORED})
    with patch.object(pe, "PAUSE_RELEASED", False):
        assert await world.start() == []
        status, body = await world.call(pv.OpenWrtInternetPauseView)
        # set up in an earlier version: administrators can only take it off
        (gateway,) = body["gateways"]
        assert (status, gateway["error"]) == (200, "not_released")
        assert gateway["can_switch"] is False and gateway["devices"] == []
        _, body = await world.call(pv.OpenWrtInternetPauseView, user=USER_ID)
        assert body["gateways"] == []
        assert (await world.switch(True))[0] == 409
        assert (await world.choose())[0] == 409
        assert (await world.setup(step="request"))[1]["code"] == "not_released"
        world.entry.options[OPTION_INTERNET_PAUSE_ENABLED] = False
        _, body = await world.call(pv.OpenWrtInternetPauseView)
        assert body["gateways"] == []
        body = (await world.setup(step="request"))[1]
        assert body["code"] == "unknown_gateway"
    assert world.router.calls == []


async def test_administrators_see_what_can_be_chosen() -> None:
    world = World(**{OPTION_INTERNET_PAUSE_DEVICES: STORED})
    await world.start()
    _, body = await world.call(pv.OpenWrtInternetPauseView)
    (gateway,) = body["gateways"]
    assert gateway["devices"] == [
        {"id": "t1", "name": "Tablet", "state": "online", "mac": TABLET}
    ]
    # Home Assistant itself is not offered
    assert gateway["candidates"] == [
        {"mac": TABLET, "name": "Tablet", "private_mac": False},
        {"mac": PHONE, "name": "", "private_mac": True},
    ]


async def test_other_users_see_no_addresses_and_no_unused_gateway() -> None:
    world = World(**{OPTION_INTERNET_PAUSE_DEVICES: STORED})
    await world.start()
    _, body = await world.call(pv.OpenWrtInternetPauseView, user=USER_ID)
    (gateway,) = body["gateways"]
    assert gateway["can_switch"] is False
    assert "candidates" not in gateway and TABLET not in json.dumps(body)
    world.entry.options[OPTION_INTERNET_PAUSE_ENABLED] = False
    _, body = await world.call(pv.OpenWrtInternetPauseView, user=USER_ID)
    assert body == {"gateways": [], "can_manage": False}


async def test_a_gateway_stays_listed_while_it_is_loaded_again() -> None:
    world = World(**{OPTION_INTERNET_PAUSE_DEVICES: STORED})
    await world.start()
    world.entry.state = ConfigEntryState.SETUP_IN_PROGRESS
    del world.entry.runtime_data
    _, body = await world.call(pv.OpenWrtInternetPauseView)
    (gateway,) = body["gateways"]
    assert (gateway["error"], gateway["candidates"]) == ("not_ready", [])
    assert [d["name"] for d in gateway["devices"]] == ["Tablet"]
    status, body = await world.switch(True)
    assert (status, body["code"]) == (409, "not_ready")
    world.entry.options[OPTION_INTERNET_PAUSE_ENABLED] = False
    _, body = await world.call(pv.OpenWrtInternetPauseView)
    assert body["gateways"] == []


# --- switching ----------------------------------------------------------------------


async def test_pause_and_give_back_in_the_panel() -> None:
    world = World(**{OPTION_INTERNET_PAUSE_DEVICES: STORED})
    await world.start()
    status, body = await world.switch(True)
    assert (status, body["gateways"][0]["devices"][0]["state"]) == (200, "paused")
    assert world.router.active() == {TABLET}
    await world.switch(False)
    assert world.router.active() == set()


async def test_only_allowed_users_switch() -> None:
    world = World(**{OPTION_INTERNET_PAUSE_DEVICES: STORED})
    (switch,) = await world.start()
    status, body = await world.switch(True, user=USER_ID)
    assert (status, body["code"]) == (403, "not_allowed")
    switch._context = Context(user_id=USER_ID)
    with pytest.raises(HomeAssistantError):
        await switch.async_turn_off()
    assert world.router.active() == set()
    world.entry.options[OPTION_INTERNET_PAUSE_ALL_USERS] = True
    assert (await world.switch(True, user=USER_ID))[0] == 200
    await switch.async_turn_on()
    assert world.router.active() == set()


async def test_the_switch_shows_only_what_is_confirmed() -> None:
    world = World(**{OPTION_INTERNET_PAUSE_DEVICES: STORED})
    (switch,) = await world.start()
    switch._context = Context()  # an automation
    assert switch.is_on is True
    await switch.async_turn_off()
    assert switch.is_on is False
    world.router.faults["resume"] = "offline"
    with pytest.raises(HomeAssistantError) as err:
        await switch.async_turn_on()
    assert err.value.translation_key == "action_failed"
    assert switch.is_on is None


async def test_a_failure_reaches_the_panel_as_a_code() -> None:
    world = World(**{OPTION_INTERNET_PAUSE_DEVICES: STORED})
    await world.start()
    world.router.faults["pause"] = "offline"
    status, body = await world.switch(True)
    assert (status, body["code"]) == (409, "no_answer")


async def test_switches_of_removed_devices_go() -> None:
    world = World(**{OPTION_INTERNET_PAUSE_DEVICES: STORED})
    registry = MagicMock()
    rows = [
        SimpleNamespace(unique_id=u, entity_id=f"switch.{i}")
        for i, u in enumerate(("gw_internet_t1", "gw_internet_old", "gw_uptime"))
    ]
    with (
        patch.object(pent.er, "async_get", return_value=registry),
        patch.object(pent.er, "async_entries_for_config_entry", return_value=rows),
    ):
        await pent.async_setup_pause_switches(world.hass, world.entry, lambda _: None)
    registry.async_remove.assert_called_once_with("switch.1")


# --- choosing devices ------------------------------------------------------------------


async def test_choosing_keeps_the_switch_of_a_known_device() -> None:
    world = World(**{OPTION_INTERNET_PAUSE_DEVICES: STORED})
    status, _ = await world.choose(
        {"mac": TABLET.upper(), "name": "Kinder-Tablet"}, {"mac": PHONE, "name": " "}
    )
    assert status == 200
    first, second = world.entry.options[OPTION_INTERNET_PAUSE_DEVICES]
    assert first == {"id": "t1", "name": "Kinder-Tablet", "macs": [TABLET]}
    assert second["name"] == PHONE and second["id"] not in ("", "t1")
    world.hass.config_entries.async_schedule_reload.assert_called_once_with("gw")


@pytest.mark.parametrize(
    ("devices", "code"),
    [
        ([{"mac": HOME, "name": "HA"}], "protected"),
        ([{"mac": "nix", "name": "x"}], "invalid_request"),
        ([{"mac": TABLET, "name": "x"}] * 2, "invalid_request"),
        ([{"mac": TABLET}], "invalid_request"),
        (["x"], "invalid_request"),
        ([{"mac": TABLET, "name": "x"}] * 33, "too_many"),
    ],
)
async def test_bad_choices_change_nothing(devices: list, code: str) -> None:
    world = World()
    assert (await world.choose(*devices))[1]["code"] == code
    world.hass.config_entries.async_update_entry.assert_not_called()


async def test_only_administrators_choose_and_set_up() -> None:
    world = World()
    assert (await world.choose(user=USER_ID))[0] == 403
    body = {"gateway": "gw", "step": "request"}
    view = pv.OpenWrtInternetPauseSetupView
    assert (await world.call(view, body, user=USER_ID))[0] == 403


# --- setup --------------------------------------------------------------------------------


def installer(**methods: Any) -> Any:
    fake = MagicMock(**{k: AsyncMock(**v) for k, v in methods.items()})
    fake.pending_fingerprint.return_value = "SHA256:abc"
    return patch.object(pv, "PauseInstaller", return_value=fake)


async def test_setup_shows_the_files_before_the_agreement() -> None:
    world = World(**{OPTION_INTERNET_PAUSE_ENABLED: False})
    with installer(async_request={"return_value": "apr_1"}):
        status, body = await world.setup(step="request")
    assert status == 200 and body["approval"] == "apr_1"
    assert [f["path"] for f in body["files"]] == [pv.PLUGIN_PATH, pv.ACL_PATH]
    assert world.entry.options[OPTION_INTERNET_PAUSE_ENABLED] is False


async def test_setup_asks_for_the_host_key_first() -> None:
    world = World()
    pending = PauseInstallError("host_key_pending")
    with installer(async_request={"side_effect": pending}):
        assert (await world.setup(step="request"))[1] == {"host_key": "SHA256:abc"}


async def test_the_agreement_turns_the_pause_on() -> None:
    world = World(**{OPTION_INTERNET_PAUSE_ENABLED: False})
    done = (PauseAction.INSTALL, InstallResult((HOME,)))
    with installer(async_run={"return_value": done}):
        assert (await world.setup(step="run", approval="apr_1"))[0] == 200
    assert world.entry.options[OPTION_INTERNET_PAUSE_ENABLED] is True
    assert world.entry.options[OPTION_INTERNET_PAUSE_OWN_MACS] == [HOME]


async def test_removing_turns_it_off_and_forgets_the_wishes() -> None:
    world = World()
    store = SaveStore()
    done = (PauseAction.REMOVE, InstallResult())
    with (
        installer(async_run={"return_value": done}),
        patch.object(pe, "Store", return_value=store),
    ):
        await world.setup(step="run", approval="apr_1")
    assert world.entry.options[OPTION_INTERNET_PAUSE_ENABLED] is False
    assert store.removed


async def test_a_failed_installation_changes_no_option() -> None:
    world = World(**{OPTION_INTERNET_PAUSE_ENABLED: False})
    with installer(async_run={"side_effect": PauseInstallError("not_confirmed")}):
        status, body = await world.setup(step="run", approval="apr_1")
    assert (status, body["code"]) == (409, "not_confirmed")
    assert world.entry.options[OPTION_INTERNET_PAUSE_ENABLED] is False


@pytest.mark.parametrize(
    "body", [{}, {"step": "x"}, {"step": "run"}, {"step": "confirm_key"}]
)
async def test_broken_setup_requests(body: dict[str, Any]) -> None:
    world = World()
    with installer():
        assert (await world.setup(**body))[0] == 400
