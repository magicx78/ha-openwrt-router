"""Q13: the parts of the OpenWrt VM scripts that decide without a machine.

What the relay does when a server of OpenWrt stumbles (simulated on this
machine, never the real one), and how the serial console comes back after it
lost a character. The console test drives a real shell on a pseudo terminal.
"""

from __future__ import annotations

import http.client
import importlib
import io
import os
import pty
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from email.message import Message
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
INDEX = "/json/v1/releases/25.12.7/packages/x86_64-index.json"


@pytest.fixture
def scripts(monkeypatch: pytest.MonkeyPatch) -> Iterator[SimpleNamespace]:
    """Both scripts, without pyroute2 (only the machine's network needs it)."""
    fake = ModuleType("pyroute2")
    fake.NetNS, fake.netns = object, SimpleNamespace()  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pyroute2", fake)
    monkeypatch.syspath_prepend(str(SCRIPTS))
    names = ("openwrt_vm_test", "openwrt_vm_firmware_test")
    for name in names:
        monkeypatch.delitem(sys.modules, name, raising=False)
    vmt, fwt = (importlib.import_module(name) for name in names)
    yield SimpleNamespace(vmt=vmt, fwt=fwt)
    for name in names:
        sys.modules.pop(name, None)


class Upstream:
    """The servers of OpenWrt: answers from a list, the last one for ever."""

    def __init__(self, *answers: int | Exception) -> None:
        self.answers = list(answers)
        self.asked: list[tuple[str, str]] = []
        self.waited: list[float] = []
        self.now = 0.0

    def open(self, request: urllib.request.Request, timeout: float) -> Any:
        self.asked.append((request.get_method(), request.full_url))
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        if answer >= 400:
            raise urllib.error.HTTPError(
                request.full_url, answer, "", Message(), io.BytesIO(b"sorry")
            )
        reply = io.BytesIO(b"{}")
        reply.status, reply.headers = answer, {}  # type: ignore[attr-defined]
        return reply

    def sleep(self, seconds: float) -> None:
        self.waited.append(seconds)
        self.now += seconds


