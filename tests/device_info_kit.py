"""Read a DeviceInfo in every supported Home Assistant version."""

from __future__ import annotations

from typing import Any


def info_dict(info: Any) -> dict[str, Any]:
    """Return the device info as a dict.

    Up to 2026.11 DeviceInfo is a dict; later it is a dataclass whose dict-style
    access stops working in 2027.12.
    """
    return info.as_dict() if hasattr(info, "as_dict") else dict(info)
