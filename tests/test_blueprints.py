"""The shipped automation blueprints, run by a real Home Assistant core."""

from __future__ import annotations

import asyncio
import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from homeassistant import loader
from homeassistant.auth import auth_manager_from_config
from homeassistant.bootstrap import async_load_base_functionality
from homeassistant.components.blueprint.models import Blueprint
from homeassistant.config_entries import ConfigEntries
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import frame
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util import yaml as yaml_util

from custom_components.openwrt_router.const import (
    ERROR_TYPE_AUTH,
    EVENT_NEW_DEVICE,
    EVENT_OUTAGE,
    EVENT_UNUSUAL_USAGE,
)

FOLDER = Path(__file__).parent.parent / "blueprints" / "automation"
FILES = sorted(FOLDER.glob("*.yaml"))
WAN = "binary_sensor.gateway_wan_connectivity"
TABLET = "switch.gateway_internet_tablet"
MAC = "02:00:00:00:0A:01"


@pytest.fixture(autouse=True)
def _no_core_left_behind(monkeypatch: pytest.MonkeyPatch) -> None:
    """The core registers itself module-wide; other tests run without one."""
    monkeypatch.setattr(frame._hass, "hass", frame._hass.hass)


@asynccontextmanager
async def _run(
    tmp_path: Path, name: str, **inputs: Any
) -> AsyncIterator[tuple[HomeAssistant, list[dict[str, Any]]]]:
    """A core with one automation made from ``name``; yields the messages."""
    target = tmp_path / "blueprints" / "automation"
    target.mkdir(parents=True)
    shutil.copy(FOLDER / name, target / name)
    hass = HomeAssistant(str(tmp_path))
    hass.config.skip_pip = True
    hass.config_entries = ConfigEntries(hass, {})
    loader.async_setup(hass)
    # Home Assistant's own step: registries, templates, triggers, conditions
    await async_load_base_functionality(hass)
    hass.auth = await auth_manager_from_config(hass, [], [])
    sent: list[dict[str, Any]] = []

    async def notify(call: ServiceCall) -> None:
        sent.append(dict(call.data))

    async def switch(call: ServiceCall) -> None:
        sent.append({"service": call.service, **call.data})
        hass.states.async_set(TABLET, call.service.removeprefix("turn_"))

    hass.services.async_register("notify", "test", notify)
    for service in ("turn_on", "turn_off"):
        hass.services.async_register("switch", service, switch)
    hass.states.async_set(WAN, "on")
    hass.states.async_set(TABLET, "off")
    try:
        assert await async_setup_component(
            hass,
            "automation",
            {
                "automation": {
                    "use_blueprint": {
                        "path": name,
                        "input": {"notify_service": "notify.test", **inputs},
                    }
                }
            },
        )
        await hass.async_start()
        await hass.async_block_till_done()
        assert len(hass.states.async_all("automation")) == 1
        assert hass.states.async_all("automation")[0].state == "on"
        yield hass, sent
    finally:
        await hass.async_stop(force=True)


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_blueprint_is_valid_and_links_to_itself(path: Path) -> None:
    from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA

    blueprint = Blueprint(
        yaml_util.load_yaml_dict(str(path)),
        path=path.name,
        expected_domain="automation",
        schema=AUTOMATION_BLUEPRINT_SCHEMA,
    )
    assert blueprint.validate() is None
    assert blueprint.metadata["source_url"].endswith(
        f"/blueprints/automation/{path.name}"
    )


def _device(**changes: Any) -> dict[str, Any]:
    return {
        "mac": MAC,
        "hostname": "tablet-test",
        "ip_address": "192.0.2.9",
        "ssid": "Test-WLAN",
        "random_mac": True,
        "router": "AP Flur",
        "entry_id": "x",
        **changes,
    }


