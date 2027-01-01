"""Dashboard cards: the bundle is announced once, withdrawn with the last entry,
and a rebuilt bundle cannot ship under an old URL."""

from __future__ import annotations

import hashlib
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL

from custom_components.openwrt_router import topology_card as card
from custom_components.openwrt_router.topology_panel import (
    async_setup_topology_panel,
    async_teardown_topology_panel,
)

BUNDLE = (
    Path(card.__file__).resolve().parent / "frontend" / "dist" / "router-cards.js"
)

# bundle sha256 → _CARDS_VERSION it shipped with. A rebuilt bundle needs a new
# line here AND a new version (browsers keep the old file otherwise).
BUNDLE_VERSIONS = {
    "ab45402b696abcd9d52cb1087c95b85481d001775a74e1a2b80024b57a57f836": "20261227-cards1",
    # 1.61.0: rebuilt with the shared panel code
    "b09ed252ec01c27df76d6d8a6a3f3a8d893f298be9409095b738fe0a72b13eb6": "20261227-cards2",
    "c41f5af95b56a0e35db072e2ed83a53ff239db49aa8f9492c6a13baeb30e9164": "20261227-cards3",
    # manufacturer for devices that are away, measured signals only
    "9e8633d18d9f844dce1c14f9b54c481cf660d785482061557e6b6775c82fabca": "20261227-cards4",
    # map card (openwrt-topology-card)
    "a0a1126fee593e9da4f64283493598a43d98d5e6a197db26f8d9d0efc13e4f78": "20261227-cards3-map",
    # 1.62.0: all parts of the release together
    "386ce02f604fca07864e9c5bbc457e80d402477aad103c391cfbf39b9c2f508c": "20261227-cards5",
    # 1.63.0: device records and the new label of the panel option
    "632026adb80d134baf6bf574b08156e987fa3b4cd720c34a2439770bcb6e0727": "20261227-cards7",
    # rebuilt with the shared router names
    "e3bd9c3aee5e1c429c82a4ee08c11703e828c886cdcd55707578065380c64436": "20261227-cards9",
    # 1.64.0: whole device names, shield of the router card
    "c9885d2d6f163c30e48a8b08f925fdc9e58b74ced27e0612f0b1fbcb4ebb82b5": "20261227-cards11",
    # Internet rates of the last hour
    "d9cbffbac9fca44f974b7d6fddff6a54064aab446a78b83bcb11db1a81378913": "20261227-cards12",
    "cbee72d892ef25615a192eec1b623b1fea1f9ecc715cf870bfd9adfe7811ca46": "20261227-cards13",
    # English cards: from here on the hash covers loader, German and English cards
    "a63383f02b6d2e38a0cfdd9aaa3b85d9709a61c3db0bb3bec95dfdba1ae4d931": "20261227-cards14",
    # 1.67.0: switch order unknown and the panel itself as a card
    "4d61eec119209f6e98f490c8cee938e35cd500cbc9e6771212e62b30a44f44cb": "20261227-cards167-1",
    # remote access: VPN, DynDNS and port openings can be switched
    "61fb02b35c775c02e0acba9d1f513c70d40fa0efa36b088c8695161b2567b55d": "20261228-remote-1",
    # device lists: online, offline, all and their order
    "ced8425fb3755131935bcd42b924f610812c5111d6f7555dd0232b0b2c61cff9": "20261228-cards-sort2",
    # 1.71.0: night rest, placement, best router, Wi-Fi password, internet help
    "61b5c6a3742e0421fd7d6c76662db3c0a618642cbd79e7405fd421ded5821f60": "20261228-r171-1",
    # offline list: one sentence while no time is known
    "16deb4083dd93704ffe4a2fdd4114a1f22ff8c3ca480f45c391c817ed60a084a": "20261228-paneltest-1",
    "91d7638e80b1ef94cef853ebb9acb2ebfd1ff00d574f1cdc026d07261e5be091": "20261228-names-1",
    "020da1152785b574b0826d883008eec51683457f0873074b4789bf3217dd575f": "20261228-r174-1",
    # 1.75.0: all parts of the release together
    "b39e611ea56a7e0e904e6fae73f95f57336e79fd22d3c1e244dac5397277c8b7": "20261228-r175-1",
    # no router answers: the card says so
    "6f3d58528062e9f10d0c8bf18fcf2a4a426300083b2a284df3676881b8c4acd1": "20261228-rr2-1",
    # tiles instead of hairlines, larger buttons, as in the panel
    "30dc5f5540a4dffaabc3431ffb17e4560d945715f147b3441b20a9a7d5366182": "20261228-cards-look-1",
    # small card: four tiles two by two
    "1323f01a73b3481a24010e05a8c2ae31b22400e8a20c4ac7cb2234e5cc1cb22b": "20261228-cards-look-2",
    # real CPU use instead of the load average
    "1478424fadcd420796dfe5a02660f0200b34a1f2f6dd514a5c2b8a02044e8661": "20261228-cards-cpu-1",
    # Einfach: WLAN, Aufgaben, Sprung zu Experte, Fachwörter
    "1e0065aab5b846dc393493c715d9a05e922c73ebe4e9b001e4335e8705106e3f": "20261230-cards-simple-1",
    # reads give up after 90 s (api.withReadLimit)
    "e66fd542cf68b4814747db773e3b494a368443ff45f1bca92e60ecf7e4c2d1b9": "20261230-cards-limit-1",
    # tab "Protokoll" in the choice of views
    "d50b934a327140a309c2c7e7079a57800204d1fb71701642a507fdaaf12632f1": "20261230-cards-log-1",
    # status messages say only what is measured (docs/status-claims.md)
    "78d7f020aa3fd19f689b0bafab5aba05d4973008d1c1d7c7c1cd6748969b0400": "20261230-cards-status-4",
    # Q4: Wi-Fi rows count only routers that answer and send the network
    "41eb9d50380d73ef9d85194680e2fda2ca0583336d302e9da3e2e62a452014ad": "20261231-cards-q4-1",
    # quality phase Q11: shared read limit and "unclear" in api.ts and plainError.ts
    "d6466ca79512128468feba782be66742aa0e65f90f39144cf7cc507bef81c182": "20270101-cards-q11-1",
    "95b0d623ad6a172db6a85a18a2e42a6d0b0b1f8d4aa731b0d7d67e14edfd87e4": "20270101-cards-stoerung-1",
    # no cable or router named as the way when nobody has measured it
    "ba299225b22cedfe30b7cff063811589bab271bcef3a01d831aa838fddace7bf": "20270101-cards-korrektur-1",
}


