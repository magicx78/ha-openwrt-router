"""Wi-Fi password: the shell commands on the router and how to read them.

The change is made so that nobody can be locked out (docs/wifi-password.md):

* ``arm`` writes the old and the new value to a private directory in memory
  (``/tmp``); the Wi-Fi does not change. It also notes which access points
  send now: only those are looked at and, if need be, restarted afterwards.
  One that is switched on but still starting is waited for (:data:`READY_S`);
  if it does not get ready, ``arm`` refuses with ``wifi_starting`` and leaves
  nothing behind. So it does, with ``wifi_unclear``, when the router does not
  say where one stands. Only what is proven to be off on purpose is left out.
* ``apply`` sets the new password **without saving it** and starts a watchdog
  on the router. Unless ``confirm`` arrives within :data:`WINDOW_S` seconds
  the router goes back to the old password by itself, also when Home
  Assistant, the network or a radio link is gone. A restart of the router
  within that time drops the change, too, because nothing is saved yet.
* ``confirm`` saves it, ``cancel`` takes it back at once.

The network name and the password travel on standard input, never in the
command: a command line is visible in the process list and in SSH logs.
No output line ever holds one of them.

Every command prints lines ``HA_WP <key> <value>``; anything else is ignored.
Standard library only and no import from this package:
``scripts/openwrt_vm_wifi_password_test.py`` runs the same commands on OpenWrt.
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

REPLY: Final = "HA_WP"
WORK_DIR: Final = "/tmp/ha-wifi-password"
# How long the router waits for the confirmation before it goes back.
WINDOW_S: Final = 240

STATE_NONE: Final = "none"
STATE_ARMED: Final = "armed"
STATE_APPLIED: Final = "applied"
STATE_CONFIRMED: Final = "confirmed"
STATE_REVERTED: Final = "reverted"
STATE_REVERT_FAILED: Final = "revert_failed"

_SECTION: Final = re.compile(r"[A-Za-z0-9_]{1,64}|@wifi-iface\[\d{1,3}\]")
# What a WPA passphrase may be; also what the web interface of OpenWrt takes.
_PASSWORD: Final = re.compile(r"[\x20-\x7e]{8,63}")


@dataclass(frozen=True, slots=True)
class RadioState:
    """One access point of the network after the change."""

    status: str  # hostapd's word: ENABLED, DFS, ..., or "gone", "silent"
    new_key: bool


@dataclass(frozen=True, slots=True)
class Reply:
    """The lines of one command; ``error`` is a fixed code of this module."""

    values: dict[str, str]
    radios: tuple[RadioState, ...] = ()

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
        """Where the change stands on this router."""
        return self.values.get("state", STATE_NONE)

    @property
    def watched(self) -> int:
        """After ``arm``: how many access points the router looks after."""
        value = self.values.get("watched", "")
        return int(value) if value.isdecimal() else 0

    @property
    def on_air(self) -> bool:
        """Every access point that was on before sends with the new password.

        A radio on a radar channel first has to listen (state ``DFS``); that
        is no failure, its settings are accepted.
        """
        return all(r.new_key and r.status in ("ENABLED", "DFS") for r in self.radios)


def valid_password(value: object) -> bool:
    """8 to 63 printable ASCII characters (WPA2 and WPA3 passphrase)."""
    return isinstance(value, str) and _PASSWORD.fullmatch(value) is not None


def parse_output(output: str) -> Reply:
    """Read a command's output; unknown lines are dropped."""
    values: dict[str, str] = {}
    radios: list[RadioState] = []
    for line in output.splitlines():
        match line.split():
            case [mark, "radio", status, new_key] if mark == REPLY:
                radios.append(RadioState(status, new_key == "yes"))
            case [mark, key, *rest] if mark == REPLY:
                values.setdefault(key, " ".join(rest))
    return Reply(values, tuple(radios))


def secret_input(ssid: str, password: str) -> bytes:
    """Standard input of :func:`arm_command`: two lines."""
    if not valid_password(password):
        raise ValueError("not a Wi-Fi password")
    if not ssid or "\n" in ssid or "\0" in ssid:
        raise ValueError("not a network name")
    return f"{ssid}\n{password}\n".encode()


