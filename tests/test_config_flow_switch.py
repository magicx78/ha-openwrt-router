"""Config flow and options flow of the managed SNMP switch (package 3).

The device is the simulated switch of ``tests/snmp_switch_kit.py`` on
127.0.0.1 (the UDP guard in ``conftest.py`` allows loopback only). The
flow's host check rejects loopback on purpose (SSRF), so the tests let
exactly the kit's address through; ``test_loopback_still_refused`` keeps
the real check honest. Home Assistant is a ``MagicMock`` like in
``tests/test_config_flow.py`` (which must pass unchanged).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

import pytest
import voluptuous as vol
from homeassistant.config_entries import OptionsFlowWithReload
from homeassistant.data_entry_flow import AbortFlow
from pysnmp.proto.api import v2c

from custom_components.openwrt_router import config_flow as cf
from custom_components.openwrt_router.api import OpenWrtAuthError
from custom_components.openwrt_router.config_flow import (
    OpenWrtConfigFlow,
    OpenWrtOptionsFlow,
    SwitchOptionsFlow,
    _plain,
    _write_self_healing_through,
    _write_time_machine_through,
)
from custom_components.openwrt_router.const import (
    DOMAIN,
    ERROR_INVALID_AUTH,
    ERROR_INVALID_HOST,
    OPTION_SELF_HEALING_ENABLED,
    OPTION_TIME_MACHINE_ENABLED,
    PROTOCOL_HTTPS_INSECURE,
    is_switch_entry,
)
from tests.snmp_switch_kit import KIT_COMMUNITY, running_switch

COMPONENT = Path(__file__).parent.parent / "custom_components" / "openwrt_router"
WRONG = "wrong-Comm-xyz"
ROUTER_INPUT = {
    "host": "192.168.1.1",
    "port": 443,
    "protocol": PROTOCOL_HTTPS_INSECURE,
    "username": "root",
    "password": "test",
}


@pytest.fixture(autouse=True)
def kit_host_allowed(monkeypatch):
    """Let the kit's loopback address through the host check; fast SNMP test."""
    real = cf._validate_host
    monkeypatch.setattr(
        cf, "_validate_host", lambda h: None if h.strip() == "127.0.0.1" else real(h)
    )
    monkeypatch.setattr(cf, "_SNMP_TEST_TIMEOUT_S", 0.3)
    monkeypatch.setattr(cf, "_SNMP_TEST_RETRIES", 0)


def _flow(entries: list[Any] | None = None, **context: Any) -> OpenWrtConfigFlow:
    entries = entries or []
    flow = OpenWrtConfigFlow()
    flow.hass = MagicMock()
    flow.handler = DOMAIN
    flow.context = {"source": "user", **context}
    flow.hass.config_entries.async_entries = MagicMock(return_value=entries)
    flow.hass.config_entries.async_entry_for_domain_unique_id = MagicMock(
        side_effect=lambda _d, uid: next(
            (e for e in entries if e.unique_id == uid), None
        )
    )
    flow.hass.config_entries.flow.async_progress_by_handler = MagicMock(return_value=[])
    return flow


def _switch_input(kit: Any, community: str = KIT_COMMUNITY) -> dict[str, Any]:
    return {"host": kit.host, "port": kit.port, "community": community}


def _switch_entry(
    kit: Any | None = None, *, community: str = KIT_COMMUNITY, **extra: Any
) -> MagicMock:
    entry = MagicMock()
    entry.entry_id = "switch_entry"
    entry.domain = DOMAIN
    entry.update_listeners = []
    host = kit.host if kit else "192.0.2.50"
    port = kit.port if kit else 161
    entry.unique_id = f"snmp_{host}_{port}"
    entry.data = {
        "device_kind": "snmp_switch",
        "host": host,
        "port": port,
        "community": community,
        "snmp_version": "2c",
        **extra,
    }
    entry.options = {}
    return entry


