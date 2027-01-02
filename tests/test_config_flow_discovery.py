"""Discovery in the config flow (1.56.0, docs/plans/2026-12-01-discovery.md).

Home Assistant's DHCP and zeroconf matchers start a flow; the flow decides
from data HA already holds whether the device is known, probes ubus without
credentials and only then shows a card. The entry keeps the unique_id
``<host>_<port>`` (variant A); the flow runs under the MAC.

All addresses below are documentation/test values, no real devices.
"""

from __future__ import annotations

import ipaddress
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from custom_components.openwrt_router import config_flow as cf_module
from custom_components.openwrt_router.api import (
    OpenWrtAuthError,
    OpenWrtTimeoutError,
    UbusProbeResult,
)
from custom_components.openwrt_router.config_flow import OpenWrtConfigFlow
from custom_components.openwrt_router.const import (
    CONF_DEVICE_KIND,
    CONF_SWITCH_BRIDGE_MAC,
    DEVICE_KIND_SNMP_SWITCH,
    DOMAIN,
    ERROR_INVALID_AUTH,
    PROTOCOL_HTTP,
    PROTOCOL_HTTPS,
    PROTOCOL_HTTPS_INSECURE,
)

@pytest.fixture(autouse=True)
def _router_has_a_password(monkeypatch):
    """These tests fake the login; the password probe would dial out."""
    from unittest.mock import AsyncMock as _AsyncMock

    from custom_components.openwrt_router import config_flow as _cf

    monkeypatch.setattr(
        _cf.OpenWrtConfigFlow,
        "_async_password_missing",
        _AsyncMock(return_value=False),
    )


_MANIFEST = (
    Path(__file__).parent.parent
    / "custom_components"
    / "openwrt_router"
    / "manifest.json"
)

NEW_IP = "192.168.50.20"
NEW_MAC_RAW = "02aabbccdd01"  # HA's DHCP discovery sends no separators
NEW_MAC = "02:aa:bb:cc:dd:01"
HTTPS_PROBE = UbusProbeResult(PROTOCOL_HTTPS_INSECURE, 443)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _router_entry(
    entry_id: str,
    host: str,
    port: int = 443,
    *,
    data: Any = None,
    state: ConfigEntryState = ConfigEntryState.LOADED,
) -> SimpleNamespace:
    """A router entry; ``data`` is the coordinator data (None = not loaded)."""
    runtime = (
        SimpleNamespace(coordinator=SimpleNamespace(data=data))
        if data is not None
        else None
    )
    return SimpleNamespace(
        entry_id=entry_id,
        source="user",
        unique_id=f"{host}_{port}",
        data={"host": host, "port": port},
        runtime_data=runtime,
        discovery_keys={},
        state=state,
    )


def _switch_entry(entry_id: str, host: str, bridge_mac: str) -> SimpleNamespace:
    return SimpleNamespace(
        entry_id=entry_id,
        source="user",
        unique_id=f"snmp_{host}_161",
        data={
            "host": host,
            "port": 161,
            CONF_DEVICE_KIND: DEVICE_KIND_SNMP_SWITCH,
            CONF_SWITCH_BRIDGE_MAC: bridge_mac,
        },
        runtime_data=None,
        discovery_keys={},
        state=ConfigEntryState.LOADED,
    )


def _poll_data(**kw: Any) -> SimpleNamespace:
    base = {
        "router_info": {},
        "network_interfaces": [],
        "ap_interfaces": [],
        "sta_interfaces": [],
        "arp_table": {},
    }
    base.update(kw)
    return SimpleNamespace(**base)


