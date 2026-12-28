"""Weekly report: feeds the ledger, closes the week, announces the report.

One :class:`WeeklyReport` per Home Assistant instance, created in the
integration's ``async_setup``. Once a minute it reads what is already in
memory: whether each router answered its last poll, the WAN byte counters
and Wi-Fi clients of ``coordinator.data`` and the incidents of Network
Intelligence. ``EVENT_NEW_DEVICE`` tells it about new devices. **It never
calls a router and nothing leaves Home Assistant.**

The time between two ticks counts as watched only up to ``TICK_MAX_S``
(monotonic): a stopped or sleeping Home Assistant leaves a gap in the
report instead of a quiet time.

A finished week is stored as a fixed report (``KEEP_REPORTS`` of them). From
``ANNOUNCE_HOUR`` on, the newest one is announced once: always the event
``EVENT_WEEKLY_REPORT`` (figures only), and a notification inside Home
Assistant when the user switched it on (off by default).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta
from typing import Any, Final

from homeassistant.config_entries import SOURCE_IGNORE, ConfigEntryState
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    DATA_WEEKLY_REPORT,
    DOMAIN,
    EVENT_NEW_DEVICE,
    EVENT_UNUSUAL_USAGE,
    EVENT_WEEKLY_REPORT,
    WEEKLY_STORE_KEY,
    WEEKLY_STORE_VERSION,
    is_switch_entry,
)
from .weekly_model import (
    KEEP_REPORTS,
    WAN_GAP_MAX_S,
    WAN_RATE_MAX,
    Ledger,
    build_report,
    day_begin,
    forget_router_in_report,
    parse_day,
    problem_count,
    valid_report,
    week_start,
)

_LOGGER = logging.getLogger(__name__)

TICK: Final = timedelta(seconds=60)
TICK_MAX_S: Final = 180.0
SAVE_DELAY_S: Final = 600.0
# The last polls and incidents of Sunday may arrive a little after midnight.
CLOSE_AFTER_S: Final = 900.0
ANNOUNCE_HOUR: Final = 8
ANNOUNCE_MAX_AGE_DAYS: Final = 7
NOTIFICATION_ID: Final = f"{DOMAIN}_weekly_report"
PANEL_PATH: Final = "/openwrt-topology"


def _counter(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


class WeeklyReport:
    """The running recorder; see the module docstring."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        store: Any = None,
        monotonic: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = dt_util.now,
    ) -> None:
        self.hass = hass
        self._store = store or Store(hass, WEEKLY_STORE_VERSION, WEEKLY_STORE_KEY)
        self._monotonic = monotonic
        self._now = now
        self.loaded = False
        self.ledger = Ledger()
        self.reports: list[dict[str, Any]] = []  # newest first
        self.notify = False
        self._announce: str | None = None  # start of the report to announce
        self._last_tick: float | None = None
        # what was announced today as "more than usual": "day:down", …
        self._usage_day = ""
        self._usage_told: set[str] = set()
        # router -> (time of the read, interface, rx, tx); memory only: after
        # a restart the first read is a new base
        self._wan: dict[str, tuple[float, str, int, int]] = {}
        self._dirty = False

    # --- life cycle ---------------------------------------------------------

    async def async_start(self) -> None:
        """Read the store, then listen. An unreadable store stays untouched."""
        raw = await self._store.async_load()
        if isinstance(raw, Mapping):
            self.ledger = Ledger.from_dict(raw.get("ledger"))
            reports = raw.get("reports")
            self.reports = [
                r
                for r in (reports if isinstance(reports, list) else [])
                if valid_report(r)
            ][:KEEP_REPORTS]
            self.notify = raw.get("notify") is True
            announce = raw.get("announce")
            self._announce = announce if parse_day(announce) else None
            told = raw.get("usage_told")
            if isinstance(told, Mapping) and isinstance(told.get("day"), str):
                keys = told.get("keys")
                self._usage_day = told["day"]
                self._usage_told = {
                    k
                    for k in (keys if isinstance(keys, list) else [])
                    if isinstance(k, str)
                }
        self.loaded = True
        self.hass.bus.async_listen(EVENT_NEW_DEVICE, self._on_new_device)
        async_track_time_interval(
            self.hass, self._on_tick, TICK, cancel_on_shutdown=True
        )

    def _data(self) -> dict[str, Any]:
        self._dirty = False
        return {
            "ledger": self.ledger.to_dict(),
            "reports": list(self.reports),
            "notify": self.notify,
            "announce": self._announce,
            "usage_told": {"day": self._usage_day, "keys": sorted(self._usage_told)},
        }

    def _save(self, delay: float = SAVE_DELAY_S) -> None:
        # async_delay_save starts its delay anew with every call: asked once
        # per write, a report every minute would never be written.
        if delay < SAVE_DELAY_S or not self._dirty:
            self._dirty = True
            self._store.async_delay_save(self._data, delay)

    # --- recording ------------------------------------------------------------

    def _entries(self) -> list[Any]:
        """The router entries Home Assistant uses."""
        return [
            e
            for e in self.hass.config_entries.async_entries(DOMAIN)
            if e.disabled_by is None
            and e.source != SOURCE_IGNORE
            and not is_switch_entry(e)
        ]

    def _names(self) -> dict[str, str]:
        return {e.entry_id: e.title or e.entry_id for e in self._entries()}

    @callback
    def _on_new_device(self, event: Event) -> None:
        data = event.data
        if self.ledger.add_new_device(
            {
                "ts": self._now().timestamp(),
                "mac": data.get("mac"),
                "name": data.get("hostname"),
                "router": data.get("entry_id"),
                "private": data.get("random_mac"),
            }
        ):
            self._save()

    @callback
    def _on_tick(self, _now: datetime | None = None) -> None:
        try:
            self.tick()
        except Exception as err:  # the routers work without it
            _LOGGER.warning("Weekly report not updated (%s)", type(err).__name__)
            _LOGGER.debug("Weekly report error", exc_info=err)
        try:
            self.tell_unusual_usage()
        except Exception as err:
            _LOGGER.debug("Internet use not assessed", exc_info=err)

    @callback
    def tell_unusual_usage(self) -> None:
        """Fire ``EVENT_UNUSUAL_USAGE`` once per day, reason and direction."""
        from .usage_views import current_verdict

        now = self._now()
        found = current_verdict(self.hass, now)
        if found["state"] != "more":
            return
        today = now.date().isoformat()
        if today != self._usage_day:
            self._usage_day, self._usage_told = today, set()
        reason = found["reason"]
        new = [
            d for d in found["directions"] if f"{reason}:{d}" not in self._usage_told
        ]
        if not new:
            return
        self._usage_told.update(f"{reason}:{d}" for d in new)
        self._save(0)
        row, limits = found["today"] or {}, found["limits"] or {}
        self.hass.bus.async_fire(
            EVENT_UNUSUAL_USAGE,
            {
                "date": today,
                "reason": reason,
                "directions": new,
                "down_bytes": row.get("down"),
                "up_bytes": row.get("up"),
                "down_limit_bytes": limits.get("down"),
                "up_limit_bytes": limits.get("up"),
            },
        )

    @callback
    def tick(self) -> None:
        """One look at the data in memory."""
        mono = self._monotonic()
        last, self._last_tick = self._last_tick, mono
        passed = 0.0 if last is None else mono - last
        seconds = passed if 0 < passed <= TICK_MAX_S else 0.0
        now = self._now()
        stamp = now.timestamp()
        today = now.date()

        routers: dict[str, bool] = {}
        macs: set[str] = set()
        read = False
        for entry in self._entries():
            if entry.state is ConfigEntryState.SETUP_RETRY:
                routers[entry.entry_id] = False  # not reached at setup
                continue
            if entry.state is not ConfigEntryState.LOADED:
                continue
            coordinator = getattr(
                getattr(entry, "runtime_data", None), "coordinator", None
            )
            if coordinator is None:
                continue
            up = coordinator.last_update_success is True
            routers[entry.entry_id] = up
            data = coordinator.data
            if not up or data is None:
                continue
            read = True
            macs.update(
                mac.upper()
                for c in data.clients or ()
                if isinstance(mac := c.get("mac"), str) and mac
            )
            self._traffic(entry.entry_id, data, today)
        known = self._note_incidents(stamp)
        if seconds and routers:
            self.ledger.watch(
                today,
                stamp,
                seconds,
                routers,
                incidents=known,
                devices=len(macs) if read else None,
            )
            self._save()
        self._close_weeks(now)
        self._announce_report(now)

    def _traffic(self, router: str, data: Any, today: date) -> None:
        """Count the WAN bytes since the last read of the counters."""
        wan = data.wan_status
        read_at = data.wan_status_at
        if not isinstance(wan, Mapping) or not isinstance(read_at, (int, float)):
            return
        rx, tx = _counter(wan.get("rx_bytes")), _counter(wan.get("tx_bytes"))
        if rx is None or tx is None:
            return
        name = str(wan.get("l3_device") or wan.get("interface") or "")
        old = self._wan.get(router)
        if old is not None and read_at <= old[0]:
            if read_at < old[0]:  # the clock was set back: new base
                self._wan[router] = (read_at, name, rx, tx)
            return
        self._wan[router] = (read_at, name, rx, tx)
        if old is None or old[1] != name:
            return
        passed = read_at - old[0]
        down, up = rx - old[2], tx - old[3]
        if (
            passed > WAN_GAP_MAX_S
            or down < 0  # the counters started again (reboot, reconnect)
            or up < 0
            or max(down, up) > passed * WAN_RATE_MAX
        ):
            return
        self.ledger.add_traffic(today, router, passed, down, up)

    def _note_incidents(self, now: float) -> bool:
        """Take the incidents of Network Intelligence; False: not running."""
        from .net_engine import async_get_engine
        from .net_events import IncidentStatus
        from .net_query import engine_now
        from .net_rules import suppressed_child

        engine = async_get_engine(self.hass)
        if engine is None or not engine.loaded:
            return False
        at = engine_now(engine, now)
        incidents = {inc.id: inc for inc in engine.machine.peek()}
        changed = self.ledger.note_episodes(
            (
                {
                    "key": f"{inc.id}:{inc.reopen_count}",
                    "type": inc.type,
                    "severity": inc.severity.value,
                    "routers": list(inc.routers),
                    "start": inc.first_seen
                    if inc.reopened_at is None
                    else inc.reopened_at,
                    "end": inc.resolved_at
                    if inc.status is IncidentStatus.RESOLVED
                    else None,
                    # ignored by the user, or only the effect of another one
                    "drop": inc.status is IncidentStatus.IGNORED
                    or suppressed_child(inc, incidents, at),
                }
                for inc in incidents.values()
            ),
            now,
        )
        if changed:
            self._save()
        return True

    # --- reports ----------------------------------------------------------------

    def _build(self, start: date, now: datetime) -> dict[str, Any]:
        tz = now.tzinfo or dt_util.get_default_time_zone()
        until = min(now.timestamp(), day_begin(start + timedelta(days=7), tz))
        return build_report(
            self.ledger,
            start,
            now=now.timestamp(),
            tz=tz,
            names=self._names(),
            internet=self._internet_log(day_begin(start, tz), until),
        )

    def _internet_log(self, since: float, until: float) -> Mapping[str, Any] | None:
        """The internet log's own count of the outages; None without that log.

        One count for the whole integration: with the log, the report takes
        its outages in place of the WAN incidents of Network Intelligence.
        """
        try:
            from .internet_log_engine import (  # type: ignore[import-not-found]
                async_get_internet_log,
            )
        except ImportError:
            return None
        try:
            log = async_get_internet_log(self.hass)
            found = None if log is None else log.report(since, until)
        except Exception as err:  # noqa: BLE001 - the report works without it
            _LOGGER.warning("Internet log not read (%s)", type(err).__name__)
            return None
        return found if isinstance(found, Mapping) else None

    def _close_weeks(self, now: datetime) -> None:
        """Store the report of every finished week that has records."""
        this_week = week_start(now.date())
        tz = now.tzinfo or dt_util.get_default_time_zone()
        if now.timestamp() < day_begin(this_week, tz) + CLOSE_AFTER_S:
            return
        have = {r["start"] for r in self.reports}
        weeks = {
            week_start(day)
            for key in self.ledger.days
            if (day := parse_day(key)) is not None
        }
        for start in sorted(w for w in weeks if w < this_week):
            if start.isoformat() in have:
                continue
            self.reports.insert(0, self._build(start, now))
            self._announce = start.isoformat()
            self._save(1.0)
        self.reports.sort(key=lambda r: r["start"], reverse=True)
        del self.reports[KEEP_REPORTS:]
        self.ledger.prune(now.date(), now.timestamp())

    def _announce_report(self, now: datetime) -> None:
        if self._announce is None or now.hour < ANNOUNCE_HOUR:
            return
        report = next((r for r in self.reports if r["start"] == self._announce), None)
        self._announce = None
        self._save(1.0)
        if report is None:
            return
        end = parse_day(report["end"])
        if end is None or (now.date() - end).days > ANNOUNCE_MAX_AGE_DAYS:
            return  # Home Assistant was off for long: no old news
        self.hass.bus.async_fire(
            EVENT_WEEKLY_REPORT,
            {
                "start": report["start"],
                "end": report["end"],
                "problems": problem_count(report),
                "new_devices": report["new_devices"]["count"],
                "coverage": report["coverage"]["ratio"],
            },
        )
        from .vacation_engine import vacation_active

        # on a holiday only what matters is told; the report waits in the panel
        if self.notify and not vacation_active(self.hass):
            from homeassistant.components.persistent_notification import async_create

            title, message = notification_text(
                report, str(getattr(self.hass.config, "language", "en"))
            )
            async_create(
                self.hass, message, title=title, notification_id=NOTIFICATION_ID
            )

    def view(self) -> dict[str, Any]:
        """Everything the panel shows: the running week and the stored ones."""
        now = self._now()
        return {
            "v": 1,
            "generated_at": round(now.timestamp()),
            "time_zone": str(now.tzinfo) if now.tzinfo else None,
            "settings": {"notify": self.notify},
            "current": self._build(week_start(now.date()), now),
            "reports": self.reports,
        }

    def set_notify(self, on: bool) -> None:
        """Switch the notification (administrators, from the panel)."""
        self.notify = on
        self._save(1.0)

    async def async_forget_router(self, router: str) -> None:
        """A router was removed: its records and rows go."""
        self.ledger.forget_router(router)
        self._wan.pop(router, None)
        for report in self.reports:
            forget_router_in_report(report, router)
        self._save(1.0)

    def summary(self) -> dict[str, Any]:
        """Counters for the diagnostics download (no name, no address)."""
        return {
            "loaded": self.loaded,
            "notify": self.notify,
            "days": len(self.ledger.days),
            "episodes": len(self.ledger.episodes),
            "new_devices": len(self.ledger.new_devices),
            "reports": len(self.reports),
        }


