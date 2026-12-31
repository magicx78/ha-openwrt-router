"""Internet log: when was the internet gone, and what do we not know?

Pure logic (no Home Assistant import, no clock read). ``internet_log_engine``
feeds it with what every poll already measured; nothing here asks a router.
This is the one outage calculation of the integration: the panel, the file
for the provider and the weekly report all read :meth:`InternetLog.report`.

**Input.** Every router poll already opens one TCP connection from Home
Assistant into the internet (``ping_ms``). One answer, whoever asked, proves
the internet was there. A missing answer proves nothing yet: it becomes an
outage only when a second one follows at least ``CONFIRM_S`` later without an
answer in between, or when the main router itself reports its WAN down. The
main router must have answered *after* the first miss, otherwise a reboot of
the router would be booked as an outage of the provider.

**Codes**, stored as intervals; everything else since ``since`` was online:

======================  =====================================================
offline  ``wan``        main router reachable, reports no WAN connection
offline  ``no_answer``  WAN up (or no main router known), no answer
router   ``unreachable``  the main router did not answer Home Assistant
router   ``restart``    the main router restarted, up to ``RESTART_S``
unmeasured ``ha_off``   Home Assistant or the integration was not running
unmeasured ``gap``      no measurement for longer than expected
unmeasured ``no_test``  the test never worked here (e.g. blocked), WAN is up
unmeasured ``unclear``  no answer, but data kept flowing: the test is wrong
======================  =====================================================

``router`` and ``unmeasured`` count neither as an outage nor as online.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Final

OFFLINE: Final = "offline"
ROUTER: Final = "router"
UNMEASURED: Final = "unmeasured"
ONLINE: Final = "online"

STATE_OF: Final[Mapping[str, str]] = {
    "wan": OFFLINE,
    "no_answer": OFFLINE,
    "unreachable": ROUTER,
    "restart": ROUTER,
    "ha_off": UNMEASURED,
    "gap": UNMEASURED,
    "no_test": UNMEASURED,
    "unclear": UNMEASURED,
}

CONFIRM_S: Final = 20.0
RESTART_S: Final = 600.0
RESTART_LEAD_S: Final = 90.0
# Download rate of the WAN that contradicts "no internet".
FLOWING_BPS: Final = 100_000
RETENTION_S: Final = 400 * 86_400.0
MAX_SPANS: Final = 4000
KEEP_DAYS: Final = 400
# A clock that stays behind this long was wrong before, not now.
CLOCK_BACK_S: Final = 6 * 3600.0


@dataclass
class Span:
    """One interval that was not online; ``code`` is a key of ``STATE_OF``."""

    start: float
    end: float
    code: str

    @property
    def state(self) -> str:
        """offline, router or unmeasured."""
        return STATE_OF[self.code]


@dataclass
class Gateway:
    """Last poll of a main router (a router whose own WAN was connected)."""

    at: float
    ok: bool
    fails: int = 0
    fail_since: float = 0.0
    wan_up: bool | None = None
    boot: float | None = None
    down_bps: float = 0.0
    rate_from: float = 0.0


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if math.isfinite(value) else None


class InternetLog:
    """Bounded list of the intervals in which the internet was not proven."""

    def __init__(self) -> None:
        self.since: float | None = None
        self.last_at: float | None = None
        self.ever_ok = False
        self.spans: list[Span] = []
        # The open interval; its ``end`` is the last measurement.
        self.current: Span | None = None
        # Online proven up to now (False after a gap until the first answer).
        self.online = False
        # First miss since the last answer or gap.
        self.bad_since: float | None = None
        self.gateways: dict[str, Gateway] = {}
        # local day -> [answers, sum ms, lowest ms, highest ms, tests without
        # an answer although the router itself answered]
        self.days: dict[str, list[float]] = {}
        self._valid_until = 0.0
        self._fresh = True
        self._behind_since: float | None = None

    # ------------------------------------------------------------------
    # Input
    # ------------------------------------------------------------------

    def gateway_ok(
        self,
        router: str,
        now: float,
        *,
        wan_up: bool | None,
        uptime: float | None = None,
        down_bps: float = 0.0,
        rate_from: float = 0.0,
    ) -> None:
        """A main router answered a poll."""
        self.gateways[router] = Gateway(
            at=now,
            ok=True,
            wan_up=wan_up,
            boot=now - uptime if uptime else None,
            down_bps=down_bps,
            rate_from=rate_from,
        )

    def gateway_failed(self, router: str, now: float) -> bool:
        """A main router did not answer; False when it is not one (any more)."""
        gateway = self.gateways.get(router)
        if gateway is None:
            return False
        if gateway.ok:
            gateway.ok, gateway.fails, gateway.fail_since = False, 0, now
        gateway.fails += 1
        gateway.at = now
        return True

    def gateway_silent(self, router: str, now: float) -> None:
        """A main router the log forgot still does not answer."""
        if router not in self.gateways:
            self.gateways[router] = Gateway(at=now, ok=False, fails=1, fail_since=now)

    def forget_gateway(self, router: str) -> None:
        """Entry unloaded, or the router is no main router any more."""
        self.gateways.pop(router, None)

    def sample(
        self, now: float, answered: bool, valid_s: float, mono: float | None = None
    ) -> bool:
        """Book one measurement; True when an interval began or ended.

        ``valid_s``: a next measurement later than this leaves a gap.
        """
        if self.last_at is not None and now < self.last_at:
            if not self._clock_back(now, mono):
                return False
        else:
            self._behind_since = None
        changed = False
        if self.since is None or self.last_at is None:
            self.since = now
            changed = True
        elif self._fresh or now > self._valid_until:
            self._gap(now, "ha_off" if self._fresh else "gap")
            changed = True
        self._fresh = False
        changed |= self._answered(now) if answered else self._missed(now)
        self.last_at = now
        if self.current is not None:
            self.current.end = now
        self._valid_until = max(self._valid_until, now + valid_s)
        if changed:
            self._prune(now)
        return changed

    def note_response(self, day: str, ms: float | None) -> None:
        """One test of a reachable router; ``ms`` is None without an answer."""
        row = self.days.get(day)
        if row is None:
            self.days[day] = row = [0, 0.0, 0.0, 0.0, 0]
            for old in sorted(self.days)[:-KEEP_DAYS]:
                del self.days[old]
        if ms is None:
            row[4] += 1
            return
        row[2] = min(row[2], ms) if row[0] else ms
        row[3] = max(row[3], ms)
        row[0] += 1
        row[1] += ms

    def response(self, first: str, last: str) -> dict[str, Any]:
        """Response time and tests without an answer, per day and in total."""
        rows = [(d, r) for d, r in sorted(self.days.items()) if first <= d <= last]
        answers = sum(r[0] for _, r in rows)
        return {
            "avg_ms": round(sum(r[1] for _, r in rows) / answers) if answers else None,
            "tests": int(answers + sum(r[4] for _, r in rows)),
            "missed": int(sum(r[4] for _, r in rows)),
            "days": [
                {
                    "day": d,
                    "avg_ms": round(r[1] / r[0]) if r[0] else None,
                    "min_ms": round(r[2]) if r[0] else None,
                    "max_ms": round(r[3]) if r[0] else None,
                    "tests": int(r[0] + r[4]),
                    "missed": int(r[4]),
                }
                for d, r in rows
            ],
        }

    def _clock_back(self, now: float, mono: float | None) -> bool:
        """The clock is behind the log: wait, unless it stays behind."""
        if mono is None:
            return False
        if self._behind_since is None:
            self._behind_since = mono
        if mono - self._behind_since < CLOCK_BACK_S:
            return False
        # The earlier time was wrong: drop what lies in the future.
        self._behind_since = None
        self.spans = [s for s in self.spans if s.start < now]
        for span in self.spans:
            span.end = min(span.end, now)
        self.current = self.bad_since = None
        self.online = False
        self.last_at = now
        self.since = min(self.since or now, now)
        self._valid_until = now
        return True

    # ------------------------------------------------------------------
    # State changes
    # ------------------------------------------------------------------

    def _add(self, start: float, end: float, code: str) -> None:
        if end <= start:
            return
        last = self.spans[-1] if self.spans else None
        if last is not None and last.code == code and last.end >= start:
            last.end = end
            return
        self.spans.append(Span(start, end, code))

    def _close(self, at: float) -> None:
        if self.current is not None:
            self._add(self.current.start, at, self.current.code)
            self.current = None

    def _gap(self, now: float, code: str) -> None:
        last = self.last_at if self.last_at is not None else now
        if self.current is None and self.bad_since is not None:
            last = self.bad_since  # a single miss: not proven either way
        self._close(last)
        self._add(last, now, code)
        self.online = False
        self.bad_since = None

    def _answered(self, now: float) -> bool:
        changed = self.current is not None or not self.online
        if self.current is not None:
            self._close(now)
        elif not self.online and self.bad_since is not None:
            # Nothing but a miss since the gap: still not proven.
            if self.spans and self.spans[-1].end >= self.bad_since:
                self.spans[-1].end = now
            else:
                self.since = now
        self.online = self.ever_ok = True
        self.bad_since = None
        # The internet works without these: their silence explains nothing.
        for router in [r for r, g in self.gateways.items() if g.fails > 1]:
            del self.gateways[router]
        return changed

    def _missed(self, now: float) -> bool:
        if self.bad_since is None:
            self.bad_since = now
        verdict = self._verdict(now, self.bad_since)
        if verdict is None:
            return False
        code, at = verdict
        current = self.current
        if current is None:
            if now - self.bad_since < CONFIRM_S and code != "wan":
                return False
            self.current = Span(self.bad_since, now, code)
            self.online = False
            return True
        if code == current.code:
            return False
        if current.state == OFFLINE and STATE_OF[code] == OFFLINE:
            if code != "wan":
                return False
            current.code = code  # the clearer reason names the whole interval
            return True
        if current.state == UNMEASURED and code in ("no_answer", "no_test", "unclear"):
            return False  # the test stays doubtful until it works again
        at = max(at, current.start)
        self._close(at)
        self.current = Span(at, now, code)
        return True

    def _verdict(self, now: float, start: float) -> tuple[str, float] | None:
        """Why there is no answer, and since when; None: not known yet."""
        gateways = self.gateways.values()
        silent = [g for g in gateways if not g.ok]
        if silent:
            offline = self.current is not None and self.current.state == OFFLINE
            if offline and all(g.fails < 2 for g in silent):
                return None  # one lost poll in the middle of an outage
            return "unreachable", min(g.fail_since for g in silent)
        if any(g.at < start for g in gateways):
            return None
        for gateway in gateways:
            boot = gateway.boot
            if (
                boot is not None
                and boot >= start - RESTART_LEAD_S
                and now - boot < RESTART_S
            ):
                return "restart", max(start, boot)
        if any(g.wan_up is False for g in gateways):
            return "wan", now
        for gateway in gateways:
            if gateway.down_bps >= FLOWING_BPS and gateway.rate_from >= start:
                return "unclear", gateway.rate_from
        return ("no_answer" if self.ever_ok else "no_test"), now

    def _prune(self, now: float) -> None:
        if self.since is None:
            return
        self.since = max(self.since, now - RETENTION_S)
        self.spans = [s for s in self.spans if s.end > self.since]
        if len(self.spans) > MAX_SPANS:
            # Say "recorded since" later instead of showing the lost ones as online.
            self.since = self.spans[-MAX_SPANS - 1].end
            self.spans = self.spans[-MAX_SPANS:]

    # ------------------------------------------------------------------
    # Report
    # ------------------------------------------------------------------

    def _all_spans(self, now: float) -> tuple[list[Span], float, bool]:
        """Every interval, the end of what is known, and "measuring now"."""
        spans = [Span(s.start, s.end, s.code) for s in self.spans]
        last = self.last_at
        if last is None:
            return spans, now, False
        if self.current is not None:
            spans.append(Span(self.current.start, last, self.current.code))
        elif self.bad_since is not None:
            last = self.bad_since  # one miss: decided by the next measurement
        live = not self._fresh and now <= self._valid_until
        if live or now <= last:
            return spans, last, live
        spans.append(Span(last, now, "ha_off" if self._fresh else "gap"))
        return spans, now, False

    def report(self, since: float, until: float, now: float) -> dict[str, Any]:
        """Sums and outages between two moments (epoch seconds).

        ``from``/``until`` name what is really covered: not before the
        recording began, not after the last decided measurement.
        """
        spans, known, live = self._all_spans(now)
        start = max(since, self.since if self.since is not None else now)
        end = max(start, min(until, known))
        sums = {OFFLINE: 0.0, ROUTER: 0.0, UNMEASURED: 0.0}
        others = []
        for span in spans:
            left, right = max(span.start, start), min(span.end, end)
            if right <= left:
                continue
            sums[span.state] += right - left
            if span.state != OFFLINE:
                others.append(
                    {
                        "start": span.start,
                        "end": span.end,
                        "state": span.state,
                        "code": span.code,
                    }
                )
        outages = [
            o
            for chain in _chains(spans)
            if (o := _outage(chain, start, end, self.current, live)) is not None
        ]
        online = max(0.0, end - start - sum(sums.values()))
        measured = online + sums[OFFLINE]
        return {
            "recording_since": self.since,
            "from": start,
            "until": end,
            "now": self._state_now(live),
            "online_s": round(online),
            "offline_s": round(sums[OFFLINE]),
            "router_s": round(sums[ROUTER]),
            "unmeasured_s": round(sums[UNMEASURED]),
            # Rounded down: 100 % only without any outage.
            "availability_pct": (
                math.floor(online / measured * 10_000) / 100 if measured > 0 else None
            ),
            "outage_count": len(outages),
            "longest_s": max((o["offline_s"] for o in outages), default=0),
            "outages": outages,
            "others": others,
        }

    def state_at(self, now: float) -> tuple[str | None, float | None]:
        """What is true now: a code, "online" or None (not known); since when."""
        if self._fresh or now > self._valid_until:
            return None, None
        if self.current is not None:
            return self.current.code, self.current.start
        return (ONLINE if self.online else None), None

    def _state_now(self, live: bool) -> str:
        if not live:
            return UNMEASURED
        if self.current is not None:
            return self.current.state
        return ONLINE if self.online else UNMEASURED

    # ------------------------------------------------------------------
    # Store form
    # ------------------------------------------------------------------

    def dump(self) -> dict[str, Any]:
        """The state for the store."""
        current = self.current
        return {
            "since": self.since,
            "last_at": self.last_at,
            "ever_ok": self.ever_ok,
            "online": self.online,
            "bad_since": self.bad_since,
            "current": [current.start, current.code] if current else None,
            "spans": [f"{s.start:.3f}|{s.end:.3f}|{s.code}" for s in self.spans],
            "gateways": sorted(self.gateways),
            "days": {
                d: [int(r[0]), *(round(x, 1) for x in r[1:4]), int(r[4])]
                for d, r in self.days.items()
            },
        }

    @classmethod
    def load(cls, raw: Any, routers: Iterable[str] = ()) -> InternetLog:
        """Restore; an unreadable part never becomes "online"."""
        log = cls()
        if not isinstance(raw, Mapping):
            return log
        since, last = _num(raw.get("since")), _num(raw.get("last_at"))
        if since is None or last is None or last < since:
            return log
        log.since, log.last_at = since, last
        log.ever_ok = raw.get("ever_ok") is True
        log.online = raw.get("online") is True
        log.bad_since = _num(raw.get("bad_since"))
        rows = raw.get("spans")
        lost = not isinstance(rows, list)
        for row in rows if isinstance(rows, list) else []:
            span = _span(row)
            if span is None:
                lost = True
                log.spans.clear()
                continue
            if lost:
                # What a lost row said is unknown: record from behind it.
                log.since, lost = max(since, span.start), False
            log.spans.append(span)
        if lost:
            log.since = last
        current = raw.get("current")
        if isinstance(current, list) and len(current) == 2:
            begin = _num(current[0])
            if begin is not None and begin <= last and current[1] in STATE_OF:
                log.current = Span(begin, last, current[1])
        days = raw.get("days")
        for day, row in days.items() if isinstance(days, Mapping) else ():
            if not isinstance(row, list) or len(row) != 5 or not isinstance(day, str):
                continue
            values = [v for v in map(_num, row) if v is not None and v >= 0]
            if len(values) == 5:
                log.days[day] = values
        known = set(routers)
        stored = raw.get("gateways")
        for router in stored if isinstance(stored, list) else []:
            if router in known:
                # Not heard of since the start: counts as silent until it answers.
                log.gateways[router] = Gateway(
                    at=last, ok=False, fails=2, fail_since=last
                )
        return log


def _span(row: Any) -> Span | None:
    parts = row.split("|") if isinstance(row, str) else []
    if len(parts) != 3 or parts[2] not in STATE_OF:
        return None
    try:
        start, end = float(parts[0]), float(parts[1])
    except ValueError:
        return None
    if not (math.isfinite(start) and math.isfinite(end)) or end < start:
        return None
    return Span(start, end, parts[2])


def _chains(spans: list[Span]) -> list[list[Span]]:
    """Intervals that touch: no proof of internet in between, so one event."""
    chains: list[list[Span]] = []
    for span in spans:
        # 1 s: the store rounds
        if chains and span.start - chains[-1][-1].end <= 1:
            chains[-1].append(span)
        else:
            chains.append([span])
    return chains


def _outage(
    chain: list[Span], start: float, end: float, current: Span | None, live: bool
) -> dict[str, Any] | None:
    """The outage of one chain; None without offline time in the window."""
    offline = [s for s in chain if s.state == OFFLINE]
    seconds = sum(max(0.0, min(s.end, end) - max(s.start, start)) for s in offline)
    if seconds <= 0:
        return None
    first, last = offline[0], offline[-1]
    ongoing = (
        live
        and current is not None
        and current.state == OFFLINE
        and last.start == current.start
    )
    return {
        "start": first.start,
        "end": None if ongoing else last.end,
        "offline_s": round(seconds),
        "cause": "wan" if any(s.code == "wan" for s in offline) else "no_answer",
        "ongoing": ongoing,
        # Before or after it nobody measured: it may have been longer.
        "start_unknown": chain[0] is not first,
        "end_unknown": not ongoing and chain[-1] is not last,
    }
