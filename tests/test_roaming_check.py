"""Roaming check per Wi-Fi network: 802.11r/k/v settings that have to fit."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import patch

import pytest
from test_channel_plan_mesh_v15912 import _Fleet, _real_fleet

from custom_components.openwrt_router import heal_playbooks as pb
from custom_components.openwrt_router.api import _roaming_settings
from custom_components.openwrt_router.fleet import (
    roaming_check_output,
    roaming_faults,
)
from custom_components.openwrt_router.roaming_check import (
    Sender,
    check_network,
    check_networks,
    faults,
    public,
)

GOOD = {
    "ieee80211r": "1",
    "ieee80211k": "1",
    "bss_transition": "1",
    "mobility_domain": "A7E7",
    "encryption": "psk2",
    "ft_over_ds": "0",
    "ft_psk_generate_local": "1",
    "ieee80211w": "1",
    "reassociation_deadline": "1000",
}


def sender(router: str, band: str = "5g", **change: Any) -> Sender:
    config = {**GOOD, **change}
    return Sender(router, router, band, _roaming_settings(config))


def states(result: dict[str, Any]) -> dict[str, str]:
    return {c["id"]: c["state"] for c in result["checks"]}


def bad(result: dict[str, Any]) -> dict[str, list[str]]:
    return {c["id"]: c["routers"] for c in result["checks"] if c["state"] != "ok"}


USTEER = {"a": "ok", "b": "ok", "c": "ok"}


def test_one_router_has_nothing_to_compare():
    assert check_network([sender("a"), sender("a", "2.4g")], USTEER) is None
    assert check_networks({"home": [sender("a")]}, USTEER) == []


def test_everything_fits():
    result = check_network([sender("a"), sender("b"), sender("b", "2.4g")], USTEER)
    assert result["state"] == "ok"
    assert set(states(result).values()) == {"ok"}
    assert (result["senders"], result["routers"]) == (3, ["a", "b"])
    assert result["fast"] and result["neighbours"] and result["hints"]


def test_network_without_roaming_is_off_and_not_a_fault():
    plain = {"ieee80211r": "0", "ieee80211k": "0", "bss_transition": "0"}
    result = check_network([sender("a", **plain), sender("b", **plain)], USTEER)
    assert (result["state"], result["checks"]) == ("off", [])


def test_only_the_option_without_effect_is_named():
    plain = {"ieee80211r": "0", "ieee80211k": "0", "bss_transition": "0"}
    result = check_network(
        [sender("a", **plain, ieee80211v="1"), sender("b", **plain)], USTEER
    )
    assert result["state"] == "off"
    assert bad(result) == {"hint_option": ["a"]}


@pytest.mark.parametrize(
    ("change", "check", "state"),
    [
        ({"ieee80211r": "0"}, "fast_everywhere", "fault"),
        ({"mobility_domain": "1234"}, "domain", "fault"),
        ({"encryption": "sae-mixed"}, "encryption", "fault"),
        ({"ft_over_ds": "1"}, "ft_path", "hint"),
        ({"reassociation_deadline": "20000"}, "deadline", "hint"),
        ({"ieee80211w": "2"}, "mfp", "hint"),
        ({"ieee80211k": "0"}, "neighbours_everywhere", "fault"),
        ({"bss_transition": "0"}, "hints_everywhere", "fault"),
        ({"wpa_disable_eapol_key_retries": "1"}, "key_retries", "hint"),
    ],
)
def test_one_router_differs(change: dict[str, str], check: str, state: str):
    result = check_network([sender("a"), sender("b", **change)], USTEER)
    assert states(result)[check] == state
    assert result["state"] == state
    assert "b" in bad(result)[check]


def test_domain_set_on_one_router_only_is_a_hint_not_a_proven_fault():
    result = check_network([sender("a"), sender("b", mobility_domain="")], USTEER)
    assert states(result)["domain"] == "hint"


def test_an_option_that_is_not_set_is_not_compared_with_a_set_one():
    unset = {"reassociation_deadline": "", "ieee80211w": ""}
    result = check_network([sender("a"), sender("b", **unset)], USTEER)
    assert result["state"] == "ok"


def test_wpa3_with_locally_generated_keys_breaks_the_fast_change():
    wpa3 = {"encryption": "sae-mixed"}
    result = check_network([sender("a", **wpa3), sender("b", **wpa3)], USTEER)
    assert bad(result)["ft_keys"] == ["a", "b"]
    assert result["state"] == "fault"
    default = {**wpa3, "ft_psk_generate_local": ""}
    assert states(check_network([sender("a", **default), sender("b", **default)]))[
        "ft_keys"
    ] == "ok"


def test_steering_missing_on_one_router_or_everywhere():
    pair = [sender("a"), sender("b")]
    part = check_network(pair, {"a": "ok", "b": "not_available"})
    (steering,) = [c for c in part["checks"] if c["id"] == "steering"]
    assert (steering["state"], steering["routers"]) == ("hint", ["b"])
    assert steering["nowhere"] is False
    none = check_network(pair, {"a": "not_available", "b": "not_available"})
    assert next(c for c in none["checks"] if c["id"] == "steering")["nowhere"] is True
    assert states(check_network(pair, {"a": "ok"}))["steering"] == "unknown"


def test_a_router_that_does_not_report_its_settings_is_unknown_not_fine():
    result = check_network([sender("a"), Sender("b", "b", "5g", None)], USTEER)
    assert result["unread"] == ["b"]
    assert result["state"] == "unknown"
    assert states(result)["encryption"] == "unknown"


def test_the_real_fleet_of_2026_12_28_with_made_up_names():
    """What the routers said: everything equal, old WPA, no key retries,
    leftover key lists on five of seven routers."""
    kept = {
        "encryption": "psk-mixed",
        "wpa_disable_eapol_key_retries": "1",
        "ieee80211v": "1",
    }
    lists = {"hostapd_options": ["r0kh=02:00:00:00:00:01 nas key", "r1kh=x"]}
    senders = [
        sender("gateway", **kept, **lists),
        sender("ap2", **kept, **lists),
        sender("ap2", "2.4g", **kept, **lists),
        sender("ap7", **kept),
    ]
    result = check_network(senders, {"gateway": "ok", "ap2": "ok", "ap7": "ok"})
    assert result["state"] == "hint"
    assert bad(result) == {
        "old_wpa": ["ap2", "ap7", "gateway"],
        "key_retries": ["ap2", "ap7", "gateway"],
        "old_key_lists": ["ap2", "gateway"],
    }
    read = json.dumps(_roaming_settings({**GOOD, **lists}))
    assert "r0kh" not in read and "nas key" not in read


def test_key_lists_are_only_a_fact_and_needed_ones_are_not_called_leftover():
    needed = {"ft_psk_generate_local": "0", "r0kh": ["x"], "r1kh": ["y"]}
    result = check_network([sender("a", **needed), sender("b", **needed)], USTEER)
    assert "old_key_lists" not in states(result)
    assert _roaming_settings({"hostapd_options": "max_num_sta=5"})["static_keys"] is False


def test_faults_per_router_for_self_healing():
    results = check_networks(
        {
            "home": [sender("a"), sender("b", ieee80211k="0"), sender("c")],
            "old": [sender("a", encryption="psk-mixed"), sender("c", encryption="psk-mixed")],
            "plain": [
                sender("a", ieee80211r="0", ieee80211k="0", bss_transition="0"),
                sender("d", ieee80211r="0", ieee80211k="0", bss_transition="0"),
            ],
        },
        {"a": "ok", "b": "ok", "c": "ok", "d": "ok"},
    )
    assert [r["name"] for r in results] == ["home", "old", "plain"]
    # old WPA is a note, not a setting that does not fit; "d" sends no roaming
    assert faults(results) == {"a": False, "b": True, "c": False}


def test_the_same_note_on_every_router_is_no_setting_that_does_not_fit():
    """Equal everywhere: "align it with the others" would be wrong advice."""
    note = {"wpa_disable_eapol_key_retries": "1", "encryption": "psk-mixed"}
    results = check_networks({"home": [sender("a", **note), sender("b", **note)]}, USTEER)
    assert "key_retries" in bad(results[0])
    assert faults(results) == {"a": False, "b": False}


def test_public_answer_hides_names_and_entry_ids_unless_admin():
    results = check_networks({"secret-name": [sender("a"), sender("b")]}, USTEER)
    for_all = public(results, names=False)
    assert "secret-name" not in json.dumps(for_all)
    assert "entry_ids" not in json.dumps(for_all)
    assert for_all["networks"][0]["number"] == 1
    assert for_all["counts"]["ok"] == 1
    assert public(results, names=True)["networks"][0]["name"] == "secret-name"


def test_fleet_collects_the_networks_from_the_last_polls():
    fleet = _Fleet()
    try:
        _real_fleet(fleet)
        for i, entry in enumerate(fleet.entries):
            data = entry.runtime_data.coordinator.data
            flags = _roaming_settings({**GOOD, "ieee80211k": "1" if i else "0"})
            data.wifi_radios = [
                {"ssid": "home", "enabled": True, "mode": "ap", "roaming": flags},
                {"ssid": "home", "enabled": False, "mode": "ap", "roaming": flags},
                {"ssid": "link", "enabled": True, "mode": "mesh"},
            ]
        out = roaming_check_output(fleet.hass, names=False)
        wrong = roaming_faults(fleet.hass)
        first = fleet.entries[0]
    finally:
        fleet.stop()
    (home,) = out["networks"]
    assert home["senders"] == len(fleet.entries) and home["name"] is None
    assert home["state"] == "fault"
    assert wrong[first.entry_id] is True
    assert sum(wrong.values()) == 1


@pytest.mark.parametrize(
    ("fit", "named"), [(False, True), (True, False), (None, False)]
)
def test_self_healing_recommends_fixing_settings_that_do_not_fit(
    fit: bool | None, named: bool
) -> None:
    from test_heal_playbooks_v1530 import client_inc, evidence, finding_of

    finding = finding_of(
        client_inc(incident_type="wifi_roam_flapping"),
        evidence(client=pb.ClientFact(roaming_settings_fit=fit)),
    )
    assert finding.cause_class == "roaming_flapping"
    assert ("rec_fix_roaming_settings" in finding.recommendations) is named
    assert "rec_tune_roaming" in finding.recommendations
    assert finding.proposal is None


def test_self_healing_keeps_client_side_causes_free_of_router_advice() -> None:
    from test_heal_playbooks_v1530 import client_inc, evidence, finding_of

    finding = finding_of(
        client_inc(cause="psk_wrong"),
        evidence(client=pb.ClientFact(roaming_settings_fit=False)),
    )
    assert "rec_fix_roaming_settings" not in finding.recommendations


async def test_llm_radio_plan_uses_the_proven_mesh_pairs() -> None:
    import llm_kit
    from core_testkit import ADMIN_ID

    from custom_components.openwrt_router import channel_plan, fleet, llm_tools

    world = await llm_kit.make_world()
    pairs = frozenset({frozenset({("x", "phy0"), ("y", "phy0")})})
    with (
        llm_kit.patched_core(world),
        patch.object(fleet, "fleet_mesh_pairs", return_value=pairs),
        patch.object(channel_plan, "analyze", wraps=channel_plan.analyze) as analyze,
    ):
        await llm_tools.async_run_tool(
            world.hass, "radio_plan", {}, user_id=ADMIN_ID, audit=world.audit
        )
    assert analyze.call_args.kwargs["mesh_pairs"] == pairs
