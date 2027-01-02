"""A simulated router on 127.0.0.1 for the setup guide tests.

Speaks just enough HTTP: the anonymous probe, ``session login`` and the
calls of ``check_capabilities``, with rpcd's answers (status 6 for a wrong
password, JSON-RPC -32002 for a call the login may not make). Every call is
recorded, so a test can prove that nothing was written.
"""

from __future__ import annotations

import json
import ssl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from aiohttp import web

PASSWORD = "sim-password"
_ANON = "0" * 32
_TOKEN = "a" * 32
_BASE = {("system", "board"), ("session", "login"), ("session", "destroy")}


class SimRouter:
    """``page``: "openwrt", "no_ubus" or "other"; ``rights``: login may read."""

    def __init__(
        self,
        *,
        page: str = "openwrt",
        rights: bool = False,
        write_allowed: bool = True,
        wifi: bool = True,
        radio_off: bool = False,
        broken_rpcd: bool = False,
        password: str | None = PASSWORD,
        keeps_password: bool = True,
        loses_answer: bool = False,
    ) -> None:
        self.loses_answer = loses_answer
        # None: a new router, rpcd lets every input in
        self.password = password
        self.keeps_password = keeps_password
        self.page = page
        self.rights = rights
        self.write_allowed = write_allowed
        self.wifi = wifi
        self.radio_off = radio_off  # has Wi-Fi, no interface is up
        self.broken_rpcd = broken_rpcd
        self.acl_text: str | None = None
        self.calls: list[tuple[str, str]] = []
        self.logins: list[str] = []
        self.port = 0

    @property
    def writes(self) -> list[tuple[str, str]]:
        """Calls that change a router (anything not known to be a read)."""
        reads = {"get", "read", "list", "stat", "info", "board", "dump", "status"}
        reads |= {"devices", "getDHCPLeases", "get_clients", "access"}
        reads |= {"login", "destroy"}
        return [c for c in self.calls if c[1] not in reads]

    async def index(self, request: web.Request) -> web.Response:
        body = {
            "openwrt": '<meta http-equiv="refresh" content="0; URL=cgi-bin/luci/">',
            "no_ubus": '<meta http-equiv="refresh" content="0; URL=cgi-bin/luci/">',
            "other": "<h1>My printer</h1>",
        }[self.page]
        return web.Response(text=body, content_type="text/html")

    async def ubus(self, request: web.Request) -> web.Response:
        if self.page != "openwrt":
            return web.Response(status=404, text="Not found")
        body = await request.json()
        token, obj, method, params = body["params"]
        self.calls.append((obj, method))
        return web.json_response(
            {"jsonrpc": "2.0", "id": body["id"], **self._answer(token, obj, method, params)}
        )

    def _answer(self, token: str, obj: str, method: str, params: Any) -> dict[str, Any]:
        denied = {"error": {"code": -32002, "message": "Access denied"}}
        if (obj, method) == ("session", "login"):
            self.logins.append(params["username"])
            if self.broken_rpcd:
                return {"error": {"code": -32603, "message": "Internal error"}}
            if self.password is not None and params["password"] != self.password:
                return {"result": [6]}
            return {"result": [0, {"ubus_rpc_session": _TOKEN}]}
        if token == _ANON:
            return {"result": [0, {"access": {}}]}
        if (obj, method) == ("luci", "setPassword"):
            if self.keeps_password:
                self.password = params["password"]
            if self.loses_answer:
                # set, but the answer never arrives the way rpcd means it
                return {"error": {"code": -32603, "message": "Internal error"}}
            return {"result": [0, {"result": self.keeps_password}]}
        if (obj, method) == ("file", "write"):
            if not self.write_allowed:
                return denied
            self.acl_text = params["data"]
            return {"result": [0]}
        if (obj, method) == ("file", "exec"):
            self.rights = self.rights or self.acl_text is not None
            return {"result": [0, {"code": 0}]}
        if (obj, method) not in _BASE and not self.rights:
            return denied
        if (obj, method) == ("system", "board"):
            return {
                "result": [
                    0,
                    {
                        "hostname": "sim-router",
                        "model": "Simulated Router",
                        "release": {"distribution": "OpenWrt", "version": "24.10.0"},
                    },
                ]
            }
        if obj == "file" and str(params.get("path", "")).endswith(".json"):
            if self.acl_text is None:
                return {"result": [4]}
            return {"result": [0, {"data": self.acl_text}]}
        if self.radio_off and (obj, method) == ("iwinfo", "devices"):
            return {"result": [0, {"devices": []}]}
        if self.radio_off and obj.startswith("hostapd"):
            return {"result": [4]}
        if not self.wifi and (obj == "iwinfo" or obj.startswith("hostapd")):
            return {"result": [4]}
        return {"result": [0, {}]}

    def app(self) -> web.Application:
        app = web.Application()
        app.router.add_get("/", self.index)
        app.router.add_post("/ubus", self.ubus)
        return app


@asynccontextmanager
async def running_router(
    router: SimRouter, ssl_context: ssl.SSLContext | None = None
) -> AsyncIterator[SimRouter]:
    runner = web.AppRunner(router.app())
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=ssl_context)
    await site.start()
    router.port = runner.addresses[0][1]
    try:
        yield router
    finally:
        await runner.cleanup()


def deployed_acl(router: SimRouter) -> Any:
    return None if router.acl_text is None else json.loads(router.acl_text)
