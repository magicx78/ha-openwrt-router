"""test_panel_mobile_tabbar_v15911.py — the phone tab rows scroll visibly.

1.59.10 on a 375 px phone: the bottom tab bar is 440 px wide (ten tabs, each
at least 44 px since 1.59.2 — a deliberate touch target), so "Enterprise" sat
half and "Einst." fully off screen. The bar was meant to scroll, but nothing
brought the active tab into view. The Enterprise sub-tabs scrolled the same
way with a hidden scrollbar and no hint that "Self-Healing" followed.

No browser runs in CI (its frontend job runs ``npm test``, where
revealInRow.test.mjs checks the scroll offsets and the width observer), so
these checks read the committed bundle (what ships) and the sources. They
prove the layout rules and the wiring, not a measured width:

  * the tabs keep their 44 px minimum and the bar still scrolls sideways
  * the bar carries the pure-CSS scroll shadows in a phone block only; the
    Enterprise sub-tabs carry them in their base rule, because that row also
    overflows between 481 and about 760 px (the shadows only show while a
    row overflows, so a row that fits looks as before)
  * Sidebar and EnterpriseView call ``revealInRow`` for the active tab and
    watch the row's width (``observeRowWidth``, disconnected on cleanup);
    revealInRow scrolls only the row, smoothly only without
    ``prefers-reduced-motion`` (the offset rule itself: revealInRow.test.mjs)

Not proven here: the real rendered widths, fonts, touch input, a real phone.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "custom_components" / "openwrt_router" / "frontend"
BUNDLE = FRONTEND / "dist" / "topology-bundle.js"
SRC = FRONTEND / "topology" / "src"
CSS = SRC / "topology.css"
SIDEBAR = SRC / "components" / "Sidebar.tsx"
ENTERPRISE_VIEW = SRC / "components" / "EnterpriseView.tsx"
REVEAL = SRC / "utils" / "revealInRow.ts"

PHONE_MAX_PX = 480
TOUCH_TARGET_PX = 44


def _normalize(css: str) -> str:
    """Strip comments and the whitespace a minifier would drop."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    css = re.sub(r"\s+", " ", css)
    css = re.sub(r"\s*([{};:,>])\s*", r"\1", css)
    return css.replace(";}", "}")


def _sources() -> dict[str, str]:
    return {
        "bundle": _normalize(BUNDLE.read_text(encoding="utf-8")),
        "topology.css": _normalize(CSS.read_text(encoding="utf-8")),
    }


