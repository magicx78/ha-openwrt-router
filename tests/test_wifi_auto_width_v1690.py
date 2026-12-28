"""Automatic channel choice: 160 to 80 MHz on 5 GHz (1.69.0).

The rules are in ``docs/wifi-tuning.md``. Every router here is simulated;
the write is the same ``uci set`` + ``uci commit`` as for a channel, of the
one value ``htmode``.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest
from test_wifi_auto_channel_v1680 import (
    BASE,
    GUARD,
    _Api,
    _busy_guard,
    _open_guard,
    _Router,
    _Site,
)
from wifi_tune_sim import SimFleet, radio

from custom_components.openwrt_router import wifi_tune_engine as eng
from custom_components.openwrt_router.api import (
    TUNE_HTMODES,
    async_set_radio_htmode,
)
from custom_components.openwrt_router.channel_suggest import fleet_plan
from custom_components.openwrt_router.wifi_tune import (
    CLASS_ADMIN,
    CLASS_AUTO,
    CLASS_NEVER,
    R_HELD,
    R_MESH,
    R_WHOLE_PLAN,
    tuning_steps,
)
from custom_components.openwrt_router.wifi_tune_run import async_run, width_reads

# --- the router call --------------------------------------------------------------------


async def test_a_width_change_is_exactly_set_and_commit_of_one_value():
    api = _Api()
    assert await async_set_radio_htmode(api, "radio1", "HE80") is True
    assert api.calls == [
        ("uci", "commit", {"config": "wireless"}),
        (
            "uci",
            "set",
            {"config": "wireless", "section": "radio1", "values": {"htmode": "HE80"}},
        ),
        ("uci", "commit", {"config": "wireless"}),
    ]
    assert api.ssh == []
    assert api.reloads == 1 and api.reverted == 0
    assert "set_radio_htmode" in api.wifi_actions


def test_only_160_and_80_mhz_and_the_standard_is_never_changed():
    assert (
        frozenset({"VHT80", "VHT160", "HE80", "HE160", "EHT80", "EHT160"})
        == TUNE_HTMODES
    )


@pytest.mark.parametrize(
    ("section", "htmode"),
    [
        ("radio1", "HE40"),
        ("radio1", "HT20"),
        ("radio1", "HE320"),
        ("radio1", "he80"),
        ("radio1", 80),
        ("radio1", None),
        ("radio1; reboot", "HE80"),
        ("", "HE80"),
    ],
)
async def test_any_other_width_is_refused_without_a_call(section, htmode):
    api = _Api()
    assert await async_set_radio_htmode(api, section, htmode) is False
    assert api.calls == []


async def test_a_refused_commit_takes_the_staged_width_back():
    api = _Api()
    api.fail_commit = 2
    assert await async_set_radio_htmode(api, "radio1", "HE80") is False
    assert api.reverted == 1 and api.reloads == 0


# --- routers whose rpcd rights do not allow "uci commit" (1.69.1) ----------------------


async def test_without_the_commit_right_nothing_is_staged_and_ssh_does_it():
    api = _Api()
    api.denied.add("commit")
    assert await async_set_radio_htmode(api, "radio1", "HE80") is True
    # one question over rpcd, no "uci set" there: nothing stays staged
    assert api.calls == [("uci", "commit", {"config": "wireless"})]
    assert api.ssh == [
        "uci set wireless.radio1.htmode=HE80 && uci commit wireless && wifi reload"
    ]
    assert api.reverted == 0


async def test_the_channel_goes_the_same_way():
    from custom_components.openwrt_router.api import async_set_radio_channel

    api = _Api()
    api.denied.add("commit")
    assert await async_set_radio_channel(api, "radio0", 6) is True
    assert api.ssh == [
        "uci set wireless.radio0.channel=6 && uci commit wireless && wifi reload"
    ]


async def test_ssh_that_fails_is_a_refused_write():
    api = _Api()
    api.denied.add("commit")
    api.ssh_rc = 1
    assert await async_set_radio_htmode(api, "radio1", "HE80") is False

    async def no_ssh(*_args, **_kwargs):
        raise OSError("no route")

    api._asyncssh_run = no_ssh  # type: ignore[method-assign]
    assert await async_set_radio_htmode(api, "radio1", "HE80") is False


@pytest.mark.parametrize(
    ("section", "htmode"),
    [("radio1; reboot", "HE80"), ("radio1", "HE80;reboot"), ("$(id)", "HE80")],
)
async def test_nothing_unchecked_reaches_the_shell(section, htmode):
    api = _Api()
    api.denied.add("commit")
    assert await async_set_radio_htmode(api, section, htmode) is False
    assert api.ssh == [] and api.calls == []


def test_the_width_call_has_one_caller():
    users = sorted(
        p.name
        for p in BASE.glob("*.py")
        if "async_set_radio_htmode" in p.read_text(encoding="utf-8")
    )
    assert users == ["api.py", "wifi_tune_engine.py"]
    writers = sorted(
        p.name
        for p in BASE.glob("*.py")
        if "async def set_width" in p.read_text(encoding="utf-8")
    )
    assert writers == ["wifi_tune_engine.py", "wifi_tune_run.py"]


# --- which radios get the step ----------------------------------------------------------


def _steps(radios, **kwargs):
    return tuning_steps(fleet_plan(radios, **kwargs), radios, **kwargs)


def _width(steps):
    return [s for s in steps if s.kind == "width"]


def test_a_wide_radio_that_overlaps_nobody_keeps_its_width():
    radios = [radio("a", "phy1", "5g", 36, 160), radio("b", "phy1", "5g", 149, 80)]
    assert _width(_steps(radios)) == []


def test_a_wide_radio_is_narrowed_when_that_ends_an_overlap():
    radios = [radio("a", "phy1", "5g", 36, 160), radio("b", "phy1", "5g", 52, 80)]
    (step,) = _width(_steps(radios))
    assert step.cls == CLASS_AUTO and step.radio.router == "a"
    assert (step.target.channel, step.target.width) == (36, 80)
    assert (step.conflicts_before, step.conflicts_after) == (1, 0)


def test_narrowing_that_leaves_the_overlap_is_no_step():
    # both on 36: 80 MHz of a still lies on b
    radios = [radio("a", "phy1", "5g", 36, 160), radio("b", "phy1", "5g", 36, 80)]
    assert _width(_steps(radios)) == []


def test_only_160_mhz_is_narrowed_and_only_on_5_ghz():
    radios = [
        radio("a", "phy1", "5g", 36, 80),
        radio("b", "phy1", "5g", 44, 40),
        radio("c", "phy0", "2.4g", 1, 40),
        radio("d", "phy0", "2.4g", 3, 20),
    ]
    assert _width(_steps(radios)) == []


def test_kept_width_leaves_narrowing_to_a_person_and_channels_to_the_run():
    radios = [
        radio("a", "phy1", "5g", 36, 160),
        radio("b", "phy1", "5g", 52, 80),
        radio("c", "phy0", "2.4g", 1, 20),
        radio("d", "phy0", "2.4g", 1, 20),
    ]
    steps = tuning_steps(fleet_plan(radios), radios, narrow=False)
    (step,) = _width(steps)
    assert step.cls == "admin" and step.reasons == ("width_switched_off",)
    assert step.order is None

    def channels(found):
        return [(s.radio.key, s.target.channel) for s in found if s.kind == "channel"]

    assert channels(steps) == channels(_steps(radios))


def test_two_wide_radios_that_only_help_together_come_as_a_pair():
    radios = [radio("a", "phy1", "5g", 100, 160), radio("b", "phy1", "5g", 116, 160)]
    steps = _width(_steps(radios))
    assert [(s.radio.router, s.cls) for s in steps] == [
        ("a", CLASS_AUTO),
        ("b", CLASS_AUTO),
    ]
    assert [(s.conflicts_before, s.conflicts_after) for s in steps] == [(1, 1), (1, 0)]


def test_a_mesh_radio_is_never_narrowed_and_its_partner_waits_for_a_person():
    wide = radio("a", "phy1", "5g", 100, 160)
    linked = radio("b", "phy1", "5g", 116, 160)
    far = radio("c", "phy1", "5g", 149, 80)
    mesh = frozenset({frozenset({linked.key, far.key})})
    found = _width(_steps([wide, linked, far], mesh_pairs=mesh))
    steps = {s.radio.router: s for s in found}
    assert steps["b"].cls == CLASS_NEVER and steps["b"].reasons == (R_MESH,)
    # a alone would gain nothing: not automatic
    assert steps["a"].cls == CLASS_ADMIN and steps["a"].reasons == (R_WHOLE_PLAN,)


def test_a_repeater_uplink_is_never_narrowed():
    radios = [
        radio("a", "phy1", "5g", 36, 160, True),
        radio("b", "phy1", "5g", 52, 80),
    ]
    assert not [s for s in _width(_steps(radios)) if s.cls == CLASS_AUTO]


def test_a_mesh_radio_and_a_held_router_are_not_narrowed_automatically():
    a = radio("a", "phy1", "5g", 36, 160)
    b = radio("b", "phy1", "5g", 52, 80)
    c = radio("c", "phy1", "5g", 149, 80)
    mesh = frozenset({frozenset({a.key, c.key})})
    (step,) = _width(_steps([a, b, c], mesh_pairs=mesh))
    assert step.cls == CLASS_NEVER and R_MESH in step.reasons
    radios = [a, b]
    (step,) = _width(tuning_steps(fleet_plan(radios), radios, held={"a"}))
    assert step.cls == CLASS_ADMIN and step.reasons == (R_HELD,)


# --- the run ----------------------------------------------------------------------------


async def _no_sleep(_seconds: float) -> None:
    return None


def test_a_radar_channel_gets_time_to_check_for_radar():
    def reads(channel: int) -> int:
        radios = [radio("a", "phy1", "5g", channel, 160)]
        from custom_components.openwrt_router.wifi_tune import Step, _moved

        return width_reads(
            Step(radios[0], _moved(radios[0], channel, 80), CLASS_AUTO, (), "width")
        )

    assert reads(36) == 3  # 36 to 64 holds radar channels
    assert reads(100) == 9  # 100 to 128 holds the weather radar channels
    assert reads(149) == 1


WIDE = (("a", "phy1", "5g", 36, 160, False), ("b", "phy1", "5g", 52, 80, False))


def _wide_fleet() -> SimFleet:
    fleet = SimFleet(WIDE)
    fleet.steps = lambda: _steps(fleet.list())  # type: ignore[method-assign]
    return fleet


async def test_run_narrows_reads_back_and_is_done():
    fleet = _wide_fleet()
    result = await async_run(
        fleet.steps(), fleet, released=lambda: True, sleep=_no_sleep
    )
    assert result.result == "done" and result.applied == 1
    assert result.journal == (
        {
            "router": "a",
            "radio": "phy1",
            "kind": "width",
            "channel": 36,
            "from": 160,
            "to": 80,
            "outcome": "applied",
        },
    )
    assert fleet.radios[("a", "phy1")].width == 80
    assert [c for c in fleet.calls if c[0] != "read"] == [("width", "a", "phy1", 80)]


async def test_run_with_a_closed_latch_calls_nothing():
    fleet = _wide_fleet()
    result = await async_run(
        fleet.steps(), fleet, released=lambda: False, sleep=_no_sleep
    )
    assert result.result == "write_path_not_released" and fleet.calls == []


@pytest.mark.parametrize(
    ("mode", "result", "writes"),
    [
        ("refuse", "write_refused", [80, 160]),
        ("stuck", "rolled_back", [80, 160]),
        ("silent", "state_changed", []),
    ],
)
async def test_run_puts_the_old_width_back_or_asks_for_a_person(mode, result, writes):
    fleet = _wide_fleet()
    steps = fleet.steps()
    getattr(fleet, mode).add("a")
    out = await async_run(steps, fleet, released=lambda: True, sleep=_no_sleep)
    assert out.result == result and out.applied == 0
    assert [c[3] for c in fleet.calls if c[0] == "width"] == writes
    assert fleet.radios[("a", "phy1")].width == 160


async def test_run_saved_but_not_applied_and_a_refused_way_back_is_a_failure():
    fleet = _wide_fleet()
    steps = fleet.steps()
    answers = iter([True, False])

    async def set_width(entry_id: str, phy: str, width: int) -> bool:
        fleet.calls.append(("width", entry_id, phy, width))
        return next(answers)

    fleet.set_width = set_width  # type: ignore[method-assign]
    out = await async_run(steps, fleet, released=lambda: True, sleep=_no_sleep)
    assert out.result == "rollback_failed"
    assert [c[3] for c in fleet.calls if c[0] == "width"] == [80, 160]


async def test_run_does_nothing_when_width_or_channel_changed_meanwhile():
    for change in ({"width": 80}, {"channel": 44}):
        fleet = _wide_fleet()
        steps = fleet.steps()
        from dataclasses import replace

        fleet.radios[("a", "phy1")] = replace(fleet.radios[("a", "phy1")], **change)
        out = await async_run(steps, fleet, released=lambda: True, sleep=_no_sleep)
        assert out.result == "state_changed"
        assert not [c for c in fleet.calls if c[0] in ("set", "width")]


# --- the writer for real routers --------------------------------------------------------


def _wireless(htmode: str = "HE160", channel: str = "36") -> dict[str, Any]:
    return {
        "radio0": {".type": "wifi-device", "band": "2g", "channel": "1"},
        "radio1": {
            ".type": "wifi-device",
            "band": "5g",
            "channel": channel,
            "htmode": htmode,
        },
        "default_radio1": {
            ".type": "wifi-iface",
            "device": "radio1",
            "ssid": "made-up",
        },
    }


def _iface5(channel: int = 36, htmode: str = "HE160") -> dict[str, Any]:
    return {
        "ifname": "phy1-ap0",
        "phy": "phy1",
        "mode": "Master",
        "channel": channel,
        "band": "5g",
        "htmode": htmode,
        "enabled": True,
    }


def _sets(router: _Router) -> list[dict[str, Any]]:
    return [c[2] for c in router.api.calls if c[1] == "set"]


@pytest.mark.parametrize("standard", ["HE", "VHT", "EHT"])
async def test_writer_narrows_the_one_section_and_keeps_the_standard(standard):
    wide, narrow = f"{standard}160", f"{standard}80"
    router = _Router(_wireless(wide), [_iface5(htmode=wide)])
    writer = eng.RouterWriter(router.hass)
    assert await writer.read_channel("e1", "phy1") == 36
    assert await writer.read_width("e1", "phy1") == 160
    with patch(GUARD, _open_guard):
        assert await writer.set_width("e1", "phy1", 80) is True
    assert _sets(router) == [
        {"config": "wireless", "section": "radio1", "values": {"htmode": narrow}}
    ]
    assert await writer.read_channel("e1", "phy1") == 36
    assert await writer.read_width("e1", "phy1") == 80
    # the way back reaches the same section
    with patch(GUARD, _open_guard):
        assert await writer.set_width("e1", "phy1", 160) is True
    assert _sets(router)[-1]["values"] == {"htmode": wide}
    assert router.api.wireless["radio1"]["htmode"] == wide


async def test_writer_way_back_works_when_the_radio_never_changed():
    router = _Router(_wireless(), [_iface5()])
    router.deaf = True
    writer = eng.RouterWriter(router.hass)
    await writer.read_channel("e1", "phy1")
    with patch(GUARD, _open_guard):
        assert await writer.set_width("e1", "phy1", 80) is True
        await writer.read_channel("e1", "phy1")  # still 160 on air
        assert await writer.set_width("e1", "phy1", 160) is True
    assert [s["values"]["htmode"] for s in _sets(router)] == ["HE80", "HE160"]


@pytest.mark.parametrize(
    "wireless",
    [
        _wireless("HE80"),  # config and radio disagree
        _wireless("HT40"),
        _wireless("auto"),
        _wireless(channel="auto"),
        {**_wireless(), "radio9": _wireless()["radio1"]},  # two fit
        {
            **_wireless(),
            "l": {".type": "wifi-iface", "device": "radio1", "mode": "sta"},
        },
        {
            **_wireless(),
            "l": {".type": "wifi-iface", "device": "radio1", "mode": "mesh"},
        },
        {**_wireless(), "l": {".type": "wifi-iface", "device": "radio1", "wds": "1"}},
    ],
)
async def test_writer_writes_no_width_when_the_section_is_not_certain(wireless):
    router = _Router(wireless, [_iface5()])
    writer = eng.RouterWriter(router.hass)
    await writer.read_channel("e1", "phy1")
    with patch(GUARD, _open_guard):
        assert await writer.set_width("e1", "phy1", 80) is False
    assert not [c for c in router.api.calls if c[1] in ("set", "commit")]


async def test_writer_only_goes_between_160_and_80_mhz():
    router = _Router(_wireless(), [_iface5()])
    writer = eng.RouterWriter(router.hass)
    with patch(GUARD, _open_guard):
        assert await writer.set_width("e1", "phy1", 80) is False  # not read yet
        await writer.read_channel("e1", "phy1")
        for width in (160, 40, 20, 320, 0):  # 160: the radio has it already
            assert await writer.set_width("e1", "phy1", width) is False
        assert await writer.set_width("nobody", "phy1", 80) is False
    with patch(GUARD, _busy_guard):
        assert await writer.set_width("e1", "phy1", 80) is False
    assert not [c for c in router.api.calls if c[1] in ("set", "commit")]


async def test_writer_never_widens_a_radio_it_did_not_narrow():
    router = _Router(_wireless("HE80"), [_iface5(htmode="HE80")])
    writer = eng.RouterWriter(router.hass)
    assert await writer.read_width("e1", "phy1") is None  # not read yet
    await writer.read_channel("e1", "phy1")
    assert await writer.read_width("e1", "phy1") == 80
    with patch(GUARD, _open_guard):
        assert await writer.set_width("e1", "phy1", 160) is False
    assert not [c for c in router.api.calls if c[1] in ("set", "commit")]


# --- the whole way: engine, run, writer, simulated routers -----------------------------


class _WideSite(_Site):
    """Router a on 36 with 160 MHz, router b on 52 with 80 MHz."""

    def __init__(self) -> None:
        super().__init__()
        self.sleeps = 0

        async def sleep(_seconds: float) -> None:
            self.sleeps += 1

        self.routers = {
            "a": _Router(_wireless(), [_iface5()], entry_id="a"),
            "b": _Router(_wireless("HE80", "52"), [_iface5(52, "HE80")], entry_id="b"),
        }
        self.auto = eng.AutoChannel(
            self.hass, store=self.auto._store, sleep=sleep, clock=lambda: 1_000
        )

    def htmodes(self, name: str) -> list[str]:
        return [s["values"]["htmode"] for s in _sets(self.routers[name])]


async def test_whole_way_narrow_check_and_done():
    site = _WideSite()
    record = await site.night()
    assert record["result"] == "done" and record["applied"] == 1
    assert record["journal"][0]["kind"] == "width"
    a = site.routers["a"]
    assert a.ifaces[0]["htmode"] == "HE80" and a.ifaces[0]["channel"] == 36
    assert a.api.wireless["radio1"]["htmode"] == "HE80"
    assert [c[1] for c in a.api.calls] == ["get", "commit", "set", "commit"]
    assert site.routers["b"].api.calls == []
    assert "von 160 auf 80 MHz" in site.notes[-1]
    assert site.sleeps == 1  # the radio was back at the first look
    assert (await site.night())["result"] == "nothing_to_do"


async def test_whole_way_radio_is_silent_for_the_radar_check_and_then_fine():
    site = _WideSite()
    a = site.routers["a"]
    refresh = a.coordinator.async_refresh
    quiet = {"polls": 0}

    def on_htmode(section: str, htmode: str) -> None:
        quiet["polls"] = 2
        quiet["htmode"] = htmode

    async def slow_refresh() -> None:
        await refresh()
        if quiet["polls"]:
            quiet["polls"] -= 1
            a.ifaces[0]["channel"] = 0 if quiet["polls"] else 36
            if not quiet["polls"]:
                a.ifaces[0]["htmode"] = quiet["htmode"]

    a.api.on_htmode = on_htmode
    a.coordinator.async_refresh = slow_refresh
    record = await site.night()
    assert record["result"] == "done" and record["applied"] == 1
    assert site.htmodes("a") == ["HE80"]
    assert site.sleeps == 2


async def test_whole_way_radio_keeps_160_mhz_and_the_config_is_put_back():
    site = _WideSite()
    site.routers["a"].deaf = True
    record = await site.night()
    assert record["result"] == "rolled_back"
    assert site.htmodes("a") == ["HE80", "HE160"]
    assert site.routers["a"].api.wireless["radio1"]["htmode"] == "HE160"
    assert site.sleeps == 3 + 1  # waited for the radar check, then one look
    assert site.auto.paused == "rolled_back"
    assert "alte Breite 160 MHz ist wieder eingestellt" in site.notes[-1]
    assert "pausiert" in site.notes[-1]


async def test_whole_way_router_silent_after_the_width_write_asks_for_a_person():
    site = _WideSite()
    site.routers["a"].dies = True
    record = await site.night()
    assert record["result"] == "rollback_failed"
    assert site.htmodes("a") == ["HE80"]  # the router took nothing after it
    assert site.auto.paused == "rollback_failed"
    assert "Bitte nachsehen" in site.notes[-1]
    calls = {n: len(r.api.calls) for n, r in site.routers.items()}
    assert (await site.night())["result"] == eng.RESULT_PAUSED
    assert calls == {n: len(r.api.calls) for n, r in site.routers.items()}


async def test_whole_way_saved_but_not_applied_and_no_way_back_is_a_failure():
    site = _WideSite()
    a = site.routers["a"]
    a.deaf = True
    a.api.on_htmode = lambda _s, _h: a.api.fail.update({"set", "commit"})
    record = await site.night()
    assert record["result"] == "rollback_failed"
    assert a.ifaces[0]["htmode"] == "HE160"  # on air still the old width
    assert a.api.wireless["radio1"]["htmode"] == "HE80"


async def test_whole_way_unclear_section_writes_nothing():
    site = _WideSite()
    a = site.routers["a"]
    a.api.wireless["radio9"] = dict(a.api.wireless["radio1"])
    record = await site.night()
    assert record["result"] == "write_refused"
    assert not [c for c in a.api.calls if c[1] in ("set", "commit")]


def test_notification_in_english():
    record = {
        "result": "done",
        "journal": [
            {
                "router": "a",
                "radio": "phy1",
                "kind": "width",
                "channel": 36,
                "from": 160,
                "to": 80,
                "outcome": "applied",
            }
        ],
    }
    _title, text = eng.notification_text(record, "en")
    assert text == "a: channel width narrowed from 160 to 80 MHz (channel 36, phy1)."


def _ssh_site() -> _WideSite:
    """The real installation's case: rpcd may not commit, SSH works."""
    site = _WideSite()
    for router in site.routers.values():
        router.api.denied.update({"commit", "revert"})
    return site


