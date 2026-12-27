"""Internet log: what counts as an outage, and what is only not known."""

from __future__ import annotations

import json

import pytest

from custom_components.openwrt_router.internet_log import (
    MAX_SPANS,
    RETENTION_S,
    InternetLog,
)

T0 = 1_800_000_000.0
VALID = 210.0
GW = "gw"


class Net:
    """One main router polled every minute, optionally one access point."""

    def __init__(self, log: InternetLog | None = None) -> None:
        self.log = log or InternetLog()

    def poll(self, at, ping=True, wan=True, uptime=1e6, bps=0.0, rate_from=0.0):
        self.log.gateway_ok(
            GW, T0 + at, wan_up=wan, uptime=uptime, down_bps=bps, rate_from=T0 + rate_from
        )
        self.log.sample(T0 + at, ping, VALID)

    def silent(self, at):
        assert self.log.gateway_failed(GW, T0 + at)
        self.log.sample(T0 + at, False, VALID)

    def ap(self, at, ping=True):
        self.log.sample(T0 + at, ping, VALID)

    def ok(self, first, last, step=60):
        for at in range(first, last + 1, step):
            self.poll(at)

    def report(self, since=-1e6, until=1e7, now=None):
        now = self.log.last_at if now is None else T0 + now
        return self.log.report(T0 + since, T0 + until, now)


def sums(r):
    return r["online_s"], r["offline_s"], r["router_s"], r["unmeasured_s"]


def test_all_fine_is_100_percent():
    net = Net()
    net.ok(0, 600)
    r = net.report()
    assert sums(r) == (600, 0, 0, 0)
    assert (r["availability_pct"], r["outage_count"], r["now"]) == (100.0, 0, "online")
    assert r["recording_since"] == r["from"] == T0


def test_nothing_recorded_claims_nothing():
    r = InternetLog().report(T0, T0 + 100, T0 + 100)
    assert sums(r) == (0, 0, 0, 0)
    assert r["availability_pct"] is None
    assert r["now"] == "unmeasured"


def test_one_miss_is_no_outage():
    net = Net()
    net.ok(0, 60)
    net.poll(120, ping=False)
    # not decided yet: the report ends before the miss
    assert net.report()["until"] == T0 + 120
    net.ok(180, 240)
    assert sums(net.report()) == (240, 0, 0, 0)


def test_two_misses_are_an_outage_from_the_first():
    net = Net()
    net.ok(0, 60)
    net.poll(120, ping=False)
    net.poll(180, ping=False)
    r = net.report()
    assert r["now"] == "offline"
    assert r["outages"][0]["ongoing"] and r["outages"][0]["end"] is None
    net.ok(240, 300)
    r = net.report()
    assert sums(r) == (180, 120, 0, 0)
    assert r["outages"] == [
        {
            "start": T0 + 120,
            "end": T0 + 240,
            "offline_s": 120,
            "cause": "no_answer",
            "ongoing": False,
            "start_unknown": False,
            "end_unknown": False,
        }
    ]
    assert (r["longest_s"], r["availability_pct"]) == (120, 60.0)


def test_misses_at_the_same_moment_are_one_miss():
    net = Net()
    net.ok(0, 60)
    net.poll(120, ping=False)
    net.ap(125, ping=False)
    net.ap(128)
    assert net.report()["offline_s"] == 0


def test_wan_down_needs_one_poll_and_names_the_cause():
    net = Net()
    net.ok(0, 60)
    net.poll(120, ping=False, wan=False)
    net.ap(128)
    r = net.report()
    assert (r["offline_s"], r["outages"][0]["cause"]) == (8, "wan")


def test_wan_down_but_answered_is_online():
    net = Net()
    for at in range(0, 301, 60):
        net.poll(at, wan=False)
    assert sums(net.report()) == (300, 0, 0, 0)


