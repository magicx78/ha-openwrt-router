"""Internet pause per device: the panel's routes (docs/internet-pause.md).

Routes below ``/api/openwrt_topology/internet_pause``:

* ``GET``           gateways, their devices and states from memory, no router
                    call. Administrators also get what can be chosen.
* ``POST switch``   pause a device or give its internet back.
* ``POST devices``  the devices with a switch (administrators only).
* ``POST setup``    put the plugin on the gateway or take it off, in the steps
                    ``request``, ``confirm_key`` and ``run`` (administrators
                    only; pause_install checks and audits every step).

Here and not in the options dialog, because Home Assistant does not tell an
options dialog who uses it, and an approval needs the administrator.
"""

from __future__ import annotations

import logging
import secrets
from collections.abc import Mapping
from typing import Any, Final

from aiohttp import web
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import (
    DOMAIN,
    OPTION_INTERNET_PAUSE_ALL_USERS,
    OPTION_INTERNET_PAUSE_DEVICES,
    OPTION_INTERNET_PAUSE_ENABLED,
    OPTION_INTERNET_PAUSE_OWN_MACS,
    is_switch_entry,
)
from .core_models import Actor, ActorKind
from .mac_utils import is_locally_administered
from .pause_engine import (
    PauseError,
    async_forget_wishes,
    async_get_pause_controller,
    async_own_macs,
    pause_enabled,
    pause_installed,
    pause_released,
    protected_macs,
)
from .pause_entities import async_may_switch
from .pause_files import ACL_PATH, PLUGIN_PATH, load_router_files
from .pause_install import PauseAction, PauseInstaller, PauseInstallError
from .pause_model import (
    MAX_NAME_LENGTH,
    MAX_PAUSED_MACS,
    PauseState,
    is_pausable_mac,
    parse_devices,
)
from .topology_panel import KEY_HASS, _IntelView

_LOGGER = logging.getLogger(__name__)

BASE_URL: Final = "/api/openwrt_topology/internet_pause"
NO_STORE: Final = {"Cache-Control": "no-store"}

# Codes with an own status; every other code is a 409 with its name.
_STATUS: Final = {"invalid_request": 400, "not_allowed": 403, "unknown_gateway": 404}


class PauseRequestError(Exception):
    """A refused request; ``code`` is what the panel translates."""

    def __init__(self, code: str) -> None:
        """Keep the code."""
        super().__init__(code)
        self.code = code


def _gateways(hass: HomeAssistant) -> list[Any]:
    """Loaded routers that give out addresses, or have the pause already.

    A gateway with the pause stays in the list while it is loaded again, or the
    panel's card would vanish after every saved choice.
    """
    return [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if not is_switch_entry(entry)
        and (
            pause_installed(entry)
            or (
                pause_released()
                and entry.state is ConfigEntryState.LOADED
                and _leases(entry)
            )
        )
    ]


def _leases(entry: Any) -> Mapping[str, Any]:
    runtime = getattr(entry, "runtime_data", None)
    data = getattr(getattr(runtime, "coordinator", None), "data", None)
    leases = getattr(data, "dhcp_leases", None)
    return leases if isinstance(leases, Mapping) else {}


async def _async_candidates(hass: HomeAssistant, entry: Any) -> list[dict[str, Any]]:
    """Devices with an address from this gateway that may be paused."""
    protected = protected_macs(hass, await async_own_macs(hass, entry))
    found = []
    for raw, lease in _leases(entry).items():
        mac = is_pausable_mac(raw)
        if mac is None or mac in protected:
            continue
        name = lease.get("hostname") if isinstance(lease, Mapping) else None
        found.append(
            {
                "mac": mac,
                "name": name if isinstance(name, str) and name not in ("", "*") else "",
                # A phone may change such an address and slip out of the pause.
                "private_mac": is_locally_administered(mac),
            }
        )
    return sorted(found, key=lambda d: (not d["name"], d["name"].lower(), d["mac"]))


