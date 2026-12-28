"""Automatic channel choice on real routers (1.68.0): call list, writer, switch.

Every router here is simulated; nothing in this file reaches a network.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from wifi_tune_sim import LAYOUT_2026_12_27, MESH_2026_12_27, SimFleet

from custom_components.openwrt_router import wifi_tune_engine as eng
from custom_components.openwrt_router.api import (
    TUNE_CHANNELS,
    OpenWrtMethodNotFoundError,
    OpenWrtResponseError,
    async_read_radio_sections,
    async_set_radio_channel,
)
from custom_components.openwrt_router.channel_plan import is_dfs
from custom_components.openwrt_router.channel_suggest import fleet_plan
from custom_components.openwrt_router.heal_guard import ManualOutcome
from custom_components.openwrt_router.wifi_tune import (
    CLASS_AUTO,
    tuning_output,
    tuning_steps,
)

BASE = Path(__file__).resolve().parents[1] / "custom_components" / "openwrt_router"
THREE_ON_ONE = tuple((name, "phy0", "2.4g", 1, 20, False) for name in "abc")


# --- the two router calls ---------------------------------------------------------------


class _Api:
    """rpcd as far as the two calls need it."""

    def __init__(self, wireless: dict[str, Any] | None = None) -> None:
        self.calls: list[tuple[str, str, dict[str, Any]]] = []
        self.fail: set[str] = set()
        self.wireless = wireless or {}
        self.wifi_actions: dict[str, float] = {}
        self.reverted = 0
        self.reloads = 0
        self.denied: set[str] = set()  # methods the rpcd rights do not allow
        self.fail_commit: int | None = None  # this commit (from 1) fails
        self.commits = 0
        self.ssh: list[str] = []
        self.ssh_rc = 0

    async def _call(self, obj: str, method: str, params: dict[str, Any]) -> Any:
        self.calls.append((obj, method, params))
        if method in self.denied:
            raise OpenWrtMethodNotFoundError(f"rpcd ACL blocks uci/{method}")
        if method in self.fail:
            raise OpenWrtResponseError("refused")
        if method == "commit":
            self.commits += 1
            if self.commits == self.fail_commit:
                raise OpenWrtResponseError("refused")
        if method == "set":
            self.staged = (params["section"], dict(params["values"]))
        if method == "commit" and self.staged and self.staged[0] in self.wireless:
            section, values = self.staged
            self.wireless[section] = {**self.wireless[section], **values}
            if "channel" in values:
                self.on_commit(section, int(values["channel"]))
            if "htmode" in values:
                self.on_htmode(section, values["htmode"])
        if method == "commit":
            self.staged = None
        return {}

    async def _asyncssh_run(self, command: str, *, timeout: float, binary: bool):
        """The router's shell, as far as the one command needs it."""
        self.ssh.append(command)
        if self.ssh_rc != 0:
            return (self.ssh_rc, "", b"failed")
        target = command.split(" && ")[0].removeprefix("uci set ").strip("'")
        path, value = target.split("=")
        _config, section, option = path.split(".")
        if section in self.wireless:
            self.wireless[section] = {**self.wireless[section], option: value}
            if option == "channel":
                self.on_commit(section, int(value))
            else:
                self.on_htmode(section, value)
        return (0, "", b"")

    staged: tuple[str, dict[str, str]] | None = None

    def on_commit(self, section: str, channel: int) -> None:
        """The radio follows its config (a router model overrides this)."""

    def on_htmode(self, section: str, htmode: str) -> None:
        """The same for a new channel width."""

    async def get_uci_wireless(self) -> dict[str, Any]:
        self.calls.append(("uci", "get", {"config": "wireless"}))
        if "get" in self.fail:
            raise OpenWrtResponseError("refused")
        return self.wireless

    async def reload_wifi(self, *, applied_by_commit: bool = False) -> bool:
        assert applied_by_commit is True
        self.reloads += 1
        return True

    async def _revert_staged_wireless(self) -> None:
        self.reverted += 1

    def _invalidate_hostapd_cache(self) -> None:
        pass


async def test_a_channel_change_is_exactly_set_and_commit_of_one_value():
    api = _Api()
    assert await async_set_radio_channel(api, "radio0", 6) is True
    # the commit right is asked first, with nothing staged
    assert api.calls == [
        ("uci", "commit", {"config": "wireless"}),
        (
            "uci",
            "set",
            {"config": "wireless", "section": "radio0", "values": {"channel": "6"}},
        ),
        ("uci", "commit", {"config": "wireless"}),
    ]
    assert api.ssh == []
    assert api.reloads == 1 and api.reverted == 0
    assert "set_radio_channel" in api.wifi_actions


