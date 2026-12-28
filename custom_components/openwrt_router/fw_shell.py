"""Firewall: the shell commands on the router and how to read them.

A change is tried before it is saved, so that nobody can be locked out
(docs/firewall.md):

* ``read`` prints the configuration, its checksum and where Home Assistant
  comes from. Changes nothing.
* ``apply`` sets the change **without saving it**, lets ``fw4`` check it,
  loads the firewall and starts a watchdog on the router. Unless ``confirm``
  arrives within :data:`WINDOW_S` seconds the router goes back by itself,
  also when Home Assistant or the network is gone. A restart of the router
  within that time drops the change, too.
* ``confirm`` saves it, ``cancel`` takes it back at once.

``apply`` with ``restore`` puts an earlier file back instead (undo). That
file is written at once, because it worked before.

Nothing starts when somebody left changes unsaved on the router or when the
file is not the one the change was made for. Data travels on standard input.

Every command prints lines ``HA_FW <key> <value>``. Standard library only and
no import from this package: ``scripts/openwrt_vm_firewall_test.py`` runs the
same commands on OpenWrt.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

REPLY: Final = "HA_FW"
# "applied" and "result" in it are read by the port openings, too: they do not
# write /etc/config/firewall while a trial runs. Do not rename them.
WORK_DIR: Final = "/tmp/ha-firewall"
# How long the router waits for the confirmation before it goes back.
WINDOW_S: Final = 180

STATE_NONE: Final = "none"
STATE_APPLIED: Final = "applied"
STATE_CONFIRMED: Final = "confirmed"
STATE_REVERTED: Final = "reverted"
STATE_REVERT_FAILED: Final = "revert_failed"

_MD5: Final = re.compile(r"[0-9a-f]{32}")


@dataclass(frozen=True, slots=True)
class Reply:
    """The answer of one command; ``error`` is a fixed code of this module."""

    values: dict[str, str]
    show: str = ""  # ``uci show firewall``, with a change on trial in it
    file: str = ""  # the saved file

    @property
    def ok(self) -> bool:
        """The command ran to its end."""
        return "ok" in self.values and "error" not in self.values

    @property
    def error(self) -> str | None:
        """Why the router refused, or None."""
        return self.values.get("error")

    @property
    def state(self) -> str:
        """Where a change stands on this router."""
        return self.values.get("state", STATE_NONE)


def parse_output(output: str) -> Reply:
    """Read a command's output; unknown lines are dropped."""
    values: dict[str, str] = {}
    parts: dict[str, list[str]] = {"show": [], "file": []}
    part: str | None = None
    for line in output.splitlines():
        mark, _, rest = line.partition(" ")
        if mark == REPLY:
            key, _, value = rest.partition(" ")
            if key == "part":
                part = value if value in parts else None
            else:
                values.setdefault(key, value.strip())
        elif part is not None:
            parts[part].append(line)
    text = {name: "".join(f"{li}\n" for li in lines) for name, lines in parts.items()}
    # ``read`` adds one line end, so that a file without one arrives whole, too
    return Reply(values, text["show"], text["file"][:-1])


_HEAD: Final = (
    f"W={WORK_DIR}; F=/etc/config/firewall; umask 077; "
    f'say() {{ echo "{REPLY} $*"; }}; '
    'fail() { say "error $1"; exit 0; }; '
    '[ "$(id -u)" = 0 ] || fail not_root; '
    "command -v fw4 >/dev/null || fail old_openwrt; "
    "sum() { md5sum \"$1\" | cut -d' ' -f1; }; "
    "running() { nft list tables 2>/dev/null | grep -q 'inet fw4$'; }; "
    'state() { if [ -s "$W/result" ]; then cat "$W/result"; '
    f'elif [ -d "$W/applied" ]; then echo {STATE_APPLIED}; '
    f"else echo {STATE_NONE}; fi; }}; "
)
# fw4 only warns about a section it does not understand and leaves it out.
_COMPLAINTS: Final = (
    "complaints() { fw4 print 2>&1 >/dev/null | sed 's/\\x1b\\[[0-9;]*m//g' | "
    "grep -v 'is disabled' | sort -u; }; "
    # lines only the second one has; grep -f with an empty file finds none
    'new_ones() { sort "$W/before" "$W/before" "$W/after" | uniq -u; }; '
)
# Back to the old rules. An undo wrote the file, a change did not. A file that
# somebody else saved meanwhile stays: only what is not saved is dropped.
_REVERT: Final = (
    f"revert() {{ R={STATE_REVERTED}; "
    'if [ -e "$W/restore" ]; then '
    '[ "$(sum "$F")" != "$(cat "$W/tried")" ] || cat "$W/old" >"$F"; '
    "else uci -q revert firewall; fi; "
    '[ -z "$(uci -q changes firewall)" ] || '
    f"R={STATE_REVERT_FAILED}; "
    f"fw4 -q reload >/dev/null 2>&1 || R={STATE_REVERT_FAILED}; "
    'echo "$R" >"$W/result"; }; '
)


