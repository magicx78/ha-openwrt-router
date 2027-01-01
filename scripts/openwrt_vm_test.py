#!/usr/bin/env python3
"""Test router_files/ha_openwrt_pause on real OpenWrt in a virtual machine.

Boots the official x86-64 image in QEMU with three simulated hosts (a paused
device and a second device on the LAN, a server on the internet side), each in
its own network namespace. No real router and no real network is touched: the
machine has no connection to the outside, and it runs on a copy of the image
that is thrown away.

Needs root, qemu-system-x86_64, /dev/net/tun and ``pip install pyroute2``:

    sudo python3 scripts/openwrt_vm_test.py [--image openwrt-…-ext4-combined.img]

Without --image it downloads OPENWRT_VERSION and checks its SHA-256.
Exit code 0 when every check passed.
"""

from __future__ import annotations

import argparse
import fcntl
import gzip
import hashlib
import importlib.util
import io
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

from pyroute2 import NetNS, netns

OPENWRT_VERSION = "25.12.7"
FILES_MODULE = (
    Path(__file__).resolve().parent.parent
    / "custom_components/openwrt_router/pause_files.py"
)
KID, OTHER, SERVER = "02:00:00:00:00:01", "02:00:00:00:00:02", "02:00:00:00:00:99"
NAMESPACES = ("pausetest-kid", "pausetest-other", "pausetest-net")
KID_NS, OTHER_NS, NET_NS = NAMESPACES

# TCP echo on port 80 and UDP echo on port 5000.
ECHO_SERVER = """
import socket, threading
def tcp(c):
    try:
        while d := c.recv(999): c.sendall(d)
    except OSError: pass
def udp():
    s = socket.socket(2, 2); s.bind(("", 5000))
    while 1:
        d, a = s.recvfrom(999); s.sendto(d, a)
threading.Thread(target=udp, daemon=True).start()
s = socket.socket(); s.setsockopt(1, 2, 1); s.bind(("", 80)); s.listen()
while 1: threading.Thread(target=tcp, args=(s.accept()[0],), daemon=True).start()
"""
TCP_CLIENT = """
import socket, sys
s = socket.create_connection((sys.argv[1], 80), 3); s.sendall(b"x"); assert s.recv(1)
"""
UDP_CLIENT = """
import socket, sys
s = socket.socket(2, 2); s.settimeout(2); s.connect((sys.argv[1], 5000)); s.send(b"x"); s.recv(9)
"""
# Exit code 0 when the running connection was cut within ten seconds.
LONG_CLIENT = """
import socket, sys, time
s = socket.create_connection((sys.argv[1], 80), 3); s.settimeout(3); end = time.time() + 10
try:
    while time.time() < end: s.sendall(b"x" * 50); s.recv(999); time.sleep(.05)
except OSError: sys.exit(0)
sys.exit(1)
"""


