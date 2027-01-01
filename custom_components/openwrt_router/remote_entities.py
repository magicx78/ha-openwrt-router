"""Remote access in Home Assistant: DDNS, WireGuard and port forwards.

A status sensor (running, problem, off) and a switch per service, made for
automations. Rules: remote_model.py, port forwards: remote_ports.py,
description: docs/remote-access.md.

Only administrators and automations may switch. A tunnel somebody is using
right now is not cut by accident: the first press is refused with a message,
a second one within a minute counts. Automations are always refused then.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from typing import Any, ClassVar, Final

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .action_errors import visible_action_errors
from .api import OpenWrtAddressInUseError, OpenWrtMethodNotFoundError
from .change_log import KIND_DDNS, KIND_TUNNEL, Change
from .const import DOMAIN
from .heal_guard import (
    TARGET_DDNS,
    TARGET_WIREGUARD,
    ManualAction,
    async_manual_action,
)
from .remote_address import address_reasons, async_setup_address_watch
from .remote_model import (
    OFF,
    STATES,
    ServiceState,
    ddns_entries,
    ddns_entry_state,
    ddns_known,
    ddns_service_name,
    ddns_state,
    tunnels,
)
from .remote_peers import PeerController, PeerGoneError, async_setup_peers
from .remote_ports import (
    PortController,
    PortRuleGoneError,
    async_setup_ports,
    ports_allowed_signal,
)
from .remote_timer import async_timers
from .vpn_status import async_forget_vpn_status, connected_peers

_LOGGER = logging.getLogger(__name__)

CONFIRM_S: Final = 60.0
_SECTION_RE: Final = re.compile(r"[A-Za-z0-9_]{1,64}")


def ddns_uid(entry_id: str) -> str:
    """unique_id of the DDNS switch; the sensor adds ``_status``."""
    return f"{entry_id}_remote_ddns"


def ddns_entry_uid(entry_id: str, section: str) -> str:
    """unique_id of the switch of one DDNS entry."""
    return f"{entry_id}_remote_ddnsentry_{section}"


def peer_uid(entry_id: str, key: str) -> str:
    """unique_id of the switch of one WireGuard access."""
    return f"{entry_id}_remote_wgpeer_{key}"


def tunnel_uid(entry_id: str, name: str) -> str:
    """unique_id of a tunnel's switch; the sensor adds ``_status``."""
    return f"{entry_id}_remote_wg_{name}"


def port_uid(entry_id: str, key: str) -> str:
    """unique_id of a port forward's switch."""
    return f"{entry_id}_remote_port_{key}"


def switch_entity_id(hass: HomeAssistant, uid: str) -> str | None:
    """The enabled switch with this unique_id, for the panel's buttons."""
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id("switch", DOMAIN, uid)
    item = registry.async_get(entity_id) if entity_id else None
    return entity_id if item is not None and item.disabled_by is None else None


async def _async_check_user(hass: HomeAssistant, context: Context | None) -> None:
    """Administrators and automations only."""
    user_id = None if context is None else context.user_id
    if user_id is None:
        return
    user = await hass.auth.async_get_user(user_id)
    if user is None or not user.is_active or not user.is_admin:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="remote_not_allowed"
        )


@callback
def _follow_poll(
    entry: Any,
    async_add_entities: AddEntitiesCallback,
    ddns: Callable[[str], Any],
    tunnel: Callable[[str], Any],
    ddns_entry: Callable[[str], Any] | None = None,
) -> None:
    """Add entities for services as soon as a poll shows them."""
    coordinator = entry.runtime_data.coordinator
    seen: set[str] = set()

    @callback
    def _add() -> None:
        new = []
        entries = ddns_known(coordinator.data)
        if entries and "ddns" not in seen:
            seen.add("ddns")
            new.append(ddns(ddns_service_name(coordinator.data)))
        for item in entries if ddns_entry is not None else ():
            section = str(item.get("section"))
            if f"ddns:{section}" not in seen and _SECTION_RE.fullmatch(section):
                seen.add(f"ddns:{section}")
                new.append(ddns_entry(section))
        for name in tunnels(coordinator.data):
            if f"wg:{name}" not in seen:
                seen.add(f"wg:{name}")
                new.append(tunnel(name))
        if new:
            async_add_entities(new)

    _add()
    entry.async_on_unload(coordinator.async_add_listener(_add))


