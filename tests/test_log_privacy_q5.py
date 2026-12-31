"""Log page, quality check Q5: what stays private, what is deleted, how long.

Clock and data are invented. Found here and fixed with these tests:

* a public IPv6 address of an own device was stored whole (its last half can
  be the MAC address),
* a line received over the network before a device was deleted could become
  a row about that device afterwards,
* a file left half written by a crash was never counted and never deleted,
* when packing failed, nothing was deleted for age or space either.
"""

from __future__ import annotations

import gzip
import json
import os
import stat
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from core_testkit import USER_ID
from llm_kit import E1, E2, R2
from test_router_log_engine import (  # noqa: F401 - fixtures
    MAC,
    NAME,
    T0,
    FakeStore,
    ask,
    codes,
    received,
    request,
    said,
    start,
    world,
)

from custom_components.openwrt_router import llm_log, llm_tools, log_views
from custom_components.openwrt_router import router_log_engine as mod
from custom_components.openwrt_router.router_log_model import DAY_MS
from custom_components.openwrt_router.router_log_store import (
    MAX_BYTES,
    LogFiles,
    day_of,
)
from custom_components.openwrt_router.tm_query import QueryError, parse_query

NOW = 1_800_000_000_000
TODAY = day_of(NOW)
# A public address whose last half is made of the MAC 00:11:22:33:44:55.
V6 = "2a01:db8:1:2:211:22ff:fe33:4455"
V6_NET = "2a01:db8:1:2::/64"
LAN = "192.168.1.23"
FW_MAC = "02:00:00:00:0b:01:02:00:00:00:0b:09"


def row(i: int, t: int = NOW, c: str = "m", **more) -> dict:
    return {"i": i, "t": t, "c": c, "p": "foo", "x": f"text {i}", **more}


def stored(w) -> str:
    """Everything the log page keeps on disk, unpacked."""
    out = ""
    for path in sorted(w.log.files.base.rglob("*")):
        if path.is_file():
            data = path.read_bytes()
            out += (gzip.decompress(data) if path.suffix == ".gz" else data).decode()
    return out + json.dumps(FakeStore.disk)


async def restart(w) -> None:
    await w.log.async_close()
    w.log = await start(w)


# --- what is stored ---------------------------------------------------------------------


async def test_nothing_private_reaches_the_disk(world) -> None:
    world.ap().clients[0]["hostname"] = NAME
    world.ap().clients[0]["ip"] = LAN
    await world.log.async_set({"enabled": True, "presence": True})
    world.log.observe(
        E2,
        said(
            f"hostapd: phy0-ap0: AP-STA-CONNECTED {MAC} auth_alg=open",
            f"dnsmasq-dhcp: DHCPACK(br-lan) {LAN} {MAC} {NAME}",
            f"foo: device {NAME} at {LAN} password=hunter2 token=abcDEF123456",
            f"dropbear: Bad password attempt for 'hunter2' from {LAN}:1",
            "dropbear: Bad password attempt for 'hunter2' from 9.9.9.9:1",
            f"dropbear: Bad password attempt for 'hunter2' from {V6}:1",
            f"dnsmasq: query[A] secret.example.org from {LAN}",
            "ddns-scripts: update failed token=XYZSECRET999",
        ),
    )
    world.log.observe(
        E2,
        said(
            f"reject wan in: IN=wan OUT= MAC={FW_MAC}:08:00 SRC=9.9.9.9 "
            "DST=1.1.1.1 LEN=40 PROTO=TCP SPT=1 DPT=22",
            f"reject lan forward: IN=br-lan OUT=wan MAC={FW_MAC}:86:dd SRC={V6} "
            "DST=2a01:db8:ffff::1 LEN=40 PROTO=TCP SPT=1 DPT=443",
            f"reject lan forward: IN=br-lan OUT=wan MAC={FW_MAC}:08:00 SRC={LAN} "
            "DST=8.8.8.8 LEN=40 PROTO=TCP SPT=1 DPT=443",
            source=0,
        ),
    )
    await world.log.async_flush()
    text = stored(world)
    for secret in (
        MAC,
        NAME,
        LAN,
        "hunter2",
        "abcDEF123456",
        "secret.example",
        "XYZSECRET999",
        V6,
        "fe33:4455",
    ):
        assert secret not in text, secret
    # the stranger stays visible: an IPv4 address whole, of IPv6 the network
    assert text.count('"ip":"9.9.9.9"') == 2
    assert text.count(f'"ip":"{V6_NET}"') == 2


