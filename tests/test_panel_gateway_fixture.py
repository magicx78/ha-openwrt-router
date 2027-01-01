"""The panel's gateway sample is a real snapshot, from ubus to the route.

``frontend/topology/src/utils/gatewaySnapshot.test.mjs`` reads
``gatewaySnapshot.json``. It is not written by hand: the router model of
``full_router_kit`` answers two real polls (``OpenWrtAPI`` and
``OpenWrtCoordinator``), and ``topology_mesh.build_mesh_snapshot`` (the code
the panel's snapshot route runs) turns them into the snapshot. A field renamed
or dropped on the way to the panel therefore fails here or there. The samples
of the managed switch and Self-Healing are made the same way
(``test_switch_panel_fixture_v1540.py``, ``test_sh_panel_fixture_v1530.py``).

Regenerate after a deliberate change::

    PANEL_WRITE_FIXTURE=1 python -m pytest tests/test_panel_gateway_fixture.py
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import full_router_kit as kit
import mesh_switch_kit
import pytest

from custom_components.openwrt_router import topology_mesh

FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "custom_components/openwrt_router/frontend/topology/src/utils"
    / "gatewaySnapshot.json"
)
# Values taken from the clock.
VOLATILE: dict[str, Any] = {
    "generated_at": "2026-12-27T10:00:00+00:00",
    "last_seen": "2026-12-27T10:00:00+00:00",
    "devices_as_of": "2026-12-27T10:00:00+00:00",
    "connected_since": 3600,
    "dhcp_expires": 1798400000,
    "ts": 1798365600,
}
# The two polls run at once, so there is no rate yet; the key is real.
RATES: dict[str, float] = {"rx_rate": 1000.0, "tx_rate": 500.0}


def _settle(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: RATES[k]
            if k in RATES
            else VOLATILE[k]
            if k in VOLATILE and v is not None
            else _settle(v)
            for k, v in value.items()
        }
    return [_settle(v) for v in value] if isinstance(value, list) else value


async def _text(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setattr(topology_mesh, "_GATEWAY_MEMORY", {})
    coordinator = kit.make_coordinator(MagicMock(), kit.make_api())
    data = (await kit.full_polls(coordinator))[-1]
    entry = mesh_switch_kit.router_entry("entry_gw", "192.0.2.1", data)
    snap = topology_mesh.build_mesh_snapshot(mesh_switch_kit.fake_hass([entry]))
    return json.dumps(_settle(snap), indent=1, ensure_ascii=False, sort_keys=True)


async def test_fixture_is_current(monkeypatch: pytest.MonkeyPatch) -> None:
    text = await _text(monkeypatch) + "\n"
    if os.environ.get("PANEL_WRITE_FIXTURE") == "1":
        FIXTURE.write_text(text, encoding="utf-8")
    assert FIXTURE.read_text(encoding="utf-8") == text, (
        "gatewaySnapshot.json is out of date; regenerate with PANEL_WRITE_FIXTURE=1"
    )
    for ip in re.findall(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])", text):
        assert ip.startswith(("192.0.2.", "198.51.100.", "203.0.113.", "10.", "192.168."))