async def test_new_device(tmp_path: Path) -> None:
    async with _run(tmp_path, "openwrt_new_device_notify.yaml") as (hass, sent):
        hass.bus.async_fire(EVENT_NEW_DEVICE, _device())
        hass.bus.async_fire(
            EVENT_NEW_DEVICE,
            _device(hostname=None, ip_address=None, ssid=None, random_mac=False),
        )
        hass.bus.async_fire(EVENT_NEW_DEVICE, _device(hostname=None, vendor="Sonos"))
        await hass.async_block_till_done()
    assert [m["message"] for m in sent] == [
        "tablet-test ist zum ersten Mal verbunden: WLAN Test-WLAN an AP Flur, "
        f"IP 192.0.2.9, MAC {MAC} (privat).",
        "Gerät ohne Namen ist zum ersten Mal verbunden: WLAN unbekannt an AP Flur, "
        f"IP unbekannt, MAC {MAC}.",
        "Gerät von Sonos ist zum ersten Mal verbunden: WLAN Test-WLAN an AP Flur, "
        f"IP 192.0.2.9, MAC {MAC} (privat).",
    ]


async def test_new_device_can_skip_private_macs(tmp_path: Path) -> None:
    async with _run(
        tmp_path, "openwrt_new_device_notify.yaml", ignore_private_mac=True
    ) as (hass, sent):
        hass.bus.async_fire(EVENT_NEW_DEVICE, _device())
        hass.bus.async_fire(EVENT_NEW_DEVICE, _device(random_mac=False))
        await hass.async_block_till_done()
    assert len(sent) == 1


def _outage(state: str, **changes: Any) -> dict[str, Any]:
    return {
        "scope": "router",
        "state": state,
        "entry_ids": ["x"],
        "routers": ["AP Flur"],
        "since": "2026-01-02T03:04:05+00:00",
        "duration_s": 61 if state == "up" else None,
        "error_type": "timeout",
        **changes,
    }


async def test_router_down(tmp_path: Path) -> None:
    async with _run(tmp_path, "openwrt_router_down_notify.yaml") as (hass, sent):
        for payload in (
            _outage("down"),
            _outage("down", error_type=ERROR_TYPE_AUTH),
            _outage("down", scope="fleet", routers=["AP Flur", "Gateway"]),
            _outage("up"),
            _outage("up", scope="fleet", routers=["AP Flur", "Gateway"]),
        ):
            hass.bus.async_fire(EVENT_OUTAGE, payload)
        await hass.async_block_till_done()
    assert [(m["title"], m["message"]) for m in sent] == [
        ("Router nicht erreichbar", "AP Flur antwortet seit 02.01. 03:04 nicht."),
        (
            "Anmeldung am Router fehlgeschlagen",
            "AP Flur lehnt die Anmeldung seit 02.01. 03:04 ab. "
            "Bitte Zugangsdaten prüfen.",
        ),
        (
            "Router nicht erreichbar",
            "Alle Router antworten seit 02.01. 03:04 nicht (AP Flur, Gateway). "
            "Wahrscheinlich liegt es an der Verbindung zu Home Assistant.",
        ),
        ("Router wieder erreichbar", "AP Flur: wieder erreichbar nach 2 min."),
        (
            "Router wieder erreichbar",
            "Die Router antworten wieder. Fehlt noch einer, folgt eine eigene Meldung.",
        ),
    ]


async def test_router_down_without_recovery(tmp_path: Path) -> None:
    async with _run(
        tmp_path, "openwrt_router_down_notify.yaml", notify_on_recovery=False
    ) as (hass, sent):
        hass.bus.async_fire(EVENT_OUTAGE, _outage("up"))
        await hass.async_block_till_done()
    assert sent == []


@pytest.mark.parametrize("recovery", [True, False])
async def test_internet_outage(tmp_path: Path, recovery: bool) -> None:
    async with _run(
        tmp_path,
        "openwrt_internet_outage_notify.yaml",
        internet_sensor=WAN,
        delay_minutes=0,
        notify_on_recovery=recovery,
    ) as (hass, sent):
        hass.states.async_set(WAN, "off")
        async with asyncio.timeout(5):
            while not sent:
                await asyncio.sleep(0.01)
        # the router itself drops out for a moment: still no internet
        hass.states.async_set(WAN, "unavailable")
        hass.states.async_set(WAN, "off")
        await asyncio.sleep(0.05)
        assert [m["title"] for m in sent] == ["Internet weg"]
        hass.states.async_set(WAN, "on")
        await hass.async_block_till_done()
    assert [m["title"] for m in sent[1:]] == (
        ["Internet wieder da"] if recovery else []
    )
    assert sent[0]["message"].startswith("Keine Internetverbindung seit ")
    if recovery:
        assert sent[1]["message"].endswith(" etwa 1 min weg.")


