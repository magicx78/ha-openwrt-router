"""Which drift changes Home Assistant made itself (pure logic).

Every write of this integration on a router leaves one audit entry
(``heal_guard``: ``self_healing_manual.action``) with a closed action code
and its result, never an address, a name or a UCI section. A drift change
counts as **own** only if

* a successful action of that router lies after the baseline was last seen on
  the router and before the drift check, and
* the action can cause exactly this change (config, section type, option and
  the direction of the new value; see :data:`_RULES`).

A firmware update converts settings itself; it explains only changes rated
``low`` or ``medium``. Anything else is not own: a wrong "own" would hide a
foreign change, a missing one costs only a click. "Own" is a label for the
person who reads the drift; it acknowledges nothing, and the counters of the
drift stay as they are.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Any, Final

from .core_models import ChangeKind, ConfigChange

# heal_guard.EVENT_MANUAL_ACTION / ManualAction values as plain strings: the
# core does not import a module that imports the core.
EVENT_OWN_WRITE: Final = "self_healing_manual.action"

_ACTION_FIRMWARE: Final = "router.firmware"
_FIRMWARE_RISKS: Final = frozenset({"low", "medium"})
_RISK_ORDER: Final = ("critical", "high", "medium", "low")
_TRUE: Final = frozenset({"1", "yes", "on", "true", "enabled"})


def _on(value: Any) -> bool:
    return str(value).strip().lower() in _TRUE


def _off(value: Any) -> bool:
    return value is None or not _on(value)


def _any(_value: Any) -> bool:
    return True


# Action -> (config, section types, option, check of
# the new value). Option None = the whole section; "*" at the end = prefix.
# Not here: a tunnel or DDNS switched on or off changes no configuration.
_Rule = tuple[str, tuple[str, ...], str | None, Callable[[Any], bool]]
_WIFI: Final = ("wifi-iface", "wifi-device")
_FORWARD: Final = ("redirect", "rule")
_RULES: Final[dict[str, tuple[_Rule, ...]]] = {
    "wifi.enable": (("wireless", _WIFI, "disabled", _off),),
    "wifi.disable": (("wireless", _WIFI, "disabled", _on),),
    "wifi.channel": (("wireless", ("wifi-device",), "channel", _any),),
    "wifi.width": (("wireless", ("wifi-device",), "htmode", _any),),
    "wifi.password": (("wireless", ("wifi-iface",), "key", _any),),
    # missing "enabled" means on for the firewall
    "port.open": (("firewall", _FORWARD, "enabled", lambda v: v is None or _on(v)),),
    "port.close": (
        ("firewall", _FORWARD, "enabled", lambda v: v is not None and not _on(v)),
    ),
    "vpn.device_add": (("network", ("wireguard_*",), None, lambda v: v is not None),),
    "vpn.device_remove": (("network", ("wireguard_*",), None, lambda v: v is None),),
}


def _type_matches(section_type: str, wanted: tuple[str, ...]) -> bool:
    return any(
        section_type.startswith(name[:-1])
        if name.endswith("*")
        else section_type == name
        for name in wanted
    )


def _rule_explains(rule: _Rule, change: ConfigChange) -> bool:
    config, types, option, check = rule
    if change.kind is ChangeKind.REORDERED:
        return False
    return (
        change.config == config
        and change.option == option
        and _type_matches(change.section_type or "", types)
        and check(change.after)
    )


def own_actions(events: Iterable[Any]) -> frozenset[str]:
    """Action codes of the successful own writes among ``events``."""
    out: set[str] = set()
    for event in events:
        data = getattr(event, "data", None)
        if (
            str(getattr(event, "type", "")) != EVENT_OWN_WRITE
            or not isinstance(data, Mapping)
            or data.get("result") != "ok"
        ):
            continue
        out.add(str(data.get("action")))
    return frozenset(out)


def is_own_change(change: ConfigChange, actions: frozenset[str]) -> bool:
    """True if one of ``actions`` can have made exactly this change."""
    if change.kind is ChangeKind.NOT_COMPARABLE:
        return False
    for action in actions:
        if action == _ACTION_FIRMWARE and change.risk in _FIRMWARE_RISKS:
            return True
        if any(_rule_explains(rule, change) for rule in _RULES.get(action, ())):
            return True
    return False


def count_own(changes: Iterable[ConfigChange], events: Iterable[Any]) -> int:
    """How many of ``changes`` this integration made itself."""
    actions = own_actions(events)
    if not actions:
        return 0
    return sum(1 for change in changes if is_own_change(change, actions))


def highest_risk(changes: Iterable[ConfigChange]) -> str | None:
    """The most severe known risk; None if no change is rated."""
    found = {change.risk for change in changes}
    return next((risk for risk in _RISK_ORDER if risk in found), None)


__all__ = [
    "EVENT_OWN_WRITE",
    "count_own",
    "highest_risk",
    "is_own_change",
    "own_actions",
]
