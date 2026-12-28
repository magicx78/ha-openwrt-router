"""Replace a broken router: the shell commands on the new one, and their answers.

Nobody can be locked out (docs/replace-router.md):

* ``read`` lists the configuration and the hardware. Nothing changes.
* ``arm`` stores the new files beside the running configuration, with a copy
  of the present one, and checks that uci can read them.
* ``apply`` puts them in place and **restarts the router**. A small start
  script comes with them: unless ``confirm`` arrives within :data:`WINDOW_S`
  seconds after a start, the router takes the copy back and restarts again,
  whatever happened to Home Assistant or the network. A power cut in between
  only starts the time again.
* ``confirm`` removes the start script. The copy stays, so ``undo`` can bring
  the router back to the state before, until ``forget``.

The files hold passwords. They travel on standard input as a tar archive,
never in a command, and only root may read the working directory.

Every command but ``read`` prints lines ``HA_RR <key> <value>``. ``read``
prints ``HA_RR file <name> <bytes>`` followed by exactly that many bytes.
Standard library only and no import from this package:
``scripts/openwrt_vm_replace_test.py`` runs the same commands on OpenWrt.
"""

from __future__ import annotations

import hashlib
import io
import re
import tarfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

REPLY: Final = "HA_RR"
WORK_DIR: Final = "/etc/ha-router-replace"
GUARD: Final = "/etc/init.d/ha-router-replace"
_LINK: Final = "/etc/rc.d/S99ha-router-replace"
# How long after its start the router waits for the confirmation.
WINDOW_S: Final = 420

STATE_NONE: Final = "none"
STATE_ARMED: Final = "armed"
STATE_APPLIED: Final = "applied"
STATE_CONFIRMED: Final = "confirmed"
STATE_REVERTED: Final = "reverted"

_CONFIG: Final = re.compile(r"[A-Za-z0-9_-]{1,64}")
BOARD: Final = "@board"


@dataclass(frozen=True, slots=True)
class Reply:
    """The lines of one command; ``error`` is a fixed code of this module."""

    values: dict[str, str]
    # config name -> content; only of ``read``. Never logged.
    files: dict[str, bytes] = field(default_factory=dict, repr=False)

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
        """Where the replacement stands on this router."""
        return self.values.get("state", STATE_NONE)


def parse_output(output: bytes) -> Reply:
    """Read an answer. A file that was cut off makes the answer worthless."""
    values: dict[str, str] = {}
    files: dict[str, bytes] = {}
    at = 0
    while at < len(output):
        end = output.find(b"\n", at)
        end = len(output) if end < 0 else end
        words = output[at:end].decode(errors="replace").split()
        at = end + 1
        if len(words) < 2 or words[0] != REPLY:
            continue
        if words[1] == "file":
            if len(words) != 4 or not words[3].isdigit():
                return Reply({})
            size = int(words[3])
            if at + size > len(output):
                return Reply({})
            files[words[2]] = output[at : at + size]
            at += size
        else:
            values.setdefault(words[1], " ".join(words[2:]))
    return Reply(values, files)


def pack(files: Mapping[str, str]) -> bytes:
    """Standard input of :func:`arm_command`."""
    return _tar({name: (text.encode(), 0o600) for name, text in files.items()}, "")


def start_archive(path: str, script: str) -> bytes:
    """The start file: a backup the web page of OpenWrt restores."""
    return _tar({path: (script.encode(), 0o755)}, "gz")


def _tar(files: Mapping[str, tuple[bytes, int]], compression: str) -> bytes:
    buffer = io.BytesIO()
    mode = "w:gz" if compression else "w"
    with tarfile.open(fileobj=buffer, mode=mode, format=tarfile.USTAR_FORMAT) as tar:
        for name, (data, rights) in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), rights
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


