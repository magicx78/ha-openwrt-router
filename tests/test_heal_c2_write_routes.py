"""Self-Healing C2-E: the writing routes (plan 2026-12-06, section 3).

``POST settings`` (mode Observe/Approval), ``POST actions/{id}/preflight``,
``approve``, ``reject``, ``cancel``, ``escalate`` and ``POST holds/release``
over the real core, guard, store, engine and the ``full_router_kit``
gateway (no real router). Covered:

* rights in order: 401 (no user), 403 for every non-admin (also while the
  panel is open to all), 403 ``token_type_not_allowed`` for a long-lived
  token, no token or another user's token (E5), 410, 503;
* strict bodies (known keys, closed lists, ids by pattern and against the
  store), 413, no echo of the input;
* the approval: the confirmation ``saved_config_is_running`` (E3) is
  mandatory, an old, consumed or foreign ticket is refused, a repeated or
  racing approval calls the router exactly once (AK4), a router that is not
  loaded is refused;
* maintenance, an open breaker and a Security Center veto also block on
  this path; an audit entry per call; no address, hostname or secret in
  any answer.
"""

from __future__ import annotations

import asyncio
import json
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_testkit import ADMIN_ID, SECRET, USER_ID, add_user
from homeassistant.components.http import KEY_HASS_REFRESH_TOKEN_ID, KEY_HASS_USER
from homeassistant.helpers.http import KEY_AUTHENTICATED, KEY_HASS
from test_heal_c2_executor import Flow, opened
from test_heal_guard_buttons_v1530 import _no_ssh
from test_heal_store_v1530 import disks

from custom_components.openwrt_router import heal_journal as hj
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_views as hv
from custom_components.openwrt_router.topology_panel import (
    _PANEL_ACCESS_KEY,
    _PANEL_VIEW_DISABLED_KEY,
)

__all__ = ["disks", "opened"]  # fixtures used here

S = hm.ActionState
ACK = [hv.ACK_SAVED_CONFIG_IS_RUNNING]
# the router entry's address in the core test kit and the password
FORBIDDEN = (SECRET, "192.168.1.1", "192.0.2.")
SETTINGS = f"{hv.BASE_URL}/settings"
RELEASE = f"{hv.BASE_URL}/holds/release"
AUTOMATION = hv.SelfHealingAutomationView.url
BREAKER_ACK = f"{hv.BASE_URL}/breakers/acknowledge"


def url(action_id: str, step: str) -> str:
    return f"{hv.BASE_URL}/actions/{action_id}/{step}"


# --- the test server ------------------------------------------------------------------------


class Tokens:
    """Refresh tokens by id, as ``hass.auth`` keeps them."""

    def __init__(self) -> None:
        self.by_id: dict[str, Any] = {}

    def add(self, token_id: str, user_id: str, token_type: str) -> str:
        self.by_id[token_id] = SimpleNamespace(
            id=token_id, user=SimpleNamespace(id=user_id), token_type=token_type
        )
        return token_id

    def get(self, token_id: str) -> Any:
        return self.by_id.get(token_id)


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


class Http:
    def __init__(self, client: TestClient, flow: Flow) -> None:
        self.client = client
        self.flow = flow
        self.texts: list[str] = []

    async def post(
        self,
        path: str,
        body: Any = None,
        *,
        user: str | None = ADMIN_ID,
        token: str | None = "t-admin",
        raw: bytes | None = None,
        query: str = "",
    ) -> tuple[int, Any]:
        headers: dict[str, str] = {}
        if user:
            headers["X-Test-User"] = user
        if token:
            headers["X-Test-Token"] = token
        data = raw if raw is not None else (None if body is None else json.dumps(body))
        resp = await self.client.post(path + query, data=data, headers=headers)
        text = await resp.text()
        self.texts.append(text)
        if resp.status != 401:
            assert resp.headers.get("Cache-Control") == "no-store", text
        try:
            return resp.status, json.loads(text)
        except ValueError:
            return resp.status, text

    async def get(self, path: str) -> tuple[int, Any]:
        resp = await self.client.get(
            path, headers={"X-Test-User": ADMIN_ID, "X-Test-Token": "t-admin"}
        )
        text = await resp.text()
        self.texts.append(text)
        return resp.status, json.loads(text)

    def audits(self) -> int:
        return len(list(self.flow.w.api.events(limit=5000)))


