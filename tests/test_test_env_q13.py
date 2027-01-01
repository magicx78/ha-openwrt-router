"""Q13: scripts/test-env.sh still finds its requirements in tests.yaml.

The local test environment is built from the "pip install homeassistant ..."
line of the job "test".  Q13 added jobs and a shared action around that line,
so this plays the script through with an empty cache of its own
(HA_OPENWRT_TEST_CACHE) and a stand-in for ``uv``: nothing is downloaded and
the shared cache of the machine is not touched.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = Path(".github/workflows/tests.yaml")

pytestmark = pytest.mark.skipif(
    sys.platform != "linux"
    or any(
        shutil.which(tool) is None for tool in ("bash", "git", "flock", "sha256sum")
    ),
    reason="needs bash, git, flock and sha256sum",
)

# Stands in for uv: makes a "venv" whose python answers the two questions of
# the script, and writes down what it was asked to install.
FAKE_UV = """#!/usr/bin/env bash
set -euo pipefail
echo "$*" >> "$FAKE_UV_LOG"
if [ "$1" = venv ]; then
	dir=${!#}
	mkdir -p "$dir/bin"
	printf '#!/usr/bin/env bash\\ncase "$*" in *platform*) echo 3.99.0 ;; esac\\n' > "$dir/bin/python"
	chmod +x "$dir/bin/python"
elif [ "$1 $2" = "pip freeze" ]; then
	echo "homeassistant==2099.1.0"
fi
"""


class Checkout:
    """A throwaway repository with this checkout's script and workflow."""

    def __init__(self, tmp: Path) -> None:
        self.repo = tmp / "repo"
        self.cache = tmp / "cache"
        self.log = tmp / "uv.log"
        self.uv = tmp / "uv"
        (self.repo / "scripts").mkdir(parents=True)
        (self.repo / WORKFLOW.parent).mkdir(parents=True)
        shutil.copy(ROOT / "scripts" / "test-env.sh", self.repo / "scripts")
        shutil.copy(ROOT / WORKFLOW, self.repo / WORKFLOW)
        frontend = self.repo / "custom_components/openwrt_router/frontend/topology"
        frontend.mkdir(parents=True)
        for name in ("package.json", "package-lock.json"):  # "info" hashes them
            (frontend / name).write_text("{}\n")
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.uv.write_text(FAKE_UV)
        self.uv.chmod(0o755)
        self.log.write_text("")

    def run(
        self, command: str, python: str = "3.14"
    ) -> subprocess.CompletedProcess[str]:
        env = {
            "PATH": os.environ["PATH"],
            "HOME": str(self.cache.parent),
            "HA_OPENWRT_TEST_CACHE": str(self.cache),
            "HA_OPENWRT_TEST_PY": python,
            "UV": str(self.uv),
            "FAKE_UV_LOG": str(self.log),
        }
        return subprocess.run(
            ["bash", str(self.repo / "scripts" / "test-env.sh"), command],
            env=env, capture_output=True, text=True, check=False,
        )  # fmt: skip

    def installs(self) -> list[list[str]]:
        calls = [shlex.split(line) for line in self.log.read_text().splitlines()]
        return [call for call in calls if call[:2] == ["pip", "install"]]


def _ci_line() -> str:
    """The requirements of the job "test", read independently of the script."""
    import yaml

    jobs = yaml.safe_load((ROOT / WORKFLOW).read_text(encoding="utf-8"))["jobs"]
    run = next(
        s["run"] for s in jobs["test"]["steps"] if "pip install" in s.get("run", "")
    )
    [line] = [
        x.strip() for x in run.splitlines() if x.strip().startswith("pip install")
    ]
    return line.removeprefix("pip install ")


def test_an_empty_cache_is_built_from_the_line_of_the_test_job(tmp_path: Path) -> None:
    checkout = Checkout(tmp_path)
    info = checkout.run("info")
    assert info.returncode == 0, info.stderr
    assert "(noch nicht gebaut)" in info.stdout
    assert checkout.installs() == []

    built = checkout.run("python")
    assert built.returncode == 0, built.stderr
    python = Path(built.stdout.strip())
    assert python.is_file() and checkout.cache in python.parents
    [install] = checkout.installs()
    wanted = shlex.split(_ci_line())
    assert install[install.index(str(python)) + 1 :] == [*wanted, "pytest-xdist"]
    assert "homeassistant" in wanted and "pysnmp>=7.1.22,<8" in wanted
    ready = (python.parents[1] / ".ready").read_text()
    assert f"requirements={_ci_line()}" in ready
    assert "homeassistant==2099.1.0" in ready


def test_an_existing_environment_is_used_again(tmp_path: Path) -> None:
    checkout = Checkout(tmp_path)
    first = checkout.run("python").stdout.strip()
    calls = checkout.log.read_text()
    again = checkout.run("python")
    assert again.returncode == 0 and again.stdout.strip() == first
    assert checkout.log.read_text() == calls  # uv was not asked again
    # another Python is another environment next to it, the first one stays
    other = checkout.run("python", python="3.13").stdout.strip()
    assert other and other != first
    assert Path(first).is_file()
    assert len(checkout.installs()) == 2


def test_a_changed_line_builds_a_new_environment_beside_the_old(tmp_path: Path) -> None:
    checkout = Checkout(tmp_path)
    first = checkout.run("python").stdout.strip()
    workflow = checkout.repo / WORKFLOW
    text = workflow.read_text()
    assert text.count("ruff==0.17.3") == 1
    workflow.write_text(text.replace("ruff==0.17.3", "ruff==0.17.4"))
    second = checkout.run("python").stdout.strip()
    assert second != first and Path(first).is_file() and Path(second).is_file()
    assert "ruff==0.17.4" in checkout.installs()[-1]


def test_without_the_line_the_script_stops_with_a_clear_message(tmp_path: Path) -> None:
    checkout = Checkout(tmp_path)
    workflow = checkout.repo / WORKFLOW
    workflow.write_text(
        workflow.read_text().replace("pip install homeassistant", "pip install")
    )
    done = checkout.run("python")
    assert done.returncode != 0
    assert "pip install homeassistant" in done.stderr
    assert checkout.installs() == []
