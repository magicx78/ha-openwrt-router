"""Log page: a packed day that is damaged, and one whose source will not go.

From the repository check of 2027-01-02 (points 2A and 2C), with invented rows,
all files below the folder of the test:

* Deleting one device rewrote a damaged archive from what could be read of it.
  Rows of other devices behind the damage were lost, or the device itself was
  still in there, and the answer was "complete" either way.
* When a day was packed but its source could not be removed, the next try
  packed it again: one row counted 1, 2, 3.
"""
# ruff: noqa: F811 - the fixture ``world`` is imported and then asked for by name

from __future__ import annotations

import gzip
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from llm_kit import E1
from test_log_durable_q9 import MAC2, NOW, came, post
from test_log_proven_delete_q9 import keeps, settings_page
from test_router_log_engine import (  # noqa: F401 - fixtures
    MAC,
    said,
    world,
)

from custom_components.openwrt_router import log_views
from custom_components.openwrt_router import router_log_store as files_mod
from custom_components.openwrt_router.router_log_model import DAY_MS, device_ref
from custom_components.openwrt_router.router_log_store import (
    LogFiles,
    NotDeleted,
    day_of,
)

A, B = "a" * 12, "b" * 12
OLD = NOW - DAY_MS
TODAY, DAY = day_of(NOW), day_of(OLD)
CUT = gzip.compress(b'{"i":99}\n')[:-5]
FLIPPED = bytearray(gzip.compress(b'{"i":98}\n'))
FLIPPED[-6] ^= 0xFF  # whole, but the checksum is wrong


def row(i: int, device: str | None = None, t: int = OLD, c: str = "m") -> dict:
    more = {"d": device} if device else {}
    return {"i": i, "t": t, "c": c, "p": "foo", "x": "same text", **more}


@pytest.fixture
def files(tmp_path) -> LogFiles:
    return LogFiles(tmp_path / "log")


def ids(files: LogFiles) -> list[int]:
    found = files.search(files.routers(), 0, NOW + 2 * DAY_MS).rows
    return sorted(r["i"] for _n, r in found)


def counts(files: LogFiles, day: str = DAY) -> tuple[int, int, int]:
    """Rows in the list, in the sums and for the limit of a day."""
    return (
        len(ids(files)),
        files.tally(files.routers(), 0, NOW + 2 * DAY_MS).rows,
        sum(files.count_rows(r, day) for r in files.routers()),
    )


def packed(files: LogFiles, *rows: dict, cls: str = "m") -> Path:
    """A finished day with one gzip section per row."""
    for one in rows:
        files.append("gw", [{**one, "c": cls}], TODAY)
        files.pack(TODAY)
    return files.base / "gw" / f"{DAY}.{cls}.jsonl.gz"


def sections(files: LogFiles) -> tuple[Path, bytes, bytes]:
    path = packed(files, row(1, A))
    first = path.read_bytes()
    packed(files, row(2, B))
    return path, first, path.read_bytes()[len(first) :]


DAMAGE = {
    "first": lambda a, b: CUT + a + b,
    "middle": lambda a, b: a + CUT + b,
    "end": lambda a, b: a + b + CUT,
    "last_cut": lambda a, b: a + b[:-5],
    "checksum": lambda a, b: a + bytes(FLIPPED) + b,
    "tail": lambda a, b: a + b + b"no gzip",
    "zeros": lambda a, b: a + b + bytes(512),
}


# --- a damaged archive is never rewritten -----------------------------------------------


@pytest.mark.parametrize("how", DAMAGE)
@pytest.mark.parametrize("device", [A, B, "c" * 12])
def test_a_damaged_archive_stays_as_it_is(files, how, device) -> None:
    path, a, b = sections(files)
    path.write_bytes(DAMAGE[how](a, b))
    before = path.read_bytes()
    with pytest.raises(NotDeleted) as err:
        files.forget_device(device)
    assert (err.value.left, err.value.gone) == (1, 0)
    assert path.read_bytes() == before
    assert [p.name for p in path.parent.iterdir()] == [path.name]


