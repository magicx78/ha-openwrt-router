"""Log page: day files, retention, space and search (blocking part)."""

from __future__ import annotations

import gzip
import stat
import time

import pytest

from custom_components.openwrt_router.router_log_model import DAY_MS
from custom_components.openwrt_router.router_log_store import (
    LogFiles,
    day_of,
    day_start,
)

NOW = 1_800_000_000_000
TODAY = day_of(NOW)


def row(i: int, t: int = NOW, c: str = "m", **more) -> dict:
    return {"i": i, "t": t, "c": c, "p": "foo", "x": f"text {i}", **more}


@pytest.fixture
def files(tmp_path) -> LogFiles:
    return LogFiles(tmp_path / "log")


def found(files: LogFiles, since=0, until=NOW + DAY_MS, **more) -> list[int]:
    return [
        r["i"] for _n, r in files.search(files.routers(), since, until, **more).rows
    ]


def test_write_read_and_private(files) -> None:
    files.append("gw", [row(1), row(2, NOW + 1), row(3, c="w")], TODAY)
    files.append("gw", [], TODAY)
    assert found(files) == [2, 3, 1]
    assert found(files, classes=("w",)) == [3]
    path = files.base / "gw" / f"{TODAY}.m.jsonl"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(files.base.stat().st_mode) == 0o700
    size, oldest = files.usage()
    assert size > 0 and oldest == TODAY


def test_a_line_cut_off_by_a_crash_costs_only_itself(files) -> None:
    files.append("gw", [row(1)], TODAY)
    path = files.base / "gw" / f"{TODAY}.m.jsonl"
    with path.open("ab") as file:
        file.write(b'{"i": 2, "t"')
    files.append("gw", [row(3)], TODAY)
    assert found(files) == [3, 1]
    with path.open("ab") as file:
        file.write(b'\n[1]\n{"i":"x"}\n')
    assert found(files) == [3, 1]


def test_pack_and_late_rows(files) -> None:
    old = NOW - 2 * DAY_MS
    files.append("gw", [row(1, old)], day_of(old))
    files.pack(TODAY)
    assert [p.suffix for p in (files.base / "gw").iterdir()] == [".gz"]
    files.append("gw", [row(2, old + 1)], TODAY)
    assert found(files) == [2, 1]
    # a damaged pack keeps its readable part
    path = next((files.base / "gw").iterdir())
    whole = path.read_bytes()
    path.write_bytes(whole[:-9])
    assert 1 in found(files)
    path.write_bytes(b"no gzip")
    assert found(files) == []


def test_retention_and_space(files) -> None:
    for days, cls in ((100, "w"), (80, "w"), (40, "m"), (20, "d"), (10, "c"), (1, "m")):
        files.append("gw", [row(days, NOW - days * DAY_MS, cls)], TODAY)
    assert files.expire(NOW) == 4
    assert found(files) == [1, 80]
    # ordinary messages of the big router go first, warnings last
    files.append("ap", [row(5, NOW - 5 * DAY_MS)], TODAY)
    for i in range(200):
        files.append("gw", [row(1000 + i, NOW - 3 * DAY_MS)], TODAY)
    size, _ = files.usage()
    files.expire(NOW, limit=size // 4)
    assert found(files) == [1, 5, 80]
    files.expire(NOW, limit=0)
    assert files.routers() == []


def test_forget(files) -> None:
    old = NOW - DAY_MS
    files.append("gw", [row(1, d="a" * 12), row(2), row(3, old, d="a" * 12)], TODAY)
    files.pack(TODAY)
    assert files.forget_device("a" * 12) == 2
    assert found(files) == [2]
    files.append("ap", [row(9)], TODAY)
    files.forget_router("gw")
    assert files.routers() == ["ap"]
    files.clear()
    assert files.routers() == [] and files.usage() == (0, None)
    with pytest.raises(ValueError):
        files.forget_router("../..")


def test_search_stops_and_says_where(files) -> None:
    for day in range(5):
        base = day_start(TODAY) - day * DAY_MS
        files.append("gw", [row(day * 10 + i, base + i) for i in range(10)], TODAY)
    got = files.search(["gw"], 0, NOW, limit=15)
    assert len(got.rows) == 15 and got.edge == got.rows[-1][1]["t"]
    got = files.search(["gw"], 0, NOW, budget=-1)
    assert len(got.rows) == 10 and got.edge == day_start(TODAY) - 1
    # each further page gets one day further, however slow the disk is
    seen, until = [], NOW
    for _ in range(9):
        got = files.search(["gw"], 0, until, budget=-1)
        seen += [r["i"] for _n, r in got.rows]
        if got.edge is None:
            break
        until = got.edge + 1
    assert sorted(seen) == list(range(50))


def test_a_year_of_messages_is_searched_quickly(files) -> None:
    """90 days with 2000 rows each: one search stays under two seconds."""
    folder = files.base / "gw"
    folder.mkdir(parents=True)
    lines = "\n".join(
        f'{{"i":{i},"t":%d,"c":"m","p":"foo","x":"etwas ist passiert {i}"}}'
        for i in range(2000)
    )
    for day in range(90):
        base = day_start(TODAY) - day * DAY_MS
        blob = (lines % tuple(base + i * 1000 for i in range(2000))).encode()
        (folder / f"{day_of(base)}.m.jsonl.gz").write_bytes(gzip.compress(blob, 1))
    started = time.monotonic()
    files.search(["gw"], NOW - 90 * DAY_MS, NOW, test=lambda _n, r: "nie" in r["x"])
    assert time.monotonic() - started < 2.0
