"""Self-Healing (Phase 7), package B: the HA store of the remediation records.

Pattern of the other enterprise stores (``tm_store``, ``core_audit``):
``core_store.create_store`` (versioned, migrate function from day one,
private file, atomic writes) and ``core_store.async_load_store`` (an
unreadable, foreign or newer-major file is kept as ``.bak`` / HA's
``.corrupt.`` copy and the module starts empty; the setup never fails), a
delayed save armed at most once, an explicit flush, and HA's own final
write at shutdown. Developer document: ``docs/self-healing.md`` §5.

Store ``openwrt_router.self_healing`` (version 1.3), data:

* ``saved_at`` (wall time of the write) and ``write_seq`` (counts every
  payload; the write-before-act check reads it back);
* ``settings``: module switch, loop limits, mode and allowlist per router
  (``heal_model.HealSettings``; default: on, every router in Observe,
  no allowlist);
* ``actions``: one record per remediation action (``RemediationAction``);
* ``loop``: the loop-protection state (``heal_model.LoopState``);
* ``maintenance``: interface and service maintenance windows;
* ``extensions`` (minor 3, C2): the part ``verify`` of each record that has
  one (``actions``: action id -> ``{"verify": ...}``) and the number of
  terminal records ever evicted (``evicted_terminal``, K1-5).

**Minor 3 and downgrade.** A record on disk carries only the fields of
minor 2; whatever minor 3 adds to a record lives in ``extensions``. Release
1.58.x (minor 2) refuses a record with an unknown key but reads only the
top-level sections it knows, so after a downgrade it loads every record
(without its ``verify`` part) and no record counts as damaged; Home
Assistant's ``Store`` hands a newer minor to the migrate function, which
keeps the data. When that release writes, the section is gone: back on
this release the records load with an empty ``verify`` (unknown before
snapshot, never credited) and an eviction count of 0. A damaged section or
entry never drops a record: the record loads without its ``verify`` part,
counts as a damaged part and holds its router (the fleet, if the section
itself is unreadable); an unreadable eviction count counts as "evicted".

**The confirmed neighbours** (docs 18.10, review P2-1): ``approval`` may
carry ``neighbours_confirmed`` (sorted neighbour tokens). It is written only
when not empty, so every record without confirmed neighbours is stored
byte for byte as before, and a file without the key loads with none (no
minor step). Only an approval given while the write path is released has
the key; release 1.59.4 and older refuse such a record as damaged and hold
its router (the safe side).

**Write before act.** :meth:`SelfHealingStore.async_apply_durable` writes
the new state and reads the file back before it reports success; only then
does the record change in memory. Home Assistant's ``Store.async_save``
of Home Assistant up to 2026.12 does not raise when the disk write fails (it
logs ``WriteError`` and returns; from 2027.1 on it raises it, reported here
as ``write_failed``) and no version writes at all while HA stops, so the
read-back is the only proof (``not_durable``). Transitions the table marks ``durable`` (into EXECUTING and
ROLLING_BACK) are refused on the normal path (:meth:`apply`). One durable
step runs at a time; flush and close wait for it, and every payload
written while it is in flight (a delayed write, HA's final write) carries
the in-flight record, so no later write can put the old state back. After
:meth:`async_close` no durable step reports success. The durable step into
EXECUTING also enforces the loop guards (hold, open breaker, cooldown,
attempts in 24 h) and books the attempt in the same write.
:meth:`SelfHealingStore.async_apply_durable_end` writes an end state
together with its outcome (``heal_escalation.apply_outcome``: attempts,
breakers, fleet pause) and stamps ``verify.outcome_at`` in the same write
(I-2), so no read-back shows the end without its outcome. Nothing in this
release calls it (package C2-D2 does).

**Restart.** At load every record goes through
``heal_model.apply_restart_recovery``: in-flight actions become "unknown,
needs verification" and are never executed again; approvals and
preflights are lost. Locks of writes from outside the engine are dropped
(nothing can still run after a restart); dedupe ids, engine locks, terminal
stamps and the holds that terminal records place (unless an admin released
them, ``flags.hold_released``) are rebuilt from the records.

**Holds** (docs §5.1). An action that ran a call and ended with an unknown
outcome or escalated holds its router until an admin releases it; an
unreadable record holds its router (or, if its router id is unreadable,
the fleet) for ``UNREADABLE_HOLD_S``, or until an admin releases it when its
raw state or history still shows EXECUTING, VERIFYING or ROLLING_BACK; a
lost store holds the fleet for ``STORE_LOST_HOLD_S``.
A held router is in Observe: no approval, no Auto-Heal, no write of Risk 1
or more (:class:`RouterHeldError`); read-only diagnostics still run.

**Loss.** A lost, unreadable, newer-major or partly damaged file starts
the affected part empty (settings: the defaults, i.e. Observe), holds as
above, and pauses Auto-Heal fleet-wide for ``LoopLimits.fleet_pause_s``
(24 h by default): attempts and breakers are unknown. A damaged file is
kept as ``.bak``. A file over ``STORE_READ_MAX_BYTES`` is never parsed and
takes the same path as a file that cannot be read (package L1).

**Time.** Waits run on the safety clock (``heal_model.SafetyClock``,
:meth:`SelfHealingStore.now`). While this instance runs it follows the
monotonic clock, so no wall-clock change shortens a cooldown, a hold, a
pause or the life of an attempt counter; after a start it counts wall time
only beyond the highest wall time ever seen, at most one step (900 s).
Terminal records are kept from the safety time they ended
(``loop.terminal_at``), never by their wall stamps.

**Limits** (never a non-terminal action is evicted, and never the terminal
record a hold in force names, so the hold can be rebuilt from it): at most
``MAX_ACTIONS`` records and ``MAX_OPEN_PER_ROUTER`` non-terminal ones per
router (a new action beyond that is refused with :class:`CapacityError`),
terminal records older than ``TERMINAL_RETENTION_S`` are pruned, and the
file stays under ``STORE_MAX_BYTES`` by evicting terminal records oldest
first. If the non-terminal records alone are over the limit, nothing is
evicted (it would not help): a durable write is refused (``over_size``:
the action does not advance) and a delayed write is written anyway and
counted, because dropping an open action would lose it. The size is an
upper-bound estimate from cached record sizes, not a second serialisation.

No secrets: the model refuses secret-named keys and key-material values;
the file holds ids, digests, codes, counts and short router-supplied names.
Blocking I/O (the read-back, the backup copy) runs in the executor.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any, Final

from homeassistant.core import CoreState, HomeAssistant
from homeassistant.helpers.json import prepare_save_json

from . import core_store
from . import heal_escalation as he
from .const import DOMAIN
from .core_models import ROUTER_ID_PREFIX, is_valid_id
from .heal_auto import clean_log
from .heal_model import (
    ATTEMPT_WINDOW_S,
    BACKOFF_STEP_MAX,
    FLEET_HOLD_KEY,
    IN_FLIGHT_STATES,
    LOCK_SOURCE_ENGINE,
    LOCKING_STATES,
    RECENT_ATTEMPTS_MAX,
    TERMINAL_STATES,
    TIME_MAX,
    TRANSITIONS,
    ActionState,
    Actor,
    AttemptRecord,
    BreakerRecord,
    BreakerState,
    ExternalWrite,
    FleetPause,
    HealMode,
    HealModelError,
    HealSettings,
    HoldReason,
    IdempotencyRecord,
    LockHolder,
    LockRecord,
    LoopKey,
    LoopState,
    MaintenanceWindow,
    RemediationAction,
    RiskClass,
    RollbackStatus,
    RouterHold,
    VerifyState,
    apply_restart_recovery,
    hold_reason_for,
    transition,
)

_LOGGER = logging.getLogger(__name__)

HEAL_STORE_KEY: Final = f"{DOMAIN}.self_healing"
HEAL_STORE_VERSION: Final = 1
# minor 2 (review of PR #77): attempt records carry ``recent`` (additive;
# records of minor 1 load with their attempts at ``last_at``)
# minor 3 (C2-B): section ``extensions`` (the part ``verify`` per record, the
# eviction count); records of minor 1 and 2 load with an empty ``verify``
HEAL_STORE_MINOR_VERSION: Final = 3
EXTENSIONS_KEY: Final = "extensions"
# in ``extensions``, only written when not empty; older releases ignore it
AUTO_LOG_KEY: Final = "auto_log"
# record fields stored in ``extensions`` instead of the record (minor 3)
_EXT_FIELDS: Final = ("verify",)
# an eviction count above this is not believed (unreadable: "evicted")
_EVICTED_MAX: Final = 1_000_000_000

STORE_MAX_BYTES: Final = 1_000_000
# A file larger than this is never parsed (a hand-edited huge file would be
# read fully into memory): the module starts empty with a backup copy and the
# fleet pause, like a corrupt file. Ten times the write limit, because a
# delayed write with open actions only may go over STORE_MAX_BYTES (package L1).
STORE_READ_MAX_BYTES: Final = 10 * STORE_MAX_BYTES
MAX_ACTIONS: Final = 500
MAX_OPEN_PER_ROUTER: Final = 20
TERMINAL_RETENTION_S: Final = 90 * 86400  # like the audit log
IDEMPOTENCY_TTL_S: Final = 86400
IDEMPOTENCY_MAX: Final = 1000
MAINTENANCE_MAX: Final = 100
MAINTENANCE_RETENTION_S: Final = 90 * 86400
ATTEMPTS_RETENTION_S: Final = 7 * 86400
ATTEMPTS_MAX: Final = 1000
BREAKERS_MAX: Final = 1000
SAVE_DELAY_S: Final = 10.0  # design §2.3; durable steps write at once
UNREADABLE_HOLD_S: Final = 86400  # coordinator decision (review of PR #75)
STORE_LOST_HOLD_S: Final = 86400

REASON_STORE_LOST: Final = "store_lost"
REASON_STORE_DAMAGED: Final = "store_damaged"

# Entering these is a step towards a write; refused on a held router for an
# action of Risk 1 or more (read-only diagnostics still run).
HOLD_BLOCKED_STATES: Final = frozenset(
    {
        ActionState.WAITING_APPROVAL,
        ActionState.APPROVED,
        ActionState.EXECUTING,
        ActionState.ROLLBACK_PENDING,
        ActionState.ROLLING_BACK,
    }
)
# Size estimate: bytes allowed per record for the separators between them.
# Safety time this close to TIME_MAX cannot carry a cooldown or a window:
# the durable step into EXECUTING is refused (``clock_invalid``) and load
# holds and pauses end at TIME_MAX (review 3).
CLOCK_HEADROOM_S: Final = 400 * 86400
_SEPARATOR_BYTES: Final = 2

_STOPPING: Final = (CoreState.stopping, CoreState.final_write, CoreState.stopped)

_COUNTERS: Final = (
    "writes",
    "save_over_size",
    "load_failed",
    "load_too_big",
    "bad_records",
    "evicted_terminal",
    "pruned_terminal",
    "durable_writes",
    "durable_failed",
    "recovered",
)


class HealStoreError(Exception):
    """Base of the store's refusals (message without values)."""


