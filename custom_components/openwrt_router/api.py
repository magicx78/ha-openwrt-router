"""OpenWrt ubus / rpcd JSON-RPC API client."""

from __future__ import annotations

import asyncio
import base64
import binascii
import contextlib
import ipaddress
import json
import logging
import re
import shlex
import ssl
import struct
import time
from collections.abc import AsyncIterator, Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Final

import aiohttp
import asyncssh

from . import oui, remote_shell, wifi_pass_shell
from .const import (
    ARP_READ_TRUNCATION_BYTES,
    BRIDGE_PORT_MAP_REFRESH_INTERVAL,
    CAPABILITY_NO_WIFI,
    CLIENT_KEY_CONFIDENCE,
    CLIENT_KEY_CONNECTED_SINCE,
    CLIENT_KEY_CONNECTION_TYPE,
    CLIENT_KEY_DHCP_EXPIRES,
    CLIENT_KEY_HOSTNAME,
    CLIENT_KEY_IP,
    CLIENT_KEY_MAC,
    CLIENT_KEY_RADIO,
    CLIENT_KEY_RANDOM_MAC,
    CLIENT_KEY_SIGNAL,
    CLIENT_KEY_SOURCE,
    CLIENT_KEY_SSID,
    CLIENT_KEY_UNAUTHORIZED,
    CLIENT_KEY_VENDOR,
    CLIENT_KEY_WEB_URL,
    CONFIDENCE_HIGH,
    CONFIDENCE_MEDIUM,
    CONNECTION_TYPE_WIRELESS,
    CONNTRACK_READ_TRUNCATION_BYTES,
    CONNTRACK_TABLE_MAX_BYTES,
    CONNTRACK_TABLE_MAX_LINES,
    CONNTRACK_TABLE_TIMEOUT_S,
    DEFAULT_PROTOCOL,
    DEFAULT_SESSION_ID,
    DEFAULT_TIMEOUT,
    DHCP_LEASES_PATH,
    GUEST_SSID_KEYWORDS,
    HOST_HINTS_REFRESH_SECONDS,
    HOSTAPD_REDISCOVER_INTERVAL,
    HOSTAPD_SETTLE_S,
    LLDP_CLI_NEIGHBORS_CMD,
    LLDP_KEY_CAPABILITIES,
    LLDP_KEY_CHASSIS_DESCR,
    LLDP_KEY_CHASSIS_ID,
    LLDP_KEY_CHASSIS_NAME,
    LLDP_KEY_LOCAL_INTERFACE,
    LLDP_KEY_MGMT_IP,
    LLDP_KEY_PORT_DESCR,
    LLDP_KEY_PORT_ID,
    LLDP_REFRESH_INTERVAL,
    LLDP_STATUS_ERROR,
    LLDP_STATUS_NO_NEIGHBORS,
    LLDP_STATUS_OK,
    LLDP_STATUS_UNAVAILABLE,
    LLDP_UNAVAILABLE_RETRY_INTERVAL,
    MESH_DEVICE_NAME_RE,
    MESH_IFACE_MODES,
    MESH_PEERS_REFRESH_INTERVAL,
    NON_AP_RADIO_MODES,
    PROTOCOL_HTTP,
    PROTOCOL_HTTPS,
    PROTOCOL_HTTPS_INSECURE,
    RADIO_BAND_5GHZ_KEYWORDS,
    RADIO_BAND_6GHZ_KEYWORDS,
    RADIO_BAND_24GHZ_KEYWORDS,
    RADIO_KEY_BAND,
    RADIO_KEY_BITRATE,
    RADIO_KEY_BSSID,
    RADIO_KEY_CENTER_CHAN1,
    RADIO_KEY_CHANNEL,
    RADIO_KEY_ENABLED,
    RADIO_KEY_FREQUENCY,
    RADIO_KEY_HTMODE,
    RADIO_KEY_HWMODE,
    RADIO_KEY_IFNAME,
    RADIO_KEY_IFNAME_IS_SECTION,
    RADIO_KEY_IS_GUEST,
    RADIO_KEY_MESH_ID,
    RADIO_KEY_MODE,
    RADIO_KEY_NAME,
    RADIO_KEY_NETWORK_ENABLED,
    RADIO_KEY_PHY,
    RADIO_KEY_RADIO_OFF,
    RADIO_KEY_ROAMING,
    RADIO_KEY_SSID,
    RADIO_KEY_TXPOWER,
    RADIO_KEY_UCI_CHANNEL,
    RADIO_KEY_UCI_SECTION,
    RC_LIST_DOWN_REFRESH_INTERVAL,
    RC_LIST_REFRESH_INTERVAL,
    RC_LIST_WATCHED_SERVICES,
    SESSION_LIFETIME_SECONDS,
    SESSION_LOGIN_TIMEOUT_SECONDS,
    SESSION_REFRESH_MARGIN_SECONDS,
    SOURCE_HOSTAPD,
    SOURCE_IWINFO,
    SSH_SLOW_REFRESH_INTERVAL,
    STREAM_CONNECT_TIMEOUT,
    STREAM_EVENT_MAX_BYTES,
    STREAM_FORBIDDEN_OBJECTS,
    STREAM_IDLE_TIMEOUT,
    UBUS_DEVICE_OBJECT,
    UBUS_DEVICE_STATUS,
    UBUS_FILE_OBJECT,
    UBUS_FILE_READ,
    UBUS_IWINFO_ASSOCLIST,
    UBUS_IWINFO_INFO,
    UBUS_IWINFO_OBJECT,
    UBUS_IWINFO_SCAN,
    UBUS_LOG_OBJECT,
    UBUS_LOG_READ,
    UBUS_NETWORK_DUMP,
    UBUS_NETWORK_OBJECT,
    UBUS_NETWORK_RELOAD,
    UBUS_NETWORK_RELOAD_METHOD,
    UBUS_SESSION_METHOD_DESTROY,
    UBUS_SESSION_METHOD_LOGIN,
    UBUS_SESSION_OBJECT_LOGIN,
    UBUS_SYSTEM_BOARD,
    UBUS_SYSTEM_INFO,
    UBUS_SYSTEM_OBJECT,
    UBUS_SYSTEM_REBOOT,
    UBUS_UCI_COMMIT,
    UBUS_UCI_GET,
    UBUS_UCI_OBJECT,
    UBUS_UCI_SET,
    UBUS_USTEER_GET_CLIENTS,
    UBUS_USTEER_OBJECT,
    UBUS_WIREGUARD_OBJECT,
    UBUS_WIREGUARD_READ,
    UBUS_WIRELESS_OBJECT,
    UBUS_WIRELESS_STATUS,
    WAN_INTERFACE_NAMES,
    WAN_INTERFACE_PREFIXES,
    WAN_PROTOS,
)
from .mac_utils import is_locally_administered
from .port_openings import parse_leases, parse_leases6
from .retry_gate import RetryGate
from .wifi_band import (
    UCI_BAND_MAP,
    band_from_channel,
    band_from_frequency,
    band_from_hwmode,
)

_LOGGER = logging.getLogger(__name__)

# M-4: hosts whose root-account warning was already logged in this process.
# Module level on purpose: every config-entry setup retry builds a new
# OpenWrtAPI, so a per-instance latch warned again on each retry.
_ROOT_WARNED_HOSTS: set[str] = set()

# P-6: rejected logins in a row before the exponential auth backoff blocks
# further logins (see OpenWrtAPI._call).
_MAX_AUTH_FAILURES = 3

# Per-core CPU load: system/info reports the run-queue average, so 1.0 on a
# dual-core router is half its capacity. The core count comes from
# /proc/cpuinfo via ubus file/read (rpcd ACL v7), read once per API instance.
# A failed read is retried only after these intervals (seconds), so a router
# whose ACL predates v7 costs no extra call per poll.
PROC_CPUINFO_PATH = "/proc/cpuinfo"
CPU_CORES_RETRY_INTERVAL = 3600.0  # not permitted / no processor lines
CPU_CORES_TRANSIENT_RETRY_INTERVAL = 300.0  # timeout / connection error

# Real processor use: /proc/stat counts the time each core spent per state
# since boot, so the difference of two polls is the use in between (rpcd ACL
# v9). A poll sooner than the minimum keeps the last value (a few ticks say
# nothing); after a gap above the maximum the average would hide the present.
# A refused read waits CPU_CORES_RETRY_INTERVAL like the core count.
PROC_STAT_PATH = "/proc/stat"
CPU_USAGE_MIN_WINDOW = 10.0
CPU_USAGE_MAX_WINDOW = 900.0

# A lease "expires" from here on is a Unix timestamp, below it seconds left.
LEASE_TIMESTAMP_MIN = 1_000_000_000
# system/info encodes load averages as fixed point (load * 65536)
_LOAD_SCALE = 65536

# Radio modes that are NOT an access point (shared with the Wi-Fi switches).
_NON_AP_MODES = NON_AP_RADIO_MODES

# ubus RPC error codes
UBUS_STATUS_OK = 0
UBUS_STATUS_INVALID_COMMAND = 1
UBUS_STATUS_INVALID_ARGUMENT = 2
UBUS_STATUS_METHOD_NOT_FOUND = 3
UBUS_STATUS_NOT_FOUND = 4
UBUS_STATUS_NO_DATA = 5
UBUS_STATUS_PERMISSION_DENIED = 6
UBUS_STATUS_TIMEOUT = 7
UBUS_STATUS_NOT_SUPPORTED = 8
UBUS_STATUS_UNKNOWN_ERROR = 9
UBUS_STATUS_CONNECTION_FAILED = 10


# -----------------------------------------------------------------------------
# Typed service call for self-healing (Phase 7, package C2-A)
# -----------------------------------------------------------------------------
# The closed set the self-healing executor may restart. Mirrors
# heal_catalog.SERVICE_NAMES (a test keeps both equal); kept here so api.py
# does not import the heal_* modules.
HEAL_SERVICE_NAMES: Final = frozenset({"dnsmasq", "odhcpd"})
HEAL_SERVICE_ACTIONS: Final = frozenset({"restart"})
# Short, fixed budget for the one write call (no retry follows).
SERVICE_CALL_TIMEOUT_SECONDS: Final = 15


class ServiceCallOutcome(StrEnum):
    """What one typed service call did on the router."""

    # ubus status 0: procd accepted the restart.
    OK = "ok"
    # Refused before any effect (or never sent): nothing happened.
    REJECTED = "rejected"
    # The call may have arrived; the router state is unknown.
    INCONCLUSIVE = "inconclusive"


class ServiceCallCode(StrEnum):
    """Fixed reason code of a :class:`ServiceCallResult`."""

    OK = "ok"
    # rejected: never sent
    API_CLOSING = "api_closing"
    BUSY = "busy"
    AUTH_BACKOFF = "auth_backoff"
    LOGIN_FAILED = "login_failed"
    # rejected: refused by rpcd/ubus before dispatch
    INVALID_ARGUMENT = "invalid_argument"
    METHOD_NOT_FOUND = "method_not_found"
    NOT_FOUND = "not_found"
    PERMISSION_DENIED = "permission_denied"
    ACCESS_DENIED = "access_denied"
    HTTP_FORBIDDEN = "http_forbidden"
    # inconclusive: the call may have arrived
    TIMEOUT = "timeout"
    CONNECT_FAILED = "connect_failed"
    CONNECTION_LOST = "connection_lost"
    UBUS_TIMEOUT = "ubus_timeout"
    UNKNOWN_STATUS = "unknown_status"
    RPC_ERROR = "rpc_error"
    HTTP_ERROR = "http_error"
    MALFORMED_RESPONSE = "malformed_response"
    UNEXPECTED_ERROR = "unexpected_error"


@dataclass(frozen=True, slots=True)
class ServiceCallResult:
    """Result of :meth:`OpenWrtAPI.restart_service_typed`.

    Carries no address, token or router text, only fixed values.
    """

    outcome: ServiceCallOutcome
    code: ServiceCallCode
    service: str
    action: str
    ubus_status: int | None = None

    @property
    def succeeded(self) -> bool:
        """True only for ubus status 0."""
        return self.outcome is ServiceCallOutcome.OK


# ubus status -> code for a refusal before any effect (plan C2, section 1).
_SERVICE_CALL_REJECTED_STATUS: Final = {
    UBUS_STATUS_INVALID_ARGUMENT: ServiceCallCode.INVALID_ARGUMENT,
    UBUS_STATUS_METHOD_NOT_FOUND: ServiceCallCode.METHOD_NOT_FOUND,
    UBUS_STATUS_NOT_FOUND: ServiceCallCode.NOT_FOUND,
    UBUS_STATUS_PERMISSION_DENIED: ServiceCallCode.PERMISSION_DENIED,
}
# rpcd: session invalid or object/method not in the session's ACL. rpcd
# checks this before dispatching to ubus, so nothing ran.
_RPC_ACCESS_DENIED = -32002


def _validate_heal_service_call(name: object, action: object) -> None:
    """Raise ValueError unless name/action are exact members of the closed set.

    ``type(x) is str`` rejects str subclasses (which may override ``__eq__``
    or ``__hash__``). The message never echoes the value.
    """
    if type(name) is not str or name not in HEAL_SERVICE_NAMES:
        raise ValueError("service name is not in the self-healing set")
    if type(action) is not str or action not in HEAL_SERVICE_ACTIONS:
        raise ValueError("service action is not in the self-healing set")


# -----------------------------------------------------------------------------
# subprocess lifecycle helper — F4 (v1.18.0)
# -----------------------------------------------------------------------------
# Returncode sentinels used by ``_safe_subprocess_exec``.  Real OS returncodes
# are non-negative; the negatives below signal cleanup states to the caller
# without forcing a None / Optional dance through every call site.
SUBPROCESS_RC_TIMEOUT = -1  # process killed because wait_for() timed out
SUBPROCESS_RC_FAILED_TO_SPAWN = -2  # spawn raised before a Process existed
SUBPROCESS_RC_CANCELLED = -3  # caller's task was cancelled mid-flight

# SSH connect timeout (seconds) — parity with the old ``-o ConnectTimeout=8``.
SSH_CONNECT_TIMEOUT = 8.0
REBOOT_SSH_TIMEOUT = 15.0  # dispatch of the detached reboot command
# "Check for updates": index download + list on slow flash/uplinks.
UPDATE_CHECK_SSH_TIMEOUT = 180.0

# Package update check, run over SSH on button press only (never from a poll:
# it downloads the feed indexes and writes them to the router). The rpcd ACL
# allows file/exec only for /etc/init.d/rpcd, so ubus cannot run apk/opkg.
# apk (OpenWrt >= 25) is preferred; `apk version -l '<'` covers apk builds
# whose `apk list` lacks -u. Markers (@@...) carry the exit codes.
_UPDATE_CHECK_SCRIPT = (
    "if command -v apk >/dev/null 2>&1; then "
    "echo '@@pm=apk'; "
    'apk update >/dev/null 2>&1; echo "@@update_rc=$?"; '
    "apk list -u 2>/dev/null || apk version -l '<' 2>/dev/null; "
    'echo "@@list_rc=$?"; '
    "elif command -v opkg >/dev/null 2>&1; then "
    "echo '@@pm=opkg'; "
    'opkg update >/dev/null 2>&1; echo "@@update_rc=$?"; '
    "opkg list-upgradable 2>/dev/null; "
    'echo "@@list_rc=$?"; '
    "else echo '@@pm=none'; fi"
)


async def _safe_subprocess_exec(
    cmd: list[str],
    *,
    env: dict[str, str] | None = None,
    timeout: float,
    binary: bool = False,
) -> tuple[int, bytes | str, bytes]:
    """Run a subprocess that NEVER leaks a process or FD on any exit path.

    As of v1.22.0 the SSH fallback runs in-process via asyncssh, so this helper
    has no production callers; it is retained (with its regression-tested
    lifecycle semantics) for any future subprocess need.

    This is the single entry-point all subprocess.exec calls in this module
    should funnel through.  It guarantees on every termination — success,
    timeout, generic exception, ``CancelledError`` (HA shutdown) — that:

    1. ``proc.kill()`` is invoked if the child is still alive,
    2. ``proc.wait()`` is awaited (no zombies left for procd / kernel reaper),
    3. stdout / stderr pipes are closed (FDs released),

    even when the caller's task is cancelled.

    Args:
        cmd: Argv list, e.g. ``["ping", "-c", "1", host]``.
        env: Optional environment overrides (e.g. ``SSHPASS``); ``None`` inherits.
        timeout: Hard timeout in seconds for ``communicate()``.
        binary: When True, stdout is returned as raw ``bytes``; when False (default)
            it is UTF-8-decoded with ``errors="replace"``.  ``brforward`` etc. need
            ``binary=True`` because the byte stream contains NUL bytes.

    Returns:
        ``(rc, stdout, stderr)`` where:
          - ``rc == 0`` → success
          - ``rc == SUBPROCESS_RC_TIMEOUT`` (-1) → killed due to timeout
          - ``rc == SUBPROCESS_RC_FAILED_TO_SPAWN`` (-2) → spawn itself raised
          - ``rc == SUBPROCESS_RC_CANCELLED`` (-3) → re-raised after cleanup
          - any other non-negative int → child exited with that returncode
        ``stdout`` is ``bytes`` if ``binary`` else ``str``.

    Never raises ``asyncio.TimeoutError`` to the caller — the timeout is the
    only normal control-flow path that escapes the wait.  ``CancelledError``
    IS re-raised after cleanup so HA's shutdown sequence works correctly.
    """
    proc: asyncio.subprocess.Process | None = None
    try:
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )
        except (OSError, ValueError) as err:
            # OSError covers ENOENT (binary missing), permission, fork failure.
            # ValueError covers malformed argv.  Both leave us with no child.
            _LOGGER.debug("subprocess spawn failed: %s (cmd[0]=%s)", err, cmd[0])
            return (
                SUBPROCESS_RC_FAILED_TO_SPAWN,
                b"" if binary else "",
                str(err).encode(),
            )

        try:
            stdout_b, stderr_b = await asyncio.wait_for(
                proc.communicate(), timeout=timeout
            )
        except TimeoutError:
            return (SUBPROCESS_RC_TIMEOUT, b"" if binary else "", b"timeout")

        rc = proc.returncode if proc.returncode is not None else 0
        stdout: bytes | str = stdout_b if binary else stdout_b.decode(errors="replace")
        return rc, stdout, stderr_b
    finally:
        if proc is not None and proc.returncode is None:
            # Child still alive — escalate terminate → wait → kill → final wait.
            #
            # All `await proc.wait()` calls are wrapped in asyncio.shield so a
            # caller cancel CANNOT interrupt the reap and leave a zombie/FD
            # leak behind.  If a cancel arrives anyway (CancelledError bubbles
            # out of the shielded await once its inner coro completes), we
            # still continue escalation through SIGKILL + final wait, then
            # re-raise CancelledError at the end so the caller sees a clean
            # cancel — but with no leaked process.
            cleanup_cancelled = False

            # SIGTERM (synchronous, no cancel point)
            try:
                proc.terminate()
            except ProcessLookupError:
                pass  # already exited between the check and the call
            except Exception:
                _LOGGER.debug("subprocess terminate raised", exc_info=True)

            # Shielded wait for graceful exit
            try:
                await asyncio.shield(asyncio.wait_for(proc.wait(), timeout=2.0))
            except asyncio.CancelledError:
                cleanup_cancelled = True
            except TimeoutError:
                pass  # still alive — escalate to SIGKILL
            except Exception:
                _LOGGER.debug("subprocess wait after terminate raised", exc_info=True)

            # If still alive after the graceful wait, SIGKILL + final reap.
            # Note: a pending cancel does NOT cause us to skip this — we must
            # not leave a child process behind.
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
                except Exception:
                    _LOGGER.debug("subprocess kill raised", exc_info=True)
                try:
                    await asyncio.shield(asyncio.wait_for(proc.wait(), timeout=2.0))
                except asyncio.CancelledError:
                    cleanup_cancelled = True
                except (TimeoutError, Exception):  # noqa: BLE001
                    _LOGGER.debug(
                        "subprocess refused to die after SIGKILL — "
                        "kernel will reap on parent exit"
                    )

            if cleanup_cancelled:
                # Re-raise the cancel that arrived during cleanup so the
                # caller's cancellation semantics are preserved — but only
                # AFTER we've done our best to reap the child.
                raise asyncio.CancelledError()


class OpenWrtAuthError(Exception):
    """Raised when authentication with the router fails."""


class OpenWrtAuthBackoffError(OpenWrtAuthError):
    """Raised for a call blocked by the auth backoff, without any login.

    A subclass of OpenWrtAuthError so callers with an auth fallback keep
    working; the coordinator must not count it as a credential failure
    (it says nothing new about the credentials).
    """


class OpenWrtRpcdSetupError(OpenWrtAuthError):
    """Raised when rpcd is not properly configured on the router.

    This is a subclass of OpenWrtAuthError so existing callers that catch
    the broader exception still work.  config_flow catches this specifically
    to show a more helpful error message with setup instructions.
    """


class OpenWrtConnectionError(Exception):
    """Raised when the router cannot be reached."""


class OpenWrtCertificateError(OpenWrtConnectionError):
    """HTTPS with certificate check: the router's certificate was refused.

    Raised while connecting, so neither user name nor password was sent.
    """


class OpenWrtTimeoutError(Exception):
    """Raised when a request times out."""


class OpenWrtMethodNotFoundError(Exception):
    """Raised when a ubus method is not available on the router."""


class OpenWrtResponseError(Exception):
    """Raised when the router returns an unexpected response."""


class OpenWrtAddressInUseError(OpenWrtResponseError):
    """Another running VPN access has the address."""


class OpenWrtUpdateCheckError(Exception):
    """Raised when the package update check cannot produce a result."""


class OpenWrtUpdateCheckRunningError(OpenWrtUpdateCheckError):
    """Raised when an update check is requested while one is still running."""


# apk package tokens are "<name>-<version>"; OpenWrt apk versions end in
# "-r<release>" and names may contain "-<digit>" (libpcre2-8), so the version
# is anchored at the end. Second pattern: versions without a release suffix.
_APK_PKGVER_RE = (
    re.compile(r"^(?P<name>.+)-(?P<version>[^-]+-r\d+)$"),
    re.compile(r"^(?P<name>.+?)-(?P<version>\d.*)$"),
)
# `apk list -u`: "<name>-<new> <arch> {<origin>} (<license>) [upgradable from: <name>-<old>]"
_APK_LIST_RE = re.compile(r"^(?P<new>\S+)\s.*\[upgradable from: (?P<old>\S+)\]")
# `apk version -l '<'`: "<name>-<old>   < <new>"
_APK_VERSION_RE = re.compile(r"^(?P<old>\S+)\s+<\s+(?P<new>\S+)$")


# ubus object of the rpcd plugin router_files/ha_openwrt_pause.
INTERNET_PAUSE_OBJECT = "ha_openwrt_pause"


def _split_apk_pkgver(token: str) -> tuple[str, str] | None:
    """Split an apk "<name>-<version>" token, None when it has no version."""
    for pattern in _APK_PKGVER_RE:
        if match := pattern.match(token):
            return match.group("name"), match.group("version")
    return None


def parse_apk_upgradable(text: str) -> list[dict[str, str]]:
    """Parse `apk list -u` or `apk version -l '<'` output.

    Returns:
        One ``{"name", "current", "available"}`` dict per upgradable package;
        headers, warnings and non-upgradable lines are skipped.
    """
    packages: list[dict[str, str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if match := _APK_LIST_RE.match(line):
            new = _split_apk_pkgver(match.group("new"))
            old = _split_apk_pkgver(match.group("old"))
            if new is None or old is None:
                continue
            packages.append({"name": old[0], "current": old[1], "available": new[1]})
        elif match := _APK_VERSION_RE.match(line):
            old = _split_apk_pkgver(match.group("old"))
            if old is None:
                continue
            packages.append(
                {"name": old[0], "current": old[1], "available": match.group("new")}
            )
    return packages


def parse_opkg_upgradable(text: str) -> list[dict[str, str]]:
    """Parse `opkg list-upgradable` output ("<name> - <current> - <available>").

    Returns:
        One ``{"name", "current", "available"}`` dict per upgradable package;
        "Collected errors" and other non-package lines are skipped.
    """
    packages: list[dict[str, str]] = []
    for raw in text.splitlines():
        parts = [part.strip() for part in raw.strip().split(" - ")]
        if len(parts) != 3 or not all(parts) or " " in parts[0]:
            continue
        packages.append({"name": parts[0], "current": parts[1], "available": parts[2]})
    return packages


# What wget writes to the error file of ddns-scripts after a success:
# "2026-01-01 10:00:00 URL:https://… [2/2] -> "/var/run/ddns/x.dat" [1]".
# The address carries the account's token: never log or keep this text.
_WGET_DONE_RE = re.compile(r"^\S+ \S+ URL:.* -> \".*\"(?: \[\d+\])?$")
_DDNS_UNITS = {"seconds": 1, "minutes": 60, "hours": 3600, "days": 86400}


def _ddns_failed(text: Any) -> bool:
    """Whether the error file of a DDNS entry holds an error."""
    lines = text.splitlines() if isinstance(text, str) else []
    return any(line.strip() and not _WGET_DONE_RE.match(line.strip()) for line in lines)


def _ddns_force_seconds(section: Mapping[str, Any]) -> int:
    """``force_interval`` in seconds (ddns-scripts: 72 hours by default)."""
    value = str(section.get("force_interval") or "72")
    unit = _DDNS_UNITS.get(str(section.get("force_unit") or "hours"), 3600)
    return int(value) * unit if value.isascii() and value.isdigit() else 72 * 3600


def _parse_uci_config(raw: str) -> dict[str, dict[str, Any]]:
    """Parse an OpenWrt UCI config file into a dict of sections.

    Only returns sections of type 'service' (the interesting ones for DDNS).
    Each key is the section name; the value is a dict of option → value.

    UCI format example::

        config service 'duckdns'
            option enabled '1'
            option service_name 'duckdns.org'
            option lookup_host 'myhome.duckdns.org'
    """
    sections: dict[str, dict[str, Any]] = {}
    current_name: str | None = None
    current_type: str | None = None
    current_data: dict[str, Any] = {}

    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue

        # config <type> '<name>'  OR  config <type>
        m = re.match(r"^config\s+(\S+)(?:\s+'([^']*)')?", line)
        if m:
            # Save previous section
            if current_name and current_type == "service":
                sections[current_name] = current_data
            current_type = m.group(1)
            current_name = m.group(2) or current_type
            current_data = {".type": current_type}
            continue

        # option <key> '<value>'
        m = re.match(r"^option\s+(\S+)\s+'([^']*)'", line)
        if m and current_name:
            current_data[m.group(1)] = m.group(2)
            continue

        # list <key> '<value>'  (multi-value, rare in ddns)
        m = re.match(r"^list\s+(\S+)\s+'([^']*)'", line)
        if m and current_name:
            key = m.group(1)
            current_data.setdefault(key, [])
            if isinstance(current_data[key], list):
                current_data[key].append(m.group(2))

    # Flush last section
    if current_name and current_type == "service":
        sections[current_name] = current_data

    return sections


# One line of `uci show <config>`: "<config>.<section>=<type>" or
# "<config>.<section>.<option>=<value>". uci prints anonymous sections in its
# extended syntax, "@<type>[<index>]" (e.g. @wifi-iface[0]).
_UCI_SHOW_LINE_RE = re.compile(
    r"^(?P<config>\w+)\.(?P<section>@[\w-]+\[-?\d+\]|[\w-]+)"
    r"(?:\.(?P<option>\w+))?=(?P<value>.*)$"
)


def _uci_show_value(raw: str) -> str | list[str]:
    """Unquote one value as printed by `uci show`.

    uci wraps values in single quotes and writes a ' inside a value as '\\''
    (close, escaped quote, reopen), i.e. POSIX shell quoting, which shlex
    undoes. A list option prints one quoted word per item and is returned as
    a list.
    """
    try:
        words = shlex.split(raw)
    except ValueError:
        # Unbalanced quote, e.g. a value continued on the next line
        return raw.strip("'")
    if not words:
        return ""
    return words[0] if len(words) == 1 else words


def _uci_flag(config: dict[str, Any], key: str) -> bool | None:
    """A UCI boolean option, None when the config does not carry it."""
    return _uci_bool(config[key]) if config.get(key) not in (None, "") else None


def _has_static_ft_keys(config: dict[str, Any]) -> bool:
    """True when the access point carries hand-made 802.11r key holder lists.

    Only the fact: the entries hold a shared key and are never returned.
    """
    if config.get("r0kh") or config.get("r1kh"):
        return True
    extra = config.get("hostapd_options")
    lines = extra if isinstance(extra, list) else [extra]
    return any(
        isinstance(line, str) and line.strip().startswith(("r0kh=", "r1kh="))
        for line in lines
    )


def _roaming_settings(config: dict[str, Any]) -> dict[str, Any]:
    """802.11r/k/v of one access point from its Wi-Fi config (all off by default).

    802.11v is ``bss_transition`` alone: OpenWrt does not know ``ieee80211v``,
    a config that carries only that one sends no roaming hint (``v_legacy``).

    The other keys are what has to fit between the routers of one network
    (:mod:`roaming_check`), from the same answer: ``encryption`` (the UCI
    word, never a key), ``ft_over_ds`` and ``ft_local``
    (``ft_psk_generate_local``; None: OpenWrt's default), ``mfp``
    (``ieee80211w``), ``deadline`` (``reassociation_deadline``),
    ``eapol_retries_off`` (``wpa_disable_eapol_key_retries``) and
    ``static_keys`` (hand-made key holder lists exist; their content is
    never read out).
    """
    return {
        "r": _uci_bool(config.get("ieee80211r")),
        "k": _uci_bool(config.get("ieee80211k")),
        "v": _uci_bool(config.get("bss_transition")),
        "domain": str(config.get("mobility_domain") or "").lower(),
        "v_legacy": _uci_bool(config.get("ieee80211v")),
        "encryption": str(config.get("encryption") or "").strip().lower(),
        "ft_over_ds": _uci_flag(config, "ft_over_ds"),
        "ft_local": _uci_flag(config, "ft_psk_generate_local"),
        "mfp": str(config.get("ieee80211w") or "").strip(),
        "deadline": str(config.get("reassociation_deadline") or "").strip(),
        "eapol_retries_off": _uci_bool(config.get("wpa_disable_eapol_key_retries")),
        "static_keys": _has_static_ft_keys(config),
    }


def _upnpd_main(upnpd: dict[str, Any]) -> dict[str, Any]:
    """The main section of the ``upnpd`` configuration, {} without one."""
    return next(
        (
            s
            for s in upnpd.values()
            if isinstance(s, dict) and s.get(".type") == "upnpd"
        ),
        {},
    )


def _parse_uci_show(text: str, config: str) -> dict[str, dict[str, Any]]:
    """Parse `uci show <config>` output into the shape of ubus ``uci get``.

    Returns ``{section: {".type": type, ".index": n, option: value}}``.
    Anonymous sections keep uci's extended name (``@wifi-iface[0]``) as key;
    `uci set` accepts that name as well. ``.index`` is the position of the
    section in the output. Lines of other configs and other output are skipped.
    """
    sections: dict[str, dict[str, Any]] = {}
    for line in text.splitlines():
        match = _UCI_SHOW_LINE_RE.match(line)
        if match is None or match.group("config") != config:
            continue
        section = sections.setdefault(match.group("section"), {".index": len(sections)})
        value = _uci_show_value(match.group("value"))
        option = match.group("option")
        if option is None:
            section[".type"] = value
        else:
            section[option] = value
    return sections


# Spellings uci accepts for a true boolean option (e.g. disabled '1').
_UCI_TRUE = frozenset({"1", "yes", "on", "true", "enabled"})


def _uci_bool(value: Any) -> bool:
    """Return a UCI boolean option ("1", "yes", "on", "true", "enabled")."""
    if isinstance(value, bool):
        return value
    return isinstance(value, str | int) and str(value).strip().lower() in _UCI_TRUE


# How many interfaces the setup check asks at most for their Wi-Fi devices.
_HOSTAPD_CHECKS = 6


def _wifi_state(network_off: Any, radio_off: Any) -> dict[str, Any]:
    """The state fields of a network from both UCI ``disabled`` options.

    A network on a radio that is switched off does not transmit, whatever its
    own option says. Then the two facts are kept apart, see RADIO_KEY_RADIO_OFF.
    """
    network_on = not _uci_bool(network_off)
    if not _uci_bool(radio_off):
        return {RADIO_KEY_ENABLED: network_on}
    return {
        RADIO_KEY_ENABLED: False,
        RADIO_KEY_RADIO_OFF: True,
        RADIO_KEY_NETWORK_ENABLED: network_on,
    }


# How a refused call reads after _call: rpcd's "Access denied", ubus
# PERMISSION_DENIED, "... method not permitted" after the re-login retry and
# "rpcd ACL blocks ... (cached this session)" from the ACL cache.
_PERMISSION_DENIED_WORDS = (
    "access denied",
    "permission",
    "not permitted",
    "acl blocks",
)


def _is_permission_denied(err: Exception) -> bool:
    """Return True when the router refused a call for lack of rights."""
    if isinstance(err, OpenWrtAuthError):
        return True
    text = str(err).lower()
    return any(word in text for word in _PERMISSION_DENIED_WORDS)


def _channel_number(value: Any) -> int | None:
    """Return a Wi-Fi channel as int; None for "auto", 0, empty or missing.

    UCI and netifd's ``network.wireless status`` report the channel as a
    string ("36"), iwinfo as int; consumers (channel plan, panel) expect int.
    Channel 0 is hostapd's automatic channel selection.
    """
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip()
    if not (text.isascii() and text.isdigit()):
        return None
    channel = int(text)
    return channel if channel > 0 else None


# Virtual netdevs netifd may still report as "ethernet" (no DEVTYPE in sysfs).
_NOT_A_JACK_PREFIXES: Final = (
    "tap",
    "veth",
    "ifb",
    "dummy",
    "docker",
    "gretap",
    "teql",
    "bond",
)


def _is_jack(
    name: str, devtype: Any, conduits: set[str], devtypes_known: bool
) -> bool | None:
    """Return whether a network.device entry is a socket on the device.

    netifd reports ``devtype`` "dsa" for DSA switch ports and "ethernet" for
    plain ethernet interfaces; Wi-Fi interfaces, WireGuard and other tunnels
    come without one. The DSA conduit (CPU port, e.g. "eth0" behind lan1-3)
    is ethernet too but has no socket of its own. None when the reply has no
    devtype at all (older netifd): the panel then decides by name.
    """
    if not devtypes_known:
        return None
    if devtype == "dsa":
        return True
    return (
        devtype == "ethernet"
        and name not in conduits
        and not name.startswith(_NOT_A_JACK_PREFIXES)
    )


def _parse_port_speed(raw: Any) -> tuple[int | None, str | None]:
    """Parse OpenWrt port speed string into (Mbps, duplex).

    OpenWrt network.device/status returns speed as a string like "100F",
    "1000H", "2500F" (number + F/H for Full/Half duplex) or sometimes as
    an integer (-1 for no link).

    Returns:
        (speed_mbps, duplex) where speed_mbps is None for unknown/no-link,
        and duplex is "full", "half", or None.
    """
    if raw is None:
        return None, None
    if isinstance(raw, str) and raw:
        duplex_char = raw[-1].upper()
        duplex = (
            "full" if duplex_char == "F" else ("half" if duplex_char == "H" else None)
        )
        num_part = raw.rstrip("FfHh")
        try:
            mbps = int(num_part)
            return (mbps if mbps > 0 else None), duplex
        except ValueError:
            return None, None
    try:
        mbps = int(raw)
        return (mbps if mbps > 0 else None), None
    except (TypeError, ValueError):
        return None, None


def _lldp_first(value: Any) -> Any:
    """Return the first element if ``value`` is a list, else ``value`` itself.

    lldpd's ``-f json`` emits single children as objects and multiple children
    as arrays; ``-f json0`` always emits arrays. This collapses both shapes so
    the parser is agnostic to lldpd's version-dependent list wrapping.
    """
    if isinstance(value, list):
        return value[0] if value else None
    return value


def _lldp_named_items(node: Any) -> list[tuple[str, Any]]:
    """Yield (name, value) pairs from an lldpd container that may be a dict or list.

    ``-f json`` gives ``{"eth0": {...}}``; ``-f json0`` gives ``[{"eth0": {...}}]``.
    Both normalise to ``[("eth0", {...})]``.
    """
    items: list[tuple[str, Any]] = []
    if isinstance(node, dict):
        items.extend(node.items())
    elif isinstance(node, list):
        for element in node:
            if isinstance(element, dict):
                items.extend(element.items())
    return items


# Chassis object keys that mark a "direct" (un-named) chassis rather than a
# SysName wrapper. If any of these appears as a top-level chassis key, the
# chassis has no SysName and must not be iterated as name→value pairs.
_LLDP_CHASSIS_DATA_KEYS = {"id", "descr", "mgmt-ip", "mgmt-iface", "capability"}


# Error/drop counters of ``network.device status`` kept per port.
_PORT_ERROR_COUNTERS = (
    "rx_errors",
    "tx_errors",
    "rx_dropped",
    "tx_dropped",
    "collisions",
    "rx_crc_errors",
)


def _counter(value: Any) -> int | None:
    """A non-negative integer counter/PID from a router reply, else None."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _parse_lldpcli_json(raw: str) -> list[dict[str, Any]]:
    """Parse ``lldpcli -f json show neighbors`` output into neighbor dicts.

    Robust against both the ``json`` and ``json0`` shapes, missing management
    IP, chassis without a SysName, and invalid JSON (returns ``[]``, never
    raises). Each returned neighbor uses the ``LLDP_KEY_*`` field names:
    local_interface, chassis_id, chassis_name, chassis_descr (1.56.0),
    management_ip, port_id, port_descr, capabilities.
    """
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        _LOGGER.debug("LLDP: invalid JSON from lldpcli (%d bytes)", len(raw or ""))
        return []
    if not isinstance(data, dict):
        return []

    lldp = _lldp_first(data.get("lldp")) or {}
    if not isinstance(lldp, dict):
        return []

    neighbors: list[dict[str, Any]] = []
    for ifname, ifdata in _lldp_named_items(lldp.get("interface")):
        ifdata = _lldp_first(ifdata)
        if not isinstance(ifdata, dict):
            continue

        # --- chassis: may be {SysName: {...}} or a direct {id,...} object ---
        chassis_node = _lldp_first(ifdata.get("chassis")) or {}
        chassis_name: str | None = None
        chassis_obj: dict[str, Any] = {}
        if isinstance(chassis_node, dict):
            if _LLDP_CHASSIS_DATA_KEYS & set(chassis_node.keys()):
                chassis_obj = chassis_node  # un-named chassis
            else:
                named = _lldp_named_items(chassis_node)
                if named:
                    chassis_name, first = named[0]
                    chassis_obj = _lldp_first(first) or {}

        chassis_id = ""
        cid = _lldp_first(chassis_obj.get("id"))
        if isinstance(cid, dict):
            chassis_id = str(cid.get("value") or "")

        descr = _lldp_first(chassis_obj.get("descr"))
        if isinstance(descr, dict):
            descr = descr.get("value")
        chassis_descr = str(descr) if isinstance(descr, str) else ""

        mgmt_ip: str | None = None
        mgmt = chassis_obj.get("mgmt-ip")
        mgmt_val = _lldp_first(mgmt)
        if isinstance(mgmt_val, dict):
            mgmt_val = mgmt_val.get("value")
        if mgmt_val:
            mgmt_ip = str(mgmt_val)

        capabilities: list[str] = []
        for cap in (
            chassis_obj.get("capability")
            if isinstance(chassis_obj.get("capability"), list)
            else [chassis_obj.get("capability")]
        ):
            if isinstance(cap, dict) and cap.get("enabled") and cap.get("type"):
                capabilities.append(str(cap["type"]))

        # --- port ---
        port_obj = _lldp_first(ifdata.get("port")) or {}
        port_id = ""
        port_descr = ""
        if isinstance(port_obj, dict):
            pid = _lldp_first(port_obj.get("id"))
            if isinstance(pid, dict):
                port_id = str(pid.get("value") or "")
            port_descr = str(port_obj.get("descr") or "")

        neighbors.append(
            {
                LLDP_KEY_LOCAL_INTERFACE: str(ifname),
                LLDP_KEY_CHASSIS_ID: chassis_id,
                LLDP_KEY_CHASSIS_NAME: chassis_name,
                LLDP_KEY_CHASSIS_DESCR: chassis_descr,
                LLDP_KEY_MGMT_IP: mgmt_ip,
                LLDP_KEY_PORT_ID: port_id,
                LLDP_KEY_PORT_DESCR: port_descr,
                LLDP_KEY_CAPABILITIES: capabilities,
            }
        )
    return neighbors


def _parse_ip_addr_output(output: str) -> list[dict[str, Any]]:
    """Parse combined 'ip -o addr show; ip link show' output into interface dicts."""
    up_ifaces: set[str] = set()
    for line in output.splitlines():
        if "state UP" in line or ",UP," in line:
            parts = line.split()
            if len(parts) >= 2:
                up_ifaces.add(parts[1].rstrip(":").split("@")[0])

    seen: dict[str, dict[str, Any]] = {}
    out: list[dict[str, Any]] = []
    for line in output.splitlines():
        if "inet " not in line:
            continue
        parts = line.split()
        if len(parts) < 4:
            continue
        iface = parts[1].rstrip(":").split("@")[0]
        ipv4_addr: str | None = None
        prefix_len: int | None = None
        for i, p in enumerate(parts):
            if p == "inet" and i + 1 < len(parts):
                addr_pfx = parts[i + 1]
                if "/" in addr_pfx:
                    ipv4_addr, pfx = addr_pfx.split("/", 1)
                    try:
                        prefix_len = int(pfx)
                    except ValueError:
                        pass
                break
        if iface in seen:
            if ipv4_addr:
                seen[iface].setdefault("ipv4_further", []).append(ipv4_addr)
            continue
        seen[iface] = {
            "interface": iface,
            "rx_bytes": 0,
            "tx_bytes": 0,
            "status": "up" if iface in up_ifaces else "down",
            "ipv4_addr": ipv4_addr,
            "prefix_len": prefix_len,
        }
        out.append(seen[iface])
    return out


# struct __fdb_entry from include/uapi/linux/if_bridge.h — the record format
# of /sys/class/net/<bridge>/brforward:
#   __u8 mac_addr[6]; __u8 port_no; __u8 is_local;
#   __u32 ageing_timer_value; __u8 port_hi; __u8 pad0; __u16 unused;
_FDB_ENTRY_FORMAT = "<6sBBIBBH"
_FDB_ENTRY_SIZE = struct.calcsize(_FDB_ENTRY_FORMAT)  # 16 bytes

# Physical port names (DSA/swconfig), optionally with a VLAN sub-interface
# suffix (lan1.10) that gets attributed to the physical port.
_PHYS_PORT_RE = re.compile(r"^(lan\d+|wan\d*|eth\d+)(\.\d+)?$")


def _iter_brforward(fdb_bytes: bytes) -> Iterator[tuple[bytes, int]]:
    """Yield ``(raw MAC, bridge port number)`` of the usable brforward records.

    Skips ``is_local`` records (the bridge's own port MACs), multicast,
    broadcast and all-zero MACs, and yields nothing when the buffer is not a
    whole number of 16-byte records. Shared by :func:`_parse_brforward` and
    :func:`_brforward_port_numbers`, so both apply the same filter.
    """
    if not fdb_bytes or len(fdb_bytes) % _FDB_ENTRY_SIZE != 0:
        return
    for offset in range(0, len(fdb_bytes), _FDB_ENTRY_SIZE):
        mac_raw, port_no, is_local, _ageing, port_hi, _pad, _unused = (
            struct.unpack_from(_FDB_ENTRY_FORMAT, fdb_bytes, offset)
        )
        if is_local or mac_raw[0] & 0x01 or not any(mac_raw):
            continue
        yield mac_raw, port_no | (port_hi << 8)


def _parse_brforward(fdb_bytes: bytes, port_no_map: dict[int, str]) -> dict[str, str]:
    """Parse the binary bridge forwarding table into {mac_lower: port_name}.

    Skipped entries (never guessed):
    - ``is_local`` set — the bridge's own port MACs, not connected devices
    - multicast/broadcast MACs (bit 0 of first octet) and all-zero MACs
    - port numbers missing from ``port_no_map`` or non-physical interfaces

    VLAN sub-interface members (``lan1.10``) are attributed to their
    physical port (``lan1``).

    Returns {} when the buffer is not a whole number of 16-byte records.
    """
    fdb: dict[str, str] = {}
    for mac_raw, number in _iter_brforward(fdb_bytes):
        iface = port_no_map.get(number)
        if not iface:
            continue
        match = _PHYS_PORT_RE.match(iface)
        if not match:
            continue
        mac = ":".join(f"{b:02x}" for b in mac_raw)
        fdb[mac] = match.group(1)
    return fdb


def _brforward_port_numbers(fdb_bytes: bytes) -> set[int]:
    """Bridge port numbers referenced by the usable brforward records."""
    return {number for _mac, number in _iter_brforward(fdb_bytes)}


# Interfaces probed for ``brport/port_no`` when ``file list /sys/class/net``
# is denied or empty (DSA switch ports and the common uplink names).
_FALLBACK_BRIDGE_PORT_NAMES = ("lan1", "lan2", "lan3", "lan4", "wan", "eth0", "eth1")


def _sysfs_net_names(listing: dict[str, Any]) -> list[str]:
    """Interface names from a ``file list /sys/class/net`` reply.

    rpcd returns every interface as a ``symlink`` entry named after the
    interface and (2025.12.03 and 2026.10.04 verified) a second ``directory``
    entry named after the link TARGET, ``../../devices/.../net/lan1``. Only a
    plain name is an interface; a target path must never be probed as one —
    doing so built a port map keyed by those paths and emptied the port
    mapping on every router (1.38.3 – 1.38.7). The entry type is ignored on
    purpose: older rpcd reports the links as ``directory``.
    """
    names: list[str] = []
    for entry in listing.get("entries") or []:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if (
            isinstance(name, str)
            and name
            and "/" not in name
            and name not in (".", "..")
            and name not in names
        ):
            names.append(name)
    return names


def _valid_netdev_name(value: Any) -> bool:
    """True for a kernel netdev name (1-15 of ``[A-Za-z0-9._@-]``, no "..").

    The rule of the traffic module (``traffic_model.valid_device_name``),
    imported lazily as in ``OpenWrtAPI._traffic_names``.
    """
    from .traffic_model import valid_device_name

    return valid_device_name(value)


def wan_interface_tier(name: str, proto: str = "") -> int | None:
    """Rank a netifd interface as a WAN candidate; None means "not a WAN".

    0  named WAN: ``wan*``, ``wwan*``, ``pppoe-wan`` (``wan6``, ``wanb``,
       ``wwan0`` included).
    1  upstream-only protocol on any name: PPPoE/PPPoA, the cellular
       protocols (``WAN_PROTOS``).
    2  cellular name without an upstream protocol: ``lte*``, ``modem*``,
       ``umts*``, ``3g``, ``4g``, ``5g`` — e.g. a bridged modem on ``dhcp``.
       Considered only when no tier-0/1 interface exists: the OpenWrt wiki's
       static ``modem`` alias for the modem's web UI sits on the WAN port,
       is always up and must never outrank the real WAN (see
       :meth:`OpenWrtAPI.get_wan_status`).

    ``proto none`` is never a WAN (no L3 protocol, cannot be an uplink), a
    dumb AP's ``lan``/``guest`` run ``static``, ``dhcp`` or ``none``. The
    default route is deliberately not a criterion, an AP has one via ``lan``.
    """
    iface = (name or "").strip().lower()
    protocol = (proto or "").strip().lower()
    if not iface or protocol == "none":
        return None
    if iface == "pppoe-wan" or iface.startswith(("wan", "wwan")):
        return 0
    if protocol in WAN_PROTOS:
        return 1
    if iface in WAN_INTERFACE_NAMES or iface.startswith(WAN_INTERFACE_PREFIXES):
        return 2
    return None


def is_wan_interface(name: str, proto: str = "") -> bool:
    """True when a netifd interface is an upstream (WAN) link, see
    :func:`wan_interface_tier`."""
    return wan_interface_tier(name, proto) is not None


# One "processor\t: N" line per logical CPU on every architecture OpenWrt runs
# on (aarch64 has no "model name" line). Lower-case and numeric on purpose:
# older 32-bit ARM kernels add a "Processor\t: ARMv7 ..." model line.
_CPUINFO_PROCESSOR_RE = re.compile(r"^processor\s*:\s*\d+\s*$", re.MULTILINE)


def _parse_cpuinfo_cores(raw: str) -> int:
    """Count the logical CPUs listed in /proc/cpuinfo text (0 = none found)."""
    return len(_CPUINFO_PROCESSOR_RE.findall(raw or ""))


def _parse_proc_stat(raw: str) -> tuple[int, int] | None:
    """Return (busy, total) ticks of all cores from /proc/stat text, or None.

    Idle and iowait count as idle. The guest columns (9th and 10th) are left
    out: the kernel already counts them in user and nice.
    """
    fields = (raw or "").partition("\n")[0].split()
    if len(fields) < 5 or fields[0] != "cpu":
        return None
    try:
        ticks = [int(value) for value in fields[1:9]]
    except ValueError:
        return None
    total = sum(ticks)
    return total - sum(ticks[3:5]), total


def _parse_proc_net_arp(raw: str) -> dict[str, str]:
    """Parse /proc/net/arp text into {mac_lower: ipv4}.

    Only complete entries (flags & 0x2) with a valid IPv4 address are kept.
    Duplicate MACs resolve deterministically: br-lan device rows win, then
    the numerically smallest IP.
    """
    candidates: dict[str, tuple[int, tuple[int, ...], str]] = {}
    for line in (raw or "").splitlines()[1:]:  # skip header
        parts = line.split()
        if len(parts) < 6:
            continue
        ip, _hw_type, flags, mac, _mask, device = parts[:6]
        try:
            if not (int(flags, 16) & 0x2):  # incomplete/stale entry
                continue
        except ValueError:
            continue
        mac = mac.lower()
        if mac == "00:00:00:00:00:00":
            continue
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if addr.version != 4:
            continue
        rank = (
            0 if device == "br-lan" else 1,
            tuple(int(octet) for octet in ip.split(".")),
            ip,
        )
        prev = candidates.get(mac)
        if prev is None or rank < prev:
            candidates[mac] = rank
    return {mac: rank[2] for mac, rank in candidates.items()}


def _count_conntrack_lines(raw: str) -> tuple[int, bool]:
    """(entries, complete) of a ``/proc/net/nf_conntrack`` read, bounded.

    At most CONNTRACK_TABLE_MAX_BYTES are looked at and at most
    CONNTRACK_TABLE_MAX_LINES entries counted. Not complete: a cap reached, a
    reply so close to rpcd's procfs read size that another line might not
    have fitted (CONNTRACK_READ_TRUNCATION_BYTES, see const.py) or a cut last
    line; the count is then only a lower bound.
    """
    complete = (
        len(raw) < CONNTRACK_READ_TRUNCATION_BYTES
        and len(raw.encode("utf-8", "replace")) < CONNTRACK_READ_TRUNCATION_BYTES
        and raw.endswith("\n")
    )
    if len(raw) > CONNTRACK_TABLE_MAX_BYTES:
        raw = raw[:CONNTRACK_TABLE_MAX_BYTES]
        complete = False
    count = 0
    start = 0
    while start < len(raw):
        end = raw.find("\n", start)
        if end < 0:
            end = len(raw)
        if raw[start:end].strip():
            if count >= CONNTRACK_TABLE_MAX_LINES:
                return count, False
            count += 1
        start = end + 1
    return count, complete


def _arp_read_truncated(raw: str) -> bool:
    """Return True if an rpcd ``file read`` of /proc/net/arp looks cut off.

    rpcd returns at most 4 KiB of a procfs file; a reply near that size or
    one whose last line is incomplete has lost entries.
    """
    if not raw:
        return False
    return len(raw.encode()) >= ARP_READ_TRUNCATION_BYTES or not raw.endswith("\n")


def _parse_host_hints(hints: Any) -> dict[str, str]:
    """Parse ``luci-rpc getHostHints`` into {mac_lower: ipv4}.

    Shape: ``{MAC: {"ipaddrs": [...], "ip6addrs": [...], "name": ...}}``;
    older LuCI used ``"ipv4": str``. Several IPv4 addresses resolve to the
    numerically smallest one, like :func:`_parse_proc_net_arp`.
    """
    out: dict[str, str] = {}
    if not isinstance(hints, dict):
        return out
    for mac, info in hints.items():
        if not isinstance(mac, str) or not isinstance(info, dict):
            continue
        raw_ips = info.get("ipaddrs")
        if not isinstance(raw_ips, list):
            raw_ips = [info.get("ipv4")]
        addrs: list[ipaddress.IPv4Address] = []
        for ip in raw_ips:
            if not isinstance(ip, str):
                continue
            try:
                addr = ipaddress.ip_address(ip)
            except ValueError:
                continue
            if addr.version == 4:
                addrs.append(addr)
        mac = mac.lower()
        if addrs and mac != "00:00:00:00:00:00":
            out[mac] = str(min(addrs))
    return out


def _as_byte_counter(value: Any) -> int | None:
    """Return a non-negative int from a counter value (int or digit string)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, str):
        text = value.strip()
        return int(text) if text.isdigit() else None
    return None


def _parse_df_posix(raw: str) -> list[tuple[str, int, int, int]]:
    """Parse ``df -Pk`` output into ``(mount, total_kib, used_kib, avail_kib)``.

    POSIX format (``-P``) keeps every filesystem on one line and prints KiB
    (``-k``) on BusyBox and GNU alike; BusyBox has no ``-B``. The header line
    is skipped, mount points with spaces are re-joined.
    """
    rows: list[tuple[str, int, int, int]] = []
    for line in (raw or "").splitlines()[1:]:
        parts = line.split()
        if len(parts) < 6:
            continue
        try:
            total_kib, used_kib, avail_kib = (
                int(parts[1]),
                int(parts[2]),
                int(parts[3]),
            )
        except ValueError:
            continue
        rows.append((" ".join(parts[5:]), total_kib, used_kib, avail_kib))
    return rows


def _fs_entry_from_kib(
    mount: str, total_kib: int, used_kib: int, avail_kib: int
) -> dict[str, Any]:
    """Build one disk/tmpfs mount entry (MB, one decimal) from KiB figures."""
    return {
        "mount": mount,
        "total_mb": round(total_kib / 1024, 1),
        "used_mb": round(used_kib / 1024, 1),
        "free_mb": round(avail_kib / 1024, 1),
        "usage_percent": round(used_kib / total_kib * 100, 1) if total_kib > 0 else 0.0,
    }


def _fs_row_from_system_info(
    mount: str, block: Any
) -> tuple[str, int, int, int] | None:
    """Turn a ``system info`` ``root``/``tmp`` block (KiB) into a df-style row."""
    if not isinstance(block, dict):
        return None
    total = block.get("total")
    used = block.get("used")
    avail = block.get("avail", block.get("free"))
    if not all(
        isinstance(v, int) and not isinstance(v, bool) for v in (total, used, avail)
    ):
        return None
    if total <= 0:
        return None
    return (mount, total, used, avail)


# ---------------------------------------------------------------------------
# Discovery probe (1.56.0, docs/plans/2026-12-01-discovery.md)
# ---------------------------------------------------------------------------

# One short budget per attempt: a discovered address that does not answer
# within it gets no card.
PROBE_TIMEOUT_S = 5.0
# Upper bound for the probe answer; rpcd's reply is a few hundred bytes.
_PROBE_MAX_BYTES = 8192
# HTTPS first (the more secure suggestion), then plain HTTP.
_PROBE_ATTEMPTS: tuple[tuple[str, int], ...] = (
    (PROTOCOL_HTTPS_INSECURE, 443),
    (PROTOCOL_HTTP, 80),
)


@dataclass(frozen=True)
class UbusProbeResult:
    """How a discovered device answered the anonymous ubus probe."""

    protocol: str
    port: int


def is_ubus_jsonrpc_reply(data: Any) -> bool:
    """True for a JSON-RPC 2.0 answer as rpcd/uhttpd-mod-ubus sends it.

    rpcd answers the anonymous ``session access`` call with a ``result``
    (the rights of the unauthenticated session) or, on a router whose ACL
    refuses it, with an ``error`` such as -32002 "Access denied". Both prove
    an OpenWrt ubus endpoint. An HTML page, a 404 or any other JSON does not.
    """
    if not isinstance(data, dict) or data.get("jsonrpc") != "2.0":
        return False
    if "result" in data:
        return True
    error = data.get("error")
    return isinstance(error, dict) and isinstance(error.get("code"), int)


async def _probe_ubus_once(
    session: aiohttp.ClientSession, host: str, protocol: str, port: int
) -> bool:
    """One anonymous POST to ``/ubus``; True when it answers as rpcd."""
    scheme = "http" if protocol == PROTOCOL_HTTP else "https"
    url = f"{scheme}://{host}:{port}/ubus"
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "call",
        # The anonymous session (all zeros): no login, no password, and rpcd
        # creates no session for it.
        "params": [DEFAULT_SESSION_ID, "session", "access", {}],
    }
    async with session.post(
        url,
        json=payload,
        timeout=aiohttp.ClientTimeout(total=PROBE_TIMEOUT_S),
        # No credentials travel with the probe, so the certificate of a
        # self-signed router is not checked here. The confirm step says so
        # before it asks for the password and offers the full form, where
        # the user picks the protocol (and with it the check).
        ssl=False if scheme == "https" else None,
        allow_redirects=False,
    ) as resp:
        if resp.status != 200:
            return False
        # read() returns what is buffered, not the whole body: collect
        # chunks up to the limit (a reply split across packets stays valid)
        raw = b""
        while len(raw) < _PROBE_MAX_BYTES:
            chunk = await resp.content.read(_PROBE_MAX_BYTES - len(raw))
            if not chunk:
                break
            raw += chunk
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return False
    return is_ubus_jsonrpc_reply(data)


async def async_probe_ubus(
    session: aiohttp.ClientSession, host: str
) -> UbusProbeResult | None:
    """Check without credentials whether ``host`` runs OpenWrt's ubus over HTTP.

    Used by discovery only: one anonymous ``session access`` call per
    attempt (HTTPS on 443, then HTTP on 80), nothing else. No login, no
    password, no rpcd session is created.

    Returns:
        The protocol and port that answered, or None when neither answered
        as rpcd (no OpenWrt, or ubus not reachable over HTTP).

    Raises:
        OpenWrtTimeoutError: No attempt answered as rpcd and at least one
            ran into the time limit (the device may be busy or filtered).
    """
    timed_out = False
    for protocol, port in _PROBE_ATTEMPTS:
        try:
            if await _probe_ubus_once(session, host, protocol, port):
                return UbusProbeResult(protocol, port)
        except TimeoutError:
            timed_out = True
        except aiohttp.ClientError as err:
            _LOGGER.debug("ubus probe %s:%s: %s", host, port, type(err).__name__)
    if timed_out:
        raise OpenWrtTimeoutError(f"ubus probe of {host} timed out")
    return None


# What the setup guide can say about a typed address.
ADDRESS_OPENWRT = "openwrt"  # answers as rpcd: ready for the login
ADDRESS_NO_UBUS = "no_ubus"  # OpenWrt web page, but no ubus over HTTP
ADDRESS_OTHER_DEVICE = "other_device"  # some other web page
ADDRESS_CLOSED = "closed"  # a device is there, but no usable web service
ADDRESS_NO_ANSWER = "no_answer"
ADDRESS_NAME_UNKNOWN = "name_unknown"


@dataclass(frozen=True)
class AddressCheck:
    """What answers at an address; protocol and port only for OpenWrt."""

    state: str
    protocol: str | None = None
    port: int | None = None


async def _is_openwrt_page(
    session: aiohttp.ClientSession, host: str, protocol: str, port: int
) -> bool:
    """True when the start page is OpenWrt's (it leads to LuCI)."""
    scheme = "http" if protocol == PROTOCOL_HTTP else "https"
    try:
        async with session.get(
            f"{scheme}://{host}:{port}/",
            timeout=aiohttp.ClientTimeout(total=PROBE_TIMEOUT_S),
            ssl=False if scheme == "https" else None,  # no credentials travel
            allow_redirects=False,
        ) as resp:
            page = await resp.content.read(_PROBE_MAX_BYTES)
            location = resp.headers.get("Location", "")
    except (TimeoutError, aiohttp.ClientError):
        return False
    text = (location + page.decode("utf-8", "replace")).lower()
    return "/luci" in text or "openwrt" in text


async def async_check_address(
    session: aiohttp.ClientSession, host: str
) -> AddressCheck:
    """Find out, without credentials, what answers at ``host``.

    The setup guide's version of :func:`async_probe_ubus`: the same
    anonymous attempts, but a failure is told apart so the guide can say
    what to do. Never raises for an address that does not work.
    """
    answered: list[tuple[str, int]] = []
    present = False
    for protocol, port in _PROBE_ATTEMPTS:
        try:
            if await _probe_ubus_once(session, host, protocol, port):
                return AddressCheck(ADDRESS_OPENWRT, protocol, port)
            answered.append((protocol, port))
        except (aiohttp.ClientConnectorDNSError, aiohttp.InvalidURL):
            return AddressCheck(ADDRESS_NAME_UNKNOWN)
        except TimeoutError:
            pass
        except aiohttp.ClientSSLError:
            present = True
        except aiohttp.ClientConnectorError as err:
            present = present or isinstance(err.os_error, ConnectionRefusedError)
        except aiohttp.ClientError:
            present = True
    for protocol, port in answered:
        if await _is_openwrt_page(session, host, protocol, port):
            return AddressCheck(ADDRESS_NO_UBUS)
    if answered:
        return AddressCheck(ADDRESS_OTHER_DEVICE)
    return AddressCheck(ADDRESS_CLOSED if present else ADDRESS_NO_ANSWER)


class OpenWrtAPI:
    """Async client for OpenWrt ubus / rpcd JSON-RPC.

    Handles session management, token renewal, and all ubus calls.
    Compatible with OpenWrt >= 19.07 (rpcd baseline).
    Tested against OpenWrt 24.10.
    """

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        session: aiohttp.ClientSession,
        timeout: int = DEFAULT_TIMEOUT,
        protocol: str = DEFAULT_PROTOCOL,
        ssl_context: ssl.SSLContext | None = None,
    ) -> None:
        """Initialise the API client.

        Args:
            host: Router hostname or IP address.
            port: HTTP/HTTPS port (default 80 for HTTP, 443 for HTTPS).
            username: rpcd username (usually 'root').
            password: rpcd password.
            session: Shared aiohttp ClientSession.
            timeout: Request timeout in seconds.
            protocol: Connection protocol ("http", "https", "https-insecure").
            ssl_context: Pre-built SSL context for HTTPS. Callers running
                inside an event loop must pass one (building a context loads
                the CA bundle from disk — a blocking call); when omitted, a
                context is built synchronously as fallback for standalone use.

        Note:
            The password is stored in memory only and is never logged.
        """
        self._host = host
        self._port = port
        self._username = username
        self._password = password  # never logged
        self._session = session
        self._protocol = protocol
        # M-1: granular timeouts — short connect budget, full timeout for reads
        self._timeout = aiohttp.ClientTimeout(
            total=timeout,
            connect=min(5, timeout),
            sock_connect=min(5, timeout),
            sock_read=timeout,
        )
        # SSL context for HTTPS connections. Injected by HA callers (which
        # hold process-wide cached contexts); the synchronous fallback exists
        # only for standalone/CLI use outside an event loop.
        if ssl_context is not None and protocol != PROTOCOL_HTTP:
            self._ssl_context: ssl.SSLContext | None = ssl_context
        else:
            self._ssl_context = self._build_ssl_context()

        # L-2: IPv6-safe URL — bare IPv6 addresses require square brackets
        host_str = f"[{host}]" if ":" in host and not host.startswith("[") else host
        scheme = "https" if protocol != PROTOCOL_HTTP else "http"
        self._ubus_url = f"{scheme}://{host_str}:{port}/ubus"
        self._rpc_id = 0

        # Session token – refreshed on login / expiry
        self._token: str = DEFAULT_SESSION_ID
        self._token_expires_at: float = 0.0

        # Cached WiFi API method: None=unknown, "wireless", "iwinfo", "uci",
        # "ssh", "none". Set on first get_wifi_status() call and reused to
        # avoid retrying known-unavailable APIs on every poll cycle.
        self._wifi_method: str | None = None
        # Pause before the Wi-Fi methods are probed again after all failed.
        self._wifi_retry = RetryGate()
        self._services_warned = False

        # AP interfaces derived from the `uci show wireless` of the current
        # SSH Wi-Fi fallback poll; get_ap_interface_details() returns them
        # instead of opening another SSH connection. Only this derived list is
        # kept: the raw config holds key / sae_password / RADIUS secrets.
        # Reset by every get_wifi_status(). None = no SSH data.
        self._ssh_ap_interfaces: list[dict[str, Any]] | None = None

        # Cached hostapd interface names (e.g. ["phy0-ap0"]).
        # Populated on first get_connected_clients() call via discovery.
        # None = not yet discovered; [] = no interfaces found. Re-discovered
        # after HOSTAPD_REDISCOVER_INTERVAL (time.monotonic() of the last
        # discovery below), when a radio reports an unknown kernel ifname, and
        # after a Wi-Fi change made through this integration.
        self._hostapd_ifaces: list[str] | None = None
        self._hostapd_ifaces_at: float = 0.0
        # When the list was last invalidated (time.monotonic()), None = never.
        self._hostapd_changed_at: float | None = None
        # iwinfo info per device read by get_ap_interface_details() in this
        # poll; get_sta_interface_details() takes it once (1.48.0 fix).
        self._iwinfo_info_seen: dict[str, dict[str, Any]] = {}
        # True only while WiFi RF (option wifi_rf_enabled) is on; set by the
        # coordinator before each poll. Off, the STA detection makes the
        # 1.47.1 calls (1.49.2); on, it asks iwinfo per device (1.48.0).
        self.wifi_rf_sta_detail: bool = False
        # Kernel AP ifnames the radios reported on the previous call; an
        # ifname that newly appears and is not in the cache triggers one
        # re-discovery (not one per poll when it is never discoverable).
        self._hostapd_radio_ifnames_last: set[str] = set()

        # True when rpcd ACL blocks hostapd.*/get_clients — SSH fallback is used instead.
        self._hostapd_acl_blocked: bool = False

        # True when password-auth SSH is unavailable (router requires key-auth)
        self._ssh_use_key: bool = False

        # Set to True the first time any SSH fallback is actually used.
        self._ssh_fallback_used: bool = False

        # LLDP: cache "no ubus lldp object" so we probe ubus only once per
        # session, then read via SSH lldpcli.
        self._lldp_ubus_unavailable: bool = False
        # LLDP availability plus a time-based cache of the neighbor table.
        # LLDP is read over SSH, so fetching it on every poll would open one
        # connection per router per cycle even on instances that otherwise run
        # purely over rpcd. Neighbors are refreshed every
        # LLDP_REFRESH_INTERVAL seconds; an "unavailable" verdict is retried
        # every LLDP_UNAVAILABLE_RETRY_INTERVAL seconds so a later
        # `opkg install lldpd` takes effect without an entry reload.
        self._lldp_checked: bool = False
        self._lldp_available: bool = False
        self._lldp_last_fetch: float = 0.0
        self._lldp_cache: list[dict[str, Any]] = []
        self._lldp_cache_status: str = LLDP_STATUS_UNAVAILABLE
        # 802.11s mesh peers (get_mesh_peers): last answer and its time.
        self._mesh_peers_at: float | None = None
        self._mesh_peers_cache: list[dict[str, Any]] = []
        # The last poll saw a mesh interface (see _async_watch_silent_radio).
        self._has_mesh = False

        # init.d script name -> enabled, from rpcd rc/list. Refreshed only every
        # RC_LIST_REFRESH_INTERVAL seconds because rc/list leaks rpcd memory on
        # every call before rpcd 2026-05-31 (see get_services). None = never
        # fetched or rc/list unavailable.
        self._rc_enabled: dict[str, bool] | None = None
        self._rc_enabled_fetched_at: float | None = None
        # when the flags were last really read (a failed read keeps them)
        self._rc_enabled_read_at: float | None = None
        self._rc_watched_down: frozenset[str] = frozenset()
        # Host key check of the shared SSH transport (set by the enterprise
        # core): the router's CONFIRMED pin or None, and who hears a refusal.
        self.ssh_pin_source: Callable[[], HostKeyPin | None] | None = None
        self.ssh_pin_mismatch: Callable[[str, str | None], None] | None = None

        # Cached ifname→ssid map from luci-rpc/getWirelessDevices (populated once when
        # hostapd.*/get_status is also ACL-blocked; None = not yet fetched).
        self._luci_rpc_ssid_map: dict[str, str] | None = None

        # L-1: track consecutive login failures to suppress log spam
        self._login_failure_count: int = 0

        # (object, method) pairs confirmed permanently ACL-blocked this session
        # (authenticated OK but rpcd denies the method). Cached so we stop
        # re-logging in for them on every poll — that login churn is what keeps
        # spawning rpcd sessions on ACL-restricted routers. Cleared on reload
        # (new instance) so a deployed/updated ACL is re-probed.
        # Keys come from _acl_cache_key(): (object, method) for most calls,
        # (object, method, path) for the per-path enforced "file" object.
        self._acl_blocked: set[tuple[str, ...]] = set()

        # P-6: track consecutive auth failures for backoff (wrong credentials)
        self._auth_failure_count: int = 0
        self._auth_backoff_until: float = 0.0

        # Track DDNS availability — None=unknown, False=not available (skip future polls)
        self._ddns_available: bool | None = None

        # Logical CPU count for the per-core load, see _get_cpu_cores().
        # None = not known (yet). Once known it is kept for this instance.
        self._cpu_cores: int | None = None
        # time.monotonic() deadline before which a failed /proc/cpuinfo read is
        # not retried; cleared by reset_acl_blocked() after an ACL deploy.
        self._cpu_cores_retry_at: float = 0.0
        # Last /proc/stat reading (monotonic time, busy, total), the use since
        # the one before it, and the retry deadline; see _get_cpu_usage().
        self._cpu_ticks: tuple[float, int, int] | None = None
        self._cpu_usage: float | None = None
        self._cpu_usage_retry_at: float = 0.0

        # C-1: closing flag to prevent new calls during shutdown
        self._closing: bool = False

        # get_router_info() warned once that system/board is not readable.
        self._board_fallback_warned: bool = False

        # One asyncssh connection per instance, reused by every SSH command
        # of a poll and released by the coordinator at the end of the poll
        # (async_release_ssh) or on unload (async_close). The lock serialises
        # connection setup only; commands multiplex over the open connection.
        self._ssh_conn: asyncssh.SSHClientConnection | None = None
        self._ssh_conn_lock = asyncio.Lock()
        # Commands currently running on the connection (poll, switch, button,
        # ACL deploy may overlap). A release requested while a command runs
        # is deferred until the last command has finished.
        self._ssh_inflight: int = 0
        self._ssh_release_pending: bool = False

        # ``root``/``tmp`` filesystem block from the last ``system info``
        # reply (KiB), so disk and tmpfs usage cost no extra call and no SSH.
        # None = not seen (older OpenWrt or SSH-fallback status path).
        self._system_info_fs: dict[str, Any] | None = None

        # PID and running flag per procd instance of every service in the
        # last ``service list`` reply ({service: {instance: {"pid", "running"}}})
        # for the network intelligence engine (restart = PID change). Kept
        # from the reply the service switches already fetch, so it costs no
        # call; None = not known (no reply yet, rc/list fallback, error).
        self.service_instances: dict[str, dict[str, dict[str, Any]]] | None = None
        # time.time() of our own last start/stop/restart per service (HA
        # button): the engine does not report the PID change that follows.
        self.service_actions: dict[str, float] = {}
        # Self-healing services with a typed call in flight (C2-A): a second
        # concurrent call for the same service is rejected, never sent.
        self._heal_calls_in_flight: set[str] = set()
        # time.time() of our own last Wi-Fi change ("reload_wifi",
        # "set_wifi_state"): the clients it drops are no mass disconnect.
        self.wifi_actions: dict[str, float] = {}

        # Results of SSH-only readers that are refreshed at most every
        # SSH_SLOW_REFRESH_INTERVAL: key -> (time.monotonic() of fetch, value).
        self._ssh_slow_cache: dict[str, tuple[float, Any]] = {}

        # Last getHostHints answer (MAC -> IPv4), see _merge_host_hints.
        self._host_hints: dict[str, str] = {}
        self._host_hints_at: float | None = None

        # {bridge port number: interface name} of the br-lan members, built
        # over ubus (see _get_bridge_port_map) and kept for
        # BRIDGE_PORT_MAP_REFRESH_INTERVAL; ``_unknown`` holds the numbers a
        # rebuild could not resolve, so they do not force one every poll.
        self._bridge_port_map: dict[int, str] = {}
        self._bridge_port_map_at: float = 0.0
        self._bridge_port_map_unknown: set[int] = set()
        # Bumped by reset_acl_blocked(); a rebuild that started before the
        # bump leaves the timestamp cleared, so the next poll rebuilds.
        self._bridge_port_map_gen: int = 0

        # --- Traffic Analytics (Phase 5) ---
        # Where the last get_active_connections() count came from:
        # "count_file" (nf_conntrack_count), "table_scan" (fallback over the
        # whole table) or None (no count; the method then returns 0).
        self.last_conntrack_count_source: str | None = None
        # --- Ende Traffic Analytics ---
        # Whether that count is the full number (True), a lower bound of a
        # cut-off table read (False) or no count (None); 1.49.1.
        self.last_conntrack_count_complete: bool | None = None

    @property
    def uses_ssh_fallback(self) -> bool:
        """True if any API call fell back to SSH in the last poll cycle."""
        return self._ssh_fallback_used

    def reset_ssh_fallback_flag(self) -> None:
        """Reset SSH fallback flag at the start of each poll cycle.

        The root-account warning latch (``_ROOT_WARNED_HOSTS``) is module
        level and deliberately not touched here: clearing it every poll made
        the warning re-fire on every re-login.
        """
        self._ssh_fallback_used = False
        # The auth backoff (_auth_failure_count / _auth_backoff_until) is
        # deliberately kept: clearing it here let every poll log in again
        # with rejected credentials. It ends by expiry or a successful call.

    def reset_acl_blocked(self) -> None:
        """Forget cached ACL-blocked methods so they are re-probed.

        The ``_acl_blocked`` set short-circuits ubus methods that rpcd denied
        this session (see ``_call``). After the rpcd ACL is (re)deployed those
        methods may now be permitted, so this must be called — together with a
        fresh :meth:`login` — before re-polling, otherwise the newly granted
        methods stay dead until the entry is reloaded.
        """
        if self._acl_blocked:
            _LOGGER.debug(
                "Clearing %d cached ACL-blocked method(s) on %s for re-probe",
                len(self._acl_blocked),
                self._host,
            )
        self._acl_blocked.clear()
        # A port_no read the old ACL denied may work now: rebuild the map.
        self._bridge_port_map_at = 0.0
        self._bridge_port_map_unknown = set()
        self._bridge_port_map_gen += 1
        # A repaired ACL can also restore the best-effort ubus LLDP object, and
        # the router was very likely touched by hand in between — give LLDP a
        # fresh attempt instead of waiting out the retry interval.
        self._lldp_ubus_unavailable = False
        self._lldp_checked = False
        self._mesh_peers_at = None
        # /proc/cpuinfo is readable from ACL v7 on: probe the core count again
        # on the next poll instead of waiting out the retry interval. A known
        # count is kept — it cannot change while the router runs.
        self._cpu_cores_retry_at = 0.0
        self._cpu_usage_retry_at = 0.0  # /proc/stat, readable from ACL v9 on
        # A (re)deployed ACL may permit hostapd.* / iwinfo now: discover the
        # interface list again instead of serving the probing/UCI result.
        self._invalidate_hostapd_cache()
        self._hostapd_acl_blocked = False

    async def async_close(self) -> None:
        """Release state on integration unload and free the rpcd session.

        Best-effort destroys the active server-side session so it does not
        linger until its TTL after every reload.  The destroy is bounded by a
        short timeout so an unreachable / hung router can never stall
        ``async_unload_entry``.  Does NOT close ``self._session`` — that is the
        HA-shared aiohttp ClientSession from ``async_get_clientsession()`` and
        must stay alive for other integrations.
        """
        self._closing = True  # C-1: block new calls immediately
        active_token = self._token
        if active_token and active_token != DEFAULT_SESSION_ID:
            try:
                await asyncio.wait_for(self._destroy_session(active_token), timeout=3.0)
            except Exception:
                # Never let cleanup block or break unload.
                _LOGGER.debug(
                    "session destroy on close timed out / failed", exc_info=True
                )
        self._token = DEFAULT_SESSION_ID
        self._token_expires_at = 0.0
        await self._asyncssh_drop_connection()
        self._wifi_method = None
        self._ssh_ap_interfaces = None
        self._hostapd_ifaces = None
        self._luci_rpc_ssid_map = None
        _LOGGER.debug(
            "OpenWrtAPI(%s) closed — session destroyed and state cleared", self._host
        )

    # ------------------------------------------------------------------
    # Public auth API
    # ------------------------------------------------------------------

    async def login(self) -> bool:
        """Authenticate against rpcd and store the session token.

        Returns:
            True on success.

        Raises:
            OpenWrtAuthError: If credentials are rejected (ubus status 6,
                rpcd -32002, HTTP 403, or no usable session token).
            OpenWrtResponseError: If the endpoint answers but not as a healthy
                rpcd (HTTP error, unparsable JSON, unexpected ubus status).
            OpenWrtConnectionError: If the router is unreachable.
            OpenWrtTimeoutError: If the request times out.
        """
        _LOGGER.debug("Logging in to %s as %s", self._ubus_url, self._username)

        # Remember the session we are about to replace so we can destroy it
        # server-side once the new one is established.  Without this, every
        # re-login (proactive refresh every ~240s AND every ACL "-32002" retry)
        # orphans a long-lived rpcd session.  Those sessions accumulate and leak
        # rpcd memory until the router OOM-kills processes (the original bug).
        old_token = self._token

        payload = self._build_call(
            UBUS_SESSION_OBJECT_LOGIN,
            UBUS_SESSION_METHOD_LOGIN,
            {
                "username": self._username,
                "password": self._password,
                # Server-side TTL. Sessions are explicitly destroyed on re-login
                # (see below), so this only bounds the lifetime of a rare orphan.
                "timeout": SESSION_LOGIN_TIMEOUT_SECONDS,
            },
            use_default_session=True,
        )

        try:
            result = await self._raw_call(payload)
        except OpenWrtResponseError:
            # HTTP != 200, unparsable reply, unexpected ubus status: the
            # router (or rpcd) is unhealthy, the credentials were not judged.
            # Propagate as a response error — turning it into an auth error
            # sent users through the reauth dialog for a rebooting router.
            # L-1: count failures; suppress repeated ERROR spam after threshold.
            self._login_failure_count += 1
            if self._login_failure_count >= 5:
                _LOGGER.warning(
                    "OpenWrt Router at %s appears persistently unreachable "
                    "(login failed %d times). Will keep retrying silently.",
                    self._ubus_url,
                    self._login_failure_count,
                )
            raise

        token = (result or {}).get("ubus_rpc_session")
        if not token or token == DEFAULT_SESSION_ID:
            # L-1: also count invalid-token responses as failures
            self._login_failure_count += 1
            raise OpenWrtAuthError(
                "Router returned an invalid session token – check credentials."
            )

        # L-1: successful login resets the failure counter
        self._login_failure_count = 0
        self._token = token
        self._token_expires_at = time.monotonic() + SESSION_LIFETIME_SECONDS

        # Destroy the session we just replaced (best-effort, authenticated with
        # the new token).  This is what prevents the rpcd session/memory leak:
        # without it, each re-login leaves a long-lived orphan behind.
        if old_token and old_token != DEFAULT_SESSION_ID and old_token != token:
            await self._destroy_session(old_token)

        # M-4: warn about the privileged root account once per host and
        # process, and only for a router that actually accepted the login —
        # unreachable routers in setup retry must not repeat it.
        if self._username == "root" and self._host not in _ROOT_WARNED_HOSTS:
            _ROOT_WARNED_HOSTS.add(self._host)
            _LOGGER.warning(
                "OpenWrt Router (%s): Using 'root' as rpcd user grants full router "
                "access. Consider creating a dedicated restricted rpcd user for "
                "better security.",
                self._host,
            )

        _LOGGER.debug("Login successful, session established")
        return True

    async def _destroy_session(self, token: str) -> None:
        """Best-effort destroy of a server-side rpcd session.

        Used to free the previous session on re-login and the active session on
        unload so rpcd sessions never accumulate (the root cause of the rpcd
        memory leak / OOM).  Authenticated with the *current* ``self._token``.

        Never raises and never triggers a re-login: a failed destroy (router
        unreachable, session already gone) must not break login or shutdown.
        The orphaned session — if any — expires on its own after
        ``SESSION_LOGIN_TIMEOUT_SECONDS``.
        """
        if not token or token == DEFAULT_SESSION_ID:
            return
        self._rpc_id += 1
        payload = {
            "jsonrpc": "2.0",
            "id": self._rpc_id,
            "method": "call",
            "params": [
                self._token,
                UBUS_SESSION_OBJECT_LOGIN,
                UBUS_SESSION_METHOD_DESTROY,
                {"ubus_rpc_session": token},
            ],
        }
        try:
            await self._raw_call(payload)
            _LOGGER.debug("Destroyed previous rpcd session")
        except Exception:
            # Best-effort only — a leftover session expires via its TTL.
            _LOGGER.debug("session/destroy (best-effort) failed", exc_info=True)

    def _build_ssl_context(self) -> ssl.SSLContext | None:
        """Build SSL context for HTTPS connections (synchronous fallback).

        Loads the CA bundle from disk — a blocking call. Only used when no
        ``ssl_context`` was injected into ``__init__``; callers inside an
        event loop (Home Assistant) must inject a pre-built context instead
        (see ``ssl_util.ssl_context_for_protocol``).

        Returns:
            SSLContext configured for the selected protocol, or None for HTTP.
        """
        if self._protocol == PROTOCOL_HTTP:
            return None

        # Create SSL context
        ssl_context = ssl.create_default_context()

        if self._protocol == PROTOCOL_HTTPS_INSECURE:
            # Allow self-signed certificates
            ssl_context.check_hostname = False
            ssl_context.verify_mode = ssl.CERT_NONE

        return ssl_context

    async def test_connection(self) -> dict[str, Any]:
        """Login and fetch board info; used by config flow to validate setup.

        Returns:
            dict with 'model', 'hostname', 'release' keys.

        Raises:
            OpenWrtAuthError: Wrong credentials.
            OpenWrtResponseError: Endpoint answers, but not as a healthy rpcd.
            OpenWrtConnectionError: Router unreachable.
            OpenWrtTimeoutError: Request timed out.

        A failed login is a failed validation. Until v1.38.4 it was swallowed
        ("continue with the default session"), which let a wrong password
        through setup and reauth; the entry then failed with
        ``ConfigEntryAuthFailed`` and opened the next reauth — a loop.
        """
        await self.login()
        _LOGGER.debug("Successfully authenticated with router")
        return await self.get_router_info()

    async def async_accepts_any_password(self) -> bool:
        """True when the router lets this user in with a password nobody set.

        A freshly installed OpenWrt has no password: rpcd then accepts every
        input (``rpc_login_test_password``, "password is not set"). One login
        with a random password tells the two apart. The probe session is
        destroyed again; the client's own session is not touched. Used by
        the setup dialog only (docs/setup-guide.md), never by the poll.

        False when the router could not be asked: no finding is no warning.
        """
        payload = self._build_call(
            UBUS_SESSION_OBJECT_LOGIN,
            UBUS_SESSION_METHOD_LOGIN,
            {
                "username": self._username,
                "password": secrets.token_urlsafe(24),
                "timeout": 30,
            },
            use_default_session=True,
        )
        try:
            result = await self._raw_call(payload)
        except (
            OpenWrtAuthError,
            OpenWrtConnectionError,
            OpenWrtTimeoutError,
            OpenWrtMethodNotFoundError,
            OpenWrtResponseError,
        ):
            return False
        token = (result or {}).get("ubus_rpc_session")
        if not token or token == DEFAULT_SESSION_ID:
            return False
        if token != self._token:
            # the probe session frees itself; best effort like _destroy_session
            self._rpc_id += 1
            with contextlib.suppress(Exception):
                await self._raw_call(
                    {
                        "jsonrpc": "2.0",
                        "id": self._rpc_id,
                        "method": "call",
                        "params": [
                            token,
                            UBUS_SESSION_OBJECT_LOGIN,
                            UBUS_SESSION_METHOD_DESTROY,
                            {"ubus_rpc_session": token},
                        ],
                    }
                )
        return True

    async def async_set_login_password(self, new_password: str) -> None:
        """Give the logged-in user a password (LuCI's own ``luci setPassword``).

        The same call the router's web page makes under "System,
        Administration". Called only from the setup dialog, after the owner
        typed the new password there. Afterwards this client logs in with it.

        Raises:
            OpenWrtResponseError: the router did not confirm the change.
            OpenWrtAuthError: the login may not change the password.
        """
        result = await self._call(
            "luci",
            "setPassword",
            {"username": self._username, "password": new_password},
        )
        if result.get("result") is not True:
            raise OpenWrtResponseError("Router did not confirm the new password")
        self._password = new_password  # never logged
        await self.login()

    async def check_capabilities(self) -> dict[str, bool]:
        """Check which ubus capabilities are available on this router.

        Returns a dict of capability_name → bool for use in the config flow
        checklist step. Non-critical failures return False instead of raising.
        """
        results: dict[str, bool] = {}

        async def _probe(
            namespace: str, method: str, params: dict | None = None
        ) -> bool:
            try:
                await self._call(namespace, method, params or {})
                return True
            except (
                OpenWrtConnectionError,
                OpenWrtTimeoutError,
                OpenWrtAuthError,
                OpenWrtMethodNotFoundError,
                OpenWrtResponseError,
            ):
                return False

        results["system_info"] = await _probe("system", "info")
        results["network_dump"] = await _probe("network.interface", "dump")
        results["file_read"] = await _probe(
            "file", "read", {"path": "/etc/openwrt_release"}
        )
        results["file_list"] = await _probe("file", "list", {"path": "/sys/class/net"})
        results["luci_rpc_dhcp"] = await _probe("luci-rpc", "getDHCPLeases")
        # The kernel names differ by driver (phy0-ap0, wl0-ap0, wlan0, ...).
        wifi_names: list[str] | None = None
        try:
            answer = await self._call("iwinfo", "devices", {})
            results["iwinfo"] = True
            listed = answer.get("devices") if isinstance(answer, dict) else None
            if isinstance(listed, list):
                wifi_names = [n for n in listed if isinstance(n, str) and n]
        except (
            OpenWrtConnectionError,
            OpenWrtTimeoutError,
            OpenWrtAuthError,
            OpenWrtMethodNotFoundError,
            OpenWrtResponseError,
        ):
            results["iwinfo"] = False
        results["uci_get"] = await _probe("uci", "get", {"config": "system"})

        # hostapd: the interfaces the router lists, else the usual names; accept
        # any success. Access points first: a mesh or uplink has no hostapd.
        candidates = sorted(wifi_names or [], key=lambda n: ("ap" not in n, n))
        hostapd_ok = False
        for name in candidates[:_HOSTAPD_CHECKS] or ("phy0-ap0", "phy1-ap0"):
            if await _probe(f"hostapd.{name}", "get_clients"):
                hostapd_ok = True
                break
        results["hostapd_clients"] = hostapd_ok
        # The router answered and has no Wi-Fi interface at all: switched off, or
        # no Wi-Fi in this device. Nothing is missing then.
        results[CAPABILITY_NO_WIFI] = wifi_names == [] and not hostapd_ok

        # Wireless status: netifd's network.wireless/status is the primary source,
        # but some firmwares (e.g. Cudy stock) return ubus INVALID_ARGUMENT (rc 2)
        # for it. At runtime the integration reads wireless state via
        # iwinfo/hostapd/UCI anyway (see get_wifi_status), so treat the wireless
        # capability as satisfied when ANY of those sources works — otherwise a
        # stock-Cudy router raises a false "critical permission missing" alarm in
        # the checklist even though wireless data is fully available.
        results["network_wireless"] = (
            await _probe("network.wireless", "status")
            or results["iwinfo"]
            or hostapd_ok
            or results["uci_get"]
        )

        # LLDP is an OPTIONAL capability (never in the required set): True when
        # lldpcli is usable (neighbors seen OR reachable-but-empty). Missing
        # lldpd/SSH => False => checklist shows a non-blocking install hint.
        lldp_status = await self.probe_lldp()
        results["lldp_neighbors"] = lldp_status in (
            LLDP_STATUS_OK,
            LLDP_STATUS_NO_NEIGHBORS,
        )

        return results

    async def _ensure_fresh_token(self) -> None:
        """Proactively refresh the session token before it expires.

        OpenWrt rpcd ignores the requested timeout on some firmware versions
        and silently invalidates tokens after ~300 s. This prevents mid-poll
        expiry by re-logging in SESSION_REFRESH_MARGIN_SECONDS before deadline.
        """
        if time.monotonic() >= self._token_expires_at - SESSION_REFRESH_MARGIN_SECONDS:
            _LOGGER.debug("Proactive session refresh (token nearing expiry)")
            await self.login()

    # ------------------------------------------------------------------
    # Public data API
    # ------------------------------------------------------------------

    def _extract_platform_architecture(self, board_info: dict[str, Any]) -> str:
        """Extract platform architecture from board info.

        Tries multiple sources:
        1. board_name (e.g. "cudy,wr3000-v1" → extract vendor/platform)
        2. release.target (e.g. "ath79")
        3. kernel (e.g. "5.15.137")
        Falls back to "unknown" if nothing found.

        Args:
            board_info: Result from system/board ubus call.

        Returns:
            Platform architecture string.
        """
        # Try release.target first (best indicator: "ath79", "mt7621", etc.)
        release = board_info.get("release", {})
        if target := release.get("target"):
            return str(target)

        # Try board_name (format: "vendor,model-variant")
        board_name = board_info.get("board_name", "")
        if board_name and "," in board_name:
            # Extract vendor part which often maps to SoC platform
            vendor = board_name.split(",")[0]
            if vendor:
                return vendor

        # Fallback: try kernel string (sometimes contains arch hints)
        kernel = board_info.get("kernel", "")
        if "x86" in kernel.lower():
            return "x86_64"
        if "arm" in kernel.lower():
            return "arm"
        if "mips" in kernel.lower():
            return "mips"

        return "unknown"

    async def get_router_info(self) -> dict[str, Any]:
        """Return static board information (model, hostname, OpenWrt release, architecture).

        Calls:
            system board

        Returns:
            {
                "model": str,
                "hostname": str,
                "release": {"distribution": str, "version": str, ...},
                "mac": str,  # used as unique_id
                "board_name": str,
                "kernel": str,
                "platform_architecture": str,  # e.g. "ath79", "mt7621", "arm_cortex-a9"
            }

        Note:
            Authenticated, but ``system/board`` missing or not in the rpcd ACL
            (``OpenWrtMethodNotFoundError``) → minimal safe defaults, the
            router is still usable. An ``OpenWrtAuthError`` means the
            credentials themselves failed (``_call`` already re-logged in
            once) and propagates, so setup and reauth can reject them.
        """
        try:
            result = await self._call(UBUS_SYSTEM_OBJECT, UBUS_SYSTEM_BOARD, {})
        except OpenWrtMethodNotFoundError as err:
            # Once per instance at WARNING (the coordinator asks again every
            # BOARD_REFRESH_CYCLES polls), afterwards DEBUG.
            _LOGGER.log(
                logging.DEBUG if self._board_fallback_warned else logging.WARNING,
                "Cannot read system/board on %s (%s). Using fallback router info.",
                self._host,
                err,
            )
            self._board_fallback_warned = True
            result = {}

        # Extract platform architecture from various sources
        platform_arch = self._extract_platform_architecture(result)

        return {
            "model": result.get("model", "OpenWrt Router"),
            "hostname": result.get("hostname", self._host),
            "release": result.get("release", {}),
            "mac": result.get("mac", ""),
            "board_name": result.get("board_name", ""),
            "kernel": result.get("kernel", ""),
            "platform_architecture": platform_arch,
        }

    async def get_router_status(self) -> dict[str, Any]:
        """Return dynamic system metrics (uptime, load, memory).

        Calls:
            system info (ubus) or /root/ha-system-metrics.sh (SSH fallback)

        Returns:
            {
                "uptime": int,        # seconds since boot
                "load": list[int],    # raw load values (* 65536) [1min, 5min, 15min]
                "load_average": list[float],  # raw load averages, e.g. [1.22, 0.9, 0.7]
                "cpu_cores": int | None,  # logical CPUs, None = unknown
                "cpu_usage": float | None,  # real CPU use since the last poll, %
                "cpu_load": float,    # 1-min load as % of total CPU capacity
                "cpu_load_5min": float,  # 5-min load as % of total CPU capacity
                "cpu_load_15min": float, # 15-min load as % of total CPU capacity
                "memory": dict,       # total, free, shared, buffered, available (bytes)
                "localtime": int,     # router clock (epoch + its UTC offset), if sent
                "localtime_at": float,  # HA wall time when the reply arrived
            }

            The percentages are divided by the core count (load average 1.22
            on two cores = 61.0); with an unknown core count they are not
            (1 core assumed). Above 100 the run queue exceeds the cores.

        Note:
            If ubus is blocked (ACL-restricted router), falls back to SSH script.
            That path returns the script's own percentages unchanged and has
            no ``cpu_cores`` / ``load_average``.
        """
        self._system_info_fs = None
        try:
            result = await self._call(UBUS_SYSTEM_OBJECT, UBUS_SYSTEM_INFO, {})
            received_at = time.time()
        except (
            OpenWrtMethodNotFoundError,
            OpenWrtAuthError,
            OpenWrtResponseError,
        ) as err:
            # Access denied – try SSH fallback
            if isinstance(err, OpenWrtAuthError):
                _LOGGER.warning(
                    "Cannot access system/info via ubus (rpcd ACL restricted), "
                    "attempting SSH fallback"
                )
                self._ssh_fallback_used = True
                try:
                    return await self._get_router_status_ssh()
                except Exception as ssh_err:  # noqa: BLE001
                    _LOGGER.warning(
                        "SSH fallback also failed, returning empty metrics: %s", ssh_err
                    )
                    return {
                        "uptime": 0,
                        "load": [0, 0, 0],
                        "cpu_load": 0.0,
                        "cpu_load_5min": 0.0,
                        "cpu_load_15min": 0.0,
                        "memory": {},
                    }
            raise

        # procd (OpenWrt 21.02+) reports statvfs of "/" and "/tmp" here (KiB);
        # get_disk_space()/get_tmpfs_stats() read it without another call.
        self._system_info_fs = {
            key: result[key]
            for key in ("root", "tmp")
            if isinstance(result.get(key), dict)
        } or None

        raw_load = result.get("load")
        if not isinstance(raw_load, list):
            raw_load = [0, 0, 0]
        # The load average counts runnable tasks, so it is divided by the core
        # count to get % of total CPU capacity. Unknown core count: divide by 1
        # (the value before v1.38.0).
        cores = await self._get_cpu_cores()
        divisor = cores or 1
        percents = [round(v / _LOAD_SCALE * 100 / divisor, 1) for v in raw_load[:3]]
        percents += [0.0] * (3 - len(percents))

        status = {
            "uptime": result.get("uptime", 0),
            "load": raw_load,
            "load_average": [round(v / _LOAD_SCALE, 2) for v in raw_load[:3]],
            "cpu_cores": cores,
            "cpu_usage": await self._get_cpu_usage(),
            "cpu_load": percents[0],
            "cpu_load_5min": percents[1],
            "cpu_load_15min": percents[2],
            "memory": result.get("memory", {}),
        }
        # procd's clock (epoch seconds plus the router's UTC offset) with the
        # moment it was read, for the clock-skew check; no extra call.
        localtime = result.get("localtime")
        if isinstance(localtime, int) and not isinstance(localtime, bool):
            status["localtime"] = localtime
            status["localtime_at"] = received_at
        return status

    async def _get_cpu_cores(self) -> int | None:
        """Return the router's logical CPU count from /proc/cpuinfo, or None.

        Read once via ubus file/read (rpcd ACL v7) and kept for the lifetime
        of this instance, so a poll costs no extra call once it is known.

        Returns None — the caller then keeps the un-normalised value — when
        the path is not permitted (ACL older than v7), the file is empty or
        has no ``processor`` lines, or the read fails. Such a failure is not
        retried before ``CPU_CORES_RETRY_INTERVAL``
        (``CPU_CORES_TRANSIENT_RETRY_INTERVAL`` after a timeout or connection
        error) or the next :meth:`reset_acl_blocked`, which follows every ACL
        (re)deploy. Never raises.
        """
        if self._cpu_cores is not None:
            return self._cpu_cores
        now = time.monotonic()
        if now < self._cpu_cores_retry_at:
            return None
        # A due retry must reach the router: drop a cached ACL denial of this
        # path (older ACL), otherwise _call answers from the cache and an ACL
        # fixed meanwhile only takes effect after a reload.
        self._acl_blocked.discard(
            self._acl_cache_key(
                UBUS_FILE_OBJECT, UBUS_FILE_READ, {"path": PROC_CPUINFO_PATH}
            )
        )
        try:
            result = await self._call(
                UBUS_FILE_OBJECT, UBUS_FILE_READ, {"path": PROC_CPUINFO_PATH}
            )
        except (
            OpenWrtConnectionError,
            OpenWrtTimeoutError,
            OpenWrtResponseError,  # HTTP 5xx / unparsable reply: transient
        ) as err:
            self._cpu_cores_retry_at = now + CPU_CORES_TRANSIENT_RETRY_INTERVAL
            _LOGGER.debug(
                "%s: reading %s failed (%s) — CPU load not normalised per core, "
                "retry in %ds",
                self._host,
                PROC_CPUINFO_PATH,
                err,
                CPU_CORES_TRANSIENT_RETRY_INTERVAL,
            )
            return None
        except (OpenWrtMethodNotFoundError, OpenWrtAuthError) as err:
            self._cpu_cores_retry_at = now + CPU_CORES_RETRY_INTERVAL
            _LOGGER.debug(
                "%s: %s not readable via ubus file/read (%s; rpcd ACL older "
                "than v7?) — CPU load not normalised per core",
                self._host,
                PROC_CPUINFO_PATH,
                err,
            )
            return None

        data = result.get("data") if isinstance(result, dict) else None
        cores = _parse_cpuinfo_cores(data) if isinstance(data, str) else 0
        if isinstance(data, str) and len(data) >= 4095:
            # rpcd reads size-0 files such as /proc/cpuinfo with one 4 KiB
            # read(); on many-core x86 the core count can come out too low.
            _LOGGER.debug(
                "%s: %s may be truncated at 4 KiB — counted %d core(s)",
                self._host,
                PROC_CPUINFO_PATH,
                cores,
            )
        if cores < 1:
            self._cpu_cores_retry_at = now + CPU_CORES_RETRY_INTERVAL
            _LOGGER.debug(
                "%s: no processor lines in %s — CPU load not normalised per core",
                self._host,
                PROC_CPUINFO_PATH,
            )
            return None
        self._cpu_cores = cores
        _LOGGER.debug(
            "%s: %d CPU core(s) — load average normalised per core", self._host, cores
        )
        return cores

    async def _get_cpu_usage(self) -> float | None:
        """Return the processor use since the previous poll in %, or None.

        One ubus file/read of /proc/stat per poll (rpcd ACL v9). None on the
        first poll, after a router restart, after a gap above
        ``CPU_USAGE_MAX_WINDOW`` and while the file cannot be read — the
        callers then go by the load average as before. A refused read is not
        repeated before the retry interval (see :meth:`_get_cpu_cores`) or
        the next :meth:`reset_acl_blocked`. Never raises.
        """
        now = time.monotonic()
        if now < self._cpu_usage_retry_at:
            return None
        last = self._cpu_ticks
        if last is not None and now - last[0] < CPU_USAGE_MIN_WINDOW:
            return self._cpu_usage
        params = {"path": PROC_STAT_PATH}
        # As in _get_cpu_cores(): a due retry must reach the router.
        self._acl_blocked.discard(
            self._acl_cache_key(UBUS_FILE_OBJECT, UBUS_FILE_READ, params)
        )
        self._cpu_ticks = self._cpu_usage = None
        try:
            result = await self._call(UBUS_FILE_OBJECT, UBUS_FILE_READ, params)
        except (
            OpenWrtConnectionError,
            OpenWrtTimeoutError,
            OpenWrtResponseError,
            OpenWrtMethodNotFoundError,
            OpenWrtAuthError,
        ) as err:
            refused = isinstance(err, (OpenWrtMethodNotFoundError, OpenWrtAuthError))
            retry = (
                CPU_CORES_RETRY_INTERVAL
                if refused
                else CPU_CORES_TRANSIENT_RETRY_INTERVAL
            )
            self._cpu_usage_retry_at = now + retry
            _LOGGER.debug(
                "%s: %s not readable (%s%s) — no real CPU use, retry in %ds",
                self._host,
                PROC_STAT_PATH,
                err,
                "; rpcd ACL older than v9?" if refused else "",
                retry,
            )
            return None

        raw = result.get("data") if isinstance(result, dict) else None
        ticks = _parse_proc_stat(raw) if isinstance(raw, str) else None
        if ticks is None:
            self._cpu_usage_retry_at = now + CPU_CORES_RETRY_INTERVAL
            _LOGGER.debug("%s: no cpu line in %s", self._host, PROC_STAT_PATH)
            return None
        busy, total = ticks
        self._cpu_ticks = (now, busy, total)
        if last is not None and now - last[0] <= CPU_USAGE_MAX_WINDOW:
            # Lower counters mean a restart in between. The idle counter may
            # step back a little on some kernels, hence the clamp.
            spent = total - last[2]
            if spent > 0 and busy >= last[1]:
                self._cpu_usage = round(min(100.0, (busy - last[1]) / spent * 100), 1)
        return self._cpu_usage

    async def get_log_entries(self, lines: int) -> list[dict[str, Any]]:
        """Return the newest ``lines`` entries of the logd ring buffer.

        Calls:
            log read {"lines": N, "stream": false} (ACL v6). Over HTTP only
            ``stream: false`` returns a response.

        Returns:
            List of ``{msg, id, priority, source, time}`` dicts (unvalidated
            router output; see log_parser.py).

        Raises:
            OpenWrtMethodNotFoundError: ``log read`` not permitted (ACL < v6)
                or logd missing. No SSH fallback: the log is optional.
            OpenWrtResponseError: The answer is not a ``{"log": [...]}`` dict.
        """
        result = await self._call(
            UBUS_LOG_OBJECT, UBUS_LOG_READ, {"lines": lines, "stream": False}
        )
        entries = result.get("log") if isinstance(result, dict) else None
        if not isinstance(entries, list):
            raise OpenWrtResponseError("log read: unexpected response shape")
        return entries

    async def get_usteer_clients(self) -> dict[str, Any]:
        """Return usteer's client map (all usteer nodes, see client_stability).

        Calls:
            usteer get_clients (ACL v6). ~40 KB with a few dozen clients.

        Raises:
            OpenWrtMethodNotFoundError: usteer not running or not permitted.
        """
        result = await self._call(UBUS_USTEER_OBJECT, UBUS_USTEER_GET_CLIENTS, {})
        return result if isinstance(result, dict) else {}

    async def get_wan_status(self) -> dict[str, Any]:
        """Return WAN interface connection status + RX/TX bytes from /sys/class/net.

        Uses network.interface/dump for basic status (up, ip, uptime) but reads
        RX/TX bytes from /sys/class/net/{iface}/statistics/ files (kernel source).
        Falls back to SSH script if ubus is blocked (ACL-restricted router).

        Returns:
            {
                "connected": bool,
                "interface": str,
                "ipv4": str,
                "uptime": int,
                "proto": str,
                "rx_bytes": int or None,
                "tx_bytes": int or None,
                "wan_found": bool,  # absent when unknown (empty dump, SSH)
                "default_route": bool,  # absent when netifd sent no routes
                "l3_device": str,  # netifd's L3 netdev; only while up
                "diag_facts": {...},  # absent when unknown, always last
            }
        """
        # Get basic network status
        try:
            result = await self._call(UBUS_NETWORK_OBJECT, UBUS_NETWORK_DUMP, {})
        except (
            OpenWrtMethodNotFoundError,
            OpenWrtAuthError,
            OpenWrtResponseError,
        ) as err:
            # ubus blocked – try SSH fallback
            if isinstance(err, OpenWrtAuthError):
                _LOGGER.warning(
                    "Cannot access network dump via ubus (rpcd ACL restricted), "
                    "attempting SSH fallback for WAN status"
                )
                self._ssh_fallback_used = True
                try:
                    return await self._get_wan_status_ssh()
                except Exception as ssh_err:  # noqa: BLE001
                    _LOGGER.warning(
                        "SSH fallback also failed, returning minimal WAN status: %s",
                        ssh_err,
                    )
                    return {
                        "connected": False,
                        "interface": "",
                        "ipv4": "",
                        "uptime": 0,
                        "proto": "",
                        "rx_bytes": None,
                        "tx_bytes": None,
                    }
            raise
        interfaces: list[dict[str, Any]] = result.get("interface", [])

        # Candidates are the interfaces wan_interface_tier() accepts. netifd
        # lists them alphabetically, so "lte"/"modem" sort before "wan"; the
        # pick is therefore ranked: a cellular name without an upstream
        # protocol (tier 2) only when nothing else qualifies, otherwise an
        # interface that is up before one that is down (travel router: wan
        # cable out, wwan client uplink up; mwan3: wan down, lte failover
        # up), then the lower tier, then dump order. There is no fallback to
        # "the first interface that is up" any more: on a dumb AP that was lan
        # or guest, which made the AP report a connected WAN with the guest
        # traffic as WAN counters and poll DDNS every cycle. ``wan_found``
        # tells the entities apart: False = this router has no WAN; absent =
        # unknown (empty dump, SSH fallback).
        candidates: list[tuple[bool, bool, int, int]] = []
        for index, iface in enumerate(interfaces):
            tier = wan_interface_tier(
                str(iface.get("interface") or ""), str(iface.get("proto") or "")
            )
            if tier is not None:
                candidates.append((tier == 2, not iface.get("up"), tier, index))
        wan_iface = interfaces[min(candidates)[3]] if candidates else None

        if not wan_iface:
            status: dict[str, Any] = {
                "connected": False,
                "interface": "",
                "ipv4": "",
                "uptime": 0,
                "proto": "",
                "rx_bytes": None,
                "tx_bytes": None,
            }
            if interfaces:
                status["wan_found"] = False
                # Network Diagnostics (1.47.0): additive, see end of file
                _diag_add_facts(status, interfaces, None)
            return status

        # Extract basic info
        ipv4_list = wan_iface.get("ipv4-address", [])
        ipv4_entry = ipv4_list[0] if ipv4_list else {}
        ipv4 = ipv4_entry.get("address", "") if isinstance(ipv4_entry, dict) else ""
        iface_name = wan_iface.get("interface", "").lower()

        # RX/TX byte counters of the WAN *device* (l3_device such as "wan",
        # "pppoe-wan" or "wwan0"); the logical name is only the last resort.
        # No counters while the interface is down: during a PPPoE/LTE
        # reconnect ``l3_device`` is missing and the physical port's counters
        # would be compared with the last PPP sample (phantom peak).
        rx_bytes: int | None = None
        tx_bytes: int | None = None
        if wan_iface.get("up"):
            wan_device = (
                wan_iface.get("l3_device") or wan_iface.get("device") or iface_name
            )
            rx_bytes, tx_bytes = await self._read_wan_counters(str(wan_device))

        status = {
            "connected": wan_iface.get("up", False),
            "interface": wan_iface.get("interface", ""),
            "ipv4": ipv4,
            "uptime": wan_iface.get("uptime", 0),
            "proto": wan_iface.get("proto", ""),
            "wan_found": True,
            "rx_bytes": rx_bytes,
            "tx_bytes": tx_bytes,
        }
        # Does this interface carry the IPv4 default route? A dumb AP with a
        # plugged "wan" section that got a DHCP lease still routes via lan.
        # Absent when netifd sent no route list (unknown).
        routes = wan_iface.get("route")
        if isinstance(routes, list):
            status["default_route"] = any(
                isinstance(route, dict)
                and route.get("target") == "0.0.0.0"
                and str(route.get("mask")) == "0"
                for route in routes
            )
        # netifd's L3 netdev of the WAN ("wan", "pppoe-wan", "wwan0"): the
        # WAN measuring point of Traffic Analytics. New key only; netifd sends
        # it while the interface is up, absent means unknown (down, SSH
        # fallback), never the port or the logical name as a guess.
        l3_device = wan_iface.get("l3_device")
        if wan_iface.get("up") and _valid_netdev_name(l3_device):
            status["l3_device"] = l3_device
        # Network Diagnostics (1.47.0): additive, see end of file
        _diag_add_facts(status, interfaces, wan_iface)
        return status

    async def _read_wan_counters(self, device: str) -> tuple[int | None, int | None]:
        """Return ``(rx_bytes, tx_bytes)`` of a network device, or ``(None, None)``.

        Sources, in order:

        1. ``network.device status {"name": device}`` — one call, allowed by
           rpcd ACL v6 and later (the port sensors use the same object).
        2. ``file read /sys/class/net/<device>/statistics/{rx,tx}_bytes`` —
           for ACLs without ``network.device``; the reply is ``{"data": …}``.
        3. SSH ``cat`` of the same files — only when BOTH ubus paths are
           denied by the ACL (``_acl_blocked``) and SSH credentials exist.

        A device that merely does not exist (NOT_FOUND) or unparsable counter
        data yield ``None`` without an SSH login: before v1.38.3 the misparsed
        ``file read`` reply sent every poll of every router through SSH.
        """
        if not device:
            return None, None

        device_params = {"name": device}
        try:
            status = await self._call(
                UBUS_DEVICE_OBJECT, UBUS_DEVICE_STATUS, device_params
            )
        except (
            OpenWrtMethodNotFoundError,
            OpenWrtAuthError,
            OpenWrtResponseError,
            OpenWrtTimeoutError,
        ) as err:
            _LOGGER.debug("WAN counters via network.device unavailable: %s", err)
        else:
            stats = status.get("statistics") if isinstance(status, dict) else None
            if isinstance(stats, dict):
                rx = _as_byte_counter(stats.get("rx_bytes"))
                tx = _as_byte_counter(stats.get("tx_bytes"))
                if rx is not None and tx is not None:
                    return rx, tx
        device_denied = (
            self._acl_cache_key(UBUS_DEVICE_OBJECT, UBUS_DEVICE_STATUS, device_params)
            in self._acl_blocked
        )

        rx_path = f"/sys/class/net/{device}/statistics/rx_bytes"
        tx_path = f"/sys/class/net/{device}/statistics/tx_bytes"
        try:
            rx_res = await self._call(
                UBUS_FILE_OBJECT, UBUS_FILE_READ, {"path": rx_path}
            )
            tx_res = await self._call(
                UBUS_FILE_OBJECT, UBUS_FILE_READ, {"path": tx_path}
            )
        except (
            OpenWrtMethodNotFoundError,
            OpenWrtAuthError,
            OpenWrtResponseError,
            OpenWrtTimeoutError,
        ) as err:
            _LOGGER.debug("WAN counters via file/read unavailable: %s", err)
        else:
            rx = _as_byte_counter(
                rx_res.get("data") if isinstance(rx_res, dict) else None
            )
            tx = _as_byte_counter(
                tx_res.get("data") if isinstance(tx_res, dict) else None
            )
            if rx is not None and tx is not None:
                return rx, tx
            return None, None
        file_denied = (
            self._acl_cache_key(UBUS_FILE_OBJECT, UBUS_FILE_READ, {"path": rx_path})
            in self._acl_blocked
        )

        if not (device_denied and file_denied) or not (
            self._password or self._ssh_use_key
        ):
            return None, None

        # Both ubus paths are ACL-denied (older ACL): read over SSH as before.
        out = await self._run_ssh(f"cat {rx_path} {tx_path}", timeout=5.0)
        lines = out.strip().splitlines() if out else []
        if len(lines) >= 2:
            rx = _as_byte_counter(lines[0])
            tx = _as_byte_counter(lines[1])
            if rx is not None and tx is not None:
                return rx, tx
            _LOGGER.debug("WAN rx/tx SSH fallback returned non-numeric output")
        return None, None

    async def get_wifi_status(self) -> list[dict[str, Any]]:
        """Return a list of WiFi radio / SSID descriptors.

        Tries network.wireless/status first (OpenWrt 21+), then iwinfo/info,
        then falls back to UCI wireless config.

        Returns:
            List of radio dicts with keys defined by RADIO_KEY_* constants.
        """
        # AP interfaces of an earlier SSH poll must not outlive it, also when
        # this poll ends on another method (e.g. ubus after an ACL deploy).
        # The SSH branch below builds them anew.
        self._ssh_ap_interfaces = None

        # Fast path: use cached method from previous call
        if self._wifi_method == "uci":
            try:
                values = await self.get_uci_wireless()
                if values:
                    return self._parse_uci_wireless(values)
            except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
                self._wifi_method = None
        if self._wifi_method == "none":
            # Not final: a router that is still starting answers none of the
            # methods either.
            if not self._wifi_retry.is_due(time.monotonic()):
                return []
            self._wifi_method = None
        if self._wifi_method == "wireless":
            try:
                result = await self._call(
                    UBUS_WIRELESS_OBJECT, UBUS_WIRELESS_STATUS, {}
                )
                parsed = self._parse_wireless_status(result)
                if parsed:
                    return parsed
                # Empty result means no real radios detected via this method –
                # fall through to re-probe with iwinfo / UCI
                _LOGGER.debug(
                    "network.wireless/status returned empty result, re-probing"
                )
                self._wifi_method = None
            except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
                # Method disappeared (e.g. firmware update) – re-probe
                self._wifi_method = None
        if self._wifi_method == "iwinfo":
            try:
                # 1.49.2: the 1.47.1 call again, on purpose. rpcd answers it
                # with "Invalid argument" (no device), so a real router falls
                # back to UCI, whose section names are the Wi-Fi switch
                # unique_ids. Asking per device (1.48.0-1.49.1) succeeded and
                # turned those unique_ids into kernel ifnames (duplicates).
                result = await self._call(UBUS_IWINFO_OBJECT, UBUS_IWINFO_INFO, {})
                return self._parse_iwinfo_info(result)
            except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
                self._wifi_method = None

        # First call or cache invalidated – probe all three methods in order
        try:
            result = await self._call(UBUS_WIRELESS_OBJECT, UBUS_WIRELESS_STATUS, {})
            parsed = self._parse_wireless_status(result)
            if parsed:
                self._wifi_method = "wireless"
                self._wifi_retry.reset()
                _LOGGER.debug("WiFi method: network.wireless/status")
                return parsed
            _LOGGER.debug(
                "network.wireless/status returned empty result, falling back to iwinfo"
            )
        except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
            _LOGGER.debug(
                "network.wireless/status not available, falling back to iwinfo"
            )

        try:
            # Same 1.47.1 call as the fast path above (switch identity).
            result = await self._call(UBUS_IWINFO_OBJECT, UBUS_IWINFO_INFO, {})
            parsed = self._parse_iwinfo_info(result)
            if parsed:
                self._wifi_method = "iwinfo"
                self._wifi_retry.reset()
                _LOGGER.debug("WiFi method: iwinfo/info")
                return parsed
            _LOGGER.debug("iwinfo/info returned empty result, falling back to UCI")
        except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
            _LOGGER.debug("iwinfo/info not available, falling back to UCI")

        try:
            values = await self.get_uci_wireless()
            if values:
                self._wifi_method = "uci"
                self._wifi_retry.reset()
                _LOGGER.debug("WiFi method: UCI wireless config")
                return self._parse_uci_wireless(values)
        except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
            _LOGGER.debug("UCI wireless config not available")

        # SSH Fallback: try to get WiFi status via SSH script
        try:
            _LOGGER.debug("Attempting WiFi status via SSH fallback")
            result = await self._get_wifi_status_ssh()
            if result:
                self._wifi_method = "ssh"
                # Only now: a router without Wi-Fi is not "on SSH fallback".
                self._ssh_fallback_used = True
                self._wifi_retry.reset()
                _LOGGER.debug("WiFi method: SSH fallback")
                return result
        except Exception as e:  # noqa: BLE001
            _LOGGER.debug("SSH WiFi fallback failed: %s", e)

        self._wifi_method = "none"
        self._wifi_retry.failed(time.monotonic())
        _LOGGER.debug(
            "No WiFi API available on this router (tried wireless, iwinfo, UCI, SSH)"
        )
        return []

    async def get_ap_interface_details(self) -> list[dict[str, Any]]:
        """Return per-interface AP details.

        Primary path: iwinfo/info per-device (routers with iwinfo via rpcd).
        Fallback: UCI wireless config (routers without iwinfo, e.g. Cudy WR3000),
        over ubus or from the SSH fallback's `uci show wireless`.

        Called after get_connected_clients() so that self._hostapd_ifaces is
        already populated.  Each entry mirrors the RADIO_KEY_* schema so that
        OpenWrtAPInterfaceSensor can read from coordinator.data.ap_interfaces.

        Returns:
            List of dicts, one per discovered AP interface.
        """
        result: list[dict[str, Any]] = []
        # Per-device answers of this poll, reused once by the STA detection.
        seen: dict[str, dict[str, Any]] = {}
        self._iwinfo_info_seen = seen

        # Primary path: iwinfo per-device (requires hostapd iface discovery)
        ifnames: list[str] = self._hostapd_ifaces or []
        for ifname in ifnames:
            try:
                info = await self._call(
                    UBUS_IWINFO_OBJECT, UBUS_IWINFO_INFO, {"device": ifname}
                )
            except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
                _LOGGER.debug("iwinfo/info unavailable for %s", ifname)
                continue
            if isinstance(info, dict):
                seen[ifname] = info

            band = self._detect_band(ifname, info)
            ssid: str = info.get("ssid", "")
            result.append(
                {
                    RADIO_KEY_IFNAME: ifname,
                    RADIO_KEY_SSID: ssid,
                    RADIO_KEY_BAND: band,
                    RADIO_KEY_IS_GUEST: self._is_guest_ssid(ssid),
                    RADIO_KEY_MODE: info.get("mode"),
                    RADIO_KEY_BSSID: info.get("bssid"),
                    RADIO_KEY_CHANNEL: info.get("channel"),
                    RADIO_KEY_FREQUENCY: info.get("frequency"),
                    RADIO_KEY_TXPOWER: info.get("txpower"),
                    RADIO_KEY_BITRATE: info.get("bitrate"),
                    RADIO_KEY_HWMODE: info.get("hwmode"),
                    RADIO_KEY_HTMODE: info.get("htmode"),
                    RADIO_KEY_PHY: info.get("phy"),
                    RADIO_KEY_CENTER_CHAN1: info.get("center_chan1"),
                    "signal": info.get("signal"),
                    "noise": info.get("noise"),
                    "quality": info.get("quality"),
                    "quality_max": info.get("quality_max"),
                    # WiFi RF Intelligence (1.48.0): already in this answer.
                    "country": info.get("country"),
                    "txpower_offset": info.get("txpower_offset"),
                }
            )
            _LOGGER.debug(
                "AP interface %s: mode=%s ch=%s freq=%s hwmode=%s htmode=%s",
                ifname,
                info.get("mode"),
                info.get("channel"),
                info.get("frequency"),
                info.get("hwmode"),
                info.get("htmode"),
            )

        if result:
            return result

        # Fallback: UCI wireless config for routers without iwinfo via rpcd,
        # read over ubus ("uci" method) or, on the SSH fallback, built by
        # get_wifi_status() from the `uci show wireless` of this poll, so no
        # extra SSH round-trip.
        if self._wifi_method == "uci":
            try:
                values = await self.get_uci_wireless()
            except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
                _LOGGER.debug(
                    "UCI wireless config unavailable for AP interface details"
                )
                return []
            # ubus UCI path: keep section names as interface names (existing
            # AP sensor unique_ids); only the SSH path honours `option ifname`.
            return self._ap_interfaces_from_uci(values, use_ifname_option=False)
        if self._wifi_method == "ssh" and self._ssh_ap_interfaces:
            return list(self._ssh_ap_interfaces)
        return result

    def _ap_interfaces_from_uci(
        self, values: dict[str, Any], *, use_ifname_option: bool = True
    ) -> list[dict[str, Any]]:
        """Build AP interface entries from a UCI wireless config.

        ``values`` has the shape of ubus ``uci get`` (also produced by
        :func:`_parse_uci_show`). RADIO_KEY_IFNAME is the wifi-iface's
        ``ifname`` option when set and ``use_ifname_option`` is True (SSH path;
        the ubus UCI path keeps section names so existing AP sensor unique_ids
        stay): the kernel interface name that clients
        (``radio``) and usteer (``hostapd.<ifname>``) report. Otherwise it is
        the UCI section name (e.g. "default_radio0" or "@wifi-iface[0]"),
        flagged by RADIO_KEY_IFNAME_IS_SECTION, because the kernel name
        (phy0-ap0) is not in the config. RADIO_KEY_UCI_SECTION always holds
        the section, the wifi-device name is the phy. RADIO_KEY_ENABLED is
        False when the wifi-iface or its wifi-device is disabled.
        """
        result: list[dict[str, Any]] = []
        devices: dict[str, dict[str, Any]] = {}
        ifaces: list[tuple[int, str, dict[str, Any]]] = []
        for section_name, section_data in values.items():
            if not isinstance(section_data, dict):
                continue
            if section_data.get(".type") == "wifi-device":
                devices[section_name] = section_data
            elif section_data.get(".type") == "wifi-iface":
                ifaces.append(
                    (section_data.get(".index", 0), section_name, section_data)
                )

        for _index, section_name, section_data in sorted(ifaces, key=lambda t: t[0]):
            device_name: str = section_data.get("device", "")
            device_data = devices.get(device_name, {})
            ssid_uci: str = section_data.get("ssid", "")
            mode_uci: str = section_data.get("mode", "ap")
            channel_val = _channel_number(device_data.get("channel"))
            band_uci = self._detect_band(device_name, device_data)
            ifname_opt = section_data.get("ifname")
            ifname = (
                ifname_opt.strip()
                if use_ifname_option and isinstance(ifname_opt, str)
                else ""
            )
            enabled = not (
                _uci_bool(section_data.get("disabled"))
                or _uci_bool(device_data.get("disabled"))
            )
            result.append(
                {
                    RADIO_KEY_IFNAME: ifname or section_name,
                    RADIO_KEY_IFNAME_IS_SECTION: not ifname,
                    RADIO_KEY_UCI_SECTION: section_name,
                    RADIO_KEY_ENABLED: enabled,
                    RADIO_KEY_SSID: ssid_uci,
                    RADIO_KEY_BAND: band_uci,
                    RADIO_KEY_IS_GUEST: self._is_guest_ssid(ssid_uci),
                    RADIO_KEY_MODE: mode_uci,
                    RADIO_KEY_BSSID: None,
                    RADIO_KEY_CHANNEL: channel_val,
                    RADIO_KEY_FREQUENCY: None,
                    RADIO_KEY_TXPOWER: None,
                    RADIO_KEY_BITRATE: None,
                    RADIO_KEY_HWMODE: device_data.get("hwmode")
                    or device_data.get("type"),
                    RADIO_KEY_HTMODE: device_data.get("htmode"),
                    RADIO_KEY_PHY: device_name or None,
                    RADIO_KEY_CENTER_CHAN1: None,
                    "signal": None,
                    "noise": None,
                    "quality": None,
                    "quality_max": None,
                }
            )
            _LOGGER.debug(
                "AP UCI interface %s (ifname=%s): mode=%s ch=%s htmode=%s "
                "band=%s enabled=%s",
                section_name,
                ifname or "-",
                mode_uci,
                channel_val,
                device_data.get("htmode"),
                band_uci,
                enabled,
            )

        return result

    async def get_sta_interface_details(self) -> list[dict[str, Any]]:
        """Detect wireless STA-mode interfaces (WiFi repeater / mesh backhaul).

        A router that uplinks to another router via WiFi runs a wifi-iface in
        ``mode=sta`` (or ``wds-sta``/``mesh``).  The MAC of that STA interface
        is what the upstream router sees in its associated-clients list.

        Two-stage detection:
            1. ``iwinfo/info`` enumerates all wireless interfaces and reports
               their ``mode``.  STA-mode entries are collected and the own
               MAC is resolved via ``network.device/status``.
            2. UCI ``wireless`` config fallback for routers without iwinfo
               (Cudy WR3000 etc.).  No MAC is available but the presence of
               an STA-mode wifi-iface alone allows ``topology_mesh`` to
               override a misclassified ``lan_uplink`` edge.

        Returns:
            List of dicts ``{ifname, mode, ssid, bssid, mac, signal}``.
            ``mac`` is the STA's own wireless MAC (uppercase, no colons
            normalised) — empty string if it could not be resolved.
            ``bssid`` is the upstream peer's BSSID (uppercase).  Empty list
            on full detection failure.
        """
        sta_modes = {
            "sta",
            "client",
            "station",
            "wds-sta",
            "wds_sta",
            "mesh",
            "mesh point",
        }
        result: list[dict[str, Any]] = []

        # --- Step 1: iwinfo enumeration ----------------------------------
        candidates: list[tuple[str, dict[str, Any]]] = []
        try:
            # The answers of get_ap_interface_details() are one-shot.
            seen, self._iwinfo_info_seen = self._iwinfo_info_seen, {}
            if self.wifi_rf_sta_detail:
                # WiFi RF on (1.48.0): reuse the per-device answers of this
                # poll; only without them enumerate the devices.
                info_all = seen or await self._iwinfo_info_by_device()
            else:
                # WiFi RF off: exactly the 1.47.1 call (rpcd answers it with
                # "Invalid argument", then the UCI fallback below runs).
                info_all = await self._call(UBUS_IWINFO_OBJECT, UBUS_IWINFO_INFO, {})
            if isinstance(info_all, dict):
                for ifname, iface_data in info_all.items():
                    if not isinstance(iface_data, dict):
                        continue
                    mode = (iface_data.get("mode") or "").lower()
                    if mode in sta_modes:
                        candidates.append((ifname, iface_data))
        except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
            _LOGGER.debug("iwinfo/info unavailable for STA detection")

        for ifname, iface_data in candidates:
            own_mac = ""
            try:
                dev = await self._call(
                    UBUS_DEVICE_OBJECT, UBUS_DEVICE_STATUS, {"name": ifname}
                )
                if isinstance(dev, dict):
                    own_mac = (dev.get("macaddr") or "").upper()
            except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
                pass
            result.append(
                {
                    "ifname": ifname,
                    "mode": iface_data.get("mode"),
                    "ssid": iface_data.get("ssid", ""),
                    "bssid": (iface_data.get("bssid") or "").upper(),
                    "mac": own_mac,
                    "signal": iface_data.get("signal"),
                }
            )

        if result:
            _LOGGER.debug(
                "STA interfaces (iwinfo): %s",
                [(r["ifname"], r["mode"], r["mac"]) for r in result],
            )
            return result

        # --- Step 2: UCI fallback (no MAC, mode-only) --------------------
        try:
            values = await self.get_uci_wireless()
        except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
            return []
        if not isinstance(values, dict):
            return []
        for section_name, section_data in values.items():
            if not isinstance(section_data, dict):
                continue
            if section_data.get(".type") != "wifi-iface":
                continue
            mode_uci = (section_data.get("mode") or "").lower()
            if mode_uci not in sta_modes:
                continue
            # Skip disabled wifi-ifaces — a leftover/disabled sta or mesh entry
            # is not an active uplink and must not flip a wired AP to wireless
            # in topology_mesh's repeater override.
            if str(section_data.get("disabled", "0")).lower() in ("1", "true"):
                continue
            entry = {
                "ifname": section_name,
                "mode": mode_uci,
                "ssid": section_data.get("ssid", ""),
                "bssid": (section_data.get("bssid") or "").upper(),
                "mac": "",
                "signal": None,
            }
            if mode_uci in MESH_IFACE_MODES:
                # the kernel name of a mesh interface (UCI ``ifname``; empty:
                # OpenWrt names it, see get_mesh_peers)
                device = section_data.get("ifname")
                entry["device"] = device if isinstance(device, str) else ""
            result.append(entry)
        if result:
            _LOGGER.debug(
                "STA interfaces (UCI fallback): %s",
                [(r["ifname"], r["mode"]) for r in result],
            )
        return result

    async def get_mesh_peers(
        self, sta_interfaces: list[dict[str, Any]] | None
    ) -> list[dict[str, Any]]:
        """Established 802.11s mesh peers of the router's mesh interfaces.

        Only routers with a mesh interface in ``sta_interfaces`` (from
        :meth:`get_sta_interface_details`) are asked, at most every
        MESH_PEERS_REFRESH_INTERVAL seconds (the last answer in between).
        Per mesh interface ``iwinfo assoclist`` (peers whose ``mesh plink``
        is ``ESTAB``) and, when the STA details carry no MAC,
        ``network.device status`` (the interface's own MAC, what the peer
        sees). The kernel name comes from iwinfo or the UCI ``ifname``
        option; without one, ``iwinfo devices`` once and the names
        OpenWrt gives a mesh interface (``phyN-meshM``). A failing
        interface is skipped. All read only, rights of ACL v1.

        Returns:
            ``[{"ifname": kernel name, "mac": own MAC or "", "peers":
            [peer MAC, ...]}]`` (MACs lower case); ``[]`` without a mesh
            interface.
        """
        mesh = [
            sta
            for sta in sta_interfaces or []
            if isinstance(sta, dict)
            and str(sta.get("mode") or "").strip().lower() in MESH_IFACE_MODES
        ]
        self._has_mesh = bool(mesh)
        if not mesh:
            self._mesh_peers_at = None
            self._mesh_peers_cache = []
            return []
        now = time.monotonic()
        if (
            self._mesh_peers_at is not None
            and now - self._mesh_peers_at < MESH_PEERS_REFRESH_INTERVAL
        ):
            return [{**i, "peers": list(i["peers"])} for i in self._mesh_peers_cache]
        self._mesh_peers_at = now
        previous = self._mesh_peers_cache
        names: dict[str, str] = {}  # kernel name -> own MAC from the details
        unnamed = False
        for sta in mesh:
            name = sta.get("device") if "device" in sta else sta.get("ifname")
            if isinstance(name, str) and name:
                mac = sta.get("mac")
                names[name] = mac.strip().lower() if isinstance(mac, str) else ""
            else:
                unnamed = True
        if unnamed:
            try:
                listing = await self._call(UBUS_IWINFO_OBJECT, "devices", {})
            except (
                OpenWrtMethodNotFoundError,
                OpenWrtResponseError,
                OpenWrtTimeoutError,
            ) as err:
                _LOGGER.debug("iwinfo devices unavailable for mesh peers: %s", err)
                listing = None
            devices = listing.get("devices") if isinstance(listing, dict) else None
            for device in devices if isinstance(devices, list) else []:
                if isinstance(device, str) and re.match(MESH_DEVICE_NAME_RE, device):
                    names.setdefault(device, "")
        result: list[dict[str, Any]] = []
        for name, own in sorted(names.items()):
            try:
                answer = await self._call(
                    UBUS_IWINFO_OBJECT, UBUS_IWINFO_ASSOCLIST, {"device": name}
                )
                if not own:
                    dev = await self._call(
                        UBUS_DEVICE_OBJECT, UBUS_DEVICE_STATUS, {"name": name}
                    )
                    mac = dev.get("macaddr") if isinstance(dev, dict) else None
                    own = mac.strip().lower() if isinstance(mac, str) else ""
            except (
                OpenWrtMethodNotFoundError,
                OpenWrtResponseError,
                OpenWrtTimeoutError,
            ) as err:
                _LOGGER.debug("Mesh peers of %s unavailable: %s", name, err)
                continue
            rows = answer.get("results") if isinstance(answer, dict) else None
            peers = sorted(
                {
                    row["mac"].strip().lower()
                    for row in (rows if isinstance(rows, list) else [])
                    if isinstance(row, dict)
                    and isinstance(row.get("mac"), str)
                    and str(row.get("mesh plink") or "").upper() == "ESTAB"
                }
            )
            result.append({"ifname": name, "mac": own, "peers": peers})
        if names and not result:
            # every interface failed: the last answer stays (review P3-1);
            # asked again after the interval, not every poll
            result = previous
        self._mesh_peers_cache = result
        _LOGGER.debug(
            "Mesh peers: %s", [(i["ifname"], len(i["peers"])) for i in result]
        )
        return [{**i, "peers": list(i["peers"])} for i in result]

    async def _iwinfo_info_by_device(self) -> dict[str, Any]:
        """``iwinfo info`` of every wireless device, keyed by device name.

        Since 1.49.2 only the STA detection uses it, and only with WiFi RF on
        (``wifi_rf_sta_detail``); get_wifi_status() makes the 1.47.1 call
        again so that the Wi-Fi switches keep their UCI-section unique_ids.

        rpcd's iwinfo plugin needs a ``device``: ``iwinfo info {}`` answers
        UBUS_STATUS_INVALID_ARGUMENT ("Invalid argument"). So the devices are
        enumerated with ``iwinfo devices`` and asked one by one; a device that
        fails is skipped. MethodNotFound/response errors of the enumeration
        propagate like the old single call did.
        """
        listing = await self._call(UBUS_IWINFO_OBJECT, "devices", {})
        devices = listing.get("devices") if isinstance(listing, dict) else None
        result: dict[str, Any] = {}
        for device in devices if isinstance(devices, list) else []:
            if not isinstance(device, str) or not device:
                continue
            try:
                info = await self._call(
                    UBUS_IWINFO_OBJECT, UBUS_IWINFO_INFO, {"device": device}
                )
            except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
                _LOGGER.debug("iwinfo/info unavailable for %s", device)
                continue
            if isinstance(info, dict):
                result[device] = info
        return result

    async def get_connected_clients(
        self,
        leases: dict[str, dict[str, str]] | None = None,
        radios: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        """Return a list of currently associated WiFi clients.

        Calls:
            iwinfo assoclist  (once per discovered radio interface)

        Args:
            leases: Pre-fetched DHCP lease dict (MAC → {ip, hostname}).
                    If provided, skips a second get_dhcp_leases() call.
                    If None, fetches leases internally.
            radios: Pre-fetched radio list from get_wifi_status().
                    If provided, skips a second get_wifi_status() call.
                    If None, fetches radios internally.

        Returns:
            List of client dicts with keys defined by CLIENT_KEY_* constants.
        """
        # Use pre-fetched radios if available to avoid a redundant WiFi API call
        if radios is None:
            radios = await self.get_wifi_status()
        clients: list[dict[str, Any]] = []

        # Build SSID lookup: ifname → ssid (from radio descriptors)
        ifname_to_ssid: dict[str, str] = {
            r.get(RADIO_KEY_IFNAME, ""): r.get(RADIO_KEY_SSID, "")
            for r in radios
            if r.get(RADIO_KEY_IFNAME)
        }

        # Discover hostapd interfaces — try methods in order of reliability.
        # The result is cached in self._hostapd_ifaces and re-discovered when a
        # radio reports a kernel AP ifname the cache does not know (an SSID was
        # switched on), after a Wi-Fi change through this integration (cache
        # invalidated) and otherwise every HOSTAPD_REDISCOVER_INTERVAL, so a
        # list that was empty or incomplete at setup does not stick until the
        # next reload (it did before v1.38.5).
        hostapd_ifnames: list[str] = []
        now = time.monotonic()
        cached = self._hostapd_ifaces
        discovery_failed = False
        # Kernel AP ifnames from the radios. The parsers speak different
        # vocabularies (netifd "ap"/"sta"/"mesh", iwinfo "Master"/"Client"/
        # "Mesh Point"), so known non-AP modes are excluded rather than "ap"
        # required; UCI section names (flagged) are no kernel ifnames.
        radio_ap_ifnames = {
            r.get(RADIO_KEY_IFNAME)
            for r in radios
            if r.get(RADIO_KEY_IFNAME)
            and not r.get(RADIO_KEY_IFNAME_IS_SECTION)
            and str(r.get(RADIO_KEY_MODE) or "").lower() not in _NON_AP_MODES
        }
        newly_reported = radio_ap_ifnames - self._hostapd_radio_ifnames_last
        self._hostapd_radio_ifnames_last = set(radio_ap_ifnames)
        use_cache = (
            cached is not None
            and now - self._hostapd_ifaces_at < HOSTAPD_REDISCOVER_INTERVAL
            and (
                self._hostapd_changed_at is None
                or self._hostapd_ifaces_at - self._hostapd_changed_at
                >= HOSTAPD_SETTLE_S
            )
            and not (newly_reported - set(cached))
        )

        if use_cache:
            # Use cached result from previous poll
            hostapd_ifnames = list(cached)
        else:
            # Method 1: iwinfo/devices (OpenWrt 21+/25) — physical ifnames like phy0-ap0
            try:
                devices_result = await self._call(UBUS_IWINFO_OBJECT, "devices", {})
                hostapd_ifnames = devices_result.get("devices", [])
                if hostapd_ifnames:
                    _LOGGER.debug("iwinfo/devices: %s", hostapd_ifnames)
            except (OpenWrtMethodNotFoundError, OpenWrtResponseError) as err:
                # MethodNotFound = no iwinfo (legitimate); a response error is
                # a failed discovery, not an empty router.
                discovery_failed = isinstance(err, OpenWrtResponseError)
                _LOGGER.debug("iwinfo/devices not available: %s", err)

            # Method 2: probe known naming patterns (OpenWrt 23+/25 uses phy<N>-ap<M>)
            # Only runs once — result cached immediately after.
            if not hostapd_ifnames:
                probe_candidates = [
                    f"phy{phy}-ap{ap}" for phy in range(4) for ap in range(4)
                ] + [f"wlan{n}" for n in range(4)]
                found: list[str] = []
                acl_blocked_candidates: list[str] = []
                for candidate in probe_candidates:
                    try:
                        await self._call(f"hostapd.{candidate}", "get_clients", {})
                        found.append(candidate)
                        # Get SSID while we're here
                        try:
                            status = await self._call(
                                f"hostapd.{candidate}", "get_status", {}
                            )
                            ssid = status.get("ssid", "")
                            if ssid:
                                ifname_to_ssid[candidate] = ssid
                        except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
                            pass
                    except (
                        OpenWrtMethodNotFoundError,
                        OpenWrtResponseError,
                    ) as probe_err:
                        if isinstance(probe_err, OpenWrtResponseError):
                            discovery_failed = True
                        # Distinguish ACL-blocked (object exists) from not-found
                        if "access denied" in str(probe_err).lower():
                            acl_blocked_candidates.append(candidate)
                if found:
                    hostapd_ifnames = found
                    _LOGGER.debug(
                        "Discovered hostapd interfaces via probing: %s", found
                    )
                elif acl_blocked_candidates:
                    # rpcd ACL blocks get_clients — interface names are still valid,
                    # use SSH to fetch client data each poll.
                    hostapd_ifnames = acl_blocked_candidates
                    self._hostapd_acl_blocked = True
                    _LOGGER.warning(
                        "hostapd.*/get_clients blocked by rpcd ACL — using SSH fallback "
                        "for client counting. Interfaces: %s. "
                        "Fix: add get_clients/get_status to /usr/share/rpcd/acl.d/",
                        acl_blocked_candidates,
                    )

            # Method 3: UCI radio ifnames (last resort, may be wrong on OpenWrt 25)
            if not hostapd_ifnames:
                hostapd_ifnames = [k for k in ifname_to_ssid if k]
                if hostapd_ifnames:
                    _LOGGER.debug(
                        "Using UCI radio ifnames as hostapd candidates: %s",
                        hostapd_ifnames,
                    )

            # Cache the result (even if empty) to avoid re-probing every poll.
            # A re-discovery that FAILED (rpcd answered with an error) keeps
            # the previous list; a legitimately empty one (all SSIDs off,
            # `wifi down`) replaces it. Both are tried again after
            # HOSTAPD_REDISCOVER_INTERVAL.
            if not hostapd_ifnames and cached and discovery_failed:
                _LOGGER.debug(
                    "hostapd re-discovery on %s failed, keeping %s",
                    self._host,
                    cached,
                )
                hostapd_ifnames = list(cached)
            self._hostapd_ifaces = hostapd_ifnames
            self._hostapd_ifaces_at = now

        # Build ifname→ssid map for any hostapd interfaces not yet known
        # Try hostapd.*/get_status first (works even without iwinfo ACL), then iwinfo/info
        for ifname in hostapd_ifnames:
            if ifname in ifname_to_ssid:
                continue
            # Try hostapd get_status (reliable on OpenWrt 25)
            try:
                status = await self._call(f"hostapd.{ifname}", "get_status", {})
                ifname_to_ssid[ifname] = status.get("ssid", "")
                continue
            except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
                pass
            # Fallback: iwinfo/info
            try:
                info = await self._call(
                    UBUS_IWINFO_OBJECT, UBUS_IWINFO_INFO, {"device": ifname}
                )
                ifname_to_ssid[ifname] = info.get("ssid", "")
                continue
            except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
                pass
            # Last fallback: luci-rpc/getWirelessDevices (builds ifname→ssid cache once)
            ssid_from_luci = await self._get_ssid_from_luci_rpc(ifname)
            ifname_to_ssid[ifname] = ssid_from_luci

        # When rpcd ACL blocks hostapd.*/get_clients, use SSH to query ubus directly.
        if self._hostapd_acl_blocked and hostapd_ifnames:
            self._ssh_fallback_used = True
            try:
                ssh_clients = await self._get_clients_via_ssh(
                    hostapd_ifnames, ifname_to_ssid, leases
                )
                if ssh_clients is not None:
                    self._enrich_client_metadata(ssh_clients)
                    return ssh_clients
            except Exception as ssh_err:  # noqa: BLE001
                _LOGGER.debug("SSH client fallback failed: %s", ssh_err)

        # Primary: hostapd.*/get_clients — returns {clients: {mac: {signal, ...}}}
        # Preferred in OpenWrt 21+/25; more reliable than iwinfo/assoclist
        seen_macs: set[str] = set()
        for ifname in hostapd_ifnames:
            ssid = ifname_to_ssid.get(ifname, "")
            try:
                result = await self._call(f"hostapd.{ifname}", "get_clients", {})
                hostapd_clients: dict[str, Any] = result.get("clients", {})
                for mac_raw, sta_data in hostapd_clients.items():
                    mac = mac_raw.upper()
                    if mac in seen_macs:
                        continue
                    seen_macs.add(mac)
                    sta = sta_data if isinstance(sta_data, dict) else {}
                    signal = sta.get("signal", 0)
                    connected_time = sta.get("connected_time", 0) or 0
                    # Current link rate (P4, kept for the network
                    # intelligence; unit as hostapd reports it, not checked
                    # live). Momentary values only, see plan 2.12.
                    rate = sta.get("rate")
                    rate = rate if isinstance(rate, dict) else {}
                    # WiFi RF Intelligence (1.48.0): cumulative airtime (us)
                    # of this answer, for the airtime share per radio.
                    airtime = sta.get("airtime")
                    airtime = airtime if isinstance(airtime, dict) else {}
                    clients.append(
                        {
                            CLIENT_KEY_MAC: mac,
                            CLIENT_KEY_IP: "",
                            CLIENT_KEY_HOSTNAME: "",
                            CLIENT_KEY_SIGNAL: signal,
                            CLIENT_KEY_SSID: ssid,
                            CLIENT_KEY_RADIO: ifname,
                            CLIENT_KEY_CONNECTED_SINCE: connected_time,
                            "rx_bytes": (sta.get("bytes") or {}).get("rx")
                            or sta.get("rx_bytes"),
                            "tx_bytes": (sta.get("bytes") or {}).get("tx")
                            or sta.get("tx_bytes"),
                            "rx_rate": rate.get("rx"),
                            "tx_rate": rate.get("tx"),
                            "airtime_rx": airtime.get("rx"),
                            "airtime_tx": airtime.get("tx"),
                        }
                    )
                    if sta.get("authorized") is False:
                        # tries to join, e.g. with an old password
                        clients[-1][CLIENT_KEY_UNAUTHORIZED] = True
                _LOGGER.debug(
                    "hostapd.%s/get_clients: %d clients (ssid=%s)",
                    ifname,
                    len(hostapd_clients),
                    ssid,
                )
            except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
                # Fallback: iwinfo/assoclist for this interface
                try:
                    result = await self._call(
                        UBUS_IWINFO_OBJECT,
                        UBUS_IWINFO_ASSOCLIST,
                        {"device": ifname},
                    )
                    assocs: list[dict[str, Any]] = result.get("results", [])
                    for assoc in assocs:
                        mac = assoc.get("mac", "").upper()
                        if not mac or mac in seen_macs:
                            continue
                        seen_macs.add(mac)
                        clients.append(
                            {
                                CLIENT_KEY_MAC: mac,
                                CLIENT_KEY_IP: "",
                                CLIENT_KEY_HOSTNAME: "",
                                CLIENT_KEY_SIGNAL: assoc.get("signal", 0),
                                CLIENT_KEY_SSID: ssid,
                                CLIENT_KEY_RADIO: ifname,
                            }
                        )
                except (OpenWrtMethodNotFoundError, OpenWrtResponseError) as err:
                    _LOGGER.debug("Failed to get clients for %s: %s", ifname, err)

        # Enrich with IP / hostname – use pre-fetched leases to avoid a second
        # file/read call when the coordinator has already fetched them.
        clients = await self._enrich_clients_with_ip(clients, leases=leases)
        self._enrich_client_metadata(clients)
        return clients

    def _enrich_client_metadata(self, clients: list[dict[str, Any]]) -> None:
        """Attach vendor / connection-type / confidence / web_url to WiFi clients.

        Every client here comes from hostapd or iwinfo association data, so its
        connection type is unambiguously ``wireless`` — a MAC also appearing in
        the bridge FDB must NOT flip it to ``wired``. The coordinator/topology
        layer may later re-tag a client as ``router_uplink`` once cross-router
        identity is known; that reclassification is intentionally NOT done here.
        """
        for client in clients:
            client.setdefault(CLIENT_KEY_CONNECTION_TYPE, CONNECTION_TYPE_WIRELESS)
            mac = client.get(CLIENT_KEY_MAC, "")
            random_mac = is_locally_administered(mac)
            client[CLIENT_KEY_RANDOM_MAC] = random_mac
            if random_mac:
                # A randomised MAC has no manufacturer; any OUI hit is wrong.
                client[CLIENT_KEY_VENDOR] = None
            elif CLIENT_KEY_VENDOR not in client:
                client[CLIENT_KEY_VENDOR] = oui.lookup_vendor(mac)
            # hostapd association is more authoritative than iwinfo assoclist.
            radio = client.get(CLIENT_KEY_RADIO, "")
            client.setdefault(
                CLIENT_KEY_SOURCE,
                SOURCE_HOSTAPD if radio else SOURCE_IWINFO,
            )
            client.setdefault(
                CLIENT_KEY_CONFIDENCE,
                CONFIDENCE_HIGH if radio else CONFIDENCE_MEDIUM,
            )
            ip = client.get(CLIENT_KEY_IP)
            if ip and CLIENT_KEY_WEB_URL not in client:
                client[CLIENT_KEY_WEB_URL] = f"http://{ip}"

    def _invalidate_hostapd_cache(self) -> None:
        """Forget the hostapd interface list after a Wi-Fi change.

        Switching an SSID on or off (or a reload) changes which hostapd
        objects exist; the next poll re-discovers them instead of serving the
        pre-change list for up to HOSTAPD_REDISCOVER_INTERVAL. Until
        HOSTAPD_SETTLE_S after the change every poll asks again.
        """
        self._hostapd_changed_at = time.monotonic()
        self._hostapd_ifaces = None
        self._hostapd_ifaces_at = 0.0
        self._hostapd_radio_ifnames_last = set()

    async def set_wifi_state(self, uci_section: str, enabled: bool) -> bool:
        """Enable or disable a WiFi interface via UCI or SSH fallback.

        Sets uci wireless.<section>.disabled = 0|1 then commits.
        If ubus UCI is blocked (ACL-restricted router), falls back to SSH script.

        Args:
            uci_section: UCI section name (e.g. 'default_radio0').
            enabled: True to enable, False to disable.

        Returns:
            True on success.

        Raises:
            OpenWrtMethodNotFoundError: If UCI is not available.
            UpdateFailed: If the operation fails.
        """
        disabled_value = "0" if enabled else "1"
        action = "enable" if enabled else "disable"
        # Before the calls: the radio can drop its clients while they run.
        self.wifi_actions["set_wifi_state"] = time.time()
        if self._has_mesh:
            await self._async_watch_silent_radio()
        _LOGGER.info(
            "Setting WiFi section %s %s (disabled=%s)",
            uci_section,
            action,
            disabled_value,
        )

        # Step 1: Stage UCI change
        staged = False
        set_err: Exception | None = None
        change = {
            "config": "wireless",
            "section": uci_section,
            "values": {"disabled": disabled_value},
        }
        try:
            await self._call(UBUS_UCI_OBJECT, UBUS_UCI_SET, change)
            staged = True
            staged_in = self._token
            _LOGGER.debug(
                "UCI set staged for %s (disabled=%s)", uci_section, disabled_value
            )
        except (
            OpenWrtMethodNotFoundError,
            OpenWrtResponseError,
            OpenWrtTimeoutError,
            OpenWrtConnectionError,
        ) as err:
            set_err = err
            _LOGGER.debug("UCI set failed for %s: %s", uci_section, err)

        # Step 2: Commit — or try alternative apply paths
        if staged:
            try:
                await self._call(
                    UBUS_UCI_OBJECT, UBUS_UCI_COMMIT, {"config": "wireless"}
                )
                _LOGGER.debug("UCI commit successful")
            except (
                OpenWrtMethodNotFoundError,
                OpenWrtAuthError,
                OpenWrtResponseError,
                OpenWrtTimeoutError,
                OpenWrtConnectionError,
            ) as commit_err:
                if _is_permission_denied(commit_err):
                    _LOGGER.warning(
                        "uci/commit blocked — trying uci/apply fallback for %s: %s",
                        uci_section,
                        commit_err,
                    )
                    # Fallback 1: uci/apply — same effect as commit but separate ACL entry
                    try:
                        if self._token != staged_in:
                            # The first refusal logs in again, and rpcd stages
                            # per session: the new one has nothing to apply and
                            # would answer "no data", which reads like success.
                            await self._call(UBUS_UCI_OBJECT, UBUS_UCI_SET, change)
                        await self._call(
                            UBUS_UCI_OBJECT,
                            "apply",
                            {"rollback": False, "timeout": 0},
                            retry_on_auth=False,  # a new login loses the change
                        )
                        _LOGGER.info(
                            "WiFi section %s %s via uci/apply", uci_section, action
                        )
                        self._invalidate_hostapd_cache()
                        return True
                    except (
                        OpenWrtMethodNotFoundError,
                        OpenWrtAuthError,
                        OpenWrtResponseError,
                        OpenWrtTimeoutError,
                    ):
                        _LOGGER.debug("uci/apply also blocked")

                    await self._revert_staged_wireless()
                    set_err = commit_err  # surface commit error in final message
                else:
                    _LOGGER.error(
                        "UCI commit failed for %s: %s", uci_section, commit_err
                    )
                    await self._revert_staged_wireless()
                    raise OpenWrtResponseError(
                        f"Failed to {action} WiFi section {uci_section}: {commit_err}"
                    ) from commit_err
            else:
                # The commit already applies the change: rpcd emits config.change
                # and procd re-applies wireless. network.reload is best effort, so
                # its failure must not turn a successful switch into an error.
                try:
                    await self.reload_wifi(applied_by_commit=True)
                except (
                    OpenWrtAuthError,
                    OpenWrtResponseError,
                    OpenWrtTimeoutError,
                    OpenWrtConnectionError,
                ) as reload_err:
                    _LOGGER.debug(
                        "network.reload after commit on %s failed (non-fatal): %s",
                        self._host,
                        reload_err,
                    )
                _LOGGER.info("WiFi section %s %s successfully", uci_section, action)
                self._invalidate_hostapd_cache()
                return True

        # Fallback 2: SSH (works even when rpcd ACL blocks uci/commit)
        try:
            applied = await self._set_wifi_state_ssh(uci_section, enabled)
            if applied:
                self._invalidate_hostapd_cache()
            return applied
        except Exception as ssh_err:  # noqa: BLE001
            _LOGGER.debug("SSH fallback failed: %s", ssh_err)

        root_err = set_err or Exception("uci/set and uci/commit both blocked")
        raise OpenWrtResponseError(
            f"Cannot {action} WiFi section '{uci_section}': rpcd ACL blocks uci/commit "
            f"and SSH fallback is unavailable. "
            f"Fix: add 'uci commit wireless' permission to the rpcd ACL for this user."
        ) from root_err

    async def _async_watch_silent_radio(self) -> None:
        """Let the router watch its own radios during a change; never raise.

        With a mesh on the same radio an access point that comes back can stay
        silent although hostapd calls it ENABLED (seen on a real router on
        2026-12-28). Only the router itself can look and help in time: over
        the mesh Home Assistant may not reach it. Needs SSH; without it the
        network is switched all the same.
        """
        try:
            rc, _out, _err = await self._asyncssh_run(
                wifi_pass_shell.wake_command(), timeout=10.0, binary=False
            )
        except Exception as err:  # noqa: BLE001 - only a safety net
            _LOGGER.debug("No watch over the radios: %s", type(err).__name__)
            return
        if rc != 0:
            _LOGGER.debug("No watch over the radios of %s (rc=%s)", self._host, rc)

    async def _revert_staged_wireless(self) -> None:
        """Drop the wireless changes staged in this rpcd session; never raise.

        After a refused or failed commit the ``uci set`` stays staged, and
        every ``uci get`` of the session returns the staged value: HA would
        show the Wi-Fi switch in the state that was never applied.
        """
        try:
            await self._call(UBUS_UCI_OBJECT, "revert", {"config": "wireless"})
            _LOGGER.debug("Reverted staged UCI change for wireless")
        except Exception as err:  # noqa: BLE001 - the commit error is the one to raise
            _LOGGER.warning(
                "uci revert of the staged wireless change on %s failed: %s",
                self._host,
                err,
            )

    async def _asyncssh_get_connection(
        self, password: str | None
    ) -> asyncssh.SSHClientConnection:
        """Return the per-instance SSH connection, opening it when needed.

        ``password=None`` selects key-auth (asyncssh falls back to the default
        ``~/.ssh`` client keys / agent). Once an admin has confirmed the
        router's host key, only that key is accepted: another one ends the
        handshake before a password is sent. Without a confirmed key the
        host key is not checked, as in earlier releases.

        NOTE: no ``port=`` — SSH is port 22; ``self._port`` is the ubus HTTP port.
        """
        async with self._ssh_conn_lock:
            conn = self._ssh_conn
            if conn is not None and not conn.is_closed():
                return conn
            self._ssh_conn = None
            pin = self.ssh_pin_source() if self.ssh_pin_source is not None else None
            if pin is not None:
                conn = await self._asyncssh_connect_pinned(password, pin)
            else:
                conn = await asyncssh.connect(
                    self._host,
                    username=self._username,
                    password=password,
                    known_hosts=None,
                    connect_timeout=SSH_CONNECT_TIMEOUT,
                )
            self._ssh_conn = conn
            return conn

    async def _asyncssh_connect_pinned(
        self, password: str | None, pin: HostKeyPin
    ) -> asyncssh.SSHClientConnection:
        """Shared connection to a router whose host key is confirmed.

        A refusal surfaces as ConnectionError, which :meth:`_asyncssh_run`
        reports like any failed SSH connection; there is no unchecked retry.
        """
        try:
            client = _PinningSSHClient(pin.to_key())
            return await _pinned_connect(self, password, client)
        except (asyncssh.HostKeyNotVerifiable, asyncssh.KeyExchangeFailed) as err:
            presented = _fingerprint(client.presented_key)
            if self.ssh_pin_mismatch is not None:
                self.ssh_pin_mismatch(pin.fingerprint, presented)
            raise ConnectionError(
                "SSH host key differs from the confirmed one"
            ) from err
        except OpenWrtHostKeyError as err:
            raise ConnectionError(f"SSH host key check: {err.reason}") from err

    async def _asyncssh_drop_connection(self) -> None:
        """Close and forget the per-instance SSH connection (best effort)."""
        conn, self._ssh_conn = self._ssh_conn, None
        if conn is None:
            return
        with contextlib.suppress(Exception):
            conn.close()
        with contextlib.suppress(Exception):
            await asyncio.wait_for(conn.wait_closed(), timeout=2.0)

    async def _asyncssh_request_release(self) -> None:
        """Drop the connection now, or once the last running command is done.

        Closing under a running command would end it without an exit status
        (dropbear sends the remote shell SIGHUP), so a release while a
        switch/button/ACL command shares the connection is deferred.
        """
        if self._ssh_inflight > 0:
            self._ssh_release_pending = True
            return
        self._ssh_release_pending = False
        await self._asyncssh_drop_connection()

    async def async_release_ssh(self) -> None:
        """Close the SSH connection kept open during a poll.

        Called by the coordinator at the end of every poll (also after a
        failed one), so the router only holds an SSH session while commands
        actually run. Safe to call when no connection is open; a command
        still running keeps the connection until it has finished.
        """
        await self._asyncssh_request_release()

    async def _asyncssh_exec_once(
        self, remote_cmd: str, password: str | None, data: bytes | None = None
    ) -> asyncssh.SSHCompletedProcess:
        """Run one command on the shared connection.

        Every command of a poll reuses one connection (one login per poll
        instead of one per command). When the server closed it meanwhile the
        command is retried once on a fresh connection. ``encoding=None``
        returns stdout/stderr as raw bytes for both text and binary callers;
        decoding happens centrally in :meth:`_asyncssh_run`. ``data`` is the
        command's standard input.
        """
        more: dict[str, Any] = {} if data is None else {"input": data}
        self._ssh_inflight += 1
        try:
            conn = await self._asyncssh_get_connection(password)
            try:
                return await conn.run(remote_cmd, check=False, encoding=None, **more)
            except (asyncssh.ChannelOpenError, asyncssh.ConnectionLost, OSError) as err:
                _LOGGER.debug(
                    "SSH connection to %s unusable (%s) — reconnecting once",
                    self._host,
                    err,
                )
                await self._asyncssh_drop_connection()
                conn = await self._asyncssh_get_connection(password)
                return await conn.run(remote_cmd, check=False, encoding=None, **more)
        finally:
            self._ssh_inflight -= 1
            if self._ssh_inflight == 0 and self._ssh_release_pending:
                self._ssh_release_pending = False
                await self._asyncssh_drop_connection()

    async def _asyncssh_run(
        self,
        remote_cmd: str,
        *,
        timeout: float,
        binary: bool = False,
        data: bytes | None = None,
    ) -> tuple[int, str | bytes, bytes]:
        """Run a remote command over asyncssh; mirror ``_safe_subprocess_exec``.

        Returns the same ``(rc, stdout, stderr)`` tuple shape and reuses the
        ``SUBPROCESS_RC_*`` sentinels, so every existing SSH call site keeps its
        rc/stderr handling unchanged. Two attempts: password-auth first, then —
        on ``PermissionDenied`` — key-auth (``self._ssh_use_key``).

        The password is passed only as the asyncssh ``password=`` kwarg — never
        in argv, an env-var or a log line, so it cannot leak into
        ``/proc/<pid>/cmdline`` (which the previous subprocess-based transport
        had to guard against explicitly).
        """
        if self._closing:
            return (SUBPROCESS_RC_FAILED_TO_SPAWN, b"" if binary else "", b"closing")
        for _attempt in range(2):
            password = None if self._ssh_use_key else self._password
            try:
                result = await asyncio.wait_for(
                    self._asyncssh_exec_once(remote_cmd, password)
                    if data is None
                    else self._asyncssh_exec_once(remote_cmd, password, data),
                    timeout=timeout,
                )
            except TimeoutError:
                # MUST precede the OSError catch — TimeoutError subclasses OSError.
                # The remote command may still be running on a half-used
                # channel: drop the shared connection (once no other command
                # is using it) so the next command starts clean.
                await self._asyncssh_request_release()
                return (SUBPROCESS_RC_TIMEOUT, b"" if binary else "", b"timeout")
            except asyncssh.PermissionDenied:
                if not self._ssh_use_key:
                    _LOGGER.debug("SSH password-auth denied, switching to key-auth")
                    self._ssh_use_key = True
                    continue
                return (255, b"" if binary else "", b"Permission denied")
            except (OSError, asyncssh.Error) as err:
                _LOGGER.debug("SSH connection to %s failed: %s", self._host, err)
                return (
                    SUBPROCESS_RC_FAILED_TO_SPAWN,
                    b"" if binary else "",
                    str(err).encode(errors="replace"),
                )
            # No exit status = the channel was closed under the command
            # (connection dropped, remote killed by a signal): never report
            # that as success, the output may be truncated.
            rc = (
                result.exit_status
                if result.exit_status is not None
                else SUBPROCESS_RC_FAILED_TO_SPAWN
            )
            stdout_b = result.stdout or b""
            stderr_b = result.stderr or b""
            return (
                rc,
                stdout_b if binary else stdout_b.decode(errors="replace"),
                stderr_b,
            )
        return (SUBPROCESS_RC_FAILED_TO_SPAWN, b"" if binary else "", b"")

    async def _run_ssh(self, remote_cmd: str, timeout: float = 10.0) -> str | None:
        """Run a remote SSH command and return stdout. Auto-detects key vs. password auth.

        Transport is pure-Python asyncssh (:meth:`_asyncssh_run`) — no sshpass or
        ssh binary on the HA host required.
        """
        rc, stdout, _stderr = await self._asyncssh_run(
            remote_cmd, timeout=timeout, binary=False
        )
        if rc < 0:
            # timeout / connection-failure — already logged inside the transport
            return None
        # Return stdout even on non-zero exit (partial output is still useful).
        # None on empty output is a contract: acl_provisioning detects a
        # successful SSH deploy via a stdout marker.
        out = stdout
        return out if out.strip() else None

    async def _run_ssh_binary(
        self, remote_cmd: str, timeout: float = 10.0
    ) -> bytes | None:
        """Run a remote SSH command and return raw stdout bytes.

        Binary variant of :meth:`_run_ssh` for outputs that contain NUL bytes
        or otherwise must not be UTF-8-decoded — currently used to read
        ``/sys/class/net/br-lan/brforward`` which is a packed 8-byte-record
        binary stream.

        Returns:
            stdout bytes, or ``None`` on timeout / connection-failure / empty output.
        """
        rc, stdout, _stderr = await self._asyncssh_run(
            remote_cmd, timeout=timeout, binary=True
        )
        if rc < 0:
            return None
        assert isinstance(stdout, bytes)
        return stdout if stdout else None

    async def _run_ssh_detached(
        self, remote_cmd: str, timeout: float = 10.0
    ) -> tuple[int, str, bytes]:
        """Run a fire-and-forget SSH command (e.g. ``opkg update`` via ``nohup``).

        Same return shape as :func:`_safe_subprocess_exec` but always wrapped
        with redirections that detach the remote process from the SSH session,
        so the SSH connection can close while the remote command keeps running
        on the router.

        The remote command is wrapped as::

            nohup sh -c <quoted_remote_cmd> </dev/null >/dev/null 2>&1 &

        where ``<quoted_remote_cmd>`` is produced by :func:`shlex.quote` so
        single-quotes inside ``remote_cmd`` (e.g. ``grep -v -E '^addon-...'``)
        do not break the surrounding quoting and inject shell tokens.

        ``</dev/null`` is critical — without it, OpenWrt's ``procd`` kills the
        child process group when the controlling sshd exits, and the local
        ``proc.communicate()`` will block waiting for the inherited stdout
        pipe.  ``nohup`` + ``&`` gives us SIGHUP-immunity + immediate return.

        If the caller needs to capture the remote output, they should embed
        their own redirection in ``remote_cmd``, e.g.::

            self._run_ssh_detached("opkg update > /tmp/opkg.log 2>&1")
        """
        # shlex.quote emits a single-quoted token with embedded quotes safely
        # escaped (e.g. "a'b" -> "'a'\"'\"'b'") so the remote bash sees
        # remote_cmd as exactly one argument to `sh -c`.
        quoted = shlex.quote(remote_cmd)
        wrapped = f"nohup sh -c {quoted} </dev/null >/dev/null 2>&1 &"
        rc, stdout, stderr = await self._asyncssh_run(
            wrapped, timeout=timeout, binary=False
        )
        out = stdout
        return rc, out, stderr

    # ------------------------------------------------------------------
    # F5 Aggregator (v1.18.0 — SKELETON ONLY, disabled by default)
    # ------------------------------------------------------------------
    # Goal: collapse the 8–15 SSH subprocesses spawned per poll cycle (when
    # rpcd ACL forces fallback) into ONE remote shell invocation that bundles
    # all data into a single JSON response.
    #
    # Architecture (planned for v1.19.0):
    #   1. /root/ha-collect.sh on the router (deployed analogously to the
    #      existing ha-system-metrics.sh) emits a JSON document with:
    #        - "_v":            "1.18.0"   (AGGREGATOR_SCHEMA_VERSION)
    #        - "uptime":        int        (from /proc/uptime)
    #        - "load":          [f, f, f]  (from /proc/loadavg)
    #        - "memory":        {...}      (from /proc/meminfo)
    #        - "wan":           {...}      (statistics + iproute output)
    #        - "wifi":          {...}      (uci show wireless)
    #        - "clients":       [...]      (ubus hostapd.* OR iw fallback)
    #        - "interfaces":    [...]      (ip -o addr show; ip link show)
    #        - "brforward_hex": str        (hexdump'd binary br-lan/brforward)
    #
    #   2. _call_aggregator() runs ONE _run_ssh() for the whole batch,
    #      json.loads'es the response, validates _v matches the integration's
    #      AGGREGATOR_SCHEMA_VERSION (loose match — minor version may drift),
    #      and returns the parsed dict.
    #
    #   3. Coordinator's _async_update_data() detects the feature flag and
    #      uses the aggregator response to populate router_status, wan_status,
    #      wifi_radios, clients, interfaces — bypassing the per-method SSH
    #      fallbacks entirely.
    #
    # Why skeleton only in v1.18.0:
    #   - The 24h diagnostic (scripts/_prod_24h_sample.sh) must first confirm
    #     that the per-poll subprocess rate IS the root cause of the crashes.
    #   - The remote script needs careful testing on real OpenWrt hardware to
    #     handle missing tools (no jq on minimal builds) and avoid blocking
    #     reads on unrelated drivers.
    #   - Schema versioning + drift handling deserves its own dedicated
    #     review — half-shipping it would create a worse failure mode than
    #     today's "lots of subprocesses".
    #
    # Until enabled, _call_aggregator() raises NotImplementedError to make
    # accidental wiring unambiguous in stack traces.

    async def _call_aggregator(self) -> dict[str, Any]:
        """Run /root/ha-collect.sh on the router and return the parsed JSON.

        v1.18.0 skeleton — caller MUST gate this on the ``use_aggregator``
        feature flag.  Currently raises ``NotImplementedError``.

        Returns:
            Parsed aggregator response with at minimum the ``_v`` schema-
            version key.  Caller validates the version against
            :data:`AGGREGATOR_SCHEMA_VERSION` before using payload fields.

        Raises:
            NotImplementedError: Aggregator path is skeleton-only in v1.18.0.
            OpenWrtTimeoutError: SSH command timed out (when implemented).
            OpenWrtResponseError: Script missing / invalid JSON / schema drift
                (when implemented).
        """
        raise NotImplementedError(
            "F5 aggregator path is skeleton-only in v1.18.0; "
            "deploy /root/ha-collect.sh and re-enable in v1.19+. "
            "See api.py F5 section for design notes."
        )

    @staticmethod
    def _parse_aggregator_response(payload: str) -> dict[str, Any]:
        """Parse + version-check the aggregator JSON.

        v1.18.0 skeleton — verifies the ``_v`` key matches the integration's
        schema version (major.minor compare, patch is allowed to drift).

        Args:
            payload: Raw stdout from /root/ha-collect.sh.

        Returns:
            Parsed dict with the ``_v`` field intact for the caller to log.

        Raises:
            OpenWrtResponseError: JSON parse failure or schema-version drift.
        """
        try:
            data = json.loads(payload)
        except ValueError as parse_err:
            raise OpenWrtResponseError(
                f"Aggregator returned invalid JSON: {parse_err}"
            ) from parse_err
        if not isinstance(data, dict) or "_v" not in data:
            raise OpenWrtResponseError(
                "Aggregator response missing schema-version key '_v'"
            )
        from .const import AGGREGATOR_SCHEMA_VERSION

        remote_v = str(data["_v"])
        # Loose compatibility: same major.minor; patch may drift.
        if remote_v.rsplit(".", 1)[0] != AGGREGATOR_SCHEMA_VERSION.rsplit(".", 1)[0]:
            raise OpenWrtResponseError(
                f"Aggregator schema mismatch — remote='{remote_v}', "
                f"integration='{AGGREGATOR_SCHEMA_VERSION}'"
            )
        return data

    async def _get_router_status_ssh(self) -> dict[str, Any]:
        """Get router status via SSH script (fallback for ACL-restricted routers).

        Calls /root/ha-system-metrics.sh on the router via SSH.

        Returns:
            Dict with uptime, cpu_load, memory metrics.

        Raises:
            OpenWrtTimeoutError: SSH command timed out.
            OpenWrtResponseError: SSH command failed or returned invalid JSON.
        """
        rc, stdout, stderr = await self._asyncssh_run(
            "/root/ha-system-metrics.sh", timeout=10.0, binary=False
        )
        if rc == SUBPROCESS_RC_TIMEOUT:
            _LOGGER.error("SSH system metrics timed out")
            raise OpenWrtTimeoutError("SSH system metrics timed out")
        if rc < 0:
            _LOGGER.error(
                "SSH system metrics subprocess error rc=%d stderr=%s",
                rc,
                stderr.decode(errors="replace").strip(),
            )
            raise OpenWrtResponseError("SSH system metrics: subprocess error")
        if rc != 0:
            error_msg = stderr.decode(errors="replace").strip()
            _LOGGER.error("SSH system metrics failed: %s", error_msg)
            raise OpenWrtResponseError(f"SSH metrics failed: {error_msg}")

        text = stdout
        try:
            data = json.loads(text)
        except ValueError as parse_err:
            raise OpenWrtResponseError(
                f"SSH system metrics returned invalid JSON: {parse_err}"
            ) from parse_err
        _LOGGER.debug("SSH system metrics retrieved successfully")
        return {
            "uptime": data.get("uptime", 0),
            "load": [0, 0, 0],  # Not available via SSH script
            "cpu_load": float(data.get("cpu_load", 0.0)),
            "cpu_load_5min": float(data.get("cpu_load_5min", 0.0)),
            "cpu_load_15min": float(data.get("cpu_load_15min", 0.0)),
            "memory": {
                "total": data.get("memory_total", 0),
                "free": data.get("memory_free", 0),
                "cached": data.get("memory_cached", 0),
                "buffers": data.get("memory_buffers", 0),
            },
        }

    async def _get_wan_status_ssh(self) -> dict[str, Any]:
        """Get WAN status via SSH script (fallback for ACL-restricted routers).

        Calls /root/ha-wan-status.sh on the router via SSH.

        Returns:
            Dict with WAN connection status and RX/TX bytes.

        Raises:
            OpenWrtTimeoutError: SSH command timed out.
            OpenWrtResponseError: SSH command failed or returned invalid JSON.
        """
        rc, stdout, stderr = await self._asyncssh_run(
            "/root/ha-wan-status.sh", timeout=10.0, binary=False
        )
        if rc == SUBPROCESS_RC_TIMEOUT:
            _LOGGER.error("SSH WAN status timed out")
            raise OpenWrtTimeoutError("SSH WAN status timed out")
        if rc < 0:
            _LOGGER.error(
                "SSH WAN status subprocess error rc=%d stderr=%s",
                rc,
                stderr.decode(errors="replace").strip(),
            )
            raise OpenWrtResponseError("SSH WAN status: subprocess error")
        if rc != 0:
            error_msg = stderr.decode(errors="replace").strip()
            _LOGGER.error("SSH WAN status failed: %s", error_msg)
            raise OpenWrtResponseError(f"SSH WAN status failed: {error_msg}")

        text = stdout
        try:
            data = json.loads(text)
        except ValueError as parse_err:
            raise OpenWrtResponseError(
                f"SSH WAN status returned invalid JSON: {parse_err}"
            ) from parse_err
        _LOGGER.debug("SSH WAN status retrieved successfully")
        return {
            "connected": bool(data.get("wan_connected", False)),
            "interface": "",  # Not available via SSH script
            "ipv4": "",  # Not available via SSH script
            "uptime": 0,  # Not available via SSH script
            "proto": "",  # Not available via SSH script
            "rx_bytes": data.get("rx_bytes"),
            "tx_bytes": data.get("tx_bytes"),
        }

    async def _get_clients_via_ssh(
        self,
        ifnames: list[str],
        ifname_to_ssid: dict[str, str],
        leases: dict[str, dict[str, str]] | None,
    ) -> list[dict[str, Any]] | None:
        """Fetch connected WiFi clients via SSH when rpcd ACL blocks hostapd.*/get_clients.

        Runs ``ubus call hostapd.<iface> get_clients`` for each known interface
        over a single SSH connection.

        Returns:
            List of client dicts (same schema as get_connected_clients), or None on failure.
        """
        # Build a shell one-liner that outputs JSON array of {iface, clients} objects.
        iface_args = " ".join(f"hostapd.{i}" for i in ifnames)
        shell_cmd = (
            "first=1; echo '['; "
            f"for iface in {iface_args}; do "
            "[ $first -eq 0 ] && echo ','; first=0; "
            'printf \'{"iface":"%s","data":\' "${iface#hostapd.}"; '
            "ubus call $iface get_clients 2>/dev/null || echo '{\"clients\":{}}'; "
            "echo '}'; "
            "done; echo ']'"
        )
        rc, stdout, _stderr = await self._asyncssh_run(
            shell_cmd, timeout=10.0, binary=False
        )
        if rc == SUBPROCESS_RC_TIMEOUT:
            _LOGGER.debug("SSH get_clients timed out")
            return None
        if rc < 0:
            _LOGGER.debug("SSH get_clients subprocess error rc=%d", rc)
            return None
        if rc != 0:
            _LOGGER.debug(
                "SSH ubus get_clients failed (exit %s) — trying iw fallback", rc
            )
            return await self._get_clients_via_iw_ssh(ifnames, ifname_to_ssid, leases)

        text = stdout
        try:
            entries: list[dict[str, Any]] = json.loads(text)
        except ValueError:
            _LOGGER.debug("SSH get_clients returned invalid JSON — trying iw fallback")
            return await self._get_clients_via_iw_ssh(ifnames, ifname_to_ssid, leases)

        clients: list[dict[str, Any]] = []
        seen_macs: set[str] = set()
        for entry in entries:
            ifname: str = entry.get("iface", "")
            ssid = ifname_to_ssid.get(ifname, "")
            hostapd_clients: dict[str, Any] = entry.get("data", {}).get("clients", {})
            for mac_raw, sta_data in hostapd_clients.items():
                mac = mac_raw.upper()
                if mac in seen_macs:
                    continue
                seen_macs.add(mac)
                signal = sta_data.get("signal", 0) if isinstance(sta_data, dict) else 0
                lease = (leases or {}).get(mac, {})
                clients.append(
                    {
                        CLIENT_KEY_MAC: mac,
                        CLIENT_KEY_IP: lease.get("ip", ""),
                        CLIENT_KEY_HOSTNAME: lease.get("hostname", ""),
                        CLIENT_KEY_DHCP_EXPIRES: int(lease.get("expires", 0)),
                        CLIENT_KEY_SIGNAL: signal,
                        CLIENT_KEY_SSID: ssid,
                        CLIENT_KEY_RADIO: ifname,
                    }
                )
        _LOGGER.debug(
            "SSH client fallback: %d clients across %d interfaces",
            len(clients),
            len(entries),
        )
        return clients

    async def _get_clients_via_iw_ssh(
        self,
        ifnames: list[str],
        ifname_to_ssid: dict[str, str],
        leases: dict[str, dict[str, str]] | None,
    ) -> list[dict[str, Any]] | None:
        """Fetch connected WiFi clients via 'iw dev <iface> station dump' over SSH.

        Read-only alternative to the ubus hostapd fallback — works when the SSH
        user has no access to the ubus socket.  Parses the kernel nl80211
        station table directly.

        Returns:
            List of client dicts (same schema as get_connected_clients), or None on failure.
        """
        if not ifnames:
            return None

        # Build a shell one-liner: print a marker before each iface then dump stations.
        iface_cmds = "; ".join(
            f"echo '=== {i} ==='; iw dev {i} station dump 2>/dev/null" for i in ifnames
        )
        rc, stdout, _stderr = await self._asyncssh_run(
            iface_cmds, timeout=10.0, binary=False
        )
        if rc == SUBPROCESS_RC_TIMEOUT:
            _LOGGER.debug("SSH iw station dump timed out")
            return None
        if rc < 0:
            _LOGGER.debug("SSH iw station dump subprocess error rc=%d", rc)
            return None

        output = stdout
        clients: list[dict[str, Any]] = []
        seen_macs: set[str] = set()
        current_iface = ifnames[0] if ifnames else ""

        for line in output.splitlines():
            line = line.strip()
            # Interface marker injected by the shell command above
            if line.startswith("=== ") and line.endswith(" ==="):
                current_iface = line[4:-4]
                continue
            # "Station aa:bb:cc:dd:ee:ff (on phy0-ap0)"
            if line.startswith("Station "):
                parts = line.split()
                if len(parts) >= 2:
                    mac = parts[1].upper()
                    if mac not in seen_macs:
                        seen_macs.add(mac)
                        lease = (leases or {}).get(mac, {})
                        clients.append(
                            {
                                CLIENT_KEY_MAC: mac,
                                CLIENT_KEY_IP: lease.get("ip", ""),
                                CLIENT_KEY_HOSTNAME: lease.get("hostname", ""),
                                CLIENT_KEY_DHCP_EXPIRES: int(lease.get("expires", 0)),
                                CLIENT_KEY_SIGNAL: 0,
                                CLIENT_KEY_SSID: ifname_to_ssid.get(current_iface, ""),
                                CLIENT_KEY_RADIO: current_iface,
                            }
                        )
                continue
            # "signal:  -65 [-65] dBm"  — update last appended client's signal
            if line.startswith("signal:") and clients:
                parts = line.split()
                try:
                    clients[-1][CLIENT_KEY_SIGNAL] = int(parts[1])
                except (IndexError, ValueError):
                    pass

        _LOGGER.debug(
            "SSH iw fallback: %d clients across %d interfaces",
            len(clients),
            len(ifnames),
        )
        return clients if clients else None

    async def _set_wifi_state_ssh(self, uci_section: str, enabled: bool) -> bool:
        """Enable or disable WiFi interface via SSH script (fallback for ACL-restricted routers).

        Calls /root/ha-wifi-control.sh on the router via SSH.

        Args:
            uci_section: UCI section name (e.g. 'default_radio0').
            enabled: True to enable, False to disable.

        Returns:
            True on success.

        Raises:
            Exception: If SSH command fails.
        """
        action_desc = "enable" if enabled else "disable"
        disabled_val = "0" if enabled else "1"

        # Use direct UCI commands — no helper script required on the router.
        # The option path is one shell word: "[0]" of an anonymous section
        # (@wifi-iface[0]) is a glob pattern for the remote shell.
        option = shlex.quote(f"wireless.{uci_section}.disabled={disabled_val}")
        uci_cmd = f"uci set {option} && uci commit wireless && wifi reload"
        rc, stdout, stderr = await self._asyncssh_run(
            uci_cmd, timeout=10.0, binary=False
        )

        if rc == SUBPROCESS_RC_TIMEOUT:
            _LOGGER.error("SSH command timed out for WiFi section %s", uci_section)
            raise OpenWrtTimeoutError(f"SSH {action_desc} timed out for {uci_section}")
        if rc < 0:
            # spawn-failure or cancel — surface as response error
            _LOGGER.error(
                "SSH command failed for WiFi section %s (rc=%d, stderr=%s)",
                uci_section,
                rc,
                stderr.decode(errors="replace").strip(),
            )
            raise OpenWrtResponseError(
                f"SSH {action_desc} failed for {uci_section}: subprocess error"
            )
        if rc == 0:
            output = stdout.strip()
            _LOGGER.info(
                "SSH WiFi control successful: %s (output: %s)",
                uci_section,
                output,
            )
            return True
        error_msg = stderr.decode(errors="replace").strip()
        _LOGGER.error("SSH WiFi control failed for %s: %s", uci_section, error_msg)
        raise OpenWrtResponseError(
            f"SSH {action_desc} failed for {uci_section}: {error_msg}"
        )

    async def _get_wifi_status_ssh(self) -> list[dict[str, Any]]:
        """Get WiFi status via direct UCI commands over SSH.

        Uses `uci show wireless` — no helper script required on the router.
        The AP interfaces derived from it are kept in ``_ssh_ap_interfaces``
        so that get_ap_interface_details() needs no other SSH connection in
        this poll; the parsed config itself (with its secrets) is not kept.

        Returns:
            List of radio dicts compatible with get_wifi_status() output.

        Raises:
            OpenWrtResponseError: If SSH command fails.
            OpenWrtTimeoutError: If SSH command times out.
        """
        # Never leave the data of an earlier poll behind a failed one
        self._ssh_ap_interfaces = None
        rc, stdout, stderr = await self._asyncssh_run(
            "uci show wireless", timeout=10.0, binary=False
        )

        if rc == SUBPROCESS_RC_TIMEOUT:
            _LOGGER.error("SSH WiFi status (uci) timed out")
            raise OpenWrtTimeoutError("SSH uci show wireless timed out")
        if rc < 0:
            _LOGGER.error(
                "SSH WiFi status (uci) subprocess error rc=%d stderr=%s",
                rc,
                stderr.decode(errors="replace").strip(),
            )
            raise OpenWrtResponseError("SSH uci show wireless: subprocess error")
        if rc != 0:
            error_msg = stderr.decode(errors="replace").strip()
            if "Entry not found" in error_msg:
                _LOGGER.debug("No wireless config on this router (SSH)")
                return []
            _LOGGER.error("SSH WiFi status (uci) failed: %s", error_msg)
            raise OpenWrtResponseError(f"SSH uci show wireless failed: {error_msg}")

        text = stdout if isinstance(stdout, str) else stdout.decode(errors="replace")

        # wireless.<section>.<key>='<value>', anonymous sections as
        # wireless.@wifi-iface[0].<key>, a ' in a value written as '\''
        uci = _parse_uci_show(text, "wireless")
        # Only the derived AP interfaces outlive this call: the config holds
        # key / sae_password / RADIUS secrets.
        self._ssh_ap_interfaces = self._ap_interfaces_from_uci(uci)

        # Group wifi-iface sections by their parent radio device
        radio_ifaces: dict[str, list[tuple[str, dict[str, Any]]]] = {}
        for section, attrs in uci.items():
            device = attrs.get("device", "")
            if device and "ssid" in attrs:
                radio_ifaces.setdefault(device, []).append((section, attrs))

        radios: list[dict[str, Any]] = []
        for radio_name, iface_list in radio_ifaces.items():
            device = uci.get(radio_name, {})
            band = self._detect_band(radio_name, device)

            for uci_section, attrs in iface_list:
                ssid = attrs.get("ssid", "")
                is_guest = "guest" in uci_section.lower() or "guest" in ssid.lower()
                radios.append(
                    {
                        RADIO_KEY_NAME: radio_name,
                        RADIO_KEY_BAND: band,
                        **_wifi_state(attrs.get("disabled"), device.get("disabled")),
                        RADIO_KEY_SSID: ssid,
                        RADIO_KEY_IFNAME: uci_section,
                        # The UCI section name stands in for the kernel ifname
                        # here; consumers must not treat it as one.
                        RADIO_KEY_IFNAME_IS_SECTION: True,
                        RADIO_KEY_UCI_SECTION: uci_section,
                        RADIO_KEY_IS_GUEST: is_guest,
                    }
                )
                # Same `uci show` answer, no extra call: a non-AP mode marks
                # the Wi-Fi switch as an uplink (1.58.2). AP sections stay
                # without a mode, so the master router behaves as before.
                mode = str(attrs.get("mode") or "").strip()
                if mode and mode.lower() != "ap":
                    radios[-1][RADIO_KEY_MODE] = mode

        _LOGGER.debug("SSH WiFi status via uci: %d SSIDs found", len(radios))
        return radios

    async def reload_wifi(self, *, applied_by_commit: bool = False) -> bool:
        """Reload network / WiFi configuration on the router via network.reload.

        Args:
            applied_by_commit: The caller has just committed the wireless
                config via ubus uci/commit. rpcd then emits a
                ``config.change`` event and procd's reload trigger for
                ``wireless`` re-applies the radios by itself, so a missing
                network.reload (granted only from rpcd ACL v7 on) is
                expected and only logged at debug level.

        Returns:
            True when network.reload was accepted, False when it is not
            available.
        """
        _LOGGER.debug("Reloading network configuration")
        self.wifi_actions["reload_wifi"] = time.time()
        try:
            await self._call(UBUS_NETWORK_RELOAD, UBUS_NETWORK_RELOAD_METHOD, {})
            self._invalidate_hostapd_cache()
            return True
        except OpenWrtMethodNotFoundError:
            if applied_by_commit:
                _LOGGER.debug(
                    "network.reload not available on %s – the committed wireless "
                    "change is applied by procd's config.change reload trigger",
                    self._host,
                )
            else:
                _LOGGER.warning(
                    "network.reload not available – WiFi state may not apply "
                    "immediately"
                )
            return False

    async def reboot(self) -> bool:
        """Reboot the whole router.

        Tries ubus ``system/reboot`` first and falls back to a detached SSH
        ``reboot`` when rpcd does not expose the method or its ACL blocks it.
        The router tears the connection down while going away, so a timeout or
        connection error on the ubus call is not conclusive on its own — the
        SSH fallback decides in that case. Re-triggering a reboot that already
        started is harmless.

        Returns:
            True when the router accepted the reboot.
        """
        _LOGGER.info("Rebooting router %s", self._host)
        try:
            await self._call(UBUS_SYSTEM_OBJECT, UBUS_SYSTEM_REBOOT, {})
        except (
            OpenWrtMethodNotFoundError,
            OpenWrtAuthError,
            OpenWrtResponseError,
            OpenWrtConnectionError,
            OpenWrtTimeoutError,
        ) as err:
            _LOGGER.debug(
                "ubus system/reboot not usable on %s (%s) – trying SSH fallback",
                self._host,
                err,
            )
            return await self._reboot_ssh()
        return True

    async def _reboot_ssh(self) -> bool:
        """Reboot the router over SSH (fallback when ubus is unavailable).

        The command is detached and delayed by two seconds so the reboot does
        not tear down the SSH session before the command was acknowledged.

        Returns:
            True when the command was dispatched successfully.
        """
        rc, _stdout, stderr = await self._run_ssh_detached(
            "sleep 2; reboot", timeout=REBOOT_SSH_TIMEOUT
        )
        if rc != 0:
            _LOGGER.error(
                "SSH reboot on %s failed (rc=%s): %s",
                self._host,
                rc,
                stderr.decode(errors="replace").strip(),
            )
            return False
        _LOGGER.info("Reboot dispatched via SSH on %s", self._host)
        return True

    async def get_dhcp_leases(self) -> dict[str, dict[str, str]]:
        """Return a MAC → {ip, hostname} mapping from the DHCP lease table.

        Reads /tmp/dhcp.leases via the rpcd file module (requires
        rpcd-mod-file on the router, available by default on most
        OpenWrt installations).

        The dnsmasq lease file format is one entry per line::

            <expiry-timestamp> <mac> <ip> <hostname> <client-id>

        Example line::

            1741600000 b8:27:eb:aa:bb:cc 192.168.1.100 raspberrypi *

        Returns:
            dict mapping uppercase MAC to {"ip": str, "hostname": str}.
            Returns empty dict if the file is unavailable or unreadable.
        """
        try:
            result = await self._call(
                UBUS_FILE_OBJECT,
                UBUS_FILE_READ,
                {"path": DHCP_LEASES_PATH},
            )
        except OpenWrtMethodNotFoundError:
            _LOGGER.debug(
                "rpcd file module not available – trying luci-rpc/getDHCPLeases fallback"
            )
            return await self._get_dhcp_leases_luci_rpc()
        except OpenWrtAuthError:
            _LOGGER.debug(
                "rpcd file/read blocked for %s – trying luci-rpc/getDHCPLeases fallback",
                DHCP_LEASES_PATH,
            )
            return await self._get_dhcp_leases_luci_rpc()
        except OpenWrtResponseError as err:
            _LOGGER.debug("Could not read DHCP leases via file/read: %s", err)
            return await self._get_dhcp_leases_luci_rpc()

        raw: str = result.get("data", "")
        return self._parse_dhcp_leases(raw)

    async def _get_dhcp_leases_luci_rpc(self) -> dict[str, dict[str, str]]:
        """Fetch DHCP leases via luci-rpc/getDHCPLeases (fallback for file/read ACL blocks).

        Returns:
            dict mapping uppercase MAC to {"ip": str, "hostname": str}, or {} on failure.
        """
        try:
            result = await self._call("luci-rpc", "getDHCPLeases", {})
        except (
            OpenWrtMethodNotFoundError,
            OpenWrtResponseError,
            OpenWrtAuthError,
        ) as err:
            _LOGGER.debug("luci-rpc/getDHCPLeases also unavailable: %s", err)
            return {}

        leases: dict[str, dict[str, str]] = {}
        now = int(time.time())
        # Response is a list under key "dhcp_leases" (OpenWrt 25), "leases" (older), or directly a list
        if isinstance(result, dict):
            entries = result.get("dhcp_leases", result.get("leases", result))
        else:
            entries = result
        if not isinstance(entries, list):
            return {}
        for entry in entries:
            mac = entry.get("macaddr", "").upper()
            if not mac:
                continue
            leases[mac] = {
                "ip": entry.get("ipaddr", ""),
                "hostname": entry.get("hostname", ""),
                "expires": self._lease_expiry(entry.get("expires"), now),
            }
        _LOGGER.debug("luci-rpc/getDHCPLeases: %d leases", len(leases))
        return leases

    @staticmethod
    def _lease_expiry(value: Any, now: int) -> int:
        """Expiry of a luci-rpc lease as a Unix timestamp; 0 when unknown.

        rpcd-mod-luci sends the seconds left (``false`` for an endless
        lease), the lease file holds a timestamp. Everything behind this
        module expects the timestamp.
        """
        try:
            seconds = int(value or 0)
        except (TypeError, ValueError):
            return 0
        if seconds <= 0:
            return 0
        return seconds if seconds >= LEASE_TIMESTAMP_MIN else now + seconds

    async def _get_ssid_from_luci_rpc(self, ifname: str) -> str:
        """Return SSID for a given interface name using luci-rpc/getWirelessDevices cache.

        Fetches once and caches in self._luci_rpc_ssid_map.  Used when both
        hostapd.*/get_status and iwinfo/info are blocked by rpcd ACL.

        Args:
            ifname: Physical interface name, e.g. "phy0-ap0".

        Returns:
            SSID string, or "" if unavailable.
        """
        if self._luci_rpc_ssid_map is None:
            # Fetch once and cache
            ssid_map: dict[str, str] = {}
            try:
                result = await self._call("luci-rpc", "getWirelessDevices", {})
                # Response: {radio0: {interfaces: [{ifname: "phy0-ap0", config: {ssid: ...}}]}}
                for radio_data in result.values():
                    if not isinstance(radio_data, dict):
                        continue
                    for iface in radio_data.get("interfaces", []):
                        iface_name = iface.get("ifname", "")
                        ssid = iface.get("config", {}).get("ssid", "")
                        if iface_name:
                            ssid_map[iface_name] = ssid
                _LOGGER.debug(
                    "luci-rpc/getWirelessDevices: built ssid map for %d interfaces",
                    len(ssid_map),
                )
            except (
                OpenWrtMethodNotFoundError,
                OpenWrtResponseError,
                OpenWrtAuthError,
            ) as err:
                _LOGGER.debug("luci-rpc/getWirelessDevices unavailable: %s", err)
            self._luci_rpc_ssid_map = ssid_map

        return self._luci_rpc_ssid_map.get(ifname, "")

    async def get_dhcp_config(self) -> dict[str, Any]:
        """Return the raw UCI dhcp configuration (pools and static hosts).

        Calls:
            uci get {"config": "dhcp"}. Permitted for the root login through
            the LuCI ACLs (``read '*'``); otherwise blocked per config.

        Raises:
            OpenWrtMethodNotFoundError: uci access to ``dhcp`` not permitted.
        """
        result = await self._call(UBUS_UCI_OBJECT, UBUS_UCI_GET, {"config": "dhcp"})
        values = result.get("values") if isinstance(result, dict) else None
        return values if isinstance(values, dict) else {}

    async def get_uci_wireless(self) -> dict[str, Any]:
        """Fetch the full UCI wireless configuration.

        Used during feature detection to map SSIDs → UCI sections.

        Returns:
            Raw UCI wireless config dict.
        """
        result = await self._call(
            UBUS_UCI_OBJECT,
            UBUS_UCI_GET,
            {"config": "wireless"},
        )
        return result.get("values", {})

    async def async_read_wireless_secrets(self) -> dict[str, Any]:
        """Read the wireless config once, on demand (guest Wi-Fi QR code).

        Read only and never part of a poll. The answer holds every Wi-Fi
        password of the router: the caller (``guest_wifi``, ``wifi_pass_engine``) takes the one
        value it needs and keeps, logs and stores nothing of the rest.
        ubus first; SSH when rpcd does not give the config.

        Raises:
            OpenWrtConnectionError, OpenWrtTimeoutError: router unreachable.
            OpenWrtResponseError: no readable wireless config.
        """
        try:
            values = await self.get_uci_wireless()
            if isinstance(values, dict) and values:
                return values
        except (OpenWrtMethodNotFoundError, OpenWrtAuthError, OpenWrtResponseError):
            _LOGGER.debug("Wireless config not readable over ubus, trying SSH")
        rc, stdout, _stderr = await self._asyncssh_run(
            "uci show wireless", timeout=10.0, binary=False
        )
        if rc == SUBPROCESS_RC_TIMEOUT:
            raise OpenWrtTimeoutError("SSH uci show wireless timed out")
        if rc != 0:
            raise OpenWrtResponseError(f"SSH uci show wireless failed (rc={rc})")
        text = stdout if isinstance(stdout, str) else stdout.decode(errors="replace")
        return _parse_uci_show(text, "wireless")

    async def async_read_wireguard(self) -> dict[str, Any]:
        """Read the WireGuard tunnels and their peers once, on demand.

        ``luci.wireguard getWgInstances`` (package ``luci-proto-wireguard``)
        reports public keys, handshakes and counters; the router itself
        leaves out private and preshared keys. No SSH way on purpose, and
        never a call of the other methods of this object: they make keys.

        Returns:
            Interface name -> instance with its ``peers``.

        Raises:
            OpenWrtMethodNotFoundError: not installed, or not permitted (see
                :attr:`wireguard_blocked`).
            OpenWrtAuthError, OpenWrtConnectionError, OpenWrtTimeoutError,
            OpenWrtResponseError: as in every ubus call.
        """
        try:
            return await self._call(UBUS_WIREGUARD_OBJECT, UBUS_WIREGUARD_READ, {})
        except OpenWrtResponseError as err:
            # uhttpd answers an unknown ubus object with a JSON-RPC error
            if str(err).startswith("JSON-RPC error -32000 "):
                raise OpenWrtMethodNotFoundError(
                    f"ubus object not found: {UBUS_WIREGUARD_OBJECT}"
                ) from err
            raise

    @property
    def wireguard_blocked(self) -> bool:
        """True if the login was refused the WireGuard status."""
        return (UBUS_WIREGUARD_OBJECT, UBUS_WIREGUARD_READ) in self._acl_blocked

    # --- Remote access: WireGuard, DDNS and port forwards on and off
    # (docs/remote-access.md). Callers: remote_entities.py, remote_ports.py.

    async def async_set_tunnel(self, interface: str, up: bool) -> None:
        """Start or stop one network interface until the router restarts.

        Raises:
            ValueError: not an interface name.
            OpenWrtResponseError, OpenWrtTimeoutError, …: not confirmed.
        """
        command = remote_shell.tunnel_command(interface, up)
        obj = f"{UBUS_NETWORK_OBJECT}.{interface}"
        await self._write_or_ssh(obj, "up" if up else "down", {}, command)

    async def async_set_ddns(self, running: bool) -> None:
        """Start or stop the DDNS service until the router restarts."""
        action = "start" if running else "stop"
        self.service_actions["ddns"] = time.time()
        await self._write_or_ssh(
            "rc",
            "init",
            {"name": "ddns", "action": action},
            remote_shell.ddns_command(running),
        )

    async def async_set_ddns_entry(self, entry: str, enabled: bool) -> None:
        """Switch one DDNS entry for good; the other updaters keep running.

        Over SSH only: a commit over ubus makes procd start all entries.
        """
        command = remote_shell.ddns_entry_command(entry, enabled)
        self.service_actions["ddns"] = time.time()
        await self._ssh_write(command)

    async def _write_or_ssh(
        self, obj: str, method: str, params: dict[str, Any], command: str
    ) -> None:
        """One call; where the login may not make it, the same over SSH.

        The integration's own rights file allows neither ``rc init`` nor
        ``network.interface`` up and down.
        """
        try:
            await self._call(obj, method, params)
            return
        except OpenWrtMethodNotFoundError:
            pass
        except OpenWrtResponseError as err:
            if not _is_permission_denied(err):
                raise
        await self._ssh_write(command)

    async def _ssh_write(self, command: str) -> None:
        """Run a fixed command; raises unless the router reports success."""
        rc, _out, _err = await self._asyncssh_run(command, timeout=20.0, binary=False)
        if rc == SUBPROCESS_RC_TIMEOUT:
            raise OpenWrtTimeoutError("SSH command timed out")
        if rc == remote_shell.RC_UNSAVED_CHANGES:
            raise OpenWrtResponseError("unsaved changes on the router")
        if rc == remote_shell.RC_FIREWALL_TRIAL:
            raise OpenWrtResponseError("a firewall change is being tried out")
        if rc == remote_shell.RC_ADDRESS_IN_USE:
            raise OpenWrtAddressInUseError("another access has the address")
        if rc != 0:
            raise OpenWrtResponseError(f"SSH command failed (rc={rc})")

    # A device for WireGuard; only caller: vpn_devices.py. Over SSH only: over
    # ubus ``uci get network`` would hand out the private key.

    async def _ssh_tunnel(self, command: str) -> tuple[int, str]:
        rc, out, _err = await self._asyncssh_run(command, timeout=20.0, binary=False)
        if rc == SUBPROCESS_RC_TIMEOUT:
            raise OpenWrtTimeoutError("SSH command timed out")
        return rc, out if isinstance(out, str) else out.decode(errors="replace")

    async def async_read_tunnel_facts(self, interface: str) -> str | None:
        """See remote_shell.tunnel_facts_command; None: the tunnel is off."""
        rc, out = await self._ssh_tunnel(remote_shell.tunnel_facts_command(interface))
        if rc < 0:
            raise OpenWrtConnectionError(f"SSH not usable (rc={rc})")
        return out if rc == 0 and out.strip() else None

    async def async_add_tunnel_peer(
        self, interface: str, section: str, public_key: str, address: str, name: str
    ) -> int:
        """Save a new peer; 0 or a code of remote_shell.py."""
        command = remote_shell.add_peer_command(
            interface, section, public_key, address, name
        )
        return (await self._ssh_tunnel(command))[0]

    async def async_remove_tunnel_peer(self, interface: str, section: str) -> int:
        """Remove a peer made by async_add_tunnel_peer; 0 or a code."""
        command = remote_shell.remove_peer_command(interface, section)
        return (await self._ssh_tunnel(command))[0]

    # Each peer of its own; only caller: remote_peers.py. Over SSH only, too.

    async def async_read_tunnel_peers(self) -> str:
        """See remote_shell.peers_command; nothing secret."""
        rc, out = await self._ssh_tunnel(remote_shell.peers_command())
        if rc != 0:
            raise OpenWrtResponseError(f"SSH command failed (rc={rc})")
        return out

    async def async_set_tunnel_peer(
        self, interface: str, public_key: str, enabled: bool
    ) -> None:
        """Let one existing peer in or keep it out, for good."""
        await self._ssh_write(remote_shell.peer_command(interface, public_key, enabled))

    async def async_read_firewall(self) -> dict[str, Any]:
        """``interfaces`` and ``firewall`` as :meth:`async_read_port_openings`."""
        try:
            dump = await self._call(UBUS_NETWORK_OBJECT, UBUS_NETWORK_DUMP, {})
        except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
            dump = {}  # the zone named "wan" is still found
        interfaces = dump.get("interface") if isinstance(dump, dict) else None
        return {
            "interfaces": interfaces if isinstance(interfaces, list) else [],
            "firewall": await self._read_uci_on_demand("firewall") or {},
        }

    async def async_set_firewall_enabled(self, section: str, enabled: bool) -> None:
        """Set ``enabled`` of one existing ``redirect`` or ``rule`` for good.

        Nothing else is written. As for the radio values the right to save is
        asked first, with nothing staged; the commit makes procd reload the
        firewall. Over SSH the command refuses to save changes somebody else
        left unsaved on the router.
        """
        command = remote_shell.firewall_command(section, enabled)
        config = {"config": "firewall"}
        try:
            await self._call(UBUS_UCI_OBJECT, UBUS_UCI_COMMIT, config)
        except (OpenWrtMethodNotFoundError, OpenWrtResponseError) as err:
            if not isinstance(
                err, OpenWrtMethodNotFoundError
            ) and not _is_permission_denied(err):
                raise
            await self._ssh_write(command)
            return
        try:
            await self._call(
                UBUS_UCI_OBJECT,
                UBUS_UCI_SET,
                {
                    **config,
                    "section": section,
                    "values": {"enabled": "1" if enabled else "0"},
                },
            )
            await self._call(UBUS_UCI_OBJECT, UBUS_UCI_COMMIT, config)
        except Exception:
            with contextlib.suppress(Exception):
                await self._call(UBUS_UCI_OBJECT, "revert", config)
            raise

    # Port forwards made, changed and removed; only caller: port_edit.py. Over
    # SSH only: over ubus several calls could stop half way.

    async def _ssh_firewall(self, command: str) -> int:
        rc, _out, _err = await self._asyncssh_run(command, timeout=40.0, binary=False)
        if rc == SUBPROCESS_RC_TIMEOUT:
            raise OpenWrtTimeoutError("SSH command timed out")
        return rc

    async def async_add_forwards(
        self, sections: dict[str, tuple[str, dict[str, Any]]]
    ) -> int:
        """See remote_shell.add_forwards_command; 0 or a code."""
        return await self._ssh_firewall(remote_shell.add_forwards_command(sections))

    async def async_change_forward(
        self, section: str, seen: dict[str, Any], values: dict[str, Any], on: bool
    ) -> int:
        """See remote_shell.change_forward_command; 0 or a code."""
        return await self._ssh_firewall(
            remote_shell.change_forward_command(section, seen, values, on)
        )

    async def async_remove_forwards(self, sections: dict[str, dict[str, Any]]) -> int:
        """See remote_shell.remove_forwards_command; 0 or a code."""
        return await self._ssh_firewall(remote_shell.remove_forwards_command(sections))

    # --- end remote access

    async def async_read_port_openings(self) -> dict[str, Any]:
        """Read what decides over open ports, once, on demand (port_openings).

        Read only and never part of a poll: the interfaces, the ``firewall``
        and ``upnpd`` configuration and the ports devices opened themselves.
        ubus first; SSH only for what rpcd does not give.

        Returns:
            ``interfaces`` (list), ``firewall`` (uci values), ``upnpd`` (uci
            values, None = not installed), ``upnp_rules`` (list, None = not
            readable, also when UPnP is not installed) and ``upnp_rules6`` (the
            same for IPv6 pinholes).

        Raises:
            OpenWrtAuthError, OpenWrtConnectionError, OpenWrtTimeoutError:
                router not usable.
            OpenWrtResponseError: the configuration is not readable.
        """
        try:
            dump = await self._call(UBUS_NETWORK_OBJECT, UBUS_NETWORK_DUMP, {})
        except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
            dump = {}  # the zone named "wan" is still found
        interfaces = dump.get("interface") if isinstance(dump, dict) else None
        firewall = await self._read_uci_on_demand("firewall")
        upnpd = await self._read_uci_on_demand("upnpd")
        rules: list[Any] | None = None
        rules6: list[Any] | None = None
        if upnpd is not None:
            rules = await self._read_upnp_rules(upnpd)
            rules6 = await self._read_upnp_rules6(upnpd)
        return {
            "interfaces": interfaces if isinstance(interfaces, list) else [],
            "firewall": firewall or {},
            "upnpd": upnpd,
            "upnp_rules": rules,
            "upnp_rules6": rules6,
        }

    async def _read_uci_on_demand(self, config: str) -> dict[str, Any] | None:
        """One uci config over ubus, else ``uci show`` over SSH; None = absent."""
        try:
            return await self.config_uci_get(config)
        except OpenWrtConfigFetchNotAvailableError:
            return None
        except OpenWrtResponseError:
            _LOGGER.debug("uci get %s not readable over ubus, trying SSH", config)
        rc, stdout, stderr = await self._asyncssh_run(
            f"uci show {shlex.quote(config)}", timeout=10.0, binary=False
        )
        if rc == SUBPROCESS_RC_TIMEOUT:
            raise OpenWrtTimeoutError(f"SSH uci show {config} timed out")
        if rc != 0:
            if b"Entry not found" in stderr:
                return None
            raise OpenWrtResponseError(f"SSH uci show {config} failed (rc={rc})")
        text = stdout if isinstance(stdout, str) else stdout.decode(errors="replace")
        return _parse_uci_show(text, config)

    async def _read_upnp_rules(self, upnpd: dict[str, Any]) -> list[Any] | None:
        """Ports opened by UPnP / NAT-PMP; None = not readable.

        LuCI's ``luci.upnp get_status`` first (package luci-app-upnp), else
        miniupnpd's lease file over SSH. An empty answer of LuCI is checked
        against the file as well: LuCI matches the text of ``nft``, which
        changes between versions.
        """
        main = _upnpd_main(upnpd)
        if not _uci_bool(main.get("enabled", "1")):
            return []
        rules: list[Any] | None = None
        try:
            answer = await self._call("luci.upnp", "get_status", {})
            found = answer.get("rules") if isinstance(answer, dict) else None
            rules = found if isinstance(found, list) else None
        except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
            _LOGGER.debug("luci.upnp get_status not available, trying SSH")
        if rules:
            return rules
        found = await self._read_lease_file(main.get("upnp_lease_file"), parse_leases)
        return rules if found is None else found

    async def _read_upnp_rules6(self, upnpd: dict[str, Any]) -> list[Any] | None:
        """IPv6 pinholes; None = not readable or no such list on the router.

        ``luci.upnp`` only knows IPv4. miniupnpd writes the pinholes to a file
        of its own where the package has the option ``upnp_lease_file6``.
        """
        main = _upnpd_main(upnpd)
        if not _uci_bool(main.get("enabled", "1")):
            return []
        return await self._read_lease_file(main.get("upnp_lease_file6"), parse_leases6)

    async def _read_lease_file(
        self, path: Any, parse: Callable[[str, float], list[Any]]
    ) -> list[Any] | None:
        """One lease file of miniupnpd over SSH; None = no path or unreadable."""
        if not isinstance(path, str) or not path.startswith("/"):
            return None
        rc, stdout, _stderr = await self._asyncssh_run(
            f"date +%s && head -c 65536 {shlex.quote(path)}",
            timeout=10.0,
            binary=False,
        )
        if rc != 0:
            return None
        text = stdout if isinstance(stdout, str) else stdout.decode(errors="replace")
        clock, _, leases = text.partition("\n")
        if not clock.strip().isdigit():
            return None
        return parse(leases, int(clock))

    # ------------------------------------------------------------------
    # Feature detection
    # ------------------------------------------------------------------

    async def detect_features(self) -> dict[str, Any]:
        """Probe the router to determine which features are available.

        Called once during coordinator first-refresh to build the feature map
        that controls which entities get created.

        Returns:
            Feature dict with FEATURE_* keys.
        """
        features: dict[str, Any] = {
            "has_iwinfo": False,
            "has_5ghz": False,
            "has_6ghz": False,
            "has_guest_wifi": False,
            "available_radios": [],
            "ssids": [],
            "uci_available": False,
            "network_reload": False,
            "dhcp_leases": False,
        }

        # Check UCI availability
        try:
            await self._call(UBUS_UCI_OBJECT, UBUS_UCI_GET, {"config": "wireless"})
            features["uci_available"] = True
            _LOGGER.debug("Feature detected: UCI available")
        except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
            pass

        # Check network reload availability
        try:
            # We don't actually reload, just probe using a no-op UCI get
            # Real check: see if the object exists via a safe call
            features["network_reload"] = (
                True  # assume available; fail gracefully at runtime
            )
        except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
            pass

        # Check DHCP lease file availability via rpcd file module
        try:
            result = await self._call(
                UBUS_FILE_OBJECT,
                UBUS_FILE_READ,
                {"path": DHCP_LEASES_PATH},
            )
            features["dhcp_leases"] = bool(result.get("data") is not None)
            _LOGGER.debug("Feature detected: DHCP lease file readable")
        except OpenWrtAuthError:
            _LOGGER.debug(
                "Feature not available: DHCP lease file – permission denied, "
                "trying luci-rpc/getDHCPLeases"
            )
            # Probe luci-rpc as fallback
            try:
                await self._call("luci-rpc", "getDHCPLeases", {})
                features["dhcp_leases"] = True
                _LOGGER.debug(
                    "Feature detected: DHCP leases via luci-rpc/getDHCPLeases"
                )
            except (OpenWrtMethodNotFoundError, OpenWrtResponseError, OpenWrtAuthError):
                pass
        except (OpenWrtMethodNotFoundError, OpenWrtResponseError):
            _LOGGER.debug(
                "Feature not available: DHCP lease file (rpcd-mod-file missing?), "
                "trying luci-rpc/getDHCPLeases"
            )
            try:
                await self._call("luci-rpc", "getDHCPLeases", {})
                features["dhcp_leases"] = True
                _LOGGER.debug(
                    "Feature detected: DHCP leases via luci-rpc/getDHCPLeases"
                )
            except (OpenWrtMethodNotFoundError, OpenWrtResponseError, OpenWrtAuthError):
                pass

        # Detect radios and bands via wifi status
        try:
            radios = await self.get_wifi_status()
            radio_names: list[str] = []
            ssids: list[str] = []
            has_5ghz = False
            has_6ghz = False
            has_guest = False

            for radio in radios:
                ifname = radio.get(RADIO_KEY_IFNAME, "")
                ssid = radio.get(RADIO_KEY_SSID, "")
                band = radio.get(RADIO_KEY_BAND, "")

                if ifname and ifname not in radio_names:
                    radio_names.append(ifname)
                if ssid and ssid not in ssids:
                    ssids.append(ssid)

                if band == "5g" or any(
                    k in ifname.lower() for k in RADIO_BAND_5GHZ_KEYWORDS
                ):
                    has_5ghz = True

                if band == "6g" or any(
                    k in ifname.lower() for k in RADIO_BAND_6GHZ_KEYWORDS
                ):
                    has_6ghz = True

                if radio.get(RADIO_KEY_IS_GUEST, False):
                    has_guest = True

            features["available_radios"] = radio_names
            features["ssids"] = ssids
            features["has_5ghz"] = has_5ghz
            features["has_6ghz"] = has_6ghz
            features["has_guest_wifi"] = has_guest

        except (OpenWrtMethodNotFoundError, OpenWrtResponseError) as err:
            _LOGGER.debug("Could not detect WiFi features: %s", err)

        # Derive has_iwinfo from the cached WiFi method (set by get_wifi_status above)
        features["has_iwinfo"] = self._wifi_method in ("wireless", "iwinfo")

        _LOGGER.debug("Detected features: %s", features)
        return features

    # ------------------------------------------------------------------
    # Disk & Storage Monitoring
    # ------------------------------------------------------------------

    async def get_disk_space(self) -> dict[str, Any]:
        """Return disk space usage (MB).

        Source: the ``root`` block of the last ``system info`` reply (statvfs
        of "/", KiB; procd on OpenWrt 21.02+), which costs no extra call and
        no SSH. Routers without it fall back to ``df -Pk`` over SSH, refreshed
        at most every SSH_SLOW_REFRESH_INTERVAL. (Before v1.38.3 this always
        ran ``df`` with the GNU-only block-size option over SSH; BusyBox
        rejects it, so the sensors showed 0.0 and every poll cost an SSH
        login.)

        Returns:
            {
                "primary": {"mount", "total_mb", "used_mb", "free_mb", "usage_percent"},
                "mounts": [same shape, ...],
            }
            ``{"primary": {}, "mounts": []}`` when nothing is available.
        """
        row = _fs_row_from_system_info("/", (self._system_info_fs or {}).get("root"))
        rows = (
            [row]
            if row is not None
            else await self._df_rows_via_ssh("disk_space", "df -Pk")
        )
        if not rows:
            return self._default_disk_space()
        mounts = [_fs_entry_from_kib(*r) for r in rows]
        primary = next((m for m in mounts if m["mount"] == "/"), mounts[0])
        return {"primary": primary, "mounts": mounts}

    async def get_tmpfs_stats(self) -> dict[str, Any]:
        """Return temporary filesystem (tmpfs) usage (MB).

        Source: the ``tmp`` block of the last ``system info`` reply (statvfs
        of "/tmp", KiB) without any extra call; otherwise ``df -Pk -t tmpfs``
        over SSH, refreshed at most every SSH_SLOW_REFRESH_INTERVAL.

        Returns:
            {
                "total_mb", "used_mb", "free_mb", "usage_percent": float,
                "mounts": [{"mount", "total_mb", "used_mb", "free_mb", "usage_percent"}, ...],
            }
        """
        row = _fs_row_from_system_info("/tmp", (self._system_info_fs or {}).get("tmp"))
        rows = (
            [row]
            if row is not None
            else await self._df_rows_via_ssh("tmpfs", "df -Pk -t tmpfs")
        )
        if not rows:
            return self._default_tmpfs()
        total_kib = sum(r[1] for r in rows)
        used_kib = sum(r[2] for r in rows)
        avail_kib = sum(r[3] for r in rows)
        totals = _fs_entry_from_kib("", total_kib, used_kib, avail_kib)
        return {
            "total_mb": totals["total_mb"],
            "used_mb": totals["used_mb"],
            "free_mb": totals["free_mb"],
            "usage_percent": totals["usage_percent"],
            "mounts": [_fs_entry_from_kib(*r) for r in rows],
        }

    async def _df_rows_via_ssh(
        self, cache_key: str, command: str
    ) -> list[tuple[str, int, int, int]]:
        """Run a ``df -Pk`` variant over SSH, at most every SSH_SLOW_REFRESH_INTERVAL.

        The parsed rows (also an empty result: no SSH credentials, or the
        command failed on the router) are cached under ``cache_key`` so a
        router without the ``system info`` fields is asked over SSH ten times
        an hour at most, not once per poll. A transport failure (timeout,
        connection error) is not cached and is retried on the next poll.
        """
        now = time.monotonic()
        cached = self._ssh_slow_cache.get(cache_key)
        if cached is not None and now - cached[0] < SSH_SLOW_REFRESH_INTERVAL:
            return cached[1]
        rows: list[tuple[str, int, int, int]] = []
        cache_result = True
        if self._password or self._ssh_use_key:
            rc, stdout, _stderr = await self._asyncssh_run(
                command, timeout=10.0, binary=False
            )
            if rc == 0 and isinstance(stdout, str):
                rows = _parse_df_posix(stdout)
            else:
                _LOGGER.debug("%r over SSH failed (rc=%s)", command, rc)
                cache_result = rc >= 0
        if cache_result:
            self._ssh_slow_cache[cache_key] = (now, rows)
        return rows

    def _default_disk_space(self) -> dict[str, Any]:
        """Return default empty disk space dict."""
        return {"primary": {}, "mounts": []}

    def _default_tmpfs(self) -> dict[str, Any]:
        """Return default empty tmpfs dict."""
        return {
            "total_mb": 0.0,
            "used_mb": 0.0,
            "free_mb": 0.0,
            "usage_percent": 0.0,
            "mounts": [],
        }

    async def get_device_status(self) -> dict[str, Any]:
        """Return ``network.device status {}`` — all netifd devices by name.

        One unnamed call per poll; the coordinator shares the result between
        :meth:`get_network_interfaces` (byte counters) and
        :meth:`get_port_stats`. Returns ``{}`` when the call is not allowed
        or fails.
        """
        try:
            result = await self._call(UBUS_DEVICE_OBJECT, UBUS_DEVICE_STATUS, {})
        except (
            OpenWrtResponseError,
            OpenWrtTimeoutError,
            OpenWrtMethodNotFoundError,
        ) as err:
            _LOGGER.debug("network.device status unavailable: %s", err)
            return {}
        return result if isinstance(result, dict) else {}

    async def get_network_interfaces(
        self, device_status: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Return network interfaces from network.interface/dump.

        ``network.interface dump`` carries no traffic counters; ``rx_bytes``
        and ``tx_bytes`` come from ``device_status`` (the result of
        :meth:`get_device_status`), looked up by the interface's l3 device.
        Without a status entry for that device they are ``None`` (unknown),
        never 0. No extra ubus call is made here.

        Returns:
            [
                {
                    "interface": str,
                    "rx_bytes": int | None,
                    "tx_bytes": int | None,
                    "status": "up" | "down",
                },
                ...
            ]
        """
        interfaces = await self._get_network_interfaces_raw()
        devices = device_status or {}
        for iface in interfaces:
            dev = devices.get(iface.get("interface", ""))
            stats = dev.get("statistics") if isinstance(dev, dict) else None
            if not isinstance(stats, dict):
                stats = {}
            iface["rx_bytes"] = _as_byte_counter(stats.get("rx_bytes"))
            iface["tx_bytes"] = _as_byte_counter(stats.get("tx_bytes"))
        return interfaces

    async def _get_network_interfaces_raw(self) -> list[dict[str, Any]]:
        """Parse network.interface/dump (SSH ``ip addr`` as fallback)."""
        try:
            result = await self._call(UBUS_NETWORK_OBJECT, UBUS_NETWORK_DUMP, {})
            interfaces: list[dict[str, Any]] = result.get("interface", [])
            out = []
            for iface in interfaces:
                ipv4_list = iface.get("ipv4-address") or []
                first_ipv4 = ipv4_list[0] if ipv4_list else {}
                # Use l3_device (e.g. "br-lan.10") for VLAN detection;
                # fall back to logical name (e.g. "lan") if l3_device absent.
                l3_device: str = iface.get("l3_device", "") or iface.get(
                    "interface", ""
                )
                further = [
                    addr["address"]
                    for addr in ipv4_list[1:]
                    if isinstance(addr, dict) and addr.get("address")
                ]
                out.append(
                    {
                        "interface": l3_device,
                        "logical_name": iface.get("interface", ""),
                        "proto": iface.get("proto"),
                        "status": "up" if iface.get("up") else "down",
                        # False: switched off on purpose (remote_model)
                        "autostart": iface.get("autostart"),
                        "ipv4_addr": first_ipv4.get("address"),
                        "prefix_len": first_ipv4.get("mask"),
                        # only when there are any (discovery: own addresses)
                        **({"ipv4_further": further} if further else {}),
                    }
                )
            return out
        except (
            OpenWrtResponseError,
            OpenWrtTimeoutError,
            OpenWrtMethodNotFoundError,
            OpenWrtAuthError,
        ) as err:
            _LOGGER.debug(
                "network.interface/dump failed: %s — trying SSH fallback", err
            )
            self._ssh_fallback_used = True
            return await self._get_network_interfaces_ssh()

    async def _get_network_interfaces_ssh(self) -> list[dict[str, Any]]:
        """SSH fallback: parse 'ip -o addr show' for interface and VLAN data."""
        out = await self._run_ssh("ip -o addr show; ip link show", timeout=10.0)
        if out is None:
            _LOGGER.debug("SSH fallback for network interfaces returned no data")
            return []
        return _parse_ip_addr_output(out)

    async def get_port_stats(
        self, device_status: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Return per-port link status and traffic counters from network.device/status.

        ``device_status`` is a result of :meth:`get_device_status` fetched
        earlier in the same poll; without it the status is queried here.

        Queries the network.device ubus object which reports physical switch ports
        (lan1, lan2, lan3, wan, etc.) with link speed and byte counters.

        Filtered out: bridges (br-*), loopback (lo*), VLAN sub-interfaces
        (name contains "."), and tagged interfaces (name contains "@").
        Only devtype "ethernet" entries are included (physical ports and
        DSA conduit interfaces).

        The speed field from OpenWrt is a string like "100F" or "1000F"
        (speed + duplex: F=Full, H=Half) and is parsed to an integer (Mbps).
        Returns None / -1 for unknown or no-link speed.

        ``jack`` marks a socket on the device: a DSA switch port, or a plain
        ethernet interface that is no DSA conduit. Wi-Fi, tunnels and other
        interfaces netifd reports without a devtype are not sockets.

        Returns:
            [
                {
                    "name": str,          # "lan1", "wan", "eth0", etc.
                    "jack": bool | None,  # a socket on the device (see above)
                    "up": bool,
                    "speed_mbps": int | None,  # Mbps or None if no link / unknown
                    "duplex": str | None,      # "full" | "half" | None
                    "rx_bytes": int,
                    "tx_bytes": int,
                    "rx_packets": int,
                    "tx_packets": int,
                    "carrier": bool | None,   # physical link; None = not sent
                    "rx_errors": int | None,  # error/drop counters, None = not sent
                    "tx_errors": int | None,
                    "rx_dropped": int | None,
                    "tx_dropped": int | None,
                    "collisions": int | None,
                    "rx_crc_errors": int | None,
                },
                ...
            ]
            Sorted by name. Returns [] if the ubus object is not accessible.
        """
        result = (
            device_status
            if device_status is not None
            else await self.get_device_status()
        )

        # DSA conduits: the CPU-side interface ("eth0") the switch ports name
        # as their "conduit" (older netifd: "master"); it is not a socket.
        conduits = {
            str(dev.get(key))
            for dev in result.values()
            if isinstance(dev, dict)
            for key in ("conduit", "master")
            if isinstance(dev.get(key), str) and dev.get(key)
        }

        # An older netifd sends no devtype at all; then no entry is judged.
        devtypes_known = any(
            isinstance(dev, dict) and isinstance(dev.get("devtype"), str)
            for dev in result.values()
        )

        ports: list[dict[str, Any]] = []
        for name, dev in result.items():
            if not isinstance(dev, dict):
                continue
            # Skip bridges, loopback, VLAN sub-interfaces, and tagged interfaces
            if name.startswith(("br-", "lo")) or "@" in name or "." in name:
                continue
            # Include ethernet and DSA switch ports; skip wifi, tun, etc.
            if dev.get("devtype") not in ("ethernet", "dsa", None):
                continue

            raw_speed = dev.get("speed")
            speed_mbps, duplex = _parse_port_speed(raw_speed)

            stats = dev.get("statistics", {})
            carrier = dev.get("carrier")
            port: dict[str, Any] = {
                "name": name,
                "up": bool(dev.get("up", False)),
                "speed_mbps": speed_mbps,
                "duplex": duplex,
                "rx_bytes": int(stats.get("rx_bytes", 0)),
                "tx_bytes": int(stats.get("tx_bytes", 0)),
                "rx_packets": int(stats.get("rx_packets", 0)),
                "tx_packets": int(stats.get("tx_packets", 0)),
                "carrier": carrier if isinstance(carrier, bool) else None,
                "jack": _is_jack(name, dev.get("devtype"), conduits, devtypes_known),
            }
            # Kept from the same reply for the network intelligence engine
            # (error ratio, link flaps); None when the field is missing.
            for key in _PORT_ERROR_COUNTERS:
                port[key] = _counter(stats.get(key))
            ports.append(port)

        ports.sort(key=lambda p: p["name"])
        return ports

    async def get_port_vlan_map(self) -> dict[str, list[int]]:
        """Return mapping of port name → list of VLAN IDs from UCI network config.

        Queries uci/get for "network" config and parses:
        - DSA bridge-vlan sections (@bridge-vlan[*]) — OpenWrt 21+
        - Legacy swconfig switch_vlan sections (@switch_vlan[*]) — OpenWrt 19 and older

        Returns:
            {"lan1": [10, 20], "lan2": [10], "wan": []}
            Returns {} on any error (ACL block, UCI unavailable, parse failure).
        """
        try:
            result = await self._call(
                UBUS_UCI_OBJECT, UBUS_UCI_GET, {"config": "network"}
            )
        except (
            OpenWrtResponseError,
            OpenWrtTimeoutError,
            OpenWrtMethodNotFoundError,
            OpenWrtAuthError,
        ) as err:
            _LOGGER.debug("Port VLAN map unavailable (UCI): %s", err)
            return {}

        values = result.get("values", {})
        port_vlan: dict[str, list[int]] = {}

        for section in values.values():
            if not isinstance(section, dict):
                continue
            stype = section.get(".type", "")

            # DSA bridge-vlan — one section per VLAN:
            #   option device 'br-lan'   → the BRIDGE, not a port
            #   option vlan   '10'       → the VLAN id
            #   list   ports  'lan1:u*'  → the member ports, flag after the colon
            # Reading `device` as the port name (and expecting a `vids` list that
            # this section type does not have) yielded an always-empty map.
            if stype == "bridge-vlan":
                vid_raw = section.get("vlan") or section.get("vid")
                try:
                    vid = int(str(vid_raw).strip())
                except (ValueError, TypeError):
                    continue
                ports = section.get("ports", [])
                if isinstance(ports, str):
                    ports = [ports]
                for token in ports:
                    # "lan1:u*" / "lan3:t" / "wan" → name before the flag suffix
                    port_name = str(token).split(":")[0].strip()
                    if not port_name:
                        continue
                    port_vlan.setdefault(port_name, [])
                    if vid not in port_vlan[port_name]:
                        port_vlan[port_name].append(vid)

            # Legacy swconfig switch_vlan: ports = "0 1 2t" style string
            elif stype == "switch_vlan":
                vid_str = section.get("vid") or section.get("vlan")
                ports_str = section.get("ports", "")
                if not vid_str or not ports_str:
                    continue
                try:
                    vid = int(vid_str)
                except (ValueError, TypeError):
                    continue
                for token in str(ports_str).split():
                    # token like "1", "2t" (tagged), "0u" (untagged) — skip CPU port (usually 6)
                    port_num_str = token.rstrip("tu")
                    try:
                        port_num = int(port_num_str)
                    except (ValueError, TypeError):
                        continue
                    if port_num >= 6:
                        continue
                    port_name = f"lan{port_num}" if port_num > 0 else "wan"
                    port_vlan.setdefault(port_name, [])
                    if vid not in port_vlan[port_name]:
                        port_vlan[port_name].append(vid)

        return port_vlan

    async def get_lldp_neighbors(
        self, timeout: float = 10.0
    ) -> tuple[list[dict[str, Any]], str]:
        """Return LLDP neighbors and a status string.

        LLDP is the preferred, most authoritative source for router-to-router /
        AP-to-router wiring: it gives real link-layer neighbors plus the local
        and remote physical ports, which bridge-FDB/ARP/DHCP can only guess at.

        It is OPTIONAL. lldpd does not expose a ubus object on stock OpenWrt, so
        we probe ubus best-effort once, then read via SSH ``lldpcli show
        neighbors -f json`` through :meth:`_run_ssh`. That helper deliberately
        does NOT set ``self._ssh_fallback_used``, so reading LLDP never trips the
        degraded/SSH-fallback notification — a missing lldpd only lowers
        router-to-router confidence, it never fails setup or a poll.

        Returns:
            ``(neighbors, status)`` where status is one of the ``LLDP_STATUS_*``
            constants: ``ok`` (usable, >=1 neighbor), ``no_neighbors`` (usable,
            none seen), ``unavailable`` (lldpcli/lldpd/SSH not available),
            ``error`` (unexpected exception — only real failures).
        """
        now = time.monotonic()
        if self._lldp_checked:
            age = now - self._lldp_last_fetch
            if not self._lldp_available:
                # Cached "unavailable": do not retry an 8 s SSH connect every
                # poll. Retry occasionally though — the config-flow checklist
                # tells users to install lldpd, and that must take effect
                # without reloading the config entry.
                if age < LLDP_UNAVAILABLE_RETRY_INTERVAL:
                    return [], LLDP_STATUS_UNAVAILABLE
            elif age < LLDP_REFRESH_INTERVAL:
                # Neighbors change on the timescale of re-cabling, not of a
                # 60 s poll. Serve the cached table instead of opening an SSH
                # connection per router per poll.
                return list(self._lldp_cache), self._lldp_cache_status

        neighbors, status = await self._get_lldp_neighbors_uncached(timeout)
        self._lldp_checked = True
        self._lldp_last_fetch = now
        # "unavailable" is the only terminal state that throttles future polls;
        # "no_neighbors"/"ok" mean lldpcli works, so keep polling for changes.
        self._lldp_available = status != LLDP_STATUS_UNAVAILABLE
        self._lldp_cache = neighbors if self._lldp_available else []
        self._lldp_cache_status = status
        return neighbors, status

    async def _get_lldp_neighbors_uncached(
        self, timeout: float = 10.0
    ) -> tuple[list[dict[str, Any]], str]:
        """Do the actual ubus-probe / SSH-lldpcli fetch (see get_lldp_neighbors)."""
        # 1. Best-effort ubus probe (some builds ship a custom lldp ubus object).
        #    Any not-found/permission error caches unavailability and we fall
        #    through to SSH; this never adds rpcd churn on stock OpenWrt.
        if not self._lldp_ubus_unavailable:
            try:
                res = await self._call("lldpd", "status", {})
                neighbors = _parse_lldpcli_json(json.dumps(res)) if res else []
                # Only trust the ubus path if it actually yielded a usable shape.
                if neighbors:
                    return neighbors, LLDP_STATUS_OK
            except (
                OpenWrtMethodNotFoundError,
                OpenWrtResponseError,
                OpenWrtAuthError,
            ):
                self._lldp_ubus_unavailable = True
            except Exception:  # noqa: BLE001
                self._lldp_ubus_unavailable = True

        # 2. SSH lldpcli — the reliable path on stock OpenWrt.
        try:
            raw = await self._run_ssh(LLDP_CLI_NEIGHBORS_CMD, timeout=timeout)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("LLDP: lldpcli SSH call failed on %s: %s", self._host, err)
            return [], LLDP_STATUS_ERROR

        if raw is None:
            # No SSH, or lldpcli missing/not running (empty stdout) — optional.
            return [], LLDP_STATUS_UNAVAILABLE

        neighbors = _parse_lldpcli_json(raw)
        if not neighbors:
            return [], LLDP_STATUS_NO_NEIGHBORS
        _LOGGER.debug("LLDP: %d neighbor(s) on %s", len(neighbors), self._host)
        return neighbors, LLDP_STATUS_OK

    async def probe_lldp(self, timeout: float = 4.0) -> str:
        """Return the LLDP capability status for the config-flow checklist.

        Thin wrapper over :meth:`get_lldp_neighbors` that only surfaces the
        status string and never raises — ``LLDP_STATUS_ERROR`` on any
        unexpected failure so the checklist can render a non-blocking hint.

        Uses a short SSH timeout by default so the add-flow checklist is not
        blocked for the full poll timeout when SSH/lldpd is unavailable.
        """
        try:
            _neighbors, status = await self.get_lldp_neighbors(timeout=timeout)
            return status
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("LLDP capability probe failed on %s: %s", self._host, err)
            return LLDP_STATUS_ERROR

    async def _get_bridge_port_map(self) -> tuple[dict[int, str], str]:
        """Return the br-lan port map and how it was obtained.

        The second value is ``"cached"`` (younger than
        BRIDGE_PORT_MAP_REFRESH_INTERVAL), ``"rebuilt"`` (built just now) or
        ``"failed"`` (a rebuild was due but resolved no member: the previous
        map is returned and the rebuild is retried on the next poll).
        """
        now = time.monotonic()
        if (
            self._bridge_port_map_at
            and now - self._bridge_port_map_at < BRIDGE_PORT_MAP_REFRESH_INTERVAL
        ):
            return self._bridge_port_map, "cached"
        rebuilt = await self._rebuild_bridge_port_map()
        if rebuilt is None:
            return self._bridge_port_map, "failed"
        return rebuilt, "rebuilt"

    async def _rebuild_bridge_port_map(self) -> dict[int, str] | None:
        """Build {bridge port number: interface name} for the br-lan members.

        One ``file list /sys/class/net`` (plain entry names only, see
        :func:`_sysfs_net_names`; the static fallback names when the listing
        is denied or empty) plus one ``brport/port_no`` read per interface;
        interfaces without a ``brport`` directory are not bridge members and
        are skipped. Returns None — keeping the previous map, its timestamp
        and the remembered unknown numbers — when not a single member
        resolved, so one poll of timeouts cannot blank the port mapping for a
        whole refresh interval. A :meth:`reset_acl_blocked` that lands during
        the rebuild leaves the timestamp cleared, so the next poll rebuilds
        under the new ACL.
        """
        generation = self._bridge_port_map_gen
        try:
            listing = await self._call(
                UBUS_FILE_OBJECT, "list", {"path": "/sys/class/net", "depth": 1}
            )
            ifaces = _sysfs_net_names(listing)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("file list /sys/class/net unavailable: %s", err)
            ifaces = []
        if not ifaces:
            ifaces = list(_FALLBACK_BRIDGE_PORT_NAMES)
        port_map: dict[int, str] = {}
        for iface in ifaces:
            try:
                pno_result = await self._call(
                    UBUS_FILE_OBJECT,
                    "read",
                    {"path": f"/sys/class/net/{iface}/brport/port_no"},
                )
                pno_str = (pno_result.get("data") or "").strip()
                if pno_str:
                    port_map[int(pno_str, 16)] = iface
            except Exception:  # noqa: BLE001, S110
                # Not a bridge member (no brport directory) or denied.
                pass
        if not port_map:
            _LOGGER.debug(
                "Bridge port map rebuild resolved no member; keeping %d",
                len(self._bridge_port_map),
            )
            return None
        self._bridge_port_map = port_map
        # Numbers a member resolves now are known; the rest stay remembered.
        self._bridge_port_map_unknown -= set(port_map)
        if generation == self._bridge_port_map_gen:
            self._bridge_port_map_at = time.monotonic()
        _LOGGER.debug("Bridge port map rebuilt: %d members", len(port_map))
        return port_map

    async def get_bridge_fdb(self) -> dict[str, str]:
        """Return MAC-address → port-name mapping from the bridge forwarding database.

        Strategy (tries in order):
        1. file/read on /sys/class/net/br-lan/brforward binary (no exec needed),
           port numbers from the cached :meth:`_get_bridge_port_map`
        2. /sys/class/net/br-lan/brforward binary via SSH fallback

        Note: file/exec is intentionally NOT used — rpcd leaks memory per exec call
        when stdout is large, causing gradual RAM exhaustion over polling cycles.

        Returns:
            {"aa:bb:cc:dd:ee:ff": "lan1", ...}
            Returns {} on total failure.
        """

        # Method 1: file/read on brforward binary (avoids file/exec memory leak).
        # ``base64`` is required: without it rpcd hands the binary file back
        # as an (empty) C string, which made every poll fall through to SSH
        # before v1.38.3. A successful read is final, even when the table is empty;
        # SSH remains the fallback for a denied or failed ubus read only.
        try:
            port_no_map, map_state = await self._get_bridge_port_map()
            result = await self._call(
                UBUS_FILE_OBJECT,
                "read",
                {"path": "/sys/class/net/br-lan/brforward", "base64": True},
            )
        except (
            OpenWrtResponseError,
            OpenWrtTimeoutError,
            OpenWrtMethodNotFoundError,
            OpenWrtAuthError,
        ) as err:
            _LOGGER.debug("Bridge FDB via file/read unavailable: %s", err)
        else:
            raw = result.get("data", "") or ""
            try:
                fdb_bytes = base64.b64decode(raw, validate=True) if raw else b""
            except (binascii.Error, ValueError):
                _LOGGER.debug("Bridge FDB via file/read: reply is not base64")
                fdb_bytes = b""
            numbers = _brforward_port_numbers(fdb_bytes)
            missing = numbers - set(port_no_map) - self._bridge_port_map_unknown
            if missing and map_state == "cached":
                # A port joined the bridge since the map was built (or the
                # map is stale): rebuild once now. A map built or attempted
                # in this poll already is not rebuilt again.
                rebuilt = await self._rebuild_bridge_port_map()
                if rebuilt is not None:
                    port_no_map, map_state = rebuilt, "rebuilt"
            if missing and map_state == "rebuilt":
                # Numbers no member resolves even in a fresh map are
                # remembered (accumulating), so they cannot force a rebuild
                # per poll; a failed rebuild remembers nothing.
                self._bridge_port_map_unknown |= numbers - set(port_no_map)
            fdb = _parse_brforward(fdb_bytes, port_no_map)
            _LOGGER.debug("Bridge FDB via file/read: %d entries", len(fdb))
            return fdb

        # Method 2: /sys/class/net/br-lan/brforward binary via SSH (no bridge binary)
        try:
            port_map_cmd = (
                "for iface in $(ls /sys/class/net/); do "
                "  pn=$(cat /sys/class/net/$iface/brport/port_no 2>/dev/null); "
                '  [ -n "$pn" ] && echo "$pn $iface"; '
                "done"
            )
            port_out = await self._run_ssh(port_map_cmd)
            if not port_out:
                return {}
            port_no_map: dict[int, str] = {}
            for line in port_out.splitlines():
                parts = line.strip().split()
                if len(parts) == 2:
                    try:
                        port_no_map[int(parts[0], 16)] = parts[1]
                    except ValueError:
                        pass
            if not port_no_map:
                return {}

            # Read brforward binary directly via SSH (raw bytes, no base64 needed).
            # The output stream contains NUL bytes — must use the binary helper.
            fdb_bytes = await self._run_ssh_binary(
                "cat /sys/class/net/br-lan/brforward", timeout=8.0
            )
            fdb = _parse_brforward(fdb_bytes or b"", port_no_map)
            _LOGGER.debug("Bridge FDB via brforward SSH: %d entries", len(fdb))
            return fdb
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Bridge FDB SSH fallback failed: %s", err)
            return {}

    async def get_arp_table(self) -> dict[str, str]:
        """Return MAC-address → IPv4 mapping from the ARP/neighbour table.

        Strategy (tries in order):
        1. file/read on /proc/net/arp (text, no exec — see get_bridge_fdb note)
        2. `cat /proc/net/arp` via SSH fallback

        Only complete entries (flags & 0x2) are returned. Resolves devices
        with static IPs that never appear in the DHCP lease table.

        Returns:
            {"aa:bb:cc:dd:ee:ff": "192.168.1.23", ...} — {} on total failure.
        """
        try:
            result = await self._call(
                UBUS_FILE_OBJECT,
                "read",
                {"path": "/proc/net/arp"},
            )
        except (
            OpenWrtResponseError,
            OpenWrtTimeoutError,
            OpenWrtMethodNotFoundError,
            OpenWrtAuthError,
        ) as err:
            _LOGGER.debug("ARP table via file/read unavailable: %s", err)
        else:
            # A successful read is final, even without complete entries yet;
            # falling through to SSH here would cost one login per poll.
            raw = result.get("data", "") or ""
            arp = _parse_proc_net_arp(raw)
            _LOGGER.debug("ARP table via file/read: %d entries", len(arp))
            if _arp_read_truncated(raw):
                await self._merge_host_hints(arp)
            return arp

        try:
            arp_out = await self._run_ssh("cat /proc/net/arp")
            arp = _parse_proc_net_arp(arp_out or "")
            _LOGGER.debug("ARP table via SSH: %d entries", len(arp))
            return arp
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("ARP table SSH fallback failed: %s", err)
            return {}

    async def _merge_host_hints(self, arp: dict[str, str]) -> None:
        """Add MAC → IPv4 pairs from ``luci-rpc getHostHints`` missing in ``arp``.

        Only called when rpcd truncated the /proc/net/arp read (4 KiB).
        Rows from the ARP table win; hints only fill MACs that the
        truncation dropped. No SSH fallback — a blocked call keeps ``arp``.
        The router is asked at most every ``HOST_HINTS_REFRESH_SECONDS``.
        """
        now = time.monotonic()
        if (
            self._host_hints_at is None
            or now - self._host_hints_at >= HOST_HINTS_REFRESH_SECONDS
        ):
            await self._refresh_host_hints(now)
        added = 0
        for mac, ip in self._host_hints.items():
            if mac not in arp:
                arp[mac] = ip
                added += 1
        _LOGGER.debug("ARP read truncated, %d entries added from host hints", added)

    async def _refresh_host_hints(self, now: float) -> None:
        """Read the host hints; a failed call keeps the last answer."""
        try:
            hints = await self._call("luci-rpc", "getHostHints", {})
        except (
            OpenWrtResponseError,
            OpenWrtTimeoutError,
            OpenWrtMethodNotFoundError,
            OpenWrtAuthError,
        ) as err:
            _LOGGER.debug("ARP read truncated, getHostHints unavailable: %s", err)
            return
        self._host_hints = _parse_host_hints(hints)
        self._host_hints_at = now

    async def get_trunk_port_map(
        self,
        fdb: dict[str, str] | None = None,
        arp: dict[str, str] | None = None,
    ) -> dict[str, str]:
        """Return {host_ip → port_name} by combining ARP table + bridge FDB.

        Args:
            fdb: Pre-fetched MAC → port map; fetched via get_bridge_fdb()
                when None (avoids a duplicate FDB read per poll cycle).
            arp: Pre-fetched MAC → IP map; fetched via get_arp_table()
                when None.

        Returns empty dict on failure (graceful degradation).
        """
        try:
            if fdb is None:
                fdb = await self.get_bridge_fdb()
            if not fdb:
                return {}
            if arp is None:
                arp = await self.get_arp_table()
            result = {ip: fdb[mac] for mac, ip in arp.items() if mac in fdb}
            _LOGGER.debug("Trunk port map (ARP+FDB): %s", result)
            return result
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("get_trunk_port_map failed: %s", err)
            return {}

    async def get_active_connections(self) -> int:
        """Return count of active network connections from nf_conntrack.

        Tries two paths in order:
        1. /proc/sys/net/netfilter/nf_conntrack_count  — single integer, OpenWrt 21+
        2. /proc/net/nf_conntrack                      — the table, count non-empty
           lines; bounded (CONNTRACK_TABLE_TIMEOUT_S, CONNTRACK_TABLE_MAX_BYTES,
           CONNTRACK_TABLE_MAX_LINES, see ``_count_conntrack_lines``)

        Returns 0 if neither path is readable (module not loaded or ACL blocked)
        or the table read timed out; ``last_conntrack_count_complete`` is then
        None and the callers show "unknown", not 0 (1.49.3).
        ``last_conntrack_count_complete`` tells the callers whether the number
        is the full count (True), a lower bound of a cut-off table read
        (False) or no count at all (None).

        Returns:
            Count of active connections (int).
        """
        # --- Traffic Analytics (Phase 5) ---
        self.last_conntrack_count_source = None
        # --- Ende Traffic Analytics ---
        self.last_conntrack_count_complete = None
        # Fast path: single-number file (preferred, much smaller read)
        try:
            result = await self._call(
                "file",
                "read",
                {"path": "/proc/sys/net/netfilter/nf_conntrack_count"},
            )
            data: str = result.get("data", "").strip()
            if data.isdigit():
                # --- Traffic Analytics (Phase 5) ---
                self.last_conntrack_count_source = "count_file"
                # --- Ende Traffic Analytics ---
                self.last_conntrack_count_complete = True
                return int(data)
        except (OpenWrtResponseError, OpenWrtTimeoutError, OpenWrtMethodNotFoundError):
            pass

        # Fallback: the conntrack table, bounded in time, bytes and lines
        try:
            async with asyncio.timeout(CONNTRACK_TABLE_TIMEOUT_S):
                result = await self._call(
                    "file",
                    "read",
                    {"path": "/proc/net/nf_conntrack"},
                )
            data = result.get("data", "") if isinstance(result, dict) else ""
            if isinstance(data, str) and data:
                count, complete = _count_conntrack_lines(data)
                # --- Traffic Analytics (Phase 5) ---
                self.last_conntrack_count_source = "table_scan"
                # --- Ende Traffic Analytics ---
                self.last_conntrack_count_complete = complete
                return count
        except TimeoutError:
            _LOGGER.debug("nf_conntrack table read took too long; no count")
        except (
            OpenWrtResponseError,
            OpenWrtTimeoutError,
            OpenWrtMethodNotFoundError,
        ) as err:
            _LOGGER.warning(
                "Could not read nf_conntrack (module not loaded or ACL blocked): %s",
                err,
            )

        return 0

    # ------------------------------------------------------------------
    # Update management
    # ------------------------------------------------------------------

    async def check_package_updates(self) -> dict[str, Any]:
        """Determine upgradable packages with the router's package manager.

        Runs ``apk`` (OpenWrt >= 25) or ``opkg`` over SSH: refresh the feed
        indexes, then list upgradable packages. Only for an explicit user
        action — it downloads the indexes and writes them to the router, so
        it must never run from the poll path. ubus cannot do this: the rpcd
        ACL restricts file/exec to /etc/init.d/rpcd.

        A failed index refresh (e.g. one unreachable feed) is not fatal; the
        list then reflects the indexes that were fetched and
        ``index_refreshed`` is False.

        Returns:
            {"package_manager": "apk" | "opkg", "index_refreshed": bool,
             "packages": [{"name", "current", "available"}, ...]}

        Raises:
            OpenWrtUpdateCheckError: SSH unavailable, timeout, no package
                manager, or the package list could not be read.
        """
        try:
            rc, stdout, stderr = await self._asyncssh_run(
                _UPDATE_CHECK_SCRIPT, timeout=UPDATE_CHECK_SSH_TIMEOUT, binary=False
            )
        finally:
            # Button press outside a poll: do not keep the session open.
            await self._asyncssh_request_release()

        if rc == SUBPROCESS_RC_TIMEOUT:
            raise OpenWrtUpdateCheckError(
                f"Update check timed out after {UPDATE_CHECK_SSH_TIMEOUT:.0f} s — "
                "the router may still be refreshing its package lists; "
                "try again in a few minutes"
            )
        if rc == 255:
            raise OpenWrtUpdateCheckError(
                "SSH login denied — the update check needs SSH access with the "
                "configured credentials or an SSH key"
            )
        if rc < 0:
            reason = stderr.decode(errors="replace").strip() or "unknown error"
            raise OpenWrtUpdateCheckError(f"SSH connection failed: {reason}")

        assert isinstance(stdout, str)
        markers: dict[str, str] = {}
        body: list[str] = []
        for line in stdout.splitlines():
            if line.startswith("@@") and "=" in line:
                key, _, value = line[2:].partition("=")
                markers[key] = value.strip()
            else:
                body.append(line)

        manager = markers.get("pm")
        if manager is None:
            raise OpenWrtUpdateCheckError(
                f"Update check returned unexpected output (exit code {rc})"
            )
        if manager not in ("apk", "opkg"):
            raise OpenWrtUpdateCheckError(
                "No supported package manager (apk or opkg) found on the router"
            )

        text = "\n".join(body)
        packages = (
            parse_apk_upgradable(text)
            if manager == "apk"
            else parse_opkg_upgradable(text)
        )
        if markers.get("list_rc") != "0" and not packages:
            raise OpenWrtUpdateCheckError(
                f"{manager} could not list the upgradable packages"
            )

        index_refreshed = markers.get("update_rc") == "0"
        if not index_refreshed:
            _LOGGER.warning(
                "%s update did not refresh all package indexes on %s — "
                "the update list may be incomplete",
                manager,
                self._host,
            )
        return {
            "package_manager": manager,
            "index_refreshed": index_refreshed,
            "packages": packages,
        }

    # ------------------------------------------------------------------
    # Service Management (procd / rc)
    # ------------------------------------------------------------------

    async def get_services(
        self, names: list[str] | None = None
    ) -> list[dict[str, Any]]:
        """Return status for OpenWrt system services.

        ``running`` comes from procd ``service/list`` on every call. procd
        hosts that object, so it costs rpcd nothing and forks nothing.

        The init script list and the ``enabled`` flags come from rpcd
        ``rc/list``, fetched only every ``RC_LIST_REFRESH_INTERVAL`` seconds
        (see :meth:`_get_rc_enabled`). rpcd before 2026-05-31 (upstream
        d06d2a8 "rc: fix memory leak of list request context") never frees the
        request context of an ``rc/list`` call, ~4.7 KB each. Called once per
        poll, that grew rpcd on OpenWrt 25.12.1 (rpcd 2025.12.03) to >100 MB
        RSS within 17 days. Every call also forked one ``running`` check per
        init script (~1.3 s on a Cudy WR3000).

        If ``service/list`` is not available (ACL), falls back to a full
        ``rc/list`` with running check on every call, as before.

        Args:
            names: Optional list of service names to include.
                   If None, all discovered services are returned.

        Returns:
            List of dicts:  {"name": str, "running": bool, "enabled": bool | None}
        """
        try:
            result = await self._call("service", "list", {})
        except (
            OpenWrtMethodNotFoundError,
            OpenWrtResponseError,
            OpenWrtAuthError,
        ) as err:
            _LOGGER.debug("service/list not available: %s", err)
            result = None

        if not isinstance(result, dict):
            self.service_instances = None
            return await self._get_services_rc_list(names)

        running: dict[str, bool] = {}
        instances_seen: dict[str, dict[str, dict[str, Any]]] = {}
        for svc_name, info in result.items():
            if not isinstance(info, dict):
                continue
            instances = info.get("instances", {})
            if not isinstance(instances, dict):
                instances = {}
            running[svc_name] = any(
                inst.get("running", False)
                for inst in instances.values()
                if isinstance(inst, dict)
            )
            instances_seen[svc_name] = {
                str(inst_name): {
                    "pid": _counter(inst.get("pid")),
                    "running": inst.get("running") is True,
                }
                for inst_name, inst in instances.items()
                if isinstance(inst, dict)
            }
        self.service_instances = instances_seen
        enabled = await self._get_rc_enabled()
        enabled = await self._recheck_rc_enabled_when_down(enabled, running)

        # Union: init scripts without a procd instance (e.g. firewall) are only
        # known from rc/list; they are "not running", exactly as rc/list said.
        services = [
            {
                "name": svc_name,
                "running": running.get(svc_name, False),
                "enabled": enabled.get(svc_name) if enabled is not None else None,
            }
            for svc_name in sorted(set(running) | set(enabled or {}))
        ]
        _LOGGER.debug(
            "Fetched %d services via service/list (+ cached rc/list)", len(services)
        )
        if names is not None:
            services = [s for s in services if s["name"] in names]
        return services

    async def _recheck_rc_enabled_when_down(
        self, enabled: dict[str, bool] | None, running: Mapping[str, bool]
    ) -> dict[str, bool] | None:
        """Fresh "enabled" flags while a watched service is down.

        A service switched off over SSH or LuCI must not count as "enabled,
        but not running" for hours. Reads again when the service goes down and
        every ``RC_LIST_DOWN_REFRESH_INTERVAL`` seconds after that; without a
        fresh answer its flag is unknown. No extra call while all is well.
        """
        down = frozenset(
            name
            for name in RC_LIST_WATCHED_SERVICES
            if (enabled or {}).get(name) is True and not running.get(name, False)
        )
        started = time.monotonic()
        newly_down = bool(down - self._rc_watched_down)
        self._rc_watched_down = down
        if not down or enabled is None:
            return enabled
        just_read = (
            self._rc_enabled_fetched_at is not None
            and started - self._rc_enabled_fetched_at < 1.0
        )
        if not just_read:
            enabled = await self._get_rc_enabled(
                0.0 if newly_down else RC_LIST_DOWN_REFRESH_INTERVAL
            )
        read_at = self._rc_enabled_read_at
        if (
            read_at is None
            or self._rc_enabled_fetched_at is None
            or read_at < self._rc_enabled_fetched_at
        ):  # the last attempt failed: the old flag proves nothing
            return {k: v for k, v in (enabled or {}).items() if k not in down}
        return enabled

    async def _get_rc_enabled(
        self, max_age: float = RC_LIST_REFRESH_INTERVAL
    ) -> dict[str, bool] | None:
        """Return init.d script name -> enabled from rpcd rc/list, cached.

        Called at most every ``max_age`` seconds (normally six hours), because
        each rc/list call leaks memory in rpcd before 2026-05-31 (see
        :meth:`get_services`). ``skip_running_check`` saves the per-script
        fork; older rpcd ignores the unknown argument. A failed fetch keeps
        the previous result and is throttled the same way.
        """
        now = time.monotonic()
        if (
            self._rc_enabled_fetched_at is not None
            and now - self._rc_enabled_fetched_at < max_age
        ):
            return self._rc_enabled

        try:
            result = await self._call("rc", "list", {"skip_running_check": True})
        except (
            OpenWrtMethodNotFoundError,
            OpenWrtResponseError,
            OpenWrtAuthError,
        ) as err:
            _LOGGER.debug("rc/list not available: %s", err)
        else:
            if isinstance(result, dict):
                self._rc_enabled = {
                    svc_name: bool(info.get("enabled", 0))
                    for svc_name, info in result.items()
                    if isinstance(info, dict)
                }
                self._rc_enabled_read_at = now
        self._rc_enabled_fetched_at = now
        return self._rc_enabled

    async def _get_services_rc_list(
        self, names: list[str] | None = None
    ) -> list[dict[str, Any]]:
        """Fallback for get_services when procd service/list is not available.

        Full rc/list with running check on every call. Leaks rpcd memory on
        rpcd before 2026-05-31, so it is only used when the cheap path fails.
        """
        services: list[dict[str, Any]] = []
        try:
            result = await self._call("rc", "list", {})
        except (
            OpenWrtMethodNotFoundError,
            OpenWrtResponseError,
            OpenWrtAuthError,
        ) as err:
            # Asked again now and then while it fails: warn only once.
            _LOGGER.log(
                logging.DEBUG if self._services_warned else logging.WARNING,
                "Could not fetch service list (service/list + rc/list failed): %s",
                err,
            )
            self._services_warned = True
            return services
        if isinstance(result, dict):
            for svc_name, info in result.items():
                if not isinstance(info, dict):
                    continue
                services.append(
                    {
                        "name": svc_name,
                        "running": bool(info.get("running", 0)),
                        "enabled": bool(info.get("enabled", 0)),
                    }
                )
        _LOGGER.debug("Fetched %d services via rc/list", len(services))
        if names is not None:
            services = [s for s in services if s["name"] in names]
        return services

    async def control_service(self, name: str, action: str) -> bool:
        """Start, stop, restart, enable, or disable a procd/rc service.

        Args:
            name:   Service name (e.g. "dnsmasq", "firewall").
            action: One of "start", "stop", "restart", "enable", "disable".

        Returns:
            True on success, False on failure.
        """
        _LOGGER.info("Service control: %s %s", action, name)
        if action not in ("enable", "disable"):
            # Before the call: the process changes while it runs.
            self.service_actions[name] = time.time()
        try:
            await self._call("rc", "init", {"name": name, "action": action})
            _LOGGER.debug("Service %s %s OK", name, action)
            if action in ("enable", "disable"):
                # Re-read the enabled flags on the next poll instead of
                # waiting out RC_LIST_REFRESH_INTERVAL.
                self._rc_enabled_fetched_at = None
            return True
        except (OpenWrtMethodNotFoundError, OpenWrtResponseError) as err:
            _LOGGER.error("Failed to %s service %s: %s", action, name, err)
            return False

    # ------------------------------------------------------------------
    # Self-healing write path (Phase 7, package C2-A) – no caller yet
    # ------------------------------------------------------------------

    async def restart_service_typed(self, name: str) -> ServiceCallResult:
        """Restart one service of the self-healing set with exactly one call.

        The only router write of self-healing (plan
        docs/plans/2026-12-06-self-healing-c2-schreibweg.md, section 1).
        Unlike :meth:`control_service` it accepts only
        :data:`HEAL_SERVICE_NAMES`, never retries, never re-logs in after
        sending, never falls back to SSH and tells a refusal (``rejected``)
        apart from an unknown router state (``inconclusive``).

        Raises:
            ValueError: ``name`` is not in the closed set (before any
                network access).
        """
        return await self._service_call_typed(name, "restart")

    async def _service_call_typed(self, name: str, action: str) -> ServiceCallResult:
        """Validate, prepare the session, then send one ``rc init``."""
        _validate_heal_service_call(name, action)

        def rejected(code: ServiceCallCode) -> ServiceCallResult:
            _LOGGER.warning(
                "Self-healing service call %s %s not sent: %s", action, name, code
            )
            return ServiceCallResult(ServiceCallOutcome.REJECTED, code, name, action)

        if self._closing:
            return rejected(ServiceCallCode.API_CLOSING)
        # Checked and claimed before the first await: no second rc init for
        # the same service while one is under way.
        if name in self._heal_calls_in_flight:
            return rejected(ServiceCallCode.BUSY)
        self._heal_calls_in_flight.add(name)
        try:
            return await self._service_call_typed_locked(name, action, rejected)
        finally:
            self._heal_calls_in_flight.discard(name)

    async def _service_call_typed_locked(
        self,
        name: str,
        action: str,
        rejected: Callable[[ServiceCallCode], ServiceCallResult],
    ) -> ServiceCallResult:
        """Session preparation and the one send, under the in-flight claim."""
        if self._auth_failure_count >= _MAX_AUTH_FAILURES:
            if time.monotonic() < self._auth_backoff_until:
                return rejected(ServiceCallCode.AUTH_BACKOFF)
            # Backoff expired: reset as _call does.
            self._auth_failure_count = 0
        # An expiring or missing session is renewed BEFORE sending; after the
        # call nothing is renewed or repeated (a second call could restart
        # the service twice).
        try:
            if self._token == DEFAULT_SESSION_ID:
                await self.login()
            else:
                await self._ensure_fresh_token()
        except OpenWrtAuthError:
            self._note_login_failure()
            return rejected(ServiceCallCode.LOGIN_FAILED)
        except Exception as err:  # noqa: BLE001 - nothing was sent yet
            _LOGGER.debug("Self-healing login failed: %s", type(err).__name__)
            return rejected(ServiceCallCode.LOGIN_FAILED)

        # Before the call, as control_service: the process changes while it
        # runs, and the service sensors must see a restart that may have run.
        self.service_actions[name] = time.time()
        result = await self._send_service_call(name, action)
        log = _LOGGER.info if result.succeeded else _LOGGER.warning
        log(
            "Self-healing service call %s %s: %s (%s)",
            action,
            name,
            result.outcome,
            result.code,
        )
        return result

    async def _send_service_call(self, name: str, action: str) -> ServiceCallResult:
        """POST one ``rc init`` and map the answer; never raises, never retries.

        Exceptions are reduced to fixed codes: their text can carry the
        router URL, so it is not logged.
        """

        def done(
            outcome: ServiceCallOutcome,
            code: ServiceCallCode,
            status: int | None = None,
        ) -> ServiceCallResult:
            return ServiceCallResult(outcome, code, name, action, status)

        inconclusive = ServiceCallOutcome.INCONCLUSIVE
        payload = self._build_call("rc", "init", {"name": name, "action": action})
        timeout = aiohttp.ClientTimeout(
            total=SERVICE_CALL_TIMEOUT_SECONDS,
            connect=min(5, SERVICE_CALL_TIMEOUT_SECONDS),
            sock_connect=min(5, SERVICE_CALL_TIMEOUT_SECONDS),
            sock_read=SERVICE_CALL_TIMEOUT_SECONDS,
        )
        try:
            async with self._session.post(
                self._ubus_url,
                json=payload,
                timeout=timeout,
                ssl=self._ssl_context,
                # A redirect would carry the token to another address.
                allow_redirects=False,
            ) as resp:
                if resp.status == 403:
                    return done(
                        ServiceCallOutcome.REJECTED, ServiceCallCode.HTTP_FORBIDDEN
                    )
                if resp.status != 200:
                    return done(inconclusive, ServiceCallCode.HTTP_ERROR)
                try:
                    data = await resp.json(content_type=None)
                except Exception:  # noqa: BLE001 - any parse failure
                    return done(inconclusive, ServiceCallCode.MALFORMED_RESPONSE)
        except aiohttp.ClientConnectorError:
            # Connect failed, so nothing was sent; still reported as
            # inconclusive (conservative, plan C2: connection errors).
            return done(inconclusive, ServiceCallCode.CONNECT_FAILED)
        except TimeoutError:
            return done(inconclusive, ServiceCallCode.TIMEOUT)
        except aiohttp.ClientError:
            return done(inconclusive, ServiceCallCode.CONNECTION_LOST)
        except Exception as err:  # noqa: BLE001 - never raise from a write
            _LOGGER.debug("Self-healing service call failed: %s", type(err).__name__)
            return done(inconclusive, ServiceCallCode.UNEXPECTED_ERROR)

        if not isinstance(data, dict):
            return done(inconclusive, ServiceCallCode.MALFORMED_RESPONSE)
        if "error" in data:
            error = data["error"]
            code = error.get("code") if isinstance(error, dict) else None
            if code == _RPC_ACCESS_DENIED:
                return done(ServiceCallOutcome.REJECTED, ServiceCallCode.ACCESS_DENIED)
            return done(inconclusive, ServiceCallCode.RPC_ERROR)
        envelope = data.get("result")
        if not isinstance(envelope, list) or not envelope:
            return done(inconclusive, ServiceCallCode.MALFORMED_RESPONSE)
        status = envelope[0]
        if type(status) is not int:
            return done(inconclusive, ServiceCallCode.MALFORMED_RESPONSE)
        if status == UBUS_STATUS_OK:
            return done(ServiceCallOutcome.OK, ServiceCallCode.OK, status)
        rejected_code = _SERVICE_CALL_REJECTED_STATUS.get(status)
        if rejected_code is not None:
            return done(ServiceCallOutcome.REJECTED, rejected_code, status)
        if status == UBUS_STATUS_TIMEOUT:
            return done(inconclusive, ServiceCallCode.UBUS_TIMEOUT, status)
        return done(inconclusive, ServiceCallCode.UNKNOWN_STATUS, status)

    async def async_session_access(
        self, scope: str, ubus_object: str, function: str
    ) -> bool | None:
        """Ask rpcd whether this session may call ``ubus_object``/``function``.

        Read-only (``session access``); for the self-healing preflight only,
        never in the poll. Returns True/False as rpcd answers, None when the
        answer is unknown (error, timeout, unexpected reply).

        Raises:
            ValueError: an argument is not a non-empty exact ``str``.
        """
        for value in (scope, ubus_object, function):
            if type(value) is not str or not value:
                raise ValueError("session access needs non-empty str arguments")
        try:
            result = await self._call(
                "session",
                "access",
                {"scope": scope, "object": ubus_object, "function": function},
            )
        except Exception as err:  # noqa: BLE001 - unknown is None, never raise
            _LOGGER.debug("session access unknown: %s", type(err).__name__)
            return None
        access = result.get("access") if isinstance(result, dict) else None
        if type(access) is not bool:
            _LOGGER.debug("session access unknown: no boolean answer")
            return None
        _LOGGER.debug("session access %s/%s: %s", ubus_object, function, access)
        return access

    # ------------------------------------------------------------------
    # Internal helpers – ubus call machinery
    # ------------------------------------------------------------------

    async def _call(
        self,
        ubus_object: str,
        method: str,
        params: dict[str, Any],
        retry_on_auth: bool = True,
    ) -> dict[str, Any]:
        """Execute a ubus call with automatic session renewal on auth failure.

        Args:
            ubus_object: ubus object path (e.g. 'system', 'iwinfo').
            method: ubus method (e.g. 'board', 'info').
            params: Method parameters dict.
            retry_on_auth: Re-login once if session is expired.

        Returns:
            Result dict from ubus.

        Raises:
            OpenWrtMethodNotFoundError: Method/object not found on router.
            OpenWrtAuthError: Auth failed even after re-login attempt.
            OpenWrtResponseError: Unexpected or malformed response.
        """
        # C-1: reject new calls when API is shutting down
        if self._closing:
            raise OpenWrtConnectionError("OpenWrtAPI is closing – call rejected")

        # P-6: if repeated auth failures suggest wrong credentials, stop
        # hammering. Checked before ANY login — including the proactive token
        # refresh below — so no login happens while the backoff is active.
        if self._auth_failure_count >= _MAX_AUTH_FAILURES:
            now = time.monotonic()
            if now < self._auth_backoff_until:
                raise OpenWrtAuthBackoffError(
                    "Authentication blocked after repeated failures — "
                    "check credentials (backoff active)"
                )
            # Backoff expired: reset and try again
            self._auth_failure_count = 0

        try:
            await self._ensure_fresh_token()
        except OpenWrtAuthError:
            self._note_login_failure()
            raise

        # Short-circuit methods already confirmed ACL-blocked this session.
        # Re-trying them only fails again and (pre-cache) triggered a useless
        # re-login each poll — the main driver of rpcd session churn on
        # ACL-restricted routers. Treat as method-not-found without any call.
        cache_key = self._acl_cache_key(ubus_object, method, params)
        if cache_key in self._acl_blocked:
            raise OpenWrtMethodNotFoundError(
                f"rpcd ACL blocks {'/'.join(cache_key)} (cached this session)"
            )

        payload = self._build_call(ubus_object, method, params)
        try:
            result = await self._raw_call(payload)
            # Successful call resets the auth failure counter
            self._auth_failure_count = 0
            return result
        except OpenWrtAuthError:
            if retry_on_auth:
                _LOGGER.debug("Session expired, attempting re-login")
                try:
                    await self.login()
                    self._auth_failure_count = 0
                except OpenWrtAuthError:
                    self._note_login_failure()
                    raise
                payload = self._build_call(ubus_object, method, params)
                try:
                    return await self._raw_call(payload)
                except OpenWrtAuthError:
                    # Re-login succeeded but method STILL returns -32002
                    # → genuine ACL restriction, NOT a credential issue.
                    # Remember it so future polls skip the call + re-login
                    # entirely (see the short-circuit above), then convert to
                    # MethodNotFoundError so the coordinator does not trigger
                    # ConfigEntryAuthFailed.
                    self._acl_blocked.add(cache_key)
                    raise OpenWrtMethodNotFoundError(
                        f"rpcd ACL blocks {'/'.join(cache_key)} "
                        f"(authenticated OK, method not permitted)"
                    ) from None
            raise

    def _note_login_failure(self) -> None:
        """Count a rejected login and arm the exponential auth backoff."""
        self._auth_failure_count += 1
        # Exponential backoff: 30s, 60s, 120s … capped at 300s
        backoff = min(30 * (2 ** (self._auth_failure_count - 1)), 300)
        self._auth_backoff_until = time.monotonic() + backoff
        _LOGGER.warning(
            "Auth failure %d/%d — next retry in %ds",
            self._auth_failure_count,
            _MAX_AUTH_FAILURES,
            backoff,
        )

    @staticmethod
    def _acl_cache_key(
        ubus_object: str, method: str, params: dict[str, Any]
    ) -> tuple[str, ...]:
        """Build the ``_acl_blocked`` cache key for a ubus call.

        rpcd's ``file`` object enforces its ACL per PATH, not per method — a
        denial for one path (e.g. an uncovered /proc entry) must not
        short-circuit reads of other, permitted paths for the rest of the
        session. The ``uci`` object likewise enforces per CONFIG file — a
        denied config (e.g. the ddns probe on a router without ddns grants)
        must not kill uci access to wireless/system and push every later
        poll into the SSH fallback. Everything else is denied per
        object/method.
        """
        if ubus_object == "file":
            # read/write/stat/list use "path"; exec names its target "command".
            target = params.get("path") or params.get("command")
            if isinstance(target, str):
                return (ubus_object, method, target)
        if ubus_object == "uci":
            config = params.get("config")
            if isinstance(config, str):
                return (ubus_object, method, config)
        return (ubus_object, method)

    def _build_call(
        self,
        ubus_object: str,
        method: str,
        params: dict[str, Any],
        use_default_session: bool = False,
    ) -> dict[str, Any]:
        """Build a ubus JSON-RPC 2.0 request payload.

        Args:
            ubus_object: ubus object (first positional param to call).
            method: ubus method (second positional param).
            params: method params dict (third positional param).
            use_default_session: Use the null session for login calls.

        Returns:
            JSON-serialisable dict.
        """
        self._rpc_id += 1
        token = DEFAULT_SESSION_ID if use_default_session else self._token
        return {
            "jsonrpc": "2.0",
            "id": self._rpc_id,
            "method": "call",
            "params": [token, ubus_object, method, params],
        }

    async def _raw_call(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Send payload to the ubus endpoint and decode the response.

        Args:
            payload: JSON-RPC payload dict.

        Returns:
            The 'result[1]' dict from the ubus response (actual data).

        Raises:
            OpenWrtCertificateError: The certificate check refused the router
                (a kind of OpenWrtConnectionError).
            OpenWrtConnectionError: Network error / router unreachable.
            OpenWrtTimeoutError: Request timed out.
            OpenWrtAuthError: ubus returned PERMISSION_DENIED.
            OpenWrtMethodNotFoundError: ubus returned METHOD_NOT_FOUND / NOT_FOUND.
            OpenWrtResponseError: Any other error or malformed response.
        """
        ubus_object = payload.get("params", ["", ""])[1]
        method = payload.get("params", ["", "", ""])[2]
        _LOGGER.debug("ubus call → %s/%s", ubus_object, method)

        try:
            async with self._session.post(
                self._ubus_url,
                json=payload,
                timeout=self._timeout,
                ssl=self._ssl_context,
            ) as resp:
                if resp.status == 403:
                    raise OpenWrtAuthError("HTTP 403 – access denied by router")
                if resp.status != 200:
                    raise OpenWrtResponseError(
                        f"Router returned HTTP {resp.status} for {ubus_object}/{method}"
                    )

                try:
                    data: dict[str, Any] = await resp.json(content_type=None)
                except Exception as parse_err:
                    raise OpenWrtResponseError(
                        f"Failed to parse JSON response: {parse_err}"
                    ) from parse_err

        except aiohttp.ClientConnectorError as err:
            message = f"Cannot connect to {self._ubus_url}: {err}"
            # Only with the check chosen: over HTTP a redirect can end at a
            # refused certificate after the login has already been sent.
            if self._protocol == PROTOCOL_HTTPS and isinstance(
                err, aiohttp.ClientConnectorCertificateError
            ):
                raise OpenWrtCertificateError(message) from err
            raise OpenWrtConnectionError(message) from err
        except TimeoutError as err:
            raise OpenWrtTimeoutError(
                f"Request to {self._ubus_url} timed out after {self._timeout.total}s"
            ) from err
        except aiohttp.ClientError as err:
            raise OpenWrtConnectionError(
                f"Network error communicating with {self._ubus_url}: {err}"
            ) from err

        # Handle JSON-RPC level errors (e.g. rpcd access denied before ubus dispatch)
        if "error" in data:
            rpc_error = data["error"]
            error_code = rpc_error.get("code", 0)
            error_msg = rpc_error.get("message", "unknown")
            # -32002: rpcd access denied. Two root causes that look identical:
            #   (a) method not in user's ACL  → permanent, should not re-login
            #   (b) session token invalid/expired (e.g. rpcd restarted) → transient
            # Raise OpenWrtAuthError so _call re-logins and retries once.
            # If the retry also returns -32002 it's a genuine ACL restriction and
            # OpenWrtAuthError propagates to the caller (who treats it as ACL blocked).
            if error_code == -32002:
                raise OpenWrtAuthError(
                    f"rpcd access denied for {ubus_object}/{method}: {error_msg}"
                )
            raise OpenWrtResponseError(
                f"JSON-RPC error {error_code} for {ubus_object}/{method}: {error_msg}"
            )

        # Decode JSON-RPC envelope
        rpc_result = data.get("result")
        if not isinstance(rpc_result, (list, tuple)) or len(rpc_result) < 1:
            # H-3: never include raw response data in error strings — it may
            # contain session tokens or other secrets.
            raise OpenWrtResponseError(
                f"Malformed ubus response for {ubus_object}/{method} "
                f"(keys: {list(data.keys()) if isinstance(data, dict) else type(data).__name__})"
            )

        status_code: int = rpc_result[0]
        result_data: dict[str, Any] = rpc_result[1] if len(rpc_result) > 1 else {}

        if status_code == UBUS_STATUS_OK:
            return result_data if isinstance(result_data, dict) else {}

        if status_code == UBUS_STATUS_PERMISSION_DENIED:
            raise OpenWrtAuthError(
                f"ubus permission denied for {ubus_object}/{method} "
                f"(status={status_code}) – session may have expired"
            )

        if status_code in (UBUS_STATUS_METHOD_NOT_FOUND, UBUS_STATUS_NOT_FOUND):
            raise OpenWrtMethodNotFoundError(
                f"ubus object or method not found: {ubus_object}/{method}"
            )

        if status_code == UBUS_STATUS_NO_DATA:
            # Some methods return no data when there are no results (e.g. empty assoclist)
            _LOGGER.debug(
                "ubus returned NO_DATA for %s/%s – treating as empty",
                ubus_object,
                method,
            )
            return {}

        raise OpenWrtResponseError(
            f"ubus error {status_code} for {ubus_object}/{method}"
        )

    # ------------------------------------------------------------------
    # Parsing helpers
    # ------------------------------------------------------------------

    def _parse_wireless_status(self, status: dict[str, Any]) -> list[dict[str, Any]]:
        """Parse network.wireless/status response into normalised radio list.

        The wireless status object is keyed by physical radio name
        (e.g. 'radio0', 'radio1') and contains a list of interfaces.
        netifd keeps the radio's UCI options (channel as string, htmode, band,
        legacy hwmode) in the radio's ``config`` block; the top level is only
        read as a fallback for older formats.
        """
        radios: list[dict[str, Any]] = []

        for radio_name, radio_data in status.items():
            if not isinstance(radio_data, dict):
                continue

            radio_config = radio_data.get("config")
            if not isinstance(radio_config, dict):
                radio_config = {}
            channel = _channel_number(radio_config.get("channel"))
            if channel is None:
                channel = _channel_number(radio_data.get("channel"))
            hwmode = radio_config.get("hwmode") or radio_data.get("hwmode")
            htmode = radio_config.get("htmode") or radio_data.get("htmode")
            radio_off = _uci_bool(radio_config.get("disabled")) or _uci_bool(
                radio_data.get("disabled")
            )

            interfaces: list[dict[str, Any]] = radio_data.get("interfaces", [])
            for iface in interfaces:
                config = iface.get("config", {})
                ssid: str = config.get("ssid", "")
                ifname: str = iface.get("ifname", "")
                band: str = self._detect_band(radio_name, radio_data)

                radios.append(
                    {
                        RADIO_KEY_NAME: radio_name,
                        RADIO_KEY_IFNAME: ifname,
                        RADIO_KEY_SSID: ssid,
                        RADIO_KEY_BAND: band,
                        **_wifi_state(config.get("disabled"), radio_off),
                        RADIO_KEY_IS_GUEST: self._is_guest_ssid(ssid),
                        RADIO_KEY_UCI_SECTION: config.get("section", ""),
                        RADIO_KEY_CHANNEL: channel,
                        RADIO_KEY_FREQUENCY: radio_data.get("frequency"),
                        RADIO_KEY_HWMODE: hwmode,
                        # netifd reports the configured mode ("ap", "sta",
                        # "mesh", ...); older builds without it are AP-only.
                        RADIO_KEY_MODE: config.get("mode") or "Master",
                        RADIO_KEY_BSSID: None,
                        RADIO_KEY_TXPOWER: None,
                        RADIO_KEY_BITRATE: None,
                        RADIO_KEY_HTMODE: htmode,
                    }
                )
                if (config.get("mode") or "ap") == "ap" and ssid:
                    radios[-1][RADIO_KEY_ROAMING] = _roaming_settings(config)
                if config.get("mesh_id"):
                    radios[-1][RADIO_KEY_MESH_ID] = str(config["mesh_id"])

        return radios

    def _parse_iwinfo_info(self, info: dict[str, Any]) -> list[dict[str, Any]]:
        """Parse iwinfo/info response into normalised radio list.

        iwinfo returns a flat dict keyed by interface name.
        """
        radios: list[dict[str, Any]] = []

        for ifname, iface_data in info.items():
            if not isinstance(iface_data, dict):
                continue

            ssid: str = iface_data.get("ssid", "")
            band: str = self._detect_band(ifname, iface_data)

            radios.append(
                {
                    RADIO_KEY_NAME: iface_data.get("phy", ifname),
                    RADIO_KEY_IFNAME: ifname,
                    RADIO_KEY_SSID: ssid,
                    RADIO_KEY_BAND: band,
                    RADIO_KEY_ENABLED: True,  # iwinfo only shows up interfaces
                    RADIO_KEY_IS_GUEST: self._is_guest_ssid(ssid),
                    RADIO_KEY_UCI_SECTION: "",  # not available via iwinfo
                    "noise": iface_data.get("noise"),
                    "signal": iface_data.get("signal"),
                    "quality": iface_data.get("quality"),
                    "quality_max": iface_data.get("quality_max"),
                    RADIO_KEY_MODE: iface_data.get("mode"),
                    RADIO_KEY_BSSID: iface_data.get("bssid"),
                    RADIO_KEY_CHANNEL: iface_data.get("channel"),
                    RADIO_KEY_FREQUENCY: iface_data.get("frequency"),
                    RADIO_KEY_TXPOWER: iface_data.get("txpower"),
                    RADIO_KEY_BITRATE: iface_data.get("bitrate"),
                    RADIO_KEY_HWMODE: iface_data.get("hwmode"),
                    RADIO_KEY_HTMODE: iface_data.get("htmode"),
                }
            )

        return radios

    def _parse_uci_wireless(self, values: dict[str, Any]) -> list[dict[str, Any]]:
        """Parse UCI wireless config into a normalised radio list.

        The UCI wireless config contains both wifi-device sections (physical
        radios) and wifi-iface sections (virtual SSIDs).  Each wifi-iface is
        mapped to its parent wifi-device via the 'device' field.

        Args:
            values: The 'values' dict from a ``uci get wireless`` response,
                    keyed by section name.

        Returns:
            List of radio dicts ordered by UCI section index, with keys
            defined by RADIO_KEY_* constants.
        """
        # First pass: collect wifi-device metadata keyed by device name
        devices: dict[str, dict[str, Any]] = {}
        for section_name, section_data in values.items():
            if not isinstance(section_data, dict):
                continue
            if section_data.get(".type") == "wifi-device":
                devices[section_name] = section_data

        # Second pass: build a radio entry for each wifi-iface
        radios: list[tuple[int, dict[str, Any]]] = []
        for section_name, section_data in values.items():
            if not isinstance(section_data, dict):
                continue
            if section_data.get(".type") != "wifi-iface":
                continue

            device_name: str = section_data.get("device", "")
            ssid: str = section_data.get("ssid", "")
            device_data = devices.get(device_name, {})
            band: str = self._detect_band(device_name, device_data)

            # Preserve UCI section ordering for stable entity creation
            index: int = section_data.get(".index", 0)

            radios.append(
                (
                    index,
                    {
                        RADIO_KEY_NAME: device_name,
                        # UCI does not expose the real physical ifname (e.g. phy0-ap0).
                        # Leave it empty so get_connected_clients() uses hostapd discovery
                        # instead of blindly constructing "hostapd.<section_name>".
                        RADIO_KEY_IFNAME: "",
                        RADIO_KEY_SSID: ssid,
                        RADIO_KEY_BAND: band,
                        **_wifi_state(
                            section_data.get("disabled"), device_data.get("disabled")
                        ),
                        RADIO_KEY_IS_GUEST: self._is_guest_ssid(ssid),
                        RADIO_KEY_UCI_SECTION: section_name,
                        # The configured mode (UCI default "ap"), from the
                        # same answer: no extra call. The master router
                        # never switches sta/mesh/... sections (1.55.0).
                        RADIO_KEY_MODE: section_data.get("mode", "ap"),
                    },
                )
            )
            uci_channel = _channel_number(device_data.get("channel"))
            if uci_channel:
                radios[-1][1][RADIO_KEY_UCI_CHANNEL] = uci_channel
            if section_data.get("mode", "ap") == "ap" and ssid:
                radios[-1][1][RADIO_KEY_ROAMING] = _roaming_settings(section_data)
            if section_data.get("mesh_id"):
                # Same answer, no extra call; only on mesh sections.
                radios[-1][1][RADIO_KEY_MESH_ID] = str(section_data["mesh_id"])

        radios.sort(key=lambda t: t[0])
        return [r for _, r in radios]

    def _detect_band(self, identifier: str, data: dict[str, Any]) -> str:
        """Determine the WiFi band from the radio data, else from its name.

        Sources, most reliable first: frequency (iwinfo), the UCI ``band``
        option, a legacy hwmode naming one band, the channel number, and
        finally keyword matching on the interface / radio name.

        Returns:
            '2.4g', '5g', '6g', or 'unknown'
        """
        config = data.get("config")
        if isinstance(config, dict):
            # network.wireless/status keeps band and channel in the config block
            data = {**config, **data}

        band = band_from_frequency(data.get("frequency"))
        if band is None:
            band = UCI_BAND_MAP.get(str(data.get("band") or "").lower())
        if band is None:
            hardware = data.get("hardware")
            hwmode = data.get("hwmode") or (
                hardware.get("mode") if isinstance(hardware, dict) else None
            )
            band = band_from_hwmode(str(hwmode or ""))
        if band is None:
            band = band_from_channel(data.get("channel"))
        if band is not None:
            return band

        # Keyword fallback on identifier string
        ident_lower = identifier.lower()
        if any(k in ident_lower for k in RADIO_BAND_6GHZ_KEYWORDS):
            return "6g"
        if any(k in ident_lower for k in RADIO_BAND_5GHZ_KEYWORDS):
            return "5g"
        if any(k in ident_lower for k in RADIO_BAND_24GHZ_KEYWORDS):
            return "2.4g"

        return "unknown"

    def _is_guest_ssid(self, ssid: str) -> bool:
        """Return True if the SSID looks like a guest network."""
        ssid_lower = ssid.lower()
        return any(kw in ssid_lower for kw in GUEST_SSID_KEYWORDS)

    async def _enrich_clients_with_ip(
        self,
        clients: list[dict[str, Any]],
        leases: dict[str, dict[str, str]] | None = None,
    ) -> list[dict[str, Any]]:
        """Add IP address and hostname to client records from DHCP leases.

        Args:
            clients: List of client dicts (modified in-place).
            leases: Pre-fetched lease dict to avoid a redundant API call.
                    If None, fetches leases via get_dhcp_leases().

        Returns:
            The same client list with ip / hostname fields filled where known.
        """
        if leases is None:
            leases = await self.get_dhcp_leases()
        if not leases:
            return clients

        for client in clients:
            mac = client.get(CLIENT_KEY_MAC, "").upper()
            lease = leases.get(mac)
            if not lease:
                continue
            if lease.get("ip"):
                client[CLIENT_KEY_IP] = lease["ip"]
            if lease.get("hostname"):
                client[CLIENT_KEY_HOSTNAME] = lease["hostname"]
            if lease.get("expires"):
                client[CLIENT_KEY_DHCP_EXPIRES] = int(lease["expires"])

        return clients

    # ------------------------------------------------------------------
    # Parsing helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_dhcp_leases(raw: str) -> dict[str, dict[str, str]]:
        """Parse a dnsmasq-format lease file into a MAC → lease dict.

        Each non-empty line has the form::

            <expiry> <mac> <ip> <hostname> <client-id>

        Hostnames reported as '*' (unknown) are stored as empty string.

        Args:
            raw: Raw file content as a single string.

        Returns:
            dict mapping uppercase MAC to {"ip": str, "hostname": str}.
        """
        leases: dict[str, dict[str, str]] = {}
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 4:
                _LOGGER.debug("Skipping malformed DHCP lease line: %r", line)
                continue
            # fields: expiry mac ip hostname [client-id]
            try:
                expires = int(parts[0])
            except ValueError:
                expires = 0
            mac = parts[1].upper()
            ip = parts[2]
            # L-3: validate IP address to reject garbage / injection attempts
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                _LOGGER.debug("Skipping DHCP lease line with invalid IP: %r", line)
                continue
            # L-3: cap hostname to RFC 1035 maximum (253 chars)
            raw_hostname = parts[3] if parts[3] != "*" else ""
            hostname = raw_hostname[:253] if raw_hostname else ""
            leases[mac] = {"ip": ip, "hostname": hostname, "expires": expires}
        return leases

    # ------------------------------------------------------------------
    # Internet pause per device (plan 2026-12-27-internet-pause)
    # ------------------------------------------------------------------

    async def async_internet_pause(
        self, method: str, *, mac: str | None = None, seconds: int | None = None
    ) -> dict[str, Any]:
        """Call the rpcd plugin ``ha_openwrt_pause`` on the gateway.

        ``method``: ``status``, ``pause`` (mac, seconds), ``resume`` (mac) or
        ``clear``. Every method may be repeated without harm, so the usual
        session renewal of :meth:`_call` applies. ubus only, never SSH. The
        reply is returned as it came (``pause_model.parse_reply`` reads it).

        Raises:
            ValueError: unknown method or wrong arguments (nothing is sent).
            OpenWrtMethodNotFoundError: the plugin is not installed or the
                login may not use it.
            OpenWrt*Error: as :meth:`_call`.
        """
        wants = {
            "status": (False, False),
            "pause": (True, True),
            "resume": (True, False),
            "clear": (False, False),
        }.get(method)
        if wants != (mac is not None, seconds is not None):
            raise ValueError("invalid internet pause call")
        params: dict[str, Any] = {}
        if mac is not None:
            params["mac"] = mac
        if seconds is not None:
            params["seconds"] = seconds
        return await self._call(INTERNET_PAUSE_OBJECT, method, params)

    # ------------------------------------------------------------------
    # DDNS status
    # ------------------------------------------------------------------

    async def get_ddns_status(self, uptime_seconds: int = 0) -> list[dict[str, Any]]:
        """Read DDNS service status from OpenWrt.

        Reads /etc/config/ddns via file/read (no UCI ACL required) and parses
        the UCI config format manually.  Falls back to uci/get if the file
        is unreadable.

        Runtime status is read from /var/run/ddns/<section>.{ip,err,update}.
        The .update file contains seconds-since-boot; uptime_seconds converts
        it to a Unix timestamp (approximate — based on previous poll's uptime).

        Returns a list of DDNS service dicts:
            section      — UCI section name (e.g. 'duckdns')
            service_name — DDNS provider (e.g. 'duckdns.org')
            domain       — configured domain (e.g. 'myhome.duckdns.org')
            enabled      — bool
            ip           — last registered IP (from runtime status file)
            last_update  — unix timestamp of last successful update (int | None)
            never_updated — True: no accepted update since the router started
            force_s      — the update is repeated after this time (0 = never)
            status       — 'ok' | 'error' | 'unknown'
        """
        # Skip if we already confirmed this device has no DDNS config
        if self._ddns_available is False:
            return []

        # --- Step 1: read /etc/config/ddns via file/read (no ACL restriction) ---
        sections: dict[str, dict[str, Any]] = {}
        try:
            file_result = await self._call(
                UBUS_FILE_OBJECT, UBUS_FILE_READ, {"path": "/etc/config/ddns"}
            )
            raw = file_result.get("data", "")
            if raw:
                sections = _parse_uci_config(raw)
        except Exception:  # noqa: BLE001, S110
            pass

        # --- Fallback: uci/get (may be ACL-blocked on secondary APs) ---
        if not sections:
            try:
                result = await self._call("uci", "get", {"config": "ddns"})
                for k, v in result.get("values", {}).items():
                    if isinstance(v, dict) and v.get(".type") == "service":
                        sections[k] = v
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("DDNS: config unavailable on %s: %s", self._host, err)
                self._ddns_available = False
                return []

        # Mark DDNS as available so future polls skip the discovery overhead
        self._ddns_available = True

        # --- Step 2: for each service section read runtime status file ---
        services: list[dict[str, Any]] = []
        for section_name, section_data in sections.items():
            if not isinstance(section_data, dict):
                continue

            enabled = str(section_data.get("enabled", "0")) == "1"
            service_name = section_data.get("service_name", "")
            domain = section_data.get("lookup_host") or section_data.get("domain", "")

            ip: str = ""
            last_update: int | None = None
            never_updated = False
            status = "unknown"

            # Read /var/run/ddns/<section>.ip — current IP
            try:
                ip_result = await self._call(
                    UBUS_FILE_OBJECT,
                    UBUS_FILE_READ,
                    {"path": f"/var/run/ddns/{section_name}.ip"},
                )
                ip = (ip_result.get("data", "") or "").strip()
            except Exception:  # noqa: BLE001
                ip = ""

            # Read /var/run/ddns/<section>.err — empty = ok, non-empty = error
            if ip:
                try:
                    err_result = await self._call(
                        UBUS_FILE_OBJECT,
                        UBUS_FILE_READ,
                        {"path": f"/var/run/ddns/{section_name}.err"},
                    )
                    status = "error" if _ddns_failed(err_result.get("data")) else "ok"
                except Exception:  # noqa: BLE001
                    status = "ok"  # .err missing → assume ok if .ip present
            else:
                status = "unknown"

            # Read /var/run/ddns/<section>.update — seconds since boot
            # Convert to Unix timestamp using uptime_seconds from previous poll.
            upd_path = {"path": f"/var/run/ddns/{section_name}.update"}
            try:
                upd_result = await self._call(
                    UBUS_FILE_OBJECT, UBUS_FILE_READ, upd_path
                )
                upd_str = (upd_result.get("data", "") or "").strip()
                if upd_str and uptime_seconds > 0:
                    update_uptime = int(upd_str)
                    last_update = int(time.time()) - (uptime_seconds - update_uptime)
            except OpenWrtMethodNotFoundError:
                # No such file: the provider accepted nothing since the start.
                never_updated = (
                    self._acl_cache_key(UBUS_FILE_OBJECT, UBUS_FILE_READ, upd_path)
                    not in self._acl_blocked
                )
            except Exception:  # noqa: BLE001
                last_update = None

            services.append(
                {
                    "section": section_name,
                    "service_name": service_name,
                    "domain": domain,
                    "enabled": enabled,
                    "ip": ip,
                    "last_update": last_update,
                    "never_updated": never_updated,
                    "force_s": _ddns_force_seconds(section_data),
                    "ip_source": section_data.get("ip_source") or "network",
                    "status": status,
                }
            )

        return services

    # ------------------------------------------------------------------
    # Realtime event stream (RT2): ubus SSE subscribe
    # ------------------------------------------------------------------

    async def async_subscribe(
        self,
        obj: str,
        *,
        on_open: Callable[[], None] | None = None,
        stats: SseStats | None = None,
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        """Subscribe to the push events of one ubus object via HTTP SSE.

        Opens ``GET <ubus url>/subscribe/<obj>`` on the shared session with
        the same TLS context and the current session token as bearer, and
        yields ``(event, data)`` for every complete event until the server
        closes the stream (object removed, hostapd reload, router reboot).
        The response is always closed, also when the consumer stops early or
        the task is cancelled, so uhttpd frees its subscriber. Consumers that
        may stop iterating early should wrap the generator in
        ``contextlib.aclosing``.

        Args:
            obj: ubus object name, e.g. ``hostapd`` or ``hostapd.phy0-ap0``.
            on_open: Called once the server accepted the subscription (HTTP
                200 ``text/event-stream``), before the first event.
            stats: Parser counters (events, oversize, bad JSON, retry hint)
                updated while the stream runs.

        Raises:
            ValueError: Invalid object name or a forbidden object.
            OpenWrtStreamPermissionError: The session lacks the
                ``:subscribe`` right (``-13``), also after one re-login.
            OpenWrtStreamNotFoundError: HTTP 404 or ubus "not found".
            OpenWrtStreamError: Any other unexpected answer.
            OpenWrtAuthError: The login needed for a fresh token failed.
            OpenWrtConnectionError: Router unreachable or connection lost.
            OpenWrtTimeoutError: Connect timeout, or no data for
                ``STREAM_IDLE_TIMEOUT`` seconds.
        """
        validate_stream_object(obj)
        if self._closing:
            raise OpenWrtConnectionError("OpenWrtAPI is closing – subscribe rejected")
        await self._stream_ensure_token()

        url = f"{self._ubus_url}/subscribe/{obj}"
        # RT2 decision: no total timeout (the stream lives for hours); the
        # read budget doubles as idle detection, see STREAM_IDLE_TIMEOUT.
        timeout = aiohttp.ClientTimeout(
            total=None,
            sock_connect=STREAM_CONNECT_TIMEOUT,
            sock_read=STREAM_IDLE_TIMEOUT,
        )
        relogged = False
        while True:
            token = self._token
            headers = {
                "Authorization": f"Bearer {token}",
                "Accept": "text/event-stream",
            }
            error: Exception | None = None
            try:
                async with self._session.get(
                    url, headers=headers, timeout=timeout, ssl=self._ssl_context
                ) as resp:
                    try:
                        error = await self._stream_open_error(resp, obj)
                        if error is None:
                            _LOGGER.debug("ubus stream %s opened", obj)
                            if on_open is not None:
                                on_open()
                            parser = SseParser(stats=stats)
                            async for chunk in resp.content.iter_any():
                                for item in parser.feed(chunk):
                                    yield item
                            _LOGGER.debug("ubus stream %s closed by router", obj)
                            return
                    finally:
                        # Close (not release): the stream never reaches EOF on
                        # our side, so the connection must not go back to the
                        # pool and uhttpd must see the subscriber leave.
                        resp.close()
            except aiohttp.ClientConnectorError as err:
                raise OpenWrtConnectionError(
                    f"Cannot connect to {self._ubus_url} for stream {obj}: {err}"
                ) from err
            except TimeoutError as err:
                raise OpenWrtTimeoutError(
                    f"ubus stream {obj} timed out (connect {STREAM_CONNECT_TIMEOUT}s, "
                    f"idle {STREAM_IDLE_TIMEOUT}s)"
                ) from err
            except aiohttp.ClientError as err:
                raise OpenWrtConnectionError(
                    f"ubus stream {obj} connection error: {err}"
                ) from err

            # RT2 decision: -13 also comes back for a session rpcd no longer
            # knows (router reboot, rpcd restart) while our expiry clock still
            # says "fresh". Re-login once, like _call does for -32002; only a
            # second -13 is the missing ACL right.
            if isinstance(error, OpenWrtStreamPermissionError) and not relogged:
                relogged = True
                await self._stream_relogin(token)
                continue
            raise error

    def _stream_lock(self) -> asyncio.Lock:
        """Return the lock that serialises stream logins (created lazily).

        RT2 decision: lazily created instead of in ``__init__`` so existing
        code stays untouched. Up to nine streams per router (re)connect at the
        same time; without the lock each would log in and churn rpcd sessions.
        """
        lock: asyncio.Lock | None = getattr(self, "_stream_login_lock", None)
        if lock is None:
            lock = asyncio.Lock()
            self._stream_login_lock = lock
        return lock

    async def _stream_ensure_token(self) -> None:
        """Make sure a usable session token exists before subscribing.

        Same auth backoff gate and failure counting as ``_call``; the login
        itself is the existing ``_ensure_fresh_token``/``login``.
        """
        if self._auth_failure_count >= _MAX_AUTH_FAILURES:
            if time.monotonic() < self._auth_backoff_until:
                raise OpenWrtAuthBackoffError(
                    "Authentication blocked after repeated failures — "
                    "check credentials (backoff active)"
                )
            self._auth_failure_count = 0
        async with self._stream_lock():
            try:
                await self._ensure_fresh_token()
            except OpenWrtAuthError:
                self._note_login_failure()
                raise

    async def _stream_relogin(self, used_token: str) -> None:
        """Log in again unless another caller already replaced ``used_token``."""
        async with self._stream_lock():
            if self._token != used_token:
                return
            try:
                await self.login()
            except OpenWrtAuthError:
                self._note_login_failure()
                raise

    async def _stream_open_error(
        self, resp: aiohttp.ClientResponse, obj: str
    ) -> Exception | None:
        """Return the error for a failed subscribe answer, None for a stream."""
        if resp.status == 404:
            return OpenWrtStreamNotFoundError(f"ubus stream {obj}: HTTP 404")
        if resp.status == 403:
            return OpenWrtStreamPermissionError(f"ubus stream {obj}: HTTP 403")
        if resp.status != 200:
            return OpenWrtStreamError(f"ubus stream {obj}: HTTP {resp.status}")
        content_type = (resp.content_type or "").lower()
        if content_type == "text/event-stream":
            return None
        # Errors arrive as HTTP 200 with a small JSON body, e.g.
        # {"code":-13,"message":"Permission denied"}. Read it bounded in size
        # and time: a non-SSE body must not hang or fill memory.
        body = bytearray()
        async with asyncio.timeout(STREAM_CONNECT_TIMEOUT):
            async for chunk in resp.content.iter_any():
                body += chunk
                if len(body) > STREAM_EVENT_MAX_BYTES:
                    break
        try:
            payload = json.loads(bytes(body[:STREAM_EVENT_MAX_BYTES]))
        except ValueError:
            return OpenWrtStreamError(
                f"ubus stream {obj}: unexpected content type {content_type!r}"
            )
        return stream_error_from_payload(payload, obj)

    # --- Traffic Analytics (Phase 5) ---
    # Three optional, switchable reads (plan 2026-11-20, §6.2). Each one is
    # bounded here, at the network boundary: validated netdev names only
    # (never a path from input), a fixed number of calls, a hard timeout and
    # a reply size cap. They never use SSH and never exec anything. The
    # caller (traffic_collect.ExtraCallPlanner) decides when they may run.

    @staticmethod
    def _traffic_names(names: Iterable[str], limit: int) -> tuple[str, ...]:
        """Validated netdev names; ValueError before any router call."""
        from .traffic_model import valid_device_name

        out = tuple(names)
        if not out or len(out) > limit:
            raise ValueError(f"between 1 and {limit} device names required")
        for name in out:
            # valid_device_name: 1-15 of [A-Za-z0-9._@-], no "..", not "."
            if not valid_device_name(name) or "/" in name:
                raise ValueError("invalid device name")
        if len(set(out)) != len(out):
            raise ValueError("duplicate device names")
        return out

    @staticmethod
    def _traffic_reply_size(result: Any) -> int:
        """Size of a decoded reply as compact JSON (bytes)."""
        return len(
            json.dumps(result, separators=(",", ":"), default=str).encode("utf-8")
        )

    async def async_traffic_station_detail(
        self, ap_interfaces: Iterable[str]
    ) -> dict[str, list[dict[str, Any]]]:
        """``iwinfo assoclist`` per AP interface (option ``station_detail``).

        At most MAX_AP_INTERFACES interfaces and MAX_STATIONS_PER_REPLY
        stations per reply, the whole read within EXTRA_CALL_TIMEOUT_S; a
        reply over STATION_REPLY_MAX_BYTES raises OpenWrtResponseError.
        Returns ``{ifname: [{mac, rx_bytes, tx_bytes, rx_packets,
        tx_packets}]}``; a missing counter is None. The MAC is handed to the
        caller only to be pseudonymised at once (never stored).

        Raises:
            ValueError: invalid, duplicate or too many names (no call made).
        """
        from .traffic_const import (
            EXTRA_CALL_TIMEOUT_S,
            MAX_AP_INTERFACES,
            MAX_STATIONS_PER_REPLY,
            STATION_REPLY_MAX_BYTES,
        )

        names = self._traffic_names(ap_interfaces, MAX_AP_INTERFACES)
        out: dict[str, list[dict[str, Any]]] = {}
        async with asyncio.timeout(EXTRA_CALL_TIMEOUT_S):
            for ifname in names:
                result = await self._call(
                    UBUS_IWINFO_OBJECT, UBUS_IWINFO_ASSOCLIST, {"device": ifname}
                )
                if self._traffic_reply_size(result) > STATION_REPLY_MAX_BYTES:
                    raise OpenWrtResponseError("station detail reply too large")
                entries = result.get("results") if isinstance(result, dict) else None
                stations: list[dict[str, Any]] = []
                for entry in entries if isinstance(entries, list) else ():
                    if len(stations) >= MAX_STATIONS_PER_REPLY:
                        break
                    if not isinstance(entry, dict):
                        continue
                    mac = entry.get("mac")
                    if not isinstance(mac, str) or not mac:
                        continue
                    rx = entry.get("rx") if isinstance(entry.get("rx"), dict) else {}
                    tx = entry.get("tx") if isinstance(entry.get("tx"), dict) else {}
                    stations.append(
                        {
                            "mac": mac,
                            "rx_bytes": _counter(rx.get("bytes")),
                            "tx_bytes": _counter(tx.get("bytes")),
                            "rx_packets": _counter(rx.get("packets")),
                            "tx_packets": _counter(tx.get("packets")),
                        }
                    )
                out[ifname] = stations
        return out

    async def async_traffic_sysfs_counters(
        self, devices: Iterable[str]
    ) -> dict[str, dict[str, int | None]]:
        """``file read /sys/class/net/<dev>/statistics/<counter>`` (option
        ``sysfs_fallback``) for netdevs that ``network.device`` does not list.

        At most MAX_SYSFS_DEVICES devices x the eight fixed counter files,
        the whole read within EXTRA_CALL_TIMEOUT_S, each reply at most
        SYSFS_REPLY_MAX_BYTES. A file that does not exist or is not allowed
        gives None (unknown, never 0). Returns ``{device: {counter: int|None}}``.

        Raises:
            ValueError: invalid, duplicate or too many names (no call made).
        """
        from .traffic_const import (
            EXTRA_CALL_TIMEOUT_S,
            MAX_SYSFS_DEVICES,
            SYSFS_COUNTER_FILES,
            SYSFS_REPLY_MAX_BYTES,
        )

        names = self._traffic_names(devices, MAX_SYSFS_DEVICES)
        out: dict[str, dict[str, int | None]] = {}
        async with asyncio.timeout(EXTRA_CALL_TIMEOUT_S):
            for dev in names:
                values: dict[str, int | None] = {}
                for counter in SYSFS_COUNTER_FILES:
                    path = f"/sys/class/net/{dev}/statistics/{counter}"
                    try:
                        result = await self._call(
                            UBUS_FILE_OBJECT, UBUS_FILE_READ, {"path": path}
                        )
                    except OpenWrtMethodNotFoundError:
                        values[counter] = None
                        continue
                    if self._traffic_reply_size(result) > SYSFS_REPLY_MAX_BYTES:
                        raise OpenWrtResponseError("sysfs counter reply too large")
                    raw = result.get("data") if isinstance(result, dict) else None
                    values[counter] = _as_byte_counter(raw)
                out[dev] = values
        return out

    async def async_traffic_offload_state(self) -> dict[str, bool | None]:
        """``uci get firewall`` defaults: flow offloading (option ``offload_probe``).

        One call; a reply over OFFLOAD_REPLY_MAX_BYTES is dropped
        (OpenWrtResponseError). Only ``flow_offloading`` and
        ``flow_offloading_hw`` are read; nothing else of the firewall config
        leaves this method. ``None`` when the router has no ``defaults``
        section; an option missing from it is False (the fw4 default is off).
        """
        from .traffic_const import EXTRA_CALL_TIMEOUT_S, OFFLOAD_REPLY_MAX_BYTES

        async with asyncio.timeout(EXTRA_CALL_TIMEOUT_S):
            result = await self._call(
                UBUS_UCI_OBJECT,
                UBUS_UCI_GET,
                {"config": "firewall", "type": "defaults"},
            )
        if self._traffic_reply_size(result) > OFFLOAD_REPLY_MAX_BYTES:
            raise OpenWrtResponseError("firewall defaults reply too large")
        values = result.get("values") if isinstance(result, dict) else None
        section: dict[str, Any] | None = None
        for candidate in values.values() if isinstance(values, dict) else ():
            if isinstance(candidate, dict) and candidate.get(".type") == "defaults":
                section = candidate
                break
        if section is None:
            return {"flow_offloading": None, "flow_offloading_hw": None}

        def flag(name: str) -> bool | None:
            value = section.get(name)
            if value is None:
                return False
            if value in ("1", 1, True, "on", "yes", "true"):
                return True
            if value in ("0", 0, False, "off", "no", "false"):
                return False
            return None

        return {
            "flow_offloading": flag("flow_offloading"),
            "flow_offloading_hw": flag("flow_offloading_hw"),
        }

    # --- Ende Traffic Analytics ---

    # --- Configuration Manager (config_*) ---
    # Rarely called (about once a day per router), never from the poll. No
    # retries except the one re-login of an expired session. Archive bytes,
    # session token and remote stderr are never logged; error texts carry only
    # the error class, HTTP status / exit code and lengths. SSH only through
    # the core's pinned runner (``ssh=``, see _config_ssh_read): never the
    # shared transport with known_hosts=None, never an unpinned fallback.

    async def config_fetch_backup_cgi(self, *, max_bytes: int, timeout: float) -> bytes:
        """Fetch the ``sysupgrade -b`` archive through LuCI's ``cgi-backup``.

        POSTs ``sessionid=<token>`` (form body only, never URL or log) to
        ``/cgi-bin/cgi-backup`` on the ubus host and streams the answer with
        a hard cap of ``max_bytes``. cgi-io answers 403 both for a missing
        ``cgi-io: backup`` right and for a session rpcd no longer knows, so a
        403 triggers exactly one re-login and one repeat.

        Only over TLS (``https``/``https-insecure``): the answer holds every
        secret of the router and the request the session token. A plain
        HTTP entry is refused before any request (no login, no POST), so the
        fallback chain goes on with the pinned SSH path.

        Network calls: 1 POST; plus 1 login when the token is due, plus
        1 login (with its session destroy) and 1 POST after a 403. None on
        a plain HTTP entry.

        Raises:
            ValueError: ``max_bytes`` or ``timeout`` not positive.
            OpenWrtConfigFetchInsecureTransportError: plain HTTP entry
                (``not_available``, reason ``insecure_transport``).
            OpenWrtConfigFetchPermissionError: 403 after the re-login, 401,
                or a 200 body that says "denied".
            OpenWrtConfigFetchNotAvailableError: 404 (no LuCI / cgi-io) or a
                web page instead of the archive.
            OpenWrtConfigFetchTooLargeError: More than ``max_bytes``.
            OpenWrtConfigFetchIncompleteError: Other HTTP status, empty or
                non-gzip body, transfer cut off.
            OpenWrtAuthError: The login needed for a token failed.
            OpenWrtConnectionError: Router unreachable / API closing.
            OpenWrtTimeoutError: ``timeout`` seconds passed (whole operation).
        """
        _config_check_limits(max_bytes, timeout)
        if not self.config_cgi_transport_secure():
            raise OpenWrtConfigFetchInsecureTransportError()
        if self._closing:
            raise OpenWrtConnectionError(
                "OpenWrtAPI is closing – backup fetch rejected"
            )
        url = self._ubus_url.removesuffix("/ubus") + _CONFIG_CGI_BACKUP_PATH
        try:
            async with asyncio.timeout(timeout):
                # Auth backoff gate + token refresh, shared with the RT2 streams.
                await self._stream_ensure_token()
                token = self._token
                data = await self._config_cgi_post(url, token, max_bytes, timeout)
                if data is None:
                    _LOGGER.debug(
                        "cgi-backup on %s: HTTP 403, logging in again once", self._host
                    )
                    await self._stream_relogin(token)
                    data = await self._config_cgi_post(
                        url, self._token, max_bytes, timeout
                    )
                if data is None:
                    raise OpenWrtConfigFetchPermissionError(
                        "cgi-backup: HTTP 403 after a fresh login "
                        "(session lacks the cgi-io backup right)"
                    )
        except TimeoutError as err:
            raise OpenWrtTimeoutError(f"cgi-backup timed out after {timeout}s") from err
        _LOGGER.debug("cgi-backup on %s: %d bytes", self._host, len(data))
        return data

    def config_cgi_transport_secure(self) -> bool:
        """May cgi-backup run on this entry? True for TLS, False for HTTP.

        No network call. ``https-insecure`` counts as TLS (encrypted, the
        certificate is not checked). UCI and package reads keep using the
        ubus channel of the poll on every protocol.
        """
        return self._protocol != PROTOCOL_HTTP

    async def _config_cgi_post(
        self, url: str, token: str, max_bytes: int, timeout: float
    ) -> bytes | None:
        """POST one cgi-backup request; None means HTTP 403."""
        client_timeout = aiohttp.ClientTimeout(
            total=None, sock_connect=min(5.0, timeout), sock_read=timeout
        )
        try:
            async with self._session.post(
                url,
                data={"sessionid": token},
                timeout=client_timeout,
                ssl=self._ssl_context,
            ) as resp:
                try:
                    return await self._config_cgi_read(resp, max_bytes)
                finally:
                    # Close (not release): an aborted body must not go back to
                    # the pool, and cgi-io/sysupgrade should see us leave.
                    resp.close()
        except TimeoutError as err:
            # aiohttp's own timeouts (ServerTimeoutError is also a ClientError)
            raise OpenWrtTimeoutError(
                f"cgi-backup: {type(err).__name__} after {timeout}s"
            ) from err
        except aiohttp.ClientPayloadError as err:
            raise OpenWrtConfigFetchIncompleteError(
                f"cgi-backup: transfer cut off ({type(err).__name__})"
            ) from err
        except aiohttp.ClientError as err:
            raise OpenWrtConnectionError(
                f"cgi-backup: cannot reach {self._host} ({type(err).__name__})"
            ) from err

    async def _config_cgi_read(
        self, resp: aiohttp.ClientResponse, max_bytes: int
    ) -> bytes | None:
        """Read a cgi-backup answer bounded by ``max_bytes``; None for 403."""
        status = resp.status
        if status == 403:
            return None
        if status == 401:
            raise OpenWrtConfigFetchPermissionError("cgi-backup: HTTP 401")
        if status == 404:
            raise OpenWrtConfigFetchNotAvailableError("cgi-backup: HTTP 404")
        if status != 200:
            raise OpenWrtConfigFetchIncompleteError(f"cgi-backup: HTTP {status}")
        buf = bytearray()
        is_gzip: bool | None = None
        async for chunk in resp.content.iter_chunked(_CONFIG_CHUNK_BYTES):
            if is_gzip is None and len(buf) + len(chunk) >= len(_CONFIG_GZIP_MAGIC):
                head = bytes(buf[:2]) + chunk[: 2 - min(len(buf), 2)]
                is_gzip = head == _CONFIG_GZIP_MAGIC
            if is_gzip is False:
                # Not an archive: keep only a small head for the classification.
                buf += chunk[: max(0, _CONFIG_PEEK_BYTES - len(buf))]
                if len(buf) >= _CONFIG_PEEK_BYTES:
                    break
                continue
            if len(buf) + len(chunk) > max_bytes:
                raise OpenWrtConfigFetchTooLargeError(
                    f"cgi-backup: archive exceeds {max_bytes} bytes "
                    f"(stopped at {len(buf) + len(chunk)} bytes)"
                )
            buf += chunk
        if is_gzip is not True:
            raise _config_classify_body(bytes(buf), resp.content_type or "")
        return bytes(buf)

    async def config_fetch_backup_ssh(
        self,
        *,
        max_bytes: int,
        timeout: float,
        ssh: ConfigSshRunner | None = None,
    ) -> bytes:
        """Fetch the ``sysupgrade -b`` archive over the PINNED SSH path (root).

        Runs the fixed command ``/sbin/sysupgrade --create-backup -`` through
        ``ssh`` (the core's pinned runner, see ``_config_ssh_read``) with a
        hard stdout cap of ``max_bytes``. Without ``ssh`` the SSH path is not
        used at all (there is no unpinned fallback). The archive holds
        /etc/shadow and the host keys, which only root can read, so a
        non-root SSH user is refused without connecting.

        Network calls: what the pinned runner does (1 connection; 1 more
        when password auth is refused and key auth is tried; on first
        contact 1 connection without credentials that only reads the key).

        Raises:
            ValueError: ``max_bytes`` or ``timeout`` not positive.
            OpenWrtConfigFetchPermissionError: SSH user is not root, or SSH
                login refused for password and key.
            OpenWrtConfigFetchHostKeyError: the pin rules refuse (first-seen
                key pending, other key, no pin store / no runner).
            OpenWrtConfigFetchTooLargeError: More than ``max_bytes``; the
                channel is closed.
            OpenWrtConfigFetchIncompleteError: Exit code != 0, no exit code,
                empty or non-gzip output.
            OpenWrtConnectionError: SSH not reachable / API closing.
            OpenWrtTimeoutError: ``timeout`` seconds passed (whole operation).
        """
        _config_check_limits(max_bytes, timeout)
        if self._username != "root":
            raise OpenWrtConfigFetchPermissionError(
                "SSH backup needs the root user (archive contains root-only files)"
            )
        rc, out, err = await self._config_ssh_read(
            _CONFIG_SSH_BACKUP_CMD, ssh, max_bytes=max_bytes, timeout=timeout
        )
        if rc != 0:
            raise OpenWrtConfigFetchIncompleteError(
                f"sysupgrade over SSH: exit {rc}, stdout {len(out)} bytes, "
                f"stderr {len(err)} bytes"
            )
        if not out.startswith(_CONFIG_GZIP_MAGIC):
            raise OpenWrtConfigFetchIncompleteError(
                f"sysupgrade over SSH: no gzip archive ({len(out)} bytes)"
            )
        _LOGGER.debug("SSH backup on %s: %d bytes", self._host, len(out))
        return out

    async def config_uci_get(
        self, config: str, *, ssh: ConfigSshRunner | None = None
    ) -> dict[str, Any]:
        """Return one UCI config in the ubus ``uci get`` shape.

        ubus ``uci get {config}`` first. A ubus "not found" is final
        (``OpenWrtConfigFetchNotAvailableError``, no SSH). When rpcd denies it
        (ACL, also the cached ``_acl_blocked`` entry), ``uci show
        <config>`` over the pinned SSH runner ``ssh`` (none = no SSH), parsed
        by ``config_snapshot.parse_uci_show`` (anonymous sections as
        ``@type[n]``, multi-line quoted values kept whole, so both paths hash
        alike). ``config`` is checked against
        ``^[A-Za-z0-9_][A-Za-z0-9_-]{0,63}$`` before any call and passed
        through ``shlex.quote``.

        Network calls: 1 ubus call (plus the re-login of ``_call`` on a first
        ACL denial); on fallback 1 pinned SSH command.

        Raises:
            ValueError: Invalid config name (no call made).
            OpenWrtConfigFetchPermissionError: ubus denied and SSH not usable
                or denied.
            OpenWrtConfigFetchHostKeyError: ubus denied (ACL) and the pin
                rules refuse SSH.
            OpenWrtConfigFetchNotAvailableError: Config does not exist (ubus
                "not found", or ``uci show`` says so after an ACL denial).
            OpenWrtConfigFetchIncompleteError: Reply without values, or
                ``uci show`` failed otherwise.
            OpenWrtConfigFetchTooLargeError: ``uci show`` output too large.
            OpenWrtAuthError / OpenWrtConnectionError / OpenWrtTimeoutError /
            OpenWrtResponseError: from the ubus call (no SSH attempt).
        """
        name = _config_check_name(config)
        params = {"config": name}
        try:
            result = await self._call(UBUS_UCI_OBJECT, UBUS_UCI_GET, params)
        except OpenWrtMethodNotFoundError:
            # _call puts an ACL denial into _acl_blocked; a ubus "not found"
            # (status 3/4) leaves it out. rpcd answers "not found" only after
            # its ACL checks passed, so no SSH attempt is made for it: an SSH
            # failure must never turn an absent config into a read error.
            if (
                self._acl_cache_key(UBUS_UCI_OBJECT, UBUS_UCI_GET, params)
                not in self._acl_blocked
            ):
                raise OpenWrtConfigFetchNotAvailableError(
                    f"uci get {name}: config not found via ubus"
                ) from None
            _LOGGER.debug(
                "uci get %s on %s denied by the rpcd ACL, trying SSH uci show",
                name,
                self._host,
            )
            return await self._config_uci_show_ssh(name, ssh)
        values = result.get("values") if isinstance(result, dict) else None
        if not isinstance(values, dict):
            raise OpenWrtConfigFetchIncompleteError(
                f"uci get {name}: reply without values"
            )
        return values

    async def _config_uci_show_ssh(
        self, name: str, ssh: ConfigSshRunner | None
    ) -> dict[str, Any]:
        """Read one config with ``uci show`` over pinned SSH (``name`` valid).

        Parsed by ``config_snapshot.parse_uci_show``, not the poll's
        ``_parse_uci_show``: that one keeps only the first line of a
        multi-line value. Imported here because config_collector imports
        this module (keeps the module graph one-way).
        """
        from .config_snapshot import UciTextTooLargeError, parse_uci_show

        try:
            rc, out, err = await self._config_ssh_read(
                f"uci show {shlex.quote(name)}",
                ssh,
                max_bytes=_CONFIG_UCI_SHOW_MAX_BYTES,
                timeout=_CONFIG_SSH_TEXT_TIMEOUT,
            )
        except OpenWrtConnectionError as conn_err:
            raise OpenWrtConfigFetchPermissionError(
                f"uci get {name}: ubus denied and SSH not usable "
                f"({type(conn_err).__name__})"
            ) from conn_err
        if rc != 0:
            raise _config_classify_exit(f"uci show {name}", rc, err)
        try:
            return parse_uci_show(out.decode("utf-8", errors="replace"), name)
        except UciTextTooLargeError as size_err:
            raise OpenWrtConfigFetchTooLargeError(
                f"uci show {name}: output too large"
            ) from size_err

    async def config_packagelist(
        self, *, ssh: ConfigSshRunner | None = None
    ) -> dict[str, str] | None:
        """Return installed packages as ``{name: version}``, None if unknown.

        ubus ``rpc-sys packagelist {"all": true}`` first (rpcd-mod-rpcsys,
        reads the apk or opkg database); otherwise ``apk list -I`` (OpenWrt
        >= 25) or ``opkg list-installed`` over the pinned SSH runner ``ssh``
        (none = no SSH). Never raises for a missing source or a refused SSH
        path: None means no package list could be read.

        Network calls: 1 ubus call (plus the re-login of ``_call`` on a first
        ACL denial); on fallback 1 pinned SSH command.

        Raises:
            OpenWrtAuthError / OpenWrtConnectionError / OpenWrtTimeoutError:
                from the ubus call (router not usable, no SSH attempt).
        """
        try:
            result = await self._call(
                _CONFIG_RPC_SYS_OBJECT, _CONFIG_RPC_SYS_PACKAGELIST, {"all": True}
            )
        except (OpenWrtMethodNotFoundError, OpenWrtResponseError) as err:
            _LOGGER.debug(
                "rpc-sys packagelist on %s unavailable (%s), trying SSH",
                self._host,
                type(err).__name__,
            )
        else:
            packages = _config_packages_from_rpc(result)
            if packages:
                return packages
        return await self._config_packagelist_ssh(ssh)

    async def _config_packagelist_ssh(
        self, ssh: ConfigSshRunner | None
    ) -> dict[str, str] | None:
        """Read the package list over pinned SSH (apk or opkg), None on failure."""
        try:
            rc, out, _err = await self._config_ssh_read(
                _CONFIG_PACKAGES_SCRIPT,
                ssh,
                max_bytes=_CONFIG_PACKAGES_MAX_BYTES,
                timeout=_CONFIG_SSH_TEXT_TIMEOUT,
            )
        except (
            OpenWrtConfigFetchError,
            OpenWrtConnectionError,
            OpenWrtTimeoutError,
        ) as err:
            _LOGGER.debug(
                "SSH package list on %s failed (%s)", self._host, type(err).__name__
            )
            return None
        if rc != 0:
            _LOGGER.debug("SSH package list on %s: exit %s", self._host, rc)
            return None
        packages = _config_parse_package_output(out.decode("utf-8", errors="replace"))
        return packages or None

    async def config_backup_access(self) -> bool | None:
        """Does HA's rpcd session hold the ``cgi-io: backup`` read right?

        Asks rpcd ``session access`` (scope ``cgi-io``, object ``backup``,
        function ``read``) for the current session: the check cgi-io makes
        before it starts ``sysupgrade --create-backup``. Read-only: no
        archive, no sysupgrade, no SSH. uhttpd adds the session id itself.

        Network calls: 1 ubus call (plus the re-login of ``_call`` on a first
        ACL denial).

        Returns:
            True or False as rpcd answers; None if rpcd gives no clear answer
            (``session access`` denied or unknown, error reply, no boolean).

        Raises:
            OpenWrtAuthError / OpenWrtConnectionError / OpenWrtTimeoutError:
                from the ubus call (router not usable).
        """
        try:
            result = await self._call(
                _CONFIG_SESSION_OBJECT, _CONFIG_SESSION_ACCESS, dict(_CONFIG_BACKUP_ACL)
            )
        except (OpenWrtMethodNotFoundError, OpenWrtResponseError) as err:
            _LOGGER.debug(
                "session access on %s gave no answer (%s)",
                self._host,
                type(err).__name__,
            )
            return None
        access = result.get("access") if isinstance(result, dict) else None
        return access if isinstance(access, bool) else None

    def config_ssh_user_is_root(self) -> bool:
        """True if the configured user is root (SSH backups need root).

        No network call: SSH reachability and login stay unknown until the
        first SSH backup.
        """
        return self._username == "root"

    async def _config_ssh_read(
        self,
        remote_cmd: str,
        ssh: ConfigSshRunner | None,
        *,
        max_bytes: int,
        timeout: float,
    ) -> tuple[int | None, bytes, bytes]:
        """Run a fixed command over the PINNED SSH path and read it bounded.

        ``ssh`` is the core's pinned runner for this router
        (``ProviderContext.async_ssh_run_pinned`` bound by the provider,
        which ends in ``api.async_ssh_run_pinned``): own connection per call,
        host key checked in the handshake before any credential is sent,
        stdout capped at ``max_bytes`` while reading (the run is aborted
        above it), stderr capped at 4 KiB, the whole run bounded by
        ``timeout``, process and connection closed on error, timeout and
        cancellation. This method never opens SSH itself and never falls
        back to the shared, unverified transport: without ``ssh`` it refuses.

        Returns ``(exit status, stdout, first <= 4 KiB of stderr)``; stderr
        is only used for the error class and never logged.

        Raises:
            OpenWrtConfigFetchHostKeyError: no runner, or the pin rules
                refuse (``reason`` of the core: ``pin_pending``,
                ``mismatch``, ``algorithm_unavailable``, ``pin_invalid``,
                ``pin_unavailable`` ...). No credentials were sent.
            OpenWrtConfigFetchTooLargeError: stdout over ``max_bytes``.
            OpenWrtConfigFetchPermissionError: SSH login refused.
            OpenWrtConnectionError: SSH not reachable / API closing.
            OpenWrtTimeoutError: ``timeout`` seconds passed.
        """
        if self._closing:
            raise OpenWrtConnectionError("OpenWrtAPI is closing – SSH read rejected")
        if ssh is None:
            raise OpenWrtConfigFetchHostKeyError(
                "pin_unavailable", "no pinned SSH runner: the SSH path is not used"
            )
        try:
            async with asyncio.timeout(timeout):
                result = await ssh(remote_cmd, timeout, max_bytes)
        except TimeoutError as err:
            # MUST precede the OSError catch — TimeoutError subclasses OSError.
            raise OpenWrtTimeoutError(
                f"SSH command timed out after {timeout}s"
            ) from err
        except (OpenWrtConfigFetchError, OpenWrtConnectionError, OpenWrtTimeoutError):
            raise
        except OpenWrtHostKeyError as err:
            raise OpenWrtConfigFetchHostKeyError(
                err.reason, f"pinned SSH refused ({err.reason})"
            ) from err
        except OpenWrtSshOutputTooLargeError as err:
            raise OpenWrtConfigFetchTooLargeError(
                f"SSH output exceeds {max_bytes} bytes"
            ) from err
        except OpenWrtAuthError as err:
            # Never the reauth flow: a refused SSH login is a missing right.
            raise OpenWrtConfigFetchPermissionError("SSH login denied") from err
        except (OSError, asyncssh.Error) as err:
            raise OpenWrtConnectionError(
                f"SSH to {self._host} failed ({type(err).__name__})"
            ) from err
        out = result.stdout
        if isinstance(out, str):  # a runner that ignored binary=True
            out = out.encode("utf-8", errors="surrogateescape")
        if len(out) > max_bytes:  # defence in depth: the runner caps already
            raise OpenWrtConfigFetchTooLargeError(
                f"SSH output exceeds {max_bytes} bytes (stopped at {len(out)} bytes)"
            )
        stderr = result.stderr if isinstance(result.stderr, bytes) else b""
        return result.exit_status, bytes(out), stderr[:_CONFIG_PEEK_BYTES]

    # --- end Configuration Manager ---


# ---------------------------------------------------------------------------
# Realtime event stream (RT2): exceptions, object validation, SSE parser
# ---------------------------------------------------------------------------


class OpenWrtStreamError(OpenWrtResponseError):
    """Raised when a ubus SSE subscribe gets an unexpected answer.

    A subclass of OpenWrtResponseError (never OpenWrtAuthError): a stream
    problem must not end in the reauth flow.
    """


class OpenWrtStreamPermissionError(OpenWrtStreamError):
    """Raised when the session lacks the ``:subscribe`` ACL right (-13)."""


class OpenWrtStreamNotFoundError(OpenWrtStreamError):
    """Raised for HTTP 404 or a ubus "not found" answer to a subscribe."""


_STREAM_OBJECT_RE = re.compile(r"[A-Za-z0-9._-]{1,128}")
# uhttpd answers posix errors as {"code": -errno}: EACCES=13, EPERM=1. 6 is
# UBUS_STATUS_PERMISSION_DENIED, -32002 rpcd's JSON-RPC "access denied".
_STREAM_PERMISSION_CODES = frozenset({-13, -1, 6, -32002})
# ENOENT=2 as posix error; ubus METHOD_NOT_FOUND=3, NOT_FOUND=4 (either sign).
_STREAM_NOT_FOUND_CODES = frozenset({-2, 3, -3, 4, -4})


def validate_stream_object(obj: str) -> str:
    """Return ``obj`` if it may be subscribed, raise ValueError otherwise.

    Only ``[A-Za-z0-9._-]`` (it becomes a URL path segment), no ``.``/``..``
    and never ``hostapd-auth``: hostapd waits up to 1 s for an answer from
    every subscriber there, so subscribing delays every client login.
    """
    if not isinstance(obj, str) or not _STREAM_OBJECT_RE.fullmatch(obj):
        raise ValueError(f"invalid ubus object name for subscribe: {obj!r}")
    if obj in (".", ".."):
        raise ValueError(f"invalid ubus object name for subscribe: {obj!r}")
    if obj in STREAM_FORBIDDEN_OBJECTS:
        raise ValueError(
            f"subscribing to {obj!r} is not allowed (delays every client login)"
        )
    return obj


def stream_error_from_payload(payload: Any, obj: str) -> OpenWrtStreamError:
    """Map a JSON error body of a subscribe request to a stream exception.

    Accepts the uhttpd form ``{"code": -13, "message": "..."}`` and a
    JSON-RPC envelope ``{"error": {"code": ..., "message": ...}}``.
    """
    if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
        payload = payload["error"]
    code: Any = None
    message = ""
    if isinstance(payload, dict):
        code = payload.get("code")
        message = str(payload.get("message") or "")[:100]
    if code in _STREAM_PERMISSION_CODES:
        return OpenWrtStreamPermissionError(
            f"ubus stream {obj}: permission denied (code {code}) – the session "
            f"needs the ':subscribe' ACL right"
        )
    if code in _STREAM_NOT_FOUND_CODES or "not found" in message.lower():
        return OpenWrtStreamNotFoundError(
            f"ubus stream {obj}: object not found (code {code})"
        )
    return OpenWrtStreamError(f"ubus stream {obj}: error code {code}: {message}")


class SseStats:
    """Counters of an SSE parser; one instance may span several connections."""

    __slots__ = ("bad_json", "events", "oversize", "retry_ms")

    def __init__(self) -> None:
        """Start all counters at zero."""
        self.events: int = 0
        self.oversize: int = 0
        self.bad_json: int = 0
        # Last "retry:" hint of the server in ms (informational only).
        self.retry_ms: int | None = None


class SseParser:
    """Incremental parser for ``text/event-stream`` (bytes in, events out).

    Chunks may be split anywhere, also inside a line or a UTF-8 sequence.
    Handles LF and CRLF line ends, ``event:``, multiple ``data:`` lines
    (joined by ``\\n``), ``retry:``, ``id:`` (ignored) and comment lines
    starting with ``:``. Every event's data must be a JSON object; anything
    else is dropped and counted in ``stats.bad_json``. An event whose data
    exceeds ``max_event_bytes`` is dropped and counted in ``stats.oversize``;
    memory stays bounded by roughly twice that limit.
    """

    def __init__(
        self,
        max_event_bytes: int = STREAM_EVENT_MAX_BYTES,
        stats: SseStats | None = None,
    ) -> None:
        """Create a parser with an empty buffer."""
        self._max = max_event_bytes
        self.stats = stats if stats is not None else SseStats()
        self._buf = bytearray()  # incomplete line
        self._skip_line = False  # discarding the rest of an over-long line
        self._event = ""
        self._data: list[bytes] = []
        self._size = 0
        self._oversize = False

    def feed(self, chunk: bytes | str) -> list[tuple[str, dict[str, Any]]]:
        """Consume a chunk and return the events it completed."""
        if isinstance(chunk, str):
            chunk = chunk.encode()
        out: list[tuple[str, dict[str, Any]]] = []
        start = 0
        while True:
            newline = chunk.find(b"\n", start)
            if newline < 0:
                if not self._skip_line:
                    self._buf += chunk[start:]
                    if len(self._buf) > self._max:
                        self._buf.clear()
                        self._skip_line = True
                        self._oversize = True
                break
            piece = chunk[start:newline]
            start = newline + 1
            if self._skip_line:
                self._skip_line = False
                continue
            if self._buf:
                self._buf += piece
                line = bytes(self._buf)
                self._buf.clear()
            else:
                line = bytes(piece)
            if line.endswith(b"\r"):
                line = line[:-1]
            self._line(line, out)
        return out

    def _line(self, line: bytes, out: list[tuple[str, dict[str, Any]]]) -> None:
        """Handle one complete line (without its line end)."""
        if not line:
            self._dispatch(out)
            return
        if line.startswith(b":"):
            return
        if len(line) > self._max:
            self._oversize = True
            return
        field, sep, value = line.partition(b":")
        if sep and value.startswith(b" "):
            value = value[1:]
        if field == b"data":
            if self._oversize:
                return
            self._size += len(value) + 1
            if self._size > self._max:
                self._oversize = True
                self._data.clear()
                return
            self._data.append(value)
        elif field == b"event":
            self._event = value.decode("utf-8", "replace")
        elif field == b"retry":
            if value.isdigit():
                self.stats.retry_ms = int(value)
        # "id" and unknown fields are ignored (SSE spec).

    def _dispatch(self, out: list[tuple[str, dict[str, Any]]]) -> None:
        """Finish the current event at a blank line."""
        event = self._event or "message"
        data = self._data
        oversize = self._oversize
        self._event = ""
        self._data = []
        self._size = 0
        self._oversize = False
        if oversize:
            self.stats.oversize += 1
            return
        if not data:
            return  # no data lines: nothing to dispatch (SSE spec)
        try:
            payload = json.loads(b"\n".join(data).decode("utf-8"))
        except ValueError:  # UnicodeDecodeError and JSONDecodeError
            self.stats.bad_json += 1
            return
        if not isinstance(payload, dict):
            self.stats.bad_json += 1
            return
        self.stats.events += 1
        out.append((event, payload))


def parse_sse(
    chunks: Iterable[bytes | str],
    max_event_bytes: int = STREAM_EVENT_MAX_BYTES,
    stats: SseStats | None = None,
) -> list[tuple[str, dict[str, Any]]]:
    """Parse a whole SSE body given as chunks (pure helper for tests/tools)."""
    parser = SseParser(max_event_bytes, stats)
    out: list[tuple[str, dict[str, Any]]] = []
    for chunk in chunks:
        out.extend(parser.feed(chunk))
    return out


# --- Configuration Manager (config_*) ---
# Exceptions, constants and pure helpers of the config_* methods of OpenWrtAPI.


class OpenWrtConfigFetchError(OpenWrtResponseError):
    """Raised when a configuration fetch (archive, UCI, packages) fails.

    A subclass of OpenWrtResponseError, never OpenWrtAuthError: a missing
    right must not end in the reauth flow. ``error_class`` is the error class
    of the Configuration API (core_errors.ErrorClass value). Messages carry
    only the error class, HTTP status / exit code and lengths.
    """

    error_class: str = "incomplete"


class OpenWrtConfigFetchPermissionError(OpenWrtConfigFetchError):
    """The router refused: ACL lacks the right, SSH user not root or denied."""

    error_class = "permission"


class OpenWrtConfigFetchNotAvailableError(OpenWrtConfigFetchError):
    """The source does not exist (no LuCI/cgi-io, HTTP 404, unknown config)."""

    error_class = "not_available"


class OpenWrtConfigFetchInsecureTransportError(OpenWrtConfigFetchNotAvailableError):
    """cgi-backup refused on a plain HTTP entry; nothing was sent.

    ``not_available`` with ``reason`` ``insecure_transport``: the archive
    (all router secrets) and the session token travel only over TLS.
    """

    reason = "insecure_transport"

    def __init__(
        self,
        message: str = "cgi-backup refused: plain HTTP entry (archive only over TLS)",
    ) -> None:
        """Fixed text; no host, no token."""
        super().__init__(message)


class OpenWrtConfigFetchTooLargeError(OpenWrtConfigFetchError):
    """The answer exceeded ``max_bytes``; reading was stopped."""

    error_class = "too_large"


class OpenWrtConfigFetchIncompleteError(OpenWrtConfigFetchError):
    """No usable result: wrong status, non-gzip body, exit code != 0, cut off."""

    error_class = "incomplete"


class OpenWrtConfigFetchHostKeyError(OpenWrtConfigFetchError):
    """The pinned SSH path refused: no SSH command ran, no credential was sent.

    ``error_class`` ``denied`` (the core's class for a refused call; its ACL
    deploy reports the same case as ``denied`` with reason ``ssh_<reason>``).
    ``reason`` is the core's host-key reason (``pin_pending``, ``mismatch``,
    ``algorithm_unavailable``, ``pin_invalid``, ``pin_store_unavailable``,
    ``pin_unavailable`` = no pinned runner / no pin store ...). Never a
    retry on the unpinned transport.
    """

    error_class = "denied"

    def __init__(self, reason: str, message: str) -> None:
        """Remember the core's reason (no fingerprints, no host)."""
        super().__init__(message)
        self.reason = reason


# Pinned SSH runner of the config path: (command, timeout_s, max_stdout_bytes)
# -> awaitable of an ``api.PinnedSshResult`` (binary stdout). The provider
# binds it to ``ProviderContext.async_ssh_run_pinned`` of one router; it may
# raise OpenWrtHostKeyError, OpenWrtSshOutputTooLargeError, OpenWrtAuthError,
# OpenWrtTimeoutError, OpenWrtConnectionError or an OpenWrtConfigFetchError.
ConfigSshRunner = Callable[[str, float, int], Any]


# cgi-io selects its mode by argv[0]; LuCI links /www/cgi-bin/cgi-backup to it.
_CONFIG_CGI_BACKUP_PATH = "/cgi-bin/cgi-backup"
# Fixed command, no user input (same call as cgi-io's main_backup).
_CONFIG_SSH_BACKUP_CMD = "/sbin/sysupgrade --create-backup -"
_CONFIG_GZIP_MAGIC = b"\x1f\x8b"
_CONFIG_CHUNK_BYTES = 65536
# Head of a non-archive answer / of stderr kept for the error class.
_CONFIG_PEEK_BYTES = 4096
# Equals config_const.UCI_TEXT_MAX_BYTES (not imported: config_const stays
# free of api.py and vice versa); larger output is too_large (review M6).
_CONFIG_UCI_SHOW_MAX_BYTES = 1024 * 1024
_CONFIG_PACKAGES_MAX_BYTES = 2 * 1024 * 1024
_CONFIG_SSH_TEXT_TIMEOUT = 30.0
_CONFIG_RPC_SYS_OBJECT = "rpc-sys"
_CONFIG_RPC_SYS_PACKAGELIST = "packagelist"
# rpcd's ACL check, read-only; cgi-io's main_backup asks exactly this before
# it runs sysupgrade (review M1: the probe never creates a backup).
_CONFIG_SESSION_OBJECT = "session"
_CONFIG_SESSION_ACCESS = "access"
_CONFIG_BACKUP_ACL = {"scope": "cgi-io", "object": "backup", "function": "read"}
# UCI package name: letters, digits, "_" and "-", no leading "-" (option).
_CONFIG_NAME_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,63}")
# apk (OpenWrt >= 25) before opkg, like _UPDATE_CHECK_SCRIPT. Read-only:
# `apk list -I` prints "<name>-<version> <arch> {<origin>} (<license>)
# [installed]", `opkg list-installed` prints "<name> - <version>".
_CONFIG_PACKAGES_SCRIPT = (
    "if command -v apk >/dev/null 2>&1; then "
    "echo '@@pm=apk'; apk list -I 2>/dev/null; "
    "elif command -v opkg >/dev/null 2>&1; then "
    "echo '@@pm=opkg'; opkg list-installed 2>/dev/null; "
    "else echo '@@pm=none'; fi"
)
# Error codes in a JSON body: rpcd -32002, ubus 6, posix -EACCES/-EPERM, HTTP.
_CONFIG_PERMISSION_CODES = frozenset({-32002, 6, -13, -1, 401, 403})
# ubus METHOD_NOT_FOUND/NOT_FOUND, posix -ENOENT, HTTP 404.
_CONFIG_NOT_FOUND_CODES = frozenset({3, 4, -2, -3, -4, 404})
_CONFIG_DENIED_WORDS = (
    "permission denied",
    "access denied",
    "forbidden",
    "unauthorized",
    "not authorized",
)


def _config_check_limits(max_bytes: Any, timeout: Any) -> None:
    """Raise ValueError unless both limits are positive numbers."""
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0:
        raise ValueError("max_bytes must be a positive int")
    if (
        isinstance(timeout, bool)
        or not isinstance(timeout, int | float)
        or not 0 < timeout < float("inf")
    ):
        raise ValueError("timeout must be a positive number")


def _config_check_name(config: Any) -> str:
    """Return ``config`` if it is a safe UCI config name, else ValueError."""
    if not isinstance(config, str) or not _CONFIG_NAME_RE.fullmatch(config):
        raise ValueError("invalid UCI config name")
    return config


def _config_json_code(head: bytes) -> int | None:
    """Return the error code of a JSON error body, None if there is none."""
    try:
        payload = json.loads(head)
    except ValueError:
        return None
    if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
        payload = payload["error"]
    code = payload.get("code") if isinstance(payload, dict) else None
    return code if isinstance(code, int) and not isinstance(code, bool) else None


def _config_classify_body(head: bytes, content_type: str) -> OpenWrtConfigFetchError:
    """Map a cgi-backup HTTP 200 answer without gzip magic to an error.

    Rules: empty → incomplete. JSON with a permission code → permission,
    with a not-found code → not_available. Any body that says denied /
    forbidden / unauthorized → permission. Other HTML (a web page instead
    of the CGI) or "not found" → not_available. Everything else → incomplete.
    """
    text = head.decode("utf-8", errors="replace").strip().lower()
    if not text:
        return OpenWrtConfigFetchIncompleteError(
            f"cgi-backup: HTTP 200 with empty or truncated body ({len(head)} bytes)"
        )
    ctype = content_type.lower()
    if "html" in ctype or text.startswith("<"):
        kind = "html"
    elif "json" in ctype or text.startswith(("{", "[")):
        kind = "json"
    else:
        kind = "text"
    what = f"cgi-backup: HTTP 200 with {kind} body instead of gzip ({len(head)} bytes)"
    if kind == "json":
        code = _config_json_code(head)
        if code in _CONFIG_PERMISSION_CODES:
            return OpenWrtConfigFetchPermissionError(f"{what}, code {code}")
        if code in _CONFIG_NOT_FOUND_CODES:
            return OpenWrtConfigFetchNotAvailableError(f"{what}, code {code}")
    if any(word in text for word in _CONFIG_DENIED_WORDS):
        return OpenWrtConfigFetchPermissionError(what)
    if kind == "html" or "not found" in text:
        return OpenWrtConfigFetchNotAvailableError(what)
    return OpenWrtConfigFetchIncompleteError(what)


def _config_classify_exit(
    what: str, rc: int | None, stderr_head: bytes
) -> OpenWrtConfigFetchError:
    """Map a failed SSH text command to an error (stderr only classifies)."""
    lowered = stderr_head.lower()
    message = f"{what}: exit {rc}, stderr {len(stderr_head)} bytes"
    if b"not found" in lowered:
        return OpenWrtConfigFetchNotAvailableError(message)
    if b"denied" in lowered:
        return OpenWrtConfigFetchPermissionError(message)
    return OpenWrtConfigFetchIncompleteError(message)


def _config_packages_from_rpc(result: Any) -> dict[str, str]:
    """Return ``{name: version}`` from an rpc-sys packagelist reply."""
    packages = result.get("packages") if isinstance(result, dict) else None
    if not isinstance(packages, dict):
        return {}
    return {
        name: version
        for name, version in packages.items()
        if isinstance(name, str) and isinstance(version, str) and name and version
    }


def _config_parse_package_output(text: str) -> dict[str, str]:
    """Parse the output of ``_CONFIG_PACKAGES_SCRIPT`` into ``{name: version}``."""
    lines = text.splitlines()
    manager = ""
    packages: dict[str, str] = {}
    for raw in lines:
        line = raw.strip()
        if line.startswith("@@pm="):
            manager = line.removeprefix("@@pm=")
            continue
        if not line:
            continue
        if manager == "apk":
            parsed = _split_apk_pkgver(line.split()[0])
            if parsed is not None:
                packages[parsed[0]] = parsed[1]
        elif manager == "opkg":
            parts = [part.strip() for part in line.split(" - ", 1)]
            if len(parts) == 2 and all(parts) and " " not in parts[0]:
                packages[parts[0]] = parts[1]
    return packages


# --- end Configuration Manager ---
# ===========================================================================
# Config/backup path: SSH with TOFU host-key pinning (additive block)
# ===========================================================================
# The shared SSH transport (OpenWrtAPI._asyncssh_get_connection) connects with
# known_hosts=None as long as nobody has confirmed the router's host key, and
# with the confirmed pin after that. The config/backup path — which pulls
# archives full of router secrets — never runs without one and uses
# async_ssh_run_pinned():
#
#   * first contact: one connection WITHOUT credentials reads the host key
#     and stops before authentication; the key goes to the caller's pin
#     store (the core records it as pending). Authentication only ever
#     happens against a CONFIRMED pin (security review 2026-11-18);
#   * every later use: only the pinned key is trusted (asyncssh checks it
#     during the handshake, before any password is sent);
#   * output is capped (stdout by the caller, stderr at 4 KiB);
#   * mismatch: OpenWrtHostKeyMismatchError. There is no fallback to the
#     unpinned transport — not here, and callers must not add one.
#
# Own connection per call (never the shared, unverified one). Storage of the
# pin belongs to the enterprise core; this block only defines the shape.
# No new imports (this block may only be appended): plain classes instead of
# dataclasses, ISO timestamps from ``time``.


class OpenWrtHostKeyError(Exception):
    """The pinned SSH path refused to run (never retried unpinned).

    ``reason``: ``mismatch`` | ``algorithm_unavailable`` | ``pin_invalid`` |
    ``pin_save_failed`` | ``no_host_key``; a pin store may raise its own
    reason (the core: ``pin_pending``, ``pin_refused``), passed through as is.
    """

    def __init__(
        self,
        reason: str,
        message: str,
        *,
        host: str | None = None,
        expected_fingerprint: str | None = None,
        presented_fingerprint: str | None = None,
    ) -> None:
        """Remember why and which keys were involved (fingerprints only)."""
        super().__init__(message)
        self.reason = reason
        self.host = host
        self.expected_fingerprint = expected_fingerprint
        self.presented_fingerprint = presented_fingerprint


class OpenWrtHostKeyMismatchError(OpenWrtHostKeyError):
    """The router presented a host key other than the pinned one."""


class HostKeyPin:
    """Pinned SSH host key of one router (immutable).

    ``fingerprint`` as ``ssh-keygen -l`` prints it (``SHA256:...``);
    ``public_key`` is the OpenSSH one-line form, so the pin can be checked
    inside the handshake; ``host`` is where it was first seen (information
    only — a router keeps its pin when its address changes); ``pinned_at``
    is an ISO-8601 UTC string.
    """

    __slots__ = ("algorithm", "fingerprint", "host", "pinned_at", "public_key")

    algorithm: str
    fingerprint: str
    host: str
    pinned_at: str
    public_key: str

    def __init__(
        self,
        *,
        algorithm: str,
        fingerprint: str,
        public_key: str,
        host: str,
        pinned_at: str,
    ) -> None:
        """Store the fields (all required, all non-empty strings)."""
        values = {
            "algorithm": algorithm,
            "fingerprint": fingerprint,
            "public_key": public_key,
            "host": host,
            "pinned_at": pinned_at,
        }
        for name, value in values.items():
            if not isinstance(value, str) or not value:
                raise ValueError(f"HostKeyPin.{name} must be a non-empty string")
            object.__setattr__(self, name, value)

    def __setattr__(self, name: str, value: Any) -> None:
        """Pins are immutable."""
        raise AttributeError("HostKeyPin is immutable")

    def __eq__(self, other: object) -> bool:
        """Equal if all fields are equal."""
        if not isinstance(other, HostKeyPin):
            return NotImplemented
        return self.to_dict() == other.to_dict()

    def __hash__(self) -> int:
        """Hash of the fields."""
        return hash(tuple(sorted(self.to_dict().items())))

    def __repr__(self) -> str:
        """Short form without the full key."""
        return f"HostKeyPin({self.algorithm} {self.fingerprint} @ {self.host})"

    def to_dict(self) -> dict[str, str]:
        """JSON-safe form for the pin store."""
        return {
            "algorithm": self.algorithm,
            "fingerprint": self.fingerprint,
            "public_key": self.public_key,
            "host": self.host,
            "pinned_at": self.pinned_at,
        }

    @classmethod
    def from_dict(cls, data: Any) -> HostKeyPin:
        """Inverse of :meth:`to_dict`; TypeError/ValueError on bad data."""
        if not isinstance(data, dict):
            raise TypeError("HostKeyPin data must be a dict")
        return cls(
            algorithm=data.get("algorithm"),
            fingerprint=data.get("fingerprint"),
            public_key=data.get("public_key"),
            host=data.get("host"),
            pinned_at=data.get("pinned_at"),
        )

    @classmethod
    def from_key(cls, key: asyncssh.SSHKey, host: str) -> HostKeyPin:
        """Pin for a host key the server presented (now, UTC)."""
        return cls(
            algorithm=key.get_algorithm(),
            fingerprint=key.get_fingerprint("sha256"),
            public_key=key.export_public_key("openssh").decode("ascii").strip(),
            host=host,
            pinned_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        )

    def to_key(self) -> asyncssh.SSHKey:
        """The pinned public key.

        OpenWrtHostKeyError(``pin_invalid``) if the stored key does not parse
        or does not match the stored fingerprint.
        """
        try:
            key = asyncssh.import_public_key(self.public_key)
        except (asyncssh.KeyImportError, ValueError, TypeError) as err:
            raise OpenWrtHostKeyError(
                "pin_invalid", "stored host key does not parse", host=self.host
            ) from err
        if key.get_fingerprint("sha256") != self.fingerprint:
            raise OpenWrtHostKeyError(
                "pin_invalid",
                "stored host key does not match its fingerprint",
                host=self.host,
                expected_fingerprint=self.fingerprint,
            )
        return key


class HostKeyPinStore:
    """Where the pin of ONE router lives (implemented by the enterprise core).

    Duck-typed: any object with these two coroutines works. The core binds
    an instance to a router_id, so the pin follows the router, not its IP.
    """

    async def async_load_pin(self) -> HostKeyPin | None:
        """Return the pin, or None if this router was never pinned.

        May raise OpenWrtHostKeyError to refuse before any connection (the
        core does while a first-seen key awaits confirmation).
        """
        raise NotImplementedError

    async def async_save_pin(self, pin: HostKeyPin) -> None:
        """Persist the first-use pin; raise if it cannot be stored.

        An OpenWrtHostKeyError raised here (e.g. ``pin_pending``) is passed
        through unchanged and the command does not run.
        """
        raise NotImplementedError


class PinnedSshResult:
    """Outcome of :func:`async_ssh_run_pinned` (read-only attributes).

    ``stderr`` is capped at :data:`PINNED_SSH_STDERR_MAX_BYTES`;
    ``stderr_truncated`` says whether more was sent (and dropped).
    """

    __slots__ = (
        "exit_status",
        "pin",
        "pinned_now",
        "stderr",
        "stderr_truncated",
        "stdout",
    )

    exit_status: int
    pin: HostKeyPin
    pinned_now: bool
    stderr: bytes
    stderr_truncated: bool
    stdout: str | bytes

    def __init__(
        self,
        *,
        exit_status: int,
        stdout: str | bytes,
        stderr: bytes,
        pin: HostKeyPin,
        pinned_now: bool,
        stderr_truncated: bool = False,
    ) -> None:
        """Store the fields."""
        object.__setattr__(self, "exit_status", exit_status)
        object.__setattr__(self, "stdout", stdout)
        object.__setattr__(self, "stderr", stderr)
        object.__setattr__(self, "pin", pin)
        object.__setattr__(self, "pinned_now", pinned_now)
        object.__setattr__(self, "stderr_truncated", stderr_truncated)

    def __setattr__(self, name: str, value: Any) -> None:
        """Results are immutable."""
        raise AttributeError("PinnedSshResult is immutable")

    def __repr__(self) -> str:
        """Short form without the output."""
        return (
            f"PinnedSshResult(exit_status={self.exit_status}, "
            f"pin={self.pin!r}, pinned_now={self.pinned_now})"
        )


# Output caps of the pinned path (security review 2026-11-18, finding 3).
# stdout: the caller passes ``max_output_bytes``; the default is the core's
# per-artifact limit (core_models.DEFAULT_ROUTER_STORAGE_LIMIT_BYTES, 50 MiB;
# a test keeps both in step) plus 1 MiB margin. Above it the run is aborted
# with OpenWrtSshOutputTooLargeError. stderr is kept up to 4 KiB, the rest
# is read and dropped (``stderr_truncated``), so the channel never stalls.
PINNED_SSH_OUTPUT_MARGIN_BYTES = 1024 * 1024
PINNED_SSH_DEFAULT_MAX_OUTPUT_BYTES = 50 * 1024 * 1024 + PINNED_SSH_OUTPUT_MARGIN_BYTES
PINNED_SSH_STDERR_MAX_BYTES = 4096
_PINNED_READ_CHUNK = 65536


class OpenWrtSshOutputTooLargeError(Exception):
    """The pinned command produced more stdout than the caller allowed.

    The process was closed; nothing of the output is returned.
    ``error_class`` is ``too_large`` (the core maps it to its own error).
    """

    error_class = "too_large"

    def __init__(self, message: str, *, limit_bytes: int, received_bytes: int):
        """Remember the cap and how much arrived before the abort."""
        super().__init__(message)
        self.limit_bytes = limit_bytes
        self.received_bytes = received_bytes


class _PinningSSHClient(asyncssh.SSHClient):
    """Host-key decision for one handshake.

    asyncssh calls validate_host_public_key only for a key that is NOT in
    the trusted list. Pinned: the trusted list is exactly the pinned key, so
    a call here means a different key -> False (handshake aborted before
    authentication). First contact (``pinned_key`` None): remember the key
    and ALSO return False, so the handshake stops before authentication and
    no credential is ever sent to an unconfirmed host (finding 2).
    """

    def __init__(self, pinned_key: asyncssh.SSHKey | None) -> None:
        """``pinned_key`` None = first contact (capture only)."""
        self.pinned_key = pinned_key
        self.presented_key: asyncssh.SSHKey | None = None

    def validate_host_public_key(
        self, host: str, addr: str, port: int, key: asyncssh.SSHKey
    ) -> bool:
        """Capture on first contact (refuse); otherwise only the pinned key."""
        self.presented_key = key
        if self.pinned_key is None:
            return False
        return key.public_data == self.pinned_key.public_data


def _fingerprint(key: asyncssh.SSHKey | None) -> str | None:
    """sha256 fingerprint or None."""
    return None if key is None else key.get_fingerprint("sha256")


async def _pinned_connect(
    api: OpenWrtAPI, password: str | None, client: _PinningSSHClient
) -> asyncssh.SSHClientConnection:
    """One authenticating connection attempt; only ever with a pinned key.

    ``known_hosts`` is a 3-tuple (trusted keys, CA keys, revoked keys): never
    None (that disables checking) and never empty/falsy (that would read
    ~/.ssh/known_hosts). The pin also restricts the host-key algorithms to
    the pinned key's type.
    """
    pinned_key = client.pinned_key
    if pinned_key is None:  # never authenticate against an unconfirmed key
        raise OpenWrtHostKeyError(
            "pin_pending", "no confirmed host key pin; not authenticating"
        )
    return await asyncssh.connect(
        api._host,
        username=api._username,
        password=password,
        known_hosts=([pinned_key], [], []),
        client_factory=lambda: client,
        connect_timeout=SSH_CONNECT_TIMEOUT,
    )


async def _capture_host_key(api: OpenWrtAPI) -> asyncssh.SSHKey:
    """First contact: read the host key WITHOUT any credentials.

    The client refuses the key in the handshake (after recording it), so
    asyncssh aborts before authentication: no password, no client key, no
    agent, no GSSAPI. Returns the presented key.
    """
    client = _PinningSSHClient(None)
    try:
        conn = await asyncssh.connect(
            api._host,
            username=api._username,
            password=None,
            client_keys=None,
            agent_path=None,
            gss_host=None,
            known_hosts=([], [], []),
            client_factory=lambda: client,
            connect_timeout=SSH_CONNECT_TIMEOUT,
        )
    except asyncssh.HostKeyNotVerifiable:
        conn = None  # expected: the key was refused before authentication
    except (OSError, asyncssh.Error) as err:
        if client.presented_key is None:
            raise OpenWrtConnectionError(
                f"pinned SSH connection to {api._host} failed: {err}"
            ) from err
        conn = None
    if conn is not None:  # defence in depth: never keep such a connection
        with contextlib.suppress(Exception):
            conn.close()
    if client.presented_key is None:
        raise OpenWrtHostKeyError(
            "no_host_key", f"{api._host} presented no host key", host=api._host
        )
    return client.presented_key


async def async_ssh_run_pinned(
    api: OpenWrtAPI,
    remote_cmd: str,
    *,
    pin_store: HostKeyPinStore,
    timeout: float = 60.0,
    binary: bool = False,
    max_output_bytes: int | None = None,
) -> PinnedSshResult:
    """Run one command over SSH with a pinned host key (config/backup path).

    First contact (no confirmed pin): one connection WITHOUT credentials
    reads the host key and stops before authentication; the key goes to
    ``pin_store.async_save_pin``. The core's store records it as pending
    and raises ``pin_pending`` (policy ``confirm``). A store that confirms
    at once (policy ``tofu``) returns; the pin is then loaded again and
    only a SECOND connection, pinned to it, authenticates.

    Auth (pinned connections only) mirrors the shared transport (password
    first unless the instance already switched to key auth, then key auth
    on PermissionDenied) but never changes the instance's state. The
    password is only the asyncssh ``password=`` kwarg.

    ``max_output_bytes``: stdout cap (default
    :data:`PINNED_SSH_DEFAULT_MAX_OUTPUT_BYTES`); above it the process is
    closed and OpenWrtSshOutputTooLargeError raised. stderr is capped at
    :data:`PINNED_SSH_STDERR_MAX_BYTES` (``stderr_truncated``).

    Raises:
        OpenWrtHostKeyMismatchError: the router's key differs from the pin
            (``mismatch``) or its key type is no longer offered
            (``algorithm_unavailable``). No unpinned retry.
        OpenWrtHostKeyError: stored pin unusable (``pin_invalid``), first-use
            pin could not be stored (``pin_save_failed``), the store did not
            confirm it (``pin_pending``), or no host key (``no_host_key``).
        OpenWrtSshOutputTooLargeError: stdout above ``max_output_bytes``.
        OpenWrtAuthError: SSH login refused with password and with key.
        OpenWrtTimeoutError / OpenWrtConnectionError: transport failures.
    """
    if api._closing:
        raise OpenWrtConnectionError("API is closing")
    cap = (
        PINNED_SSH_DEFAULT_MAX_OUTPUT_BYTES
        if max_output_bytes is None
        else int(max_output_bytes)
    )
    if cap <= 0:
        raise ValueError("max_output_bytes must be positive")
    pin = await pin_store.async_load_pin()
    pinned_key = pin.to_key() if pin is not None else None
    try:
        async with asyncio.timeout(timeout):
            pinned_now = False
            if pin is None:
                pin, pinned_key = await _first_contact(api, pin_store)
                pinned_now = True
            return await _ssh_run_pinned_inner(
                api, remote_cmd, pin, pinned_key, binary, cap, pinned_now
            )
    except TimeoutError as err:
        raise OpenWrtTimeoutError(f"pinned SSH to {api._host} timed out") from err


async def _first_contact(
    api: OpenWrtAPI, pin_store: HostKeyPinStore
) -> tuple[HostKeyPin, asyncssh.SSHKey]:
    """Capture the key without credentials, hand it to the store, reload.

    Returns the CONFIRMED pin (only a store that auto-confirms returns at
    all); anything else raises before any authentication.
    """
    presented = await _capture_host_key(api)
    candidate = HostKeyPin.from_key(presented, api._host)
    try:
        await pin_store.async_save_pin(candidate)
    except OpenWrtHostKeyError:
        raise  # the store's own refusal (e.g. pin_pending), as is
    except Exception as err:
        raise OpenWrtHostKeyError(
            "pin_save_failed",
            f"could not store the host key pin of {api._host}",
            host=api._host,
            presented_fingerprint=candidate.fingerprint,
        ) from err
    confirmed = await pin_store.async_load_pin()
    if confirmed is None:
        raise OpenWrtHostKeyError(
            "pin_pending",
            "the first-seen host key is not confirmed; not authenticating",
            host=api._host,
            presented_fingerprint=candidate.fingerprint,
        )
    confirmed_key = confirmed.to_key()
    if confirmed_key.public_data != presented.public_data:
        raise OpenWrtHostKeyMismatchError(
            "mismatch",
            f"SSH host key of {api._host} differs from the stored pin",
            host=api._host,
            expected_fingerprint=confirmed.fingerprint,
            presented_fingerprint=candidate.fingerprint,
        )
    _LOGGER.info(
        "Pinned SSH host key of %s on first use (store confirmed it): %s",
        api._host,
        confirmed.fingerprint,
    )
    return confirmed, confirmed_key


async def _read_capped(stream: Any, cap: int, *, drain: bool) -> tuple[bytes, int]:
    """(first ``cap`` bytes, total bytes seen) of an asyncssh stream.

    ``drain`` False stops right after the cap is exceeded; True reads to EOF
    and drops everything above the cap.
    """
    buf = bytearray()
    total = 0
    while True:
        chunk = await stream.read(_PINNED_READ_CHUNK)
        if not chunk:
            return bytes(buf), total
        total += len(chunk)
        room = cap - len(buf)
        if room > 0:
            buf.extend(chunk[:room])
        if total > cap and not drain:
            return bytes(buf), total


async def _run_capped(
    conn: asyncssh.SSHClientConnection, remote_cmd: str, cap: int, host: str
) -> tuple[int | None, bytes, bytes, bool]:
    """Run once: (exit_status, stdout, stderr, stderr_truncated); stdout capped."""
    process = await conn.create_process(remote_cmd, encoding=None)
    err_task = asyncio.ensure_future(
        _read_capped(process.stderr, PINNED_SSH_STDERR_MAX_BYTES, drain=True)
    )
    try:
        out, out_total = await _read_capped(process.stdout, cap, drain=False)
        if out_total > cap:
            _LOGGER.warning(
                "Pinned SSH command on %s produced more than %d bytes; aborted",
                host,
                cap,
            )
            raise OpenWrtSshOutputTooLargeError(
                f"pinned SSH output from {host} exceeds {cap} bytes",
                limit_bytes=cap,
                received_bytes=out_total,
            )
        err, err_total = await err_task
        await process.wait_closed()
        return process.exit_status, out, err, err_total > len(err)
    finally:
        if not err_task.done():
            err_task.cancel()
            with contextlib.suppress(BaseException):
                await err_task
        with contextlib.suppress(Exception):
            process.close()


async def _ssh_run_pinned_inner(
    api: OpenWrtAPI,
    remote_cmd: str,
    pin: HostKeyPin,
    pinned_key: asyncssh.SSHKey,
    binary: bool,
    cap: int,
    pinned_now: bool,
) -> PinnedSshResult:
    """Connect pinned (password, then key), verify the host key, run once."""
    use_key = api._ssh_use_key  # read only; the shared transport owns it
    for _attempt in range(2):
        password = None if use_key else api._password
        client = _PinningSSHClient(pinned_key)
        try:
            conn = await _pinned_connect(api, password, client)
        except asyncssh.HostKeyNotVerifiable as err:
            raise OpenWrtHostKeyMismatchError(
                "mismatch",
                f"SSH host key of {api._host} does not match the pinned key",
                host=api._host,
                expected_fingerprint=_fingerprint(pinned_key),
                presented_fingerprint=_fingerprint(client.presented_key),
            ) from err
        except asyncssh.KeyExchangeFailed as err:
            raise OpenWrtHostKeyMismatchError(
                "algorithm_unavailable",
                f"{api._host} no longer offers the pinned host key type "
                f"{pinned_key.get_algorithm()}",
                host=api._host,
                expected_fingerprint=_fingerprint(pinned_key),
            ) from err
        except asyncssh.PermissionDenied as err:
            if use_key:
                raise OpenWrtAuthError(
                    f"SSH login to {api._host} refused (password and key)"
                ) from err
            use_key = True
            continue
        except (OSError, asyncssh.Error) as err:
            raise OpenWrtConnectionError(
                f"pinned SSH connection to {api._host} failed: {err}"
            ) from err
        try:
            presented_key = conn.get_server_host_key()
            if presented_key is None:
                raise OpenWrtHostKeyError(
                    "no_host_key", f"{api._host} presented no host key", host=api._host
                )
            if presented_key.public_data != pinned_key.public_data:
                # Defence in depth: asyncssh should already have refused.
                raise OpenWrtHostKeyMismatchError(
                    "mismatch",
                    f"SSH host key of {api._host} does not match the pinned key",
                    host=api._host,
                    expected_fingerprint=_fingerprint(pinned_key),
                    presented_fingerprint=_fingerprint(presented_key),
                )
            try:
                exit_status, stdout_b, stderr_b, stderr_cut = await _run_capped(
                    conn, remote_cmd, cap, api._host
                )
            except (OSError, asyncssh.Error) as err:  # e.g. the router restarts
                raise OpenWrtConnectionError(
                    f"pinned SSH connection to {api._host} was lost: "
                    f"{type(err).__name__}"
                ) from err
        finally:
            with contextlib.suppress(Exception):
                conn.close()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(conn.wait_closed(), timeout=2.0)
        rc = exit_status if exit_status is not None else SUBPROCESS_RC_FAILED_TO_SPAWN
        return PinnedSshResult(
            exit_status=rc,
            stdout=stdout_b if binary else stdout_b.decode(errors="replace"),
            stderr=stderr_b,
            pin=pin,
            pinned_now=pinned_now,
            stderr_truncated=stderr_cut,
        )
    raise OpenWrtAuthError(f"SSH login to {api._host} refused")


# =============================================================================
# --- Network Diagnostics (release 1.47.0) ------------------------------------
# =============================================================================
# Home-Assistant-side measurements of the ``net_diagnostics`` module
# (diag_runtime.py) and the pure reader of the poll's interface dump. This
# block is the only place where the module touches the network. Rules:
#
# * A probe accepts only a ``diag_targets.PinnedTarget`` (an address vetted by
#   the target registry). Hostnames are resolved here (``async_diag_resolve``)
#   and every resolved address must pass ``check_resolved`` (DNS-rebinding
#   guard) before any connect; ``may_query`` decides whether the resolver may
#   be asked at all.
# * No shell, no subprocess, no raw sockets: an ICMP target is SKIPPED on the
#   Home Assistant side (ping needs privileges HA does not have).
# * Every probe has a hard timeout, never raises (except CancelledError and
#   a wrong argument type) and returns one normalised ``ProbeResult``. Its
#   evidence holds codes and numbers only, never an address, a name or a
#   response body.
# * Load per probe (no loss, no retry): TCP connect about 7 packets (3
#   handshake, 4 close); DNS 2 packets (1 query, 1 answer); HTTP about 11
#   packets (TCP plus request, response and ACKs). Resolving a hostname
#   target adds what HA's system resolver sends (normally 2 to 4 packets).
# * The HTTP probe asks for a no-content URL only, sends no credentials, no
#   cookies and no body, reads the status line only and never follows a
#   redirect (a 3xx is a FAILED result with the status code as evidence).
#
# Socket primitives sit in ``DiagTransport`` so tests can redirect a vetted
# public address to a loopback server; production code uses the defaults.

import secrets
import socket
from collections.abc import Awaitable
from dataclasses import dataclass as _diag_dataclass
from dataclasses import field as _diag_field

from .diag_model import (
    AddressFamily,
    MeasurementPoint,
    ProbeKind,
    ProbeOutcome,
    ProbeResult,
    Stage,
)
from .diag_targets import (
    PendingTarget,
    PinnedTarget,
    Refusal,
    TargetKind,
    TargetRegistry,
    TargetScope,
    normalize_host,
)

DIAG_FACTS_VERSION = 1
DIAG_MAX_DNS_SERVERS = 8
DIAG_TCP_TIMEOUT = 3.0
DIAG_DNS_TIMEOUT = 2.0
DIAG_HTTP_TIMEOUT = 5.0
DIAG_RESOLVE_TIMEOUT = 3.0
DIAG_HTTP_PATH = "/generate_204"
DIAG_DNS_PORT = 53
DIAG_HTTP_PORT = 80
DIAG_HTTP_USER_AGENT = "HomeAssistant-OpenWrt-Diagnostics/1"
DIAG_HTTP_MAX_STATUS_LINE = 512
DIAG_DNS_MAX_ANSWER = 4096
# Approximate packets per probe (no loss, no retry), for the load report.
DIAG_PACKETS_PER_PROBE: dict[str, int] = {"tcp": 7, "dns": 2, "http": 11, "icmp": 0}

# Reasons of a SKIPPED / FAILED / ERROR result (``evidence["reason"]``).
DIAG_REASON_ICMP_NOT_ON_HA = "icmp_not_available_on_ha"
DIAG_REASON_NO_QUERY_NAME = "no_query_name"
DIAG_REASON_QUERY_NOT_ALLOWED = "query_not_allowed"
DIAG_REASON_BAD_ANSWER = "bad_answer"
DIAG_REASON_BAD_RESPONSE = "bad_response"
DIAG_REASON_REDIRECT = "redirect_not_followed"
DIAG_REASON_UNEXPECTED_STATUS = "unexpected_status"
DIAG_REASON_INTERNAL = "internal_error"

_DIAG_PATH_RE = re.compile(r"/[A-Za-z0-9._~/-]{0,63}")
_DIAG_STATUS_RE = re.compile(rb"HTTP/1\.[01] ([0-9]{3})(?: [^\r\n]*)?\r?\n?")
_DNS_QTYPES = {"A": 1, "AAAA": 28}
_DNS_RCODES = {
    0: ProbeOutcome.OK,
    2: ProbeOutcome.SERVFAIL,
    3: ProbeOutcome.NXDOMAIN,
    5: ProbeOutcome.REFUSED,
}


# --- poll facts (pure) ------------------------------------------------------------


def _diag_ip(value: Any) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    if not isinstance(value, str) or "%" in value:
        return None
    try:
        return ipaddress.ip_address(value)
    except ValueError:
        return None


def _diag_is_loopback_iface(iface: dict[str, Any]) -> bool:
    device = iface.get("l3_device") or iface.get("device")
    return iface.get("interface") == "loopback" or device == "lo"


def _diag_default_routes(iface: dict[str, Any]) -> Iterator[tuple[int, Any]]:
    """``(ip version, next hop)`` of each default route on the top level."""
    routes = iface.get("route")
    if not isinstance(routes, list):
        return
    for route in routes:
        if not isinstance(route, dict) or str(route.get("mask")) != "0":
            continue
        target = route.get("target")
        if target == "0.0.0.0":
            yield 4, route.get("nexthop")
        elif target == "::":
            yield 6, route.get("nexthop")


def _diag_gateway(nexthop: Any, version: int) -> dict[str, str] | None:
    addr = _diag_ip(nexthop)
    if addr is None or addr.version != version or addr.is_unspecified:
        return None  # point-to-point link (pppoe) or no next hop
    return {"address": str(addr)}


def diag_interface_facts(interfaces: Any, wan_iface: Any = None) -> dict[str, Any]:
    """Diagnosis facts from ``network.interface dump`` (pure, never raises).

    Reads the top level of each interface only (``inactive`` is ignored: it
    lists what netifd would configure, not what is active). Kept next to the
    WAN status as ``wan_status["diag_facts"]``; absent means unknown (SSH
    fallback, dump failed). Addresses sit under ``"address"`` keys so the
    diagnostics redaction removes them.

    Returns:
        {
            "version": 1,
            "interfaces": int,          # without loopback
            "interfaces_up": int,
            "ipv4_default_route": bool,
            "ipv6_default_route": bool,
            "ipv4_gateway": {"address": str} | None,   # next hop
            "ipv6_gateway": {"address": str} | None,
            "dns_servers": [{"address": str}, ...],    # up interfaces, <= 8
            "ipv6_global_address": bool,
        }
    """
    items = (
        [i for i in interfaces if isinstance(i, dict)]
        if isinstance(interfaces, list)
        else []
    )
    items = [i for i in items if not _diag_is_loopback_iface(i)]
    up = [i for i in items if i.get("up") is True]
    # the WAN interface first: its default route and resolvers count first
    ordered = sorted(up, key=lambda i: i is not wan_iface)
    has_route = {4: False, 6: False}
    gateway: dict[int, dict[str, str] | None] = {4: None, 6: None}
    servers: list[dict[str, str]] = []
    seen: set[str] = set()
    global_v6 = False
    for iface in ordered:
        for version, nexthop in _diag_default_routes(iface):
            has_route[version] = True
            if gateway[version] is None:
                gateway[version] = _diag_gateway(nexthop, version)
        dns = iface.get("dns-server")
        for raw in dns if isinstance(dns, list) else ():
            addr = _diag_ip(raw)
            if addr is None or str(addr) in seen:
                continue
            if len(servers) < DIAG_MAX_DNS_SERVERS:
                seen.add(str(addr))
                servers.append({"address": str(addr)})
        v6 = iface.get("ipv6-address")
        for entry in v6 if isinstance(v6, list) else ():
            addr = _diag_ip(entry.get("address") if isinstance(entry, dict) else None)
            if addr is not None and addr.version == 6 and addr.is_global:
                global_v6 = True
    return {
        "version": DIAG_FACTS_VERSION,
        "interfaces": len(items),
        "interfaces_up": len(up),
        "ipv4_default_route": has_route[4],
        "ipv6_default_route": has_route[6],
        "ipv4_gateway": gateway[4],
        "ipv6_gateway": gateway[6],
        "dns_servers": servers,
        "ipv6_global_address": global_v6,
    }


def _diag_add_facts(status: dict[str, Any], interfaces: Any, wan_iface: Any) -> None:
    """Add ``status["diag_facts"]`` (new key only; never fails the poll).

    Called by ``get_wan_status`` after every existing field is set; no
    existing key is read or changed. Left out when the facts cannot be
    derived (absent = unknown).
    """
    try:
        facts = diag_interface_facts(interfaces, wan_iface)
        # part 2: LAN interfaces that should be up and are not (new key)
        facts["down_interfaces"] = diag_down_interfaces(interfaces, wan_iface)
        status["diag_facts"] = facts
    except Exception as err:  # noqa: BLE001 - diagnosis facts are optional
        _LOGGER.debug("Diagnosis facts not derived (%s)", type(err).__name__)


# Protocols of uplinks and tunnels: their state is the WAN stage's business
# (or none of ours), never a LAN interface down.
_DIAG_UPLINK_PROTOS = frozenset(
    {
        "dhcp",
        "dhcpv6",
        "pppoe",
        "pppoa",
        "ppp",
        "3g",
        "qmi",
        "ncm",
        "mbim",
        "modemmanager",
        "6in4",
        "6to4",
        "6rd",
        "dslite",
        "map",
        "wireguard",
        "openvpn",
        "l2tp",
        "pptp",
        "vti",
        "gre",
        "gretap",
        "vxlan",
        "xfrm",
    }
)
DIAG_MAX_DOWN_INTERFACES = 16
_DIAG_IFNAME_RE = re.compile(r"[A-Za-z0-9_.-]{1,32}")


def diag_down_interfaces(
    interfaces: Any, wan_iface: Any = None
) -> list[dict[str, Any]]:
    """LAN interfaces that netifd should bring up but are down (pure).

    Counted: not loopback, not the WAN interface, no uplink or tunnel
    protocol, ``autostart`` not False and ``up`` not True. ``vlan`` marks an
    interface on a VLAN device (``eth0.20``, ``br-lan.20``) or named like
    one. Names only (logical interface names, no address), at most 16.
    """
    items = (
        [i for i in interfaces if isinstance(i, dict)]
        if isinstance(interfaces, list)
        else []
    )
    out: list[dict[str, Any]] = []
    for iface in items:
        name = iface.get("interface")
        if (
            iface is wan_iface
            or _diag_is_loopback_iface(iface)
            or not isinstance(name, str)
            or not _DIAG_IFNAME_RE.fullmatch(name)
            or name.startswith("wan")
            or iface.get("up") is True
            or iface.get("autostart") is False
            or str(iface.get("proto") or "").lower() in _DIAG_UPLINK_PROTOS
        ):
            continue
        device = iface.get("l3_device") or iface.get("device") or ""
        vlan = (isinstance(device, str) and "." in device) or "vlan" in name.lower()
        out.append({"name": name, "vlan": bool(vlan)})
        if len(out) >= DIAG_MAX_DOWN_INTERFACES:
            break
    return out


# --- transport ----------------------------------------------------------------------


async def _diag_getaddrinfo(host: str, port: int) -> list[Any]:
    loop = asyncio.get_running_loop()
    return await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)


class _DiagDatagram(asyncio.DatagramProtocol):
    """One answer on a connected UDP socket (the kernel drops other senders)."""

    def __init__(self, future: asyncio.Future[bytes]) -> None:
        self._future = future

    def datagram_received(self, data: bytes, addr: Any) -> None:
        if not self._future.done():
            self._future.set_result(data)

    def error_received(self, exc: Exception) -> None:
        if not self._future.done():
            self._future.set_exception(exc)


async def _diag_exchange_datagram(
    host: str, port: int, payload: bytes, timeout: float
) -> bytes:
    """Send one datagram, wait for one answer (no retry)."""
    loop = asyncio.get_running_loop()
    future: asyncio.Future[bytes] = loop.create_future()
    transport, _ = await loop.create_datagram_endpoint(
        lambda: _DiagDatagram(future), remote_addr=(host, port)
    )
    try:
        transport.sendto(payload)
        return await asyncio.wait_for(future, timeout)
    finally:
        transport.close()


@_diag_dataclass(frozen=True)
class DiagTransport:
    """Socket primitives of the probes; tests replace them (loopback)."""

    open_connection: Callable[..., Awaitable[Any]] = _diag_field(
        default=asyncio.open_connection
    )
    exchange_datagram: Callable[[str, int, bytes, float], Awaitable[bytes]] = (
        _diag_field(default=_diag_exchange_datagram)
    )
    getaddrinfo: Callable[[str, int], Awaitable[list[Any]]] = _diag_field(
        default=_diag_getaddrinfo
    )
    monotonic: Callable[[], float] = _diag_field(default=time.monotonic)
    wall: Callable[[], float] = _diag_field(default=time.time)


DIAG_DEFAULT_TRANSPORT = DiagTransport()


# --- resolution ---------------------------------------------------------------------


async def async_diag_resolve(
    registry: TargetRegistry,
    target_id: str,
    *,
    resolver_scope: TargetScope = TargetScope.EXTERNAL,
    transport: DiagTransport = DIAG_DEFAULT_TRANSPORT,
    timeout: float = DIAG_RESOLVE_TIMEOUT,
) -> PinnedTarget | Refusal:
    """Target id -> usable ``PinnedTarget`` or the refusal (never raises).

    An IP literal is pinned by the registry without any packet. A hostname
    is resolved with Home Assistant's system resolver, whose scope the
    caller states (``resolver_scope``; external unless an admin declared it
    internal): ``may_query`` must allow asking it, and ``check_resolved``
    must accept every address before one is pinned. A failed resolution is
    ``Refusal.RESOLVED_EMPTY``.
    """
    resolved = registry.resolve(target_id)
    if not isinstance(resolved, PendingTarget):
        return resolved
    if not registry.may_query(resolved.name, resolver_scope):
        return Refusal.INTERNAL_NAME
    try:
        infos = await asyncio.wait_for(
            transport.getaddrinfo(resolved.name, 0), timeout=timeout
        )
    except asyncio.CancelledError:
        raise
    except Exception as err:  # noqa: BLE001 - gaierror, timeout, ...
        _LOGGER.debug(
            "Diagnosis target %s did not resolve (%s)",
            resolved.target_id,
            type(err).__name__,
        )
        return Refusal.RESOLVED_EMPTY
    addresses: list[str] = []
    for info in infos or ():
        try:
            address = str(info[4][0])
        except (IndexError, TypeError, KeyError):
            return Refusal.RESOLVED_INVALID
        if address not in addresses:
            addresses.append(address)
    return registry.check_resolved(resolved, addresses)


# --- probes -------------------------------------------------------------------------


def _diag_family(target: PinnedTarget) -> AddressFamily:
    return AddressFamily.IPV4 if target.address.version == 4 else AddressFamily.IPV6


def _diag_check_target(target: Any, kinds: tuple[TargetKind, ...]) -> PinnedTarget:
    if not isinstance(target, PinnedTarget):
        raise TypeError("diagnosis probes accept a PinnedTarget only")
    if target.kind not in kinds:
        raise ValueError("probe does not fit the target kind")
    return target


def _diag_ms(seconds: float) -> float:
    return round(max(0.0, seconds) * 1000.0, 3)


@_diag_dataclass(frozen=True)
class _DiagRun:
    """What every result of one probe call shares."""

    target: PinnedTarget
    kind: ProbeKind
    stage: Stage
    subject: str | None
    via: frozenset[Stage]
    transport: DiagTransport
    timestamp: float
    started: float

    @classmethod
    def begin(
        cls,
        target: PinnedTarget,
        kind: ProbeKind,
        stage: Stage,
        subject: str | None,
        via: frozenset[Stage],
        transport: DiagTransport,
    ) -> _DiagRun:
        return cls(
            target,
            kind,
            stage,
            subject,
            frozenset(via),
            transport,
            transport.wall(),
            transport.monotonic(),
        )

    def elapsed(self) -> float:
        return self.transport.monotonic() - self.started

    def result(
        self,
        outcome: ProbeOutcome,
        *,
        rtt_s: float | None = None,
        sent: int | None = None,
        received: int | None = None,
        evidence: dict[str, Any] | None = None,
    ) -> ProbeResult:
        return ProbeResult(
            point=MeasurementPoint.ha(),
            target_id=self.target.target_id,
            kind=self.kind,
            stage=self.stage,
            family=_diag_family(self.target),
            outcome=outcome,
            timestamp=self.timestamp,
            duration_ms=_diag_ms(self.elapsed()),
            rtt_ms=None if rtt_s is None else _diag_ms(rtt_s),
            sent=sent,
            received=received,
            via=self.via,
            subject=self.subject,
            evidence=evidence or {},
        )

    def failure(self, err: BaseException, **evidence: Any) -> ProbeResult:
        """Result of a failed connect / exchange."""
        if isinstance(err, TimeoutError):
            outcome, received, reason = ProbeOutcome.TIMEOUT, 0, "timeout"
        elif isinstance(err, ConnectionRefusedError):
            # an RST (or ICMP port unreachable) came back: the host answered
            outcome, received, reason = ProbeOutcome.REFUSED, 1, "connection_refused"
        elif isinstance(err, OSError):
            outcome, received = ProbeOutcome.FAILED, 0
            reason = f"os_error_{err.errno or 0}"
        else:
            outcome, received, reason = ProbeOutcome.ERROR, 0, DIAG_REASON_INTERNAL
        return self.result(
            outcome, sent=1, received=received, evidence={"reason": reason, **evidence}
        )


async def _diag_close(writer: Any) -> None:
    with contextlib.suppress(Exception):
        writer.close()
    with contextlib.suppress(Exception):
        await asyncio.wait_for(writer.wait_closed(), timeout=1.0)


async def async_diag_tcp_probe(
    target: PinnedTarget,
    *,
    stage: Stage,
    subject: str | None = None,
    via: frozenset[Stage] = frozenset(),
    timeout: float = DIAG_TCP_TIMEOUT,
    transport: DiagTransport = DIAG_DEFAULT_TRANSPORT,
) -> ProbeResult:
    """TCP connect to the pinned address and port, then close (~7 packets)."""
    pinned = _diag_check_target(target, (TargetKind.TCP,))
    run = _DiagRun.begin(pinned, ProbeKind.TCP, stage, subject, via, transport)
    try:
        _reader, writer = await asyncio.wait_for(
            transport.open_connection(pinned.host, pinned.port), timeout=timeout
        )
    except asyncio.CancelledError:
        raise
    except Exception as err:  # noqa: BLE001 - every failure is a result
        return run.failure(err)
    rtt = run.elapsed()
    await _diag_close(writer)
    return run.result(ProbeOutcome.OK, rtt_s=rtt, sent=1, received=1)


def diag_dns_query(qname: str, qtype: str, query_id: int) -> bytes:
    """Wire form of one recursive DNS query (RFC 1035), no EDNS."""
    header = struct.pack("!HHHHHH", query_id & 0xFFFF, 0x0100, 1, 0, 0, 0)
    labels = b"".join(
        bytes([len(label)]) + label.encode("ascii") for label in qname.split(".")
    )
    return header + labels + b"\x00" + struct.pack("!HH", _DNS_QTYPES[qtype], 1)


def diag_dns_answer(data: bytes, query_id: int) -> tuple[int, int] | None:
    """``(rcode, answer count)`` of an answer to ``query_id``, else None."""
    if not isinstance(data, bytes | bytearray):
        return None
    if len(data) < 12 or len(data) > DIAG_DNS_MAX_ANSWER:
        return None
    ident, flags, _qd, ancount, _ns, _ar = struct.unpack("!HHHHHH", data[:12])
    if ident != query_id or not flags & 0x8000:  # not our id, or not a response
        return None
    return flags & 0x000F, ancount


async def async_diag_dns_probe(
    target: PinnedTarget,
    *,
    query_name: str | None,
    may_query: Callable[[Any, TargetScope], bool],
    stage: Stage = Stage.DNS,
    qtype: str = "A",
    subject: str | None = None,
    via: frozenset[Stage] = frozenset(),
    timeout: float = DIAG_DNS_TIMEOUT,
    transport: DiagTransport = DIAG_DEFAULT_TRANSPORT,
) -> ProbeResult:
    """One UDP query to the pinned resolver, no retry (2 packets).

    ``may_query`` (``TargetRegistry.may_query``) must allow asking a resolver
    of the target's scope for ``query_name``; otherwise nothing is sent and
    the result is SKIPPED. Answer codes: NOERROR -> OK (also without
    records), NXDOMAIN, SERVFAIL, REFUSED; any other code -> ERROR.
    """
    pinned = _diag_check_target(target, (TargetKind.DNS,))
    run = _DiagRun.begin(pinned, ProbeKind.DNS, stage, subject, via, transport)
    name = normalize_host(query_name) if query_name else None
    if not isinstance(name, str):
        return run.result(
            ProbeOutcome.SKIPPED, evidence={"reason": DIAG_REASON_NO_QUERY_NAME}
        )
    if qtype not in _DNS_QTYPES or not may_query(name, pinned.scope):
        return run.result(
            ProbeOutcome.SKIPPED, evidence={"reason": DIAG_REASON_QUERY_NOT_ALLOWED}
        )
    query_id = secrets.randbits(16)
    payload = diag_dns_query(name, qtype, query_id)
    try:
        data = await asyncio.wait_for(
            transport.exchange_datagram(
                pinned.host, pinned.port or DIAG_DNS_PORT, payload, timeout
            ),
            timeout=timeout,
        )
    except asyncio.CancelledError:
        raise
    except Exception as err:  # noqa: BLE001 - every failure is a result
        return run.failure(err, qtype=qtype)
    rtt = run.elapsed()
    answer = diag_dns_answer(data, query_id)
    if answer is None:
        return run.result(
            ProbeOutcome.ERROR,
            rtt_s=rtt,
            sent=1,
            received=1,
            evidence={"reason": DIAG_REASON_BAD_ANSWER, "qtype": qtype},
        )
    rcode, count = answer
    return run.result(
        _DNS_RCODES.get(rcode, ProbeOutcome.ERROR),
        rtt_s=rtt,
        sent=1,
        received=1,
        evidence={"rcode": rcode, "answers": count, "qtype": qtype},
    )


def diag_http_request(target: PinnedTarget, path: str) -> bytes:
    """GET of a no-content URL: no credentials, no cookies, no body."""
    if not isinstance(path, str) or not _DIAG_PATH_RE.fullmatch(path):
        raise ValueError("invalid no-content path")
    host = target.server_name or (
        f"[{target.host}]" if target.address.version == 6 else target.host
    )
    port = target.port or DIAG_HTTP_PORT
    if port != DIAG_HTTP_PORT:
        host = f"{host}:{port}"
    return (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: {host}\r\n"
        f"User-Agent: {DIAG_HTTP_USER_AGENT}\r\n"
        "Accept: */*\r\n"
        "Connection: close\r\n\r\n"
    ).encode("ascii")


async def _diag_http_status(
    run: _DiagRun, reader: Any, writer: Any, request: bytes, deadline: float
) -> bytes:
    writer.write(request)
    await asyncio.wait_for(writer.drain(), timeout=max(0.0, deadline - run.elapsed()))
    return await asyncio.wait_for(
        reader.readuntil(b"\n"), timeout=max(0.0, deadline - run.elapsed())
    )


async def async_diag_http_probe(
    target: PinnedTarget,
    *,
    stage: Stage,
    path: str = DIAG_HTTP_PATH,
    subject: str | None = None,
    via: frozenset[Stage] = frozenset(),
    timeout: float = DIAG_HTTP_TIMEOUT,
    transport: DiagTransport = DIAG_DEFAULT_TRANSPORT,
) -> ProbeResult:
    """Plain-HTTP GET of a no-content URL on the pinned address (~11 packets).

    204 -> OK. Anything else is FAILED with the status code as evidence; a
    redirect is never followed. Only the status line is read.
    """
    pinned = _diag_check_target(target, (TargetKind.HTTP,))
    request = diag_http_request(pinned, path)
    run = _DiagRun.begin(pinned, ProbeKind.HTTP, stage, subject, via, transport)
    try:
        reader, writer = await asyncio.wait_for(
            transport.open_connection(pinned.host, pinned.port or DIAG_HTTP_PORT),
            timeout=timeout,
        )
    except asyncio.CancelledError:
        raise
    except Exception as err:  # noqa: BLE001 - every failure is a result
        return run.failure(err)
    rtt = run.elapsed()
    try:
        line = await _diag_http_status(run, reader, writer, request, timeout)
    except asyncio.CancelledError:
        await _diag_close(writer)
        raise
    except (asyncio.IncompleteReadError, asyncio.LimitOverrunError):
        await _diag_close(writer)
        return run.result(
            ProbeOutcome.FAILED,
            rtt_s=rtt,
            sent=1,
            received=0,
            evidence={"reason": DIAG_REASON_BAD_RESPONSE},
        )
    except Exception as err:  # noqa: BLE001 - every failure is a result
        await _diag_close(writer)
        return run.failure(err)
    await _diag_close(writer)
    match = _DIAG_STATUS_RE.fullmatch(bytes(line[:DIAG_HTTP_MAX_STATUS_LINE]))
    if match is None:
        return run.result(
            ProbeOutcome.FAILED,
            rtt_s=rtt,
            sent=1,
            received=1,
            evidence={"reason": DIAG_REASON_BAD_RESPONSE},
        )
    status = int(match.group(1))
    if status == 204:
        return run.result(
            ProbeOutcome.OK, rtt_s=rtt, sent=1, received=1, evidence={"status": status}
        )
    reason = (
        DIAG_REASON_REDIRECT if 300 <= status < 400 else DIAG_REASON_UNEXPECTED_STATUS
    )
    return run.result(
        ProbeOutcome.FAILED,
        rtt_s=rtt,
        sent=1,
        received=1,
        evidence={"status": status, "reason": reason},
    )


_DIAG_PROBE_KIND = {
    TargetKind.ICMP: ProbeKind.ICMP,
    TargetKind.DNS: ProbeKind.DNS,
    TargetKind.TCP: ProbeKind.TCP,
    TargetKind.HTTP: ProbeKind.HTTP,
}


def diag_skipped_probe(
    target: PinnedTarget,
    *,
    stage: Stage,
    reason: str,
    subject: str | None = None,
    transport: DiagTransport = DIAG_DEFAULT_TRANSPORT,
) -> ProbeResult:
    """SKIPPED result without any packet (ICMP on HA, a refusal, ...)."""
    pinned = _diag_check_target(target, tuple(TargetKind))
    run = _DiagRun.begin(
        pinned, _DIAG_PROBE_KIND[pinned.kind], stage, subject, frozenset(), transport
    )
    return run.result(ProbeOutcome.SKIPPED, evidence={"reason": reason})


async def async_diag_probe(
    target: PinnedTarget,
    *,
    stage: Stage,
    may_query: Callable[[Any, TargetScope], bool],
    query_name: str | None = None,
    http_path: str = DIAG_HTTP_PATH,
    subject: str | None = None,
    via: frozenset[Stage] = frozenset(),
    transport: DiagTransport = DIAG_DEFAULT_TRANSPORT,
) -> ProbeResult:
    """The probe that fits the target kind (ICMP: SKIPPED, no packet)."""
    pinned = _diag_check_target(target, tuple(TargetKind))
    if pinned.kind is TargetKind.TCP:
        return await async_diag_tcp_probe(
            pinned, stage=stage, subject=subject, via=via, transport=transport
        )
    if pinned.kind is TargetKind.DNS:
        return await async_diag_dns_probe(
            pinned,
            query_name=query_name,
            may_query=may_query,
            stage=stage,
            subject=subject,
            via=via,
            transport=transport,
        )
    if pinned.kind is TargetKind.HTTP:
        return await async_diag_http_probe(
            pinned,
            stage=stage,
            path=http_path,
            subject=subject,
            via=via,
            transport=transport,
        )
    return diag_skipped_probe(
        pinned,
        stage=stage,
        reason=DIAG_REASON_ICMP_NOT_ON_HA,
        subject=subject,
        transport=transport,
    )


# --- ping from the router (setting ``router_tests``, default off) -------------------
# One fixed command over rpcd's ``file exec``: ``/bin/ping -c 3 -W 1 <next
# hop>``. No shell, no free input (one validated IPv4 address of the router's
# own default route), nothing written. rpcd runs it in the background, other
# ubus calls go on meanwhile. Rights: LuCI's own group
# ``luci-mod-network-diagnostics`` already allows ``/bin/ping`` for a root
# login; without it the router refuses and the test reports ``no_permission``.

DIAG_PING_COMMAND = "/bin/ping"
DIAG_PING_COUNT = 3
DIAG_PING_WAIT_S = 1
DIAG_PING_REASON_PERMISSION = "no_permission"
DIAG_PING_REASON_NO_TOOL = "no_tool"
DIAG_PING_REASON_UNREACHABLE = "router_unreachable"
DIAG_PING_REASON_LOCAL = "local_error"
DIAG_PING_REASON_ADDRESS = "invalid_address"

_DIAG_PING_REPLY_RE = re.compile(
    r"^\d+ bytes from [^\n]*?seq=(\d+)[^\n]*?time[=<]([0-9.]+) ?ms", re.MULTILINE
)
_DIAG_PING_TOTAL_RE = re.compile(r"^(\d+) packets transmitted, (\d+) ", re.MULTILINE)


@_diag_dataclass(frozen=True)
class DiagRouterPing:
    """One ping run on a router: ``reason`` None means it was measured."""

    sent: int = 0
    rtts_ms: tuple[float, ...] = ()
    reason: str | None = None


def diag_ping_address(value: Any) -> str | None:
    """A next hop that may be pinged: a plain IPv4 unicast address."""
    addr = _diag_ip(value)
    if (
        addr is None
        or addr.version != 4
        or addr.is_unspecified
        or addr.is_loopback
        or addr.is_multicast
        or addr.is_reserved
    ):
        return None
    return str(addr)


def parse_router_ping(stdout: Any) -> DiagRouterPing:
    """Replies and packets sent of BusyBox or iputils ping (pure).

    Without the statistics line nothing went out (no route, no socket): a
    local error, never packet loss. A duplicate reply counts once.
    """
    text = stdout if isinstance(stdout, str) else ""
    total = _DIAG_PING_TOTAL_RE.search(text)
    if total is None or not 0 < int(total.group(1)) <= DIAG_PING_COUNT:
        return DiagRouterPing(reason=DIAG_PING_REASON_LOCAL)
    replies: dict[int, float] = {}
    for seq, time_ms in _DIAG_PING_REPLY_RE.findall(text):
        try:
            replies.setdefault(int(seq), float(time_ms))
        except ValueError:
            continue
    sent = int(total.group(1))
    if min(sent, int(total.group(2))) > len(replies):
        # answered packets without a readable time: do not call them lost
        return DiagRouterPing(reason=DIAG_PING_REASON_LOCAL)
    return DiagRouterPing(sent=sent, rtts_ms=tuple(replies.values())[:sent])


async def async_diag_router_ping(api: OpenWrtAPI, next_hop: Any) -> DiagRouterPing:
    """Let the router ping its next hop once (three packets); never raises."""
    address = diag_ping_address(next_hop)
    if address is None:
        return DiagRouterPing(reason=DIAG_PING_REASON_ADDRESS)
    params = ["-c", str(DIAG_PING_COUNT), "-W", str(DIAG_PING_WAIT_S), address]
    try:
        result = await api._call(
            "file", "exec", {"command": DIAG_PING_COMMAND, "params": params}
        )
    except OpenWrtMethodNotFoundError as err:
        return DiagRouterPing(
            reason=DIAG_PING_REASON_PERMISSION
            if _is_permission_denied(err)
            else DIAG_PING_REASON_NO_TOOL
        )
    except (
        OpenWrtAuthError,
        OpenWrtTimeoutError,
        OpenWrtConnectionError,
        OpenWrtResponseError,
    ) as err:
        _LOGGER.debug("Ping from the router failed (%s)", type(err).__name__)
        return DiagRouterPing(reason=DIAG_PING_REASON_UNREACHABLE)
    return parse_router_ping(result.get("stdout") if isinstance(result, dict) else None)


# --- "Mein Internet geht nicht" (internet_help.py) ----------------------------------
# Only when somebody presses the button. Two well-known resolvers answer on
# TCP port 53; one of them is what every poll asks anyway. Two, because the
# silence of a single one says nothing about the internet.

HELP_INTERNET_HOSTS = ("8.8.8.8", "1.1.1.1")
HELP_DNS_ZONE = "example.com"  # reserved for such uses (RFC 2606)


async def async_help_reaches(
    host: str,
    port: int,
    *,
    refused_counts: bool = True,
    transport: DiagTransport = DIAG_DEFAULT_TRANSPORT,
) -> float | None:
    """Milliseconds until ``host`` answered a TCP connect, None without an answer.

    A device of the home network that refuses is there. For a host in the
    internet ``refused_counts`` must be off: a firewall on the way (OpenWrt
    rejects with a TCP reset) answers in its name.
    """
    started = transport.monotonic()
    writer = None
    try:
        _reader, writer = await asyncio.wait_for(
            transport.open_connection(host, port), timeout=DIAG_TCP_TIMEOUT
        )
    except ConnectionRefusedError:
        if not refused_counts:
            return None
    except (TimeoutError, OSError):
        return None
    elapsed = round((transport.monotonic() - started) * 1000, 1)
    if writer is not None:
        await _diag_close(writer)
    return elapsed


async def async_help_internet(
    *, transport: DiagTransport = DIAG_DEFAULT_TRANSPORT
) -> float | None:
    """Best answer time from the internet to Home Assistant, None without any."""
    for _attempt in range(2):  # one lost packet is no outage
        times = await asyncio.gather(
            *(
                async_help_reaches(host, 53, refused_counts=False, transport=transport)
                for host in HELP_INTERNET_HOSTS
            )
        )
        answered = [ms for ms in times if ms is not None]
        if answered:
            return min(answered)
    return None


async def async_help_router_internet(api: OpenWrtAPI) -> bool | None:
    """Does the router itself reach the internet? None: it could not test."""
    tested = False
    for host in HELP_INTERNET_HOSTS:
        result = await async_diag_router_ping(api, host)
        if result.rtts_ms:
            return True
        tested |= result.reason is None
    return False if tested else None


async def _help_dns_rcode(host: str, name: str, transport: DiagTransport) -> int | None:
    """Answer code of the resolver on ``host``, None without a usable answer."""
    for _attempt in range(2):
        query_id = secrets.randbits(16)
        try:
            data = await asyncio.wait_for(
                transport.exchange_datagram(
                    host,
                    DIAG_DNS_PORT,
                    diag_dns_query(name, "A", query_id),
                    DIAG_DNS_TIMEOUT,
                ),
                timeout=DIAG_DNS_TIMEOUT,
            )
        except (TimeoutError, OSError):
            continue
        if (answer := diag_dns_answer(data, query_id)) is not None:
            return answer[0]
    return None


async def async_help_dns(
    host: str, *, transport: DiagTransport = DIAG_DEFAULT_TRANSPORT
) -> bool | None:
    """Can the router look up internet names? None: it is no resolver for us.

    ``localhost`` is answered by the router alone, so it tells "no resolver
    here" from "resolver without an answer from outside". The random name is
    in no cache; "does not exist" is a good answer to it.
    """
    if await _help_dns_rcode(host, "localhost", transport) is None:
        return None
    name = f"{secrets.token_hex(6)}.{HELP_DNS_ZONE}"
    return await _help_dns_rcode(host, name, transport) in (0, 3)


# --- automatic checks of the network diagnosis (diag_auto.py) -----------------------
# From Home Assistant only. IPv4 asks what every poll asks anyway, the second
# host only after silence of the first.

DIAG_AUTO_HOSTS = {
    4: HELP_INTERNET_HOSTS,
    6: ("2001:4860:4860::8888", "2606:4700:4700::1111"),
}


def diag_has_ipv6() -> bool:
    """Has Home Assistant a public IPv6 address with a way out? Sends nothing."""
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as sock:
            sock.connect((DIAG_AUTO_HOSTS[6][0], DIAG_DNS_PORT))
            own = _diag_ip(sock.getsockname()[0])
    except OSError:
        return False
    return own is not None and own.is_global


async def async_diag_auto_internet(
    version: int, *, transport: DiagTransport = DIAG_DEFAULT_TRANSPORT
) -> float | None:
    """Answer time of the internet, None after silence of both hosts."""
    for host in DIAG_AUTO_HOSTS[version]:
        elapsed = await async_help_reaches(
            host, DIAG_DNS_PORT, refused_counts=False, transport=transport
        )
        if elapsed is not None:
            return elapsed
    return None


async def async_diag_auto_dns(
    host: str, *, transport: DiagTransport = DIAG_DEFAULT_TRANSPORT
) -> tuple[str, float | None] | None:
    """``(outcome, ms)`` of a name nobody has cached; None: no resolver there."""
    if await _help_dns_rcode(host, "localhost", transport) is None:
        return None
    started = transport.monotonic()
    name = f"{secrets.token_hex(6)}.{HELP_DNS_ZONE}"
    rcode = await _help_dns_rcode(host, name, transport)
    elapsed = _diag_ms(transport.monotonic() - started)
    if rcode in (0, 3):  # "does not exist" is a good answer to it
        # a repeated question is no answer time
        return "ok", elapsed if elapsed < DIAG_DNS_TIMEOUT * 1000 else None
    return {None: "timeout", 2: "servfail"}.get(rcode, "refused"), None


async def async_diag_auto_lookup(
    *, transport: DiagTransport = DIAG_DEFAULT_TRANSPORT
) -> tuple[str, float | None]:
    """``(outcome, ms)`` of a name asked of Home Assistant's own resolver."""
    started = transport.monotonic()
    try:
        found = await asyncio.wait_for(
            transport.getaddrinfo(HELP_DNS_ZONE, 0), timeout=DIAG_RESOLVE_TIMEOUT
        )
    except (TimeoutError, OSError):
        return "failed", None
    if not found:
        return "failed", None
    return "ok", _diag_ms(transport.monotonic() - started)


# --- end Network Diagnostics


# --- WiFi RF Intelligence (1.48.0) ---
# The extra RF reads. Each is switched on separately in the options (all off
# by default) and scheduled by rf_collector.RfCollector: every N polls, a
# floor per radio, one fetch per kind and router at a time, a time limit per
# round. Read-only and bounded; there is no scan here and no other kind can
# be asked for. Module functions on purpose: nothing in OpenWrtAPI changes.

RF_KIND_GET_STATUS = "get_status"  # hostapd.<if> get_status (one AP if per radio)
RF_KIND_ASSOCLIST = "assoclist"  # iwinfo assoclist (per AP interface)
RF_KIND_FREQLIST = "freqlist"  # iwinfo freqlist (setup / after a change)
RF_KIND_TXPOWERLIST = "txpowerlist"  # iwinfo txpowerlist (setup / after a change)
RF_KIND_SURVEY = "survey"  # iwinfo survey (later stage, capability gated)
RF_KINDS = (
    RF_KIND_GET_STATUS,
    RF_KIND_ASSOCLIST,
    RF_KIND_FREQLIST,
    RF_KIND_TXPOWERLIST,
    RF_KIND_SURVEY,
)
# Kernel interface names as iwinfo/hostapd use them (phy0-ap0, wlan1, ...).
_RF_DEVICE_RE = re.compile(r"^[A-Za-z0-9._-]{1,32}$")
# List answers are cut here (a radio lists < 100 channels, an AP seldom has
# more clients); the cut is reported in ``_truncated``, never silent.
RF_MAX_LIST_ENTRIES = 256

RF_REASON_PERMISSION = "permission_denied"
RF_REASON_NOT_FOUND = "method_not_found"
RF_REASON_INVALID_ARGUMENT = "invalid_argument"
RF_REASON_TIMEOUT = "timeout"
RF_REASON_UNREACHABLE = "unreachable"
RF_REASON_AUTH = "auth_failed"
RF_REASON_RESPONSE = "response_error"
RF_REASON_INVALID_DEVICE = "invalid_device"


class RfReadError(Exception):
    """An RF read failed; ``unsupported`` says a retry will not help.

    ``reason`` is one of the ``RF_REASON_*`` codes, never router text.
    Method not found, permission denied and invalid argument are answers of
    the router about the read itself (unsupported: no retry storm); timeouts
    and transport errors are transient (unreachable, retried with backoff).
    """

    def __init__(self, reason: str, *, unsupported: bool) -> None:
        """Error with a reason code."""
        super().__init__(reason)
        self.reason = reason
        self.unsupported = unsupported


def rf_read_error(err: BaseException) -> RfReadError:
    """Classify an error of ``OpenWrtAPI._call`` for the capability state."""
    text = str(err).lower()
    if isinstance(err, OpenWrtMethodNotFoundError):
        if "acl" in text or "access denied" in text or "not permitted" in text:
            return RfReadError(RF_REASON_PERMISSION, unsupported=True)
        return RfReadError(RF_REASON_NOT_FOUND, unsupported=True)
    if isinstance(err, OpenWrtAuthError):
        return RfReadError(RF_REASON_AUTH, unsupported=False)
    if isinstance(err, OpenWrtTimeoutError):
        return RfReadError(RF_REASON_TIMEOUT, unsupported=False)
    if isinstance(err, OpenWrtConnectionError):
        return RfReadError(RF_REASON_UNREACHABLE, unsupported=False)
    if isinstance(err, OpenWrtResponseError) and text.startswith("ubus error 2 "):
        # UBUS_STATUS_INVALID_ARGUMENT: the driver/rpcd cannot do it here.
        return RfReadError(RF_REASON_INVALID_ARGUMENT, unsupported=True)
    return RfReadError(RF_REASON_RESPONSE, unsupported=False)


def _rf_bounded(result: Any) -> dict[str, Any]:
    """The answer as a dict with list results cut to RF_MAX_LIST_ENTRIES."""
    if not isinstance(result, dict):
        return {}
    entries = result.get("results")
    if isinstance(entries, list) and len(entries) > RF_MAX_LIST_ENTRIES:
        return {
            **result,
            "results": entries[:RF_MAX_LIST_ENTRIES],
            "_truncated": len(entries) - RF_MAX_LIST_ENTRIES,
        }
    return dict(result)


async def async_rf_read(api: OpenWrtAPI, kind: str, device: str) -> dict[str, Any]:
    """One RF read of ``kind`` for one kernel interface ``device``.

    Network calls: exactly one ubus call (plus the re-login ``_call`` makes
    on a first ACL denial). Raises :class:`RfReadError` for every failure
    and ValueError for a kind that is not an RF read (there is no scan).
    """
    if kind not in RF_KINDS:
        raise ValueError(f"not an RF read: {kind!r}")
    if not isinstance(device, str) or not _RF_DEVICE_RE.match(device):
        raise RfReadError(RF_REASON_INVALID_DEVICE, unsupported=True)
    if kind == RF_KIND_GET_STATUS:
        obj, method, params = f"hostapd.{device}", "get_status", {}
    else:
        obj, method, params = UBUS_IWINFO_OBJECT, kind, {"device": device}
    try:
        result = await api._call(obj, method, params)
    except (
        OpenWrtMethodNotFoundError,
        OpenWrtAuthError,
        OpenWrtTimeoutError,
        OpenWrtConnectionError,
        OpenWrtResponseError,
    ) as err:
        raise rf_read_error(err) from None
    return _rf_bounded(result)


async def async_rf_get_status(api: OpenWrtAPI, device: str) -> dict[str, Any]:
    """``hostapd.<device> get_status`` (airtime counters, channel, DFS)."""
    return await async_rf_read(api, RF_KIND_GET_STATUS, device)


async def async_rf_assoclist(api: OpenWrtAPI, device: str) -> dict[str, Any]:
    """``iwinfo assoclist`` of one AP interface (retries, failed, times)."""
    return await async_rf_read(api, RF_KIND_ASSOCLIST, device)


async def async_rf_freqlist(api: OpenWrtAPI, device: str) -> dict[str, Any]:
    """``iwinfo freqlist`` of one radio (allowed channels, flags)."""
    return await async_rf_read(api, RF_KIND_FREQLIST, device)


async def async_rf_txpowerlist(api: OpenWrtAPI, device: str) -> dict[str, Any]:
    """``iwinfo txpowerlist`` of one radio (power steps)."""
    return await async_rf_read(api, RF_KIND_TXPOWERLIST, device)


async def async_rf_survey(api: OpenWrtAPI, device: str) -> dict[str, Any]:
    """``iwinfo survey`` of one radio (later stage, capability gated)."""
    return await async_rf_read(api, RF_KIND_SURVEY, device)


async def async_rf_scan(api: OpenWrtAPI, device: str) -> list[Any]:
    """``iwinfo scan`` of one AP interface: the networks it hears (1.62.0).

    Not a plain read: the radio may leave its channel for a moment. Only
    :mod:`wifi_scan` calls this, on an administrator's request, never for a
    radio that carries an uplink and never from the poll (it is not one of
    :data:`RF_KINDS`). Exactly one ubus call; the list is cut to
    :data:`RF_MAX_LIST_ENTRIES`. Raises :class:`RfReadError`.
    """
    if not isinstance(device, str) or not _RF_DEVICE_RE.match(device):
        raise RfReadError(RF_REASON_INVALID_DEVICE, unsupported=True)
    try:
        result = await api._call(
            UBUS_IWINFO_OBJECT, UBUS_IWINFO_SCAN, {"device": device}
        )
    except (
        OpenWrtMethodNotFoundError,
        OpenWrtAuthError,
        OpenWrtTimeoutError,
        OpenWrtConnectionError,
        OpenWrtResponseError,
    ) as err:
        raise rf_read_error(err) from None
    entries = _rf_bounded(result).get("results")
    return entries if isinstance(entries, list) else []


# Channels the automatic channel choice may ever set: allowed in every
# regulatory domain, never a radar (DFS) channel.
TUNE_CHANNELS: Final = frozenset({1, 6, 11, 36, 40, 44, 48})
# Channel widths the automatic may write: 160 to 80 MHz, and back as its way
# back. The standard part (HE, VHT, EHT) always stays what it is.
TUNE_HTMODES: Final = frozenset({"VHT80", "VHT160", "HE80", "HE160", "EHT80", "EHT160"})
_TUNE_SECTION_RE: Final = re.compile(r"^[A-Za-z0-9_]{1,32}$")
_TUNE_OPTIONS: Final = frozenset({"channel", "htmode"})
_TUNE_VALUE_RE: Final = re.compile(r"^[A-Za-z0-9]{1,8}$")
_TUNE_ERRORS: Final = (
    OpenWrtMethodNotFoundError,
    OpenWrtAuthError,
    OpenWrtTimeoutError,
    OpenWrtConnectionError,
    OpenWrtResponseError,
)


async def async_read_radio_sections(api: OpenWrtAPI) -> list[dict[str, str]] | None:
    """The ``wifi-device`` sections of the wireless config (1.68.0), read only.

    One ``uci get``. Each entry: ``section``, ``band`` (``2g``/``5g``/``6g``
    or ""), ``channel`` (as configured, also ``auto``), ``htmode`` (standard
    and width as configured, e.g. ``HE160``), ``disabled`` and
    ``link`` ("1": the radio has an interface that is not a plain access
    point, so it may carry a link between routers). Nothing else of the
    config (no SSID, no key) leaves this function.
    None when the router does not answer or does not give the config.
    """
    try:
        values = await api.get_uci_wireless()
    except _TUNE_ERRORS:
        return None
    if not isinstance(values, dict):
        return None
    # radios that carry a link between routers: a client (uplink of a
    # repeater), a mesh or a WDS interface, switched on or not
    linked = {
        str(data.get("device") or "")
        for data in values.values()
        if isinstance(data, dict)
        and data.get(".type") == "wifi-iface"
        and (
            str(data.get("mode") or "ap").lower() != "ap" or _uci_bool(data.get("wds"))
        )
    }
    sections: list[dict[str, str]] = []
    for name, data in values.items():
        if not isinstance(data, dict) or data.get(".type") != "wifi-device":
            continue
        band = str(data.get("band") or "")
        if not band:
            hwmode = str(data.get("hwmode") or "")
            band = "5g" if "a" in hwmode else "2g" if hwmode else ""
        sections.append(
            {
                "section": str(name),
                "band": band,
                "channel": str(data.get("channel") or ""),
                "htmode": str(data.get("htmode") or ""),
                "disabled": "1" if _uci_bool(data.get("disabled")) else "0",
                "link": "1" if str(name) in linked else "0",
            }
        )
    return sections


async def async_set_radio_channel(api: OpenWrtAPI, section: str, channel: int) -> bool:
    """Set the channel of one ``wifi-device`` section (1.68.0).

    Only :mod:`wifi_tune_engine` calls this, for a step of the automatic
    channel choice. Typed and narrow: the section name is checked, the
    channel must be one of :data:`TUNE_CHANNELS`, nothing but ``channel`` is
    written. ``uci set`` then ``uci commit``; the commit makes procd apply
    the radio, ``network.reload`` after it is best effort. Where rpcd may
    not commit (the integration's own rights), the same three commands go
    over SSH (1.69.1). False: refused or no answer.
    """
    if isinstance(channel, bool) or channel not in TUNE_CHANNELS:
        return False
    return await _set_radio_value(
        api, section, "channel", str(channel), "set_radio_channel"
    )


async def async_set_radio_htmode(api: OpenWrtAPI, section: str, htmode: str) -> bool:
    """Set the channel width of one ``wifi-device`` section (1.69.0).

    Only :mod:`wifi_tune_engine` calls this, for a step from 160 to 80 MHz
    or its way back. ``htmode`` must be one of :data:`TUNE_HTMODES`; nothing
    but ``htmode`` is written. Otherwise as :func:`async_set_radio_channel`.
    """
    if not isinstance(htmode, str) or htmode not in TUNE_HTMODES:
        return False
    return await _set_radio_value(api, section, "htmode", htmode, "set_radio_htmode")


async def _set_radio_value(
    api: OpenWrtAPI, section: str, option: str, value: str, action: str
) -> bool:
    """One value of one radio: over rpcd, or over SSH where rpcd may not save.

    The integration's own rpcd rights allow ``uci set`` but not ``uci
    commit`` (the Wi-Fi switches use SSH there, too). So the commit right is
    asked first, with nothing staged: a refused commit after a ``uci set``
    would leave the value staged in the rpcd session, where every later
    ``uci get`` returns it although the router never applied it.
    """
    if (
        not isinstance(section, str)
        or not _TUNE_SECTION_RE.match(section)
        or option not in _TUNE_OPTIONS
        or not _TUNE_VALUE_RE.match(value)
    ):
        return False
    api.wifi_actions[action] = time.time()
    try:
        await api._call(UBUS_UCI_OBJECT, UBUS_UCI_COMMIT, {"config": "wireless"})
    except _TUNE_ERRORS as err:
        if not _is_permission_denied(err) and not isinstance(
            err, OpenWrtMethodNotFoundError
        ):
            _LOGGER.warning("%s of %s not set: %s", option, section, type(err).__name__)
            return False
        return await _set_radio_value_ssh(api, section, option, value)
    try:
        await api._call(
            UBUS_UCI_OBJECT,
            UBUS_UCI_SET,
            {
                "config": "wireless",
                "section": section,
                "values": {option: value},
            },
        )
    except _TUNE_ERRORS as err:
        _LOGGER.warning("%s of %s not set: %s", option, section, type(err).__name__)
        return False
    try:
        await api._call(UBUS_UCI_OBJECT, UBUS_UCI_COMMIT, {"config": "wireless"})
    except _TUNE_ERRORS as err:
        _LOGGER.warning("%s of %s not saved: %s", option, section, type(err).__name__)
        await api._revert_staged_wireless()
        return False
    try:
        await api.reload_wifi(applied_by_commit=True)
    except _TUNE_ERRORS:
        _LOGGER.debug("network.reload after the radio change failed (non-fatal)")
    api._invalidate_hostapd_cache()
    return True


async def _set_radio_value_ssh(
    api: OpenWrtAPI, section: str, option: str, value: str
) -> bool:
    """The same change over SSH: set, commit, reload; False when it failed.

    Every part of the command was checked by the caller (section name,
    option out of two, value of letters and digits) and is quoted again.
    """
    target = shlex.quote(f"wireless.{section}.{option}={value}")
    command = f"uci set {target} && uci commit wireless && wifi reload"
    try:
        rc, _out, _err = await api._asyncssh_run(command, timeout=20.0, binary=False)
    except Exception as err:  # noqa: BLE001 - no SSH is a refused write
        _LOGGER.warning(
            "%s of %s not set over SSH: %s", option, section, type(err).__name__
        )
        return False
    if rc != 0:
        _LOGGER.warning("%s of %s not set over SSH (rc=%s)", option, section, rc)
        return False
    api._invalidate_hostapd_cache()
    return True


async def async_wifi_password_command(
    api: OpenWrtAPI, command: str, data: bytes | None = None
) -> str:
    """Run one command of :mod:`wifi_pass_shell` over SSH; its output.

    Only :mod:`wifi_pass_engine` calls this. The password is in ``data``
    (standard input) and nowhere else: not in the command, not in an error
    and not in the log. rpcd is no way here, the integration's rights do
    not allow it to save (see :func:`_set_radio_value`).

    Raises:
        OpenWrtAuthError: the login was refused.
        OpenWrtConnectionError: no answer.
    """
    rc, stdout, stderr = await api._asyncssh_run(command, timeout=25.0, data=data)
    if rc == 255 and stderr == b"Permission denied":
        raise OpenWrtAuthError("SSH login refused")
    if rc < 0:
        raise OpenWrtConnectionError(f"no answer over SSH (rc={rc})")
    api._invalidate_hostapd_cache()
    return stdout if isinstance(stdout, str) else stdout.decode(errors="replace")


async def async_dhcp_command(
    api: OpenWrtAPI, command: str, data: bytes | None = None, *, timeout: float = 25.0
) -> str:
    """Run one command of :mod:`dhcp_shell` over SSH; its output.

    Only :mod:`dhcp_engine` calls this. The new values are in ``data``
    (standard input), never in the command.

    Raises:
        OpenWrtAuthError: the login was refused.
        OpenWrtConnectionError: no answer.
    """
    rc, stdout, stderr = await api._asyncssh_run(command, timeout=timeout, data=data)
    if rc == 255 and stderr == b"Permission denied":
        raise OpenWrtAuthError("SSH login refused")
    if rc < 0:
        raise OpenWrtConnectionError(f"no answer over SSH (rc={rc})")
    return stdout if isinstance(stdout, str) else stdout.decode(errors="replace")


async def async_read_dhcp_over_ubus(api: OpenWrtAPI) -> tuple[dict[str, Any], Any]:
    """``uci get dhcp`` and the interfaces, for a router without SSH.

    Raises the errors of ``_call``. Read only.
    """
    config = await api.get_dhcp_config()
    dump = await api._call(UBUS_NETWORK_OBJECT, UBUS_NETWORK_DUMP, {})
    return config, dump


async def async_firewall_command(
    api: OpenWrtAPI, command: str, data: bytes | None = None
) -> str:
    """Run one command of :mod:`fw_shell` over SSH; its output.

    Only :mod:`fw_engine` calls this. ``data`` is the standard input.

    Raises:
        OpenWrtAuthError: the login was refused.
        OpenWrtConnectionError: no answer.
    """
    rc, stdout, stderr = await api._asyncssh_run(command, timeout=45.0, data=data)
    if rc == 255 and stderr == b"Permission denied":
        raise OpenWrtAuthError("SSH login refused")
    if rc < 0:
        raise OpenWrtConnectionError(f"no answer over SSH (rc={rc})")
    return stdout if isinstance(stdout, str) else stdout.decode(errors="replace")


async def async_router_reachable(
    api: OpenWrtAPI, ssh_port: int | None = None, timeout: float = 4.0
) -> bool:
    """Does the router take a new connection on its ubus (and SSH) port?

    Running connections survive a change of the firewall, so only a new one
    proves that the router is still reachable. Only :mod:`fw_engine` calls this.
    """
    for port in {api._port, ssh_port} - {None}:
        try:
            async with asyncio.timeout(timeout):
                _, writer = await asyncio.open_connection(api._host, port)
        except OSError:  # TimeoutError is one
            return False
        writer.close()
    return True


async def async_replace_command(
    api: OpenWrtAPI, command: str, data: bytes | None = None
) -> bytes:
    """Run one command of :mod:`replace_shell` over SSH; its raw output.

    Only :mod:`replace_engine` calls this. Passwords are only in ``data``
    (standard input) and in the answer of ``read``: never in the command, an
    error or the log.

    Raises:
        OpenWrtAuthError: the login was refused.
        OpenWrtConnectionError: no answer.
    """
    rc, stdout, stderr = await api._asyncssh_run(
        command, timeout=40.0, binary=True, data=data
    )
    if rc == 255 and stderr == b"Permission denied":
        raise OpenWrtAuthError("SSH login refused")
    if rc < 0:
        raise OpenWrtConnectionError(f"no answer over SSH (rc={rc})")
    return stdout if isinstance(stdout, bytes) else stdout.encode()


# --- end WiFi RF Intelligence
