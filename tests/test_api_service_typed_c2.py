"""Typed service call for self-healing (package C2-A).

``OpenWrtAPI.restart_service_typed`` is the only write the self-healing
executor will ever make (later package C2-D1). It must:

* accept only the closed set of service names (``heal_catalog.SERVICE_NAMES``)
  and the action ``restart``; anything else raises ``ValueError`` before any
  network access;
* send exactly one ``rc init`` per execution: no retry, no re-login after
  the call, no SSH;
* return a ``ServiceCallResult`` that tells ``ok``, ``rejected`` (the router
  refused before doing anything) and ``inconclusive`` (the call may have
  arrived) apart, each with a fixed code, and never claims success otherwise;
* never log the password, the session token or the router address.

``async_session_access`` is the read-only rights probe (``session access``)
the preflight will use. Neither method has a production caller yet.
"""

from __future__ import annotations

import ast
import logging
import time
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import full_router_kit as kit
import pytest
from conftest import MOCK_SESSION_TOKEN

from custom_components.openwrt_router import api as api_module
from custom_components.openwrt_router import heal_catalog
from custom_components.openwrt_router.api import (
    HEAL_SERVICE_ACTIONS,
    HEAL_SERVICE_NAMES,
    SERVICE_CALL_TIMEOUT_SECONDS,
    OpenWrtAPI,
    ServiceCallCode,
    ServiceCallOutcome,
    ServiceCallResult,
)

HOST = "192.0.2.77"
PASSWORD = "c2a-secret-pass-9f3"
RC_INIT = ("rc", "init", {"name": "dnsmasq", "action": "restart"})
LOGIN = ("session", "login")

PACKAGE = Path(__file__).parent.parent / "custom_components" / "openwrt_router"


@pytest.fixture(autouse=True)
def _no_ssh_and_clean_faults():
    """SSH raises everywhere; the router model's faults start empty."""
    with (
        patch(
            "custom_components.openwrt_router.api.asyncssh.connect",
            AsyncMock(side_effect=AssertionError("SSH must not be used")),
        ),
        patch.dict(kit.RPC_FAULTS, clear=True),
        patch.dict(kit.SESSION_ACCESS, {"rc/init": True, "rc/list": True}),
    ):
        yield


def _api(calls: list[tuple[str, str, dict]]) -> OpenWrtAPI:
    return OpenWrtAPI(
        host=HOST,
        port=80,
        username="root",
        password=PASSWORD,
        session=kit.session(calls),
        protocol="http",
    )


async def _logged_in(calls: list[tuple[str, str, dict]]) -> OpenWrtAPI:
    api = _api(calls)
    assert await api.login() is True
    calls.clear()
    return api


def _rc_init_calls(calls: list[tuple[str, str, dict]]) -> list[tuple]:
    return [c for c in calls if c[:2] == ("rc", "init")]


def _assert_not_success(result: ServiceCallResult) -> None:
    assert result.outcome is not ServiceCallOutcome.OK
    assert result.code is not ServiceCallCode.OK
    assert result.succeeded is False


# ---------------------------------------------------------------------------
# Closed set: names and actions
# ---------------------------------------------------------------------------


def test_closed_set_mirrors_the_catalog() -> None:
    assert frozenset(heal_catalog.SERVICE_NAMES) == HEAL_SERVICE_NAMES
    assert frozenset({"restart"}) == HEAL_SERVICE_ACTIONS
    assert isinstance(HEAL_SERVICE_NAMES, frozenset)
    assert isinstance(HEAL_SERVICE_ACTIONS, frozenset)


class _StrSub(str):
    """A str subclass: must not pass the exact-type check."""


