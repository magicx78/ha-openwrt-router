"""Module keys go only to the module's own registration (follow-up to B1).

``api.async_get_module_key(module, purpose, registration=...)`` checks WHO
asks: ``registration`` is the remover ``register_event_prefix`` returned to
the module in this core run. The shared ``ConfigurationApi`` object carries
no caller identity, so before 1.86 any code holding it got the key of
another registered module by naming it and could recompute that module's
client pseudonyms. Plan: docs/plans/2026-12-30-modulschluessel-bindung.md.
"""

from __future__ import annotations

import pytest
from core_test_provider import (
    restart,
    short_tmp_path,  # noqa: F401 - short tmp_path (Windows path limit)
    start_env,
    stop_env,
)
from core_testkit import FakeDisks, core_of

from custom_components.openwrt_router.core_errors import ConfigApiError
from custom_components.openwrt_router.core_models import derive_module_key

OWNER = "security_center"
OTHER = "net_diagnostics"


@pytest.fixture
def disks():
    with FakeDisks().patch() as fake:
        yield fake


async def _refused(env, module: str, registration: object) -> None:
    stats = core_of(env.hass).manager.stats
    refused, issued = stats["module_keys_refused"], stats["module_keys_issued"]
    with pytest.raises(ConfigApiError) as err:
        await env.api.async_get_module_key(
            module, "pseudonyms", registration=registration
        )
    assert err.value.details["reason"] == "module_not_owner"
    assert stats["module_keys_refused"] == refused + 1
    assert stats["module_keys_issued"] == issued


async def test_a_module_gets_its_key_with_its_own_registration(disks, tmp_path) -> None:
    env = await start_env(disks, tmp_path)
    try:
        mine = env.api.register_event_prefix(f"{OWNER}.", module=OWNER)
        env.api.register_event_prefix(f"{OTHER}.", module=OTHER)
        installation = await env.api.async_get_installation_key()
        key = await env.api.async_get_module_key(OWNER, "pseudonyms", registration=mine)
        # the key itself is the one every earlier version derived
        assert key == derive_module_key(installation, OWNER, "pseudonyms")
        assert core_of(env.hass).manager.stats["module_keys_refused"] == 0
    finally:
        await stop_env(env)


async def test_other_module_does_not_get_the_key(disks, tmp_path) -> None:
    env = await start_env(disks, tmp_path)
    try:
        env.api.register_event_prefix(f"{OWNER}.", module=OWNER)
        # net_diagnostics holds only its own registration ...
        theirs = env.api.register_event_prefix(f"{OTHER}.", module=OTHER)
        # ... and asks for the key of security_center: by name alone,
        with pytest.raises(ConfigApiError) as err:
            await env.api.async_get_module_key(OWNER, "pseudonyms")
        assert err.value.details["reason"] == "module_not_owner"
        assert core_of(env.hass).manager.stats["module_keys_refused"] == 1
        # with its own registration,
        await _refused(env, OWNER, theirs)
        # and with things that are no registration at all
        for fake in (object(), lambda: None, "security_center", True, [], {}):
            await _refused(env, OWNER, fake)
    finally:
        await stop_env(env)


async def test_a_removed_registration_gets_no_key(disks, tmp_path) -> None:
    env = await start_env(disks, tmp_path)
    try:
        first = env.api.register_event_prefix(f"{OWNER}.", module=OWNER)
        first()
        # registered again (a module that was switched off and on): only
        # the new registration counts
        second = env.api.register_event_prefix(f"{OWNER}.", module=OWNER)
        await _refused(env, OWNER, first)
        key = await env.api.async_get_module_key(
            OWNER, "pseudonyms", registration=second
        )
        assert len(key) == 32
        second()
        with pytest.raises(ConfigApiError) as err:
            await env.api.async_get_module_key(
                OWNER, "pseudonyms", registration=second
            )
        assert err.value.details["reason"] == "module_not_registered"
    finally:
        await stop_env(env)


async def test_registering_twice_keeps_both_until_removed(disks, tmp_path) -> None:
    """A second registration of the same prefix (an entry reload that binds
    again before the old binding is released) must not lock the first out."""
    env = await start_env(disks, tmp_path)
    try:
        first = env.api.register_event_prefix(f"{OWNER}.", module=OWNER)
        second = env.api.register_event_prefix(f"{OWNER}.", module=OWNER)
        a = await env.api.async_get_module_key(OWNER, "pseudonyms", registration=first)
        b = await env.api.async_get_module_key(OWNER, "pseudonyms", registration=second)
        assert a == b
        first()  # the older remover: the prefix stays (registered again since)
        assert OWNER in core_of(env.hass).audit.registered_modules()
        await _refused(env, OWNER, first)
        assert (
            await env.api.async_get_module_key(
                OWNER, "pseudonyms", registration=second
            )
            == a
        )
    finally:
        await stop_env(env)


async def test_a_registration_of_an_earlier_core_run_gets_no_key(
    disks, tmp_path
) -> None:
    env = await start_env(disks, tmp_path)
    old = env.api.register_event_prefix(f"{OWNER}.", module=OWNER)
    before = await env.api.async_get_module_key(OWNER, "pseudonyms", registration=old)
    env = await restart(env)
    try:
        new = env.api.register_event_prefix(f"{OWNER}.", module=OWNER)
        await _refused(env, OWNER, old)
        after = await env.api.async_get_module_key(
            OWNER, "pseudonyms", registration=new
        )
        assert after == before  # same installation key: same pseudonyms
    finally:
        await stop_env(env)


async def test_two_routers_share_the_one_registration(disks, tmp_path) -> None:
    env = await start_env(disks, tmp_path, routers=2)
    try:
        mine = env.api.register_event_prefix(f"{OWNER}.", module=OWNER)
        theirs = env.api.register_event_prefix(f"{OTHER}.", module=OTHER)
        installation = await env.api.async_get_installation_key()
        assert len(env.entries) == 2  # one core, one registration for both
        key = await env.api.async_get_module_key(OWNER, "pseudonyms", registration=mine)
        assert key == derive_module_key(installation, OWNER, "pseudonyms")
        await _refused(env, OWNER, theirs)
        await _refused(env, OTHER, mine)
    finally:
        await stop_env(env)
