"""Fleet channel suggestion and unavoidable conflicts (pure, no HA, no I/O).

1.59.12 (plan ``docs/plans/2026-12-21-wlan-funkanalyse-last.md``, V5). Input
are the radios of :mod:`channel_plan` (built from the normal poll) and the
mesh pairs proven there; nothing here reads a router or changes a channel.
The integration never applies a suggestion: it is display only.

Per band, :func:`suggest_band` searches the channel assignment with

1. the fewest conflicting pairs (same channel or overlapping blocks; proven
   mesh pairs share their channel and never count),
2. then the fewest changed radios,
3. then the fewest radios on DFS channels.

Mesh partners move together. Repeater uplinks (``backhaul``) stay where they
are. Widths stay as they are; ``max_width`` gives the width alternative
(80 instead of 160 MHz).

Allowed channels: only what a mapping ``(entry_id, phy, band) -> channels``
says (for example a radio's ``iwinfo freqlist``). Where it says nothing, the
candidates are a common default (2.4 GHz 1/6/11, 5 GHz 36–64 and 100–140) plus
the radio's own current channels, and the suggestion is marked unverified
(:data:`NOTE_ALLOWED_UNKNOWN`). DFS channels are flagged on every assignment
(``dfs``); they are never presented as safe.

Neighbour networks are not part of the input: the numbers are computed from
the fleet's own radios, not measured.

:func:`fleet_plan` puts it together: the findings of
:func:`channel_plan.analyze` with each conflict flagged ``unavoidable`` when
its band is already at its minimum, and per band the counts
``conflicts`` = ``unavoidable`` + ``avoidable``, where ``unavoidable`` is the
minimum no channel choice at today's widths avoids. The Repairs issue counts
``avoidable`` only.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any

from .channel_plan import (
    _CENTERS_5G,
    BAND_5,
    BAND_6,
    BAND_24,
    CONFLICT_TYPES,
    FINDING_SAME_CHANNEL,
    STANDARD_24_CHANNELS,
    MeshPairs,
    PairEvidence,
    Radio,
    RadioKey,
    _derive_center,
    analyze,
    is_dfs,
    pair_kind,
    rf_downgraded,
)

_LOGGER = logging.getLogger(__name__)

NOTE_ALLOWED_UNKNOWN = "allowed_channels_unknown"
# Width of the alternative variant for radios wider than this.
WIDTH_VARIANT_MHZ = 80
# Search budget per band (partial assignments looked at). The real fleet of
# 2026-12-21 needs well under a thousand per band; above the budget the best
# plan found so far is returned with ``exact`` False and does not count as
# the minimum (its conflicts then all count as avoidable). Bounds one
# evaluation on the event loop (about 0.3 s for 16 radios in one band on the
# development machine, a few ms for the real fleet); results are cached per
# input, so it runs again only when a channel or width changes.
SEARCH_NODE_LIMIT = 20_000

# Candidates where the radio's allowed channels are unknown: channels usable
# in the common regulatory domains (ETSI and FCC both allow 36–64 and
# 100–140; 144 and 149–165 are not allowed everywhere).
DEFAULT_CHANNELS: Mapping[str, tuple[int, ...]] = {
    BAND_24: STANDARD_24_CHANNELS,
    BAND_5: tuple(range(36, 65, 4)) + tuple(range(100, 141, 4)),
}
BAND_ORDER = (BAND_24, BAND_5, BAND_6)

AllowedChannels = Mapping[tuple[str, str, str], Iterable[int]]


@dataclass(frozen=True)
class Assignment:
    """One radio of a suggestion: ``radio`` as suggested, ``before`` as is."""

    radio: Radio
    before: Radio
    allowed_known: bool

    @property
    def changed(self) -> bool:
        """True when channel or width differ from today."""
        return (self.radio.channel, self.radio.width) != (
            self.before.channel,
            self.before.width,
        )

    @property
    def dfs(self) -> bool:
        """True when a 20 MHz sub-channel is a DFS channel (never safe)."""
        return self.radio.band == BAND_5 and is_dfs(self.radio.subchannels())

    def as_attr(self) -> dict[str, Any]:
        """The assignment as a compact dict (panel, attributes)."""
        return {
            "router": self.radio.router,
            "radio": self.radio.phy,
            "channel_now": self.before.channel,
            "width_now": self.before.width,
            "channel": self.radio.channel,
            "width_mhz": self.radio.width,
            "subchannels": _subchannels(self.radio),
            "changed": self.changed,
            "dfs": self.dfs,
            "allowed_known": self.allowed_known,
        }


@dataclass(frozen=True)
class BandSuggestion:
    """The best assignment found for one band."""

    band: str
    assignments: tuple[Assignment, ...]
    conflicts: int
    exact: bool

    @property
    def verified(self) -> bool:
        """True only when every radio's allowed channels were known."""
        return all(a.allowed_known for a in self.assignments)

    def as_attr(self) -> dict[str, Any]:
        """The suggestion as a compact dict (panel, attributes)."""
        return {
            "band": self.band,
            "conflicts": self.conflicts,
            "exact": self.exact,
            "verified": self.verified,
            "note": None if self.verified else NOTE_ALLOWED_UNKNOWN,
            "radios": [a.as_attr() for a in self.assignments],
        }