def _reconfigure_flow(entry: Any) -> OpenWrtConfigFlow:
    flow = _flow([entry], source="reconfigure", entry_id=entry.entry_id)
    flow.hass.config_entries.async_get_known_entry = MagicMock(return_value=entry)
    flow.hass.config_entries.async_get_entry = MagicMock(return_value=entry)
    return flow


def _schema_keys(result: dict[str, Any]) -> dict[str, Any]:
    return {str(k): k for k in result["data_schema"].schema}


# --- user step: choice, compatibility ------------------------------------------------


async def test_menu_offers_router_and_switch() -> None:
    flow = _flow()
    result = await flow.async_step_user()
    assert result["type"] == "form"
    assert result["step_id"] == "user"
    keys = _schema_keys(result)
    assert list(keys) == ["device_kind"]
    selector = result["data_schema"].schema[keys["device_kind"]]
    assert selector.config["options"] == ["router", "snmp_switch"]
    assert keys["device_kind"].default() == "router"

    switch = await _flow().async_step_user({"device_kind": "snmp_switch"})
    assert (switch["type"], switch["step_id"]) == ("form", "snmp_switch")
    assert set(_schema_keys(switch)) == {"host", "port", "community"}
    router = await _flow().async_step_user({"device_kind": "router"})
    assert (router["type"], router["step_id"]) == ("form", "router")
    assert set(_schema_keys(router)) == {
        "host",
        "port",
        "protocol",
        "username",
        "password",
    }


async def test_user_with_input_still_router() -> None:
    """Router fields posted to the user step still set up a router."""
    flow = _flow()
    with (
        patch.object(flow, "_validate_input", return_value={"hostname": "GW"}),
        patch.object(flow, "async_set_unique_id", new_callable=AsyncMock),
        patch.object(flow, "_abort_if_unique_id_configured"),
        patch.object(
            flow,
            "async_step_checklist",
            return_value={"type": "form", "step_id": "checklist"},
        ),
    ):
        result = await flow.async_step_user(dict(ROUTER_INPUT))
    assert result["step_id"] == "checklist"
    assert flow._user_data["host"] == "192.168.1.1"
    assert "device_kind" not in flow._user_data

    # an error is shown on the router step (the frontend posts there next)
    flow = _flow()
    with patch.object(flow, "_validate_input", side_effect=OpenWrtAuthError("x")):
        result = await flow.async_step_user(dict(ROUTER_INPUT))
    assert result["step_id"] == "router"
    assert result["errors"]["base"] == ERROR_INVALID_AUTH

    # through Home Assistant's own schema check of the user form, too
    shown = await _flow().async_step_user()
    checked = shown["data_schema"](dict(ROUTER_INPUT))
    assert checked["device_kind"] == "router"
    assert checked["host"] == "192.168.1.1"


async def test_loopback_still_refused(monkeypatch) -> None:
    monkeypatch.undo()
    result = await _flow().async_step_snmp_switch(
        {"host": "127.0.0.1", "port": 161, "community": "x"}
    )
    assert result["errors"] == {"host": ERROR_INVALID_HOST}


# --- switch step -------------------------------------------------------------------------


async def test_switch_entry_created() -> None:
    async with running_switch("tl_sg3424") as kit:
        flow = _flow()
        confirm = await flow.async_step_snmp_switch(_switch_input(kit))
        assert (confirm["type"], confirm["step_id"]) == ("form", "snmp_switch_confirm")
        result = await flow.async_step_snmp_switch_confirm({})
    assert result["type"] == "create_entry"
    assert result["title"] == "TL-SG3424"
    assert result["data"] == {
        "device_kind": "snmp_switch",
        "host": "127.0.0.1",
        "port": kit.port,
        "community": KIT_COMMUNITY,
        "snmp_version": "2c",
        "sys_object_id": "1.3.6.1.4.1.11863.1.1.3",
        "bridge_mac": "c0:4a:00:a1:b2:c3",
    }
    assert flow.context["unique_id"] == f"snmp_127.0.0.1_{kit.port}"
    assert is_switch_entry(MagicMock(data=result["data"]))
    # read-only: only GET / GETNEXT / GETBULK reached the switch
    assert set(kit.pdus()) <= {"get", "getnext", "getbulk"}


