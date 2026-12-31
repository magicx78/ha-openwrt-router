"""Replace a broken router: preview, run, way back (docs/replace-router.md).

One :class:`ReplaceRouter` per Home Assistant, used by administrators only.

The new router may stand in two places:

* **at the address of the old one** (that is what the start file is for): the
  entry of the old router reaches it already, or
* **as a router of its own** in Home Assistant. Then the old entry takes over
  its connection, and the extra entry goes away when the owner is content.

Either way the entry of the *old* router lives on: names, history, automations
and dashboards keep working.

:meth:`~ReplaceRouter.async_preview` reads the newest backup and the new router
and changes nothing. :meth:`~ReplaceRouter.start` carries out exactly that
preview: the new router refuses if its configuration changed meanwhile. It goes
back by itself unless Home Assistant confirms (:mod:`replace_shell`).

:data:`REPLACE_RELEASED` is the delivery latch: while it is False only the
preview works and no router is changed, whoever calls.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import AsyncIterator, Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, field
from typing import Any, Final

from homeassistant.config_entries import (
    SOURCE_IGNORE,
    ConfigEntryDisabler,
    ConfigEntryState,
)
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from . import replace_shell as shell
from .api import (
    ADDRESS_OPENWRT,
    OpenWrtAPI,
    OpenWrtAuthError,
    async_check_address,
    async_replace_command,
)
from .config_archive import ArchiveError, extract_uci_texts, validate_archive
from .config_snapshot import parse_uci_file
from .const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_PROTOCOL,
    CONF_USERNAME,
    DEFAULT_PORT,
    DEFAULT_PROTOCOL,
    DOMAIN,
    is_switch_entry,
)
from .core_errors import ArchiveLockedError, ConfigApiError
from .heal_guard import TARGET_SYSTEM, ManualAction, async_manual_action
from .replace_model import (
    START_PATH,
    Takeover,
    looks_new,
    plan_start,
    plan_takeover,
    read_facts,
    render_uci,
    start_script,
)
from .ssl_util import ssl_context_for_protocol
from .store_guard import async_save_quietly

_LOGGER = logging.getLogger(__name__)

# The delivery latch, as firmware_engine.FIRMWARE_RELEASED: a code constant, no
# option or user can flip it. Opened only after a real router was replaced once
# with the owner's explicit approval.
REPLACE_RELEASED: Final = False

DATA_KEY: Final = f"{DOMAIN}_replace_router"
STORE_KEY: Final = f"{DOMAIN}.replace_router"
STORE_VERSION: Final = 1
NOTIFICATION_ID: Final = f"{DOMAIN}_replace_router"
_PREVIEW_VALID_S: Final = 15 * 60
_ARCHIVE: Final = "archive"
_LOOK_BACK: Final = 10

# Run states
RUNNING: Final = "running"
DONE: Final = "done"
FAILED: Final = "failed"  # stopped before the router was changed
REVERTED: Final = "reverted"  # changed and back again
UNCLEAR: Final = "unclear"  # nobody knows: the router does not answer
INTERRUPTED: Final = "interrupted"  # Home Assistant restarted

# Phases, also the steps of the panel
CHECKING: Final = "checking"
PREPARING: Final = "preparing"
RESTARTING: Final = "restarting"
VERIFYING: Final = "verifying"
SAVING: Final = "saving"
GOING_BACK: Final = "going_back"


@dataclass(frozen=True, slots=True)
class Timing:
    """Seconds; the tests use shorter ones."""

    window: int = shell.WINDOW_S
    first_look: float = 30.0
    poll: float = 6.0
    back: float = 330.0  # until the router answers after its restart
    wifi: float = 120.0  # how long the Wi-Fis may take after that
    margin: float = 40.0  # no confirmation this close to the window's end
    settle: float = 420.0  # after the window, for a router that goes back


@dataclass(frozen=True, slots=True)
class Connection:
    """How to reach a router. The password never shows."""

    host: str
    port: int
    protocol: str
    username: str
    password: str = field(repr=False)

    @classmethod
    def of(cls, data: Mapping[str, Any]) -> Connection:
        """From the data of a config entry."""
        return cls(
            str(data.get(CONF_HOST, "")),
            int(data.get(CONF_PORT, DEFAULT_PORT)),
            str(data.get(CONF_PROTOCOL, DEFAULT_PROTOCOL)),
            str(data.get(CONF_USERNAME, "root")),
            str(data.get(CONF_PASSWORD, "")),
        )

    def data(self) -> dict[str, Any]:
        """For a config entry."""
        return {
            CONF_HOST: self.host,
            CONF_PORT: self.port,
            CONF_PROTOCOL: self.protocol,
            CONF_USERNAME: self.username,
            CONF_PASSWORD: self.password,
        }

    def at(
        self, host: str, port: int | None = None, protocol: str | None = None
    ) -> Connection:
        """The same login somewhere else."""
        return Connection(
            host,
            port or self.port,
            protocol or self.protocol,
            self.username,
            self.password,
        )


class ReplaceError(Exception):
    """A refused request; ``reason`` is a fixed code, never router data."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(slots=True)
