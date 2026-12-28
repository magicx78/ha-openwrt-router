"""What stops working when one router fails (pure logic, no HA, no router call).

For every router the answer names the routers behind it, the devices on it
and whether the internet goes with it. What is known and what is only likely
is kept apart:

* **sure**: seen in a port table, or every link on the way was measured by
  LLDP, by the managed switch or entered by the owner;
* **likely**: the link was derived, runs over Wi-Fi (a mesh may find another
  way), or the router does not answer and its last list is used;
* **unsure**: nothing says where a router hangs, so it cannot be ruled out.

Where a Wi-Fi device goes afterwards is its own decision, so "moves" is never
sure. It needs evidence: another router hears the device now, or the device
signed in there within the last day. The same network name elsewhere is only
a "maybe".
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from .client_stability import NodeSignal

# Starting value, not calibrated: weaker than this is no usable reception.
REACH_DBM: Final = -80

LOST: Final = "lost"  # no connection at all
MOVES: Final = "moves"  # probably goes to the router in "to"
MAYBE: Final = "maybe"  # could, nothing measured
CUT: Final = "cut"  # its router runs on, but has no way out
FATES: Final = (LOST, CUT, MAYBE, MOVES)

_ROUTER_LINKS: Final = frozenset(
    {"lan_uplink", "wifi_uplink", "mesh_member", "router_uplink"}
)
_MEASURED: Final = frozenset({"lldp", "switch_fdb", "manual"})


@dataclass(frozen=True)
class Router:
    """One router as its last poll describes it; ``id`` is its snapshot node."""

    id: str
    name: str
    online: bool = True
    main: bool = False
    dhcp: bool = False
    host: str | None = None
    # interface -> (band, network)
    interfaces: Mapping[str, tuple[str | None, str | None]] = field(
        default_factory=dict
    )
    # every MAC of the router itself, lower case
    macs: frozenset[str] = frozenset()
    # device MAC (lower case) -> port
    fdb: Mapping[str, str] = field(default_factory=dict)
    # MACs of its established mesh peers, lower case
    peers: frozenset[str] = frozenset()
    # device MAC (upper case) -> who hears it
    heard: Mapping[str, Sequence[NodeSignal]] = field(default_factory=dict)
    # device MAC (upper case) -> sign-ins of the last 24 h
    sign_ins: Mapping[str, int] = field(default_factory=dict)

    @property
    def networks(self) -> frozenset[str]:
        """Names of the networks it sends."""
        return frozenset(n for _band, n in self.interfaces.values() if n)


@dataclass(frozen=True)
class Device:
    """One connected device and where it hangs."""

    mac: str  # lower case
    router: str
    wifi: bool
    network: str | None = None
    # cable: other devices or routers share the port, so a switch sits there
    shared: bool = False


@dataclass(frozen=True)
class _Up:
    parent: str
    measured: bool
    wifi: bool
    guess: bool


@dataclass(frozen=True)
class _Below:
    fate: str
    sure: bool
    via: str | None
    wifi: bool


def _uplinks(snapshot: Mapping[str, Any]) -> tuple[dict[str, _Up], set[frozenset[str]]]:
    """Child -> its way up, and the links whose direction nobody knows."""
    nodes = {
        str(n.get("id"))
        for n in snapshot.get("nodes") or ()
        if n.get("type") in ("router", "switch")
    }
    ups: dict[str, _Up] = {}
    open_links: set[frozenset[str]] = set()
    for edge in snapshot.get("edges") or ():
        a, b = str(edge.get("from")), str(edge.get("to"))
        if (
            edge.get("relationship") not in _ROUTER_LINKS
            or a not in nodes
            or b not in nodes
        ):
            continue
        attrs = edge.get("attributes") or {}
        if attrs.get("direction_known") is False:
            open_links.add(frozenset((a, b)))
            continue
        method = str(attrs.get("detection_method") or "")
        wifi = edge["relationship"] == "wifi_uplink" or attrs.get("link_type") == "wifi"
        guess = bool(edge.get("inferred"))
        up = _Up(
            parent=a,
            measured=method in _MEASURED and not guess and not edge.get("stale"),
            wifi=wifi,
            guess=guess,
        )
        if b not in ups or (ups[b].guess and not guess):
            ups[b] = up
    return ups, open_links


def _way(ups: Mapping[str, _Up], start: str) -> list[tuple[str, _Up]]:
    """The links from ``start`` to the top; a loop ends it."""
    way: list[tuple[str, _Up]] = []
    seen = {start}
    node = start
    while node in ups:
        up = ups[node]
        way.append((node, up))
        node = up.parent
        if node in seen:
            break
        seen.add(node)
    return way


class _Network:
    """The fleet with its links; answers for one failing router at a time."""

    def __init__(self, routers: Sequence[Router], snapshot: Mapping[str, Any]) -> None:
        self.routers = {r.id: r for r in routers}
        self.ups, self.open_links = _uplinks(snapshot)
        self.ways = {r.id: _way(self.ups, r.id) for r in routers}
        self.owner = {mac: r.id for r in routers for mac in r.macs}
        self.main_macs = frozenset(m for r in routers if r.main for m in r.macs)
        self.has_main = any(r.main for r in routers)
        self.up_ports = {r.id: self._up_ports(r) for r in routers}
        self.above = {r.id: self._above(r) for r in routers}

    def _up_ports(self, router: Router) -> frozenset[str] | None:
        """The ports towards the main router; None: its table does not tell."""
        if not router.fdb:
            return None
        if router.main:
            return frozenset()
        ports = frozenset(router.fdb[m] for m in self.main_macs if m in router.fdb)
        if not ports and (up := self.ups.get(router.id)) is not None and up.wifi:
            return ports  # its way up is the radio: every port leads away
        return ports or None

    def behind(self, top: Router, other: Router) -> bool | None:
        """Does ``top``'s own port table put ``other`` behind it?"""
        up_ports = self.up_ports[top.id]
        if up_ports is None:
            return None
        seen = {top.fdb[m] for m in other.macs if m in top.fdb}
        if not seen:
            return None
        if seen <= up_ports:
            return False
        return None if seen & up_ports else True

    def _above(self, router: Router) -> frozenset[str]:
        """The routers on its way to the internet: port tables and links.

        Links alone are not enough: several access points seen on one port of
        the main router look like neighbours at a switch even when one hangs
        behind the other. The port table of the one in between tells.
        """
        parents = {up.parent for _n, up in self.ways[router.id]}
        return frozenset(
            top.id
            for top in self.routers.values()
            if top.id != router.id
            and (
                (table := self.behind(top, router)) is True
                or (table is None and top.id in parents)
            )
        )

    def _depth(self, rid: str) -> tuple[int, int]:
        return len(self.above[rid]), len(self.ways[rid])

    def below(self, top: Router) -> tuple[dict[str, _Below], list[str]]:
        """The routers that hang on ``top``, and those nobody can place."""
        found: dict[str, _Below] = {}
        unsure: list[str] = []
        for other in self.routers.values():
            if other.id == top.id or other.main:
                continue
            way = self.ways[other.id]
            steps: list[_Up] = []
            hit = False
            for _node, up in way:
                steps.append(up)
                if up.parent == top.id:
                    hit = True
                    break
            table = self.behind(top, other)
            wifi = bool(steps) and hit and any(s.wifi for s in steps)
            if hit and table is False and any(s.guess for s in steps):
                hit = False  # the guess is wrong: top sees it on the way up
            if hit or table is True:
                if top.main:  # whatever the way: without it there is no way out
                    sure = top.online and (
                        table is True or not any(s.guess for s in steps)
                    )
                else:
                    sure = (
                        top.online
                        and not wifi
                        and table is not False
                        and (table is True or all(s.measured for s in steps))
                    )
                found[other.id] = _Below(CUT, sure, None, wifi)
            elif table is None and self._unplaced(top, other):
                unsure.append(other.id)
        for rid, hang in found.items():  # the router it hangs on directly
            between = self.above[rid] & set(found)
            if between:
                via = max(sorted(between), key=self._depth)
                found[rid] = _Below(hang.fate, hang.sure, via, hang.wifi)
        self._other_ways(top, found)
        return found, unsure

    def _unplaced(self, top: Router, other: Router) -> bool:
        """Nothing rules out that ``other`` hangs on ``top``."""
        if frozenset((top.id, other.id)) in self.open_links:
            return True
        # top hangs on other: other cannot hang on top
        if any(up.parent == other.id for _n, up in self.ways[top.id]):
            return False
        up = self.ups.get(other.id)
        if top.main or up is None:
            return up is None
        if up.wifi and other.peers:  # its mesh peers are known
            return top.id in {self.owner.get(mac) for mac in other.peers}
        return up.guess

    def _other_ways(self, top: Router, found: dict[str, _Below]) -> None:
        """A cut router with a mesh peer that runs on finds another way."""
        links: dict[str, set[str]] = {}
        for router in self.routers.values():
            if not router.online:
                continue
            for mac in router.peers:
                peer = self.owner.get(mac)
                if peer and peer != router.id and self.routers[peer].online:
                    links.setdefault(router.id, set()).add(peer)
                    links.setdefault(peer, set()).add(router.id)
        alive = {r for r in self.routers if r != top.id and r not in found}
        if top.main:
            alive = {r for r in alive if self.routers[r].main}
        changed = True
        while changed:
            changed = False
            for rid in sorted(found):
                if found[rid].fate != CUT:
                    continue
                via = sorted(links.get(rid, set()) & alive)
                # its parent found another way, so it keeps its own link
                parent = next(
                    (
                        up.parent
                        for _n, up in self.ways[rid]
                        if up.parent in self.routers
                    ),
                    None,
                )
                kept = parent if parent in found and parent in alive else None
                if not via and kept is None:
                    continue
                found[rid] = _Below(
                    MOVES, False, via[0] if via else kept, found[rid].wifi
                )
                alive.add(rid)
                changed = True

    def cable_devices(self, skip: Iterable[str]) -> list[Device]:
        """Devices on the ports, each at the lowest router that sees it."""
        skipped = {*skip, *self.owner}
        found: dict[str, tuple[str, str]] = {}
        busy: dict[tuple[str, str], int] = {}
        for rid in sorted(sorted(self.routers), key=self._depth, reverse=True):
            router = self.routers[rid]
            up_ports = self.up_ports[rid]
            if up_ports is None:
                continue
            for mac, port in router.fdb.items():
                if port in up_ports or port.startswith("wan") or _multicast(mac):
                    continue
                busy[rid, port] = busy.get((rid, port), 0) + 1
                if mac not in skipped:
                    found.setdefault(mac, (rid, port))
        return [
            Device(mac, rid, wifi=False, shared=busy[rid, port] > 1)
            for mac, (rid, port) in sorted(found.items())
        ]


