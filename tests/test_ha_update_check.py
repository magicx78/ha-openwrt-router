"""The two helper scripts of the Home Assistant compatibility check."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
FILE = [{"yanked": False}]


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_beta_is_offered_only_while_newer_than_stable() -> None:
    pick = _load("ha_versions").pick
    releases = {"2026.12.0b7": FILE, "2026.12.3": FILE, "2026.9.4": FILE}
    assert [x["version"] for x in pick({"releases": releases})] == ["2026.12.3"]

    releases |= {"2027.1.0b2": FILE, "2027.1.0b10": FILE}
    assert pick({"releases": releases})[1] == {
        "channel": "beta",
        "version": "2027.1.0b10",
        "label": "2027.1 Beta",
    }


def test_withdrawn_and_empty_releases_are_skipped() -> None:
    releases = {"2026.12.3": FILE, "2026.12.4": [{"yanked": True}], "2026.12.5": []}
    found = _load("ha_versions").pick({"releases": releases})
    assert [x["version"] for x in found] == ["2026.12.3"]


def test_missing_name_is_reported_and_submodules_are_not() -> None:
    check = _load("check_ha_api").check
    missing, _ = check(
        {
            ("homeassistant.core", "HomeAssistant"): "a.py:1",
            ("homeassistant.helpers", "entity"): "a.py:2",
            ("homeassistant.core", "GibtEsNicht"): "b.py:3",
            ("homeassistant.gibt_es_nicht", "X"): "b.py:4",
        }
    )
    assert len(missing) == 2
    assert all("b.py" in entry for entry in missing)


def test_all_names_of_the_integration_exist() -> None:
    module = _load("check_ha_api")
    imports = module.ha_imports(module.SOURCE)
    assert len(imports) > 50
    assert module.check(imports)[0] == []