@pytest.fixture
def ask(scripts: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> Any:
    """``ask(upstream, method, path)``: what the router gets."""
    fwt = scripts.fwt
    fwt.Relay.outages.clear()

    def _ask(up: Upstream, method: str, path: str, data: bytes | None = None) -> Any:
        clock = SimpleNamespace(sleep=up.sleep, monotonic=lambda: up.now)
        monkeypatch.setattr(fwt, "time", clock)
        monkeypatch.setattr(fwt.urllib.request, "urlopen", up.open)
        request = urllib.request.Request(
            "http://upstream.invalid" + path, data=data, method=method
        )
        return fwt.fetch(request, path)[0]

    _ask.outages = fwt.Relay.outages  # type: ignore[attr-defined]
    return _ask


# --- a read may be repeated, and only so often ----------------------------------------


@pytest.mark.parametrize(
    "first",
    [
        500,
        503,
        http.client.IncompleteRead(b"x", 9),
        urllib.error.URLError("refused"),
        TimeoutError(),
    ],
    ids=str,
)
@pytest.mark.parametrize("path", [INDEX, "/up/releases/25.12.7/packages/a.apk"])
def test_one_stumble_of_a_read_is_bridged(ask: Any, first: Any, path: str) -> None:
    up = Upstream(first, 200)
    assert ask(up, "GET", path) == 200
    assert len(up.asked) == 2
    assert ask.outages == []


def test_a_lasting_500_stays_an_error(ask: Any) -> None:
    up = Upstream(500)
    assert ask(up, "GET", INDEX) == 500
    assert len(up.asked) == 4 and sum(up.waited) == 12
    assert ask.outages == [f"GET {INDEX}: 500"]


def test_a_slow_outage_ends_before_the_router_gives_up(
    ask: Any, scripts: SimpleNamespace
) -> None:
    up = Upstream(500)
    real = up.open

    def slow(request: Any, timeout: float) -> Any:
        up.now += 14
        return real(request, timeout)

    up.open = slow  # type: ignore[method-assign]
    assert ask(up, "GET", INDEX) == 500
    assert len(up.asked) == 2 and up.now <= scripts.fwt.PATIENCE


@pytest.mark.parametrize(
    ("each", "asked"), [(14, 2), (16, 2), (29, 1), (29.5, 1), (40, 1)]
)
@pytest.mark.parametrize("answer", [502, None], ids=["502", "silence"])
def test_all_attempts_share_one_limit(
    ask: Any, scripts: SimpleNamespace, each: float, asked: int, answer: int | None
) -> None:
    """A lasting 502, or nothing at all, each time after ``each`` seconds."""
    up = Upstream(answer or TimeoutError())
    real, allowed = up.open, []

    def slow(request: Any, timeout: float) -> Any:
        allowed.append(timeout)
        up.now += min(each, timeout)
        if each > timeout:
            raise TimeoutError
        return real(request, timeout)

    up.open = slow  # type: ignore[method-assign]
    assert ask(up, "GET", INDEX) == 502
    assert len(up.asked) + (each > allowed[-1]) == asked == len(allowed)
    assert up.now <= scripts.fwt.PATIENCE
    assert len(ask.outages) == 1


def test_a_short_502_is_bridged_within_the_limit(ask: Any) -> None:
    up = Upstream(502, 502, 200)
    assert ask(up, "GET", INDEX) == 200
    assert up.waited == [1, 3] and ask.outages == []


def test_an_answer_after_the_limit_does_not_count(ask: Any) -> None:
    """Complete, but only when the router has long given up."""
    up = Upstream(200)
    real = up.open

    def late(request: Any, timeout: float) -> Any:
        up.now += 31
        return real(request, timeout)

    up.open = late  # type: ignore[method-assign]
    assert ask(up, "GET", INDEX) == 502
    assert ask.outages == [f"GET {INDEX}: 502 (relay: no complete answer in time)"]


class RealServer:
    """A server on this machine that says nothing, or trickles without end."""

    def __init__(self, begin: bytes, drop: bytes) -> None:
        self._begin, self._drop = begin, drop
        self._over = threading.Event()
        self.asked = 0
        self._listen = socket.create_server(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self._listen.getsockname()[1]}"
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        try:
            while True:
                caller, _ = self._listen.accept()
                self.asked += 1
                threading.Thread(
                    target=self._answer, args=(caller,), daemon=True
                ).start()
        except OSError:
            pass

    def _answer(self, caller: socket.socket) -> None:
        with caller:
            try:
                caller.recv(65536)
                caller.sendall(self._begin)
                while not self._over.wait(0.05):
                    caller.sendall(self._drop)
            except OSError:
                pass

    def close(self) -> None:
        self._over.set()
        self._listen.close()


OK_BEGINS = b"HTTP/1.1 200 OK\r\nContent-Length: 999999\r\n"


@pytest.mark.parametrize(
    ("begin", "drop"),
    [
        (b"", b""),
        (OK_BEGINS + b"\r\n", b""),
        (OK_BEGINS, b"X-More: 1\r\n"),
        (OK_BEGINS + b"\r\n", b"x"),
        (b"HTTP/1.1 502 Bad\r\nContent-Length: 999999\r\n\r\n", b"x"),
    ],
    ids=["no answer", "no body", "head trickles", "body trickles", "502 trickles"],
)
def test_the_limit_holds_while_an_answer_is_read(
    scripts: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    begin: bytes,
    drop: bytes,
) -> None:
    """Real sockets and a real clock: each byte would restart a socket's limit."""
    fwt = scripts.fwt
    fwt.Relay.outages.clear()
    monkeypatch.setattr(fwt, "PATIENCE", 0.5)
    server = RealServer(begin, drop)
    began = time.monotonic()
    try:
        status = fwt.fetch(urllib.request.Request(server.url + INDEX), INDEX)[0]
        took = time.monotonic() - began
    finally:
        server.close()
    assert status == 502 and server.asked == 1
    assert took < 5  # generous: a busy computer, not a second attempt
    assert len(fwt.Relay.outages) == 1


@pytest.mark.parametrize("ends", [False, True], ids=["502", "silence"])
def test_an_order_keeps_its_own_limit_and_goes_out_once(
    ask: Any, scripts: SimpleNamespace, ends: bool
) -> None:
    up = Upstream(TimeoutError() if ends else 502)
    real, allowed = up.open, []

    def note(request: Any, timeout: float) -> Any:
        allowed.append(timeout)
        return real(request, timeout)

    up.open = note  # type: ignore[method-assign]
    assert ask(up, "POST", "/api/v1/build", b"{}") == 502
    assert allowed == [scripts.fwt.ONCE] and up.waited == []


@pytest.mark.parametrize(
    ("method", "path", "data"),
    [
        ("POST", "/api/v1/build", b"{}"),
        ("GET", "/api/v1/build/abc", None),
        ("GET", "/store/abc/image.bin", None),
        ("POST", INDEX, b"{}"),
        ("PUT", INDEX, None),
    ],
)
def test_orders_progress_and_images_go_through_once(
    ask: Any, method: str, path: str, data: bytes | None
) -> None:
    up = Upstream(500, 200)
    assert ask(up, method, path, data) == 500
    assert len(up.asked) == 1 and up.waited == []
    assert ask.outages == [f"{method} {path}: 500"]


@pytest.mark.parametrize("status", [400, 404, 429])
def test_a_clear_no_is_not_asked_again(ask: Any, status: int) -> None:
    up = Upstream(status, 200)
    assert ask(up, "GET", INDEX) == status
    assert len(up.asked) == 1 and ask.outages == []


# --- an outage that lasts keeps the release shut -----------------------------------------


@pytest.mark.parametrize("broken", [False, True])
def test_a_lasting_500_ends_in_a_red_run_and_a_closed_gate(
    scripts: SimpleNamespace,
    ask: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    broken: bool,
) -> None:
    """From the server's answer over the script's exit code to the gate."""
    fwt, vmt = scripts.fwt, scripts.vmt

    def run(self: Any) -> None:
        status = ask(Upstream(500 if broken else 200), "GET", INDEX)
        # what firmware_shell makes of an owut that ends with an error
        self.expect("the check passes", None if status == 200 else "check_failed", None)

    machine = SimpleNamespace(setup=lambda: None, close=lambda: None)
    monkeypatch.setattr(vmt, "Vm", lambda _image: machine)
    monkeypatch.setattr(fwt, "netns", SimpleNamespace(listnetns=list))
    monkeypatch.setattr(fwt, "_relay", lambda: None)
    monkeypatch.setattr(fwt.FirmwareChecks, "run", run)
    monkeypatch.setattr(sys, "argv", ["x", "--image", "none.img"])
    code = fwt.main()
    assert code == int(broken)
    said = capsys.readouterr().out
    assert (f"without an answer:\n     GET {INDEX}: 500" in said) is broken

    gate = importlib.import_module("release_gate")
    passed = {"result": "success", "outputs": {}}
    needs = dict.fromkeys(("checks", "hassfest", "hacs"), passed)
    needs["scope"] = {
        "result": "success",
        "outputs": {"base": "v1.0.0", "vm": "true", "beta": ""},
    }
    needs["beta"] = {"result": "skipped", "outputs": {}}
    needs["vm"] = {"result": "failure" if code else "success", "outputs": {}}
    assert bool(gate.verdict(needs)) is broken


@pytest.mark.parametrize("error", ["owut_failed", None])
def test_without_owut_the_run_stops_and_names_the_server(
    scripts: SimpleNamespace, error: str | None
) -> None:
    """One missing download is one failure, and owut is not installed twice."""
    fwt = scripts.fwt
    outage = "GET /up/packages.adb: 502 (relay: IncompleteRead)"
    fwt.Relay.outages[:] = [outage] if error else []
    checks = object.__new__(fwt.FirmwareChecks)
    checks.failed = 0
    checks.vm = SimpleNamespace(sh=lambda *_: "")
    checks.fw = SimpleNamespace(
        state_command=lambda: "state",
        check_command=lambda _version: "check",
        prepare_command=lambda: "prepare",
    )
    asked: list[str] = []

    def answer(command: str) -> Any:
        asked.append(command)
        failed = {"check": "no_owut", "prepare": error}.get(command)
        return SimpleNamespace(
            error=failed, packages=frozenset({"apk"}), values={}, log=""
        )

    checks.ask = answer
    if error is None:
        checks.prepare()
        assert (checks.failed, asked.count("prepare")) == (0, 2)
        return
    with pytest.raises(scripts.vmt.VmError) as stopped:
        checks.prepare()
    assert error in str(stopped.value) and outage in str(stopped.value)
    assert (checks.failed, asked.count("prepare")) == (1, 1)


# --- the serial console -------------------------------------------------------------------


class Console:
    """A real shell behind a serial line that swallows one chosen character.

    The router's shell runs as root, where ``dmesg -n 1`` is silent. Whoever runs
    the tests may not be root, and its complaint would read as a garbled answer.
    """

    def __init__(self, swallow: bytes, nth: int) -> None:
        shell = shutil.which("dash") or "/bin/sh"
        self._tty, other = pty.openpty()
        # Leader of its own session: the terminal it opens is its own, so
        # Ctrl-C reaches it as on a real console.
        self._shell = subprocess.Popen(
            [shell, "-c", f'exec {shell} -i <>"$0" >&0 2>&1', os.ttyname(other)],
            env={"PS1": "root@vm:~# ", "PATH": f"{self._as_root()}:{os.defpath}"},
            start_new_session=True,
        )
        self.ours, self._theirs = socket.socketpair()
        self._swallow, self._left = swallow, nth
        for work in (self._to_shell, self._from_shell):
            threading.Thread(target=work, daemon=True).start()

    def _as_root(self) -> str:
        self._bin = tempfile.TemporaryDirectory()
        quiet = Path(self._bin.name, "dmesg")
        quiet.write_text('#!/bin/sh\n[ "$*" = "-n 1" ]\n')
        quiet.chmod(0o755)
        return self._bin.name

    def _to_shell(self) -> None:
        try:
            while data := self._theirs.recv(4096):
                out = b""
                for byte in (bytes([b]) for b in data):
                    if byte == self._swallow and self._left:
                        self._left -= 1
                        if not self._left:
                            continue
                    out += byte
                os.write(self._tty, out)
        except OSError:
            pass

    def _from_shell(self) -> None:
        try:
            while data := os.read(self._tty, 4096):
                self._theirs.sendall(data)
        except OSError:
            pass

    def close(self) -> None:
        self._shell.kill()
        self._shell.wait()
        for end in (self.ours, self._theirs):
            end.close()
        self._bin.cleanup()


@pytest.mark.parametrize(
    ("swallow", "nth"),
    [(b"", 0), (b"'", 1), (b"'", 4), (b"\n", 1), (b"\n", 2), (b";", 1)],
    ids=["nothing", "first quote", "last quote", "Enter", "end of line", "semicolon"],
)
def test_the_console_comes_back_after_a_lost_character(
    scripts: SimpleNamespace, swallow: bytes, nth: int
) -> None:
    console = Console(swallow, nth)
    vm = object.__new__(scripts.vmt.Vm)
    vm._count, vm._buffer, vm._serial = 0, b"", console.ours
    try:
        vm._shell()
        assert vm.sh("echo it works") == "it works"
    finally:
        console.close()


def test_the_console_comes_back_from_an_open_line_of_an_earlier_command(
    scripts: SimpleNamespace,
) -> None:
    """``_booted`` asks for the shell again after an answer that never came."""
    console = Console(b"'", 1)
    vm = object.__new__(scripts.vmt.Vm)
    vm._count, vm._buffer, vm._serial = 0, b"", console.ours
    try:
        vm._until(b"root@", 5)
        with pytest.raises(scripts.vmt.VmError):
            vm.sh("echo lost", 1)
        vm._shell()
        assert vm.sh("echo it works") == "it works"
    finally:
        console.close()


def test_a_console_without_a_shell_says_what_it_heard(
    scripts: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    vmt = scripts.vmt
    vm = object.__new__(vmt.Vm)
    vm._buffer = b""
    sent: list[bytes] = []
    vm._serial = SimpleNamespace(sendall=sent.append)

    def silence(_self: Any, marker: bytes, _timeout: float) -> bytes:
        raise vmt.VmError(f"no {marker!r}: b'Kernel panic'")

    monkeypatch.setattr(vmt.Vm, "_until", silence)
    with pytest.raises(vmt.VmError, match="Kernel panic"):
        vm._shell()
    assert set(sent) == {b"\n"} and len(sent) == 60  # never Ctrl-C into the boot


# --- the simulated router decides its markers as BusyBox does ------------------------------


def test_the_simulated_mkdir_has_one_winner_whatever_the_machine_has(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The mkdir of the Rust coreutils (Ubuntu 26.04) says success when the
    directory appeared meanwhile. The one of this machine always says so here."""
    from wifi_shell_router import ShellRouter

    lax = tmp_path / "lax"
    lax.mkdir()
    (lax / "mkdir").write_text("#!/bin/sh\nexit 0\n")
    (lax / "mkdir").chmod(0o755)
    monkeypatch.setenv("PATH", f"{lax}:{os.environ['PATH']}")
    root = tmp_path / "router"
    root.mkdir()
    box = ShellRouter(root, {})
    marker = tmp_path / "decided"
    codes = [
        subprocess.run(
            ["sh", "-c", 'mkdir "$0" 2>/dev/null', str(marker)],
            env=box.env,
            check=False,
        ).returncode
        for _ in range(2)
    ]
    assert codes == [0, 1] and marker.is_dir()


# --- packages a test needs ----------------------------------------------------------


class _Apk:
    """A machine whose package manager answers as given."""

    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.commands: list[str] = []

    def sh(self, command: str, _timeout: int = 60) -> str:
        self.commands.append(command)
        return self.answer


def test_missing_packages_stop_the_run_and_name_the_server(
    scripts: SimpleNamespace,
) -> None:
    """Otherwise every later check fails and looks like a fault of ours."""
    outage = "GET /up/wpad-mbedtls.apk: 502"
    scripts.fwt.Relay.outages.append(outage)
    vm = _Apk("ERROR: wpad-mbedtls: unexpected end of file\n1 error; 30 MiB in 99")
    with pytest.raises(scripts.vmt.VmError) as stopped:
        scripts.fwt.add_packages(vm, "iw wpad-mbedtls")
    assert "1 error" in str(stopped.value) and outage in str(stopped.value)
    assert len(vm.commands) == 1  # an installation is never repeated


def test_installed_packages_let_the_run_go_on(scripts: SimpleNamespace) -> None:
    vm = _Apk("(1/1) Installing iw (6.9)\nOK: 30 MiB in 99 packages\n")
    scripts.fwt.add_packages(vm, "iw")
    assert len(vm.commands) == 1
