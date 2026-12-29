"""Discovery way 2 (1.56.0, package P3): candidates from known LAN clients.

``discovery_candidates`` picks OpenWrt candidates from the poll data the
routers already have (leases, ARP, LLDP); ``discovery_scout`` hands new ones
once per run to the config flow; the flow's ``integration_discovery`` step
runs the same checks as DHCP/zeroconf. No test here touches the network.

All addresses are documentation/test values, no real devices.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import full_router_kit as kit
from options_kit import flat_schema, flat_texts
import pytest
from homeassistant.config_entries import SOURCE_INTEGRATION_DISCOVERY, ConfigEntryState

from custom_components.openwrt_router import config_flow as cf_module
from custom_components.openwrt_router import discovery_scout as scout_module
from custom_components.openwrt_router.api import (
    UbusProbeResult,
    _parse_ip_addr_output,
    _parse_lldpcli_json,
)
from custom_components.openwrt_router.config_flow import OpenWrtConfigFlow
from custom_components.openwrt_router.const import (
    CONF_DEVICE_KIND,
    CONF_SWITCH_BRIDGE_MAC,
    DEVICE_KIND_SNMP_SWITCH,
    DOMAIN,
    LLDP_KEY_CHASSIS_DESCR,
    LLDP_KEY_CHASSIS_ID,
    LLDP_KEY_CHASSIS_NAME,
    LLDP_KEY_MGMT_IP,
    OPTION_DISCOVERY_AUTO,
    OPTION_DISCOVERY_SUGGEST_OLD,
    PROTOCOL_HTTPS_INSECURE,
)
from custom_components.openwrt_router.discovery_candidates import (
    SIGNAL_HOSTNAME,
    ROUTER_VENDORS,
    SIGNAL_LLDP,
    SIGNAL_VENDOR,
    Candidate,
    find_candidates,
)
from custom_components.openwrt_router.discovery_model import (
    build_known_fleet,
    discovery_enabled,
)
from custom_components.openwrt_router.discovery_scout import (
    DiscoveryScout,
    async_get_discovery_scout,
)

GW_IP = "192.168.60.1"
AP_IP = "192.168.60.2"
NEW_IP = "192.168.60.30"
NEW_MAC = "02:aa:00:00:00:30"
# Made-up devices under a maker's public prefix
AVM_MAC = "e0:28:6d:00:00:30"
CHIP_MAC = "24:0a:c4:00:00:30"  # Espressif: no maker of routers


def _data(**kw: Any) -> SimpleNamespace:
    base: dict[str, Any] = {
        "router_info": {},
        "network_interfaces": [],
        "ap_interfaces": [],
        "sta_interfaces": [],
        "arp_table": {},
        "dhcp_leases": {},
        "lldp_neighbors": [],
    }
    base.update(kw)
    return SimpleNamespace(**base)


def _entry(
    entry_id: str,
    host: str,
    data: Any = None,
    *,
    options: dict[str, Any] | None = None,
    state: ConfigEntryState = ConfigEntryState.LOADED,
) -> SimpleNamespace:
    return SimpleNamespace(
        entry_id=entry_id,
        source="user",
        unique_id=f"{host}_443",
        data={"host": host, "port": 443},
        options=options or {},
        runtime_data=(
            SimpleNamespace(coordinator=SimpleNamespace(data=data))
            if data is not None
            else None
        ),
        discovery_keys={},
        state=state,
    )


def _lldp(ip: str, descr: str, name: str = "x", chassis: str = NEW_MAC) -> dict:
    return {
        LLDP_KEY_CHASSIS_NAME: name,
        LLDP_KEY_CHASSIS_DESCR: descr,
        LLDP_KEY_MGMT_IP: ip,
        LLDP_KEY_CHASSIS_ID: chassis,
    }


# ---------------------------------------------------------------------------
# LLDP parser keeps the chassis description
# ---------------------------------------------------------------------------


class TestLldpDescription:
    RAW = """{"lldp": {"interface": {"lan1": {"chassis": {"lab-ap": {
        "id": {"type": "mac", "value": "02:aa:00:00:00:30"},
        "descr": "OpenWrt 25.12.1 @ lab-ap",
        "mgmt-ip": ["192.168.60.30", "fd00::30"],
        "capability": [{"type": "Bridge", "enabled": true}]}},
        "port": {"id": {"type": "mac", "value": "02:aa:00:00:00:31"},
                 "descr": "lan1"}}}}}"""

    def test_descr_kept(self):
        [neighbor] = _parse_lldpcli_json(self.RAW)
        assert neighbor[LLDP_KEY_CHASSIS_DESCR] == "OpenWrt 25.12.1 @ lab-ap"
        assert neighbor[LLDP_KEY_MGMT_IP] == "192.168.60.30"

    def test_missing_descr_is_empty(self):
        raw = self.RAW.replace('"descr": "OpenWrt 25.12.1 @ lab-ap",', "")
        [neighbor] = _parse_lldpcli_json(raw)
        assert neighbor[LLDP_KEY_CHASSIS_DESCR] == ""


# ---------------------------------------------------------------------------
# candidates (pure)
# ---------------------------------------------------------------------------


class TestCandidates:
    def _fleet(self, *entries: Any):
        return build_known_fleet(list(entries))

    def test_lease_with_openwrt_hostname(self):
        gw = _data(dhcp_leases={NEW_MAC: {"ip": NEW_IP, "hostname": "OpenWrt"}})
        [cand] = find_candidates([gw], self._fleet(_entry("gw", GW_IP, gw)))
        assert cand == Candidate(NEW_IP, NEW_MAC, "OpenWrt", SIGNAL_HOSTNAME)

    def test_lease_without_signal_is_no_candidate(self):
        gw = _data(dhcp_leases={NEW_MAC: {"ip": NEW_IP, "hostname": "laptop"}})
        assert find_candidates([gw], self._fleet()) == []

    def test_arp_only_without_signal_is_no_candidate(self):
        """No scanner: an ARP entry of an unknown maker is never probed."""
        gw = _data(arp_table={NEW_MAC: NEW_IP})
        assert find_candidates([gw], self._fleet()) == []

    def test_lldp_description(self):
        ap = _data(lldp_neighbors=[_lldp(NEW_IP, "OpenWrt 25.12.1 @ lab-ap", "lab-ap")])
        [cand] = find_candidates([ap], self._fleet())
        assert cand.signal == SIGNAL_LLDP
        assert (cand.ip, cand.mac, cand.name) == (NEW_IP, NEW_MAC, "lab-ap")

    def test_lldp_other_vendor_is_no_candidate(self):
        gw = _data(lldp_neighbors=[_lldp(NEW_IP, "AVM FRITZ!Box 7590", "fritz.box")])
        assert find_candidates([gw], self._fleet()) == []

    def test_lldp_non_mac_chassis_uses_arp(self):
        ap = _data(
            lldp_neighbors=[_lldp(NEW_IP, "OpenWrt", chassis="lab-ap")],
            arp_table={NEW_MAC.upper(): NEW_IP},
        )
        [cand] = find_candidates([ap], self._fleet())
        assert cand.mac == NEW_MAC

    def test_own_router_never_candidate(self):
        """A set-up AP seen via LLDP by another router (its host IP)."""
        ap_data = _data(lldp_neighbors=[_lldp(AP_IP, "OpenWrt 25.12.1 @ ap")])
        fleet = self._fleet(_entry("gw", GW_IP, ap_data), _entry("ap", AP_IP))
        assert find_candidates([ap_data], fleet) == []

    def test_own_router_secondary_ip_never_candidate(self):
        ap = _data(network_interfaces=[{"ipv4_addr": "192.168.61.2"}])
        gw = _data(lldp_neighbors=[_lldp("192.168.61.2", "OpenWrt", chassis="x")])
        fleet = self._fleet(_entry("gw", GW_IP, gw), _entry("ap", AP_IP, ap))
        assert find_candidates([gw, ap], fleet) == []

    def test_switch_bridge_mac_never_candidate(self):
        switch = SimpleNamespace(
            entry_id="sw",
            source="user",
            data={
                "host": "192.168.60.10",
                CONF_DEVICE_KIND: DEVICE_KIND_SNMP_SWITCH,
                CONF_SWITCH_BRIDGE_MAC: NEW_MAC,
            },
        )
        gw = _data(dhcp_leases={NEW_MAC: {"ip": NEW_IP, "hostname": "openwrt-x"}})
        assert find_candidates([gw], self._fleet(switch)) == []

    @pytest.mark.parametrize("ip", ["8.8.8.8", "169.254.0.9", "", None])
    def test_unsupported_address(self, ip):
        gw = _data(dhcp_leases={NEW_MAC: {"ip": ip, "hostname": "OpenWrt"}})
        assert find_candidates([gw], self._fleet()) == []

    def test_same_device_from_two_routers_once(self):
        lease = {NEW_MAC: {"ip": NEW_IP, "hostname": "OpenWrt"}}
        gw = _data(dhcp_leases=lease)
        ap = _data(lldp_neighbors=[_lldp(NEW_IP, "OpenWrt 25.12 @ OpenWrt")])
        assert len(find_candidates([gw, ap, gw], self._fleet())) == 1

    async def test_full_router_kit_poll(self):
        """The gateway model's own poll data yields nothing (AK8 in small)."""
        hass = MagicMock()
        api = kit.make_api()
        coordinator = kit.make_coordinator(hass, api)
        _, data = await kit.full_polls(coordinator)
        fleet = self._fleet(_entry("gw", "192.0.2.1", data))
        assert find_candidates([data], fleet) == []
        # one factory-named OpenWrt device appears among its leases
        data.dhcp_leases = {
            **data.dhcp_leases,
            NEW_MAC: {"ip": NEW_IP, "hostname": "OpenWrt"},
        }
        assert [c.ip for c in find_candidates([data], fleet)] == [NEW_IP]


