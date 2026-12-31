"""Firmware updates started by a person, one router or all (docs/firmware-update.md).

One :class:`FirmwareUpdater` per Home Assistant. Two steps, both only for an
administrator:

1. :meth:`~FirmwareUpdater.start_check` asks every chosen router whether the
   update is possible and what it would drop. Nothing is changed.
2. :meth:`~FirmwareUpdater.async_start` redeems the approval of exactly that
   check (routers, versions, backup yes/no; 15 minutes, once) and starts the
   run in the background.

The run takes one router after the other (:mod:`firmware_model` has the
order). The next one starts only when the last one is back with the new
release, all its packages, and answers Home Assistant. **The first failure
ends the run.** Nothing is tried again and nothing goes on after a restart of
Home Assistant: a person looks first.

:data:`FIRMWARE_RELEASED` is the delivery latch, open since 2026-12-28. While
it is closed (False) no router is asked or changed, whoever calls. The one
exception is :data:`FIRMWARE_TRIAL`: the routers of the supervised first runs,
and those only with a backup.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
import time
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field, replace
from typing import Any, Final

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from . import firmware_shell as shell
from .api import (
    OpenWrtAuthError,
    OpenWrtConnectionError,
    OpenWrtHostKeyError,
    OpenWrtTimeoutError,
)
from .change_log import Change
from .const import DOMAIN, is_switch_entry
from .core_errors import ConfigApiError
from .core_guard import FLEET_ROUTER_ID
from .core_models import (
    ActionClass,
    Actor,
    BackupReason,
    CapabilityState,
    VersionStatus,
    binding_checksum,
)
from .firmware_model import (
    BLOCK_NO_MEMORY,
    BLOCK_NOT_RELEASED,
    FINAL,
    WRITING,
    Candidate,
    Step,
    judge,
    place,
    too_small,
)
from .heal_guard import TARGET_SYSTEM, ManualAction, async_manual_action
from .release_check import RouterFacts
from .release_monitor import async_get_release_monitor
from .store_guard import async_save_quietly
from .topology_diagnostic import router_node_id
from .topology_mesh import build_mesh_snapshot

_LOGGER = logging.getLogger(__name__)

# The delivery latch, as heal_engine.WRITE_PATH_RELEASED: a code constant, no
# option or user can flip it. Open since six real routers of three models came
# back in order (docs/firmware-update.md, "Vor der Freigabe").
FIRMWARE_RELEASED: Final = True
# The routers whose owner agreed to a supervised first run, as the SHA-256 of
# their config entry id (random, so it names nobody). Backup is mandatory.
# Counts only while the latch is closed.
FIRMWARE_TRIAL: Final = frozenset(
    {
        "fb19340905ff7a2918f4cc77efc196b9eabfae8e36d89f3b0a00a613a40fb860",
        "e691ea90a06d4b9371f557b68ed4a881b69fd9b4b0352259775f5555376bfdc1",
        "b615932f0ac5264afaf7f011542243251f8dab05f0e64f129494d1dffc3edd13",
        "e37fc6db19e202c805f4ecdc3d17fb2ea91e06238cc977d9be2ca4418edd82ca",
        "e7f61cd4e0f382f792d4a98f634a055debb7b0e259504ee18024dc0716bd99d1",
        "463a31247a85386e04ceab8fc1ed08f2fc94f7fb2bd65abad3d5345ab68cd9f1",
    }
)
# Of these, the ones with too little memory by the general rule, whose owner
# chose to try it knowing that the router may have to be rescued by hand.
FIRMWARE_SMALL_MEMORY: Final = frozenset(
    {"463a31247a85386e04ceab8fc1ed08f2fc94f7fb2bd65abad3d5345ab68cd9f1"}
)

MODULE: Final = "firmware"
ACTION: Final = f"{MODULE}.update"
DATA_KEY: Final = f"{DOMAIN}_firmware_updater"
STORE_KEY: Final = f"{DOMAIN}.firmware_update"
STORE_VERSION: Final = 1
NOTIFICATION_ID: Final = f"{DOMAIN}_firmware_update"

_MAX_OUTPUT: Final = 256 * 1024
_ROUTERS_AT_ONCE: Final = 3
_CHECK_VALID_S: Final = 15 * 60


@dataclass(frozen=True, slots=True)
class Timing:
    """Seconds; the tests use shorter ones."""

    short: float = 60.0  # one quick command
    check: float = 240.0  # owut check loads the package lists
    build_poll: float = 10.0
    build_max: float = 45 * 60.0
    restart_first: float = 45.0  # writing the flash takes at least this
    restart_poll: float = 15.0
    restart_max: float = 15 * 60.0
    answer_poll: float = 15.0
    answer_max: float = 5 * 60.0


class FirmwareError(Exception):
    """Refused or failed; ``reason`` is a fixed code, ``detail`` owut's text."""

    def __init__(self, reason: str, detail: str = "") -> None:
        """Keep both; the exception text carries only the code."""
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


