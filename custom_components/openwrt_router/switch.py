"""Switch platform for the OpenWrt Router integration.

Creates one switch per detected WiFi SSID/interface.
The switch name is the SSID itself (e.g. "HomeNet", "HomeNet-5G", "Guest").

Turning a WiFi or service switch on or off runs through
``heal_guard.async_manual_action`` (Self-Healing, package K2): refused while
a Self-Healing repair holds the router's lock, otherwise unchanged, with
the lock held for the call and one Core audit entry.

Master router (follow_engine.py): a successful Wi-Fi write tells the
follow controller, which passes it on to follower routers when this router
is an active master; without master options that is a no-op.

Non-AP interfaces (1.58.2): a mesh, STA, ad-hoc or monitor wifi-iface keeps
its switch and unique_id, but is named after its role ("Mesh <mesh_id>",
"Uplink <ssid>"), sits in the config category, shows its mode and never
reaches the master router. Switching such an interface off can cut off a
router that hangs on it, so turning it off is refused unless the router's
option ``allow_link_off`` is on; turning it on always works.

Client list: matched by the kernel interface when the radio knows it,
otherwise by SSID and the band of the client's interface. With the same
SSID on two interfaces of the same band and no kernel interface, the
poll data cannot tell them apart: the list stays empty and
``connected_clients`` is None instead of showing the clients twice.
"""

from __future__ import annotations

import logging
import time
from typing import Any, ClassVar

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import OpenWrtConfigEntry
from .action_errors import action_failed, visible_action_errors
from .api import OpenWrtAPI
from .const import (
    CLIENT_KEY_CONNECTED_SINCE,
    CLIENT_KEY_DHCP_EXPIRES,
    CLIENT_KEY_HOSTNAME,
    CLIENT_KEY_IP,
    CLIENT_KEY_MAC,
    CLIENT_KEY_RADIO,
    CLIENT_KEY_SIGNAL,
    CLIENT_KEY_SSID,
    CONF_PROTOCOL,
    DEFAULT_PROTOCOL,
    DEFAULT_SERVICES,
    DOMAIN,
    LINK_RADIO_MODES,
    NON_AP_RADIO_MODES,
    OPTION_ALLOW_LINK_OFF,
    RADIO_KEY_BAND,
    RADIO_KEY_CHANNEL,
    RADIO_KEY_ENABLED,
    RADIO_KEY_IFNAME,
    RADIO_KEY_IFNAME_IS_SECTION,
    RADIO_KEY_IS_GUEST,
    RADIO_KEY_MESH_ID,
    RADIO_KEY_MODE,
    RADIO_KEY_SSID,
    RADIO_KEY_UCI_CHANNEL,
    RADIO_KEY_UCI_SECTION,
    url_scheme_for,
)
from .coordinator import OpenWrtCoordinator
from .follow_engine import async_after_manual_switch, follow_attributes
from .heal_guard import (
    TARGET_WIFI,
    ManualAction,
    async_manual_action,
)
from .issues import async_raise_link_off_blocked
from .net_entities import async_setup_switches as async_setup_intel_switches
from .pause_entities import async_setup_pause_switches

_LOGGER = logging.getLogger(__name__)


# One switch action per router at a time: Wi-Fi and service switches run
# uci commits and reloads on the router (quality scale "parallel-updates";
# before, async entities had no limit). State updates come from the
# coordinator or the engine (push), so this limits only the actions.
PARALLEL_UPDATES = 1

# Name prefix of a non-AP interface, by lower-cased mode (netifd and iwinfo
# vocabularies, see NON_AP_RADIO_MODES).
_ROLE_LABELS = {
    "sta": "Uplink",
    "client": "Uplink",
    "managed": "Uplink",
    "mesh": "Mesh",
    "mesh point": "Mesh",
    "adhoc": "Ad-hoc",
    "ad-hoc": "Ad-hoc",
    "ibss": "Ad-hoc",
    "monitor": "Monitor",
}

# Services of DEFAULT_SERVICES that run no daemon.
_SERVICES_WITHOUT_DAEMON = frozenset({"firewall"})


