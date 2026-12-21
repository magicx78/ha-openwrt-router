"""test_channel_plan_consistent_v15913.py — one statement in four places.

1.59.12 on the real fleet showed three readings of the same plan: the
Repairs issue said "2 avoidable" but listed all 7 conflicts of the 5 GHz
band, the sensors labelled all 7 ``unavoidable: False`` (4 to 7 instead of
9 to 2), and the log said "2 conflict(s)". The cause: "unavoidable" is a
NUMBER per band (conflicts minus the proven minimum); which single pairs
are avoidable is not defined. 1.59.13 says per band "n conflicts, at least
m remain with the usual channel list, so up to n−m avoidable", lists all
affected pairs as affected, and labels a pair by what the computed
suggestion does with it (resolved / remains), never "unavoidable".

This test reads the issue placeholders, the sensor attributes of every
router, the panel route and the log line of the real fleet TOGETHER and
checks them against the same numbers: 11 conflicts, up to 2 avoidable,
at least 9 remain.

Pure: fake hass, the real fleet's channel data from
``channel_plan_fleet_case`` (made-up MACs, no address, no SSID). Not proven:
the real air, neighbour networks, the allowed channels of a device.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

import channel_plan_fleet_case as case
import pytest
from test_channel_plan_mesh_v15912 import _Fleet, _real_fleet

from custom_components.openwrt_router.channel_plan import format_finding
from custom_components.openwrt_router.fleet import channel_plan_output
from custom_components.openwrt_router.sensor import OpenWrtChannelPlanSensor

BASE = Path(__file__).resolve().parents[1] / "custom_components" / "openwrt_router"
CONFLICTS = ("same_channel", "overlap", "non_standard_24")


@pytest.fixture
def fleet():
    f = _Fleet()
    yield f
    f.stop()


def _lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("- ")]


def _pair(finding: dict[str, Any]) -> tuple[Any, ...]:
    return (
        finding["type"],
        tuple(sorted((r["router"], r["radio"]) for r in finding["radios"])),
    )


def _sensor_findings(fleet) -> tuple[dict[tuple[Any, ...], dict[str, Any]], list[Any]]:
    """Every router's sensor: conflicts by pair, and the fleet_bands seen."""
    pairs: dict[tuple[Any, ...], dict[str, Any]] = {}
    bands = []
    for entry in fleet.entries:
        entry.runtime_data.coordinator.router_info = {}
        sensor = OpenWrtChannelPlanSensor(entry.runtime_data.coordinator, entry)
        sensor.hass = fleet.hass
        attrs = sensor.extra_state_attributes
        bands.append(attrs.get("fleet_bands"))
        for f in attrs["findings"]:
            if f["type"] in CONFLICTS:
                pairs[_pair(f)] = f
    return pairs, bands


