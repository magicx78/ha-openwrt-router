"""Wi-Fi switch on a router whose rpcd ACL has no uci write (2026-12-04).

Found on a real router with an older rpcd ACL: ``uci set`` staged the change,
``uci commit`` was refused and the error read "method not permitted", not
"access denied". ``set_wifi_state`` then raised without reverting, so the
rpcd session kept ``wireless.<sec>.disabled='1'`` staged. Every later
``uci get wireless`` of that session returned the staged value and HA showed
the Wi-Fi switch as off while the router still sent.

The router below is the rpcd-faithful Wi-Fi of ``test_wifi_switch_ids_v1492``
(no ``network.wireless``, ``iwinfo info {}`` -> Invalid argument, UCI
readable) plus what rpcd does with uci changes: one staging area per
session, ``uci get`` sees the session's staged values, ``commit`` writes and
clears them, ``revert`` clears them, ``session destroy`` drops them.
"""

from __future__ import annotations

import copy
import logging
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
import test_wifi_switch_ids_v1492 as wifi_model

from custom_components.openwrt_router.api import (
    OpenWrtAPI,
    OpenWrtMethodNotFoundError,
    OpenWrtResponseError,
    OpenWrtTimeoutError,
)
from custom_components.openwrt_router.const import (
    RADIO_KEY_ENABLED,
    RADIO_KEY_UCI_SECTION,
)
from custom_components.openwrt_router.wifi_pass_shell import wake_command

SECTION = "lan_5g"
STAGE_OFF = (
    "uci",
    "set",
    {"config": "wireless", "section": SECTION, "values": {"disabled": "1"}},
)
COMMIT = ("uci", "commit", {"config": "wireless"})
REVERT = ("uci", "revert", {"config": "wireless"})
UBUS_PERMISSION_DENIED = 6
UBUS_UNKNOWN_ERROR = 2
UBUS_NO_DATA = 5


class Rpcd:
    """rpcd with per-session uci staging and a configurable uci ACL."""

    def __init__(
        self,
        *,
        denied: tuple[str, ...] = (),
        deny_as: str = "status",
        failing: dict[str, int] | None = None,
    ) -> None:
        self.committed: dict[str, dict[str, Any]] = copy.deepcopy(wifi_model._UCI)
        self.staged: dict[str, dict[str, dict[str, Any]]] = {}
        self.calls: list[tuple[str, str, dict]] = []
        self.denied = set(denied)  # uci methods the ACL refuses
        self.deny_as = deny_as  # "status": ubus 6, "rpc": JSON-RPC -32002
        self.failing = failing or {}  # uci method -> ubus error status
        self._logins = 0

    def _uci(self, sid: str, method: str, args: dict) -> dict[str, Any]:
        staged = self.staged.setdefault(sid, {})
        if method == "get":
            values = copy.deepcopy(self.committed)
            for section, options in staged.items():
                values[section].update(options)
            return {"result": [0, {"values": values}]}
        if method == "set":
            staged.setdefault(args["section"], {}).update(args["values"])
            return {"result": [0]}
        if method == "commit":
            for section, options in staged.items():
                self.committed[section].update(options)
            staged.clear()
            return {"result": [0]}
        if method == "revert":
            staged.clear()
            return {"result": [0]}
        if method == "apply":
            if not staged:
                return {"result": [UBUS_NO_DATA]}
            return self._uci(sid, "commit", args)
        return {"result": [3]}

    def reply(self, sid: str, obj: str, method: str, args: dict) -> dict[str, Any]:
        if (obj, method) == ("session", "login"):
            self._logins += 1
            return {"result": [0, {"ubus_rpc_session": f"{self._logins:032x}"}]}
        if (obj, method) == ("session", "destroy"):
            self.staged.pop(args.get("ubus_rpc_session", ""), None)
            return {"result": [0]}
        if obj == "uci" and method in self.denied:
            if self.deny_as == "rpc":
                return {"error": {"code": -32002, "message": "Access denied"}}
            return {"result": [UBUS_PERMISSION_DENIED]}
        if obj == "uci" and method in self.failing:
            return {"result": [self.failing[method]]}
        if obj == "uci" and (method == "apply" or args.get("config") == "wireless"):
            return self._uci(sid, method, args)
        if (obj, method) == ("network", "reload"):
            return {"result": [0]}
        return {"result": wifi_model._answer(obj, method, args)}

    def session(self) -> MagicMock:
        def post(url, json=None, **kwargs):
            params = (json or {}).get("params", [None, "", "", {}])
            sid, obj, method = params[0], params[1], params[2]
            args = params[3] if len(params) > 3 and isinstance(params[3], dict) else {}
            self.calls.append((obj, method, copy.deepcopy(args)))
            resp = AsyncMock()
            resp.status = 200
            resp.json = AsyncMock(
                return_value={"jsonrpc": "2.0", "id": 1}
                | self.reply(sid, obj, method, args)
            )
            cm = AsyncMock()
            cm.__aenter__ = AsyncMock(return_value=resp)
            cm.__aexit__ = AsyncMock(return_value=False)
            return cm

        mock = MagicMock()
        mock.post = MagicMock(side_effect=post)
        return mock

    def staged_now(self, api: OpenWrtAPI) -> dict[str, dict[str, Any]]:
        """What HA's own session has staged right now."""
        return self.staged.get(api._token, {})


