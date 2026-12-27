"""Visible errors for actions a person starts (buttons, switches).

Separate from ``heal_guard``, which must not know the router API.
"""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Iterator

from homeassistant.exceptions import HomeAssistantError

from .api import (
    OpenWrtAuthError,
    OpenWrtConnectionError,
    OpenWrtMethodNotFoundError,
    OpenWrtResponseError,
    OpenWrtTimeoutError,
)
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


def action_failed(router: str, reason: str) -> HomeAssistantError:
    """The error a person sees when the router did not confirm their action."""
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key="action_failed",
        translation_placeholders={"router": router, "reason": reason},
    )


@contextlib.contextmanager
def visible_action_errors(router: str) -> Iterator[None]:
    """Turn the API's own errors into one Home Assistant shows readably.

    Goes around ``heal_guard.async_manual_action``, so lock and audit see the
    original error. Only the error type is shown: the text can carry the
    router URL; it goes to the debug log. Anything else passes unchanged.
    """
    try:
        yield
    except (
        OpenWrtAuthError,
        OpenWrtConnectionError,
        OpenWrtMethodNotFoundError,
        OpenWrtResponseError,
        OpenWrtTimeoutError,
    ) as err:
        _LOGGER.debug("Manual action failed: %s", err)
        raise action_failed(router, type(err).__name__) from err
