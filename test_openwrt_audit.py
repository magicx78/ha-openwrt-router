"""Gezielte Regressionstests für magicx78/ha-openwrt-router, Referenz 7c1f1cc.

Im Projekt mit den Testabhängigkeiten der CI ausführen:
python -m pytest -q /pfad/zu/test_openwrt_audit.py --tb=short
Alle Daten sind synthetisch. Kein Zugriff auf Home Assistant oder Router im Netz.
Fehlschläge markieren die im Prüfbericht beschriebenen Soll-Ist-Abweichungen.
"""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace as NS
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from homeassistant.config_entries import ConfigEntryState

from custom_components.openwrt_router import (
    dhcp_engine,
    fw_engine,
    lamp_model,
    port_openings_views,
    usage_model,
    usage_views,
    weekly_model,
)
from custom_components.openwrt_router import (
    internet_help as help_module,
)
from custom_components.openwrt_router import (
    topology_mesh as mesh,
)
from custom_components.openwrt_router.internet_log import InternetLog
from custom_components.openwrt_router.topology_diagnostic import router_node_id


def entry(key, host, mac, connected):
    data = NS(
        router_info={"mac": mac, "hostname": key},
        wan_status={"wan_found": True, "connected": connected, "proto": "dhcp"},
        clients=[],
        arp_table={},
        dhcp_leases={},
    )
    coordinator = NS(last_update_success=True, data=data)
    return NS(
        entry_id=key,
        title=key,
        source="user",
        disabled_by=None,
        state=ConfigEntryState.LOADED,
        data={"host": host},
        runtime_data=NS(coordinator=coordinator),
    )


def fake_hass(entries):
    return NS(data={}, config_entries=NS(async_entries=lambda _: entries))


def topology_fleet(entries):
    return [
        (
            router_node_id(e.runtime_data.coordinator.data.router_info, e.data["host"]),
            e.data["host"],
            e.runtime_data.coordinator.data,
        )
        for e in entries
    ]


@pytest.mark.parametrize("view", ["usage", "openings", "help", "dhcp", "firewall"])
def test_known_gateway_keeps_its_role_after_wan_loss(view):
    ap = entry("a-ap", "192.0.2.2", "02:00:00:00:00:02", False)
    gw = entry("z-gw", "192.0.2.1", "02:00:00:00:00:01", True)
    entries = [ap, gw]
    with patch.dict(mesh._GATEWAY_MEMORY, {}, clear=True):
        mesh._remember_gateways(topology_fleet(entries), "2026-12-30T12:00:00Z")
        gw.runtime_data.coordinator.data.wan_status["connected"] = False
        topology = mesh._resolve_router_roles(
            topology_fleet(entries), mesh._GATEWAY_MEMORY
        )
        assert topology["02:00:00:00:00:01"] == "gateway"
        if view == "dhcp":
            chosen = sorted(
                dhcp_engine.Dhcp(fake_hass(entries), store=NS())._gateways()
            )
        elif view == "firewall":
            chosen = sorted(
                fw_engine.Firewall(fake_hass(entries), store=NS())._gateways()
            )
        elif view == "usage":
            chosen = usage_views._gateways(entries)
        elif view == "openings":
            loaded = [(e, e.runtime_data.coordinator) for e in entries]
            chosen = [e.entry_id for e, _ in port_openings_views._gateways(loaded)]
        else:
            chosen = [
                r.entry.entry_id
                for r in help_module._routers(fake_hass(entries))
                if r.main
            ]
        assert chosen == ["z-gw"]


@pytest.mark.parametrize("fresh", [True, False])
def test_weak_signal_requires_current_reading(fresh):
    ap = entry("ap", "192.0.2.2", "02:00:00:00:00:02", False)
    c = ap.runtime_data.coordinator
    c.last_update_success = fresh
    c.data.clients = [
        {"ip": "192.0.2.50", "mac": "02:00:00:00:00:03", "ssid": "Test", "signal": -87}
    ]
    with patch.object(help_module, "is_cloud_connection", return_value=False):
        device = help_module.find_device(fake_hass([ap]), "192.0.2.50", None)
    home = help_module.House(
        routers=(help_module.RouterFact("ap", False, True),),
        ha_ms=15,
        wifi_on=True,
        dns_ok=True,
    )
    result = help_module.conclude(home, device)
    assert (result["cause"] == "weak") is fresh, result


@pytest.mark.parametrize("answered", [True, False])
def test_light_does_not_confirm_unmeasured_internet(answered):
    log = InternetLog()
    for t in (1000.0, 1060.0):
        log.gateway_ok("gw", t, wan_up=True)
        log.sample(t, answered, 180)
    code, since = log.state_at(1060)
    light = lamp_model.assess(
        lamp_model.Facts(
            routers=("gw",),
            main=("gw",),
            internet=code,
            internet_since=since,
        )
    )
    if answered:
        assert light and light.colour == lamp_model.GREEN
    else:
        assert log.report(1000, 1060, 1060)["now"] == "unmeasured"
        assert not light or light.colour != lamp_model.GREEN, (code, light)


def test_closed_incident_ends_exactly_at_week_boundary():
    start = date(2026, 12, 28)
    t = weekly_model.day_begin(start, UTC)
    ledger = weekly_model.Ledger()
    ledger.watch(start, t + 60, 60, {"gw": True}, incidents=True, devices=1)
    ledger.note_episodes(
        [
            {
                "key": "ap:0",
                "type": "ap_down",
                "severity": "critical",
                "routers": ["gw"],
                "start": t - 60,
                "end": t,
                "drop": False,
            }
        ],
        t + 60,
    )
    result = weekly_model.build_report(
        ledger, start, now=t + 60, tz=UTC, names={"gw": "GW"}
    )
    assert result["incidents"]["items_total"] == 0, result["incidents"]


@pytest.mark.parametrize(
    ("day", "hours", "expected"),
    [
        (date(2026, 3, 29), 19, True),
        (date(2026, 10, 25), 19.5, False),
        (date(2026, 12, 29), 20, True),
    ],
)
def test_80_percent_of_local_day(day, hours, expected):

    tz = ZoneInfo("Europe/Berlin")
    tomorrow = day + timedelta(days=1)
    seconds = (
        datetime.combine(tomorrow, datetime.min.time(), tz).timestamp()
        - datetime.combine(day, datetime.min.time(), tz).timestamp()
    )
    assert (hours * 3600 >= seconds * 0.8) is expected
    days = {
        day.isoformat(): {"routers": {"gw": {"wan": hours * 3600, "rx": 3, "tx": 1}}}
    }
    row = usage_model.day_rows(days, ["gw"], tomorrow)[-2]
    assert row["complete"] is expected, row
