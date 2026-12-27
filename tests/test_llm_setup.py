"""LLM connector v1: fleet switch, capability gate, registration (llm_setup.py).

Runs under every HA version of the suite. The HA adapter itself
(``llm_api.py``) is replaced by a recorder here (``_register_api``), so the
life cycle is checked on HA 2026.2 as well; ``test_llm_api.py`` covers the
adapter against the real ``homeassistant.helpers.llm`` (HA >= 2026.11).
Also here: the options-flow switch (written through to every router entry,
only offered when the gate passes), the diagnostics block (flags and
counters only) and the ``__init__`` wrapper that never fails a router.
"""

from __future__ import annotations

import asyncio
import sys
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

import pytest
from core_testkit import FakeEntry, make_hass
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import llm
from options_kit import flat_texts

from custom_components.openwrt_router import config_flow, llm_setup
from custom_components.openwrt_router.const import (
    DATA_LLM_CONNECTOR,
    OPTION_LLM_ACTIONS_ENABLED,
    OPTION_LLM_CONNECTOR_ENABLED,
)

LLM_API_MODULE = "custom_components.openwrt_router.llm_api"


def router(entry_id: str, **options: Any) -> FakeEntry:
    entry = FakeEntry(entry_id, options=options)
    entry.state = ConfigEntryState.LOADED
    entry.runtime_data = SimpleNamespace(coordinator=MagicMock(), api=MagicMock())
    return entry


def switch(entry_id: str, **options: Any) -> FakeEntry:
    entry = router(entry_id, **options)
    entry.data = {"device_kind": "snmp_switch", "host": "192.0.2.50"}
    return entry


def fleet(*entries: FakeEntry) -> Any:
    hass = make_hass(list(entries))
    hass.config_entries.async_entries = MagicMock(
        side_effect=lambda _domain=None: list(hass.entries)
    )
    hass.config_entries.async_loaded_entries = MagicMock(
        side_effect=lambda _domain=None: [
            e for e in hass.entries if e.state is ConfigEntryState.LOADED
        ]
    )
    return hass


class Registrations:
    """Stands in for llm_api: counts registrations and removals."""

    def __init__(self) -> None:
        self.active = 0
        self.calls = 0
        self.control = 0
        self.fail = False

    async def register(self, hass: Any, audit: Any, *, control: bool = False) -> Any:
        if control:
            self.control += 1

            def drop() -> None:
                self.control -= 1

            return drop
        self.calls += 1
        await asyncio.sleep(0)  # a real registration may wait
        if self.fail:
            raise RuntimeError("already registered")
        self.active += 1

        def unregister() -> None:
            self.active -= 1

        return unregister


@pytest.fixture
def regs() -> Any:
    recorder = Registrations()
    with (
        patch.object(llm_setup, "llm_capable", return_value=True),
        patch.object(llm_setup, "_register_api", recorder.register),
        patch.object(llm_setup, "_track_flush", return_value=lambda: None),
    ):
        yield recorder


# --- the fleet switch -------------------------------------------------------------------


def test_fleet_switch_is_off_by_default_and_strict() -> None:
    on = {OPTION_LLM_CONNECTOR_ENABLED: True}
    off = {OPTION_LLM_CONNECTOR_ENABLED: False}
    assert llm_setup.llm_connector_enabled(fleet(router("e1"))) is False
    assert llm_setup.llm_connector_enabled(fleet(router("e1", **on))) is True
    # a new router without the option changes nothing; an explicit off wins
    assert llm_setup.llm_connector_enabled(fleet(router("e1", **on), router("e2")))
    assert not llm_setup.llm_connector_enabled(
        fleet(router("e1", **on), router("e2", **off))
    )
    # a switch entry is no router
    assert llm_setup.llm_connector_enabled(
        fleet(router("e1", **on), switch("s1", **off))
    )
    assert not llm_setup.llm_connector_enabled(fleet(switch("s1", **on)))


# --- the capability gate ----------------------------------------------------------------


def test_capability_gate_matches_the_ha_version() -> None:
    expected = (
        hasattr(llm, "ToolResult")
        and hasattr(llm, "ToolAnnotations")
        and "requires_admin" in getattr(llm.API, "__dataclass_fields__", {})
    )
    try:
        import probatio  # noqa: F401
    except ImportError:
        expected = False
    assert llm_setup.llm_capable() is expected


