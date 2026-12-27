"""Client Stability: battery devices that only wake on an event.

A door/window sensor connects for a few seconds per event and is away the
rest of the day. Before, its disconnects were counted per 24 *online* hours:
a handful of planned sleeps in a few online minutes gave a disconnect rate in
the thousands and the class "unstable", even when marked sleepy by hand.

Now (``client_analysis.detect_sleep``):

* a client with short sessions, little online time, no error disconnects and
  router-log evidence that it leaves on its own (inactivity / leave) counts
  as sleeping automatically (``ScoreResult.sleep == "auto"``);
* for sleeping clients (auto or marked by hand) rates are per 24 *observed*
  hours and inactivity costs nothing; error disconnects and failed logins
  stay per 24 *online* hours, so real drops stay visible.

All numbers are made up, shaped like a real event sensor.
"""

from __future__ import annotations

import pytest

from custom_components.openwrt_router.client_analysis import (
    CLASS_UNKNOWN,
    PART_D,
    WindowStats,
    detect_sleep,
    make_settings,
    score_window,
)
from custom_components.openwrt_router.client_history import Bucket

DAY = 86400.0


def sensor_bucket(**kw: int) -> Bucket:
    """One day of an event sensor: 11 wakes seen in ~15 online minutes, 7 classed inactivity."""
    base = {
        "observed_s": 82000,
        "online_s": 900,
        "sessions": 11,
        "associations": 11,
        "dc_inactivity": 7,
        "dc_unknown": 4,
        "rssi_n": 12,
        "rssi_sum": -45 * 12,
        "rssi_min": -47,
        "rssi_max": -44,
        "sess_lt5m": 11,
        "session_s_sum": 900,
    }
    base.update(kw)
    return Bucket(**base)


def window(bucket: Bucket, **kw) -> WindowStats:
    values = {
        "window_s": DAY,
        "bucket": bucket,
        "session_hist": (
            bucket.sess_lt5m,
            bucket.sess_lt15m,
            bucket.sess_lt30m,
            bucket.sess_lt1h,
            bucket.sess_lt2h,
            bucket.sess_lt4h,
            bucket.sess_lt6h,
            bucket.sess_lt12h,
            bucket.sess_lt24h,
        ),
        "log_coverage": 0.24,
        "patterns": 0,
        "data_days": 10,
    }
    values.update(kw)
    return WindowStats(**values)


def test_event_sensor_is_detected_as_sleeping() -> None:
    stats = window(sensor_bucket())
    assert detect_sleep(stats) is True
    result = score_window(stats)
    assert result.sleep == "auto"
    # 4 unknown x 0.75 per observed day (~3.2) -> D ~= 45 instead of 0;
    # the 7 inactivity sleeps cost nothing
    assert result.parts[PART_D].metric == pytest.approx(4 * 0.75 * DAY / 82000)
    assert result.parts[PART_D].value == pytest.approx(45, abs=1)
    assert result.cls not in {"unstable", "critical", CLASS_UNKNOWN}


def test_without_log_evidence_the_rate_stays_per_online_time() -> None:
    """No inactivity/leave in the log: not sleeping, rate per online time."""
    stats = window(sensor_bucket(dc_inactivity=0, dc_leave=0))
    assert detect_sleep(stats) is False  # no log evidence -> not sleeping
    result = score_window(stats)
    assert result.sleep is None
    assert result.parts[PART_D].value == pytest.approx(0, abs=0.1)


def test_error_disconnects_block_auto_detection() -> None:
    stats = window(sensor_bucket(dc_error=2))
    assert detect_sleep(stats) is False
    assert score_window(stats).sleep is None


def test_mostly_online_client_is_not_sleeping() -> None:
    stats = window(sensor_bucket(online_s=50000, session_s_sum=50000))
    assert detect_sleep(stats) is False


def test_long_sessions_are_not_sleeping() -> None:
    stats = window(sensor_bucket(sess_lt5m=0, sess_lt2h=11, online_s=8000))
    assert detect_sleep(stats) is False


