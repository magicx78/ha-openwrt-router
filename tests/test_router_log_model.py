"""Log page: sorting, cleaning and folding router messages (pure logic)."""

from __future__ import annotations

import json

import pytest

from custom_components.openwrt_router import router_log_model as m

KEY = b"k" * 32
NOW = 1_800_000_000_000
MAC = "02:00:5e:10:20:30"
CTX_NAMES = frozenset({"Tablet-Erika", "Beispiel-Heim", "router", "ab"})


def ctx(**more) -> m.Context:
    return m.Context(
        KEY, CTX_NAMES, {"192.168.1.50": MAC}, **{"presence": False, **more}
    )


def line(msg: str, *, kernel: bool = False, priority: int = 6, **more):
    entry = {"msg": msg, "source": 0 if kernel else 1, "priority": priority}
    return m.classify(entry, ctx(**more))


SECRET = "hunter2Secret"
# One line per program that could carry a secret or a name; none of it may
# survive (docs/log.md, "Datenschutz").
SECRET_LINES = [
    (
        f"dropbear[12]: Bad password attempt for '{SECRET}' from 192.168.1.50:5555",
        False,
    ),
    (
        f"dropbear[12]: Exit before auth from <192.168.1.50:1>: (user '{SECRET}', 1 fails)",
        False,
    ),
    (
        f"dropbear[12]: Login attempt for nonexistent user '{SECRET}' from 198.51.100.7:1",
        False,
    ),
    (f"uhttpd[1]: luci: failed login on / for {SECRET} from 192.168.1.50", False),
    (
        f"dispatcher.uc: luci: failed login on /admin for {SECRET} from 192.168.1.50",
        False,
    ),
    (f"rpcd[1]: login of {SECRET} refused", False),
    (f"sudo: {SECRET} : command not allowed", False),
    (
        f"ddns-scripts[33]: myddns: Local IP 'x' url https://example.org/update?t={SECRET}",
        False,
    ),
    (f"dnsmasq[5]: query[A] {SECRET}.example.org from 192.168.1.50", False),
    (
        f"dnsmasq[5]: 7 192.168.1.50/4444 forwarded {SECRET}.example.org to 192.0.2.1",
        False,
    ),
    (f"unbound[1]: [1:0] info: 192.168.1.50 {SECRET}.example. A IN", False),
    (f"https-dns-proxy[7]: 192.168.1.50 {SECRET}.example.org", False),
    (f"AdGuardHome[7]: {SECRET}.example.org blocked", False),
    (f"/usr/sbin/sshd[1]: Failed password for {SECRET} from 192.168.1.50", False),
    (f"sshd-auth[1]: Failed password for {SECRET} from 192.168.1.50", False),
    (f"otherd[1]: Failed password for invalid user {SECRET} from 192.168.1.50", False),
    (f"dnsmasq[5]: possible DNS-rebind attack detected: {SECRET}.example.org", False),
    (f"dnsmasq-dhcp[5]: DHCPACK(br-lan) 192.168.1.50 {MAC} {SECRET}", False),
    (
        f"dnsmasq-dhcp[5]: not giving name {SECRET}.lan to the DHCP lease of 192.168.1.50",
        False,
    ),
    (f"dnsmasq-dhcp[5]: 77 client provides name: {SECRET}", False),
    (
        f"openvpn[9]: TLS: Username/Password authentication failed for username '{SECRET}'",
        False,
    ),
    (f"pppd[9]: PAP authentication for user {SECRET} failed", False),
    (f'pppd[9]: rcvd [LCP] name = "{SECRET}"', False),
    (f"crond[4]: USER root pid 77 cmd /root/x.sh {SECRET}", False),
    (f"myscript: password={SECRET}", False),
    (f"myscript: Authorization: Bearer {SECRET}{SECRET}{SECRET}", False),
    (f"myscript: mail an {SECRET}@example.org ging nicht", False),
    (f'hostapd: Using interface phy0-ap0 with hwaddr {MAC} and ssid "{SECRET}"', False),
    (
        f"netifd: wg (99): private_key='{SECRET}aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa='",
        False,
    ),
]