class TestVendorCandidates:
    """A renamed router with a fixed address behind a switch without LLDP."""

    def _find(self, data: Any, *entries: Any) -> list[Candidate]:
        fleet = build_known_fleet([_entry("gw", GW_IP, data), *entries])
        return find_candidates([data], fleet)

    def test_router_maker_in_arp(self):
        gw = _data(arp_table={AVM_MAC.upper(): NEW_IP, CHIP_MAC: "192.168.60.40"})
        assert self._find(gw) == [Candidate(NEW_IP, AVM_MAC, "", SIGNAL_VENDOR)]

    def test_name_from_the_lease(self):
        gw = _data(
            arp_table={AVM_MAC: NEW_IP},
            dhcp_leases={AVM_MAC: {"ip": NEW_IP, "hostname": "shed"}},
        )
        assert self._find(gw)[0].name == "shed"

    def test_sign_of_openwrt_goes_first(self):
        gw = _data(
            arp_table={AVM_MAC: NEW_IP},
            lldp_neighbors=[_lldp(NEW_IP, "OpenWrt", "shed", AVM_MAC)],
        )
        assert [c.signal for c in self._find(gw)] == [SIGNAL_LLDP]

    @pytest.mark.parametrize("ip", ["8.8.8.8", "169.254.0.9", "fd00::30"])
    def test_unsupported_address(self, ip):
        assert self._find(_data(arp_table={AVM_MAC: ip})) == []

    def test_own_offline_router_under_another_address(self):
        """The MAC at its host address gives it away, loaded or not."""
        gw = _data(arp_table={AVM_MAC: "192.168.61.2"})
        ap2 = _data(arp_table={AVM_MAC: AP_IP})
        fleet = build_known_fleet(
            [_entry("gw", GW_IP, gw), _entry("b", "192.168.60.3", ap2),
             _entry("ap", AP_IP)]
        )
        assert find_candidates([gw, ap2], fleet) == []

    def test_ignored(self):
        ignored = SimpleNamespace(source="ignore", unique_id=AVM_MAC, data={})
        assert self._find(_data(arp_table={AVM_MAC: NEW_IP}), ignored) == []

    def test_several_addresses_give_one_next_to_our_routers(self):
        gw = _data(arp_table={AVM_MAC: "10.0.0.5"})
        ap = _data(arp_table={AVM_MAC: NEW_IP})
        fleet = build_known_fleet([_entry("gw", GW_IP, gw)])
        for order in ([gw, ap], [ap, gw]):
            assert [c.ip for c in find_candidates(order, fleet)] == [NEW_IP]

    def test_makers_exist_in_the_list(self):
        """A rebuilt manufacturer list must not silently drop one."""
        from custom_components.openwrt_router import oui

        starts, text = oui._TABLE._starts, oui._TABLE._text
        names = {
            text[a:b].decode() for a, b in zip(starts, starts[1:], strict=False)
        }
        assert names >= ROUTER_VENDORS


