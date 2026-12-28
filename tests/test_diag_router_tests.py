"""Tests from the router itself (``router_tests``): parser, rules, run time.

Simulated routers only. The ping outputs are what BusyBox on OpenWrt 25.12
prints (checked on a virtual machine), with documentation addresses.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from core_testkit import make_hass
from test_diag_runtime import (  # noqa: F401 - disk is a fixture
    ADMIN,
    RID1,
    T0,
    Clock,
    disk,
    dump,
    make_diag,
    poll,
    wan_status,
)

from custom_components.openwrt_router import api as api_module
from custom_components.openwrt_router import diag_router_tests as rt
from custom_components.openwrt_router.api import (
    DiagRouterPing,
    OpenWrtAPI,
    OpenWrtAuthError,
    OpenWrtMethodNotFoundError,
    OpenWrtTimeoutError,
    async_diag_router_ping,
    diag_interface_facts,
    diag_ping_address,
    parse_router_ping,
)
from custom_components.openwrt_router.core_errors import ConfigApiError
from custom_components.openwrt_router.diag_runtime import (
    DiagSettingsError,
    default_settings,
    merge_settings,
)
from custom_components.openwrt_router.diag_stats import LatencySummary

HOP = "192.0.2.1"
GOOD = f"""PING {HOP} ({HOP}): 56 data bytes
64 bytes from {HOP}: seq=0 ttl=255 time=1.717 ms
64 bytes from {HOP}: seq=1 ttl=255 time=0.583 ms
64 bytes from {HOP}: seq=2 ttl=255 time=0.700 ms

--- {HOP} ping statistics ---
3 packets transmitted, 3 packets received, 0% packet loss
round-trip min/avg/max = 0.583/1.000/1.717 ms
"""
SILENT = f"""PING {HOP} ({HOP}): 56 data bytes

