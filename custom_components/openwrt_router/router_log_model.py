"""Router messages of the log page: sort, clean and fold (pure logic).

One line of ``log read`` becomes a short row, a number, or nothing
(docs/log.md):

* a known line becomes a code with fields and loses its wording,
* an unknown line keeps its text after secrets, user names, device names and
  addresses of the own network were taken out,
* DNS queries and lines of a login program that no rule knows never keep any
  text, they are only counted or named,
* who came and went is only counted, unless that has its own yes.

Everything here is foreign input (a host name or a login name is typed by
somebody else): it is capped, cleaned and never raises for a bad line.
No I/O, no clock, no Home Assistant.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from .core_masking import MAC_IN_TEXT_RE, redact_text
from .security_logfmt import parse_kernel_or_proc
from .security_logsrc import safe_text

# Retention classes: one file per router, day and class (router_log_store).
CLASS_WARN: Final = "w"  # warnings and errors
CLASS_NOTE: Final = "m"  # every other message
CLASS_DEVICE: Final = "d"  # Wi-Fi and DHCP trouble of one device
CLASS_PRESENCE: Final = "c"  # who came and went (own switch, off by default)
RETENTION_DAYS: Final[Mapping[str, int]] = {
    CLASS_WARN: 90,
    CLASS_NOTE: 30,
    CLASS_DEVICE: 14,
    CLASS_PRESENCE: 7,
}

INFO: Final = 0
WARNING: Final = 1
CRITICAL: Final = 2
SEVERITY_NAMES: Final = ("info", "warning", "critical")

# What is only counted per day.
COUNT_DNS: Final = "dns"
COUNT_CRON: Final = "cron"
COUNT_PRESENCE: Final = "presence"
COUNT_CAPPED: Final = "capped"
COUNT_LOST: Final = "lost"
COUNT_LINES: Final = "lines"

TEXT_MAX: Final = 300
RAW_MAX: Final = 1000  # logd cuts a line at 1024 bytes
PROGRAM_MAX: Final = 32
VALUE_MAX: Final = 48
MINUTE_MS: Final = 60_000
DAY_MS: Final = 86_400_000
FUTURE_MS: Final = 5 * MINUTE_MS
OLDEST_MS: Final = max(RETENTION_DAYS.values()) * DAY_MS
TIME_MAX_MS: Final = 4_102_444_800_000  # 2100-01-01, as tm_query.TIME_MAX
# The largest number the page (JavaScript) still counts exactly.
NUMBER_MAX: Final = 2**53 - 1
# A line this much older than the last one was written before the router knew
# the time (it has no battery clock).
BACKWARDS_MS: Final = 2 * MINUTE_MS

CODE_GAP: Final = "log.gap"
CODE_RESTART: Final = "log.restart"
CODE_CAPPED: Final = "log.capped"
CODE_BOOT: Final = "system.boot"
CODE_LOGIN_OTHER: Final = "auth.other"

MASK_DEVICE: Final = "[Gerät]"
MASK_LOCAL: Final = "[interne Adresse]"
MASK_NAME: Final = "[Name]"
USER_ROOT: Final = "root"
USER_OTHER: Final = "other"

# code -> (class, severity). A code that is not here is CLASS_NOTE / INFO.
CODES: Final[Mapping[str, tuple[str, int]]] = {
    "auth.ssh_failed": (CLASS_WARN, WARNING),
    "auth.web_failed": (CLASS_WARN, WARNING),
    "auth.ssh_ok": (CLASS_NOTE, INFO),
    "auth.web_ok": (CLASS_NOTE, INFO),
    CODE_LOGIN_OTHER: (CLASS_NOTE, INFO),
    "fw.drop": (CLASS_NOTE, INFO),
    "fw.reject": (CLASS_NOTE, INFO),
    "fw.accept": (CLASS_NOTE, INFO),
    "fw.other": (CLASS_NOTE, INFO),
    "link.up": (CLASS_NOTE, INFO),
    "link.down": (CLASS_NOTE, INFO),
    "iface.up": (CLASS_NOTE, INFO),
    "iface.down": (CLASS_NOTE, INFO),
    "iface.link_lost": (CLASS_NOTE, INFO),
    "system.oom_kill": (CLASS_WARN, CRITICAL),
    "system.service_crash_loop": (CLASS_WARN, WARNING),
    CODE_BOOT: (CLASS_WARN, INFO),  # worth 90 days, no warning
    CODE_RESTART: (CLASS_NOTE, INFO),
    CODE_GAP: (CLASS_NOTE, INFO),
    CODE_CAPPED: (CLASS_NOTE, INFO),
    "dns.query_limit": (CLASS_WARN, WARNING),
    "dns.no_servers": (CLASS_WARN, WARNING),
    "dns.send_failed": (CLASS_NOTE, INFO),
    "dns.rebind": (CLASS_WARN, WARNING),
    "ddns.message": (CLASS_NOTE, INFO),
    "ddns.problem": (CLASS_WARN, WARNING),
    "dhcp.nak": (CLASS_DEVICE, INFO),
    "dhcp.decline": (CLASS_DEVICE, INFO),
    "dhcp.no_address": (CLASS_DEVICE, WARNING),
    "dhcp.name_conflict": (CLASS_DEVICE, INFO),
    "dhcp.odhcpd_error": (CLASS_NOTE, INFO),
    "wifi.psk_mismatch": (CLASS_DEVICE, WARNING),
    "wifi.handshake_failed": (CLASS_DEVICE, INFO),
    "wifi.assoc_rejected": (CLASS_DEVICE, WARNING),
    "wifi.sae_failed": (CLASS_DEVICE, WARNING),
    "wifi.backhaul_auth_failed": (CLASS_WARN, WARNING),
    "wifi.ap_disabled": (CLASS_NOTE, INFO),
    "dfs.radar_detected": (CLASS_WARN, WARNING),
    "dfs.cac_failed": (CLASS_WARN, WARNING),
    "dfs.cac_start": (CLASS_NOTE, INFO),
    "dfs.cac_completed": (CLASS_NOTE, INFO),
    "dfs.nop_finished": (CLASS_NOTE, INFO),
    "dfs.new_channel": (CLASS_NOTE, INFO),
    "dfs.pre_cac_expired": (CLASS_NOTE, INFO),
}
# Known lines that say who is there: counted, a row only with the own switch.
PRESENCE_CODES: Final = frozenset(
    {
        "wifi.connected",
        "wifi.disconnected",
        "wifi.inactivity",
        "wifi.deauth",
        "wifi.disassoc",
        "wifi.handshake_completed",
        "wifi.steer_connected",
        "wifi.steer_disconnected",
        "dhcp.ack",
        "dhcp.request",
    }
)

# Programs whose unknown lines can name a user or carry what was typed at a
# login: never any text.
LOGIN_PROGRAMS: Final = frozenset(
    {
        "dropbear",
        "sshd",
        "sshd-session",
        "login",
        "su",
        "sudo",
        "passwd",
        "luci",
        "dispatcher.uc",
        "rpcd",
        "telnetd",
        "ftpd",
        "vsftpd",
        "smbd",
        "ksmbd",
        "ksmbd.mountd",
        "radiusd",
        "freeradius",
    }
)
# The same under a path or for a helper of it (sshd-auth).
_LOGIN_PREFIX: Final = ("dropbear", "sshd", "smbd", "ksmbd", "login")
# Name servers and proxies besides dnsmasq: their lines name the pages somebody
# opened. Counted, never kept.
_RESOLVERS: Final = (
    *("adguardhome", "clash", "coredns", "ctrld", "dnscrypt", "dnsdist", "dnsproxy"),
    *("haproxy", "https-dns-proxy", "https_dns_proxy", "kresd", "mihomo", "mosdns"),
    *("nextdns", "nginx", "pdnsd", "privoxy", "sing-box", "smartdns"),
    *("squid", "stubby", "tinyproxy", "unbound", "v2ray", "xray", "zapret"),
)
# Too short for a prefix (torrentd, namedropper).
_RESOLVER_WORDS_RE = re.compile(r"(?:tor|named)(?![a-z])", re.IGNORECASE)
# Programs OpenWrt itself brings, for a reader that must not get free text: a
# program name comes with the line, too.
KNOWN_PROGRAMS: Final = LOGIN_PROGRAMS | {
    *("crond", "ddns-scripts", "dnsmasq", "dnsmasq-dhcp", "firewall", "fw4"),
    *("hostapd", "kernel", "logd", "mwan3", "netifd", "ntpd", "odhcp6c", "odhcpd"),
    *("pppd", "procd", "sysntpd", "ubusd", "udhcpc", "uhttpd", "usteer", "umdns"),
    *("wpa_supplicant", "wpad", "dawn", "collectd", "miniupnpd", "banip", "urngd"),
}
# Programs that talk about devices: an unknown line with a MAC address in it
# says who is there.
DEVICE_PROGRAMS: Final = frozenset(
    {
        "hostapd",
        "wpad",
        "wpa_supplicant",
        "usteer",
        "dawn",
        "dnsmasq-dhcp",
        "odhcpd",
        "kernel",
    }
)
# dnsmasq starts like this when a line is about itself. Every other line can
# hold a domain name or a device name.
_DNSMASQ_OWN: Final = (
    "started",
    "exiting",
    "compile time",
    "using nameserver",
    "using only",
    "using local",
    "reading /",
    "read /",
    "cleared cache",
    "chown of",
    "cannot ",
    "failed to ",
    "warning:",
    "connected to system",
    "UBus support",
)
_ddns = "ddns-scripts"

_QUOTED_RE = re.compile(r"'[^']*'|\"[^\"]*\"")
_USER_RE = re.compile(
    r"\b(user(?:name)?|login|account|identity|peer name|name)\b(\s*[=:]?\s*)"
    r"(?![\[\]]|(?:from|for|by)(?:\s|$))[^\s,;)]+",
    re.IGNORECASE,
)
# "Failed password for hunter2 from …" of a program nobody listed
_LOGIN_RE = re.compile(
    r"\b((?:password|publickey|user|login|attempt|auth\w{0,12}(?: fail\w{1,5})?|account) "
    r"(?:for|by|from) (?:(?:invalid )?user )?)(?!\[Name\]|\d{1,3}(?:\.\d{1,3}){3}(?![^\s:,;)]))[^\s,;)]+",
    re.IGNORECASE,
)
_MAIL_RE = re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63})+")
# Also in front of a port as tcpdump writes it (192.168.1.5.53).
_IPV4_RE = re.compile(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?!\d)")
# Whatever stands around it ("src:fe80::1", "fe80::1:"); _mask_v6 decides.
_IPV6_RE = re.compile(
    r"(?:(?<![0-9A-Za-z_])[0-9A-Fa-f]{1,4})?(?::[0-9A-Fa-f]{0,4}){2,}(?P<after>\w?)"
)
_VARIES_RE = re.compile(r"0x[0-9A-Fa-f]+|\b[0-9a-f]{8,}\b|\d+")
_KTIME_RE = re.compile(r"^\[\s*\d+\.\d+\]\s*")
_PROGRAM_RE = re.compile(r"[\w.-]{1,32}")
_CRON_RE = re.compile(r"\bcmd\b|\bwakeup\b", re.IGNORECASE)
_WORD_RE = re.compile(r"[a-z0-9]")
# Words of ordinary messages that are also popular device names.
_NO_NAMES: Final = frozenset(
    {
        *("openwrt", "router", "kernel", "lan", "wan", "wan6", "guest", "bridge"),
        *("root", "error", "failed", "device", "client", "server", "switch"),
        *("unknown", "localhost", "wireless", "radio", "port", "link", "daemon"),
    }
)
_KEEP_FIELDS: Final = ("iface", "name", "reason", "channel", "zone", "proto")
# Fields that may differ inside one folded row.
_LOOSE_FIELDS: Final = frozenset({"ip", "dpt", "proto"})


@dataclass(slots=True)
class Context:
    """What is known about the own network while lines are cleaned."""

    key: bytes
    names: frozenset[str] = frozenset()
    mac_of_ip: Mapping[str, str] = field(default_factory=dict)
    presence: bool = False
    _pattern: re.Pattern[str] | None = None
    _built: bool = False

    def names_re(self) -> re.Pattern[str] | None:
        """One pattern for all known device and Wi-Fi names."""
        if not self._built:
            words = sorted(
                {
                    n.strip()
                    for n in self.names
                    if isinstance(n, str)
                    and 3 <= len(n.strip()) <= 64
                    and n.strip().lower() not in _NO_NAMES
                    and not n.strip().isdigit()
                },
                key=len,
                reverse=True,
            )
            if words:
                self._pattern = re.compile(
                    r"(?<!\w)(?:" + "|".join(map(re.escape, words)) + r")(?!\w)",
                    re.IGNORECASE,
                )
            self._built = True
        return self._pattern


@dataclass(slots=True)
class Line:
    """One line after :func:`classify`."""

    cls: str
    severity: int
    program: str
    code: str | None = None
    text: str | None = None
    fields: dict[str, Any] = field(default_factory=dict)
    device: str | None = None


def device_ref(mac: Any, key: bytes) -> str | None:
    """12 hex digits for a MAC address (keyed, so a file names no device)."""
    if not isinstance(mac, str):
        return None
    plain = re.sub(r"[^0-9a-f]", "", mac.lower())
    if len(plain) != 12:
        return None
    return hmac.new(key, b"log\0" + plain.encode(), hashlib.sha256).hexdigest()[:12]


def is_foreign(value: Any) -> bool:
    """Is this an address on the internet (not the own network)?"""
    try:
        return ipaddress.ip_address(str(value)).is_global
    except ValueError:
        return False


def _mask_v4(match: re.Match[str]) -> str:
    text = match.group(0)
    try:
        return text if ipaddress.ip_address(text).is_global else MASK_LOCAL
    except ValueError:
        return text  # a version number like 1.2.3.400


def _mask_v6(match: re.Match[str]) -> str:
    # Every IPv6 address: a public one names a device of the own network, too.
    # In doubt it is one; a time (12:34:56) and std::cafe are none.
    whole, after = match.group(0), match.group("after")
    text = whole[: len(whole) - len(after)]
    groups = sum(1 for part in text.split(":") if part)
    if "::" in text:
        glued = after or (
            text[0] == ":"
            and match.start()
            and match.string[match.start() - 1].isalnum()
        )
        if not groups or (groups < 2 and glued):
            return whole
    elif groups < 6:
        return whole
    end = ":" if text.endswith(":") and not text.endswith("::") else ""
    return f"{MASK_LOCAL}{end}{after}"


def _mask_user(match: re.Match[str]) -> str:
    return f"{match.group(1)}{match.group(2)}{MASK_NAME}"


# What these put in quotes is an interface, not a person.
_PLAIN_QUOTES: Final = frozenset({"kernel", "netifd", "procd"})


def clean_line(text: str, ctx: Context, *, program: str = "", own: bool = False) -> str:
    """The wording of an unknown line without secrets, names and addresses.

    ``own``: a message of this integration, which quotes router names.
    """
    # Before the cut: half a token is too short to be recognised.
    out = redact_text(safe_text(text, RAW_MAX))
    if not own and program not in _PLAIN_QUOTES:
        out = _QUOTED_RE.sub(MASK_NAME, out)
        out = _LOGIN_RE.sub(rf"\1{MASK_NAME}", out)
        out = _USER_RE.sub(_mask_user, out)
    out = _MAIL_RE.sub(MASK_NAME, out)
    out = _IPV6_RE.sub(_mask_v6, _IPV4_RE.sub(_mask_v4, out))
    if (names := ctx.names_re()) is not None:
        out = names.sub(MASK_DEVICE, out)
    return safe_text(out, TEXT_MAX)


def _severity(priority: Any, program: str) -> int:
    if not isinstance(priority, int) or isinstance(priority, bool) or priority < 0:
        return INFO
    level = priority & 7
    if level <= 2:
        return CRITICAL
    # The kernel calls half of its start-up a warning.
    return WARNING if level == 3 or (level == 4 and program != "kernel") else INFO


def _known(kind: str, fields: Mapping[str, Any], program: str, ctx: Context) -> Line:
    cls, severity = CODES.get(kind, (CLASS_NOTE, INFO))
    if kind in PRESENCE_CODES:
        cls = CLASS_PRESENCE
    out: dict[str, Any] = {}
    for name in _KEEP_FIELDS:
        value = fields.get(name)
        if isinstance(value, str) and value:
            out[name] = safe_text(value, VALUE_MAX)
        elif isinstance(value, int) and not isinstance(value, bool):
            out[name] = value
    mac = fields.get("mac")
    if kind.startswith("auth."):
        user = fields.get("user")
        if user:
            out["user"] = USER_ROOT if user == "root" else USER_OTHER
        out["reason"] = fields.get("reason")
        out["method"] = fields.get("method")
        # any other name can be the address of a device
        out.pop("name", None)
        mac = _origin(out, fields.get("src"), ctx)
    elif kind.startswith("fw."):
        out["dpt"] = fields.get("dpt")
        out["dir"] = fields.get("dir")
        _origin(out, fields.get("src"), ctx)
        mac = None  # which device was turned away belongs to the Security Center
    return Line(
        cls,
        severity,
        program,
        code=kind,
        fields={k: v for k, v in out.items() if v is not None},
        device=device_ref(mac, ctx.key),
    )


def _origin(out: dict[str, Any], src: Any, ctx: Context) -> str | None:
    """Where something came from: the address, or only "own network"."""
    if not isinstance(src, str) or not src:
        return None
    if is_foreign(src):
        out["ip"] = _without_device(src)
        return None
    out["from"] = "local"
    return ctx.mac_of_ip.get(src)


def _without_device(address: str) -> str:
    """An IPv6 address as its network: the other half names one device, and
    that can be one of the own network (or hold its MAC address)."""
    try:
        if ipaddress.ip_address(address).version == 4:
            return address
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    except ValueError:
        return address


def classify(entry: Any, ctx: Context) -> Line | str | None:
    """A row's content, the name of a counter, or None for no usable line."""
    if not isinstance(entry, Mapping) or not isinstance(entry.get("msg"), str):
        return None
    raw = safe_text(entry["msg"], RAW_MAX)
    if not raw:
        return None
    source = entry.get("source")
    kernel = source == 0 and not isinstance(source, bool)
    program, _pid, msg, kind, fields = parse_kernel_or_proc(raw, kernel=kernel)
    if program == "kernel" and not kernel:
        # `logger -t kernel` is no kernel
        program, kind, fields = "user", None, {}
    if kind in ("dns.query", "dns.reply"):
        return COUNT_DNS
    program = (program or "").rpartition("/")[2]
    known = _PROGRAM_RE.fullmatch(program)
    program = program[:PROGRAM_MAX] if known else ""
    if kind is not None:
        line = _known(kind, fields, program, ctx)
        if line.cls == CLASS_PRESENCE and not ctx.presence:
            return COUNT_PRESENCE
        return line
    return _unknown(entry, program, msg, ctx)