def _flow(
    entries: list[Any] | None = None,
    *,
    source: str = "dhcp",
    in_progress: list[dict[str, Any]] | None = None,
) -> OpenWrtConfigFlow:
    """A flow on a mock hass whose entry lookups follow ``entries``."""
    entries = [] if entries is None else entries
    flow = OpenWrtConfigFlow()
    flow.hass = MagicMock()
    flow.handler = DOMAIN
    flow.flow_id = "this-flow"
    flow.context = {"source": source}
    ce = flow.hass.config_entries
    ce.async_entries = MagicMock(return_value=entries)
    ce.async_get_entry = MagicMock(
        side_effect=lambda eid: next((e for e in entries if e.entry_id == eid), None)
    )
    ce.async_entry_for_domain_unique_id = MagicMock(
        side_effect=lambda handler, uid: next(
            (e for e in entries if e.unique_id == uid), None
        )
    )
    ce.flow.async_progress_by_handler = MagicMock(
        side_effect=lambda handler, include_uninitialized=False, match_context=None: [
            f
            for f in (in_progress or [])
            if not match_context
            or all(f["context"].get(k) == v for k, v in match_context.items())
        ]
    )
    return flow


def _dhcp(
    ip: str = NEW_IP, mac: str = NEW_MAC_RAW, host: str = "openwrt"
) -> DhcpServiceInfo:
    return DhcpServiceInfo(ip=ip, hostname=host, macaddress=mac)


def _zeroconf(ip: str, hostname: str = "openwrt-lab.local.") -> ZeroconfServiceInfo:
    addr = ipaddress.ip_address(ip)
    return ZeroconfServiceInfo(
        ip_address=addr,
        ip_addresses=[addr],
        port=22,
        hostname=hostname,
        type="_ssh._tcp.local.",
        name=f"{hostname.split('.')[0]}._ssh._tcp.local.",
        properties={"daemon": "dropbear"},
    )


def _probe(result: Any = HTTPS_PROBE, exc: Exception | None = None) -> AsyncMock:
    return AsyncMock(side_effect=exc) if exc else AsyncMock(return_value=result)


async def _run(flow: OpenWrtConfigFlow, step: str, info: Any, probe: AsyncMock):
    with (
        patch.object(cf_module, "async_probe_ubus", probe),
        patch.object(cf_module, "async_get_clientsession", MagicMock()),
    ):
        return await getattr(flow, step)(info)


# ---------------------------------------------------------------------------
# manifest
# ---------------------------------------------------------------------------


class TestManifestMatchers:
    """Exactly the agreed matchers: no OUI, no SSDP, nothing broader (F3 a)."""

    def test_dhcp_and_zeroconf_only(self):
        manifest = json.loads(_MANIFEST.read_text(encoding="utf-8"))
        assert manifest["dhcp"] == [{"hostname": "openwrt*"}]
        assert manifest["zeroconf"] == [
            {"type": "_ssh._tcp.local.", "properties": {"daemon": "dropbear"}}
        ]
        assert "ssdp" not in manifest
        assert all("macaddress" not in m for m in manifest["dhcp"])
        assert all("registered_devices" not in m for m in manifest["dhcp"])

    def test_dhcp_hostname_lower_case(self):
        """hassfest demands lower-case hostname matchers."""
        manifest = json.loads(_MANIFEST.read_text(encoding="utf-8"))
        for matcher in manifest["dhcp"]:
            assert matcher["hostname"] == matcher["hostname"].lower()


# ---------------------------------------------------------------------------
# DHCP discovery
# ---------------------------------------------------------------------------