@pytest.mark.parametrize("tools", [llm_log.TEXT_TOOLS, llm_log.CODE_TOOLS])
async def test_the_ai_gets_no_address_but_knows_the_same_stranger(
    world, tools
) -> None:
    await world.log.async_set({"enabled": True, "assistant": True})
    world.log.observe(
        E2,
        said(
            f"dropbear: Bad password attempt for 'x' from {V6}:1",
            "dropbear: Bad password attempt for 'x' from 9.9.9.9:1",
            first=1,
        ),
    )
    body, error = await ask(world, "log_search", {"limit": 50}, tools)
    text = json.dumps(body)
    assert not error and "2a01" not in text and "9.9.9.9" not in text
    refs = [i["details"]["foreign_address_ref"] for i in body["items"]]
    assert len(refs) == 2 and all(refs) and refs[0] != refs[1]


def test_files_and_folders_are_for_the_owner_only(tmp_path) -> None:
    old = os.umask(0)
    try:
        files = LogFiles(tmp_path / "log")
        files.append("gw", [row(1, NOW - DAY_MS, d="a" * 12), row(2, NOW - DAY_MS)], TODAY)
        files.append("gw", [row(3)], TODAY)
        files.pack(TODAY)
        files.append("gw", [row(4, NOW - DAY_MS)], TODAY)  # a late row
        files.forget_device("a" * 12)  # a rewrite
    finally:
        os.umask(old)
    paths = [tmp_path / "log", *(tmp_path / "log").rglob("*")]
    assert len(paths) == 4
    for path in paths:
        mode = stat.S_IMODE(path.stat().st_mode)
        assert mode == (0o700 if path.is_dir() else 0o600), path


# --- who may read ----------------------------------------------------------------------


async def test_the_ai_answers_administrators_only(world) -> None:
    await world.log.async_set({"enabled": True, "assistant": True})
    for tools in (llm_log.TEXT_TOOLS, llm_log.CODE_TOOLS):
        for name in tools:
            with patch.object(
                llm_tools, "time", SimpleNamespace(time=lambda: world.now)
            ):
                body, error = await llm_tools.async_run_tool(
                    world.hass,
                    name,
                    {},
                    user_id=USER_ID,
                    audit=world.audit,
                    tools=tools,
                )
            assert error and body["error"] == "not_authorized"


async def test_the_ai_switch_survives_a_restart_in_both_positions(world) -> None:
    await world.log.async_set({"enabled": True, "assistant": True})
    await restart(world)
    assert (await ask(world, "log_summary"))[1] is False
    await world.log.async_set({"assistant": False})
    await restart(world)
    for tools in (llm_log.TEXT_TOOLS, llm_log.CODE_TOOLS):
        for name in tools:
            body, error = await ask(world, name, {}, tools)
            assert error and body["error"] == "switched_off"


def test_the_time_machine_of_everybody_has_no_router_messages() -> None:
    for source in ("router_log", "integration_log", "changes"):
        with pytest.raises(QueryError):
            parse_query({"source": source}, T0)


async def test_a_wrong_body_changes_nothing(world) -> None:
    for view, body in (
        (log_views.LogSettingsView, {"enabled": True, "x": 1}),
        (log_views.LogSettingsView, {"enabled": "true"}),
        (log_views.LogSettingsView, []),
        (log_views.LogDeleteView, {"all": False}),
        (log_views.LogDeleteView, {"mac": "zz"}),
        (log_views.LogDeleteView, {"all": True, "extra": 1}),
    ):
        answer = await view().post(request(world, body=body))
        assert answer.status == 400, body
    assert world.log.settings["enabled"] is False


# --- deleting -----------------------------------------------------------------------------


async def test_deleted_stays_deleted_over_a_restart(world) -> None:
    await world.log.async_set({"enabled": True, "presence": True})
    lines = (
        f"hostapd: phy0-ap0: AP-STA-CONNECTED {MAC} auth_alg=open",
        f"hostapd: phy0-ap0: AP-STA-POSSIBLE-PSK-MISMATCH {MAC}",
        "foo: stays",
    )
    world.log.observe(E2, said(*lines, at=T0 - 2 * 86400, first=1))
    await world.log.async_flush()
    world.log.files.pack(day_of(int(T0 * 1000)))  # a packed day
    world.log.observe(E2, said(*lines, first=4))
    await world.log.async_flush()  # today's file
    world.log.observe(E2, said(*lines, first=7))  # not written yet
    ref = mod.device_ref(MAC, world.log.key)
    assert stored(world).count(ref) == 4
    assert await world.log.async_forget_device(MAC) == 6
    await restart(world)
    assert ref not in stored(world)
    window = {"from": T0 - 5 * 86400}
    assert codes(await world.page(**window)) == ["message"] * 3
    await world.log.async_clear()
    await restart(world)
    assert codes(await world.page(**window)) == []
    assert not [p for p in world.log.files.base.rglob("*") if p.is_file()]
    # the router still has the lines: none comes back
    world.log.observe(E2, said(*lines, first=7))
    assert codes(await world.page(**window)) == []


