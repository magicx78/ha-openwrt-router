"""WireGuard and DDNS status for the panel, read only (docs/vpn-status.md).

``GET /api/openwrt_topology/vpn``: which tunnels run and who is connected.
Administrators, or every user while the panel is open to all; addresses,
allowed networks, port and key hints go to administrators only.

Source is the router's ``luci.wireguard getWgInstances``, which leaves out
the private and the preshared keys. This module never reads ``uci network``
or ``wg show … dump``, where they are, and copies known fields only, so a key
a router might send some day goes nowhere. Of a peer's public key only the
first characters are passed on.

A router is asked only while someone looks at the panel, only when its last
poll showed a WireGuard interface, and at most every ``CACHE_S`` seconds.
Nothing is stored and nothing here changes a router. The DDNS entries come from
the last poll. ``switch`` names the entity the panel's button uses
(remote_entities.py); it is there for administrators only.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Mapping
from typing import Any, Final

from aiohttp import web
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .api import OpenWrtMethodNotFoundError
from .const import DOMAIN, is_switch_entry
from .remote_address import address_reasons, address_watch
from .remote_model import (
    PROBLEM,
    UNKNOWN_STATE,
    ddns_entries,
    ddns_entry_state,
    ddns_known,
    ddns_service_name,
    ddns_state,
)
from .remote_model import tunnels as tunnel_states
from .remote_peers import access_id, async_get_peers
from .topology_panel import KEY_HASS, _IntelView

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_topology/vpn"
CACHE_S: Final = 20.0
READ_TIMEOUT_S: Final = 20
_CACHE_KEY: Final = f"{DOMAIN}_vpn_status"

# WireGuard drops a session this long after its handshake (REJECT_AFTER_TIME);
# while data flows, a new handshake follows every two minutes.
CONNECTED_S: Final = 180
# Router clocks: more ahead than this and the time of a handshake is unknown.
CLOCK_SLACK_S: Final = 30.0
_TZ_STEP: Final = 900
_TZ_MAX: Final = 14 * 3600 + _TZ_STEP / 2

MAX_PEERS: Final = 256
MAX_NETWORKS: Final = 64
_TEXT_MAX: Final = 80
_KEY_HINT: Final = 8

# status of one router's answer
OK: Final = "ok"
MISSING: Final = "missing"  # luci-proto-wireguard is not installed
DENIED: Final = "denied"  # the login may not call it
UNREACHABLE: Final = "unreachable"
FAILED: Final = "failed"

_ADMIN_TUNNEL: Final = ("listen_port", "switch", "open_until", "devices", "access")
_ADMIN_DDNS_ENTRY: Final = ("domain", "ip", "switch")
_ADMIN_PEER: Final = ("id", "key_hint", "endpoint", "allowed_ips")


# --- rules (pure) -------------------------------------------------------------


def _number(value: Any) -> int | None:
    """``wg`` prints numbers as text; ``off`` and ``(none)`` are None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, str) and value.isascii() and value.isdigit():
        return int(value[:19])
    return None


def _text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    clean = "".join(c for c in value if c.isprintable()).strip()[:_TEXT_MAX]
    return clean if clean and clean != "(none)" else None


def clock_offset(localtime: Any, read_at: Any) -> float:
    """Router clock minus Home Assistant's clock in seconds.

    ``localtime`` of ``system info`` includes the router's UTC offset, which
    is a multiple of a quarter hour; what is left is the error of the clock.
    An unknown clock counts as right.
    """
    if not isinstance(localtime, int) or not isinstance(read_at, int | float):
        return 0.0
    diff = float(localtime - read_at)
    if abs(diff) > _TZ_MAX:
        return diff
    return diff - round(diff / _TZ_STEP) * _TZ_STEP


def parse_peer(raw: Mapping[str, Any], offset: float, now: float) -> dict[str, Any]:
    """One peer; ``connected`` is None when the router does not say."""
    stamp = _number(raw.get("latest_handshake"))
    last: float | None = None
    connected: bool | None = None
    if stamp == 0:
        connected = False  # never since the tunnel was started
    elif stamp is not None:
        age = now - (stamp - offset)
        if age >= -CLOCK_SLACK_S:
            last = round(min(now, now - age))
            connected = age <= CONNECTED_S
    networks = raw.get("allowed_ips")
    key = _text(raw.get("public_key"))
    return {
        "name": _text(raw.get("name")),
        "connected": connected,
        "never": stamp == 0,
        "last_handshake": last,
        "rx": _number(raw.get("transfer_rx")),
        "tx": _number(raw.get("transfer_tx")),
        "keepalive": _number(raw.get("persistent_keepalive")),
        "key_hint": key[:_KEY_HINT] if key else None,
        "endpoint": _text(raw.get("endpoint")),
        "allowed_ips": [
            net
            for item in (networks if isinstance(networks, list) else [])[:MAX_NETWORKS]
            if (net := _text(item))
        ],
    }