async def test_switch_title_falls_back_to_host() -> None:
    async with running_switch("tl_sg3424") as kit:
        kit.put("1.3.6.1.2.1.1.5.0", v2c.OctetString(b""))
        flow = _flow()
        await flow.async_step_snmp_switch(_switch_input(kit))
        result = await flow.async_step_snmp_switch_confirm({})
    assert result["title"] == "127.0.0.1"


async def test_switch_no_answer_error() -> None:
    async with running_switch("tl_sg3424") as kit:
        result = await _flow().async_step_snmp_switch(_switch_input(kit, WRONG))
        assert kit.requests  # asked, never answered (wrong community)
    assert (result["type"], result["step_id"]) == ("form", "snmp_switch")
    assert result["errors"] == {"base": "snmp_no_answer"}
    # one text for the three causes SNMP v2c cannot tell apart
    for name, words in (
        (
            "strings.json",
            ("not reachable", "SNMP is switched off", "community is wrong"),
        ),
        ("translations/en.json", ("not reachable", "switched off", "wrong")),
        ("translations/de.json", ("nicht erreichbar", "ausgeschaltet", "falsch")),
    ):
        text = json.loads((COMPONENT / name).read_text("utf-8"))["config"]["error"][
            "snmp_no_answer"
        ]
        for word in words:
            assert word in text, (name, word)


async def test_switch_bad_community_is_a_field_error() -> None:
    result = await _flow().async_step_snmp_switch(
        {"host": "127.0.0.1", "port": 161, "community": "x" * 256}
    )
    assert result["errors"] == {"community": "snmp_bad_community"}


async def test_switch_confirm_shows_what_was_found() -> None:
    async with running_switch("tl_sg3424") as kit:
        flow = _flow()
        result = await flow.async_step_snmp_switch(_switch_input(kit))
    assert result["description_placeholders"] == {
        "host": "127.0.0.1",
        "model": "TL-SG3424",
        "description": "24G Managed Switch",
        "interfaces": "27",
        "counters": "64",
    }
    async with running_switch("no_ifx") as kit:
        result = await _flow().async_step_snmp_switch(_switch_input(kit))
    assert result["description_placeholders"]["counters"] == "32"
    # device texts reach a Markdown description only plain
    assert _plain("[x](javascript:alert(1)) **b**\n") == "xjavascript:alert1 b"
    assert _plain("") == "–"
    assert _plain("a" * 200) == "a" * 64


async def test_duplicate_switch_aborts() -> None:
    async with running_switch("tl_sg3424") as kit:
        existing = _switch_entry(kit)
        flow = _flow([existing])
        with pytest.raises(AbortFlow) as err:
            await flow.async_step_snmp_switch(_switch_input(kit))
        assert err.value.reason == "already_configured"
        assert kit.requests == []  # aborted before any SNMP request


