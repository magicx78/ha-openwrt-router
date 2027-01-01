"""A new phone or laptop for the router's WireGuard (docs/vpn-devices.md).

``POST /api/openwrt_topology/vpn/devices`` makes the access and answers once
with the settings for the device, which the panel shows as a QR code.
``POST …/devices/remove`` takes an access made here away again. Administrators
only, and only for routers with the option ``vpn_add_devices`` (off by default).

The device's private key is made here, is in that one answer and nowhere else:
not stored, not logged, not in the audit, never on the router. The router gets
the public key. Home Assistant keeps name, date and the section on the router,
so that a lost phone can be locked out. The router's own private key is never
read, nor is ``uci network`` as a whole (remote_shell.py).
"""

from __future__ import annotations

import asyncio
import base64
import ipaddress
import logging
import re
import secrets
import time
from collections.abc import Iterable, Mapping
from typing import Any, Final

from aiohttp import web
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from .change_log import Change, ChangeError, Item, async_register_undo
from .const import DOMAIN, OPTION_VPN_ADD_DEVICES, is_switch_entry
from .heal_guard import TARGET_WIREGUARD, ManualAction, async_manual_action
from .remote_address import SAME, address_watch
from .remote_model import ddns_entries, tunnels
from .remote_peers import async_get_peers
from .remote_shell import (
    PEER_SECTION_PREFIX,
    RC_ADDRESS_IN_USE,
    RC_NOT_THERE,
    RC_UNSAVED_CHANGES,
)
from .store_guard import NotStoredError, async_save_or_later, async_save_surely
from .topology_panel import KEY_HASS, _IntelView
from .vpn_status import async_forget_vpn_status

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_topology/vpn/devices"
NO_STORE: Final = {"Cache-Control": "no-store"}
STORE_VERSION: Final = 1
STORE_KEY: Final = f"{DOMAIN}.vpn_devices"
MAX_NAME: Final = 40
_DATA_KEY: Final = f"{DOMAIN}_vpn_devices"
_HOST_RE: Final = re.compile(
    r"(?=.{1,253}(?::|$))([A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+)(?::(\d{1,5}))?"
)
_NETWORK_RE: Final = re.compile(r"[0-9A-Fa-f.:]+(?:/\d{1,3})?")
_KEY_RE: Final = re.compile(r"[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=")

# code -> HTTP status; the panel has the words
_ERRORS: Final = {
    "invalid_request": 400,
    "switched_off": 403,
    "not_found": 404,
    "name_used": 409,
    "tunnel_off": 409,
    "tunnel_is_client": 409,
    "no_address": 409,
    "unsaved_changes": 409,
    "repair_running": 409,
    "not_confirmed": 502,
    "not_stored": 507,
}


class VpnDeviceError(Exception):
    """A refused request; ``code`` is what the panel translates."""

    def __init__(self, code: str) -> None:
        """Keep the code."""
        super().__init__(code)
        self.code = code


# --- rules (pure) -------------------------------------------------------------


def new_key() -> tuple[str, str]:
    """A private key like ``wg genkey`` makes it, and its public key."""
    raw = bytearray(secrets.token_bytes(32))
    raw[0] &= 248
    raw[31] = (raw[31] & 127) | 64
    public = X25519PrivateKey.from_private_bytes(bytes(raw)).public_key()
    return (
        base64.b64encode(raw).decode(),
        base64.b64encode(public.public_bytes(Encoding.Raw, PublicFormat.Raw)).decode(),
    )


def parse_facts(text: str) -> tuple[str, int, list[ipaddress.IPv4Network]]:
    """Public key and port of the tunnel, and the IPv4 networks of its peers."""
    lines = text.splitlines()
    if (
        len(lines) < 2
        or not _KEY_RE.fullmatch(lines[0])
        or not lines[1].isdigit()
        or not 0 < int(lines[1]) < 65536
    ):
        raise VpnDeviceError("not_confirmed")
    used = []
    for word in _NETWORK_RE.findall(" ".join(lines[2:]).replace("(none)", "")):
        try:
            network = ipaddress.ip_network(word, strict=False)
        except ValueError:
            continue
        if isinstance(network, ipaddress.IPv4Network):
            used.append(network)
    return lines[0], int(lines[1]), used