@pytest.fixture
async def http(disks: Any, opened: None) -> Any:
    flow = await Flow().start()
    hass = flow.engine.hass
    # what the engine's journal registers when it binds to the core
    flow.w.api.register_event_prefix(hj.EVENT_PREFIX, module=hj.MODULE)
    flow.w.api.register_audit_mandatory_types(hj.MANDATORY_TYPES, module=hj.MODULE)
    hass.is_stopping = False
    add_user(hass, USER_ID, admin=False)
    tokens = Tokens()
    tokens.add("t-admin", ADMIN_ID, "normal")
    tokens.add("t-user", USER_ID, "normal")
    tokens.add("t-llat", ADMIN_ID, "long_lived_access_token")
    tokens.add("t-system", ADMIN_ID, "system")
    tokens.add("t-other", USER_ID, "normal")  # a session of another user
    hass.auth.async_get_refresh_token = tokens.get
    app = web.Application(middlewares=[_auth(hass)])
    app[KEY_HASS] = hass
    for view_class in hv.SELF_HEALING_VIEWS:
        view_class().register(hass, app, app.router)
    async with TestClient(TestServer(app)) as client:
        h = Http(client, flow)
        yield h
    for text in h.texts:
        for needle in FORBIDDEN:
            assert needle not in text, needle


def _approve_body(record: hm.RemediationAction, ack: Any = ACK) -> dict[str, Any]:
    return {
        "binding_hash": record.approval.binding_hash,
        "preflight_fingerprint": record.state_fingerprint,
        "acknowledged": ack,
    }


async def _waiting(http: Http) -> hm.RemediationAction:
    """A record in WAITING_APPROVAL, reached over the preflight route."""
    flow = http.flow
    source = flow.proposed()
    status, body = await http.post(url(source, "preflight"), {})
    assert status == 202, body
    assert body["ok"] is True and body["code"] == "preflight_started"
    await flow.idle()
    record = flow.store.get(body["action"]["action_id"])
    assert record.state is S.WAITING_APPROVAL, record.history[-1].reason
    return record


def _all_routes(record_id: str, rid: str) -> list[tuple[str, Any]]:
    return [
        (SETTINGS, {"router_id": rid, "mode": "observe"}),
        (url(record_id, "preflight"), {}),
        (url(record_id, "approve"), None),
        (url(record_id, "reject"), {}),
        (url(record_id, "cancel"), {}),
        (url(record_id, "escalate"), {}),
        (RELEASE, {"router_id": rid}),
        # C2-H
        (RELEASE, {"fleet": True}),
        (
            BREAKER_ACK,
            {"router_id": rid, "action_type": "service.restart", "component": "dns"},
        ),
        (url(record_id, "release-stuck"), {}),
        # docs section 19: the choice for the whole home
        (AUTOMATION, {"choice": "watch"}),
    ]


# --- the route table ------------------------------------------------------------------------


def test_the_writing_routes_are_the_seven_of_the_plan() -> None:
    assert hv.WRITE_ROUTES == {
        SETTINGS,
        RELEASE,
        *(url("{action_id}", s) for s in ("preflight", "approve")),
        *(url("{action_id}", s) for s in ("reject", "cancel", "escalate")),
        # C2-H: breaker acknowledgement and the release of a stuck record
        BREAKER_ACK,
        url("{action_id}", "release-stuck"),
        AUTOMATION,  # docs section 19
    }
    for view in hv.SELF_HEALING_VIEWS:
        assert view.requires_auth is True
        if view.url in hv.WRITE_ROUTES:
            assert hasattr(view, "post") and issubclass(view, hv._WriteView)
        else:
            assert not hasattr(view, "post")
    assert set(hv.SETTABLE_MODES) == {"observe", "approval"}
    assert hv.ACKNOWLEDGEMENTS == {"saved_config_is_running"}


