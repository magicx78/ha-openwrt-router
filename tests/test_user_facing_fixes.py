"""Fixes from the user's point of view (after 1.59.13).

Roaming presence, actions that fail visibly, service entities out of reach of
"switch everything off", the firewall state, a Wi-Fi switch for a new SSID,
storage sensors on small flash and one RAM figure for panel and events.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError

from custom_components.openwrt_router import OpenWrtRuntimeData
from custom_components.openwrt_router import device_tracker as dt_module
from custom_components.openwrt_router.api import OpenWrtResponseError
from custom_components.openwrt_router.button import (
    BUTTON_DESCRIPTIONS,
    OpenWrtButtonEntity,
    OpenWrtServiceRestartButton,
)
from custom_components.openwrt_router.coordinator import (
    OpenWrtCoordinator,
    OpenWrtCoordinatorData,
)
from custom_components.openwrt_router.sensor import (
    SENSOR_DESCRIPTIONS,
    OpenWrtSensorEntity,
)
from custom_components.openwrt_router.switch import (
    OpenWrtServiceSwitch,
    OpenWrtWifiSwitchEntity,
    async_setup_entry,
)
from custom_components.openwrt_router.topology_diagnostic import _calc_mem_usage

MAC = "02:00:00:00:0A:01"
MB = 1024 * 1024


# --- presence while roaming ------------------------------------------------------


def _router(name: str) -> MagicMock:
    router = MagicMock()
    router.clients = []
    router.last_update_success = True
    router.stale_for_presence = False
    router.router_info = {"hostname": name, "release": {}}
    router.get_client_by_mac = lambda mac: next(
        (c for c in router.clients if c["mac"] == mac), None
    )
    return router


@pytest.fixture
def roaming(monkeypatch):
    """Tracker owned by router A in a fleet of A and B, with a fake clock."""
    clock = SimpleNamespace(now=1000.0)
    monkeypatch.setattr(
        dt_module, "time", SimpleNamespace(monotonic=lambda: clock.now), raising=False
    )
    a, b = _router("A"), _router("B")
    entries = [
        SimpleNamespace(
            entry_id=n, options={}, runtime_data=SimpleNamespace(coordinator=c)
        )
        for n, c in (("a", a), ("b", b))
    ]
    tracker = dt_module.OpenWrtClientTrackerEntity(a, entries[0], MAC)
    tracker.hass = MagicMock(data={})
    tracker.hass.config_entries.async_loaded_entries.return_value = entries
    return SimpleNamespace(tracker=tracker, a=a, b=b, clock=clock)


def test_roaming_between_two_polls_stays_home(roaming):
    client = {"mac": MAC, "hostname": "phone"}
    roaming.a.clients = [client]
    assert roaming.tracker.state == "home"
    # A was polled after the phone left, B not yet since it arrived there
    roaming.a.clients = []
    roaming.clock.now += 60
    assert roaming.tracker.state == "home"
    roaming.b.clients = [client]
    roaming.clock.now += 60
    assert roaming.tracker.state == "home"
    assert roaming.tracker.extra_state_attributes["connected_ap"] == "B"


def test_a_client_that_left_becomes_away_after_the_hold(roaming):
    roaming.a.clients = [{"mac": MAC, "hostname": "phone"}]
    assert roaming.tracker.state == "home"
    roaming.a.clients = []
    # the hold starts at the first miss, however long ago the last sighting is
    roaming.clock.now += 300
    assert roaming.tracker.state == "home"
    roaming.clock.now += dt_module.ROAM_HOLD_S
    assert roaming.tracker.state == "not_home"
    # and seen again it is home at once, with a fresh hold
    roaming.a.clients = [{"mac": MAC, "hostname": "phone"}]
    assert roaming.tracker.state == "home"
    roaming.a.clients = []
    assert roaming.tracker.state == "home"


@pytest.mark.parametrize("evaluated_during_outage", [True, False])
def test_no_arrival_when_the_router_returns_without_the_client(
    roaming, evaluated_during_outage
):
    """HA does not notify listeners on every failed poll, so both happen."""
    roaming.a.clients = [{"mac": MAC, "hostname": "phone"}]
    assert roaming.tracker.state == "home"
    roaming.a.stale_for_presence = True
    if evaluated_during_outage:
        assert roaming.tracker.state == "not_home"
    roaming.clock.now += 8 * 3600
    roaming.a.stale_for_presence = False
    roaming.a.clients = []
    assert roaming.tracker.state == "not_home"


def test_no_hold_for_a_client_never_seen_or_on_a_dead_router(roaming):
    assert roaming.tracker.state == "not_home"
    roaming.a.clients = [{"mac": MAC, "hostname": "phone"}]
    assert roaming.tracker.state == "home"
    roaming.a.stale_for_presence = True
    assert roaming.tracker.state == "not_home"


# --- actions fail visibly ----------------------------------------------------------


def _button(coordinator, entry, api, key):
    desc = next(d for d in BUTTON_DESCRIPTIONS if d.key == key)
    return OpenWrtButtonEntity(coordinator, api, entry, desc)


@pytest.mark.parametrize("failure", [{"return_value": False}, "response"])
@pytest.mark.parametrize(
    "action", ["reboot", "reload_wifi", "restart", "start", "stop", "wifi"]
)
async def test_a_refused_action_reaches_the_user(
    mock_coordinator, mock_config_entry, action, failure
):
    if failure == "response":
        failure = {"side_effect": OpenWrtResponseError("access denied")}
    api = AsyncMock()
    for name in ("reboot", "reload_wifi", "control_service", "set_wifi_state"):
        setattr(api, name, AsyncMock(**failure))
    args = (mock_coordinator, api, mock_config_entry)
    call = {
        "reboot": lambda: _button(*(args[0], args[2], api, "reboot")).async_press(),
        "reload_wifi": lambda: _button(
            *(args[0], args[2], api, "reload_wifi")
        ).async_press(),
        "restart": lambda: OpenWrtServiceRestartButton(*args, "dnsmasq").async_press(),
        "start": lambda: OpenWrtServiceSwitch(*args, "dnsmasq").async_turn_on(),
        "stop": lambda: OpenWrtServiceSwitch(*args, "dnsmasq").async_turn_off(),
        "wifi": lambda: OpenWrtWifiSwitchEntity(
            *args, mock_coordinator.data.wifi_radios[0]
        ).async_turn_off(),
    }[action]
    with pytest.raises(HomeAssistantError) as err:
        await call()
    assert err.value.translation_key == "action_failed"


async def test_wifi_switch_without_section_says_so(mock_coordinator, mock_config_entry):
    radio = {**mock_coordinator.data.wifi_radios[0], "uci_section": ""}
    api = AsyncMock()
    switch = OpenWrtWifiSwitchEntity(mock_coordinator, api, mock_config_entry, radio)
    with pytest.raises(HomeAssistantError):
        await switch.async_turn_on()
    api.set_wifi_state.assert_not_awaited()


# --- service entities ----------------------------------------------------------------


def test_service_entities_are_configuration(mock_coordinator, mock_config_entry):
    """HA leaves entities with a category out of area/device calls and Assist."""
    args = (mock_coordinator, AsyncMock(), mock_config_entry, "firewall")
    assert OpenWrtServiceSwitch(*args).entity_category is EntityCategory.CONFIG
    assert OpenWrtServiceRestartButton(*args).entity_category is EntityCategory.CONFIG


@pytest.mark.parametrize(
    ("name", "instances", "expected"),
    [
        ("firewall", {"firewall": {}}, True),
        ("firewall", {"dnsmasq": {}}, False),
        # list not read in this poll: unknown, no false "off"
        ("firewall", None, None),
        # a daemon without an instance is stopped, listed or not
        ("dnsmasq", {"dnsmasq": {}}, False),
    ],
)
def test_firewall_is_on_while_procd_lists_it(
    mock_coordinator, mock_config_entry, name, instances, expected
):
    data = mock_coordinator.data
    data.services = [{"name": name, "running": False, "enabled": True}]
    data.service_instances = instances
    switch = OpenWrtServiceSwitch(
        mock_coordinator, AsyncMock(), mock_config_entry, name
    )
    assert switch.is_on is expected
    assert switch.extra_state_attributes["running"] is expected


# --- a Wi-Fi switch for an SSID added later -------------------------------------------


async def _setup_switches(coordinator, entry):
    entry.runtime_data = OpenWrtRuntimeData(api=AsyncMock(), coordinator=coordinator)
    added: list = []
    await async_setup_entry(MagicMock(data={}), entry, added.extend)
    listeners = [c.args[0] for c in coordinator.async_add_listener.call_args_list]

    def wifi_ids() -> list[str]:
        return [e.unique_id for e in added if isinstance(e, OpenWrtWifiSwitchEntity)]

    def poll() -> None:
        for listener in listeners:
            listener()

    return wifi_ids, poll


NEW = {"ssid": "New", "ifname": "phy0-ap3", "uci_section": "wifinet9", "enabled": True}


async def test_new_ssid_gets_a_switch_without_reload(
    mock_coordinator, mock_config_entry
):
    wifi_ids, poll = await _setup_switches(mock_coordinator, mock_config_entry)
    before = wifi_ids()
    poll()
    assert wifi_ids() == before
    mock_coordinator.data.wifi_radios = [*mock_coordinator.data.wifi_radios, NEW]
    poll()
    poll()
    assert wifi_ids() == [*before, "test_entry_id_wifi_ssid_wifinet9"]


async def test_wifi_unreadable_at_setup_gets_its_switches_later(
    mock_coordinator, mock_config_entry
):
    radios = mock_coordinator.data.wifi_radios
    mock_coordinator.data.wifi_radios = []
    wifi_ids, poll = await _setup_switches(mock_coordinator, mock_config_entry)
    assert wifi_ids() == []
    mock_coordinator.data.wifi_radios = radios
    poll()
    assert len(wifi_ids()) == len(radios)


async def test_other_identifiers_for_the_same_networks_add_no_duplicates(
    mock_coordinator, mock_config_entry
):
    """1.49.2: another read path can name the same networks differently."""
    wifi_ids, poll = await _setup_switches(mock_coordinator, mock_config_entry)
    before = wifi_ids()
    radios = mock_coordinator.data.wifi_radios
    mock_coordinator.data.wifi_radios = [
        {**r, "uci_section": "", "ifname": f"wlan{i}"} for i, r in enumerate(radios)
    ]
    poll()
    mock_coordinator.data.wifi_radios = [
        {**r, "uci_section": f"@wifi-iface[{i}]", "ifname": ""}
        for i, r in enumerate(radios)
    ]
    poll()
    # same kernel interface, now with another section: found by its ifname
    mock_coordinator.data.wifi_radios = [
        {**r, "uci_section": f"cfg{i}"} for i, r in enumerate(radios)
    ]
    poll()
    assert wifi_ids() == before


# --- storage and RAM -------------------------------------------------------------------


def _value(coordinator, entry, key):
    desc = next(d for d in SENSOR_DESCRIPTIONS if d.key == key)
    return OpenWrtSensorEntity(coordinator, entry, desc).native_value


def test_small_flash_is_not_zero(mock_coordinator, mock_config_entry):
    mock_coordinator.data.disk_space = {
        "primary": {
            "total_mb": 40.0,
            "used_mb": 10.0,
            "free_mb": 30.0,
            "usage_percent": 25.0,
        }
    }
    assert _value(mock_coordinator, mock_config_entry, "disk_total") == 0.0391
    assert _value(mock_coordinator, mock_config_entry, "disk_used") == 0.0098
    assert _value(mock_coordinator, mock_config_entry, "disk_free") == 0.0293


@pytest.mark.parametrize("empty", [{}, {"primary": {}, "mounts": []}])
def test_unreadable_storage_is_unknown_not_zero(
    mock_coordinator, mock_config_entry, empty
):
    mock_coordinator.data.disk_space = empty
    mock_coordinator.data.tmpfs = {
        **dict.fromkeys(("total_mb", "used_mb", "free_mb", "usage_percent"), 0.0),
        "mounts": [],
    }
    for part in ("total", "used", "free", "usage"):
        for kind in ("disk", "tmpfs"):
            assert _value(mock_coordinator, mock_config_entry, f"{kind}_{part}") is None


# 256 MB router, most of the RAM page cache the kernel hands out on demand
CACHED = {
    "total": 256 * MB,
    "free": 10 * MB,
    "buffered": 0,
    "cached": 160 * MB,
    "available": 160 * MB,
}


def test_page_cache_is_no_ram_alarm_in_panel_and_events():
    assert _calc_mem_usage(CACHED) == 37.5  # the panel alerts above 90
    assert _calc_mem_usage({}) is None

    coordinator = OpenWrtCoordinator(MagicMock(), AsyncMock(), "r")
    data = OpenWrtCoordinatorData()
    data.memory = CACHED
    coordinator._record_events(data)
    assert data.events == []
    data.memory = {**CACHED, "available": 10 * MB}
    coordinator._record_events(data)
    assert [e["message"] for e in data.events] == ["RAM-Auslastung erhöht"]


def test_a_wifi_switch_prefers_its_section_over_a_shifted_ifname(
    mock_coordinator, mock_config_entry
):
    def radio(section, ifname):
        return {"uci_section": section, "ifname": ifname, "ssid": section}

    switch = OpenWrtWifiSwitchEntity(
        coordinator=mock_coordinator,
        api=AsyncMock(),
        entry=mock_config_entry,
        radio=radio("b", "phy0-ap0"),
    )
    own = radio("b", "phy0-ap1")
    mock_coordinator.data.wifi_radios = [radio("new", "phy0-ap0"), own]
    assert switch._get_current_radio() is own
