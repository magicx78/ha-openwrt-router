"""Wi-Fi password, Q10: what a change watches, and the way back, step by step.

The real commands of ``wifi_pass_shell`` run in ``sh`` against a router made
of files (``wifi_shell_router``): its ``uci``, ``ubus`` and ``wifi`` answer as
OpenWrt 25.12 does, time is counted instead of waited. Real radio is checked by
``scripts/openwrt_vm_wifi_password_test.py`` (case "starting").
"""

from __future__ import annotations

import shutil
import threading
from pathlib import Path
from typing import Any

import pytest
from wifi_shell_router import NEW, OLD, SSID, ShellRouter, ap, radio

from custom_components.openwrt_router import wifi_pass_shell as ws

pytestmark = pytest.mark.skipif(
    not shutil.which("sh") or not Path("/proc/self/environ").exists(),
    reason="needs a Unix shell and /proc",
)

MESH = {".type": "wifi-iface", "device": "radio0", "mode": "mesh", "key": "m" * 8}


def router(tmp_path: Path, **sections: dict[str, Any]) -> ShellRouter:
    """Two radios, the network on both, a mesh link beside the first."""
    config = {
        "radio0": radio(),
        "radio1": radio(),
        "home0": ap("radio0"),
        "home1": ap("radio1"),
        "mesh0": dict(MESH),
        **sections,
    }
    return ShellRouter(tmp_path, config)


def watched(box: ShellRouter) -> list[str]:
    path = box.work / "up"
    return sorted(path.read_text().split()) if path.exists() else []


def untouched(box: ShellRouter) -> None:
    """Nothing was changed, started or left behind."""
    assert box.files() == []
    assert box.state["pending"] == {} and box.calls() == []
    assert (box.key("home0"), box.key("home1")) == (OLD, OLD)
    assert box.status().state == ws.STATE_NONE


# --- Q10.1: where the access points stand before the change ----------------------------


def test_every_running_access_point_is_watched(tmp_path: Path) -> None:
    box = router(tmp_path)
    reply = box.arm("home0", "home1")
    assert (reply.error, reply.values.get("changes")) == (None, "yes")
    assert watched(box) == ["home0", "home1"]
    assert box.clock == 0  # nothing to wait for
    assert box.calls() == []  # and nothing changed yet


@pytest.mark.parametrize("before", [None, "COUNTRY_UPDATE", "HT_SCAN", "ACS"])
def test_an_access_point_that_still_starts_is_waited_for(
    tmp_path: Path, before: str | None
) -> None:
    """It used to be left out: nobody looked at it or restarted it afterwards."""
    box = router(tmp_path)
    box.change(ifaces={"home0": {"ready_at": 6, "before": before}})
    reply = box.arm("home0", "home1")
    assert reply.error is None
    assert watched(box) == ["home0", "home1"]
    assert 6 <= box.clock <= 8
    assert box.calls() == []


def test_a_radio_that_still_starts_is_waited_for(tmp_path: Path) -> None:
    """netifd says "pending" and names no interface yet."""
    box = router(tmp_path)
    box.change(radios={"radio0": {"ready_at": 4}})
    assert box.arm("home0", "home1").error is None
    assert watched(box) == ["home0", "home1"]
    assert 4 <= box.clock <= 6


@pytest.mark.parametrize(
    "slow",
    [
        {"ifaces": {"home0": {"ready_at": 600, "before": "COUNTRY_UPDATE"}}},
        {"ifaces": {"home0": {"ready_at": 600, "before": None}}},
        {"radios": {"radio0": {"ready_at": 600}}},
        # hostapd says ENABLED, the radio has no channel (OpenWrt beside a mesh)
        {"ifaces": {"home0": {"silent": True}}},
        # the radio gave up: the reload of the change would start it again
        {"radios": {"radio0": {"off": True, "failed": True}}},
        # switched on and saved, but netifd has not loaded it yet
        {"radios": {"radio0": {"off": True, "loaded_off": True}}},
    ],
)
def test_one_that_does_not_get_ready_stops_it_before_any_change(
    tmp_path: Path, slow: dict[str, Any]
) -> None:
    box = router(tmp_path)
    box.change(**slow)
    reply = box.arm("home0", "home1")
    assert (reply.ok, reply.error) == (False, "wifi_starting")
    # a limited wait, well inside the 25 seconds of one SSH call
    assert ws.READY_S <= box.clock <= ws.READY_S + 2 < 20
    untouched(box)
    # and "apply" has nothing to start from
    assert box.run(ws.apply_command(5)).error == "not_armed"
    untouched(box)