# --- status sensors ---------------------------------------------------------------


class _StatusSensor(SensorEntity):
    """running, problem or off; ``reason`` says what the problem is."""

    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options: ClassVar[list[str]] = STATES
    _attr_translation_key = "remote_status"

    def _init(self, entry: Any, uid: str, service: str) -> None:
        self._attr_unique_id = f"{uid}_status"
        self._attr_translation_placeholders = {"service": service}
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})

    def _state(self) -> ServiceState:
        raise NotImplementedError

    @property
    def native_value(self) -> str | None:
        """The state."""
        return self._state().state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Why it is a problem."""
        return {"reason": self._state().reason}


class DdnsStatusSensor(CoordinatorEntity, _StatusSensor):
    """All DDNS entries of a router."""

    _attr_icon = "mdi:dns-outline"

    def __init__(self, entry: Any, service: str) -> None:
        """Read from the coordinator only."""
        super().__init__(entry.runtime_data.coordinator)
        self._entry = entry
        self._init(entry, ddns_uid(entry.entry_id), service)

    async def async_added_to_hass(self) -> None:
        """Follow the address checks as well."""
        await super().async_added_to_hass()
        watch = async_setup_address_watch(self.hass, self._entry)
        self.async_on_remove(watch.async_add_listener(self.async_write_ha_state))

    def _addresses(self) -> dict[str, str]:
        return address_reasons(self.hass, self._entry.entry_id, self.coordinator.data)

    def _state(self) -> ServiceState:
        return ddns_state(self.coordinator.data, time.time(), self._addresses())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """State per entry by its name on the router; no address, no domain."""
        data, now, addresses = self.coordinator.data, time.time(), self._addresses()
        return {
            **super().extra_state_attributes,
            "entries": {
                str(e.get("section")): ddns_entry_state(e, data, now, addresses).state
                for e in ddns_known(data)
            },
        }


class TunnelStatusSensor(CoordinatorEntity, _StatusSensor):
    """One WireGuard interface."""

    _attr_icon = "mdi:vpn"

    def __init__(self, entry: Any, name: str) -> None:
        """Read from the coordinator only."""
        super().__init__(entry.runtime_data.coordinator)
        self._name = name
        self._init(entry, tunnel_uid(entry.entry_id, name), f"WireGuard {name}")

    def _state(self) -> ServiceState:
        return tunnels(self.coordinator.data).get(self._name, ServiceState(None))


class PortsStatusSensor(_StatusSensor):
    """All port forwards of a router."""

    _attr_should_poll = False
    _attr_icon = "mdi:door-open"
    _attr_translation_key = "port_forwards_status"

    def __init__(self, entry: Any, controller: PortController) -> None:
        """Read from the controller only."""
        self._controller = controller
        self._init(entry, f"{entry.entry_id}_remote_ports", "")

    async def async_added_to_hass(self) -> None:
        """Follow the controller."""
        self.async_on_remove(
            self._controller.async_add_listener(self.async_write_ha_state)
        )

    @property
    def available(self) -> bool:
        """Only after a good reading."""
        return self._controller.readable

    def _state(self) -> ServiceState:
        return self._controller.overall()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The entries whose service went silent."""
        return {
            **super().extra_state_attributes,
            "silent": [
                row["name"]
                for key, row in self._controller.rows.items()
                if self._controller.state(key).reason is not None
            ],
        }


