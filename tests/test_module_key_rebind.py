"""Module keys survive rebinding: core restart, off and on, retry, races.

Follow-up to tests/test_module_key_binding.py (found by the independent
review of the binding): the module must always present its LIVE
registration. A stale one would be refused (``module_not_owner``) and the
module would silently stop recording. Every step: same key, no refusal.
"""

from __future__ import annotations

import asyncio

import pytest
from core_testkit import (
    FakeDisks,
    FakeEntry,
    add_users,
    core_of,
    make_hass,
    router_data,
    setup_router,
)

from custom_components.openwrt_router import (
    diag_core,
    rf_privacy,
    security_model,
    traffic_const,
)
from custom_components.openwrt_router.config_api import async_get_configuration_api
from custom_components.openwrt_router.core_models import derive_module_key
from custom_components.openwrt_router.enterprise_core import async_unload_entry_core
from custom_components.openwrt_router.rf_events import RF_MODULE


@pytest.fixture
def disks():
    with FakeDisks().patch() as fake:
        yield fake


async def _world():
    hass = make_hass()
    add_users(hass)
    entry = FakeEntry("e1")
    await setup_router(hass, entry, router_data())
    api = await async_get_configuration_api(hass, 1)
    return hass, entry, await api.async_get_installation_key()


async def _restart_core(hass, entry):
    old = core_of(hass)
    await async_unload_entry_core(hass, entry)
    await setup_router(hass, entry, router_data())
    new = core_of(hass)
    assert new is not old
    return new


def _stats(hass):
    return core_of(hass).manager.stats


async def test_security(disks):
    from custom_components.openwrt_router.security_center import SecurityCenter

    hass, entry, inst = await _world()
    want = derive_module_key(
        inst, security_model.MODULE_SOURCE, security_model.IDENTITY_KEY_PURPOSE
    )
    c = SecurityCenter(hass)
    await c.async_load()
    c.settings = {**c.settings, "enabled": True}
    await c.async_activate()
    assert c._module_key == want
    # concurrent binds
    c._unbind_core()
    await asyncio.gather(
        c._async_bind_core(), c._async_bind_core(), c._async_bind_core()
    )
    assert c._module_key == want
    assert _stats(hass)["module_keys_refused"] == 0
    # core restart
    await _restart_core(hass, entry)
    await c._async_bind_core()
    assert c._module_key == want
    assert _stats(hass)["module_keys_refused"] == 0
    # retry path: key dropped, fetch again on same binding
    c._module_key = None
    await c._async_retry_module_key()
    assert c._module_key == want
    assert _stats(hass)["module_keys_refused"] == 0


async def test_diag(disks):
    from custom_components.openwrt_router.diag_runtime import NetDiagnostics

    hass, entry, inst = await _world()
    want = derive_module_key(inst, diag_core.MODULE, diag_core.IDENTIFIER_KEY_PURPOSE)
    d = NetDiagnostics(hass)
    await d.async_load()
    d.settings["enabled"] = True
    await d.async_activate()
    try:
        assert d._module_key == want
        await d.async_deactivate()
        assert d._module_key is None
        await d.async_activate()
        assert d._module_key == want
        d._unbind_core()
        await asyncio.gather(d._async_bind_core(), d._async_bind_core())
        assert d._module_key == want
        assert _stats(hass)["module_keys_refused"] == 0
        await _restart_core(hass, entry)
        await d._async_bind_core()
        assert d._module_key == want
        d._module_key = None
        await d._async_retry_module_key()
        assert d._module_key == want
        assert _stats(hass)["module_keys_refused"] == 0
    finally:
        await d.async_close()


async def test_traffic(disks):
    from custom_components.openwrt_router.const import OPTION_TRAFFIC_ENABLED
    from custom_components.openwrt_router.traffic_engine import (
        async_apply_traffic_options,
        async_setup_traffic,
    )

    hass = make_hass()
    entry = FakeEntry("e1")
    coord = await setup_router(hass, entry, router_data())
    engine = await async_setup_traffic(hass, entry, coord)
    await async_apply_traffic_options(hass, "e1", {OPTION_TRAFFIC_ENABLED: True})
    api = await async_get_configuration_api(hass, 1)
    inst = await api.async_get_installation_key()
    want = derive_module_key(
        inst, traffic_const.MODULE_NAME, traffic_const.IDENTITY_KEY_PURPOSE
    )
    assert engine._module_key == want
    await async_apply_traffic_options(hass, "e1", {OPTION_TRAFFIC_ENABLED: False})
    await async_apply_traffic_options(hass, "e1", {OPTION_TRAFFIC_ENABLED: True})
    assert engine._module_key == want
    assert _stats(hass)["module_keys_refused"] == 0
    await _restart_core(hass, entry)
    await engine._async_bind_core()
    assert engine._module_key == want
    engine._module_key = None
    await engine._async_fetch_module_key()
    assert engine._module_key == want
    assert _stats(hass)["module_keys_refused"] == 0


async def test_rf(disks, monkeypatch):
    from custom_components.openwrt_router.rf_center import RfCenter

    hass, entry, inst = await _world()
    monkeypatch.setattr(RfCenter, "enabled", property(lambda self: True))
    want = derive_module_key(inst, RF_MODULE, rf_privacy.RF_PSEUDONYM_PURPOSE)
    c = RfCenter(hass)
    await c.async_bind_core()
    assert c.module_key == want
    c._unbind_core()
    await asyncio.gather(c.async_bind_core(), c.async_bind_core())
    assert c.module_key == want
    await _restart_core(hass, entry)
    await c.async_bind_core()
    assert c.module_key == want
    c.module_key = None
    await c.async_bind_core()
    assert c.module_key == want
    assert _stats(hass)["module_keys_refused"] == 0


async def test_tm_llm(disks):
    from custom_components.openwrt_router import llm_audit, tm_engine

    hass, entry, _inst = await _world()
    e = tm_engine.TimeMachine(hass)
    a = llm_audit.LlmAudit(hass)
    k1 = await e.async_module_key()
    k2 = await a.async_device_key()
    assert k1 and k2
    r = await asyncio.gather(
        e.async_module_key(),
        e.async_module_key(),
        a.async_device_key(),
        a.async_device_key(),
    )
    assert r == [k1, k1, k2, k2]
    await _restart_core(hass, entry)
    r = await asyncio.gather(
        e.async_module_key(),
        e.async_module_key(),
        a.async_device_key(),
        a.async_device_key(),
    )
    assert r == [k1, k1, k2, k2]
    assert _stats(hass)["module_keys_refused"] == 0
    a.close()