async def test_community_never_in_logs_or_errors(caplog) -> None:
    caplog.set_level(logging.DEBUG)
    shown: list[Any] = []
    async with running_switch("tl_sg3424") as kit:
        for community in (WRONG, KIT_COMMUNITY):
            flow = _flow()
            shown.append(
                await flow.async_step_snmp_switch(_switch_input(kit, community))
            )
        shown.append(await flow.async_step_snmp_switch_confirm({}))
        flow = _flow()
        shown.append(
            await flow.async_step_snmp_switch(
                {"host": kit.host, "port": kit.port, "community": WRONG * 30}
            )
        )
        entry = _switch_entry(kit, community=WRONG)
        shown.append(
            await _reconfigure_flow(entry).async_step_reconfigure(
                {"host": kit.host, "port": kit.port, "community": ""}
            )
        )
    for secret in (WRONG, KIT_COMMUNITY):
        assert secret not in caplog.text
    for result in shown[:1] + shown[3:]:  # forms shown again
        assert result["type"] == "form"
        text = repr({k: v for k, v in result.items() if k != "data_schema"})
        assert WRONG not in text and KIT_COMMUNITY not in text
        community_key = _schema_keys(result)["community"]
        assert community_key.default is vol.UNDEFINED  # never echoed back
    assert shown[0]["errors"] == {"base": "snmp_no_answer"}
    assert shown[3]["errors"] == {"community": "snmp_bad_community"}
    assert shown[4]["errors"] == {"base": "snmp_no_answer"}


# --- reconfigure -------------------------------------------------------------------------


async def test_reconfigure_community() -> None:
    async with running_switch("tl_sg3424") as kit:
        entry = _switch_entry(
            kit,
            community=WRONG,
            sys_object_id="1.3.6.1.4.1.11863.1.1.3",
            bridge_mac="c0:4a:00:a1:b2:c3",
        )
        flow = _reconfigure_flow(entry)
        form = await flow.async_step_reconfigure()
        assert (form["type"], form["step_id"]) == ("form", "reconfigure")
        assert _schema_keys(form)["host"].default() == "127.0.0.1"
        result = await flow.async_step_reconfigure(_switch_input(kit))
    assert result["type"] == "abort"
    assert result["reason"] == "reconfigure_successful"
    update = flow.hass.config_entries.async_update_entry
    update.assert_called_once()
    data = update.call_args.kwargs["data"]
    assert data["community"] == KIT_COMMUNITY
    assert data["device_kind"] == "snmp_switch"
    flow.hass.config_entries.async_schedule_reload.assert_called_once_with(
        "switch_entry"
    )


async def test_reconfigure_empty_community_keeps_the_stored_one() -> None:
    async with running_switch("tl_sg3424") as kit:
        entry = _switch_entry(kit)
        flow = _reconfigure_flow(entry)
        result = await flow.async_step_reconfigure({"host": kit.host, "port": kit.port})
    assert result["reason"] == "reconfigure_successful"
    data = flow.hass.config_entries.async_update_entry.call_args.kwargs["data"]
    assert data["community"] == KIT_COMMUNITY


@pytest.mark.parametrize(
    "stored",
    [
        {"sys_object_id": "1.3.6.1.4.1.9.1.1"},
        {"bridge_mac": "00:11:22:33:44:55"},
        {"sys_object_id": "1.3.6.1.4.1.11863.1.1.3", "bridge_mac": "00:11:22:33:44:55"},
    ],
)
async def test_reconfigure_refuses_other_device(stored: dict[str, str]) -> None:
    async with running_switch("tl_sg3424") as kit:
        entry = _switch_entry(kit, **stored)
        flow = _reconfigure_flow(entry)
        result = await flow.async_step_reconfigure(_switch_input(kit))
    assert (result["type"], result["step_id"]) == ("form", "reconfigure")
    assert result["errors"] == {"base": "snmp_other_device"}
    flow.hass.config_entries.async_update_entry.assert_not_called()


async def test_reconfigure_to_a_taken_address_aborts() -> None:
    async with running_switch("tl_sg3424") as kit:
        entry = _switch_entry()  # 192.0.2.50:161
        other = _switch_entry(kit)
        other.entry_id = "other"
        flow = _reconfigure_flow(entry)
        flow.hass.config_entries.async_entries = MagicMock(return_value=[entry, other])
        flow.hass.config_entries.async_entry_for_domain_unique_id = MagicMock(
            return_value=other
        )
        with pytest.raises(AbortFlow) as err:
            await flow.async_step_reconfigure(_switch_input(kit))
    assert err.value.reason == "already_configured"


