"""Device registry reads that work on old and new Home Assistant cores."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from .const import DOMAIN


def device_for_entry(dev_reg: Any, entry_id: str) -> Any | None:
    """The device ``(DOMAIN, entry_id)`` of a router entry, or None.

    Uses ``async_get_device_by_identifier`` (HA 2026.8+). Older cores (floor
    2026.2) only have ``async_get_device``, deprecated since 2026.9 and
    removed in 2027.8, so it is only the fallback.
    """
    identifier = (DOMAIN, entry_id)
    by_identifier = getattr(dev_reg, "async_get_device_by_identifier", None)
    if by_identifier is not None:
        return by_identifier(identifier, entry_id)
    return dev_reg.async_get_device(identifiers={identifier})


def registered_devices(dev_reg: Any) -> Iterator[Any]:
    """Every device entry of the registry.

    Iterating ``devices`` gives the entries since HA 2026.12; before, it was a
    mapping whose iteration gives the ids. ``devices.values()`` is deprecated
    and stops working in 2027.9.
    """
    for item in dev_reg.devices:
        entry = dev_reg.async_get(item) if isinstance(item, str) else item
        if entry is not None:
            yield entry


def entry_ids_of(device: Any) -> tuple[str, ...]:
    """The config entries a device belongs to.

    Exactly one since HA 2026.12 (``config_entry_id``); ``config_entries`` is
    deprecated there and stops working in 2027.10.
    """
    entry_id = getattr(device, "config_entry_id", None)
    if isinstance(entry_id, str):
        return (entry_id,)
    return tuple(device.config_entries)
