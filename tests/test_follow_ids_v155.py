"""Master router (P2): the feature creates no entity and changes no unique_id.

Plan docs/plans/2026-12-01-master-router.md, test 4 (CLAUDE.md "Lehren aus
1.49.x"). The model and the lists are those of
``test_unique_ids_snapshot_v1494`` (that file stays unchanged): the kit
gateway after two polls, every platform set up, but here the gateway is an
active master (options ``follow_*`` on, one follower, networks chosen) and
the follow controller is registered as ``__init__`` wires it. The unique_ids
are exactly ``EXPECTED`` (UCI path) and ``EXPECTED_IWINFO_PATH`` (iwinfo
path); the Traffic ids (``EXPECTED_TRAFFIC``) come from a module the
feature does not touch and are not repeated here. That the feature was
really on is checked through the master switch's ``follow`` attribute.
"""

from __future__ import annotations

import importlib
from typing import Any
from unittest.mock import MagicMock

import full_router_kit as kit
import pytest
from test_unique_ids_snapshot_v1494 import (
    EXPECTED,
    EXPECTED_IWINFO_PATH,
    _entry,
    _uid,
)
from test_wifi_switch_ids_v1492 import _registry

from custom_components.openwrt_router import PLATFORMS
from custom_components.openwrt_router import follow_engine as fe
from custom_components.openwrt_router.const import (
    DATA_FOLLOW_CONTROLLER,
    OPTION_FOLLOW_FOLLOWERS,
    OPTION_FOLLOW_MASTER_ENABLED,
    OPTION_FOLLOW_NETWORKS,
)

MASTER_OPTIONS = {
    OPTION_FOLLOW_MASTER_ENABLED: True,
    OPTION_FOLLOW_FOLLOWERS: ["follower"],
    OPTION_FOLLOW_NETWORKS: ["Home", "IoT"],
}


async def _entities_as_master(*, iwinfo_flat: bool) -> dict[str, list[Any]]:
    hass, _, _ = await _registry()
    hass.async_create_task = MagicMock(side_effect=lambda coro, *a, **k: coro.close())
    api = kit.make_api(iwinfo_flat=iwinfo_flat)
    coordinator = kit.make_coordinator(hass, api)
    await kit.full_polls(coordinator)
    entry = _entry(api, coordinator, dict(MASTER_OPTIONS))
    follower = MagicMock()
    follower.entry_id = "follower"
    follower.title = "AP"
    follower.options = {}
    follower.data = {"host": "192.0.2.2", "port": 80}
    hass.config_entries.async_entries = MagicMock(return_value=[entry, follower])
    hass.config_entries.async_get_entry = MagicMock(
        side_effect={entry.entry_id: entry, "follower": follower}.get
    )
    controller = fe.FollowController(hass)
    hass.data[DATA_FOLLOW_CONTROLLER] = controller
    controller.register(entry, api, coordinator)
    found: dict[str, list[Any]] = {}
    for platform in PLATFORMS:
        module = importlib.import_module(
            f"custom_components.openwrt_router.{platform.value}"
        )
        added: list[Any] = []
        await module.async_setup_entry(
            hass, entry, lambda entities, *a, _into=added, **k: _into.extend(entities)
        )
        for entity in added:
            entity.hass = hass
        found[platform.value] = added
    assert found.pop("event") == []  # only with the option vpn_events
    return found


@pytest.mark.asyncio
async def test_an_active_master_keeps_every_unique_id() -> None:
    found = await _entities_as_master(iwinfo_flat=False)
    assert {p: [_uid(e) for e in ents] for p, ents in found.items()} == EXPECTED
    # the feature was on: the master's Home switches report their follower
    home = [
        e
        for e in found["switch"]
        if _uid(e) in ("{entry}_wifi_ssid_lan_2g", "{entry}_wifi_ssid_lan_5g")
    ]
    assert len(home) == 2
    assert [e.extra_state_attributes.get("follow") for e in home] == [
        {"AP": "offline"}
    ] * 2


@pytest.mark.asyncio
async def test_an_active_master_on_the_iwinfo_path_keeps_its_ids() -> None:
    found = await _entities_as_master(iwinfo_flat=True)
    ids = {p: [_uid(e) for e in ents] for p, ents in found.items()}
    wifi = [
        uid
        for uids in ids.values()
        for uid in uids
        if uid.startswith(("{entry}_wifi_ssid_", "{entry}_radio_"))
    ]
    assert wifi == EXPECTED_IWINFO_PATH
    rest = {p: [uid for uid in uids if uid not in wifi] for p, uids in ids.items()}
    assert rest == {
        p: [uid for uid in uids if not uid.startswith("{entry}_wifi_ssid_")]
        for p, uids in EXPECTED.items()
    }
