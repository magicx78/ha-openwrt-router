"""Options of the configuration manager (plan 2026-11-18, section 2).

Schedule, time and drift check appear together with config_backup_enabled,
are saved with the other options (no update listener, no reload) and have
translations in strings.json, en.json and de.json. Mocks only.
"""

from __future__ import annotations

import inspect
import json
from pathlib import Path
from unittest.mock import MagicMock, PropertyMock, patch

from options_kit import flat_schema, flat_texts
import pytest
import voluptuous as vol
from config_manager_kit import ON, cm_env, stop
from core_test_provider import short_tmp_path  # noqa: F401 - Windows path limit
from core_testkit import FakeDisks

import custom_components.openwrt_router as integration
from custom_components.openwrt_router import config_flow as cf
from custom_components.openwrt_router.const import (
    CONFIG_BACKUP_SCHEDULE_DAILY,
    CONFIG_BACKUP_SCHEDULE_OFF,
    CONFIG_BACKUP_SCHEDULES,
    DEFAULT_CONFIG_BACKUP_SCHEDULE,
    DEFAULT_CONFIG_BACKUP_TIME,
    DEFAULT_CONFIG_DRIFT_CHECK,
    OPTION_CONFIG_BACKUP_SCHEDULE,
    OPTION_CONFIG_BACKUP_TIME,
    OPTION_CONFIG_DRIFT_CHECK,
)
from custom_components.openwrt_router.core_models import OPTION_CONFIG_BACKUP_ENABLED

ROOT = Path(__file__).resolve().parent.parent / "custom_components" / "openwrt_router"
NEW_KEYS = (
    OPTION_CONFIG_BACKUP_SCHEDULE,
    OPTION_CONFIG_BACKUP_TIME,
    OPTION_CONFIG_DRIFT_CHECK,
)


async def _form(options: dict, *, offered: bool) -> dict:
    flow = cf.OpenWrtOptionsFlow()
    flow.hass = MagicMock()
    entry = MagicMock()
    entry.options = options
    with (
        patch.object(
            cf.OpenWrtOptionsFlow, "config_entry", new_callable=PropertyMock
        ) as mock_entry,
        patch.object(cf, "_offer_config_backup_option", return_value=offered),
    ):
        mock_entry.return_value = entry
        return await flow.async_step_init(user_input=None)


def _defaults(result: dict) -> dict:
    out = {}
    for key in flat_schema(result["data_schema"]):
        default = key.default
        out[str(key)] = default() if callable(default) else default
    return out


async def test_fields_shown_with_the_backup_option():
    result = await _form({}, offered=True)
    keys = {str(k) for k in flat_schema(result["data_schema"])}
    assert {OPTION_CONFIG_BACKUP_ENABLED, *NEW_KEYS} <= keys
    defaults = _defaults(result)
    assert defaults[OPTION_CONFIG_BACKUP_SCHEDULE] == DEFAULT_CONFIG_BACKUP_SCHEDULE
    assert (
        defaults[OPTION_CONFIG_BACKUP_TIME] == DEFAULT_CONFIG_BACKUP_TIME == "03:30:00"
    )
    assert defaults[OPTION_CONFIG_DRIFT_CHECK] is DEFAULT_CONFIG_DRIFT_CHECK is True
    assert DEFAULT_CONFIG_BACKUP_SCHEDULE == "daily"
    assert set(CONFIG_BACKUP_SCHEDULES) == {"daily", "off"}


async def test_fields_hidden_without_the_backup_option():
    result = await _form({}, offered=False)
    keys = {str(k) for k in flat_schema(result["data_schema"])}
    assert not keys & {OPTION_CONFIG_BACKUP_ENABLED, *NEW_KEYS}


