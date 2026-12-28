"""Device trackers for chosen devices on a network cable.

Nothing is created by itself: the user picks the devices in the options of a
router (``wired_presence_devices``); device_tracker.py calls
:func:`async_setup_wired_trackers`. The rules are in wired_presence.py.

The trackers have a unique_id of their own (``wired_<MAC>``), so the Wi-Fi
trackers, whose unique_id is the bare MAC, are never touched by this module.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from homeassistant.const import Platform
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import OpenWrtConfigEntry
from .const import (
    CLIENT_KEY_RANDOM_MAC,
    CLIENT_KEY_VENDOR,
    CONNECTION_TYPE_WIRED,
    CONNECTION_TYPE_WIRELESS,
    DOMAIN,
    PRESENCE_STALE_AFTER_S,
)
from .coordinator import OpenWrtCoordinator
from .device_tracker import (
    OpenWrtClientTrackerEntity,
    _is_stale,
    _mac_from_unique_id,
    _registry_name,
)
from .mac_utils import is_locally_administered
from .oui import lookup_vendor
from .topology_mesh import _build_known_router_index, _device_for_mac
from .wired_presence import (
    WiredSighting,
    address_book,
    away_after_minutes,
    has_port_table,
    normalize_mac,
    selected_macs,
    wifi_macs,
    wired_devices,
)

_LOGGER = logging.getLogger(__name__)

UNIQUE_ID_PREFIX = "wired_"
# MAC -> entry_id of the router entry that owns the wired tracker. Apart from
# the claim registry of the Wi-Fi trackers: the two never block each other.
_CLAIMED_KEY = f"{DOMAIN}_wired_tracker_claimed_macs"


def _coordinators(hass: HomeAssistant) -> dict[str, OpenWrtCoordinator]:
    """entry_id -> coordinator of every loaded router with current data."""
    found: dict[str, OpenWrtCoordinator] = {}
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        coordinator = getattr(getattr(entry, "runtime_data", None), "coordinator", None)
        if coordinator is None or _is_stale(coordinator) or not coordinator.data:
            continue
        found[entry.entry_id] = coordinator
    return found


def wired_choices(hass: HomeAssistant, entry_id: str) -> list[dict[str, str]]:
    """Choices for the options form of router ``entry_id``, sorted by name.

    Every device on a cable right now, seen by any router, plus the ones this
    entry has already chosen. Left out: the routers themselves, devices that
    have a Wi-Fi tracker, and devices chosen on another router entry.
    """
    entries = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if getattr(entry, "options", None) is not None
    ]
    chosen = {entry.entry_id: selected_macs(entry.options) for entry in entries}
    own = chosen.pop(entry_id, [])
    skip = {mac for macs in chosen.values() for mac in macs}
    registry = er.async_get(hass)
    names: dict[str, str] = {}
    for entry in entries:
        for item in er.async_entries_for_config_entry(registry, entry.entry_id):
            if item.domain != Platform.DEVICE_TRACKER:
                continue
            if (mac := _wired_mac(item.unique_id)) is not None:
                if name := item.name or _registry_name(item):
                    names[mac] = name
            elif (mac := _mac_from_unique_id(item.unique_id)) is not None:
                skip.add(mac)

    coordinators = _coordinators(hass)
    routers = [(eid, c.data) for eid, c in coordinators.items()]
    hosts = {entry.entry_id: str(entry.data.get("host", "")) for entry in entries}
    tokens, _meta = _build_known_router_index(
        [(eid, hosts.get(eid, ""), data) for eid, data in routers]
    )
    book = address_book(routers)
    skip |= {mac for token in tokens if (mac := normalize_mac(token))}
    router_hosts = {host for host in hosts.values() if host}
    skip |= {mac for mac, (_name, ip) in book.items() if ip in router_hosts}

    macs = {*own, *wired_devices(routers, skip)}
    devices = dr.async_get(hass)
    choices = []
    for mac in macs:
        hostname, ip = book.get(mac, (None, None))
        device = _device_for_mac(devices, dr.format_mac(mac))
        name = (
            names.get(mac)
            or (device.name_by_user or device.name if device else None)
            or hostname
        )
        label = " · ".join(
            part for part in (name or lookup_vendor(mac), ip, mac) if part
        )
        choices.append((name is None, label.casefold(), mac, label))
    return [{"value": mac, "label": label} for _n, _l, mac, label in sorted(choices)]


def _wired_mac(unique_id: str | None) -> str | None:
    """The MAC of a wired tracker's unique_id, None for any other tracker."""
    if not unique_id or not unique_id.startswith(UNIQUE_ID_PREFIX):
        return None
    return normalize_mac(unique_id.removeprefix(UNIQUE_ID_PREFIX))


