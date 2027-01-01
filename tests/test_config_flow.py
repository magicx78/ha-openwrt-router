"""Tests for the OpenWrt Router config flow (config_flow.py)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from options_kit import flat_schema
import pytest

from custom_components.openwrt_router.api import (
    OpenWrtAuthError,
    OpenWrtConnectionError,
    OpenWrtResponseError,
    OpenWrtRpcdSetupError,
    OpenWrtTimeoutError,
)
from custom_components.openwrt_router.config_flow import (
    OpenWrtConfigFlow,
    _validate_host,
)
from custom_components.openwrt_router.const import (
    CONF_PROTOCOL,
    DEFAULT_PROTOCOL,
    DOMAIN,
    ERROR_CANNOT_CONNECT,
    ERROR_INVALID_AUTH,
    ERROR_INVALID_HOST,
    ERROR_RPCD_SETUP,
    ERROR_TIMEOUT,
    ERROR_UNKNOWN,
    PROTOCOL_HTTP,
    PROTOCOL_HTTPS_INSECURE,
)


# =====================================================================
# _validate_host (pure function)
# =====================================================================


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


class TestValidateHost:
    def test_valid_ip(self):
        assert _validate_host("192.168.1.1") is None

    def test_valid_hostname(self):
        assert _validate_host("router.local") is None

    def test_valid_hostname_with_underscore(self):
        assert _validate_host("my_router") is None

    def test_loopback_rejected(self):
        assert _validate_host("127.0.0.1") == ERROR_INVALID_HOST

    def test_link_local_rejected(self):
        assert _validate_host("169.254.1.1") == ERROR_INVALID_HOST

    def test_unspecified_rejected(self):
        assert _validate_host("0.0.0.0") == ERROR_INVALID_HOST

    def test_ipv6_loopback_rejected(self):
        assert _validate_host("::1") == ERROR_INVALID_HOST

    def test_empty_rejected(self):
        assert _validate_host("") == ERROR_INVALID_HOST

    def test_whitespace_only_rejected(self):
        assert _validate_host("   ") == ERROR_INVALID_HOST

    def test_special_chars_rejected(self):
        assert _validate_host("router;rm -rf") == ERROR_INVALID_HOST

    def test_valid_ipv6(self):
        assert _validate_host("2001:db8::1") is None

    def test_valid_ip_with_whitespace_stripped(self):
        assert _validate_host("  192.168.1.1  ") is None


# =====================================================================
# _compute_unique_id (pure) — multi-router identity
# =====================================================================


class TestComputeUniqueId:
    """The config-entry unique_id must be host-based so that different routers
    (different static IPs) never collapse into one entry — even when identical
    hardware reports the same or an empty MAC in `system board`. This is the
    core regression for adding 10.10.10.1 / .2 / .4 in parallel.
    """

    def test_distinct_hosts_distinct_ids(self):
        a = OpenWrtConfigFlow._compute_unique_id({}, "10.10.10.1", 80)
        b = OpenWrtConfigFlow._compute_unique_id({}, "10.10.10.2", 80)
        c = OpenWrtConfigFlow._compute_unique_id({}, "10.10.10.4", 80)
        assert len({a, b, c}) == 3

    def test_same_host_same_id(self):
        assert OpenWrtConfigFlow._compute_unique_id(
            {}, "10.10.10.1", 80
        ) == OpenWrtConfigFlow._compute_unique_id({}, "10.10.10.1", 80)

    def test_empty_mac_is_host_based(self):
        assert (
            OpenWrtConfigFlow._compute_unique_id({"mac": ""}, "10.10.10.1", 80)
            == "10.10.10.1_80"
        )

    def test_shared_zero_mac_still_distinct(self):
        # Identical Cudy units reporting the SAME all-zero MAC must NOT collide.
        board = {"mac": "00:00:00:00:00:00"}
        a = OpenWrtConfigFlow._compute_unique_id(board, "10.10.10.1", 80)
        b = OpenWrtConfigFlow._compute_unique_id(board, "10.10.10.2", 80)
        assert a != b

    def test_shared_real_mac_still_distinct(self):
        # Even a valid-looking but cloned MAC must not merge two hosts.
        board = {"mac": "aa:bb:cc:dd:ee:ff"}
        a = OpenWrtConfigFlow._compute_unique_id(board, "10.10.10.1", 80)
        b = OpenWrtConfigFlow._compute_unique_id(board, "10.10.10.2", 80)
        assert a != b

    def test_host_case_normalized(self):
        assert (
            OpenWrtConfigFlow._compute_unique_id({}, "Router.LAN", 80)
            == "router.lan_80"
        )


# =====================================================================
# Multi-router smoke test — the decisive proof for 10.10.10.1/.2/.4
# =====================================================================


def _entry_stub(uid: str):
    e = MagicMock()
    e.unique_id = uid
    e.source = "user"
    return e


def _flow_with_registry(registry: dict, my_uid: str):
    """Build a flow whose real _abort_if_unique_id_configured() is backed by a
    shared unique_id → entry registry (mirrors hass.config_entries)."""
    flow = OpenWrtConfigFlow()
    flow.hass = MagicMock()
    flow.handler = DOMAIN
    flow.context = {"source": "user", "unique_id": my_uid}
    flow.hass.config_entries.async_entry_for_domain_unique_id = MagicMock(
        side_effect=lambda handler, uid: registry.get(uid)
    )
    return flow


class TestMultiRouterSmoke:
    """Drive the REAL _abort_if_unique_id_configured() for three routers at
    distinct IPs and prove they all get their own entry with no false
    already_configured abort — while a genuine re-add of the same host is still
    rejected. This is the end-to-end guard for the reported bug.
    """

    def test_three_routers_add_in_parallel_without_abort(self):
        from homeassistant.data_entry_flow import AbortFlow

        registry: dict = {}
        hosts = ["10.10.10.1", "10.10.10.2", "10.10.10.4"]

        # Add all three routers one after another into the same domain.
        for host in hosts:
            uid = OpenWrtConfigFlow._compute_unique_id({}, host, 80)
            flow = _flow_with_registry(registry, uid)
            # Must NOT raise for a distinct host.
            flow._abort_if_unique_id_configured()
            registry[uid] = _entry_stub(uid)

        # All three now coexist as separate entries.
        assert sorted(registry) == [
            "10.10.10.1_80",
            "10.10.10.2_80",
            "10.10.10.4_80",
        ]

        # Re-adding an already-configured host is still correctly rejected.
        dup_uid = OpenWrtConfigFlow._compute_unique_id({}, "10.10.10.1", 80)
        dup_flow = _flow_with_registry(registry, dup_uid)
        with pytest.raises(AbortFlow) as exc:
            dup_flow._abort_if_unique_id_configured()
        assert exc.value.reason == "already_configured"

    def test_identical_hardware_same_mac_still_three_entries(self):
        """Same shared MAC across all units must not merge them (the old bug)."""
        from homeassistant.data_entry_flow import AbortFlow

        board = {"mac": "00:00:00:00:00:00", "hostname": "OpenWrt"}
        registry: dict = {}
        for host in ["10.10.10.1", "10.10.10.2", "10.10.10.4"]:
            uid = OpenWrtConfigFlow._compute_unique_id(board, host, 80)
            flow = _flow_with_registry(registry, uid)
            try:
                flow._abort_if_unique_id_configured()
            except AbortFlow:  # pragma: no cover - would be the regression
                pytest.fail(f"router {host} wrongly aborted as already_configured")
            registry[uid] = _entry_stub(uid)
        assert len(registry) == 3


# =====================================================================
# Config Flow Steps
# =====================================================================


def _make_flow():
    """Create an OpenWrtConfigFlow with a mock hass."""
    flow = OpenWrtConfigFlow()
    flow.hass = MagicMock()
    flow.context = {"source": "user"}
    return flow


# Shared valid user_input for the user step (now includes protocol)
_VALID_USER_INPUT = {
    "host": "192.168.1.1",
    "port": 443,
    "protocol": PROTOCOL_HTTPS_INSECURE,
    "username": "root",
    "password": "test",
}


class TestUserStep:
    @pytest.mark.asyncio
    async def test_shows_form_on_first_call(self):
        flow = _make_flow()
        result = await flow.async_step_user(user_input=None)
        assert result["type"] == "form"
        assert result["step_id"] == "user"

    @pytest.mark.asyncio
    async def test_invalid_host_shows_error(self):
        flow = _make_flow()
        result = await flow.async_step_user(
            user_input={
                "host": "127.0.0.1",
                "port": 443,
                "protocol": PROTOCOL_HTTPS_INSECURE,
                "username": "root",
                "password": "test",
            }
        )
        assert result["type"] == "form"
        assert result["errors"]["host"] == ERROR_INVALID_HOST

    @pytest.mark.asyncio
    async def test_auth_error(self):
        flow = _make_flow()
        with patch.object(flow, "_validate_input", side_effect=OpenWrtAuthError("bad")):
            result = await flow.async_step_user(user_input=_VALID_USER_INPUT)
        assert result["type"] == "form"
        assert result["errors"]["base"] == ERROR_INVALID_AUTH

    @pytest.mark.asyncio
    async def test_timeout_error(self):
        flow = _make_flow()
        with patch.object(
            flow, "_validate_input", side_effect=OpenWrtTimeoutError("slow")
        ):
            result = await flow.async_step_user(user_input=_VALID_USER_INPUT)
        assert result["type"] == "form"
        assert result["errors"]["base"] == ERROR_TIMEOUT

    @pytest.mark.asyncio
    async def test_connection_error(self):
        flow = _make_flow()
        with patch.object(
            flow, "_validate_input", side_effect=OpenWrtConnectionError("down")
        ):
            result = await flow.async_step_user(user_input=_VALID_USER_INPUT)
        assert result["type"] == "form"
        assert result["errors"]["base"] == ERROR_CANNOT_CONNECT

    @pytest.mark.asyncio
    async def test_response_error(self):
        flow = _make_flow()
        with patch.object(
            flow, "_validate_input", side_effect=OpenWrtResponseError("bad")
        ):
            result = await flow.async_step_user(user_input=_VALID_USER_INPUT)
        assert result["type"] == "form"
        assert result["errors"]["base"] == ERROR_CANNOT_CONNECT

    @pytest.mark.asyncio
    async def test_unknown_error(self):
        flow = _make_flow()
        with patch.object(flow, "_validate_input", side_effect=RuntimeError("oops")):
            result = await flow.async_step_user(user_input=_VALID_USER_INPUT)
        assert result["type"] == "form"
        assert result["errors"]["base"] == ERROR_UNKNOWN

    @pytest.mark.asyncio
    async def test_success_proceeds_to_checklist(self):
        """After successful connection the flow moves straight to the checklist step."""
        flow = _make_flow()
        board_info = {
            "hostname": "OpenWrt-Dev",
            "model": "Test",
            "mac": "aa:bb:cc:dd:ee:ff",
        }

        with (
            patch.object(flow, "_validate_input", return_value=board_info),
            patch.object(flow, "async_set_unique_id", new_callable=AsyncMock),
            patch.object(flow, "_abort_if_unique_id_configured"),
            patch.object(
                flow,
                "async_step_checklist",
                return_value={"type": "form", "step_id": "checklist"},
            ) as mock_checklist,
        ):
            result = await flow.async_step_user(user_input=_VALID_USER_INPUT)

        mock_checklist.assert_called_once()
        assert result["step_id"] == "checklist"

    @pytest.mark.asyncio
    async def test_protocol_stored_in_user_data(self):
        """Protocol selected in user step is stored and used for the connection test."""
        flow = _make_flow()
        board_info = {
            "hostname": "OpenWrt-Dev",
            "model": "Test",
            "mac": "aa:bb:cc:dd:ee:ff",
        }

        with (
            patch.object(
                flow, "_validate_input", return_value=board_info
            ) as mock_validate,
            patch.object(flow, "async_set_unique_id", new_callable=AsyncMock),
            patch.object(flow, "_abort_if_unique_id_configured"),
            patch.object(
                flow,
                "async_step_checklist",
                return_value={"type": "form", "step_id": "checklist"},
            ),
        ):
            await flow.async_step_user(user_input=_VALID_USER_INPUT)

        mock_validate.assert_called_once_with(
            "192.168.1.1", 443, "root", "test", PROTOCOL_HTTPS_INSECURE
        )
        assert flow._user_data[CONF_PROTOCOL] == PROTOCOL_HTTPS_INSECURE

    @pytest.mark.asyncio
    async def test_unique_id_is_host_based_not_mac(self):
        """unique_id must be host:port, ignoring the (unreliable) board MAC —
        so a second identical router isn't wrongly aborted as already_configured.
        """
        flow = _make_flow()
        board_info = {
            "hostname": "OpenWrt",
            "model": "Cudy WR3000",
            "mac": "aa:bb:cc:dd:ee:ff",
        }
        set_uid = AsyncMock()
        with (
            patch.object(flow, "_validate_input", return_value=board_info),
            patch.object(flow, "async_set_unique_id", set_uid),
            patch.object(flow, "_abort_if_unique_id_configured"),
            patch.object(
                flow,
                "async_step_checklist",
                return_value={"type": "form", "step_id": "checklist"},
            ),
        ):
            await flow.async_step_user(user_input=_VALID_USER_INPUT)

        set_uid.assert_awaited_once_with("192.168.1.1_443")


class TestNoSwitchOrFritzboxSteps:
    """Switch/Fritz!Box add-on features were removed — those steps must not exist."""

    def test_flow_has_no_switch_or_fritzbox_steps(self):
        flow = _make_flow()
        for step in (
            "async_step_devices",
            "async_step_fritzbox",
            "async_step_switch_dev",
        ):
            assert not hasattr(flow, step), f"{step} should have been removed"

    @pytest.mark.asyncio
    async def test_options_flow_exposes_no_removed_options(self):
        from unittest.mock import PropertyMock

        from custom_components.openwrt_router.config_flow import OpenWrtOptionsFlow

        options_flow = OpenWrtOptionsFlow()
        entry = MagicMock()
        entry.options = {}
        with patch.object(
            OpenWrtOptionsFlow, "config_entry", new_callable=PropertyMock
        ) as mock_entry:
            mock_entry.return_value = entry
            result = await options_flow.async_step_init(user_input=None)

        assert result["type"] == "form"
        keys = {str(k) for k in flat_schema(result["data_schema"])}
        assert keys == {
            "away_delay",
            # The tariff of the line, for "line nearly full": empty (0).
            "line_down_mbit",
            "line_up_mbit",
            # Mesh and uplink switches may be turned off: per router, off.
            "allow_link_off",
            # Port forwards as switches: per router, off by default.
            "port_switches",
            # Remote access: VPN events (off) and the DDNS address check (on).
            "vpn_events",
            "vpn_add_devices",
            "ddns_address_check",
            "extended_wifi_sensors",
            "topology_port_debug",
            "topology_panel_all_users",
            # Network Time Machine client histories (1.51.0): own switch, off.
            "time_machine_clients",
            # WiFi RF Intelligence (1.48.0): always offered, all off.
            "wifi_rf_enabled",
            "wifi_rf_get_status",
            "wifi_rf_assoclist",
            "wifi_rf_lists_at_start",
            "wifi_rf_survey",
            "wifi_rf_every_n_polls",
            # Traffic Analytics (Phase K): always offered, off by default.
            "traffic_enabled",
            "traffic_station_detail",
            "traffic_sysfs_fallback",
            "traffic_offload_probe",
            "traffic_history_profile",
            # Network Time Machine (Phase A): one fleet switch, off by default.
            "time_machine_enabled",
            # Self-Healing (Phase 7, C1): one fleet switch, on by default.
            "self_healing_enabled",
            # Master router (1.55.0): one box, off by default.
            "follow_master_enabled",
            # Discovery of new routers: one fleet switch, on by default.
            "discovery_auto",
            # Hint on new OpenWrt releases: per router, on by default.
            "release_check_enabled",
            # Presence of chosen cable devices: none chosen by default.
            "wired_presence_devices",
            "wired_presence_away_minutes",
            # Setup guide: keep the rights file up to date, on by default.
            "acl_auto_deploy",
        }
        assert not any("fritzbox" in k for k in keys)


class TestUserStepRpcdSetup:
    """status=6 on session/login → wrong credentials, not rpcd setup issue."""

    @pytest.mark.asyncio
    async def test_auth_error_status6_maps_to_invalid_auth(self):
        flow = _make_flow()
        with patch.object(
            flow, "_validate_input", side_effect=OpenWrtAuthError("permission denied")
        ):
            result = await flow.async_step_user(user_input=_VALID_USER_INPUT)
        assert result["type"] == "form"
        assert result["errors"]["base"] == ERROR_INVALID_AUTH

    @pytest.mark.asyncio
    async def test_response_error_maps_to_cannot_connect(self):
        flow = _make_flow()
        with patch.object(
            flow, "_validate_input", side_effect=OpenWrtResponseError("garbled")
        ):
            result = await flow.async_step_user(user_input=_VALID_USER_INPUT)
        assert result["type"] == "form"
        assert result["errors"]["base"] == ERROR_CANNOT_CONNECT


def _make_reauth_flow(entry_data: dict):
    """Create a flow with a mocked reauth entry."""
    flow = OpenWrtConfigFlow()
    flow.hass = MagicMock()
    flow.context = {"source": "reauth", "entry_id": "test_id"}
    mock_entry = MagicMock()
    mock_entry.data = entry_data
    flow._get_reauth_entry = MagicMock(return_value=mock_entry)
    return flow, mock_entry


_REAUTH_DATA = {
    "host": "10.10.10.4",
    "port": 443,
    "protocol": PROTOCOL_HTTPS_INSECURE,
    "username": "root",
    "password": "secret",
}


class TestReauthDiagnosis:
    """async_step_reauth should diagnose first, never blindly ask for password."""

    @pytest.mark.asyncio
    async def test_existing_credentials_work_auto_resolves(self):
        flow, entry = _make_reauth_flow(_REAUTH_DATA)
        with (
            patch.object(flow, "_validate_input", return_value={"hostname": "AP4"}),
            patch.object(
                flow,
                "async_update_reload_and_abort",
                return_value={"type": "abort", "reason": "reauth_successful"},
            ),
        ):
            result = await flow.async_step_reauth({})
        assert result["type"] == "abort"

    @pytest.mark.asyncio
    async def test_response_error_routes_to_rpcd_setup_step(self):
        flow, entry = _make_reauth_flow(_REAUTH_DATA)
        with patch.object(
            flow, "_validate_input", side_effect=OpenWrtResponseError("garbled")
        ):
            result = await flow.async_step_reauth({})
        assert result["type"] == "form"
        assert result["step_id"] == "reauth_rpcd_setup"

    @pytest.mark.asyncio
    async def test_connection_error_routes_to_cannot_connect_step(self):
        flow, entry = _make_reauth_flow(_REAUTH_DATA)
        with patch.object(
            flow, "_validate_input", side_effect=OpenWrtConnectionError("down")
        ):
            result = await flow.async_step_reauth({})
        assert result["type"] == "form"
        assert result["step_id"] == "reauth_cannot_connect"

    @pytest.mark.asyncio
    async def test_timeout_error_routes_to_cannot_connect_step(self):
        flow, entry = _make_reauth_flow(_REAUTH_DATA)
        with patch.object(
            flow, "_validate_input", side_effect=OpenWrtTimeoutError("slow")
        ):
            result = await flow.async_step_reauth({})
        assert result["type"] == "form"
        assert result["step_id"] == "reauth_cannot_connect"

    @pytest.mark.asyncio
    async def test_auth_error_routes_to_confirm_step(self):
        flow, entry = _make_reauth_flow(_REAUTH_DATA)
        with patch.object(flow, "_validate_input", side_effect=OpenWrtAuthError("bad")):
            result = await flow.async_step_reauth({})
        assert result["type"] == "form"
        assert result["step_id"] == "reauth_confirm"


class TestReauthRpcdSetupStep:
    @pytest.mark.asyncio
    async def test_shows_form_on_first_call(self):
        flow, _ = _make_reauth_flow(_REAUTH_DATA)
        result = await flow.async_step_reauth_rpcd_setup(user_input=None)
        assert result["type"] == "form"
        assert result["step_id"] == "reauth_rpcd_setup"

    @pytest.mark.asyncio
    async def test_commands_cover_both_package_managers(self):
        flow, _ = _make_reauth_flow(_REAUTH_DATA)
        result = await flow.async_step_reauth_rpcd_setup(user_input=None)
        packages = result["description_placeholders"]["packages"]
        assert "apk update && apk add" in packages
        assert "opkg update && opkg install" in packages

    @pytest.mark.parametrize(
        "name", ["strings.json", "translations/en.json", "translations/de.json"]
    )
    def test_texts_start_with_plain_words(self, name):
        """The restart comes first; commands only come from the placeholder."""
        root = Path(__file__).parent.parent / "custom_components/openwrt_router"
        config = json.loads((root / name).read_text(encoding="utf-8"))["config"]
        text = config["step"]["reauth_rpcd_setup"]["description"]
        assert "{host}" in text
        assert text.endswith("{packages}")
        assert text.index("1. ") < text.index("ssh root@")
        for shown in (text, config["error"][ERROR_RPCD_SETUP]):
            assert "opkg" not in shown
            assert "uci set" not in shown

    @pytest.mark.asyncio
    async def test_retry_rpcd_error_does_not_ask_for_the_password(self):
        flow, _ = _make_reauth_flow(_REAUTH_DATA)
        with patch.object(
            flow, "_validate_input", side_effect=OpenWrtRpcdSetupError("rpcd")
        ):
            result = await flow.async_step_reauth_rpcd_setup(user_input={})
        assert result["step_id"] == "reauth_rpcd_setup"
        assert result["errors"]["base"] == ERROR_RPCD_SETUP

    @pytest.mark.asyncio
    async def test_retry_success_auto_resolves(self):
        flow, _ = _make_reauth_flow(_REAUTH_DATA)
        with (
            patch.object(flow, "_validate_input", return_value={"hostname": "AP4"}),
            patch.object(
                flow,
                "async_update_reload_and_abort",
                return_value={"type": "abort", "reason": "reauth_successful"},
            ),
        ):
            result = await flow.async_step_reauth_rpcd_setup(user_input={})
        assert result["type"] == "abort"

    @pytest.mark.asyncio
    async def test_retry_still_failing_shows_error(self):
        flow, _ = _make_reauth_flow(_REAUTH_DATA)
        with patch.object(
            flow, "_validate_input", side_effect=OpenWrtResponseError("still garbled")
        ):
            result = await flow.async_step_reauth_rpcd_setup(user_input={})
        assert result["type"] == "form"
        assert result["errors"]["base"] == ERROR_RPCD_SETUP

    @pytest.mark.asyncio
    async def test_retry_auth_error_switches_to_confirm(self):
        flow, _ = _make_reauth_flow(_REAUTH_DATA)
        with patch.object(
            flow, "_validate_input", side_effect=OpenWrtAuthError("wrong pw")
        ):
            result = await flow.async_step_reauth_rpcd_setup(user_input={})
        assert result["step_id"] == "reauth_confirm"


class TestReauthCannotConnectStep:
    @pytest.mark.asyncio
    async def test_shows_form_on_first_call(self):
        flow, _ = _make_reauth_flow(_REAUTH_DATA)
        result = await flow.async_step_reauth_cannot_connect(user_input=None)
        assert result["type"] == "form"
        assert result["step_id"] == "reauth_cannot_connect"

    @pytest.mark.asyncio
    async def test_retry_success_auto_resolves(self):
        flow, _ = _make_reauth_flow(_REAUTH_DATA)
        with (
            patch.object(flow, "_validate_input", return_value={"hostname": "AP4"}),
            patch.object(
                flow,
                "async_update_reload_and_abort",
                return_value={"type": "abort", "reason": "reauth_successful"},
            ),
        ):
            result = await flow.async_step_reauth_cannot_connect(user_input={})
        assert result["type"] == "abort"

    @pytest.mark.asyncio
    async def test_retry_still_failing_shows_error(self):
        flow, _ = _make_reauth_flow(_REAUTH_DATA)
        with patch.object(
            flow, "_validate_input", side_effect=OpenWrtConnectionError("still down")
        ):
            result = await flow.async_step_reauth_cannot_connect(user_input={})
        assert result["type"] == "form"
        assert result["errors"]["base"] == ERROR_CANNOT_CONNECT

    @pytest.mark.asyncio
    async def test_retry_rpcd_setup_switches_step(self):
        flow, _ = _make_reauth_flow(_REAUTH_DATA)
        with patch.object(
            flow, "_validate_input", side_effect=OpenWrtRpcdSetupError("rpcd")
        ):
            result = await flow.async_step_reauth_cannot_connect(user_input={})
        assert result["step_id"] == "reauth_rpcd_setup"


class TestMigrateEntry:
    """async_migrate_entry must add CONF_PROTOCOL to pre-v1.16.0 entries."""

    @pytest.mark.asyncio
    async def test_v1_without_protocol_gets_http(self):
        from unittest.mock import AsyncMock, MagicMock, patch
        from custom_components.openwrt_router import async_migrate_entry
        from custom_components.openwrt_router.const import CONF_PROTOCOL, PROTOCOL_HTTP

        entry = MagicMock()
        entry.version = 1
        entry.entry_id = "test-v1-entry"
        entry.data = {
            "host": "192.168.1.1",
            "port": 80,
            "username": "root",
            "password": "pw",
        }

        hass = MagicMock()
        captured: dict = {}

        def _update(e, data=None, version=None, **kw):
            if data:
                captured["data"] = data
            if version is not None:
                captured["version"] = version

        hass.config_entries.async_update_entry.side_effect = _update

        result = await async_migrate_entry(hass, entry)

        assert result is True
        assert captured["data"][CONF_PROTOCOL] == PROTOCOL_HTTP
        assert captured["version"] == 2

    @pytest.mark.asyncio
    async def test_v1_with_existing_protocol_preserved(self):
        from custom_components.openwrt_router import async_migrate_entry
        from custom_components.openwrt_router.const import (
            CONF_PROTOCOL,
            PROTOCOL_HTTPS_INSECURE,
        )

        entry = MagicMock()
        entry.version = 1
        entry.entry_id = "test-v1-entry-with-proto"
        entry.data = {
            "host": "192.168.1.1",
            "port": 443,
            "username": "root",
            "password": "pw",
            CONF_PROTOCOL: PROTOCOL_HTTPS_INSECURE,
        }

        hass = MagicMock()
        captured: dict = {}

        def _update(e, data=None, version=None, **kw):
            if data:
                captured["data"] = data
            if version is not None:
                captured["version"] = version

        hass.config_entries.async_update_entry.side_effect = _update

        result = await async_migrate_entry(hass, entry)

        assert result is True
        assert captured["data"][CONF_PROTOCOL] == PROTOCOL_HTTPS_INSECURE


class TestBuildSchemas:
    def test_user_schema_defaults(self):
        schema = OpenWrtConfigFlow._build_user_schema(None)
        assert schema is not None

    def test_user_schema_with_previous_input(self):
        schema = OpenWrtConfigFlow._build_user_schema(
            {
                "host": "10.0.0.1",
                "port": 8080,
                "protocol": PROTOCOL_HTTPS_INSECURE,
                "username": "admin",
            }
        )
        assert schema is not None

    def test_user_schema_includes_protocol(self):
        """Protocol must be part of the user step schema (not a separate step)."""
        schema = OpenWrtConfigFlow._build_user_schema(None)
        keys = [str(k) for k in schema.schema]
        assert any("protocol" in k for k in keys)

    def test_protocol_schema_still_available(self):
        """_build_protocol_schema kept for backward compatibility."""
        schema = OpenWrtConfigFlow._build_protocol_schema()
        assert schema is not None


# =====================================================================
# A1 (1.38.4): wrong password rejected end-to-end; temporary API closed
# =====================================================================

from custom_components.openwrt_router.api import OpenWrtAPI  # noqa: E402

_CLIENTSESSION = "custom_components.openwrt_router.config_flow.async_get_clientsession"


class TestValidateInputClosesApi:
    """Every validation created an API and left its rpcd session alive (TTL 600 s)."""

    @pytest.mark.asyncio
    async def test_api_closed_after_success(self):
        flow = _make_flow()
        with (
            patch(_CLIENTSESSION, return_value=MagicMock()),
            patch("custom_components.openwrt_router.config_flow.OpenWrtAPI") as api_cls,
        ):
            api = api_cls.return_value
            api.test_connection = AsyncMock(return_value={"hostname": "AP4"})
            api.async_close = AsyncMock()
            result = await flow._validate_input(
                "192.168.1.1", 80, "root", "pw", PROTOCOL_HTTP
            )
        assert result == {"hostname": "AP4"}
        api.async_close.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_api_closed_after_failure(self):
        flow = _make_flow()
        with (
            patch(_CLIENTSESSION, return_value=MagicMock()),
            patch("custom_components.openwrt_router.config_flow.OpenWrtAPI") as api_cls,
        ):
            api = api_cls.return_value
            api.test_connection = AsyncMock(side_effect=OpenWrtAuthError("bad"))
            api.async_close = AsyncMock()
            with pytest.raises(OpenWrtAuthError):
                await flow._validate_input(
                    "192.168.1.1", 80, "root", "pw", PROTOCOL_HTTP
                )
        api.async_close.assert_awaited_once()


class TestWrongPasswordEndToEnd:
    """The real OpenWrtAPI against a router that rejects the login (ubus 6).

    These patch ``_raw_call`` instead of ``_validate_input`` so the
    ``test_connection()`` → ``get_router_info()`` chain is exercised.
    """

    @staticmethod
    def _rejecting_login():
        return patch.object(
            OpenWrtAPI,
            "_raw_call",
            AsyncMock(
                side_effect=OpenWrtAuthError(
                    "ubus permission denied for session/login (status=6)"
                )
            ),
        )

    @pytest.mark.asyncio
    async def test_user_step_shows_invalid_auth(self):
        flow = _make_flow()
        with patch(_CLIENTSESSION, return_value=MagicMock()), self._rejecting_login():
            result = await flow.async_step_user(user_input=_VALID_USER_INPUT)
        assert result["type"] == "form"
        assert result["errors"]["base"] == ERROR_INVALID_AUTH

    @pytest.mark.asyncio
    async def test_reauth_asks_for_a_new_password(self):
        flow, _entry = _make_reauth_flow(_REAUTH_DATA)
        with patch(_CLIENTSESSION, return_value=MagicMock()), self._rejecting_login():
            result = await flow.async_step_reauth({})
        assert result["type"] == "form"
        assert result["step_id"] == "reauth_confirm"


class TestReauthStoresTheNewPassword:
    """Plan 2026-12-30: nothing checked that the typed password is stored."""

    @pytest.mark.asyncio
    async def test_only_the_password_of_the_entry_changes(self):
        flow, entry = _make_reauth_flow(_REAUTH_DATA)
        check = AsyncMock(return_value={"hostname": "AP4"})
        done = MagicMock(return_value={"type": "abort", "reason": "reauth_successful"})
        with (
            patch.object(flow, "_validate_input", check),
            patch.object(flow, "async_update_reload_and_abort", done),
        ):
            result = await flow.async_step_reauth_confirm(
                user_input={"password": "new-password"}
            )
        assert result["reason"] == "reauth_successful"
        # checked at the router first, with the new password
        check.assert_awaited_once_with(
            "10.10.10.4", 443, "root", "new-password", PROTOCOL_HTTPS_INSECURE
        )
        done.assert_called_once_with(entry, data_updates={"password": "new-password"})

    @pytest.mark.asyncio
    async def test_a_refused_password_is_not_stored(self):
        flow, _entry = _make_reauth_flow(_REAUTH_DATA)
        done = MagicMock()
        with (
            patch.object(flow, "_validate_input", side_effect=OpenWrtAuthError("bad")),
            patch.object(flow, "async_update_reload_and_abort", done),
        ):
            result = await flow.async_step_reauth_confirm(
                user_input={"password": "wrong"}
            )
        assert result["errors"]["base"] == ERROR_INVALID_AUTH
        done.assert_not_called()


class TestReauthRpcdSetupRouting:
    @pytest.mark.asyncio
    async def test_rpcd_setup_error_routes_to_rpcd_step(self):
        flow, _entry = _make_reauth_flow(_REAUTH_DATA)
        with patch.object(
            flow, "_validate_input", side_effect=OpenWrtRpcdSetupError("rpcd")
        ):
            result = await flow.async_step_reauth({})
        assert result["type"] == "form"
        assert result["step_id"] == "reauth_rpcd_setup"


class TestReauthStepsWithResponseError:
    """Review of A1: a router that answers but not as rpcd (HTTP 5xx while rpcd
    restarts) must not end in "unknown error" with a traceback."""

    @pytest.mark.asyncio
    async def test_confirm_step_shows_cannot_connect(self):
        flow, _entry = _make_reauth_flow(_REAUTH_DATA)
        with patch.object(
            flow, "_validate_input", side_effect=OpenWrtResponseError("HTTP 502")
        ):
            result = await flow.async_step_reauth_confirm(
                user_input={"password": "new"}
            )
        assert result["type"] == "form"
        assert result["errors"]["base"] == ERROR_CANNOT_CONNECT

    @pytest.mark.asyncio
    async def test_cannot_connect_retry_routes_to_rpcd_setup(self):
        flow, _entry = _make_reauth_flow(_REAUTH_DATA)
        with patch.object(
            flow, "_validate_input", side_effect=OpenWrtResponseError("HTTP 502")
        ):
            result = await flow.async_step_reauth_cannot_connect(user_input={})
        assert result["type"] == "form"
        assert result["step_id"] == "reauth_rpcd_setup"
