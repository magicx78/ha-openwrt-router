"""Take over settings while adding a router, and change the login later."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from options_kit import flat_texts
import pytest

from custom_components.openwrt_router import config_flow as cf
from custom_components.openwrt_router.api import (
    OpenWrtAuthError,
    OpenWrtConnectionError,
    OpenWrtResponseError,
    OpenWrtTimeoutError,
)
from custom_components.openwrt_router.setup_inherit import (
    INHERITABLE,
    inherited_options,
    settings_list,
)

BACKUP = {
    "config_backup_enabled": True,
    "config_backup_schedule": "daily",
    "config_backup_time": "03:30:00",
    "config_drift_check": True,
}
# Everything that switches, changes, opens or names something.
NEVER = {
    "follow_master_enabled": True,
    "follow_followers": ["other"],
    "follow_networks": ["example"],
    "follow_catch_up": True,
    "follow_align_now": True,
    "allow_link_off": True,
    "port_switches": True,
    "vpn_events": True,
    "vpn_add_devices": True,
    "acl_auto_deploy": False,
    "self_healing_enabled": False,
    "llm_connector_enabled": True,
    "llm_actions_enabled": True,
    "internet_pause_enabled": True,
    "internet_pause_devices": [{"id": "x"}],
    "guest_wifi_qr": True,
    "topology_panel_all_users": True,
    "topology_port_debug": True,
    "export_second_admin": True,
    "discovery_auto": False,
    "wired_presence_devices": ["02:00:00:00:00:01"],
    "wifi_rf_survey": True,
}


# --- the rules ---------------------------------------------------------------


def test_nothing_that_switches_is_taken_over() -> None:
    assert inherited_options(NEVER) == {}
    assert inherited_options({**NEVER, **BACKUP}) == BACKUP
    assert not NEVER.keys() & INHERITABLE.keys()


def test_the_list_of_settings_is_pinned() -> None:
    """A new option is only taken over after somebody looked at it here."""
    assert set(INHERITABLE) == {
        *BACKUP,
        "time_machine_enabled",
        "time_machine_clients",
        "wifi_rf_enabled",
        "wifi_rf_get_status",
        "wifi_rf_assoclist",
        "wifi_rf_lists_at_start",
        "wifi_rf_every_n_polls",
        "traffic_enabled",
        "traffic_station_detail",
        "traffic_sysfs_fallback",
        "traffic_offload_probe",
        "traffic_history_profile",
        "extended_wifi_sensors",
        "away_delay",
        "release_check_enabled",
    }


@pytest.mark.parametrize(
    ("stored", "taken"),
    [
        ({}, {}),
        ({"away_delay": 120, "release_check_enabled": True}, {}),  # defaults
        ({"away_delay": 300}, {"away_delay": 300}),
        ({"release_check_enabled": False}, {"release_check_enabled": False}),
        # details of a switch that is off have no effect
        ({"config_backup_time": "05:00:00", "time_machine_clients": True}, {}),
        # a switch that is on brings its details, also at their default
        ({"config_backup_enabled": True}, BACKUP),
        (
            {**BACKUP, "config_drift_check": False, "config_backup_schedule": "off"},
            {**BACKUP, "config_drift_check": False, "config_backup_schedule": "off"},
        ),
        # malformed values never travel
        ({"config_backup_enabled": "yes", "away_delay": True}, {}),
        ({"away_delay": 5, "traffic_enabled": 1}, {}),
        ({**BACKUP, "config_backup_time": "99:00", "config_backup_schedule": []}, BACKUP),
    ],
)
def test_what_is_taken_over(stored: dict[str, Any], taken: dict[str, Any]) -> None:
    assert inherited_options(stored) == taken


def test_the_list_shown() -> None:
    taken = inherited_options(
        {"wifi_rf_enabled": True, "wifi_rf_every_n_polls": 1, "traffic_enabled": True}
    )
    assert settings_list(taken, "de").splitlines() == [
        "- WLAN-Funkanalyse: **an**",
        "- Funkanalyse: Abstand der Messungen: **1**",
        "- Datenverkehr messen: **an**",
        "- Wie lange Werte aufgehoben werden: **kompakt**",
    ]
    english = settings_list(inherited_options(BACKUP), "en")
    assert "passwords and keys" in english
    assert "Back up automatically: **daily**" in english


@pytest.mark.parametrize(("lang", "index"), [("de", 0), ("en", 1)])
def test_names_match_the_options_dialog(lang: str, index: int) -> None:
    root = Path(cf.__file__).parent / "translations"
    texts = json.loads((root / f"{lang}.json").read_text(encoding="utf-8"))
    labels = flat_texts(texts["options"]["step"]["init"])["data"]
    for key, setting in INHERITABLE.items():
        assert setting.names[index].startswith(labels[key]), key


# --- the dialog --------------------------------------------------------------


def _entry(entry_id: str, options: dict[str, Any], **more: Any) -> SimpleNamespace:
    fields = {"title": entry_id, "source": "user", "data": {}, **more}
    return SimpleNamespace(entry_id=entry_id, options=options, **fields)


def _flow(*entries: Any) -> cf.OpenWrtConfigFlow:
    flow = cf.OpenWrtConfigFlow()
    flow.hass = MagicMock()
    flow.hass.config.language = "de"
    flow.hass.config_entries.async_entries = MagicMock(return_value=list(entries))
    flow.handler = "openwrt_router"
    flow.context = {"source": "user"}
    flow._user_data = {"host": "192.0.2.8", "port": 443}
    flow._board_info = {"hostname": "new-router"}
    return flow


def _offered(form: Any) -> list[str]:
    (selector,) = form["data_schema"].schema.values()
    return [option["value"] for option in selector.config["options"]]


async def test_no_question_without_a_source() -> None:
    flow = _flow(
        _entry("plain", {}),
        _entry("switching", dict(NEVER)),
        _entry("ignored", dict(BACKUP), source="ignore"),
        _entry("switch", dict(BACKUP), data={"device_kind": "snmp_switch"}),
    )
    done = await flow.async_step_finish()
    assert (done["type"], done["options"]) == ("create_entry", {})


@pytest.mark.parametrize(
    ("step", "own"),
    [("finish", {}), ("finish_unchanged", {"acl_auto_deploy": False})],
)
async def test_settings_are_shown_before_they_are_stored(step, own) -> None:
    flow = _flow(_entry("ap", {**NEVER, **BACKUP, "acl_auto_deploy": True}))
    form = await getattr(flow, f"async_step_{step}")()
    assert (form["type"], form["step_id"]) == ("form", "settings_from")
    assert _offered(form) == ["defaults", "ap"]
    assert form["data_schema"]({}) == {"settings_from": "defaults"}

    review = await flow.async_step_settings_from({"settings_from": "ap"})
    assert (review["type"], review["step_id"]) == ("menu", "settings_review")
    assert review["menu_options"] == ["settings_apply", "settings_from"]
    shown = review["description_placeholders"]
    assert shown["source"] == "ap"
    assert len(shown["settings"].splitlines()) == len(BACKUP)

    done = await flow.async_step_settings_apply()
    assert (done["type"], done["title"]) == ("create_entry", "new-router")
    assert done["options"] == {**BACKUP, **own}
    assert done["data"] == {"host": "192.0.2.8", "port": 443}


async def test_defaults_after_looking_at_a_router() -> None:
    """Look, choose again, take nothing: nothing of it stays behind."""
    flow = _flow(_entry("ap", dict(BACKUP)))
    await flow.async_step_finish()
    await flow.async_step_settings_from({"settings_from": "ap"})
    assert (await flow.async_step_settings_from())["type"] == "form"
    done = await flow.async_step_settings_from({"settings_from": "defaults"})
    assert done["options"] == {}


async def test_source_removed_meanwhile() -> None:
    flow = _flow(_entry("ap", dict(BACKUP)), _entry("gone", dict(BACKUP)))
    await flow.async_step_finish()
    flow.hass.config_entries.async_entries.return_value.pop()
    form = await flow.async_step_settings_from({"settings_from": "gone"})
    assert (form["step_id"], _offered(form)) == ("settings_from", ["defaults", "ap"])


@pytest.mark.parametrize("answer", [{"settings_from": "ap"}, {}, None])
async def test_the_only_source_removed_meanwhile(answer) -> None:
    """The router is never added without the owner's choice."""
    flow = _flow(_entry("ap", dict(BACKUP)))
    await flow.async_step_finish()
    flow.hass.config_entries.async_entries.return_value.clear()
    form = await flow.async_step_settings_from(answer)
    assert (form["type"], _offered(form)) == ("form", ["defaults"])