def _block_after(text: str, start: int) -> str:
    """Body of the ``{…}`` block whose opening brace is at/after ``start``."""
    open_at = text.index("{", start)
    depth = 0
    for i in range(open_at, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[open_at + 1 : i]
    raise AssertionError("unbalanced braces")


def _phone_blocks(text: str) -> list[str]:
    """Bodies of every ``@media (max-width: N px)`` block with N <= 480."""
    return [
        _block_after(text, m.end())
        for m in re.finditer(r"@media \(max-width:(\d+)px\)", text)
        if int(m.group(1)) <= PHONE_MAX_PX
    ]


def _tab_bar_block(text: str) -> str:
    blocks = [b for b in _phone_blocks(text) if ".topo-app{flex-direction:column-reverse}" in b]
    assert len(blocks) == 1, blocks
    return blocks[0]


def _rule(body: str, selector: str) -> str | None:
    m = re.search(r"(?:^|[}])" + re.escape(selector) + r"\{([^}]*)\}", body)
    return m.group(1) if m else None


def _px(decls: str, prop: str) -> int | None:
    m = re.search(r"(?:^|;)" + re.escape(prop) + r":(\d+)(?:px)?(?:;|$)", decls)
    return int(m.group(1)) if m else None


@pytest.mark.parametrize("source", ["bundle", "topology.css"])
def test_tabs_keep_the_44_px_target_and_the_bar_scrolls(source: str) -> None:
    body = _tab_bar_block(_sources()[source])
    nav = _rule(body, ".topo-sidebar .sidebar-nav")
    item = _rule(body, ".topo-sidebar .sidebar-item")
    assert nav is not None and item is not None, body
    assert "overflow-x:auto" in nav, nav
    assert "flex:1 1 0" in item, item
    assert _px(item, "min-width") == TOUCH_TARGET_PX, item


def _without_phone_blocks(text: str) -> str:
    outside = text
    for body in _phone_blocks(text):
        outside = outside.replace(body, "")
    return outside


def _assert_scroll_shadows(decls: str) -> None:
    # covers move with the content (local), shadows stay at the edge (scroll)
    assert decls.count("no-repeat local") == 2, decls
    assert decls.count("no-repeat scroll") == 2, decls
    assert "#" not in decls, decls  # brand tokens only, no new colours


@pytest.mark.parametrize("source", ["bundle", "topology.css"])
def test_the_bar_shows_that_it_scrolls_on_phones(source: str) -> None:
    body = _tab_bar_block(_sources()[source])
    rules = [
        m.group(1)
        for b in _phone_blocks(_sources()[source])
        for m in re.finditer(r"(?:^|[}])\.topo-sidebar \.sidebar-nav\{([^}]*)\}", b)
        if "no-repeat local" in m.group(1)
    ]
    assert len(rules) == 1, (rules, body)
    _assert_scroll_shadows(rules[0])


@pytest.mark.parametrize("source", ["bundle", "topology.css"])
def test_enterprise_tabs_show_that_they_scroll_at_every_width(source: str) -> None:
    outside = _without_phone_blocks(_sources()[source])
    rules = [m.group(1) for m in re.finditer(r"(?:^|[}])\.ent-tabs\{([^}]*)\}", outside)]
    shadowed = [r for r in rules if "no-repeat local" in r]
    assert len(shadowed) == 1, rules
    _assert_scroll_shadows(shadowed[0])
    assert "overflow-x:auto" in shadowed[0], shadowed[0]


def test_sidebar_shadows_only_on_phones() -> None:
    """Outside the phone blocks (<= 480 px) only the Enterprise row has them."""
    outside = _without_phone_blocks(_sources()["topology.css"])
    assert outside.count("no-repeat local") == 2, outside.count("no-repeat local")
    ent = re.search(r"(?:^|[}])\.ent-tabs\{([^}]*no-repeat local[^}]*)\}", outside)
    assert ent and ent.group(1).count("no-repeat local") == 2


def test_both_rows_reveal_the_active_tab() -> None:
    for path in (SIDEBAR, ENTERPRISE_VIEW):
        src = path.read_text(encoding="utf-8")
        assert "from '../utils/revealInRow'" in src, path.name
        assert re.search(r"revealInRow\(\w+(?:\.current)?, [^;]+, revealed\.current\)", src), path.name
    reveal = REVEAL.read_text(encoding="utf-8")
    assert "row.scrollTo(" in reveal
    assert "scrollIntoView" not in reveal  # would also scroll the page around the panel
    assert "prefers-reduced-motion: reduce" in reveal
    assert "const glide = smooth && !prefersReducedMotion();" in reveal
    assert "behavior: glide ? 'smooth' : 'auto'" in reveal


def test_both_rows_follow_a_width_change_and_clean_up() -> None:
    """Rotation / resize: the effect observes the row and returns the
    disconnecting cleanup (the project had heap regressions); the reveal
    after a width change is never animated."""
    for path in (SIDEBAR, ENTERPRISE_VIEW):
        src = path.read_text(encoding="utf-8")
        assert re.search(
            r"useEffect\(\(\) => observeRowWidth\(\s*\w+\.current,\s*\(\) => revealInRow\([^;]*, false\)",
            src,
        ), path.name
    reveal = REVEAL.read_text(encoding="utf-8")
    assert "ro.disconnect()" in reveal
    assert "return () => {}" in reveal  # no ResizeObserver: quietly nothing


def test_bundle_has_the_reveal() -> None:
    bundle = BUNDLE.read_text(encoding="utf-8")
    # the matchMedia call of revealInRow; the bare query is in the CSS of
    # every bundle since long before 1.59.11
    assert re.search(r"\"\(prefers-reduced-motion: reduce\)\"\)\.matches", bundle), "no reduced-motion check"
    assert re.search(r"\.scrollTo\(\{left:\w+,behavior:", bundle), "bundle not rebuilt"
    # the width observer reads the new width from the ResizeObserver entry;
    # no bundle before 1.59.11 does (v1.59.10: 0 hits). ".disconnect()" was
    # checked here until 1.59.13, but older bundles have one as well; the
    # cleanup itself is proven by the Node test of observeRowWidth
    # (utils/revealInRow.test.mjs, "disconnects on cleanup").
    assert ".contentRect.width" in bundle, "no width observer in the bundle"