async def test_a_deleted_device_does_not_come_back_from_received_lines(world) -> None:
    await world.log.async_set({"enabled": True})
    world.log._senders = {R2: E2}
    world.log.observe(E2, said("foo[1]: a", first=1))
    received(
        world,
        f"phy0-ap0: AP-STA-POSSIBLE-PSK-MISMATCH {MAC}",
        T0 + 5,
        proc="hostapd",
        router=R2,
    )
    assert await world.log.async_forget_device(MAC) == 0
    world.now = T0 + 60
    world.log.observe(E2, said("foo[1]: z", at=T0 + 60, first=4))
    marks = (await world.page())["marks"]
    assert "wifi.psk_mismatch" not in [m["code"] for m in marks]
    # the gap is said instead
    assert [m["log"]["count"] for m in marks if m["code"] == "log.gap"] == [2]


def test_a_half_written_file_counts_and_goes(tmp_path) -> None:
    files = LogFiles(tmp_path / "log")
    files.append("gw", [row(1, NOW - DAY_MS, d="a" * 12)], TODAY)
    orphan = tmp_path / "log" / "gw" / f"{day_of(NOW - DAY_MS)}.m.jsonl.gz.tmp"
    orphan.write_bytes(b'\n{"i":9,"d":"aaaaaaaaaaaa","x":"left by a crash"}' * 100)
    assert files.usage()[0] > orphan.stat().st_size
    files.expire(NOW)
    assert not orphan.exists()
    assert [r["i"] for _n, r in files.search(["gw"], 0, NOW + 1).rows] == [1]


# --- how long and how much -------------------------------------------------------------------


@pytest.mark.parametrize(("cls", "days"), [("w", 90), ("m", 30), ("d", 14), ("c", 7)])
def test_each_class_lives_its_days(tmp_path, cls, days) -> None:
    files = LogFiles(tmp_path / "log")
    midnight = NOW - NOW % DAY_MS
    for i, age in enumerate((days, days + 1, days + 2), 1):
        files.append("gw", [row(i, midnight - age * DAY_MS + 5, cls)], TODAY)
    files.expire(midnight + 10)
    left = [r["i"] for _n, r in files.search(["gw"], 0, NOW + DAY_MS).rows]
    # the day that just ran out may stay until the next day is over
    assert left in ([1], [2, 1])
    files.expire(midnight + DAY_MS + 10)
    assert [r["i"] for _n, r in files.search(["gw"], 0, NOW + DAY_MS).rows] == []


async def test_old_rows_go_while_it_is_off_and_over_restarts(world) -> None:
    await world.log.async_set({"enabled": True, "presence": True})
    world.log.observe(
        E1,
        said(
            "foo: hello",
            f"hostapd: phy0-ap0: AP-STA-CONNECTED {MAC} auth_alg=open",
            f"hostapd: phy0-ap0: AP-STA-POSSIBLE-PSK-MISMATCH {MAC}",
            "dropbear: Bad password attempt for 'erika' from 9.9.9.9:1",
        ),
    )
    await world.log.async_set({"enabled": False})
    seen = {}
    for days in (6, 9, 16, 32, 92):
        world.now = T0 + days * 86400
        await restart(world)
        assert world.log.settings["enabled"] is False
        await world.log._on_timer(None)
        seen[days] = sorted(
            p.name.split(".")[1] for p in world.log.files.base.rglob("*.jsonl*")
        )
    assert seen == {
        6: ["c", "d", "m", "w"],
        9: ["d", "m", "w"],
        16: ["m", "w"],
        32: ["w"],
        92: [],
    }


async def test_rows_still_go_when_packing_fails(world) -> None:
    await world.log.async_set({"enabled": True})
    world.log.observe(E1, said("foo: hello"))
    await world.log.async_flush()
    world.now = T0 + 40 * 86400
    world.log._tidied = None
    with patch.object(LogFiles, "pack", side_effect=OSError(28, "full")):
        await world.log.async_flush()
    assert not list(world.log.files.base.rglob("*.jsonl*"))


def test_the_real_limit_of_50_mb(tmp_path) -> None:
    files = LogFiles(tmp_path / "log")
    i = 0
    for day in range(40, 0, -1):
        rows = []
        for _ in range(1300):
            i += 1
            cls = "w" if i % 10 == 0 else "m"
            rows.append(row(i, NOW - day * DAY_MS, cls, x=os.urandom(600).hex()))
        files.append("gw" if day % 2 else "ap", rows, TODAY)
    before, _ = files.usage()
    files.expire(NOW)
    after, _ = files.usage()
    assert before > MAX_BYTES >= after > MAX_BYTES * 0.9
    # warnings last: every day still has them
    assert len(list((tmp_path / "log").rglob("*.w.jsonl*"))) == 40
    assert len(list((tmp_path / "log").rglob("*.m.jsonl*"))) < 40
