"""Zusatzprüfungen für ha-openwrt-router v1.86.2.

Für eine isolierte Testkopie im Verzeichnis tests/ ablegen und aus dem Projekt
mit scripts/test.sh tests/test_stabilitaet.py -q -s --tb=short starten.
Diese Tests beschreiben gewünschtes Verhalten. Rot zeigt eine Abweichung.
Nur Projekt-Fixtures, temporäre Dateien und nachgestellte Fehler.
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util.file import WriteError
from test_log_privacy_q5 import restart, stored
from test_remote_access import answering, peers_world  # noqa: F401
from test_router_log_engine import (
    E1,
    E2,
    MAC,
    FakeStore,
    ask,
    codes,
    request,
    said,
    start,
)
from test_router_log_engine import (
    world as log_environment,  # noqa: F401
)

from custom_components.openwrt_router import log_views
from custom_components.openwrt_router import remote_timer as rt
from custom_components.openwrt_router import router_log_engine as log
from custom_components.openwrt_router.store_guard import NotStoredError


@pytest.fixture(autouse=True)
def no_receiver(monkeypatch):
    """Diese Tests brauchen keinen Syslog-Empfänger."""
    monkeypatch.setattr(log.RouterLog, "async_sync_receiver", AsyncMock())


@pytest.fixture
def world(log_environment):  # noqa: F811
    return log_environment


@pytest.mark.usefixtures("answering")
async def test_time_limit_survives_write_error_and_reload(tmp_path):
    """Wenn kein Ende gespeichert wird, darf der Test-Schalter nicht angehen."""
    home = HomeAssistant(str(tmp_path))
    try:
        w, switch, *_ = await peers_world(disabled="'1'")
        assert switch.is_on is False
        with patch.object(rt, "Store", Store):
            timers = rt.RemoteTimers(home)
            w.hass.data[rt._DATA_KEY] = timers
            uid = switch.unique_id
            await timers.async_attach(uid, "test", switch._async_time_is_over)
            with (
                patch(
                    "homeassistant.helpers.storage.write_utf8_file_atomic",
                    side_effect=WriteError("disk full"),
                ),
                patch(
                    "homeassistant.helpers.storage.write_utf8_file",
                    side_effect=WriteError("disk full"),
                ),
            ):
                try:
                    await switch.async_open_for(3600)
                except NotStoredError:
                    pass
            timers.async_detach(uid)
            after = rt.RemoteTimers(home)
            await after.async_attach(uid, "test", switch._async_time_is_over)
            print(
                "Timer: on / in memory / reloaded",
                switch.is_on,
                timers.until(uid) is not None,
                after.until(uid) is not None,
            )
            assert not switch.is_on or after.until(uid) is not None
    finally:
        await home.async_stop(force=True)


@pytest.mark.parametrize("silent", [True, False], ids=["silent", "exception"])
async def test_revocation_feedback_survives_write_error(world, silent):
    """Kein als wirksam dargestellter Widerruf, wenn er verloren geht."""
    await world.log.async_set({"enabled": True, "assistant": True})
    assert not (await ask(world, "log_summary"))[1]
    save = (
        AsyncMock(return_value=None)
        if silent
        else AsyncMock(side_effect=WriteError("disk full"))
    )
    with patch.object(world.log._store, "async_save", save):
        answer = await log_views.LogSettingsView().post(
            request(world, body={"assistant": False})
        )
        result = json.loads(answer.text)
        blocked_now = (await ask(world, "log_summary"))[1]
        await world.log.async_close()
    world.log = await start(world)
    blocked_after = (await ask(world, "log_summary"))[1]
    print(
        "KI: status / problem / blocked before and after reload",
        answer.status,
        result.get("problem"),
        blocked_now,
        blocked_after,
    )
    assert blocked_now
    assert blocked_after or answer.status >= 400


async def test_forget_after_loss_of_settings(world):
    """Wenn die Zuordnung fehlt, muss die Löschgrenze sichtbar sein."""
    await world.log.async_set({"enabled": True, "presence": True})
    world.log.observe(
        E2, said(f"hostapd: phy0-ap0: AP-STA-CONNECTED {MAC} auth_alg=open")
    )
    await world.log.async_close()
    old_ref = log.device_ref(MAC, world.log.key)
    assert old_ref in stored(world)
    FakeStore.disk.pop(log.STORAGE_KEY)
    world.log = await start(world)
    removed = await world.log.async_forget_device(MAC)
    print(
        "Zuordnung: removed / old reference present / problem",
        removed,
        old_ref in stored(world),
        world.log.problem,
    )
    assert old_ref not in stored(world) or world.log.problem


async def test_day_cap_after_restart(world, monkeypatch):
    """Verkleinerte Tagesgrenze, gleicher UTC-Tag, normale Meldungen."""
    monkeypatch.setattr(log, "DAY_ROWS_MAX", 5)
    await world.log.async_set({"enabled": True})
    words = ("ab", "bc", "cd", "de", "ef", "fg")
    world.log.observe(E1, said(*(f"foo: {w}" for w in words), first=1))
    first = codes(await world.page())
    assert first.count("message") == 5 and "log.capped" in first
    await restart(world)
    world.log.observe(E1, said("foo: gh", "foo: hi", first=7))
    now = codes(await world.page())
    print("Tagesgrenze: before / after", first.count("message"), now.count("message"))
    assert now.count("message") == 5


async def test_replay_if_cursor_write_lost(world):
    """Daten geschrieben, letzter Stand der Leseposition ging verloren."""
    await world.log.async_set({"enabled": True})
    lines = said("foo: unique-entry", first=1)
    with patch.object(world.log._store, "async_save", AsyncMock(return_value=None)):
        world.log.observe(E1, lines)
        await world.log.async_close()
    assert stored(world).count("unique-entry") == 1
    world.log = await start(world)
    world.log.observe(E1, lines)
    await world.log.async_flush()
    print(
        "Eintrag: on disk / in page",
        stored(world).count("unique-entry"),
        codes(await world.page()).count("message"),
    )
    assert stored(world).count("unique-entry") == 1


@pytest.mark.parametrize("flag", ["assistant", "enabled"])
async def test_real_store_after_disabled_log_option(world, tmp_path, flag):
    """Echter HA-Store, alte Zustimmung, abgelehnte Speicherung bis zum Neuladen."""
    home = HomeAssistant(str(tmp_path / "ha-settings"))
    try:
        # Keep the project's test world for data and permissions. Only persistence
        # is provided by Home Assistant itself, including its exception behavior.
        await world.log.async_close()
        with patch.object(log, "Store", lambda _h, *a, **kw: Store(home, *a, **kw)):
            world.log = await start(world)
            await world.log.async_set({"enabled": True, "assistant": True})
            await restart(world)
            assert world.log.settings[flag] is True
            with (
                patch(
                    "homeassistant.helpers.storage.write_utf8_file_atomic",
                    side_effect=WriteError("disk full"),
                ) as atomic,
                patch(
                    "homeassistant.helpers.storage.write_utf8_file",
                    side_effect=WriteError("disk full"),
                ) as normal,
            ):
                answer = await log_views.LogSettingsView().post(
                    request(world, body={flag: False})
                )
                assert atomic.called or normal.called
                assert not world.log.settings[flag]
                if flag == "assistant":
                    assert (await ask(world, "log_summary"))[1]
                await world.log.async_close()
            world.log = await start(world)
            after = world.log.settings[flag]
            body = json.loads(answer.text)
            print(
                "HA Store:",
                flag,
                answer.status,
                body.get("problem"),
                "enabled again:",
                after,
            )
            if flag == "assistant" and after:
                assert not (await ask(world, "log_summary"))[1]
            assert not after or answer.status >= 400
    finally:
        await world.log.async_close()
        await home.async_stop(force=True)
        world.log = await start(world)
