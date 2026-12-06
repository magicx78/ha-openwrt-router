"""Which port_stats entries are sockets on the device ("jack").

The router card of 1.59.0 drew every entry of ``port_stats`` as a port. On a
real Cudy WR3000 gateway ``network.device status {}`` also reports the DSA
conduit (eth0), the Wi-Fi interfaces and the WireGuard tunnel, so the card
showed twelve ports instead of four. The shape below is taken from that
router on 2026-12-06 (fields the rule does not read are left out).

Rule: devtype "dsa" is a socket; devtype "ethernet" is one unless a DSA port
names it as its conduit; netifd sends Wi-Fi and tunnels without a devtype.
"""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from custom_components.openwrt_router.topology_diagnostic import _slim_port_stats


def _dev(devtype: str | None, speed: str | None = None, **extra) -> dict:
    dev: dict = {"up": True, "carrier": True, "statistics": {}, **extra}
    if devtype is not None:
        dev["devtype"] = devtype
    if speed is not None:
        dev["speed"] = speed
    return dev


# Cudy WR3000 v1 gateway, OpenWrt 25.12 (2026-12-06)
GATEWAY_DEVICES = {
    "br-lan": _dev("bridge", "1000F"),
    "br-lan.10": _dev("vlan", "1000F"),
    "eth0": _dev("ethernet", "2500F"),
    "lan1": _dev("dsa", "1000F", conduit="eth0"),
    "lan2": _dev("dsa", "1000F", conduit="eth0"),
    "lan3": _dev("dsa", "1000F", conduit="eth0"),
    "lo": _dev(None),
    "phy0-ap0": _dev(None, external=True),
    "phy0-ap1": _dev(None, external=True),
    "phy1-ap0": _dev(None, external=True),
    "wan": _dev("dsa", "1000F", conduit="eth0"),
    "wg0": _dev(None),
}

# FRITZ!WLAN Repeater 1750E: no switch, eth0 is the only socket
REPEATER_DEVICES = {
    "br-lan": _dev("bridge"),
    "eth0": _dev("ethernet", "1000F"),
    "lo": _dev(None),
    "phy1-ap0": _dev(None),
}


async def _ports(mock_api, devices: dict) -> dict[str, bool]:
    mock_api._call = AsyncMock(side_effect=AssertionError("no router call"))
    ports = await mock_api.get_port_stats(device_status=devices)
    return {p["name"]: p["jack"] for p in ports}


@pytest.mark.asyncio
async def test_gateway_sockets_are_wan_and_lan_only(mock_api):
    jacks = await _ports(mock_api, GATEWAY_DEVICES)
    assert sorted(n for n, j in jacks.items() if j) == ["lan1", "lan2", "lan3", "wan"]
    # still reported (port sensors keep their unique_ids), but not as sockets
    for name in ("eth0", "phy0-ap0", "phy0-ap1", "phy1-ap0", "wg0"):
        assert jacks[name] is False, name


@pytest.mark.asyncio
async def test_repeater_eth0_is_its_socket(mock_api):
    jacks = await _ports(mock_api, REPEATER_DEVICES)
    assert jacks == {"eth0": True, "phy1-ap0": False}


@pytest.mark.asyncio
async def test_older_netifd_names_the_conduit_master(mock_api):
    devices = {
        "eth0": _dev("ethernet"),
        "lan1": _dev("dsa", "1000F", master="eth0"),
    }
    assert await _ports(mock_api, devices) == {"eth0": False, "lan1": True}


def test_snapshot_carries_the_flag_and_none_for_old_data():
    rows = _slim_port_stats(
        [
            {"name": "wan", "up": True, "jack": True},
            {"name": "wg0", "up": True, "jack": False},
            {"name": "lan1", "up": True},
        ]
    )
    assert {r["name"]: r["jack"] for r in rows} == {
        "wan": True,
        "wg0": False,
        "lan1": None,
    }


@pytest.mark.asyncio
async def test_reply_without_any_devtype_leaves_the_decision_to_the_panel(mock_api):
    devices = {"eth0": _dev(None, "1000F"), "phy0-ap0": _dev(None)}
    assert await _ports(mock_api, devices) == {"eth0": None, "phy0-ap0": None}


@pytest.mark.asyncio
async def test_virtual_ethernet_netdevs_are_no_sockets(mock_api):
    devices = {
        "eth0": _dev("ethernet", "1000F"),
        "eth1": _dev("ethernet", "1000F"),
        "ifb-eth0": _dev("ethernet"),
        "veth0": _dev("ethernet"),
    }
    assert await _ports(mock_api, devices) == {
        "eth0": True,
        "eth1": True,
        "ifb-eth0": False,
        "veth0": False,
    }


def test_snapshot_link_follows_carrier_not_interface_state():
    # aP3 (2026-12-06): unplugged lan2/lan3 report up=True, carrier=False
    rows = _slim_port_stats(
        [
            {"name": "wan", "up": True, "carrier": True, "speed_mbps": 1000},
            {"name": "lan2", "up": True, "carrier": False, "speed_mbps": None},
            {"name": "lan3", "up": True},
        ]
    )
    by_name = {r["name"]: (r["up"], r["link_up"]) for r in rows}
    assert by_name == {
        "wan": (True, True),
        "lan2": (False, False),
        # no carrier field (older data): interface state is all there is
        "lan3": (True, True),
    }