def test_issue_sensors_route_and_log_tell_the_same_numbers(fleet, caplog):
    _real_fleet(fleet)
    with caplog.at_level(logging.WARNING, logger="custom_components.openwrt_router"):
        fleet.evaluate_all(2)
    ph = fleet.placeholders
    out = channel_plan_output(fleet.hass)

    # --- the numbers: 11 conflicts, up to 2 avoidable, at least 9 remain
    assert (out["conflicts"], out["avoidable"], out["unavoidable"]) == (11, 2, 9)
    assert (ph["total"], ph["count"], ph["unavoidable"]) == ("11", "2", "9")
    band5 = next(b for b in out["bands"] if b["band"] == "5g")
    band24 = next(b for b in out["bands"] if b["band"] == "2.4g")
    assert (band5["conflicts"], band5["minimum"], band5["avoidable"]) == (7, 5, 2)
    assert (band24["conflicts"], band24["minimum"], band24["avoidable"]) == (4, 4, 0)

    # --- the issue: all affected pairs of the bands with avoidable ones,
    # what the suggestion resolves and adds, and the moves themselves
    affected = _lines(ph["findings"])
    resolved = _lines(ph["resolved"])
    added = _lines(ph["added"])
    moves = _lines(ph["suggestion"])
    assert len(affected) == 7 and all("(5 GHz)" in line for line in affected)
    # the count follows from what the suggestion does: 4 pairs go, 2 come
    assert int(ph["count"]) == len(resolved) - len(added) == 2
    assert {line[2:] for line in resolved} <= {line[2:] for line in affected}
    assert not {line[2:] for line in added} & {line[2:] for line in affected}
    assert len(moves) == 2
    assert any("gateway phy1" in m and "100/160" in m for m in moves)
    assert any("ap5 phy2" in m and "52/80" in m for m in moves)

    # --- the route: the same pairs, the same lines
    for band in (band5,):
        assert [f"- {format_finding(f)}" for f in band["resolved"]] == resolved
        assert [f"- {format_finding(f)}" for f in band["added"]] == added
    route_pairs = {_pair(f): f for f in out["findings"] if f["type"] in CONFLICTS}
    assert len(route_pairs) == 11

    # --- the sensors: no single pair is labelled "unavoidable"; a pair is
    # labelled by its band (at the minimum or not) and by the suggestion
    sensor_pairs, sensor_bands = _sensor_findings(fleet)
    assert set(sensor_pairs) == set(route_pairs)
    for key, f in sensor_pairs.items():
        assert "unavoidable" not in f, key
        assert f["band_at_minimum"] is (f["band"] == "2.4g"), key
        assert f["in_suggestion"] == route_pairs[key]["in_suggestion"], key
    resolved_pairs = [
        k for k, f in sensor_pairs.items() if f["in_suggestion"] == "resolved"
    ]
    assert len(resolved_pairs) == len(resolved) == 4
    for bands in sensor_bands:
        assert bands == [
            {
                k: b[k]
                for k in (
                    "band",
                    "conflicts",
                    "minimum",
                    "avoidable",
                    "unavoidable",
                    "exact",
                )
            }
            for b in out["bands"]
        ]
        assert sum(b["conflicts"] for b in bands) == 11
        assert sum(b["avoidable"] for b in bands) == 2
        assert sum(b["unavoidable"] for b in bands) == 9

    # --- the log line says what it counts
    warnings = [
        r.getMessage() for r in caplog.records if "channel plan" in r.getMessage()
    ]
    assert warnings == [
        "Wi-Fi channel plan: 2 avoidable of 11 conflict(s) across OpenWrt routers"
        " (at least 9 remain with the usual channel list)"
    ]


def test_issue_texts_have_the_same_placeholders_and_say_up_to_and_at_least():
    texts = {}
    for name in ("strings.json", "translations/en.json", "translations/de.json"):
        issue = json.loads((BASE / name).read_text(encoding="utf-8"))["issues"][
            "channel_plan_conflict"
        ]
        texts[name] = issue["description"]
    holders = {n: sorted(set(re.findall(r"\{\w+\}", t))) for n, t in texts.items()}
    assert len({tuple(h) for h in holders.values()}) == 1, holders
    assert holders["strings.json"] == sorted(
        {
            "{count}",
            "{total}",
            "{unavoidable}",
            "{findings}",
            "{suggestion}",
            "{resolved}",
            "{added}",
        }
    )
    for name in ("strings.json", "translations/en.json"):
        assert "Up to {count} of {total}" in texts[name]
        assert "at least {unavoidable}" in texts[name]
        assert "not only the avoidable ones" in texts[name]
    de = texts["translations/de.json"]
    assert "Bis zu {count} von {total}" in de
    assert "mindestens {unavoidable}" in de
    assert "nicht nur die vermeidbaren" in de


def test_mesh_pair_still_counts_nowhere(fleet):
    _real_fleet(fleet)
    out = channel_plan_output(fleet.hass)
    pairs = [{r["router"] for r in f["radios"]} for f in out["findings"]]
    assert set(case.MESH_PAIR) not in pairs
