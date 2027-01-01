"""Make, change and remove port forwards from the panel (docs/port-openings.md).

``GET  /api/openwrt_topology/port_openings/edit``: what the assistant needs to
ask (devices, Internet names, what was removed); no router call.
``POST`` with ``action``: ``check`` looks at the router and changes nothing,
``create``, ``change``, ``remove`` and ``restore`` write, ``allow`` switches the
router's option ``port_switches`` on. Administrators only.

Only port forwards from the internet are touched, never a zone, a standard rule
of OpenWrt or what devices opened themselves. What is removed is kept here with
all its settings, so that it can come back. Rules: port_assist.py; the shell
commands, which take a failed change back on the router: remote_shell.py.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import secrets
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping
from typing import Any, Final

from aiohttp import web
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.network import NoURLAvailableError, get_url
from homeassistant.helpers.storage import Store

from .change_log import (
    Change,
    ChangeError,
    ChangeUnknownError,
    Item,
    async_register_undo,
)
from .const import CONF_HOST, DOMAIN, OPTION_PORT_SWITCHES
from .heal_guard import ManualAction, async_manual_action
from .port_assist import (
    Forward,
    PortEditError,
    Range,
    conflicts,
    free_port,
    home_of,
    parse_forward,
    part_key,
    plain,
    section_parts,
    section_values,
    taken,
    zone_of,
)
from .port_openings import (
    _addresses,
    _key,
    _port_text,
    _ports,
    _protocols,
    _upstream,
    analyse,
    internet_interfaces,
    switchable,
)
from .port_openings_views import NO_STORE, _device, _devices, _gateways, _loaded
from .remote_address import address_watch
from .remote_model import tunnels
from .remote_ports import (
    TARGET_FIREWALL,
    PortController,
    _answers,
    async_get_ports,
    firewall_on_trial,
    ports_allowed_signal,
)
from .remote_shell import (
    FORWARD_SECTION_PREFIX,
    RC_FIREWALL_TRIAL,
    RC_NOT_THERE,
    RC_UNSAVED_CHANGES,
)
from .remote_timer import MAX_TIME, async_timers
from .store_guard import NotStoredError, async_save_or_later, async_save_surely
from .topology_panel import KEY_HASS, _IntelView
from .vpn_devices import _hosts

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_topology/port_openings/edit"
STORE_VERSION: Final = 1
STORE_KEY: Final = f"{DOMAIN}.removed_ports"
MIN_TIME_LEFT_S: Final = 60
KEEP_REMOVED: Final = 50
SHOW_REMOVED: Final = 10
READ_TIMEOUT_S: Final = 40
ALLOW_TIMEOUT_S: Final = 45
MAX_HOURS: Final = int(MAX_TIME.total_seconds() // 3600)
_DATA_KEY: Final = f"{DOMAIN}_removed_ports"
KIND_RULE: Final = "port.rule"  # in the list of changes
_MADE_HERE_RE: Final = re.compile(rf"({FORWARD_SECTION_PREFIX}[0-9a-f]{{8}})_\d")
# What a section must still say before it is changed or removed.
_SEEN: Final = (
    *("name", "src", "dest", "proto", "src_dport"),
    *("dest_ip", "dest_port", "target"),
)
_CHANGED: Final = (
    *("name", "dest", "proto", "src_dport"),
    *("dest_ip", "dest_port", "src_ip"),
)

# code -> HTTP status; the panel has the words
_ERRORS: Final = {
    "invalid_request": 400,
    "invalid_name": 400,
    "invalid_ports": 400,
    "ports_do_not_match": 400,
    "too_many_ports": 400,
    "invalid_address": 400,
    "invalid_source": 400,
    "is_the_router": 400,
    "not_at_home": 400,
    "not_allowed": 403,
    "not_found": 404,
    "gone": 409,
    "port_taken": 409,
    "too_special": 409,
    "unsaved_changes": 409,
    "firewall_trial": 409,
    "repair_running": 409,
    "no_internet_zone": 409,
    "unreachable": 502,
    "not_confirmed": 502,
    "not_stored": 507,
}


def group_of(section: str) -> str | None:
    """The group of a forward made in the panel; None = made elsewhere."""
    match = _MADE_HERE_RE.fullmatch(section)
    return match[1] if match else None


def _text_range(ports: list[Range] | None) -> str:
    return _port_text(ports) or ""


def edit_row(section: str, values: Mapping[str, Any]) -> dict[str, Any]:
    """What the panel needs to change or remove one port forward."""
    form = None
    if plain(values):
        outside = _text_range(_ports(values.get("src_dport")))
        form = {
            "ip": values.get("dest_ip"),
            "protocols": _protocols(values.get("proto")),
            "outside": outside,
            "inside": _text_range(_ports(values.get("dest_port"))) or outside,
            "source": " ".join(str(values.get("src_ip") or "").split()),
        }
    return {"group": group_of(section), "form": form}


# --- what was removed ---------------------------------------------------------------


class RemovedPorts:
    """Removed port forwards per router, the newest first."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Nothing is read yet."""
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, STORE_KEY)
        self._items: dict[str, list[dict[str, Any]]] | None = None
        self._loading = asyncio.Lock()

    async def async_items(self, entry_id: str) -> list[dict[str, Any]]:
        """The kept ones of one router."""
        async with self._loading:
            if self._items is None:
                raw = await self._store.async_load()
                self._items = raw if isinstance(raw, dict) else {}
        return self._items.setdefault(entry_id, [])

    async def async_save(self, *, before_change: bool = False) -> None:
        """Write now; routers that are gone are left out.

        ``before_change``: the router is not touched yet and this is the way
        back, so a disk that refuses raises NotStoredError. Otherwise the
        router's answer stays the answer and the write is tried again later.
        """
        what = "The list of removed port forwards"
        save = async_save_surely if before_change else async_save_or_later
        # A write that is not on disk is made up for with what holds then.
        await save(self._store, self._data(), what, self._data)

    def _data(self) -> dict[str, Any]:
        known = {e.entry_id for e in self.hass.config_entries.async_entries(DOMAIN)}
        return {k: v for k, v in (self._items or {}).items() if v and k in known}


