"""Fleet Wi-Fi tuning: the automatic run (no Home Assistant, no router code).

Runs the ``auto`` steps of :mod:`wifi_tune` one after the other against a
:class:`RadioWriter`. Developer document: ``docs/wifi-tuning.md``.

The writer for real routers and everything that decides whether a run may
start (latch, switch, pause) is :mod:`wifi_tune_engine`. :func:`async_run`
asks ``released`` before EVERY step, so a closed latch means no call at all.

Rules of a run (each one stops the run, nothing is retried):

* only steps of class ``auto``, in their order, at most ``max_steps``;
* before a step the radio must still be on the channel the plan saw
  (``state_changed`` otherwise: someone else changed it, the plan is old);
* after the write the run waits ``settle_s`` and reads back; the router must
  answer and the radio must be on the new channel, else the old channel is
  written back (``rolled_back``, or ``rollback_failed``: a person is needed);
* one step at a time, one router at a time; a failed step ends the run.

A step of kind ``width`` (160 to 80 MHz, same channel) follows the same
rules with the radio's width in place of its channel, and the channel must
not move. On a radar channel the radio is silent while it checks for radar
again, so the run reads up to :func:`width_reads` times before it gives up.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any, Final, Protocol

from .channel_plan import is_dfs
from .wifi_tune import CLASS_AUTO, KIND_WIDTH, Step

_LOGGER = logging.getLogger(__name__)

DEFAULT_SETTLE_S: Final = 90.0
# One change per run: a person (or the next night) sees its effect first.
DEFAULT_MAX_STEPS: Final = 1

RESULT_DONE: Final = "done"
RESULT_NOTHING: Final = "nothing_to_do"
RESULT_LOCKED: Final = "write_path_not_released"
RESULT_NO_WRITER: Final = "no_writer"
RESULT_STATE_CHANGED: Final = "state_changed"
RESULT_ROLLED_BACK: Final = "rolled_back"
RESULT_ROLLBACK_FAILED: Final = "rollback_failed"
RESULT_WRITE_REFUSED: Final = "write_refused"

STEP_APPLIED: Final = "applied"

# How often a width step reads back, one ``settle_s`` apart: a radar channel
# is checked for at least a minute, the weather-radar channels for ten.
READS_PLAIN: Final = 1
READS_RADAR: Final = 3
READS_WEATHER_RADAR: Final = 9
_WEATHER_RADAR: Final = frozenset({120, 124, 128})


def width_reads(step: Step) -> int:
    """How many reads a width step waits for the radio to come back."""
    block = set(step.radio.subchannels())
    if block & _WEATHER_RADAR:
        return READS_WEATHER_RADAR
    return READS_RADAR if is_dfs(block) else READS_PLAIN


class RadioWriter(Protocol):
    """What a run needs from the routers. ``None``/``False``: no answer."""

    async def read_channel(self, entry_id: str, phy: str) -> int | None:
        """The radio's channel now; None when the router does not answer."""

    async def set_channel(self, entry_id: str, phy: str, channel: int) -> bool:
        """Set the channel; False when the router refused or did not answer."""

    async def read_width(self, entry_id: str, phy: str) -> int | None:
        """The radio's channel width in MHz now; None: no answer."""

    async def set_width(self, entry_id: str, phy: str, width: int) -> bool:
        """Set the channel width; False: refused or no answer."""


@dataclass(frozen=True)
class RunResult:
    """Outcome of a run: a fixed code and what happened step by step."""

    result: str
    applied: int
    journal: tuple[dict[str, Any], ...]

    def as_dict(self) -> dict[str, Any]:
        """The result as a plain dict (codes, router titles, channels)."""
        return {
            "result": self.result,
            "applied": self.applied,
            "journal": list(self.journal),
        }


def _entry(step: Step, outcome: str) -> dict[str, Any]:
    if step.kind == KIND_WIDTH:
        return {
            "router": step.radio.router,
            "radio": step.radio.phy,
            "kind": KIND_WIDTH,
            "channel": step.radio.channel,
            "from": step.radio.width,
            "to": step.target.width,
            "outcome": outcome,
        }
    return {
        "router": step.radio.router,
        "radio": step.radio.phy,
        "from": step.radio.channel,
        "to": step.target.channel,
        "outcome": outcome,
    }


