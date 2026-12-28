"""Shell commands for remote access (docs/remote-access.md). No Home Assistant import.

Used by api.py when the login may not do the same over ubus. Run on real
OpenWrt by scripts/openwrt_vm_remote_test.py.
"""

from __future__ import annotations

import ipaddress
import re
import shlex
from collections.abc import Iterable, Mapping
from typing import Any, Final

INTERFACE_NAME_RE: Final = re.compile(r"[A-Za-z0-9_]{1,32}")
FIREWALL_SECTION_RE: Final = re.compile(
    r"@(?:redirect|rule)\[\d{1,3}\]|[A-Za-z0-9_]{1,64}"
)
RC_UNSAVED_CHANGES: Final = 9
RC_ADDRESS_IN_USE: Final = 10
RC_NOT_THERE: Final = 11
RC_FIREWALL_TRIAL: Final = 13
# A firewall change waits for its confirmation (fw_shell.py): it goes back by
# itself only while nobody else writes the file.
_NO_TRIAL: Final = (
    "[ ! -d /tmp/ha-firewall/applied ] || [ -s /tmp/ha-firewall/result ] "
    f"|| exit {RC_FIREWALL_TRIAL}; "
)
# Peers made by Home Assistant; no command here touches another one.
PEER_SECTION_PREFIX: Final = "ha_vpn_"
_PEER_SECTION_RE: Final = re.compile(rf"{PEER_SECTION_PREFIX}[0-9a-f]{{8}}")
_DDNS_ENTRY_RE: Final = re.compile(r"[A-Za-z0-9_]{1,64}")
_PUBLIC_KEY_RE: Final = re.compile(r"[A-Za-z0-9+/]{43}=")


def tunnel_command(interface: str, up: bool) -> str:
    """Start or stop one network interface; ValueError for an odd name."""
    if not INTERFACE_NAME_RE.fullmatch(interface):
        raise ValueError("not an interface name")
    return f"ubus call network.interface.{interface} {'up' if up else 'down'}"


def ddns_command(running: bool) -> str:
    """Start or stop the DDNS service."""
    return f"/etc/init.d/ddns {'start' if running else 'stop'}"


def ddns_entry_command(entry: str, enabled: bool) -> str:
    """Save ``enabled`` of one DDNS entry and start or stop its updater only.

    The others are not touched. RC_UNSAVED_CHANGES as below, RC_NOT_THERE when
    there is no such entry.
    """
    if not _DDNS_ENTRY_RE.fullmatch(entry):
        raise ValueError("not a DDNS entry")
    return (
        f'[ -z "$(uci -q changes ddns)" ] || exit {RC_UNSAVED_CHANGES}; '
        f'[ "$(uci -q get ddns.{entry})" = service ] || exit {RC_NOT_THERE}; '
        f"uci set ddns.{entry}.enabled={'1' if enabled else '0'} && "
        f"uci commit ddns && "
        f"/etc/init.d/ddns {'start' if enabled else 'stop'} {entry}"
    )


def firewall_command(section: str, enabled: bool) -> str:
    """Save ``enabled`` of one redirect or rule and load the firewall again.

    Ends with RC_UNSAVED_CHANGES, and changes nothing, when somebody left
    changes unsaved on the router: saving would save theirs as well. With
    RC_FIREWALL_TRIAL while another firewall change is tried out.
    """
    if not FIREWALL_SECTION_RE.fullmatch(section):
        raise ValueError("not a firewall section")
    option = shlex.quote(f"firewall.{section}.enabled={'1' if enabled else '0'}")
    return (
        f"{_NO_TRIAL}"
        f'[ -z "$(uci -q changes firewall)" ] || exit {RC_UNSAVED_CHANGES}; '
        f"uci set {option} && uci commit firewall && /etc/init.d/firewall reload"
    )