def removed_ports(hass: HomeAssistant) -> RemovedPorts:
    """The one list."""
    found: RemovedPorts | None = hass.data.get(_DATA_KEY)
    if found is None:
        found = hass.data[_DATA_KEY] = RemovedPorts(hass)
    return found


# --- what the assistant asks for ------------------------------------------------------


def _cloud(hass: HomeAssistant) -> bool:
    """Whether Home Assistant Cloud already leads here from outside."""
    try:
        return bool(get_url(hass, require_cloud=True))
    except NoURLAvailableError:
        return False


async def async_edit_info(hass: HomeAssistant) -> dict[str, Any]:
    """Body of the GET route; from memory only."""
    loaded = _loaded(hass)
    config = getattr(hass.config, "api", None)
    ha_ip = getattr(config, "local_ip", None)
    routers_ip = {str(e.data.get(CONF_HOST, "")) for e, _ in loaded}
    devices = [
        {"ip": ip, **(_device(attrs) or {})}
        for ip, attrs in sorted(_devices(hass, loaded).items())
        if ":" not in ip and ip not in routers_ip
    ]
    routers = []
    for entry, coordinator in _gateways(loaded):
        data = coordinator.data
        removed = await removed_ports(hass).async_items(entry.entry_id)
        routers.append(
            {
                "id": entry.entry_id,
                "name": entry.title,
                "allowed": (entry.options or {}).get(OPTION_PORT_SWITCHES) is True,
                "vpn": bool(tunnels(data)),
                "hosts": _hosts(address_watch(hass, entry.entry_id), data),
                "removed": [
                    {"id": r["id"], "name": r["name"], "at": r["at"]}
                    for r in removed[:SHOW_REMOVED]
                ],
            }
        )
    return {
        "home_assistant": {
            "ip": ha_ip,
            "port": getattr(config, "port", None),
            "https": bool(getattr(config, "use_ssl", False)),
            "cloud": _cloud(hass),
        },
        "devices": devices,
        "routers": routers,
    }


# --- looking at the router ------------------------------------------------------------


def _entry(hass: HomeAssistant, entry_id: Any) -> tuple[Any, Any]:
    for entry, coordinator in _gateways(_loaded(hass)):
        if entry.entry_id == entry_id:
            return entry, coordinator
    raise PortEditError("not_found")


def _controller(hass: HomeAssistant, entry: Any) -> PortController:
    controller = async_get_ports(hass, entry.entry_id)
    if controller is None:
        raise PortEditError("not_allowed")
    return controller


