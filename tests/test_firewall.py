"""Firewall of all routers: rules, operations, the run, the routes.

The routers are simulated at the SSH command: :class:`SimRouter` answers the
commands of ``fw_shell`` the way OpenWrt does, with a small ``uci batch`` of
its own (both checked on a real system by
``scripts/openwrt_vm_firewall_test.py``). Names and addresses are invented.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import shlex
import shutil
import subprocess
from collections.abc import AsyncIterator
from dataclasses import replace
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context, HomeAssistant
from test_port_openings import DEFAULTS, LAN, forward, rule, uci

from custom_components.openwrt_router import change_log as cl
from custom_components.openwrt_router import fw_engine as fe
from custom_components.openwrt_router import fw_model as fm
from custom_components.openwrt_router import fw_shell as fs
from custom_components.openwrt_router import fw_views as fv
from custom_components.openwrt_router.api import OpenWrtConnectionError
from custom_components.openwrt_router.topology_panel import _PANEL_VIEW_DISABLED_KEY

Conf = tuple[str, dict[str, Any]]

HA = "192.168.1.5"
LAN_UP = {**LAN, "up": True}
WAN_UP = {
    "interface": "wan",
    "l3_device": "eth1",
    "up": True,
    "ipv4-address": [{"address": "192.168.178.2", "mask": 24}],
    "route": [{"target": "0.0.0.0", "mask": 0}],
}
GUEST_UP = {
    "interface": "guest",
    "l3_device": "br-guest",
    "up": True,
    "ipv4-address": [{"address": "192.168.9.1", "mask": 24}],
}
INTERFACES = [LAN_UP, WAN_UP, GUEST_UP]
GUESTS: Conf = ("zone", {"name": "guest", "network": ["guest"], "input": "REJECT"})
DNS: Conf = (
    "rule",
    {"name": "DNS", "src": "guest", "dest_port": "53", "target": "ACCEPT"},
)
DHCP: Conf = (
    "rule",
    {
        "name": "DHCP",
        "src": "guest",
        "proto": "udp",
        "dest_port": "67",
        "target": "ACCEPT",
    },
)
GUEST_NET: Conf = ("forwarding", {"src": "guest", "dest": "wan"})
SAFE = (*DEFAULTS, GUESTS, DNS, DHCP, GUEST_NET)


def config(*sections: Conf) -> fm.Config:
    return fm.load(uci(*sections))


def report(*sections: Conf, roles: Any = None, **more: Any) -> dict[str, Any]:
    raw = {"firewall": uci(*sections), "interfaces": INTERFACES}
    return fm.analyse(raw, roles, **more)


def kinds(found: dict[str, Any]) -> list[str]:
    return [f["kind"] for f in found["findings"]]


def row(found: dict[str, Any], src: str, dest: str) -> dict[str, Any]:
    return next(r for r in found["access"] if (r["src"], r["dest"]) == (src, dest))


def plan(*ops: dict[str, Any], base: fm.Config | None = None) -> fm.Config:
    numbers = iter(range(100))
    return fm.apply_ops(
        base or config(*SAFE), INTERFACES, ops, lambda: f"ha_fw_{next(numbers)}"
    )


def judge(new: fm.Config, old: fm.Config | None = None, **more: Any) -> dict[str, Any]:
    known = {"client": HA, "client_device": "br-lan", "ports": (22, 80), **more}
    return fm.judge(old or config(*SAFE), new, INTERFACES, {}, **known)


def key_of(conf: fm.Config, name: str) -> str:
    return next(k for k, s in fm.keyed(conf).items() if s.get("name") == name)


# --- who may go where ---------------------------------------------------------------


def test_a_usual_router_with_a_guest_network() -> None:
    found = report(*SAFE)
    assert {n["zone"]: n["role"] for n in found["networks"]} == {
        "lan": "home",
        "wan": "internet",
        "guest": "guest",
    }
    allowed = {(r["src"], r["dest"]): r["allowed"] for r in found["access"]}
    assert allowed == {
        ("lan", "wan"): True,
        ("lan", "guest"): False,
        ("lan", "router"): True,
        ("guest", "wan"): True,
        ("guest", "lan"): False,
        ("guest", "router"): False,
    }
    assert row(found, "guest", "router")["needs_met"] is True
    # the only thing left: guests reach what stands in front of the router
    assert kinds(found) == ["upstream_open"]
    assert found["findings"][0]["net"] == "192.168.178.0/24"


def test_openwrt_defaults_are_fine() -> None:
    assert report(*DEFAULTS)["findings"] == []


def test_a_rule_with_a_condition_is_an_exception() -> None:
    printer = rule("Drucker", "tcp", src="guest", dest="lan", dest_ip="192.168.1.30")
    found = row(report(*SAFE, printer), "guest", "lan")
    assert (found["allowed"], len(found["exceptions"])) == (False, 1)
    # a blocking one is no exception where everything is closed anyway
    block = rule("x", "tcp", src="guest", dest="lan", dest_port="80", target="REJECT")
    assert row(report(*SAFE, block), "guest", "lan")["exceptions"] == []


def test_the_first_full_rule_decides_and_star_rules_come_first() -> None:
    yes = rule("ja", "all", src="guest", dest="lan")
    no = rule("nein", "all", src="guest", dest="lan", target="DROP")
    assert fm.decide(config(*SAFE, yes, no), "guest", "lan")[0] is True
    assert fm.decide(config(*SAFE, no, yes), "guest", "lan")[0] is False
    star = rule("alle", "all", src="*", dest="lan", target="REJECT")
    assert fm.decide(config(*SAFE, yes, star), "guest", "lan")[0] is False
    off = rule("aus", "all", src="guest", dest="lan", enabled="0")
    assert fm.decide(config(*SAFE, off), "guest", "lan")[0] is False


def test_policies_are_inherited() -> None:
    open_all = ("defaults", {"input": "ACCEPT", "forward": "ACCEPT"})
    conf = config(open_all, *DEFAULTS[1:], ("zone", {"name": "guest"}))
    assert fm.decide(conf, "guest", "lan") == (True, [], None)
    assert fm.decide(conf, "guest", "router")[0] is True


@pytest.mark.parametrize(
    ("extra", "address", "want"),
    [
        ([], HA, False),
        ([rule("a", "tcp", src="guest", dest_port="22")], HA, True),
        ([rule("a", "udp", src="guest", dest_port="22")], HA, False),
        ([rule("a", "tcp", src="guest", dest_port="20-30")], HA, True),
        ([rule("a", "tcp", src="guest", src_ip="192.168.1.0/24")], HA, True),
        ([rule("a", "tcp", src="guest", src_ip="!192.168.1.0/24")], HA, False),
        ([rule("a", "tcp", src="guest", src_ip="10.0.0.0/8")], HA, False),
        ([rule("a", "tcp", src="guest", src_ip="192.168.1.0/24")], "", False),
        # a condition nobody can check never counts as open
        ([rule("a", "tcp", src="guest", start_time="08:00")], HA, False),
    ],
)
def test_may_an_address_reach_a_port(extra: Any, address: str, want: bool) -> None:
    assert fm.admits(config(*SAFE, *extra), "guest", "tcp", 22, address) is want


def test_an_unclear_block_counts() -> None:
    block = rule("x", "tcp", src="lan", weekdays="Mon", target="DROP")
    conf = config(*SAFE, block)
    assert fm.admits(conf, "lan", "tcp", 22, HA) is False
    assert fm.admits(conf, None, "tcp", 22, HA) is False


# --- is it safe? ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("change", "kind", "level"),
    [
        ([("forwarding", {"src": "guest", "dest": "lan"})], "into_home", "bad"),
        ([("forwarding", {"src": "wan", "dest": "lan"})], "internet_to_network", "bad"),
        ([rule("SSH", "tcp", src="guest", dest_port="22")], "router_admin", "warn"),
    ],
)
def test_what_is_found(change: list[Conf], kind: str, level: str) -> None:
    found = report(*SAFE, *change)["findings"]
    assert (found[0]["kind"], found[0]["level"]) == (kind, level)


def test_open_policies_are_found_and_the_change_offered_helps() -> None:
    zones = [
        (k, {**v, "input": "ACCEPT"} if v.get("name") in ("wan", "guest") else v)
        for k, v in SAFE
        if v.get("name") not in ("DNS", "DHCP")
    ]
    zones[0] = (
        "defaults",
        {"input": "ACCEPT", "output": "ACCEPT", "forward": "ACCEPT"},
    )
    base = config(*zones)
    found = report(*zones)
    assert {"internet_to_router", "all_forwarded", "router_admin"} <= set(kinds(found))
    ops = [op for f in found["findings"] for op in f["ops"]]
    new = plan(*ops, base=base)
    judge(new, base)
    after = fm.analyse(
        {
            "firewall": {s[".name"]: {**s, ".index": i} for i, s in enumerate(new)},
            "interfaces": INTERFACES,
        }
    )
    assert after["findings"] == []
    # guests still get names and an address
    assert row(after, "guest", "router") == {
        **row(after, "guest", "router"),
        "allowed": False,
        "needs_met": True,
    }


def test_a_guest_network_without_names_or_addresses() -> None:
    found = report(*(s for s in SAFE if s[1].get("name") != "DHCP"))
    assert kinds(found)[0] == "no_basics"
    new = plan(
        *found["findings"][0]["ops"],
        base=config(*(s for s in SAFE if s[1].get("name") != "DHCP")),
    )
    assert fm.admits(new, "guest", "udp", 67)


def test_only_networks_in_use_count() -> None:
    down = [LAN_UP, WAN_UP, {**GUEST_UP, "up": False}]
    raw = {"firewall": uci(*SAFE, ("forwarding", {"src": "guest", "dest": "lan"}))}
    assert fm.analyse({**raw, "interfaces": down})["findings"] == []
    # nobody knows: rather one hint too many
    assert "into_home" in kinds(fm.analyse({**raw, "interfaces": []}))


def test_a_firewall_that_is_off_or_absent() -> None:
    assert kinds(report(*SAFE, enabled=False)) == ["off"]
    assert report(*SAFE, enabled=False)["state"] == "off"
    assert report()["state"] == "none"


def test_roles_can_be_chosen_and_are_never_made_up() -> None:
    other = ("zone", {"name": "keller", "device": ["br-guest"]})
    base = [s for s in SAFE if s is not GUESTS]
    found = report(*base, other)
    assert row(found, "keller", "lan")["allowed"] is False
    assert kinds(found) == ["role_unknown"]
    chosen = report(*base, other, roles={"keller": "home", "wan": "home"})
    roles = {n["zone"]: n["role"] for n in chosen["networks"]}
    assert (roles["keller"], roles["wan"]) == ("home", "internet")
    vpn = {**GUEST_UP, "interface": "tunnel", "proto": "wireguard"}
    assert fm.guess_role({"name": "x"}, [vpn]) == "vpn"
    for name, role in {
        "gaeste": "guest",
        "iot": "iot",
        "mieter": "separate",
        "lan": "home",
        "keller": "unknown",
    }.items():
        assert fm.guess_role({"name": name}, []) == role


def test_port_forwards_belong_to_the_other_page() -> None:
    found = report(*SAFE, forward(), rule("Web", "tcp", dest="lan", dest_port="443"))
    owners = {r["name"]: r["owner"] for r in found["rules"]}
    assert owners["Web"] == "ports"
    assert owners["Allow-Ping"] == "standard"
    assert owners["DNS"] == "firewall"
    assert found["port_forwards"] == 1


def test_routers_that_differ() -> None:
    open_one = report(*SAFE, ("forwarding", {"src": "guest", "dest": "lan"}))
    rows = fm.compare({"a": report(*SAFE), "b": open_one, "c": report(*DEFAULTS)})
    assert rows == [{"src": "guest", "dest": "lan", "answers": {"a": False, "b": True}}]


def test_keys_are_the_same_over_ubus_and_ssh() -> None:
    raw = uci(*SAFE)
    renamed = {
        f"@x[{i}]": {
            k: v[0] if isinstance(v, list) and len(v) == 1 else v for k, v in s.items()
        }
        for i, s in enumerate(raw.values())
    }
    one, other = fm.load(raw), fm.load(renamed)
    assert list(fm.keyed(one)) == list(fm.keyed(other))
    assert fe.fingerprint(one) == fe.fingerprint(other)
    twice = fm.keyed(config(DNS, DNS))
    assert len(twice) == 2


# --- operations -----------------------------------------------------------------------------


def test_the_switch_in_a_row() -> None:
    on = plan({"op": "access", "src": "guest", "dest": "lan", "allow": True})
    assert fm.decide(on, "guest", "lan")[0] is True
    off = plan({"op": "access", "src": "guest", "dest": "lan", "allow": False}, base=on)
    assert fm.decide(off, "guest", "lan")[0] is False
    # switched off, not deleted; on again uses the same one
    again = plan(
        {"op": "access", "src": "guest", "dest": "lan", "allow": True}, base=off
    )
    assert fm.same(again, on)


def test_a_switch_that_a_rule_overrules_says_so() -> None:
    base = config(*SAFE, rule("Immer", "all", src="guest", dest="lan"))
    with pytest.raises(fm.PlanError) as err:
        plan({"op": "access", "src": "guest", "dest": "lan", "allow": False}, base=base)
    assert (err.value.code, err.value.detail) == ("rule_decides", "Immer")
    allow_all = ("defaults", {"forward": "ACCEPT"})
    base = config(allow_all, *SAFE[1:])
    with pytest.raises(fm.PlanError, match="policy_decides"):
        plan({"op": "access", "src": "guest", "dest": "lan", "allow": False}, base=base)


RULE = {
    "name": "Drucker",
    "src": "guest",
    "dest": "lan",
    "target": "ACCEPT",
    "proto": ["tcp"],
    "dest_ip": ["192.168.1.30"],
    "dest_port": ["9100"],
}


@pytest.mark.parametrize(
    ("values", "code"),
    [
        ({"name": ""}, "bad_name"),
        ({"name": "a\nb"}, "bad_name"),
        ({"src": "nirgends"}, "bad_source"),
        ({"src": None}, "bad_source"),
        ({"dest": "nirgends"}, "bad_dest"),
        ({"dest": None}, "bad_dest"),  # an address needs a network
        ({"target": "NOTRACK"}, "bad_target"),
        ({"proto": ["quic"]}, "bad_proto"),
        ({"proto": ["all"]}, "port_needs_protocol"),
        ({"dest_ip": ["drucker"]}, "bad_address"),
        ({"dest_port": ["0"]}, "bad_port"),
        ({"dest_port": ["90-80"]}, "bad_port"),
        ({"dest_port": "80"}, "bad_port"),
        ({"src_mac": ["02:00"]}, "bad_mac"),
        ({"weekdays": ["Montag"]}, "bad_time"),
        ({"start_time": "25:00"}, "bad_time"),
        ({"start_time": "08:00", "stop_time": "08:00"}, "bad_time"),
        ({"extra": "-j ACCEPT"}, "bad_rule"),
        ({"enabled": "1"}, "bad_rule"),
    ],
)
def test_a_rule_that_is_refused(values: dict[str, Any], code: str) -> None:
    with pytest.raises(fm.PlanError) as err:
        plan({"op": "rule", "values": {**RULE, **values}})
    assert err.value.code == code


def test_new_changed_moved_deleted() -> None:
    new = plan({"op": "rule", "values": RULE})
    assert new[-1] == {
        ".type": "rule",
        ".name": "ha_fw_0",
        "name": "Drucker",
        "src": "guest",
        "dest": "lan",
        "target": "ACCEPT",
        "proto": "tcp",
        "dest_ip": "192.168.1.30",
        "dest_port": "9100",
    }
    first = plan({"op": "rule", "values": RULE, "first": True})
    assert next(s for s in first if s[".type"] == "rule")["name"] == "Drucker"
    # a condition the form does not know stays
    base = config(*SAFE, ("rule", {**RULE, "proto": "tcp", "mark": "0x1"}))
    key = key_of(base, "Drucker")
    changed = plan(
        {"op": "rule", "key": key, "values": {**RULE, "dest_port": ["80", "443"]}},
        base=base,
    )
    assert (changed[-1]["mark"], changed[-1]["dest_port"]) == ("0x1", ["80", "443"])
    up = plan({"op": "move", "key": key, "to": "up"}, base=base)
    assert [s.get("name") for s in up][-3:] == ["DNS", "Drucker", None] or up != base
    gone = plan({"op": "delete", "key": key}, base=base)
    assert fm.same(gone, config(*SAFE))


@pytest.mark.parametrize(
    ("op", "code"),
    [
        ({"op": "delete", "key": "Allow-Ping"}, "standard_rule"),
        ({"op": "rule", "key": "Allow-Ping", "values": RULE}, "standard_rule"),
        ({"op": "delete", "key": "Web"}, "belongs_to_ports"),
        ({"op": "enable", "key": "Web", "on": False}, "belongs_to_ports"),
        ({"op": "delete", "key": "lan"}, "not_editable"),
        ({"op": "delete", "key": "Beispiel"}, "not_editable"),
        ({"op": "enable", "key": "DNS", "on": True}, "nothing_changes"),
        ({"op": "delete", "key": None}, "config_changed"),
        ({"op": "reboot"}, "bad_rule"),
        ({"op": "policy", "zone": "wan", "input": "MAYBE"}, "bad_target"),
        ({"op": "access", "src": "x", "dest": "lan", "allow": True}, "unknown_network"),
    ],
)
def test_an_operation_that_is_refused(op: dict[str, Any], code: str) -> None:
    base = config(*SAFE, forward(), rule("Web", "tcp", dest="lan", dest_port="443"))
    if op.get("key"):
        op = {**op, "key": key_of(base, op["key"])}
    with pytest.raises(fm.PlanError) as err:
        plan(op, base=base)
    assert err.value.code == code


# --- the last word before a router is touched ---------------------------------------------------


def test_home_assistant_is_never_locked_out() -> None:
    lock = {"op": "policy", "zone": "lan", "input": "REJECT"}
    with pytest.raises(fm.PlanError, match="locks_out"):
        judge(plan(lock))
    block = {**RULE, "src": "lan", "dest": None, "dest_ip": [], "target": "DROP"}
    with pytest.raises(fm.PlanError, match="locks_out"):
        judge(
            plan(
                {"op": "rule", "values": {**block, "dest_port": ["22"]}, "first": True}
            )
        )
    with pytest.raises(fm.PlanError, match="locks_out"):
        judge(plan({"op": "rule", "values": {**block, "src": "*", "dest_port": []}}))
    # another device in the same network may be blocked
    judge(plan({"op": "rule", "values": {**block, "src_ip": ["192.168.1.77"]}}))
    # Home Assistant in a network without a zone: the defaults decide
    with pytest.raises(fm.PlanError, match="locks_out"):
        judge(plan({"op": "rule", "values": RULE}), client_device="eth9")


@pytest.mark.parametrize(
    "op",
    [
        {"op": "policy", "zone": "wan", "input": "ACCEPT"},
        {"op": "policy", "zone": None, "forward": "ACCEPT"},
        {"op": "access", "src": "wan", "dest": "lan", "allow": True},
        {"op": "rule", "values": {**RULE, "src": "wan"}},
        {"op": "rule", "values": {**RULE, "src": "*"}},
    ],
)
def test_nothing_here_opens_the_network_to_the_internet(op: dict[str, Any]) -> None:
    with pytest.raises(fm.PlanError, match="opens_internet"):
        judge(plan(op))


def test_what_a_change_means() -> None:
    off = judge(plan({"op": "access", "src": "lan", "dest": "wan", "allow": False}))
    assert off["changes"] == [{"src": "lan", "dest": "wan", "allowed": False}]
    assert [w["code"] for w in off["warnings"]] == ["internet_lost"]
    into = judge(plan({"op": "access", "src": "guest", "dest": "lan", "allow": True}))
    assert [w["code"] for w in into["warnings"]] == ["home_open"]
    admin = judge(
        plan({"op": "access", "src": "guest", "dest": "router", "allow": True})
    )
    assert "admin_open" in [w["code"] for w in admin["warnings"]]
    base = config(*SAFE)
    dhcp = judge(plan({"op": "delete", "key": key_of(base, "DHCP")}))
    assert [w["code"] for w in dhcp["warnings"]] == ["basics_lost"]
    ping = judge(plan({"op": "enable", "key": key_of(base, "Allow-Ping"), "on": False}))
    assert ping["warnings"] == [
        {"code": "standard_off", "src": "Allow-Ping", "dest": None}
    ]


# --- uci --------------------------------------------------------------------------------------------


def run_batch(conf: fm.Config, text: str) -> fm.Config:
    """What ``uci batch`` does with the lines of fw_model.batch."""
    out = copy.deepcopy(conf)

    def find(name: str) -> dict[str, Any]:
        return next(s for s in out if s[".name"] == name)

    for line in text.splitlines():
        verb, rest = line.split(" ", 1)
        path, _, value = rest.partition("=")
        _, name, *option = path.split(".")
        words = shlex.split(value)
        if verb == "delete" and not option:
            out.remove(find(name))
        elif verb == "delete":
            del find(name)[option[0]]
        elif verb == "set" and not option:
            out.append({".type": value, ".name": name})
        elif verb == "set":
            find(name)[option[0]] = words[0]
        elif verb == "add_list":
            old = find(name).get(option[0], [])
            find(name)[option[0]] = [
                *([old] if isinstance(old, str) else old),
                words[0],
            ]
        elif verb == "reorder":
            section = find(name)
            out.remove(section)
            out.insert(int(value), section)
        else:
            raise AssertionError(line)
    for section in out:
        for key, found in section.items():
            section[key] = fm._value(found)
    return out


def test_the_batch_makes_exactly_the_plan() -> None:
    base = config(*SAFE, ("rule", {**RULE, "name": "Alt", "dest_port": ["1", "2"]}))
    old = key_of(base, "Alt")
    tricky = {**RULE, "name": "Omas 'Tablet'; reboot $(x)"}
    for ops in (
        [{"op": "rule", "values": tricky}],
        [{"op": "rule", "values": RULE, "first": True}],
        [{"op": "rule", "key": old, "values": {**RULE, "dest_port": ["3", "4"]}}],
        [{"op": "move", "key": old, "to": "up"}],
        [
            {"op": "delete", "key": key_of(base, "DNS")},
            {"op": "move", "key": old, "to": "up"},
            {"op": "rule", "values": RULE, "first": True},
        ],
    ):
        new = plan(*ops, base=base)
        assert fm.same(run_batch(base, fm.batch(base, new)), new)
    assert fm.batch(base, base) == ""


# --- the commands on the router ----------------------------------------------------------------------


MD5 = "0123456789abcdef0123456789abcdef"


def commands() -> list[str]:
    return [
        fs.read_command(),
        fs.apply_command(MD5),
        fs.apply_command(MD5, restore=True),
        fs.status_command(),
        fs.confirm_command(),
        fs.cancel_command(),
    ]


@pytest.mark.skipif(not shutil.which("sh"), reason="needs a Unix shell")
def test_the_commands_are_valid_shell() -> None:
    for command in commands():
        done = subprocess.run(["sh", "-n", "-c", command], check=False)
        assert done.returncode == 0


def test_only_confirming_saves() -> None:
    assert [c for c in commands() if "uci -q commit" in c] == [fs.confirm_command()]


@pytest.mark.parametrize("md5", ["", "x" * 32, f"{MD5}; reboot", MD5.upper()])
def test_only_a_checksum_reaches_the_shell(md5: str) -> None:
    with pytest.raises(ValueError):
        fs.apply_command(md5)


@pytest.mark.parametrize("text", ["\nconfig x\n", "config x", "a\n\n", ""])
def test_a_file_arrives_as_it_is(text: str) -> None:
    out = f"motd\nHA_FW md5 x\nHA_FW part file\n{text}\nHA_FW part end\nHA_FW ok\n"
    assert fs.parse_output(out).file == text


# --- simulated routers ---------------------------------------------------------------------------------


def as_file(conf: fm.Config) -> str:
    lines = []
    for section in conf:
        lines.append(f"\nconfig {section['.type']}")
        for option, value in section.items():
            if option.startswith("."):
                continue
            for item in value if isinstance(value, list) else [value]:
                word = "list" if isinstance(value, list) else "option"
                lines.append(f"\t{word} {option} {fm._quoted(item)}")
    return "\n".join(lines) + "\n"


class SimRouter:
    """The router's side of a change, in memory."""

    def __init__(self, conf: fm.Config) -> None:
        self.saved = conf
        self.live = conf
        self.state = "none"
        self.unsaved = "no"
        self.dead = False
        self.dead_after: str | None = None  # stops answering after this command
        self.refuse: str | None = None
        self.log: list[str] = []
        self._port = 80
        self.async_release_ssh = AsyncMock()

    async def async_read_firewall(self) -> dict[str, Any]:
        if self.dead:
            raise OpenWrtConnectionError("x")
        raw = {s[".name"]: {**s, ".index": i} for i, s in enumerate(self.saved)}
        return {"interfaces": INTERFACES, "firewall": raw}

    @property
    def md5(self) -> str:
        return hashlib.md5(as_file(self.saved).encode()).hexdigest()

    def show(self) -> str:
        lines = []
        for s in self.live:
            lines.append(f"firewall.{s['.name']}={s['.type']}")
            for option, value in s.items():
                if not option.startswith("."):
                    items = value if isinstance(value, list) else [value]
                    text = " ".join(fm._quoted(i) for i in items)
                    lines.append(f"firewall.{s['.name']}.{option}={text}")
        return "\n".join(lines)

    def back(self) -> None:
        self.live, self.state = self.saved, "reverted"

    def run(self, command: str, data: bytes | None) -> str:
        if self.dead:
            raise OpenWrtConnectionError("x")
        says = [f"md5 {self.md5}"]
        if command == fs.read_command():
            kind = "read"
            says += [f"client {HA}", "sshport 22", "device br-lan", "running yes"]
            says += [f"unsaved {self.unsaved}"]
        elif command == fs.status_command():
            kind = "status"
        elif command == fs.confirm_command():
            kind = "confirm"
            if self.state != "applied":
                return "HA_FW error not_applied\n"
            self.saved, self.state = self.live, "confirmed"
        elif command == fs.cancel_command():
            kind = "cancel"
            if self.state == "applied":
                self.back()
        else:
            kind = "apply"
            assert f"= {self.md5} ]" in command
            if self.refuse:
                return f"HA_FW error {self.refuse}\n"
            assert data is not None
            if "touch" in command:
                raw = fe.kept_config({"file": data.decode()})
                self.live = fm.load(raw)
            else:
                self.live = run_batch(self.saved, data.decode())
            self.state = "applied"
        self.log.append(kind)
        if self.dead_after == kind:
            self.dead = True
        out = "".join(f"HA_FW {s}\n" for s in (f"state {self.state}", *says))
        out += f"HA_FW part show\n{self.show()}\nHA_FW part file\n"
        return f"{out}{as_file(self.saved)}\nHA_FW part end\nHA_FW ok\n"