def test_only_channels_allowed_everywhere_and_never_a_radar_channel():
    assert frozenset({1, 6, 11, 36, 40, 44, 48}) == TUNE_CHANNELS
    assert not is_dfs(c for c in TUNE_CHANNELS if c > 14)


@pytest.mark.parametrize(
    ("section", "channel"),
    [
        ("radio0", 52),  # radar
        ("radio0", 13),
        ("radio0", 149),
        ("radio0", True),
        ("radio0", "6"),
        ("radio0; reboot", 6),
        ("", 6),
        (None, 6),
    ],
)
async def test_anything_else_is_refused_without_a_call(section, channel):
    api = _Api()
    assert await async_set_radio_channel(api, section, channel) is False
    assert api.calls == []


async def test_a_refused_commit_takes_the_staged_value_back():
    api = _Api()
    api.fail_commit = 2
    assert await async_set_radio_channel(api, "radio1", 36) is False
    assert api.reverted == 1 and api.reloads == 0
    api = _Api()
    api.fail.add("set")
    assert await async_set_radio_channel(api, "radio1", 36) is False
    assert [c[1] for c in api.calls] == ["commit", "set"]
    # a router that does not answer the first question gets nothing staged
    api = _Api()
    api.fail.add("commit")
    assert await async_set_radio_channel(api, "radio1", 36) is False
    assert [c[1] for c in api.calls] == ["commit"] and api.ssh == []
    assert api.reverted == 0


WIRELESS = {
    "radio0": {".type": "wifi-device", "band": "2g", "channel": "1"},
    "radio1": {".type": "wifi-device", "band": "5g", "channel": "36"},
    "radio2": {".type": "wifi-device", "hwmode": "11a", "channel": "auto"},
    "off": {".type": "wifi-device", "band": "2g", "channel": "1", "disabled": "1"},
    "default_radio0": {
        ".type": "wifi-iface",
        "device": "radio0",
        "ssid": "made-up",
        "key": "made-up-key",
    },
}


def _sec(
    section, band, channel, *, disabled="0", link="0", htmode=""
) -> dict[str, str]:
    return {
        "section": section,
        "band": band,
        "channel": channel,
        "htmode": htmode,
        "disabled": disabled,
        "link": link,
    }


@pytest.mark.parametrize(
    "iface",
    [
        {"mode": "sta"},  # a repeater's link upstream
        {"mode": "mesh"},
        {"mode": "ap", "wds": "1"},
        {"mode": "sta", "disabled": "1"},  # switched off still counts
    ],
)
async def test_a_radio_with_a_link_between_routers_is_marked(iface):
    wireless = {
        **WIRELESS,
        "link0": {".type": "wifi-iface", "device": "radio0", **iface},
    }
    sections = await async_read_radio_sections(_Api(wireless))
    assert sections[0] == _sec("radio0", "2g", "1", link="1")
    assert sections[1] == _sec("radio1", "5g", "36")


async def test_reading_the_radio_sections_keeps_no_name_and_no_key():
    api = _Api(WIRELESS)
    sections = await async_read_radio_sections(api)
    assert sections == [
        _sec("radio0", "2g", "1"),
        _sec("radio1", "5g", "36"),
        _sec("radio2", "5g", "auto"),
        _sec("off", "2g", "1", disabled="1"),
    ]
    assert "made-up" not in repr(sections)
    api.fail.add("get")
    assert await async_read_radio_sections(api) is None


def test_the_two_calls_have_one_caller():
    for name in ("async_set_radio_channel", "async_read_radio_sections"):
        users = sorted(
            p.name for p in BASE.glob("*.py") if name in p.read_text(encoding="utf-8")
        )
        assert users == ["api.py", "wifi_tune_engine.py"], name
    writers = sorted(
        p.name
        for p in BASE.glob("*.py")
        if "async def set_channel" in p.read_text(encoding="utf-8")
    )
    # the protocol in wifi_tune_run and the one writer for real routers
    assert writers == ["wifi_tune_engine.py", "wifi_tune_run.py"]


# --- the writer for real routers --------------------------------------------------------


