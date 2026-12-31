"""Firewall of all routers: read, preview, try, save (docs/firewall.md).

One :class:`Firewall` per Home Assistant. Reading happens when somebody looks
at it, never in a poll. Changes are off until an administrator allows them
(:attr:`Firewall.enabled`, stored). A change then runs like this:

1. **Preview**: read every chosen router over SSH, apply the operations to a
   copy, refuse what would lock Home Assistant out or open the network to the
   internet (:mod:`fw_model`). Nothing changes on a router.
2. **Try**: set it on the routers, not saved. From here every router goes back
   by itself after :data:`fw_shell.WINDOW_S` seconds.
3. **Check**: the routers have exactly what was planned, every router still
   takes *new* connections. If not, everything is taken back at once.
4. **Wait** for the person: "keep" or "back". Whoever locked themselves out
   cannot press "keep", and the routers go back.
5. **Save** on all routers. The file from before is kept for an undo.

After a restart of Home Assistant a run is not continued.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
import secrets
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, field
from typing import Any, Final

from homeassistant.config_entries import SOURCE_IGNORE, ConfigEntryState
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from . import fw_model as model
from . import fw_shell as shell
from .api import (
    OpenWrtAuthError,
    OpenWrtResponseError,
    _parse_uci_show,
    async_firewall_command,
    async_router_reachable,
)
from .change_log import (
    Change,
    ChangeError,
    ChangeUnknownError,
    Item,
    async_get_changes,
    async_register_undo,
)
from .const import CONF_HOST, DOMAIN, is_switch_entry
from .heal_guard import ManualAction, async_manual_action
from .store_guard import async_save_quietly
from .topology_mesh import gateway_keys

_LOGGER = logging.getLogger(__name__)

DATA_KEY: Final = f"{DOMAIN}_firewall"
STORE_KEY: Final = f"{DOMAIN}.firewall"
STORE_VERSION: Final = 1
TARGET: Final = "firewall"
# In the list of changes (change_log.py): the file as a whole.
KIND_RULE: Final = "firewall.rule"
REF_FILE: Final = "config"

KEEP_S: Final = 600.0
KEEP_FAILED_S: Final = 60.0
REFRESH_MIN_S: Final = 5.0
READ_TIMEOUT_S: Final = 40
PREVIEW_S: Final = 600.0
# Files kept per router for an undo, newest last.
KEPT_FILES: Final = 20
MAX_FILE: Final = 256 * 1024

# Run states
RUNNING: Final = "running"
DONE: Final = "done"
FAILED: Final = "failed"  # nothing was changed
REVERTED: Final = "reverted"  # tried, and back to the old rules
MIXED: Final = "mixed"  # some routers saved it, some did not
INTERRUPTED: Final = "interrupted"  # Home Assistant restarted

# Phases
APPLYING: Final = "applying"
CHECKING: Final = "checking"
WAITING: Final = "waiting"
SAVING: Final = "saving"
GOING_BACK: Final = "going_back"


@dataclass(frozen=True, slots=True)
class Timing:
    """Seconds; the tests use shorter ones."""

    window: int = shell.WINDOW_S
    first_look: float = 4.0
    poll: float = 3.0
    check: float = 60.0  # from the first apply
    save_margin: float = 15.0  # nothing is saved this close to the window's end
    settle: float = 45.0  # after the window, for routers that go back


class FirewallError(Exception):
    """A refused request; ``reason`` is a fixed code, never router data."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class _RouterError(Exception):
    """One router cannot; ``code`` is a fixed code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(slots=True)
class RouterItem:
    """One router of a run."""

    entry_id: str
    title: str
    state: str = "waiting"  # waiting, tried, saved, old, unclear, error
    reason: str | None = None


@dataclass(slots=True)
class Run:
    """The running or the last change."""

    id: str
    started_at: float
    routers: list[RouterItem]
    changes: list[dict[str, Any]] = field(default_factory=list)
    title: str = ""  # what the person asked for, as the panel said it
    undo: bool = False
    state: str = RUNNING
    phase: str = APPLYING
    reason: str | None = None
    until: float | None = None
    finished_at: float | None = None

    def item(self, entry_id: str) -> RouterItem:
        """The router's entry."""
        return next(r for r in self.routers if r.entry_id == entry_id)


@dataclass(slots=True)
class _Plan:
    """What one router gets."""

    entry_id: str
    title: str
    md5: str
    data: str  # uci batch lines, or the file of an undo
    want: model.Config
    ssh_port: int
    before: str  # fingerprints of the rules
    after: str
    file: str | None  # for an undo; None = could not be read exactly
    restore: bool = False


