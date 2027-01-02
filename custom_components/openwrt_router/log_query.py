"""The log page: one list of everything that is kept (docs/log.md).

Built on the Time Machine's query (``tm_query``): the same marks, order,
paging and honest gaps. Added here: four more sources, a search for words,
and that it works while the Time Machine is off (its own three sources then
say ``off``). Administrators only; the routes and the LLM tools check that.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import partial
from typing import Any, Final

from homeassistant.core import HomeAssistant

from .device_records import async_get_device_records
from .router_log_engine import OWN, RouterLog, async_get_router_log
from .router_log_model import (
    CLASS_PRESENCE,
    RETENTION_DAYS,
    SEVERITY_NAMES,
    Row,
    device_ref,
)
from .tm_query import (
    Query,
    QueryError,
    async_timeline,
    parse_query,
    time_machine_enabled,
)
from .tm_sources import (
    ALL_SOURCE_IDS,
    INDEX_SOURCE_IDS,
    REASON_MODULE_OFF,
    REASON_NOT_RUNNING,
    SEVERITY_RANK,
    SOURCE_TM_CLIENTS,
    STATE_EMPTY,
    STATE_OK,
    ReadFn,
    ReadRequest,
    RouterMap,
    SourceOff,
    SourceResult,
    SourceUnreadable,
    build_router_map,
    make_mark,
    ref_of,
)

SOURCE_ROUTER_LOG: Final = "router_log"
SOURCE_OWN_LOG: Final = "integration_log"
SOURCE_CHANGES: Final = "changes"
SOURCE_INTERNET: Final = "internet_log"
NEW_SOURCES: Final = (
    SOURCE_ROUTER_LOG,
    SOURCE_OWN_LOG,
    SOURCE_CHANGES,
    SOURCE_INTERNET,
)
LOG_SOURCES: Final = NEW_SOURCES + ALL_SOURCE_IDS
# Who was where has its own switch and its own place; only when asked for.
DEFAULT_SOURCES: Final = tuple(s for s in LOG_SOURCES if s != SOURCE_TM_CLIENTS)

QUERY_KEYS: Final = frozenset(
    {"from", "until", "source", "router_id", "min_severity", "limit", "cursor"}
    | {"q", "match"}
)
Q_MAX: Final = 64
# Longer than the Time Machine's: as long as a warning is kept.
MAX_WINDOW_S: Final = 90 * 86_400.0
MATCH_MAX: Final = 300
MATCH_CHARS: Final = 12_000
ROWS_MAX: Final = 1000

_OUTAGE_WARN_S: Final = 60


@dataclass(frozen=True, slots=True)
class LogQuery:
    """A checked query: the timeline's part, and the words."""

    base: Query
    words: tuple[str, ...] = ()
    # for every word the title keys whose text on the page holds it (the page
    # knows its language, this side only the codes)
    match: tuple[frozenset[str], ...] = ()

    def hit(self, hay: str, *keys: str) -> bool:
        """Is every word in the text, or in the page's text for the key?"""
        hay = hay.casefold()
        known = self.match or (frozenset[str](),) * len(self.words)
        return all(
            word in hay or not titles.isdisjoint(keys)
            for word, titles in zip(self.words, known, strict=True)
        )


def parse_log_query(raw: Mapping[str, str], now: float) -> LogQuery:
    """Check every key and value; QueryError else."""
    for key in raw:
        if key not in QUERY_KEYS:
            raise QueryError("query", "unknown_key")
    base = parse_query(
        {k: v for k, v in raw.items() if k not in ("source", "q", "match")},
        now,
        max_window=MAX_WINDOW_S,
    )
    sources = DEFAULT_SOURCES
    if (picked := raw.get("source")) is not None:
        names = picked.split(",")
        if any(n not in LOG_SOURCES for n in names):
            raise QueryError("source", "unknown")
        if len(set(names)) != len(names):
            raise QueryError("source", "repeated")
        sources = tuple(s for s in LOG_SOURCES if s in names)
    text = raw.get("q", "")
    if len(text) > Q_MAX:
        raise QueryError("q", "too_long")
    words = tuple(text.casefold().split())
    match: tuple[frozenset[str], ...] = ()
    if raw.get("match"):
        match = tuple(
            frozenset(k for k in part.split(",") if k)
            for part in raw["match"].split(";")
        )
        if sum(map(len, match)) > MATCH_MAX:
            raise QueryError("match", "too_long")
        if len(match) != len(words):
            raise QueryError("match", "invalid")
    return LogQuery(replace(base, sources=sources), words, match)


# --- searching ------------------------------------------------------------------------