def test_capability_gate_needs_every_part(monkeypatch) -> None:
    if not llm_setup.llm_capable():
        pytest.skip("HA without the LLM classes: the gate is closed anyway")
    with patch.dict(sys.modules, {"probatio": None}):
        assert llm_setup.llm_capable() is False
    with patch.dict(llm.API.__dataclass_fields__, {}, clear=True):
        assert llm_setup.llm_capable() is False
    monkeypatch.delattr(llm, "ToolAnnotations")
    assert llm_setup.llm_capable() is False


async def test_nothing_is_registered_without_the_capability() -> None:
    hass = fleet(router("e1", **{OPTION_LLM_CONNECTOR_ENABLED: True}))
    sys.modules.pop(LLM_API_MODULE, None)
    with patch.object(llm_setup, "llm_capable", return_value=False):
        await llm_setup.async_setup_llm_connector(hass, hass.entries[0])
        assert await llm_setup.async_apply_llm_option(hass, on=True) is False
    assert LLM_API_MODULE not in sys.modules
    assert llm_setup.diagnostics_summary(hass)["registered"] is False


async def test_old_home_assistant_registers_nothing() -> None:
    if llm_setup.llm_capable():
        pytest.skip("HA has the LLM classes (covered by test_llm_api)")
    hass = fleet(router("e1", **{OPTION_LLM_CONNECTOR_ENABLED: True}))
    sys.modules.pop(LLM_API_MODULE, None)
    await llm_setup.async_setup_llm_connector(hass, hass.entries[0])
    assert llm_setup.diagnostics_summary(hass) == {
        "enabled": True,
        "capable": False,
        "registered": False,
        "calls_this_hour": 0,
        "refused": 0,
        "failed": 0,
        "rate_limited": 0,
        "actions": 0,
        "actions_enabled": False,
        "actions_registered": False,
    }
    assert LLM_API_MODULE not in sys.modules


# --- registration life cycle ------------------------------------------------------------


async def test_option_off_registers_nothing(regs) -> None:
    hass = fleet(router("e1"), router("e2"))
    for entry in hass.entries:
        await llm_setup.async_setup_llm_connector(hass, entry)
    assert regs.calls == 0


async def test_registered_once_and_released_with_the_last_router(regs) -> None:
    on = {OPTION_LLM_CONNECTOR_ENABLED: True}
    hass = fleet(router("e1", **on), router("e2", **on))
    for entry in hass.entries:
        await llm_setup.async_setup_llm_connector(hass, entry)
    assert (regs.calls, regs.active) == (1, 1)
    await llm_setup.async_release_llm_connector(hass, "e1")
    hass.entries[0].state = ConfigEntryState.NOT_LOADED
    assert regs.active == 1  # e2 is still loaded
    await llm_setup.async_release_llm_connector(hass, "e2")
    assert regs.active == 0
    assert llm_setup.diagnostics_summary(hass)["registered"] is False


async def test_a_single_router_registers_during_its_own_setup(regs) -> None:
    """Home Assistant calls the entry loaded only after the setup returned."""
    hass = fleet(router("e1", **{OPTION_LLM_CONNECTOR_ENABLED: True}))
    hass.entries[0].state = ConfigEntryState.SETUP_IN_PROGRESS
    await llm_setup.async_setup_llm_connector(hass, hass.entries[0])
    assert regs.active == 1


async def test_the_option_switches_without_a_reload(regs) -> None:
    hass = fleet(router("e1"))
    await llm_setup.async_setup_llm_connector(hass, hass.entries[0])
    assert regs.active == 0
    assert await llm_setup.async_apply_llm_option(hass, on=True) is True
    assert await llm_setup.async_apply_llm_option(hass, on=True) is True
    assert (regs.calls, regs.active) == (1, 1)
    assert await llm_setup.async_apply_llm_option(hass, on=False) is False
    assert regs.active == 0


async def test_a_failing_registration_never_raises(regs) -> None:
    regs.fail = True
    hass = fleet(router("e1", **{OPTION_LLM_CONNECTOR_ENABLED: True}))
    await llm_setup.async_setup_llm_connector(hass, hass.entries[0])
    assert llm_setup.diagnostics_summary(hass)["registered"] is False
    regs.fail = False
    assert await llm_setup.async_apply_llm_option(hass, on=True) is True


