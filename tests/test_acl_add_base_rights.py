"""Repair button: add missing read rights to an approved (tiered) rights file.

Six real routers kept such a file when ACL v9 added /proc/stat. The button
adds exactly the missing read rights, keeps every approved tier and copies
the old file first; without the click nothing is written.
"""

from __future__ import annotations

import json
import shlex
import subprocess
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from test_acl_tiers import _api as acl_api

from custom_components.openwrt_router import acl_provisioning as acl_mod
from custom_components.openwrt_router import repairs
from custom_components.openwrt_router.acl_provisioning import (
    ACL_FILE_PATH,
    TIER_CONFIG_BACKUP_READ,
    TIER_RF_SCAN,
    TIER_RF_SURVEY,
    AclDeployError,
    AclRight,
    AclTierError,
    DeployedAclKind,
    add_base_read_rights,
    async_add_missing_base_rights,
    build_acl,
    classify_deployed_acl,
    missing_base_read_rights,
    render_acl,
    rights_from_acl,
)
from custom_components.openwrt_router.issues import ISSUE_ACL_BASE_RIGHTS_MISSING

PROC_STAT = AclRight("read", "file", "/proc/stat", "read")
ADD = "custom_components.openwrt_router.repairs.async_add_missing_base_rights"


def _v9(tiers=(TIER_CONFIG_BACKUP_READ,)) -> dict:
    """The file an admin approved before 1.82.0: marker v9, no /proc/stat."""
    acl = build_acl(tiers)
    del acl["root"]["read"]["file"]["/proc/stat"]
    acl["root"]["description"] = acl["root"]["description"].replace("v10;", "v9;")
    return acl


@pytest.mark.parametrize(
    "tiers",
    [(), (TIER_CONFIG_BACKUP_READ,), (TIER_CONFIG_BACKUP_READ, TIER_RF_SURVEY, TIER_RF_SCAN)],
)
def test_only_the_missing_right_is_added_and_the_file_is_current(tiers):
    old = _v9(tiers)
    before = json.dumps(old)
    new = add_base_read_rights(old)
    assert rights_from_acl(new) - rights_from_acl(old) == {PROC_STAT}
    assert rights_from_acl(old) <= rights_from_acl(new)
    assert classify_deployed_acl(new) is DeployedAclKind.TIERED_CURRENT
    assert json.dumps(old) == before  # the input is not changed


def test_hand_made_additions_and_unknown_tiers_survive():
    old = _v9()
    old["root"]["read"]["uci"].append("mwan3")
    old["other"] = {"description": "mine", "read": {"ubus": {"x": ["y"]}}}
    new = add_base_read_rights(old)
    assert rights_from_acl(new) - rights_from_acl(old) == {PROC_STAT}
    assert new["other"] == old["other"] and "mwan3" in new["root"]["read"]["uci"]
    old = _v9()
    old["root"]["description"] += ",future_tier"
    new = add_base_read_rights(old)
    assert new["root"]["description"] == old["root"]["description"]
    assert missing_base_read_rights(new) == ()


def test_odd_shapes_are_refused():
    old = _v9()
    old["root"]["description"] += ",future_tier"  # must be merged, not rebuilt
    old["root"]["read"]["file"] = ["not", "a", "table"]
    with pytest.raises(AclTierError):
        add_base_read_rights(old)
    with pytest.raises(AclTierError):
        add_base_read_rights(acl_mod.RPCD_ACL_CONTENT)


@pytest.mark.asyncio
async def test_backup_then_replace_then_restart_in_one_command(tmp_path):
    """The command runs in a real shell on a copy of the router's folders."""
    old_text = render_acl(_v9())
    api = acl_api(old_text)
    path = tmp_path / "acl.d" / "ha-openwrt-router.json"
    path.parent.mkdir()
    path.write_text(old_text)
    restarted = tmp_path / "restarted"

    async def run_ssh(command, timeout=10.0):
        local = command.replace("/usr/share/rpcd", str(tmp_path)).replace(
            "/etc/init.d/rpcd restart", f"touch {shlex.quote(str(restarted))}"
        )
        done = subprocess.run(["sh", "-c", local], capture_output=True, text=True)
        return done.stdout or None

    api._run_ssh = AsyncMock(side_effect=run_ssh)
    assert await async_add_missing_base_rights(api) == (PROC_STAT.describe(),)
    new = json.loads(path.read_text().replace(str(tmp_path), "/usr/share/rpcd"))
    assert new == build_acl([TIER_CONFIG_BACKUP_READ])
    (backup,) = tmp_path.glob("ha-openwrt-router.json.bak-*")
    assert backup.read_text() == old_text
    assert restarted.exists()
    assert api._run_ssh.await_count == 1
    assert [c.args[1] for c in api._call.await_args_list] == ["read"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "text",
    [
        render_acl(build_acl([TIER_RF_SURVEY])),  # complete
        json.dumps(acl_mod.RPCD_ACL_CONTENT),  # standard file: not ours to change
        "{broken",
    ],
)
async def test_nothing_missing_writes_nothing(text):
    api = acl_api(text)
    assert await async_add_missing_base_rights(api) == ()
    api._run_ssh.assert_not_awaited()


