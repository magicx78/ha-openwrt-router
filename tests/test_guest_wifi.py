"""Guest Wi-Fi with a QR code (guest_wifi.py): rules, rights, secrecy.

Routers are simulated: ``uci get wireless`` answers like rpcd through the real
``OpenWrtAPI``; the SSH way answers ``uci show wireless``. Names, passwords
and addresses are invented.
"""

from __future__ import annotations

import json
import logging
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.http import KEY_HASS

from custom_components.openwrt_router import guest_wifi as gw
from custom_components.openwrt_router.api import (
    OpenWrtAPI,
    OpenWrtResponseError,
    OpenWrtTimeoutError,
)
from custom_components.openwrt_router.const import OPTION_GUEST_WIFI_QR
from custom_components.openwrt_router.diagnostics import _redact
from custom_components.openwrt_router.topology_panel import (
    _PANEL_ACCESS_KEY,
    _PANEL_VIEW_DISABLED_KEY,
)

GUEST = "Beispiel-Gast"
HOME = "Beispiel-Heim"
GUEST_PW = "gast-geheim-1"
HOME_PW = "heim-geheim-1"


def iface(ssid: str, network: Any, key: str | None, **extra: Any) -> dict[str, Any]:
    section = {
        ".type": "wifi-iface",
        "device": "radio0",
        "mode": "ap",
        "ssid": ssid,
        "network": network,
        "encryption": "psk2+ccmp",
        **extra,
    }
    if key is not None:
        section["key"] = key
    return {k: v for k, v in section.items() if v is not None}


def config(*sections: dict[str, Any], **radio: Any) -> dict[str, Any]:
    return {
        "radio0": {".type": "wifi-device", "band": "2g", **radio},
        **{f"wifi{i}": s for i, s in enumerate(sections)},
    }


def router_config(**guest: Any) -> dict[str, Any]:
    return config(
        iface(HOME, "lan", HOME_PW),
        iface(GUEST, "guest", guest.pop("key", GUEST_PW), **guest),
    )


def radio(ssid: str, guest: bool, enabled: bool = True, mode: str = "ap") -> dict:
    return {"ssid": ssid, "is_guest": guest, "enabled": enabled, "mode": mode}


