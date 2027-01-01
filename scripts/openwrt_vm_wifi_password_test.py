#!/usr/bin/env python3
"""Test wifi_pass_shell.py on real OpenWrt with simulated radios.

Boots the official x86-64 image in QEMU and adds the kernel's simulated radios
(mac80211_hwsim) with the real hostapd and wpa_supplicant. One radio carries an
access point and a mesh link to another radio, a third one is a phone. The
commands are exactly those Home Assistant uses, over the router's SSH server.
Also the case of an access point that still starts when the change is prepared
(``starting``), with the seconds from the way back to working Wi-Fi, and of a
router that does not fully say what sends (``unobserved``).
No real router and no real network is touched.

Needs root, qemu-system-x86_64, /dev/net/tun and ``pip install pyroute2``:

    sudo python3 scripts/openwrt_vm_wifi_password_test.py [--image openwrt-….img]

Exit code 0 when every check passed.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import sys
import time
from pathlib import Path
from typing import Any, ClassVar

import openwrt_vm_firmware_test as fwt
import openwrt_vm_test as vmt
from pyroute2 import netns

SHELL_MODULE = (
    Path(__file__).resolve().parent.parent
    / "custom_components/openwrt_router/wifi_pass_shell.py"
)
SSID = "Test $(reboot) 'Netz'"
OLD = "old 'pass' $HOME \\1"
NEW = "n\"e'w`id`;#$(id) \\ %s 'x"
OTHER = "another-password"
SECTIONS = ("home0", "home1")
WINDOW = 75
# how long after the window a router may take to go back; the integration waits
# just as long (Timing.settle in wifi_pass_engine)
SETTLE = 45
CONFIG = f"""
config wifi-device 'radio0'
	option type 'mac80211'
	option path 'virtual/mac80211_hwsim/hwsim0'
	option band '2g'
	option channel '1'
	option htmode 'HT20'
	option country 'DE'

config wifi-device 'radio1'
	option type 'mac80211'
	option path 'virtual/mac80211_hwsim/hwsim1'
	option band '2g'
	option channel '6'
	option htmode 'HT20'
	option country 'DE'

config wifi-device 'radio3'
	option type 'mac80211'
	option path 'virtual/mac80211_hwsim/hwsim3'
	option band '2g'
	option channel '1'
	option htmode 'HT20'
	option country 'DE'

config wifi-device 'radio2'
	option type 'mac80211'
	option path 'virtual/mac80211_hwsim/hwsim2'
	option band '2g'
	option disabled '1'

config wifi-iface 'home0'
	option device 'radio0'
	option network 'lan'
	option mode 'ap'
	option ssid '@SSID@'
	option encryption 'psk2'
	option key '@OLD@'

config wifi-iface 'other0'
	option device 'radio0'
	option network 'lan'
	option mode 'ap'
	option ssid 'Other'
	option encryption 'psk2'
	option key '{OTHER}'

config wifi-iface 'mesh0'
	option device 'radio0'
	option mode 'mesh'
	option mesh_id 'link'
	option encryption 'sae'
	option key 'mesh-password'

config wifi-iface 'home1'
	option device 'radio1'
	option network 'lan'
	option mode 'ap'
	option ssid '@SSID@'
	option encryption 'sae-mixed'
	option key '@OLD@'

config wifi-iface 'mesh3'
	option device 'radio3'
	option mode 'mesh'
	option mesh_id 'link'
	option encryption 'sae'
	option key 'mesh-password'
"""
# In front of the real ubus on the PATH of an SSH command: the answers named in
# /tmp/gaps (a number) lack the interface name of home0 ("name") or never come
# ("all"); everything else is passed on.
GAPPY_UBUS = r"""#!/bin/sh
case "$*" in *"network.wireless status"*)
	n=$(cat /tmp/gaps); [ "$n" -gt 0 ] && {
		echo $((n-1)) >/tmp/gaps
		[ "$(cat /tmp/gap)" = all ] && exit 7
		/bin/ubus "$@" | sed '/"ifname": "phy0-ap0"/d'; exit 0
	};;
