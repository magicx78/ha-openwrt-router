"""Network Diagnostics: the checks nobody has to set up (docs/network-diagnostics.md).

The chain Router, Gateway, WAN, Internet, DNS as Home Assistant sees it needs
no target of the user: which router leads outside is known from the polls, and
whether the internet answers too, because every poll asks it (``ping_ms``).
This module turns that into evidence and adds what is missing: names are
looked up at the main router, and IPv6 is tried where Home Assistant has it.

Nothing runs on a router and no router right is used. A failure is a failure
only after two well-known hosts were silent. What cannot be told apart (no
main router, or one that is not in a network of Home Assistant) stays unknown.

An access point has no internet of its own: with its own test answered by the
main router, the rest of the way is the one Home Assistant uses. That is
indirect evidence, and only a good answer is passed on; an outage is one
finding at Home Assistant, not one more per access point.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any, Final

from .api import (
    DIAG_DEFAULT_TRANSPORT,
    HELP_INTERNET_HOSTS,
    DiagTransport,
    async_diag_auto_dns,
    async_diag_auto_internet,
    async_diag_auto_lookup,
    diag_has_ipv6,
)
from .diag_chain import ChainFacts
from .diag_model import (
    AddressFamily,
    MeasurementPoint,
    ProbeKind,
    ProbeOutcome,
    ProbeResult,
    Stage,
)
from .diag_router_tests import RouterTest, next_hop_of
from .topology_mesh import (
    _EVIDENCE_STRONG,
    _gateway_evidence,
)

_LOGGER = logging.getLogger(__name__)

ID_ROUTER: Final = "auto-router"
ID_INTERNET: Final = "auto-internet"
ID_DNS: Final = "auto-dns"
# Longest round: two silent hosts (3 s to connect, 1 s to close, each), run
# next to the name lookups.
AUTO_TIMEOUT_SECONDS: Final = 12.0
# After a start: the routers have been polled by then.
AUTO_FIRST_DELAY_SECONDS: Final = 30.0
# An answer of the internet to a poll this young needs no question of our own.
POLL_ANSWER_MAX_AGE_SECONDS: Final = 90.0
# Two short questions to the main router and their answers.
PACKETS_DNS: Final = 4
PACKETS_IPV6: Final = 7

HINT_AUTO_OFF: Final = "auto_off"
HINT_WAITING: Final = "waiting"
HINT_NO_MAIN_ROUTER: Final = "no_main_router"
HINT_TESTS_OFF: Final = "tests_off"
HINT_NO_TEST: Final = "no_test"
HINT_OTHER_PATH: Final = "other_path"
HINT_OUTAGE: Final = "outage"

_OUTSIDE: Final = frozenset({Stage.GATEWAY, Stage.WAN})


@dataclass(frozen=True)
class MainRouter:
    """The one router that leads Home Assistant outside."""

    entry_id: str
    address: str
    facts: ChainFacts


@dataclass(frozen=True)
class AutoRound:
    """What one automatic round found out."""

    ts: float
    probes: tuple[ProbeResult, ...]
    main: MainRouter | None
    ipv6: bool
    # the names were looked up at the main router (not at another resolver)
    dns_at_main: bool

    @property
    def facts(self) -> ChainFacts:
        """Facts for the chain of Home Assistant."""
        known = ChainFacts() if self.main is None else self.main.facts
        return replace(known, ipv4_configured=True, ipv6_configured=self.ipv6)


def on_link(adapters: Iterable[Any], address: str) -> bool:
    """Is ``address`` in a network Home Assistant itself is in?"""
    try:
        ip = ipaddress.IPv4Address(address)
    except ValueError:
        return False
    for adapter in adapters:
        for own in adapter.get("ipv4") or ():
            net = ipaddress.IPv4Interface(
                f"{own['address']}/{own['network_prefix']}"
            ).network
            if not net.is_loopback and ip in net:
                return True
    return False


def main_entry(routers: Iterable[tuple[str, str, Any]], last: str | None) -> str | None:
    """Entry id of the only router with a connected way out.

    Two of them: unknown, nobody can tell which one Home Assistant uses.
    None: the one it was before (``last``), so that an outage has a place.
    """
    known = [item for item in routers if item[2] is not None]
    strong = [
        entry
        for entry, host, data in known
        if _gateway_evidence(data, host) == _EVIDENCE_STRONG
    ]
    if len(strong) == 1:
        return strong[0]
    if not strong and any(entry == last for entry, _host, _data in known):
        return last
    return None


def main_facts(wan: Mapping[str, Any]) -> ChainFacts:
    """What the main router's poll says about the way of Home Assistant."""
    facts = wan.get("diag_facts")
    facts = facts if isinstance(facts, Mapping) else {}
    route4, route6 = facts.get("ipv4_default_route"), facts.get("ipv6_default_route")
    return ChainFacts(
        management_reachable=True,
        wan_up_v4=bool(wan.get("connected")) if wan.get("wan_found") is True else None,
        default_route_v4=route4 if isinstance(route4, bool) else None,
        default_route_v6=route6 if isinstance(route6, bool) else None,
    )


def _probe(
    target: str,
    stage: Stage,
    kind: ProbeKind,
    outcome: ProbeOutcome,
    ts: float,
    *,
    family: AddressFamily | None = AddressFamily.IPV4,
    rtt_ms: float | None = None,
    via: frozenset[Stage] = frozenset(),
) -> ProbeResult:
    return ProbeResult(
        point=MeasurementPoint.ha(),
        target_id=target,
        kind=kind,
        stage=stage,
        family=family,
        outcome=outcome,
        timestamp=ts,
        rtt_ms=rtt_ms,
        via=via,
    )


