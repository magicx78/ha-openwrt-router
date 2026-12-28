"""Holiday mode: the pure logic (docs/vacation-mode.md).

What is stored, which port forward is needed on the road, which news are worth
a message, and their words. No Home Assistant, no router.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final
from urllib.parse import urlsplit

from .night_model import clean_networks

MAX_PORTS: Final = 30
MAX_TARGETS: Final = 5
MAX_NEWS: Final = 100
# Shorter troubles are no news on a holiday.
ROUTER_DOWN_S: Final = 900.0
INTERNET_DOWN_S: Final = 300.0
# A phone in a busy street must not ring all day: the rest is only listed.
NEW_DEVICES_PER_DAY: Final = 10
DAY_S: Final = 86400.0
# A message that could not be sent for this long is only listed.
SEND_FOR_S: Final = 2 * DAY_S
# Without a known address from outside these count as the way in.
WEB_PORTS: Final = (443, 8123)

NEWS_INTERNET: Final = "internet"
NEWS_ROUTER_DOWN: Final = "router_down"
NEWS_ROUTER_BACK: Final = "router_back"
NEWS_ALL_DOWN: Final = "all_down"
NEWS_ALL_BACK: Final = "all_back"
NEWS_NEW_DEVICE: Final = "new_device"
NEWS_SECURITY: Final = "security"
NEWS_PORT_GONE: Final = "port_gone"
NEWS_ENDED: Final = "ended"
NEWS_TEST: Final = "test"

BLOCK_REMOTE: Final = "home_assistant"
BLOCK_ROUTER: Final = "router"
BLOCK_CERTIFICATE: Final = "certificate"
# Certificates for the way in are often renewed over this port.
CERTIFICATE_PORT: Final = 80


@dataclass(frozen=True)
class PortRef:
    """One port forward of one router; the name is for texts only."""

    entry_id: str
    key: str
    name: str = ""

    def to_dict(self) -> dict[str, str]:
        """The store form."""
        return {"entry_id": self.entry_id, "key": self.key, "name": self.name}


def port_from(raw: Any) -> PortRef | None:
    """A port forward from the store or the panel."""
    if not isinstance(raw, Mapping):
        return None
    entry_id, key, name = raw.get("entry_id"), raw.get("key"), raw.get("name")
    if not (isinstance(entry_id, str) and 0 < len(entry_id) <= 64):
        return None
    if not (isinstance(key, str) and 0 < len(key) <= 64):
        return None
    return PortRef(entry_id, key, name[:80] if isinstance(name, str) else "")


def clean_ports(raw: Any) -> tuple[PortRef, ...] | None:
    """The chosen port forwards, None when unusable."""
    if not isinstance(raw, list | tuple) or len(raw) > MAX_PORTS:
        return None
    found = [port_from(item) for item in raw]
    if any(item is None for item in found):
        return None
    return tuple({(p.entry_id, p.key): p for p in found if p}.values())


def clean_targets(raw: Any) -> tuple[str, ...] | None:
    """Where messages go: ``service:<name>`` or ``entity:<entity id>``."""
    if not isinstance(raw, list | tuple) or len(raw) > MAX_TARGETS:
        return None
    for item in raw:
        if not isinstance(item, str) or len(item) > 200:
            return None
        kind, _, name = item.partition(":")
        if kind not in ("service", "entity") or not name:
            return None
    return tuple(dict.fromkeys(raw))


@dataclass(frozen=True)
class VacationConfig:
    """What the user chose; kept for the next holiday."""

    networks: tuple[str, ...] = ()
    ports: tuple[PortRef, ...] = ()
    notify: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """The store form."""
        return {
            "networks": list(self.networks),
            "ports": [p.to_dict() for p in self.ports],
            "notify": list(self.notify),
        }


def config_from(raw: Any) -> VacationConfig | None:
    """The stored choice, None when there is none yet."""
    if not isinstance(raw, Mapping):
        return None
    networks = clean_networks(raw.get("networks"))
    ports = clean_ports(raw.get("ports"))
    notify = clean_targets(raw.get("notify"))
    return VacationConfig(networks or (), ports or (), notify or ())


@dataclass
class News:
    """One thing worth telling, and who still has to hear of it."""

    at: float
    kind: str
    data: dict[str, Any] = field(default_factory=dict)
    pending: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """The store form."""
        return {
            "at": self.at,
            "kind": self.kind,
            "data": self.data,
            "pending": list(self.pending),
        }


def news_from(raw: Any) -> News | None:
    """News from the store."""
    if not isinstance(raw, Mapping) or not isinstance(raw.get("kind"), str):
        return None
    if (at := number(raw.get("at"))) is None:
        return None
    data = raw.get("data")
    return News(
        at,
        raw["kind"],
        dict(data) if isinstance(data, Mapping) else {},
        clean_targets(raw.get("pending")) or (),
    )


def number(value: Any) -> float | None:
    """A finite moment, else None."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if 0 <= value < 1e12 else None


