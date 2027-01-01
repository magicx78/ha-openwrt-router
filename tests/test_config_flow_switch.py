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
from homeassistant.data_entry_flow import AbortFlow, InvalidData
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
    switch_unique_id,
)
from tests import mesh_switch_kit as mesh_kit
from tests.snmp_switch_kit import KIT_COMMUNITY, running_switch

@pytest.fixture(autouse=True)
def _router_has_a_password(monkeypatch):
    """These tests fake the login; the password probe would dial out."""
    from unittest.mock import AsyncMock as _AsyncMock

    from custom_components.openwrt_router import config_flow as _cf

    monkeypatch.setattr(
        _cf.OpenWrtConfigFlow,
        "_async_password_missing",
        _AsyncMock(return_value=False),
    )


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
    entry.unique_id = switch_unique_id(host, port)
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


class _Options(SwitchOptionsFlow):
    """SwitchOptionsFlow with a fixed entry (no flow manager in these tests)."""

    entry: Any = None

    @property
    def config_entry(self) -> Any:  # type: ignore[override]
        return self.entry


def _connection_flow(entry: Any, others: tuple[Any, ...] = ()) -> _Options:
    entries = [entry, *others]
    flow = _Options()
    flow.entry = entry
    flow.hass = MagicMock()
    flow.hass.config_entries.async_entries = MagicMock(return_value=entries)
    flow.hass.config_entries.async_entry_for_domain_unique_id = MagicMock(
        side_effect=lambda _d, uid: next(
            (e for e in entries if e.unique_id == uid), None
        )
    )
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
    assert selector.config["options"] == [
        "router_guided",
        "router",
        "snmp_switch",
    ]
    assert keys["device_kind"].default() == "router_guided"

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
    assert checked["device_kind"] == "router_guided"
    assert checked["host"] == "192.168.1.1"


# What Home Assistant did on main (6c8d292) with these fields posted to the
# user step (there the router form): its flow manager validated them with
# the shown form's schema, then called the step. Recorded with the probe of
# the fix round of PR #96 against an export of main; before the fix all
# three raised KeyError ("Unknown error").
MAIN_BEHAVIOUR: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
    "host_password_only": (
        {"host": "192.0.2.1", "password": "pw"},
        {
            "stored": {
                "host": "192.0.2.1",
                "port": 443,
                "protocol": "https-insecure",
                "username": "root",
            }
        },
    ),
    "port_as_text": (
        {"host": "192.0.2.1", "password": "pw", "port": "443", "protocol": "https"},
        {
            "stored": {
                "host": "192.0.2.1",
                "port": 443,
                "protocol": "https",
                "username": "root",
            }
        },
    ),
    "unknown_protocol": (
        {"host": "192.0.2.1", "password": "pw", "port": "443", "protocol": "bogus"},
        {
            "invalid_data": {
                "protocol": "value must be one of ['http', 'https', 'https-insecure']"
            }
        },
    ),
}


async def _through_flow_manager(flow: OpenWrtConfigFlow, data: dict[str, Any]) -> Any:
    """Show the user form, validate like the flow manager, post the result."""
    shown = await flow.async_step_user()
    return await flow.async_step_user(shown["data_schema"](dict(data)))


@pytest.mark.parametrize("case", sorted(MAIN_BEHAVIOUR))
async def test_router_fields_to_user_step_behave_like_main(case: str) -> None:
    data, expected = MAIN_BEHAVIOUR[case]
    flow = _flow()
    with (
        patch.object(flow, "_validate_input", return_value={"hostname": "GW"}),
        patch.object(
            flow,
            "async_step_checklist",
            return_value={"type": "form", "step_id": "checklist"},
        ),
    ):
        try:
            result = await _through_flow_manager(flow, data)
        except InvalidData as err:
            assert {"invalid_data": err.schema_errors} == expected
            return
    assert result["step_id"] == "checklist"
    stored = {k: v for k, v in flow._user_data.items() if k != "password"}
    assert {"stored": stored} == expected
    assert type(stored["port"]) is int


