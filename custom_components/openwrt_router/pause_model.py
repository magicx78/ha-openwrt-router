"""Internet pause per device: the pure rules (plan 2026-12-27-internet-pause).

No Home Assistant, no router call, no clock. The router side is the rpcd
plugin ``router_files/ha_openwrt_pause``: it blocks a MAC address towards the
internet for at most :data:`PAUSE_SECONDS` and forgets it by itself. Home
Assistant keeps the wish ("this device is paused") and renews it:

* :func:`parse_devices` - the devices an administrator chose;
* :func:`parse_reply` - what the plugin answered, or None (never a guess);
* :func:`plan_sync` - what must be sent so the router matches the wishes;
* :func:`device_state` - what the switch shows.

A paused address that is not wished is always lifted: the table belongs to
this integration alone. A protected address (Home Assistant itself, a router,
an access point, the switch) is never paused, whatever the options say.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Final

from .discovery_model import normalize_mac

# The plugin's own limits (router_files/ha_openwrt_pause).
PAUSE_API: Final = 1
PAUSE_SECONDS: Final = 1800
MAX_PAUSED_MACS: Final = 32
# Renewed when at least ten minutes have passed: the longest poll interval is
# 300 s, so several polls in a row may fail before a pause runs out.
RENEW_AT_S: Final = 1200

MAX_MACS_PER_DEVICE: Final = 4
MAX_NAME_LENGTH: Final = 64


class PauseState(StrEnum):
    """What is known about one device."""

    ONLINE = "online"
    PAUSED = "paused"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class PauseDevice:
    """One device an administrator chose; ``device_id`` never changes."""

    device_id: str
    name: str
    macs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PauseReply:
    """A good answer of the plugin."""

    paused: Mapping[str, int]  # MAC -> seconds left
    wan: tuple[str, ...]
    offload: bool


@dataclass(frozen=True, slots=True)
class SyncPlan:
    """The calls that bring the router in line with the wishes."""

    pause: tuple[str, ...] = ()
    resume: tuple[str, ...] = ()


def is_pausable_mac(value: Any) -> str | None:
    """The normalised address when it can belong to one device, else None."""
    mac = normalize_mac(value)
    if mac is None or int(mac[1], 16) & 1:  # multicast
        return None
    return mac


def parse_devices(raw: Any) -> tuple[PauseDevice, ...]:
    """The stored devices; broken entries and repeated addresses drop out.

    An address belongs to one device only (the first one), and all devices
    together have at most :data:`MAX_PAUSED_MACS` addresses.
    """
    devices: list[PauseDevice] = []
    ids: set[str] = set()
    used: set[str] = set()
    for item in raw if isinstance(raw, list | tuple) else ():
        if not isinstance(item, Mapping):
            continue
        device_id, name = item.get("id"), item.get("name")
        if not isinstance(device_id, str) or not device_id or device_id in ids:
            continue
        macs: list[str] = []
        stored = item.get("macs")
        for value in stored if isinstance(stored, list | tuple) else ():
            mac = is_pausable_mac(value)
            if mac and mac not in used and len(macs) < MAX_MACS_PER_DEVICE:
                if len(used) >= MAX_PAUSED_MACS:
                    break
                macs.append(mac)
                used.add(mac)
        if not macs:
            continue
        ids.add(device_id)
        text = name.strip()[:MAX_NAME_LENGTH] if isinstance(name, str) else ""
        devices.append(PauseDevice(device_id, text or macs[0], tuple(macs)))
    return tuple(devices)


def parse_reply(raw: Any) -> PauseReply | None:
    """A complete good answer, else None. A part that cannot be read makes
    the whole answer unreadable: "not paused" must never be a guess."""
    if not isinstance(raw, Mapping) or raw.get("ok") is not True:
        return None
    if raw.get("api") != PAUSE_API:
        return None
    rows, wan = raw.get("paused"), raw.get("wan")
    if not isinstance(rows, list) or not isinstance(wan, list):
        return None
    paused: dict[str, int] = {}
    for row in rows:
        if not isinstance(row, Mapping):
            return None
        mac, left = normalize_mac(row.get("mac")), row.get("expires")
        if mac is None or type(left) is not int or left < 0:
            return None
        paused[mac] = left
    return PauseReply(
        paused=paused,
        wan=tuple(w for w in wan if isinstance(w, str)),
        offload=raw.get("offload") is True,
    )


def reply_error(raw: Any) -> str | None:
    """The plugin's error code when it refused, else None."""
    if isinstance(raw, Mapping) and raw.get("ok") is False:
        error = raw.get("error")
        return error if isinstance(error, str) and error else "refused"
    return None


def wanted_macs(
    devices: Iterable[PauseDevice],
    wishes: Collection[str],
    protected: Collection[str],
) -> frozenset[str]:
    """Every address to keep paused; never a protected one."""
    return frozenset(
        mac
        for device in devices
        if device.device_id in wishes
        for mac in device.macs
        if mac not in protected
    )


def plan_sync(wanted: Collection[str], reply: PauseReply) -> SyncPlan:
    """What to send: missing or soon ending pauses, then what must go."""
    return SyncPlan(
        pause=tuple(sorted(m for m in wanted if reply.paused.get(m, -1) <= RENEW_AT_S)),
        resume=tuple(sorted(m for m in reply.paused if m not in wanted)),
    )


def device_state(
    device: PauseDevice, wished: bool, reply: PauseReply | None
) -> PauseState:
    """The confirmed state of a device; anything mixed is unknown.

    ``reply`` is the last good answer, or None when it is missing or too old.
    """
    if reply is None:
        # Nothing wished and nothing heard: this integration never blocks a
        # device on its own, but it cannot vouch for the router either.
        return PauseState.UNKNOWN
    on_router = [mac in reply.paused for mac in device.macs]
    if wished and all(on_router):
        return PauseState.PAUSED
    if not wished and not any(on_router):
        return PauseState.ONLINE
    return PauseState.UNKNOWN