class CapacityError(HealStoreError):
    """No room for one more non-terminal action (nothing was evicted)."""


class UnknownActionError(HealStoreError):
    """No action with that id."""


class WriteAheadRequiredError(HealStoreError):
    """The transition must go through :meth:`SelfHealingStore.async_apply_durable`."""


class RouterLockedError(HealStoreError):
    """Another holder has the router's repair lock."""


class BusyError(HealStoreError):
    """A durable write of this action is in progress."""


class RouterHeldError(HealStoreError):
    """The router (or the fleet) is held: no step towards a write."""


class IdempotencyExpiredError(HealStoreError):
    """The idempotency id is known but its action is gone (evicted or
    pruned): the request is refused, never turned into a new action."""


class NotAdminError(HealStoreError):
    """Only an admin may do this."""


def _migrate(old_major: int, old_minor: int, data: Any) -> dict[str, Any]:
    """Version 1.x: additive minors, the data is kept as it is (1.2 -> 1.3
    adds the section ``extensions``; a file without it loads with empty
    ``verify`` parts). A newer minor (downgrade) is kept too: its unknown
    sections are ignored. A newer or foreign major raises, so the loader
    keeps a ``.bak`` copy and the module starts empty."""
    if old_major != HEAL_STORE_VERSION or not isinstance(data, dict):
        raise NotImplementedError(f"self-healing store version {old_major} unknown")
    return dict(data)


def store_bytes(payload: Any) -> int:
    """Bytes of the store file exactly as HA's ``Store`` writes it."""
    wrapped = {
        "version": HEAL_STORE_VERSION,
        "minor_version": HEAL_STORE_MINOR_VERSION,
        "key": HEAL_STORE_KEY,
        "data": payload,
    }
    _mode, data = prepare_save_json(wrapped)
    return len(data.encode("utf-8") if isinstance(data, str) else data)


_EMPTY_ACTIONS_BYTES: Final = store_bytes({"actions": []})
# ``saved_at`` is read again for the real payload (a few more digits)
_SAVED_AT_SLACK: Final = 16


def _in_window(att: AttemptRecord, safe: float) -> bool:
    """An attempt of the record lies in the sliding 24 h span ending at ``safe``."""
    return bool(att.times_in_window(safe, ATTEMPT_WINDOW_S))


_IN_FLIGHT_NAMES: Final = frozenset(state.value for state in IN_FLIGHT_STATES)


def _shows_in_flight(item: Any) -> bool:
    """A damaged raw record whose state or history still says it reached
    EXECUTING, VERIFYING or ROLLING_BACK (a router call may have run)."""
    if not isinstance(item, Mapping):
        return False
    state = item.get("state")
    if isinstance(state, str) and state in _IN_FLIGHT_NAMES:
        return True
    history = item.get("history")
    if not isinstance(history, list):
        return False
    for entry in history:
        to_state = entry.get("to_state") if isinstance(entry, Mapping) else None
        if isinstance(to_state, str) and to_state in _IN_FLIGHT_NAMES:
            return True
    return False


def _split(action: RemediationAction) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """The record as stored: its minor 2 fields, and its extension (None
    when every extension field is empty, then nothing is written)."""
    data = action.to_dict()
    ext = {name: data.pop(name) for name in _EXT_FIELDS if name in data}
    return data, (ext or None)


_EMPTY_EXT_BYTES: Final = store_bytes({EXTENSIONS_KEY: {"actions": {}}})


def _stored_extension(stored: Mapping[str, Any], action_id: str) -> Any:
    """The extension entry of ``action_id`` in a read-back payload (None:
    none; a damaged section never matches an expected entry)."""
    section = stored.get(EXTENSIONS_KEY)
    entries = section.get("actions") if isinstance(section, dict) else None
    if not isinstance(entries, dict):
        return _DAMAGED
    return entries.get(action_id)


_DAMAGED: Final = object()


def _record_bytes(action: RemediationAction) -> int:
    """Bytes one record adds to the file (at its nesting depth), with its
    extension and that entry's separator."""
    data, ext = _split(action)
    size = store_bytes({"actions": [data]}) - _EMPTY_ACTIONS_BYTES
    if ext is not None:
        size += (
            store_bytes({EXTENSIONS_KEY: {"actions": {action.action_id: ext}}})
            - _EMPTY_EXT_BYTES
            + _SEPARATOR_BYTES
        )
    return size


def _file_size(path: Any) -> int | None:
    """Bytes of the file at ``path`` (executor; None if unknown). Module-level
    so tests on fake disks can swap it."""
    if not isinstance(path, str) or not path:
        return None
    try:
        return os.path.getsize(path)
    except OSError:
        return None


def _read_store_file(path: Any) -> Any:
    """The stored ``data`` of the file at ``path`` (executor; None if
    unreadable). Module-level so tests on fake disks can swap it."""
    if not isinstance(path, str) or not path:
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, ValueError):
        return None
    return raw.get("data") if isinstance(raw, dict) else None


@dataclass(slots=True)
class LoadResult:
    """What the engine needs to know after the load."""

    failed: bool = False  # the file was lost or unreadable: started empty
    fresh: bool = False  # there was no file (first start)
    bad_records: int = 0  # records or parts that did not validate
    # (action id, state found, state after the restart rule)
    recovered: list[tuple[str, ActionState, ActionState]] = field(default_factory=list)
    paused: bool = False  # Auto-Heal paused fleet-wide because of the load


@dataclass(frozen=True, slots=True)
class DurableResult:
    """Outcome of a write-before-act transition.

    ``ok``: the new state is on disk (read back) and in memory; the caller
    may go on. Otherwise ``action`` is the unchanged record and ``reason``
    says why (``not_loaded``, ``closed``, ``stopping``, ``router_held``,
    ``breaker_open``, ``cooling_down``, ``max_attempts``,
    ``router_locked``, ``over_size``, ``write_failed``, ``not_durable``).
    """

    ok: bool
    action: RemediationAction
    reason: str | None = None
    # the write sequence number of a successful step (C2-E, P3-6): the
    # execution ticket is bound to it
    seq: int | None = None


@dataclass(frozen=True, slots=True)
class AddResult:
    """Outcome of :meth:`SelfHealingStore.add`."""

    action: RemediationAction
    created: bool  # False: an existing action was returned (deduplicated)
    # "idempotency", "action", "incident" or "component"
    dedupe: str | None = None


