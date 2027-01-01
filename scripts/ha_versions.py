#!/usr/bin/env python3
"""Print the newest stable and, if one is out, the newest beta of Home Assistant.

One JSON list for the matrix of .github/workflows/ha-compat.yaml and for the
release check (scripts/release_gate.py).  PyPI is the source because pip can
only install what is published there.  A beta counts only while it is newer
than the stable release.

    python scripts/ha_versions.py                        # the JSON list
    python scripts/ha_versions.py --installed-is-stable  # exit 1 unless the
        installed Home Assistant is the newest stable release (pip resolves an
        older one without a word when the Python is too old)

A failed lookup ends with exit 2 and no list: "could not ask" is never "there
is no beta".
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import Any
from urllib.request import urlopen

from packaging.version import InvalidVersion, Version

URL = "https://pypi.org/pypi/homeassistant/json"


def pick(data: dict[str, Any]) -> list[dict[str, str]]:
    """Return [{"channel": "stable", ...}, {"channel": "beta", ...}?]."""
    versions: list[Version] = []
    for raw, files in data["releases"].items():
        # No files or only withdrawn ones: pip would not install it.
        if not any(not item.get("yanked") for item in files):
            continue
        try:
            versions.append(Version(raw))
        except InvalidVersion:
            continue
    finals = [v for v in versions if not v.is_prerelease]
    if not finals:
        raise LookupError("PyPI nennt keine stabile Version von Home Assistant")
    stable = max(finals)
    found = [{"channel": "stable", "version": str(stable), "label": str(stable)}]
    if betas := [v for v in versions if v.is_prerelease and v > stable]:
        beta = max(betas)
        # One label per series: b0, b1, b2 ... share one issue.
        found.append(
            {
                "channel": "beta",
                "version": str(beta),
                "label": f"{beta.major}.{beta.minor} Beta",
            }
        )
    return found


def installed_is_stable(found: list[dict[str, str]], installed: str) -> str | None:
    """Return why ``installed`` is not the newest stable release, None when it is."""
    stable = next(x["version"] for x in found if x["channel"] == "stable")
    if Version(installed) == Version(stable):
        return None
    return (
        f"Installiert ist Home Assistant {installed}, die neueste stabile "
        f"Version ist {stable}."
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--installed-is-stable", action="store_true")
    args = parser.parse_args(argv)
    try:
        with urlopen(URL, timeout=30) as response:
            found = pick(json.load(response))
    except (OSError, ValueError, KeyError, LookupError) as err:
        print(f"Versionen nicht ermittelt: {err}", file=sys.stderr)
        return 2
    if not args.installed_is_stable:
        json.dump(found, sys.stdout)
        return 0
    from importlib.metadata import version

    installed = version("homeassistant")
    if problem := installed_is_stable(found, installed):
        print(f"::error::{problem}")
        return 1
    print(f"Home Assistant {installed} ist die neueste stabile Version.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
