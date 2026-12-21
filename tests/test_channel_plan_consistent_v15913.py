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

from types import SimpleNamespace

import channel_plan_fleet_case as case
import pytest
from test_channel_plan_mesh_v15912 import _data, _Fleet, _iface, _real_fleet

from custom_components.openwrt_router import channel_suggest
from custom_components.openwrt_router.channel_plan import BAND_24, Radio, format_finding
from custom_components.openwrt_router.channel_suggest import fleet_plan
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
    # every band has a proven minimum: the "up to / at least" text
    issue = fleet.ir.async_create_issue.call_args_list[-1]
    assert issue.args[2] == "channel_plan_conflict"
    assert issue.kwargs["translation_key"] == "channel_plan_conflict"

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
                    "minimum_unknown",
                    "left",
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


# =====================================================================
# Review of PR #161, finding 1: two routers of one name ("OpenWrt" is the
# factory default). Radios are told apart by their entry, the display by
# a short suffix of the config entry id (no MAC, no address).
# =====================================================================


def _named_fleet(fleet, *routers: tuple[str, str, int]) -> None:
    """routers: (entry_id, title, 2.4 GHz channel); one radio each."""
    entries = []
    for entry_id, title, channel in routers:
        coordinator = SimpleNamespace(
            last_update_success=True, data=_data([_iface("phy0", "2.4g", channel)])
        )
        coordinator.router_info = {}
        entries.append(
            SimpleNamespace(
                entry_id=entry_id,
                title=title,
                runtime_data=SimpleNamespace(coordinator=coordinator),
            )
        )
    fleet.entries = entries


SAME_NAME = (
    ("01JF0000000000000000000A1B", "OpenWrt", 1),
    ("01JF0000000000000000000C2D", "OpenWrt", 1),
    ("01JF0000000000000000000E3F", "Laden", 1),
)


def test_pure_plan_tells_two_radios_of_one_name_apart():
    radios = [Radio(eid, title, "phy0", BAND_24, ch, 20, ch) for eid, title, ch in SAME_NAME]
    plan = fleet_plan(radios)
    [band] = plan["bands"]
    assert (band["conflicts"], band["minimum"], band["avoidable"]) == (3, 0, 3)
    pairs = [f for f in plan["findings"] if "band_at_minimum" in f]
    assert len(pairs) == 3
    # every pair is identified, none is unknown
    assert all(f["in_suggestion"] == "resolved" for f in pairs), pairs
    # nothing counted as new because a name was ambiguous
    assert band["added"] == []
    assert band["avoidable"] == len(band["resolved"]) - len(band["added"])


def test_two_routers_of_one_name_in_issue_sensors_route(fleet, caplog):
    _named_fleet(fleet, *SAME_NAME)
    with caplog.at_level(logging.WARNING, logger="custom_components.openwrt_router"):
        fleet.evaluate_all(2)
    ph = fleet.placeholders
    out = channel_plan_output(fleet.hass)
    assert (ph["total"], ph["count"], ph["unavoidable"]) == ("3", "3", "0")
    moves = _lines(ph["suggestion"])
    resolved = _lines(ph["resolved"])
    added = _lines(ph["added"])
    assert int(ph["count"]) == len(resolved) - len(added) == 3
    # the two "OpenWrt" are told apart everywhere, by the same name
    names = {r["router"] for f in out["findings"] for r in f["radios"]}
    assert names == {"OpenWrt #0A1B", "OpenWrt #0C2D", "Laden"}, names
    assert len(moves) == len(set(moves)) == 2
    for line in moves + resolved + _lines(ph["findings"]):
        assert re.search(r"OpenWrt phy0", line) is None, line  # never bare
    shown = {SAME_NAME[0][0]: "OpenWrt #0A1B", SAME_NAME[1][0]: "OpenWrt #0C2D"}
    for entry in fleet.entries:
        sensor = OpenWrtChannelPlanSensor(entry.runtime_data.coordinator, entry)
        sensor.hass = fleet.hass
        attrs = sensor.extra_state_attributes
        want = shown.get(entry.entry_id, entry.title)
        assert [r["router"] for r in attrs["radios"]] == [want]
        assert all(
            want in {r["router"] for r in f["radios"]} for f in attrs["findings"]
        )
    # no entry id in full, no MAC, no address in any text
    text = json.dumps(out) + json.dumps(ph)
    for entry_id, _title, _ch in SAME_NAME:
        assert entry_id not in text