@dataclass(slots=True)
class CheckItem:
    """What one router answered."""

    entry_id: str
    title: str
    installed: str
    target: str
    error: str | None = None
    lost: list[str] = field(default_factory=list)
    detail: str = ""


@dataclass(slots=True)
class Check:
    """One check; ``approval_id`` is set when at least one router may go."""

    backup: bool
    user_id: str | None
    items: list[CheckItem]
    prepare: bool = False  # install owut where it is missing
    state: str = "running"  # running, ready, failed
    reason: str | None = None
    approval_id: str | None = None
    ready_at: float | None = None

    @property
    def good(self) -> list[CheckItem]:
        """The routers the approval covers."""
        return [item for item in self.items if item.error is None]

    def checksum(self) -> str:
        """Binds the approval to routers, order, versions and backup."""
        plan = [f"{i.entry_id} {i.installed} {i.target}" for i in self.good]
        return binding_checksum(ACTION, *plan, f"backup={self.backup}")


@dataclass(slots=True)
class RunItem:
    """One router of a run."""

    entry_id: str
    title: str
    installed: str
    target: str
    step: str = Step.WAITING
    since: float | None = None
    failed_at: str | None = None  # the step that failed
    reason: str | None = None
    detail: str = ""


@dataclass(slots=True)
class Run:
    """The running or the last run."""

    backup: bool
    started_at: float
    items: list[RunItem]
    state: str = "running"  # running, done, failed, stopped, interrupted
    finished_at: float | None = None
    stopping: bool = False


def firmware_released() -> bool:
    """The delivery latch, read at call time."""
    return FIRMWARE_RELEASED is True


def min_free_kb(entry_id: str) -> int:
    """Free memory this router needs before an update."""
    if hashlib.sha256(entry_id.encode()).hexdigest() in FIRMWARE_SMALL_MEMORY:
        return shell.MIN_FREE_SMALL_KB
    return shell.MIN_FREE_KB


def router_released(entry_id: str) -> bool:
    """The latch for one router: open for all, or this one is on trial."""
    digest = hashlib.sha256(entry_id.encode()).hexdigest()
    return firmware_released() or digest in FIRMWARE_TRIAL


@contextlib.contextmanager
def _refusals_as_codes() -> Any:
    """The core's refusals as this module's error, with the fixed reason."""
    try:
        yield
    except ConfigApiError as err:
        raise FirmwareError(str(err.details.get("reason", "refused"))) from err


