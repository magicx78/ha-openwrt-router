#!/usr/bin/env python3
"""Test firmware_shell.py on real OpenWrt in a virtual machine.

Boots the previous release (x86-64) in QEMU, changes some settings, installs a
package and updates to OPENWRT_VERSION with exactly the commands Home Assistant
uses, over the router's SSH server. The image comes from the official build
server: this script passes the machine's requests on, the machine itself has no
connection to the outside. No real router is touched.

Needs root, qemu-system-x86_64, /dev/net/tun and ``pip install pyroute2``:

    sudo python3 scripts/openwrt_vm_firmware_test.py [--image openwrt-….img]

Exit code 0 when every check passed.
"""

from __future__ import annotations

import argparse
import http.client
import http.server
import importlib.util
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, ClassVar

import openwrt_vm_test as vmt
from pyroute2 import netns

OLD, NEW = "25.12.6", "25.12.7"
ASU = "https://sysupgrade.openwrt.org"
UPSTREAM = "https://downloads.openwrt.org"
HOST, PORT = "198.51.100.2", 8080
RELAY = f"http://{HOST}:{PORT}"
# What the relay asks for again when a server of OpenWrt stumbles: package lists
# and package files, nothing else. Never an order to build (POST), its progress
# or the finished image: those go through once, as on a real router.
READS = ("/up/", "/json/v1/")
PAUSES = (1, 3, 8)
# Seconds for one read with all its repeats, pauses and the last byte of the
# answer; the router's own programs do not wait longer.
PATIENCE = 30
ONCE = 120  # seconds of silence for what goes through once
RELAY_SAYS = b"relay: "  # an answer of this script, not of a server
ACL = "/usr/share/rpcd/acl.d/ha-openwrt-router.json"
SHELL_MODULE = (
    Path(__file__).resolve().parent.parent
    / "custom_components/openwrt_router/firmware_shell.py"
)


