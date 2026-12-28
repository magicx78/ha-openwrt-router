"""The list of changes and the way back (change_log, change_views)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_testkit import FakeEntry, MemoryStore, make_hass
from homeassistant.components.http import (
    KEY_AUTHENTICATED,
    KEY_HASS,
    KEY_HASS_USER,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError
from test_night_rest import GUEST, radio, world  # noqa: F401 - the fixture

from custom_components.openwrt_router import change_log as cl
from custom_components.openwrt_router import change_views as cv
from custom_components.openwrt_router import wifi_tune_engine as te
from custom_components.openwrt_router.change_log import Change
from custom_components.openwrt_router.heal_guard import (
    ManualAction,
    async_manual_action,
)

BOSS = "user-boss"


class World:
    """Two routers whose settings are a dict, and the list."""

    def __init__(self) -> None:
        self.hass = make_hass()
        self.now = 1_000_000.0
        self.store = MemoryStore()
        self.truth: dict[tuple[str, str], Any] = {}
        self.asked = 0
        self.fail: Exception | None = None
        self.entries = [
            FakeEntry("gw", title="Gateway"),
            FakeEntry("ap", title="AP Keller"),
        ]
        for entry in self.entries:
            entry.domain = cl.DOMAIN
            entry.state = ConfigEntryState.LOADED
        self.hass.config_entries.async_get_entry = lambda i: next(
            (e for e in self.entries if e.entry_id == i), None
        )
        self.hass.auth.async_get_user = AsyncMock(
            return_value=SimpleNamespace(name="Erika")
        )
        self.restart()

    def restart(self) -> None:
        self.log = cl.ChangeLog(self.hass, store=self.store, clock=lambda: self.now)
        self.hass.data[cl.DATA_KEY] = self.log
        cl.async_register_undo(
            self.hass, "rule", state=self.state, undo=self.undo, asks_router=False
        )

    async def state(self, _hass: Any, item: cl.Item) -> Any:
        self.asked += 1
        value = self.truth.get((item.entry_id, item.ref))
        if isinstance(value, Exception):
            raise value
        return value

    async def undo(self, _hass: Any, item: cl.Item, context: Context) -> None:
        if self.fail is not None:
            raise self.fail
        await self.write(item.entry_id, item.ref, item.before, context, item.name)

    async def write(
        self,
        entry_id: str,
        ref: str,
        value: Any,
        context: Context | None = None,
        name: str = "Drucker",
        **more: Any,
    ) -> None:
        """As a module does it: through the guard, noted before the write."""
        async with async_manual_action(
            self.hass, entry_id, ManualAction.PORT_OPEN, "firewall", context
        ) as outcome:
            before = self.truth.get((entry_id, ref))
            outcome.note(Change("rule", ref, name, before, value, **more))
            if value == "refused":
                outcome.failed()
                return
            self.truth[(entry_id, ref)] = value

    async def rows(self) -> list[dict[str, Any]]:
        return await self.log.async_rows()

    async def row(self) -> dict[str, Any]:
        return (await self.rows())[0]

    def later(self) -> None:
        self.now += cl.FRESH_S + 1


@pytest.fixture
def w() -> World:
    return World()


def by(user: str | None = BOSS) -> Context:
    return Context(user_id=user)


# --- the list ----------------------------------------------------------------------


async def test_a_change_is_taken_back_and_put_in_again(w: World) -> None:
    await w.write("gw", "r1", "open", by())
    row = await w.row()
    assert (row["status"], row["user"], row["routers"]) == (
        "undoable",
        "Erika",
        ["Gateway"],
    )
    assert (row["before"], row["after"], row["name"]) == (None, "open", "Drucker")

    await w.log.async_undo(row["id"], by(), confirmed=True)
    assert w.truth[("gw", "r1")] is None
    undo, first = await w.rows()
    assert (undo["undo_of"], undo["status"]) == (row["id"], "undoable")
    assert first["status"] == "back" and first["undone_at"] == undo["ts"]

    assert first["redo"] == undo["id"]
    await w.log.async_undo(first["redo"], by(), confirmed=True)
    assert w.truth[("gw", "r1")] == "open"
    # and once more, at the row of the change itself: "Einfach" shows only that
    first = (await w.rows())[-1]
    assert (first["id"], first["status"]) == (row["id"], "undoable")
    await w.log.async_undo(first["id"], by(), confirmed=True)
    first = (await w.rows())[-1]
    assert w.truth[("gw", "r1")] is None
    assert first["status"] == "back" and first["redo"] == (await w.rows())[0]["id"]


async def test_only_the_newest_change_of_a_thing_can_be_taken_back(w: World) -> None:
    await w.write("gw", "r1", "a")
    await w.write("gw", "r1", "b")
    await w.write("gw", "r2", "a", name="Kamera")
    assert [r["status"] for r in await w.rows()] == [
        "undoable",
        "undoable",
        "superseded",
    ]
    old = (await w.rows())[-1]
    with pytest.raises(cl.ChangeError) as err:
        await w.log.async_undo(old["id"], by(), confirmed=True)
    assert err.value.code == "is_superseded"
    assert w.truth[("gw", "r1")] == "b"


async def test_changes_of_one_thing_go_back_one_after_the_other(w: World) -> None:
    for value in ("a", "b", "c"):
        await w.write("gw", "r1", value)
    c, b, a = await w.rows()
    for row, value in ((c, "b"), (b, "a"), (a, None)):
        await w.log.async_undo(row["id"], by(), confirmed=True)
        assert w.truth[("gw", "r1")] == value
    first = next(r for r in await w.rows() if r["id"] == a["id"])
    assert first["status"] == "back" and first["redo"]
    # a fingerprint of a whole file is no key
    await w.write("gw", "config", "sha256:" + "0a" * 16)
    assert (await w.row())["status"] == "undoable"


async def test_changed_elsewhere_or_already_back_is_said(w: World) -> None:
    await w.write("gw", "r1", "a")
    w.later()
    w.truth[("gw", "r1")] = "by hand"
    assert (await w.row())["status"] == "changed"
    w.truth[("gw", "r1")] = None
    assert (await w.row())["status"] == "back"
    w.truth[("gw", "r1")] = cl.ChangeUnknownError()
    assert (await w.row())["status"] == "unknown"
    w.truth[("gw", "r1")] = OSError("secret text")
    assert (await w.row())["status"] == "unknown"
    w.entries[0].state = ConfigEntryState.SETUP_RETRY
    assert (await w.row())["status"] == "offline"


async def test_right_after_a_write_the_old_poll_does_not_count(w: World) -> None:
    await w.write("gw", "r1", "a")
    w.truth[("gw", "r1")] = None  # what the last poll still shows
    assert (await w.row())["status"] == "undoable"
    w.later()
    assert (await w.row())["status"] == "back"


async def test_off_and_on_within_one_poll_are_two_changes(w: World) -> None:
    """Found on real OpenWrt: the switch still said "on" from the last poll."""

    def note(after: bool, polled: bool) -> cl.Item | None:
        change = Change("wifi", "s1", "Gast", polled, after)
        return w.log.record("gw", "wifi", change, by())

    off = note(False, polled=True)
    back = note(True, polled=True)
    assert off is not None and back is not None
    assert (back.before, back.after) == (False, True)
    assert note(True, polled=True) is None  # on while on
    w.later()
    again = note(True, polled=False)  # switched off at the router meanwhile
    assert again is not None and again.before is False


async def test_the_list_asks_no_router(w: World) -> None:
    cl.async_register_undo(w.hass, "rule", state=w.state, undo=w.undo)
    await w.write("gw", "r1", "a")
    w.later()
    w.truth[("gw", "r1")] = "by hand"
    row = await w.row()
    assert (row["status"], w.asked) == ("undoable", 0)
    # taking it back does ask, and then does not overwrite
    with pytest.raises(cl.ChangeError) as err:
        await w.log.async_undo(row["id"], by(), confirmed=True)
    assert err.value.code == "is_changed"
    assert w.truth[("gw", "r1")] == "by hand"


async def test_a_write_without_a_note_is_listed_as_final(w: World) -> None:
    async with async_manual_action(
        w.hass, "gw", ManualAction.ROUTER_REBOOT, "system", by()
    ):
        pass
    row = await w.row()
    assert (row["kind"], row["status"]) == ("router.reboot", "final")
    with pytest.raises(cl.ChangeError):
        await w.log.async_undo(row["id"], by(), confirmed=True)


async def test_nothing_changed_is_no_row(w: World) -> None:
    await w.write("gw", "r1", None)
    with pytest.raises(OSError):
        async with async_manual_action(
            w.hass, "gw", ManualAction.ROUTER_REBOOT, "system", by()
        ):
            raise OSError
    assert await w.rows() == []


async def test_a_write_nobody_confirmed_is_said_once(w: World) -> None:
    for _ in range(3):
        await w.write("gw", "r1", "refused")
    row = (await w.rows())[0]
    assert len(w.log.items) == 1
    # the router did not do it: nothing to take back
    assert (row["ok"], row["status"]) == (False, "back")
    w.later()
    w.truth[("gw", "r1")] = "refused"  # it did, only the answer was lost
    assert (await w.row())["status"] == "undoable"


async def test_one_press_on_several_routers_is_one_row(w: World) -> None:
    together = by()
    await w.write("gw", "r1", "a", together)
    await w.write("ap", "r7", "a", together)
    await w.write("ap", "r8", "a", together, name="Kamera")
    await w.write("gw", "r1", "b", by())
    rows = await w.rows()
    assert [r["routers"] for r in rows] == [
        ["Gateway"],
        ["AP Keller"],
        ["AP Keller", "Gateway"],
    ]
    # one of the two was changed again: the other one can still go back
    assert rows[-1]["status"] == "undoable"
    await w.log.async_undo(rows[-1]["id"], by(), confirmed=True)
    assert w.truth[("ap", "r7")] is None and w.truth[("gw", "r1")] == "b"


async def test_a_named_group_is_one_row_with_other_values_per_router(w: World) -> None:
    for entry, before, after in (("gw", "sha256:1", "sha256:2"), ("ap", "3", "4")):
        w.truth[(entry, "config")] = before
        await w.write(entry, "config", after, by(), group="press-1")
    await w.write("gw", "config", "5", by(), group="press-2")
    rows = await w.rows()
    assert [r["routers"] for r in rows] == [["Gateway"], ["AP Keller", "Gateway"]]
    await w.log.async_undo(rows[0]["id"], by(), confirmed=True)
    await w.log.async_undo(rows[1]["id"], by(), confirmed=True)
    assert w.truth == {("gw", "config"): "sha256:1", ("ap", "config"): "3"}


async def test_the_master_router_passes_the_way_back_on_itself(w: World) -> None:
    together = by()
    await w.write("gw", "r1", "a", together)
    await w.write("ap", "r7", "a", together, origin=cl.ORIGIN_MASTER)
    row = await w.row()
    context = by()
    await w.log.async_undo(row["id"], context, confirmed=True)
    assert w.truth[("gw", "r1")] is None
    assert w.truth[("ap", "r7")] == "a"  # the follow controller does that one
    await w.write("ap", "r7", None, context, origin=cl.ORIGIN_MASTER)
    undo = await w.row()
    assert undo["undo_of"] == row["id"]
    assert undo["routers"] == ["AP Keller", "Gateway"]


async def test_no_secret_is_kept(w: World) -> None:
    key = "yAnz5TF+lXXJte14tji3zlMNq+hd2rYUIgJBgB3fBmk="
    await w.write("gw", "r1", {"password": "hunter2"})
    await w.write("gw", "r2", {"value": [key]})
    await w.write("gw", "r3", "x", detail={"peer": key})
    kept = repr(w.log.items) + repr(await w.rows())
    assert "hunter2" not in kept and key not in kept
    assert {r["status"] for r in await w.rows()} == {"final"}


async def test_the_list_survives_a_restart_and_does_not_grow_forever(w: World) -> None:
    await w.write("gw", "r1", "a", by())
    for n in range(cl.KEEP_AUTOMATIC + 30):
        await w.write("gw", "wifi", n, origin=cl.ORIGIN_NIGHT_REST)
    w.restart()
    await w.log.async_load()
    assert len(w.log.items) == cl.KEEP_AUTOMATIC + 1
    assert (await w.rows())[-1]["status"] == "undoable"  # the person's is still there
    for n in range(cl.KEEP + 30):
        await w.write("gw", "r2", n)
    assert len(w.log.items) == cl.KEEP
    w.now += cl.KEEP_S + 1
    await w.write("gw", "r3", "a")
    assert len(w.log.items) == 1
    w.log.forget_router("gw")
    assert w.log.items == []


@pytest.mark.parametrize(
    "raw", [None, [], {"items": 3}, {"items": [None, {}, {"id": 1}]}]
)
async def test_a_broken_store_is_an_empty_list(w: World, raw: Any) -> None:
    w.store.async_load = AsyncMock(return_value=raw)  # type: ignore[method-assign]
    await w.log.async_load()
    assert await w.rows() == []


async def test_a_bug_in_the_list_never_breaks_a_write(w: World) -> None:
    with patch.object(w.log, "record", side_effect=RuntimeError):
        await w.write("gw", "r1", "a")
    assert w.truth[("gw", "r1")] == "a"
    del w.hass.data[cl.DATA_KEY]
    await w.write("gw", "r1", "b")
    assert w.truth[("gw", "r1")] == "b"


async def test_two_at_a_time_and_a_failure(w: World) -> None:
    await w.write("gw", "r1", "a")
    row = await w.row()
    with pytest.raises(cl.ChangeError) as err:
        await w.log.async_undo(row["id"], by())
    assert err.value.code == "confirm_required"
    w.fail = HomeAssistantError(translation_domain="x", translation_key="nope")
    with pytest.raises(HomeAssistantError):
        await w.log.async_undo(row["id"], by(), confirmed=True)
    assert (await w.row())["status"] == "undoable"
    async with w.log._lock:
        with pytest.raises(cl.ChangeError) as err:
            await w.log.async_undo(row["id"], by(), confirmed=True)
    assert err.value.code == "busy"
    with pytest.raises(cl.ChangeError) as err:
        await w.log.async_undo("gone", by(), confirmed=True)
    assert err.value.code == "not_found"


# --- switches ----------------------------------------------------------------------


async def test_a_switch_goes_back_through_its_entity(w: World) -> None:
    states = {"switch.gast": SimpleNamespace(state="off")}
    w.hass.states.get = states.get
    w.hass.services.async_call = AsyncMock()
    with (
        patch.object(cl, "async_register_undo", cl.async_register_undo),
        patch.object(cv, "async_register_change_views"),
        patch.object(cl, "Store", lambda *_: MemoryStore()),
        patch(
            "custom_components.openwrt_router.remote_entities.switch_entity_id",
            lambda _h, uid: "switch.gast" if uid == "gw_wifi_ssid_g" else None,
        ),
    ):
        del w.hass.data[cl.DATA_KEY]
        await cl.async_setup_changes(w.hass)
        log = w.log = w.hass.data[cl.DATA_KEY]
        log._clock = lambda: w.now
        change = cl.switched(cl.KIND_WIFI, cl.wifi_uid("gw", "g"), "Gast", False)
        cl.async_record_change(w.hass, "gw", "wifi.disable", change, by())
        gone = cl.switched(cl.KIND_PORT, "gw_remote_port_x", "NAS", False)
        cl.async_record_change(w.hass, "gw", "port.close", gone, by())
        w.later()
        port, wifi = await w.rows()
        assert (port["status"], port["confirm"]) == ("unknown", True)
        assert (wifi["status"], wifi["confirm"]) == ("undoable", False)
        context = by()
        await log.async_undo(wifi["id"], context)
        w.hass.services.async_call.assert_awaited_once_with(
            "switch",
            "turn_on",
            {"entity_id": "switch.gast"},
            blocking=True,
            context=context,
        )
        states["switch.gast"].state = "unavailable"
        assert (await w.rows())[1]["status"] == "unknown"


async def test_night_rest_and_followers_write_the_list(world: Any) -> None:  # noqa: F811
    log = cl.ChangeLog(world.hass, store=MemoryStore())
    world.hass.data[cl.DATA_KEY] = log
    world.router("gw", radio("g"), radio("g5", band="5g"))
    world.router("ap", radio("g"))
    await world.start(GUEST)
    await world.go(23)
    await world.go(6)
    assert {i.origin for i in log.items} == {cl.ORIGIN_NIGHT_REST}
    assert len(log.items) == 6
    assert len({i.group for i in log.items}) == 2  # one row for off, one for on
    assert log.items[0].ref == "gw_wifi_ssid_g"
    assert (log.items[0].before, log.items[0].after) == (True, False)


# --- channel and width ----------------------------------------------------------------


async def test_a_channel_goes_back_and_only_from_what_was_set(w: World) -> None:
    channel = {"now": 1}

    async def read(self: te.RouterWriter, entry_id: str, phy: str) -> int:
        self._seen[(entry_id, phy)] = channel["now"]
        self._width[(entry_id, phy)] = 80
        return channel["now"]

    async def write(_api: Any, section: str, value: int) -> bool:
        assert section == "radio0"
        channel["now"] = value
        return True

    async def section(*_: Any) -> str:
        return "radio0"

    w.entries[0].runtime_data = SimpleNamespace(api=MagicMock(), coordinator=None)
    with (
        patch.object(te.RouterWriter, "read_channel", read),
        patch.object(te.RouterWriter, "_section", section),
        patch("custom_components.openwrt_router.api.async_set_radio_channel", write),
    ):
        writer = te.RouterWriter(w.hass)
        await writer.read_channel("gw", "phy0")
        assert await writer.set_channel("gw", "phy0", 11)
        [item] = w.log.items
        assert (item.kind, item.before, item.after) == ("wifi.channel", 1, 11)
        assert item.origin == cl.ORIGIN_TUNING
        await te._radio_back(w.hass, item, by())
        assert channel["now"] == 1
        assert w.log.items[-1].origin == cl.ORIGIN_USER
        with pytest.raises(cl.ChangeError) as err:
            await te._radio_back(w.hass, item, by())
        assert err.value.code == "is_changed"


async def test_a_width_goes_back_from_80_to_160(w: World) -> None:
    written = []
    config = [
        {
            "section": "radio1",
            "band": "5g",
            "channel": "36",
            "htmode": "HE80",
            "disabled": "0",
            "link": "0",
        }
    ]

    async def read(self: te.RouterWriter, entry_id: str, phy: str) -> int:
        self._seen[(entry_id, phy)] = 36
        self._width[(entry_id, phy)] = 80
        return 36

    async def write(_api: Any, section: str, htmode: str) -> bool:
        written.append((section, htmode))
        return True

    w.entries[0].runtime_data = SimpleNamespace(api=MagicMock(), coordinator=None)
    base = "custom_components.openwrt_router.api."
    with (
        patch.object(te.RouterWriter, "read_channel", read),
        patch(base + "async_read_radio_sections", AsyncMock(return_value=config)),
        patch(base + "async_set_radio_htmode", write),
    ):
        change = Change("wifi.width", "phy1", before=160, after=80)
        item = w.log.record("gw", "wifi.width", change, None)
        assert item is not None
        await te._radio_back(w.hass, item, by())
        assert written == [("radio1", "HE160")]
        config[0]["link"] = "1"  # now it carries a link between routers
        with pytest.raises(cl.ChangeError):
            await te._radio_back(w.hass, item, by())
        assert len(written) == 1


# --- routes ------------------------------------------------------------------------


@pytest.fixture
async def http(w: World) -> AsyncIterator[Any]:
    user = SimpleNamespace(id=BOSS, is_admin=True)

    @web.middleware
    async def auth(request: web.Request, handler: Any) -> Any:
        request[KEY_AUTHENTICATED] = True
        request[KEY_HASS_USER] = user
        return await handler(request)

    app = web.Application(middlewares=[auth])
    app[KEY_HASS] = w.hass
    w.hass.is_stopping = False
    w.hass.http.register_view = lambda view: view.register(w.hass, app, app.router)
    cv.async_register_change_views(w.hass)
    async with TestClient(TestServer(app)) as client:
        client.user = user  # type: ignore[attr-defined]
        yield client


async def test_routes(w: World, http: Any) -> None:
    await w.write("gw", "r1", "a", by())
    answer = await http.get(cv.URL)
    assert answer.status == 200 and answer.headers["Cache-Control"] == "no-store"
    [row] = (await answer.json())["changes"]
    body = {"id": row["id"]}
    answer = await http.post(cv.URL + "/undo", json=body)
    assert answer.status == 409
    assert (await answer.json())["code"] == "confirm_required"
    w.fail = HomeAssistantError(translation_domain="x", translation_key="tunnel_in_use")
    answer = await http.post(cv.URL + "/undo", json={**body, "confirmed": True})
    assert (await answer.json())["code"] == "tunnel_in_use"
    w.fail = RuntimeError("router text")
    answer = await http.post(cv.URL + "/undo", json={**body, "confirmed": True})
    assert answer.status == 500 and "router text" not in await answer.text()
    w.fail = None
    answer = await http.post(cv.URL + "/undo", json={**body, "confirmed": True})
    assert answer.status == 200
    assert (await answer.json())["changes"][1]["status"] == "back"
    for bad in ({}, {"id": 3}, {"id": "x", "confirmed": "yes"}, {"id": "x", "y": 1}):
        assert (await http.post(cv.URL + "/undo", json=bad)).status == 400


async def test_only_administrators(w: World, http: Any) -> None:
    http.user.is_admin = False
    assert (await http.get(cv.URL)).status == 403
    assert (await http.post(cv.URL + "/undo", json={"id": "x"})).status == 403
    http.user.is_admin = True
    del w.hass.data[cl.DATA_KEY]
    assert (await http.get(cv.URL)).status == 503


async def test_a_slow_router_does_not_block_the_list_forever(w: World) -> None:
    async def never(*_: Any) -> None:
        await asyncio.sleep(3600)

    cl.async_register_undo(w.hass, "rule", state=w.state, undo=never, asks_router=False)
    await w.write("gw", "r1", "a")
    row = await w.row()
    with (
        patch.object(cl, "UNDO_TIMEOUT_S", 0.01),
        pytest.raises(cl.ChangeError) as err,
    ):
        await w.log.async_undo(row["id"], by(), confirmed=True)
    assert err.value.code == "no_answer"
    assert not w.log._lock.locked()
