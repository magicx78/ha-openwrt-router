"""LLM connector: the actions (second API, own switch, off by default).

Developer document: ``docs/llm-connector.md``. Offered only by the API
``openwrt_router_control``; the API ``openwrt_router`` never sees them.

Nothing here talks to a router itself. An action takes the way a person
takes: the switch or button entity of the router (so the same lock, the same
guard for mesh and uplink, the same audit entry with the user's id), or the
running module (Configuration Manager, network diagnostics, device records,
wake signal) with the user as actor. What a module refuses stays refused.

An action that cuts connections has a ``confirm`` parameter. Without it the
tool changes nothing and answers with the effect. That is a brake for a
hasty model, not a proof that a person agreed.

Never offered: restoring or deleting a backup, OpenWrt updates, releases of
Self-Healing, internet pause, passwords, options of the integration.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from typing import Any, Final

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er

from . import llm_output as out
from . import llm_tools as base
from .const import (
    DOMAIN,
    NON_AP_RADIO_MODES,
    RADIO_KEY_BAND,
    RADIO_KEY_ENABLED,
    RADIO_KEY_IFNAME,
    RADIO_KEY_SSID,
    RADIO_KEY_UCI_SECTION,
    SUFFIX_CHECK_UPDATES,
    SUFFIX_REBOOT,
    SUFFIX_RELOAD_WIFI,
)
from .core_errors import ConfigApiError
from .llm_audit import RESULT_ASKED
from .llm_tools import Param, ToolContext, ToolError, ToolSpec
from .wifi_clients import clients_of_radio, kernel_ifname, mode_of

ERROR_UNKNOWN_DEVICE: Final = "unknown_device"
ERROR_UNKNOWN_NETWORK: Final = "unknown_network"
ERROR_UNKNOWN_SERVICE: Final = "unknown_service"
# the module is off or the entity is disabled or unavailable
ERROR_NOT_AVAILABLE: Final = "not_available"
ERROR_REFUSED: Final = "action_refused"
ERROR_FAILED: Final = "action_failed"

RESULT_DONE: Final = "done"
_MAX_PACKAGES: Final = 40


# --- shared -------------------------------------------------------------------------------


def _router(hass: HomeAssistant, wanted: str, ctx: ToolContext) -> tuple[Any, Any]:
    """(router, answer) with the router noted for the audit."""
    routers, gaps = base._fleet(hass)
    router = base._find_router(routers, wanted)
    ctx.trace["router_id"] = router.router_id
    return router, base._Answer(gaps=gaps)


def _result(
    item: dict[str, Any], answer: Any, routers: list[Any], ctx: ToolContext
) -> dict[str, Any]:
    ctx.trace.setdefault("result", RESULT_DONE)
    return base._finish([{"result": ctx.trace["result"], **item}], answer, routers, ctx)


def _ask(
    effect: str, item: dict[str, Any], answer: Any, router: Any, ctx: ToolContext
) -> dict[str, Any]:
    """Nothing was done: the effect, for the user to agree to."""
    ctx.trace["result"] = RESULT_ASKED
    return _result(
        {**item, "effect": effect, "to_proceed": "repeat the call with confirm='yes'"},
        answer,
        [router],
        ctx,
    )


def _raise(err: HomeAssistantError) -> None:
    """A refusal or failure as a fixed code; never the text of the error."""
    if isinstance(err, ConfigApiError):
        reason = err.details.get("reason") or getattr(err, "reason", None) or err.code
        raise ToolError(ERROR_REFUSED, str(reason)) from err
    code = ERROR_REFUSED if isinstance(err, ServiceValidationError) else ERROR_FAILED
    raise ToolError(code, getattr(err, "translation_key", None)) from err


async def _use_entity(
    hass: HomeAssistant,
    ctx: ToolContext,
    platform: str,
    service: str,
    unique_ids: list[str],
) -> None:
    """Switch or press the router's own entity as the user of this call."""
    registry = er.async_get(hass)
    for unique_id in unique_ids:
        entity_id = registry.async_get_entity_id(platform, DOMAIN, unique_id)
        state = hass.states.get(entity_id) if entity_id else None
        # Home Assistant skips an unavailable entity without an error.
        if state is not None and state.state != STATE_UNAVAILABLE:
            break
    else:
        raise ToolError(ERROR_NOT_AVAILABLE, "entity_not_available")
    try:
        await hass.services.async_call(
            platform,
            service,
            {"entity_id": entity_id},
            blocking=True,
            context=Context(user_id=ctx.user_id),
        )
    except HomeAssistantError as err:
        _raise(err)


