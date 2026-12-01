"""Storm detection per port (``switch_storm``, 1.55.0 package W2).

Synthetic series of (broadcast, multicast) rates per window; no network,
no Home Assistant.
"""

from __future__ import annotations

import pytest

from custom_components.openwrt_router.switch_storm import (
    BASELINE_MIN_WINDOWS,
    BROADCAST,
    MULTICAST,
    StormDetector,
    off_threshold,
    on_threshold,
)

QUIET = (2.0, 5.0)
STORM = (50_000.0, 10.0)


def feed(
    det: StormDetector,
    series: list[tuple[float | None, float | None]],
    *,
    window: float | None = 30.0,
    index: int = 3,
) -> list[tuple[int, bool]]:
    """Feed the windows; return (window number, started) of every change."""
    changes: list[tuple[int, bool]] = []
    for n, (bcast, mcast) in enumerate(series):
        change = det.update(
            index, {BROADCAST: bcast, MULTICAST: mcast}, window, wall=f"t{n}"
        )
        if change is not None:
            changes.append((n, change.started))
    return changes


def active(det: StormDetector, index: int = 3) -> bool | None:
    return det.state(index)["active"]


def test_quiet_port_is_false_after_one_known_window() -> None:
    det = StormDetector()
    assert active(det) is None
    assert det.state(3)["thresholds"] == {BROADCAST: 1000.0, MULTICAST: 5000.0}
    assert feed(det, [QUIET]) == []
    assert active(det) is False
    assert det.state(3) == {
        "active": False,
        "kinds": [],
        "since": None,
        "peak_pps": None,
        "thresholds": {BROADCAST: 1000.0, MULTICAST: 5000.0},
    }


def test_step_up_needs_60_seconds_then_holds_180() -> None:
    det = StormDetector()
    changes = feed(det, [QUIET, STORM])
    assert changes == [] and active(det) is False  # 30 s are not enough
    changes = feed(det, [STORM])
    assert changes == [(0, True)]
    state = det.state(3)
    assert state["active"] is True
    assert state["kinds"] == [BROADCAST]
    # the time of the first on window ("t1" of the first feed), not of the
    # window that decided it
    assert state["since"] == "t1"
    assert state["peak_pps"] == 50_000.0
    feed(det, [(80_000.0, 10.0)])
    assert det.state(3)["peak_pps"] == 80_000.0
    # Calm for 150 s: still active; the 6th calm window (180 s) ends it.
    assert feed(det, [QUIET] * 5) == []
    assert active(det) is True
    assert feed(det, [QUIET]) == [(0, False)]
    assert det.state(3)["active"] is False
    assert det.state(3)["kinds"] == [] and det.state(3)["peak_pps"] is None


def test_single_spike_does_not_alert() -> None:
    det = StormDetector()
    assert feed(det, [QUIET, STORM, QUIET, STORM, QUIET]) == []
    assert active(det) is False


def test_long_window_alone_is_enough() -> None:
    det = StormDetector()
    assert feed(det, [STORM], window=300.0) == [(0, True)]
    # and one 300 s calm window ends it
    assert feed(det, [QUIET], window=300.0) == [(0, False)]


def test_window_slack_of_five_seconds() -> None:
    det = StormDetector()
    assert feed(det, [STORM, STORM], window=27.6) == [(1, True)]
    det = StormDetector()
    assert feed(det, [STORM, STORM], window=27.4) == []


def test_flapping_loop_detection_pattern_stays_on() -> None:
    """LD blocks for 90 s, frees the port, the loop comes back: no flapping."""
    det = StormDetector()
    pattern = [STORM, STORM, QUIET, QUIET, QUIET] * 6
    changes = feed(det, pattern)
    assert changes == [(1, True)]
    assert active(det) is True


def test_between_thresholds_breaks_the_off_streak() -> None:
    det = StormDetector()
    feed(det, [STORM, STORM])
    middle = (700.0, 5.0)  # below on (1000), above off (500)
    assert feed(det, [QUIET] * 5 + [middle] + [QUIET] * 5) == []
    assert active(det) is True
    assert feed(det, [QUIET]) == [(0, False)]


def test_multicast_storm_and_both_kinds() -> None:
    det = StormDetector()
    assert feed(det, [(2.0, 6000.0)] * 2) == [(1, True)]
    assert det.state(3)["kinds"] == [MULTICAST]
    feed(det, [(5000.0, 6000.0)])
    assert det.state(3)["kinds"] == [BROADCAST, MULTICAST]
    # IPTV-like multicast below 5000/s never alerts without a baseline
    det = StormDetector()
    assert feed(det, [(2.0, 3000.0)] * 20) == []


def test_unknown_rate_holds_two_windows_then_none() -> None:
    det = StormDetector()
    feed(det, [STORM, STORM])
    assert feed(det, [(None, 10.0), (None, None)]) == []
    assert active(det) is True
    feed(det, [(None, None)])
    assert active(det) is None
    assert det.state(3)["kinds"] == [] and det.state(3)["since"] is None
    # Known again: quiet -> False at once, no "ended" change from None
    assert feed(det, [QUIET]) == []
    assert active(det) is False


