"""The blueprint "Netz-Ampel", run by a real Home Assistant core."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import frame
from homeassistant.setup import async_setup_component

import test_blueprints as tb

NAME = "openwrt_network_light.yaml"
SENSOR = "sensor.openwrt_network_light"
LAMP = "light.flur"
WARM = {"brightness": 200, "color_mode": "color_temp", "color_temp_kelvin": 2700}
COLOUR = ["color_temp", "xy"]
GREEN, YELLOW, RED = [0, 255, 0], [255, 160, 0], [255, 0, 0]


@pytest.fixture(autouse=True)
def _quick(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The same blueprint without its waiting times."""
    monkeypatch.setattr(frame._hass, "hass", frame._hass.hass)
    text = (tb.FOLDER / NAME).read_text()
    for wait in (
        'delay: "00:01:00"',
        'delay: "00:00:03"',
        'for: "00:10:00"',
        'for: "00:00:10"',
    ):
        assert text.count(wait) == 1
        text = text.replace(wait, f"{wait.split(':')[0]}: {{milliseconds: 60}}")
    folder = tmp_path / "quick"
    folder.mkdir()
    (folder / NAME).write_text(text)
    monkeypatch.setattr(tb, "FOLDER", folder)


class Lamp:
    """A lamp that does what it is told and remembers it."""

    def __init__(self, hass: HomeAssistant, modes: list[str]) -> None:
        self.hass, self.modes = hass, modes
        self.did: list[Any] = []
        for service in ("turn_on", "turn_off"):
            hass.services.async_register("light", service, self._serve)

    def set(self, state: str, **attributes: Any) -> None:
        self.hass.states.async_set(
            LAMP, state, {"supported_color_modes": self.modes, **attributes}
        )

    async def _serve(self, call: ServiceCall) -> None:
        data = {k: v for k, v in call.data.items() if k != "entity_id"}
        if call.service == "turn_off":
            self.did.append("off")
            self.set("off")
            return
        self.did.append(
            (data.get("rgb_color"), data.get("brightness_pct"))
            if not data or "brightness_pct" in data
            else data
        )
        self.set("on", color_mode="xy", **data)


def _hours(night: bool) -> dict[str, str]:
    """Night or no night at all, for as long as a test takes.

    The blueprint tells the lamp again when the night starts or ends. With fixed
    times such as 00:00:00 a test that runs at that very second sees one more call.
    """
    if night:
        return {"night_start": tb._clock(-36000), "night_end": tb._clock(36000)}
    far = tb._clock(43200)
    return {"night_start": far, "night_end": far}


@asynccontextmanager
async def ampel(
    tmp_path: Path, modes: list[str] = COLOUR, *, night: bool = False, **inputs: Any
) -> AsyncIterator[tuple[HomeAssistant, Lamp]]:
    values = {**_hours(night), "lamp": LAMP, **inputs}
    async with tb._run(tmp_path, NAME, **values) as (hass, _sent):
        assert await async_setup_component(hass, "homeassistant", {})
        assert await async_setup_component(hass, "scene", {})
        await hass.async_block_till_done()
        lamp = Lamp(hass, modes)
        lamp.set("on", **WARM)
        yield hass, lamp


async def show(hass: HomeAssistant, *colours: str) -> None:
    for colour in colours:
        hass.states.async_set(SENSOR, colour)
        await hass.async_block_till_done()
        await asyncio.sleep(0.15)
        await hass.async_block_till_done()


def scenes(hass: HomeAssistant) -> int:
    return len(hass.states.async_all("scene"))


async def test_only_the_lamp_is_chosen(tmp_path: Path) -> None:
    async with ampel(tmp_path) as (hass, lamp):
        await show(hass, "green", "yellow", "red", "green")
        assert lamp.did == [(GREEN, 60), (YELLOW, 60), (RED, 60), (GREEN, 60)]
        # a router entry reloads: the lamp says nothing new
        hass.states.async_set(SENSOR, "unknown")
        await hass.async_block_till_done()
        assert len(lamp.did) == 4
        await asyncio.sleep(0.15)
        await hass.async_block_till_done()
        assert lamp.did[4:] == ["off"]
        assert scenes(hass) == 0


async def test_the_lamp_comes_back_as_it_was(tmp_path: Path) -> None:
    async with ampel(tmp_path, keep_green=False) as (hass, lamp):
        await show(hass, "green")
        assert lamp.did == []
        await show(hass, "yellow", "red")
        assert scenes(hass) == 1
        await show(hass, "green")
        assert lamp.did[:3] == [(YELLOW, 60), (RED, 60), (GREEN, 60)]
        assert lamp.did[3]["color_temp_kelvin"] == 2700
        assert lamp.did[3]["brightness"] == 200
        assert (len(lamp.did), scenes(hass)) == (4, 0)