@pytest.mark.parametrize(
    ("config", "state"),
    [
        ({"home1": ap("radio1", disabled="1")}, {}),
        ({"radio1": radio(disabled="1")}, {"radios": {"radio1": {"off": True}}}),
        # taken down by hand: "wifi down radio1"
        ({}, {"radios": {"radio1": {"off": True, "autostart": False}}}),
        # its only network was taken down: netifd leaves the interface out
        (
            {"home1": ap("radio1", network="guest")},
            {"nets": ["lan", "guest"], "nets_down": ["guest"]},
        ),
    ],
)
def test_what_is_off_on_purpose_stays_off_and_is_not_waited_for(
    tmp_path: Path, config: dict[str, Any], state: dict[str, Any]
) -> None:
    box = router(tmp_path, **config)
    box.change(ifaces={"home1": {"on": False}}, **state)
    reply = box.arm("home0", "home1")
    assert reply.error is None and box.clock == 0
    assert watched(box) == ["home0"]
    assert (reply.values["watched"], reply.values["off"]) == ("1", "1")
    # it gets the new password all the same, and nobody switches it on
    assert box.run(ws.apply_command(30)).ok
    box.slow(0)
    status = box.status()
    assert len(status.radios) <= 1
    assert box.run(ws.cancel_command()).ok
    box.settle()
    assert box.result() == ws.STATE_REVERTED
    assert not [c for c in box.calls("wifi") if "radio1" in c]
    assert box.sending()["home1"] is False
    assert (box.key("home0"), box.key("home1")) == (OLD, OLD)


# --- what the router does not say (independent review of 1.87.0, 2027-01-01) ----------

FOR_GOOD = 10**6


def unnamed(until: float, *sections: str) -> dict[str, Any]:
    """These interfaces run, but the answer of netifd lacks their names."""
    return {"ifaces": {s: {"unnamed_until": until} for s in sections}}


@pytest.mark.parametrize(
    "gap",
    [
        unnamed(FOR_GOOD, "home0"),
        unnamed(FOR_GOOD, "home0", "home1"),
        {"mute_until": FOR_GOOD},  # no answer at all
    ],
)
def test_a_gap_in_the_answer_is_not_taken_for_switched_off(
    tmp_path: Path, gap: dict[str, Any]
) -> None:
    """It used to be prepared with a list that lacked a sending access point."""
    box = router(tmp_path)
    box.change(**gap, silent_after_reload=["home0"])
    assert all(box.sending().values())
    reply = box.arm("home0", "home1")
    assert (reply.ok, reply.error) == (False, "wifi_unclear")
    assert ws.READY_S <= box.clock < 23  # one SSH call may take 25 seconds
    untouched(box)
    assert box.run(ws.apply_command(5)).error == "not_armed"
    untouched(box)
    assert all(box.sending().values())


@pytest.mark.parametrize("gap", [unnamed(6, "home0"), {"mute_until": 5}])
def test_a_gap_that_closes_is_waited_for_and_the_way_back_works(
    tmp_path: Path, gap: dict[str, Any]
) -> None:
    box = router(tmp_path)
    box.change(**gap, silent_after_reload=["home0"])
    reply = box.arm("home0", "home1")
    assert reply.error is None and box.clock <= 12
    assert watched(box) == ["home0", "home1"]
    assert (reply.values["watched"], reply.values["off"]) == ("2", "0")
    assert box.run(ws.apply_command(60)).ok
    box.settle()
    assert box.result() == ws.STATE_REVERTED
    assert set(box.calls("wifi up")) == {"wifi up radio0"}
    assert box.sending() == {"home0": True, "home1": True, "mesh0": True}
    assert (box.key("home0"), box.key("home1")) == (OLD, OLD)