async def _read(api: Any) -> dict[str, Any]:
    try:
        async with asyncio.timeout(READ_TIMEOUT_S):
            return await api.async_read_port_openings()
    except Exception as err:  # noqa: BLE001 - the type only
        _LOGGER.debug("Port forwards not read (%s)", type(err).__name__)
        raise PortEditError("unreachable") from None


async def _fixed_address(
    hass: HomeAssistant, mac: str | None, ip: str
) -> dict[str, Any]:
    """Whether the device keeps its address; ``unknown`` where nobody can say.

    ``other``: the router will give it another address than ``ip``.
    """
    if mac:
        with contextlib.suppress(Exception):
            from .dhcp_engine import async_fixed_address

            found = await async_fixed_address(hass, mac)
            state, kept = str(found["state"]), found.get("ip")
            if state == "fixed" and kept != ip:
                state = "other"
            return {"state": state, "ip": kept}
    return {"state": "unknown", "ip": None}


async def _answering(forward: Forward) -> bool | None:
    """Whether something accepts a connection there; None = cannot be asked."""
    ports = [p.inside[0] for p in forward.parts if "tcp" in p.protocols]
    if not ports:
        return None
    return any(await asyncio.gather(*(_answers(forward.ip, p) for p in ports)))


def _used(raw: Mapping[str, Any], ignore: tuple[str, ...] = ()) -> list[Any]:
    upnp = [o for o in analyse(raw)["openings"] if o["origin"] == "upnp"]
    return taken(raw["firewall"], raw["interfaces"], upnp, ignore)


async def _async_check(
    hass: HomeAssistant, body: Mapping[str, Any], context: Context
) -> dict[str, Any]:
    entry, _ = _entry(hass, body.get("router"))
    forward = parse_forward(body)
    raw = await _read(entry.runtime_data.api)
    zone_of(home_of(raw["firewall"], raw["interfaces"]), forward.ip)
    section = body.get("section")
    used = _used(raw, (section,) if isinstance(section, str) else ())
    found = conflicts(forward.parts, used)
    device = _devices(hass, _loaded(hass)).get(forward.ip)
    fixed, answers = await asyncio.gather(
        _fixed_address(hass, device and device["mac"], forward.ip), _answering(forward)
    )
    wans = [dict(i) for i in internet_interfaces(raw["interfaces"])]
    return {
        "conflicts": found,
        "free_port": free_port(forward.parts[0], used)
        if found and len(forward.parts) == 1
        else None,
        "fixed_address": fixed,
        "answers": answers,
        "upstream": _upstream(wans),
        "wan_ip": next(iter(_addresses(wans, "ipv4-address")), None),
    }


# --- writing --------------------------------------------------------------------------


def _raise_for(rc: int) -> None:
    if rc == RC_UNSAVED_CHANGES:
        raise PortEditError("unsaved_changes")
    if rc == RC_FIREWALL_TRIAL:
        raise PortEditError("firewall_trial")
    if rc == RC_NOT_THERE:
        raise PortEditError("gone")
    if rc < 0:
        raise PortEditError("unreachable")
    if rc != 0:
        raise PortEditError("not_confirmed")


async def _write(
    hass: HomeAssistant,
    entry: Any,
    action: ManualAction,
    context: Context,
    change: Change,
    command: Callable[[], Awaitable[int]],
) -> int:
    """Run one command; -1 when the router did not answer in time."""
    if firewall_on_trial(hass, entry.entry_id):
        raise PortEditError("firewall_trial")
    async with async_manual_action(
        hass, entry.entry_id, action, TARGET_FIREWALL, context
    ) as outcome:
        outcome.note(change)
        try:
            rc = await command()
        except Exception as err:  # noqa: BLE001 - what happened is read afterwards
            _LOGGER.debug("Port forward: no answer (%s)", type(err).__name__)
            rc = -1
        outcome.report(rc == 0)
    return rc


type _Value = dict[str, dict[str, Any]]


def _settings(kind: str, values: Mapping[str, Any]) -> dict[str, Any]:
    """One section as the list of changes keeps it.

    Without ``enabled``: whether it is open is the switch's own change.
    """
    kept = {
        k: v
        for k, v in values.items()
        if not k.startswith(".") and k != "enabled" and v is not None
    }
    if isinstance(kept.get("proto"), str):  # the same to the firewall
        kept["proto"] = kept["proto"].split()
    return {"kind": kind, **kept}


