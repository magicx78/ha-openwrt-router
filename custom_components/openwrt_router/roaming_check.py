"""Roaming check per Wi-Fi network across the routers (pure).

No Home Assistant import, no clock, no router call. Developer document:
``docs/wifi-roaming.md``.

A device changes between two routers quickly only when both send the same
network with settings that fit: 802.11r (fast change) needs the same
mobility domain, the same encryption and keys both sides can derive; 802.11k
(neighbour list) and 802.11v (hint to change) need something that fills the
list and sends the hints. :func:`check_network` compares what every router
already reports for one network name and answers one line per rule.

Input is the ``roaming`` dict of every access point
(``api._roaming_settings``, read with the normal poll). A network that only
one router sends has nothing to compare and is left out.

Nothing here is a step of any automatic: the answer is advice for a person.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

_LOGGER = logging.getLogger(__name__)

STATE_OK: Final = "ok"
STATE_HINT: Final = "hint"
STATE_FAULT: Final = "fault"
STATE_UNKNOWN: Final = "unknown"
# A network without 802.11r, k and v on any router: nothing is set up.
STATE_OFF: Final = "off"
_RANK: Final = {STATE_OK: 0, STATE_UNKNOWN: 1, STATE_HINT: 2, STATE_FAULT: 3}

CHECK_FAST: Final = "fast_everywhere"  # 802.11r on every sender
CHECK_DOMAIN: Final = "domain"  # one mobility domain
CHECK_ENCRYPTION: Final = "encryption"  # one encryption
CHECK_KEYS: Final = "ft_keys"  # WPA3 with locally generated keys
CHECK_FT_PATH: Final = "ft_path"  # over the air or over the cable, one way
CHECK_DEADLINE: Final = "deadline"  # one reassociation deadline
CHECK_MFP: Final = "mfp"  # one setting for protected management frames
CHECK_NEIGHBOURS: Final = "neighbours_everywhere"  # 802.11k on every sender
CHECK_HINTS: Final = "hints_everywhere"  # 802.11v on every sender
CHECK_HINT_OPTION: Final = "hint_option"  # only the option without effect is set
CHECK_STEERING: Final = "steering"  # something fills the list and sends hints
CHECK_OLD_WPA: Final = "old_wpa"  # the first WPA is still allowed
CHECK_RETRIES: Final = "key_retries"  # handshake frames are not repeated
CHECK_OLD_KEYS: Final = "old_key_lists"  # hand-made key lists nobody reads

USTEER_OK: Final = "ok"
USTEER_MISSING: Final = "not_available"

# UCI encryption words that still allow the first WPA or TKIP.
_OLD_WPA_WORDS: Final = ("mixed", "tkip")
_OLD_WPA_EXACT: Final = frozenset({"psk", "wpa"})


@dataclass(frozen=True)
class Sender:
    """One access point of a network: router, band and its settings.

    ``flags`` is None when the router does not report them (SSH path).
    """

    entry_id: str
    router: str
    band: str
    flags: Mapping[str, Any] | None


def _get(sender: Sender, key: str) -> Any:
    return None if sender.flags is None else sender.flags.get(key)


def _split(
    senders: Sequence[Sender], key: str
) -> tuple[list[Sender], list[Sender], bool]:
    """(on, off, every sender known) for one boolean setting."""
    known = [s for s in senders if s.flags is not None]
    on = [s for s in known if _get(s, key) is True]
    off = [s for s in known if _get(s, key) is not True]
    return on, off, len(on) + len(off) == len(senders)


def _routers(senders: Iterable[Sender]) -> list[str]:
    return sorted({s.router for s in senders})


def _entries(senders: Iterable[Sender]) -> list[str]:
    return sorted({s.entry_id for s in senders})


def _check(
    check: str, state: str, senders: Iterable[Sender] = (), **more: Any
) -> dict[str, Any]:
    senders = list(senders)
    return {
        "id": check,
        "state": state,
        "routers": _routers(senders),
        "entry_ids": _entries(senders),
        **more,
    }


def _everywhere(check: str, senders: Sequence[Sender], key: str) -> dict[str, Any]:
    on, off, known = _split(senders, key)
    if on and off:
        return _check(check, STATE_FAULT, off)
    return _check(check, STATE_OK if known else STATE_UNKNOWN)


def _same(
    check: str,
    senders: Sequence[Sender],
    key: str,
    differ: str,
    *,
    empty_is_default: bool = True,
    ignore_empty: bool = False,
) -> dict[str, Any]:
    """One value of ``key`` on every sender, else ``differ`` for all of them.

    ``ignore_empty``: an option that is not set takes OpenWrt's default,
    which depends on the release: only set values are compared.
    """
    known = [s for s in senders if s.flags is not None]
    values = {"" if _get(s, key) is None else str(_get(s, key)) for s in known}
    if ignore_empty:
        values.discard("")
    if not empty_is_default and "" in values and len(known) > 1:
        values.discard("")
        if values:
            # set on some routers, derived by OpenWrt on the others
            return _check(check, STATE_HINT, known, mixed_default=True)
    if len(values) > 1:
        return _check(check, differ, known)
    return _check(check, STATE_OK if len(known) == len(senders) else STATE_UNKNOWN)


def _is_old_wpa(encryption: str) -> bool:
    word = encryption.split("+", 1)[0]
    return (
        word in _OLD_WPA_EXACT
        or any(part in encryption for part in _OLD_WPA_WORDS)
        and "sae" not in word
    )


def check_network(
    senders: Sequence[Sender], usteer: Mapping[str, Any] | None = None
) -> dict[str, Any] | None:
    """The roaming check of one network, None with fewer than two routers.

    ``usteer``: entry id -> status of the client steering ("ok",
    "not_available", anything else: not read yet). ``checks`` only lists the
    rules that apply: without 802.11r nothing about keys is checked. Each
    check names the routers it is about, and for :func:`faults` their entry
    ids (taken out again by :func:`public`).
    """
    senders = list(senders)
    if len({s.entry_id for s in senders}) < 2:
        return None
    known = [s for s in senders if s.flags is not None]
    fast, _slow, _ = _split(senders, "r")
    lists, _nolist, _ = _split(senders, "k")
    hints, _nohint, _ = _split(senders, "v")
    base = {
        "routers": _routers(senders),
        "entry_ids": _entries(senders),
        "senders": len(senders),
        "unread": _routers(s for s in senders if s.flags is None),
        "fast": bool(fast),
        "neighbours": bool(lists),
        "hints": bool(hints),
    }
    if not fast and not lists and not hints:
        legacy = [s for s in known if _get(s, "v_legacy") is True]
        checks = [_check(CHECK_HINT_OPTION, STATE_HINT, legacy)] if legacy else []
        return {**base, "state": STATE_OFF, "checks": checks}

    checks = [_everywhere(CHECK_FAST, senders, "r")] if fast else []
    if fast:
        checks.append(
            _same(CHECK_DOMAIN, fast, "domain", STATE_FAULT, empty_is_default=False)
        )
    checks.append(_same(CHECK_ENCRYPTION, senders, "encryption", STATE_FAULT))
    if fast:
        wpa3_local = [
            s
            for s in fast
            if "sae" in str(_get(s, "encryption") or "") and _get(s, "ft_local") is True
        ]
        checks.append(
            _check(CHECK_KEYS, STATE_FAULT, wpa3_local)
            if wpa3_local
            else _check(CHECK_KEYS, STATE_OK)
        )
        over_ds = {bool(_get(s, "ft_over_ds")) for s in fast}
        checks.append(
            _check(CHECK_FT_PATH, STATE_HINT, fast)
            if len(over_ds) > 1
            else _check(CHECK_FT_PATH, STATE_OK)
        )
        checks.append(
            _same(CHECK_DEADLINE, fast, "deadline", STATE_HINT, ignore_empty=True)
        )
    checks.append(_same(CHECK_MFP, senders, "mfp", STATE_HINT, ignore_empty=True))
    if lists:
        checks.append(_everywhere(CHECK_NEIGHBOURS, senders, "k"))
    if hints:
        checks.append(_everywhere(CHECK_HINTS, senders, "v"))
    legacy = [
        s for s in known if _get(s, "v_legacy") is True and _get(s, "v") is not True
    ]
    if legacy:
        checks.append(_check(CHECK_HINT_OPTION, STATE_HINT, legacy))
    if lists or hints:
        checks.append(_steering(senders, usteer or {}))
    old = [s for s in known if _is_old_wpa(str(_get(s, "encryption") or ""))]
    if old:
        checks.append(_check(CHECK_OLD_WPA, STATE_HINT, old))
    retries = [s for s in known if _get(s, "eapol_retries_off") is True]
    if retries:
        checks.append(_check(CHECK_RETRIES, STATE_HINT, retries))
    if fast:
        unused = [
            s
            for s in fast
            if _get(s, "static_keys") is True
            and _get(s, "ft_local") is not False
            and "sae" not in str(_get(s, "encryption") or "")
        ]
        if unused:
            checks.append(_check(CHECK_OLD_KEYS, STATE_HINT, unused))
    state = max((c["state"] for c in checks), key=_RANK.__getitem__, default=STATE_OK)
    return {**base, "state": state, "checks": checks}


def _steering(senders: Sequence[Sender], usteer: Mapping[str, Any]) -> dict[str, Any]:
    """Neighbour lists and hints need a service on every router of the network."""
    by_entry = {s.entry_id: s for s in senders}
    states = {entry: usteer.get(entry) for entry in by_entry}
    if set(states.values()) - {USTEER_OK, USTEER_MISSING}:
        return _check(CHECK_STEERING, STATE_UNKNOWN)
    missing = [by_entry[e] for e, status in states.items() if status == USTEER_MISSING]
    if not missing:
        return _check(CHECK_STEERING, STATE_OK)
    return _check(
        CHECK_STEERING, STATE_HINT, missing, nowhere=len(missing) == len(states)
    )


def check_networks(
    networks: Mapping[str, Sequence[Sender]], usteer: Mapping[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Every network two or more routers send, the ones with findings first.

    Each result carries ``name`` (the network name; :func:`public` decides
    whether it leaves the server).
    """
    out = []
    for name, senders in networks.items():
        result = check_network(senders, usteer)
        if result is not None:
            out.append({"name": name, **result})
    order = {STATE_FAULT: 0, STATE_HINT: 1, STATE_UNKNOWN: 2, STATE_OK: 3, STATE_OFF: 4}
    out.sort(key=lambda n: (order[n["state"]], -n["senders"], n["name"]))
    return out


