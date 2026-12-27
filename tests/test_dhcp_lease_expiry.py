"""luci-rpc leases: "expires" is the time left, not a timestamp.

rpcd-mod-luci answers ``getDHCPLeases`` with the seconds left. Taken for a
Unix timestamp, every lease looked expired ("Lease bis: Abgelaufen" in the
panel, ``expired`` in the client attributes of the WLAN switches).
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

NOW = 1_800_000_000


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (43_200, NOW + 43_200),  # seconds left
        (1_800_043_200, 1_800_043_200),  # already a timestamp
        (False, 0),  # endless lease
        (0, 0),
        (-1, 0),
        (None, 0),
        ("kaputt", 0),
    ],
)
async def test_luci_rpc_expiry_becomes_a_timestamp(mock_api, raw, expected):
    entry = {
        "macaddr": "aa:bb:cc:00:00:01",
        "ipaddr": "192.0.2.10",
        "hostname": "client",
        "expires": raw,
    }
    mock_api._call = AsyncMock(return_value={"dhcp_leases": [entry]})
    with patch("custom_components.openwrt_router.api.time.time", return_value=NOW):
        leases = await mock_api._get_dhcp_leases_luci_rpc()
    assert leases["AA:BB:CC:00:00:01"]["expires"] == expected
