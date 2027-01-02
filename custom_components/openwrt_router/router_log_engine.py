"""Router messages of the log page, Home Assistant side (docs/log.md).

One per Home Assistant. It gets every line the polls read anyway (no router
call of its own), hands it to ``router_log_model`` and writes the rows to
``router_log_store`` every ten minutes. Off by default; one switch for all
routers. While it is on it also keeps the warnings and errors of this
integration, and listens on UDP 5514 to fill gaps: a very talkative router
overwrites lines before the next poll. The sender of such a line can be
forged, so it only fills a gap and is marked.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import secrets
import time
from collections import Counter, deque
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import timedelta
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.storage import STORAGE_DIR, Store

from . import store_guard
from .const import (
    CONF_HOST,
    DOMAIN,
    SEC_DEFAULT_SYSLOG_PORT,
    SEC_SYSLOG_BIND_HOST,
)
from .router_log_model import (
    CLASS_NOTE,
    CLASS_WARN,
    CODE_CAPPED,
    CODE_GAP,
    CODE_RESTART,
    COUNT_CAPPED,
    COUNT_LINES,
    COUNT_LOST,
    CRITICAL,
    DAY_MS,
    INFO,
    RETENTION_DAYS,
    WARNING,
    Context,
    Cursor,
    Folder,
    Line,
    ProgramCount,
    Row,
    classify,
    clean_line,
    device_ref,
)
from .router_log_store import (
    Found,
    LogFiles,
    NotDeleted,
    PartWritten,
    Tally,
    Test,
    day_of,
    same_row,
)
from .security_syslog import SyslogReceiver, async_resolve_host, sender_address
from .store_guard import RETRY_S, async_save_or_later, async_save_quietly

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

    from .coordinator import OpenWrtCoordinator
    from .security_logsrc import SecLogRecord

_LOGGER = logging.getLogger(__name__)

DATA_KEY: Final = f"{DOMAIN}_router_log"
STORAGE_KEY: Final = f"{DOMAIN}.router_log"
FOLDER: Final = f"{DOMAIN}_router_log"
# Rows of this integration itself; no config entry id looks like this.
OWN: Final = "_integration"
OWN_LOGGER: Final = __name__.rpartition(".")[0]

FLUSH: Final = timedelta(minutes=10)
TIDY_S: Final = 3600.0
CONTEXT_S: Final = 300.0
PENDING_MAX: Final = 3000  # rows in memory before an early write
UNWRITTEN_MAX: Final = 10_000  # rows kept while the disk refuses
DAY_ROWS_MAX: Final = 10_000  # ordinary rows of one router per day
OWN_PER_MINUTE: Final = 60
RECEIVED_S: Final = 600.0
RECEIVED_MAX: Final = 3000
RESTART_FILL_MAX: Final = 500  # lines before a crash; nobody knows how many
COUNT_DAYS: Final = 90
SETTINGS: Final = ("enabled", "presence", "assistant")
_ASKED: Final = "asked"  # in the store: switches whose yes is not given yet
_WHAT: Final = "The log's settings and position"

# What can be wrong, each with its own sentence on the page (docs/log.md).
PROBLEM_WRITE: Final = "write_failed"  # rows or the position are not on disk
PROBLEM_SETTINGS: Final = "settings_not_stored"  # a switch is off only until a restart
PROBLEM_MAPPING: Final = "mapping_lost"  # older rows cannot be matched to a device
PROBLEM_DELETE: Final = "not_deleted"  # something that had to go is still there
PROBLEM_ORPHANS: Final = "router_gone"  # rows of a router that is not set up
# Why a change of the switches was not (fully) done.
REFUSED_ON: Final = "not_switched_on"  # off, and a restart finds it off
REFUSED_UNCLEAR: Final = "on_unclear"  # off, but a restart may find it on
REFUSED_OFF: Final = "off_not_stored"
# Why a deletion is not confirmed.
FILES_LEFT: Final = "files_left"  # something is still there
MAY_RETURN: Final = "may_return"  # gone, but a restart would read it again
_ALL: Final = "*"  # no router and no device is called that


class DeleteUnproven(Exception):
    """Deleting one device cannot be confirmed; ``gone`` rows did go."""

    def __init__(self, reason: str, gone: int = 0) -> None:
        super().__init__(reason)
        self.reason = reason
        self.gone = gone


@dataclass(slots=True)
class _Router:
    """What is kept for one router between two polls."""

    cursor: Cursor = field(default_factory=Cursor)
    folder: Folder = field(default_factory=Folder)
    unwritten: list[Row] = field(default_factory=list)
    programs: ProgramCount = field(default_factory=ProgramCount)
    received: deque[tuple[float, str, int | None]] = field(
        default_factory=lambda: deque(maxlen=RECEIVED_MAX)
    )
    seen: deque[tuple[float, str]] = field(default_factory=lambda: deque(maxlen=1500))
    day: str = ""
    day_rows: int = 0
    # The last row number at the last poll: how many rows it made.
    last_seq: int = 0
    # Position and numbers that belong to the rows on disk. Only this is
    # stored: the cursor itself is ahead of the rows not written yet, and a
    # stored cursor that is ahead skips them after a restart.
    kept: dict[str, Any] = field(default_factory=lambda: _position(Cursor(), 0, "", 0))
    kept_counts: dict[str, dict[str, int]] = field(default_factory=dict)

    def position(self) -> dict[str, Any]:
        """Where it is now (true for the disk once every open row is written)."""
        return _position(self.cursor, self.folder.seq, self.day, self.day_rows)


def _position(cursor: Cursor, seq: int, day: str, day_rows: int) -> dict[str, Any]:
    return {"cursor": cursor.dump(), "seq": seq, "day": day, "day_rows": day_rows}


_NOWHERE: Final = _position(Cursor(), 0, "", 0)


class _OwnHandler(logging.Handler):
    """Warnings and errors of this integration."""

    def __init__(self, engine: RouterLog) -> None:
        super().__init__(logging.WARNING)
        self._engine = engine

    def emit(self, record: logging.LogRecord) -> None:
        """Any thread; the engine takes it on the event loop."""
        if record.name.startswith(f"{OWN_LOGGER}.router_log"):
            return
        try:
            text = record.getMessage()
            self._engine.hass.loop.call_soon_threadsafe(
                self._engine.note_own, record.name, record.levelno, text
            )
        except Exception:  # noqa: BLE001 - never log from a log handler
            return


class RouterLog:
    """The log, its settings and the routers that feed it."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.files = LogFiles(Path(hass.config.path(STORAGE_DIR, FOLDER)))
        self.settings: dict[str, bool] = dict.fromkeys(SETTINGS, False)
        self.key = secrets.token_bytes(32)
        # day -> router -> counter -> number
        self.counts: dict[str, dict[str, dict[str, int]]] = {}
        self.since: float | None = None
        self.loaded = False
        # Rows, or the position that belongs to them, are not on disk.
        self._write_problem = False
        # Per switch: may the file say "on"? True after a proven write of "on"
        # and after any write of "on" that was not proven to have failed.
        self._disk_may_say_on: dict[str, bool] = dict.fromkeys(SETTINGS, False)
        # Was there ever a file? Then one that cannot be found now is no proof
        # that a restart reads nothing. And do we know what it says?
        self._file_seen = False
        self._file_known = True
        self._unsaved = False
        # How often each switch was taken back: a yes still on its way to the
        # disk must not overtake a later no.
        self._noes: Counter[str] = Counter()
        # Deletions that did not get everything: _ALL, a device or a router.
        self._undeleted: set[str] = set()
        # Folders of routers removed in this session; every flush tries again.
        self._leftover: set[str] = set()
        # Folders without a router, found at the start; only shown.
        self._orphans: set[str] = set()
        self._removed: set[str] = set()
        self._retry: CALLBACK_TYPE | None = None
        self._stopping = False
        self._closed = False
        # The day the key was made anew although rows were there: rows up to
        # that day name devices with a key nobody has any more.
        self.key_lost: str | None = None
        self.unmapped = False
        self._routers: dict[str, _Router] = {}
        self._coordinators: dict[str, OpenWrtCoordinator] = {}
        self._store: Store[dict[str, Any]] = Store(
            hass, 1, STORAGE_KEY, private=True, atomic_writes=True
        )
        self._context: Context | None = None
        self._context_at = 0.0
        self._tidied: float | None = None
        self._lock = asyncio.Lock()
        self._unsub: list[CALLBACK_TYPE] = []
        self._handler: _OwnHandler | None = None
        self._own_window = (0.0, 0)
        self._own_receiver: SyslogReceiver | None = None
        self._senders: dict[str, str] = {}
        self._flushing = False

    # --- life ------------------------------------------------------------------------

    async def async_load(self) -> None:
        """Read the store and start the timer."""
        try:
            raw = await self._store.async_load()
        except Exception as err:  # noqa: BLE001 - a new one beats none
            _LOGGER.warning("Router log settings unreadable (%s)", type(err).__name__)
            raw = None
            self._file_seen, self._file_known = True, False
        self._file_seen = self._file_seen or raw is not None
        trusted = isinstance(raw, Mapping) and _key_of(raw) is not None
        if trusted:
            self._restore(raw)
        self._disk_may_say_on = dict(self.settings)
        await self._async_meet_the_files(trusted)
        self.loaded = True
        self._unsub = [
            async_track_time_interval(
                self.hass, self._on_timer, FLUSH, cancel_on_shutdown=True
            ),
            self.hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, self._on_stop),
        ]
        self._sync_handler()

    def _restore(self, raw: Mapping[str, Any]) -> None:
        """Take a store whose key is whole; without one nothing in it counts.

        Switches and key are always written together. A file without a usable
        key is therefore not what was written here, and no yes is taken from it.
        """
        key = _key_of(raw)
        if key is None:
            return
        self.key = key
        settings = raw.get("settings")
        if isinstance(settings, Mapping):
            for name in SETTINGS:
                self.settings[name] = settings.get(name) is True
        if raw.get(_ASKED):
            # Home Assistant ended between the wish and the consent: still a
            # no. The file is made tidy, it changes nothing.
            self._unsaved = True
        since = raw.get("since")
        self.since = float(since) if isinstance(since, int | float) else None
        lost = raw.get("key_lost")
        self.key_lost = (
            lost if isinstance(lost, str) and _DAY_RE.fullmatch(lost) else None
        )
        routers = raw.get("routers")
        for name, saved in routers.items() if isinstance(routers, Mapping) else ():
            if not isinstance(name, str) or not isinstance(saved, Mapping):
                continue
            self._place(self._router(name), saved)
        counts = raw.get("counts")
        if isinstance(counts, Mapping):
            self.counts = {
                day: {
                    r: {k: n for k, n in c.items() if isinstance(n, int)}
                    for r, c in rows.items()
                    if isinstance(r, str) and isinstance(c, Mapping)
                }
                for day, rows in counts.items()
                if isinstance(day, str) and isinstance(rows, Mapping)
            }
        for name, router in self._routers.items():
            router.kept_counts = self._counts_of(name)

    @staticmethod
    def _place(router: _Router, saved: Mapping[str, Any]) -> None:
        """Put a router where a stored position says."""
        router.cursor = Cursor.load(saved.get("cursor"))
        seq = saved.get("seq")
        if isinstance(seq, int) and not isinstance(seq, bool) and seq > 0:
            router.folder.seq = router.last_seq = seq
        # Stores up to 1.86.2 have no day; the files are counted then.
        day, rows = saved.get("day"), saved.get("day_rows")
        if (
            isinstance(day, str)
            and _DAY_RE.fullmatch(day)
            and isinstance(rows, int)
            and not isinstance(rows, bool)
            and rows >= 0
        ):
            router.day, router.day_rows = day, rows
        else:
            router.day, router.day_rows = "", 0
        router.kept = router.position()

    async def _async_meet_the_files(self, trusted: bool) -> None:
        """Bring what the store said in line with the rows that are on disk."""
        today = day_of(int(time.time() * 1000))
        try:
            (
                folders,
                positions,
                oldest,
                rows_today,
            ) = await self.hass.async_add_executor_job(self._read_files, today)
        except OSError as err:
            _LOGGER.warning("Router log files unreadable (%s)", type(err).__name__)
            if not trusted and self._file_seen:
                self.key_lost = today  # there may be rows of the old key
            return
        # Nobody can prove any more that a deletion was asked for and failed:
        # said on the page, which does not list them, and never deleted here.
        known = {e.entry_id for e in self.hass.config_entries.async_entries(DOMAIN)}
        self._orphans = folders - known - {OWN}
        for name, found in positions.items():
            router = self._routers.get(name)
            seq, cursor = found.get("seq"), found.get("cursor")
            if not isinstance(seq, int) or isinstance(seq, bool):
                continue
            if Cursor.load(cursor).dump() != cursor:
                continue  # damaged: better the store's older one than none
            if router is not None and seq <= router.folder.seq:
                continue
            # Written together with rows the store does not know: its last
            # write was lost. Without this the router's lines came twice.
            router = self._router(name)
            self._place(router, found)
            counts = found.get("counts")
            for rows in self.counts.values():
                rows.pop(name, None)
            for day, row in counts.items() if isinstance(counts, Mapping) else ():
                if isinstance(day, str) and isinstance(row, Mapping):
                    self.counts.setdefault(day, {})[name] = {
                        k: n for k, n in row.items() if isinstance(n, int)
                    }
            router.kept_counts = self._counts_of(name)
        for name, router in self._routers.items():
            if not router.day and name in rows_today:
                router.day, router.day_rows = today, rows_today[name]
                router.kept = router.position()
        if not trusted and oldest is not None:
            # The key is new, the rows are not: nobody can say any more which
            # of them are about one device.
            self.key_lost = today
            _LOGGER.warning(
                "The settings of the router log were lost. Older rows cannot be "
                "matched to a device any more; they go after their time or with "
                "'delete everything'"
            )
            self._unsaved = True
        self.unmapped = self._unmapped(oldest)
        if self._unsaved:
            await self._async_store()

    def _read_files(
        self, today: str
    ) -> tuple[set[str], dict[str, dict[str, Any]], str | None, dict[str, int]]:
        folders = self.files.folders()
        positions = self.files.positions()
        _size, oldest = self.files.usage()
        need = [n for n in folders if not self._router_day(n, positions)]
        rows = {n: self.files.count_rows(n, today) for n in need}
        return set(folders), positions, oldest, rows

    def _router_day(self, name: str, positions: Mapping[str, Any]) -> bool:
        """Is the number of today's rows known without counting them?"""
        router = self._routers.get(name)
        if router is not None and router.day:
            return True
        return isinstance((positions.get(name) or {}).get("day"), str)

    def _unmapped(self, oldest: str | None) -> bool:
        return (
            self.key_lost is not None and oldest is not None and oldest <= self.key_lost
        )

    def _counts_of(self, name: str) -> dict[str, dict[str, int]]:
        return {
            day: dict(rows[name]) for day, rows in self.counts.items() if name in rows
        }

    def _dump(
        self,
        settings: Mapping[str, bool] | None = None,
        asked: Iterable[str] = (),
    ) -> dict[str, Any]:
        """What goes to the store: only positions whose rows are on disk.

        ``asked`` are switches somebody wants on that are not on yet. Nothing
        reads a yes from them, older versions do not know them at all.
        """
        counts: dict[str, dict[str, dict[str, int]]] = {}
        for name, router in self._routers.items():
            for day, row in router.kept_counts.items():
                counts.setdefault(day, {})[name] = dict(row)
        return {
            "settings": dict(self.settings if settings is None else settings),
            **({_ASKED: sorted(asked)} if asked else {}),
            "key": self.key.hex(),
            "since": self.since,
            "key_lost": self.key_lost,
            # A router nothing was read from yet has nothing to say.
            "routers": {
                name: dict(r.kept)
                for name, r in self._routers.items()
                if r.kept != _NOWHERE
            },
            "counts": counts,
        }

    async def _on_timer(self, _now: Any) -> None:
        await self.async_sync_receiver()
        await self.async_flush()

    async def _on_stop(self, _event: Event) -> None:
        self._close_receiver()
        # Home Assistant only notes a write now and does it last: nothing can
        # be read back yet, so nothing is claimed either way.
        self._stopping = True
        self._cancel_retry()
        await self.async_flush()

    async def async_close(self) -> None:
        """Write and let go of everything (tests, end of Home Assistant)."""
        for unsub in self._unsub:
            unsub()
        self._unsub = []
        self._closed = True
        self._cancel_retry()
        self._remove_handler()
        self._close_receiver()
        await self.async_flush()

    # --- settings ----------------------------------------------------------------------

    async def async_set(self, changes: Mapping[str, bool]) -> str | None:
        """Change switches; what is stored already stays.

        Off holds at once, whatever the disk says. On only counts once the
        file says so, and it gets there in two steps: first the wish, next to
        the switches, which a restart takes for a no; then, when that was read
        back, the yes itself. A disk that does not work is found out in the
        first step, where a crash leaves no yes behind that was refused.

        Returns None when everything asked for is in force and on disk (or was
        taken back by a later no), else ``REFUSED_ON`` (nothing was switched
        on, a restart finds it off), ``REFUSED_UNCLEAR`` (nothing was switched
        on, but the file may say yes) or ``REFUSED_OFF`` (off now, but the
        file may still say on).
        """
        wanted = {n: v is True for n, v in changes.items() if n in SETTINGS}
        offs = [n for n, v in wanted.items() if not v]
        self._noes.update(offs)
        noes = self._noes.copy()
        # Before the lock: a write that is under way must not delay a no.
        self.settings.update(dict.fromkeys(offs, False))
        self._sync_handler()
        async with self._lock:
            # Again: a yes that was being stored meanwhile is older than this no.
            self.settings.update(dict.fromkeys(offs, False))
            self._sync_handler()
            ons = {n for n, v in wanted.items() if v and not self.settings[n]}
            try:
                stored = await self._async_flush(force=True, asked=ons)
            finally:
                self._flushing = False
            if ons and stored:
                stored = await self._async_switch_on(ons, noes)
        await self.async_sync_receiver()
        if ons and not stored:
            unclear = any(self._disk_may_say_on[n] for n in ons)
            return REFUSED_UNCLEAR if unclear else REFUSED_ON
        if any(not v and self._disk_may_say_on[n] for n, v in wanted.items()):
            return REFUSED_OFF
        return None

    async def _async_switch_on(self, ons: set[str], noes: Counter[str]) -> bool:
        """The second step of a yes: write it, and only then let it hold.

        False when it is not proven to be on disk. Then nothing is on, and the
        file is told so at once: it may hold the yes by now.
        """

        def still(names: set[str]) -> set[str]:
            return {n for n in names if self._noes[n] == noes[n]}

        ons = still(ons)
        if not ons:
            return True
        if self._stopping:
            return False  # a yes that is only noted now could not be checked
        before, rows_failed = self.since, self._write_problem
        if "enabled" in ons:
            self.since = time.time()
        try:
            stored = await self._async_store(
                {**self.settings, **dict.fromkeys(ons, True)}
            )
        except BaseException:
            # Given up in the middle: nobody knows what the file says.
            self.since = before
            self._disk_may_say_on.update(dict.fromkeys(ons, True))
            self._unsaved = True
            self._retry_soon()
            raise
        if not stored:
            self.since = before
            self._write_problem = not await self._async_store() or rows_failed
            return False
        ons = still(ons)
        self.settings.update(dict.fromkeys(ons, True))
        if "enabled" in ons:
            # The cursors moved on while it was off: the log starts here. Only
            # a router not read since the start still gives all it has.
            for router in self._routers.values():
                router.received.clear()
        else:
            self.since = before
        self._sync_handler()
        return True

    @property
    def not_stored(self) -> list[str]:
        """Switches that are off now but may be on again after a restart."""
        return [
            n for n in SETTINGS if not self.settings[n] and self._disk_may_say_on[n]
        ]

    @property
    def problems(self) -> list[str]:
        """Everything that is wrong right now, each its own matter."""
        found = []
        if self._write_problem:
            found.append(PROBLEM_WRITE)
        if self.not_stored:
            found.append(PROBLEM_SETTINGS)
        if self.unmapped:
            found.append(PROBLEM_MAPPING)
        if self._undeleted or self._leftover:
            found.append(PROBLEM_DELETE)
        if self._orphans:
            found.append(PROBLEM_ORPHANS)
        return found

    @property
    def problem(self) -> str | None:
        """The first of :attr:`problems`."""
        return next(iter(self.problems), None)

    def _sync_handler(self) -> None:
        if not self.settings["enabled"]:
            self._remove_handler()
        elif self._handler is None:
            self._handler = _OwnHandler(self)
            logging.getLogger(OWN_LOGGER).addHandler(self._handler)

    def _remove_handler(self) -> None:
        if self._handler is not None:
            logging.getLogger(OWN_LOGGER).removeHandler(self._handler)
            self._handler = None

    # --- taking lines --------------------------------------------------------------------

    def _router(self, name: str) -> _Router:
        return self._routers.setdefault(name, _Router())

    @callback
    def attach(self, entry_id: str, coordinator: OpenWrtCoordinator) -> None:
        """One router feeds the log from now on."""
        self._coordinators[entry_id] = coordinator
        self._leftover.discard(entry_id)
        self._orphans.discard(entry_id)
        self._removed.discard(entry_id)
        self._context = None  # its names count from the first line on

        def observe(entries: list[dict[str, Any]]) -> None:
            # A late answer of a router that was removed meanwhile must not
            # bring back what was deleted, and one of before a reload not be
            # taken for a restart of the router, which reads all lines again.
            if (
                entry_id not in self._removed
                and self._coordinators.get(entry_id, coordinator) is coordinator
            ):
                self.observe(entry_id, entries)

        coordinator.attach_log_observer(observe)

    @callback
    def detach(self, entry_id: str) -> None:
        """The router was unloaded; its rows stay."""
        self._coordinators.pop(entry_id, None)
        if not self._coordinators:
            # Nobody is left to listen to: the port is free until a router
            # is back (the Security Center's own receiver is not touched).
            self._close_receiver()

    @callback
    def observe(self, entry_id: str, entries: list[dict[str, Any]]) -> None:
        """The lines of one log read (every one the router still had)."""
        router = self._router(entry_id)
        now = int(time.time() * 1000)
        before = router.cursor.last_ts
        # Without the log only the numbers of the diagnostics are kept, no text.
        batch = router.cursor.take(entries, now)
        for entry, _ts, _est in batch.lines:
            router.programs.add(entry)
        if not self.settings["enabled"]:
            router.received.clear()
            return
        if not batch.lines:
            return
        ctx = self.context()
        first = batch.lines[0][1]
        filled = 0
        if batch.missed or batch.restarted:
            most = batch.missed + (RESTART_FILL_MAX if batch.restarted else 0)
            filled = self._fill(router, ctx, before, first, batch.lines, most)
        lost = max(0, batch.missed - filled)
        self._count(entry_id, first, COUNT_LINES, len(batch.lines) + batch.missed)
        if lost:
            self._count(entry_id, first, COUNT_LOST, lost)
            router.folder.add(
                Line(CLASS_NOTE, INFO, "", code=CODE_GAP), first, count=lost
            )
        if batch.restarted:
            router.folder.add(Line(CLASS_NOTE, INFO, "", code=CODE_RESTART), first)
        for entry, ts, estimated in batch.lines:
            self._take(entry_id, router, entry, ts, ctx, estimated=estimated)
        at = time.time()
        router.seen.extend((at, _said(e)) for e, _ts, _est in batch.lines[-700:])
        _drop_old(router.received, at - RECEIVED_S)
        if sum(len(r.folder) for r in self._routers.values()) > PENDING_MAX:
            self._early_flush()

    def _take(
        self,
        entry_id: str,
        router: _Router,
        entry: Mapping[str, Any],
        ts: int,
        ctx: Context,
        *,
        estimated: bool = False,
        received: bool = False,
    ) -> None:
        line = classify(entry, ctx)
        if line is None:
            return
        if isinstance(line, str):
            self._count(entry_id, ts, line, 1)
            return
        day = day_of(ts)
        # Only forward: a late line of yesterday must not open the day anew.
        if day > router.day:
            router.day, router.day_rows = day, 0
        if line.cls == CLASS_NOTE and router.day_rows >= DAY_ROWS_MAX:
            self._count(entry_id, ts, COUNT_CAPPED, 1)
            line = Line(CLASS_NOTE, INFO, "", code=CODE_CAPPED)
        router.folder.add(line, ts, estimated=estimated, received=received)
        router.day_rows += router.folder.seq - router.last_seq
        router.last_seq = router.folder.seq

    def _count(self, entry_id: str, ts: int, name: str, number: int) -> None:
        row = self.counts.setdefault(day_of(ts), {}).setdefault(entry_id, {})
        row[name] = row.get(name, 0) + number

    @callback
    def note_own(self, name: str, level: int, text: str) -> None:
        """A warning or an error of this integration."""
        if not self.settings["enabled"]:
            return
        now = time.time()
        start, number = self._own_window
        if now - start >= 60:
            start, number = now, 0
        self._own_window = (start, number + 1)
        if number >= OWN_PER_MINUTE:
            return
        module = name.rpartition(".")[2][:32]
        line = Line(
            CLASS_WARN,
            CRITICAL if level >= logging.ERROR else WARNING,
            module,
            text=clean_line(text, self.context(), own=True) or None,
        )
        self._router(OWN).folder.add(line, int(now * 1000))

    # --- what is known about the own network --------------------------------------------

    def context(self) -> Context:
        """Names and addresses to take out of a text (built every 5 minutes)."""
        now = time.monotonic()
        if self._context is None or now - self._context_at > CONTEXT_S:
            try:
                self._context = self._build_context()
            except Exception as err:  # noqa: BLE001 - see below
                _LOGGER.debug("Router log: names not read (%s)", type(err).__name__)
                # Better the old names than none.
                self._context = self._context or Context(self.key)
            self._context_at = now
        self._context.presence = self.settings["presence"]
        return self._context

    def _build_context(self) -> Context:
        from .device_records import async_get_device_records

        names: set[str] = set()
        mac_of_ip: dict[str, str] = {}
        own: set[str] = set()
        for coordinator in self._coordinators.values():
            data = getattr(coordinator, "data", None)
            if data is None:
                continue
            entry = getattr(coordinator, "_entry", None)
            own.add(str(getattr(entry, "title", "")).lower())
            for mac, lease in (data.dhcp_leases or {}).items():
                _remember(names, mac_of_ip, mac, lease)
            for client in data.clients or ():
                _remember(names, mac_of_ip, client.get("mac"), client)
                names.add(str(client.get("ssid") or ""))
            for iface in data.ap_interfaces or ():
                names.add(str(iface.get("ssid") or ""))
        records = async_get_device_records(self.hass)
        if records is not None:
            names.update(n for m in records.macs() if (n := records.name_of(m)))
        return Context(
            self.key,
            frozenset(n for n in names if n and n.lower() not in own),
            mac_of_ip,
        )

    # --- lines received over the network ---------------------------------------------------

    @callback
    def receive(self, record: SecLogRecord) -> None:
        """One line of the syslog receiver (its own or the Security Center's)."""
        if not self.settings["enabled"]:
            return
        entry_id = self._senders.get(record.router)
        if entry_id is None:
            return
        router = self._router(entry_id)
        head = "" if record.proc == "kernel" or not record.proc else record.proc
        if head and record.pid is not None:
            head = f"{head}[{record.pid}]"
        text = f"{head}: {record.msg}" if head else record.msg
        if record.proc == "kernel":
            text = f"kernel: {record.msg}"
        router.received.append((record.recv, text, record.pri))
        _drop_old(router.received, record.recv - RECEIVED_S)

    def _fill(
        self,
        router: _Router,
        ctx: Context,
        before: int | None,
        first: int,
        lines: list[tuple[Mapping[str, Any], int, bool]],
        most: int,
    ) -> int:
        """Rows for lines the router had already dropped; how many there were.

        Never more than ``most``: a sender can be forged. Invented lines can
        still take the place of lost ones, that is why each row says "received".
        """
        if before is None or not router.received:
            return 0
        # Lines read from the router count once, however they arrived.
        polled = Counter(text for _at, text in router.seen)
        polled.update(_said(entry) for entry, _ts, _est in lines)
        left, right = before / 1000 - 2, first / 1000 + 2
        filled = 0
        entry_id = next(k for k, r in self._routers.items() if r is router)
        for at, text, pri in router.received:
            if polled[text] > 0:
                polled[text] -= 1
                continue
            if not left <= at <= right:
                continue
            if filled >= most:
                break
            filled += 1
            kernel = text.startswith("kernel: ")
            entry = {"msg": text, "priority": pri, "source": 0 if kernel else 1}
            self._take(entry_id, router, entry, int(at * 1000), ctx, received=True)
        router.received.clear()
        return filled

    async def async_sync_receiver(self) -> None:
        """Listen while the log is on; share the Security Center's receiver."""
        try:
            await self._async_sync_receiver()
        except Exception as err:  # noqa: BLE001 - gaps stay gaps
            _LOGGER.debug("Router log: receiver not ready (%s)", type(err).__name__)

    async def _async_sync_receiver(self) -> None:
        from .security_center import async_get_security_center

        center = async_get_security_center(self.hass)
        shared = getattr(center, "syslog", None)
        if not self.settings["enabled"]:
            self._close_receiver()
            if isinstance(shared, SyslogReceiver):
                shared.tap = None
            return
        senders = await self._async_senders()
        if isinstance(shared, SyslogReceiver):
            self._close_receiver()
            shared.tap = self.receive
            return
        if not self._coordinators:
            self._close_receiver()  # no router is loaded: nothing to listen to
            return
        receiver = self._own_receiver
        if receiver is None:
            settings = getattr(center, "settings", None) or {}
            receiver = SyslogReceiver(
                port=settings.get("syslog_port", SEC_DEFAULT_SYSLOG_PORT),
                host=settings.get("syslog_host") or SEC_SYSLOG_BIND_HOST,
            )
            receiver.tap = self.receive
            receiver.tap_only = True
            self._own_receiver = receiver
            receiver.set_senders(senders)
            await receiver.async_start(quiet=True)
            if self._own_receiver is not receiver or not receiver.listening:
                receiver.close()
                if self._own_receiver is receiver:
                    self._own_receiver = None
            return
        receiver.set_senders(senders)

    async def _async_senders(self) -> dict[str, str]:
        """Address -> router id, for the routers that are loaded."""
        from .tm_sources import build_router_map

        ids = build_router_map(self.hass).by_entry
        senders: dict[str, str] = {}
        self._senders = {}
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            router_id = ids.get(entry.entry_id)
            if router_id is None or entry.entry_id not in self._coordinators:
                continue
            host = str(entry.data.get(CONF_HOST, ""))
            address = sender_address(host) or await async_resolve_host(host)
            if address:
                senders[address] = router_id
                self._senders[router_id] = entry.entry_id
        return senders

    def _close_receiver(self) -> bool:
        receiver, self._own_receiver = self._own_receiver, None
        if receiver is None:
            return False
        receiver.close()
        return True

    async def async_release_port(self) -> None:
        """The Security Center wants the port; it shares its receiver then."""
        if self._close_receiver():
            await asyncio.sleep(0)
            await asyncio.sleep(0)

    @property
    def receiving(self) -> bool:
        """Did a router send lines within the last ten minutes?"""
        oldest = time.time() - RECEIVED_S
        return any(
            r.received and r.received[-1][0] > oldest for r in self._routers.values()
        )

    # --- writing -----------------------------------------------------------------------------

    @callback
    def _early_flush(self) -> None:
        if self._flushing:
            return
        self._flushing = True
        self.hass.async_create_background_task(
            self.async_flush(), "openwrt_router log write"
        )

    async def async_flush(self, *, force: bool = False) -> None:
        """Write the open rows, then the position that belongs to them."""
        async with self._lock:
            try:
                await self._async_flush(force)
            finally:
                self._flushing = False

    async def _async_flush(self, force: bool, asked: Iterable[str] = ()) -> bool:
        """One round; whether the store was written and read back as meant."""
        now = int(time.time() * 1000)
        self._trim_counts(now)
        if self._leftover:
            await self._async_drop_leftover()
        work: dict[str, list[Row]] = {}
        marks: dict[str, tuple[dict[str, Any], dict[str, dict[str, int]]]] = {}
        # No await in this loop: rows, position and numbers of one moment.
        for name, router in self._routers.items():
            router.unwritten = (router.unwritten + router.folder.close())[
                -UNWRITTEN_MAX:
            ]
            marks[name] = (router.position(), self._counts_of(name))
            if router.unwritten:
                work[name] = list(router.unwritten)
        today = day_of(now)
        failed: dict[str, set[int]] = {}
        if work:
            failed = await self.hass.async_add_executor_job(
                self._write, work, marks, today
            )
        for name, (position, counts) in marks.items():
            router = self._routers.get(name)
            if router is None:
                continue
            done = failed.get(name)
            if done is None:
                # Nothing else adds to it while the lock is held.
                router.unwritten = []
                router.kept, router.kept_counts = position, counts
            elif done:
                # Part of it is on disk: it must not be written again. The
                # position waits for the rest.
                router.unwritten = [r for r in router.unwritten if r["i"] not in done]
        if failed:
            self._write_problem = True
        stored = False
        if work or force or self.settings["enabled"] or self._unsaved:
            stored = await self._async_store(asked=asked)
            if not self._stopping:
                self._write_problem = bool(failed) or not stored
        mono = time.monotonic()
        if self._tidied is None or mono - self._tidied >= TIDY_S:
            self._tidied = mono
            await self.hass.async_add_executor_job(self._tidy, today, now)
            await self._async_usage()
        return stored

    async def _async_store(
        self,
        settings: Mapping[str, bool] | None = None,
        asked: Iterable[str] = (),
    ) -> bool:
        """Write the store and read it back; only what the file holds counts."""
        state = self._dump(settings, asked)
        if self._stopping:
            await async_save_quietly(self._store, state, _WHAT)
            return False
        wrote = await async_save_quietly(self._store, state, _WHAT)
        # Whether the write was refused aloud, dropped without a word or went
        # through: the file is asked. It also tells what a restart would read.
        found = await self._async_file()
        stored = found == json.loads(json.dumps(state))
        said = found.get("settings") if isinstance(found, Mapping) else None
        if isinstance(said, Mapping) and _key_of(found) is not None:
            self._disk_may_say_on = {n: said.get(n) is True for n in SETTINGS}
        elif found is None:
            # Nobody knows what the file holds: the old state, or this one.
            for name in SETTINGS:
                if state["settings"][name] or not self._file_known:
                    self._disk_may_say_on[name] = True
        else:
            # A file without a whole key gives no yes when it is loaded.
            self._disk_may_say_on = dict.fromkeys(SETTINGS, False)
        self._file_known = self._file_known or found is not None
        self._file_seen = self._file_seen or found is not _NO_FILE
        self._unsaved = not stored
        if stored:
            self._cancel_retry()
        else:
            if wrote:  # a refusal was logged already
                _LOGGER.warning("%s are not on disk after writing them", _WHAT)
            if self.not_stored:
                self._retry_soon()
        return stored

    async def _async_file(self) -> Any:
        """What the store's file holds right now; None when nobody can tell."""
        try:
            found = await store_guard.async_on_disk(self._store)
            if found is not store_guard.NOTHING:
                return found
            path = getattr(self._store, "path", None)
            if (
                isinstance(path, str)
                and not self._file_seen
                and await self.hass.async_add_executor_job(_surely_absent, path)
            ):
                return _NO_FILE  # a restart reads nothing, so no yes either
        except Exception as err:  # noqa: BLE001 - unknown is not stored
            _LOGGER.debug("The log's store was not read back (%s)", type(err).__name__)
        return None

    @callback
    def _retry_soon(self) -> None:
        """One more try in a minute; after that every flush tries."""
        if self._retry is None and not self._stopping and not self._closed:
            self._retry = async_call_later(self.hass, RETRY_S, self._on_retry)

    def _cancel_retry(self) -> None:
        retry, self._retry = self._retry, None
        if retry is not None:
            retry()

    async def _on_retry(self, _now: Any) -> None:
        self._retry = None
        await self.async_flush()

    def _write(
        self,
        work: Mapping[str, list[Row]],
        marks: Mapping[str, tuple[dict[str, Any], dict[str, dict[str, int]]]],
        today: str,
    ) -> dict[str, set[int]]:
        """Rows and their position, router by router; who failed and what got through."""
        failed: dict[str, set[int]] = {}
        for name, rows in work.items():
            position, counts = marks[name]
            try:
                self.files.append(
                    name, rows, today, position={**position, "counts": counts}
                )
            except PartWritten as err:
                _LOGGER.warning("Router log not written (%s)", type(err).__name__)
                failed[name] = set(err.done)
            except OSError as err:
                _LOGGER.warning("Router log not written (%s)", type(err).__name__)
                failed[name] = set()
        return failed

    def _tidy(self, today: str, now: int) -> None:
        """Pack and expire."""
        # Each on its own: a day that cannot be packed (disk full) must not
        # keep what is too old or too much.
        for step in (partial(self.files.pack, today), partial(self.files.expire, now)):
            try:
                step()
            except OSError as err:
                _LOGGER.warning("Router log not tidied (%s)", type(err).__name__)

    async def _async_usage(self) -> tuple[int | None, str | None]:
        """Bytes and the oldest day; None and None when nobody can look."""
        try:
            size, oldest = await self.hass.async_add_executor_job(self.files.usage)
            if self._orphans:  # their rows end with their time like all others
                self._orphans &= set(
                    await self.hass.async_add_executor_job(self.files.folders)
                )
        except OSError as err:
            # Nothing is known, so nothing that was wrong is over.
            _LOGGER.debug("Router log files unreadable (%s)", type(err).__name__)
            return None, None
        self.unmapped = self._unmapped(oldest)
        if not size:
            self._undeleted.clear()  # the last row went, by its time or by hand
        return size, oldest

    def _trim_counts(self, now: int) -> None:
        oldest = day_of(now - COUNT_DAYS * DAY_MS)
        for day in [d for d in self.counts if d < oldest]:
            del self.counts[day]

    # --- reading ---------------------------------------------------------------------------------

    def _pending(self) -> list[tuple[str, Row]]:
        return [
            (name, row)
            for name, router in self._routers.items()
            for row in (*router.unwritten, *router.folder.rows())
        ]

    async def async_search(
        self,
        since: int,
        until: int,
        *,
        routers: Iterable[str] | None = None,
        classes: Iterable[str] = tuple(RETENTION_DAYS),
        test: Test | None = None,
        limit: int = 1000,
    ) -> Found:
        """Rows in ``[since, until)`` (ms), newest first, written or not.

        OSError when nobody can look into the folders.
        """
        # Before the files: a row that is written meanwhile then comes twice,
        # which is sorted out below, instead of not at all.
        wanted = None if routers is None else set(routers)
        classes = tuple(classes)
        open_rows = [
            (name, row)
            for name, row in self._pending()
            if (wanted is None or name in wanted)
            and row["c"] in classes
            and since <= row["t"] < until
            and (test is None or test(name, row))
        ]

        def read() -> Found:
            names = self.files.folders()
            return self.files.search(
                names if wanted is None else [n for n in names if n in wanted],
                since,
                until,
                classes=classes,
                test=test,
                limit=limit,
            )

        found = await self.hass.async_add_executor_job(read)
        have = {same_row(name, row) for name, row in found.rows}
        found.rows += [
            (name, row)
            for name, row in open_rows
            if same_row(name, row) not in have
            and (found.edge is None or row["t"] >= found.edge)
        ]
        found.rows.sort(key=lambda r: (-r[1]["t"], -r[1]["i"]))
        return found

    async def async_tally(
        self, since: int, until: int, routers: Iterable[str] | None = None
    ) -> Tally:
        """Messages per router, class, severity and code."""
        # Before the files, as in async_search; the files know which of these
        # rows were written meanwhile.
        wanted = None if routers is None else set(routers)
        open_rows = [
            (name, row)
            for name, row in self._pending()
            if since <= row["t"] < until and (wanted is None or name in wanted)
        ]

        def read() -> Tally:
            names = self.files.folders()
            return self.files.tally(
                names if wanted is None else [n for n in names if n in wanted],
                since,
                until,
                waiting=open_rows,
            )

        return await self.hass.async_add_executor_job(read)

    def counted(self, since: int, until: int) -> dict[str, dict[str, int]]:
        """Numbers per router over the days of a window."""
        first, last = day_of(since), day_of(max(since, until - 1))
        out: dict[str, Counter[str]] = {}
        for day, rows in self.counts.items():
            if first <= day <= last:
                for name, row in rows.items():
                    out.setdefault(name, Counter()).update(row)
        return {name: dict(c) for name, c in out.items()}

    async def async_status(self) -> dict[str, Any]:
        """Settings and size for the page."""
        size, oldest = await self._async_usage()
        now = int(time.time() * 1000)
        return {
            **self.settings,
            "since": self.since,
            "bytes": size,  # None: nobody can look right now
            "oldest_day": oldest,
            "problem": self.problem,
            "problems": self.problems,
            # off in this session, but the file may still say on
            "not_stored": self.not_stored,
            # rows up to this day cannot be matched to a device any more
            "unmapped_until": self.key_lost if self.unmapped else None,
            "receiving": self.receiving,
            "retention_days": dict(RETENTION_DAYS),
            "today": self.counted(now, now + 1),
        }

    def diagnostics(self, entry_id: str) -> dict[str, Any]:
        """Numbers per program of one router, no text."""
        router = self._routers.get(entry_id)
        return {
            **self.settings,
            "problem": self.problem,
            "problems": self.problems,
            "receiving": self.receiving,
            "listening": self._own_receiver is not None,
            "programs": router.programs.as_dict() if router else {},
            "days": {
                day: rows[entry_id]
                for day, rows in sorted(self.counts.items())[-7:]
                if entry_id in rows
            },
        }

    # --- forgetting ------------------------------------------------------------------------------

    async def async_forget_device(self, mac: str) -> int:
        """Delete every row about one device; rows deleted.

        Raises :class:`DeleteUnproven` when a file refused, or when a restart
        would read deleted lines from the router once more.

        While :attr:`unmapped` is set, rows of before the key was lost are
        not found: zero then does not mean that there was nothing.
        """
        device = device_ref(mac, self.key)
        if device is None:
            return 0
        async with self._lock:
            gone, left = 0, False
            for router in self._routers.values():
                gone += router.folder.forget_device(device)
                keep = [r for r in router.unwritten if r.get("d") != device]
                gone += len(router.unwritten) - len(keep)
                router.unwritten = keep
                # Lines received over the network are still text: one about
                # this device must not become a row later. A gap is said then.
                router.received.clear()
            try:
                gone += await self.hass.async_add_executor_job(
                    self.files.forget_device, device
                )
            except NotDeleted as err:
                gone += err.gone
                left = True
            self._note_undeleted(device, left)
            # The position on disk is still before the rows that were only in
            # memory: a restart would read them again. The other rows have to
            # be written for it to move on.
            stored = await self._async_flush(force=True)
            waits = any(r.unwritten for r in self._routers.values())
        if why := _unproven(left, stored and not waits):
            raise DeleteUnproven(why, gone)
        return gone

    async def async_forget_router(self, entry_id: str) -> None:
        """Delete everything about a removed router.

        Files that refuse are said on the page and tried again with every
        flush: nobody else would ever delete them by hand.
        """
        async with self._lock:
            self._coordinators.pop(entry_id, None)
            self._routers.pop(entry_id, None)
            for rows in self.counts.values():
                rows.pop(entry_id, None)
            self._removed.add(entry_id)
            self._leftover.add(entry_id)
            await self._async_drop_leftover()
            # What was deleted stays deleted; the numbers on disk follow.
            await self._async_store_or_soon()

    async def _async_drop_leftover(self) -> None:
        for name in sorted(self._leftover):
            try:
                await self.hass.async_add_executor_job(self.files.forget_router, name)
            except NotDeleted as err:
                _LOGGER.warning(
                    "Messages of a removed router could not be deleted "
                    "(files left: %s); it is tried again",
                    err.left,
                )
            else:
                self._leftover.discard(name)

    async def async_clear(self) -> str | None:
        """Delete all rows and numbers; the switches stay.

        None when that is proven, else ``FILES_LEFT`` (a file refused) or
        ``MAY_RETURN`` (a restart would read lines from the routers again).
        """
        async with self._lock:
            for router in self._routers.values():
                router.folder.close()
                router.unwritten = []
                router.received.clear()
                # Nothing is open any more: the position is where the router is.
                router.kept, router.kept_counts = router.position(), {}
            self.counts = {}
            self.since = time.time() if self.settings["enabled"] else None
            left = False
            try:
                await self.hass.async_add_executor_job(self.files.clear)
            except NotDeleted as err:
                _LOGGER.warning("Router log: %s files could not be deleted", err.left)
                left = True
            else:
                # No row is left that an older key could have named.
                self.key_lost, self.unmapped = None, False
                self._undeleted.clear()
                self._leftover.clear()
                self._orphans.clear()
            self._note_undeleted(_ALL, left)
            # What was deleted stays deleted; the numbers on disk follow.
            stored = await self._async_store_or_soon()
        return _unproven(left, stored)

    def _note_undeleted(self, what: str, left: bool) -> None:
        if left:
            self._undeleted.add(what)
        else:
            self._undeleted.discard(what)

    async def _async_store_or_soon(self) -> bool:
        """After deleting: the store follows, now or in a minute; is it proven?"""
        state = self._dump()
        if self._stopping:
            await async_save_quietly(self._store, state, _WHAT)
        elif await async_save_or_later(self._store, state, _WHAT, self._dump):
            self._disk_may_say_on = dict(state["settings"])
            self._file_seen = self._file_known = True
            self._unsaved = False
            self._cancel_retry()
            return True
        else:
            # Home Assistant writes what holds then in a minute; the next
            # flush reads it back.
            self._unsaved = self._write_problem = True
        return False