def _iface(phy: str, channel: int, band: str) -> dict[str, Any]:
    return {
        "ifname": f"{phy}-ap0",
        "phy": phy,
        "mode": "Master",
        "channel": channel,
        "band": band,
        "htmode": "HT20",
        "enabled": True,
    }


class _Router:
    """One simulated router behind hass.config_entries.

    ``radio0`` is ``phy0``, ``radio1`` is ``phy1``. A commit moves the radio
    to the configured channel, unless ``deaf`` (takes the config, keeps the
    channel) or ``dies`` (does not answer any more after the commit).
    """

    def __init__(
        self,
        wireless: dict[str, Any],
        ifaces: list[dict[str, Any]],
        entry_id: str = "e1",
    ) -> None:
        self.api = _Api({k: dict(v) for k, v in wireless.items()})
        self.ifaces = ifaces
        self.polls = 0
        self.answers = True
        self.deaf = False
        self.dies = False
        router = self

        def on_commit(section: str, channel: int) -> None:
            if router.dies:
                router.answers = False
                router.api.fail.update({"get", "set", "commit"})
            if router.deaf or router.dies:
                return
            for iface in router.ifaces:
                if iface["phy"] == section.replace("radio", "phy"):
                    iface["channel"] = channel

        def on_htmode(section: str, htmode: str) -> None:
            if router.dies:
                router.answers = False
                router.api.fail.update({"get", "set", "commit"})
            if router.deaf or router.dies:
                return
            for iface in router.ifaces:
                if iface["phy"] == section.replace("radio", "phy"):
                    iface["htmode"] = htmode

        self.api.on_commit = on_commit  # type: ignore[method-assign]
        self.api.on_htmode = on_htmode  # type: ignore[method-assign]

        class _Coordinator:
            last_update_success = True
            data = SimpleNamespace(ap_interfaces=ifaces, sta_interfaces=[])

            async def async_refresh(self) -> None:
                router.polls += 1
                self.last_update_success = router.answers

        self.coordinator = _Coordinator()
        self.entry = SimpleNamespace(
            entry_id=entry_id,
            domain="openwrt_router",
            title=entry_id,
            runtime_data=SimpleNamespace(api=self.api, coordinator=self.coordinator),
        )
        self.hass = MagicMock()
        self.hass.config_entries.async_get_entry = lambda entry_id: (
            self.entry if entry_id == self.entry.entry_id else None
        )


@asynccontextmanager
async def _open_guard(*_args: Any, **_kwargs: Any):
    yield ManualOutcome()


@asynccontextmanager
async def _busy_guard(*_args: Any, **_kwargs: Any):
    raise HomeAssistantError("repair_running")
    yield  # pragma: no cover


GUARD = "custom_components.openwrt_router.heal_guard.async_manual_action"


async def test_writer_reads_by_a_fresh_poll_and_writes_the_one_matching_section():
    router = _Router(WIRELESS, [_iface("phy0", 1, "2.4g"), _iface("phy1", 36, "5g")])
    writer = eng.RouterWriter(router.hass)
    assert await writer.read_channel("e1", "phy0") == 1
    assert router.polls == 1
    with patch(GUARD, _open_guard):
        assert await writer.set_channel("e1", "phy0", 6) is True
    sets = [c for c in router.api.calls if c[1] == "set"]
    assert sets == [
        (
            "uci",
            "set",
            {"config": "wireless", "section": "radio0", "values": {"channel": "6"}},
        )
    ]
    # the way back reaches the same section, whatever the radio shows now
    router.ifaces[0]["channel"] = 0
    with patch(GUARD, _open_guard):
        assert await writer.set_channel("e1", "phy0", 1) is True
    assert [c[2]["section"] for c in router.api.calls if c[1] == "set"] == [
        "radio0",
        "radio0",
    ]


async def test_writer_writes_nothing_when_the_section_is_not_certain():
    two = {**WIRELESS, "radio9": {".type": "wifi-device", "band": "2g", "channel": "1"}}
    auto = {"radio0": {".type": "wifi-device", "band": "2g", "channel": "auto"}}
    for wireless in (two, auto, {}):
        router = _Router(wireless, [_iface("phy0", 1, "2.4g")])
        writer = eng.RouterWriter(router.hass)
        assert await writer.read_channel("e1", "phy0") == 1
        with patch(GUARD, _open_guard):
            assert await writer.set_channel("e1", "phy0", 6) is False
        assert not [c for c in router.api.calls if c[1] in ("set", "commit")]


