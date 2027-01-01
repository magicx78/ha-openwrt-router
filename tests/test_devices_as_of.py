"""The snapshot says how old the list of connected devices is.

The list is as old as the oldest poll of a router that answers
(docs/status-claims.md, "Alte Daten"). A router without an answer does not
count: its devices are marked as old one by one.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from custom_components.openwrt_router.topology_mesh import build_mesh_snapshot
from tests.test_topology_roles import (
    GW_IP,
    GW_MAC,
    LAN_POOL,
    NO_WAN,
    _fake_entry,
    _fake_hass,
    _lan_iface,
    _router,
    _wan_up,
)

NOW = datetime(2027, 1, 1, 12, 0, 0, tzinfo=UTC)
AP_MAC, AP_IP = "02:00:00:00:00:02", "192.0.2.2"


def _snapshot(gw_age: float | None, ap_age: float | None, *, ap_online: bool = True):
    gw = _router(
        GW_MAC,
        "gw",
        wan_status=_wan_up(),
        dhcp_pools=[LAN_POOL],
        network_interfaces=[_lan_iface(GW_IP)],
        dhcp_leases={AP_MAC.upper(): {"ip": AP_IP, "hostname": "ap"}},
    )
    ap = _router(AP_MAC, "ap", wan_status=NO_WAN)
    for data, age in ((gw, gw_age), (ap, ap_age)):
        data.last_seen = None if age is None else NOW - timedelta(seconds=age)
    entries = [
        _fake_entry("e1", GW_IP, gw, online=True),
        _fake_entry("e2", AP_IP, ap, online=ap_online),
    ]
    return build_mesh_snapshot(_fake_hass(entries))


def test_the_oldest_poll_of_an_answering_router_counts() -> None:
    meta = _snapshot(20, 280)["meta"]
    assert meta["devices_as_of"] == (NOW - timedelta(seconds=280)).isoformat()
    assert (
        _snapshot(70, 5)["meta"]["devices_as_of"]
        == (NOW - timedelta(seconds=70)).isoformat()
    )


def test_a_router_without_an_answer_does_not_make_the_list_older() -> None:
    meta = _snapshot(20, 4000, ap_online=False)["meta"]
    assert meta["devices_as_of"] == (NOW - timedelta(seconds=20)).isoformat()


def test_without_a_time_nothing_is_claimed() -> None:
    assert "devices_as_of" not in _snapshot(None, None)["meta"]
    # one router with a time: that one is what is known
    meta = _snapshot(None, 30)["meta"]
    assert meta["devices_as_of"] == (NOW - timedelta(seconds=30)).isoformat()


# --- short losses since the last full hour before this one --------------------


class _History:
    def __init__(self, drops: dict[str, list[tuple[int, str, int]]], since=None):
        self._drops, self.drops_since = drops, since

    def drops(self, mac: str, first: int) -> list[tuple[int, str, int]]:
        return [row for row in self._drops.get(mac, []) if row[0] >= first]


def _marked(monkeypatch, history: _History | None, *, enabled: bool = True):
    from types import SimpleNamespace

    from custom_components.openwrt_router import client_engine, topology_mesh

    cs = history and SimpleNamespace(settings={"enabled": enabled}, history=history)
    monkeypatch.setattr(client_engine, "async_get_client_engine", lambda _hass: cs)
    monkeypatch.setattr(topology_mesh.time, "time", lambda: NOW.timestamp() + 1500)
    nodes = [
        {"type": "client", "attributes": {"mac": "02:00:00:00:00:aa"}},
        {"type": "client", "attributes": {"mac": "02:00:00:00:00:bb"}},
        {"type": "router", "attributes": {"mac": "02:00:00:00:00:aa"}},
    ]
    topology_mesh._apply_recent_drops(object(), nodes)
    return [node["attributes"].get("recent_drops") for node in nodes]


HOUR = int(NOW.timestamp() // 3600)


def test_short_losses_of_this_hour_and_the_one_before_are_counted(monkeypatch) -> None:
    history = _History(
        {
            "02:00:00:00:00:AA": [
                (HOUR - 2, "ap", 9),  # too old
                (HOUR - 1, "ap", 2),
                (HOUR, "gw", 1),
            ]
        }
    )
    first, second, router = _marked(monkeypatch, history)
    assert first == {
        "count": 3,
        "since": (NOW - timedelta(hours=1)).isoformat(),
    }
    # a device without a loss gets no mark, a router never
    assert second is None and router is None


def test_counting_that_began_later_is_named_as_the_start(monkeypatch) -> None:
    began = NOW.timestamp() + 600
    history = _History({"02:00:00:00:00:BB": [(HOUR, "ap", 1)]}, since=began)
    _first, second, _router_node = _marked(monkeypatch, history)
    assert second == {
        "count": 1,
        "since": (NOW + timedelta(seconds=600)).isoformat(),
    }


def test_without_the_module_nothing_is_marked(monkeypatch) -> None:
    history = _History({"02:00:00:00:00:AA": [(HOUR, "ap", 4)]})
    assert _marked(monkeypatch, history, enabled=False) == [None, None, None]
    assert _marked(monkeypatch, None) == [None, None, None]