@pytest.mark.parametrize("error", [HomeAssistantError, ConnectionError])
async def test_recovery_follows_a_push_that_failed(
    tmp_path: Path, error: type[Exception]
) -> None:
    async with _run(
        tmp_path,
        "openwrt_internet_outage_notify.yaml",
        internet_sensor=WAN,
        delay_minutes=0,
    ) as (hass, sent):
        failed = asyncio.Event()

        async def offline(_call: ServiceCall) -> None:
            failed.set()
            raise error("no internet")

        hass.services.async_register("notify", "test", offline)
        hass.states.async_set(WAN, "off")
        async with asyncio.timeout(5):
            await failed.wait()

        async def notify(call: ServiceCall) -> None:
            sent.append(dict(call.data))

        hass.services.async_register("notify", "test", notify)
        await asyncio.sleep(0.05)
        hass.states.async_set(WAN, "on")
        await hass.async_block_till_done()
    assert [m["title"] for m in sent] == ["Internet wieder da"]


async def test_unusual_usage(tmp_path: Path) -> None:
    async with _run(tmp_path, "openwrt_unusual_usage_notify.yaml") as (hass, sent):
        base = {"date": "2026-01-02", "down_bytes": 30_500_000_000, "up_bytes": 2e9}
        for extra in (
            {"reason": "day", "directions": ["down"]},
            {"reason": "day", "directions": ["down", "up"]},
            {"reason": "now", "directions": ["up"], "down_bytes": None},
        ):
            hass.bus.async_fire(EVENT_UNUSUAL_USAGE, {**base, **extra})
        await hass.async_block_till_done()
    end = "Welches Gerät das ist, zeigt das Panel „OpenWrt“ unter „Internet-Nutzung“."
    assert [" ".join(m["message"].split()) for m in sent] == [
        f"Heute wurde mehr als sonst heruntergeladen: 30.5 GB heruntergeladen. {end}",
        "Heute wurde mehr als sonst heruntergeladen und hochgeladen: "
        f"30.5 GB heruntergeladen, 2.0 GB hochgeladen. {end}",
        f"Gerade wird mehr als sonst um diese Zeit hochgeladen. {end}",
    ]


def _clock(seconds: int) -> str:
    return (dt_util.utcnow() + timedelta(seconds=seconds)).strftime("%H:%M:%S")


async def _until(done: Any) -> None:
    async with asyncio.timeout(8):
        while not done():
            await asyncio.sleep(0.02)


async def test_night_rest_pauses_and_gives_back(tmp_path: Path) -> None:
    async with _run(
        tmp_path,
        "openwrt_night_rest.yaml",
        internet_switches=[TABLET],
        start_time=_clock(3),
        end_time=_clock(5),
    ) as (_hass, sent):
        await _until(lambda: len(sent) >= 2)
    # started just before the evening: a missed end is made up for first
    assert [m["service"] for m in sent][:2] == ["turn_on", "turn_off"]


async def test_night_rest_ends_in_the_morning(tmp_path: Path) -> None:
    async with _run(
        tmp_path,
        "openwrt_night_rest.yaml",
        internet_switches=[TABLET],
        start_time=_clock(-3600),
        end_time=_clock(3),
    ) as (_hass, sent):
        # a restart in the night changes nothing
        assert sent == []
        await _until(lambda: sent)
    assert sent == [{"service": "turn_on", "entity_id": [TABLET]}]