async def test_stored_values_are_the_defaults_and_odd_values_fall_back():
    stored = {
        OPTION_CONFIG_BACKUP_ENABLED: True,
        OPTION_CONFIG_BACKUP_SCHEDULE: "off",
        OPTION_CONFIG_BACKUP_TIME: "22:15:00",
        OPTION_CONFIG_DRIFT_CHECK: False,
    }
    defaults = _defaults(await _form(stored, offered=True))
    assert defaults[OPTION_CONFIG_BACKUP_SCHEDULE] == "off"
    assert defaults[OPTION_CONFIG_BACKUP_TIME] == "22:15:00"
    assert defaults[OPTION_CONFIG_DRIFT_CHECK] is False
    odd = {OPTION_CONFIG_BACKUP_SCHEDULE: "hourly", OPTION_CONFIG_BACKUP_TIME: 5}
    defaults = _defaults(await _form(odd, offered=True))
    assert defaults[OPTION_CONFIG_BACKUP_SCHEDULE] == "daily"
    assert defaults[OPTION_CONFIG_BACKUP_TIME] == "03:30:00"


async def test_schedule_selector_uses_its_translation_key():
    result = await _form({}, offered=True)
    for key, value in flat_schema(result["data_schema"]).items():
        if str(key) == OPTION_CONFIG_BACKUP_SCHEDULE:
            config = value.config
            assert config["translation_key"] == OPTION_CONFIG_BACKUP_SCHEDULE
            assert list(config["options"]) == ["daily", "off"]
            break
    else:  # pragma: no cover - the field must exist
        pytest.fail("schedule field missing")


async def test_submitted_values_are_saved_without_a_reload():
    flow = cf.OpenWrtOptionsFlow()
    flow.hass = MagicMock()
    flow.context = {}
    entry = MagicMock()
    entry.options = {"keep_me": 1}
    user_input = {
        OPTION_CONFIG_BACKUP_ENABLED: True,
        OPTION_CONFIG_BACKUP_SCHEDULE: "off",
        OPTION_CONFIG_BACKUP_TIME: "01:00:00",
        OPTION_CONFIG_DRIFT_CHECK: False,
    }
    with (
        patch.object(
            cf.OpenWrtOptionsFlow, "config_entry", new_callable=PropertyMock
        ) as mock_entry,
        patch.object(cf, "async_update_topology_panel_access"),
        patch.object(cf, "_apply_config_backup_option") as apply,
    ):
        mock_entry.return_value = entry
        result = await flow.async_step_init(user_input=user_input)
    assert result["type"] == "create_entry"
    assert result["data"]["keep_me"] == 1
    for key, value in user_input.items():
        assert result["data"][key] == value
    apply.assert_called_once()
    flow.hass.config_entries.async_reload.assert_not_called()
    flow.hass.config_entries.async_schedule_reload.assert_not_called()


@pytest.mark.parametrize(
    "name", ["strings.json", "translations/en.json", "translations/de.json"]
)
def test_option_translations_exist(name):
    data = json.loads((ROOT / name).read_text(encoding="utf-8"))
    init = flat_texts(data["options"]["step"]["init"])
    for key in NEW_KEYS:
        assert init["data"][key], (name, key)
        assert init["data_description"][key], (name, key)
    options = data["selector"][OPTION_CONFIG_BACKUP_SCHEDULE]["options"]
    assert set(options) == set(CONFIG_BACKUP_SCHEDULES)


def test_hooks_sit_where_the_plan_puts_them():
    setup = inspect.getsource(integration.async_setup_entry)
    core_hook = setup.index("async_setup_entry_core(hass, entry, coordinator)")
    ours = setup.index("async_setup_config_manager(hass, entry, coordinator)")
    forward = setup.index("async_forward_entry_setups")
    assert core_hook < ours < forward
    unload = inspect.getsource(integration.async_unload_entry)
    release = unload.index("async_release_config_manager(hass, entry.entry_id)")
    assert release < unload.index("async_unload_entry_core(hass, entry)")
    assert unload.index("if unload_ok:") < release


@pytest.fixture
def disks():
    with FakeDisks().patch() as fake:
        yield fake