--- {HOP} ping statistics ---
3 packets transmitted, 0 packets received, 100% packet loss
"""
OK = DiagRouterPing(sent=3, rtts_ms=(1.0, 2.0, 3.0))
LOST = DiagRouterPing(sent=3)


# --- parser and API call -------------------------------------------------------------


def test_parser_reads_replies_and_loss() -> None:
    assert parse_router_ping(GOOD) == DiagRouterPing(3, (1.717, 0.583, 0.7))
    assert parse_router_ping(SILENT) == DiagRouterPing(3, ())
    one = GOOD.replace(f"64 bytes from {HOP}: seq=1 ttl=255 time=0.583 ms\n", "")
    one = one.replace("3 packets received", "2 packets received")
    assert parse_router_ping(one) == DiagRouterPing(3, (1.717, 0.7))
    # iputils writes icmp_seq and no word "packets" before "received"
    other = GOOD.replace(" seq=", " icmp_seq=").replace(
        "3 packets received", "3 received"
    )
    assert parse_router_ping(other).rtts_ms == (1.717, 0.583, 0.7)


def test_a_duplicate_reply_counts_once() -> None:
    double = GOOD.replace(
        "\n\n---", f"\n64 bytes from {HOP}: seq=2 ttl=255 time=9.0 ms (DUP!)\n\n---"
    )
    assert parse_router_ping(double).rtts_ms == (1.717, 0.583, 0.7)


@pytest.mark.parametrize(
    "text",
    [
        None,
        "",
        b"x",
        "ping: sendto: Network unreachable",
        f"PING {HOP} ({HOP}): 56 data bytes\n",  # nothing was sent
        "0 packets transmitted, 0 packets received\n",
        "3 packets transmitted, 3 packets received\n",  # no readable time
        "900 packets transmitted, 0 packets received\n",
    ],
)
def test_no_usable_output_is_a_local_error_never_loss(text: Any) -> None:
    assert parse_router_ping(text) == DiagRouterPing(reason="local_error")


@pytest.mark.parametrize(
    "bad",
    [
        None,
        5,
        "",
        "0.0.0.0",
        "127.0.0.1",
        "224.0.0.1",
        "255.255.255.255",
        "2001:db8::1",
        "router.example",
        "192.0.2.1; reboot",
        "-f",
        "192.0.2.1 -c 1000",
    ],
)
async def test_only_a_plain_ipv4_unicast_address_is_ever_sent(bad: Any) -> None:
    api = SimpleNamespace(_call=AsyncMock())
    assert diag_ping_address(bad) is None
    assert (await async_diag_router_ping(api, bad)).reason == "invalid_address"
    api._call.assert_not_called()


async def test_exactly_one_fixed_call() -> None:
    api = SimpleNamespace(_call=AsyncMock(return_value={"code": 0, "stdout": GOOD}))
    result = await async_diag_router_ping(api, HOP)
    assert result.sent == 3 and result.reason is None
    api._call.assert_awaited_once_with(
        "file",
        "exec",
        {"command": "/bin/ping", "params": ["-c", "3", "-W", "1", HOP]},
    )


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (
            OpenWrtMethodNotFoundError(
                "rpcd ACL blocks file/exec//bin/ping "
                "(authenticated OK, method not permitted)"
            ),
            "no_permission",
        ),
        (OpenWrtMethodNotFoundError("ubus status 4"), "no_tool"),
        (OpenWrtTimeoutError("x"), "router_unreachable"),
        (OpenWrtAuthError("x"), "router_unreachable"),
    ],
)
async def test_errors_become_reasons(error: Exception, reason: str) -> None:
    api = SimpleNamespace(_call=AsyncMock(side_effect=error))
    assert (await async_diag_router_ping(api, HOP)).reason == reason


async def test_a_refused_ping_blocks_no_other_command() -> None:
    """rpcd denies per command: the denial must not hit ``restart rpcd``."""
    api = OpenWrtAPI("192.0.2.10", 80, "root", "", MagicMock())
    api._ensure_fresh_token = AsyncMock()
    api.login = AsyncMock()
    api._raw_call = AsyncMock(side_effect=OpenWrtAuthError("denied"))
    assert (await async_diag_router_ping(api, HOP)).reason == "no_permission"
    assert api._acl_blocked == {("file", "exec", "/bin/ping")}
    calls = api._raw_call.await_count
    assert (await async_diag_router_ping(api, HOP)).reason == "no_permission"
    assert api._raw_call.await_count == calls  # remembered, nothing sent


# --- rules ------------------------------------------------------------------------------


def coord(**kw: Any) -> Any:
    memory = kw.pop("memory", {"available": 64 * 1024 * 1024})
    data = SimpleNamespace(wan_status=wan_status(), memory=memory)
    return SimpleNamespace(
        data=data,
        last_update_success=kw.pop("success", True),
        _throttled=kw.pop("throttled", False),
    )


@pytest.mark.parametrize(
    ("kw", "settling", "reason"),
    [
        ({}, False, None),
        ({"success": False}, False, "poll_failed"),
        ({"throttled": True}, False, "router_busy"),
        ({}, True, "settling"),
        ({"memory": {"available": 7 * 1024 * 1024}}, False, "low_memory"),
        ({"memory": {"free": 12 * 1024 * 1024}}, False, None),
        ({"memory": {}}, False, "low_memory"),
        ({"memory": None}, False, "low_memory"),
    ],
)
def test_a_router_in_trouble_is_left_alone(
    kw: dict[str, Any], settling: bool, reason: str | None
) -> None:
    c = coord(**kw)
    assert rt.skip_reason(c, c.data, settling=settling) == reason


def test_no_next_hop_is_a_reason() -> None:
    c = coord()
    c.data.wan_status = {"connected": True}
    assert rt.skip_reason(c, c.data, settling=False) == "no_next_hop"


def test_link_tells_the_own_network_from_the_provider() -> None:
    assert rt.link_of(SimpleNamespace(wan_status=wan_status())) == "provider"
    ap = {**wan_status(), "default_route": False}  # an AP with a plugged WAN port
    assert rt.link_of(SimpleNamespace(wan_status=ap)) == "network"
    assert rt.link_of(SimpleNamespace(wan_status={"wan_found": False})) == "network"


def day(**kw: Any) -> LatencySummary:
    base = dict.fromkeys(LatencySummary.__dataclass_fields__)
    base.update(answered=280, lost=0, gaps=0, expected=288, coverage=0.97)
    base.update(loss_pct=0.0, mean_ms=2.0, jitter_ms=0.5, **kw)
    return SimpleNamespace(**base)  # type: ignore[return-value]


@pytest.mark.parametrize(
    ("kw", "expected"),
    [
        ({"day": day()}, "good"),
        ({"day": None}, "waiting"),
        ({"day": day(), "down": True}, "down"),
        ({"day": day(), "state": "silent"}, "silent"),
        ({"day": day(), "state": "waiting"}, "waiting"),
        ({"day": day(), "state": "skipped"}, "unknown"),
    ],
)
def test_verdicts(kw: dict[str, Any], expected: str) -> None:
    args = {"state": "measured", "link": "network", "down": False, **kw}
    assert rt.link_verdict(**args) == expected


def test_verdict_thresholds() -> None:
    def verdict(link: str = "network", **kw: Any) -> str:
        summary = day()
        for name, value in kw.items():
            setattr(summary, name, value)
        return rt.link_verdict(state="measured", link=link, down=False, day=summary)

    assert verdict(loss_pct=5.0, lost=2) == "good"  # one bad moment is no fault
    assert verdict(loss_pct=5.0, lost=15) == "lossy"
    assert verdict(mean_ms=40.0) == "slow"
    assert verdict("provider", mean_ms=40.0) == "good"
    assert verdict("provider", mean_ms=120.0) == "slow"
    assert verdict(jitter_ms=35.0) == "slow"


def test_settings_are_off_and_bounded() -> None:
    settings = default_settings()
    assert settings["router_tests"] is False
    assert settings["router_test_interval_s"] == 900
    for bad in (
        {"router_tests": "yes"},
        {"router_test_interval_s": 299},
        {"router_test_interval_s": 90_000},
        {"router_test_interval_s": True},
    ):
        with pytest.raises(DiagSettingsError):
            merge_settings(settings, bad)


# --- run time ----------------------------------------------------------------------------


def ap_status(gw: str = HOP) -> dict[str, Any]:
    """An access point: no WAN, default route over the LAN."""
    lan = dump(gw=gw)[0] | {"route": [{"target": "0.0.0.0", "mask": 0, "nexthop": gw}]}
    return {
        "connected": False,
        "interface": "",
        "wan_found": False,
        "diag_facts": diag_interface_facts([lan], None),
    }


class Bench:
    """One access point ``r1`` with a scripted ping."""

    def __init__(self, diag: Any, clock: Clock) -> None:
        self.diag, self.clock = diag, clock
        self.answers: list[DiagRouterPing] = []
        self.default = OK
        self.calls: list[str] = []
        diag.router_tests.ping = self._ping
        diag.router_tests.sleep = self._sleep
        self.coord = diag._entries["r1"]
        self.coord.data.wan_status = ap_status()
        self.coord.data.memory = {"available": 64 * 1024 * 1024}

    async def _ping(self, _api: Any, hop: str) -> DiagRouterPing:
        self.calls.append(hop)
        return self.answers.pop(0) if self.answers else self.default

    async def _sleep(self, seconds: float) -> None:
        self.clock.now += seconds

    async def poll(self, after: float = 0.0, **kw: Any) -> None:
        self.clock.now += after
        poll(self.diag, "r1", self.clock.now, **kw)
        await self.settle()

    async def settle(self) -> None:
        while self.diag.router_tests.running:
            await asyncio.gather(
                *self.diag.router_tests.running.values(), return_exceptions=True
            )
            await asyncio.sleep(0)

    @property
    def test(self) -> dict[str, Any]:
        return self.diag.overview()["routers"][RID1]["router_test"]

    @property
    def link(self) -> dict[str, Any]:
        return self.diag.links()["routers"][0]


def real_tasks(hass: Any) -> Any:
    hass.async_create_background_task = lambda coro, name: asyncio.create_task(coro)
    return hass


async def bench(**settings: Any) -> Bench:
    clock = Clock()
    diag = await make_diag(
        real_tasks(make_hass()),
        "r1",
        clock=clock,
        settings={"router_tests": True, **settings},
    )
    return Bench(diag, clock)


async def test_off_sends_nothing_and_says_so(disk) -> None:  # noqa: F811
    b = await bench(router_tests=False)
    await b.poll()
    assert b.calls == []
    assert b.test["state"] == "off"
    assert b.diag.links()["routers"] == [] and b.diag.links()["router_tests"] is False
    assert b.diag.load()["router"]["packets_per_day"] == 0
    assert b.diag.overview()["routers"][RID1]["gateway"]["state"] is None


async def test_module_off_never_tests(disk) -> None:  # noqa: F811
    clock = Clock()
    diag = await make_diag(
        real_tasks(make_hass()),
        "r1",
        clock=clock,
        enabled=False,
        settings={"router_tests": True},
    )
    b = Bench(diag, clock)
    await b.poll()
    assert b.calls == [] and diag.links()["state"] == "off"


async def test_an_access_point_gets_a_real_score(disk) -> None:  # noqa: F811
    b = await bench()
    await b.poll()
    before = b.diag.router_tests.tests
    assert before == 1
    for _ in range(300):  # five hours, one poll a minute
        await b.poll(60)
    score = b.diag.overview()["routers"][RID1]["score"]
    assert score["score"] is not None and score["score"] == 90.0  # the cap at 80 % coverage
    assert score["coverage"] >= 0.75 and score["low_confidence"] is False
    assert b.link["test"]["verdict"] == "good"
    assert b.diag.overview()["routers"][RID1]["gateway"]["state"] is True
    # every 15 minutes, not on every poll
    assert 20 <= b.diag.router_tests.tests <= 22
    assert set(b.calls) == {HOP}


async def test_without_tests_the_access_point_has_no_score(disk) -> None:  # noqa: F811
    b = await bench(router_tests=False)
    for _ in range(120):
        await b.poll(60)
    assert b.diag.overview()["routers"][RID1]["score"]["score"] is None


async def test_load_is_reported(disk) -> None:  # noqa: F811
    b = await bench()
    assert b.diag.load()["router"] == {
        "extra_calls_per_poll": 0,
        "packets_per_round": 6,
        "rounds_per_day": 96.0,
        "packets_per_day": 576.0,
    }


async def test_silence_after_answers_is_down_and_loss(disk) -> None:  # noqa: F811
    b = await bench()
    await b.poll()
    b.default = LOST
    await b.poll(900)
    assert len(b.calls) == 3  # asked once more before it counts
    assert b.link["test"]["verdict"] == "down"
    assert b.test["24h"]["lost"] == 6
    router = b.diag.overview()["routers"][RID1]
    assert router["state"] == "problem"
    assert router["gateway"]["state"] is False
    b.default = OK
    await b.poll(900)
    assert b.link["test"]["verdict"] == "lossy"
    assert b.diag.overview()["routers"][RID1]["state"] != "problem"


async def test_a_short_hiccup_is_asked_again(disk) -> None:  # noqa: F811
    b = await bench()
    await b.poll()
    b.answers = [LOST, OK]
    await b.poll(900)
    assert b.link["test"]["verdict"] != "down"
    assert b.test["received"] == 3


async def test_a_hop_that_never_answered_is_silent_not_loss(disk) -> None:  # noqa: F811
    b = await bench()
    b.default = LOST
    await b.poll()
    await b.poll(900)
    assert b.link["test"]["verdict"] == "silent"
    assert b.test["24h"] is None
    router = b.diag.overview()["routers"][RID1]
    assert router["state"] != "problem" and router["gateway"]["state"] is None
    # a skipped round afterwards does not turn the silence into a fault
    b.coord.data.memory = {"available": 1}
    await b.poll(900)
    assert b.link["test"]["verdict"] == "unknown"
    assert b.diag.overview()["routers"][RID1]["state"] != "problem"


async def test_a_new_next_hop_must_answer_once_first(disk) -> None:  # noqa: F811
    b = await bench()
    await b.poll()
    b.default = LOST
    await b.poll(900, wan_status=ap_status("192.0.2.77"))
    assert b.calls[-1] == "192.0.2.77"
    assert b.link["test"]["verdict"] == "silent"


async def test_after_a_restart_of_ha_silence_counts_at_once(disk) -> None:  # noqa: F811
    b = await bench()
    await b.poll()
    b.diag.router_tests.stop()  # memory gone, the history stays
    b.default = LOST
    await b.poll(900)
    assert b.link["test"]["verdict"] == "down"


async def test_reasons_reach_the_panel(disk) -> None:  # noqa: F811
    b = await bench()
    b.default = DiagRouterPing(reason="no_permission")
    await b.poll()
    assert b.test["state"] == "skipped" and b.test["reason"] == "no_permission"
    assert b.link["test"]["verdict"] == "unknown"
    facts = b.diag._capability_facts(b.coord.data)
    assert facts.exec_permitted is False
    b.default = OK
    await b.poll(900)
    facts = b.diag._capability_facts(b.coord.data)
    assert facts.exec_permitted is True and facts.tools == {"ping"}


async def test_a_skipped_round_keeps_a_fresh_result(disk) -> None:  # noqa: F811
    b = await bench()
    await b.poll()
    b.coord._throttled = True
    await b.poll(900)
    assert len(b.calls) == 1
    assert b.link["test"]["verdict"] == "good"
    await b.poll(3 * 900)  # too old now
    assert b.link["test"]["verdict"] == "unknown"
    assert b.test["reason"] == "router_busy"
    assert b.diag.overview()["routers"][RID1]["gateway"]["state"] is None


async def test_a_failed_poll_is_unknown_never_good(disk) -> None:  # noqa: F811
    b = await bench()
    await b.poll()
    b.coord.last_update_success = False
    assert b.link["test"]["verdict"] == "unknown"
    assert b.link["test"]["reason"] == "poll_failed"


async def test_routers_take_turns(disk) -> None:  # noqa: F811
    clock = Clock()
    diag = await make_diag(
        real_tasks(make_hass()),
        "r1",
        "r2",
        clock=clock,
        settings={"router_tests": True},
    )
    running = most = 0

    async def ping(_api: Any, _hop: str) -> DiagRouterPing:
        nonlocal running, most
        running += 1
        most = max(most, running)
        await asyncio.sleep(0.01)
        running -= 1
        return OK

    diag.router_tests.ping = ping
    for entry in ("r1", "r2"):
        diag._entries[entry].data.memory = {"available": 64 * 1024 * 1024}
        poll(diag, entry, T0)
        poll(diag, entry, T0 + 1)  # a second poll meanwhile starts nothing
    await asyncio.gather(*diag.router_tests.running.values())
    assert most == 1 and diag.router_tests.tests == 2


async def test_switching_off_cancels_a_running_test(disk) -> None:  # noqa: F811
    b = await bench()
    started = asyncio.Event()

    async def hang(_api: Any, _hop: str) -> DiagRouterPing:
        started.set()
        await asyncio.Event().wait()
        return OK

    b.diag.router_tests.ping = hang
    poll(b.diag, "r1", b.clock.now)
    task = b.diag.router_tests.running[RID1]
    await started.wait()
    await b.diag.async_deactivate()
    await asyncio.wait([task])
    assert task.cancelled() and not b.diag.router_tests.running


async def test_self_healing_evidence_is_unchanged(disk) -> None:  # noqa: F811
    """The router's own ping never becomes evidence for a healing step."""
    b = await bench()
    await b.poll()
    b.default = LOST
    await b.poll(900)
    with_tests = b.diag.heal_chain(RID1, b.clock.now)
    other = await bench(router_tests=False)
    await other.poll()
    assert with_tests == other.diag.heal_chain(RID1, other.clock.now)
    assert "gateway" not in with_tests