def _unknown(
    entry: Mapping[str, Any], program: str, msg: str, ctx: Context
) -> Line | str:
    severity = _severity(entry.get("priority"), program)

    def coded(code: str, device: str | None = None) -> Line:
        cls, level = CODES[code]
        return Line(cls, level, program, code=code, device=device)

    if program == "dnsmasq-dhcp":
        if msg.startswith("not giving name"):
            return coded("dhcp.name_conflict")
        if re.match(r"(?:\d+ )?DHCP", msg) and ctx.presence:
            macs = MAC_IN_TEXT_RE.search(msg)
            return Line(
                CLASS_PRESENCE,
                INFO,
                program,
                code="dhcp.request",
                device=device_ref(macs.group(0), ctx.key) if macs else None,
            )
        return COUNT_PRESENCE
    if program == "dnsmasq":
        if "rebind attack" in msg:
            return coded("dns.rebind")
        if not msg.startswith(_DNSMASQ_OWN):
            return COUNT_DNS
    if program == "crond" and _CRON_RE.search(msg):
        return COUNT_CRON
    if program.startswith(_ddns):
        # its messages can hold the token of the provider
        return coded("ddns.problem" if severity >= WARNING else "ddns.message")
    if program.lower().startswith(_RESOLVERS) or _RESOLVER_WORDS_RE.match(program):
        return COUNT_DNS
    if (
        program in LOGIN_PROGRAMS
        or program.startswith(_LOGIN_PREFIX)
        or (program == "uhttpd" and ("login" in msg.lower() or "luci" in msg.lower()))
    ):
        return coded(CODE_LOGIN_OTHER)
    if program == "kernel":
        if " SRC=" in msg:
            return coded("fw.other")
        msg = _KTIME_RE.sub("", msg)
        if msg.startswith("Linux version "):
            return coded(CODE_BOOT)
    mac = MAC_IN_TEXT_RE.search(msg)
    cls = CLASS_WARN if severity >= WARNING else CLASS_NOTE
    device = None
    if mac and program in DEVICE_PROGRAMS:
        if not ctx.presence:
            return COUNT_PRESENCE
        cls, device = CLASS_PRESENCE, device_ref(mac.group(0), ctx.key)
    text = clean_line(msg, ctx, program=program)
    return Line(cls, severity, program, text=text or None, device=device)


