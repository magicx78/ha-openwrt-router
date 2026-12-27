"""Self-Healing released for single routers (``heal_engine.HEAL_TRIAL``).

Both latches stay shut. A router whose owner agreed to a supervised first run
is listed by the SHA-256 of its config entry id; everything else stays
locked. Simulated routers only.
"""

from __future__ import annotations

import ast
import dataclasses
import hashlib
import re
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from core_testkit import FakeDisks, add_users
from test_diag_runtime import disk, ni_disks
from test_heal_auto import PKG, repairs
from test_heal_auto_live import _failed_on_an_ap, _tick, _writes
from test_heal_c2_executor import ADMIN, PLAIN, RESTART, SESSION, opened
from test_heal_c2_facts import core
from test_heal_c2_write_routes import AUTOMATION, SETTINGS, Http, http
from test_heal_c2i_live_facts import R1, Live, live
from test_heal_engine_v1530 import E1, E2, R2
from test_heal_guard_buttons_v1530 import _no_ssh
from test_heal_store_v1530 import disks
from test_heal_x_engine_v1530 import quiet_security

from custom_components.openwrt_router import heal_auto as ha
from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_guard as hg
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_views as hv

__all__ = [
    "core",
    "disk",
    "disks",
    "http",
    "live",
    "ni_disks",
    "opened",
    "quiet_security",
]

M = hm.HealMode
S = hm.ActionState


def _on_trial(monkeypatch: pytest.MonkeyPatch, *entry_ids: str) -> None:
    digests = {hashlib.sha256(e.encode()).hexdigest() for e in entry_ids}
    monkeypatch.setattr(he, "HEAL_TRIAL", frozenset(digests))


def test_as_delivered_one_router_is_on_trial_and_both_latches_are_shut() -> None:
    """Do not change this to make another test pass: every further router
    needs the user's explicit yes."""
    assert (he.WRITE_PATH_RELEASED, he.AUTO_HEAL_RELEASED) == (False, False)
    assert len(he.HEAL_TRIAL) == 1
    assert all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in he.HEAL_TRIAL)
    for entry_id in (None, "", E1, *he.HEAL_TRIAL):
        assert he.write_path_released(entry_id) is False
        assert he.auto_heal_released(entry_id) is False


def test_the_list_is_a_code_constant() -> None:
    found = []
    for path in sorted(PKG.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Name)
                and node.id == "HEAL_TRIAL"
                and isinstance(node.ctx, ast.Store)
            ) or (isinstance(node, ast.Constant) and node.value == "HEAL_TRIAL"):
                found.append(path.name)
    assert set(found) == {"heal_engine.py"}
    assert len(found) == 2  # the definition and its name in __all__


# --- the automatic, from the polls to the one call -----------------------------------------


@pytest.mark.usefixtures("quiet_security")
async def test_the_router_on_trial_is_repaired_once(
    live: Live, disks: FakeDisks, monkeypatch: pytest.MonkeyPatch
) -> None:
    _on_trial(monkeypatch, E1)
    await _failed_on_an_ap(live, disks)
    await _tick(live)
    assert _writes(live) == [RESTART]
    [record] = repairs(live.engine)
    assert record.state is S.VERIFYING and he.is_automatic(record)


