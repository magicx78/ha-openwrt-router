"""Master router, package P2: the follow controller (follow_engine.py).

Plan docs/plans/2026-12-01-master-router.md, test 2. A fleet of fake
routers (``FakeEntry`` + ``FakeCoordinator`` of core_testkit, an api whose
``set_wifi_state`` flips the radio in the follower's poll data) and the
controller as ``__init__`` wires it. The follower writes run through a
recorder around the real ``heal_guard.async_manual_action`` (busy routers
are refused like a real repair lock would refuse them).

Covered: pass-on to followers with mixed results (ok, offline, not present,
not switchable, repair lock, exception, timeout); master failure -> no
pass-on (through the real switch entity); no second pass-on after the
master's own command; the first poll only sets the base; a router-side
change is passed on with a context without user; catch-up after a return,
dropped after a manual follower switch, expired after 24 h, a failed write
retried once; last command wins; followers one after the other with a
pause; an uplink SSID never follows; a follower write never reaches the
switch hook; the issue opens and clears itself; attributes; align now;
feature off = nothing.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Iterator
from functools import partial
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from core_testkit import FakeCoordinator, FakeEntry, MemoryStore, drain, make_hass
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError

from custom_components.openwrt_router import follow_engine as fe
from custom_components.openwrt_router import heal_guard as hg
from custom_components.openwrt_router.const import (
    DATA_FOLLOW_CONTROLLER,
    DOMAIN,
    FOLLOW_CATCH_UP_MAX_AGE_S,
    OPTION_FOLLOW_CATCH_UP,
    OPTION_FOLLOW_FOLLOWERS,
    OPTION_FOLLOW_MASTER_ENABLED,
    OPTION_FOLLOW_NETWORKS,
)
from custom_components.openwrt_router.follow_model import FollowResult
from custom_components.openwrt_router.switch import OpenWrtWifiSwitchEntity

R = FollowResult
USER = Context(user_id="user-1")


def radio(section: str, ssid: str, band: str, enabled: bool = True) -> dict:
    return {
        "uci_section": section,
        "ifname": "" if section else f"phy-{ssid}-{band}",
        "ssid": ssid,
        "band": band,
        "enabled": enabled,
        "is_guest": ssid == "Gast",
        "mode": "ap",  # the UCI path reports the mode (1.55.0)
    }


def poll_data(*radios: dict, sta: tuple[dict, ...] = ()) -> Any:
    return SimpleNamespace(
        wifi_radios=[dict(r) for r in radios],
        ap_interfaces=[],
        sta_interfaces=list(sta),
        clients=[],
    )


def master_opts(
    *followers: str, networks: tuple[str, ...] = ("Gast",), catch_up: bool = True
) -> dict[str, Any]:
    return {
        OPTION_FOLLOW_MASTER_ENABLED: True,
        OPTION_FOLLOW_FOLLOWERS: list(followers),
        OPTION_FOLLOW_NETWORKS: list(networks),
        OPTION_FOLLOW_CATCH_UP: catch_up,
    }


class Fleet:
    """Fake routers around one real controller."""

    def __init__(self) -> None:
        self.hass = make_hass()
        self.hass.async_create_background_task = MagicMock(side_effect=self._background)
        self.t = 1_000.0
        # the uplink memory, loaded and empty (a store in memory)
        self.store = MemoryStore()
        self.hass.data[fe.DATA_FOLLOW_STORE] = fe._UplinkMemory(self.store, loaded=True)
        self.controller = fe.FollowController(self.hass, now=lambda: self.t)
        self.hass.data[DATA_FOLLOW_CONTROLLER] = self.controller
        self.writes: list[tuple[str, str, bool]] = []
        self.guarded: list[tuple[str, Any, str, Any]] = []
        self.busy: set[str] = set()
        self.fail: dict[str, Any] = {}
        self.coords: dict[str, FakeCoordinator] = {}
        self.apis: dict[str, Any] = {}
        self.issues: dict[str, dict[str, str]] = {}
        self.pauses: list[float] = []

    def _background(self, coro: Any, name: str, eager_start: bool = True) -> Any:
        task = asyncio.get_running_loop().create_task(coro, name=name)
        self.hass.tasks.append(task)
        return task

    def router(
        self,
        entry_id: str,
        *radios: dict,
        options: dict[str, Any] | None = None,
        online: bool = True,
        sta: tuple[dict, ...] = (),
        register: bool = True,
    ) -> FakeCoordinator:
        entry = FakeEntry(entry_id, title=f"T-{entry_id}", options=options)
        self.hass.entries.append(entry)
        coord = FakeCoordinator(poll_data(*radios, sta=sta))
        coord.last_update_success = online
        coord.async_request_refresh = AsyncMock()
        api = MagicMock()
        api.set_wifi_state = AsyncMock(side_effect=partial(self._write, entry_id))
        self.coords[entry_id], self.apis[entry_id] = coord, api
        if register:
            self.controller.register(entry, api, coord)
        return coord

    async def _write(self, entry_id: str, section: str, enabled: bool) -> bool:
        self.writes.append((entry_id, section, enabled))
        behaviour = self.fail.get(entry_id)
        if behaviour is not None:
            result = behaviour()
            if asyncio.iscoroutine(result):
                result = await result
            if result is not True:
                return result
        for r in self.coords[entry_id].data.wifi_radios:
            if r["uci_section"] == section:
                r["enabled"] = enabled
        return True

    def entry(self, entry_id: str) -> FakeEntry:
        return next(e for e in self.hass.entries if e.entry_id == entry_id)

    def switch(self, entry_id: str, ssid: str, band: str, enabled: bool, ctx=USER):
        """What the Wi-Fi switch does after a successful write of its own."""
        coord = self.coords[entry_id]
        for r in coord.data.wifi_radios:
            if r["ssid"] == ssid and r["band"] == band:
                r["enabled"] = enabled
        fe.async_after_manual_switch(self.hass, entry_id, ssid, band, enabled, ctx)

    def set_state(self, entry_id: str, ssid: str, band: str, enabled: bool) -> None:
        for r in self.coords[entry_id].data.wifi_radios:
            if r["ssid"] == ssid and r["band"] == band:
                r["enabled"] = enabled

    def result(self, master: str, follower: str, ssid: str, band: str) -> Any:
        return self.controller._results.get((master, follower, ssid, band))


@contextlib.contextmanager
def fleet_world() -> Iterator[Fleet]:
    """A fleet with the guard, the issues and the pause patched (shared)."""
    world = Fleet()

    @contextlib.asynccontextmanager
    async def guard(hass, entry_id, action, target, context=None):
        world.guarded.append((entry_id, action, target, context))
        if entry_id in world.busy:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key=hg.TRANSLATION_REPAIR_RUNNING,
            )
        async with hg.async_manual_action(
            hass, entry_id, action, target, context
        ) as outcome:
            yield outcome

    def raise_issue(hass, issue_id, key, severity, placeholders):
        world.issues[issue_id] = dict(placeholders)

    def clear_issue(hass, issue_id):
        world.issues.pop(issue_id, None)

    async def pause(seconds: float) -> None:
        world.pauses.append(seconds)

    with (
        patch.object(fe, "async_manual_action", guard),
        patch.object(fe, "async_raise_issue", raise_issue),
        patch.object(fe, "async_clear_issue", clear_issue),
        patch.object(fe, "_async_pause", pause),
    ):
        yield world


@pytest.fixture
def fleet() -> Iterator[Fleet]:
    with fleet_world() as world:
        yield world


GW_GAST = radio("g24", "Gast", "2.4g")


# --- feature off ---------------------------------------------------------------------


async def test_without_master_options_nothing_happens(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, radio("h", "Home", "5g"))
    fleet.router("ap1", radio("a", "Gast", "2.4g"))
    fleet.switch("gw", "Gast", "2.4g", False)
    fleet.coords["gw"].poll()
    fleet.coords["ap1"].poll()
    await drain(fleet.hass)
    assert fleet.writes == [] and fleet.guarded == []
    assert fleet.hass.async_create_background_task.call_count == 0
    assert fleet.controller.attributes("gw", "Gast", "2.4g", False) == {}
    assert fleet.controller.attributes("ap1", "Gast", "2.4g", True) == {}
    assert fleet.issues == {}
    # the listeners read coordinator data only: no api call at all
    assert all(api.mock_calls == [] for api in fleet.apis.values())


async def test_a_master_option_that_is_not_true_stays_off(fleet: Fleet) -> None:
    opts = master_opts("ap1")
    opts[OPTION_FOLLOW_MASTER_ENABLED] = "yes"
    fleet.router("gw", GW_GAST, options=opts)
    fleet.router("ap1", radio("a", "Gast", "2.4g"))
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    assert fleet.writes == []


# --- pass-on -----------------------------------------------------------------------------


async def test_pass_on_with_mixed_results(fleet: Fleet, monkeypatch) -> None:
    monkeypatch.setattr(fe, "FOLLOW_FOLLOWER_TIMEOUT_S", 0.01)
    followers = ("ok", "off", "none", "busy", "boom", "slow", "iwinfo", "same")
    fleet.router("gw", GW_GAST, options=master_opts(*followers))
    fleet.router("ok", radio("a24", "Gast", "2.4g"), radio("a5", "Gast", "5g"))
    fleet.router("off", radio("b", "Gast", "2.4g"), online=False)
    fleet.router("none", radio("c", "Home", "2.4g"))
    fleet.router("busy", radio("d", "Gast", "2.4g"))
    fleet.router("boom", radio("e", "Gast", "2.4g"))
    fleet.router("slow", radio("f", "Gast", "2.4g"))
    fleet.router("iwinfo", radio("", "Gast", "2.4g"))
    fleet.router("same", radio("h", "Gast", "2.4g", enabled=False))
    fleet.busy.add("busy")

    def boom() -> Any:
        raise RuntimeError("rpcd gone")

    fleet.fail["boom"] = boom
    fleet.fail["slow"] = lambda: asyncio.sleep(1)

    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)

    results = {f: fleet.result("gw", f, "Gast", "2.4g") for f in followers}
    assert results == {
        "ok": R.OK,
        "off": R.OFFLINE,
        "none": R.NOT_PRESENT,
        "busy": R.REFUSED_BUSY,
        "boom": R.FAILED,
        "slow": R.FAILED,
        "iwinfo": R.NOT_SWITCHABLE,
        "same": R.UNCHANGED,
    }
    # guest on 2.4 GHz only at the master: both bands of "ok" follow (F10)
    assert fleet.writes == [
        ("ok", "a24", False),
        ("ok", "a5", False),
        ("boom", "e", False),
        ("slow", "f", False),
    ]
    # every write ran through the guard with the user's context (AK8)
    assert fleet.guarded == [
        ("ok", hg.ManualAction.WIFI_DISABLE, hg.TARGET_WIFI, USER),
        ("ok", hg.ManualAction.WIFI_DISABLE, hg.TARGET_WIFI, USER),
        ("busy", hg.ManualAction.WIFI_DISABLE, hg.TARGET_WIFI, USER),
        ("boom", hg.ManualAction.WIFI_DISABLE, hg.TARGET_WIFI, USER),
        ("slow", hg.ManualAction.WIFI_DISABLE, hg.TARGET_WIFI, USER),
    ]
    fleet.coords["ok"].async_request_refresh.assert_awaited_once()
    assert fleet.coords["boom"].async_request_refresh.await_count == 0
    # offline, busy, failed (twice) and not switchable keep the issue open
    assert fleet.issues == {
        "follow_out_of_sync_gw": {
            "master": "T-gw",
            "followers": "T-boom, T-busy, T-iwinfo, T-off, T-slow",
            "count": "5",
        }
    }
    # owed: offline, busy, failed - not the not-switchable one
    assert {k[1] for k in fleet.controller._pending} == {"off", "busy", "boom", "slow"}


async def test_a_network_that_does_not_follow_is_not_passed_on(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, radio("h", "Home", "5g"), options=master_opts("ap"))
    fleet.router("ap", radio("a", "Home", "5g"))
    fleet.switch("gw", "Home", "5g", False)
    await drain(fleet.hass)
    assert fleet.writes == []


async def test_band_exact_where_the_master_has_the_band(fleet: Fleet) -> None:
    fleet.router(
        "gw",
        radio("h24", "Home", "2.4g"),
        radio("h5", "Home", "5g"),
        options=master_opts("ap", networks=("Home",)),
    )
    fleet.router("ap", radio("a24", "Home", "2.4g"), radio("a5", "Home", "5g"))
    fleet.switch("gw", "Home", "5g", False)
    await drain(fleet.hass)
    assert fleet.writes == [("ap", "a5", False)]


async def test_followers_one_after_the_other_with_a_pause(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("a", "b", "c", "d"))
    fleet.router("a", radio("a", "Gast", "2.4g"))
    fleet.router("b", radio("b", "Home", "2.4g"))  # nothing to write: no pause
    fleet.router("c", radio("c", "Gast", "2.4g"))
    fleet.router("d", radio("d", "Gast", "2.4g"))
    seen: list[Any] = []
    original = fleet._write

    async def write(entry_id: str, section: str, enabled: bool) -> bool:
        seen.append(("write", entry_id, len(fleet.pauses)))
        return await original(entry_id, section, enabled)

    for name in ("a", "c", "d"):
        fleet.apis[name].set_wifi_state.side_effect = partial(write, name)
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    # no pause before the first write, one before each later router (F8)
    assert seen == [("write", "a", 0), ("write", "c", 1), ("write", "d", 2)]
    assert fleet.pauses == [fe.FOLLOW_STEP_PAUSE_S] * 2 == [5.0, 5.0]


async def test_the_pause_also_holds_between_two_commands(fleet: Fleet) -> None:
    # review finding 6: F8 counts from the master's last follower write
    fleet.router(
        "gw",
        GW_GAST,
        radio("h", "Home", "5g"),
        options=master_opts("a", networks=("Gast", "Home")),
    )
    fleet.router("a", radio("a", "Gast", "2.4g"), radio("ah", "Home", "5g"))
    fleet.switch("gw", "Gast", "2.4g", False)
    fleet.switch("gw", "Home", "5g", False)  # right after: a second command
    await drain(fleet.hass)
    assert fleet.writes == [("a", "a", False), ("a", "ah", False)]
    assert fleet.pauses == [5.0]
    fleet.t += 2  # only the rest of the pause
    fleet.switch("gw", "Gast", "2.4g", True)
    await drain(fleet.hass)
    fleet.t += 10  # long enough ago: no pause
    fleet.switch("gw", "Home", "5g", True)
    await drain(fleet.hass)
    assert fleet.pauses == [5.0, 3.0]
    assert len(fleet.writes) == 4


async def test_last_command_wins(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("a", "b"))
    fleet.router("a", radio("a", "Gast", "2.4g"))
    fleet.router("b", radio("b", "Gast", "2.4g"))
    entered, release = asyncio.Event(), asyncio.Event()

    async def held() -> bool:
        entered.set()
        await release.wait()
        return True

    fleet.fail["a"] = held
    fleet.switch("gw", "Gast", "2.4g", False)
    await entered.wait()
    fleet.fail.pop("a")
    fleet.switch("gw", "Gast", "2.4g", True)  # while "a" is being written
    release.set()
    await drain(fleet.hass)
    # "b" never got the old "off"; "a" ends up on like the master
    assert fleet.writes == [("a", "a", False), ("a", "a", True)]
    assert fleet.coords["b"].data.wifi_radios[0]["enabled"] is True
    assert fleet.result("gw", "b", "Gast", "2.4g") is R.UNCHANGED


async def test_an_uplink_ssid_never_follows(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("apc"))
    fleet.router(
        "apc", radio("a", "Gast", "2.4g"), sta=({"ifname": "up", "ssid": "Gast"},)
    )
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    assert fleet.writes == []
    assert fleet.controller.attributes("gw", "Gast", "2.4g", False) == {}


async def test_a_follower_that_is_a_master_itself_is_skipped(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("m2", "ap"))
    fleet.router("m2", radio("m", "Gast", "2.4g"), options=master_opts("ap3"))
    fleet.router("ap", radio("a", "Gast", "2.4g"))
    fleet.router("ap3", radio("c", "Gast", "2.4g"))
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    # no chain: m2 is a master, not switched by gw, and ap3 is m2's
    assert fleet.writes == [("ap", "a", False)]


async def test_a_follower_write_never_reaches_the_switch_hook(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap"))
    fleet.router("ap", radio("a", "Gast", "2.4g"))
    calls: list[tuple] = []
    original = fe.async_after_manual_switch

    def spy(*args: Any, **kwargs: Any) -> None:
        calls.append(args[1:3])
        original(*args, **kwargs)

    with patch.object(fe, "async_after_manual_switch", spy):
        spy(fleet.hass, "gw", "Gast", "2.4g", False, USER)
        await drain(fleet.hass)
    assert fleet.writes == [("ap", "a", False)]
    assert calls == [("gw", "Gast")]  # only the master's own switch


# --- through the real switch entity ------------------------------------------------------


def _entity(fleet: Fleet, entry_id: str, section: str, result: Any) -> Any:
    coord = fleet.coords[entry_id]
    api = MagicMock()
    api.set_wifi_state = AsyncMock(side_effect=result)
    radio_ = next(r for r in coord.data.wifi_radios if r["uci_section"] == section)
    entity = OpenWrtWifiSwitchEntity(coord, api, fleet.entry(entry_id), radio_)
    entity.hass = fleet.hass
    entity._context = USER
    return entity


@pytest.mark.parametrize(
    ("result", "passed_on"),
    [(True, True), (False, False), (RuntimeError("down"), False)],
)
async def test_only_a_successful_master_write_is_passed_on(
    fleet: Fleet, result: Any, passed_on: bool
) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap"))
    fleet.router("ap", radio("a", "Gast", "2.4g"))
    master = _entity(
        fleet,
        "gw",
        "g24",
        result if isinstance(result, Exception) else [result],
    )
    if result is not True:
        error = HomeAssistantError if result is False else RuntimeError
        with pytest.raises(error):
            await master.async_turn_off()
    else:
        await master.async_turn_off()
    await drain(fleet.hass)
    # the master switch made exactly its own call, as in 1.54.0
    master._api.set_wifi_state.assert_awaited_once_with("g24", enabled=False)
    assert fleet.writes == ([("ap", "a", False)] if passed_on else [])


async def test_the_switch_attributes_carry_the_follow_status(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap", "gone"))
    fleet.router("ap", radio("a", "Gast", "2.4g"), radio("h", "Home", "5g"))
    fleet.router("gone", radio("x", "Gast", "2.4g"), online=False)
    master = _entity(fleet, "gw", "g24", [True])
    follower = _entity(fleet, "ap", "a", [True])
    other = _entity(fleet, "ap", "h", [True])
    base = {"ssid", "band", "ifname", "uci_section", "is_guest", "mode"}
    assert master.extra_state_attributes["follow"] == {
        "T-ap": "in_sync",
        "T-gone": "offline",
    }
    assert follower.extra_state_attributes["follows"] == "T-gw"
    assert set(other.extra_state_attributes) == base | {"connected_clients", "clients"}
    # recorded like the other attributes (only "clients" is left out)
    assert OpenWrtWifiSwitchEntity._unrecorded_attributes == {"clients"}
    fleet.set_state("ap", "Gast", "2.4g", False)  # switched by hand (F5)
    assert master.extra_state_attributes["follow"]["T-ap"] == "differs"


# --- polls: dedup, base, router-side edge ------------------------------------------------


async def test_the_poll_after_the_own_command_passes_nothing_on(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap"))
    fleet.router("ap", radio("a", "Gast", "2.4g"))
    fleet.coords["gw"].poll()  # base
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    fleet.coords["gw"].poll()  # sees "off": our own command
    await drain(fleet.hass)
    fleet.coords["gw"].poll()
    await drain(fleet.hass)
    assert fleet.writes == [("ap", "a", False)]
    assert len(fleet.guarded) == 1


async def test_a_poll_that_read_before_the_own_command_is_no_edge(
    fleet: Fleet,
) -> None:
    """A poll in flight during the master write may still show the old state:
    that is not a change on the router (it would pass the old state on)."""
    fleet.router("gw", GW_GAST, options=master_opts("ap"))
    fleet.router("ap", radio("a", "Gast", "2.4g"))
    fleet.coords["gw"].poll()  # base: on
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    fleet.set_state("gw", "Gast", "2.4g", True)  # stale answer
    fleet.coords["gw"].poll()
    fleet.set_state("gw", "Gast", "2.4g", False)  # the write shows
    fleet.coords["gw"].poll()
    await drain(fleet.hass)
    assert fleet.writes == [("ap", "a", False)]
    # confirmed: a later change on the router is an edge again
    fleet.set_state("gw", "Gast", "2.4g", True)
    fleet.coords["gw"].poll()
    await drain(fleet.hass)
    assert fleet.writes == [("ap", "a", False), ("ap", "a", True)]


async def test_a_router_change_inside_the_window_is_passed_on_after_it(
    fleet: Fleet,
) -> None:
    # review finding 5: switched back on the router within the 300 s window
    fleet.router("gw", GW_GAST, options=master_opts("ap"))
    fleet.router("ap", radio("a", "Gast", "2.4g"))
    fleet.coords["gw"].poll()
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    fleet.set_state("gw", "Gast", "2.4g", True)  # on again, on the router
    fleet.t += 60
    fleet.coords["gw"].poll()  # inside the window: could be a stale answer
    await drain(fleet.hass)
    assert fleet.writes == [("ap", "a", False)]
    fleet.t += fe.FOLLOW_CONFIRM_WINDOW_S
    fleet.coords["gw"].poll()  # after it and still on: an edge
    fleet.coords["gw"].poll()
    await drain(fleet.hass)
    # passed on once, no flapping
    assert fleet.writes == [("ap", "a", False), ("ap", "a", True)]
    assert fleet.controller._expect == {}
    assert fleet.coords["ap"].data.wifi_radios[0]["enabled"] is True


async def test_the_first_poll_after_a_start_only_sets_the_base(fleet: Fleet) -> None:
    fleet.router("ap", radio("a", "Gast", "2.4g"))
    fleet.router("gw", radio("g24", "Gast", "2.4g", False), options=master_opts("ap"))
    fleet.coords["gw"].poll()
    fleet.coords["gw"].poll()
    await drain(fleet.hass)
    assert fleet.writes == []  # a fresh controller never pushes old state


async def test_a_change_on_the_master_router_is_passed_on(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap"))
    fleet.router("ap", radio("a", "Gast", "2.4g"))
    fleet.coords["gw"].poll()
    fleet.set_state("gw", "Gast", "2.4g", False)  # LuCI, a schedule on the router
    fleet.coords["gw"].poll()
    await drain(fleet.hass)
    assert fleet.writes == [("ap", "a", False)]
    # audit without a user (the router changed it, not someone in HA)
    assert fleet.guarded[0][3] is None
    fleet.coords["gw"].poll()
    await drain(fleet.hass)
    assert len(fleet.writes) == 1


async def test_a_failed_master_poll_is_no_edge(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap"))
    fleet.router("ap", radio("a", "Gast", "2.4g"))
    fleet.coords["gw"].poll()
    fleet.set_state("gw", "Gast", "2.4g", False)
    fleet.coords["gw"].poll(success=False)
    await drain(fleet.hass)
    assert fleet.writes == []
    fleet.coords["gw"].poll()  # the change shows after the outage: passed on
    await drain(fleet.hass)
    assert fleet.writes == [("ap", "a", False)]


async def test_a_network_chosen_later_starts_with_its_base(fleet: Fleet) -> None:
    coord = fleet.router(
        "gw", GW_GAST, radio("h", "Home", "5g"), options=master_opts("ap")
    )
    fleet.router("ap", radio("a", "Home", "5g"))
    coord.poll()
    fleet.set_state("gw", "Home", "5g", False)
    coord.poll()  # Home does not follow yet
    fleet.entry("gw").options = master_opts("ap", networks=("Gast", "Home"))
    coord.poll()  # base for Home
    await drain(fleet.hass)
    assert fleet.writes == []


# --- catch-up ----------------------------------------------------------------------------


async def test_a_follower_that_returns_is_caught_up(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap"))
    fleet.router("ap", radio("a", "Gast", "2.4g"), online=False)
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    assert fleet.result("gw", "ap", "Gast", "2.4g") is R.OFFLINE
    assert "follow_out_of_sync_gw" in fleet.issues
    fleet.coords["ap"].poll(success=False)
    await drain(fleet.hass)
    assert fleet.writes == []
    fleet.t += 3600
    fleet.coords["ap"].poll()
    await drain(fleet.hass)
    assert fleet.writes == [("ap", "a", False)]
    assert fleet.result("gw", "ap", "Gast", "2.4g") is R.OK
    assert fleet.controller._pending == {}
    assert fleet.issues == {}  # cleared by itself (F4)
    fleet.coords["ap"].poll()
    await drain(fleet.hass)
    assert len(fleet.writes) == 1  # once


async def test_a_reloaded_follower_is_caught_up_when_it_registers(
    fleet: Fleet,
) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap"))
    fleet.router("ap", radio("a", "Gast", "2.4g"), register=False)
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    assert fleet.result("gw", "ap", "Gast", "2.4g") is R.OFFLINE
    fleet.controller.register(fleet.entry("ap"), fleet.apis["ap"], fleet.coords["ap"])
    await drain(fleet.hass)
    assert fleet.writes == [("ap", "a", False)]


async def test_a_manual_follower_switch_drops_the_catch_up(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap"))
    fleet.router("ap", radio("a", "Gast", "2.4g"), online=False)
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    fleet.coords["ap"].last_update_success = True
    fleet.switch("ap", "Gast", "2.4g", True)  # the owner wants guest on here (F5)
    fleet.coords["ap"].poll()
    await drain(fleet.hass)
    assert fleet.writes == []
    assert fleet.controller._pending == {}


async def test_an_old_catch_up_expires(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap"))
    fleet.router("ap", radio("a", "Gast", "2.4g"), online=False)
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    fleet.t += FOLLOW_CATCH_UP_MAX_AGE_S + 1
    fleet.coords["ap"].poll()
    await drain(fleet.hass)
    assert fleet.writes == []
    assert fleet.controller._pending == {}
    assert fleet.result("gw", "ap", "Gast", "2.4g") is None
    assert fleet.issues == {}
    # the attribute now says what the poll shows
    assert fleet.controller.attributes("gw", "Gast", "2.4g", False) == {
        "follow": {"T-ap": "differs"}
    }


async def test_catch_up_off_reports_but_does_not_catch_up(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap", catch_up=False))
    fleet.router("ap", radio("a", "Gast", "2.4g"), online=False)
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    fleet.coords["ap"].poll()
    await drain(fleet.hass)
    assert fleet.writes == []
    assert "follow_out_of_sync_gw" in fleet.issues


async def test_a_failed_write_is_retried_once(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap"))
    fleet.router("ap", radio("a", "Gast", "2.4g"))
    fleet.fail["ap"] = lambda: False  # the router did not accept it
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    fleet.coords["ap"].poll()
    await drain(fleet.hass)
    fleet.coords["ap"].poll()
    await drain(fleet.hass)
    assert fleet.writes == [("ap", "a", False)] * 2
    assert fleet.result("gw", "ap", "Gast", "2.4g") is R.FAILED
    assert fleet.controller._pending == {}
    # still on while the master is off: the issue stays over further polls
    fleet.coords["ap"].poll()
    await drain(fleet.hass)
    assert "follow_out_of_sync_gw" in fleet.issues
    assert fleet.controller.attributes("gw", "Gast", "2.4g", False) == {
        "follow": {"T-ap": "failed"}
    }
    # switched off by hand: the next follower poll clears issue and attribute
    fleet.set_state("ap", "Gast", "2.4g", False)
    fleet.coords["ap"].poll()
    await drain(fleet.hass)
    assert fleet.result("gw", "ap", "Gast", "2.4g") is None
    assert fleet.issues == {}
    assert fleet.controller.attributes("gw", "Gast", "2.4g", False) == {
        "follow": {"T-ap": "in_sync"}
    }
    assert fleet.writes == [("ap", "a", False)] * 2  # nothing written for it


async def test_an_offline_result_goes_only_once_the_follower_answers(
    fleet: Fleet,
) -> None:
    # review finding 3: an offline result is reassessed by the next good poll
    fleet.router("gw", GW_GAST, options=master_opts("ap", catch_up=False))
    fleet.router("ap", radio("a", "Gast", "2.4g"), online=False)
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    assert fleet.result("gw", "ap", "Gast", "2.4g") is R.OFFLINE
    fleet.coords["ap"].poll(success=False)  # still offline: nothing changes
    await drain(fleet.hass)
    assert fleet.result("gw", "ap", "Gast", "2.4g") is R.OFFLINE
    assert "follow_out_of_sync_gw" in fleet.issues
    # back, but still on: now it simply differs (no catch-up chosen)
    fleet.coords["ap"].poll()
    await drain(fleet.hass)
    assert fleet.result("gw", "ap", "Gast", "2.4g") is R.OFFLINE
    # back and off (switched by hand): the result and the issue go
    fleet.set_state("ap", "Gast", "2.4g", False)
    fleet.coords["ap"].poll()
    await drain(fleet.hass)
    assert fleet.result("gw", "ap", "Gast", "2.4g") is None
    assert fleet.issues == {}
    assert fleet.writes == []


async def test_a_follower_whose_network_is_gone_drops_its_result(
    fleet: Fleet,
) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap", catch_up=False))
    fleet.router("ap", radio("a", "Gast", "2.4g"))
    fleet.fail["ap"] = lambda: False
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    assert "follow_out_of_sync_gw" in fleet.issues
    fleet.coords["ap"].data.wifi_radios = [radio("b", "Home", "5g")]
    fleet.coords["ap"].poll()
    await drain(fleet.hass)
    assert fleet.result("gw", "ap", "Gast", "2.4g") is None
    assert fleet.issues == {}


async def test_a_busy_follower_stays_owed_until_the_lock_is_gone(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap"))
    fleet.router("ap", radio("a", "Gast", "2.4g"))
    fleet.busy.add("ap")
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    fleet.coords["ap"].poll()
    await drain(fleet.hass)
    assert fleet.result("gw", "ap", "Gast", "2.4g") is R.REFUSED_BUSY
    assert len(fleet.controller._pending) == 1
    fleet.busy.clear()
    fleet.coords["ap"].poll()
    await drain(fleet.hass)
    assert fleet.writes == [("ap", "a", False)]
    assert fleet.issues == {}


# --- issue, unload, align ----------------------------------------------------------------


async def test_feature_off_clears_the_issue(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap"))
    fleet.router("ap", radio("a", "Gast", "2.4g"), online=False)
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    assert fleet.issues
    fleet.entry("gw").options = {}
    fleet.coords["gw"].poll()
    assert fleet.issues == {}


async def test_unregister_stops_the_master_and_clears_its_issue(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap"))
    coord = fleet.router("ap", radio("a", "Gast", "2.4g"), online=False)
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)
    assert coord.listener_count == 1
    fe.async_release_follow(fleet.hass, "ap")
    assert coord.listener_count == 0
    fe.async_release_follow(fleet.hass, "gw")
    assert fleet.issues == {}
    assert DATA_FOLLOW_CONTROLLER not in fleet.hass.data  # last router gone


async def test_unload_cancels_a_running_pass_on(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("a", "b"))
    fleet.router("a", radio("a", "Gast", "2.4g"))
    fleet.router("b", radio("b", "Gast", "2.4g"))
    entered = asyncio.Event()

    async def hang() -> bool:
        entered.set()
        await asyncio.Event().wait()
        return True

    fleet.fail["a"] = hang
    fleet.switch("gw", "Gast", "2.4g", False)
    await entered.wait()
    fe.async_release_follow(fleet.hass, "gw")
    with contextlib.suppress(asyncio.CancelledError):
        await drain(fleet.hass)
    assert [w[0] for w in fleet.writes] == ["a"]


async def test_a_master_reload_mid_chain_leaves_the_rest_owed(fleet: Fleet) -> None:
    # review finding 4 (chosen: hand over to the catch-up, F3 age limit)
    fleet.router(
        "gw",
        GW_GAST,
        radio("h", "Home", "5g"),
        options=master_opts("a", "b", networks=("Gast", "Home")),
    )
    fleet.router("a", radio("a", "Gast", "2.4g"), radio("ah", "Home", "5g"))
    fleet.router("b", radio("b", "Gast", "2.4g"), radio("bh", "Home", "5g"))
    entered = asyncio.Event()

    async def hang() -> bool:
        entered.set()
        await asyncio.Event().wait()
        return True

    fleet.fail["a"] = hang
    fleet.switch("gw", "Gast", "2.4g", False)
    await entered.wait()
    fleet.switch("gw", "Home", "5g", False)  # queued behind the running one
    gw = fleet.entry("gw")
    fe.async_release_follow(fleet.hass, "gw")  # options saved: reload
    with contextlib.suppress(asyncio.CancelledError):
        await drain(fleet.hass)
    assert sorted(fleet.controller._pending) == [
        ("gw", "a", "Gast", "2.4g"),
        ("gw", "a", "Home", "5g"),
        ("gw", "b", "Gast", "2.4g"),
        ("gw", "b", "Home", "5g"),
    ]
    assert all(p.context is USER for p in fleet.controller._pending.values())
    # the master is back; each follower catches up on its next poll
    fleet.fail.pop("a")
    fleet.controller.register(gw, fleet.apis["gw"], fleet.coords["gw"])
    fleet.coords["a"].poll()
    fleet.coords["b"].poll()
    await drain(fleet.hass)
    assert sorted(fleet.writes) == [
        ("a", "a", False),  # the hung write, cancelled
        ("a", "a", False),
        ("a", "ah", False),
        ("b", "b", False),
        ("b", "bh", False),
    ]
    assert fleet.controller._pending == {}


async def test_a_master_reload_without_catch_up_logs_what_is_lost(
    fleet: Fleet, caplog: pytest.LogCaptureFixture
) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("a", "b", catch_up=False))
    fleet.router("a", radio("a", "Gast", "2.4g"))
    fleet.router("b", radio("b", "Gast", "2.4g"))
    entered = asyncio.Event()

    async def hang() -> bool:
        entered.set()
        await asyncio.Event().wait()
        return True

    fleet.fail["a"] = hang
    fleet.switch("gw", "Gast", "2.4g", False)
    await entered.wait()
    fe.async_release_follow(fleet.hass, "gw")
    with contextlib.suppress(asyncio.CancelledError):
        await drain(fleet.hass)
    assert fleet.controller._pending == {}
    assert "2 follower write(s) are not applied" in caplog.text


async def test_align_now_passes_the_current_state_on(fleet: Fleet) -> None:
    fleet.router(
        "gw",
        radio("g24", "Gast", "2.4g", False),
        radio("g5", "Gast", "5g", True),
        options=master_opts("ap"),
    )
    fleet.router("ap", radio("a24", "Gast", "2.4g"), radio("a5", "Gast", "5g", False))
    assert fleet.controller.align_now("gw", USER) == 2
    await drain(fleet.hass)
    assert fleet.writes == [("ap", "a24", False), ("ap", "a5", True)]
    assert fleet.controller.align_now("ap") == 0  # not a master


async def test_setup_registers_and_unload_releases(fleet: Fleet) -> None:
    hass = make_hass()
    entry = FakeEntry("gw", options={})
    coord = FakeCoordinator(poll_data(GW_GAST))
    entry.runtime_data = SimpleNamespace(api=MagicMock(), coordinator=coord)
    fe.async_setup_follow(hass, entry)
    controller = hass.data[DATA_FOLLOW_CONTROLLER]
    assert isinstance(controller, fe.FollowController)
    assert coord.listener_count == 1
    await entry.run_on_unload()
    assert coord.listener_count == 0
    assert DATA_FOLLOW_CONTROLLER not in hass.data
    # an entry without runtime data (a failed setup) is not registered
    fe.async_setup_follow(hass, FakeEntry("x"))
    assert DATA_FOLLOW_CONTROLLER not in hass.data


async def test_the_hooks_never_raise(fleet: Fleet) -> None:
    fleet.router("gw", GW_GAST, options=master_opts("ap"))
    with patch.object(
        fe.FollowController, "groups", MagicMock(side_effect=RuntimeError)
    ):
        fe.async_after_manual_switch(fleet.hass, "gw", "Gast", "2.4g", False, None)
        assert fe.follow_attributes(fleet.hass, "gw", "Gast", "2.4g", True) == {}
        fleet.coords["gw"].poll()
    assert fe.follow_attributes(None, "gw", "Gast", "2.4g", True) == {}
    fe.async_after_manual_switch(None, "gw", "Gast", "2.4g", False, None)


async def test_the_wrapper_never_fails_a_router_setup() -> None:
    import custom_components.openwrt_router as integration

    hass = make_hass()
    entry = FakeEntry("gw")
    with (
        patch.object(
            integration, "_async_setup_entry_heal", AsyncMock(return_value=True)
        ),
        patch.object(fe, "async_setup_follow", MagicMock(side_effect=RuntimeError)),
    ):
        assert await integration.async_setup_entry(hass, entry) is True
    with (
        patch.object(
            integration, "_async_setup_entry_heal", AsyncMock(return_value=False)
        ),
        patch.object(fe, "async_setup_follow", MagicMock()) as setup,
    ):
        assert await integration.async_setup_entry(hass, entry) is False
        setup.assert_not_called()
