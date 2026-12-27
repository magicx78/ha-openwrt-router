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
from custom_components.openwrt_router.api import UbusProbeResult, _parse_lldpcli_json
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
    OPTION_DISCOVERY_SUGGEST,
    PROTOCOL_HTTPS_INSECURE,
)
from custom_components.openwrt_router.discovery_candidates import (
    SIGNAL_HOSTNAME,
    SIGNAL_LLDP,
    Candidate,
    find_candidates,
)
from custom_components.openwrt_router.discovery_model import build_known_fleet
from custom_components.openwrt_router.discovery_scout import (
    DiscoveryScout,
    async_get_discovery_scout,
    suggest_enabled,
)

GW_IP = "192.168.60.1"
AP_IP = "192.168.60.2"
NEW_IP = "192.168.60.30"
NEW_MAC = "02:aa:00:00:00:30"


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
        """Weg 2 is no scanner: a bare ARP entry is never probed."""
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

    def test_new_candidate_starts_one_flow_once_per_run(self):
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

    def test_option_off_router_is_no_source(self):
        hass = _hass([self._gw(**{OPTION_DISCOVERY_SUGGEST: False})])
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
        [({}, True), ({OPTION_DISCOVERY_SUGGEST: True}, True),
         ({OPTION_DISCOVERY_SUGGEST: False}, False)],
    )
    def test_suggest_default_on(self, options, expected):
        assert suggest_enabled(SimpleNamespace(options=options)) is expected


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
        assert OPTION_DISCOVERY_SUGGEST in init["data"]
        assert OPTION_DISCOVERY_SUGGEST in init["data_description"]


class TestOptionDefault:
    @pytest.mark.parametrize(
        ("options", "expected"),
        [({}, True), ({OPTION_DISCOVERY_SUGGEST: False}, False)],
    )
    async def test_init_form_default(self, options, expected):
        from unittest.mock import PropertyMock

        from custom_components.openwrt_router.config_flow import OpenWrtOptionsFlow

        flow = OpenWrtOptionsFlow()
        flow.hass = MagicMock()
        entry = MagicMock()
        entry.options = options
        with patch.object(
            OpenWrtOptionsFlow, "config_entry", new_callable=PropertyMock
        ) as mock_entry:
            mock_entry.return_value = entry
            result = await flow.async_step_init(user_input=None)
        [key] = [
            k for k in flat_schema(result["data_schema"]) if str(k) == OPTION_DISCOVERY_SUGGEST
        ]
        assert key.default() is expected