async def test_no_address_in_any_output(disk) -> None:  # noqa: F811
    b = await bench()
    await b.poll()
    d = b.diag
    text = json.dumps([d.overview(), d.links(), d.status(), d.history_view()])
    assert "192.0.2." not in text


async def test_history_counts_three_packets_per_test(disk) -> None:  # noqa: F811
    b = await bench()
    for _ in range(9):
        await b.poll(900)
    series = {s["target_id"]: s for s in b.diag.history_view()["series"]}
    window = series["next_hop"]["windows"]["24h"]
    assert window["answered"] == 27 and window["coverage"] == 1.0


async def test_an_admin_switches_it_and_every_router_is_audited(
    disk,  # noqa: F811
) -> None:
    b = await bench(router_tests=False)
    await b.poll()
    events: list[dict[str, Any]] = []
    b.diag._binding.api = SimpleNamespace(emit=lambda **kw: events.append(kw))
    b.diag._binding.events_ok = True
    b.diag._async_authorize_settings = AsyncMock(
        return_value=SimpleNamespace(actor=ADMIN)
    )
    await b.diag.async_update_settings({"router_tests": True}, actor=ADMIN)
    await b.settle()
    assert len(b.calls) == 1  # the first test at once, not in a quarter of an hour
    changed = [e for e in events if "router_probes_changed" in str(e.get("event_type"))]
    assert len(changed) == 1
    await b.diag.async_update_settings({"router_tests": False}, actor=ADMIN)
    changed = [e for e in events if "router_probes_changed" in str(e.get("event_type"))]
    assert len(changed) == 2
    await b.poll(900)
    assert len(b.calls) == 1 and b.test["state"] == "off"
    assert b.diag.overview()["routers"][RID1]["gateway"]["state"] is None


