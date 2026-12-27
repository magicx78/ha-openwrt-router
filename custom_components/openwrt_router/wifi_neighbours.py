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


# What one own radio hears of the fleet's own radios: (router entry, signal).
OwnHeard = tuple[tuple[str, int | None], ...]


def own_index(pairs: Iterable[tuple[Any, str]]) -> dict[tuple[str, ...], str]:
    """Middle octets of own BSSIDs -> the router (entry id) they belong to."""
    index: dict[tuple[str, ...], str] = {}
    for bssid, entry_id in pairs:
        octets = _octets(bssid)
        if octets is not None:
            index[octets[1:5]] = entry_id
    return index


def foreign_with_own_name(
    results: Any, own: frozenset[tuple[str, ...]], names: frozenset[str]
) -> list[tuple[str, int | None]]:
    """Unknown stations that send one of the fleet's own network names.

    (mark of the station, signal), one per station; the mark are the middle
    octets of its BSSID, so the radios of one device are one station. Every
    other network is left out here and nothing of it leaves this function.
    """
    found: dict[str, int | None] = {}
    for entry in results if isinstance(results, list) else []:
        if not isinstance(entry, Mapping) or entry.get("ssid") not in names:
            continue
        octets = _octets(entry.get("bssid"))
        if octets is None or octets[1:5] in own:
            continue
        signal = entry.get("signal")
        ok = isinstance(signal, int) and not isinstance(signal, bool)
        found.setdefault(":".join(octets[1:5]), signal if ok else None)
    return list(found.items())


def reduce_own(
    results: Any, band: str, index: Mapping[tuple[str, ...], str]
) -> OwnHeard:
    """The fleet's own routers one scan heard in ``band``: (entry id, signal).

    Per router the strongest of its networks. This is the fleet's own data
    (which of the own stations hear each other), no neighbour is in it.
    """
    best: dict[str, int | None] = {}
    for entry in results if isinstance(results, list) else []:
        if not isinstance(entry, Mapping):
            continue
        octets = _octets(entry.get("bssid"))
        entry_id = index.get(octets[1:5]) if octets else None
        entry_band = band_from_frequency(entry.get("mhz")) or entry.get("band")
        if entry_id is None or entry_band != band:
            continue
        signal = entry.get("signal")
        ok = isinstance(signal, int) and not isinstance(signal, bool)
        value = signal if ok and -120 <= signal < 0 else None
        old = best.get(entry_id, -999)
        if entry_id not in best or (value is not None and (old is None or value > old)):
            best[entry_id] = value
    return tuple(sorted(best.items()))


def reduce_scan(
    results: Any,
    band: str,
    own: frozenset[tuple[str, ...]],
    own_names: frozenset[str] = frozenset(),
) -> Heard:
    """Foreign networks of one ``iwinfo scan`` answer as (channel, signal).

    ``own_names``: only given while an own router does not report its
    addresses; a network of that name then counts as own.

    Only entries of ``band`` with a channel; an entry without a readable
    BSSID cannot be told from an own network and is dropped. Never raises.
    """
    heard: list[tuple[int, int | None]] = []
    for entry in results if isinstance(results, list) else []:
        if not isinstance(entry, Mapping):
            continue
        octets = _octets(entry.get("bssid"))
        if octets is None or octets[1:5] in own or entry.get("ssid") in own_names:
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
    # own routers each radio heard (entry id, signal); same age as ``heard``
    own: dict[RadioKey, OwnHeard] = field(default_factory=dict)
    at: dict[RadioKey, float] = field(default_factory=dict)
    # radios on which a scan failed: not tried again until a restart
    failed: dict[RadioKey, str] = field(default_factory=dict)

    def put(self, key: RadioKey, heard: Heard, now: float, own: OwnHeard = ()) -> None:
        """Keep the result of one scan."""
        self.heard[key] = heard
        self.own[key] = own
        self.at[key] = now
        self.failed.pop(key, None)

    def fail(self, key: RadioKey, reason: str, now: float) -> None:
        """Remember a failed scan (and its time, for the rate limit)."""
        self.failed[key] = reason
        self.at[key] = now

    def forget(self, entry_id: str) -> None:
        """Drop a router (entry unloaded)."""
        for table in (self.heard, self.own, self.at, self.failed):
            for key in [k for k in table if k[0] == entry_id]:
                del table[key]

    def fresh(self, now: float) -> dict[RadioKey, Heard]:
        """The results that still count."""
        return {
            k: h
            for k, h in self.heard.items()
            if 0 <= now - self.at.get(k, 0.0) <= MAX_AGE_S
        }


def mutual(
    store: NeighbourStore, a: Radio, b: Radio, now: float
) -> tuple[bool, int | None]:
    """(measured, strongest signal) between two own radios of one band.

    ``measured`` is True when at least one of the two was scanned recently;
    the signal is None when neither heard the other's router (or without a
    reading). One direction is enough: radio links are close to symmetric.
    """
    fresh = store.fresh(now)
    measured = False
    best: int | None = None
    for me, other in ((a, b), (b, a)):
        if me.key not in fresh:
            continue
        measured = True
        for entry_id, signal in store.own.get(me.key, ()):
            if entry_id == other.entry_id and signal is not None:
                best = signal if best is None else max(best, signal)
    return measured, best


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