# =====================================================================
# Review of PR #161, finding 2: no proven minimum (search budget, 6 GHz
# without a search): no "at least 0 remain", no "0 unavoidable".
# =====================================================================


def test_unproven_minimum_says_so_in_issue_and_log(fleet, caplog, monkeypatch):
    monkeypatch.setattr(channel_suggest, "SEARCH_NODE_LIMIT", 5)
    channel_suggest._suggest_cached.cache_clear()
    try:
        _named_fleet(fleet, *((f"e{i}", f"r{i}", 1) for i in range(5)))
        with caplog.at_level(
            logging.WARNING, logger="custom_components.openwrt_router"
        ):
            fleet.evaluate_all(2)
        out = channel_plan_output(fleet.hass)
        [band] = out["bands"]
        assert band["exact"] is False
        left = band["left"]
        assert left == band["suggestion"]["conflicts"] and left > 0
        issue = fleet.ir.async_create_issue.call_args_list[-1]
        assert issue.args[2] == "channel_plan_conflict"  # issue_id unchanged
        assert issue.kwargs["translation_key"] == "channel_plan_conflict_unproven"
        ph = issue.kwargs["translation_placeholders"]
        assert ph["total"] == "10"
        assert ph["left"] == str(left)
        assert ph["unproven"] == "2.4 GHz (search_budget)"
        warnings = [
            r.getMessage() for r in caplog.records if "channel plan" in r.getMessage()
        ]
        assert warnings == [
            "Wi-Fi channel plan: 10 conflict(s) across OpenWrt routers; minimum"
            f" not computed for 2.4 GHz (search_budget), the best suggestion found"
            f" leaves {left}"
        ]
    finally:
        channel_suggest._suggest_cached.cache_clear()


def test_6ghz_without_a_search_is_named_not_counted_as_at_least_0(fleet):
    entries = []
    for entry_id in ("a", "b"):
        coordinator = SimpleNamespace(
            last_update_success=True,
            data=_data([{**_iface("phy2", "6g", 5), "frequency": 5975}]),
        )
        entries.append(
            SimpleNamespace(
                entry_id=entry_id,
                title=entry_id,
                runtime_data=SimpleNamespace(coordinator=coordinator),
            )
        )
    fleet.entries = entries
    fleet.evaluate_all(2)
    issue = fleet.ir.async_create_issue.call_args_list[-1]
    assert issue.kwargs["translation_key"] == "channel_plan_conflict_unproven"
    ph = issue.kwargs["translation_placeholders"]
    assert ph["unproven"] == "6 GHz (no_search)"
    assert ph["suggestion"] == "–"
    assert ph["left"] == ph["total"] == "1"


def test_unproven_text_has_the_same_placeholders_and_no_at_least_0():
    texts = {}
    for name in ("strings.json", "translations/en.json", "translations/de.json"):
        issues = json.loads((BASE / name).read_text(encoding="utf-8"))["issues"]
        texts[name] = issues["channel_plan_conflict_unproven"]["description"]
        assert issues["channel_plan_conflict_unproven"]["title"]
    holders = {n: sorted(set(re.findall(r"\{\w+\}", t))) for n, t in texts.items()}
    assert len({tuple(h) for h in holders.values()}) == 1, holders
    assert holders["strings.json"] == sorted(
        {"{total}", "{unproven}", "{left}", "{findings}", "{suggestion}", "{resolved}", "{added}"}
    )
    for name in ("strings.json", "translations/en.json"):
        assert "minimum is not computed" in texts[name]
        assert "search_budget" in texts[name] and "no_search" in texts[name]
        assert "at least" not in texts[name]
    de = texts["translations/de.json"]
    assert "Minimum nicht berechnet" in de
    assert "mindestens" not in de