_HEAD: Final = (
    f"W={WORK_DIR}; umask 077; "
    f'say() {{ echo "{REPLY} $*"; }}; '
    'fail() { say "error $1"; exit 0; }; '
    '[ "$(id -u)" = 0 ] || fail not_root; '
    # none, armed, applied, confirmed, reverted
    'state() { if [ -s "$W/result" ]; then cat "$W/result"; '
    f'elif [ -d "$W/applied" ]; then echo {STATE_APPLIED}; '
    f'elif [ -s "$W/new" ]; then echo {STATE_ARMED}; '
    f"else echo {STATE_NONE}; fi; }}; "
)
_FORGET: Final = 'rm -f "$W/new" "$W/old" "$W/key" "$W/before"'
# Back to the old values. If somebody saved the wireless settings meanwhile
# the new password was saved with them: then the old one is saved again.
# ``uci batch`` never reports an error, so the values are read back.
_REVERT: Final = (
    "revert() { uci -q revert wireless; "
    'uci -q batch <"$W/old"; uci -q commit wireless; wifi reload; '
    f"R={STATE_REVERTED}; while IFS= read -r v <&3 && read -r n <&4; do "
    '[ "$(uci -q get "wireless.$n.key")" = "$v" ] || '
    f'R={STATE_REVERT_FAILED}; done 3<"$W/before" 4<"$W/sections"; '
    f'echo "$R" >"$W/result"; {_FORGET}; '
    "cure </dev/null >/dev/null 2>&1 & }; "
)
# hostapd's state of one interface; "gone" when it does not run, "silent" when
# hostapd believes in it but the radio does not send (no channel). OpenWrt
# 25.12.7 leaves an access point like that when only its password changed and
# a mesh link shares the radio; hostapd still says ENABLED.
_STATUS_OF: Final = (
    "sends() { if command -v iw >/dev/null; then "
    'iw dev "$1" info 2>/dev/null | grep -q "channel [1-9]"; fi; }; '
    'status_of() { s_=$(ubus -t 3 call "hostapd.$1" get_status 2>/dev/null | '
    "jsonfilter -q -e '@.status'); "
    '[ "$s_" = ENABLED ] && ! sends "$1" && s_=silent; echo "${s_:-gone}"; }; '
    # interface of a section (its internal name)
    "ifname_of() { ubus call network.wireless status 2>/dev/null | "
    'jsonfilter -q -e "@.*.interfaces[@.section=\\"$1\\"].ifname"; }; '
)
# How long ``arm`` waits for an access point that is still starting. The whole
# command has to end well inside the 25 seconds of one SSH call.
READY_S: Final = 12
# No new question to the router later than this; one takes up to 3 seconds.
_ASK_UNTIL_S: Final = READY_S + 4
# Where an access point stands before the change, from one answer of netifd
# (``r_``) for all of them: 0 it sends (or listens for radar), 1 it is off on
# purpose, 2 it should send and does not yet, 3 the router does not say.
# Only a positive proof counts as "off on purpose": the section or its radio is
# disabled in the settings, the radio was taken down by hand (``autostart``
# false; a reload does not start it), or netifd left the interface out because
# every network it belongs to was taken down. A missing answer or a missing
# field proves nothing. A radio that gave up is not off, either: the reload of
# the change starts it again (seen on OpenWrt 25.12.7).
_READY: Final = (
    'is_on() { case "$1" in true|1|on|yes|enabled) return 0;; esac; return 1; }; '
    "idle() { o_=1; "
    'for w_ in $(uci -q get "wireless.$1.network"); do o_=0; '
    "a_=$(ubus -t 3 call network.interface status "
    '"{\\"interface\\":\\"$w_\\"}" 2>/dev/null | jsonfilter -q -e @.autostart); '
    '[ "$a_" = false ] || return 1; done; return "$o_"; }; '
    'ready() { is_on "$(uci -q get "wireless.$1.disabled")" && return 1; '
    'd_=$(uci -q get "wireless.$1.device"); [ -n "$d_" ] || return 3; '
    'is_on "$(uci -q get "wireless.$d_.disabled")" && return 1; '
    '[ -n "$r_" ] || return 3; '
    'of() { echo "$r_" | jsonfilter -q -e "@[\\"$d_\\"].$1"; }; '
    'u_=$(of up); [ -n "$u_" ] || return 3; '
    '[ "$(of autostart)" = false ] && return 1; '
    # the settings say "on" (see above): saved, but not loaded yet
    'is_on "$(of disabled)" && return 2; '
    'is_on "$(of pending)" && return 2; is_on "$u_" || return 2; '
    'i_=$(echo "$r_" | jsonfilter -q -e '
    '"@.*.interfaces[@.section=\\"$1\\"].ifname"); '
    '[ -n "$i_" ] || { idle "$1" && return 1; return 3; }; '
    'case "$(status_of "$i_")" in ENABLED|DFS) return 0;; esac; return 2; }; '
    # one look at everything in "wait"; what is not settled stays there
    'look() { rm -f "$W/unclear"; : >"$W/still"; '
    "r_=$(ubus -t 3 call network.wireless status 2>/dev/null); "
    "while read -r n; do "
    f'if [ $(($(date +%s) - t0)) -lt {_ASK_UNTIL_S} ]; then ready "$n"; c_=$?; '
    'else c_=3; fi; case "$c_" in 0) echo "$n" >>"$W/up";; '
    '1) echo "$n" >>"$W/off";; 2) echo "$n" >>"$W/still";; '
    '*) echo "$n" >>"$W/still"; : >"$W/unclear";; esac; '
    'done <"$W/wait"; mv "$W/still" "$W/wait"; }; '
    'count() { if [ -f "$1" ]; then grep -c . "$1"; else echo 0; fi; }; '
)
# Restart a radio with a silent access point; a mesh on it is back in seconds.
# Silent for a moment is normal while a radio starts, so it is seen twice.
_CURE: Final = (
    'silent() { while read -r c; do i=$(ifname_of "$c"); '
    '[ "$(status_of "${i:-none}")" = silent ] && '
    'uci -q get "wireless.$c.device"; done <"$W/up" | sort -u; }; '
    'cure() { for t in 1 2 3; do sleep 6; a=$(silent); [ -n "$a" ] || continue; '
    'sleep 5; for d in $(silent); do case "$a" in *"$d"*) wifi up "$d";; '
    "esac; done; sleep 6; done; }; "
)


