"""Which differences between two routers are normal."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from custom_components.openwrt_router.config_fleet_compare import (
    pick_version,
    usual_difference,
)


@pytest.mark.parametrize(
    ("config", "section_type", "option", "usual"),
    [
        ("system", "system", "hostname", True),
        ("system", "led", None, True),
        ("system", "system", "timezone", False),
        ("network", "interface", "ipaddr", True),
        ("network", "interface", "netmask", False),
        ("network", "interface", None, False),  # one router has a network more
        ("network", "switch_vlan", None, True),
        ("wireless", "wifi-device", "channel", True),
        ("wireless", "wifi-device", "country", False),
        ("wireless", "wifi-iface", "key", False),
        ("wireless", "wifi-iface", "encryption", False),
        ("dhcp", "host", None, True),
        ("dhcp", "dhcp", "ignore", False),
        ("firewall", "rule", None, False),
        ("dropbear", "dropbear", "PasswordAuth", False),
        ("uhttpd", "uhttpd", "cert", True),
        (None, None, None, False),
        ("network", "interface", 5, False),
    ],
)
def test_usual_difference(config, section_type, option, usual):
    assert usual_difference(config, section_type, option) is usual


def record(day: int, *, usable: bool = True, artifacts: tuple[str, ...] = ("uci",)):
    return SimpleNamespace(
        created_at=datetime(2026, 12, day, tzinfo=UTC),
        usable=usable,
        artifacts=dict.fromkeys(artifacts),
    )


def test_pick_version_takes_the_newest_readable_one():
    old, new = record(1), record(5)
    assert pick_version([old, new, record(9, usable=False)]) is new
    assert pick_version([old, record(9, artifacts=("archive",))]) is old
    assert pick_version([record(9, artifacts=())]) is None
