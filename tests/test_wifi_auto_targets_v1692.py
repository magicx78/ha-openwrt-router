"""The automatic never plans a step its writer refuses (1.69.2).

Seen on real routers (2026-12-28): a radio whose allowed channels were known
got an automatic step from channel 60 to 149. The writer only takes
``api.TUNE_CHANNELS`` and refused it; nothing changed on the router, but the
run ended ``write_refused`` and the automatic paused.
"""

from __future__ import annotations

from wifi_tune_sim import radio

from custom_components.openwrt_router.api import TUNE_CHANNELS
from custom_components.openwrt_router.channel_suggest import fleet_plan
from custom_components.openwrt_router.wifi_tune import (
    CLASS_ADMIN,
    CLASS_AUTO,
    R_NOT_UNIVERSAL,
    R_OUTSIDE_AUTO,
    UNIVERSAL_5,
    UNIVERSAL_24,
    tuning_steps,
)

_ALL_5 = frozenset({36, 40, 44, 48, 52, 56, 60, 64, 149, 153, 157, 161})


def _site():
    # like the real site after the first narrowing: 60/80 lies on 52/80
    return [
        radio("a", "phy1", "5g", 60, 80),
        radio("b", "phy1", "5g", 52, 80),
        radio("c", "phy1", "5g", 36, 80),
    ]


def _steps(radios, allowed):
    plan = fleet_plan(radios, allowed=allowed)
    return [s for s in tuning_steps(plan, radios) if s.kind != "width"]


def test_planner_and_writer_name_the_same_channels():
    assert frozenset(UNIVERSAL_24) | frozenset(UNIVERSAL_5) == TUNE_CHANNELS


def test_a_known_allowed_channel_outside_the_writers_list_waits_for_a_person():
    radios = _site()
    allowed = {(r.entry_id, r.phy, "5g"): _ALL_5 for r in radios}
    steps = _steps(radios, allowed)
    assert steps, "the plan must move a radio to end the overlap"
    outside = [s for s in steps if s.target.channel not in TUNE_CHANNELS]
    assert outside, "the only free block lies outside 36-48"
    for step in outside:
        assert step.cls == CLASS_ADMIN
        assert R_OUTSIDE_AUTO in step.reasons


def test_no_automatic_step_ever_targets_a_channel_the_writer_refuses():
    radios = _site()
    for allowed in (None, {(r.entry_id, r.phy, "5g"): _ALL_5 for r in radios}):
        for step in _steps(radios, allowed):
            if step.cls == CLASS_AUTO:
                assert step.target.channel in TUNE_CHANNELS


def test_unknown_allowed_channels_keep_their_own_reason():
    radios = _site()
    for step in _steps(radios, None):
        if step.target.channel not in TUNE_CHANNELS:
            assert R_OUTSIDE_AUTO not in step.reasons
            assert step.cls == CLASS_ADMIN
            assert R_NOT_UNIVERSAL in step.reasons or step.reasons
