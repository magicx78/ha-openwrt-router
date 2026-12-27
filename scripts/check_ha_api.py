#!/usr/bin/env python3
"""Check every Home Assistant name this integration imports.

Runs against the installed Home Assistant (.github/workflows/ha-compat.yaml
installs the newest stable and beta release).  The list comes from the source
code, also from imports inside functions, so it never has to be maintained.

    python scripts/check_ha_api.py            # exit 1 when a name is missing
    python scripts/check_ha_api.py --log F    # also read the warnings of a test run

Deprecations are listed but do not fail: they still work in this release and
name the release that removes them.
"""

from __future__ import annotations

import argparse
import ast
import importlib
import logging
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "custom_components" / "openwrt_router"
DEPRECATED = re.compile(
    r"deprecated|(?:removed|stop working) in (?:HA Core|Home Assistant)", re.IGNORECASE
)


def ha_imports(source: Path) -> dict[tuple[str, str | None], str]:
    """Return {(module, name or None): "file:line"} for all homeassistant imports."""
    found: dict[tuple[str, str | None], str] = {}
    for path in sorted(source.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            pairs: list[tuple[str, str | None]] = []
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                pairs = [(node.module, alias.name) for alias in node.names]
            elif isinstance(node, ast.Import):
                pairs = [(alias.name, None) for alias in node.names]
            for module, name in pairs:
                if module.split(".")[0] == "homeassistant":
                    where = f"{path.relative_to(source)}:{node.lineno}"
                    found.setdefault((module, name), where)
    return found


class _Collector(logging.Handler):
    """Keep deprecation messages logged while names are looked up."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.messages: set[str] = set()

    def emit(self, record: logging.LogRecord) -> None:
        text = record.getMessage()
        if DEPRECATED.search(text):
            self.messages.add(text)


def check(imports: dict[tuple[str, str | None], str]) -> tuple[list[str], list[str]]:
    """Return (missing names, deprecation messages)."""
    missing: list[str] = []
    collector = _Collector()
    logging.getLogger().addHandler(collector)
    try:
        for (module, name), where in imports.items():
            label = f"{module}.{name}" if name else module
            try:
                loaded = importlib.import_module(module)
                if name and not hasattr(loaded, name):
                    importlib.import_module(f"{module}.{name}")
            except ImportError as err:
                missing.append(f"{label} ({where}): {err}")
    finally:
        logging.getLogger().removeHandler(collector)
    return missing, sorted(collector.messages)


def main() -> int:
    """Print the result; the exit code says whether a name is missing."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--log", type=Path, help="log file of a test run")
    args = parser.parse_args()

    imports = ha_imports(SOURCE)
    missing, deprecated = check(imports)
    if args.log and args.log.exists():
        lines = args.log.read_text(encoding="utf-8", errors="replace").splitlines()
        deprecated = sorted(
            {*deprecated, *(ln for ln in lines if DEPRECATED.search(ln))}
        )

    from homeassistant.const import __version__

    print(f"Home Assistant {__version__}: {len(imports)} importierte Namen geprüft")
    print(f"Fehlend: {len(missing)}")
    for entry in missing:
        print(f"  FEHLT {entry}")
    print(
        f"Veraltet (läuft noch, vor der genannten Version beheben): {len(deprecated)}"
    )
    for entry in deprecated:
        print(f"  VERALTET {entry}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
