"""Config flow for the OpenWrt Router integration."""

from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import logging
import re
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Final, NamedTuple

import voluptuous as vol
from homeassistant.config_entries import (
    SOURCE_IGNORE,
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import Context, callback
from homeassistant.data_entry_flow import InvalidData, section
from homeassistant.helpers.aiohttp_client import async_get_clientsession

# Selectors of the configuration manager options (plan 2026-11-18, section 2)
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
    TimeSelector,
)

from .acl_provisioning import ACL_FILE_PATH
from .api import (
    ADDRESS_NAME_UNKNOWN,
    ADDRESS_OPENWRT,
    OpenWrtAPI,
    OpenWrtAuthError,
    OpenWrtCertificateError,
    OpenWrtConnectionError,
    OpenWrtResponseError,
    OpenWrtRpcdSetupError,
    OpenWrtTimeoutError,
    async_check_address,
    async_probe_ubus,
)
from .const import (
    ABORT_DISCOVERY_ADDRESS,
    ABORT_DISCOVERY_OFF,
    ABORT_NOT_OPENWRT,
    ABORT_SWITCH_ALREADY_CONFIGURED,
    ABORT_SWITCH_PORTS_UNKNOWN,
    ABORT_SWITCH_REAUTH,
    ABORT_SWITCH_RECONFIGURE,
    AWAY_DELAY_MAX_S,
    AWAY_DELAY_MIN_S,
    CONF_COMMUNITY,
    CONF_DEVICE_KIND,
    CONF_EXTENDED_WIFI_SENSORS,
    CONF_PROTOCOL,
    CONF_SNMP_VERSION,
    CONF_SWITCH_BRIDGE_MAC,
    CONF_SWITCH_SYS_OBJECT_ID,
    CONF_TOPOLOGY_PANEL_ALL_USERS,
    CONF_TOPOLOGY_PORT_DEBUG,
    CONFIG_BACKUP_SCHEDULES,
    DEFAULT_ACL_AUTO_DEPLOY,
    DEFAULT_ALLOW_LINK_OFF,
    DEFAULT_AWAY_DELAY_S,
    DEFAULT_CONFIG_BACKUP_SCHEDULE,
    DEFAULT_CONFIG_BACKUP_TIME,
    DEFAULT_CONFIG_DRIFT_CHECK,
    DEFAULT_DDNS_ADDRESS_CHECK,
    DEFAULT_EXTENDED_WIFI_SENSORS,
    DEFAULT_FOLLOW_CATCH_UP,
    DEFAULT_PORT,
    DEFAULT_PORT_SWITCHES,
    DEFAULT_PROTOCOL,
    DEFAULT_RELEASE_CHECK,
    DEFAULT_SNMP_PORT,
    DEFAULT_SWITCH_SCAN_INTERVAL,
    DEFAULT_TOPOLOGY_PANEL_ALL_USERS,
    DEFAULT_TOPOLOGY_PORT_DEBUG,
    DEFAULT_USERNAME,
    DEFAULT_VPN_ADD_DEVICES,
    DEFAULT_VPN_EVENTS,
    DEVICE_KIND_ROUTER,
    DEVICE_KIND_ROUTER_GUIDED,
    DEVICE_KIND_SNMP_SWITCH,
    DOMAIN,
    ERROR_CANNOT_CONNECT,
    ERROR_CERTIFICATE_REJECTED,
    ERROR_INVALID_AUTH,
    ERROR_INVALID_HOST,
    ERROR_NAME_UNKNOWN,
    ERROR_ROUTER_SERVICE,
    ERROR_RPCD_SETUP,
    ERROR_SNMP_BAD_COMMUNITY,
    ERROR_SNMP_NO_ANSWER,
    ERROR_SNMP_OTHER_DEVICE,
    ERROR_SWITCH_GATEWAY_PORT,
    ERROR_TIMEOUT,
    ERROR_UNKNOWN,
    ERROR_WIRED_PRESENCE_MAC,
    LINE_MBIT_MAX,
    OPT_EXTENDED_WIFI_PREEXISTING,
    OPTION_ACL_AUTO_DEPLOY,
    OPTION_ALLOW_LINK_OFF,
    OPTION_AWAY_DELAY,
    OPTION_CONFIG_BACKUP_SCHEDULE,
    OPTION_CONFIG_BACKUP_TIME,
    OPTION_CONFIG_DRIFT_CHECK,
    OPTION_DDNS_ADDRESS_CHECK,
    OPTION_DISCOVERY_AUTO,
    OPTION_DISCOVERY_SUGGEST_OLD,
    OPTION_EXPORT_SECOND_ADMIN,
    OPTION_FOLLOW_ALIGN_NOW,
    OPTION_FOLLOW_CATCH_UP,
    OPTION_FOLLOW_FOLLOWERS,
    OPTION_FOLLOW_MASTER_ENABLED,
    OPTION_FOLLOW_NETWORKS,
    OPTION_LINE_DOWN_MBIT,
    OPTION_LINE_UP_MBIT,
    OPTION_LLM_ACTIONS_ENABLED,
    OPTION_LLM_CONNECTOR_ENABLED,
    OPTION_PORT_SWITCHES,
    OPTION_RELEASE_CHECK,
    OPTION_SELF_HEALING_ENABLED,
    OPTION_SWITCH_FDB_ENABLED,
    OPTION_SWITCH_GATEWAY_PORT,
    OPTION_SWITCH_PORT_MAP,
    OPTION_SWITCH_SCAN_INTERVAL,
    OPTION_TIME_MACHINE_CLIENTS,
    OPTION_TIME_MACHINE_ENABLED,
    OPTION_VPN_ADD_DEVICES,
    OPTION_VPN_EVENTS,
    OPTION_WIRED_PRESENCE_AWAY_MIN,
    OPTION_WIRED_PRESENCE_DEVICES,
    PROTOCOL_HTTP,
    PROTOCOL_HTTPS,
    PROTOCOL_HTTPS_INSECURE,
    SNMP_VERSION_2C,
    SWITCH_PORT_UNKNOWN,
    SWITCH_RUNTIME_ATTR,
    SWITCH_SCAN_INTERVAL_MAX,
    SWITCH_SCAN_INTERVAL_MIN,
    WIRED_PRESENCE_AWAY_MIN_MAX,
    WIRED_PRESENCE_AWAY_MIN_MIN,
    export_second_admin,
    is_switch_entry,
    line_mbit,
    normalise_switch_host,
    switch_unique_id,
    url_scheme_for,
)
from .core_models import DEFAULT_CONFIG_BACKUP_ENABLED, OPTION_CONFIG_BACKUP_ENABLED
from .discovery_model import (
    DISCOVERED_IP_PREFIX,
    discoverable_ipv4,
    discovery_enabled,
    known_fleet,
    normalize_mac,
)
from .extended_sensors import async_apply_extended_wifi_sensors
from .follow_model import (
    RouterView,
    WifiNet,
    default_networks,
    master_config,
    networks_of,
    offered_networks,
    selectable_followers,
    uplinks_of,
    validate_master_setup,
)
from .issues import async_clear_issue, link_off_blocked_issue_id
from .oui import lookup_vendor
from .setup_guide import (
    ERROR_PASSWORD_NOT_SET,
    ERROR_PASSWORD_STILL_MISSING,
    MIN_PASSWORD_LENGTH,
    REQUIRED_FEATURES,
    acl_commands,
    feature_list,
    install_commands,
    missing_features,
    parse_address,
    password_problem,
    system_name,
)
from .setup_inherit import inherited_options, settings_list
from .snmp_api import (
    DOT1D_BASE_BRIDGE_ADDRESS_OID,
    SnmpDeviceInfo,
    SnmpError,
    SnmpSwitchClient,
)
from .ssl_util import ssl_context_for_protocol
from .switch_model import MODELS as SWITCH_MODELS
from .topology_panel import async_update_topology_panel_access
from .wired_presence import away_after_minutes, normalize_selection, selected_macs

if TYPE_CHECKING:
    from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
    from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

_LOGGER = logging.getLogger(__name__)

# Grace periods around the ACL-deploy rpcd restart (tests patch these to 0).
_ACL_RECHECK_GRACE_S: float = 2.0
_ACL_LOGIN_RETRY_DELAY_S: float = 1.5
# OpenWrt's LAN address after a fresh installation, the guide's suggestion.
_FACTORY_ADDRESS = "192.168.1.1"


def _validate_host(host: str) -> str | None:
    """Validate host input against SSRF-prone values.

    Rejects loopback, link-local, and unspecified IP addresses, as well as
    hostnames containing characters outside the allowed set.

    Args:
        host: Raw host string from user input.

    Returns:
        An error key string if the host is invalid, or None if it is acceptable.
    """
    host = host.strip()
    if not host:
        return ERROR_INVALID_HOST
    try:
        addr = ipaddress.ip_address(host)
        if addr.is_loopback or addr.is_link_local or addr.is_unspecified:
            return ERROR_INVALID_HOST
        return None
    except ValueError:
        pass
    if not re.match(r"^[a-zA-Z0-9._\-]{1,253}$", host):
        return ERROR_INVALID_HOST
    return None


# Sections of the options form; every other field stays on top. Only the form
# is grouped: options are stored flat, as before.
# The last section applies to all routers together, the others to one router;
# the texts of the form say so. A field without a match goes to "router".
_OPTION_SECTIONS: Final[dict[str, tuple[str, ...]]] = {
    "router": (),
    "config_backup": ("config_",),
    "wifi": (CONF_EXTENDED_WIFI_SENSORS, "wifi_rf_"),
    "traffic": ("traffic_",),
    "expert": (OPTION_FOLLOW_MASTER_ENABLED, CONF_TOPOLOGY_PORT_DEBUG),
    "fleet": (
        OPTION_DISCOVERY_AUTO,
        CONF_TOPOLOGY_PANEL_ALL_USERS,
        "time_machine_",
        OPTION_SELF_HEALING_ENABLED,
        OPTION_LLM_CONNECTOR_ENABLED,
        OPTION_LLM_ACTIONS_ENABLED,
        OPTION_EXPORT_SECOND_ADMIN,
    ),
}
_OPTIONS_GUIDE_URL: Final = (
    "https://github.com/magicx78/ha-openwrt-router/blob/main/docs/router-options.md"
)
# The texts for connecting an AI stand in the README, German and English.
_LLM_PROMPT_URL: Final = (
    "https://github.com/magicx78/ha-openwrt-router/blob/main/README.md"
    "#-mit-ki-hilfe-installieren"
)


def _options_in_sections(schema: vol.Schema) -> vol.Schema:
    """The flat options schema with its fields grouped, all but one closed."""
    grouped: dict[str, dict[Any, Any]] = {name: {} for name in _OPTION_SECTIONS}
    for key, value in schema.schema.items():
        name = next(
            (n for n, keys in _OPTION_SECTIONS.items() if str(key).startswith(keys)),
            "router",
        )
        grouped[name][key] = value
    return vol.Schema(
        {
            vol.Required(name): section(
                vol.Schema(fields), {"collapsed": name != "router"}
            )
            for name, fields in grouped.items()
            if fields
        }
    )


def _options_flat(user_input: Mapping[str, Any]) -> dict[str, Any]:
    """The submitted form without its sections."""
    flat: dict[str, Any] = {}
    for key, value in user_input.items():
        if key in _OPTION_SECTIONS and isinstance(value, Mapping):
            flat.update(value)
        else:
            flat[key] = value
    return flat