@dataclass(slots=True)
class _Preview:
    made_at: float
    plans: list[_Plan]
    changes: list[dict[str, Any]]


def _digest(print_: str) -> str:
    """A fingerprint in the list of changes; without the prefix it looks like a key."""
    return f"sha256:{print_}"


def fingerprint(config: model.Config) -> str:
    """The rules as one short word; the same over ubus and SSH."""
    text = "\n".join(model._content(section) for section in config)
    return hashlib.sha256(text.encode()).hexdigest()[:32]


class Firewall:
    """Reads, compares and changes the firewall of every router."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        store: Any = None,
        timing: Timing | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """Nothing is read or sent here."""
        self.hass = hass
        self.timing = timing or Timing()
        self.enabled = False
        self.roles: dict[str, str] = {}
        self.run: Run | None = None
        self._kept: dict[str, list[dict[str, str]]] = {}
        # The private flag: a firewall file names devices of the home.
        self._store = store or Store(hass, STORE_VERSION, STORE_KEY, private=True)
        self._clock = clock
        self._raw: dict[str, tuple[float, float, str, Mapping[str, Any]]] = {}
        self._lock = asyncio.Lock()
        self._previews: dict[str, _Preview] = {}
        self._decision: asyncio.Future[bool] | None = None

    # --- store -------------------------------------------------------------------

    async def async_load(self) -> None:
        """Read the settings and the last run; a cut off run has ended."""
        raw = await self._store.async_load()
        if not isinstance(raw, Mapping):
            return
        self.enabled = raw.get("enabled") is True
        roles = raw.get("roles")
        if isinstance(roles, Mapping):
            self.roles = {str(z): r for z, r in roles.items() if r in model.CHOOSABLE}
        kept = raw.get("kept")
        if isinstance(kept, Mapping):
            self._kept = {str(e): list(files) for e, files in kept.items()}
        try:
            if isinstance(run := raw.get("run"), Mapping):
                self.run = Run(
                    **{**run, "routers": [RouterItem(**r) for r in run["routers"]]}
                )
        except (KeyError, TypeError) as err:
            _LOGGER.warning("Last firewall change not read (%s)", type(err).__name__)
        if self.run is not None and self.run.state == RUNNING:
            # Nobody confirmed, so the routers go back by themselves. Only
            # while saving, or in an undo, some may have the new rules.
            unsure = self.run.phase == SAVING
            for item in self.run.routers:
                if item.state == "tried":
                    item.state = "unclear" if unsure else "old"
            await self._async_finish(self.run, MIXED if unsure else INTERRUPTED)

    async def _async_save(self) -> None:
        await async_save_quietly(
            self._store,
            {
                "enabled": self.enabled,
                "roles": self.roles,
                "kept": self._kept,
                "run": asdict(self.run) if self.run else None,
            },
            "Firewall change",
        )

    async def async_settings(
        self,
        *,
        enabled: bool | None = None,
        roles: Mapping[str, str | None] | None = None,
    ) -> None:
        """Allow changes, or say what a network is for (None = guess again)."""
        if enabled is not None:
            self.enabled = enabled
            self._previews.clear()
        for zone, role in (roles or {}).items():
            if role is None:
                self.roles.pop(zone, None)
            else:
                self.roles[zone] = role
        await self._async_save()

    # --- routers -----------------------------------------------------------------

    def _entries(self) -> list[Any]:
        return [
            entry
            for entry in self.hass.config_entries.async_entries(DOMAIN)
            if not is_switch_entry(entry)
            and entry.disabled_by is None
            and entry.source != SOURCE_IGNORE
        ]

    @staticmethod
    def _runtime(entry: Any) -> Any:
        if entry is None or entry.state is not ConfigEntryState.LOADED:
            return None
        return getattr(entry, "runtime_data", None)

    def _api(self, entry_id: str) -> Any:
        runtime = self._runtime(self.hass.config_entries.async_get_entry(entry_id))
        if runtime is None:
            raise _RouterError("no_answer")
        return runtime.api

    def _gateways(self) -> set[str]:
        fleet = []
        for entry in self._entries():
            data = getattr(
                getattr(self._runtime(entry), "coordinator", None), "data", None
            )
            if data is not None:
                fleet.append((entry.entry_id, str(entry.data.get(CONF_HOST, "")), data))
        return set(gateway_keys(fleet))

    def _service_on(self, entry: Any) -> bool | None:
        """Does the firewall start with the router? None = not known."""
        data = getattr(getattr(self._runtime(entry), "coordinator", None), "data", None)
        for service in getattr(data, "services", None) or ():
            if service.get("name") == "firewall":
                found = service.get("enabled")
                return found if isinstance(found, bool) else None
        return None

    # --- reading -----------------------------------------------------------------

    async def _async_read(self, entry: Any) -> tuple[str, Mapping[str, Any]]:
        try:
            async with asyncio.timeout(READ_TIMEOUT_S):
                raw = await self._api(entry.entry_id).async_read_firewall()
            return "ok", raw
        except OpenWrtResponseError:
            return "unreadable", {}
        except Exception as err:  # noqa: BLE001 - the panel says "not reachable"
            _LOGGER.debug("Firewall not read (%s)", type(err).__name__)
            return "unreachable", {}

    @callback
    def forget(self, entry_id: str) -> None:
        """The kept answer of this router is out of date."""
        self._raw.pop(entry_id, None)

    async def async_view(self, *, refresh: bool = False) -> dict[str, Any]:
        """Everything the panel shows (administrators only)."""
        async with self._lock:
            entries = self._entries()
            for gone in set(self._raw) - {e.entry_id for e in entries}:
                del self._raw[gone]

            def due(entry_id: str) -> bool:
                if (kept := self._raw.get(entry_id)) is None:
                    return True
                keep = KEEP_S if kept[2] == "ok" else KEEP_FAILED_S
                age = time.monotonic() - kept[0]
                return age >= (REFRESH_MIN_S if refresh else keep)

            todo = [e for e in entries if due(e.entry_id)]
            answers = await asyncio.gather(*(self._async_read(e) for e in todo))
            for entry, (state, raw) in zip(todo, answers, strict=True):
                self._raw[entry.entry_id] = (time.monotonic(), time.time(), state, raw)
            read = {e.entry_id: self._raw[e.entry_id] for e in entries}
        gateways = self._gateways()
        reports: dict[str, dict[str, Any]] = {}
        for entry in entries:
            _, read_at, state, raw = read[entry.entry_id]
            report = (
                model.analyse(raw, self.roles, enabled=self._service_on(entry))
                if state == "ok"
                else {"state": state, "networks": [], "access": [], "findings": []}
            )
            reports[entry.entry_id] = {
                "id": entry.entry_id,
                "name": entry.title,
                "gateway": entry.entry_id in gateways,
                "read_at": read_at,
                **report,
            }
        return {
            **self.status(),
            "roles": self.roles,
            "routers": sorted(reports.values(), key=lambda r: not r["gateway"]),
            "differences": model.compare(reports),
            "devices": self._devices(),
        }

    def _devices(self) -> list[dict[str, Any]]:
        """Known devices, for names instead of addresses and for the form."""
        from .port_openings_views import _device, _devices, _loaded

        found = []
        for ip, attrs in _devices(self.hass, _loaded(self.hass)).items():
            device = _device(attrs) or {}
            name = (
                device.get("ha_name")
                or device.get("hostname")
                or device.get("manufacturer")
            )
            found.append({"ip": ip, "mac": attrs["mac"], "name": name})
        return sorted(found, key=lambda d: (d["name"] is None, str(d["name"]).lower()))

    def status(self) -> dict[str, Any]:
        """The short answer while a change runs; asks no router."""
        run = self.run
        return {
            "enabled": self.enabled,
            "now": self._clock(),
            "run": asdict(run) if run else None,
            "can_undo": self._undoable() != [],
        }

    # --- preview -----------------------------------------------------------------

    async def _async_ask(
        self, entry_id: str, command: str, data: str | None = None
    ) -> shell.Reply:
        try:
            output = await async_firewall_command(
                self._api(entry_id), command, None if data is None else data.encode()
            )
        except _RouterError:
            raise
        except OpenWrtAuthError:
            raise _RouterError("login_refused") from None
        except Exception as err:  # noqa: BLE001 - type only
            _LOGGER.debug("Firewall: no answer (%s)", type(err).__name__)
            raise _RouterError("no_answer") from None
        reply = shell.parse_output(output)
        if reply.error:
            raise _RouterError(reply.error)
        if not reply.ok:  # no shell of a router, or cut off
            raise _RouterError("no_answer")
        return reply

    async def _async_facts(
        self, entry_id: str
    ) -> tuple[shell.Reply, model.Config, list[Mapping[str, Any]]]:
        """The saved configuration, read for a change."""
        reply = await self._async_ask(entry_id, shell.read_command())
        if reply.state == shell.STATE_APPLIED:
            raise _RouterError("busy")
        if reply.values.get("unsaved") != "no":
            raise _RouterError("unsaved_changes")
        if reply.values.get("running") != "yes":
            raise _RouterError("not_running")
        try:
            async with asyncio.timeout(READ_TIMEOUT_S):
                raw = await self._api(entry_id).async_read_firewall()
        except Exception as err:  # noqa: BLE001 - type only
            _LOGGER.debug("Firewall: no interfaces (%s)", type(err).__name__)
            raise _RouterError("no_answer") from None
        interfaces = [i for i in raw.get("interfaces") or () if isinstance(i, Mapping)]
        config = model.load(_parse_uci_show(reply.show, "firewall"))
        if not interfaces or not config:
            raise _RouterError("unreadable")
        return reply, config, interfaces

    def _judge(
        self,
        entry_id: str,
        reply: shell.Reply,
        old: model.Config,
        new: model.Config,
        interfaces: list[Mapping[str, Any]],
    ) -> tuple[dict[str, Any], int]:
        port = reply.values.get("sshport", "")
        ssh_port = int(port) if port.isdigit() else 22
        verdict = model.judge(
            old,
            new,
            interfaces,
            self.roles,
            client=reply.values.get("client", ""),
            client_device=reply.values.get("device", ""),
            ports={ssh_port, self._api(entry_id)._port},
        )
        return verdict, ssh_port

    async def async_preview(
        self, routers: Iterable[str], ops: list[Mapping[str, Any]]
    ) -> dict[str, Any]:
        """Plan a change on these routers; nothing is changed.

        Raises:
            FirewallError: changes are off, a run is under way, unknown router.
        """
        self._check_free()
        titles = {e.entry_id: e.title for e in self._entries()}
        chosen = list(dict.fromkeys(routers))
        if not chosen or not set(chosen) <= set(titles):
            raise FirewallError("unknown_router")

        async def one(entry_id: str) -> tuple[dict[str, Any], _Plan | None]:
            row: dict[str, Any] = {
                "id": entry_id,
                "name": titles[entry_id],
                "error": None,
                "detail": None,
                "changes": [],
                "warnings": [],
            }
            try:
                reply, old, interfaces = await self._async_facts(entry_id)
                new = model.apply_ops(
                    old,
                    interfaces,
                    ops,
                    lambda: f"{model.PREFIX}{secrets.token_hex(4)}",
                )
                verdict, ssh_port = self._judge(entry_id, reply, old, new, interfaces)
                plan = _Plan(
                    entry_id,
                    titles[entry_id],
                    reply.values.get("md5", ""),
                    model.batch(old, new),
                    new,
                    ssh_port,
                    fingerprint(old),
                    fingerprint(new),
                    _exact(reply),
                )
            except (_RouterError, model.PlanError) as err:
                row["error"] = err.code
                row["detail"] = getattr(err, "detail", None)
                return row, None
            return {**row, **verdict}, plan

        rows = await asyncio.gather(*(one(e) for e in chosen))
        plans = [plan for _, plan in rows if plan is not None]
        # A router that already has it is no reason to stop the others.
        stops = [r for r, _ in rows if r["error"] not in (None, "nothing_changes")]
        token = None
        if plans and not stops:
            token = secrets.token_urlsafe(16)
            now = time.monotonic()
            self._previews = {
                t: p for t, p in self._previews.items() if now - p.made_at < PREVIEW_S
            }
            changes = [
                {**c, "router": r["name"]} for r, _ in rows for c in r["changes"]
            ]
            self._previews[token] = _Preview(now, plans, changes)
        return {"token": token, "routers": [row for row, _ in rows]}

    # --- start and decide ----------------------------------------------------------

    def _check_free(self) -> None:
        if not self.enabled:
            raise FirewallError("not_allowed")
        if self.run is not None and self.run.state == RUNNING:
            raise FirewallError("busy")

    def _others_at_work(self) -> bool:
        """A router update or a new Wi-Fi password is being written."""
        from .firmware_engine import DATA_KEY as FIRMWARE_KEY
        from .wifi_pass_engine import wifi_password_running

        update = getattr(self.hass.data.get(FIRMWARE_KEY), "run", None)
        return getattr(update, "state", None) == "running" or wifi_password_running(
            self.hass
        )

    def start(self, token: str, context: Context, title: str = "") -> None:
        """Try a previewed change; :meth:`status` shows how it goes."""
        self._check_free()
        preview = self._previews.pop(token, None)
        if preview is None or time.monotonic() - preview.made_at > PREVIEW_S:
            raise FirewallError("preview_expired")
        self._begin(preview.plans, preview.changes, context, title=title)

    def _begin(
        self,
        plans: list[_Plan],
        changes: list[dict[str, Any]],
        context: Context,
        *,
        title: str = "",
        unattended: bool = False,
    ) -> asyncio.Task[None]:
        if self._others_at_work():
            raise FirewallError("others_at_work")
        self._previews.clear()
        run = self.run = Run(
            secrets.token_hex(6),
            self._clock(),
            [RouterItem(p.entry_id, p.title) for p in plans],
            changes,
            title=title,
            undo=any(p.restore for p in plans),
        )
        self._decision = self.hass.loop.create_future()
        if unattended:
            self._decision.set_result(True)
        return self.hass.async_create_background_task(
            self._async_run(run, plans, context), f"{DOMAIN} firewall"
        )

    def decide(self, run_id: str, keep: bool) -> None:
        """The person says "keep" or "back"."""
        run = self.run
        if run is None or run.id != run_id or run.state != RUNNING:
            raise FirewallError("not_running")
        if keep and run.phase != WAITING:
            raise FirewallError("not_ready")
        if self._decision is not None and not self._decision.done():
            self._decision.set_result(keep)

    async def async_dismiss(self) -> None:
        """Forget the result once it was read."""
        if self.run is not None and self.run.state == RUNNING:
            raise FirewallError("busy")
        self.run = None
        await self._async_save()

    # --- undo ------------------------------------------------------------------------

    def _undoable(self) -> list[str]:
        """The routers of the last change that can go back to before it."""
        run = self.run
        if run is None or run.state not in (DONE, MIXED) or run.undo:
            return []
        saved = [r.entry_id for r in run.routers if r.state == "saved"]
        kept = {
            e for e in saved if any(k["run"] == run.id for k in self._kept.get(e, ()))
        }
        return saved if kept == set(saved) else []

    async def async_undo(self, context: Context) -> None:
        """Try the files from before the last change; the person confirms."""
        self._check_free()
        run = self.run
        chosen = self._undoable()
        if run is None or not chosen:
            raise FirewallError("no_undo")
        files = {
            e: next(k for k in self._kept[e] if k["run"] == run.id) for e in chosen
        }
        plans = await asyncio.gather(
            *(self._async_restore_plan(e, files[e]) for e in chosen)
        )
        self._check_free()
        changes = [{**c, "allowed": not c["allowed"]} for c in run.changes]
        self._begin(list(plans), changes, context, title=run.title)

    # --- the list of changes ---------------------------------------------------------

    def _change(self, run: Run, plan: _Plan) -> Change:
        """What this run does to one router, for the list of changes."""
        return Change(
            kind=KIND_RULE,
            ref=REF_FILE,
            name=run.title,
            before=_digest(plan.before),
            after=_digest(plan.after),
            detail={"undo": True} if run.undo else {},
            group=run.id,
            final=plan.file is None,
        )

    async def async_digest(self, entry_id: str) -> str:
        """Today's rules of a router as a fingerprint.

        Raises:
            ChangeUnknownError: a change is on trial, or no answer.
        """
        if self.run is not None and self.run.state == RUNNING:
            raise ChangeUnknownError
        entry = self.hass.config_entries.async_get_entry(entry_id)
        state, raw = await self._async_read(entry)
        if entry is None or state != "ok":
            raise ChangeUnknownError
        return _digest(fingerprint(model.load(raw.get("firewall") or {})))

    async def async_put_back(
        self, change: Item, together: Iterable[Item], context: Context
    ) -> None:
        """Take a change from the list back, on all its routers at once.

        Nobody has to confirm: the routers go back by themselves if Home
        Assistant does not reach every one of them with the old rules.

        Raises:
            FirewallError: refused, nothing was changed.
            ChangeError: it did not work on every router.
        """
        self._check_free()
        if await self.async_digest(change.entry_id) == change.before:
            return  # done together with the router before

        async def one(item: Item) -> _Plan | None:
            files = [
                k
                for k in self._kept.get(item.entry_id, ())
                if _digest(k["before"]) == item.before
            ]
            try:
                if not files:
                    raise FirewallError("no_undo")
                kept = {
                    "file": files[-1]["file"],
                    "after": str(item.after).removeprefix("sha256:"),
                }
                return await self._async_restore_plan(item.entry_id, kept)
            except FirewallError:
                if item is change:
                    raise
                return None  # the list asks for this router by itself

        items = [change, *(i for i in together if i.entry_id != change.entry_id)]
        found = await asyncio.gather(*(one(i) for i in items))
        self._check_free()
        plans = [plan for plan in found if plan is not None]
        task = self._begin(plans, [], context, title=change.name, unattended=True)
        run = self.run
        await asyncio.shield(task)
        if run is None or run.state != DONE:
            reason = run.reason if run else None
            if reason == "repair_running":
                raise ChangeError(reason)
            mixed = run is not None and run.state == MIXED
            raise ChangeError("firewall_unclear" if mixed else "firewall_went_back")

    async def _async_restore_plan(
        self, entry_id: str, kept: Mapping[str, str]
    ) -> _Plan:
        """The file ``kept`` for this router, if nobody changed it since."""
        try:
            reply, now, interfaces = await self._async_facts(entry_id)
            if fingerprint(now) != kept["after"]:
                raise FirewallError("changed_since")
            old = model.load(kept_config(kept))
            _, ssh_port = self._judge(entry_id, reply, now, old, interfaces)
        except _RouterError as err:
            raise FirewallError(err.code) from None
        except model.PlanError as err:
            raise FirewallError(err.code) from None
        title = next(e.title for e in self._entries() if e.entry_id == entry_id)
        return _Plan(
            entry_id,
            title,
            reply.values.get("md5", ""),
            kept["file"],
            old,
            ssh_port,
            fingerprint(now),
            fingerprint(old),
            _exact(reply),
            restore=True,
        )

    # --- the run ----------------------------------------------------------------------

    async def _async_run(self, run: Run, plans: list[_Plan], context: Context) -> None:
        state = FAILED
        try:
            await self._async_save()
            async with contextlib.AsyncExitStack() as stack:
                outcomes = [
                    await stack.enter_async_context(
                        async_manual_action(
                            self.hass,
                            plan.entry_id,
                            ManualAction.FIREWALL_CHANGE,
                            TARGET,
                            context,
                        )
                    )
                    for plan in plans
                ]
                for plan, outcome in zip(plans, outcomes, strict=True):
                    outcome.note(self._change(run, plan))
                try:
                    state = await self._async_change(run, plans)
                finally:
                    for plan, outcome in zip(plans, outcomes, strict=True):
                        now = run.item(plan.entry_id).state
                        unsure = now == "tried" and run.phase == SAVING
                        if now not in ("saved", "unclear") and not unsure:
                            outcome.changes.clear()  # the old rules are back
                        outcome.report(now == "saved")
        except HomeAssistantError:  # Self-Healing works on one of the routers
            run.reason = "repair_running"
        except Exception as err:  # noqa: BLE001 - by type only, never the text
            _LOGGER.warning("Firewall change failed (%s)", type(err).__name__)
            run.reason = "internal"
            # Tried ones go back by themselves; a saved one does not.
            if any(r.state in ("tried", "saved") for r in run.routers):
                state = MIXED if run.phase == SAVING else REVERTED
        await self._async_finish(run, state)

    async def _async_finish(self, run: Run, state: str) -> None:
        run.state, run.finished_at, run.until = state, self._clock(), None
        for item in run.routers:
            self.forget(item.entry_id)
        await self._async_save()
        from .port_openings_views import async_forget_openings

        for item in run.routers:
            async_forget_openings(self.hass, item.entry_id)

    async def _async_each(
        self, plans: Iterable[_Plan], work: Callable[[_Plan], Awaitable[None]]
    ) -> dict[str, str | None]:
        """``work`` on all routers at the same time: router -> error or None."""

        async def one(plan: _Plan) -> str | None:
            try:
                await work(plan)
            except _RouterError as err:
                return err.code
            return None

        chosen = list(plans)
        results = await asyncio.gather(*(one(p) for p in chosen))
        return {p.entry_id: r for p, r in zip(chosen, results, strict=True)}

    async def _async_change(self, run: Run, plans: list[_Plan]) -> str:
        """Try, check, wait, save; the final state."""
        others = await self._async_answering(plans)
        began = time.monotonic()
        run.until = self._clock() + self.timing.window

        unsure: set[str] = set()  # sent, and nobody knows whether it arrived

        async def apply(plan: _Plan) -> None:
            command = shell.apply_command(
                plan.md5, restore=plan.restore, window_s=self.timing.window
            )
            try:
                await self._async_ask(plan.entry_id, command, plan.data)
            except _RouterError as err:
                # A lost answer is looked up: it may run already.
                if err.code != "no_answer":
                    raise
                unsure.add(plan.entry_id)
                reply = await self._async_ask(plan.entry_id, shell.status_command())
                unsure.discard(plan.entry_id)
                if reply.state != shell.STATE_APPLIED:
                    raise
            run.item(plan.entry_id).state = "tried"

        errors = await self._async_each(plans, apply)
        if any(errors.values()):
            for entry_id, code in errors.items():
                item = run.item(entry_id)
                if entry_id in unsure:
                    # It may be on trial there: taken back and looked up like
                    # the others, never called unchanged without an answer.
                    item.state, item.reason = "tried", code
                elif code is not None:
                    item.state, item.reason = "error", code
            run.reason = "router"
            return await self._async_back(run, plans, began)

        run.phase = CHECKING
        if (problem := await self._async_check(plans, others, began)) is not None:
            run.reason = problem
            return await self._async_back(run, plans, began)

        run.phase = WAITING
        await self._async_save()
        end = began + self.timing.window - self.timing.save_margin
        keep = False
        if self._decision is not None:
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(max(0.0, end - time.monotonic())):
                    keep = await self._decision
        if not keep:
            decided = self._decision is not None and self._decision.done()
            decided = decided and not self._decision.cancelled()
            run.reason = "taken_back" if decided else "not_confirmed"
            return await self._async_back(run, plans, began)

        run.phase = SAVING
        await self._async_save()
        return await self._async_keep(run, plans, began)

    async def _async_answering(self, plans: list[_Plan]) -> list[str]:
        """The other routers that take connections now, before the change."""
        mine = {p.entry_id for p in plans}
        rest = [
            e.entry_id
            for e in self._entries()
            if e.entry_id not in mine and self._runtime(e) is not None
        ]
        answers = await asyncio.gather(
            *(async_router_reachable(self._api(e)) for e in rest)
        )
        return [e for e, ok in zip(rest, answers, strict=True) if ok]

    async def _async_check(
        self, plans: list[_Plan], others: list[str], began: float
    ) -> str | None:
        """Is everything as planned and reachable? None, or a reason."""

        async def look(plan: _Plan) -> None:
            api = self._api(plan.entry_id)
            if not await async_router_reachable(api, plan.ssh_port):
                raise _RouterError("not_reachable")
            await api.async_release_ssh()  # a new login, not the running one
            reply = await self._async_ask(plan.entry_id, shell.status_command())
            if reply.state != shell.STATE_APPLIED:
                raise _RouterError("not_applied")
            now = model.load(_parse_uci_show(reply.show, "firewall"))
            if not model.same(now, plan.want):
                raise _RouterError("not_as_planned")

        await asyncio.sleep(self.timing.first_look)
        while True:
            errors = set((await self._async_each(plans, look)).values()) - {None}
            answers = await asyncio.gather(
                *(async_router_reachable(self._api(e)) for e in others),
                return_exceptions=True,
            )
            if not errors and all(a is True for a in answers):
                return None
            for final in ("not_as_planned", "not_applied"):
                if final in errors:
                    return final
            if time.monotonic() - began > self.timing.check:
                return "not_reachable" if errors else "others_not_reachable"
            await asyncio.sleep(self.timing.poll)

    async def _async_back(self, run: Run, plans: list[_Plan], began: float) -> str:
        """Take it back everywhere; the final state."""
        run.phase = GOING_BACK
        tried = [p for p in plans if run.item(p.entry_id).state != "error"]

        async def cancel(plan: _Plan) -> None:
            await self._async_ask(plan.entry_id, shell.cancel_command())

        await self._async_each(tried, cancel)
        if not tried:
            return FAILED
        return await self._async_settle(run, tried, began)

    async def _async_keep(self, run: Run, plans: list[_Plan], began: float) -> str:
        """Save on every router, again and again until it is too late."""
        end = began + self.timing.window

        async def confirm(plan: _Plan) -> None:
            while True:
                try:
                    await self._async_ask(plan.entry_id, shell.confirm_command())
                except _RouterError as err:
                    if err.code != "no_answer" or time.monotonic() > end:
                        raise
                    await asyncio.sleep(self.timing.poll)
                    continue
                run.item(plan.entry_id).state = "saved"
                self._remember(run, plan)
                return

        errors = await self._async_each(plans, confirm)
        if not any(errors.values()):
            return DONE
        run.reason = "not_saved"
        rest = [p for p in plans if errors[p.entry_id] is not None]
        return await self._async_settle(run, rest, began)

    async def _async_settle(self, run: Run, plans: list[_Plan], began: float) -> str:
        """Wait until every router says where it stands; the final state."""
        end = began + self.timing.window + self.timing.settle
        left = {p.entry_id: p for p in plans}

        async def look(plan: _Plan) -> None:
            reply = await self._async_ask(plan.entry_id, shell.status_command())
            item = run.item(plan.entry_id)
            if reply.state == shell.STATE_APPLIED:
                raise _RouterError("busy")
            if reply.state == shell.STATE_CONFIRMED:
                item.state = "saved"
                self._remember(run, plan)
            elif reply.state == shell.STATE_REVERT_FAILED:
                item.state, item.reason = "unclear", "revert_failed"
            else:
                item.state = "old"

        while left:
            errors = await self._async_each(left.values(), look)
            left = {e: p for e, p in left.items() if errors[e] is not None}
            if not left or time.monotonic() > end:
                break
            await asyncio.sleep(self.timing.poll)
        for entry_id in left:
            # Not one answer until long after the window: it went back by
            # itself, but nobody has seen it.
            item = run.item(entry_id)
            item.state, item.reason = "unclear", "no_answer"
        states = {r.state for r in run.routers}
        if states == {"saved"}:
            return DONE
        return MIXED if states & {"saved", "unclear"} else REVERTED

    def _remember(self, run: Run, plan: _Plan) -> None:
        """Keep the file from before for an undo."""
        if plan.file is None:
            return
        entry = {
            "run": run.id,
            "before": plan.before,
            "after": plan.after,
            "file": plan.file,
        }
        self._kept[plan.entry_id] = [
            *self._kept.get(plan.entry_id, ()),
            entry,
        ][-KEPT_FILES:]


_REFUSED: Final = {
    "not_allowed": "firewall_off",
    "others_at_work": "busy",
    "changed_since": "is_changed",
    "no_undo": "firewall_no_file",
}
_SAME: Final = frozenset({"busy", "unsaved_changes", "no_answer"})


async def _rule_state(hass: HomeAssistant, change: Item) -> str:
    engine = hass.data.get(DATA_KEY)
    if not isinstance(engine, Firewall):
        raise ChangeUnknownError
    return await engine.async_digest(change.entry_id)


async def _rule_back(hass: HomeAssistant, change: Item, context: Context) -> None:
    engine, log = hass.data.get(DATA_KEY), async_get_changes(hass)
    if not isinstance(engine, Firewall) or log is None:
        raise ChangeError("is_unknown")
    together = [i for i in log.recent(kind=KIND_RULE) if i.group == change.group]
    try:
        await engine.async_put_back(change, together, context)
    except ChangeUnknownError:
        raise ChangeError("is_unknown") from None
    except FirewallError as err:
        code = err.reason
        if code not in _SAME:
            code = _REFUSED.get(code, "firewall_refused")
        raise ChangeError(code) from err


@callback
def async_register_firewall_undo(hass: HomeAssistant) -> None:
    """Firewall changes are taken back with the file from before."""
    async_register_undo(hass, KIND_RULE, state=_rule_state, undo=_rule_back)


def _exact(reply: shell.Reply) -> str | None:
    """The file, when it arrived byte for byte."""
    data = reply.file.encode()
    if len(data) > MAX_FILE or hashlib.md5(data).hexdigest() != reply.values.get("md5"):
        return None
    return reply.file


def kept_config(kept: Mapping[str, str]) -> dict[str, Any]:
    """The sections of a kept file, in the shape of ``uci get``."""
    import shlex

    found: dict[str, dict[str, Any]] = {}
    section: dict[str, Any] | None = None
    for line in kept["file"].splitlines():
        try:
            words = shlex.split(line, comments=True)
        except ValueError:
            raise FirewallError("no_undo") from None
        if not words:
            continue
        if words[0] == "config" and len(words) in (2, 3):
            name = words[2] if len(words) == 3 else f"cfg{len(found):03x}"
            section = found[name] = {".type": words[1], ".index": len(found)}
        elif words[0] == "option" and len(words) == 3 and section is not None:
            section[words[1]] = words[2]
        elif words[0] == "list" and len(words) == 3 and section is not None:
            section.setdefault(words[1], []).append(words[2])
        else:  # valid for uci, but not written by it: never guess
            raise FirewallError("no_undo")
    return found


@callback
def async_get_firewall(hass: HomeAssistant) -> Firewall | None:
    """The one instance, or None before the setup."""
    found = hass.data.get(DATA_KEY)
    return found if isinstance(found, Firewall) else None


async def async_setup_firewall(hass: HomeAssistant) -> None:
    """Create it once per Home Assistant instance."""
    if DATA_KEY in hass.data:
        return
    engine = hass.data[DATA_KEY] = Firewall(hass)
    await engine.async_load()
