"""Device records: a name, a kind, an owner and a note for a network device.

Entered in the panel by an administrator, kept in one store of Home
Assistant and never written to a router. The key is the MAC address, so a
device that changes its private address loses its record (docs/device-records.md).

The name goes everywhere the panel and the cards show a device
(``name_of``). A name given earlier in the Security Center counts as long as
the device has no record of its own. Owner and note are for administrators
only: ``public`` leaves them out.
"""

from __future__ import annotations

import logging
import time
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any, Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from .const import DATA_DEVICE_RECORDS, DEVICE_RECORDS_STORE_KEY, DOMAIN
from .mac_utils import is_mac

_LOGGER = logging.getLogger(__name__)

STORE_VERSION: Final = 1
MAX_RECORDS: Final = 2000
NAME_MAX: Final = 64
OWNER_MAX: Final = 64
NOTE_MAX: Final = 500

KINDS: Final = (
    "phone",
    "tablet",
    "computer",
    "tv",
    "speaker",
    "console",
    "printer",
    "camera",
    "smart_home",
    "server",
    "network",
    "other",
)
_LIMITS: Final[Mapping[str, int]] = {
    "name": NAME_MAX,
    "owner": OWNER_MAX,
    "note": NOTE_MAX,
}
# Characters that reverse the text around them: a name must not do that.
_BIDI: Final = frozenset("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")


class RecordError(ValueError):
    """A refused value; ``field`` and ``reason`` are fixed words."""

    def __init__(self, field: str, reason: str = "invalid") -> None:
        super().__init__(f"{field}: {reason}")
        self.field = field
        self.reason = reason


@dataclass(frozen=True)
class DeviceRecord:
    """What the user entered for one device; None is "not entered"."""

    name: str | None = None
    kind: str | None = None
    owner: str | None = None
    note: str | None = None
    updated: float = 0.0

    @property
    def empty(self) -> bool:
        """True when nothing is entered."""
        return not (self.name or self.kind or self.owner or self.note)

    def to_dict(self) -> dict[str, Any]:
        """The store form."""
        return {
            "name": self.name,
            "kind": self.kind,
            "owner": self.owner,
            "note": self.note,
            "updated": self.updated,
        }


def mac_key(value: Any) -> str | None:
    """``aa:bb:cc:dd:ee:ff`` for the MAC of a single device, else None."""
    if not is_mac(value):
        return None
    digits = "".join(c for c in value.lower() if c in "0123456789abcdef")
    if int(digits[:2], 16) & 1 or not int(digits, 16):
        return None  # multicast, broadcast, or no address at all
    return ":".join(digits[i : i + 2] for i in range(0, 12, 2))


