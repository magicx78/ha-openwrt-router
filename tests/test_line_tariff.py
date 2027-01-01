"""The tariff of the line: entered in the options, sent to the panel.

The panel measures "line nearly full" against it (docs/status-claims.md,
"Last und Auslastung"). Nothing entered: nothing is sent and the panel
compares with the WAN socket as before.
"""

from __future__ import annotations

import pytest

from custom_components.openwrt_router.const import line_mbit
from custom_components.openwrt_router.topology_mesh import build_mesh_snapshot
from tests.test_topology_roles import (
    GW_IP,
    GW_MAC,
    LAN_POOL,
    NO_WAN,
    _fake_entry,
    _fake_hass,
    _lan_iface,
    _router,
    _wan_up,
)

AP_MAC, AP_IP = "02:00:00:00:00:02", "192.0.2.2"


def _gateway_attrs(gw_options: dict, ap_options: dict | None = None) -> tuple:
    gw = _router(
        GW_MAC,
        "gw",
        wan_status=_wan_up(),
        dhcp_pools=[LAN_POOL],
        network_interfaces=[_lan_iface(GW_IP)],
        dhcp_leases={AP_MAC.upper(): {"ip": AP_IP, "hostname": "ap"}},
    )
    ap = _router(AP_MAC, "ap", wan_status=NO_WAN)
    entries = [
        _fake_entry("e1", GW_IP, gw, online=True),
        _fake_entry("e2", AP_IP, ap, online=True),
    ]
    entries[0].options = gw_options
    entries[1].options = ap_options or {}
    snap = build_mesh_snapshot(_fake_hass(entries))
    routers = [n for n in snap["nodes"] if n.get("type") == "router"]
    gateway = next(n for n in routers if "wan_traffic" in n.get("attributes", {}))
    other = next(n for n in routers if n is not gateway)
    return gateway["attributes"], other["attributes"]


def test_the_entered_tariff_reaches_the_gateway_node() -> None:
    gateway, other = _gateway_attrs({"line_down_mbit": 100, "line_up_mbit": 40})
    assert gateway["line_tariff"] == {"down_mbit": 100, "up_mbit": 40}
    assert "line_tariff" not in other


def test_one_direction_alone_is_sent_alone() -> None:
    gateway, _other = _gateway_attrs({"line_down_mbit": 250, "line_up_mbit": 0})
    assert gateway["line_tariff"] == {"down_mbit": 250}


def test_nothing_entered_nothing_sent() -> None:
    for options in ({}, {"line_down_mbit": 0, "line_up_mbit": 0}):
        gateway, _other = _gateway_attrs(options)
        assert "line_tariff" not in gateway


def test_an_entry_at_another_router_has_no_effect() -> None:
    gateway, other = _gateway_attrs({}, {"line_down_mbit": 100})
    assert "line_tariff" not in gateway
    assert "line_tariff" not in other


@pytest.mark.parametrize(
    ("stored", "shown"),
    [
        (100, 100),
        (99.9, 99),
        (0, 0),
        (-5, 0),
        (None, 0),
        ("100", 0),
        (True, 0),
        (100001, 0),
        (float("nan"), 0),
    ],
)
def test_a_damaged_value_counts_as_not_entered(stored, shown) -> None:
    assert line_mbit(stored) == shown


# --- the options form ---------------------------------------------------------


async def _form_and_save(stored: dict, typed: dict):
    from unittest.mock import MagicMock, PropertyMock, patch

    from options_kit import flat_schema

    from custom_components.openwrt_router.config_flow import OpenWrtOptionsFlow

    flow = OpenWrtOptionsFlow()
    entry = MagicMock()
    entry.options = stored
    flow.hass = MagicMock()
    with patch.object(
        OpenWrtOptionsFlow, "config_entry", new_callable=PropertyMock
    ) as mock_entry:
        mock_entry.return_value = entry
        form = await flow.async_step_init(user_input=None)
        fields = flat_schema(form["data_schema"])
        saved = await flow.async_step_init(user_input=typed)
    return fields, saved


async def test_the_form_starts_empty_and_keeps_what_was_typed() -> None:
    fields, saved = await _form_and_save({}, {"line_down_mbit": 100})
    defaults = {str(key): key.default() for key in fields}
    assert defaults["line_down_mbit"] == 0 and defaults["line_up_mbit"] == 0
    assert saved["data"]["line_down_mbit"] == 100

    fields, _saved = await _form_and_save({"line_down_mbit": 250}, {})
    defaults = {str(key): key.default() for key in fields}
    assert defaults["line_down_mbit"] == 250 and defaults["line_up_mbit"] == 0


async def test_the_form_refuses_what_is_no_speed() -> None:
    import voluptuous as vol

    fields, _saved = await _form_and_save({}, {})
    check = next(value for key, value in fields.items() if str(key) == "line_up_mbit")
    assert check(40) == 40 and check(0) == 0
    for wrong in (-1, 100001, "schnell"):
        with pytest.raises(vol.Invalid):
            check(wrong)
