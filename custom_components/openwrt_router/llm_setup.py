"""LLM connector v1: fleet switch, capability gate and registration.

ONE fleet-wide switch (``llm_connector_enabled``), off by default: on when
at least one router entry says True and none says False (the options flow
writes the value through to every router entry, so they agree; a router
added later without the option changes nothing). The API id is fixed
(``openwrt_router``, one API for the fleet, never one per entry).

Registered only when the switch is on, at least one router entry is loaded
and Home Assistant passes the capability gate (:func:`llm_capable`:
``llm.ToolResult``, ``llm.ToolAnnotations``, ``llm.API.requires_admin`` and
probatio, i.e. HA >= 2026.11). ``llm_api.py`` is imported only after the
gate. A second switch (``llm_actions_enabled``, off by default, same rule)
registers a second API ``openwrt_router_control`` with the actions of
``llm_actions``, only while the first one is registered. Removed when the switch goes off or the last router entry unloads.
The state lives in ``hass.data[DATA_LLM_CONNECTOR]`` and every change runs
under its lock, so routers starting at once never register twice. Nothing
here ever raises to the caller.

While the API is registered, every sync reads the MCP Server entries
(``mcp_server``, read only): one that serves all LLM APIs (or this one next
to another) without "read only" puts these tools next to tools that switch
devices on ``/api/mcp``. That raises a repair issue (warning, not fixable)
and one log warning; the issue goes when that is fixed or the connector
goes off.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import (
    DATA_LLM_CONNECTOR,
    DOMAIN,
    LLM_API_ID,
    LLM_CONTROL_API_ID,
    OPTION_LLM_ACTIONS_ENABLED,
    OPTION_LLM_CONNECTOR_ENABLED,
    is_switch_entry,
)

_LOGGER = logging.getLogger(__name__)

# the hourly usage summary is written by this tick once its hour is over
FLUSH_INTERVAL: Final = timedelta(minutes=5)
_DIAGNOSTIC_COUNTERS: Final = (
    "calls_this_hour",
    "refused",
    "failed",
    "rate_limited",
    "actions",
)
ISSUE_MCP_EXPOSURE: Final = "llm_connector_mcp_exposure"
# keys of the MCP Server entries (homeassistant/components/mcp_server/const.py)
_MCP_DOMAIN: Final = "mcp_server"
_MCP_ALL_APIS: Final = "all_llm_apis"
_MCP_APIS: Final = "llm_hass_api"
_MCP_READ_ONLY: Final = "read_only"


@dataclass
class _Connector:
    """What is registered right now (None: nothing)."""

    unregister: Callable[[], None] | None = None
    unregister_control: Callable[[], None] | None = None
    audit: Any = None
    cancel_flush: Callable[[], None] | None = None
    cancel_stop: Callable[[], None] | None = None
    cancel_entries: Callable[[], None] | None = None
    mcp_warned: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


def llm_capable() -> bool:
    """True if Home Assistant has what the connector needs (>= 2026.11)."""
    try:
        from homeassistant.helpers import llm

        if not (hasattr(llm, "ToolResult") and hasattr(llm, "ToolAnnotations")):
            return False
        if "requires_admin" not in getattr(llm.API, "__dataclass_fields__", {}):
            return False
        import probatio  # noqa: F401 - only its presence counts
    except Exception:  # noqa: BLE001 - anything missing closes the gate
        return False
    return True


def _router_entries(hass: HomeAssistant, *, loaded: bool) -> list[Any]:
    entries = (
        hass.config_entries.async_loaded_entries(DOMAIN)
        if loaded
        else hass.config_entries.async_entries(DOMAIN)
    )
    return [e for e in entries or [] if not is_switch_entry(e)]


def llm_connector_enabled(hass: HomeAssistant) -> bool:
    """The fleet switch: any router entry True and none explicitly False."""
    return _fleet_switch(hass, OPTION_LLM_CONNECTOR_ENABLED)


def llm_actions_enabled(hass: HomeAssistant) -> bool:
    """The second fleet switch; it counts only while the first one is on."""
    return _fleet_switch(hass, OPTION_LLM_ACTIONS_ENABLED)


def _fleet_switch(hass: HomeAssistant, option: str) -> bool:
    values = [
        options.get(option)
        for entry in _router_entries(hass, loaded=False)
        if isinstance(options := getattr(entry, "options", None), Mapping)
    ]
    return True in values and False not in values


def _state(hass: HomeAssistant) -> _Connector:
    state = hass.data.get(DATA_LLM_CONNECTOR)
    if not isinstance(state, _Connector):
        state = hass.data[DATA_LLM_CONNECTOR] = _Connector()
    return state


async def _register_api(
    hass: HomeAssistant, audit: Any, *, control: bool = False
) -> Callable[[], None]:
    """Import the adapter (after the gate) and register one of the two APIs."""
    from . import llm_api

    return llm_api.async_register(hass, audit, control=control)


def _track_flush(hass: HomeAssistant, audit: Any) -> Callable[[], None]:
    """The periodic tick that writes finished hours of the usage summary."""
    from homeassistant.helpers.event import async_track_time_interval

    @callback
    def _flush(_now: datetime) -> None:
        audit.flush()

    return async_track_time_interval(hass, _flush, FLUSH_INTERVAL)


def _track_stop(hass: HomeAssistant, audit: Any) -> Callable[[], None]:
    """Home Assistant stops: write the running hour as well (the core's
    store writes it with Home Assistant's final write)."""
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    @callback
    def _on_stop(_event: Any) -> None:
        audit.flush_open()

    return hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, _on_stop)


