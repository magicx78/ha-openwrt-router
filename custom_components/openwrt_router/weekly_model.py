"""Weekly report: the ledger and the report (pure logic).

No Home Assistant import, no I/O and no clock here: every time is an
argument. The ledger holds per local day what the integration already
knows (``weekly_engine`` feeds it once a minute): how long routers were
watched and reachable, the WAN byte counters, the most Wi-Fi devices at
once; plus the episodes of the network intelligence incidents and the
devices that were new. ``build_report`` turns one week (Monday to Sunday,
local time) into the answer of the panel.

A gap is never "all fine": every figure comes with the time it covers, and
incidents are ``None`` when nobody was looking for them.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Any, Final

from .oui import lookup_vendor

DAY: Final = 86400
KEEP_DAYS: Final = 15  # the running and the last week, plus one day
KEEP_REPORTS: Final = 12
MAX_EPISODES: Final = 600
MAX_NEW: Final = 300
MAX_ITEMS: Final = 100  # per list of a report
NAME_MAX: Final = 80
# Two reads of the WAN counters further apart than this are not compared.
WAN_GAP_MAX_S: Final = 3600.0
# Above any WAN of a router OpenWrt runs on (bytes per second): bad counter.
WAN_RATE_MAX: Final = 12_500_000_000.0
SEVERITIES: Final = ("info", "warning", "critical")
# With the internet log these incidents give way to its outages, so the same
# outage is neither counted twice nor counted in two ways.
INTERNET_TYPES: Final = frozenset({"wan_down", "wan_unstable"})
INTERNET_OUTAGE: Final = "internet_outage"
_ROUTER_KEYS: Final = ("up", "down", "wan", "rx", "tx")


def _num(value: Any) -> float:
    """A finite number >= 0, else 0."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0
    return float(value) if math.isfinite(value) and value >= 0 else 0.0


def _time(value: Any) -> float | None:
    """A finite time stamp, else None."""
    return _num(value) or None


def _text(value: Any) -> str | None:
    return value[:NAME_MAX] if isinstance(value, str) and value else None


def parse_day(value: Any) -> date | None:
    """``YYYY-MM-DD`` as a date, else None."""
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def week_start(day: date) -> date:
    """The Monday of ``day``'s week."""
    return day - timedelta(days=day.weekday())


def day_begin(day: date, tz: tzinfo) -> float:
    """Local midnight as epoch seconds (a day has 23 to 25 hours)."""
    return datetime.combine(day, time.min, tz).timestamp()


