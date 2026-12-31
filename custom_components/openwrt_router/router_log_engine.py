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
import logging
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
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import STORAGE_DIR, Store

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
    Tally,
    Test,
    add_to,
    day_of,
)
from .security_syslog import SyslogReceiver, async_resolve_host, sender_address
from .store_guard import async_save_or_later, async_save_quietly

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
        self.problem: str | None = None
        self.loaded = False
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
        if isinstance(raw, Mapping):
            self._restore(raw)
        self.loaded = True
        self._unsub = [
            async_track_time_interval(
                self.hass, self._on_timer, FLUSH, cancel_on_shutdown=True
            ),
            self.hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, self._on_stop),
        ]
        self._sync_handler()

    def _restore(self, raw: Mapping[str, Any]) -> None:
        settings = raw.get("settings")
        if isinstance(settings, Mapping):
            for name in SETTINGS:
                self.settings[name] = settings.get(name) is True
        try:
            key = bytes.fromhex(raw["key"])
        except (KeyError, TypeError, ValueError):
            key = b""
        if len(key) == 32:
            self.key = key
        since = raw.get("since")
        self.since = float(since) if isinstance(since, int | float) else None
        routers = raw.get("routers")
        for name, saved in routers.items() if isinstance(routers, Mapping) else ():
            if not isinstance(name, str) or not isinstance(saved, Mapping):
                continue
            router = self._router(name)
            router.cursor = Cursor.load(saved.get("cursor"))
            seq = saved.get("seq")
            if isinstance(seq, int) and not isinstance(seq, bool) and seq > 0:
                router.folder.seq = router.last_seq = seq
        counts = raw.get("counts")
        if isinstance(counts, Mapping):
            self.counts = {
                day: {
                    r: {k: n for k, n in c.items() if isinstance(n, int)}
                    for r, c in rows.items()
                    if isinstance(c, Mapping)
                }
                for day, rows in counts.items()
                if isinstance(day, str) and isinstance(rows, Mapping)
            }

    def _dump(self) -> dict[str, Any]:
        return {
            "settings": dict(self.settings),
            "key": self.key.hex(),
            "since": self.since,
            "routers": {
                name: {"cursor": r.cursor.dump(), "seq": r.folder.seq}
                for name, r in self._routers.items()
            },
            "counts": {
                day: {r: dict(c) for r, c in rows.items()}
                for day, rows in self.counts.items()
            },
        }

    async def _on_timer(self, _now: Any) -> None:
        await self.async_sync_receiver()
        await self.async_flush()

    async def _on_stop(self, _event: Event) -> None:
        self._close_receiver()
        await self.async_flush()

    async def async_close(self) -> None:
        """Write and let go of everything (tests, end of Home Assistant)."""
        for unsub in self._unsub:
            unsub()
        self._unsub = []
        self._remove_handler()
        self._close_receiver()
        await self.async_flush()

    # --- settings ----------------------------------------------------------------------

    async def async_set(self, changes: Mapping[str, bool]) -> None:
        """Change switches; what is stored already stays."""
        before = dict(self.settings)
        for name, value in changes.items():
            if name in SETTINGS:
                self.settings[name] = value
        if self.settings["enabled"] and not before["enabled"]:
            self.since = time.time()
            # The cursors moved on while it was off: the log starts here. Only a
            # router not read since the start still gives all it has.
            for router in self._routers.values():
                router.received.clear()
        self._sync_handler()
        await self.async_flush(force=True)
        await self.async_sync_receiver()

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
        self._context = None  # its names count from the first line on
        coordinator.attach_log_observer(partial(self.observe, entry_id))

    @callback
    def detach(self, entry_id: str) -> None:
        """The router was unloaded; its rows stay."""
        self._coordinators.pop(entry_id, None)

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
        if router.day != day:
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
        """Write the open rows, then the cursors that belong to them."""
        async with self._lock:
            try:
                await self._async_flush(force)
            finally:
                self._flushing = False

    async def _async_flush(self, force: bool) -> None:
        now = int(time.time() * 1000)
        work: dict[str, list[Row]] = {}
        for name, router in self._routers.items():
            router.unwritten = (router.unwritten + router.folder.close())[
                -UNWRITTEN_MAX:
            ]
            if router.unwritten:
                work[name] = router.unwritten
        self._trim_counts(now)
        state = self._dump()
        today = day_of(now)
        if work:
            failed = await self.hass.async_add_executor_job(self._write, work, today)
            for name in work.keys() - failed:
                if (router := self._routers.get(name)) is not None:
                    router.unwritten = []
            self.problem = "write_failed" if failed else None
            if failed:
                return  # the old cursors stay, so nothing is skipped
        if work or force or self.settings["enabled"]:
            if not await async_save_quietly(self._store, state, "The log's position"):
                self.problem = "write_failed"
            elif not work and self.problem == "write_failed":
                self.problem = None
        mono = time.monotonic()
        if self._tidied is None or mono - self._tidied >= TIDY_S:
            self._tidied = mono
            await self.hass.async_add_executor_job(self._tidy, today, now)

    def _write(self, work: Mapping[str, list[Row]], today: str) -> set[str]:
        failed = set()
        for name, rows in work.items():
            try:
                self.files.append(name, rows, today)
            except OSError as err:
                _LOGGER.warning("Router log not written (%s)", type(err).__name__)
                failed.add(name)
        return failed

    def _tidy(self, today: str, now: int) -> None:
        # Each on its own: a day that cannot be packed (disk full) must not
        # keep what is too old or too much.
        for step in (partial(self.files.pack, today), partial(self.files.expire, now)):
            try:
                step()
            except OSError as err:
                _LOGGER.warning("Router log not tidied (%s)", type(err).__name__)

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
        """Rows in ``[since, until)`` (ms), newest first, written or not."""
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
            names = self.files.routers()
            return self.files.search(
                names if wanted is None else [n for n in names if n in wanted],
                since,
                until,
                classes=classes,
                test=test,
                limit=limit,
            )

        found = await self.hass.async_add_executor_job(read)
        have = {(name, row["i"]) for name, row in found.rows}
        found.rows += [
            (name, row)
            for name, row in open_rows
            if (name, row["i"]) not in have
            and (found.edge is None or row["t"] >= found.edge)
        ]
        found.rows.sort(key=lambda r: (-r[1]["t"], -r[1]["i"]))
        return found

    async def async_tally(
        self, since: int, until: int, routers: Iterable[str] | None = None
    ) -> Tally:
        """Messages per router, class, severity and code."""
        wanted = None if routers is None else set(routers)
        open_rows = [
            (name, row)
            for name, row in self._pending()
            if since <= row["t"] < until and (wanted is None or name in wanted)
        ]

        def read() -> Tally:
            names = self.files.routers()
            return self.files.tally(
                names if wanted is None else [n for n in names if n in wanted],
                since,
                until,
            )

        tally = await self.hass.async_add_executor_job(read)
        for name, row in open_rows:
            add_to(tally, name, row)
        return tally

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
        size, oldest = await self.hass.async_add_executor_job(self.files.usage)
        now = int(time.time() * 1000)
        return {
            **self.settings,
            "since": self.since,
            "bytes": size,
            "oldest_day": oldest,
            "problem": self.problem,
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
        """Delete every row about one device; rows deleted."""
        device = device_ref(mac, self.key)
        if device is None:
            return 0
        async with self._lock:
            gone = 0
            for router in self._routers.values():
                gone += router.folder.forget_device(device)
                keep = [r for r in router.unwritten if r.get("d") != device]
                gone += len(router.unwritten) - len(keep)
                router.unwritten = keep
                # Lines received over the network are still text: one about
                # this device must not become a row later. A gap is said then.
                router.received.clear()
            return gone + await self.hass.async_add_executor_job(
                self.files.forget_device, device
            )

    async def async_forget_router(self, entry_id: str) -> None:
        """Delete everything about a removed router."""
        async with self._lock:
            self._coordinators.pop(entry_id, None)
            self._routers.pop(entry_id, None)
            for rows in self.counts.values():
                rows.pop(entry_id, None)
            await self.hass.async_add_executor_job(self.files.forget_router, entry_id)
            # What was deleted stays deleted; the numbers on disk follow.
            await async_save_or_later(self._store, self._dump(), "The log's position")

    async def async_clear(self) -> None:
        """Delete all rows and numbers; the switches stay."""
        async with self._lock:
            for router in self._routers.values():
                router.folder.close()
                router.unwritten = []
                router.received.clear()
            self.counts = {}
            self.since = time.time() if self.settings["enabled"] else None
            await self.hass.async_add_executor_job(self.files.clear)
            # What was deleted stays deleted; the numbers on disk follow.
            await async_save_or_later(self._store, self._dump(), "The log's position")


def _said(entry: Mapping[str, Any]) -> str:
    """A polled line in the form :meth:`RouterLog.receive` keeps."""
    msg = str(entry.get("msg", ""))
    if entry.get("source") == 0 and not msg.startswith("kernel: "):
        return f"kernel: {msg}"
    return msg


def _drop_old(received: deque[tuple[float, str, int | None]], oldest: float) -> None:
    while received and received[0][0] < oldest:
        received.popleft()


_MAC = re.compile(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")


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