# --- rights ---------------------------------------------------------------------------------


async def test_no_user_is_401(http: Http) -> None:
    record = await _waiting(http)
    for path, body in _all_routes(record.action_id, http.flow.rid):
        status, _ = await http.post(path, body or {}, user=None, token=None)
        assert status == 401, path


@pytest.mark.parametrize("panel_open", [False, True])
async def test_a_non_admin_is_refused_everywhere(http: Http, panel_open: bool) -> None:
    flow = http.flow
    record = await _waiting(http)
    if panel_open:
        flow.engine.hass.data[_PANEL_ACCESS_KEY] = {"entry": True}
    before = dict(flow.store.actions)
    settings = flow.store.settings
    for path, body in _all_routes(record.action_id, flow.rid):
        audits = http.audits()
        status, answer = await http.post(
            path, body or _approve_body(record), user=USER_ID, token="t-user"
        )
        assert status == 403, path
        assert answer["code"] == "authorization_denied"
        assert http.audits() > audits, path  # an audit entry per call
    await flow.idle()
    assert dict(flow.store.actions) == before
    assert flow.store.settings == settings
    assert flow.writes() == []


@pytest.mark.parametrize("token", ["t-llat", "t-system", "t-other", None, "t-none"])
async def test_a_long_lived_token_is_refused_everywhere(
    http: Http, token: str | None
) -> None:
    """E5: only a login session of the same user decides."""
    flow = http.flow
    record = await _waiting(http)
    before = dict(flow.store.actions)
    for path, body in _all_routes(record.action_id, flow.rid):
        audits = http.audits()
        status, answer = await http.post(
            path, body or _approve_body(record), token=token
        )
        assert status == 403, path
        assert answer["code"] == "token_type_not_allowed"
        assert http.audits() > audits, path
    await flow.idle()
    assert dict(flow.store.actions) == before
    assert flow.writes() == []


async def test_410_and_503(http: Http) -> None:
    flow = http.flow
    record = await _waiting(http)
    hass = flow.engine.hass
    hass.data[_PANEL_VIEW_DISABLED_KEY] = True
    status, answer = await http.post(url(record.action_id, "reject"), {})
    assert (status, answer["code"]) == (410, "integration_not_loaded")
    hass.data[_PANEL_VIEW_DISABLED_KEY] = False
    await flow.engine.async_stop()
    status, answer = await http.post(url(record.action_id, "reject"), {})
    assert (status, answer["code"]) == (503, "not_running")
    assert flow.writes() == []


# --- strict bodies --------------------------------------------------------------------------


