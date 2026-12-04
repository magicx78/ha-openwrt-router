"""1.57.0 (package P2): rounds of the MAC table in ``switch_fdb`` (pure).

Pages are ``snmp_api.SnmpFdbPage`` objects built from the measured shape
(``tests/fixtures/tl_sg3424_fdb_v1570.json``, replacement MACs only).
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta

import pytest

from custom_components.openwrt_router.snmp_api import SnmpFdbPage, SnmpValue
from custom_components.openwrt_router.switch_fdb import (
    FDB_HOLD_S,
    FDB_MAX_PAGES,
    FDB_MAX_ROUND_S,
    PAGE_DONE,
    PAGE_FAILED,
    PAGE_RUNNING,
    PAGE_TOO_LARGE,
    PAGE_TOO_SLOW,
    FdbAssembler,
    assemble,
    parse_port,
)
from tests.snmp_switch_kit import load_fdb_fixture

T0 = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
PORTS = {n: n for n in range(1, 25)}  # port number -> ifIndex
MAC_RE = re.compile(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", re.IGNORECASE)


def _value(text: str | bytes) -> SnmpValue:
    raw = text if isinstance(text, bytes) else text.encode()
    return SnmpValue("octets", raw)


def _page(
    rows: list[tuple[str, int, str]] | list[list],
    *,
    done: bool,
    cursor: str | None = "1.3.6.1.4.1.11863.1.1.3.2.3.2.2.1.3.2.0.0.0.0.1.10",
    stop: str | None = None,
) -> SnmpFdbPage:
    return SnmpFdbPage(
        rows=tuple((mac, vlan, _value(port)) for mac, vlan, port in rows),
        next_cursor=cursor if rows else None,
        done=done,
        stop=stop or ("end" if done else "page"),
        dropped=0,
        requests=4,
        varbinds=len(rows),
        duration=0.4,
    )


def _measured_pages() -> list[SnmpFdbPage]:
    rows = load_fdb_fixture()["rows"]
    return [
        _page(rows[0:32], done=False),
        _page(rows[32:64], done=False),
        _page(rows[64:], done=True),
    ]


def _round(asm: FdbAssembler, pages: list[SnmpFdbPage], start: float = 0.0) -> str:
    asm.start(start)
    outcome = ""
    for i, page in enumerate(pages):
        outcome = asm.add_page(
            page, PORTS, mono=start + 30 * i, wall=T0 + timedelta(seconds=30 * i)
        )
    return outcome


def test_round_from_three_pages() -> None:
    asm = FdbAssembler()
    pages = _measured_pages()
    asm.start(0.0)
    assert asm.add_page(pages[0], PORTS, mono=0.0, wall=T0) == PAGE_RUNNING
    assert asm.running and asm.cursor == pages[0].next_cursor
    assert asm.add_page(pages[1], PORTS, mono=30.0, wall=T0) == PAGE_RUNNING
    assert asm.add_page(pages[2], PORTS, mono=60.0, wall=T0) == PAGE_DONE
    assert not asm.running and asm.cursor is None
    table = asm.table(60.0)
    assert table is not None and len(table) == 75
    data = load_fdb_fixture()
    assert table[data["gateway_mac"]] == 2
    block = asm.snapshot(supported=True, mono=60.0)
    assert block["status"] == "ok" and block["valid"] is True
    assert block["rows"] == 78 and block["macs"] == 75
    assert block["unmapped"] == 0 and block["ambiguous"] == 0
    assert block["pages"] == 3
    assert block["per_port"] == {
        "2": 63,
        "4": 1,
        "8": 1,
        "9": 1,
        "10": 3,
        "11": 4,
        "13": 1,
        "14": 1,
    }
    assert block["busiest_if_index"] == 2
    assert block["polled_at"] == T0.isoformat()
    json.dumps(block, allow_nan=False)


def test_error_drops_the_running_round() -> None:
    asm = FdbAssembler()
    assert _round(asm, _measured_pages()) == PAGE_DONE
    first = asm.table(60.0)
    pages = _measured_pages()
    asm.start(300.0)
    asm.add_page(pages[0], PORTS, mono=300.0, wall=T0)
    asm.drop("failed")  # e.g. the next page timed out
    assert not asm.running
    assert asm.status == "failed"
    # the last complete round stays (hold time)
    assert asm.table(330.0) is first
    block = asm.snapshot(supported=True, mono=330.0)
    assert block["status"] == "failed" and block["valid"] is True
    # a page whose switch did not advance is a failed page as well
    asm.start(400.0)
    bad = _page([], done=False, stop="not_advancing")
    assert asm.add_page(bad, PORTS, mono=400.0, wall=T0) == PAGE_FAILED
    assert asm.status == "failed" and not asm.running


def test_discard_running_keeps_status_and_last_round() -> None:
    """Review P2-2: a switch restart drops only the running round."""
    asm = FdbAssembler()
    assert asm.discard_running() is False  # nothing running
    assert _round(asm, _measured_pages()) == PAGE_DONE
    first = asm.last_round(None)
    pages = _measured_pages()
    asm.start(300.0)
    assert asm.add_page(pages[0], PORTS, mono=300.0, wall=T0) == PAGE_RUNNING
    assert asm.discard_running() is True
    assert not asm.running and asm.cursor is None
    assert asm.status == "ok" and asm.last_round(None) is first
    # the next page starts a fresh round; the old page 1 is not in it
    assert asm.add_page(pages[2], PORTS, mono=330.0, wall=T0) == PAGE_DONE
    assert asm.snapshot(supported=True, mono=330.0)["pages"] == 1


def test_more_than_eight_pages_too_large() -> None:
    asm = FdbAssembler()
    asm.start(0.0)
    full = [
        (f"02:00:00:00:{i // 256:02x}:{i % 256:02x}", 10, "PORT3") for i in range(32)
    ]
    outcome = ""
    for i in range(FDB_MAX_PAGES):
        outcome = asm.add_page(_page(full, done=False), PORTS, mono=float(i), wall=T0)
        if i < FDB_MAX_PAGES - 1:
            assert outcome == PAGE_RUNNING
    assert outcome == PAGE_TOO_LARGE
    assert asm.status == "too_large" and asm.table(10.0) is None
    assert not asm.running
    # 8 pages that end the column are fine (256 rows)
    asm.start(100.0)
    for i in range(FDB_MAX_PAGES):
        outcome = asm.add_page(
            _page(full, done=i == FDB_MAX_PAGES - 1), PORTS, mono=100.0 + i, wall=T0
        )
    assert outcome == PAGE_DONE


def test_round_longer_than_600_s_too_slow() -> None:
    asm = FdbAssembler()
    pages = _measured_pages()
    asm.start(0.0)
    asm.add_page(pages[0], PORTS, mono=0.0, wall=T0)
    asm.add_page(pages[1], PORTS, mono=300.0, wall=T0)
    outcome = asm.add_page(pages[2], PORTS, mono=FDB_MAX_ROUND_S + 0.5, wall=T0)
    assert outcome == PAGE_TOO_SLOW
    assert asm.status == "too_slow" and asm.table(FDB_MAX_ROUND_S) is None
    # exactly 600 s still counts
    asm.start(1000.0)
    asm.add_page(pages[0], PORTS, mono=1000.0, wall=T0)
    asm.add_page(pages[1], PORTS, mono=1300.0, wall=T0)
    assert asm.add_page(pages[2], PORTS, mono=1600.0, wall=T0) == PAGE_DONE


def test_hold_time() -> None:
    asm = FdbAssembler()
    _round(asm, _measured_pages())  # ends at mono 60
    assert asm.table(60.0 + FDB_HOLD_S) is not None
    assert asm.table(60.0 + FDB_HOLD_S + 0.1) is None
    block = asm.snapshot(supported=True, mono=60.0 + FDB_HOLD_S + 1)
    assert block["valid"] is False
    assert block["rows"] == 78  # counts of the last round stay visible
    # a new round replaces the old one
    _round(asm, _measured_pages(), start=1000.0)
    assert asm.table(1060.0) is not None


@pytest.mark.parametrize(
    ("raw", "number"),
    [
        ("PORT2", 2),
        ("port7", 7),
        (" PORT24 ", 24),
        ("Port10", 10),
        ("LAG1", None),
        ("", None),
        ("PORT", None),
        ("PORT0", None),
        ("PORT123", None),
        ("1/0/2", None),
        (b"\xffPORT2", None),
    ],
)
def test_port_forms(raw: str | bytes, number: int | None) -> None:
    assert parse_port(_value(raw)) == number


def test_port_value_kinds() -> None:
    assert parse_port(SnmpValue("integer", 2)) is None
    assert parse_port(None) is None
    assert parse_port(SnmpValue("octets", b"PORT2" + b" " * 40)) is None


def test_unmapped_rows_counted() -> None:
    rows = [
        ("02:00:00:00:00:10", 10, _value("PORT3")),
        ("02:00:00:00:00:11", 10, _value("LAG1")),  # LAG: no port
        ("02:00:00:00:00:12", 10, _value("")),
        ("02:00:00:00:00:13", 10, _value("port4")),  # lower case is fine
        ("02:00:00:00:00:14", 10, _value("PORT30")),  # number without ifIndex
    ]
    table, counts = assemble(rows, PORTS)
    assert table == {"02:00:00:00:00:10": 3, "02:00:00:00:00:13": 4}
    assert counts == {"rows": 5, "macs": 5, "unmapped": 3, "ambiguous": 0}
    # the port number goes through the static poll's mapping
    table, _counts = assemble(rows[:1], {3: 103})
    assert table == {"02:00:00:00:00:10": 103}


def test_mac_on_two_ports_left_out() -> None:
    rows = [
        ("02:00:00:00:00:20", 10, _value("PORT3")),
        ("02:00:00:00:00:20", 20, _value("PORT5")),  # re-plugged mid-round
        ("02:00:00:00:00:21", 10, _value("PORT5")),
    ]
    table, counts = assemble(rows, PORTS)
    assert table == {"02:00:00:00:00:21": 5}
    assert counts["ambiguous"] == 1 and counts["macs"] == 2


def test_mac_in_two_vlans_is_one_mac() -> None:
    rows = [
        ("02:00:00:00:00:30", 10, _value("PORT2")),
        ("02:00:00:00:00:30", 30, _value("PORT2")),
    ]
    table, counts = assemble(rows, PORTS)
    assert table == {"02:00:00:00:00:30": 2}
    assert counts == {"rows": 2, "macs": 1, "unmapped": 0, "ambiguous": 0}


def test_empty_column_is_an_ok_round() -> None:
    asm = FdbAssembler()
    assert _round(asm, [_page([], done=True)]) == PAGE_DONE
    assert asm.table(0.0) == {}
    block = asm.snapshot(supported=True, mono=0.0)
    assert block["status"] == "ok" and block["rows"] == 0
    assert block["busiest_if_index"] is None


def test_busiest_port_tie_is_none() -> None:
    asm = FdbAssembler()
    rows = [
        ("02:00:00:00:00:40", 10, "PORT3"),
        ("02:00:00:00:00:41", 10, "PORT4"),
    ]
    _round(asm, [_page(rows, done=True)])
    assert asm.snapshot(supported=True, mono=0.0)["busiest_if_index"] is None


def test_unsupported_off_and_suspended_blocks() -> None:
    asm = FdbAssembler()
    block = asm.snapshot(supported=False, mono=None)
    assert block["supported"] is False and block["status"] == "off"
    assert asm.snapshot(supported=True, mono=None)["status"] == "pending"
    _round(asm, _measured_pages())
    asm.drop("suspended")
    assert asm.table(60.0) is None
    assert asm.snapshot(supported=True, mono=60.0)["status"] == "suspended"
    with pytest.raises(ValueError):
        asm.drop("broken")


def test_no_mac_in_block_or_repr() -> None:
    asm = FdbAssembler()
    _round(asm, _measured_pages())
    text = json.dumps(asm.snapshot(supported=True, mono=60.0))
    assert not MAC_RE.search(text)
    last = asm.last_round(60.0)
    assert last is not None
    assert not MAC_RE.search(repr(last))


def test_running_round_repr_holds_no_cursor() -> None:
    """Review P2-4: the cursor is a row OID, so it carries a MAC (decimal)."""
    asm = FdbAssembler()
    page = _measured_pages()[0]
    asm.start(0.0)
    assert asm.add_page(page, PORTS, mono=0.0, wall=T0) == PAGE_RUNNING
    run = asm._running
    assert run is not None and run.cursor == page.next_cursor
    text = repr(run)
    assert page.next_cursor is not None and page.next_cursor not in text
    assert "cursor" not in text and not MAC_RE.search(text)
