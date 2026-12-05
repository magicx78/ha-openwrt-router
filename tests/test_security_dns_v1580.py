"""DNS rules without false positives behind a local resolver (1.58.0).

Live findings 2026-12-05: DHCP hands out AdGuard Home (on HA) as DNS server,
AdGuard forwards only ``.lan`` names, private reverse PTR and the Nabu Casa
name to the gateway's dnsmasq. The dnsmasq log then sees mostly the resolver,
the router itself (127.0.0.1) and rarely a device with hardcoded DNS.

a) loopback queries are not judged by any DNS rule;
b) known resolvers (DHCP option 6 + setting) skip the per-device rules
   nxdomain and many_domains;
c) wpad, private reverse PTR and local-domain names count for neither;
d) the tunnel rule counts distinct names per registrable domain, skips
   known random-label domains and strips a trailing local search domain;
e) many_domains counts registrable domains, not full names;
f) DNS incidents name their client IP (admins only).

Pure detector tests plus the Security Center wiring; no router, no network.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
import voluptuous as vol
from config_manager_kit import cm_env, stop
from core_test_provider import (
    short_tmp_path,  # noqa: F401 - short tmp_path (Windows path limit)
)
from test_dhcp_health import _coordinator, _polls
from test_net_engine import FakeDisk, make_hass
from test_security_center import (
    ADMIN,
    NO_SCHEDULE,
    PLAIN,
    _core_center,
    center_for,
    core_disks,  # noqa: F401 - fixture
    disks,  # noqa: F401 - fixture
)
from test_security_review2 import poll_facts
from test_security_rules import R1, T0, dns, statuses

from custom_components.openwrt_router.dhcp_health import parse_dhcp_dns
from custom_components.openwrt_router.security_center import (
    async_release_security_center,
    default_settings,
    merge_settings,
    settings_from_store,
)
from custom_components.openwrt_router.security_model import (
    MASK,
    DataSource,
    SecCategory,
    SecurityEvent,
    event_type,
)
from custom_components.openwrt_router.security_rules import (
    DNS_RANDOM_LABEL_DOMAINS,
    DnsManyDomainsDetector,
    DnsNxdomainDetector,
    DnsPolicy,
    DnsTunnelHintDetector,
    default_detectors,
    is_dns_noise,
    make_dns_policy,
    registrable_domain,
    results_events,
)
from custom_components.openwrt_router.security_views import SETTINGS_FIELDS

RESOLVER = "10.10.10.165"
DEVICE = "10.10.10.50"
RANDOM32 = "k3j9x0qv7m2p8w4r1t6y5u0z9a8s7d6f"  # 32 chars, entropy >= 4 bit
RANDOM_LABELS = [
    "mzxw6ytboi4dqojsgq2tmnzyhe3tqmrz",
    "q8w7e6r5t4y3u2i1o0p9a8s7d6f5g4h3",
    "z1x2c3v4b5n6m7l8k9j0h1g2f3d4s5a6",
]


def odd(i: int) -> str:
    """A distinct high-entropy label (>= 24 chars) per ``i``."""
    return f"{RANDOM32}{i:03d}"


def evaluate(det: Any, now: float) -> list[SecurityEvent]:
    return results_events(det.evaluate(now, statuses(R1, now=now)))


def feed(det: Any, records: list[Any]) -> None:
    for record in records:
        det.feed(record)


# --- (a) loopback --------------------------------------------------------------------


@pytest.mark.parametrize(
    "client", ["127.0.0.1", "127.0.1.1", "::1", "::ffff:127.0.0.1"]
)
def test_a_loopback_skips_the_per_device_rules(client: str) -> None:
    """Only NXDOMAIN and many-domains skip the router itself (review of
    #117: the tunnel and rate rules keep judging it)."""
    nx = DnsNxdomainDetector()
    many = DnsManyDomainsDetector()
    records = [
        dns(R1, T0 + i * 0.5, client, f"{odd(i)}.site{i}.example", "NXDOMAIN")
        for i in range(300)
    ]
    for det in (nx, many):
        feed(det, records)
        assert evaluate(det, T0 + 200) == [], det.id
        assert det._slots == {}, det.id  # nothing stored for the router itself


def test_a_lan_device_is_still_judged() -> None:
    nx = DnsNxdomainDetector()
    feed(
        nx,
        [
            dns(R1, T0 + i, DEVICE, f"x{i}.badcdn.example", "NXDOMAIN")
            for i in range(35)
        ],
    )
    events = evaluate(nx, T0 + 40)
    assert len(events) == 1 and events[0].client == DEVICE


# --- (b) resolvers -------------------------------------------------------------------


def nx_flood(client: str) -> list[Any]:
    return [
        dns(R1, T0 + i, client, f"x{i}.badcdn.example", "NXDOMAIN") for i in range(40)
    ]


def many_flood(client: str) -> list[Any]:
    return [dns(R1, T0 + i * 0.5, client, f"www.site{i}.example") for i in range(250)]


def test_b_resolver_skips_nxdomain_and_many_domains() -> None:
    policy = make_dns_policy(resolvers=[RESOLVER])
    dets = default_detectors(dns_policy=policy)
    nx = next(d for d in dets.detectors if d.id == "dns_nxdomain_cluster")
    many = next(d for d in dets.detectors if d.id == "dns_many_domains")
    feed(nx, nx_flood(RESOLVER) + nx_flood(DEVICE))
    feed(many, many_flood(RESOLVER) + many_flood(DEVICE))
    assert [e.client for e in evaluate(nx, T0 + 130)] == [DEVICE]
    assert [e.client for e in evaluate(many, T0 + 130)] == [DEVICE]


def test_b_set_dns_policy_reaches_every_dns_detector() -> None:
    dets = default_detectors()
    policy = make_dns_policy(resolvers=["10.10.10.165"], local_domains=["intern"])
    dets.set_dns_policy(policy)
    dns_dets = [d for d in dets.detectors if d.id.startswith("dns_")]
    assert len(dns_dets) == 4
    assert all(d.policy is policy for d in dns_dets)
    nx = next(d for d in dns_dets if d.id == "dns_nxdomain_cluster")
    feed(nx, nx_flood(RESOLVER))
    assert evaluate(nx, T0 + 60) == []


def test_b_make_dns_policy_normalises_and_keeps_defaults() -> None:
    policy = make_dns_policy(
        resolvers=["10.10.10.165", "FD00::0001", "no-ip", "", None],
        local_domains=["Intern.", "", "bad domain", None],
    )
    assert policy.resolvers == frozenset({"10.10.10.165", "fd00::1"})
    assert {"lan", "local", "home.arpa", "intern"} <= set(policy.local_domains)
    assert "bad domain" not in policy.local_domains
    assert policy.is_resolver("10.10.10.165") and not policy.is_resolver(DEVICE)
    assert DnsPolicy().local_domains == ("lan", "local", "home.arpa")


# --- (c) wpad, private PTR, local domain ----------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "wpad.lan",
        "wpad",
        "wpad.corp.example",
        "printer.lan",
        "x.local",
        "box.home.arpa",
        "pc.intern",  # configured dnsmasq domain
        "5.10.10.10.in-addr.arpa",
        "1.0.168.192.in-addr.arpa",
        "9.0.16.172.in-addr.arpa",
        "7.0.64.100.in-addr.arpa",  # CGNAT
        "4.3.254.169.in-addr.arpa",  # link-local
        "10.in-addr.arpa",
        "1.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.d.f.ip6.arpa",
        "b.a.9.8.7.6.5.4.3.2.1.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.8.e.f.ip6.arpa",
    ],
)
def test_c_noise_names(name: str) -> None:
    assert is_dns_noise(name, ("lan", "local", "home.arpa", "intern"))


