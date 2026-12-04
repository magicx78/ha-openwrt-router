"""Storm event and Repairs issues R1-R3 of a managed switch (1.55.0).

``SwitchAlerts.async_update`` runs on every coordinator update (wired in
``switch_setup``) and reads only the snapshot (contract 7.11). Nothing here
polls the switch.

Event ``openwrt_router_switch_storm_event`` (``hass.bus``), fired when a
port's storm state changes between True and False (``None`` in between
changes nothing; a first known True after start-up is a "started")::

    {"entry_id", "type": "started" | "ended", "if_index", "port",
     "kinds", "rate_pps": {"broadcast", "multicast"},
     "thresholds": {"broadcast", "multicast"}}

No MAC, no community, no address.

Repairs issues (not fixable, not persistent, ``issues.async_raise_issue``):

* R1 ``switch_no_loop_protection_<entry>``: ``protection.no_loop_protection``
* R2 ``switch_loop_detected_<entry>``: ``protection.loop_detected``
* R3 ``switch_private_poll_suspended_<entry>``: a private kind "suspended"

True opens (or updates) the issue, False clears it, ``None`` (unknown)
changes nothing. ``async_clear`` clears all three (entry unload). Event name
and issue ids live here, not in ``const.py`` (plan decision D3).
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any, Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir

from .issues import async_clear_issue, async_raise_issue
from .switch_entities import port_label

_LOGGER = logging.getLogger(__name__)

STORM_EVENT: Final = "openwrt_router_switch_storm_event"
ISSUE_NO_LOOP_PROTECTION: Final = "switch_no_loop_protection"
ISSUE_LOOP_DETECTED: Final = "switch_loop_detected"
ISSUE_PRIVATE_SUSPENDED: Final = "switch_private_poll_suspended"
ISSUE_KEYS: Final = (
    ISSUE_NO_LOOP_PROTECTION,
    ISSUE_LOOP_DETECTED,
    ISSUE_PRIVATE_SUSPENDED,
)
_NONE: Final = "-"


def alert_issue_id(key: str, entry_id: str) -> str:
    """Issue id of one of the three switch alerts."""
    return f"{key}_{entry_id}"


def _map(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _number(value: Any) -> float | None:
    return float(value) if type(value) in (int, float) else None


class SwitchAlerts:
    """Turns snapshot changes into the storm event and the R1-R3 issues."""

    def __init__(self, hass: HomeAssistant, entry_id: str, title: str) -> None:
        self._hass = hass
        self._entry_id = entry_id
        self._title = title
        self._storm: dict[int, tuple[bool, list[str]]] = {}  # last known state
        self._open: set[str] = set()

    @callback
    def async_update(self, data: Any) -> None:
        """Look at a new snapshot."""
        if not isinstance(data, Mapping):
            return
        self._storm_events(data)
        protection = _map(data.get("protection"))
        self._sync(
            ISSUE_NO_LOOP_PROTECTION,
            protection.get("no_loop_protection"),
            {},
        )
        loop_ports = [
            i for i in protection.get("loop_if_indexes") or [] if type(i) is int
        ]
        self._sync(
            ISSUE_LOOP_DETECTED,
            protection.get("loop_detected"),
            self._loop_placeholders(data, loop_ports),
        )
        kinds = _map(protection.get("kinds"))
        suspended = sorted(k for k, v in kinds.items() if v == "suspended")
        if kinds and _map(data.get("fdb")).get("status") == "suspended":
            suspended.append("fdb")  # 1.57.0: MAC table (contract 7.12)
        self._sync(
            ISSUE_PRIVATE_SUSPENDED,
            bool(suspended) if kinds else None,
            {"kinds": ", ".join(suspended) or _NONE},
        )

    @callback
    def async_clear(self) -> None:
        """Clear every open issue (entry unload)."""
        for key in list(self._open):
            async_clear_issue(self._hass, alert_issue_id(key, self._entry_id))
        self._open.clear()

    # -- internals ---------------------------------------------------------------

    def _sync(self, key: str, state: Any, placeholders: dict[str, str]) -> None:
        if state is True:
            async_raise_issue(
                self._hass,
                alert_issue_id(key, self._entry_id),
                key,
                ir.IssueSeverity.WARNING,
                {"switch": self._title, **placeholders},
            )
            self._open.add(key)
        elif state is False and key in self._open:
            async_clear_issue(self._hass, alert_issue_id(key, self._entry_id))
            self._open.discard(key)

    @staticmethod
    def _loop_placeholders(
        data: Mapping[str, Any], indexes: list[int]
    ) -> dict[str, str]:
        ports = {
            p.get("if_index"): p
            for p in data.get("ports") or []
            if isinstance(p, Mapping)
        }
        looped: list[str] = []
        blocked: list[str] = []
        for index in indexes:
            port = ports.get(index)
            label = port_label(port) if port is not None else str(index)
            looped.append(label)
            prot = _map(port.get("protection")) if port is not None else {}
            if prot.get("blocked") is True or prot.get("ld_mode") == "port_based":
                blocked.append(label)
        return {
            "ports": ", ".join(looped) or _NONE,
            "blocked_ports": ", ".join(blocked) or _NONE,
        }

    def _storm_events(self, data: Mapping[str, Any]) -> None:
        for port in data.get("ports") or []:
            if not isinstance(port, Mapping) or type(port.get("if_index")) is not int:
                continue
            index = port["if_index"]
            storm = _map(port.get("storm"))
            active = storm.get("active")
            if not isinstance(active, bool):
                continue  # unknown changes nothing
            before = self._storm.get(index)
            kinds = [k for k in storm.get("kinds") or [] if isinstance(k, str)]
            if active:
                self._storm[index] = (True, kinds or (before[1] if before else []))
            else:
                self._storm[index] = (False, [])
            if (before is None and not active) or (
                before is not None and before[0] == active
            ):
                continue
            ended_kinds = before[1] if before is not None else []
            thresholds = _map(storm.get("thresholds"))
            payload = {
                "entry_id": self._entry_id,
                "type": "started" if active else "ended",
                "if_index": index,
                "port": port_label(port),
                "kinds": kinds if active else ended_kinds,
                "rate_pps": {
                    "broadcast": _number(port.get("in_bcast_pps")),
                    "multicast": _number(port.get("in_mcast_pps")),
                },
                "thresholds": {
                    "broadcast": _number(thresholds.get("broadcast")),
                    "multicast": _number(thresholds.get("multicast")),
                },
            }
            _LOGGER.info(
                "Switch %s: storm %s on port %s",
                self._title,
                payload["type"],
                payload["port"],
            )
            self._hass.bus.async_fire(STORM_EVENT, payload)