class OpenWrtOptionsFlow(OptionsFlow):
    """Options flow — extended Wi-Fi sensors, topology debug and panel audience."""

    # Master router (P3): the init input, kept while the step follow_master
    # is open; nothing is applied or saved before that step is done.
    _follow_init_input: dict[str, Any] | None = None

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        opts = self.config_entry.options
        if user_input is not None:
            user_input = _options_flat(user_input)
        # --- Presence of cable devices: a typed MAC must be one; checked
        # before anything is applied or saved.
        if user_input is not None and OPTION_WIRED_PRESENCE_DEVICES in user_input:
            macs, invalid = normalize_selection(
                user_input[OPTION_WIRED_PRESENCE_DEVICES]
            )
            if invalid:
                # "base": the form does not show errors of fields in a section
                return self._show_init_form(
                    user_input, {"base": ERROR_WIRED_PRESENCE_MAC}
                )
            user_input = {**user_input, OPTION_WIRED_PRESENCE_DEVICES: macs}
        # --- end presence of cable devices
        # --- Master router (plan 2026-12-01, P3): box on -> a second step
        if (
            user_input is not None
            and user_input.get(OPTION_FOLLOW_MASTER_ENABLED) is True
            and self._follow_init_input is None
        ):
            self._follow_init_input = dict(user_input)
            return await self.async_step_follow_master()
        # --- end master router
        if user_input is not None:
            # Merge: async_create_entry replaces all options, internal keys too.
            new_opts = {**opts, **user_input}
            new_opts.pop(OPTION_DISCOVERY_SUGGEST_OLD, None)
            was_on = opts.get(CONF_EXTENDED_WIFI_SENSORS, DEFAULT_EXTENDED_WIFI_SENSORS)
            is_on = new_opts.get(
                CONF_EXTENDED_WIFI_SENSORS, DEFAULT_EXTENDED_WIFI_SENSORS
            )
            # Touch the entity registry only on an actual change.
            if is_on != was_on:
                new_opts[OPT_EXTENDED_WIFI_PREEXISTING] = (
                    async_apply_extended_wifi_sensors(
                        self.hass,
                        self.config_entry,
                        is_on,
                        opts.get(OPT_EXTENDED_WIFI_PREEXISTING, []),
                    )
                )
            # Apply the panel audience directly: an update listener would
            # clash with async_update_reload_and_abort in the reauth steps
            # (deprecated since HA 2026.6, an error from 2026.12).
            all_users = bool(
                new_opts.get(
                    CONF_TOPOLOGY_PANEL_ALL_USERS, DEFAULT_TOPOLOGY_PANEL_ALL_USERS
                )
            )
            try:
                await async_update_topology_panel_access(
                    self.hass, self.config_entry, all_users
                )
            except Exception:
                # Options are still saved; the next entry setup applies them.
                _LOGGER.warning(
                    "Could not apply the topology panel access option",
                    exc_info=True,
                )
            # Same pattern for config_backup_enabled (1.44.0): applied to the
            # enterprise core directly, no update listener, no reload.
            if OPTION_CONFIG_BACKUP_ENABLED in user_input:
                _apply_config_backup_option(
                    self.hass,
                    self.config_entry,
                    new_opts.get(OPTION_CONFIG_BACKUP_ENABLED) is True,
                    user_id=self.context.get("user_id"),
                )
            # --- Traffic Analytics (Phase K): applied to the fleet engine
            # directly (no update listener, no reload); never raises.
            if any(key in user_input for key in _TRAFFIC_OPTION_KEYS):
                from .traffic_engine import async_apply_traffic_options

                await async_apply_traffic_options(
                    self.hass, self.config_entry.entry_id, new_opts
                )
            # --- end Traffic Analytics
            # --- Discovery of new routers: ONE switch for the fleet.
            if OPTION_DISCOVERY_AUTO in user_input:
                on = new_opts.get(OPTION_DISCOVERY_AUTO) is not False
                new_opts[OPTION_DISCOVERY_AUTO] = on
                _write_discovery_through(self.hass, self.config_entry, on)
            # --- end discovery
            # --- Network Time Machine (Phase A): ONE switch for the fleet.
            # The value is written through to every other router entry, so
            # all entries agree; no update listener, no reload, never raises.
            if OPTION_TIME_MACHINE_ENABLED in user_input:
                on = new_opts.get(OPTION_TIME_MACHINE_ENABLED) is True
                new_opts[OPTION_TIME_MACHINE_ENABLED] = on
                _write_time_machine_through(self.hass, self.config_entry, on)
            # Phases B/C: the separate client switch (also one for the fleet),
            # then the running index follows both switches (no reload).
            if OPTION_TIME_MACHINE_CLIENTS in user_input:
                clients = new_opts.get(OPTION_TIME_MACHINE_CLIENTS) is True
                new_opts[OPTION_TIME_MACHINE_CLIENTS] = clients
                _write_time_machine_through(
                    self.hass, self.config_entry, clients, OPTION_TIME_MACHINE_CLIENTS
                )
            if (
                OPTION_TIME_MACHINE_ENABLED in user_input
                or OPTION_TIME_MACHINE_CLIENTS in user_input
            ):
                from .tm_engine import async_apply_time_machine_options

                await async_apply_time_machine_options(
                    self.hass,
                    on=new_opts.get(OPTION_TIME_MACHINE_ENABLED) is True,
                    clients=new_opts.get(OPTION_TIME_MACHINE_CLIENTS) is True,
                )
            # --- end Network Time Machine
            # --- Self-Healing (Phase 7, C1): ONE switch for the fleet, on by
            # default; written through to every other router entry and
            # applied to the running engine directly (no reload, never raises).
            if OPTION_SELF_HEALING_ENABLED in user_input:
                heal_on = new_opts.get(OPTION_SELF_HEALING_ENABLED) is True
                new_opts[OPTION_SELF_HEALING_ENABLED] = heal_on
                _write_self_healing_through(self.hass, self.config_entry, heal_on)
                await _apply_self_healing_option(self.hass, heal_on)
            # --- end Self-Healing
            # --- LLM connector (v1, read only): ONE switch for the fleet, off
            # by default; written through to every other router entry and
            # applied directly (no reload, never raises).
            if OPTION_LLM_CONNECTOR_ENABLED in user_input:
                llm_on = new_opts.get(OPTION_LLM_CONNECTOR_ENABLED) is True
                # Actions never stay armed behind a connector that is off.
                llm_acts = llm_on and new_opts.get(OPTION_LLM_ACTIONS_ENABLED) is True
                llm_options = {
                    OPTION_LLM_CONNECTOR_ENABLED: llm_on,
                    OPTION_LLM_ACTIONS_ENABLED: llm_acts,
                }
                new_opts.update(llm_options)
                _write_llm_connector_through(self.hass, self.config_entry, llm_options)
                await _apply_llm_connector_option(self.hass, llm_on, llm_acts)
            # --- end LLM connector
            # --- Export only with a second admin: ONE switch for the fleet,
            # off by default; read with every request, so nothing to apply.
            if OPTION_EXPORT_SECOND_ADMIN in user_input:
                second = new_opts.get(OPTION_EXPORT_SECOND_ADMIN) is True
                new_opts[OPTION_EXPORT_SECOND_ADMIN] = second
                _write_export_second_admin_through(self.hass, self.config_entry, second)
            if new_opts.get(OPTION_ALLOW_LINK_OFF) is True:
                async_clear_issue(
                    self.hass, link_off_blocked_issue_id(self.config_entry.entry_id)
                )
            # Port switches and VPN events start and stop with the entry: save first, so the
            # reload sees the new value; the flow then saves the same again.
            if any(
                (new_opts.get(key) is True) != (opts.get(key) is True)
                for key in (OPTION_PORT_SWITCHES, OPTION_VPN_EVENTS)
            ):
                entries = self.hass.config_entries
                entries.async_update_entry(self.config_entry, options=new_opts)
                entries.async_schedule_reload(self.config_entry.entry_id)
            return self.async_create_entry(title="", data=new_opts)
        return self._show_init_form()

    def _show_init_form(
        self,
        user_input: dict[str, Any] | None = None,
        errors: dict[str, str] | None = None,
    ) -> ConfigFlowResult:
        """The options form; ``user_input`` keeps the entries after an error."""
        opts = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_EXTENDED_WIFI_SENSORS,
                    default=opts.get(
                        CONF_EXTENDED_WIFI_SENSORS, DEFAULT_EXTENDED_WIFI_SENSORS
                    ),
                ): bool,
                vol.Optional(
                    CONF_TOPOLOGY_PORT_DEBUG,
                    default=opts.get(
                        CONF_TOPOLOGY_PORT_DEBUG, DEFAULT_TOPOLOGY_PORT_DEBUG
                    ),
                ): bool,
                vol.Optional(
                    CONF_TOPOLOGY_PANEL_ALL_USERS,
                    default=opts.get(
                        CONF_TOPOLOGY_PANEL_ALL_USERS, DEFAULT_TOPOLOGY_PANEL_ALL_USERS
                    ),
                ): bool,
            }
        )
        if _offer_config_backup_option(self.hass, opts):
            schema = schema.extend(
                {
                    vol.Optional(
                        OPTION_CONFIG_BACKUP_ENABLED,
                        default=opts.get(
                            OPTION_CONFIG_BACKUP_ENABLED, DEFAULT_CONFIG_BACKUP_ENABLED
                        )
                        is True,
                    ): bool,
                }
            )
            # --- Configuration manager options (plan 2026-11-18, section 2):
            # shown together with config_backup_enabled; read on every
            # schedule tick, so no update listener and no reload.
            schema = schema.extend(_config_manager_option_fields(opts))
            schema = schema.extend(_export_second_admin_field(self.hass, opts))
            # --- end configuration manager options
        # --- WiFi RF Intelligence (1.48.0): always offered, all off by
        # default; read on every poll, so no update listener and no reload.
        schema = schema.extend(_wifi_rf_option_fields(opts))
        # --- end WiFi RF Intelligence
        # --- Traffic Analytics (Phase K): always offered, off by default.
        schema = schema.extend(_traffic_option_fields(opts))
        # --- end Traffic Analytics
        # --- Network Time Machine (Phase A): always offered, off by default;
        # the form shows the fleet state (on while any router has it on).
        schema = schema.extend(_time_machine_option_fields(self.hass, opts))
        # --- end Network Time Machine
        # --- Self-Healing (Phase 7, C1): always offered, on by default; the
        # form shows the fleet state (off while any router has it off).
        schema = schema.extend(_self_healing_option_fields(self.hass, opts))
        # --- end Self-Healing
        # --- Discovery of new routers: one switch for all, on by default;
        # read after every poll and by every discovery flow, no reload.
        schema = schema.extend(_discovery_option_fields(self.hass))
        # --- end discovery
        # Presence: read by the device trackers at every update, no reload.
        schema = schema.extend(
            {
                vol.Optional(
                    OPTION_AWAY_DELAY,
                    default=opts.get(OPTION_AWAY_DELAY, DEFAULT_AWAY_DELAY_S),
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=AWAY_DELAY_MIN_S, max=AWAY_DELAY_MAX_S),
                )
            }
        )
        # The tariff of the line: empty (0) by default; read whenever the
        # panel asks for the network, no reload.
        schema = schema.extend(
            {
                vol.Optional(key, default=line_mbit(opts.get(key))): vol.All(
                    vol.Coerce(int), vol.Range(min=0, max=LINE_MBIT_MAX)
                )
                for key in (OPTION_LINE_DOWN_MBIT, OPTION_LINE_UP_MBIT)
            }
        )
        # Mesh and uplink switches: read at every switch action, no reload.
        schema = schema.extend(
            {
                vol.Optional(
                    OPTION_ALLOW_LINK_OFF,
                    default=opts.get(OPTION_ALLOW_LINK_OFF, DEFAULT_ALLOW_LINK_OFF)
                    is True,
                ): bool
            }
        )
        # Port forwards as switches: off by default; read when the entry is
        # loaded, so saving a change reloads it (async_step_init).
        schema = schema.extend(
            {
                vol.Optional(
                    OPTION_PORT_SWITCHES,
                    default=opts.get(OPTION_PORT_SWITCHES, DEFAULT_PORT_SWITCHES)
                    is True,
                ): bool
            }
        )
        # Remote access: events when a device connects over WireGuard, off by
        # default (reload as above); the check of the DDNS address, on by
        # default, reads its option at every check.
        schema = schema.extend(
            {
                vol.Optional(
                    OPTION_VPN_EVENTS,
                    default=opts.get(OPTION_VPN_EVENTS, DEFAULT_VPN_EVENTS) is True,
                ): bool,
                vol.Optional(  # read with every request
                    OPTION_VPN_ADD_DEVICES,
                    default=opts.get(OPTION_VPN_ADD_DEVICES, DEFAULT_VPN_ADD_DEVICES)
                    is True,
                ): bool,
                vol.Optional(
                    OPTION_DDNS_ADDRESS_CHECK,
                    default=opts.get(
                        OPTION_DDNS_ADDRESS_CHECK, DEFAULT_DDNS_ADDRESS_CHECK
                    )
                    is not False,
                ): bool,
            }
        )
        # --- Hint on new OpenWrt releases: per router, on by default; read
        # after every poll, no listener, no reload.
        schema = schema.extend(
            {
                vol.Optional(
                    OPTION_RELEASE_CHECK,
                    default=opts.get(OPTION_RELEASE_CHECK, DEFAULT_RELEASE_CHECK)
                    is not False,
                ): bool
            }
        )
        # --- end release hint
        # --- Setup guide: per router, on by default; read at the next start
        # of the entry.
        schema = schema.extend(
            {
                vol.Optional(
                    OPTION_ACL_AUTO_DEPLOY,
                    default=opts.get(OPTION_ACL_AUTO_DEPLOY, DEFAULT_ACL_AUTO_DEPLOY)
                    is not False,
                ): bool
            }
        )
        # --- end setup guide
        # --- Master router (plan 2026-12-01, P3): one box, off by default;
        # on, the step follow_master asks for the followers and networks.
        schema = schema.extend(
            {
                vol.Optional(
                    OPTION_FOLLOW_MASTER_ENABLED,
                    default=opts.get(OPTION_FOLLOW_MASTER_ENABLED) is True,
                ): bool
            }
        )
        # --- end master router
        # --- LLM connector (v1): only offered when Home Assistant has the
        # LLM classes it needs; the form shows the fleet state.
        schema = schema.extend(_llm_connector_option_fields(self.hass, opts))
        # --- end LLM connector
        # --- Presence of cable devices: none chosen by default; read again
        # after every poll (wired_tracker.py), no listener, no reload.
        schema = schema.extend(
            _wired_presence_option_fields(self.hass, self.config_entry)
        )
        # --- end presence of cable devices
        if user_input is not None:
            schema = self.add_suggested_values_to_schema(schema, user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=_options_in_sections(schema),
            errors=errors or {},
            description_placeholders={
                "guide_url": _OPTIONS_GUIDE_URL,
                "prompturl": _LLM_PROMPT_URL,
            },
        )

    async def async_step_follow_master(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Master router: followers, networks, catch-up, align once (P3).

        Saving runs the init step with its kept input plus these fields, so
        every other option is applied exactly as without this step. Leaving
        this step unfinished saves nothing.
        """
        entry = self.config_entry
        opts = entry.options
        try:
            from .follow_engine import async_prepare_follow

            await async_prepare_follow(self.hass)
        except Exception:  # noqa: BLE001 - the live uplinks still apply
            _LOGGER.debug("Uplink memory not loaded")
        fleet = _follow_fleet(self.hass)
        master_nets = networks_of(_entry_data(entry))
        stored = master_config(opts)
        errors: dict[str, str] = {}
        if user_input is not None:
            followers = [str(f) for f in user_input.get(OPTION_FOLLOW_FOLLOWERS) or []]
            networks = [str(n) for n in user_input.get(OPTION_FOLLOW_NETWORKS) or []]
            errors = validate_master_setup(
                entry.entry_id,
                followers,
                networks,
                fleet.views,
                fleet.uplinks,
                keep=stored.followers,
            )
            if not errors:
                data = {
                    **(self._follow_init_input or {}),
                    OPTION_FOLLOW_MASTER_ENABLED: True,
                    OPTION_FOLLOW_FOLLOWERS: followers,
                    OPTION_FOLLOW_NETWORKS: networks,
                    OPTION_FOLLOW_CATCH_UP: user_input.get(
                        OPTION_FOLLOW_CATCH_UP, DEFAULT_FOLLOW_CATCH_UP
                    )
                    is True,
                }
                if self._follow_init_input is None:
                    self._follow_init_input = {}
                result = await self.async_step_init(data)
                if user_input.get(OPTION_FOLLOW_ALIGN_NOW) is True:
                    _follow_align_now(
                        self.hass, entry, result.get("data"), self.context
                    )
                return result
        # a stored follower not loaded now (setup retry) stays chosen
        selectable = selectable_followers(
            entry.entry_id, fleet.views, keep=stored.followers
        )
        if user_input is not None:
            chosen = [str(f) for f in user_input.get(OPTION_FOLLOW_FOLLOWERS) or []]
            nets = [str(n) for n in user_input.get(OPTION_FOLLOW_NETWORKS) or []]
            catch_up = user_input.get(OPTION_FOLLOW_CATCH_UP) is True
        else:
            # deleted or taken followers drop out here and on the next save
            chosen = [f for f in stored.followers if f in selectable]
            nets = list(stored.networks) or default_networks(master_nets)
            catch_up = stored.catch_up
        offered = offered_networks(master_nets)
        network_options = [
            {"value": ssid, "label": _follow_network_label(ssid, master_nets)}
            for ssid in [*offered, *(n for n in nets if n not in offered)]
        ]
        schema = vol.Schema(
            {
                vol.Optional(OPTION_FOLLOW_FOLLOWERS, default=chosen): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            {"value": eid, "label": fleet.titles.get(eid, eid)}
                            for eid in selectable
                        ],
                        multiple=True,
                        mode=SelectSelectorMode.LIST,
                    )
                ),
                vol.Optional(OPTION_FOLLOW_NETWORKS, default=nets): SelectSelector(
                    SelectSelectorConfig(
                        options=network_options,
                        multiple=True,
                        mode=SelectSelectorMode.LIST,
                    )
                ),
                vol.Optional(OPTION_FOLLOW_CATCH_UP, default=catch_up): bool,
                vol.Optional(OPTION_FOLLOW_ALIGN_NOW, default=False): bool,
            }
        )
        not_offered = [
            fleet.titles[eid]
            for eid in fleet.titles
            if eid != entry.entry_id and eid not in selectable
        ]
        return self.async_show_form(
            step_id="follow_master",
            data_schema=schema,
            errors=errors,
            description_placeholders={
                "master": _plain(entry.title),
                "not_offered": ", ".join(not_offered) or "-",
            },
        )


# --- Managed SNMP switch (1.54.0, package 3) ---
# SNMP test of the setup dialog: one try per request plus one retry, 2 s
# each (tests patch these down; the kit answers on 127.0.0.1).
_SNMP_TEST_TIMEOUT_S: float = 2.0
_SNMP_TEST_RETRIES: int = 1
# Device texts shown in the confirmation step and used as the entry title:
# short and without characters that the dialog's Markdown would interpret.
_PLAIN_MAX = 64
# "!" stays: it only means something before "[", which goes (FRITZ!Box).
_MARKDOWN_CHARS = frozenset("*_`[]()<>#|\\~{}")
# Identity keys of a switch entry: replaced as a whole on a connection
# change, never carried over from the old device.
_SWITCH_IDENTITY_KEYS = (CONF_SWITCH_SYS_OBJECT_ID, CONF_SWITCH_BRIDGE_MAC)


def _clean(text: Any, limit: int = _PLAIN_MAX) -> str:
    """A device-supplied text made safe for Markdown; "" when nothing is left."""
    if not isinstance(text, str):
        return ""
    cleaned = "".join(
        ch for ch in text if ch.isprintable() and ch not in _MARKDOWN_CHARS
    ).strip()
    return cleaned[:limit].strip()


def _plain(text: Any, limit: int = _PLAIN_MAX) -> str:
    """Like :func:`_clean`, with "–" for nothing (a value in the dialog)."""
    return _clean(text, limit) or "–"


def _switch_title(info: SnmpDeviceInfo | None, host: str) -> str:
    """Entry title: the cleaned sysName (capped), else the address."""
    return (_clean(info.sys_name) if info is not None else "") or host


def _switch_model(info: SnmpDeviceInfo | None) -> str | None:
    """The model by exact sysObjectID (switch_model.MODELS), None if unknown.

    sysName is NOT the model: the owner can rename the switch.
    """
    if info is None or not info.sys_object_id:
        return None
    return SWITCH_MODELS.get(info.sys_object_id)


def _bridge_mac(value: Any) -> str | None:
    """dot1dBaseBridgeAddress as "aa:bb:cc:dd:ee:ff"; None unless 6 bytes, not 0."""
    raw = getattr(value, "value", None)
    if getattr(value, "kind", None) != "octets" or not isinstance(raw, bytes):
        return None
    if len(raw) != 6 or not any(raw):
        return None
    return ":".join(f"{b:02x}" for b in raw)


def _switch_entry_data(
    host: str,
    port: Any,
    community: Any,
    info: SnmpDeviceInfo | None,
    bridge_mac: str | None,
) -> dict[str, Any]:
    """Entry data of contract 7.2 plus the identity seen now (when known)."""
    data: dict[str, Any] = {
        CONF_DEVICE_KIND: DEVICE_KIND_SNMP_SWITCH,
        CONF_HOST: host,
        CONF_PORT: int(port),
        CONF_COMMUNITY: community,
        CONF_SNMP_VERSION: SNMP_VERSION_2C,
    }
    if info is not None and info.sys_object_id:
        data[CONF_SWITCH_SYS_OBJECT_ID] = info.sys_object_id
    if bridge_mac:
        data[CONF_SWITCH_BRIDGE_MAC] = bridge_mac
    return data


def _not_same_device(
    stored: Any, info: SnmpDeviceInfo | None, bridge_mac: str | None
) -> bool:
    """True unless every identity value the entry knows is reported again,
    unchanged. A stored value the device no longer reports refuses too:
    unknown is not "the same". A value the entry never knew is not checked."""
    pairs = (
        (stored.get(CONF_SWITCH_SYS_OBJECT_ID), info.sys_object_id if info else None),
        (stored.get(CONF_SWITCH_BRIDGE_MAC), bridge_mac),
    )
    return any(old and new != old for old, new in pairs)


def _switch_with_bridge(hass: Any, bridge_mac: str | None, exclude: str | None) -> bool:
    """True when another switch entry stored this bridge MAC."""
    if not bridge_mac:
        return False
    return any(
        is_switch_entry(entry)
        and entry.entry_id != exclude
        and entry.data.get(CONF_SWITCH_BRIDGE_MAC) == bridge_mac
        for entry in hass.config_entries.async_entries(DOMAIN)
    )


def _switch_placeholders(host: str, info: SnmpDeviceInfo | None) -> dict[str, str]:
    """What the confirmation step shows (device texts made plain).

    ``name`` is the sysName (the owner's name for the switch); ``model`` is
    " (TL-SG3424)" when the sysObjectID is a known model, else empty.
    """
    if info is None:
        return {
            "host": host,
            "name": "–",
            "model": "",
            "description": "–",
            "interfaces": "–",
            "counters": "–",
        }
    model = _switch_model(info)
    return {
        "host": host,
        "name": _plain(info.sys_name),
        "model": f" ({_plain(model)})" if model else "",
        "description": _plain(info.sys_descr),
        "interfaces": str(info.if_number) if info.if_number is not None else "–",
        "counters": "64" if info.has_hc_counters else "32",
    }


def _switch_scan_interval_default(opts: Any) -> int:
    value = opts.get(OPTION_SWITCH_SCAN_INTERVAL, DEFAULT_SWITCH_SCAN_INTERVAL)
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not SWITCH_SCAN_INTERVAL_MIN <= value <= SWITCH_SCAN_INTERVAL_MAX
    ):
        return DEFAULT_SWITCH_SCAN_INTERVAL
    return value


def _switch_schema(host: str, port: Any, *, community_required: bool) -> vol.Schema:
    """Host and port keep what was typed; the community never does."""
    community_key = (
        vol.Required(CONF_COMMUNITY)
        if community_required
        else vol.Optional(CONF_COMMUNITY)
    )
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=host): str,
            vol.Required(CONF_PORT, default=port): vol.All(
                vol.Coerce(int), vol.Range(min=1, max=65535)
            ),
            community_key: TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD)
            ),
        }
    )


def _schema_checked(schema: vol.Schema, data: dict[str, Any]) -> dict[str, Any]:
    """Validate ``data`` the way Home Assistant validates a shown form.

    Used where fields reach a step without that step's form having been
    shown (router or switch fields posted straight to the ``user`` step).
    Defaults are filled and types converted; invalid data raises the same
    ``InvalidData`` (with the same ``schema_errors``) that Home Assistant's
    flow manager raised on main, where the router form WAS the user step.
    """
    try:
        return schema(data)
    except vol.Invalid as ex:
        raised = ex.errors if isinstance(ex, vol.MultipleInvalid) else [ex]
        schema_errors: dict[str, Any] = {}
        for error in raised:
            path = error.path
            if path and len(path) == 1 and path[0] in schema.schema:
                schema_errors[str(path[0])] = error.error_message
            else:
                schema_errors.setdefault("base", []).append(str(error))
        raise InvalidData(
            "Schema validation failed",
            path=ex.path,
            error_message=ex.error_message,
            schema_errors=schema_errors,
        ) from ex


async def _async_probe_switch(
    host: str, port: Any, community: Any
) -> tuple[SnmpDeviceInfo | None, str | None, str | None]:
    """(info, bridge MAC, error key) of one read-only SNMP test.

    Errors are logged by type only: no community, no library text.
    """
    try:
        client = SnmpSwitchClient(
            host,
            int(port),
            community,
            timeout=_SNMP_TEST_TIMEOUT_S,
            retries=_SNMP_TEST_RETRIES,
        )
    except (TypeError, ValueError):
        return None, None, ERROR_SNMP_BAD_COMMUNITY
    error: str | None = None
    info: SnmpDeviceInfo | None = None
    bridge: str | None = None
    try:
        info = await client.async_test_connection()
        values = await client.async_get(
            [DOT1D_BASE_BRIDGE_ADDRESS_OID], allow_missing=True
        )
        bridge = _bridge_mac(values.get(DOT1D_BASE_BRIDGE_ADDRESS_OID))
    except SnmpError as err:
        error = ERROR_SNMP_NO_ANSWER
        err_type = type(err).__name__
    except Exception as err:  # noqa: BLE001 - never a library text
        error = ERROR_UNKNOWN
        err_type = type(err).__name__
    if error is not None:
        _LOGGER.debug("Switch test %s:%s failed (%s)", host, port, err_type)
        return None, None, error
    return info, bridge, None


def _switch_error_field(error: str) -> str:
    return CONF_COMMUNITY if error == ERROR_SNMP_BAD_COMMUNITY else "base"


# --- port dialog of a switch (package 5b, contract 7.2) ---
# A gateway port name as the gateway spells it in port_stats ("lan2",
# "eth0.1", "lan@eth0"): letters, digits and . _ @ : -, at most 32 chars.
_GATEWAY_PORT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._@:-]{0,31}$")


def _stored_port_map(opts: Any) -> dict[str, int]:
    """The stored ``switch_port_map`` with only usable values (int > 0)."""
    raw = opts.get(OPTION_SWITCH_PORT_MAP)
    if not isinstance(raw, dict):
        return {}
    return {
        key: value
        for key, value in raw.items()
        if isinstance(key, str)
        and type(value) is int  # not bool
        and value > 0
    }


def _switch_ports(entry: Any) -> dict[int, str]:
    """ifIndex -> label of every port the loaded switch lists (snapshot 7.3).

    Empty while the entry is not loaded or has no snapshot. The label is
    ``"<ifIndex>: <ifName or ifDescr>"`` plus the alias, made plain.
    """
    runtime = getattr(entry, "runtime_data", None)
    snapshot = getattr(getattr(runtime, SWITCH_RUNTIME_ATTR, None), "data", None)
    rows = snapshot.get("ports") if isinstance(snapshot, dict) else None
    ports: dict[int, str] = {}
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        idx = row.get("if_index")
        if type(idx) is not int or idx <= 0 or idx in ports:
            continue
        label = f"{idx}: {_plain(row.get('name') or row.get('descr'))}"
        alias = _clean(row.get("alias"))
        ports[idx] = f"{label} ({alias})" if alias else label
    return dict(sorted(ports.items()))


def _router_port_fields(hass: Any) -> dict[str, str]:
    """Field key -> router entry_id, one field per router entry.

    The key is what the dialog shows as the field label (dynamic fields have
    no translation): the router's title, made plain; the host and then the
    entry_id are added when two routers would share a label. Sorted by
    label. Switch entries are not listed.
    """
    routers = sorted(
        (
            (_clean(entry.title) or _clean(str(entry.data.get(CONF_HOST, ""))), entry)
            for entry in hass.config_entries.async_entries(DOMAIN)
            if not is_switch_entry(entry)
        ),
        key=lambda item: (item[0].casefold(), item[1].entry_id),
    )
    fields: dict[str, str] = {}
    taken = {OPTION_SWITCH_GATEWAY_PORT}
    for label, entry in routers:
        key = label or entry.entry_id
        if key in taken:
            host = _clean(str(entry.data.get(CONF_HOST, "")))
            key = f"{key} ({host})" if host else key
        if key in taken:
            key = f"{label} ({entry.entry_id})"
        taken.add(key)
        fields[key] = entry.entry_id
    return fields


def _gateway_port_suggestions(hass: Any) -> list[str]:
    """Port names of the mesh's gateway; [] when unknown (never fails)."""
    try:
        from .topology_mesh import gateway_port_names

        return [
            name
            for name in gateway_port_names(hass)
            if name != SWITCH_PORT_UNKNOWN and _GATEWAY_PORT_RE.match(name)
        ]
    except Exception:  # the form never fails because of it
        _LOGGER.debug("Gateway port names unavailable", exc_info=True)
        return []


class SwitchOptionsFlow(OptionsFlowWithReload):
    """Options of a managed-switch entry: a small menu.

    * ``switch``: the poll interval (15-300 s, default 30) and, since
      1.57.0, ``switch_fdb_enabled`` (MAC table read, default on). New values are
      merged into the existing options: a write-through key stays, and a
      write-through never removes a switch key (it copies the other entry's
      options before setting its own key). ``OptionsFlowWithReload`` reloads
      the entry only when the options really changed, so the fleet switches
      (Time Machine, Self-Healing) written through to every entry never
      reload the switch, and the entry needs no update listener.
    * ``connection``: host, port and community. It lives here and not in a
      ``reconfigure`` step of the config flow, because Home Assistant offers
      "Reconfigure" on every entry of a domain whose flow has that step, so
      every router would show a menu item that only aborts.

    * ``ports`` (package 5b): which switch port each router is plugged into
      (``switch_port_map``: router entry_id -> ifIndex; the gateway's value
      names the switch port facing the gateway) and which gateway port the
      switch hangs on (``switch_gateway_port``), contract 7.2. The topology
      draws these as "configured" (eingetragen), never as measured.
    """

    _router_fields: dict[str, str] | None = None

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Menu: poll interval, connection or port assignment."""
        # own step id: "init" carries the router options texts
        return self.async_show_menu(
            step_id="switch_menu", menu_options=["switch", "connection", "ports"]
        )

    async def async_step_ports(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Owner's port assignment (contract 7.2), merged into the options.

        One choice per router entry: a port the switch lists, or "unknown"
        (the router leaves the map; ``None`` is never stored). A stored
        ifIndex the switch no longer lists stays selectable, so saving the
        dialog never drops it silently. The gateway port is one of the
        gateway's port names or a typed name; "unknown" (or nothing)
        removes it. The
        router fields of the form that was shown are kept, so a router added
        meanwhile cannot shift them. Router ids of deleted entries leave the
        map on save.
        """
        entry = self.config_entry
        opts = entry.options
        ports = _switch_ports(entry)
        if not ports:
            return self.async_abort(reason=ABORT_SWITCH_PORTS_UNKNOWN)
        stored = _stored_port_map(opts)
        for idx in stored.values():
            ports.setdefault(idx, f"{idx}: –")
        port_options = [
            {"value": SWITCH_PORT_UNKNOWN, "label": SWITCH_PORT_UNKNOWN},
            *(
                {"value": str(idx), "label": label}
                for idx, label in sorted(ports.items())
            ),
        ]
        stored_gw = opts.get(OPTION_SWITCH_GATEWAY_PORT)
        stored_gw = stored_gw if isinstance(stored_gw, str) and stored_gw else None
        errors: dict[str, str] = {}
        if self._router_fields is None:
            self._router_fields = _router_port_fields(self.hass)

        if user_input is not None:
            gw_port = (
                str(user_input.get(OPTION_SWITCH_GATEWAY_PORT) or "").strip()
                or SWITCH_PORT_UNKNOWN
            )
            if gw_port != SWITCH_PORT_UNKNOWN and not _GATEWAY_PORT_RE.match(gw_port):
                errors[OPTION_SWITCH_GATEWAY_PORT] = ERROR_SWITCH_GATEWAY_PORT
            else:
                port_map: dict[str, int] = {}
                for key, router_id in self._router_fields.items():
                    value = str(user_input.get(key, SWITCH_PORT_UNKNOWN))
                    if value.isascii() and value.isdigit() and int(value) in ports:
                        port_map[router_id] = int(value)
                new_opts = {**opts}
                new_opts.pop(OPTION_SWITCH_PORT_MAP, None)
                new_opts.pop(OPTION_SWITCH_GATEWAY_PORT, None)
                if port_map:
                    new_opts[OPTION_SWITCH_PORT_MAP] = dict(sorted(port_map.items()))
                if gw_port != SWITCH_PORT_UNKNOWN:
                    new_opts[OPTION_SWITCH_GATEWAY_PORT] = gw_port
                return self.async_create_entry(title="", data=new_opts)

        gw_choices = _gateway_port_suggestions(self.hass)
        if stored_gw and stored_gw not in gw_choices:
            gw_choices.append(stored_gw)
        gw_default = stored_gw or SWITCH_PORT_UNKNOWN
        if user_input is not None:
            gw_default = str(
                user_input.get(OPTION_SWITCH_GATEWAY_PORT, gw_default)
            ).strip()
        fields: dict[Any, Any] = {
            vol.Optional(OPTION_SWITCH_GATEWAY_PORT, default=gw_default): (
                SelectSelector(
                    SelectSelectorConfig(
                        options=[SWITCH_PORT_UNKNOWN, *gw_choices],
                        mode=SelectSelectorMode.DROPDOWN,
                        custom_value=True,
                        translation_key=OPTION_SWITCH_GATEWAY_PORT,
                    )
                )
            )
        }
        for key, router_id in self._router_fields.items():
            idx = stored.get(router_id)
            default = str(idx) if idx is not None else SWITCH_PORT_UNKNOWN
            if user_input is not None and key in user_input:
                default = str(user_input[key])
            fields[vol.Optional(key, default=default)] = SelectSelector(
                SelectSelectorConfig(
                    options=port_options,
                    mode=SelectSelectorMode.DROPDOWN,
                    translation_key=OPTION_SWITCH_PORT_MAP,
                )
            )
        return self.async_show_form(
            step_id="ports",
            data_schema=vol.Schema(fields),
            errors=errors,
            description_placeholders={"switch": _plain(entry.title)},
        )

    async def async_step_switch(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Poll interval (15-300 s, default 30) and the MAC table switch.

        ``switch_fdb_enabled`` (1.57.0, default on): read the switch's MAC
        table for the automatic port assignment. The coordinator reads it at
        setup; the switch entry reloads after the options are saved.
        """
        opts = self.config_entry.options
        if user_input is not None:
            new_opts = {**opts, **user_input}
            return self.async_create_entry(title="", data=new_opts)
        schema = vol.Schema(
            {
                vol.Required(
                    OPTION_SWITCH_SCAN_INTERVAL,
                    default=_switch_scan_interval_default(opts),
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(
                        min=SWITCH_SCAN_INTERVAL_MIN, max=SWITCH_SCAN_INTERVAL_MAX
                    ),
                ),
                vol.Required(
                    OPTION_SWITCH_FDB_ENABLED,
                    default=opts.get(OPTION_SWITCH_FDB_ENABLED) is not False,
                ): bool,
            }
        )
        return self.async_show_form(step_id="switch", data_schema=schema)

    async def async_step_connection(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change host, port or community of the switch.

        The same SNMP test as in the setup dialog. Identity rule: the new
        address must reach the same device; every sysObjectID and bridge MAC
        the entry stored must be reported again, unchanged (a value the
        device no longer reports refuses as well). An empty community keeps
        the stored one. On success entry data and unique_id change together
        (the identity keys are replaced, never carried over) and the entry
        reloads; the options stay as they are.
        """
        entry = self.config_entry
        errors: dict[str, str] = {}
        host = str(entry.data.get(CONF_HOST, ""))
        port = entry.data.get(CONF_PORT, DEFAULT_SNMP_PORT)
        if user_input is not None:
            host = normalise_switch_host(user_input.get(CONF_HOST, ""))
            port = user_input.get(CONF_PORT, DEFAULT_SNMP_PORT)
            community = user_input.get(CONF_COMMUNITY) or entry.data.get(CONF_COMMUNITY)
            host_error = _validate_host(host)
            if host_error:
                errors[CONF_HOST] = host_error
            else:
                new_uid = switch_unique_id(host, port)
                taken = self.hass.config_entries.async_entry_for_domain_unique_id(
                    DOMAIN, new_uid
                )
                if taken is not None and taken.entry_id != entry.entry_id:
                    return self.async_abort(reason=ABORT_SWITCH_ALREADY_CONFIGURED)
                info, bridge_mac, error = await _async_probe_switch(
                    host, port, community
                )
                if error is None and _not_same_device(entry.data, info, bridge_mac):
                    _LOGGER.info(
                        "Switch connection change refused: %s:%s is not the "
                        "same device",
                        host,
                        port,
                    )
                    error = ERROR_SNMP_OTHER_DEVICE
                if error is None and _switch_with_bridge(
                    self.hass, bridge_mac, entry.entry_id
                ):
                    return self.async_abort(reason=ABORT_SWITCH_ALREADY_CONFIGURED)
                if error is not None:
                    errors[_switch_error_field(error)] = error
                else:
                    data = {
                        k: v
                        for k, v in entry.data.items()
                        if k not in _SWITCH_IDENTITY_KEYS
                    }
                    data.update(
                        _switch_entry_data(host, port, community, info, bridge_mac)
                    )
                    self.hass.config_entries.async_update_entry(
                        entry, data=data, unique_id=new_uid
                    )
                    self.hass.config_entries.async_schedule_reload(entry.entry_id)
                    return self.async_abort(reason="connection_changed")
        return self.async_show_form(
            step_id="connection",
            data_schema=_switch_schema(host, port, community_required=False),
            errors=errors,
        )


# --- end managed SNMP switch


# --- Discovery of new routers ---
def _router_entries(hass: Any) -> list[Any]:
    """All entries of this integration, or none when they cannot be read."""
    try:
        entries = hass.config_entries.async_entries(DOMAIN)
    except Exception:  # noqa: BLE001 - the form never fails because of it
        return []
    return entries if isinstance(entries, list) else []


def _discovery_option_fields(hass: Any) -> dict[Any, Any]:
    """The switch for all routers; its default is the fleet state (on)."""
    on = discovery_enabled(_router_entries(hass))
    return {vol.Optional(OPTION_DISCOVERY_AUTO, default=on): bool}


def _write_discovery_through(hass: Any, entry: Any, on: bool) -> None:
    """Give every other router entry the same discovery switch value.

    Only entries whose value differs are updated, with all their other
    options kept. Errors are logged by type only and never stop the form.
    """
    for other in _router_entries(hass):
        if (
            other.entry_id == entry.entry_id
            or getattr(other, "source", None) == "ignore"
            or is_switch_entry(other)
        ):
            continue
        options = dict(getattr(other, "options", None) or {})
        # an entry without the option is on (the default)
        if (options.get(OPTION_DISCOVERY_AUTO) is not False) == on:
            continue
        options[OPTION_DISCOVERY_AUTO] = on
        try:
            hass.config_entries.async_update_entry(other, options=options)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "Discovery switch not written to another router (%s)",
                type(err).__name__,
            )


# --- end discovery


# --- Presence of devices on a network cable ---
def _wired_presence_option_fields(hass: Any, entry: Any) -> dict[Any, Any]:
    """Devices to track (choices or a typed MAC) and minutes until "away"."""
    chosen = selected_macs(entry.options)
    try:
        from .wired_tracker import wired_choices

        choices = wired_choices(hass, entry.entry_id)
    except Exception:  # the form never fails because of it
        _LOGGER.debug("Cable devices not readable", exc_info=True)
        choices = [{"value": mac, "label": mac} for mac in chosen]
    return {
        vol.Optional(OPTION_WIRED_PRESENCE_DEVICES, default=chosen): SelectSelector(
            SelectSelectorConfig(
                options=choices,
                multiple=True,
                custom_value=True,
                mode=SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Optional(
            OPTION_WIRED_PRESENCE_AWAY_MIN, default=away_after_minutes(entry.options)
        ): vol.All(
            NumberSelector(
                NumberSelectorConfig(
                    min=WIRED_PRESENCE_AWAY_MIN_MIN,
                    max=WIRED_PRESENCE_AWAY_MIN_MAX,
                    step=1,
                    unit_of_measurement="min",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Coerce(int),
        ),
    }


# --- end presence of devices on a network cable


# --- Network Time Machine (Phase A) ---
def _time_machine_option_fields(hass: Any, opts: Any) -> dict[Any, Any]:
    """The fleet-wide switch; its default is the fleet state."""
    try:
        from .tm_query import time_machine_enabled

        on = time_machine_enabled(hass)
    except Exception:  # noqa: BLE001 - the form never fails because of it
        on = False
    on = on or opts.get(OPTION_TIME_MACHINE_ENABLED) is True
    try:
        from .tm_engine import fleet_option

        clients = fleet_option(hass, OPTION_TIME_MACHINE_CLIENTS)
    except Exception:  # noqa: BLE001
        clients = False
    clients = clients or opts.get(OPTION_TIME_MACHINE_CLIENTS) is True
    return {
        vol.Optional(OPTION_TIME_MACHINE_ENABLED, default=on): bool,
        # Phase C: client histories, own switch, off by default (F3)
        vol.Optional(OPTION_TIME_MACHINE_CLIENTS, default=clients): bool,
    }


def _write_time_machine_through(
    hass: Any, entry: Any, on: bool, key: str = OPTION_TIME_MACHINE_ENABLED
) -> None:
    """Give every other router entry the same switch value (one fleet switch).

    Only entries whose value differs are updated, with all their other
    options kept. Errors are logged by type only and never stop the form.
    """
    try:
        entries = hass.config_entries.async_entries(DOMAIN)
    except Exception:  # noqa: BLE001
        return
    if not isinstance(entries, list):
        return
    for other in entries:
        if other.entry_id == entry.entry_id:
            continue
        options = dict(getattr(other, "options", None) or {})
        if (options.get(key) is True) == on:
            continue
        options[key] = on
        try:
            hass.config_entries.async_update_entry(other, options=options)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "Time Machine switch not written to another router (%s)",
                type(err).__name__,
            )


# --- end Network Time Machine


# --- Self-Healing (Phase 7, package C1) ---
def _self_healing_option_fields(hass: Any, opts: Any) -> dict[Any, Any]:
    """The fleet-wide switch; its default is the fleet state (on)."""
    try:
        from .heal_engine import self_healing_enabled

        on = self_healing_enabled(hass)
    except Exception:  # noqa: BLE001 - the form never fails because of it
        on = True
    on = on and opts.get(OPTION_SELF_HEALING_ENABLED) is not False
    return {vol.Optional(OPTION_SELF_HEALING_ENABLED, default=on): bool}


async def _apply_self_healing_option(hass: Any, on: bool) -> None:
    """Apply the switch to the running engine; the options are saved even
    when ``heal_engine`` cannot be imported (the value takes effect with
    the next setup then)."""
    try:
        from .heal_engine import async_apply_self_healing_option
    except Exception as err:  # noqa: BLE001 - the form never fails because of it
        _LOGGER.warning("Self-Healing option not applied (%s)", type(err).__name__)
        return
    await async_apply_self_healing_option(hass, on=on)


def _write_self_healing_through(hass: Any, entry: Any, on: bool) -> None:
    """Give every other router entry the same Self-Healing switch value.

    Only entries whose value differs are updated, with all their other
    options kept. Errors are logged by type only and never stop the form.
    """
    try:
        entries = hass.config_entries.async_entries(DOMAIN)
    except Exception:  # noqa: BLE001
        return
    if not isinstance(entries, list):
        return
    for other in entries:
        if other.entry_id == entry.entry_id:
            continue
        options = dict(getattr(other, "options", None) or {})
        # an entry without the option is on (the default)
        if (options.get(OPTION_SELF_HEALING_ENABLED) is not False) == on:
            continue
        options[OPTION_SELF_HEALING_ENABLED] = on
        try:
            hass.config_entries.async_update_entry(other, options=options)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "Self-Healing switch not written to another router (%s)",
                type(err).__name__,
            )


# --- end Self-Healing


# --- LLM connector (v1, read only; plan 2026-12-07) ---
def _llm_connector_option_fields(hass: Any, opts: Any) -> dict[Any, Any]:
    """The two fleet-wide switches, only when the capability gate passes;
    their defaults are the fleet state (off)."""
    try:
        from .llm_setup import (
            llm_actions_enabled,
            llm_capable,
            llm_connector_enabled,
        )

        if not llm_capable():
            return {}
        on = llm_connector_enabled(hass) is True
        acts = llm_actions_enabled(hass) is True
    except Exception:  # noqa: BLE001 - the form never fails because of it
        return {}
    on = on or opts.get(OPTION_LLM_CONNECTOR_ENABLED) is True
    return {
        vol.Optional(OPTION_LLM_CONNECTOR_ENABLED, default=on): bool,
        vol.Optional(OPTION_LLM_ACTIONS_ENABLED, default=acts): bool,
    }


async def _apply_llm_connector_option(hass: Any, on: bool, actions: bool) -> None:
    """Register or remove the LLM APIs now; the options are saved even when
    ``llm_setup`` cannot be imported (the next setup applies them)."""
    try:
        from .llm_setup import async_apply_llm_option
    except Exception as err:  # noqa: BLE001 - the form never fails because of it
        _LOGGER.warning("LLM connector option not applied (%s)", type(err).__name__)
        return
    await async_apply_llm_option(hass, on=on, actions=actions)


def _write_llm_connector_through(
    hass: Any, entry: Any, values: Mapping[str, bool]
) -> None:
    """Give every other router entry the same LLM connector switch values.

    Switch entries are skipped. Only entries whose value differs are
    updated, with all their other options kept. Errors are logged by type
    only and never stop the form.
    """
    try:
        entries = hass.config_entries.async_entries(DOMAIN)
    except Exception:  # noqa: BLE001
        return
    if not isinstance(entries, list):
        return
    for other in entries:
        if other.entry_id == entry.entry_id or is_switch_entry(other):
            continue
        options = dict(getattr(other, "options", None) or {})
        if all((options.get(k) is True) == on for k, on in values.items()):
            continue
        options.update(values)
        try:
            hass.config_entries.async_update_entry(other, options=options)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "LLM connector switch not written to another router (%s)",
                type(err).__name__,
            )


# --- end LLM connector


# --- Configuration manager options (plan 2026-11-18, section 2)
def _config_manager_option_fields(opts: Any) -> dict[Any, Any]:
    """Schedule, time and drift check of the configuration manager."""
    schedule = opts.get(OPTION_CONFIG_BACKUP_SCHEDULE, DEFAULT_CONFIG_BACKUP_SCHEDULE)
    if schedule not in CONFIG_BACKUP_SCHEDULES:
        schedule = DEFAULT_CONFIG_BACKUP_SCHEDULE
    at = opts.get(OPTION_CONFIG_BACKUP_TIME, DEFAULT_CONFIG_BACKUP_TIME)
    if not isinstance(at, str) or not at:
        at = DEFAULT_CONFIG_BACKUP_TIME
    drift = opts.get(OPTION_CONFIG_DRIFT_CHECK, DEFAULT_CONFIG_DRIFT_CHECK)
    return {
        vol.Optional(OPTION_CONFIG_BACKUP_SCHEDULE, default=schedule): SelectSelector(
            SelectSelectorConfig(
                options=list(CONFIG_BACKUP_SCHEDULES),
                mode=SelectSelectorMode.DROPDOWN,
                translation_key=OPTION_CONFIG_BACKUP_SCHEDULE,
            )
        ),
        vol.Optional(OPTION_CONFIG_BACKUP_TIME, default=at): TimeSelector(),
        vol.Optional(OPTION_CONFIG_DRIFT_CHECK, default=drift is not False): bool,
    }


def _export_second_admin_field(hass: Any, opts: Any) -> dict[Any, Any]:
    """The fleet-wide switch; its default is the fleet state (off)."""
    on = opts.get(OPTION_EXPORT_SECOND_ADMIN) is True
    with contextlib.suppress(Exception):  # the form never fails because of it
        on = on or export_second_admin(hass)
    return {vol.Optional(OPTION_EXPORT_SECOND_ADMIN, default=on): bool}


def _write_export_second_admin_through(hass: Any, entry: Any, on: bool) -> None:
    """Give every other router entry the same value.

    Only entries whose value differs are updated, with all their other
    options kept. Errors are logged by type only and never stop the form.
    """
    try:
        entries = hass.config_entries.async_entries(DOMAIN)
    except Exception:  # noqa: BLE001
        return
    if not isinstance(entries, list):
        return
    for other in entries:
        if other.entry_id == entry.entry_id or is_switch_entry(other):
            continue
        options = dict(getattr(other, "options", None) or {})
        if (options.get(OPTION_EXPORT_SECOND_ADMIN) is True) == on:
            continue
        options[OPTION_EXPORT_SECOND_ADMIN] = on
        try:
            hass.config_entries.async_update_entry(other, options=options)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "Second-admin switch not written to another router (%s)",
                type(err).__name__,
            )


# --- end configuration manager options


# --- WiFi RF Intelligence (1.48.0) ---
def _wifi_rf_option_fields(opts: Any) -> dict[Any, Any]:
    """Switches and cadence of the WiFi RF module, odd stored values fall back."""
    from .const import (
        DEFAULT_WIFI_RF_EVERY_N_POLLS,
        OPTION_WIFI_RF_EVERY_N_POLLS,
        WIFI_RF_EVERY_N_POLLS_MAX,
        WIFI_RF_EVERY_N_POLLS_MIN,
        WIFI_RF_SWITCH_OPTIONS,
    )

    fields: dict[Any, Any] = {
        vol.Optional(key, default=opts.get(key) is True): bool
        for key in WIFI_RF_SWITCH_OPTIONS
    }
    every = opts.get(OPTION_WIFI_RF_EVERY_N_POLLS, DEFAULT_WIFI_RF_EVERY_N_POLLS)
    if (
        isinstance(every, bool)
        or not isinstance(every, int)
        or not WIFI_RF_EVERY_N_POLLS_MIN <= every <= WIFI_RF_EVERY_N_POLLS_MAX
    ):
        every = DEFAULT_WIFI_RF_EVERY_N_POLLS
    fields[vol.Optional(OPTION_WIFI_RF_EVERY_N_POLLS, default=every)] = vol.All(
        vol.Coerce(int),
        vol.Range(min=WIFI_RF_EVERY_N_POLLS_MIN, max=WIFI_RF_EVERY_N_POLLS_MAX),
    )
    return fields


# --- end WiFi RF Intelligence


# --- Traffic Analytics (Phase K) ---
def _traffic_keys() -> tuple[str, ...]:
    from .const import OPTION_TRAFFIC_HISTORY_PROFILE, TRAFFIC_SWITCH_OPTIONS

    return (*TRAFFIC_SWITCH_OPTIONS, OPTION_TRAFFIC_HISTORY_PROFILE)


_TRAFFIC_OPTION_KEYS = _traffic_keys()


def _traffic_option_fields(opts: Any) -> dict[Any, Any]:
    """Switch, extra-call switches and history profile; odd values fall back."""
    from .const import (
        DEFAULT_TRAFFIC_HISTORY_PROFILE,
        OPTION_TRAFFIC_HISTORY_PROFILE,
        TRAFFIC_HISTORY_PROFILES,
        TRAFFIC_SWITCH_OPTIONS,
    )

    fields: dict[Any, Any] = {
        vol.Optional(key, default=opts.get(key) is True): bool
        for key in TRAFFIC_SWITCH_OPTIONS
    }
    profile = opts.get(OPTION_TRAFFIC_HISTORY_PROFILE, DEFAULT_TRAFFIC_HISTORY_PROFILE)
    if profile not in TRAFFIC_HISTORY_PROFILES:
        profile = DEFAULT_TRAFFIC_HISTORY_PROFILE
    fields[vol.Optional(OPTION_TRAFFIC_HISTORY_PROFILE, default=profile)] = (
        SelectSelector(
            SelectSelectorConfig(
                options=list(TRAFFIC_HISTORY_PROFILES),
                mode=SelectSelectorMode.DROPDOWN,
                translation_key=OPTION_TRAFFIC_HISTORY_PROFILE,
            )
        )
    )
    return fields


# --- end Traffic Analytics


def _offer_config_backup_option(hass: Any, opts: Any) -> bool:
    """Show ``config_backup_enabled`` once a configuration provider exists.

    Without a provider the switch has no effect (every config.* stays
    unavailable/no_provider), so it is only offered then, or while it is
    on (so it can always be turned off).
    """
    if opts.get(OPTION_CONFIG_BACKUP_ENABLED) is True:
        return True
    try:
        from .enterprise_core import async_get_core

        core = async_get_core(hass)
        return core is not None and core.manager.provider_id is not None
    except Exception:
        _LOGGER.debug(
            "Enterprise core not readable for the options form", exc_info=True
        )
        return False


def _apply_config_backup_option(
    hass: Any, entry: ConfigEntry, enabled: bool, *, user_id: str | None = None
) -> None:
    """Hand the option to the running core (logged on failure, never raises).

    A change is audited by the core (security ring) with the submitting
    user when the flow context names one (Home Assistant's options flow
    usually does not; the event then says ``actor_known`` False).
    """
    try:
        from .core_models import Actor, ActorKind
        from .enterprise_core import async_get_core

        core = async_get_core(hass)
        if core is None:
            _LOGGER.info(
                "Configuration backup option for %s is applied at the next setup",
                entry.entry_id,
            )
            return  # applied by ensure_entry at the next setup
        actor = (
            Actor(kind=ActorKind.USER, user_id=user_id)
            if isinstance(user_id, str) and user_id
            else None
        )
        rid = core.registry.router_id_for_entry(entry.entry_id)
        if not core.registry.set_config_enabled(entry.entry_id, enabled):
            return
        if rid:
            core.manager.on_config_option_changed(rid, enabled, actor=actor)
        else:
            core.manager.audit_config_option_changed(None, enabled, actor=actor)
    except Exception:
        _LOGGER.warning(
            "Could not apply the configuration backup option", exc_info=True
        )


# --- Master router (plan 2026-12-01, P3): the step follow_master ---
# Band labels of the network choice (dynamic options have no translation).
_BAND_LABELS = {"2.4g": "2.4 GHz", "5g": "5 GHz", "6g": "6 GHz", "60g": "60 GHz"}


class _FollowFleet(NamedTuple):
    """What the step follow_master needs to know about the fleet."""

    views: list[RouterView]
    titles: dict[str, str]  # router entry_id -> plain title, switches left out
    uplinks: set[str]  # SSIDs a loaded router uses as its uplink (AK6)


def _entry_data(entry: Any) -> Any:
    """The coordinator data of a loaded router entry, else None."""
    coordinator = getattr(getattr(entry, "runtime_data", None), "coordinator", None)
    return getattr(coordinator, "data", None)


def _follow_fleet(hass: Any) -> _FollowFleet:
    """Every entry of the domain as the follow rules see it (never fails)."""
    views: list[RouterView] = []
    titles: dict[str, str] = {}
    uplinks: set[str] = set()
    for entry in hass.config_entries.async_entries(DOMAIN):
        if is_switch_entry(entry):
            views.append(RouterView(entry.entry_id, is_router=False, loaded=False))
            continue
        loaded = getattr(entry, "state", None) is ConfigEntryState.LOADED
        views.append(
            RouterView(
                entry.entry_id,
                loaded=loaded,
                config=master_config(getattr(entry, "options", None)),
            )
        )
        titles[entry.entry_id] = _plain(entry.title) or entry.entry_id
        if loaded:
            try:
                uplinks |= uplinks_of(_entry_data(entry))
            except Exception:  # noqa: BLE001 - odd data never breaks the form
                _LOGGER.debug("Uplinks of %s unreadable", entry.entry_id)
    # and every uplink a router ever reported, loaded now or not (review 2)
    try:
        from .follow_engine import known_uplinks

        uplinks |= known_uplinks(hass)
    except Exception:  # noqa: BLE001 - the live uplinks still apply
        _LOGGER.debug("Uplink memory unreadable")
    return _FollowFleet(views, titles, uplinks)


def _follow_network_label(ssid: str, master_nets: list[WifiNet]) -> str:
    """``SSID (2.4 GHz, 5 GHz)`` for a network of the master, else the SSID."""
    bands = sorted({n.band for n in master_nets if n.ssid == ssid and n.band})
    if not bands:
        return ssid
    return f"{ssid} ({', '.join(_BAND_LABELS.get(b, b) for b in bands)})"


def _follow_align_now(hass: Any, entry: Any, options: Any, flow_context: Any) -> None:
    """F6: store the new options at once, then align the followers once.

    The flow manager stores the same options again right after this step
    (no change then). Only queues commands; the writes run in the
    background like any other pass-on. Never raises.
    """
    try:
        from .follow_engine import async_get_follow_controller

        controller = async_get_follow_controller(hass)
        if controller is None or not isinstance(options, dict):
            return
        hass.config_entries.async_update_entry(entry, options=dict(options))
        user_id = (
            flow_context.get("user_id") if isinstance(flow_context, dict) else None
        )
        queued = controller.align_now(entry.entry_id, Context(user_id=user_id))
        _LOGGER.info(
            "Master router %s: aligning the followers once (%d network(s))",
            entry.entry_id,
            queued,
        )
    except Exception:  # the options are saved either way
        _LOGGER.warning("Master router: aligning the followers failed", exc_info=True)


# --- end master router


# The choice before a login (guide and discovery): use the connection the probe
# found, or set everything by hand. Only in the dialog, never stored. What
# was found has one value per transport, so the label can say what it means.
_CONNECTION = "connection"
_CONNECTION_FOUND_HTTP = "found_http"
_CONNECTION_FOUND_HTTPS = "found_https"
_CONNECTION_MANUAL = "manual"


def _connection_field(protocol: str) -> dict[Any, Any]:
    """How the router that was found is reached, stated before the password."""
    found = (
        _CONNECTION_FOUND_HTTP if protocol == PROTOCOL_HTTP else _CONNECTION_FOUND_HTTPS
    )
    return {
        vol.Required(_CONNECTION, default=found): SelectSelector(
            SelectSelectorConfig(
                options=[found, _CONNECTION_MANUAL],
                mode=SelectSelectorMode.LIST,
                translation_key=_CONNECTION,
            )
        )
    }


def _login_schema(username: str) -> vol.Schema:
    """User name and password for a router whose address is known."""
    return vol.Schema(
        {
            vol.Required(CONF_USERNAME, default=username): str,
            # may stay empty: a new router has no password yet (no_password)
            vol.Optional(CONF_PASSWORD, default=""): TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD)
            ),
        }
    )


