"""Internet pause: the pure rules (pause_model.py)."""

from __future__ import annotations

import pytest

from custom_components.openwrt_router.pause_model import (
    MAX_PAUSED_MACS,
    RENEW_AT_S,
    PauseDevice,
    PauseState,
    device_state,
    parse_devices,
    parse_reply,
    plan_sync,
    reply_error,
    wanted_macs,
)

A, B, C = "02:00:00:00:00:0a", "02:00:00:00:00:0b", "02:00:00:00:00:0c"
TABLET = PauseDevice("t", "Tablet", (A, B))


def reply(**paused: int):
    macs = {"a": A, "b": B, "c": C}
    return parse_reply(
        {
            "ok": True,
            "api": 1,
            "wan": ["wan"],
            "offload": False,
            "paused": [{"mac": macs[k], "expires": v} for k, v in paused.items()],
        }
    )


def test_devices_are_normalised_and_an_address_is_used_once() -> None:
    devices = parse_devices(
        [
            {"id": "t", "name": " Tablet ", "macs": [A.upper(), "02-00-00-00-00-0B"]},
            {"id": "t", "name": "same id", "macs": [C]},
            {"id": "x", "name": "only a used address", "macs": [A]},
            {"id": "n", "name": "", "macs": [C]},
        ]
    )
    assert devices == (TABLET, PauseDevice("n", C, (C,)))


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "x",
        [None, 3],
        [{"id": "", "macs": [A]}],
        [{"id": "a", "macs": "x"}],
        [{"id": "a", "name": "n", "macs": []}],
        [{"id": "a", "macs": ["ff:ff:ff:ff:ff:ff"]}],
        [{"id": "a", "macs": ["01:00:5e:00:00:01", "00:00:00:00:00:00", None]}],
    ],
)
def test_broken_devices_drop_out(raw: object) -> None:
    assert parse_devices(raw) == ()


def test_no_more_addresses_than_the_router_takes() -> None:
    raw = [
        {"id": str(i), "name": str(i), "macs": [f"02:00:00:00:01:{i:02x}"]}
        for i in range(MAX_PAUSED_MACS + 5)
    ]
    assert len(parse_devices(raw)) == MAX_PAUSED_MACS


@pytest.mark.parametrize(
    "change",
    [
        {"ok": False},
        {"ok": 1},
        {"api": 2},
        {"wan": None},
        {"paused": None},
        {"paused": [{"mac": "x", "expires": 5}]},
        {"paused": [{"mac": A, "expires": "5"}]},
        {"paused": [{"mac": A, "expires": True}]},
        {"paused": [{"mac": A, "expires": -1}]},
        {"paused": ["x"]},
    ],
)
def test_an_unreadable_answer_is_none(change: dict) -> None:
    good = {"ok": True, "api": 1, "wan": [], "paused": []}
    assert parse_reply(good) is not None
    assert parse_reply(good | change) is None


def test_refusal_code() -> None:
    assert reply_error({"ok": False, "error": "no_wan"}) == "no_wan"
    assert reply_error({"ok": False}) == "refused"
    assert reply_error({"ok": True}) is None
    assert reply_error(None) is None


def test_protected_addresses_are_never_wanted() -> None:
    assert wanted_macs([TABLET], {"t"}, set()) == {A, B}
    assert wanted_macs([TABLET], {"t"}, {A}) == {B}
    assert wanted_macs([TABLET], set(), set()) == frozenset()


def test_sync_renews_late_and_lifts_what_nobody_wants() -> None:
    plan = plan_sync({A, B}, reply(a=RENEW_AT_S + 1, b=RENEW_AT_S, c=5))
    assert (plan.pause, plan.resume) == ((B,), (C,))
    assert plan_sync({A}, reply()).pause == (A,)
    assert plan_sync(set(), reply()) == plan_sync({A}, reply(a=1800))


def test_only_a_confirmed_state_is_shown() -> None:
    assert device_state(TABLET, True, reply(a=9, b=9)) is PauseState.PAUSED
    assert device_state(TABLET, True, reply(a=9)) is PauseState.UNKNOWN
    assert device_state(TABLET, False, reply(a=9)) is PauseState.UNKNOWN
    assert device_state(TABLET, False, reply(c=9)) is PauseState.ONLINE
    assert device_state(TABLET, True, reply()) is PauseState.UNKNOWN
    assert device_state(TABLET, True, None) is PauseState.UNKNOWN
    assert device_state(TABLET, False, None) is PauseState.UNKNOWN
