"""The switch "holiday mode" for automations (docs/vacation-mode.md).

One for all routers, without a device. It exists once an administrator has
started the holiday mode in the panel for the first time: switching it on uses
the choice made there. The router entry with the smallest id hosts it.
"""

from __future__ import annotations

import logging
from typing import Any, Final

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .vacation_engine import SIGNAL_VACATION, async_get_vacation

_LOGGER = logging.getLogger(__name__)

UNIQUE_ID: Final = f"{DOMAIN}_fleet_vacation_mode"
_HOSTS_KEY: Final = f"{DOMAIN}_vacation_hosts"


class VacationSwitch(SwitchEntity):
    """On while a holiday runs."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "vacation_mode"
    _attr_unique_id = UNIQUE_ID

    async def async_added_to_hass(self) -> None:
        """Follow the panel."""
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_VACATION, self._update)
        )

    @callback
    def _update(self) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """Only without its store there is nothing to switch."""
        return async_get_vacation(self.hass) is not None

    @property
    def is_on(self) -> bool | None:
        """Whether a holiday runs."""
        engine = async_get_vacation(self.hass)
        return None if engine is None else engine.active

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start with the stored choice, without an end."""
        from .night_engine import async_get_night_rest
        from .remote_entities import _async_check_user
        from .vacation_views import without_blocked

        await _async_check_user(self.hass, self._context)
        engine = async_get_vacation(self.hass)
        night = async_get_night_rest(self.hass)
        if engine is None or night is None or engine.config is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="vacation_not_set_up"
            )
        if not engine.active:
            await engine.async_begin(
                without_blocked(self.hass, engine, night, engine.config), None
            )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Back home."""
        from .remote_entities import _async_check_user

        await _async_check_user(self.hass, self._context)
        if (engine := async_get_vacation(self.hass)) is not None:
            engine.end()


class _Hosts:
    """The routers' switch platforms; one of them carries the switch."""

    def __init__(self) -> None:
        self.adders: dict[str, AddEntitiesCallback] = {}
        self.anchor: str | None = None

    @callback
    def sync(self, hass: HomeAssistant) -> None:
        """Create the switch once there is a choice and a host."""
        engine = async_get_vacation(hass)
        if engine is None or engine.config is None:
            return
        if self.anchor is None and self.adders:
            self.anchor = min(self.adders)
            self.adders[self.anchor]([VacationSwitch()])


@callback
def async_setup_vacation_switch(
    hass: HomeAssistant, entry: Any, async_add_entities: AddEntitiesCallback
) -> None:
    """The entry's switch platform offers to host the switch."""
    hosts: _Hosts | None = hass.data.get(_HOSTS_KEY)
    if hosts is None:
        hosts = hass.data[_HOSTS_KEY] = _Hosts()

        @callback
        def _sync() -> None:
            hosts.sync(hass)

        # for the lifetime of Home Assistant, like the controller itself
        async_dispatcher_connect(hass, SIGNAL_VACATION, _sync)
    hosts.adders[entry.entry_id] = async_add_entities

    @callback
    def _gone() -> None:
        hosts.adders.pop(entry.entry_id, None)
        if hosts.anchor == entry.entry_id:
            hosts.anchor = None
            hosts.sync(hass)

    entry.async_on_unload(_gone)
    hosts.sync(hass)