@callback
def async_setup_remote_sensors(
    hass: HomeAssistant, entry: Any, async_add_entities: AddEntitiesCallback
) -> None:
    """Status sensors of the sensor platform."""
    _follow_poll(
        entry,
        async_add_entities,
        lambda service: DdnsStatusSensor(entry, service),
        lambda name: TunnelStatusSensor(entry, name),
    )
    _when_ports_allowed(
        hass,
        entry,
        lambda controller: async_add_entities([PortsStatusSensor(entry, controller)]),
    )


# --- switches ---------------------------------------------------------------------


class _RemoteSwitch(SwitchEntity):
    """Common to all: name, device, who may switch."""

    _attr_has_entity_name = True
    # "Switch everything off" in an area must not close the way in.
    _attr_entity_category = EntityCategory.CONFIG

    def _init(self, entry: Any, uid: str) -> None:
        self._entry = entry
        self._attr_unique_id = uid
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch on."""
        await self._async_switch(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch off."""
        await self._async_switch(False)

    async def _async_switch(self, on: bool) -> None:
        await _async_check_user(self.hass, self._context)
        with visible_action_errors(self._entry.title):
            await self._async_set(on)

    async def _async_set(self, on: bool) -> None:
        raise NotImplementedError


class _TimedSwitch(_RemoteSwitch):
    """Can also be on for a limited time (remote_timer.py)."""

    _label = ""  # for the log and the repair hint

    async def async_added_to_hass(self) -> None:
        """An end set earlier counts again."""
        await super().async_added_to_hass()
        await async_timers(self.hass).async_attach(
            str(self.unique_id), self._label, self._async_time_is_over
        )

    async def async_will_remove_from_hass(self) -> None:
        """Keep the end for the next start."""
        async_timers(self.hass).async_detach(str(self.unique_id))
        await super().async_will_remove_from_hass()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """When it closes by itself."""
        return {"open_until": open_until(self.hass, str(self.unique_id), self.is_on)}

    async def async_open_for(self, seconds: float) -> None:
        """Switch on now and off again after ``seconds``."""
        await _async_check_user(self.hass, self._context)
        timers, uid = async_timers(self.hass), str(self.unique_id)
        async with timers.order(uid):
            # The end first: what is open must have one, whatever happens
            # next. It is on disk when this returns, or nothing is opened.
            proven = await timers.async_set_end(uid, seconds)
            with visible_action_errors(self._entry.title):
                await self._async_set(True)
        if not proven:
            # Open and with the later end, but a restart right now may still
            # close at the one before: say so instead of a plain success.
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="end_not_proven"
            )

    async def _async_switch(self, on: bool) -> None:
        timers, uid = async_timers(self.hass), str(self.unique_id)
        async with timers.order(uid):
            await super()._async_switch(on)
            # Switched by hand: this now counts, no end any more.
            await timers.async_drop_end(uid)

    async def _async_time_is_over(self) -> None:
        self.async_set_context(Context())
        await self._async_close()

    async def _async_close(self) -> None:
        await self._async_set(False)


def open_until(hass: HomeAssistant, uid: str, on: bool | None) -> str | None:
    """When an open switch closes by itself, as ISO time."""
    until = async_timers(hass).until(uid) if on else None
    return None if until is None else dt_util.utc_from_timestamp(until).isoformat()


class _PolledSwitch(CoordinatorEntity, _RemoteSwitch):
    """A service whose state the poll knows."""

    def _state(self) -> ServiceState:
        raise NotImplementedError

    @property
    def is_on(self) -> bool | None:
        """On also with a problem: it is switched on and does not work."""
        state = self._state().state
        return None if state is None else state != OFF

    def _label_for_people(self) -> str:
        """„DuckDNS“ or, for one entry of it, „DuckDNS: home“."""
        words = self._attr_translation_placeholders
        return ": ".join(words[k] for k in ("service", "name") if words.get(k))

    def _change(self, kind: str, on: bool) -> Change:
        """For the list of changes; pressed "on" while on is no change."""
        return Change(
            kind=kind,
            ref=str(self.unique_id),
            name=self._label_for_people(),
            before=(not on) if self.is_on is None else self.is_on,
            after=on,
        )


