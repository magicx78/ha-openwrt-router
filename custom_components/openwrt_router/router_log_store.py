"""Files of the log page: one per router, day and retention class.

``<base>/<router>/<YYYY-MM-DD>.<class>.jsonl``, one JSON row per line, days
in UTC, readable by the owner only. A finished day is packed (``.gz``; late
rows are added as a further gzip member, which every reader takes as one
file). Retention is deleting a file. A line cut off by a crash is skipped.

Of a damaged packed file the readers show what comes before the damage and name
its day, as with a file that cannot be opened. It is never rewritten or added
to: nobody knows what else is in it. A packed file without a single byte is
damaged, too: even one without rows has the frame of gzip.

A line that does not read as a row of its file costs only itself, and the
answer names its day (``damaged``). A file whose name holds no day of the
calendar is not ours: nothing here reads, packs or expires it. It counts as
used space, and deleting a device or everything covers it.

A day can lie there packed and unpacked at once, when its source could not be
removed. The same line (its ``i`` is counted up per router) is one row then.

``<base>/<router>/position.json`` says how far the router's log was read when
the rows were written. It is replaced in the same step as the rows are added,
so the two cannot drift apart when the settings store loses a write: a
position behind the rows would read the router's lines a second time.

Everything here blocks: only call it in the executor, one call at a time
(:class:`LogFiles` holds a lock; the engine and the readers share one).
"""

from __future__ import annotations

import gzip
import json
import logging
import os
import re
import shutil
import stat
import threading
import time
import zlib
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from homeassistant.util.json import json_loads

from .router_log_model import (
    CLASS_DEVICE,
    CLASS_NOTE,
    CLASS_PRESENCE,
    CLASS_WARN,
    DAY_MS,
    RETENTION_DAYS,
    Row,
    valid_row,
)

_LOGGER = logging.getLogger(__name__)

MAX_BYTES: Final = 50 * 1024 * 1024
# What goes first when space runs out; warnings last.
_EVICT: Final = (CLASS_PRESENCE, CLASS_NOTE, CLASS_DEVICE, CLASS_WARN)
_FILE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})\.([wmdc])\.jsonl(\.gz)?")
_ROUTER_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_PLAIN: Final = ".jsonl"
_PACKED: Final = ".jsonl.gz"
_CHUNK: Final = 1 << 16
_POSITION: Final = "position.json"
_POSITION_MAX: Final = 256 * 1024


class PartWritten(OSError):
    """The disk refused in the middle; ``done`` are the ``i`` of the rows on disk."""

    def __init__(self, done: set[int]) -> None:
        super().__init__("log rows written in part")
        self.done = done


class Damaged(OSError):
    """A packed file that cannot be read to its end."""


class NotDeleted(OSError):
    """Something that had to go is still there; ``gone`` rows did go."""

    def __init__(self, left: int, gone: int = 0) -> None:
        super().__init__("log files left")
        self.left = left
        self.gone = gone


type Test = Callable[[str, Row], bool]


def day_of(ts: int) -> str:
    """The UTC day of a time in milliseconds."""
    return datetime.fromtimestamp(ts / 1000, UTC).date().isoformat()


def day_start(day: str) -> int:
    """Its first millisecond."""
    return int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp() * 1000)


def _is_day(text: str) -> bool:
    """The pattern of a name fits 2026-02-31, too."""
    try:
        return datetime.fromisoformat(text).date().isoformat() == text
    except ValueError:
        return False


@dataclass(slots=True)
class Found:
    """Rows of a search, newest first; complete from ``edge`` on."""

    rows: list[tuple[str, Row]] = field(default_factory=list)
    # None: everything in the window was read.
    edge: int | None = None
    # UTC days of which something could not be read.
    damaged: set[str] = field(default_factory=set)


@dataclass(slots=True)
class Tally:
    """Sums over a window."""

    rows: int = 0
    by: Counter[tuple[str, str, int, str]] = field(default_factory=Counter)
    # The time was up: older days were not looked at.
    cut: bool = False
    # UTC days of which something could not be read: the sums are too small.
    damaged: set[str] = field(default_factory=set)

    @property
    def complete(self) -> bool:
        """Is everything of the window in the sums?"""
        return not self.cut and not self.damaged