def test_wan_reported_later_names_the_whole_outage():
    net = Net()
    net.ok(0, 60)
    net.poll(120, ping=False)
    net.poll(180, ping=False)
    net.poll(240, ping=False, wan=False)
    net.ok(300, 300)
    r = net.report()
    assert [(o["cause"], o["offline_s"]) for o in r["outages"]] == [("wan", 180)]


def test_silent_main_router_is_no_outage():
    net = Net()
    net.ok(0, 60)
    net.silent(120)
    net.silent(180)
    assert net.report()["now"] == "router"
    net.ok(240, 300)
    r = net.report()
    assert sums(r) == (180, 0, 120, 0)
    assert (r["outage_count"], r["availability_pct"]) == (0, 100.0)
    assert r["others"][0]["code"] == "unreachable"


def test_access_points_wait_for_the_main_router():
    """Reboot of the router: access points miss first, it must not be booked
    on the provider before the main router was asked."""
    net = Net()
    net.ok(0, 60)
    net.ap(70, ping=False)
    net.ap(95, ping=False)
    assert net.report()["now"] == "online"
    net.silent(125)
    assert sums(net.report()) == (70, 0, 55, 0)


def test_unseen_reboot_counts_as_router():
    net = Net()
    net.ok(0, 60)
    net.ap(70, ping=False)
    net.poll(120, ping=False, wan=False, uptime=20)  # back, WAN not yet
    net.poll(180, ping=True, uptime=80)
    assert sums(net.report()) == (70, 0, 110, 0)


def test_internet_still_gone_long_after_the_reboot_is_an_outage():
    net = Net()
    net.ok(0, 60)
    net.silent(120)
    for at in range(180, 1201, 60):
        net.poll(at, ping=False, wan=False, uptime=at - 150)
    r = net.report()
    assert r["now"] == "offline"
    assert r["outages"][0]["start_unknown"] is True
    assert r["router_s"] == 780 - 120
    assert r["offline_s"] == 1200 - 780


def test_restart_during_an_outage_stays_one_outage():
    net = Net()
    net.ok(0, 60)
    net.poll(120, ping=False)
    net.poll(180, ping=False)
    net.silent(240)
    net.silent(300)
    for at in range(360, 1201, 60):
        net.poll(at, ping=False, uptime=at - 330)
    net.ok(1260, 1260)
    r = net.report()
    assert r["outage_count"] == 1
    out = r["outages"][0]
    assert (out["start"], out["end"]) == (T0 + 120, T0 + 1260)
    # the router's own time is not booked on the provider
    assert out["offline_s"] == 1140 - r["router_s"]
    assert r["router_s"] > 600


def test_one_lost_poll_does_not_split_an_outage():
    net = Net()
    net.ok(0, 60)
    for at in (120, 180):
        net.poll(at, ping=False)
    net.silent(240)
    net.poll(300, ping=False)
    net.ok(360, 360)
    assert sums(net.report()) == (120, 240, 0, 0)


def test_internet_running_without_the_silent_router_is_online():
    """A repeater with a WAN of its own is away for days: the internet of the
    house is measured by the others and its outages stay outages."""
    net = Net()
    net.ok(0, 60)
    for at in range(120, 601, 60):
        if net.log.gateway_failed(GW, T0 + at):
            net.ap(at, ping=False)
        net.ap(at + 5)
    assert net.report()["now"] == "online"
    net.ap(660, ping=False)
    net.ap(720, ping=False)
    r = net.report()
    assert (r["offline_s"], r["router_s"]) == (60, 0)


def test_gap_between_polls_is_not_measured():
    net = Net()
    net.ok(0, 60)
    net.ok(1000, 1060)
    r = net.report()
    assert sums(r) == (120, 0, 0, 940)
    assert r["availability_pct"] == 100.0
    assert r["others"] == [
        {"start": T0 + 60, "end": T0 + 1000, "state": "unmeasured", "code": "gap"}
    ]


