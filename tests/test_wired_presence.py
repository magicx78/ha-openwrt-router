"""Presence of chosen devices on a network cable.

The rules (wired_presence.py) on plain data, then the trackers in a real Home
Assistant core: real entity registry, state machine and ``EntityPlatform``;
the routers are simulated by coordinators with given data.
"""

from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from types import MappingProxyType, SimpleNamespace
from typing import Any
from unittest.mock import PropertyMock, patch

import pytest
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import EntityPlatform
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from options_kit import flat_schema, flat_texts

from custom_components.openwrt_router import config_flow as cf
from custom_components.openwrt_router import device_tracker, wired_tracker
from custom_components.openwrt_router.const import (
    DIAGNOSTICS_TO_REDACT,
    DOMAIN,
    ERROR_WIRED_PRESENCE_MAC,
    EVENT_NEW_DEVICE,
    OPTION_WIRED_PRESENCE_AWAY_MIN,
    OPTION_WIRED_PRESENCE_DEVICES,
)
from custom_components.openwrt_router.wired_presence import (
    WiredSighting,
    address_book,
    away_after_minutes,
    normalize_mac,
    normalize_selection,
    wired_devices,
)
from tests.switch_hass_kit import _start_hass

NAS = "02:00:5E:00:00:01"
TV = "02:00:5E:00:00:02"
PHONE = "02:00:5E:00:00:03"
AP_MAC = "02:00:5E:00:00:A2"
ROOT = Path(__file__).resolve().parent.parent / "custom_components" / "openwrt_router"


def _data(
    fdb: dict[str, str] | None = None,
    clients: tuple[str, ...] = (),
    leases: dict[str, tuple[str, str]] | None = None,
    arp: dict[str, str] | None = None,
    hostname: str = "gw",
    mac: str = "02:00:5E:00:00:A1",
) -> SimpleNamespace:
    return SimpleNamespace(
        port_fdb_map={m.lower(): p for m, p in (fdb or {}).items()},
        clients=[{"mac": m, "ssid": "Home"} for m in clients],
        dhcp_leases={
            m.lower(): {"hostname": h, "ip": ip}
            for m, (h, ip) in (leases or {}).items()
        },
        arp_table={m.lower(): ip for m, ip in (arp or {}).items()},
        router_info={"hostname": hostname, "mac": mac},
        network_interfaces=[],
        ap_interfaces=[],
        sta_interfaces=[],
        dhcp_pools=[],
        dhcp_static_macs=set(),
    )


# ── Rules ───────────────────────────────────────────────────────────────


def test_wifi_client_behind_an_access_point_is_not_wired():
    routers = [
        ("gw", _data({PHONE: "lan1", NAS: "lan2"})),
        ("ap", _data(clients=(PHONE,))),
    ]
    assert wired_devices(routers) == {NAS: WiredSighting("gw", "lan2")}
    assert wired_devices(routers, {NAS}) == {}


@pytest.mark.parametrize("turned", [False, True])
def test_the_port_closest_to_the_device_wins(turned):
    routers = [
        ("gw", _data({NAS: "lan1", TV: "lan1", PHONE: "lan1"})),
        ("ap", _data({NAS: "lan3", TV: "wan", PHONE: "wan"})),
    ]
    found = wired_devices(routers[::-1] if turned else routers)
    assert found[NAS] == WiredSighting("ap", "lan3")


def test_leases_and_arp_alone_are_no_presence():
    data = _data(leases={NAS: ("nas", "192.0.2.5")}, arp={TV: "192.0.2.6"})
    assert wired_devices([("gw", data)]) == {}
    assert address_book([("gw", data)]) == {
        NAS: ("nas", "192.0.2.5"),
        TV: (None, "192.0.2.6"),
    }


def test_mac_spelling_and_odd_options():
    assert normalize_mac("02-00-5e-00-00-01") == NAS
    assert normalize_mac("ff:ff:ff:ff:ff:ff") is None
    assert normalize_mac("00:00:00:00:00:00") is None
    assert normalize_mac(None) is None
    assert normalize_selection([NAS, NAS.lower(), "nas"]) == ([NAS], ["nas"])
    assert normalize_selection(None) == ([], [])
    for odd in (True, "10", 4, 121, None):
        assert away_after_minutes({OPTION_WIRED_PRESENCE_AWAY_MIN: odd}) == 10
    assert away_after_minutes({OPTION_WIRED_PRESENCE_AWAY_MIN: 30}) == 30


# ── Trackers in a real core ─────────────────────────────────────────────