async def test_a_broken_state_never_raises(regs) -> None:
    hass = fleet(router("e1", **{OPTION_LLM_CONNECTOR_ENABLED: True}))
    hass.data[DATA_LLM_CONNECTOR] = "garbage"
    await llm_setup.async_setup_llm_connector(hass, hass.entries[0])
    assert regs.active == 1
    with patch.object(
        llm_setup, "llm_connector_enabled", side_effect=RuntimeError("x")
    ):
        await llm_setup.async_setup_llm_connector(hass, hass.entries[0])
        await llm_setup.async_release_llm_connector(hass, "e1")


# --- diagnostics ------------------------------------------------------------------------


async def test_diagnostics_block_has_flags_and_counters_only(regs) -> None:
    from custom_components.openwrt_router.diagnostics import _llm_connector_summary

    hass = fleet(router("e1", **{OPTION_LLM_CONNECTOR_ENABLED: True}))
    await llm_setup.async_setup_llm_connector(hass, hass.entries[0])
    block = _llm_connector_summary(hass)
    assert block == {
        "enabled": True,
        "capable": True,
        "registered": True,
        "calls_this_hour": 0,
        "refused": 0,
        "failed": 0,
        "rate_limited": 0,
        "actions": 0,
        "actions_enabled": False,
        "actions_registered": False,
    }
    with patch.object(llm_setup, "diagnostics_summary", side_effect=RuntimeError):
        assert _llm_connector_summary(hass) == {"error": True}


# --- the options-flow switch ------------------------------------------------------------


def test_option_field_only_when_the_gate_passes() -> None:
    hass = fleet(router("e1"))
    with patch.object(llm_setup, "llm_capable", return_value=False):
        assert config_flow._llm_connector_option_fields(hass, {}) == {}
    with patch.object(llm_setup, "llm_capable", return_value=True):
        [(key, _type), (acts, _bool)] = config_flow._llm_connector_option_fields(
            hass, {}
        ).items()
        assert str(key) == OPTION_LLM_CONNECTOR_ENABLED and key.default() is False
        assert str(acts) == OPTION_LLM_ACTIONS_ENABLED and acts.default() is False
        on = fleet(router("e1", **{OPTION_LLM_CONNECTOR_ENABLED: True}))
        [(key, _type), (acts, _bool)] = config_flow._llm_connector_option_fields(
            on, {}
        ).items()
        assert key.default() is True


def test_option_is_written_through_to_every_router() -> None:
    hass = fleet(
        router("e1"),
        router("e2"),
        router("e3", **{OPTION_LLM_CONNECTOR_ENABLED: True}),
        switch("s1"),
    )
    hass.config_entries.async_update_entry = MagicMock()
    config_flow._write_llm_connector_through(
        hass, hass.entries[0], {OPTION_LLM_CONNECTOR_ENABLED: True}
    )
    updated = {
        c.args[0].entry_id: c.kwargs["options"]
        for c in hass.config_entries.async_update_entry.call_args_list
    }
    assert updated == {"e2": {OPTION_LLM_CONNECTOR_ENABLED: True}}
    hass.config_entries.async_update_entry.reset_mock()
    config_flow._write_llm_connector_through(
        hass, hass.entries[0], {OPTION_LLM_CONNECTOR_ENABLED: False}
    )
    # e2 has no option, which already means off; only e3 changes
    assert [
        c.args[0].entry_id
        for c in hass.config_entries.async_update_entry.call_args_list
    ] == ["e3"]


async def test_options_flow_saves_and_applies_the_switch() -> None:
    hass = fleet(router("e1"), router("e2"))
    hass.config_entries.async_update_entry = MagicMock()
    flow = config_flow.OpenWrtOptionsFlow()
    flow.hass = hass
    flow.context = {}
    with (
        patch.object(
            config_flow.OpenWrtOptionsFlow, "config_entry", new_callable=PropertyMock
        ) as mock_entry,
        patch.object(config_flow, "async_update_topology_panel_access", AsyncMock()),
        patch.object(
            llm_setup, "async_apply_llm_option", AsyncMock(return_value=True)
        ) as apply,
    ):
        mock_entry.return_value = hass.entries[0]
        result = await flow.async_step_init({OPTION_LLM_CONNECTOR_ENABLED: True})
    assert result["data"][OPTION_LLM_CONNECTOR_ENABLED] is True
    apply.assert_awaited_once_with(hass, on=True, actions=False)
    [call] = hass.config_entries.async_update_entry.call_args_list
    assert call.args[0].entry_id == "e2"


