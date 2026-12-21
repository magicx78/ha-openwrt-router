"""test_channel_plan_review_v15912.py — review findings on PR #160 (1.59.12).

1. Pairs WiFi RF measured harmless (``rf_downgraded``) are not counted, so
   the minimum search must not count them either. Otherwise a real,
   avoidable conflict is stamped unavoidable and the Repairs issue
   disappears silently.
2. "Unavoidable" holds for the usual channel list only (allowed channels of
   the devices are not wired): the texts say so, the same placeholders in
   all three language files.
3. ``exact`` means: the conflict MINIMUM is proven. It no longer depends on
   the side goals (few changes, little DFS); interchangeable radios are
   searched once (no permutations), and the budget bounds one search well
   below 50 ms on the event loop.

Pure: no router, no Home Assistant. Not proven: the real air, neighbour
networks, the allowed channels of a device.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import channel_plan_fleet_case as case

from custom_components.openwrt_router import channel_suggest
from custom_components.openwrt_router.channel_plan import (
    BAND_5,
    BAND_24,
    Radio,
    radios_from_ap_interfaces,
)
from custom_components.openwrt_router.channel_suggest import fleet_plan, suggest_band

BASE = Path(__file__).resolve().parents[1] / "custom_components" / "openwrt_router"


def _r24(name: str, channel: int) -> Radio:
    return Radio(name, name, "phy0", BAND_24, channel, 20, channel)


def _harmless(*routers: str) -> Any:
    """An RF callback that measured exactly one pair harmless."""
    pair = frozenset(routers)

    def rf(a: Radio, b: Radio) -> dict[str, Any] | None:
        if frozenset({a.router, b.router}) == pair:
            return {"downgraded": True, "status": "measured_harmless"}
        return None

    return rf


def _moved(band: dict[str, Any]) -> set[str]:
    return {r["router"] for r in band["suggestion"]["radios"] if r["changed"]}


def _real() -> list[Radio]:
    out: list[Radio] = []
    for role in case.ROUTERS:
        out += radios_from_ap_interfaces(role, role, case.ap_interfaces(role))
    return out


REAL_MESH = frozenset({frozenset({("ap4", "phy0"), ("ap6", "phy1")})})


class TestHarmlessPairs:
    def test_reviewer_example_stays_avoidable(self):
        """A=1, B=1 (harmless), C=6, D=6: C–D is avoidable (D to 11)."""
        radios = [_r24("a", 1), _r24("b", 1), _r24("c", 6), _r24("d", 6)]
        plan = fleet_plan(radios, rf=_harmless("a", "b"))
        [band] = plan["bands"]
        assert (band["conflicts"], band["minimum"]) == (1, 0)
        assert (band["avoidable"], band["unavoidable"]) == (1, 0)
        assert (plan["avoidable"], plan["unavoidable"]) == (1, 0)
        [conflict] = [f for f in plan["findings"] if "band_at_minimum" in f]
        assert conflict["band_at_minimum"] is False  # stays on the Repairs issue
        assert conflict["in_suggestion"] == "resolved"
        assert band["suggestion"]["conflicts"] == 0
        assert _moved(band) and _moved(band) <= {"c", "d"}

    def test_the_harmless_pair_is_not_moved_when_another_is_the_answer(self):
        radios = [_r24("a", 1), _r24("b", 1), _r24("c", 6), _r24("d", 6)]
        plan = fleet_plan(radios, rf=_harmless("c", "d"))
        [band] = plan["bands"]
        assert (band["avoidable"], band["unavoidable"]) == (1, 0)
        assert _moved(band) and _moved(band) <= {"a", "b"}

    def test_without_rf_the_fleet_numbers_stay_11_2_9(self):
        for rf in (None, lambda _a, _b: None):
            plan = fleet_plan(_real(), mesh_pairs=REAL_MESH, rf=rf)
            assert (plan["conflicts"], plan["avoidable"], plan["unavoidable"]) == (
                11,
                2,
                9,
            )


class TestUsualChannelList:
    def test_issue_texts_limit_unavoidable_to_the_usual_channel_list(self):
        texts = {}
        for name in ("strings.json", "translations/en.json", "translations/de.json"):
            issue = json.loads((BASE / name).read_text(encoding="utf-8"))["issues"][
                "channel_plan_conflict"
            ]
            texts[name] = issue["description"]
        assert "usual channel list" in texts["strings.json"]
        assert "usual channel list" in texts["translations/en.json"]
        assert "üblichen Kanalliste" in texts["translations/de.json"]
        for text in texts.values():
            assert "with any channel choice" not in text
            assert "mit jeder Kanalwahl" not in text
        import re

        holders = {n: sorted(re.findall(r"\{\w+\}", t)) for n, t in texts.items()}
        assert len({tuple(h) for h in holders.values()}) == 1, holders

    def test_changelog_does_not_claim_no_channel_choice_at_all(self):
        text = (BASE.parents[1] / "CHANGELOG.md").read_text(encoding="utf-8")
        entry = text.split("## [1.59.12]", 1)[1].split("## [1.59.11]", 1)[0]
        assert "mit keiner" not in entry
        assert "üblichen Kanalliste" in entry


class TestExactMinimum:
    def test_seven_5ghz_20mhz_radios_have_a_proven_minimum_of_zero(self):
        channel_suggest._suggest_cached.cache_clear()
        radios = [Radio(f"r{i}", f"r{i}", "phy1", BAND_5, 36, 20, 36) for i in range(7)]
        result = suggest_band(radios, BAND_5)
        assert (result.conflicts, result.exact) == (0, True)
        plan = fleet_plan(radios)
        [band] = plan["bands"]
        assert (band["conflicts"], band["minimum"], band["avoidable"]) == (21, 0, 21)
        assert band["suggestion"]["exact"] is True

    def test_sixteen_24ghz_radios_have_a_proven_minimum(self):
        """16 radios on 1/6/11: 6+5+5 is the best split, 15+10+10 = 35."""
        channel_suggest._suggest_cached.cache_clear()
        radios = [_r24(f"r{i:02d}", 1) for i in range(16)]
        result = suggest_band(radios, BAND_24)
        assert (result.conflicts, result.exact) == (35, True)
        plan = fleet_plan(radios)
        [band] = plan["bands"]
        assert (band["conflicts"], band["minimum"]) == (120, 35)
        assert (band["unavoidable"], band["avoidable"]) == (35, 85)

    def test_one_search_stays_within_its_node_budget(self):
        """No symmetry, many channels: the budget ends the search."""
        channel_suggest._suggest_cached.cache_clear()
        radios = [
            Radio(f"r{i:02d}", f"r{i:02d}", "phy1", BAND_5, ch, 20, ch)
            for i, ch in enumerate([36, 40, 44, 48, 52, 56, 60, 64] * 3)
        ]
        result = suggest_band(radios, BAND_5)
        assert result.nodes <= channel_suggest.SEARCH_NODE_LIMIT

    def test_fast_conflict_check_equals_pair_kind(self):
        """The precomputed check of the search gives the plain result."""
        import random

        from custom_components.openwrt_router.channel_plan import _derive_center

        rnd = random.Random(15912)
        pick = []
        for i in range(60):
            band = rnd.choice([BAND_24, BAND_5])
            if band == BAND_24:
                ch, w = rnd.choice([1, 3, 6, 9, 11, 13]), rnd.choice([20, 40])
            else:
                ch, w = (
                    rnd.choice([36, 44, 52, 100, 116, 149]),
                    rnd.choice([20, 40, 80, 160]),
                )
            center = _derive_center(band, ch, w, None)
            pick.append(
                Radio(f"e{i % 7}", f"e{i % 7}", f"p{i % 3}", band, ch, w, center)
            )
        mesh = frozenset({frozenset({pick[0].key, pick[1].key})})
        harmless = frozenset({frozenset({pick[2], pick[3]})})
        search = channel_suggest._Search([], [], mesh, harmless)
        for a in pick:
            for b in pick:
                if a.band != b.band:
                    continue
                assert channel_suggest._fast_conflict(
                    search._fast(a), search._fast(b), mesh, harmless
                ) is channel_suggest._conflict(a, b, mesh, harmless), (a, b)
