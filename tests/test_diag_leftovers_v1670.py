"""Network diagnostics: jitter baseline, single targets, baseline phases."""

from __future__ import annotations

from typing import Any

import pytest
from test_diag_review import CID, ha_probe
from test_diag_router_tests import HOP, Bench, bench
from test_diag_runtime import (
    GLOBAL_IP,
    RID1,
    T0,
    disk,  # noqa: F401 - fixture
    make_diag,
    make_hass,
    target,
)

from custom_components.openwrt_router import diag_runtime
from custom_components.openwrt_router.diag_baseline import (
    METRIC_JITTER,
    METRIC_LATENCY,
    METRIC_LOSS,
    PHASE_DEGRADED,
    PHASE_LEARNING,
    PHASE_NORMAL,
)
from custom_components.openwrt_router.diag_model import ProbeOutcome
from custom_components.openwrt_router.api import DiagRouterPing
from custom_components.openwrt_router.diag_runtime import (
    DiagSettingsError,
    default_settings,
    merge_settings,
)
from custom_components.openwrt_router.diag_core import series_key

HA_KEY = series_key(None, "t1", "tcp", "ipv4")


async def one_target() -> Any:
    return await make_diag(
        make_hass(), "r1", settings={"targets": [target("t1", "tcp", 443)]}
    )


async def test_jitter_is_fed_from_consecutive_answers(disk) -> None:  # noqa: F811
    diag = await one_target()
    fed: list[float] = []
    real = diag._feed

    def spy(key: Any, config: Any, value: Any, ts: float) -> None:
        if config.metric == METRIC_JITTER and value is not None:
            fed.append(round(value, 2))
        real(key, config, value, ts)

    diag._feed = spy
    rounds = [(10.0, "ok"), (14.0, "ok"), (None, "timeout"), (12.0, "ok"), (12.0, "ok")]
    for n, (rtt, outcome) in enumerate(rounds):
        probe = ha_probe("t1", outcome=ProbeOutcome(outcome), ts=T0 + 300 * n, rtt=rtt)
        diag._apply_ha_round([probe], CID)
    # an unanswered round is skipped; the mean goes over three differences
    assert fed == [4.0, 3.0, 2.0]
    state = diag.store.history.baseline(HA_KEY, METRIC_JITTER)
    assert state is not None and state.phase == PHASE_LEARNING and state.learned == 3
    await diag.async_close()


async def test_the_history_names_what_is_above_normal(disk) -> None:  # noqa: F811
    diag = await one_target()
    for n in range(20):
        diag._apply_ha_round([ha_probe("t1", ts=T0 + 300 * n, rtt=10.0)], CID)
    series = diag.history_view()["series"]
    assert series[0]["baselines"] == dict.fromkeys(
        (METRIC_LATENCY, METRIC_LOSS, METRIC_JITTER), PHASE_NORMAL
    )
    for n in range(20, 30):  # the mean barely moves, the answers jump
        rtt = 10.0 if n % 2 else 28.0
        diag._apply_ha_round([ha_probe("t1", ts=T0 + 300 * n, rtt=rtt)], CID)
    phases = diag.history_view()["series"][0]["baselines"]
    assert phases[METRIC_JITTER] == PHASE_DEGRADED
    assert phases[METRIC_LATENCY] == PHASE_NORMAL
    await diag.async_close()


async def test_a_week_above_normal_is_learned_anew(disk) -> None:  # noqa: F811
    diag = await one_target()
    ts = T0
    for rtt in [10.0] * 15 + [90.0] * 5:
        ts += 300
        diag._apply_ha_round([ha_probe("t1", ts=ts, rtt=rtt)], CID)
    history = diag.store.history
    assert history.baseline(HA_KEY, METRIC_LATENCY).phase == PHASE_DEGRADED
    ts += diag_runtime.RELEARN_SECONDS
    diag._apply_ha_round([ha_probe("t1", ts=ts, rtt=90.0)], CID)
    state = history.baseline(HA_KEY, METRIC_LATENCY)
    assert state.phase == PHASE_LEARNING and state.mean == 90.0
    await diag.async_close()


async def test_a_router_test_is_one_round(disk) -> None:  # noqa: F811
    b: Bench = await bench()
    b.default = DiagRouterPing(3, (2.0, 4.0, 3.0))
    await b.poll()
    for _ in range(4):
        await b.poll(900)
    assert set(b.calls) == {HOP}
    history = b.diag.store.history
    key = diag_runtime.router_test_key(RID1)
    states = {
        metric: history.baseline(key, metric)
        for metric in (METRIC_LATENCY, METRIC_LOSS, METRIC_JITTER)
    }
    assert {s.learned for s in states.values()} == {5}  # five tests, not 15 pings
    assert states[METRIC_LATENCY].mean == pytest.approx(3.0)
    assert states[METRIC_LOSS].mean == 0.0
    assert states[METRIC_JITTER].mean == pytest.approx(1.5)


# --- single targets -----------------------------------------------------------------


def stored(**kw: Any) -> dict[str, Any]:
    first = target("t1", "tcp", 443, confirmed=False)
    return merge_settings(default_settings(), {"targets": [first], **kw})


def test_single_targets_are_added_confirmed_and_removed() -> None:
    settings = merge_settings(
        stored(), {"confirm_targets": ["t1"], "add_targets": [target("t2", "tcp", 80)]}
    )
    assert [(t["id"], t["confirmed"]) for t in settings["targets"]] == [
        ("t1", True),
        ("t2", True),
    ]
    assert settings["targets"][0]["host"] == GLOBAL_IP  # kept, never asked for
    settings = merge_settings(settings, {"remove_targets": ["t1"]})
    assert [t["id"] for t in settings["targets"]] == ["t2"]
    assert not {"add_targets", "confirm_targets", "remove_targets"} & set(settings)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"remove_targets": ["t9"]}, "target.unknown_target"),
        ({"confirm_targets": ["t9"]}, "target.unknown_target"),
        ({"confirm_targets": "t1"}, "confirm_targets.not_list"),
        ({"add_targets": [target("t1", "tcp", 80)]}, "target.duplicate_id"),
        # also with the old one removed: its history would mix two hosts
        (
            {"add_targets": [target("t1", "tcp", 80)], "remove_targets": ["t1"]},
            "target.duplicate_id",
        ),
        ({"targets": [], "remove_targets": ["t1"]}, "targets.list_and_change"),
        ({"add_targets": [{**target("t2", "tcp", 1), "host": "127.0.0.1"}]}, None),
        ({"add_targets": [target(f"n{n}", "tcp", 1) for n in range(16)]}, None),
    ],
)
def test_a_wrong_change_changes_nothing(change: dict[str, Any], reason: str) -> None:
    before = stored()
    with pytest.raises(DiagSettingsError) as err:
        merge_settings(before, change)
    if reason is not None:
        assert err.value.reason == reason
    assert before == stored()


def test_a_net_that_a_target_needs_cannot_be_dropped() -> None:
    inside = target("lan", "tcp", 80, scope="internal", host="10.20.0.53")
    settings = merge_settings(
        default_settings(),
        {"internal_networks": ["10.20.0.0/24"], "add_targets": [inside]},
    )
    with pytest.raises(DiagSettingsError):
        merge_settings(settings, {"internal_networks": []})
    both = merge_settings(
        settings, {"internal_networks": [], "remove_targets": ["lan"]}
    )
    assert both["targets"] == [] and both["internal_networks"] == []