@pytest.mark.parametrize("presence", [False, True])
@pytest.mark.parametrize("text,kernel", SECRET_LINES)
def test_no_secret_and_no_typed_name_survives(text, kernel, presence) -> None:
    result = line(text, kernel=kernel, presence=presence, priority=3)
    folder = m.Folder()
    if isinstance(result, m.Line):
        folder.add(result, NOW)
    kept = json.dumps(folder.rows())
    assert SECRET.lower() not in kept.lower()
    assert MAC not in kept.lower()
    assert "192.168.1.50" not in kept


def test_names_and_addresses_of_the_own_network_are_replaced() -> None:
    got = line(
        "foo: tablet-erika 192.168.1.9 fd00::1 2001:db8::7 an Beispiel-Heim um 12:30:01"
    )
    assert got.text == (
        "[Gerät] [interne Adresse] [interne Adresse] [interne Adresse] an [Gerät] um 12:30:01"
    )
    # a popular word and a two-letter name are no names
    assert line("foo: router ab 9.9.9.9 v1.2.3").text == "router ab 9.9.9.9 v1.2.3"


@pytest.mark.parametrize(
    "said,kept",
    [
        (
            "peer fe80::a8bb:ccff:fedd:eeff: timed out",
            "peer [interne Adresse]: timed out",
        ),
        ("fe80::1%br-lan up", "[interne Adresse]%br-lan up"),
        ("to [2001:db8:1:2:3:4:5:6]:443", "to [[interne Adresse]]:443"),
        ("10.0.0.5_x ip192.168.1.4", "[interne Adresse]_x ip[interne Adresse]"),
        # none of these is an address
        (
            "at 12:34:56 std::bad_alloc a::method",
            "at 12:34:56 std::bad_alloc a::method",
        ),
        ("pci 0000:01:00.0 1.2.3.4.5", "pci 0000:01:00.0 1.2.3.4.5"),
        # with a port as tcpdump writes it
        (
            "IP 192.168.1.5.53 > 192.168.1.9.4444: UDP",
            "IP [interne Adresse].53 > [interne Adresse].4444: UDP",
        ),
        ("login from 9.9.9.9 refused", "login from 9.9.9.9 refused"),
        ("user from-hunter2 x", "user [Name] x"),
        ("password for 1.2.3.4hunter2", "password for [Name]"),
        ("password for [hunter2]", "password for [Name]"),
        ("authentication failed for hunter2", "authentication failed for [Name]"),
        ("account for hunter2 locked", "account for [Name] locked"),
        ("Failed password for hunter2 x", "Failed password for [Name] x"),
        ("authentication failure for hunter2", "authentication failure for [Name]"),
    ],
)
def test_addresses_glued_to_other_text(said, kept) -> None:
    assert line(f"foo: {said}").text == kept


def test_similar_names_are_no_name_servers() -> None:
    assert line("torrentd: disk full").text == "disk full"
    assert line("namedropper: disk full").text == "disk full"
    for name in ("tor", "named", "Tor", "named-x"):
        assert isinstance(line(f"{name}: example.org"), str), name


def test_an_ipv6_address_never_stays_whatever_stands_around_it() -> None:
    for around in ("src:{} port", "a={};", "<{}>", "{}/64", "x{}y", "({}):", "{}::"):
        text = line("foo: " + around.format("fe80::a8bb:ccff:fedd:eeff")).text
        assert "a8bb" not in text and "eeff" not in text, text


def test_failed_login_keeps_root_only_and_where_it_came_from() -> None:
    root = line("dropbear[1]: Bad password attempt for 'root' from 9.9.9.9:1")
    assert (root.code, root.cls, root.severity) == ("auth.ssh_failed", "w", m.WARNING)
    assert root.fields == {"user": "root", "ip": "9.9.9.9", "reason": "bad_password"}
    other = line("dropbear[1]: Bad password attempt for 'erika' from 192.168.1.50:1")
    assert other.fields == {"user": "other", "from": "local", "reason": "bad_password"}
    assert other.device == m.device_ref(MAC, KEY)
    assert other.text is None


