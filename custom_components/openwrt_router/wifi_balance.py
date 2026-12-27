"""Fleet Wi-Fi tuning beyond channels: width, power, roaming (pure).

No Home Assistant import, no clock, no router call. Developer document:
``docs/wifi-tuning.md``. Everything here is advice for a person: nothing is
a step of the automatic run, which changes channels only.

* :func:`measured_pairs`: how strongly the two radios of every channel
  conflict hear each other, from the administrator's neighbour scans. Two
  stations on one channel that do not hear each other disturb each other
  little; the channel plan cannot know that, a scan can.
* :func:`width_advice`: 2.4 GHz radios wider than 20 MHz, and bands in which
  narrower channels would leave fewer conflicts than any channel choice.
* :func:`power_advice`: stations of one band with very different transmit
  power (devices cling to the loud one), and loud stations on one channel
  that hear each other well.
* :func:`roaming_advice`: client steering (usteer) answering on some routers
  only; it needs every station to take part.

Thresholds are starting values, not calibrated on real networks.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Final

from .channel_plan import BAND_24, CONFLICT_TYPES, Radio, RadioKey

_LOGGER = logging.getLogger(__name__)

HEARD_STRONG: Final = "strong"  # from -65 dBm: they share the air fully
HEARD_MEDIUM: Final = "medium"  # from -75 dBm
HEARD_WEAK: Final = "weak"  # heard, below -75 dBm
HEARD_NOT: Final = "not_heard"  # scanned, the other was not seen
HEARD_UNKNOWN: Final = "unknown"  # neither of the two was scanned
HEARD_ORDER: Final = (HEARD_STRONG, HEARD_MEDIUM, HEARD_WEAK, HEARD_NOT, HEARD_UNKNOWN)

STRONG_DBM: Final = -65
MEDIUM_DBM: Final = -75
# Transmit power: a spread of this many dB within one band is "very
# different" (6 dB is a quarter of the power); "loud" from this many dBm.
POWER_SPREAD_DB: Final = 6
POWER_LOUD_DBM: Final = 20

KIND_NARROW_24: Final = "narrow_24"
KIND_NARROW_BAND: Final = "narrow_band"
KIND_POWER_SPREAD: Final = "power_spread"
KIND_POWER_COCHANNEL: Final = "power_cochannel"
KIND_USTEER_PARTIAL: Final = "usteer_partial"
KIND_ROAMING_MIXED: Final = "roaming_mixed"
KIND_ROAMING_DOMAIN: Final = "roaming_domain"

AREA_WIDTH: Final = "width"
AREA_POWER: Final = "power"
AREA_ROAMING: Final = "roaming"

USTEER_OK: Final = "ok"
USTEER_MISSING: Final = "not_available"

# (radio a, radio b) -> (measured, strongest signal or None)
Mutual = Callable[[Radio, Radio], tuple[bool, int | None]]


def heard_class(measured: bool, signal: int | None) -> str:
    """The class of one pair from its mutual reading."""
    if not measured:
        return HEARD_UNKNOWN
    if signal is None:
        return HEARD_NOT
    if signal >= STRONG_DBM:
        return HEARD_STRONG
    return HEARD_MEDIUM if signal >= MEDIUM_DBM else HEARD_WEAK


def _radios_of(
    finding: Mapping[str, Any], by_name: Mapping[tuple[str, str], Radio]
) -> list[Radio] | None:
    found = [by_name.get((a.get("router"), a.get("radio"))) for a in finding["radios"]]
    return [r for r in found if r] if len(found) == 2 and all(found) else None


def measured_pairs(
    plan: Mapping[str, Any], radios: Sequence[Radio], mutual: Mutual | None
) -> dict[str, Any]:
    """Every counted channel conflict with how well its two radios hear each other.

    ``counts`` has every class of :data:`HEARD_ORDER`; ``harmless`` are the
    pairs that were scanned and did not hear each other or only weakly.
    Without a scan everything is ``unknown``: nothing is called harmless.
    """
    by_name = {(r.router, r.phy): r for r in radios}
    pairs: list[dict[str, Any]] = []
    counts = dict.fromkeys(HEARD_ORDER, 0)
    for finding in plan.get("findings", []):
        if (
            finding.get("type") not in CONFLICT_TYPES
            or "band_at_minimum" not in finding
        ):
            continue
        pair = _radios_of(finding, by_name)
        measured, signal = (
            mutual(pair[0], pair[1]) if pair and mutual else (False, None)
        )
        cls = heard_class(measured, signal)
        counts[cls] += 1
        pairs.append(
            {
                "band": finding["band"],
                "type": finding["type"],
                "radios": [f"{a['router']} {a['radio']}" for a in finding["radios"]],
                "heard": cls,
                "signal_dbm": signal,
            }
        )
    pairs.sort(key=lambda p: (HEARD_ORDER.index(p["heard"]), p["band"], p["radios"]))
    return {
        "pairs": pairs,
        "counts": counts,
        "harmless": counts[HEARD_NOT] + counts[HEARD_WEAK],
        "measured": len(pairs) - counts[HEARD_UNKNOWN],
    }


def _name(radio: Radio) -> str:
    return f"{radio.router} {radio.phy}"


def width_advice(
    plan: Mapping[str, Any], radios: Sequence[Radio]
) -> list[dict[str, Any]]:
    """Advice on channel width (see module docstring)."""
    advice: list[dict[str, Any]] = []
    wide = sorted(_name(r) for r in radios if r.band == BAND_24 and r.width > 20)
    if wide:
        advice.append(
            {
                "area": AREA_WIDTH,
                "kind": KIND_NARROW_24,
                "band": BAND_24,
                "radios": wide,
            }
        )
    for band in plan.get("bands", []):
        variant = band.get("width_variant")
        if not variant:
            continue
        left, instead = int(variant.get("conflicts", 0)), int(band.get("left", 0))
        if left >= instead:
            continue
        moves = [m for m in variant.get("radios", []) if m.get("changed")]
        advice.append(
            {
                "area": AREA_WIDTH,
                "kind": KIND_NARROW_BAND,
                "band": band["band"],
                "width_mhz": variant.get("width_mhz"),
                "left": left,
                "instead_of": instead,
                "today": int(band.get("conflicts", 0)),
                "radios": [f"{m['router']} {m['radio']}" for m in moves],
                "moves": [
                    {
                        "router": m["router"],
                        "radio": m["radio"],
                        "channel_now": m["channel_now"],
                        "width_now": m["width_now"],
                        "channel": m["channel"],
                        "width_mhz": m["width_mhz"],
                        "dfs": m.get("dfs") is True,
                    }
                    for m in moves
                ],
            }
        )
    return advice


def power_advice(
    plan: Mapping[str, Any],
    radios: Sequence[Radio],
    txpower: Mapping[RadioKey, Any],
    mutual: Mutual | None,
) -> list[dict[str, Any]]:
    """Advice on transmit power; radios without a reading are left out."""
    known: dict[RadioKey, int] = {
        k: int(v)
        for k, v in txpower.items()
        if isinstance(v, int | float) and not isinstance(v, bool) and 0 < v <= 36
    }
    advice: list[dict[str, Any]] = []
    for band in sorted({r.band for r in radios}):
        mine = [
            r for r in radios if r.band == band and r.key in known and not r.backhaul
        ]
        if len(mine) < 2:
            continue
        values = [known[r.key] for r in mine]
        if max(values) - min(values) >= POWER_SPREAD_DB:
            advice.append(
                {
                    "area": AREA_POWER,
                    "kind": KIND_POWER_SPREAD,
                    "band": band,
                    "min_dbm": min(values),
                    "max_dbm": max(values),
                    "radios": [
                        f"{_name(r)}: {known[r.key]} dBm"
                        for r in sorted(mine, key=lambda r: (-known[r.key], _name(r)))
                    ],
                }
            )
    by_name = {(r.router, r.phy): r for r in radios}
    for finding in plan.get("findings", []):
        if (
            finding.get("type") not in CONFLICT_TYPES
            or "band_at_minimum" not in finding
        ):
            continue
        pair = _radios_of(finding, by_name)
        if not pair or mutual is None or any(r.key not in known for r in pair):
            continue
        measured, signal = mutual(pair[0], pair[1])
        if heard_class(measured, signal) != HEARD_STRONG:
            continue
        if min(known[r.key] for r in pair) < POWER_LOUD_DBM:
            continue
        advice.append(
            {
                "area": AREA_POWER,
                "kind": KIND_POWER_COCHANNEL,
                "band": finding["band"],
                "signal_dbm": signal,
                "radios": [f"{_name(r)}: {known[r.key]} dBm" for r in pair],
            }
        )
    return advice


def roaming_advice(usteer: Mapping[str, tuple[str, Any]]) -> list[dict[str, Any]]:
    """Advice on roaming. ``usteer``: entry id -> (router title, status).

    Only routers with a Wi-Fi are passed in. A status that is neither "ok"
    nor "not_available" (not read yet) makes the picture unknown: no advice.
    """
    states = {status for _t, status in usteer.values()}
    if not usteer or states - {USTEER_OK, USTEER_MISSING}:
        return []
    with_it = sorted(t for t, s in usteer.values() if s == USTEER_OK)
    without = sorted(t for t, s in usteer.values() if s == USTEER_MISSING)
    if not with_it or not without:
        return []
    return [
        {
            "area": AREA_ROAMING,
            "kind": KIND_USTEER_PARTIAL,
            "with": with_it,
            "without": without,
        }
    ]


def roaming_settings_advice(
    networks: Mapping[str, Sequence[tuple[str, Any]]],
) -> list[dict[str, Any]]:
    """Same network, different 802.11r/k/v settings on two routers.

    ``networks``: network name -> (router title, its ``roaming`` settings) per
    access point. All routers on or all off is no advice; an access point whose
    settings are unknown is left out. The answer names routers and how many
    networks differ, never the network.
    """
    out: list[dict[str, Any]] = []
    for setting in ("r", "k", "v"):
        on: set[str] = set()
        off: set[str] = set()
        count = 0
        for aps in networks.values():
            state: dict[str, bool] = {}
            for title, flags in aps:
                if isinstance(flags, Mapping):
                    state[title] = state.get(title, True) and flags.get(setting) is True
            if len(set(state.values())) == 2:
                count += 1
                on |= {t for t, value in state.items() if value}
                off |= {t for t, value in state.items() if not value}
        if count:
            out.append(
                {
                    "area": AREA_ROAMING,
                    "kind": KIND_ROAMING_MIXED,
                    "setting": setting,
                    "networks": count,
                    "with": sorted(on),
                    "without": sorted(off),
                }
            )
    differ: set[str] = set()
    count = 0
    for aps in networks.values():
        domains = {
            title: str(flags.get("domain") or "")
            for title, flags in aps
            if isinstance(flags, Mapping) and flags.get("r") is True
        }
        if len(set(domains.values())) > 1:
            count += 1
            differ |= set(domains)
    if count:
        out.append(
            {
                "area": AREA_ROAMING,
                "kind": KIND_ROAMING_DOMAIN,
                "networks": count,
                "routers": sorted(differ),
            }
        )
    return out


def balance_output(
    plan: Mapping[str, Any],
    radios: Sequence[Radio],
    *,
    txpower: Mapping[RadioKey, Any] | None = None,
    usteer: Mapping[str, tuple[str, Any]] | None = None,
    networks: Mapping[str, Sequence[tuple[str, Any]]] | None = None,
    mutual: Mutual | None = None,
) -> dict[str, Any]:
    """``measured`` and ``advice`` of the tuning answer (panel, both views)."""
    return {
        "measured": measured_pairs(plan, radios, mutual),
        "advice": [
            *width_advice(plan, radios),
            *power_advice(plan, radios, txpower or {}, mutual),
            *roaming_advice(usteer or {}),
            *roaming_settings_advice(networks or {}),
        ],
    }