def _api(router: Rpcd, ssh: AsyncMock) -> OpenWrtAPI:
    api = OpenWrtAPI(
        host="192.0.2.1",
        port=80,
        username="root",
        password="pw",
        session=router.session(),
        protocol="http",
    )
    api._set_wifi_state_ssh = ssh
    return api


def _no_ssh() -> AsyncMock:
    return AsyncMock(side_effect=OSError("no SSH key on this router"))


async def _shown_on(api: OpenWrtAPI) -> bool:
    """The switch state HA reads on its next poll."""
    radios = await api.get_wifi_status()
    return next(r for r in radios if r[RADIO_KEY_UCI_SECTION] == SECTION)[
        RADIO_KEY_ENABLED
    ]


# --- success: the router calls stay exactly the ones before this fix ----------


@pytest.mark.asyncio
async def test_success_makes_the_same_calls_as_before():
    router = Rpcd()
    api = _api(router, _no_ssh())
    await api.get_wifi_status()
    router.calls.clear()

    assert await api.set_wifi_state(SECTION, enabled=False) is True

    assert router.calls == [STAGE_OFF, COMMIT, ("network", "reload", {})]
    assert router.committed[SECTION]["disabled"] == "1"
    api._set_wifi_state_ssh.assert_not_awaited()


# --- "method not permitted": revert, then the same SSH fallback ---------------


@pytest.mark.parametrize("deny_as", ["status", "rpc"])
@pytest.mark.parametrize("attempts", [1, 2])
@pytest.mark.asyncio
async def test_not_permitted_without_ssh_raises_and_leaves_nothing_staged(
    deny_as, attempts
):
    """Attempt 2 meets the ACL cache ("... (cached this session)")."""
    router = Rpcd(denied=("commit", "apply"), deny_as=deny_as)
    api = _api(router, _no_ssh())
    assert await _shown_on(api) is True

    for _ in range(attempts):
        with pytest.raises(OpenWrtResponseError):
            await api.set_wifi_state(SECTION, enabled=False)

    assert router.staged_now(api) == {}
    assert router.calls[-1] == REVERT
    assert api._set_wifi_state_ssh.await_count == attempts
    assert await _shown_on(api) is True


@pytest.mark.parametrize("deny_as", ["status", "rpc"])
@pytest.mark.asyncio
async def test_the_first_apply_after_a_refused_commit_really_switches(deny_as):
    """The refusal logs in again; the change staged before is in the old session.

    Seen on two real routers on 2026-12-28: ``apply`` of the empty new session
    answers "no data", the switch reported success and the Wi-Fi kept sending.
    """
    router = Rpcd(denied=("commit",), deny_as=deny_as)
    api = _api(router, _no_ssh())
    assert await _shown_on(api) is True

    for enabled in (False, True):
        assert await api.set_wifi_state(SECTION, enabled=enabled) is True
        assert router.committed[SECTION]["disabled"] == ("0" if enabled else "1")
        assert await _shown_on(api) is enabled

    assert router.staged_now(api) == {}
    api._set_wifi_state_ssh.assert_not_awaited()


@pytest.mark.parametrize("attempts", [1, 2])
@pytest.mark.asyncio
async def test_not_permitted_switches_over_ssh(attempts):
    router = Rpcd(denied=("commit", "apply"))
    ssh = AsyncMock(return_value=True)
    api = _api(router, ssh)
    await api.get_wifi_status()

    for _ in range(attempts):
        assert await api.set_wifi_state(SECTION, enabled=False) is True

    ssh.assert_awaited_with(SECTION, False)
    assert ssh.await_count == attempts
    assert router.staged_now(api) == {}


@pytest.mark.parametrize(
    "message",
    [
        "rpcd ACL blocks uci/commit/wireless (authenticated OK, method not permitted)",
        "Method Not Permitted",
        "rpcd ACL blocks uci/commit/wireless (cached this session)",
    ],
)
@pytest.mark.asyncio
async def test_not_permitted_messages_take_the_access_denied_path(message):
    api = _api(Rpcd(), AsyncMock(return_value=True))
    calls: list[tuple[str, str]] = []

    async def _call(obj, method, params, *args, **kwargs):
        calls.append((obj, method))
        if (obj, method) in (("uci", "commit"), ("uci", "apply")):
            raise OpenWrtMethodNotFoundError(message)
        return {}

    api._call = AsyncMock(side_effect=_call)

    assert await api.set_wifi_state(SECTION, enabled=True) is True
    assert calls == [("uci", "set"), ("uci", "commit"), ("uci", "apply"), REVERT[:2]]
    api._set_wifi_state_ssh.assert_awaited_once_with(SECTION, True)


