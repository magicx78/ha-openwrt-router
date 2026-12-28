"""Remote access by time, the address behind the DDNS name, VPN visits.

Uses the router model of test_remote_access.py. Names and keys are invented;
the public addresses are those of well-known name servers.
"""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import test_remote_access as kit
from core_testkit import ADMIN_ID, USER_ID
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from test_remote_access import DENIED, NOW, MemoryStore, Router, World, ddns, poll, wg

from custom_components.openwrt_router import public_ip as pi
from custom_components.openwrt_router import remote_address as ra
from custom_components.openwrt_router import remote_entities as re_
from custom_components.openwrt_router import remote_timer as rt
from custom_components.openwrt_router import remote_visits as rv
from custom_components.openwrt_router import vpn_status as vs

answering = kit.answering  # the clock, the timers and the devices of the model

HOME, OTHER = "8.8.8.8", "1.1.1.1"
UP, DOWN = ("network.interface.wg0", "up"), ("network.interface.wg0", "down")
UID = "gw_remote_wg_wg0"


# --- open for a limited time ----------------------------------------------------------


async def tunnel_world() -> tuple[World, Any]:
    world = World(Router(), poll(interfaces=[wg()]))
    switch = (await world.setup())[1][UID]
    await attach(switch)
    return world, switch


async def attach(switch: Any) -> None:
    await rt.async_timers(switch.hass).async_attach(
        switch.unique_id, switch._label, switch._async_time_is_over
    )


async def test_open_and_closed_again_also_for_somebody_connected() -> None:
    world, switch = await tunnel_world()
    switch._context = Context(user_id=ADMIN_ID)
    await switch.async_open_for(3600)
    assert world.router.calls == [UP]
    assert MemoryStore.saved == {
        UID: {"until": NOW + 3600, "name": "Gateway: WireGuard wg0"}
    }
    assert switch.extra_state_attributes == {"open_until": "2027-01-15T09:00:00+00:00"}
    [(seconds, _)] = rt.async_call_later.waits
    assert seconds == 3600
    world.router.handshake = NOW - 5
    await rt.async_call_later.run()
    assert world.router.calls == [UP, DOWN]
    assert switch._context.user_id is None
    assert MemoryStore.saved == {}
    assert switch.extra_state_attributes == {"open_until": None}


async def test_the_end_is_stored_before_anything_opens() -> None:
    world, switch = await tunnel_world()
    seen = []

    async def up(*_: Any) -> None:
        seen.append(dict(MemoryStore.saved))

    world.entry.runtime_data.api.async_set_tunnel = up
    await switch.async_open_for(60)
    assert UID in seen[0]


async def test_an_end_survives_a_restart_and_is_made_up_for() -> None:
    MemoryStore.saved = {UID: {"until": NOW - 500, "name": "x"}}
    world, _switch = await tunnel_world()
    [(seconds, _)] = rt.async_call_later.waits
    assert seconds == 0
    await rt.async_call_later.run()
    assert world.router.calls == [DOWN]


async def test_a_switch_that_is_gone_for_a_while_closes_later() -> None:
    _world, switch = await tunnel_world()
    await switch.async_open_for(60)
    rt.async_timers(switch.hass).async_detach(UID)
    assert rt.async_call_later.waits == []
    assert UID in MemoryStore.saved
    await attach(switch)
    assert len(rt.async_call_later.waits) == 1


@pytest.mark.parametrize("on", [True, False])
async def test_switching_by_hand_takes_the_end_away(on: bool) -> None:
    _world, switch = await tunnel_world()
    await switch.async_open_for(60)
    await (switch.async_turn_on() if on else switch.async_turn_off())
    assert rt.async_call_later.waits == []
    assert MemoryStore.saved == {}


async def test_a_new_time_replaces_the_old_one() -> None:
    _world, switch = await tunnel_world()
    await switch.async_open_for(60)
    await switch.async_open_for(7200)
    assert [s for s, _ in rt.async_call_later.waits] == [7200]


