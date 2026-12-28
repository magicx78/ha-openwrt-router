"""Which Wi-Fi devices are not on their best router (pure, no HA imports).

Input is what the routers' last polls already said: each router's own client
list, its steering daemon's (usteer) map of who hears whom, the held "sticky"
and "weak" lists of :mod:`client_stability` and the log's 24 h sign-in
counts. No router call, no write, no scan.

A device is listed once, for its most useful finding:

* ``better``: another router hears it at least STICKY_DELTA_DB stronger in the
  same network and band. usteer hears only what its own router hears, so the
  maps of *all* routers are merged: a router without usteer still gets its
  clients compared.
* ``restless``: RESTLESS_SIGN_INS or more sign-ins in 24 h.
* ``weak``: weak for a while and no better router measured. ``compared`` says
  whether another router could be compared at all.

``cause`` separates the routers' part from the device's part. It is what the
settings show, not a proof.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from .client_stability import STICKY_DELTA_DB, NodeSignal

# Startwert, nicht kalibriert.
RESTLESS_SIGN_INS: Final = 20
MAX_DEVICES: Final = 30

KIND_BETTER: Final = "better"
KIND_RESTLESS: Final = "restless"
KIND_WEAK: Final = "weak"
_ORDER: Final = {KIND_BETTER: 0, KIND_RESTLESS: 1, KIND_WEAK: 2}

# Causes at the routers
CAUSE_NO_STEERING: Final = "no_steering"
CAUSE_TWO_RADIOS: Final = "two_radios"
CAUSE_NO_HINT: Final = "no_hint"
# The routers could tell the device, it decides itself
CAUSE_DEVICE: Final = "device"
CAUSE_POSITION: Final = "position"
CAUSE_UNKNOWN: Final = "unknown"

STEERING_OK: Final = "ok"
STEERING_MISSING: Final = "not_available"

NodeInfo = tuple[str | None, str | None]  # (band, network)


@dataclass(frozen=True)
class RouterView:
    """What one router's last poll said."""

    entry_id: str
    name: str
    host: str | None = None
    steering: str | None = None
    # interface -> (band, network)
    interfaces: Mapping[str, NodeInfo] = field(default_factory=dict)
    clients: Sequence[Mapping[str, Any]] = ()
    heard: Mapping[str, Sequence[NodeSignal]] = field(default_factory=dict)
    # MACs whose finding has held for a while
    sticky: frozenset[str] = frozenset()
    weak: frozenset[str] = frozenset()
    sign_ins: Mapping[str, int] = field(default_factory=dict)
    # network -> 802.11v on at this router; missing: unknown
    hints: Mapping[str, bool] = field(default_factory=dict)


@dataclass(frozen=True)
class _Place:
    router: RouterView
    interface: str
    band: str | None
    network: str | None
    signal: int


def _places(routers: Sequence[RouterView]) -> dict[str, _Place]:
    """Where each device is. Listed twice (a stale entry): the stronger one."""
    found: dict[str, _Place] = {}
    for router in routers:
        for client in router.clients:
            mac = str(client.get("mac") or "").upper()
            signal = client.get("signal")
            if (
                not mac
                or isinstance(signal, bool)
                or not isinstance(signal, int)
                or not -120 <= signal < 0
            ):
                continue
            ifname = str(client.get("radio") or "")
            band, network = router.interfaces.get(ifname, (None, None))
            place = _Place(
                router, ifname, band, network or client.get("ssid") or None, signal
            )
            if mac not in found or signal > found[mac].signal:
                found[mac] = place
    return found


def _heard_elsewhere(
    mac: str, place: _Place, routers: Sequence[RouterView]
) -> tuple[RouterView, int] | None:
    """The other router hearing this device best, same network and band only."""
    if place.band is None or place.network is None:
        return None
    by_host = {r.host.strip().lower(): r for r in routers if r.host}
    best: tuple[RouterView, int] | None = None
    for view in routers:
        for seen in view.heard.get(mac, ()):
            if seen.signal is None:
                continue
            host, _, node = seen.node.rpartition("#")
            owner = by_host.get(host.strip().lower()) if host else view
            if owner is None or owner.entry_id == place.router.entry_id:
                continue
            info = owner.interfaces.get(node.removeprefix("hostapd."))
            if info != (place.band, place.network):
                continue
            if best is None or seen.signal > best[1]:
                best = (owner, seen.signal)
    return best


def better_routers(routers: Sequence[RouterView]) -> dict[str, str]:
    """MAC -> name of a clearly better router, by the rule of ``better``."""
    with_wifi = [r for r in routers if r.interfaces]
    out: dict[str, str] = {}
    for mac, place in _places(with_wifi).items():
        if mac not in place.router.sticky and mac not in place.router.weak:
            continue
        other = _heard_elsewhere(mac, place, with_wifi)
        if other is not None and other[1] - place.signal >= STICKY_DELTA_DB:
            out[mac] = other[0].name
    return out


