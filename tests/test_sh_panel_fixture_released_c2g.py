"""Self-Healing C2-G: the sample answers of the tab with an OPEN delivery latch.

The dev mock ``?selfhealingmock=released`` and the frontend tests of the
approval flow read ``shFixtureReleased.json``. Like ``shFixture.json`` it is
not written by hand: this test opens the latch only in the test (fixture
``opened``; the shipped default stays shut, ``test_heal_c2_release_gate``),
drives the real engine over the approval path against the
``full_router_kit`` gateway (no real router) and asks the real routes:

* the router is named "AP Wohnzimmer" (entry title), as a user names it;
* one record that ended in MANUAL_RECOVERY_REQUIRED (the verification could
  not tell), which opened a breaker and held the router;
* one record waiting for approval (reached over the preflight route), with
  its preflight result, ticket and backup statement;
* a router hold and a paused fleet placed in the store, so the escalation
  block shows breaker, holds and the fleet pause;
* 1.59.10: the proposal before its preflight and the preflight refused
  with the reason ``netdiag_not_measured`` (409; right after a restart);
* the answers of the writing routes the tab shows: a mode change (200), an
  approval with a stale ticket (409 ``refused``), a missing confirmation
  (400) and an unknown record (404).

The world runs on the real clock (the guard dates its tickets with it), so
times, ids and hashes differ per run: the check below compares the SHAPE of
the checked-in file (every key path and value type) and the scenario, not
the bytes. No address, host, MAC or secret is in any answer (checked).

Regenerate after a deliberate change of an answer::

    SH_WRITE_FIXTURE=1 python -m pytest tests/test_sh_panel_fixture_released_c2g.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_testkit import ADMIN_ID, SECRET, USER_ID, add_user
from homeassistant.components.http import KEY_HASS_REFRESH_TOKEN_ID, KEY_HASS_USER
from homeassistant.helpers.http import KEY_AUTHENTICATED, KEY_HASS
from test_heal_c2_executor import opened
from test_heal_c2_verify_flow import _judge_until_end, _verifying, _vflow
from test_heal_store_v1530 import disks
from test_sh_panel_fixture_v1530 import _PRIVATE

from custom_components.openwrt_router import heal_journal as hj
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_views as hv
from custom_components.openwrt_router.topology_panel import _PANEL_ACCESS_KEY

__all__ = ["disks", "opened"]  # fixtures used here

FIXTURE = (
    Path(__file__).parents[1]
    / "custom_components/openwrt_router/frontend/topology/src/enterprise/selfhealing"
    / "shFixtureReleased.json"
)
B = hv.BASE_URL
S = hm.ActionState
FORBIDDEN = (SECRET, "192.168.1.1", "192.0.2.")
ROUTER_NAME = "AP Wohnzimmer"


def _auth(hass: Any) -> Any:
    @web.middleware
    async def middleware(request: web.Request, handler: Any) -> Any:
        user_id = request.headers.get("X-Test-User")
        if user_id:
            request[KEY_AUTHENTICATED] = True
            request[KEY_HASS_USER] = hass.users.get(user_id)
            token = request.headers.get("X-Test-Token")
            if token:
                request[KEY_HASS_REFRESH_TOKEN_ID] = token
        return await handler(request)

    return middleware


def _tokens() -> Any:
    by_id = {
        "t-admin": SimpleNamespace(
            id="t-admin", user=SimpleNamespace(id=ADMIN_ID), token_type="normal"
        ),
        "t-user": SimpleNamespace(
            id="t-user", user=SimpleNamespace(id=USER_ID), token_type="normal"
        ),
    }
    return by_id.get


async def build() -> dict[str, Any]:
    """Every answer the released tab needs, from the real routes."""
    flow, source = await _vflow()
    hass = flow.engine.hass
    flow.w.api.register_event_prefix(hj.EVENT_PREFIX, module=hj.MODULE)
    flow.w.api.register_audit_mandatory_types(hj.MANDATORY_TYPES, module=hj.MODULE)
    hass.is_stopping = False
    add_user(hass, USER_ID, admin=False)
    hass.auth.async_get_refresh_token = _tokens()
    # a name as a user gives it (the kit's default title "Router <entry_id>" is an id, no name)
    entry = hass.config_entries.async_get_entry(flow.engine.entry_for_router(flow.rid))
    entry.title = ROUTER_NAME
    out: dict[str, Any] = {}
    app = web.Application(middlewares=[_auth(hass)])
    app[KEY_HASS] = hass
    for view_class in hv.SELF_HEALING_VIEWS:
        view_class().register(hass, app, app.router)
    async with TestClient(TestServer(app)) as client:

        async def call(
            method: str, url: str, body: Any = None, *, user: str = ADMIN_ID
        ) -> dict[str, Any]:
            token = "t-admin" if user == ADMIN_ID else "t-user"
            headers = {"X-Test-User": user, "X-Test-Token": token}
            data = None if body is None else json.dumps(body)
            resp = await client.request(method, url, data=data, headers=headers)
            return {"status": resp.status, "body": json.loads(await resp.text())}

        # 1. a repair whose verification could not tell: MANUAL, breaker, hold
        manual = await _verifying(flow)
        source.none = True
        manual = await _judge_until_end(flow, manual.action_id)
        assert manual.state is S.MANUAL_RECOVERY_REQUIRED
        source.none = False
        # the admin released the hold, so a new preflight can run
        released = await call("POST", f"{B}/holds/release", {"router_id": flow.rid})
        assert released["status"] == 200, released

        # 2. a record waiting for approval, over the preflight route (the
        # guard's 30 s rate limit of the first preflight has passed)
        flow.w.api.guard._guard._calls.clear()
        origin = flow.proposed("inc-2")
        # 1.59.10: the proposal as the tab shows it before the preflight, and
        # the refusal right after a restart (no measurement of network
        # diagnostics yet: the source has no candidate and says why)
        out["detail_proposed"] = await call("GET", f"{B}/actions/{origin}")
        out["plan_proposed"] = await call("GET", f"{B}/plans?action_id={origin}")
        kept_candidate = source.candidate_action
        source.candidate_action = None
        source.refusal = lambda _engine, _record: "netdiag_not_measured"
        out["preflight_refused_netdiag"] = await call(
            "POST", f"{B}/actions/{origin}/preflight", {}
        )
        source.candidate_action = kept_candidate
        del source.refusal
        # the refusal booked no rate window: the same click right after works
        pre = await call("POST", f"{B}/actions/{origin}/preflight", {})
        assert pre["status"] == 202, pre
        await flow.idle()
        waiting = flow.store.get(pre["body"]["action"]["action_id"])
        assert waiting.state is S.WAITING_APPROVAL, waiting.history[-1].reason
        out["preflight_started"] = pre
        # what the tab asks for the selected record (1.59.9: a waiting
        # restart has a plan, so "Freigeben ..." can show); before the hold
        out["plan_waiting"] = await call(
            "GET", f"{B}/plans?action_id={waiting.action_id}"
        )

        # 3. a hold and a paused fleet, as the escalation shows them
        now = flow.store.now()
        flow.store.loop.place_hold(
            hm.RouterHold(
                router_id=flow.rid,
                reason=hm.HoldReason.OUTCOME_UNKNOWN,
                since=now,
                until=None,
                action_id=manual.action_id,
            )
        )
        flow.store.loop.fleet = hm.FleetPause(
            paused_until=now + 3600, since=now, reason="fleet_failures"
        )

        out["overview"] = await call("GET", f"{B}/overview")
        out["actions"] = await call("GET", f"{B}/actions?limit=200")
        out["detail_waiting"] = await call("GET", f"{B}/actions/{waiting.action_id}")
        out["detail_manual"] = await call("GET", f"{B}/actions/{manual.action_id}")
        out["plans"] = await call("GET", f"{B}/plans")
        out["settings"] = await call("GET", f"{B}/settings")
        # a non-admin while the panel is open to all: no controls, no names
        hass.data[_PANEL_ACCESS_KEY] = {flow.engine.entry_for_router(flow.rid): True}
        out["user_overview"] = await call("GET", f"{B}/overview", user=USER_ID)
        hass.data.pop(_PANEL_ACCESS_KEY, None)

        # 4. the writing routes' answers the tab shows
        approve = f"{B}/actions/{waiting.action_id}/approve"
        out["approve_stale"] = await call(
            "POST",
            approve,
            {
                "binding_hash": "0" * 64,
                "preflight_fingerprint": waiting.state_fingerprint,
                "acknowledged": [hv.ACK_SAVED_CONFIG_IS_RUNNING],
            },
        )
        out["approve_no_ack"] = await call(
            "POST",
            approve,
            {
                "binding_hash": waiting.approval.binding_hash,
                "preflight_fingerprint": waiting.state_fingerprint,
                "acknowledged": [],
            },
        )
        out["unknown_action"] = await call(
            "POST", f"{B}/actions/rem_{'f' * 32}/reject", {}
        )
        out["settings_saved"] = await call(
            "POST", f"{B}/settings", {"router_id": flow.rid, "mode": "approval"}
        )
    return out


def _shape(value: Any) -> Any:
    """Key paths and value types; lists by the union of their items."""
    if isinstance(value, dict):
        return {k: _shape(v) for k, v in sorted(value.items())}
    if isinstance(value, list):
        items = [json.dumps(_shape(v), sort_keys=True) for v in value]
        return sorted(set(items))
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "number"
    return type(value).__name__


def _dump(doc: dict[str, Any]) -> str:
    return json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


async def test_the_released_fixture_is_the_real_route_answer(
    disks: Any, opened: None
) -> None:
    doc = await build()
    ov = doc["overview"]["body"]
    assert ov["write_path"] is True and ov["write_path_released"] is True
    assert ov["release_mode"] == "approval_only"
    assert ov["viewer"] == {"admin": True, "session": True}
    assert [r["name"] for r in ov["routers"]] == [ROUTER_NAME]
    assert ROUTER_NAME not in json.dumps(doc["user_overview"])
    esc = ov["escalation"]
    kinds = {item["kind"] for item in esc["items"]}
    assert {"breaker_open", "router_held"} <= kinds
    assert esc["fleet"]["paused"] is True
    states = {a["state"] for a in doc["actions"]["body"]["actions"]}
    assert {"waiting_approval", "manual_recovery_required"} <= states
    waiting = doc["detail_waiting"]["body"]["action"]
    assert waiting["approval"]["status"] == "pending"
    assert waiting["approval"]["binding_hash"]
    assert waiting["state_fingerprint"]
    assert waiting["preflight"]
    (plan,) = doc["plan_waiting"]["body"]["plans"]
    assert plan["action_id"] == waiting["action_id"]
    assert plan["action_type"] == "service.restart"
    proposed = doc["detail_proposed"]["body"]["action"]
    assert (proposed["state"], proposed["action_type"]) == (
        "proposed",
        "observe.evaluate",
    )
    refused = doc["preflight_refused_netdiag"]
    assert refused["status"] == 409
    assert refused["body"]["code"] == "refused"
    assert refused["body"]["details"] == {"reason": "netdiag_not_measured"}
    assert doc["approve_stale"]["status"] == 409
    assert doc["approve_stale"]["body"]["code"] == "refused"
    assert doc["approve_no_ack"]["status"] == 400
    assert doc["unknown_action"]["status"] == 404
    assert doc["settings_saved"]["status"] == 200
    assert doc["settings_saved"]["body"]["ok"] is True
    assert doc["user_overview"]["body"]["viewer"]["admin"] is False
    text = _dump(doc)
    for needle in FORBIDDEN:
        assert needle not in text, needle
    assert not _PRIVATE.search(text), _PRIVATE.search(text)
    if os.environ.get("SH_WRITE_FIXTURE") == "1":
        FIXTURE.write_text(text, encoding="utf-8")
    kept = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert _shape(kept) == _shape(doc), (
        "shFixtureReleased.json differs in shape from the routes' answers; "
        "regenerate it with SH_WRITE_FIXTURE=1 (see the module docstring)"
    )
