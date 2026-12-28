"""DHCP: the shell commands on the router and how to read them.

A change is made so that the home network never stays without addresses
(docs/dhcp.md):

* ``apply`` sets the new values **without saving them** and reloads the
  service. A watchdog on the router takes them back at once when dnsmasq does
  not come up with them, and after :data:`WINDOW_S` seconds when ``confirm``
  does not arrive, also when Home Assistant or the network is gone. A restart
  of the router drops them, too, because nothing is saved yet.
* ``confirm`` saves them and keeps the file from before as
  :data:`BACKUP_FILE`; ``cancel`` takes them back at once.

The values travel on standard input, two lines for each step, and are never
read by a shell as code.

Every command prints lines ``HA_DHCP <key> <value>``; anything else is
ignored. Standard library only and no import from this package:
``scripts/openwrt_vm_dhcp_test.py`` runs the same commands on OpenWrt.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Final

REPLY: Final = "HA_DHCP"
WORK_DIR: Final = "/tmp/ha-dhcp"
BACKUP_FILE: Final = "/etc/dhcp.before-ha"
# How long the router waits for the confirmation before it goes back.
WINDOW_S: Final = 120

STATE_NONE: Final = "none"
STATE_APPLIED: Final = "applied"
STATE_CONFIRMED: Final = "confirmed"
STATE_REVERTED: Final = "reverted"

SET: Final = "set"
ADD: Final = "add_list"
DELETE: Final = "delete"
Step = tuple[str, str]

_DEVICE: Final = re.compile(r"[A-Za-z0-9_.@-]{1,15}")
_HASH: Final = re.compile(r"[0-9a-f]{32}")
_TARGET: Final = re.compile(
    r"dhcp\.(?:@(?:host|dhcp)\[\d{1,4}\]|[A-Za-z0-9_]{1,64})(?:\.[a-z0-9_]{1,40})?"
)

# The parts of one reading; the text between two marks is the part.
PARTS: Final = (
    "hash",
    "unsaved",
    "dhcp",
    "interfaces",
    "links",
    "leases",
    "odhcpd",
    "neighbours",
    "ranges",
    "stamps",
    "service",
    "ethers",
    "uptime",
)


def read_command() -> str:
    """Read everything about DHCP in one go. Changes nothing.

    Only ``uci show dhcp``: the network configuration holds keys and
    passwords and stays on the router, the addresses come from netifd.
    """
    body = {
        "hash": "md5sum </etc/config/dhcp | cut -c1-32",
        "unsaved": "uci -q changes dhcp | head -c 200",
        "dhcp": "uci -q show dhcp",
        "interfaces": "ubus call network.interface dump",
        "links": "ip -o link show",
        "leases": 'cat "$(uci -q get dhcp.@dnsmasq[0].leasefile || '
        'echo /tmp/dhcp.leases)" 2>/dev/null | head -c 262144',
        "odhcpd": "ubus call dhcp ipv6leases 2>/dev/null | head -c 262144",
        "neighbours": "ip -4 neigh show",
        "ranges": "cat /var/etc/dnsmasq.conf* 2>/dev/null | grep '^dhcp-range='",
        "stamps": "for f in /var/run/dnsmasq.*.dhcp; do "
        '[ "$(cat "$f" 2>/dev/null)" = 1 ] && echo "$f"; done',
        "service": "ls /etc/init.d/dnsmasq 2>/dev/null; pidof dnsmasq",
        "ethers": "head -c 65536 /etc/ethers 2>/dev/null",
        "uptime": "cut -d. -f1 /proc/uptime",
    }
    return "; ".join(
        [f"echo '{REPLY} part {p}'; {{ {body[p]}; }} 2>/dev/null" for p in PARTS]
        + [f"echo; echo '{REPLY} part end'"]
    )


def split_parts(output: str) -> dict[str, str] | None:
    """The parts of :func:`read_command`; None when it was cut off."""
    parts: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in output.splitlines():
        if line.startswith(f"{REPLY} part "):
            current = parts.setdefault(line.split()[-1], [])
        elif current is not None:
            current.append(line)
    if "end" not in parts or not all(p in parts for p in PARTS):
        return None
    return {name: "\n".join(lines).strip() for name, lines in parts.items()}


def parse_output(output: str) -> dict[str, str]:
    """The ``HA_DHCP <key> <value>`` lines of the other commands."""
    values: dict[str, str] = {}
    for line in output.splitlines():
        match line.split(None, 2):
            case [mark, key, *rest] if mark == REPLY:
                values.setdefault(key, rest[0] if rest else "")
    return values


def steps_input(steps: Iterable[Step]) -> bytes:
    """Standard input of :func:`apply_command`; ValueError for a wrong step."""
    lines: list[str] = []
    for action, text in steps:
        target, equals, value = text.partition("=")
        if (
            action not in (SET, ADD, DELETE)
            or not _TARGET.fullmatch(target)
            or bool(equals) is (action == DELETE)
            or any(ord(c) < 32 or ord(c) == 127 for c in value)
        ):
            raise ValueError("not a step")
        lines += [action, text]
    if not lines:
        raise ValueError("no steps")
    return ("\n".join(lines) + "\n").encode()


_HEAD: Final = (
    f"W={WORK_DIR}; F=/etc/config/dhcp; umask 077; "
    f'say() {{ echo "{REPLY} $*"; }}; '
    'fail() { say "error $1"; exit 0; }; '
    '[ "$(id -u)" = 0 ] || fail not_root; '
    # none, applied, confirmed, reverted
    'state() { if [ -s "$W/result" ]; then cat "$W/result"; '
    f'elif [ -d "$W" ]; then echo {STATE_APPLIED}; else echo {STATE_NONE}; fi; }}; '
    "load() { for s in dnsmasq odhcpd; do "
    '[ -x "/etc/init.d/$s" ] && "/etc/init.d/$s" enabled && '
    '"/etc/init.d/$s" reload; done; }; '
    # dnsmasq runs, answers DNS, and listens for DHCP when it has a range
    "healthy() { pidof dnsmasq >/dev/null || return 1; n_=$(netstat -lnu); "
    "echo \"$n_\" | grep -q ':53 ' || return 1; "
    "! grep -qs '^dhcp-range=' /var/etc/dnsmasq.conf* || "
    "echo \"$n_\" | grep -q ':67 '; }; "
    # every dnsmasq was started after its file was last changed: right after a
    # reload the old one still answers for a moment
    "fresh() { for f_ in /var/etc/dnsmasq.conf.*; do "
    'p_="/var/run/dnsmasq/dnsmasq.${f_##*conf.}.pid"; '
    '[ ! -e "$p_" ] || ! [ "$f_" -nt "$p_" ] || return 1; done; }; '
    # dnsmasq understands the file OpenWrt made for it
    "readable() { for f_ in /var/etc/dnsmasq.conf*; do "
    'dnsmasq --test -C "$f_" >/dev/null 2>&1 || return 1; done; }; '
)
# Load the settings and wait until the service is up, twice in a row. procd
# gives up on a service that crashed a few times, and a reload does not start
# it again; then it is stopped and started. OpenWrt would ask the network for
# another DHCP server in that case and stay silent if there is one: the answer
# from before is kept, so a restart hands out addresses as it did.
_BRING_UP: Final = (
    'hard() { mkdir -p "$W/stamps"; '
    'cp -p /var/run/dnsmasq.*.dhcp "$W/stamps/" 2>/dev/null; '
    "/etc/init.d/dnsmasq stop; "
    'cp -p "$W"/stamps/* /var/run/ 2>/dev/null; /etc/init.d/dnsmasq start; }; '
    "bring_up() { a_=$(cat /var/etc/dnsmasq.conf* 2>/dev/null | md5sum); load; "
    # the same file: nothing is restarted
    'if [ "$a_" = "$(cat /var/etc/dnsmasq.conf* 2>/dev/null | md5sum)" ]; '
    "then same_=1; else same_=; fi; g_=0; "
    "for n_up in 1 2 3 4 5 6 7 8 9 10 11 12; do sleep 2; readable || return 1; "
    'if healthy && { [ "$same_" ] || fresh; }; then g_=$((g_+1)); '
    '[ "$g_" -ge 2 ] && return 0; else g_=0; '
    '[ "$n_up" = 5 ] && { hard; same_=; }; fi; done; return 1; }; '
)
# Back to the values from before. Did somebody save meanwhile, the new values
# were saved with it: then the file from before is put back.
_REVERT: Final = _BRING_UP + (
    'revert() { uci -q revert dhcp; cmp -s "$W/old" "$F" || cat "$W/old" >"$F"; '
    f'bring_up; echo {STATE_REVERTED} >"$W/result"; }}; '
)


def apply_command(file_hash: str, window_s: int = WINDOW_S) -> str:
    """Set the new values, not saved, with the watchdog behind it.

    ``file_hash``: the configuration the change was made for. Another one, or
    changes somebody left unsaved, refuse it. Standard input:
    :func:`steps_input`.
    """
    if not _HASH.fullmatch(file_hash):
        raise ValueError("not a hash")
    return (
        _HEAD + _REVERT + f'[ "$(state)" != {STATE_APPLIED} ] || fail busy; '
        '[ -z "$(uci -q changes dhcp)" ] || fail unsaved_changes; '
        f'[ "$(md5sum <"$F" | cut -c1-32)" = {file_hash} ] || fail config_changed; '
        'rm -rf "$W"; mkdir "$W" && cp "$F" "$W/old" && cmp -s "$F" "$W/old" || '
        '{ rm -rf "$W"; fail not_written; }; '
        "while IFS= read -r a && IFS= read -r v; do "
        f'case "$a" in {SET}|{ADD}|{DELETE}) uci -q "$a" "$v";; *) false;; esac || '
        '{ uci -q revert dhcp; rm -rf "$W"; fail not_accepted; }; done; '
        '(if bring_up; then echo yes >"$W/up"; '
        f'n=0; while [ "$n" -lt {int(window_s)} ]; do '
        '[ -d "$W/decided" ] && exit 0; sleep 1; n=$((n+1)); done; '
        'else echo no >"$W/up"; fi; '
        'mkdir "$W/decided" 2>/dev/null && revert) </dev/null >/dev/null 2>&1 & '
        "say ok"
    )


def status_command() -> str:
    """Where it stands. ``up``: yes, no, or wait while the service starts."""
    return (
        _HEAD + 'say state "$(state)"; '
        'say up "$(cat "$W/up" 2>/dev/null || echo wait)"; '
        "if healthy; then say healthy yes; else say healthy no; fi; say ok"
    )


def confirm_command() -> str:
    """Everything works: save it. Refused once the router went back."""
    return (
        _HEAD
        + _REVERT
        + f'[ "$(state)" = {STATE_CONFIRMED} ] && {{ say ok; exit 0; }}; '
        f'[ "$(state)" = {STATE_APPLIED} ] || fail not_applied; '
        'healthy && [ "$(cat "$W/up" 2>/dev/null)" = yes ] || fail not_healthy; '
        'mkdir "$W/decided" 2>/dev/null || fail not_applied; '
        f'cp "$W/old" {BACKUP_FILE}; uci -q commit dhcp && '
        '[ -z "$(uci -q changes dhcp)" ] || { revert; fail not_saved; }; '
        f'echo {STATE_CONFIRMED} >"$W/result"; rm -f "$W/old"; say ok'
    )


def cancel_command() -> str:
    """Take the change back now."""
    return (
        _HEAD + _REVERT + f'[ "$(state)" = {STATE_APPLIED} ] && '
        'mkdir "$W/decided" 2>/dev/null && '
        "{ (revert) </dev/null >/dev/null 2>&1 & }; say ok"
    )


def search_command(device: str, *, give_back: bool) -> str:
    """Ask the network behind ``device`` who hands out addresses.

    Does what OpenWrt itself does before it starts its own server: one DHCP
    request. The router never uses the address it is offered. A router does
    not hear its own request, so its own server is never the answer.

    ``give_back``: release the address right away; not on an interface that
    got its own address by DHCP, it would be the same one.
    """
    if not _DEVICE.fullmatch(device):
        raise ValueError("not a device name")
    release = "-R " if give_back else ""
    return (
        _HEAD + "T=$(mktemp -d /tmp/ha-dhcp-ask.XXXXXX) || fail not_written; "
        'command -v udhcpc >/dev/null || { rm -rf "$T"; fail no_tools; }; '
        'printf \'#!/bin/sh\\n[ "$1" = bound ] && echo "$serverid" >"%s/a"\\n'
        'exit 0\\n\' "$T" >"$T/s"; chmod 700 "$T/s"; '
        f'udhcpc -n -q -f {release}-t 3 -T 3 -i {device} -p "$T/p" '
        '-s "$T/s" >/dev/null 2>&1; '
        'say server "$(head -c 40 "$T/a" 2>/dev/null)"; rm -rf "$T"; say ok'
    )