class DdnsSwitch(_PolledSwitch):
    """The DDNS service of a router."""

    _attr_translation_key = "remote_service"
    _attr_icon = "mdi:dns-outline"

    def __init__(self, entry: Any, service: str) -> None:
        """No router call."""
        super().__init__(entry.runtime_data.coordinator)
        self._init(entry, ddns_uid(entry.entry_id))
        self._attr_translation_placeholders = {"service": service}

    def _state(self) -> ServiceState:
        return ddns_state(self.coordinator.data, time.time())

    async def _async_set(self, on: bool) -> None:
        async with async_manual_action(
            self.hass,
            self._entry.entry_id,
            ManualAction.SERVICE_START if on else ManualAction.SERVICE_STOP,
            TARGET_DDNS,
            self._context,
        ) as outcome:
            outcome.note(self._change(KIND_DDNS, on))
            await self._router_call(on)
        await self.coordinator.async_request_refresh()
        async_forget_vpn_status(self.hass)

    async def _router_call(self, on: bool) -> None:
        if on and not ddns_entries(self.coordinator.data):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="ddns_all_entries_off"
            )
        await self._entry.runtime_data.api.async_set_ddns(on)


class DdnsEntrySwitch(DdnsSwitch):
    """One DDNS entry; the others keep running."""

    _attr_translation_key = "ddns_entry"

    def __init__(self, entry: Any, section: str) -> None:
        """No router call."""
        super().__init__(entry, "")
        self._section = section
        self._init(entry, ddns_entry_uid(entry.entry_id, section))
        self._attr_translation_placeholders = {
            "service": ddns_service_name(self.coordinator.data),
            "name": section,
        }

    def _state(self) -> ServiceState:
        data = self.coordinator.data
        for item in ddns_known(data):
            if item.get("section") == self._section:
                return ddns_entry_state(item, data, time.time())
        return ServiceState(None)

    async def _router_call(self, on: bool) -> None:
        await self._entry.runtime_data.api.async_set_ddns_entry(self._section, on)


class _UsedSwitch(_TimedSwitch):
    """Is not switched off by accident while somebody uses it."""

    _in_use_key = "tunnel_in_use"
    _refused_at: float | None = None

    async def _connected(self) -> int:
        raise NotImplementedError

    def _what(self) -> str:
        raise NotImplementedError

    async def _refuse_while_used(self) -> None:
        """Whoever switches it off may be sitting at its other end."""
        try:
            used = await self._connected()
        except OpenWrtMethodNotFoundError:
            return  # this router never tells who is connected
        if not used:
            return
        now = time.monotonic()
        person = self._context is not None and self._context.user_id is not None
        if (
            person
            and self._refused_at is not None
            and now - self._refused_at <= CONFIRM_S
        ):
            return
        self._refused_at = now if person else None
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key=f"{self._in_use_key}{'' if person else '_automation'}",
            translation_placeholders={"tunnel": self._what(), "count": str(used)},
        )


class TunnelSwitch(_PolledSwitch, _UsedSwitch):
    """One WireGuard interface."""

    _attr_translation_key = "remote_service"
    _attr_icon = "mdi:vpn"

    def __init__(self, entry: Any, name: str) -> None:
        """No router call."""
        super().__init__(entry.runtime_data.coordinator)
        self._name = name
        self._label = f"{entry.title}: WireGuard {name}"
        self._init(entry, tunnel_uid(entry.entry_id, name))
        self._attr_translation_placeholders = {"service": f"WireGuard {name}"}

    def _state(self) -> ServiceState:
        return tunnels(self.coordinator.data).get(self._name, ServiceState(None))

    async def _async_set(self, on: bool) -> None:
        if not on:
            await self._refuse_while_used()
        await self._set_tunnel(on)

    async def _async_close(self) -> None:
        # The time was chosen: it ends for whoever is connected, too.
        await self._set_tunnel(False)

    async def _set_tunnel(self, on: bool) -> None:
        async with async_manual_action(
            self.hass,
            self._entry.entry_id,
            ManualAction.TUNNEL_UP if on else ManualAction.TUNNEL_DOWN,
            TARGET_WIREGUARD,
            self._context,
        ) as outcome:
            outcome.note(self._change(KIND_TUNNEL, on))
            await self._entry.runtime_data.api.async_set_tunnel(self._name, on)
        self._refused_at = None
        await self.coordinator.async_request_refresh()
        async_forget_vpn_status(self.hass)

    async def _connected(self) -> int:
        return await connected_peers(self.coordinator, self._name)

    def _what(self) -> str:
        return self._name


