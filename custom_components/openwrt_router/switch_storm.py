"""Broadcast/multicast storm detection per switch port (pure, no HA, no network).

Input per counter poll and port: the in-broadcast and in-multicast packet
rates (packets/s, already an average over the whole poll window) and the
window length in seconds. The state lives in memory only (deliberately not
kept across a restart of Home Assistant).

Rules (contract 7.11 of ``docs/plans/2026-11-30-managed-switch.md``; owner
decision F2: fixed in code, no options):

- A kind is "on" when ``rate >= absolute``, or when the baseline is reliable
  and ``rate >= 20 x baseline`` and ``rate >= floor``.
  Broadcast: absolute 1000/s, floor 200/s. Multicast: absolute 5000/s,
  floor 1000/s.
- A port becomes active after consecutive windows with any kind on that
  cover together at least 60 s (5 s slack for the window length).
- It becomes inactive after consecutive windows in which every kind stayed
  below its off threshold, ``min(absolute / 2, max(5 x baseline, floor / 2))``
  (just ``absolute / 2`` without a reliable baseline), covering together at
  least 180 s. A window that is neither on nor below the off threshold
  breaks both streaks. The long off time bridges the "loopback detection
  blocks, frees the port after 3 x 30 s, the loop comes back" pattern.
- Baseline per kind: exponential average with a time constant of 1 h over
  windows without a storm (not active, no kind on) and with a known rate;
  reliable after 10 such windows.
- A window with an unknown rate (either kind, or no window length) keeps
  the state for two windows; the third makes it ``None``.
- From ``None`` (start-up, after ``invalidate()`` or unknown rates) a calm
  or in-between window makes the state ``False``; an "on" window keeps it
  ``None`` until the on streak decides (``True`` after 60 s).
- ``invalidate()`` (switch restarted or unreachable) makes every state
  ``None`` and drops the streaks; the baselines stay.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Final

_LOGGER = logging.getLogger(__name__)

BROADCAST: Final = "broadcast"
MULTICAST: Final = "multicast"
STORM_KINDS: Final = (BROADCAST, MULTICAST)


@dataclass(frozen=True, slots=True)
class Threshold:
    """Absolute on threshold and floor of the relative rule (packets/s)."""

    absolute: float
    floor: float


THRESHOLDS: Final[dict[str, Threshold]] = {
    BROADCAST: Threshold(absolute=1000.0, floor=200.0),
    MULTICAST: Threshold(absolute=5000.0, floor=1000.0),
}
RELATIVE_FACTOR: Final = 20.0
OFF_BASELINE_FACTOR: Final = 5.0
MIN_ON_S: Final = 60.0
MIN_OFF_S: Final = 180.0
WINDOW_SLACK_S: Final = 5.0
BASELINE_TAU_S: Final = 3600.0
BASELINE_MIN_WINDOWS: Final = 10
UNKNOWN_HOLD_WINDOWS: Final = 2


@dataclass(slots=True)
class _Baseline:
    value: float | None = None
    windows: int = 0

    @property
    def reliable(self) -> bool:
        return self.value is not None and self.windows >= BASELINE_MIN_WINDOWS

    def add(self, rate: float, window_s: float) -> None:
        if self.value is None:
            self.value = rate
        else:
            alpha = 1.0 - math.exp(-window_s / BASELINE_TAU_S)
            self.value += alpha * (rate - self.value)
        self.windows += 1


@dataclass(slots=True)
class _PortState:
    active: bool | None = None
    since: str | None = None
    kinds: set[str] = field(default_factory=set)
    peak: float | None = None
    on_s: float = 0.0
    on_since: str | None = None
    off_s: float = 0.0
    unknown: int = 0
    last_rates: dict[str, float | None] = field(default_factory=dict)
    baselines: dict[str, _Baseline] = field(
        default_factory=lambda: {kind: _Baseline() for kind in STORM_KINDS}
    )


@dataclass(frozen=True, slots=True)
class StormChange:
    """A port's storm state went from not active to active or back.

    ``started`` is True for a new storm, False for its end. ``rates`` are the
    rates of the window that decided it, ``thresholds`` the on thresholds
    in force then.
    """

    if_index: int
    started: bool
    kinds: tuple[str, ...]
    rates: dict[str, float | None]
    thresholds: dict[str, float]


def on_threshold(kind: str, baseline: float | None, reliable: bool) -> float:
    """The lowest rate that counts as "on" for ``kind``."""
    limit = THRESHOLDS[kind]
    if not reliable or baseline is None:
        return limit.absolute
    return min(limit.absolute, max(RELATIVE_FACTOR * baseline, limit.floor))


def off_threshold(kind: str, baseline: float | None, reliable: bool) -> float:
    """A rate below this counts as "calm" for ``kind``."""
    limit = THRESHOLDS[kind]
    if not reliable or baseline is None:
        return limit.absolute / 2
    return min(limit.absolute / 2, max(OFF_BASELINE_FACTOR * baseline, limit.floor / 2))


def _rate(value: Any) -> float | None:
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        return None
    return float(value)


class StormDetector:
    """Keeps the storm state of every port (see module doc)."""

    def __init__(self) -> None:
        self._ports: dict[int, _PortState] = {}

    def update(
        self,
        if_index: int,
        rates: Mapping[str, Any],
        window_s: Any,
        *,
        wall: str | None,
    ) -> StormChange | None:
        """Take one window of one port; return a change of its state, if any."""
        state = self._ports.setdefault(if_index, _PortState())
        window = _rate(window_s)
        values = {kind: _rate(rates.get(kind)) for kind in STORM_KINDS}
        state.last_rates = dict(values)
        if window is None or window <= 0 or any(v is None for v in values.values()):
            state.unknown += 1
            state.on_s = state.off_s = 0.0
            state.on_since = None
            if state.unknown > UNKNOWN_HOLD_WINDOWS and state.active is not None:
                self._clear(state)
            return None
        state.unknown = 0
        known: dict[str, float] = {k: v for k, v in values.items() if v is not None}
        reliable = {k: state.baselines[k].reliable for k in STORM_KINDS}
        base = {k: state.baselines[k].value for k in STORM_KINDS}
        on_kinds = [
            k for k in STORM_KINDS if known[k] >= on_threshold(k, base[k], reliable[k])
        ]
        calm = all(
            known[k] < off_threshold(k, base[k], reliable[k]) for k in STORM_KINDS
        )
        thresholds = {k: on_threshold(k, base[k], reliable[k]) for k in STORM_KINDS}
        change: StormChange | None = None

        if state.active is True:
            state.kinds.update(on_kinds)
            peak = max(known.values())
            state.peak = peak if state.peak is None else max(state.peak, peak)
            if calm:
                state.off_s += window
                if state.off_s + WINDOW_SLACK_S >= MIN_OFF_S:
                    change = StormChange(
                        if_index,
                        False,
                        tuple(sorted(state.kinds)),
                        dict(values),
                        thresholds,
                    )
                    state.active = False
                    state.since = None
                    state.kinds = set()
                    state.peak = None
                    state.off_s = 0.0
            else:
                state.off_s = 0.0
        elif on_kinds:
            if state.on_s == 0.0:
                state.on_since = wall
            state.on_s += window
            if state.on_s + WINDOW_SLACK_S >= MIN_ON_S:
                state.active = True
                state.since = state.on_since or wall
                state.kinds = set(on_kinds)
                state.peak = max(known[k] for k in on_kinds)
                state.on_s = 0.0
                state.on_since = None
                state.off_s = 0.0
                change = StormChange(
                    if_index, True, tuple(sorted(on_kinds)), dict(values), thresholds
                )
            # Otherwise an unknown state stays unknown: the on condition holds
            # but is not decided yet (a storm that ran on through a restart
            # must not read as "over" for a window and then start again).
        else:
            state.on_s = 0.0
            state.on_since = None
            state.active = False

        if state.active is False and not on_kinds and change is None:
            for kind in STORM_KINDS:
                state.baselines[kind].add(known[kind], window)
        if change is not None:
            _LOGGER.debug(
                "Storm on ifIndex %s %s: %s", if_index, change.started, change.rates
            )
        return change

    def invalidate(self) -> None:
        """The switch restarted or is unreachable: every state unknown."""
        for state in self._ports.values():
            self._clear(state)

    def forget(self, if_indexes: set[int]) -> None:
        """Drop ports that are gone (their baseline too)."""
        for index in if_indexes:
            self._ports.pop(index, None)

    def undecided(self, if_index: int) -> bool:
        """Unknown state with an on streak running (a storm may be going on)."""
        state = self._ports.get(if_index)
        return state is not None and state.active is None and state.on_s > 0.0

    def state(self, if_index: int) -> dict[str, Any]:
        """The ``storm`` dict of a port in the snapshot (contract 7.11)."""
        state = self._ports.get(if_index)
        if state is None:
            return {
                "active": None,
                "kinds": [],
                "since": None,
                "peak_pps": None,
                "thresholds": {
                    k: on_threshold(k, None, reliable=False) for k in STORM_KINDS
                },
            }
        return {
            "active": state.active,
            "kinds": sorted(state.kinds) if state.active else [],
            "since": state.since if state.active else None,
            "peak_pps": state.peak if state.active else None,
            "thresholds": {
                k: on_threshold(
                    k, state.baselines[k].value, state.baselines[k].reliable
                )
                for k in STORM_KINDS
            },
        }

    @staticmethod
    def _clear(state: _PortState) -> None:
        state.active = None
        state.since = None
        state.kinds = set()
        state.peak = None
        state.on_s = state.off_s = 0.0
        state.on_since = None