class Ledger:
    """What the report needs of the last two weeks."""

    def __init__(self) -> None:
        self.days: dict[str, dict[str, Any]] = {}
        # "<incident id>:<reopen count>" -> one open period of an incident
        self.episodes: dict[str, dict[str, Any]] = {}
        self.new_devices: list[dict[str, Any]] = []
        self.since: float | None = None

    # --- feeding ----------------------------------------------------------

    def _day(self, day: date) -> dict[str, Any]:
        return self.days.setdefault(
            day.isoformat(), {"ha": 0.0, "ni": 0.0, "peak": None, "routers": {}}
        )

    def _router(self, day: date, router: str) -> dict[str, float]:
        routers = self._day(day)["routers"]
        return routers.setdefault(router, dict.fromkeys(_ROUTER_KEYS, 0.0))

    def watch(
        self,
        day: date,
        now: float,
        seconds: float,
        routers: Mapping[str, bool],
        *,
        incidents: bool,
        devices: int | None,
    ) -> None:
        """``seconds`` of watching; ``routers`` maps id -> answered."""
        if not routers:
            return
        if self.since is None:
            self.since = now
        rec = self._day(day)
        rec["ha"] += seconds
        if incidents:
            rec["ni"] += seconds
        if devices is not None:
            rec["peak"] = max(rec["peak"] or 0, devices)
        for router, up in routers.items():
            self._router(day, router)["up" if up else "down"] += seconds

    def add_traffic(
        self, day: date, router: str, seconds: float, rx: int, tx: int
    ) -> None:
        """WAN bytes counted over ``seconds`` (rx = download)."""
        rec = self._router(day, router)
        rec["wan"] += seconds
        rec["rx"] += rx
        rec["tx"] += tx

    def add_new_device(self, device: Mapping[str, Any]) -> bool:
        """A device no router had reported before; False for a repeat."""
        mac = device.get("mac")
        if not isinstance(mac, str) or not mac:
            return False
        if any(d["mac"] == mac for d in self.new_devices):
            return False
        self.new_devices.append(
            {
                "ts": _num(device.get("ts")),
                "mac": mac[:17],
                "name": _text(device.get("name")),
                "router": _text(device.get("router")),
                "private": device.get("private") is True,
            }
        )
        del self.new_devices[:-MAX_NEW]
        return True

    def note_episodes(self, seen: Iterable[Mapping[str, Any]], now: float) -> bool:
        """Take the incidents as they are now; True when something changed.

        An open episode whose incident is gone (its router was removed, the
        store was reset) ends at the time it was last seen.
        """
        changed = False
        present: set[str] = set()
        for item in seen:
            key = item["key"]
            present.add(key)
            old = self.episodes.get(key)
            if item["drop"]:
                changed |= self.episodes.pop(key, None) is not None
                continue
            ended = item["end"]
            if old is None and ended is not None and ended < now - KEEP_DAYS * DAY:
                continue
            new = {k: item[k] for k in ("type", "severity", "routers", "start", "end")}
            if old is None or any(old.get(k) != v for k, v in new.items()):
                changed = True
            self.episodes[key] = {**new, "seen": now}
        for key, episode in self.episodes.items():
            if key not in present and episode["end"] is None:
                episode["end"] = episode["seen"]
                changed = True
        if len(self.episodes) > MAX_EPISODES:
            oldest = sorted(self.episodes, key=lambda k: self.episodes[k]["start"])
            for key in oldest[: len(self.episodes) - MAX_EPISODES]:
                del self.episodes[key]
        return changed

    def prune(self, today: date, now: float) -> None:
        """Forget what no report needs any more."""
        first = today - timedelta(days=KEEP_DAYS)
        for key in [k for k in self.days if (parse_day(k) or first) <= first]:
            del self.days[key]
        limit = now - KEEP_DAYS * DAY
        for key in [
            k
            for k, e in self.episodes.items()
            if e["end"] is not None and e["end"] < limit
        ]:
            del self.episodes[key]
        self.new_devices = [d for d in self.new_devices if d["ts"] >= limit]

    def forget_router(self, router: str) -> None:
        """The router was removed from Home Assistant."""
        for rec in self.days.values():
            rec["routers"].pop(router, None)
        for key in [k for k, e in self.episodes.items() if e["routers"] == [router]]:
            del self.episodes[key]
        for episode in self.episodes.values():
            episode["routers"] = [r for r in episode["routers"] if r != router]
        self.new_devices = [d for d in self.new_devices if d["router"] != router]

    # --- store ------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """JSON-safe copy."""
        return {
            "since": self.since,
            "days": {
                day: {
                    **rec,
                    "ha": round(rec["ha"], 1),
                    "ni": round(rec["ni"], 1),
                    "routers": {
                        r: {k: round(v, 1) for k, v in values.items()}
                        for r, values in rec["routers"].items()
                    },
                }
                for day, rec in self.days.items()
            },
            "episodes": {k: dict(e) for k, e in self.episodes.items()},
            "new_devices": [dict(d) for d in self.new_devices],
        }

    @classmethod
    def from_dict(cls, raw: Any) -> Ledger:
        """Read leniently: a damaged part is left out, never raised."""
        ledger = cls()
        if not isinstance(raw, Mapping):
            return ledger
        ledger.since = _time(raw.get("since"))
        days = raw.get("days")
        for key, rec in days.items() if isinstance(days, Mapping) else ():
            if parse_day(key) is None or not isinstance(rec, Mapping):
                continue
            routers = rec.get("routers")
            peak = rec.get("peak")
            ledger.days[key] = {
                "ha": _num(rec.get("ha")),
                "ni": _num(rec.get("ni")),
                "peak": None if peak is None else int(_num(peak)),
                "routers": {
                    r: {k: _num(v.get(k)) for k in _ROUTER_KEYS}
                    for r, v in (
                        routers.items() if isinstance(routers, Mapping) else ()
                    )
                    if isinstance(r, str) and isinstance(v, Mapping)
                },
            }
        episodes = raw.get("episodes")
        for key, item in episodes.items() if isinstance(episodes, Mapping) else ():
            if (
                not isinstance(item, Mapping)
                or not isinstance(item.get("type"), str)
                or item.get("severity") not in SEVERITIES
                or (start := _time(item.get("start"))) is None
            ):
                continue
            routers = item.get("routers")
            ledger.episodes[str(key)] = {
                "type": item["type"],
                "severity": item["severity"],
                "routers": [r for r in routers if isinstance(r, str)]
                if isinstance(routers, list)
                else [],
                "start": start,
                "end": _time(item.get("end")),
                "seen": _num(item.get("seen")) or start,
            }
        devices = raw.get("new_devices")
        for item in devices if isinstance(devices, list) else ():
            if isinstance(item, Mapping):
                ledger.add_new_device(item)
        return ledger