def wake_command() -> str:
    """Restart a radio whose access point stays silent; returns at once.

    Sent right before a Wi-Fi network is switched on or off on a router with a
    mesh: it then watches on the router for about half a minute (up to two
    if it has to restart a radio), also when the router is reached over that
    very mesh. Changes no setting.
    """
    return (
        _STATUS_OF + _CURE + "W=$(mktemp -d /tmp/ha-wifi-wake.XXXXXX) || exit 1; "
        "uci -q -X show wireless | "
        "sed -n 's/^wireless\\.\\([^.=]*\\)=wifi-iface$/\\1/p' >\"$W/up\"; "
        '(cure; cure; rm -rf "$W") </dev/null >/dev/null 2>&1 &'
    )


def probe_command() -> str:
    """Can the password be changed here? Changes nothing."""
    return (
        _HEAD + 'say state "$(state)"; '
        "for c in uci wifi ubus jsonfilter; do "
        'command -v "$c" >/dev/null || fail no_tools; done; '
        '[ -z "$(uci -q changes wireless)" ] || [ "$(state)" = applied ] '
        "|| fail unsaved_changes; say ok"
    )


def arm_command(sections: Iterable[str]) -> str:
    """Prepare; standard input is :func:`secret_input`.

    Every section is checked once more: an access point of exactly this
    network, not a link between routers. Every access point that should send
    has to send before anything changes (``wifi_starting`` otherwise, or
    ``wifi_unclear`` when the router does not say): the watch after the change
    knows only those. The answer says how many are ``watched`` and ``off``;
    together they are always all sections.
    """
    names = list(sections)
    if not names or not all(_SECTION.fullmatch(name) for name in names):
        raise ValueError("not a section name")
    listed = " ".join(shlex.quote(name) for name in names)
    return (
        _HEAD + _STATUS_OF + _READY + "IFS= read -r SSID; IFS= read -r KEY; "
        f'[ "$(state)" != {STATE_APPLIED} ] || fail busy; '
        '[ -z "$(uci -q changes wireless)" ] || fail unsaved_changes; '
        'rm -rf "$W"; mkdir "$W" || fail not_written; '
        # printf is part of the shell: the value never is an argument of a process
        "quoted() { printf '%s' \"$1\" | sed \"s/'/'\\\\\\\\''/g\"; }; "
        'bad() { rm -rf "$W"; fail "$1"; }; '
        f"for s in {listed}; do "
        "n=$(uci -q -X show \"wireless.$s\" | sed -n '1s/^wireless\\.\\([^.=]*\\)=wifi-iface$/\\1/p'); "
        '[ -n "$n" ] || bad config_changed; '
        '[ "$(uci -q get "wireless.$n.ssid")" = "$SSID" ] || bad config_changed; '
        'm=$(uci -q get "wireless.$n.mode"); [ "${m:-ap}" = ap ] || bad link; '
        'case "$(uci -q get "wireless.$n.wds")" in 1|on|yes|true|enabled) bad link;; esac; '
        'o=$(uci -q get "wireless.$n.key"); [ -n "$o" ] || bad config_changed; '
        '[ "$o" = "$KEY" ] || D=1; '
        'echo "set wireless.$n.key=\'$(quoted "$o")\'" >>"$W/old"; '
        'echo "set wireless.$n.key=\'$(quoted "$KEY")\'" >>"$W/new"; '
        'printf "%s\\n" "$o" >>"$W/before"; echo "$n" >>"$W/sections"; '
        "done; "
        # An access point that is not seen to send would not be watched
        # afterwards: wait for it, or refuse before anything changes.
        't0=$(date +%s); cp "$W/sections" "$W/wait" || bad not_written; look; '
        f'while [ -s "$W/wait" ] && [ $(($(date +%s) - t0)) -lt {READY_S} ]; do '
        "sleep 2; look; done; "
        'if [ -s "$W/wait" ]; then '
        '[ -e "$W/unclear" ] && bad wifi_unclear; bad wifi_starting; fi; '
        'u=$(count "$W/up"); o=$(count "$W/off"); '
        # nothing may fall out of the list, not even for a full memory
        f'[ "$((u + o))" = {len(names)} ] || bad not_written; '
        'rm -f "$W/wait" "$W/off" "$W/unclear"; '
        'printf "%s\\n" "$KEY" >"$W/key"; [ -s "$W/key" ] || bad not_written; '
        '[ -n "$D" ] && say changes yes || say changes no; '
        'say watched "$u"; say off "$o"; say ok'
    )