async def test_writer_never_writes_unread_unknown_or_across_bands():
    router = _Router(WIRELESS, [_iface("phy0", 1, "2.4g")])
    writer = eng.RouterWriter(router.hass)
    with patch(GUARD, _open_guard):
        assert await writer.set_channel("e1", "phy0", 6) is False  # not read yet
        assert await writer.set_channel("nobody", "phy0", 6) is False
        assert await writer.read_channel("e1", "phy0") == 1
        assert await writer.set_channel("e1", "phy0", 36) is False  # other band
    assert await writer.read_channel("e1", "phy7") is None
    assert await writer.read_channel("nobody", "phy0") is None
    assert not [c for c in router.api.calls if c[1] in ("set", "commit")]


async def test_writer_reports_a_router_that_does_not_answer():
    router = _Router(WIRELESS, [_iface("phy0", 1, "2.4g")])
    router.answers = False
    assert await eng.RouterWriter(router.hass).read_channel("e1", "phy0") is None


async def test_writer_does_not_write_while_self_healing_works_on_the_router():
    router = _Router(WIRELESS, [_iface("phy0", 1, "2.4g")])
    writer = eng.RouterWriter(router.hass)
    await writer.read_channel("e1", "phy0")
    with patch(GUARD, _busy_guard):
        assert await writer.set_channel("e1", "phy0", 6) is False
    assert not [c for c in router.api.calls if c[1] in ("set", "commit")]


async def test_writer_never_writes_a_radio_that_links_two_routers():
    """Second check, independent of the plan: the router's own config."""
    for link in ({"mode": "sta"}, {"mode": "mesh"}, {"mode": "ap", "wds": "1"}):
        wireless = {
            **WIRELESS,
            "l": {".type": "wifi-iface", "device": "radio0", **link},
        }
        router = _Router(wireless, [_iface("phy0", 1, "2.4g")])
        writer = eng.RouterWriter(router.hass)
        assert await writer.read_channel("e1", "phy0") == 1
        with patch(GUARD, _open_guard):
            assert await writer.set_channel("e1", "phy0", 6) is False
        assert not [c for c in router.api.calls if c[1] in ("set", "commit")]


async def test_writer_does_not_read_a_radio_the_poll_marks_as_uplink():
    router = _Router(WIRELESS, [_iface("phy0", 1, "2.4g")])
    router.coordinator.data.sta_interfaces = [{"ifname": "phy0-sta0"}]
    assert await eng.RouterWriter(router.hass).read_channel("e1", "phy0") is None


# --- the whole way: engine, run, writer, simulated routers -----------------------------


class _Site:
    """Three simulated routers on channel 1 behind one hass."""

    def __init__(self) -> None:
        self.routers = {
            name: _Router(WIRELESS, [_iface("phy0", 1, "2.4g")], entry_id=name)
            for name in ("a", "b", "c")
        }
        self.hass = MagicMock()
        self.hass.config.language = "de"
        self.hass.config_entries.async_get_entry = lambda entry_id: (
            self.routers[entry_id].entry if entry_id in self.routers else None
        )
        self.notes: list[str] = []
        self.auto = eng.AutoChannel(
            self.hass, store=_Store(), sleep=_no_sleep, clock=lambda: 1_000
        )

    def steps(self):
        from custom_components.openwrt_router.fleet import radios_of

        radios = [
            radio
            for name, router in self.routers.items()
            for radio in radios_of(name, name, router.coordinator)
        ]
        return tuning_steps(fleet_plan(radios), radios)

    def channel(self, name: str) -> int:
        return self.routers[name].ifaces[0]["channel"]

    def writes(self, name: str) -> list[str]:
        return [
            c[2]["values"]["channel"]
            for c in self.routers[name].api.calls
            if c[1] == "set"
        ]

    async def night(self) -> dict[str, Any]:
        with (
            patch.object(eng, "async_track_time_change"),
            patch(
                "custom_components.openwrt_router.fleet.wifi_tuning_steps",
                lambda _hass: self.steps(),
            ),
            patch(
                "custom_components.openwrt_router.fleet.fleet_complete",
                lambda _hass: all(r.answers for r in self.routers.values()),
            ),
            patch(
                "homeassistant.components.persistent_notification.async_create",
                lambda _hass, text, _title, _id: self.notes.append(text),
            ),
            patch(GUARD, _open_guard),
        ):
            if not self.auto.loaded:
                await self.auto.async_start()
                self.auto.set_enabled(True)
            return await self.auto.async_run(eng.TRIGGER_NIGHT)


