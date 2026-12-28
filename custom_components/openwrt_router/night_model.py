"""Wi-Fi night rest: the pure logic (docs/wifi-night-rest.md).

One schedule per Home Assistant instance: chosen Wi-Fi networks (SSIDs) go
off at ``start`` and on again at ``end``. This module knows times and
records only, no Home Assistant and no router:

* :class:`NightConfig` - the settings, read defensively (off by default);
* :func:`night_of` - which night, if any, a local moment belongs to. A night
  carries the date on which it began, also after midnight, and the chosen
  weekdays mean that date;
* :func:`next_start` / :func:`end_of` - for the panel;
* :class:`Held` - one network this module switched off and therefore owes
  the switching on. Only what is held is ever switched on: a network that
  was already off when the night began is never touched.

Local wall-clock times are compared, so a night with a clock change is an
hour longer or shorter and begins and ends at the times the user reads.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any, Final

DEFAULT_START: Final = "23:00"
DEFAULT_END: Final = "06:00"
ALL_DAYS: Final = (0, 1, 2, 3, 4, 5, 6)  # Monday = 0
MAX_NETWORKS: Final = 32
SSID_MAX_BYTES: Final = 32

# How long a write may take to show in a poll before it is repeated.
CONFIRM_S: Final = 300.0
# Waiting time after the n-th failed or unconfirmed try; the last one repeats.
BACKOFF_S: Final = (60.0, 120.0, 300.0, 600.0, 900.0)
# Switching off gives up for the night; switching on never does.
OFF_TRIES: Final = 5
# No poll is older than this: routers are asked every 300 s at the latest.
STALE_S: Final = 600.0


def parse_time(value: Any) -> time | None:
    """``time`` for "HH:MM", else None."""
    if not isinstance(value, str) or len(value) != 5 or value[2] != ":":
        return None
    hours, minutes = value[:2], value[3:]
    if not (hours.isascii() and hours.isdigit()):
        return None
    if not (minutes.isascii() and minutes.isdigit()):
        return None
    if int(hours) > 23 or int(minutes) > 59:
        return None
    return time(int(hours), int(minutes))


def clean_networks(value: Any) -> tuple[str, ...] | None:
    """The chosen SSIDs, once each; None when the value is not usable."""
    if not isinstance(value, (list, tuple)) or len(value) > MAX_NETWORKS:
        return None
    seen: dict[str, None] = {}
    for item in value:
        if (
            not isinstance(item, str)
            or not 0 < len(item.encode(errors="replace")) <= SSID_MAX_BYTES
        ):
            return None
        seen[item] = None
    return tuple(seen)


def clean_days(value: Any) -> tuple[int, ...] | None:
    """Weekdays (Monday = 0), sorted; None when the value is not usable."""
    if not isinstance(value, (list, tuple)):
        return None
    if any(type(d) is not int or d not in ALL_DAYS for d in value):
        return None
    return tuple(sorted(set(value)))


@dataclass(frozen=True)
class NightConfig:
    """The settings of the night rest."""

    enabled: bool = False
    networks: tuple[str, ...] = ()
    start: str = DEFAULT_START
    end: str = DEFAULT_END
    days: tuple[int, ...] = ALL_DAYS

    @property
    def active(self) -> bool:
        """On, with a network, a day and a night that has a length."""
        return (
            self.enabled
            and bool(self.networks)
            and bool(self.days)
            and self.start != self.end
        )

    def to_dict(self) -> dict[str, Any]:
        """The store form."""
        return {
            "enabled": self.enabled,
            "networks": list(self.networks),
            "start": self.start,
            "end": self.end,
            "days": list(self.days),
        }


def config_from(raw: Any) -> NightConfig:
    """Settings from the store; anything unusable means off."""
    if not isinstance(raw, Mapping):
        return NightConfig()
    networks = clean_networks(raw.get("networks"))
    days = clean_days(raw.get("days"))
    start, end = raw.get("start"), raw.get("end")
    if (
        networks is None
        or days is None
        or parse_time(start) is None
        or parse_time(end) is None
    ):
        return NightConfig()
    return NightConfig(
        enabled=raw.get("enabled") is True,
        networks=networks,
        start=str(start),
        end=str(end),
        days=days,
    )


def _span(config: NightConfig) -> tuple[time, time]:
    start, end = parse_time(config.start), parse_time(config.end)
    assert start is not None and end is not None  # checked by config_from
    return start, end


def night_of(config: NightConfig, now: datetime) -> date | None:
    """The night ``now`` (local time) belongs to, named by its first day."""
    if not config.active:
        return None
    start, end = _span(config)
    clock = now.time().replace(tzinfo=None)
    today = now.date()
    if start < end:
        night = today if start <= clock < end else None
    elif clock >= start:
        night = today
    elif clock < end:
        night = today - timedelta(days=1)
    else:
        night = None
    return night if night is not None and night.weekday() in config.days else None


def end_of(config: NightConfig, night: date) -> datetime:
    """Local end of a night, without a time zone."""
    start, end = _span(config)
    day = night if start < end else night + timedelta(days=1)
    return datetime.combine(day, end)


def next_start(config: NightConfig, now: datetime) -> datetime | None:
    """Local start of the next night after ``now``, without a time zone."""
    if not config.active:
        return None
    start, _ = _span(config)
    local = now.replace(tzinfo=None)
    for ahead in range(8):
        day = local.date() + timedelta(days=ahead)
        begin = datetime.combine(day, start)
        if begin > local and day.weekday() in config.days:
            return begin
    return None


@dataclass
class Held:
    """A network the night rest switched off, until it is seen on again.

    Written to the store before the router is told to switch off. ``off``:
    a poll showed the network off after that, so a network that is on later
    in the night was switched on by somebody and is left alone.
    """

    entry_id: str
    section: str
    ssid: str
    band: str
    off: bool = False
    # not stored: tries and waiting time start again after a restart
    tries: int = 0
    not_before: float = 0.0
    wake_since: float | None = None
    woken: bool = False  # the last command was to switch on
    # when it was last told to switch off; None: never in this run
    off_at: float | None = None

    def proves_on(self, now: float) -> bool:
        """A poll that says "on" was read after the command to switch off.

        Without that proof the poll may be older than the command. Forgetting
        the network then would leave it off for good.
        """
        if self.off or self.woken or self.off_at is None:
            return True
        return now - self.off_at >= STALE_S

    @property
    def key(self) -> tuple[str, str]:
        """Router entry and config section."""
        return self.entry_id, self.section

    def to_dict(self) -> dict[str, Any]:
        """The store form."""
        return {
            "entry_id": self.entry_id,
            "section": self.section,
            "ssid": self.ssid,
            "band": self.band,
            "off": self.off,
        }


def held_from(raw: Any) -> Held | None:
    """A record from the store, None when it is not usable."""
    if not isinstance(raw, Mapping):
        return None
    entry_id, section = raw.get("entry_id"), raw.get("section")
    if not (isinstance(entry_id, str) and entry_id):
        return None
    if not (isinstance(section, str) and section):
        return None
    return Held(
        entry_id=entry_id,
        section=section,
        ssid=str(raw.get("ssid") or ""),
        band=str(raw.get("band") or ""),
        off=raw.get("off") is True,
    )


def backoff(tries: int) -> float:
    """Seconds to wait after the ``tries``-th try."""
    return BACKOFF_S[min(max(tries, 1), len(BACKOFF_S)) - 1]
