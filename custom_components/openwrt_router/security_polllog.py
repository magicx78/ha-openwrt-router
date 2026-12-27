"""Built-in collector: log lines the poll has read anyway → security records.

The coordinator reads every router's log (``ubus log read``) once per poll.
This module turns the fresh lines of that read into ``SecLogRecord``: no
socket, no token, no setup and no further router call. Pure logic.

Differences to the syslog receiver (``security_syslog``): the router is the
one the integration asked, so nobody in the home network can forge a sender;
the lines arrive with the poll, and a very busy router may overwrite some
before the next one (the cursor counts them, the detections say ``log_gap``).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Final

from .security_logfmt import parse_kernel_or_proc
from .security_logsrc import (
    DEFAULT_MAX_FUTURE_S,
    MAX_MSG_CHARS,
    KeyAssigner,
    SecLogRecord,
    cap_fields,
    safe_text,
    second_token,
)
from .security_model import LogPath

# Kinds the detectors read; ``auth.*`` counts whatever the log path is.
LOG_KINDS: Final = ("fw.", "dns.")
AUTH_KINDS: Final = ("auth.",)
MAX_LINES: Final = 1000  # LOG_READ_LINES_MAX is 700
# A router clock further back than this is wrong, not late.
MAX_AGE_S: Final = 3600.0


def poll_records(
    lines: Iterable[Any],
    *,
    router: str,
    recv: float,
    assigner: KeyAssigner,
    kinds: tuple[str, ...],
) -> list[SecLogRecord]:
    """Records of ``kinds`` in ``lines`` (``log read`` entries), oldest first.

    ``time`` of an entry is epoch milliseconds in UTC. Without a plausible
    one (no time server yet) the record gets ``recv`` and ``ts_estimated``.
    """
    out: list[SecLogRecord] = []
    for entry in list(lines)[-MAX_LINES:]:
        if not isinstance(entry, Mapping) or not isinstance(entry.get("msg"), str):
            continue
        text = safe_text(entry["msg"], MAX_MSG_CHARS)
        proc, pid, msg, kind, fields = parse_kernel_or_proc(
            text, kernel=entry.get("source") == 0
        )
        if kind is None or not kind.startswith(kinds):
            continue
        ts, estimated = _time(entry.get("time"), recv)
        if estimated:
            fields["ts_estimated"] = True
        second = second_token(ts, estimated=False, local_wall=None)
        out.append(
            SecLogRecord(
                router=router,
                ts=ts,
                recv=recv,
                path=LogPath.COLLECTOR.value,
                pri=None,
                proc=proc,
                pid=pid,
                msg=msg,
                kind=kind,
                fields=cap_fields(fields),
                key=assigner.assign(router, second, proc, msg),
            )
        )
    return out


def _time(value: Any, recv: float) -> tuple[float, bool]:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return recv, True
    ts = float(value) / 1000.0
    if not recv - MAX_AGE_S <= ts <= recv + DEFAULT_MAX_FUTURE_S:
        return recv, True
    return min(ts, recv), False


# --- clock of a router ----------------------------------------------------------

_QUARTER_S: Final = 900
# A router clock this far off a whole quarter hour runs wrong: no offset.
_MAX_RESIDUAL_S: Final = 300.0
_MAX_OFFSET_S: Final = 14 * 3600


def zone_offset(localtime: Any, localtime_at: Any) -> float | None:
    """Seconds a router's local clock is ahead of UTC, None if not known.

    ``ubus system info`` sends ``localtime`` with the zone offset already
    added; zones are whole quarter hours, the rest is clock error.
    """
    for value in (localtime, localtime_at):
        if isinstance(value, bool) or not isinstance(value, int | float):
            return None
    try:
        diff = float(localtime) - float(localtime_at)
        offset = round(diff / _QUARTER_S) * _QUARTER_S
    except (OverflowError, ValueError):
        return None
    if abs(diff - offset) > _MAX_RESIDUAL_S or abs(offset) > _MAX_OFFSET_S:
        return None
    return float(offset)
