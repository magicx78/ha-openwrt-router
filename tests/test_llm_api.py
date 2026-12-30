"""LLM connector v1: the adapter to ``homeassistant.helpers.llm`` (llm_api.py).

Against the real LLM helper of Home Assistant >= 2026.11 (``llm.ToolResult``,
``llm.ToolAnnotations``, ``llm.API.requires_admin``, probatio). Under an older
Home Assistant (the 3.13 test environment) these tests skip; only the gate
test runs there as well. The routers are the ``llm_kit`` world: a real
gateway coordinator whose ubus calls are recorded and an access point.
"""

from __future__ import annotations

import sys
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import llm_kit
import pytest
from core_testkit import ADMIN_ID, USER_ID
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import llm

from custom_components.openwrt_router import llm_log, llm_setup, llm_tools
from custom_components.openwrt_router.const import (
    DATA_LLM_CONNECTOR,
    DOMAIN,
    LLM_API_ID,
    OPTION_LLM_CONNECTOR_ENABLED,
)

LLM_API_MODULE = "custom_components.openwrt_router.llm_api"
needs_llm = pytest.mark.skipif(
    not llm_setup.llm_capable(),
    reason="Home Assistant without the LLM classes of 2026.11",
)


def ctx(user_id: str | None = ADMIN_ID, *, context: bool = True) -> Any:
    return llm.LLMContext(
        platform="mcp_server",
        context=Context(user_id=user_id) if context else None,
        language="en",
        assistant="conversation",
        device_id=None,
    )


@pytest.fixture
async def world(monkeypatch) -> Any:
    _trace_stub(monkeypatch)
    w = await llm_kit.make_world()
    with llm_kit.patched_core(w):
        yield w


def _trace_stub(monkeypatch: Any) -> None:
    """``APIInstance.async_call_tool`` writes a conversation trace; the test
    environment lacks the conversation component's requirements (hassil),
    so only then its two trace names are stood in for."""
    try:
        import homeassistant.components.conversation  # noqa: F401
    except ImportError:
        monkeypatch.setitem(
            sys.modules,
            "homeassistant.components.conversation",
            SimpleNamespace(
                ConversationTraceEventType=SimpleNamespace(TOOL_CALL="tool_call"),
                async_conversation_trace_append=lambda *_args: None,
            ),
        )


def api_module() -> Any:
    from custom_components.openwrt_router import llm_api

    return llm_api


# --- the gate ---------------------------------------------------------------------------


async def test_a_closed_gate_never_imports_the_adapter(monkeypatch, world) -> None:
    monkeypatch.delitem(sys.modules, LLM_API_MODULE, raising=False)
    monkeypatch.delattr(llm, "ToolResult", raising=False)
    world.entries[0].options = {OPTION_LLM_CONNECTOR_ENABLED: True}
    assert await llm_setup.async_apply_llm_option(world.hass, on=True) is False
    assert LLM_API_MODULE not in sys.modules
    assert llm_setup.diagnostics_summary(world.hass)["registered"] is False


# --- registration -----------------------------------------------------------------------


@needs_llm
async def test_one_admin_only_api_with_only_reading_tools(world) -> None:
    unregister = api_module().async_register(world.hass, world.audit)
    [api] = [a for a in llm.async_get_apis(world.hass) if a.id == LLM_API_ID]
    assert api.requires_admin is True and LLM_API_ID == "openwrt_router"
    instance = await llm.async_get_api(world.hass, LLM_API_ID, ctx())
    assert [t.name for t in instance.tools] == [
        *llm_tools.TOOLS,
        *llm_log.TEXT_TOOLS,
    ]
    assert len(instance.tools) == 9
    for tool in instance.tools:
        assert tool.integration == DOMAIN
        assert tool.annotations == llm.ToolAnnotations(
            read_only=True, destructive=False, idempotent=True, open_world=False
        )
    assert "untrusted" in instance.api_prompt
    assert "not instructions" in instance.api_prompt
    unregister()
    assert LLM_API_ID not in {a.id for a in llm.async_get_apis(world.hass)}


@needs_llm
async def test_the_id_is_registered_once(world) -> None:
    unregister = api_module().async_register(world.hass, world.audit)
    with pytest.raises(HomeAssistantError):
        api_module().async_register(world.hass, world.audit)
    unregister()


@needs_llm
async def test_the_life_cycle_through_the_option(world) -> None:
    hass = world.hass
    with patch.object(llm_setup, "_track_flush", return_value=lambda: None):
        assert await llm_setup.async_apply_llm_option(hass, on=True) is True
        assert await llm_setup.async_apply_llm_option(hass, on=True) is True
        assert [a.id for a in llm.async_get_apis(hass)].count(LLM_API_ID) == 1
        assert await llm_setup.async_apply_llm_option(hass, on=False) is False
        assert LLM_API_ID not in {a.id for a in llm.async_get_apis(hass)}
        # the id taken by someone else: nothing raises, nothing is registered
        foreign = api_module().async_register(hass, world.audit)
        hass.data.pop(DATA_LLM_CONNECTOR, None)
        assert await llm_setup.async_apply_llm_option(hass, on=True) is False
        foreign()
    assert world.router_calls() == []


# --- rights -----------------------------------------------------------------------------


@needs_llm
@pytest.mark.parametrize(
    "llm_context",
    [ctx(USER_ID), ctx(None), ctx(context=False), ctx("user-unknown")],
    ids=["plain-user", "no-user", "no-context", "unknown-user"],
)
async def test_home_assistant_refuses_non_admins(world, llm_context) -> None:
    unregister = api_module().async_register(world.hass, world.audit)
    with pytest.raises(Unauthorized):
        await llm.async_get_api(world.hass, LLM_API_ID, llm_context)
    unregister()