def make_api(values: dict[str, Any] | None, calls: list | None = None) -> OpenWrtAPI:
    """Real API client against an rpcd model; ``None``: ubus refuses the read."""

    def post(url, json=None, **kwargs):
        obj, method, args = json["params"][1:4]
        if calls is not None:
            calls.append((obj, method, dict(args)))
        result: list[Any] = [3]
        if (obj, method) == ("session", "login"):
            result = [0, {"ubus_rpc_session": "a" * 32, "timeout": 300}]
        elif (obj, method) == ("uci", "get") and values is not None:
            assert args == {"config": "wireless"}
            result = [0, {"values": values}]
        resp = AsyncMock()
        resp.status = 200
        resp.json = AsyncMock(
            return_value={"jsonrpc": "2.0", "id": 1, "result": result}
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


def make_entry(
    entry_id: str, api: Any, radios: list, **options: Any
) -> SimpleNamespace:
    coordinator = SimpleNamespace(
        api=api, data=SimpleNamespace(wifi_radios=radios), last_update_success=True
    )
    return SimpleNamespace(
        entry_id=entry_id,
        data={},
        options=options,
        state=ConfigEntryState.LOADED,
        runtime_data=SimpleNamespace(coordinator=coordinator),
    )


RADIOS = [radio(HOME, False), radio(GUEST, True)]


def make_hass(*entries: SimpleNamespace, open_to_all: bool = True) -> MagicMock:
    hass = MagicMock()
    hass.data = {_PANEL_ACCESS_KEY: {"a": open_to_all}}
    hass.config_entries.async_entries.return_value = list(entries)

    def update(entry: Any, *, options: dict[str, Any]) -> None:
        entry.options = options

    hass.config_entries.async_update_entry.side_effect = update
    return hass


class Req(dict):
    def __init__(self, hass: Any, body: Any = None, *, admin: bool = True) -> None:
        super().__init__()
        self.app = {KEY_HASS: hass}
        self[KEY_HASS_USER] = SimpleNamespace(is_admin=admin, id="user-1")
        self._body = body

    async def json(self) -> Any:
        if self._body is ValueError:
            raise ValueError
        return self._body


async def listing(hass: Any, *, admin: bool = True) -> Any:
    return await gw.OpenWrtGuestWifiView().get(Req(hass, admin=admin))


async def release(hass: Any, *, admin: bool = True, **body: Any) -> Any:
    request = Req(hass, {"ssid": GUEST, "released": True, **body}, admin=admin)
    return await gw.OpenWrtGuestWifiReleaseView().post(request)


async def show(hass: Any, ssid: Any = GUEST, *, admin: bool = True) -> Any:
    return await gw.OpenWrtGuestWifiShowView().post(
        Req(hass, {"ssid": ssid}, admin=admin)
    )


def body(response: Any) -> Any:
    return json.loads(response.body)


def code(values: dict[str, Any] | list, ssid: str = GUEST) -> str:
    with pytest.raises(gw.GuestWifiError) as err:
        gw.find_access(values if isinstance(values, list) else [values], ssid)
    return err.value.code


# --- rules ----------------------------------------------------------------------


def test_guest_network_gives_password_and_qr_text() -> None:
    access = gw.find_access([router_config()], GUEST)
    assert access.password == GUEST_PW
    assert gw.qr_text(access) == f"WIFI:T:WPA;S:{GUEST};P:{GUEST_PW};;"
    assert GUEST_PW not in repr(access)


def test_qr_text_escapes_hidden_and_open() -> None:
    access = gw.GuestAccess('a;b,c:d"e\\f', "p;w", hidden=True)
    assert gw.qr_text(access) == (
        'WIFI:T:WPA;S:a\\;b\\,c\\:d\\"e\\\\f;P:p\\;w;H:true;;'
    )
    for encryption in ("none", "owe", None):
        open_net = config(iface(GUEST, "guest", None, encryption=encryption))
        found = gw.find_access([open_net], GUEST)
        assert gw.qr_text(found) == f"WIFI:T:nopass;S:{GUEST};;"


@pytest.mark.parametrize("network", ["lan", "LAN", ["guest", "lan"], "guest lan", None])
def test_home_network_is_refused(network: Any) -> None:
    assert code(config(iface(GUEST, network, GUEST_PW))) == "home_network"


def test_main_wifi_is_refused_whatever_another_router_says() -> None:
    assert code(router_config(), HOME) == "home_network"
    elsewhere = config(iface(HOME, "guest", "anderes-geheim"))
    assert code([elsewhere, router_config()], HOME) == "home_network"


def test_password_of_another_network_is_refused() -> None:
    assert code(router_config(key=HOME_PW)) == "shared_password"
    # also when the other network is on another router
    guest_only = config(iface(GUEST, "guest", HOME_PW))
    home_only = config(iface(HOME, "lan", HOME_PW))
    assert code([guest_only, home_only]) == "shared_password"
    sae = config(iface(HOME, "lan", None, encryption="sae", sae_password=[HOME_PW]))
    assert code([guest_only, sae]) == "shared_password"


def test_repeater_joined_to_the_guest_network_is_no_conflict() -> None:
    uplink = config(iface(GUEST, "wwan", GUEST_PW, mode="sta"))
    assert gw.find_access([uplink, router_config()], GUEST).password == GUEST_PW
    assert code(uplink) == "not_found"


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        ({"key": None}, "no_password"),
        ({"encryption": "wpa2"}, "unsupported_security"),
        ({"encryption": "wep-open", "key": "1"}, "unsupported_security"),
        ({"key": "ab" * 32}, "unsupported_security"),
    ],
)
def test_no_qr_code_for(extra: dict[str, Any], expected: str) -> None:
    assert code(router_config(**extra)) == expected


@pytest.mark.parametrize(
    "encryption", ["psk2", "psk-mixed+tkip+ccmp", "sae", "sae-mixed"]
)
def test_personal_security_kinds(encryption: str) -> None:
    values = router_config(encryption=encryption)
    assert gw.find_access([values], GUEST).password == GUEST_PW


def test_switched_on_section_wins() -> None:
    values = config(
        iface(GUEST, "guest", "altes-geheim", disabled="1"),
        iface(GUEST, "guest", GUEST_PW),
    )
    assert gw.find_access([values], GUEST).password == GUEST_PW


# --- reading the router -----------------------------------------------------------