# --- which lines are new ------------------------------------------------------


@dataclass(slots=True)
class Batch:
    """New lines of one poll: ``(entry, time in ms, estimated)``."""

    lines: list[tuple[Mapping[str, Any], int, bool]] = field(default_factory=list)
    missed: int = 0
    restarted: bool = False


@dataclass(slots=True)
class Cursor:
    """How far one router's log was read; survives a restart of HA."""

    last_id: int | None = None
    last_time: int | None = None  # as the router wrote it
    last_ts: int | None = None  # as it was used

    def dump(self) -> list[int | None]:
        """For the store."""
        return [self.last_id, self.last_time, self.last_ts]

    @classmethod
    def load(cls, raw: Any) -> Cursor:
        """From the store; a broken one starts anew."""
        if (
            isinstance(raw, list)
            and len(raw) == 3
            and all(
                v is None or (isinstance(v, int) and not isinstance(v, bool))
                for v in raw
            )
        ):
            return cls(*raw)
        return cls()

    def take(self, entries: Iterable[Any], now: int) -> Batch:
        """The lines after the cursor, oldest first, and moves it."""
        valid = sorted(
            (
                e
                for e in entries
                if isinstance(e, Mapping)
                and isinstance(e.get("id"), int)
                and not isinstance(e.get("id"), bool)
            ),
            key=lambda e: e["id"],
        )
        batch = Batch()
        if not valid:
            return batch
        fresh = valid
        if self.last_id is not None:
            anchor = next((e for e in valid if e["id"] == self.last_id), None)
            if valid[-1]["id"] < self.last_id or (
                valid[0]["id"] <= self.last_id
                and (anchor is None or anchor.get("time") != self.last_time)
            ):
                batch.restarted = True
            else:
                fresh = [e for e in valid if e["id"] > self.last_id]
                if fresh:
                    batch.missed = fresh[0]["id"] - self.last_id - 1
        batch.lines = self._timed(fresh, now)
        last = valid[-1]
        self.last_id = last["id"]
        raw_time = last.get("time")
        self.last_time = (
            raw_time
            if isinstance(raw_time, int) and not isinstance(raw_time, bool)
            else None
        )
        if batch.lines:
            newest = max(ts for _e, ts, _est in batch.lines)
            self.last_ts = min(now, max(newest, self.last_ts or 0))
        return batch

    def _timed(
        self, fresh: list[Mapping[str, Any]], now: int
    ) -> list[tuple[Mapping[str, Any], int, bool]]:
        """The router's time where it can be true, else that of the next line."""
        oldest = now - OLDEST_MS
        if self.last_ts is not None:
            oldest = max(oldest, min(self.last_ts, now) - BACKWARDS_MS)
        out: list[tuple[Mapping[str, Any], int, bool]] = []
        following = now + 1
        for entry in reversed(fresh):
            raw = entry.get("time")
            known = (
                isinstance(raw, int | float)
                and not isinstance(raw, bool)
                and math.isfinite(raw)
                and oldest <= raw <= now + FUTURE_MS
            )
            at = min(int(raw), now) if known else following - 1
            # Lines of one millisecond stay in their order.
            following = at - 1 if at == following else at
            out.append((entry, following, not known))
        out.reverse()
        return out


