"""Firmware update: the shell commands on the router and how to read them.

The update itself is done by OpenWrt's own tool ``owut`` (part of the official
images since 25.12, but not of those for devices with little flash; there
:func:`prepare_command` installs it): it asks the official build server for an image with the
packages this router has, downloads it and checks its SHA-256. ``sysupgrade``
then checks that the image fits the device and keeps the settings. Nothing
here forces anything: no ``-F``, no ``--force``, never ``-n``.

Every command prints lines ``HA_FW <key> <value>``; anything else is ignored.
Standard library only and no import from this package:
``scripts/openwrt_vm_firmware_test.py`` runs the same commands on OpenWrt.
"""

from __future__ import annotations

import json
import re
import shlex
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

REPLY: Final = "HA_FW"
IMAGE: Final = "/tmp/ha-firmware.bin"
_WORK: Final = "/tmp/ha-firmware"  # .log, .rc, .out, .lock
_KEEP_LIST: Final = "/lib/upgrade/keep.d/ha-openwrt-router"
# Files of this integration outside /etc: sysupgrade would drop them, and
# without the rights file Home Assistant could no longer read the router.
OWN_FILES: Final = (
    "/usr/share/rpcd/acl.d/ha-openwrt-router.json",
    "/usr/share/rpcd/acl.d/ha-openwrt-pause.json",
    "/usr/libexec/rpcd/ha_openwrt_pause",
)
# Copies the system writes itself with every change of a password or a user.
_REWRITTEN: Final = ("/etc/passwd-", "/etc/shadow-", "/etc/group-")
# The image is kept in memory (/tmp) until it is written.
MIN_FREE_KB: Final = 32 * 1024
# Only for a router its owner accepted the risk for (64 MB of memory): the image
# of such a device is about 7 MB, sysupgrade stops the services before writing.
MIN_FREE_SMALL_KB: Final = 16 * 1024
MAX_LOST_FILES: Final = 50
# owut and what it needs take far less; the rest stays free for the settings.
MIN_FLASH_KB: Final = 1024
_LOG_BYTES: Final = 3000

_VERSION: Final = re.compile(r"\d{2}\.\d{2}\.\d{1,3}(-rc\d{1,3})?")
_PACKAGE: Final = re.compile(r"[A-Za-z0-9_.+-]{1,128}")


@dataclass(frozen=True, slots=True)
class Reply:
    """The lines of one command; ``error`` is a fixed code of this module."""

    values: Mapping[str, str]
    lost: tuple[str, ...] = ()
    packages: frozenset[str] | None = None
    log: str = ""

    @property
    def error(self) -> str | None:
        """Why the router refused, or None."""
        return self.values.get("error")


def parse_output(output: str | bytes) -> Reply:
    """Read a command's output; unknown lines are dropped."""
    text = output if isinstance(output, str) else output.decode(errors="replace")
    values: dict[str, str] = {}
    lost: list[str] = []
    log: list[str] = []
    packages: frozenset[str] | None = None
    for line in text.splitlines():
        mark, _, rest = line.partition(" ")
        key, _, value = rest.partition(" ")
        if mark != REPLY or not key:
            continue
        if key == "lost":
            lost.append(value.strip())
        elif key == "log":
            log.append(value)
        elif key == "packages":
            packages = _packages(value)
        else:
            values.setdefault(key, value.strip())
    return Reply(values, tuple(lost), packages, "\n".join(log))


def _packages(raw: str) -> frozenset[str] | None:
    try:
        found = json.loads(raw).get("packages")
    except (ValueError, AttributeError):
        return None
    if not isinstance(found, dict) or not found:
        return None
    return frozenset(n for n in found if _PACKAGE.fullmatch(str(n)))


def _release(version: Any) -> str:
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise ValueError("not a release number")
    return version