def test_tail_without_measurement_is_not_online():
    net = Net()
    net.ok(0, 60)
    assert sums(net.report(now=100)) == (60, 0, 0, 0)
    r = net.report(now=5000)
    assert sums(r) == (60, 0, 0, 4940)
    assert r["now"] == "unmeasured"


@pytest.mark.parametrize("pause", [30, 5000])
def test_restart_of_home_assistant_is_never_online(pause):
    net = Net()
    net.ok(0, 60)
    raw = json.loads(json.dumps(net.log.dump()))
    net = Net(InternetLog.load(raw, [GW]))
    # still starting: nothing measured
    assert net.report(now=60 + pause)["unmeasured_s"] == pause
    net.ok(60 + pause, 120 + pause)
    r = net.report()
    assert sums(r) == (120, 0, 0, pause)
    assert r["others"][0]["code"] == "ha_off"


def test_outage_over_a_restart_is_one_with_unknown_middle():
    net = Net()
    net.ok(0, 60)
    net.poll(120, ping=False)
    net.poll(180, ping=False)
    net = Net(InternetLog.load(net.log.dump(), [GW]))
    net.poll(400, ping=False)
    net.poll(460, ping=False)
    net.ok(520, 520)
    r = net.report()
    assert r["outage_count"] == 1
    assert sums(r) == (120, 180, 0, 220)
    assert not r["outages"][0]["start_unknown"]


def test_outage_that_ended_while_nobody_measured():
    net = Net()
    net.ok(0, 60)
    net.poll(120, ping=False)
    net.poll(180, ping=False)
    net = Net(InternetLog.load(net.log.dump(), [GW]))
    net.ok(400, 460)
    out = net.report()["outages"][0]
    assert (out["end"], out["end_unknown"], out["ongoing"]) == (T0 + 180, True, False)


def test_miss_right_after_a_gap_is_not_proven():
    net = Net()
    net.ok(0, 60)
    net.poll(1000, ping=False)
    net.ok(1060, 1120)
    assert sums(net.report()) == (120, 0, 0, 1000)
    first = Net()
    first.poll(0, ping=False)
    first.ok(60, 120)
    assert sums(first.report()) == (60, 0, 0, 0)


def test_blocked_test_is_not_measured():
    net = Net()
    for at in range(0, 601, 60):
        net.poll(at, ping=False)
    r = net.report()
    assert sums(r) == (0, 0, 0, 600)
    assert r["others"][0]["code"] == "no_test"
    # a WAN that is down is an outage all the same
    net.poll(660, ping=False, wan=False)
    net.poll(720, ping=False, wan=False)
    assert net.report()["offline_s"] == 60


def test_data_still_flowing_makes_the_test_doubtful():
    net = Net()
    net.ok(0, 60)
    net.poll(120, ping=False, bps=5e6, rate_from=60)  # traffic from before
    net.poll(180, ping=False, bps=5e6, rate_from=120)
    net.poll(240, ping=False, bps=0, rate_from=180)
    net.ok(300, 300)
    r = net.report()
    assert sums(r) == (120, 0, 0, 180)
    assert r["others"][0]["code"] == "unclear"


def test_window_clips_sums_but_keeps_the_true_start():
    net = Net()
    net.ok(0, 60)
    net.poll(120, ping=False)
    net.poll(180, ping=False)
    net.ok(240, 600)
    r = net.report(since=200, until=300)
    assert sums(r) == (60, 40, 0, 0)
    assert r["outages"][0]["start"] == T0 + 120
    assert net.report(since=300)["outage_count"] == 0


def test_any_outage_is_below_100_percent():
    net = Net()
    net.ok(0, 60)
    net.poll(120, ping=False, wan=False)
    net.ap(121)
    net.ok(180, 86_400 * 30)
    assert net.report()["availability_pct"] == 99.99


