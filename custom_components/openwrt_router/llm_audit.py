"""LLM connector v1: audit, rate limit and the module key (no HA llm import).

Concept section 5.6: the core's audit ring is too small for one entry per
call (30 calls a minute would push the connector's own trail out within
minutes). So calls are summed per tool, user and hour and written as ONE
``llm_connector.usage_hourly`` event (calls, errors, bytes) when the hour
is over (on the next call, the five-minute tick, when Home Assistant stops
or when the connector shuts down). Only a refusal
(``llm_connector.call_refused``) or a failure (``llm_connector.call_failed``)
is a single entry, deduplicated per tool and reason by the core's cooldown.
Every action (llm_actions) is an entry of its own (``llm_connector.action``).
Event data carries tool names, codes and counters only.

The rate limit (30 calls per minute and user, in memory) and the module key
for ``device_ref`` (``llm_connector`` / ``device_ref``, never the Time
Machine key) live here as well. Nothing here ever raises to the caller: an
audit that cannot be written is counted and logged by type only.
"""

from __future__ import annotations

import contextlib
import logging
import time
from collections import deque
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any, Final

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

MODULE: Final = "llm_connector"
EVENT_PREFIX: Final = "llm_connector."
EVENT_USAGE_HOURLY: Final = "llm_connector.usage_hourly"
EVENT_CALL_REFUSED: Final = "llm_connector.call_refused"
EVENT_CALL_FAILED: Final = "llm_connector.call_failed"
EVENT_ACTION: Final = "llm_connector.action"
KEY_PURPOSE: Final = "device_ref"
RATE_LIMIT_CALLS: Final = 30
RATE_LIMIT_WINDOW_S: Final = 60.0
ACTION_LIMIT_CALLS: Final = 20
ACTION_LIMIT_WINDOW_S: Final = 600.0
# an action that only asked for confirmation
RESULT_ASKED: Final = "needs_confirmation"
_HOUR_S: Final = 3600
_NO_USER: Final = ""
# at most this many users are tracked by the rate limit at once
_MAX_RATE_USERS: Final = 256