async def test_schedule_reads_new_options_at_next_tick(disks, tmp_path):
    """Saved without a reload: the next tick uses the new values (12:00 now)."""
    env = await cm_env(
        disks,
        tmp_path,
        options={**ON, OPTION_CONFIG_BACKUP_SCHEDULE: CONFIG_BACKUP_SCHEDULE_OFF},
    )
    entry = env.entries[0]

    def collects() -> int:
        return len(env.provider.ops("collect"))

    await env.tick()
    assert collects() == 0  # schedule off
    entry.options = {
        **ON,
        OPTION_CONFIG_BACKUP_SCHEDULE: CONFIG_BACKUP_SCHEDULE_DAILY,
        OPTION_CONFIG_BACKUP_TIME: "13:30:00",
    }
    await env.tick()
    assert collects() == 0  # daily, but 13:30 + offset is still ahead
    entry.options = {**entry.options, OPTION_CONFIG_BACKUP_TIME: "06:00:00"}
    await env.tick()
    assert collects() == 1
    entry.options = {**entry.options, OPTION_CONFIG_BACKUP_TIME: "garbage"}
    assert env.runtime.next_run_at(env.rid) is not None  # falls back to 03:30
    await stop(env)


async def test_sections_only_group_the_form_and_options_stay_flat() -> None:
    from homeassistant.data_entry_flow import section

    form = cf._options_in_sections(
        vol.Schema(
            {
                vol.Optional("release_check_enabled", default=True): bool,
                vol.Optional("traffic_enabled", default=False): bool,
                vol.Optional("wifi_rf_every_n_polls", default=5): vol.Range(1, 60),
            }
        )
    )
    keys = {str(k): v for k, v in form.schema.items()}
    assert list(keys) == ["router", "wifi", "traffic"]
    assert all(isinstance(v, section) for v in keys.values())
    assert [v.options["collapsed"] for v in keys.values()] == [False, True, True]
    sent = form({"router": {}, "traffic": {"traffic_enabled": True}, "wifi": {}})
    assert cf._options_flat(sent) == {
        "release_check_enabled": True,
        "traffic_enabled": True,
        "wifi_rf_every_n_polls": 5,
    }


def test_every_section_has_a_name_in_every_language() -> None:
    for name in ("strings.json", "translations/en.json", "translations/de.json"):
        data = json.loads((ROOT / name).read_text(encoding="utf-8"))
        sections = data["options"]["step"]["init"]["sections"]
        assert set(sections) == set(cf._OPTION_SECTIONS), name
        assert all(s["name"] and s["data"] for s in sections.values()), name


def test_every_option_text_is_short_and_recommends() -> None:
    """Plain texts: no internal names, a recommendation, details on the page."""
    page = (ROOT.parent.parent / "docs/router-options.md").read_text(encoding="utf-8")
    for name, word in (
        ("translations/en.json", "Recommendation:"),
        ("translations/de.json", "Empfehlung:"),
    ):
        data = json.loads((ROOT / name).read_text(encoding="utf-8"))
        texts = flat_texts(data["options"]["step"]["init"])
        assert set(texts["data"]) == set(texts["data_description"])
        for key, text in texts["data_description"].items():
            assert word in text, (name, key)
            assert len(text) <= 260, (name, key, len(text))
            assert "_" not in texts["data"][key] + text, (name, key)
            assert f"(`{key}`)" in page, key


def test_fleet_options_are_only_in_the_last_section() -> None:
    data = json.loads((ROOT / "translations/de.json").read_text(encoding="utf-8"))
    sections = data["options"]["step"]["init"]["sections"]
    *own, fleet = sections.values()
    assert fleet["name"].startswith("Für alle Router")
    assert all(s["name"].startswith("Nur dieser Router") for s in own)
    assert set(fleet["data"]) == {
        "discovery_auto",
        "topology_panel_all_users",
        "time_machine_enabled",
        "time_machine_clients",
        "self_healing_enabled",
        "llm_connector_enabled",
        "export_second_admin",
        "llm_actions_enabled",
    }
