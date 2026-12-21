"""test_channel_suggest_v15912.py — the fleet channel suggestion (display only).

1.59.12 (plan docs/plans/2026-12-21-wlan-funkanalyse-last.md, V5): one
suggestion per band, computed from the poll data the integration already
has (zero extra router calls):

* fewest avoidable overlaps first, then fewest changed radios;
* mesh partners keep one shared channel;
* only channels the radio can use according to existing data; without such
  data the suggestion is marked unverified ("allowed channels unknown");
* DFS channels are never shown as safe (``dfs`` on every DFS assignment);
* the width alternative (80 instead of 160 MHz) with its remaining
  conflicts;
* display only: no write path, no "apply".

Not proven here: that a router accepts the channel, regulatory limits of
the country, neighbour networks, the real air.
"""

from __future__ import annotations

import inspect
from typing import Any

import channel_plan_fleet_case as case

from custom_components.openwrt_router import channel_suggest
from custom_components.openwrt_router.channel_plan import (
    BAND_5,
    BAND_24,
    DFS_FIRST_CHANNEL,
    DFS_LAST_CHANNEL,
    Radio,
    radios_from_ap_interfaces,
)
from custom_components.openwrt_router.channel_suggest import fleet_plan, suggest_band


def _iface(phy: str, channel: int, htmode: str = "HE20") -> dict[str, Any]:
    band = "2.4g" if channel <= 14 else "5g"
    freq = 2407 + 5 * channel if band == "2.4g" else 5000 + 5 * channel
    return {
        "ifname": f"{phy}-ap0",
        "mode": "Master",
        "channel": channel,
        "frequency": freq,
        "htmode": htmode,
        "phy": phy,
    }


def _radios(**routers: list[dict[str, Any]]) -> list[Radio]:
    out: list[Radio] = []
    for name, ifaces in routers.items():
        out += radios_from_ap_interfaces(name, name, ifaces)
    return out


def _by_router(suggestion) -> dict[str, dict[str, Any]]:
    return {a["router"]: a for a in suggestion.as_attr()["radios"]}


def _real() -> list[Radio]:
    out: list[Radio] = []
    for role in case.ROUTERS:
        out += radios_from_ap_interfaces(role, role, case.ap_interfaces(role))
    return out


def _real_mesh() -> frozenset[frozenset[tuple[str, str]]]:
    return frozenset({frozenset({("ap4", "phy0"), ("ap6", "phy1")})})


class TestSuggestBand:
    def test_24_ghz_uses_1_6_11_only(self):
        radios = _radios(
            a=[_iface("phy0", 3)], b=[_iface("phy0", 3)], c=[_iface("phy0", 4)]
        )
        result = suggest_band(radios, BAND_24)
        assert result.conflicts == 0
        assert {a["channel"] for a in result.as_attr()["radios"]} == {1, 6, 11}

    def test_fewest_changes_keeps_a_good_plan(self):
        radios = _radios(
            a=[_iface("phy0", 1)], b=[_iface("phy0", 6)], c=[_iface("phy0", 11)]
        )
        result = suggest_band(radios, BAND_24)
        assert result.conflicts == 0
        assert not any(a["changed"] for a in result.as_attr()["radios"])

    def test_known_allowed_channels_are_respected(self):
        radios = _radios(a=[_iface("phy0", 1)], b=[_iface("phy0", 1)])
        allowed = {
            ("a", "phy0", BAND_24): frozenset({1}),
            ("b", "phy0", BAND_24): frozenset({1, 6}),
        }
        result = suggest_band(radios, BAND_24, allowed=allowed)
        by = _by_router(result)
        assert (by["a"]["channel"], by["b"]["channel"]) == (1, 6)
        assert result.verified is True
        assert all(a["allowed_known"] for a in result.as_attr()["radios"])

    def test_unknown_allowed_channels_mark_the_suggestion_unverified(self):
        radios = _radios(a=[_iface("phy0", 1)], b=[_iface("phy0", 1)])
        allowed = {("a", "phy0", BAND_24): frozenset({1, 6, 11})}
        result = suggest_band(radios, BAND_24, allowed=allowed)
        assert result.verified is False
        assert _by_router(result)["b"]["allowed_known"] is False
        assert result.as_attr()["note"] == channel_suggest.NOTE_ALLOWED_UNKNOWN

    def test_dfs_is_never_safe(self):
        radios = _radios(
            a=[_iface("phy1", 36, "HE80")],
            b=[_iface("phy1", 36, "HE80")],
            c=[_iface("phy1", 36, "HE80")],
        )
        result = suggest_band(radios, BAND_5)
        assert result.conflicts == 0
        for item in result.as_attr()["radios"]:
            in_dfs = any(
                DFS_FIRST_CHANNEL <= ch <= DFS_LAST_CHANNEL
                for ch in item["subchannels"]
            )
            assert item["dfs"] is in_dfs
            assert "safe" not in item
        assert sum(item["dfs"] for item in result.as_attr()["radios"]) >= 2

    def test_mesh_partners_keep_one_channel(self):
        radios = _radios(
            a=[_iface("phy0", 11)],
            b=[_iface("phy0", 11)],
            c=[_iface("phy0", 11)],
            d=[_iface("phy0", 11)],
        )
        mesh = frozenset({frozenset({("a", "phy0"), ("b", "phy0")})})
        result = suggest_band(radios, BAND_24, mesh_pairs=mesh)
        by = _by_router(result)
        assert by["a"]["channel"] == by["b"]["channel"]
        assert len({by["a"]["channel"], by["c"]["channel"], by["d"]["channel"]}) == 3
        assert result.conflicts == 0

    def test_width_cap(self):
        radios = _radios(
            a=[_iface("phy1", 36, "HE160")], b=[_iface("phy1", 100, "HE160")]
        )
        capped = suggest_band(radios, BAND_5, max_width=80)
        assert {a["width_mhz"] for a in capped.as_attr()["radios"]} == {80}


