"""The delivery latch of the Self-Healing write path (C2 release gate).

``heal_engine.WRITE_PATH_RELEASED`` keeps every release from ``main`` free
of a reachable write path until the hardware acceptance: while it is off,
the writing routes refuse everyone before anything is read, written or
audited, every engine entry point refuses, and the gate right before a
router call stops it. Reading routes stay as they are.

The other C2 tests switch the latch on through a fixture (``opened`` in
``test_heal_c2_executor.py``, ``released`` in ``test_heal_c2_verify_flow.py``);
the default itself is pinned here.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest
from core_testkit import USER_ID
from test_heal_c2_executor import ADMIN, SESSION, Flow, opened
from test_heal_c2_write_routes import (
    SETTINGS,
    Http,
    _all_routes,
    _approve_body,
    _waiting,
    http,
)
from test_heal_guard_buttons_v1530 import _no_ssh
from test_heal_store_v1530 import disks

from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_model as hm

__all__ = ["disks", "http", "opened"]  # fixtures used here

S = hm.ActionState
PKG = Path(__file__).resolve().parents[1] / "custom_components" / "openwrt_router"
CODE = "write_path_not_released"


def test_the_latch_is_open_in_the_acceptance_build() -> None:
    """ACCEPTANCE BUILD ONLY (branch test/self-healing-abnahme): the latch is
    open for the hardware acceptance at the real instance. Never merged; the
    shipped default on main stays False (test_the_latch_is_off_by_default
    there). Plan 2026-12-06 C2, "Abnahme über das Panel".
    """
    assert he.WRITE_PATH_RELEASED is True
    assert he.write_path_released() is True
    assert he.BLOCK_NOT_RELEASED == CODE


def test_the_latch_is_a_code_constant_nothing_assigns() -> None:
    """Defined once in heal_engine; no module assigns or reads it from an
    option, a route or the store (nothing can flip it at runtime)."""
    definitions = []
    for path in sorted(PKG.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            targets: list[Any] = []
            if isinstance(node, ast.Assign):
                targets = node.targets
            elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
                targets = [node.target]
            for t in targets:
                name = (
                    t.id
                    if isinstance(t, ast.Name)
                    else t.attr
                    if isinstance(t, ast.Attribute)
                    else None
                )
                if name == "WRITE_PATH_RELEASED":
                    definitions.append((path.name, node.lineno))
            if isinstance(node, ast.Call) and any(
                isinstance(a, ast.Constant) and a.value == "WRITE_PATH_RELEASED"
                for a in node.args
            ):
                definitions.append((path.name, node.lineno))  # setattr & co
    assert [d[0] for d in definitions] == ["heal_engine.py"], definitions
    source = (PKG / "heal_engine.py").read_text(encoding="utf-8")
    assert "\nWRITE_PATH_RELEASED: Final = True\n" in source  # acceptance build


async def test_no_engine_entry_point_writes_while_the_latch_is_off(
    disks: Any, opened: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Directly over the engine: no mode change, no preflight, no approval,
    no end, no hold release, no router call; store and audit unchanged."""
    flow = await Flow().start(mode=hm.HealMode.OBSERVE)
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", False)
    engine = flow.engine
    source_id = flow.proposed()
    before = flow.store.get(source_id)
    events = len(list(flow.w.api.events(limit=5000)))
    with _no_ssh():
        results = [
            await engine.async_set_mode(
                flow.rid, hm.HealMode.APPROVAL, ADMIN, token_type=SESSION
            ),
            await engine.async_set_mode(
                flow.rid, hm.HealMode.OBSERVE, ADMIN, token_type=SESSION
            ),
            await engine.async_request_preflight(source_id, ADMIN, token_type=SESSION),
            await engine.async_approve(
                source_id,
                ADMIN,
                binding_hash="0" * 64,
                fingerprint="0" * 64,
                token_type=SESSION,
                config_acknowledged=True,
            ),
            await engine.async_reject(source_id, ADMIN, token_type=SESSION),
            await engine.async_cancel(source_id, ADMIN, token_type=SESSION),
            await engine.async_escalate(source_id, ADMIN, token_type=SESSION),
            await engine.async_release_hold(flow.rid, ADMIN, token_type=SESSION),
        ]
        await flow.idle()
    assert [(r.ok, r.code) for r in results] == [(False, CODE)] * len(results)
    assert flow.store.settings.router(flow.rid).mode is hm.HealMode.OBSERVE
    assert flow.store.get(source_id) == before
    assert len(flow.store.actions) == 1
    assert len(list(flow.w.api.events(limit=5000))) == events
    assert flow.writes() == []