class LogFiles:
    """All files below one folder."""

    def __init__(self, base: Path) -> None:
        self.base = base
        self._lock = threading.RLock()

    # --- names -------------------------------------------------------------------

    def _folder(self, router: str) -> Path:
        if not _ROUTER_RE.fullmatch(router):
            raise ValueError("router")
        return self.base / router

    def routers(self) -> list[str]:
        """Every router that has a folder."""
        if not self.base.is_dir():
            return []
        return sorted(
            p.name
            for p in self.base.iterdir()
            if p.is_dir() and not p.is_symlink() and _ROUTER_RE.fullmatch(p.name)
        )

    def folders(self) -> list[str]:
        """Like :meth:`routers`, but raises OSError when nobody can look."""
        try:
            names = os.listdir(self.base)
        except FileNotFoundError:
            return []
        return sorted(
            name
            for name in names
            if _ROUTER_RE.fullmatch(name)
            and stat.S_ISDIR(os.lstat(self.base / name).st_mode)
        )

    def _files(self, router: str) -> Iterator[tuple[str, str, Path]]:
        folder = self._folder(router)
        if not folder.is_dir():
            return
        for path in folder.iterdir():
            match = _FILE_RE.fullmatch(path.name)
            if (
                match
                and _is_day(match.group(1))
                and path.is_file()
                and not path.is_symlink()
            ):
                yield match.group(1), match.group(2), path

    def _to_read(self, router: str) -> Iterator[tuple[str, str, Path]]:
        """Like :meth:`_files`, with those nobody may look at.

        Left out silently they would look like a day without messages; reading
        them says which day it is. OSError when the folder cannot be listed.
        """
        folder = self._folder(router)
        try:
            names = os.listdir(folder)
        except FileNotFoundError:
            return
        for name in names:
            match = _FILE_RE.fullmatch(name)
            if not match or not _is_day(match.group(1)):
                continue
            path = folder / name
            try:
                if not stat.S_ISREG(os.lstat(path).st_mode):
                    continue
            except OSError:
                pass
            yield match.group(1), match.group(2), path

    def _undated(self, router: str) -> Iterator[Path]:
        """Files like ours whose name holds no day."""
        for path in self._folder(router).iterdir():
            match = _FILE_RE.fullmatch(path.name)
            if match and not _is_day(match.group(1)) and not path.is_symlink():
                yield path

    # --- writing -----------------------------------------------------------------

    def append(
        self,
        router: str,
        rows: Iterable[Row],
        today: str,
        position: dict[str, object] | None = None,
    ) -> None:
        """Add rows and say how far the router was read for them.

        Raises OSError when the disk refuses before anything was added, and
        :class:`PartWritten` when some rows got through; a file is never left
        with half of what was meant for it. ``position`` only replaces the old
        one once every row is on disk.
        """
        parts: dict[tuple[str, str], list[bytes]] = {}
        ids: dict[tuple[str, str], list[int]] = {}
        for row in rows:
            data = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
            part = (day_of(row["t"]), row["c"])
            parts.setdefault(part, []).append(data.encode())
            ids.setdefault(part, []).append(row["i"])
        if not parts:
            return
        with self._lock:
            folder = self._folder(router)
            self.base.mkdir(mode=0o700, parents=True, exist_ok=True)
            folder.mkdir(mode=0o700, exist_ok=True)
            mark = folder / _POSITION
            temp = mark.with_name(mark.name + ".tmp")
            done: set[int] = set()
            try:
                if position is not None:
                    # First, while nothing is added yet: the last step is then
                    # only a rename, which needs no room.
                    _write(temp, json.dumps(position, separators=(",", ":")).encode())
                for part, lines in parts.items():
                    day, cls = part
                    # The newline comes first, too: a line cut off by a crash
                    # must not swallow the next one.
                    blob = b"\n" + b"\n".join(lines) + b"\n"
                    packed = folder / f"{day}.{cls}{_PACKED}"
                    if day < today and packed.exists() and _sound(packed):
                        _add(packed, gzip.compress(blob, 6))
                    else:
                        _add(folder / f"{day}.{cls}{_PLAIN}", blob)
                    done.update(ids[part])
                if position is not None:
                    os.replace(temp, mark)
            except OSError as err:
                temp.unlink(missing_ok=True)
                if done:
                    raise PartWritten(done) from err
                raise

    def positions(self) -> dict[str, dict[str, object]]:
        """What every router's ``position.json`` says; a broken one says nothing."""
        found: dict[str, dict[str, object]] = {}
        with self._lock:
            for router in self.routers():
                path = self._folder(router) / _POSITION
                try:
                    if path.is_symlink() or path.stat().st_size > _POSITION_MAX:
                        continue
                    raw = json_loads(path.read_bytes())
                except (OSError, ValueError):
                    continue
                if isinstance(raw, dict):
                    found[router] = raw
        return found

    def count_rows(self, router: str, day: str) -> int:
        """The rows of one router and day, every class (one day is read)."""
        seen: set[bytes] = set()
        with self._lock:
            return sum(
                1
                for file_day, cls, path in self._files(router)
                if file_day == day
                for _row in _rows(path, seen, day, cls, set())
            )

    def pack(self, today: str) -> None:
        """Pack finished days.

        Goes on after a file that refuses, and raises its error at the end.
        """
        failed: OSError | None = None
        with self._lock:
            for router in self.routers():
                for day, _cls, path in list(self._files(router)):
                    if day >= today or path.suffix == ".gz":
                        continue
                    try:
                        _pack(path)
                    except Damaged:
                        # Nobody would find the rows behind the damage: they
                        # stay unpacked, and go with their time.
                        continue
                    except OSError as err:
                        failed = failed or err
        if failed is not None:
            raise failed

    def expire(self, now: int, limit: int = MAX_BYTES) -> int:
        """Delete what is too old, then the oldest until it fits; files deleted."""
        gone = 0
        with self._lock:
            sizes: dict[str, int] = {}
            left: list[tuple[int, str, str, int, Path]] = []
            for router in self.routers():
                # Left half written by a crash: nobody reads it, so nothing
                # else would count or delete it.
                for temp in self._folder(router).glob("*.tmp"):
                    temp.unlink(missing_ok=True)
                for day, cls, path in list(self._files(router)):
                    if day_start(day) < now - (RETENTION_DAYS[cls] + 1) * DAY_MS:
                        path.unlink(missing_ok=True)
                        gone += 1
                        continue
                    size = path.stat().st_size
                    sizes[router] = sizes.get(router, 0) + size
                    left.append((_EVICT.index(cls), day, router, size, path))
                if router not in sizes:
                    # No row is left that it could belong to.
                    (self._folder(router) / _POSITION).unlink(missing_ok=True)
            total = sum(sizes.values())
            if total > limit:
                share = limit / max(1, len(sizes))
                left.sort(key=lambda f: f[:3])
                # First the routers above their share, then whoever is left.
                for only_big in (True, False):
                    for _rank, _day, router, size, path in left:
                        if total <= limit:
                            break
                        if only_big and sizes[router] <= share:
                            continue
                        if not path.exists():
                            continue
                        path.unlink()
                        gone += 1
                        total -= size
                        sizes[router] -= size
            for router in self.routers():
                _drop_empty(self._folder(router))
        return gone

    def forget_device(self, device: str) -> int:
        """Rewrite every file that names a device; rows deleted.

        Goes on after a file that refuses, and raises :class:`NotDeleted` at
        the end: a file that cannot be read or rewritten may name the device.
        A damaged one counts as such and stays as it is, byte for byte.
        """
        gone = left = 0
        needle = f'"d":"{device}"'.encode()
        with self._lock:
            try:
                routers = self.folders()
            except OSError as err:
                raise NotDeleted(1) from err
            for router in routers:
                folder = self._folder(router)
                try:
                    names = os.listdir(folder)
                except OSError:
                    left += 1
                    continue
                lines: set[bytes] = set()
                for name in names:
                    path = folder / name
                    if not _FILE_RE.fullmatch(name) or path.is_symlink():
                        continue
                    try:
                        lines |= _without(path, needle)
                    except OSError:
                        left += 1
                gone += len(lines)
        if left:
            raise NotDeleted(left, gone)
        return gone

    def forget_router(self, router: str) -> None:
        """Delete one router's folder, or raise :class:`NotDeleted`."""
        with self._lock:
            _wipe(self._folder(router))

    def clear(self) -> None:
        """Delete everything, or as much as goes and raise :class:`NotDeleted`."""
        with self._lock:
            _wipe(self.base)

    # --- reading -------------------------------------------------------------------

    def usage(self) -> tuple[int, str | None]:
        """Bytes and the oldest day; OSError when nobody can look.

        Bytes without a day: only files whose name does not say which.
        """
        size, oldest = 0, None
        with self._lock:
            for router in self.folders():
                for day, _cls, path in self._files(router):
                    size += path.stat().st_size
                    oldest = day if oldest is None else min(oldest, day)
                for path in self._undated(router):
                    size += path.stat().st_size
                for temp in self._folder(router).glob("*.tmp"):
                    size += temp.stat().st_size
        return size, oldest

    def _days(
        self, routers: Iterable[str], classes: Iterable[str], since: int, until: int
    ) -> list[tuple[str, list[tuple[str, str, Path]]]]:
        wanted = set(classes)
        first, last = day_of(since), day_of(max(since, until - 1))
        days: dict[str, list[tuple[str, str, Path]]] = {}
        for router in routers:
            for day, cls, path in self._to_read(router):
                if cls in wanted and first <= day <= last:
                    days.setdefault(day, []).append((router, cls, path))
        return sorted(days.items(), reverse=True)

    def search(
        self,
        routers: Iterable[str],
        since: int,
        until: int,
        *,
        classes: Iterable[str] = tuple(RETENTION_DAYS),
        test: Test | None = None,
        limit: int = 1000,
        budget: float = 1.2,
    ) -> Found:
        """Rows in ``[since, until)``, newest day first, until it is enough.

        Stops after ``limit`` rows or ``budget`` seconds (one day is always
        read whole); ``edge`` then says from where on the answer is complete.
        """
        started = time.monotonic()
        out = Found()
        with self._lock:
            days = self._days(routers, classes, since, until)
            for index, (day, files) in enumerate(days):
                seen: dict[str, set[bytes]] = {name: set() for name, _c, _p in files}
                found = [
                    (router, row)
                    for router, cls, path in files
                    for row in _rows(path, seen[router], day, cls, out.damaged)
                    if since <= row["t"] < until and (test is None or test(router, row))
                ]
                found.sort(key=lambda r: (-r[1]["t"], -r[1]["i"]))
                out.rows += found
                if len(out.rows) > limit:
                    # A millisecond stays together; the reader goes on below it.
                    edge = out.rows[limit - 1][1]["t"]
                    out.rows = [r for r in out.rows if r[1]["t"] >= edge]
                    out.edge = edge
                    return out
                more = index + 1 < len(days)
                if more and time.monotonic() - started > budget:
                    # below this day, which was read whole
                    out.edge = max(since, day_start(day) - 1)
                    return out
        return out

    def tally(
        self,
        routers: Iterable[str],
        since: int,
        until: int,
        *,
        waiting: Iterable[tuple[str, Row]] = (),
        budget: float = 1.5,
    ) -> Tally:
        """Messages per router, class, severity and code (or program).

        ``waiting`` are rows that were not written when the caller looked.
        One that is in a file by now counts once, as the file has it.
        """
        started = time.monotonic()
        out = Tally()
        still = {same_row(router, row): (router, row) for router, row in waiting}
        with self._lock:
            days = self._days(routers, tuple(RETENTION_DAYS), since, until)
            for index, (day, files) in enumerate(days):
                seen: dict[str, set[bytes]] = {name: set() for name, _c, _p in files}
                for router, cls, path in files:
                    for row in _rows(path, seen[router], day, cls, out.damaged):
                        if since <= row["t"] < until:
                            add_to(out, router, row)
                            if still:
                                still.pop(same_row(router, row), None)
                if index + 1 < len(days) and time.monotonic() - started > budget:
                    out.cut = True
                    break
        for router, row in still.values():
            add_to(out, router, row)
        return out