def test_clock_behind_the_log_books_nothing():
    net = Net()
    net.ok(0, 600)
    before = net.log.dump()
    assert not net.log.sample(T0 - 9e8, False, VALID, 1.0)
    assert net.log.dump() == before
    # stays behind for hours: the later time was the wrong one
    assert net.log.sample(T0 + 300, True, VALID, 1.0 + 7 * 3600)
    r = net.report()
    assert r["until"] == T0 + 300
    net.ok(360, 420)
    assert net.report()["online_s"] == 420


def test_bounds_move_the_beginning_of_the_recording():
    net = Net()
    net.ok(0, 60)
    net.ok(int(RETENTION_S) + 1000, int(RETENTION_S) + 1060)
    assert net.log.since >= net.log.last_at - RETENTION_S - 60
    log = InternetLog()
    for i in range(MAX_SPANS + 20):
        log.sample(T0 + i * 1000, True, VALID)
        log.sample(T0 + i * 1000 + 100, True, VALID)
    assert len(log.spans) == MAX_SPANS
    r = log.report(0, log.last_at, log.last_at)
    assert r["recording_since"] > T0
    # every gap is there or not covered at all
    assert (r["unmeasured_s"], r["online_s"]) == (MAX_SPANS * 900, MAX_SPANS * 100 + 100)


def test_store_round_trip_and_broken_rows():
    net = Net()
    net.ok(0, 60)
    net.poll(120, ping=False)
    net.poll(180, ping=False)
    net.ok(240, 300)
    net.ok(2000, 2060)
    raw = json.loads(json.dumps(net.log.dump()))
    assert InternetLog.load(raw).dump() == {**raw, "gateways": []}
    raw["spans"][0] = "broken"
    log = InternetLog.load(raw)
    # the lost row may have been an outage: nothing before the next is claimed
    assert log.since == T0 + 300
    raw["spans"] = None
    assert InternetLog.load(raw).since == T0 + 2060
    for bad in (None, [], {"since": "x"}, {"since": 5, "last_at": 1}):
        assert InternetLog.load(bad).since is None


def test_deleted_routers_are_forgotten():
    net = Net()
    net.ok(0, 60)
    assert InternetLog.load(net.log.dump(), []).gateways == {}
    log = InternetLog.load(net.log.dump(), [GW])
    # not back since the start and no internet: the router, not the provider
    log.sample(T0 + 1000, False, VALID)
    log.sample(T0 + 1060, False, VALID)
    assert log.report(T0, T0 + 1060, T0 + 1060)["now"] == "router"


def test_response_time_per_day_and_misses():
    log = InternetLog()
    assert log.response("2026-01-01", "2026-12-31")["avg_ms"] is None
    for ms in (10.0, 30.0, None):
        log.note_response("2026-01-02", ms)
    log.note_response("2026-01-03", None)
    out = log.response("2026-01-01", "2026-01-31")
    assert (out["avg_ms"], out["tests"], out["missed"]) == (20, 4, 2)
    assert out["days"][0] == {
        "day": "2026-01-02",
        "avg_ms": 20,
        "min_ms": 10,
        "max_ms": 30,
        "tests": 3,
        "missed": 1,
    }
    assert out["days"][1]["avg_ms"] is None  # no answer is not 0 ms
    assert log.response("2026-01-03", "2026-01-03")["tests"] == 1


def test_response_days_survive_the_store_and_are_bounded():
    log = InternetLog()
    log.sample(1000.0, True, 90)
    for i in range(405):
        log.note_response(f"2026-{i:04d}", 10.0)
    assert len(log.days) == 400 and "2026-0004" not in log.days
    raw = log.dump()
    raw["days"]["bad"] = [1, "x", 2, 3, 4]
    raw["days"]["short"] = [1]
    again = InternetLog.load(raw)
    assert again.days == log.days
    raw["days"] = "nonsense"
    assert InternetLog.load(raw).days == {}