def outside_port(url: str | None) -> int | None:
    """The port of Home Assistant's address from outside."""
    try:
        parts = urlsplit(url or "")
        if not parts.hostname:
            return None
        return parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError:
        return None


def port_block(
    row: Mapping[str, Any], own_ip: str | None, external_url: str | None
) -> str | None:
    """Why a port forward stays open during the holiday, None = may close.

    Rules let traffic into the router itself, that is where a VPN comes in.
    A forward to Home Assistant, or on the port its outside address uses
    (perhaps over a proxy on another device), is the way back home.
    """
    if row.get("kind") != "redirect":
        return BLOCK_ROUTER
    target = [str(ip).split("/")[0] for ip in row.get("to") or ()]
    if not target:
        return BLOCK_ROUTER
    if own_ip is None or own_ip in target:
        return BLOCK_REMOTE
    ranges = row.get("ports")
    if not ranges:
        return BLOCK_REMOTE  # every port, that one too
    wanted = outside_port(external_url)
    ways = WEB_PORTS if wanted is None else (wanted,)
    if any(low <= port <= high for low, high in ranges for port in ways):
        return BLOCK_REMOTE
    if any(low <= CERTIFICATE_PORT <= high for low, high in ranges):
        return BLOCK_CERTIFICATE
    return None


def one_per_phone(
    found: list[dict[str, str]], twins: Mapping[str, str], chosen: tuple[str, ...]
) -> list[dict[str, str]]:
    """Each phone once: ``twins`` maps an entity target to its service target.

    A stored choice stays the one that is shown, as long as it exists. Two devices with the same
    name get a number, else nobody can tell the rows apart.
    """
    exists = {item["id"] for item in found}
    kept = exists.intersection(chosen)
    hidden = {
        entity if service in kept and entity not in kept else service
        for entity, service in twins.items()
    }
    rows, seen = [], {}
    for item in found:
        if item["id"] in hidden and item["id"] not in chosen:
            continue
        name = item["name"]
        seen[name] = seen.get(name, 0) + 1
        rows.append(
            item if seen[name] == 1 else {**item, "name": f"{name} #{seen[name]}"}
        )
    return rows