# ---------------------------------------------------------------------------
# scout (runtime)
# ---------------------------------------------------------------------------


def _hass(entries: list[Any]) -> MagicMock:
    hass = MagicMock()
    hass.data = {}
    hass.config_entries.async_entries = MagicMock(return_value=entries)
    return hass


class TestScout:
    def _gw(self, **options: Any) -> SimpleNamespace:
        data = _data(dhcp_leases={NEW_MAC: {"ip": NEW_IP, "hostname": "OpenWrt"}})
        return _entry("gw", GW_IP, data, options=options)

    def test_new_candidate_starts_one_flow_at_first(self):
        hass = _hass([self._gw()])
        scout = DiscoveryScout(hass)
        with patch.object(scout_module.discovery_flow, "async_create_flow") as create:
            scout.async_scan()
            scout.async_scan()
        create.assert_called_once()
        args, kwargs = create.call_args
        assert args[1] == DOMAIN
        assert kwargs["context"] == {"source": SOURCE_INTEGRATION_DISCOVERY}
        assert kwargs["data"]["host"] == NEW_IP
        assert kwargs["data"]["mac"] == NEW_MAC
        assert kwargs["discovery_key"].domain == DOMAIN
        assert kwargs["discovery_key"].key == NEW_MAC
        assert scout.reported == {NEW_MAC}

    def test_old_off_no_longer_counts(self):
        hass = _hass([self._gw(**{OPTION_DISCOVERY_SUGGEST_OLD: False})])
        with patch.object(scout_module.discovery_flow, "async_create_flow") as create:
            DiscoveryScout(hass).async_scan()
        create.assert_called_once()

    def test_failed_probe_is_repeated_with_growing_pauses(self):
        """A router that was still starting gets its card later."""
        scout = DiscoveryScout(_hass([self._gw()]))
        calls = []
        with (
            patch.object(scout_module.discovery_flow, "async_create_flow") as create,
            patch.object(scout_module.time, "monotonic") as clock,
        ):
            for now in range(0, 2 * 86400, 60):  # two days of polls
                clock.return_value = now
                before = create.call_count
                scout.async_scan()
                if create.call_count > before:
                    calls.append(now)
        assert calls[:5] == [0, 300, 1200, 4800, 26400]
        assert len(calls) == 11

    def test_maker_alone_is_asked_twice_then_daily(self):
        scout = DiscoveryScout(
            _hass([_entry("gw", GW_IP, _data(arp_table={AVM_MAC: NEW_IP}))])
        )
        calls = []
        with (
            patch.object(scout_module.discovery_flow, "async_create_flow") as create,
            patch.object(scout_module.time, "monotonic") as clock,
        ):
            for now in range(0, 3 * 86400, 60):
                clock.return_value = now
                before = create.call_count
                scout.async_scan()
                if create.call_count > before:
                    calls.append(now)
        assert calls == [0, 900, 87300, 173700]

    def test_maker_alone_a_few_per_poll(self):
        arp = {f"e0:28:6d:00:01:{i:02x}": f"192.168.60.{100 + i}" for i in range(8)}
        scout = DiscoveryScout(_hass([_entry("gw", GW_IP, _data(arp_table=arp))]))
        counts = []
        with patch.object(scout_module.discovery_flow, "async_create_flow") as create:
            for _ in range(4):
                scout.async_scan()
                counts.append(create.call_count)
        assert counts == [3, 6, 8, 8]

    def test_maker_alone_with_changing_address_does_not_start_over(self):
        gw = _entry("gw", GW_IP, _data(arp_table={AVM_MAC: NEW_IP}))
        scout = DiscoveryScout(_hass([gw]))
        with patch.object(scout_module.discovery_flow, "async_create_flow") as create:
            for ip in (NEW_IP, "192.168.60.31") * 4:
                gw.runtime_data.coordinator.data.arp_table = {AVM_MAC: ip}
                scout.async_scan()
        assert create.call_count == 2

    @pytest.mark.parametrize("host", [AP_IP, "ap-shed.lan"])
    @pytest.mark.parametrize("seen_loaded", [True, False])
    def test_own_router_that_is_not_loaded_is_no_stranger(self, host, seen_loaded):
        """ARP keeps one address per MAC: here the one in the other VLAN."""
        gw = _entry("gw", GW_IP, _data(arp_table={AVM_MAC: "10.0.20.2"}))
        ap_data = _data(
            network_interfaces=[{"ipv4_addr": AP_IP}, {"ipv4_addr": "10.0.20.2"}]
        )
        ap = _entry("ap", host, ap_data if seen_loaded else None)
        scout = DiscoveryScout(_hass([gw, ap]))
        scout._started -= scout_module.STARTUP_WAIT + 1
        with patch.object(scout_module.discovery_flow, "async_create_flow") as create:
            scout.async_scan()
            ap.state = ConfigEntryState.SETUP_ERROR
            ap.runtime_data = None
            scout.async_scan()
            # and under an address nobody has seen before
            gw.runtime_data.coordinator.data.arp_table = {AVM_MAC: "10.0.30.2"}
            scout.async_scan()
        create.assert_not_called()

    @pytest.mark.parametrize("how", ["disabled", "no interface data"])
    def test_own_router_known_only_by_name_holds_the_maker_search(self, how):
        gw = _entry("gw", GW_IP, _data(arp_table={AVM_MAC: AP_IP}))
        ap = _entry("ap", "ap-shed.lan", _data())
        if how == "disabled":
            ap.state, ap.runtime_data = ConfigEntryState.NOT_LOADED, None
            ap.disabled_by = "user"
        with patch.object(scout_module.discovery_flow, "async_create_flow") as create:
            DiscoveryScout(_hass([gw, ap]))._scan()
        create.assert_not_called()

    def test_second_address_over_ssh_is_kept(self):
        [row] = _parse_ip_addr_output(
            f"7: br-lan    inet {AP_IP}/24 brd 192.168.60.255 scope global br-lan\n"
            "7: br-lan    inet 10.0.20.2/24 brd 10.0.20.255 scope global br-lan\n"
        )
        assert (row["ipv4_addr"], row["ipv4_further"]) == (AP_IP, ["10.0.20.2"])

    def test_offline_router_that_was_loaded_does_not_stop_the_search(self):
        gw = _entry("gw", GW_IP, _data(arp_table={AVM_MAC: NEW_IP}))
        ap = _entry("ap", AP_IP, _data(network_interfaces=[{"ipv4_addr": AP_IP}]))
        scout = DiscoveryScout(_hass([gw, ap]))
        scout._started -= scout_module.STARTUP_WAIT + 1
        with patch.object(scout_module.discovery_flow, "async_create_flow") as create:
            scout.async_scan()
            ap.state, ap.runtime_data = ConfigEntryState.SETUP_RETRY, None
            gw.runtime_data.coordinator.data.arp_table = {AVM_MAC: "192.168.60.31"}
            scout.async_scan()
        assert create.call_count == 2

    async def test_second_address_of_an_interface_is_own(self):
        api = kit.make_api()
        reply = {"interface": [{"interface": "lan", "up": True, "ipv4-address": [
            {"address": AP_IP, "mask": 24}, {"address": "10.0.20.2", "mask": 24}]}]}
        with patch.object(api, "_call", AsyncMock(return_value=reply)):
            rows = await api._get_network_interfaces_raw()
        gw = _data(arp_table={AVM_MAC: "10.0.20.2"})
        fleet = build_known_fleet(
            [_entry("gw", GW_IP, gw),
             _entry("ap", AP_IP, _data(network_interfaces=rows))]
        )
        assert find_candidates([gw], fleet) == []

    def test_new_address_is_tried_at_once(self):
        gw = self._gw()
        scout = DiscoveryScout(_hass([gw]))
        with patch.object(scout_module.discovery_flow, "async_create_flow") as create:
            scout.async_scan()
            leases = gw.runtime_data.coordinator.data.dhcp_leases
            leases[NEW_MAC] = {"ip": "192.168.60.31", "hostname": "OpenWrt"}
            scout.async_scan()
        assert create.call_count == 2

    @pytest.mark.parametrize("ignored_as", [NEW_MAC, "02:aa:00:00:00:77"])
    def test_ignored_device_is_never_reported(self, ignored_as):
        gw = self._gw()
        gw.runtime_data.coordinator.data.arp_table = {"02:AA:00:00:00:77": NEW_IP}
        ignored = SimpleNamespace(source="ignore", unique_id=ignored_as, data={})
        scout = DiscoveryScout(_hass([gw, ignored]))
        with patch.object(scout_module.discovery_flow, "async_create_flow") as create:
            scout._scan()  # not the wrapper: it would hide an error
        create.assert_not_called()

    def test_waits_for_routers_that_are_still_loading(self):
        """An own router seen under another address is no stranger."""
        gw = self._gw()
        gw.runtime_data.coordinator.data.lldp_neighbors = [
            _lldp("192.168.61.2", "OpenWrt 25.12", "lab-ap", "02:aa:00:00:00:02")
        ]
        ap = _entry("ap", AP_IP, state=ConfigEntryState.SETUP_RETRY)
        ap.title = "lab-ap"
        hass = _hass([gw, ap])
        with (
            patch.object(scout_module.discovery_flow, "async_create_flow") as create,
            patch.object(scout_module.time, "monotonic", return_value=0) as clock,
        ):
            scout = DiscoveryScout(hass)
            scout.async_scan()
            create.assert_not_called()
            clock.return_value = scout_module.STARTUP_WAIT
            scout.async_scan()
        # the offline access point stays hidden, the new router is offered
        assert [c.kwargs["data"]["host"] for c in create.call_args_list] == [NEW_IP]

    @pytest.mark.parametrize("how", ["disabled", "switch"])
    def test_does_not_wait_for_disabled_entries_and_switches(self, how):
        other = _entry("x", AP_IP, state=ConfigEntryState.NOT_LOADED)
        if how == "disabled":
            other.disabled_by = "user"
        else:
            other.data[CONF_DEVICE_KIND] = DEVICE_KIND_SNMP_SWITCH
        scout = DiscoveryScout(_hass([self._gw(), other]))
        with patch.object(scout_module.discovery_flow, "async_create_flow") as create:
            scout.async_scan()
        create.assert_called_once()

    def test_switch_off_in_one_entry_stops_all(self):
        hass = _hass([self._gw(), _entry("b", AP_IP, _data(), options={
            OPTION_DISCOVERY_AUTO: False})])
        scout = DiscoveryScout(hass)
        with patch.object(scout_module.discovery_flow, "async_create_flow") as create:
            scout.async_scan()
        create.assert_not_called()

    def test_not_loaded_router_is_no_source(self):
        gw = self._gw()
        gw.state = ConfigEntryState.SETUP_RETRY
        scout = DiscoveryScout(_hass([gw]))
        with patch.object(scout_module.discovery_flow, "async_create_flow") as create:
            scout.async_scan()
        create.assert_not_called()

    def test_scan_never_raises(self):
        hass = MagicMock()
        hass.config_entries.async_entries = MagicMock(side_effect=RuntimeError)
        DiscoveryScout(hass).async_scan()

    def test_one_scout_per_run(self):
        hass = _hass([])
        assert async_get_discovery_scout(hass) is async_get_discovery_scout(hass)

    @pytest.mark.parametrize(
        ("options", "expected"),
        [
            ({}, True),
            ({OPTION_DISCOVERY_SUGGEST_OLD: False}, True),
            ({OPTION_DISCOVERY_AUTO: True}, True),
            ({OPTION_DISCOVERY_AUTO: False}, False),
        ],
    )
    def test_enabled_unless_switched_off(self, options, expected):
        entries = [_entry("a", GW_IP), _entry("b", AP_IP, options=options)]
        assert discovery_enabled(entries) is expected
        assert discovery_enabled([]) is True  # the very first router


