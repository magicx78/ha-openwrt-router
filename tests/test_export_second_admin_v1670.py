"""Option ``export_second_admin``: another admin must approve an export."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from config_manager_kit import cm_env, stop
from core_test_provider import (
    short_tmp_path,  # noqa: F401 - short tmp_path (Windows path limit)
)
from core_testkit import OTHER_ADMIN_ID, USER_ID, FakeDisks, add_user
from test_config_views import ACK, backup, http

from custom_components.openwrt_router import config_flow as cf
from custom_components.openwrt_router.const import (
    OPTION_EXPORT_SECOND_ADMIN,
    export_second_admin,
)


@pytest.fixture
def disks():
    with FakeDisks().patch() as fake:
        yield fake


async def _env(disks: Any, tmp_path: Any, *, on: bool = True) -> Any:
    env = await cm_env(disks, tmp_path)
    if on:
        entry = env.hass.entries[0]
        entry.options = {**entry.options, OPTION_EXPORT_SECOND_ADMIN: True}
    env.hass.auth.async_get_users = AsyncMock(
        side_effect=lambda: list(env.hass.users.values())
    )
    return env


async def test_the_requester_cannot_approve_but_another_admin_can(disks, tmp_path):
    env = await _env(disks, tmp_path)
    async with http(env.hass) as h:
        bid = (await backup(h, env.rid))["backup_id"]
        asked = await h.post(f"/versions/{bid}/export", body={"artifact": "uci"})
        assert asked.status == 200
        assert asked.data["other_admin_required"] is True
        aid = asked.data["approval_id"]

        own = await h.post(f"/approvals/{aid}/approve", body=ACK)
        assert own.status == 403
        assert own.data["details"]["reason"] == "second_admin_required"
        assert (await h.post(f"/approvals/{aid}/download")).status == 409

        listed = (await h.get("/approvals", user=OTHER_ADMIN_ID)).data["approvals"]
        assert [(a["approval_id"], a["requested_by"]["mine"]) for a in listed] == [
            (aid, False)
        ]
        yes = await h.post(f"/approvals/{aid}/approve", body=ACK, user=OTHER_ADMIN_ID)
        assert yes.status == 200 and yes.data["status"] == "approved"

        # the requester finds it again, also after closing the window
        listed = (await h.get("/approvals")).data["approvals"]
        assert [(a["approval_id"], a["status"]) for a in listed] == [(aid, "approved")]
        # the approving admin cannot take the file
        path = f"/approvals/{aid}/download"
        assert (await h.post(path, user=OTHER_ADMIN_ID)).status in (403, 409)
        assert (await h.post(path, record=False)).status == 200
        assert (await h.get("/approvals")).data["approvals"] == []
    await stop(env)


async def test_the_rule_is_fixed_when_the_export_is_requested(disks, tmp_path):
    env = await _env(disks, tmp_path)
    async with http(env.hass) as h:
        bid = (await backup(h, env.rid))["backup_id"]
        asked = await h.post(f"/versions/{bid}/export", body={"artifact": "uci"})
        aid = asked.data["approval_id"]
        entry = env.hass.entries[0]
        entry.options = {**entry.options, OPTION_EXPORT_SECOND_ADMIN: False}
        assert (await h.post(f"/approvals/{aid}/approve", body=ACK)).status == 403
        # withdrawing the own request stays possible
        gone = await h.post(f"/approvals/{aid}/reject")
        assert gone.status == 200 and gone.data["status"] == "rejected"
    await stop(env)


@pytest.mark.parametrize(
    "other",
    [
        {"admin": False},
        {"admin": True, "active": False},
        {"admin": True, "system_generated": True},
    ],
)
async def test_without_a_second_admin_the_request_is_refused(disks, tmp_path, other):
    env = await _env(disks, tmp_path)
    add_user(env.hass, OTHER_ADMIN_ID, **other)
    async with http(env.hass) as h:
        bid = (await backup(h, env.rid))["backup_id"]
        resp = await h.post(f"/versions/{bid}/export", body={"artifact": "uci"})
        assert resp.status == 403
        assert resp.data["details"]["reason"] == "no_second_admin"
        assert (await h.get("/approvals")).data["approvals"] == []
        plain = await h.post(f"/versions/{bid}/export", user=USER_ID)
        assert plain.status == 403
        assert plain.data.get("details", {}).get("reason") != "no_second_admin"
    await stop(env)


async def test_off_by_default_and_other_actions_stay_as_they_were(disks, tmp_path):
    env = await _env(disks, tmp_path, on=False)
    async with http(env.hass) as h:
        bid = (await backup(h, env.rid))["backup_id"]
        asked = await h.post(f"/versions/{bid}/export", body={"artifact": "uci"})
        assert asked.data["other_admin_required"] is False
        aid = asked.data["approval_id"]
        assert (await h.post(f"/approvals/{aid}/approve", body=ACK)).status == 200

        # deleting a version is no export: the option does not touch it
        entry = env.hass.entries[0]
        entry.options = {**entry.options, OPTION_EXPORT_SECOND_ADMIN: True}
        ask = await h.post(f"/versions/{bid}/delete")
        assert ask.status == 200 and ask.data["other_admin_required"] is False
    env.hass.auth.async_get_users.assert_not_awaited()
    await stop(env)


def _entry(entry_id: str, **options: Any) -> Any:
    return SimpleNamespace(entry_id=entry_id, options=options, data={})


def test_one_switch_for_the_fleet() -> None:
    first, second = _entry("e1", keep=1), _entry("e2", keep=2)
    hass = MagicMock()
    hass.config_entries.async_entries.return_value = [first, second]

    def update(entry: Any, *, options: dict[str, Any]) -> None:
        entry.options = options

    hass.config_entries.async_update_entry.side_effect = update
    assert export_second_admin(hass) is False
    cf._write_export_second_admin_through(hass, first, True)
    assert second.options == {"keep": 2, OPTION_EXPORT_SECOND_ADMIN: True}
    assert first.options == {"keep": 1}  # saved by the flow itself
    assert export_second_admin(hass) is True
    (field,) = cf._export_second_admin_field(hass, first.options)
    assert field.default() is True  # the form shows the fleet state
    cf._write_export_second_admin_through(hass, first, False)
    assert export_second_admin(hass) is False