@pytest.mark.usefixtures("quiet_security")
async def test_another_router_stays_locked_even_on_automatic(
    live: Live, disks: FakeDisks, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R1 has the fault and a stored Auto-Heal mode, but only R2 is on trial."""
    _on_trial(monkeypatch, E2)
    await _failed_on_an_ap(live, disks)
    await _tick(live)
    engine = live.engine
    assert _writes(live) == [] and repairs(engine) == []
    [row] = engine.store.auto_log
    assert row["outcome"] == ha.WOULD_REPAIR  # still only the dry run
    assert engine._call_gate(R1, None) == he.BLOCK_NOT_RELEASED
    [fault] = [a for a in engine.store.open_actions() if a.router_id == R1]
    refused = await engine.async_request_preflight(
        fault.action_id, ADMIN, token_type=SESSION
    )
    assert refused.code == he.BLOCK_NOT_RELEASED


@pytest.mark.usefixtures("quiet_security")
async def test_a_router_on_trial_waits_for_its_own_yes(
    live: Live, disks: FakeDisks, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The release alone changes nothing: the mode stays Observe."""
    _on_trial(monkeypatch, E1)
    await _failed_on_an_ap(live, disks)
    store = live.engine.store
    store.set_settings(dataclasses.replace(store.settings, routers={}))
    await _tick(live)
    assert _writes(live) == [] and repairs(live.engine) == []


@pytest.mark.usefixtures("quiet_security")
async def test_no_repair_while_a_firmware_update_holds_the_router(
    live: Live, disks: FakeDisks, monkeypatch: pytest.MonkeyPatch
) -> None:
    _on_trial(monkeypatch, E1)
    await _failed_on_an_ap(live, disks)
    monkeypatch.setattr(he, "async_get_self_healing", lambda _h: live.engine)
    async with hg.async_manual_action(
        live.engine.hass, E1, hg.ManualAction.ROUTER_FIRMWARE, hg.TARGET_SYSTEM
    ):
        await _tick(live)
        assert _writes(live) == []
    await _tick(live)  # and not right after it either
    assert _writes(live) == []


# --- the choice ------------------------------------------------------------------------------


@pytest.mark.usefixtures("quiet_security")
async def test_one_choice_for_all_reaches_only_the_router_on_trial(
    live: Live, disks: FakeDisks, monkeypatch: pytest.MonkeyPatch
) -> None:
    _on_trial(monkeypatch, E1)
    await _failed_on_an_ap(live, disks)
    engine = live.engine
    store = engine.store
    store.set_settings(dataclasses.replace(store.settings, routers={}))
    hass = engine.hass
    hass.users = {}
    hass.auth = SimpleNamespace(
        async_get_user=AsyncMock(side_effect=lambda uid: hass.users.get(uid))
    )
    add_users(hass)
    monkeypatch.setattr(engine, "_router_loaded", lambda _rid: True)
    monkeypatch.setattr(engine, "router_loaded", lambda _rid: True)
    monkeypatch.setattr(engine, "router_ids", lambda: [R1, R2])
    with _no_ssh():
        no = await engine.async_set_automation(M.APPROVAL, PLAIN, token_type=SESSION)
        assert no.code == "actor_not_admin"
        for other in (
            await engine.async_set_automation(
                M.APPROVAL, ADMIN, token_type=SESSION, router_id=R2
            ),
            await engine.async_set_mode(R2, M.APPROVAL, ADMIN, token_type=SESSION),
        ):
            assert other.code == he.BLOCK_NOT_RELEASED
        done = await engine.async_set_automation(
            M.AUTO_HEAL, ADMIN, token_type=SESSION, standing_consent=True
        )
    assert done.ok, done.code
    assert store.settings.router(R1).mode is M.AUTO_HEAL
    assert store.settings.router(R2).mode is M.OBSERVE
    body = hv.automation_body(engine, admin=True, now=1.0)
    assert (body["trial"], body["auto_released"], body["choice"]) == (
        True,
        True,
        "auto",
    )
    assert {r["router_id"]: r["released"] for r in body["routers"]} == {
        R1: True,
        R2: False,
    }


async def test_the_routes_open_only_for_the_router_on_trial(
    http: Http, monkeypatch: pytest.MonkeyPatch
) -> None:
    flow = http.flow
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", False)
    entry_id = flow.engine.entry_for_router(flow.rid)
    ask = {"router_id": flow.rid, "mode": "approval"}
    _on_trial(monkeypatch, "another-entry")
    status, answer = await http.post(SETTINGS, ask)
    assert (status, answer["code"]) == (403, he.BLOCK_NOT_RELEASED)
    _on_trial(monkeypatch, entry_id)
    assert (await http.post(SETTINGS, ask))[0] == 200
    status, answer = await http.post(
        SETTINGS, {"router_id": f"rtr_{'9' * 32}", "mode": "approval"}
    )
    assert (status, answer["code"]) == (403, he.BLOCK_NOT_RELEASED)
    status, answer = await http.post(AUTOMATION, {"choice": "ask"}, token="t-llat")
    assert (status, answer["code"]) == (403, he.TOKEN_TYPE_NOT_ALLOWED)