@pytest.mark.parametrize(
    "name",
    [
        "firewall",
        "network",
        "dropbear",
        "dnsmasq; reboot",
        "dnsmasq ",
        " dnsmasq",
        "DNSMASQ",
        "dnsmasq\n",
        "",
        "../dnsmasq",
        _StrSub("dnsmasq"),
        b"dnsmasq",
        None,
        1,
        ["dnsmasq"],
    ],
)
async def test_foreign_name_raises_before_any_network_access(name: Any) -> None:
    calls: list[tuple[str, str, dict]] = []
    api = _api(calls)
    with pytest.raises(ValueError):
        await api.restart_service_typed(name)
    assert calls == []
    assert api._session.post.call_count == 0
    assert api.service_actions == {}


@pytest.mark.parametrize(
    "action",
    [
        "start",
        "stop",
        "reload",
        "enable",
        "disable",
        "RESTART",
        "restart ",
        "restart; reboot",
        _StrSub("restart"),
        None,
    ],
)
async def test_foreign_action_raises_before_any_network_access(action: Any) -> None:
    calls: list[tuple[str, str, dict]] = []
    api = _api(calls)
    with pytest.raises(ValueError):
        await api._service_call_typed("dnsmasq", action)
    assert calls == []
    assert api._session.post.call_count == 0
    assert api.service_actions == {}


def test_error_message_does_not_echo_the_value() -> None:
    """A rejected value never lands in the exception text (log injection)."""
    with pytest.raises(ValueError) as err:
        api_module._validate_heal_service_call("dnsmasq; reboot\n", "restart")
    assert "reboot" not in str(err.value)


# ---------------------------------------------------------------------------
# Success: exactly one rc init
# ---------------------------------------------------------------------------


async def test_ok_sends_exactly_one_rc_init() -> None:
    calls: list[tuple[str, str, dict]] = []
    api = await _logged_in(calls)
    before = time.time()
    result = await api.restart_service_typed("dnsmasq")
    assert calls == [RC_INIT]
    assert result == ServiceCallResult(
        outcome=ServiceCallOutcome.OK,
        code=ServiceCallCode.OK,
        service="dnsmasq",
        action="restart",
        ubus_status=0,
    )
    assert result.succeeded is True
    # Service sensors see the restart like one from the service buttons.
    assert api.service_actions["dnsmasq"] >= before


async def test_ok_on_fresh_api_logs_in_first_then_one_call() -> None:
    """No session yet (token default/expired) -> login before sending."""
    calls: list[tuple[str, str, dict]] = []
    api = _api(calls)
    result = await api.restart_service_typed("dnsmasq")
    assert result.outcome is ServiceCallOutcome.OK
    assert [c[:2] for c in calls] == [LOGIN, ("rc", "init")]
    assert calls[-1] == RC_INIT


async def test_token_near_expiry_relogins_before_sending_never_after() -> None:
    calls: list[tuple[str, str, dict]] = []
    api = await _logged_in(calls)
    api._token_expires_at = 0.0
    result = await api.restart_service_typed("dnsmasq")
    assert result.outcome is ServiceCallOutcome.OK
    names = [c[:2] for c in calls]
    assert names.index(LOGIN) < names.index(("rc", "init"))
    assert len(_rc_init_calls(calls)) == 1


async def test_call_uses_its_own_short_timeout() -> None:
    calls: list[tuple[str, str, dict]] = []
    api = await _logged_in(calls)
    await api.restart_service_typed("dnsmasq")
    kwargs = api._session.post.call_args.kwargs
    assert kwargs["timeout"].total == SERVICE_CALL_TIMEOUT_SECONDS
    assert SERVICE_CALL_TIMEOUT_SECONDS == 15


# ---------------------------------------------------------------------------
# rejected: the router refused before doing anything
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (2, ServiceCallCode.INVALID_ARGUMENT),
        (3, ServiceCallCode.METHOD_NOT_FOUND),
        (4, ServiceCallCode.NOT_FOUND),
        (6, ServiceCallCode.PERMISSION_DENIED),
    ],
)
async def test_ubus_refusal_is_rejected_with_one_call(
    status: int, code: ServiceCallCode
) -> None:
    calls: list[tuple[str, str, dict]] = []
    api = await _logged_in(calls)
    kit.RPC_FAULTS[("rc", "init")] = ("status", status)
    result = await api.restart_service_typed("dnsmasq")
    assert result.outcome is ServiceCallOutcome.REJECTED
    assert result.code is code
    assert result.ubus_status == status
    _assert_not_success(result)
    # One call, and no re-login + second call after error 6.
    assert calls == [RC_INIT]