# --- folding --------------------------------------------------------------------

Row = dict[str, Any]


class Folder:
    """Equal messages of one router become one row with a number.

    A row: ``i`` running number, ``t``/``l`` first and last time (ms), ``n``
    how often, ``c`` class, ``s`` severity, ``p`` program, ``k`` code, ``x``
    text, ``f`` fields, ``d`` device, ``e`` time estimated, ``u`` received
    over the network. Missing keys are None or 0.
    """

    def __init__(self, seq: int = 0) -> None:
        self.seq = seq
        self._open: dict[tuple[Any, ...], Row] = {}

    def __len__(self) -> int:
        return len(self._open)

    def rows(self) -> list[Row]:
        """The rows not handed out yet (copies)."""
        return [
            dict(r, f=dict(r["f"])) if "f" in r else dict(r)
            for r in self._open.values()
        ]

    def close(self) -> list[Row]:
        """Hand the rows out, oldest first."""
        rows = sorted(self._open.values(), key=lambda r: (r["t"], r["i"]))
        self._open = {}
        return rows

    def add(
        self,
        line: Line,
        ts: int,
        *,
        estimated: bool = False,
        received: bool = False,
        count: int = 1,
    ) -> None:
        """Take one line."""
        fixed = tuple(
            sorted(
                (k, v)
                for k, v in line.fields.items()
                if k not in _LOOSE_FIELDS or (k == "ip" and _login(line.code))
            )
        )
        key = (
            *(line.cls, line.severity, line.program, line.code, line.device),
            _VARIES_RE.sub("#", line.text) if line.text else None,
            fixed,
            received,
            # one day, one file
            ts // DAY_MS,
        )
        row = self._open.get(key)
        if row is not None:
            row["n"] = row.get("n", 1) + count
            row["t"], row["l"] = min(row["t"], ts), max(row.get("l", row["t"]), ts)
            fields = row.get("f") or {}
            for name in _LOOSE_FIELDS & fields.keys():
                if fields[name] != line.fields.get(name):
                    del fields[name]
            return
        self.seq += 1
        row = {"i": self.seq, "t": ts, "c": line.cls, "p": line.program}
        if count != 1:
            row["n"] = count
        if line.severity:
            row["s"] = line.severity
        if line.code:
            row["k"] = line.code
        if line.text:
            row["x"] = line.text
        if line.fields:
            row["f"] = dict(line.fields)
        if line.device:
            row["d"] = line.device
        if estimated:
            row["e"] = 1
        if received:
            row["u"] = 1
        self._open[key] = row

    def forget_device(self, device: str) -> int:
        """Drop the rows of one device."""
        keys = [k for k, r in self._open.items() if r.get("d") == device]
        for key in keys:
            del self._open[key]
        return len(keys)


