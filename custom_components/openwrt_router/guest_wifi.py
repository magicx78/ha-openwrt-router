"""Guest Wi-Fi with a QR code for the panel (docs/guest-wifi.md).

Routes below ``/api/openwrt_topology/guest_wifi``:

* ``GET``          guest networks from the last poll, no password, no router
                   call. Admins, or every user while the panel is open to all.
* ``POST release`` release or withdraw one network (administrators only).
* ``POST show``    password and QR text of ONE released network.
                   Administrators, or every panel user if the release says so.

The Wi-Fi password is a secret. It is read from the router for each ``show``,
goes into that one answer (``Cache-Control: no-store``) and nowhere else: no
entity, snapshot, option, audit entry, log line or exception text holds it.

Never the main Wi-Fi: before every release AND every ``show`` the wireless
config of all loaded routers is checked. A network is refused when any router
bridges it into ``lan`` (or names no network for it), or when its password is
also the password of another network.

Nothing here changes a router.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from aiohttp import web
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .const import (
    DOMAIN,
    GUEST_SSID_KEYWORDS,
    OPTION_GUEST_WIFI_QR,
    RADIO_KEY_ENABLED,
    RADIO_KEY_IS_GUEST,
    RADIO_KEY_MODE,
    RADIO_KEY_SSID,
    is_switch_entry,
)
from .topology_panel import KEY_HASS, _IntelView

_LOGGER = logging.getLogger(__name__)

BASE_URL: Final = "/api/openwrt_topology/guest_wifi"
NO_STORE: Final = {"Cache-Control": "no-store"}
SSID_MAX_BYTES: Final = 32
READ_TIMEOUT_S: Final = 20
HOME_NETWORK: Final = "lan"
_LOCK_KEY: Final = f"{DOMAIN}_guest_wifi_lock"
_AP_MODES: Final = frozenset({"", "ap", "master"})

EVENT_RELEASED: Final = "guest_wifi.released"
EVENT_WITHDRAWN: Final = "guest_wifi.withdrawn"
EVENT_SHOWN: Final = "guest_wifi.password_shown"

# code -> (HTTP status, message)
_ERRORS: Final[Mapping[str, tuple[int, str]]] = {
    "invalid_request": (400, "Invalid request"),
    "confirm_required": (409, "This network does not look like a guest network"),
    "not_released": (404, "This network is not released for the QR code"),
    "not_allowed": (403, "This network is available to administrators only"),
    "not_found": (404, "No router has this network"),
    "home_network": (409, "This network leads into the home network"),
    "shared_password": (409, "Another network uses the same password"),
    "no_password": (409, "No password is stored for this network"),
    "unsupported_security": (409, "This kind of security has no QR code"),
    "unreachable": (502, "No router could be read"),
}


class GuestWifiError(Exception):
    """A refused request; carries a code, never router data."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class GuestAccess:
    """How to join one network. ``password`` stays out of ``repr``."""

    ssid: str
    password: str | None = field(repr=False)
    hidden: bool = False


# --- rules (pure) -------------------------------------------------------------


def looks_like_guest(ssid: str) -> bool:
    """True if the name says guest network (same words as the entities)."""
    lower = ssid.lower()
    return any(word in lower for word in GUEST_SSID_KEYWORDS)


def _escape(text: str) -> str:
    return "".join(f"\\{c}" if c in '\\;,:"' else c for c in text)


def qr_text(access: GuestAccess) -> str:
    """The ``WIFI:`` text phones read from a QR code."""
    parts = [f"T:{'nopass' if access.password is None else 'WPA'}"]
    parts.append(f"S:{_escape(access.ssid)}")
    if access.password is not None:
        parts.append(f"P:{_escape(access.password)}")
    if access.hidden:
        parts.append("H:true")
    return f"WIFI:{';'.join(parts)};;"


def _words(value: Any) -> list[str]:
    """A uci option or list as its words."""
    items = value if isinstance(value, list | tuple) else [value]
    return [w for item in items if isinstance(item, str) for w in item.split()]


def _on(value: Any) -> bool:
    return str(value).strip().lower() in {"1", "yes", "on", "true", "enabled"}