def _pause_files() -> Any:
    """pause_files.py alone: the package itself needs Home Assistant."""
    spec = importlib.util.spec_from_file_location("pause_files", FILES_MODULE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class VmError(RuntimeError):
    """The virtual machine did not answer as expected."""


def _tap(name: str, mac: str) -> tuple[int, NetNS, int]:
    """Create a namespace whose eth0 is the other end of a QEMU network card."""
    netns.create(name)
    own = os.open("/proc/self/ns/net", os.O_RDONLY)
    try:
        netns.setns(name)
        fd = os.open("/dev/net/tun", os.O_RDWR)
        # TUNSETIFF, IFF_TAP | IFF_NO_PI | IFF_VNET_HDR
        fcntl.ioctl(fd, 0x400454CA, struct.pack("16sH22x", b"eth0", 0x5002))
    finally:
        os.setns(own, 0x40000000)
        os.close(own)
    ns = NetNS(name)
    index = ns.link_lookup(ifname="eth0")[0]
    ns.link("set", index=index, address=mac)
    return fd, ns, index


def _in_ns(name: str, code: str, *args: str) -> list[str]:
    return [
        "nsenter",
        f"--net=/var/run/netns/{name}",
        sys.executable,
        "-c",
        code,
        *args,
    ]


class Vm:
    """OpenWrt in QEMU, driven over its serial console."""

    def __init__(self, image: Path) -> None:
        self._count = 0
        self._buffer = b""
        self._children: list[subprocess.Popen] = []
        self._web = tempfile.TemporaryDirectory()
        kid, other, net = (
            _tap(n, m) for n, m in zip(NAMESPACES, (KID, OTHER, SERVER), strict=True)
        )
        for (_, ns, index), address, gateway in (
            (kid, "192.0.2.10", "192.0.2.1"),
            (other, "192.0.2.11", "192.0.2.1"),
            (net, "198.51.100.2", None),
        ):
            ns.addr("add", index=index, address=address, prefixlen=24)
            ns.link("set", index=index, state="up")
            if gateway:
                ns.route("add", dst="0.0.0.0/0", gateway=gateway)
        self._disk = Path(self._web.name, "disk.img")
        shutil.copyfile(image, self._disk)
        self._fds = [kid[0], net[0], other[0]]  # eth0 (LAN), eth1 (WAN), eth2 (LAN)
        self._start()

    def _start(self) -> None:
        """Power the machine on and wait for its shell."""
        cards: list[str] = []
        for number, fd in enumerate(self._fds):
            cards += [
                "-netdev",
                f"tap,id=n{number},fd={fd}",
                "-device",
                f"virtio-net-pci,netdev=n{number},mac=02:00:00:00:01:0{number}",
            ]
        self._buffer = b""
        self._serial, guest = socket.socketpair()
        accel = ["-enable-kvm"] if os.path.exists("/dev/kvm") else []
        self._qemu = subprocess.Popen(
            ["qemu-system-x86_64", *accel, "-m", "256", "-smp", "2", "-nographic"]
            + ["-monitor", "none", "-serial", "stdio", "-no-reboot"]
            + ["-drive", f"file={self._disk},format=raw,if=virtio", *cards],
            stdin=guest,
            stdout=guest,
            pass_fds=self._fds,
        )
        guest.close()
        self.login()

    def power_cycle(self) -> None:
        """Off and on again: like pulling the plug after a sync."""
        self.sh("sync; sync")
        self._qemu.kill()
        self._qemu.wait()
        self._serial.close()
        self._start()

    def wait_restart(self, timeout: float) -> None:
        """Until the machine restarts by itself, then boot it.

        Without KVM, QEMU hangs in a warm restart; ``-no-reboot`` ends it
        there and the next start is a cold one with the same disk.
        """
        self._qemu.wait(timeout)
        self._serial.close()
        self._start()

    def close(self) -> None:
        for child in (*self._children, self._qemu):
            child.kill()
            child.wait()
        self._web.cleanup()

    def _until(self, marker: bytes, timeout: float) -> bytes:
        end = time.monotonic() + timeout
        while marker not in self._buffer:
            left = end - time.monotonic()
            if left <= 0:
                raise VmError(f"no {marker!r}: {self._buffer[-500:]!r}")
            self._serial.settimeout(left)
            try:
                self._buffer += self._serial.recv(65536)
            except TimeoutError:
                continue
        head, _, self._buffer = self._buffer.partition(marker)
        return head

    def login(self) -> None:
        self._until(b"Please press Enter", 180)
        self._shell()

    def _shell(self) -> None:
        """Press Enter until the shell gives a clean answer.

        While the machine boots, the console loses characters. When it loses a
        quotation mark of our own line, the shell waits for the end of the text
        and answers every Enter with ">", never with its prompt. Ctrl-C ends
        that; it is sent only once a shell was there (its prompt or that ">").
        """
        seen, trouble = self._buffer.endswith(b"> "), ""
        for _ in range(60):
            self._serial.sendall(b"\x03\n" if seen else b"\n")
            try:
                self._until(b"root@", 2)
                seen = True
                # Kernel messages run into the answers, too: ready is a clean
                # answer.
                if self.sh("dmesg -n 1; echo ready", 5) == "ready":
                    return
            except VmError as err:
                trouble = str(err)
                seen = seen or self._buffer.endswith(b"\n> ")
        raise VmError(f"no shell on the serial console, last: {trouble}")

    def sh(self, command: str, timeout: float = 60) -> str:
        """Run one short command line and return its output."""
        self._count += 1
        start, end = f"@@S{self._count}@", f"@@E{self._count}@"
        # The quotes keep the echoed command line from matching the markers.
        self._serial.sendall(
            f"echo '@@'{start[2:]}; {command}; echo '@@'{end[2:]}\n".encode()
        )
        out = self._until(end.encode(), timeout).decode(errors="replace")
        # The shell loses a line that arrives before it shows its prompt again.
        self._until(b"# ", 10)
        if start not in out:
            raise VmError(f"garbled answer to {command!r}: {out[-200:]!r}")
        return out[out.rindex(start) + len(start) :].replace("\r", "").strip()

    def python(self, name: str, code: str, *args: str) -> subprocess.Popen:
        child = subprocess.Popen(_in_ns(name, code, *args), stderr=subprocess.DEVNULL)
        self._children.append(child)
        return child

    def put(self, data: bytes, path: str) -> None:
        Path(self._web.name, "file").write_bytes(data)
        # On a busy host the web server or the router's network can need more
        # than the pause in setup() until the first file gets through.
        for _ in range(15):
            answer = self.sh(
                f"uclient-fetch -T 5 -O {path} http://192.0.2.10:8000/file 2>&1"
            )
            if self.sh(f"wc -c <{path}") == str(len(data)):
                return
            self.sh("sleep 1")
        address = self.sh("ip -4 addr | grep inet")
        raise VmError(f"{path} was not copied: {answer[-300:]!r}, {address!r}")

    def _booted(self) -> None:
        """Wait for the end of the first start: the shell answers long before."""
        for _ in range(120):
            try:
                count = self.sh(
                    "{ dmesg; logread; } | grep -c 'procd: - init complete -'", 20
                )
            except VmError:
                # The console can still lose a whole line while the machine boots.
                self._shell()
                continue
            if count not in ("", "0"):
                return
            self.sh("sleep 1")
        raise VmError("the first start did not finish")

    def setup(self) -> None:
        self._booted()
        for setting in (
            "network.lan.ipaddr=192.0.2.1/24",
            "network.wan.proto=static",
            "network.wan.ipaddr=198.51.100.1",
            "network.wan.netmask=255.255.255.0",
            "network.wan.gateway=198.51.100.2",
        ):
            self.sh(f"uci set {setting}")
        self.sh("uci delete network.wan6; uci add_list network.@device[0].ports=eth2")
        self.sh("uci commit network; service network restart >/dev/null 2>&1")
        self.sh("sleep 7; service firewall restart >/dev/null 2>&1")
        # Not HTTPServer: it looks up the host name before it listens, and there
        # is no DNS in here, so on some hosts it refused connections for long.
        server = (
            "import http.server as h, os, socketserver as s, sys;"
            "os.chdir(sys.argv[1]);"
            "s.TCPServer(('', 8000), h.SimpleHTTPRequestHandler).serve_forever()"
        )
        self.python(KID_NS, server, self._web.name)
        self.python(OTHER_NS, ECHO_SERVER)
        self.python(NET_NS, ECHO_SERVER)
        time.sleep(1)
        self.files = _pause_files()

    def over_ssh(self, command: str) -> str:
        """Run a command through the router's SSH server, as Home Assistant does."""
        self.put(command.encode(), "/tmp/command")
        # Not on the console itself: dbclient would switch it to raw mode and
        # sometimes does not return.
        return self.sh(
            'dbclient -y -y root@192.0.2.1 "$(cat /tmp/command)" </dev/null '
            ">/tmp/answer 2>/dev/null; sleep 2; cat /tmp/answer"
        )

    def call(self, method: str, **args: object) -> dict:
        text = self.sh(f"ubus call ha_openwrt_pause {method} '{json.dumps(args)}'")
        return json.loads(text)


class Checks:
    """The checks; every result is printed, failures are counted."""

    def __init__(self, vm: Vm) -> None:
        self.vm = vm
        self.failed = 0

    def expect(self, name: str, got: object, want: object) -> None:
        good = got == want
        self.failed += not good
        print(f"{'ok  ' if good else 'FAIL'} {name}", flush=True)
        if not good:
            print(f"     got {got!r}, want {want!r}")

    def _reach(self, name: str, code: str, address: str) -> bool:
        return self.vm.python(name, code, address).wait(15) == 0

    def network(self, name: str, kid_online: bool) -> None:
        """Internet of the kid as given; its LAN and the other device work."""
        got = (
            self._reach(KID_NS, TCP_CLIENT, "198.51.100.2"),
            self._reach(KID_NS, UDP_CLIENT, "198.51.100.2"),
            self._reach(KID_NS, TCP_CLIENT, "192.0.2.11"),
            self._reach(OTHER_NS, TCP_CLIENT, "198.51.100.2"),
        )
        self.expect(name, got, (kid_online, kid_online, True, True))

    def running_connection_is_cut(self, name: str) -> None:
        client = self.vm.python(KID_NS, LONG_CLIENT, "198.51.100.2")
        time.sleep(3)
        self.vm.call("pause", mac=KID, seconds=600)
        self.expect(name, client.wait(20), 0)

    def run(self) -> None:
        vm, files = self.vm, self.vm.files
        out = vm.over_ssh(files.install_command(files.load_router_files()))
        self.expect("install over SSH", out.split("\n")[0].strip(), "HA_PAUSE ok")
        client = vm.over_ssh("C=${SSH_CLIENT:-$SSH_CONNECTION}; echo ${C%% *}")
        self.expect("SSH names the address of the client", client, "192.0.2.1")
        self.network("before: everything works", True)
        self.running_connection_is_cut("pause cuts a running connection")
        self.network("paused: no internet, LAN works", False)
        vm.sh("service firewall restart >/dev/null 2>&1; sleep 1")
        self.network("pause survives a firewall restart", False)

        first = vm.call("pause", mac=KID, seconds=12)
        time.sleep(4)
        again = vm.call("pause", mac=KID, seconds=12)
        self.expect(
            "a renewal restarts the time",
            [r["paused"][0]["expires"] >= 10 for r in (first, again)],
            [True, True],
        )
        time.sleep(13)
        self.expect("the pause ends by itself", vm.call("status")["paused"], [])
        self.network("expired: internet is back", True)

        vm.call("pause", mac=KID, seconds=600)
        self.expect("resume", vm.call("resume", mac=KID.upper())["paused"], [])
        self.network("resumed: internet is back", True)

        for mac in ("$(reboot)", f"{KID} }}; flush ruleset", "ff:ff:ff:ff:ff:ff", ""):
            reply = vm.call("pause", mac=mac, seconds=60)
            self.expect(f"bad mac {mac!r}", reply.get("error"), "invalid_mac")
        for seconds in (0, -5, 1801):
            reply = vm.call("pause", mac=KID, seconds=seconds)
            self.expect(f"bad time {seconds}", reply.get("error"), "invalid_seconds")

        vm.sh("uci set firewall.@defaults[0].flow_offloading=1; uci commit firewall")
        vm.sh("service firewall restart >/dev/null 2>&1; sleep 1")
        self.expect("offloading is reported", vm.call("status")["offload"], True)
        self.running_connection_is_cut("pause cuts an offloaded connection")
        self.network("paused with offloading", False)

        self.expect("clear", vm.call("clear")["active"], False)
        self.expect(
            "clear removes the table",
            "ha_pause" in vm.sh("nft list tables"),
            False,
        )
        self.network("cleared: internet is back", True)

        vm.call("pause", mac=KID, seconds=1800)
        vm.power_cycle()
        vm.sh("sleep 15")
        self.expect("a reboot ends the pause", vm.call("status")["paused"], [])
        self.network("after the reboot: internet is back", True)

        vm.call("pause", mac=KID, seconds=1800)
        out = vm.over_ssh(files.remove_command())
        self.expect("remove over SSH", out, "HA_PAUSE ok")
        left = f"ls {files.PLUGIN_PATH} {files.ACL_PATH} 2>/dev/null; nft list tables"
        self.expect("nothing is left", "pause" in vm.sh(left), False)
        self.network("removed: internet is back", True)


def download(version: str = OPENWRT_VERSION, filesystem: str = "ext4") -> Path:
    base = f"https://downloads.openwrt.org/releases/{version}/targets/x86/64/"
    name = f"openwrt-{version}-x86-64-generic-{filesystem}-combined.img.gz"
    with urllib.request.urlopen(base + "sha256sums", timeout=60) as reply:
        sums = reply.read().decode()
    want = next(line.split()[0] for line in sums.splitlines() if line.endswith(name))
    with urllib.request.urlopen(base + name, timeout=300) as reply:
        packed = reply.read()
    if hashlib.sha256(packed).hexdigest() != want:
        raise VmError("SHA-256 of the image does not match")
    image = Path(tempfile.mkdtemp(prefix="openwrt-vm-"), name.removesuffix(".gz"))
    # The image has padding after the gzip stream, which gzip.decompress refuses.
    with gzip.open(io.BytesIO(packed)) as source, image.open("wb") as target:
        try:
            while block := source.read(1 << 20):
                target.write(block)
        except gzip.BadGzipFile:
            pass
    return image


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", type=Path)
    image = parser.parse_args().image or download()
    for name in NAMESPACES:
        if name in netns.listnetns():
            netns.remove(name)
    vm: Vm | None = None
    try:
        vm = Vm(image)
        vm.setup()
        checks = Checks(vm)
        checks.run()
    finally:
        if vm is not None:
            vm.close()
        for name in NAMESPACES:
            if name in netns.listnetns():
                netns.remove(name)
    print(f"{checks.failed} failed")
    return 1 if checks.failed else 0


if __name__ == "__main__":
    sys.exit(main())
