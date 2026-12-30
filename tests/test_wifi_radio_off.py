"""Wi-Fi networks on a radio that is switched off on the router.

Seen on a real access point (2026-12-30): both ``wifi-device`` sections had
``disabled '1'``, the router had no Wi-Fi interface at all, and all eight
Wi-Fi switches said "on". Only ``disabled`` of the ``wifi-iface`` counted.

Two facts are kept apart since then:

* ``enabled``: does this network transmit (radio on AND network on)? That is
  what people see.
* ``network_enabled``: the network's own setting, only there while the radio
  is off. "Follow the master" and the night rest compare this one, so a radio
  switched off on one router never switches networks on others.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import Context
from homeassistant.exceptions import ServiceValidationError
from test_api import _ssh_only_api
from test_night_rest import GUEST, World, master, radio, world  # noqa: F401
from test_wifi_switch_non_ap import _attrs, _radios, _switches

from custom_components.openwrt_router import change_log as cl
from custom_components.openwrt_router import follow_model as fm
from custom_components.openwrt_router import night_engine as ne
from custom_components.openwrt_router import vacation_views as vv
from custom_components.openwrt_router.api import OpenWrtAPI
from custom_components.openwrt_router.config_snapshot import (
    fingerprint_from_coordinator,
)

_ON = [None, "0", "no", "off", "false", "disabled"]
_OFF = ["1", "yes", "on", "true", "enabled"]


def _section(kind: str, disabled: str | None, **options: Any) -> dict[str, Any]:
    out = {".type": kind, **options}
    if disabled is not None:
        out["disabled"] = disabled
    return out


def _uci(device: str | None = None, network: str | None = None) -> dict[str, Any]:
    return {
        "radio1": _section("wifi-device", device, band="5g", channel="36"),
        "lan_5g": _section(
            "wifi-iface", network, device="radio1", mode="ap", ssid="Example-Net"
        ),
    }


def _netifd(device: Any, network: Any, *, at_top: bool = False) -> dict[str, Any]:
    config: dict[str, Any] = {"band": "5g", "channel": "36"}
    radio: dict[str, Any] = {"up": False, "config": config}
    (radio if at_top else config)["disabled"] = device
    radio["interfaces"] = [
        {
            "section": "lan_5g",
            "config": {"mode": "ap", "ssid": "Example-Net", "disabled": network},
        }
    ]
    return {"radio1": radio}


def _facts(radio: dict[str, Any]) -> tuple[Any, Any, Any]:
    return radio["enabled"], radio.get("radio_off"), radio.get("network_enabled")


ON = (True, None, None)
NETWORK_OFF = (False, None, None)
RADIO_OFF = (False, True, True)
BOTH_OFF = (False, True, False)


# --- the three ways to read the state -------------------------------------------


@pytest.mark.parametrize("value", _ON)
def test_uci_spellings_of_on(value: str | None) -> None:
    assert [_facts(r) for r in _radios(_uci(value, value))] == [ON]


@pytest.mark.parametrize("value", _OFF)
def test_uci_spellings_of_off(value: str) -> None:
    assert [_facts(r) for r in _radios(_uci(None, value))] == [NETWORK_OFF]
    assert [_facts(r) for r in _radios(_uci(value, None))] == [RADIO_OFF]
    assert [_facts(r) for r in _radios(_uci(value, value))] == [BOTH_OFF]


def test_a_network_without_its_radio_section_keeps_its_own_state() -> None:
    uci = _uci()
    del uci["radio1"]
    assert [_facts(r) for r in _radios(uci)] == [ON]


@pytest.mark.parametrize("at_top", [False, True])
@pytest.mark.parametrize(
    ("device", "network", "expected"),
    [
        (False, False, ON),
        ("0", "0", ON),
        (False, True, NETWORK_OFF),
        (True, False, RADIO_OFF),
        ("1", "0", RADIO_OFF),
        (True, True, BOTH_OFF),
    ],
)
def test_netifd_status(device: Any, network: Any, expected: Any, at_top: bool) -> None:
    api = OpenWrtAPI.__new__(OpenWrtAPI)
    (radio,) = api._parse_wireless_status(_netifd(device, network, at_top=at_top))
    assert _facts(radio) == expected


@pytest.mark.asyncio
async def test_ssh_answer() -> None:
    def shown(name: str, device: str, network: str) -> str:
        return (
            f"wireless.r_{name}=wifi-device\n"
            f"wireless.r_{name}.band='5g'\n"
            f"wireless.r_{name}.disabled='{device}'\n"
            f"wireless.{name}=wifi-iface\n"
            f"wireless.{name}.device='r_{name}'\n"
            f"wireless.{name}.mode='ap'\n"
            f"wireless.{name}.ssid='Example-{name}'\n"
            f"wireless.{name}.disabled='{network}'\n"
        )

    text = "".join(
        [
            shown("on", "0", "0"),
            shown("net", "0", "true"),
            shown("radio", "1", "0"),
            shown("both", "on", "1"),
        ]
    )
    api, _ssh = _ssh_only_api(text)
    radios = await api.get_wifi_status()
    assert api._wifi_method == "ssh"
    assert {r["uci_section"]: _facts(r) for r in radios} == {
        "on": ON,
        "net": NETWORK_OFF,
        "radio": RADIO_OFF,
        "both": BOTH_OFF,
    }


# --- the switch -------------------------------------------------------------------


def _switch(device: str | None, network: str | None = None) -> Any:
    switch = _switches(_radios(_uci(device, network)))["lan_5g"]
    switch._entry.title = "Router A"
    switch._entry.options = {}
    switch._context = None
    switch.async_write_ha_state = MagicMock()
    switch.coordinator.async_request_refresh = AsyncMock()
    return switch


def test_the_switch_says_off_and_why() -> None:
    switch = _switch("1")
    assert switch.is_on is False
    attrs = _attrs(switch)
    assert (attrs["radio_off"], attrs["network_enabled"]) == (True, True)
    assert _attrs(_switch("1", "1"))["network_enabled"] is False
    assert switch.unique_id == _switch(None).unique_id


def test_no_extra_attribute_while_the_radio_is_on() -> None:
    assert "radio_off" not in _attrs(_switch(None))
    assert "radio_off" not in _attrs(_switch(None, "1"))


@pytest.mark.asyncio
@pytest.mark.parametrize("network", [None, "1"])
async def test_turning_on_is_refused_with_the_reason(network: str | None) -> None:
    switch = _switch("1", network)
    with pytest.raises(ServiceValidationError) as err:
        await switch.async_turn_on()
    assert err.value.translation_key == "radio_off"
    assert err.value.translation_placeholders == {
        "router": "Router A",
        "network": "Example-Net (5 GHz)",
        "band": "5 GHz",
    }
    switch._api.set_wifi_state.assert_not_called()


def test_the_master_status_compares_the_networks_own_setting() -> None:
    """A dark radio at the master must not make every follower "differ"."""
    with patch(
        "custom_components.openwrt_router.switch.follow_attributes", return_value={}
    ) as follow:
        _ = _switch("1").extra_state_attributes
        assert follow.call_args.args[-1] is True
        _ = _switch("1", "1").extra_state_attributes
        assert follow.call_args.args[-1] is False


# --- follow the master, night rest ---------------------------------------------


@pytest.mark.parametrize(
    ("device", "network", "configured", "radio_off"),
    [
        (None, None, True, False),
        (None, "1", False, False),
        ("1", None, True, True),
        ("1", "1", False, True),
    ],
)
def test_other_routers_only_see_the_networks_own_setting(
    device: str | None, network: str | None, configured: bool, radio_off: bool
) -> None:
    (net,) = fm.ap_networks(_radios(_uci(device, network)))
    assert (net.enabled, net.radio_off) == (configured, radio_off)
    assert net.transmits is (configured and not radio_off)


def test_a_radio_switched_off_at_a_follower_is_nothing_to_write() -> None:
    nets = fm.ap_networks(_radios(_uci("1")))
    plan = fm.plan_follower("Example-Net", "5g", True, {"5g"}, nets)
    assert plan.result is fm.FollowResult.UNCHANGED
    plan = fm.plan_follower("Example-Net", "5g", False, {"5g"}, nets)
    assert [n.uci_section for n in plan.to_switch] == ["lan_5g"]


def _dark(world: World, entry_id: str, dark: bool = True) -> None:  # noqa: F811
    """Somebody switches the radio itself on the router, or back on."""
    for net in world.truth[entry_id]:
        if dark:
            net.update(radio_off=True, network_enabled=net["enabled"], enabled=False)
        else:
            net["enabled"] = net.pop("network_enabled")
            del net["radio_off"]


def _own(world: World, entry_id: str) -> bool:  # noqa: F811
    net = world.truth[entry_id][0]
    return net["network_enabled"] if net.get("radio_off") else net["enabled"]


@pytest.fixture
def dark_world(world: World) -> World:  # noqa: F811
    """``set`` as on a router: it writes the network, never the radio."""

    def put(entry_id: str, section: str, enabled: bool) -> None:
        for net in world.truth[entry_id]:
            if net["uci_section"] == section:
                net["network_enabled" if net.get("radio_off") else "enabled"] = enabled

    world.set = put  # type: ignore[method-assign]
    return world


async def test_a_dark_radio_at_the_master_switches_no_follower(
    dark_world: World,
) -> None:
    w = dark_world
    w.router("gw", radio("g"), options=master(w, "ap"))
    w.router("ap", radio("g"))
    await w.start()
    await w.minute()
    _dark(w, "gw")
    await w.wait(5)
    _dark(w, "gw", False)
    await w.wait(5)
    assert w.writes == []


async def test_the_night_ends_well_when_the_radio_went_off_meanwhile(
    dark_world: World,
) -> None:
    w = dark_world
    w.router("gw", radio("g"))
    await w.start(GUEST)
    await w.go(23)
    _dark(w, "gw")
    await w.go(6)
    await w.wait(60)  # no endless tries, no repair issue
    assert w.writes == [("gw", "g", False), ("gw", "g", True)]
    assert _own(w, "gw") and not w.night.held and not w.issues


async def test_a_dark_radio_does_not_stop_the_channel_choice(
    dark_world: World,
) -> None:
    """One dark access point must not block the nightly run of all routers."""
    w = dark_world
    w.router("ap", radio("g5", band="5g"), radio("h5", "Heim", band="5g"))
    _dark(w, "ap")
    await w.start(GUEST)
    await w.go(23)
    assert w.night.held
    assert ne.night_rest_dark(w.hass) is False


async def test_a_second_radio_of_the_band_silenced_by_the_night_still_counts(
    dark_world: World,
) -> None:
    w = dark_world
    w.router("ap", radio("low", "Heim", band="5g"), radio("high", band="5g"))
    w.truth["ap"][0].update(radio_off=True, network_enabled=True, enabled=False)
    await w.start(GUEST)
    await w.go(23)
    assert ne.night_rest_dark(w.hass) is True


async def test_the_last_own_network_that_transmits_stays_on(
    dark_world: World,
) -> None:
    w = dark_world
    w.router("gw", radio("h", "Heim"))
    w.router("ap", radio("x", "Keller"))
    _dark(w, "ap")
    await w.start()
    await w.minute()
    with (
        patch.object(vv, "night_devices", return_value={}),
        patch.object(w.night, "blocked", return_value={}),
    ):
        rows = vv.network_rows(w.hass, w.night)
    assert {r["ssid"]: r["on"] for r in rows} == {"Heim": True, "Keller": False}


# --- the list of changes, the time machine ----------------------------------------


@pytest.mark.parametrize(
    ("network", "on", "before"), [(None, False, True), ("1", False, False)]
)
def test_a_change_notes_the_networks_own_setting(
    network: str | None, on: bool, before: bool
) -> None:
    change = _switch("1", network)._change(on)
    assert (change.before, change.after) == (before, on)


@pytest.mark.asyncio
async def test_taking_back_restores_the_setting_on_a_dark_radio() -> None:
    switch = _switch("1", "1")
    context = Context()
    log = SimpleNamespace(takes_back=lambda c: c is context)
    with (
        patch("custom_components.openwrt_router.switch.async_get_changes") as get,
        patch("custom_components.openwrt_router.switch.async_manual_action") as guard,
        patch.object(switch, "_follow_after_switch"),
    ):
        get.return_value = log
        guard.return_value.__aenter__ = AsyncMock(return_value=MagicMock())
        guard.return_value.__aexit__ = AsyncMock(return_value=False)
        switch._context = context
        await switch.async_turn_on()
        switch._api.set_wifi_state.assert_awaited_once_with("lan_5g", enabled=True)
        switch._context = Context()  # anybody else still gets the reason
        with pytest.raises(ServiceValidationError):
            await switch.async_turn_on()


def test_only_a_running_undo_counts_as_taking_back() -> None:
    log = cl.ChangeLog(MagicMock(), store=MagicMock())
    context = Context()
    assert not log.takes_back(None) and not log.takes_back(context)
    log._undoing[context.id] = "group"
    assert log.takes_back(context) and not log.takes_back(Context())


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("state", "attributes", "expected"),
    [
        ("off", {"radio_off": True, "network_enabled": True}, True),
        ("off", {"radio_off": True, "network_enabled": False}, False),
        ("off", {}, False),
        ("on", {}, True),
    ],
)
async def test_the_list_reads_the_networks_own_setting(
    state: str, attributes: dict[str, Any], expected: bool
) -> None:
    hass = MagicMock()
    hass.states.get.return_value = SimpleNamespace(state=state, attributes=attributes)
    with patch.object(cl, "_switch_entity", return_value="switch.x"):
        assert await cl._switch_state(hass, MagicMock()) is expected


def test_the_time_machine_sees_the_setting_not_the_radio() -> None:
    def mark(device: str | None, network: str | None = None) -> str:
        return fingerprint_from_coordinator(
            SimpleNamespace(wifi_radios=_radios(_uci(device, network)))
        )

    assert mark("1") == mark(None)
    assert mark("1", "1") == mark(None, "1") != mark(None)
