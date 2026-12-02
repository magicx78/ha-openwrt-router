"""Device registry lookup of a router's own device (read only)."""

from __future__ import annotations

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
