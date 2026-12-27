"""The rpcd plugin router_files/ha_openwrt_pause, as far as it runs here.

What it does on a router is tested on real OpenWrt in a virtual machine:
scripts/openwrt_vm_test.py.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from custom_components.openwrt_router import pause_model as pm

PLUGIN = (
    Path(__file__).resolve().parent.parent
    / "custom_components/openwrt_router/router_files/ha_openwrt_pause"
)


def test_shell_syntax() -> None:
    subprocess.run(["sh", "-n", str(PLUGIN)], check=True)


def test_limits_match_the_model() -> None:
    text = PLUGIN.read_text(encoding="utf-8")
    assert f"\nMAX_SECONDS={pm.PAUSE_SECONDS}\n" in text
    assert f"\nMAX_DEVICES={pm.MAX_PAUSED_MACS}\n" in text
    assert f"\nAPI={pm.PAUSE_API}\n" in text


def test_the_four_methods_and_nothing_persistent() -> None:
    text = PLUGIN.read_text(encoding="utf-8")
    line = next(x for x in text.splitlines() if x.strip().startswith("echo '{"))
    methods = json.loads(line.strip().removeprefix("echo '").removesuffix("'"))
    assert set(methods) == {"status", "pause", "resume", "clear"}
    code = [x for x in text.splitlines() if not x.lstrip().startswith("#")]
    assert not any("uci " in x or "/etc/" in x or "flush ruleset" in x for x in code)