class FakeStore:
    """A Store that keeps JSON."""

    def __init__(self) -> None:
        self.data: Any = None

    async def async_load(self) -> Any:
        return self.data

    async def async_save(self, data: Any) -> None:
        self.data = json.loads(json.dumps(data))


# The trial never ends by itself here: on a busy computer a pause of a second is
# normal, and a short trial would be over before the test says "keep".
FAST = fe.Timing(
    window=60, first_look=0.0, poll=0.01, check=0.1, save_margin=0.2, settle=0.2
)
# Only for tests in which nobody answers: Home Assistant gives up after half a
# second, long before the router does.
NO_ANSWER = replace(FAST, save_margin=59.5)
# Only for tests in which the trial has to run out on a silent router.
SHORT = replace(FAST, window=1)


class Env:
    """An engine with simulated routers."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, *confs: fm.Config) -> None:
        self.routers = {f"r{i}": SimRouter(c) for i, c in enumerate(confs)}
        entries = [
            SimpleNamespace(
                entry_id=name,
                title=f"Router {name}",
                data={"host": f"192.0.2.{i}"},
                state=ConfigEntryState.LOADED,
                disabled_by=None,
                source="user",
                runtime_data=SimpleNamespace(
                    api=router, coordinator=SimpleNamespace(data=None)
                ),
            )
            for i, (name, router) in enumerate(self.routers.items())
        ]
        hass = MagicMock(spec=HomeAssistant)
        hass.data = {}
        hass.loop = asyncio.get_running_loop()
        hass.config_entries = MagicMock()
        hass.config_entries.async_entries.return_value = entries
        hass.config_entries.async_get_entry.side_effect = lambda e: next(
            (x for x in entries if x.entry_id == e), None
        )
        hass.async_create_background_task = lambda coro, _name: asyncio.ensure_future(
            coro
        )
        self.hass, self.store = hass, FakeStore()

        async def command(api: SimRouter, cmd: str, data: bytes | None = None) -> str:
            return api.run(cmd, data)

        async def reachable(api: SimRouter, *_: Any) -> bool:
            return not api.dead

        monkeypatch.setattr(fe, "async_firewall_command", command)
        monkeypatch.setattr(fe, "async_router_reachable", reachable)
        monkeypatch.setattr(fe, "is_switch_entry", lambda _e: False)
        self.fw = fe.Firewall(hass, store=self.store, timing=FAST)
        self.fw.enabled = True
        hass.data[fe.DATA_KEY] = self.fw

    async def preview(self, *ops: dict[str, Any], on: Any = None) -> dict[str, Any]:
        return await self.fw.async_preview(on or list(self.routers), list(ops))

    async def until(self, *phases: str) -> fe.Run:
        """Wait for a phase, or for the end."""
        async with asyncio.timeout(5):
            while True:
                run = self.fw.run
                assert run is not None
                if run.state != "running" or run.phase in phases:
                    return run
                await asyncio.sleep(0.005)

    async def go(self, *ops: dict[str, Any], keep: bool | None = True) -> fe.Run:
        """Preview, try, decide; the finished run."""
        answer = await self.preview(*ops)
        assert answer["token"], answer
        self.fw.start(answer["token"], Context(user_id="u"))
        run = await self.until("waiting")
        if run.state == "running" and keep is not None:
            self.fw.decide(run.id, keep)
        return await self.until()


@pytest.fixture
async def env(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Env]:
    yield Env(monkeypatch, config(*SAFE), config(*SAFE))


OPEN = {"op": "access", "src": "lan", "dest": "guest", "allow": True}


async def test_a_change_on_two_routers(env: Env) -> None:
    run = await env.go(OPEN)
    assert (run.state, {r.state for r in run.routers}) == ("done", {"saved"})
    for router in env.routers.values():
        assert fm.decide(router.saved, "lan", "guest")[0] is True
        assert router.log == ["read", "apply", "status", "confirm"]
        # the check used a login of its own
        router.async_release_ssh.assert_awaited()
    assert env.fw.status()["can_undo"] is True


async def test_nothing_is_saved_without_a_yes(env: Env) -> None:
    before = env.routers["r0"].saved
    run = await env.go(OPEN, keep=False)
    assert (run.state, run.reason) == ("reverted", "taken_back")
    env.fw.timing = NO_ANSWER
    run = await env.go(OPEN, keep=None)
    assert (run.state, run.reason) == ("reverted", "not_confirmed")
    assert all(r.saved == before and r.live == before for r in env.routers.values())


async def test_a_router_that_is_gone_after_the_change(env: Env) -> None:
    env.fw.timing = SHORT
    env.routers["r1"].dead_after = "apply"
    run = await env.go(OPEN)
    assert (run.state, run.reason) == ("mixed", "not_reachable")
    assert {r.entry_id: r.state for r in run.routers} == {"r0": "old", "r1": "unclear"}
    assert "confirm" not in env.routers["r0"].log


async def test_another_router_that_is_gone_takes_it_back(env: Env) -> None:
    answer = await env.preview(OPEN, on=["r0"])
    env.routers["r1"].dead = False
    env.fw.start(answer["token"], Context())
    original = env.routers["r0"].run

    def run_and_break(command: str, data: bytes | None) -> str:
        out = original(command, data)
        if env.routers["r0"].state == "applied":
            env.routers["r1"].dead = True
        return out

    env.routers["r0"].run = run_and_break  # type: ignore[method-assign]
    run = await env.until("waiting")
    run = await env.until() if run.state == "running" else run
    assert (run.state, run.reason) == ("reverted", "others_not_reachable")


async def test_one_router_that_refuses_stops_all(env: Env) -> None:
    env.routers["r1"].refuse = "bad_rules"
    run = await env.go(OPEN)
    assert (run.state, run.reason) == ("reverted", "router")
    assert {r.entry_id: (r.state, r.reason) for r in run.routers} == {
        "r0": ("old", None),
        "r1": ("error", "bad_rules"),
    }


async def test_a_router_that_did_something_else(env: Env) -> None:
    router = env.routers["r0"]
    router.show = lambda: "firewall.x=zone"  # type: ignore[method-assign]
    answer = await env.preview(OPEN, on=["r1"])
    env.fw.start(answer["token"], Context())
    env.routers["r1"].show = router.show  # type: ignore[method-assign]
    run = await env.until("waiting")
    run = await env.until() if run.state == "running" else run
    assert (run.state, run.reason) == ("reverted", "not_as_planned")


async def test_undo(env: Env) -> None:
    before = {n: r.saved for n, r in env.routers.items()}
    await env.go(OPEN)
    await env.fw.async_undo(Context())
    run = await env.until("waiting")
    assert run.undo is True
    env.fw.decide(run.id, True)
    run = await env.until()
    assert run.state == "done"
    assert all(fm.same(r.saved, before[n]) for n, r in env.routers.items())
    # an undo of the undo is an ordinary change
    with pytest.raises(fe.FirewallError, match="no_undo"):
        await env.fw.async_undo(Context())


async def listed(env: Env) -> cl.ChangeLog:
    """The list of changes, with the way back of the firewall."""
    env.hass.data[cl.DATA_KEY] = log = cl.ChangeLog(
        env.hass, store=MagicMock(), clock=lambda: 1e9 + 1000 * len(log.items)
    )
    for entry in env.hass.config_entries.async_entries():
        entry.domain = cl.DOMAIN
    env.hass.auth = MagicMock(async_get_user=AsyncMock(return_value=None))
    fe.async_register_firewall_undo(env.hass)
    return log


async def test_one_row_in_the_list_of_changes_and_its_way_back(env: Env) -> None:
    before = {n: r.saved for n, r in env.routers.items()}
    log = await listed(env)
    await env.go({**OPEN})
    (row,) = await log.async_rows()
    assert (row["kind"], row["status"], len(row["routers"])) == (
        "firewall.rule",
        "undoable",
        2,
    )
    assert row["before"].startswith("sha256:")

    applied = sum(r.log.count("apply") for r in env.routers.values())
    await log.async_undo(row["id"], Context(user_id="u"), confirmed=True)
    assert all(fm.same(r.saved, before[n]) for n, r in env.routers.items())
    # one trial for both routers, not one after the other
    assert sum(r.log.count("apply") for r in env.routers.values()) == applied + 2
    back, first = await log.async_rows()
    assert (back["undo_of"], first["status"]) == (row["id"], "back")

    # and in again
    await log.async_undo(first["redo"], Context(user_id="u"), confirmed=True)
    for router in env.routers.values():
        assert fm.decide(router.saved, "lan", "guest")[0] is True


async def test_what_was_taken_back_on_trial_is_not_in_the_list(env: Env) -> None:
    log = await listed(env)
    await env.go(OPEN, keep=False)
    env.routers["r1"].refuse = "bad_rules"
    await env.go(OPEN)
    assert await log.async_rows() == []


async def test_the_list_says_why_the_firewall_does_not_go_back(env: Env) -> None:
    log = await listed(env)
    await env.go(OPEN)
    (row,) = await log.async_rows()
    who = Context(user_id="u")
    rules = {n: r.saved for n, r in env.routers.items()}

    env.fw.enabled = False
    with pytest.raises(cl.ChangeError, match="firewall_off"):
        await log.async_undo(row["id"], who, confirmed=True)
    env.fw.enabled = True

    env.routers["r1"].refuse = "bad_rules"
    with pytest.raises(cl.ChangeError, match="firewall_went_back"):
        await log.async_undo(row["id"], who, confirmed=True)
    env.routers["r1"].refuse = None
    assert {n: r.saved for n, r in env.routers.items()} == rules

    kept, env.fw._kept = env.fw._kept, {}
    with pytest.raises(cl.ChangeError, match="firewall_no_file"):
        await log.async_undo(row["id"], who, confirmed=True)
    env.fw._kept = kept

    # somebody changed the rules since then, on both routers
    for router in env.routers.values():
        router.saved = router.live = run_batch(
            router.saved, "set firewall.neu=rule\nset firewall.neu.name='x'\n"
        )
        router.state = "none"
    log._clock = lambda: 2e9
    log.items[0].ts = log.items[1].ts = 1e9
    with pytest.raises(cl.ChangeError, match="is_changed"):
        await log.async_undo(row["id"], who, confirmed=True)


async def test_no_undo_over_somebody_elses_change(env: Env) -> None:
    await env.go(OPEN)
    router = env.routers["r0"]
    router.saved = router.live = run_batch(
        router.saved, "set firewall.neu=rule\nset firewall.neu.name='x'\n"
    )
    router.state = "none"
    with pytest.raises(fe.FirewallError, match="changed_since"):
        await env.fw.async_undo(Context())


async def test_changes_are_off_from_the_start(env: Env) -> None:
    assert fe.Firewall(env.hass, store=FakeStore()).enabled is False
    env.fw.enabled = False
    with pytest.raises(fe.FirewallError, match="not_allowed"):
        await env.preview(OPEN)
    # reading works anyway
    assert len((await env.fw.async_view())["routers"]) == 2


async def test_previews(env: Env) -> None:
    env.routers["r1"].unsaved = "yes"
    answer = await env.preview(OPEN)
    assert answer["token"] is None
    assert [r["error"] for r in answer["routers"]] == [None, "unsaved_changes"]
    env.routers["r1"].unsaved = "no"
    env.routers["r1"].saved = env.routers["r1"].live = plan(OPEN)
    answer = await env.preview(OPEN)  # one has it already: the other may have it
    assert answer["token"]
    assert [r["error"] for r in answer["routers"]] == [None, "nothing_changes"]
    with pytest.raises(fe.FirewallError, match="preview_expired"):
        env.fw.start("nope", Context())
    with pytest.raises(fe.FirewallError, match="unknown_router"):
        await env.preview(OPEN, on=["x"])
    assert not any("apply" in r.log for r in env.routers.values())


async def test_one_run_at_a_time_and_deciding(env: Env) -> None:
    answer = await env.preview(OPEN)
    env.fw.start(answer["token"], Context())
    with pytest.raises(fe.FirewallError, match="busy"):
        await env.preview(OPEN)
    with pytest.raises(fe.FirewallError, match="not_running"):
        env.fw.decide("other", True)
    run = env.fw.run
    assert run is not None
    with pytest.raises(fe.FirewallError, match="not_ready"):
        env.fw.decide(run.id, True)
    with pytest.raises(fe.FirewallError, match="busy"):
        await env.fw.async_dismiss()
    await env.until("waiting")
    env.fw.decide(run.id, False)
    assert (await env.until()).state == "reverted"
    await env.fw.async_dismiss()
    assert env.fw.run is None


async def test_a_restart_of_home_assistant(env: Env) -> None:
    await env.go(OPEN)
    saved = env.store.data
    saved["run"].update(state="running", phase="waiting")
    for item in saved["run"]["routers"]:
        item["state"] = "tried"
    again = fe.Firewall(env.hass, store=env.store)
    await again.async_load()
    assert again.enabled is True
    assert again.run is not None
    assert (again.run.state, again.run.routers[0].state) == ("interrupted", "old")


async def test_reading_is_kept_and_a_dead_router_is_said(env: Env) -> None:
    env.routers["r1"].dead = True
    read = AsyncMock(wraps=env.routers["r0"].async_read_firewall)
    env.routers["r0"].async_read_firewall = read  # type: ignore[method-assign]
    for _ in range(2):
        found = await env.fw.async_view()
    states = {r["id"]: r["state"] for r in found["routers"]}
    assert states == {"r0": "ok", "r1": "unreachable"}
    assert read.await_count == 1
    await env.fw.async_settings(roles={"guest": "home", "lan": None})
    found = await env.fw.async_view()
    router = next(r for r in found["routers"] if r["id"] == "r0")
    assert {n["zone"]: n["role"] for n in router["networks"]}["guest"] == "home"


# --- routes -------------------------------------------------------------------------------------------------


def request(env: Env, body: Any = None, *, admin: bool = True, **query: str) -> Any:
    raw = b"" if body is None else json.dumps(body).encode()
    chunks = [raw, b""]
    found: dict[Any, Any] = {KEY_HASS_USER: SimpleNamespace(is_admin=admin, id="u")}
    return SimpleNamespace(
        app={KEY_HASS: env.hass},
        query=query,
        get=found.get,
        content_length=len(raw),
        content=SimpleNamespace(read=AsyncMock(side_effect=lambda _n: chunks.pop(0))),
    )


async def test_routes_are_for_administrators(env: Env) -> None:
    for view in (fv.FirewallStateView().get, fv.FirewallPreviewView().post):
        assert (await view(request(env, admin=False))).status == 403
    env.hass.data[_PANEL_VIEW_DISABLED_KEY] = True
    assert (await fv.FirewallStateView().get(request(env))).status == 410


async def test_the_routes_from_preview_to_the_end(env: Env) -> None:
    answer = await fv.FirewallStateView().get(request(env))
    assert answer.status == 200
    assert answer.headers["Cache-Control"] == "no-store"
    body = {"routers": ["r0"], "ops": [{"op": "rule", "values": RULE}]}
    answer = await fv.FirewallPreviewView().post(request(env, body))
    token = json.loads(answer.body)["token"]
    answer = await fv.FirewallApplyView().post(request(env, {"token": token, "title": "a\nb"}))
    assert answer.status == 400
    body = {"token": token, "title": "Regel anlegen"}
    answer = await fv.FirewallApplyView().post(request(env, body))
    run = json.loads(answer.body)["run"]
    assert run["title"] == "Regel anlegen"
    await env.until("waiting")
    decide = {"run": run["id"], "keep": True}
    assert (await fv.FirewallDecideView().post(request(env, decide))).status == 200
    assert (await env.until()).state == "done"
    answer = await fv.FirewallStateView().get(request(env, status="1"))
    assert "routers" not in json.loads(answer.body)
    assert (await fv.FirewallUndoView().post(request(env))).status == 200
    await env.until("waiting")
    answer = await fv.FirewallDismissView().post(request(env))
    assert (answer.status, json.loads(answer.body)["code"]) == (409, "busy")
    env.fw.decide(env.fw.run.id, False)
    await env.until()


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"routers": [], "ops": [OPEN]},
        {"routers": ["r0"], "ops": []},
        {"routers": ["r0"], "ops": ["x"]},
        {"routers": ["r0"], "ops": [{}]},
        {"routers": ["r0"], "ops": [OPEN], "more": 1},
        {"routers": ["r0"], "ops": [OPEN] * 21},
    ],
)
async def test_bad_requests(env: Env, body: Any) -> None:
    assert (await fv.FirewallPreviewView().post(request(env, body))).status == 400


async def test_settings_route(env: Env) -> None:
    view = fv.FirewallSettingsView()
    good = {"enabled": False, "roles": {"guest": "iot"}}
    assert (await view.post(request(env, good))).status == 200
    assert (env.fw.enabled, env.fw.roles) == (False, {"guest": "iot"})
    for bad in ({"enabled": 1}, {"roles": {"guest": "king"}}, {"roles": []}):
        assert (await view.post(request(env, bad))).status == 400


# --- Q3: rights, double taps, time limits, a save that fails half way -------------------


def _posts() -> list[Any]:
    return [
        fv.FirewallSettingsView().post,
        fv.FirewallPreviewView().post,
        fv.FirewallApplyView().post,
        fv.FirewallDecideView().post,
        fv.FirewallUndoView().post,
        fv.FirewallDismissView().post,
    ]


async def test_no_route_does_anything_for_somebody_without_rights(env: Env) -> None:
    await env.go(OPEN)  # there is something to undo and to dismiss
    logs = {n: list(r.log) for n, r in env.routers.items()}
    stored = copy.deepcopy(env.store.data)
    run = env.fw.run
    assert run is not None
    body = {
        "enabled": False,
        "routers": ["r0"],
        "ops": [OPEN],
        "token": "x",
        "run": run.id,
        "keep": True,
    }
    for view in (fv.FirewallStateView().get, *_posts()):
        assert (await view(request(env, body, admin=False))).status == 403
    assert {n: r.log for n, r in env.routers.items()} == logs
    assert (env.fw.enabled, env.fw.run, env.store.data) == (True, run, stored)


@pytest.mark.parametrize("answer", ["not_root", "login_refused", "old_openwrt"])
async def test_a_router_without_the_rights_ends_it_in_the_preview(
    env: Env, answer: str
) -> None:
    def refused(_command: str, _data: bytes | None) -> str:
        env.routers["r1"].log.append("asked")
        if answer == "login_refused":
            raise fe.OpenWrtAuthError("x")
        return f"HA_FW error {answer}\n"

    env.routers["r1"].run = refused  # type: ignore[method-assign]
    found = await env.preview(OPEN)
    assert found["token"] is None
    assert [r["error"] for r in found["routers"]] == [None, answer]
    assert env.routers["r0"].log == ["read"] and env.fw.run is None


async def test_rights_lost_after_the_preview_take_it_back_everywhere(env: Env) -> None:
    found = await env.preview(OPEN)
    router, sent = env.routers["r1"], []

    def refused(command: str, _data: bytes | None) -> str:
        sent.append(command)
        raise fe.OpenWrtAuthError("x")

    router.run = refused  # type: ignore[method-assign]
    env.fw.start(found["token"], Context())
    run = await env.until()
    assert (run.state, run.reason) == ("reverted", "router")
    assert {r.entry_id: (r.state, r.reason) for r in run.routers} == {
        "r0": ("old", None),
        "r1": ("error", "login_refused"),
    }
    # asked once, and not again after the refusal
    assert len(sent) == 1 and "confirm" not in env.routers["r0"].log


async def test_a_preview_counts_once_and_not_after_another_change(env: Env) -> None:
    first = (await env.preview(OPEN))["token"]
    second = (await env.preview(OPEN))["token"]
    env.fw.start(second, Context())
    await env.until("waiting")
    run = env.fw.run
    assert run is not None
    env.fw.decide(run.id, False)
    await env.until()
    for token in (first, second):  # the same tap again, or an older page
        with pytest.raises(fe.FirewallError, match="preview_expired"):
            env.fw.start(token, Context())
    assert [r.log.count("apply") for r in env.routers.values()] == [1, 1]


async def test_a_preview_is_too_old_after_ten_minutes(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = (await env.preview(OPEN))["token"]
    later = fe.time.monotonic() + fe.PREVIEW_S + 1
    monkeypatch.setattr(fe.time, "monotonic", lambda: later)
    with pytest.raises(fe.FirewallError, match="preview_expired"):
        env.fw.start(token, Context())
    assert not any("apply" in r.log for r in env.routers.values())


async def test_a_double_tap_tries_and_saves_once(env: Env) -> None:
    token = (await env.preview(OPEN))["token"]
    env.fw.start(token, Context())
    with pytest.raises(fe.FirewallError, match="busy"):
        env.fw.start(token, Context())
    run = await env.until("waiting")
    env.fw.decide(run.id, True)
    env.fw.decide(run.id, True)
    env.fw.decide(run.id, False)  # the first answer stands
    run = await env.until()
    assert run.state == "done"
    for router in env.routers.values():
        assert router.log == ["read", "apply", "status", "confirm"]
    with pytest.raises(fe.FirewallError, match="not_running"):
        env.fw.decide(run.id, True)


async def test_back_stays_back_when_keep_comes_right_after(env: Env) -> None:
    token = (await env.preview(OPEN))["token"]
    env.fw.start(token, Context())
    run = await env.until("waiting")
    env.fw.decide(run.id, False)
    env.fw.decide(run.id, True)
    run = await env.until()
    assert (run.state, run.reason) == ("reverted", "taken_back")
    assert not any("confirm" in r.log for r in env.routers.values())


async def test_two_undos_at_once_are_one(env: Env) -> None:
    await env.go(OPEN)
    found = await asyncio.gather(
        env.fw.async_undo(Context()), env.fw.async_undo(Context()), return_exceptions=True
    )
    refused = [e for e in found if isinstance(e, fe.FirewallError)]
    assert [e.reason for e in refused] == ["busy"] and None in found
    run = await env.until("waiting")
    env.fw.decide(run.id, True)
    assert (await env.until()).state == "done"
    assert [r.log.count("apply") for r in env.routers.values()] == [2, 2]


def test_the_router_waits_three_minutes_and_home_assistant_less() -> None:
    timing = fe.Timing()
    assert (fs.WINDOW_S, timing.window) == (180, 180)
    # Home Assistant gives up first, so "keep" never races the router
    assert 0 < timing.window - timing.save_margin < timing.window
    assert timing.check < timing.window - timing.save_margin
    command = fs.apply_command("0" * 32)
    assert 'while [ "$n" -lt 180 ]' in command
    assert command == fs.apply_command("0" * 32, window_s=timing.window)


async def test_no_answer_from_the_person_takes_it_back_and_too_late_is_refused(
    env: Env,
) -> None:
    env.fw.timing = NO_ANSWER
    before = {n: r.saved for n, r in env.routers.items()}
    token = (await env.preview(OPEN))["token"]
    began = fe.time.monotonic()
    env.fw.start(token, Context())
    run = await env.until()
    waited = fe.time.monotonic() - began
    assert (run.state, run.reason) == ("reverted", "not_confirmed")
    assert NO_ANSWER.window - NO_ANSWER.save_margin <= waited < NO_ANSWER.window
    for name, router in env.routers.items():
        assert router.log == ["read", "apply", "status", "cancel", "status"]
        assert (router.saved, router.live) == (before[name], before[name])
    assert {r.state for r in run.routers} == {"old"}
    with pytest.raises(fe.FirewallError, match="not_running"):
        env.fw.decide(run.id, True)


async def test_keep_in_the_last_moment_is_not_sent_to_a_router(env: Env) -> None:
    env.fw.timing = NO_ANSWER
    token = (await env.preview(OPEN))["token"]
    env.fw.start(token, Context())
    run = await env.until("going_back")
    if run.state == "running":
        with pytest.raises(fe.FirewallError, match="not_ready"):
            env.fw.decide(run.id, True)
    run = await env.until()
    assert run.state == "reverted"
    assert not any("confirm" in r.log for r in env.routers.values())


async def test_a_command_that_runs_into_its_time_limit_is_looked_up_not_repeated(
    env: Env,
) -> None:
    router = env.routers["r1"]
    original = router.run

    def slow(command: str, data: bytes | None) -> str:
        out = original(command, data)
        if router.log[-1] == "apply":
            router.run = original  # type: ignore[method-assign]
            raise OpenWrtConnectionError("no answer over SSH (rc=-1)")
        return out

    router.run = slow  # type: ignore[method-assign]
    run = await env.go(OPEN)
    assert run.state == "done"
    assert router.log == ["read", "apply", "status", "status", "confirm"]


async def test_a_lost_command_that_did_not_arrive_is_not_sent_again(env: Env) -> None:
    router = env.routers["r1"]
    original = router.run

    def lost(command: str, data: bytes | None) -> str:
        if command not in (fs.read_command(), fs.status_command(), fs.cancel_command()):
            router.log.append("apply lost")
            raise OpenWrtConnectionError("x")
        return original(command, data)

    token = (await env.preview(OPEN))["token"]
    router.run = lost  # type: ignore[method-assign]
    env.fw.start(token, Context())
    run = await env.until()
    assert (run.state, run.reason) == ("reverted", "router")
    assert router.log.count("apply lost") == 1 and router.state == "none"
    assert run.item("r1").reason == "no_answer"
    assert run.item("r0").state == "old"


async def test_a_router_that_may_have_it_on_trial_is_never_called_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The answer to the change and to the question after it are both lost."""
    env = Env(monkeypatch, config(*SAFE))
    env.fw.timing = SHORT
    router = env.routers["r0"]
    original = router.run
    silent = False

    def flaky(command: str, data: bytes | None) -> str:
        nonlocal silent
        if silent:
            raise OpenWrtConnectionError("x")
        out = original(command, data)
        if router.log[-1] == "apply":
            silent = True  # it runs on the router, the answer is lost
            raise OpenWrtConnectionError("x")
        return out

    token = (await env.preview(OPEN))["token"]
    router.run = flaky  # type: ignore[method-assign]
    env.fw.start(token, Context())
    run = await env.until()
    assert router.state == "applied"  # the router's own watch takes it back
    assert router.log.count("apply") == 1
    assert (run.state, run.item("r0").state) == ("mixed", "unclear")
    assert run.item("r0").reason == "no_answer"