async def test_reconfigure_of_a_router_aborts() -> None:
    router = MagicMock()
    router.entry_id = "router"
    router.data = {"host": "192.0.2.1", "port": 80}
    result = await _reconfigure_flow(router).async_step_reconfigure()
    assert result == {
        **result,
        "type": "abort",
        "reason": "reconfigure_router_not_supported",
    }


# --- options -----------------------------------------------------------------------------


async def _options(entry: Any, user_input: dict[str, Any] | None = None) -> Any:
    flow = SwitchOptionsFlow()
    with patch.object(
        SwitchOptionsFlow, "config_entry", new_callable=PropertyMock
    ) as prop:
        prop.return_value = entry
        return await flow.async_step_init(user_input)


async def test_switch_options_interval() -> None:
    switch = _switch_entry()
    router = MagicMock(data={"host": "192.0.2.1", "port": 80})
    assert isinstance(
        OpenWrtConfigFlow.async_get_options_flow(switch), SwitchOptionsFlow
    )
    assert type(OpenWrtConfigFlow.async_get_options_flow(router)) is OpenWrtOptionsFlow
    assert issubclass(SwitchOptionsFlow, OptionsFlowWithReload)

    form = await _options(switch)
    assert (form["type"], form["step_id"]) == ("form", "switch")
    key = _schema_keys(form)["scan_interval"]
    assert key.default() == 30
    schema = form["data_schema"]
    assert schema({"scan_interval": "45"}) == {"scan_interval": 45}
    for bad in (14, 301):
        with pytest.raises(vol.Invalid):
            schema({"scan_interval": bad})

    switch.options = {"scan_interval": 120}
    assert _schema_keys(await _options(switch))["scan_interval"].default() == 120
    switch.options = {"scan_interval": True}  # odd stored value
    assert _schema_keys(await _options(switch))["scan_interval"].default() == 30

    switch.options = {"scan_interval": 120}
    saved = await _options(switch, {"scan_interval": 45})
    assert saved["type"] == "create_entry"
    assert saved["data"] == {"scan_interval": 45}


class _Entries:
    """hass.config_entries with real option updates."""

    def __init__(self, entries: list[Any]) -> None:
        self.entries = entries

    def async_entries(self, _domain: str | None = None) -> list[Any]:
        return self.entries

    def async_update_entry(self, entry: Any, *, options: dict[str, Any]) -> bool:
        changed = dict(entry.options) != options
        entry.options = options
        return changed


async def test_fleet_write_through_keeps_switch_options() -> None:
    router = MagicMock(entry_id="router", options={}, data={"host": "192.0.2.1"})
    switch = _switch_entry()
    switch.options = {"scan_interval": 60}
    hass = MagicMock()
    hass.config_entries = _Entries([router, switch])

    # router -> switch: a write-through keeps the switch's own option
    _write_time_machine_through(hass, router, True)
    _write_self_healing_through(hass, router, False)
    assert switch.options == {
        "scan_interval": 60,
        OPTION_TIME_MACHINE_ENABLED: True,
        OPTION_SELF_HEALING_ENABLED: False,
    }

    # switch -> its options: saving keeps the fleet keys
    saved = await _options(switch, {"scan_interval": 45})
    assert saved["data"] == {
        "scan_interval": 45,
        OPTION_TIME_MACHINE_ENABLED: True,
        OPTION_SELF_HEALING_ENABLED: False,
    }

    # and the fleet readers keep agreeing with the routers
    from custom_components.openwrt_router.heal_engine import self_healing_enabled
    from custom_components.openwrt_router.tm_query import time_machine_enabled

    switch.options = saved["data"]
    router.options = {
        OPTION_TIME_MACHINE_ENABLED: True,
        OPTION_SELF_HEALING_ENABLED: False,
    }
    assert time_machine_enabled(hass) is True
    assert self_healing_enabled(hass) is False