async def test_bodies_are_strict(http: Http) -> None:
    flow = http.flow
    record = await _waiting(http)
    rid = flow.rid
    bad: list[tuple[str, Any, int, str | None]] = [
        (SETTINGS, {"router_id": rid, "mode": "auto_heal"}, 400, "mode"),
        (SETTINGS, {"router_id": rid, "mode": "AUTO"}, 400, "mode"),
        (SETTINGS, {"router_id": rid}, 400, "mode"),
        (SETTINGS, {"router_id": "192.168.1.1", "mode": "observe"}, 400, "router_id"),
        (SETTINGS, {"router_id": rid, "mode": "observe", "x": 1}, 400, "body"),
        (SETTINGS, ["observe"], 400, "body"),
        (url(record.action_id, "reject"), {"reason": "x"}, 400, "body"),
        (url("rem_xyz", "reject"), {}, 400, "action_id"),
        (url(record.action_id, "approve"), {}, 400, "binding_hash"),
        (
            url(record.action_id, "approve"),
            {**_approve_body(record), "binding_hash": "abc"},
            400,
            "binding_hash",
        ),
        (
            url(record.action_id, "approve"),
            _approve_body(record, ack=["ignore_config"]),
            400,
            "acknowledged",
        ),
        (
            url(record.action_id, "approve"),
            _approve_body(record, ack=ACK * 2),
            400,
            "acknowledged",
        ),
        (
            url(record.action_id, "approve"),
            _approve_body(record, ack="saved_config_is_running"),
            400,
            "acknowledged",
        ),
        (
            url(record.action_id, "approve"),
            _approve_body(record, ack=True),
            400,
            "acknowledged",
        ),
        (RELEASE, {"router_id": None}, 400, "router_id"),
    ]
    for path, body, want, field in bad:
        audits = http.audits()
        status, answer = await http.post(path, body)
        assert status == want, (path, body, answer)
        assert answer["details"].get("field") == field, (path, body, answer)
        assert http.audits() > audits
        # never the input in the answer
        assert "192.168" not in json.dumps(answer)
        assert "auto_heal" not in json.dumps(answer)
    status, answer = await http.post(SETTINGS, raw=b"{not json")
    assert status == 400
    status, answer = await http.post(SETTINGS, raw=b"x" * 9000)
    assert status == 413
    status, answer = await http.post(
        SETTINGS, {"router_id": rid, "mode": "observe"}, query="?a=1"
    )
    assert status == 400
    await flow.idle()
    assert flow.store.get(record.action_id).state is S.WAITING_APPROVAL
    assert flow.store.settings.router(rid).mode is hm.HealMode.APPROVAL
    assert flow.writes() == []


async def test_ids_are_checked_against_the_store(http: Http) -> None:
    flow = http.flow
    unknown = "rem_" + "a" * 32
    for step in ("preflight", "reject", "cancel", "escalate"):
        status, answer = await http.post(url(unknown, step), {})
        assert (status, answer["code"]) == (404, "unknown_action"), step
    status, answer = await http.post(
        url(unknown, "approve"),
        {
            "binding_hash": "0" * 64,
            "preflight_fingerprint": "0" * 64,
            "acknowledged": ACK,
        },
    )
    assert (status, answer["code"]) == (404, "unknown_action")
    other = "rtr_" + "b" * 32
    status, answer = await http.post(SETTINGS, {"router_id": other, "mode": "approval"})
    assert status == 409 and answer["details"]["reason"] == "router_not_loaded"
    assert other not in flow.store.settings.routers


# --- the mode -------------------------------------------------------------------------------


async def test_the_mode_switches_between_observe_and_approval(http: Http) -> None:
    flow = http.flow
    for mode in ("observe", "approval", "observe"):
        audits = http.audits()
        status, answer = await http.post(
            SETTINGS, {"router_id": flow.rid, "mode": mode}
        )
        assert status == 200, answer
        assert answer == {"v": 1, "ok": True, "code": f"mode_{mode}", "action": None}
        assert flow.store.settings.router(flow.rid).mode.value == mode
        assert http.audits() > audits  # the guard's decide step
    status, settings = await http.get(SETTINGS)
    assert status == 200
    assert settings["settings"]["routers"][flow.rid]["mode"] == "observe"


async def test_the_mode_of_an_unloaded_router_is_refused(http: Http) -> None:
    flow = http.flow
    flow.load_router(loaded=False)
    status, answer = await http.post(
        SETTINGS, {"router_id": flow.rid, "mode": "observe"}
    )
    assert status == 409 and answer["details"]["reason"] == "router_not_loaded"
    assert flow.store.settings.router(flow.rid).mode is hm.HealMode.APPROVAL


# --- the approval ---------------------------------------------------------------------------


