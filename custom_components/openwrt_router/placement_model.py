"""Where do the routers stand well? Rules of the walk with a phone.

Pure logic without Home Assistant (docs/router-placement.md). A browser cannot
read its own Wi-Fi reception, so the router that serves the phone measures it:
``iwinfo assoclist`` gives the level of the last frame received and how long
ago that was. The levels "good" and "fair" are those of the whole panel
(:func:`topology._signal_quality`), nothing is judged differently here.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, fields, replace
from statistics import median
from typing import Any, Final

from .rf_clients import AssocCounters
from .topology import _signal_quality

# An older frame says nothing about where the phone is now: the router keeps the
# last level until the next frame (measured on six routers, 2026-12-28).
FRESH_MS: Final = 2000
# One room is the median of at least this many fresh readings.
MIN_SAMPLES: Final = 6
MAX_SAMPLES: Final = 30
# Readings older than this belong to another place.
SAMPLE_WINDOW_S: Final = 30.0
# A phone that joined its router this recently chose it here, not elsewhere.
JOINED_RECENTLY_S: Final = 180
# A new router needs a usable link itself: from this level on, the room next
# to the weak one is a place for it (estimate, see the document).
PLACE_MIN_DBM: Final = -70
# Smaller steps than this between two measurements are only noise: an active
# phone varied by 3 dB on average (docs/router-placement.md).
CHANGE_MIN_DB: Final = 5
BETTER: Final = "better"
SAME: Final = "same"
WORSE: Final = "worse"
MAX_ROOMS: Final = 40
ROOM_NAME_MAX: Final = 40
# Above this no home network and no answer time is believed.
MAX_MEASURE: Final = 100_000
_MAC_TYPED: Final = re.compile(r"[0-9a-f]{2}([:\- ]?[0-9a-f]{2}){5}", re.IGNORECASE)

GOOD: Final = "good"
FAIR: Final = "fair"
POOR: Final = "poor"

# A phone whose Wi-Fi was just switched off and on joined its router this
# recently: enough for the way back to the page, short enough for few others.
JUST_JOINED_S: Final = 120

# Which device is in the hand? The browser says at most what kind it is.
_KINDS: Final = (
    (
        "iphone",
        re.compile(r"iphone", re.IGNORECASE),
        re.compile(r"iphone", re.IGNORECASE),
    ),
    ("ipad", re.compile(r"ipad", re.IGNORECASE), re.compile(r"ipad", re.IGNORECASE)),
    (
        "android",
        re.compile(r"android", re.IGNORECASE),
        re.compile(
            r"android|galaxy|pixel|oneplus|xiaomi|redmi|huawei|honor|\bs[mh]-\w",
            re.IGNORECASE,
        ),
    ),
)
_CARRIED: Final = re.compile(
    r"iphone|ipad|handy|smartphone|\bphone\b|tablet|android|galaxy|pixel"
    r"|oneplus|xiaomi|redmi|huawei|honor|\bs[mh]-\w",
    re.IGNORECASE,
)
_NOT_CARRIED: Final = re.compile(
    r"watch|\btv\b|fernseher|kamera|camera|steckdose", re.IGNORECASE
)
LIKELY: Final = "likely"  # the kind of device the page is open on
CARRIED: Final = "carried"  # another phone or tablet, or one that may be
OTHER: Final = "other"

# Kinds of advice
RECHECK: Final = "recheck"  # weak, but the phone may only cling to a far router
PLACE_IN: Final = "place_in"  # a further router into this measured room
PLACE_BETWEEN: Final = "place_between"  # half way towards the serving router
PLACE_NEAR: Final = "place_near"  # no Wi-Fi there: one further router closer to it

# No steady link in a room: whatever was heard there in this time still counts.
UNSTEADY_WINDOW_S: Final = 60.0
UNSTEADY_MIN_SAMPLES: Final = 3
# Stands for "nothing usable was heard"; the panel shows words, not this number.
NO_LEVEL_DBM: Final = -100


@dataclass(frozen=True)
class Reading:
    """One fresh answer about the phone."""

    at: float  # monotonic seconds
    router_id: str
    ifname: str
    signal: int
    joined_s: int | None


@dataclass(frozen=True)
class Before:
    """The measurement a new one of the same room replaced."""

    signal: int
    router: str
    band: str | None
    at: float
    lost: bool = False
    speed_mbps: float | None = None
    ping_ms: float | None = None

    @property
    def quality(self) -> str:
        """As for a room."""
        return POOR if self.lost else _signal_quality(self.signal)


@dataclass(frozen=True)
class Room:
    """The result of one room; no device and no address in it."""

    id: str
    name: str
    signal: int
    router_id: str
    router: str
    band: str | None
    at: float
    # The phone had chosen its router here (or there is only one router).
    confirmed: bool
    # Another router that heard the phone clearly better, if one said so.
    better: str | None = None
    # A measured room right next to this one, named by the user.
    near: str | None = None
    # No steady Wi-Fi: the phone was hardly heard or kept changing routers.
    lost: bool = False
    # What the browser measured there, to show only: no advice depends on it.
    speed_mbps: float | None = None
    ping_ms: float | None = None
    jitter_ms: float | None = None
    before: Before | None = None

    @property
    def quality(self) -> str:
        """``good``, ``fair`` or ``poor`` as everywhere in the panel."""
        return POOR if self.lost else _signal_quality(self.signal)

    def as_dict(self) -> dict[str, Any]:
        """For the answer; the store leaves ``quality`` out."""
        out = {**asdict(self), "quality": self.quality}
        if self.before is not None:
            out["before"]["quality"] = self.before.quality
            out["change"] = change_since(self.before, self)
        return out


def change_since(before: Before, now: Room) -> str:
    """Did the reception get ``better``, ``worse`` or stay the ``same``?"""
    if before.lost or now.lost:
        return SAME if before.lost == now.lost else BETTER if before.lost else WORSE
    step = now.signal - before.signal
    if abs(step) < CHANGE_MIN_DB:
        return SAME
    return BETTER if step > 0 else WORSE


def valid_measure(value: Any) -> float | None:
    """A speed (Mbit/s) or a time (ms) of the browser, or None if unusable."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return round(float(value), 1) if 0 <= value <= MAX_MEASURE else None


