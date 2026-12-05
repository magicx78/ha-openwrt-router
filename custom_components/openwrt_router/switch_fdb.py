"""Rounds of a managed switch's MAC table (1.57.0) — pure, no I/O.

Plan ``docs/plans/2026-12-04-switch-port-assignment.md`` (section 5 and 6),
contract 7.12 of ``docs/plans/2026-11-30-managed-switch.md``.

The switch coordinator reads the TL-SG3424's private MAC table one page
(at most 32 rows) per refresh (``snmp_api.async_read_fdb_page``) and hands
every page to ``FdbAssembler``. A *round* is the pages from the start of the
port column to its end. It counts only when it ended within
``FDB_MAX_PAGES`` pages and ``FDB_MAX_ROUND_S`` seconds; a page that failed
drops the running round. The last complete round stays valid for
``FDB_HOLD_S`` seconds after its end, so a quiet router does not drop out
after one round.

Row rules (plan 6.1/6.2): the client already dropped rows without a 7-part
index (6 MAC bytes + VLAN). The port value must be an OCTET STRING
``PORTn`` (case-insensitive, trimmed); its number maps to an ifIndex through
the port names of the static poll (``switch_protection.port_map``). Any other
value, or a number without an ifIndex, is ``unmapped``. A MAC in several
VLANs on one port is one MAC; a MAC on two ports within one round is left
out (``ambiguous``).

Walk order (1.57.1): the real switch does not hand out the port column in
OID order. A round therefore keeps the set of OIDs it has read (``seen``,
across its pages; it holds MAC bytes, so it has no repr and never enters
``coordinator.data``) and hands it to the client: a row is progress when its
OID is not in that set. A page that repeats an OID (``not_advancing``) ends
the round cleanly: it is dropped, nothing of it is used, the last complete
round stays (hold time) and the status is ``failed`` with
``last_failure: "not_advancing"``. The switch did answer, so that is no crash
suspect (the coordinator's rule). The cursor of the next page is always an
OID inside the port column; a page that hands back anything else fails the
round (``bad_page``) before the client is asked again.

``last_failure`` (1.57.1, contract 7.12): the reason of the last failed
round as text without a MAC, one of ``FDB_FAILURES``; ``None`` until a round
fails. It stays after a later good round (it is the *last* failure).

Privacy: the MAC -> ifIndex table is only handed out by ``table()``; the
``snapshot()`` block holds counts only. Nothing here logs a MAC.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Final

_LOGGER = logging.getLogger(__name__)

KIND_FDB: Final = "fdb"
FDB_ROUND_INTERVAL_S: Final = 300.0  # = the switch's aging time (measured)
FDB_MAX_PAGES: Final = 8  # 8 x 32 = 256 rows
FDB_MAX_ROUND_S: Final = 600.0
FDB_HOLD_S: Final = 600.0
FDB_STATUSES: Final = frozenset(
    {"pending", "ok", "failed", "too_large", "too_slow", "suspended", "off"}
)
# Port column of the MAC table (= snmp_api.FDB_PORT_COLUMN; kept here so the
# pure module needs no client import); a cursor must lie below it.
FDB_PORT_COLUMN: Final = "1.3.6.1.4.1.11863.1.1.3.2.3.2.2.1.3"
_COLUMN_PREFIX: Final = f"{FDB_PORT_COLUMN}."
# Reasons of a failed round (``last_failure``, 1.57.1): never a MAC.
FAIL_NOT_ADVANCING: Final = "not_advancing"  # repeat, loop or empty answer
FAIL_TIMEOUT: Final = "timeout"  # no answer in time (client or page deadline)
FAIL_SNMP_ERROR: Final = "snmp_error"  # a broken or refused answer
FAIL_BAD_PAGE: Final = "bad_page"  # a page the round cannot use (cursor, shape)
FAIL_UNEXPECTED: Final = "unexpected"  # any other error
FDB_FAILURES: Final = frozenset(
    {
        FAIL_NOT_ADVANCING,
        FAIL_TIMEOUT,
        FAIL_SNMP_ERROR,
        FAIL_BAD_PAGE,
        FAIL_UNEXPECTED,
        "too_large",
        "too_slow",
    }
)
# Outcome of one page for the coordinator.
PAGE_RUNNING: Final = "running"  # more pages follow
PAGE_DONE: Final = "ok"  # the round is complete
PAGE_TOO_LARGE: Final = "too_large"
PAGE_TOO_SLOW: Final = "too_slow"
PAGE_FAILED: Final = "failed"  # a repeat, a loop or an unusable page

_PORT_TEXT: Final = re.compile(r"^PORT(\d{1,2})$", re.IGNORECASE)
_STOPS_OK: Final = frozenset({"end", "page"})


def parse_port(value: Any) -> int | None:
    """Port number of a ``PORTn`` OCTET STRING value, else None."""
    if getattr(value, "kind", None) != "octets":
        return None
    raw = getattr(value, "value", None)
    if not isinstance(raw, bytes) or len(raw) > 16:
        return None
    try:
        text = raw.decode("ascii").strip()
    except UnicodeDecodeError:
        return None
    match = _PORT_TEXT.match(text)
    if match is None:
        return None
    number = int(match.group(1))
    return number if number > 0 else None


@dataclass(frozen=True)
class FdbRound:
    """One complete round: the table plus its counts (no MAC in the repr)."""

    table: Mapping[str, int] = field(repr=False)  # mac -> ifIndex
    rows: int
    macs: int
    unmapped: int
    ambiguous: int
    pages: int
    per_port: Mapping[int, int]  # ifIndex -> distinct MACs
    started: float  # monotonic
    ended: float  # monotonic
    ended_at: str | None  # ISO wall clock of the end


@dataclass
class _Running:
    started: float
    cursor: str | None = field(default=None, repr=False)  # holds a MAC
    pages: int = 0
    rows: list[tuple[str, int, Any]] = field(default_factory=list, repr=False)
    # OIDs read in this round, over all its pages (1.57.1); hold MAC bytes
    seen: set[str] = field(default_factory=set, repr=False)


def in_port_column(oid: Any) -> bool:
    """True for a text OID strictly below the MAC table's port column."""
    return (
        isinstance(oid, str)
        and oid.startswith(_COLUMN_PREFIX)
        and len(oid) > len(_COLUMN_PREFIX)
    )


