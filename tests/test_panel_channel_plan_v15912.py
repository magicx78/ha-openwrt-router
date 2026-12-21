"""test_panel_channel_plan_v15912.py — the "Kanalplan" section ships.

1.59.12: WiFi Intelligence has a section "Kanalplan" that reads
``…/enterprise/wifi/channel_plan`` and also shows below the off notice
(the plan comes from the normal poll, RF may be off). No browser runs in
CI, so these checks read the committed bundle and the sources:

  * the bundle carries the section's texts and the route
  * the off state renders the plan below the off notice
  * the section uses existing classes only (wifi.css / config.css), no
    button, no new animation

Not proven here: the rendered layout in a real browser or on a phone
(render tests in ``channelPlanLogic.test.mjs`` / ``wifiRender.test.mjs``).
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "custom_components" / "openwrt_router" / "frontend"
BUNDLE = FRONTEND / "dist" / "topology-bundle.js"
WIFI = FRONTEND / "topology" / "src" / "enterprise" / "wifi"
CONFIG_CSS = FRONTEND / "topology" / "src" / "enterprise" / "config" / "config.css"


def test_bundle_has_the_section() -> None:
    js = BUNDLE.read_text(encoding="utf-8")
    for text in (
        "channel_plan",
        "Kanalplan",
        "ungeprüft, erlaubte Kanäle des Geräts unbekannt",
        "DFS – kein sicherer Kanal",
        "Nachbarnetze sind nicht berücksichtigt",
    ):
        assert text in js, text


def test_off_state_shows_the_plan() -> None:
    view = (WIFI / "WifiIntelligenceView.tsx").read_text(encoding="utf-8")
    assert (
        "if (off) return <><OffNotice /><PlanSection api={api} rev={rev} /></>;" in view
    )
    assert "case 'plan': return <PlanSection" in view


def test_only_existing_classes_and_no_button() -> None:
    src = (WIFI / "WifiChannelPlan.tsx").read_text(encoding="utf-8")
    css = (WIFI / "wifi.css").read_text(encoding="utf-8") + CONFIG_CSS.read_text(
        encoding="utf-8"
    )
    classes = set(re.findall(r'className[=:]\s*\{?\s*[\'"`]([^\'"`{}]+)[\'"`]', src))
    classes |= set(re.findall(r"'(wifi-[a-z_-]+)'", src))
    names = {c for chunk in classes for c in chunk.split() if c}
    assert names, "no class found"
    for name in names:
        assert f".{name}" in css, name
    assert "<button" not in src
    assert "@keyframes" not in src and "animation" not in src
