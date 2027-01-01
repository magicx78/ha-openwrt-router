"""topology_card.py — makes the dashboard cards available in Home Assistant.

``frontend/dist/router-cards.js`` registers ``custom:openwrt-router-mini-card``,
``custom:openwrt-router-card`` and ``custom:openwrt-topology-card``;
``router-cards.en.js`` is the same in English.  ``router-cards-loader.js`` picks
one of them by the user's language.  Only this loader is announced as an extra
module of the frontend, so nobody has to add an entry under Dashboards →
Resources (that list also cannot be written in YAML mode).

The cards read the snapshot of the topology panel; its access rule
(administrators, or everybody with ``topology_panel_all_users``) holds for them
without any code here.  The static path belongs to ``topology_panel``.
"""

from __future__ import annotations

import logging

from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .topology_panel import (
    _PANEL_STATIC_BOUND_KEY,
    _PANEL_VIEW_DISABLED_KEY,
    _STATIC_URL,
)

_LOGGER = logging.getLogger(__name__)

# Cache-busting query for the card bundle — bump on every rebuild of the cards.
_CARDS_VERSION = "20270101-cards-korrektur-1"
_CARDS_URL = f"{_STATIC_URL}/dist/router-cards-loader.js?v={_CARDS_VERSION}"
_CARDS_REGISTERED_KEY = f"{DOMAIN}_cards_registered"


async def async_setup_topology_card(hass: HomeAssistant) -> None:
    """Announce the card bundle once per HA session; repeated calls do nothing."""
    if hass.data.get(_CARDS_REGISTERED_KEY):
        return
    if not hass.data.get(_PANEL_STATIC_BOUND_KEY):
        # The panel setup failed: the file is not served, a later entry retries.
        _LOGGER.debug("Dashboard cards skipped — static path not bound")
        return
    add_extra_js_url(hass, _CARDS_URL)
    hass.data[_CARDS_REGISTERED_KEY] = True
    _LOGGER.debug("Dashboard cards registered (version %s)", _CARDS_VERSION)


async def async_teardown_topology_card(hass: HomeAssistant) -> None:
    """Withdraw the bundle after the last entry; runs after the panel teardown.

    The panel sets its "disabled" flag only when no entry is left, so the reload
    of one router never takes the cards away from the others.
    """
    if not hass.data.get(_PANEL_VIEW_DISABLED_KEY):
        return
    if hass.data.pop(_CARDS_REGISTERED_KEY, False):
        remove_extra_js_url(hass, _CARDS_URL)