async def _actor(hass: HomeAssistant, ctx: ToolContext) -> Any:
    from .core_models import async_actor_from_context

    return await async_actor_from_context(hass, Context(user_id=ctx.user_id))


def _networks(router: Any) -> list[Mapping[str, Any]]:
    radios = getattr(router.data, "wifi_radios", None) or []
    return [r for r in radios if isinstance(r, Mapping)]


def _network_id(radio: Mapping[str, Any]) -> str | None:
    return base._code(radio.get(RADIO_KEY_UCI_SECTION) or radio.get(RADIO_KEY_IFNAME))


def _find_network(router: Any, wanted: str) -> Mapping[str, Any]:
    for radio in _networks(router):
        if wanted in (_network_id(radio), radio.get(RADIO_KEY_IFNAME)):
            return radio
    raise ToolError(ERROR_UNKNOWN_NETWORK)


def _clients_on(router: Any, radio: Mapping[str, Any]) -> int | None:
    """Devices on this network; None if the poll data cannot tell."""
    if router.data is None:
        return None
    if mode_of(radio, router.data.ap_interfaces) in NON_AP_RADIO_MODES:
        return 0  # an uplink or mesh link serves no clients of its own
    clients = clients_of_radio(router.data, radio)
    if radio.get(RADIO_KEY_ENABLED) is not False and (
        any(not c.get("ssid") for c in base._clients(router.data))
    ):
        return None  # a device without a network name may be on this one
    return None if clients is None else len(clients)


def _network_item(router: Any, radio: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "network": _network_id(radio),
        "interface": base._code(kernel_ifname(radio) or None),
        "band": base._code(radio.get(RADIO_KEY_BAND)),
        "enabled": base._flag(radio.get(RADIO_KEY_ENABLED)),
        "clients": _clients_on(router, radio),
        "untrusted": out.untrusted(ssid=radio.get(RADIO_KEY_SSID)),
    }


def _find_mac(hass: HomeAssistant, wanted: str, ctx: ToolContext) -> tuple[Any, list]:
    """The device behind a ``device_ref`` of an earlier answer."""
    key = base._key(ctx)
    routers, _gaps = base._fleet(hass)
    for mac, device in base._devices(routers).items():
        if out.device_ref(mac, key) == wanted:
            return device, routers
    raise ToolError(ERROR_UNKNOWN_DEVICE)


# --- what can be controlled ----------------------------------------------------------------


