"""Package L1 (security review before 1.53.0): honest option text, two small
hardenings.

* The option text of ``self_healing_enabled`` says what 1.53.0 ships: it
  observes only and never changes a router, it adds a read-only tab and
  read-only entities, and presses of the existing buttons and switches go to
  the audit. It no longer promises a tab "in a later release" or "no entity".
  The three files keep identical key trees and have no duplicate keys.
* ``heal_preflight._backup_facts``: a ``records()`` answer that is no list
  (or tuple) is "unknown", never a ``TypeError``.
* ``heal_store``: a store file over ``STORE_READ_MAX_BYTES`` is not parsed;
  the module starts empty with the same backup and fleet pause as a corrupt
  file.

No router, no network.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from core_testkit import FakeDisks
from test_heal_model_v1530 import full_action
from test_heal_preflight_v1530 import BKP, R1, T0, _mini_store
from test_heal_store_v1530 import (  # noqa: F401
    KEY,
    Clock,
    _assert_started_empty_and_paused,
    clock,
    disks,
    on_disk,
    open_store,
)

from custom_components.openwrt_router import heal_preflight as hp
from custom_components.openwrt_router import heal_store as hs
from custom_components.openwrt_router.const import OPTION_SELF_HEALING_ENABLED

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "openwrt_router"
_PLATFORMS = {
    "sensor",
    "binary_sensor",
    "button",
    "switch",
    "device_tracker",
}
FILES = ("strings.json", "translations/en.json", "translations/de.json")


# --- item 1: option text --------------------------------------------------------------


def _load(name: str) -> dict[str, Any]:
    def no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        keys = [k for k, _ in pairs]
        assert len(keys) == len(set(keys)), (name, keys)
        return dict(pairs)

    return json.loads(
        (COMPONENT / name).read_text(encoding="utf-8"),
        object_pairs_hook=no_duplicates,
    )


def _tree(node: Any) -> Any:
    if isinstance(node, dict):
        return {k: _tree(v) for k, v in node.items()}
    return None


def _texts() -> tuple[str, str, str]:
    out = []
    for name in FILES:
        step = _load(name)["options"]["step"]["init"]
        out.append(step["data_description"][OPTION_SELF_HEALING_ENABLED])
    return out[0], out[1], out[2]


def _all_strings(node: Any) -> list[str]:
    if isinstance(node, dict):
        return [s for v in node.values() for s in _all_strings(v)]
    return [node] if isinstance(node, str) else []


def test_the_three_files_have_identical_key_trees_and_no_duplicates() -> None:
    trees = [_tree(_load(name)) for name in FILES]
    assert trees[0] == trees[1] == trees[2]


def test_the_option_text_says_what_1_53_0_ships() -> None:
    en, en2, de = _texts()
    assert en == en2
    for needed in (
        "Observes only",
        "never changes a router",
        "read-only Self-Healing tab",
        "read-only entities",
        "one mode sensor per router",
        "audit log",
        "buttons and switches",
        "never starts one",
    ):
        assert needed in en, needed
    for needed in (
        "Nur beobachten",
        "ändert nie etwas an einem Router",
        "nur lesender Tab",
        "nur lesende Entitäten",
        "je Router ein Modus-Sensor",
        "Audit-Log",
        "Knöpfe und Schalter",
        "startet aber keine",
    ):
        assert needed in de, needed


@pytest.mark.parametrize(
    "stale",
    [
        "later release",
        "follows in a",
        "no entity",
        "no Home Assistant service and no entity",
        "späteren Version",
        "folgt in einer",
        "keine Entität",
        "kein Home-Assistant-Dienst und keine Entität",
    ],
)
def test_no_self_healing_string_keeps_a_stale_promise(stale: str) -> None:
    """Every text of the three files that names Self-Healing (or one of its
    entities) is free of the claims 1.53.0 made untrue."""
    for name in FILES:
        data = _load(name)
        texts = [
            t for t in _all_strings(data) if "self-healing" in t.lower() or "heal" in t
        ]
        texts.append(
            data["options"]["step"]["init"]["data_description"][
                OPTION_SELF_HEALING_ENABLED
            ]
        )
        for text in texts:
            assert stale.lower() not in text.lower(), (name, stale, text)


def test_the_options_flow_has_no_text_of_its_own_for_self_healing() -> None:
    """The flow only reads the option; every user-facing text sits in the
    three files checked above."""
    source = (COMPONENT / "config_flow.py").read_text(encoding="utf-8")
    for stale in ("later release", "no entity", "keine Entität", "späteren Version"):
        assert stale not in source, stale


# --- item 5: backup facts with a records() answer that is no list ---------------------


@pytest.mark.parametrize(
    "answer", [7, "bkp", {"backup_id": BKP}, object(), iter(()), 1.5]
)
def test_backup_facts_with_a_non_list_answer_are_unknown(answer: Any) -> None:
    versions = SimpleNamespace(loaded=True, records=lambda rid: answer)
    f = hp.facts_from_sources(
        hp.FactSources(store=_mini_store(), versions=versions), R1, wall_now=T0
    )
    assert f.backups.value is None
    assert f.backups.reason == "versions_unreadable"


def test_backup_facts_still_read_a_tuple() -> None:
    record = SimpleNamespace(
        backup_id=BKP,
        created_at=T0 - 60,
        status=SimpleNamespace(value="ok"),
        validation=SimpleNamespace(status="ok"),
        sha256="a" * 64,
    )
    versions = SimpleNamespace(loaded=True, records=lambda rid: (record,))
    f = hp.facts_from_sources(
        hp.FactSources(store=_mini_store(), versions=versions), R1, wall_now=T0
    )
    assert f.backups.value == ((BKP, int(T0 - 60), "ok", "ok", True),)


def _imports_of(path: Path) -> set[str]:
    """Sibling modules ``path`` imports, also inside functions (lazy)."""
    out: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.level == 1:
            if node.module:
                out.add(node.module.split(".")[0])
            else:
                out.update(alias.name for alias in node.names)
    return out


def _runtime_modules() -> set[str]:
    """Every module reachable from the entry points and platforms."""
    roots = [
        "__init__",
        "config_flow",
        "diagnostics",
        *(p.stem for p in COMPONENT.glob("*.py") if p.stem in _PLATFORMS),
    ]
    seen: set[str] = set()
    todo = list(roots)
    while todo:
        name = todo.pop()
        path = COMPONENT / f"{name}.py"
        if name in seen or not path.is_file():
            continue
        seen.add(name)
        todo.extend(_imports_of(path))
    return seen


def test_heal_preflight_is_loaded_at_runtime_since_c2c() -> None:
    """Package C2-C wires the read-only facts source: the engine loads the
    preflight module (1.53.0 did not load it)."""
    seen = _runtime_modules()
    assert "heal_engine" in seen  # the walk does reach Self-Healing
    assert "heal_preflight" in seen


@pytest.mark.parametrize("module", ["heal_playbooks", "heal_config_link"])
def test_facts_source_modules_are_loaded_at_runtime_since_c2c(module: str) -> None:
    """Package C2-C: the facts source reads the playbooks and the
    configuration link (memory only)."""
    seen = _runtime_modules()
    assert "heal_escalation" in seen
    assert module in seen


@pytest.mark.parametrize("module", ["heal_verify"])
def test_unwired_heal_modules_are_not_loaded_at_runtime(module: str) -> None:
    """Review of PR #91 (P3-6): the pure modules that nothing calls yet are
    not loaded; heal_escalation is loaded."""
    seen = _runtime_modules()
    assert "heal_escalation" in seen
    assert module not in seen


# --- item 6: size check before the store file is parsed -------------------------------


def test_the_read_limit_leaves_room_above_the_write_limit() -> None:
    assert hs.STORE_READ_MAX_BYTES >= 8 * hs.STORE_MAX_BYTES


async def test_a_file_over_the_read_limit_starts_empty_like_a_corrupt_one(
    disks: FakeDisks,  # noqa: F811
    clock: Clock,  # noqa: F811
) -> None:
    disks[KEY].data = {
        "version": 1,
        "minor_version": 2,
        "key": KEY,
        "data": {"write_seq": 3, "actions": [full_action().to_dict()]},
    }
    loads: list[int] = []
    create_fake = disks.create

    def create(*args: Any, **kwargs: Any) -> Any:
        store = create_fake(*args, **kwargs)
        original = store.async_load

        async def counted() -> Any:
            loads.append(1)
            return await original()

        store.async_load = counted
        return store

    with (
        patch.object(hs, "_file_size", lambda path: hs.STORE_READ_MAX_BYTES + 1),
        patch.object(hs.core_store, "create_store", create),
    ):
        store, result = await open_store(clock)
    assert loads == []  # the file was never parsed
    assert result.failed and not result.fresh and store.actions == {}
    assert disks[KEY].backups == 1
    assert store.counters["load_failed"] == 1
    assert store.counters["load_too_big"] == 1
    _assert_started_empty_and_paused(store, result, hs.REASON_STORE_LOST)
    # the empty store with the pause replaces the big file at once
    assert on_disk(disks)["actions"] == []
    assert on_disk(disks)["loop"]["fleet"]["reason"] == hs.REASON_STORE_LOST


@pytest.mark.parametrize("size", [None, 0, "limit"])
async def test_a_file_up_to_the_limit_or_of_unknown_size_loads(
    disks: FakeDisks,  # noqa: F811
    clock: Clock,  # noqa: F811
    size: Any,
) -> None:
    if size == "limit":
        size = hs.STORE_READ_MAX_BYTES
    full = full_action()
    disks[KEY].data = {
        "version": 1,
        "minor_version": 2,
        "key": KEY,
        "data": {"write_seq": 3, "actions": [full.to_dict()]},
    }
    with patch.object(hs, "_file_size", lambda path: size):
        store, result = await open_store(clock)
    assert not result.failed and store.get(full.action_id) is not None
    assert store.counters["load_too_big"] == 0


async def test_a_size_check_that_raises_loads_the_file(
    disks: FakeDisks,  # noqa: F811
    clock: Clock,  # noqa: F811
) -> None:
    full = full_action()
    disks[KEY].data = {
        "version": 1,
        "minor_version": 2,
        "key": KEY,
        "data": {"write_seq": 3, "actions": [full.to_dict()]},
    }
    with patch.object(hs, "_file_size", side_effect=RuntimeError("stat")):
        store, result = await open_store(clock)
    assert not result.failed and store.get(full.action_id) is not None


def test_file_size_reads_the_real_file(tmp_path: Path) -> None:
    path = tmp_path / "store"
    path.write_bytes(b"x" * 1234)
    assert hs._file_size(str(path)) == 1234
    assert hs._file_size(str(tmp_path / "missing")) is None
    assert hs._file_size(None) is None
    assert hs._file_size("") is None
