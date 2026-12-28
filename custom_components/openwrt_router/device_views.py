"""Device list and device records: the routes of the panel.

``GET /api/openwrt_router/devices`` lists the devices the routers know (Wi-Fi,
cable, only a DHCP lease) and those with a record, for everyone who may see
the panel; owner and note for administrators only.
``POST /api/openwrt_router/devices/record`` changes one record
(administrators). ``POST /api/openwrt_router/devices/wake`` sends the wake
signal to one of these devices (administrators, ``wake``). None of them calls a
router.
Checks and errors as in the sister routes (``usage_views``).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, Final

from aiohttp import web
from homeassistant.components.http import KEY_HASS_USER, HomeAssistantView
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import DOMAIN, is_switch_entry
from .device_records import (
    KINDS,
    DeviceRecords,
    RecordError,
    async_get_device_records,
    mac_key,
    public,
)
from .mac_utils import is_locally_administered
from .oui import lookup_vendor
from .security_center import async_get_security_center
from .security_views import NO_STORE, RequestError, error_response, read_body
from .topology_mesh import _apply_ha_names, _build_known_router_index
from .topology_ports import normalize_mac
from .usage_views import _check
from .wake import async_wake
from .wired_presence import wired_devices

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_router/devices"
MAX_DEVICES: Final = 1000


def _text(value: Any) -> str | None:
    text = value.strip() if isinstance(value, str) else ""
    return text if text and text != "*" else None


def _merge(found: dict[str, dict[str, Any]], mac: Any, **facts: Any) -> None:
    """Add facts to a device; what is known first stays."""
    if (key := mac_key(mac)) is None:
        return
    device = found.setdefault(key, {})
    for name, value in facts.items():
        if value is not None and device.get(name) is None:
            device[name] = value


def collect_devices(entries: list[Any]) -> dict[str, dict[str, Any]]:
    """MAC -> hostname, ip, link, router and Wi-Fi network from the last polls.

    ``link`` is ``wifi`` or ``cable`` for a device a router saw in its last
    poll, else missing: an old DHCP lease does not say a device is there.
    """
    found: dict[str, dict[str, Any]] = {}
    loaded = []
    for entry in entries:
        coordinator = getattr(getattr(entry, "runtime_data", None), "coordinator", None)
        data = getattr(coordinator, "data", None)
        if data is not None:
            up = getattr(coordinator, "last_update_success", False) is True
            loaded.append((entry, data, up))
    # The routers themselves are no devices of the user.
    index = _build_known_router_index(
        [(e.entry_id, str(e.data.get("host", "")), d) for e, d, _up in loaded]
    )[1]
    own = {normalize_mac(m) for meta in index.values() for m in meta.get("macs") or ()}

    for entry, data, up in loaded:
        for client in data.clients or ():
            _merge(
                found,
                client.get("mac"),
                hostname=_text(client.get("hostname")),
                ip=_text(client.get("ip")),
                random_mac=client.get("random_mac"),
                link="wifi" if up else None,
                router=entry.title if up else None,
                router_id=entry.entry_id if up else None,
                ssid=_text(client.get("ssid")) if up else None,
            )
    # The rule of the wired trackers; only a socket counts as a cable. A device
    # behind a foreign access point looks the same.
    sockets = {
        (entry.entry_id, p.get("name")): entry.title
        for entry, data, _up in loaded
        for p in data.port_stats or ()
        if p.get("jack") is not False
    }
    live = [(entry.entry_id, data) for entry, data, up in loaded if up]
    for mac, seen in wired_devices(live).items():
        if (title := sockets.get((seen.router_id, seen.port))) is not None:
            _merge(found, mac, link="cable", router=title, router_id=seen.router_id)
    for _entry, data, _up in loaded:
        for mac, lease in (data.dhcp_leases or {}).items():
            _merge(
                found,
                mac,
                hostname=_text(lease.get("hostname")),
                ip=_text(lease.get("ip")),
            )
    for _entry, data, _up in loaded:
        for mac, ip in (getattr(data, "arp_table", None) or {}).items():
            if mac_key(mac) in found:
                _merge(found, mac, ip=_text(ip))
    return {mac: facts for mac, facts in found.items() if mac not in own}


def _router_entries(hass: HomeAssistant) -> list[Any]:
    entries = hass.config_entries.async_entries(DOMAIN)
    return [e for e in entries if not is_switch_entry(e)]


def _trust_states(hass: HomeAssistant) -> Callable[[str], str | None]:
    """MAC -> trust state of the Security Center; None while it is off."""
    center = async_get_security_center(hass)
    if center is None or not center.enabled:
        return lambda _mac: None
    now = dt_util.utcnow().timestamp()
    return lambda mac: center.trust.state(mac, now).value


def device_list(
    hass: HomeAssistant, records: DeviceRecords, *, admin: bool
) -> dict[str, Any]:
    """Body of ``GET``."""
    entries = _router_entries(hass)
    found = collect_devices(entries)
    for mac in records.macs():
        found.setdefault(mac, {})
    nodes = [
        {"type": "client", "attributes": {**facts, "mac": mac}}
        for mac, facts in found.items()
    ]
    _apply_ha_names(hass, nodes, entries)
    trust = _trust_states(hass) if admin else None
    rows = []
    for node in nodes:
        attrs = node["attributes"]
        mac, record = attrs["mac"], records.get(attrs["mac"])
        private = attrs.get("random_mac")
        rows.append(
            {
                "mac": mac,
                "ha_name": attrs.get("ha_name"),
                "ha_name_source": attrs.get("ha_name_source"),
                "hostname": attrs.get("hostname"),
                "ip": attrs.get("ip"),
                "manufacturer": attrs.get("ha_manufacturer"),
                "vendor": lookup_vendor(mac),
                "random_mac": private
                if isinstance(private, bool)
                else is_locally_administered(mac),
                "link": attrs.get("link"),
                "router": attrs.get("router"),
                "record": None if record is None else public(record, admin=admin),
                **({} if trust is None else {"trust": trust(mac)}),
            }
        )
    # Devices with a record and those that are there survive the cut.
    rows.sort(key=lambda r: (r["record"] is None, r["link"] is None, r["mac"]))
    return {
        "v": 1,
        "generated_at": round(dt_util.utcnow().timestamp()),
        "can_edit": admin,
        "kinds": list(KINDS),
        "total": len(rows),
        "devices": rows[:MAX_DEVICES],
    }


def _access(request: web.Request, *, write: bool = False) -> tuple[Any, Any, bool]:
    """Rights, then (hass, records, is the reader an administrator)."""
    hass = _check(request, write=write)
    records = async_get_device_records(hass)
    if records is None:
        raise RequestError(503, "not_running")
    admin = getattr(request.get(KEY_HASS_USER), "is_admin", False) is True
    return hass, records, admin


def _failed(err: Exception) -> web.Response:
    # Only the type: the message may carry names or addresses.
    _LOGGER.warning("Device request failed: %s", type(err).__name__)
    return error_response(RequestError(500, "internal"))


def _raw(value: Any) -> Any:
    """Checked by ``DeviceRecords``, which knows the limits."""
    return value


class DeviceListView(HomeAssistantView):
    """All devices with their records."""

    url = URL
    name = "api:openwrt_router:devices"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        """Return the list."""
        try:
            hass, records, admin = _access(request)
            body = device_list(hass, records, admin=admin)
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(err)
        return self.json(body, headers=dict(NO_STORE))


class DeviceRecordView(HomeAssistantView):
    """Change the record of one device (administrators only)."""

    url = f"{URL}/record"
    name = "api:openwrt_router:devices:record"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """``{"mac", "name"?, "kind"?, "owner"?, "note"?}``; null clears."""
        try:
            _hass, records, admin = _access(request, write=True)
            fields = ("mac", "name", "kind", "owner", "note")
            body = await read_body(
                request, dict.fromkeys(fields, _raw), required=("mac",)
            )
            mac = body.pop("mac")
            if not body:
                raise RequestError(400, "invalid_request", field="body", reason="empty")
            try:
                await records.async_update(mac, body)
            except RecordError as err:
                raise RequestError(
                    400, "invalid_request", field=err.field, reason=err.reason
                ) from None
            record = records.get(mac)
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(err)
        return self.json(
            {"record": None if record is None else public(record, admin=admin)},
            headers=dict(NO_STORE),
        )


class DeviceWakeView(HomeAssistantView):
    """Send the wake signal to one known device (administrators only)."""

    url = f"{URL}/wake"
    name = "api:openwrt_router:devices:wake"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """``{"mac"}`` -> ``{"near"}``: is it in a network of Home Assistant."""
        try:
            hass, records, _admin = _access(request, write=True)
            body = await read_body(request, {"mac": _raw}, required=("mac",))
            if (mac := mac_key(body["mac"])) is None:
                raise RequestError(
                    400, "invalid_request", field="mac", reason="invalid"
                )
            found = collect_devices(_router_entries(hass))
            if mac not in found and records.get(mac) is None:
                raise RequestError(404, "not_found")
            sent, near = await async_wake(hass, mac, found.get(mac, {}).get("ip"))
            if not sent:
                raise RequestError(503, "not_sent")
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(err)
        return self.json({"near": near}, headers=dict(NO_STORE))


@callback
def async_register_device_views(hass: HomeAssistant) -> None:
    """Register the routes (called once per Home Assistant instance)."""
    if getattr(hass, "http", None) is None:
        return
    hass.http.register_view(DeviceListView())
    hass.http.register_view(DeviceRecordView())
    hass.http.register_view(DeviceWakeView())
