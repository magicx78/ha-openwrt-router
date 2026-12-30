"""Take over settings from an existing router during the setup (pure logic).

No network and no Home Assistant state. Only the options listed here can be
taken over. All of them read or record something; none of them switches or
changes anything on a router. Everything else is left out on purpose and
stays at its default for a new router: "follow master", port switches, mesh
and uplink switches, VPN devices, the internet pause, AI actions, who may see
the panel, and the options that name single devices or networks. A new option
is therefore left out until somebody adds it here.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from typing import Any, NamedTuple

from .const import (
    AWAY_DELAY_MAX_S,
    AWAY_DELAY_MIN_S,
    CONF_EXTENDED_WIFI_SENSORS,
    CONFIG_BACKUP_SCHEDULE_DAILY,
    CONFIG_BACKUP_SCHEDULE_OFF,
    CONFIG_BACKUP_SCHEDULES,
    DEFAULT_AWAY_DELAY_S,
    DEFAULT_CONFIG_BACKUP_TIME,
    DEFAULT_TRAFFIC_HISTORY_PROFILE,
    DEFAULT_WIFI_RF_EVERY_N_POLLS,
    OPTION_AWAY_DELAY,
    OPTION_CONFIG_BACKUP_SCHEDULE,
    OPTION_CONFIG_BACKUP_TIME,
    OPTION_CONFIG_DRIFT_CHECK,
    OPTION_RELEASE_CHECK,
    OPTION_TIME_MACHINE_CLIENTS,
    OPTION_TIME_MACHINE_ENABLED,
    OPTION_TRAFFIC_ENABLED,
    OPTION_TRAFFIC_HISTORY_PROFILE,
    OPTION_TRAFFIC_OFFLOAD_PROBE,
    OPTION_TRAFFIC_STATION_DETAIL,
    OPTION_TRAFFIC_SYSFS_FALLBACK,
    OPTION_WIFI_RF_ASSOCLIST,
    OPTION_WIFI_RF_ENABLED,
    OPTION_WIFI_RF_EVERY_N_POLLS,
    OPTION_WIFI_RF_GET_STATUS,
    OPTION_WIFI_RF_LISTS,
    TRAFFIC_HISTORY_PROFILES,
    WIFI_RF_EVERY_N_POLLS_MAX,
    WIFI_RF_EVERY_N_POLLS_MIN,
)
from .core_models import OPTION_CONFIG_BACKUP_ENABLED

_TIME = re.compile(r"([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?")


class _Setting(NamedTuple):
    default: Any
    valid: Callable[[Any], bool]
    names: tuple[str, str]  # German, English
    needs: str | None = None  # without this switch the setting has no effect


def _is_bool(value: Any) -> bool:
    return isinstance(value, bool)


def _in_range(low: int, high: int) -> Callable[[Any], bool]:
    return lambda v: isinstance(v, int) and not _is_bool(v) and low <= v <= high


def _one_of(choices: Any) -> Callable[[Any], bool]:
    return lambda v: isinstance(v, str) and v in choices


INHERITABLE: dict[str, _Setting] = {
    OPTION_CONFIG_BACKUP_ENABLED: _Setting(
        False,
        _is_bool,
        (
            (
                "Einstellungen des Routers sichern (die Sicherung enthält alle "
                "Passwörter und Schlüssel des Routers)"
            ),
            (
                "Back up the settings of the router (a backup contains all "
                "passwords and keys of the router)"
            ),
        ),
    ),
    OPTION_CONFIG_BACKUP_SCHEDULE: _Setting(
        CONFIG_BACKUP_SCHEDULE_DAILY,
        _one_of(CONFIG_BACKUP_SCHEDULES),
        ("Automatisch sichern", "Back up automatically"),
        OPTION_CONFIG_BACKUP_ENABLED,
    ),
    OPTION_CONFIG_BACKUP_TIME: _Setting(
        DEFAULT_CONFIG_BACKUP_TIME,
        lambda v: isinstance(v, str) and _TIME.fullmatch(v) is not None,
        ("Uhrzeit der täglichen Sicherung", "Time of the daily backup"),
        OPTION_CONFIG_BACKUP_ENABLED,
    ),
    OPTION_CONFIG_DRIFT_CHECK: _Setting(
        True,
        _is_bool,
        ("Geänderte Einstellungen bemerken", "Notice changed settings"),
        OPTION_CONFIG_BACKUP_ENABLED,
    ),
    OPTION_TIME_MACHINE_ENABLED: _Setting(
        False,
        _is_bool,
        ("Zeitreise: Ereignisse aufzeichnen", "Time machine: record events"),
    ),
    OPTION_TIME_MACHINE_CLIENTS: _Setting(
        False,
        _is_bool,
        (
            "Zeitreise: auch WLAN-Geräte aufzeichnen",
            "Time machine: also record Wi-Fi devices",
        ),
        OPTION_TIME_MACHINE_ENABLED,
    ),
    OPTION_WIFI_RF_ENABLED: _Setting(
        False, _is_bool, ("WLAN-Funkanalyse", "WiFi RF analysis")
    ),
    OPTION_WIFI_RF_GET_STATUS: _Setting(
        False,
        _is_bool,
        (
            "Funkanalyse: Auslastung des Kanals messen",
            "RF analysis: measure how busy the channel is",
        ),
        OPTION_WIFI_RF_ENABLED,
    ),
    OPTION_WIFI_RF_ASSOCLIST: _Setting(
        False,
        _is_bool,
        (
            "Funkanalyse: Übertragungsfehler je Gerät",
            "RF analysis: transmission errors per device",
        ),
        OPTION_WIFI_RF_ENABLED,
    ),
    OPTION_WIFI_RF_LISTS: _Setting(
        False,
        _is_bool,
        (
            "Funkanalyse: erlaubte Kanäle lesen",
            "RF analysis: read allowed channels",
        ),
        OPTION_WIFI_RF_ENABLED,
    ),
    OPTION_WIFI_RF_EVERY_N_POLLS: _Setting(
        DEFAULT_WIFI_RF_EVERY_N_POLLS,
        _in_range(WIFI_RF_EVERY_N_POLLS_MIN, WIFI_RF_EVERY_N_POLLS_MAX),
        (
            "Funkanalyse: Abstand der Messungen",
            "RF analysis: interval of the measurements",
        ),
        OPTION_WIFI_RF_ENABLED,
    ),
    OPTION_TRAFFIC_ENABLED: _Setting(
        False, _is_bool, ("Datenverkehr messen", "Measure traffic")
    ),
    OPTION_TRAFFIC_STATION_DETAIL: _Setting(
        False,
        _is_bool,
        (
            "Fehlende Werte je WLAN-Gerät ergänzen",
            "Add missing values per Wi-Fi device",
        ),
        OPTION_TRAFFIC_ENABLED,
    ),
    OPTION_TRAFFIC_SYSFS_FALLBACK: _Setting(
        False,
        _is_bool,
        ("Fehlende Werte je Anschluss ergänzen", "Add missing values per port"),
        OPTION_TRAFFIC_ENABLED,
    ),
    OPTION_TRAFFIC_OFFLOAD_PROBE: _Setting(
        False,
        _is_bool,
        (
            "Beschleunigung des Routers berücksichtigen",
            "Take the router's acceleration into account",
        ),
        OPTION_TRAFFIC_ENABLED,
    ),
    OPTION_TRAFFIC_HISTORY_PROFILE: _Setting(
        DEFAULT_TRAFFIC_HISTORY_PROFILE,
        _one_of(TRAFFIC_HISTORY_PROFILES),
        ("Wie lange Werte aufgehoben werden", "How long values are kept"),
        OPTION_TRAFFIC_ENABLED,
    ),
    CONF_EXTENDED_WIFI_SENSORS: _Setting(
        False,
        _is_bool,
        ("Zusätzliche WLAN-Sensoren anlegen", "Create additional Wi-Fi sensors"),
    ),
    OPTION_AWAY_DELAY: _Setting(
        DEFAULT_AWAY_DELAY_S,
        _in_range(AWAY_DELAY_MIN_S, AWAY_DELAY_MAX_S),
        (
            "Wartezeit, bis ein Gerät als abwesend gilt (Sekunden)",
            "Delay before a device counts as away (seconds)",
        ),
    ),
    OPTION_RELEASE_CHECK: _Setting(
        True,
        _is_bool,
        (
            "Hinweis auf neue OpenWrt-Versionen",
            "Hint on new OpenWrt releases",
        ),
    ),
}

_ON_OFF = {True: ("an", "on"), False: ("aus", "off")}
_WORDS = {
    CONFIG_BACKUP_SCHEDULE_DAILY: ("täglich", "daily"),
    CONFIG_BACKUP_SCHEDULE_OFF: ("aus (nur von Hand)", "off (only by hand)"),
    "compact": ("kompakt", "compact"),
    "standard": ("Standard", "standard"),
}


def inherited_options(options: Mapping[str, Any]) -> dict[str, Any]:
    """The settings of a router that a new one would take over.

    Left out: what is at its default, what is not well formed, and what has
    no effect because the switch it belongs to is off. The details of a
    switch that is on are listed even at their default ("daily at 03:30"),
    so the owner sees what starts to run.
    """
    taken: dict[str, Any] = {}
    for key, setting in INHERITABLE.items():
        if setting.needs is not None and taken.get(setting.needs) is not True:
            continue
        value = options.get(key, setting.default)
        if not setting.valid(value):
            value = setting.default
        if value != setting.default or (setting.needs and value is not False):
            taken[key] = value
    return taken


def settings_list(taken: Mapping[str, Any], language: str | None) -> str:
    """``taken`` as a Markdown list, in the language of the server."""
    lang = 0 if (language or "").lower().startswith("de") else 1
    lines = []
    for key, value in taken.items():
        if isinstance(value, bool):
            shown = _ON_OFF[value][lang]
        else:
            shown = _WORDS[value][lang] if value in _WORDS else str(value)
        lines.append(f"- {INHERITABLE[key].names[lang]}: **{shown}**")
    return "\n".join(lines)