class PeerSwitch(_UsedSwitch):
    """One WireGuard access: a phone, a laptop or another home."""

    _attr_should_poll = False
    _attr_translation_key = "vpn_access"
    _attr_icon = "mdi:account-key"
    _in_use_key = "vpn_access_in_use"

    def __init__(self, entry: Any, controller: PeerController, key: str) -> None:
        """No router call."""
        self._controller = controller
        self._key = key
        self._name = controller.rows[key]["name"]
        self._label = f"{entry.title}: {self._name}"
        self._init(entry, peer_uid(entry.entry_id, key))
        self._attr_translation_placeholders = {"name": self._name}

    async def async_added_to_hass(self) -> None:
        """Follow the controller."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self._controller.async_add_listener(self.async_write_ha_state)
        )

    @property
    def available(self) -> bool:
        """The router answered and still has the access."""
        return self._controller.readable and self._key in self._controller.rows

    @property
    def is_on(self) -> bool | None:
        """As set on the router."""
        row = self._controller.rows.get(self._key)
        return None if row is None else row["enabled"]

    async def _connected(self) -> int:
        row = self._controller.rows.get(self._key)
        if row is None:
            return 0
        return await connected_peers(
            self._entry.runtime_data.coordinator, row["tunnel"], row["public_key"]
        )

    def _what(self) -> str:
        return self._name

    async def _async_set(self, on: bool) -> None:
        if not on:
            await self._refuse_while_used()
        await self._set_access(on)

    async def _async_close(self) -> None:
        # The time was chosen: it ends for whoever is connected, too.
        await self._set_access(False)

    async def _set_access(self, on: bool) -> None:
        try:
            await self._controller.async_set(self._key, on, self._context)
        except PeerGoneError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="vpn_access_gone"
            ) from err
        except OpenWrtAddressInUseError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="vpn_access_same_address"
            ) from err
        self._refused_at = None
        async_forget_vpn_status(self.hass)


class PortSwitch(_TimedSwitch):
    """One existing port forward."""

    _attr_should_poll = False
    _attr_translation_key = "port_forward"
    _attr_icon = "mdi:door"

    def __init__(self, entry: Any, controller: PortController, key: str) -> None:
        """No router call."""
        self._controller = controller
        self._key = key
        self._label = f"{entry.title}: {controller.rows[key]['name']}"
        self._init(entry, port_uid(entry.entry_id, key))
        self._attr_translation_placeholders = {"name": controller.rows[key]["name"]}

    async def async_added_to_hass(self) -> None:
        """Follow the controller."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self._controller.async_add_listener(self.async_write_ha_state)
        )

    @property
    def available(self) -> bool:
        """The router answered and still has the port forward."""
        return self._controller.readable and self._key in self._controller.rows

    @property
    def is_on(self) -> bool | None:
        """As set on the router."""
        row = self._controller.rows.get(self._key)
        return None if row is None else row["enabled"]

    async def _async_set(self, on: bool) -> None:
        try:
            await self._controller.async_set(self._key, on, self._context)
        except PortRuleGoneError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="port_forward_gone"
            ) from err


