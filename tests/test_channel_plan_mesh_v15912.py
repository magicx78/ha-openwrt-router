"""test_channel_plan_mesh_v15912.py — mesh pairs and unavoidable conflicts.

1.59.12 (plan docs/plans/2026-12-21-wlan-funkanalyse-last.md, stage 2):

* Two radios linked by an 802.11s mesh have to share their channel. A pair
  only leaves the conflicts when the normal poll proves the link (one side
  lists the other's mesh MAC as an established peer) and names the radio
  that carries the mesh on both sides. Missing or unclear mesh data keeps
  the conflict, as before ("better one hint too many").
* The Repairs issue counts avoidable conflicts only: per band, the
  conflicts above the minimum that no channel choice at today's widths can
  avoid. The unavoidable ones are information (sensor attribute, panel).
* The real fleet of 2026-12-21 (``channel_plan_fleet_case``): 12 conflicts
  before; after: 0 mesh false alarms, 2 avoidable, 9 unavoidable.

Not proven here: the radios' real allowed channels (no freqlist), neighbour
networks, what the air really looks like. Every number is computed.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import channel_plan_fleet_case as case
import pytest

from custom_components.openwrt_router.channel_plan import (
    CONFLICT_TYPES,
    analyze,
)
from custom_components.openwrt_router.fleet import ChannelPlanMonitor, collect_radios


def _iface(phy: str, band: str, channel: int, htmode: str = "HE20") -> dict[str, Any]:
    freq = 2407 + 5 * channel if band == "2.4g" else 5000 + 5 * channel
    return {
        "ifname": f"{phy}-ap0",
        "mode": "Master",
        "channel": channel,
        "frequency": freq,
        "htmode": htmode,
        "phy": phy,
        "band": band,
    }


def _data(ifaces, *, wifi_radios=None, mesh_peers=None) -> Any:
    return SimpleNamespace(
        ap_interfaces=ifaces,
        sta_interfaces=[],
        wifi_radios=wifi_radios if wifi_radios is not None else [],
        mesh_peers=mesh_peers if mesh_peers is not None else [],
    )


def _entry(entry_id: str, data: Any) -> Any:
    coordinator = SimpleNamespace(last_update_success=True, data=data)
    return SimpleNamespace(
        entry_id=entry_id,
        title=entry_id,
        runtime_data=SimpleNamespace(coordinator=coordinator),
    )


class _Fleet:
    def __init__(self) -> None:
        self.hass = MagicMock()
        self.hass.data = {}
        self.entries: list[Any] = []
        self.hass.config_entries.async_loaded_entries = MagicMock(
            side_effect=lambda domain: list(self.entries)
        )
        self._p = patch("custom_components.openwrt_router.issues.ir")
        self.ir = self._p.start()
        self.monitor = ChannelPlanMonitor(self.hass)

    def set(self, **routers: Any) -> None:
        self.entries = [_entry(eid, data) for eid, data in routers.items()]

    def evaluate_all(self, rounds: int = 2) -> None:
        for _ in range(rounds):
            for entry in self.entries:
                self.monitor.evaluate(entry.entry_id)

    @property
    def placeholders(self) -> dict[str, str] | None:
        calls = self.ir.async_create_issue.call_args_list
        return calls[-1].kwargs["translation_placeholders"] if calls else None

    def stop(self) -> None:
        self._p.stop()


@pytest.fixture
def fleet():
    f = _Fleet()
    yield f
    f.stop()


# --- mesh data of two routers on 2.4 GHz channel 11 ------------------------------

MAC_A = "02:00:00:00:0a:01"
MAC_B = "02:00:00:00:0b:01"


def _uci(name: str, band: str, mode: str = "ap") -> dict[str, Any]:
    return {"name": name, "ifname": "", "band": band, "enabled": True, "mode": mode}


def _mesh_router(
    mac: str,
    peer: str,
    *,
    mesh_radio: str = "radio0",
    ap_radio: str = "radio0",
    peers: list[dict[str, Any]] | None = None,
) -> Any:
    return _data(
        [_iface("phy0", "2.4g", 11)],
        wifi_radios=[_uci(ap_radio, "2.4g"), _uci(mesh_radio, "2.4g", "mesh")],
        mesh_peers=peers
        if peers is not None
        else [{"ifname": "mesh-x", "mac": mac, "peers": [peer]}],
    )


class TestMeshPair:
    def test_verified_mesh_pair_raises_no_issue(self, fleet):
        fleet.set(a=_mesh_router(MAC_A, MAC_B), b=_mesh_router(MAC_B, MAC_A))
        fleet.evaluate_all(3)
        assert fleet.placeholders is None

    def test_one_side_seeing_the_other_is_enough(self, fleet):
        fleet.set(
            a=_mesh_router(MAC_A, MAC_B),
            b=_mesh_router(
                MAC_B, "", peers=[{"ifname": "m", "mac": MAC_B, "peers": []}]
            ),
        )
        fleet.evaluate_all(3)
        assert fleet.placeholders is None

    def test_missing_mesh_data_keeps_the_conflict(self, fleet):
        fleet.set(
            a=_data([_iface("phy0", "2.4g", 11)]), b=_data([_iface("phy0", "2.4g", 11)])
        )
        fleet.evaluate_all(2)
        assert fleet.placeholders["count"] == "1"

    def test_peer_of_nobody_in_the_fleet_keeps_the_conflict(self, fleet):
        stranger = "02:00:00:00:ee:01"
        fleet.set(a=_mesh_router(MAC_A, stranger), b=_mesh_router(MAC_B, stranger))
        fleet.evaluate_all(2)
        assert fleet.placeholders["count"] == "1"

    def test_mesh_on_a_radio_without_access_point_keeps_the_conflict(self, fleet):
        """Mesh on radio2 (no AP there), the AP radio on 11 by chance."""
        fleet.set(
            a=_mesh_router(MAC_A, MAC_B, mesh_radio="radio2"),
            b=_mesh_router(MAC_B, MAC_A),
        )
        fleet.evaluate_all(2)
        assert fleet.placeholders["count"] == "1"

    def test_two_radios_on_the_mesh_band_keep_the_conflict(self, fleet):
        """UCI path without channel: which 5 GHz radio carries the mesh is unclear."""
        two = _data(
            [_iface("phy1", "5g", 36), _iface("phy2", "5g", 36)],
            wifi_radios=[
                _uci("radio1", "5g"),
                _uci("radio2", "5g"),
                _uci("radio1", "5g", "mesh"),
            ],
            mesh_peers=[{"ifname": "m", "mac": MAC_A, "peers": [MAC_B]}],
        )
        one = _data(
            [_iface("phy1", "5g", 36)],
            wifi_radios=[_uci("radio1", "5g"), _uci("radio1", "5g", "mesh")],
            mesh_peers=[{"ifname": "m", "mac": MAC_B, "peers": [MAC_A]}],
        )
        fleet.set(a=two, b=one)
        fleet.evaluate_all(2)
        # a phy1-a phy2 (same router), a phy1-b, a phy2-b: none proven mesh
        assert fleet.placeholders["count"] == "3"

    def test_a_mac_two_routers_claim_proves_nothing(self, fleet):
        fleet.set(
            a=_mesh_router(MAC_A, MAC_B),
            b=_mesh_router(MAC_B, MAC_A),
            c=_mesh_router(MAC_B, MAC_A),
        )
        fleet.evaluate_all(2)
        # a, b, c all on 11: three pairs; b's MAC is claimed twice -> no proof
        # (minimum on 2.4 GHz for three radios is 0, all three avoidable)
        assert fleet.placeholders["count"] == "3"


# --- unavoidable conflicts -----------------------------------------------------------


class TestUnavoidable:
    def test_four_radios_on_three_channels_raise_no_issue(self, fleet):
        """1, 6, 11 and 1 again: one pair is the minimum, nothing to avoid."""
        fleet.set(
            a=_data([_iface("phy0", "2.4g", 1)]),
            b=_data([_iface("phy0", "2.4g", 6)]),
            c=_data([_iface("phy0", "2.4g", 11)]),
            d=_data([_iface("phy0", "2.4g", 1)]),
        )
        fleet.evaluate_all(3)
        assert fleet.placeholders is None

    def test_avoidable_pair_still_raises(self, fleet):
        fleet.set(
            a=_data([_iface("phy0", "2.4g", 1)]), b=_data([_iface("phy0", "2.4g", 1)])
        )
        fleet.evaluate_all(2)
        assert fleet.placeholders["count"] == "1"

    def test_count_is_avoidable_only_and_unavoidable_is_named(self, fleet):
        """Five radios on 2.4 GHz all on 1: 10 pairs, 2 unavoidable, 8 avoidable."""
        fleet.set(**{k: _data([_iface("phy0", "2.4g", 1)]) for k in "abcde"})
        fleet.evaluate_all(2)
        assert fleet.placeholders["count"] == "8"
        assert fleet.placeholders["unavoidable"] == "2"


# --- the real fleet --------------------------------------------------------------------


def _real_fleet(fleet, *, mesh: bool = True) -> None:
    fleet.set(**{role: case.poll_data(role, mesh=mesh) for role in case.ROUTERS})


class TestRealFleet:
    def test_before_twelve_conflicts(self, fleet):
        """The old evaluation (no mesh proof, every conflict counted): 12."""
        _real_fleet(fleet)
        findings = analyze(collect_radios(fleet.hass))
        conflicts = [f for f in findings if f["type"] in CONFLICT_TYPES]
        assert len(conflicts) == case.CONFLICTS_BEFORE

    def test_after_two_avoidable_nine_unavoidable_no_mesh_alarm(self, fleet):
        _real_fleet(fleet)
        fleet.evaluate_all(2)
        placeholders = fleet.placeholders
        assert placeholders["count"] == "2"
        assert placeholders["unavoidable"] == "9"
        lines = placeholders["findings"].splitlines()
        assert not any("2.4 GHz" in line for line in lines)  # 2.4 GHz: at its minimum
        assert len([line for line in lines if "(5 GHz)" in line]) == 7

    def test_mesh_pair_is_in_no_finding(self, fleet):
        from custom_components.openwrt_router.fleet import fleet_channel_plan

        _real_fleet(fleet)
        plan = fleet_channel_plan(fleet.hass)
        pairs = [
            {r["router"] for r in f["radios"]}
            for f in plan["findings"]
            if len(f["radios"]) == 2
        ]
        assert set(case.MESH_PAIR) not in pairs
        assert plan["mesh_pairs"] == [
            [
                {"router": "ap4", "radio": "phy0", "band": "2.4g", "channel": 11},
                {"router": "ap6", "radio": "phy1", "band": "2.4g", "channel": 11},
            ]
        ]
        assert (plan["avoidable"], plan["unavoidable"]) == (2, 9)

    def test_without_mesh_data_the_pair_counts_again(self, fleet):
        """Mesh data missing: ap4/ap6 counts again, as one more unavoidable pair.

        2.4 GHz: 5 conflicts; seven free radios on three channels (3/2/2)
        give at least 5 pairs, so all 5 are unavoidable. 5 GHz unchanged.
        """
        _real_fleet(fleet, mesh=False)
        fleet.evaluate_all(2)
        placeholders = fleet.placeholders
        assert placeholders["count"] == "2"
        assert placeholders["unavoidable"] == "10"


class TestSameNumbersEverywhere:
    def test_issue_and_panel_answer_match(self, fleet):
        import json

        from custom_components.openwrt_router.fleet import channel_plan_output

        _real_fleet(fleet)
        fleet.evaluate_all(2)
        out = channel_plan_output(fleet.hass)
        assert str(out["avoidable"]) == fleet.placeholders["count"]
        assert str(out["unavoidable"]) == fleet.placeholders["unavoidable"]
        assert out["measured"] is False and out["neighbours"] is False
        text = json.dumps(out)
        assert "entry_ids" not in text
        for mac in case.MESH_MAC.values():
            assert mac not in text

    def test_sensor_shows_no_mesh_pair_and_flags_the_band(self, fleet):
        from custom_components.openwrt_router.sensor import OpenWrtChannelPlanSensor

        _real_fleet(fleet)
        entry = next(e for e in fleet.entries if e.entry_id == "ap4")
        entry.runtime_data.coordinator.router_info = {}
        sensor = OpenWrtChannelPlanSensor(entry.runtime_data.coordinator, entry)
        sensor.hass = fleet.hass
        findings = sensor.extra_state_attributes["findings"]
        pairs = [{r["router"] for r in f["radios"]} for f in findings]
        assert {"ap4", "ap6"} not in pairs
        by_band = {
            f["band"]: f["band_at_minimum"] for f in findings if "band_at_minimum" in f
        }
        # ap4: 2.4 GHz has no conflict left for it (its only one was the mesh
        # pair); 5 GHz overlap with ap2 is in a band with avoidable conflicts
        assert by_band == {"5g": False}
        # state: the 5 GHz overlap plus the dfs information
        assert sensor.native_value == 2


def test_issue_texts_name_avoidable_and_unavoidable():
    import json
    from pathlib import Path

    base = Path(__file__).resolve().parents[1] / "custom_components" / "openwrt_router"
    for name in ("strings.json", "translations/en.json", "translations/de.json"):
        issue = json.loads((base / name).read_text(encoding="utf-8"))["issues"][
            "channel_plan_conflict"
        ]
        text = issue["description"]
        for placeholder in ("{count}", "{unavoidable}", "{findings}"):
            assert placeholder in text, (name, placeholder)
        assert "802.11s" in text, name
        if name.endswith("de.json"):
            assert "vermeidbare" in text and "nicht gemessen" in text
        else:
            assert "avoidable" in text and "not measured" in text