async def test_a_refused_change_changes_nothing(disk) -> None:  # noqa: F811
    b = await bench(router_tests=False)
    b.diag._async_authorize_settings = AsyncMock(
        side_effect=ConfigApiError("no", error_class="denied")
    )
    with pytest.raises(ConfigApiError):
        await b.diag.async_update_settings({"router_tests": True}, actor=ADMIN)
    await b.poll(900)
    assert b.calls == [] and b.diag.settings["router_tests"] is False


def test_the_acl_the_project_writes_is_untouched() -> None:
    """A higher ACL version would write to every router at the next start."""
    from custom_components.openwrt_router.acl_provisioning import ACL_VERSION

    assert ACL_VERSION == 9  # v9: /proc/stat, not for these tests
    assert api_module.DIAG_PING_COMMAND == "/bin/ping"


async def test_a_router_without_a_poll_yet_is_waiting(disk) -> None:  # noqa: F811
    b = await bench()
    assert b.link["test"]["verdict"] == "waiting" and b.link["score"] is None


async def test_the_score_counts_the_test_at_once(disk) -> None:  # noqa: F811
    b = await bench()
    b.clock.now = T0 - 5

    async def slow(_api: Any, _hop: str) -> DiagRouterPing:
        b.clock.now += 3
        return OK

    b.diag.router_tests.ping = slow
    await b.poll()
    assert b.link["score"]["coverage"] >= 0.75


async def test_a_poll_during_setup_waits_for_the_next_one(disk) -> None:  # noqa: F811
    """The engine reports the first poll before the entry is added here."""
    b = await bench()
    coordinator = b.diag._entries.pop("r1")
    b.diag.on_poll(SimpleNamespace(router="r1", now=T0, interval=60.0))
    assert b.calls == [] and b.diag.router_tests.routers == {}
    b.diag._entries["r1"] = coordinator
    assert b.link["test"]["verdict"] == "waiting"
    await b.poll(60)
    assert len(b.calls) == 1


async def test_the_real_reason_of_an_unknown_router_is_named(disk) -> None:  # noqa: F811
    b = await bench()
    await b.poll()
    b.clock.now += 7 * 86400
    assert b.link["test"]["verdict"] == "unknown"
    assert b.link["test"]["reason"] == "stale"