async def test_missing_init_script_is_rejected_not_found() -> None:
    """Router model: odhcpd is not installed -> procd answers NOT_FOUND."""
    calls: list[tuple[str, str, dict]] = []
    api = await _logged_in(calls)
    result = await api.restart_service_typed("odhcpd")
    assert (result.outcome, result.code) == (
        ServiceCallOutcome.REJECTED,
        ServiceCallCode.NOT_FOUND,
    )
    assert calls == [("rc", "init", {"name": "odhcpd", "action": "restart"})]


async def test_rpcd_access_denied_is_rejected_without_retry() -> None:
    """JSON-RPC -32002 (missing right or dead session): no re-login, no retry."""
    calls: list[tuple[str, str, dict]] = []
    api = await _logged_in(calls)
    kit.RPC_FAULTS[("rc", "init")] = -32002
    result = await api.restart_service_typed("dnsmasq")
    assert (result.outcome, result.code) == (
        ServiceCallOutcome.REJECTED,
        ServiceCallCode.ACCESS_DENIED,
    )
    assert result.ubus_status is None
    assert calls == [RC_INIT]


async def test_http_403_is_rejected() -> None:
    api = await _logged_in([])
    api._session = _http_session(status=403)
    result = await api.restart_service_typed("dnsmasq")
    assert (result.outcome, result.code) == (
        ServiceCallOutcome.REJECTED,
        ServiceCallCode.HTTP_FORBIDDEN,
    )
    assert api._session.post.call_count == 1


async def test_closing_api_is_rejected_without_a_call() -> None:
    calls: list[tuple[str, str, dict]] = []
    api = await _logged_in(calls)
    api._closing = True
    result = await api.restart_service_typed("dnsmasq")
    assert (result.outcome, result.code) == (
        ServiceCallOutcome.REJECTED,
        ServiceCallCode.API_CLOSING,
    )
    assert calls == []
    assert api.service_actions == {}


async def test_auth_backoff_is_rejected_without_a_call() -> None:
    calls: list[tuple[str, str, dict]] = []
    api = await _logged_in(calls)
    api._auth_failure_count = api_module._MAX_AUTH_FAILURES
    api._auth_backoff_until = time.monotonic() + 300
    result = await api.restart_service_typed("dnsmasq")
    assert (result.outcome, result.code) == (
        ServiceCallOutcome.REJECTED,
        ServiceCallCode.AUTH_BACKOFF,
    )
    assert calls == []


@pytest.mark.parametrize("fault", ["timeout", "connect", -32002])
async def test_failed_login_before_sending_is_rejected_without_rc_init(
    fault: Any,
) -> None:
    calls: list[tuple[str, str, dict]] = []
    api = _api(calls)
    kit.RPC_FAULTS[LOGIN] = fault
    result = await api.restart_service_typed("dnsmasq")
    assert (result.outcome, result.code) == (
        ServiceCallOutcome.REJECTED,
        ServiceCallCode.LOGIN_FAILED,
    )
    assert _rc_init_calls(calls) == []
    assert [c[:2] for c in calls] == [LOGIN]
    assert api.service_actions == {}


