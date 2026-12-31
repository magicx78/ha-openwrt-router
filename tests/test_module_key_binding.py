"""Every module that holds a key still gets it from the real core.

Since the key is bound to the module's registration
(docs/plans/2026-12-30-modulschluessel-bindung.md) a module that asked
without its registration would get no key and silently stop recording
(``module_key_missing``). One test per module: set up on the real core,
the key is exactly ``derive_module_key(installation, module, purpose)``
(so every stored pseudonym stays valid) and the core refused nothing.
"""

from __future__ import annotations

from typing import Any

import pytest
from config_manager_kit import cm_env
from core_test_provider import short_tmp_path  # noqa: F401 - short tmp_path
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
    llm_audit,
    rf_privacy,
    security_model,
    tm_engine,
    traffic_const,
)
from custom_components.openwrt_router.config_api import async_get_configuration_api
from custom_components.openwrt_router.const import (
    CONFIG_MANAGER_MODULE,
    CONFIG_ROUTE_PSEUDONYM_PURPOSE,
)
from custom_components.openwrt_router.core_errors import ConfigApiError
from custom_components.openwrt_router.core_models import derive_module_key
from custom_components.openwrt_router.rf_events import RF_MODULE


@pytest.fixture
def disks():
    with FakeDisks().patch() as fake:
        yield fake


async def _world() -> tuple[Any, Any, bytes]:
    hass = make_hass()
    add_users(hass)
    await setup_router(hass, FakeEntry("e1"), router_data())
    api = await async_get_configuration_api(hass, 1)
    return hass, api, await api.async_get_installation_key()


def _clean(hass: Any, issued: int = 1) -> None:
    stats = core_of(hass).manager.stats
    assert stats["module_keys_refused"] == 0
    assert stats["module_keys_issued"] >= issued


async def test_security_center(disks) -> None:
    from custom_components.openwrt_router.security_center import SecurityCenter
    hass, _api, installation = await _world()
    center = SecurityCenter(hass)
    await center.async_load()
    center.settings = {**center.settings, "enabled": True}
    await center.async_activate()
    assert center._module_key == derive_module_key(
        installation, security_model.MODULE_SOURCE, security_model.IDENTITY_KEY_PURPOSE
    )
    assert center.module_key_available
    _clean(hass)


async def test_network_diagnostics(disks) -> None:
    from custom_components.openwrt_router.diag_runtime import NetDiagnostics

    hass, _api, installation = await _world()
    diag = NetDiagnostics(hass)
    await diag.async_load()
    diag.settings["enabled"] = True
    await diag.async_activate()
    try:
        assert diag._module_key == derive_module_key(
            installation, diag_core.MODULE, diag_core.IDENTIFIER_KEY_PURPOSE
        )
        _clean(hass)
    finally:
        await diag.async_close()


async def test_traffic_analytics(disks) -> None:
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
    installation = await api.async_get_installation_key()
    assert engine._module_key == derive_module_key(
        installation, traffic_const.MODULE_NAME, traffic_const.IDENTITY_KEY_PURPOSE
    )
    assert engine.module_key_available
    _clean(hass)


async def test_configuration_manager(disks, tmp_path) -> None:
    env = await cm_env(disks, tmp_path)
    installation = await env.api.async_get_installation_key()
    assert await env.runtime.async_route_salt() == derive_module_key(
        installation, CONFIG_MANAGER_MODULE, CONFIG_ROUTE_PSEUDONYM_PURPOSE
    )
    assert env.runtime.stats["route_salt_ephemeral"] == 0
    _clean(env.hass)


async def test_time_machine(disks) -> None:
    hass, _api, installation = await _world()
    engine = tm_engine.TimeMachine(hass)
    assert await engine.async_module_key() == derive_module_key(
        installation, tm_engine.MODULE, "pseudonym"
    )
    _clean(hass)
    # released and bound again (the option switched off and on): the new
    # registration is used, not the old one
    engine._unbind_core()
    assert await engine.async_module_key() is not None
    _clean(hass, issued=2)


async def test_wifi_rf(disks, monkeypatch) -> None:
    from custom_components.openwrt_router.rf_center import RfCenter

    hass, _api, installation = await _world()
    monkeypatch.setattr(RfCenter, "enabled", property(lambda self: True))
    center = RfCenter(hass)
    await center.async_bind_core()
    assert center.module_key == derive_module_key(
        installation, RF_MODULE, rf_privacy.RF_PSEUDONYM_PURPOSE
    )
    _clean(hass)


async def test_llm_connector(disks) -> None:
    hass, _api, installation = await _world()
    audit = llm_audit.LlmAudit(hass)
    assert await audit.async_device_key() == derive_module_key(
        installation, llm_audit.MODULE, llm_audit.KEY_PURPOSE
    )
    _clean(hass)
    audit._unbind()  # what a restart of the core does to the binding
    assert await audit.async_device_key() is not None  # bound anew
    _clean(hass, issued=2)
    audit.close()


async def test_no_module_gets_the_key_of_another(disks) -> None:
    """All seven on one core: each registration opens only its own key."""
    hass, api, _installation = await _world()
    modules = {
        security_model.MODULE_SOURCE: "security_center.",
        diag_core.MODULE: diag_core.EVENT_PREFIX,
        traffic_const.MODULE_NAME: "traffic_analytics.",
        CONFIG_MANAGER_MODULE: "config_manager.",
        tm_engine.MODULE: tm_engine.EVENT_PREFIX,
        RF_MODULE: "wifi_rf.",
        llm_audit.MODULE: llm_audit.EVENT_PREFIX,
    }
    proofs = {
        module: api.register_event_prefix(prefix, module=module)
        for module, prefix in modules.items()
    }
    keys = set()
    for module, proof in proofs.items():
        keys.add(await api.async_get_module_key(module, "x", registration=proof))
        for other in modules:
            if other == module:
                continue
            with pytest.raises(ConfigApiError) as err:
                await api.async_get_module_key(other, "x", registration=proof)
            assert err.value.details["reason"] == "module_not_owner"
    assert len(keys) == len(modules)