def test_fleet_bands_are_not_recorded():
    """Review of PR #161, finding 3: same figure in every sensor, not recorded."""
    assert "fleet_bands" in OpenWrtChannelPlanSensor._unrecorded_attributes
    assert "findings" not in OpenWrtChannelPlanSensor._unrecorded_attributes


# =====================================================================
# Nach-Review of PR #161: "leaves n of them" refers to {total} of the whole
# fleet, so n counts every band with conflicts (as the panel's planKpis),
# not only the bands with avoidable ones.
# =====================================================================

PANEL_LOGIC = (
    BASE / "frontend" / "topology" / "src" / "enterprise" / "wifi" / "channelPlanLogic.ts"
)


def _panel_kpis(route: dict[str, Any]) -> dict[str, str] | None:
    """planKpis of the panel logic on the route answer (node 24 runs .ts)."""
    import shutil
    import subprocess

    node = shutil.which("node")
    if node is None:
        return None
    script = (
        f"import {{ parseChannelPlan, planKpis }} from {json.dumps(PANEL_LOGIC.as_uri())};"
        "let raw = '';"
        "process.stdin.on('data', c => { raw += c; });"
        "process.stdin.on('end', () => {"
        " console.log(JSON.stringify(planKpis(parseChannelPlan(JSON.parse(raw))))); });"
    )
    done = subprocess.run(
        [node, "--input-type=module", "-e", script],
        input=json.dumps(route),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if done.returncode != 0:  # node too old to run .ts, no TS support
        return None
    return json.loads(done.stdout)


def test_unproven_left_counts_the_whole_fleet_in_issue_log_route_panel(fleet, caplog):
    """Real fleet plus a 6 GHz pair on channel 37 (no search for 6 GHz):
    12 conflicts; the shown suggestions leave 4 (2.4 GHz, at the minimum)
    + 5 (5 GHz) + 1 (6 GHz) = 10, not 6."""
    _real_fleet(fleet)
    for entry_id in ("six-a", "six-b"):
        coordinator = SimpleNamespace(
            last_update_success=True,
            data=_data([{**_iface("phy3", "6g", 37), "frequency": 6135}]),
        )
        coordinator.router_info = {}
        fleet.entries.append(
            SimpleNamespace(
                entry_id=entry_id,
                title=entry_id,
                runtime_data=SimpleNamespace(coordinator=coordinator),
            )
        )
    with caplog.at_level(logging.WARNING, logger="custom_components.openwrt_router"):
        fleet.evaluate_all(2)
    route = channel_plan_output(fleet.hass)
    assert route["conflicts"] == 12
    by_band = {b["band"]: b["left"] for b in route["bands"] if b["conflicts"]}
    assert by_band == {"2.4g": 4, "5g": 5, "6g": 1}
    issue = fleet.ir.async_create_issue.call_args_list[-1]
    assert issue.kwargs["translation_key"] == "channel_plan_conflict_unproven"
    ph = issue.kwargs["translation_placeholders"]
    assert (ph["total"], ph["left"], ph["unproven"]) == ("12", "10", "6 GHz (no_search)")
    warnings = [
        r.getMessage() for r in caplog.records if "channel plan" in r.getMessage()
    ]
    assert warnings == [
        "Wi-Fi channel plan: 12 conflict(s) across OpenWrt routers; minimum"
        " not computed for 6 GHz (no_search), the best suggestion found leaves 10"
    ]
    kpis = _panel_kpis({"schema": 1, **route})
    if kpis is not None:
        assert kpis["unavoidableSub"] == "bester gefundener Vorschlag lässt 10 übrig"


def test_a_suffixed_name_never_equals_another_real_title():
    from custom_components.openwrt_router.fleet import channel_plan_names

    names = channel_plan_names(
        [
            ("01JF000000000000000000AB12", "OpenWrt"),
            ("01JF000000000000000000CD34", "OpenWrt"),
            ("01JF000000000000000000EF56", "OpenWrt #AB12"),
        ]
    )
    assert len(set(names.values())) == 3, names
    assert names["01JF000000000000000000EF56"] == "OpenWrt #AB12"
    assert names["01JF000000000000000000AB12"] != "OpenWrt #AB12"
    assert names["01JF000000000000000000AB12"].startswith("OpenWrt #")