def _login(code: str | None) -> bool:
    return code is not None and code.startswith("auth.")


def valid_row(raw: Any) -> bool:
    """Has a stored row the shape everything after relies on?

    The limits are those of :class:`Folder`: it counts from one, and the last
    time of a row is not before the first one and on the same day.
    """
    return (
        isinstance(raw, dict)
        and _whole(raw.get("i"))
        and _whole(raw.get("t"))
        and 0 <= raw["t"] < TIME_MAX_MS
        # text first: a list cannot be looked up
        and isinstance(raw.get("c"), str)
        and raw["c"] in RETENTION_DAYS
        and isinstance(raw.get("p"), str)
        and _whole(raw.get("s", INFO))
        and raw.get("s", INFO) in (INFO, WARNING, CRITICAL)
        and _whole(raw.get("n", 1))
        and 1 <= raw.get("n", 1) <= NUMBER_MAX
        and _whole(raw.get("l", raw["t"]))
        and raw["t"] <= raw.get("l", raw["t"])
        and raw["t"] // DAY_MS == raw.get("l", raw["t"]) // DAY_MS
        and isinstance(raw.get("k", ""), str)
        and isinstance(raw.get("x", ""), str)
        and isinstance(raw.get("d", ""), str)
        and isinstance(raw.get("f", {}), dict)
        and not any(isinstance(v, list | dict) for v in raw.get("f", {}).values())
    )


def _whole(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


# --- one program, how much (diagnostics) ---------------------------------------


class ProgramCount:
    """Lines and bytes per program since the start, no text (diagnostics)."""

    MAX: Final = 60

    def __init__(self) -> None:
        self._seen: dict[str, list[int]] = {}

    def add(self, entry: Any) -> None:
        """Count one line."""
        if not isinstance(entry, Mapping) or not isinstance(entry.get("msg"), str):
            return
        msg = entry["msg"]
        if entry.get("source") == 0:
            name = "kernel"
        else:
            head = msg.split(":", 1)[0].split("[", 1)[0]
            name = head if _PROGRAM_RE.fullmatch(head) and ":" in msg else "other"
        if name not in self._seen and len(self._seen) >= self.MAX:
            name = "other"
        row = self._seen.setdefault(name, [0, 0])
        row[0] += 1
        row[1] += len(msg)

    def as_dict(self) -> dict[str, dict[str, int]]:
        """Most lines first."""
        ranked = sorted(self._seen.items(), key=lambda i: (-i[1][0], i[0]))
        return {name: {"lines": n, "bytes": size} for name, (n, size) in ranked}