def test_who_is_there_is_only_counted_unless_wanted() -> None:
    joined = f"hostapd: phy0-ap0: AP-STA-CONNECTED {MAC} auth_alg=open"
    unknown = f"hostapd: phy0-ap0: STA {MAC} RADIUS: starting accounting session"
    assert line(joined) == m.COUNT_PRESENCE
    assert line(unknown) == m.COUNT_PRESENCE
    on = line(joined, presence=True)
    assert (on.cls, on.code, on.device) == (
        "c",
        "wifi.connected",
        m.device_ref(MAC, KEY),
    )
    assert line(unknown, presence=True).cls == "c"


def test_trouble_of_a_device_is_kept_with_its_pseudonym() -> None:
    got = line(f"hostapd: phy0-ap0: AP-STA-POSSIBLE-PSK-MISMATCH {MAC}")
    assert (got.cls, got.code, got.severity) == ("d", "wifi.psk_mismatch", m.WARNING)
    assert got.device == m.device_ref(MAC.upper().replace(":", "-"), KEY)
    assert m.device_ref(MAC, b"x" * 32) != got.device
    assert m.device_ref("nope", KEY) is None


def test_noise_is_counted() -> None:
    assert line("dnsmasq[1]: query[A] example.org from 192.168.1.50") == m.COUNT_DNS
    assert line("dnsmasq[1]: something new example.org") == m.COUNT_DNS
    assert line("crond[1]: USER root pid 2 cmd /bin/true", priority=3) == m.COUNT_CRON
    assert line("dnsmasq[1]: started, version 2.90").text == "started, version 2.90"


def test_kernel_lines() -> None:
    drop = (
        "[ 12.3] reject wan in: IN=wan OUT= MAC=02:00:00:00:00:01 SRC=9.9.9.9 "
        "DST=192.0.2.4 LEN=40 PROTO=TCP SPT=1 DPT=23"
    )
    got = line(drop, kernel=True)
    assert got.code == "fw.reject"
    assert got.fields == {
        "zone": "wan",
        "proto": "tcp",
        "dpt": 23,
        "dir": "in",
        "ip": "9.9.9.9",
    }
    assert line("[ 0.000000] Linux version 6.6", kernel=True).code == m.CODE_BOOT
    text = line("[ 5.1] mt7530 lan1: something odd", kernel=True, priority=4)
    assert (text.text, text.severity) == ("mt7530 lan1: something odd", m.INFO)
    assert line("[ 1.0] foo SRC=1.2.3.4 bar", kernel=True).code == "fw.other"
    # a program cannot pose as the kernel
    assert line("kernel: Out of memory: Killed process 1 (x)").code is None


@pytest.mark.parametrize(
    "bad", [None, 7, {}, {"msg": None}, {"msg": ""}, {"msg": "\x1b[0m"}]
)
def test_bad_entries_are_nothing(bad) -> None:
    assert m.classify(bad, ctx()) is None


def test_long_and_hostile_text_is_capped() -> None:
    got = line("foo: " + "a \u202e\x07" * 2000)
    assert len(got.text) <= m.TEXT_MAX
    assert "\u202e" not in got.text


# --- cursor ------------------------------------------------------------------


def e(i: int, t: int | None = None) -> dict:
    return {"id": i, "time": NOW if t is None else t, "msg": f"foo: {i}", "source": 1}


def ids(batch: m.Batch) -> list[int]:
    return [x["id"] for x, _t, _e in batch.lines]


def test_cursor_goes_on_after_a_restart_of_home_assistant() -> None:
    cursor = m.Cursor()
    assert ids(cursor.take([e(2), e(1)], NOW)) == [1, 2]
    again = m.Cursor.load(json.loads(json.dumps(cursor.dump())))
    batch = again.take([e(1), e(2), e(3)], NOW)
    assert (ids(batch), batch.missed, batch.restarted) == ([3], 0, False)
    assert ids(again.take([e(3)], NOW)) == []
    assert again.take([], NOW).lines == []
    batch = again.take([e(9), e(10)], NOW)
    assert (ids(batch), batch.missed) == ([9, 10], 5)
    assert m.Cursor.load(["x", None, None]) == m.Cursor()