async def test_switch_fields_to_user_step_are_checked() -> None:
    # an unparsable port is a port error, not the community-length error
    with pytest.raises(InvalidData) as err:
        await _through_flow_manager(
            _flow(),
            {
                "device_kind": "snmp_switch",
                "host": "127.0.0.1",
                "port": "abc",
                "community": "x",
            },
        )
    assert set(err.value.schema_errors) == {"port"}
    # a port as text is converted, like a shown switch form does
    async with running_switch("tl_sg3424") as kit:
        flow = _flow()
        result = await _through_flow_manager(
            flow,
            {
                "device_kind": "snmp_switch",
                "host": kit.host,
                "port": str(kit.port),
                "community": KIT_COMMUNITY,
            },
        )
    assert result["step_id"] == "snmp_switch_confirm"
    assert flow._switch_data["port"] == kit.port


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


async def test_switch_title_is_the_cleaned_name() -> None:
    async with running_switch("tl_sg3424") as kit:
        kit.put("1.3.6.1.2.1.1.5.0", v2c.OctetString(b" *Core*_[SW]\n" + b"x" * 100))
        flow = _flow()
        await flow.async_step_snmp_switch(_switch_input(kit))
        result = await flow.async_step_snmp_switch_confirm({})
    assert result["title"] == ("CoreSW" + "x" * 100)[:64]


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
        "name": "TL-SG3424",  # sysName: the owner's name for the switch
        "model": " (TL-SG3424)",  # by sysObjectID (switch_model.MODELS)
        "description": "24G Managed Switch",
        "interfaces": "27",
        "counters": "64",
    }
    async with running_switch("no_ifx") as kit:
        result = await _flow().async_step_snmp_switch(_switch_input(kit))
    assert result["description_placeholders"]["counters"] == "32"
    # a model unknown by sysObjectID is not shown, the name stays
    async with running_switch("tl_sg3424") as kit:
        kit.put("1.3.6.1.2.1.1.2.0", v2c.ObjectIdentifier("1.3.6.1.4.1.9.1.1"))
        kit.put("1.3.6.1.2.1.1.5.0", v2c.OctetString(b"Keller"))
        result = await _flow().async_step_snmp_switch(_switch_input(kit))
    assert result["description_placeholders"]["model"] == ""
    assert result["description_placeholders"]["name"] == "Keller"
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
        assert err.value.reason == "switch_already_configured"
        assert kit.requests == []  # aborted before any SNMP request


@pytest.mark.parametrize(
    ("stored", "typed"),
    [
        ("192.0.2.50", "192.0.2.50."),
        ("192.0.2.50", " 192.0.2.50 "),
        ("2001:db8::1", "2001:DB8:0::1"),
        ("switch.lan", "Switch.LAN."),
    ],
)
async def test_duplicate_by_normalised_address(stored: str, typed: str) -> None:
    existing = _switch_entry()
    existing.unique_id = switch_unique_id(stored, 161)
    flow = _flow([existing])
    probe = AsyncMock(side_effect=AssertionError("no SNMP request expected"))
    with (
        patch.object(cf, "_async_probe_switch", probe),
        pytest.raises(AbortFlow) as err,
    ):
        await flow.async_step_snmp_switch(
            {"host": typed, "port": 161, "community": KIT_COMMUNITY}
        )
    assert err.value.reason == "switch_already_configured"
    assert switch_unique_id(typed, 161) == switch_unique_id(stored, 161)


