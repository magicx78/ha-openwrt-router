"""Audit entries of Network Intelligence (only the fleet maintenance so far).

``intelligence/settings`` starts, moves and ends the maintenance of the whole
fleet; each of these writes one entry to the audit log of the enterprise
core: who (user id, a pseudonym on the bus and in diagnostics), when, the
scope and the duration. Codes, times and seconds only. Without a running
core the maintenance still applies; the missing entry is logged.
"""

from __future__ import annotations

import logging
from typing import Any, Final

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

MODULE: Final = "network_intelligence"
EVENT_PREFIX: Final = "network_intelligence."
EVENT_MAINTENANCE_SET: Final = "network_intelligence.maintenance_set"
EVENT_MAINTENANCE_ENDED: Final = "network_intelligence.maintenance_ended"
SCOPE_FLEET: Final = "fleet"


def fleet_maintenance_event(
    before: float | None, after: float | None, now: float
) -> tuple[str, dict[str, Any]] | None:
    """Event type and data of a change of ``fleet_until`` (epoch s), or None.

    None: nothing changed for the fleet (same end, or no maintenance ran
    before and none runs now). Floats only: an integer beyond 64 bit would
    make the audit store unwritable.
    """
    was_until = float(before) if before is not None and before > now else None
    until = float(after) if after is not None and after > now else None
    if until == was_until:
        return None
    if until is not None:
        return EVENT_MAINTENANCE_SET, {
            "scope": SCOPE_FLEET,
            "until": until,
            "duration_s": round(until - now, 0),
            # the end it replaces (None: no maintenance was running)
            "previous_until": was_until,
        }
    return EVENT_MAINTENANCE_ENDED, {
        "scope": SCOPE_FLEET,
        "planned_until": was_until,
        "remaining_s": round((was_until or now) - now, 0),
    }


async def async_audit_fleet_maintenance(
    hass: HomeAssistant,
    user_id: str | None,
    before: float | None,
    after: float | None,
    now: float,
) -> None:
    """Write the audit entry of a fleet maintenance change; never raises."""
    change = fleet_maintenance_event(before, after, now)
    if change is None:
        return
    event_type, data = change
    try:
        from .config_api import async_get_configuration_api
        from .core_models import Actor, ActorKind, EventResult

        api = await async_get_configuration_api(hass, 1)
        # Registered for this one entry: nothing to follow when the core restarts.
        unregister = api.register_event_prefix(EVENT_PREFIX, module=MODULE)
        try:
            api.emit(
                event_type,
                source=MODULE,
                result=EventResult.SUCCESS,
                actor=Actor(kind=ActorKind.USER, user_id=user_id, module=MODULE),
                data=data,
            )
        finally:
            unregister()
    except Exception as err:  # noqa: BLE001 - the maintenance itself is applied
        _LOGGER.warning(
            "Fleet maintenance changed, audit entry not written (%s)",
            type(err).__name__,
        )
