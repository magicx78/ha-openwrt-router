"""Firmware updates: which router may be updated, and in which order.

Pure logic, no Home Assistant and no router call. The rules:

* Only to a newer release of the **same series** (25.12.1 -> 25.12.7) that the
  release check has proven for exactly this device. A jump to another series
  can need manual steps and is left to a person.
* One router after the other, the farthest from the gateway first, the
  gateway last: a router that others hang on (mesh, repeater) restarts only
  after those are done, and the internet connection every build needs stays up
  until the end.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any, Final

from .release_check import (
    STATUS_CURRENT,
    STATUS_OUTDATED,
    RouterFacts,
    Verdict,
    parse_version,
)

BLOCK_CURRENT: Final = "current"
BLOCK_NEW_SERIES: Final = "new_series"
BLOCK_NO_MEMORY: Final = "no_memory"
BLOCK_NOT_RELEASED: Final = "not_released"
BLOCK_OFFLINE: Final = "offline"
BLOCK_TOO_OLD: Final = "too_old"
# owut (which keeps the installed packages) is part of the images since then.
_FIRST_SERIES: Final = (25, 12)


class Step(StrEnum):
    """Where one router of a run is."""

    WAITING = "waiting"
    CHECKING = "checking"
    BACKUP = "backup"
    BUILDING = "building"
    INSTALLING = "installing"
    RESTARTING = "restarting"
    VERIFYING = "verifying"
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"


# From here on the router may already run the new release.
WRITING: Final = frozenset({Step.INSTALLING, Step.RESTARTING, Step.VERIFYING})
FINAL: Final = frozenset({Step.DONE, Step.FAILED, Step.SKIPPED})


@dataclass(frozen=True, slots=True)
class Candidate:
    """One router; ``blocked`` is a fixed code, None: may be updated."""

    entry_id: str
    title: str
    installed: str | None
    target: str | None
    blocked: str | None
    gateway: bool = False
    hops: int | None = None  # None: its place in the network is not known


def too_small(tmpfs: Any, need_kb: int) -> bool:
    """Whether the image can never fit into /tmp, not even right after a restart.

    ``tmpfs`` is what the poll read; an unknown size (0 or missing) is no
    verdict, the check on the router then decides.
    """
    total = tmpfs.get("total_mb") if isinstance(tmpfs, Mapping) else None
    return isinstance(total, int | float) and 0 < total * 1024 < need_kb


def judge(facts: RouterFacts, verdict: Verdict, online: bool) -> str | None:
    """Why this router cannot be updated from here; None if it can."""
    if verdict.status == STATUS_CURRENT:
        return BLOCK_CURRENT
    if verdict.status != STATUS_OUTDATED:
        return verdict.reason or "unknown"
    old, new = parse_version(facts.version), parse_version(verdict.latest)
    if old is None or new is None or old[:2] != new[:2]:
        return BLOCK_NEW_SERIES
    if old[:2] < _FIRST_SERIES:
        return BLOCK_TOO_OLD
    return None if online else BLOCK_OFFLINE


def place(
    candidates: Iterable[Candidate], node_ids: Mapping[str, str], snapshot: Any
) -> list[Candidate]:
    """Add gateway and distance from the mesh snapshot, then sort.

    ``node_ids``: entry id -> node id. Links are walked in both directions;
    managed and unmanaged switches count as a hop, which changes no order.
    """
    snapshot = snapshot if isinstance(snapshot, Mapping) else {}
    kinds: dict[str, bool] = {}  # router/switch node -> is it a gateway
    for node in snapshot.get("nodes") or ():
        if node.get("type") in ("router", "switch"):
            gateway = node["type"] == "router" and node.get("role") == "gateway"
            kinds[str(node.get("id"))] = gateway
    links: dict[str, set[str]] = {}
    for edge in snapshot.get("edges") or ():
        a, b = str(edge.get("from")), str(edge.get("to"))
        if a in kinds and b in kinds:
            links.setdefault(a, set()).add(b)
            links.setdefault(b, set()).add(a)
    hops = {node: 0 for node, gateway in kinds.items() if gateway}
    queue = deque(hops)
    while queue:
        node = queue.popleft()
        for other in links.get(node, ()):
            if other not in hops:
                hops[other] = hops[node] + 1
                queue.append(other)
    placed = [
        replace(
            item,
            gateway=kinds.get(node_ids.get(item.entry_id, ""), False),
            hops=hops.get(node_ids.get(item.entry_id, "")),
        )
        for item in candidates
    ]
    return sorted(placed, key=_order)


def _order(item: Candidate) -> tuple[bool, float, str]:
    # A router of unknown place may hang on any other one: it goes first.
    far = float("inf") if item.hops is None else item.hops
    return (item.gateway, -far, item.title.casefold())
