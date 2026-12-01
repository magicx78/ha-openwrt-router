"""A real Home Assistant core with one managed-switch entry (package 4).

``switch_hass(tmp_path)`` starts the simulated switch of
``tests/snmp_switch_kit.py`` on 127.0.0.1, a real ``HomeAssistant`` (state
machine, entity, device and issue registries, translations of this
integration through the real loader) and a real ``ConfigEntry`` with
``device_kind: snmp_switch``. Setup goes through the integration's outermost
``async_setup_entry`` (``__init__.py`` -> ``switch_setup``); the forwarded
platforms run in real ``EntityPlatform`` objects, so availability, unknown
states, registry defaults and translated names are what Home Assistant
itself makes of the entities.

Not real: the component setup of ``openwrt_router`` (its manifest pulls in
``frontend``/``http``), so ``async_forward_entry_setups`` and
``async_unload_platforms`` are replaced by a direct ``EntityPlatform`` per
platform. The coordinator gets a fake monotonic clock (``SwitchHass.clock``)
so rates can be proven without waiting.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from types import MappingProxyType
from typing import Any
from unittest.mock import patch

from homeassistant import loader
from homeassistant.config_entries import ConfigEntries, ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import (
    area_registry as ar,
)
from homeassistant.helpers import (
    device_registry as dr,
)
from homeassistant.helpers import (
    entity_registry as er,
)
from homeassistant.helpers import (
    floor_registry as fr,
)
from homeassistant.helpers import (
    issue_registry as ir,
)
from homeassistant.helpers import (
    label_registry as lr,
)
from homeassistant.helpers.entity_platform import EntityPlatform
from pysnmp.proto.api import v2c

import custom_components.openwrt_router as integration
from custom_components.openwrt_router import switch_coordinator as sc
from custom_components.openwrt_router import switch_setup
from custom_components.openwrt_router.const import DOMAIN
from tests.snmp_switch_kit import (
    IF_ENTRY,
    IFX_ENTRY,
    KIT_COMMUNITY,
    SYS,
    SimulatedSwitch,
)

_LOGGER = logging.getLogger(__name__)

ENTRY_ID = "01SWITCHENTRY0000000000000"
TITLE = "TL-SG3424"
UPTIME_TICKS = 123456789  # the kit's sysUpTime


class FakeClock:
    """Monotonic clock the coordinator reads; tests move it."""

    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


@dataclass
class SwitchHass:
    """Everything a test needs; see the module docstring."""

    hass: HomeAssistant
    entry: ConfigEntry
    kit: SimulatedSwitch
    clock: FakeClock
    platforms: dict[str, EntityPlatform] = field(default_factory=dict)
    uptime: int = UPTIME_TICKS

    @property
    def coordinator(self) -> sc.SwitchCoordinator:
        return self.entry.runtime_data.switch_coordinator

    @property
    def entities(self) -> er.EntityRegistry:
        return er.async_get(self.hass)

    def entity_id(self, unique_id: str, domain: str | None = None) -> str | None:
        """Entity id of one unique_id (searched in both platforms)."""
        domains = (domain,) if domain else ("sensor", "binary_sensor")
        for dom in domains:
            entity_id = self.entities.async_get_entity_id(dom, DOMAIN, unique_id)
            if entity_id:
                return entity_id
        return None

    def state(self, unique_id: str) -> State | None:
        entity_id = self.entity_id(unique_id)
        return self.hass.states.get(entity_id) if entity_id else None

    def port_uid(self, if_index: int, metric: str) -> str:
        return f"{self.entry.entry_id}_swport_{if_index}_{metric}"

    def device_uid(self, metric: str) -> str:
        return f"{self.entry.entry_id}_switch_{metric}"

    def advance(self, seconds: float) -> None:
        """Move the clock and the switch's sysUpTime by the same time."""
        self.clock.t += seconds
        self.uptime += round(seconds * 100)
        self.kit.put(f"{SYS}.3.0", v2c.TimeTicks(self.uptime))

    def add_octets(self, if_index: int, rx: int, tx: int) -> None:
        """Advance one port's 64-bit (and 32-bit) octet counters."""
        for col64, col32, delta in ((6, 10, rx), (10, 16, tx)):
            key64 = f"{IFX_ENTRY}.{col64}.{if_index}"
            key32 = f"{IF_ENTRY}.{col32}.{if_index}"
            for key, mod, kind in (
                (key64, 2**64, v2c.Counter64),
                (key32, 2**32, v2c.Counter32),
            ):
                old = self.kit.table.get(tuple(int(p) for p in key.split(".")))
                if old is not None:
                    self.kit.put(key, kind((int(old) + delta) % mod))

    async def refresh(self) -> None:
        """One coordinator refresh, as the timer would run it."""
        await self.coordinator.async_refresh()
        await self.hass.async_block_till_done()

    async def enable_all(self) -> None:
        """Enable every disabled entity and add it (like the user would)."""
        for reg in list(self.entities.entities.values()):
            if reg.config_entry_id == self.entry.entry_id and reg.disabled_by:
                self.entities.async_update_entity(reg.entity_id, disabled_by=None)
        # Home Assistant reloads the entry for that; do the same.
        await self.unload()
        await self.setup()

    async def setup(self) -> None:
        self.entry._async_set_state(self.hass, ConfigEntryState.SETUP_IN_PROGRESS, None)
        assert await integration.async_setup_entry(self.hass, self.entry) is True
        self.entry._async_set_state(self.hass, ConfigEntryState.LOADED, None)
        await self.hass.async_block_till_done()

    async def unload(self) -> None:
        assert await integration.async_unload_entry(self.hass, self.entry) is True
        await self.entry._async_process_on_unload(self.hass)
        self.entry._async_set_state(self.hass, ConfigEntryState.NOT_LOADED, None)
        await self.hass.async_block_till_done()


