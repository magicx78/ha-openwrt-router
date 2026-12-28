"""Automatic checks of the network diagnosis (diag_auto.py): nothing to set up."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

import pytest
from core_testkit import make_hass
from test_diag_runtime import (  # noqa: F401 - fixtures
    RID1,
    RID2,
    Clock,
    core_disks,
    disk,
    make_diag,
    ni_disks,
    poll,
    target,
    wan_status,
)

from custom_components.openwrt_router import api, diag_auto, diag_runtime
from custom_components.openwrt_router.api import DiagTransport, diag_dns_query
from custom_components.openwrt_router.core_errors import SafetyRefusedError
from custom_components.openwrt_router.diag_model import (
    AddressFamily,
    Basis,
    Classification,
    Stage,
    StageState,
)
from custom_components.openwrt_router.diag_runtime import (
    JOB_PERIODIC,
    default_settings,
    merge_settings,
    parse_settings,
)

V4, V6 = AddressFamily.IPV4, AddressFamily.IPV6
MAIN, AP = "192.0.2.1", "192.0.2.2"
ADAPTERS = [
    {"ipv4": [{"address": "127.0.0.1", "network_prefix": 8}]},
    {"ipv4": [{"address": "192.0.2.10", "network_prefix": 24}]},
]


class Net:
    """The world outside: what answers, and everything that was asked."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, int]] = []
        self.dns: list[str] = []
        self.silent: set[str] = set()
        self.rcode: int | None = 3
        self.resolver = True

    async def open_connection(self, host: str, port: int, **_kw: Any) -> Any:
        self.asked.append((host, port))
        if host in self.silent:
            raise TimeoutError
        writer = SimpleNamespace(close=lambda: None, wait_closed=AsyncMock())
        return None, writer

    async def exchange(self, host: str, _port: int, query: bytes, _t: float) -> bytes:
        self.dns.append(host)
        local = query[12:] == diag_dns_query("localhost", "A", 0)[12:]
        rcode = 0 if local else self.rcode
        if not self.resolver or rcode is None:
            raise TimeoutError
        return query[:2] + bytes([0x81, 0x80 | rcode]) + query[4:]

    async def getaddrinfo(self, host: str, _port: int) -> list[Any]:
        self.asked.append((host, 0))
        if host in self.silent:
            raise OSError
        return [(2, 1, 6, "", (MAIN if host == "router.lan" else "192.0.2.80", 0))]

    @property
    def transport(self) -> DiagTransport:
        return DiagTransport(
            open_connection=self.open_connection,
            exchange_datagram=self.exchange,
            getaddrinfo=self.getaddrinfo,
        )


@pytest.fixture
def net() -> Any:
    with patch.object(diag_auto, "diag_has_ipv6", lambda: False):
        yield Net()


def ap_status(hop: str = MAIN, dns: str = MAIN) -> dict[str, Any]:
    return {
        "connected": False,
        "wan_found": False,
        "diag_facts": {
            "interfaces": 1,
            "interfaces_up": 1,
            "ipv4_default_route": True,
            "ipv6_default_route": False,
            "ipv4_gateway": {"address": hop},
            "dns_servers": [{"address": dns}],
            "ipv6_global_address": False,
        },
    }


async def home(net: Net, *, host: str = MAIN, **settings: Any) -> Any:
    """Main router r1 and access point r2, polled once."""
    clock = Clock()
    diag = await make_diag(
        make_hass(), "r1", "r2", clock=clock, settings={"auto_checks": True, **settings}
    )
    diag.transport = net.transport
    diag.adapters_of = AsyncMock(return_value=ADAPTERS)
    for entry, address in (("r1", host), ("r2", AP)):
        diag._entries[entry].config_entry = SimpleNamespace(data={"host": address})
    poll(diag, "r1", clock.now, wan_status=wan_status(), ping_ms=12.0)
    poll(diag, "r2", clock.now, wan_status=ap_status(), ping_ms=None)
    return diag