@dataclass(frozen=True, slots=True)
class _LoopPatch:
    """What a durable step changes in the loop state: attempt and breaker
    records by key, and the fleet pause (None: unchanged). Applied to memory
    only after the write is read back; every payload built while the step
    is in flight carries it."""

    attempts: dict[LoopKey, AttemptRecord] = field(default_factory=dict)
    breakers: dict[LoopKey, BreakerRecord] = field(default_factory=dict)
    fleet: FleetPause | None = None

    def apply(self, loop: LoopState) -> None:
        loop.attempts.update(self.attempts)
        loop.breakers.update(self.breakers)
        if self.fleet is not None:
            loop.fleet = self.fleet


def _changed(
    old: Mapping[LoopKey, Any], new: Mapping[LoopKey, Any]
) -> dict[LoopKey, Any]:
    """Entries of ``new`` that differ from ``old`` (an outcome never drops a
    key, so the change is the patch)."""
    return {key: rec for key, rec in new.items() if old.get(key) != rec}


def _copy_loop(loop: LoopState) -> LoopState:
    """Shallow copy (the records are frozen)."""
    return LoopState(
        attempts=dict(loop.attempts),
        breakers=dict(loop.breakers),
        fleet=loop.fleet,
        incident_dedupe=dict(loop.incident_dedupe),
        action_dedupe=dict(loop.action_dedupe),
        component_dedupe=dict(loop.component_dedupe),
        idempotency=dict(loop.idempotency),
        locks=dict(loop.locks),
        holds=dict(loop.holds),
        clock=loop.clock,
        terminal_at=dict(loop.terminal_at),
        external_writes=list(loop.external_writes),
    )


def _dedupes(
    loop: LoopState, action: RemediationAction
) -> list[tuple[dict[str, str], str, str]]:
    """(table, dedupe id, label) of every dedupe id of ``action``."""
    out = [(loop.action_dedupe, action.action_dedupe, "action")]
    if action.incident_dedupe is not None:
        out.append((loop.incident_dedupe, action.incident_dedupe, "incident"))
    out.extend(
        (loop.component_dedupe, dedupe, "component")
        for dedupe in action.component_dedupes
    )
    return out


def _book(
    loop: LoopState,
    old: RemediationAction | None,
    new: RemediationAction,
    safe_now: float,
) -> bool:
    """Keep dedupe ids, the router lock, holds and the terminal stamp in
    step with ``new``.

    False (nothing changed) when ``new`` needs the router lock and another
    holder has it. A terminal outcome that leaves the router in an unknown
    or escalated state holds it (``heal_model.hold_reason_for``). Entering
    a terminal state stamps the safety-clock time (``loop.terminal_at``):
    the record's retention runs from there.
    """
    if new.state in LOCKING_STATES:
        held = loop.locks.get(new.router_id)
        if held is not None and held.action_id != new.action_id:
            return False
        if held is None:
            loop.locks[new.router_id] = LockRecord.engine(new, new.updated_at)
    else:
        held = loop.locks.get(new.router_id)
        if held is not None and held.action_id == new.action_id:
            del loop.locks[new.router_id]
    if new.state in TERMINAL_STATES:
        if old is None or not old.is_terminal:
            loop.terminal_at.setdefault(new.action_id, safe_now)
        for table, dedupe, _label in _dedupes(loop, new):
            if table.get(dedupe) == new.action_id:
                del table[dedupe]
        reason = hold_reason_for(new)
        if reason is not None and (old is None or old.state is not new.state):
            loop.place_hold(
                RouterHold(
                    router_id=new.router_id,
                    reason=reason,
                    since=safe_now,
                    action_id=new.action_id,
                )
            )
    elif old is None:
        for table, dedupe, _label in _dedupes(loop, new):
            table.setdefault(dedupe, new.action_id)
    return True