@callback
def _follow_peers(
    hass: HomeAssistant, entry: Any, async_add_entities: AddEntitiesCallback
) -> None:
    """A switch per WireGuard access; one that is gone takes its switch along."""
    controller = async_setup_peers(hass, entry)
    seen: set[str] = set()
    first = True

    @callback
    def _update() -> None:
        nonlocal first
        if not controller.readable:
            return
        rows = controller.rows
        if first or seen - set(rows):
            first = False
            seen.intersection_update(rows)
            kept = {peer_uid(entry.entry_id, key) for key in rows}
            prefix = peer_uid(entry.entry_id, "")
            _remove_entities(hass, entry.entry_id, prefix, kept)
            entry.async_create_background_task(
                hass,
                async_timers(hass).async_give_up(prefix, kept),
                f"{DOMAIN} ends of VPN accesses",
            )
        new = [key for key in rows if key not in seen]
        seen.update(new)
        if new:
            async_add_entities(PeerSwitch(entry, controller, key) for key in new)

    entry.async_on_unload(controller.async_add_listener(_update))


@callback
def _remove_entities(
    hass: HomeAssistant, entry_id: str, prefix: str, kept: set[str]
) -> None:
    registry = er.async_get(hass)
    for item in er.async_entries_for_config_entry(registry, entry_id):
        if item.unique_id.startswith(prefix) and item.unique_id not in kept:
            registry.async_remove(item.entity_id)


@callback
def async_setup_remote_switches(
    hass: HomeAssistant, entry: Any, async_add_entities: AddEntitiesCallback
) -> None:
    """Switches of the switch platform."""
    _follow_poll(
        entry,
        async_add_entities,
        lambda service: DdnsSwitch(entry, service),
        lambda name: TunnelSwitch(entry, name),
        lambda section: DdnsEntrySwitch(entry, section),
    )
    _follow_peers(hass, entry, async_add_entities)
    _when_ports_allowed(
        hass,
        entry,
        lambda controller: _follow_ports(hass, entry, controller, async_add_entities),
    )


@callback
def _when_ports_allowed(
    hass: HomeAssistant, entry: Any, start: Callable[[PortController], None]
) -> None:
    """Start now, or once the panel's assistant switches the option on."""
    started = False

    @callback
    def _start() -> None:
        nonlocal started
        if started or (controller := async_setup_ports(hass, entry)) is None:
            return
        started = True
        start(controller)

    _start()
    if not started:
        entry.async_on_unload(
            async_dispatcher_connect(hass, ports_allowed_signal(entry.entry_id), _start)
        )


@callback
def _follow_ports(
    hass: HomeAssistant,
    entry: Any,
    controller: PortController,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """A switch for each port forward the controller knows."""
    seen: set[str] = set()
    first = True

    @callback
    def _add() -> None:
        nonlocal first
        if not controller.readable:
            return
        # One that is gone takes its switch along.
        if first or seen - set(controller.rows):
            first = False
            seen.intersection_update(controller.rows)
            async_remove_port_entities(hass, entry.entry_id, controller.rows)
            entry.async_create_background_task(
                hass,
                async_forget_port_ends(hass, entry.entry_id, controller.rows),
                f"{DOMAIN} ends of port forwards",
            )
        new = [key for key in controller.rows if key not in seen]
        seen.update(new)
        if new:
            async_add_entities(PortSwitch(entry, controller, key) for key in new)

    _add()
    entry.async_on_unload(controller.async_add_listener(_add))


async def async_forget_port_ends(
    hass: HomeAssistant, entry_id: str, keep: Any = ()
) -> None:
    """A port forward without its switch does not close by time any more."""
    kept = {port_uid(entry_id, key) for key in keep}
    await async_timers(hass).async_give_up(port_uid(entry_id, ""), kept)


@callback
def async_remove_port_entities(
    hass: HomeAssistant, entry_id: str, keep: Any = None
) -> None:
    """Switches of port forwards that are gone; None: option off, all and the sensor."""
    kept = {port_uid(entry_id, key) for key in keep or ()}
    _remove_entities(hass, entry_id, port_uid(entry_id, ""), kept)
    if keep is None:
        _remove_entities(hass, entry_id, f"{entry_id}_remote_ports_status", set())