async def router_controls(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """Networks (also those switched off) and services of one router."""
    router, answer = _router(hass, args["router"], ctx)
    base._mark_offline([router], answer)
    if router.data is None:
        answer.gaps.add("router_data_missing")
    item = {
        "router_id": router.router_id,
        "online": router.online,
        "networks": [_network_item(router, r) for r in _networks(router)],
        "services": base._services(router.data),
        "untrusted": out.untrusted(name=getattr(router.entry, "title", None)),
    }
    return base._finish([item], answer, [router], ctx)


# --- actions without an interruption --------------------------------------------------------


async def refresh_routers(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """Poll one router or all of them now."""
    if args["router"] is None:
        routers, gaps = base._fleet(hass)
        answer = base._Answer(gaps=gaps)
    else:
        router, answer = _router(hass, args["router"], ctx)
        routers = [router]
    before = {r.router_id: getattr(r.data, "last_seen", None) for r in routers}
    # Not async_request_refresh: within its cooldown that returns at once, with
    # the old data. The action limit keeps the number of polls small.
    await asyncio.gather(*(r.coordinator.async_refresh() for r in routers))
    wanted = {r.router_id for r in routers}
    fresh = [r for r in base._fleet(hass)[0] if r.router_id in wanted]
    base._mark_offline(fresh, answer)
    ctx.trace["result"] = RESULT_DONE
    items = [
        {
            "router_id": r.router_id,
            "online": r.online,
            "polled_at": out.iso_time(getattr(r.data, "last_seen", None), ctx.tz),
            # False: the router did not answer, the data is the old one
            "new_data": getattr(r.data, "last_seen", None) != before[r.router_id],
        }
        for r in fresh
    ]
    return base._finish(items, answer, fresh, ctx, {"result": RESULT_DONE})


async def run_network_test(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """The manual run of the network diagnostics, from Home Assistant."""
    from .diag_runtime import async_get_net_diagnostics

    routers, gaps = base._fleet(hass)
    diag = async_get_net_diagnostics(hass)
    if diag is None or not (diag.enabled and diag.active):
        raise ToolError(ERROR_NOT_AVAILABLE, "diagnostics_off")
    try:
        run = await diag.async_run_manual(actor=await _actor(hass, ctx))
    except HomeAssistantError as err:
        _raise(err)
    finding = run.get("finding")
    finding = finding if isinstance(finding, Mapping) else {}
    item = {
        "status": base._code(run.get("status")),
        "finding": {
            key: base._code(finding.get(key))
            for key in ("classification", "severity", "cause_class", "stage", "family")
        }
        if finding
        else None,
    }
    return _result(item, base._Answer(gaps=gaps), routers, ctx)


async def create_backup(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """A manual backup in the Configuration Manager."""
    from .config_manager import async_get_runtime

    router, answer = _router(hass, args["router"], ctx)
    runtime = async_get_runtime(hass)
    if (
        runtime is None
        or runtime.provider_conflict
        or not runtime.enabled(router.router_id)
    ):
        raise ToolError(ERROR_NOT_AVAILABLE, "backups_off")
    try:
        done = await runtime.async_backup_now(
            router.router_id, actor=await _actor(hass, ctx), wait=False
        )
    except HomeAssistantError as err:
        _raise(err)
    item = {
        "router_id": router.router_id,
        # False: nothing changed since the newest version, no new one was kept
        "created": base._flag(done.created),
        "backup_id": base._code(done.record.backup_id),
        "status": base._code(done.record.status.value),
    }
    return _result(item, answer, [router], ctx)


async def check_package_updates(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """Ask the package manager of the router; nothing is installed."""
    router, answer = _router(hass, args["router"], ctx)
    await _use_entity(
        hass,
        ctx,
        "button",
        "press",
        [f"{router.entry.entry_id}_{SUFFIX_CHECK_UPDATES}"],
    )
    found = getattr(router.coordinator.data, "updates_available", None)
    found = found if isinstance(found, Mapping) else {}
    names = [
        base._code(p.get("name"))
        for p in found.get("packages") or []
        if isinstance(p, Mapping)
    ]
    item = {
        "router_id": router.router_id,
        "count": base._int(found.get("count")),
        "packages": [n for n in names if n][:_MAX_PACKAGES],
    }
    return _result(item, answer, [router], ctx)


async def wake_device(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """Wake-on-LAN, sent by Home Assistant."""
    from .wake import async_wake

    device, routers = _find_mac(hass, args["device_ref"], ctx)
    sent, near = await async_wake(hass, device.mac, device.ip)
    if not sent:
        raise ToolError(ERROR_FAILED, "not_sent")
    item = {
        "device_ref": args["device_ref"],
        # nothing answers the signal: sent does not mean awake
        "signal_sent": True,
        "in_network_of_home_assistant": near,
    }
    return _result(item, base._Answer(), routers, ctx)


async def name_device(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """The user's own name of a device, shown in panel and cards."""
    from .device_records import RecordError, async_get_device_records

    device, routers = _find_mac(hass, args["device_ref"], ctx)
    records = async_get_device_records(hass)
    if records is None:
        raise ToolError(base.ERROR_CORE_NOT_READY)
    before = records.name_of(device.mac)
    try:
        await records.async_update(device.mac, {"name": args["name"]})
    except RecordError as err:
        raise ToolError(base.ERROR_BAD_ARGUMENT, err.reason) from err
    item = {
        "device_ref": args["device_ref"],
        "untrusted": out.untrusted(
            name=records.name_of(device.mac), previous_name=before
        ),
    }
    return _result(item, base._Answer(), routers, ctx)


# --- actions that interrupt something --------------------------------------------------------


def _enabled_now(router: Any, network: str | None) -> bool | None:
    """The state of a network in the newest poll; None if that poll failed."""
    if not router.coordinator.last_update_success:
        return None
    for radio in getattr(router.coordinator.data, "wifi_radios", None) or []:
        if isinstance(radio, Mapping) and _network_id(radio) == network:
            return base._flag(radio.get(RADIO_KEY_ENABLED))
    return None


async def set_wifi_network(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """Switch one Wi-Fi network of one router on or off."""
    router, answer = _router(hass, args["router"], ctx)
    radio = _find_network(router, args["network"])
    on = args["state"] == "on"
    before = _network_item(router, radio)
    item = {"router_id": router.router_id, "network": before["network"]}
    if not on and args["confirm"] is None:
        effect = (
            "Switches this Wi-Fi network off on this router. Its connected "
            "devices (see clients, null means unknown) lose this connection until "
            "it is on again."
        )
        return _ask(effect, before | item, answer, router, ctx)
    ctx.trace["state"] = args["state"]
    prefix = f"{router.entry.entry_id}_wifi_ssid_"
    keys = [radio.get(RADIO_KEY_UCI_SECTION), radio.get(RADIO_KEY_IFNAME)]
    await _use_entity(
        hass,
        ctx,
        "switch",
        "turn_on" if on else "turn_off",
        [f"{prefix}{key}" for key in keys if key],
    )
    item["requested_state"] = args["state"]
    if _enabled_now(router, item["network"]) is not on:
        # The entity asks for a poll too, but within the cooldown of an earlier
        # one it comes seconds later. Poll now, so that the answer is the truth.
        await router.coordinator.async_refresh()
    # what the router reports; null: it did not answer after the switching
    item["enabled"] = _enabled_now(router, item["network"])
    return _result(item, answer, [router], ctx)


async def restart_service(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """Restart one service of a router."""
    router, answer = _router(hass, args["router"], ctx)
    names = {svc["name"] for svc in base._services(router.data)}
    name = args["service"]
    if name not in names:
        raise ToolError(ERROR_UNKNOWN_SERVICE)
    ctx.trace["service"] = name
    item = {"router_id": router.router_id, "service": name}
    if args["confirm"] is None:
        effect = (
            "Restarts this service. network and wpad cut all connections of this "
            "router for a moment, firewall and dnsmasq disturb internet and names."
        )
        return _ask(effect, item, answer, router, ctx)
    unique_id = f"{router.entry.entry_id}_service_{name}_restart"
    await _use_entity(hass, ctx, "button", "press", [unique_id])
    return _result(item, answer, [router], ctx)


async def _press_command(
    hass: HomeAssistant,
    args: dict[str, Any],
    ctx: ToolContext,
    suffix: str,
    effect: str,
) -> dict[str, Any]:
    router, answer = _router(hass, args["router"], ctx)
    item = {
        "router_id": router.router_id,
        "clients": base._int(getattr(router.data, "client_count", None)),
    }
    if args["confirm"] is None:
        return _ask(effect, item, answer, router, ctx)
    unique_id = f"{router.entry.entry_id}_{suffix}"
    await _use_entity(hass, ctx, "button", "press", [unique_id])
    return _result(item, answer, [router], ctx)


async def reload_wifi(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """Reload the Wi-Fi configuration of a router."""
    effect = (
        "Reloads the Wi-Fi of this router. All its Wi-Fi devices, and routers "
        "connected to it by mesh, lose their connection for a moment."
    )
    return await _press_command(hass, args, ctx, SUFFIX_RELOAD_WIFI, effect)


async def reboot_router(
    hass: HomeAssistant, args: dict[str, Any], ctx: ToolContext
) -> dict[str, Any]:
    """Reboot a router."""
    effect = (
        "Reboots this router. Everything behind it is offline for one to three "
        "minutes; with the main router that is the whole network."
    )
    return await _press_command(hass, args, ctx, SUFFIX_REBOOT, effect)


# --- the tool table ----------------------------------------------------------------------------

_ROUTER = Param("router", "text", base._ROUTER_TEXT, required=True)
_DEVICE = Param(
    "device_ref",
    "text",
    "Pseudonym of the device (cli_…) from find_device or list_clients.",
    required=True,
)
_CONFIRM = Param(
    "confirm",
    "choice",
    "Leave out to learn the effect first. 'yes' only after the user agreed.",
    choices=("yes",),
)

ACTIONS: Final[dict[str, ToolSpec]] = {
    spec.name: spec
    for spec in (
        ToolSpec(
            "refresh_routers",
            "Refresh routers",
            "Polls one router, or all of them, now, so that the reading tools "
            "answer with current data. Changes nothing on the router.",
            (Param("router", "text", base._ROUTER_TEXT),),
            refresh_routers,
            action=True,
        ),
        ToolSpec(
            "run_network_test",
            "Run network test",
            "Runs the network diagnostics from Home Assistant once (name lookup "
            "and connection tests to the confirmed targets) and returns the finding.",
            (),
            run_network_test,
            action=True,
        ),
        ToolSpec(
            "create_backup",
            "Create router backup",
            "Saves the configuration of one router as a new version in Home "
            "Assistant. Returns no content of the backup.",
            (_ROUTER,),
            create_backup,
            action=True,
        ),
        ToolSpec(
            "check_package_updates",
            "Check package updates",
            "Asks the package manager of one router which packages have an "
            "update. Installs nothing.",
            (_ROUTER,),
            check_package_updates,
            action=True,
        ),
        ToolSpec(
            "wake_device",
            "Wake device",
            "Sends a Wake-on-LAN signal to one device. Sent does not mean awake.",
            (_DEVICE,),
            wake_device,
            needs_key=True,
            action=True,
        ),
        ToolSpec(
            "name_device",
            "Name device",
            "Gives one device the name the user wants to see in the panel and on "
            "the dashboard cards. Replaces an earlier name, which is returned.",
            (
                _DEVICE,
                Param("name", "text", "The new name.", required=True),
            ),
            name_device,
            needs_key=True,
            action=True,
        ),
        ToolSpec(
            "set_wifi_network",
            "Switch Wi-Fi network",
            "Switches one Wi-Fi network of one router on or off. Networks that "
            "connect routers with each other are refused unless the owner allowed "
            "it. Switching off needs confirm. enabled in the answer is what the "
            "router reports afterwards.",
            (
                _ROUTER,
                Param(
                    "network",
                    "text",
                    "The network id from router_controls.",
                    required=True,
                ),
                Param(
                    "state",
                    "choice",
                    "The wanted state.",
                    required=True,
                    choices=("on", "off"),
                ),
                _CONFIRM,
            ),
            set_wifi_network,
            action=True,
            destructive=True,
        ),
        ToolSpec(
            "restart_service",
            "Restart router service",
            "Restarts one service of one router. Needs confirm.",
            (
                _ROUTER,
                Param(
                    "service",
                    "text",
                    "The service name from router_controls.",
                    required=True,
                ),
                _CONFIRM,
            ),
            restart_service,
            action=True,
            destructive=True,
        ),
        ToolSpec(
            "reload_wifi",
            "Reload Wi-Fi",
            "Reloads the Wi-Fi of one router. Needs confirm.",
            (_ROUTER, _CONFIRM),
            reload_wifi,
            action=True,
            destructive=True,
        ),
        ToolSpec(
            "reboot_router",
            "Reboot router",
            "Reboots one router. Needs confirm.",
            (_ROUTER, _CONFIRM),
            reboot_router,
            action=True,
            destructive=True,
        ),
    )
}

# What the API openwrt_router_control offers.
CONTROL_TOOLS: Final[dict[str, ToolSpec]] = {
    **base.TOOLS,
    "router_controls": ToolSpec(
        "router_controls",
        "Router controls",
        "Read-only list of what the actions can control on one router: its Wi-Fi "
        "networks, also those that are off, and its services.",
        (_ROUTER,),
        router_controls,
    ),
    **ACTIONS,
}

__all__ = ["ACTIONS", "CONTROL_TOOLS"]