async def async_run(
    steps: Sequence[Step],
    writer: RadioWriter | None,
    *,
    released: Callable[[], bool],
    max_steps: int = DEFAULT_MAX_STEPS,
    settle_s: float = DEFAULT_SETTLE_S,
    sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
) -> RunResult:
    """Apply up to ``max_steps`` automatic steps; see the module rules."""
    todo = sorted(
        (s for s in steps if s.cls == CLASS_AUTO and s.order is not None),
        key=lambda s: s.order or 0,
    )[: max(int(max_steps), 0)]
    journal: list[dict[str, Any]] = []
    applied = 0

    def end(result: str) -> RunResult:
        if result not in (RESULT_DONE, RESULT_NOTHING):
            _LOGGER.warning("Wi-Fi tuning run stopped: %s", result)
        return RunResult(result, applied, tuple(journal))

    if not todo:
        return end(RESULT_NOTHING)
    for step in todo:
        # read at call time, before every step: a closed latch means no call
        if released() is not True:
            return end(RESULT_LOCKED)
        if writer is None:
            return end(RESULT_NO_WRITER)
        if step.kind == KIND_WIDTH:
            outcome = await _width_step(writer, step, sleep, settle_s)
            journal.append(_entry(step, outcome))
            if outcome != STEP_APPLIED:
                return end(outcome)
            applied += 1
            continue
        entry_id, phy = step.radio.key
        if await writer.read_channel(entry_id, phy) != step.radio.channel:
            journal.append(_entry(step, RESULT_STATE_CHANGED))
            return end(RESULT_STATE_CHANGED)
        if not await writer.set_channel(entry_id, phy, step.target.channel):
            # refused or lost: the old channel is written back in any case,
            # the router may have taken the change without answering
            back = await _restore(writer, step, sleep, settle_s, saved=False)
            journal.append(_entry(step, back or RESULT_WRITE_REFUSED))
            return end(back or RESULT_WRITE_REFUSED)
        await sleep(settle_s)
        if await writer.read_channel(entry_id, phy) == step.target.channel:
            applied += 1
            journal.append(_entry(step, STEP_APPLIED))
            continue
        back = await _restore(writer, step, sleep, settle_s, saved=True)
        journal.append(_entry(step, back or RESULT_ROLLED_BACK))
        return end(back or RESULT_ROLLED_BACK)
    return end(RESULT_DONE)


async def _restore(
    writer: RadioWriter,
    step: Step,
    sleep: Callable[[float], Awaitable[Any]],
    settle_s: float,
    *,
    saved: bool,
) -> str | None:
    """Put the old channel back; None when the radio is on it again.

    Always written, also when the radio still shows the old channel: the
    router may have saved the new one without applying it, and would move
    to it at its next restart. ``saved``: the router took the new channel,
    so the write back must succeed too; a radio that merely still sends on
    the old channel is not "restored" then. After a refused first write
    (nothing may have been saved at all) the radio's channel decides.
    """
    entry_id, phy = step.radio.key
    wrote = await writer.set_channel(entry_id, phy, step.radio.channel)
    await sleep(settle_s)
    if await writer.read_channel(entry_id, phy) != step.radio.channel:
        return RESULT_ROLLBACK_FAILED
    if saved and not wrote:
        return RESULT_ROLLBACK_FAILED
    return None


async def _width_is(
    writer: RadioWriter,
    step: Step,
    width: int,
    sleep: Callable[[float], Awaitable[Any]],
    settle_s: float,
) -> bool:
    """Wait for the radio to send on its channel with ``width`` again."""
    entry_id, phy = step.radio.key
    for _ in range(width_reads(step)):
        await sleep(settle_s)
        if (
            await writer.read_channel(entry_id, phy) == step.radio.channel
            and await writer.read_width(entry_id, phy) == width
        ):
            return True
    return False


async def _width_step(
    writer: RadioWriter,
    step: Step,
    sleep: Callable[[float], Awaitable[Any]],
    settle_s: float,
) -> str:
    """One step 160 -> 80 MHz: the outcome code (``applied`` or why not)."""
    entry_id, phy = step.radio.key
    old, new = step.radio.width, step.target.width
    if (
        await writer.read_channel(entry_id, phy) != step.radio.channel
        or await writer.read_width(entry_id, phy) != old
    ):
        return RESULT_STATE_CHANGED
    saved = await writer.set_width(entry_id, phy, new)
    if saved and await _width_is(writer, step, new, sleep, settle_s):
        return STEP_APPLIED
    # always written back, as for a channel (see _restore)
    wrote = await writer.set_width(entry_id, phy, old)
    restored = await _width_is(writer, step, old, sleep, settle_s)
    if not restored or (saved and not wrote):
        return RESULT_ROLLBACK_FAILED
    return RESULT_ROLLED_BACK if saved else RESULT_WRITE_REFUSED