def faults(results: Iterable[Mapping[str, Any]]) -> dict[str, bool]:
    """Entry id -> a roaming setting of this router does not fit (True).

    False: the router sends a network with roaming and every check that
    names routers passed. A router that only sends networks without roaming
    is not in the answer: nothing is known about it. ``unknown`` and the
    notes that compare nothing between routers (old WPA, handshake frames not
    repeated, hand-made key lists) count as "fits".
    """
    out: dict[str, bool] = {}
    for result in results:
        if result.get("state") == STATE_OFF:
            continue
        bad: set[str] = set()
        for check in result.get("checks", ()):
            if check["state"] in (STATE_FAULT, STATE_HINT) and check["id"] not in (
                CHECK_OLD_WPA,
                CHECK_RETRIES,
                CHECK_OLD_KEYS,
            ):
                bad.update(check["entry_ids"])
        for entry in result.get("entry_ids", ()):
            out[entry] = out.get(entry, False) or entry in bad
    return out


def public(results: Iterable[Mapping[str, Any]], *, names: bool) -> dict[str, Any]:
    """The panel answer: no entry ids; network names only with ``names``.

    Without names a network is "network 1", "network 2" in the order of the
    answer. ``counts`` sums the networks per state.
    """
    networks = []
    counts = dict.fromkeys(
        (STATE_FAULT, STATE_HINT, STATE_UNKNOWN, STATE_OK, STATE_OFF), 0
    )
    for index, result in enumerate(results, start=1):
        counts[result["state"]] += 1
        networks.append(
            {
                **{k: v for k, v in result.items() if k not in ("entry_ids", "name")},
                "name": result["name"] if names else None,
                "number": index,
                "checks": [
                    {k: v for k, v in check.items() if k != "entry_ids"}
                    for check in result["checks"]
                ],
            }
        )
    return {"networks": networks, "counts": counts}
