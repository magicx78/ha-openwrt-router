"""Built-in collector of the Security Center and its new sources.

The coordinator reads every router's log once per poll; the center takes the
fresh lines from there. All routers here are simulated: lines, addresses
(documentation ranges) and MACs (locally administered) are invented. The line
forms were seen on OpenWrt 25.12.7 in a virtual machine.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
import voluptuous as vol
from test_client_engine import T0, client, data, setup
from test_net_engine import make_hass
from test_security_center import (
    M1,
    M2,
    RID1,
    center_for,
    disks,  # noqa: F401 - fixture
    sec_disk,
)

from custom_components.openwrt_router import topology_mesh
from custom_components.openwrt_router.const import DATA_SECURITY_CENTER
from custom_components.openwrt_router.log_parser import LogCursor
from custom_components.openwrt_router.security_center import (
    REASON_LOG_NOT_READ,
    merge_settings,
    settings_from_store,
)
from custom_components.openwrt_router.security_logfmt import parse_luci_login
from custom_components.openwrt_router.security_logsrc import KeyAssigner
from custom_components.openwrt_router.security_polllog import (
    AUTH_KINDS,
    LOG_KINDS,
    poll_records,
    zone_offset,
)
from custom_components.openwrt_router.wifi_neighbours import foreign_with_own_name

ROOT = Path(__file__).parents[1] / "custom_components" / "openwrt_router"
HOME = "192.168.1.50"
PUBLIC = "198.51.100.7"


def entry(msg: str, ts: float, *, n: int = 1, kernel: bool = False) -> dict[str, Any]:
    """One ``log read`` entry (kernel lines have ``source`` 0)."""
    return {
        "msg": msg,
        "id": n,
        "priority": 38,
        "source": 0 if kernel else 1,
        "time": int(ts * 1000),
    }


def ssh_failed(ts: float, src: str = HOME, n: int = 1) -> dict[str, Any]:
    return entry(
        f"dropbear[{900 + n}]: Bad password attempt for 'root' from {src}:{40000 + n}",
        ts,
        n=n,
    )


def ssh_ok(ts: float, src: str = HOME, n: int = 1) -> dict[str, Any]:
    return entry(
        f"dropbear[{900 + n}]: Password auth succeeded for 'root' from {src}:{40000 + n}",
        ts,
        n=n,
    )


def web(ts: float, result: str, src: str = HOME, n: int = 1) -> dict[str, Any]:
    return entry(
        f"dispatcher.uc: luci: {result} login on / for root from {src}", ts, n=n
    )


def blocked(ts: float, port: int, n: int = 1) -> dict[str, Any]:
    return entry(
        f"[  {n}.123456] reject guest in: IN=br-guest OUT= SRC=192.0.2.90 "
        f"DST=192.0.2.1 PROTO=TCP SPT={5000 + n} DPT={port}",
        ts,
        n=n,
        kernel=True,
    )


class Router:
    """Simulated polls of one entry through the real engine."""

    def __init__(self, center: Any, engine: Any, entry_id: str = "r1") -> None:
        self.center, self.engine, self.entry_id = center, engine, entry_id

    def poll(
        self,
        now: float,
        *lines: dict[str, Any],
        clients: list[dict[str, Any]] | None = None,
        missed: int = 0,
        **more: Any,
    ) -> None:
        found = data(clients or [], new_log_lines=tuple(lines), uptime=5000, **more)
        found.new_log_batch = replace(
            found.new_log_batch, missed=missed, fetched_at=now
        )
        self.center._entries[self.entry_id].data = found
        self.engine.ingest(self.entry_id, found, now, interval=60)


async def running(disks: Any, *entries: str) -> tuple[Any, list[Router]]:  # noqa: F811
    hass = make_hass()
    engine, _cs = await setup(hass, *entries)
    center = await center_for(hass, *entries)
    return center, [Router(center, engine, e) for e in entries]


def found(center: Any, detector: str) -> list[dict[str, Any]]:
    return [
        i
        for i in center.overview(now=center._now())["incidents"]
        if i["detector"] == detector
    ]


def status_of(center: Any, source: str, now: float) -> dict[str, Any]:
    rows = center.overview(now=now)["log_path"]["status"]
    return next(s for s in rows if s["source"].endswith(source))


# --- lines -> records ---------------------------------------------------------------


def records(*lines: dict[str, Any], kinds: tuple[str, ...] = AUTH_KINDS + LOG_KINDS):
    return poll_records(
        lines, router=RID1, recv=T0, assigner=KeyAssigner(), kinds=kinds
    )


def test_poll_lines_become_records_of_the_right_kind() -> None:
    recs = records(
        ssh_failed(T0 - 30),
        web(T0 - 20, "failed"),
        web(T0 - 10, "accepted"),
        blocked(T0 - 5, 22),
        entry("netifd: Interface 'lan' is now up", T0),
        "no mapping",
        {"msg": 5},
    )
    assert [r.kind for r in recs][:3] == [
        "auth.ssh_failed",
        "auth.web_failed",
        "auth.web_ok",
    ]
    assert recs[3].kind.startswith("fw.") and recs[3].fields["dpt"] == 22
    assert len(recs) == 4
    assert recs[0].ts == T0 - 30 and recs[0].fields["src"] == HOME
    assert not records(blocked(T0, 22), kinds=AUTH_KINDS)


def test_a_program_cannot_pose_as_the_kernel_or_as_another_sender() -> None:
    forged = entry("kernel: [ 1.0] reject guest in: IN=x SRC=192.0.2.9 DST=1.1.1.1", T0)
    assert records(forged) == []
    # the user name is typed by whoever logs in: the last " from " counts
    kind, fields = parse_luci_login(
        "luci: failed login on / for x from 198.51.100.1 from 192.0.2.9"
    )
    assert kind == "auth.web_failed" and fields["src"] == "192.0.2.9"


def test_a_wrong_router_clock_is_marked_not_believed() -> None:
    (late,) = records(ssh_failed(T0 - 90_000))
    assert late.ts == T0 and late.fields["ts_estimated"] is True


@pytest.mark.parametrize(
    ("ahead", "expected"),
    [(3600, 3600.0), (3612, 3600.0), (-12600, -12600.0), (20700, 20700.0), (0, 0.0)],
)
def test_zone_offset_follows_the_quarter_hours(ahead: float, expected: float) -> None:
    assert zone_offset(T0 + ahead, T0) == expected


@pytest.mark.parametrize("bad", [None, "x", True, T0 + 86_400, T0 + 3600 + 400])
def test_an_implausible_clock_gives_no_offset(bad: Any) -> None:
    assert zone_offset(bad, T0) is None


def test_the_log_cursor_hands_on_only_the_lines_the_center_reads() -> None:
    cursor = LogCursor()
    first = cursor.ingest([ssh_failed(T0, n=1)])
    assert first.baseline and first.raw == ()  # history of before is no news
    second = cursor.ingest(
        [
            ssh_failed(T0, n=1),
            entry("netifd: Interface 'lan' is now up", T0, n=2),
            ssh_failed(T0, n=3),
        ]
    )
    assert [e["id"] for e in second.raw] == [3]


# --- logins to the router ------------------------------------------------------------


async def test_repeated_wrong_passwords_are_a_warning(disks) -> None:  # noqa: F811
    center, (router,) = await running(disks, "r1")
    router.poll(T0, *[ssh_failed(T0 - 40 + n, n=n) for n in range(1, 5)])
    assert found(center, "admin_login_repeat") == []  # four: somebody mistyped
    router.poll(T0 + 60, web(T0 + 30, "failed", n=9))
    (hint,) = found(center, "admin_login_repeat")
    assert hint["severity"] == "warning" and hint["router_id"] == RID1
    assert "login_failures=5" in hint["evidence"]
    assert "via=ssh+web" in hint["evidence"]
    assert "from_internet=False" in hint["evidence"]


async def test_mistyped_and_then_in_is_only_an_information(disks) -> None:  # noqa: F811
    center, (router,) = await running(disks, "r1")
    lines = [ssh_failed(T0 - 40 + n, n=n) for n in range(1, 7)]
    router.poll(T0, *lines, ssh_ok(T0 - 10, n=20))
    (hint,) = found(center, "admin_login_repeat")
    assert hint["severity"] == "info" and "connected_after=True" in hint["evidence"]


async def test_a_login_from_the_internet_is_a_warning_one_from_home_is_not(
    disks,  # noqa: F811
) -> None:
    center, (router,) = await running(disks, "r1")
    router.poll(T0, ssh_ok(T0 - 10), web(T0 - 5, "accepted", n=2))
    assert found(center, "admin_login_public") == []
    router.poll(T0 + 60, ssh_ok(T0 + 50, src=PUBLIC, n=3))
    (hint,) = found(center, "admin_login_public")
    assert hint["severity"] == "warning"


async def test_the_same_poll_answer_counts_once(disks) -> None:  # noqa: F811
    center, (router,) = await running(disks, "r1")
    lines = [ssh_failed(T0 - 40 + n, n=n) for n in range(1, 4)]
    router.poll(T0, *lines)
    center._feed_poll_log(RID1, SimpleNamespace(router="r1"), T0 + 1)
    assert center.counters["poll_log_records"] == 3
    assert found(center, "admin_login_repeat") == []


# --- firewall and DNS lines -----------------------------------------------------------


async def test_the_collector_needs_no_setting_and_no_socket(disks) -> None:  # noqa: F811
    center, (router,) = await running(disks, "r1")
    before = status_of(center, "firewall_log", T0)
    assert before["reason"] == REASON_LOG_NOT_READ
    router.poll(T0, *[blocked(T0 - 40 + n, 22, n=n) for n in range(1, 25)])
    assert center.syslog is None
    assert status_of(center, "firewall_log", T0)["availability"] == "available"
    (hint,) = found(center, "fw_mgmt_access")
    assert hint["router_id"] == RID1 and hint["from_logs"] is True


async def test_without_log_path_only_logins_are_read(disks) -> None:  # noqa: F811
    center, (router,) = await running(disks, "r1")
    center.settings = merge_settings(center.settings, {"log_path": "off"})
    lines = [blocked(T0 - 40 + n, 22, n=n) for n in range(1, 25)]
    router.poll(T0, *lines, *[ssh_failed(T0 - 9, n=30 + n) for n in range(5)])
    assert found(center, "fw_mgmt_access") == []
    assert len(found(center, "admin_login_repeat")) == 1


async def test_overwritten_lines_are_admitted(disks) -> None:  # noqa: F811
    center, (router,) = await running(disks, "r1")
    router.poll(T0, blocked(T0 - 5, 22), missed=40)
    rows = {d["id"]: d for d in center.detections_view(now=T0)["detections"]}
    assert "log_gap" in rows["fw_blocked"]["limitations"]
    assert center.counters["poll_log_gaps"] == 1


def test_a_stored_choice_stays() -> None:
    assert settings_from_store({"enabled": True, "log_path": "off"})["log_path"] == (
        "off"
    )
    assert settings_from_store({"enabled": True})["log_path"] == "collector"


# --- syslog receiver -------------------------------------------------------------------


def test_the_receiver_address_must_be_an_address() -> None:
    base = settings_from_store({})
    assert merge_settings(base, {"syslog_host": "192.0.2.5"})["syslog_host"] == (
        "192.0.2.5"
    )
    for bad in ("ha.example.org", "", 5, "224.0.0.1"):
        with pytest.raises(vol.Invalid):
            merge_settings(base, {"syslog_host": bad})


async def test_only_an_administrator_sees_the_receiver_address(disks) -> None:  # noqa: F811
    center = await center_for(make_hass(), "r1")
    center.settings = merge_settings(center.settings, {"syslog_host": "192.0.2.5"})
    assert center.settings_view(admin=True)["settings"]["syslog_host"] == "192.0.2.5"
    assert center.settings_view(admin=False)["settings"]["syslog_host"] is None


async def test_the_zone_of_a_router_reaches_the_receiver(disks) -> None:  # noqa: F811
    center, (router,) = await running(disks, "r1")
    router.poll(T0, localtime=T0 + 7200, localtime_at=T0)
    assert center._tz_offsets == {RID1: 7200.0}
    router.poll(T0 + 60, localtime=None, localtime_at=None)
    assert center._tz_offsets == {RID1: 7200.0}  # the last known one stays


# --- one MAC at two routers -------------------------------------------------------------


async def test_one_mac_at_two_routers_only_after_a_long_time(disks) -> None:  # noqa: F811
    center, (one, two) = await running(disks, "r1", "r2")
    for k in range(20):
        now = T0 + k * 60
        one.poll(now, clients=[client(M1), client(M2)])
        # M2 moves: gone from the second router half the time
        there = [client(M1)] + ([client(M2)] if k % 10 < 5 else [])
        two.poll(now + 1, clients=there)
        if k == 10:
            assert center.counters["same_mac_seen"] == 0
    assert center.counters["same_mac_seen"] == 1
    devices = center.overview(now=T0)["devices"]
    assert sorted(d["indicators"] for d in devices) == [[], ["mac_spoof"]]
    assert found(center, "trust_suspicious") == []  # one indicator is no hint


# --- port openings ----------------------------------------------------------------------


def opening(port: int, risk: str = "high", origin: str = "redirect", **kw: Any) -> Any:
    return {
        "risk": risk,
        "origin": origin,
        "protocols": ["tcp"],
        "outside_ports": str(port),
        "inside_ports": str(port),
        "target": "device",
        "ip": "192.0.2.20",
        "service": {"name": "RDP"},
        **kw,
    }


def report(*openings: Any, state: str = "ok") -> dict[str, Any]:
    return {"state": state, "openings": list(openings)}


async def test_a_new_opening_is_reported_a_known_one_is_not(disks) -> None:  # noqa: F811
    center = await center_for(make_hass(), "r1")
    center.note_openings("r1", report(opening(3389)))
    assert found(center, "port_opening_new") == []  # the first reading learns
    center.note_openings("r1", report(opening(3389), opening(23)))
    (hint,) = found(center, "port_opening_new")
    assert hint["severity"] == "warning" and "risk=high" in hint["evidence"]
    center.note_openings("r1", report(opening(3389), opening(23)))
    center.note_openings("r1", report(opening(3389), opening(51820, "low")))
    assert center.counters["openings_new"] == 1
    assert "192.0.2.20" not in str(sec_disk(disks).data)  # only keyed ids


async def test_an_unreadable_list_forgets_nothing(disks) -> None:  # noqa: F811
    center = await center_for(make_hass(), "r1")
    center.note_openings("r1", report(opening(3389)))
    known = dict(center.openings)
    center.note_openings("r1", report(state="unreadable"))
    center.note_openings("r1", None)
    assert center.openings == known
    center.note_openings("r1", report(opening(3389)))
    assert found(center, "port_opening_new") == []


# --- foreign station with an own network name ----------------------------------------------


def test_only_foreign_stations_with_an_own_name_leave_the_scan() -> None:
    own = frozenset({("00", "5e", "10", "01")})
    results = [
        {"ssid": "home", "bssid": "02:00:5E:10:01:07", "signal": -40},  # ours
        {"ssid": "home", "bssid": "02:aa:bb:cc:dd:01", "signal": -60},
        {"ssid": "home", "bssid": "06:aa:bb:cc:dd:02", "signal": -61},  # same device
        {"ssid": "neighbour", "bssid": "02:11:22:33:44:55", "signal": -50},
        "damaged",
    ]
    assert foreign_with_own_name(results, own, frozenset({"home"})) == [
        ("aa:bb:cc:dd", -60)
    ]


async def test_a_foreign_station_is_an_information(disks) -> None:  # noqa: F811
    center = await center_for(make_hass(), "r1")
    assert center.wants_scan is True
    center.note_scan("r1", [("aa:bb:cc:dd", -60)])
    (hint,) = found(center, "own_ssid_foreign")
    assert hint["severity"] == "info" and hint["evidence"] == ["signal=-60"]
    assert "aa:bb:cc:dd" not in str(center.incidents)
    center.deactivate()
    assert center.wants_scan is False


# --- topology marks ---------------------------------------------------------------------------


async def test_topology_marks_name_only_open_warnings(disks) -> None:  # noqa: F811
    center, (router,) = await running(disks, "r1")
    router.poll(T0, *[ssh_failed(T0 - 40 + n, n=n) for n in range(1, 8)])
    nodes = [
        {"id": "a", "type": "router", "attributes": {}},
        {"id": "b", "type": "client", "attributes": {"mac": M1, "ip": HOME}},
        {"id": "c", "type": "client", "attributes": {"mac": M2, "ip": "192.0.2.51"}},
    ]
    hass = SimpleNamespace(data={DATA_SECURITY_CENTER: center})
    topology_mesh._apply_security_marks(hass, nodes, {"a": "r1"})
    marks = [n["attributes"].get("security_hints") for n in nodes]
    assert marks == [
        {"critical": 0, "warning": 1},
        {"critical": 0, "warning": 1},
        None,
    ]
    for inc in center.incidents.values():
        inc["status"] = "confirmed"
    assert center.marks()["routers"] == {}


def test_topology_without_a_center_or_with_a_broken_one_stays() -> None:
    node = {"id": "a", "type": "router", "attributes": {}}
    topology_mesh._apply_security_marks(SimpleNamespace(data={}), [node], {})
    broken = MagicMock()
    broken.marks.side_effect = RuntimeError
    hass = SimpleNamespace(data={DATA_SECURITY_CENTER: broken})
    topology_mesh._apply_security_marks(hass, [node], {"a": "r1"})
    assert node["attributes"] == {}


# --- promises --------------------------------------------------------------------------------------


def test_the_new_parts_call_no_router_and_open_no_socket() -> None:
    text = (ROOT / "security_polllog.py").read_text(encoding="utf-8")
    for word in ("api", "asyncio", "socket", "aiohttp", "await "):
        assert f"import {word}" not in text and "await " not in text
    # the raw lines carry addresses: they never enter the data a user can export
    source = (ROOT / "coordinator.py").read_text(encoding="utf-8")
    body = source.split("def as_dict", 1)[1].split("\n    def ", 1)[0]
    assert "new_log_lines" not in body


