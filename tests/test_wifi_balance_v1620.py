"""Fleet Wi-Fi tuning beyond channels: measured overlaps, width, power, roaming."""

from __future__ import annotations

import json

from test_channel_plan_mesh_v15912 import _Fleet, _real_fleet
from wifi_tune_sim import radio

from custom_components.openwrt_router.channel_suggest import fleet_plan
from custom_components.openwrt_router.fleet import (
    async_get_neighbour_store,
    wifi_tuning_output,
)
from custom_components.openwrt_router.wifi_balance import (
    balance_output,
    heard_class,
    measured_pairs,
    power_advice,
    roaming_advice,
    roaming_settings_advice,
    width_advice,
)
from custom_components.openwrt_router.wifi_neighbours import (
    NeighbourStore,
    mutual,
    own_index,
    reduce_own,
    reduce_scan,
)


def test_heard_classes():
    assert heard_class(False, None) == "unknown"
    assert heard_class(True, None) == "not_heard"
    assert heard_class(True, -60) == "strong"
    assert heard_class(True, -70) == "medium"
    assert heard_class(True, -88) == "weak"


def test_own_routers_are_found_by_the_middle_octets_strongest_counts():
    index = own_index([("02:aa:bb:cc:dd:01", "gw"), (None, "x"), ("12:11:22:33:44:55", "ap")])
    scan = [
        {"bssid": "06:AA:BB:CC:DD:09", "mhz": 2412, "signal": -70},
        {"bssid": "02:aa:bb:cc:dd:01", "mhz": 2412, "signal": -62},
        {"bssid": "02:aa:bb:cc:dd:01", "mhz": 5180, "signal": -40},
        {"bssid": "12:11:22:33:44:55", "mhz": 2437},
        {"bssid": "99:99:99:99:99:99", "mhz": 2437, "signal": -50},
    ]
    assert reduce_own(scan, "2.4g", index) == (("ap", None), ("gw", -62))
    assert reduce_own("junk", "2.4g", index) == ()


def test_mutual_needs_one_scan_and_takes_the_stronger_direction():
    a, b = radio("a", "p", "2.4g", 1), radio("b", "p", "2.4g", 1)
    store = NeighbourStore()
    assert mutual(store, a, b, 10.0) == (False, None)
    store.put(a.key, (), 5.0, (("b", -72),))
    assert mutual(store, a, b, 10.0) == (True, -72)
    store.put(b.key, (), 6.0, (("a", -66),))
    assert mutual(store, b, a, 10.0) == (True, -66)
    store.put(a.key, (), 7.0, ())
    store.put(b.key, (), 7.0, ())
    assert mutual(store, a, b, 10.0) == (True, None)
    assert mutual(store, a, b, 30 * 24 * 3600.0) == (False, None), "too old"


def test_pairs_without_a_scan_are_unknown_never_harmless():
    a, b, c = (radio(n, "p", "2.4g", 1) for n in "abc")
    plan = fleet_plan([a, b, c])
    out = measured_pairs(plan, [a, b, c], None)
    assert out["counts"]["unknown"] == len(out["pairs"]) == 3
    assert out["harmless"] == 0 and out["measured"] == 0
    heard = {frozenset("ab"): (True, -60), frozenset("ac"): (True, None)}
    out = measured_pairs(
        plan,
        [a, b, c],
        lambda x, y: heard.get(frozenset((x.router, y.router)), (False, None)),
    )
    assert out["counts"] == {"strong": 1, "medium": 0, "weak": 0, "not_heard": 1, "unknown": 1}
    assert out["harmless"] == 1 and out["measured"] == 2
    assert out["pairs"][0]["heard"] == "strong", "the worst pair comes first"