def _peer_order(peer: Mapping[str, Any]) -> tuple[bool, float, str]:
    return (
        peer["connected"] is not True,
        -(peer["last_handshake"] or 0),
        (peer["name"] or "~").lower(),
    )


def wireguard_interfaces(data: Any) -> dict[str, bool] | None:
    """WireGuard interface -> up, from the last poll; None: not known.

    The protocol is missing when the interfaces were read over SSH.
    """
    rows = [
        row
        for row in getattr(data, "network_interfaces", None) or []
        if isinstance(row, Mapping)
    ]
    if not any(isinstance(row.get("proto"), str) for row in rows):
        return None
    return {
        name: row.get("status") == "up"
        for row in rows
        if row.get("proto") == "wireguard"
        and isinstance(name := row.get("logical_name"), str)
        and name
    }


def build_tunnels(
    interfaces: Mapping[str, bool],
    status: str,
    answer: Mapping[str, Any] | None,
    offset: float,
    now: float,
) -> list[dict[str, Any]]:
    """The tunnels of one router. ``peers`` is None when they are not known."""
    tunnels = []
    for name, up in sorted(interfaces.items()):
        instance = answer.get(name) if answer is not None else None
        peers: list[dict[str, Any]] | None = None
        port = None
        if isinstance(instance, Mapping):
            raw = instance.get("peers")
            port = _number(instance.get("listen_port"))
            peers = [
                {
                    # the same as in "access", so both are one line in the panel
                    "id": access_id(name, str(item.get("public_key"))),
                    **parse_peer(item, offset, now),
                }
                for item in (raw if isinstance(raw, list) else [])[:MAX_PEERS]
                if isinstance(item, Mapping)
            ]
            peers.sort(key=_peer_order)
        elif not up and status != UNREACHABLE:
            peers = []
        tunnels.append(
            {
                "name": name,
                # an interface of a router that does not answer is not "up"
                "up": None if status == UNREACHABLE else up,
                "status": status,
                "listen_port": port,
                "peers": peers,
            }
        )
    return tunnels


def for_user(body: Mapping[str, Any], is_admin: bool) -> dict[str, Any]:
    """The answer without what only administrators may see."""
    if is_admin:
        return {**body, "admin": True}
    return {
        **body,
        "admin": False,
        "routers": [
            {
                **router,
                "ddns": _ddns_for_user(router["ddns"]),
                "tunnels": [
                    {
                        **{k: v for k, v in tunnel.items() if k not in _ADMIN_TUNNEL},
                        "peers": None
                        if tunnel["peers"] is None
                        else [
                            {k: v for k, v in peer.items() if k not in _ADMIN_PEER}
                            for peer in tunnel["peers"]
                        ],
                    }
                    for tunnel in router["tunnels"]
                ],
            }
            for router in body["routers"]
        ],
    }