async def test_night_rest_only_on_chosen_days(tmp_path: Path) -> None:
    today = dt_util.utcnow().strftime("%a").lower()
    days = [d for d in ("mon", "tue", "wed") if d != today]
    async with _run(
        tmp_path,
        "openwrt_night_rest.yaml",
        internet_switches=[TABLET],
        start_time=_clock(2),
        end_time=_clock(-3600),
        weekdays=days,
    ) as (_hass, sent):
        await asyncio.sleep(3)
    assert "turn_off" not in [m["service"] for m in sent]


@pytest.mark.parametrize(
    ("end", "messages"),
    [("running", 2), ("off", 1)],
)
async def test_remote_access(tmp_path: Path, end: str, messages: int) -> None:
    sensor = "sensor.gateway_wireguard_wg0_status"
    async with _run(
        tmp_path,
        "openwrt_remote_access_notify.yaml",
        status_sensor=sensor,
        delay_minutes=0,
    ) as (hass, sent):
        named = {"friendly_name": "Gateway WireGuard wg0 Status"}
        hass.states.async_set(sensor, "running", named)
        # switched off on purpose is no problem
        hass.states.async_set(sensor, "off", named)
        await asyncio.sleep(0.05)
        assert sent == []
        hass.states.async_set(sensor, "problem", {**named, "reason": "not_up"})
        async with asyncio.timeout(5):
            while not sent:
                await asyncio.sleep(0.01)
        # the router drops out for a moment: neither over nor a second problem
        hass.states.async_set(sensor, "unavailable")
        hass.states.async_set(sensor, "problem", {**named, "reason": "not_up"})
        await asyncio.sleep(0.05)
        assert len(sent) == 1
        hass.states.async_set(sensor, end, named)
        await hass.async_block_till_done()
    assert sent[0]["message"] == (
        "Gateway WireGuard wg0 Status: Der Tunnel sollte laufen, ist aber nicht aktiv."
    )
    assert len(sent) == messages
    if messages == 2:
        assert sent[1]["message"] == "Gateway WireGuard wg0 Status: läuft wieder."


async def test_remote_access_names_the_silent_forwards(tmp_path: Path) -> None:
    sensor = "sensor.gateway_port_forwards_status"
    async with _run(
        tmp_path,
        "openwrt_remote_access_notify.yaml",
        status_sensor=sensor,
        delay_minutes=0,
    ) as (hass, sent):
        hass.states.async_set(
            sensor, "problem", {"reason": "no_answer", "silent": ["Web", "Spiel"]}
        )
        async with asyncio.timeout(5):
            while not sent:
                await asyncio.sleep(0.01)
    assert sent[0]["message"].endswith("antwortet nicht mehr. Betroffen: Web, Spiel.")


@pytest.mark.parametrize(("leaving", "messages"), [(False, 1), (True, 2)])
async def test_vpn_connection(tmp_path: Path, leaving: bool, messages: int) -> None:
    entity = "event.gateway_wireguard_wg0_connections"
    started = dt_util.utcnow()  # both events in the same moment

    def happened(kind: str, device: str | None, ago: int = 0) -> None:
        at = started - timedelta(seconds=ago)
        hass.states.async_set(
            entity,
            at.isoformat(timespec="milliseconds"),
            {"event_type": kind, "device": device, "tunnel": "wg0"},
        )

    async with _run(
        tmp_path,
        "openwrt_vpn_connection_notify.yaml",
        visits=entity,
        notify_on_leaving=leaving,
    ) as (hass, sent):
        # back after an outage with the last event of long ago
        hass.states.async_set(entity, "unavailable")
        happened("connected", "Alt", ago=600)
        await hass.async_block_till_done()
        assert sent == []
        happened("connected", None)
        await hass.async_block_till_done()
        happened("disconnected", "Handy")
        await hass.async_block_till_done()
    texts = [m["message"] for m in sent]
    assert texts[0] == "Ein Gerät ohne Namen ist jetzt per VPN verbunden (wg0)."
    assert (
        texts[1:] == ["Handy ist nicht mehr per VPN verbunden (wg0)."][: messages - 1]
    )