# ---------------------------------------------------------------------------
# inconclusive: the call may have arrived
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fault", "code"),
    [
        ("timeout", ServiceCallCode.TIMEOUT),
        ("disconnect", ServiceCallCode.CONNECTION_LOST),
        ("connect", ServiceCallCode.CONNECT_FAILED),
        (-32000, ServiceCallCode.RPC_ERROR),
        (("status", 7), ServiceCallCode.UBUS_TIMEOUT),
        (("status", 1), ServiceCallCode.UNKNOWN_STATUS),
        (("status", 5), ServiceCallCode.UNKNOWN_STATUS),
        (("status", 9), ServiceCallCode.UNKNOWN_STATUS),
        (("status", 10), ServiceCallCode.UNKNOWN_STATUS),
        (("status", 99), ServiceCallCode.UNKNOWN_STATUS),
    ],
)
async def test_transport_or_unknown_answer_is_inconclusive_with_one_call(
    fault: Any, code: ServiceCallCode
) -> None:
    calls: list[tuple[str, str, dict]] = []
    api = await _logged_in(calls)
    kit.RPC_FAULTS[("rc", "init")] = fault
    result = await api.restart_service_typed("dnsmasq")
    assert result.outcome is ServiceCallOutcome.INCONCLUSIVE
    assert result.code is code
    _assert_not_success(result)
    assert calls == [RC_INIT]
    # The call may have arrived: service sensors must still see it.
    assert "dnsmasq" in api.service_actions


@pytest.mark.parametrize(
    ("status", "body", "code"),
    [
        (500, {"jsonrpc": "2.0", "id": 1, "result": [0]}, ServiceCallCode.HTTP_ERROR),
        (502, None, ServiceCallCode.HTTP_ERROR),
        (200, ValueError("not json"), ServiceCallCode.MALFORMED_RESPONSE),
        (200, {"jsonrpc": "2.0", "id": 1}, ServiceCallCode.MALFORMED_RESPONSE),
        (200, {"result": "x"}, ServiceCallCode.MALFORMED_RESPONSE),
        (200, {"result": ["0"]}, ServiceCallCode.MALFORMED_RESPONSE),
        (200, {"result": [True]}, ServiceCallCode.MALFORMED_RESPONSE),
        (200, ["not", "a", "dict"], ServiceCallCode.MALFORMED_RESPONSE),
    ],
)
async def test_odd_http_answers_are_inconclusive(
    status: int, body: Any, code: ServiceCallCode
) -> None:
    api = await _logged_in([])
    api._session = _http_session(status=status, body=body)
    result = await api.restart_service_typed("dnsmasq")
    assert (result.outcome, result.code) == (ServiceCallOutcome.INCONCLUSIVE, code)
    assert api._session.post.call_count == 1


async def test_concurrent_call_for_same_service_is_rejected_busy() -> None:
    """While one rc init is under way, a second one is never sent."""
    calls: list[tuple[str, str, dict]] = []
    api = await _logged_in(calls)
    api._heal_calls_in_flight.add("dnsmasq")
    result = await api.restart_service_typed("dnsmasq")
    assert (result.outcome, result.code) == (
        ServiceCallOutcome.REJECTED,
        ServiceCallCode.BUSY,
    )
    assert calls == []
    api._heal_calls_in_flight.clear()
    ok = await api.restart_service_typed("dnsmasq")
    assert ok.succeeded
    assert api._heal_calls_in_flight == set()


async def test_two_parallel_calls_send_one_rc_init() -> None:
    import asyncio

    calls: list[tuple[str, str, dict]] = []
    api = await _logged_in(calls)
    send = api._send_service_call

    async def slow_send(name: str, action: str) -> ServiceCallResult:
        await asyncio.sleep(0)  # the router answers after the second call
        return await send(name, action)

    api._send_service_call = slow_send
    first, second = await asyncio.gather(
        api.restart_service_typed("dnsmasq"), api.restart_service_typed("dnsmasq")
    )
    assert sorted([first.code, second.code]) == sorted(
        [ServiceCallCode.OK, ServiceCallCode.BUSY]
    )
    assert calls == [RC_INIT]


async def test_claim_released_after_failure() -> None:
    api = await _logged_in([])
    kit.RPC_FAULTS[("rc", "init")] = "timeout"
    await api.restart_service_typed("dnsmasq")
    assert api._heal_calls_in_flight == set()


async def test_redirects_are_not_followed() -> None:
    api = await _logged_in([])
    await api.restart_service_typed("dnsmasq")
    assert api._session.post.call_args.kwargs["allow_redirects"] is False