def _flat(value: Any) -> str:
    if isinstance(value, Mapping):
        return " ".join(_flat(v) for v in value.values())
    if isinstance(value, list | tuple):
        return " ".join(_flat(v) for v in value)
    return "" if value is None or isinstance(value, bool) else str(value)


def mark_matches(mark: Mapping[str, Any], query: LogQuery) -> bool:
    """Do all words occur in what the page shows of this mark?"""
    if not query.words:
        return True
    key = mark["title_key"]
    parts = (
        key,
        mark.get("text"),
        mark.get("router_name"),
        mark.get("client_name"),
        mark.get("code"),
        mark.get("params"),
        mark.get("log"),
    )
    # the own index of the Time Machine names a variant of a title by its code
    return query.hit(_flat(parts), key, f"{key}.{mark.get('code')}")


def _title_key(source: str, row: Row) -> str:
    return f"{source}.{row.get('k') or 'message'}"


def _row_test(
    query: LogQuery, source: str, names: Mapping[str, str], routers: Mapping[str, str]
) -> Callable[[str, Row], bool] | None:
    """The same test on a stored row, before a mark is made of it."""
    least = SEVERITY_RANK.get(query.base.min_severity or "info", 0)
    if not least and not query.words:
        return None

    def test(router: str, row: Row) -> bool:
        if row.get("s", 0) < least:
            return False
        if not query.words:
            return True
        key = _title_key(source, row)
        hay = " ".join(
            (
                key,
                row["p"],
                row.get("x", ""),
                _flat(row.get("f")),
                names.get(row.get("d", ""), ""),
                routers.get(router, ""),
            )
        )
        return query.hit(hay, key)

    return test


def device_names(hass: HomeAssistant, log: RouterLog) -> dict[str, str]:
    """Device reference -> its name now (nothing of it is stored)."""
    from .device_views import _router_entries, collect_devices

    records = async_get_device_records(hass)
    found = {
        mac: str(facts.get("hostname") or "")
        for mac, facts in collect_devices(_router_entries(hass)).items()
    }
    if records is not None:
        for mac in records.macs():
            found[mac] = records.name_of(mac) or found.get(mac, "")
    out: dict[str, str] = {}
    for mac, name in found.items():
        ref = device_ref(mac, log.key)
        if ref is not None:
            out[ref] = name or mac
    return out


# --- the four sources --------------------------------------------------------------------


def _log(hass: HomeAssistant) -> RouterLog:
    log = async_get_router_log(hass)
    if log is None:
        raise SourceUnreadable(REASON_NOT_RUNNING)
    return log


async def _read_rows(
    query: LogQuery,
    source: str,
    hass: HomeAssistant,
    req: ReadRequest,
    routers: RouterMap,
    _deadline: float,
) -> SourceResult:
    """Stored rows of the routers, or of this integration."""
    log = _log(hass)
    own = source == SOURCE_OWN_LOG
    titles = {e: routers.name_of(r) or "" for e, r in routers.by_entry.items()}
    wanted = [OWN] if own else list(routers.by_entry)
    if query.base.router_id is not None:
        wanted = [e for e in wanted if routers.by_entry.get(e) == query.base.router_id]
    names = {} if own else device_names(hass, log)
    found = await log.async_search(
        round(req.since * 1000),
        round(req.until * 1000),
        routers=wanted,
        classes=[
            c for c in RETENTION_DAYS if c != CLASS_PRESENCE or log.settings["presence"]
        ],
        test=_row_test(query, source, names, titles),
        limit=ROWS_MAX,
    )
    marks = [row_mark(source, name, row, routers, names) for name, row in found.rows]
    cut = found.edge is not None
    whole = not cut and not found.damaged
    if not marks and whole and not log.settings["enabled"]:
        raise SourceOff(REASON_MODULE_OFF)
    return SourceResult(
        source,
        STATE_EMPTY if whole and not marks else STATE_OK,
        marks=marks,
        truncated=cut,
        oldest=marks[-1]["ts"] if marks else None,
        edge=None if found.edge is None else found.edge / 1000,
        damaged_days=sorted(found.damaged, reverse=True),
    )


def row_mark(
    source: str,
    router: str,
    row: Row,
    routers: RouterMap,
    names: Mapping[str, str],
) -> dict[str, Any]:
    """One stored row as a mark; what only this source has is under ``log``."""
    own = source == SOURCE_OWN_LOG
    code = row.get("k") or "message"
    mark = make_mark(
        source=source,
        source_id=f"{router}:{row['i']}",
        ts=row["t"] / 1000,
        kind="own_message" if own else "router_message",
        severity=SEVERITY_NAMES[row.get("s", 0)],
        router_id=routers.router_of_entry(router),
        routers=routers,
        fleet=False,
        code=code,
        text=row.get("x"),
        ref=ref_of("router_log", "row"),
    )
    device = row.get("d")
    if device is not None:
        mark["client_name"] = names.get(device)
    mark["log"] = {
        "program": row["p"],
        "fields": dict(row.get("f") or {}),
        "count": row.get("n", 1),
        "last": row["l"] / 1000 if row.get("l") else None,
        "about_device": device is not None,
        "estimated": bool(row.get("e")),
        "received": bool(row.get("u")),
    }
    return mark