@pytest.mark.parametrize(
    "name",
    [
        "8.8.8.8.in-addr.arpa",
        "1.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.8.8.8.4.0.6.8.4.1.0.0.2.ip6.arpa",
        "www.example.com",
        "wpadx.example.com",
        "lan.example.com",
        "x.badcdn.example",
    ],
)
def test_c_not_noise(name: str) -> None:
    assert not is_dns_noise(name, ("lan", "local", "home.arpa"))


def test_c_wpad_and_private_ptr_do_not_make_an_nxdomain_cluster() -> None:
    """Live: AdGuard forwarded wpad.lan (1789 in 4 h) and a CCU's PTR."""
    nx = DnsNxdomainDetector()
    records = [dns(R1, T0 + i, DEVICE, "wpad.lan", "NXDOMAIN") for i in range(60)]
    records += [
        dns(R1, T0 + i, DEVICE, f"{i}.10.10.10.in-addr.arpa", "NXDOMAIN")
        for i in range(60)
    ]
    records += [
        dns(R1, T0 + i, DEVICE, "wpad.corp.example", "NXDOMAIN") for i in range(60)
    ]
    feed(nx, records)
    assert evaluate(nx, T0 + 70) == []


def test_c_public_ptr_nxdomain_still_counts() -> None:
    nx = DnsNxdomainDetector()
    feed(
        nx,
        [
            dns(R1, T0 + i, DEVICE, f"{i}.113.0.8.in-addr.arpa", "NXDOMAIN")
            for i in range(40)
        ],
    )
    assert len(evaluate(nx, T0 + 50)) == 1