@pytest.fixture
def hass():
    hass = MagicMock()
    hass.data = {DATA_EXTRA_MODULE_URL: set()}
    hass.http.async_register_static_paths = AsyncMock()
    base = "custom_components.openwrt_router.topology_panel"
    with (
        patch(f"{base}.async_register_panel", new=AsyncMock()),
        patch(f"{base}.async_remove_panel", new=MagicMock()),
    ):
        yield hass


async def test_announced_once_and_withdrawn_with_the_last_entry(hass):
    urls = hass.data[DATA_EXTRA_MODULE_URL]
    for _ in range(2):
        await async_setup_topology_panel(hass)
        await card.async_setup_topology_card(hass)
    assert urls == {card._CARDS_URL}

    # one of two routers reloads: the cards stay
    await async_teardown_topology_panel(hass)
    await card.async_teardown_topology_card(hass)
    assert urls == {card._CARDS_URL}

    await async_teardown_topology_panel(hass)
    await card.async_teardown_topology_card(hass)
    assert urls == set()
    await card.async_teardown_topology_card(hass)  # twice is harmless

    await async_setup_topology_panel(hass)
    await card.async_setup_topology_card(hass)
    assert urls == {card._CARDS_URL}


async def test_not_announced_while_the_file_is_not_served(hass):
    await card.async_setup_topology_card(hass)
    assert hass.data[DATA_EXTRA_MODULE_URL] == set()


def test_bundle_is_pinned_to_its_version():
    files = ("router-cards-loader.js", "router-cards.js", "router-cards.en.js")
    content = b"".join((BUNDLE.parent / name).read_bytes() for name in files)
    digest = hashlib.sha256(content).hexdigest()
    assert BUNDLE_VERSIONS.get(digest) == card._CARDS_VERSION
    assert len(set(BUNDLE_VERSIONS.values())) == len(BUNDLE_VERSIONS)


def test_bundle_is_small_and_loads_nothing_from_outside():
    text = BUNDLE.read_text(encoding="utf-8")
    assert len(text) < 150_000  # loaded on every Home Assistant page
    assert "process.env" not in text
    assert "react-dom" not in text
    assert "innerHTML" not in text  # device names come from DHCP
    for tag in (
        "openwrt-router-mini-card",
        "openwrt-router-card",
        "openwrt-topology-card",
        "openwrt-panel-card",
    ):
        assert tag in text
