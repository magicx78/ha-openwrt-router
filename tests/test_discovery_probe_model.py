"""Discovery probe in api.py and the pure helpers in discovery_model.py (1.56.0).

The probe sends one anonymous ``session access`` call: no login, no
password, no rpcd session. The answer forms are the ones read from real
OpenWrt 25.12 routers during P0 (anonymous ``session access`` → ``result``;
an ACL-refused call → ``error`` -32002 "Access denied").
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest

from custom_components.openwrt_router.api import (
    OpenWrtTimeoutError,
    UbusProbeResult,
    async_probe_ubus,
    is_ubus_jsonrpc_reply,
)
from custom_components.openwrt_router.const import (
    DEFAULT_SESSION_ID,
    PROTOCOL_HTTP,
    PROTOCOL_HTTPS_INSECURE,
)
from custom_components.openwrt_router.discovery_model import (
    build_known_fleet,
    discoverable_ipv4,
    normalize_mac,
)

RPCD_ANON_RESULT = {
    "jsonrpc": "2.0",
    "id": 1,
    "result": [
        0,
        {
            "access-group": {"unauthenticated": ["read"]},
            "ubus": {"session": ["access", "login"]},
        },
    ],
}
RPCD_DENIED = {
    "jsonrpc": "2.0",
    "id": 1,
    "error": {"code": -32002, "message": "Access denied"},
}


def _resp(status: int = 200, body: Any = RPCD_ANON_RESULT) -> MagicMock:
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    resp = MagicMock()
    resp.status = status
    resp.content.read = AsyncMock(side_effect=[raw, b""])
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=resp)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


def _session(*outcomes: Any) -> MagicMock:
    """One outcome per attempt (HTTPS first, then HTTP): a response or an error."""
    session = MagicMock()
    calls = iter(outcomes)

    def post(url, **kwargs):
        outcome = next(calls)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    session.post = MagicMock(side_effect=post)
    return session


# ---------------------------------------------------------------------------
# reply recognition
# ---------------------------------------------------------------------------


class TestReplyRecognition:
    def test_rpcd_result(self):
        assert is_ubus_jsonrpc_reply(RPCD_ANON_RESULT)

    def test_rpcd_access_denied(self):
        assert is_ubus_jsonrpc_reply(RPCD_DENIED)

    @pytest.mark.parametrize(
        "data",
        [
            {},
            {"jsonrpc": "1.0", "result": 1},
            {"jsonrpc": "2.0"},
            {"jsonrpc": "2.0", "error": "nope"},
            {"status": "ok"},
            [1, 2],
            "OpenWrt",
            None,
        ],
    )
    def test_other_answers(self, data):
        assert not is_ubus_jsonrpc_reply(data)


# ---------------------------------------------------------------------------
# probe
# ---------------------------------------------------------------------------


class TestProbe:
    async def test_https_answer(self):
        session = _session(_resp())
        result = await async_probe_ubus(session, "192.168.50.20")
        assert result == UbusProbeResult(PROTOCOL_HTTPS_INSECURE, 443)
        assert session.post.call_count == 1

    async def test_anonymous_payload_no_credentials(self):
        session = _session(_resp(body=RPCD_DENIED))
        await async_probe_ubus(session, "192.168.50.20")
        url = session.post.call_args.args[0]
        kwargs = session.post.call_args.kwargs
        assert url == "https://192.168.50.20:443/ubus"
        payload = kwargs["json"]
        assert payload["params"][0] == DEFAULT_SESSION_ID
        assert payload["params"][1:3] == ["session", "access"]
        text = json.dumps(payload)
        assert "password" not in text and "login" not in text
        assert kwargs["allow_redirects"] is False
        assert kwargs["ssl"] is False  # certificate not judged, nothing secret sent

    async def test_falls_back_to_http(self):
        refused = aiohttp.ClientConnectionError("refused")
        session = _session(refused, _resp())
        result = await async_probe_ubus(session, "192.168.50.20")
        assert result == UbusProbeResult(PROTOCOL_HTTP, 80)
        assert session.post.call_args.args[0] == "http://192.168.50.20:80/ubus"

    @pytest.mark.parametrize(
        "https_resp",
        [
            _resp(404, b"Not Found"),
            _resp(302, b""),
            _resp(200, b"<html>login</html>"),
            _resp(200, {"jsonrpc": "1.0"}),
        ],
        ids=["404", "redirect", "html", "other-json"],
    )
    async def test_not_openwrt(self, https_resp):
        session = _session(https_resp, _resp(200, b"<html></html>"))
        assert await async_probe_ubus(session, "192.168.50.20") is None

    async def test_timeout_only_raises(self):
        session = _session(TimeoutError(), aiohttp.ClientConnectionError("x"))
        with pytest.raises(OpenWrtTimeoutError):
            await async_probe_ubus(session, "192.168.50.20")

    async def test_timeout_then_http_answer(self):
        session = _session(TimeoutError(), _resp())
        result = await async_probe_ubus(session, "192.168.50.20")
        assert result == UbusProbeResult(PROTOCOL_HTTP, 80)

    async def test_reply_split_across_reads_is_joined(self):
        """read() returns what is buffered; a split reply must still parse."""
        raw = json.dumps(RPCD_ANON_RESULT).encode()
        cm = _resp()
        resp = await cm.__aenter__()
        resp.content.read = AsyncMock(side_effect=[raw[:10], raw[10:], b""])
        result = await async_probe_ubus(_session(cm), "192.168.50.20")
        assert result == UbusProbeResult(PROTOCOL_HTTPS_INSECURE, 443)

    async def test_endless_body_stops_at_limit(self):
        cm = _resp()
        resp = await cm.__aenter__()
        resp.content.read = AsyncMock(side_effect=lambda n: b"x" * n)
        assert await async_probe_ubus(_session(cm, cm), "192.168.50.20") is None
        total = sum(c.args[0] for c in resp.content.read.await_args_list)
        assert total == 2 * 8192  # two attempts, each capped

    async def test_body_read_is_bounded(self):
        cm = _resp()
        session = _session(cm)
        await async_probe_ubus(session, "192.168.50.20")
        resp = await cm.__aenter__()
        assert resp.content.read.await_args.args[0] <= 8192


# ---------------------------------------------------------------------------
# discovery_model
# ---------------------------------------------------------------------------


class TestNormalizeMac:
    @pytest.mark.parametrize(
        "raw",
        ["02aabbccdd01", "02:AA:BB:CC:DD:01", "02-aa-bb-cc-dd-01", "02aa.bbcc.dd01"],
    )
    def test_spellings(self, raw):
        assert normalize_mac(raw) == "02:aa:bb:cc:dd:01"

    @pytest.mark.parametrize(
        "raw", [None, "", "zz:zz", "00:00:00:00:00:00", "ff:ff:ff:ff:ff:ff", 12]
    )
    def test_not_an_identity(self, raw):
        assert normalize_mac(raw) is None


class TestDiscoverableIpv4:
    @pytest.mark.parametrize("ip", ["10.0.0.5", "192.168.1.2", "172.16.4.4"])
    def test_private(self, ip):
        assert discoverable_ipv4(ip) == ip

    @pytest.mark.parametrize(
        "ip",
        ["8.8.8.8", "127.0.0.1", "169.254.1.1", "0.0.0.0", "239.1.1.1", "fd00::1", "x"],
    )
    def test_refused(self, ip):
        assert discoverable_ipv4(ip) is None


class TestKnownFleet:
    def test_ignored_entry_contributes_nothing(self):
        ignored = SimpleNamespace(
            entry_id="i", source="ignore", data={"host": "10.0.0.9"}
        )
        fleet = build_known_fleet([ignored])
        assert fleet.entry_for("10.0.0.9", None) is None

    def test_hostname_host_is_lower_cased(self):
        entry = SimpleNamespace(
            entry_id="r", source="user", data={"host": " Router.LAN "}
        )
        assert build_known_fleet([entry]).hosts == {"router.lan": "r"}

    def test_ambiguous_arp_gives_no_mac(self):
        data = SimpleNamespace(
            arp_table={"02:00:00:00:00:01": "10.0.0.7", "02:00:00:00:00:02": "10.0.0.7"}
        )
        entry = SimpleNamespace(
            entry_id="r",
            source="user",
            data={"host": "10.0.0.1"},
            runtime_data=SimpleNamespace(coordinator=SimpleNamespace(data=data)),
        )
        fleet = build_known_fleet([entry])
        assert fleet.mac_for_ip("10.0.0.7") is None

    def test_mock_entries_are_harmless(self):
        """A MagicMock entry (other tests) adds nothing and never raises."""
        fleet = build_known_fleet([MagicMock()])
        assert fleet.entry_for("10.0.0.1", "02:00:00:00:00:01") is None
