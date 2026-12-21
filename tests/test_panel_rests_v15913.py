"""Review rests of PR #158 in the rebuilt bundle (1.59.13).

The logic is proven by the Node tests (``utils/revealInRow.test.mjs``,
``enterprise/wifi/wifiLogic.test.mjs``, ``channelPlanLogic.test.mjs``); this
file only proves that the shipped bundle was rebuilt from that source. Every
bundle check is red against the 1.59.12 bundle (B checks the source only).
"""

from __future__ import annotations

import re
from pathlib import Path

FRONTEND = Path(__file__).parent.parent / "custom_components" / "openwrt_router" / "frontend"
BUNDLE = FRONTEND / "dist" / "topology-bundle.js"
REVEAL = FRONTEND / "topology" / "src" / "utils" / "revealInRow.ts"


def _bundle() -> str:
    return BUNDLE.read_text(encoding="utf-8")


def test_a_stored_glide_ends_on_wheel_pan_and_scrollend() -> None:
    assert '["wheel","pointercancel","scrollend"]' in _bundle()
    src = REVEAL.read_text(encoding="utf-8")
    assert "performance.now()" in src
    assert "Date.now()" not in src


def test_b_a_few_pixels_of_width_are_no_resize() -> None:
    src = REVEAL.read_text(encoding="utf-8")
    assert re.search(r"export const ROW_WIDTH_STEP_PX = 20;", src)
    assert "Math.abs(next - width) < ROW_WIDTH_STEP_PX" in src


def test_d_the_wifi_status_badge_says_aus_like_the_other_modules() -> None:
    bundle = _bundle()
    assert not re.search(r"""label:"aus",tone:"muted",reasons""", bundle)
    assert len(re.findall(r"""label:"Aus",tone:"muted",reasons""", bundle)) >= 2


def test_channel_plan_pairs_say_what_the_suggestion_does() -> None:
    bundle = _bundle()
    assert "im Vorschlag gelöst" in bundle
    assert "Entfällt im Vorschlag" in bundle
    assert "band_at_minimum" in bundle
