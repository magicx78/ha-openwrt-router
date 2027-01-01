"""Shared fixtures for the OpenWrt Router integration tests."""
from __future__ import annotations

import asyncio
import asyncio.base_events
import ipaddress
import os
import socket
import sys
import types
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Make custom_components importable as a namespace package.
# The project root contains custom_components/openwrt_router/ but no
# custom_components/__init__.py (HA convention).
# ---------------------------------------------------------------------------
_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

# Register custom_components as a namespace package pointing to the real dir
import importlib
_cc_path = os.path.join(_PROJECT_ROOT, "custom_components")
if "custom_components" not in sys.modules:
    _cc = types.ModuleType("custom_components")
    _cc.__path__ = [_cc_path]  # type: ignore[attr-defined]
    _cc.__package__ = "custom_components"
    sys.modules["custom_components"] = _cc
else:
    _cc = sys.modules["custom_components"]
    if _cc_path not in getattr(_cc, "__path__", []):
        _cc.__path__.insert(0, _cc_path)  # type: ignore[attr-defined]

# ---------------------------------------------------------------------------
# Now safe to import the integration
# ---------------------------------------------------------------------------
from custom_components.openwrt_router.api import (  # noqa: E402
    OpenWrtAPI,
    OpenWrtAuthError,
    OpenWrtConnectionError,
    OpenWrtMethodNotFoundError,
    OpenWrtResponseError,
    OpenWrtTimeoutError,
)
from custom_components.openwrt_router.const import (  # noqa: E402
    CLIENT_KEY_CONNECTED_SINCE,
    CLIENT_KEY_DHCP_EXPIRES,
    CLIENT_KEY_HOSTNAME,
    CLIENT_KEY_IP,
    CLIENT_KEY_MAC,
    CLIENT_KEY_RADIO,
    CLIENT_KEY_SIGNAL,
    CLIENT_KEY_SSID,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_PROTOCOL,
    CONF_USERNAME,
    DOMAIN,
    FEATURE_AVAILABLE_RADIOS,
    FEATURE_DHCP_LEASES,
    FEATURE_HAS_5GHZ,
    FEATURE_HAS_6GHZ,
    FEATURE_HAS_GUEST_WIFI,
    FEATURE_HAS_IWINFO,
    FEATURE_UCI_AVAILABLE,
    PROTOCOL_HTTP,
    RADIO_KEY_BAND,
    RADIO_KEY_BITRATE,
    RADIO_KEY_BSSID,
    RADIO_KEY_CHANNEL,
    RADIO_KEY_ENABLED,
    RADIO_KEY_FREQUENCY,
    RADIO_KEY_HTMODE,
    RADIO_KEY_HWMODE,
    RADIO_KEY_IFNAME,
    RADIO_KEY_IS_GUEST,
    RADIO_KEY_MODE,
    RADIO_KEY_NAME,
    RADIO_KEY_SSID,
    RADIO_KEY_TXPOWER,
    RADIO_KEY_UCI_SECTION,
)
from custom_components.openwrt_router.coordinator import (  # noqa: E402
    OpenWrtCoordinator,
    OpenWrtCoordinatorData,
)

# ---------------------------------------------------------------------------
# Mock ubus response data  (mirrors scripts/mock_router.py)
# ---------------------------------------------------------------------------

MOCK_SESSION_TOKEN = "deadbeefdeadbeefdeadbeefdeadbeef"

MOCK_BOARD_INFO = {
    "kernel": "6.6.73",
    "hostname": "OpenWrt-Dev",
    "model": "GL.iNet GL-MT3000",
    "board_name": "glinet,gl-mt3000",
    "release": {
        "distribution": "OpenWrt",
        "version": "24.10.0",
        "revision": "r28427",
        "codename": "Snapdragon",
        "target": "mediatek/filogic",
        "description": "OpenWrt 24.10.0 r28427",
    },
    "mac": "aa:bb:cc:dd:ee:ff",
}

MOCK_SYSTEM_INFO = {
    "uptime": 86400,
    "load": [65536, 131072, 98304],  # 1.0, 2.0, 1.5 × 65536
    "memory": {
        "total": 268435456,   # 256 MB
        "free": 134217728,    # 128 MB
        "shared": 4194304,
        "buffered": 8388608,
        "available": 142606336,
    },
}

MOCK_NETWORK_DUMP = {
    "interface": [
        {
            "interface": "wan",
            "up": True,
            "uptime": 3600,
            "proto": "dhcp",
            "l3_device": "wan",
            "ipv4-address": [{"address": "203.0.113.42", "mask": 24}],
        },
        {
            "interface": "lan",
            "up": True,
            "uptime": 86000,
            "proto": "static",
            "l3_device": "br-lan",
            "ipv4-address": [{"address": "192.168.1.1", "mask": 24}],
        },
    ]
}

