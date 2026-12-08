"""Self-Healing 1.59.9: the ``plans`` route answers for a waiting restart.

Found at the acceptance on the real network (2026-12-08): a
``service.restart`` record in WAITING_APPROVAL never showed "Freigeben …"
in the tab. The tab asks ``plans?action_id=<id>`` for the record and hides
the button while it has no plan (``executionStoppers`` -> ``plan_unknown``);
the route listed only ``observe.evaluate`` records, so the answer was
``plans: []``.

Covered here: the route plans the waiting restart (by id and in the
router's list), its ``blocked_by`` still names what stops the execution,
the route stays admin-only, and the planned action types are a closed list.

The delivery latch stays closed in production; the fixture ``opened`` of the
test environment opens it here. Router names are roles; no address.
"""

from __future__ import annotations

from typing import Any

from core_testkit import USER_ID
from test_heal_c2_executor import opened
from test_heal_c2_write_routes import _waiting, http
from test_heal_guard_buttons_v1530 import _no_ssh
from test_heal_store_v1530 import disks

from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_views as hv

__all__ = ["disks", "http", "opened"]  # fixtures used here

PLANS = f"{hv.BASE_URL}/plans"


async def test_the_waiting_restart_has_a_plan(http: Any) -> None:
    record = await _waiting(http)
    assert record.action_type == he.SERVICE_RESTART
    status, body = await http.get(f"{PLANS}?action_id={record.action_id}")
    assert status == 200, body
    plans = [p for p in body["plans"] if p["action_id"] == record.action_id]
    assert len(plans) == 1, body
    plan = plans[0]
    assert plan["action_type"] == he.SERVICE_RESTART
    assert plan["state"] == "waiting_approval"
    # nothing stops the execution: the tab offers "Freigeben …"
    assert plan["blocked_by"] == []
    assert plan["executable"] is False  # the plan never executes anything


async def test_the_router_list_holds_the_waiting_restart(http: Any) -> None:
    record = await _waiting(http)
    status, body = await http.get(f"{PLANS}?router_id={record.router_id}")
    assert status == 200, body
    ids = {p["action_id"] for p in body["plans"]}
    assert record.action_id in ids


async def test_the_plan_of_a_waiting_restart_names_a_hold(http: Any) -> None:
    record = await _waiting(http)
    http.flow.w.hold()
    _, body = await http.get(f"{PLANS}?action_id={record.action_id}")
    (plan,) = body["plans"]
    assert he.BLOCK_ROUTER_HELD in plan["blocked_by"]


async def test_the_plans_route_stays_admin_only(http: Any) -> None:
    record = await _waiting(http)
    resp = await http.client.get(
        f"{PLANS}?action_id={record.action_id}",
        headers={"X-Test-User": USER_ID, "X-Test-Token": "t-user"},
    )
    assert resp.status == 403


async def test_a_restart_past_its_approval_has_no_plan(http: Any) -> None:
    """Only the waiting restart is planned (review of 1.59.9, P3): once
    approved, executed and verifying, the route lists no plan for it."""
    flow = http.flow
    record = await _waiting(http)
    with _no_ssh():
        result = await flow.approve(record)
        await flow.idle()
    assert result.ok, result.code
    state = flow.store.get(record.action_id).state
    assert state is not hm.ActionState.WAITING_APPROVAL, state
    _, body = await http.get(f"{PLANS}?action_id={record.action_id}")
    assert body["plans"] == []
    _, body = await http.get(f"{PLANS}?router_id={record.router_id}")
    assert record.action_id not in {p["action_id"] for p in body["plans"]}


def test_the_planned_action_types_are_a_closed_list() -> None:
    assert hv.PLANNED_ACTION_TYPES == frozenset({he.OBSERVE_ACTION, he.SERVICE_RESTART})
    assert hv.PLANNED_RESTART_STATES == frozenset({hm.ActionState.WAITING_APPROVAL})