@callback
def async_setup_wired_trackers(
    hass: HomeAssistant,
    entry: OpenWrtConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> tuple[CALLBACK_TYPE, CALLBACK_TYPE]:
    """Create the trackers of the chosen devices and follow the options.

    Returns two functions for the caller: one to run after every poll (it
    reads the choice again, so a change needs no reload) and one to run on
    unload (another router may track the devices then).
    A device taken off the list loses its entity and registry entry.
    """
    coordinator = entry.runtime_data.coordinator
    claimed: dict[str, str] = hass.data.setdefault(_CLAIMED_KEY, {})
    tracked: set[str] = set()
    last_choice: list[str] | None = None

    @callback
    def _sync() -> None:
        nonlocal last_choice
        choice = selected_macs(entry.options)
        if last_choice is None or choice != last_choice:
            last_choice = choice
            _drop_deselected(set(choice))
        new: list[OpenWrtWiredTrackerEntity] = []
        for mac in choice:
            # Chosen on two routers: the first one keeps the only entity.
            if mac in tracked or claimed.get(mac, entry.entry_id) != entry.entry_id:
                continue
            claimed[mac] = entry.entry_id
            tracked.add(mac)
            new.append(
                OpenWrtWiredTrackerEntity(coordinator, entry, mac, names.get(mac))
            )
        if new:
            async_add_entities(new)

    @callback
    def _drop_deselected(choice: set[str]) -> None:
        registry = er.async_get(hass)
        for item in list(er.async_entries_for_config_entry(registry, entry.entry_id)):
            if item.domain != Platform.DEVICE_TRACKER:
                continue
            mac = _wired_mac(item.unique_id)
            if mac is None:
                continue
            if mac in choice:
                names[mac] = _registry_name(item)
            else:
                registry.async_remove(item.entity_id)
        for mac in tracked - choice:
            _release(mac)
        tracked.intersection_update(choice)

    @callback
    def _release(mac: str) -> None:
        if claimed.get(mac) == entry.entry_id:
            del claimed[mac]

    @callback
    def _release_all() -> None:
        for mac in tracked:
            _release(mac)

    names: dict[str, str | None] = {}
    _sync()
    return _sync, _release_all


class OpenWrtWiredTrackerEntity(OpenWrtClientTrackerEntity):
    """Presence of one chosen device on a network cable.

    "home" while any loaded router has the MAC on a cable port, or lists it as
    a Wi-Fi client (some devices use one MAC for both). After the last
    sighting it stays home for the chosen number of minutes, because quiet
    devices such as printers drop out of the table between two packets.
    """

    def __init__(
        self,
        coordinator: OpenWrtCoordinator,
        entry: OpenWrtConfigEntry,
        mac: str,
        last_name: str | None = None,
    ) -> None:
        """Initialise the tracker."""
        super().__init__(coordinator, entry, mac, last_name)
        self._attr_unique_id = f"{UNIQUE_ID_PREFIX}{mac}"
        self._last_seen_at: float | None = None
        self._last_sighting: WiredSighting | None = None

    @property
    def unique_id(self) -> str:
        """Not the bare MAC: that one belongs to the Wi-Fi tracker."""
        return f"{UNIQUE_ID_PREFIX}{self._mac}"

    @property
    def entity_registry_enabled_default(self) -> bool:
        """The user asked for exactly this device, so it is always enabled."""
        return True

    def _routers(self) -> list[tuple[str, Any]]:
        """(entry_id, data) of the own router first, then all others."""
        found = _coordinators(self.hass) if self.hass is not None else {}
        if not _is_stale(self.coordinator) and self.coordinator.data:
            found = {self._entry.entry_id: self.coordinator, **found}
        return [(eid, coordinator.data) for eid, coordinator in found.items()]

    def _seen_now(self, routers: list[tuple[str, Any]]) -> bool:
        """Look the device up and remember a sighting."""
        sighting = wired_devices(routers).get(self._mac)
        if sighting is None and self._mac not in wifi_macs(routers):
            return False
        self._last_sighting = sighting
        self._last_seen_at = time.monotonic()
        self._last_seen_utc = dt_util.utcnow()
        self._missing_since = None
        return True

    def _present(self) -> bool:
        """Seen now, or missing for less than the chosen time."""
        if self._seen_now(self._routers()):
            return True
        if self._last_seen_at is None:
            return False
        now = time.monotonic()
        hold = away_after_minutes(self._entry.options) * 60
        if self._missing_since is None:
            self._missing_since = now
            if now - self._last_seen_at > PRESENCE_STALE_AFTER_S + hold:
                # The routers were away in between: no late "home".
                self._last_seen_at = None
                return False
        if now - self._missing_since < hold:
            return True
        self._last_seen_at = None
        return False

    @property
    def available(self) -> bool:
        """False while no router can say anything about its cable ports."""
        if not super().available:
            return False
        return self._present() or has_port_table(self._routers())

    @property
    def is_connected(self) -> bool:
        """Return True if the device counts as present."""
        return self._present()

    def _address(self) -> tuple[str | None, str | None]:
        return address_book(self._routers()).get(self._mac, (None, None))

    @property
    def name(self) -> str:
        """Host name from the DHCP leases, else the last known one, else MAC."""
        hostname = self._address()[0]
        if hostname:
            self._last_name = hostname
        return self._last_name or self._mac

    @property
    def hostname(self) -> str | None:
        """Return the DHCP host name if known."""
        return self._address()[0]

    @property
    def ip_address(self) -> str | None:
        """Return the IP address while the device is present."""
        return self._address()[1] if self._present() else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return where the device is connected."""
        present = self._present()
        attrs: dict[str, Any] = {
            "mac": self._mac,
            "connected": present,
            CLIENT_KEY_RANDOM_MAC: is_locally_administered(self._mac),
            CLIENT_KEY_VENDOR: lookup_vendor(self._mac),
        }
        if not present:
            return {**attrs, **self._last_seen_attribute()}
        sighting = self._last_sighting
        attrs["connection_type"] = (
            CONNECTION_TYPE_WIRED if sighting else CONNECTION_TYPE_WIRELESS
        )
        attrs["ip_address"] = self.ip_address or ""
        if sighting is not None:
            coordinator = _coordinators(self.hass).get(sighting.router_id)
            info = coordinator.router_info if coordinator is not None else {}
            attrs["connected_router"] = info.get("hostname", "")
            attrs["port"] = sighting.port
        return attrs