class TestDhcpDiscovery:
    async def test_new_device_shows_confirm_card(self):
        flow = _flow()
        probe = _probe()
        result = await _run(flow, "async_step_dhcp", _dhcp(), probe)
        assert result["type"] == "form"
        assert result["step_id"] == "discovery_confirm"
        assert flow.context["unique_id"] == NEW_MAC
        assert flow.context["title_placeholders"] == {
            "name": "openwrt",
            "host": NEW_IP,
        }
        probe.assert_awaited_once()
        assert probe.await_args.args[1] == NEW_IP
        # no host field: discovery fixed the address; the connection comes
        # before the password
        fields = [str(k) for k in result["data_schema"].schema]
        assert fields == ["connection", "username", "password"]

    @pytest.mark.parametrize("port", [80, 443])
    async def test_host_of_router_entry_aborts(self, port):
        flow = _flow([_router_entry("r1", NEW_IP, port)])
        probe = _probe()
        result = await _run(flow, "async_step_dhcp", _dhcp(), probe)
        assert result["reason"] == "already_configured"
        probe.assert_not_awaited()

    async def test_host_of_switch_entry_aborts(self):
        flow = _flow([_switch_entry("s1", NEW_IP, "02:00:00:00:00:99")])
        probe = _probe()
        result = await _run(flow, "async_step_dhcp", _dhcp(), probe)
        assert result["type"] == "abort"
        assert result["reason"] == "already_configured"
        probe.assert_not_awaited()

    async def test_switch_bridge_mac_aborts(self):
        flow = _flow([_switch_entry("s1", "192.168.50.2", NEW_MAC)])
        probe = _probe()
        result = await _run(flow, "async_step_dhcp", _dhcp(), probe)
        assert result["reason"] == "already_configured"
        probe.assert_not_awaited()

    async def test_interface_ip_of_loaded_router_aborts(self):
        data = _poll_data(network_interfaces=[{"ipv4_addr": NEW_IP}])
        flow = _flow([_router_entry("r1", "192.168.50.1", data=data)])
        probe = _probe()
        result = await _run(flow, "async_step_dhcp", _dhcp(), probe)
        assert result["reason"] == "already_configured"
        probe.assert_not_awaited()

    @pytest.mark.parametrize(
        "poll",
        [
            {"router_info": {"mac": NEW_MAC.upper()}},
            {"ap_interfaces": [{"bssid": NEW_MAC}]},
            {"sta_interfaces": [{"mac": NEW_MAC}]},
        ],
        ids=["board", "bssid", "sta"],
    )
    async def test_own_mac_of_loaded_router_aborts(self, poll):
        flow = _flow([_router_entry("r1", "192.168.50.1", data=_poll_data(**poll))])
        probe = _probe()
        result = await _run(flow, "async_step_dhcp", _dhcp(), probe)
        assert result["reason"] == "already_configured"
        probe.assert_not_awaited()

    async def test_peer_bssid_of_sta_is_not_own(self):
        """The BSSID a STA is associated to belongs to the discovered peer."""
        data = _poll_data(sta_interfaces=[{"mac": "02:00:00:00:00:10", "bssid": NEW_MAC}])
        flow = _flow([_router_entry("r1", "192.168.50.1", data=data)])
        result = await _run(flow, "async_step_dhcp", _dhcp(), _probe())
        assert result["step_id"] == "discovery_confirm"

    async def test_setup_retry_entry_is_reloaded(self):
        entry = _router_entry("r1", NEW_IP, state=ConfigEntryState.SETUP_RETRY)
        flow = _flow([entry])
        result = await _run(flow, "async_step_dhcp", _dhcp(), _probe())
        assert result["reason"] == "already_configured"
        flow.hass.config_entries.async_schedule_reload.assert_called_once_with("r1")

    async def test_loaded_entry_is_not_reloaded(self):
        data = _poll_data(network_interfaces=[{"ipv4_addr": NEW_IP}])
        flow = _flow([_router_entry("r1", "192.168.50.1", data=data)])
        await _run(flow, "async_step_dhcp", _dhcp(), _probe())
        flow.hass.config_entries.async_schedule_reload.assert_not_called()

    async def test_ignored_mac_aborts(self):
        ignored = SimpleNamespace(
            entry_id="ign",
            source="ignore",
            unique_id=NEW_MAC,
            data={},
            runtime_data=None,
            discovery_keys={},
            state=ConfigEntryState.NOT_LOADED,
        )
        flow = _flow([ignored])
        probe = _probe()
        result = await _run(flow, "async_step_dhcp", _dhcp(), probe)
        assert result["reason"] == "already_configured"
        probe.assert_not_awaited()

    async def test_second_flow_same_mac_already_in_progress(self):
        other = {
            "flow_id": "other",
            "context": {"source": "dhcp", "unique_id": NEW_MAC},
        }
        flow = _flow(in_progress=[other])
        probe = _probe()
        with pytest.raises(AbortFlow) as exc:
            await _run(flow, "async_step_dhcp", _dhcp(), probe)
        assert exc.value.reason == "already_in_progress"
        probe.assert_not_awaited()

    async def test_second_flow_same_ip_other_unique_id_already_in_progress(self):
        """Zeroconf (``discovered_<ip>``) while a DHCP card (MAC) is open."""
        other = {
            "flow_id": "other",
            "context": {"source": "dhcp", "unique_id": NEW_MAC, "host": NEW_IP},
        }
        flow = _flow(in_progress=[other], source="zeroconf")
        probe = _probe()
        result = await _run(flow, "async_step_zeroconf", _zeroconf(NEW_IP), probe)
        assert result["type"] == "abort"
        assert result["reason"] == "already_in_progress"
        probe.assert_not_awaited()

    async def test_discovery_key_mac_on_entry_aborts(self):
        entry = _router_entry("r1", "192.168.50.7")
        entry.discovery_keys = {"dhcp": (SimpleNamespace(key=NEW_MAC_RAW),)}
        flow = _flow([entry])
        result = await _run(flow, "async_step_dhcp", _dhcp(), _probe())
        assert result["reason"] == "already_configured"

    async def test_not_openwrt_aborts_silently(self):
        flow = _flow()
        result = await _run(flow, "async_step_dhcp", _dhcp(), _probe(None))
        assert result["type"] == "abort"
        assert result["reason"] == "not_openwrt_router"
        assert "title_placeholders" not in flow.context

    async def test_probe_timeout_aborts(self):
        flow = _flow()
        result = await _run(
            flow, "async_step_dhcp", _dhcp(), _probe(exc=OpenWrtTimeoutError("t"))
        )
        assert result["reason"] == "cannot_connect"

    @pytest.mark.parametrize(
        "ip", ["8.8.8.8", "169.254.10.1", "127.0.0.1", "224.0.0.251", "fe80::1"]
    )
    async def test_unsupported_address_aborts(self, ip):
        flow = _flow()
        probe = _probe()
        result = await _run(flow, "async_step_dhcp", _dhcp(ip=ip), probe)
        assert result["reason"] == "discovery_address_not_supported"
        probe.assert_not_awaited()

    async def test_without_a_name_the_card_does_not_repeat_the_address(self):
        flow = _flow()
        await _run(flow, "async_step_dhcp", _dhcp(host=""), _probe())
        # a private MAC belongs to no maker
        assert flow.context["title_placeholders"] == {"name": "OpenWrt", "host": NEW_IP}

    async def test_without_a_name_the_card_names_the_maker(self):
        """As a renamed router with a fixed address behind a switch is found."""
        flow = _flow()
        with patch.object(cf_module, "lookup_vendor", return_value="AVM FRITZ!"):
            result = await _run(flow, "async_step_dhcp", _dhcp(host=""), _probe())
        assert flow.context["title_placeholders"]["name"] == "AVM FRITZ!"
        shown = result["description_placeholders"]
        assert (shown["name"], shown["host"]) == ("AVM FRITZ!", NEW_IP)

    async def test_http_probe_logs_in_on_port_80(self):
        flow = _flow()
        await _run(
            flow,
            "async_step_dhcp",
            _dhcp(),
            _probe(UbusProbeResult(PROTOCOL_HTTP, 80)),
        )
        validate = AsyncMock(side_effect=OpenWrtAuthError("x"))
        with patch.object(flow, "_validate_input", validate):
            await flow.async_step_discovery_confirm(_CONFIRM)
        validate.assert_awaited_once_with(NEW_IP, 80, "root", "pw", PROTOCOL_HTTP)

    async def test_switch_off_ends_every_source_without_probe(self):
        entry = _router_entry("r1", "192.168.50.1")
        entry.options = {"discovery_auto": False}
        for step, info in (
            ("async_step_dhcp", _dhcp()),
            ("async_step_zeroconf", _zeroconf(NEW_IP)),
            ("async_step_integration_discovery", {"host": NEW_IP, "mac": NEW_MAC}),
        ):
            probe = _probe()
            result = await _run(_flow([entry]), step, info, probe)
            assert result["reason"] == "discovery_off", step
            probe.assert_not_awaited()

    @pytest.mark.parametrize("ignored_as", ["02:aa:bb:cc:dd:99", f"discovered_{NEW_IP}"])
    async def test_ignored_under_another_identity_aborts(self, ignored_as):
        """The LLDP chassis MAC was ignored, DHCP now reports the WAN MAC."""
        ignored = SimpleNamespace(
            entry_id="ign", source="ignore", unique_id=ignored_as, data={}, options={}
        )
        poll = _poll_data(
            lldp_neighbors=[{"chassis_id": "02:aa:bb:cc:dd:99", "management_ip": NEW_IP}]
        )
        flow = _flow([ignored, _router_entry("r1", "192.168.50.1", data=poll)])
        probe = _probe()
        result = await _run(flow, "async_step_dhcp", _dhcp(), probe)
        assert result["reason"] == "already_configured"
        probe.assert_not_awaited()


