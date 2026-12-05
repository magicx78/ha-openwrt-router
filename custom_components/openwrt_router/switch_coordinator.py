"""DataUpdateCoordinator for one managed SNMP switch.

``SwitchCoordinator.data`` is the switch snapshot of contract section 7.3
(``docs/plans/2026-11-30-managed-switch.md``), built by the pure
``switch_model.SwitchModel``. All SNMP traffic goes through
``snmp_api.SnmpSwitchClient``; this module opens no socket itself.

Schedule
--------
* First refresh: a static poll, then a counter poll.
* Every ``update_interval`` (option ``scan_interval``, default 30 s, clamped
  to 15-300 s): a counter poll.
* A static poll again when 10 minutes have passed since the last successful
  one, and at once (in the same refresh, after the counter poll) when the
  counter poll found a restart (sysUpTime). A restart's static poll stays
  due when it fails, so the next refresh tries it first.
* When a counter poll names another set of interfaces than the PREVIOUS
  counter poll (renumbering, module plugged in or out), one extra static poll
  at once, but at most one such extra poll per ``STATIC_INTERVAL_S``; a
  lasting difference between the static list and the counter list does not
  trigger anything (the regular 10-minute poll still runs).
* While any listed port has only 32-bit octet counters the interval is
  capped at 25 s (logged once): the single-wrap rule of the model can only
  prove a rate for gaps < 34.36 s at 1 Gbit/s, and the real gap between two
  counter readings is the interval plus the time a poll takes.
* The counter poll's time stamp is the middle of the poll (end - duration/2):
  the counters were read somewhere during the poll, not at its end.

One poll at a time: a refresh that arrives while a poll runs does not start
a second one; it waits for the running poll and returns its result. Home
Assistant schedules the next refresh only after a refresh has finished, so an
overrunning poll delays the next one instead of piling up. A whole refresh is
bounded by ``POLL_DEADLINE_S``.

Failures
--------
``SnmpTimeoutError`` (no answer: switch down, SNMP off or wrong community -
SNMP v2c cannot tell them apart), any other ``SnmpError`` (a broken reply),
the deadline and an internal error (an unexpected exception, logged with its
traceback at DEBUG only when it came from the pure model, whose texts cannot
contain the community) become ``UpdateFailed``. Its text names host and port
and never contains the community: it is built from our own words plus the
client's message (which never quotes the community, see ``snmp_api``); only
that foreign part is masked once more, so the host in our own words is never
rewritten. The exception is raised outside the ``except`` block, so it
carries no ``__cause__``/``__context__``. Before raising, ``data`` is
replaced by a snapshot with ``reachable: False`` (Home Assistant keeps
``data`` on failure; the topology reads ``reachable`` from it). Values stay,
rates show ``None``. The snapshot never holds the error text or the
community. A refresh that joined a poll whose task was cancelled fails too.

After a failure the model keeps its counter baseline. The next successful
counter poll is judged by the model's normal rules: a 64-bit delta across the
gap is a true average (unless the window exceeds 900 s), a 32-bit delta only
when the gap is provably below one wrap, and a reboot during the gap is
caught by the sysUpTime check.

Private polls (1.55.0, contract 7.11)
-------------------------------------
Only for a switch with a private profile (``SwitchModel.private_profile``).
Two kinds: ``loop_state`` every 120 s (and at once when a storm starts, at
most once per 60 s, unless the kind is backing off) and ``protection``
every 600 s. A refresh runs at most ONE due kind (``loop_state`` first),
only after its public part succeeded, never in the first successful
refresh, and only while at least ``PRIVATE_MIN_REMAINING_S`` of the
``POLL_DEADLINE_S`` are left; a private poll has its own deadline of
``PRIVATE_DEADLINE_S``.

A failed private poll never makes the switch unreachable and never raises
``UpdateFailed``: the kind's values become ``None`` (status "failed") and
it backs off (2 x its interval, doubling, at most 60 min); one INFO line on
the first failure, one on recovery. A switch without the private
protection scalars turns ``protection`` "unsupported" until the entry is
reloaded; ``loop_state`` has no scalars and is never "unsupported" (an
empty loop table is "no data" and is read again in 120 s).

Crash guard (old firmware may restart on an unusual walk): a kind whose
private poll FAILED is a suspect until the next counter poll reaches the
switch. When that counter poll finds a restart, the kind is "suspended"
until the entry is reloaded (Repairs issue R3, ``switch_alerts``); any
other answer clears the suspicion. A time window after the poll's start
would not do: ``loop_state`` runs every 120 s, so nearly every unrelated
restart (power cut) would fall inside such a window.

MAC table (1.57.0, contract 7.12)
---------------------------------
A third private kind, ``fdb``, after ``loop_state`` and ``protection`` and
under the same rules (at most one private kind per refresh, never in the
first refresh, the remaining-time rule, backoff and crash guard). It reads
the MAC table one page (at most 32 rows) per refresh: a round starts every
``FDB_ROUND_INTERVAL_S`` (300 s, the switch's aging time) and its next page
is due in the next refresh. A failed page drops the running round (the last
complete one stays valid for its hold time). A round that ends too large or
too slow backs off like a failure (doubling, at most 1 h), but is no crash
suspect: the switch did answer. The real switch walks the column in its own
order, not in OID order (1.57.1): every page gets the OIDs its round has
read, and a page that repeats one (a loop) ends the round cleanly like a
failed page, with ``last_failure: "not_advancing"`` and no crash suspect.
Every other failure records its reason in ``last_failure`` too. The option
``switch_fdb_enabled`` (default on) switches the kind off; it is read when
the coordinator is built (the options flow reloads the entry). The MAC table
never enters ``data``: ``fdb_table()`` hands it to the topology.

The runtime data of a switch entry will carry this coordinator under the
attribute ``switch_coordinator`` (``RUNTIME_ATTR``), never ``coordinator``,
so the routers' fleet loops skip switch entries (contract 7.5). Wiring it
into setup is package 3.
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from typing import Any, Final

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .snmp_api import (
    PRIVATE_LOOP_STATE,
    PRIVATE_PAUSE_S,
    PRIVATE_PROTECTION,
    SnmpError,
    SnmpSwitchClient,
    SnmpTimeoutError,
)
from .switch_fdb import (
    FAIL_NOT_ADVANCING,
    FAIL_SNMP_ERROR,
    FAIL_TIMEOUT,
    FAIL_UNEXPECTED,
    FDB_ROUND_INTERVAL_S,
    KIND_FDB,
    PAGE_DONE,
    PAGE_FAILED,
    PAGE_RUNNING,
)
from .switch_model import SwitchModel

_LOGGER = logging.getLogger(__name__)

RUNTIME_ATTR: Final = "switch_coordinator"

# Entry keys of contract 7.2 (package 3 moves them to const.py).
KEY_HOST: Final = "host"
KEY_PORT: Final = "port"
KEY_COMMUNITY: Final = "community"
KEY_SCAN_INTERVAL: Final = "scan_interval"
KEY_FDB_ENABLED: Final = "switch_fdb_enabled"  # 1.57.0, option
DEFAULT_FDB_ENABLED: Final = True

DEFAULT_PORT: Final = 161
DEFAULT_SCAN_INTERVAL_S: Final = 30
MIN_SCAN_INTERVAL_S: Final = 15
MAX_SCAN_INTERVAL_S: Final = 300
# 25 s, not 30 s: the real gap is the interval plus the poll's duration and
# must stay below 2**32 bytes at 1 Gbit/s (34.36 s).
MAX_INTERVAL_32BIT_S: Final = 25
STATIC_INTERVAL_S: Final = 600.0
EXTRA_STATIC_MIN_GAP_S: Final = STATIC_INTERVAL_S
POLL_DEADLINE_S: Final = 45.0
_MASK: Final = "***"

# Private polls (1.55.0): order = priority within one refresh. ``fdb``
# (1.57.0): the interval is the start of one MAC table round to the next.
PRIVATE_ORDER: Final = (PRIVATE_LOOP_STATE, PRIVATE_PROTECTION, KIND_FDB)
PRIVATE_INTERVALS_S: Final[dict[str, float]] = {
    PRIVATE_LOOP_STATE: 120.0,
    PRIVATE_PROTECTION: 600.0,
    KIND_FDB: FDB_ROUND_INTERVAL_S,
}
PRIVATE_DEADLINE_S: Final = 10.0
PRIVATE_MIN_REMAINING_S: Final = 15.0
PRIVATE_MAX_BACKOFF_S: Final = 3600.0
STORM_LOOP_MIN_GAP_S: Final = 60.0


class _Masked:
    """Holds the community for masking; its repr never shows it."""

    __slots__ = ("value",)

    def __init__(self, value: str) -> None:
        self.value = value

    def __repr__(self) -> str:
        return "<masked>"


def clamp_scan_interval(value: Any) -> int:
    """The option value as seconds in 15-300; anything unusable is 30."""
    if type(value) not in (int, float) or not math.isfinite(value):  # bool, str, NaN
        return DEFAULT_SCAN_INTERVAL_S
    return int(max(MIN_SCAN_INTERVAL_S, min(MAX_SCAN_INTERVAL_S, value)))


class SwitchCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls one managed switch over SNMP v2c (read-only)."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry | None = None,
        *,
        host: str | None = None,
        port: int | None = None,
        community: str | None = None,
        scan_interval: Any = None,
        entry_id: str | None = None,
        timeout: float = 2.0,
        retries: int = 1,
        monotonic: Callable[[], float] = time.monotonic,
        utcnow: Callable[[], datetime] = dt_util.utcnow,
        private_pause: float = PRIVATE_PAUSE_S,
        fdb_enabled: bool | None = None,
    ) -> None:
        """Build from a config entry, or from explicit values (tests).

        Explicit values win over the entry's ``data`` / ``options``.
        """
        data: Mapping[str, Any] = entry.data if entry is not None else {}
        options: Mapping[str, Any] = entry.options if entry is not None else {}
        host = host if host is not None else data.get(KEY_HOST)
        port = port if port is not None else data.get(KEY_PORT, DEFAULT_PORT)
        secret = community if community is not None else data.get(KEY_COMMUNITY)
        if scan_interval is None:
            scan_interval = options.get(KEY_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_S)
        if entry_id is None:
            entry_id = entry.entry_id if entry is not None else ""
        if fdb_enabled is None:
            fdb_enabled = options.get(KEY_FDB_ENABLED, DEFAULT_FDB_ENABLED) is not False
        if not isinstance(host, str) or not isinstance(secret, str):
            raise TypeError("switch host and community must be strings")

        # Raises ValueError/TypeError for a bad host, port or community.
        self._client = SnmpSwitchClient(
            host,
            port,
            secret,
            timeout=timeout,
            retries=retries,
            private_pause=private_pause,
        )
        self.__community = _Masked(secret)  # only used to mask error texts
        self._target = f"{host}:{port}"
        self._configured_s = clamp_scan_interval(scan_interval)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"openwrt_router switch {self._target}",
            update_interval=timedelta(seconds=self._configured_s),
        )
        self._model = SwitchModel(entry_id, host)
        self._monotonic = monotonic
        self._utcnow = utcnow
        self._next_static_at: float | None = None
        self._last_extra_static_at: float | None = None
        self._poll_lock = asyncio.Lock()
        self._last_error: str | None = None
        self._cap_logged = False
        # private polls
        self._good_refreshes = 0
        self._private_next: dict[str, float | None] = dict.fromkeys(PRIVATE_ORDER)
        self._private_backoff: dict[str, float] = dict.fromkeys(PRIVATE_ORDER, 0.0)
        self._crash_suspect: dict[str, bool] = dict.fromkeys(PRIVATE_ORDER, False)
        self._private_off: dict[str, str | None] = dict.fromkeys(PRIVATE_ORDER)
        self._storm_loop_at: float | None = None
        if not fdb_enabled:
            self._private_off[KIND_FDB] = "off"
            self._model.set_fdb_status("off")

    def __repr__(self) -> str:
        return f"SwitchCoordinator({self._target})"

    # -- public --------------------------------------------------------------

    @property
    def client(self) -> SnmpSwitchClient:
        """The SNMP client (for the config flow's connection test)."""
        return self._client

    @property
    def configured_interval(self) -> int:
        """The interval the owner chose (s), before the 32-bit cap."""
        return self._configured_s

    def fdb_table(self) -> Mapping[str, int] | None:
        """MAC -> ifIndex of the valid MAC table round (contract 7.12).

        ``None`` without a valid round, without a private profile or with
        the option off. Client data: never log it, never put it into
        ``data`` or the diagnostics.
        """
        return self._model.fdb_table(self._monotonic())

    # -- DataUpdateCoordinator -----------------------------------------------

    async def _async_update_data(self) -> dict[str, Any]:
        """One refresh. Never two polls at once (see module docstring)."""
        if self._poll_lock.locked():
            _LOGGER.debug("Switch %s: poll still running, joining it", self._target)
            async with self._poll_lock:
                pass
            error = self._last_error
        else:
            async with self._poll_lock:
                # If this task is cancelled mid-poll, refreshes that joined
                # it must not report the old (successful) state.
                self._last_error = f"Switch {self._target}: poll was cancelled"
                error = await self._async_poll_cycle()
        if error is not None:
            raise UpdateFailed(error)
        return self._model.snapshot()

    # -- internals -----------------------------------------------------------

    async def _async_poll_cycle(self) -> str | None:
        """Run the polls of one refresh; return an error text or None."""
        error: str | None = None
        cycle_start = self._monotonic()
        storm_started = False
        try:
            async with asyncio.timeout(POLL_DEADLINE_S):
                if self._static_due():
                    await self._async_static_poll()
                outcome = await self._async_counter_poll()
                storm_started = bool(getattr(outcome, "storm_started", False))
                self._crash_guard(reboot=outcome.reboot)
                if outcome.reboot:
                    _LOGGER.debug("Switch %s: restarted, static poll now", self._target)
                    self._next_static_at = None  # stays due if this one fails
                    await self._async_static_poll()
                elif outcome.interfaces_changed and self._extra_static_allowed():
                    _LOGGER.debug(
                        "Switch %s: interfaces changed, static poll now", self._target
                    )
                    self._last_extra_static_at = self._monotonic()
                    self._next_static_at = None
                    await self._async_static_poll()
        except SnmpTimeoutError as err:
            error = (
                f"Switch {self._target} did not answer (switch down, SNMP off "
                f"or wrong community): {self._mask(str(err))}"
            )
        except SnmpError as err:
            error = (
                f"Switch {self._target}: SNMP error {type(err).__name__}: "
                f"{self._mask(str(err))}"
            )
        except TimeoutError:
            error = (
                f"Switch {self._target}: poll took longer than {POLL_DEADLINE_S:g} s"
            )
        except Exception as err:  # noqa: BLE001 - never leak a library text
            error = f"Switch {self._target}: unexpected {type(err).__name__}"
        if error is not None:
            self._model.mark_unreachable()
            self.data = self._model.snapshot()
            self._last_error = error
            return error
        self._last_error = None
        self._apply_interval_cap()
        self._good_refreshes += 1
        await self._async_private_step(cycle_start, storm_started=storm_started)
        return None

    # -- private polls -------------------------------------------------------

    def _private_kind_due(self, kind: str, now: float) -> bool:
        if self._private_off[kind] is not None:
            return False
        due = self._private_next[kind]
        return due is None or now >= due

    async def _async_private_step(
        self, cycle_start: float, *, storm_started: bool
    ) -> None:
        """Run at most one due private kind (see module docstring)."""
        if self._model.private_profile is None or self._good_refreshes < 2:
            return
        now = self._monotonic()
        if (
            storm_started
            and self._private_off[PRIVATE_LOOP_STATE] is None
            and self._private_backoff[PRIVATE_LOOP_STATE] == 0.0
            and (
                self._storm_loop_at is None
                or now - self._storm_loop_at >= STORM_LOOP_MIN_GAP_S
            )
        ):
            _LOGGER.debug("Switch %s: storm started, loop state now", self._target)
            self._storm_loop_at = now
            self._private_next[PRIVATE_LOOP_STATE] = now
        if POLL_DEADLINE_S - (now - cycle_start) < PRIVATE_MIN_REMAINING_S:
            _LOGGER.debug("Switch %s: no time left for a private poll", self._target)
            return
        for kind in PRIVATE_ORDER:
            if self._private_kind_due(kind, now):
                if kind == KIND_FDB:
                    await self._async_fdb_page()
                else:
                    await self._async_private_poll(kind)
                return

    async def _async_fdb_page(self) -> None:
        """One page of the MAC table (see module docstring)."""
        fdb = self._model.fdb
        if not fdb.running:
            fdb.start(self._monotonic())
        started = fdb.round_started
        error: str | None = None
        failure = FAIL_UNEXPECTED
        page: Any = None
        try:
            async with asyncio.timeout(PRIVATE_DEADLINE_S):
                # 1.57.1: the switch walks the column in its own order; the
                # round's read OIDs tell the client what progress is
                page = await self._client.async_read_fdb_page(fdb.cursor, seen=fdb.seen)
        except SnmpTimeoutError as err:
            error = f"{type(err).__name__}: {self._mask(str(err))}"
            failure = FAIL_TIMEOUT
        except SnmpError as err:
            error = f"{type(err).__name__}: {self._mask(str(err))}"
            failure = FAIL_SNMP_ERROR
        except TimeoutError:
            error = f"took longer than {PRIVATE_DEADLINE_S:g} s"
            failure = FAIL_TIMEOUT
        except Exception as err:  # noqa: BLE001 - never leak a library text
            error = f"unexpected {type(err).__name__}"
        now = self._monotonic()
        if error is not None:
            self._private_failed(KIND_FDB, now, error, failure=failure)
            return
        try:
            outcome = self._model.apply_fdb_page(page, mono=now, wall=self._utcnow())
        except Exception:  # the pure model never sees the community
            _LOGGER.debug("Switch %s: model failed", self._target, exc_info=True)
            outcome = None
        if outcome is None or outcome == PAGE_FAILED:
            # A repeated OID (a loop of the switch) or an unusable page: the
            # round ends cleanly and is dropped; the assembler has recorded
            # its reason. The switch did answer: no crash suspect.
            if outcome is None:
                reason = "unexpected model error"
                self._private_failed(KIND_FDB, now, reason, failure=FAIL_UNEXPECTED)
            else:
                last = fdb.last_failure
                reason = (
                    "the switch repeated a row of its MAC table"
                    if last == FAIL_NOT_ADVANCING
                    else f"unusable MAC table page ({last})"
                )
                self._private_failed(KIND_FDB, now, reason)
            self._crash_suspect[KIND_FDB] = False  # the switch did answer
            return
        if outcome == PAGE_RUNNING:
            self._private_next[KIND_FDB] = now  # the next page in the next refresh
            return
        if outcome == PAGE_DONE:
            if self._private_backoff[KIND_FDB]:
                _LOGGER.info("Switch %s: private fdb poll works again", self._target)
            self._private_backoff[KIND_FDB] = 0.0
            base = started if started is not None else now
            self._private_next[KIND_FDB] = base + FDB_ROUND_INTERVAL_S
            return
        # Too large or too slow: the same table will not fit next time either,
        # so back off like a failure; the switch did answer (no crash suspect).
        self._private_backoff_step(KIND_FDB, now, f"MAC table round {outcome}")

    async def _async_private_poll(self, kind: str) -> None:
        error: str | None = None
        result: Any = None
        try:
            async with asyncio.timeout(PRIVATE_DEADLINE_S):
                result = await self._client.async_poll_private(kind)
        except SnmpError as err:
            error = f"{type(err).__name__}: {self._mask(str(err))}"
        except TimeoutError:
            error = f"took longer than {PRIVATE_DEADLINE_S:g} s"
        except Exception as err:  # noqa: BLE001 - never leak a library text
            error = f"unexpected {type(err).__name__}"
        now = self._monotonic()
        if error is None:
            try:
                self._model.apply_private(kind, result, mono=now, wall=self._utcnow())
            except Exception:  # the pure model never sees the community
                _LOGGER.debug("Switch %s: model failed", self._target, exc_info=True)
                self._private_failed(kind, now, "unexpected model error")
                self._crash_suspect[kind] = False  # the switch did answer
                return
        if error is not None:
            self._private_failed(kind, now, error)
            return
        if getattr(result, "supported", None) is not True:
            self._private_off[kind] = "unsupported"
            _LOGGER.info(
                "Switch %s does not answer the private %s objects; "
                "not asked again until the entry is reloaded",
                self._target,
                kind,
            )
            return
        if self._private_backoff[kind]:
            _LOGGER.info("Switch %s: private %s poll works again", self._target, kind)
        self._private_backoff[kind] = 0.0
        self._private_next[kind] = now + PRIVATE_INTERVALS_S[kind]

    def _private_failed(
        self, kind: str, now: float, error: str, *, failure: str | None = None
    ) -> None:
        """Back off, suspect a crash, report ``failed``.

        ``failure`` (fdb only, ``switch_fdb.FDB_FAILURES``) becomes the
        block's ``last_failure``; without it the recorded reason stays.
        """
        self._private_backoff_step(kind, now, error)
        self._crash_suspect[kind] = True
        if kind == KIND_FDB:
            self._model.set_fdb_status("failed", failure=failure)
        else:
            self._set_private_status(kind, "failed")

    def _private_backoff_step(self, kind: str, now: float, reason: str) -> None:
        """Double the kind's backoff (first: twice its interval, at most 1 h)."""
        backoff = self._private_backoff[kind]
        if backoff == 0.0:
            _LOGGER.info(
                "Switch %s: private %s poll failed (%s); trying again later",
                self._target,
                kind,
                reason,
            )
            backoff = 2 * PRIVATE_INTERVALS_S[kind]
        else:
            backoff = min(2 * backoff, PRIVATE_MAX_BACKOFF_S)
        self._private_backoff[kind] = backoff
        self._private_next[kind] = now + backoff

    def _set_private_status(self, kind: str, status: str) -> None:
        if kind == KIND_FDB:
            self._model.set_fdb_status(status)
        else:
            self._model.set_private_status(kind, status)

    def _crash_guard(self, *, reboot: bool) -> None:
        """A counter poll reached the switch: judge the suspects (docstring)."""
        for kind in PRIVATE_ORDER:
            suspect = self._crash_suspect[kind]
            self._crash_suspect[kind] = False
            if not (reboot and suspect) or self._private_off[kind] is not None:
                continue
            self._private_off[kind] = "suspended"
            self._set_private_status(kind, "suspended")
            _LOGGER.warning(
                "Switch %s restarted after a failed private %s poll; that poll "
                "is off until the entry is reloaded",
                self._target,
                kind,
            )

    def _static_due(self) -> bool:
        return self._next_static_at is None or self._monotonic() >= self._next_static_at

    def _extra_static_allowed(self) -> bool:
        last = self._last_extra_static_at
        return last is None or self._monotonic() - last >= EXTRA_STATIC_MIN_GAP_S

    async def _async_static_poll(self) -> None:
        result = await self._client.async_poll(static=True)
        now = self._monotonic()
        try:
            self._model.apply_static(result, mono=now, wall=self._utcnow())
        except Exception:
            # The pure model never sees the community: its traceback is safe.
            _LOGGER.debug("Switch %s: model failed", self._target, exc_info=True)
            raise
        self._next_static_at = now + STATIC_INTERVAL_S

    async def _async_counter_poll(self) -> Any:
        started = self._monotonic()
        result = await self._client.async_poll(static=False)
        ended = self._monotonic()
        # The counters were read during the poll: stamp its middle.
        mono = ended - (ended - started) / 2
        try:
            return self._model.apply_counter(result, mono=mono, wall=self._utcnow())
        except Exception:
            _LOGGER.debug("Switch %s: model failed", self._target, exc_info=True)
            raise

    def _apply_interval_cap(self) -> None:
        ports = self._model.snapshot()["ports"]
        only_32 = any(port["counter_width"] == 32 for port in ports)
        seconds = self._configured_s
        if only_32 and seconds > MAX_INTERVAL_32BIT_S:
            seconds = MAX_INTERVAL_32BIT_S
            if not self._cap_logged:
                self._cap_logged = True
                _LOGGER.info(
                    "Switch %s has only 32-bit traffic counters: polling every "
                    "%d s instead of %d s so rates stay provable",
                    self._target,
                    seconds,
                    self._configured_s,
                )
        if self.update_interval != timedelta(seconds=seconds):
            self.update_interval = timedelta(seconds=seconds)

    def _mask(self, text: str) -> str:
        """Mask the community in a FOREIGN text (never in our own words)."""
        secret = self.__community.value
        return text.replace(secret, _MASK) if secret else text