@pytest.mark.parametrize(
    "name", ["strings.json", "translations/en.json", "translations/de.json"]
)
def test_option_translations_exist(name) -> None:
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent / "custom_components/openwrt_router"
    init = flat_texts(
        json.loads((root / name).read_text(encoding="utf-8"))["options"]["step"]["init"]
    )
    assert init["data"][OPTION_LLM_CONNECTOR_ENABLED]
    text = init["data_description"][OPTION_LLM_CONNECTOR_ENABLED]
    assert ("Anbieter" if "de." in name else "provider") in text
    page = root.parent.parent / "docs/router-options.md"
    assert "/api/mcp/openwrt_router" in page.read_text(encoding="utf-8")


async def test_actions_need_both_switches_and_go_with_the_connector(regs) -> None:
    acts = {OPTION_LLM_ACTIONS_ENABLED: True}
    hass = fleet(router("e1", **acts))
    await llm_setup.async_setup_llm_connector(hass, hass.entries[0])
    assert (regs.active, regs.control) == (0, 0)
    await llm_setup.async_apply_llm_option(hass, on=True, actions=True)
    await llm_setup.async_apply_llm_option(hass, on=True, actions=True)
    assert (regs.active, regs.control) == (1, 1)
    assert llm_setup.diagnostics_summary(hass)["actions_registered"] is True
    await llm_setup.async_apply_llm_option(hass, on=True, actions=False)
    assert (regs.calls, regs.active, regs.control) == (1, 1, 0)
    await llm_setup.async_apply_llm_option(hass, on=True, actions=True)
    await llm_setup.async_apply_llm_option(hass, on=False, actions=True)
    assert (regs.active, regs.control) == (0, 0)


# --- the __init__ wrapper ---------------------------------------------------------------


async def test_the_entry_wrapper_never_fails_a_router() -> None:
    import custom_components.openwrt_router as integration

    hass = fleet(router("e1"))
    entry = hass.entries[0]
    with (
        patch.object(
            integration, "_async_setup_entry_follow", AsyncMock(return_value=True)
        ),
        patch.object(
            integration, "_async_unload_entry_follow", AsyncMock(return_value=True)
        ),
        patch.object(
            llm_setup, "async_setup_llm_connector", AsyncMock(side_effect=RuntimeError)
        ),
        patch.object(
            llm_setup,
            "async_release_llm_connector",
            AsyncMock(side_effect=RuntimeError),
        ),
    ):
        assert await integration.async_setup_entry(hass, entry) is True
        assert await integration.async_unload_entry(hass, entry) is True
    with (
        patch.object(
            integration, "_async_setup_entry_follow", AsyncMock(return_value=False)
        ),
        patch.object(llm_setup, "async_setup_llm_connector", AsyncMock()) as setup,
    ):
        assert await integration.async_setup_entry(hass, entry) is False
        setup.assert_not_awaited()


# --- review P3-14: one registration even when two routers start at once ---------------------


class NoLock:
    """Stands in for the lock: shows the test fails without it."""

    async def __aenter__(self) -> None:
        return None

    async def __aexit__(self, *_exc: object) -> bool:
        return False


async def _start_all_at_once(hass: Any) -> None:
    await asyncio.gather(
        *(llm_setup.async_setup_llm_connector(hass, e) for e in hass.entries),
        llm_setup.async_apply_llm_option(hass, on=True),
    )


async def test_parallel_syncs_register_once(regs) -> None:
    on = {OPTION_LLM_CONNECTOR_ENABLED: True}
    hass = fleet(router("e1", **on), router("e2", **on))
    await _start_all_at_once(hass)
    assert (regs.calls, regs.active) == (1, 1)
    # the same start without the lock registers more than once (the test
    # registration waits a loop turn, as a real one may)
    regs.calls = regs.active = 0
    unlocked = fleet(router("e1", **on), router("e2", **on))
    unlocked.data[DATA_LLM_CONNECTOR] = llm_setup._Connector(lock=NoLock())
    await _start_all_at_once(unlocked)
    assert regs.calls > 1


# --- review P2-4: Home Assistant stops -------------------------------------------------------


async def test_ha_stop_writes_the_open_hour(regs) -> None:
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    from custom_components.openwrt_router import llm_audit

    hass = fleet(router("e1", **{OPTION_LLM_CONNECTOR_ENABLED: True}))
    await llm_setup.async_setup_llm_connector(hass, hass.entries[0])
    [listen] = [
        c
        for c in hass.bus.async_listen.call_args_list
        if c.args[0] == EVENT_HOMEASSISTANT_STOP
    ]
    with patch.object(llm_audit.LlmAudit, "flush_open") as flush:
        listen.args[1](SimpleNamespace())
    flush.assert_called_once_with()
    remover = hass.bus.async_listen.return_value
    remover.assert_not_called()
    await llm_setup.async_apply_llm_option(hass, on=False)
    remover.assert_called_once_with()