async def test_expired_backoff_resets_the_counter() -> None:
    calls: list[tuple[str, str, dict]] = []
    api = await _logged_in(calls)
    api._auth_failure_count = api_module._MAX_AUTH_FAILURES
    api._auth_backoff_until = time.monotonic() - 1
    result = await api.restart_service_typed("dnsmasq")
    assert result.succeeded
    assert api._auth_failure_count == 0


@pytest.mark.parametrize(
    "login_body", [{"jsonrpc": "2.0", "error": "text"}, ValueError("x")]
)
async def test_odd_login_answer_is_rejected_not_raised(login_body: Any) -> None:
    """Whatever login raises, the typed call returns a result (no rc init)."""
    api = _api([])
    api._session = _http_session(status=200, body=login_body)
    result = await api.restart_service_typed("dnsmasq")
    assert (result.outcome, result.code) == (
        ServiceCallOutcome.REJECTED,
        ServiceCallCode.LOGIN_FAILED,
    )
    assert api._session.post.call_count == 1  # the login only


async def test_session_access_odd_answer_is_none_not_raised() -> None:
    api = _api([])
    api._session = _http_session(status=200, body={"jsonrpc": "2.0", "error": "x"})
    assert await api.async_session_access("ubus", "rc", "init") is None


async def test_unexpected_exception_is_inconclusive() -> None:
    api = await _logged_in([])
    session = MagicMock()
    session.post = MagicMock(side_effect=RuntimeError("boom 192.0.2.77"))
    api._session = session
    result = await api.restart_service_typed("dnsmasq")
    assert (result.outcome, result.code) == (
        ServiceCallOutcome.INCONCLUSIVE,
        ServiceCallCode.UNEXPECTED_ERROR,
    )
    assert session.post.call_count == 1


async def test_ssh_fallback_mode_still_never_uses_ssh() -> None:
    """A router in SSH fallback gets the one ubus call, never SSH."""
    calls: list[tuple[str, str, dict]] = []
    api = await _logged_in(calls)
    api._ssh_fallback_used = True
    kit.RPC_FAULTS[("rc", "init")] = "timeout"
    with patch.object(
        api, "_ssh_exec", AsyncMock(side_effect=AssertionError("no SSH")), create=True
    ):
        result = await api.restart_service_typed("dnsmasq")
    assert result.outcome is ServiceCallOutcome.INCONCLUSIVE
    assert calls == [RC_INIT]


def test_restart_path_has_no_ssh_and_no_retry_in_source() -> None:
    """Static guard: the typed path never touches SSH or the retrying _call."""
    tree = ast.parse((PACKAGE / "api.py").read_text(encoding="utf-8"))
    names = {
        "restart_service_typed",
        "_service_call_typed",
        "_service_call_typed_locked",
        "_send_service_call",
    }
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name in names:
            found.add(node.name)
            idents = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} | {
                n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)
            }
            assert not any("ssh" in i.lower() for i in idents), node.name
            assert not idents & {"_call", "_raw_call", "control_service"}, node.name
            assert not any(isinstance(n, (ast.For, ast.While)) for n in ast.walk(node))
    assert found == names


# ---------------------------------------------------------------------------
# Logs: no password, token or address
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "fault",
    [None, "timeout", "disconnect", "connect", -32002, ("status", 6), ("status", 9)],
)
async def test_log_carries_no_secret_and_no_address(
    fault: Any, caplog: pytest.LogCaptureFixture
) -> None:
    api = await _logged_in([])
    if fault is not None:
        kit.RPC_FAULTS[("rc", "init")] = fault
    caplog.clear()
    with caplog.at_level(logging.DEBUG, logger="custom_components.openwrt_router"):
        await api.restart_service_typed("dnsmasq")
        await api.async_session_access("ubus", "rc", "init")
    text = caplog.text
    assert caplog.records, "the call should leave a trace in the log"
    for secret in (HOST, PASSWORD, MOCK_SESSION_TOKEN):
        assert secret not in text