def _ddns_for_user(ddns: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if ddns is None:
        return None
    return {
        **{k: v for k, v in ddns.items() if k != "switch"},
        "entries": [
            {k: v for k, v in entry.items() if k not in _ADMIN_DDNS_ENTRY}
            for entry in ddns["entries"]
        ],
    }


def build_ddns(
    data: Any, now: float, addresses: Mapping[str, str] | None = None
) -> dict[str, Any] | None:
    """The DDNS entries of one router; None when none is set up."""
    entries = ddns_known(data)
    if not entries:
        return None
    overall = ddns_state(data, now, addresses)
    rows = []
    for entry in entries:
        found = ddns_entry_state(entry, data, now, addresses)
        rows.append(
            {
                "name": _text(entry.get("section")),
                "enabled": entry.get("enabled") is True,
                "state": found.state,
                "reason": found.reason,
                "last_update": entry.get("last_update"),
                "domain": _text(entry.get("domain")),
                "ip": _text(entry.get("ip")),
            }
        )
    return {
        "name": ddns_service_name(data),
        "state": overall.state,
        "reason": overall.reason,
        "entries": rows,
    }


# --- Home Assistant side --------------------------------------------------------


async def _ask(coordinator: Any) -> tuple[str, dict[str, Any] | None]:
    """Status and answer of one router; logs the error type only."""
    if coordinator.last_update_success is not True:
        return UNREACHABLE, None
    try:
        async with asyncio.timeout(READ_TIMEOUT_S):
            return OK, await coordinator.api.async_read_wireguard()
    except OpenWrtMethodNotFoundError:
        blocked = coordinator.api.wireguard_blocked
        return (DENIED if blocked else MISSING), None
    except Exception as err:  # noqa: BLE001 - the other routers still count
        _LOGGER.debug("WireGuard status not read (%s)", type(err).__name__)
        return FAILED, None


async def connected_peers(
    coordinator: Any, name: str, public_key: str | None = None
) -> int:
    """How many peers use this tunnel right now; with a key: only this one.

    Asks the router. Raises OpenWrtMethodNotFoundError when it never tells,
    another error when it does not answer.
    """
    answer = await coordinator.api.async_read_wireguard()
    if public_key is not None:
        instance = answer.get(name) or {}
        peers = [
            peer
            for peer in instance.get("peers") or []
            if isinstance(peer, Mapping) and peer.get("public_key") == public_key
        ]
        answer = {name: {**instance, "peers": peers}}
    data = coordinator.data
    offset = clock_offset(
        getattr(data, "localtime", None), getattr(data, "localtime_at", None)
    )
    found = build_tunnels({name: True}, OK, answer, offset, time.time())[0]
    return sum(peer["connected"] is True for peer in found["peers"] or ())


async def _router(hass: HomeAssistant, entry: Any) -> dict[str, Any] | None:
    """One router with WireGuard; None for a router without it."""
    if getattr(entry, "state", None) is not ConfigEntryState.LOADED:
        return None
    runtime = getattr(entry, "runtime_data", None)
    coordinator = getattr(runtime, "coordinator", None)
    data = getattr(coordinator, "data", None)
    if data is None:
        return None
    from .remote_entities import (
        ddns_entry_uid,
        ddns_uid,
        open_until,
        switch_entity_id,
        tunnel_uid,
    )
    from .vpn_devices import async_devices

    ddns = build_ddns(data, time.time(), address_reasons(hass, entry.entry_id, data))
    if ddns is not None:
        if (watch := address_watch(hass, entry.entry_id)) is not None:
            verdicts = {
                str(e.get("section")): watch.verdict(e) for e in ddns_entries(data)
            }
            for row in ddns["entries"]:
                row["address_ok"] = {"same": True, "unknown": None}.get(
                    verdicts.get(str(row["name"]), "unknown"), False
                )
        ddns["switch"] = switch_entity_id(hass, ddns_uid(entry.entry_id))
        for row in ddns["entries"]:
            row["switch"] = switch_entity_id(
                hass, ddns_entry_uid(entry.entry_id, str(row["name"]))
            )
        if coordinator.last_update_success is not True:
            ddns.update(state=None, reason=None)
            for row in ddns["entries"]:
                row.update(state=None, reason=None)
    base = {"id": entry.entry_id, "name": entry.title, "ddns": ddns}
    interfaces = wireguard_interfaces(data)
    if interfaces is None:
        return {**base, "known": False, "tunnels": []}
    if not interfaces:
        return None if ddns is None else {**base, "known": True, "tunnels": []}
    status, answer = await _ask(coordinator)
    offset = clock_offset(
        getattr(data, "localtime", None), getattr(data, "localtime_at", None)
    )
    tunnels = build_tunnels(interfaces, status, answer, offset, time.time())
    states = tunnel_states(data)
    access = async_get_peers(hass, entry.entry_id)
    for tunnel in tunnels:
        name = tunnel["name"]
        # why it is down: switched off, or it should run and does not
        tunnel["problem"] = tunnel["up"] is False and (
            states.get(name, UNKNOWN_STATE).state == PROBLEM
        )
        uid = tunnel_uid(entry.entry_id, name)
        tunnel["switch"] = switch_entity_id(hass, uid)
        tunnel["open_until"] = open_until(hass, uid, tunnel["up"])
        tunnel["access"] = None if access is None else access.panel_rows(name)
        if access is not None:
            access.fill_networks(tunnel["peers"] or [])
        tunnel["devices"] = await async_devices(hass, entry, name, data)
    return {**base, "known": True, "tunnels": tunnels}


async def _collect(hass: HomeAssistant) -> dict[str, Any]:
    entries = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if not is_switch_entry(entry)
    ]
    found = await asyncio.gather(*(_router(hass, entry) for entry in entries))
    routers = [router for router in found if router is not None]
    routers.sort(key=lambda r: str(r["name"]).lower())
    return {"checked_at": round(time.time()), "routers": routers}


class _Cache:
    """The last answer, so several open panels do not multiply the calls."""

    def __init__(self) -> None:
        self.lock = asyncio.Lock()
        self.read_mono: float | None = None
        self.body: dict[str, Any] = {}


async def async_vpn_status(hass: HomeAssistant) -> dict[str, Any]:
    """The full answer (not yet reduced for the user)."""
    cache: _Cache = hass.data.setdefault(_CACHE_KEY, _Cache())
    async with cache.lock:
        now = time.monotonic()
        if cache.read_mono is None or now - cache.read_mono >= CACHE_S:
            cache.body = await _collect(hass)
            cache.read_mono = time.monotonic()
        return cache.body


def async_forget_vpn_status(hass: HomeAssistant) -> None:
    """The kept answer is out of date: a tunnel or DDNS was switched."""
    if (cache := hass.data.get(_CACHE_KEY)) is not None:
        cache.read_mono = None


class OpenWrtVpnView(_IntelView):
    """WireGuard tunnels and peers; never a private or preshared key."""

    url = URL
    name = "api:openwrt_topology:vpn"

    async def get(self, request: web.Request) -> web.Response:
        """Return the tunnels of all routers."""
        if (blocked := self._check(request)) is not None:
            return blocked
        body = await async_vpn_status(request.app[KEY_HASS])
        return self.json(
            for_user(body, self._is_admin(request)),
            headers={"Cache-Control": "no-store"},
        )
