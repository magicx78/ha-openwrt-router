"""The main router is the same for the topology and for everybody who asks.

Usage, port openings, internet help, DHCP and firewall name routers by their
config entry, the topology by its node. During an outage the role memory (kept
per node) decides, so each of them has to look there with the node's id.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from homeassistant.config_entries import ConfigEntryState

from custom_components.openwrt_router import (
    dhcp_engine,
    fw_engine,
    internet_help,
    internet_log_engine,
    port_openings_views,
    topology_mesh,
    usage_views,
)
from custom_components.openwrt_router.coordinator import OpenWrtCoordinatorData
from custom_components.openwrt_router.topology_diagnostic import router_node_id
from custom_components.openwrt_router.topology_mesh import build_mesh_snapshot

NO_WAN = {"wan_found": False, "connected": False, "proto": ""}


def wan(connected: bool, proto: str = "dhcp") -> dict[str, Any]:
    return {
        "wan_found": True,
        "connected": connected,
        "interface": "wan",
        "ipv4": "203.0.113.9" if connected else "",
        "proto": proto,
    }


def router(
    entry_id: str, number: int, status: dict[str, Any], *, mac: bool = True
) -> SimpleNamespace:
    """One loaded router; ``mac=False``: the board info has none."""
    data = OpenWrtCoordinatorData()
    data.router_info = {
        "hostname": f"router-{number}",
        "mac": f"02:00:00:00:00:0{number}" if mac else "",
    }
    data.wan_status = status
    data.wan_connected = status["connected"]
    coordinator = SimpleNamespace(data=data, last_update_success=True)
    return SimpleNamespace(
        entry_id=entry_id,
        title=entry_id,
        source="user",
        disabled_by=None,
        state=ConfigEntryState.LOADED,
        data={"host": f"192.0.2.{number}"},
        options={},
        runtime_data=SimpleNamespace(coordinator=coordinator),
    )


def make_hass(entries: list[Any]) -> SimpleNamespace:
    return SimpleNamespace(
        data={}, config_entries=SimpleNamespace(async_entries=lambda _domain: entries)
    )


def answers(entries: list[Any]) -> dict[str, list[str]]:
    """Who is the main router? Everybody's answer, by entry id."""
    hass: Any = make_hass(entries)
    loaded = port_openings_views._loaded(hass)
    return {
        "usage": sorted(usage_views._gateways(entries)),
        "openings": sorted(
            e.entry_id for e, _ in port_openings_views._gateways(loaded)
        ),
        "help": sorted(
            r.entry.entry_id for r in internet_help._routers(hass) if r.main
        ),
        "dhcp": sorted(dhcp_engine.Dhcp(hass, store=SimpleNamespace())._gateways()),
        "firewall": sorted(
            fw_engine.Firewall(hass, store=SimpleNamespace())._gateways()
        ),
        "topology": topology(entries),
    }


def topology(entries: list[Any]) -> list[str]:
    """The main routers of a real snapshot, translated to entry ids."""
    entry_of = {
        router_node_id(e.runtime_data.coordinator.data.router_info, e.data["host"]): (
            e.entry_id
        )
        for e in entries
        if e.runtime_data.coordinator.data is not None
    }
    nodes = build_mesh_snapshot(make_hass(entries))["nodes"]  # type: ignore[arg-type]
    return sorted(
        entry_of[n["id"]]
        for n in nodes
        if n["id"] in entry_of and n.get("role") == "gateway"
    )


def all_say(entries: list[Any], *expected: str) -> None:
    said = answers(entries)
    assert said == dict.fromkeys(said, sorted(expected))


def set_wan(entry: Any, status: dict[str, Any]) -> None:
    entry.runtime_data.coordinator.data.wan_status = status
    entry.runtime_data.coordinator.data.wan_connected = status["connected"]


@pytest.mark.parametrize("mac", [True, False])
@pytest.mark.parametrize("backwards", [True, False])
def test_the_main_router_keeps_its_role_while_the_line_is_down(
    mac: bool, backwards: bool
) -> None:
    """Four routers, each with OpenWrt's own unused WAN section."""
    main = router("z-gw", 9, wan(True), mac=mac)
    entries = [
        *(router(f"a-ap{n}", n, wan(False), mac=mac) for n in (1, 2, 3)),
        main,
    ]
    if backwards:
        entries.reverse()
    all_say(entries, "z-gw")
    set_wan(main, wan(False))
    all_say(entries, "z-gw")
    main.title = "Umbenannt"  # the name in Home Assistant decides nothing
    all_say(entries, "z-gw")
    set_wan(main, wan(True))
    all_say(entries, "z-gw")