# ---------------------------------------------------------------------------
# config flow step integration_discovery
# ---------------------------------------------------------------------------


def _flow(entries: list[Any]) -> OpenWrtConfigFlow:
    flow = OpenWrtConfigFlow()
    flow.hass = _hass(entries)
    flow.handler = DOMAIN
    flow.flow_id = "f"
    flow.context = {"source": SOURCE_INTEGRATION_DISCOVERY}
    flow.hass.config_entries.async_entry_for_domain_unique_id = MagicMock(
        return_value=None
    )
    flow.hass.config_entries.flow.async_progress_by_handler = MagicMock(
        return_value=[]
    )
    return flow


class TestIntegrationDiscoveryStep:
    async def _run(self, flow, info, probe):
        with (
            patch.object(cf_module, "async_probe_ubus", probe),
            patch.object(cf_module, "async_get_clientsession", MagicMock()),
        ):
            return await flow.async_step_integration_discovery(info)

    async def test_candidate_shows_card(self):
        flow = _flow([])
        probe = AsyncMock(return_value=UbusProbeResult(PROTOCOL_HTTPS_INSECURE, 443))
        result = await self._run(
            flow,
            {"host": NEW_IP, "mac": NEW_MAC, "name": "lab-ap", "signal": "lldp"},
            probe,
        )
        assert result["step_id"] == "discovery_confirm"
        assert flow.context["unique_id"] == NEW_MAC
        assert flow.context["title_placeholders"] == {"name": "lab-ap", "host": NEW_IP}

    async def test_candidate_set_up_meanwhile_aborts(self):
        flow = _flow([_entry("ap", NEW_IP)])
        probe = AsyncMock()
        result = await self._run(flow, {"host": NEW_IP, "mac": None}, probe)
        assert result["reason"] == "already_configured"
        probe.assert_not_awaited()

    async def test_not_openwrt_aborts(self):
        flow = _flow([])
        result = await self._run(
            flow, {"host": NEW_IP, "mac": NEW_MAC}, AsyncMock(return_value=None)
        )
        assert result["reason"] == "not_openwrt_router"

    async def test_bad_payload_aborts(self):
        flow = _flow([])
        result = await self._run(flow, {"name": "x"}, AsyncMock())
        assert result["reason"] == "discovery_address_not_supported"


