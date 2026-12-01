"""Protection state of a managed switch from its private MIB (pure).

Reads the raw ``SnmpPrivateResult`` of ``snmp_api.async_poll_private`` by
duck typing (``supported``/``scalars``/``columns``/``incomplete_columns``;
each value has ``kind``/``value``/``text()``) and turns it into plain values.
No Home Assistant, no network, no clock.

Every value is untrusted: an INTEGER only counts from the ``integer`` kind,
a text only from ``octets``; anything else, a missing row, a column that
was cut off or a number outside its range is ``None``.

Private tables are indexed by the port number. A port number maps to an
ifIndex through the port name of the static poll (``port N: ...``, the same
pattern as ``switch_entities.port_label``); a number that more than one
interface claims is dropped, and a row of an unmapped port is ignored.

Rules R1/R2 (contract 7.11): see ``no_loop_protection`` and
``loop_detected``. Storm control does not count as loop protection.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from .core_masking import MASK, mask_macs

_LOGGER = logging.getLogger(__name__)

PROFILE_TPLINK_SG3424: Final = "tplink_sg3424"

_PORT_NUMBER: Final = re.compile(r"^\s*port\s*(\d{1,5})\b", re.IGNORECASE)
MAX_STATE_TEXT: Final = 32
_MAX_TEXT_READ: Final = 255
_NO_LOOP_TEXTS: Final = frozenset({"", "---", "n/a"})
# In a state text every 12-hex-digit run counts as a MAC, digits-only too
# (``mask_macs`` keeps those, since they may be numbers in free text).
_HEX12_IN_STATE: Final = re.compile(
    r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}"
    r"|[0-9A-Fa-f]{12})(?![0-9A-Fa-f])"
)

# stormControl*Rate: level 0 = off, 1..11 = kbit/s (TP-Link MIB v150713)
STORM_CONTROL_KBPS: Final[dict[int, int]] = {
    1: 128,
    2: 256,
    3: 512,
    4: 1000,
    5: 2000,
    6: 4000,
    7: 5000,
    8: 10000,
    9: 20000,
    10: 40000,
    11: 50000,
}
STP_MODES: Final[dict[int, str]] = {1: "stp", 2: "rstp", 3: "mstp"}
LD_MODES: Final[dict[int, str]] = {0: "alert", 1: "port_based"}
LD_RECOVER: Final[dict[int, str]] = {0: "auto", 1: "manual"}
STORM_CONTROL_COLUMNS: Final[dict[str, str]] = {
    "broadcast": "stormControlBroadCastRate",
    "multicast": "stormControlMultiCastRate",
    "unknown_unicast": "stormControlULRate",
}


# --- value helpers --------------------------------------------------------------


def _int(
    value: Any, lo: int, hi: int, kinds: tuple[str, ...] = ("integer",)
) -> int | None:
    if getattr(value, "kind", None) not in kinds:
        return None
    raw = getattr(value, "value", None)
    if type(raw) is not int or not lo <= raw <= hi:
        return None
    return raw


def _flag(value: Any) -> bool | None:
    """disable(0) / enable(1); anything else unknown."""
    raw = _int(value, 0, 1)
    return None if raw is None else raw == 1


def _text(value: Any) -> str | None:
    """Stripped text of an OCTET STRING ("" stays ""); anything else None."""
    if getattr(value, "kind", None) != "octets":
        return None
    if not isinstance(getattr(value, "value", None), bytes):
        return None
    try:
        text = value.text(_MAX_TEXT_READ)
    except Exception:  # noqa: BLE001 - untrusted object, never raise
        return None
    return text.strip() if isinstance(text, str) else None


def is_loop_text(text: str | None) -> bool | None:
    """Assumption A-2: empty, ``---`` or ``N/A`` is no loop; any other text is."""
    if text is None:
        return None
    return text.strip().casefold() not in _NO_LOOP_TEXTS


def port_number(name: str | None) -> int | None:
    """N of a port name like "port 2: Gigabit Copper"; else None."""
    if not isinstance(name, str):
        return None
    match = _PORT_NUMBER.match(name)
    return int(match.group(1)) if match else None


def port_map(names: Iterable[tuple[int, str | None]]) -> dict[int, int]:
    """{port number: ifIndex} from (ifIndex, name) pairs; ambiguous dropped."""
    seen: dict[int, int] = {}
    ambiguous: set[int] = set()
    for if_index, name in names:
        number = port_number(name)
        if number is None:
            continue
        if number in seen and seen[number] != if_index:
            ambiguous.add(number)
        seen[number] = if_index
    for number in ambiguous:
        _LOGGER.debug("Port number %s is claimed by more than one interface", number)
        seen.pop(number, None)
    return seen


def _columns(result: Any) -> dict[str, dict[int, Any]]:
    """Complete columns of a private result; cut-off columns are left out."""
    raw = getattr(result, "columns", None)
    if not isinstance(raw, Mapping):
        return {}
    cut = getattr(result, "incomplete_columns", ())
    cut_names = set(cut) if isinstance(cut, (tuple, list, set, frozenset)) else None
    out: dict[str, dict[int, Any]] = {}
    for name, col in raw.items():
        if not isinstance(name, str) or not isinstance(col, Mapping):
            continue
        if cut_names is None or name in cut_names:
            continue
        out[name] = {k: v for k, v in col.items() if type(k) is int and k >= 1}
    return out


def _by_if_index(
    column: Mapping[int, Any] | None, ports: Mapping[int, int]
) -> dict[int, Any] | None:
    """Re-key a port-number column by ifIndex; None when the column is missing."""
    if column is None:
        return None
    return {ports[n]: v for n, v in column.items() if n in ports}


# --- parsed state -------------------------------------------------------------------


@dataclass(slots=True)
class PortProtection:
    """Per-port values of the ``protection`` poll (unknown: None)."""

    ld_enabled: bool | None = None
    ld_mode: str | None = None
    ld_recover: str | None = None
    storm_control: dict[str, int | None] = field(
        default_factory=lambda: dict.fromkeys(STORM_CONTROL_COLUMNS)
    )
    storm_control_known: bool = False


@dataclass(slots=True)
class ProtectionState:
    """Parsed ``protection`` poll."""

    complete: bool
    ld_enabled: bool | None
    ld_interval_s: int | None
    ld_recovery_intervals: int | None
    stp_enabled: bool | None
    stp_mode: str | None
    topology_changes: int | None
    dos_enabled: bool | None
    dos_types: list[dict[str, Any]]
    ports: dict[int, PortProtection]  # by ifIndex
    ld_known: bool  # the per-port LD state column was read in full


@dataclass(slots=True)
class PortLoop:
    """Per-port values of the ``loop_state`` poll."""

    loop_state: str | None = None
    block_state: str | None = None
    looped: bool | None = None
    blocked: bool | None = None


@dataclass(slots=True)
class LoopState:
    """Parsed ``loop_state`` poll."""

    complete: bool
    ports: dict[int, PortLoop]  # by ifIndex


def parse_protection(result: Any, ports: Mapping[int, int]) -> ProtectionState:
    """The ``protection`` poll by ifIndex (``ports``: number -> ifIndex)."""
    scalars = getattr(result, "scalars", None)
    scalars = scalars if isinstance(scalars, Mapping) else {}
    cols = _columns(result)
    complete = bool(getattr(result, "complete", False))

    enables = [
        _flag(scalars.get(name))
        for name in ("stpEnableStatus", "stpEnable", "rstpEnable", "mstpEnable")
    ]
    if any(e is True for e in enables):
        stp_enabled: bool | None = True
    elif all(e is False for e in enables):
        stp_enabled = False
    else:
        stp_enabled = None
    mode_raw = _int(scalars.get("stpMode"), 0, 2**31 - 1)
    if stp_enabled is False:
        stp_mode: str | None = "off"
    elif stp_enabled is True and mode_raw is not None:
        stp_mode = STP_MODES.get(mode_raw)
    else:
        stp_mode = None

    names = cols.get("dosDefendListType")
    enabled = cols.get("dosDefendListEntryEnable", {})
    dos_types = [
        {"name": text[:MAX_STATE_TEXT], "enabled": _flag(enabled.get(row))}
        for row, value in sorted((names or {}).items())
        if (text := _text(value))
    ]

    per_port: dict[int, PortProtection] = {}
    state_col = _by_if_index(cols.get("loopbackDetectionState"), ports)
    mode_col = _by_if_index(cols.get("loopbackDetectionProcessMode"), ports)
    recover_col = _by_if_index(cols.get("loopbackDetectionRecoverMode"), ports)
    storm_cols = {
        key: _by_if_index(cols.get(name), ports)
        for key, name in STORM_CONTROL_COLUMNS.items()
    }
    for if_index in ports.values():
        port = PortProtection()
        if state_col is not None:
            port.ld_enabled = _flag(state_col.get(if_index))
        if mode_col is not None:
            raw = _int(mode_col.get(if_index), 0, 1)
            port.ld_mode = LD_MODES.get(raw) if raw is not None else None
        if recover_col is not None:
            raw = _int(recover_col.get(if_index), 0, 1)
            port.ld_recover = LD_RECOVER.get(raw) if raw is not None else None
        known = True
        for key, col in storm_cols.items():
            level = _int(col.get(if_index), 0, 11) if col is not None else None
            if level is None:
                known = False
            port.storm_control[key] = STORM_CONTROL_KBPS.get(level) if level else None
        port.storm_control_known = known
        per_port[if_index] = port

    return ProtectionState(
        complete=complete,
        ld_enabled=_flag(scalars.get("loopbackDetectionEnable")),
        ld_interval_s=_int(scalars.get("loopbackDetectionInterval"), 0, 86_400),
        ld_recovery_intervals=_int(
            scalars.get("loopbackDetectionRecoveryTime"), 0, 1_000_000
        ),
        stp_enabled=stp_enabled,
        stp_mode=stp_mode,
        topology_changes=_int(
            scalars.get("dot1dStpTopChanges"), 0, 2**32 - 1, ("counter32",)
        ),
        dos_enabled=_flag(scalars.get("dosDefendGlobalEnable")),
        dos_types=dos_types,
        ports=per_port,
        ld_known=state_col is not None,
    )


def _state_text(text: str | None) -> str | None:
    """A raw loop/block text for attributes and diagnostics: MAC patterns
    masked first (a firmware may name the looping host), then cut to
    ``MAX_STATE_TEXT``."""
    if text is None:
        return None
    return _HEX12_IN_STATE.sub(MASK, mask_macs(text))[:MAX_STATE_TEXT]


def parse_loop_state(result: Any, ports: Mapping[int, int]) -> LoopState:
    """The ``loop_state`` poll by ifIndex (``ports``: number -> ifIndex)."""
    cols = _columns(result)
    loop_col = _by_if_index(cols.get("loopbackDetectionLoopState"), ports)
    block_col = _by_if_index(cols.get("loopbackDetectionBlockState"), ports)
    per_port: dict[int, PortLoop] = {}
    for if_index in ports.values():
        loop_text = _text(loop_col.get(if_index)) if loop_col is not None else None
        block_text = _text(block_col.get(if_index)) if block_col is not None else None
        per_port[if_index] = PortLoop(
            loop_state=_state_text(loop_text),
            block_state=_state_text(block_text),
            looped=is_loop_text(loop_text),
            blocked=is_loop_text(block_text),
        )
    return LoopState(complete=bool(getattr(result, "complete", False)), ports=per_port)


# --- rules ----------------------------------------------------------------------------


def _or(*values: bool | None) -> bool | None:
    if any(v is True for v in values):
        return True
    if all(v is False for v in values):
        return False
    return None


def _and(*values: bool | None) -> bool | None:
    if any(v is False for v in values):
        return False
    if all(v is True for v in values):
        return True
    return None


def no_port_with_ld(state: ProtectionState) -> bool | None:
    """True when no mapped port has loopback detection on; None if unknown."""
    if not state.ld_known or not state.ports:
        return None
    flags = [p.ld_enabled for p in state.ports.values()]
    if any(f is True for f in flags):
        return False
    if all(f is False for f in flags):
        return True
    return None


def no_loop_protection(state: ProtectionState | None) -> bool | None:
    """R1: (LD off globally or on no port) and STP off; None when unknown."""
    if state is None:
        return None
    ld_off = None if state.ld_enabled is None else not state.ld_enabled
    return _and(_or(ld_off, no_port_with_ld(state)), _not(state.stp_enabled))


def _not(value: bool | None) -> bool | None:
    return None if value is None else not value


def loop_detected(state: LoopState | None) -> bool | None:
    """R2: any port looped or blocked; False when one is known and none is."""
    if state is None:
        return None
    flags = [
        f for p in state.ports.values() for f in (p.looped, p.blocked) if f is not None
    ]
    if any(flags):
        return True
    return False if flags else None