def _secrets(section: Mapping[str, Any]) -> set[str]:
    found: set[str] = set()
    for option in ("key", "sae_password"):
        value = section.get(option)
        items = value if isinstance(value, list | tuple) else [value]
        found.update(item for item in items if isinstance(item, str) and item)
    return found


def _access(ssid: str, section: Mapping[str, Any]) -> GuestAccess:
    """Access data of one ``wifi-iface`` section."""
    hidden = _on(section.get("hidden"))
    raw = section.get("encryption")
    kind = raw.split("+")[0].strip().lower() if isinstance(raw, str) else ""
    if kind in ("", "none", "owe"):
        return GuestAccess(ssid, None, hidden)
    if not kind.startswith(("psk", "sae")):
        raise GuestWifiError("unsupported_security")  # WEP, WPA-Enterprise
    key = section.get("key")
    if not isinstance(key, str) or not key:
        raise GuestWifiError("no_password")
    if len(key) == 64 and all(c in "0123456789abcdefABCDEF" for c in key):
        raise GuestWifiError("unsupported_security")  # raw key, no passphrase
    return GuestAccess(ssid, key, hidden)


def find_access(configs: Iterable[Mapping[str, Any]], ssid: str) -> GuestAccess:
    """Access data of ``ssid`` from the wireless configs of all read routers.

    Raises ``GuestWifiError`` when the network is missing, is or may be the
    home network, shares its password, or cannot be put into a QR code.
    """
    own: list[tuple[bool, Mapping[str, Any]]] = []
    foreign: set[str] = set()
    for config in configs:
        for section in config.values():
            if not isinstance(section, Mapping) or section.get(".type") != "wifi-iface":
                continue
            mode = str(section.get("mode") or "ap").lower()
            if section.get("ssid") != ssid:
                foreign |= _secrets(section)
                continue
            if mode != "ap":  # a repeater joined to this very network
                continue
            device = config.get(str(section.get("device")))
            off = _on(section.get("disabled")) or (
                isinstance(device, Mapping) and _on(device.get("disabled"))
            )
            own.append((off, section))
    if not own:
        raise GuestWifiError("not_found")
    for _off, section in own:
        networks = {word.lower() for word in _words(section.get("network"))}
        if not networks or HOME_NETWORK in networks:
            raise GuestWifiError("home_network")
    if any(_secrets(section) & foreign for _off, section in own):
        raise GuestWifiError("shared_password")
    own.sort(key=lambda item: item[0])  # switched-on sections first
    return _access(ssid, own[0][1])


# --- Home Assistant side --------------------------------------------------------


def _router_entries(hass: HomeAssistant) -> list[Any]:
    return [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if not is_switch_entry(entry)
    ]


def _coordinators(hass: HomeAssistant) -> list[Any]:
    found = []
    for entry in _router_entries(hass):
        if getattr(entry, "state", None) is not ConfigEntryState.LOADED:
            continue
        runtime = getattr(entry, "runtime_data", None)
        coordinator = getattr(runtime, "coordinator", None)
        if coordinator is not None:
            found.append(coordinator)
    return found


def _stored(entry: Any) -> dict[str, bool]:
    raw = (getattr(entry, "options", None) or {}).get(OPTION_GUEST_WIFI_QR)
    out: dict[str, bool] = {}
    for item in raw if isinstance(raw, list | tuple) else ():
        if isinstance(item, Mapping) and isinstance(item.get("ssid"), str):
            out[item["ssid"]] = item.get("all_users") is True
    return out


def releases(hass: HomeAssistant) -> dict[str, bool]:
    """Released SSID -> open to every panel user (one list for the fleet)."""
    out: dict[str, bool] = {}
    for entry in _router_entries(hass):
        for ssid, all_users in _stored(entry).items():
            # entries that disagree: the stricter value counts
            out[ssid] = out.get(ssid, True) and all_users
    return out


def _store(hass: HomeAssistant, released: Mapping[str, bool]) -> None:
    value = [{"ssid": s, "all_users": a} for s, a in sorted(released.items())]
    for entry in _router_entries(hass):
        options = dict(entry.options)
        if options.get(OPTION_GUEST_WIFI_QR, []) != value:
            options[OPTION_GUEST_WIFI_QR] = value
            hass.config_entries.async_update_entry(entry, options=options)


