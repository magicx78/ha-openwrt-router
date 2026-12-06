"""Self-Healing C2-G: what the READING routes tell the tab.

The Self-Healing tab may show a control only when the server says it can
work, so the reading answers say it explicitly (plan 2026-12-06 C2, AK10):

* ``write_path``: a repair can be approved in this build right now (the
  write path is built in AND the delivery latch is open);
  ``write_path_released``: the latch alone; ``release_mode`` follows
  ``write_path``. In overview, settings and plans; read at call time.
* ``viewer``: an administrator, and with a login session (the only token
  type the writing routes accept, E5). A non-admin never reads "admin".
* ``routers[].name``: the router's name (the device's, else the entry
  title), never an address, a dotted host name or the entry's own host;
  only in the administrators' overview.
* ``plan_for`` names ``write_path_not_released`` while the latch is shut.

Same test server as ``test_heal_views_v1530`` (fake auth middleware),
plus the refresh token of the request (``X-Test-Token``).
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_testkit import ADMIN_ID, USER_ID, FakeDisks, FakeEntry, add_users
from homeassistant.components.http import KEY_HASS_REFRESH_TOKEN_ID, KEY_HASS_USER
from homeassistant.helpers.http import KEY_AUTHENTICATED, KEY_HASS
from test_heal_engine_v1530 import (
    E1,
    E2,
    R1,
    R2,
    Clock,
    FakeNI,
    Registry,
    World,
    heal_hass,
    make_entries,
    patched,
)
from test_heal_store_v1530 import disks

from custom_components.openwrt_router import heal_engine as he
from custom_components.openwrt_router import heal_views as hv
from custom_components.openwrt_router.topology_panel import _PANEL_ACCESS_KEY

__all__ = ["disks"]  # fixture used here

OVERVIEW = f"{hv.BASE_URL}/overview"
SETTINGS = f"{hv.BASE_URL}/settings"
PLANS = f"{hv.BASE_URL}/plans"


def _auth(hass: Any) -> Any:
    @web.middleware
    async def middleware(request: web.Request, handler: Any) -> Any:
        user_id = request.headers.get("X-Test-User")
        if user_id:
            request[KEY_AUTHENTICATED] = True
            request[KEY_HASS_USER] = hass.users.get(user_id)
            token = request.headers.get("X-Test-Token")
            if token:
                request[KEY_HASS_REFRESH_TOKEN_ID] = token
        return await handler(request)

    return middleware


class Tokens:
    """Refresh tokens by id, as ``hass.auth`` keeps them."""

    def __init__(self) -> None:
        self.by_id: dict[str, Any] = {}

    def add(self, token_id: str, user_id: str, token_type: str) -> None:
        self.by_id[token_id] = SimpleNamespace(
            id=token_id, user=SimpleNamespace(id=user_id), token_type=token_type
        )

    def get(self, token_id: str) -> Any:
        return self.by_id.get(token_id)


@pytest.fixture
async def world(disks: FakeDisks) -> Any:
    hass = heal_hass(make_entries(E1, E2))
    add_users(hass)
    w = World(hass, Clock(), FakeNI(), Registry({E1: R1, E2: R2}))
    with patched(w.ni, w.registry, w.ticks):
        await w.start()
        yield w
        if w.engine is not None and not w.engine.closed:
            await w.engine.async_stop()


@pytest.fixture
async def client(world: World) -> Any:
    hass = world.hass
    hass.is_stopping = False
    tokens = Tokens()
    tokens.add("t-admin", ADMIN_ID, "normal")
    tokens.add("t-llat", ADMIN_ID, "long_lived_access_token")
    tokens.add("t-user", USER_ID, "normal")
    hass.auth.async_get_refresh_token = tokens.get
    app = web.Application(middlewares=[_auth(hass)])
    app[KEY_HASS] = hass
    for view_class in hv.SELF_HEALING_VIEWS:
        view_class().register(hass, app, app.router)
    async with TestClient(TestServer(app)) as test_client:
        yield test_client


async def _get(
    client: TestClient,
    url: str,
    *,
    user: str = ADMIN_ID,
    token: str | None = "t-admin",
    **params: str,
) -> tuple[int, Any]:
    headers = {"X-Test-User": user}
    if token:
        headers["X-Test-Token"] = token
    resp = await client.get(url, headers=headers, params=params or None)
    return resp.status, json.loads(await resp.text())


# --- the latch -----------------------------------------------------------------------


async def test_a_shut_latch_is_reported_as_no_write_path(
    world: World, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", False)  # the shut latch
    assert he.WRITE_PATH_RELEASED is False  # shut above
    for url in (OVERVIEW, SETTINGS, PLANS):
        status, body = await _get(client, url)
        assert status == 200, url
        assert body["write_path"] is False, url
        assert body["write_path_released"] is False, url
        assert body["release_mode"] == "observe_only", url


async def test_an_open_latch_is_reported_as_open(
    world: World, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", True)
    for url in (OVERVIEW, SETTINGS, PLANS):
        status, body = await _get(client, url)
        assert status == 200, url
        assert body["write_path"] is True, url
        assert body["write_path_released"] is True, url
        assert body["release_mode"] == "approval_only", url


async def test_open_latch_without_a_built_write_path_is_no_write_path(
    world: World, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", True)
    monkeypatch.setattr(he, "WRITE_PATH_AVAILABLE", False)
    _, body = await _get(client, OVERVIEW)
    assert body["write_path"] is False
    assert body["write_path_released"] is True
    assert body["release_mode"] == "observe_only"


async def test_a_non_admin_reads_the_latch_too(
    world: World, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", False)  # the shut latch
    world.hass.data[_PANEL_ACCESS_KEY] = {E1: True}
    status, body = await _get(client, OVERVIEW, user=USER_ID, token="t-user")
    assert status == 200
    assert body["write_path"] is False and body["write_path_released"] is False


# --- who reads ------------------------------------------------------------------------


async def test_viewer_admin_with_a_session(world: World, client: TestClient) -> None:
    _, body = await _get(client, OVERVIEW)
    assert body["viewer"] == {"admin": True, "session": True}


async def test_viewer_admin_with_a_long_lived_token_has_no_session(
    world: World, client: TestClient
) -> None:
    _, body = await _get(client, OVERVIEW, token="t-llat")
    assert body["viewer"] == {"admin": True, "session": False}
    _, body = await _get(client, OVERVIEW, token=None)
    assert body["viewer"] == {"admin": True, "session": False}


async def test_viewer_non_admin(world: World, client: TestClient) -> None:
    world.hass.data[_PANEL_ACCESS_KEY] = {E1: True}
    _, body = await _get(client, OVERVIEW, user=USER_ID, token="t-user")
    assert body["viewer"] == {"admin": False, "session": False}
    assert "routers" not in body


# --- router names ---------------------------------------------------------------------


def _title(world: World, entry_id: str, title: str) -> None:
    world.hass.config_entries.async_get_entry(entry_id).title = title


async def test_router_names_from_the_entry_title(
    world: World, client: TestClient
) -> None:
    _title(world, E1, "AP Wohnzimmer")
    _title(world, E2, "Keller")
    _, body = await _get(client, OVERVIEW)
    names = {r["router_id"]: r["name"] for r in body["routers"]}
    assert names == {R1: "AP Wohnzimmer", R2: "Keller"}


async def test_a_title_made_from_an_id_is_no_name(
    world: World, client: TestClient
) -> None:
    # the test kit's default title is "Router <entry_id>": an id, not a name
    _, body = await _get(client, OVERVIEW)
    assert {r["name"] for r in body["routers"]} == {None}
    _title(world, E1, f"Router {R1}")
    _title(world, E2, R2[:12])
    _, body = await _get(client, OVERVIEW)
    assert {r["name"] for r in body["routers"]} == {None}


@pytest.mark.parametrize(
    ("name", "ids", "plain"),
    [
        ("Router e1", ("e1", "rtr_1"), None),
        ("Router entry_ap3", ("entry_ap3",), None),
        ("Router 01JABCDEF", ("01jabcdef",), None),
        ("rtr_1111", ("x", "rtr_1111"), None),
        ("RTR_1111", ("x", "rtr_11112222"), None),
        ("AP Wohnzimmer", ("01JABCDEF", "rtr_1111"), "AP Wohnzimmer"),
        # a short id only as a whole word: "e1" is not in "Keller"
        ("Keller", ("e1",), "Keller"),
        ("ap3 Garten", ("ap",), "ap3 Garten"),
    ],
)
def test_an_id_derived_name_is_no_name(
    name: str, ids: tuple[str, ...], plain: str | None
) -> None:
    assert hv._plain_name(name, None, ids) == plain


async def test_the_device_name_wins_and_the_user_name_first(
    world: World, client: TestClient
) -> None:
    devices = {
        E1: SimpleNamespace(name_by_user="Wohnzimmer", name="aP1"),
        E2: SimpleNamespace(name_by_user=None, name="aP2"),
    }
    with patch.object(hv, "device_for_entry", lambda _reg, eid: devices.get(eid)):
        _, body = await _get(client, OVERVIEW)
    names = {r["router_id"]: r["name"] for r in body["routers"]}
    assert names == {R1: "Wohnzimmer", R2: "aP2"}


@pytest.mark.parametrize(
    "bad",
    [
        "192.168.1.1",
        "Router 10.0.0.1",
        "fe80::1",
        "aa:bb:cc:dd:ee:ff",
        "router.lan",
        "ap4.example.org",
        "",
        "   ",
        "x" * 65,
        "nul\x00byte",
    ],
)
def test_an_address_like_name_is_never_a_name(bad: str) -> None:
    assert hv._plain_name(bad) is None


def test_the_entry_host_is_never_a_name() -> None:
    assert hv._plain_name("gateway", "gateway") is None
    assert hv._plain_name("Gateway", " gateway ") is None
    assert hv._plain_name("aP4", "gateway") == "aP4"
    assert hv._plain_name("OpenWrt 24.10 Keller") == "OpenWrt 24.10 Keller"
    assert hv._plain_name("  Büro   AP ") == "Büro AP"


async def test_an_address_title_falls_back_to_no_name(
    world: World, client: TestClient
) -> None:
    hass = world.hass
    entry = hass.config_entries.async_get_entry(E1)
    entry.title = "192.168.1.1"
    devices = {E1: SimpleNamespace(name_by_user=None, name="192.168.1.1")}
    with patch.object(hv, "device_for_entry", lambda _reg, eid: devices.get(eid)):
        _, body = await _get(client, OVERVIEW)
    names = {r["router_id"]: r["name"] for r in body["routers"]}
    assert names[R1] is None
    assert "192.168.1.1" not in json.dumps(body)


async def test_a_host_title_is_no_name(world: World, client: TestClient) -> None:
    entry = world.hass.config_entries.async_get_entry(E2)
    entry.title = "gw-host"
    entry.data["host"] = "gw-host"
    _, body = await _get(client, OVERVIEW)
    names = {r["router_id"]: r["name"] for r in body["routers"]}
    assert names[R2] is None


async def test_a_router_without_an_entry_has_no_name(
    world: World, client: TestClient
) -> None:
    with patch.object(world.engine, "entry_for_router", lambda _rid: None):
        _, body = await _get(client, OVERVIEW)
    assert all(r["name"] is None for r in body["routers"])


def test_router_name_survives_a_broken_registry() -> None:
    hass = SimpleNamespace(
        config_entries=SimpleNamespace(
            async_get_entry=lambda _eid: FakeEntry("e9", title="Keller")
        ),
        data={},
    )
    engine = SimpleNamespace(entry_for_router=lambda _rid: "e9")

    def broken(*_a: Any) -> Any:
        raise RuntimeError("no registry")

    with patch.object(hv, "device_for_entry", broken):
        assert hv.router_name(hass, engine, R1) == "Keller"  # type: ignore[arg-type]
    engine_broken = SimpleNamespace(entry_for_router=broken)
    assert hv.router_name(hass, engine_broken, R1) is None  # type: ignore[arg-type]


async def test_names_are_admin_only(world: World, client: TestClient) -> None:
    _title(world, E1, "AP Wohnzimmer")
    world.hass.data[_PANEL_ACCESS_KEY] = {E1: True}
    _, body = await _get(client, OVERVIEW, user=USER_ID, token="t-user")
    assert "AP Wohnzimmer" not in json.dumps(body)
    _, admin = await _get(client, OVERVIEW)
    assert "AP Wohnzimmer" in json.dumps(admin)


# --- the plan names the latch ---------------------------------------------------------


async def test_the_plan_names_the_shut_latch(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", False)  # the shut latch
    world.open("inc-1")
    engine = world.engine
    record = world.of("inc-1")
    plan = engine.plan_for(record)
    assert he.BLOCK_NOT_RELEASED in plan.blockers
    assert plan.executable is False
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", True)
    plan = engine.plan_for(record)
    assert he.BLOCK_NOT_RELEASED not in plan.blockers


async def test_the_plans_route_names_the_shut_latch(
    world: World, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(he, "WRITE_PATH_RELEASED", False)  # the shut latch
    world.open("inc-1")
    _, body = await _get(client, PLANS)
    assert body["plans"]
    for plan in body["plans"]:
        assert "write_path_not_released" in plan["blockers"]