# network.device status {} — counters live here, not in network.interface dump
MOCK_DEVICE_STATUS = {
    "wan": {
        "up": True,
        "devtype": "dsa",
        "speed": "1000F",
        "statistics": {"rx_bytes": 1048576, "tx_bytes": 524288},
    },
    "br-lan": {
        "up": True,
        "devtype": "bridge",
        "statistics": {"rx_bytes": 5242880, "tx_bytes": 2097152},
    },
}

MOCK_WIRELESS_STATUS = {
    "radio0": {
        "up": True,
        "pending": False,
        "interfaces": [
            {
                "ifname": "phy0-ap0",
                "config": {
                    "ssid": "OpenWrt-Home",
                    "mode": "ap",
                    "encryption": "psk2",
                    "disabled": False,
                    "section": "default_radio0",
                },
            }
        ],
    },
    "radio1": {
        "up": True,
        "pending": False,
        "interfaces": [
            {
                "ifname": "phy1-ap0",
                "config": {
                    "ssid": "OpenWrt-Home-5G",
                    "mode": "ap",
                    "encryption": "psk2",
                    "disabled": False,
                    "section": "default_radio1",
                },
            },
            {
                "ifname": "phy1-ap1",
                "config": {
                    "ssid": "Guest-WiFi",
                    "mode": "ap",
                    "encryption": "psk2",
                    "disabled": False,
                    "section": "guest_radio1",
                },
            },
        ],
    },
}

MOCK_IWINFO_INFO = {
    "phy0-ap0": {
        "ssid": "OpenWrt-Home",
        "bssid": "AA:BB:CC:DD:EE:01",
        "frequency": 2412,
        "phy": "radio0",
    },
    "phy1-ap0": {
        "ssid": "OpenWrt-Home-5G",
        "bssid": "AA:BB:CC:DD:EE:02",
        "frequency": 5200,
        "phy": "radio1",
    },
}

MOCK_UCI_WIRELESS = {
    "values": {
        "default_radio0": {
            ".type": "wifi-iface",
            "ssid": "OpenWrt-Home",
            "disabled": "0",
            "device": "radio0",
        },
        "default_radio1": {
            ".type": "wifi-iface",
            "ssid": "OpenWrt-Home-5G",
            "disabled": "0",
            "device": "radio1",
        },
        "guest_radio1": {
            ".type": "wifi-iface",
            "ssid": "Guest-WiFi",
            "disabled": "0",
            "device": "radio1",
        },
    }
}

MOCK_DHCP_LEASES_RAW = (
    "1741600000 b8:27:eb:aa:bb:01 192.168.1.101 raspberrypi 01:b8:27:eb:aa:bb:01\n"
    "1741600001 ac:de:48:11:22:01 192.168.1.102 myphone *\n"
)

MOCK_ASSOCLIST = {
    "results": [
        {"mac": "b8:27:eb:aa:bb:01", "signal": -55, "noise": -95},
        {"mac": "ac:de:48:11:22:01", "signal": -70, "noise": -95},
    ]
}

# All ubus responses keyed by (object, method)
MOCK_UBUS_RESPONSES: dict[tuple[str, str], Any] = {
    ("session", "login"): {
        "ubus_rpc_session": MOCK_SESSION_TOKEN,
        "timeout": 300,
        "expires": 300,
        "acls": {},
        "data": {"username": "root"},
    },
    ("system", "board"): MOCK_BOARD_INFO,
    ("system", "info"): MOCK_SYSTEM_INFO,
    ("network.interface", "dump"): MOCK_NETWORK_DUMP,
    ("network.device", "status"): MOCK_DEVICE_STATUS,
    ("network.wireless", "status"): MOCK_WIRELESS_STATUS,
    ("iwinfo", "info"): MOCK_IWINFO_INFO,
    ("iwinfo", "assoclist"): MOCK_ASSOCLIST,
    ("uci", "get"): MOCK_UCI_WIRELESS,
    ("uci", "set"): {},
    ("uci", "commit"): {},
    ("network", "reload"): {},
    ("file", "read"): {"data": MOCK_DHCP_LEASES_RAW},
}


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_mock_response(status: int = 200, json_data: Any = None):
    """Create a mock aiohttp response."""
    resp = AsyncMock()
    resp.status = status
    resp.json = AsyncMock(return_value=json_data or {})
    return resp