def _iso(wall: Any) -> str | None:
    isoformat = getattr(wall, "isoformat", None)
    return isoformat() if callable(isoformat) else None


def assemble(
    rows: list[tuple[str, int, Any]], ports: Mapping[int, int]
) -> tuple[dict[str, int], dict[str, int]]:
    """Table and counts of a round's rows (``(mac, vlan, value)``).

    Returns ``(table, counts)`` with ``counts`` = rows, macs, unmapped,
    ambiguous. ``ports`` maps a port number to its ifIndex.
    """
    seen: dict[str, set[int]] = {}
    macs: set[str] = set()
    unmapped = 0
    for mac, _vlan, value in rows:
        macs.add(mac)
        number = parse_port(value)
        if_index = ports.get(number) if number is not None else None
        if if_index is None:
            unmapped += 1
            continue
        seen.setdefault(mac, set()).add(if_index)
    table = {mac: next(iter(idx)) for mac, idx in seen.items() if len(idx) == 1}
    counts = {
        "rows": len(rows),
        "macs": len(macs),
        "unmapped": unmapped,
        "ambiguous": len(seen) - len(table),
    }
    return dict(sorted(table.items())), counts


class FdbAssembler:
    """Collects pages into rounds; holds the last complete round."""

    def __init__(self) -> None:
        self._status = "pending"
        self._running: _Running | None = None
        self._last: FdbRound | None = None
        self._last_failure: str | None = None

    # -- round -----------------------------------------------------------

    @property
    def running(self) -> bool:
        """A round is in progress (its next page is due)."""
        return self._running is not None

    @property
    def cursor(self) -> str | None:
        """Cursor of the next page (None = start of the column)."""
        return self._running.cursor if self._running is not None else None

    @property
    def seen(self) -> frozenset[str]:
        """OIDs the running round has read (empty without a round)."""
        run = self._running
        return frozenset(run.seen) if run is not None else frozenset()

    @property
    def last_failure(self) -> str | None:
        """Reason of the last failed round (``FDB_FAILURES``), else None."""
        return self._last_failure

    @property
    def round_started(self) -> float | None:
        """Monotonic start of the running round."""
        return self._running.started if self._running is not None else None

    @property
    def status(self) -> str:
        """Status of contract 7.12."""
        return self._status

    def start(self, mono: float) -> None:
        """Begin a new round at the start of the column (drops a running one)."""
        self._running = _Running(started=float(mono))

    def add_page(
        self, page: Any, ports: Mapping[int, int], *, mono: float, wall: Any
    ) -> str:
        """Take one page of the running round; return the page outcome.

        ``page`` is an ``SnmpFdbPage`` (duck typed). Starts a round when
        none is running.
        """
        if self._running is None:
            self.start(mono)
        run = self._running
        assert run is not None
        stop = getattr(page, "stop", None)
        rows = getattr(page, "rows", None)
        if stop == FAIL_NOT_ADVANCING:
            # the switch repeated an OID or looped: end the round cleanly
            self.drop(PAGE_FAILED, failure=FAIL_NOT_ADVANCING)
            _LOGGER.debug(
                "MAC table round dropped: the switch repeated a row (page %d)",
                run.pages + 1,
            )
            return PAGE_FAILED
        if stop not in _STOPS_OK or not isinstance(rows, (list, tuple)):
            self.drop(PAGE_FAILED, failure=FAIL_BAD_PAGE)
            return PAGE_FAILED
        oids = getattr(page, "read_oids", ())
        if not isinstance(oids, (list, tuple)) or not all(
            in_port_column(oid) for oid in oids
        ):
            self.drop(PAGE_FAILED, failure=FAIL_BAD_PAGE)
            return PAGE_FAILED
        if len(set(oids)) != len(oids) or not run.seen.isdisjoint(oids):
            # the client checks this already; a second line of defence
            self.drop(PAGE_FAILED, failure=FAIL_NOT_ADVANCING)
            return PAGE_FAILED
        cursor = getattr(page, "next_cursor", None)
        if cursor is not None and not in_port_column(cursor):
            # the next page must start inside the port column, always
            self.drop(PAGE_FAILED, failure=FAIL_BAD_PAGE)
            return PAGE_FAILED
        run.pages += 1
        run.rows.extend(rows)
        run.seen.update(oids)
        if cursor is not None:
            run.cursor = cursor
        if float(mono) - run.started > FDB_MAX_ROUND_S:
            self.drop(PAGE_TOO_SLOW, failure=PAGE_TOO_SLOW)
            _LOGGER.debug("MAC table round too slow (%d pages), dropped", run.pages)
            return PAGE_TOO_SLOW
        if getattr(page, "done", False) is not True:
            if run.pages >= FDB_MAX_PAGES or len(run.rows) >= FDB_MAX_PAGES * 32:
                self.drop(PAGE_TOO_LARGE, failure=PAGE_TOO_LARGE)
                _LOGGER.debug(
                    "MAC table round too large (%d pages), dropped", run.pages
                )
                return PAGE_TOO_LARGE
            if cursor is None:
                # a full page without a cursor cannot go on
                self.drop(PAGE_FAILED, failure=FAIL_BAD_PAGE)
                return PAGE_FAILED
            return PAGE_RUNNING
        table, counts = assemble(run.rows, ports)
        per_port: dict[int, int] = {}
        for if_index in table.values():
            per_port[if_index] = per_port.get(if_index, 0) + 1
        self._last = FdbRound(
            table=MappingProxyType(table),
            rows=counts["rows"],
            macs=counts["macs"],
            unmapped=counts["unmapped"],
            ambiguous=counts["ambiguous"],
            pages=run.pages,
            per_port=MappingProxyType(dict(sorted(per_port.items()))),
            started=run.started,
            ended=float(mono),
            ended_at=_iso(wall),
        )
        self._running = None
        self._status = "ok"
        _LOGGER.debug(
            "MAC table round: %d rows, %d MACs, %d unmapped, %d ambiguous, "
            "%d pages, %.1f s",
            counts["rows"],
            counts["macs"],
            counts["unmapped"],
            counts["ambiguous"],
            self._last.pages,
            self._last.ended - self._last.started,
        )
        return PAGE_DONE

    def discard_running(self) -> bool:
        """Forget the running round only; status and last round stay.

        For a switch restart: its pages before and after the restart are
        not one table. Returns True when a round was running.
        """
        running = self._running is not None
        self._running = None
        return running

    def drop(self, status: str, *, failure: str | None = None) -> None:
        """Drop the running round and report ``status``; keep the last round.

        ``suspended`` and ``off`` also forget the last round. ``failure``
        (one of ``FDB_FAILURES``) becomes ``last_failure``; without it the
        last failure stays.
        """
        if status not in FDB_STATUSES:
            raise ValueError(f"bad fdb status {status!r}")
        if failure is not None and failure not in FDB_FAILURES:
            raise ValueError(f"bad fdb failure {failure!r}")
        self._running = None
        self._status = status
        if failure is not None:
            self._last_failure = failure
        if status in ("suspended", "off"):
            self._last = None

    # -- output ----------------------------------------------------------

    def last_round(self, mono: float | None) -> FdbRound | None:
        """The last complete round while it is valid (``FDB_HOLD_S``)."""
        last = self._last
        if last is None:
            return None
        if mono is not None and float(mono) - last.ended > FDB_HOLD_S:
            return None
        return last

    def table(self, mono: float | None) -> Mapping[str, int] | None:
        """MAC -> ifIndex of the valid round, else None."""
        last = self.last_round(mono)
        return last.table if last is not None else None

    def snapshot(self, *, supported: bool, mono: float | None) -> dict[str, Any]:
        """The ``fdb`` block of contract 7.12 (counts only, never a MAC)."""
        if not supported:
            return empty_block(supported=False, status="off")
        last = self._last
        valid = self.last_round(mono)
        if last is None:
            block = empty_block(supported=True, status=self._status)
            block["last_failure"] = self._last_failure
            return block
        busiest: int | None = None
        if last.per_port:
            top = max(last.per_port.values())
            leaders = [i for i, n in last.per_port.items() if n == top]
            busiest = leaders[0] if len(leaders) == 1 else None
        return {
            "supported": True,
            "status": self._status,
            "polled_at": last.ended_at,
            "valid": valid is not None,
            "rows": last.rows,
            "macs": last.macs,
            "unmapped": last.unmapped,
            "ambiguous": last.ambiguous,
            "pages": last.pages,
            "per_port": {str(i): n for i, n in last.per_port.items()},
            "busiest_if_index": busiest,
            "last_failure": self._last_failure,
        }


def empty_block(*, supported: bool, status: str) -> dict[str, Any]:
    """An ``fdb`` block without a round."""
    return {
        "supported": supported,
        "status": status,
        "polled_at": None,
        "valid": False,
        "rows": None,
        "macs": None,
        "unmapped": None,
        "ambiguous": None,
        "pages": None,
        "per_port": None,
        "busiest_if_index": None,
        "last_failure": None,
    }