async def async_overview(
    hass: HomeAssistant, *, is_admin: bool, user_id: str | None
) -> dict[str, Any]:
    """Body of ``GET``."""
    gateways: list[dict[str, Any]] = []
    if not pause_released():
        # Set up earlier, locked again: administrators can still take it off.
        if is_admin:
            gateways = [
                {
                    "id": entry.entry_id,
                    "name": entry.title,
                    "enabled": True,
                    "can_switch": False,
                    "error": "not_released",
                    "devices": [],
                }
                for entry in _gateways(hass)
            ]
        return {"gateways": gateways, "can_manage": is_admin}
    for entry in _gateways(hass):
        enabled = pause_enabled(entry)
        loaded = entry.state is ConfigEntryState.LOADED
        if not enabled and not is_admin:
            continue
        controller = async_get_pause_controller(hass, entry.entry_id)
        devices = parse_devices(entry.options.get(OPTION_INTERNET_PAUSE_DEVICES))
        item: dict[str, Any] = {
            "id": entry.entry_id,
            "name": entry.title,
            "enabled": enabled,
            "can_switch": await async_may_switch(hass, entry, user_id),
            "error": "not_ready"
            if not loaded
            else (None if controller is None else controller.last_error),
            "devices": [
                {
                    "id": d.device_id,
                    "name": d.name,
                    "state": "unknown"
                    if controller is None
                    else str(controller.state(d.device_id)),
                }
                for d in devices
            ],
        }
        if is_admin:
            macs = {d.device_id: d.macs[0] for d in devices}
            for row in item["devices"]:
                row["mac"] = macs[row["id"]]
            item["all_users"] = (
                entry.options.get(OPTION_INTERNET_PAUSE_ALL_USERS) is True
            )
            item["candidates"] = await _async_candidates(hass, entry) if loaded else []
        gateways.append(item)
    return {"gateways": gateways, "can_manage": is_admin}


def _update(hass: HomeAssistant, entry: Any, **options: Any) -> None:
    """Store options and load the gateway again (controller and switches)."""
    hass.config_entries.async_update_entry(entry, options={**entry.options, **options})
    hass.config_entries.async_schedule_reload(entry.entry_id)


async def async_set_devices(
    hass: HomeAssistant, entry: Any, wanted: Any, all_users: Any
) -> None:
    """Store the chosen devices; a device that stays keeps its switch.

    Raises:
        PauseRequestError: broken input, or an address that is protected.
    """
    if not isinstance(wanted, list) or not isinstance(all_users, bool):
        raise PauseRequestError("invalid_request")
    if len(wanted) > MAX_PAUSED_MACS:
        raise PauseRequestError("too_many")
    protected = protected_macs(hass, await async_own_macs(hass, entry))
    known = {
        mac: device.device_id
        for device in parse_devices(entry.options.get(OPTION_INTERNET_PAUSE_DEVICES))
        for mac in device.macs
    }
    blocked = {
        item.get("id")
        for item in entry.options.get(OPTION_INTERNET_PAUSE_DEVICES) or ()
        if isinstance(item, Mapping) and item.get("blocked") is True
    }
    stored: dict[str, dict[str, Any]] = {}
    for item in wanted:
        mac = is_pausable_mac(item.get("mac")) if isinstance(item, dict) else None
        name = item.get("name") if isinstance(item, dict) else None
        if mac is None or not isinstance(name, str) or mac in stored:
            raise PauseRequestError("invalid_request")
        if mac in protected:
            raise PauseRequestError("protected")
        stored[mac] = {
            "id": known.get(mac) or secrets.token_hex(4),
            "name": name.strip()[:MAX_NAME_LENGTH] or mac,
            "macs": [mac],
        }
        if stored[mac]["id"] in blocked:
            stored[mac]["blocked"] = True
    _update(
        hass,
        entry,
        **{
            OPTION_INTERNET_PAUSE_DEVICES: list(stored.values()),
            OPTION_INTERNET_PAUSE_ALL_USERS: all_users,
        },
    )


def _pause_gateway(hass: HomeAssistant, mac: str | None = None) -> Any:
    """The gateway that pauses; with ``mac`` the one that has this device."""
    for entry in _gateways(hass):
        if not pause_enabled(entry) or entry.state is not ConfigEntryState.LOADED:
            continue
        if mac is None or _device_id(entry, mac) is not None:
            return entry
    raise PauseRequestError("not_ready")


def _device_id(entry: Any, mac: str) -> str | None:
    for device in parse_devices(entry.options.get(OPTION_INTERNET_PAUSE_DEVICES)):
        if mac in device.macs:
            return device.device_id
    return None


async def _async_store_devices(hass: HomeAssistant, entry: Any, rows: list[Any]) -> Any:
    """Store the list and wait until the gateway runs with it."""
    options = {**entry.options, OPTION_INTERNET_PAUSE_DEVICES: rows}
    hass.config_entries.async_update_entry(entry, options=options)
    await hass.config_entries.async_reload(entry.entry_id)
    return async_get_pause_controller(hass, entry.entry_id)


