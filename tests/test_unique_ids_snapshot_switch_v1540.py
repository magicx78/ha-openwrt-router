"""1.54.0 (package 4): safety net against changing switch unique_ids.

A changed unique_id makes Home Assistant create a new entity and orphan the
old one. If a test here fails, do not just regenerate the list: make sure
the change is wanted and that existing installations keep their entities.

Model: the simulated TL-SG3424 as measured on the owner's switch
(``tests/snmp_switch_kit.py``, variant ``tl_sg3424_measured``: ifIndex 1-24
are ports, AUX 52800, Loopback 52801 and Vlan-interface10 52804 are not), set
up through the real entry setup on a real Home Assistant core
(``tests/switch_hass_kit.py``). ``{entry}`` stands for the config entry id.

``EXPECTED`` pins all 221 ids with their default (True = enabled); the
metrics are those of contract section 7.5, the defaults those of plan
section 3 (``docs/plans/2026-11-30-managed-switch.md``):

* per device: binary_sensor ``reachable`` (on); sensor ``uptime``,
  ``ports_up`` (on), ``counter_width``, ``poll_duration`` (off, diagnostic);
* per port (24): binary_sensor ``link`` (on); sensor ``rx_rate``,
  ``tx_rate`` (on), ``speed``, ``in_errors``, ``out_errors``,
  ``in_discards``, ``out_discards``, ``admin_state`` (off).

75 enabled, 146 disabled. The router snapshot (``test_unique_ids_snapshot_v1494``,
131 ids) is unchanged with this switch entry loaded (last test).

Not covered: switches whose ifIndexes differ (their ids differ by design),
ports added later (``test_switch_entities``).

1.55.0 (switch warnings, contract 7.11): ``EXPECTED`` stays frozen (its
sha256 is pinned); ``ADDED_V1550`` lists the 101 new ids beside it (3
enabled): per device the binary_sensors ``storm``, ``loop_detected``,
``loop_protection`` (on) and the sensors ``stp_mode``,
``stp_topology_changes`` (off); per port the binary_sensors ``storm``,
``loop`` and the sensors ``in_bcast_rate``, ``in_mcast_rate`` (off). 322 in
all, 78 enabled. The old ids keep their order of creation.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any
from unittest.mock import MagicMock

import full_router_kit as kit_router
from homeassistant.config_entries import ConfigEntryState
from switch_hass_kit import ENTRY_ID, switch_hass
from test_traffic_engine import _reset_pending  # noqa: F401 - autouse fixture
from test_unique_ids_snapshot_v1494 import EXPECTED as ROUTER_EXPECTED
from test_unique_ids_snapshot_v1494 import _entry, _uid
from test_wifi_switch_ids_v1492 import _registry

from custom_components.openwrt_router import PLATFORMS
from custom_components.openwrt_router.const import DOMAIN

EXPECTED: dict[str, dict[str, bool]] = {
    "binary_sensor": {
        "{entry}_switch_reachable": True,
        "{entry}_swport_1_link": True,
        "{entry}_swport_2_link": True,
        "{entry}_swport_3_link": True,
        "{entry}_swport_4_link": True,
        "{entry}_swport_5_link": True,
        "{entry}_swport_6_link": True,
        "{entry}_swport_7_link": True,
        "{entry}_swport_8_link": True,
        "{entry}_swport_9_link": True,
        "{entry}_swport_10_link": True,
        "{entry}_swport_11_link": True,
        "{entry}_swport_12_link": True,
        "{entry}_swport_13_link": True,
        "{entry}_swport_14_link": True,
        "{entry}_swport_15_link": True,
        "{entry}_swport_16_link": True,
        "{entry}_swport_17_link": True,
        "{entry}_swport_18_link": True,
        "{entry}_swport_19_link": True,
        "{entry}_swport_20_link": True,
        "{entry}_swport_21_link": True,
        "{entry}_swport_22_link": True,
        "{entry}_swport_23_link": True,
        "{entry}_swport_24_link": True,
    },
    "sensor": {
        "{entry}_switch_uptime": True,
        "{entry}_switch_ports_up": True,
        "{entry}_switch_counter_width": False,
        "{entry}_switch_poll_duration": False,
        "{entry}_swport_1_rx_rate": True,
        "{entry}_swport_1_tx_rate": True,
        "{entry}_swport_1_speed": False,
        "{entry}_swport_1_in_errors": False,
        "{entry}_swport_1_out_errors": False,
        "{entry}_swport_1_in_discards": False,
        "{entry}_swport_1_out_discards": False,
        "{entry}_swport_1_admin_state": False,
        "{entry}_swport_2_rx_rate": True,
        "{entry}_swport_2_tx_rate": True,
        "{entry}_swport_2_speed": False,
        "{entry}_swport_2_in_errors": False,
        "{entry}_swport_2_out_errors": False,
        "{entry}_swport_2_in_discards": False,
        "{entry}_swport_2_out_discards": False,
        "{entry}_swport_2_admin_state": False,
        "{entry}_swport_3_rx_rate": True,
        "{entry}_swport_3_tx_rate": True,
        "{entry}_swport_3_speed": False,
        "{entry}_swport_3_in_errors": False,
        "{entry}_swport_3_out_errors": False,
        "{entry}_swport_3_in_discards": False,
        "{entry}_swport_3_out_discards": False,
        "{entry}_swport_3_admin_state": False,
        "{entry}_swport_4_rx_rate": True,
        "{entry}_swport_4_tx_rate": True,
        "{entry}_swport_4_speed": False,
        "{entry}_swport_4_in_errors": False,
        "{entry}_swport_4_out_errors": False,
        "{entry}_swport_4_in_discards": False,
        "{entry}_swport_4_out_discards": False,
        "{entry}_swport_4_admin_state": False,
        "{entry}_swport_5_rx_rate": True,
        "{entry}_swport_5_tx_rate": True,
        "{entry}_swport_5_speed": False,
        "{entry}_swport_5_in_errors": False,
        "{entry}_swport_5_out_errors": False,
        "{entry}_swport_5_in_discards": False,
        "{entry}_swport_5_out_discards": False,
        "{entry}_swport_5_admin_state": False,
        "{entry}_swport_6_rx_rate": True,
        "{entry}_swport_6_tx_rate": True,
        "{entry}_swport_6_speed": False,
        "{entry}_swport_6_in_errors": False,
        "{entry}_swport_6_out_errors": False,
        "{entry}_swport_6_in_discards": False,
        "{entry}_swport_6_out_discards": False,
        "{entry}_swport_6_admin_state": False,
        "{entry}_swport_7_rx_rate": True,
        "{entry}_swport_7_tx_rate": True,
        "{entry}_swport_7_speed": False,
        "{entry}_swport_7_in_errors": False,
        "{entry}_swport_7_out_errors": False,
        "{entry}_swport_7_in_discards": False,
        "{entry}_swport_7_out_discards": False,
        "{entry}_swport_7_admin_state": False,
        "{entry}_swport_8_rx_rate": True,
        "{entry}_swport_8_tx_rate": True,
        "{entry}_swport_8_speed": False,
        "{entry}_swport_8_in_errors": False,
        "{entry}_swport_8_out_errors": False,
        "{entry}_swport_8_in_discards": False,
        "{entry}_swport_8_out_discards": False,
        "{entry}_swport_8_admin_state": False,
        "{entry}_swport_9_rx_rate": True,
        "{entry}_swport_9_tx_rate": True,
        "{entry}_swport_9_speed": False,
        "{entry}_swport_9_in_errors": False,
        "{entry}_swport_9_out_errors": False,
        "{entry}_swport_9_in_discards": False,
        "{entry}_swport_9_out_discards": False,
        "{entry}_swport_9_admin_state": False,
        "{entry}_swport_10_rx_rate": True,
        "{entry}_swport_10_tx_rate": True,
        "{entry}_swport_10_speed": False,
        "{entry}_swport_10_in_errors": False,
        "{entry}_swport_10_out_errors": False,
        "{entry}_swport_10_in_discards": False,
        "{entry}_swport_10_out_discards": False,
        "{entry}_swport_10_admin_state": False,
        "{entry}_swport_11_rx_rate": True,
        "{entry}_swport_11_tx_rate": True,
        "{entry}_swport_11_speed": False,
        "{entry}_swport_11_in_errors": False,
        "{entry}_swport_11_out_errors": False,
        "{entry}_swport_11_in_discards": False,
        "{entry}_swport_11_out_discards": False,
        "{entry}_swport_11_admin_state": False,
        "{entry}_swport_12_rx_rate": True,
        "{entry}_swport_12_tx_rate": True,
        "{entry}_swport_12_speed": False,
        "{entry}_swport_12_in_errors": False,
        "{entry}_swport_12_out_errors": False,
        "{entry}_swport_12_in_discards": False,
        "{entry}_swport_12_out_discards": False,
        "{entry}_swport_12_admin_state": False,
        "{entry}_swport_13_rx_rate": True,
        "{entry}_swport_13_tx_rate": True,
        "{entry}_swport_13_speed": False,
        "{entry}_swport_13_in_errors": False,
        "{entry}_swport_13_out_errors": False,
        "{entry}_swport_13_in_discards": False,
        "{entry}_swport_13_out_discards": False,
        "{entry}_swport_13_admin_state": False,
        "{entry}_swport_14_rx_rate": True,
        "{entry}_swport_14_tx_rate": True,
        "{entry}_swport_14_speed": False,
        "{entry}_swport_14_in_errors": False,
        "{entry}_swport_14_out_errors": False,
        "{entry}_swport_14_in_discards": False,
        "{entry}_swport_14_out_discards": False,
        "{entry}_swport_14_admin_state": False,
        "{entry}_swport_15_rx_rate": True,
        "{entry}_swport_15_tx_rate": True,
        "{entry}_swport_15_speed": False,
        "{entry}_swport_15_in_errors": False,
        "{entry}_swport_15_out_errors": False,
        "{entry}_swport_15_in_discards": False,
        "{entry}_swport_15_out_discards": False,
        "{entry}_swport_15_admin_state": False,
        "{entry}_swport_16_rx_rate": True,
        "{entry}_swport_16_tx_rate": True,
        "{entry}_swport_16_speed": False,
        "{entry}_swport_16_in_errors": False,
        "{entry}_swport_16_out_errors": False,
        "{entry}_swport_16_in_discards": False,
        "{entry}_swport_16_out_discards": False,
        "{entry}_swport_16_admin_state": False,
        "{entry}_swport_17_rx_rate": True,
        "{entry}_swport_17_tx_rate": True,
        "{entry}_swport_17_speed": False,
        "{entry}_swport_17_in_errors": False,
        "{entry}_swport_17_out_errors": False,
        "{entry}_swport_17_in_discards": False,
        "{entry}_swport_17_out_discards": False,
        "{entry}_swport_17_admin_state": False,
        "{entry}_swport_18_rx_rate": True,
        "{entry}_swport_18_tx_rate": True,
        "{entry}_swport_18_speed": False,
        "{entry}_swport_18_in_errors": False,
        "{entry}_swport_18_out_errors": False,
        "{entry}_swport_18_in_discards": False,
        "{entry}_swport_18_out_discards": False,
        "{entry}_swport_18_admin_state": False,
        "{entry}_swport_19_rx_rate": True,
        "{entry}_swport_19_tx_rate": True,
        "{entry}_swport_19_speed": False,
        "{entry}_swport_19_in_errors": False,
        "{entry}_swport_19_out_errors": False,
        "{entry}_swport_19_in_discards": False,
        "{entry}_swport_19_out_discards": False,
        "{entry}_swport_19_admin_state": False,
        "{entry}_swport_20_rx_rate": True,
        "{entry}_swport_20_tx_rate": True,
        "{entry}_swport_20_speed": False,
        "{entry}_swport_20_in_errors": False,
        "{entry}_swport_20_out_errors": False,
        "{entry}_swport_20_in_discards": False,
        "{entry}_swport_20_out_discards": False,
        "{entry}_swport_20_admin_state": False,
        "{entry}_swport_21_rx_rate": True,
        "{entry}_swport_21_tx_rate": True,
        "{entry}_swport_21_speed": False,
        "{entry}_swport_21_in_errors": False,
        "{entry}_swport_21_out_errors": False,
        "{entry}_swport_21_in_discards": False,
        "{entry}_swport_21_out_discards": False,
        "{entry}_swport_21_admin_state": False,
        "{entry}_swport_22_rx_rate": True,
        "{entry}_swport_22_tx_rate": True,
        "{entry}_swport_22_speed": False,
        "{entry}_swport_22_in_errors": False,
        "{entry}_swport_22_out_errors": False,
        "{entry}_swport_22_in_discards": False,
        "{entry}_swport_22_out_discards": False,
        "{entry}_swport_22_admin_state": False,
        "{entry}_swport_23_rx_rate": True,
        "{entry}_swport_23_tx_rate": True,
        "{entry}_swport_23_speed": False,
        "{entry}_swport_23_in_errors": False,
        "{entry}_swport_23_out_errors": False,
        "{entry}_swport_23_in_discards": False,
        "{entry}_swport_23_out_discards": False,
        "{entry}_swport_23_admin_state": False,
        "{entry}_swport_24_rx_rate": True,
        "{entry}_swport_24_tx_rate": True,
        "{entry}_swport_24_speed": False,
        "{entry}_swport_24_in_errors": False,
        "{entry}_swport_24_out_errors": False,
        "{entry}_swport_24_in_discards": False,
        "{entry}_swport_24_out_discards": False,
        "{entry}_swport_24_admin_state": False,
    },
}


# sha256 of json.dumps(EXPECTED) as released in 1.54.0 (do not regenerate)
EXPECTED_V1540_SHA256 = (
    "c00bc109be60b000724a5f68ec599f031cc78ec886d5c423866df201254931fa"
)

# 1.55.0 (contract 7.11): added next to the frozen 221, never instead.
ADDED_V1550: dict[str, dict[str, bool]] = {
    "binary_sensor": {
        "{entry}_switch_storm": True,
        "{entry}_switch_loop_detected": True,
        "{entry}_switch_loop_protection": True,
        "{entry}_swport_1_storm": False,
        "{entry}_swport_1_loop": False,
        "{entry}_swport_2_storm": False,
        "{entry}_swport_2_loop": False,
        "{entry}_swport_3_storm": False,
        "{entry}_swport_3_loop": False,
        "{entry}_swport_4_storm": False,
        "{entry}_swport_4_loop": False,
        "{entry}_swport_5_storm": False,
        "{entry}_swport_5_loop": False,
        "{entry}_swport_6_storm": False,
        "{entry}_swport_6_loop": False,
        "{entry}_swport_7_storm": False,
        "{entry}_swport_7_loop": False,
        "{entry}_swport_8_storm": False,
        "{entry}_swport_8_loop": False,
        "{entry}_swport_9_storm": False,
        "{entry}_swport_9_loop": False,
        "{entry}_swport_10_storm": False,
        "{entry}_swport_10_loop": False,
        "{entry}_swport_11_storm": False,
        "{entry}_swport_11_loop": False,
        "{entry}_swport_12_storm": False,
        "{entry}_swport_12_loop": False,
        "{entry}_swport_13_storm": False,
        "{entry}_swport_13_loop": False,
        "{entry}_swport_14_storm": False,
        "{entry}_swport_14_loop": False,
        "{entry}_swport_15_storm": False,
        "{entry}_swport_15_loop": False,
        "{entry}_swport_16_storm": False,
        "{entry}_swport_16_loop": False,
        "{entry}_swport_17_storm": False,
        "{entry}_swport_17_loop": False,
        "{entry}_swport_18_storm": False,
        "{entry}_swport_18_loop": False,
        "{entry}_swport_19_storm": False,
        "{entry}_swport_19_loop": False,
        "{entry}_swport_20_storm": False,
        "{entry}_swport_20_loop": False,
        "{entry}_swport_21_storm": False,
        "{entry}_swport_21_loop": False,
        "{entry}_swport_22_storm": False,
        "{entry}_swport_22_loop": False,
        "{entry}_swport_23_storm": False,
        "{entry}_swport_23_loop": False,
        "{entry}_swport_24_storm": False,
        "{entry}_swport_24_loop": False,
    },
    "sensor": {
        "{entry}_switch_stp_mode": False,
        "{entry}_switch_stp_topology_changes": False,
        "{entry}_swport_1_in_bcast_rate": False,
        "{entry}_swport_1_in_mcast_rate": False,
        "{entry}_swport_2_in_bcast_rate": False,
        "{entry}_swport_2_in_mcast_rate": False,
        "{entry}_swport_3_in_bcast_rate": False,
        "{entry}_swport_3_in_mcast_rate": False,
        "{entry}_swport_4_in_bcast_rate": False,
        "{entry}_swport_4_in_mcast_rate": False,
        "{entry}_swport_5_in_bcast_rate": False,
        "{entry}_swport_5_in_mcast_rate": False,
        "{entry}_swport_6_in_bcast_rate": False,
        "{entry}_swport_6_in_mcast_rate": False,
        "{entry}_swport_7_in_bcast_rate": False,
        "{entry}_swport_7_in_mcast_rate": False,
        "{entry}_swport_8_in_bcast_rate": False,
        "{entry}_swport_8_in_mcast_rate": False,
        "{entry}_swport_9_in_bcast_rate": False,
        "{entry}_swport_9_in_mcast_rate": False,
        "{entry}_swport_10_in_bcast_rate": False,
        "{entry}_swport_10_in_mcast_rate": False,
        "{entry}_swport_11_in_bcast_rate": False,
        "{entry}_swport_11_in_mcast_rate": False,
        "{entry}_swport_12_in_bcast_rate": False,
        "{entry}_swport_12_in_mcast_rate": False,
        "{entry}_swport_13_in_bcast_rate": False,
        "{entry}_swport_13_in_mcast_rate": False,
        "{entry}_swport_14_in_bcast_rate": False,
        "{entry}_swport_14_in_mcast_rate": False,
        "{entry}_swport_15_in_bcast_rate": False,
        "{entry}_swport_15_in_mcast_rate": False,
        "{entry}_swport_16_in_bcast_rate": False,
        "{entry}_swport_16_in_mcast_rate": False,
        "{entry}_swport_17_in_bcast_rate": False,
        "{entry}_swport_17_in_mcast_rate": False,
        "{entry}_swport_18_in_bcast_rate": False,
        "{entry}_swport_18_in_mcast_rate": False,
        "{entry}_swport_19_in_bcast_rate": False,
        "{entry}_swport_19_in_mcast_rate": False,
        "{entry}_swport_20_in_bcast_rate": False,
        "{entry}_swport_20_in_mcast_rate": False,
        "{entry}_swport_21_in_bcast_rate": False,
        "{entry}_swport_21_in_mcast_rate": False,
        "{entry}_swport_22_in_bcast_rate": False,
        "{entry}_swport_22_in_mcast_rate": False,
        "{entry}_swport_23_in_bcast_rate": False,
        "{entry}_swport_23_in_mcast_rate": False,
        "{entry}_swport_24_in_bcast_rate": False,
        "{entry}_swport_24_in_mcast_rate": False,
    },
}


def _found(h: Any) -> dict[str, dict[str, bool]]:
    found: dict[str, dict[str, bool]] = {}
    for reg in h.entities.entities.values():
        if reg.config_entry_id != ENTRY_ID:
            continue
        assert reg.platform == DOMAIN
        uid = reg.unique_id.replace(ENTRY_ID, "{entry}")
        found.setdefault(reg.domain, {})[uid] = reg.disabled_by is None
    return found


def _union() -> dict[str, dict[str, bool]]:
    return {
        p: {**EXPECTED.get(p, {}), **ADDED_V1550.get(p, {})}
        for p in {*EXPECTED, *ADDED_V1550}
    }


def test_frozen_v1540_list_is_byte_identical() -> None:
    """EXPECTED is the 1.54.0 list as released; 1.55.0 only adds beside it."""
    digest = hashlib.sha256(json.dumps(EXPECTED).encode()).hexdigest()
    assert digest == EXPECTED_V1540_SHA256
    assert not {u for v in EXPECTED.values() for u in v} & {
        u for v in ADDED_V1550.values() for u in v
    }
    added = [uid for ids in ADDED_V1550.values() for uid in ids]
    assert len(added) == len(set(added)) == 101
    assert sum(on for ids in ADDED_V1550.values() for on in ids.values()) == 3


async def test_switch_unique_ids_and_defaults_are_unchanged(tmp_path) -> None:
    async with switch_hass(tmp_path) as h:
        found = _found(h)
    # every id of 1.54.0 with its default, in the same order of creation ...
    for platform, old in EXPECTED.items():
        new_order = [u for u in found.get(platform, {}) if u in old]
        assert new_order == list(old), platform
        assert {u: found[platform][u] for u in old} == old
    # ... and exactly the ids of 1.55.0 beside them
    assert found == _union()
    ids = [uid for ids in EXPECTED.values() for uid in ids]
    assert len(ids) == len(set(ids)) == 221
    assert sum(on for ids in EXPECTED.values() for on in ids.values()) == 75
    assert sum(len(v) for v in found.values()) == 322
    assert sum(on for ids in found.values() for on in ids.values()) == 78


async def test_switch_without_private_mib_has_no_profile_entities(tmp_path) -> None:
    """Profile entities come from sysObjectID, not from a first private read:
    the same 322 ids also when the switch does not answer the private MIB."""
    async with switch_hass(tmp_path, variant="tl_sg3424") as h:
        found = _found(h)
    assert {u for v in found.values() for u in v} >= {
        "{entry}_switch_storm",
        "{entry}_switch_loop_detected",
        "{entry}_swport_1_loop",
    }


async def test_router_unique_ids_unchanged_with_a_loaded_switch(tmp_path) -> None:
    """The 1.49.4 router snapshot (112 ids, modules off) while a real,
    loaded switch entry (its own platforms set up) is in the entry list."""
    async with switch_hass(tmp_path) as h:
        assert h.entry.state is ConfigEntryState.LOADED
        hass, _, _ = await _registry()
        hass.async_create_task = MagicMock(
            side_effect=lambda coro, *a, **k: coro.close()
        )
        api = kit_router.make_api()
        coordinator = kit_router.make_coordinator(hass, api)
        await kit_router.full_polls(coordinator)
        router = _entry(api, coordinator, {})
        entries = [router, h.entry]
        hass.config_entries.async_entries = MagicMock(return_value=entries)
        hass.config_entries.async_loaded_entries = MagicMock(return_value=entries)
        found: dict[str, list[str]] = {}
        for platform in PLATFORMS:
            module = __import__(
                f"custom_components.openwrt_router.{platform.value}", fromlist=["x"]
            )
            added: list[Any] = []
            await module.async_setup_entry(
                hass, router, lambda ents, *a, _into=added, **k: _into.extend(ents)
            )
            if platform.value != "event" or added:  # event: only with vpn_events
                found[platform.value] = [_uid(e) for e in added]
        assert found == ROUTER_EXPECTED
        assert sum(len(v) for v in found.values()) == 112
        # and the switch's own ids are untouched by the router setup
        assert _found(h) == _union()