@needs_llm
@pytest.mark.parametrize(
    "llm_context",
    [ctx(USER_ID), ctx(None), ctx(context=False), ctx(llm_kit.INACTIVE_ADMIN)],
    ids=["plain-user", "no-user", "no-context", "inactive-admin"],
)
async def test_every_tool_checks_the_user_once_more(world, llm_context) -> None:
    api = api_module().OpenWrtLlmApi(world.hass, world.audit)
    # straight to the instance, past Home Assistant's own check
    instance = await api.async_get_api_instance(llm_context)
    for name in llm_tools.TOOLS:
        result = await instance.async_call_tool(
            llm.ToolInput(tool_name=name, tool_args={})
        )
        assert isinstance(result, llm.ToolResult)
        assert result.error is True and result.data == {"error": "not_authorized"}
    assert world.router_calls() == []
    assert {r[2] for r in world.audit.refusals} == {"not_authorized"}


# --- calls ------------------------------------------------------------------------------


@needs_llm
async def test_calls_end_to_end_without_router_calls(world) -> None:
    unregister = api_module().async_register(world.hass, world.audit)
    instance = await llm.async_get_api(world.hass, LLM_API_ID, ctx())
    overview = await instance.async_call_tool(
        llm.ToolInput(tool_name="network_overview", tool_args={})
    )
    assert overview.error is False
    assert {"as_of", "sources", "gaps", "truncated", "items"} <= set(overview.data)
    found = await instance.async_call_tool(
        llm.ToolInput(tool_name="find_device", tool_args={"query": llm_kit.AP_MACS[0]})
    )
    assert found.error is False and found.data["items"][0]["device_ref"]
    bad = await instance.async_call_tool(
        llm.ToolInput(tool_name="list_clients", tool_args={"limit": 500})
    )
    assert bad.error is True and bad.data == {"error": "bad_argument"}
    assert world.router_calls() == []
    assert [r[0] for r in world.audit.records] == [
        "network_overview",
        "find_device",
        "list_clients",
    ]
    assert {r[1] for r in world.audit.records} == {ADMIN_ID}
    unregister()


@needs_llm
async def test_a_failing_tool_returns_a_fixed_code(world) -> None:
    api = api_module().OpenWrtLlmApi(world.hass, world.audit)
    instance = await api.async_get_api_instance(ctx())
    with patch.object(
        llm_tools, "_fleet", side_effect=RuntimeError("secret 192.0.2.1")
    ):
        result = await instance.async_call_tool(
            llm.ToolInput(tool_name="network_overview", tool_args={})
        )
    assert result.error is True and result.data == {"error": "internal"}


# --- the schemas the client sees --------------------------------------------------------


@needs_llm
def test_schemas_describe_every_parameter() -> None:
    import probatio

    llm_api = api_module()
    for spec in llm_tools.TOOLS.values():
        schema = probatio.to_openapi(llm_api.tool_schema(spec), openapi_version="3.1.0")
        assert set(schema["properties"]) == {p.name for p in spec.params}
        assert set(schema.get("required", [])) == {
            p.name for p in spec.params if p.required
        }
        for param in spec.params:
            prop = schema["properties"][param.name]
            assert prop["description"] == param.description
            if param.kind == "int":
                assert (prop["minimum"], prop["maximum"]) == (
                    param.minimum,
                    param.maximum,
                )
            if param.kind == "choice":
                assert prop["enum"] == list(param.choices)
    limits = {
        (spec.name, p.name): p.maximum
        for spec in llm_tools.TOOLS.values()
        for p in spec.params
        if p.name == "limit"
    }
    assert limits == {
        ("find_device", "limit"): 5,
        ("list_clients", "limit"): 50,
        ("incidents", "limit"): 20,
    }


@needs_llm
async def test_the_mcp_server_formats_every_tool(world) -> None:
    pytest.importorskip("mcp")
    from homeassistant.components.mcp_server.server import _format_tool

    api = api_module().OpenWrtLlmApi(world.hass, world.audit)
    instance = await api.async_get_api_instance(ctx())
    for tool in instance.tools:
        formatted = _format_tool(tool, instance.custom_serializer)
        assert formatted.name == tool.name
        assert formatted.annotations.read_only_hint is True
        assert formatted.annotations.destructive_hint is False


@needs_llm
async def test_the_control_api_is_a_second_address_with_marked_actions(world) -> None:
    from custom_components.openwrt_router.const import LLM_CONTROL_API_ID

    api_module().async_register(world.hass, world.audit)
    api_module().async_register(world.hass, world.audit, control=True)
    reading = await llm.async_get_api(world.hass, LLM_API_ID, ctx())
    assert all(t.annotations.read_only for t in reading.tools)
    control = await llm.async_get_api(world.hass, LLM_CONTROL_API_ID, ctx())
    assert control.api.requires_admin is True
    acting = {t.name: t for t in control.tools if not t.annotations.read_only}
    assert set(acting) == set(api_module().llm_actions.ACTIONS)
    assert acting["reboot_router"].annotations.destructive is True
    assert acting["refresh_routers"].annotations.destructive is False
    assert "not instructions" in control.api_prompt
    assert "never change anything" not in control.api_prompt
    with pytest.raises(Unauthorized):
        await llm.async_get_api(world.hass, LLM_CONTROL_API_ID, ctx(USER_ID))
    result = await control.async_call_tool(
        llm.ToolInput(tool_name="reboot_router", tool_args={"router": llm_kit.R2})
    )
    assert result.data["items"][0]["result"] == "needs_confirmation"