async def test_whole_way_write_check_and_done():
    site = _Site()
    record = await site.night()
    assert record["result"] == "done" and record["applied"] == 1
    moved = record["journal"][0]["router"]
    assert site.channel(moved) == record["journal"][0]["to"] != 1
    assert site.writes(moved) == [str(record["journal"][0]["to"])]
    # exactly: read section, set, commit; nothing on the other routers
    assert [c[1] for c in site.routers[moved].api.calls] == [
        "get",
        "commit",
        "set",
        "commit",
    ]
    for name, router in site.routers.items():
        if name != moved:
            assert router.api.calls == []
    await site.night()
    assert sorted(site.channel(n) for n in site.routers) == [1, 6, 11]
    assert (await site.night())["result"] == "nothing_to_do"


async def test_whole_way_radio_stays_on_the_old_channel_config_is_put_back():
    site = _Site()
    for router in site.routers.values():
        router.deaf = True
    record = await site.night()
    assert record["result"] == "rolled_back"
    moved = record["journal"][0]["router"]
    # the radio never left channel 1, but its config said the new channel:
    # the old one is written back, or the next restart would move the radio
    assert site.channel(moved) == 1
    assert site.writes(moved) == [str(record["journal"][0]["to"]), "1"]
    assert site.routers[moved].api.wireless["radio0"]["channel"] == "1"
    assert site.auto.paused == "rolled_back"
    assert "pausiert" in site.notes[-1]


async def test_whole_way_radio_on_a_third_channel_gets_the_old_one_back():
    site = _Site()
    for router in site.routers.values():
        first = router.api.on_commit

        def odd(section, channel, router=router, first=first):
            first(section, channel)
            if len([c for c in router.api.calls if c[1] == "set"]) == 1:
                router.ifaces[0]["channel"] = 3  # the driver chose something else

        router.api.on_commit = odd
    record = await site.night()
    assert record["result"] == "rolled_back"
    moved = record["journal"][0]["router"]
    assert site.writes(moved) == [str(record["journal"][0]["to"]), "1"]
    assert site.channel(moved) == 1
    assert site.routers[moved].api.wireless["radio0"]["channel"] == "1"
    assert site.auto.paused == "rolled_back"


async def test_whole_way_saved_but_not_applied_and_no_way_back_is_not_called_restored():
    """The config holds the new channel and the write back fails: a person."""
    site = _Site()
    for router in site.routers.values():
        router.deaf = True
        first = router.api.on_commit

        def then_refuse(section, channel, router=router, first=first):
            first(section, channel)
            router.api.fail.update({"set", "commit"})

        router.api.on_commit = then_refuse
    record = await site.night()
    assert record["result"] == "rollback_failed"
    moved = record["journal"][0]["router"]
    assert site.channel(moved) == 1  # still sends on the old channel
    assert site.routers[moved].api.wireless["radio0"]["channel"] != "1"
    assert site.auto.paused == "rollback_failed"
    assert "Bitte nachsehen" in site.notes[-1]


async def test_whole_way_unclear_section_writes_nothing_and_says_refused():
    site = _Site()
    for router in site.routers.values():
        router.api.wireless["radio9"] = dict(WIRELESS["radio0"])
    record = await site.night()
    assert record["result"] == "write_refused"
    assert all(
        not [c for c in r.api.calls if c[1] in ("set", "commit")]
        for r in site.routers.values()
    )


async def test_whole_way_router_silent_after_the_write_asks_for_a_person():
    site = _Site()
    for router in site.routers.values():
        router.dies = True
    record = await site.night()
    assert record["result"] == "rollback_failed"
    moved = record["journal"][0]["router"]
    # the way back was tried, the router did not answer its first question
    calls = [c[1] for c in site.routers[moved].api.calls]
    assert calls == ["get", "commit", "set", "commit", "commit"]
    assert site.auto.paused == "rollback_failed"
    assert "Bitte nachsehen" in site.notes[-1] and "pausiert" in site.notes[-1]
    # and no further night touches any router
    calls = {n: len(r.api.calls) for n, r in site.routers.items()}
    assert (await site.night())["result"] == eng.RESULT_PAUSED
    assert calls == {n: len(r.api.calls) for n, r in site.routers.items()}


