"""Internet pause per device: the two files on the gateway and how they get there.

* :data:`PLUGIN_PATH` - ``router_files/ha_openwrt_pause``;
* :data:`ACL_PATH` - an own rpcd ACL file that grants exactly the plugin's four
  methods. The integration's main ACL stays as it is.

Nothing else on the router is touched. Standard library only and no import from
this package: ``scripts/openwrt_vm_test.py`` runs the same commands on OpenWrt.
"""

from __future__ import annotations

import hashlib
import json
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

# ubus object of the plugin (the same as api.INTERNET_PAUSE_OBJECT).
_OBJECT: Final = "ha_openwrt_pause"
PLUGIN_PATH: Final = f"/usr/libexec/rpcd/{_OBJECT}"
ACL_PATH: Final = "/usr/share/rpcd/acl.d/ha-openwrt-pause.json"
# In both files. A file at these paths without it is not ours: never replaced
# and never deleted.
OWNER_MARK: Final = "openwrt_router"

PAUSE_ACL: Final[dict[str, Any]] = {
    "ha-openwrt-pause": {
        "description": "Home Assistant openwrt_router: internet pause per device",
        "read": {"ubus": {_OBJECT: ["status"]}},
        "write": {"ubus": {_OBJECT: ["pause", "resume", "clear"]}},
    }
}

# First word of every answer line.
REPLY: Final = "HA_PAUSE"


@dataclass(frozen=True, slots=True)
class RouterFiles:
    """What is written: shown to the administrator, bound to the approval."""

    plugin: str
    acl: str

    @property
    def checksum(self) -> str:
        """One checksum over both files."""
        return _sha256(f"{_sha256(self.plugin)} {_sha256(self.acl)}")


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def load_router_files() -> RouterFiles:
    """Read the plugin from the package (blocking: run in the executor)."""
    source = Path(__file__).parent / "router_files" / _OBJECT
    return RouterFiles(
        plugin=source.read_text(encoding="utf-8"),
        acl=json.dumps(PAUSE_ACL, indent=2) + "\n",
    )


# --- shell (``root`` only for the tests) --------------------------------------


def _head(root: str) -> str:
    return (
        f"P={shlex.quote(root + PLUGIN_PATH)}; A={shlex.quote(root + ACL_PATH)}; "
        f'fail() {{ rm -f "$P.new" "$A.new"; echo "{REPLY} error $1"; exit 0; }}; '
        f'ours() {{ [ ! -e "$1" ] || grep -q {OWNER_MARK} "$1"; }}; '
    )


_RESTART: Final = "/etc/init.d/rpcd restart >/dev/null 2>&1; "


def install_command(files: RouterFiles, *, root: str = "") -> str:
    """Write both files next to their place, check them, then swap them in.

    A failure before the swap leaves the router as it was. Afterwards it
    prints the address Home Assistant connected from and its MAC address.
    """
    return (
        _head(root)
        + "command -v nft >/dev/null && command -v fw4 >/dev/null || fail unsupported; "
        + 'ours "$P" && ours "$A" || fail foreign_file; '
        + 'mkdir -p "${P%/*}" "${A%/*}" || fail not_written; '
        + f"printf '%s' {shlex.quote(files.plugin)} >\"$P.new\" || fail not_written; "
        + f"printf '%s' {shlex.quote(files.acl)} >\"$A.new\" || fail not_written; "
        + f'printf "%s  %s\\n" {_sha256(files.plugin)} "$P.new" '
        + f'{_sha256(files.acl)} "$A.new" | sha256sum -c >/dev/null 2>&1 '
        + "|| fail not_written; "
        + 'chmod 755 "$P.new" && chmod 644 "$A.new" || fail not_written; '
        + 'mv "$P.new" "$P" && mv "$A.new" "$A" || fail not_written; '
        + _RESTART
        + f"echo {REPLY} ok; "
        + "C=${SSH_CLIENT:-$SSH_CONNECTION}; C=${C%% *}; C=${C#::ffff:}; "
        + '[ -n "$C" ] && ip neigh show "$C" 2>/dev/null | '
        + f"sed -n 's/.* lladdr \\([0-9A-Fa-f:]*\\).*/{REPLY} client \\1/p'"
    )


def remove_command(*, root: str = "") -> str:
    """End every pause and delete both files (only if they are ours)."""
    return (
        _head(root)
        + 'ours "$P" && ours "$A" || fail foreign_file; '
        + "if nft list table inet ha_pause >/dev/null 2>&1; then "
        + "nft delete table inet ha_pause || fail not_cleared; fi; "
        + 'rm -f "$P" "$A" || fail not_removed; '
        + _RESTART
        + f"echo {REPLY} ok"
    )