async def async_add_and_pause(
    hass: HomeAssistant, mac: str, name: str, context: Context
) -> None:
    """Pause a device, also one without a switch yet (newcomer_engine).

    Raises:
        PauseRequestError, PauseError: nothing is paused.
        HomeAssistantError: a repair runs on the gateway.
    """
    if (key := is_pausable_mac(mac)) is None:
        raise PauseRequestError("invalid_request")
    entry = _pause_gateway(hass)
    if key in protected_macs(hass, await async_own_macs(hass, entry)):
        raise PauseRequestError("protected")
    device_id = _device_id(entry, key)
    controller = async_get_pause_controller(hass, entry.entry_id)
    if device_id is None:
        rows = list(entry.options.get(OPTION_INTERNET_PAUSE_DEVICES) or [])
        if sum(len(d.macs) for d in parse_devices(rows)) >= MAX_PAUSED_MACS:
            raise PauseRequestError("too_many")
        device_id = secrets.token_hex(4)
        # "blocked": put here by the list of new devices, which removes it again
        rows.append(
            {
                "id": device_id,
                "name": name.strip()[:MAX_NAME_LENGTH] or key,
                "macs": [key],
                "blocked": True,
            }
        )
        controller = await _async_store_devices(hass, entry, rows)
    if controller is None:
        raise PauseRequestError("not_ready")
    await controller.async_set(device_id, True, context)


async def async_resume_and_remove(
    hass: HomeAssistant, mac: str, context: Context
) -> None:
    """Undo :func:`async_add_and_pause`; a device someone chose keeps its switch."""
    if (key := is_pausable_mac(mac)) is None:
        return
    if not pause_released():
        return  # locked again: nothing renews the pause, it ends by itself
    if all(_device_id(entry, key) is None for entry in _gateways(hass)):
        return  # taken off the list in the meantime
    entry = _pause_gateway(hass, key)
    controller = async_get_pause_controller(hass, entry.entry_id)
    if controller is None:
        raise PauseRequestError("not_ready")
    device_id = _device_id(entry, key)
    await controller.async_set(str(device_id), False, context)
    rows = list(entry.options.get(OPTION_INTERNET_PAUSE_DEVICES) or [])
    kept = [r for r in rows if r.get("id") != device_id or r.get("blocked") is not True]
    if len(kept) != len(rows):
        await _async_store_devices(hass, entry, kept)


def is_paused(hass: HomeAssistant, mac: str) -> bool | None:
    """What the router confirmed for a device; None: not known."""
    for entry in _gateways(hass):
        controller = async_get_pause_controller(hass, entry.entry_id)
        device_id = _device_id(entry, mac)
        if controller is not None and device_id is not None:
            state = controller.state(device_id)
            return None if state is PauseState.UNKNOWN else state is PauseState.PAUSED
    return None


class _PauseView(_IntelView):
    """Access checks of the panel routes; errors as code."""

    def _refused(self, code: str) -> web.Response:
        return self.json_message(
            f"Refused: {code}",
            status_code=_STATUS.get(code, 409),
            message_code=code,
            headers=NO_STORE,
        )

    @staticmethod
    def _user_id(request: web.Request) -> str:
        """The signed-in user. Never None: that would count as an automation."""
        return str(getattr(request.get(KEY_HASS_USER), "id", "") or "")

    @staticmethod
    async def _body(
        request: web.Request, *, setup: bool = False
    ) -> tuple[Any, dict[str, Any]]:
        """(gateway entry, the other fields). ``setup``: also while locked, to
        remove the plugin; pause_install refuses everything else."""
        if not setup and not pause_released():
            raise PauseRequestError("not_released")
        try:
            body = await request.json()
        except (ValueError, RecursionError):
            raise PauseRequestError("invalid_request") from None
        if not isinstance(body, dict):
            raise PauseRequestError("invalid_request")
        for entry in _gateways(request.app[KEY_HASS]):
            if entry.entry_id == body.get("gateway"):
                if entry.state is not ConfigEntryState.LOADED:
                    raise PauseRequestError("not_ready")
                return entry, body
        raise PauseRequestError("unknown_gateway")

    async def _overview(self, request: web.Request) -> web.Response:
        return self.json(
            await async_overview(
                request.app[KEY_HASS],
                is_admin=self._is_admin(request),
                user_id=self._user_id(request),
            ),
            headers=NO_STORE,
        )


class OpenWrtInternetPauseView(_PauseView):
    """Gateways, devices and states."""

    url = BASE_URL
    name = "api:openwrt_topology:internet_pause"

    async def get(self, request: web.Request) -> web.Response:
        """Return the overview."""
        if (blocked := self._check(request)) is not None:
            return blocked
        return await self._overview(request)


class OpenWrtInternetPauseSwitchView(_PauseView):
    """Switch one device."""

    url = f"{BASE_URL}/switch"
    name = "api:openwrt_topology:internet_pause:switch"

    async def post(self, request: web.Request) -> web.Response:
        """``{gateway, device, paused}`` -> the new overview."""
        if (blocked := self._check(request)) is not None:
            return blocked
        hass: HomeAssistant = request.app[KEY_HASS]
        user_id = self._user_id(request)
        try:
            entry, body = await self._body(request)
            device, paused = body.get("device"), body.get("paused")
            if not isinstance(device, str) or not isinstance(paused, bool):
                raise PauseRequestError("invalid_request")
            if not await async_may_switch(hass, entry, user_id):
                raise PauseRequestError("not_allowed")
            controller = async_get_pause_controller(hass, entry.entry_id)
            if controller is None:
                raise PauseRequestError("not_ready")
            await controller.async_set(device, paused, Context(user_id=user_id))
        except PauseRequestError as err:
            return self._refused(err.code)
        except PauseError as err:
            return self._refused(err.reason)
        except HomeAssistantError:
            return self._refused("repair_running")
        return await self._overview(request)


