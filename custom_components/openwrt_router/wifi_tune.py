"""Fleet Wi-Fi tuning: a safe, ordered plan from the channel plan (pure).

No Home Assistant import, no clock, no router call. Developer document:
``docs/wifi-tuning.md``.

The fleet channel plan (:func:`channel_suggest.fleet_plan`) says WHERE every
radio should sit. This module says HOW to get there without breaking the
network, and what of it software may ever do on its own:

* every suggested change becomes a :class:`Step` with a class:
  ``auto`` (safe for an automatic run), ``admin`` (a person decides) or
  ``never`` (software never does it), each with fixed reason codes;
* the ``auto`` steps are put into an order in which the number of channel
  conflicts never rises after any single step (a half-applied plan is never
  worse than today); a step that only pays off together with a non-automatic
  one is handed to the admin (``needs_whole_plan``);
* neighbour networks (:mod:`wifi_neighbours`, optional): a step that would
  move a radio onto a channel its router hears clearly more neighbours on is
  handed to the admin, and a radio whose channel is crowded gets its own
  ``auto`` step when a quieter channel creates no conflict in the fleet.

What makes a step non-automatic (the first that applies decides the class):

==========================  =======  =========================================
reason                      class    why
==========================  =======  =========================================
``mesh_link``               never    the radio carries a proven 802.11s link;
                                     both ends would have to move at once
``repeater_uplink``         never    the radio is a repeater's link upstream
``uplink_parent_possible``  admin    a repeater in this band sits on the same
                                     channel and may hang on this radio
``router_held``             admin    the router is held (a test runs on it)
``ambiguous_radio``         admin    router name and radio are not unique
``dfs_target``              admin    radar channel: the radio is silent for at
                                     least a minute and may be moved again
``channel_not_universal``   admin    the device's allowed channels are unknown
                                     and the target is not allowed everywhere
``channel_outside_auto``    admin    the device may use the target, but the
                                     automatic only writes 1, 6, 11 and 36–48
                                     (:data:`api.TUNE_CHANNELS`); since 1.69.2
``band_not_proven``         admin    the search did not prove the minimum
``neighbours_worse``        admin    clearly more neighbours on the target
``needs_whole_plan``        admin    alone it would add a conflict
==========================  =======  =========================================

Narrower channels (since 1.69.0, the owner's decision): a 5 GHz radio on a
160 MHz channel gets a step to 80 MHz on the SAME primary channel when that
takes away an overlap with another own radio (source ``width``). The new
block is half of the one the radio uses today, so no channel is new to it
and neither ``dfs_target`` nor ``channel_not_universal`` apply; the link and
hold reasons do. On a radar channel the radio checks for radar again after
the change and is silent for one to ten minutes (the run waits for it).
Nothing else about widths is ever a step: see :mod:`wifi_balance`.

Nothing here applies anything; :mod:`wifi_tune_run` runs ``auto`` steps
against a writer, started only by :mod:`wifi_tune_engine`.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Final

from .channel_plan import (
    BAND_5,
    BAND_24,
    CONFLICT_TYPES,
    MeshPairs,
    PairEvidence,
    Radio,
    RadioKey,
    _derive_center,
    analyze,
    is_dfs,
    rf_downgraded,
)

_LOGGER = logging.getLogger(__name__)

CLASS_AUTO: Final = "auto"
CLASS_ADMIN: Final = "admin"
CLASS_NEVER: Final = "never"

SOURCE_FLEET: Final = "fleet"
SOURCE_NEIGHBOURS: Final = "neighbours"
SOURCE_WIDTH: Final = "width"

KIND_CHANNEL: Final = "channel"
KIND_WIDTH: Final = "width"
# The one width change software may do: half of a 160 MHz channel.
NARROW_FROM: Final = 160
NARROW_TO: Final = 80

R_MESH: Final = "mesh_link"
R_UPLINK: Final = "repeater_uplink"
R_PARENT: Final = "uplink_parent_possible"
R_HELD: Final = "router_held"
R_AMBIGUOUS: Final = "ambiguous_radio"
R_DFS: Final = "dfs_target"
R_NOT_UNIVERSAL: Final = "channel_not_universal"
R_OUTSIDE_AUTO: Final = "channel_outside_auto"
# the administrator keeps wide channels (wifi_tune_engine)
R_WIDTH_OFF: Final = "width_switched_off"
R_NOT_PROVEN: Final = "band_not_proven"
R_NEIGHBOURS_WORSE: Final = "neighbours_worse"
R_WHOLE_PLAN: Final = "needs_whole_plan"

_NEVER: Final = frozenset({R_MESH, R_UPLINK})

STATE_UNKNOWN: Final = "unknown"
STATE_TUNED: Final = "tuned"
STATE_AUTO: Final = "improvable_auto"
STATE_ADMIN: Final = "improvable_admin"

# Channels every common regulatory domain allows without radar detection.
UNIVERSAL_24: Final = (1, 6, 11)
UNIVERSAL_5: Final = (36, 40, 44, 48)

# Neighbour load: points per foreign network a router hears on a channel.
# Thresholds are those of the panel's reception words (good / medium).
STRONG_DBM: Final = -65
MEDIUM_DBM: Final = -75
WEAK_DBM: Final = -85
# A target counts as "clearly more crowded" from this many points more, and
# a neighbour step needs at least this gain. Starting value, not calibrated.
NEIGHBOUR_MARGIN: Final = 3

# What one router hears on one radio: (primary channel, signal dBm or None).
Heard = Sequence[tuple[int, int | None]]
Neighbours = Mapping[RadioKey, Heard]


@dataclass(frozen=True)
class Step:
    """One change of one radio: its channel, or its channel width."""

    radio: Radio  # as it is today
    target: Radio
    cls: str
    reasons: tuple[str, ...]
    source: str
    order: int | None = None  # position in the automatic run, auto only
    conflicts_before: int | None = None  # of the band, auto only
    conflicts_after: int | None = None
    load_now: int | None = None  # neighbour points, None: not measured
    load_target: int | None = None

    @property
    def kind(self) -> str:
        """``width``: same channel, narrower block; else ``channel``."""
        same = self.radio.channel == self.target.channel
        return (
            KIND_WIDTH
            if same and self.radio.width != self.target.width
            else KIND_CHANNEL
        )

    def as_dict(self) -> dict[str, Any]:
        """The step for the panel: router title and radio, no ids."""
        return {
            "router": self.radio.router,
            "radio": self.radio.phy,
            "band": self.radio.band,
            "channel_now": self.radio.channel,
            "channel": self.target.channel,
            "width_mhz": self.target.width,
            "width_now": self.radio.width,
            "kind": self.kind,
            "class": self.cls,
            "reasons": list(self.reasons),
            "source": self.source,
            "order": self.order,
            "conflicts_before": self.conflicts_before,
            "conflicts_after": self.conflicts_after,
            "neighbours_now": self.load_now,
            "neighbours_target": self.load_target,
            "rollback_channel": self.radio.channel,
            "rollback_width": self.radio.width,
        }


def weight(signal: int | None) -> int:
    """Points of one heard network (strong 3, medium 2, weak 1, else 0)."""
    if signal is None or isinstance(signal, bool):
        return 1  # heard, strength unknown: counts as weak
    if signal >= STRONG_DBM:
        return 3
    if signal >= MEDIUM_DBM:
        return 2
    return 1 if signal >= WEAK_DBM else 0


def load(radio: Radio, heard: Heard | None) -> int | None:
    """Neighbour points on the block ``radio`` occupies; None: not measured.

    2.4 GHz: a network within four channels overlaps a 20 MHz block. 5 GHz:
    networks whose primary channel lies in the block (their own width is not
    known for certain, so this is a lower bound).
    """
    if heard is None:
        return None
    if radio.band == BAND_24:
        return sum(weight(s) for ch, s in heard if abs(ch - radio.channel) <= 4)
    block = set(radio.subchannels())
    return sum(weight(s) for ch, s in heard if ch in block)


def _universal(radio: Radio) -> bool:
    if radio.band == BAND_24:
        return radio.width == 20 and radio.channel in UNIVERSAL_24
    if radio.band == BAND_5:
        return all(ch in UNIVERSAL_5 for ch in radio.subchannels())
    return False


def _moved(radio: Radio, channel: int, width: int | None = None) -> Radio:
    width = width or radio.width
    center = _derive_center(radio.band, channel, width, None)
    return replace(radio, channel=channel, width=width, center=center)


class _Counter:
    """Conflicts of a band, counted as :func:`channel_suggest.fleet_plan` does."""

    def __init__(
        self, radios: Sequence[Radio], mesh: MeshPairs, rf: PairEvidence | None
    ) -> None:
        self._mesh = mesh
        self._today = {r.key: r for r in radios}
        self._calm: set[frozenset[RadioKey]] = set()
        if rf is not None:
            by_attr = {(r.router, r.phy): r for r in radios}
            for f in analyze(list(radios), rf=rf, mesh_pairs=mesh):
                if f["type"] in CONFLICT_TYPES and rf_downgraded(f):
                    pair = [by_attr.get((a["router"], a["radio"])) for a in f["radios"]]
                    if len(pair) == 2 and all(pair):
                        self._calm.add(frozenset(p.key for p in pair if p))

    def count(self, radios: Iterable[Radio], band: str) -> int:
        mine = [r for r in radios if r.band == band]
        by_attr = {(r.router, r.phy): r for r in mine}
        total = 0
        for f in analyze(mine, mesh_pairs=self._mesh):
            if f["type"] not in CONFLICT_TYPES:
                continue
            pair = [by_attr.get((a["router"], a["radio"])) for a in f["radios"]]
            if (
                len(pair) == 2
                and all(pair)
                and frozenset(p.key for p in pair if p) in self._calm
                and all(p == self._today.get(p.key) for p in pair if p)
            ):
                continue
            total += 1
        return total


def _static_reasons(
    radio: Radio | None,
    target: Radio | None,
    *,
    mesh_keys: frozenset[RadioKey],
    radios: Sequence[Radio],
    held: frozenset[str],
    allowed_known: bool,
    proven: bool,
    heard: Heard | None,
    same_block: bool = False,
) -> list[str]:
    if radio is None or target is None:
        return [R_AMBIGUOUS]
    reasons: list[str] = []
    if radio.key in mesh_keys:
        reasons.append(R_MESH)
    if radio.backhaul:
        reasons.append(R_UPLINK)
    if any(
        o.backhaul
        and o.band == radio.band
        and o.channel == radio.channel
        and o.entry_id != radio.entry_id
        for o in radios
    ):
        reasons.append(R_PARENT)
    if radio.entry_id in held:
        reasons.append(R_HELD)
    if same_block:
        pass  # inside the block the radio sends on today: no channel is new
    elif target.band == BAND_5 and is_dfs(target.subchannels()):
        reasons.append(R_DFS)
    elif not _universal(target):
        # the writer only takes the universal channels: a step it would
        # refuse must never be automatic, whatever the device allows
        reasons.append(R_OUTSIDE_AUTO if allowed_known else R_NOT_UNIVERSAL)
    if not proven:
        reasons.append(R_NOT_PROVEN)
    now, then = load(radio, heard), load(target, heard)
    if now is not None and then is not None and then >= now + NEIGHBOUR_MARGIN:
        reasons.append(R_NEIGHBOURS_WORSE)
    return reasons


def _cls(reasons: Sequence[str]) -> str:
    if not reasons:
        return CLASS_AUTO
    return CLASS_NEVER if _NEVER & set(reasons) else CLASS_ADMIN


def _order_auto(
    steps: list[Step], state: dict[RadioKey, Radio], band: str, counter: _Counter
) -> tuple[list[Step], list[Step]]:
    """(ordered auto steps, steps that only pay off with the whole plan).

    Greedy: always the step that leaves the fewest conflicts, never one that
    adds any. The run is cut after the step that reaches its best count, so
    no radio is moved for nothing.
    """
    open_steps = list(steps)
    done: list[tuple[Step, int, int]] = []
    current = counter.count(state.values(), band)
    start = current
    while open_steps:
        scored = sorted(
            (
                counter.count(
                    {**state, s.radio.key: s.target}.values(),
                    band,
                ),
                s.radio.router,
                s.radio.phy,
                i,
            )
            for i, s in enumerate(open_steps)
        )
        after, _r, _p, index = scored[0]
        if after > current:
            break
        step = open_steps.pop(index)
        state[step.radio.key] = step.target
        done.append((step, current, after))
        current = after
    best = min((after for _s, _b, after in done), default=start)
    keep = 0
    if best < start:
        keep = next(i for i, (_s, _b, after) in enumerate(done) if after == best) + 1
    for step, _b, _a in done[keep:]:
        state[step.radio.key] = step.radio  # not applied after all
    ordered = [
        replace(s, conflicts_before=b, conflicts_after=a) for s, b, a in done[:keep]
    ]
    rest = [s for s, _b, _a in done[keep:]] + open_steps
    return ordered, [replace(s, cls=CLASS_ADMIN, reasons=(R_WHOLE_PLAN,)) for s in rest]


def _neighbour_candidates(radio: Radio) -> list[Radio]:
    if radio.band == BAND_24 and radio.width == 20:
        channels: Iterable[int] = UNIVERSAL_24
    elif radio.band == BAND_5 and radio.width in (20, 40, 80):
        channels = UNIVERSAL_5[:: radio.width // 20]
    else:
        return []
    return [_moved(radio, ch) for ch in channels if ch != radio.channel]


def _neighbour_steps(
    state: dict[RadioKey, Radio],
    touched: set[RadioKey],
    neighbours: Neighbours,
    counter: _Counter,
    **ctx: Any,
) -> list[Step]:
    """Quieter channels for radios the fleet plan leaves alone."""
    steps: list[Step] = []
    for key in sorted(state):
        radio = state[key]
        heard = neighbours.get(key)
        now = load(radio, heard)
        if key in touched or now is None or now < NEIGHBOUR_MARGIN:
            continue
        before = counter.count(state.values(), radio.band)
        best: tuple[int, int, Radio] | None = None
        for cand in _neighbour_candidates(radio):
            if _static_reasons(radio, cand, heard=heard, **ctx):
                continue
            if counter.count({**state, key: cand}.values(), radio.band) > before:
                continue
            then = load(cand, heard) or 0
            if then <= now - NEIGHBOUR_MARGIN and (best is None or then < best[0]):
                best = (then, cand.channel, cand)
        if best is None:
            continue
        state[key] = best[2]
        steps.append(
            Step(
                radio,
                best[2],
                CLASS_AUTO,
                (),
                SOURCE_NEIGHBOURS,
                conflicts_before=before,
                conflicts_after=counter.count(state.values(), radio.band),
                load_now=now,
                load_target=best[0],
            )
        )
    return steps


def _width_steps(
    state: dict[RadioKey, Radio],
    counter: _Counter,
    narrow_allowed: bool = True,
    **ctx: Any,
) -> tuple[list[Step], list[Step]]:
    """(automatic steps 160 -> 80 MHz in order, those a person decides).

    ``state`` is the fleet after the automatic channel steps. A radio gets a
    step only when its narrower channel takes an overlap away, alone or
    together with the other narrowings.
    """
    wide = [
        state[key]
        for key in sorted(state)
        if state[key].band == BAND_5 and state[key].width == NARROW_FROM
    ]
    if not wide:
        return [], []
    narrow = {r.key: _moved(r, r.channel, NARROW_TO) for r in wide}
    everything = {**state, **narrow}
    full = counter.count(everything.values(), BAND_5)

    def helps(radio: Radio) -> bool:
        without = {**everything, radio.key: radio}
        return counter.count(without.values(), BAND_5) > full

    candidates: list[Step] = []
    others: list[Step] = []
    for radio in wide:
        if not helps(radio):
            continue
        reasons = _static_reasons(
            radio,
            narrow[radio.key],
            allowed_known=True,
            proven=True,
            heard=None,
            same_block=True,
            **ctx,
        )
        if not narrow_allowed:
            reasons = [*reasons, R_WIDTH_OFF]
        step = Step(
            radio, narrow[radio.key], _cls(reasons), tuple(reasons), SOURCE_WIDTH
        )
        (candidates if step.cls == CLASS_AUTO else others).append(step)
    ordered, deferred = _order_auto(candidates, state, BAND_5, counter)
    return ordered, others + deferred


def tuning_steps(
    plan: Mapping[str, Any],
    radios: Sequence[Radio],
    *,
    mesh_pairs: MeshPairs | None = None,
    rf: PairEvidence | None = None,
    held: Iterable[str] = (),
    neighbours: Neighbours | None = None,
    narrow: bool = True,
) -> list[Step]:
    """All steps: the automatic run in order, then the rest (see module).

    ``narrow``: may the automatic run make 160 MHz channels 80 MHz wide?
    """
    mesh = mesh_pairs or frozenset()
    mesh_keys = frozenset(k for pair in mesh for k in pair)
    heard_by = neighbours or {}
    names: dict[tuple[str, str], list[Radio]] = {}
    for r in radios:
        names.setdefault((r.router, r.phy), []).append(r)
    counter = _Counter(radios, mesh, rf)
    state = {r.key: r for r in radios}
    ctx: dict[str, Any] = {
        "mesh_keys": mesh_keys,
        "radios": radios,
        "held": frozenset(held),
    }
    auto: list[Step] = []
    others: list[Step] = []
    touched: set[RadioKey] = set()
    for band in plan.get("bands", []):
        suggestion = band.get("suggestion") or {}
        proven = band.get("exact") is True
        candidates: list[Step] = []
        for move in suggestion.get("radios", []):
            if not move.get("changed"):
                continue
            found = names.get((move.get("router"), move.get("radio")), [])
            radio = found[0] if len(found) == 1 else None
            if radio is None:
                continue  # cannot be named for certain: not a step at all
            target = _moved(radio, int(move["channel"]), int(move["width_mhz"]))
            heard = heard_by.get(radio.key)
            reasons = _static_reasons(
                radio,
                target,
                allowed_known=move.get("allowed_known") is True,
                proven=proven,
                heard=heard,
                **ctx,
            )
            step = Step(
                radio,
                target,
                _cls(reasons),
                tuple(reasons),
                SOURCE_FLEET,
                load_now=load(radio, heard),
                load_target=load(target, heard),
            )
            touched.add(radio.key)
            (candidates if step.cls == CLASS_AUTO else others).append(step)
        ordered, deferred = _order_auto(candidates, state, band["band"], counter)
        auto.extend(ordered)
        others.extend(deferred)
    if heard_by:
        auto.extend(
            _neighbour_steps(
                state,
                touched,
                heard_by,
                counter,
                allowed_known=False,
                proven=True,
                **ctx,
            )
        )
    narrower, decide = _width_steps(
        state, counter, narrow, **{**ctx, "radios": list(state.values())}
    )
    auto.extend(narrower)
    others.extend(decide)
    auto = [replace(s, order=i + 1) for i, s in enumerate(auto)]
    others.sort(key=lambda s: (s.cls == CLASS_NEVER, s.radio.band, s.radio.router))
    return auto + others


def tuning_output(
    plan: Mapping[str, Any],
    radios: Sequence[Radio],
    **kwargs: Any,
) -> dict[str, Any]:
    """The tuning of the fleet for the panel (both views read this).

    ``conflicts`` is the channel plan's number; ``after_auto`` what is left
    after the automatic run, ``after_all`` after every suggested change.
    ``state``: ``unknown`` (no radio seen), ``tuned`` (nothing to do),
    ``improvable_auto`` (the automatic run helps), ``improvable_admin``
    (only changes a person has to decide). The one width step is 160 to
    80 MHz on 5 GHz (module docstring); other widths: :mod:`wifi_balance`.
    """
    steps = tuning_steps(plan, radios, **kwargs)
    auto = [s for s in steps if s.cls == CLASS_AUTO]
    gained = sum(
        (s.conflicts_before or 0) - (s.conflicts_after or 0)
        for s in auto
        if s.source in (SOURCE_FLEET, SOURCE_WIDTH)
    )
    conflicts = int(plan.get("conflicts", 0))
    after_all = sum(int(b.get("left", 0)) for b in plan.get("bands", []))
    if not radios:
        state = STATE_UNKNOWN
    elif auto:
        state = STATE_AUTO
    elif steps:
        state = STATE_ADMIN
    else:
        state = STATE_TUNED
    return {
        "state": state,
        "routers": len({r.entry_id for r in radios}),
        "radios": len(radios),
        "conflicts": conflicts,
        "after_auto": max(conflicts - gained, 0),
        "after_all": min(after_all, conflicts, max(conflicts - gained, 0)),
        "counts": {
            c: sum(1 for s in steps if s.cls == c)
            for c in (CLASS_AUTO, CLASS_ADMIN, CLASS_NEVER)
        },
        "steps": [s.as_dict() for s in steps],
    }