async def test_a_lamp_that_was_off_goes_off_again(tmp_path: Path) -> None:
    async with ampel(tmp_path, keep_green=False) as (hass, lamp):
        lamp.set("off")
        # first state after a start: off is off, no doubt about that
        await show(hass, "red", "green")
        assert lamp.did == [(RED, 60), (GREEN, 60), "off"]


async def test_trouble_during_the_green_minute(tmp_path: Path) -> None:
    async with ampel(tmp_path, keep_green=False) as (hass, lamp):
        await show(hass, "green", "red")
        hass.states.async_set(SENSOR, "green")
        await asyncio.sleep(0.02)
        await show(hass, "red", "green")
        assert lamp.did[-1]["color_temp_kelvin"] == 2700
        assert scenes(hass) == 0


async def test_switched_off_by_hand_stays_off(tmp_path: Path) -> None:
    async with ampel(tmp_path, keep_green=False) as (hass, lamp):
        await show(hass, "green", "red")
        lamp.set("off")
        await show(hass, "green")
        assert lamp.did == [(RED, 60)]
        assert scenes(hass) == 0


async def test_restart_during_trouble_does_not_keep_red(tmp_path: Path) -> None:
    async with ampel(tmp_path, keep_green=False) as (hass, lamp):
        lamp.set("on", color_mode="xy", rgb_color=RED)  # from before the restart
        await show(hass, "red")
        assert scenes(hass) == 0
        await show(hass, "green")
        assert lamp.did == [(RED, 60), "off"]


@pytest.mark.parametrize(
    ("modes", "expected"),
    [
        (["brightness"], ["off", (None, 15), (None, 60), "off"]),
        (["color_temp"], ["off", (None, 15), (None, 60), "off"]),
        (["onoff"], ["off", "off", (None, None), "off"]),
    ],
)
async def test_without_colours(
    tmp_path: Path, modes: list[str], expected: list[Any]
) -> None:
    async with ampel(tmp_path, modes) as (hass, lamp):
        await show(hass, "green", "yellow", "red", "green")
        assert lamp.did == expected


@pytest.mark.parametrize(
    ("mode", "modes", "expected"),
    [
        ("dim", COLOUR, [(GREEN, 5), (RED, 5)]),
        ("same", COLOUR, [(GREEN, 60), (RED, 60)]),
        ("off", COLOUR, ["off", "off"]),
        ("dim", ["onoff"], ["off", "off"]),
    ],
)
async def test_at_night(
    tmp_path: Path, mode: str, modes: list[str], expected: list[Any]
) -> None:
    async with ampel(tmp_path, modes, night_mode=mode, night=True) as (hass, lamp):
        await show(hass, "green", "red")
        assert lamp.did == expected


@pytest.mark.parametrize(("lit", "expected"), [(True, [(RED, 5)]), (False, [])])
async def test_evening(tmp_path: Path, lit: bool, expected: list[Any]) -> None:
    async with ampel(tmp_path, night_start=tb._clock(2), night_end=tb._clock(3600)) as (
        hass,
        lamp,
    ):
        await show(hass, "red")
        if not lit:
            lamp.set("off")
        lamp.did.clear()
        await asyncio.sleep(2.5)
        await hass.async_block_till_done()
        assert lamp.did == expected


async def test_evening_gives_the_lamp_back(tmp_path: Path) -> None:
    async with ampel(
        tmp_path,
        keep_green=False,
        night_mode="off",
        night_start=tb._clock(2),
        night_end=tb._clock(3600),
    ) as (hass, lamp):
        await show(hass, "green", "red")
        await asyncio.sleep(2.5)
        await hass.async_block_till_done()
        assert lamp.did[-1]["color_temp_kelvin"] == 2700


async def test_wall_switch(tmp_path: Path) -> None:
    async with ampel(tmp_path) as (hass, lamp):
        hass.states.async_set(LAMP, "unavailable")
        await show(hass, "red")
        assert lamp.did == []
        lamp.set("on", **WARM)
        await hass.async_block_till_done()
        assert lamp.did == [(RED, 60)]


@pytest.mark.parametrize("modes", [COLOUR, ["brightness"], ["onoff"]])
async def test_started_by_hand(tmp_path: Path, modes: list[str]) -> None:
    async with ampel(tmp_path, modes) as (hass, lamp):
        lamp.set("on", brightness=200)
        await hass.services.async_call(
            "automation",
            "trigger",
            {"entity_id": hass.states.async_all("automation")[0].entity_id},
            blocking=True,
        )
        await asyncio.sleep(0.4)
        await hass.async_block_till_done()
        assert len(lamp.did) == 4
        assert hass.states.get(LAMP).state == "on"
        if modes != ["onoff"]:
            assert hass.states.get(LAMP).attributes["brightness"] == 200
        assert scenes(hass) == 0