async def test_whole_way_a_router_that_is_down_before_the_night_stops_everything():
    site = _Site()
    site.routers["c"].answers = False
    site.routers["c"].coordinator.last_update_success = False
    assert (await site.night())["result"] == eng.RESULT_INCOMPLETE
    assert all(r.api.calls == [] for r in site.routers.values())


# --- never a mesh or uplink radio, never a radar channel ---------------------------------


def test_no_automatic_step_ever_targets_a_link_radio_or_a_radar_channel():
    """500 random installations: what the plan hands to the automatic."""
    import random

    from wifi_tune_sim import radio

    rng = random.Random(1680)
    seen = narrower = 0
    for _ in range(500):
        radios, mesh = [], set()
        for n in range(rng.randint(2, 8)):
            name = f"r{n}"
            radios.append(radio(name, "phy0", "2.4g", rng.choice([1, 3, 6, 9, 11, 13])))
            if rng.random() < 0.8:
                channel = rng.choice([36, 40, 44, 48, 52, 60, 100, 116, 149])
                width = rng.choice([20, 40, 80, 160]) if channel < 149 else 80
                radios.append(
                    radio(name, "phy1", "5g", channel, width, rng.random() < 0.2)
                )
        twos = [r for r in radios if r.band == "2.4g"]
        if len(twos) >= 2 and rng.random() < 0.5:
            a, b = rng.sample(twos, 2)
            mesh.add(frozenset({a.key, b.key}))
        pairs = frozenset(mesh)
        protected = {k for pair in pairs for k in pair}
        steps = tuning_steps(
            fleet_plan(radios, mesh_pairs=pairs), radios, mesh_pairs=pairs
        )
        for step in steps:
            if step.cls != CLASS_AUTO:
                continue
            seen += 1
            assert step.radio.key not in protected
            assert step.radio.backhaul is False
            if step.kind == "width":
                # half of the block the radio sends on today, same channel
                narrower += 1
                assert (step.radio.width, step.target.width) == (160, 80)
                assert step.target.channel == step.radio.channel
                assert set(step.target.subchannels()) < set(step.radio.subchannels())
                continue
            assert step.target.width == step.radio.width
            assert not is_dfs(step.target.subchannels())
            assert step.target.channel in TUNE_CHANNELS
    assert seen > 100 and narrower > 20


# --- switch, night, pause ---------------------------------------------------------------


class _Store:
    def __init__(self, data: Any = None) -> None:
        self.data = data
        self.saved: Any = None

    async def async_load(self) -> Any:
        return self.data

    def async_delay_save(self, func: Any, _delay: float) -> None:
        self.saved = func()


async def _no_sleep(_s: float) -> None:
    return None


class _Bench:
    """An AutoChannel over a simulated fleet."""

    def __init__(self, layout=THREE_ON_ONE, store: Any = None) -> None:
        self.fleet = SimFleet(layout)
        self.complete = True
        self.released = True
        self.store = store or _Store()
        self.hass = MagicMock()
        self.hass.config.language = "de"
        self.notes: list[tuple[str, str]] = []
        self.auto = eng.AutoChannel(
            self.hass,
            store=self.store,
            writer=lambda _context: self.fleet,
            released=lambda: self.released,
            sleep=_no_sleep,
            clock=lambda: 1_000,
        )

    async def start(self) -> _Bench:
        with patch.object(eng, "async_track_time_change") as track:
            await self.auto.async_start()
        self.track = track
        return self

    async def run(self, trigger: str = eng.TRIGGER_NIGHT) -> dict[str, Any]:
        def note(_hass, text, title, _id):
            self.notes.append((title, text))

        with (
            patch(
                "custom_components.openwrt_router.fleet.wifi_tuning_steps",
                lambda _hass: self.fleet.steps(),
            ),
            patch(
                "custom_components.openwrt_router.fleet.fleet_complete",
                lambda _hass: self.complete,
            ),
            patch(
                "homeassistant.components.persistent_notification.async_create", note
            ),
        ):
            return await self.auto.async_run(trigger)


def test_the_latch_is_a_code_constant_and_open():
    assert eng.WIFI_AUTO_RELEASED is True
    assert eng.wifi_auto_released() is True