def network_list(hass: HomeAssistant, is_admin: bool) -> dict[str, Any]:
    """Body of ``GET``: names and states from the last poll, no password."""
    seen: dict[str, dict[str, bool]] = {}
    for coordinator in _coordinators(hass):
        data = getattr(coordinator, "data", None)
        fresh = coordinator.last_update_success is True
        for radio in getattr(data, "wifi_radios", None) or []:
            ssid = radio.get(RADIO_KEY_SSID)
            mode = str(radio.get(RADIO_KEY_MODE) or "").lower()
            if not isinstance(ssid, str) or not ssid or mode not in _AP_MODES:
                continue
            state = seen.setdefault(ssid, {"guest": False, "known": False, "on": False})
            state["guest"] |= bool(radio.get(RADIO_KEY_IS_GUEST))
            state["known"] |= fresh
            state["on"] |= fresh and bool(radio.get(RADIO_KEY_ENABLED))
    released = releases(hass)
    networks = []
    for ssid in sorted({s for s, v in seen.items() if v["guest"]} | set(released)):
        state = seen.get(ssid, {})
        item: dict[str, Any] = {
            "ssid": ssid,
            # None: no router answers, or none reports the network
            "active": state["on"] if state.get("known") else None,
            "can_show": ssid in released and (is_admin or released[ssid]),
        }
        if is_admin:
            item["released"] = ssid in released
            item["all_users"] = released.get(ssid, False)
        networks.append(item)
    body: dict[str, Any] = {"networks": networks, "can_manage": is_admin}
    if is_admin:
        listed = {n["ssid"] for n in networks}
        body["others"] = sorted(set(seen) - listed)
    return body


async def _read_config(coordinator: Any) -> dict[str, Any] | None:
    """Wireless config of one router, or None; logs the error type only."""
    try:
        async with asyncio.timeout(READ_TIMEOUT_S):
            return await coordinator.api.async_read_wireless_secrets()
    except Exception as err:  # noqa: BLE001 - the other routers still count
        _LOGGER.debug("Wireless config not read (%s)", type(err).__name__)
        return None


async def async_get_access(hass: HomeAssistant, ssid: str) -> GuestAccess:
    """Read every loaded router once and apply the rules of ``find_access``."""
    lock: asyncio.Lock = hass.data.setdefault(_LOCK_KEY, asyncio.Lock())
    async with lock:
        answers = await asyncio.gather(*(_read_config(c) for c in _coordinators(hass)))
    configs = [answer for answer in answers if answer is not None]
    if not configs:
        raise GuestWifiError("unreachable")
    return find_access(configs, ssid)


async def async_audit(
    hass: HomeAssistant,
    event_type: str,
    user_id: str | None,
    data: dict[str, Any],
    module: str = "guest_wifi",
) -> None:
    """One audit entry (who, when, what kind; no SSID, no password).

    Also used by ``wifi_pass_engine``; ``event_type`` begins with ``module``.
    """
    try:
        from .config_api import async_get_configuration_api
        from .core_models import Actor, ActorKind, EventResult

        api = await async_get_configuration_api(hass, 1)
        unregister = api.register_event_prefix(f"{module}.", module=module)
        try:
            api.emit(
                event_type,
                source=module,
                result=EventResult.SUCCESS,
                actor=Actor(kind=ActorKind.USER, user_id=user_id, module=module),
                data=data,
                security_relevant=True,
            )
        finally:
            unregister()
    except Exception as err:  # noqa: BLE001 - the answer does not depend on it
        _LOGGER.warning("Wi-Fi: audit entry not written (%s)", type(err).__name__)


# --- routes ---------------------------------------------------------------------