def _make_ubus_envelope(rpc_id: int, ubus_status: int, data: Any) -> dict:
    """Build a ubus JSON-RPC envelope."""
    return {
        "jsonrpc": "2.0",
        "id": rpc_id,
        "result": [ubus_status, data],
    }


@pytest.fixture
def mock_aiohttp_session():
    """Create a mock aiohttp.ClientSession that routes ubus calls."""
    session = MagicMock()

    def _post(url, json=None, **kwargs):
        """Simulate POST to /ubus (returns an async context manager)."""
        params = (json or {}).get("params", [None, "", "", {}])
        rpc_id = (json or {}).get("id", 1)
        obj = params[1] if len(params) > 1 else ""
        method = params[2] if len(params) > 2 else ""

        key = (obj, method)
        if key in MOCK_UBUS_RESPONSES:
            envelope = _make_ubus_envelope(rpc_id, 0, MOCK_UBUS_RESPONSES[key])
        else:
            envelope = _make_ubus_envelope(rpc_id, 3, None)  # METHOD_NOT_FOUND

        resp = _make_mock_response(200, envelope)

        # Async context manager support (NOT a coroutine - aiohttp session.post
        # returns an async CM directly, not a coroutine)
        cm = AsyncMock()
        cm.__aenter__ = AsyncMock(return_value=resp)
        cm.__aexit__ = AsyncMock(return_value=False)
        return cm

    session.post = MagicMock(side_effect=_post)
    return session


@pytest.fixture
def mock_api(mock_aiohttp_session):
    """Create an OpenWrtAPI instance with mock session."""
    api = OpenWrtAPI(
        host="192.168.1.1",
        port=80,
        username="root",
        password="test",
        session=mock_aiohttp_session,
        protocol="http",
    )
    import time
    # Pre-authenticate so tests don't need to call login() first
    api._token = MOCK_SESSION_TOKEN
    api._token_expires_at = time.monotonic() + 3600  # valid for 1h in tests
    return api