async def test_a_router_that_was_silent_for_a_moment_is_taken_back_too(
    env: Env,
) -> None:
    router = env.routers["r1"]
    original = router.run
    silent = 0

    def flaky(command: str, data: bytes | None) -> str:
        nonlocal silent
        if silent:
            silent -= 1
            raise OpenWrtConnectionError("x")
        out = original(command, data)
        if router.log[-1] == "apply" and router.log.count("apply") == 1 and not silent:
            if "back" not in router.log:
                router.log.append("back")
                silent = 1  # the answer and the next question are lost
                raise OpenWrtConnectionError("x")
        return out

    token = (await env.preview(OPEN))["token"]
    router.run = flaky  # type: ignore[method-assign]
    env.fw.start(token, Context())
    run = await env.until()
    assert run.state == "reverted"
    assert {r.entry_id: r.state for r in run.routers} == {"r0": "old", "r1": "old"}
    assert "cancel" in router.log and router.state == "reverted"
    assert router.log.count("apply") == 1


async def test_one_router_misses_the_save(env: Env) -> None:
    log = await listed(env)
    router = env.routers["r1"]
    original = router.run

    def window_over(command: str, data: bytes | None) -> str:
        if command == fs.confirm_command():
            router.back()  # its three minutes ended just before
        return original(command, data)

    router.run = window_over  # type: ignore[method-assign]
    run = await env.go(OPEN)
    assert (run.state, run.reason) == ("mixed", "not_saved")
    assert {r.entry_id: r.state for r in run.routers} == {"r0": "saved", "r1": "old"}
    assert fm.decide(env.routers["r0"].saved, "lan", "guest")[0] is True
    assert fm.decide(router.saved, "lan", "guest")[0] is not True
    # the list of changes names the router that has it, and only that one
    (row,) = await log.async_rows()
    assert row["routers"] == ["Router r0"]
    # nothing is tried again by itself; the person may take it back on r0
    assert [r.log.count("apply") for r in env.routers.values()] == [1, 1]
    assert env.fw.status()["can_undo"] is True
    assert env.store.data["run"]["state"] == "mixed"