def test_two_main_routers_stay_two() -> None:
    entries = [
        router("a-ap", 1, wan(False)),
        router("m-gw", 2, wan(True)),
        router("z-gw", 3, wan(True, "pppoe")),
    ]
    all_say(entries, "m-gw", "z-gw")
    set_wan(entries[1], wan(False))
    set_wan(entries[2], wan(False, "pppoe"))
    # Memory keeps both; nobody else moves up.
    all_say(entries, "m-gw", "z-gw")


def test_without_memory_everybody_guesses_like_the_topology() -> None:
    """Order of the entry ids (z, a) and of the nodes (1, 2) differ on purpose."""
    all_say([router("z", 1, wan(False)), router("a", 2, wan(False))], "z")
    topology_mesh._GATEWAY_MEMORY.clear()
    # a dialled line is set up by hand, an unused DHCP one comes with OpenWrt
    all_say([router("z", 1, wan(False)), router("a", 2, wan(False, "pppoe"))], "a")


def test_ssh_fallback_and_missing_data() -> None:
    main = router("z-gw", 9, wan(True))
    entries = [router("a-ap", 1, wan(False)), main]
    all_say(entries, "z-gw")
    # Over SSH the router tells only "connected"; the memory still knows it.
    set_wan(main, {"connected": True, "interface": "", "ipv4": "", "proto": ""})
    all_say(entries, "z-gw")
    set_wan(main, {**NO_WAN})  # now used as an access point
    all_say(entries, "a-ap")
    main.runtime_data.coordinator.data = None
    all_say([main])


# --- memory from the polls ----------------------------------------------------


def observe(hass: Any, engine: Any, entry: Any) -> None:
    coordinator = SimpleNamespace(update_interval=None)
    data = entry.runtime_data.coordinator.data
    data.ping_checked = False
    engine.attach(entry.entry_id, coordinator)  # as async_setup_internet_log does
    engine.observe(entry.entry_id, entry.data["host"], coordinator, data)


@pytest.fixture
def engine(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(
        internet_log_engine, "Store", lambda *_args, **_kw: SimpleNamespace()
    )

    def build(entries: list[Any]) -> Any:
        return internet_log_engine.InternetLogEngine(make_hass(entries))  # type: ignore[arg-type]

    return build


def test_polls_keep_the_memory_without_an_open_panel(engine: Any) -> None:
    main, ap = router("z-gw", 9, wan(True)), router("a-ap", 1, wan(False))
    log = engine([ap, main])
    for entry in (ap, main):
        observe(log.hass, log, entry)
    set_wan(main, wan(False))
    observe(log.hass, log, main)
    all_say([ap, main], "z-gw")


def test_another_main_router_replaces_the_old_one(engine: Any) -> None:
    old, new = router("a", 1, wan(True)), router("b", 2, wan(False))
    log = engine([old, new])
    observe(log.hass, log, old)
    set_wan(old, wan(False))
    set_wan(new, wan(True))
    observe(log.hass, log, new)
    set_wan(new, wan(False))
    all_say([old, new], "b")


def test_a_poll_of_one_main_router_does_not_forget_the_other(engine: Any) -> None:
    entries = [router("a", 1, wan(True)), router("b", 2, wan(True))]
    log = engine(entries)
    observe(log.hass, log, entries[0])
    for entry in entries:
        set_wan(entry, wan(False))
    all_say(entries, "a", "b")


def test_a_start_during_an_outage_asks_the_stored_log(engine: Any) -> None:
    main, ap = router("z-gw", 9, wan(False)), router("a-ap", 1, wan(False))
    log = engine([ap, main])
    log.log.gateway_ok("z-gw", 1000.0, wan_up=True)  # from the store
    for entry in (ap, main):
        observe(log.hass, log, entry)
    all_say([ap, main], "z-gw")