@pytest.fixture
def mock_coordinator_data():
    """Return a pre-populated OpenWrtCoordinatorData."""
    data = OpenWrtCoordinatorData()
    data.router_info = {
        "model": "GL.iNet GL-MT3000",
        "hostname": "OpenWrt-Dev",
        "release": {
            "distribution": "OpenWrt",
            "version": "24.10.0",
            "target": "mediatek/filogic",
        },
        "mac": "aa:bb:cc:dd:ee:ff",
        "board_name": "glinet,gl-mt3000",
        "kernel": "6.6.73",
        "platform_architecture": "mediatek/filogic",
    }
    data.uptime = 86400
    data.cpu_load = 100.0
    data.cpu_load_5min = 200.0
    data.cpu_load_15min = 150.0
    data.memory = {
        "total": 268435456,
        "free": 134217728,
        "shared": 4194304,
        "buffered": 8388608,
        "available": 142606336,
    }
    data.wan_status = {
        "connected": True,
        "interface": "wan",
        "ipv4": "203.0.113.42",
        "uptime": 3600,
        "proto": "dhcp",
        "rx_bytes": 1048576,
        "tx_bytes": 524288,
    }
    data.wan_connected = True
    data.wifi_radios = [
        {
            RADIO_KEY_NAME: "radio0",
            RADIO_KEY_IFNAME: "phy0-ap0",
            RADIO_KEY_SSID: "OpenWrt-Home",
            RADIO_KEY_BAND: "2.4g",
            RADIO_KEY_ENABLED: True,
            RADIO_KEY_IS_GUEST: False,
            RADIO_KEY_UCI_SECTION: "default_radio0",
            RADIO_KEY_MODE: "Master",
            RADIO_KEY_CHANNEL: 6,
            RADIO_KEY_FREQUENCY: 2437,
            RADIO_KEY_TXPOWER: 20,
            RADIO_KEY_BITRATE: 72.2,
            RADIO_KEY_HWMODE: "11n",
            RADIO_KEY_HTMODE: "HT20",
            RADIO_KEY_BSSID: "AA:BB:CC:DD:EE:01",
            "signal": -55,
            "noise": -92,
            "quality": 65,
            "quality_max": 100,
        },
        {
            RADIO_KEY_NAME: "radio1",
            RADIO_KEY_IFNAME: "phy1-ap0",
            RADIO_KEY_SSID: "OpenWrt-Home-5G",
            RADIO_KEY_BAND: "5g",
            RADIO_KEY_ENABLED: True,
            RADIO_KEY_IS_GUEST: False,
            RADIO_KEY_UCI_SECTION: "default_radio1",
            RADIO_KEY_MODE: "Master",
            RADIO_KEY_CHANNEL: 36,
            RADIO_KEY_FREQUENCY: 5180,
            RADIO_KEY_TXPOWER: 23,
            RADIO_KEY_BITRATE: 433.3,
            RADIO_KEY_HWMODE: "11ac",
            RADIO_KEY_HTMODE: "VHT80",
            RADIO_KEY_BSSID: "AA:BB:CC:DD:EE:02",
            "signal": -48,
            "noise": -95,
            "quality": 78,
            "quality_max": 100,
        },
        {
            RADIO_KEY_NAME: "radio1",
            RADIO_KEY_IFNAME: "phy1-ap1",
            RADIO_KEY_SSID: "Guest-WiFi",
            RADIO_KEY_BAND: "5g",
            RADIO_KEY_ENABLED: True,
            RADIO_KEY_IS_GUEST: True,
            RADIO_KEY_UCI_SECTION: "guest_radio1",
            RADIO_KEY_MODE: "Master",
            RADIO_KEY_CHANNEL: 36,
            RADIO_KEY_FREQUENCY: 5180,
            RADIO_KEY_TXPOWER: None,
            RADIO_KEY_BITRATE: None,
            RADIO_KEY_HWMODE: None,
            RADIO_KEY_HTMODE: None,
            RADIO_KEY_BSSID: None,
            "signal": None,
            "noise": None,
            "quality": None,
            "quality_max": None,
        },
    ]
    data.clients = [
        {
            CLIENT_KEY_MAC: "B8:27:EB:AA:BB:01",
            CLIENT_KEY_IP: "192.168.1.101",
            CLIENT_KEY_HOSTNAME: "raspberrypi",
            CLIENT_KEY_SIGNAL: -55,
            CLIENT_KEY_SSID: "OpenWrt-Home",
            CLIENT_KEY_RADIO: "phy0-ap0",
            CLIENT_KEY_CONNECTED_SINCE: "2026-04-07T10:00:00+00:00",
            CLIENT_KEY_DHCP_EXPIRES: 9999999999,
        },
        {
            CLIENT_KEY_MAC: "AC:DE:48:11:22:01",
            CLIENT_KEY_IP: "192.168.1.102",
            CLIENT_KEY_HOSTNAME: "myphone",
            CLIENT_KEY_SIGNAL: -70,
            CLIENT_KEY_SSID: "OpenWrt-Home-5G",
            CLIENT_KEY_RADIO: "phy1-ap0",
            CLIENT_KEY_CONNECTED_SINCE: "2026-04-07T10:05:00+00:00",
            CLIENT_KEY_DHCP_EXPIRES: 9999999999,
        },
    ]
    data.client_count = 2
    data.dhcp_leases = {
        "B8:27:EB:AA:BB:01": {"ip": "192.168.1.101", "hostname": "raspberrypi", "expires": 9999999999},
        "AC:DE:48:11:22:01": {"ip": "192.168.1.102", "hostname": "myphone", "expires": 9999999999},
    }
    data.disk_space = {
        "primary": {
            "mount": "/",
            "total_mb": 100,
            "used_mb": 30,
            "free_mb": 70,
            "usage_percent": 30.0,
        }
    }
    data.tmpfs = {
        "total_mb": 128.0,
        "used_mb": 10.0,
        "free_mb": 118.0,
        "usage_percent": 7.8,
    }
    data.active_connections = 42
    data.active_connections_complete = True
    data.features = {
        FEATURE_HAS_IWINFO: True,
        FEATURE_HAS_5GHZ: True,
        FEATURE_HAS_6GHZ: False,
        FEATURE_HAS_GUEST_WIFI: True,
        FEATURE_AVAILABLE_RADIOS: ["phy0-ap0", "phy1-ap0", "phy1-ap1"],
        FEATURE_UCI_AVAILABLE: True,
        FEATURE_DHCP_LEASES: True,
    }
    return data


@pytest.fixture
def mock_coordinator(mock_coordinator_data):
    """Create a mock OpenWrtCoordinator with pre-populated data."""
    coordinator = MagicMock(spec=OpenWrtCoordinator)
    coordinator.data = mock_coordinator_data
    coordinator.last_update_success = True
    coordinator.update_interval = MagicMock()
    coordinator.update_interval.total_seconds.return_value = 30.0

    # Properties
    coordinator.router_info = mock_coordinator_data.router_info
    coordinator.features = mock_coordinator_data.features

    # Methods
    coordinator.get_client_by_mac = MagicMock(
        side_effect=lambda mac: next(
            (c for c in mock_coordinator_data.clients if c[CLIENT_KEY_MAC].upper() == mac.upper()),
            None,
        )
    )
    coordinator.is_client_connected = MagicMock(
        side_effect=lambda mac: any(
            c[CLIENT_KEY_MAC].upper() == mac.upper() for c in mock_coordinator_data.clients
        )
    )
    coordinator.async_request_refresh = AsyncMock()
    coordinator.async_add_listener = MagicMock(return_value=lambda: None)

    return coordinator


