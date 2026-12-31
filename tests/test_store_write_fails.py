"""A disk that does not write must not change how a router change ends.

Until Home Assistant 2026.12 ``Store.async_save`` logged a failed write, from
2027.1 it raises. In the middle of a run that skipped the confirmation or the
take-back and left a wrong end state (Q3 of the quality phase, 2026-12-31).

Two kinds of a failing store: one that raises itself (the same on every
version of Home Assistant), and the real ``Store`` on a disk that fails (shows
what the installed Home Assistant does). The worlds are those of the engines'
own tests.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util.file import WriteError
from test_dhcp_engine import RESERVE
from test_dhcp_engine import World as DhcpWorld
from test_dhcp_engine import world as dhcp_world  # noqa: F401 - fixture
from test_firewall import OPEN, SAFE, Env, config
from test_firmware_update import World as FirmwareWorld
from test_firmware_update import world as firmware_world  # noqa: F401 - fixture
from test_wifi_password import NEW_KEY
from test_wifi_password import World as WifiWorld
from test_wifi_password import world as wifi_world  # noqa: F401 - fixture

from custom_components.openwrt_router import store_guard


class RaisingStore:
    """Every write fails, as ``Store.async_save`` does from 2027.1."""

    def __init__(self) -> None:
        self.tried = 0

    async def async_load(self) -> Any:
        return None

    async def async_save(self, _data: Any) -> None:
        self.tried += 1
        raise WriteError("disk full")


def _broken(*_args: Any, **_kwargs: Any) -> None:
    raise WriteError("disk full")


@pytest.fixture(params=["raises", "disk"])
async def broken_store(request: Any, tmp_path: Any) -> AsyncIterator[Any]:
    """A store that cannot write."""
    if request.param == "raises":
        yield RaisingStore()
        return
    home = HomeAssistant(str(tmp_path))
    with (
        patch("homeassistant.helpers.storage.write_utf8_file_atomic", _broken),
        patch("homeassistant.helpers.storage.write_utf8_file", _broken),
    ):
        yield Store(home, 1, "openwrt_router.q3_probe", private=True)
    await home.async_stop(force=True)


async def test_the_helper_logs_and_goes_on(caplog: pytest.LogCaptureFixture) -> None:
    store = RaisingStore()
    with caplog.at_level(logging.WARNING):
        assert await store_guard.async_save_quietly(store, {"k": 1}, "A change") is False
    assert store.tried == 1
    assert "A change could not be stored (WriteError)" in caplog.text
    assert "disk full" not in caplog.text


async def test_the_helper_hides_no_bug() -> None:
    class Buggy:
        async def async_save(self, _data: Any) -> None:
            raise TypeError("a bug")

    with pytest.raises(TypeError):
        await store_guard.async_save_quietly(Buggy(), {}, "A change")


# --- firewall ----------------------------------------------------------------------------


async def test_a_firewall_change_is_saved_on_the_routers(
    monkeypatch: pytest.MonkeyPatch, broken_store: Any
) -> None:
    env = Env(monkeypatch, config(*SAFE), config(*SAFE))
    env.fw._store = broken_store
    run = await env.go(OPEN)
    assert (run.state, run.reason) == ("done", None)
    assert {r.state for r in run.routers} == {"saved"}
    for router in env.routers.values():
        assert router.log == ["read", "apply", "status", "confirm"]
        assert router.state == "confirmed"


async def test_a_firewall_change_nobody_keeps_is_taken_back(
    monkeypatch: pytest.MonkeyPatch, broken_store: Any
) -> None:
    env = Env(monkeypatch, config(*SAFE), config(*SAFE))
    env.fw._store = broken_store
    run = await env.go(OPEN, keep=False)
    assert (run.state, run.reason) == ("reverted", "taken_back")
    for router in env.routers.values():
        assert "cancel" in router.log and router.state == "reverted"


async def test_the_firewall_switch_answers(
    monkeypatch: pytest.MonkeyPatch, broken_store: Any
) -> None:
    env = Env(monkeypatch, config(*SAFE))
    env.fw._store = broken_store
    await env.fw.async_settings(enabled=False)
    assert env.fw.enabled is False
    await env.fw.async_dismiss()


# --- Wi-Fi password ----------------------------------------------------------------------


async def test_a_new_wifi_password_is_saved_on_the_routers(
    wifi_world: WifiWorld,  # noqa: F811
    broken_store: Any,
) -> None:
    world = wifi_world
    world.engine._store = broken_store
    run = await world.change()
    assert (run.state, run.reason) == ("done", None), world.states()
    assert world.keys() == {(NEW_KEY, NEW_KEY)}
    for name in ("e1", "e2"):
        assert world.kinds(name).count("confirm") == 1


async def test_a_wifi_password_that_does_not_send_is_taken_back(
    wifi_world: WifiWorld,  # noqa: F811
    broken_store: Any,
) -> None:
    world = wifi_world
    world.engine._store = broken_store
    world.routers["e2"].radio = "gone no"
    world.hurry(verify=0.05)
    run = await world.change()
    assert (run.state, run.reason) == ("reverted", "not_confirmed"), world.states()
    assert "cancel" in world.kinds("e1") and "cancel" in world.kinds("e2")


# --- router update -----------------------------------------------------------------------


async def test_a_router_update_runs_to_its_end(
    firmware_world: FirmwareWorld,  # noqa: F811
    broken_store: Any,
) -> None:
    world = firmware_world
    await world.check()
    await world.pin()  # the routers' host keys are confirmed
    world.updater._store = broken_store
    run = await world.update()
    assert run.state == "done", world.steps()
    assert {step for step, _failed, _reason in world.steps().values()} == {"done"}
    # the next run is not blocked
    await world.updater.async_dismiss()
    assert world.updater.run is None


# --- DHCP --------------------------------------------------------------------------------


async def test_a_fixed_address_is_saved_on_the_router(
    dhcp_world: DhcpWorld,  # noqa: F811
    broken_store: Any,
) -> None:
    world = dhcp_world
    world.engine._store = broken_store
    run = await world.change(RESERVE)
    assert (run.state, run.reason) == ("done", None)
    assert world.kinds() == ["apply", "status", "confirm"]
    assert world.gw.saved["ha_001122000101"]["ip"] == "192.0.2.110"