def stage(diag: Any, name: Stage, family: AddressFamily = V4) -> Any:
    return diag._ha_finding.chain.stage(name, family)


def router_stage(diag: Any, rid: str, name: Stage) -> Any:
    return diag._routers[rid].finding.chain.stage(name, V4)


# --- settings ----------------------------------------------------------------------


def test_on_with_the_module_and_for_existing_installations(monkeypatch) -> None:
    monkeypatch.setattr(diag_runtime, "AUTO_CHECKS_DEFAULT", True)
    assert default_settings()["auto_checks"] is True
    assert default_settings()["enabled"] is False  # nothing without the module
    assert parse_settings({"enabled": True})["auto_checks"] is True
    assert parse_settings({"auto_checks": False})["auto_checks"] is False
    with pytest.raises(diag_runtime.DiagSettingsError):
        merge_settings(default_settings(), {"auto_checks": "yes"})


async def test_off_runs_nothing(disk, net) -> None:
    diag = await home(net, auto_checks=False)
    assert diag.scheduler.job_status(JOB_PERIODIC) is None
    assert await diag._async_auto() is None
    assert net.asked == net.dns == []
    assert diag.overview()["ha"]["hint"] == "auto_off"
    await diag.async_deactivate()


# --- the chain of Home Assistant -----------------------------------------------------


async def test_whole_chain_without_any_target(disk, net) -> None:
    diag = await home(net)
    assert diag.scheduler.job_status(JOB_PERIODIC) is not None
    result = await diag._async_periodic_job()
    assert result["probes"] == 3
    for name in Stage:
        assert stage(diag, name).state is StageState.HEALTHY, name
        assert stage(diag, name).basis is Basis.DIRECT
        assert stage(diag, name, V6).state is StageState.NOT_APPLICABLE
    assert diag._ha_finding.classification is Classification.NO_FAULT_DETECTED
    # the poll had asked the internet already; only the main router got a question
    assert net.asked == []
    assert net.dns == [MAIN, MAIN]
    view = diag.overview()["ha"]
    assert (view["state"], view["hint"]) == ("ok", None)
    assert diag.overview()["fleet"]["ha_latency_ms"] == 12.0
    await diag.async_deactivate()


async def test_internet_is_asked_when_no_poll_did(disk, net) -> None:
    diag = await home(net)
    diag._entries["r1"].data.ping_ms = None
    await diag._async_periodic_job()
    assert net.asked == [("8.8.8.8", 53)]
    assert stage(diag, Stage.INTERNET).state is StageState.HEALTHY
    await diag.async_deactivate()


async def test_outage_needs_two_silent_hosts(disk, net) -> None:
    diag = await home(net)
    diag._entries["r1"].data.ping_ms = None
    net.silent = {"8.8.8.8"}
    await diag._async_periodic_job()
    assert stage(diag, Stage.INTERNET).state is StageState.HEALTHY
    assert not diag._ha_finding.is_problem
    net.silent = {"8.8.8.8", "1.1.1.1"}
    net.rcode = None
    await diag._async_periodic_job()
    assert stage(diag, Stage.INTERNET).state is StageState.FAILED
    assert diag._ha_finding.is_problem
    assert stage(diag, Stage.GATEWAY).state is StageState.HEALTHY
    await diag.async_deactivate()


async def test_ipv6_is_measured_where_there_is_one(disk, net) -> None:
    diag = await home(net)
    with patch.object(diag_auto, "diag_has_ipv6", lambda: True):
        await diag._async_periodic_job()
    assert net.asked == [("2001:4860:4860::8888", 53)]
    for name in Stage:
        if name is not Stage.WAN:
            assert stage(diag, name, V6).state is StageState.HEALTHY, name
    await diag.async_deactivate()