def tunnel_facts_command(interface: str) -> str:
    """Print public key, port and the networks the peers have; nothing secret.

    Also the peers that are switched off. The configuration is filtered on the
    router: it holds the private key.
    """
    if not INTERFACE_NAME_RE.fullmatch(interface):
        raise ValueError("not an interface name")
    return (
        f"wg show {interface} public-key && wg show {interface} listen-port && "
        f"wg show {interface} allowed-ips | cut -f2- && uci -q show network | "
        f"""awk -F= '$2=="wireguard_{interface}"{{s=$1"."}} """
        """s!="" && index($0,s"allowed_ips=")==1{print substr($0,length(s)+13)}'"""
    )


def add_peer_command(
    interface: str, section: str, public_key: str, address: str, name: str
) -> str:
    """Save one new peer and let it in at once; nobody is cut off.

    RC_UNSAVED_CHANGES as above, RC_ADDRESS_IN_USE when another peer has the
    address. Nothing stays behind when a step fails.
    """
    if not (
        INTERFACE_NAME_RE.fullmatch(interface)
        and _PEER_SECTION_RE.fullmatch(section)
        and _PUBLIC_KEY_RE.fullmatch(public_key)
    ):
        raise ValueError("not a peer")
    net = f"{ipaddress.IPv4Address(address)}/32"
    sec = f"network.{section}"
    return (
        f"wg show {interface} public-key >/dev/null || exit 1; "
        f'[ -z "$(uci -q changes network)" ] || exit {RC_UNSAVED_CHANGES}; '
        f"{{ wg show {interface} allowed-ips; uci -q show network | "
        rf"""grep '\.allowed_ips='; }} | tr "'" ' ' | grep -qwF '{net}' """
        f"&& exit {RC_ADDRESS_IN_USE}; "
        f"uci set {sec}=wireguard_{interface} && "
        f"uci set {shlex.quote(f'{sec}.public_key={public_key}')} && "
        f"uci set {shlex.quote(f'{sec}.description={name}')} && "
        f"uci add_list {sec}.allowed_ips={net} && uci commit network && "
        f"wg set {interface} peer '{public_key}' allowed-ips {net} && exit 0; "
        f"uci -q revert network; uci -q delete {sec} && uci commit network; exit 1"
    )


def remove_peer_command(interface: str, section: str) -> str:
    """Take a peer made by Home Assistant away, at once and for good.

    RC_NOT_THERE when it is gone already.
    """
    if not INTERFACE_NAME_RE.fullmatch(interface) or not _PEER_SECTION_RE.fullmatch(
        section
    ):
        raise ValueError("not a peer")
    sec = f"network.{section}"
    return (
        f'[ -z "$(uci -q changes network)" ] || exit {RC_UNSAVED_CHANGES}; '
        f'[ "$(uci -q get {sec})" = wireguard_{interface} ] || exit {RC_NOT_THERE}; '
        f"key=$(uci -q get {sec}.public_key); "
        f"uci delete {sec} && uci commit network || exit 1; "
        f"wg show {interface} public-key >/dev/null 2>&1 || exit 0; "
        f'wg set {interface} peer "$key" remove'
    )


def peers_command() -> str:
    """Print the WireGuard peers: name, public key, networks, off or not.

    The configuration is filtered on the router: it holds the private keys.
    """
    options = "public_key|description|disabled|allowed_ips|route_allowed_ips"
    return (
        "uci -q show network >/dev/null || exit 1; uci -X -q show network | "
        r"grep -E '^network\.[A-Za-z0-9_]+(=wireguard_|\.("
        f"{options})=)'; exit 0"
    )