def _value(rows: Iterable[Mapping[str, Any]], ref: str) -> _Value | None:
    """What stands on the router for one access; None = nothing."""
    return {
        r["section"]: _settings(r["kind"], r["values"])
        for r in rows
        if ref in (r["section"], group_of(r["section"]))
    } or None


def _seen(values: Mapping[str, Any]) -> dict[str, Any]:
    return {key: values.get(key) or "" for key in _SEEN}


def _port_uid(entry: Any, key: str) -> str:
    from .remote_entities import port_uid

    return port_uid(entry.entry_id, key)


async def _follow_end(hass: HomeAssistant, uid: str) -> None:
    """Wait until the new switch looks after its end."""
    async with asyncio.timeout(10):
        while not async_timers(hass).attached(uid):
            await asyncio.sleep(0.1)


async def _async_create(
    hass: HomeAssistant, body: Mapping[str, Any], context: Context
) -> dict[str, Any]:
    entry, _ = _entry(hass, body.get("router"))
    controller = _controller(hass, entry)
    forward = parse_forward(body)
    hours = body.get("hours")
    if hours is not None and (
        isinstance(hours, bool)
        or not isinstance(hours, int)
        or not 0 < hours <= MAX_HOURS
    ):
        raise PortEditError("invalid_request")
    api = entry.runtime_data.api
    timers = async_timers(hass)
    keys = [part_key(forward, part) for part in forward.parts]
    group = f"{FORWARD_SECTION_PREFIX}{secrets.token_hex(4)}"

    async def work() -> int:
        raw = await _read(api)
        home = home_of(raw["firewall"], raw["interfaces"])
        zone = zone_of(home, forward.ip)
        if conflicts(forward.parts, _used(raw)):
            raise PortEditError("port_taken")
        sections = {
            f"{group}_{i}": (
                "redirect",
                {
                    k: v
                    for k, v in section_values(
                        forward, part, home.internet_zone, zone
                    ).items()
                    if v is not None
                },
            )
            for i, part in enumerate(forward.parts)
        }
        if hours is not None:
            # The end first: what is open must have one, whatever happens next.
            for key in keys:
                await timers.async_set_end(_port_uid(entry, key), hours * 3600)
        return await _write(
            hass,
            entry,
            ManualAction.PORT_ADD,
            context,
            Change(
                kind=KIND_RULE,
                ref=group,
                name=forward.name,
                after={s: _settings(k, v) for s, (k, v) in sections.items()},
            ),
            lambda: api.async_add_forwards(sections),
        )

    try:
        rc = await controller.async_edit(work)
        made = [key for key in keys if key in controller.rows]
        if rc != 0 and len(made) < len(keys):
            _raise_for(rc)
        if len(made) < len(keys):
            raise PortEditError("not_confirmed")
        if hours is not None:
            for key in keys:
                await _follow_end(hass, _port_uid(entry, key))
    except TimeoutError:
        # No switch, nobody to close it: better not open at all.
        await _async_take_back(hass, entry, controller, group)
        raise PortEditError("not_confirmed") from None
    finally:
        if hours is not None:
            for key in keys:
                if key not in controller.rows:
                    await timers.async_drop_end(_port_uid(entry, key))
    return {"group": group}


async def _async_take_back(
    hass: HomeAssistant, entry: Any, controller: PortController, group: str
) -> None:
    sections = {
        row["section"]: _seen(row["values"])
        for row in controller.rows.values()
        if group_of(row["section"]) == group
    }
    if sections:
        await controller.async_edit(
            lambda: entry.runtime_data.api.async_remove_forwards(sections)
        )


async def _async_change(
    hass: HomeAssistant, body: Mapping[str, Any], context: Context
) -> dict[str, Any]:
    entry, _ = _entry(hass, body.get("router"))
    forward = parse_forward(body)
    section = body.get("section")
    if len(forward.parts) != 1 or not isinstance(section, str):
        raise PortEditError("invalid_request")

    def wanted(raw: Mapping[str, Any], row: Mapping[str, Any]) -> dict[str, Any]:
        if not plain(row["values"]):
            raise PortEditError("too_special")
        home = home_of(raw["firewall"], raw["interfaces"])
        zone = zone_of(home, forward.ip)
        return section_values(forward, forward.parts[0], home.internet_zone, zone)

    await _change_section(hass, entry, context, section, wanted)
    return {}