async def test_names_are_looked_up_elsewhere_without_a_resolver(disk, net) -> None:
    diag = await home(net)
    net.resolver = False
    await diag._async_periodic_job()
    assert net.asked == [("example.com", 0)]
    assert stage(diag, Stage.DNS).state is StageState.HEALTHY
    assert diag._auto.dns_at_main is False
    net.silent = {"example.com"}
    await diag._async_periodic_job()
    assert diag._ha_finding.classification is Classification.DNS_PROBLEM
    await diag.async_deactivate()


async def test_resolver_that_cannot_ask_outside_is_a_problem(disk, net) -> None:
    diag = await home(net)
    net.rcode = 2
    await diag._async_periodic_job()
    assert diag._ha_finding.classification is Classification.DNS_PROBLEM
    await diag.async_deactivate()


async def test_unknown_main_router_claims_nothing_about_it(disk, net) -> None:
    diag = await home(net)
    diag.adapters_of = AsyncMock(return_value=ADAPTERS[:1])  # another network
    await diag._async_periodic_job()
    assert stage(diag, Stage.ROUTER).state is StageState.UNKNOWN
    # the internet answered, so the way there works
    assert stage(diag, Stage.GATEWAY).state is StageState.HEALTHY
    assert net.dns == []
    assert diag.overview()["ha"]["hint"] == "no_main_router"
    # two routers with a way out: nobody knows which one is used
    diag.adapters_of = AsyncMock(return_value=ADAPTERS)
    diag._entries["r2"].data.wan_status = wan_status()
    assert await diag._async_main_router() is None
    await diag.async_deactivate()


async def test_main_router_by_name_and_during_an_outage(disk, net) -> None:
    diag = await home(net, host="router.lan")
    main = await diag._async_main_router()
    assert (main.entry_id, main.address) == ("r1", MAIN)
    diag._entries["r1"].data.wan_status = wan_status(connected=False)
    main = await diag._async_main_router()
    assert main.entry_id == "r1" and main.facts.wan_up_v4 is False
    diag._entries["r1"].last_update_success = False
    assert await diag._async_main_router() is None
    await diag.async_deactivate()


async def test_a_broken_check_leaves_the_targets(disk, net) -> None:
    diag = await home(net, targets=[target("t1", "tcp", 443)], periodic=True)
    diag.adapters_of = AsyncMock(side_effect=RuntimeError)
    result = await diag._async_periodic_job()
    assert [r["target_id"] for r in result["results"]] == ["t1"]
    assert diag._auto is None and diag.counters["errors"] == 1
    await diag.async_deactivate()


async def test_switching_off_forgets_the_checks(disk, net) -> None:
    diag = await home(net)
    await diag._async_periodic_job()
    diag._async_authorize_settings = AsyncMock()
    diag._async_sync_entities = AsyncMock()
    await diag.async_update_settings({"auto_checks": False}, actor=None)
    view = diag.overview()["ha"]
    assert (view["state"], view["chain"], view["hint"]) == ("unknown", None, "auto_off")
    assert diag.scheduler.job_status(JOB_PERIODIC) is None
    await diag.async_deactivate()


# --- the chain of a router ------------------------------------------------------------


async def test_routers_inherit_good_answers_only(disk, net) -> None:
    diag = await home(net, router_tests=True)
    await diag._async_periodic_job()
    clock = diag.clock
    test = diag_runtime.RouterTest(
        state="measured", measured_at=clock.now, sent=3, received=3
    )
    diag.router_tests.routers[RID2] = test
    poll(diag, "r1", clock.now)
    poll(diag, "r2", clock.now)
    for rid in (RID1, RID2):
        for name in (Stage.INTERNET, Stage.DNS):
            found = router_stage(diag, rid, name)
            assert found.state is StageState.HEALTHY
            assert found.basis is Basis.INDIRECT
        assert diag._routers[rid].state == "ok"
        assert diag.overview()["routers"][rid]["hint"] is None
    # Self-Healing's chain is untouched
    assert diag._routers[RID1].passive.chain.stage(Stage.INTERNET, V4).state is (
        StageState.UNKNOWN
    )
    assert "internet" not in diag.heal_chain(RID1, clock.now)

    # an outage is one finding, at Home Assistant
    diag._entries["r1"].data.ping_ms = None
    net.silent, net.rcode = {"8.8.8.8", "1.1.1.1"}, None
    await diag._async_periodic_job()
    poll(diag, "r2", clock.now)
    assert router_stage(diag, RID2, Stage.INTERNET).state is StageState.UNKNOWN
    assert diag._routers[RID2].state == "partial"
    assert diag._hint(RID1) == diag._hint(RID2) == "outage"
    await diag.async_deactivate()