def minutes(seconds: float) -> int:
    """Rounded up, at least one."""
    return max(1, int(-(-seconds // 60)))


# --- words of the messages ------------------------------------------------------


def _clock(value: Any, tz: Any) -> str:
    at = number(value)
    if at is None:
        return "?"
    return datetime.fromtimestamp(at, tz).strftime("%d.%m. %H:%M")


_TEXT: Final[dict[str, dict[str, tuple[str, str]]]] = {
    "de": {
        NEWS_INTERNET: (
            "Internet war weg",
            (
                "Zu Hause war das Internet ab {since} etwa {minutes} min weg. "
                "Jetzt geht es wieder."
            ),
        ),
        NEWS_ROUTER_DOWN: (
            "Router antwortet nicht",
            (
                "{router} antwortet seit {since} nicht. Der Rest deines Netzes "
                "läuft vielleicht weiter."
            ),
        ),
        NEWS_ROUTER_BACK: (
            "Router läuft wieder",
            "{router} antwortet wieder, nach etwa {minutes} min.",
        ),
        NEWS_ALL_DOWN: (
            "Kein Router antwortet",
            "Home Assistant erreicht seit {since} keinen Router mehr.",
        ),
        NEWS_ALL_BACK: (
            "Router antworten wieder",
            "Home Assistant erreicht deine Router wieder, nach etwa {minutes} min.",
        ),
        NEWS_NEW_DEVICE: (
            "Neues Gerät im WLAN",
            (
                "{device} ist zum ersten Mal in deinem Netz: WLAN {ssid} an {router}. "
                "Erwartest du niemanden, sieh in Home Assistant nach."
            ),
        ),
        NEWS_SECURITY: (
            "Sicherheit: bitte ansehen",
            "{title}. Einzelheiten stehen in Home Assistant unter „Sicherheit“.",
        ),
        NEWS_PORT_GONE: (
            "Portfreigabe nicht gefunden",
            (
                "Die Freigabe „{name}“ an {router} gibt es nicht mehr. Sie wurde "
                "nicht wieder geöffnet."
            ),
        ),
        NEWS_ENDED: (
            "Urlaubsmodus ist aus",
            (
                "Dein Netz wird wieder wie vorher eingestellt. Internet-Ausfälle: "
                "{internet}, Router-Ausfälle: {routers}, neue Geräte: {devices}, "
                "Sicherheitshinweise: {security}."
            ),
        ),
        NEWS_TEST: (
            "Probe vom Urlaubsmodus",
            "Diese Nachricht ist angekommen. So meldet sich dein Netz im Urlaub.",
        ),
    },
    "en": {
        NEWS_INTERNET: (
            "Internet was down",
            (
                "The internet at home was down from {since} for about {minutes} min. "
                "It works again."
            ),
        ),
        NEWS_ROUTER_DOWN: (
            "Router does not answer",
            (
                "{router} has not answered since {since}. The rest of your network "
                "may still work."
            ),
        ),
        NEWS_ROUTER_BACK: (
            "Router works again",
            "{router} answers again, after about {minutes} min.",
        ),
        NEWS_ALL_DOWN: (
            "No router answers",
            "Home Assistant has not reached any router since {since}.",
        ),
        NEWS_ALL_BACK: (
            "Routers answer again",
            "Home Assistant reaches your routers again, after about {minutes} min.",
        ),
        NEWS_NEW_DEVICE: (
            "New device in the Wi-Fi",
            (
                "{device} is in your network for the first time: Wi-Fi {ssid} at "
                "{router}. If you expect nobody, look in Home Assistant."
            ),
        ),
        NEWS_SECURITY: (
            "Security: please have a look",
            (
                "Security Center has a new serious hint. Details are in Home "
                "Assistant under “Security”."
            ),
        ),
        NEWS_PORT_GONE: (
            "Port forward not found",
            (
                "The port forward “{name}” at {router} no longer exists. It was not "
                "opened again."
            ),
        ),
        NEWS_ENDED: (
            "Holiday mode is off",
            (
                "Your network is being set back to how it was. Internet outages: "
                "{internet}, router outages: {routers}, new devices: {devices}, "
                "security hints: {security}."
            ),
        ),
        NEWS_TEST: (
            "Test from holiday mode",
            "This message arrived. This is how your network reports on holiday.",
        ),
    },
}


class _Known(dict[str, Any]):
    def __missing__(self, key: str) -> str:
        return "?"


def message(news: News, language: str, tz: Any) -> tuple[str, str]:
    """Title and text of a message, German or English."""
    german = str(language).lower().startswith("de")
    texts = _TEXT["de" if german else "en"]
    title, text = texts.get(news.kind, texts[NEWS_SECURITY])
    known = _Known({k: "?" if v is None else v for k, v in news.data.items()})
    if "since" in known:
        known["since"] = _clock(news.data["since"], tz)
    if not news.data.get("device"):
        known["device"] = (
            "Ein Gerät ohne Namen" if german else "A device without a name"
        )
    return title, text.format_map(known)


def summary(news: list[News], start: float, end: float) -> dict[str, Any]:
    """The look back after the holiday."""

    def count(*kinds: str) -> int:
        return sum(1 for n in news if n.kind in kinds)

    return {
        "from": start,
        "to": end,
        "internet": count(NEWS_INTERNET),
        "routers": count(NEWS_ROUTER_DOWN, NEWS_ALL_DOWN),
        "devices": count(NEWS_NEW_DEVICE),
        "security": count(NEWS_SECURITY),
    }
