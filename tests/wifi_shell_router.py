"""A router made of files, for the real commands of ``wifi_pass_shell``.

The commands run unchanged in ``sh``; only the programs they call (``uci``,
``ubus``, ``jsonfilter``, ``iw``, ``wifi``, ``sleep``, ``date``, ``id``) are
small stand-ins in a temporary directory. They answer in the format of OpenWrt
25.12 (netifd's ``network.wireless status``, hostapd's ``get_status``).

What it is good for: order and number of commands, which access points a
change watches, what a refusal leaves behind. What it cannot show: real radio.
That is ``scripts/openwrt_vm_wifi_password_test.py``.

Time is counted, not waited: every ``sleep N`` adds N seconds to the router's
clock. ``slow`` makes a second last a moment of real time, for two commands
that race.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from custom_components.openwrt_router import wifi_pass_shell as ws

SSID = "Test Net"
OLD, NEW = "old-Secret-17", "new 'Secret' $HOME"

# One program for every name; the state is one JSON file behind a lock.
_TOOL = r'''
import fcntl, json, os, re, shlex, sys
root = os.environ["ROOT"]
name, args = sys.argv[1], sys.argv[2:]

def clock():
    with open(root + "/ticks") as f:
        return sum(float(x) for x in f.read().split())

# reads a pipe: must not hold the lock the writer waits for
if name == "jsonfilter":
    text = sys.stdin.read()
    data = json.loads(text) if text.strip() else None
    expr = args[args.index("-e") + 1]
    if data is None:
        sys.exit(1)
    if expr == "@.status":
        print(data["status"])
    elif m := re.fullmatch(r'@\.\*\.interfaces\[@\.section="([^"]*)"\]\.ifname', expr):
        for radio in data.values():
            for item in radio["interfaces"]:
                if item["section"] == m.group(1) and "ifname" in item:
                    print(item["ifname"])
    elif m := re.fullmatch(r'@(?:\.([A-Za-z_]\w*)|\["(\w+)"\])?\.(\w+)', expr):
        part = m.group(1) or m.group(2)
        value = (data.get(part, {}) if part else data).get(m.group(3))
        if value is None:
            sys.exit(1)
        # jsonfilter prints a boolean as a word
        print(str(value).lower() if isinstance(value, bool) else value)
    elif re.match(r"@\.\d", expr):  # no name for jsonfilter
        sys.exit(1)
    else:
        sys.exit(f"jsonfilter stand-in: {expr}")
    sys.exit(0)

lock = open(root + "/lock", "w")
fcntl.flock(lock, fcntl.LOCK_EX)
with open(root + "/state.json") as f:
    S = json.load(f)
now = clock()

def save():
    with open(root + "/state.json.new", "w") as f:
        json.dump(S, f)
    os.replace(root + "/state.json.new", root + "/state.json")

def trace(what):
    # which shell did it (never a value): a rare race then shows who raced
    S.setdefault("trace", []).append([os.getppid(), what])

def view():
    out = {k: dict(v) for k, v in S["saved"].items()}
    for k, v in S["pending"].items():
        out.setdefault(k, {}).update(v)
    return out

def started(item):
    at = item.get("ready_at")
    return at is None or now >= at

def radio_of(section):
    return S["radios"].get(view().get(section, {}).get("device"), {})

def status_of(section):
    """hostapd's word, or None when there is no such interface."""
    run = S["ifaces"].get(section)
    if run is None or not run.get("on", True):
        return None
    if not started(radio_of(section)) or not started(run):
        return run.get("before")
    # A radar channel: hostapd listens for a minute before it sends. 25.12.7 does
    # not answer for the interface meanwhile (seen in the virtual machine): that
    # is "ready_at" without "before". "radar" is a router that does say so.
    return "DFS" if section in S.get("radar", ()) else "ENABLED"

def all_nets_down(section):
    nets = view().get(section, {}).get("network", "").split()
    return bool(nets) and all(net in S.get("nets_down", ()) for net in nets)

def has_ifname(section):
    run = S["ifaces"].get(section)
    if run is None or not run.get("on", True):
        return False
    # netifd names the interfaces once the radio is up; hostapd may need longer
    # an answer with a gap: the interface runs, its name is missing
    if now < run.get("unnamed_until", 0):
        return False
    # netifd leaves an interface out when every network of it is down
    if all_nets_down(section):
        return False
    return started(radio_of(section)) and not radio_of(section).get("off")

