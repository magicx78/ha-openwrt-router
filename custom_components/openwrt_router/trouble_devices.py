"""Which Wi-Fi devices keep dropping out, why, and what helps (pure logic).

Input is one week of the client stability history per device; no router call,
no HA imports. Rules and limits: docs/trouble-devices.md.

A *drop* is counted by :mod:`client_history`: a reconnect within seconds or a
lost session with the device back within ten minutes. Sleep, leaving, moving to
another router and router outages are no drops.

``certainty`` keeps the measured apart from the guessed: ``measured`` is what a
router's log says itself, ``guess`` is a measured circumstance that probably is
the reason, ``unknown`` is no lead at all.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, tzinfo
from typing import Any, Final

_HOUR: Final = 3600
_DAY: Final = 86400
WINDOW_H: Final = 168

# Startwerte, nicht kalibriert.
MIN_DROPS: Final = 10  # in 7 days
MIN_FAILS: Final = 5  # failed logins, refusals or missing addresses in 7 days
MIN_DAYS: Final = 3  # "again and again": on at least so many days
RECENT_S: Final = 48 * _HOUR  # an old, solved problem is not listed
LEARN_S: Final = 3 * _DAY  # no "nothing found" before this much counting
WEAK_CAUSE_SHARE: Final = 0.3  # share of online time below -75 dBm
WEAK_LIST_SHARE: Final = 0.5
WEAK_MIN_ONLINE_S: Final = 24 * _HOUR
WAKES_ONLY_SHARE: Final = 0.13  # online this little: wakes up, sends, sleeps
SHARED_MIN: Final = 3  # devices with trouble at one router
PLACE_MIN_ONLINE_S: Final = 24 * _HOUR
PLACE_FACTOR: Final = 3.0
HOUR_SHARE: Final = 0.5
MAX_DEVICES: Final = 30

MEASURED: Final = "measured"
GUESS: Final = "guess"
UNKNOWN: Final = "unknown"

FAIL_KINDS: Final = ("no_address", "refused", "login")


@dataclass(frozen=True, slots=True)
class DeviceWeek:
    """One device over the last seven days."""

    mac: str
    router: str | None = None  # where it is, or was last
    band: str | None = None
    online: bool = False
    last_seen: float | None = None
    asleep: bool = False  # marked or detected as sleeping
    observed_s: float = 0.0
    errors: int = 0  # sessions the router ended with an error
    outages: int = 0  # losses during a router outage
    rssi_mean: float | None = None
    weak_share: float | None = None
    # (hour index, router, drops)
    drops: Sequence[tuple[int, str, int]] = ()
    online_at: Mapping[str, float] = field(default_factory=dict)  # router -> s
    # kind -> {day index: count}
    fails: Mapping[str, Mapping[int, int]] = field(default_factory=dict)
    better: str | None = None  # name of a clearly better router


def _wakes_only(d: DeviceWeek) -> bool:
    online = sum(d.online_at.values())
    return not d.errors and online <= WAKES_ONLY_SHARE * d.observed_s


def _again_and_again(per_day: Mapping[Any, int], least: int) -> bool:
    return (
        sum(per_day.values()) >= least
        and sum(1 for n in per_day.values() if n > 0) >= MIN_DAYS
    )


def _place(d: DeviceWeek, at: Mapping[str, int]) -> str | None:
    """The one router the drops belong to, if the device is fine at another."""
    rates = {
        r: at.get(r, 0) * _DAY / s
        for r, s in d.online_at.items()
        if s >= PLACE_MIN_ONLINE_S
    }
    if len(rates) < 2:
        return None
    worst = max(sorted(rates), key=lambda r: rates[r])
    best = min(rates.values())
    return worst if rates[worst] >= max(1.0, PLACE_FACTOR * best) else None


def _hour_of_day(d: DeviceWeek, tz: tzinfo) -> int | None:
    """The local hour holding at least half of the drops, on several days."""
    count: Counter[int] = Counter()
    days: dict[int, set[int]] = defaultdict(set)
    for hour, _router, n in d.drops:
        local = datetime.fromtimestamp(hour * _HOUR, tz)
        count[local.hour] += n
        days[local.hour].add(local.toordinal())
    if not count:
        return None
    best, n = max(count.items(), key=lambda item: (item[1], -item[0]))
    enough = n >= HOUR_SHARE * sum(count.values()) and len(days[best]) >= MIN_DAYS
    return best if enough else None


def _reason(
    d: DeviceWeek,
    failing: Sequence[str],
    at: Mapping[str, int],
    shared: frozenset[str],
    tz: tzinfo,
) -> dict[str, Any]:
    weak = (d.weak_share or 0.0) >= WEAK_CAUSE_SHARE
    out: dict[str, Any] = {"certainty": GUESS, "about": None, "hour": None}
    for kind in FAIL_KINDS:
        # With weak reception a login breaks off on the way: a symptom.
        if kind in failing and not (kind == "login" and weak):
            return {**out, "reason": kind, "certainty": MEASURED}
    if d.better is not None:
        return {**out, "reason": "better_router", "about": d.better}
    if weak:
        return {**out, "reason": "weak"}
    main = max(sorted(at), key=lambda r: at[r]) if at else None
    if main in shared:
        return {**out, "reason": "shared", "about": main}
    if (place := _place(d, at)) is not None:
        return {**out, "reason": "one_router", "about": place}
    if (hour := _hour_of_day(d, tz)) is not None:
        return {**out, "reason": "time", "hour": hour}
    return {**out, "reason": UNKNOWN, "certainty": UNKNOWN}


def trouble_output(
    devices: Sequence[DeviceWeek], *, now: float, since: float | None, tz: tzinfo
) -> dict[str, Any]:
    """The panel answer. ``about`` holds a router id except for
    ``better_router`` (a name); the caller resolves names."""
    today = int(now // _DAY)
    listed: list[tuple[DeviceWeek, list[str], dict[str, int], Counter[int]]] = []
    asleep = 0
    for d in devices:
        online = sum(d.online_at.values())
        if online <= 0:
            continue  # not here this week, or a stranger at the door
        per_day: Counter[int] = Counter()
        at: Counter[str] = Counter()
        for hour, router, n in d.drops:
            local = datetime.fromtimestamp(hour * _HOUR, tz)
            per_day[local.toordinal()] += n
            at[router] += n
        dropping = _again_and_again(per_day, MIN_DROPS) and (
            now - (max(h for h, _r, _n in d.drops) + 1) * _HOUR <= RECENT_S
        )
        failing = [
            kind
            for kind in FAIL_KINDS
            if _again_and_again(d.fails.get(kind, {}), MIN_FAILS)
            and max(d.fails[kind]) >= today - 1
        ]
        if d.asleep or _wakes_only(d):
            asleep += 1
        elif dropping or failing:
            listed.append((d, failing, dict(at), per_day))
    main = Counter(
        max(sorted(at), key=lambda r: at[r]) for _d, _f, at, _n in listed if at
    )
    shared = frozenset(r for r, n in main.items() if n >= SHARED_MIN)
    rows = [
        {
            "mac": d.mac,
            "router": d.router,
            "band": d.band,
            "online": d.online,
            "drops": sum(at.values()),
            "days": min(7, len(per_day)),  # 168 h can touch eight dates
            "fails": {k: sum(d.fails.get(k, {}).values()) for k in FAIL_KINDS},
            "outages": d.outages,
            "rssi_mean": None if d.rssi_mean is None else round(d.rssi_mean),
            "weak_share": None if d.weak_share is None else round(d.weak_share, 2),
            **_reason(d, failing, at, shared, tz),
        }
        for d, failing, at, per_day in listed
    ]
    rows.sort(key=lambda r: (-r["drops"] - sum(r["fails"].values()), r["mac"]))
    in_trouble = {r["mac"] for r in rows}
    weak = [
        {
            "mac": d.mac,
            "router": d.router,
            "rssi_mean": None if d.rssi_mean is None else round(d.rssi_mean),
        }
        for d in sorted(devices, key=lambda d: (-(d.weak_share or 0.0), d.mac))
        if d.mac not in in_trouble
        and (d.weak_share or 0.0) >= WEAK_LIST_SHARE
        and sum(d.online_at.values()) >= WEAK_MIN_ONLINE_S
        and d.last_seen is not None
        and now - d.last_seen <= _DAY
    ]
    watched = sum(1 for d in devices if sum(d.online_at.values()) > 0)
    counted = 0.0 if since is None else max(0.0, now - since)
    if rows:
        state = "hints"
    elif not watched:
        state = "empty"
    else:
        state = "learning" if counted < LEARN_S else "ok"
    return {
        "state": state,
        "counted_days": min(7, math.floor(counted / _DAY)),
        "watched": watched,
        "asleep": asleep,
        "total": len(rows),
        "devices": rows[:MAX_DEVICES],
        "weak_total": len(weak),
        "weak": weak[:MAX_DEVICES],
    }
