"""Each WireGuard access of its own as a switch (docs/remote-access.md).

The router's peers are read over SSH after the start, every ten minutes and
with every press: name, public key and whether an access is switched off,
never a private or preshared key (remote_shell.peers_command). Only routers
with a tunnel are asked, and one that does not let Home Assistant in is asked
less and less often. Nothing is created or deleted here; "off" stays after a
restart of the router.
"""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import logging
import re
import shlex
import time
from collections.abc import Callable
from datetime import timedelta
from typing import Any, Final

from homeassistant.core import Context, HomeAssistant, callback

from .api import OpenWrtResponseError
from .change_log import KIND_ACCESS, Change
from .const import DOMAIN
from .heal_guard import TARGET_WIREGUARD, ManualAction, async_manual_action
from .remote_model import tunnels
from .retry_gate import RetryGate

_LOGGER = logging.getLogger(__name__)

READ_EVERY: Final = timedelta(minutes=10)
MAX_PEERS: Final = 100
_DATA_KEY: Final = f"{DOMAIN}_vpn_access"
_SECTION_PREFIX: Final = "wireguard_"
_KEY_RE: Final = re.compile(r"[A-Za-z0-9+/]{43}=")
_LINE_RE: Final = re.compile(r"network\.([A-Za-z0-9_]+)(?:\.([a-z_]+))?=(.*)")
_TRUE: Final = {"1", "on", "true", "yes", "enabled"}


class PeerGoneError(OpenWrtResponseError):
    """The access is no longer on the router."""


def access_id(tunnel: str, public_key: str) -> str:
    """A stable short id of an access; also in the panel's list of peers."""
    return hashlib.sha256(f"{tunnel}:{public_key}".encode()).hexdigest()[:12]


def parse_peers(text: str) -> dict[str, dict[str, Any]]:
    """The answer of remote_shell.peers_command, by a stable short id.

    Left out are entries without a key, a key that is there twice, and an
    access that takes all of the router's traffic: its way back needs a restart
    of the whole tunnel.
    """
    sections: dict[str, dict[str, Any]] = {}
    for line in text.splitlines():
        if (match := _LINE_RE.fullmatch(line.strip())) is None:
            continue
        section, option, raw = match.groups()
        try:
            values = shlex.split(raw)
        except ValueError:
            continue
        if option is None:
            kind = values[0] if values else ""
            if kind.startswith(_SECTION_PREFIX):
                sections[section] = {"tunnel": kind.removeprefix(_SECTION_PREFIX)}
        elif section in sections:
            sections[section][option] = values
    rows: dict[str, dict[str, Any]] = {}
    twice: set[str] = set()
    for item in list(sections.values())[:MAX_PEERS]:
        public = "".join(item.get("public_key", ()))
        if not _KEY_RE.fullmatch(public):
            continue
        key = access_id(item["tunnel"], public)
        if key in rows:
            twice.add(key)
        networks = " ".join(item.get("allowed_ips", ())).split()
        if _yes(item, "route_allowed_ips") and any(n.endswith("/0") for n in networks):
            continue
        name = " ".join(" ".join(item.get("description", ())).split())
        rows[key] = {
            "tunnel": item["tunnel"],
            "public_key": public,
            "name": name or f"{item['tunnel']} {public[:8]}",
            "enabled": not _yes(item, "disabled"),
            "networks": _networks(networks),
        }
    found = {key: row for key, row in rows.items() if key not in twice}
    for row in found.values():
        row["same_address_as"] = next(
            (
                other["name"]
                for other in found.values()
                if other is not row
                and other["tunnel"] == row["tunnel"]
                and other["networks"] & row["networks"]
            ),
            None,
        )
    return found


def _networks(texts: list[str]) -> frozenset[Any]:
    """The networks of a peer; WireGuard gives each to one peer only."""
    found = set()
    for text in texts:
        try:
            found.add(ipaddress.ip_network(text, strict=False))
        except ValueError:
            continue
    return frozenset(found)


def _yes(item: dict[str, Any], option: str) -> bool:
    return "".join(item.get(option, ())).lower() in _TRUE


