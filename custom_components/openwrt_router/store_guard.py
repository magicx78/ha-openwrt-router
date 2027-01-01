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

Until 2026.12 Home Assistant hides a failed write, and while it stops it
only notes a write for later. A call that returns is therefore no proof. Both
helpers read the file again and compare it with what was meant: only what is
on disk counts as stored. A store that cannot be read back counts as not
stored.

After a refused write the file may hold anything, and Home Assistant may
still have the refused data noted for its last write. ``in_force`` is asked
then for what really holds and that is written later, so a state nobody
acted on never comes back.

No router is asked here.
"""

from __future__ import annotations

import copy
import json
import logging
from collections.abc import Callable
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


_NOTHING: Final = object()  # no file, another key, not readable


def _read_store_file(path: Any) -> Any:
    """The whole file at ``path`` as Home Assistant wrote it (executor).

    Module-level so tests on invented disks can swap it.
    """
    if not isinstance(path, str) or not path:
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


async def _async_on_disk(store: Any) -> Any:
    """The data in the store's file right now; ``_NOTHING`` when unknown.

    Never from a cache: ``Store.async_load`` answers a noted write from memory.
    """
    hass, path = getattr(store, "hass", None), getattr(store, "path", None)
    if hass is None or not isinstance(path, str):
        return _NOTHING
    raw = await hass.async_add_executor_job(_read_store_file, path)
    if not isinstance(raw, dict) or raw.get("key") != getattr(store, "key", None):
        return _NOTHING
    return raw.get("data", _NOTHING)


NOTHING: Final = _NOTHING  # what :func:`async_on_disk` gives when nobody knows


async def async_on_disk(store: Any) -> Any:
    """For other modules: the data in the store's file now, or ``NOTHING``."""
    return await _async_on_disk(store)


async def _async_proven(store: Any, data: Any) -> bool:
    """Whether exactly ``data`` is in the store's file."""
    try:
        found = await _async_on_disk(store)
    except Exception as err:  # noqa: BLE001 - unknown is not stored
        _LOGGER.debug("A store was not read back (%s)", type(err).__name__)
        return False
    return found is not _NOTHING and found == json.loads(json.dumps(data))


def _write_later(store: Any, data_func: Callable[[], Any]) -> None:
    """Note a write of what holds; it also replaces a refused one that waits."""
    store.async_delay_save(data_func, RETRY_S)


async def async_save_or_later(
    store: Any, data: Any, what: str, in_force: Callable[[], Any] | None = None
) -> bool:
    """Store ``data`` after a change; a write that is not on disk is tried again.

    The second try writes what ``in_force`` says then; without it, what was
    meant now, unless something newer was stored meanwhile. Home Assistant
    logs it if that fails as well.
    """
    if await async_save_quietly(store, data, what):
        if await _async_proven(store, data):
            return True
        _LOGGER.warning(
            "%s is not on disk after writing it; it continues and the write "
            "is tried again",
            what,
        )
    if in_force is None:
        kept = copy.deepcopy(data)  # written from another thread later

        def in_force() -> Any:
            return kept

    _write_later(store, in_force)
    return False


async def async_save_surely(
    store: Any, data: Any, what: str, in_force: Callable[[], Any] | None = None
) -> None:
    """Store ``data`` before a change, or raise :class:`NotStoredError`.

    It returns only when the file holds ``data``. ``in_force`` gives what
    holds after a refusal (the caller took its change back).
    """
    try:
        await store.async_save(data)
    except (HomeAssistantError, OSError) as err:  # WriteError, SerializationError
        reason = type(err).__name__
    else:
        reason = None if await _async_proven(store, data) else "not on disk"
    if reason is None:
        return
    _LOGGER.warning(
        "%s could not be stored (%s); nothing was changed on the router",
        what,
        reason,
    )
    if in_force is not None:
        _write_later(store, in_force)
    raise NotStoredError from None