def test_whole_archives_are_rewritten(files) -> None:
    path, _a, b = sections(files)
    assert files.forget_device(A) == 1
    assert gzip.decompress(path.read_bytes()).strip() == gzip.decompress(b).strip()
    assert files.forget_device(A) == 0
    assert files.forget_device(B) == 1 and not path.exists()


def test_the_other_files_of_the_day_are_done(files) -> None:
    path, a, b = sections(files)
    path.write_bytes(CUT + a + b)
    other = packed(files, row(3, A), row(4, B), cls="w")
    files.append("ap", [row(5, A), row(6, B), row(7, A, NOW)], TODAY)
    with pytest.raises(NotDeleted) as err:
        files.forget_device(A)
    assert (err.value.left, err.value.gone) == (1, 3)
    assert path.read_bytes() == CUT + a + b
    assert A.encode() not in gzip.decompress(other.read_bytes())
    assert ids(files) == [4, 6]


@pytest.mark.parametrize("how", ["control", *DAMAGE])
async def test_the_page_does_not_confirm_it(world, how) -> None:
    await world.log.async_set({"enabled": True, "presence": True})
    world.log.observe(E1, said(came(MAC), came(MAC2), first=1))
    await world.log.async_flush()
    path = next(world.log.files.base.rglob("*.jsonl"))
    lines = path.read_bytes().strip().split(b"\n")
    a, b = (gzip.compress(line + b"\n") for line in lines)
    refs = [device_ref(mac, world.log.key).encode() for mac in (MAC, MAC2)]
    assert refs[0] in lines[0] and refs[1] in lines[1]
    archive = path.with_name(path.name + ".gz")
    blob = a + b if how == "control" else DAMAGE[how](a, b)
    archive.write_bytes(blob)
    path.unlink()
    status, body = await post(world, log_views.LogDeleteView, {"mac": MAC})
    if how == "control":
        assert (status, body["complete"], body["deleted"]) == (200, True, 1)
        assert gzip.decompress(archive.read_bytes()).strip() == lines[1]
        return
    assert (status, body["code"], body["complete"]) == (507, "files_left", False)
    assert body["deleted"] == 0 and archive.read_bytes() == blob
    assert (await settings_page(world))["problems"] == ["not_deleted"]
    # the way out that is left: everything
    status, body = await post(world, log_views.LogDeleteView, {"all": True})
    assert (status, body["problems"]) == (200, []) and not archive.exists()


# --- nothing is put behind a damage, where nobody would find it ---------------------------


@pytest.mark.parametrize("how", DAMAGE)
def test_late_rows_do_not_vanish_behind_a_damage(files, how) -> None:
    path, a, b = sections(files)
    path.write_bytes(DAMAGE[how](a, b))
    before, seen = path.read_bytes(), ids(files)
    files.append("gw", [row(3)], TODAY)
    for _ in range(2):
        files.pack(TODAY)
        assert ids(files) == sorted([*seen, 3])
    assert path.read_bytes() == before
    # both go with their time
    files.expire(NOW + 100 * DAY_MS)
    assert files.routers() == []


# --- packed, but the source will not go ----------------------------------------------------


@pytest.mark.parametrize("failures", [0, 1, 2, 5])
def test_a_row_counts_once_however_often_it_is_packed(files, failures) -> None:
    files.append("gw", [row(1)], DAY)
    path = files.base / "gw" / f"{DAY}.m.jsonl"
    with keeps(path.name):
        for _ in range(failures):
            with pytest.raises(PermissionError):
                files.pack(TODAY)
            assert path.exists() and counts(files) == (1, 1, 1)
    files.pack(TODAY)
    assert not path.exists() and counts(files) == (1, 1, 1)
    archive = path.with_name(path.name + ".gz")
    assert gzip.decompress(archive.read_bytes()).count(b"same text") == 1