def suggest_band(
    radios: Iterable[Radio],
    band: str,
    *,
    mesh_pairs: MeshPairs | None = None,
    allowed: AllowedChannels | None = None,
    max_width: int | None = None,
) -> BandSuggestion:
    """The suggestion for one band (2.4 or 5 GHz; 6 GHz: today's channels).

    See the module docstring for the order of the goals. Never raises on
    odd input: a radio without candidates keeps its channel.
    """
    mine = tuple(sorted((r for r in radios if r.band == band), key=_order))
    keys = {r.key for r in mine}
    mesh = frozenset(
        p for p in (mesh_pairs or frozenset()) if all(k in keys for k in p)
    )
    known = tuple(
        sorted(
            (key, frozenset(int(c) for c in channels))
            for key, channels in (allowed or {}).items()
            if key[2] == band
        )
    )
    return _suggest_cached(mine, band, mesh, known, max_width)


def fleet_plan(
    radios: list[Radio],
    *,
    mesh_pairs: MeshPairs | None = None,
    rf: PairEvidence | None = None,
    allowed: AllowedChannels | None = None,
) -> dict[str, Any]:
    """Findings, counts and suggestions of the whole fleet (no I/O).

    ``findings``: :func:`channel_plan.analyze` (with ``entry_ids``); every
    conflict carries ``unavoidable`` (True when its band is at its minimum).
    ``conflicts`` / ``avoidable`` / ``unavoidable``: sums over the bands;
    ``bands``: per band the counts, the suggestion and the width variant;
    ``mesh_pairs``: the proven mesh pairs as radio dicts.
    """
    mesh = mesh_pairs or frozenset()
    findings = analyze(radios, rf=rf, mesh_pairs=mesh)
    conflicts = [
        f for f in findings if f["type"] in CONFLICT_TYPES and not rf_downgraded(f)
    ]
    present = {r.band for r in radios}
    bands: list[dict[str, Any]] = []
    at_minimum: set[str] = set()
    for band in [b for b in BAND_ORDER if b in present]:
        count = sum(1 for f in conflicts if f["band"] == band)
        suggestion: BandSuggestion | None = None
        variant: BandSuggestion | None = None
        if band in DEFAULT_CHANNELS:
            suggestion = suggest_band(radios, band, mesh_pairs=mesh, allowed=allowed)
            if any(r.band == band and r.width > WIDTH_VARIANT_MHZ for r in radios):
                variant = suggest_band(
                    radios,
                    band,
                    mesh_pairs=mesh,
                    allowed=allowed,
                    max_width=WIDTH_VARIANT_MHZ,
                )
        # Only an exact minimum makes conflicts unavoidable: anything else
        # (6 GHz, search budget hit) counts as avoidable, one hint too many.
        minimum = suggestion.conflicts if suggestion and suggestion.exact else 0
        unavoidable = min(count, minimum)
        if count and unavoidable == count:
            at_minimum.add(band)
        bands.append(
            {
                "band": band,
                "conflicts": count,
                "minimum": minimum,
                "unavoidable": unavoidable,
                "avoidable": count - unavoidable,
                "verified": bool(suggestion and suggestion.verified),
                "suggestion": suggestion.as_attr() if suggestion else None,
                "width_variant": (
                    {**variant.as_attr(), "width_mhz": WIDTH_VARIANT_MHZ}
                    if variant
                    else None
                ),
            }
        )
    flagged = [
        {**f, "unavoidable": f["band"] in at_minimum} if f in conflicts else f
        for f in findings
    ]
    by_key = {r.key: r for r in radios}
    return {
        "findings": flagged,
        "conflicts": len(conflicts),
        "avoidable": sum(b["avoidable"] for b in bands),
        "unavoidable": sum(b["unavoidable"] for b in bands),
        "bands": bands,
        "mesh_pairs": _mesh_attr(mesh, by_key),
    }