def _shell() -> Any:
    spec = importlib.util.spec_from_file_location("firmware_shell", SHELL_MODULE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _ask(request: urllib.request.Request, silence: float) -> tuple[int, bytes, Any]:
    """One request; a server that breaks off or is not there counts as 502."""
    try:
        with urllib.request.urlopen(request, timeout=silence) as reply:
            return reply.status, reply.read(), reply.headers
    except urllib.error.HTTPError as err:
        try:
            return err.code, err.read(), err.headers
        except (OSError, http.client.HTTPException):
            return err.code, b"", err.headers
    except (OSError, http.client.HTTPException) as err:
        return 502, RELAY_SAYS + type(err).__name__.encode(), {}


def _ask_until(request: urllib.request.Request, end: float) -> tuple[int, bytes, Any]:
    """One read whose answer is complete at ``end`` or does not count.

    The time limit of a socket starts again with every byte, so a server that
    trickles would never reach it: the clock is watched from outside.
    """
    late = 502, RELAY_SAYS + b"no complete answer in time", {}
    left = end - time.monotonic()
    found: list[tuple[int, bytes, Any]] = []
    reader = threading.Thread(
        target=lambda: found.append(_ask(request, left)), daemon=True
    )
    reader.start()
    reader.join(left)
    return found[0] if found and time.monotonic() <= end else late


def fetch(request: urllib.request.Request, path: str) -> tuple[int, bytes, Any]:
    """Ask the servers of OpenWrt; a read may be repeated, see ``READS``.

    The last answer is handed on as it is: an outage that lasts stays an error
    for the router, and the check that needed it fails.
    """
    repeat = (
        request.get_method() in ("GET", "HEAD")
        and request.data is None
        and path.startswith(READS)
    )
    end = time.monotonic() + PATIENCE
    for pause in (*PAUSES, None):
        answer = _ask_until(request, end) if repeat else _ask(request, ONCE)
        if answer[0] < 500:
            return answer
        why = f"{answer[0]}"
        if answer[1].startswith(RELAY_SAYS):  # not a word of the server's own
            why += f" ({answer[1].decode()})"
        print(
            f"     server of OpenWrt: {why} for {request.get_method()} {path}",
            flush=True,
        )
        if not repeat or pause is None:
            break
        if time.monotonic() + pause >= end:
            break
        time.sleep(pause)
    Relay.outages.append(f"{request.get_method()} {path}: {why}")
    return answer


class Relay(http.server.BaseHTTPRequestHandler):
    """Passes requests on: ``/up/…`` to downloads, the rest to the builder."""

    damage = False  # flip one byte of the next image
    outages: ClassVar[list[str]] = []  # what the servers of OpenWrt never answered

    def log_message(self, *_: object) -> None:
        """Quiet."""

    def _body(self) -> bytes | None:
        """The request body; owut sends it in chunks."""
        if self.headers.get("Transfer-Encoding", "").lower() != "chunked":
            length = int(self.headers.get("Content-Length") or 0)
            return self.rfile.read(length) if length else None
        body = b""
        while size := int(self.rfile.readline().split(b";")[0], 16):
            body += self.rfile.read(size)
            self.rfile.readline()
        self.rfile.readline()
        return body

    def _pass_on(self) -> None:
        up = self.path.startswith("/up/")
        url = UPSTREAM + self.path[3:] if up else ASU + self.path
        body = self._body()
        request = urllib.request.Request(url, data=body, method=self.command)
        request.add_header("User-Agent", "openwrt-vm-test")
        if body:
            request.add_header("Content-Type", "application/json")
        status, data, headers = fetch(request, self.path)
        if self.path.endswith("/overview.json"):
            data = data.replace(UPSTREAM.encode(), f"{RELAY}/up".encode())
        if Relay.damage and "/store/" in self.path:
            data = data[:-9] + bytes([data[-9] ^ 1]) + data[-8:]
        self.send_response(status)
        for name in ("X-Queue-Position", "X-Imagebuilder-Status", "Location"):
            if headers.get(name):
                self.send_header(name, headers[name])
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    do_GET = do_POST = do_HEAD = _pass_on


def _relay() -> None:
    """Listen inside the simulated internet, answer from outside."""
    own = os.open("/proc/self/ns/net", os.O_RDONLY)
    try:
        netns.setns(vmt.NET_NS)
        server = http.server.ThreadingHTTPServer((HOST, PORT), Relay, False)
        server.socket = socket.create_server((HOST, PORT))
        server.server_name, server.server_port = HOST, PORT
    finally:
        os.setns(own, 0x40000000)
        os.close(own)
    threading.Thread(target=server.serve_forever, daemon=True).start()


def add_packages(vm: Any, packages: str) -> None:
    """Install what a test needs, once, or stop right there.

    ``/etc/apk/world`` names a package even when its download failed, and every
    check after that would blame our own commands.
    """
    # without the progress bar "OK" starts the last line
    add = f"apk add --no-progress {packages} 2>&1"
    out = vm.sh(f"apk update --no-progress 2>&1 | tail -2; {add}", 300).strip()
    if not out.rpartition("\n")[2].startswith("OK"):
        raise vmt.VmError(
            f"packages not installed: {out[-400:]!r}, "
            f"servers of OpenWrt without an answer: {Relay.outages}"
        )


class FirmwareChecks(vmt.Checks):
    """Update from OLD to NEW, with the failures that must stop it."""

    def ask(self, command: str) -> Any:
        """One command over SSH, read like Home Assistant reads it."""
        reply = self.fw.parse_output(self.vm.over_ssh(command))
        # Every answer ends with "ok" or "error". The serial console can lose
        # a line: read the answer again, the command does not run twice.
        for _ in range(5):
            if "ok" in reply.values or reply.error:
                return reply
            print("     incomplete:", sorted(reply.values), flush=True)
            reply = self.fw.parse_output(self.vm.sh("sleep 1; cat /tmp/answer"))
        raise vmt.VmError(f"incomplete answer: {sorted(reply.values)}")

    def change_image(self) -> None:
        """Append two bytes; the console can lose characters of a command."""
        size = f"wc -c <{self.fw.IMAGE}"
        before = int(self.vm.sh(size))
        for _ in range(5):
            self.vm.sh(f"echo x >>{self.fw.IMAGE}")
            if int(self.vm.sh(size)) > before:
                return
        raise vmt.VmError("the image could not be changed")

    def download(self) -> Any:
        self.expect(
            "download starts", self.ask(self.fw.download_command(NEW)).error, None
        )
        self.expect(
            "a second download is refused",
            self.ask(self.fw.download_command(NEW)).error,
            "busy",
        )
        for _ in range(120):
            reply = self.ask(self.fw.download_status_command())
            if reply.values.get("state") != "running":
                if reply.values.get("state") != "done":
                    # the build server's own words (also printed for the damaged download)
                    print("     owut:", reply.log, flush=True)
                return reply
            time.sleep(5)
        raise vmt.VmError(f"the build did not finish: {reply.log}")

    def prepare(self) -> None:
        """Devices with little flash come without owut: take it away first."""
        fw, vm = self.fw, self.vm
        print("    ", vm.sh("apk del owut 2>&1 | tail -3", 120))
        self.expect("owut is gone", vm.sh("command -v owut"), "")
        before = self.ask(fw.state_command()).packages or frozenset()
        self.expect(
            "the check says so", self.ask(fw.check_command(NEW)).error, "no_owut"
        )
        reply = self.ask(fw.prepare_command())
        self.expect("owut is installed", reply.error, None)
        print("     flash", reply.values.get("flash"), reply.log)
        after = self.ask(fw.state_command()).packages or frozenset()
        self.expect("nothing else is gone", before - after, frozenset())
        print("     new:", sorted(after - before))
        if reply.error:
            # Everything below needs owut, and asking a second time would
            # install it now: a second failure that is only the first one.
            raise vmt.VmError(
                f"owut could not be installed ({reply.error}), the rest was not "
                f"checked; servers of OpenWrt without an answer: {Relay.outages}"
            )
        self.expect(
            "a second time does nothing", self.ask(fw.prepare_command()).log, ""
        )

    def run(self) -> None:
        self.fw = fw = _shell()
        vm = self.vm
        vm.sh(
            f"sed -i 's#{UPSTREAM}#{RELAY}/up#' /etc/apk/repositories.d/distfeeds.list"
        )
        self.prepare()
        vm.sh(f"uci set attendedsysupgrade.server.url={RELAY}")
        vm.sh("uci commit attendedsysupgrade; uci set system.@system[0].hostname=kept")
        vm.sh(
            "uci commit system; mkdir -p /root/x; echo a >/root/x/own; echo b >/usr/bin/own"
        )
        # Two own services that are kept; only one keeps its start at boot too.
        for name in ("lost", "kept"):
            vm.sh(
                f"printf '#!/bin/sh /etc/rc.common\\nSTART=96\\nstart() {{ :; }}\\n' "
                f">/etc/init.d/{name}; chmod +x /etc/init.d/{name}"
            )
            vm.sh(f"/etc/init.d/{name} enable")
            vm.sh(f"echo /etc/init.d/{name} >>/etc/sysupgrade.conf")
        vm.sh("echo /etc/rc.d/S96kept >>/etc/sysupgrade.conf")
        vm.sh(f"mkdir -p {ACL.rpartition('/')[0]}; echo '{{\"ha\":{{}}}}' >{ACL}")
        out = vm.sh("apk update 2>&1 | tail -2; apk add nano 2>&1 | tail -2", 180)
        self.expect(
            "an extra package is installed", "nano" in vm.sh("cat /etc/apk/world"), True
        )
        if self.failed:
            print(out)

        before = self.ask(fw.state_command())
        self.expect("version before", before.values.get("version"), OLD)
        self.expect("packages before", "nano" in (before.packages or ()), True)
        # A package whose file list is missing, as on the first real router, and
        # a file of a package that somebody changed.
        vm.sh("rm /lib/apk/packages/nano.list; echo '# own' >>/sbin/fw4")
        check = self.ask(fw.check_command(NEW))
        self.expect("the check passes", check.error, None)
        if check.error:
            # owut asks the build server of OpenWrt: its own words say whether it was the server
            print("     owut:", check.log, flush=True)
        print(
            "     memory", check.values.get("memory"), "free", check.values.get("free")
        )
        print("     lost files:", check.lost)
        self.expect(
            "lost files are named",
            set(check.lost),
            {"/root/x/own", "/usr/bin/own", "/sbin/fw4", "/etc/rc.d/S96lost"},
        )
        self.expect("own files are not lost", ACL in check.lost, False)

        Relay.damage = True
        reply = self.download()
        self.expect("a damaged download fails", reply.values.get("state"), "failed")
        # A build server that answers 500 makes it fail just as well.
        self.expect(
            "because of the checksum",
            "sha256 doesn't match" in " ".join(reply.log.split()),
            True,
        )
        self.expect(
            "nothing to install", self.ask(fw.install_command(OLD)).error, "no_image"
        )
        Relay.damage = False
        state = self.download().values.get("state")
        self.expect("a new download works", state, "done")
        if state != "done":
            raise vmt.VmError("no image: the rest of the checks needs one")
        self.change_image()
        bad = self.ask(fw.install_command(OLD))
        self.expect("an image changed on the router is refused", bad.error, "bad_image")
        reply = self.download()
        self.expect("build and download", reply.values.get("state"), "done")
        if reply.values.get("state") != "done":
            print(reply.log)
        print("     size", reply.values.get("size"))
        self.expect(
            "another version is refused",
            self.ask(fw.install_command("25.12.5")).error,
            "version_changed",
        )
        started = self.ask(fw.install_command(OLD)).error
        self.expect("install starts", started, None)
        if started:
            # Nothing was installed: there is no restart to wait for.
            raise vmt.VmError(f"the install did not start: {started}")
        vm.wait_restart(180)
        vm.sh("sleep 25")
        after = self.ask(fw.state_command())
        self.expect("version after", after.values.get("version"), NEW)
        self.expect("restarted", after.values["boot"] != before.values["boot"], True)
        self.expect(
            "no package is missing",
            (before.packages or set()) - (after.packages or set()),
            set(),
        )
        self.expect(
            "settings are kept", vm.sh("uci get system.@system[0].hostname"), "kept"
        )
        self.expect("the rights file is kept", vm.sh(f"cat {ACL}"), '{"ha":{}}')
        self.expect(
            "own services: both there, one starts at boot",
            vm.sh(
                "cd /etc; echo $(ls init.d/lost init.d/kept"
                " rc.d/S96lost rc.d/S96kept 2>/dev/null)"
            ),
            "init.d/kept init.d/lost rc.d/S96kept",
        )
        self.expect(
            "both service files are kept",
            vm.sh("cat /etc/init.d/lost /etc/init.d/kept | grep -c START=96"),
            "2",
        )
        self.expect("nano works", "nano" in vm.sh("nano --version | head -1"), True)
        self.expect(
            "nothing is left",
            vm.sh(
                "ls /tmp/ha-firmware* /lib/upgrade/keep.d/ha-openwrt-router 2>/dev/null"
            ),
            "",
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", type=Path)
    image = parser.parse_args().image or vmt.download(OLD, "squashfs")
    for name in vmt.NAMESPACES:
        if name in netns.listnetns():
            netns.remove(name)
    vm = vmt.Vm(image)
    try:
        vm.setup()
        _relay()
        checks = FirmwareChecks(vm)
        checks.run()
    finally:
        vm.close()
        if Relay.outages:
            # Says where to look first. It excuses nothing: a check that failed
            # because of it stays failed.
            print(
                "servers of OpenWrt without an answer:", *Relay.outages, sep="\n     "
            )
    print(f"{checks.failed} failed" if checks.failed else "all passed")
    return 1 if checks.failed else 0


if __name__ == "__main__":
    sys.exit(main())