# --- review P1-2: /api/mcp serving this API next to tools that switch ------------------------

MCP_ON_ALL = {"all_llm_apis": True, "llm_hass_api": [], "read_only": False}


def with_mcp(hass: Any, *data: dict[str, Any], disabled: bool = False) -> Any:
    mcp = [
        SimpleNamespace(
            entry_id=f"m{i}",
            domain="mcp_server",
            data=d,
            disabled_by="user" if disabled else None,
        )
        for i, d in enumerate(data)
    ]
    hass.config_entries.async_entries = MagicMock(
        side_effect=lambda domain=None: list(
            mcp if domain == "mcp_server" else hass.entries
        )
    )
    return hass


@pytest.mark.parametrize(
    ("data", "exposed"),
    [
        (MCP_ON_ALL, True),
        ({**MCP_ON_ALL, "read_only": True}, False),
        (
            {
                "all_llm_apis": False,
                "llm_hass_api": ["assist", "openwrt_router"],
                "read_only": False,
            },
            True,
        ),
        (
            {
                "all_llm_apis": False,
                "llm_hass_api": ["openwrt_router"],
                "read_only": False,
            },
            False,
        ),
        (
            {"all_llm_apis": False, "llm_hass_api": ["assist"], "read_only": False},
            False,
        ),
        ({"all_llm_apis": True}, True),  # no read_only key: counts as off
        ({"llm_hass_api": ["assist", "openwrt_router"]}, True),
        ({}, False),
    ],
)
def test_mcp_exposure_is_read_from_the_mcp_server_entries(data, exposed) -> None:
    hass = with_mcp(fleet(router("e1")), data)
    assert llm_setup.mcp_exposes_other_tools(hass) is exposed


def test_mcp_exposure_ignores_disabled_entries_and_errors() -> None:
    hass = with_mcp(fleet(router("e1")), MCP_ON_ALL, disabled=True)
    assert llm_setup.mcp_exposes_other_tools(hass) is False
    hass.config_entries.async_entries = MagicMock(side_effect=RuntimeError)
    assert llm_setup.mcp_exposes_other_tools(hass) is False
    hass.config_entries.async_entries = MagicMock(return_value=[SimpleNamespace()])
    assert llm_setup.mcp_exposes_other_tools(hass) is False


async def test_a_repair_issue_while_mcp_serves_all_apis(regs, caplog) -> None:
    from homeassistant.helpers import issue_registry as ir

    from custom_components.openwrt_router import issues

    on = {OPTION_LLM_CONNECTOR_ENABLED: True}
    hass = with_mcp(fleet(router("e1", **on), router("e2", **on)), MCP_ON_ALL)
    with (
        patch.object(issues, "async_raise_issue") as raise_issue,
        patch.object(issues, "async_clear_issue") as clear_issue,
    ):
        for entry in hass.entries:
            await llm_setup.async_setup_llm_connector(hass, entry)
        raise_issue.assert_called_with(
            hass,
            llm_setup.ISSUE_MCP_EXPOSURE,
            llm_setup.ISSUE_MCP_EXPOSURE,
            ir.IssueSeverity.WARNING,
            {},
        )
        warnings = [r for r in caplog.records if "all LLM APIs" in r.getMessage()]
        assert len(warnings) == 1  # once, not per router
        # the user switches the MCP Server to read only
        hass.config_entries.async_entries.side_effect = lambda domain=None: (
            [SimpleNamespace(data={**MCP_ON_ALL, "read_only": True}, disabled_by=None)]
            if domain == "mcp_server"
            else list(hass.entries)
        )
        await llm_setup.async_apply_llm_option(hass, on=True)
        clear_issue.assert_called_with(hass, llm_setup.ISSUE_MCP_EXPOSURE)
        raise_issue.reset_mock()
        clear_issue.reset_mock()
        # the connector goes off: the issue goes as well
        hass.config_entries.async_entries.side_effect = lambda domain=None: (
            [SimpleNamespace(data=MCP_ON_ALL, disabled_by=None)]
            if domain == "mcp_server"
            else list(hass.entries)
        )
        await llm_setup.async_apply_llm_option(hass, on=False)
        raise_issue.assert_not_called()
        clear_issue.assert_called_with(hass, llm_setup.ISSUE_MCP_EXPOSURE)