def test_c_local_domain_from_policy_is_noise_for_nxdomain() -> None:
    nx = DnsNxdomainDetector(policy=make_dns_policy(local_domains=["intern"]))
    feed(nx, [dns(R1, T0 + i, DEVICE, f"h{i}.intern", "NXDOMAIN") for i in range(40)])
    assert evaluate(nx, T0 + 50) == []


def test_c_private_ptr_sweep_is_no_many_domains_finding() -> None:
    """Live: the router's own ~100 PTR lookups a minute (getHostHints)."""
    many = DnsManyDomainsDetector()
    feed(
        many,
        [
            dns(R1, T0 + i * 0.2, DEVICE, f"{i % 250}.{i // 250}.10.10.in-addr.arpa")
            for i in range(1000)
        ],
    )
    assert evaluate(many, T0 + 210) == []


# --- (d) tunnel rule -----------------------------------------------------------------


def test_d_repeated_lookups_of_one_name_count_once() -> None:
    """Live: one Echo Show asked <32 random>.ui.nabu.casa 190 times."""
    tunnel = DnsTunnelHintDetector()
    name = f"{RANDOM32}.ui.example.net"
    feed(tunnel, [dns(R1, T0 + i, DEVICE, name) for i in range(190)])
    feed(tunnel, [dns(R1, T0 + i, DEVICE, f"{name}.lan") for i in range(190)])
    assert evaluate(tunnel, T0 + 200) == []


def test_d_distinct_names_under_one_domain_still_hint() -> None:
    tunnel = DnsTunnelHintDetector()
    feed(
        tunnel, [dns(R1, T0 + i, DEVICE, f"{odd(i)}.t.example.net") for i in range(12)]
    )
    events = evaluate(tunnel, T0 + 20)
    assert len(events) == 1 and events[0].client == DEVICE
    assert "odd_names=12" in events[0].evidence


def test_d_distinct_names_spread_over_domains_do_not_add_up() -> None:
    """Below the per-client limit over all domains (3 x 10, review of #117)."""
    tunnel = DnsTunnelHintDetector()
    feed(
        tunnel,
        [dns(R1, T0 + i, DEVICE, f"{odd(i)}.cdn{i}.example") for i in range(29)],
    )
    assert evaluate(tunnel, T0 + 40) == []


def test_d_local_search_domain_is_stripped_before_judging() -> None:
    tunnel = DnsTunnelHintDetector(threshold=2)
    feed(
        tunnel,
        [
            dns(R1, T0 + 1, DEVICE, f"{odd(1)}.t.example.net"),
            dns(R1, T0 + 2, DEVICE, f"{odd(1)}.t.example.net.lan"),
        ],
    )
    assert evaluate(tunnel, T0 + 5) == []  # one name, not two
    feed(tunnel, [dns(R1, T0 + 3, DEVICE, f"{odd(2)}.t.example.net.lan")])
    assert len(evaluate(tunnel, T0 + 6)) == 1


@pytest.mark.parametrize("domain", sorted(DNS_RANDOM_LABEL_DOMAINS))
def test_d_known_random_label_domains_are_allowed(domain: str) -> None:
    tunnel = DnsTunnelHintDetector()
    feed(
        tunnel,
        [dns(R1, T0 + i, DEVICE, f"{odd(i)}.ui.{domain}") for i in range(30)],
    )
    feed(
        tunnel,
        [dns(R1, T0 + i, DEVICE, f"{odd(i)}.ui.{domain}.lan") for i in range(30)],
    )
    assert evaluate(tunnel, T0 + 40) == []


def test_d_allowlist_is_the_documented_one() -> None:
    assert (
        frozenset({"nabu.casa", "a2z.com", "amazonaws.com"}) == DNS_RANDOM_LABEL_DOMAINS
    )


def test_d_names_kept_as_digests_only() -> None:
    tunnel = DnsTunnelHintDetector()
    feed(
        tunnel, [dns(R1, T0 + i, DEVICE, f"{odd(i)}.t.example.net") for i in range(12)]
    )
    stored = json.dumps(
        [s.distinct.to_dict() for s in tunnel._slots.values() if s.distinct]
    )
    assert "example" not in stored and RANDOM32 not in stored
    assert all("example" not in part for key in tunnel._slots for part in key)


# --- (e) many_domains counts registrable domains -----------------------------------------