class TestFleetPlan:
    def test_width_variant_only_when_a_radio_is_wider_than_80(self):
        narrow = fleet_plan(
            _radios(a=[_iface("phy1", 36, "HE80")], b=[_iface("phy1", 36, "HE80")])
        )
        band = next(b for b in narrow["bands"] if b["band"] == BAND_5)
        assert band["width_variant"] is None
        wide = fleet_plan(
            _radios(a=[_iface("phy1", 36, "HE160")], b=[_iface("phy1", 36, "HE160")])
        )
        band = next(b for b in wide["bands"] if b["band"] == BAND_5)
        assert band["width_variant"]["width_mhz"] == 80

    def test_real_fleet(self):
        plan = fleet_plan(_real(), mesh_pairs=_real_mesh())
        assert (plan["conflicts"], plan["avoidable"], plan["unavoidable"]) == (11, 2, 9)
        bands = {b["band"]: b for b in plan["bands"]}
        b24, b5 = bands[BAND_24], bands[BAND_5]
        assert (b24["conflicts"], b24["minimum"], b24["avoidable"]) == (4, 4, 0)
        assert (b5["conflicts"], b5["minimum"], b5["avoidable"]) == (7, 5, 2)
        # 2.4 GHz is at its minimum: nothing to change
        assert not any(r["changed"] for r in b24["suggestion"]["radios"])
        assert b5["suggestion"]["conflicts"] == 5
        assert b5["width_variant"]["conflicts"] == 2
        for band in (b24, b5):
            assert band["verified"] is False  # no freqlist anywhere
        for item in b5["suggestion"]["radios"] + b5["width_variant"]["radios"]:
            in_dfs = any(
                DFS_FIRST_CHANNEL <= ch <= DFS_LAST_CHANNEL
                for ch in item["subchannels"]
            )
            assert item["dfs"] is in_dfs
        # mesh partners together in the suggestion
        mesh = {
            (r["router"], r["channel"])
            for r in b24["suggestion"]["radios"]
            if r["router"] in case.MESH_PAIR
        }
        assert len({ch for _r, ch in mesh}) == 1

    def test_finding_flags_match_the_counts(self):
        plan = fleet_plan(_real(), mesh_pairs=_real_mesh())
        conflicts = [f for f in plan["findings"] if "band_at_minimum" in f]
        assert len(conflicts) == plan["conflicts"]
        # no single pair is called unavoidable (1.59.13): only the band
        assert not any("unavoidable" in f for f in plan["findings"])
        # 2.4 GHz at its minimum: its findings are information
        assert all(f["band_at_minimum"] for f in conflicts if f["band"] == BAND_24)
        # 5 GHz has avoidable conflicts: its findings stay on the issue
        assert not any(f["band_at_minimum"] for f in conflicts if f["band"] == BAND_5)


class TestDisplayOnly:
    def test_module_has_no_io(self):
        source = inspect.getsource(channel_suggest)
        for word in ("import aiohttp", "from .api", "hass", "async def", "_call("):
            assert word not in source, word

    def test_route_is_read_only(self):
        from custom_components.openwrt_router.rf_views import (
            RF_VIEWS,
            RfChannelPlanView,
        )

        assert RfChannelPlanView in RF_VIEWS
        for method in ("post", "put", "patch", "delete"):
            assert not hasattr(RfChannelPlanView, method), method


class TestSearchBudget:
    def test_budget_hit_counts_every_conflict_as_avoidable(self, monkeypatch):
        """No proven minimum: one hint too many rather than one too few."""
        monkeypatch.setattr(channel_suggest, "SEARCH_NODE_LIMIT", 5)
        channel_suggest._suggest_cached.cache_clear()
        radios = [Radio(f"b{i}", f"b{i}", "phy0", BAND_24, 1, 20, 1) for i in range(5)]
        plan = fleet_plan(radios)
        band = plan["bands"][0]
        assert band["suggestion"]["exact"] is False
        assert (band["conflicts"], band["minimum"], band["avoidable"]) == (10, 0, 10)
        channel_suggest._suggest_cached.cache_clear()
