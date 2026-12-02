"""Master router, package P1: the pure logic of follow_model.py.

Plan docs/plans/2026-12-01-master-router.md, test 1: the network matching
(F10: SSID, band-exact where the master has the band, SSID-wide otherwise),
the AP filter (STA/mesh never a target), the iwinfo path (no UCI section,
not switchable), the uplink detection (AK6), the fleet rules (F9: several
masters, no chains, a follower follows at most one master, managed
switches out) and the options read defensively. The last part runs the
real api and coordinator of ``full_router_kit`` (rpcd-faithful Wi-Fi) and
pins what the model sees on the UCI and on the iwinfo path.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import full_router_kit as kit
import pytest
from test_wifi_switch_ids_v1492 import _registry

from custom_components.openwrt_router import follow_model as fm
from custom_components.openwrt_router.const import (
    OPTION_FOLLOW_CATCH_UP,
    OPTION_FOLLOW_FOLLOWERS,
    OPTION_FOLLOW_MASTER_ENABLED,
    OPTION_FOLLOW_NETWORKS,
)

R = fm.FollowResult


def radio(
    section: str,
    ssid: str,
    band: str,
    *,
    enabled: bool = True,
    ifname: str = "",
    mode: str | None = "ap",  # what the UCI path reports (1.55.0); None: no key
    guest: bool = False,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "uci_section": section,
        "ifname": ifname,
        "ssid": ssid,
        "band": band,
        "enabled": enabled,
        "is_guest": guest,
    }
    if mode is not None:
        out["mode"] = mode
    return out


def nets(*radios: dict[str, Any], ap=(), sta=()) -> list[fm.WifiNet]:
    return fm.ap_networks(radios, ap, sta)


# --- matching (F10) ---------------------------------------------------------------


GUEST_MASTER = nets(radio("guest_2g", "Gast", "2.4g", guest=True))
HOME_MASTER = nets(radio("home_2g", "Home", "2.4g"), radio("home_5g", "Home", "5g"))


def test_guest_only_on_2g_at_the_master_switches_both_bands_of_a_follower() -> None:
    follower = nets(radio("g24", "Gast", "2.4g"), radio("g5", "Gast", "5g"))
    bands = fm.master_bands(GUEST_MASTER, "Gast")
    assert bands == {"2.4g"}
    got = fm.match_targets("Gast", "2.4g", bands, follower)
    assert [n.uci_section for n in got] == ["g24", "g5"]


def test_home_split_by_band_switches_only_the_same_band() -> None:
    follower = nets(radio("h24", "Home", "2.4g"), radio("h5", "Home", "5g"))
    bands = fm.master_bands(HOME_MASTER, "Home")
    assert [n.uci_section for n in fm.match_targets("Home", "5g", bands, follower)] == [
        "h5"
    ]
    assert [
        n.uci_section for n in fm.match_targets("Home", "2.4g", bands, follower)
    ] == ["h24"]


def test_a_follower_band_the_master_lacks_follows_ssid_wide() -> None:
    follower = nets(radio("h6", "Home", "6g"), radio("h5", "Home", "5g"))
    bands = fm.master_bands(HOME_MASTER, "Home")
    got = fm.match_targets("Home", "5g", bands, follower)
    assert [n.uci_section for n in got] == ["h6", "h5"]
    # the 2.4 GHz change reaches the 6 GHz net too (master has no 6 GHz)
    got = fm.match_targets("Home", "2.4g", bands, follower)
    assert [n.uci_section for n in got] == ["h6"]


def test_the_ssid_is_compared_exactly() -> None:
    follower = nets(radio("a", "gast", "2.4g"), radio("b", "Gast ", "2.4g"))
    assert fm.match_targets("Gast", "2.4g", {"2.4g"}, follower) == []


def test_a_missing_network_is_not_present_and_no_fault() -> None:
    plan = fm.plan_follower(
        "Gast", "2.4g", False, {"2.4g"}, nets(radio("h", "H", "5g"))
    )
    assert plan == fm.FollowerPlan(R.NOT_PRESENT)
    assert R.NOT_PRESENT not in fm.ISSUE_RESULTS


def test_plan_switches_only_what_differs() -> None:
    follower = nets(
        radio("g24", "Gast", "2.4g", enabled=False), radio("g5", "Gast", "5g")
    )
    plan = fm.plan_follower("Gast", "2.4g", False, {"2.4g"}, follower)
    assert plan.result is R.PENDING
    assert [n.uci_section for n in plan.to_switch] == ["g5"]
    done = fm.plan_follower(
        "Gast", "2.4g", True, {"2.4g"}, nets(radio("g", "Gast", "2.4g"))
    )
    assert done == fm.FollowerPlan(R.UNCHANGED)


def test_iwinfo_radios_without_section_are_not_switchable() -> None:
    follower = nets(radio("", "Gast", "2.4g", ifname="phy0-ap1", mode="Master"))
    assert [n.switchable for n in follower] == [False]
    plan = fm.plan_follower("Gast", "2.4g", False, {"2.4g"}, follower)
    assert plan.result is R.NOT_SWITCHABLE and plan.to_switch == ()
    # on the iwinfo path a network that is off is not listed at all
    plan = fm.plan_follower("Gast", "2.4g", True, {"2.4g"}, [], has_any_section=False)
    assert plan.result is R.NOT_SWITCHABLE
    assert R.NOT_SWITCHABLE in fm.ISSUE_RESULTS


def test_sync_state_reads_without_switching() -> None:
    follower = nets(radio("g", "Gast", "2.4g"))
    assert fm.sync_state("Gast", "2.4g", True, {"2.4g"}, follower) is (
        fm.SyncState.IN_SYNC
    )
    assert fm.sync_state("Gast", "2.4g", False, {"2.4g"}, follower) is (
        fm.SyncState.DIFFERS
    )
    assert fm.sync_state("Gast", "2.4g", False, {"2.4g"}, None) is (
        fm.SyncState.OFFLINE
    )
    assert fm.sync_state("X", "2.4g", False, {"2.4g"}, follower) is (
        fm.SyncState.NOT_PRESENT
    )


# --- AP filter and uplinks (AK6) ----------------------------------------------------


def test_a_sta_uplink_with_the_same_ssid_is_never_a_target() -> None:
    # UCI path: each radio carries its configured mode (1.55.0)
    radios = [radio("ap_gast", "Gast", "5g"), radio("uplink", "Gast", "5g", mode="sta")]
    got = fm.ap_networks(radios, [], [])
    assert [n.uci_section for n in got] == ["ap_gast"]
    # a radio without a mode key: the AP list (uci get) decides for its section
    radios = [
        radio("ap_gast", "Gast", "5g", mode=None),
        radio("uplink", "Gast", "5g", mode=None),
    ]
    ap = [
        {"uci_section": "ap_gast", "mode": "ap"},
        {"uci_section": "uplink", "mode": "sta"},
    ]
    assert [n.uci_section for n in fm.ap_networks(radios, ap, [])] == ["ap_gast"]
    # iwinfo / network.wireless paths: the mode on the radio itself
    for mode in ("Client", "sta", "mesh", "wds-sta", "Monitor", "adhoc", "Mesh Point"):
        assert fm.ap_networks([radio("", "Gast", "5g", ifname="x", mode=mode)]) == []
    for mode in ("Master", "ap", "AP"):
        assert len(fm.ap_networks([radio("s", "G", "5g", mode=mode)])) == 1


def test_no_known_ap_mode_means_never_switched() -> None:
    # in doubt the network is left out (review 2026-12-02, finding 1b)
    for mode in (None, "", "  "):
        assert fm.ap_networks([radio("s", "G", "5g", mode=mode)]) == []
    # an AP list entry without a mode proves nothing either
    assert (
        fm.ap_networks([radio("s", "G", "5g", mode=None)], [{"uci_section": "s"}]) == []
    )


# The four ways a STA or mesh section slipped through before (review finding
# 1): each time the STA list does not name the section, its own mode does.
_UPLINK_RADIOS = (
    radio("guest", "Gast", "2.4g"),
    radio("sta_up", "Gast", "5g", mode="sta"),
    radio("mesh_laden", "", "5g", mode="mesh"),
)


def test_wifi_rf_on_kernel_names_in_the_sta_list() -> None:
    sta = [{"ifname": "phy1-sta0", "ssid": "Gast"}]  # per-device iwinfo names
    got = fm.ap_networks(_UPLINK_RADIOS, [], sta)
    assert [n.uci_section for n in got] == ["guest"]


def test_a_disabled_sta_section_is_never_a_target() -> None:
    radios = (
        radio("guest", "Gast", "2.4g"),
        radio("sta_up", "Gast", "5g", mode="sta", enabled=False),
    )
    # the UCI STA fallback skips disabled sections: the STA list is empty
    got = fm.ap_networks(radios, [], [])
    assert [n.uci_section for n in got] == ["guest"]
    assert fm.uplink_ssids(radios) == {"Gast"}


def test_a_disabled_mesh_section_is_never_a_target() -> None:
    radios = (
        radio("guest", "Gast", "2.4g"),
        radio("mesh_laden", "", "5g", mode="mesh", enabled=False),
    )
    assert [n.uci_section for n in fm.ap_networks(radios, [], [])] == ["guest"]


def test_an_empty_sta_read_lets_no_uplink_through() -> None:
    # coordinator: a failed STA read sets sta_interfaces = []
    got = fm.ap_networks(_UPLINK_RADIOS, [], [])
    assert [n.uci_section for n in got] == ["guest"]


def test_the_uci_parser_reports_the_mode_without_any_extra_call() -> None:
    # one "uci get wireless" answer like ap4/ap6: an AP, a disabled STA and a
    # mesh section without ssid (mode mesh, mesh_id)
    api = kit.make_api([])
    values = {
        "radio0": {".type": "wifi-device", ".index": 0, "band": "2g"},
        "radio1": {".type": "wifi-device", ".index": 1, "band": "5g"},
        "guest": {
            ".type": "wifi-iface",
            ".index": 2,
            "device": "radio0",
            "mode": "ap",
            "ssid": "Gast",
        },
        "default_radio1": {
            ".type": "wifi-iface",
            ".index": 3,
            "device": "radio1",
            "ssid": "Home",
        },
        "sta_up": {
            ".type": "wifi-iface",
            ".index": 4,
            "device": "radio1",
            "mode": "sta",
            "ssid": "Home",
            "disabled": "1",
        },
        "mesh_laden": {
            ".type": "wifi-iface",
            ".index": 5,
            "device": "radio1",
            "mode": "mesh",
            "mesh_id": "laden",
        },
    }
    radios = api._parse_uci_wireless(values)
    assert [(r["uci_section"], r["mode"]) for r in radios] == [
        ("guest", "ap"),
        ("default_radio1", "ap"),  # no mode option: the UCI default
        ("sta_up", "sta"),
        ("mesh_laden", "mesh"),
    ]
    got = fm.ap_networks(radios, [], [])
    assert [n.uci_section for n in got] == ["guest", "default_radio1"]
    assert fm.uplink_ssids(radios) == {"Home"}


def test_radios_without_section_and_ifname_are_skipped_like_the_switches() -> None:
    assert fm.ap_networks([radio("", "G", "5g"), "junk", None]) == []


def test_uplink_ssids_come_from_sta_and_non_ap_modes() -> None:
    assert fm.uplink_ssids(
        [
            radio("u", "Up2", "5g", mode="sta"),
            radio("a", "Home", "5g"),
            radio("n", "NoMode", "5g", mode=None),  # unknown: no uplink proof
        ],
        [{"uci_section": "x", "mode": "mesh", "ssid": "Mesh"}],
        [{"ifname": "phy1-sta0", "ssid": "Up1"}, {"ifname": "y"}],
    ) == {"Up1", "Up2", "Mesh"}
    assert fm.uplinks_of(None) == set()
    assert fm.networks_of(None) == []


# --- options ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "options",
    [
        None,
        {},
        MagicMock(),
        {OPTION_FOLLOW_MASTER_ENABLED: "true"},
        {OPTION_FOLLOW_MASTER_ENABLED: 1},
    ],
)
def test_only_a_real_true_switches_the_master_on(options: Any) -> None:
    cfg = fm.master_config(options)
    assert cfg.enabled is False and cfg.active is False


def test_master_config_reads_lists_defensively() -> None:
    cfg = fm.master_config(
        {
            OPTION_FOLLOW_MASTER_ENABLED: True,
            OPTION_FOLLOW_FOLLOWERS: ["b", "", "b", 3, "c"],
            OPTION_FOLLOW_NETWORKS: "Gast",  # not a list
            OPTION_FOLLOW_CATCH_UP: False,
        }
    )
    assert cfg == fm.MasterConfig(True, ("b", "c"), (), False)
    assert not cfg.active  # no network
    assert fm.master_config({OPTION_FOLLOW_MASTER_ENABLED: True}).catch_up is True


# --- fleet rules (F9) ---------------------------------------------------------------


def cfg(*followers: str, nets_: tuple[str, ...] = ("Gast",), on: bool = True):
    return fm.MasterConfig(on, followers, nets_)


def test_several_masters_each_with_own_followers() -> None:
    groups = fm.follow_groups({"a": cfg("b", "c"), "d": cfg("e"), "b": cfg()})
    assert groups.followers == {"a": ("b", "c"), "d": ("e",)}
    assert groups.master_of == {"b": "a", "c": "a", "e": "d"}
    assert groups.is_master("a") and not groups.is_master("b")


def test_no_chains_a_master_never_follows() -> None:
    groups = fm.follow_groups({"a": cfg("b", "c"), "b": cfg("d")})
    assert groups.followers == {"a": ("c",), "b": ("d",)}
    assert ("a", "b", "is_master") in groups.dropped
    # a loop a<->b ends with both masters and no follower between them
    loop = fm.follow_groups({"a": cfg("b"), "b": cfg("a")})
    assert loop.followers == {} and loop.master_of == {}


def test_a_follower_claimed_twice_follows_neither() -> None:
    groups = fm.follow_groups({"a": cfg("x", "y"), "b": cfg("x")})
    assert groups.followers == {"a": ("y",)}
    assert {d[2] for d in groups.dropped} == {"claimed_twice"}


def test_self_unknown_and_inactive_masters_are_dropped() -> None:
    groups = fm.follow_groups(
        {
            "a": cfg("a", "gone", "b"),
            "off": cfg("c", on=False),
            "n": cfg("c", nets_=()),
        },
        routers={"a", "b", "c", "off", "n"},
    )
    assert groups.followers == {"a": ("b",)}
    assert ("a", "a", "self") in groups.dropped
    assert ("a", "gone", "unknown") in groups.dropped
    # an inactive master claims nobody
    assert "c" not in groups.master_of


# --- dialog helpers (P3) ------------------------------------------------------------


def views() -> list[fm.RouterView]:
    return [
        fm.RouterView("gw", config=cfg()),
        fm.RouterView("ap1"),
        fm.RouterView("ap2"),
        fm.RouterView("switch", is_router=False),
        fm.RouterView("dead", loaded=False),
        fm.RouterView("m2", config=cfg("ap3")),
        fm.RouterView("ap3"),
    ]


def test_selectable_followers_leave_out_what_ak1_names() -> None:
    assert fm.selectable_followers("gw", views()) == ["ap1", "ap2"]
    # m2's own view: its follower ap3 stays selectable for it
    assert fm.selectable_followers("m2", views()) == ["gw", "ap1", "ap2", "ap3"]
    # a stored follower that is not loaded stays (review finding 7)
    assert fm.selectable_followers("gw", views(), keep=["dead", "switch", "m2"]) == [
        "ap1",
        "ap2",
        "dead",
    ]
    assert fm.validate_master_setup("gw", ["dead"], ["G"], views(), set()) == {
        OPTION_FOLLOW_FOLLOWERS: fm.ERROR_FOLLOWER_NOT_SELECTABLE
    }
    assert (
        fm.validate_master_setup("gw", ["dead"], ["G"], views(), set(), keep=["dead"])
        == {}
    )


def test_validation_errors() -> None:
    ok = fm.validate_master_setup("gw", ["ap1"], ["Gast"], views(), {"Up"})
    assert ok == {}
    assert fm.validate_master_setup("gw", [], [], views(), set()) == {
        OPTION_FOLLOW_FOLLOWERS: fm.ERROR_NO_FOLLOWERS,
        OPTION_FOLLOW_NETWORKS: fm.ERROR_NO_NETWORKS,
    }
    assert fm.validate_master_setup("gw", ["ap3"], ["Up"], views(), {"Up"}) == {
        OPTION_FOLLOW_FOLLOWERS: fm.ERROR_FOLLOWER_NOT_SELECTABLE,
        OPTION_FOLLOW_NETWORKS: fm.ERROR_UPLINK_NETWORK,
    }
    # ap3 follows m2: it cannot become a master itself
    got = fm.validate_master_setup("ap3", ["ap1"], ["Gast"], views(), set())
    assert got == {"base": fm.ERROR_MASTER_IS_FOLLOWER}


def test_network_offer_and_guest_preselection() -> None:
    master = nets(
        radio("h", "Home", "2.4g"),
        radio("h5", "Home", "5g"),
        radio("g", "Gast", "2.4g", guest=True),
        radio("i", "IoT", "5g"),
    )
    assert fm.offered_networks(master) == ["Home", "Gast", "IoT"]
    assert fm.default_networks(master) == ["Gast"]


# --- the rpcd-faithful router model -------------------------------------------------


async def _polled(*, iwinfo_flat: bool) -> Any:
    hass, _, _ = await _registry()
    api = kit.make_api(iwinfo_flat=iwinfo_flat)
    coordinator = kit.make_coordinator(hass, api)
    _, second = await kit.full_polls(coordinator)
    return second


async def test_uci_path_networks_and_uplink_of_the_kit_gateway() -> None:
    data = await _polled(iwinfo_flat=False)
    got = [(n.uci_section, n.ssid, n.band, n.enabled) for n in fm.networks_of(data)]
    # the STA section "uplink" is gone, everything else switchable
    assert got == [
        ("lan_2g", "Home", "2.4g", True),
        ("lan_5g", "Home", "5g", True),
        ("iot_5g", "IoT", "5g", False),
    ]
    assert fm.uplinks_of(data) == {"up"}
    assert fm.has_any_section(data) is True


async def test_iwinfo_path_networks_carry_no_section() -> None:
    """Assumption of the plan, pinned: on the iwinfo path neither the radios
    nor the AP interfaces carry a UCI section, so nothing is switchable."""
    data = await _polled(iwinfo_flat=True)
    got = fm.networks_of(data)
    assert {n.ssid for n in got} == {"Home", "IoT"}
    assert all(not n.switchable for n in got)
    assert all(not i.get("uci_section") for i in data.ap_interfaces)
    assert fm.has_any_section(data) is False
    assert "up" in fm.uplinks_of(data)


def test_has_any_section_of_an_empty_poll() -> None:
    assert fm.has_any_section(SimpleNamespace(wifi_radios=[])) is True
