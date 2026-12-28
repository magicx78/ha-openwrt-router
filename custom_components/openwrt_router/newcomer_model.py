"""New devices: the pure rules (docs/new-devices.md).

No Home Assistant, no router call, no clock. :class:`Book` keeps which devices
belong here, which are new and what was decided about them:

* **Learning.** Every device on a router counts as known during the router's
  first ten minutes in the book, so switching on or adding a router brings no
  flood of messages.
* **One entry per device.** A phone that changes its private address keeps its
  entry while nobody has decided, as long as it says the same host name.
* **Changed address.** A new private address with the host name of a known
  device that is away right now is *probably* that device: listed, but no
  message (unless ``strict``). Names many phones share ("iPhone") are never
  enough for that.
* **Few messages.** Nameless private devices, and private devices with the
  same common name, are told at most once a day; all messages together at most
  :data:`MAX_TOLD_PER_DAY` a day. Everything stays in the list.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, field, replace
from typing import Any, Final

DAY_S: Final = 86400.0
LEARN_S: Final = 600.0
# How long a message waits for the device to say its name (DHCP).
NAME_WAIT_S: Final = 120.0
# A refused device that comes back after this long is told again, once a day.
RETURN_AFTER_S: Final = 3600.0
KEEP_DECIDED_S: Final = 30 * DAY_S
KEEP_OPEN_S: Final = 30 * DAY_S
MAX_TOLD_PER_DAY: Final = 10
MAX_ITEMS: Final = 200
MAX_KNOWN: Final = 4000

OPEN: Final = "open"
ALLOWED: Final = "allowed"
GUEST: Final = "guest"
BLOCKED: Final = "blocked"
STATES: Final = frozenset({OPEN, ALLOWED, GUEST, BLOCKED})

# Host names that say nothing about whose device it is.
_COMMON: Final = re.compile(
    r"(iphone|ipad|ipod|android([-_ ][0-9a-f]+)?|galaxy[-_ ].*|sm[-_].*|pixel[-_ ].*"
    r"|redmi.*|xiaomi.*|oneplus.*|huawei.*|honor.*|oppo.*|moto.*|nokia.*|macbook"
    r"|macbook[-_ ](air|pro)|mac|watch|apple[-_ ]?watch|localhost|espressif"
    r"|(desktop|laptop)[-_].*|unknown|phone|handy)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Sighting:
    """One device a router sees right now."""

    mac: str
    hostname: str | None = None
    ip: str | None = None
    link: str | None = None  # wifi, cable
    router: str | None = None
    router_id: str | None = None
    ssid: str | None = None
    private: bool = False


@dataclass(frozen=True)
class Item:
    """A device that was new, and what was decided about it."""

    id: str
    mac: str
    first: float
    last: float
    hostname: str | None = None
    ip: str | None = None
    link: str | None = None
    router: str | None = None
    ssid: str | None = None
    private: bool = False
    state: str = OPEN
    decided: float | None = None
    # MAC of the known device this one probably is
    guess: str | None = None
    # it says the name of a device that was refused
    like_blocked: bool = False
    # a message was sent, or it was decided to send none
    told: bool = False
    # last message about a refused device that came back
    told_again: float | None = None
    # it was known to the Security Center only because of this decision
    trusted: bool = False
    # the internet pause was asked to hold it off the internet
    paused: bool = False


def common_name(hostname: str | None) -> bool:
    """True for no name, or one that many devices share."""
    return not hostname or _COMMON.fullmatch(hostname.strip()) is not None


def _same(a: str | None, b: str | None) -> bool:
    return bool(a and b) and a.strip().casefold() == b.strip().casefold()  # type: ignore[union-attr]


def _text(value: Any) -> str | None:
    return value[:253] if isinstance(value, str) and value else None


def _time(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if 0 < value < 1e11 else None


def _item(raw: Any) -> Item | None:
    """An entry from the store; None when it is unusable."""
    if not isinstance(raw, Mapping):
        return None
    item_id, mac = _text(raw.get("id")), _text(raw.get("mac"))
    first, last = _time(raw.get("first")), _time(raw.get("last"))
    if not item_id or not mac or first is None or last is None:
        return None
    if raw.get("state") not in STATES:
        return None
    texts = ("hostname", "ip", "link", "router", "ssid", "guess")
    flags = ("private", "like_blocked", "told", "trusted", "paused")
    return Item(
        id=item_id,
        mac=mac,
        first=first,
        last=last,
        state=raw["state"],
        decided=_time(raw.get("decided")),
        told_again=_time(raw.get("told_again")),
        **{name: _text(raw.get(name)) for name in texts},
        **{name: raw.get(name) is True for name in flags},
    )


@dataclass
class Book:
    """Known devices, new devices and the days' messages."""

    # MAC -> (day of the last sighting, host name of a private address)
    known: dict[str, tuple[int, str | None]] = field(default_factory=dict)
    routers: dict[str, float] = field(default_factory=dict)  # id -> first seen
    items: dict[str, Item] = field(default_factory=dict)
    messages: list[tuple[float, str]] = field(default_factory=list)

    # --- store ------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """The store form."""
        return {
            "known": {m: list(v) for m, v in self.known.items()},
            "routers": dict(self.routers),
            "items": [asdict(i) for i in self.items.values()],
            "messages": [list(m) for m in self.messages],
        }

    @classmethod
    def from_dict(cls, raw: Any) -> Book:
        """Read the store; an unusable part is left out."""
        book = cls()
        if not isinstance(raw, Mapping):
            return book
        known = raw.get("known")
        for mac, row in (known if isinstance(known, Mapping) else {}).items():
            if isinstance(row, list) and len(row) == 2 and isinstance(row[0], int):
                book.known[str(mac)] = (row[0], _text(row[1]))
        routers = raw.get("routers")
        for key, value in (routers if isinstance(routers, Mapping) else {}).items():
            if (at := _time(value)) is not None:
                book.routers[str(key)] = at
        items = raw.get("items")
        for row in items if isinstance(items, list) else ():
            if (item := _item(row)) is not None:
                book.items[item.id] = item
        messages = raw.get("messages")
        for row in messages if isinstance(messages, list) else ():
            if isinstance(row, list) and len(row) == 2 and _time(row[0]):
                book.messages.append((float(row[0]), str(row[1])))
        return book

    # --- looking up ----------------------------------------------------------

    def by_mac(self, mac: str) -> Item | None:
        """The entry of a device, if it has one."""
        return next((i for i in self.items.values() if i.mac == mac), None)

    def put(self, item: Item) -> None:
        """Store a changed entry."""
        self.items[item.id] = item

    # --- observing -------------------------------------------------------------

    def learn(self, macs: Mapping[str, str | None], now: float) -> bool:
        """Devices that belong here; True when something new was stored."""
        day, changed = int(now // DAY_S), False
        for mac, hostname in macs.items():
            old = self.known.get(mac)
            row = (day, hostname or (old[1] if old else None))
            if old != row:
                self.known[mac] = row
                changed = True
        if len(self.known) > MAX_KNOWN:
            newest = sorted(self.known.items(), key=lambda kv: -kv[1][0])
            self.known = dict(newest[:MAX_KNOWN])
        return changed

    def observe(
        self,
        seen: Mapping[str, Sighting],
        now: float,
        recognised: Callable[[str], bool],
        routers: Iterable[str] = (),
    ) -> bool:
        """Take what the routers see; True when the book changed.

        ``routers``: those that answered their last poll. A router starts to
        learn with its first answer, not with its first device: else the first
        stranger on a quiet router would count as known.
        ``recognised``: an administrator named or confirmed the device
        somewhere else, or another integration works with it.
        """
        before = (len(self.known), len(self.items))
        changed = False
        for router_id in routers:
            if router_id not in self.routers:
                self.routers[router_id] = now
                changed = True
        learned: dict[str, str | None] = {}
        for mac, s in seen.items():
            item = self.by_mac(mac)
            name = s.hostname if s.private else None
            if item is None and mac in self.known:
                learned[mac] = name
            elif item is not None and item.state == ALLOWED:
                learned[mac] = name
                self.put(replace(item, last=now, ip=s.ip or item.ip))
            elif item is not None:
                # Taken back by hand: only another decision closes it again.
                fresh = item.state == OPEN and item.decided is None
                if fresh and recognised(mac):
                    self.put(replace(item, state=ALLOWED, decided=now, last=now))
                    learned[mac] = name
                else:
                    self.put(self._seen(item, s, now))
                changed = True
            elif recognised(mac) or self._learning(s, now):
                learned[mac] = name
            else:
                self.put(self._new(s, seen, now))
                changed = True
        changed |= self.learn(learned, now)
        self._prune(now)
        return changed or before != (len(self.known), len(self.items))

    def _learning(self, s: Sighting, now: float) -> bool:
        start = self.routers.get(s.router_id or "")
        return start is None or now - start < LEARN_S

    @staticmethod
    def _seen(item: Item, s: Sighting, now: float) -> Item:
        return replace(
            item,
            last=now,
            hostname=s.hostname or item.hostname,
            ip=s.ip or item.ip,
            link=s.link,
            router=s.router,
            ssid=s.ssid,
            # A refused device that was away: the next message may come.
            told_again=(
                0.0
                if item.state == BLOCKED
                and now - item.last > RETURN_AFTER_S
                and now - (item.told_again or item.decided or now) > DAY_S
                else item.told_again
            ),
        )

    def _new(self, s: Sighting, seen: Mapping[str, Sighting], now: float) -> Item:
        if s.private and not common_name(s.hostname):
            for old in self.items.values():
                if (
                    old.state == OPEN
                    and old.private
                    and old.mac not in seen
                    and _same(old.hostname, s.hostname)
                ):
                    return self._seen(replace(old, mac=s.mac), s, now)
        guess = None
        like_blocked = False
        if s.private and s.hostname:
            like_blocked = any(
                i.state == BLOCKED and _same(i.hostname, s.hostname)
                for i in self.items.values()
            )
            if not like_blocked and not common_name(s.hostname):
                guess = next(
                    (
                        mac
                        for mac, (_day, name) in self.known.items()
                        if mac not in seen and _same(name, s.hostname)
                    ),
                    None,
                )
        return Item(
            id=secrets.token_hex(6),
            mac=s.mac,
            first=now,
            last=now,
            hostname=s.hostname,
            ip=s.ip,
            link=s.link,
            router=s.router,
            ssid=s.ssid,
            private=s.private,
            guess=guess,
            like_blocked=like_blocked,
        )

    def _prune(self, now: float) -> None:
        for item in list(self.items.values()):
            old = (
                item.state == ALLOWED and now - (item.decided or 0) > KEEP_DECIDED_S
            ) or (item.state in (OPEN, GUEST) and now - item.last > KEEP_OPEN_S)
            if old:
                del self.items[item.id]
        # A refused device stays refused; everything else makes room first.
        spare = sorted(
            (i for i in self.items.values() if i.state != BLOCKED),
            key=lambda i: (i.state == OPEN, i.last),
        )
        for item in spare[: max(0, len(self.items) - MAX_ITEMS)]:
            del self.items[item.id]
        self.messages = [m for m in self.messages if now - m[0] < DAY_S]

    # --- messages ----------------------------------------------------------------

    def due(self, now: float, *, strict: bool = False) -> list[Item]:
        """New devices to tell now; the caller sends. Marks them as told."""
        out: list[Item] = []
        keys = {key for _at, key in self.messages}
        for item in sorted(self.items.values(), key=lambda i: i.first):
            if item.state == BLOCKED and item.told_again == 0.0:
                self.put(replace(item, told_again=now))
            elif item.state == OPEN and not item.told:
                if not item.hostname and now - item.first < NAME_WAIT_S:
                    continue
                self.put(replace(item, told=True))
                if item.guess and not strict:
                    continue
                if item.private and common_name(item.hostname):
                    key = f"name:{(item.hostname or '').strip().casefold()}"
                    # A refused device that may be back is worth a second one.
                    if key in keys and not item.like_blocked:
                        continue
                    keys.add(key)
                    self.messages.append((now, key))
            else:
                continue
            if len(out) + self._told_today() >= MAX_TOLD_PER_DAY:
                continue
            out.append(self.items[item.id])
        self.messages.extend((now, "sent") for _ in out)
        return out

    def _told_today(self) -> int:
        return sum(1 for _at, key in self.messages if key == "sent")
