"""Log page: damaged lines, file names and files cost only themselves.

From the review of 1.87.1 (findings B and C), with invented rows, all files
below the folder of the test. Nothing here says that such damage was seen on a
real disk; the files are made by hand.
"""
# ruff: noqa: F811 - the fixture ``world`` is imported and then asked for by name

from __future__ import annotations

import json
from pathlib import Path

import pytest
from llm_kit import E1
from test_router_log_engine import (  # noqa: F401 - fixtures
    MAC,
    world,
)

from custom_components.openwrt_router.router_log_engine import DeleteUnproven
from custom_components.openwrt_router.router_log_model import (
    CODE_GAP,
    DAY_MS,
    Folder,
    Line,
    valid_row,
)
from custom_components.openwrt_router.router_log_store import (
    LogFiles,
    NotDeleted,
    day_of,
    day_start,
)

NOW = 1_800_000_000_000
OLD = NOW - DAY_MS
TODAY, DAY = day_of(NOW), day_of(OLD)
DEVICE = "a" * 12


def row(i: int, t: int = NOW, c: str = "m", **more) -> dict:
    return {"i": i, "t": t, "c": c, "p": "foo", "x": f"text {i}", **more}


@pytest.fixture
def files(tmp_path) -> LogFiles:
    return LogFiles(tmp_path / "log")


def dump(line: dict) -> bytes:
    return json.dumps(line, separators=(",", ":")).encode()


def put(files: LogFiles, router: str, name: str, *lines: dict | bytes) -> Path:
    """A file as somebody left it there."""
    path = files.base / router / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        b"".join(
            (line if isinstance(line, bytes) else dump(line)) + b"\n" for line in lines
        )
    )
    return path


def ids(found) -> list[tuple[str, int]]:
    return sorted((name, r["i"]) for name, r in found.rows)


def look(files: LogFiles, routers=None, **more):
    return files.search(routers or files.routers(), 0, NOW + DAY_MS, **more)


def count(files: LogFiles, routers=None):
    return files.tally(routers or files.routers(), 0, NOW + DAY_MS)


# --- one line (finding B) ----------------------------------------------------------------

BAD_LINES = {
    "class_list": row(9, OLD, c=[]),
    "class_dict": row(9, OLD, c={}),
    "class_unknown": row(9, OLD, c="z"),
    "class_of_another_file": row(9, OLD, c="c"),
    "number_negative": row(9, OLD, n=-7),
    "number_zero": row(9, OLD, n=0),
    "number_true": row(9, OLD, n=True),
    "number_half": row(9, OLD, n=1.5),
    "number_text": row(9, OLD, n="3"),
    "number_list": row(9, OLD, n=[]),
    "number_too_big": row(9, OLD, n=2**53),
    "severity_true": row(9, OLD, s=True),
    "severity_half": row(9, OLD, s=1.0),
    "severity_list": row(9, OLD, s=[]),
    "severity_unknown": row(9, OLD, s=3),
    "time_list": row(9, []),
    "time_true": row(9, True),
    "time_negative": row(9, -1),
    "time_year_out_of_range": row(9, 10**18),
    "time_of_another_day": row(9, NOW),
    "last_before_first": row(9, OLD, l=OLD - 1),
    "last_another_day": row(9, OLD, l=OLD + 2 * DAY_MS),
    "last_list": row(9, OLD, l=[]),
    "running_number_true": {**row(9, OLD), "i": True},
    "code_list": row(9, OLD, k=[]),
    "text_dict": row(9, OLD, x={}),
    "device_list": row(9, OLD, d=[]),
    "fields_list": row(9, OLD, f=[]),
    "fields_nested": row(9, OLD, f={"ip": []}),
    "no_object": b"[1]",
    "cut": b'{"i": 9, "t"',
    "no_text": b"\xff\xfe\x00",
    "zeros": bytes(64),
}


@pytest.mark.parametrize("bad", BAD_LINES.values(), ids=BAD_LINES)
def test_a_bad_line_costs_only_itself(files, bad) -> None:
    """Two routers and three days; one line of one of them is damaged."""
    path = put(files, "gw", f"{DAY}.m.jsonl", row(1, OLD), bad, row(2, OLD + 1, n=3))
    put(files, "gw", f"{TODAY}.m.jsonl", row(3))
    put(files, "gw", f"{day_of(OLD - DAY_MS)}.w.jsonl", row(4, OLD - DAY_MS, "w"))
    put(files, "ap", f"{DAY}.m.jsonl", row(5, OLD))
    before = path.read_bytes()
    found, sums = look(files), count(files)
    assert ids(found) == [("ap", 5), ("gw", 1), ("gw", 2), ("gw", 3), ("gw", 4)]
    assert (sums.rows, sum(sums.by.values())) == (5, 7)
    assert found.damaged == sums.damaged == {DAY}
    assert found.edge is None
    assert files.count_rows("gw", DAY) == 2
    # the other router knows nothing of it
    assert look(files, ["ap"]).damaged == count(files, ["ap"]).damaged == set()
    assert path.read_bytes() == before
    # packing keeps the line: nobody knows what it was
    files.pack(TODAY)
    assert ids(look(files)) == ids(found) and look(files).damaged == {DAY}