_HEAD: Final = (
    f"W={WORK_DIR}; umask 077; "
    f'say() {{ echo "{REPLY} $*"; }}; '
    'fail() { say "error $1"; exit 0; }; '
    '[ "$(id -u)" = 0 ] || fail not_root; '
    'state() { if [ -s "$W/state" ]; then cat "$W/state"; '
    f"else echo {STATE_NONE}; fi; }}; "
    # The word is replaced in one step: a power cut leaves the old or the new one.
    'mark() { echo "$1" >"$W/state.new" && mv "$W/state.new" "$W/state"; sync; }; '
)
# Runs at every start of the router until somebody confirms.
_GUARD_SCRIPT: Final = """#!/bin/sh /etc/rc.common
START=99
start() {
	W=@W@
	rmdir "$W/decided" 2>/dev/null
	[ "$(cat "$W/state" 2>/dev/null)" = applied ] || return 0
	(
		sleep @WINDOW@
		mkdir "$W/decided" 2>/dev/null || exit 0
		# Confirmed or taken back while this slept: nothing to do any more.
		if [ "$(cat "$W/state" 2>/dev/null)" != applied ]; then
			rmdir "$W/decided"
			exit 0
		fi
		cp -p "$W"/before/* /etc/config/ && sync &&
			echo reverted >"$W/state.new" && mv "$W/state.new" "$W/state"
		rmdir "$W/decided"
		rm -f @LINK@ @GUARD@
		sync
		reboot
	) </dev/null >/dev/null 2>&1 &
}
"""
_RESTART: Final = "(sleep 2; sync; reboot) </dev/null >/dev/null 2>&1 & "


def read_command() -> str:
    """Hardware and configuration of the router. Changes nothing."""
    return (
        _HEAD + "for c in uci ubus jsonfilter tar sha256sum; do "
        'command -v "$c" >/dev/null || fail no_tools; done; '
        "[ -s /etc/board.json ] || fail no_tools; "
        'say state "$(state)"; '
        '[ -z "$(uci -q changes)" ] || fail unsaved_changes; '
        "say release \"$(ubus call system board | jsonfilter -q -e '@.release.version')\"; "
        "say protos $(ubus call network get_proto_handlers | "
        'sed -n \'s/^\t"\\([^"]*\\)": {.*/\\1/p\'); '
        "F=; wpa_supplicant -vmesh >/dev/null 2>&1 && F=mesh; "
        'hostapd -vsae >/dev/null 2>&1 && F="$F sae"; say features $F; '
        'send() { say file "$1" "$(wc -c <"$2" | tr -d " ")"; cat "$2"; }; '
        f"send {BOARD} /etc/board.json; "
        'for f in /etc/config/*; do [ -f "$f" ] && send "${f##*/}" "$f"; done; '
        "echo; say ok"
    )


def digest(data: bytes) -> str:
    """The checksum the router compares before it accepts a change."""
    return hashlib.sha256(data).hexdigest()


def arm_command(expected: Mapping[str, str]) -> str:
    """Prepare; standard input is :func:`pack`. ``expected``: name -> checksum.

    The checksums are those of the configuration the preview was made from. If
    somebody changed it since, nothing is done.
    """
    for name, checksum in expected.items():
        if not _CONFIG.fullmatch(name) or not re.fullmatch(r"[0-9a-f]{64}", checksum):
            raise ValueError("not a config")
    if not expected:
        raise ValueError("nothing to do")
    checks = "".join(
        f'[ "$(sha256sum </etc/config/{name} | cut -c1-64)" = {checksum} ] '
        "|| fail config_changed; "
        for name, checksum in expected.items()
    )
    names = " ".join(expected)
    return (
        _HEAD + f'[ "$(state)" != {STATE_APPLIED} ] || fail busy; '
        '[ -z "$(uci -q changes)" ] || fail unsaved_changes; '
        + checks
        + 'rm -rf "$W"; '
        'bad() { rm -rf "$W"; fail "$1"; }; '
        'mkdir "$W" "$W/new" "$W/before" || bad not_written; '
        'tar -xf - -C "$W/new" || bad not_written; '
        f"for n in {names}; do "
        '[ -s "$W/new/$n" ] || bad not_written; '
        'uci -q -c "$W/new" show "$n" >/dev/null || bad bad_config; '
        'cp -p "/etc/config/$n" "$W/before/$n" && '
        'cmp -s "/etc/config/$n" "$W/before/$n" || bad not_written; done; '
        f"mark {STATE_ARMED}; say ok"
    )


