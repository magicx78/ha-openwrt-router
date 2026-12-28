"""The panel's invented data must not carry addresses of real devices (the repo is public)."""

from __future__ import annotations

from pathlib import Path
import re

MOCK = (
    Path(__file__).parent.parent
    / "custom_components/openwrt_router/frontend/topology/src/mockData.ts"
)
# Example addresses: a made-up tail behind a vendor prefix, or a plainly invented one.
EXAMPLE = re.compile(r"^(de:ad:be:ef:|aa:bb:cc:|[0-9a-f:]{8}:00:00:|26:00:5e:00:53:)", re.I)


def test_mock_data_has_only_example_mac_addresses() -> None:
    macs = re.findall(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", MOCK.read_text("utf-8"))
    assert macs
    assert [m for m in macs if not EXAMPLE.match(m)] == []