class PeerController:
    """The WireGuard accesses of one router."""

    def __init__(self, hass: HomeAssistant, entry: Any) -> None:
        """No router call yet."""
        self.hass = hass
        self.entry_id: str = entry.entry_id
        self._entry = entry
        self._api = entry.runtime_data.api
        self._coordinator = entry.runtime_data.coordinator
        self.rows: dict[str, dict[str, Any]] = {}
        self.readable = False
        self._gate = RetryGate()
        self._next = 0.0
        self._reading = False
        self._listeners: list[Callable[[], None]] = []
        self._lock = asyncio.Lock()

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener`` after every reading."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def _notify(self) -> None:
        for listener in tuple(self._listeners):
            listener()

    @callback
    def async_polled(self) -> None:
        """After a poll: read the accesses when it is time, in the background."""
        now = time.monotonic()
        if (
            self._reading
            or now < self._next
            or not self._gate.is_due(now)
            or self._coordinator.last_update_success is not True
            or not tunnels(self._coordinator.data)
        ):
            return
        self._reading = True
        self._entry.async_create_background_task(
            self.hass, self.async_refresh(), f"{DOMAIN} VPN accesses"
        )

    async def _read(self) -> None:
        """Rows from the router; raises when it does not give them."""
        try:
            text = await self._api.async_read_tunnel_peers()
        except BaseException:
            self.readable = False
            raise
        self.rows = parse_peers(text)
        self.readable = True
        self._next = time.monotonic() + READ_EVERY.total_seconds()
        self._gate.reset()

    async def async_refresh(self) -> None:
        """Read now; never raises."""
        try:
            async with self._lock:
                await self._read()
        except Exception as err:  # noqa: BLE001 - shown as "not available"
            self._gate.failed(time.monotonic())
            _LOGGER.debug("VPN accesses not read (%s)", type(err).__name__)
        finally:
            self._reading = False
        self._notify()

    def panel_rows(self, tunnel: str) -> list[dict[str, Any]] | None:
        """What the panel needs to switch; None: the router did not say."""
        from .remote_entities import open_until, peer_uid, switch_entity_id

        if not self.readable:
            return None
        return [
            {
                "id": key,
                "name": row["name"],
                "enabled": row["enabled"],
                "no_address": not row["networks"],
                "same_address_as": row["same_address_as"],
                "switch": switch_entity_id(self.hass, peer_uid(self.entry_id, key)),
                "open_until": open_until(
                    self.hass, peer_uid(self.entry_id, key), row["enabled"]
                ),
            }
            for key, row in self.rows.items()
            if row["tunnel"] == tunnel
        ]

    def fill_networks(self, peers: list[dict[str, Any]]) -> None:
        """Put in the networks from the settings where the status has none.

        ``luci.wireguard`` leaves them out until a peer has connected once.
        """
        for peer in peers:
            row = self.rows.get(peer["id"])
            if row is not None and not peer["allowed_ips"]:
                peer["allowed_ips"] = sorted(str(net) for net in row["networks"])

    async def async_set(self, key: str, enabled: bool, context: Context | None) -> None:
        """Let one access in or keep it out, and check it on the router."""
        from .remote_entities import peer_uid

        action = ManualAction.VPN_ACCESS_ON if enabled else ManualAction.VPN_ACCESS_OFF
        try:
            async with (
                async_manual_action(
                    self.hass, self.entry_id, action, TARGET_WIREGUARD, context
                ) as outcome,
                self._lock,
            ):
                await self._read()
                row = self._row(key)
                outcome.note(
                    Change(
                        kind=KIND_ACCESS,
                        ref=peer_uid(self.entry_id, key),
                        name=row["name"],
                        before=row["enabled"],
                        after=enabled,
                    )
                )
                # Also when the settings say so already: the running tunnel
                # may not know it yet.
                await self._api.async_set_tunnel_peer(
                    row["tunnel"], row["public_key"], enabled
                )
                await self._read()
                if self._row(key)["enabled"] is not enabled:
                    raise OpenWrtResponseError("the router kept the old value")
        finally:
            self._notify()

    def _row(self, key: str) -> dict[str, Any]:
        if (row := self.rows.get(key)) is None:
            raise PeerGoneError("access not found")
        return row


def async_get_peers(hass: HomeAssistant, entry_id: str) -> PeerController | None:
    """The running controller of a router."""
    return hass.data.get(_DATA_KEY, {}).get(entry_id)


@callback
def async_setup_peers(hass: HomeAssistant, entry: Any) -> PeerController:
    """Follow the polls of a router; no waiting, no call without a tunnel."""
    controller = PeerController(hass, entry)
    hass.data.setdefault(_DATA_KEY, {})[entry.entry_id] = controller

    @callback
    def _gone() -> None:
        hass.data.get(_DATA_KEY, {}).pop(entry.entry_id, None)

    entry.async_on_unload(_gone)
    entry.async_on_unload(
        entry.runtime_data.coordinator.async_add_listener(controller.async_polled)
    )
    controller.async_polled()
    return controller