if name == "id":
    print(0)
elif name == "date":
    print(int(now))
elif name == "uci":
    args = [a for a in args if a not in ("-q", "-X")]
    cmd, rest = args[0], args[1:]
    if cmd == "changes":
        for sec, opts in S["pending"].items():
            for opt, val in opts.items():
                print(f"wireless.{sec}.{opt}='{val}'")
    elif cmd == "show":
        cfg = view()
        want = rest[0].split(".", 1)[1] if "." in rest[0] else None
        if want and want.startswith("@"):
            index = int(re.search(r"\[(\d+)\]", want).group(1))
            names = [k for k, v in cfg.items() if v[".type"] == "wifi-iface"]
            want = names[index] if index < len(names) else "?"
        for sec, opts in cfg.items():
            if want not in (None, sec):
                continue
            print(f"wireless.{sec}={opts['.type']}")
            for opt, val in opts.items():
                if opt != ".type":
                    print(f"wireless.{sec}.{opt}='{val}'")
    elif cmd == "get":
        _, sec, opt = rest[0].split(".")
        val = view().get(sec, {}).get(opt)
        if val is None:
            sys.exit(1)
        print(val)
    elif cmd == "batch":
        trace("uci batch")
        for line in sys.stdin.read().splitlines():
            verb, what = shlex.split(line)
            path, val = what.split("=", 1)
            _, sec, opt = path.split(".")
            if S.get("deaf_uci"):
                continue
            S["pending"].setdefault(sec, {})[opt] = val
        save()
    elif cmd == "set":
        path, val = rest[0].split("=", 1)
        _, sec, opt = path.split(".")
        S["pending"].setdefault(sec, {})[opt] = val
        save()
    elif cmd == "commit":
        for sec, opts in S["pending"].items():
            S["saved"].setdefault(sec, {}).update(opts)
        S["pending"] = {}
        S["calls"].append([now, "uci commit"])
        trace("uci commit")
        save()
    elif cmd == "revert":
        S["pending"] = {}
        trace("uci revert")
        save()
elif name == "wifi":
    S["calls"].append([now, "wifi " + " ".join(args)])
    trace("wifi " + args[0])
    cfg = view()
    for sec, run in S["ifaces"].items():
        opts = cfg.get(sec, {})
        if args[0] == "up" and len(args) > 1 and opts.get("device") != args[1]:
            continue
        rad = S["radios"].get(opts.get("device"), {})
        if args[0] == "up":  # also what was taken down by hand
            rad.pop("off", None)
            rad.pop("autostart", None)
        run["on"] = (
            opts.get("disabled") != "1"
            and cfg.get(opts.get("device"), {}).get("disabled") != "1"
            and not rad.get("off")
            and not all_nets_down(sec)
        )
        run["key"] = opts.get("key")
        # OpenWrt 25.12.7 beside a mesh: a reload leaves it silent, a restart
        # of the radio brings it back
        run["silent"] = args[0] == "reload" and sec in S["silent_after_reload"]
        run.pop("ready_at", None)
        run.pop("before", None)
    save()
elif name == "ubus":
    if args[0] == "-t":  # how long to wait for the answer
        limit, args = float(args[1]), args[2:]
    else:
        limit = 30.0  # the default of ubus

    def give_up():
        with open(root + "/ticks", "a") as f:
            f.write(f"{limit}\n")
        sys.exit(7)

    if args[:2] == ["call", "network.wireless"]:
        if now < S.get("mute_until", 0):  # netifd does not answer
            give_up()
        cfg, out = view(), {}
        for rname, radio in S["radios"].items():
            up = started(radio) and not radio.get("off")
            out[rname] = {
                "up": up,
                "pending": not started(radio),
                "autostart": radio.get("autostart", True),
                # what was loaded last, not what is in the file now
                "disabled": radio.get(
                    "loaded_off", cfg.get(rname, {}).get("disabled") == "1"
                ),
                "retry_setup_failed": radio.get("failed", False),
                "interfaces": [
                    {"section": sec, **({"ifname": "if-" + sec} if has_ifname(sec) else {})}
                    for sec, opts in cfg.items()
                    if opts.get("device") == rname
                ],
            }
        print(json.dumps(out))
    elif args[:3] == ["call", "network.interface", "status"]:
        net = json.loads(args[3])["interface"]
        if net not in S.get("nets", ()):
            sys.exit(4)
        print(json.dumps({"up": False, "autostart": net not in S["nets_down"]}))
    elif args[0] == "call" and args[1].startswith("hostapd."):
        if S.get("hostapd_mute"):
            give_up()
        word = status_of(args[1][len("hostapd.if-"):])
        if word is None:
            sys.exit(4)
        print(json.dumps({"status": word}))
