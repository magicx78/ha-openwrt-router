"""Network diagnostics: tests from the router itself (setting ``router_tests``).

Default off. On: after a poll of a router its own next hop (the main router
for an access point, the modem or provider for the main router) is pinged
from that router, three packets, at most once per ``router_test_interval_s``.
So an access point gets latency, jitter, loss and a real score, not only the
passive facts of the poll.

Small on purpose:

* No timer: a test follows the poll of its router, so it runs on fresh data
  and the routers take turns (one test at a time in the whole fleet).
* One fixed command (``api.async_diag_router_ping``), the address comes from
  the router's own default route. Nothing is installed, written or left
  running on the router, and no right is added there.
* A router is left alone, with a reason, while its poll failed, it is busy,
  short of memory or has just restarted.
* No answer at all is asked once more after :data:`RETRY_SECONDS`.

A next hop that never answered may simply not answer pings (many providers).
That is ``silent``, never loss: samples are only recorded once this next hop
has answered. The address itself stays in memory and is never put out.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from .api import DIAG_PING_COUNT, DiagRouterPing, diag_ping_address
from .const import DIAG_ROUTER_TEST_MIN_FREE_BYTES
from .diag_core import point_for, series_key
from .diag_model import (
    AddressFamily,
    ProbeKind,
    ProbeOutcome,
    ProbeResult,
    Stage,
)
from .diag_stats import LatencySummary, Sample, SeriesKey

_LOGGER = logging.getLogger(__name__)

TARGET_ID: Final = "next_hop"
# requests and replies of one test without a repeat
PACKETS_PER_TEST: Final = 2 * DIAG_PING_COUNT
RETRY_SECONDS: Final = 10.0
# Hard limit of one test including the repeat.
TEST_TIMEOUT_SECONDS: Final = 60.0
# A poll comes every 60 to 300 s; a test this much early is on time.
DUE_SLACK_SECONDS: Final = 30.0
# A result older than this many intervals is no longer the present state.
FRESH_INTERVALS: Final = 3

STATE_WAITING: Final = "waiting"
STATE_MEASURED: Final = "measured"
STATE_SILENT: Final = "silent"
STATE_SKIPPED: Final = "skipped"

SKIP_POLL_FAILED: Final = "poll_failed"
SKIP_BUSY: Final = "router_busy"
SKIP_LOW_MEMORY: Final = "low_memory"
SKIP_SETTLING: Final = "settling"
SKIP_NO_NEXT_HOP: Final = "no_next_hop"

LINK_NETWORK: Final = "network"  # to the next router of the own network
LINK_PROVIDER: Final = "provider"  # to the modem or provider

VERDICT_GOOD: Final = "good"
VERDICT_LOSSY: Final = "lossy"
VERDICT_SLOW: Final = "slow"
VERDICT_DOWN: Final = "down"
VERDICT_SILENT: Final = "silent"
VERDICT_WAITING: Final = "waiting"
VERDICT_UNKNOWN: Final = "unknown"

# From here on people notice it: loss in percent (and at least three lost
# packets, one bad moment is no fault), a round trip inside the home and one
# to the provider, and swings.
LOSS_PCT: Final = 2.0
LOSS_MIN_PACKETS: Final = 3
SLOW_MS: Final[Mapping[str, float]] = {LINK_NETWORK: 30.0, LINK_PROVIDER: 100.0}
JITTER_MS: Final = 30.0

Ping = Callable[[Any, str], Awaitable[DiagRouterPing]]


def router_test_key(router_id: str) -> SeriesKey:
    """History series of a router's own tests."""
    return series_key(router_id, TARGET_ID, ProbeKind.ICMP.value, AddressFamily.IPV4)


def next_hop_of(data: Any) -> str | None:
    """The router's IPv4 next hop from its last poll."""
    wan = getattr(data, "wan_status", None)
    facts = wan.get("diag_facts") if isinstance(wan, Mapping) else None
    hop = facts.get("ipv4_gateway") if isinstance(facts, Mapping) else None
    return diag_ping_address(hop.get("address")) if isinstance(hop, Mapping) else None


def link_of(data: Any) -> str:
    """What the next hop is: the own network, or the way out of it."""
    wan = getattr(data, "wan_status", None)
    if (
        isinstance(wan, Mapping)
        and wan.get("wan_found") is True
        and wan.get("connected") is True
        and wan.get("default_route") is not False
    ):
        return LINK_PROVIDER
    return LINK_NETWORK


def skip_reason(coordinator: Any, data: Any, *, settling: bool) -> str | None:
    """Why this router is left alone now (None: it may be tested)."""
    if getattr(coordinator, "last_update_success", True) is False:
        return SKIP_POLL_FAILED
    if settling:
        return SKIP_SETTLING
    if getattr(coordinator, "_throttled", False) is True:
        return SKIP_BUSY
    memory = getattr(data, "memory", None)
    free = memory.get("available") if isinstance(memory, Mapping) else None
    if isinstance(free, bool) or not isinstance(free, int):
        # old kernels report no "available": the free part is the safe value
        free = memory.get("free") if isinstance(memory, Mapping) else None
    if not isinstance(free, int) or free < DIAG_ROUTER_TEST_MIN_FREE_BYTES:
        return SKIP_LOW_MEMORY
    return None if next_hop_of(data) else SKIP_NO_NEXT_HOP