async def _read_changes(
    hass: HomeAssistant, req: ReadRequest, routers: RouterMap, _deadline: float
) -> SourceResult:
    """What this integration changed on the routers (``change_log``)."""
    from .change_log import async_get_changes

    log = async_get_changes(hass)
    if log is None:
        raise SourceUnreadable(REASON_NOT_RUNNING)
    marks = []
    for item in log.recent():
        if not req.since <= item.ts < req.until:
            continue
        mark = make_mark(
            source=SOURCE_CHANGES,
            source_id=item.id,
            ts=item.ts,
            kind="change",
            severity="info" if item.ok else "warning",
            router_id=routers.router_of_entry(item.entry_id),
            routers=routers,
            fleet=False,
            code=item.kind,
            ref=ref_of("changes", "change"),
        )
        simple = isinstance(item.after, bool)
        mark["log"] = {
            "name": item.name,
            "action": item.action,
            "on": item.after if simple else None,
            # as the list of changes gives them to administrators
            "before": item.before,
            "after": item.after,
            "origin": item.origin,
            "ok": item.ok,
            "undo": item.undo_of is not None,
        }
        marks.append(mark)
    return _whole(SOURCE_CHANGES, marks)


async def _read_internet(
    hass: HomeAssistant, req: ReadRequest, routers: RouterMap, _deadline: float
) -> SourceResult:
    """When the internet was gone (``internet_log``)."""
    from .internet_log_engine import async_get_internet_log

    engine = async_get_internet_log(hass)
    if engine is None:
        raise SourceUnreadable(REASON_NOT_RUNNING)
    marks = []
    for outage in engine.report(req.since, req.until)["outages"]:
        if not req.since <= outage["start"] < req.until:
            continue
        mark = make_mark(
            source=SOURCE_INTERNET,
            source_id=str(outage["start"]),
            ts=outage["start"],
            kind="internet_outage",
            severity="critical" if outage["offline_s"] >= _OUTAGE_WARN_S else "warning",
            router_id=None,
            routers=routers,
            fleet=True,
            code=outage["cause"],
            params={"offline_s": outage["offline_s"]},
            ref=ref_of("internet_log", "outage"),
        )
        mark["end"] = outage["end"]
        mark["end_state"] = "open" if outage["ongoing"] else "closed"
        marks.append(mark)
    return _whole(SOURCE_INTERNET, marks)


def _whole(source: str, marks: list[dict[str, Any]]) -> SourceResult:
    return SourceResult(source, STATE_OK if marks else STATE_EMPTY, marks=marks)


async def _off(*_args: Any) -> SourceResult:
    raise SourceOff(REASON_MODULE_OFF)


def _readers(hass: HomeAssistant, query: LogQuery) -> dict[str, ReadFn]:
    readers: dict[str, ReadFn] = {
        SOURCE_ROUTER_LOG: partial(_read_rows, query, SOURCE_ROUTER_LOG),
        SOURCE_OWN_LOG: partial(_read_rows, query, SOURCE_OWN_LOG),
        SOURCE_CHANGES: _read_changes,
        SOURCE_INTERNET: _read_internet,
    }
    if not time_machine_enabled(hass):
        readers.update(dict.fromkeys(INDEX_SOURCE_IDS, _off))
    return readers


async def async_log_page(
    hass: HomeAssistant, query: LogQuery, *, now: float
) -> dict[str, Any]:
    """One page, newest first (administrators only)."""
    base = query.base
    if query.words:
        # Both tests: the caller's one says what may leave at all.
        keep = base.keep
        base = replace(
            base,
            keep=lambda mark: (
                mark_matches(mark, query) and (keep is None or keep(mark))
            ),
        )
    body = await async_timeline(
        hass, base, admin=True, now=now, readers=_readers(hass, query)
    )
    routers = build_router_map(hass)
    body["routers"] = [
        {"id": rid, "name": name}
        for rid, name in sorted(
            routers.names.items(), key=lambda i: (i[1] or "").casefold()
        )
    ]
    return body


__all__ = [
    "DEFAULT_SOURCES",
    "LOG_SOURCES",
    "NEW_SOURCES",
    "QUERY_KEYS",
    "LogQuery",
    "async_log_page",
    "device_names",
    "mark_matches",
    "parse_log_query",
    "row_mark",
]
