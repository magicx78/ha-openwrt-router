"""Fleet channel suggestion and unavoidable conflicts (pure, no HA, no I/O).

1.59.12 (plan ``docs/plans/2026-12-21-wlan-funkanalyse-last.md``, V5). Input
are the radios of :mod:`channel_plan` (built from the normal poll) and the
mesh pairs proven there; nothing here reads a router or changes a channel.
The integration never applies a suggestion: it is display only.

Per band, :func:`suggest_band` searches the channel assignment with

1. the fewest conflicting pairs (same channel or overlapping blocks; proven
   mesh pairs share their channel and never count; a pair WiFi RF measured
   harmless does not count while both radios keep today's channel and
   width, exactly as in the count of :func:`fleet_plan`),
2. then the fewest changed radios,
3. then the fewest radios on DFS channels.

The search runs in two steps: first it proves the minimum of goal 1
(``exact``), then it improves goals 2 and 3 with what is left of the budget
(``optimal``). Interchangeable radios (same channel, width and candidates,
no mesh, no RF evidence) are searched once, not in every order.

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
:func:`channel_plan.analyze` and per band the counts
``conflicts`` = ``unavoidable`` + ``avoidable``, where ``unavoidable`` is the
minimum that no choice from the candidate channels avoids at today's widths
(the usual channel list while the allowed channels of the devices are
unknown, see above). These are numbers of a band, not of a pair: "at least
``unavoidable`` remain, so up to ``avoidable`` can be avoided". Since
1.59.13 no single conflict is called unavoidable; each carries
``band_at_minimum`` and ``in_suggestion`` (resolved or remains in the
suggestion of its band), and each band lists the pairs the suggestion
resolves and adds. The Repairs issue counts ``avoidable`` and lists every
pair of a band with avoidable conflicts.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any

from .channel_plan import (
    _BAND_LABELS,
    _CENTERS_5G,
    BAND_5,
    BAND_6,
    BAND_24,
    CONFLICT_TYPES,
    FINDING_NON_STANDARD_24,
    FINDING_SAME_CHANNEL,
    RF_STATUS,
    STANDARD_24_CHANNELS,
    MeshPairs,
    PairEvidence,
    Radio,
    RadioKey,
    _derive_center,
    _finding,
    analyze,
    is_dfs,
    pair_kind,
    rf_downgraded,
)

_LOGGER = logging.getLogger(__name__)

NOTE_ALLOWED_UNKNOWN = "allowed_channels_unknown"
# Why a band with conflicts has no proven minimum (band ``minimum_unknown``).
MINIMUM_SEARCH_BUDGET = "search_budget"
MINIMUM_NO_SEARCH = "no_search"
# Width of the alternative variant for radios wider than this.
WIDTH_VARIANT_MHZ = 80
# Work budget of one search (one band and width, both steps together): each
# option tried costs the number of units still open (the bound sums over
# them), each new conflict row the options it compares. The real fleet of
# 2026-12-21 needs about 1 000 per band and 11 000 for the 80 MHz variant.
# Above the budget the best plan so far is returned; if the minimum was not
# proven by then, ``exact`` is False and the band's conflicts all count as
# avoidable (one hint too many rather than one too few). The search runs on
# the event loop (sensor properties and the Repairs monitor are synchronous,
# an executor job would need a second, asynchronous path for the same
# numbers): the budget keeps one search at about 12 ms on the development
# machine even for 24 to 40 radios in one band without interchangeable
# radios, and results are cached per input, so it runs again only when a
# channel or width changes.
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
# Pairs of radios (as they are today) that WiFi RF measured harmless.
HarmlessPairs = frozenset[frozenset[Radio]]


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
    # the conflict minimum is proven (search of goal 1 finished)
    exact: bool
    # also fewest changes and DFS proven (both steps within the budget)
    optimal: bool = False
    nodes: int = 0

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
            "optimal": self.optimal,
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
    harmless: HarmlessPairs | None = None,
) -> BandSuggestion:
    """The suggestion for one band (2.4 or 5 GHz; 6 GHz: today's channels).

    See the module docstring for the order of the goals. ``harmless``: pairs
    of radios (as they are today) WiFi RF measured harmless. Never raises on
    odd input: a radio without candidates keeps its channel.
    """
    mine = tuple(sorted((r for r in radios if r.band == band), key=_order))
    keys = {r.key for r in mine}
    mesh = frozenset(
        p for p in (mesh_pairs or frozenset()) if all(k in keys for k in p)
    )
    present = set(mine)
    calm = frozenset(
        p for p in (harmless or frozenset()) if len(p) == 2 and p <= present
    )
    known = tuple(
        sorted(
            (key, frozenset(int(c) for c in channels))
            for key, channels in (allowed or {}).items()
            if key[2] == band
        )
    )
    return _suggest_cached(mine, band, mesh, known, max_width, calm)


def fleet_plan(
    radios: list[Radio],
    *,
    mesh_pairs: MeshPairs | None = None,
    rf: PairEvidence | None = None,
    allowed: AllowedChannels | None = None,
) -> dict[str, Any]:
    """Findings, counts and suggestions of the whole fleet (no I/O).

    Per band: ``conflicts`` (n), ``minimum`` and ``unavoidable`` (m: at
    least that many remain with the candidate channels at today's widths,
    only from a proven minimum), ``avoidable`` (n − m: UP TO that many can be
    avoided). Which single pairs are avoidable is not defined, so no pair is
    labelled avoidable or unavoidable (1.59.13; 1.59.12 labelled every pair
    of a band not at its minimum as avoidable, see CHANGELOG). Instead every
    conflict carries

    * ``band_at_minimum``: its band cannot do better with these channels;
    * ``in_suggestion``: ``resolved`` when the pair is no conflict in the
      band's suggestion, ``remains`` when it still is, None without one;

    and every band ``resolved`` / ``added``: the conflicts the suggestion
    removes and the ones it creates (with a proven minimum
    ``avoidable == len(resolved) - len(added)``).

    ``findings``: :func:`channel_plan.analyze` (with ``entry_ids``);
    ``conflicts`` / ``avoidable`` / ``unavoidable``: sums over the bands;
    ``mesh_pairs``: the proven mesh pairs as radio dicts.
    """
    mesh = mesh_pairs or frozenset()
    # The pairs RF measured harmless are not counted below, so the minimum
    # search must not count them either (same measure for both).
    calm: set[frozenset[Radio]] = set()

    def recording(a: Radio, b: Radio) -> Mapping[str, Any] | None:
        status = rf(a, b) if rf is not None else None
        if status is not None and rf_downgraded({RF_STATUS: status}):
            calm.add(frozenset({a, b}))
        return status

    findings = analyze(radios, rf=recording if rf else None, mesh_pairs=mesh)
    harmless = frozenset(calm)
    conflicts = [
        f for f in findings if f["type"] in CONFLICT_TYPES and not rf_downgraded(f)
    ]
    present = {r.band for r in radios}
    bands: list[dict[str, Any]] = []
    at_minimum: set[str] = set()
    labels: dict[int, str | None] = {}
    for band in [b for b in BAND_ORDER if b in present]:
        count = sum(1 for f in conflicts if f["band"] == band)
        suggestion: BandSuggestion | None = None
        variant: BandSuggestion | None = None
        if band in DEFAULT_CHANNELS:
            suggestion = suggest_band(
                radios, band, mesh_pairs=mesh, allowed=allowed, harmless=harmless
            )
            if any(r.band == band and r.width > WIDTH_VARIANT_MHZ for r in radios):
                variant = suggest_band(
                    radios,
                    band,
                    mesh_pairs=mesh,
                    allowed=allowed,
                    max_width=WIDTH_VARIANT_MHZ,
                    harmless=harmless,
                )
        # Only an exact minimum makes conflicts unavoidable: anything else
        # (6 GHz, search budget hit) counts as avoidable, one hint too many.
        minimum = suggestion.conflicts if suggestion and suggestion.exact else 0
        unavoidable = min(count, minimum)
        if count and unavoidable == count:
            at_minimum.add(band)
        resolved: list[dict[str, Any]] = []
        added: list[dict[str, Any]] = []
        exact = bool(suggestion and suggestion.exact)
        unknown: str | None = None
        if count and not exact:
            unknown = MINIMUM_NO_SEARCH if suggestion is None else MINIMUM_SEARCH_BUDGET
        if suggestion is not None:
            mine = [f for f in conflicts if f["band"] == band]
            resolved, added = _compare(radios, mine, suggestion, mesh, harmless, labels)
        bands.append(
            {
                "band": band,
                "conflicts": count,
                "minimum": minimum,
                "unavoidable": unavoidable,
                "avoidable": count - unavoidable,
                "exact": exact,
                "minimum_unknown": unknown,
                "left": suggestion.conflicts if suggestion else count,
                "resolved": resolved,
                "added": added,
                "verified": bool(suggestion and suggestion.verified),
                "suggestion": suggestion.as_attr() if suggestion else None,
                "width_variant": (
                    {**variant.as_attr(), "width_mhz": WIDTH_VARIANT_MHZ}
                    if variant
                    else None
                ),
            }
        )
    counted = {id(f) for f in conflicts}
    flagged = [
        {
            **f,
            "band_at_minimum": f["band"] in at_minimum,
            "in_suggestion": labels.get(id(f)),
        }
        if id(f) in counted
        else f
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


def format_move(band: str, move: Mapping[str, Any]) -> str:
    """One suggested change, language-neutral (Repairs issue placeholder)."""
    label = _BAND_LABELS.get(band, band)
    line = (
        f"{label}: {move['router']} {move['radio']} "
        f"ch {move['channel_now']}/{move['width_now']} MHz -> "
        f"ch {move['channel']}/{move['width_mhz']} MHz"
    )
    return f"{line} (DFS)" if move.get("dfs") else line


def _compare(
    radios: list[Radio],
    conflicts: list[dict[str, Any]],
    suggestion: BandSuggestion,
    mesh: MeshPairs,
    harmless: HarmlessPairs,
    labels: dict[int, str | None],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(conflicts the suggestion resolves, conflicts it adds) of one band.

    Fills ``labels`` (``id(finding)`` -> resolved / remains; None when the
    finding's radios cannot be told apart, e.g. two routers of one title).
    The same measure as the search: mesh pairs and RF-harmless pairs (while
    unchanged) are no conflict.
    """
    new_of = {a.before.key: a.radio for a in suggestion.assignments}
    old_of = {a.before.key: a.before for a in suggestion.assignments}
    today: set[frozenset[RadioKey]] = set()
    unknown: set[str] = set()  # today's findings whose radios are not unique
    resolved: list[dict[str, Any]] = []
    for finding in conflicts:
        olds = _radios_of(finding, radios)
        if olds is None:
            labels[id(finding)] = None
            unknown.add(_attrs_id(finding["radios"]))
            continue
        today.add(frozenset(r.key for r in olds))
        news = [new_of.get(r.key, r) for r in olds]
        if len(news) == 1:
            gone = news[0].channel in STANDARD_24_CHANNELS
        else:
            gone = not _conflict(news[0], news[1], mesh, harmless)
        labels[id(finding)] = "resolved" if gone else "remains"
        if gone:
            resolved.append(_plain(finding))
    added: list[dict[str, Any]] = []
    new = sorted(new_of.values(), key=_order)
    for i, a in enumerate(new):
        if (
            a.band == BAND_24
            and a.channel not in STANDARD_24_CHANNELS
            and frozenset({a.key}) not in today
        ):
            added.append(_plain(_finding(FINDING_NON_STANDARD_24, [a])))
        for b in new[i + 1 :]:
            if frozenset({a.key, b.key}) in today:
                continue
            # never "new" just because today's pair could not be told apart
            olds = [old_of.get(r.key, r).as_attr() for r in (a, b)]
            if unknown and _attrs_id(olds) in unknown:
                continue
            if _conflict(a, b, mesh, harmless):
                kind = pair_kind(a, b) or FINDING_SAME_CHANNEL
                added.append(_plain(_finding(kind, [a, b])))
    return resolved, added


def _radios_of(finding: Mapping[str, Any], radios: list[Radio]) -> list[Radio] | None:
    """The fleet's Radio objects of a finding; None when not unique.

    Matched through the finding's ``entry_ids`` (the stable identity), not
    the router title alone: two routers of one title ("OpenWrt" is the
    factory default) with the same radio give two equal attribute dicts,
    and each of the two radios of those entries is taken once (review of
    PR #161). Which equal dict gets which radio does not matter: the pair
    is the same.
    """
    entry_ids = set(finding.get("entry_ids", ()))
    pool = [r for r in radios if not entry_ids or r.entry_id in entry_ids]
    attrs = list(finding["radios"])
    out: list[Radio] = []
    for attr in attrs:
        match = [r for r in pool if r.as_attr() == attr]
        # as many radios as the finding has equal dicts, never more
        if len(match) != attrs.count(attr):
            return None
        out.append(next(r for r in match if r not in out))
    return out


def _attrs_id(attrs: list[dict[str, Any]]) -> str:
    """Order-free identity of a finding's radio dicts."""
    return repr(sorted(repr(sorted(a.items())) for a in attrs))


def _plain(finding: Mapping[str, Any]) -> dict[str, Any]:
    """A finding for display: type, band, radios (no entry ids)."""
    return {
        "type": finding["type"],
        "band": finding["band"],
        "radios": finding["radios"],
    }


# --- search -------------------------------------------------------------------------


@lru_cache(maxsize=16)
def _suggest_cached(
    radios: tuple[Radio, ...],
    band: str,
    mesh: MeshPairs,
    known: tuple[tuple[tuple[str, str, str], frozenset[int]], ...],
    max_width: int | None,
    harmless: HarmlessPairs = frozenset(),
) -> BandSuggestion:
    allowed = {key[:2]: channels for key, channels in known}
    units = _units(radios, mesh)
    options = [_unit_options(unit, band, allowed, max_width) for unit in units]
    search = _Search(units, options, mesh, harmless)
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
        band=band,
        assignments=ordered,
        conflicts=search.best[0],
        exact=search.exact,
        optimal=search.optimal,
        nodes=search.nodes,
    )


