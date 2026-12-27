"""Master router (P3): the options dialog, its texts and "align once now".

Plan docs/plans/2026-12-01-master-router.md, test 3. The router options
flow gets one box in ``init`` (off by default). On, a second step
``follow_master`` asks for the followers (only routers that may follow,
AK1), the networks (guest preselected, uplinks refused, AK6), catch-up and
"align the followers once now" (F6, never stored). Saving merges into the
stored options like every other option; leaving the second step unfinished
saves and applies nothing. Mocks only.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

from options_kit import flat_schema, flat_texts
import pytest
from core_testkit import FakeEntry, MemoryStore, make_hass
from homeassistant.config_entries import ConfigEntryState

from custom_components.openwrt_router import config_flow
from custom_components.openwrt_router import follow_engine as fe
from custom_components.openwrt_router import follow_model as fm
from custom_components.openwrt_router.config_flow import OpenWrtOptionsFlow
from custom_components.openwrt_router.const import (
    CONF_DEVICE_KIND,
    CONF_TOPOLOGY_PORT_DEBUG,
    DEVICE_KIND_SNMP_SWITCH,
    ISSUE_FOLLOW_OUT_OF_SYNC,
    OPTION_FOLLOW_ALIGN_NOW,
    OPTION_FOLLOW_CATCH_UP,
    OPTION_FOLLOW_FOLLOWERS,
    OPTION_FOLLOW_MASTER_ENABLED,
    OPTION_FOLLOW_NETWORKS,
)
from custom_components.openwrt_router.follow_engine import FollowController

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "openwrt_router"
FILES = ("strings.json", "translations/en.json", "translations/de.json")


def radio(section: str, ssid: str, band: str, guest: bool = False) -> dict:
    return {
        "uci_section": section,
        "ifname": f"wlan-{section}",
        "ssid": ssid,
        "band": band,
        "enabled": True,
        "is_guest": guest,
        "mode": "ap",
    }


GW_RADIOS = (
    radio("guest_2g", "Gast", "2.4g", guest=True),
    radio("lan_2g", "Home", "2.4g"),
    radio("lan_5g", "Home", "5g"),
    radio("iot_5g", "IoT", "5g"),
)


def router(
    entry_id: str,
    *,
    options: dict[str, Any] | None = None,
    radios: tuple[dict, ...] = (),
    sta: tuple[dict, ...] = (),
    loaded: bool = True,
    title: str | None = None,
) -> FakeEntry:
    entry = FakeEntry(entry_id, title=title or entry_id.upper(), options=options)
    entry.state = ConfigEntryState.LOADED if loaded else ConfigEntryState.NOT_LOADED
    data = SimpleNamespace(
        wifi_radios=[dict(r) for r in radios],
        ap_interfaces=[],
        sta_interfaces=list(sta),
        clients=[],
    )
    entry.runtime_data = SimpleNamespace(coordinator=SimpleNamespace(data=data))
    return entry


def switch_entry(entry_id: str) -> FakeEntry:
    entry = FakeEntry(entry_id, title="Switch")
    entry.data = {**entry.data, CONF_DEVICE_KIND: DEVICE_KIND_SNMP_SWITCH}
    entry.state = ConfigEntryState.LOADED
    return entry


def fleet(*entries: FakeEntry) -> Any:
    hass = make_hass(list(entries))
    hass.data[fe.DATA_FOLLOW_STORE] = fe._UplinkMemory(MemoryStore())

    def update(entry: Any, *, options: dict[str, Any]) -> bool:
        entry.options = options
        return True

    hass.config_entries.async_update_entry = MagicMock(side_effect=update)
    return hass


def master_options(**extra: Any) -> dict[str, Any]:
    return {
        OPTION_FOLLOW_MASTER_ENABLED: True,
        OPTION_FOLLOW_FOLLOWERS: ["ap1"],
        OPTION_FOLLOW_NETWORKS: ["Gast"],
        OPTION_FOLLOW_CATCH_UP: True,
        **extra,
    }


class Flow:
    """One options flow of ``entry``; every call runs with the entry patched."""

    def __init__(self, hass: Any, entry: Any) -> None:
        self.flow = OpenWrtOptionsFlow()
        self.flow.hass = hass
        self.flow.context = {"user_id": "admin-1"}
        self.entry = entry
        self.panel = AsyncMock()

    async def step(self, name: str, user_input: dict[str, Any] | None) -> Any:
        with (
            patch.object(
                OpenWrtOptionsFlow, "config_entry", new_callable=PropertyMock
            ) as mock_entry,
            patch.object(config_flow, "async_update_topology_panel_access", self.panel),
        ):
            mock_entry.return_value = self.entry
            return await getattr(self.flow, f"async_step_{name}")(user_input)


def keys(result: Any) -> dict[str, Any]:
    return {str(k): k for k in flat_schema(result["data_schema"])}


def default(result: Any, key: str) -> Any:
    marker = keys(result)[key]
    return marker.default() if callable(marker.default) else marker.default


def choices(result: Any, key: str) -> list[dict[str, str]]:
    return list(flat_schema(result["data_schema"])[keys(result)[key]].config["options"])


def std_fleet(**gw_options: Any) -> tuple[Any, FakeEntry]:
    gw = router("gw", options=gw_options or None, radios=GW_RADIOS)
    hass = fleet(
        gw,
        router("ap1", radios=GW_RADIOS[:2]),
        router("ap2", radios=GW_RADIOS[:1]),
        router("other", options=master_options(**{OPTION_FOLLOW_FOLLOWERS: ["ap3"]})),
        router("ap3"),
        router("off", loaded=False),
        switch_entry("sw"),
    )
    return hass, gw


# --- the box in init ------------------------------------------------------------


async def test_the_box_is_offered_and_off_by_default() -> None:
    hass, gw = std_fleet()
    form = await Flow(hass, gw).step("init", None)
    assert default(form, OPTION_FOLLOW_MASTER_ENABLED) is False
    hass, gw = std_fleet(**master_options())
    form = await Flow(hass, gw).step("init", None)
    assert default(form, OPTION_FOLLOW_MASTER_ENABLED) is True


async def test_box_off_saves_at_once_and_keeps_every_option() -> None:
    hass, gw = std_fleet(**master_options(), **{CONF_TOPOLOGY_PORT_DEBUG: True})
    flow = Flow(hass, gw)
    result = await flow.step("init", {OPTION_FOLLOW_MASTER_ENABLED: False})
    assert result["type"] == "create_entry"
    # off: nothing follows; followers and networks stay for switching back on
    assert result["data"] == {
        **master_options(),
        CONF_TOPOLOGY_PORT_DEBUG: True,
        OPTION_FOLLOW_MASTER_ENABLED: False,
    }
    flow.panel.assert_awaited_once()


async def test_box_on_opens_the_second_step_and_saves_nothing_yet() -> None:
    hass, gw = std_fleet()
    flow = Flow(hass, gw)
    result = await flow.step(
        "init", {OPTION_FOLLOW_MASTER_ENABLED: True, CONF_TOPOLOGY_PORT_DEBUG: True}
    )
    assert result["type"] == "form"
    assert result["step_id"] == "follow_master"
    flow.panel.assert_not_awaited()  # no option applied before the end
    assert gw.options == {}


# --- the step follow_master -----------------------------------------------------


async def test_only_routers_that_may_follow_are_offered() -> None:
    hass, gw = std_fleet()
    form = await Flow(hass, gw).step("follow_master", None)
    # not: itself, another master, its follower, a not loaded router, a switch
    assert choices(form, OPTION_FOLLOW_FOLLOWERS) == [
        {"value": "ap1", "label": "AP1"},
        {"value": "ap2", "label": "AP2"},
    ]
    assert form["description_placeholders"] == {
        "master": "GW",
        "not_offered": "OTHER, AP3, OFF",
    }
    assert set(keys(form)) == {
        OPTION_FOLLOW_FOLLOWERS,
        OPTION_FOLLOW_NETWORKS,
        OPTION_FOLLOW_CATCH_UP,
        OPTION_FOLLOW_ALIGN_NOW,
    }


async def test_networks_are_the_masters_with_bands_and_guest_preselected() -> None:
    hass, gw = std_fleet()
    form = await Flow(hass, gw).step("follow_master", None)
    assert choices(form, OPTION_FOLLOW_NETWORKS) == [
        {"value": "Gast", "label": "Gast (2.4 GHz)"},
        {"value": "Home", "label": "Home (2.4 GHz, 5 GHz)"},
        {"value": "IoT", "label": "IoT (5 GHz)"},
    ]
    assert default(form, OPTION_FOLLOW_NETWORKS) == ["Gast"]
    assert default(form, OPTION_FOLLOW_FOLLOWERS) == []
    assert default(form, OPTION_FOLLOW_CATCH_UP) is True
    assert default(form, OPTION_FOLLOW_ALIGN_NOW) is False  # F6: off by default


async def test_the_stored_setup_is_shown_and_gone_followers_drop_out() -> None:
    stored = master_options(
        **{
            OPTION_FOLLOW_FOLLOWERS: ["ap2", "deleted", "ap3"],
            OPTION_FOLLOW_NETWORKS: ["Home", "Old"],
            OPTION_FOLLOW_CATCH_UP: False,
        }
    )
    hass, gw = std_fleet(**stored)
    form = await Flow(hass, gw).step("follow_master", None)
    assert default(form, OPTION_FOLLOW_FOLLOWERS) == ["ap2"]
    assert default(form, OPTION_FOLLOW_NETWORKS) == ["Home", "Old"]
    # a stored network the master no longer has stays visible (to untick)
    assert choices(form, OPTION_FOLLOW_NETWORKS)[-1] == {
        "value": "Old",
        "label": "Old",
    }
    assert default(form, OPTION_FOLLOW_CATCH_UP) is False


async def test_a_stored_follower_not_loaded_stays_chosen() -> None:
    # review finding 7: "off" is in setup retry; it stays chosen and offered
    stored = master_options(**{OPTION_FOLLOW_FOLLOWERS: ["ap1", "off"]})
    hass, gw = std_fleet(**stored)
    flow = Flow(hass, gw)
    form = await flow.step("follow_master", None)
    assert default(form, OPTION_FOLLOW_FOLLOWERS) == ["ap1", "off"]
    assert {"value": "off", "label": "OFF"} in choices(form, OPTION_FOLLOW_FOLLOWERS)
    assert "OFF" not in form["description_placeholders"]["not_offered"]
    # saving unchanged keeps it
    await flow.step("init", {OPTION_FOLLOW_MASTER_ENABLED: True})
    result = await flow.step(
        "follow_master",
        {OPTION_FOLLOW_FOLLOWERS: ["ap1", "off"], OPTION_FOLLOW_NETWORKS: ["Gast"]},
    )
    assert result["type"] == "create_entry"
    assert gw.options[OPTION_FOLLOW_FOLLOWERS] == ["ap1", "off"]


async def test_a_router_not_loaded_and_not_stored_is_still_not_offered() -> None:
    hass, gw = std_fleet(**master_options())
    flow = Flow(hass, gw)
    await flow.step("init", {OPTION_FOLLOW_MASTER_ENABLED: True})
    result = await flow.step(
        "follow_master",
        {OPTION_FOLLOW_FOLLOWERS: ["ap1", "off"], OPTION_FOLLOW_NETWORKS: ["Gast"]},
    )
    assert result["errors"] == {
        OPTION_FOLLOW_FOLLOWERS: fm.ERROR_FOLLOWER_NOT_SELECTABLE
    }


async def test_saving_merges_both_steps_into_the_options() -> None:
    hass, gw = std_fleet(**{CONF_TOPOLOGY_PORT_DEBUG: True, "kept": 1})
    flow = Flow(hass, gw)
    await flow.step("init", {OPTION_FOLLOW_MASTER_ENABLED: True})
    result = await flow.step(
        "follow_master",
        {
            OPTION_FOLLOW_FOLLOWERS: ["ap1", "ap2"],
            OPTION_FOLLOW_NETWORKS: ["Gast", "Home"],
            OPTION_FOLLOW_CATCH_UP: False,
            OPTION_FOLLOW_ALIGN_NOW: False,
        },
    )
    assert result["type"] == "create_entry"
    assert result["data"] == {
        CONF_TOPOLOGY_PORT_DEBUG: True,
        "kept": 1,
        OPTION_FOLLOW_MASTER_ENABLED: True,
        OPTION_FOLLOW_FOLLOWERS: ["ap1", "ap2"],
        OPTION_FOLLOW_NETWORKS: ["Gast", "Home"],
        OPTION_FOLLOW_CATCH_UP: False,
    }
    assert OPTION_FOLLOW_ALIGN_NOW not in result["data"]  # never stored
    flow.panel.assert_awaited_once()  # the init options applied once, at the end
    hass.config_entries.async_update_entry.assert_not_called()


@pytest.mark.parametrize(
    ("followers", "networks", "errors"),
    [
        ([], ["Gast"], {OPTION_FOLLOW_FOLLOWERS: fm.ERROR_NO_FOLLOWERS}),
        (["ap1"], [], {OPTION_FOLLOW_NETWORKS: fm.ERROR_NO_NETWORKS}),
        (["ap1"], ["Uplink"], {OPTION_FOLLOW_NETWORKS: fm.ERROR_UPLINK_NETWORK}),
        (
            ["ap3"],
            ["Gast"],
            {OPTION_FOLLOW_FOLLOWERS: fm.ERROR_FOLLOWER_NOT_SELECTABLE},
        ),
        (
            ["off"],
            ["Gast"],
            {OPTION_FOLLOW_FOLLOWERS: fm.ERROR_FOLLOWER_NOT_SELECTABLE},
        ),
        (["sw"], ["Gast"], {OPTION_FOLLOW_FOLLOWERS: fm.ERROR_FOLLOWER_NOT_SELECTABLE}),
    ],
)
async def test_wrong_choices_show_the_form_again(
    followers: list[str], networks: list[str], errors: dict[str, str]
) -> None:
    hass, gw = std_fleet()
    # ap2 hangs on "Uplink" as a client: that network may never follow (AK6)
    hass.entries[2] = router(
        "ap2", radios=GW_RADIOS[:1], sta=({"ssid": "Uplink", "mode": "sta"},)
    )
    flow = Flow(hass, gw)
    await flow.step("init", {OPTION_FOLLOW_MASTER_ENABLED: True})
    result = await flow.step(
        "follow_master",
        {OPTION_FOLLOW_FOLLOWERS: followers, OPTION_FOLLOW_NETWORKS: networks},
    )
    assert result["type"] == "form"
    assert result["step_id"] == "follow_master"
    assert result["errors"] == errors
    # the choices made are shown again
    assert default(result, OPTION_FOLLOW_FOLLOWERS) == followers
    assert default(result, OPTION_FOLLOW_NETWORKS) == networks
    assert gw.options == {}
    flow.panel.assert_not_awaited()


async def test_a_follower_of_another_master_cannot_become_a_master() -> None:
    hass, _ = std_fleet()
    ap3 = hass.entries[4]
    flow = Flow(hass, ap3)
    await flow.step("init", {OPTION_FOLLOW_MASTER_ENABLED: True})
    result = await flow.step(
        "follow_master",
        {OPTION_FOLLOW_FOLLOWERS: ["ap1"], OPTION_FOLLOW_NETWORKS: ["Gast"]},
    )
    assert result["errors"] == {"base": fm.ERROR_MASTER_IS_FOLLOWER}


async def test_align_now_stores_first_then_aligns_once() -> None:
    hass, gw = std_fleet()
    controller = MagicMock(spec=FollowController)
    seen: list[Any] = []
    controller.align_now = MagicMock(
        side_effect=lambda eid, ctx: seen.append((dict(gw.options), ctx)) or 2
    )
    with patch(
        "custom_components.openwrt_router.follow_engine.async_get_follow_controller",
        return_value=controller,
    ):
        flow = Flow(hass, gw)
        await flow.step("init", {OPTION_FOLLOW_MASTER_ENABLED: True})
        result = await flow.step(
            "follow_master",
            {
                OPTION_FOLLOW_FOLLOWERS: ["ap1"],
                OPTION_FOLLOW_NETWORKS: ["Gast"],
                OPTION_FOLLOW_ALIGN_NOW: True,
            },
        )
    assert result["type"] == "create_entry"
    controller.align_now.assert_called_once()
    assert controller.align_now.call_args.args[0] == "gw"
    options_then, context = seen[0]
    # the controller reads the options live: they were stored before
    assert options_then == result["data"]
    assert OPTION_FOLLOW_ALIGN_NOW not in options_then
    assert context.user_id == "admin-1"


async def test_align_now_without_a_controller_or_failing_still_saves() -> None:
    hass, gw = std_fleet()
    flow = Flow(hass, gw)
    await flow.step("init", {OPTION_FOLLOW_MASTER_ENABLED: True})
    answer = {
        OPTION_FOLLOW_FOLLOWERS: ["ap1"],
        OPTION_FOLLOW_NETWORKS: ["Gast"],
        OPTION_FOLLOW_ALIGN_NOW: True,
    }
    result = await flow.step("follow_master", answer)  # no controller: no-op
    assert result["type"] == "create_entry"
    controller = MagicMock(spec=FollowController)
    controller.align_now = MagicMock(side_effect=RuntimeError("boom"))
    with patch(
        "custom_components.openwrt_router.follow_engine.async_get_follow_controller",
        return_value=controller,
    ):
        flow = Flow(hass, gw)
        await flow.step("init", {OPTION_FOLLOW_MASTER_ENABLED: True})
        result = await flow.step("follow_master", answer)
    assert result["type"] == "create_entry"


async def test_the_form_survives_odd_router_data() -> None:
    hass, gw = std_fleet()
    hass.entries[1].runtime_data = MagicMock()  # anything at all
    hass.entries[2].runtime_data = None
    form = await Flow(hass, gw).step("follow_master", None)
    assert form["type"] == "form"


# --- texts ------------------------------------------------------------------------


def _load(name: str) -> dict[str, Any]:
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", FILES)
def test_every_field_error_and_the_issue_have_a_text(name: str) -> None:
    data = _load(name)
    init = flat_texts(data["options"]["step"]["init"])
    assert init["data"][OPTION_FOLLOW_MASTER_ENABLED]
    assert init["data_description"][OPTION_FOLLOW_MASTER_ENABLED]
    step = data["options"]["step"]["follow_master"]
    fields = {
        OPTION_FOLLOW_FOLLOWERS,
        OPTION_FOLLOW_NETWORKS,
        OPTION_FOLLOW_CATCH_UP,
        OPTION_FOLLOW_ALIGN_NOW,
    }
    assert set(step["data"]) == fields
    assert set(step["data_description"]) == fields
    for placeholder in ("{master}", "{not_offered}"):
        assert placeholder in step["description"]
    for key in (
        fm.ERROR_NO_FOLLOWERS,
        fm.ERROR_NO_NETWORKS,
        fm.ERROR_UPLINK_NETWORK,
        fm.ERROR_MASTER_IS_FOLLOWER,
        fm.ERROR_FOLLOWER_NOT_SELECTABLE,
    ):
        assert data["options"]["error"][key], (name, key)
    issue = data["issues"][ISSUE_FOLLOW_OUT_OF_SYNC]
    assert "{master}" in issue["title"]
    for placeholder in ("{master}", "{followers}", "{count}"):
        assert placeholder in issue["description"]


def test_strings_and_the_english_translation_agree() -> None:
    strings, en = _load("strings.json"), _load("translations/en.json")
    assert (
        strings["options"]["step"]["follow_master"]
        == en["options"]["step"]["follow_master"]
    )
    assert (
        strings["issues"][ISSUE_FOLLOW_OUT_OF_SYNC]
        == (en["issues"][ISSUE_FOLLOW_OUT_OF_SYNC])
    )
    for part in ("data", "data_description"):
        assert (
            flat_texts(strings["options"]["step"]["init"])[part][OPTION_FOLLOW_MASTER_ENABLED]
            == flat_texts(en["options"]["step"]["init"])[part][OPTION_FOLLOW_MASTER_ENABLED]
        )
