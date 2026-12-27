"""Wi-Fi switches of non-AP interfaces and client lists per radio (1.58.2).

Finding A (2026-12-06): an 802.11s mesh section (UCI ``mode mesh``, no
``ssid``) became a plain Wi-Fi switch named " (2.4 GHz)". Switching it off
cuts off the access point that hangs on the mesh. The unique_id must stay
(``<entry>_wifi_ssid_<section>``, see 1.48.0); the switch must be clearly
marked instead: a speaking name, EntityCategory.CONFIG, the mode attribute,
and no master-router propagation.

Finding B: the client list of a switch matched clients by SSID only, so two
5 GHz radios with the same SSID (``lan_5g`` and ``lan_5g_hi``) listed the
same clients, and a 2.4 GHz switch listed the 5 GHz clients of its SSID.

Radios are parsed by the real api from a UCI answer shaped like the one of
``test_wifi_switch_ids_v1492`` (rpcd-faithful: radios come from ``uci get
wireless``, ifname empty).
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.const import EntityCategory
from homeassistant.core import Context
from homeassistant.exceptions import ServiceValidationError

from custom_components.openwrt_router import repairs
from custom_components.openwrt_router.api import OpenWrtAPI
from custom_components.openwrt_router.const import (
    CLIENT_KEY_MAC,
    CLIENT_KEY_RADIO,
    CLIENT_KEY_SSID,
    RADIO_KEY_BAND,
    RADIO_KEY_CHANNEL,
    RADIO_KEY_IFNAME,
    RADIO_KEY_MODE,
    RADIO_KEY_SSID,
    RADIO_KEY_UCI_SECTION,
)
from custom_components.openwrt_router.switch import OpenWrtWifiSwitchEntity

ENTRY = "entry_ap4"

_UCI: dict[str, dict[str, Any]] = {
    "radio0": {".type": "wifi-device", ".index": 0, "band": "2g", "channel": "6"},
    "radio1": {".type": "wifi-device", ".index": 1, "band": "5g", "channel": "36"},
    "radio2": {".type": "wifi-device", ".index": 2, "band": "5g", "channel": "112"},
    "lan_2g": {
        ".type": "wifi-iface",
        ".index": 3,
        "device": "radio0",
        "mode": "ap",
        "ssid": "Home",
    },
    "lan_5g": {
        ".type": "wifi-iface",
        ".index": 4,
        "device": "radio1",
        "mode": "ap",
        "ssid": "Home",
    },
    "lan_5g_hi": {
        ".type": "wifi-iface",
        ".index": 5,
        "device": "radio2",
        "mode": "ap",
        "ssid": "Home",
    },
    "mesh_laden": {
        ".type": "wifi-iface",
        ".index": 6,
        "device": "radio0",
        "mode": "mesh",
        "mesh_id": "laden",
        "network": "lan",
    },
    "uplink": {
        ".type": "wifi-iface",
        ".index": 7,
        "device": "radio1",
        "mode": "sta",
        "ssid": "up",
    },
}

# Kernel interfaces of this router as the per-device iwinfo reads report
# them (coordinator.data.ap_interfaces, polled anyway).
_AP_INTERFACES = [
    {RADIO_KEY_IFNAME: "phy0-ap0", RADIO_KEY_SSID: "Home", RADIO_KEY_BAND: "2.4g"},
    {RADIO_KEY_IFNAME: "phy1-ap0", RADIO_KEY_SSID: "Home", RADIO_KEY_BAND: "5g"},
    {RADIO_KEY_IFNAME: "phy2-ap0", RADIO_KEY_SSID: "Home", RADIO_KEY_BAND: "5g"},
]


def _client(mac: str, ssid: str, radio: str) -> dict[str, Any]:
    return {CLIENT_KEY_MAC: mac, CLIENT_KEY_SSID: ssid, CLIENT_KEY_RADIO: radio}


_CLIENTS = [
    _client("02:00:00:00:00:01", "Home", "phy0-ap0"),
    _client("02:00:00:00:00:02", "Home", "phy1-ap0"),
    _client("02:00:00:00:00:03", "Home", "phy2-ap0"),
]


def _radios(uci: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    api = OpenWrtAPI(
        host="192.0.2.1",
        port=80,
        username="root",
        password="pw",
        session=MagicMock(),
        protocol="http",
    )
    return api._parse_uci_wireless(uci if uci is not None else _UCI)


def _switches(
    radios: list[dict[str, Any]],
    *,
    clients: list[dict[str, Any]] | None = None,
    ap_interfaces: list[dict[str, Any]] | None = None,
) -> dict[str, OpenWrtWifiSwitchEntity]:
    coordinator = MagicMock()
    coordinator.data.wifi_radios = radios
    coordinator.data.clients = clients or []
    coordinator.data.ap_interfaces = ap_interfaces or []
    entry = MagicMock()
    entry.entry_id = ENTRY
    out = {}
    for radio in radios:
        switch = OpenWrtWifiSwitchEntity(coordinator, AsyncMock(), entry, radio)
        switch.hass = MagicMock()
        out[radio[RADIO_KEY_UCI_SECTION]] = switch
    return out


def _attrs(switch: OpenWrtWifiSwitchEntity) -> dict[str, Any]:
    with patch(
        "custom_components.openwrt_router.switch.follow_attributes",
        return_value={},
    ):
        return switch.extra_state_attributes


def _macs(switch: OpenWrtWifiSwitchEntity) -> list[str]:
    return [c["mac"] for c in _attrs(switch)["clients"]]


# --- finding A: non-AP interfaces --------------------------------------------


def test_unique_ids_unchanged_for_every_section():
    switches = _switches(_radios())
    assert [s.unique_id for s in switches.values()] == [
        f"{ENTRY}_wifi_ssid_lan_2g",
        f"{ENTRY}_wifi_ssid_lan_5g",
        f"{ENTRY}_wifi_ssid_lan_5g_hi",
        f"{ENTRY}_wifi_ssid_mesh_laden",
        f"{ENTRY}_wifi_ssid_uplink",
    ]


def test_mesh_switch_is_named_categorised_and_carries_its_mode():
    mesh = _switches(_radios())["mesh_laden"]
    assert mesh.name == "Mesh laden (2.4 GHz)"
    assert mesh.entity_category is EntityCategory.CONFIG
    attrs = _attrs(mesh)
    assert attrs["mode"] == "mesh"
    assert attrs["mesh_id"] == "laden"
    assert attrs["connected_clients"] == 0
    assert attrs["clients"] == []


def test_mesh_without_mesh_id_falls_back_to_the_section_name():
    uci = {**_UCI, "mesh_laden": {**_UCI["mesh_laden"]}}
    del uci["mesh_laden"]["mesh_id"]
    mesh = _switches(_radios(uci))["mesh_laden"]
    assert mesh.name == "Mesh mesh_laden (2.4 GHz)"


def test_sta_switch_is_an_uplink_in_the_config_category():
    sta = _switches(_radios())["uplink"]
    assert sta.name == "Uplink up (5 GHz)"
    assert sta.entity_category is EntityCategory.CONFIG
    assert _attrs(sta)["mode"] == "sta"


def test_ap_switch_keeps_name_and_category():
    ap = _switches(_radios())["lan_5g"]
    assert ap.name == "Home (5 GHz)"
    assert ap.entity_category is None
    assert _attrs(ap)["mode"] == "ap"


@pytest.mark.parametrize(
    ("mode", "label"),
    [
        ("Client", "Uplink"),
        ("Mesh Point", "Mesh"),
        ("adhoc", "Ad-hoc"),
        ("monitor", "Monitor"),
    ],
)
def test_non_ap_modes_of_every_vocabulary(mode: str, label: str):
    radio = {
        RADIO_KEY_UCI_SECTION: "x",
        RADIO_KEY_SSID: "net",
        RADIO_KEY_BAND: "5g",
        RADIO_KEY_MODE: mode,
    }
    switch = _switches([radio])["x"]
    assert switch.name.startswith(f"{label} ")
    assert switch.entity_category is EntityCategory.CONFIG


def test_mode_from_ap_interfaces_when_the_radio_has_none():
    """SSH fallback: wifi_radios carry no mode, the AP list of the poll does."""
    radio = {
        RADIO_KEY_UCI_SECTION: "uplink",
        RADIO_KEY_IFNAME: "uplink",
        RADIO_KEY_SSID: "up",
        RADIO_KEY_BAND: "5g",
    }
    ap_ifaces = [{RADIO_KEY_UCI_SECTION: "uplink", RADIO_KEY_MODE: "sta"}]
    sta = _switches([radio], ap_interfaces=ap_ifaces)["uplink"]
    assert sta.name == "Uplink up (5 GHz)"
    assert sta.entity_category is EntityCategory.CONFIG


@pytest.mark.asyncio
async def test_switching_a_mesh_interface_never_reaches_the_master_router():
    mesh = _switches(_radios())["mesh_laden"]
    mesh._entry.options = {"allow_link_off": True}
    mesh._api.set_wifi_state = AsyncMock(return_value=True)
    mesh.coordinator.async_request_refresh = AsyncMock()
    with (
        patch(
            "custom_components.openwrt_router.switch.async_after_manual_switch"
        ) as follow,
        patch("custom_components.openwrt_router.switch.async_manual_action") as guard,
    ):
        guard.return_value.__aenter__ = AsyncMock(return_value=MagicMock())
        guard.return_value.__aexit__ = AsyncMock(return_value=False)
        await mesh.async_turn_off()
    mesh._api.set_wifi_state.assert_awaited_once_with("mesh_laden", enabled=False)
    follow.assert_not_called()


def _ready(switch: OpenWrtWifiSwitchEntity, user_id: str | None) -> None:
    switch._entry.title = "Router A"
    switch._entry.options = {}
    switch._context = Context(user_id=user_id)
    switch._api.set_wifi_state = AsyncMock(return_value=True)
    switch.coordinator.async_request_refresh = AsyncMock()


@pytest.mark.asyncio
@pytest.mark.parametrize("section", ["mesh_laden", "uplink"])
@pytest.mark.parametrize("user_id", ["user1", None])
async def test_a_link_stays_on_and_an_automation_opens_a_repair(section, user_id):
    switch = _switches(_radios())[section]
    _ready(switch, user_id)
    with patch("custom_components.openwrt_router.issues.ir") as registry:
        with pytest.raises(ServiceValidationError) as err:
            await switch.async_turn_off()
        await_count = registry.async_create_issue.call_count
    assert err.value.translation_key == "link_off_blocked"
    assert err.value.translation_placeholders == {
        "router": "Router A",
        "network": switch.name,
    }
    switch._api.set_wifi_state.assert_not_called()
    assert await_count == (1 if user_id is None else 0)
    if user_id is None:
        call = registry.async_create_issue.call_args
        assert call.args[2] == f"link_off_blocked_{ENTRY}"
        assert call.kwargs["is_fixable"] is True


@pytest.mark.asyncio
async def test_turning_a_link_on_is_never_refused():
    mesh = _switches(_radios())["mesh_laden"]
    _ready(mesh, None)
    with patch("custom_components.openwrt_router.switch.async_manual_action") as guard:
        guard.return_value.__aenter__ = AsyncMock(return_value=MagicMock())
        guard.return_value.__aexit__ = AsyncMock(return_value=False)
        await mesh.async_turn_on()
    mesh._api.set_wifi_state.assert_awaited_once_with("mesh_laden", enabled=True)


@pytest.mark.asyncio
async def test_the_repair_only_sets_the_option():
    entry = MagicMock(entry_id=ENTRY, title="Router A", options={"away_delay": 300})
    hass = SimpleNamespace(config_entries=MagicMock())
    hass.config_entries.async_get_entry.return_value = entry
    flow = await repairs.async_create_fix_flow(
        hass,
        f"link_off_blocked_{ENTRY}",
        {"entry_id": ENTRY, "kind": "link_off_blocked", "network": "Mesh laden"},
    )
    flow.hass, flow.flow_id, flow.handler = hass, "f", "openwrt_router"
    form = await flow.async_step_init()
    assert form["description_placeholders"] == {
        "router": "Router A",
        "network": "Mesh laden",
    }
    hass.config_entries.async_update_entry.assert_not_called()
    assert (await flow.async_step_confirm({}))["type"] == "create_entry"
    hass.config_entries.async_update_entry.assert_called_once_with(
        entry, options={"away_delay": 300, "allow_link_off": True}
    )
    hass.config_entries.async_schedule_reload.assert_not_called()


@pytest.mark.asyncio
async def test_switching_an_ap_still_reaches_the_master_router():
    ap = _switches(_radios())["lan_5g"]
    ap._api.set_wifi_state = AsyncMock(return_value=True)
    ap.coordinator.async_request_refresh = AsyncMock()
    with (
        patch(
            "custom_components.openwrt_router.switch.async_after_manual_switch"
        ) as follow,
        patch("custom_components.openwrt_router.switch.async_manual_action") as guard,
    ):
        guard.return_value.__aenter__ = AsyncMock(return_value=MagicMock())
        guard.return_value.__aexit__ = AsyncMock(return_value=False)
        await ap.async_turn_off()
    follow.assert_called_once()
    assert follow.call_args.args[2:5] == ("Home", "5g", False)


def test_mesh_id_comes_from_the_uci_answer_without_new_keys_elsewhere():
    radios = {r[RADIO_KEY_UCI_SECTION]: r for r in _radios()}
    assert radios["mesh_laden"]["mesh_id"] == "laden"
    assert "mesh_id" not in radios["lan_5g"]


def test_mesh_id_from_network_wireless_status():
    api = OpenWrtAPI(
        host="192.0.2.1",
        port=80,
        username="root",
        password="pw",
        session=MagicMock(),
        protocol="http",
    )
    status = {
        "radio0": {
            "config": {"band": "2g", "channel": "6"},
            "interfaces": [
                {
                    "ifname": "phy0-mesh0",
                    "config": {
                        "section": "mesh_laden",
                        "mode": "mesh",
                        "mesh_id": "laden",
                    },
                },
                {
                    "ifname": "phy0-ap0",
                    "config": {"section": "lan_2g", "mode": "ap", "ssid": "Home"},
                },
            ],
        }
    }
    radios = {r[RADIO_KEY_UCI_SECTION]: r for r in api._parse_wireless_status(status)}
    assert radios["mesh_laden"]["mesh_id"] == "laden"
    assert "mesh_id" not in radios["lan_2g"]


# --- finding B: clients per radio ----------------------------------------------


def test_same_ssid_on_two_5ghz_radios_shows_no_wrong_list():
    """UCI path: nothing ties lan_5g / lan_5g_hi to phy1-ap0 / phy2-ap0."""
    switches = _switches(_radios(), clients=_CLIENTS, ap_interfaces=_AP_INTERFACES)
    for section in ("lan_5g", "lan_5g_hi"):
        attrs = _attrs(switches[section])
        assert attrs["clients"] == []
        assert attrs["connected_clients"] is None


def _with_channels(
    configured: tuple[str, str, str], in_use: tuple[int, int, int]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The router above with a channel per radio, as UCI and iwinfo say it."""
    uci = {k: dict(v) for k, v in _UCI.items()}
    for number, channel in enumerate(configured):
        uci[f"radio{number}"]["channel"] = channel
    live = [
        {**iface, RADIO_KEY_CHANNEL: channel}
        for iface, channel in zip(_AP_INTERFACES, in_use, strict=True)
    ]
    return _radios(uci), live