def test_width_advice_names_wide_24_radios_and_the_narrower_band():
    wide = radio("a", "p", "2.4g", 1, 40)
    assert width_advice({"bands": []}, [wide, radio("b", "p", "2.4g", 6)]) == [
        {"area": "width", "kind": "narrow_24", "band": "2.4g", "radios": ["a p"]}
    ]
    fleet = _Fleet()
    try:
        _real_fleet(fleet)
        out = wifi_tuning_output(fleet.hass, now=1000.0)
    finally:
        fleet.stop()
    (advice,) = [a for a in out["advice"] if a["kind"] == "narrow_band"]
    assert (advice["band"], advice["width_mhz"]) == ("5g", 80)
    assert (advice["today"], advice["instead_of"], advice["left"]) == (7, 5, 2)
    assert len(advice["moves"]) == 4 and all(m["dfs"] for m in advice["moves"])
    assert out["measured"]["counts"]["unknown"] == out["conflicts"] == 11
    assert "entry_id" not in json.dumps(out)


def test_power_advice_spread_and_loud_pairs_that_hear_each_other():
    a, b, c = (radio(n, "p", "2.4g", 1) for n in "abc")
    plan = fleet_plan([a, b, c])
    power = {a.key: 23, b.key: 20, c.key: 14}
    out = power_advice(plan, [a, b, c], power, None)
    assert [x["kind"] for x in out] == ["power_spread"]
    assert (out[0]["min_dbm"], out[0]["max_dbm"]) == (14, 23)
    assert out[0]["radios"][0] == "a p: 23 dBm"
    loud = power_advice(plan, [a, b, c], power, lambda x, y: (True, -55))
    pairs = [x for x in loud if x["kind"] == "power_cochannel"]
    assert [x["radios"] for x in pairs] == [["a p: 23 dBm", "b p: 20 dBm"]]
    # no reading, a bool, zero: left out; one radio alone is no comparison
    assert power_advice(plan, [a, b, c], {a.key: None, b.key: True, c.key: 0}, None) == []
    assert power_advice(plan, [a, b, c], {a.key: 23}, None) == []


def test_roaming_advice_only_when_the_picture_is_known_and_mixed():
    ok, missing = "ok", "not_available"
    assert roaming_advice({}) == []
    assert roaming_advice({"a": ("A", ok), "b": ("B", ok)}) == []
    assert roaming_advice({"a": ("A", missing), "b": ("B", missing)}) == []
    assert roaming_advice({"a": ("A", ok), "b": ("B", "pending")}) == []
    assert roaming_advice({"a": ("A", ok), "b": ("B", missing), "c": ("C", None)}) == []
    assert roaming_advice({"a": ("A", ok), "b": ("B", missing)}) == [
        {"area": "roaming", "kind": "usteer_partial", "with": ["A"], "without": ["B"]}
    ]


def test_fleet_output_reads_power_usteer_and_scans_of_the_routers():
    fleet = _Fleet()
    try:
        _real_fleet(fleet)
        for i, entry in enumerate(fleet.entries):
            data = entry.runtime_data.coordinator.data
            for iface in data.ap_interfaces:
                iface["txpower"] = 23 if i == 0 else 14
            data.client_stability = {"usteer": "ok" if i == 1 else "not_available"}
        store = async_get_neighbour_store(fleet.hass)
        gw, ap2 = fleet.entries[0], fleet.entries[1]
        store.put((gw.entry_id, "phy0"), (), 900.0, ((ap2.entry_id, -58),))
        out = wifi_tuning_output(fleet.hass, now=1000.0)
    finally:
        fleet.stop()
    kinds = [a["kind"] for a in out["advice"]]
    assert kinds.count("power_spread") == 2, "both bands"
    assert "usteer_partial" in kinds
    partial = next(a for a in out["advice"] if a["kind"] == "usteer_partial")
    assert len(partial["with"]) == 1 and len(partial["without"]) == 6
    assert out["measured"]["counts"]["strong"] == 1
    assert out["measured"]["pairs"][0]["signal_dbm"] == -58


def test_balance_output_without_anything_known_is_quiet():
    a, b = radio("a", "p", "2.4g", 1), radio("b", "p", "2.4g", 6)
    out = balance_output(fleet_plan([a, b]), [a, b])
    assert out == {
        "measured": {
            "pairs": [],
            "counts": {"strong": 0, "medium": 0, "weak": 0, "not_heard": 0, "unknown": 0},
            "harmless": 0,
            "measured": 0,
        },
        "advice": [],
    }