def _mode_of(radio: dict[str, Any], ap_interfaces: Any) -> str:
    """Lower-cased mode of a radio, else of its AP interface (same section).

    The SSH fallback's radios carry no mode; its AP list (built from the
    same ``uci show wireless``) does. Unknown stays "".
    """
    mode = str(radio.get(RADIO_KEY_MODE) or "").strip().lower()
    section = radio.get(RADIO_KEY_UCI_SECTION)
    if mode or not section or not isinstance(ap_interfaces, list):
        return mode
    for iface in ap_interfaces:
        if isinstance(iface, dict) and iface.get(RADIO_KEY_UCI_SECTION) == section:
            return str(iface.get(RADIO_KEY_MODE) or "").strip().lower()
    return ""


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenWrtConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up one WiFi switch per detected SSID.

    Iterates coordinator.data.wifi_radios and creates a switch for each
    radio/interface that has a known UCI section (required for writing).
    """
    coordinator: OpenWrtCoordinator = entry.runtime_data.coordinator
    api: OpenWrtAPI = entry.runtime_data.api

    entities: list[OpenWrtWifiSwitchEntity | OpenWrtServiceSwitch] = []
    wifi_switches: list[OpenWrtWifiSwitchEntity] = []

    @callback
    def _new_wifi_switches() -> list[OpenWrtWifiSwitchEntity]:
        """Switches for the networks of this poll that have none yet.

        A later poll can name the same networks differently (ubus, UCI and
        SSH report kernel ifnames, section names or ``@wifi-iface[n]``), and
        the name is the unique_id: 1.48.0-1.49.1 registered every switch
        twice that way. So nothing is added while a known switch is missing
        from the poll; a network that replaced another one needs a reload.
        """
        if not coordinator.data:
            return []
        known = [switch._get_current_radio() for switch in wifi_switches]
        if any(radio is None for radio in known):
            return []
        new: list[OpenWrtWifiSwitchEntity] = []
        for radio in coordinator.data.wifi_radios:
            if any(radio is current for current in known):
                continue
            uci_section = radio.get(RADIO_KEY_UCI_SECTION, "")
            ifname = radio.get(RADIO_KEY_IFNAME, "")
            if not uci_section and not ifname:
                _LOGGER.debug("Skipping radio %s – no UCI section or ifname", radio)
                continue
            new.append(
                OpenWrtWifiSwitchEntity(
                    coordinator=coordinator,
                    api=api,
                    entry=entry,
                    radio=radio,
                )
            )
        wifi_switches.extend(new)
        return new

    @callback
    def _add_new_wifi_switches() -> None:
        if new := _new_wifi_switches():
            async_add_entities(new)

    entities.extend(_new_wifi_switches())
    entry.async_on_unload(coordinator.async_add_listener(_add_new_wifi_switches))

    # --- Service switches (one per detected service) ---
    service_names: set[str] = set()

    @callback
    def _new_service_switches() -> list[OpenWrtServiceSwitch]:
        """Services seen for the first time, also in a later poll."""
        if not coordinator.data:
            return []
        detected = {s["name"] for s in coordinator.data.services}
        new = [
            name
            for name in DEFAULT_SERVICES
            if name in detected and name not in service_names
        ]
        service_names.update(new)
        return [
            OpenWrtServiceSwitch(
                coordinator=coordinator, api=api, entry=entry, service_name=name
            )
            for name in new
        ]

    @callback
    def _add_new_service_switches() -> None:
        if new := _new_service_switches():
            async_add_entities(new)

    entities.extend(_new_service_switches())
    entry.async_on_unload(coordinator.async_add_listener(_add_new_service_switches))

    async_add_entities(entities)
    _LOGGER.debug("Added %d OpenWrt switch entities", len(entities))
    # Network intelligence (P6): maintenance switch, state in the engine.
    async_setup_intel_switches(hass, entry.entry_id, async_add_entities)
    # Internet pause per device: one switch per chosen device (pause_engine
    # keeps it off until it is released).
    await async_setup_pause_switches(hass, entry, async_add_entities)


class OpenWrtWifiSwitchEntity(CoordinatorEntity[OpenWrtCoordinator], SwitchEntity):
    """Switch entity that enables/disables a single WiFi SSID via UCI.

    Entity name = SSID (e.g. "HomeNet", "HomeNet-5G").
    State is read from coordinator.data.wifi_radios.
    Control is sent via api.set_wifi_state(uci_section, enabled).
    """

    _attr_has_entity_name = False
    _attr_device_class = SwitchDeviceClass.SWITCH
    # Client list carries signal and DHCP remaining time, new on every poll.
    # The master router attributes ("follow"/"follows") stay recorded: they
    # change only when a follower's result changes.
    _unrecorded_attributes = frozenset({"clients"})

    def __init__(
        self,
        coordinator: OpenWrtCoordinator,
        api: OpenWrtAPI,
        entry: OpenWrtConfigEntry,
        radio: dict[str, Any],
    ) -> None:
        """Initialise the switch entity.

        Args:
            coordinator: Shared data coordinator.
            api: API client for write operations.
            entry: Config entry.
            radio: Radio descriptor dict from coordinator at setup time.
        """
        super().__init__(coordinator)
        self._api = api
        self._entry = entry

        # Stable identifiers used for lookups and unique_id
        self._uci_section: str = radio.get(RADIO_KEY_UCI_SECTION, "")
        self._ifname: str = radio.get(RADIO_KEY_IFNAME, "")
        self._band: str = radio.get(RADIO_KEY_BAND, "")
        self._is_guest: bool = radio.get(RADIO_KEY_IS_GUEST, False)
        self._ssid: str = radio.get(RADIO_KEY_SSID, "") or self._ifname

        # Stable unique ID: prefer UCI section, fallback to ifname
        uid_key = self._uci_section or self._ifname
        self._attr_unique_id = f"{entry.entry_id}_wifi_ssid_{uid_key}"

        # Role at setup (1.58.2): a non-AP interface (mesh, sta, ...) is
        # a configuration item, not an everyday Wi-Fi network. The
        # unique_id above stays as it was.
        data = coordinator.data
        self._mode: str = _mode_of(radio, getattr(data, "ap_interfaces", None))
        self._is_ap: bool = self._mode not in NON_AP_RADIO_MODES
        if not self._is_ap:
            self._attr_entity_category = EntityCategory.CONFIG

        # Entity name is computed dynamically via the name property so that
        # SSIDs fetched after setup (e.g. via luci-rpc fallback) are reflected.

        # Icon: star for guest networks, network for non-AP interfaces
        if not self._is_ap:
            self._attr_icon = "mdi:access-point-network"
        else:
            self._attr_icon = "mdi:wifi-star" if self._is_guest else "mdi:wifi"

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info to group this entity under the router device card."""
        router_info = self.coordinator.router_info
        release = router_info.get("release", {})
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry.entry_id)},
            name=router_info.get("hostname") or self._entry.title,
            manufacturer="OpenWrt",
            model=router_info.get("model", "OpenWrt Router"),
            sw_version=release.get("version", ""),
            configuration_url=(
                f"{url_scheme_for(self._entry.data.get(CONF_PROTOCOL, DEFAULT_PROTOCOL))}://"
                f"{self._entry.data['host']}:{self._entry.data['port']}"
            ),
        )

    def _current_mode(self, radio: dict[str, Any] | None) -> str:
        """Mode from the current poll, else the one seen at setup.

        Attribute, name, client list and the master-router block follow a
        mode changed on the router at once; the entity category only on the
        next reload.
        """
        data = self.coordinator.data
        mode = _mode_of(radio, getattr(data, "ap_interfaces", None)) if radio else ""
        return mode or self._mode

    @property
    def name(self) -> str:
        """Return entity name as 'SSID (Band)', updated whenever coordinator data changes."""
        radio = self._get_current_radio()
        ssid = (radio.get(RADIO_KEY_SSID, "") if radio else "") or self._ssid
        # Read band from current coordinator data; fall back to value captured at init
        band = (radio.get(RADIO_KEY_BAND, "") if radio else "") or self._band
        band_display = self._format_band(band)
        mode = self._current_mode(radio)
        if mode in NON_AP_RADIO_MODES:
            label = _ROLE_LABELS.get(mode, mode.capitalize())
            ident = (
                (radio.get(RADIO_KEY_MESH_ID, "") if radio else "")
                or (radio.get(RADIO_KEY_SSID, "") if radio else "")
                or self._uci_section
                or self._ifname
            )
            ssid = f"{label} {ident}".strip()
        return f"{ssid} ({band_display})" if band_display else ssid

    @property
    def is_on(self) -> bool | None:
        """Return True if the SSID is currently enabled."""
        radio = self._get_current_radio()
        if radio is None:
            return None
        return bool(radio.get(RADIO_KEY_ENABLED, False))

    @property
    def available(self) -> bool:
        """Return True if the coordinator has data and the radio is present."""
        return super().available and self._get_current_radio() is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional attributes including connected client list."""
        radio = self._get_current_radio()
        if radio is None:
            return {}

        ssid = radio.get(RADIO_KEY_SSID, "")
        mode = self._current_mode(radio)
        is_ap = mode not in NON_AP_RADIO_MODES
        # Non-AP interfaces serve no clients of their own.
        clients = self._get_clients_for_radio(radio) if ssid and is_ap else []

        attrs: dict[str, Any] = {
            "ssid": ssid,
            "band": radio.get(RADIO_KEY_BAND, ""),
            "ifname": radio.get(RADIO_KEY_IFNAME, ""),
            "uci_section": radio.get(RADIO_KEY_UCI_SECTION, ""),
            "is_guest": radio.get(RADIO_KEY_IS_GUEST, False),
            "mode": mode,
            "connected_clients": None if clients is None else len(clients),
            "clients": clients or [],
        }
        if radio.get(RADIO_KEY_MESH_ID):
            attrs["mesh_id"] = radio[RADIO_KEY_MESH_ID]
        if not is_ap:
            # Mesh / uplink: never a network that follows (no follow status).
            return attrs
        # Master router: {} unless this network follows or is followed.
        attrs.update(
            follow_attributes(
                self.hass,
                self._entry.entry_id,
                ssid,
                radio.get(RADIO_KEY_BAND, ""),
                radio.get(RADIO_KEY_ENABLED),
            )
        )
        return attrs

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable the SSID."""
        _LOGGER.debug(
            "Turning ON WiFi SSID %s (section=%s)", self._ssid, self._uci_section
        )
        if not self._uci_section:
            _LOGGER.warning(
                "Cannot enable WiFi: UCI section unknown for %s", self._ifname
            )
            raise action_failed(self._entry.title, "uci section unknown")
        with visible_action_errors(self._entry.title):
            async with async_manual_action(
                self.hass,
                self._entry.entry_id,
                ManualAction.WIFI_ENABLE,
                TARGET_WIFI,
                self._context,
            ) as outcome:
                ok = await self._api.set_wifi_state(self._uci_section, enabled=True)
                outcome.report(ok)
                if ok:
                    self._follow_after_switch(enabled=True)
        await self.coordinator.async_request_refresh()
        if not ok:
            raise action_failed(self._entry.title, f"wireless.{self._uci_section}")

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable the SSID."""
        _LOGGER.debug(
            "Turning OFF WiFi SSID %s (section=%s)", self._ssid, self._uci_section
        )
        if not self._uci_section:
            _LOGGER.warning(
                "Cannot disable WiFi: UCI section unknown for %s", self._ifname
            )
            raise action_failed(self._entry.title, "uci section unknown")
        self._refuse_link_off()
        with visible_action_errors(self._entry.title):
            async with async_manual_action(
                self.hass,
                self._entry.entry_id,
                ManualAction.WIFI_DISABLE,
                TARGET_WIFI,
                self._context,
            ) as outcome:
                ok = await self._api.set_wifi_state(self._uci_section, enabled=False)
                outcome.report(ok)
                if ok:
                    self._follow_after_switch(enabled=False)
        await self.coordinator.async_request_refresh()
        if not ok:
            raise action_failed(self._entry.title, f"wireless.{self._uci_section}")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _refuse_link_off(self) -> None:
        """Keep a mesh, uplink or ad-hoc link on unless the owner allowed it.

        Off, it can cut a router from the network, and then nobody can turn it
        on again from here. A person sees the error right away; an automation
        fails without anyone looking, so that case also opens a repair issue.
        """
        mode = self._current_mode(self._get_current_radio())
        if mode not in LINK_RADIO_MODES:
            return
        entry = self._entry
        if entry.options.get(OPTION_ALLOW_LINK_OFF) is True:
            return
        context = self._context
        if context is None or context.user_id is None:
            async_raise_link_off_blocked(
                self.hass, entry.entry_id, entry.title, self.name
            )
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="link_off_blocked",
            translation_placeholders={"router": entry.title, "network": self.name},
        )

    def _follow_after_switch(self, *, enabled: bool) -> None:
        """Master router hook: pass a successful write on (feature off: no-op).

        Called inside the guard, before the lock is released and the audit
        looks the user up, so the poll after this write never mistakes it for
        a change made on the router. Never raises.
        """
        if self.hass is None:
            return
        try:
            radio = self._get_current_radio()
            mode = self._current_mode(radio)
        except Exception:  # noqa: BLE001 - the write is done; never fail it here
            radio = None
            mode = self._mode
        if mode in NON_AP_RADIO_MODES:
            # Non-AP (mesh, uplink): never a network that follows.
            return
        ssid = (radio.get(RADIO_KEY_SSID, "") if radio else "") or self._ssid
        band = (radio.get(RADIO_KEY_BAND, "") if radio else "") or self._band
        async_after_manual_switch(
            self.hass, self._entry.entry_id, ssid, band, enabled, self._context
        )

    def _get_current_radio(self) -> dict[str, Any] | None:
        """Find the current radio data in coordinator by UCI section or ifname."""
        if not self.coordinator.data:
            return None

        # The UCI section is stable; interface names shift when an SSID is
        # added, so they only count when no radio has the section.
        for key, value in (
            (RADIO_KEY_UCI_SECTION, self._uci_section),
            (RADIO_KEY_IFNAME, self._ifname),
        ):
            for radio in self.coordinator.data.wifi_radios:
                if value and radio.get(key) == value:
                    return radio
        return None

    def _format_band(self, band: str) -> str:
        """Format band code to human-readable string.

        Args:
            band: Band code from ``OpenWrtAPI._detect_band`` ("2.4g", "5g",
                "6g" or "unknown"; UCI "2g"/"60g" are already normalised).

        Returns:
            Formatted band string (e.g. "2.4 GHz", "5 GHz") or empty string if unknown.
        """
        band_map = {
            "2.4g": "2.4 GHz",
            "5g": "5 GHz",
            "6g": "6 GHz",
        }
        return band_map.get(band, "")

    def _get_clients_for_radio(
        self, radio: dict[str, Any]
    ) -> list[dict[str, Any]] | None:
        """Return the enriched client list of this interface, None if unknown.

        Clients carry the kernel interface they are associated with
        (``radio``, from hostapd). Matching, from the poll data only:

        1. The radio knows its kernel interface (network.wireless, iwinfo
           paths): exactly the clients on that interface.
        2. Otherwise (UCI path, ifname empty or a section name): SSID, and
           the band of the client's interface from ``ap_interfaces`` must
           not differ from this radio's band. Without per-device iwinfo
           data (UCI fallback, e.g. Cudy) that band is unknown and the
           SSID alone decides, as before 1.58.2.
        3. Another AP interface of this router has the same SSID on the same
           band and neither has a kernel interface: the fixed channels of the
           config name the interfaces when they are exactly the channels in
           use (:meth:`_ifname_by_channel`), else None (no list) instead of a
           wrong one.

        Each entry contains name (hostname or MAC), mac, ip, signal,
        connected_since, and dhcp_expires (remaining time or empty string
        when unknown).
        """
        data = self.coordinator.data
        ssid = radio.get(RADIO_KEY_SSID, "")
        if not data or not ssid or radio.get(RADIO_KEY_ENABLED) is False:
            # A disabled interface serves nobody (its SSID twin may).
            return []
        band = radio.get(RADIO_KEY_BAND, "")
        known_band = band in ("2.4g", "5g", "6g")
        own_if = (
            ""
            if radio.get(RADIO_KEY_IFNAME_IS_SECTION)
            else str(radio.get(RADIO_KEY_IFNAME) or "")
        )
        band_of_if: dict[str, str] = {}
        ap_interfaces = getattr(data, "ap_interfaces", None)
        if not own_if:
            if self._shares_ssid_and_band(radio, data, ssid, band):
                own_if = self._ifname_by_channel(radio, data, ssid)
                if not own_if:
                    return None
            elif isinstance(ap_interfaces, list):
                for iface in ap_interfaces:
                    if not isinstance(iface, dict) or iface.get(
                        RADIO_KEY_IFNAME_IS_SECTION
                    ):
                        continue
                    name = iface.get(RADIO_KEY_IFNAME)
                    if name:
                        band_of_if[str(name)] = str(iface.get(RADIO_KEY_BAND) or "")
        result = []
        for client in data.clients:
            if client.get(CLIENT_KEY_SSID) != ssid:
                continue
            client_if = str(client.get(CLIENT_KEY_RADIO) or "")
            if own_if:
                if client_if != own_if:
                    continue
            elif known_band and band_of_if.get(client_if, band) not in (
                band,
                "",
                "unknown",
            ):
                continue
            mac: str = client.get(CLIENT_KEY_MAC, "")
            ip: str = client.get(CLIENT_KEY_IP, "")
            hostname: str = client.get(CLIENT_KEY_HOSTNAME, "")
            signal: int = client.get(CLIENT_KEY_SIGNAL, 0)
            connected_since: str = client.get(CLIENT_KEY_CONNECTED_SINCE, "")
            expires_ts: int = client.get(CLIENT_KEY_DHCP_EXPIRES, 0)
            dhcp_expires = self._format_dhcp_expires(expires_ts)
            result.append(
                {
                    "name": hostname or mac,
                    "mac": mac,
                    "ip": ip,
                    "signal_dbm": signal,
                    "connected_since": connected_since,
                    "dhcp_expires": dhcp_expires,
                }
            )
        return result

    @staticmethod
    def _ifname_by_channel(radio: dict[str, Any], data: Any, ssid: str) -> str:
        """Kernel interface of ``radio`` by its fixed channel, "" if unsure.

        Every enabled AP interface of this SSID must have its own fixed
        channel, and these must be exactly the channels the kernel
        interfaces of the SSID use now: a radio on "auto", moved by DFS or
        not up yet makes the whole picture unsure.
        """
        ap_interfaces = getattr(data, "ap_interfaces", None)
        if not isinstance(ap_interfaces, list):
            return ""
        configured = [
            r.get(RADIO_KEY_UCI_CHANNEL)
            for r in data.wifi_radios
            if r.get(RADIO_KEY_SSID) == ssid
            and r.get(RADIO_KEY_ENABLED) is not False
            and _mode_of(r, ap_interfaces) not in NON_AP_RADIO_MODES
        ]
        in_use = [
            (iface.get(RADIO_KEY_CHANNEL), iface.get(RADIO_KEY_IFNAME))
            for iface in ap_interfaces
            if isinstance(iface, dict)
            and iface.get(RADIO_KEY_SSID) == ssid
            and not iface.get(RADIO_KEY_IFNAME_IS_SECTION)
            and _mode_of(iface, None) not in NON_AP_RADIO_MODES
        ]
        by_channel = dict(in_use)
        if (
            None in configured
            or len(set(configured)) != len(configured)
            or len(by_channel) != len(in_use)
            or set(by_channel) != set(configured)
        ):
            return ""
        return str(by_channel.get(radio.get(RADIO_KEY_UCI_CHANNEL)) or "")

    def _shares_ssid_and_band(
        self, radio: dict[str, Any], data: Any, ssid: str, band: str
    ) -> bool:
        """True if another AP interface of this router has this SSID and band."""
        ap_interfaces = getattr(data, "ap_interfaces", None)
        section = radio.get(RADIO_KEY_UCI_SECTION)
        for other in data.wifi_radios:
            if other is radio or (
                section and other.get(RADIO_KEY_UCI_SECTION) == section
            ):
                continue
            if other.get(RADIO_KEY_SSID) != ssid:
                continue
            if other.get(RADIO_KEY_ENABLED) is False:
                continue  # a disabled twin has no clients to confuse
            if _mode_of(other, ap_interfaces) in NON_AP_RADIO_MODES:
                continue
            other_band = other.get(RADIO_KEY_BAND, "")
            if band in ("", "unknown") or other_band in ("", "unknown", band):
                return True
        return False

    @staticmethod
    def _format_dhcp_expires(expires_ts: int) -> str:
        """Convert a Unix expiry timestamp to a human-readable remaining time.

        Returns strings like "2h 14m", "45m", "<1m", or "" when unknown.
        """
        if not expires_ts:
            return ""
        remaining = int(expires_ts - time.time())
        if remaining <= 0:
            return "expired"
        hours, rem = divmod(remaining, 3600)
        minutes = rem // 60
        if hours > 0:
            return f"{hours}h {minutes}m"
        if minutes > 0:
            return f"{minutes}m"
        return "<1m"


class OpenWrtServiceSwitch(CoordinatorEntity[OpenWrtCoordinator], SwitchEntity):
    """Switch entity to start/stop a procd-managed OpenWrt service.

    State: True = service is running, False = stopped.
    Turn on  → rc/init start
    Turn off → rc/init stop
    """

    _attr_has_entity_name = False
    _attr_device_class = SwitchDeviceClass.SWITCH
    # Home Assistant leaves entities with a category out of actions on a whole
    # area or device and out of Assist's default exposure: "switch everything
    # off" must not stop the firewall, DHCP or the network of a router.
    _attr_entity_category = EntityCategory.CONFIG

    # Icon map for well-known services
    _SERVICE_ICONS: ClassVar[dict[str, str]] = {
        "dnsmasq": "mdi:dns",
        "dropbear": "mdi:console-network",
        "firewall": "mdi:wall-fire",
        "network": "mdi:lan",
        "uhttpd": "mdi:web",
        "wpad": "mdi:wifi-lock",
    }

    def __init__(
        self,
        coordinator: OpenWrtCoordinator,
        api: OpenWrtAPI,
        entry: OpenWrtConfigEntry,
        service_name: str,
    ) -> None:
        super().__init__(coordinator)
        self._api = api
        self._entry = entry
        self._service_name = service_name

        self._attr_unique_id = f"{entry.entry_id}_service_{service_name}"
        self._attr_name = f"Service: {service_name}"
        self._attr_icon = self._SERVICE_ICONS.get(service_name, "mdi:cog")

    @property
    def device_info(self) -> DeviceInfo:
        router_info = self.coordinator.router_info
        release = router_info.get("release", {})
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry.entry_id)},
            name=router_info.get("hostname") or self._entry.title,
            manufacturer="OpenWrt",
            model=router_info.get("model", "OpenWrt Router"),
            sw_version=release.get("version", ""),
            configuration_url=(
                f"{url_scheme_for(self._entry.data.get(CONF_PROTOCOL, DEFAULT_PROTOCOL))}://"
                f"{self._entry.data['host']}:{self._entry.data['port']}"
            ),
        )

    @property
    def is_on(self) -> bool | None:
        svc = self._get_service()
        if svc is None:
            return None
        return self._running(svc)

    def _running(self, svc: dict[str, Any]) -> bool | None:
        """Whether the service is on.

        The firewall script loads its rules and ends, so procd never has a
        running instance; it lists the service (without instances) from its
        start until its stop. Without that list the state is unknown.
        """
        running = bool(svc.get("running", False))
        if running or self._service_name not in _SERVICES_WITHOUT_DAEMON:
            return running
        instances = getattr(self.coordinator.data, "service_instances", None)
        return self._service_name in instances if isinstance(instances, dict) else None

    @property
    def available(self) -> bool:
        return super().available and self._get_service() is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        svc = self._get_service()
        if svc is None:
            return {}
        return {
            "enabled": svc.get("enabled", False),
            "running": self._running(svc),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        _LOGGER.debug("Starting service %s", self._service_name)
        with visible_action_errors(self._entry.title):
            async with async_manual_action(
                self.hass,
                self._entry.entry_id,
                ManualAction.SERVICE_START,
                self._service_name,
                self._context,
            ) as outcome:
                ok = await self._api.control_service(self._service_name, "start")
                outcome.report(ok)
        await self.coordinator.async_request_refresh()
        if not ok:
            raise action_failed(self._entry.title, f"start {self._service_name}")

    async def async_turn_off(self, **kwargs: Any) -> None:
        _LOGGER.debug("Stopping service %s", self._service_name)
        with visible_action_errors(self._entry.title):
            async with async_manual_action(
                self.hass,
                self._entry.entry_id,
                ManualAction.SERVICE_STOP,
                self._service_name,
                self._context,
            ) as outcome:
                ok = await self._api.control_service(self._service_name, "stop")
                outcome.report(ok)
        await self.coordinator.async_request_refresh()
        if not ok:
            raise action_failed(self._entry.title, f"stop {self._service_name}")

    def _get_service(self) -> dict[str, Any] | None:
        if not self.coordinator.data:
            return None
        for svc in self.coordinator.data.services:
            if svc.get("name") == self._service_name:
                return svc
        return None