async def test_an_approval_needs_the_confirmation(http: Http) -> None:
    flow = http.flow
    record = await _waiting(http)
    path = url(record.action_id, "approve")
    # the route demands the confirmation itself (review of C2-E, P3-6)
    status, answer = await http.post(path, _approve_body(record, ack=[]))
    assert status == 400
    await flow.idle()
    assert flow.store.get(record.action_id).state is S.WAITING_APPROVAL
    assert flow.writes() == []
    with _no_ssh():
        status, answer = await http.post(path, _approve_body(record))
        assert status == 200 and answer["code"] == "approved"
        await flow.idle()
    assert len(flow.writes()) == 1
    done = flow.store.get(record.action_id)
    [step] = [h for h in done.history if h.to_state is S.APPROVED]
    assert step.reason == "approved_config_acknowledged"


async def test_a_repeated_approval_calls_once(http: Http) -> None:
    flow = http.flow
    record = await _waiting(http)
    path = url(record.action_id, "approve")
    with _no_ssh():
        first = await http.post(path, _approve_body(record))
        await flow.idle()
        second = await http.post(path, _approve_body(record))
        await flow.idle()
    assert first[0] == 200 and first[1]["code"] == "approved"
    # the same binding again: no second execution (AK4)
    assert second[0] in (200, 409)
    assert len(flow.writes()) == 1


async def test_racing_approvals_call_once(http: Http) -> None:
    flow = http.flow
    record = await _waiting(http)
    path = url(record.action_id, "approve")
    with _no_ssh():
        answers = await asyncio.gather(
            *(http.post(path, _approve_body(record)) for _ in range(5))
        )
        await flow.idle()
    assert any(s == 200 for s, _ in answers)
    assert all(s in (200, 409) for s, _ in answers)
    assert len(flow.writes()) == 1


async def test_a_consumed_or_ended_ticket_is_refused(http: Http) -> None:
    flow = http.flow
    record = await _waiting(http)
    with _no_ssh():
        await http.post(url(record.action_id, "approve"), _approve_body(record))
        await flow.idle()
    assert len(flow.writes()) == 1
    # the record is past its approval: no end step and no second call
    for step in ("reject", "cancel"):
        status, answer = await http.post(url(record.action_id, step), {})
        assert status == 409, step
        assert answer["details"]["reason"] == "state_not_allowed"
    assert len(flow.writes()) == 1


async def test_a_rejected_record_cannot_be_approved(http: Http) -> None:
    flow = http.flow
    record = await _waiting(http)
    status, answer = await http.post(url(record.action_id, "reject"), {})
    assert status == 200 and answer["code"] == "rejected_by_admin"
    assert answer["action"]["state"] == "rejected"
    status, answer = await http.post(
        url(record.action_id, "approve"), _approve_body(record)
    )
    assert status == 409 and answer["details"]["reason"] == "not_waiting_approval"
    status, answer = await http.post(url(record.action_id, "reject"), {})
    assert status == 409 and answer["details"]["reason"] == "state_not_allowed"
    await flow.idle()
    assert flow.writes() == []


async def test_a_foreign_binding_is_refused(http: Http) -> None:
    """The binding and fingerprint of what the admin saw, nothing else."""
    flow = http.flow
    record = await _waiting(http)
    path = url(record.action_id, "approve")
    for body in (
        {**_approve_body(record), "binding_hash": "1" * 64},
        {**_approve_body(record), "preflight_fingerprint": "2" * 64},
    ):
        status, answer = await http.post(path, body)
        assert status == 409 and answer["details"]["reason"] == "binding_changed"
    await flow.idle()
    assert flow.store.get(record.action_id).state is S.WAITING_APPROVAL
    assert flow.writes() == []