def same_row(router: str, row: Row) -> tuple[Any, ...]:
    """What a row keeps from memory to file; its number and times may grow."""
    return (router, row["i"], day_of(row["t"]), *(row.get(k) for k in "cpkx"))


def add_to(tally: Tally, router: str, row: Row) -> None:
    """Count one row."""
    tally.rows += 1
    name = row.get("k") or f"program:{row['p'] or 'other'}"
    tally.by[(router, row["c"], row.get("s", 0), name)] += row.get("n", 1)


# --- files ------------------------------------------------------------------------


def _private(path: str, flags: int) -> int:
    return os.open(path, flags, 0o600)


def _add(path: Path, blob: bytes) -> None:
    """Append all of ``blob`` or nothing, and have it on the disk."""
    with open(path, "ab", buffering=0, opener=_private) as file:
        size = os.fstat(file.fileno()).st_size
        try:
            view = memoryview(blob)
            while view:
                view = view[file.write(view) :]
            os.fsync(file.fileno())
        except OSError:
            # Whole lines of a half written part would come twice with the
            # next try. Cutting needs no room.
            try:
                os.ftruncate(file.fileno(), size)
            except OSError:
                _LOGGER.debug("A log file kept a part that was refused")
            raise


def _write(path: Path, blob: bytes) -> None:
    with open(path, "wb", opener=_private) as file:
        file.write(blob)
        file.flush()
        os.fsync(file.fileno())