@pytest.fixture
def mock_config_entry():
    """Create a mock ConfigEntry."""
    entry = MagicMock()
    entry.entry_id = "test_entry_id"
    entry.title = "OpenWrt-Dev"
    entry.data = {
        CONF_HOST: "192.168.1.1",
        CONF_PORT: 80,
        CONF_USERNAME: "root",
        CONF_PASSWORD: "test",
        CONF_PROTOCOL: PROTOCOL_HTTP,
    }
    entry.unique_id = "aabbccddeeff"
    return entry


@pytest.fixture
def mock_config_entry_with_runtime(mock_config_entry, mock_api, mock_coordinator):
    """ConfigEntry with runtime_data set."""
    from custom_components.openwrt_router import OpenWrtRuntimeData
    mock_config_entry.runtime_data = OpenWrtRuntimeData(
        api=mock_api, coordinator=mock_coordinator
    )
    return mock_config_entry

@pytest.fixture(autouse=True)
def _reset_root_warning_latch(monkeypatch):
    """Isolate tests from the process-wide root-account warning latch."""
    from custom_components.openwrt_router import api as api_module

    monkeypatch.setattr(api_module, "_ROOT_WARNED_HOSTS", set())


@pytest.fixture(autouse=True)
def _diag_auto_checks_off(monkeypatch):
    """The diagnosis tests count every packet of the targets they set up.

    ``test_diag_auto.py`` switches the automatic checks on itself.
    """
    from custom_components.openwrt_router import diag_runtime

    monkeypatch.setattr(diag_runtime, "AUTO_CHECKS_DEFAULT", False)


@pytest.fixture(autouse=True)
def _reset_gateway_memory(monkeypatch):
    """Isolate tests from the process-wide topology gateway-role memory."""
    from custom_components.openwrt_router import topology_mesh

    monkeypatch.setattr(topology_mesh, "_GATEWAY_MEMORY", {})


@pytest.fixture(autouse=True)
def _no_probe_left_unstarted(monkeypatch):
    """Fail the test that leaves a config probe that never got a step.

    A ``hass`` double whose ``async_create_task`` neither runs nor closes the
    coroutine leaves it lying around. Python reports that only when the
    garbage collector finds it ("coroutine '..._async_probe_loop' was never
    awaited"), in whatever test happens to run then. This names the test
    that caused it. Real Home Assistant starts the task at once.
    """
    import inspect

    from custom_components.openwrt_router import config_api

    handed: list[Any] = []
    real = config_api.ConfigurationManager._async_probe_loop

    def recording(self, router_id: str, reason: str) -> Any:
        coro = real(self, router_id, reason)
        handed.append(coro)
        return coro

    monkeypatch.setattr(
        config_api.ConfigurationManager, "_async_probe_loop", recording
    )
    yield
    left = [c for c in handed if inspect.getcoroutinestate(c) == inspect.CORO_CREATED]
    for coro in left:
        coro.close()  # reported here, not by the garbage collector later
    assert not left, (
        f"{len(left)} config probe(s) were handed to hass.async_create_task and "
        "never started: the hass double must run or close the coroutine"
    )