def peer_command(interface: str, public_key: str, enabled: bool) -> str:
    """Let one existing peer in, or keep it out for good; the others stay.

    The running tunnel is changed at once and never restarted. The preshared
    key goes from the settings into ``wg`` on the router itself. When a peer
    cannot be let in, it stays off. RC_UNSAVED_CHANGES as above, RC_NOT_THERE
    when no peer of this tunnel has the key, RC_ADDRESS_IN_USE when another
    running peer has one of its networks: WireGuard would take it from that one.
    """
    if not INTERFACE_NAME_RE.fullmatch(interface) or not _PUBLIC_KEY_RE.fullmatch(
        public_key
    ):
        raise ValueError("not a peer")
    peer = f"wg set {interface} peer '{public_key}'"
    find = (
        f'[ -z "$(uci -q changes network)" ] || exit {RC_UNSAVED_CHANGES}; p=; '
        "for s in $(uci -X -q show network | "
        rf"""sed -n "s|^network\.\([A-Za-z0-9_]*\)\.public_key='{public_key}'$|\1|p"); do """
        f'[ "$(uci -q get network.$s)" = wireguard_{interface} ] && p=network.$s; '
        f'done; [ -n "$p" ] || exit {RC_NOT_THERE}; '
    )
    running = f"wg show {interface} public-key >/dev/null 2>&1 || exit 0; "
    if not enabled:
        return (
            f"{find}uci set $p.disabled=1 && uci commit network || exit 1; "
            f"{running}{peer} remove"
        )
    return (
        f'{find}n=" $(wg show {interface} allowed-ips 2>/dev/null | '
        rf"""grep -vF '{public_key}' | tr '\t\n' '  ') "; """
        "for i in $(uci -q get $p.allowed_ips); do "
        'case "$i" in */*) ;; *:*) i=$i/128;; *) i=$i/32;; esac; '
        f'case "$n" in *" $i "*) exit {RC_ADDRESS_IN_USE};; esac; done; '
        f"uci -q delete $p.disabled; uci commit network || exit 1; {running}"
        "o() { uci -q get $p.$1; }; "
        "a=$(o allowed_ips | tr ' ' ','); h=$(o endpoint_host); "
        "n=$(o endpoint_port); k=$(o persistent_keepalive); "
        'case "$h" in *:*) h="[$h]";; esac; '
        'set -- persistent-keepalive "${k:-0}" allowed-ips "$a"; '
        "{ if o preshared_key >/dev/null; then "
        f'o preshared_key | {peer} preshared-key /dev/stdin "$@"; '
        f'else {peer} "$@"; fi && '
        f'{{ [ -z "$h" ] || WG_ENDPOINT_RESOLUTION_RETRIES=2 {peer} endpoint "$h:${{n:-51820}}"; }}; }} || '
        f"{{ {peer} remove; uci set $p.disabled=1; uci commit network; exit 1; }}; "
        'case "$(o route_allowed_ips)" in 1|on|true|yes|enabled) ;; *) exit 0;; esac; '
        "for i in $(o allowed_ips); do "
        'case "$i" in *:*) f=6;; *) f=4;; esac; '
        f"t=$(uci -q get network.{interface}.ip${{f}}table); "
        f'ip -$f route replace "$i" dev {interface} proto static ${{t:+table $t}}; '
        "done; exit 0"
    )


# --- port forwards made in the panel (port_edit.py)

# Forwards made by Home Assistant: prefix, a group, the number in the group.
FORWARD_SECTION_PREFIX: Final = "ha_port_"
RC_SECTION_EXISTS: Final = 12
_OPTION_RE: Final = re.compile(r"[a-z_][a-z0-9_]{0,40}")
_FW_KINDS: Final = frozenset({"redirect", "rule"})

Values = Mapping[str, "str | list[str]"]


def _firewall_name(section: str) -> str:
    if not FIREWALL_SECTION_RE.fullmatch(section):
        raise ValueError("not a firewall section")
    return f"firewall.{section}"


def _set(target: str, values: Values) -> list[str]:
    """``uci`` commands that write these options."""
    commands = []
    for option, value in values.items():
        words = value if isinstance(value, list) else [value]
        if not _OPTION_RE.fullmatch(option) or any("\n" in w for w in words):
            raise ValueError("not an option")
        verb = "add_list" if isinstance(value, list) else "set"
        commands += [
            f"uci {verb} {shlex.quote(f'{target}.{option}={word}')}" for word in words
        ]
    return commands