def notification_text(report: Mapping[str, Any], language: str) -> tuple[str, str]:
    """Title and message; figures only, no device or router name."""
    german = language.lower().startswith("de")
    start, end = parse_day(report["start"]), parse_day(report["end"])
    problems = problem_count(report)
    new = report["new_devices"]["count"]
    coverage = report["coverage"]
    internet = report.get("internet")
    measured = internet["ratio"] if isinstance(internet, Mapping) else 1.0
    gaps = min(coverage["ratio"], coverage["incidents"], measured) < 0.95
    if german:
        form = "%d.%m."
        lines = [
            "Ob es Probleme gab, ist nicht bekannt."
            if problems is None
            else "Keine Probleme bemerkt."
            if problems == 0
            else "1 Problem bemerkt."
            if problems == 1
            else f"{problems} Probleme bemerkt.",
            "Kein neues Gerät im WLAN."
            if new == 0
            else "1 neues Gerät im WLAN."
            if new == 1
            else f"{new} neue Geräte im WLAN.",
        ]
        if gaps:
            lines.append("Der Bericht hat Lücken: Es fehlen Daten für einen Teil.")
        lines.append(f"[Bericht im Panel ansehen]({PANEL_PATH})")
        title = "Wochenbericht über dein Netz"
    else:
        form = "%Y-%m-%d"
        lines = [
            "It is not known whether there were problems."
            if problems is None
            else "No problems noticed."
            if problems == 0
            else "1 problem noticed."
            if problems == 1
            else f"{problems} problems noticed.",
            "No new Wi-Fi device."
            if new == 0
            else "1 new Wi-Fi device."
            if new == 1
            else f"{new} new Wi-Fi devices.",
        ]
        if gaps:
            lines.append("The report has gaps: data is missing for part of the week.")
        lines.append(f"[Open the report in the panel]({PANEL_PATH})")
        title = "Weekly report on your network"
    if start and end:
        title += f" ({start.strftime(form)} – {end.strftime(form)})"
    return title, "\n\n".join(lines)


@callback
def async_get_weekly_report(hass: HomeAssistant) -> WeeklyReport | None:
    """The recorder once its store is read, else None."""
    engine = hass.data.get(DATA_WEEKLY_REPORT)
    return engine if isinstance(engine, WeeklyReport) and engine.loaded else None


async def async_setup_weekly_report(hass: HomeAssistant) -> None:
    """Create the recorder and its routes once per Home Assistant instance."""
    if DATA_WEEKLY_REPORT in hass.data:
        return
    engine = hass.data[DATA_WEEKLY_REPORT] = WeeklyReport(hass)
    from .weekly_views import async_register_weekly_views

    async_register_weekly_views(hass)
    await engine.async_start()