class Prepared:
    """One preview; the files hold passwords and stay in memory."""

    preview_id: str
    old: str
    target: str
    made_at: float
    takeover: Takeover = field(repr=False)
    files: dict[str, str] = field(repr=False)
    digests: dict[str, str] = field(repr=False)
    connection: Connection = field(repr=False)
    backup_at: str = ""
    model: str = ""


@dataclass(slots=True)
class Run:
    """The running or the last replacement. Never holds a password."""

    old: str
    target: str
    old_title: str
    target_title: str
    model: str
    started_at: float
    state: str = RUNNING
    phase: str = CHECKING
    reason: str | None = None
    finished_at: float | None = None
    warnings: list[str] = field(default_factory=list)
    # Wi-Fi networks that send, and how many should
    wifi: int = 0
    wifi_expected: int = 0
    # Where the new router was before, for the way back
    before: dict[str, Any] = field(default_factory=dict)
    # ... and where the entry of the old one pointed
    old_place: dict[str, Any] = field(default_factory=dict)
    swapped: bool = False


class _StopRun(Exception):
    """Ends a run with a reason; the state depends on the phase."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def replace_released() -> bool:
    """The delivery latch, read at call time."""
    return REPLACE_RELEASED is True


_PLACE: Final = (CONF_HOST, CONF_PORT, CONF_PROTOCOL)


class ReplaceRouter:
    """Shows what a new router would take over, and lets it take over."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        store: Any = None,
        timing: Timing | None = None,
        released: Callable[[], bool] = replace_released,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """Nothing is read or sent here."""
        self.hass = hass
        self.timing = timing or Timing()
        self.run: Run | None = None
        self._prepared: Prepared | None = None
        self._store = store or Store(hass, STORE_VERSION, STORE_KEY)
        self._released = released
        self._clock = clock
        # Login of the old router's entry, only for an undo in this session
        self._old_login: dict[str, Any] = {}

    # --- store and view ---------------------------------------------------------

    async def async_load(self) -> None:
        """Read the last run; one that a restart cut off has ended."""
        raw = await self._store.async_load()
        if not isinstance(raw, Mapping):
            return
        try:
            self.run = Run(**raw)
        except TypeError as err:
            _LOGGER.warning("Last replacement not read (%s)", type(err).__name__)
            return
        if self.run.state == RUNNING:
            if self.run.phase in (CHECKING, PREPARING):
                state = FAILED
            else:  # while saving, the router may have been told to stay
                state = UNCLEAR if self.run.phase == SAVING else INTERRUPTED
            await self._async_finish(self.run, state)

    async def _async_save(self) -> None:
        await async_save_quietly(
            self._store, asdict(self.run) if self.run else None, "Router replacement"
        )

    @property
    def running(self) -> bool:
        """A router is being changed right now."""
        return self.run is not None and self.run.state == RUNNING

    def view(self) -> dict[str, Any]:
        """Everything the panel shows (administrators only)."""
        run = self.run
        shown = None
        if run is not None:
            shown = {
                k: v
                for k, v in asdict(run).items()
                if k not in ("before", "old_place", "swapped")
            }
            shown["can_undo"] = run.state == DONE
            shown["extra_entry"] = run.swapped
        return {
            "released": self._released(),
            "routers": [self._router_view(e) for e in self._entries()],
            "run": shown,
        }

    def _router_view(self, entry: Any) -> dict[str, Any]:
        record, state = self._backup_of(entry)
        return {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "online": self._online(entry),
            "backup": state,
            "backup_at": record.created_at.isoformat() if record else None,
            "model": record.hardware_model if record else None,
        }

    # --- Home Assistant side ------------------------------------------------------

    def _entries(self) -> list[Any]:
        return [
            entry
            for entry in self.hass.config_entries.async_entries(DOMAIN)
            if not is_switch_entry(entry)
            and entry.disabled_by is None
            and entry.source != SOURCE_IGNORE
        ]

    def _entry(self, entry_id: str) -> Any:
        found = next((e for e in self._entries() if e.entry_id == entry_id), None)
        if found is None:
            raise ReplaceError("unknown_router")
        return found

    @staticmethod
    def _online(entry: Any) -> bool:
        if entry.state is not ConfigEntryState.LOADED:
            return False
        coordinator = getattr(getattr(entry, "runtime_data", None), "coordinator", None)
        return getattr(coordinator, "last_update_success", False) is True

    def _core(self) -> Any:
        from .enterprise_core import async_get_core

        return async_get_core(self.hass)

    async def async_ready(self) -> None:
        """Have the backups at hand, also when no router answers.

        The backups live in the enterprise core, which goes with the last
        loaded entry. With a single router, and that one broken, a restart of
        Home Assistant leaves none: load it, it reads files only.
        """
        from .enterprise_core import async_get_enterprise_core

        try:
            await async_get_enterprise_core(self.hass)
        except Exception as err:  # noqa: BLE001 - the panel then says "no backup"
            _LOGGER.warning("The backups are not readable (%s)", type(err).__name__)

    def _backup_of(self, entry: Any) -> tuple[Any, str]:
        """The newest backup with an archive, and a word on it.

        ``ready``, ``locked`` (encrypted, passphrase needed), ``no_archive``
        (only the readable part without passwords) or ``none``.
        """
        core = self._core()
        router_id = core.registry.router_id_for_entry(entry.entry_id) if core else None
        if router_id is None or not core.versions.loaded:
            return None, "none"
        usable = [
            r for r in core.versions.records(router_id) if r.usable and r.artifacts
        ]
        with_archive = [r for r in usable if _ARCHIVE in r.artifacts]
        if not with_archive:
            return None, "no_archive" if usable else "none"
        record = max(with_archive, key=lambda r: r.created_at)
        try:
            core.versions.require_readable(record.backup_id, (_ARCHIVE,))
        except ArchiveLockedError:
            return record, "locked"
        except ConfigApiError:
            return None, "none"
        return record, "ready"

    async def _async_old_configs(
        self, entry: Any
    ) -> tuple[Any, dict[str, Any], tuple[str, ...]]:
        """The backup: record, parsed configs and the names of its files.

        A new router that already stands at the old address may have been
        backed up itself, still empty. Such a version is passed over.
        """
        newest, state = self._backup_of(entry)
        if state != "ready":
            raise ReplaceError(f"backup_{state}")
        records = [
            r
            for r in self._core().versions.records(newest.router_id)
            if r.usable and _ARCHIVE in r.artifacts
        ]
        records.sort(key=lambda r: r.created_at, reverse=True)
        first = None
        for record in records[:_LOOK_BACK]:
            found = (record, *await self._async_read_backup(record))
            if not looks_new(found[1]):
                return found
            first = first or found
        assert first is not None  # "ready" means there is one
        return first

    async def _async_read_backup(
        self, record: Any
    ) -> tuple[dict[str, Any], tuple[str, ...]]:

        def read(data: bytes) -> tuple[dict[str, Any], tuple[str, ...]]:
            texts = extract_uci_texts(data)
            report = validate_archive(data)
            configs = {name: parse_uci_file(text) for name, text in texts.items()}
            return configs, tuple(m.name for m in report.members)

        try:
            data = await self._core().versions.async_read_artifact(
                record.backup_id, _ARCHIVE
            )
            return await self.hass.async_add_executor_job(read, data)
        except ArchiveLockedError:
            raise ReplaceError("backup_locked") from None
        except (ConfigApiError, ArchiveError) as err:
            _LOGGER.warning("Backup not readable (%s)", type(err).__name__)
            raise ReplaceError("backup_damaged") from None

    # --- router -------------------------------------------------------------------

    @contextlib.asynccontextmanager
    async def _client(self, connection: Connection) -> AsyncIterator[OpenWrtAPI]:
        """A client of its own: the entry's one expects the old router's key."""
        api = OpenWrtAPI(
            host=connection.host,
            port=connection.port,
            username=connection.username,
            password=connection.password,
            session=async_get_clientsession(self.hass),
            protocol=connection.protocol,
            ssl_context=ssl_context_for_protocol(connection.protocol),
        )
        try:
            yield api
        finally:
            with contextlib.suppress(Exception):
                await api.async_release_ssh()
            with contextlib.suppress(Exception):
                await api.async_close()

    async def _async_ask(
        self, connection: Connection, command: str, data: bytes | None = None
    ) -> shell.Reply:
        try:
            async with self._client(connection) as api:
                output = await async_replace_command(api, command, data)
        except OpenWrtAuthError:
            raise _StopRun("login_refused") from None
        except Exception as err:  # noqa: BLE001 - type only, never the text
            _LOGGER.debug("Replacement: no answer (%s)", type(err).__name__)
            raise _StopRun("no_answer") from None
        reply = shell.parse_output(output)
        if reply.error:
            raise _StopRun(reply.error)
        if not reply.ok:  # cut off: never work with half an answer
            raise _StopRun("no_answer")
        return reply

    async def _async_web(self, connection: Connection) -> Connection | None:
        """The connection that works over the web interface, or None.

        A new router may offer HTTP where the old one had HTTPS.
        """
        try:
            async with self._client(connection) as api:
                await api.login()
            return connection
        except Exception as err:  # noqa: BLE001 - tried once more below
            _LOGGER.debug("Replacement: login (%s)", type(err).__name__)
        found = await async_check_address(
            async_get_clientsession(self.hass), connection.host
        )
        if found.state != ADDRESS_OPENWRT:
            return None
        other = connection.at(connection.host, found.port, found.protocol)
        if other == connection:
            return None
        try:
            async with self._client(other) as api:
                await api.login()
        except Exception:  # noqa: BLE001 - no login: not usable
            return None
        return other

    async def _async_old_is_alive(self, prepared_target: str, old: Any) -> bool:
        """The old router still answers although another one shall replace it."""
        if prepared_target == old.entry_id:
            return False
        found = await async_check_address(
            async_get_clientsession(self.hass), str(old.data.get(CONF_HOST, ""))
        )
        return found.state == ADDRESS_OPENWRT

    # --- preview --------------------------------------------------------------------

    async def async_preview(
        self, old_id: str, target_id: str, ports: Mapping[str, str | None] | None = None
    ) -> dict[str, Any]:
        """What the new router would take over. Changes nothing.

        Raises:
            ReplaceError: not possible, with the reason.
        """
        if self.running:
            raise ReplaceError("busy")
        self._prepared = None
        old, target = self._entry(old_id), self._entry(target_id)
        record, configs, files = await self._async_old_configs(old)
        if await self._async_old_is_alive(target_id, old):
            raise ReplaceError("old_alive")
        connection = Connection.of(target.data)
        try:
            reply = await self._async_ask(connection, shell.read_command())
        except _StopRun as err:
            raise ReplaceError(err.reason) from None
        if reply.state == shell.STATE_APPLIED:
            raise ReplaceError("busy")
        host = str(old.data.get(CONF_HOST, ""))

        def work() -> tuple[Takeover, dict[str, str], dict[str, str]]:
            board = json.loads(reply.files.get(shell.BOARD, b"{}"))
            present = {n: d for n, d in reply.files.items() if n != shell.BOARD}
            new = {
                n: parse_uci_file(d.decode(errors="replace"))
                for n, d in present.items()
            }
            facts = read_facts(
                board,
                reply.values.get("release", ""),
                reply.values.get("protos", "").split(),
                reply.values.get("features", "").split(),
            )
            takeover = plan_takeover(
                configs, new, facts, host, files=files, ports=ports
            )
            texts = {
                name: render_uci(config) for name, config in takeover.configs.items()
            }
            digests = {name: shell.digest(present[name]) for name in texts}
            takeover.configs = {}  # only the rendered files are needed now
            return takeover, texts, {**digests, "@model": facts.model}

        try:
            takeover, texts, digests = await self.hass.async_add_executor_job(work)
        except (ValueError, KeyError, TypeError) as err:
            _LOGGER.warning("Replacement: no preview (%s)", type(err).__name__)
            raise ReplaceError("not_readable") from None
        model = digests.pop("@model")
        if takeover.block:
            raise ReplaceError(takeover.block)
        from .core_models import new_id

        prepared = self._prepared = Prepared(
            new_id("rpl_"),
            old_id,
            target_id,
            self._clock(),
            takeover,
            texts,
            digests,
            connection,
            record.created_at.isoformat(),
            model,
        )
        return {
            "preview_id": prepared.preview_id,
            "old": old_id,
            "target": target_id,
            "backup_at": prepared.backup_at,
            "old_model": record.hardware_model,
            "new_model": model,
            "address": takeover.address,
            "gateway": takeover.gateway,
            "items": [asdict(i) for i in takeover.items],
            "ports": [asdict(p) for p in takeover.ports],
            "new_ports": list(takeover.new_ports),
            "ports_matter": takeover.ports_matter,
        }

    async def async_start_file(self, old_id: str) -> bytes:
        """The small file that puts a factory-new router at the old address."""
        if not self._released():
            raise ReplaceError("not_released")
        old = self._entry(old_id)
        _record, configs, _files = await self._async_old_configs(old)
        start = plan_start(configs, str(old.data.get(CONF_HOST, "")))
        if isinstance(start, str):
            raise ReplaceError(start)
        return shell.start_archive(START_PATH, start_script(start))

    # --- start ------------------------------------------------------------------------

    def start(self, preview_id: str, user_id: str | None) -> None:
        """Carry out one preview in the background.

        Raises:
            ReplaceError: not released, busy, or the preview is gone.
        """
        if not self._released():
            raise ReplaceError("not_released")
        if self.running:
            raise ReplaceError("busy")
        if self.run is not None and self.run.state == DONE:
            raise ReplaceError("finish_first")
        if self._others_at_work():
            raise ReplaceError("others_at_work")
        prepared = self._prepared
        if prepared is None or prepared.preview_id != preview_id:
            raise ReplaceError("preview_gone")
        if not 0 <= self._clock() - prepared.made_at <= _PREVIEW_VALID_S:
            self._prepared = None
            raise ReplaceError("preview_gone")
        old, target = self._entry(prepared.old), self._entry(prepared.target)
        self._prepared = None
        self.run = Run(
            old.entry_id,
            target.entry_id,
            old.title,
            target.title,
            prepared.model,
            self._clock(),
            wifi_expected=prepared.takeover.access_points,
            before={k: prepared.connection.data()[k] for k in _PLACE},
            old_place={k: Connection.of(old.data).data()[k] for k in _PLACE},
        )
        self.hass.async_create_background_task(
            self._async_run(self.run, prepared, Context(user_id=user_id)),
            f"{DOMAIN} replace router",
        )

    def _others_at_work(self) -> bool:
        from .firmware_engine import DATA_KEY as FIRMWARE_KEY
        from .wifi_pass_engine import wifi_password_running

        update = getattr(self.hass.data.get(FIRMWARE_KEY), "run", None)
        return getattr(update, "state", None) == "running" or wifi_password_running(
            self.hass
        )

    # --- the run -----------------------------------------------------------------------

    async def _async_run(self, run: Run, prepared: Prepared, context: Context) -> None:
        state = FAILED
        try:
            await self._async_save()
            async with async_manual_action(
                self.hass,
                run.target,
                ManualAction.ROUTER_REPLACE,
                TARGET_SYSTEM,
                context,
            ) as outcome:
                state = await self._async_replace(run, prepared)
                outcome.report(state == DONE)
        except _StopRun as err:
            run.reason = err.reason
        except HomeAssistantError:  # Self-Healing works on the router
            run.reason = "repair_running"
        except Exception as err:  # noqa: BLE001 - by type only, never the text
            _LOGGER.warning("Replacement failed (%s)", type(err).__name__)
            run.reason = "internal"
            # A changed router goes back by itself unless it was confirmed.
            if run.phase not in (CHECKING, PREPARING):
                state = UNCLEAR
        await self._async_finish(run, state)

    async def _async_finish(self, run: Run, state: str) -> None:
        run.state, run.finished_at = state, self._clock()
        await self._async_save()
        self._notify(run)

    async def _async_phase(self, run: Run, phase: str) -> None:
        run.phase = phase
        await self._async_save()

    async def _async_replace(self, run: Run, prepared: Prepared) -> str:
        """All phases; the final state. ``_StopRun``: nothing was changed."""
        old = self._entry(run.old)
        if await self._async_old_is_alive(run.target, old):
            raise _StopRun("old_alive")
        connection = await self._async_web(prepared.connection)
        if connection is None:
            raise _StopRun("no_web")
        await self._async_phase(run, PREPARING)
        connection = await self._async_protect(run, connection, Connection.of(old.data))
        await self._async_ask(
            connection, shell.arm_command(prepared.digests), shell.pack(prepared.files)
        )
        await self._async_phase(run, RESTARTING)
        await self._async_apply(connection)
        places = [
            connection.at(h)
            for h in dict.fromkeys(
                h
                for h in (
                    prepared.takeover.address,
                    connection.host,
                    run.old_place[CONF_HOST],
                )
                if h
            )
        ]
        there = await self._async_wait_back(run, places)
        if there is None:
            await self._async_phase(run, GOING_BACK)
            run.reason = run.reason or "not_back"
            return await self._async_settle(run, connection)
        await self._async_phase(run, SAVING)
        if not await self._async_confirm(there):
            await self._async_phase(run, GOING_BACK)
            run.reason = "not_saved"
            return await self._async_settle(run, connection)
        if run.wifi < run.wifi_expected:
            run.warnings.append("wifi_silent")
        await self._async_hand_over(run, there)
        return DONE

    async def _async_protect(
        self, run: Run, connection: Connection, old: Connection
    ) -> Connection:
        """A router without a password gets one before it gets the settings.

        The one Home Assistant already uses for it, so nobody has to type or
        remember anything. This stays even if the rest goes back.
        """
        async with self._client(connection) as api:
            if not await api.async_accepts_any_password():
                return connection
            password = connection.password or old.password
            if not password:
                raise _StopRun("no_password")
            try:
                await api.login()
                await api.async_set_login_password(password)
            except Exception as err:  # noqa: BLE001 - asked again below
                _LOGGER.debug("Replacement: password (%s)", type(err).__name__)
        safe = Connection(
            connection.host,
            connection.port,
            connection.protocol,
            connection.username,
            password,
        )
        async with self._client(safe) as api:
            if await api.async_accepts_any_password():
                raise _StopRun("password_not_set")
        if password != connection.password:
            self._update(run.target, safe)
        return safe

    async def _async_apply(self, connection: Connection) -> None:
        """Start it. A lost answer is looked up: it may run already."""
        for attempt in range(3):
            if attempt:
                await asyncio.sleep(self.timing.poll)
            with contextlib.suppress(_StopRun):
                if (
                    await self._async_ask(
                        connection, shell.apply_command(self.timing.window)
                    )
                ).ok:
                    return
            try:
                state = (
                    await self._async_ask(connection, shell.status_command())
                ).state
            except _StopRun:
                continue
            if state == shell.STATE_APPLIED:
                return
            if state == shell.STATE_REVERTED:
                raise _StopRun("not_written")
        # It may have restarted without a word: the next phase looks for it.

    async def _async_wait_back(
        self, run: Run, places: Iterable[Connection]
    ) -> Connection | None:
        """Until the router answers with the new settings and its Wi-Fis send."""
        timing, began = self.timing, time.monotonic()
        places = list(places)
        seen: float | None = None
        await asyncio.sleep(timing.first_look)
        while True:
            for place in places:
                try:
                    reply = await self._async_ask(place, shell.status_command())
                except _StopRun:
                    continue
                uptime = int(reply.values.get("uptime") or 0)
                if reply.state == shell.STATE_REVERTED:
                    run.reason = "not_confirmed"
                    return None
                # Still the time before the restart: the clock says so.
                if (
                    reply.state != shell.STATE_APPLIED
                    or uptime > time.monotonic() - began + 5
                ):
                    continue
                if seen is None:
                    seen = time.monotonic()
                    await self._async_phase(run, VERIFYING)
                run.wifi = int(reply.values.get("wifi") or 0)
                late = (
                    time.monotonic() - seen > timing.wifi
                    or uptime > timing.window - timing.margin
                )
                if run.wifi < run.wifi_expected and not late:
                    break
                web = await self._async_web(place)
                if web is not None:
                    return web
                if late:
                    run.reason = "no_web"
                    return None
                break
            if seen is None and time.monotonic() - began > timing.back:
                return None
            if seen is not None and time.monotonic() - seen > timing.window:
                return None
            await asyncio.sleep(timing.poll)

    async def _async_confirm(self, place: Connection) -> bool:
        for attempt in range(5):
            if attempt:
                await asyncio.sleep(self.timing.poll)
            try:
                return (await self._async_ask(place, shell.confirm_command())).ok
            except _StopRun as err:
                if err.reason not in ("no_answer", "login_refused"):
                    return False
        return False

    async def _async_settle(self, run: Run, connection: Connection) -> str:
        """Wait until the router is back at its former place; the final state."""
        end = time.monotonic() + self.timing.window + self.timing.settle
        while time.monotonic() < end:
            with contextlib.suppress(_StopRun):
                reply = await self._async_ask(connection, shell.status_command())
                if reply.state == shell.STATE_REVERTED:
                    await self._async_reload(run.target)
                    return REVERTED
            await asyncio.sleep(self.timing.poll)
        return UNCLEAR

    # --- entries ----------------------------------------------------------------------

    def _update(self, entry_id: str, connection: Connection) -> None:
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if entry is not None:
            self.hass.config_entries.async_update_entry(
                entry,
                data={**entry.data, **connection.data()},
                unique_id=_unique_id(connection),
            )

    async def _async_reload(self, entry_id: str) -> None:
        try:
            await self.hass.config_entries.async_reload(entry_id)
        except Exception as err:  # noqa: BLE001 - Home Assistant retries by itself
            _LOGGER.debug("Replacement: reload (%s)", type(err).__name__)

    async def _async_hand_over(self, run: Run, there: Connection) -> None:
        """The entry of the old router now means the new one."""
        entries = self.hass.config_entries
        old = entries.async_get_entry(run.old)
        if old is None:  # removed meanwhile; the router itself is fine
            run.warnings.append("entry_gone")
            return
        self._old_login = {k: old.data.get(k) for k in (CONF_USERNAME, CONF_PASSWORD)}
        if run.target != run.old:
            target = entries.async_get_entry(run.target)
            if target is not None:
                await entries.async_set_disabled_by(
                    run.target, ConfigEntryDisabler.USER
                )
                # Two entries must not claim one address.
                entries.async_update_entry(target, unique_id=f"replaced_{run.target}")
                run.swapped = True
        self._update(run.old, there)
        await self._async_save()
        core = self._core()
        if core is not None:
            core.registry.accept_hardware(run.old)
            router_id = core.registry.router_id_for_entry(run.old)
            if router_id is not None and core.pins.pin(router_id) is not None:
                # A confirmed SSH key is never dropped silently.
                run.warnings.append("ssh_key")
        await self._async_reload(run.old)

    # --- afterwards ---------------------------------------------------------------------

    def undo(self, user_id: str | None) -> None:
        """Take a finished replacement back, in the background."""
        if not self._released():
            raise ReplaceError("not_released")
        run = self.run
        if run is None or run.state != DONE:
            raise ReplaceError("nothing_to_undo")
        self._entry(run.old)
        run.state, run.phase, run.reason, run.warnings = RUNNING, GOING_BACK, None, []
        self.hass.async_create_background_task(
            self._async_undo(run, Context(user_id=user_id)), f"{DOMAIN} replace router"
        )

    async def _async_undo(self, run: Run, context: Context) -> None:
        state = DONE
        try:
            await self._async_save()
            old = self._entry(run.old)
            now = Connection.of(old.data)
            async with async_manual_action(
                self.hass, run.old, ManualAction.ROUTER_REPLACE, TARGET_SYSTEM, context
            ) as outcome:
                await self._async_ask(now, shell.undo_command())
                state = UNCLEAR
                former = now.at(
                    run.before[CONF_HOST],
                    run.before[CONF_PORT],
                    run.before[CONF_PROTOCOL],
                )
                await self._async_return(run, former)
                await asyncio.sleep(self.timing.first_look)
                state = await self._async_settle(run, former)
                outcome.report(state == REVERTED)
        except _StopRun as err:
            run.reason = err.reason
        except HomeAssistantError:
            run.reason = "repair_running"
        except Exception as err:  # noqa: BLE001 - by type only, never the text
            _LOGGER.warning("Undoing the replacement failed (%s)", type(err).__name__)
            run.reason = "internal"
        await self._async_finish(run, state)

    async def _async_return(self, run: Run, former: Connection) -> None:
        """The entries as they were before the hand-over."""
        entries = self.hass.config_entries
        if not run.swapped:
            self._update(run.old, former)
            return
        login = self._old_login or {}
        place = run.old_place
        self._update(
            run.old,
            Connection(
                place[CONF_HOST],
                place[CONF_PORT],
                place[CONF_PROTOCOL],
                login.get(CONF_USERNAME) or former.username,
                login.get(CONF_PASSWORD) or former.password,
            ),
        )
        self._update(run.target, former)
        await entries.async_set_disabled_by(run.target, None)
        run.swapped = False
        await self._async_reload(run.old)

    async def async_close(self) -> None:
        """The owner is content, or has read why it failed.

        After a success the way back is deleted on the router and the extra
        entry is removed.
        """
        run = self.run
        if run is None:
            return
        if run.state == RUNNING:
            raise ReplaceError("busy")
        if run.state == DONE:
            entry = self.hass.config_entries.async_get_entry(run.old)
            if entry is not None and self._released():
                try:
                    await self._async_ask(
                        Connection.of(entry.data), shell.forget_command()
                    )
                except _StopRun as err:
                    raise ReplaceError(err.reason) from None
            if run.swapped:
                await self.hass.config_entries.async_remove(run.target)
        self.run = None
        self._old_login = {}
        await self._async_save()

    def _notify(self, run: Run) -> None:
        from homeassistant.components.persistent_notification import async_create

        german = str(getattr(self.hass.config, "language", "en")).startswith("de")
        title = "Router ersetzen" if german else "Replace a router"
        text = _TEXT[run.state][0 if german else 1].format(name=run.old_title)
        try:
            async_create(self.hass, text, title=title, notification_id=NOTIFICATION_ID)
        except Exception as err:  # noqa: BLE001 - the run is stored anyway
            _LOGGER.debug("Replacement: no notification (%s)", type(err).__name__)