# ---------------------------------------------------------------------------
# No real network in the test suite
#
# First line: ``asyncio.open_connection`` (used by the coordinator's latency
# probe to 8.8.8.8:53) is replaced by a stub with a FIXED result. Default: the
# connection FAILS with an OSError, like on an offline machine, so the result
# no longer depends on whether the machine running the tests has internet.
# Tests that check the probe on purpose use the ``network_stub`` fixture:
#
#     def test_probe_ok(network_stub):
#         network_stub.succeed()          # the probe now "connects"
#         ...
#         assert network_stub.calls == [("8.8.8.8", 53)]
#
#     network_stub.fail(TimeoutError())  # a different failure
#
# ``patch("asyncio.open_connection", ...)`` inside a test still works.
#
# Second line: any real connect to a non-loopback address (socket.connect,
# loop.create_connection, loop.sock_connect) raises RealNetworkBlockedError
# naming the test, and the test also fails at teardown, even if the code under
# test swallowed the exception. Loopback and unix sockets stay allowed (the
# asyncio self-pipe / socketpair use loopback on Windows). A test that provokes
# a block on purpose must clear ``network_stub.violations``.
#
# Third line (UDP): a datagram needs no connect, so ``socket.sendto`` and
# ``socket.sendmsg`` with a non-loopback address are blocked the same way, and
# so are ``send``/``sendall``/``sendmsg`` on a UDP socket whose peer is not
# loopback (a peer set around the guarded connect, e.g. an inherited
# descriptor). This covers asyncio datagram transports and
# ``loop.sock_sendto`` too, which end in these socket methods.
#
# Fourth line (names): ``socket.getaddrinfo`` of a host name that is not a
# loopback name is blocked before the real resolver runs, so no DNS query
# leaves the machine (``loop.getaddrinfo`` and ``create_datagram_endpoint``
# with a host name end here too). IP literals and loopback names
# (``localhost``, ``*.localhost``) keep working. See
# tests/test_conftest_udp_guard.py.
#
# Known gaps (not guarded): a raw ``_socket.socket`` (the C type below
# ``socket.socket``), ``os.write`` on the file descriptor of a connected
# socket, a bound method captured before this fixture ran (e.g. at import
# time: ``send = sock.sendto``), and the Windows Proactor loop, whose
# datagram transport sends through overlapped I/O, not these methods.
# ---------------------------------------------------------------------------


class RealNetworkBlockedError(RuntimeError):
    """A test tried to open a real connection to a non-loopback address."""


_REAL_OPEN_CONNECTION = asyncio.open_connection
_REAL_SOCK_CONNECT = socket.socket.connect
_REAL_SOCK_CONNECT_EX = socket.socket.connect_ex
_REAL_CREATE_CONNECTION = asyncio.base_events.BaseEventLoop.create_connection
_REAL_SOCK_SENDTO = socket.socket.sendto
_REAL_SOCK_SENDMSG = socket.socket.sendmsg
_REAL_SOCK_SEND = socket.socket.send
_REAL_SOCK_SENDALL = socket.socket.sendall
_REAL_GETADDRINFO = socket.getaddrinfo
_LOOPBACK_NAMES = ("localhost", "ip6-localhost", "ip6-loopback")
_current_stub: _NetworkStub | None = None


def _is_loopback(host: Any) -> bool:
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if host in (None, "", "localhost"):
        return True
    try:
        return ipaddress.ip_address(str(host).split("%")[0]).is_loopback
    except ValueError:
        return False  # a real hostname would need DNS: not allowed


class _NetworkStub:
    """Fixed replacement for the outbound connection of the latency probe."""

    def __init__(self, nodeid: str) -> None:
        self.nodeid = nodeid
        self.calls: list[tuple[Any, Any]] = []
        self.violations: list[str] = []
        self._make_exc: Any = self._default_exc

    @staticmethod
    def _default_exc() -> OSError:
        return OSError(
            "network blocked by the test suite (default probe result: failure)"
        )

    def fail(self, exc: BaseException | None = None) -> None:
        """Make the probe fail with ``exc`` (default: the OSError above)."""
        self._make_exc = (lambda: exc) if exc is not None else self._default_exc

    def succeed(self) -> None:
        """Make the probe connect (returns a fake reader and writer)."""
        self._make_exc = None

    async def open_connection(self, host=None, port=None, *args, **kwargs):
        self.calls.append((host, port))
        if _is_loopback(host):
            return await _REAL_OPEN_CONNECTION(host, port, *args, **kwargs)
        if self._make_exc is not None:
            raise self._make_exc()
        writer = MagicMock()
        writer.wait_closed = AsyncMock()
        return MagicMock(), writer

    def block(self, what: str, addr: Any) -> None:
        msg = (
            f"real network access blocked in {self.nodeid}: {what} to {addr!r}. "
            "Use the network_stub fixture or mock the call."
        )
        self.violations.append(msg)
        raise RealNetworkBlockedError(msg)


def _guard_addr(what: str, addr: Any) -> None:
    host = addr[0] if isinstance(addr, tuple) and addr else None
    if isinstance(addr, tuple) and addr and not _is_loopback(host):
        if _current_stub is not None:
            _current_stub.block(what, addr)


def _guarded_connect(self, addr):
    if self.family in (socket.AF_INET, socket.AF_INET6):
        _guard_addr("socket.connect", addr)
    return _REAL_SOCK_CONNECT(self, addr)


def _guarded_connect_ex(self, addr):
    if self.family in (socket.AF_INET, socket.AF_INET6):
        _guard_addr("socket.connect_ex", addr)
    return _REAL_SOCK_CONNECT_EX(self, addr)