class _GuestView(_IntelView):
    """Access checks of the panel routes; errors as code + fixed message."""

    def _refused(self, code: str) -> web.Response:
        status, message = _ERRORS[code]
        return self.json_message(
            message, status_code=status, message_code=code, headers=NO_STORE
        )

    @staticmethod
    def _user_id(request: web.Request) -> str | None:
        return getattr(request.get(KEY_HASS_USER), "id", None)

    @staticmethod
    async def _fields(request: web.Request, flags: frozenset[str]) -> dict[str, Any]:
        """``{"ssid": str, <flag>: bool}`` with known keys only."""
        try:
            body = await request.json()
        except (ValueError, RecursionError):
            raise GuestWifiError("invalid_request") from None
        if not isinstance(body, dict) or set(body) - flags - {"ssid"}:
            raise GuestWifiError("invalid_request")
        ssid = body.get("ssid")
        if (
            not isinstance(ssid, str)
            or not 0 < len(ssid.encode(errors="replace")) <= SSID_MAX_BYTES
            or any(not isinstance(body[k], bool) for k in flags & set(body))
        ):
            raise GuestWifiError("invalid_request")
        return body


class OpenWrtGuestWifiView(_GuestView):
    """Guest networks and their state; never a password."""

    url = BASE_URL
    name = "api:openwrt_topology:guest_wifi"

    async def get(self, request: web.Request) -> web.Response:
        """Return the list."""
        if (blocked := self._check(request)) is not None:
            return blocked
        body = network_list(request.app[KEY_HASS], self._is_admin(request))
        return self.json(body, headers=NO_STORE)


class OpenWrtGuestWifiReleaseView(_GuestView):
    """Release a network for the QR code, or withdraw it (admin only)."""

    url = f"{BASE_URL}/release"
    name = "api:openwrt_topology:guest_wifi:release"

    async def post(self, request: web.Request) -> web.Response:
        """``{ssid, released, all_users?, confirmed?}`` -> the new list."""
        if (blocked := self._check(request, write=True)) is not None:
            return blocked
        hass: HomeAssistant = request.app[KEY_HASS]
        try:
            body = await self._fields(
                request, frozenset({"released", "all_users", "confirmed"})
            )
            if "released" not in body:
                raise GuestWifiError("invalid_request")
            ssid = body["ssid"]
            if body["released"]:
                if not looks_like_guest(ssid) and body.get("confirmed") is not True:
                    raise GuestWifiError("confirm_required")
                await async_get_access(hass, ssid)
        except GuestWifiError as err:
            return self._refused(err.code)
        # Read after the last await, so two requests never undo each other
        current = releases(hass)
        if body["released"]:
            current[ssid] = body.get("all_users") is True
        else:
            current.pop(ssid, None)
        _store(hass, current)
        await async_audit(
            hass,
            EVENT_RELEASED if body["released"] else EVENT_WITHDRAWN,
            self._user_id(request),
            {"all_users": current.get(ssid, False)},
        )
        return self.json(network_list(hass, True), headers=NO_STORE)


class OpenWrtGuestWifiShowView(_GuestView):
    """Password and QR text of one released network."""

    url = f"{BASE_URL}/show"
    name = "api:openwrt_topology:guest_wifi:show"

    async def post(self, request: web.Request) -> web.Response:
        """``{ssid}`` -> ``{ssid, password, qr}``; POST so no log holds it."""
        if (blocked := self._check(request)) is not None:
            return blocked
        hass: HomeAssistant = request.app[KEY_HASS]
        try:
            ssid = (await self._fields(request, frozenset()))["ssid"]
            released = releases(hass)
            if ssid not in released:
                raise GuestWifiError("not_released")
            if not released[ssid] and not self._is_admin(request):
                raise GuestWifiError("not_allowed")
            access = await async_get_access(hass, ssid)
            # withdrawn while the routers were read
            if releases(hass).get(ssid) != released[ssid]:
                raise GuestWifiError("not_released")
        except GuestWifiError as err:
            return self._refused(err.code)
        await async_audit(hass, EVENT_SHOWN, self._user_id(request), {})
        return self.json(
            {
                "ssid": access.ssid,
                "password": access.password,
                "qr": qr_text(access),
            },
            headers=NO_STORE,
        )


def guest_wifi_views() -> tuple[_GuestView, ...]:
    """The routes of this module, bound with the panel."""
    return (
        OpenWrtGuestWifiView(),
        OpenWrtGuestWifiReleaseView(),
        OpenWrtGuestWifiShowView(),
    )