def test_fixed_channels_name_the_interface_of_same_ssid_radios():
    radios, live = _with_channels(("1", "36", "100"), (1, 36, 100))
    switches = _switches(radios, clients=_CLIENTS, ap_interfaces=live)
    assert _macs(switches["lan_5g"]) == ["02:00:00:00:00:02"]
    assert _macs(switches["lan_5g_hi"]) == ["02:00:00:00:00:03"]
    assert _macs(switches["lan_2g"]) == ["02:00:00:00:00:01"]
    # the configured channel is no measured one: no channel sensor from it
    assert all(RADIO_KEY_CHANNEL not in r for r in radios)


@pytest.mark.parametrize(
    ("configured", "in_use"),
    [
        (("1", "auto", "100"), (1, 36, 100)),  # one radio chooses itself
        (("1", "36", "100"), (1, 36, 52)),  # moved away (DFS)
        (("1", "36", "36"), (1, 36, 36)),  # both on one channel
    ],
)
def test_unsure_channels_still_show_no_list(configured, in_use):
    radios, live = _with_channels(configured, in_use)
    switches = _switches(radios, clients=_CLIENTS, ap_interfaces=live)
    assert _attrs(switches["lan_5g"])["connected_clients"] is None


def test_same_ssid_on_two_bands_lists_only_the_clients_of_its_band():
    switches = _switches(_radios(), clients=_CLIENTS, ap_interfaces=_AP_INTERFACES)
    assert _macs(switches["lan_2g"]) == ["02:00:00:00:00:01"]
    assert _attrs(switches["lan_2g"])["connected_clients"] == 1