async def test_an_expired_approval_is_refused(http: Http) -> None:
    flow = http.flow
    record = await _waiting(http)
    guard = flow.w.api.guard._guard  # the core's guard behind its view
    real = guard._clock
    guard._clock = lambda: real() + timedelta(hours=1)  # past the 15 min TTL
    status, answer = await http.post(
        url(record.action_id, "approve"), _approve_body(record)
    )
    assert status == 409, answer
    await flow.idle()
    assert flow.writes() == []
    assert flow.store.get(record.action_id).state is not S.VERIFYING


async def test_an_approval_for_an_unloaded_router_is_refused(http: Http) -> None:
    flow = http.flow
    record = await _waiting(http)
    flow.load_router(loaded=False)
    status, answer = await http.post(
        url(record.action_id, "approve"), _approve_body(record)
    )
    assert status == 409 and answer["details"]["reason"] == "router_not_loaded"
    await flow.idle()
    assert flow.writes() == []


async def test_observe_mode_refuses_an_approval(http: Http) -> None:
    flow = http.flow
    record = await _waiting(http)
    await http.post(SETTINGS, {"router_id": flow.rid, "mode": "observe"})
    status, answer = await http.post(
        url(record.action_id, "approve"), _approve_body(record)
    )
    assert status == 409 and answer["details"]["reason"] == "mode_not_approval"
    await flow.idle()
    assert flow.writes() == []


@pytest.mark.parametrize("block", ["maintenance", "breaker", "veto", "hold"])
async def test_maintenance_breaker_veto_and_hold_block_the_route_path(
    http: Http, block: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    flow = http.flow
    record = await _waiting(http)
    store = flow.store
    if block == "maintenance":
        store.update_flags(record.action_id, in_maintenance=True)
    elif block == "breaker":
        store.loop.breakers[record.loop_keys[0]] = hm.BreakerRecord(
            state=hm.BreakerState.OPEN, opened_at=store.now(), reason="t"
        )
    elif block == "veto":
        monkeypatch.setattr(flow.engine, "open_security_findings", lambda _rid: 1)
    else:
        flow.w.hold()
    with _no_ssh():
        status, answer = await http.post(
            url(record.action_id, "approve"), _approve_body(record)
        )
        await flow.idle()
    assert flow.writes() == []
    after = store.get(record.action_id)
    assert after.state is not S.VERIFYING
    assert after.execution.call_started_at is None
    if block == "hold":
        assert status == 409 and answer["details"]["reason"] == "mode_not_approval"


# --- the other steps ------------------------------------------------------------------------


async def test_cancel_and_escalate(http: Http) -> None:
    flow = http.flow
    record = await _waiting(http)
    status, answer = await http.post(url(record.action_id, "escalate"), {})
    assert status == 200 and answer["code"] == "escalated_by_admin"
    flow2 = http.flow
    source = flow2.proposed("inc-9")
    status, answer = await http.post(url(source, "cancel"), {})
    assert status == 200 and answer["code"] == "cancelled_by_admin"
    await flow.idle()
    assert flow.writes() == []


async def test_release_hold(http: Http) -> None:
    flow = http.flow
    status, answer = await http.post(RELEASE, {"router_id": flow.rid})
    assert (status, answer["code"]) == (409, "refused")
    assert answer["details"]["reason"] == "no_hold"
    flow.w.hold()
    status, answer = await http.post(RELEASE, {"router_id": flow.rid})
    assert status == 200 and answer["code"] == "hold_released"
    assert flow.store.loop.hold_on(flow.rid, flow.store.now()) is None


async def test_every_success_and_refusal_is_audited(http: Http) -> None:
    flow = http.flow
    record = await _waiting(http)
    calls = [
        (SETTINGS, {"router_id": flow.rid, "mode": "approval"}),
        (url(record.action_id, "approve"), _approve_body(record, ack=[])),
        (url(record.action_id, "reject"), {}),
        (url(record.action_id, "reject"), {}),
        (url("rem_" + "c" * 32, "cancel"), {}),
    ]
    for path, body in calls:
        audits = http.audits()
        await http.post(path, body)
        assert http.audits() > audits, path