async def test_whole_way_over_ssh_narrow_check_and_done():
    site = _ssh_site()
    record = await site.night()
    assert record["result"] == "done" and record["applied"] == 1
    a = site.routers["a"]
    assert a.ifaces[0]["htmode"] == "HE80"
    assert a.api.wireless["radio1"]["htmode"] == "HE80"
    assert a.api.ssh == [
        "uci set wireless.radio1.htmode=HE80 && uci commit wireless && wifi reload"
    ]
    assert not [c for c in a.api.calls if c[1] == "set"]
    assert site.routers["b"].api.ssh == []


async def test_whole_way_over_ssh_radio_keeps_160_mhz_and_is_put_back():
    site = _ssh_site()
    site.routers["a"].deaf = True
    record = await site.night()
    assert record["result"] == "rolled_back"
    assert [c.split("=")[1].split(" ")[0] for c in site.routers["a"].api.ssh] == [
        "HE80",
        "HE160",
    ]
    assert site.routers["a"].api.wireless["radio1"]["htmode"] == "HE160"


async def test_whole_way_without_commit_right_and_without_ssh_changes_nothing():
    site = _ssh_site()
    site.routers["a"].api.ssh_rc = 255
    record = await site.night()
    assert record["result"] == "write_refused"
    a = site.routers["a"]
    assert a.api.wireless["radio1"]["htmode"] == "HE160"
    assert not [c for c in a.api.calls if c[1] == "set"]  # nothing staged