@pytest.mark.parametrize("still_on", [True, False])
async def test_time_machine_switched_off_while_the_list_is_open(still_on) -> None:
    source = _entry("ap", {"time_machine_enabled": True, "away_delay": 300})
    flow = _flow(source)
    await flow.async_step_finish()
    await flow.async_step_settings_from({"settings_from": "ap"})
    source.options["time_machine_enabled"] = still_on
    done = await flow.async_step_settings_apply()
    expected = {"time_machine_enabled": True} if still_on else {}
    assert done["options"] == {**expected, "away_delay": 300}


# --- change the login --------------------------------------------------------

_DATA = {
    "host": "192.0.2.8",
    "port": 443,
    "protocol": "https-insecure",
    "username": "root",
    "password": "old",
}
_NEW = {"username": " admin ", "password": "new"}


def _reconfigure() -> tuple[cf.OpenWrtConfigFlow, Any]:
    entry = _entry("ap", dict(BACKUP), data=dict(_DATA))
    flow = _flow(entry)
    flow.context = {"source": "reconfigure", "entry_id": "ap"}
    flow.hass.config_entries.async_get_known_entry = MagicMock(return_value=entry)
    flow.async_update_reload_and_abort = MagicMock(return_value={"type": "abort"})
    return flow, entry


async def test_new_login_is_checked_and_only_the_login_stored() -> None:
    flow, entry = _reconfigure()
    form = await flow.async_step_reconfigure()
    assert (form["step_id"], form["errors"]) == ("reconfigure", {})
    assert form["data_schema"]({}) == {"username": "root", "password": ""}
    assert "old" not in str(form["description_placeholders"])
    check = AsyncMock(return_value={"hostname": "ap"})
    with patch.object(flow, "_validate_input", check):
        assert (await flow.async_step_reconfigure(dict(_NEW)))["type"] == "abort"
    check.assert_awaited_once_with("192.0.2.8", 443, "admin", "new", "https-insecure")
    flow.async_update_reload_and_abort.assert_called_once_with(
        entry,
        data_updates={"username": "admin", "password": "new"},
        reason="reconfigure_successful",
    )


@pytest.mark.parametrize(
    ("raised", "error"),
    [
        (OpenWrtAuthError("x"), "invalid_auth"),
        (OpenWrtConnectionError("x"), "cannot_connect"),
        (OpenWrtTimeoutError("x"), "timeout"),
        (OpenWrtResponseError("x"), "router_service"),
        (RuntimeError("x"), "unknown"),
    ],
)
async def test_login_that_fails_is_not_stored(raised, error) -> None:
    flow, _entry_ = _reconfigure()
    with patch.object(flow, "_validate_input", side_effect=raised):
        form = await flow.async_step_reconfigure(dict(_NEW))
    assert (form["type"], form["step_id"]) == ("form", "reconfigure")
    assert form["errors"] == {"base": error}
    assert form["data_schema"]({})["username"] == "admin"
    flow.async_update_reload_and_abort.assert_not_called()