def _track_mcp_entries(hass: HomeAssistant, state: _Connector) -> Callable[[], None]:
    """An MCP Server entry is added, changed or removed: check the issue again."""
    from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED

    @callback
    def _on_entry_changed(_change: Any, entry: Any) -> None:
        if getattr(entry, "domain", None) == _MCP_DOMAIN:
            _sync_mcp_issue(hass, state)

    return async_dispatcher_connect(
        hass, SIGNAL_CONFIG_ENTRY_CHANGED, _on_entry_changed
    )


def mcp_exposes_other_tools(hass: HomeAssistant) -> bool:
    """True if an enabled MCP Server entry serves this API next to others
    without "read only". Unknown keys or no MCP Server: False; never raises."""
    try:
        entries = hass.config_entries.async_entries(_MCP_DOMAIN)
        if not isinstance(entries, list):
            return False
        return any(_mcp_entry_exposes(entry) for entry in entries)
    except Exception as err:  # noqa: BLE001 - only a hint
        _LOGGER.debug("LLM connector: MCP Server not read (%s)", type(err).__name__)
        return False


def _mcp_entry_exposes(entry: Any) -> bool:
    data = getattr(entry, "data", None)
    if getattr(entry, "disabled_by", None) or not isinstance(data, Mapping):
        return False
    if data.get(_MCP_READ_ONLY) is True:
        return False  # a missing key counts as off: the riskier reading
    if data.get(_MCP_ALL_APIS) is True:
        return True
    apis = data.get(_MCP_APIS)
    if not isinstance(apis, list):
        return False
    ours = {LLM_API_ID, LLM_CONTROL_API_ID}
    served = set(map(str, apis))
    return bool(served & ours) and bool(served - ours)


def _sync_mcp_issue(hass: HomeAssistant, state: _Connector) -> None:
    """Raise or clear the repair issue about /api/mcp; never raises."""
    try:
        from homeassistant.helpers import issue_registry as ir

        from . import issues

        if state.unregister is not None and mcp_exposes_other_tools(hass):
            issues.async_raise_issue(
                hass,
                ISSUE_MCP_EXPOSURE,
                ISSUE_MCP_EXPOSURE,
                ir.IssueSeverity.WARNING,
                {},
            )
            if not state.mcp_warned:
                _LOGGER.warning(
                    "LLM connector: an MCP Server entry serves all LLM APIs without "
                    "read only; use /api/mcp/openwrt_router or make it read only"
                )
            state.mcp_warned = True
            return
        state.mcp_warned = False
        issues.async_clear_issue(hass, ISSUE_MCP_EXPOSURE)
    except Exception as err:  # noqa: BLE001 - only a hint
        _LOGGER.debug("LLM connector: MCP issue not updated (%s)", type(err).__name__)


async def _async_sync(
    hass: HomeAssistant,
    *,
    on: bool | None = None,
    actions: bool | None = None,
    leaving: str | None = None,
    arriving: Any = None,
) -> bool:
    """Register or remove both APIs so they match the switches; never raises."""
    try:
        state = _state(hass)
        async with state.lock:
            wanted = llm_connector_enabled(hass) if on is None else on
            routers = [
                e
                for e in _router_entries(hass, loaded=True)
                if getattr(e, "entry_id", None) != leaving
            ]
            # Home Assistant marks an entry as loaded only after its setup returned.
            if arriving is not None and not is_switch_entry(arriving):
                routers.append(arriving)
            if wanted and routers and llm_capable():
                if state.unregister is None:
                    await _async_register(hass, state)
            elif state.unregister is not None:
                _unregister(state)
            await _async_sync_control(
                hass, state, llm_actions_enabled(hass) if actions is None else actions
            )
            _sync_mcp_issue(hass, state)
            return state.unregister is not None
    except Exception as err:  # noqa: BLE001 - the routers work without it
        _LOGGER.warning("LLM connector not updated (%s)", type(err).__name__)
        return False