def clean_field(field: str, value: Any) -> str | None:
    """One checked value; an empty text is None. Raises ``RecordError``."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise RecordError(field)
    if field == "kind":
        if value and value not in KINDS:
            raise RecordError(field)
        return value or None
    text = value.replace("\r\n", "\n").strip()
    if len(text) > _LIMITS[field]:
        raise RecordError(field, "too_long")
    allowed = "\n" if field == "note" else ""
    if any(
        c in _BIDI or (unicodedata.category(c) in ("Cc", "Cs") and c not in allowed)
        for c in text
    ):
        raise RecordError(field)
    return text or None


def _stored(raw: Any) -> DeviceRecord | None:
    """A record from the store; an unusable value is left out."""
    if not isinstance(raw, Mapping):
        return None
    values: dict[str, Any] = {}
    for field in ("name", "kind", "owner", "note"):
        try:
            values[field] = clean_field(field, raw.get(field))
        except RecordError:
            values[field] = None
    updated = raw.get("updated")
    if isinstance(updated, int | float) and not isinstance(updated, bool):
        values["updated"] = float(updated)
    return DeviceRecord(**values)


class DeviceRecords:
    """All records of this Home Assistant instance."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        store: Any = None,
        now: Callable[[], float] = time.time,
    ) -> None:
        self.hass = hass
        self._store = store or Store(hass, STORE_VERSION, DEVICE_RECORDS_STORE_KEY)
        self._now = now
        self._records: dict[str, DeviceRecord] = {}
        self.loaded = False

    async def async_load(self) -> None:
        """Read the store. If that fails nothing is ever written over it."""
        raw = await self._store.async_load()
        records = raw.get("records") if isinstance(raw, Mapping) else None
        for mac, item in (records if isinstance(records, Mapping) else {}).items():
            key, record = mac_key(mac), _stored(item)
            if key is not None and record is not None:
                self._records[key] = record
        self.loaded = True

    def __len__(self) -> int:
        """Number of records."""
        return len(self._records)

    def _security_name(self, key: str) -> str | None:
        """The name from the Security Center."""
        from .security_center import async_get_security_center

        center = async_get_security_center(self.hass)
        row = None if center is None else center.trust.get(key)
        return None if row is None else row.name

    def get(self, mac: Any) -> DeviceRecord | None:
        """What counts for this device, or None."""
        key = mac_key(mac)
        if key is None:
            return None
        record = self._records.get(key)
        if record is None:
            name = self._security_name(key)
            return None if name is None else DeviceRecord(name=name)
        return None if record.empty else record

    def name_of(self, mac: Any) -> str | None:
        """The name the user gave this device, or None."""
        record = self.get(mac)
        return None if record is None else record.name

    def macs(self) -> list[str]:
        """Every device with an entry."""
        return [mac for mac, record in self._records.items() if not record.empty]

    async def async_update(self, mac: Any, changes: Mapping[str, Any]) -> None:
        """Change the named fields of one device and write the store.

        Raises ``RecordError``; then nothing has changed.
        """
        key = mac_key(mac)
        if key is None:
            raise RecordError("mac")
        clean = {field: clean_field(field, value) for field, value in changes.items()}
        old = self._records.get(key)
        if old is None and len(self._records) >= MAX_RECORDS:
            raise RecordError("mac", "too_many")
        new = replace(old or self.get(key) or DeviceRecord(), **clean)
        # A cleared name must not bring the Security Center's one back.
        if new.empty and self._security_name(key) is None:
            self._records.pop(key, None)
        else:
            self._records[key] = replace(new, updated=round(self._now()))
        try:
            await self._store.async_save(
                {"records": {m: r.to_dict() for m, r in self._records.items()}}
            )
        except (HomeAssistantError, OSError):
            # Not on disk: then it does not count here either (HA 2027.1 tells).
            if old is None:
                self._records.pop(key, None)
            else:
                self._records[key] = old
            raise


def public(record: DeviceRecord, *, admin: bool) -> dict[str, Any]:
    """What a reader may see; owner and note for administrators only."""
    out: dict[str, Any] = {"name": record.name, "kind": record.kind}
    if admin:
        out["owner"], out["note"] = record.owner, record.note
    return out


@callback
def async_get_device_records(hass: Any) -> DeviceRecords | None:
    """The records once they are read, else None (also for a bare test hass)."""
    data = getattr(hass, "data", None)
    records = data.get(DATA_DEVICE_RECORDS) if isinstance(data, dict) else None
    return records if isinstance(records, DeviceRecords) and records.loaded else None


async def async_setup_device_records(hass: HomeAssistant) -> None:
    """Read the store and register the routes, once per Home Assistant."""
    if DATA_DEVICE_RECORDS in hass.data:
        return
    records = hass.data[DATA_DEVICE_RECORDS] = DeviceRecords(hass)
    from .device_views import async_register_device_views

    async_register_device_views(hass)
    await records.async_load()
    _LOGGER.debug("%s: %d device records", DOMAIN, len(records))


def annotate_snapshot(
    hass: Any, snapshot: dict[str, Any], *, admin: bool
) -> dict[str, Any]:
    """Put the record on the clients and port devices of a fresh snapshot.

    The names are already there (``topology_mesh``). Done per request, so
    owner and note never enter a snapshot that is built for something else.
    """
    records = async_get_device_records(hass)
    if records is None:
        return snapshot
    for node in snapshot.get("nodes", []):
        attrs = node.get("attributes") or {}
        devices = [attrs] if node.get("type") == "client" else []
        if node.get("type") == "router":
            devices = [
                device
                for port in attrs.get("port_stats") or []
                for device in port.get("connected_devices") or []
                if not device.get("is_router")
            ]
        for device in devices:
            if (record := records.get(device.get("mac"))) is not None:
                device["record"] = public(record, admin=admin)
    return snapshot