def switch_entry(
    host: str, port: int, *, options: dict[str, Any] | None = None
) -> ConfigEntry:
    return ConfigEntry(
        data={
            "device_kind": "snmp_switch",
            "host": host,
            "port": port,
            "community": KIT_COMMUNITY,
            "snmp_version": "2c",
        },
        discovery_keys=MappingProxyType({}),
        domain=DOMAIN,
        entry_id=ENTRY_ID,
        minor_version=2,
        options=options or {},
        source="user",
        subentries_data=None,
        title=TITLE,
        unique_id=f"snmp_{host}_{port}",
        version=2,
    )


async def _start_hass(config_dir: Path) -> HomeAssistant:
    hass = HomeAssistant(str(config_dir))
    hass.config.language = "en"
    hass.config.skip_pip = True
    loader.async_setup(hass)
    # Like bootstrap.async_load_base_functionality on 2026.2 and 2026.11:
    # Core 2026.11+ creates the device registry in its own step first, and
    # its registries wait for the config entries while loading, so the
    # registries and the config entries load side by side.
    setup_device_registry = getattr(dr, "async_setup", None)
    if setup_device_registry is not None:
        setup_device_registry(hass)
    hass.config_entries = ConfigEntries(hass, {})
    await asyncio.gather(
        *(module.async_load(hass) for module in (ar, fr, lr, dr, er, ir)),
        hass.config_entries.async_initialize(),
    )
    return hass


@asynccontextmanager
async def switch_hass(
    config_dir: Path,
    variant: str = "tl_sg3424_measured",
    *,
    options: dict[str, Any] | None = None,
    language: str = "en",
    setup: bool = True,
    **kit_kwargs: Any,
) -> AsyncIterator[SwitchHass]:
    """Real core + simulated switch + loaded switch entry (see module doc)."""
    kit = SimulatedSwitch(variant=variant, **kit_kwargs)
    await kit.start()
    hass = await _start_hass(config_dir)
    hass.config.language = language
    clock = FakeClock()
    entry = switch_entry(kit.host, kit.port, options=options)
    hass.config_entries._entries[entry.entry_id] = entry
    harness = SwitchHass(hass=hass, entry=entry, kit=kit, clock=clock)

    def make_coordinator(h: Any, e: Any) -> sc.SwitchCoordinator:
        return sc.SwitchCoordinator(
            h, e, timeout=0.3, retries=0, monotonic=clock, private_pause=0.0
        )

    async def forward(target: ConfigEntry, platforms: list[Any]) -> None:
        for platform in platforms:
            module = __import__(
                f"custom_components.openwrt_router.{platform.value}", fromlist=["x"]
            )
            ep = EntityPlatform(
                hass=hass,
                logger=_LOGGER,
                domain=platform.value,
                platform_name=DOMAIN,
                platform=module,
                scan_interval=timedelta(seconds=30),
                entity_namespace=None,
            )
            assert await ep.async_setup_entry(target)
            harness.platforms[platform.value] = ep

    async def unload_platforms(target: ConfigEntry, platforms: list[Any]) -> bool:
        for platform in platforms:
            ep = harness.platforms.pop(platform.value, None)
            if ep is not None:
                await ep.async_reset()
        return True

    try:
        with (
            patch.object(switch_setup, "SwitchCoordinator", make_coordinator),
            patch.object(hass.config_entries, "async_forward_entry_setups", forward),
            patch.object(
                hass.config_entries, "async_unload_platforms", unload_platforms
            ),
        ):
            if setup:
                await harness.setup()
            try:
                yield harness
            finally:
                if entry.state is ConfigEntryState.LOADED:
                    await harness.unload()
    finally:
        await hass.async_stop(force=True)
        await kit.stop()