def _is_inet(sock: socket.socket) -> bool:
    return sock.family in (socket.AF_INET, socket.AF_INET6)


def _guard_udp_peer(sock: socket.socket, what: str) -> None:
    """Block send()/sendmsg() without address on a UDP socket with a real peer."""
    if not _is_inet(sock) or sock.type != socket.SOCK_DGRAM:
        return
    try:
        peer = sock.getpeername()
    except OSError:
        return  # not connected: the real call fails on its own
    _guard_addr(what, peer)


def _guarded_sendto(self, *args):
    # sendto(data, address) or sendto(data, flags, address)
    if _is_inet(self) and len(args) in (2, 3):
        _guard_addr("socket.sendto", args[-1])
    return _REAL_SOCK_SENDTO(self, *args)


def _guarded_sendmsg(self, *args):
    # sendmsg(buffers[, ancdata[, flags[, address]]])
    if len(args) >= 4 and args[3] is not None:
        if _is_inet(self):
            _guard_addr("socket.sendmsg", args[3])
    else:
        _guard_udp_peer(self, "socket.sendmsg")
    return _REAL_SOCK_SENDMSG(self, *args)


def _guarded_send(self, *args):
    _guard_udp_peer(self, "socket.send")
    return _REAL_SOCK_SEND(self, *args)


def _guarded_sendall(self, *args):
    _guard_udp_peer(self, "socket.sendall")
    return _REAL_SOCK_SENDALL(self, *args)


def _needs_dns(host: Any) -> bool:
    """True for a host name a real resolver would have to look up."""
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if not isinstance(host, str) or not host:
        return False
    try:
        ipaddress.ip_address(host.split("%")[0])
        return False  # an IP literal needs no DNS
    except ValueError:
        pass
    name = host.lower().rstrip(".")
    return not (name in _LOOPBACK_NAMES or name.endswith(".localhost"))


def _guarded_getaddrinfo(host, *args, **kwargs):
    if _needs_dns(host) and _current_stub is not None:
        _current_stub.block("socket.getaddrinfo", (host, *args[:1]))
    return _REAL_GETADDRINFO(host, *args, **kwargs)


async def _guarded_create_connection(self, factory, host=None, port=None, **kw):
    if host is not None and "sock" not in kw:
        _guard_addr("loop.create_connection", (host, port))
    return await _REAL_CREATE_CONNECTION(self, factory, host, port, **kw)


def _loop_classes_with_sock_connect() -> list[type]:
    import asyncio.selector_events as sel

    classes: list[type] = [sel.BaseSelectorEventLoop]
    import asyncio.proactor_events as pro

    classes.append(pro.BaseProactorEventLoop)
    return classes