class _Coordinator(DataUpdateCoordinator):
    """A simulated router: tests hand in the data of each poll."""

    stale_for_presence = False

    def __init__(self, hass: Any, entry: ConfigEntry, data: Any) -> None:
        super().__init__(
            hass, logging.getLogger(__name__), name="sim", config_entry=entry
        )
        self.data = data

    @property
    def router_info(self) -> dict[str, Any]:
        return self.data.router_info

    def get_client_by_mac(self, mac: str) -> dict[str, Any] | None:
        return next((c for c in self.data.clients if c["mac"] == mac), None)


class _Clock:
    now = 10_000.0

    def monotonic(self) -> float:
        return self.now


class _Net:
    def __init__(self, hass: Any, clock: _Clock) -> None:
        self.hass, self.clock = hass, clock
        self.platforms: dict[str, EntityPlatform] = {}
        self.events: list[Any] = []
        hass.bus.async_listen(EVENT_NEW_DEVICE, self.events.append)

    def add(self, entry_id: str, data: Any, options: dict | None = None) -> ConfigEntry:
        entry = ConfigEntry(
            data={"host": f"192.0.2.{len(self.platforms) + 1}", "port": 80},
            discovery_keys=MappingProxyType({}),
            domain=DOMAIN,
            entry_id=entry_id,
            minor_version=1,
            options=options or {},
            source="user",
            subentries_data=None,
            title=entry_id,
            unique_id=entry_id,
            version=1,
        )
        self.hass.config_entries._entries[entry_id] = entry
        entry.runtime_data = SimpleNamespace(
            coordinator=_Coordinator(self.hass, entry, data)
        )
        return entry

    async def load(self, entry: ConfigEntry) -> None:
        entry._async_set_state(self.hass, ConfigEntryState.LOADED, None)
        platform = EntityPlatform(
            hass=self.hass,
            logger=logging.getLogger(__name__),
            domain="device_tracker",
            platform_name=DOMAIN,
            platform=device_tracker,
            scan_interval=timedelta(seconds=30),
            entity_namespace=None,
        )
        assert await platform.async_setup_entry(entry)
        self.platforms[entry.entry_id] = platform
        await self.hass.async_block_till_done()

    async def unload(self, entry: ConfigEntry) -> None:
        await self.platforms.pop(entry.entry_id).async_reset()
        await entry._async_process_on_unload(self.hass)
        entry._async_set_state(self.hass, ConfigEntryState.NOT_LOADED, None)
        await self.hass.async_block_till_done()

    async def poll(
        self, entry: ConfigEntry, data: Any = None, after: float = 60
    ) -> None:
        self.clock.now += after
        coordinator = entry.runtime_data.coordinator
        coordinator.async_set_updated_data(data or coordinator.data)
        await self.hass.async_block_till_done()

    def choose(self, entry: ConfigEntry, *macs: str, minutes: int = 10) -> None:
        self.hass.config_entries.async_update_entry(
            entry,
            options={
                OPTION_WIRED_PRESENCE_DEVICES: list(macs),
                OPTION_WIRED_PRESENCE_AWAY_MIN: minutes,
            },
        )

    def entity_id(self, unique_id: str) -> str | None:
        return er.async_get(self.hass).async_get_entity_id(
            "device_tracker", DOMAIN, unique_id
        )

    def state(self, mac: str) -> str | None:
        entity_id = self.entity_id(f"wired_{mac}")
        state = self.hass.states.get(entity_id) if entity_id else None
        return state.state if state else None

    def unique_ids(self) -> set[str]:
        return {e.unique_id for e in er.async_get(self.hass).entities.values()}


@asynccontextmanager
async def _net(tmp_path: Path):
    hass = await _start_hass(tmp_path)
    clock = _Clock()
    try:
        with (
            patch.object(device_tracker, "time", clock),
            patch.object(wired_tracker, "time", clock),
        ):
            yield _Net(hass, clock)
    finally:
        await hass.async_stop(force=True)


async def test_no_tracker_without_a_choice(tmp_path):
    async with _net(tmp_path) as net:
        gw = net.add("gw", _data({NAS: "lan1", TV: "lan2"}, clients=(PHONE,)))
        await net.load(gw)
        await net.poll(gw)
        assert net.unique_ids() == {PHONE}