async def test_closing_is_tried_until_it_works() -> None:
    world, switch = await tunnel_world()
    await switch.async_open_for(60)
    world.router.refuse[DOWN] = DENIED
    world.router.shell_rc = 1
    waits = []
    for _ in range(5):
        await rt.async_call_later.run()
        waits.append(rt.async_call_later.waits[0][0])
    assert waits == [60, 120, 300, 600, 600]
    hint = rt.ir.async_create_issue.call_args
    assert hint.kwargs["translation_key"] == "remote_not_closed"
    assert hint.kwargs["translation_placeholders"] == {"name": "Gateway: WireGuard wg0"}
    assert rt.ir.async_create_issue.call_count == 3  # from the third failure on
    world.router.shell_rc = 0
    await rt.async_call_later.run()
    assert (rt.async_call_later.waits, MemoryStore.saved) == ([], {})
    rt.ir.async_delete_issue.assert_called()


async def test_only_administrators_open_and_nothing_is_stored_else() -> None:
    world, switch = await tunnel_world()
    switch._context = Context(user_id=USER_ID)
    with pytest.raises(HomeAssistantError):
        await switch.async_open_for(60)
    assert (world.router.calls, MemoryStore.saved) == ([], None)


async def test_a_port_forward_closes_by_time_and_the_panel_knows_when() -> None:
    patch.object(re_, "switch_entity_id", return_value="switch.x").start()
    world, _status, switches, controller = await kit.ports_world(kit.forward())
    switch = next(iter(switches.values()))
    await attach(switch)
    await switch.async_turn_off()
    await switch.async_open_for(60)
    assert switch.is_on
    assert controller.panel_rows()[0]["open_until"] == "2027-01-15T08:01:00+00:00"
    await rt.async_call_later.run()
    assert not switch.is_on
    assert controller.panel_rows()[0]["open_until"] is None
    assert world.router.calls.count(("uci", "set")) == 3


async def test_a_port_forward_without_its_switch_is_reported() -> None:
    world, _status, switches, _ = await kit.ports_world(kit.forward())
    switch = next(iter(switches.values()))
    await attach(switch)
    await switch.async_open_for(60)
    key = switch.unique_id.removeprefix("gw_remote_port_")
    await re_.async_forget_port_ends(world.hass, "gw", [key])
    assert MemoryStore.saved
    await re_.async_forget_port_ends(world.hass, "gw")
    assert MemoryStore.saved == {}
    hint = rt.ir.async_create_issue.call_args.kwargs
    assert hint["translation_key"] == "remote_left_open"


async def test_the_action_refuses_switches_without_a_time() -> None:
    call = SimpleNamespace(data={"duration": timedelta(minutes=5)})
    with pytest.raises(ServiceValidationError) as err:
        await rt._async_open_for(SimpleNamespace(entity_id="switch.wifi"), call)
    assert err.value.translation_key == "no_time_limit"
    entity = MagicMock(async_open_for=AsyncMock())
    await rt._async_open_for(entity, call)
    entity.async_open_for.assert_awaited_once_with(300.0)


# --- the address of the DDNS name ------------------------------------------------------


def iface(address: str, prefix: int = 24, **changes: Any) -> dict[str, Any]:
    row = {"logical_name": "wan", "proto": "dhcp", "status": "up"}
    return {**row, "ipv4_addr": address, "prefix_len": prefix, **changes}


def entry_with(ip: str, source: str = "network") -> dict[str, Any]:
    return ddns(ip=ip, ip_source=source)


@pytest.mark.parametrize(
    ("ip", "source", "actual", "own", "verdict"),
    [
        (HOME, "network", {HOME}, True, ra.SAME),
        (OTHER, "network", {HOME}, True, "wrong_address"),
        (OTHER, "network", set(), False, ra.UNKNOWN),
        ("192.168.1.2", "network", set(), False, "private_address"),
        ("192.168.1.2", "interface", set(), False, "private_address"),
        ("192.168.1.2", "web", {HOME}, False, ra.UNKNOWN),
        ("192.168.1.2", "network", {HOME}, True, ra.UNKNOWN),
        ("2001:db8::1", "network", {HOME}, True, ra.UNKNOWN),
        ("", "network", {HOME}, True, ra.UNKNOWN),
    ],
)
def test_judge(ip: str, source: str, actual: set[str], own: bool, verdict: str) -> None:
    assert ra.judge(entry_with(ip, source), actual, own) == verdict