# --- search -------------------------------------------------------------------------


@lru_cache(maxsize=16)
def _suggest_cached(
    radios: tuple[Radio, ...],
    band: str,
    mesh: MeshPairs,
    known: tuple[tuple[tuple[str, str, str], frozenset[int]], ...],
    max_width: int | None,
) -> BandSuggestion:
    allowed = {key[:2]: channels for key, channels in known}
    units = _units(radios, mesh)
    options = [_unit_options(unit, band, allowed, max_width) for unit in units]
    search = _Search(units, options, mesh)
    search.run()
    chosen = search.best_choice
    assignments = tuple(
        Assignment(
            radio=new,
            before=old,
            allowed_known=old.key in allowed,
        )
        for unit, pick in zip(units, chosen, strict=True)
        for old, new in zip(unit, pick, strict=True)
    )
    ordered = tuple(sorted(assignments, key=lambda a: _order(a.before)))
    if not search.exact:
        _LOGGER.debug(
            "Channel suggestion %s: search budget of %d reached",
            band,
            SEARCH_NODE_LIMIT,
        )
    return BandSuggestion(
        band=band, assignments=ordered, conflicts=search.best[0], exact=search.exact
    )


class _Search:
    """Branch and bound over the units' options (lexicographic cost)."""

    def __init__(
        self,
        units: list[tuple[Radio, ...]],
        options: list[list[tuple[Radio, ...]]],
        mesh: MeshPairs,
    ) -> None:
        self.units = units
        self.options = options
        self.mesh = mesh
        self.best: tuple[int, int, int] = (1 << 30, 1 << 30, 1 << 30)
        self.best_choice: list[tuple[Radio, ...]] = [opts[0] for opts in options]
        self.nodes = 0
        self.exact = True

    def run(self) -> None:
        self._step(0, [], [], (0, 0, 0))

    def _step(
        self,
        index: int,
        placed: list[Radio],
        choice: list[tuple[Radio, ...]],
        cost: tuple[int, int, int],
    ) -> None:
        if cost >= self.best:
            return
        if index == len(self.units):
            self.best, self.best_choice = cost, list(choice)
            return
        unit = self.units[index]
        scored = []
        for option in self.options[index]:
            added = sum(
                1
                for new in option
                for other in placed
                if _conflict(new, other, self.mesh)
            )
            changes = sum(
                1
                for old, new in zip(unit, option, strict=True)
                if (old.channel, old.width) != (new.channel, new.width)
            )
            dfs = sum(
                1 for new in option if new.band == BAND_5 and is_dfs(new.subchannels())
            )
            scored.append(((added, changes, dfs), option))
        # cheapest first: the first leaf is the greedy plan, a tight bound
        scored.sort(key=lambda item: item[0])
        for (added, changes, dfs), option in scored:
            self.nodes += 1
            if self.nodes > SEARCH_NODE_LIMIT:
                self.exact = False
                return
            self._step(
                index + 1,
                placed + list(option),
                choice + [option],
                (cost[0] + added, cost[1] + changes, cost[2] + dfs),
            )
            if not self.exact:
                return


def _conflict(a: Radio, b: Radio, mesh: MeshPairs) -> bool:
    kind = pair_kind(a, b)
    if kind is None:
        return False
    return not (kind == FINDING_SAME_CHANNEL and frozenset({a.key, b.key}) in mesh)