def test_cursor_sees_a_restart_of_the_router() -> None:
    cursor = m.Cursor()
    cursor.take([e(500)], NOW)
    batch = cursor.take([e(1), e(2)], NOW + 1000)
    assert batch.restarted and ids(batch) == [1, 2] and batch.missed == 0
    # the same ids again, other lines
    cursor = m.Cursor()
    cursor.take([e(1), e(2)], NOW - 5000)
    batch = cursor.take([e(1, NOW + 1), e(2, NOW + 2), e(3, NOW + 3)], NOW + 5)
    assert batch.restarted and ids(batch) == [1, 2, 3]


def test_a_wrong_clock_takes_the_time_of_the_next_line() -> None:
    cursor = m.Cursor(last_id=9, last_time=1, last_ts=NOW - 60_000)
    batch = cursor.take([e(1, 0), e(2, NOW - 9 * m.DAY_MS), e(3, NOW - 500)], NOW)
    assert [(t, est) for _x, t, est in batch.lines] == [
        (NOW - 502, True),
        (NOW - 501, True),
        (NOW - 500, False),
    ]
    future = m.Cursor().take([e(1, NOW + m.DAY_MS)], NOW)
    assert [(t, est) for _x, t, est in future.lines] == [(NOW, True)]
    assert ids(m.Cursor().take([{"id": True}, {"id": "1"}, 4], NOW)) == []


# --- folding -------------------------------------------------------------------


def test_equal_messages_become_one_row() -> None:
    folder = m.Folder(seq=7)
    for i in range(5):
        folder.add(m.Line("m", 0, "foo", text=f"port {i} is odd"), NOW + i)
    folder.add(m.Line("m", 1, "foo", text="port 1 is odd"), NOW)
    rows = folder.close()
    assert [(r["i"], r.get("n", 1)) for r in rows] == [(8, 5), (9, 1)]
    assert (rows[0]["t"], rows[0]["l"]) == (NOW, NOW + 4)
    assert all(m.valid_row(json.loads(json.dumps(r))) for r in rows)
    assert len(folder) == 0


def test_folding_keeps_what_differs_apart() -> None:
    folder = m.Folder()

    def fw(ip: str, dpt: int) -> m.Line:
        return m.Line(
            "m",
            0,
            "kernel",
            code="fw.reject",
            fields={"zone": "wan", "ip": ip, "dpt": dpt},
        )

    folder.add(fw("9.9.9.9", 1), NOW)
    folder.add(fw("9.9.9.9", 2), NOW)
    [row] = folder.rows()
    assert row["f"] == {"zone": "wan", "ip": "9.9.9.9"}
    # failed logins of two addresses are two rows
    for ip in ("9.9.9.9", "8.8.8.8"):
        folder.add(
            m.Line("w", 1, "dropbear", code="auth.ssh_failed", fields={"ip": ip}), NOW
        )
    assert len(folder) == 3
    # a day is a file
    folder.add(fw("9.9.9.9", 1), NOW + m.DAY_MS)
    assert len(folder) == 4


def test_forget_device_in_open_rows() -> None:
    folder = m.Folder()
    folder.add(
        m.Line("d", 1, "hostapd", code="wifi.psk_mismatch", device="a" * 12), NOW
    )
    folder.add(
        m.Line("d", 1, "hostapd", code="wifi.psk_mismatch", device="b" * 12), NOW
    )
    assert folder.forget_device("a" * 12) == 1
    assert [r["d"] for r in folder.rows()] == ["b" * 12]


def test_program_count_has_no_text() -> None:
    count = m.ProgramCount()
    for i in range(80):
        count.add({"msg": f"prog{i}[1]: secret", "source": 1})
    count.add({"msg": "ohne programm", "source": 1})
    count.add({"msg": "[1.0] x", "source": 0})
    count.add(None)
    got = count.as_dict()
    assert len(got) <= m.ProgramCount.MAX + 1
    assert "secret" not in json.dumps(got)
    assert got["other"]["lines"] > 1