def test_what_counts_as_a_network_of_the_router() -> None:
    data = poll(
        interfaces=[
            iface("192.168.1.1"),
            iface("10.9.0.1", proto="wireguard"),
            iface("10.8.0.1", status="down"),
            iface("127.0.0.1", 8),
            iface("10.7.0.1", prefix=None),
        ]
    )
    assert ra.in_router_network(data, "192.168.1.50")
    for address in ("10.9.0.2", "10.8.0.2", "127.0.0.1", "10.7.0.1", None, "x"):
        assert not ra.in_router_network(data, address)
    assert ra.own_public(data) == set()
    assert ra.own_public(poll(interfaces=[iface(HOME), iface("100.64.0.9")])) == {HOME}


async def watched(data: Any, source: str = "192.168.1.50", **options: Any) -> Any:
    world = World(Router(), data, **options)
    world.entry.data = {"host": "192.168.1.1"}
    world.coordinator.last_update_success = True
    watch = ra.AddressWatch(world.hass, world.entry)
    world.hass.data[ra._DATA_KEY] = {"gw": watch}
    patches = (
        patch.object(ra, "time", SimpleNamespace(time=lambda: float(NOW))),
        patch.object(ra.network, "async_get_source_ip", AsyncMock(return_value=source)),
    )
    for item in patches:
        item.start()
    return world, watch


@pytest.fixture(autouse=True)
def stop_patches() -> Any:
    yield
    patch.stopall()


async def test_three_checks_in_a_row_make_a_problem() -> None:
    data = poll(entry_with(OTHER), interfaces=[iface(HOME)])
    world, watch = await watched(data)
    told = MagicMock()
    watch.async_add_listener(told)
    for expected in ({}, {}, {"duck1": "wrong_address"}):
        await watch.async_check()
        assert ra.address_reasons(world.hass, "gw", data) == expected
    assert told.call_count == 3
    sensor = (await world.setup())[0]["gw_remote_ddns_status"]
    assert (sensor.native_value, sensor.extra_state_attributes["reason"]) == (
        "problem",
        "wrong_address",
    )
    # the router found a new address: no problem until it is checked again
    data.ddns_status[0]["ip"] = HOME
    assert ra.address_reasons(world.hass, "gw", data) == {}
    await watch.async_check()
    assert watch.verdict(data.ddns_status[0]) == ra.SAME


async def test_behind_another_router_the_service_is_asked() -> None:
    data = poll(entry_with(OTHER), interfaces=[iface("192.168.1.1")])
    _world, watch = await watched(data)
    with patch.object(ra, "async_public_ipv4", AsyncMock(return_value=OTHER)) as ask:
        await watch.async_check()
        assert watch.verdict(data.ddns_status[0]) == ra.SAME
        ask.return_value = None  # no answer: what is known stays
        await watch.async_check()
        assert watch.verdict(data.ddns_status[0]) == ra.SAME
        assert ask.await_count == 2


async def test_the_address_found_is_kept_for_showing_but_not_for_ever() -> None:
    data = poll(entry_with(OTHER), interfaces=[iface("192.168.1.1")])
    world, watch = await watched(data)
    assert watch.public_address() is None
    with patch.object(ra, "async_public_ipv4", AsyncMock(return_value=OTHER)) as ask:
        await watch.async_check()
        assert watch.public_address() == {"ip": OTHER, "checked_at": round(NOW)}
        assert ask.await_count == 1
    late = float(NOW) + ra.PUBLIC_KEEP_S + 1
    with patch.object(ra, "time", SimpleNamespace(time=lambda: late)):
        assert watch.public_address() is None
    world.entry.options = {"ddns_address_check": False}
    assert watch.public_address() is None


@pytest.mark.parametrize("reason", ["elsewhere", "off", "private", "stopped"])
async def test_when_the_service_is_never_asked(reason: str) -> None:
    ip = "192.168.1.2" if reason == "private" else OTHER
    data = poll(entry_with(ip), interfaces=[iface("192.168.1.1")])
    if reason == "stopped":
        data.service_instances = {}
    source = "172.30.0.5" if reason == "elsewhere" else "192.168.1.50"
    _world, watch = await watched(
        data, source, **({"ddns_address_check": False} if reason == "off" else {})
    )
    with patch.object(ra, "async_public_ipv4", AsyncMock()) as ask:
        await watch.async_check()
    ask.assert_not_awaited()