# --- every other commit failure: revert, raise as before ----------------------


@pytest.mark.asyncio
async def test_other_commit_error_reverts_and_raises():
    router = Rpcd(failing={"commit": UBUS_UNKNOWN_ERROR})
    api = _api(router, _no_ssh())
    assert await _shown_on(api) is True

    with pytest.raises(OpenWrtResponseError, match="Failed to disable WiFi section"):
        await api.set_wifi_state(SECTION, enabled=False)

    assert router.calls[-1] == REVERT
    assert router.staged_now(api) == {}
    api._set_wifi_state_ssh.assert_not_awaited()
    assert await _shown_on(api) is True


@pytest.mark.asyncio
async def test_commit_timeout_reverts_and_raises():
    router = Rpcd()
    api = _api(router, _no_ssh())
    await api.get_wifi_status()
    real_call = api._call

    async def _call(obj, method, params, *args, **kwargs):
        if (obj, method) == ("uci", "commit"):
            raise OpenWrtTimeoutError("commit timed out")
        return await real_call(obj, method, params, *args, **kwargs)

    api._call = _call

    with pytest.raises(OpenWrtResponseError) as info:
        await api.set_wifi_state(SECTION, enabled=False)

    assert isinstance(info.value.__cause__, OpenWrtTimeoutError)
    assert router.calls[-1] == REVERT
    assert router.staged_now(api) == {}


@pytest.mark.parametrize(
    ("router", "ssh"),
    [
        (Rpcd(failing={"commit": UBUS_UNKNOWN_ERROR, "revert": 2}), _no_ssh()),
        (Rpcd(denied=("commit", "apply", "revert")), _no_ssh()),
    ],
    ids=["other-error", "not-permitted"],
)
@pytest.mark.asyncio
async def test_failed_revert_is_logged_not_raised(router, ssh, caplog):
    api = _api(router, ssh)
    await api.get_wifi_status()
    caplog.set_level(logging.DEBUG, logger="custom_components.openwrt_router.api")

    with pytest.raises(OpenWrtResponseError) as info:
        await api.set_wifi_state(SECTION, enabled=False)

    assert "revert" not in str(info.value)
    assert any(
        r.levelno == logging.WARNING and "revert" in r.getMessage()
        for r in caplog.records
    )


# --- a refused uci set stages nothing: no revert, straight to SSH -------------


@pytest.mark.asyncio
async def test_refused_set_does_not_revert():
    router = Rpcd(denied=("set", "commit", "apply"))
    api = _api(router, _no_ssh())
    await api.get_wifi_status()
    router.calls.clear()

    with pytest.raises(OpenWrtResponseError):
        await api.set_wifi_state(SECTION, enabled=False)

    assert REVERT not in router.calls
    api._set_wifi_state_ssh.assert_awaited_once()


# --- a mesh on the router: it watches its own radios during the change ----------


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("answer", [(0, "", b""), (-1, "", b""), OSError("no route")])
@pytest.mark.asyncio
async def test_with_a_mesh_the_router_watches_its_radios(answer, enabled):
    """Armed before the change, and never in the way of it."""
    router = Rpcd()
    api = _api(router, _no_ssh())
    await api.get_mesh_peers([{"ifname": "mesh0", "mode": "mesh", "mac": ""}])
    seen: list[tuple[str, dict]] = []

    async def ssh(command, **kwargs):
        seen.append((command, copy.deepcopy(router.committed[SECTION])))
        if isinstance(answer, Exception):
            raise answer
        return answer

    api._asyncssh_run = AsyncMock(side_effect=ssh)
    before = copy.deepcopy(router.committed[SECTION])

    assert await api.set_wifi_state(SECTION, enabled=enabled) is True

    assert seen == [(wake_command(), before)]
    assert router.committed[SECTION]["disabled"] == ("0" if enabled else "1")


@pytest.mark.asyncio
async def test_without_a_mesh_nothing_watches():
    api = _api(Rpcd(), _no_ssh())
    api._asyncssh_run = AsyncMock()
    await api.get_mesh_peers([{"ifname": "mesh0", "mode": "mesh", "mac": ""}])
    await api.get_mesh_peers([{"ifname": "sta0", "mode": "sta", "mac": ""}])

    assert await api.set_wifi_state(SECTION, enabled=True) is True

    api._asyncssh_run.assert_not_awaited()
