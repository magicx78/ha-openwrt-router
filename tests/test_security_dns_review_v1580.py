"""Review of PR #117 (1.58.0): follow-up fixes of the DNS rules.

1. loopback skips only NXDOMAIN and many-domains; tunnel and rate still
   judge the router itself;
2. the tunnel rule drops empty windows (no permanent "capacity");
3. a tunnel spread over several domains hits a per-client limit over all
   registrable domains (3x the per-domain threshold);
plus: no IPv6 zone in ``dns_resolvers``, manual resolvers win the cap, the
plain ``client_ip`` of an incident is kept only as long as the timeline,
a settings change of ``dns_resolvers`` reaches the detectors.

Only names that already existed at the reviewed head are imported, so the
same file runs against that head (red) and the fix (green).
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
import voluptuous as vol
from config_manager_kit import cm_env, stop
from core_test_provider import (
    short_tmp_path,  # noqa: F401 - short tmp_path (Windows path limit)
)
from test_net_engine import FakeDisk, make_hass
from test_security_center import (
    ADMIN,
    NO_SCHEDULE,
    _core_center,
    center_for,
    core_disks,  # noqa: F401 - fixture
    disks,  # noqa: F401 - fixture
)
from test_security_dns_v1580 import (
    DEVICE,
    RESOLVER,
    dns_event,
    dns_policy_of,
    evaluate,
    feed,
    odd,
)
from test_security_review2 import poll_facts
from test_security_rules import R1, T0, dns, statuses

from custom_components.openwrt_router.const import SEC_TIMELINE_DAYS
from custom_components.openwrt_router.security_center import (
    async_release_security_center,
    default_settings,
    merge_settings,
)
from custom_components.openwrt_router.security_rules import (
    DnsNxdomainDetector,
    DnsRateDetector,
    DnsTunnelHintDetector,
    make_dns_policy,
    results_events,
)

LOOPBACK = "127.0.0.1"
SPREAD_LIMIT = 30  # 3 x the per-domain default threshold of 10
DAY = 86_400.0


# --- 1: loopback stays judged by tunnel and rate ----------------------------------------


@pytest.mark.parametrize("client", [LOOPBACK, "::1"])
def test_tunnel_still_fires_for_the_router_itself(client: str) -> None:
    """Probe of the review: 50 random names under evil.net from loopback."""
    tunnel = DnsTunnelHintDetector()
    feed(tunnel, [dns(R1, T0 + i, client, f"{odd(i)}.evil.net") for i in range(50)])
    events = evaluate(tunnel, T0 + 60)
    assert len(events) == 1 and events[0].client == client


def test_rate_keeps_a_window_for_the_router_itself() -> None:
    rate = DnsRateDetector()
    feed(rate, [dns(R1, T0 + i, LOOPBACK, "x.example") for i in range(5)])
    assert (R1, LOOPBACK) in rate._slots


# --- 2: no leaked tunnel state, no false "capacity" ------------------------------------


def test_long_benign_day_keeps_the_tunnel_rule_available() -> None:
    """50 clients, one odd name per minute on a new domain, for a day."""
    tunnel = DnsTunnelHintDetector()
    limited = []
    for minute in range(24 * 60):
        now = T0 + minute * 60
        for c in range(50):
            name = f"{odd(c)}.d{minute}c{c}.example"
            tunnel.feed(dns(R1, now, f"10.0.0.{c + 10}", name))
        (res,) = tunnel.evaluate(now + 30, statuses(R1, now=now + 30))
        if res.limitation is not None:
            limited.append((minute, res.limitation))
        assert res.events == ()
    assert limited == []
    assert res.status.value == "available" and res.evicted == 0
    assert tunnel.evicted == 0
    # only live windows are kept (5 minutes x 50 clients, two keys each)
    assert len(tunnel._slots) <= 2 * 50 * 6


# --- 3: a tunnel spread over several domains ----------------------------------------


def test_tunnel_spread_over_domains_hits_the_client_limit() -> None:
    """Review probe: 5 domains x 9 distinct random names in 5 minutes."""
    tunnel = DnsTunnelHintDetector()
    records = [
        dns(R1, T0 + d * 50 + i, DEVICE, f"{odd(d * 10 + i)}.t{d}.evil{d}.net")
        for d in range(5)
        for i in range(9)
    ]
    feed(tunnel, records)
    events = evaluate(tunnel, T0 + 290)
    assert len(events) == 1 and events[0].client == DEVICE
    assert "odd_names=45" in events[0].evidence


def test_tunnel_on_one_domain_is_one_hint_not_two() -> None:
    tunnel = DnsTunnelHintDetector()
    feed(tunnel, [dns(R1, T0 + i, DEVICE, f"{odd(i)}.evil.net") for i in range(40)])
    assert len(evaluate(tunnel, T0 + 60)) == 1


def test_many_legitimate_cdn_names_stay_below_the_client_limit() -> None:
    tunnel = DnsTunnelHintDetector()
    # short CDN host names are not odd at all
    records = [
        dns(R1, T0 + i * 0.5, DEVICE, f"d{i:03d}x7zq9.cloudfront.net")
        for i in range(400)
    ]
    records += [
        dns(R1, T0 + i * 0.5, DEVICE, f"e{i}.dscb.akamaiedge.net") for i in range(400)
    ]
    # odd names spread over domains: one below the limit, each asked 5 times
    for _ in range(5):
        records += [
            dns(R1, T0 + 200 + i, DEVICE, f"{odd(i)}.cdn{i}.example")
            for i in range(SPREAD_LIMIT - 1)
        ]
    # allowlisted random labels never count
    records += [
        dns(R1, T0 + 250 + i, DEVICE, f"{odd(i)}.ui.nabu.casa") for i in range(50)
    ]
    feed(tunnel, records)
    assert evaluate(tunnel, T0 + 290) == []


# --- LOW: settings and policy ---------------------------------------------------------


@pytest.mark.parametrize("value", ["fe80::53%br-lan", "fe80::53%2"])
def test_resolver_with_ipv6_zone_is_refused(value: str) -> None:
    with pytest.raises(vol.Invalid):
        merge_settings(default_settings(), {"dns_resolvers": [value]})
    assert make_dns_policy(resolvers=[value]).resolvers == frozenset()


def test_manual_resolvers_win_the_cap() -> None:
    manual = "10.99.0.1"
    auto = [f"10.0.{i // 250}.{i % 250 + 1}" for i in range(100)]
    policy = make_dns_policy(resolvers=[manual, *auto])
    assert manual in policy.resolvers
    assert len(policy.resolvers) == 64


async def test_center_puts_manual_resolvers_first(disks) -> None:  # noqa: F811
    center = await center_for(make_hass())
    for k in range(3):
        servers = frozenset(f"10.0.{k}.{i + 1}" for i in range(30))
        center.add_entry(
            f"r{k}",
            SimpleNamespace(
                data=SimpleNamespace(
                    uptime=5000, dhcp_dns_servers=servers, dhcp_local_domains=()
                )
            ),
        )
    center.settings = merge_settings(center.settings, {"dns_resolvers": ["10.99.0.1"]})
    center.on_poll(poll_facts("r1", T0))
    assert "10.99.0.1" in dns_policy_of(center).resolvers
    center.close()


async def test_settings_change_of_resolvers_reaches_the_detectors(
    core_disks,  # noqa: F811
    tmp_path,
) -> None:
    env = await cm_env(core_disks, tmp_path, options=NO_SCHEDULE)
    center = await _core_center(env, FakeDisk())
    assert RESOLVER not in dns_policy_of(center).resolvers
    await center.async_update_settings({"dns_resolvers": [RESOLVER]}, actor=ADMIN)
    assert RESOLVER in dns_policy_of(center).resolvers
    nx = next(d for d in center.detectors.detectors if d.id == "dns_nxdomain_cluster")
    feed(
        nx,
        [
            dns(env.rid, T0 + i, RESOLVER, f"x{i}.bad.example", "NXDOMAIN")
            for i in range(40)
        ],
    )
    assert results_events(nx.evaluate(T0 + 60, statuses(env.rid, now=T0 + 60))) == []
    await stop(env)
    await async_release_security_center(env.hass, env.entries[0].entry_id)


# --- LOW: retention of the plain client IP --------------------------------------------


async def test_client_ip_is_kept_only_as_long_as_the_timeline(
    core_disks,  # noqa: F811
    tmp_path,
) -> None:
    env = await cm_env(core_disks, tmp_path, options=NO_SCHEDULE)
    center = await _core_center(env, FakeDisk())
    t0 = 1_700_000_000.0
    center._record(dns_event(t0, env.rid), t0)
    (inc,) = center.incidents.values()
    center._housekeeping(t0 + (SEC_TIMELINE_DAYS - 1) * DAY)
    assert inc.get("client_ip") == DEVICE
    center._housekeeping(t0 + (SEC_TIMELINE_DAYS + 1) * DAY)
    assert "client_ip" not in inc
    stored = center._data_to_save()
    assert DEVICE not in str(stored)
    await stop(env)
    await async_release_security_center(env.hass, env.entries[0].entry_id)


def test_evicting_an_empty_window_is_no_loss_a_full_one_is() -> None:
    """Shared rule of every detector (review of #117, point 2)."""
    nx = DnsNxdomainDetector(max_keys=2)
    feed(nx, [dns(R1, T0, f"10.0.0.{c}", "x.example", "NXDOMAIN") for c in (1, 2)])
    later = T0 + 1000  # both windows (300 s) are empty by now
    feed(nx, [dns(R1, later, "10.0.0.3", "x.example", "NXDOMAIN")])
    (res,) = nx.evaluate(later + 1, statuses(R1, now=later + 1))
    assert res.limitation is None and nx.evicted == 0
    feed(nx, [dns(R1, later + 2, "10.0.0.4", "x.example", "NXDOMAIN")])
    feed(nx, [dns(R1, later + 3, "10.0.0.5", "x.example", "NXDOMAIN")])
    (res,) = nx.evaluate(later + 4, statuses(R1, now=later + 4))
    assert res.limitation == "capacity" and nx.evicted >= 1
