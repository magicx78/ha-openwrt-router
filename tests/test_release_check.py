"""Hint on new OpenWrt releases: verdicts, source, schedule, entity."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest
from aiohttp import web
from homeassistant.components.update import UpdateEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from custom_components.openwrt_router import release_api, release_check
from custom_components.openwrt_router import release_monitor as rm
from custom_components.openwrt_router import update as update_platform
from custom_components.openwrt_router.const import OPTION_RELEASE_CHECK
from custom_components.openwrt_router.release_check import (
    ReleaseIndex,
    RouterFacts,
    changelog_url,
    evaluate,
    has_image,
    needed_releases,
    parse_devices,
    parse_index,
    parse_version,
)

PKG = Path(release_check.__file__).parent
INDEX = ReleaseIndex("25.12.7", "24.10.8")
LIST_OLD = {
    "mediatek/filogic": frozenset({"acme_ap-1", "acme_old"}),
    "x86/64": frozenset({"generic"}),
}
LIST_NEW = {
    "mediatek/filogic": frozenset({"acme_ap-1", "acme_new"}),
    "x86/64": frozenset({"generic"}),
}
LISTS = {"25.12.7": LIST_NEW, "24.10.8": LIST_OLD}
VERSIONS = {"stable_version": "25.12.7", "oldstable_version": "24.10.8"}


def info(version: Any = "24.10.5", board: str = "acme,ap-1", **release: Any) -> dict:
    return {
        "board_name": board,
        "release": {
            "distribution": "OpenWrt",
            "version": version,
            "revision": "r28427-6df0e3d02a",
            "target": "mediatek/filogic",
            **release,
        },
    }


def judge(data: Any, index: ReleaseIndex | None = INDEX, lists: Any = LISTS) -> Any:
    return evaluate(RouterFacts.from_router_info(data), index, lists)


# --- versions and payloads ----------------------------------------------------


def test_versions_sort_with_candidates_before_the_final() -> None:
    ordered = ["24.10.8", "25.12.0-rc1", "25.12.0-rc10", "25.12.0", "25.12.7"]
    assert sorted(ordered, key=parse_version) == ordered


@pytest.mark.parametrize(
    "text", [None, 1, "", "SNAPSHOT", "24.10", "24.10-SNAPSHOT", "24.10.5-my", "x"]
)
def test_no_numbered_release(text: Any) -> None:
    assert parse_version(text) is None


def test_index_only_trusts_final_releases() -> None:
    assert parse_index(VERSIONS) == INDEX
    assert parse_index({"stable_version": "25.12.7"}) == ReleaseIndex("25.12.7")
    # an "older" series that is not older is dropped
    assert parse_index({**VERSIONS, "oldstable_version": "25.12.6"}) == ReleaseIndex(
        "25.12.7"
    )
    for bad in (None, [], {}, {"stable_version": "26.06.0-rc1"}):
        assert parse_index(bad) is None


def test_device_list() -> None:
    payload = {
        "profiles": [
            {"id": "a_b", "target": "t/x", "titles": []},
            {"id": "c", "target": "t/x"},
            {"id": 3, "target": "t/x"},
            "junk",
        ]
    }
    assert parse_devices(payload) == {"t/x": frozenset({"a_b", "c"})}
    for bad in (None, {}, {"profiles": {}}, {"profiles": []}):
        assert parse_devices(bad) is None


def test_generic_matches_only_as_the_sole_profile() -> None:
    facts = RouterFacts.from_router_info(info(board="some-pc", target="x86/64"))
    assert has_image(facts, LIST_NEW)
    assert not has_image(facts, {"x86/64": frozenset({"generic", "other"})})


# --- verdicts -----------------------------------------------------------------


def test_older_in_a_maintained_series() -> None:
    got = judge(info("24.10.5"))
    assert (got.status, got.latest, got.reason) == ("outdated", "24.10.8", None)
    assert got.series_maintained is True and got.newer_series == "25.12.7"


def test_newest_of_the_older_series_is_current_with_a_note() -> None:
    got = judge(info("24.10.8"))
    assert (got.status, got.latest) == ("current", "24.10.8")
    assert got.newer_series == "25.12.7"


def test_newest_overall() -> None:
    got = judge(info("25.12.7"))
    assert (got.status, got.latest, got.newer_series) == ("current", "25.12.7", None)


def test_release_candidate_is_behind_the_final() -> None:
    assert judge(info("25.12.0-rc2")).latest == "25.12.7"


def test_series_without_updates_points_to_the_newest_with_an_image() -> None:
    got = judge(info("22.03.5"))
    assert (got.status, got.latest) == ("outdated", "25.12.7")
    assert got.series_maintained is False
    assert judge(info("22.03.5", board="acme,old")).latest == "24.10.8"


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        ({}, "no_router_data"),
        (None, "no_router_data"),
        (info("SNAPSHOT"), "snapshot"),
        (info("24.10-SNAPSHOT"), "snapshot"),
        (info("my build"), "version_unclear"),
        (info(distribution="Vendor"), "custom_build"),
        (info(distribution=""), "version_unclear"),
        (info(revision=""), "version_unclear"),
        (info(revision="r28427+3-6df0e3d02a"), "custom_build"),
        (info(revision="unknown"), "custom_build"),
        (info("26.06.0"), "newer_than_source"),
        (info("25.12.9"), "newer_than_source"),
        (info(board="acme,unlisted"), "device_not_listed"),
        (info("22.03.5", board="acme,unlisted"), "device_not_listed"),
        (info(target="other/target"), "device_not_listed"),
    ],
)
def test_unknown_and_never_current(data: Any, reason: str) -> None:
    got = judge(data)
    assert (got.status, got.reason, got.latest) == ("unknown", reason, None)


def test_missing_source_is_unknown() -> None:
    assert judge(info(), None).reason == "source_unavailable"
    assert judge(info("24.10.8"), None).status == "unknown"
    assert judge(info("24.10.5"), INDEX, {}).reason == "source_unavailable"
    # one of two lists read, device not in it: still open
    got = judge(info("22.03.5", board="acme,old"), INDEX, {"25.12.7": LIST_NEW})
    assert got.reason == "source_unavailable"


def test_needed_lists() -> None:
    def need(version: str) -> tuple[str, ...]:
        return needed_releases(RouterFacts.from_router_info(info(version)), INDEX)

    assert need("24.10.5") == ("25.12.7", "24.10.8")
    assert need("24.10.8") == ("25.12.7",)
    assert need("25.12.7") == () == need("SNAPSHOT")


def test_changelog_url() -> None:
    assert (
        changelog_url("25.12.7")
        == "https://openwrt.org/releases/25.12/changelog-25.12.7"
    )
    assert changelog_url(None) is None is changelog_url("25.12.0-rc1")


# --- source -------------------------------------------------------------------


@pytest.fixture
async def server():
    """A local stand-in for downloads.openwrt.org."""
    seen: list[web.Request] = []
    state = SimpleNamespace(seen=seen, status=200, body=json.dumps(VERSIONS))

    async def answer(request: web.Request) -> web.Response:
        seen.append(request)
        if request.headers.get("If-None-Match") == '"e1"':
            return web.Response(status=304)
        headers = {"ETag": '"e1"'}
        if state.status == 302:
            headers["Location"] = "http://192.0.2.1/"
        return web.Response(status=state.status, text=state.body, headers=headers)

    app = web.Application()
    app.router.add_route("*", "/{tail:.*}", answer)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    with patch.object(release_api, "BASE_URL", f"http://127.0.0.1:{port}"):
        yield state
    await runner.cleanup()


@pytest.mark.asyncio
async def test_request_carries_nothing_about_the_user(server) -> None:
    async with aiohttp.ClientSession(
        headers={"User-Agent": "HomeAssistant/2026.12"}
    ) as session:
        first = await release_api.async_fetch_index(session)
        again = await release_api.async_fetch_index(session, first.etag)
        await release_api.async_fetch_devices(session, "25.12.7")
    assert first.payload == VERSIONS and again.payload is None
    paths = [r.path_qs for r in server.seen]
    assert paths == ["/.versions.json"] * 2 + ["/releases/25.12.7/.overview.json"]
    allowed = {"Host", "User-Agent", "Accept", "Accept-Encoding", "If-None-Match"}
    for request in server.seen:
        assert request.method == "GET"
        assert set(request.headers) <= allowed
        assert request.headers["User-Agent"] == "openwrt-release-check"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "body"), [(500, "{}"), (302, ""), (200, "<html>"), (200, "x" * 99)]
)
async def test_bad_answers_are_one_error(server, status: int, body: str) -> None:
    server.status, server.body = status, body
    with patch.object(release_api, "_MAX_BYTES", 50):
        async with aiohttp.ClientSession() as session:
            with pytest.raises(release_api.ReleaseSourceError):
                await release_api.async_fetch_index(session)
    assert len(server.seen) == 1


@pytest.mark.asyncio
async def test_release_number_is_checked_before_it_enters_the_url() -> None:
    with pytest.raises(release_api.ReleaseSourceError):
        await release_api.async_fetch_devices(MagicMock(), "../x")


# --- monitor ------------------------------------------------------------------


class Fleet:
    """A monitor with fake routers, a fake clock and a fake source."""

    def __init__(self, stored: dict | None = None) -> None:
        self.now = 1_800_000_000.0
        self.tasks: list[Any] = []
        self.issues: dict[str, dict] = {}
        self.stored = stored
        self.index: Any = release_api.Fetched(VERSIONS, '"i"')
        self.devices: Any = lambda release, etag: release_api.Fetched(
            {
                "profiles": [
                    {"id": i, "target": t}
                    for t, ids in LISTS[release].items()
                    for i in ids
                ]
            },
            f'"{release}"',
        )
        self.calls: list[tuple] = []
        self.hass = MagicMock()
        self.hass.data = {}
        self.hass.async_create_background_task = lambda coro, name: self.tasks.append(
            coro
        )
        store = MagicMock()
        store.async_load = AsyncMock(side_effect=lambda: self.stored)
        store.async_save = AsyncMock(side_effect=self._save)
        with patch.object(rm, "Store", MagicMock(return_value=store)):
            self.monitor = rm.async_get_release_monitor(self.hass)

    async def _save(self, data: dict) -> None:
        self.stored = json.loads(json.dumps(data))

    def add(self, name: str, data: dict, **options: Any) -> tuple[Any, Any]:
        entry = SimpleNamespace(entry_id=name, title=name, options=options, data={})
        coordinator = MagicMock(router_info=data, last_update_success=True)
        remove = self.monitor.register(entry, coordinator)
        return SimpleNamespace(entry=entry, coordinator=coordinator), remove

    async def _index(self, session: Any, etag: str | None = None) -> Any:
        self.calls.append(("index", etag))
        if isinstance(self.index, Exception):
            raise self.index
        return self.index

    async def _devices(self, session: Any, release: str, etag: str | None) -> Any:
        self.calls.append((release, etag))
        got = self.devices(release, etag)
        if isinstance(got, Exception):
            raise got
        return got

    async def poll(
        self, later: float = 0, real: dict[str, Any] | None = None
    ) -> list[tuple]:
        """One poll after ``later`` seconds; the requests it caused."""
        self.now += later
        self.calls = []

        def raise_issue(hass, issue_id, key, severity, placeholders):
            self.issues[issue_id] = placeholders

        def clear(hass, issue_id):
            self.issues.pop(issue_id, None)

        real = real or {"raise_issue": raise_issue, "clear": clear}
        with (
            patch.object(rm.dt_util, "utcnow", self._utcnow),
            patch.object(rm, "async_fetch_index", self._index),
            patch.object(rm, "async_fetch_devices", self._devices),
            patch.object(rm, "async_get_clientsession", MagicMock()),
            patch.object(rm, "async_raise_issue", real["raise_issue"]),
            patch.object(rm, "async_clear_issue", real["clear"]),
        ):
            self.monitor.async_poll()
            while self.tasks:
                await self.tasks.pop(0)
        return self.calls

    def _utcnow(self) -> Any:
        return rm.dt_util.utc_from_timestamp(self.now)

    def verdict(self, data: dict) -> Any:
        with patch.object(rm.dt_util, "utcnow", self._utcnow):
            return self.monitor.verdict(data)


ERROR = release_api.ReleaseSourceError("HTTP 500")
DAY = rm.INTERVAL_S + rm._JITTER_S


@pytest.mark.asyncio
async def test_one_check_a_day_for_the_whole_fleet() -> None:
    fleet = Fleet()
    fleet.add("a", info("24.10.5"))
    fleet.add("b", info("24.10.8"))
    assert await fleet.poll() == [
        ("index", None),
        ("25.12.7", None),
        ("24.10.8", None),
    ]
    assert await fleet.poll(60) == []
    assert await fleet.poll(23 * 3600) == []
    # the lists hold every device: only the small file is asked for again
    assert await fleet.poll(DAY) == [("index", '"i"')]


@pytest.mark.asyncio
async def test_restart_uses_the_stored_answer() -> None:
    fleet = Fleet()
    fleet.add("a", info())
    await fleet.poll()
    again = Fleet(fleet.stored)
    again.add("a", info())
    assert await again.poll(60) == []
    assert again.verdict(info()).latest == "24.10.8"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "stored", [{"x": 1}, {**VERSIONS, "devices": None}, {**VERSIONS, "devices": {}}]
)
async def test_broken_cache_is_asked_for_again(stored: dict) -> None:
    fleet = Fleet(stored)
    fleet.add("a", info())
    assert len(await fleet.poll()) == 3


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("data", "options"),
    [(info(), {OPTION_RELEASE_CHECK: False}), (info("SNAPSHOT"), {}), ({}, {})],
)
async def test_no_request_without_a_router_to_compare(data, options) -> None:
    fleet = Fleet()
    fleet.add("a", data, **options)
    assert await fleet.poll() == []


@pytest.mark.asyncio
async def test_source_down_is_unknown_and_retried_after_six_hours() -> None:
    fleet = Fleet()
    fleet.add("a", info("24.10.8"))
    fleet.index = ERROR
    assert await fleet.poll() == [("index", None)]
    assert fleet.verdict(info("24.10.8")).reason == "source_unavailable"
    assert await fleet.poll(3600) == []
    assert await fleet.poll(rm.RETRY_S) == [("index", None)]


@pytest.mark.asyncio
async def test_an_old_answer_stops_counting() -> None:
    fleet = Fleet()
    fleet.add("a", info("24.10.8"))
    await fleet.poll()
    fleet.index = ERROR
    await fleet.poll(DAY)
    assert fleet.verdict(info("24.10.8")).status == "current"
    await fleet.poll(rm.MAX_AGE_S)
    assert fleet.verdict(info("24.10.8")).reason == "source_unavailable"
    # a clock set back does not revive it either
    fleet.now -= 30 * 24 * 3600
    assert fleet.verdict(info("24.10.8")).status == "unknown"


@pytest.mark.asyncio
async def test_missing_device_list_is_retried() -> None:
    fleet = Fleet()
    fleet.add("a", info("24.10.5"))
    good, fleet.devices = fleet.devices, lambda release, etag: ERROR
    await fleet.poll()
    assert fleet.verdict(info()).reason == "source_unavailable"
    fleet.devices = good
    assert len(await fleet.poll(rm.RETRY_S)) == 3
    assert fleet.verdict(info()).status == "outdated"


@pytest.mark.asyncio
async def test_list_is_rechecked_while_a_device_is_missing() -> None:
    fleet = Fleet()
    fleet.add("a", info("24.10.8", board="acme,old"))
    await fleet.poll()
    assert await fleet.poll(DAY) == [("index", '"i"'), ("25.12.7", '"25.12.7"')]


@pytest.mark.asyncio
async def test_repairs_hint_per_release_names_the_routers() -> None:
    fleet = Fleet()
    a, _ = fleet.add("a", info("24.10.5"))
    b, _ = fleet.add("b", info("24.10.4"))
    fleet.add("c", info("24.10.8"))
    fleet.add("d", info("24.10.1"), **{OPTION_RELEASE_CHECK: False})
    await fleet.poll()
    assert list(fleet.issues) == ["openwrt_outdated_24.10.8"]
    hint = fleet.issues["openwrt_outdated_24.10.8"]
    assert hint["routers"] == "- a: 24.10.5\n- b: 24.10.4"
    a.coordinator.router_info = info("24.10.8")
    await fleet.poll(60)
    assert fleet.issues["openwrt_outdated_24.10.8"]["routers"] == "- b: 24.10.4"
    b.entry.options = {OPTION_RELEASE_CHECK: False}
    await fleet.poll(60)
    assert fleet.issues == {}


HINT = "openwrt_outdated_24.10.8"


@pytest.mark.asyncio
async def test_ignored_hint_survives_reload_and_unknown(tmp_path) -> None:
    """Against Home Assistant's real issue registry."""
    hass = HomeAssistant(str(tmp_path))
    try:
        await ir.async_load(hass)
        registry = ir.async_get(hass)
        fleet = Fleet()
        fleet.hass = fleet.monitor._hass = hass
        real = {"raise_issue": rm.async_raise_issue, "clear": rm.async_clear_issue}

        def ignored() -> bool:
            issue = registry.async_get_issue("openwrt_router", HINT)
            return issue is not None and issue.dismissed_version is not None

        with patch.object(
            HomeAssistant,
            "async_create_background_task",
            lambda self, coro, name: fleet.tasks.append(coro),
        ):
            runtime, unload = fleet.add("a", info("24.10.5"))
            await fleet.poll(real=real)
            ir.async_ignore_issue(hass, "openwrt_router", HINT, True)
            assert ignored()
            unload()  # reload of the entry
            assert ignored()
            runtime, unload = fleet.add("a", {})  # not read yet
            await fleet.poll(60, real=real)
            assert ignored()
            runtime.coordinator.router_info = info("24.10.5")
            fleet.index = ERROR  # the answer gets too old
            await fleet.poll(rm.MAX_AGE_S + DAY, real=real)
            assert fleet.verdict(info("24.10.5")).status == "unknown"
            assert ignored()
            # proof: the version changed
            runtime.coordinator.router_info = info("24.10.8")
            await fleet.poll(60, real=real)
            assert registry.async_get_issue("openwrt_router", HINT) is None
    finally:
        await hass.async_stop(force=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("how", ["removed", "disabled"])
async def test_hint_goes_with_the_router(how: str) -> None:
    fleet = Fleet()
    runtime, unload = fleet.add("a", info("24.10.5"))
    await fleet.poll()
    assert list(fleet.issues) == [HINT]
    with patch.object(
        rm, "async_clear_issue", lambda hass, i: fleet.issues.pop(i, None)
    ):
        runtime.entry.disabled_by = "user" if how == "disabled" else None
        unload()
        if how == "removed":
            assert list(fleet.issues) == [HINT]
            fleet.monitor.async_forget("a")
    assert fleet.issues == {}


@pytest.mark.asyncio
async def test_poll_never_raises() -> None:
    fleet = Fleet()
    fleet.add("a", info())

    def refuse(coro: Any, _name: str) -> None:
        coro.close()
        raise RuntimeError

    fleet.hass.async_create_background_task = MagicMock(side_effect=refuse)
    fleet.monitor.async_poll()
    fleet.hass.async_create_background_task.assert_called_once()


# --- entity -------------------------------------------------------------------


@pytest.mark.asyncio
async def test_entity_shows_and_never_installs() -> None:
    fleet = Fleet()
    runtime, _ = fleet.add("a", info("24.10.5"))
    entry = runtime.entry
    entry.runtime_data = runtime
    added: list[Any] = []
    await update_platform.async_setup_entry(fleet.hass, entry, added.extend)
    (entity,) = added
    assert entity.unique_id == "a_openwrt_release"
    assert not entity.supported_features & UpdateEntityFeature.INSTALL

    with patch.object(rm.dt_util, "utcnow", fleet._utcnow):
        assert entity.state is None
        await fleet.poll()
        assert (entity.state, entity.latest_version) == ("on", "24.10.8")
        assert entity.release_url.endswith("changelog-24.10.8")
        assert entity.extra_state_attributes["newer_series_version"] == "25.12.7"
        runtime.coordinator.router_info = info("24.10.8")
        assert entity.state == "off"
        for unclear in (info("SNAPSHOT"), info("24.10.8", revision="r1+1-a"), {}):
            runtime.coordinator.router_info = unclear
            assert entity.state is None
    assert entity.available
    entry.options = {OPTION_RELEASE_CHECK: False}
    assert not entity.available


def test_only_release_api_knows_the_server_and_no_router_is_called() -> None:
    hits = {
        path.name
        for path in PKG.glob("*.py")
        if "downloads.openwrt.org" in path.read_text(encoding="utf-8")
    }
    assert hits == {"release_api.py"}
    for name in ("release_check", "release_api", "release_monitor", "update"):
        tree = ast.parse((PKG / f"{name}.py").read_text(encoding="utf-8"))
        modules = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        assert not modules & {"api", "snmp_api"}, name


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "name", ["strings.json", "translations/en.json", "translations/de.json"]
)
async def test_hint_text_fits_its_placeholders(name: str) -> None:
    """hassfest refuses URLs in the text; every placeholder is filled."""
    fleet = Fleet()
    fleet.add("a", info("24.10.5"))
    await fleet.poll()
    text = json.loads((PKG / name).read_text(encoding="utf-8"))
    issue = text["issues"]["openwrt_outdated"]
    assert "://" not in issue["title"] + issue["description"]
    filled = (issue["title"] + issue["description"]).format(**fleet.issues[HINT])
    assert "https://openwrt.org/releases/24.10/changelog-24.10.8" in filled
    assert "https://firmware-selector.openwrt.org/" in filled