# ---------------------------------------------------------------------------
# options and strings
# ---------------------------------------------------------------------------


class TestOption:
    @pytest.mark.parametrize(
        "path", ["strings.json", "translations/en.json", "translations/de.json"]
    )
    def test_option_has_text(self, path):
        import json
        from pathlib import Path

        base = Path(cf_module.__file__).parent
        options = json.loads((base / path).read_text(encoding="utf-8"))["options"]
        init = flat_texts(options["step"]["init"])
        assert OPTION_DISCOVERY_AUTO in init["data"]
        assert OPTION_DISCOVERY_AUTO in init["data_description"]


class TestOptionDefault:
    @pytest.mark.parametrize(
        ("options", "expected"),
        [
            ({}, True),
            ({OPTION_DISCOVERY_SUGGEST_OLD: False}, True),
            ({OPTION_DISCOVERY_AUTO: False}, False),
        ],
    )
    async def test_form_shows_the_fleet_state(self, options, expected):
        from unittest.mock import PropertyMock

        from custom_components.openwrt_router.config_flow import OpenWrtOptionsFlow

        flow = OpenWrtOptionsFlow()
        mine = _entry("gw", GW_IP)
        flow.hass = _hass([mine, _entry("ap", AP_IP, options=options)])
        with patch.object(
            OpenWrtOptionsFlow, "config_entry", new_callable=PropertyMock
        ) as mock_entry:
            mock_entry.return_value = mine
            result = await flow.async_step_init(user_input=None)
        fields = {str(k): k for k in flat_schema(result["data_schema"])}
        assert OPTION_DISCOVERY_SUGGEST_OLD not in fields
        assert fields[OPTION_DISCOVERY_AUTO].default() is expected

    @pytest.mark.parametrize("on", [True, False])
    async def test_saving_reaches_every_router(self, on):
        from unittest.mock import PropertyMock

        from custom_components.openwrt_router.config_flow import OpenWrtOptionsFlow

        mine = _entry("gw", GW_IP, options={OPTION_DISCOVERY_SUGGEST_OLD: False})
        other = _entry("ap", AP_IP, options={OPTION_DISCOVERY_AUTO: not on, "x": 1})
        ignored = SimpleNamespace(entry_id="i", source="ignore", options={}, data={})
        flow = OpenWrtOptionsFlow()
        flow.hass = _hass([mine, other, ignored])
        update = flow.hass.config_entries.async_update_entry = MagicMock()
        with (
            patch.object(
                OpenWrtOptionsFlow,
                "config_entry",
                new_callable=PropertyMock,
                return_value=mine,
            ),
            patch.object(cf_module, "async_update_topology_panel_access", AsyncMock()),
        ):
            result = await flow.async_step_init({OPTION_DISCOVERY_AUTO: on})
        update.assert_called_once_with(
            other, options={OPTION_DISCOVERY_AUTO: on, "x": 1}
        )
        assert result["data"][OPTION_DISCOVERY_AUTO] is on
        assert OPTION_DISCOVERY_SUGGEST_OLD not in result["data"]
