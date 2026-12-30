"""Internet usage in plain terms: is it a lot, is it usual, who is it (pure logic).

Answers for people without prior knowledge, built only from what other parts
already measured: the WAN bytes per day of the weekly report's ledger, the
WAN rate of the last poll and the Wi-Fi counters of Traffic Analytics. No
Home Assistant import, no I/O, no clock. Codes come out, the panel words them.

* A day is compared with the *complete* days before it. Below
  ``DAYS_NEEDED`` of them the answer is "learning", never "usual".
* The running day is compared with whole days, so it can only be called
  "more" once it already is more: no guess, no false alarm in the morning.
* A Wi-Fi counter also holds traffic inside the home network, and a wired
  device has no counter: a device is named as the likely cause only.
"""

from __future__ import annotations

import statistics
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, timedelta, tzinfo
from typing import Any, Final

from .weekly_model import day_begin

DAY: Final = 86400
SHOWN_DAYS: Final = 14
DAYS_NEEDED: Final = 5
# A past day counts for the comparison with this part of it measured.
COMPLETE_RATIO: Final = 0.8
# "More than usual": above this factor of the median, above every compared
# day, and above the median by at least so many bytes.
MORE_FACTOR: Final = 1.5
MORE_DOWN_BYTES: Final = 5_000_000_000
MORE_UP_BYTES: Final = 2_000_000_000
# From here on the line counts as busy right now (bit/s).
BUSY_DOWN_BPS: Final = 5_000_000
BUSY_UP_BPS: Final = 2_000_000
# Share of the WAN rate a device (or all Wi-Fi devices) must reach to be
# named, and the share below which the Wi-Fi devices cannot be the cause.
CAUSE_SHARE: Final = 0.5
NOT_WIFI_SHARE: Final = 0.3
# Kinds of anomaly candidates that mean "more than usual" at this hour.
MORE_KINDS: Final = ("spike", "night_activity", "sustained_high", "volume")


def compare(today: float, past: Sequence[float], margin: float) -> dict[str, Any]:
    """``today`` against the complete days ``past``."""
    out: dict[str, Any] = {
        "state": "learning",
        "days": len(past),
        "median": None,
        "highest": None,
        "limit": None,
    }
    if not past:
        return out
    median, highest = statistics.median(past), max(past)
    limit = max(MORE_FACTOR * median, highest, median + margin)
    out.update(median=round(median), highest=round(highest), limit=round(limit))
    if len(past) >= DAYS_NEEDED:
        out["state"] = "more" if today > limit else "usual"
    return out


def day_rows(
    days: Mapping[str, Mapping[str, Any]],
    gateways: Iterable[str],
    today: date,
    tz: tzinfo,
) -> list[dict[str, Any]]:
    """The last ``SHOWN_DAYS`` days and today, oldest first.

    Only gateways that ever had a counter are asked; a day without one of
    them is not complete. ``down``/``up`` are None without a measurement.
    ``tz``: Home Assistant's time zone; a day there has 23 to 25 hours.
    """
    known = [
        g
        for g in gateways
        if any((d["routers"].get(g) or {}).get("wan", 0) > 0 for d in days.values())
    ]
    rows = []
    for offset in range(SHOWN_DAYS, -1, -1):
        day = today - timedelta(days=offset)
        key = day.isoformat()
        length = day_begin(day + timedelta(days=1), tz) - day_begin(day, tz)
        routers = (days.get(key) or {}).get("routers") or {}
        mine = [routers.get(g) or {} for g in known]
        seconds = min((m.get("wan", 0.0) for m in mine), default=0.0)
        measured = any(m.get("wan", 0) > 0 for m in mine)
        rows.append(
            {
                "date": key,
                "down": round(sum(m.get("rx", 0) for m in mine)) if measured else None,
                "up": round(sum(m.get("tx", 0) for m in mine)) if measured else None,
                "measured_s": round(seconds),
                "complete": offset > 0 and seconds >= COMPLETE_RATIO * length,
            }
        )
    return rows


def day_usage(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Today against the days before, down and up on their own."""
    today = rows[-1]
    past = [r for r in rows[:-1] if r["complete"]]
    out: dict[str, Any] = {"days_needed": DAYS_NEEDED, "days": list(rows)}
    for key, margin in (("down", MORE_DOWN_BYTES), ("up", MORE_UP_BYTES)):
        found = compare(today[key] or 0, [r[key] for r in past], margin)
        if today[key] is None:
            found["state"] = "unmeasured"
        out[key] = found
    return out


def cause(
    down: float | None,
    up: float | None,
    devices: Sequence[Mapping[str, Any]],
    *,
    all_wifi: bool,
) -> dict[str, Any] | None:
    """Who probably keeps the line busy; None while it is not busy.

    ``devices`` carry ``down_bps``/``up_bps`` and are named by their index.
    ``all_wifi``: every router's Wi-Fi devices are measured. Only then the
    absence of a Wi-Fi device points to a wired one.
    """
    ways = [
        (value / busy, key, value)
        for key, value, busy in (
            ("down", down, BUSY_DOWN_BPS),
            ("up", up, BUSY_UP_BPS),
        )
        if value is not None and value >= busy
    ]
    if not ways:
        return None
    _, way, wan = max(ways)
    rates = [(d.get(f"{way}_bps") or 0.0, i) for i, d in enumerate(devices)]
    top, index = max(rates, default=(0.0, None))
    total = sum(rate for rate, _ in rates)
    if top >= CAUSE_SHARE * wan:
        return {"direction": way, "who": "device", "device": index}
    if total >= CAUSE_SHARE * wan:
        return {"direction": way, "who": "several", "device": None}
    if all_wifi and total < NOT_WIFI_SHARE * wan:
        return {"direction": way, "who": "not_wifi", "device": None}
    return {"direction": way, "who": "unclear", "device": None}


def more_directions(kinds: Iterable[str]) -> list[str]:
    """``down``/``up`` of the anomaly kinds that mean "more than usual"."""
    found = set()
    for kind in kinds:
        direction, _, rest = kind.partition("_")
        if rest in MORE_KINDS and direction in ("download", "upload"):
            found.add("down" if direction == "download" else "up")
    return sorted(found)


def verdict(day: Mapping[str, Any] | None, now_more: Sequence[str]) -> dict[str, Any]:
    """The one answer: ``more``, ``usual``, ``learning`` or ``unmeasured``.

    ``reason`` says what is more: the ``day``'s amount or the rate ``now``
    for this hour.
    """
    states = {k: day[k]["state"] for k in ("down", "up")} if day else {}
    more = [k for k, state in states.items() if state == "more"]
    if more:
        return {"state": "more", "reason": "day", "directions": more}
    if now_more:
        return {"state": "more", "reason": "now", "directions": list(now_more)}
    for state in ("unmeasured", "learning"):
        if not states or state in states.values():
            return {"state": state, "reason": None, "directions": []}
    return {"state": "usual", "reason": None, "directions": []}
