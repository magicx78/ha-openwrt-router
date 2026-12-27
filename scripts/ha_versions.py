#!/usr/bin/env python3
"""Print the newest stable and, if one is out, the newest beta of Home Assistant.

One JSON list for the matrix of .github/workflows/ha-compat.yaml.  PyPI is the
source because pip can only install what is published there.  A beta counts only
while it is newer than the stable release.
"""

from __future__ import annotations

import json
import sys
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
    stable = max(v for v in versions if not v.is_prerelease)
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


if __name__ == "__main__":
    with urlopen(URL, timeout=30) as response:
        json.dump(pick(json.load(response)), sys.stdout)