@pytest.mark.parametrize(
    ("config", "state"),
    [
        ({"home0": ap("radio0", disabled="1"), "home1": ap("radio1", disabled="1")}, {}),
        ({"radio0": radio(disabled="1"), "radio1": radio(disabled="1")}, {}),
        (
            {},
            {
                "radios": {
                    r: {"off": True, "autostart": False} for r in ("radio0", "radio1")
                }
            },
        ),
        (
            {"home0": ap(network="guest"), "home1": ap("radio1", network="guest")},
            {"nets": ["guest"], "nets_down": ["guest"]},
        ),
    ],
)
def test_an_empty_list_only_when_everything_is_proven_to_be_off(
    tmp_path: Path, config: dict[str, Any], state: dict[str, Any]
) -> None:
    box = router(tmp_path, **config)
    box.change(ifaces={"home0": {"on": False}, "home1": {"on": False}}, **state)
    reply = box.arm("home0", "home1")
    assert reply.error is None and box.clock == 0
    assert watched(box) == []
    assert (reply.values["watched"], reply.values["off"]) == ("0", "2")


@pytest.mark.parametrize(
    "state",
    [
        # one network is down, the other one is not
        {"nets": ["lan", "guest"], "nets_down": ["guest"]},
        # one network is down, netifd does not know the other one
        {"nets": ["guest"], "nets_down": ["guest"]},
    ],
)
def test_half_a_proof_is_none(tmp_path: Path, state: dict[str, Any]) -> None:
    box = router(tmp_path, home1=ap("radio1", network="guest lan"))
    box.change(**state, **unnamed(FOR_GOOD, "home1"))
    assert box.arm("home0", "home1").error == "wifi_unclear"
    untouched(box)


@pytest.mark.parametrize("device", ["radio9", ""])
def test_a_network_on_a_radio_the_router_does_not_know(
    tmp_path: Path, device: str
) -> None:
    box = router(tmp_path, home1=ap(device))
    assert box.arm("home0", "home1").error == "wifi_unclear"
    untouched(box)


def test_a_radio_may_have_a_name_that_starts_with_a_digit(tmp_path: Path) -> None:
    """``@.5g`` is no path for jsonfilter, ``@["5g"]`` is."""
    config = {"5g": radio(), "home0": ap("5g")}
    box = ShellRouter(tmp_path, config)
    assert box.arm("home0").error is None
    assert watched(box) == ["home0"]


def test_a_mesh_without_a_name_holds_nothing_up(tmp_path: Path) -> None:
    """The link keeps its password; what counts is the access point beside it."""
    box = router(tmp_path)
    box.change(**unnamed(FOR_GOOD, "mesh0"))
    assert box.arm("home0", "home1").error is None
    assert watched(box) == ["home0", "home1"] and box.clock == 0


def test_radar_on_one_radio_does_not_hide_a_gap_on_the_other(tmp_path: Path) -> None:
    box = router(tmp_path)
    box.change(radar=["home1"], **unnamed(FOR_GOOD, "home0"))
    assert box.arm("home0", "home1").error == "wifi_unclear"
    untouched(box)


def test_a_hostapd_that_hangs_does_not_outlast_the_ssh_call(tmp_path: Path) -> None:
    """Otherwise the command goes on while Home Assistant already gave up."""
    more = {f"home{n}": ap("radio1") for n in range(2, 6)}
    box = router(tmp_path, **more)
    box.change(hostapd_mute=True)
    reply = box.arm("home0", "home1", *more)
    assert reply.error in ("wifi_starting", "wifi_unclear")
    assert box.clock < 23
    untouched(box)


def test_a_list_that_cannot_be_written_stops_it(tmp_path: Path) -> None:
    box = router(tmp_path)
    (box.root / "bin" / "mv").write_text("#!/bin/sh\nrm -f \"$2\"\n")
    (box.root / "bin" / "mv").chmod(0o755)
    (box.root / "bin" / "grep").write_text("#!/bin/sh\necho 0\n")
    (box.root / "bin" / "grep").chmod(0o755)
    assert box.arm("home0", "home1").error == "not_written"
    (box.root / "bin" / "mv").unlink()
    (box.root / "bin" / "grep").unlink()
    untouched(box)