def link_mbps(rate_kbps: int | None) -> int | None:
    """The rate a router and a phone agreed on, in Mbit/s."""
    return round(rate_kbps / 1000) if rate_kbps and rate_kbps > 0 else None


def parse_address(value: Any) -> tuple[str, str] | None:
    """What the user typed off the phone: ``("mac"|"ip", address)`` or None."""
    text = value.strip() if isinstance(value, str) else ""
    digits = re.sub(r"[:\-. ]", "", text).lower()
    if _MAC_TYPED.fullmatch(text) and len(digits) == 12:
        # The lowest bit of the first byte marks an address of many devices.
        if digits == "0" * 12 or int(digits[1], 16) & 1:
            return None
        return "mac", ":".join(digits[i : i + 2] for i in range(0, 12, 2))
    try:
        return "ip", str(ipaddress.ip_address(text))
    except ValueError:
        return None


def valid_signal(value: Any) -> int | None:
    """A level in dBm, or None: 0 and values out of range are no reading."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if -120 <= value < 0 else None


def is_fresh(station: AssocCounters) -> bool:
    """Is this reading about the present place?"""
    return (
        valid_signal(station.signal_dbm) is not None
        and station.inactive_ms is not None
        and 0 <= station.inactive_ms <= FRESH_MS
    )


def pick_station[K](
    found: Iterable[tuple[K, AssocCounters]],
) -> tuple[K, AssocCounters] | None:
    """The access point that heard the phone last.

    After a change of router the old one may list the phone for minutes.
    """
    usable = [item for item in found if valid_signal(item[1].signal_dbm) is not None]
    if not usable:
        return None
    return min(
        usable,
        key=lambda item: (
            float("inf") if item[1].inactive_ms is None else item[1].inactive_ms
        ),
    )


def device_group(
    name: str | None, *, record_kind: str | None, private: bool, user_agent: str
) -> str:
    """How likely is this Wi-Fi device the one in the hand?

    A device without a name but with a private address is typically a phone or
    a tablet: the maker's address would tell who it belongs to.
    """
    text = name or ""
    if record_kind is not None and record_kind not in ("phone", "tablet"):
        return OTHER
    if _NOT_CARRIED.search(text):
        return OTHER
    kind = next((names for _k, ua, names in _KINDS if ua.search(user_agent)), None)
    if kind is not None and kind.search(text):
        return LIKELY
    if record_kind is not None or _CARRIED.search(text) or (private and not text):
        return CARRIED
    return OTHER


def current_run(readings: Sequence[Reading], now: float) -> list[Reading]:
    """The last readings of one access point, none older than the window."""
    run: list[Reading] = []
    for reading in reversed(readings):
        if now - reading.at > SAMPLE_WINDOW_S:
            break
        if run and (reading.router_id, reading.ifname) != (
            run[0].router_id,
            run[0].ifname,
        ):
            break
        run.append(reading)
    return run[::-1]


def room_level(run: Sequence[Reading]) -> int | None:
    """The median level, or None while there are too few readings."""
    if len(run) < MIN_SAMPLES:
        return None
    return round(median(r.signal for r in run))


def unsteady_level(readings: Sequence[Reading], now: float) -> int | None:
    """The median across all access points, or None when hardly anything was heard.

    Between good routers a phone may change often: that room is fine.
    """
    recent = [r.signal for r in readings if now - r.at <= UNSTEADY_WINDOW_S]
    if len(recent) < UNSTEADY_MIN_SAMPLES:
        return None
    return round(median(recent))


def is_confirmed(run: Sequence[Reading], routers: int) -> bool:
    """Did the phone choose this router here, or bring it from elsewhere?"""
    if routers <= 1:
        return True
    joined = run[-1].joined_s if run else None
    return joined is not None and joined <= JOINED_RECENTLY_S


def clean_name(value: Any) -> str | None:
    """A room name as the user typed it, in one line; None if unusable."""
    if not isinstance(value, str):
        return None
    name = " ".join("".join(c if c.isprintable() else " " for c in value).split())
    return name if 0 < len(name) <= ROOM_NAME_MAX else None


def _before_from_store(raw: Any) -> Before | None:
    if not isinstance(raw, Mapping):
        return None
    signal, at, band = valid_signal(raw.get("signal")), raw.get("at"), raw.get("band")
    if signal is None or isinstance(at, bool) or not isinstance(at, int | float):
        return None
    return Before(
        signal=signal,
        router=str(raw.get("router") or ""),
        band=band if isinstance(band, str) else None,
        at=float(at),
        lost=raw.get("lost") is True,
        speed_mbps=valid_measure(raw.get("speed_mbps")),
        ping_ms=valid_measure(raw.get("ping_ms")),
    )


def room_from_store(raw: Any) -> Room | None:
    """One stored room, or None if it is unusable."""
    if not isinstance(raw, Mapping):
        return None
    name, signal = clean_name(raw.get("name")), valid_signal(raw.get("signal"))
    texts = [raw.get(key) for key in ("id", "router_id", "router")]
    at = raw.get("at")
    if name is None or signal is None or not all(isinstance(t, str) for t in texts):
        return None
    if isinstance(at, bool) or not isinstance(at, int | float):
        return None

    def optional(key: str) -> str | None:
        value = raw.get(key)
        return value if isinstance(value, str) else None

    return Room(
        id=texts[0],
        name=name,
        signal=signal,
        router_id=texts[1],
        router=texts[2],
        band=optional("band"),
        at=float(at),
        confirmed=raw.get("confirmed") is True,
        better=optional("better"),
        near=optional("near"),
        lost=raw.get("lost") is True,
        speed_mbps=valid_measure(raw.get("speed_mbps")),
        ping_ms=valid_measure(raw.get("ping_ms")),
        jitter_ms=valid_measure(raw.get("jitter_ms")),
        before=_before_from_store(raw.get("before")),
    )


def with_room(rooms: Sequence[Room], new: Room) -> list[Room]:
    """Rooms with ``new`` in it; the same name is measured again in place."""
    out = list(rooms)
    for i, room in enumerate(out):
        if room.name.casefold() == new.name.casefold():
            before = Before(**{f.name: getattr(room, f.name) for f in fields(Before)})
            out[i] = replace(new, id=room.id, near=room.near, before=before)
            return out
    return [*out, new]


def without_room(rooms: Sequence[Room], room_id: str) -> list[Room]:
    """Rooms without this one, also as a neighbour of others."""
    return [
        replace(r, near=None) if r.near == room_id else r
        for r in rooms
        if r.id != room_id
    ]


def advice(rooms: Sequence[Room]) -> list[dict[str, Any]]:
    """What to do about the weak rooms; empty when no room is weak.

    One further router per group of weak rooms: those next to the same room,
    else those served by the same router.
    """
    by_id = {room.id: room for room in rooms}
    recheck: list[str] = []
    groups: dict[tuple[str, str], list[Room]] = {}
    for room in rooms:
        if room.quality != POOR:
            continue
        if not room.confirmed:
            recheck.append(room.id)
            continue
        near = by_id.get(room.near or "")
        if near is not None and near.signal >= PLACE_MIN_DBM:
            groups.setdefault((PLACE_IN, near.id), []).append(room)
        elif room.lost:
            groups.setdefault((PLACE_NEAR, room.id), []).append(room)
        else:
            groups.setdefault((PLACE_BETWEEN, room.router_id), []).append(room)
    out: list[dict[str, Any]] = [
        {
            "kind": kind,
            "rooms": [room.id for room in weak],
            "place": target if kind == PLACE_IN else None,
            "router": weak[0].router,
        }
        for (kind, target), weak in sorted(
            groups.items(), key=lambda g: (-len(g[1]), g[0])
        )
    ]
    if recheck:
        out.append({"kind": RECHECK, "rooms": recheck, "place": None, "router": None})
    return out