def test_sound_files_are_not_called_damaged(files) -> None:
    files.append("gw", [row(1, OLD), row(2, OLD, "w", s=2, n=4, l=OLD + 5)], TODAY)
    files.append("gw", [row(3, OLD, f={"ip": "198.51.100.1", "dpt": 22})], TODAY)
    for _ in range(2):
        assert len(look(files).rows) == 3 and count(files).rows == 3
        assert look(files).damaged == count(files).damaged == set()
        files.pack(TODAY)


def test_everything_the_writer_makes_is_valid() -> None:
    folder = Folder()
    end = day_start(TODAY) + DAY_MS - 1
    for ts in (end, end - 5, end, end + 1, end - DAY_MS):
        folder.add(Line("m", 0, "foo", text="x", fields={"dpt": 22}), ts)
    folder.add(Line("m", 0, "", code=CODE_GAP), end, count=2**32)
    rows = folder.close()
    assert len(rows) == 4 and all(valid_row(r) for r in rows)
    assert {r.get("n", 1) for r in rows} == {1, 3, 2**32}


# --- a name without a day (finding B) -------------------------------------------------------


@pytest.mark.parametrize(
    "day", ["2026-02-31", "2026-13-01", "0000-01-01", "٢٠٢٦-٠١-٠١"]
)
@pytest.mark.parametrize("end", ["jsonl", "jsonl.gz"])
def test_a_file_without_a_day_stops_nobody(files, day, end) -> None:
    odd = put(files, "gw", f"{day}.m.{end}", row(7, OLD, d=DEVICE))
    before = odd.read_bytes()
    gone = put(files, "gw", "2020-01-01.m.jsonl", b"")
    late = put(files, "zz", "2020-01-01.w.jsonl", b"")
    put(files, "gw", f"{DAY}.m.jsonl", row(1, OLD))
    put(files, "ap", f"{DAY}.m.jsonl", row(2, OLD))
    assert files.expire(NOW) == 2 and not gone.exists() and not late.exists()
    files.pack(TODAY)
    assert (files.base / "gw" / f"{DAY}.m.jsonl.gz").exists()
    assert ids(look(files, budget=-1)) == [("ap", 2), ("gw", 1)]
    assert count(files).rows == 2
    size, oldest = files.usage()
    assert oldest == DAY and size > len(before)
    # not even when space runs out: it says nothing about its age
    files.expire(NOW, limit=0)
    assert [p.name for p in (files.base / "gw").iterdir()] == [odd.name]
    assert odd.read_bytes() == before
    assert files.usage() == (len(before), None)
    files.clear()
    assert files.routers() == []


def test_deleting_a_device_still_covers_a_file_without_a_day(files) -> None:
    odd = put(files, "gw", "2026-02-31.m.jsonl", row(1, OLD, d=DEVICE), row(2, OLD))
    other = put(files, "gw", "2026-02-30.m.jsonl", row(3, OLD))
    before = other.read_bytes()
    assert files.forget_device(DEVICE) == 1
    assert DEVICE.encode() not in odd.read_bytes() and b"text 2" in odd.read_bytes()
    assert other.read_bytes() == before
    put(files, "gw", "2026-02-31.m.jsonl.gz", b"no gzip")
    with pytest.raises(NotDeleted) as err:
        files.forget_device(DEVICE)
    assert err.value.left == 1


async def test_the_hint_stays_while_such_a_file_refuses(world) -> None:
    """ "Not everything was deleted" does not end because no dated file is left."""
    await world.log.async_set({"enabled": True})
    put(world.log.files, E1, "2026-02-31.m.jsonl.gz", b"no gzip")
    with pytest.raises(DeleteUnproven):
        await world.log.async_forget_device(MAC)
    state = await world.log.async_status()
    assert (state["problems"], state["oldest_day"]) == (["not_deleted"], None)
    assert await world.log.async_clear() is None
    assert (await world.log.async_status())["problems"] == []