class FirmwareUpdater:
    """Checks, runs and remembers; see the module docstring."""

    def __init__(
        self, hass: HomeAssistant, *, store: Any = None, timing: Timing | None = None
    ) -> None:
        """Nothing is read or sent here."""
        self.hass = hass
        self.timing = timing or Timing()
        self.check: Check | None = None
        self.run: Run | None = None
        self._store = store or Store(hass, STORE_VERSION, STORE_KEY)
        self._loaded = False
        self._load_lock = asyncio.Lock()

    # --- what the panel shows ---------------------------------------------

    async def async_load(self) -> None:
        """Read the last run; one that Home Assistant left behind has ended."""
        async with self._load_lock:
            if self._loaded:
                return
            raw = await self._store.async_load()
            self._loaded = True
            if not isinstance(raw, Mapping):
                return
            try:
                items = [RunItem(**item) for item in raw["items"]]
                self.run = Run(**{**raw, "items": items})
            except (KeyError, TypeError) as err:
                _LOGGER.warning("Last firmware run not read (%s)", type(err).__name__)
                return
            if self.run.state == "running":
                for item in self.run.items:
                    if item.step not in FINAL:
                        waiting = item.step == Step.WAITING
                        self._end(item, "interrupted", skipped=waiting)
                await self._async_finish(self.run, "interrupted")

    def candidates(self) -> list[Candidate]:
        """Every router with its verdict, in the order of a run."""
        monitor = async_get_release_monitor(self.hass)
        found: list[Candidate] = []
        nodes: dict[str, str] = {}
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            if is_switch_entry(entry):
                continue
            coordinator = self._coordinator(entry.entry_id)
            info = getattr(coordinator, "router_info", None) or {}
            facts, verdict = RouterFacts.from_router_info(info), monitor.verdict(info)
            online = coordinator is not None and coordinator.last_update_success
            blocked = judge(facts, verdict, bool(online))
            tmpfs = getattr(getattr(coordinator, "data", None), "tmpfs", None)
            if blocked is None and too_small(tmpfs, min_free_kb(entry.entry_id)):
                blocked = BLOCK_NO_MEMORY
            found.append(
                Candidate(
                    entry.entry_id,
                    entry.title,
                    facts.version,
                    verdict.latest,
                    blocked,
                )
            )
            nodes[entry.entry_id] = router_node_id(
                info, str(entry.data.get("host", ""))
            )
        if self._trial():
            found = [
                item
                if item.blocked is not None or router_released(item.entry_id)
                else replace(item, blocked=BLOCK_NOT_RELEASED)
                for item in found
            ]
        # imported here: the route module needs the panel, which loads later
        from .whatif_views import routers_behind_output

        snapshot = build_mesh_snapshot(self.hass)
        behind = routers_behind_output(self.hass, snapshot)
        # the links alone do not show one access point on the cable of another
        return sorted(
            place(found, nodes, snapshot),
            key=lambda item: (item.gateway, behind.get(nodes[item.entry_id], 0)),
        )

    def _trial(self) -> bool:
        """The latch is closed, but a router of this installation is on trial."""
        return not firmware_released() and any(
            router_released(entry.entry_id)
            for entry in self.hass.config_entries.async_entries(DOMAIN)
        )

    def view(self) -> dict[str, Any]:
        """Everything the panel shows (administrators only)."""
        self._forget_old_check()
        check = None
        if self.check is not None:
            check = asdict(self.check)
            del check["user_id"]
        return {
            "released": firmware_released() or self._trial(),
            "trial": self._trial(),
            "routers": [asdict(item) for item in self.candidates()],
            "check": check,
            "run": asdict(self.run) if self.run else None,
        }

    def _forget_old_check(self) -> None:
        check = self.check
        if check is None or check.ready_at is None:
            return
        if not 0 <= time.time() - check.ready_at <= _CHECK_VALID_S:
            self.check = None

    # --- step 1: check -------------------------------------------------------

    def start_check(
        self,
        entry_ids: Iterable[str],
        backup: bool,
        actor: Actor,
        *,
        prepare: bool = False,
    ) -> None:
        """Ask the routers in the background; :meth:`view` has the answers.

        Changes nothing on a router, except with ``prepare``: that installs
        ``owut`` where it is missing, which a person asked for by its own button.

        Raises:
            FirmwareError: not released, busy, or a router that may not go.
        """
        wanted = set(entry_ids)
        self._must_be_free(wanted, backup)
        chosen = [c for c in self.candidates() if c.entry_id in wanted]
        if not wanted or len(chosen) != len(wanted):
            raise FirmwareError("unknown_router")
        if any(c.blocked is not None for c in chosen):
            raise FirmwareError("not_updatable")
        # Without a known gateway nothing proves that it would go last.
        if len(chosen) > 1 and all(c.hops is None for c in chosen):
            raise FirmwareError("order_unknown")
        items = [
            CheckItem(c.entry_id, c.title, str(c.installed), str(c.target))
            for c in chosen
        ]
        check = self.check = Check(backup, actor.user_id, items, prepare)
        self.hass.async_create_background_task(
            self._async_check(check, actor), f"{DOMAIN} firmware check"
        )

    def _must_be_free(self, entry_ids: Iterable[str], backup: bool) -> None:
        if not firmware_released():
            if not self._trial() or not all(map(router_released, entry_ids)):
                raise FirmwareError("not_released")
            if not backup:
                raise FirmwareError("trial_backup")
        from .replace_engine import replace_running

        if replace_running(self.hass):
            raise FirmwareError("router_replaced")
        if self.run is not None and self.run.state == "running":
            raise FirmwareError("busy")
        if self.check is not None and self.check.state == "running":
            raise FirmwareError("busy")

    async def _async_check(self, check: Check, actor: Actor) -> None:
        slots = asyncio.Semaphore(_ROUTERS_AT_ONCE)

        async def one(item: CheckItem) -> None:
            async with slots:
                try:
                    await self._async_check_router(item, check, actor)
                except FirmwareError as err:
                    item.error, item.detail = err.reason, err.detail
                except Exception as err:  # noqa: BLE001 - by type only
                    _LOGGER.warning("Firmware check failed (%s)", type(err).__name__)
                    item.error = "internal"

        await asyncio.gather(*(one(item) for item in check.items))
        try:
            if check.good:
                check.approval_id = await self._async_request(check, actor)
            check.state = "ready"
        except FirmwareError as err:
            check.state, check.reason = "failed", err.reason
        check.ready_at = time.time()

    async def _async_check_router(
        self, item: CheckItem, check: Check, actor: Actor
    ) -> None:
        core = self._core()
        router_id = self._router_id(core, item.entry_id)
        api = core.manager.api(1)
        if check.backup:
            status = api.capability(router_id, "config.backup")
            if status.state is CapabilityState.UNAVAILABLE:
                raise FirmwareError("backup_unavailable")
        with _refusals_as_codes():
            verified = await api.guard.async_verify_actor(actor)
            if not verified.is_admin:
                raise FirmwareError("not_admin")
            if api.ssh_pin_status(router_id)["state"] == "none":
                # First contact: reads the key without a login.
                try:
                    await self._async_ask(router_id, "true")
                except FirmwareError as err:
                    if err.reason not in ("host_key_pending", "no_answer"):
                        raise
            if api.ssh_pin_status(router_id)["state"] != "pinned":
                raise FirmwareError("host_key_pending")
        reply = await self._async_ask(
            router_id, shell.check_command(item.target), self.timing.check
        )
        if reply.error == "no_owut" and check.prepare:
            await self._async_prepare(item, router_id, actor)
            reply = await self._async_ask(
                router_id, shell.check_command(item.target), self.timing.check
            )
        item.lost, item.detail = list(reply.lost), reply.log
        if reply.error:
            raise FirmwareError(reply.error, reply.log)
        if reply.values.get("version") != item.installed:
            raise FirmwareError("version_changed")
        for key in ("free", "memory"):
            value = reply.values.get(key, "")
            if not value.isdigit() or int(value) < min_free_kb(item.entry_id):
                raise FirmwareError("no_space")

    async def _async_prepare(
        self, item: CheckItem, router_id: str, actor: Actor
    ) -> None:
        """Install owut; not while Self-Healing works on this router."""
        try:
            async with async_manual_action(
                self.hass,
                item.entry_id,
                ManualAction.ROUTER_FIRMWARE,
                TARGET_SYSTEM,
                Context(user_id=actor.user_id),
            ) as outcome:
                outcome.note(Change(kind="router.owut", ref="owut", final=True))
                _LOGGER.info("Installing owut on %s, as asked", item.title)
                reply = await self._async_ask(
                    router_id, shell.prepare_command(), self.timing.check
                )
        except HomeAssistantError as err:
            raise FirmwareError("repair_running") from err
        if reply.error:
            raise FirmwareError(reply.error, reply.log)

    async def _async_request(self, check: Check, actor: Actor) -> str:
        """The approval the administrator then gives by starting."""
        guard = self._core().manager.api(1).guard
        guard.register_action(
            ACTION, ActionClass.CRITICAL, module=MODULE, admin_user_only=True
        )
        with _refusals_as_codes():
            verified = await guard.async_verify_actor(actor)
            decision = guard.authorize(
                ACTION, FLEET_ROUTER_ID, verified, checksum=check.checksum()
            )
        if decision.approval_request is None:
            raise FirmwareError(str(decision.reason or "refused"))
        return str(decision.approval_request.approval_id)

    # --- step 2: run -----------------------------------------------------------

    async def async_start(self, approval_id: str, actor: Actor) -> None:
        """The administrator agreed to the check: redeem it once and go.

        Raises:
            FirmwareError: not released, busy, no such check, or refused.
        """
        self._forget_old_check()
        check = self.check
        self._must_be_free(
            [i.entry_id for i in check.items] if check else [],
            check is None or check.backup,
        )
        if check is None or not check.approval_id or check.approval_id != approval_id:
            raise FirmwareError("no_check")
        if check.user_id != actor.user_id:  # the approval is personal
            raise FirmwareError("other_person")
        guard = self._core().manager.api(1).guard
        checksum = check.checksum()
        with _refusals_as_codes():
            verified = await guard.async_verify_actor(actor)
            if self.check is not check:  # another request was faster
                raise FirmwareError("busy")
            guard.approve(approval_id, actor=verified)
            decision = guard.authorize(
                ACTION,
                FLEET_ROUTER_ID,
                verified,
                checksum=checksum,
                approval_id=approval_id,
            )
            if decision.authorization is None:
                raise FirmwareError(str(decision.reason or "refused"))
            guard.consume(
                decision.authorization,
                action=ACTION,
                router_id=FLEET_ROUTER_ID,
                checksum=checksum,
            )
        items = [
            RunItem(i.entry_id, i.title, i.installed, i.target) for i in check.good
        ]
        run = self.run = Run(check.backup, time.time(), items)
        self.check = None
        self.hass.async_create_background_task(
            self._async_run(run, actor), f"{DOMAIN} firmware update"
        )

    def stop(self) -> None:
        """Give up the check, or end the run before the next image is written."""
        if self.run is not None and self.run.state == "running":
            self.run.stopping = True
        elif self.check is not None and self.check.state != "running":
            self.check = None

    async def async_dismiss(self) -> None:
        """Forget the result of the last run once it was read."""
        if self.run is not None and self.run.state != "running":
            self.run = None
            await async_save_quietly(self._store, None, "Router update")

    async def _async_run(self, run: Run, actor: Actor) -> None:
        await self._async_save()
        state = "done"
        for item in run.items:
            if state != "done" or run.stopping:
                state = "stopped" if state == "done" else state
                self._end(item, state, skipped=True)
                continue
            try:
                await self._async_update(run, item, actor)
                item.step, item.since = Step.DONE, time.time()
            except FirmwareError as err:
                stopped = err.reason == "stopped"
                self._end(item, err.reason, err.detail, skipped=stopped)
                state = "stopped" if stopped else "failed"
            except HomeAssistantError:  # Self-Healing works on this router
                self._end(item, "repair_running")
                state = "failed"
            except Exception as err:  # noqa: BLE001 - by type only
                _LOGGER.warning("Firmware update failed (%s)", type(err).__name__)
                self._end(item, "internal")
                state = "failed"
            await self._async_save()
        await self._async_finish(run, state)

    @staticmethod
    def _end(
        item: RunItem, reason: str, detail: str = "", *, skipped: bool = False
    ) -> None:
        if not skipped:
            item.failed_at = str(item.step)
        item.step = Step.SKIPPED if skipped else Step.FAILED
        item.reason, item.detail, item.since = reason, detail, time.time()

    async def _async_finish(self, run: Run, state: str) -> None:
        run.state, run.finished_at, run.stopping = state, time.time(), False
        await self._async_save()
        self._notify(run)

    async def _async_save(self) -> None:
        if self.run is not None:
            await async_save_quietly(self._store, asdict(self.run), "Router update")

    async def _async_step(self, item: RunItem, step: Step) -> None:
        item.step, item.since = step, time.time()
        await self._async_save()

    async def _async_update(self, run: Run, item: RunItem, actor: Actor) -> None:
        """All steps for one router; FirmwareError ends the run."""
        core = self._core()
        router_id = self._router_id(core, item.entry_id)
        context = Context(user_id=actor.user_id)
        async with async_manual_action(
            self.hass,
            item.entry_id,
            ManualAction.ROUTER_FIRMWARE,
            TARGET_SYSTEM,
            context,
        ) as outcome:
            outcome.note(
                Change(
                    kind="router.firmware",
                    ref="firmware",
                    before=item.installed,
                    after=item.target,
                    final=True,
                )
            )
            await self._async_step(item, Step.CHECKING)
            before = await self._async_ask(router_id, shell.state_command())
            if before.values.get("version") != item.installed:
                raise FirmwareError("version_changed")
            if not before.packages or not before.values.get("boot"):
                raise FirmwareError("no_answer")
            had_internet = self._wan_connected(item.entry_id)
            if run.backup:
                await self._async_step(item, Step.BACKUP)
                await self._async_backup(core, router_id, item, actor)
            try:
                await self._async_step(item, Step.BUILDING)
                await self._async_build(router_id, run, item)
                await self._async_step(item, Step.INSTALLING)
                await self._async_install(router_id, item)
            except Exception:
                if item.step not in WRITING:
                    with contextlib.suppress(Exception):
                        await self._async_ask(router_id, shell.cleanup_command())
                raise
            await self._async_step(item, Step.RESTARTING)
            after = await self._async_wait(router_id, item, before.values["boot"])
            await self._async_step(item, Step.VERIFYING)
            missing = before.packages - (after.packages or frozenset())
            if missing:
                raise FirmwareError("packages_missing", "\n".join(sorted(missing)))
            await self._async_answers(item.entry_id, had_internet)

    async def _async_backup(
        self, core: Any, router_id: str, item: RunItem, actor: Actor
    ) -> None:
        try:
            result = await core.manager.api(1).async_create_backup(
                router_id,
                reason=BackupReason.PRE_FIRMWARE_UPDATE,
                actor=actor,
                note=f"OpenWrt {item.installed} -> {item.target}",
            )
        except ConfigApiError as err:
            raise FirmwareError(
                "backup_failed", str(err.details.get("reason", ""))
            ) from err
        if result.record.status is not VersionStatus.OK:
            raise FirmwareError("backup_failed", str(result.record.status))

    async def _async_build(self, router_id: str, run: Run, item: RunItem) -> None:
        """owut has the image built, loads it and checks its SHA-256.

        Until the image is there a stop still ends this router untouched.
        """
        reply = await self._async_ask(router_id, shell.download_command(item.target))
        if reply.error:
            raise FirmwareError(reply.error)
        end = time.monotonic() + self.timing.build_max
        lost = 0
        while time.monotonic() < end:
            await asyncio.sleep(self.timing.build_poll)
            if run.stopping:
                raise FirmwareError("stopped")
            try:
                reply = await self._async_ask(
                    router_id, shell.download_status_command()
                )
            except FirmwareError:
                lost += 1
                if lost >= 6:  # nothing was written: give up
                    raise
                continue
            lost = 0
            state = reply.values.get("state")
            if state == "done":
                return
            if state != "running":
                raise FirmwareError("build_failed", reply.log)
        raise FirmwareError("build_timeout")

    async def _async_install(self, router_id: str, item: RunItem) -> None:
        try:
            reply = await self._async_ask(
                router_id, shell.install_command(item.installed), self.timing.check
            )
        except FirmwareError as err:
            if err.reason not in ("unreachable", "no_answer"):
                raise
            # The answer may be lost although the router has started writing:
            # the version it comes back with decides.
            _LOGGER.debug("Firmware: no answer to the install command")
            return
        if reply.error:
            raise FirmwareError(reply.error, reply.log)

    async def _async_wait(
        self, router_id: str, item: RunItem, boot: str
    ) -> shell.Reply:
        """Until the router is back with the new release."""
        end = time.monotonic() + self.timing.restart_max
        await asyncio.sleep(self.timing.restart_first)
        while time.monotonic() < end:
            try:
                reply = await self._async_ask(router_id, shell.state_command())
            except FirmwareError as err:
                if err.reason == "host_key":
                    raise
                reply = None  # still restarting
            if reply is not None and reply.packages:
                values = reply.values
                if values.get("version") == item.target:
                    return reply
                if values.get("sysupgrade"):
                    raise FirmwareError("install_refused")
                if values.get("boot") not in (None, boot):
                    raise FirmwareError("old_version")
            await asyncio.sleep(self.timing.restart_poll)
        raise FirmwareError("not_back")

    async def _async_answers(self, entry_id: str, had_internet: bool) -> None:
        """Until Home Assistant can poll the router (and the WAN is up again)."""
        end = time.monotonic() + self.timing.answer_max
        reason = "not_polled"
        while time.monotonic() < end:
            coordinator = self._coordinator(entry_id)
            if coordinator is not None:
                coordinator.request_board_refresh()
                await coordinator.async_refresh()
                if coordinator.last_update_success:
                    if not had_internet or self._wan_connected(entry_id):
                        return
                    reason = "no_internet"
            await asyncio.sleep(self.timing.answer_poll)
        raise FirmwareError(reason)

    # --- helpers -----------------------------------------------------------------

    def _coordinator(self, entry_id: str) -> Any:
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.state is not ConfigEntryState.LOADED:
            return None
        return getattr(getattr(entry, "runtime_data", None), "coordinator", None)

    def _wan_connected(self, entry_id: str) -> bool:
        data = getattr(self._coordinator(entry_id), "data", None)
        return getattr(data, "wan_connected", False) is True

    def _core(self) -> Any:
        if not firmware_released() and not self._trial():
            raise FirmwareError("not_released")
        from .enterprise_core import async_get_core

        core = async_get_core(self.hass)
        if core is None or core.closed or not core.loaded:
            raise FirmwareError("core_not_running")
        return core

    @staticmethod
    def _router_id(core: Any, entry_id: str) -> str:
        with _refusals_as_codes():
            return str(core.manager.api(1).registry.get_by_entry(entry_id).router_id)

    async def _async_ask(
        self, router_id: str, command: str, timeout: float | None = None
    ) -> shell.Reply:
        """One command over SSH with the confirmed host key."""
        core = self._core()
        if not firmware_released() and not any(
            router_released(entry.entry_id)
            and self._router_id(core, entry.entry_id) == router_id
            for entry in self.hass.config_entries.async_entries(DOMAIN)
        ):
            raise FirmwareError("not_released")
        security = core.security
        try:
            result = await security.async_ssh_run(
                router_id, command, timeout or self.timing.short, False, _MAX_OUTPUT
            )
        except OpenWrtHostKeyError as err:
            pending = err.reason == "pin_pending"
            raise FirmwareError("host_key_pending" if pending else "host_key") from err
        except OpenWrtAuthError as err:
            raise FirmwareError("login_refused") from err
        except (OpenWrtConnectionError, OpenWrtTimeoutError) as err:
            raise FirmwareError("unreachable") from err
        except ConfigApiError as err:
            raise FirmwareError("unreachable") from err
        reply = shell.parse_output(result.stdout)
        if "ok" not in reply.values and reply.error is None:
            raise FirmwareError("no_answer")
        return reply

    def _notify(self, run: Run) -> None:
        from homeassistant.components.persistent_notification import async_create

        german = str(getattr(self.hass.config, "language", "en")).startswith("de")
        title, message = notification_text(run, german)
        try:
            async_create(
                self.hass, message, title=title, notification_id=NOTIFICATION_ID
            )
        except Exception as err:  # noqa: BLE001 - the run is stored anyway
            _LOGGER.debug("Firmware: no notification (%s)", type(err).__name__)


