"""Master router: the uplink memory (review of PR #103, finding 2).

The uplink protection knew only the routers loaded right now. A client
router in setup retry (or disabled for a moment) dropped out, and its uplink
SSID could follow the master again, which would cut the router off. Now every
uplink SSID a router ever reported is kept per entry in a small store, until
the entry is deleted, and the engine and the options dialog both use it.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator

import pytest
from core_testkit import MemoryStore
from test_follow_engine import Fleet, fleet_world, master_opts, radio
from test_follow_options import GW_RADIOS, Flow, router
from test_follow_options import fleet as options_fleet

from custom_components.openwrt_router import follow_engine as fe
from custom_components.openwrt_router import follow_model as fm
from custom_components.openwrt_router.const import (
    OPTION_FOLLOW_FOLLOWERS,
    OPTION_FOLLOW_MASTER_ENABLED,
    OPTION_FOLLOW_NETWORKS,
)

UPLINK = ({"ifname": "up", "ssid": "Gast"},)  # apc hangs on "Gast" as a client


@pytest.fixture
def fleet() -> Iterator[Fleet]:
    with fleet_world() as world:
        yield world


def _std(fleet: Fleet) -> None:
    fleet.router("gw", radio("g", "Gast", "2.4g"), options=master_opts("apc", "ap1"))
    fleet.router("apc", radio("a", "Gast", "2.4g"), sta=UPLINK)
    fleet.router("ap1", radio("b", "Gast", "2.4g"))


async def test_a_client_router_in_setup_retry_keeps_its_uplink_blocked(
    fleet: Fleet,
) -> None:
    _std(fleet)
    assert fleet.store.data == {"uplinks": {"apc": ["Gast"]}}
    # apc goes into setup retry: unloaded, its entry stays
    fe.async_release_follow(fleet.hass, "apc")
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain_all(fleet)
    assert fleet.writes == []  # "Gast" stays an uplink: nobody follows on it
    # deleting the entry forgets its uplinks (and saves that)
    fleet.hass.entries.remove(fleet.entry("apc"))
    fleet.switch("gw", "Gast", "2.4g", True)
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain_all(fleet)
    assert fleet.writes == [("ap1", "b", False)]
    assert fleet.store.data == {"uplinks": {}}


async def test_an_uplink_once_seen_is_not_forgotten_while_loaded(
    fleet: Fleet,
) -> None:
    _std(fleet)
    # the STA section is switched off for a while: the poll reports no uplink
    fleet.coords["apc"].data.sta_interfaces = []
    fleet.coords["apc"].poll()
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain_all(fleet)
    assert fleet.writes == []
    assert fleet.store.data == {"uplinks": {"apc": ["Gast"]}}


async def test_an_offline_poll_adds_nothing(fleet: Fleet) -> None:
    fleet.router("gw", radio("g", "Gast", "2.4g"), options=master_opts("apc"))
    fleet.router("apc", radio("a", "Gast", "2.4g"), sta=UPLINK, online=False)
    assert fleet.store.saved == []
    assert fe.known_uplinks(fleet.hass) == set()


async def test_the_memory_survives_a_restart() -> None:
    store = MemoryStore({"uplinks": {"apc": ["Gast"], "deleted": ["Old"]}})
    with fleet_world() as fleet:
        fleet.hass.data[fe.DATA_FOLLOW_STORE] = fe._UplinkMemory(store)
        await fe.async_prepare_follow(fleet.hass)
        fleet.router("gw", radio("g", "Gast", "2.4g"), options=master_opts("ap1"))
        fleet.router("ap1", radio("b", "Gast", "2.4g"))
        # apc is not loaded after the restart (setup retry)
        fleet.router("apc", radio("a", "Gast", "2.4g"), register=False)
        fleet.switch("gw", "Gast", "2.4g", False)
        await drain_all(fleet)
        assert fleet.writes == []
        # the memory of a deleted entry goes
        assert fe.known_uplinks(fleet.hass) == {"Gast"}
        assert store.data == {"uplinks": {"apc": ["Gast"]}}


async def test_the_memory_is_loaded_once_and_never_overwritten_before() -> None:
    store = MemoryStore({"uplinks": {"apc": ["Gast"]}})
    with fleet_world() as fleet:
        memory = fe._UplinkMemory(store)
        fleet.hass.data[fe.DATA_FOLLOW_STORE] = memory
        # a poll before the load: kept in memory, not saved over the store
        fleet.router("ap2", radio("x", "Home", "5g"), sta=({"ssid": "Up"},))
        assert store.saved == []
        await asyncio.gather(
            fe.async_prepare_follow(fleet.hass), fe.async_prepare_follow(fleet.hass)
        )
        await fe.async_prepare_follow(fleet.hass)
        assert store.loads == 1
        # both: what was stored and what the poll reported meanwhile
        assert store.data == {"uplinks": {"ap2": ["Up"], "apc": ["Gast"]}}


async def test_an_unreadable_store_starts_empty() -> None:
    class Broken(MemoryStore):
        async def async_load(self) -> None:
            raise OSError("disk")

    with fleet_world() as fleet:
        fleet.hass.data[fe.DATA_FOLLOW_STORE] = fe._UplinkMemory(Broken())
        await fe.async_prepare_follow(fleet.hass)
        assert fleet.hass.data[fe.DATA_FOLLOW_STORE].loaded is True
        fleet.router("apc", radio("a", "Gast", "2.4g"), sta=UPLINK)
        assert fe.known_uplinks(fleet.hass) == {"Gast"}


async def test_the_dialog_refuses_the_uplink_of_a_router_not_loaded() -> None:
    gw = router("gw", radios=GW_RADIOS)
    hass = options_fleet(
        gw,
        router("ap1", radios=GW_RADIOS[:1]),
        router("apc", radios=GW_RADIOS[:1], loaded=False),  # setup retry
    )
    store = MemoryStore({"uplinks": {"apc": ["Gast"]}})
    hass.data[fe.DATA_FOLLOW_STORE] = fe._UplinkMemory(store)
    flow = Flow(hass, gw)
    result = await flow.step("init", {OPTION_FOLLOW_MASTER_ENABLED: True})
    result = await flow.step(
        "follow_master",
        {OPTION_FOLLOW_FOLLOWERS: ["ap1"], OPTION_FOLLOW_NETWORKS: ["Gast"]},
    )
    assert result["errors"] == {OPTION_FOLLOW_NETWORKS: fm.ERROR_UPLINK_NETWORK}
    assert gw.options == {}


async def drain_all(fleet: Fleet) -> None:
    """Every task, also those a task started."""
    for _ in range(5):
        while fleet.hass.tasks:
            await fleet.hass.tasks.pop(0)
        await asyncio.sleep(0)