class SelfHealingStore:
    """Loads, bounds and writes the self-healing state (one per HA instance)."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] | None = time.monotonic,
        max_bytes: int = STORE_MAX_BYTES,
    ) -> None:
        """Nothing opened yet.

        ``clock``: the wall clock; ``monotonic``: a clock that never jumps
        (seconds), used for the safety clock while this instance runs
        (None: the wall clock's high-water mark only, docs §5.2).
        """
        self.hass = hass
        self.clock = clock
        self.monotonic = monotonic
        self._mono_last: float | None = None
        self.max_bytes = max_bytes
        self.settings = HealSettings()
        self.actions: dict[str, RemediationAction] = {}
        self.loop = LoopState()
        self.maintenance: list[MaintenanceWindow] = []
        # the dry run of the automatic repair (heal_auto, docs section 19)
        self.auto_log: list[dict[str, Any]] = []
        self.counters: dict[str, int] = dict.fromkeys(_COUNTERS, 0)
        self.last_bytes: int | None = None
        self.closed = False
        self._store: Any = None
        self._seq = 0
        # write sequence number of each record's latest durable step (memory
        # only; the execution ticket is bound to it, C2-E P3-6)
        self._durable_seq: dict[str, int] = {}
        self._pending = False
        self._last_good: dict[str, Any] | None = None
        self._durable_lock = asyncio.Lock()
        self._busy: set[str] = set()
        # (record, evicted ids, attempts) of the durable step in flight: every
        # payload built meanwhile carries it (no write puts the old state back)
        self._inflight: tuple[RemediationAction, list[str], _LoopPatch] | None = None
        # action id -> (record, its bytes in the file): the size estimate
        self._sizes: dict[str, tuple[RemediationAction, int]] = {}

    # -- load ----------------------------------------------------------------------------

    def _new_store(self) -> Any:
        return core_store.create_store(
            self.hass,
            HEAL_STORE_VERSION,
            HEAL_STORE_KEY,
            minor_version=HEAL_STORE_MINOR_VERSION,
            migrate=_migrate,
            private=True,
            atomic_writes=True,
        )

    async def async_load(self) -> LoadResult:
        """Read the store once, apply the restart rule; never raises."""
        self._store = self._new_store()
        self._mono_last = None  # the first observation of a run: wall time
        result = LoadResult()
        if await self._async_too_big():
            # never parsed: the same path as a file that does not restore
            self.counters["load_failed"] += 1
            self.counters["load_too_big"] += 1
            await core_store.async_backup_store(self.hass, self._store, HEAL_STORE_KEY)
            result.failed = True
            self._lost(result)
            await self.async_flush()
            return result
        loaded = await core_store.async_load_store(
            self.hass, self._store, HEAL_STORE_KEY
        )
        if loaded.failed:
            self.counters["load_failed"] += 1
            result.failed = True
            self._lost(result)
            await self.async_flush()
            return result
        if loaded.data is None:
            result.fresh = True
            self.now()
            return result
        try:
            bad, timed, no_end = self._restore(loaded.data)
        except Exception as err:  # noqa: BLE001 - a damaged file starts empty
            _LOGGER.warning(
                "Self-healing store not restored (%s); starting empty",
                type(err).__name__,
            )
            self.counters["load_failed"] += 1
            self._reset()
            await core_store.async_backup_store(self.hass, self._store, HEAL_STORE_KEY)
            result.failed = True
            self._lost(result)
            await self.async_flush()
            return result
        wall = self.clock()
        safe = self.now()
        if bad:
            _LOGGER.warning(
                "Self-healing store: %d damaged part(s) skipped; Auto-Heal paused, "
                "affected routers held",
                bad,
            )
            result.bad_records = bad
            self.counters["bad_records"] += bad
            await core_store.async_backup_store(self.hass, self._store, HEAL_STORE_KEY)
            result.paused = self._pause(safe, REASON_STORE_DAMAGED)
            for router_id in sorted(timed, key=lambda r: r or ""):
                self._hold_for(router_id, HoldReason.RECORD_UNREADABLE, safe)
            for router_id in sorted(no_end, key=lambda r: r or ""):
                self._hold_for(
                    router_id, HoldReason.RECORD_UNREADABLE, safe, no_end=True
                )
        self._recover(wall, result)
        self._rebuild_loop(wall, safe)
        if result.recovered or bad:
            await self.async_flush()  # the recovery is on disk at once
        return result

    async def _async_too_big(self) -> bool:
        """The file is over ``STORE_READ_MAX_BYTES``; an unknown size (no
        file, a failed check) is not: the loader decides as before."""
        try:
            size = await self.hass.async_add_executor_job(
                _file_size, getattr(self._store, "path", None)
            )
        except Exception as err:  # noqa: BLE001 - the loader decides
            _LOGGER.debug("Self-healing store: size check failed (%s)", err)
            return False
        if not isinstance(size, int) or size <= STORE_READ_MAX_BYTES:
            return False
        _LOGGER.warning(
            "Self-healing store file is %d bytes, over the read limit of %d; "
            "not read, kept as a backup copy, starting empty",
            size,
            STORE_READ_MAX_BYTES,
        )
        return True

    def _lost(self, result: LoadResult) -> None:
        """The store is lost: pause Auto-Heal and hold the fleet."""
        safe = self.now()
        result.paused = self._pause(safe, REASON_STORE_LOST)
        self._hold_for(None, HoldReason.STORE_LOST, safe)

    def _hold_for(
        self,
        router_id: str | None,
        reason: HoldReason,
        safe: float,
        *,
        no_end: bool = False,
    ) -> RouterHold:
        """Hold a router (None: the fleet) for the fixed load-damage time,
        or until an admin releases it (``no_end``)."""
        hold_s = (
            STORE_LOST_HOLD_S if reason is HoldReason.STORE_LOST else UNREADABLE_HOLD_S
        )
        return self.loop.place_hold(
            RouterHold(
                router_id=router_id,
                reason=reason,
                since=safe,
                until=None if no_end else min(safe + hold_s, TIME_MAX),
            )
        )

    def _reset(self) -> None:
        self.settings = HealSettings()
        self.actions = {}
        self.loop = LoopState()
        self.maintenance = []
        self._sizes = {}

    def _restore(
        self, data: Mapping[str, Any]
    ) -> tuple[int, set[str | None], set[str | None]]:
        """Fill memory from ``data``.

        Returns the number of damaged parts and two sets of hold keys
        (router id; None: the fleet, for an unreadable router id or a
        damaged loop state): held for ``UNREADABLE_HOLD_S``, and held until
        an admin releases them (the damaged record still shows that it
        reached EXECUTING, VERIFYING or ROLLING_BACK).
        """
        bad = 0
        timed: set[str | None] = set()
        no_end: set[str | None] = set()

        def damaged(item: Any) -> None:
            nonlocal bad
            bad += 1
            rid = item.get("router_id") if isinstance(item, Mapping) else None
            key = str(rid) if is_valid_id(rid, ROUTER_ID_PREFIX) else None
            (no_end if _shows_in_flight(item) else timed).add(key)

        seq = data.get("write_seq")
        if isinstance(seq, int) and not isinstance(seq, bool) and seq >= 0:
            self._seq = seq
        try:
            self.settings = HealSettings.from_dict(data.get("settings", {}))
        except HealModelError:
            bad += 1
        raw = data.get("actions")
        if raw is not None and not isinstance(raw, list):
            damaged(None)
            raw = []
        for item in raw or []:
            try:
                action = RemediationAction.from_dict(item)
            except HealModelError:
                damaged(item)
                continue
            if action.action_id in self.actions:
                damaged(item)
                continue
            self.actions[action.action_id] = action
        self._restore_extensions(data, damaged)
        try:
            self.loop = LoopState.from_dict(data.get("loop", {}))
        except HealModelError:
            damaged(None)
        raw = data.get("maintenance")
        if raw is not None and not isinstance(raw, list):
            damaged(None)
            raw = []
        for item in raw or []:
            try:
                self.maintenance.append(MaintenanceWindow.from_dict(item))
            except HealModelError:
                damaged(item)
        self._last_good = dict(data)
        return bad, timed, no_end

    def _restore_extensions(
        self, data: Mapping[str, Any], damaged: Callable[[Any], None]
    ) -> None:
        """The section ``extensions`` (minor 3) onto the loaded records.

        Absent (a file of minor 1 or 2, or written by an older release):
        nothing to do. Unreadable: a damaged part (the fleet is held, as for
        a damaged loop section), every record keeps loading without its
        ``verify`` part. A damaged entry: its record loads without it, counts
        as damaged and holds its router. An entry of a record that is not
        there is dropped. An unreadable eviction count counts as "evicted"
        (the 30-day counters then say unknown, K1-5).
        """
        raw = data.get(EXTENSIONS_KEY)
        if raw is None:
            return
        entries = raw.get("actions") if isinstance(raw, Mapping) else None
        if not isinstance(entries, Mapping):
            damaged(None)
            self.counters["evicted_terminal"] = max(
                self.counters["evicted_terminal"], 1
            )
            return
        # the dry run of the automatic (heal_auto): readable rows only, a
        # damaged one is dropped - information, never a reason to hold
        self.auto_log = clean_log(raw.get(AUTO_LOG_KEY))
        count = raw.get("evicted_terminal")
        if (
            isinstance(count, int)
            and not isinstance(count, bool)
            and 0 <= count <= _EVICTED_MAX
        ):
            self.counters["evicted_terminal"] = max(
                self.counters["evicted_terminal"], count
            )
        else:
            self.counters["evicted_terminal"] = max(
                self.counters["evicted_terminal"], 1
            )
        for action_id, entry in entries.items():
            action = self.actions.get(action_id) if isinstance(action_id, str) else None
            if action is None:
                continue
            try:
                if not isinstance(entry, Mapping) or set(entry) - set(_EXT_FIELDS):
                    raise HealModelError("invalid extension")
                verify = VerifyState.from_dict(entry.get("verify", {}))
                self.actions[action_id] = replace(action, verify=verify)
            except HealModelError:
                damaged(action.to_dict())

    def _recover(self, wall: float, result: LoadResult) -> None:
        """The restart rule for every record (actor ``recovery``); the holds
        an outcome it makes final places come from :meth:`_rebuild_loop`."""
        for action_id, action in list(self.actions.items()):
            after = apply_restart_recovery(action, ts=wall)
            if after is not action:
                self.actions[action_id] = after
                result.recovered.append((action_id, action.state, after.state))
                self.counters["recovered"] += 1

    def _rebuild_loop(self, now: float, safe: float) -> None:
        """Locks, dedupe ids, terminal stamps and record holds as the
        records say (after the restart rule).

        Every terminal record whose end holds its router
        (``hold_reason_for``) and whose hold no admin released places its
        hold again, with no end: a hold lost with a damaged loop section
        comes back as it was, not as a 24 h hold. A terminal record without
        a stamp gets the current safety time (kept longer, never shorter).
        """
        loop = self.loop
        for action_id in list(loop.terminal_at):
            owner = self.actions.get(action_id)
            if owner is None or not owner.is_terminal:
                del loop.terminal_at[action_id]
        for rid, lock in list(loop.locks.items()):
            owner = self.actions.get(lock.action_id or "")
            if (
                lock.holder is LockHolder.EXTERNAL
                or owner is None
                or owner.router_id != rid
                or owner.state not in LOCKING_STATES
            ):
                del loop.locks[rid]
        ordered = sorted(
            self.actions.values(), key=lambda a: (a.created_at, a.action_id)
        )
        for action in ordered:
            if action.state in LOCKING_STATES and action.router_id not in loop.locks:
                loop.locks[action.router_id] = LockRecord.engine(action, now)
        for table in (loop.action_dedupe, loop.incident_dedupe, loop.component_dedupe):
            for dedupe, action_id in list(table.items()):
                owner = self.actions.get(action_id)
                if owner is None or owner.is_terminal:
                    del table[dedupe]
        for action in ordered:
            if not action.is_terminal:
                for table, dedupe, _label in _dedupes(loop, action):
                    table.setdefault(dedupe, action.action_id)
                continue
            loop.terminal_at.setdefault(action.action_id, safe)
            reason = hold_reason_for(action)
            if reason is not None and not action.flags.hold_released:
                loop.place_hold(
                    RouterHold(
                        router_id=action.router_id,
                        reason=reason,
                        since=safe,
                        action_id=action.action_id,
                    )
                )

    def _pause(self, now: float, reason: str) -> bool:
        """Pause Auto-Heal fleet-wide (attempts and breakers are unknown).

        ``now`` is safety-clock time."""
        until = min(now + self.settings.limits.fleet_pause_s, TIME_MAX)
        fleet = self.loop.fleet
        if fleet.paused_until is None or fleet.paused_until < until:
            self.loop.fleet = FleetPause(
                paused_until=until,
                since=now,
                reason=reason,
                recent_failures=fleet.recent_failures,
            )
        return True

    # -- reading ---------------------------------------------------------------------

    def get(self, action_id: str) -> RemediationAction | None:
        """One record (None if unknown)."""
        return self.actions.get(action_id)

    def open_actions(self, router_id: str | None = None) -> list[RemediationAction]:
        """Non-terminal records (of one router), oldest first."""
        return sorted(
            (
                a
                for a in self.actions.values()
                if not a.is_terminal and (router_id is None or a.router_id == router_id)
            ),
            key=lambda a: (a.created_at, a.action_id),
        )

    def durable_seq_of(self, action_id: str) -> int | None:
        """The write sequence number of ``action_id``'s latest durable step
        in this run (None: none since the start)."""
        return self._durable_seq.get(action_id)

    def now(self) -> float:
        """Safety-clock time after observing the wall clock (docs §5.2).

        Every wait of the loop protection compares with this value. The
        engine calls it (or any store method that reads time) at least
        every few minutes. While this instance runs the step is the
        monotonic time since the previous observation (capped); the first
        observation after the load uses the wall clock's high-water mark.
        """
        return self._observe(self.clock())

    def _observe(self, wall: float) -> float:
        """Observe ``wall`` (and the monotonic clock); the safety time."""
        elapsed: float | None = None
        if self.monotonic is not None:
            mono = float(self.monotonic())
            if self._mono_last is not None:
                elapsed = mono - self._mono_last  # the model clamps at 0
            self._mono_last = mono
        self.loop.clock = self.loop.clock.observe(wall, elapsed)
        return float(self.loop.clock.safe or 0.0)

    def router_hold(self, router_id: str) -> RouterHold | None:
        """The active hold on a router (its own, else the fleet's)."""
        return self.loop.hold_on(router_id, self.now())

    def effective_mode(self, router_id: str) -> HealMode:
        """The mode in force: Observe while held or with the module off;
        Approval instead of Auto-Heal while Auto-Heal is paused."""
        if not self.settings.enabled or self.router_hold(router_id) is not None:
            return HealMode.OBSERVE
        mode = self.settings.router(router_id).mode
        if mode is HealMode.AUTO_HEAL and self.loop.fleet.paused(self.now()):
            return HealMode.APPROVAL
        return mode

    def _held(self, action: RemediationAction, to_state: ActionState) -> bool:
        """``action`` may not enter ``to_state`` because its router is held."""
        return (
            to_state in HOLD_BLOCKED_STATES
            and action.risk.risk_class > RiskClass.READ_ONLY
            and self.router_hold(action.router_id) is not None
        )

    def _current(self, action_id: str) -> RemediationAction:
        action = self.actions.get(action_id)
        if action is None:
            raise UnknownActionError("unknown action")
        if action_id in self._busy:
            raise BusyError("durable write in progress")
        return action

    # -- changes in memory (delayed save) ------------------------------------------

    def add(self, action: RemediationAction) -> AddResult:
        """Add a new record (DETECTED), or return the action it duplicates.

        Order of the checks: idempotency id (its action is returned; a
        known id whose action is gone raises
        :class:`IdempotencyExpiredError`), then the action dedupe (router,
        type, params), the root incident (fleet-wide) and every (router,
        component) of the action: an existing non-terminal action is
        returned and nothing is added. Then the per-router limit of
        non-terminal actions and the total limit (oldest terminal records
        are evicted; never a non-terminal one).
        """
        if action.state is not ActionState.DETECTED:
            raise HealStoreError("a new action starts in DETECTED")
        if not action.is_new:
            # built with the constructor or from_dict: only the loader may
            # bring such a record (flags, approval, execution, history)
            raise HealStoreError("not a new record (use RemediationAction.new)")
        if action.action_id in self.actions:
            raise HealStoreError("duplicate action id")
        safe = self.now()
        if action.idempotency_id is not None:
            rec = self.loop.idempotency.get(action.idempotency_id)
            if rec is not None:
                existing = self.actions.get(rec.action_id)
                if existing is None:
                    raise IdempotencyExpiredError("idempotency id of a removed action")
                return AddResult(existing, False, "idempotency")
        for table, dedupe, label in _dedupes(self.loop, action):
            existing = self.actions.get(table.get(dedupe, ""))
            if existing is not None and not existing.is_terminal:
                return AddResult(existing, False, label)
        if len(self.open_actions(action.router_id)) >= MAX_OPEN_PER_ROUTER:
            raise CapacityError("too many open actions on this router")
        excess = len(self.actions) + 1 - MAX_ACTIONS
        if excess > 0 and self._evict_oldest_terminal(excess) < excess:
            raise CapacityError("no terminal action left to evict")
        self.actions[action.action_id] = action
        _book(self.loop, None, action, safe)
        if action.idempotency_id is not None:
            self.loop.idempotency[action.idempotency_id] = IdempotencyRecord(
                action_id=action.action_id, created_at=safe
            )
            self._cap_idempotency()
        self.schedule()
        return AddResult(action, True)

    def apply(
        self,
        action_id: str,
        to_state: ActionState | str,
        *,
        actor: Actor | str,
        ts: float,
        reason: str,
        changes: Mapping[str, Any] | None = None,
    ) -> RemediationAction:
        """A transition on the normal path (memory now, file after the delay).

        Raises :class:`WriteAheadRequiredError` for a durable transition,
        ``TransitionError`` for an illegal one, :class:`RouterHeldError`
        for a step towards a write (Risk 1 or more) on a held router and
        :class:`RouterLockedError` when the new state needs a router lock
        another holder has.
        """
        current = self._current(action_id)
        try:
            rule = TRANSITIONS.get((current.state, ActionState(to_state)))
        except ValueError:
            rule = None
        if rule is not None and rule.durable:
            raise WriteAheadRequiredError("use the durable path")
        new = transition(
            current, to_state, actor=actor, ts=ts, reason=reason, changes=changes
        )
        if self._held(current, new.state):
            raise RouterHeldError("router held")
        if not _book(self.loop, current, new, self.now()):
            raise RouterLockedError("router lock held by another holder")
        self.actions[action_id] = new
        self.schedule()
        return new

    def update(self, action_id: str, **changes: Any) -> RemediationAction:
        """Other fields of a record, by the model's field rules
        (``RemediationAction.with_changes``)."""
        new = self._current(action_id).with_changes(**changes)
        self.actions[action_id] = new
        self.schedule()
        return new

    def update_flags(self, action_id: str, **flags: Any) -> RemediationAction:
        """``in_maintenance`` / ``acknowledged_by_admin`` of a record
        (``RemediationAction.with_flags``; never ``interrupted``, and
        ``hold_released`` only through :meth:`release_hold`)."""
        if "hold_released" in flags:
            raise HealStoreError("hold_released is set by release_hold only")
        new = self._current(action_id).with_flags(**flags)
        self.actions[action_id] = new
        self.schedule()
        return new

    # -- write before act ------------------------------------------------------------

    async def async_apply_durable(
        self,
        action_id: str,
        to_state: ActionState | str,
        *,
        actor: Actor | str,
        ts: float,
        reason: str,
        changes: Mapping[str, Any] | None = None,
    ) -> DurableResult:
        """Persist a transition durably BEFORE the caller proceeds.

        Writes the store with the new state at once and reads the file back
        (executor). Only when the read-back shows this write does the record
        change in memory and ``ok`` become True. Any other outcome leaves
        the record as it was and says why; the caller must not call the
        router then. Illegal transitions raise ``TransitionError`` (nothing
        written).

        One durable step at a time (flush and close wait for it). The write
        sequence number is reserved before the write, and while the step is
        in flight every payload (a delayed write, HA's final write) carries
        the new record, so the read-back accepts this or any later write
        that holds it. Into EXECUTING the loop guards apply (hold, open
        breaker, fleet pause, cooldown, attempts in 24 h) and the attempt is
        booked in the same write (``execution.attempt_no``).
        """
        return await self._async_durable(
            action_id,
            to_state,
            actor=actor,
            ts=ts,
            reason=reason,
            changes=changes,
            end=False,
        )

    async def async_apply_durable_end(
        self,
        action_id: str,
        to_state: ActionState | str,
        *,
        actor: Actor | str,
        ts: float,
        reason: str,
        changes: Mapping[str, Any] | None = None,
    ) -> DurableResult:
        """Write an end state and its outcome in one durable write (I-2).

        Like :meth:`async_apply_durable` (written and read back before
        ``ok``; nothing changes in memory otherwise), for a transition into
        a terminal state only (else ``not_terminal``, nothing written). In
        the same write: ``heal_escalation.apply_outcome`` of the ended record
        (attempts, breakers, fleet pause; nothing for a record that never
        executed or a read-only action), its terminal stamp, the hold its
        end places, and ``verify.outcome_at`` = the safety time of the write,
        so a record read back in an end state always carries its outcome.
        The engine's verification end (C2-D2) calls it.
        """
        return await self._async_durable(
            action_id,
            to_state,
            actor=actor,
            ts=ts,
            reason=reason,
            changes=changes,
            end=True,
        )

    async def _async_durable(
        self,
        action_id: str,
        to_state: ActionState | str,
        *,
        actor: Actor | str,
        ts: float,
        reason: str,
        changes: Mapping[str, Any] | None,
        end: bool,
    ) -> DurableResult:
        """The durable step of :meth:`async_apply_durable` (``end`` False)
        and :meth:`async_apply_durable_end` (``end`` True)."""
        async with self._durable_lock:
            current = self._current(action_id)
            new = transition(
                current, to_state, actor=actor, ts=ts, reason=reason, changes=changes
            )
            if end and new.state not in TERMINAL_STATES:
                return DurableResult(False, current, "not_terminal")
            if self._store is None:
                return DurableResult(False, current, "not_loaded")
            if self.closed:
                return DurableResult(False, current, "closed")
            if getattr(self.hass, "state", None) in _STOPPING:
                return DurableResult(False, current, "stopping")
            safe = self.now()
            if self._held(current, new.state):
                return DurableResult(False, current, "router_held")
            loop = _copy_loop(self.loop)
            patch = _LoopPatch()
            if end:
                base = (changes or {}).get("verify", current.verify)
                if not isinstance(base, VerifyState):
                    base = VerifyState.from_dict(base)
                new = transition(
                    current,
                    to_state,
                    actor=actor,
                    ts=ts,
                    reason=reason,
                    changes={
                        **(changes or {}),
                        "verify": replace(base, outcome_at=safe),
                    },
                )
                others = [a for a in self.actions.values() if a.action_id != action_id]
                update = he.apply_outcome(
                    new,
                    actions=others,
                    loop=loop,
                    limits=self.settings.limits,
                    safe_now=safe,
                )
                if update is not None:
                    patch = _LoopPatch(
                        attempts=_changed(loop.attempts, update.attempts),
                        breakers=_changed(loop.breakers, update.breakers),
                        fleet=None if update.fleet == loop.fleet else update.fleet,
                    )
                    patch.apply(loop)
            elif new.state is ActionState.EXECUTING:
                if safe > TIME_MAX - CLOCK_HEADROOM_S:
                    return DurableResult(False, current, "clock_invalid")
                refused = self._attempt_refusal(new, safe)
                if refused is not None:
                    return DurableResult(False, current, refused)
                attempts, attempt_no = self._next_attempts(new, safe)
                patch = _LoopPatch(attempts=attempts)
                patch.apply(loop)
                new = transition(
                    current,
                    to_state,
                    actor=actor,
                    ts=ts,
                    reason=reason,
                    changes={
                        **(changes or {}),
                        "execution": replace(new.execution, attempt_no=attempt_no),
                    },
                )
            if not _book(loop, current, new, safe):
                return DurableResult(False, current, "router_locked")
            actions = dict(self.actions)
            actions[action_id] = new
            seq = self._seq + 1
            self._seq = seq  # reserved: a payload built meanwhile counts on
            payload, evicted, over = self._fit(actions, loop, seq, keep=action_id)
            if over:
                self.counters["durable_failed"] += 1
                return DurableResult(False, current, "over_size")
            # reserve the router lock while the write is in flight
            reserved = False
            if new.state in LOCKING_STATES and new.router_id not in self.loop.locks:
                self.loop.locks[new.router_id] = loop.locks[new.router_id]
                reserved = True
            self._busy.add(action_id)
            self._inflight = (new, evicted, patch)
            try:
                reason_failed = await self._async_write_and_verify(payload, new, seq)
            finally:
                self._busy.discard(action_id)
                self._inflight = None
            if reason_failed is not None:
                if reserved:
                    self.loop.locks.pop(new.router_id, None)
                self.counters["durable_failed"] += 1
                self._rearm()
                return DurableResult(False, current, reason_failed)
            self.actions[action_id] = new
            for gone in evicted:
                self._forget(gone)
            self.counters["evicted_terminal"] += len(evicted)
            patch.apply(self.loop)
            _book(self.loop, current, new, safe)
            self._last_good = payload
            self.counters["durable_writes"] += 1
            self.counters["writes"] += 1
            self._durable_seq[action_id] = seq
            return DurableResult(True, new, seq=seq)

    def _attempt_refusal(self, action: RemediationAction, safe: float) -> str | None:
        """Why the loop protection refuses running ``action`` now (or None).

        The order of ``heal_policy.loop_verdict``: an open breaker, a fleet
        pause (on the safety clock; package X), a running cooldown, the
        attempts in the sliding 24 h span.
        """
        limits = self.settings.limits
        keys = action.loop_keys
        for key in keys:
            breaker = self.loop.breakers.get(key)
            if breaker is not None and breaker.state is BreakerState.OPEN:
                return "breaker_open"
        if self.loop.fleet.paused(safe):
            return "fleet_paused"
        for key in keys:
            att = self.loop.attempts.get(key)
            if (
                att is not None
                and att.cooldown_until is not None
                and safe < att.cooldown_until
            ):
                return "cooling_down"
        for key in keys:
            att = self.loop.attempts.get(key)
            if (
                att is not None
                and len(att.times_in_window(safe, ATTEMPT_WINDOW_S))
                >= limits.max_attempts_24h
            ):
                return "max_attempts"
        return None

    def _next_attempts(
        self, action: RemediationAction, safe: float
    ) -> tuple[dict[LoopKey, AttemptRecord], int]:
        """The attempt records after one more attempt of ``action``, and its
        attempt number (cooldown: the longer of the cooldown and the
        exponential backoff, capped). Attempts count in a sliding 24 h span;
        a running cooldown is never shortened; the new attempt's result is
        pending (None) until its outcome is recorded (review of PR #77)."""
        limits = self.settings.limits
        out: dict[LoopKey, AttemptRecord] = {}
        number = 1
        for key in action.loop_keys:
            att = self.loop.attempts.get(key)
            if att is None:
                att = AttemptRecord()
            window = att.times_in_window(safe, ATTEMPT_WINDOW_S)
            recent = (*window, safe)
            count = min(len(recent), 1000)
            step = min(count - 1, BACKOFF_STEP_MAX)
            if len(window) >= limits.max_attempts_24h:
                # past the limit: keep doubling (``recent`` keeps only
                # RECENT_ATTEMPTS_MAX times; heal_policy._booked_step)
                step = min(max(step, att.backoff_step + 1), BACKOFF_STEP_MAX)
            backoff = min(limits.backoff_base_s * 2**step, limits.backoff_cap_s)
            until = safe + max(limits.cooldown_s, backoff)
            if att.cooldown_until is not None and att.cooldown_until > until:
                until = att.cooldown_until
            kept = recent[-RECENT_ATTEMPTS_MAX:]
            out[key] = AttemptRecord(
                count=count,
                window_start=kept[0],
                last_at=safe,
                cooldown_until=until,
                backoff_step=step,
                last_result=None,
                recent=kept,
            )
            number = max(number, count)
        return out, min(number, 100)

    async def _async_write_and_verify(
        self, payload: dict[str, Any], new: RemediationAction, seq: int
    ) -> str | None:
        """Save ``payload`` now and read it back; None on success."""
        # HA's async_save replaces a pending delayed write (its payload holds
        # every change in memory), so a later change must arm a new one.
        self._pending = False
        try:
            await self._store.async_save(payload)
        except Exception as err:  # noqa: BLE001 - reported to the caller
            _LOGGER.warning(
                "Self-healing store: durable write failed (%s)", type(err).__name__
            )
            return "write_failed"
        try:
            stored = await self.hass.async_add_executor_job(
                _read_store_file, getattr(self._store, "path", None)
            )
        except Exception as err:  # noqa: BLE001 - reported to the caller
            _LOGGER.warning(
                "Self-healing store: read-back failed (%s)", type(err).__name__
            )
            return "not_durable"
        core, ext = _split(new)
        expected = json.loads(json.dumps(core))
        expected_ext = None if ext is None else json.loads(json.dumps(ext))
        stored_seq = stored.get("write_seq") if isinstance(stored, dict) else None
        if not (
            isinstance(stored, dict)
            and isinstance(stored_seq, int)
            and not isinstance(stored_seq, bool)
            and stored_seq >= seq
            and any(
                rec == expected
                for rec in stored.get("actions") or []
                if isinstance(rec, dict) and rec.get("action_id") == new.action_id
            )
            and _stored_extension(stored, new.action_id) == expected_ext
        ):
            _LOGGER.warning(
                "Self-healing store: the durable write is not on disk; the "
                "action does not proceed"
            )
            return "not_durable"
        return None

    def _rearm(self) -> None:
        """After a failed durable write: the next write is the memory state.

        Home Assistant keeps the payload of a save made while it stops and
        writes it at its final write; re-arming replaces it with the state
        that is really in force (the action did not advance).
        """
        if self._store is None or self.closed:
            return
        self._pending = True
        self._store.async_delay_save(self.payload, 0)

    # -- payload, size and eviction --------------------------------------------------

    def _payload_of(
        self,
        actions: Mapping[str, RemediationAction],
        loop: LoopState,
        seq: int,
        evicted_now: int = 0,
    ) -> dict[str, Any]:
        """The file's data; ``evicted_now``: evictions of this write not yet
        in the counter."""
        records: list[dict[str, Any]] = []
        extensions: dict[str, Any] = {}
        for action in sorted(
            actions.values(), key=lambda a: (a.created_at, a.action_id)
        ):
            core, ext = _split(action)
            records.append(core)
            if ext is not None:
                extensions[action.action_id] = ext
        evicted = self.counters["evicted_terminal"] + evicted_now
        if self._inflight is not None:
            # evictions of the durable step in flight (counted on success;
            # an overcount on disk only means "evicted", the safe side)
            evicted += len(self._inflight[1])
        return {
            "saved_at": round(self.clock(), 3),
            "write_seq": seq,
            "settings": self.settings.to_dict(),
            "actions": records,
            "loop": loop.to_dict(),
            "maintenance": [w.to_dict() for w in self.maintenance],
            EXTENSIONS_KEY: {
                "actions": extensions,
                "evicted_terminal": min(evicted, _EVICTED_MAX),
                **({AUTO_LOG_KEY: self.auto_log} if self.auto_log else {}),
            },
        }

    def _size_of(self, action: RemediationAction) -> int:
        """Bytes of one record in the file (cached per record object)."""
        cached = self._sizes.get(action.action_id)
        if cached is not None and cached[0] is action:
            return cached[1]
        size = _record_bytes(action) + _SEPARATOR_BYTES
        self._sizes[action.action_id] = (action, size)
        return size

    def _fit(
        self,
        actions: dict[str, RemediationAction],
        loop: LoopState,
        seq: int,
        keep: str | None = None,
    ) -> tuple[dict[str, Any], list[str], bool]:
        """The payload of ``actions`` (a copy) and ``loop``, kept under
        ``max_bytes`` by dropping terminal records of ``actions`` oldest
        first, and whether it is still over the limit.

        The size is estimated from the cached record sizes (an upper bound:
        each record is measured at its depth in the file, with room for its
        separator); only the part outside the records is serialised. If the
        non-terminal records alone are over the limit nothing is dropped,
        because dropping could not bring the file under it. ``keep`` (the
        record of a durable step about to be written) is never dropped.
        """
        base = store_bytes(self._payload_of({}, loop, seq)) + _SAVED_AT_SLACK
        sizes = {aid: self._size_of(a) for aid, a in actions.items()}
        total = base + sum(sizes.values())
        evicted: list[str] = []
        if total > self.max_bytes:
            held = self._held_ids(loop)
            if self._inflight is not None:
                # the record of the durable step in flight: an end step's
                # record is terminal, its hold is not in memory yet
                held.add(self._inflight[0].action_id)
            if keep is not None:
                held.add(keep)

            def kept(action: RemediationAction) -> bool:
                return not action.is_terminal or action.action_id in held

            open_total = base + sum(
                size for aid, size in sizes.items() if kept(actions[aid])
            )
            if open_total <= self.max_bytes:
                for gone in sorted(
                    (a for a in actions.values() if not kept(a)),
                    key=lambda a: (a.updated_at, a.action_id),
                ):
                    if total <= self.max_bytes:
                        break
                    total -= sizes[gone.action_id]
                    del actions[gone.action_id]
                    evicted.append(gone.action_id)
        if len(self._sizes) > 2 * MAX_ACTIONS:
            self._sizes = {k: v for k, v in self._sizes.items() if k in self.actions}
        self.last_bytes = total
        return (
            self._payload_of(actions, loop, seq, len(evicted)),
            evicted,
            total > self.max_bytes,
        )

    @staticmethod
    def _held_ids(loop: LoopState) -> set[str]:
        """Action ids a hold in force names: their records are never
        evicted or pruned, so the hold can always be rebuilt from them."""
        safe = float(loop.clock.safe or 0.0)
        return {
            hold.action_id
            for hold in loop.holds.values()
            if hold.action_id is not None and hold.active(safe)
        }

    def _evict_oldest_terminal(self, count: int) -> int:
        """Drop up to ``count`` terminal records, oldest first (never one a
        hold in force names)."""
        held = self._held_ids(self.loop)
        terminal = sorted(
            (
                a
                for a in self.actions.values()
                if a.is_terminal and a.action_id not in held
            ),
            key=lambda a: (a.updated_at, a.action_id),
        )[:count]
        for action in terminal:
            self._forget(action.action_id)
        self.counters["evicted_terminal"] += len(terminal)
        return len(terminal)

    def _forget(self, action_id: str) -> None:
        """Drop a record with its size and terminal stamp."""
        self.actions.pop(action_id, None)
        self._sizes.pop(action_id, None)
        self._durable_seq.pop(action_id, None)
        self.loop.terminal_at.pop(action_id, None)

    def _view(self) -> tuple[dict[str, RemediationAction], LoopState]:
        """Records and loop state to write now: memory, plus the durable step
        in flight (its record, evictions and loop patch; its lock is already
        reserved in memory)."""
        actions = dict(self.actions)
        if self._inflight is None:
            return actions, self.loop
        new, evicted, patch = self._inflight
        for gone in evicted:
            actions.pop(gone, None)
        actions[new.action_id] = new
        loop = _copy_loop(self.loop)
        patch.apply(loop)
        return actions, loop

    def payload(self) -> dict[str, Any]:
        """Data of the store (called by HA at write time, in the loop).

        Carries a durable step in flight. Over the size limit with the
        non-terminal records alone, nothing is evicted and the payload is
        written anyway (counted): a non-terminal record is never dropped.
        """
        self._pending = False
        self.now()
        actions, loop = self._view()
        seq = self._seq + 1
        payload, evicted, over = self._fit(actions, loop, seq)
        for gone in evicted:
            self._forget(gone)
        self.counters["evicted_terminal"] += len(evicted)
        if over:
            self.counters["save_over_size"] += 1
            _LOGGER.warning(
                "Self-healing store over its size limit with open actions only; "
                "written anyway"
            )
        self._seq = seq
        self._last_good = payload
        self.counters["writes"] += 1
        return payload

    # -- retention ---------------------------------------------------------------

    def _idempotency_open(self, rec: IdempotencyRecord) -> bool:
        action = self.actions.get(rec.action_id)
        return action is not None and not action.is_terminal

    def _cap_idempotency(self) -> None:
        """At most ``IDEMPOTENCY_MAX`` ids; never one of an open action."""
        extra = len(self.loop.idempotency) - IDEMPOTENCY_MAX
        if extra > 0:
            oldest = sorted(
                (
                    (key, rec)
                    for key, rec in self.loop.idempotency.items()
                    if not self._idempotency_open(rec)
                ),
                key=lambda kv: (kv[1].created_at, kv[0]),
            )[:extra]
            for key, _rec in oldest:
                del self.loop.idempotency[key]

    def prune(self, now: float | None = None) -> int:
        """Drop what is past its retention. Returns the number removed.

        ``now`` (wall time, default the store's clock) is observed by the
        safety clock first and every limit compares with safety-clock time,
        so a jump ahead cannot age anything out: a terminal record is kept
        ``TERMINAL_RETENTION_S`` of safety time from the safety time it
        became terminal (``loop.terminal_at``), never from its wall stamps.
        A maintenance window (wall times set by an admin) goes only when
        both the wall and the safety clock are past its retention. Never
        dropped: a non-terminal record, the idempotency id of an open
        action, an attempt record in its 24 h window or cooldown, an open
        breaker, a hold in force.
        """
        wall = self.clock() if now is None else now
        safe = self._observe(wall)
        removed = 0
        cutoff = safe - TERMINAL_RETENTION_S
        held = self._held_ids(self.loop)
        for action in list(self.actions.values()):
            if not action.is_terminal or action.action_id in held:
                continue
            ended = self.loop.terminal_at.get(action.action_id)
            if ended is None:  # not stamped yet: its retention starts now
                self.loop.terminal_at[action.action_id] = safe
            elif ended < cutoff:
                self._forget(action.action_id)
                removed += 1
        self.counters["pruned_terminal"] += removed
        loop = self.loop
        for key, rec in list(loop.idempotency.items()):
            if rec.created_at < safe - IDEMPOTENCY_TTL_S and not self._idempotency_open(
                rec
            ):
                del loop.idempotency[key]
                removed += 1
        window_cutoff = min(float(wall), safe) - MAINTENANCE_RETENTION_S
        keep = [w for w in self.maintenance if w.end is None or w.end >= window_cutoff]
        removed += len(self.maintenance) - len(keep)
        self.maintenance = keep

        def spent(att: AttemptRecord) -> bool:
            return not _in_window(att, safe) and (
                att.cooldown_until is None or att.cooldown_until <= safe
            )

        for key, att in list(loop.attempts.items()):
            last = att.last_at or att.window_start or 0.0
            if last < safe - ATTEMPTS_RETENTION_S and spent(att):
                del loop.attempts[key]
                removed += 1
        extra = len(loop.attempts) - ATTEMPTS_MAX
        if extra > 0:
            for key, _att in sorted(
                ((k, a) for k, a in loop.attempts.items() if spent(a)),
                key=lambda kv: (kv[1].last_at or 0.0, kv[0]),
            )[:extra]:
                del loop.attempts[key]
                removed += 1
        closed = sorted(
            (
                (key, br)
                for key, br in loop.breakers.items()
                if br.state is BreakerState.CLOSED
            ),
            key=lambda kv: (kv[1].acknowledged_at or kv[1].opened_at or 0.0, kv[0]),
        )
        for key, br in closed:
            stamp = br.acknowledged_at or br.opened_at or 0.0
            if stamp < safe - TERMINAL_RETENTION_S or len(loop.breakers) > BREAKERS_MAX:
                del loop.breakers[key]
                removed += 1
        removed += loop.drop_expired_holds(safe)
        if removed:
            self.schedule()
        return removed

    # -- settings, maintenance, external writes ----------------------------------

    def set_settings(self, settings: HealSettings) -> None:
        """Replace the settings (validated by the model)."""
        if not isinstance(settings, HealSettings):
            raise HealStoreError("settings")
        self.settings = settings
        self.schedule()

    def add_maintenance(self, window: MaintenanceWindow) -> None:
        """Add a maintenance window (bounded)."""
        if any(w.window_id == window.window_id for w in self.maintenance):
            raise HealStoreError("duplicate maintenance window")
        if len(self.maintenance) >= MAINTENANCE_MAX:
            raise CapacityError("too many maintenance windows")
        self.maintenance.append(window)
        self.schedule()

    def remove_maintenance(self, window_id: str) -> bool:
        """Remove a maintenance window."""
        keep = [w for w in self.maintenance if w.window_id != window_id]
        changed = len(keep) != len(self.maintenance)
        self.maintenance = keep
        if changed:
            self.schedule()
        return changed

    def record_external_write(self, write: ExternalWrite) -> None:
        """Remember a router write from outside the engine."""
        self.loop.record_external_write(write)
        self.schedule()

    def try_external_lock(self, router_id: str, source: str, ts: float) -> str | None:
        """Take the router lock for a write from outside the engine.

        Returns the new holder's ``lock_id`` (the only key that releases
        it), or None while a repair or any other write holds the lock, also
        one from the same source.
        """
        lock = LockRecord.external(router_id, source, ts)
        if not self.loop.try_lock(lock):
            return None
        self.schedule()
        return lock.lock_id

    def release_external_lock(self, router_id: str, lock_id: str) -> bool:
        """Release a lock taken with :meth:`try_external_lock` (by its id)."""
        held = self.loop.locks.get(router_id)
        if held is None or held.holder is not LockHolder.EXTERNAL:
            return False
        if not self.loop.release_lock(router_id, lock_id):
            return False
        self.schedule()
        return True

    # -- admin operations (the caller checks the HA admin; package F audits) ----

    def release_hold(
        self, router_id: str | None, *, actor: Actor | str, ts: float
    ) -> bool:
        """An admin releases the hold of a router (None: the fleet's).

        Only when a hold was removed (the return value is True), every
        terminal record of the router whose end holds it is marked
        ``hold_released``, so the hold is not placed again when the holds
        are rebuilt from the records (a damaged loop section). Without a
        hold in place nothing changes: a call can never silently disarm the
        holds of later loads. ``ts`` is the admin's wall time (for the
        caller's audit entry).
        """
        _require_admin(actor, ts)
        gone = self.loop.holds.pop(router_id or FLEET_HOLD_KEY, None)
        if gone is None:
            return False
        if router_id is not None:
            for action_id, action in list(self.actions.items()):
                if (
                    action.router_id == router_id
                    and action.is_terminal
                    and not action.flags.hold_released
                    and hold_reason_for(action) is not None
                ):
                    self.actions[action_id] = action.with_flags(hold_released=True)
        self.schedule()
        return True

    def acknowledge_breaker(
        self, key: LoopKey, *, actor: Actor | str, ts: float
    ) -> None:
        """An admin acknowledges (closes) the breaker of ``key`` (C2-H).

        ``heal_escalation.acknowledge``: a stored open record closes with
        ``acknowledged_at``; a key only the records show open gets a closed
        record whose stamp makes the view ignore every failure that ended
        before it. Kept in memory at once, on disk with the next write (a
        lost acknowledgement leaves the breaker open: the safe side).
        ``ts`` is the admin's wall time (for the caller's audit entry).
        """
        _require_admin(actor, ts)
        self.loop.breakers = he.acknowledge(
            self.loop.breakers, key, actor=Actor.ADMIN, safe_now=self.now()
        )
        self.schedule()

    def admin_release_stuck(
        self, action_id: str, *, actor: Actor | str, ts: float
    ) -> RemediationAction:
        """An admin ends an action stuck in EXECUTING, VERIFYING or
        ROLLING_BACK: it becomes MANUAL_RECOVERY_REQUIRED (outcome unknown,
        interrupted) through the restart edges, the router lock is released
        and the router stays held (``stuck_released``) until an admin
        releases the hold. Never a new execution or rollback."""
        _require_admin(actor, ts)
        current = self._current(action_id)
        if current.state not in IN_FLIGHT_STATES:
            raise HealStoreError("action is not in a running state")
        safe = self.now()
        new = current
        if not (new.state is ActionState.VERIFYING and new.flags.interrupted):
            changes: dict[str, Any] = {}
            if new.state is ActionState.ROLLING_BACK:
                changes["rollback"] = replace(
                    new.rollback, status=RollbackStatus.UNKNOWN
                )
            new = transition(
                new,
                ActionState.VERIFYING,
                actor=Actor.RECOVERY,
                ts=ts,
                reason="released_by_admin",
                changes=changes,
            )
        new = transition(
            new,
            ActionState.MANUAL_RECOVERY_REQUIRED,
            actor=Actor.RECOVERY,
            ts=ts,
            reason="released_by_admin",
        )
        self.loop.place_hold(
            RouterHold(
                router_id=new.router_id,
                reason=HoldReason.STUCK_RELEASED,
                since=safe,
                action_id=action_id,
            )
        )
        _book(self.loop, current, new, safe)
        self.actions[action_id] = new
        self.schedule()
        return new

    def admin_force_release_lock(
        self, router_id: str, *, actor: Actor | str, ts: float
    ) -> bool:
        """An admin removes a stuck external lock; the router stays held
        (``lock_forced``) until an admin releases the hold. An engine lock
        is not touched here (see :meth:`admin_release_stuck`)."""
        _require_admin(actor, ts)
        held = self.loop.locks.get(router_id)
        if held is None or held.holder is not LockHolder.EXTERNAL:
            return False
        del self.loop.locks[router_id]
        self.loop.place_hold(
            RouterHold(
                router_id=router_id, reason=HoldReason.LOCK_FORCED, since=self.now()
            )
        )
        self.schedule()
        return True

    # -- writes --------------------------------------------------------------------

    def schedule(self, delay: float = SAVE_DELAY_S) -> None:
        """Arm one delayed write (none while one is pending or after close)."""
        if self._store is None or self.closed or (self._pending and delay > 0):
            return
        self._pending = True
        self._store.async_delay_save(self.payload, delay)

    async def _async_save_now(self) -> None:
        try:
            await self._store.async_save(self.payload())
        except Exception as err:  # noqa: BLE001 - a delayed write tries again
            _LOGGER.warning("Self-healing store not written (%s)", type(err).__name__)
            self.schedule()

    async def async_flush(self) -> None:
        """Write now (after a durable step in flight); never raises."""
        if self._store is None:
            return
        async with self._durable_lock:
            await self._async_save_now()

    async def async_close(self) -> None:
        """Last write (module off or unload), after a durable step in
        flight; no write is armed and no durable step succeeds afterwards."""
        if self._store is None:
            self.closed = True
            return
        async with self._durable_lock:
            if not self.closed:
                await self._async_save_now()
            self.closed = True

    def stats(self) -> dict[str, Any]:
        """Sizes and counters (no ids)."""
        safe = self.now()
        return {
            "bytes": self.last_bytes,
            "max_bytes": self.max_bytes,
            "actions": len(self.actions),
            "open": sum(1 for a in self.actions.values() if not a.is_terminal),
            "locks": len(self.loop.locks),
            "holds": sum(1 for h in self.loop.holds.values() if h.active(safe)),
            "fleet_paused": self.loop.fleet.paused(safe),
            "clock_jumps_ahead": self.loop.clock.jumps_ahead,
            "clock_jumps_back": self.loop.clock.jumps_back,
            **self.counters,
        }


def _require_admin(actor: Any, ts: Any) -> None:
    """Only an admin; ``ts`` must be a wall time."""
    try:
        who = Actor(actor)
    except (ValueError, TypeError):
        raise NotAdminError("admin only") from None
    if who is not Actor.ADMIN:
        raise NotAdminError("admin only")
    if (
        isinstance(ts, bool)
        or not isinstance(ts, int | float)
        or not 0 <= ts < float("inf")
    ):
        raise HealStoreError("invalid ts")


__all__ = [
    "HEAL_STORE_KEY",
    "HEAL_STORE_MINOR_VERSION",
    "HEAL_STORE_VERSION",
    "LOCK_SOURCE_ENGINE",
    "MAX_ACTIONS",
    "MAX_OPEN_PER_ROUTER",
    "STORE_MAX_BYTES",
    "STORE_READ_MAX_BYTES",
    "TERMINAL_RETENTION_S",
    "UNREADABLE_HOLD_S",
    "AddResult",
    "BusyError",
    "CapacityError",
    "DurableResult",
    "HealStoreError",
    "IdempotencyExpiredError",
    "LoadResult",
    "NotAdminError",
    "RouterHeldError",
    "RouterLockedError",
    "SelfHealingStore",
    "UnknownActionError",
    "WriteAheadRequiredError",
    "store_bytes",
]
