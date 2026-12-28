"""False alarms of the Security Center seen in a real home (2026-12-28).

Steady series have a tiny spread, so small rises counted as anomalies; a
phone jumping between two radios was called suspicious; a hint kept the
numbers of its first finding for weeks. All data here is invented.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from test_client_engine import client
from test_net_engine import make_hass
from test_security_center import (
    M1,
    RID1,
    center_for,
    disks,  # noqa: F401 - fixture
    security_event,
)
from test_security_center import T0 as C0
from test_security_collector import entry, found, running
from test_security_rules import R1, T0, dns, fw, run, sig, statuses

from custom_components.openwrt_router.log_parser import parse_entry
from custom_components.openwrt_router.security_center import HINTS
from custom_components.openwrt_router.security_model import Severity
from custom_components.openwrt_router.security_rules import (
    DnsManyDomainsDetector,
    DnsNxdomainDetector,
    DnsRateDetector,
    FirewallBlockedDetector,
    WifiAssocBurstDetector,
    make_dns_policy,
    results_events,
)

HOST = "192.0.2.20"


def windows(det: Any, counts: list[int], make: Any, start: float = T0) -> tuple:
    """Feed one count per 5-minute window; returns (events, end)."""
    events, ts = [], start
    for count in counts:
        for j in range(count):
            det.feed(make(ts + j * 299 / max(1, count), j))
        ts += 300
        events += results_events(det.evaluate(ts, statuses(R1, now=ts)))
    return events, ts


def query(ts: float, _j: int) -> Any:
    return dns(R1, ts, HOST, "www.example.org")


def block(ts: float, j: int) -> Any:
    src = "192.168.50.20" if j % 4 else "192.168.50.21"
    return fw(R1, ts, zone="guest", src=src, dpt=443)


# --- DNS rate ---------------------------------------------------------------------------


def test_one_busy_window_is_no_finding() -> None:
    events, _ = windows(DnsRateDetector(), [100] * 100 + [600] + [100] * 5, query)
    assert events == []


def test_twice_the_usual_is_no_finding_however_long() -> None:
    events, _ = windows(DnsRateDetector(), [500] * 100 + [1000] * 6, query)
    assert events == []


def test_a_lasting_rise_is_still_found() -> None:
    events, _ = windows(DnsRateDetector(), [100] * 100 + [600] * 3, query)
    assert events and events[0].client == HOST
    assert "windows=2" in events[0].evidence
    # compared with the usual value from before the rise
    assert "baseline=100.0" in events[0].evidence


def test_a_new_level_becomes_the_usual_one() -> None:
    events, _ = windows(DnsRateDetector(), [100] * 100 + [400] * 400, query)
    assert 0 < len(events) <= 288


def test_name_lookups_of_the_router_itself_do_not_count() -> None:
    det = DnsRateDetector()
    det.feed(dns(R1, T0, "127.0.0.1", "20.2.0.10.in-addr.arpa"))
    assert det._slots == {}
    det.feed(dns(R1, T0, "127.0.0.1", "www.example.org"))
    det.feed(dns(R1, T0, HOST, "20.2.0.10.in-addr.arpa"))
    assert set(det._slots) == {(R1, "127.0.0.1"), (R1, HOST)}


@pytest.mark.parametrize(
    "det", [DnsNxdomainDetector(), DnsManyDomainsDetector(threshold=20)]
)
def test_a_resolver_learned_late_is_no_finding(det: Any) -> None:
    """The log arrives before the DHCP settings name the resolver."""
    for i in range(40):
        det.feed(dns(R1, T0 + i, HOST, f"x.gone{i}.example{i}", "nxdomain"))
    st = statuses(R1, now=T0 + 60)
    det.policy = make_dns_policy([HOST])
    assert results_events(det.evaluate(T0 + 60, st)) == []
    det.policy = make_dns_policy()
    assert len(results_events(det.evaluate(T0 + 61, st))) == 1


# --- blocked connections ------------------------------------------------------------------


def test_half_more_than_usual_is_no_finding() -> None:
    events, _ = windows(FirewallBlockedDetector(), [70] * 100 + [108], block)
    assert events == []


@pytest.mark.parametrize(
    ("count", "severity"), [(280, Severity.INFO), (900, Severity.WARNING)]
)
def test_a_real_rise_names_its_main_source(count: int, severity: Severity) -> None:
    events, _ = windows(FirewallBlockedDetector(), [70] * 100 + [count], block)
    assert [e.severity for e in events] == [severity]
    assert events[0].client == "192.168.50.20"


def test_internet_addresses_are_never_named_as_the_device() -> None:
    def scan(ts: float, _j: int) -> Any:
        return fw(R1, ts, zone="wan", src="203.0.113.5", dpt=23)

    events, _ = windows(FirewallBlockedDetector(), [70] * 100 + [900], scan)
    assert len(events) == 1 and events[0].client is None


# --- Wi-Fi ----------------------------------------------------------------------------------


def test_a_jump_between_radios_shows_in_the_evidence() -> None:
    items = [
        sig("wifi.connected", T0 + i * 20, ap=f"phy{i % 2}-ap0") for i in range(25)
    ]
    (event,) = run(WifiAssocBurstDetector(), items, T0 + 510, statuses(R1))
    assert "radios=2" in event.evidence
    assert not any(e.startswith("rejected=") for e in event.evidence)


def test_refused_attempts_are_counted() -> None:
    items = [sig("wifi.assoc_rejected", T0 + i * 5) for i in range(25)]
    (event,) = run(WifiAssocBurstDetector(), items, T0 + 130, statuses(R1))
    assert "rejected=25" in event.evidence


async def test_a_jumping_phone_is_not_suspicious(disks) -> None:  # noqa: F811
    """In both client lists all the time, but connecting anew every minute."""
    center, (one, two) = await running(disks, "r1", "r2")
    n = 0
    for k in range(40):
        now = C0 + k * 60
        for router, shift in ((one, 0), (two, 1)):
            lines = []
            for i in range(3):
                n += 1
                text = f"hostapd: phy{i % 2}-ap0: AP-STA-CONNECTED {M1}"
                lines.append(parse_entry(entry(text, now - 30 + i * 5 + shift, n=n)))
            router.poll(now + shift, events=lines, clients=[client(M1)])
    assert found(center, "wifi_assoc_burst")  # the bad reception is still shown
    assert center.counters["same_mac_seen"] == 0
    assert found(center, "trust_suspicious") == []


# --- what a hint says -------------------------------------------------------------------------


async def test_a_hint_shows_the_numbers_of_the_last_finding(disks) -> None:  # noqa: F811
    from dataclasses import replace

    center = await center_for(make_hass(), "r1")
    first = replace(security_event("dns_rate", C0), evidence=("queries=151",))
    later = replace(security_event("dns_rate", C0 + 900), evidence=("queries=407",))
    center._record(first, C0)
    (inc,) = center.incidents.values()
    inc["hint"] = "Hinweis zur Prüfung; kein Beleg für eine Ursache."  # old release
    center._record(later, C0 + 900)
    assert inc["evidence"] == ["queries=407"] and inc["count"] == 2
    assert inc["hint"] == HINTS["dns_rate"]


async def test_own_addresses_and_leases_have_a_name(disks) -> None:  # noqa: F811
    from dataclasses import replace

    hass = make_hass()
    hass.config.api = SimpleNamespace(local_ip="192.0.2.5")
    center = await center_for(hass, "r1")
    center._entries["r1"] = SimpleNamespace(
        data=SimpleNamespace(
            dhcp_leases={"02:00:00:00:00:77": {"ip": HOST, "hostname": "drucker"}}
        ),
        api=SimpleNamespace(_host="192.0.2.7"),
        config_entry=SimpleNamespace(title="Dachboden"),
    )
    wanted = {
        "127.0.0.1": ("router", None),
        "192.0.2.5": ("home_assistant", None),
        HOST: (None, "drucker"),
        "192.0.2.7": ("own_router", "Dachboden"),
        "192.0.2.99": (None, None),
    }
    for k, ip in enumerate(wanted):
        event = security_event("dns_rate", C0 + k, router_id=RID1)
        center._record(replace(event, client=ip, dedup_key=f"dns|{ip}"), C0 + k)
    rows = [
        center._incident_view(i, admin=True, macs={}) for i in center.incidents.values()
    ]
    assert {i["client"]: (i["client_role"], i["client_name"]) for i in rows} == wanted
    plain = center.overview(now=C0 + 9)["incidents"]
    assert all("client_role" not in i and "client_name" not in i for i in plain)


async def test_checked_hints_and_devices_long_gone_do_not_lower_the_score(
    disks,  # noqa: F811
) -> None:
    from custom_components.openwrt_router.security_score import (
        FACTOR_ACTIVITY,
        FACTOR_INCIDENTS,
        FACTOR_UNKNOWN,
    )

    center = await center_for(make_hass(), "r1")
    center._record(security_event("dns_rate", C0), C0)
    (inc,) = center.incidents.values()
    day = 86400.0
    for mac, seen in (("02:00:00:00:00:01", C0), ("02:00:00:00:00:02", C0 - 5 * day)):
        center.trust.observe(
            SimpleNamespace(
                mac=mac, private_mac=True, first_seen=C0 - 9 * day, last_seen=seen
            ),
            seen,
        )
    assert center.trust.score_counts(C0, day) == (0, 1)

    def factors() -> dict[str, Any]:
        with pytest.MonkeyPatch.context() as mp:
            seen: dict[str, Any] = {}

            def catch(values: Any, *_a: Any, **_kw: Any) -> Any:
                seen.update(values)
                return SimpleNamespace(to_dict=dict)

            mp.setattr(
                "custom_components.openwrt_router.security_center.compute_score", catch
            )
            center._score(C0, {}, {})
        return seen

    inc.update(severity="warning", category="dns")
    assert (factors()[FACTOR_INCIDENTS], factors()[FACTOR_ACTIVITY]) == (1.0, 1.0)
    assert factors()[FACTOR_UNKNOWN] == 0.2
    inc["status"] = "confirmed"
    assert (factors()[FACTOR_INCIDENTS], factors()[FACTOR_ACTIVITY]) == (0.0, 0.0)
    inc["severity"] = "critical"  # stays until resolved
    assert factors()[FACTOR_INCIDENTS] == 3.0
