"""Do WireGuard and DDNS (DuckDNS) work? Pure logic on the last poll, no I/O.

Three answers per service: it runs, it was switched off, or it has a problem
(docs/remote-access.md). Off and problem are told apart by what the router
itself says: netifd's ``autostart`` of an interface, and whether procd still
keeps an instance of a DDNS entry. What the router does not say is None.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Final

RUNNING: Final = "running"
PROBLEM: Final = "problem"
OFF: Final = "off"
STATES: Final = [RUNNING, PROBLEM, OFF]

# reasons of a problem
NOT_UP: Final = "not_up"  # the interface should run and does not
CRASHED: Final = "crashed"  # procd gave the updater up
NEVER_ACCEPTED: Final = "never_accepted"  # no accepted update since the start
OVERDUE: Final = "overdue"  # the regular update did not happen
TRANSFER: Final = "transfer_failed"  # the last question or update failed
WRONG_ADDRESS: Final = "wrong_address"  # the name points at another line
PRIVATE_ADDRESS: Final = "private_address"  # the name got a home address
NO_ANSWER: Final = "no_answer"  # behind a port forward nothing answers any more

DDNS_SERVICE: Final = "ddns"
# A router that just started has not reached the provider yet.
START_GRACE_S: Final = 1800
OVERDUE_SLACK_S: Final = 6 * 3600


@dataclass(frozen=True, slots=True)
class ServiceState:
    """``state`` is one of STATES or None (not known)."""

    state: str | None
    reason: str | None = None


UNKNOWN_STATE: Final = ServiceState(None)


def combine(states: Iterable[ServiceState]) -> ServiceState:
    """One state for several entries: a problem wins, then running, then off."""
    found = list(states)
    for wanted in STATES[1], STATES[0]:
        for item in found:
            if item.state == wanted:
                return item
    if found and all(item.state == OFF for item in found):
        return ServiceState(OFF)
    return UNKNOWN_STATE


# --- WireGuard ------------------------------------------------------------------


def tunnels(data: Any) -> dict[str, ServiceState]:
    """WireGuard interface -> state, from the last poll."""
    found = {}
    for row in getattr(data, "network_interfaces", None) or []:
        if not isinstance(row, Mapping) or row.get("proto") != "wireguard":
            continue
        name = row.get("logical_name")
        if not isinstance(name, str) or not name:
            continue
        if row.get("status") == "up":
            found[name] = ServiceState(RUNNING)
        elif row.get("autostart") is True:
            found[name] = ServiceState(PROBLEM, NOT_UP)
        else:
            found[name] = ServiceState(OFF)
    return found


# --- DDNS -----------------------------------------------------------------------


def ddns_entries(data: Any) -> list[Mapping[str, Any]]:
    """The DDNS entries that are set up and enabled on the router."""
    return [
        entry
        for entry in getattr(data, "ddns_status", None) or []
        if isinstance(entry, Mapping) and entry.get("enabled") is True
    ]


def _is_example(entry: Mapping[str, Any]) -> bool:
    """The entries every router with ddns-scripts has from the start."""
    return entry.get("domain") in (None, "", "yourhost.example.com")


def ddns_known(data: Any) -> list[Mapping[str, Any]]:
    """The entries somebody set up, also those that are switched off."""
    return [
        entry
        for entry in getattr(data, "ddns_status", None) or []
        if isinstance(entry, Mapping)
        and (entry.get("enabled") is True or not _is_example(entry))
    ]


def ddns_service_name(data: Any) -> str:
    """Name of the service; entries that are off count only without others."""
    return ddns_name(ddns_entries(data) or ddns_known(data))


def ddns_name(entries: Iterable[Mapping[str, Any]]) -> str:
    """ "DuckDNS" when every entry uses it, else the general word."""
    names = {str(e.get("service_name") or "").lower() for e in entries}
    return "DuckDNS" if names and names <= {"duckdns.org"} else "DynDNS"


def _instances(data: Any) -> Mapping[str, Any] | None:
    """procd's instances of the DDNS service; None = procd did not say."""
    services = getattr(data, "service_instances", None)
    if not isinstance(services, Mapping):
        return None
    found = services.get(DDNS_SERVICE)
    return found if isinstance(found, Mapping) else {}


def ddns_entry_state(
    entry: Mapping[str, Any],
    data: Any,
    now: float,
    addresses: Mapping[str, str] | None = None,
) -> ServiceState:
    """One entry; ``addresses``: remote_address.address_reasons."""
    if entry.get("enabled") is not True:
        return ServiceState(OFF)
    instances = _instances(data)
    # force_interval 0: the updater runs once and ends, that is no crash.
    force = entry.get("force_s")
    once = force == 0
    if instances is not None:
        instance = instances.get(str(entry.get("section")))
        if not isinstance(instance, Mapping):
            return ServiceState(OFF)
        if instance.get("running") is not True and not once:
            return ServiceState(PROBLEM, CRASHED)
    if entry.get("status") == "error":
        return ServiceState(PROBLEM, TRANSFER)
    uptime = getattr(data, "uptime", None)
    if (
        entry.get("never_updated") is True
        and isinstance(uptime, int | float)
        and uptime > START_GRACE_S
    ):
        return ServiceState(PROBLEM, NEVER_ACCEPTED)
    last = entry.get("last_update")
    if (
        isinstance(last, int | float)
        and isinstance(force, int)
        and force > 0
        and now - last > force + OVERDUE_SLACK_S
    ):
        return ServiceState(PROBLEM, OVERDUE)
    if (reason := (addresses or {}).get(str(entry.get("section")))) is not None:
        return ServiceState(PROBLEM, reason)
    if instances is None and entry.get("status") != "ok":
        return UNKNOWN_STATE
    return ServiceState(RUNNING)


def ddns_state(
    data: Any, now: float, addresses: Mapping[str, str] | None = None
) -> ServiceState:
    """All entries together."""
    return combine(ddns_entry_state(e, data, now, addresses) for e in ddns_known(data))