_HEAD: Final = (
    f"I={IMAGE}; W={_WORK}; K={_KEEP_LIST}; "
    f'say() {{ echo "{REPLY} $*"; }}; '
    'fail() { say "error $1"; exit 0; }; '
    f'tail_log() {{ tail -c {_LOG_BYTES} "$1" 2>/dev/null | tr -d "\\r" | '
    f'sed "s/^/{REPLY} log /"; }}; '
    '[ "$(id -u)" = 0 ] || fail not_root; '
)
_STATE: Final = (
    "(. /etc/openwrt_release; say version $DISTRIB_RELEASE; "
    "say target $DISTRIB_TARGET); "
    "say boot $(cat /proc/sys/kernel/random/boot_id); "
)


def state_command() -> str:
    """Version, start of the system and installed packages; reads only."""
    return (
        _HEAD + _STATE + '[ -s "$W.failed" ] && say sysupgrade $(cat "$W.failed"); '
        "say packages $(ubus call rpc-sys packagelist '{\"all\":false}' "
        "2>/dev/null | tr -d '\\n\\t'); say ok"
    )


def check_command(version: str) -> str:
    """May this router be updated to ``version``? Changes nothing.

    ``owut check`` compares every installed package with the new release.
    ``lost`` names files somebody put on the router that an update drops.
    """
    to = _release(version)
    return (
        _HEAD
        + _STATE
        + "command -v owut >/dev/null && command -v sysupgrade >/dev/null "
        "|| fail no_owut; "
        "say free $(df -k /tmp | awk 'END{print $4}'); "
        "say memory $(awk '/^MemAvailable/{print $2}' /proc/meminfo); "
        "if [ -d /overlay/upper/etc ]; then "
        "{ sysupgrade -l 2>/dev/null; "
        f"printf '%s\\n' {' '.join(OWN_FILES)} {' '.join(_REWRITTEN)}; }} "
        '>"$W.keep"; '
        'sysupgrade -u -o -l 2>/dev/null | grep -vxFf "$W.keep" >"$W.all"; '
        # Files of a package come back with it ("/": an empty list matches all).
        # Those somebody changed do not; sysupgrade never names them.
        'echo / >"$W.pkg"; : >"$W.mod"; : >"$W.svc"; if command -v apk >/dev/null; then '
        'tr "\\n" "\\0" <"$W.all" | xargs -0 -r apk info --who-owns 2>/dev/null | '
        "sed -n 's# is owned by .*##p' | sed 's#^/*#/#' >>\"$W.pkg\"; "
        "apk audit --full 2>/dev/null | sed -n 's#^U /*#/#p' | "
        'grep -vxFf "$W.keep" >"$W.mod"; '
        # A service of one's own stays when it is in /etc/sysupgrade.conf, but
        # the link that starts it at boot does not come back.
        "for L in /etc/rc.d/S*; do S=/etc/init.d/${L##*/S??}; "
        'grep -qxF "$S" "$W.keep" && ! grep -qxF "$L" "$W.keep" && '
        '! apk info --who-owns "$S" 2>/dev/null | grep -q " is owned by " && '
        'echo "$L"; done >"$W.svc"; fi; '
        '{ cat "$W.svc"; { grep -vxFf "$W.pkg" "$W.all"; cat "$W.mod"; } | sort -u | '
        "grep -v -e '^/etc/rc.d/' -e '^/usr/lib/opkg' -e '^/lib/apk/' "
        "-e '^/etc/apk/'; } | "
        f'head -n {MAX_LOST_FILES} | sed "s/^/{REPLY} lost /"; '
        'rm -f "$W.keep" "$W.all" "$W.pkg" "$W.mod" "$W.svc"; fi; '
        f'owut check --version-to {to} >"$W.out" 2>&1; R=$?; '
        'tail_log "$W.out"; grep -q "were downgraded" "$W.out" && D=1; '
        'rm -f "$W.out"; [ "$R" = 0 ] || fail check_failed; '
        '[ -z "$D" ] || fail downgrade; say ok'
    )