async def test_api_reads_once_over_ubus() -> None:
    calls: list = []
    values = await make_api(router_config(), calls).async_read_wireless_secrets()
    assert values == router_config()
    assert [c[:2] for c in calls] == [("session", "login"), ("uci", "get")]


async def test_api_falls_back_to_ssh() -> None:
    api = make_api(None)
    text = "\n".join(
        [
            "wireless.radio0=wifi-device",
            "wireless.@wifi-iface[0]=wifi-iface",
            "wireless.@wifi-iface[0].device='radio0'",
            f"wireless.@wifi-iface[0].ssid='{GUEST}'",
            "wireless.@wifi-iface[0].network='guest'",
            "wireless.@wifi-iface[0].encryption='psk2'",
            "wireless.@wifi-iface[0].key='it'\\''s geheim'",
        ]
    )
    api._asyncssh_run = AsyncMock(return_value=(0, text, b""))
    values = await api.async_read_wireless_secrets()
    assert gw.find_access([values], GUEST).password == "it's geheim"

    api._asyncssh_run = AsyncMock(return_value=(1, GUEST_PW, GUEST_PW.encode()))
    with pytest.raises(OpenWrtResponseError) as err:
        await api.async_read_wireless_secrets()
    assert GUEST_PW not in str(err.value)
    api._asyncssh_run = AsyncMock(return_value=(-2, "", b""))
    with pytest.raises((OpenWrtResponseError, OpenWrtTimeoutError)):
        await api.async_read_wireless_secrets()


# --- routes: rights ------------------------------------------------------------------


async def test_list_never_reads_a_router_or_names_a_password() -> None:
    calls: list = []
    hass = make_hass(make_entry("a", make_api(router_config(), calls), RADIOS))
    admin = await listing(hass)
    assert body(admin) == {
        "networks": [
            {
                "ssid": GUEST,
                "active": True,
                "can_show": False,
                "released": False,
                "all_users": False,
            }
        ],
        "can_manage": True,
        "others": [HOME],
    }
    assert body(await listing(hass, admin=False)) == {
        "networks": [{"ssid": GUEST, "active": True, "can_show": False}],
        "can_manage": False,
    }
    assert admin.headers["Cache-Control"] == "no-store"
    assert calls == []


async def test_state_unknown_without_a_fresh_poll_and_off() -> None:
    entry = make_entry("a", None, [radio(GUEST, True, enabled=False)])
    hass = make_hass(entry)
    assert body(await listing(hass))["networks"][0]["active"] is False
    entry.runtime_data.coordinator.last_update_success = False
    assert body(await listing(hass))["networks"][0]["active"] is None


async def test_nothing_is_shown_before_the_release() -> None:
    calls: list = []
    hass = make_hass(make_entry("a", make_api(router_config(), calls), RADIOS))
    for ssid in (GUEST, HOME, "gibt-es-nicht"):
        response = await show(hass, ssid)
        assert response.status == 404
        assert body(response)["code"] == "not_released"
    assert calls == []


async def test_release_show_and_withdraw() -> None:
    first = make_entry("a", make_api(router_config()), RADIOS, other_option=1)
    second = make_entry("b", make_api(router_config()), RADIOS)
    hass = make_hass(first, second)
    response = await release(hass)
    assert response.status == 200
    assert body(response)["networks"][0]["can_show"] is True
    stored = [{"ssid": GUEST, "all_users": False}]
    assert first.options == {"other_option": 1, OPTION_GUEST_WIFI_QR: stored}
    assert second.options == {OPTION_GUEST_WIFI_QR: stored}

    shown = await show(hass)
    assert shown.status == 200
    assert shown.headers["Cache-Control"] == "no-store"
    assert body(shown) == {
        "ssid": GUEST,
        "password": GUEST_PW,
        "qr": f"WIFI:T:WPA;S:{GUEST};P:{GUEST_PW};;",
    }

    assert (await release(hass, released=False)).status == 200
    assert first.options[OPTION_GUEST_WIFI_QR] == []
    assert (await show(hass)).status == 404


async def test_other_users_only_with_their_own_release() -> None:
    hass = make_hass(make_entry("a", make_api(router_config()), RADIOS))
    refused = await release(hass, admin=False)
    assert refused.status == 403
    hass.config_entries.async_update_entry.assert_not_called()

    await release(hass)
    response = await show(hass, admin=False)
    assert (response.status, body(response)["code"]) == (403, "not_allowed")
    assert body(await listing(hass, admin=False))["networks"][0]["can_show"] is False

    await release(hass, all_users=True)
    assert body(await show(hass, admin=False))["password"] == GUEST_PW