async def _async_register(hass: HomeAssistant, state: _Connector) -> None:
    from .llm_audit import LlmAudit

    audit = LlmAudit(hass)
    await audit.async_bind()
    try:
        unregister = await _register_api(hass, audit)
    except Exception as err:  # noqa: BLE001 - e.g. the id is taken
        _LOGGER.warning("LLM connector not registered (%s)", type(err).__name__)
        audit.close()
        return
    state.unregister, state.audit = unregister, audit
    try:
        state.cancel_flush = _track_flush(hass, audit)
    except Exception as err:  # noqa: BLE001 - summaries then wait for a call
        _LOGGER.debug("LLM connector: no flush tick (%s)", type(err).__name__)
    try:
        state.cancel_stop = _track_stop(hass, audit)
    except Exception as err:  # noqa: BLE001 - the hour is then written on unload
        _LOGGER.debug("LLM connector: no stop listener (%s)", type(err).__name__)
    try:
        state.cancel_entries = _track_mcp_entries(hass, state)
    except Exception as err:  # noqa: BLE001 - the issue is then checked on sync
        _LOGGER.debug("LLM connector: MCP entries not watched (%s)", type(err).__name__)
    _LOGGER.info("LLM connector registered (read only, admins only)")


async def _async_sync_control(
    hass: HomeAssistant, state: _Connector, wanted: bool
) -> None:
    """The API with the actions: only next to the reading one."""
    if wanted and state.unregister is not None:
        if state.unregister_control is not None:
            return
        try:
            state.unregister_control = await _register_api(
                hass, state.audit, control=True
            )
        except Exception as err:  # noqa: BLE001 - reading works without it
            _LOGGER.warning("LLM actions not registered (%s)", type(err).__name__)
            return
        _LOGGER.info("LLM actions registered (admins only)")
    elif state.unregister_control is not None:
        _drop_control(state)


def _drop_control(state: _Connector) -> None:
    remove, state.unregister_control = state.unregister_control, None
    if remove is not None:
        with contextlib.suppress(Exception):  # gone already
            remove()
        _LOGGER.info("LLM actions removed")


def _unregister(state: _Connector) -> None:
    _drop_control(state)
    for remove in (
        state.cancel_entries,
        state.cancel_flush,
        state.cancel_stop,
        state.unregister,
    ):
        if remove is not None:
            with contextlib.suppress(Exception):  # gone already
                remove()
    if state.audit is not None:
        with contextlib.suppress(Exception):
            state.audit.close()
    state.unregister = state.audit = state.cancel_flush = state.cancel_stop = None
    state.cancel_entries = None
    _LOGGER.info("LLM connector removed")


async def async_setup_llm_connector(hass: HomeAssistant, entry: Any) -> bool:
    """A router entry finished its setup: register if the switch is on."""
    return await _async_sync(hass, arriving=entry)


async def async_release_llm_connector(hass: HomeAssistant, entry_id: str) -> bool:
    """A router entry unloads: remove the API with the last router."""
    return await _async_sync(hass, leaving=entry_id)


async def async_apply_llm_option(
    hass: HomeAssistant, *, on: bool, actions: bool = False
) -> bool:
    """The options flow saved the switches: apply them now (no reload)."""
    return await _async_sync(hass, on=on, actions=actions)


def diagnostics_summary(hass: HomeAssistant) -> dict[str, Any]:
    """Flags and counters only (no user, no tool argument, no router id)."""
    state = hass.data.get(DATA_LLM_CONNECTOR)
    registered = isinstance(state, _Connector) and state.unregister is not None
    counters = dict.fromkeys(_DIAGNOSTIC_COUNTERS, 0)
    if registered and state.audit is not None:
        summary = state.audit.summary()
        counters.update({k: int(summary.get(k, 0)) for k in _DIAGNOSTIC_COUNTERS})
    return {
        "enabled": llm_connector_enabled(hass),
        "capable": llm_capable(),
        "registered": registered,
        "actions_enabled": llm_actions_enabled(hass),
        "actions_registered": registered and state.unregister_control is not None,
        **counters,
    }


__all__ = [
    "async_apply_llm_option",
    "async_release_llm_connector",
    "async_setup_llm_connector",
    "diagnostics_summary",
    "llm_actions_enabled",
    "llm_capable",
    "llm_connector_enabled",
    "mcp_exposes_other_tools",
]