def _replace(path: Path, blob: bytes) -> None:
    temp = path.with_name(path.name + ".tmp")
    try:
        with open(temp, "wb", opener=_private) as file:
            file.write(blob)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _pack(path: Path) -> None:
    """Move a day into its packed file; what is in there already stays once."""
    target = path.with_name(path.name + ".gz")
    blob, old = path.read_bytes(), b""
    if target.exists():
        # The source of an earlier try that could not be removed, perhaps with
        # rows that came later.
        have = set(_read_whole(target).split(b"\n"))
        blob = b"\n".join(line for line in blob.split(b"\n") if line not in have)
        old = target.read_bytes()
    if blob.strip():
        _replace(target, old + gzip.compress(b"\n" + blob + b"\n", 6))
    path.unlink()


def _without(path: Path, needle: bytes) -> set[bytes]:
    """Take the lines with ``needle`` out of a file; which ones."""
    if not path.stat().st_size:
        return set()  # damaged when packed, but it names nobody
    blob = _read_whole(path)
    if needle not in blob:
        return set()
    lines = blob.split(b"\n")
    data = b"\n".join(line for line in lines if needle not in line)
    if data.strip():
        packed = path.suffix == ".gz"
        _replace(path, gzip.compress(data, 6) if packed else data)
    else:
        path.unlink()
    return {line for line in lines if needle in line}