async def test_off_on_delivery_and_then_no_router_is_called():
    bench = await _Bench().start()
    assert bench.auto.status()["state"] == "off"
    assert bench.auto.status()["enabled"] is False
    assert (await bench.run())["result"] == eng.RESULT_OFF
    await bench.auto._on_night()
    assert bench.fleet.calls == []
    assert bench.track.call_args.kwargs == {"hour": 3, "minute": 30, "second": 0}


async def test_closed_latch_wins_over_the_switch():
    bench = await _Bench().start()
    bench.auto.set_enabled(True)
    bench.released = False
    assert bench.auto.status()["state"] == "locked"
    assert (await bench.run())["result"] == "write_path_not_released"
    assert bench.fleet.calls == []


async def test_one_change_a_night_until_nothing_is_left():
    bench = await _Bench().start()
    bench.auto.set_enabled(True)
    before = bench.fleet.conflicts()
    first = await bench.run()
    assert first["result"] == "done" and first["applied"] == 1
    assert len(bench.fleet.writes) == 1
    assert bench.fleet.conflicts() < before
    assert bench.notes and "umgestellt" in bench.notes[0][1]
    await bench.run()
    assert len(bench.fleet.writes) == 2 and bench.fleet.conflicts() == 0
    calls = len(bench.fleet.calls)
    for _ in range(3):
        assert (await bench.run())["result"] == "nothing_to_do"
    assert len(bench.fleet.calls) == calls
    # quiet nights do not fill the history
    assert [r["result"] for r in bench.auto.runs] == ["nothing_to_do", "done", "done"]
    assert bench.store.saved["enabled"] is True


async def test_a_missing_router_stops_the_run_before_any_call():
    bench = await _Bench().start()
    bench.auto.set_enabled(True)
    bench.complete = False
    assert (await bench.run())["result"] == eng.RESULT_INCOMPLETE
    assert bench.fleet.calls == []
    assert bench.auto.paused is None


@pytest.mark.parametrize(
    ("fault", "result"),
    [
        ("stuck", "rolled_back"),
        ("refuse", "write_refused"),
        ("no_way_back", "rollback_failed"),
    ],
)
async def test_a_failed_change_pauses_until_an_admin_switches_on_again(fault, result):
    bench = await _Bench().start()
    bench.auto.set_enabled(True)
    step = next(s for s in bench.fleet.steps() if s.cls == CLASS_AUTO)
    getattr(bench.fleet, fault).add(step.radio.entry_id)
    if fault == "no_way_back":
        # takes the change, shows another channel, then takes nothing more
        original = bench.fleet.set_channel

        async def odd(entry_id, phy, channel):
            done = await original(entry_id, phy, channel)
            key = (entry_id, phy)
            bench.fleet.radios[key] = replace(
                bench.fleet.radios[key], channel=3, center=3
            )
            return done

        bench.fleet.set_channel = odd
    record = await bench.run()
    assert record["result"] == result
    assert bench.auto.paused == result
    assert bench.auto.status()["state"] == "paused"
    assert "pausiert" in bench.notes[-1][1]
    calls = len(bench.fleet.calls)
    assert (await bench.run())["result"] == eng.RESULT_PAUSED
    await bench.auto._on_night()
    assert len(bench.fleet.calls) == calls
    assert bench.auto.set_enabled(True)["state"] == "on"


async def test_a_channel_changed_elsewhere_does_not_pause():
    bench = await _Bench().start()
    bench.auto.set_enabled(True)
    steps = bench.fleet.steps()
    step = next(s for s in steps if s.cls == CLASS_AUTO)
    with (
        patch(
            "custom_components.openwrt_router.fleet.wifi_tuning_steps",
            lambda _hass: steps,
        ),
        patch(
            "custom_components.openwrt_router.fleet.fleet_complete", lambda _hass: True
        ),
        patch("homeassistant.components.persistent_notification.async_create"),
    ):
        await bench.fleet.set_channel(step.radio.entry_id, step.radio.phy, 11)
        bench.fleet.calls.clear()
        record = await bench.auto.async_run(eng.TRIGGER_NIGHT)
    assert record["result"] == "state_changed"
    assert bench.fleet.writes == [] and bench.auto.paused is None