def test_a_radar_channel_counts_as_started_but_is_named(tmp_path: Path) -> None:
    """Listening for radar is no failure; the answer still says "DFS"."""
    box = router(tmp_path)
    box.change(radar=["home1"])
    assert box.arm("home0", "home1").error is None
    assert watched(box) == ["home0", "home1"] and box.clock == 0
    box.slow(0.01)
    assert box.run(ws.apply_command(600)).ok
    box.settle_until_applied()
    status = box.status()
    assert sorted(r.status for r in status.radios) == ["DFS", "ENABLED"]
    assert status.on_air  # accepted, but not proof that it sends
    box.run(ws.cancel_command())
    box.slow(0)
    box.settle()


def test_a_link_between_routers_is_never_a_target(tmp_path: Path) -> None:
    box = router(tmp_path, mesh0={**MESH, "ssid": SSID}, up0=ap("radio1", wds="1"))
    for section in ("mesh0", "up0"):
        reply = box.arm("home0", section)
        assert reply.error == "link"
        untouched(box)


@pytest.mark.parametrize("section", ["nowhere", "other0", "radio0"])
def test_a_section_that_is_not_this_network_stops_it(
    tmp_path: Path, section: str
) -> None:
    box = router(tmp_path, other0=ap("radio1", ssid="Other"))
    reply = box.arm("home0", section)
    assert reply.error == "config_changed"
    untouched(box)


# --- Q10.2: the way back, step by step ----------------------------------------------


def test_cancel_before_anything_was_set(tmp_path: Path) -> None:
    box = router(tmp_path)
    box.arm("home0", "home1")
    assert box.status().state == ws.STATE_ARMED
    assert box.run(ws.cancel_command()).ok
    box.settle()
    untouched(box)


def test_without_a_confirmation_the_router_goes_back_by_itself(tmp_path: Path) -> None:
    """Apply once; watchdog after the window; old values back and read back."""
    box = router(tmp_path)
    box.arm("home0", "home1")
    began = box.clock
    assert box.run(ws.apply_command(40)).ok
    box.settle()
    assert box.result() == ws.STATE_REVERTED
    calls = box.state["calls"]
    words = [c for _at, c in calls]
    # set (not saved), back, saved again with the old values: nothing else
    assert words == ["wifi reload", "wifi reload"] or words == [
        "wifi reload",
        "uci commit",
        "wifi reload",
    ]
    set_at, back_at = calls[0][0], calls[-1][0]
    assert set_at - began == 2  # the answer to "apply" gets out first
    # The watchdog fires after the window, never before. The clock of this
    # router also counts the waiting of the watch for silent access points,
    # which runs beside it (three rounds of at most 17 seconds).
    assert 40 <= back_at - set_at <= 40 + 3 * 17
    assert (box.key("home0"), box.key("home1")) == (OLD, OLD)
    assert box.state["pending"] == {}
    assert all(box.sending().values())
    # the secrets are gone from the router's memory
    assert not {"new", "old", "key", "before"} & set(box.files())
    # too late now, and nothing starts again
    assert box.run(ws.confirm_command()).error == "not_applied"
    assert box.run(ws.apply_command(40)).error == "not_armed"
    assert len(box.calls("wifi")) == 2


def test_an_access_point_that_was_starting_is_restarted_after_the_way_back(
    tmp_path: Path,
) -> None:
    """The case of the virtual machine: silent beside the mesh after going back."""
    box = router(tmp_path)
    box.change(
        ifaces={"home0": {"ready_at": 6, "before": None}},
        silent_after_reload=["home0"],
    )
    assert box.arm("home0", "home1").error is None
    assert box.run(ws.apply_command(60)).ok
    box.settle()
    assert box.result() == ws.STATE_REVERTED
    # only the radio of the silent access point was restarted
    assert set(box.calls("wifi up")) == {"wifi up radio0"}
    assert box.sending() == {"home0": True, "home1": True, "mesh0": True}
    assert (box.key("home0"), box.key("home1")) == (OLD, OLD)