async def test_access_point_needs_its_own_proof(disk, net) -> None:
    diag = await home(net)
    await diag._async_periodic_job()
    poll(diag, "r2", diag.clock.now)
    assert router_stage(diag, RID2, Stage.INTERNET).state is StageState.UNKNOWN
    assert diag.overview()["routers"][RID2]["hint"] == "tests_off"
    diag.store.settings["router_tests"] = True
    assert diag._hint(RID2) == "waiting"
    diag.router_tests.skip(RID2, "permission_denied")
    assert diag._hint(RID2) == "no_test"
    diag.router_tests.routers[RID2] = diag_runtime.RouterTest(
        state="measured", measured_at=diag.clock.now, sent=3, received=3
    )
    for status, internet, dns in (
        (ap_status(hop="192.0.2.77"), StageState.UNKNOWN, StageState.UNKNOWN),
        (ap_status(dns="192.0.2.53"), StageState.HEALTHY, StageState.UNKNOWN),
    ):
        poll(diag, "r2", diag.clock.now, wan_status=status)
        assert router_stage(diag, RID2, Stage.INTERNET).state is internet
        assert router_stage(diag, RID2, Stage.DNS).state is dns
        assert diag._hint(RID2) == "other_path"
    # an old round says nothing about now
    diag.clock.now += 3600
    poll(diag, "r2", diag.clock.now)
    assert router_stage(diag, RID2, Stage.INTERNET).state is StageState.UNKNOWN
    await diag.async_deactivate()


async def test_load_names_the_questions(disk, net) -> None:
    diag = await home(net)
    load = diag.load()["ha"]
    assert load["auto_checks"] is True and load["periodic"] is False
    assert load["packets_per_round"] == diag_auto.PACKETS_DNS
    assert load["probes_per_round"] == 0
    await diag.async_deactivate()


def test_has_ipv6_only_with_a_public_address(monkeypatch) -> None:
    class Sock:
        own = "fd00::1"

        def __init__(self, *_a: Any) -> None: ...
        def __enter__(self) -> Any:
            return self

        def __exit__(self, *_a: Any) -> None: ...
        def connect(self, _to: Any) -> None:
            if self.own is None:
                raise OSError

        def getsockname(self) -> tuple[Any, ...]:
            return self.own, 1, 0, 0

    monkeypatch.setattr(api.socket, "socket", Sock)
    for own, expected in (
        ("fd00::1", False),
        ("2a00:1450::1", True),
        (None, False),
    ):
        Sock.own = own
        assert api.diag_has_ipv6() is expected


async def test_run_without_a_target(disk, net, core_disks) -> None:
    diag = await home(net)
    diag._async_api = AsyncMock(return_value=SimpleNamespace(guard=None))
    diag._async_verify = AsyncMock(return_value=SimpleNamespace(user_id="u"))
    diag._emit_manual = lambda *_a: None
    ran = diag.scheduler.refusal
    diag.scheduler.refusal = Mock(side_effect=RuntimeError("asked"))
    with pytest.raises(RuntimeError, match="asked"):  # past the target check
        await diag.async_run_manual(actor=None, target_ids=[])
    diag.scheduler.refusal = ran
    diag.store.settings["auto_checks"] = False
    with pytest.raises(SafetyRefusedError):
        await diag.async_run_manual(actor=None, target_ids=[])
    await diag.async_deactivate()
