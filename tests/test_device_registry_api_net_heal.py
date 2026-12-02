"""Device registry lookups of net_engine and heal_journal use the current API.

HA 2026.8+ has ``async_get_device_by_identifier``; ``async_get_device`` is
deprecated and ends in HA 2027.8. Cores at the floor (2026.2) only have the
old call, so it stays as the fallback.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

from custom_components.openwrt_router import heal_journal, net_engine
from custom_components.openwrt_router.device_lookup import device_for_entry
from custom_components.openwrt_router.net_engine import NetIntelligence
from custom_components.openwrt_router.net_events import Incident, Scope, Severity

ENTRY = "e1"
IDENT = ("openwrt_router", ENTRY)


def _modern_registry() -> MagicMock:
    reg = MagicMock(spec=["async_get_device", "async_get_device_by_identifier"])
    reg.async_get_device_by_identifier.return_value = SimpleNamespace(id="dev-new")
    return reg


def _legacy_registry() -> MagicMock:
    reg = MagicMock(spec=["async_get_device"])
    reg.async_get_device.return_value = SimpleNamespace(id="dev-old")
    return reg


def _incident() -> Incident:
    return Incident(
        id="inc-1",
        type="wan_down",
        scope=Scope.ROUTER,
        scope_key=ENTRY,
        severity=Severity.CRITICAL,
        routers=[ENTRY],
    )


def _event_data(reg: MagicMock) -> dict[str, Any]:
    hass = MagicMock()
    hass.config_entries.async_get_entry.return_value = SimpleNamespace(title="GW")
    engine = SimpleNamespace(hass=hass, _evidence_events=lambda inc: {})
    with patch.object(net_engine.dr, "async_get", return_value=reg):
        return NetIntelligence._event_data(engine, _incident(), "opened")


def test_helper_prefers_scoped_lookup() -> None:
    reg = _modern_registry()
    assert device_for_entry(reg, ENTRY).id == "dev-new"
    reg.async_get_device_by_identifier.assert_called_once_with(IDENT, ENTRY)
    reg.async_get_device.assert_not_called()


def test_helper_falls_back_on_older_cores() -> None:
    reg = _legacy_registry()
    assert device_for_entry(reg, ENTRY).id == "dev-old"
    reg.async_get_device.assert_called_once_with(identifiers={IDENT})


def test_incident_event_uses_current_api() -> None:
    reg = _modern_registry()
    assert _event_data(reg)["device_id"] == "dev-new"
    reg.async_get_device.assert_not_called()


def test_incident_event_falls_back_on_older_cores() -> None:
    assert _event_data(_legacy_registry())["device_id"] == "dev-old"


def test_heal_journal_uses_current_api() -> None:
    reg = _modern_registry()
    with patch.object(heal_journal.dr, "async_get", return_value=reg):
        assert heal_journal.device_id_for_entry(MagicMock(), ENTRY) == "dev-new"
    reg.async_get_device.assert_not_called()


def test_heal_journal_falls_back_on_older_cores() -> None:
    with patch.object(heal_journal.dr, "async_get", return_value=_legacy_registry()):
        assert heal_journal.device_id_for_entry(MagicMock(), ENTRY) == "dev-old"