async def test_choice_takes_effect_with_the_next_poll_and_back(tmp_path):
    async with _net(tmp_path) as net:
        gw = net.add(
            "gw",
            _data(
                {NAS: "lan1", TV: "lan2"},
                clients=(PHONE,),
                leases={NAS: ("nas", "192.0.2.50")},
            ),
        )
        await net.load(gw)
        phone_before = er.async_get(net.hass).async_get(net.entity_id(PHONE))
        net.choose(gw, NAS)
        await net.poll(gw)
        assert net.unique_ids() == {PHONE, f"wired_{NAS}"}
        assert net.state(NAS) == "home"
        state = net.hass.states.get(net.entity_id(f"wired_{NAS}"))
        assert state.attributes["connection_type"] == "wired"
        assert state.attributes["connected_router"] == "gw"
        assert state.attributes["port"] == "lan1"
        assert state.attributes["ip_address"] == "192.0.2.50"
        assert state.attributes["source_type"] == "router"

        net.choose(gw)
        await net.poll(gw)
        assert net.unique_ids() == {PHONE}
        assert net.entity_id(f"wired_{NAS}") is None
        phone_after = er.async_get(net.hass).async_get(net.entity_id(PHONE))
        assert phone_after == phone_before
        # chosen again: works without a reload
        net.choose(gw, NAS)
        await net.poll(gw)
        assert net.state(NAS) == "home"
        assert net.events == []


async def test_away_only_after_the_chosen_minutes(tmp_path):
    async with _net(tmp_path) as net:
        gw = net.add("gw", _data({NAS: "lan1", TV: "lan2"}))
        net.choose(gw, NAS, minutes=10)
        await net.load(gw)
        gone = _data({TV: "lan2"})
        await net.poll(gw, gone)
        for _minute in range(9):
            await net.poll(gw)
            assert net.state(NAS) == "home"
        await net.poll(gw)
        assert net.state(NAS) == "not_home"
        await net.poll(gw, _data({NAS: "lan1"}))
        assert net.state(NAS) == "home"


async def test_failed_table_read_is_unavailable_not_away(tmp_path):
    async with _net(tmp_path) as net:
        gw = net.add("gw", _data({NAS: "lan1"}))
        net.choose(gw, NAS, minutes=5)
        await net.load(gw)
        await net.poll(gw, _data())
        assert net.state(NAS) == "home"
        await net.poll(gw, after=600)
        assert net.state(NAS) == "unavailable"
        await net.poll(gw, _data({NAS: "lan1"}))
        assert net.state(NAS) == "home"


async def test_no_late_home_after_a_long_router_outage(tmp_path):
    async with _net(tmp_path) as net:
        gw = net.add("gw", _data({NAS: "lan1", TV: "lan2"}))
        net.choose(gw, NAS, minutes=5)
        await net.load(gw)
        await net.poll(gw, _data({TV: "lan2"}), after=7200)
        assert net.state(NAS) == "not_home"


async def test_absent_device_is_away_after_a_restart_and_keeps_its_name(tmp_path):
    async with _net(tmp_path) as net:
        gw = net.add(
            "gw", _data({NAS: "lan1", TV: "lan2"}, leases={NAS: ("nas", "192.0.2.50")})
        )
        net.choose(gw, NAS)
        await net.load(gw)
        await net.unload(gw)
        gw.runtime_data.coordinator.data = _data({TV: "lan2"})
        await net.load(gw)
        assert net.state(NAS) == "not_home"
        state = net.hass.states.get(net.entity_id(f"wired_{NAS}"))
        # newer cores put the device name in front
        assert state.attributes["friendly_name"].endswith("nas")
        assert "port" not in state.attributes
        # Home Assistant sets last_changed anew, the sighting stays known
        assert state.attributes["last_seen"]


async def test_seen_by_another_router_and_on_wifi(tmp_path):
    async with _net(tmp_path) as net:
        gw = net.add("gw", _data({TV: "lan2"}))
        ap = net.add("ap", _data({NAS: "lan3"}, hostname="ap", mac=AP_MAC))
        net.choose(gw, NAS)
        await net.load(ap)
        await net.load(gw)
        assert net.state(NAS) == "home"
        await net.poll(ap, _data(clients=(NAS,), hostname="ap", mac=AP_MAC))
        await net.poll(gw)
        state = net.hass.states.get(net.entity_id(f"wired_{NAS}"))
        assert (state.state, state.attributes["connection_type"]) == (
            "home",
            "wireless",
        )
        # The Wi-Fi tracker of the same MAC lives beside it, as before.
        assert {NAS, f"wired_{NAS}"} <= net.unique_ids()