def apply_command(window_s: int = WINDOW_S) -> str:
    """Set the new password, not saved, with the watchdog behind it."""
    return (
        _HEAD
        + _STATUS_OF
        + _CURE
        + _REVERT
        + f'[ "$(state)" = {STATE_ARMED} ] || fail not_armed; '
        + 'mkdir "$W/applied" 2>/dev/null || fail busy; '
        '(sleep 2; if [ ! -d "$W/decided" ]; then '
        'uci -q batch <"$W/new"; wifi reload; cure & fi; '
        f'n=0; while [ "$n" -lt {int(window_s)} ]; do '
        '[ -d "$W/decided" ] && exit 0; sleep 1; n=$((n+1)); done; '
        'mkdir "$W/decided" 2>/dev/null && revert) </dev/null >/dev/null 2>&1 & '
        "say ok"
    )


def status_command() -> str:
    """Where it stands, and what the access points really send with."""
    return (
        _HEAD + _STATUS_OF + 'S=$(state); say state "$S"; '
        f'if [ "$S" = {STATE_APPLIED} ] && [ -s "$W/up" ]; then '
        'IFS= read -r K <"$W/key"; while read -r s; do '
        'i=$(ifname_of "$s"); k=no; if [ -n "$i" ]; then '
        # hostapd's own file: blocks that start with interface= or bss=
        'for f in /var/run/hostapd-*.conf; do [ -r "$f" ] || continue; b=; '
        'while IFS= read -r l; do case "$l" in '
        'interface=*|bss=*) b="${l#*=}";; '
        'wpa_passphrase=*|sae_password=*) [ "$b" = "$i" ] && '
        '[ "${l#*=}" = "$K" ] && k=yes;; esac; done <"$f"; done; fi; '
        'say radio "$(status_of "${i:-none}")" $k; done <"$W/up"; fi; say ok'
    )


def confirm_command() -> str:
    """Everything works: save it. Refused once the router went back."""
    return (
        _HEAD
        + _STATUS_OF
        + _CURE
        + _REVERT
        + f'[ "$(state)" = {STATE_CONFIRMED} ] && {{ say ok; exit 0; }}; '
        + f'[ "$(state)" = {STATE_APPLIED} ] || fail not_applied; '
        'mkdir "$W/decided" 2>/dev/null || fail not_applied; '
        'IFS= read -r K <"$W/key"; uci -q commit wireless; '
        'while read -r n; do [ "$(uci -q get "wireless.$n.key")" = "$K" ] || '
        '{ revert; fail not_saved; }; done <"$W/sections"; '
        f'echo {STATE_CONFIRMED} >"$W/result"; {_FORGET}; say ok'
    )


def cancel_command() -> str:
    """Take the change back now (in the background, the network may blink)."""
    return (
        _HEAD
        + _STATUS_OF
        + _CURE
        + _REVERT
        + f'case "$(state)" in {STATE_ARMED}) rm -rf "$W";; '
        + f'{STATE_APPLIED}) mkdir "$W/decided" 2>/dev/null && '
        "{ (revert) </dev/null >/dev/null 2>&1 & };; esac; say ok"
    )