@pytest.mark.asyncio
async def test_failures_are_named():
    api = acl_api(render_acl(_v9()))
    api._run_ssh = AsyncMock(return_value=None)
    with pytest.raises(AclDeployError) as err:
        await async_add_missing_base_rights(api)
    assert err.value.reason == "ssh_failed"
    api = acl_api(None)
    with pytest.raises(AclDeployError) as err:
        await async_add_missing_base_rights(api)
    assert err.value.reason == "write_blocked"
    api._run_ssh.assert_not_awaited()


# -- dialog ---------------------------------------------------------------------------


def _entry(n: int, state=ConfigEntryState.LOADED):
    return SimpleNamespace(
        entry_id=f"e{n}", title=f"Router {n}", state=state,
        runtime_data=SimpleNamespace(api=f"api{n}"),
    )


async def _flow(entries, open_issues):
    hass = SimpleNamespace(config_entries=MagicMock())
    by_id = {e.entry_id: e for e in entries}
    hass.config_entries.async_get_entry.side_effect = by_id.get
    hass.config_entries.async_entries.return_value = entries
    flow = await repairs.async_create_fix_flow(
        hass,
        "acl_base_rights_missing_e1",
        {
            "entry_id": "e1", "kind": ISSUE_ACL_BASE_RIGHTS_MISSING,
            "router": "Router 1", "count": "1", "rights": "- `x`", "path": ACL_FILE_PATH,
        },
    )
    assert isinstance(flow, repairs.BaseRightsRepairFlow)
    flow.hass, flow.flow_id, flow.handler = hass, "f", "openwrt_router"
    registry = MagicMock()
    registry.async_get_issue.side_effect = lambda _d, i: (
        SimpleNamespace(active=open_issues[i[-2:]]) if i[-2:] in open_issues else None
    )
    return flow, hass, registry


@pytest.mark.asyncio
async def test_one_click_serves_all_routers_with_the_same_issue():
    entries = [_entry(1), _entry(2), _entry(3, ConfigEntryState.SETUP_RETRY), _entry(4), _entry(5)]
    flow, hass, registry = await _flow(entries, {"e2": True, "e3": True, "e5": False})
    with (
        patch(ADD, AsyncMock(return_value=("x",))) as add,
        patch.object(repairs.ir, "async_get", return_value=registry),
        patch.object(repairs, "async_clear_issue") as clear,
    ):
        form = await flow.async_step_init()
        assert form["type"] == "form" and form["step_id"] == "confirm_all"
        assert form["description_placeholders"]["others"] == "Router 2"
        assert form["description_placeholders"]["rights"] == "- `x`"
        add.assert_not_awaited()
        done = await flow.async_step_confirm_all({"all_routers": True})
    assert done["type"] == "create_entry"
    assert [c.args[0] for c in add.await_args_list] == ["api1", "api2"]
    assert [c.args[0] for c in hass.config_entries.async_schedule_reload.call_args_list] == ["e1", "e2"]
    clear.assert_called_once_with(hass, "acl_base_rights_missing_e2")


@pytest.mark.asyncio
async def test_only_this_router_when_the_box_is_off_or_it_is_the_only_one():
    for issues, step in (({"e2": True}, "confirm_all"), ({}, "confirm")):
        flow, _hass, registry = await _flow([_entry(1), _entry(2)], issues)
        with (
            patch(ADD, AsyncMock(return_value=("x",))) as add,
            patch.object(repairs.ir, "async_get", return_value=registry),
        ):
            assert (await flow.async_step_init())["step_id"] == step
            answer = {"all_routers": False} if issues else {}
            assert (await flow.async_step_confirm(answer))["type"] == "create_entry"
        add.assert_awaited_once_with("api1")


@pytest.mark.asyncio
async def test_a_failure_names_the_router_and_the_others_still_run():
    flow, hass, registry = await _flow([_entry(1), _entry(2)], {"e2": True})
    with (
        patch(ADD, AsyncMock(side_effect=[AclDeployError("ssh_failed", "x"), ("x",)])),
        patch.object(repairs.ir, "async_get", return_value=registry),
        patch.object(repairs, "async_clear_issue"),
    ):
        done = await flow.async_step_confirm_all({"all_routers": True})
    assert done["type"] == "abort" and done["reason"] == "write_failed"
    assert done["description_placeholders"]["router"] == "Router 1"
    hass.config_entries.async_schedule_reload.assert_called_once_with("e2")


@pytest.mark.asyncio
async def test_a_router_that_is_not_connected_is_not_touched():
    flow, _hass, registry = await _flow([_entry(1, ConfigEntryState.SETUP_RETRY)], {})
    with patch(ADD, AsyncMock()) as add, patch.object(repairs.ir, "async_get", return_value=registry):
        assert (await flow.async_step_confirm({}))["reason"] == "not_loaded"
    add.assert_not_awaited()