def test_unknown_window_length_counts_as_unknown() -> None:
    det = StormDetector()
    feed(det, [QUIET])
    for window in (None, 0.0, -1.0, float("nan")):
        det.update(3, {BROADCAST: 1.0, MULTICAST: 1.0}, window, wall=None)
    assert active(det) is None


def test_unknown_breaks_the_on_streak() -> None:
    det = StormDetector()
    assert feed(det, [STORM, (None, None), STORM]) == []
    assert active(det) is None  # on, but only 30 s in a row: not decided


def test_invalidate_makes_unknown_and_keeps_baseline() -> None:
    det = StormDetector()
    feed(det, [(10.0, 50.0)] * BASELINE_MIN_WINDOWS)
    before = det.state(3)["thresholds"]
    assert before[BROADCAST] == 200.0  # 20 x 10 = 200 = floor
    feed(det, [STORM, STORM])
    det.invalidate()
    assert active(det) is None
    assert det.state(3)["thresholds"] == before
    # after a restart a storm needs its full 60 s again
    assert feed(det, [STORM]) == []
    assert active(det) is None
    assert feed(det, [STORM]) == [(0, True)]


def test_storm_through_a_restart_never_reads_as_over() -> None:
    """Review 1: on -> invalidate -> two storm windows: never False."""
    det = StormDetector()
    assert feed(det, [STORM, STORM]) == [(1, True)]
    det.invalidate()
    seen = []
    for _ in range(2):
        feed(det, [STORM])
        seen.append(active(det))
    assert seen == [None, True]  # unknown, then decided again; never False
    det.invalidate()
    assert not det.undecided(3)  # unknown, no on streak
    feed(det, [STORM])
    assert det.undecided(3) and not det.undecided(99)
    # the same with unknown windows instead of invalidate()
    det = StormDetector()
    feed(det, [STORM, STORM])
    feed(det, [(None, None)] * 3)
    assert active(det) is None
    assert feed(det, [STORM]) == [] and active(det) is None
    assert feed(det, [STORM]) == [(0, True)]


def test_from_unknown_a_calm_or_middle_window_is_false() -> None:
    for window in (QUIET, (700.0, 5.0)):
        det = StormDetector()
        assert feed(det, [window]) == []
        assert active(det) is False


def test_relative_rule_on_a_quiet_port() -> None:
    det = StormDetector()
    feed(det, [(3.0, 10.0)] * (BASELINE_MIN_WINDOWS - 1))
    # baseline not reliable yet: 400/s is below the absolute 1000/s
    assert feed(det, [(400.0, 10.0)] * 2) == []
    det = StormDetector()
    feed(det, [(3.0, 10.0)] * BASELINE_MIN_WINDOWS)
    # 20 x 3 = 60 < floor 200 -> on at >= 200/s
    assert det.state(3)["thresholds"][BROADCAST] == 200.0
    assert feed(det, [(199.0, 10.0)] * 3) == []
    assert feed(det, [(400.0, 10.0)] * 2) == [(1, True)]
    # off threshold: min(500, max(5 x 3, 100)) = 100
    assert feed(det, [(150.0, 10.0)] * 6) == []
    assert feed(det, [(90.0, 10.0)] * 6) == [(5, False)]


def test_relative_rule_on_a_busy_uplink() -> None:
    det = StormDetector()
    feed(det, [(30.0, 100.0)] * BASELINE_MIN_WINDOWS)
    th = det.state(3)["thresholds"]
    assert th[BROADCAST] == pytest.approx(600.0)  # 20 x 30
    assert th[MULTICAST] == pytest.approx(2000.0)  # 20 x 100
    assert feed(det, [(650.0, 100.0)] * 2) == [(1, True)]


def test_storm_windows_do_not_feed_the_baseline() -> None:
    det = StormDetector()
    feed(det, [(5.0, 5.0)] * BASELINE_MIN_WINDOWS)
    th = det.state(3)["thresholds"]
    feed(det, [STORM] * 20 + [QUIET] * 6)
    # the spike windows and the hysteresis windows are not in the average
    assert det.state(3)["thresholds"][BROADCAST] == pytest.approx(th[BROADCAST])


def test_thresholds_helpers() -> None:
    assert on_threshold(BROADCAST, None, reliable=False) == 1000.0
    assert on_threshold(BROADCAST, 100.0, reliable=True) == 1000.0  # min(abs, 2000)
    assert on_threshold(MULTICAST, 10.0, reliable=True) == 1000.0  # floor
    assert off_threshold(BROADCAST, None, reliable=False) == 500.0
    assert off_threshold(BROADCAST, 0.0, reliable=True) == 100.0  # floor / 2
    assert off_threshold(MULTICAST, 300.0, reliable=True) == 1500.0


def test_bad_rates_are_unknown_and_never_raise() -> None:
    det = StormDetector()
    feed(det, [QUIET])
    for bad in ("1000", -5.0, float("inf"), True, None, object()):
        det.update(3, {BROADCAST: bad, MULTICAST: 1.0}, 30.0, wall=None)
    assert active(det) is None


def test_ports_are_independent_and_forget() -> None:
    det = StormDetector()
    feed(det, [STORM, STORM], index=1)
    feed(det, [QUIET, QUIET], index=2)
    assert active(det, 1) is True and active(det, 2) is False
    det.forget({1})
    assert active(det, 1) is None and active(det, 2) is False