def _units(radios: tuple[Radio, ...], mesh: MeshPairs) -> list[tuple[Radio, ...]]:
    """Radios that have to move together (mesh groups), others alone."""
    parent: dict[RadioKey, RadioKey] = {r.key: r.key for r in radios}

    def find(key: RadioKey) -> RadioKey:
        while parent[key] != key:
            key = parent[key]
        return key

    for pair in mesh:
        a, b = sorted(pair)
        parent[find(a)] = find(b)
    groups: dict[RadioKey, list[Radio]] = {}
    for radio in radios:
        groups.setdefault(find(radio.key), []).append(radio)
    return [tuple(group) for group in groups.values()]


def _unit_options(
    unit: tuple[Radio, ...],
    band: str,
    allowed: Mapping[RadioKey, frozenset[int]],
    max_width: int | None,
) -> list[tuple[Radio, ...]]:
    """Every channel the whole unit can share; today's channel first."""
    lead = unit[0]
    out: list[tuple[Radio, ...]] = []
    seen: set[tuple[int, ...]] = set()
    for channel in _primaries(lead, band, allowed, max_width):
        option: list[Radio] = []
        for radio in unit:
            moved = _place(radio, band, channel, allowed, max_width)
            if moved is None:
                break
            option.append(moved)
        else:
            sig = tuple((r.channel, r.width) for r in option)
            if sig not in seen:
                seen.add(sig)
                out.append(tuple(option))
    if not out:  # nothing fits: the unit keeps today's channels
        out.append(unit)
    return out


def _width(radio: Radio, max_width: int | None) -> int:
    if max_width is None or radio.width <= max_width:
        return radio.width
    return max_width


def _allowed_set(
    radio: Radio, band: str, allowed: Mapping[RadioKey, frozenset[int]]
) -> frozenset[int]:
    known = allowed.get(radio.key)
    if known is not None:
        return known
    return frozenset(DEFAULT_CHANNELS.get(band, ())) | frozenset(_subchannels(radio))


def _primaries(
    radio: Radio,
    band: str,
    allowed: Mapping[RadioKey, frozenset[int]],
    max_width: int | None,
) -> list[int]:
    """Candidate primary channels of a radio, today's first."""
    if radio.backhaul:
        return [radio.channel]  # a repeater uplink follows its parent
    channels = _allowed_set(radio, band, allowed)
    width = _width(radio, max_width)
    out: list[int] = []
    if band == BAND_24:
        out = [c for c in STANDARD_24_CHANNELS if c in channels] or sorted(channels)
    elif width == 20:
        out = sorted(channels)
    else:
        n = width // 20
        for center in _CENTERS_5G.get(width, ()):
            subs = [center - 2 * (n - 1) + 4 * i for i in range(n)]
            if all(s in channels for s in subs):
                out.append(radio.channel if radio.channel in subs else subs[0])
    if radio.channel in out:
        out.remove(radio.channel)
        out.insert(0, radio.channel)
    return out


def _place(
    radio: Radio,
    band: str,
    channel: int,
    allowed: Mapping[RadioKey, frozenset[int]],
    max_width: int | None,
) -> Radio | None:
    """The radio on ``channel`` (its width, or ``max_width``); None: not allowed."""
    width = _width(radio, max_width)
    if radio.backhaul and (channel, width) != (radio.channel, radio.width):
        return None
    if (channel, width) == (radio.channel, radio.width):
        return radio
    center = _derive_center(band, channel, width, None)
    moved = replace(radio, channel=channel, width=width, center=center)
    channels = _allowed_set(radio, band, allowed)
    subs = [channel] if band == BAND_24 else _subchannels(moved)
    return moved if all(s in channels for s in subs) else None


def _subchannels(radio: Radio) -> list[int]:
    return [radio.channel] if radio.band == BAND_24 else radio.subchannels()


def _order(radio: Radio) -> tuple[str, str]:
    return (radio.router, radio.phy)


def _mesh_attr(
    mesh: MeshPairs, by_key: Mapping[RadioKey, Radio]
) -> list[list[dict[str, Any]]]:
    out: list[list[dict[str, Any]]] = []
    for pair in mesh:
        radios = [by_key[k] for k in pair if k in by_key]
        if len(radios) != 2:
            continue
        out.append(
            [
                {
                    "router": r.router,
                    "radio": r.phy,
                    "band": r.band,
                    "channel": r.channel,
                }
                for r in sorted(radios, key=_order)
            ]
        )
    return sorted(out, key=lambda p: [(r["router"], r["radio"]) for r in p])
