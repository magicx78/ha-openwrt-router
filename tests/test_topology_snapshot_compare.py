"""Stored topology snapshots for the "Vorher / Nachher" comparison.

The panel compares a stored snapshot with the live state by client MAC. The
snapshot must therefore hold the gateway's WLAN clients under ``clients``
(``routers`` was a misleading name the panel mixed up with access points)
and must not hold entries without a MAC. All values are invented.
"""

from __future__ import annotations

from custom_components.openwrt_router.coordinator import build_topology_snapshot


def test_snapshot_lists_clients_by_mac() -> None:
    snap = build_topology_snapshot(
        [
            {"mac": "02:00:00:00:00:01", "hostname": "sensor-a", "ip": "192.0.2.10"},
            {"mac": "02:00:00:00:00:02", "ip": "192.0.2.11"},
        ],
        wan_connected=True,
        ts=1000,
    )
    assert snap["ts"] == 1000
    assert snap["wan_connected"] is True
    assert "routers" not in snap
    assert snap["clients"] == [
        {"id": "02:00:00:00:00:01", "hostname": "sensor-a", "ip": "192.0.2.10"},
        {"id": "02:00:00:00:00:02", "hostname": "", "ip": "192.0.2.11"},
    ]
    assert snap["client_count"] == 2


def test_snapshot_skips_entries_without_mac() -> None:
    snap = build_topology_snapshot(
        [
            {"mac": "", "hostname": "", "ip": ""},
            {"hostname": "no-mac"},
            {"mac": None},
            "not-a-dict",
            {"mac": "02:00:00:00:00:03"},
        ],
        wan_connected=False,
        ts=1,
    )
    assert [c["id"] for c in snap["clients"]] == ["02:00:00:00:00:03"]
    assert snap["client_count"] == 1
