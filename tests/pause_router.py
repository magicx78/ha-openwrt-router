"""A simulated gateway with the rpcd plugin ``ha_openwrt_pause``.

Answers at the HTTP level (``session.post``), so the tests run the real
``OpenWrtAPI`` with its login and session renewal. The plugin behaves as the
real one does on OpenWrt 25.12.7 (scripts/openwrt_vm_test.py): pauses expire
by themselves, a repeated pause restarts the time, a reboot forgets all.
"""

from __future__ import annotations

import re
from typing import Any, Self

import aiohttp

from custom_components.openwrt_router.api import OpenWrtAPI

_MAC = re.compile(r"([0-9a-f]{2}:){5}[0-9a-f]{2}")


class _Response:
    status = 200

    def __init__(self, body: Any) -> None:
        self._body = body

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def json(self, content_type: Any = None) -> Any:
        return self._body


class _Fails:
    def __init__(self, error: Exception) -> None:
        self._error = error

    async def __aenter__(self) -> Any:
        raise self._error

    async def __aexit__(self, *_: object) -> None:
        return None


class PauseRouter:
    """The gateway; ``clock`` is the shared time of router and controller."""

    def __init__(self) -> None:
        self.clock = 1000.0
        self.pauses: dict[str, float] = {}  # MAC -> end
        self.calls: list[tuple[str, str]] = []  # (method, mac), plugin only
        self.installed = True
        self.allowed = True
        # method -> "offline" (nothing arrives), "lost" (carried out, the
        # answer is lost), or a reply that replaces the real one
        self.faults: dict[str, Any] = {}
        self._session = 1  # all zeros is "no session"

    def now(self) -> float:
        return self.clock

    def active(self) -> set[str]:
        return {m for m, end in self.pauses.items() if end > self.clock}

    def reboot(self) -> None:
        self.pauses.clear()
        self._session += 1

    def api(self) -> OpenWrtAPI:
        return OpenWrtAPI(
            host="192.0.2.1", port=80, username="root", password="x", session=self
        )

    # --- aiohttp.ClientSession ---

    def post(self, _url: str, *, json: dict[str, Any], **_: Any) -> Any:
        token, obj, method, params = json["params"]
        if (obj, method) == ("session", "login"):
            return self._result(
                {"ubus_rpc_session": f"{self._session:032d}", "timeout": 300}
            )
        if obj != "ha_openwrt_pause":
            return _Response({"result": [3]})
        if token != f"{self._session:032d}" or not self.allowed:
            return _Response({"error": {"code": -32002, "message": "Access denied"}})
        if not self.installed:
            return _Response({"result": [4]})
        self.calls.append((method, params.get("mac", "")))
        fault = self.faults.get(method)
        if fault == "offline":
            return _Fails(aiohttp.ServerDisconnectedError())
        reply = self._plugin(method, params)
        if fault == "lost":
            return _Fails(TimeoutError())
        return self._result(reply if fault is None else fault)

    @staticmethod
    def _result(data: Any) -> _Response:
        return _Response({"result": [0, data]})

    def _plugin(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        mac = params.get("mac", "")
        if method in ("pause", "resume") and not _MAC.fullmatch(mac):
            return {"ok": False, "api": 1, "error": "invalid_mac"}
        if method == "pause":
            seconds = params["seconds"]
            if not 10 <= seconds <= 1800:
                return {"ok": False, "api": 1, "error": "invalid_seconds"}
            self.pauses[mac] = self.clock + seconds
        elif method == "resume":
            self.pauses.pop(mac, None)
        elif method == "clear":
            self.pauses.clear()
        return {
            "ok": True,
            "api": 1,
            "active": True,
            "offload": False,
            "wan": ["wan"],
            "paused": [
                {"mac": m, "expires": int(self.pauses[m] - self.clock)}
                for m in sorted(self.active())
            ],
        }