async def test_a_waiting_approval_cannot_be_given_once_the_latch_is_off(
    disks: Any, opened: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A record that reached WAITING_APPROVAL (latch on in this test world)
    is not approved and nothing is called once the latch is off."""
    flow = await Flow().start()
    record = await flow.waiting()
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", False)
    with _no_ssh():
        result = await flow.engine.async_approve(
            record.action_id,
            ADMIN,
            binding_hash=record.approval.binding_hash,
            fingerprint=record.state_fingerprint,
            token_type=SESSION,
            config_acknowledged=True,
        )
        await flow.idle()
    assert (result.ok, result.code) == (False, CODE)
    assert flow.store.get(record.action_id).state is S.WAITING_APPROVAL
    assert flow.writes() == []


async def test_the_gate_before_the_call_stops_it_while_the_latch_is_off(
    disks: Any, opened: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The third lock: the latch closing while the approved record is on
    its way to the router stops the call (never sent, no breaker count)."""
    flow = await Flow().start()
    record = await flow.waiting()
    store = flow.store
    real = store.async_apply_durable

    async def meanwhile(*args: Any, **kw: Any) -> Any:
        result = await real(*args, **kw)
        monkeypatch.setattr(he, "WRITE_PATH_RELEASED", False)
        return result

    store.async_apply_durable = meanwhile
    assert flow.engine._call_gate(flow.rid, record.action_id) is None
    with _no_ssh():
        await flow.approve(record)
        await flow.idle()
    assert flow.writes() == []
    assert flow.engine._call_gate(flow.rid, record.action_id) == CODE
    after = store.get(record.action_id)
    step = [h for h in after.history if h.from_state is S.EXECUTING]
    assert step and step[0].reason == f"call_not_sent_{CODE}"


@pytest.mark.parametrize(
    ("user", "token"),
    [(None, "t-admin"), (USER_ID, "t-user"), (None, "t-llat")],
    ids=["admin_session", "non_admin", "long_lived_token"],
)
async def test_every_writing_route_refuses_while_the_latch_is_off(
    http: Http, monkeypatch: pytest.MonkeyPatch, user: str | None, token: str
) -> None:
    """403 ``write_path_not_released`` for everyone and every writing route,
    before body, rights or audit; nothing changes, nothing is called."""
    flow = http.flow
    record = await _waiting(http)
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", False)
    before = flow.store.get(record.action_id)
    mode = flow.store.settings.router(flow.rid).mode
    audits = http.audits()
    kw: dict[str, Any] = {"token": token}
    if user is not None:
        kw["user"] = user
    with _no_ssh():
        for path, body in _all_routes(record.action_id, flow.rid):
            if body is None:
                body = _approve_body(record)
            status, answer = await http.post(path, body, **kw)
            assert status == 403, (path, answer)
            assert answer["code"] == CODE, (path, answer)
        # even a body the routes would refuse as 400 never gets read
        status, answer = await http.post(SETTINGS, raw=b"{not json", **kw)
        assert (status, answer["code"]) == (403, CODE)
        await flow.idle()
    assert flow.store.get(record.action_id) == before
    assert flow.store.settings.router(flow.rid).mode is mode
    assert http.audits() == audits
    assert flow.writes() == []


async def test_the_reading_routes_stay_open_while_the_latch_is_off(
    http: Http, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", False)
    status, settings = await http.get(SETTINGS)
    assert status == 200, settings