# --- the report -------------------------------------------------------------


def _ratio(part: float, whole: float) -> float:
    return round(min(1.0, part / whole), 4) if whole > 0 else 0.0


def _internet_episodes(log: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The outages of the internet log in the shape of the episodes."""
    out: list[dict[str, Any]] = []
    outages = log.get("outages")
    for item in outages if isinstance(outages, list) else ():
        if isinstance(item, Mapping) and (start := _time(item.get("start"))):
            out.append(
                {
                    "type": INTERNET_OUTAGE,
                    "severity": "critical",
                    "routers": [],
                    "start": start,
                    "end": _time(item.get("end")),
                    "offline": _num(item.get("offline_s")),
                }
            )
    return out


def _internet(log: Mapping[str, Any], since: float, period: float) -> dict[str, Any]:
    """How long the internet was measured in the week, and the result."""
    measured = _num(log.get("online_s")) + _num(log.get("offline_s"))
    begin = _num(log.get("from"))
    percent = log.get("availability_pct")
    return {
        "ratio": _ratio(measured, period),
        "offline_s": round(_num(log.get("offline_s"))),
        "availability_pct": None
        if percent is None or not measured
        else min(100.0, _num(percent)),
        # recording began inside the week
        "recorded_from": round(begin) if begin > since + 60 else None,
    }


def _incidents(
    ledger: Ledger,
    since: float,
    until: float,
    names: Mapping[str, str],
    internet: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """The episodes that overlap the week, by severity, type and one by one."""
    counts = dict.fromkeys(SEVERITIES, 0)
    groups: dict[str, dict[str, Any]] = {}
    items: list[dict[str, Any]] = []
    episodes = list(ledger.episodes.values())
    if internet is not None:
        begin = _num(internet.get("from"))  # what was before, the log cannot know
        episodes = [
            e for e in episodes if e["type"] not in INTERNET_TYPES or e["start"] < begin
        ]
        episodes += _internet_episodes(internet)
    for episode in episodes:
        start, end = episode["start"], episode["end"]
        if start >= until:
            continue
        # [start, end): what ended at midnight has no part in the new week. Only
        # an event without duration belongs to the moment it happened.
        if end is not None and (end < since or start < end == since):
            continue
        # still open when the week ended: this week does not know the end
        is_open = end is None or end > until
        seconds = max(0.0, (until if is_open else end) - max(start, since))
        seconds = episode.get("offline", seconds)  # the log knows it better
        severity = episode["severity"]
        routers = [names.get(r, r) for r in episode["routers"] if r in names]
        counts[severity] += 1
        items.append(
            {
                "type": episode["type"],
                "severity": severity,
                "routers": routers,
                "start": round(start),
                "end": None if is_open else round(end),
                "duration_s": round(seconds),
            }
        )
        group = groups.setdefault(
            episode["type"],
            {
                "type": episode["type"],
                "severity": severity,
                "count": 0,
                "duration_s": 0,
                "open": 0,
                "routers": [],
            },
        )
        group["count"] += 1
        group["duration_s"] += round(seconds)
        group["open"] += is_open
        group["routers"] = sorted({*group["routers"], *routers})
        if SEVERITIES.index(severity) > SEVERITIES.index(group["severity"]):
            group["severity"] = severity
    items.sort(key=lambda i: -i["start"])
    return {
        **counts,
        "groups": sorted(
            groups.values(),
            key=lambda g: (-SEVERITIES.index(g["severity"]), -g["count"], g["type"]),
        ),
        "items": items[:MAX_ITEMS],
        "items_total": len(items),
    }


def build_report(
    ledger: Ledger,
    start: date,
    *,
    now: float,
    tz: tzinfo,
    names: Mapping[str, str],
    internet: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The report of the week that begins on ``start`` (a Monday).

    ``names``: the routers Home Assistant has, id -> name. A router without
    a single record is listed with coverage 0, not left out. ``internet``:
    the internet log's report of the same time, None without that log.
    """
    since = day_begin(start, tz)
    end = day_begin(start + timedelta(days=7), tz)
    until = min(now, end)
    period = max(0.0, until - since)
    routers = {r: dict.fromkeys(_ROUTER_KEYS, 0.0) for r in names}
    days: list[dict[str, Any]] = []
    watched = looked = 0.0
    for offset in range(7):
        day = start + timedelta(days=offset)
        begin = day_begin(day, tz)
        if begin >= until:
            break
        length = min(until, day_begin(day + timedelta(days=1), tz)) - begin
        rec = ledger.days.get(day.isoformat()) or {}
        mine = {r: v for r, v in (rec.get("routers") or {}).items() if r in routers}
        for router, values in mine.items():
            for key in _ROUTER_KEYS:
                routers[router][key] += values[key]
        watched += rec.get("ha", 0.0)
        looked += rec.get("ni", 0.0)
        counted = any(v["wan"] > 0 for v in mine.values())
        days.append(
            {
                "date": day.isoformat(),
                "ratio": _ratio(rec.get("ha", 0.0), length),
                "rx": round(sum(v["rx"] for v in mine.values())) if counted else None,
                "tx": round(sum(v["tx"] for v in mine.values())) if counted else None,
                "peak": rec.get("peak"),
                "down_s": round(sum(v["down"] for v in mine.values())),
            }
        )
    new = [d for d in ledger.new_devices if since <= d["ts"] < until]
    new.sort(key=lambda d: -d["ts"])
    peaks = [d["peak"] for d in days if d["peak"] is not None]
    if internet is not None and not (
        _num(internet.get("online_s")) or _num(internet.get("offline_s"))
    ):
        internet = None  # nothing measured in this week, e.g. the log is younger
    known = looked > 0 or bool(internet is not None and _internet_episodes(internet))
    return {
        "start": start.isoformat(),
        "end": (start + timedelta(days=6)).isoformat(),
        "final": now >= end,
        "generated_at": round(now),
        "recorded_from": round(ledger.since)
        if ledger.since is not None and ledger.since > since
        else None,
        "coverage": {
            "ratio": _ratio(watched, period),
            "incidents": _ratio(looked, period),
        },
        "days": days,
        "routers": [
            {
                "id": router,
                "name": names[router],
                "ratio": _ratio(v["up"] + v["down"], period),
                "up_s": round(v["up"]),
                "down_s": round(v["down"]),
                "wan_s": round(v["wan"]),
                "rx": round(v["rx"]) if v["wan"] > 0 else None,
                "tx": round(v["tx"]) if v["wan"] > 0 else None,
            }
            for router, v in sorted(routers.items(), key=lambda kv: names[kv[0]])
        ],
        "devices_peak": max(peaks) if peaks else None,
        "new_devices": {
            "count": len(new),
            "items": [
                {
                    "ts": round(d["ts"]),
                    "mac": d["mac"],
                    "name": d["name"],
                    "router": names.get(d["router"] or ""),
                    "router_id": d["router"],
                    "private": d["private"],
                    "vendor": lookup_vendor(d["mac"]),
                }
                for d in new[:MAX_ITEMS]
            ],
        },
        "internet": None if internet is None else _internet(internet, since, period),
        "incidents": _incidents(ledger, since, until, names, internet)
        if known
        else None,
    }


def problem_count(report: Mapping[str, Any]) -> int | None:
    """Warnings and critical incidents; None when nobody was looking."""
    incidents = report.get("incidents")
    if not isinstance(incidents, Mapping):
        return None
    return int(incidents["warning"]) + int(incidents["critical"])


def forget_router_in_report(report: dict[str, Any], router: str) -> None:
    """Drop the removed router's row, name and new devices from a stored report."""
    gone = {r.get("name") for r in report["routers"] if r["id"] == router}
    report["routers"] = [r for r in report["routers"] if r["id"] != router]
    gone -= {r.get("name") for r in report["routers"]}  # a name used twice stays
    new = report["new_devices"]
    keep = [d for d in new["items"] if d["router_id"] != router]
    new["count"] -= len(new["items"]) - len(keep)
    new["items"] = keep
    incidents = report["incidents"] or {}
    for row in (*incidents.get("groups", ()), *incidents.get("items", ())):
        row["routers"] = [name for name in row["routers"] if name not in gone]


def valid_report(raw: Any) -> bool:
    """Is a stored report whole enough to be shown?"""
    return (
        isinstance(raw, dict)
        and parse_day(raw.get("start")) is not None
        and parse_day(raw.get("end")) is not None
        and isinstance(raw.get("coverage"), dict)
        and all(isinstance(raw.get(k), list) for k in ("days", "routers"))
        and all(isinstance(r, dict) and "id" in r for r in raw["routers"])
        and isinstance(new := raw.get("new_devices"), dict)
        and isinstance(new.get("count"), int)
        and isinstance(new.get("items"), list)
        and all(isinstance(d, dict) and "router_id" in d for d in new["items"])
        and (
            (inc := raw.get("incidents")) is None
            or (
                isinstance(inc, dict)
                and all(isinstance(inc.get(k), int) for k in SEVERITIES)
                and all(
                    isinstance(inc.get(k), list)
                    and all(
                        isinstance(row, dict) and isinstance(row.get("routers"), list)
                        for row in inc[k]
                    )
                    for k in ("groups", "items")
                )
            )
        )
    )