async def test_closed_panel_and_unloaded_integration() -> None:
    entry = make_entry("a", make_api(router_config()), RADIOS)
    entry.options = {OPTION_GUEST_WIFI_QR: [{"ssid": GUEST, "all_users": True}]}
    hass = make_hass(entry, open_to_all=False)
    assert (await listing(hass, admin=False)).status == 403
    assert (await show(hass, admin=False)).status == 403
    assert (await show(hass)).status == 200
    hass.data[_PANEL_VIEW_DISABLED_KEY] = True
    assert (await listing(hass)).status == 410
    assert (await show(hass)).status == 410
    assert (await release(hass)).status == 410


async def test_main_wifi_can_never_be_released() -> None:
    entry = make_entry("a", make_api(router_config()), RADIOS)
    hass = make_hass(entry)
    first = await release(hass, ssid=HOME)
    assert (first.status, body(first)["code"]) == (409, "confirm_required")
    second = await release(hass, ssid=HOME, confirmed=True)
    assert (second.status, body(second)["code"]) == (409, "home_network")
    assert entry.options == {}
    # not even with a hand-made option: the rule runs again on every show
    entry.options = {OPTION_GUEST_WIFI_QR: [{"ssid": HOME, "all_users": True}]}
    response = await show(hass, HOME)
    assert (response.status, body(response)["code"]) == (409, "home_network")
    assert HOME_PW not in response.body.decode()


async def test_unreachable_routers() -> None:
    broken = SimpleNamespace(
        async_read_wireless_secrets=AsyncMock(side_effect=OpenWrtTimeoutError("x"))
    )
    alone = make_hass(make_entry("a", broken, RADIOS))
    assert (await release(alone)).status == 502
    both = make_hass(
        make_entry("a", broken, RADIOS), make_entry("b", make_api(router_config()), [])
    )
    assert (await release(both)).status == 200


@pytest.mark.parametrize(
    "bad",
    [
        ValueError,
        [],
        {},
        {"ssid": ""},
        {"ssid": 1},
        {"ssid": "ä" * 17},
        {"ssid": GUEST, "extra": 1},
        {"ssid": GUEST, "released": "yes"},
    ],
)
async def test_bad_bodies(bad: Any) -> None:
    hass = make_hass(make_entry("a", make_api(router_config()), RADIOS))
    for view in (gw.OpenWrtGuestWifiReleaseView(), gw.OpenWrtGuestWifiShowView()):
        assert (await view.post(Req(hass, bad))).status == 400


# --- secrecy --------------------------------------------------------------------------


async def test_password_reaches_neither_log_nor_options_nor_audit(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    emitted: list[Any] = []
    core = MagicMock()
    core.emit.side_effect = lambda *a, **k: emitted.append((a, k))
    monkeypatch.setattr(
        "custom_components.openwrt_router.config_api.async_get_configuration_api",
        AsyncMock(return_value=core),
    )
    entry = make_entry("a", make_api(router_config()), RADIOS)
    hass = make_hass(entry)
    with caplog.at_level(logging.DEBUG):
        await release(hass, all_users=True)
        assert body(await show(hass))["password"] == GUEST_PW
        await show(hass, HOME)
    assert [e[0][0] for e in emitted] == [gw.EVENT_RELEASED, gw.EVENT_SHOWN]
    for text in (caplog.text, repr(entry.options), repr(emitted), repr(hass.data)):
        assert GUEST_PW not in text
        assert HOME_PW not in text
    assert GUEST not in repr(emitted)
    assert GUEST not in repr(_redact(dict(entry.options)))


async def test_audit_entry_reaches_the_real_audit_log(tmp_path) -> None:
    from core_test_provider import start_env, stop_env
    from core_testkit import FakeDisks

    with FakeDisks().patch() as disks:
        env = await start_env(disks, tmp_path)
        try:
            await gw.async_audit(env.hass, gw.EVENT_SHOWN, "user-1", {})
            events = env.api.events(types=[gw.EVENT_SHOWN])
            assert [e.type for e in events] == [gw.EVENT_SHOWN]
            assert events[0].actor.user_id == "user-1"
        finally:
            await stop_env(env)