class _Budget(Exception):
    """The work budget is used up (ends one search step)."""


class _Search:
    """Branch and bound over the units' options, in two steps.

    Step 1 (``exact``) proves the fewest conflicts; step 2 (``optimal``)
    then looks for fewer changes and less DFS at that minimum. Both share
    one work budget (:data:`SEARCH_NODE_LIMIT`, counted in options tried
    times units still open, so it bounds the time, not only the nodes).

    Bound: every open unit adds at least its cheapest option's conflicts
    with the units already placed (``load``, kept up to date on every
    placement). Interchangeable units take non-decreasing option indices
    (each multiset of choices once, not every order of it).
    """

    def __init__(
        self,
        units: list[tuple[Radio, ...]],
        options: list[list[tuple[Radio, ...]]],
        mesh: MeshPairs,
        harmless: HarmlessPairs,
    ) -> None:
        self.units = units
        self.options = options
        self.mesh = mesh
        self.harmless = harmless
        self.best: tuple[int, int, int] = (1 << 30, 1 << 30, 1 << 30)
        self.best_choice: list[tuple[Radio, ...]] = [opts[0] for opts in options]
        self.nodes = 0
        self.exact = False
        self.optimal = False
        self._load = [[0] * len(opts) for opts in options]
        self._rows: dict[tuple[int, int], list[tuple[int, int, int]]] = {}
        self._fasts: dict[Radio, _FastRadio] = {}
        self._own = [
            [
                (
                    sum(
                        1
                        for old, new in zip(unit, option, strict=True)
                        if (old.channel, old.width) != (new.channel, new.width)
                    ),
                    sum(
                        1
                        for new in option
                        if new.band == BAND_5 and is_dfs(new.subchannels())
                    ),
                )
                for option in opts
            ]
            for unit, opts in zip(units, options, strict=True)
        ]
        self._prev = self._twins()

    def _twins(self) -> list[int]:
        """Per unit the previous interchangeable unit (or -1)."""
        busy = {r for pair in self.harmless for r in pair}
        last: dict[Any, int] = {}
        prev: list[int] = []
        for index, (unit, opts) in enumerate(
            zip(self.units, self.options, strict=True)
        ):
            radio = unit[0]
            if len(unit) != 1 or radio in busy:
                prev.append(-1)
                continue
            sig = (
                radio.channel,
                radio.width,
                radio.backhaul,
                tuple((o[0].channel, o[0].width, o[0].center) for o in opts),
            )
            prev.append(last.get(sig, -1))
            last[sig] = index
        return prev

    def run(self) -> None:
        try:
            self._step(0, [], 1, (0, 0, 0))
            self.exact = True
        except _Budget:
            return
        try:
            self._step(0, [], 3, (0, 0, 0))
            self.optimal = True
        except _Budget:
            pass

    def _row(self, index: int, opt: int) -> list[tuple[int, int, int]]:
        """Conflicts of (index, opt) with every option of the later units."""
        key = (index, opt)
        row = self._rows.get(key)
        if row is None:
            mine = [self._fast(r) for r in self.options[index][opt]]
            row = []
            for other in range(index + 1, len(self.units)):
                for pick, option in enumerate(self.options[other]):
                    value = 0
                    for b in option:
                        fb = self._fast(b)
                        for fa in mine:
                            if _fast_conflict(fa, fb, self.mesh, self.harmless):
                                value += 1
                    if value:
                        row.append((other, pick, value))
                self._spend(len(self.options[other]))
            self._rows[key] = row
        return row

    def _fast(self, radio: Radio) -> _FastRadio:
        fast = self._fasts.get(radio)
        if fast is None:
            low, high = radio.span_mhz()
            fast = (radio, radio.key, radio.channel, low, high, radio.backhaul)
            self._fasts[radio] = fast
        return fast

    def _spend(self, work: int) -> None:
        self.nodes += work
        if self.nodes > SEARCH_NODE_LIMIT:
            self.nodes = SEARCH_NODE_LIMIT
            raise _Budget

    def _step(
        self,
        index: int,
        picks: list[int],
        goals: int,
        cost: tuple[int, int, int],
    ) -> None:
        units = len(self.units)
        load = self._load
        bound = cost[0] + sum(min(load[u]) for u in range(index, units))
        if (bound, *cost[1:goals]) >= self.best[:goals]:
            return
        if index == units:
            self.best = cost
            self.best_choice = [self.options[i][p] for i, p in enumerate(picks)]
            return
        twin = self._prev[index]
        first = picks[twin] if twin >= 0 else 0
        mine = load[index]
        own = self._own[index]
        scored = sorted(
            ((mine[opt], *own[opt]), opt)
            for opt in range(first, len(self.options[index]))
        )
        # cheapest first: the first leaf is the greedy plan, a tight bound
        for (added, changes, dfs), opt in scored:
            self._spend(units - index)
            row = self._row(index, opt)
            for other, pick, value in row:
                load[other][pick] += value
            try:
                self._step(
                    index + 1,
                    picks + [opt],
                    goals,
                    (cost[0] + added, cost[1] + changes, cost[2] + dfs),
                )
            finally:
                for other, pick, value in row:
                    load[other][pick] -= value


# (radio, key, channel, low MHz, high MHz, backhaul): pair_kind without the
# frequency arithmetic on every comparison (one band per search).
_FastRadio = tuple[Radio, RadioKey, int, float, float, bool]


def _fast_conflict(
    a: _FastRadio, b: _FastRadio, mesh: MeshPairs, harmless: HarmlessPairs
) -> bool:
    """:func:`_conflict` on precomputed spans (same result, see the tests)."""
    if a[1] == b[1] or a[5] or b[5]:
        return False
    if a[2] == b[2]:
        if frozenset({a[1], b[1]}) in mesh:
            return False
    elif not max(a[3], b[3]) < min(a[4], b[4]):
        return False
    return frozenset({a[0], b[0]}) not in harmless


def _conflict(a: Radio, b: Radio, mesh: MeshPairs, harmless: HarmlessPairs) -> bool:
    kind = pair_kind(a, b)
    if kind is None:
        return False
    if kind == FINDING_SAME_CHANNEL and frozenset({a.key, b.key}) in mesh:
        return False
    # measured harmless as they are today (an unchanged radio is the same)
    return frozenset({a, b}) not in harmless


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


def _order(radio: Radio) -> tuple[str, str, str]:
    return (radio.router, radio.phy, radio.entry_id)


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