def test_known_kernel_ifname_selects_exactly_its_clients():
    """network.wireless path: the radio's ifname is the hostapd interface."""
    radios = [
        {
            RADIO_KEY_UCI_SECTION: "lan_5g",
            RADIO_KEY_IFNAME: "phy1-ap0",
            RADIO_KEY_SSID: "Home",
            RADIO_KEY_BAND: "5g",
            RADIO_KEY_MODE: "ap",
        },
        {
            RADIO_KEY_UCI_SECTION: "lan_5g_hi",
            RADIO_KEY_IFNAME: "phy2-ap0",
            RADIO_KEY_SSID: "Home",
            RADIO_KEY_BAND: "5g",
            RADIO_KEY_MODE: "ap",
        },
    ]
    switches = _switches(radios, clients=_CLIENTS, ap_interfaces=_AP_INTERFACES)
    assert _macs(switches["lan_5g"]) == ["02:00:00:00:00:02"]
    assert _macs(switches["lan_5g_hi"]) == ["02:00:00:00:00:03"]


def test_unique_ssid_without_interface_data_keeps_the_ssid_match():
    """No AP interface list (e.g. UCI fallback without iwinfo): as before."""
    radios = [
        {
            RADIO_KEY_UCI_SECTION: "lan_5g",
            RADIO_KEY_IFNAME: "",
            RADIO_KEY_SSID: "Home",
            RADIO_KEY_BAND: "5g",
            RADIO_KEY_MODE: "ap",
        },
    ]
    switches = _switches(radios, clients=_CLIENTS)
    assert len(_macs(switches["lan_5g"])) == 3


