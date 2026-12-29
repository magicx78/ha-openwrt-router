"""Rules of the walk with a phone (placement_model.py)."""

from __future__ import annotations

from dataclasses import asdict, replace
from typing import Any

import pytest

from custom_components.openwrt_router import placement_model as pm
from custom_components.openwrt_router.client_stability import WEAK_SIGNAL_DBM
from custom_components.openwrt_router.rf_clients import AssocCounters


def station(signal: int | None = -60, inactive: int | None = 100) -> AssocCounters:
    return AssocCounters(None, None, None, 500, inactive, signal, None, None)


def reading(at: float, signal: int = -60, **changes: Any) -> pm.Reading:
    base = pm.Reading(at, "gw", "phy0-ap0", signal, 900)
    return replace(base, **changes)


def room(rid: str, signal: int, **changes: Any) -> pm.Room:
    base = pm.Room(rid, rid.title(), signal, "gw", "Gateway", "5g", 1.0, True)
    return replace(base, **changes)


def test_the_levels_are_those_of_the_panel() -> None:
    assert [room("a", s).quality for s in (-65, -66, -75, -76)] == [
        *("good", "fair", "fair", "poor")
    ]
    assert room("a", WEAK_SIGNAL_DBM - 1).quality == pm.POOR


@pytest.mark.parametrize(
    ("signal", "inactive", "fresh"),
    [(-60, 0, True), (-60, 2000, True), (-60, 2001, False), (-60, None, False)]
    + [(0, 10, False), (None, 10, False)],
)
def test_only_a_level_of_right_now_counts(signal, inactive, fresh) -> None:
    assert pm.is_fresh(station(signal, inactive)) is fresh


def test_the_access_point_that_heard_the_phone_last_wins() -> None:
    old, new = ("old", station(-50, 19_000)), ("new", station(-70, 40))
    assert pm.pick_station([old, new]) == new
    assert pm.pick_station([("x", station(-50, None)), new]) == new
    assert pm.pick_station([("x", station(0, 5))]) is None
    assert pm.pick_station([]) is None


def test_a_run_is_one_access_point_and_not_old() -> None:
    values = [
        reading(1),
        reading(40, router_id="ap"),
        reading(41),
        reading(42, ifname="phy1-ap0"),
        reading(43, ifname="phy1-ap0"),
    ]
    assert [r.at for r in pm.current_run(values, 44)] == [42, 43]
    assert pm.current_run(values, 99) == []


def test_the_level_is_the_median_of_enough_readings() -> None:
    run = [reading(i, s) for i, s in enumerate((-60, -61, -62, -62, -63, -90))]
    assert pm.room_level(run) == -62
    assert pm.room_level(run[1:]) is None


def test_confirmed_only_when_the_phone_joined_here() -> None:
    assert not pm.is_confirmed([reading(1, joined_s=181)], 2)
    assert pm.is_confirmed([reading(1, joined_s=181), reading(2, joined_s=180)], 2)
    assert not pm.is_confirmed([reading(1, joined_s=None)], 2)
    assert pm.is_confirmed([reading(1, joined_s=None)], 1)


def test_room_names() -> None:
    assert pm.clean_name("  Bad\n oben ") == "Bad oben"
    assert pm.clean_name("x" * 41) is None
    assert pm.clean_name(" \t") is None
    assert pm.clean_name(3) is None


def test_the_store_round_trip_and_broken_rooms() -> None:
    kept = room("a", -80, better="AP", near="b")
    assert pm.room_from_store(asdict(kept)) == kept
    for broken in ({"signal": 0}, {"name": ""}, {"at": "x"}, {"id": None}):
        assert pm.room_from_store({**asdict(kept), **broken}) is None
    assert pm.room_from_store("x") is None


def test_measuring_again_replaces_the_room_and_removing_forgets_the_neighbour() -> None:
    rooms = [room("bad", -80, near="flur"), room("flur", -60)]
    again = pm.with_room(rooms, room("new", -78, name="BAD"))
    assert [(r.id, r.signal, r.near) for r in again] == [
        ("bad", -78, "flur"),
        ("flur", -60, None),
    ]
    assert [r.near for r in pm.without_room(rooms, "flur")] == [None]


def test_no_advice_without_a_weak_room() -> None:
    assert pm.advice([]) == []
    assert pm.advice([room("a", -60), room("b", -75)]) == []


def test_one_router_for_the_weak_rooms_next_to_the_same_room() -> None:
    rooms = [
        room("flur", -68),
        room("bad", -80, near="flur"),
        room("kind", -78, near="flur"),
    ]
    assert pm.advice(rooms) == [
        {
            "kind": pm.PLACE_IN,
            "rooms": ["bad", "kind"],
            "place": "flur",
            "router": "Gateway",
        }
    ]


def test_a_neighbour_without_good_reception_is_no_place() -> None:
    rooms = [room("flur", -71), room("bad", -80, near="flur"), room("keller", -85)]
    [found] = pm.advice(rooms)
    assert (found["kind"], found["rooms"]) == (pm.PLACE_BETWEEN, ["bad", "keller"])
    assert found["router"] == "Gateway"


def test_an_unconfirmed_weak_room_is_measured_again_first() -> None:
    rooms = [room("flur", -60), room("bad", -80, near="flur", confirmed=False)]
    assert [(a["kind"], a["rooms"]) for a in pm.advice(rooms)] == [
        (pm.RECHECK, ["bad"])
    ]


def test_a_room_without_steady_wifi_is_weak_and_gets_its_own_advice() -> None:
    lost = room("laube", pm.NO_LEVEL_DBM, lost=True, router="", router_id="")
    assert lost.quality == pm.POOR
    assert pm.room_from_store(asdict(lost)) == lost
    [found] = pm.advice([room("flur", -60), lost])
    assert (found["kind"], found["rooms"]) == (pm.PLACE_NEAR, ["laube"])
    [found] = pm.advice([room("flur", -60), replace(lost, near="flur")])
    assert (found["kind"], found["place"]) == (pm.PLACE_IN, "flur")


def test_the_unsteady_level_goes_across_access_points() -> None:
    values = [reading(1, -40), reading(70, -78), reading(80, -95, router_id="ap")]
    assert pm.unsteady_level(values, 90) is None
    values.append(reading(85, -84, router_id="dach"))
    assert pm.unsteady_level(values, 90) == -84


def test_before_and_after_only_from_a_real_step_on() -> None:
    def kept(signal: int, **extra) -> pm.Room:
        return pm.Room("a", "Bad", signal, "e1", "Gateway", "5g", 1.0, True, **extra)

    def change(old: pm.Room, new: pm.Room) -> str:
        return pm.with_room([old], new)[0].as_dict()["change"]

    assert change(kept(-80), kept(-75)) == pm.BETTER
    assert change(kept(-75), kept(-79)) == pm.SAME
    assert change(kept(-60), kept(-65)) == pm.WORSE
    assert change(kept(-100, lost=True), kept(-85)) == pm.BETTER
    assert change(kept(-70), kept(-100, lost=True)) == pm.WORSE
    assert change(kept(-100, lost=True), kept(-100, lost=True)) == pm.SAME
    twice = pm.with_room(pm.with_room([kept(-80)], kept(-60)), kept(-61))[0]
    assert twice.before is not None and twice.before.signal == -60
    assert pm.room_from_store(pm.asdict(twice)) == twice
    assert pm.room_from_store({**pm.asdict(twice), "before": {"signal": "x"}}) == (
        pm.replace(twice, before=None)
    )
