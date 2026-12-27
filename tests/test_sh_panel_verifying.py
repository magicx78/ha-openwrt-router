"""Constants the Self-Healing tab repeats from the engine stay equal.

The tab counts the earliest verdict of a running verification itself and
names the engine's intervals in a sentence; the routes do not send them.
"""

from __future__ import annotations

from pathlib import Path
import re

from custom_components.openwrt_router import heal_engine, heal_verify

_SRC = (
    Path(heal_engine.__file__).parent
    / "frontend/topology/src/enterprise/selfhealing"
)


def test_settle_time_and_intervals_match_the_engine() -> None:
    """``VERIFY_SETTLE_S`` and the minutes in the texts."""
    logic = (_SRC / "shLogic.ts").read_text(encoding="utf-8")
    view = (_SRC / "SelfHealingView.tsx").read_text(encoding="utf-8")
    match = re.search(r"export const VERIFY_SETTLE_S = (\d+);", logic)
    assert match is not None
    assert int(match[1]) == heal_verify.VERIFY_SETTLE_S
    settle = heal_verify.VERIFY_SETTLE_S // 60
    tick = int(heal_engine.TICK_S // 60)
    hold = heal_verify.VERIFY_CLEAR_HOLD_S // 60
    assert f"frühestens {settle} Minuten danach" in view
    assert f"Geprüft wird alle {tick} Minuten" in view
    assert f"wenn er {hold} Minuten behoben bleibt" in view


def test_planning_states_match_the_engine() -> None:
    """The states in which the tab lists every blocker."""
    logic = (_SRC / "shLogic.ts").read_text(encoding="utf-8")
    match = re.search(r"PLANNING_STATES[^=]*= new Set\(\[([^\]]*)\]\)", logic)
    assert match is not None
    assert set(re.findall(r"'(\w+)'", match[1])) == {
        s.value for s in heal_engine._CLOSABLE
    }