def _twice(router: RouterView) -> set[NodeInfo]:
    """Networks a router sends on two radios of the same band."""
    count: dict[NodeInfo, set[str]] = {}
    for ifname, info in router.interfaces.items():
        if info[0] is not None and info[1] is not None:
            count.setdefault(info, set()).add(ifname.split("-", 1)[0])
    return {info for info, radios in count.items() if len(radios) > 1}


def _steering_gap(routers: Sequence[RouterView]) -> list[RouterView]:
    """Routers without usteer while another one has it."""
    if not any(r.steering == STEERING_OK for r in routers):
        return []
    return [r for r in routers if r.steering == STEERING_MISSING and r.interfaces]


def _cause(
    kind: str,
    place: _Place,
    involved: Sequence[RouterView],
    gap: set[str],
) -> tuple[str, str | None]:
    """(cause, router name it is about)."""
    if kind == KIND_WEAK:
        return CAUSE_POSITION, None
    if kind == KIND_RESTLESS:
        for router in involved:
            if (place.band, place.network) in _twice(router):
                return CAUSE_TWO_RADIOS, router.name
    for router in involved:
        if router.entry_id in gap:
            return CAUSE_NO_STEERING, router.name
    if place.network is not None:
        hint = place.router.hints.get(place.network)
        if hint is False:
            return CAUSE_NO_HINT, place.router.name
        if hint is True and kind == KIND_BETTER:
            return CAUSE_DEVICE, None
    return CAUSE_UNKNOWN, None


def router_choice(
    routers: Sequence[RouterView],
    *,
    names: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """The panel answer: device findings and what is missing at the routers."""
    with_wifi = [r for r in routers if r.interfaces]
    places = _places(with_wifi)
    gap = _steering_gap(with_wifi)
    gap_ids = {r.entry_id for r in gap}
    devices: list[dict[str, Any]] = []
    compared = 0
    for mac, place in places.items():
        other = _heard_elsewhere(mac, place, with_wifi)
        compared += other is not None
        delta = other[1] - place.signal if other else None
        counts = {r.entry_id: r.sign_ins.get(mac, 0) for r in with_wifi}
        sign_ins = sum(counts.values())
        held = mac in place.router.sticky or mac in place.router.weak
        involved = [place.router]
        if other and delta is not None and delta >= STICKY_DELTA_DB and held:
            kind = KIND_BETTER
            involved.append(other[0])
        elif sign_ins >= RESTLESS_SIGN_INS:
            kind = KIND_RESTLESS
            involved = sorted(
                (r for r in with_wifi if counts[r.entry_id]),
                key=lambda r: (-counts[r.entry_id], r.name),
            )
        elif mac in place.router.weak:
            kind = KIND_WEAK
        else:
            continue
        cause, about = _cause(kind, place, involved, gap_ids)
        devices.append(
            {
                "name": (names or {}).get(mac),
                "id": mac[-5:],
                "kind": kind,
                "router": place.router.name,
                "band": place.band,
                "signal_dbm": place.signal,
                "better_router": other[0].name if kind == KIND_BETTER else None,
                "better_dbm": other[1] if kind == KIND_BETTER else None,
                "compared": other is not None,
                "sign_ins_24h": sign_ins,
                "routers": [r.name for r in involved],
                "cause": cause,
                "cause_router": about,
            }
        )
    devices.sort(
        key=lambda d: (
            _ORDER[d["kind"]],
            -(d["better_dbm"] - d["signal_dbm"]) if d["better_dbm"] else 0,
            -d["sign_ins_24h"] if d["kind"] == KIND_RESTLESS else 0,
            d["signal_dbm"],
            d["id"],
        )
    )
    twice = sorted(r.name for r in with_wifi if _twice(r))
    return {
        "state": _state(with_wifi, places, devices),
        "routers": len(with_wifi),
        "total": len(places),
        "compared": compared,
        "counts": {k: sum(d["kind"] == k for d in devices) for k in _ORDER},
        "devices": devices[:MAX_DEVICES],
        "gaps": {
            "no_steering": sorted(r.name for r in gap),
            "two_radios": twice,
            "steering_nowhere": bool(with_wifi)
            and all(r.steering == STEERING_MISSING for r in with_wifi),
        },
    }


def _state(
    routers: Sequence[RouterView],
    places: Mapping[str, _Place],
    devices: Sequence[Mapping[str, Any]],
) -> str:
    if len(routers) < 2:
        return "single"
    if not places:
        return "unknown"
    if any(d["kind"] != KIND_WEAK for d in devices):
        return "hints"
    return "weak_only" if devices else "ok"