@pytest.mark.parametrize(
    ("modes", "inputs", "colour"),
    [(["onoff"], {}, "yellow"), (COLOUR, {"night_mode": "off", "night": True}, "red")],
)
async def test_a_lamp_that_showed_nothing_is_left_alone(
    tmp_path: Path, modes: list[str], inputs: dict[str, Any], colour: str
) -> None:
    async with ampel(tmp_path, modes, keep_green=False, **inputs) as (hass, lamp):
        await show(hass, "green", colour, "green")
        assert lamp.did == []


async def test_several_lamps_at_once(tmp_path: Path) -> None:
    """A colour lamp in use, a white one that is off, one without an answer."""
    spot, gone = "light.spot", "light.weg"
    async with ampel(tmp_path, lamp=[LAMP, spot, gone], keep_green=False) as (
        hass,
        _lamp,
    ):
        did: list[tuple[str, str]] = []

        async def serve(call: ServiceCall) -> None:
            ids = call.data["entity_id"]
            for entity_id in [ids] if isinstance(ids, str) else ids:
                old = hass.states.get(entity_id)
                assert old is not None
                did.append((entity_id, call.service))
                hass.states.async_set(
                    entity_id,
                    call.service.removeprefix("turn_"),
                    {
                        "supported_color_modes": old.attributes[
                            "supported_color_modes"
                        ],
                        "color_mode": "xy",
                        **{k: v for k, v in call.data.items() if k != "entity_id"},
                    },
                )

        for service in ("turn_on", "turn_off"):
            hass.services.async_register("light", service, serve)
        hass.states.async_set(spot, "off", {"supported_color_modes": ["brightness"]})
        hass.states.async_set(gone, "unavailable")
        await show(hass, "green", "red")
        assert did == [(LAMP, "turn_on"), (spot, "turn_on")]
        assert scenes(hass) == 2
        # the third one comes back during the trouble
        hass.states.async_set(gone, "off", {"supported_color_modes": COLOUR})
        await hass.async_block_till_done()
        # those that changed just now are told once more, which changes nothing
        assert (gone, "turn_on") in did[2:]
        assert {service for _, service in did[2:]} == {"turn_on"}
        await show(hass, "green")
        assert hass.states.get(LAMP).attributes["color_temp_kelvin"] == 2700
        assert hass.states.get(spot).state == "off"
        assert hass.states.get(gone).state == "off"
        assert scenes(hass) == 0


@pytest.mark.parametrize(("come_back", "again"), [(True, [(GREEN, 60)]), (False, [])])
async def test_a_lamp_that_switches_itself_off(
    tmp_path: Path, come_back: bool, again: list[Any]
) -> None:
    async with ampel(tmp_path, come_back=come_back) as (hass, lamp):
        await show(hass, "green")
        lamp.did.clear()
        lamp.set("off")
        await asyncio.sleep(0.15)
        await hass.async_block_till_done()
        assert lamp.did == again


async def test_no_loop_while_there_is_nothing_to_show(tmp_path: Path) -> None:
    async with ampel(tmp_path, ["onoff"], come_back=True) as (hass, lamp):
        await show(hass, "green", "green")
        await asyncio.sleep(0.3)
        await hass.async_block_till_done()
        assert len(lamp.did) <= 2


@pytest.mark.parametrize("before", ["on", "unavailable"])
async def test_lamps_that_go_off_or_come_back_together(
    tmp_path: Path, before: str
) -> None:
    """One script switches all LEDs off, or one router brings them all back."""
    leds = [f"light.led_{n}" for n in range(4)]
    async with ampel(tmp_path, lamp=leds, come_back=before == "on") as (hass, _lamp):
        lit: set[str] = set()

        async def serve(call: ServiceCall) -> None:
            await asyncio.sleep(0.01)  # a real lamp takes a moment
            ids = call.data["entity_id"]
            lit.update([ids] if isinstance(ids, str) else ids)

        hass.services.async_register("light", "turn_on", serve)
        for led in leds:
            hass.states.async_set(led, before, {"supported_color_modes": COLOUR})
        await show(hass, "red")
        lit.clear()
        for led in leds:
            hass.states.async_set(led, "off", {"supported_color_modes": COLOUR})
        await asyncio.sleep(0.4)
        await hass.async_block_till_done()
        assert lit == set(leds)


async def test_something_else_uses_the_lamp(tmp_path: Path) -> None:
    """With a condition the network light keeps its hands off, then takes over."""
    helper = "input_select.anzeige"
    async with ampel(
        tmp_path,
        come_back=True,
        only_if=[{"condition": "state", "entity_id": helper, "state": "keine"}],
    ) as (hass, lamp):
        hass.states.async_set(helper, "Papier")
        await show(hass, "green", "red")
        assert lamp.did == []
        # the other display ends and switches the lamp off
        hass.states.async_set(helper, "keine")
        lamp.set("off")
        await asyncio.sleep(0.15)
        await hass.async_block_till_done()
        assert lamp.did == [(RED, 60)]