async def test_a_router_that_is_gone_while_saving_is_unclear(env: Env) -> None:
    router = env.routers["r1"]
    original = router.run

    def gone(command: str, data: bytes | None) -> str:
        if command == fs.confirm_command():
            router.dead = True
        return original(command, data)

    router.run = gone  # type: ignore[method-assign]
    token = (await env.preview(OPEN))["token"]
    env.fw.start(token, Context())
    run = await env.until("waiting")
    env.fw.timing = SHORT  # from here on the trial may run out
    env.fw.decide(run.id, True)
    run = await env.until()
    assert (run.state, run.reason) == ("mixed", "not_saved")
    assert {r.entry_id: (r.state, r.reason) for r in run.routers} == {
        "r0": ("saved", None),
        "r1": ("unclear", "no_answer"),
    }
    assert router.log.count("apply") == 1
    # a restart reads the result and sends nothing
    logs = {n: list(r.log) for n, r in env.routers.items()}
    again = fe.Firewall(env.hass, store=env.store)
    await again.async_load()
    assert again.run is not None and again.run.state == "mixed"
    assert {n: r.log for n, r in env.routers.items()} == logs


async def test_a_restart_while_saving_says_unclear_and_sends_nothing(env: Env) -> None:
    await env.go(OPEN)
    saved = env.store.data
    saved["run"].update(state="running", phase="saving")
    saved["run"]["routers"][0]["state"] = "saved"
    saved["run"]["routers"][1]["state"] = "tried"
    logs = {n: list(r.log) for n, r in env.routers.items()}
    again = fe.Firewall(env.hass, store=env.store)
    await again.async_load()
    assert again.run is not None
    assert (again.run.state, [r.state for r in again.run.routers]) == (
        "mixed",
        ["saved", "unclear"],
    )
    assert {n: r.log for n, r in env.routers.items()} == logs
    assert env.store.data["run"]["state"] == "mixed"