async def test_duplicate_by_bridge_mac() -> None:
    """The same switch by name and by IP: same bridge MAC, one entry."""
    existing = _switch_entry(bridge_mac="c0:4a:00:a1:b2:c3")
    existing.data["host"] = "switch.lan"
    existing.unique_id = switch_unique_id("switch.lan", 161)
    async with running_switch("tl_sg3424") as kit:
        result = await _flow([existing]).async_step_snmp_switch(_switch_input(kit))
    assert (result["type"], result["reason"]) == ("abort", "switch_already_configured")
    # another bridge MAC is another switch
    existing.data["bridge_mac"] = "00:11:22:33:44:55"
    async with running_switch("tl_sg3424") as kit:
        result = await _flow([existing]).async_step_snmp_switch(_switch_input(kit))
    assert result["step_id"] == "snmp_switch_confirm"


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
            await _connection_flow(entry).async_step_connection(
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


# --- reconfigure and re-auth of a switch -------------------------------------------------


async def test_reconfigure_of_a_switch_points_to_its_options() -> None:
    """Home Assistant offers "Reconfigure" on every entry of the domain; for a
    switch it changes nothing and says where the connection is changed."""
    entry = _switch_entry()
    flow = _flow([entry], source="reconfigure", entry_id=entry.entry_id)
    flow.hass.config_entries.async_get_known_entry = MagicMock(return_value=entry)
    with patch.object(flow, "_validate_input", side_effect=AssertionError):
        result = await flow.async_step_reconfigure()
    assert (result["type"], result["reason"]) == (
        "abort",
        "switch_reconfigure_not_supported",
    )
    for name in ("strings.json", "translations/en.json", "translations/de.json"):
        texts = json.loads((COMPONENT / name).read_text("utf-8"))["config"]
        assert {"reconfigure_successful", "switch_reconfigure_not_supported"} <= set(
            texts["abort"]
        )


async def test_reauth_of_a_switch_aborts() -> None:
    entry = _switch_entry()
    flow = _flow([entry], source="reauth", entry_id=entry.entry_id)
    flow.hass.config_entries.async_get_known_entry = MagicMock(return_value=entry)
    flow.hass.config_entries.async_get_entry = MagicMock(return_value=entry)
    with patch.object(flow, "_validate_input", side_effect=AssertionError):
        result = await flow.async_step_reauth(dict(entry.data))
    assert (result["type"], result["reason"]) == (
        "abort",
        "switch_reauth_not_supported",
    )


async def test_reauth_of_a_router_unchanged() -> None:
    router = MagicMock()
    router.entry_id = "router"
    router.data = {**ROUTER_INPUT}
    flow = _flow([router], source="reauth", entry_id="router")
    flow.hass.config_entries.async_get_known_entry = MagicMock(return_value=router)
    flow.hass.config_entries.async_get_entry = MagicMock(return_value=router)
    with patch.object(flow, "_validate_input", side_effect=OpenWrtAuthError("x")):
        result = await flow.async_step_reauth(dict(router.data))
    assert (result["type"], result["step_id"]) == ("form", "reauth_confirm")


# --- options: connection -------------------------------------------------------------------


async def test_connection_change_community() -> None:
    async with running_switch("tl_sg3424") as kit:
        entry = _switch_entry(
            kit,
            community=WRONG,
            sys_object_id="1.3.6.1.4.1.11863.1.1.3",
            bridge_mac="c0:4a:00:a1:b2:c3",
        )
        entry.options = {"scan_interval": 60}
        flow = _connection_flow(entry)
        form = await flow.async_step_connection()
        assert (form["type"], form["step_id"]) == ("form", "connection")
        assert _schema_keys(form)["host"].default() == "127.0.0.1"
        result = await flow.async_step_connection(_switch_input(kit))
    assert (result["type"], result["reason"]) == ("abort", "connection_changed")
    update = flow.hass.config_entries.async_update_entry
    update.assert_called_once()
    assert update.call_args.kwargs["unique_id"] == entry.unique_id
    data = update.call_args.kwargs["data"]
    assert data["community"] == KIT_COMMUNITY
    assert data["device_kind"] == "snmp_switch"
    assert "options" not in update.call_args.kwargs  # options untouched
    flow.hass.config_entries.async_schedule_reload.assert_called_once_with(
        "switch_entry"
    )


async def test_connection_change_moves_unique_id_and_identity() -> None:
    """A new address: data and unique_id change together; an identity value
    the entry did not know yet is learned, never one carried over."""
    entry = _switch_entry()  # 192.0.2.50:161, no identity stored
    async with running_switch("tl_sg3424") as kit:
        flow = _connection_flow(entry)
        result = await flow.async_step_connection(_switch_input(kit))
    assert result["reason"] == "connection_changed"
    kwargs = flow.hass.config_entries.async_update_entry.call_args.kwargs
    assert kwargs["unique_id"] == f"snmp_127.0.0.1_{kit.port}"
    assert kwargs["data"]["host"] == "127.0.0.1"
    assert kwargs["data"]["bridge_mac"] == "c0:4a:00:a1:b2:c3"
    assert kwargs["data"]["sys_object_id"] == "1.3.6.1.4.1.11863.1.1.3"


async def test_connection_empty_community_keeps_the_stored_one() -> None:
    async with running_switch("tl_sg3424") as kit:
        entry = _switch_entry(kit)
        flow = _connection_flow(entry)
        result = await flow.async_step_connection({"host": kit.host, "port": kit.port})
    assert result["reason"] == "connection_changed"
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
async def test_connection_refuses_other_device(stored: dict[str, str]) -> None:
    async with running_switch("tl_sg3424") as kit:
        entry = _switch_entry(kit, **stored)
        flow = _connection_flow(entry)
        result = await flow.async_step_connection(_switch_input(kit))
    assert (result["type"], result["step_id"]) == ("form", "connection")
    assert result["errors"] == {"base": "snmp_other_device"}
    flow.hass.config_entries.async_update_entry.assert_not_called()


async def test_connection_refuses_when_bridge_mac_no_longer_reported() -> None:
    """Unknown is not "the same": a stored bridge MAC must be seen again."""
    async with running_switch("tl_sg3424") as kit:
        kit.put("1.3.6.1.2.1.17.1.1.0", v2c.OctetString(b""))  # no bridge MAC
        entry = _switch_entry(
            kit,
            sys_object_id="1.3.6.1.4.1.11863.1.1.3",
            bridge_mac="c0:4a:00:a1:b2:c3",
        )
        flow = _connection_flow(entry)
        result = await flow.async_step_connection(_switch_input(kit))
    assert result["errors"] == {"base": "snmp_other_device"}
    flow.hass.config_entries.async_update_entry.assert_not_called()


async def test_connection_to_a_taken_address_aborts() -> None:
    async with running_switch("tl_sg3424") as kit:
        entry = _switch_entry()  # 192.0.2.50:161
        other = _switch_entry(kit)
        other.entry_id = "other"
        flow = _connection_flow(entry, (other,))
        result = await flow.async_step_connection(_switch_input(kit))
        assert kit.requests == []  # refused before any SNMP request
    assert (result["type"], result["reason"]) == ("abort", "switch_already_configured")
    flow.hass.config_entries.async_update_entry.assert_not_called()


async def test_connection_to_another_entry_by_bridge_mac_aborts() -> None:
    entry = _switch_entry()  # no identity stored
    other = _switch_entry(bridge_mac="c0:4a:00:a1:b2:c3")
    other.entry_id = "other"
    other.unique_id = switch_unique_id("switch.lan", 161)
    async with running_switch("tl_sg3424") as kit:
        flow = _connection_flow(entry, (other,))
        result = await flow.async_step_connection(_switch_input(kit))
    assert (result["type"], result["reason"]) == ("abort", "switch_already_configured")


# --- options -----------------------------------------------------------------------------


async def _options(entry: Any, user_input: dict[str, Any] | None = None) -> Any:
    flow = SwitchOptionsFlow()
    with patch.object(
        SwitchOptionsFlow, "config_entry", new_callable=PropertyMock
    ) as prop:
        prop.return_value = entry
        return await flow.async_step_switch(user_input)


async def test_switch_options_interval() -> None:
    switch = _switch_entry()
    router = MagicMock(data={"host": "192.0.2.1", "port": 80})
    assert isinstance(
        OpenWrtConfigFlow.async_get_options_flow(switch), SwitchOptionsFlow
    )
    assert type(OpenWrtConfigFlow.async_get_options_flow(router)) is OpenWrtOptionsFlow
    assert issubclass(SwitchOptionsFlow, OptionsFlowWithReload)

    menu = await SwitchOptionsFlow().async_step_init()
    assert (menu["type"], menu["step_id"]) == ("menu", "switch_menu")
    assert menu["menu_options"] == ["switch", "connection", "ports"]

    form = await _options(switch)
    assert (form["type"], form["step_id"]) == ("form", "switch")
    key = _schema_keys(form)["scan_interval"]
    assert key.default() == 30
    schema = form["data_schema"]
    # 1.57.0: the MAC table switch is part of the form (default on).
    assert schema({"scan_interval": "45"}) == {
        "scan_interval": 45,
        "switch_fdb_enabled": True,
    }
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


async def test_fdb_toggle_default_on() -> None:
    """1.57.0: the automatic port assignment is on unless switched off."""
    switch = _switch_entry()
    switch.options = {}
    form = await _options(switch)
    assert _schema_keys(form)["switch_fdb_enabled"].default() is True
    switch.options = {"switch_fdb_enabled": "yes"}  # odd stored value: on
    assert _schema_keys(await _options(switch))["switch_fdb_enabled"].default() is True
    switch.options = {"switch_fdb_enabled": False}
    key = _schema_keys(await _options(switch))["switch_fdb_enabled"]
    assert key.default() is False
    with pytest.raises(vol.Invalid):
        form["data_schema"]({"scan_interval": 30, "switch_fdb_enabled": "maybe"})


async def test_fdb_toggle_saved() -> None:
    switch = _switch_entry()
    switch.options = {"scan_interval": 60, "switch_port_map": {"entry_ap1": 5}}
    saved = await _options(switch, {"scan_interval": 60, "switch_fdb_enabled": False})
    assert saved["type"] == "create_entry"
    assert saved["data"] == {
        "scan_interval": 60,
        "switch_port_map": {"entry_ap1": 5},
        "switch_fdb_enabled": False,
    }
    # The coordinator reads the same key: off means no MAC table poll.
    from custom_components.openwrt_router import switch_coordinator as sc

    assert sc.KEY_FDB_ENABLED == "switch_fdb_enabled"


# sha256 of the source of the router options flow and its helpers on main
# (6c8d292). Package 3 leaves the router options untouched; a later change
# to them updates this value on purpose. Updated for the master router
# (1.55.0, plan 2026-12-01 P3): the box follow_master_enabled in init and
# the step follow_master. Updated for discovery (1.56.0, plan 2026-12-01
# discovery P3): the box discovery_suggest in init. Updated for the LLM
# connector (plan 2026-12-07): the box llm_connector_enabled in init.
# Updated for the hint on new OpenWrt releases (box release_check_enabled) and
# the setup guide (box acl_auto_deploy). Updated for the sections of the form,
# the field away_delay, the discovery switch for all routers (box discovery_auto
# instead of discovery_suggest) and the presence of cable devices
# (wired_presence_devices, wired_presence_away_minutes). Updated for the lock of
# mesh and uplink switches (allow_link_off) and the link to the connecting text
# (placeholder prompturl). Updated for the second admin of an export (box
# export_second_admin) and for the actions of the LLM connector (box
# llm_actions_enabled, written through together with llm_connector_enabled).
# Updated for the port forwards as switches (box port_switches, saved before
# the reload it schedules), the VPN events and the check of the DDNS address
# (vpn_events with the same reload, ddns_address_check) and
# new VPN devices (vpn_add_devices). Updated for the tariff of the line (fields
# line_down_mbit and line_up_mbit, read by the panel, no reload).
ROUTER_OPTIONS_SOURCE_SHA256 = (
    "a010c048e724743377f80831b28cc6c9bc64ac8a11ba3c35396b29590fd0d24d"
)
ROUTER_OPTIONS_PARTS = (
    "OpenWrtOptionsFlow",
    "_discovery_option_fields",
    "_write_discovery_through",
    "_time_machine_option_fields",
    "_write_time_machine_through",
    "_self_healing_option_fields",
    "_apply_self_healing_option",
    "_write_self_healing_through",
    "_config_manager_option_fields",
    "_export_second_admin_field",
    "_write_export_second_admin_through",
    "_wifi_rf_option_fields",
    "_traffic_keys",
    "_traffic_option_fields",
    "_offer_config_backup_option",
    "_apply_config_backup_option",
    "_llm_connector_option_fields",
    "_apply_llm_connector_option",
    "_write_llm_connector_through",
    "_wired_presence_option_fields",
)


async def test_router_options_flow_unchanged() -> None:
    import hashlib
    import inspect

    source = "".join(inspect.getsource(getattr(cf, n)) for n in ROUTER_OPTIONS_PARTS)
    assert hashlib.sha256(source.encode()).hexdigest() == ROUTER_OPTIONS_SOURCE_SHA256
    router = MagicMock(data={"host": "192.0.2.1", "port": 80})
    router.options = {}
    flow = OpenWrtConfigFlow.async_get_options_flow(router)
    assert type(flow) is OpenWrtOptionsFlow
    with patch.object(
        OpenWrtOptionsFlow, "config_entry", new_callable=PropertyMock
    ) as prop:
        prop.return_value = router
        result = await flow.async_step_init()
    assert (result["type"], result["step_id"]) == ("form", "init")  # no menu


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


# --- port assignment (package 5b) ----------------------------------------------------


def _ports_flow(switch: Any, entries: list[Any]) -> _Options:
    flow = _Options()
    flow.entry = switch
    flow.hass = MagicMock()
    flow.hass.config_entries.async_entries = MagicMock(return_value=entries)
    return flow


def _loaded_switch(options: dict[str, Any] | None = None) -> Any:
    return mesh_kit.switch_entry(options=options)


def _fleet(switch: Any) -> list[Any]:
    return [*mesh_kit.router_entries(), switch]


def _select(result: dict[str, Any], key: str) -> Any:
    return result["data_schema"].schema[_schema_keys(result)[key]]


async def test_switch_options_ports() -> None:
    switch = _loaded_switch(
        {
            "scan_interval": 45,
            OPTION_TIME_MACHINE_ENABLED: True,
            "switch_port_map": {
                mesh_kit.ENTRY_IDS[mesh_kit.AP1]: 2,
                "deleted_router": 5,
            },
        }
    )
    flow = _ports_flow(switch, _fleet(switch))
    form = await flow.async_step_ports()
    assert (form["type"], form["step_id"]) == ("form", "ports")
    assert form["description_placeholders"] == {"switch": "TL-SG3424"}
    keys = _schema_keys(form)
    # the gateway port first, then one field per router, labelled by title
    assert list(keys) == ["switch_gateway_port", "ap1", "ap2", "ap3", "gw"]
    assert keys["ap1"].default() == "2"
    assert keys["gw"].default() == "unknown"
    assert keys["switch_gateway_port"].default() == "unknown"

    gw_select = _select(form, "switch_gateway_port").config
    assert gw_select["options"] == ["unknown", "lan1", "lan2", "lan3", "lan4", "wan"]
    assert gw_select["custom_value"] is True
    assert gw_select["translation_key"] == "switch_gateway_port"
    port_select = _select(form, "ap1").config
    assert port_select["translation_key"] == "switch_port_map"
    values = [o["value"] for o in port_select["options"]]
    assert values == ["unknown", *[str(i) for i in range(1, 25)]]
    assert port_select["options"][1]["label"] == "1: port 1: Gigabit Copper"

    # Home Assistant's own check: a port the switch does not list is refused
    schema = form["data_schema"]
    with pytest.raises(vol.Invalid):
        schema({"ap1": "99"})
    assert schema({"ap1": "3", "switch_gateway_port": "lan9"})["ap1"] == "3"

    saved = await flow.async_step_ports(
        {
            "switch_gateway_port": " lan2 ",
            "gw": "1",
            "ap1": "unknown",
            "ap2": "3",
            "ap3": "unknown",
        }
    )
    assert saved["type"] == "create_entry"
    assert saved["data"] == {
        "scan_interval": 45,
        OPTION_TIME_MACHINE_ENABLED: True,
        "switch_port_map": {
            mesh_kit.ENTRY_IDS[mesh_kit.AP2]: 3,
            mesh_kit.ENTRY_IDS[mesh_kit.GW]: 1,
        },
        "switch_gateway_port": "lan2",
    }


async def test_switch_options_ports_all_unknown_removes_keys() -> None:
    switch = _loaded_switch(
        {
            "scan_interval": 30,
            "switch_port_map": {mesh_kit.ENTRY_IDS[mesh_kit.AP1]: 2},
            "switch_gateway_port": "lan2",
        }
    )
    flow = _ports_flow(switch, _fleet(switch))
    form = await flow.async_step_ports()
    assert _schema_keys(form)["switch_gateway_port"].default() == "lan2"
    saved = await flow.async_step_ports({"switch_gateway_port": "unknown"})
    assert saved["data"] == {"scan_interval": 30}
    for nothing in ("", "  ", None):
        saved = await flow.async_step_ports({"switch_gateway_port": nothing})
        assert saved["data"] == {"scan_interval": 30}


async def test_switch_options_ports_odd_values_are_unknown() -> None:
    """Values Home Assistant would refuse anyway never reach the map."""
    switch = _loaded_switch()
    flow = _ports_flow(switch, _fleet(switch))
    await flow.async_step_ports()
    saved = await flow.async_step_ports(
        {"ap1": "²", "ap2": "99", "ap3": "-1", "gw": 3}
    )
    assert saved["data"] == {"switch_port_map": {mesh_kit.ENTRY_IDS[mesh_kit.GW]: 3}}


async def test_switch_options_ports_keeps_an_unlisted_stored_port() -> None:
    """A stored ifIndex the switch no longer lists stays selectable and is
    not dropped by saving the dialog unchanged; a stored gateway port the
    gateway does not list stays a choice."""
    snapshot = mesh_kit.switch_snapshot()
    snapshot["ports"] = snapshot["ports"][:4]
    switch = mesh_kit.switch_entry(
        snapshot,
        {
            "switch_port_map": {mesh_kit.ENTRY_IDS[mesh_kit.AP3]: 20},
            "switch_gateway_port": "eth0.7",
        },
    )
    flow = _ports_flow(switch, _fleet(switch))
    form = await flow.async_step_ports()
    keys = _schema_keys(form)
    assert keys["ap3"].default() == "20"
    options = _select(form, "ap3").config["options"]
    assert options[-1] == {"value": "20", "label": "20: –"}
    assert _select(form, "switch_gateway_port").config["options"][-1] == "eth0.7"
    defaults = {k: v.default() for k, v in keys.items()}
    saved = await flow.async_step_ports(defaults)
    assert saved["data"] == {
        "switch_port_map": {mesh_kit.ENTRY_IDS[mesh_kit.AP3]: 20},
        "switch_gateway_port": "eth0.7",
    }


@pytest.mark.parametrize(
    "typed", ["lan 2", "-lan2", "x" * 33, "lan2;rm", "über", "lan²"]
)
async def test_switch_options_ports_bad_gateway_port(typed: str) -> None:
    switch = _loaded_switch()
    flow = _ports_flow(switch, _fleet(switch))
    await flow.async_step_ports()
    result = await flow.async_step_ports({"switch_gateway_port": typed, "ap1": "2"})
    assert result["type"] == "form"
    assert result["errors"] == {"switch_gateway_port": "invalid_gateway_port"}
    keys = _schema_keys(result)
    assert keys["ap1"].default() == "2"  # what was chosen stays


async def test_switch_options_ports_needs_a_loaded_switch() -> None:
    for switch in (
        mesh_kit.switch_entry(loaded=False),
        mesh_kit.switch_entry({"entry_id": "x", "ports": []}),
        mesh_kit.switch_entry({"entry_id": "x", "ports": [{"if_index": True}]}),
    ):
        result = await _ports_flow(switch, [switch]).async_step_ports()
        assert (result["type"], result["reason"]) == ("abort", "switch_ports_unknown")


async def test_switch_options_ports_field_labels() -> None:
    """Routers sharing a title get the host, then the entry_id, added;
    switches are not listed; markdown characters leave the titles."""
    switch = _loaded_switch()
    a, b, c, d = mesh_kit.router_entries()
    e = mesh_kit.router_entries()[0]
    a.title, b.title, c.title = "AP", "AP", "AP"
    a.data = {"host": "192.0.2.2"}
    c.data = {"host": "192.0.2.2"}
    d.title = "switch_gateway_port"
    e.entry_id, e.title = "entry_x", "*Office* [AP]"
    flow = _ports_flow(switch, [a, b, c, d, e, switch])
    form = await flow.async_step_ports()
    assert list(_schema_keys(form)) == [
        "switch_gateway_port",
        "AP",
        "AP (192.0.2.2)",
        "AP (entry_gw)",
        "Office AP",
        "switchgatewayport",
    ]
    saved = await flow.async_step_ports(
        {"AP (entry_gw)": "4", "Office AP": "1", "switchgatewayport": "2"}
    )
    assert saved["data"] == {
        "switch_port_map": {"entry_ap3": 2, "entry_gw": 4, "entry_x": 1}
    }


async def test_switch_options_ports_shown_fields_kept() -> None:
    """A router added between showing and saving cannot shift the fields."""
    switch = _loaded_switch()
    entries = _fleet(switch)
    flow = _ports_flow(switch, entries)
    await flow.async_step_ports()
    newcomer = mesh_kit.router_entries()[1]
    newcomer.entry_id, newcomer.title = "entry_new", "aa-first"
    entries.insert(0, newcomer)
    saved = await flow.async_step_ports({"ap1": "2"})
    assert saved["data"] == {
        "switch_port_map": {mesh_kit.ENTRY_IDS[mesh_kit.AP1]: 2}
    }


async def test_switch_options_ports_gateway_names_never_fail() -> None:
    switch = _loaded_switch()
    flow = _ports_flow(switch, _fleet(switch))
    with patch(
        "custom_components.openwrt_router.topology_mesh.gateway_port_names",
        side_effect=RuntimeError("boom"),
    ):
        form = await flow.async_step_ports()
    assert _select(form, "switch_gateway_port").config["options"] == ["unknown"]


def test_ports_strings_present() -> None:
    for name in ("strings.json", "translations/en.json", "translations/de.json"):
        texts = json.loads((COMPONENT / name).read_text(encoding="utf-8"))
        options = texts["options"]
        assert "ports" in options["step"]["switch_menu"]["menu_options"]
        step = options["step"]["ports"]
        assert "{switch}" in step["title"]
        assert set(step["data"]) == {"switch_gateway_port"}
        assert "switch_ports_unknown" in options["abort"]
        assert "invalid_gateway_port" in options["error"]
        for key in ("switch_gateway_port", "switch_port_map"):
            assert set(texts["selector"][key]["options"]) == {"unknown"}


async def test_switch_options_ports_form_serializes() -> None:
    """The form reaches the frontend the way Home Assistant sends it."""
    from homeassistant.helpers import config_validation as cv

    try:  # Home Assistant 2026.11+ serializes with probatio
        from probatio import to_field_list as serialize
    except ImportError:  # 2026.2 (CI floor on Python 3.13)
        from voluptuous_serialize import convert as serialize

    switch = _loaded_switch({"switch_gateway_port": "lan2"})
    form = await _ports_flow(switch, _fleet(switch)).async_step_ports()
    fields = serialize(form["data_schema"], custom_serializer=cv.custom_serializer)
    by_name = {f["name"]: f for f in fields}
    assert list(by_name) == ["switch_gateway_port", "ap1", "ap2", "ap3", "gw"]
    gw = by_name["switch_gateway_port"]["selector"]["select"]
    assert gw["custom_value"] is True and gw["options"][0] == "unknown"
    ap1 = by_name["ap1"]["selector"]["select"]
    assert ap1["options"][0] == {"value": "unknown", "label": "unknown"}
    assert by_name["ap1"]["default"] == "unknown"