async def test_the_public_address_is_kept_and_only_ipv4_counts() -> None:
    hass = SimpleNamespace(data={})
    for answer, expected in (
        (SimpleNamespace(ip=HOME), HOME),
        (SimpleNamespace(ip="2001:4860:4860::8888"), None),
        (SimpleNamespace(ip="192.168.1.1"), None),
        (None, None),
    ):
        hass.data.clear()
        with (
            patch.object(pi, "async_get_clientsession") as session,
            patch.object(
                pi, "async_detect_location_info", AsyncMock(return_value=answer)
            ) as ask,
        ):
            assert await pi.async_public_ipv4(hass) == expected
            assert await pi.async_public_ipv4(hass) == expected
        assert ask.await_count == 1
        assert session.call_args.kwargs == {"family": pi.socket.AF_INET}


# --- who connects ----------------------------------------------------------------------


def peers(**ages: int | None) -> dict[str, Any]:
    """Device -> seconds since its handshake, None: never."""
    return {
        "peers": [
            {
                "name": name,
                "public_key": f"key-{name}",
                "latest_handshake": "0" if age is None else str(NOW - age),
            }
            for name, age in ages.items()
        ]
    }


def test_coming_and_going() -> None:
    visits = rv.Visits()
    steps = [
        (peers(Handy=20, Laptop=None), []),  # already there at the start
        (peers(Handy=20, Laptop=5), [("connected", "Laptop")]),
        (peers(Handy=400, Laptop=5), []),  # a short sleep is no goodbye
        (peers(Handy=10, Laptop=5), []),
        (peers(Handy=700, Laptop=5), [("disconnected", "Handy")]),
        (peers(Handy=800, Laptop=5), []),
        (peers(Handy=3, Laptop=5), [("connected", "Handy")]),
        ({"peers": None}, []),
        (peers(Handy=3), [("disconnected", "Laptop")]),
    ]
    for instance, expected in steps:
        assert visits.update(instance, 0.0, float(NOW)) == expected
    assert visits.stopped() == [("disconnected", "Handy")]
    assert visits.stopped() == []
    assert visits.update(peers(Handy=3), 0.0, float(NOW)) == [("connected", "Handy")]


async def test_events_carry_the_name_and_no_address() -> None:
    world = World(Router(), poll(interfaces=[wg()]), vpn_events=True)
    world.coordinator.last_update_success = True
    found: list[Any] = []
    with patch.object(rv, "async_track_time_interval") as track:
        rv.async_setup_visits(world.hass, world.entry, found.extend)
    [entity] = found
    entity.async_write_ha_state = MagicMock()
    read = track.call_args.args[1]
    api = world.entry.runtime_data.api
    api.async_read_wireguard = AsyncMock(return_value={"wg0": peers(Handy=None)})
    with patch.object(rv, "time", SimpleNamespace(time=lambda: float(NOW))):
        await read()
        entity.async_write_ha_state.assert_not_called()
        api.async_read_wireguard.return_value = {"wg0": peers(Handy=4)}
        await read()
        assert entity.state_attributes == {
            "event_type": "connected",
            "device": "Handy",
            "tunnel": "wg0",
        }
        api.async_read_wireguard.side_effect = TimeoutError
        await read()
        assert entity.available is False
        api.async_read_wireguard.reset_mock()
        world.coordinator.data = poll(interfaces=[wg(status="down", autostart=False)])
        await read()
    api.async_read_wireguard.assert_not_called()
    assert entity.state_attributes["event_type"] == "disconnected"


async def test_no_event_entity_without_the_option() -> None:
    world = World(Router(), poll(interfaces=[wg()]))
    found: list[Any] = []
    rv.async_setup_visits(world.hass, world.entry, found.extend)
    assert found == []


def test_a_normal_user_does_not_see_until_when_it_is_open() -> None:
    assert "open_until" in vs._ADMIN_TUNNEL