def _multicast(mac: str) -> bool:
    try:
        return bool(int(mac[:2], 16) & 1) or not mac.strip("0:")
    except ValueError:
        return True


def _hears(
    device: Device, routers: Sequence[Router], targets: Mapping[str, Router]
) -> tuple[Router, int] | None:
    """The target that hears the device best, in the device's own network."""
    by_host = {r.host.strip().lower(): r for r in routers if r.host}
    best: tuple[Router, int] | None = None
    for view in routers:
        for seen in view.heard.get(device.mac.upper(), ()):
            if seen.signal is None or seen.signal < REACH_DBM:
                continue
            host, _, node = seen.node.rpartition("#")
            owner = by_host.get(host.strip().lower()) if host else view
            if owner is None or owner.id not in targets:
                continue
            info = owner.interfaces.get(node.removeprefix("hostapd."))
            if info is None or info[1] != device.network:
                continue
            if best is None or seen.signal > best[1]:
                best = (owner, seen.signal)
    return best


def _wifi_fate(
    device: Device,
    routers: Sequence[Router],
    alive: Mapping[str, Router],
    complete: bool,
) -> dict[str, Any]:
    """Where a Wi-Fi device of the failed router can go."""
    if device.network is None:
        # which network it uses is not known, so neither is who else sends it
        known = any(r.networks for r in alive.values())
        return {"fate": MAYBE if known else LOST, "sure": False}
    senders = {i: r for i, r in alive.items() if device.network in r.networks}
    if not senders:
        return {"fate": LOST, "sure": complete}
    running = {i: r for i, r in senders.items() if r.online}
    if (best := _hears(device, routers, running)) is not None:
        return {
            "fate": MOVES,
            "sure": False,
            "to": best[0].name,
            "dbm": best[1],
            "why": "heard",
        }
    mac = device.mac.upper()
    before = [r for r in running.values() if r.sign_ins.get(mac, 0) > 0]
    if before:
        last = min(before, key=lambda r: (-r.sign_ins[mac], r.name))
        return {"fate": MOVES, "sure": False, "to": last.name, "why": "before"}
    return {"fate": MAYBE, "sure": False}


