"""Log page: a packed day that is damaged, and one whose source will not go.

From the repository check of 2027-01-02 (points 2A and 2C), with invented rows,
all files below the folder of the test:

* Deleting one device rewrote a damaged archive from what could be read of it.
  Rows of other devices behind the damage were lost, or the device itself was
  still in there, and the answer was "complete" either way.
* When a day was packed but its source could not be removed, the next try
  packed it again: one row counted 1, 2, 3.

From the review of 1.87.1 (finding C): the list and the sums left a damaged day
out and called themselves complete.
"""
# ruff: noqa: F811 - the fixture ``world`` is imported and then asked for by name

from __future__ import annotations

import gzip
import json
import os
from functools import partial
from pathlib import Path
from unittest.mock import patch

import pytest
from llm_kit import E1
from test_log_durable_q9 import MAC2, NOW, came, post
from test_log_proven_delete_q9 import keeps, settings_page
from test_router_log_engine import (  # noqa: F401 - fixtures
    MAC,
    ask,
    said,
    world,
)

from custom_components.openwrt_router import llm_log, log_views
from custom_components.openwrt_router import router_log_store as files_mod
from custom_components.openwrt_router.router_log_model import DAY_MS, device_ref
from custom_components.openwrt_router.router_log_store import (
    LogFiles,
    NotDeleted,
    day_of,
    day_start,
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


# --- the list and the sums say what is missing (review of 1.87.1, finding C) ---------------

EMPTY = gzip.compress(b"")
HURT = {
    "cut": lambda blob: blob[:-5],
    "second_section": lambda blob: blob + CUT,
    "no_gzip": lambda _blob: b"no gzip",
    "no_bytes": lambda _blob: b"",
    "zeros": lambda _blob: bytes(64),
}


def looks(files: LogFiles, routers=None, **more) -> tuple[list[int], set[str], int]:
    """What the list and the sums say; both name the same days."""
    names = routers or files.routers()
    found = files.search(names, 0, NOW + DAY_MS, **more)
    sums = files.tally(names, 0, NOW + DAY_MS)
    assert found.damaged == sums.damaged and found.edge is None
    assert not sums.cut and sums.complete is not bool(sums.damaged)
    return sorted(r["i"] for _n, r in found.rows), found.damaged, sums.rows


def two_days(files: LogFiles) -> Path:
    path = packed(files, row(1))
    files.append("gw", [row(2, t=NOW)], TODAY)
    return path


@pytest.mark.parametrize("how", HURT)
def test_a_damaged_day_is_named(files, how) -> None:
    path = two_days(files)
    assert looks(files) == ([1, 2], set(), 2)
    blob = HURT[how](path.read_bytes())
    path.write_bytes(blob)
    # before a cut checksum and before a second section everything was there
    left = [1, 2] if how in ("cut", "second_section") else [2]
    assert looks(files) == (left, {DAY}, len(left))
    # of another router, of another class and of another time nothing is said
    files.append("ap", [row(3, t=NOW)], TODAY)
    assert looks(files, ["ap"]) == ([3], set(), 1)
    assert files.search(["gw"], 0, NOW + 1, classes=("w",)).damaged == set()
    day = (day_start(TODAY), NOW + 1)
    assert files.search(["gw"], *day).damaged == set()
    assert files.tally(["gw"], *day).complete
    # a filter that leaves nothing still says it
    assert files.search(["gw"], 0, NOW + 1, test=lambda *_: False).damaged == {DAY}
    # looking, late rows, tidying and deleting a device leave the file alone
    files.append("gw", [row(4)], TODAY)
    files.pack(TODAY)
    files.expire(NOW)
    try:
        files.forget_device(A)
    except NotDeleted as err:
        assert (err.left, err.gone) == (1, 0) and how != "no_bytes"
    else:
        assert how == "no_bytes", "only a file without a byte names nobody for sure"
    assert path.read_bytes() == blob
    assert looks(files, ["gw"]) == (sorted([*left, 4]), {DAY}, len(left) + 1)
    # it ends with the file
    files.expire(NOW + 32 * DAY_MS)
    assert files.search(["gw"], 0, NOW + DAY_MS).damaged == set()
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(blob)
    files.clear()
    assert files.routers() == []


def test_a_packed_day_without_rows_is_sound(files) -> None:
    path = two_days(files)
    path.write_bytes(EMPTY)
    assert looks(files) == ([2], set(), 1)
    files.append("gw", [row(3)], TODAY)  # late: may be added
    assert path.read_bytes().startswith(EMPTY)
    assert looks(files) == ([2, 3], set(), 2)


def test_an_unpacked_day_without_bytes_is_sound(files) -> None:
    """What is left when the disk refused the first rows of a day."""
    two_days(files)
    (files.base / "gw" / f"{TODAY}.w.jsonl").write_bytes(b"")
    assert looks(files) == ([1, 2], set(), 2)


@pytest.mark.parametrize("step", ["read_bytes", "lstat"])
def test_a_file_that_cannot_be_read_is_named(files, step) -> None:
    path = two_days(files)
    place = Path if step == "read_bytes" else os
    real = getattr(place, step)

    def refuse(what, *args, **more):
        if os.fspath(what) == os.fspath(path):
            raise PermissionError(13, "no")
        return real(what, *args, **more)

    with patch.object(place, step, refuse):
        found = files.search(["gw"], 0, NOW + 1)
        sums = files.tally(["gw"], 0, NOW + 1)
    # without the right to look at it, it may still be readable
    if step == "read_bytes":
        assert [r["i"] for _n, r in found.rows] == [2] and sums.rows == 1
        assert found.damaged == sums.damaged == {DAY} and not sums.complete
    else:
        assert [r["i"] for _n, r in found.rows] == [2, 1] and sums.complete
    assert looks(files) == ([1, 2], set(), 2)


def test_the_same_rows_packed_and_not_with_a_damage(files) -> None:
    files.append("gw", [row(1), row(2)], DAY)
    path = files.base / "gw" / f"{DAY}.m.jsonl"
    with keeps(path.name), pytest.raises(PermissionError):
        files.pack(TODAY)
    archive = path.with_name(path.name + ".gz")
    archive.write_bytes(archive.read_bytes() + CUT)
    assert looks(files) == ([1, 2], {DAY}, 2)


def test_time_page_and_damage_are_three_things(files) -> None:
    """Every page gets further, also over damaged days; each is named once read."""
    days = [day_of(NOW - n * DAY_MS) for n in range(5)]
    for n in range(5):
        files.append("gw", [row(n, t=NOW - n * DAY_MS)], TODAY)
    files.pack(TODAY)
    for n in (2, 4):
        (files.base / "gw" / f"{days[n]}.m.jsonl.gz").write_bytes(b"")
    until, seen, named, pages = NOW + 1, [], [], 0
    while pages < 9:
        got = files.search(["gw"], 0, until, budget=-1)
        pages += 1
        seen += [r["i"] for _n, r in got.rows]
        named.append(got.damaged)
        if got.edge is None:
            break
        assert got.edge + 1 < until
        until = got.edge + 1
    assert (seen, pages) == ([0, 1, 3], 5)
    assert named == [set(), set(), {days[2]}, set(), {days[4]}]
    sums = files.tally(["gw"], 0, NOW + 1, budget=-1)
    assert (sums.cut, sums.damaged, sums.complete) == (True, set(), False)
    sums = files.tally(["gw"], 0, NOW + 1)
    assert (sums.cut, sums.damaged) == (False, {days[2], days[4]})
    got = files.search(["gw"], 0, NOW + 1, limit=1)
    assert (got.edge, got.damaged) == (NOW, set())


# --- up to the page and the AI ---------------------------------------------------------------


async def hurt_world(world, blob: bytes | None = b"") -> Path:
    """Gateway with a message of today and a packed one of the day before."""
    await world.log.async_set({"enabled": True, "assistant": True})
    world.log.observe(E1, said("foo: new", first=1))
    await world.log.async_flush()
    day = NOW - 2 * DAY_MS
    world.log.files.append(E1, [{**row(77, t=day), "x": "secret words"}], day_of(day))
    world.log.files.pack(day_of(NOW - DAY_MS))
    path = next(world.log.files.base.rglob("*.gz"))
    if blob is not None:
        path.write_bytes(blob)
    return path


def state_of(body: dict, source: str) -> dict:
    return next(s for s in body["sources"] if s["id"] == source)


WEEK = {"from": str(NOW // 1000 - 7 * 86400), "until": str(NOW // 1000 + 1)}


async def test_the_page_names_the_day(world) -> None:
    await hurt_world(world)
    day = day_of(NOW - 2 * DAY_MS)
    body = await world.page(**WEEK, source="router_log,integration_log")
    assert len(body["marks"]) == 1 and body["status"] == "partial"
    assert state_of(body, "router_log")["damaged_days"] == [day]
    assert "damaged_days" not in state_of(body, "integration_log")
    # not a matter of another page
    assert (body["truncated"], body["next_cursor"]) == (False, None)
    # a day without the damage, and a filter without a hit
    body = await world.page(source="router_log")
    assert body["status"] == "ok"
    assert "damaged_days" not in state_of(body, "router_log")
    body = await world.page(**WEEK, source="router_log", q="nowhere")
    assert body["marks"] == [] and state_of(body, "router_log")["state"] == "ok"
    assert state_of(body, "router_log")["damaged_days"] == [day]
    # "switched off" is no answer either while something may be there
    await world.log.async_set({"enabled": False})
    body = await world.page(**WEEK, source="router_log", q="nowhere")
    assert state_of(body, "router_log")["state"] == "ok"


async def test_a_sound_week_is_complete(world) -> None:
    await hurt_world(world, None)
    body = await world.page(**WEEK, source="router_log")
    assert (len(body["marks"]), body["status"]) == (2, "ok")
    assert "damaged_days" not in state_of(body, "router_log")


async def test_a_folder_nobody_can_list_is_not_empty(world) -> None:
    await hurt_world(world, None)
    real = os.listdir

    def refuse(path):
        if os.fspath(path).endswith(E1):
            raise PermissionError(13, "no")
        return real(path)

    with patch.object(os, "listdir", refuse):
        body = await world.page(**WEEK, source="router_log")
        assert state_of(body, "router_log")["state"] == "unreadable"
        answer, error = await ask(world, "log_summary", {"hours": 168})
        assert error is True and "items" not in answer


@pytest.mark.parametrize("tools", [llm_log.TEXT_TOOLS, llm_log.CODE_TOOLS])
async def test_the_ai_hears_the_reason_and_no_more(world, tools) -> None:
    path = await hurt_world(world, b'{"x":"secret words"')
    gap = f"days_partly_unreadable:{day_of(NOW - 2 * DAY_MS)}"
    for name in ("log_summary", "log_search"):
        body, error = await ask(world, name, {"hours": 168}, tools)
        assert error is False and gap in body["gaps"] and body["items"]
        assert "older_days_not_read" not in body["gaps"]
        text = json.dumps(body)
        assert body["truncated"] is False
        assert all(s not in text for s in ("secret", path.name, str(path.parent)))
        # a question that does not reach back says nothing of it
        body, _ = await ask(world, name, {"hours": 1}, tools)
        assert not [g for g in body["gaps"] if g.startswith("days_")]


async def test_many_damaged_days_are_one_gap(world) -> None:
    await hurt_world(world)
    for n in range(2, 13):
        name = f"{day_of(NOW - n * DAY_MS)}.w.jsonl.gz"
        (world.log.files.base / E1 / name).write_bytes(b"")
    body, _ = await ask(world, "log_summary", {"hours": 14 * 24})
    (gap,) = [g for g in body["gaps"] if g.startswith("days_")]
    days = gap.partition(":")[2].split(",")
    assert days[0] == day_of(NOW - 2 * DAY_MS) and days[-1] == "+4" and len(days) == 8


async def test_the_time_limit_keeps_its_own_word(world) -> None:
    await hurt_world(world)
    real = world.log.files.tally
    slow = partial(real, budget=-1)
    with patch.object(world.log.files, "tally", slow):
        body, _ = await ask(world, "log_summary", {"hours": 168})
    assert "older_days_not_read" in body["gaps"]
    assert not [g for g in body["gaps"] if g.startswith("days_")]