def test_the_answer_says_which_access_points_send_with_the_new_password(
    tmp_path: Path,
) -> None:
    box = router(tmp_path)
    box.change(silent_after_reload=["home0"])
    box.arm("home0", "home1")
    box.slow(0.02)
    assert box.run(ws.apply_command(400)).ok
    box.settle_until_applied()
    seen = set()
    for _ in range(200):
        status = box.status()
        assert status.state == ws.STATE_APPLIED and len(status.radios) == 2
        seen |= {r.status for r in status.radios}
        if status.on_air:
            break
    assert status.on_air, seen
    assert "silent" in seen  # a setting and a status word are not "it sends"
    assert box.calls("wifi up") == ["wifi up radio0"]
    assert box.run(ws.confirm_command()).ok
    box.slow(0)
    box.settle()
    assert box.result() == ws.STATE_CONFIRMED
    assert (box.key("home0"), box.key("home1")) == (NEW, NEW)
    assert box.calls("uci commit") == ["uci commit"]
    assert box.run(ws.confirm_command()).ok  # asked twice: saved once
    assert box.calls("uci commit") == ["uci commit"]


@pytest.mark.parametrize("turn", range(4))
def test_confirm_and_cancel_at_the_same_moment_end_one_way(
    tmp_path: Path, turn: int
) -> None:
    """Never half: either saved everywhere on this router, or the old one."""
    box = router(tmp_path)
    box.arm("home0", "home1")
    box.slow(0.01)
    assert box.run(ws.apply_command(600)).ok
    box.settle_until_applied()
    replies: dict[str, ws.Reply] = {}

    def send(name: str, command: str) -> None:
        replies[name] = box.run(command)

    order = [("confirm", ws.confirm_command()), ("cancel", ws.cancel_command())]
    threads = [
        threading.Thread(target=send, args=item)
        for item in (order if turn % 2 else order[::-1])
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    box.slow(0)
    box.settle()
    end = box.result()
    keys = (box.key("home0"), box.key("home1"))
    assert replies["cancel"].ok
    if end == ws.STATE_CONFIRMED:
        assert replies["confirm"].ok and keys == (NEW, NEW)
        assert len(box.calls("wifi reload")) == 1
    else:
        assert end == ws.STATE_REVERTED and keys == (OLD, OLD)
        assert replies["confirm"].error == "not_applied"
        assert len(box.calls("wifi reload")) == 2
    assert box.state["pending"] == {}


def test_a_confirmation_at_the_end_of_the_window_ends_one_way(tmp_path: Path) -> None:
    box = router(tmp_path)
    box.arm("home0", "home1")
    box.slow(0.01)
    assert box.run(ws.apply_command(20)).ok
    while not (box.work / "decided").exists():
        pass
    reply = box.run(ws.confirm_command())
    box.slow(0)
    box.settle()
    assert reply.error == "not_applied"
    assert box.result() == ws.STATE_REVERTED
    assert (box.key("home0"), box.key("home1")) == (OLD, OLD)


def test_apply_sent_again_after_a_lost_answer_is_taken_once(tmp_path: Path) -> None:
    box = router(tmp_path)
    box.arm("home0", "home1")
    box.slow(0.01)
    first = box.run(ws.apply_command(300))
    again = box.run(ws.apply_command(300))
    assert (first.ok, again.error) == (True, "not_armed")
    assert box.status().state == ws.STATE_APPLIED  # how the lost answer is looked up
    assert box.arm("home0", "home1").error == "busy"
    box.run(ws.cancel_command())
    box.slow(0)
    box.settle()
    assert len(box.calls("wifi reload")) == 2  # set once, back once


def test_somebody_saved_in_between_the_old_one_is_saved_again(tmp_path: Path) -> None:
    box = router(tmp_path)
    box.arm("home0", "home1")
    box.slow(0.01)
    box.run(ws.apply_command(300))
    box.settle_until_applied()
    box.run("uci commit wireless")
    assert box.key("home0") == NEW
    box.run(ws.cancel_command())
    box.slow(0)
    box.settle()
    assert box.result() == ws.STATE_REVERTED
    assert (box.key("home0"), box.key("home1")) == (OLD, OLD)


def test_a_way_back_that_does_not_take_is_told(tmp_path: Path) -> None:
    box = router(tmp_path)
    box.arm("home0", "home1")
    box.slow(0.01)
    box.run(ws.apply_command(300))
    box.settle_until_applied()
    box.run("uci commit wireless")
    box.change(deaf_uci=True)
    box.run(ws.cancel_command())
    box.slow(0)
    box.settle()
    assert box.result() == ws.STATE_REVERT_FAILED
