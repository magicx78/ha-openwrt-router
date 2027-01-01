"""Q10.4, a new VPN device: made once, nothing secret in a failure.

What is checked elsewhere: permission and option, odd requests, a refusal
(``test_vpn_devices``), the disk (``test_store_disk_full_router_edits``,
``test_timed_access_proven_q8``), the end of an access for some time
(``test_timed_access_proven_q8``).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

from test_remote_access import MemoryStore
from test_vpn_devices import (  # noqa: F401 - store is a fixture
    ask,
    new,
    store,
    world,
    writes,
)

from custom_components.openwrt_router import vpn_devices as vd

REMOVE = vd.OpenWrtVpnDeviceRemoveView
KEY = re.compile(r"[A-Za-z0-9+/]{43}=")


async def test_a_double_tap_makes_one_device() -> None:
    env = world()
    first, second = await asyncio.gather(ask(env, new()), ask(env, new()))
    assert first[0] == 200
    assert (second[0], second[1]["code"]) == (409, "name_used")
    assert len(writes(env)) == 1 and len(MemoryStore.saved["gw"]) == 1
    assert "config" not in second[1]


async def test_after_a_lost_answer_the_same_name_makes_no_second_device(
    caplog: Any,
) -> None:
    caplog.set_level(logging.DEBUG)
    env = world()
    env.router.shell_rc = -1  # it may be on the router
    status, body, _ = await ask(env, new())
    assert (status, body["code"]) == (502, "not_confirmed")
    # the failure carries no key and no configuration, and the log neither
    assert set(body) == {"message", "code"}
    command = writes(env)[0]
    for secret in KEY.findall(command):
        assert secret not in json.dumps(body) and secret not in caplog.text
    # asked again: refused by the name, the router is not asked a second time
    env.router.shell_rc = 0
    status, body, _ = await ask(env, new())
    assert (status, body["code"]) == (409, "name_used")
    assert len(writes(env)) == 1
    # the way out: take the unclear one off (works also when it never arrived)
    [section] = MemoryStore.saved["gw"]
    env.router.shell_rc = 11
    assert (await ask(env, {"router": "gw", "id": section}, view=REMOVE))[0] == 200
    assert MemoryStore.saved == {}
    env.router.shell_rc = 0
    assert (await ask(env, new()))[0] == 200


async def test_a_double_tap_takes_a_device_off_once() -> None:
    env = world()
    section = (await ask(env, new()))[1]["id"]
    body = {"router": "gw", "id": section}
    first, second = await asyncio.gather(
        ask(env, body, view=REMOVE), ask(env, body, view=REMOVE)
    )
    assert first[0] == 200
    assert (second[0], second[1]["code"]) == (404, "not_found")
    assert len(writes(env)) == 2  # made once, taken off once


async def test_the_list_of_devices_survives_a_reload() -> None:
    env = world()
    section = (await ask(env, new()))[1]["id"]
    again = world()  # new controllers, the same disk
    info = await vd.async_devices(again.hass, again.entry, "wg0", again.coordinator.data)
    assert [d["id"] for d in info["made_here"]] == [section]
    assert (await ask(again, new()))[1]["code"] == "name_used"
    assert writes(again) == []