async def test_chosen_on_two_routers_gives_one_tracker(tmp_path, caplog):
    async with _net(tmp_path) as net:
        gw = net.add("gw", _data({NAS: "lan1"}))
        ap = net.add("ap", _data({NAS: "wan"}, hostname="ap", mac=AP_MAC))
        net.choose(gw, NAS)
        net.choose(ap, NAS)
        await net.load(gw)
        await net.load(ap)
        assert net.unique_ids() == {f"wired_{NAS}"}
        assert "unique ID" not in caplog.text
        net.choose(gw)
        await net.poll(gw)
        assert net.unique_ids() == set()
        await net.poll(ap)
        assert net.state(NAS) == "home"


async def test_wired_tracker_does_not_announce_the_first_wifi_clients(tmp_path):
    """The first Wi-Fi client list of a router stays silent (new device event)."""
    async with _net(tmp_path) as net:
        gw = net.add("gw", _data({NAS: "lan1"}))
        net.choose(gw, NAS)
        await net.load(gw)
        await net.unload(gw)
        gw.runtime_data.coordinator.data = _data({NAS: "lan1"}, clients=(PHONE,))
        net.hass.set_state(type(net.hass.state).running)
        await net.load(gw)
        assert net.events == []


async def test_choices_leave_out_routers_wifi_and_foreign_devices(tmp_path):
    async with _net(tmp_path) as net:
        other = "02:00:5E:00:00:07"
        gw = net.add(
            "gw",
            _data(
                {NAS: "lan1", TV: "lan2", AP_MAC: "lan3", PHONE: "lan3", other: "lan4"},
                leases={NAS: ("nas", "192.0.2.50")},
            ),
        )
        ap = net.add("ap", _data(clients=(PHONE,), hostname="ap", mac=AP_MAC))
        sleeping = "02:00:5E:00:00:08"
        net.choose(gw, sleeping)
        net.choose(ap, other)
        await net.load(gw)
        await net.load(ap)
        choices = wired_tracker.wired_choices(net.hass, "gw")
        assert choices == [
            {"value": NAS, "label": f"nas · 192.0.2.50 · {NAS}"},
            {"value": TV, "label": TV},
            {"value": sleeping, "label": sleeping},
        ]
        # Nameless, but the manufacturer is known.
        pi = "B8:27:EB:00:00:09"
        await net.poll(gw, _data({pi: "lan1"}))
        labels = {
            c["value"]: c["label"] for c in wired_tracker.wired_choices(net.hass, "gw")
        }
        assert labels[pi].startswith("Raspberry Pi")
        # A phone out of Wi-Fi for a moment still has its Wi-Fi tracker.
        await net.poll(ap, _data(hostname="ap", mac=AP_MAC))
        values = {c["value"] for c in wired_tracker.wired_choices(net.hass, "gw")}
        assert PHONE not in values


# ── Options form ────────────────────────────────────────────────────────


async def test_options_form_checks_a_typed_mac_and_saves_nothing_wrong(tmp_path):
    async with _net(tmp_path) as net:
        gw = net.add("gw", _data({NAS: "lan1"}))
        await net.load(gw)
        flow = cf.OpenWrtOptionsFlow()
        flow.hass = net.hass
        with patch.object(
            cf.OpenWrtOptionsFlow, "config_entry", new_callable=PropertyMock
        ) as prop:
            prop.return_value = gw
            bad = await flow.async_step_init(
                {
                    OPTION_WIRED_PRESENCE_DEVICES: [NAS, "printer"],
                    "discovery_auto": False,
                }
            )
            assert bad["type"] == "form"
            assert bad["errors"] == {"base": ERROR_WIRED_PRESENCE_MAC}
            kept = {
                str(key): (key.description or {}).get("suggested_value")
                for key in flat_schema(bad["data_schema"])
            }
            assert kept["discovery_auto"] is False
            assert kept[OPTION_WIRED_PRESENCE_DEVICES] == [NAS, "printer"]
            flow.context = {}
            flow.handler = "gw"
            good = await flow.async_step_init(
                {OPTION_WIRED_PRESENCE_DEVICES: [NAS.lower()]}
            )
        assert good["type"] == "create_entry"
        assert good["data"][OPTION_WIRED_PRESENCE_DEVICES] == [NAS]


def test_texts_and_redaction():
    assert OPTION_WIRED_PRESENCE_DEVICES in DIAGNOSTICS_TO_REDACT
    for name in ("strings.json", "translations/en.json", "translations/de.json"):
        options = json.loads((ROOT / name).read_text(encoding="utf-8"))["options"]
        texts = flat_texts(options["step"]["init"])
        for key in (OPTION_WIRED_PRESENCE_DEVICES, OPTION_WIRED_PRESENCE_AWAY_MIN):
            assert texts["data"][key]
            assert texts["data_description"][key]
        assert options["error"][ERROR_WIRED_PRESENCE_MAC]