def _guard(section: str, seen: Values) -> str:
    """End with RC_NOT_THERE unless the section still says what the panel saw.

    Unnamed sections are counted: somebody else's edit can move the numbers.
    """
    name = _firewall_name(section)
    checks = []
    for option, value in seen.items():
        if not _OPTION_RE.fullmatch(option):
            raise ValueError("not an option")
        text = " ".join(value) if isinstance(value, list) else value
        checks.append(f'[ "$(uci -q get {name}.{option})" = {shlex.quote(text)} ]')
    return f"{' && '.join(checks) or 'true'} || exit {RC_NOT_THERE}; "


def _shown(values: Mapping[str, Any]) -> list[str]:
    """The name to look for; none when nft would write it differently."""
    name = values.get("name")
    plain = isinstance(name, str) and name.isprintable() and not set(name) & {*"\\\"'"}
    return [name] if plain and name else []


def _firewall_edit(before: str, edits: list[str], shown: Iterable[str]) -> str:
    """Save edits of the firewall settings and use them, or put all back.

    ``shown``: names that must be in the running rules afterwards. ``fw4``
    leaves out what it does not understand and still reports success.
    """
    checks = "".join(
        f" && {{ ! command -v fw4 >/dev/null || "
        f"nft list table inet fw4 | grep -qF {shlex.quote(f'!fw4: {name}')}; }}"
        for name in shown
    )
    file = "/etc/config/firewall"
    return (
        f"{_NO_TRIAL}"
        f'[ -z "$(uci -q changes firewall)" ] || exit {RC_UNSAVED_CHANGES}; {before}'
        f"b=$(mktemp) && cat {file} >$b || exit 1; "
        f"{{ {' && '.join(edits)} && uci commit firewall && "
        f"/etc/init.d/firewall reload{checks}; }} >/dev/null 2>&1 "
        f"&& {{ rm -f $b; exit 0; }}; "
        f"uci -q revert firewall; cat $b >{file}; rm -f $b; "
        f"/etc/init.d/firewall reload >/dev/null 2>&1; exit 1"
    )


def add_forwards_command(sections: Mapping[str, tuple[str, Values]]) -> str:
    """Save new firewall sections, all or none: name -> (type, options).

    RC_UNSAVED_CHANGES as above, RC_SECTION_EXISTS when a name is taken.
    """
    before, edits, shown = "", [], []
    for section, (kind, values) in sections.items():
        name = _firewall_name(section)
        if section.startswith("@") or kind not in _FW_KINDS:
            raise ValueError("not a new firewall section")
        before += f'[ -z "$(uci -q get {name})" ] || exit {RC_SECTION_EXISTS}; '
        edits += [f"uci set {name}={kind}", *_set(name, values)]
        if str(values.get("enabled", "1")) == "1":
            shown += _shown(values)
    if not edits:
        raise ValueError("nothing to add")
    return _firewall_edit(before, edits, shown)


def change_forward_command(
    section: str, seen: Values, values: Mapping[str, str | list[str] | None], on: bool
) -> str:
    """Change options of one section; None takes an option away."""
    name = _firewall_name(section)
    edits = []
    for option, value in values.items():
        if not _OPTION_RE.fullmatch(option):
            raise ValueError("not an option")
        # a list would grow, and deleting what is not there is an error
        edits.append(f"{{ uci -q delete {name}.{option}; true; }}")
        if value is not None:
            edits += _set(name, {option: value})
    return _firewall_edit(
        _guard(section, seen), edits, _shown({**seen, **values}) if on else ()
    )


def remove_forwards_command(sections: Mapping[str, Values]) -> str:
    """Take sections away for good, all or none; RC_NOT_THERE as in _guard."""
    if not sections or (len(sections) > 1 and any(s[0] == "@" for s in sections)):
        raise ValueError("counted names move when one is deleted")
    return _firewall_edit(
        "".join(_guard(section, seen) for section, seen in sections.items()),
        [f"uci delete {_firewall_name(section)}" for section in sections],
        (),
    )