def test_e_many_names_under_one_domain_are_no_finding() -> None:
    many = DnsManyDomainsDetector()
    feed(
        many,
        [dns(R1, T0 + i * 0.5, DEVICE, f"site{i}.example.org") for i in range(250)],
    )
    assert evaluate(many, T0 + 130) == []


def test_e_many_registrable_domains_are_a_finding() -> None:
    many = DnsManyDomainsDetector()
    feed(many, many_flood(DEVICE))
    events = evaluate(many, T0 + 130)
    assert len(events) == 1 and "distinct_domains=250" in events[0].evidence


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("a.b.ui.nabu.casa", "nabu.casa"),
        ("www.example.org.", "example.org"),
        ("Example.ORG", "example.org"),
        ("localhost", "localhost"),
        ("s3.eu-west-1.amazonaws.com", "amazonaws.com"),
    ],
)
def test_e_registrable_domain_heuristic(name: str, expected: str) -> None:
    assert registrable_domain(name) == expected


# --- DHCP option 6 and the local domain from `uci get dhcp` -------------------------------


UCI_DHCP = {
    "lan": {
        ".type": "dhcp",
        "interface": "lan",
        "dhcp_option": ["6,10.10.10.165", "3,10.10.10.1"],
    },
    "iot": {
        ".type": "dhcp",
        "interface": "iot",
        "dhcp_option": "tag:x,option:dns-server,10.10.20.2,10.10.20.3",
    },
    "guest": {
        ".type": "dhcp",
        "interface": "guest",
        "dhcp_option_force": ["option:6,192.0.2.53", "6,0.0.0.0"],
    },
    "v6": {
        ".type": "dhcp",
        "interface": "v6",
        "dhcp_option": ["option6:dns-server,[fd00::53]"],
    },
    "wan": {
        ".type": "dhcp",
        "interface": "wan",
        "ignore": "1",
        "dhcp_option": ["6,1.1.1.1"],
    },
    "bad": {".type": "dhcp", "interface": "x", "dhcp_option": ["6,not-an-ip", 7, "6"]},
    "dnsmasq1": {".type": "dnsmasq", "domain": "Intern"},
    "host1": {".type": "host", "mac": "02:00:00:00:00:01", "dns": "1"},
}


def test_dhcp_dns_servers_and_local_domain() -> None:
    servers, domains = parse_dhcp_dns(UCI_DHCP)
    assert servers == frozenset(
        {"10.10.10.165", "10.10.20.2", "10.10.20.3", "192.0.2.53", "fd00::53"}
    )
    assert domains == ("intern",)


@pytest.mark.parametrize("values", [None, [], "x", {"lan": "x"}, {}])
def test_dhcp_dns_broken_input(values: Any) -> None:
    assert parse_dhcp_dns(values) == (frozenset(), ())


async def test_coordinator_hands_dhcp_dns_to_its_data() -> None:
    """From the `uci get dhcp` it already reads: no new router call."""
    coord, api = _coordinator()
    api.get_dhcp_config = AsyncMock(return_value=UCI_DHCP)
    data = await _polls(coord, 2)
    assert api.get_dhcp_config.await_count == 1
    assert RESOLVER in data.dhcp_dns_servers
    assert data.dhcp_local_domains == ("intern",)
    dumped = json.dumps(data.as_dict(), default=str)
    assert "dhcp_dns_servers" not in dumped and RESOLVER not in dumped


# --- settings ------------------------------------------------------------------------


def test_setting_dns_resolvers_default_and_validation() -> None:
    assert default_settings()["dns_resolvers"] == []
    merged = merge_settings(
        default_settings(), {"dns_resolvers": ["10.0.0.53", "FD00::1"]}
    )
    assert merged["dns_resolvers"] == ["10.0.0.53", "fd00::1"]
    with pytest.raises(vol.Invalid):
        merge_settings(default_settings(), {"dns_resolvers": ["adguard.lan"]})
    with pytest.raises(vol.Invalid):
        merge_settings(default_settings(), {"dns_resolvers": "10.0.0.53"})
    with pytest.raises(vol.Invalid):
        merge_settings(
            default_settings(), {"dns_resolvers": [f"10.0.0.{i}" for i in range(17)]}
        )
    # an old store without the key, or a broken value, gets the default
    assert settings_from_store({"enabled": True})["dns_resolvers"] == []
    assert settings_from_store({"dns_resolvers": ["x"]})["dns_resolvers"] == []
    assert SETTINGS_FIELDS["dns_resolvers"](["10.0.0.53"]) == ["10.0.0.53"]


# --- Security Center wiring ------------------------------------------------------------


