"""Network light: green, yellow or red, the rules (pure, docs/network-light.md).

Red means one thing only: there is no internet at home. Yellow: the internet
works, something else needs a look. Green: a measurement says it is fine.
Without a measurement there is no colour (None).

:func:`assess` judges this moment, :class:`Board` decides what is shown: a
short dropout changes nothing.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

GREEN: Final = "green"
YELLOW: Final = "yellow"
RED: Final = "red"
COLOURS: Final = (GREEN, YELLOW, RED)

# How long something must be wrong before the light says so.
WORSE_S: Final = 120.0
# How long it must be better before the light says so.
BETTER_S: Final = 60.0
# How long the last colour stays without any new measurement.
KEEP_S: Final = 600.0
# "Slow" needs this long, and must be slow for this line too.
SLOW_S: Final = 300.0
SLOW_MS: Final = 100.0
SLOW_FACTOR: Final = 2.0

# What the internet log says now; anything else is not known.
_WORKS: Final = ("online", "unclear")


@dataclass(frozen=True)
class Facts:
    """What the integration knows right now."""

    routers: tuple[str, ...] = ()
    # Routers that do not answer; ``main`` are those with the internet line.
    down: tuple[str, ...] = ()
    main: tuple[str, ...] = ()
    # Routers Home Assistant may not log in to: nothing is known about them.
    refused: tuple[str, ...] = ()
    # Code of the internet log, "online" or None, and since when.
    internet: str | None = None
    internet_since: float | None = None
    # Every Wi-Fi network is off although one was on before.
    wifi_off: bool = False
    slow: bool = False


@dataclass(frozen=True)
class Finding:
    """One judgement; ``since`` is when the trouble really began."""

    colour: str
    reason: str
    routers: tuple[str, ...] = ()
    since: float | None = None


def _internet(facts: Facts) -> Finding | None:
    """Is the internet gone? None: it works or nobody knows."""
    code, since = facts.internet, facts.internet_since
    all_down = len(facts.down) == len(facts.routers) > 0
    if code == "wan":
        return Finding(RED, "line_down", since=since)
    if code == "no_answer":
        return Finding(RED, "no_answer", since=since)
    if code == "unreachable" or (all_down and code is None):
        if all_down and len(facts.routers) > 1:
            return Finding(RED, "all_routers_down", facts.down, since)
        return Finding(RED, "main_down", facts.main or facts.down, since)
    if code == "restart":
        return Finding(YELLOW, "main_restart", facts.main, since)
    return None


def assess(facts: Facts) -> Finding | None:
    """The judgement of this moment; None: nothing measured."""
    if not facts.routers:
        return None
    if (gone := _internet(facts)) is not None:
        return gone
    if facts.down:
        return Finding(YELLOW, "router_down", facts.down)
    if facts.wifi_off:
        return Finding(YELLOW, "wifi_off")
    if facts.refused:
        return Finding(YELLOW, "router_refused", facts.refused)
    if facts.slow:
        return Finding(YELLOW, "slow")
    if facts.internet in _WORKS:
        return Finding(GREEN, "ok")
    return None


def untested(facts: Facts) -> bool:
    """The line is up, but the internet test never worked here: no proof."""
    return facts.internet == "no_test"


def is_slow(ms: float | None, usual_ms: float | None) -> bool:
    """Slower than 100 ms and than twice what is normal on this line."""
    return ms is not None and ms > max(SLOW_MS, SLOW_FACTOR * (usual_ms or 0.0))


class Board:
    """What the light shows. Feed :meth:`step` regularly."""

    def __init__(self) -> None:
        self.shown: Finding | None = None
        self.shown_since: float | None = None
        self._known_at: float | None = None
        # direction of the change that waits (+1 worse, -1 better) and its start
        self._waiting: tuple[int, float] | None = None

    def restore(self, colour: Any, reason: Any, routers: Any, since: Any) -> None:
        """A problem shown before a restart stays until something is measured.

        Green is not restored: nobody looked in the meantime.
        """
        if self.shown is None and colour in (YELLOW, RED) and isinstance(reason, str):
            names = routers if isinstance(routers, (list, tuple)) else ()
            self.shown = Finding(colour, reason, tuple(str(n) for n in names))
            self.shown_since = since if isinstance(since, float) else None

    def _show(self, finding: Finding | None, since: float | None) -> None:
        if finding is None or self.shown is None or finding.colour != self.shown.colour:
            self.shown_since = since
        self.shown = finding
        self._waiting = None

    def step(
        self, finding: Finding | None, now: float, calm: bool = False
    ) -> Finding | None:
        """Take the judgement of ``now``; returns what is shown.

        ``calm``: there is no finding because nothing is wrong, and nothing
        proves that all is well. A trouble then ends without a colour.
        """
        if self._known_at is None or now < self._known_at:
            self._known_at = now
        if finding is None and calm and self.shown is not None:
            self._known_at = now
            if self._waiting is None or self._waiting[0] != -1:
                self._waiting = (-1, now)
            if now - self._waiting[1] >= BETTER_S:
                self._show(None, None)
            return self.shown
        if finding is None:
            self._waiting = None
            if now - self._known_at >= KEEP_S:
                self._show(None, None)
            return self.shown
        if now - self._known_at >= KEEP_S:
            self._show(None, None)  # nobody asked for a long time
        self._known_at = now
        rank = COLOURS.index(finding.colour)
        old = COLOURS.index(self.shown.colour) if self.shown is not None else 0
        if rank == old:
            # Same colour: the reason may change, the light does not. The first
            # green is shown at once.
            self._show(finding, now)
            return self.shown
        way = 1 if rank > old else -1
        if self._waiting is None or self._waiting[0] != way:
            self._waiting = (way, now)
        begun = self._waiting[1]
        if way > 0 and finding.since is not None:
            begun = min(begun, finding.since)
        if now - begun >= (WORSE_S if way > 0 else BETTER_S):
            self._show(finding, begun)
        return self.shown


_TEXTS: Final[Mapping[str, tuple[str, str]]] = {
    "ok": (
        "Alles in Ordnung: Das Internet läuft und alle Router antworten.",
        "All is well: the internet works and every router answers.",
    ),
    "line_down": (
        "Kein Internet: Der Hauptrouter hat keine Verbindung zum Anbieter.",
        "No internet: the main router has no connection to the provider.",
    ),
    "no_answer": (
        "Kein Internet: Aus dem Internet kommt keine Antwort.",
        "No internet: nothing on the internet answers.",
    ),
    "main_down": (
        "Kein Internet: Der Hauptrouter antwortet nicht ({names}).",
        "No internet: the main router does not answer ({names}).",
    ),
    "all_routers_down": (
        "Kein Internet: Kein Router antwortet.",
        "No internet: no router answers.",
    ),
    "main_restart": (
        "Der Hauptrouter startet gerade neu.",
        "The main router is restarting.",
    ),
    "router_down": (
        "Ein Teil des Netzes fehlt, keine Antwort von: {names}.",
        "Part of the network is missing, no answer from: {names}.",
    ),
    "wifi_off": (
        "Das WLAN ist auf allen Routern ausgeschaltet.",
        "Wi-Fi is switched off on every router.",
    ),
    "router_refused": (
        "Home Assistant kann sich nicht anmelden und daher nicht prüfen: {names}.",
        "Home Assistant cannot log in and so cannot check: {names}.",
    ),
    "slow": (
        "Das Internet reagiert langsamer als sonst.",
        "The internet responds more slowly than usual.",
    ),
}
REASONS: Final = tuple(_TEXTS)


def message(finding: Finding | None, language: str) -> str | None:
    """The reason as one sentence, German or English."""
    if finding is None or finding.reason not in _TEXTS:
        return None
    text = _TEXTS[finding.reason][0 if language.lower().startswith("de") else 1]
    names = ", ".join(finding.routers)
    if not names:
        return text.replace(" ({names})", "").replace("{names}", "?")
    return text.replace("{names}", names)