def notification_text(run: Run, german: bool) -> tuple[str, str]:
    """Title and text of the message at the end of a run."""
    done = sum(item.step == Step.DONE for item in run.items)
    failed = [item.title for item in run.items if item.step == Step.FAILED]
    if german:
        text = f"{done} von {len(run.items)} Routern aktualisiert."
        if failed:
            text += (
                f" Angehalten bei: {', '.join(failed)}. Der Grund steht im Panel unter "
                "„Router-Updates“."
            )
        elif run.state == "stopped":
            text += " Der Rest wurde auf Wunsch nicht begonnen."
        return "OpenWrt-Updates", text
    text = f"{done} of {len(run.items)} routers updated."
    if failed:
        text += f" Stopped at: {', '.join(failed)}. The panel shows the reason."
    elif run.state == "stopped":
        text += " The rest was not started, as requested."
    return "OpenWrt updates", text


def updating_routers(hass: HomeAssistant) -> frozenset[str]:
    """Entry ids of the routers that are being written or restart right now.

    Read from memory only. Such a router does not answer on purpose, and it
    must not lose power: whoever gives advice asks here first.
    """
    updater = hass.data.get(DATA_KEY)
    run = updater.run if isinstance(updater, FirmwareUpdater) else None
    if run is None or run.state != "running":
        return frozenset()
    return frozenset(item.entry_id for item in run.items if item.step in WRITING)


async def async_get_updater(hass: HomeAssistant) -> FirmwareUpdater:
    """The one updater of this Home Assistant, with its last run."""
    updater = hass.data.get(DATA_KEY)
    if not isinstance(updater, FirmwareUpdater):
        updater = hass.data[DATA_KEY] = FirmwareUpdater(hass)
    await updater.async_load()
    return updater