class LlmAudit:
    """Hourly usage, single refusal/failure entries, rate limit, module key."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.hass = hass
        self._clock = clock
        self._monotonic = monotonic
        self._core: Any = None
        self._api: Any = None
        self._unsub_prefix: Callable[[], None] | None = None
        self._key: bytes | None = None
        self._closed = False
        # (hour start, tool, user id) -> [calls, errors, bytes]
        self._usage: dict[tuple[int, str, str], list[int]] = {}
        self._rate: dict[str, deque[float]] = {}
        self._action_rate: dict[str, deque[float]] = {}
        self.counters: dict[str, int] = {
            "refused": 0,
            "failed": 0,
            "rate_limited": 0,
            "actions": 0,
            "hourly_written": 0,
            "audit_unavailable": 0,
        }

    # -- core binding --------------------------------------------------------------

    async def async_bind(self) -> bool:
        """Bind to the running core and register ``llm_connector.``; never raises."""
        if self._closed:
            return False
        from .enterprise_core import async_get_core

        core = async_get_core(self.hass)
        if core is not None and core is self._core and self._api is not None:
            return True
        self._unbind()
        if core is None or getattr(core, "closed", False):
            return False
        try:
            from .config_api import async_get_configuration_api

            api = await async_get_configuration_api(self.hass, 1)
            unsub = api.register_event_prefix(EVENT_PREFIX, module=MODULE)
        except Exception as err:  # noqa: BLE001 - the tools work without audit
            _LOGGER.debug("LLM connector: core not bound (%s)", type(err).__name__)
            return False
        self._core, self._api, self._unsub_prefix = core, api, unsub
        return True

    def _unbind(self) -> None:
        if self._unsub_prefix is not None:
            with contextlib.suppress(Exception):  # a closed core removed it already
                self._unsub_prefix()
        self._core = self._api = self._unsub_prefix = None
        self._key = None

    async def async_device_key(self) -> bytes | None:
        """The connector's own key for ``device_ref`` (None without a core)."""
        if not await self.async_bind():
            return None
        if self._key is not None:
            return self._key
        try:
            key = await self._api.async_get_module_key(
                MODULE, KEY_PURPOSE, registration=self._unsub_prefix
            )
        except Exception as err:  # noqa: BLE001 - the device tools refuse then
            _LOGGER.warning("LLM connector: no device key (%s)", type(err).__name__)
            return None
        if isinstance(key, bytes) and len(key) >= 16:
            self._key = key
        return self._key

    # -- rate limit ------------------------------------------------------------------

    def allow(self, user_id: str | None) -> bool:
        """True if ``user_id`` made fewer than 30 calls in the last minute."""
        return self._allow(self._rate, user_id, RATE_LIMIT_CALLS, RATE_LIMIT_WINDOW_S)

    def allow_action(self, user_id: str | None) -> bool:
        """True if ``user_id`` asked for fewer than 20 actions in ten minutes."""
        return self._allow(
            self._action_rate, user_id, ACTION_LIMIT_CALLS, ACTION_LIMIT_WINDOW_S
        )

    def _allow(
        self,
        rate: dict[str, deque[float]],
        user_id: str | None,
        calls: int,
        window_s: float,
    ) -> bool:
        now = self._monotonic()
        user = user_id or _NO_USER
        window = rate.get(user)
        if window is None:
            if len(rate) >= _MAX_RATE_USERS:
                self._forget_idle(rate, now, window_s)
            window = rate[user] = deque()
        while window and now - window[0] >= window_s:
            window.popleft()
        if len(window) >= calls:
            self.counters["rate_limited"] += 1
            return False
        window.append(now)
        return True

    @staticmethod
    def _forget_idle(
        rate: dict[str, deque[float]], now: float, window_s: float
    ) -> None:
        for user in [u for u, w in rate.items() if not w or now - w[-1] >= window_s]:
            del rate[user]

    # -- recording -------------------------------------------------------------------

    def record(
        self, tool: str, user_id: str | None, *, size: int, error: str | None = None
    ) -> None:
        """Count one answered call (an error answer counts as call and error)."""
        if self._closed:
            return
        hour = self._hour()
        self._flush(before=hour)
        bucket = self._usage.setdefault((hour, tool, user_id or _NO_USER), [0, 0, 0])
        bucket[0] += 1
        bucket[1] += 1 if error else 0
        bucket[2] += max(0, int(size))

    def refused(self, tool: str, user_id: str | None, reason: str) -> None:
        """One refused call (not authorised, rate limited)."""
        self.counters["refused"] += 1
        self._emit(EVENT_CALL_REFUSED, tool, user_id, reason, severity="warning")

    def failed(self, tool: str, user_id: str | None, reason: str) -> None:
        """One call that ended with an error code."""
        self.counters["failed"] += 1
        self._emit(EVENT_CALL_FAILED, tool, user_id, reason, severity="warning")

    def acted(self, tool: str, user_id: str | None, trace: Mapping[str, str]) -> None:
        """One action, always an entry of its own (never summed or merged).

        ``trace``: codes only (``result``, ``router_id``). A question for
        confirmation changed nothing and leaves no entry.
        """
        if self._closed or trace.get("result") == RESULT_ASKED:
            return
        self.counters["actions"] += 1
        self._write(
            EVENT_ACTION,
            user_id,
            {"tool": tool, **trace},
            severity="warning",
            # On the event itself: the audit is filtered by it (diagnostics, panel).
            router_id=trace.get("router_id"),
        )

    def flush(self) -> None:
        """Write the summaries of hours that are over (the periodic tick)."""
        if not self._closed:
            self._flush(before=self._hour())

    def flush_open(self) -> None:
        """Write every hour now, the running one too (Home Assistant stops)."""
        if not self._closed:
            self._flush(before=None)

    def close(self) -> None:
        """Write every open hour, release the prefix; later calls do nothing."""
        if self._closed:
            return
        self._flush(before=None)
        self._closed = True
        self._unbind()
        self._rate.clear()
        self._action_rate.clear()

    def summary(self) -> dict[str, Any]:
        """Counters for diagnostics (no user, no tool argument)."""
        hour = self._hour()
        return {
            "audit_bound": self._api is not None,
            "calls_this_hour": sum(
                v[0] for (h, _t, _u), v in self._usage.items() if h == hour
            ),
            **self.counters,
        }

    # -- internals -------------------------------------------------------------------

    def _hour(self) -> int:
        now = self._clock()
        return int(now // _HOUR_S * _HOUR_S)

    def _flush(self, *, before: int | None) -> None:
        """Write the buckets of hours before ``before`` (all with None)."""
        due = [k for k in self._usage if before is None or k[0] < before]
        for key in sorted(due):
            calls, errors, size = self._usage.pop(key)
            hour, tool, user = key
            data = {
                "tool": tool,
                "hour": datetime.fromtimestamp(hour, UTC).isoformat(),
                "calls": calls,
                "errors": errors,
                "bytes": size,
            }
            if self._write(EVENT_USAGE_HOURLY, user or None, data, severity="info"):
                self.counters["hourly_written"] += 1

    def _emit(
        self,
        event_type: str,
        tool: str,
        user_id: str | None,
        reason: str,
        *,
        severity: str,
    ) -> None:
        if self._closed:
            return
        self._write(
            event_type,
            user_id,
            {"tool": tool, "reason": reason},
            severity=severity,
            dedup_key=f"{tool}:{reason}",
        )

    def _write(
        self,
        event_type: str,
        user_id: str | None,
        data: dict[str, Any],
        *,
        severity: str,
        dedup_key: str | None = None,
        router_id: str | None = None,
    ) -> bool:
        api = self._api
        if api is None or getattr(self._core, "closed", False):
            # a closed core keeps the event in memory but never stores it
            self.counters["audit_unavailable"] += 1
            return False
        try:
            from .core_models import Actor, ActorKind, Severity

            actor = (
                Actor(kind=ActorKind.USER, user_id=user_id, module=MODULE)
                if user_id
                else Actor.for_module(MODULE)
            )
            api.emit(
                event_type,
                source=MODULE,
                severity=Severity(severity),
                actor=actor,
                router_id=router_id,
                dedup_key=dedup_key,
                data=data,
            )
        except Exception as err:  # noqa: BLE001 - never fails a tool call
            self.counters["audit_unavailable"] += 1
            _LOGGER.debug("LLM connector: audit not written (%s)", type(err).__name__)
            return False
        return True


__all__ = [
    "ACTION_LIMIT_CALLS",
    "ACTION_LIMIT_WINDOW_S",
    "EVENT_ACTION",
    "EVENT_CALL_FAILED",
    "EVENT_CALL_REFUSED",
    "EVENT_PREFIX",
    "EVENT_USAGE_HOURLY",
    "MODULE",
    "RATE_LIMIT_CALLS",
    "RATE_LIMIT_WINDOW_S",
    "RESULT_ASKED",
    "LlmAudit",
]