def read_command() -> str:
    """Everything a preview needs. Changes nothing."""
    return (
        _HEAD + 'say state "$(state)"; say md5 "$(sum "$F")"; '
        "C=${SSH_CONNECTION:-$SSH_CLIENT}; set -- $C; "
        # dropbear writes IPv4 clients as ::ffff:192.0.2.1 on some versions
        'A=${1#::ffff:}; say client "$A"; say sshport "${4:-$3}"; '
        # the device the answers to Home Assistant leave by
        'say device "$(ip route get "$A" 2>/dev/null | '
        "sed -n '1s/.* dev \\([^ ]*\\).*/\\1/p')\"; "
        "running && say running yes || say running no; "
        '[ -z "$(uci -q changes firewall)" ] && say unsaved no || say unsaved yes; '
        "say part show; uci -X show firewall; "
        'say part file; cat "$F"; echo; say part end; say ok'
    )


def apply_command(md5: str, *, restore: bool = False, window_s: int = WINDOW_S) -> str:
    """Try a change; standard input: ``uci batch`` lines, or the old file.

    ``md5``: checksum of the file the change was made for.
    """
    if not _MD5.fullmatch(md5):
        raise ValueError("not a checksum")
    if restore:
        load = 'touch "$W/restore"; cat "$W/new" >"$F"; sum "$F" >"$W/tried"; '
        undo = 'cat "$W/old" >"$F"; '
    else:
        load = 'uci -q batch <"$W/new" >/dev/null; '
        undo = "uci -q revert firewall; "
    return (
        _HEAD
        + _COMPLAINTS
        + _REVERT
        + f'[ "$(state)" != {STATE_APPLIED} ] || fail busy; '
        + '[ -z "$(uci -q changes firewall)" ] || fail unsaved_changes; '
        + f'[ "$(sum "$F")" = {md5} ] || fail config_changed; '
        "running || fail not_running; "
        'rm -rf "$W"; mkdir "$W" || fail not_written; '
        'cat >"$W/new"; [ -s "$W/new" ] && cat "$F" >"$W/old" && '
        '[ "$(sum "$W/old")" = "$(sum "$F")" ] || '
        '{ rm -rf "$W"; fail not_written; }; '
        'complaints >"$W/before"; ' + load + 'complaints >"$W/after"; '
        'if ! fw4 -q check || [ -n "$(new_ones)" ]; then '
        + undo
        + 'rm -rf "$W"; fail bad_rules; fi; '
        'mkdir "$W/applied"; '
        # the answer leaves first, then the rules change
        "(sleep 1; fw4 -q reload; n=0; "
        f'while [ "$n" -lt {int(window_s)} ]; do '
        '[ -d "$W/decided" ] && exit 0; sleep 1; n=$((n+1)); done; '
        'mkdir "$W/decided" 2>/dev/null && revert) </dev/null >/dev/null 2>&1 & '
        "say ok"
    )


def status_command() -> str:
    """Where it stands, and the configuration in force."""
    return (
        _HEAD + 'say state "$(state)"; say md5 "$(sum "$F")"; '
        "say part show; uci -X show firewall; say part end; say ok"
    )


def confirm_command() -> str:
    """Everything works: save it. Refused once the router went back."""
    return (
        _HEAD
        + _REVERT
        + f'[ "$(state)" = {STATE_CONFIRMED} ] && '
        + '{ say md5 "$(sum "$F")"; say ok; exit 0; }; '
        + f'[ "$(state)" = {STATE_APPLIED} ] || fail not_applied; '
        'mkdir "$W/decided" 2>/dev/null || fail not_applied; '
        'if [ ! -e "$W/restore" ]; then '
        # somebody saved another change meanwhile: never mix the two
        '[ "$(sum "$F")" = "$(sum "$W/old")" ] || { revert; fail config_changed; }; '
        'uci -q commit firewall; [ -z "$(uci -q changes firewall)" ] || '
        "{ revert; fail not_saved; }; fi; sync; "
        f'echo {STATE_CONFIRMED} >"$W/result"; rm -f "$W/new"; '
        'say md5 "$(sum "$F")"; say ok'
    )


def cancel_command() -> str:
    """Take the change back now."""
    return (
        _HEAD + _REVERT + f'[ "$(state)" != {STATE_APPLIED} ] || '
        '{ mkdir "$W/decided" 2>/dev/null && revert; }; '
        'say state "$(state)"; say ok'
    )