def _one(
    net: _Network,
    top: Router,
    devices: Sequence[Device],
    names: Mapping[str, str],
    ha_mac: str | None,
    complete: bool,
) -> dict[str, Any]:
    """The answer for one failing router."""
    below, unsure = net.below(top)
    alive = {
        r.id: r
        for r in net.routers.values()
        if r.id != top.id and (r.id not in below or below[r.id].fate != CUT)
    }
    # Without the main router its access points still send their networks.
    targets = (
        {r.id: r for r in net.routers.values() if r.id != top.id} if top.main else alive
    )
    routers = list(net.routers.values())
    rows: list[dict[str, Any]] = []
    ha = "unknown" if ha_mac is None else "stays"
    ha_sure = False
    affected = 0
    per_router: dict[str, int] = {}
    for device in devices:
        per_router[device.router] = per_router.get(device.router, 0) + 1
        fate: dict[str, Any]
        if device.router == top.id:
            if device.wifi:
                fate = _wifi_fate(device, routers, targets, complete)
            elif top.main and device.shared:
                # behind a switch: it still reaches what else is on the switch
                fate = {"fate": CUT, "sure": top.online}
            else:
                fate = {"fate": LOST, "sure": True}
        elif device.router in below and below[device.router].fate == CUT:
            fate = {"fate": CUT, "sure": below[device.router].sure}
        else:
            continue
        if not top.online:
            fate["sure"] = False
        affected += 1
        if device.mac == ha_mac:
            ha_sure = bool(fate["sure"])
            ha = {LOST: "lost", CUT: "lost"}.get(fate["fate"], "maybe")
            if top.main and fate["fate"] == CUT:
                ha = "maybe"  # a switch or access point may still lead to it
        rows.append(
            {
                "name": names.get(device.mac),
                "id": device.mac[-5:].upper(),
                "router": net.routers[device.router].name,
                "here": device.router == top.id,
                "wifi": device.wifi,
                "to": None,
                "dbm": None,
                "why": None,
                **fate,
            }
        )
    rows.sort(
        key=lambda d: (
            FATES.index(d["fate"]),
            d["name"] is None,
            str(d["name"] or "").casefold(),
            d["id"],
        )
    )
    if ha_mac is not None and not any(d.mac == ha_mac for d in devices):
        ha = "unknown"
    elsewhere = {n for r in targets.values() for n in r.networks}
    mains = [r for r in net.routers.values() if r.main]
    return {
        "id": top.id,
        "name": top.name,
        "main": top.main,
        "online": top.online,
        "internet": "unknown"
        if not mains
        else "stays"
        if not top.main
        else "gone"
        if len(mains) == 1
        else "part",
        "dhcp": top.dhcp,
        "cable_known": net.up_ports[top.id] is not None,
        "only_here": sorted(top.networks - elsewhere),
        "routers": [
            {
                "id": rid,
                "name": net.routers[rid].name,
                "fate": hang.fate,
                "sure": hang.sure,
                "via": net.routers[hang.via].name if hang.via else None,
                "wifi": hang.wifi,
                "devices": per_router.get(rid, 0),
            }
            for rid, hang in sorted(
                below.items(), key=lambda i: net.routers[i[0]].name.casefold()
            )
        ],
        "unsure": sorted((net.routers[r].name for r in unsure), key=str.casefold),
        "devices": rows,
        "counts": {fate: sum(d["fate"] == fate for d in rows) for fate in FATES},
        "affected": affected,
        "ha": ha,
        "ha_sure": ha_sure,
    }