def _wrap_sock_connect(real):
    async def sock_connect(self, sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            _guard_addr("loop.sock_connect", address)
        return await real(self, sock, address)

    return sock_connect


@pytest.fixture(autouse=True)
def network_stub(request, monkeypatch):
    """Block real network access; see the block comment above."""
    global _current_stub
    stub = _NetworkStub(request.node.nodeid)
    _current_stub = stub
    monkeypatch.setattr(asyncio, "open_connection", stub.open_connection)
    monkeypatch.setattr(socket.socket, "connect", _guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", _guarded_connect_ex)
    monkeypatch.setattr(socket.socket, "sendto", _guarded_sendto)
    monkeypatch.setattr(socket.socket, "sendmsg", _guarded_sendmsg)
    monkeypatch.setattr(socket.socket, "send", _guarded_send)
    monkeypatch.setattr(socket.socket, "sendall", _guarded_sendall)
    monkeypatch.setattr(socket, "getaddrinfo", _guarded_getaddrinfo)
    monkeypatch.setattr(
        asyncio.base_events.BaseEventLoop,
        "create_connection",
        _guarded_create_connection,
    )
    for cls in _loop_classes_with_sock_connect():
        if "sock_connect" in vars(cls):
            monkeypatch.setattr(
                cls, "sock_connect", _wrap_sock_connect(vars(cls)["sock_connect"])
            )
    yield stub
    _current_stub = None
    assert not stub.violations, chr(10).join(stub.violations)


# --- Invented disks ---------------------------------------------------------------------
# ``store_guard`` counts a write as stored only when the file holds it (Q8). The
# code under test reads the real file of the real ``Store``. A store invented by
# a test has no file: what its ``async_load`` gives is its disk, so a test disk
# that drops a write without a word is caught the same way.


@pytest.fixture(autouse=True)
def _invented_disks_are_read_back(monkeypatch: pytest.MonkeyPatch) -> None:
    from homeassistant.helpers.storage import Store

    from custom_components.openwrt_router import store_guard

    real = store_guard._async_on_disk

    async def on_disk(store: Any) -> Any:
        if isinstance(store, Store):
            return await real(store)
        found = await store.async_load()
        return store_guard._NOTHING if found is None else found

    monkeypatch.setattr(store_guard, "_async_on_disk", on_disk)


# --- No stray directories --------------------------------------------------------------
# HA's real Store writes below ``hass.config.config_dir``; on a MagicMock hass that
# path is a MagicMock repr and the file lands in ``./MagicMock/...`` of the working
# directory. The integration refuses to start a store without a real config dir
# (``heal_engine._config_dir_usable``); this hook fails the run should any test
# still leave such a directory behind (also one left by an earlier run).
STRAY_DIRS: tuple[str, ...] = ("MagicMock",)


def _stray_paths() -> list[Path]:
    roots = dict.fromkeys((Path.cwd().resolve(), Path(_PROJECT_ROOT).resolve()))
    return [
        root / name for root in roots for name in STRAY_DIRS if (root / name).exists()
    ]


# The key of the final summary line: "N passed, 1 stray MagicMock directory
# (run failed)" instead of a plain "N passed" (review of PR #78, nit e).
STRAY_SUMMARY_KEY = "stray MagicMock directory (run failed)"
_STRAY_STASH = pytest.StashKey[list[Path]]()


class _StrayEntry:
    """One entry of the summary stats (counted in the final line)."""

    count_towards_summary = True


def _stray_message(stray: list[Path]) -> str:
    return (
        "RUN FAILED: stray directory left after the tests (a store on a mocked "
        "hass?): "
        + ", ".join(str(p) for p in stray)
        + ". Remove it; the exit code is 1 even though the tests passed."
    )


def pytest_sessionfinish(session: Any, exitstatus: Any) -> None:
    """Fail the session when a stray directory exists after the tests."""
    stray = _stray_paths()
    if not stray:
        return
    session.exitstatus = pytest.ExitCode.TESTS_FAILED
    session.config.stash[_STRAY_STASH] = stray
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.stats.setdefault(STRAY_SUMMARY_KEY, []).append(_StrayEntry())
        reporter.write_line(_stray_message(stray), red=True)
    else:
        print(_stray_message(stray), file=sys.stderr)


def pytest_terminal_summary(
    terminalreporter: Any, exitstatus: Any, config: Any
) -> None:
    """Name the stray directory in its own section above the final line."""
    stray = config.stash.get(_STRAY_STASH, None)
    if not stray:
        return
    terminalreporter.section("stray directories", sep="=", red=True, bold=True)
    for path in stray:
        terminalreporter.write_line(str(path), red=True)
    terminalreporter.write_line(_stray_message(stray), red=True)


# Matched on the last part of the module name: pytest puts ``tests/`` on the
# path, so the same kit is ``tests.switch_hass_kit`` or ``switch_hass_kit``
# depending on how a test module imports it (tests/test_conftest_gc_guard.py).
_REAL_TIME_KITS = frozenset({"snmp_switch_kit", "switch_hass_kit"})


def uses_real_time_kit(module: Any) -> bool:
    """True if ``module`` holds anything defined in one of the switch kits."""
    for value in vars(module).values():
        name = getattr(value, "__module__", None)
        if isinstance(name, str) and name.rpartition(".")[2] in _REAL_TIME_KITS:
            return True
    return False


@pytest.fixture(autouse=True, scope="module")
def _no_full_gc_during_real_time_tests(request):
    """Keep a full GC run out of the tests with real UDP timeouts.

    The simulated switch (tests/snmp_switch_kit.py) answers on the same event
    loop as the client, and the tests use timeouts down to 0.2 s (0.3 s in
    tests/switch_hass_kit.py). A full (generation 2) collection over the heap
    the whole session has built up (about 1.5 million objects) stalls the
    loop for about 0.5 s on a fast machine and longer on a busy one or a CI
    runner, so a request then times out without the switch or the client
    being at fault. Collecting once before such a module and freezing the
    survivors keeps later full collections small; the objects return to
    normal GC tracking after the module. Which modules count is decided by
    ``uses_real_time_kit`` (pinned by tests/test_conftest_gc_guard.py).
    """
    module = request.module
    if not uses_real_time_kit(module):
        yield
        return
    import gc

    gc.collect()
    gc.freeze()
    try:
        yield
    finally:
        gc.unfreeze()