def _internet(
    rtt_ms: float | None, family: AddressFamily, ts: float
) -> list[ProbeResult]:
    """An answer proves the whole way; silence means two hosts were asked."""
    if rtt_ms is not None:
        return [
            _probe(
                ID_INTERNET,
                Stage.INTERNET,
                ProbeKind.TCP,
                ProbeOutcome.OK,
                ts,
                family=family,
                rtt_ms=rtt_ms,
                via=_OUTSIDE,
            )
        ]
    return [
        _probe(
            f"{ID_INTERNET}-{n}",
            Stage.INTERNET,
            ProbeKind.TCP,
            ProbeOutcome.TIMEOUT,
            ts,
            family=family,
        )
        for n in range(1, len(HELP_INTERNET_HOSTS) + 1)
    ]


async def async_auto_round(
    main: MainRouter | None,
    *,
    poll_rtt_ms: float | None,
    ts: float,
    transport: DiagTransport = DIAG_DEFAULT_TRANSPORT,
) -> AutoRound:
    """Measure what the polls do not say already.

    ``poll_rtt_ms``: how fast the internet answered a poll just now; None asks
    it here. The three questions run side by side.
    """

    async def internet4() -> float | None:
        if poll_rtt_ms is not None:
            return poll_rtt_ms
        return await async_diag_auto_internet(4, transport=transport)

    async def internet6() -> float | None:
        return await async_diag_auto_internet(6, transport=transport) if v6 else None

    async def names() -> tuple[bool, str, float | None]:
        if main is not None:
            asked = await async_diag_auto_dns(main.address, transport=transport)
            if asked is not None:
                return True, *asked
        # no resolver there (a separate one is common): the way HA itself uses
        return False, *await async_diag_auto_lookup(transport=transport)

    v6 = diag_has_ipv6()
    rtt4, rtt6, (at_main, outcome, dns_ms) = await asyncio.gather(
        internet4(), internet6(), names()
    )
    probes = _internet(rtt4, AddressFamily.IPV4, ts)
    if v6:
        probes += _internet(rtt6, AddressFamily.IPV6, ts)
    if main is not None:
        # its poll was just answered over the home network
        probes.append(
            _probe(ID_ROUTER, Stage.GATEWAY, ProbeKind.HTTP, ProbeOutcome.OK, ts)
        )
    probes.append(
        _probe(
            ID_DNS,
            Stage.DNS,
            ProbeKind.DNS,
            ProbeOutcome(outcome),
            ts,
            # a name server answers for both address families
            family=None,
            rtt_ms=dns_ms,
        )
    )
    return AutoRound(ts, tuple(probes), main, v6, at_main)


def _uses_as_resolver(data: Any, address: str) -> bool:
    wan = getattr(data, "wan_status", None)
    facts = wan.get("diag_facts") if isinstance(wan, Mapping) else None
    servers = facts.get("dns_servers") if isinstance(facts, Mapping) else None
    return any(
        isinstance(item, Mapping) and item.get("address") == address
        for item in servers or ()
    )


def router_evidence(
    found: AutoRound | None,
    entry_id: str,
    subject: str,
    data: Any,
    test: RouterTest | None,
) -> tuple[ProbeResult, ...]:
    """The good answers of ``found`` that are also about this router.

    The main router: they went through it. An access point: only while its
    own test reaches the main router, and names only if it asks it for names.
    """
    if found is None or found.main is None:
        return ()
    main = found.main
    is_main = entry_id == main.entry_id
    if not is_main and (
        test is None or not test.received or next_hop_of(data) != main.address
    ):
        return ()
    out = []
    for probe in found.probes:
        if probe.outcome not in (ProbeOutcome.OK, ProbeOutcome.NXDOMAIN):
            continue
        if probe.stage is Stage.DNS:
            if not found.dns_at_main:
                continue
            if not is_main and not _uses_as_resolver(data, main.address):
                continue
        elif probe.stage is not Stage.INTERNET:
            continue
        via = probe.via if is_main else frozenset()
        out.append(replace(probe, subject=subject, via=via))
    return tuple(out)


def ha_hint(*, on: bool, found: AutoRound | None) -> str | None:
    """Why the chain of Home Assistant may have gaps, as a code."""
    if not on:
        return HINT_AUTO_OFF
    if found is None:
        return HINT_WAITING
    return HINT_NO_MAIN_ROUTER if found.main is None else None


def router_hint(
    *,
    on: bool,
    tests_on: bool,
    found: AutoRound | None,
    entry_id: str,
    data: Any,
    test: RouterTest | None,
    tried: bool,
) -> str | None:
    """Why the chain of a router may have gaps, as a code.

    ``tried``: its test ran or was left out for a reason of its own.
    """
    missing = ha_hint(on=on, found=found)
    if missing is not None or found is None or found.main is None:
        return missing
    if not any(
        p.stage is Stage.INTERNET and p.outcome is ProbeOutcome.OK for p in found.probes
    ):
        return HINT_OUTAGE  # shown at Home Assistant, not once more per router
    if entry_id == found.main.entry_id:
        return None
    if not tests_on:
        return HINT_TESTS_OFF
    if test is None:
        return HINT_NO_TEST if tried else HINT_WAITING
    if next_hop_of(data) != found.main.address or not _uses_as_resolver(
        data, found.main.address
    ):
        return HINT_OTHER_PATH
    return None