def best_order(answer: Mapping[str, Any], order: Sequence[str]) -> list[str]:
    """``order`` with every router after all that hang on it, main ones last."""
    routers = {r["id"]: r for r in answer["routers"]}
    return sorted(
        (rid for rid in order if rid in routers),
        key=lambda rid: (routers[rid]["main"], len(routers[rid]["routers"])),
    )


def routers_behind(
    routers: Sequence[Router], snapshot: Mapping[str, Any]
) -> dict[str, int]:
    """Router id -> how many routers hang on it (port tables and links)."""
    net = _Network(routers, snapshot)
    return {r.id: len(net.below(r)[0]) for r in routers}


def what_if(
    routers: Sequence[Router],
    snapshot: Mapping[str, Any],
    clients: Sequence[Device],
    *,
    names: Mapping[str, str] | None = None,
    skip: Iterable[str] = (),
    ha_mac: str | None = None,
    complete: bool = True,
) -> dict[str, Any]:
    """The panel answer: one entry per router.

    ``clients``: the Wi-Fi devices. ``skip``: MACs that are no device of
    their own (the managed switch). ``complete``: False while a configured
    router has no data, so "no other router sends this network" is not sure.
    MACs are lower case everywhere.
    """
    net = _Network(routers, snapshot)
    wifi = [c for c in clients if c.router in net.routers]
    devices = [*wifi, *net.cable_devices({c.mac for c in clients} | set(skip))]
    return {
        "devices": len(devices),
        "routers": [
            _one(net, r, devices, names or {}, ha_mac, complete) for r in routers
        ],
    }
