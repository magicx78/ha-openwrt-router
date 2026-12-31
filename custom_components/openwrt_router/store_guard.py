"""Writing a run's progress to disk never ends the run.

A change on a router is decided by the router and by the run in memory. What
is stored is only for the time after a restart. Until Home Assistant 2026.12
``Store.async_save`` logged a failed write; from 2027.1 it raises
(``WriteError``, ``SerializationError``). Raised in the middle of a run, that
would skip the confirmation or the take-back and leave a wrong end state. The
engines that change routers therefore store through :func:`async_save_quietly`.

Port forwards, VPN devices and "open for a time" keep a record next to the
router instead of a run, and for them the moment decides:

- :func:`async_save_surely` *before* the router is touched, for a record that
  is the way back. It raises :class:`NotStoredError`; the caller then leaves
  the router alone.
- :func:`async_save_or_later` *after* the router changed. The router's answer
  stays the answer, the write is tried once more later.

Until 2026.12 Home Assistant hides a failed write, so there nothing can be
refused and nothing needs a second try.

No router is asked here.
"""

from __future__ import annotations

import copy
import logging
from typing import Any, Final

from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

RETRY_S: Final = 60


class NotStoredError(HomeAssistantError):
    """A record that had to be on disk before a change is not; nothing changed."""

    def __init__(self) -> None:
        """Carry the words for a switch or an action."""
        super().__init__(translation_domain=DOMAIN, translation_key="not_stored")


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


async def async_save_or_later(store: Any, data: Any, what: str) -> bool:
    """Store ``data`` after a change; a refused write is tried once more.

    The second try writes what was meant now, unless something newer was
    stored meanwhile. Home Assistant logs it if that fails as well.
    """
    if await async_save_quietly(store, data, what):
        return True
    kept = copy.deepcopy(data)  # written from another thread later
    store.async_delay_save(lambda: kept, RETRY_S)
    return False


async def async_save_surely(store: Any, data: Any, what: str) -> None:
    """Store ``data`` before a change, or raise :class:`NotStoredError`."""
    try:
        await store.async_save(data)
    except (HomeAssistantError, OSError) as err:  # WriteError, SerializationError
        _LOGGER.warning(
            "%s could not be stored (%s); nothing was changed on the router",
            what,
            type(err).__name__,
        )
        raise NotStoredError from None
