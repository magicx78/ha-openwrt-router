"""Master router (P4): the "follow" block of the diagnostics download.

Plan docs/plans/2026-12-01-master-router.md, test 6. A router entry gets one
more block: its role and counts only (chosen and effective followers and
networks, results and catch-ups by kind, the repair issue). It carries no
SSID, no router title, no address and no other entry_id. A switch entry gets
no block; without a controller the block says so; a failure never fails the
download. The fleet is the one of ``test_follow_engine`` (fake routers
around one real controller).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from core_testkit import FakeEntry, drain, make_hass
from test_follow_engine import Fleet, fleet_world, master_opts, radio

from custom_components.openwrt_router import diagnostics as diag
from custom_components.openwrt_router.const import (
    CONF_DEVICE_KIND,
    DEVICE_KIND_SNMP_SWITCH,
)


@pytest.fixture
def fleet() -> Iterator[Fleet]:
    with fleet_world() as world:
        yield world


SECRETS = ("Gast", "Home", "T-gw", "T-ap1", "T-ap2", "T-ap3", "192.168.1.1")


async def _dump(hass: Any, entry: Any) -> dict[str, Any]:
    """The download with the earlier blocks stubbed (they have own tests)."""
    with patch.object(
        diag, "_async_get_config_entry_diagnostics_heal", AsyncMock(return_value={})
    ):
        return await diag.async_get_config_entry_diagnostics(hass, entry)


def _assert_clean(block: Any, *others: str) -> None:
    text = json.dumps(block)
    for secret in (*SECRETS, *others):
        assert secret not in text, secret


async def test_a_master_shows_counts_and_no_names(fleet: Fleet) -> None:
    fleet.router(
        "gw",
        radio("g", "Gast", "2.4g"),
        radio("h", "Home", "5g"),
        options=master_opts("ap1", "ap2", "ap3", "gone", networks=("Gast", "Home")),
    )
    fleet.router("ap1", radio("a", "Gast", "2.4g"))
    fleet.router("ap2", radio("b", "Gast", "2.4g"), online=False)
    fleet.router("ap3", radio("c", "Gast", "2.4g"))
    fleet.busy.add("ap3")
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)

    block = (await _dump(fleet.hass, fleet.entry("gw")))["follow"]
    assert block == {
        "loaded": True,
        "registered": True,
        "role": "master",
        "option_enabled": True,
        "catch_up": True,
        "followers_chosen": 4,
        "networks_chosen": 2,
        "followers_effective": 3,
        "followers_dropped": {"unknown": 1},
        "networks_effective": 2,
        "results": {"ok": 1, "offline": 1, "refused_busy": 1},
        "pending_catch_up": 2,
        "queued": 0,
        "issue_open": True,
    }
    _assert_clean(block, "ap1", "ap2", "ap3", "gone")


async def test_a_follower_and_a_bystander(fleet: Fleet) -> None:
    fleet.router("gw", radio("g", "Gast", "2.4g"), options=master_opts("ap1"))
    fleet.router("ap1", radio("a", "Gast", "2.4g"), online=False)
    fleet.router("ap9", radio("z", "Gast", "2.4g"))
    fleet.switch("gw", "Gast", "2.4g", False)
    await drain(fleet.hass)

    follower = (await _dump(fleet.hass, fleet.entry("ap1")))["follow"]
    assert follower == {
        "loaded": True,
        "registered": True,
        "role": "follower",
        "option_enabled": False,
        "catch_up": True,
        "followers_chosen": 0,
        "networks_chosen": 0,
        "results": {"offline": 1},
        "pending_catch_up": 1,
    }
    _assert_clean(follower, "gw")
    bystander = (await _dump(fleet.hass, fleet.entry("ap9")))["follow"]
    assert bystander["role"] == "none"
    assert set(bystander) == {
        "loaded",
        "registered",
        "role",
        "option_enabled",
        "catch_up",
        "followers_chosen",
        "networks_chosen",
    }


async def test_feature_off_is_one_line_and_never_fails() -> None:
    hass = make_hass([FakeEntry("gw")])
    assert (await _dump(hass, hass.entries[0]))["follow"] == {"loaded": False}
    with patch(
        "custom_components.openwrt_router.follow_engine.async_get_follow_controller",
        side_effect=RuntimeError("boom"),
    ):
        block = (await _dump(hass, hass.entries[0]))["follow"]
    assert block == {"loaded": False, "error": True}


async def test_a_switch_entry_gets_no_block(fleet: Fleet) -> None:
    switch = FakeEntry("sw")
    switch.data = {**switch.data, CONF_DEVICE_KIND: DEVICE_KIND_SNMP_SWITCH}
    assert "follow" not in await _dump(fleet.hass, switch)


def test_the_block_sits_last_in_the_wrapper_chain() -> None:
    # every earlier block stays as it was; this wrapper only adds "follow"
    # (the LLM connector and the weekly report wrap it once more, unchanged)
    follow = diag._async_get_config_entry_diagnostics_follow
    assert follow.__wrapped__ is diag._async_get_config_entry_diagnostics_heal
    llm = diag._async_get_config_entry_diagnostics_llm
    assert llm.__wrapped__ is follow
    assert diag.async_get_config_entry_diagnostics.__wrapped__ is llm