async def _change_section(
    hass: HomeAssistant,
    entry: Any,
    context: Context,
    section: str,
    wanted: Callable[[Mapping[str, Any], Mapping[str, Any]], Mapping[str, Any]],
) -> None:
    """Give one port forward other settings; its end moves with it."""
    controller = _controller(hass, entry)
    api = entry.runtime_data.api
    timers = async_timers(hass)
    new = ""

    async def work() -> int:
        nonlocal new
        raw = await _read(api)
        row = _row(raw, section)
        found = wanted(raw, row)
        values = {key: found.get(key) for key in _CHANGED}
        if conflicts(section_parts(values), _used(raw, (section,))):
            raise PortEditError("port_taken")
        new = _key("redirect", values)
        old_uid, new_uid = _port_uid(entry, row["key"]), _port_uid(entry, new)
        until = timers.until(old_uid)
        moves = until is not None and new_uid != old_uid
        if moves:
            await timers.async_set_end(new_uid, max(1.0, until - time.time()))
        ref = group_of(section) or section
        before = _value(switchable(raw["firewall"], raw["interfaces"]), ref) or {}
        after = _settings(row["kind"], {**row["values"], **values})
        rc = await _write(
            hass,
            entry,
            ManualAction.PORT_CHANGE,
            context,
            Change(
                kind=KIND_RULE,
                ref=ref,
                name=str(values["name"] or row["name"]),
                before=before,
                after={**before, section: after},
            ),
            lambda: api.async_change_forward(
                section, _seen(row["values"]), values, row["enabled"]
            ),
        )
        if moves and rc >= 0:
            await timers.async_drop_end(old_uid if rc == 0 else new_uid)
        return rc

    rc = await controller.async_edit(work)
    if new not in controller.rows or rc != 0:
        _raise_for(rc)
        raise PortEditError("not_confirmed")


def _row(raw: Mapping[str, Any], section: Any) -> dict[str, Any]:
    """The port forward with this section; nothing else can be reached."""
    for row in switchable(raw["firewall"], raw["interfaces"]):
        if row["section"] == section:
            return row
    raise PortEditError("gone")


def _copy_shape(item: Mapping[str, Any]) -> list[Any]:
    """What a kept copy would put back, without its id, time and random name."""
    return [
        (s.get("type"), s.get("key"), s.get("values"))
        for s in item.get("sections") or []
        if isinstance(s, Mapping)
    ]


async def _async_remove(
    hass: HomeAssistant, body: Mapping[str, Any], context: Context
) -> dict[str, Any]:
    entry, _ = _entry(hass, body.get("router"))
    controller = _controller(hass, entry)
    wanted = body.get("sections")
    if (
        not isinstance(wanted, list)
        or not 0 < len(wanted) <= 8
        or any(not isinstance(s, str) for s in wanted)
        or len({group_of(s) or s for s in wanted}) != 1
    ):
        raise PortEditError("invalid_request")
    api = entry.runtime_data.api
    removed = removed_ports(hass)

    async def work() -> int:
        raw = await _read(api)
        rows = [_row(raw, section) for section in wanted]
        items = await removed.async_items(entry.entry_id)
        # One without a lasting name gets the name now it would come back with.
        group = f"{FORWARD_SECTION_PREFIX}{secrets.token_hex(4)}"
        ref = group_of(rows[0]["section"]) or group
        names = {
            r["section"]: r["section"] if group_of(r["section"]) else f"{group}_0"
            for r in rows
        }
        item = {
            "id": secrets.token_hex(8),
            "name": body.get("name")
            if len(rows) > 1 and isinstance(body.get("name"), str)
            else rows[0]["name"],
            "at": round(time.time()),
            "sections": [
                {
                    "section": names[r["section"]],
                    "type": r["kind"],
                    # An access with a time must not come back without it.
                    "key": r["key"],
                    "until": async_timers(hass).until(_port_uid(entry, r["key"])),
                    "values": {
                        k: v for k, v in r["values"].items() if not k.startswith(".")
                    },
                }
                for r in rows
            ],
        }
        there = switchable(raw["firewall"], raw["interfaces"])
        rest = {s: v for s, v in (_value(there, ref) or {}).items() if s not in names}
        gone = {names[r["section"]]: _settings(r["kind"], r["values"]) for r in rows}
        # The copy first: what is gone from the router must be here.
        items.insert(0, item)
        try:
            await removed.async_save(before_change=True)
        except NotStoredError:
            items.remove(item)
            raise
        rc = await _write(
            hass,
            entry,
            ManualAction.PORT_REMOVE,
            context,
            Change(
                kind=KIND_RULE,
                ref=ref,
                name=item["name"],
                before={**rest, **gone},
                after=rest or None,
            ),
            lambda: api.async_remove_forwards(
                {r["section"]: _seen(r["values"]) for r in rows}
            ),
        )
        if rc == 0:
            for row in rows:
                await async_timers(hass).async_drop_end(_port_uid(entry, row["key"]))
            # It was on the router until now: an older copy of the very same
            # forward is from a removal that never took place.
            shape = _copy_shape(item)
            items[:] = [i for i in items if i is item or _copy_shape(i) != shape]
            del items[KEEP_REMOVED:]
            await removed.async_save()
        elif rc > 0:
            items.remove(item)
            await removed.async_save()
        return rc

    _raise_for(await controller.async_edit(work))
    return {}