def _interface(data: Any, name: str) -> ipaddress.IPv4Interface | None:
    for row in getattr(data, "network_interfaces", None) or []:
        if isinstance(row, Mapping) and row.get("logical_name") == name:
            try:
                return ipaddress.IPv4Interface(
                    f"{row.get('ipv4_addr')}/{int(row.get('prefix_len') or 0)}"
                )
            except (ValueError, TypeError):
                return None
    return None


def free_address(
    own: ipaddress.IPv4Interface | None, used: Iterable[ipaddress.IPv4Network]
) -> ipaddress.IPv4Address:
    """The first address of the tunnel's network nobody has.

    A tunnel that sends everything to its peer leads out to a VPN provider or
    to another home: a phone cannot come in there.
    """
    taken = list(used)
    if any(network.prefixlen == 0 for network in taken):
        raise VpnDeviceError("tunnel_is_client")
    if own is None or not 16 <= own.network.prefixlen <= 30:
        raise VpnDeviceError("no_address")
    for address in own.network.hosts():
        if address != own.ip and not any(address in network for network in taken):
            return address
    raise VpnDeviceError("no_address")


def home_networks(data: Any, tunnel: str) -> list[str]:
    """What the device reaches through the tunnel: the home network and the VPN."""
    found = [_interface(data, name) for name in ("lan", tunnel)]
    return sorted({str(item.network) for item in found if item is not None})


def device_config(
    *,
    private: str,
    address: str,
    server: str,
    endpoint: str,
    networks: Iterable[str],
    dns: str | None,
) -> str:
    """The text the WireGuard app reads, as a file and from the QR code."""
    lines = ["[Interface]", f"PrivateKey = {private}", f"Address = {address}/32"]
    if dns is not None:
        lines.append(f"DNS = {dns}")
    lines += [
        "",
        "[Peer]",
        f"PublicKey = {server}",
        f"AllowedIPs = {', '.join(networks)}",
        f"Endpoint = {endpoint}",
    ]
    return "\n".join(lines) + "\n"


def parse_host(value: Any) -> tuple[str, int | None]:
    """``name`` or ``name:port`` of the line, as typed."""
    match = _HOST_RE.fullmatch(value.strip()) if isinstance(value, str) else None
    if match is None:
        raise VpnDeviceError("invalid_request")
    port = int(match[2]) if match[2] else None
    if port is not None and not 0 < port < 65536:
        raise VpnDeviceError("invalid_request")
    return match[1].lower(), port


def parse_name(value: Any) -> str:
    """A name for people; it is also the peer's description on the router."""
    name = " ".join(value.split()) if isinstance(value, str) else ""
    if (
        not 0 < len(name) <= MAX_NAME
        or not name.isprintable()
        or set(name) & set("'\"\\`$")
    ):
        raise VpnDeviceError("invalid_request")
    return name


# --- what Home Assistant keeps ----------------------------------------------------


class DeviceList:
    """Accesses made here: router -> section on the router -> name, tunnel, date."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Nothing is read yet."""
        self.hass = hass
        self.lock = asyncio.Lock()  # one change at a time
        self._loading = asyncio.Lock()
        self._store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, STORE_KEY)
        self._items: dict[str, dict[str, dict[str, Any]]] | None = None

    async def async_items(self, entry_id: str) -> dict[str, dict[str, Any]]:
        """The accesses of one router."""
        async with self._loading:
            if self._items is None:
                raw = await self._store.async_load()
                self._items = raw if isinstance(raw, dict) else {}
        return self._items.setdefault(entry_id, {})

    async def async_save(self, *, before_change: bool = False) -> None:
        """Write now; routers that are gone are left out.

        ``before_change``: the router is not touched yet and the entry is the
        way to take the device off again, so a disk that refuses raises
        NotStoredError. Otherwise the router's answer stays the answer and
        the write is tried again later.
        """
        what = "The list of VPN devices"
        save = async_save_surely if before_change else async_save_or_later
        # A write that is not on disk is made up for with what holds then.
        await save(self._store, self._data(), what, self._data)

    def _data(self) -> dict[str, Any]:
        known = {e.entry_id for e in self.hass.config_entries.async_entries(DOMAIN)}
        return {k: v for k, v in (self._items or {}).items() if v and k in known}


def device_list(hass: HomeAssistant) -> DeviceList:
    """The one list."""
    found: DeviceList = hass.data.setdefault(_DATA_KEY, None) or DeviceList(hass)
    hass.data[_DATA_KEY] = found
    return found