def prepare_command() -> str:
    """Install ``owut`` from the router's own package sources.

    Only adds packages: refused when apk would also upgrade, replace or
    remove one. Nothing happens when ``owut`` is there already.
    """
    return (
        _HEAD + "command -v owut >/dev/null && { say ok; exit 0; }; "
        "command -v apk >/dev/null || fail no_owut; "
        "D=/overlay; [ -d $D/upper ] || D=/; "
        "say flash $(df -k $D | awk 'END{print $4}'); "
        f"[ \"$(df -k $D | awk 'END{{print $4}}')\" -ge {MIN_FLASH_KB} ] "
        "|| fail no_flash; "
        'bad() { tail_log "$W.out"; rm -f "$W.out"; fail "$1"; }; '
        'apk update >"$W.out" 2>&1 || bad owut_failed; '
        'apk add --simulate owut >"$W.out" 2>&1 || bad owut_failed; '
        "grep -qE 'Upgrading|Downgrading|Purging|Replacing|Reinstalling' "
        '"$W.out" && bad owut_changes; '
        'apk add owut >"$W.out" 2>&1 || bad owut_failed; '
        "command -v owut >/dev/null || bad owut_failed; "
        'tail_log "$W.out"; rm -f "$W.out"; say ok'
    )


def download_command(version: str) -> str:
    """Start building and downloading in the background; see the next one."""
    to = _release(version)
    return (
        _HEAD
        + '[ -e "$W.lock" ] && kill -0 "$(cat "$W.lock")" 2>/dev/null && fail busy; '
        'rm -f "$W".* "$W"-*; '
        f'(owut download --version-to {to} --image "$I" >"$W.log" 2>&1; '
        'echo $? >"$W.rc"; rm -f "$W.lock") </dev/null >/dev/null 2>&1 & '
        'echo $! >"$W.lock"; say ok'
    )


def download_status_command() -> str:
    """``state``: running, done or failed (with the end of owut's output)."""
    return (
        _HEAD + 'if [ ! -e "$W.rc" ]; then '
        '[ -e "$W.lock" ] && kill -0 "$(cat "$W.lock")" 2>/dev/null '
        "&& say state running || say state failed; "
        'elif [ "$(cat "$W.rc")" = 0 ] && [ -s "$I" ]; then '
        'say size $(wc -c <"$I"); say sha256 $(sha256sum "$I" | cut -d\' \' -f1); '
        "say state done; else say state failed; fi; "
        'tail_log "$W.log"; say ok'
    )


def install_command(installed: str) -> str:
    """Check the image once more, then write it. The router restarts.

    Refused when the router no longer runs ``installed``. ``owut verify``
    compares the SHA-256 of the build server and runs ``sysupgrade --test``
    (right device, readable image).
    """
    old = _release(installed)
    keep = " ".join(shlex.quote(path) for path in OWN_FILES)
    return (
        _HEAD
        + _STATE
        + f'[ "$(. /etc/openwrt_release; echo $DISTRIB_RELEASE)" = {old} ] '
        "|| fail version_changed; "
        '[ -s "$I" ] || fail no_image; '
        'owut verify --image "$I" >"$W.out" 2>&1 || '
        '{ tail_log "$W.out"; rm -f "$I"; fail bad_image; }; '
        f'printf "%s\\n" {keep} >"$K" || fail not_written; '
        'rm -f "$W.failed"; sync; '
        '(sleep 3; sysupgrade "$I"; echo $? >"$W.failed"; rm -f "$K") '
        "</dev/null >/dev/null 2>&1 & "
        "say ok"
    )


def cleanup_command() -> str:
    """Remove the image and the working files (nothing was written)."""
    return (
        _HEAD + 'if [ -e "$W.lock" ]; then P=$(cat "$W.lock"); '
        'kill "$P" $(pgrep -P "$P") 2>/dev/null; fi; '
        'rm -f "$W".* "$W"-* "$K"; say ok'
    )