def _unique_id(connection: Connection) -> str:
    """As config_flow._compute_unique_id."""
    return f"{connection.host.strip().lower()}_{connection.port}"


_TEXT: Final[Mapping[str, tuple[str, str]]] = {
    DONE: (
        "Der neue Router arbeitet jetzt als „{name}“. Im Panel steht, was noch offen ist.",
        "The new router now works as “{name}”. The panel shows what is left to do.",
    ),
    FAILED: (
        "Der neue Router wurde nicht umgestellt. Der Grund steht im Panel.",
        "The new router was not changed. The panel shows the reason.",
    ),
    REVERTED: (
        "Der neue Router hat wieder seine früheren Einstellungen.",
        "The new router has its former settings again.",
    ),
    UNCLEAR: (
        "Der neue Router antwortet nicht. Was du jetzt tun kannst, steht im Panel.",
        "The new router does not answer. The panel shows what you can do now.",
    ),
    INTERRUPTED: (
        (
            "Home Assistant wurde beim Ersetzen von „{name}“ neu gestartet. Der neue Router geht "
            "von selbst zu seinen früheren Einstellungen zurück."
        ),
        (
            "Home Assistant restarted while “{name}” was being replaced. The new router goes back "
            "to its former settings by itself."
        ),
    ),
}


@callback
def async_get_replace_router(hass: HomeAssistant) -> ReplaceRouter | None:
    """The one instance, or None before the setup."""
    found = hass.data.get(DATA_KEY)
    return found if isinstance(found, ReplaceRouter) else None


@callback
def replace_running(hass: HomeAssistant) -> bool:
    """A router is being replaced: nobody else changes routers now."""
    engine = async_get_replace_router(hass)
    return engine is not None and engine.running


async def async_setup_replace_router(hass: HomeAssistant) -> None:
    """Create it once per Home Assistant instance."""
    if DATA_KEY in hass.data:
        return
    engine = hass.data[DATA_KEY] = ReplaceRouter(hass)
    await engine.async_load()
