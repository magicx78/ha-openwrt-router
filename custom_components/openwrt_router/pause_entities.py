"""Internet pause per device: one switch per chosen device on the gateway.

On means "this device may use the internet", off means paused, as the router
confirmed it; without an answer the state is unknown.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, OPTION_INTERNET_PAUSE_ALL_USERS
from .pause_engine import (
    PauseController,
    PauseError,
    async_setup_pause,
    pause_released,
)
from .pause_model import PauseDevice, PauseState

_LOGGER = logging.getLogger(__name__)

_IS_ON = {PauseState.ONLINE: True, PauseState.PAUSED: False, PauseState.UNKNOWN: None}


def unique_id(entry_id: str, device_id: str) -> str:
    """The switch of a chosen device."""
    return f"{entry_id}_internet_{device_id}"


async def async_may_switch(
    hass: HomeAssistant, entry: Any, user_id: str | None
) -> bool:
    """Administrators and automations always; others when an administrator
    allowed it. Else a child with an own login would end its own pause."""
    if user_id is None or entry.options.get(OPTION_INTERNET_PAUSE_ALL_USERS) is True:
        return True
    user = await hass.auth.async_get_user(user_id)
    return user is not None and user.is_active and user.is_admin


async def async_setup_pause_switches(
    hass: HomeAssistant, entry: Any, async_add_entities: AddEntitiesCallback
) -> None:
    """Start the controller and add its switches; never fails the platform."""
    if not pause_released():
        return
    try:
        controller = await async_setup_pause(hass, entry)
    except Exception as err:  # noqa: BLE001 - by type only; the router works on
        _LOGGER.warning(
            "Internet pause setup failed (%s); the router works without it",
            type(err).__name__,
        )
        return
    devices = () if controller is None else tuple(controller.devices.values())
    _remove_old_switches(hass, entry.entry_id, devices)
    if controller is not None:
        async_add_entities(InternetPauseSwitch(entry, controller, d) for d in devices)


def _remove_old_switches(
    hass: HomeAssistant, entry_id: str, devices: tuple[PauseDevice, ...]
) -> None:
    """Switches of devices an administrator took off the list."""
    registry = er.async_get(hass)
    keep = {unique_id(entry_id, d.device_id) for d in devices}
    prefix = unique_id(entry_id, "")
    for item in er.async_entries_for_config_entry(registry, entry_id):
        if item.unique_id.startswith(prefix) and item.unique_id not in keep:
            registry.async_remove(item.entity_id)


class InternetPauseSwitch(SwitchEntity):
    """Internet of one device."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "internet_pause"
    # As for the service switches: "switch everything off" in an area must not
    # cut the internet.
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, entry: Any, controller: PauseController, device: PauseDevice
    ) -> None:
        """Bind to the controller; no router call."""
        self._entry = entry
        self._controller = controller
        self._device = device
        self._attr_unique_id = unique_id(entry.entry_id, device.device_id)
        self._attr_translation_placeholders = {"device": device.name}
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})

    async def async_added_to_hass(self) -> None:
        """Follow the controller."""
        self.async_on_remove(
            self._controller.async_add_listener(self.async_write_ha_state)
        )

    @property
    def is_on(self) -> bool | None:
        """What the router confirmed."""
        return _IS_ON[self._controller.state(self._device.device_id)]

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Give the internet back."""
        await self._async_set(False)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Pause the internet."""
        await self._async_set(True)

    async def _async_set(self, paused: bool) -> None:
        context: Context | None = self._context
        user_id = None if context is None else context.user_id
        if not await async_may_switch(self.hass, self._entry, user_id):
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="pause_not_allowed"
            )
        try:
            await self._controller.async_set(self._device.device_id, paused, context)
        except PauseError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="action_failed",
                translation_placeholders={
                    "router": self._entry.title,
                    "reason": err.reason,
                },
            ) from err