def _wipe(folder: Path) -> None:
    """Delete a folder with all that can go; only an empty look proves it."""
    shutil.rmtree(folder, onexc=lambda *_: None)
    if left := _left_below(folder):
        raise NotDeleted(left)


def _left_below(path: Path) -> int:
    """Files at or below ``path``; what nobody can look into counts as one."""
    try:
        if not stat.S_ISDIR(os.lstat(path).st_mode):
            return 1
        return sum(_left_below(path / name) for name in os.listdir(path))
    except FileNotFoundError:
        return 0
    except OSError:
        return 1


def _drop_empty(folder: Path) -> None:
    try:
        folder.rmdir()
    except OSError:
        return


def _unpack(data: bytes) -> tuple[bytes, bool]:
    """Every gzip member up to the first damage; whether there was none."""
    if not data:
        return b"", False
    out = bytearray()
    try:
        while data:
            member = zlib.decompressobj(zlib.MAX_WBITS | 16)
            for start in range(0, len(data), _CHUNK):
                out += member.decompress(data[start : start + _CHUNK])
                if member.eof:
                    data = member.unused_data + data[start + _CHUNK :]
                    break
            else:
                return bytes(out), False
    except zlib.error:
        return bytes(out), False
    return bytes(out), True


def _read(path: Path) -> tuple[bytes, bool]:
    """What can be read of a file, and whether that is all.

    Only to show them: who writes back what was read uses :func:`_read_whole`.
    """
    data = path.read_bytes()
    return _unpack(data) if path.suffix == ".gz" else (data, True)


def _read_whole(path: Path) -> bytes:
    """All rows of a file, or :class:`Damaged`."""
    data = path.read_bytes()
    if path.suffix != ".gz":
        return data
    blob, whole = _unpack(data)
    if not whole:
        raise Damaged("packed log file damaged")
    return blob


def _sound(path: Path) -> bool:
    """Would rows added to this packed file be found again?"""
    try:
        _read_whole(path)
    except OSError:
        return False
    return True


def _rows(
    path: Path, seen: set[bytes], day: str, cls: str, damaged: set[str]
) -> Iterator[Row]:
    """The rows of a file that are not in ``seen`` yet (the lines of one router).

    Adds ``day`` to ``damaged`` when the file cannot be read to its end, or a
    line is no row that belongs there.
    """
    start = day_start(day)
    try:
        blob, whole = _read(path)
    except OSError as err:
        _LOGGER.debug("A log file is not readable (%s)", type(err).__name__)
        blob, whole = b"", False
    if not whole:
        damaged.add(day)
    for line in blob.split(b"\n"):
        if not line or line in seen:
            continue
        seen.add(line)
        try:
            row: Any = json_loads(line)
        except ValueError:
            row = None
        if valid_row(row) and row["c"] == cls and start <= row["t"] < start + DAY_MS:
            yield row
        else:
            damaged.add(day)