# ---------------------------------------------------------------------------
# zeroconf
# ---------------------------------------------------------------------------


class TestZeroconfDiscovery:
    async def test_without_mac_uses_ip_unique_id(self):
        flow = _flow(source="zeroconf")
        result = await _run(flow, "async_step_zeroconf", _zeroconf(NEW_IP), _probe())
        assert result["step_id"] == "discovery_confirm"
        assert flow.context["unique_id"] == f"discovered_{NEW_IP}"
        assert flow.context["title_placeholders"]["name"] == "openwrt-lab"

    async def test_mac_from_router_arp(self):
        data = _poll_data(arp_table={NEW_MAC.upper(): NEW_IP})
        flow = _flow([_router_entry("r1", "192.168.50.1", data=data)], source="zeroconf")
        await _run(flow, "async_step_zeroconf", _zeroconf(NEW_IP), _probe())
        assert flow.context["unique_id"] == NEW_MAC

    async def test_duplicate_via_arp_mac(self):
        """The ARP MAC of a zeroconf hit is a loaded router's own MAC."""
        data = _poll_data(
            router_info={"mac": NEW_MAC}, arp_table={NEW_MAC: "192.168.50.99"}
        )
        flow = _flow([_router_entry("r1", "192.168.50.1", data=data)], source="zeroconf")
        result = await _run(
            flow, "async_step_zeroconf", _zeroconf("192.168.50.99"), _probe()
        )
        assert result["reason"] == "already_configured"

    async def test_ipv6_only_aborts(self):
        flow = _flow(source="zeroconf")
        info = _zeroconf("fd00::5")
        result = await _run(flow, "async_step_zeroconf", info, _probe())
        assert result["reason"] == "discovery_address_not_supported"