def apply_command(window_s: int = WINDOW_S) -> str:
    """Put the files in place and restart, with the way back prepared."""
    script = (
        _GUARD_SCRIPT.replace("@W@", WORK_DIR)
        .replace("@WINDOW@", str(int(window_s)))
        .replace("@LINK@", _LINK)
        .replace("@GUARD@", GUARD)
    )
    return (
        _HEAD + f'[ "$(state)" = {STATE_ARMED} ] || fail not_armed; '
        f"cat >{GUARD} <<'HA_END'\n{script}HA_END\n"
        f"chmod 755 {GUARD} && ln -sf ../init.d/ha-router-replace {_LINK} && "
        f"[ -s {GUARD} ] && [ -e {_LINK} ] || "
        f"{{ rm -f {GUARD} {_LINK}; fail not_written; }}; "
        # From here on every start of the router counts down to the way back.
        f"mark {STATE_APPLIED}; "
        'for f in "$W"/new/*; do n="${f##*/}"; cat "$f" >"/etc/config/$n" && '
        'cmp -s "$f" "/etc/config/$n" || '
        f'{{ cp -p "$W"/before/* /etc/config/; mark {STATE_REVERTED}; '
        f"rm -f {GUARD} {_LINK}; fail not_written; }}; done; "
        'rm -rf "$W/new"; ' + _RESTART + "say ok"
    )


def status_command() -> str:
    """Where it stands, how long the router runs and how many Wi-Fis send."""
    return (
        _HEAD + 'say state "$(state)"; say uptime "$(cut -d. -f1 /proc/uptime)"; '
        "n=0; for h in $(ubus list 'hostapd.*' 2>/dev/null); do "
        'case "$(ubus call "$h" get_status 2>/dev/null | jsonfilter -q -e \'@.status\')" in '
        "ENABLED|DFS) n=$((n+1));; esac; done; say wifi $n; say ok"
    )


def confirm_command() -> str:
    """Everything works: keep it. Refused once the router goes back."""
    return (
        _HEAD + f'[ "$(state)" = {STATE_CONFIRMED} ] && {{ say ok; exit 0; }}; '
        f'[ "$(state)" = {STATE_APPLIED} ] || fail not_applied; '
        'mkdir "$W/decided" 2>/dev/null || fail not_applied; '
        f'mark {STATE_CONFIRMED}; rmdir "$W/decided"; rm -f {_LINK} {GUARD}; '
        "sync; say ok"
    )


def undo_command() -> str:
    """Back to the state before, now. Restarts the router if it was changed."""
    return (
        _HEAD + f'case "$(state)" in {STATE_ARMED}) rm -rf "$W"; say ok; exit 0;; '
        f"{STATE_APPLIED}|{STATE_CONFIRMED}) ;; "
        f"{STATE_REVERTED}) say ok; exit 0;; *) fail nothing_to_undo;; esac; "
        'mkdir "$W/decided" 2>/dev/null || fail busy; '
        'cp -p "$W"/before/* /etc/config/ || { rmdir "$W/decided"; fail not_written; }; '
        f"mark {STATE_REVERTED}; rm -f {_LINK} {GUARD}; "
        'rmdir "$W/decided"; ' + _RESTART + "say ok"
    )


def forget_command() -> str:
    """Delete the copy of the former configuration. No way back afterwards."""
    return (
        _HEAD + f'[ "$(state)" != {STATE_APPLIED} ] || fail busy; '
        'rm -rf "$W"; sync; say ok'
    )