async def test_new_log_lines_carry_no_address_on_a_fresh_api(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Login included: the lines this path adds carry no address or secret.

    The existing ``login()`` lines (shared with every poll) are not part of
    C2-A; they are filtered out here by their own wording.
    """
    api = _api([])
    kit.RPC_FAULTS[("rc", "init")] = "connect"
    with caplog.at_level(logging.DEBUG, logger="custom_components.openwrt_router"):
        await api.restart_service_typed("dnsmasq")
    new = [
        r.getMessage()
        for r in caplog.records
        if r.getMessage().startswith(("Self-healing", "session access"))
    ]
    assert new
    for line in new:
        for secret in (HOST, PASSWORD, MOCK_SESSION_TOKEN):
            assert secret not in line


async def test_result_repr_carries_no_secret() -> None:
    api = await _logged_in([])
    result = await api.restart_service_typed("dnsmasq")
    for secret in (HOST, PASSWORD, MOCK_SESSION_TOKEN):
        assert secret not in repr(result)


# ---------------------------------------------------------------------------
# session access (read-only rights probe)
# ---------------------------------------------------------------------------


async def test_session_access_true_false() -> None:
    calls: list[tuple[str, str, dict]] = []
    api = await _logged_in(calls)
    assert await api.async_session_access("ubus", "rc", "init") is True
    assert calls == [
        ("session", "access", {"scope": "ubus", "object": "rc", "function": "init"})
    ]
    kit.SESSION_ACCESS["rc/init"] = False
    assert await api.async_session_access("ubus", "rc", "init") is False
    assert await api.async_session_access("ubus", "system", "reboot") is False


@pytest.mark.parametrize(
    "fault", ["timeout", "disconnect", "connect", ("status", 3), ("status", 9)]
)
async def test_session_access_unknown_is_none(fault: Any) -> None:
    api = await _logged_in([])
    kit.RPC_FAULTS[("session", "access")] = fault
    assert await api.async_session_access("ubus", "rc", "init") is None


async def test_session_access_without_access_field_is_none() -> None:
    api = await _logged_in([])
    kit.RPC_FAULTS[("session", "access")] = ("status", 0)
    assert await api.async_session_access("ubus", "rc", "init") is None


@pytest.mark.parametrize(
    "args",
    [
        (None, "rc", "init"),
        ("ubus", 1, "init"),
        ("ubus", "rc", b"init"),
        ("", "rc", "init"),
        ("ubus", "rc", ""),
        (_StrSub("ubus"), "rc", "init"),
    ],
)
async def test_session_access_bad_arguments_raise_before_network(
    args: tuple,
) -> None:
    calls: list[tuple[str, str, dict]] = []
    api = _api(calls)
    with pytest.raises(ValueError):
        await api.async_session_access(*args)
    assert calls == []


# ---------------------------------------------------------------------------
# No production caller yet
# ---------------------------------------------------------------------------


def test_only_the_c2_d1_callers_use_the_typed_path() -> None:
    """C2-A added the path; since C2-D1 only the executor restarts and only
    the engine asks ``session access`` (the preflight's right check)."""
    allowed = {
        "restart_service_typed": {"heal_executor.py"},
        "_service_call_typed": set(),
        "async_session_access": {"heal_engine.py"},
    }
    for path in PACKAGE.glob("*.py"):
        if path.name == "api.py":
            continue
        text = path.read_text(encoding="utf-8")
        for name, files in allowed.items():
            if path.name not in files:
                assert name not in text, f"{path.name} uses {name}"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _http_session(*, status: int, body: Any = None) -> MagicMock:
    resp = AsyncMock()
    resp.status = status
    if isinstance(body, Exception):
        resp.json = AsyncMock(side_effect=body)
    else:
        resp.json = AsyncMock(return_value=body)
    cm = AsyncMock()
    cm.__aenter__ = AsyncMock(return_value=resp)
    cm.__aexit__ = AsyncMock(return_value=False)
    session = MagicMock()
    session.post = MagicMock(return_value=cm)
    return session