# ---------------------------------------------------------------------------
# confirm step
# ---------------------------------------------------------------------------

_CONFIRM = {"username": "root", "password": "pw"}


class TestDiscoveryConfirm:
    async def _discovered(self) -> OpenWrtConfigFlow:
        flow = _flow()
        await _run(flow, "async_step_dhcp", _dhcp(), _probe())
        return flow

    async def test_bad_password_stays_on_step(self):
        flow = await self._discovered()
        with patch.object(flow, "_validate_input", side_effect=OpenWrtAuthError("x")):
            result = await flow.async_step_discovery_confirm(_CONFIRM)
        assert result["type"] == "form"
        assert result["step_id"] == "discovery_confirm"
        assert result["errors"] == {"base": ERROR_INVALID_AUTH}

    async def test_success_goes_to_checklist_with_host_port_uid(self):
        flow = await self._discovered()
        validate = AsyncMock(return_value={"hostname": "OpenWrt", "model": "x"})
        with (
            patch.object(flow, "_validate_input", validate),
            patch.object(
                flow,
                "async_step_checklist",
                AsyncMock(return_value={"type": "form", "step_id": "checklist"}),
            ),
        ):
            result = await flow.async_step_discovery_confirm(_CONFIRM)
        assert result["step_id"] == "checklist"
        assert flow.context["unique_id"] == f"{NEW_IP}_443"
        validate.assert_awaited_once_with(
            NEW_IP, 443, "root", "pw", PROTOCOL_HTTPS_INSECURE
        )
        assert flow._user_data["host"] == NEW_IP

    @pytest.mark.parametrize("name", ["strings", "translations/de", "translations/en"])
    @pytest.mark.parametrize(
        ("protocol", "port", "address", "found"),
        [
            (PROTOCOL_HTTP, 80, f"http://{NEW_IP}:80", "found_http"),
            (PROTOCOL_HTTPS_INSECURE, 443, f"https://{NEW_IP}:443", "found_https"),
        ],
    )
    async def test_says_where_and_how_before_the_password(
        self, name, protocol, port, address, found
    ):
        """Target, port and transport are on the form, in every language."""
        flow = _flow()
        card = await _run(
            flow, "async_step_dhcp", _dhcp(), _probe(UbusProbeResult(protocol, port))
        )
        texts = json.loads(
            (_MANIFEST.parent / f"{name}.json").read_text(encoding="utf-8")
        )
        step = texts["config"]["step"]["discovery_confirm"]
        shown = step["description"].format(**card["description_placeholders"])
        assert f"`{address}`" in shown
        assert str(port) in shown.replace(address, "")

        keys = {str(k): k for k in card["data_schema"].schema}
        config = card["data_schema"].schema[keys["connection"]].config
        assert keys["connection"].default() == found
        assert config["options"] == [found, "manual"]
        assert step["data"]["connection"]
        labels = texts["selector"][config["translation_key"]]["options"]
        assert set(labels) == {"found_http", "found_https", "manual"}
        state = labels[found].lower()
        if protocol == PROTOCOL_HTTP:
            assert "nicht verschlüsselt" in state or "not encrypted" in state
        else:
            assert "ohne zertifikatsprüfung" in state or (
                "without certificate check" in state
            )

    @pytest.mark.parametrize(
        "result",
        [UbusProbeResult(PROTOCOL_HTTP, 80), HTTPS_PROBE],
        ids=["http", "https"],
    )
    async def test_manual_choice_opens_the_full_form_and_sends_nothing(self, result):
        """Preset to the checked HTTPS; a password typed on the card is dropped."""
        flow = _flow()
        card = await _run(flow, "async_step_dhcp", _dhcp(), _probe(result))
        validate = AsyncMock()
        typed = card["data_schema"](
            {"connection": "manual", "username": "admin", "password": "typed"}
        )
        with patch.object(flow, "_validate_input", validate):
            form = await flow.async_step_discovery_confirm(typed)
        validate.assert_not_awaited()
        assert (form["type"], form["step_id"]) == ("form", "router")
        assert not form["errors"]
        fields = {str(k): k for k in form["data_schema"].schema}
        # the password is asked for again, with nothing filled in
        assert isinstance(fields.pop("password").default, vol.Undefined)
        defaults = {name: key.default() for name, key in fields.items()}
        assert defaults["host"] == NEW_IP
        assert defaults["port"] == 443
        assert defaults["protocol"] == PROTOCOL_HTTPS
        assert defaults["username"] == "admin"
        assert "typed" not in map(str, defaults.values())

    async def test_manual_choice_logs_in_with_what_was_entered(self):
        flow = await self._discovered()
        await flow.async_step_discovery_confirm({**_CONFIRM, "connection": "manual"})
        validate = AsyncMock(return_value={"hostname": "OpenWrt", "model": "x"})
        with (
            patch.object(flow, "_validate_input", validate),
            patch.object(
                flow,
                "async_step_checklist",
                AsyncMock(return_value={"type": "form", "step_id": "checklist"}),
            ),
        ):
            result = await flow.async_step_router(
                {**_CONFIRM, "host": NEW_IP, "port": 8443, "protocol": PROTOCOL_HTTPS}
            )
        assert result["step_id"] == "checklist"
        validate.assert_awaited_once_with(NEW_IP, 8443, "root", "pw", PROTOCOL_HTTPS)
        assert flow.context["unique_id"] == f"{NEW_IP}_8443"
        assert flow._user_data["protocol"] == PROTOCOL_HTTPS

    async def test_manual_choice_makes_no_second_entry(self):
        """Set up under another port while the full form was open."""
        entries: list[Any] = []
        flow = _flow(entries)
        await _run(flow, "async_step_dhcp", _dhcp(), _probe())
        await flow.async_step_discovery_confirm({**_CONFIRM, "connection": "manual"})
        entries.append(_router_entry("manual", NEW_IP, 80))
        validate = AsyncMock()
        with patch.object(flow, "_validate_input", validate):
            result = await flow.async_step_router(
                {**_CONFIRM, "host": NEW_IP, "port": 443, "protocol": PROTOCOL_HTTPS}
            )
        assert result["reason"] == "already_configured"
        validate.assert_not_awaited()

    async def test_stale_card_after_manual_setup_on_other_port_aborts(self):
        """The user set the router up by hand (HTTP/80) while the card waited."""
        entries: list[Any] = []
        flow = _flow(entries)
        await _run(flow, "async_step_dhcp", _dhcp(), _probe())
        entries.append(_router_entry("manual", NEW_IP, 80))
        validate = AsyncMock(return_value={"hostname": "OpenWrt"})
        with patch.object(flow, "_validate_input", validate):
            shown = await flow.async_step_discovery_confirm(None)
            submitted = await flow.async_step_discovery_confirm(_CONFIRM)
        assert shown["type"] == "abort"
        assert shown["reason"] == "already_configured"
        assert submitted["reason"] == "already_configured"
        validate.assert_not_awaited()

    async def test_success_on_configured_host_port_aborts(self):
        flow = await self._discovered()
        # the router got set up by hand meanwhile
        existing = MagicMock()
        existing.data = {"host": NEW_IP, "port": 443}
        existing.state = ConfigEntryState.LOADED
        # same host and port: nothing to update
        flow.hass.config_entries.async_update_entry = MagicMock(return_value=False)
        flow.hass.config_entries.async_entry_for_domain_unique_id = MagicMock(
            return_value=existing
        )
        with (
            patch.object(flow, "_validate_input", AsyncMock(return_value={})),
            pytest.raises(AbortFlow) as exc,
        ):
            await flow.async_step_discovery_confirm(_CONFIRM)
        assert exc.value.reason == "already_configured"


# ---------------------------------------------------------------------------
# strings
# ---------------------------------------------------------------------------


class TestStrings:
    @pytest.mark.parametrize(
        "path", ["strings.json", "translations/en.json", "translations/de.json"]
    )
    def test_discovery_texts_present(self, path):
        base = _MANIFEST.parent
        config = json.loads((base / path).read_text(encoding="utf-8"))["config"]
        assert "{name}" in config["flow_title"]
        step = config["step"]["discovery_confirm"]
        # the whole target, not only the host (docs/discovery.md)
        assert "{address}" in step["description"]
        assert set(step["data"]) == {"connection", "username", "password"}
        for reason in (
            "already_configured",
            "already_in_progress",
            "cannot_connect",
            "not_openwrt_router",
            "discovery_address_not_supported",
            "discovery_off",
        ):
            assert reason in config["abort"], (path, reason)
