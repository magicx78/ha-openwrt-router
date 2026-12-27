"""Neighbour Wi-Fi networks of the fleet: counts per channel (pure, in memory).

Developer document: ``docs/wifi-tuning.md``. A scan result is reduced at
once to ``(channel, signal)`` per foreign network. No network name and no
MAC address of a neighbour is kept, shown, logged or written to disk: they
are the neighbours' data. Own networks are left out by their BSSID (and by
the four middle octets, which the extra networks of one radio share).

The store lives in memory only and forgets everything on a restart. Results
older than :data:`MAX_AGE_S` no longer count.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from .channel_plan import BAND_24, Radio, RadioKey
from .wifi_band import band_from_frequency
from .wifi_tune import load, weight

_LOGGER = logging.getLogger(__name__)

MAX_AGE_S: Final = 7 * 24 * 3600.0
# Cap per radio (a dense house shows well under 100 networks).
MAX_HEARD: Final = 200

Heard = tuple[tuple[int, int | None], ...]


def _octets(value: Any) -> tuple[str, ...] | None:
    if not isinstance(value, str):
        return None
    parts = tuple(value.strip().lower().replace("-", ":").split(":"))
    return parts if len(parts) == 6 and all(len(p) == 2 for p in parts) else None


def own_marks(bssids: Iterable[Any]) -> frozenset[tuple[str, ...]]:
    """The middle octets of the fleet's own BSSIDs (see module docstring)."""
    return frozenset(o[1:5] for o in map(_octets, bssids) if o is not None)


def reduce_scan(results: Any, band: str, own: frozenset[tuple[str, ...]]) -> Heard:
    """Foreign networks of one ``iwinfo scan`` answer as (channel, signal).

    Only entries of ``band`` with a channel; an entry without a readable
    BSSID cannot be told from an own network and is dropped. Never raises.
    """
    heard: list[tuple[int, int | None]] = []
    for entry in results if isinstance(results, list) else []:
        if not isinstance(entry, Mapping):
            continue
        octets = _octets(entry.get("bssid"))
        if octets is None or octets[1:5] in own:
            continue
        entry_band = band_from_frequency(entry.get("mhz")) or entry.get("band")
        channel = entry.get("channel")
        if entry_band != band or isinstance(channel, bool):
            continue
        if not isinstance(channel, int) or channel <= 0:
            continue
        signal = entry.get("signal")
        ok = isinstance(signal, int) and not isinstance(signal, bool)
        heard.append((channel, signal if ok and -120 <= signal < 0 else None))
    return tuple(heard[:MAX_HEARD])


@dataclass
class NeighbourStore:
    """What each own radio heard, and when (memory only)."""

    heard: dict[RadioKey, Heard] = field(default_factory=dict)
    at: dict[RadioKey, float] = field(default_factory=dict)
    # radios on which a scan failed: not tried again until a restart
    failed: dict[RadioKey, str] = field(default_factory=dict)

    def put(self, key: RadioKey, heard: Heard, now: float) -> None:
        """Keep the result of one scan."""
        self.heard[key] = heard
        self.at[key] = now
        self.failed.pop(key, None)

    def fail(self, key: RadioKey, reason: str, now: float) -> None:
        """Remember a failed scan (and its time, for the rate limit)."""
        self.failed[key] = reason
        self.at[key] = now

    def forget(self, entry_id: str) -> None:
        """Drop a router (entry unloaded)."""
        for table in (self.heard, self.at, self.failed):
            for key in [k for k in table if k[0] == entry_id]:
                del table[key]

    def fresh(self, now: float) -> dict[RadioKey, Heard]:
        """The results that still count."""
        return {
            k: h
            for k, h in self.heard.items()
            if 0 <= now - self.at.get(k, 0.0) <= MAX_AGE_S
        }


def overview(
    store: NeighbourStore, radios: Sequence[Radio], now: float
) -> dict[str, Any]:
    """Neighbours per band and channel, and per own radio (panel output).

    ``networks`` of a channel is the highest number one router heard there:
    without names the same network heard by two routers cannot be told
    apart, so the numbers of the routers are not added up.
    """
    fresh = store.fresh(now)
    bands: dict[str, dict[int, dict[str, Any]]] = {}
    rows: list[dict[str, Any]] = []
    for radio in sorted(radios, key=lambda r: (r.band, r.router, r.phy)):
        heard = fresh.get(radio.key)
        row: dict[str, Any] = {
            "router": radio.router,
            "radio": radio.phy,
            "band": radio.band,
            "channel": radio.channel,
            "scanned": heard is not None,
            "age_s": None,
            "networks": None,
            "on_own_channel": load(radio, heard),
            "failed": store.failed.get(radio.key),
        }
        if heard is not None:
            row["age_s"] = int(now - store.at[radio.key])
            row["networks"] = len(heard)
            per_channel: dict[int, list[int | None]] = {}
            for channel, signal in heard:
                per_channel.setdefault(channel, []).append(signal)
            table = bands.setdefault(radio.band, {})
            for channel, signals in per_channel.items():
                known = [s for s in signals if s is not None]
                cell = table.setdefault(
                    channel,
                    {
                        "channel": channel,
                        "networks": 0,
                        "strongest_dbm": None,
                        "points": 0,
                    },
                )
                cell["networks"] = max(cell["networks"], len(signals))
                cell["points"] = max(cell["points"], sum(weight(s) for s in signals))
                if known and (
                    cell["strongest_dbm"] is None or max(known) > cell["strongest_dbm"]
                ):
                    cell["strongest_dbm"] = max(known)
        rows.append(row)
    return {
        "known": bool(fresh),
        "radios": rows,
        "bands": [
            {"band": band, "channels": [table[c] for c in sorted(table)]}
            for band, table in sorted(bands.items(), key=lambda kv: kv[0] != BAND_24)
        ],
    }