def test_new_rows_with_the_same_text_stay(files) -> None:
    files.append("gw", [row(1), row(2)], DAY)
    name = f"{DAY}.m.jsonl"
    with keeps(name), pytest.raises(PermissionError):
        files.pack(TODAY)
    files.append("gw", [row(3)], TODAY)  # late: goes to the archive
    files.append("gw", [row(4)], DAY)  # the clock went back: to the source
    assert ids(files) == [1, 2, 3, 4] and counts(files) == (4, 4, 4)
    with keeps(name), pytest.raises(PermissionError):
        files.pack(TODAY)
    assert counts(files) == (4, 4, 4)
    files.pack(TODAY)
    assert ids(files) == [1, 2, 3, 4] and counts(files) == (4, 4, 4)


def test_the_same_row_at_two_routers_is_two_rows(files) -> None:
    for router in ("gw", "ap"):
        files.append(router, [row(1)], DAY)
    assert counts(files) == (2, 2, 2)
    files.pack(TODAY)
    assert counts(files) == (2, 2, 2)


def test_an_end_between_archive_and_source(files) -> None:
    """The process is gone right after the archive was put in place."""

    class End(BaseException):
        pass

    files.append("gw", [row(1)], DAY)
    with patch.object(os, "unlink", side_effect=End), pytest.raises(End):
        files.pack(TODAY)
    again = LogFiles(files.base)
    assert counts(again) == (1, 1, 1)
    again.pack(TODAY)
    assert counts(again) == (1, 1, 1)
    assert [p.suffix for p in (files.base / "gw").iterdir()] == [".gz"]


def test_an_archive_with_rows_from_earlier_tries_counts_them_once(files) -> None:
    """What 1.87.0 left behind."""
    path = packed(files, row(1))
    path.write_bytes(path.read_bytes() * 3)
    assert counts(files) == (1, 1, 1)


def test_one_file_that_refuses_does_not_stop_the_others(files) -> None:
    for router in ("ap", "gw"):
        files.append(router, [row(1)], DAY)
    real = files_mod._replace

    def refuse(path: Path, blob: bytes) -> None:
        if path.parent.name == "ap":
            raise OSError(28, "full")
        real(path, blob)

    with patch.object(files_mod, "_replace", refuse), pytest.raises(OSError):
        files.pack(TODAY)
    assert [p.suffix for p in (files.base / "gw").iterdir()] == [".gz"]
    assert [p.suffix for p in (files.base / "ap").iterdir()] == [".jsonl"]


def test_deleting_a_device_while_archive_and_source_are_there(files) -> None:
    files.append("gw", [row(1, A), row(2, B)], DAY)
    name = f"{DAY}.m.jsonl"
    with keeps(name), pytest.raises(PermissionError):
        files.pack(TODAY)
    with keeps(name), pytest.raises(NotDeleted) as err:
        files.forget_device(A)
    assert err.value.left == 1
    assert ids(files) == [1, 2], "the source still has it, and the answer said so"
    assert files.forget_device(A) == 1
    files.pack(TODAY)
    assert ids(files) == [2] and counts(files) == (1, 1, 1)


async def test_the_sums_of_the_page_stay(world) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said("foo: stays", "bar: too", first=1))
    await world.log.async_flush()
    path = next(world.log.files.base.rglob("*.jsonl"))

    async def seen() -> tuple[int, int]:
        window = (NOW - DAY_MS, NOW + DAY_MS)
        found = await world.log.async_search(*window)
        return len(found.rows), (await world.log.async_tally(*window)).rows

    assert await seen() == (2, 2)
    with keeps(path.name):
        for _ in range(2):
            world.log._tidy(day_of(NOW + DAY_MS), NOW)
            assert await seen() == (2, 2)
    world.log._tidy(day_of(NOW + DAY_MS), NOW)
    assert not path.exists() and await seen() == (2, 2)