elif name == "iw":
    sec = args[1][len("if-"):]
    run = S["ifaces"].get(sec, {})
    if status_of(sec) == "ENABLED" and not run.get("silent"):
        print("\tchannel 11 (2462 MHz), width: 20 MHz")
'''
# mkdir as on the router (BusyBox): the system call decides, so of two that ask
# at the same moment exactly one gets the directory. The mkdir of the machine
# the tests run on is no stand-in for that: on Ubuntu 26.04 (Rust coreutils) two
# racing calls both returned 0 for one directory (GitHub, 2027-01-01; the notes
# below showed it). Who asked for the two markers and what it got is noted.
_MKDIR = """#!/bin/sh
__PYTHON__ -S -E -c 'import os, sys
for path in sys.argv[1:]:
    try:
        os.mkdir(path)
    except OSError as err:
        sys.stderr.write("mkdir: %s: %s\\n" % (path, err.strerror))
        sys.exit(1)' "$@"
rc=$?
case "$*" in */decided|*/applied) echo "$PPID ${*##*/} $rc" >>"$ROOT/mkdirs";; esac
exit $rc
"""
_SLEEP = """#!/bin/sh
echo "$1" >>"$ROOT/ticks"
[ -s "$ROOT/slow" ] && exec "$(cat "$ROOT/real_sleep")" "$(cat "$ROOT/slow")"
exit 0
"""


def radio(**more: Any) -> dict[str, Any]:
    return {".type": "wifi-device", "band": "2g", **more}


def ap(device: str = "radio0", ssid: str = SSID, key: str = OLD, **more: Any) -> dict:
    return {
        ".type": "wifi-iface",
        "device": device,
        "mode": "ap",
        "ssid": ssid,
        "encryption": "psk2",
        "key": key,
        **more,
    }


class ShellRouter:
    """One router in ``root``; ``run`` sends it a command of the integration."""

    def __init__(self, root: Path, config: dict[str, dict[str, Any]]) -> None:
        self.root = root
        self.work = root / "work"
        bin_dir = root / "bin"
        bin_dir.mkdir()
        (root / "run").mkdir()
        (bin_dir / "tool.py").write_text(_TOOL)
        for name in ("uci", "ubus", "jsonfilter", "iw", "wifi", "date", "id"):
            path = bin_dir / name
            path.write_text(
                f'#!/bin/sh\nexec {sys.executable} -S -E "{bin_dir}/tool.py" {name} "$@"\n'
            )
            path.chmod(0o755)
        (bin_dir / "sleep").write_text(_SLEEP)
        (bin_dir / "sleep").chmod(0o755)
        real = subprocess.run(
            ["sh", "-c", "command -v sleep"], capture_output=True, text=True, check=True
        )
        (root / "real_sleep").write_text(real.stdout.strip())
        (root / "mkdirs").write_text("")
        (bin_dir / "mkdir").write_text(_MKDIR.replace("__PYTHON__", sys.executable))
        (bin_dir / "mkdir").chmod(0o755)
        (root / "ticks").write_text("0\n")
        (root / "slow").write_text("")
        radios = {n: {} for n, s in config.items() if s[".type"] == "wifi-device"}
        ifaces = {
            n: {"on": s.get("disabled") != "1", "key": s.get("key")}
            for n, s in config.items()
            if s[".type"] == "wifi-iface"
        }
        self._write(
            {
                "saved": config,
                "pending": {},
                "radios": radios,
                "ifaces": ifaces,
                "silent_after_reload": [],
                "radar": [],
                "calls": [],
            }
        )
        self.env = {
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "ROOT": str(root),
        }

    # --- the state -----------------------------------------------------------

    def _write(self, state: dict[str, Any]) -> None:
        (self.root / "state.json").write_text(json.dumps(state))

    @property
    def state(self) -> dict[str, Any]:
        for _ in range(50):  # the stand-ins swap the file
            try:
                return json.loads((self.root / "state.json").read_text())
            except (FileNotFoundError, json.JSONDecodeError):
                time.sleep(0.01)
        raise AssertionError("no state")

    def change(self, **parts: Any) -> None:
        """Set parts of the state, e.g. ``radios={...}``; only between commands."""
        state = self.state
        for key, value in parts.items():
            if isinstance(value, dict):
                for name, more in value.items():
                    state[key].setdefault(name, {}).update(more)
            else:
                state[key] = value
        self._write(state)

    @property
    def clock(self) -> float:
        return sum(float(x) for x in (self.root / "ticks").read_text().split())

    def slow(self, second: float) -> None:
        """From now on a second of the router lasts ``second`` real seconds."""
        (self.root / "slow").write_text(str(second) if second else "")

    def calls(self, word: str = "") -> list[str]:
        return [c for _at, c in self.state["calls"] if c.startswith(word)]

    def key(self, section: str, *, saved: bool = True) -> str | None:
        state = self.state
        value = state["saved"][section].get("key")
        if not saved:
            value = state["pending"].get(section, {}).get("key", value)
        return value

    def files(self) -> list[str]:
        return sorted(p.name for p in self.work.iterdir()) if self.work.exists() else []

    # --- commands ------------------------------------------------------------

    def command(self, command: str) -> str:
        """The command as the router gets it, with this router's paths."""
        return command.replace(ws.WORK_DIR, str(self.work)).replace(
            "/var/run/hostapd-", f"{self.root}/run/hostapd-"
        )

    def run(self, command: str, data: bytes = b"", *, wait: bool = False) -> ws.Reply:
        """Send one command; ``wait`` also waits for what it left running."""
        text = self.command(command) + ("; wait" if wait else "")
        self.write_hostapd()
        done = subprocess.run(
            ["sh", "-c", text],
            input=data,
            env=self.env,
            capture_output=True,
            check=False,
            timeout=60,
        )
        out = done.stdout.decode()
        for secret in (OLD, NEW):
            assert secret not in out
        # what the router looked like, so a rare race shows its cause in the log
        assert done.stderr == b"", (
            done.stderr,
            command.rsplit("; ", 2)[-1][:60],
            self.files(),
            self.calls()[-12:],
            self.state.get("trace", [])[-24:],
            (self.root / "mkdirs").read_text().split("\n"),
        )
        return ws.parse_output(out)

    def write_hostapd(self) -> None:
        """hostapd's own file, as status_command reads it."""
        lines = []
        for section, run in self.state["ifaces"].items():
            if run.get("on", True) and run.get("key"):
                lines += [f"bss=if-{section}", f"wpa_passphrase={run['key']}"]
        (self.root / "run" / "hostapd-phy0.conf").write_text("\n".join(lines) + "\n")

    def busy(self) -> bool:
        """Something a command left behind still runs (watchdog, watch)."""
        mark = f"ROOT={self.root}".encode()
        for path in Path("/proc").glob("[0-9]*/environ"):
            try:
                if mark in path.read_bytes().split(b"\0"):
                    return True
            except OSError:
                continue
        return False

    def settle(self, within: float = 60.0) -> None:
        """Wait for the end of everything that runs on the router."""
        until = time.monotonic() + within
        while self.busy():
            assert time.monotonic() < until, "the router does not come to rest"
            time.sleep(0.05)

    def settle_until_applied(self, within: float = 30.0) -> None:
        """Wait until the new value is set and the radios were reloaded."""
        until = time.monotonic() + within
        while not self.calls("wifi reload"):
            assert time.monotonic() < until, "the change was never set"
            time.sleep(0.02)

    def sending(self) -> dict[str, bool]:
        """Access point -> it really sends (hostapd up and a channel)."""
        return {
            section: bool(run.get("on", True)) and not run.get("silent")
            for section, run in self.state["ifaces"].items()
        }

    def arm(self, *sections: str, new: str = NEW) -> ws.Reply:
        return self.run(ws.arm_command(sections), ws.secret_input(SSID, new))

    def status(self) -> ws.Reply:
        return self.run(ws.status_command())

    def result(self, within: float = 20.0) -> str:
        """The router's own word once the change has ended."""
        until = time.monotonic() + within
        while time.monotonic() < until:
            path = self.work / "result"
            if path.exists() and (text := path.read_text().strip()):
                return text
            time.sleep(0.02)
        return self.status().state