def _found_login_schema(protocol: str, username: str) -> vol.Schema:
    """The login for a router that was found: how it is reached comes first."""
    return vol.Schema({**_connection_field(protocol), **_login_schema(username).schema})


def _login_target(host: str, port: int, protocol: str) -> dict[str, str]:
    """Where the login goes, for the text of the form."""
    return {
        "address": f"{url_scheme_for(protocol)}://{host}:{port}",
        "port": str(port),
    }


_SETTINGS_FROM = "settings_from"
_SETTINGS_DEFAULTS = "defaults"
_NEW_PASSWORD = "new_password"
_NEW_PASSWORD_REPEAT = "new_password_repeat"


def _password_field() -> TextSelector:
    return TextSelector(
        TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="new-password")
    )


class OpenWrtConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow for OpenWrt Router.

    Steps:
        user → guide_address → guide_login → checklist → create entry
        user → router (all fields by hand) → checklist → create entry
        user → snmp_switch → snmp_switch_confirm → create entry (1.54.0)
        dhcp / zeroconf / integration_discovery → discovery_confirm →
        checklist → create entry (1.56.0)

    ``checklist`` only reads and shows one of the ``rights_*`` steps. The
    router is changed by ``rights_setup`` alone, which runs only when the
    owner picks it (docs/setup-guide.md).

    ``reconfigure`` changes the login of a router that is already set up.
    Home Assistant offers it on every entry of the domain; on a switch it only
    points to the options, where its connection is changed
    (``SwitchOptionsFlow``).

    The unique_id is derived from the router's host:port (see
    :meth:`_compute_unique_id`). Host-based identity guarantees that routers at
    different (static) IPs are always treated as separate entries — identical
    hardware (e.g. multiple Cudy WR3000) that reports the same or an empty MAC
    in ``system board`` can therefore no longer collide into a false
    ``already_configured`` abort. Re-adding the same host is still rejected as a
    duplicate; a router moved to a new IP counts as a new entry (acceptable for
    the static-IP router setups this integration targets).
    """

    VERSION = 2
    # Minor 2: legacy dynamic-sensor disable is a one-time migration
    # (see async_migrate_entry); new entries skip it.
    MINOR_VERSION = 2

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> OpenWrtOptionsFlow | SwitchOptionsFlow:
        """Return the options flow handler (switch entries get their own)."""
        if is_switch_entry(config_entry):
            return SwitchOptionsFlow()
        return OpenWrtOptionsFlow()

    def __init__(self) -> None:
        """Initialize the config flow."""
        super().__init__()
        self._board_info: dict[str, Any] = {}
        # None: the router could not be checked
        self._capabilities: dict[str, bool] | None = None
        # rights file (setup guide): in place after the owner chose it, and
        # what was missing before that
        self._acl_in_place = False
        self._missing_before: frozenset[str] = frozenset()
        # address the guide found (host, port, protocol), presets the forms
        self._guide: dict[str, Any] = {}
        self._user_data: dict[str, Any] = {}
        self._switch_data: dict[str, Any] = {}
        self._switch_info: SnmpDeviceInfo | None = None
        # options of the new entry, and what it takes over (setup_inherit)
        self._entry_options: dict[str, Any] = {}
        self._inherited: dict[str, Any] = {}
        # discovered address, probe result and card name (1.56.0)
        self._discovery: dict[str, Any] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """First step: a router with the guide, a router by hand, or a switch.

        A form with one choice (``device_kind``), not a menu: a menu result
        has the type ``menu``, and the flow tests and scripts that open the
        user step expect a form. Called WITH router fields (scripts, tests,
        ``async_init`` with data, or a REST client posting the router form
        to this step) it forwards them to :meth:`async_step_router`, so the
        router form keeps working as before; an error is then shown on the
        ``router`` step.

        Such fields never passed the router (or switch) form's schema, so
        they are checked against it here, as Home Assistant did on main
        where the router form was this step: defaults filled, types
        converted, invalid data refused with the same ``InvalidData``.
        """
        if user_input is not None:
            kind = user_input.get(CONF_DEVICE_KIND, DEVICE_KIND_ROUTER_GUIDED)
            fields = {k: v for k, v in user_input.items() if k != CONF_DEVICE_KIND}
            if kind == DEVICE_KIND_SNMP_SWITCH:
                if CONF_HOST not in fields:
                    return await self.async_step_snmp_switch()
                checked = _schema_checked(
                    _switch_schema("", DEFAULT_SNMP_PORT, community_required=True),
                    fields,
                )
                return await self.async_step_snmp_switch(checked)
            if CONF_HOST not in fields:
                if kind == DEVICE_KIND_ROUTER_GUIDED:
                    return await self.async_step_guide_address()
                return await self.async_step_router()
            checked = _schema_checked(self._build_user_schema(None), fields)
            return await self.async_step_router(checked)
        schema = vol.Schema(
            {
                vol.Required(CONF_DEVICE_KIND, default=DEVICE_KIND_ROUTER_GUIDED): (
                    SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                DEVICE_KIND_ROUTER_GUIDED,
                                DEVICE_KIND_ROUTER,
                                DEVICE_KIND_SNMP_SWITCH,
                            ],
                            mode=SelectSelectorMode.LIST,
                            translation_key=CONF_DEVICE_KIND,
                        )
                    )
                ),
            },
            # router fields posted straight to this step pass through
            extra=vol.ALLOW_EXTRA,
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_router(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Router form (the user step up to 1.53.x, unchanged).

        Presents a form asking for host, port, protocol, username and password.
        On submission, attempts to login and read the board info.
        """
        errors: dict[str, str] = {}

        if user_input is not None:
            host: str = user_input[CONF_HOST].strip()
            port: int = user_input[CONF_PORT]
            protocol: str = user_input[CONF_PROTOCOL]
            username: str = user_input[CONF_USERNAME].strip()
            password: str = user_input[CONF_PASSWORD]

            host_error = _validate_host(host)
            if host_error:
                errors["host"] = host_error
            elif (
                self._discovery
                and known_fleet(self.hass).entry_for(host, None) is not None
            ):
                # as in discovery_confirm: a card never makes a second entry
                return self.async_abort(reason="already_configured")
            else:
                board_info, errors = await self._async_try_router(
                    host, port, protocol, username, password
                )
                if board_info is not None:
                    return await self._async_router_accepted(
                        board_info,
                        host,
                        port,
                        protocol,
                        username,
                        password,
                        raise_on_progress=not self._discovery,
                    )

        # coming from the guide or a card: keep the address already known
        schema = self._build_user_schema(user_input or self._guide)
        return self.async_show_form(
            step_id="router",
            data_schema=schema,
            errors=errors,
        )

    # ------------------------------------------------------------------
    # Setup guide (docs/setup-guide.md)
    # ------------------------------------------------------------------

    async def async_step_guide_address(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Only the address; port and protocol are found out."""
        errors: dict[str, str] = {}
        typed = self._guide.get(CONF_HOST, "")
        if user_input is not None:
            typed = user_input[CONF_HOST]
            address = parse_address(typed)
            if address is None or _validate_host(address.host):
                errors[CONF_HOST] = ERROR_INVALID_HOST
            else:
                self._guide = {CONF_HOST: address.host}
                if address.port is not None:
                    # an unusual port is never guessed: the full form
                    self._guide[CONF_PORT] = address.port
                    self._guide[CONF_PROTOCOL] = address.protocol
                    return await self.async_step_router()
                return await self.async_step_guide_check()
        return self._guide_address_form(typed, errors)

    def _guide_address_form(
        self, typed: str, errors: dict[str, str]
    ) -> ConfigFlowResult:
        if not typed and known_fleet(self.hass).entry_for(_FACTORY_ADDRESS, None) is (
            None
        ):
            typed = _FACTORY_ADDRESS
        return self.async_show_form(
            step_id="guide_address",
            data_schema=vol.Schema(
                {vol.Required(CONF_HOST, description={"suggested_value": typed}): str}
            ),
            errors=errors,
            description_placeholders={"example": _FACTORY_ADDRESS},
        )

    async def async_step_guide_check(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Look at the address without credentials; "try again" lands here."""
        host: str = self._guide[CONF_HOST]
        if known_fleet(self.hass).entry_for(host, None) is not None:
            return self.async_abort(reason="already_configured")
        check = await async_check_address(async_get_clientsession(self.hass), host)
        if check.state == ADDRESS_OPENWRT:
            self._guide = {
                CONF_HOST: host,
                CONF_PORT: check.port,
                CONF_PROTOCOL: check.protocol,
            }
            return await self.async_step_guide_login()
        if check.state == ADDRESS_NAME_UNKNOWN:
            return self._guide_address_form(host, {CONF_HOST: ERROR_NAME_UNKNOWN})
        return self.async_show_menu(
            step_id=f"guide_{check.state}",
            menu_options=["guide_check", "guide_address", "router"],
            description_placeholders={"host": host, "packages": install_commands()},
        )

    # Shown by guide_check, see the note at the rights steps.
    async_step_guide_no_ubus = async_step_guide_check
    async_step_guide_other_device = async_step_guide_check
    async_step_guide_closed = async_step_guide_check
    async_step_guide_no_answer = async_step_guide_check

    async def async_step_guide_login(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """User name and password for the router the guide found.

        The form names target, port and protection first; ``manual`` opens
        the full form instead (see :meth:`_async_set_connection`).
        """
        host: str = self._guide[CONF_HOST]
        port: int = self._guide[CONF_PORT]
        protocol: str = self._guide[CONF_PROTOCOL]
        errors: dict[str, str] = {}
        username = DEFAULT_USERNAME
        if user_input is not None:
            username = user_input[CONF_USERNAME].strip()
            if user_input.get(_CONNECTION) == _CONNECTION_MANUAL:
                return await self._async_set_connection(host, username)
            password: str = user_input[CONF_PASSWORD]
            board_info, errors = await self._async_try_router(
                host,
                port,
                protocol,
                username,
                password,
                response_error=ERROR_ROUTER_SERVICE,
            )
            if board_info is not None:
                return await self._async_router_accepted(
                    board_info, host, port, protocol, username, password
                )
        return self.async_show_form(
            step_id="guide_login",
            data_schema=_found_login_schema(protocol, username),
            errors=errors,
            description_placeholders=_login_target(host, port, protocol),
        )

    async def _async_set_connection(self, host: str, username: str) -> ConfigFlowResult:
        """The full form, preset to HTTPS with certificate check.

        A password typed before is dropped, not sent.
        """
        self._guide = {
            CONF_HOST: host,
            CONF_PORT: DEFAULT_PORT,
            CONF_PROTOCOL: PROTOCOL_HTTPS,
            CONF_USERNAME: username,
        }
        return await self.async_step_router()

    async def _async_try_router(
        self,
        host: str,
        port: int,
        protocol: str,
        username: str,
        password: str,
        *,
        response_error: str = ERROR_CANNOT_CONNECT,
    ) -> tuple[dict[str, Any] | None, dict[str, str]]:
        """Log in once; board info on success, else the form errors.

        Shared by the ``router``, the ``discovery_confirm`` (1.56.0) and the
        ``guide_login`` step. ``response_error``: what to say when the router
        answers, but not like a healthy rpcd.
        """
        errors: dict[str, str] = {}
        try:
            board_info = await self._validate_input(
                host, port, username, password, protocol
            )

        except OpenWrtAuthError:
            _LOGGER.debug("Config flow: authentication failed for %s", host)
            errors["base"] = ERROR_INVALID_AUTH

        except OpenWrtTimeoutError:
            _LOGGER.debug("Config flow: timeout connecting to %s", host)
            errors["base"] = ERROR_TIMEOUT

        except OpenWrtCertificateError:
            _LOGGER.debug("Config flow: certificate of %s refused", host)
            errors["base"] = ERROR_CERTIFICATE_REJECTED

        except OpenWrtConnectionError:
            _LOGGER.debug("Config flow: cannot connect to %s", host)
            errors["base"] = ERROR_CANNOT_CONNECT

        except OpenWrtResponseError:
            _LOGGER.debug("Config flow: unexpected response from %s", host)
            errors["base"] = response_error

        except Exception:
            _LOGGER.exception("Config flow: unexpected error for %s", host)
            errors["base"] = ERROR_UNKNOWN

        else:
            return board_info, errors
        return None, errors

    async def _async_router_accepted(
        self,
        board_info: dict[str, Any],
        host: str,
        port: int,
        protocol: str,
        username: str,
        password: str,
        *,
        raise_on_progress: bool = True,
    ) -> ConfigFlowResult:
        """Set the entry unique_id ``<host>_<port>`` and go on to the checklist.

        A discovery flow ran under the device MAC as its unique_id until
        here; it switches to the entry's own ``<host>_<port>`` without
        aborting on itself (``raise_on_progress=False``).
        """
        unique_id = self._compute_unique_id(board_info, host, port)

        if raise_on_progress:
            await self.async_set_unique_id(unique_id)
        else:
            await self.async_set_unique_id(unique_id, raise_on_progress=False)
        self._abort_if_unique_id_configured(
            updates={
                CONF_HOST: host,
                CONF_PORT: port,
            }
        )

        title = board_info.get("hostname") or host
        _LOGGER.info(
            "Config flow: connected to %s (model: %s, unique_id: %s)",
            title,
            board_info.get("model", "unknown"),
            unique_id,
        )

        self._board_info = board_info
        self._user_data = {
            CONF_HOST: host,
            CONF_PORT: port,
            CONF_PROTOCOL: protocol,
            CONF_USERNAME: username,
            CONF_PASSWORD: password,
        }
        if await self._async_password_missing():
            return self._no_password_menu()
        return await self.async_step_checklist()

    # ------------------------------------------------------------------
    # A router without a password (docs/setup-guide.md)
    # ------------------------------------------------------------------

    async def _async_password_missing(self) -> bool:
        """True when the router lets everybody in (no password set)."""
        api = self._router_api()
        try:
            return await api.async_accepts_any_password()
        finally:
            await api.async_close()

    def _password_placeholders(self) -> dict[str, str]:
        protocol = self._user_data.get(CONF_PROTOCOL, DEFAULT_PROTOCOL)
        scheme = "http" if protocol == PROTOCOL_HTTP else "https"
        host = self._user_data.get(CONF_HOST, "")
        return {
            "name": _plain(self._board_info.get("hostname")) or host,
            "address": f"{scheme}://{host}",
            "user": _plain(self._user_data.get(CONF_USERNAME)),
            "min_length": str(MIN_PASSWORD_LENGTH),
        }

    def _no_password_menu(self) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="no_password",
            menu_options=["password_set", "password_done", "password_skip"],
            description_placeholders=self._password_placeholders(),
        )

    async def async_step_no_password(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Shown when the router has no password; the menu decides."""
        return self._no_password_menu()

    async def async_step_password_set(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Give the router a password, typed here by its owner.

        Writes to the router: the same call as the router's own web page
        ("System", "Administration"). Checked afterwards: the router must
        refuse a wrong password, else the entry keeps the old state.
        """
        errors: dict[str, str] = {}
        if user_input is not None:
            new: str = user_input[_NEW_PASSWORD]
            problem = password_problem(new, user_input[_NEW_PASSWORD_REPEAT])
            if problem is not None:
                errors["base"] = problem
            elif await self._async_set_password(new):
                self._user_data[CONF_PASSWORD] = new
                return await self.async_step_checklist()
            else:
                errors["base"] = ERROR_PASSWORD_NOT_SET
        return self.async_show_form(
            step_id="password_set",
            data_schema=vol.Schema(
                {
                    vol.Required(_NEW_PASSWORD): _password_field(),
                    vol.Required(_NEW_PASSWORD_REPEAT): _password_field(),
                }
            ),
            errors=errors,
            description_placeholders=self._password_placeholders(),
        )

    async def _async_set_password(self, new: str) -> bool:
        """Set it and prove it: True only when the router now refuses others.

        The proof is asked of the router with the new password, also after
        an error: the change may have gone through although its answer or
        the login after it was lost (rpcd busy, a short timeout). Without
        that a second try would log in with the old password and fail for
        good.
        """
        host = self._user_data.get(CONF_HOST, "")
        api = self._router_api()
        try:
            await api.login()
            await api.async_set_login_password(new)
        except Exception as err:  # noqa: BLE001 - the check below decides
            _LOGGER.warning(
                "Setting the password for %s ended with %s, checking the router",
                host,
                type(err).__name__,
            )
        finally:
            await api.async_close()
        check = self._router_api(password=new)
        try:
            await check.login()
            return not await check.async_accepts_any_password()
        except Exception as err:  # noqa: BLE001 - shown as "not set"
            _LOGGER.warning("Password for %s not set (%s)", host, type(err).__name__)
            return False
        finally:
            await check.async_close()

    async def async_step_password_done(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The owner set a password in the browser: log in with it."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = self._user_data
            password: str = user_input.get(CONF_PASSWORD, "")
            board_info, errors = await self._async_try_router(
                data[CONF_HOST],
                data[CONF_PORT],
                data[CONF_PROTOCOL],
                data[CONF_USERNAME],
                password,
                response_error=ERROR_ROUTER_SERVICE,
            )
            if board_info is not None:
                self._user_data = {**data, CONF_PASSWORD: password}
                if not await self._async_password_missing():
                    return await self.async_step_checklist()
                errors = {"base": ERROR_PASSWORD_STILL_MISSING}
        return self.async_show_form(
            step_id="password_done",
            data_schema=vol.Schema(
                {vol.Optional(CONF_PASSWORD, default=""): _password_field()}
            ),
            errors=errors,
            description_placeholders=self._password_placeholders(),
        )

    async def async_step_password_skip(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Go on without a password; the owner chose this in the menu."""
        return await self.async_step_checklist()

    # ------------------------------------------------------------------
    # Discovery (1.56.0, docs/plans/2026-12-01-discovery.md)
    # ------------------------------------------------------------------

    async def async_step_dhcp(
        self, discovery_info: DhcpServiceInfo
    ) -> ConfigFlowResult:
        """Home Assistant saw a host named ``openwrt*`` (manifest matcher)."""
        return await self._async_discovered(
            discovery_info.ip, discovery_info.macaddress, discovery_info.hostname
        )

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Home Assistant saw dropbear's ``_ssh._tcp`` (umdns) announcement.

        Zeroconf carries no MAC; the ARP tables of the loaded routers give
        it when one of them knows the address (no network call).
        """
        addresses = [discovery_info.ip_address, *discovery_info.ip_addresses]
        ip = next((a for a in map(discoverable_ipv4, addresses) if a), None)
        name = (discovery_info.hostname or "").rstrip(".").removesuffix(".local")
        return await self._async_discovered(ip, None, name)

    async def async_step_integration_discovery(
        self, discovery_info: dict[str, Any]
    ) -> ConfigFlowResult:
        """A candidate from the routers' own leases, ARP and LLDP (way 2, P3).

        Sent by :mod:`discovery_scout` with ``host``, ``mac`` and ``name``;
        the same checks and the same probe as for DHCP and zeroconf follow.
        """
        info = discovery_info if isinstance(discovery_info, dict) else {}
        return await self._async_discovered(
            info.get("host"), info.get("mac"), info.get("name")
        )

    async def _async_discovered(
        self, ip_raw: Any, mac_raw: Any, name_raw: Any
    ) -> ConfigFlowResult:
        """Common path of every discovery source; never creates an entry.

        1. Only private IPv4 unicast addresses.
        2. A device this integration already covers (host of any router or
           switch entry, interface IP or own MAC of a loaded router, switch
           bridge MAC, a stored discovery key) aborts silently; an entry
           waiting in setup retry is reloaded instead.
        3. The switch for all routers and a device ignored under any of its
           MACs end the flow without a probe.
        4. The flow runs under the MAC (or ``discovered_<ip>``) as its
           unique_id: parallel flows abort, "ignore" sticks per device.
        5. An anonymous ubus probe (no credentials) decides whether it is
           OpenWrt at all; only then a card appears.
        """
        ip = discoverable_ipv4(ip_raw)
        if ip is None:
            return self.async_abort(reason=ABORT_DISCOVERY_ADDRESS)

        fleet = known_fleet(self.hass)
        mac = normalize_mac(mac_raw) or fleet.mac_for_ip(ip)
        entry_id = fleet.entry_for(ip, mac)
        if entry_id is not None:
            entry = self.hass.config_entries.async_get_entry(entry_id)
            if entry is not None and entry.state is ConfigEntryState.SETUP_RETRY:
                # the device is evidently online again
                self.hass.config_entries.async_schedule_reload(entry_id)
            return self.async_abort(reason="already_configured")
        if not discovery_enabled(self.hass.config_entries.async_entries(DOMAIN)):
            return self.async_abort(reason=ABORT_DISCOVERY_OFF)
        if fleet.is_ignored(ip, mac):
            # ignored before under another of its MACs
            return self.async_abort(reason="already_configured")

        await self.async_set_unique_id(mac or f"{DISCOVERED_IP_PREFIX}{ip}")
        self._abort_if_unique_id_configured()
        # The same device may come in under its MAC (DHCP, scout) and under
        # ``discovered_<ip>`` (zeroconf without ARP hit): one card per address.
        self.context["host"] = ip
        if any(
            flow["context"].get("host") == ip
            for flow in self._async_in_progress(include_uninitialized=True)
            if flow["flow_id"] != self.flow_id
        ):
            return self.async_abort(reason="already_in_progress")

        try:
            probe = await async_probe_ubus(async_get_clientsession(self.hass), ip)
        except OpenWrtTimeoutError:
            _LOGGER.debug("Discovery: ubus probe of %s timed out", ip)
            return self.async_abort(reason=ERROR_CANNOT_CONNECT)
        if probe is None:
            _LOGGER.debug("Discovery: %s does not answer as OpenWrt ubus", ip)
            return self.async_abort(reason=ABORT_NOT_OPENWRT)

        # Found by its maker alone, a router with a fixed address has no name
        # yet: then the card names the maker. The address stands next to it.
        name = _clean(name_raw, 63) or _clean(lookup_vendor(mac), 63) or "OpenWrt"
        self._discovery = {
            CONF_HOST: ip,
            CONF_PORT: probe.port,
            CONF_PROTOCOL: probe.protocol,
            "name": name,
        }
        self.context["title_placeholders"] = {"name": name, "host": ip}
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The guide's login step for a discovered router.

        Address, port and protocol are the ones the probe found; the form
        names them before anything is typed. The user always types user name
        and password; discovery never sends or guesses one. The rights steps
        of the setup guide follow.

        ``manual`` opens the full form (see :meth:`_async_set_connection`).
        """
        host: str = self._discovery[CONF_HOST]
        # The card may be older than an entry the user set up by hand for
        # the same address (maybe with another port): never a second entry.
        if known_fleet(self.hass).entry_for(host, None) is not None:
            return self.async_abort(reason="already_configured")
        port: int = self._discovery[CONF_PORT]
        protocol: str = self._discovery[CONF_PROTOCOL]
        errors: dict[str, str] = {}
        username = DEFAULT_USERNAME
        if user_input is not None:
            username = user_input[CONF_USERNAME].strip()
            if user_input.get(_CONNECTION) == _CONNECTION_MANUAL:
                return await self._async_set_connection(host, username)
            password: str = user_input[CONF_PASSWORD]
            board_info, errors = await self._async_try_router(
                host,
                port,
                protocol,
                username,
                password,
                response_error=ERROR_ROUTER_SERVICE,
            )
            if board_info is not None:
                return await self._async_router_accepted(
                    board_info,
                    host,
                    port,
                    protocol,
                    username,
                    password,
                    raise_on_progress=False,
                )

        return self.async_show_form(
            step_id="discovery_confirm",
            data_schema=_found_login_schema(protocol, username),
            errors=errors,
            description_placeholders={
                "host": host,
                "name": self._discovery["name"],
                **_login_target(host, port, protocol),
            },
        )

    # ------------------------------------------------------------------
    # Managed SNMP switch (1.54.0, package 3)
    # ------------------------------------------------------------------

    async def async_step_snmp_switch(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Host, UDP port and community of a managed switch (SNMP v2c).

        The community is never logged, never part of an error text and
        never offered back as a default when the form is shown again.
        """
        errors: dict[str, str] = {}
        host = ""
        port = DEFAULT_SNMP_PORT
        if user_input is not None:
            host = normalise_switch_host(user_input.get(CONF_HOST, ""))
            port = user_input.get(CONF_PORT, DEFAULT_SNMP_PORT)
            community = user_input.get(CONF_COMMUNITY)
            host_error = _validate_host(host)
            if host_error:
                errors[CONF_HOST] = host_error
            else:
                # the address text is normalised, so "192.0.2.50." and
                # "192.0.2.50" are the same entry (aborts before any request)
                await self.async_set_unique_id(switch_unique_id(host, port))
                self._abort_if_unique_id_configured(
                    error=ABORT_SWITCH_ALREADY_CONFIGURED
                )
                info, bridge_mac, error = await _async_probe_switch(
                    host, port, community
                )
                # a name and an IP of one switch: same bridge MAC
                if error is None and _switch_with_bridge(self.hass, bridge_mac, None):
                    return self.async_abort(reason=ABORT_SWITCH_ALREADY_CONFIGURED)
                if error is not None:
                    errors[_switch_error_field(error)] = error
                else:
                    self._switch_info = info
                    self._switch_data = _switch_entry_data(
                        host, port, community, info, bridge_mac
                    )
                    return await self.async_step_snmp_switch_confirm()
        return self.async_show_form(
            step_id="snmp_switch",
            data_schema=_switch_schema(host, port, community_required=True),
            errors=errors,
        )

    async def async_step_snmp_switch_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show what the switch reported; create the entry on submit."""
        info = self._switch_info
        host = self._switch_data.get(CONF_HOST, "")
        if user_input is not None:
            return self.async_create_entry(
                title=_switch_title(info, host), data=self._switch_data
            )
        return self.async_show_form(
            step_id="snmp_switch_confirm",
            data_schema=vol.Schema({}),
            description_placeholders=_switch_placeholders(host, info),
        )

    # ------------------------------------------------------------------
    # Rights check: the last part of every router setup
    # ------------------------------------------------------------------

    async def async_step_checklist(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Check what the login may read, then show the matching step.

        Only reads. Also the "check again" choice of the steps it leads to.
        """
        self._capabilities = await self._async_read_capabilities()
        return self._rights_result()

    # The steps below only exist to be shown; Home Assistant wants a method
    # for every step id. Calling one runs the check again.
    async_step_rights_ok = async_step_checklist
    async_step_rights_partial = async_step_checklist
    async_step_rights_missing = async_step_checklist
    async_step_rights_unreachable = async_step_checklist
    async_step_rights_unchanged = async_step_checklist
    async_step_rights_failed = async_step_checklist

    def _rights_result(self) -> ConfigFlowResult:
        """The step for the capabilities just read (None: check impossible)."""
        caps = self._capabilities
        if caps is None:
            done = "finish" if self._acl_in_place else "finish_unchanged"
            return self._rights_menu("rights_unreachable", ["checklist", done])
        missing = missing_features(caps)
        if self._acl_in_place:
            if missing and missing >= self._missing_before:
                return self._rights_menu(
                    "rights_unchanged", ["finish", "checklist", "rights_manual"]
                )
            return self._rights_done()
        choices = ["rights_setup", "finish_unchanged"]
        if not missing:
            return self._rights_menu("rights_ok", choices)
        choices += ["checklist", "rights_manual"]
        if missing & REQUIRED_FEATURES:
            return self._rights_menu("rights_missing", choices)
        return self._rights_menu("rights_partial", choices)

    def _rights_placeholders(self) -> dict[str, str]:
        return {
            "host": self._user_data.get(CONF_HOST, ""),
            "name": _plain(self._board_info.get("hostname")),
            "model": _plain(self._board_info.get("model")),
            "system": _plain(system_name(self._board_info)),
            "features": feature_list(
                self._capabilities or {}, self.hass.config.language
            ),
            "acl_path": ACL_FILE_PATH,
        }

    def _rights_menu(self, step_id: str, choices: list[str]) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id=step_id,
            menu_options=choices,
            description_placeholders=self._rights_placeholders(),
        )

    def _rights_done(self) -> ConfigFlowResult:
        return self.async_show_form(
            step_id="finish",
            data_schema=vol.Schema({}),
            description_placeholders=self._rights_placeholders(),
        )

    def _router_api(self, *, password: str | None = None) -> OpenWrtAPI:
        """A temporary client with the checked login; the caller closes it.

        ``password``: log in with this one instead (the one just set).
        """
        protocol = self._user_data.get(CONF_PROTOCOL, DEFAULT_PROTOCOL)
        return OpenWrtAPI(
            host=self._user_data[CONF_HOST],
            port=self._user_data[CONF_PORT],
            username=self._user_data[CONF_USERNAME],
            password=(self._user_data[CONF_PASSWORD] if password is None else password),
            session=async_get_clientsession(self.hass),
            protocol=protocol,
            ssl_context=ssl_context_for_protocol(protocol),
        )

    async def _async_read_capabilities(self) -> dict[str, bool] | None:
        """What the login may read; None when the router did not let us check."""
        api = self._router_api()
        try:
            try:
                await api.login()
            except Exception:  # noqa: BLE001 - rpcd may still be restarting
                await asyncio.sleep(_ACL_LOGIN_RETRY_DELAY_S)
                await api.login()
            return await api.check_capabilities()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Rights check failed (%s)", type(err).__name__)
            return None
        finally:
            await api.async_close()

    async def async_step_rights_setup(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Write the rights file; the owner chose exactly this in a menu.

        The only step of the setup that changes the router. An approved
        tiered ACL is never overwritten (``ensure_acl_respecting_offer``).
        """
        from .acl_provisioning import AclEnsureOutcome, ensure_acl_respecting_offer

        host = self._user_data.get(CONF_HOST, "")
        self._missing_before = missing_features(self._capabilities or {})
        outcomes: list[AclEnsureOutcome] = []
        api = self._router_api()
        try:
            await api.login()
            written = await ensure_acl_respecting_offer(api, observe=outcomes.append)
        except Exception as err:  # noqa: BLE001 - AclDeployError and the login
            _LOGGER.warning(
                "Rights file for %s not set up (%s)", host, type(err).__name__
            )
            return self._rights_menu(
                "rights_failed", ["rights_setup", "rights_manual", "finish_unchanged"]
            )
        finally:
            await api.async_close()
        if not written and outcomes and outcomes[-1].reason == "transient":
            # the file could not be read, nothing was written
            return self._rights_menu(
                "rights_unreachable", ["rights_setup", "finish_unchanged"]
            )
        self._acl_in_place = True
        if written:
            # rpcd restarts after a deploy: wait before the next login
            await asyncio.sleep(_ACL_RECHECK_GRACE_S)
        return await self.async_step_checklist()

    async def async_step_rights_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The same change as commands to run by hand; Submit checks again."""
        if user_input is not None:
            return await self.async_step_checklist()
        return self.async_show_form(
            step_id="rights_manual",
            data_schema=vol.Schema({}),
            description_placeholders={
                "host": self._user_data.get(CONF_HOST, ""),
                "packages": install_commands(),
                "commands": acl_commands(),
            },
        )

    async def async_step_finish(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Finish; the rights file is set up and kept up to date."""
        return await self._async_offer_settings({})

    async def async_step_finish_unchanged(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Finish without ever writing the rights file."""
        return await self._async_offer_settings({OPTION_ACL_AUTO_DEPLOY: False})

    async def _async_offer_settings(self, options: dict[str, Any]) -> ConfigFlowResult:
        """Create the entry, or first ask when a router has settings to offer."""
        self._entry_options = options
        if not self._settings_sources():
            return self._create_router_entry(options)
        return await self.async_step_settings_from()

    def _settings_sources(self) -> dict[str, Any]:
        """Router entries with settings a new router can take over."""
        return {
            entry.entry_id: entry
            for entry in _router_entries(self.hass)
            if entry.source != SOURCE_IGNORE
            and not is_switch_entry(entry)
            and inherited_options(entry.options)
        }

    async def async_step_settings_from(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Offer the settings of another router, then show the chosen ones."""
        sources = self._settings_sources()
        if user_input is not None:
            chosen = user_input.get(_SETTINGS_FROM)
            if chosen == _SETTINGS_DEFAULTS:
                return self._create_router_entry(self._entry_options)
            if chosen in sources:
                source = sources[chosen]
                # kept: exactly what is shown is what is stored
                self._inherited = inherited_options(source.options)
                return self.async_show_menu(
                    step_id="settings_review",
                    menu_options=["settings_apply", "settings_from"],
                    description_placeholders={
                        "source": _plain(source.title),
                        "settings": settings_list(
                            self._inherited, self.hass.config.language
                        ),
                    },
                )
        return self.async_show_form(
            step_id="settings_from",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        _SETTINGS_FROM, default=_SETTINGS_DEFAULTS
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(
                                    value=_SETTINGS_DEFAULTS, label="Defaults"
                                ),
                                *(
                                    SelectOptionDict(value=key, label=entry.title)
                                    for key, entry in sources.items()
                                ),
                            ],
                            mode=SelectSelectorMode.DROPDOWN,
                            translation_key=_SETTINGS_FROM,
                        )
                    )
                }
            ),
        )

    # only shown (see the rights_* steps above)
    async_step_settings_review = async_step_settings_from

    async def async_step_settings_apply(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Create the entry with the settings just shown.

        The time machine is one switch for all routers, on while any entry has
        it on. Switched off since the list was shown, it stays off.
        """
        entries = _router_entries(self.hass)
        taken = {
            key: value
            for key, value in self._inherited.items()
            if key not in (OPTION_TIME_MACHINE_ENABLED, OPTION_TIME_MACHINE_CLIENTS)
            or any(entry.options.get(key) is True for entry in entries)
        }
        return self._create_router_entry({**taken, **self._entry_options})

    def _create_router_entry(self, options: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(
            title=self._board_info.get("hostname") or self._user_data[CONF_HOST],
            data=self._user_data,
            options=options,
            description="router_added",
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the login of a router; stored only after it worked.

        Address, options, unique_id and entities stay as they are.
        """
        entry = self._get_reconfigure_entry()
        if is_switch_entry(entry):
            return self.async_abort(reason=ABORT_SWITCH_RECONFIGURE)
        host: str = entry.data[CONF_HOST]
        username: str = entry.data[CONF_USERNAME]
        errors: dict[str, str] = {}
        if user_input is not None:
            username = user_input[CONF_USERNAME].strip()
            password: str = user_input[CONF_PASSWORD]
            board_info, errors = await self._async_try_router(
                host,
                entry.data[CONF_PORT],
                entry.data.get(CONF_PROTOCOL, DEFAULT_PROTOCOL),
                username,
                password,
                response_error=ERROR_ROUTER_SERVICE,
            )
            if board_info is not None:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={CONF_USERNAME: username, CONF_PASSWORD: password},
                    # named, or Home Assistant shows its own general text
                    reason="reconfigure_successful",
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_login_schema(username),
            errors=errors,
            description_placeholders={"name": _plain(entry.title), "host": host},
        )

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Diagnose why re-auth was triggered, then route to the right sub-step.

        A switch entry has no re-auth (a wrong community is changed in its
        options, "Verbindung ändern"): it aborts at once.
        """
        reauth_entry = self._get_reauth_entry()
        if is_switch_entry(reauth_entry):
            return self.async_abort(reason=ABORT_SWITCH_REAUTH)
        host: str = reauth_entry.data[CONF_HOST]
        port: int = reauth_entry.data[CONF_PORT]
        username: str = reauth_entry.data[CONF_USERNAME]
        password: str = reauth_entry.data[CONF_PASSWORD]
        protocol: str = reauth_entry.data.get(CONF_PROTOCOL, DEFAULT_PROTOCOL)

        try:
            await self._validate_input(host, port, username, password, protocol)
        except (OpenWrtResponseError, OpenWrtRpcdSetupError):
            return await self.async_step_reauth_rpcd_setup()
        except (OpenWrtConnectionError, OpenWrtTimeoutError):
            return await self.async_step_reauth_cannot_connect()
        except OpenWrtAuthError:
            return await self.async_step_reauth_confirm()
        except Exception:
            _LOGGER.exception("Re-auth: unexpected error during diagnosis for %s", host)
            return await self.async_step_reauth_confirm()
        else:
            _LOGGER.debug(
                "Re-auth: existing credentials for %s still valid, reloading", host
            )
            return self.async_update_reload_and_abort(reauth_entry)

    async def async_step_reauth_rpcd_setup(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The router answers but not as rpcd: restart first, packages second."""
        reauth_entry = self._get_reauth_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            host: str = reauth_entry.data[CONF_HOST]
            port: int = reauth_entry.data[CONF_PORT]
            username: str = reauth_entry.data[CONF_USERNAME]
            password: str = reauth_entry.data[CONF_PASSWORD]
            protocol: str = reauth_entry.data.get(CONF_PROTOCOL, DEFAULT_PROTOCOL)

            try:
                await self._validate_input(host, port, username, password, protocol)
            except (OpenWrtResponseError, OpenWrtRpcdSetupError):
                errors["base"] = ERROR_RPCD_SETUP
            except (OpenWrtConnectionError, OpenWrtTimeoutError):
                return await self.async_step_reauth_cannot_connect()
            except OpenWrtAuthError:
                return await self.async_step_reauth_confirm()
            except Exception:
                _LOGGER.exception("Re-auth rpcd setup: unexpected error")
                errors["base"] = ERROR_UNKNOWN
            else:
                return self.async_update_reload_and_abort(reauth_entry)

        return self.async_show_form(
            step_id="reauth_rpcd_setup",
            data_schema=vol.Schema({}),
            errors=errors,
            description_placeholders={
                "host": reauth_entry.data.get(CONF_HOST, ""),
                "packages": install_commands(),
            },
        )

    async def async_step_reauth_cannot_connect(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show 'router unreachable' message with a retry button."""
        reauth_entry = self._get_reauth_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            host: str = reauth_entry.data[CONF_HOST]
            port: int = reauth_entry.data[CONF_PORT]
            username: str = reauth_entry.data[CONF_USERNAME]
            password: str = reauth_entry.data[CONF_PASSWORD]
            protocol: str = reauth_entry.data.get(CONF_PROTOCOL, DEFAULT_PROTOCOL)

            try:
                await self._validate_input(host, port, username, password, protocol)
            except (OpenWrtRpcdSetupError, OpenWrtResponseError):
                return await self.async_step_reauth_rpcd_setup()
            except (OpenWrtConnectionError, OpenWrtTimeoutError):
                errors["base"] = ERROR_CANNOT_CONNECT
            except OpenWrtAuthError:
                return await self.async_step_reauth_confirm()
            except Exception:
                _LOGGER.exception("Re-auth cannot connect: unexpected error")
                errors["base"] = ERROR_UNKNOWN
            else:
                return self.async_update_reload_and_abort(reauth_entry)

        return self.async_show_form(
            step_id="reauth_cannot_connect",
            data_schema=vol.Schema({}),
            errors=errors,
            description_placeholders={
                "host": reauth_entry.data.get(CONF_HOST, ""),
            },
        )

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the re-auth form and validate new credentials."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()

        if user_input is not None:
            host: str = reauth_entry.data[CONF_HOST]
            port: int = reauth_entry.data[CONF_PORT]
            username: str = reauth_entry.data[CONF_USERNAME]
            password: str = user_input[CONF_PASSWORD]
            protocol: str = reauth_entry.data.get(CONF_PROTOCOL, DEFAULT_PROTOCOL)

            try:
                await self._validate_input(host, port, username, password, protocol)

            except OpenWrtRpcdSetupError:
                return await self.async_step_reauth_rpcd_setup()
            except OpenWrtAuthError:
                errors["base"] = ERROR_INVALID_AUTH
            except (
                OpenWrtConnectionError,
                OpenWrtTimeoutError,
                OpenWrtResponseError,  # router answers, but not as rpcd (yet)
            ):
                errors["base"] = ERROR_CANNOT_CONNECT
            except Exception:
                _LOGGER.exception("Re-auth: unexpected error")
                errors["base"] = ERROR_UNKNOWN
            else:
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={CONF_PASSWORD: password},
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PASSWORD): str,
                }
            ),
            errors=errors,
            description_placeholders={
                "host": reauth_entry.data.get(CONF_HOST, ""),
                "username": reauth_entry.data.get(CONF_USERNAME, ""),
            },
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_unique_id(board_info: dict[str, Any], host: str, port: int) -> str:
        """Derive the config-entry unique_id for a router.

        Host-based on purpose: the router MAC returned by ``system board`` is
        unreliable as an identity key — OpenWrt's ``system board`` usually has
        no top-level ``mac`` field (→ empty), and identical hardware can report
        the same placeholder/board MAC. Keying on the MAC therefore risks
        aborting a genuinely different router as ``already_configured``.

        The host (a static IP for these setups) is unique per router, so
        ``host:port`` is the stable, collision-free key. The MAC is kept only in
        ``board_info`` for display/diagnostics, never as the identity.

        Args:
            board_info: Board info from :meth:`_validate_input` (unused for the
                key; accepted so callers pass the full context and future logic
                can incorporate a verified-unique MAC if ever needed).
            host: Router host (already stripped).
            port: Router ubus port.

        Returns:
            A stable per-router unique_id string, e.g. ``10.10.10.2_80``.
        """
        return f"{host.strip().lower()}_{port}"

    async def _validate_input(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        protocol: str = DEFAULT_PROTOCOL,
    ) -> dict[str, Any]:
        """Create a temporary API client, test the connection, release it.

        ``async_close`` destroys the rpcd session the test created; without
        it every validation (user step, reauth, each retry click) left a
        session on the router until its TTL expired.
        """
        session = async_get_clientsession(self.hass)
        api = OpenWrtAPI(
            host=host,
            port=port,
            username=username,
            password=password,
            session=session,
            protocol=protocol,
            ssl_context=ssl_context_for_protocol(protocol),
        )
        try:
            return await api.test_connection()
        finally:
            await api.async_close()

    @staticmethod
    def _build_user_schema(
        user_input: dict[str, Any] | None,
    ) -> vol.Schema:
        """Build the data entry schema for the user step (includes protocol)."""
        defaults = user_input or {}
        return vol.Schema(
            {
                vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
                vol.Required(
                    CONF_PORT,
                    default=defaults.get(CONF_PORT, DEFAULT_PORT),
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
                vol.Required(
                    CONF_PROTOCOL,
                    default=defaults.get(CONF_PROTOCOL, DEFAULT_PROTOCOL),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            PROTOCOL_HTTPS,
                            PROTOCOL_HTTPS_INSECURE,
                            PROTOCOL_HTTP,
                        ],
                        mode=SelectSelectorMode.LIST,
                        translation_key=CONF_PROTOCOL,
                    )
                ),
                vol.Required(
                    CONF_USERNAME,
                    default=defaults.get(CONF_USERNAME, DEFAULT_USERNAME),
                ): str,
                vol.Required(CONF_PASSWORD): str,
            }
        )

    @staticmethod
    def _build_protocol_schema() -> vol.Schema:
        """Kept for backward compatibility — protocol is now part of the user step."""
        return vol.Schema(
            {
                vol.Required(
                    CONF_PROTOCOL,
                    default=DEFAULT_PROTOCOL,
                ): vol.In(
                    {
                        PROTOCOL_HTTP: "HTTP (Port 80, unsecure)",
                        PROTOCOL_HTTPS: "HTTPS (Port 443, verify certificate)",
                        PROTOCOL_HTTPS_INSECURE: "HTTPS Self-Signed (Port 443, ignore certificate errors)",
                    }
                ),
            }
        )