async def _async_restore(
    hass: HomeAssistant, body: Mapping[str, Any], context: Context
) -> dict[str, Any]:
    entry, _ = _entry(hass, body.get("router"))
    controller = _controller(hass, entry)
    removed = removed_ports(hass)
    items = await removed.async_items(entry.entry_id)
    item = next((i for i in items if i["id"] == body.get("id")), None)
    if item is None:
        raise PortEditError("not_found")
    api = entry.runtime_data.api
    ref = group_of(item["sections"][0]["section"]) or ""
    timers = async_timers(hass)
    now = time.time()
    ends = {
        s["key"]: s["until"] - now
        for s in item["sections"]
        if s.get("until") is not None
    }
    over = any(left < MIN_TIME_LEFT_S for left in ends.values())
    if over:  # its time ran out meanwhile: back in the list, but closed
        ends = {}
    sections = {
        s["section"]: (
            s["type"],
            {**s["values"], "enabled": "0"} if over else s["values"],
        )
        for s in item["sections"]
    }

    async def work() -> int:
        raw = await _read(api)
        parts = [
            part
            for kind, values in sections.values()
            if kind == "redirect"
            for part in section_parts(values)
        ]
        there = _value(switchable(raw["firewall"], raw["interfaces"]), ref) or {}
        if conflicts(parts, _used(raw)) or there.keys() & sections.keys():
            raise PortEditError("port_taken")
        for key, left in ends.items():
            await timers.async_set_end(_port_uid(entry, key), left)
        return await _write(
            hass,
            entry,
            ManualAction.PORT_ADD,
            context,
            Change(
                kind=KIND_RULE,
                ref=ref,
                name=item["name"],
                before=there or None,
                after={
                    **there,
                    **{s: _settings(k, v) for s, (k, v) in sections.items()},
                },
            ),
            lambda: api.async_add_forwards(sections),
        )

    try:
        _raise_for(await controller.async_edit(work))
        for key in ends:
            await _follow_end(hass, _port_uid(entry, key))
    except TimeoutError:
        await _async_take_back(hass, entry, controller, group_of(next(iter(sections))))
        raise PortEditError("not_confirmed") from None
    finally:
        for key in ends:
            if key not in controller.rows:
                await timers.async_drop_end(_port_uid(entry, key))
    items.remove(item)
    await removed.async_save()
    return {}


# --- the list of changes --------------------------------------------------------------


async def _rule_state(hass: HomeAssistant, change: Item) -> _Value | None:
    """What stood on the router when the switches last read it."""
    controller = async_get_ports(hass, change.entry_id)
    if controller is None or not controller.known:
        raise ChangeUnknownError
    return _value(controller.rows.values(), change.ref)