esac
exec /bin/ubus "$@"
"""
PACKAGES = "kmod-mac80211-hwsim wpad-mbedtls iw"


def _shell() -> Any:
    spec = importlib.util.spec_from_file_location("wifi_pass_shell", SHELL_MODULE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _uci(text: str) -> str:
    return text.replace("'", "'\\''")


class WifiChecks(vmt.Checks):
    """Change, confirm, go back by itself, go back on request, power cut."""

    seen: ClassVar[set[str]] = set()

    def install(self) -> None:
        """The simulated radios; needs the relay to the package server."""
        self.vm.sh(
            f"sed -i 's#{fwt.UPSTREAM}#{fwt.RELAY}/up#' "
            "/etc/apk/repositories.d/distfeeds.list"
        )
        fwt.add_packages(self.vm, PACKAGES)
        self.vm.sh("rm -f /etc/modules.d/*hwsim*")
        # netifd looks for the Wi-Fi scripts only when it starts
        self.vm.power_cycle()

    def radios(self) -> None:
        """Load the radios and start the Wi-Fi (also after a restart).

        The shell answers long before the start is over. Radios loaded in the
        middle of it meet the network service while it starts: seen once, the
        first radio then never came up.
        """
        self.vm._booted()
        self.vm.sh(
            "rmmod mac80211_hwsim; modprobe mac80211; "
            "insmod mac80211_hwsim radios=4 2>&1; sleep 6"
        )
        self.vm.put(self._config().encode(), "/etc/config/wireless")
        self.vm.sh("wifi up; sleep 12")

    @staticmethod
    def _config() -> str:
        return CONFIG.replace("@SSID@", _uci(SSID)).replace("@OLD@", _uci(OLD))

    def ask(self, command: str, data: bytes = b"") -> Any:
        """One command over SSH with standard input, as Home Assistant does."""
        self.vm.put(command.encode(), "/tmp/command")
        self.vm.put(data or b"\n", "/tmp/input")
        out = self.vm.sh(
            'dbclient -y -y root@192.0.2.1 "$(cat /tmp/command)" </tmp/input '
            ">/tmp/answer 2>/tmp/err; cat /tmp/answer; rm -f /tmp/input"
        )
        for secret in (NEW, OLD, SSID):
            if secret in out:
                self.expect("no secret in an answer", True, False)
        reply = self.wp.parse_output(out)
        if not reply.values:
            raise vmt.VmError(f"no answer: {out!r} {self.vm.sh('cat /tmp/err')!r}")
        return reply

    def phone(self, password: str, channel: int) -> bool:
        """Can a phone join the network with this password?"""
        frequency = 2407 + 5 * channel
        text = _phone_config(SSID, password, frequency)
        self.vm.put(text.encode(), "/tmp/phone.conf")
        out = self.vm.sh(
            "P=$(ls /sys/devices/virtual/mac80211_hwsim/hwsim2/ieee80211); "
            "iw phy $P interface add phone type managed 2>/dev/null; "
            "ip link set phone up; "
            "wpa_supplicant -B -i phone -D nl80211 -c /tmp/phone.conf "
            "-P /tmp/phone.pid >/dev/null 2>&1; "
            "n=0; while [ $n -lt 9 ]; do sleep 1; n=$((n+1)); "
            "iw dev phone station dump | grep -q 'authorized:.*yes' && break; done; "
            "iw dev phone station dump | grep -c 'authorized:.*yes'; "
            "kill $(cat /tmp/phone.pid); sleep 1; iw dev phone del"
        )
        return out.splitlines()[-1:] == ["1"]

    def passwords(self, name: str, good: str, bad: str) -> None:
        """Both access points take ``good`` and refuse ``bad``."""
        # like a real phone: again, when the access point was just restarted
        # (a radio that stays silent beside the mesh is restarted within a minute)
        until = time.monotonic() + 60
        got = []
        for channel in (1, 6):
            tries = 1
            while not (works := self.phone(good, channel)):
                if tries >= 3 and time.monotonic() > until:
                    break
                tries += 1
            got.append(works)
        got.append(self.phone(bad, 1))
        if got != [True, True, False]:
            print(self.vm.sh("logread | grep -e hostapd -e netifd | tail -40"))
            # a simulated radio that never started is not a fault of the commands
            print(
                self.vm.sh(
                    "ubus call network.wireless status | grep -e '\"radio' -e '\"up' "
                    "-e pending -e retry_setup_failed -e ifname; "
                    "logread | grep radio0 | head -30"
                )
            )
        self.expect(name, got, [True, True, False])

    def saved(self) -> list[str]:
        """What is in the file; ``uci get`` would mix in unsaved changes."""
        lines = [
            self.vm.sh(
                f"sed -n \"/'{s}'/,/^$/s/.*option key //p\" /etc/config/wireless"
            )
            for s in SECTIONS
        ]
        return [line[1:-1].replace("'\\''", "'") for line in lines]

    def mesh_age(self) -> int:
        """Seconds the mesh link has been up without a break; -1 when down."""
        out = self.vm.sh(
            "for d in $(iw dev | awk '/Interface/{i=$2} /type mesh/{print i}'); do "
            "iw dev $d station dump; done | "
            "awk '/plink/{p=$3} /connected time/{if(p==\"ESTAB\")print $3}' | sort -n | head -1"
        )
        return int(out) if out.isdigit() else -1

    def arm(self, sections: tuple[str, ...] = SECTIONS, new: str = NEW) -> Any:
        return self.ask(self.wp.arm_command(sections), self.wp.secret_input(SSID, new))

    def apply(self) -> Any:
        reply = self.ask(self.wp.apply_command(WINDOW))
        self.expect("apply", reply.error, None)
        for _ in range(16):
            time.sleep(2)
            reply = self.ask(self.wp.status_command())
            self.seen.update(r.status for r in reply.radios)
            print("     ", [r.status for r in reply.radios])
            if reply.on_air:
                break
        return reply

    def state(self) -> str:
        return self.ask(self.wp.status_command()).state

    def state_until(self, want: str, until: float) -> str:
        """Ask until the router says ``want``; what it says at ``until`` at last."""
        began = time.monotonic()
        while (state := self.state()) != want and time.monotonic() < until:
            time.sleep(2)
        print(f"      {state} after {time.monotonic() - began:.0f} s of asking")
        return state

    def mesh_age_within(self, seconds: float) -> int:
        """``mesh_age`` once the link is up, or -1 after ``seconds``."""
        until = time.monotonic() + seconds
        while (age := self.mesh_age()) < 0 and time.monotonic() < until:
            time.sleep(2)
        return age

    def run(self) -> None:
        self.wp = wp = _shell()
        vm = self.vm
        self.radios()
        self.passwords("before: the old password works", OLD, NEW)
        self.expect("probe", self.ask(wp.probe_command()).ok, True)
        self.expect("nothing under way", self.state(), "none")

        reply = self.arm(("mesh0",))
        self.expect("a mesh link is refused", reply.error, "config_changed")
        reply = self.arm(("other0",))
        self.expect("another network is refused", reply.error, "config_changed")
        self.expect(
            "apply without arm",
            self.ask(wp.apply_command(WINDOW)).error,
            "not_armed",
        )
        vm.sh("uci set wireless.radio0.txpower=10")
        self.expect("unsaved changes stop it", self.arm().error, "unsaved_changes")
        vm.sh("uci revert wireless")

        # nobody confirms
        reply = self.arm()
        self.expect("arm", (reply.error, reply.values.get("changes")), (None, "yes"))
        self.expect(
            "only root reads the values",
            vm.sh(f"ls -ld {wp.WORK_DIR}")[:10],
            "drwx------",
        )
        self.expect("cancel before apply", self.ask(wp.cancel_command()).ok, True)
        self.expect("cancelled", self.state(), "none")
        self.arm()
        # after a boot the two ends need a while to find each other
        age = self.mesh_age_within(60)
        self.expect("the mesh link is up", age >= 0, True)
        began = time.monotonic()
        reply = self.apply()
        print("     radios:", reply.radios)
        self.expect(
            "on air with the new password", (reply.on_air, len(reply.radios)), (True, 2)
        )
        # the mesh on the same radio: that radio is restarted when it leaves the
        # access point silent (see wifi_pass_shell._CURE)
        lasted = self.mesh_age_within(30)
        print("     mesh link age before", age, "after", lasted, "seen:", self.seen)
        self.expect("the mesh link is up again", lasted >= 0, True)
        self.expect("nothing is saved yet", self.saved(), [OLD, OLD])
        self.expect(
            "a second apply is refused",
            self.ask(wp.apply_command(WINDOW)).error,
            "not_armed",
        )
        self.expect("a second arm is refused", self.arm().error, "busy")
        time.sleep(max(0, WINDOW - (time.monotonic() - began)))
        state = self.state_until("reverted", began + WINDOW + SETTLE)
        self.expect("goes back by itself", state, "reverted")
        # two different moments: the router's own word, and Wi-Fi that works
        said = time.monotonic() - began
        self.passwords("the old password works again", OLD, NEW)
        print(
            f"      window {WINDOW} s; router says reverted {said:.0f} s after apply, "
            f"a phone is on both again after {time.monotonic() - began:.0f} s"
        )
        self.expect(
            "confirming is too late",
            self.ask(wp.confirm_command()).error,
            "not_applied",
        )
        self.expect("nothing was saved", self.saved(), [OLD, OLD])

        # taken back on request, although somebody saved in between
        self.arm()
        self.apply()
        vm.sh("uci commit wireless")
        self.expect("cancel", self.ask(wp.cancel_command()).ok, True)
        state = self.state_until("reverted", time.monotonic() + SETTLE)
        self.expect("cancelled", (state, self.saved()), ("reverted", [OLD, OLD]))
        self.passwords("cancelled: the old password works", OLD, NEW)

        # confirmed
        self.arm()
        reply = self.apply()
        self.expect("on air again", reply.on_air, True)
        self.expect("confirm", self.ask(wp.confirm_command()).error, None)
        self.expect("confirm twice", self.ask(wp.confirm_command()).error, None)
        time.sleep(WINDOW)
        self.expect("saved", (self.state(), self.saved()), ("confirmed", [NEW, NEW]))
        self.expect(
            "no password is left in memory",
            vm.sh(
                f"ls {wp.WORK_DIR}/new {wp.WORK_DIR}/old {wp.WORK_DIR}/key {wp.WORK_DIR}/before 2>/dev/null"
            ),
            "",
        )
        self.passwords("the new password works", NEW, OLD)
        self.expect(
            "the other network is untouched",
            (vm.sh("uci get wireless.other0.key"), vm.sh("uci get wireless.mesh0.key")),
            (OTHER, "mesh-password"),
        )
        reply = self.arm()
        self.expect("the same password again", reply.values.get("changes"), "no")
        self.ask(wp.cancel_command())

        # switched off, as the night rest does: changed all the same
        off = "uci set wireless.home0.disabled=%d; uci set wireless.home1.disabled=%d; "
        vm.sh(off % (1, 1) + "uci commit wireless; wifi reload; sleep 8")
        self.arm(new=OLD)
        reply = self.apply()
        self.expect("a network that is off", (reply.on_air, reply.radios), (True, ()))
        self.expect("confirm it", self.ask(wp.confirm_command()).error, None)
        self.expect("saved while off", self.saved(), [OLD, OLD])
        vm.sh(off % (0, 0) + "uci commit wireless; wifi up; sleep 12")
        self.passwords("switched on it has the new password", OLD, NEW)

        # switched on again as api.set_wifi_state does it, beside the mesh:
        # without the watch the access point may stay silent
        channels = (
            "for i in $(iw dev | awk '/Interface/{print $2}'); do "
            "iw dev $i info | grep -q 'type AP' || continue; "
            "iw dev $i info | grep -q 'channel [1-9]' && echo on || echo silent; done"
        )
        for watched in (False, True):
            vm.sh(off % (1, 1) + "uci commit wireless; wifi reload; sleep 8")
            if watched:
                self.vm.put(wp.wake_command().encode(), "/tmp/command")
                began = time.monotonic()
                vm.sh('dbclient -y -y root@192.0.2.1 "$(cat /tmp/command)" </dev/null')
                quick = time.monotonic() - began < 15
                self.expect("the watch returns at once", quick, True)
            vm.sh(off % (0, 0) + "uci commit wireless; wifi reload; sleep 45", 120)
            seen = vm.sh(channels).split()
            print("     access points", "watched:" if watched else "alone:", seen)
        self.expect("all access points send", seen, ["on"] * 3)
        self.expect("the mesh link is back", self.mesh_age_within(60) >= 0, True)
        # every restart of a radio makes the watch longer: wait for its end
        left = vm.sh(
            "for n in $(seq 150); do set -- /tmp/ha-wifi-wake.*; "
            '[ -d "$1" ] || break; sleep 1; done; [ -d "$1" ] && echo left || echo gone',
            240,
        )
        self.expect("the watch ends and cleans up", left.strip(), "gone")
        vm.sh("wifi up; sleep 12")

        self.starting()
        self.unobserved()

        # power cut before the confirmation
        self.arm(new=OTHER)
        self.apply()
        vm.power_cycle()
        vm.sh("sleep 15")
        self.expect(
            "a power cut drops it", (self.state(), self.saved()), ("none", [OLD, OLD])
        )


    def starting(self) -> None:
        """Prepared while an access point beside the mesh still starts (Q10).

        It used to be left out of the watch: nobody looked whether it sends with
        the new password, and nobody restarted its radio when the way back left
        it silent. Now the router waits for it, or refuses before any change.
        """
        vm, wp = self.vm, self.wp
        vm.sh("wifi up radio0")
        began = time.monotonic()
        reply = self.arm(new=NEW)
        print(f"      first answer after {time.monotonic() - began:.0f} s:", reply.values)
        if reply.error is not None:
            self.expect("still starting: refused", reply.error, "wifi_starting")
            self.expect(
                "a refusal leaves nothing behind",
                (self.state(), vm.sh(f"ls {wp.WORK_DIR} 2>/dev/null"), self.saved()),
                ("none", "", [OLD, OLD]),
            )
            until = time.monotonic() + 90
            while (reply := self.arm(new=NEW)).error and time.monotonic() < until:
                time.sleep(3)
        self.expect("prepared once it sends", reply.error, None)
        self.expect(
            "both access points are watched",
            vm.sh(f"sort {wp.WORK_DIR}/up").split(),
            sorted(SECTIONS),
        )
        reply = self.apply()
        self.expect(
            "the started one is looked at, too",
            (reply.on_air, len(reply.radios)),
            (True, 2),
        )
        marks = {"applied": time.monotonic()}
        self.expect("cancel", self.ask(wp.cancel_command()).ok, True)
        marks["asked back"] = time.monotonic()
        state = self.state_until("reverted", time.monotonic() + SETTLE)
        marks["router says reverted"] = time.monotonic()
        self.expect("taken back", (state, self.saved()), ("reverted", [OLD, OLD]))
        self.passwords("after the way back both send with the old one", OLD, NEW)
        marks["a phone is on both again"] = time.monotonic()
        self.expect("the mesh link is back, too", self.mesh_age_within(60) >= 0, True)
        first = marks["applied"]
        print("      seconds:", {k: round(v - first) for k, v in marks.items()})

        # off on purpose stays off, and is no reason to wait (switched off as
        # api.set_wifi_state does it: with the watch for the one beside the mesh)
        self.vm.put(wp.wake_command().encode(), "/tmp/command")
        vm.sh('dbclient -y -y root@192.0.2.1 "$(cat /tmp/command)" </dev/null')
        vm.sh(
            "uci set wireless.home1.disabled=1; uci commit wireless; wifi reload; "
            "sleep 45",
            120,
        )
        began = time.monotonic()
        reply = self.arm(new=NEW)
        print(f"      answer after {time.monotonic() - began:.0f} s:", reply.values)
        self.expect("one is off on purpose: no waiting", reply.error, None)
        self.expect(
            "only the running one is watched",
            vm.sh(f"cat {wp.WORK_DIR}/up").split(),
            ["home0"],
        )
        self.apply()
        self.ask(wp.cancel_command())
        self.state_until("reverted", time.monotonic() + SETTLE)
        vm.sh("sleep 20")
        self.expect(
            "the way back does not switch it on",
            (vm.sh("uci -q get wireless.home1.disabled"), vm.sh("ubus list hostapd.*").count("hostapd.")),
            ("1", 2),
        )
        vm.sh("uci delete wireless.home1.disabled; uci commit wireless; wifi up; sleep 12")
        # a radio taken down by hand counts as off, too
        vm.sh("wifi down radio1; sleep 6")
        reply = self.arm(new=NEW)
        self.expect("a radio taken down by hand", reply.error, None)
        self.expect(
            "is not waited for",
            vm.sh(f"cat {wp.WORK_DIR}/up").split(),
            ["home0"],
        )
        self.ask(wp.cancel_command())
        vm.sh("wifi up; sleep 12")

    def sends(self, name: str, within: float = 0) -> bool:
        """The radio of this interface is on a channel, or gets there in time."""
        until = time.monotonic() + within
        while not (on := "channel" in self.vm.sh(f"iw dev {name} info")):
            if time.monotonic() > until:
                break
            time.sleep(2)
        return on

    def refused(self, name: str, error: str) -> None:
        """Preparing is refused in time and leaves the router as it was."""
        began = time.monotonic()
        reply = self.arm(new=NEW)
        took = time.monotonic() - began
        print(f"      answer after {took:.0f} s:", reply.values)
        self.expect(name, reply.error, error)
        self.expect(
            "nothing is set, saved or left behind",
            (
                self.state(),
                self.vm.sh(f"ls {self.wp.WORK_DIR} 2>/dev/null"),
                self.vm.sh("uci changes wireless"),
                self.saved(),
                self.ask(self.wp.apply_command(WINDOW)).error,
            ),
            ("none", "", "", [OLD, OLD], "not_armed"),
        )

    def watched(self, name: str, want: list[str]) -> None:
        """Preparing works and this is the list it looks after."""
        reply = self.arm(new=NEW)
        off = len(SECTIONS) - len(want)
        self.expect(
            name,
            (
                reply.error,
                reply.watched,
                reply.values.get("off"),
                sorted(self.vm.sh(f"cat {self.wp.WORK_DIR}/up").split()),
            ),
            (None, len(want), str(off), want),
        )

    def unobserved(self) -> None:
        """What the router does not say is never taken for "off on purpose".

        An access point that sends used to fall out of the watch when one field
        was missing, and all of them when the answer was missing.
        """
        vm, wp = self.vm, self.wp
        vm.put(GAPPY_UBUS.encode(), "/usr/sbin/ubus")
        vm.sh("chmod +x /usr/sbin/ubus")
        for gap, name in (("name", "one name"), ("all", "the whole answer")):
            vm.sh(f"echo {gap} >/tmp/gap; echo 999 >/tmp/gaps")
            self.expect("home0 sends", self.sends("phy0-ap0", 60), True)
            self.refused(f"{name} is missing: refused", "wifi_unclear")
            self.expect("home0 still sends", self.sends("phy0-ap0"), True)
        # the gap closes while the router looks: both are in the list, and the
        # way back leaves no access point silent
        vm.sh("echo name >/tmp/gap; echo 2 >/tmp/gaps")
        self.watched("a gap that closes: both are watched", sorted(SECTIONS))
        self.expect("the gap was there", vm.sh("cat /tmp/gaps"), "0")
        vm.sh("rm /usr/sbin/ubus /tmp/gap /tmp/gaps")
        reply = self.apply()
        self.expect("both are looked at", (reply.on_air, len(reply.radios)), (True, 2))
        self.ask(wp.cancel_command())
        state = self.state_until("reverted", time.monotonic() + SETTLE)
        self.expect("taken back", (state, self.saved()), ("reverted", [OLD, OLD]))
        self.passwords("both send with the old one again", OLD, NEW)

        # proven to be off: its only network was taken down
        vm.sh(
            "uci set network.idle=interface; uci set network.idle.proto=none; "
            "uci set network.idlebr=device; uci set network.idlebr.type=bridge; "
            "uci set network.idlebr.name=br-idle; "
            "uci set network.idle.device=br-idle; uci commit network; "
            "uci set wireless.home1.network=idle; uci commit wireless; "
            "wifi reload; sleep 10; ifdown idle; sleep 6"
        )
        self.watched("its network is down: left out", ["home0"])
        self.ask(wp.cancel_command())
        vm.sh(
            "uci set wireless.home1.network=lan; uci commit wireless; "
            "uci delete network.idle; uci delete network.idlebr; "
            "uci commit network; wifi reload; sleep 10"
        )

        # a radio that gave up is not off: a reload starts it again
        script = "/lib/netifd/wireless/mac80211.sh"
        vm.sh(
            f"mv {script} /tmp/; wifi down radio1; sleep 2; "
            "ubus call network.wireless up '{\"device\":\"radio1\"}'; sleep 8"
        )
        gave_up = (
            "ubus call network.wireless status | "
            "jsonfilter -e @.radio1.retry_setup_failed"
        )
        self.expect("the radio gave up", vm.sh(gave_up), "true")
        self.refused("a radio that gave up: refused", "wifi_starting")
        vm.sh(f"mv /tmp/mac80211.sh {script}; wifi reload; sleep 10")
        self.expect("a reload starts it again", self.sends("phy1-ap0"), True)

        # radar: for a minute the access point only listens, and hostapd does
        # not answer for it at all
        vm.sh(
            "uci set wireless.radio1.band=5g; uci set wireless.radio1.channel=52; "
            "uci commit wireless; wifi reload; sleep 4"
        )
        listens = "logread | grep -c 'phy1-ap0: DFS-CAC-START'"
        self.expect("it listens for radar", vm.sh(listens) != "0", True)
        self.refused("while it listens: refused", "wifi_starting")
        vm.sh("sleep 55")
        until = time.monotonic() + 60
        while (reply := self.arm(new=NEW)).error and time.monotonic() < until:
            time.sleep(3)
        self.expect("afterwards: both", (reply.error, reply.watched), (None, 2))
        reply = self.apply()
        self.expect("on air on the radar channel", reply.on_air, True)
        self.ask(wp.cancel_command())
        state = self.state_until("reverted", time.monotonic() + SETTLE)
        self.expect("taken back", (state, self.saved()), ("reverted", [OLD, OLD]))
        vm.sh(
            "uci set wireless.radio1.band=2g; uci set wireless.radio1.channel=6; "
            "uci commit wireless; wifi reload; sleep 12"
        )


def _phone_config(ssid: str, password: str, frequency: int) -> str:
    psk = hashlib.pbkdf2_hmac("sha1", password.encode(), ssid.encode(), 4096, 32)
    return (
        "ctrl_interface=/tmp/phone\nnetwork={\n"
        f"ssid={ssid.encode().hex()}\n"
        f"psk={psk.hex()}\n"
        f"key_mgmt=WPA-PSK\nscan_freq={frequency}\nfreq_list={frequency}\n}}\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", type=Path)
    image = parser.parse_args().image or vmt.download()
    for name in vmt.NAMESPACES:
        if name in netns.listnetns():
            netns.remove(name)
    vm = vmt.Vm(image)
    try:
        vm.setup()
        fwt._relay()
        checks = WifiChecks(vm)
        checks.install()
        checks.run()
    finally:
        vm.close()
    print(f"{checks.failed} failed" if checks.failed else "all passed")
    return 1 if checks.failed else 0


if __name__ == "__main__":
    sys.exit(main())
