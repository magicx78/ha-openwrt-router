"""test_panel_mobile_tabbar_v1581.py — the phone tab bar stays on screen.

1.58.0 on a phone in Home Assistant: no bottom navigation. Since 2026.8 HA pads
the custom-panel container with ``--safe-area-inset-top``/``-bottom`` (status
bar, notch, home indicator). The panel root ``.topo-app`` was a full ``100dvh``
tall on top of that padding, so it ran past the screen by both insets. Up to
1.57.1 the last row there was (part of) the footer; since 1.57.2 the phone
layout reaches 480 px and the last row is the 48 px tab bar, which vanished.

CI runs no ``npm test``, so these checks read the committed bundle (what
ships) and the source stylesheet:

  * every min-/max-height of ``.topo-app`` subtracts both safe-area insets
  * the phone block that turns the sidebar into the bottom tab bar keeps it
    48 px tall and never hides it, the bar or its items
  * the overview box (minimap) is hidden in the phone layout, with a selector
    that beats the later base ``.minimap`` rule
  * all phone blocks share one breakpoint
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "custom_components" / "openwrt_router" / "frontend"
BUNDLE = FRONTEND / "dist" / "topology-bundle.js"
CSS = FRONTEND / "topology" / "src" / "topology.css"

PHONE_MAX_PX = 480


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


def _max_width_blocks(text: str) -> list[tuple[int, str]]:
    return [
        (int(m.group(1)), _block_after(text, m.end()))
        for m in re.finditer(r"@media \(max-width:(\d+)px\)", text)
    ]


def _base_topo_app_rule(text: str) -> str:
    """The ``.topo-app{…}`` rule that sets the layout height."""
    for m in re.finditer(r"(?:^|[}\s])\.topo-app\{", text):
        body = _block_after(text, m.end() - 1)
        if "min-height" in body:
            return body
    raise AssertionError(".topo-app rule with min-height not found")


@pytest.mark.parametrize("source", ["bundle", "topology.css"])
def test_topo_app_height_subtracts_both_safe_area_insets(source: str) -> None:
    rule = _base_topo_app_rule(_sources()[source])
    heights = re.findall(r"(?:min|max)-height:([^;}]+)", rule)
    assert len(heights) >= 2, rule
    for value in heights:
        assert "100vh" in value or "100dvh" in value, value
        assert "-var(--safe-area-inset-top" in value.replace(" ", ""), value
        assert "-var(--safe-area-inset-bottom" in value.replace(" ", ""), value


@pytest.mark.parametrize("source", ["bundle", "topology.css"])
def test_phone_tab_bar_block_keeps_the_bar(source: str) -> None:
    text = _sources()[source]
    tab_blocks = [
        (px, body)
        for px, body in _max_width_blocks(text)
        if ".topo-app{flex-direction:column-reverse}" in body
    ]
    assert len(tab_blocks) == 1, tab_blocks
    px, body = tab_blocks[0]
    assert px == PHONE_MAX_PX
    bar = re.search(r"\.topo-sidebar,\.topo-sidebar\.open\{([^}]*)\}", body)
    assert bar, body
    assert "height:var(--statusbar-h)" in bar.group(1)
    assert "width:100%" in bar.group(1)


@pytest.mark.parametrize("source", ["bundle", "topology.css"])
def test_no_phone_block_hides_the_tab_bar(source: str) -> None:
    hidden = re.compile(
        r"(?:^|[},])\.topo-sidebar(?:\.open)?(?: \.sidebar-nav| \.sidebar-item)?"
        r"(?:,[^{]*)?\{[^}]*(?:display:none|visibility:hidden|height:0)"
    )
    for px, body in _max_width_blocks(_sources()[source]):
        if px > 640:
            continue
        assert not hidden.search(body), (px, body)


@pytest.mark.parametrize("source", ["bundle", "topology.css"])
def test_minimap_hidden_in_phone_layout(source: str) -> None:
    text = _sources()[source]
    phone = [b for px, b in _max_width_blocks(text) if px == PHONE_MAX_PX]
    assert any(".topo-app .minimap{display:none}" in b for b in phone)
    # The base rule still shows it outside the phone layout (desktop unchanged).
    assert re.search(r"(?:^|[}\s])\.minimap\{[^}]*display:flex", text)


@pytest.mark.parametrize("source", ["bundle", "topology.css"])
def test_phone_blocks_share_one_breakpoint(source: str) -> None:
    text = _sources()[source]
    markers = (
        ".topo-app{flex-direction:column-reverse}",
        ".detail-panel:not(.open){transform:translateY(calc(100% + var(--statusbar-h)))",
        ".topo-sidebar .sidebar-nav{scrollbar-width:none",
    )
    for marker in markers:
        widths = {px for px, body in _max_width_blocks(text) if marker in body}
        assert widths == {PHONE_MAX_PX}, (marker, widths)