def coordinator_with_dhcp(servers: set[str], domains: tuple[str, ...]) -> Any:
    return SimpleNamespace(
        data=SimpleNamespace(
            uptime=5000,
            dhcp_dns_servers=frozenset(servers),
            dhcp_local_domains=domains,
        )
    )


def dns_policy_of(center: Any) -> DnsPolicy:
    det = next(d for d in center.detectors.detectors if d.id == "dns_nxdomain_cluster")
    return det.policy


async def test_center_takes_resolvers_from_dhcp_and_settings(disks) -> None:  # noqa: F811
    center = await center_for(make_hass())
    center.add_entry("r1", coordinator_with_dhcp({RESOLVER}, ("intern",)))
    center.on_poll(poll_facts("r1", T0))
    policy = dns_policy_of(center)
    assert policy.resolvers == frozenset({RESOLVER})
    assert "intern" in policy.local_domains
    center.settings = merge_settings(center.settings, {"dns_resolvers": ["10.0.0.53"]})
    center._rebuild_detectors()  # a settings change rebuilds the set
    assert dns_policy_of(center).resolvers == frozenset({RESOLVER, "10.0.0.53"})
    admin_view = center.settings_view(admin=True)
    assert admin_view["settings"]["dns_resolvers"] == ["10.0.0.53"]
    assert admin_view["dns_resolvers_detected"] == [RESOLVER]
    plain_view = center.settings_view(admin=False)
    assert plain_view["settings"]["dns_resolvers"] == []
    assert plain_view["dns_resolvers_detected"] == []
    assert plain_view["dns_resolver_count"] == 2
    center.close()


# --- (f) the client of a DNS incident --------------------------------------------------


def dns_event(ts: float, rid: str, client: str = DEVICE) -> SecurityEvent:
    return SecurityEvent(
        event_id=f"ev-dns-{ts}",
        ts=ts,
        type=event_type("dns_nxdomain_cluster"),
        category=SecCategory.DNS,
        router_id=rid,
        client=client,
        data_source=DataSource.DNS_QUERY_LOG,
        dedup_key=f"dns_nxdomain_cluster|{client}",
        evidence=("nxdomain=40", "queries=40"),
    )


async def test_f_dns_incident_names_its_client_ip(core_disks, tmp_path) -> None:  # noqa: F811
    env = await cm_env(core_disks, tmp_path, options=NO_SCHEDULE)
    center = await _core_center(env, FakeDisk())
    center._record(dns_event(1_700_000_000.0, env.rid), 1_700_000_000.0)
    api = env.api
    admin = await api.guard.async_verify_actor(ADMIN)
    plain = await api.guard.async_verify_actor(PLAIN)
    seen = center.overview(actor=admin, now=1_700_000_001.0)
    inc = seen["incidents"][0]
    assert inc["has_client"] is True
    assert inc["client"] == DEVICE
    assert "client_ip" not in inc
    opened = [t for t in seen["timeline"] if t.get("incident_id") == inc["id"]]
    assert opened and opened[0]["client"] == DEVICE
    hidden = center.overview(actor=plain, now=1_700_000_001.0)
    text = json.dumps(hidden, ensure_ascii=False)
    assert DEVICE not in text
    assert hidden["incidents"][0]["client_ref"] == MASK
    assert "client" not in hidden["incidents"][0]
    # kept across a restart of the center (store round trip)
    saved = json.loads(json.dumps(center._data_to_save()["incidents"]))
    center.incidents.clear()
    center._restore_incidents(saved)
    again = center.overview(actor=admin, now=1_700_000_002.0)
    assert again["incidents"][0]["client"] == DEVICE
    await stop(env)
    await async_release_security_center(env.hass, env.entries[0].entry_id)


async def test_f_wifi_incident_still_names_its_mac(core_disks, tmp_path) -> None:  # noqa: F811
    """Regression guard: MAC findings keep their pseudonym and no IP field."""
    env = await cm_env(core_disks, tmp_path, options=NO_SCHEDULE)
    center = await _core_center(env, FakeDisk())
    mac = "02:00:5e:10:00:09"
    event = SecurityEvent(
        event_id="ev-wifi",
        ts=1_700_000_000.0,
        type=event_type("wifi_assoc_burst"),
        category=SecCategory.WIFI,
        router_id=env.rid,
        client=mac,
        dedup_key=f"wifi_assoc_burst|{mac}",
        evidence=("count=12",),
    )
    center._record(event, 1_700_000_000.0)
    inc = next(iter(center.incidents.values()))
    assert inc["client_ref"].startswith("cli_") and inc.get("client_ip") is None
    await stop(env)
    await async_release_security_center(env.hass, env.entries[0].entry_id)