async def _rule_back(hass: HomeAssistant, change: Item, context: Context) -> None:
    """Take a change back the way it would be made, with every check."""
    before, after = change.before or {}, change.after or {}
    try:
        if new := [s for s in after if s not in before]:
            await _async_remove(
                hass,
                {"router": change.entry_id, "sections": new, "name": change.name},
                context,
            )
        if gone := {s for s in before if s not in after}:
            items = await removed_ports(hass).async_items(change.entry_id)
            kept = next(
                (i for i in items if gone == {s["section"] for s in i["sections"]}),
                None,
            )
            if kept is None:  # pushed out by many newer ones
                raise PortEditError("gone")
            await _async_restore(
                hass, {"router": change.entry_id, "id": kept["id"]}, context
            )
        entry, _ = _entry(hass, change.entry_id)
        for section in before.keys() & after.keys():
            if before[section] == after[section]:
                continue

            def wanted(
                _raw: Any, row: Mapping[str, Any], section: str = section
            ) -> Mapping[str, Any]:
                if _settings(row["kind"], row["values"]) != after[section]:
                    raise ChangeError("is_changed")
                found: Mapping[str, Any] = before[section]
                return found

            await _change_section(hass, entry, context, section, wanted)
    except PortEditError as err:
        raise ChangeError(err.code) from err


@callback
def async_register_port_undo(hass: HomeAssistant) -> None:
    """New, changed and deleted port forwards can be taken back."""
    async_register_undo(
        hass, KIND_RULE, state=_rule_state, undo=_rule_back, asks_router=False
    )


async def _async_allow(
    hass: HomeAssistant, body: Mapping[str, Any], context: Context
) -> dict[str, Any]:
    """The option of the router's settings, switched on from the panel."""
    entry, _ = _entry(hass, body.get("router"))
    if (entry.options or {}).get(OPTION_PORT_SWITCHES) is not True:
        hass.config_entries.async_update_entry(
            entry, options={**(entry.options or {}), OPTION_PORT_SWITCHES: True}
        )
        # Not by loading the entry again: with one router that takes the panel
        # away for a moment, and the assistant would start over.
        async_dispatcher_send(hass, ports_allowed_signal(entry.entry_id))
    try:
        async with asyncio.timeout(ALLOW_TIMEOUT_S):
            while (
                found := async_get_ports(hass, entry.entry_id)
            ) is None or not found.known:
                await asyncio.sleep(0.25)
    except TimeoutError:
        raise PortEditError("unreachable") from None
    return {}


_ACTIONS: Final[
    dict[
        str,
        tuple[
            Callable[
                [HomeAssistant, Mapping[str, Any], Context], Awaitable[dict[str, Any]]
            ],
            frozenset[str],
        ],
    ]
] = {
    "check": (_async_check, frozenset({"name", "ip", "parts", "source", "section"})),
    "create": (_async_create, frozenset({"name", "ip", "parts", "source", "hours"})),
    "change": (_async_change, frozenset({"name", "ip", "parts", "source", "section"})),
    "remove": (_async_remove, frozenset({"sections", "name"})),
    "restore": (_async_restore, frozenset({"id"})),
    "allow": (_async_allow, frozenset()),
}


class OpenWrtPortEditView(_IntelView):
    """Administrators only; errors as a code, never the router's text."""

    url = URL
    name = "api:openwrt_topology:port_openings:edit"

    async def get(self, request: web.Request) -> web.Response:
        """What the assistant needs; no router call."""
        if (blocked := self._check(request, write=True)) is not None:
            return blocked
        return self.json(await async_edit_info(request.app[KEY_HASS]), headers=NO_STORE)

    async def post(self, request: web.Request) -> web.Response:
        """One action."""
        if (blocked := self._check(request, write=True)) is not None:
            return blocked
        user = request.get(KEY_HASS_USER)
        try:
            try:
                body = await request.json()
            except (ValueError, RecursionError):
                raise PortEditError("invalid_request") from None
            action = body.get("action") if isinstance(body, dict) else None
            if not isinstance(action, str) or action not in _ACTIONS:
                raise PortEditError("invalid_request")
            run, fields = _ACTIONS[action]
            if set(body) - fields - {"action", "router"}:
                raise PortEditError("invalid_request")
            answer = await run(
                request.app[KEY_HASS], body, Context(user_id=getattr(user, "id", None))
            )
        except PortEditError as err:
            return self._refused(err.code)
        except NotStoredError:
            return self._refused("not_stored")
        except HomeAssistantError:
            return self._refused("repair_running")
        except Exception as err:  # noqa: BLE001 - the type only, no router text
            _LOGGER.warning("Port forward: no result (%s)", type(err).__name__)
            return self._refused("not_confirmed")
        return self.json(answer, headers=NO_STORE)

    def _refused(self, code: str) -> web.Response:
        return self.json_message(
            code, status_code=_ERRORS[code], message_code=code, headers=NO_STORE
        )