class OpenWrtInternetPauseDevicesView(_PauseView):
    """Choose the devices."""

    url = f"{BASE_URL}/devices"
    name = "api:openwrt_topology:internet_pause:devices"

    async def post(self, request: web.Request) -> web.Response:
        """``{gateway, devices: [{mac, name}], all_users}``."""
        if (blocked := self._check(request, write=True)) is not None:
            return blocked
        try:
            entry, body = await self._body(request)
            await async_set_devices(
                request.app[KEY_HASS],
                entry,
                body.get("devices"),
                body.get("all_users", False),
            )
        except PauseRequestError as err:
            return self._refused(err.code)
        return await self._overview(request)


class OpenWrtInternetPauseSetupView(_PauseView):
    """Install or remove the plugin, step by step."""

    url = f"{BASE_URL}/setup"
    name = "api:openwrt_topology:internet_pause:setup"

    async def post(self, request: web.Request) -> web.Response:
        """``{gateway, step, ...}``, see the three steps below."""
        if (blocked := self._check(request, write=True)) is not None:
            return blocked
        hass: HomeAssistant = request.app[KEY_HASS]
        actor = Actor(kind=ActorKind.USER, user_id=self._user_id(request) or None)
        try:
            entry, body = await self._body(request, setup=True)
            installer = PauseInstaller(
                hass, entry.entry_id, entry.runtime_data.coordinator.api
            )
            match body.get("step"):
                case "request":
                    answer = await self._request(hass, installer, body, actor)
                case "confirm_key":
                    await installer.async_confirm_host_key(
                        self._text(body, "fingerprint"), actor=actor
                    )
                    answer = {}
                case "run":
                    await self._run(
                        hass, entry, installer, self._text(body, "approval"), actor
                    )
                    return await self._overview(request)
                case _:
                    raise PauseRequestError("invalid_request")
        except PauseRequestError as err:
            return self._refused(err.code)
        except PauseInstallError as err:
            return self._refused(err.reason)
        return self.json(answer, headers=NO_STORE)

    @staticmethod
    def _text(body: dict[str, Any], key: str) -> str:
        value = body.get(key)
        if not isinstance(value, str) or not value:
            raise PauseRequestError("invalid_request")
        return value

    @staticmethod
    async def _request(
        hass: HomeAssistant,
        installer: PauseInstaller,
        body: dict[str, Any],
        actor: Actor,
    ) -> dict[str, Any]:
        """``remove``: true takes the plugin off. Answers what to agree to."""
        action = (
            PauseAction.REMOVE if body.get("remove") is True else PauseAction.INSTALL
        )
        try:
            approval = await installer.async_request(action, actor=actor)
        except PauseInstallError as err:
            if err.reason != "host_key_pending":
                raise
            return {"host_key": installer.pending_fingerprint()}
        files = await hass.async_add_executor_job(load_router_files)
        return {
            "approval": approval,
            "files": [
                {"path": PLUGIN_PATH, "text": files.plugin},
                {"path": ACL_PATH, "text": files.acl},
            ],
        }

    @staticmethod
    async def _run(
        hass: HomeAssistant,
        entry: Any,
        installer: PauseInstaller,
        approval: str,
        actor: Actor,
    ) -> None:
        action, result = await installer.async_run(approval, actor=actor)
        if action is PauseAction.INSTALL:
            _update(
                hass,
                entry,
                **{
                    OPTION_INTERNET_PAUSE_ENABLED: True,
                    OPTION_INTERNET_PAUSE_OWN_MACS: list(result.client_macs),
                },
            )
            return
        _update(hass, entry, **{OPTION_INTERNET_PAUSE_ENABLED: False})
        try:
            await async_forget_wishes(hass, entry.entry_id)
        except Exception as err:  # noqa: BLE001 - only stale wishes stay behind
            _LOGGER.warning(
                "Internet pause: wishes not deleted (%s)", type(err).__name__
            )


def internet_pause_views() -> tuple[_PauseView, ...]:
    """The routes of this module, bound with the panel."""
    return (
        OpenWrtInternetPauseView(),
        OpenWrtInternetPauseSwitchView(),
        OpenWrtInternetPauseDevicesView(),
        OpenWrtInternetPauseSetupView(),
    )