async def test_a_failing_issue_registry_never_stops_the_connector(regs) -> None:
    from custom_components.openwrt_router import issues

    hass = with_mcp(
        fleet(router("e1", **{OPTION_LLM_CONNECTOR_ENABLED: True})), MCP_ON_ALL
    )
    with patch.object(issues, "async_raise_issue", side_effect=RuntimeError):
        assert await llm_setup.async_apply_llm_option(hass, on=True) is True
    assert regs.active == 1


@pytest.mark.parametrize(
    "name", ["strings.json", "translations/en.json", "translations/de.json"]
)
def test_the_issue_is_translated(name) -> None:
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent / "custom_components/openwrt_router"
    issue = json.loads((root / name).read_text(encoding="utf-8"))["issues"][
        llm_setup.ISSUE_MCP_EXPOSURE
    ]
    assert issue["title"]
    assert "/api/mcp/openwrt_router" in issue["description"]


# --- last round: MCP Server entries that change later -------------------------------------


async def test_the_issue_follows_changes_of_mcp_server_entries(regs) -> None:
    from homeassistant.config_entries import (
        SIGNAL_CONFIG_ENTRY_CHANGED,
        ConfigEntryChange,
    )

    from custom_components.openwrt_router import issues

    receivers: list[tuple[Any, Any]] = []
    remove = MagicMock()

    def connect(_hass: Any, signal: Any, target: Any) -> Any:
        receivers.append((signal, target))
        return remove

    mcp_data = {"all_llm_apis": False, "llm_hass_api": ["assist"], "read_only": False}
    hass = with_mcp(
        fleet(router("e1", **{OPTION_LLM_CONNECTOR_ENABLED: True})), mcp_data
    )
    with (
        patch.object(llm_setup, "async_dispatcher_connect", connect),
        patch.object(issues, "async_raise_issue") as raise_issue,
        patch.object(issues, "async_clear_issue") as clear_issue,
    ):
        assert await llm_setup.async_apply_llm_option(hass, on=True) is True
        raise_issue.assert_not_called()
        [(signal, receiver)] = receivers
        assert signal == SIGNAL_CONFIG_ENTRY_CHANGED
        assert getattr(receiver, "_hass_callback", False) is True  # @callback
        # the MCP Server entry is changed to serve all APIs: the issue appears
        mcp_data["all_llm_apis"] = True
        receiver(ConfigEntryChange.UPDATED, SimpleNamespace(domain="mcp_server"))
        raise_issue.assert_called_once()
        # changes of other domains are ignored
        receiver(ConfigEntryChange.UPDATED, SimpleNamespace(domain="openwrt_router"))
        assert raise_issue.call_count == 1
        # back to read only: the issue goes
        clear_issue.reset_mock()
        mcp_data["read_only"] = True
        receiver(ConfigEntryChange.UPDATED, SimpleNamespace(domain="mcp_server"))
        clear_issue.assert_called_once_with(hass, llm_setup.ISSUE_MCP_EXPOSURE)
        remove.assert_not_called()
        await llm_setup.async_apply_llm_option(hass, on=False)
        remove.assert_called_once_with()


# --- last round: the unload wrapper ---------------------------------------------------------


async def test_the_unload_wrapper_releases_first_and_offers_again() -> None:
    import custom_components.openwrt_router as integration

    hass = fleet(router("e1"))
    entry = hass.entries[0]
    order: list[str] = []
    outcome: dict[str, Any] = {"result": True}

    async def inner(_hass: Any, _entry: Any) -> bool:
        order.append("unload")
        if isinstance(outcome["result"], Exception):
            raise outcome["result"]
        return outcome["result"]

    async def release(_hass: Any, _entry_id: str) -> bool:
        order.append("release")
        return False

    with (
        patch.object(integration, "_async_unload_entry_follow", inner),
        patch.object(llm_setup, "async_release_llm_connector", release),
        patch.object(llm_setup, "async_setup_llm_connector", AsyncMock()) as offer,
    ):
        assert await integration.async_unload_entry(hass, entry) is True
        assert order == ["release", "unload"]
        offer.assert_not_awaited()
        outcome["result"] = False
        assert await integration.async_unload_entry(hass, entry) is False
        offer.assert_awaited_once_with(hass, entry)
        outcome["result"] = RuntimeError("unload broke")
        with pytest.raises(RuntimeError, match="unload broke"):
            await integration.async_unload_entry(hass, entry)
        assert offer.await_count == 2
