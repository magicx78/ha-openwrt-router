"""Writing a run's progress to disk never ends the run.

A change on a router is decided by the router and by the run in memory. What
is stored is only for the time after a restart. Until Home Assistant 2026.12
``Store.async_save`` logged a failed write; from 2027.1 it raises
(``WriteError``, ``SerializationError``). Raised in the middle of a run, that
would skip the confirmation or the take-back and leave a wrong end state. The
engines that change routers therefore store through :func:`async_save_quietly`.

No router is asked here.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.exceptions import HomeAssistantError

_LOGGER = logging.getLogger(__name__)


async def async_save_quietly(store: Any, data: Any, what: str) -> bool:
    """Store ``data``; False when the disk did not take it (logged by type).

    ``what`` names the store in the log, a fixed word of the caller.
    """
    try:
        await store.async_save(data)
    except (HomeAssistantError, OSError) as err:  # WriteError, SerializationError
        _LOGGER.warning(
            "%s could not be stored (%s); it continues, but a restart of Home "
            "Assistant would not know about it",
            what,
            type(err).__name__,
        )
        return False
    return True