# --- review of 1.58.2 ----------------------------------------------------------


def test_a_disabled_twin_does_not_hide_the_clients():
    uci = {**_UCI, "lan_5g_hi": {**_UCI["lan_5g_hi"], "disabled": "1"}}
    switches = _switches(_radios(uci), clients=_CLIENTS, ap_interfaces=_AP_INTERFACES)
    # phy2-ap0 is a 5 GHz interface too: band alone cannot exclude it, but
    # with the twin off, every "Home" client in 5 GHz belongs to lan_5g.
    assert _macs(switches["lan_5g"]) == ["02:00:00:00:00:02", "02:00:00:00:00:03"]
    assert _attrs(switches["lan_5g_hi"])["connected_clients"] == 0


@pytest.mark.asyncio
async def test_ssh_fallback_marks_sta_even_with_iwinfo_ap_interfaces():
    """SSH radios carry the non-AP mode of `uci show`; AP sections none."""
    text = "wireless.radio1=wifi-device\nwireless.radio1.band='5g'\nwireless.lan_5g=wifi-iface\nwireless.lan_5g.device='radio1'\nwireless.lan_5g.mode='ap'\nwireless.lan_5g.ssid='Home'\nwireless.uplink=wifi-iface\nwireless.uplink.device='radio1'\nwireless.uplink.mode='sta'\nwireless.uplink.ssid='up'"
    api = OpenWrtAPI(
        host="192.0.2.1",
        port=80,
        username="root",
        password="pw",
        session=MagicMock(),
        protocol="http",
    )
    with patch.object(api, "_asyncssh_run", AsyncMock(return_value=(0, text, b""))):
        radios = await api._get_wifi_status_ssh()
    by_section = {r[RADIO_KEY_UCI_SECTION]: r for r in radios}
    assert by_section["uplink"][RADIO_KEY_MODE] == "sta"
    assert RADIO_KEY_MODE not in by_section["lan_5g"]
    # AP interfaces from per-device iwinfo reads have no UCI section.
    ap_ifaces = [{RADIO_KEY_IFNAME: "phy1-ap0", RADIO_KEY_MODE: "Master"}]
    switches = _switches(radios, ap_interfaces=ap_ifaces)
    assert switches["uplink"].name == "Uplink up (5 GHz)"
    assert switches["uplink"].entity_category is EntityCategory.CONFIG
    assert switches["lan_5g"].name == "Home (5 GHz)"
    assert switches["lan_5g"].entity_category is None