def _flags(r: bool = False, k: bool = False, v: bool = False, domain: str = "") -> dict:
    return {"r": r, "k": k, "v": v, "domain": domain}


def test_roaming_settings_differ_only_within_one_network():
    same = {
        "home": [("a", _flags(r=True)), ("b", _flags(r=True))],
        "guest": [("a", _flags()), ("b", _flags()), ("c", None)],
    }
    assert roaming_settings_advice(same) == []
    mixed = {
        "home": [("a", _flags(r=True, v=True)), ("b", _flags(v=True)), ("c", None)],
        "iot": [("a", _flags(r=True)), ("a", _flags()), ("b", _flags())],
    }
    (advice,) = roaming_settings_advice(mixed)
    assert (advice["setting"], advice["networks"]) == ("r", 1)
    assert (advice["with"], advice["without"]) == (["a"], ["b"])
    assert "home" not in json.dumps(advice)


def test_fast_roaming_needs_one_mobility_domain():
    networks = {"home": [("a", _flags(r=True, domain="a1b2")), ("b", _flags(r=True))]}
    (advice,) = roaming_settings_advice(networks)
    assert (advice["kind"], advice["routers"]) == ("roaming_domain", ["a", "b"])


def test_own_name_counts_as_own_only_while_an_address_is_missing():
    scan = [
        {"bssid": "02:aa:bb:cc:dd:01", "mhz": 2412, "channel": 1, "ssid": "home"},
        {"bssid": "12:11:22:33:44:55", "mhz": 2412, "channel": 1, "ssid": "other"},
    ]
    assert len(reduce_scan(scan, "2.4g", frozenset())) == 2
    assert len(reduce_scan(scan, "2.4g", frozenset(), frozenset({"home"}))) == 1


def test_roaming_settings_come_with_the_wifi_config():
    from unittest.mock import MagicMock

    from custom_components.openwrt_router.api import OpenWrtAPI

    api = OpenWrtAPI(
        host="192.0.2.1",
        port=443,
        username="root",
        password="x",
        session=MagicMock(),
    )

    values = {
        "radio0": {".type": "wifi-device", "band": "2g"},
        "ap": {
            ".type": "wifi-iface",
            "device": "radio0",
            "ssid": "home",
            "ieee80211r": "1",
            "bss_transition": "1",
            "mobility_domain": "A1B2",
        },
        "sta": {".type": "wifi-iface", "device": "radio0", "ssid": "x", "mode": "sta"},
    }
    ap, sta = api._parse_uci_wireless(values)
    assert _flags(r=True, v=True, domain="a1b2").items() <= ap["roaming"].items()
    assert "roaming" not in sta


def test_a_router_in_maintenance_is_held_and_settings_are_compared():
    from unittest.mock import MagicMock, patch

    fleet = _Fleet()
    engine = MagicMock()
    try:
        _real_fleet(fleet)
        for i, entry in enumerate(fleet.entries):
            entry.runtime_data.coordinator.data.wifi_radios = [
                {"ssid": "home", "enabled": True, "roaming": _flags(k=i == 0)}
            ]
        free = wifi_tuning_output(fleet.hass, now=1000.0)
        held = next(s["router"] for s in free["steps"] if s["class"] == "admin")
        ids = {e.title: e.entry_id for e in fleet.entries}
        engine.in_maintenance.side_effect = lambda e: e == ids[held]
        with patch(
            "custom_components.openwrt_router.net_engine.async_get_engine",
            return_value=engine,
        ):
            out = wifi_tuning_output(fleet.hass, now=1000.0)
    finally:
        fleet.stop()
    assert not any("router_held" in s["reasons"] for s in free["steps"])
    mine = [s for s in out["steps"] if s["router"] == held]
    assert mine and any("router_held" in s["reasons"] for s in mine)
    assert not any(s["class"] == "auto" for s in mine)
    (mixed,) = [a for a in out["advice"] if a["kind"] == "roaming_mixed"]
    assert mixed["setting"] == "k" and len(mixed["with"]) == 1