def test_too_few_sessions_or_too_little_observation() -> None:
    assert detect_sleep(window(sensor_bucket(sess_lt5m=2, sessions=2))) is False
    short = sensor_bucket(observed_s=3600)
    assert detect_sleep(window(short, window_s=3600.0)) is False


def test_unknown_disconnects_must_not_outweigh_log_evidence() -> None:
    stats = window(sensor_bucket(dc_inactivity=2, dc_unknown=9))
    assert detect_sleep(stats) is False


def test_manual_sleepy_uses_observed_time_and_is_reported() -> None:
    stats = window(sensor_bucket(dc_inactivity=0, dc_unknown=4))
    manual = score_window(stats, make_settings(sleepy=True))
    assert manual.sleep == "manual"
    assert manual.parts[PART_D].metric == pytest.approx(4 * 0.75 * DAY / 82000)


def test_real_drops_still_count_for_a_sleeping_client() -> None:
    """Error disconnects stay per online time, even for a marked sleeper."""
    quiet = score_window(window(sensor_bucket()), make_settings(sleepy=True))
    drops = score_window(window(sensor_bucket(dc_error=6)), make_settings(sleepy=True))
    assert drops.parts[PART_D].value < quiet.parts[PART_D].value
    assert drops.parts[PART_D].metric == pytest.approx(
        6 * 1.0 * DAY / 900 + 4 * 0.75 * DAY / 82000
    )
    assert drops.parts[PART_D].value == pytest.approx(0, abs=0.1)


def test_auth_failures_stay_per_online_time_for_a_sleeper() -> None:
    stats = window(sensor_bucket(auth_fail=2), log_coverage=1.0)
    result = score_window(stats, make_settings(sleepy=True))
    assert result.parts["auth"].metric == pytest.approx(2 * DAY / 900)


def test_fading_always_on_device_with_weak_signal_is_not_excused() -> None:
    """Review P1: a device at the edge of range also shows 'inactivity'."""
    weak = sensor_bucket(
        sess_lt5m=20,
        sessions=20,
        dc_inactivity=20,
        dc_unknown=0,
        online_s=4000,
        rssi_n=200,
        rssi_sum=-82 * 200,
        rssi_min=-88,
        rssi_max=-78,
        weak_s=3500,
    )
    assert detect_sleep(window(weak)) is False
    assert score_window(window(weak)).cls in {"unstable", "critical"}


def test_weak_share_alone_blocks_auto_detection() -> None:
    mostly_weak = sensor_bucket(weak_s=500)  # 500 of 900 online seconds weak
    assert detect_sleep(window(mostly_weak)) is False


def test_without_signal_samples_no_auto_detection() -> None:
    assert detect_sleep(window(sensor_bucket(rssi_n=0, rssi_sum=0))) is False


def test_always_on_client_unchanged_when_marked_sleepy() -> None:
    """online == observed: per-observed and per-online rates are the same."""
    bucket = Bucket(
        observed_s=86400,
        online_s=86400,
        dc_error=1,
        rssi_n=100,
        rssi_sum=-6000,
        rssi_min=-61,
        rssi_max=-59,
    )
    stats = window(bucket, ongoing_h=24.0, log_coverage=1.0)
    plain = score_window(stats)
    sleepy = score_window(stats, make_settings(sleepy=True))
    assert plain.sleep is None
    assert plain.parts[PART_D].metric == sleepy.parts[PART_D].metric


def test_a_sleeping_client_stays_in_the_class_next_to_a_threshold() -> None:
    """Hysteresis: 10 % online to get in, 13 % to get out."""
    between = window(sensor_bucket(online_s=9000, session_s_sum=9000))
    assert detect_sleep(between) is False
    assert detect_sleep(between, was_asleep=True) is True
    beyond = window(sensor_bucket(online_s=11000, session_s_sum=11000))
    assert detect_sleep(beyond, was_asleep=True) is False
    # what is no matter of a threshold still ends it at once
    dropped = window(sensor_bucket(online_s=9000, dc_error=1))
    assert detect_sleep(dropped, was_asleep=True) is False