def test_uplink_switch_carries_no_master_router_status():
    sta = _switches(_radios())["uplink"]
    with patch(
        "custom_components.openwrt_router.switch.follow_attributes",
        return_value={"follows": "T-gw"},
    ) as follow:
        attrs = sta.extra_state_attributes
    follow.assert_not_called()
    assert "follows" not in attrs


@pytest.mark.asyncio
async def test_mode_changed_on_the_router_applies_without_reload():
    radios = _radios()
    ap = _switches(radios)["lan_5g"]
    ap._entry.options = {"allow_link_off": True}
    ap._api.set_wifi_state = AsyncMock(return_value=True)
    ap.coordinator.async_request_refresh = AsyncMock()
    lan_5g = next(r for r in radios if r[RADIO_KEY_UCI_SECTION] == "lan_5g")
    lan_5g[RADIO_KEY_MODE] = "sta"
    assert _attrs(ap)["mode"] == "sta"
    assert ap.name == "Uplink Home (5 GHz)"
    with (
        patch(
            "custom_components.openwrt_router.switch.async_after_manual_switch"
        ) as follow,
        patch("custom_components.openwrt_router.switch.async_manual_action") as guard,
    ):
        guard.return_value.__aenter__ = AsyncMock(return_value=MagicMock())
        guard.return_value.__aexit__ = AsyncMock(return_value=False)
        await ap.async_turn_off()
    follow.assert_not_called()
