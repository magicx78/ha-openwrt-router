"""The shared test environment must test the code of *this* checkout.

scripts/test-env.sh keeps one venv for all worktrees.  These tests fail if
the integration were imported from anywhere else (another worktree, the
main checkout or an installed copy in site-packages).
"""

from __future__ import annotations

import sys
from pathlib import Path

import custom_components.openwrt_router as integration

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_integration_is_loaded_from_this_checkout() -> None:
    loaded = Path(integration.__file__).resolve()
    assert loaded.is_relative_to(REPO_ROOT / "custom_components" / "openwrt_router"), (
        f"integration loaded from {loaded}, expected below {REPO_ROOT}"
    )


def test_venv_has_no_copy_of_the_integration() -> None:
    # sys.prefix is the (shared) venv; it must not carry custom_components.
    prefix = Path(sys.prefix).resolve()
    assert not REPO_ROOT.is_relative_to(prefix)
    package = sys.modules["custom_components"]
    for location in package.__path__:
        assert not Path(location).resolve().is_relative_to(prefix), location