def _hosts(watch: Any, data: Any) -> list[str]:
    """The router's DDNS names; first the ones known to point at this home."""
    good, others = [], []
    for item in ddns_entries(data):
        name = str(item.get("domain") or "")
        if _HOST_RE.fullmatch(name):
            same = watch is not None and watch.verdict(item) == SAME
            (good if same else others).append(name)
    return list(dict.fromkeys([*good, *others]))


async def async_devices(
    hass: HomeAssistant, entry: Any, tunnel: str, data: Any
) -> dict[str, Any]:
    """What the panel needs to offer a new device (administrators only)."""
    items = await device_list(hass).async_items(entry.entry_id)
    return {
        "allowed": (entry.options or {}).get(OPTION_VPN_ADD_DEVICES) is True,
        "hosts": _hosts(address_watch(hass, entry.entry_id), data),
        "made_here": [
            {"id": key, "name": item.get("name"), "created": item.get("created")}
            for key, item in items.items()
            if item.get("tunnel") == tunnel
        ],
    }


# --- adding and removing ----------------------------------------------------------


def _entry(hass: HomeAssistant, entry_id: Any) -> Any:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if (
            entry.entry_id == entry_id
            and not is_switch_entry(entry)
            and entry.state is ConfigEntryState.LOADED
        ):
            return entry
    raise VpnDeviceError("not_found")


def _raise_for(rc: int) -> None:
    if rc == RC_UNSAVED_CHANGES:
        raise VpnDeviceError("unsaved_changes")
    if rc == RC_ADDRESS_IN_USE:
        raise VpnDeviceError("no_address")
    if rc != 0:
        raise VpnDeviceError("not_confirmed")


async def _async_read_again(hass: HomeAssistant, entry_id: str) -> None:
    """The new list also for the panel and the switches of the accesses."""
    if (access := async_get_peers(hass, entry_id)) is not None:
        await access.async_refresh()
    async_forget_vpn_status(hass)


async def async_add_device(
    hass: HomeAssistant, body: Mapping[str, Any], context: Context
) -> dict[str, Any]:
    """Make an access; the only place that ever sees the private key."""
    entry = _entry(hass, body.get("router"))
    if (entry.options or {}).get(OPTION_VPN_ADD_DEVICES) is not True:
        raise VpnDeviceError("switched_off")
    name = parse_name(body.get("name"))
    host, port = parse_host(body.get("host"))
    tunnel = body.get("tunnel")
    if not isinstance(tunnel, str):
        raise VpnDeviceError("invalid_request")
    data = entry.runtime_data.coordinator.data
    if tunnel not in tunnels(data):
        raise VpnDeviceError("not_found")
    api = entry.runtime_data.api
    devices = device_list(hass)
    async with devices.lock:
        items = await devices.async_items(entry.entry_id)
        if any(item.get("name") == name for item in items.values()):
            raise VpnDeviceError("name_used")
        facts = await api.async_read_tunnel_facts(tunnel)
        if facts is None:
            raise VpnDeviceError("tunnel_off")
        server, listen_port, used = parse_facts(facts)
        own = _interface(data, tunnel)
        address = str(free_address(own, used))
        private, public = new_key()
        section = f"{PEER_SECTION_PREFIX}{secrets.token_hex(4)}"
        async with async_manual_action(
            hass,
            entry.entry_id,
            ManualAction.VPN_DEVICE_ADD,
            TARGET_WIREGUARD,
            context,
        ) as outcome:
            outcome.note(Change(kind=KIND_DEVICE, ref=section, name=name, after=tunnel))
            # The record first: what may be on the router can be taken away.
            items[section] = {
                "name": name,
                "tunnel": tunnel,
                "created": round(time.time()),
            }
            try:
                await devices.async_save(before_change=True)
            except NotStoredError:
                del items[section]
                raise
            rc = await api.async_add_tunnel_peer(tunnel, section, public, address, name)
            if rc != 0:
                del items[section]
                await devices.async_save()
                _raise_for(rc)
    await _async_read_again(hass, entry.entry_id)
    everything = body.get("everything") is True
    return {
        "id": section,
        "name": name,
        "config": device_config(
            private=private,
            address=address,
            server=server,
            endpoint=f"{host}:{port or listen_port}",
            # with everything also IPv6, or it would go around the tunnel
            networks=["0.0.0.0/0", "::/0"]
            if everything
            else home_networks(data, tunnel),
            dns=str(own.ip) if everything and own is not None else None,
        ),
    }