def _unproven(left: bool, stored: bool) -> str | None:
    """Why a deletion is not confirmed; only what is gone for good is."""
    if left:
        return FILES_LEFT
    return None if stored else MAY_RETURN


def _surely_absent(path: str) -> bool:
    """No such file. One that nobody may look for is not proven absent."""
    try:
        os.lstat(path)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return False


def _said(entry: Mapping[str, Any]) -> str:
    """A polled line in the form :meth:`RouterLog.receive` keeps."""
    msg = str(entry.get("msg", ""))
    if entry.get("source") == 0 and not msg.startswith("kernel: "):
        return f"kernel: {msg}"
    return msg


def _drop_old(received: deque[tuple[float, str, int | None]], oldest: float) -> None:
    while received and received[0][0] < oldest:
        received.popleft()


_NO_FILE: Final[Mapping[str, Any]] = {}
_MAC = re.compile(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")
_DAY_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _key_of(raw: Mapping[str, Any]) -> bytes | None:
    """The key of a store, when it is whole."""
    try:
        key = bytes.fromhex(raw["key"])
    except (KeyError, TypeError, ValueError):
        return None
    return key if len(key) == 32 else None


def _remember(
    names: set[str], mac_of_ip: dict[str, str], mac: Any, facts: Mapping[str, Any]
) -> None:
    if host := facts.get("hostname"):
        names.add(str(host))
    if (ip := facts.get("ip")) and isinstance(mac, str) and _MAC.fullmatch(mac):
        mac_of_ip[str(ip)] = mac


@callback
def async_get_router_log(hass: Any) -> RouterLog | None:
    """The log once its settings are read."""
    data = getattr(hass, "data", None)
    log = data.get(DATA_KEY) if isinstance(data, dict) else None
    return log if isinstance(log, RouterLog) and log.loaded else None


async def async_setup_router_log(hass: HomeAssistant) -> None:
    """Create it and its routes once per Home Assistant."""
    if DATA_KEY in hass.data:
        return
    log = hass.data[DATA_KEY] = RouterLog(hass)
    await log.async_load()
    from .log_views import async_register_log_views

    async_register_log_views(hass)


async def async_attach_router(
    hass: HomeAssistant, entry: ConfigEntry, coordinator: OpenWrtCoordinator
) -> None:
    """Let one router feed the log."""
    log = async_get_router_log(hass)
    if log is None:
        return
    log.attach(entry.entry_id, coordinator)
    entry.async_on_unload(partial(log.detach, entry.entry_id))
    if log.settings["enabled"]:
        await log.async_sync_receiver()


async def async_release_log_port(hass: Any) -> None:
    """Called by the Security Center before it opens its own receiver."""
    log = async_get_router_log(hass)
    if log is not None:
        await log.async_release_port()
