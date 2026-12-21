"""Every module that runs the simulated switch gets conftest's GC guard.

The simulated switch (``tests/snmp_switch_kit.py``) answers on the same event
loop as the client, and the switch tests use short real UDP timeouts (0.2 to
0.5 s). A full (generation 2) collection over the heap of a whole test session
stops that loop for 0.4 to 1 s on a busy machine, so the request in flight
times out although the switch would have answered at once.
``_no_full_gc_during_real_time_tests`` collects and freezes the heap before
such a module.

Until 1.59.13 the guard recognised the kits only as ``tests.snmp_switch_kit``
and ``tests.switch_hass_kit``. The three modules of the Home Assistant switch
harness import it as ``switch_hass_kit`` (pytest puts ``tests/`` on the path),
so they ran without the guard and failed now and then under load. This file
pins that every module that starts the simulated switch, whatever the import
spelling, is recognised.
"""

from __future__ import annotations

import ast
import importlib
import types
from pathlib import Path

import conftest
import pytest

TESTS = Path(__file__).parent
# Names whose use starts the simulated switch (a real UDP agent on 127.0.0.1).
STARTERS = {"SimulatedSwitch", "running_switch", "switch_hass"}
KITS = {"snmp_switch_kit", "switch_hass_kit"}


def _imports_a_kit(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            parts = node.module.split(".")
            if parts[-1] in KITS or any(a.name in KITS for a in node.names):
                return True
        elif isinstance(node, ast.Import):
            if any(a.name.split(".")[-1] in KITS for a in node.names):
                return True
    return False


def _uses_a_starter(tree: ast.AST) -> bool:
    return any(
        (isinstance(node, ast.Name) and node.id in STARTERS)
        or (isinstance(node, ast.Attribute) and node.attr in STARTERS)
        for node in ast.walk(tree)
    )


def _modules_that_start_the_switch() -> list[str]:
    found = []
    for path in sorted(TESTS.glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if _imports_a_kit(tree) and _uses_a_starter(tree):
            found.append(path.stem)
    return found


def test_the_scan_finds_the_known_users() -> None:
    found = set(_modules_that_start_the_switch())
    # both import spellings are among them
    assert {"test_switch_entities", "test_switch_alerts"} <= found
    assert {"test_snmp_api", "test_switch_coordinator"} <= found
    assert "test_unique_ids_snapshot_switch_v1540" in found


@pytest.mark.parametrize("name", _modules_that_start_the_switch())
def test_module_that_starts_the_switch_is_guarded(name: str) -> None:
    # The name pytest itself gives the module (rootdir ``tests/`` on the
    # path, no package): importing it again returns the collected module.
    module = importlib.import_module(name)
    assert conftest.uses_real_time_kit(module), name


def _module_holding(defined_in: str) -> types.ModuleType:
    def helper() -> None:
        pass

    helper.__module__ = defined_in
    module = types.ModuleType("test_user")
    module.helper = helper
    return module


@pytest.mark.parametrize(
    "defined_in",
    [
        "tests.snmp_switch_kit",
        "tests.switch_hass_kit",
        "switch_hass_kit",  # how test_switch_entities and friends import it
        "snmp_switch_kit",
    ],
)
def test_every_import_spelling_counts(defined_in: str) -> None:
    assert conftest.uses_real_time_kit(_module_holding(defined_in))


@pytest.mark.parametrize(
    "defined_in", ["tests.mesh_switch_kit", "full_router_kit", "my_switch_hass_kit"]
)
def test_other_modules_do_not_count(defined_in: str) -> None:
    module = _module_holding(defined_in)
    module.number, module.builtin, module.path = 1, len, Path
    assert not conftest.uses_real_time_kit(module)
