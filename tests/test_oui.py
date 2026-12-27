"""Manufacturer lookup from the packed IEEE lists (oui.py, oui_data.bin)."""

from __future__ import annotations

import gzip
import importlib.util
import itertools
from datetime import UTC, date
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from custom_components.openwrt_router import oui, topology_ports, weekly_model
from custom_components.openwrt_router.device_tracker import OpenWrtClientTrackerEntity
from custom_components.openwrt_router.topology_switch import build_switch_topology
from tests.test_topology_switch import GW, LAN2, switch
from tests.test_topology_switch_fdb_v1570 import (
    GW_LAN,
    PARENTS,
    ROUTER_MACS,
    ports_of,
    scene,
)

ROOT = Path(__file__).resolve().parents[1]


def _builder():
    spec = importlib.util.spec_from_file_location(
        "build_oui_table", ROOT / "scripts" / "build_oui_table.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _raw() -> bytes:
    return gzip.decompress(oui._DATA_FILE.read_bytes())


def test_shipped_list_is_complete_and_sorted():
    table = oui.OuiTable(_raw())
    assert len(table) > 50_000
    for prefixes in table._prefixes:
        assert all(a < b for a, b in itertools.pairwise(prefixes))


@pytest.mark.parametrize(
    ("prefix", "vendor"),
    [
        ("28:6F:B9", "Nokia Shanghai Bell"),
        ("B8:27:EB", "Raspberry Pi"),
        ("00:0C:29", "VMware"),
        # wrong in the hand-made table before: these are not Google/Apple/LG
        ("A4:C1:38", "Telink Semiconductor (Taipei)"),
        ("3C:A9:F4", "Intel"),
        ("B4:A7:C6", "Servercom (India)"),
    ],
)
def test_known_prefixes(prefix, vendor):
    assert oui.lookup_vendor(f"{prefix}:00:00:01") == vendor
    assert oui.lookup_vendor(f"{prefix}:00:00:01".lower().replace(":", "-")) == vendor


@pytest.mark.parametrize(
    "mac",
    [
        None,
        "",
        "unknown",
        "B8:27:EB",  # not a full address
        "00:00:5E",
        "02:00:00:00:00:01",  # private
        "BA:27:EB:00:00:01",  # private bit set on a known prefix
        "FF:FF:FF:FF:FF:FF",
    ],
)
def test_no_vendor(mac):
    assert oui.lookup_vendor(mac) is None


def test_longest_prefix_wins_and_shared_block_is_no_vendor():
    build = _builder()
    raw = build.pack(
        {
            6: {0x001122: "Wide"},
            7: {0x0011223: "Middle"},
            9: {0x001122334: "Narrow"},
        }
    )
    table = oui.OuiTable(raw)
    assert table.find("001122000000") == "Wide"
    assert table.find("001122300000") == "Middle"
    assert table.find("001122334000") == "Narrow"
    assert table.find("001123000000") is None
    assert build.display_name("IEEE Registration Authority") is None
    assert build.display_name("Private") is None


@pytest.mark.parametrize(
    ("registered", "shown"),
    [
        ("AVM Audiovisuelles Marketing und Computersysteme GmbH", "AVM FRITZ!"),
        ("AVM ELECTRONICS PTE LTD", "AVM Electronics"),
        ("TP-LINK TECHNOLOGIES CO.,LTD.", "TP-Link"),
        ("Hui Zhou Gaoshengda Technology Co.,LTD", "Hui Zhou Gaoshengda Technology"),
        ("Miele & Cie. KG", "Miele & Cie"),
        ("tado GmbH", "tado"),
    ],
)
def test_display_name(registered, shown):
    assert _builder().display_name(registered) == shown


@pytest.mark.parametrize("raw", [b"", b"x" * 40, None])
def test_damaged_file_only_costs_the_manufacturer(tmp_path, monkeypatch, caplog, raw):
    path = tmp_path / "oui_data.bin"
    path.write_bytes(gzip.compress(_raw()[:5000] if raw is None else raw))
    monkeypatch.setattr(oui, "_DATA_FILE", path)
    assert oui._load() is None
    assert "Manufacturer list not readable" in caplog.text
    path.unlink()
    assert oui._load() is None
    monkeypatch.setattr(oui, "_TABLE", None)
    assert oui.lookup_vendor("B8:27:EB:00:00:01") is None


def test_wired_device_on_a_router_port_has_a_vendor():
    result = topology_ports.build_port_connections(
        port_stats=[{"name": "lan1", "up": True}],
        fdb={"b8:27:eb:00:00:01": "lan1", "02:00:00:00:00:01": "lan1"},
        dhcp_leases=None,
        arp_table=None,
    )
    found = result["ports"]["lan1"]["connected_devices"]
    assert sorted(str(d["vendor"]) for d in found) == ["None", "Raspberry Pi"]


def test_nameless_device_on_a_switch_port_is_listed_by_vendor():
    pi, private = "b8:27:eb:00:00:01", "02:00:00:00:d0:09"
    nodes, edges = scene()
    item = {**switch(), "fdb": {GW: 2, GW_LAN: 2, pi: 4, private: 4}}
    result = build_switch_topology(
        nodes,
        edges,
        gateway_id=GW,
        gateway_fdb=LAN2,
        gateway_trunk_map=None,
        switches=[item],
        router_macs=ROUTER_MACS,
        client_parents=PARENTS,
        vendor_of=oui.lookup_vendor,
    )
    port = ports_of(result)[4]
    assert port["devices"] == [{"name": None, "ip": None, "vendor": "Raspberry Pi"}]
    assert port["unknown_mac_count"] == 2
    assert "b8:27" not in str(port).lower()  # the switch node carries no MAC


def test_weekly_report_names_the_vendor():
    ledger = weekly_model.Ledger()
    start = date(2026, 12, 21)
    ts = weekly_model.day_begin(start, UTC) + 60
    for mac in ("B8:27:EB:00:00:01", "02:00:00:00:00:01"):
        ledger.add_new_device({"ts": ts, "mac": mac, "router": "r"})
    report = weekly_model.build_report(
        ledger, start, now=ts + 60, tz=UTC, names={"r": "Router"}
    )
    found = {d["mac"]: d["vendor"] for d in report["new_devices"]["items"]}
    assert found == {"B8:27:EB:00:00:01": "Raspberry Pi", "02:00:00:00:00:01": None}
    assert "vendor" not in ledger.to_dict()["new_devices"][0]  # looked up, not stored


def test_tracker_attribute(mock_coordinator, mock_config_entry):
    tracker = OpenWrtClientTrackerEntity(
        mock_coordinator, mock_config_entry, "B8:27:EB:00:00:01"
    )
    tracker.hass = None
    tracker._find_client = MagicMock(return_value=(None, None))
    assert tracker.extra_state_attributes["vendor"] == "Raspberry Pi"
    assert tracker.name == "B8:27:EB:00:00:01"  # entity names stay as they are