def link_verdict(
    *,
    state: str,
    link: str,
    down: bool,
    day: LatencySummary | None,
) -> str:
    """One word for people: how good is the way to the next hop?"""
    if state == STATE_SILENT:
        return VERDICT_SILENT
    if state == STATE_WAITING:
        return VERDICT_WAITING
    if state != STATE_MEASURED:
        return VERDICT_UNKNOWN
    if down:
        return VERDICT_DOWN
    if day is None or not day.answered:
        return VERDICT_WAITING
    if (day.loss_pct or 0.0) >= LOSS_PCT and day.lost >= LOSS_MIN_PACKETS:
        return VERDICT_LOSSY
    if (day.mean_ms or 0.0) >= SLOW_MS[link] or (day.jitter_ms or 0.0) >= JITTER_MS:
        return VERDICT_SLOW
    return VERDICT_GOOD


@dataclass
class RouterTest:
    """What is known about one router's tests (memory only)."""

    tried_at: float | None = None
    state: str = STATE_WAITING
    reason: str | None = None
    link: str = LINK_NETWORK
    # last real measurement: time, packets sent, answers
    measured_at: float | None = None
    sent: int = 0
    received: int = 0
    rtt_ms: float | None = None
    # this next hop has never answered: it may just not answer pings
    silent: bool = False
    # the next hop that has answered before (never put out)
    answered_hop: str | None = None

    @property
    def down(self) -> bool:
        """The last measurement got no answer from a hop that used to."""
        return self.sent > 0 and self.received == 0


class RouterTests:
    """Runs and remembers the tests; the module decides when it is on."""

    def __init__(self, ping: Ping, clock: Callable[[], float]) -> None:
        """Nothing runs until :meth:`start` is called for a router."""
        self.ping = ping
        self.clock = clock
        self.sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep
        self.routers: dict[str, RouterTest] = {}
        self.running: dict[str, asyncio.Task[None]] = {}
        self.tests = 0
        self.packets = 0
        self._lock = asyncio.Lock()

    def due(self, rid: str, now: float, interval: float) -> bool:
        """Is it this router's turn (none running, interval over)?"""
        if rid in self.running:
            return False
        test = self.routers.get(rid)
        if test is None or test.tried_at is None or now < test.tried_at:
            return True
        return now - test.tried_at >= interval - DUE_SLACK_SECONDS

    def skip(self, rid: str, reason: str) -> None:
        """Left alone; asked again on the next poll."""
        test = self.routers.setdefault(rid, RouterTest())
        test.state, test.reason = STATE_SKIPPED, reason

    def stop(self) -> None:
        """Cancel what runs and forget the present state (history stays)."""
        for task in list(self.running.values()):
            task.cancel()
        self.running.clear()
        self.routers.clear()

    def forget(self, rid: str) -> None:
        """A router is gone."""
        task = self.running.pop(rid, None)
        if task is not None:
            task.cancel()
        self.routers.pop(rid, None)

    async def async_test(
        self, rid: str, api: Any, data: Any, *, known: bool
    ) -> list[Sample]:
        """One test of one router; the samples to record (maybe none).

        ``known``: this router's next hop answered before a restart of Home
        Assistant (its series exists), so silence counts from the start.
        """
        hop = next_hop_of(data)
        test = self.routers.setdefault(rid, RouterTest())
        test.tried_at = self.clock()
        if hop is None:
            self.skip(rid, SKIP_NO_NEXT_HOP)
            return []
        samples: list[Sample] = []
        async with self._lock:
            for attempt in (1, 2):
                started = self.clock()
                test.tried_at = started
                result = await self.ping(api, hop)
                if result.reason is not None:
                    self.skip(rid, result.reason)
                    return []
                self.tests += 1
                self.packets += result.sent + len(result.rtts_ms)
                samples += [
                    Sample.answered(started + n, rtt)
                    for n, rtt in enumerate(result.rtts_ms)
                ]
                samples += [
                    Sample.lost(started + n)
                    for n in range(len(result.rtts_ms), result.sent)
                ]
                if result.rtts_ms or attempt == 2:
                    break
                await self.sleep(RETRY_SECONDS)
        answered = bool(result.rtts_ms)
        if answered:
            test.answered_hop = hop
        heard = test.answered_hop == hop or (test.answered_hop is None and known)
        test.link = link_of(data)
        test.reason = None
        test.silent = not heard
        test.state = STATE_MEASURED if heard else STATE_SILENT
        test.measured_at = started
        test.sent = result.sent
        test.received = len(result.rtts_ms)
        test.rtt_ms = (
            round(sum(result.rtts_ms) / len(result.rtts_ms), 2) if answered else None
        )
        return samples if heard else []

    def fresh(self, rid: str, now: float, interval: float) -> RouterTest | None:
        """The last measurement while it still describes the present."""
        test = self.routers.get(rid)
        if (
            test is None
            or test.silent
            or test.measured_at is None
            or not test.sent
            or not -DUE_SLACK_SECONDS
            <= now - test.measured_at
            <= FRESH_INTERVALS * interval
        ):
            return None
        return test

    def probes(self, rid: str, now: float, interval: float) -> tuple[ProbeResult, ...]:
        """The last test as evidence for the router's gateway stage."""
        test = self.fresh(rid, now, interval)
        if test is None or test.measured_at is None:
            return ()
        return (
            ProbeResult(
                point=point_for(rid),
                target_id=TARGET_ID,
                kind=ProbeKind.ICMP,
                stage=Stage.GATEWAY,
                family=AddressFamily.IPV4,
                outcome=ProbeOutcome.OK if test.received else ProbeOutcome.TIMEOUT,
                timestamp=test.measured_at,
                rtt_ms=test.rtt_ms,
                sent=test.sent,
                received=test.received,
            ),
        )