async def test_switch_and_pause_survive_a_restart():
    stored = {
        "enabled": True,
        "paused": "rolled_back",
        "runs": [{"at": 5, "result": "rolled_back", "journal": []}, "junk"],
    }
    bench = await _Bench(store=_Store(stored)).start()
    assert bench.auto.status()["state"] == "paused"
    assert len(bench.auto.runs) == 1
    await bench.auto._on_night()
    assert bench.fleet.calls == []


async def test_the_width_switch_survives_a_restart_and_is_on_without_a_word():
    store = _Store({"enabled": True, "paused": None, "runs": []})
    bench = await _Bench(store=store).start()
    assert bench.auto.status()["narrow"] is True
    assert bench.auto.set_narrow(False)["enabled"] is True
    again = await _Bench(store=_Store(store.saved)).start()
    assert again.auto.narrow is False and again.auto.enabled is True


async def test_only_one_run_at_a_time():
    bench = await _Bench().start()
    bench.auto.set_enabled(True)
    bench.auto.running = True
    assert (await bench.run())["result"] == eng.RESULT_BUSY
    assert bench.fleet.calls == []


def test_notification_names_router_and_channels_in_both_languages():
    record = {
        "result": "done",
        "journal": [
            {"router": "ap3", "radio": "phy0", "from": 1, "to": 6, "outcome": "applied"}
        ],
    }
    assert "ap3: Kanal 1 auf Kanal 6" in eng.notification_text(record, "de")[1]
    assert (
        "ap3: channel 1 changed to channel 6" in eng.notification_text(record, "en")[1]
    )


# --- what it would do on the real installation today ------------------------------------


def test_todays_real_channels_only_get_narrower_5_ghz_channels():
    """2.4 GHz is at its minimum; on 5 GHz four radios go from 160 to 80 MHz."""
    fleet = SimFleet(LAYOUT_2026_12_27)
    plan = fleet_plan(fleet.list(), mesh_pairs=MESH_2026_12_27)
    out = tuning_output(plan, fleet.list(), mesh_pairs=MESH_2026_12_27)
    assert out["state"] == "improvable_auto"
    assert (out["conflicts"], out["after_auto"], out["after_all"]) == (11, 7, 7)
    assert out["counts"] == {"auto": 4, "admin": 2, "never": 0}
    auto = [s for s in out["steps"] if s["class"] == "auto"]
    assert [(s["router"], s["kind"], s["channel"]) for s in auto] == [
        ("ap3", "width", 60),
        ("gateway", "width", 36),
        ("ap2", "width", 100),
        ("ap4", "width", 116),
    ]
    assert all((s["width_now"], s["width_mhz"]) == (160, 80) for s in auto)
    assert all(s["channel"] == s["channel_now"] for s in auto)
    counts = [(s["conflicts_before"], s["conflicts_after"]) for s in auto]
    assert counts == [(7, 5), (5, 4), (4, 4), (4, 3)]  # never more than before
    rest = [s for s in out["steps"] if s["class"] != "auto"]
    assert all(s["reasons"] == ["dfs_target"] for s in rest)
    band24 = next(b for b in plan["bands"] if b["band"] == "2.4g")
    assert band24["conflicts"] == band24["minimum"] == 4


async def test_four_nights_on_it_narrow_four_radios_and_touch_nothing_else():
    bench = _Bench(LAYOUT_2026_12_27)
    bench.fleet.steps = lambda: tuning_steps(  # type: ignore[method-assign]
        fleet_plan(bench.fleet.list(), mesh_pairs=MESH_2026_12_27),
        bench.fleet.list(),
        mesh_pairs=MESH_2026_12_27,
    )
    before = {k: (r.channel, r.width) for k, r in bench.fleet.radios.items()}
    await bench.start()
    bench.auto.set_enabled(True)
    for _night in range(4):
        record = await bench.run()
        assert record["result"] == "done" and record["applied"] == 1
    assert (await bench.run())["result"] == "nothing_to_do"
    writes = [c for c in bench.fleet.calls if c[0] in ("set", "width")]
    assert writes == [
        ("width", "ap3", "phy1", 80),
        ("width", "gateway", "phy1", 80),
        ("width", "ap2", "phy1", 80),
        ("width", "ap4", "phy1", 80),
    ]
    after = {k: (r.channel, r.width) for k, r in bench.fleet.radios.items()}
    changed = {k for k in before if before[k] != after[k]}
    assert changed == {(w[1], w[2]) for w in writes}
    assert all(after[k] == (before[k][0], 80) for k in changed)