async def async_remove_device(
    hass: HomeAssistant, body: Mapping[str, Any], context: Context
) -> None:
    """Take an access made here off the router; works also with the option off."""
    entry = _entry(hass, body.get("router"))
    devices = device_list(hass)
    async with devices.lock:
        items = await devices.async_items(entry.entry_id)
        section = body.get("id")
        item = items.get(section) if isinstance(section, str) else None
        if item is None:
            raise VpnDeviceError("not_found")
        async with async_manual_action(
            hass,
            entry.entry_id,
            ManualAction.VPN_DEVICE_REMOVE,
            TARGET_WIREGUARD,
            context,
        ) as outcome:
            # Its key is not kept here, so there is no way back.
            outcome.note(
                Change(
                    kind=KIND_DEVICE,
                    ref=str(section),
                    name=str(item.get("name") or ""),
                    before=str(item.get("tunnel")),
                    final=True,
                )
            )
            rc = await entry.runtime_data.api.async_remove_tunnel_peer(
                str(item.get("tunnel")), str(section)
            )
            if rc != RC_NOT_THERE:  # somebody removed it on the router: fine
                _raise_for(rc)
        items.pop(str(section), None)
        await devices.async_save()
    await _async_read_again(hass, entry.entry_id)


# --- the list of changes ---------------------------------------------------------

KIND_DEVICE: Final = "vpn.device"


async def _device_state(hass: HomeAssistant, change: Item) -> str | None:
    """The tunnel of an access made here; None: there is none any more."""
    items = await device_list(hass).async_items(change.entry_id)
    found = items.get(change.ref)
    return None if found is None else str(found.get("tunnel"))


async def _device_back(hass: HomeAssistant, change: Item, context: Context) -> None:
    try:
        await async_remove_device(
            hass, {"router": change.entry_id, "id": change.ref}, context
        )
    except VpnDeviceError as err:
        raise ChangeError(err.code) from err


@callback
def async_register_vpn_undo(hass: HomeAssistant) -> None:
    """Adding a device can be taken back; removing one cannot."""
    async_register_undo(
        hass,
        KIND_DEVICE,
        state=_device_state,
        undo=_device_back,
        asks_router=False,
    )


# --- routes ---------------------------------------------------------------------


class _DevicesView(_IntelView):
    """Administrators only; errors as a code, never the router's text."""

    fields: frozenset[str] = frozenset()

    async def _run(self, hass: HomeAssistant, body: Any, context: Context) -> Any:
        raise NotImplementedError

    async def post(self, request: web.Request) -> web.Response:
        """POST, so that no log of addresses holds the answer's subject."""
        if (blocked := self._check(request, write=True)) is not None:
            return blocked
        user = request.get(KEY_HASS_USER)
        try:
            try:
                body = await request.json()
            except (ValueError, RecursionError):
                raise VpnDeviceError("invalid_request") from None
            if not isinstance(body, dict) or set(body) - self.fields:
                raise VpnDeviceError("invalid_request")
            answer = await self._run(
                request.app[KEY_HASS], body, Context(user_id=getattr(user, "id", None))
            )
        except VpnDeviceError as err:
            return self._refused(err.code)
        except NotStoredError:
            return self._refused("not_stored")
        except HomeAssistantError:
            return self._refused("repair_running")
        except Exception as err:  # noqa: BLE001 - the type only, no router text
            _LOGGER.warning("VPN device: no result (%s)", type(err).__name__)
            return self._refused("not_confirmed")
        return self.json(answer, headers=NO_STORE)

    def _refused(self, code: str) -> web.Response:
        return self.json_message(
            code, status_code=_ERRORS[code], message_code=code, headers=NO_STORE
        )


class OpenWrtVpnDevicesView(_DevicesView):
    """Make an access."""

    url = URL
    name = "api:openwrt_topology:vpn:devices"
    fields = frozenset({"router", "tunnel", "name", "host", "everything"})

    async def _run(self, hass: HomeAssistant, body: Any, context: Context) -> Any:
        return await async_add_device(hass, body, context)


class OpenWrtVpnDeviceRemoveView(_DevicesView):
    """Take an access away."""

    url = f"{URL}/remove"
    name = "api:openwrt_topology:vpn:devices:remove"
    fields = frozenset({"router", "id"})

    async def _run(self, hass: HomeAssistant, body: Any, context: Context) -> Any:
        await async_remove_device(hass, body, context)
        return {}
