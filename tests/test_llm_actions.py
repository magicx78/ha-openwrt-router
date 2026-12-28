"""LLM connector: the actions of the second API (llm_actions.py).

They act only through entities and modules, as the user of the call: the
service calls are recorded and no router API is ever touched directly.
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import llm_kit
import pytest
from core_testkit import ADMIN_ID, USER_ID
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from llm_kit import AP_MACS, E2, KEY, R2

from custom_components.openwrt_router import (
    config_manager,
    device_records,
    diag_runtime,
    llm_actions,
    llm_audit,
    llm_tools,
    wake,
)
from custom_components.openwrt_router.core_errors import RateLimitedError
from custom_components.openwrt_router.llm_output import device_ref

RADIO = {
    "ifname": "phy0-ap0",
    "uci_section": "default_radio0",
    "ssid": "Home",
    "band": "2.4g",
    "enabled": True,
}
RADIO_OFF = {**RADIO, "ifname": "", "uci_section": "wifinet3", "enabled": False}
ENTITIES = {
    f"{E2}_wifi_ssid_default_radio0": "switch.home",
    f"{E2}_wifi_ssid_wifinet3": "switch.home_off",
    f"{E2}_service_dropbear_restart": "button.dropbear",
    f"{E2}_reload_wifi": "button.reload",
    f"{E2}_reboot": "button.reboot",
    f"{E2}_check_updates": "button.updates",
}


@pytest.fixture
async def world() -> Any:
    w = await llm_kit.make_world()
    w.ap().wifi_radios = [dict(RADIO), dict(RADIO_OFF)]
    w.states = dict.fromkeys(ENTITIES.values(), "unknown")
    w.hass.states = SimpleNamespace(
        get=lambda e: SimpleNamespace(state=w.states[e]) if e in w.states else None
    )
    w.hass.services = SimpleNamespace(async_call=AsyncMock())
    registry = SimpleNamespace(
        async_get_entity_id=lambda _platform, _domain, uid: ENTITIES.get(uid)
    )
    with (
        llm_kit.patched_core(w),
        patch.object(llm_actions.er, "async_get", return_value=registry),
    ):
        yield w


async def call(world: Any, name: str, /, *, user: str = ADMIN_ID, **args: Any) -> Any:
    return await llm_tools.async_run_tool(
        world.hass,
        name,
        args,
        user_id=user,
        audit=world.audit,
        tools=llm_actions.CONTROL_TOOLS,
    )


def pressed(world: Any) -> list[tuple[str, str, str]]:
    return [
        (c.args[0], c.args[1], c.args[2]["entity_id"])
        for c in world.hass.services.async_call.await_args_list
    ]


def test_the_reading_table_has_no_action() -> None:
    assert not any(spec.action for spec in llm_tools.TOOLS.values())
    assert all(spec.action for spec in llm_actions.ACTIONS.values())
    assert set(llm_tools.TOOLS) < set(llm_actions.CONTROL_TOOLS)
    for spec in llm_actions.ACTIONS.values():
        assert spec.destructive == ("confirm" in {p.name for p in spec.params})


async def test_a_user_without_admin_rights_can_do_nothing(world) -> None:
    for name in llm_actions.ACTIONS:
        body, error = await call(world, name, user=USER_ID)
        assert (body, error) == ({"error": "not_authorized"}, True)
    assert pressed(world) == [] and world.audit.actions == []


async def test_controls_list_networks_that_are_off_too(world) -> None:
    body, error = await call(world, "router_controls", router=R2)
    assert not error
    [item] = body["items"]
    assert [(n["network"], n["enabled"], n["clients"]) for n in item["networks"]] == [
        ("default_radio0", True, 1),
        ("wifinet3", False, 0),
    ]
    assert item["networks"][0]["untrusted"] == {"ssid": "Home"}
    assert [s["name"] for s in item["services"]] == ["dropbear"]


@pytest.mark.parametrize(
    ("name", "args", "expected"),
    [
        (
            "set_wifi_network",
            {"network": "default_radio0", "state": "off"},
            ("switch", "turn_off", "switch.home"),
        ),
        (
            "restart_service",
            {"service": "dropbear"},
            ("button", "press", "button.dropbear"),
        ),
        ("reload_wifi", {}, ("button", "press", "button.reload")),
        ("reboot_router", {}, ("button", "press", "button.reboot")),
    ],
)
async def test_interrupting_actions_ask_first(world, name, args, expected) -> None:
    body, error = await call(world, name, router=R2, **args)
    assert not error and body["items"][0]["result"] == "needs_confirmation"
    assert body["items"][0]["effect"]
    assert pressed(world) == []
    assert world.audit.actions[-1][2]["result"] == "needs_confirmation"

    if name == "set_wifi_network":  # the entity polls after switching
        world.ap().wifi_radios[0]["enabled"] = False
    body, error = await call(world, name, router=R2, confirm="yes", **args)
    assert not error and body["items"][0]["result"] == "done"
    assert pressed(world) == [expected]
    context = world.hass.services.async_call.await_args.kwargs["context"]
    assert context.user_id == ADMIN_ID
    tool, user, trace = world.audit.actions[-1]
    assert (tool, user, trace["router_id"], trace["result"]) == (
        name,
        ADMIN_ID,
        R2,
        "done",
    )
    assert world.router_calls() == []


async def test_switching_on_needs_no_confirmation(world) -> None:
    body, error = await call(
        world, "set_wifi_network", router=R2, network="wifinet3", state="on"
    )
    assert not error and body["items"][0]["requested_state"] == "on"
    assert pressed(world) == [("switch", "turn_on", "switch.home_off")]


@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (
            ServiceValidationError(
                translation_domain="openwrt_router", translation_key="link_off_blocked"
            ),
            {"error": "action_refused", "reason": "link_off_blocked"},
        ),
        (
            HomeAssistantError(
                translation_domain="openwrt_router", translation_key="action_failed"
            ),
            {"error": "action_failed", "reason": "action_failed"},
        ),
        (
            HomeAssistantError("http://192.0.2.1 says no"),
            {"error": "action_failed"},
        ),
    ],
)
async def test_a_refusal_is_a_code_never_the_text(world, raised, expected) -> None:
    world.hass.services.async_call.side_effect = raised
    args = {"router": R2, "network": "default_radio0", "state": "off", "confirm": "yes"}
    body, error = await call(world, "set_wifi_network", **args)
    assert error and body == expected
    assert world.audit.actions[-1][2]["result"] != "done"


async def test_an_unavailable_entity_is_not_reported_as_done(world) -> None:
    world.states["button.reboot"] = "unavailable"
    body, error = await call(world, "reboot_router", router=R2, confirm="yes")
    assert error and body["error"] == "not_available"
    assert pressed(world) == []


async def test_unknown_targets(world) -> None:
    for name, args, code in (
        ("reboot_router", {"router": "nope"}, "unknown_router"),
        (
            "set_wifi_network",
            {"router": R2, "network": "x", "state": "on"},
            "unknown_network",
        ),
        ("restart_service", {"router": R2, "service": "x"}, "unknown_service"),
        ("wake_device", {"device_ref": "cli_0"}, "unknown_device"),
        ("reboot_router", {"router": R2, "confirm": "sure"}, "bad_argument"),
    ):
        body, error = await call(world, name, **args)
        assert error and body["error"] == code, name


async def test_refresh_polls_the_named_router_only(world) -> None:
    body, error = await call(world, "refresh_routers", router=R2)
    assert not error and [i["router_id"] for i in body["items"]] == [R2]
    assert world.coordinators[E2].async_refresh.await_count == 1
    assert world.coordinators["e1"].async_refresh.await_count == 0
    body, _error = await call(world, "refresh_routers")
    assert len(body["items"]) == 2
    assert world.coordinators["e1"].async_refresh.await_count == 1


async def test_refresh_says_when_a_router_did_not_answer(world) -> None:
    """Real poll or not: never the old data as if it were new (2026-12-28)."""
    body, _error = await call(world, "refresh_routers", router=R2)
    assert body["items"][0]["new_data"] is False

    def poll() -> None:
        world.ap().last_seen = datetime(2030, 1, 1, tzinfo=UTC)

    world.coordinators[E2].async_refresh.side_effect = poll
    body, _error = await call(world, "refresh_routers", router=R2)
    assert body["items"][0]["new_data"] is True


async def test_switching_answers_with_the_state_after_it(world) -> None:
    """The poll of the entity can still be waiting: then poll here."""
    coordinator = world.coordinators[E2]
    args = {"router": R2, "network": "wifinet3", "state": "on"}

    def poll() -> None:
        world.ap().wifi_radios[1]["enabled"] = True

    coordinator.async_refresh.side_effect = poll
    body, error = await call(world, "set_wifi_network", **args)
    assert not error and body["items"][0]["enabled"] is True
    assert coordinator.async_refresh.await_count == 1

    # already in the data: no second poll
    await call(world, "set_wifi_network", **args)
    assert coordinator.async_refresh.await_count == 1

    # the router does not answer after the switching
    coordinator.last_update_success = False
    body, _error = await call(world, "set_wifi_network", **args)
    assert body["items"][0]["enabled"] is None


async def test_package_check_returns_names(world) -> None:
    world.ap().updates_available = {"count": 1, "packages": [{"name": "luci-base"}]}
    body, error = await call(world, "check_package_updates", router=R2)
    assert not error and body["items"][0]["packages"] == ["luci-base"]
    assert pressed(world) == [("button", "press", "button.updates")]


async def test_wake_and_name_take_the_pseudonym(world) -> None:
    ref = device_ref(AP_MACS[0], KEY)
    with patch.object(wake, "async_wake", AsyncMock(return_value=(True, True))) as sent:
        body, error = await call(world, "wake_device", device_ref=ref)
    assert not error and body["items"][0]["signal_sent"] is True
    assert sent.await_args.args[1:] == (AP_MACS[0], "10.0.0.21")

    store = SimpleNamespace(async_save=AsyncMock())
    records = device_records.DeviceRecords(world.hass, store=store)
    with patch.object(device_records, "async_get_device_records", return_value=records):
        body, error = await call(world, "name_device", device_ref=ref, name="Tablet")
    assert not error and body["items"][0]["untrusted"] == {"name": "Tablet"}
    assert records.name_of(AP_MACS[0]) == "Tablet"


async def test_backup_runs_as_the_user_and_respects_the_module(world) -> None:
    runtime = SimpleNamespace(
        provider_conflict=False,
        enabled=lambda _rid: False,
        async_backup_now=AsyncMock(
            return_value=SimpleNamespace(
                created=True,
                record=SimpleNamespace(
                    backup_id="bkp_1", status=SimpleNamespace(value="verified")
                ),
            )
        ),
    )
    with patch.object(config_manager, "async_get_runtime", return_value=runtime):
        body, error = await call(world, "create_backup", router=R2)
        assert error and body == {"error": "not_available", "reason": "backups_off"}
        runtime.enabled = lambda _rid: True
        body, error = await call(world, "create_backup", router=R2)
        assert not error and body["items"][0]["status"] == "verified"
        assert runtime.async_backup_now.await_args.kwargs["actor"].user_id == ADMIN_ID
        runtime.async_backup_now.side_effect = RateLimitedError("wait", retry_after=5)
        body, error = await call(world, "create_backup", router=R2)
        assert error and body["error"] == "action_refused"


async def test_network_test_returns_the_finding(world) -> None:
    run = {
        "status": "completed",
        "finding": {"classification": "no_fault_detected", "extra": "secret"},
    }
    diag = SimpleNamespace(
        enabled=True, active=True, async_run_manual=AsyncMock(return_value=run)
    )
    with patch.object(diag_runtime, "async_get_net_diagnostics", return_value=diag):
        body, error = await call(world, "run_network_test")
    assert not error
    assert body["items"][0]["finding"]["classification"] == "no_fault_detected"
    assert "secret" not in str(body)


async def test_the_limit_for_actions_leaves_reading_alone(world) -> None:
    world.audit.actions_allowed = False
    body, error = await call(world, "reload_wifi", router=R2, confirm="yes")
    assert error and body == {"error": "action_limit"}
    assert pressed(world) == []
    _body, error = await call(world, "network_overview")
    assert not error


def test_audit_limit_and_one_entry_per_action() -> None:
    now = [0.0]
    audit = llm_audit.LlmAudit(MagicMock(), monotonic=lambda: now[0])
    allowed = [audit.allow_action("u") for _ in range(21)]
    assert allowed == [True] * 20 + [False]
    assert audit.allow_action("other") and audit.allow("u")
    now[0] = llm_audit.ACTION_LIMIT_WINDOW_S
    assert audit.allow_action("u")

    audit._api, audit._core = MagicMock(), SimpleNamespace(closed=False)
    audit.acted("reboot_router", "u", {"result": "needs_confirmation"})
    audit._api.emit.assert_not_called()
    for _ in range(2):
        audit.acted("reboot_router", "u", {"router_id": R2, "result": "done"})
    assert audit._api.emit.call_count == 2
    emitted = audit._api.emit.call_args
    assert emitted.args == ("llm_connector.action",)
    # filtered by router in the diagnostics and the panel
    assert emitted.kwargs["router_id"] == R2
    assert emitted.kwargs["dedup_key"] is None
    assert audit.counters["actions"] == 2


# --- clients of a network (found on the real installation, 2026-12-27) ----------------------


def _uci_radio(section: str, band: str, **more: Any) -> dict[str, Any]:
    """As the UCI path reports it: no kernel interface."""
    return {**RADIO, "ifname": "", "uci_section": section, "band": band, **more}


async def _networks(world: Any) -> dict[str, tuple[Any, Any]]:
    body, error = await call(world, "router_controls", router=R2)
    assert not error
    return {
        n["network"]: (n["interface"], n["clients"])
        for n in body["items"][0]["networks"]
    }


async def test_clients_are_counted_without_a_kernel_interface(world) -> None:
    data = world.ap()
    data.wifi_radios = [_uci_radio("w2", "2.4g"), _uci_radio("w5", "5g")]
    networks = await _networks(world)
    on_5g = sum(1 for c in data.clients if c["radio"] == "phy1-ap0")
    assert networks == {
        "w2": (None, len(data.clients) - on_5g),
        "w5": (None, on_5g),
    }
    assert on_5g > 0
    # the question before switching off names the same number
    body, _ = await call(
        world, "set_wifi_network", router=R2, network="w5", state="off"
    )
    assert body["items"][0]["clients"] == on_5g
    assert pressed(world) == []


async def test_an_unknown_number_of_clients_is_never_zero(world) -> None:
    data = world.ap()
    data.wifi_radios = [_uci_radio("a", "5g"), _uci_radio("b", "5g")]
    assert set(await _networks(world)) == {"a", "b"}
    assert [c for _i, c in (await _networks(world)).values()] == [None, None]
    data.wifi_radios = [_uci_radio("a", "5g", ssid="Other")]
    assert await _networks(world) == {"a": (None, 0)}
    data.clients = [{**data.clients[0], "ssid": ""}, *data.clients[1:]]
    assert await _networks(world) == {"a": (None, None)}


async def test_a_section_name_is_no_interface(world) -> None:
    radio = _uci_radio("w5", "5g", ifname="w5", ifname_is_section=True)
    world.ap().wifi_radios = [radio]
    interface, clients = (await _networks(world))["w5"]
    assert interface is None and clients > 0


async def test_firewall_runs_without_a_daemon(world) -> None:
    data = world.ap()
    data.services = [{"name": "firewall", "running": False, "enabled": True}]
    for instances, expected in ((None, None), ({"firewall": {}}, True), ({}, False)):
        data.service_instances = instances
        body, _ = await call(world, "router_controls", router=R2)
        assert body["items"][0]["services"][0]["running"] is expected


async def test_a_list_cut_by_its_limit_says_so(world) -> None:
    full, _ = await call(world, "list_clients", router=R2)
    assert full["truncated"] is False and "hint" not in full
    cut, _ = await call(world, "list_clients", router=R2, limit=1)
    assert len(cut["items"]) == 1 and cut["summary"]["total"] > 1
    assert cut["truncated"] is True and cut["hint"]


@pytest.mark.parametrize("name", ["AP Hall", "ap hall", "hall", " HALL "])
async def test_the_last_word_names_a_router(world, name) -> None:
    body, error = await call(world, "router_controls", router=name)
    assert not error and body["items"][0]["router_id"] == R2


@pytest.mark.parametrize("name", ["ap", "all", "hall ap", "-", "office hall"])
async def test_part_of_a_name_is_not_enough(world, name) -> None:
    body, _ = await call(world, "router_controls", router=name)
    assert body == {"error": "unknown_router"}


async def test_a_word_two_routers_share_names_none(world) -> None:
    world.entries[0].title = "Office Hall"
    body, _ = await call(world, "reboot_router", router="hall", confirm="yes")
    assert body == {"error": "unknown_router"} and pressed(world) == []
    # the full name still wins over the shared word
    world.entries[0].title = "Hall"
    body, _ = await call(world, "router_controls", router="hall")
    assert body["items"][0]["router_id"] != R2
