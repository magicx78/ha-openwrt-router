"""Q13: a release only for the commit whose checks have all passed.

The decisions of scripts/release_gate.py, played through without a token,
without the network and without a real tag: the release step runs against a
throwaway git repository with its own "origin", and ``gh`` is a stand-in that
behaves like GitHub (it creates the tag where it is told to, and refuses a tag
that exists).  The last part reads the workflow files as data, so the jobs,
their order and their rights cannot drift away from what is tested here.
"""

from __future__ import annotations

import importlib.util
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
ACTION = ROOT / ".github" / "actions" / "ha-tests" / "action.yaml"
REPO = "magicx78/ha-openwrt-router"
STABLE = [{"channel": "stable", "version": "2026.12.4", "label": "2026.12.4"}]
BETA = [*STABLE, {"channel": "beta", "version": "2027.1.0b0", "label": "2027.1 Beta"}]
A, B, C = "a" * 40, "b" * 40, "c" * 40


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses look their module up there
    spec.loader.exec_module(module)
    return module


gate = _load("release_gate")


# --- every required check must have passed ---------------------------------


def _needs(**changed: Any) -> dict[str, Any]:
    """All green, nothing extra needed; ``job=None`` removes a job."""
    needs: dict[str, Any] = {
        "scope": {
            "result": "success",
            "outputs": {"base": "v1.0.0", "vm": "false", "beta": ""},
        },
        "checks": {"result": "success", "outputs": {}},
        "hassfest": {"result": "success", "outputs": {}},
        "hacs": {"result": "success", "outputs": {}},
        "vm": {"result": "skipped", "outputs": {}},
        "beta": {"result": "skipped", "outputs": {}},
    }
    for job, value in changed.items():
        if value is None:
            del needs[job]
        elif isinstance(value, str):
            needs[job] = {"result": value, "outputs": needs[job]["outputs"]}
        else:
            needs[job] = value
    return needs


def test_all_green_and_nothing_extra_needed_passes() -> None:
    assert gate.verdict(_needs()) == []


@pytest.mark.parametrize("job", ["scope", "checks", "hassfest", "hacs"])
@pytest.mark.parametrize(
    "result", ["failure", "cancelled", "skipped", "in_progress", "queued", "", None]
)
def test_a_required_job_that_is_not_success_blocks(
    job: str, result: str | None
) -> None:
    """Red, cancelled, skipped, still running or missing: no release, job named."""
    problems = gate.verdict(_needs(**{job: result}))
    assert problems, (job, result)
    assert any(f"„{job}“" in p for p in problems)


def test_results_that_cannot_be_read_block() -> None:
    for needs in (None, [], "success", {}):
        assert gate.verdict(needs)
    assert gate.cmd_verdict({"NEEDS": "not json"}) == 1
    assert gate.cmd_verdict({}) == 1
    assert gate.cmd_verdict({"NEEDS": json.dumps(_needs())}) == 0


def _scope(vm: Any, beta: Any) -> dict[str, Any]:
    return {"result": "success", "outputs": {"base": "v1.0.0", "vm": vm, "beta": beta}}


@pytest.mark.parametrize("result", ["skipped", "failure", "cancelled", None])
def test_vm_is_required_when_router_code_changed(result: str | None) -> None:
    problems = gate.verdict(_needs(scope=_scope("true", ""), vm=result))
    assert any("„vm“" in p for p in problems)


@pytest.mark.parametrize("result", ["skipped", "failure", "cancelled", None])
def test_beta_is_required_when_scope_names_one(result: str | None) -> None:
    problems = gate.verdict(_needs(scope=_scope("false", "2027.1.0b0"), beta=result))
    assert any("„beta“" in p for p in problems)


def test_needed_extra_checks_that_passed_release() -> None:
    needs = _needs(scope=_scope("true", "2027.1.0b0"), vm="success", beta="success")
    assert gate.verdict(needs) == []


def test_an_extra_check_that_ran_red_without_being_needed_still_blocks() -> None:
    assert gate.verdict(_needs(vm="failure"))
    assert gate.verdict(_needs(beta="cancelled"))


@pytest.mark.parametrize(
    "outputs",
    [
        {},
        {"vm": "", "beta": ""},
        {"vm": "yes", "beta": ""},
        {"vm": "false"},
        {"vm": "false", "beta": "latest"},
        {"vm": True, "beta": ""},
        None,
    ],
)
def test_an_unclear_scope_blocks(outputs: Any) -> None:
    """Whether a check is needed must be known; a guess never releases."""
    needs = _needs(scope={"result": "success", "outputs": outputs})
    assert gate.verdict(needs)


def test_a_failed_scope_cannot_be_outvoted_by_skipped_extras() -> None:
    needs = _needs(scope={"result": "failure", "outputs": {}})
    problems = gate.verdict(needs)
    assert any("„scope“" in p for p in problems)


# --- which extra checks a release needs ------------------------------------

SHELL = "custom_components/openwrt_router/fw_shell.py"
ENGINE = "custom_components/openwrt_router/fw_engine.py"
PLAIN = "custom_components/openwrt_router/whatif_model.py"
MANIFEST = "custom_components/openwrt_router/manifest.json"
SOURCES = {
    ENGINE: "from homeassistant.helpers.storage import Store\n",
    PLAIN: "def place(x):\n    return x\n",
    SHELL: "COMMAND = 'uci show firewall'\n",
}


def test_no_beta_out_is_not_applicable_and_never_a_made_up_pass() -> None:
    found = gate.scope([ENGINE], STABLE, SOURCES.get)
    assert found.beta == ""
    assert any("nicht anwendbar" in note for note in found.notes)
    # the gate then accepts only "skipped": a beta job that did not run is not
    # counted as passed, it is counted as not needed
    assert gate.verdict(_needs(scope=_scope("false", ""), beta="skipped")) == []


def test_a_beta_is_needed_for_storage_and_life_cycle_only() -> None:
    assert gate.scope([ENGINE], BETA, SOURCES.get).beta == "2027.1.0b0"
    assert gate.scope([PLAIN, "README.md", MANIFEST], BETA, SOURCES.get).beta == ""
    init = "custom_components/openwrt_router/__init__.py"
    assert gate.scope([init], BETA, lambda _p: "").beta == "2027.1.0b0"
    # a module that is gone cannot be read: counted, not waved through
    assert gate.scope([ENGINE], BETA, lambda _p: None).beta == "2027.1.0b0"


@pytest.mark.parametrize(
    "versions",
    [None, [], {}, "2026.12.4", [{"channel": "beta", "version": "2027.1.0b0"}],
     [{"channel": "stable", "version": ""}], [{"channel": "stable"}], ["2026.12.4"],
     [*STABLE, {"channel": "beta", "version": "next"}]],
)  # fmt: skip
def test_a_failed_version_lookup_is_not_no_beta(versions: Any) -> None:
    with pytest.raises(gate.GateError):
        gate.scope([ENGINE], versions, SOURCES.get)


def test_router_code_needs_the_vm() -> None:
    assert gate.scope([SHELL], STABLE, SOURCES.get).vm is True
    plugin = "custom_components/openwrt_router/router_files/ha_openwrt_pause/x.sh"
    assert gate.scope([plugin], STABLE, SOURCES.get).vm is True
    assert (
        gate.scope([PLAIN, MANIFEST, "CHANGELOG.md"], STABLE, SOURCES.get).vm is False
    )
    assert gate.scope([], STABLE, SOURCES.get).vm is False


def test_the_vm_list_is_the_list_of_the_vm_workflow() -> None:
    assert sorted(gate.VM_PATHS) == sorted(
        _on("openwrt-vm.yaml")["pull_request"]["paths"]
    )


def test_last_release_is_the_highest_older_tag() -> None:
    tags = {"v1.86.0": A, "v1.86.2": B, "v1.9.0": A, "nightly": B, "v2": B}
    assert gate.last_release_tag(tags, C) == "v1.86.2"
    # the tag of the commit itself is the release being made
    assert gate.last_release_tag(tags, B) == "v1.86.0"
    with pytest.raises(gate.GateError):
        gate.last_release_tag({"v1.0.0": A}, A)
    with pytest.raises(gate.GateError):
        gate.last_release_tag({}, A)


# --- the release decision, as a table ------------------------------------------


def _facts(**changed: Any) -> Any:
    base = {
        "event": "push",
        "ref": "refs/heads/main",
        "repository": REPO,
        "sha": A,
        "head": A,
        "checked_sha": A,
        "main_head": A,
        "version": "1.87.0",
        "tag": gate.TAG_MISSING,
        "release_exists": None,
    }
    return gate.Facts(**(base | changed))


def test_a_new_version_on_the_checked_head_of_main_is_released() -> None:
    assert gate.decide(_facts()).action == gate.RELEASE
    assert gate.decide(_facts(event="workflow_dispatch")).action == gate.RELEASE


@pytest.mark.parametrize(
    "changed",
    [
        {"event": "pull_request"},
        {"event": "pull_request_target"},
        {"event": "schedule"},
        {"event": None},
        {"repository": "someone/ha-openwrt-router"},
        {"repository": None},
        {"ref": "refs/heads/dev"},
        {"ref": "refs/pull/7/merge"},
        {"ref": "refs/tags/v1.87.0"},
        {"event": "workflow_dispatch", "ref": "refs/heads/feature/x"},
        {"checked_sha": B},
        {"checked_sha": None},
        {"checked_sha": ""},
        {"head": B},
        {"head": None},
        {"sha": None},
        {"sha": "main"},
        {"version": None},
        {"version": "1.87"},
        {"version": "1.87.0; rm -rf ."},
        {"tag": None},
        {"tag": "?"},
        {"main_head": None},
        {"tag": gate.TAG_ELSEWHERE},
        {"tag": gate.TAG_HERE, "release_exists": None},
        {"tag": gate.TAG_OLDER, "release_exists": None},
    ],
)
def test_anything_wrong_or_unknown_blocks(changed: dict[str, Any]) -> None:
    decision = gate.decide(_facts(**changed))
    assert decision.action == gate.BLOCKED, changed
    assert decision.reason


def test_green_results_of_another_commit_do_not_release_this_one() -> None:
    decision = gate.decide(_facts(checked_sha=B))
    assert decision.action == gate.BLOCKED
    assert B in decision.reason and A in decision.reason


def test_an_older_run_does_not_release_once_main_moved_on() -> None:
    decision = gate.decide(_facts(main_head=B))
    assert decision.action == gate.NOTHING
    assert B in decision.reason


def test_a_version_that_is_out_is_not_released_again() -> None:
    usual = gate.decide(_facts(tag=gate.TAG_OLDER, release_exists=True))
    assert (usual.action, usual.warnings) == (gate.NOTHING, ())
    again = gate.decide(_facts(tag=gate.TAG_HERE, release_exists=True))
    assert again.action == gate.NOTHING
    late = gate.decide(_facts(tag=gate.TAG_NEWER, main_head=B))
    assert late.action == gate.NOTHING


def test_tag_without_release_is_completed_only_on_the_same_commit() -> None:
    here = gate.decide(_facts(tag=gate.TAG_HERE, release_exists=False))
    assert here.action == gate.RELEASE_FOR_TAG
    older = gate.decide(_facts(tag=gate.TAG_OLDER, release_exists=False))
    assert older.action == gate.NOTHING
    assert older.warnings and "fehlt das Release" in older.warnings[0]


def test_the_command_names_the_commit_and_never_a_branch(tmp_path: Path) -> None:
    notes = tmp_path / "n.md"
    new = gate.release_command(gate.Decision(gate.RELEASE, ""), "v1.87.0", A, notes)
    assert new[:4] == ["gh", "release", "create", "v1.87.0"]
    assert new[new.index("--target") + 1] == A
    assert "main" not in new
    done = gate.release_command(
        gate.Decision(gate.RELEASE_FOR_TAG, ""), "v1.87.0", A, notes
    )
    assert "--verify-tag" in done and "--target" not in done
    for action in (gate.NOTHING, gate.BLOCKED):
        with pytest.raises(gate.GateError):
            gate.release_command(gate.Decision(action, ""), "v1.87.0", A, notes)


# --- the release step against a throwaway repository -------------------------


class World:
    """A clone with its own origin, and a ``gh`` that behaves like GitHub."""

    def __init__(self, tmp: Path) -> None:
        tmp.mkdir(parents=True, exist_ok=True)
        self.tmp = tmp
        self.origin = tmp / "origin.git"
        self.clone = tmp / "clone"
        self.gh_calls: list[list[str]] = []
        self.releases: set[str] = set()
        self.gh_api_broken = False
        self._git(tmp, "init", "-q", "--bare", "-b", "main", str(self.origin))
        self._git(tmp, "clone", "-q", str(self.origin), str(self.clone))
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Test")
        self.git("checkout", "-q", "-b", "main")

    @staticmethod
    def _git(cwd: Path, *args: str) -> str:
        done = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
        )
        return done.stdout.strip()

    def git(self, *args: str) -> str:
        return self._git(self.clone, *args)

    def commit(self, version: str, files: dict[str, str] | None = None) -> str:
        """Commit a manifest with ``version`` plus ``files`` and push main."""
        manifest = self.clone / gate.MANIFEST
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(json.dumps({"version": version}))
        text = f"# Changelog\n\n## [Unreleased]\n\n## [{version}] - 2026-12-31\n\n- Punkt für {version}\n\n## [0.0.1]\n\n- alt\n"
        (self.clone / "CHANGELOG.md").write_text(text)
        for name, body in (files or {}).items():
            path = self.clone / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", f"stand {version}")
        self.git("push", "-q", "origin", "HEAD:refs/heads/main")
        return self.git("rev-parse", "HEAD")

    def tag_on_origin(self, tag: str, sha: str) -> None:
        self.git("push", "-q", "origin", f"{sha}:refs/tags/{tag}")
        self.git("fetch", "-q", "--tags", "origin")

    def origin_tags(self) -> dict[str, str]:
        out = self._git(
            self.origin,
            "for-each-ref",
            "--format=%(refname:short) %(objectname)",
            "refs/tags",
        )
        return dict(line.split() for line in out.splitlines())

    def run(self, command: Any) -> subprocess.CompletedProcess[str]:
        command = list(command)
        if command[0] != "gh":
            return subprocess.run(
                command, cwd=self.clone, capture_output=True, text=True, check=False
            )
        self.gh_calls.append(command)
        if command[1] == "api":
            tag = command[2].rsplit("/", 1)[1]
            if self.gh_api_broken:
                return subprocess.CompletedProcess(command, 1, "", "gh: HTTP 502")
            if tag in self.releases:
                return subprocess.CompletedProcess(command, 0, "", "")
            return subprocess.CompletedProcess(
                command, 1, "", "gh: Not Found (HTTP 404)"
            )
        assert command[1:3] == ["release", "create"], command
        tag = command[3]
        tags = self.origin_tags()
        if tag in self.releases:
            return subprocess.CompletedProcess(
                command, 1, "", "a release with the same tag name already exists"
            )
        if "--target" in command:
            target = command[command.index("--target") + 1]
            if tag in tags and tags[tag] != target:
                # GitHub never moves an existing tag
                return subprocess.CompletedProcess(
                    command, 1, "", "tag exists on another commit"
                )
            if tag not in tags:
                self._git(
                    self.clone, "push", "-q", "origin", f"{target}:refs/tags/{tag}"
                )
        elif tag not in tags:
            return subprocess.CompletedProcess(command, 1, "", "tag does not exist")
        assert Path(command[command.index("--notes-file") + 1]).read_text().strip()
        self.releases.add(tag)
        return subprocess.CompletedProcess(
            command, 0, f"https://example.invalid/{tag}\n", ""
        )

    def creates(self) -> list[list[str]]:
        return [c for c in self.gh_calls if c[1:3] == ["release", "create"]]

    def env(self, sha: str, **changed: str) -> dict[str, str]:
        return {
            "GITHUB_EVENT_NAME": "push",
            "GITHUB_REF": "refs/heads/main",
            "GITHUB_REPOSITORY": REPO,
            "GITHUB_SHA": sha,
            "CHECKED_SHA": sha,
            "RUNNER_TEMP": str(self.tmp),
        } | changed

    def publish(self, sha: str, *, dry_run: bool = False, **changed: str) -> int:
        """The release step of the run for ``sha`` (its checkout included)."""
        self.git("fetch", "-q", "--tags", "origin")
        self.git("checkout", "-q", "--detach", sha)
        return gate.cmd_publish(
            self.env(sha, **changed), dry_run=dry_run, run=self.run, root=self.clone
        )


@pytest.fixture
def world(tmp_path: Path) -> World:
    if shutil.which("git") is None:
        pytest.skip("git fehlt")
    return World(tmp_path)


def test_a_checked_commit_is_released_exactly_once(world: World, capsys) -> None:
    world.commit("1.0.0")
    first = world.commit("1.0.0", {"a.txt": "a"})
    world.tag_on_origin("v1.0.0", world.git("rev-parse", "HEAD~1"))
    world.releases.add("v1.0.0")
    sha = world.commit("1.1.0", {"b.txt": "b"})

    assert world.publish(sha) == 0
    assert world.origin_tags()["v1.1.0"] == sha
    [create] = world.creates()
    assert create[create.index("--target") + 1] == sha
    assert "main" not in create
    notes = Path(create[create.index("--notes-file") + 1]).read_text()
    assert notes == "- Punkt für 1.1.0\n"

    # the same run again (identical repeat): nothing more, nothing moved
    assert world.publish(sha) == 0
    assert len(world.creates()) == 1
    assert world.origin_tags() == {
        "v1.0.0": world.git("rev-parse", f"{first}~1"),
        "v1.1.0": sha,
    }
    assert "schon veröffentlicht" in capsys.readouterr().out


def test_a_push_without_a_new_version_releases_nothing(world: World) -> None:
    old = world.commit("1.0.0")
    world.tag_on_origin("v1.0.0", old)
    world.releases.add("v1.0.0")
    sha = world.commit("1.0.0", {"fix.txt": "x"})
    assert world.publish(sha) == 0
    assert world.creates() == []
    assert world.origin_tags() == {"v1.0.0": old}


def test_a_dry_run_asks_nobody_and_creates_nothing(world: World, capsys) -> None:
    sha = world.commit("1.1.0")
    assert world.publish(sha, dry_run=True) == 0
    assert world.gh_calls == []
    assert world.origin_tags() == {}
    out = capsys.readouterr().out
    assert "gh release create v1.1.0 --title v1.1.0 --notes-file" in out
    assert f"--target {sha}" in out


def test_tag_without_release_gets_its_release_and_keeps_its_place(world: World) -> None:
    sha = world.commit("1.1.0")
    world.tag_on_origin("v1.1.0", sha)
    assert world.publish(sha) == 0
    [create] = world.creates()
    assert "--verify-tag" in create and "--target" not in create
    assert world.origin_tags() == {"v1.1.0": sha}
    assert world.releases == {"v1.1.0"}


def test_a_tag_on_a_foreign_commit_is_a_visible_conflict(world: World, capsys) -> None:
    world.commit("1.0.0")
    # a commit that is not part of main carries the tag of the new version
    world.git("checkout", "-q", "--orphan", "elsewhere")
    world.git("commit", "-q", "--allow-empty", "-m", "fremd")
    foreign = world.git("rev-parse", "HEAD")
    world.git("push", "-q", "origin", f"{foreign}:refs/tags/v1.1.0")
    world.git("checkout", "-q", "-f", "main")
    sha = world.commit("1.1.0")

    assert world.publish(sha) == 1
    assert world.creates() == []
    assert world.origin_tags() == {"v1.1.0": foreign}
    out = capsys.readouterr().out
    assert "::error::Konflikt" in out and "v1.1.0" in out


def test_a_tag_whose_commit_is_unknown_here_is_a_conflict_too(world: World) -> None:
    sha = world.commit("1.1.0")
    other = World(world.tmp / "other")
    stranger = other.commit("9.9.9")
    # origin gets a tag on a commit this checkout has never seen
    other.git("push", "-q", str(world.origin), f"{stranger}:refs/tags/v1.1.0")
    world.git("checkout", "-q", "--detach", sha)
    code = gate.cmd_publish(
        world.env(sha), dry_run=False, run=world.run, root=world.clone
    )
    assert code == 1
    assert world.creates() == []
    assert world.origin_tags() == {"v1.1.0": stranger}


def test_new_commit_during_an_older_run(world: World, capsys) -> None:
    """The older run stands back; the newer one releases its own commit."""
    world.commit("1.0.0")
    older = world.commit("1.1.0")
    newer = world.commit("1.1.0", {"late-fix.txt": "x"})

    assert world.publish(older) == 0
    assert world.creates() == [] and world.origin_tags() == {}
    assert "älter" in capsys.readouterr().out

    assert world.publish(newer) == 0
    assert world.origin_tags() == {"v1.1.0": newer}
    # the older run started again afterwards: the version is out, on a newer commit
    assert world.publish(older) == 0
    assert len(world.creates()) == 1
    assert world.origin_tags() == {"v1.1.0": newer}


def test_two_runs_for_the_same_commit_release_once(world: World) -> None:
    sha = world.commit("1.1.0")
    assert world.publish(sha) == 0
    assert world.publish(sha) == 0
    assert len(world.creates()) == 1


def test_losing_a_race_for_the_tag_fails_and_moves_nothing(world: World) -> None:
    """Another run creates the tag between our look and our call."""
    world.commit("1.0.0")
    rival = world.commit("1.1.0")
    sha = world.commit("1.1.0", {"x.txt": "x"})
    real = world.run

    def racing(command: Any) -> subprocess.CompletedProcess[str]:
        command = list(command)
        if command[:3] == ["gh", "release", "create"]:
            world._git(world.clone, "push", "-q", "origin", f"{rival}:refs/tags/v1.1.0")
        return real(command)

    world.git("checkout", "-q", "--detach", sha)
    code = gate.cmd_publish(world.env(sha), dry_run=False, run=racing, root=world.clone)
    assert code == 1
    assert world.origin_tags() == {"v1.1.0": rival}
    assert world.releases == set()


@pytest.mark.parametrize(
    "changed",
    [
        {"GITHUB_EVENT_NAME": "pull_request", "GITHUB_REF": "refs/pull/5/merge"},
        {"GITHUB_EVENT_NAME": "pull_request_target"},
        {"GITHUB_REPOSITORY": "fork/ha-openwrt-router"},
        {"GITHUB_REF": "refs/heads/dev"},
        {
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_REF": "refs/heads/feature/x",
        },
        {"CHECKED_SHA": "f" * 40},
        {"CHECKED_SHA": ""},
    ],
)
def test_pull_request_fork_wrong_branch_or_foreign_results_release_nothing(
    world: World, changed: dict[str, str]
) -> None:
    sha = world.commit("1.1.0")
    assert world.publish(sha, **changed) == 1
    assert world.gh_calls == []
    assert world.origin_tags() == {}


def test_a_manually_chosen_older_commit_releases_nothing(world: World) -> None:
    """Started by hand for a commit that is not the head of main."""
    old = world.commit("1.1.0")
    world.commit("1.2.0")
    assert world.publish(old, GITHUB_EVENT_NAME="workflow_dispatch") == 0
    assert world.creates() == [] and world.origin_tags() == {}


def test_checked_out_commit_must_be_the_checked_one(world: World) -> None:
    sha = world.commit("1.1.0")
    other = world.commit("1.1.0", {"y.txt": "y"})
    world.git("checkout", "-q", "--detach", other)
    code = gate.cmd_publish(
        world.env(sha), dry_run=False, run=world.run, root=world.clone
    )
    assert code == 1 and world.gh_calls == []


def test_unreachable_origin_or_unclear_release_state_blocks(world: World) -> None:
    sha = world.commit("1.1.0")
    world.tag_on_origin("v1.1.0", sha)
    world.gh_api_broken = True
    assert world.publish(sha) == 1
    assert world.creates() == []

    world.gh_api_broken = False
    world.git("remote", "set-url", "origin", str(world.tmp / "gone.git"))
    world.git("checkout", "-q", "--detach", sha)
    code = gate.cmd_publish(
        world.env(sha), dry_run=False, run=world.run, root=world.clone
    )
    assert code == 1
    assert world.creates() == []


def test_a_broken_manifest_blocks(world: World) -> None:
    sha = world.commit("1.1.0")
    world.git("checkout", "-q", "--detach", sha)
    (world.clone / gate.MANIFEST).write_text("{")
    code = gate.cmd_publish(
        world.env(sha), dry_run=False, run=world.run, root=world.clone
    )
    assert code == 1 and world.gh_calls == []


def test_scope_compares_with_the_last_release_not_the_last_commit(
    world: World, tmp_path: Path, capsys
) -> None:
    """A commit that only raises the version must not hide the router change."""
    first = world.commit("1.0.0")
    world.tag_on_origin("v1.0.0", first)
    world.commit("1.0.0", {SHELL: SOURCES[SHELL], ENGINE: SOURCES[ENGINE]})
    sha = world.commit("1.1.0")  # nothing but the version
    assert world.git("diff", "--name-only", "HEAD~1", "HEAD").split() == [
        "CHANGELOG.md", gate.MANIFEST,
    ]  # fmt: skip
    out = tmp_path / "out.txt"
    env = {"HA_VERSIONS": json.dumps(BETA), "GITHUB_OUTPUT": str(out)}
    assert gate.cmd_scope(env, run=world.run, root=world.clone) == 0
    assert out.read_text().splitlines() == ["base=v1.0.0", "vm=true", "beta=2027.1.0b0"]

    # also when this commit already carries its own tag (run started again)
    world.tag_on_origin("v1.1.0", sha)
    out.write_text("")
    assert gate.cmd_scope(env, run=world.run, root=world.clone) == 0
    assert out.read_text().splitlines()[0] == "base=v1.0.0"

    # an annotated tag counts like a plain one
    world.git("tag", "-a", "v1.0.5", "-m", "x", "HEAD~1")
    out.write_text("")
    assert gate.cmd_scope(env, run=world.run, root=world.clone) == 0
    assert out.read_text().splitlines() == ["base=v1.0.5", "vm=false", "beta="]
    capsys.readouterr()


def test_scope_fails_without_an_older_release_or_without_versions(world: World) -> None:
    world.commit("1.0.0")
    with pytest.raises(gate.GateError):
        gate.cmd_scope(
            {"HA_VERSIONS": json.dumps(STABLE)}, run=world.run, root=world.clone
        )
    world.tag_on_origin("v0.9.0", world.git("rev-parse", "HEAD"))
    world.commit("1.0.0", {"x.txt": "x"})
    for env in (
        {},
        {"HA_VERSIONS": ""},
        {"HA_VERSIONS": "[]"},
        {"HA_VERSIONS": "nope"},
    ):
        with pytest.raises(gate.GateError):
            gate.cmd_scope(env, run=world.run, root=world.clone)
    # main() turns that into exit 1 and one clear line
    assert gate.main(["scope"], env={"HA_VERSIONS": ""}) == 1


# --- release notes ------------------------------------------------------------

OLD_AWK = r"""
{ sub(/\r$/, "") }
index($0, "## [") == 1 {
  if (found) exit
  found = (index($0, "## [" ver "]") == 1)
  next
}
found { print }
"""


def test_release_notes_are_the_section_the_old_workflow_took() -> None:
    """Same text as the awk lines of release.yaml before Q13."""
    if shutil.which("awk") is None:
        pytest.skip("awk fehlt")
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    version = json.loads((ROOT / gate.MANIFEST).read_text())["version"]
    for ver in (version, "1.86.0", "1.59.0", "0.0.0-gibt-es-nicht"):
        old = subprocess.run(
            ["awk", "-v", f"ver={ver}", OLD_AWK, str(ROOT / "CHANGELOG.md")],
            capture_output=True, text=True, check=True,
        ).stdout  # fmt: skip
        new = gate.changelog_section(text, ver)
        assert new.strip("\n") == old.strip("\n"), ver
    assert gate.changelog_section(text, version).strip()
    assert (
        gate.changelog_section("## [1.0.0]\r\n\r\n- a\r\n## [0.9.0]\n- b\n", "1.0.0")
        == "- a\n"
    )
    assert gate.changelog_section("## [1.0.0]\n\n   \n## [0.9.0]\n- b\n", "1.0.0") == ""


def test_missing_changelog_section_still_gives_a_text(world: World) -> None:
    sha = world.commit("1.1.0")
    world.git("checkout", "-q", "--detach", sha)
    (world.clone / "CHANGELOG.md").write_text("# leer\n")
    code = gate.cmd_publish(
        world.env(sha), dry_run=False, run=world.run, root=world.clone
    )
    assert code == 0 and world.releases == {"v1.1.0"}


# --- a test must have run to count ---------------------------------------------

JUNIT = """<testsuites><testsuite>
<testcase classname="tests.test_llm_api" name="test_ok"/>
<testcase classname="tests.test_llm_api" name="test_skipped"><skipped message="no mcp"/></testcase>
<testcase classname="tests.test_llm_api" name="test_red"><failure message="x"/></testcase>
<testcase classname="tests.test_llm_api" name="test_error"><error message="x"/></testcase>
</testsuite></testsuites>"""


def test_a_skipped_or_missing_test_does_not_count_as_run(tmp_path: Path) -> None:
    junit = tmp_path / "j.xml"
    junit.write_text(JUNIT)
    assert gate.test_ran(junit, "test_ok") == []
    for name in ("test_skipped", "test_red", "test_error", "test_not_there"):
        assert gate.test_ran(junit, name), name
        assert gate.main(["ran", "--junit", str(junit), "--test", name], env={}) == 1
    assert gate.main(["ran", "--junit", str(junit), "--test", "test_ok"], env={}) == 0
    assert gate.test_ran(tmp_path / "missing.xml", "test_ok")
    junit.write_text("<broken")
    assert gate.test_ran(junit, "test_ok")


# --- the newest Home Assistant versions ----------------------------------------

FILE = [{"yanked": False}]


def test_installed_version_is_compared_with_the_newest_stable() -> None:
    versions = _load("ha_versions")
    assert versions.installed_is_stable(STABLE, "2026.12.4") is None
    assert versions.installed_is_stable(BETA, "2026.12.4") is None
    for installed in ("2026.2.3", "2026.12.3", "2027.1.0b0"):
        assert "2026.12.4" in versions.installed_is_stable(BETA, installed)


def test_a_failed_lookup_prints_no_list_and_exits_2(monkeypatch, capsys) -> None:
    versions = _load("ha_versions")

    def unreachable(*_a: Any, **_k: Any) -> Any:
        raise OSError("kein Netz")

    monkeypatch.setattr(versions, "urlopen", unreachable)
    assert versions.main([]) == 2
    assert versions.main(["--installed-is-stable"]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "nicht ermittelt" in captured.err


def test_no_stable_release_on_pypi_is_a_failed_lookup(monkeypatch, capsys) -> None:
    versions = _load("ha_versions")
    with pytest.raises(LookupError):
        versions.pick({"releases": {"2027.1.0b0": FILE, "2026.12.4": []}})

    class Reply:
        def __enter__(self) -> Any:
            return self

        def __exit__(self, *_a: object) -> None:
            return None

        def read(self) -> bytes:
            return json.dumps({"releases": {"2027.1.0b0": FILE}}).encode()

    monkeypatch.setattr(versions, "urlopen", lambda *_a, **_k: Reply())
    assert versions.main([]) == 2
    assert capsys.readouterr().out == ""


# --- the workflow files, read as data ----------------------------------------


def _workflow(name: str) -> dict[str, Any]:
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def _on(name: str) -> dict[str, Any]:
    doc = _workflow(name)
    # YAML 1.1 reads the key "on" as the boolean true
    return doc.get("on") or doc[True]


def _steps_text(job: dict[str, Any]) -> str:
    return json.dumps(job.get("steps", []))


def test_only_a_push_to_main_or_a_manual_start_can_reach_the_release() -> None:
    triggers = _on("release.yaml")
    assert set(triggers) == {"push", "workflow_dispatch"}
    assert triggers["push"] == {"branches": ["main"]}
    release = _workflow("release.yaml")["jobs"]["release"]
    condition = " ".join(release["if"].split())
    assert "github.ref == 'refs/heads/main'" in condition
    assert f"github.repository == '{REPO}'" in condition
    assert "needs.gate.result == 'success'" in condition
    # no always(): a cancelled run releases nothing
    assert "always()" not in condition and "!cancelled()" in condition
    assert gate.RELEASE_REF == "refs/heads/main" and gate.REPOSITORY == REPO
    assert set(gate.RELEASE_EVENTS) == set(triggers)


def test_the_release_waits_for_the_gate_and_the_gate_for_every_check() -> None:
    jobs = _workflow("release.yaml")["jobs"]
    assert jobs["release"]["needs"] == "gate"
    assert sorted(jobs["gate"]["needs"]) == sorted(
        (*gate.REQUIRED_JOBS, *gate.CONDITIONAL_JOBS)
    )
    assert set(jobs) == {*gate.REQUIRED_JOBS, *gate.CONDITIONAL_JOBS, "gate", "release"}
    assert "always()" in jobs["gate"]["if"]
    assert "toJSON(needs)" in _steps_text(jobs["gate"])
    assert "release_gate.py verdict" in _steps_text(jobs["gate"])
    # required jobs have no condition of their own; the two extra ones depend on scope
    for name in gate.REQUIRED_JOBS:
        assert "if" not in jobs[name], name
        assert "continue-on-error" not in jobs[name], name
    for name in gate.CONDITIONAL_JOBS:
        assert jobs[name]["needs"] == "scope"
        assert f"needs.scope.outputs.{name}" in jobs[name]["if"]


def test_the_checks_are_the_shared_files_not_copies() -> None:
    jobs = _workflow("release.yaml")["jobs"]
    assert jobs["checks"]["uses"] == "./.github/workflows/tests.yaml"
    assert jobs["hassfest"]["uses"] == "./.github/workflows/hassfest.yaml"
    assert jobs["hacs"]["uses"] == "./.github/workflows/hacs.yaml"
    assert jobs["vm"]["uses"] == "./.github/workflows/openwrt-vm.yaml"
    for name in ("tests.yaml", "hassfest.yaml", "hacs.yaml", "openwrt-vm.yaml"):
        assert "workflow_call" in _on(name), name
    # pull requests still run them under their old names
    for name in ("tests.yaml", "hassfest.yaml", "hacs.yaml"):
        assert _on(name)["pull_request"] == {"branches": ["main"]}
    assert "pytest" not in (WORKFLOWS / "release.yaml").read_text()


def test_the_shared_checks_cover_what_a_release_needs() -> None:
    jobs = _workflow("tests.yaml")["jobs"]
    assert {"test", "ha-floor", "snmp-floor", "frontend", "browser", "mcp"} <= set(jobs)
    assert jobs["test"]["strategy"]["matrix"]["python-version"] == ["3.13", "3.14"]
    test = _steps_text(jobs["test"])
    for needle in ("ruff check", "ruff format --check", "pytest tests/",
                   "ha_versions.py --installed-is-stable", "check_ha_api.py --log"):  # fmt: skip
        assert needle in test, needle
    assert "pysnmp==7.1.22" in _steps_text(jobs["snmp-floor"])
    frontend = _steps_text(jobs["frontend"])
    for needle in ("tsc --noEmit", "npm test", "panel_build.test.mjs", "check_panel_build.mjs"):  # fmt: skip
        assert needle in frontend, needle
    assert "tests/browser/run.mjs" in _steps_text(jobs["browser"])
    floor = _steps_text(jobs["ha-floor"])
    assert "hacs.json" in floor and "./.github/actions/ha-tests" in floor
    mcp = _steps_text(jobs["mcp"])
    assert "release_gate.py ran" in mcp
    assert "test_the_mcp_server_formats_every_tool" in mcp


@pytest.mark.parametrize(
    "name", ["tests.yaml", "hassfest.yaml", "hacs.yaml", "openwrt-vm.yaml"]
)
def test_no_shared_job_can_be_skipped_or_tolerate_errors(name: str) -> None:
    """The caller sees one result per file: nothing in it may pass by not running."""
    for job_name, job in _workflow(name)["jobs"].items():
        assert "if" not in job, (name, job_name)
        assert "continue-on-error" not in job, (name, job_name)
        assert job.get("strategy", {}).get("fail-fast", True) in (True, False)
        for step in job.get("steps", []):
            assert "continue-on-error" not in step, (name, job_name, step.get("name"))


def test_only_the_release_job_may_write() -> None:
    doc = _workflow("release.yaml")
    assert doc["permissions"] == {"contents": "read"}
    for name, job in doc["jobs"].items():
        if name == "release":
            assert job["permissions"] == {"contents": "write"}
        else:
            assert "permissions" not in job, name
            assert "secrets" not in job, name
            assert "GITHUB_TOKEN" not in json.dumps(job), name
    for name in ("tests.yaml", "hassfest.yaml", "hacs.yaml", "openwrt-vm.yaml"):
        text = (WORKFLOWS / name).read_text()
        assert "write" not in text.replace("writes", ""), name
        assert "gh release" not in text and "secrets." not in text, name


def test_the_release_step_is_bound_to_the_commit_of_the_run() -> None:
    release = _workflow("release.yaml")["jobs"]["release"]
    checkout, publish = release["steps"]
    assert checkout["with"]["ref"] == "${{ github.sha }}"
    assert checkout["with"]["fetch-depth"] == 0
    assert publish["run"].strip() == "python3 scripts/release_gate.py publish"
    assert publish["env"]["CHECKED_SHA"] == "${{ needs.gate.outputs.sha }}"
    assert release["concurrency"]["cancel-in-progress"] is False
    for path in (*WORKFLOWS.glob("*.yaml"), ROOT / "scripts" / "release_gate.py"):
        assert "--target main" not in path.read_text(encoding="utf-8"), path.name
    # the scope job needs the history, or it cannot find the last release
    scope_checkout = _workflow("release.yaml")["jobs"]["scope"]["steps"][0]
    assert scope_checkout["with"]["fetch-depth"] == 0


def test_issues_are_created_by_the_compat_run_only() -> None:
    """The shared test steps have no side effect; ha-compat adds its issue itself."""
    action = yaml.safe_load(ACTION.read_text(encoding="utf-8"))
    text = ACTION.read_text(encoding="utf-8")
    for word in ("github-script", "issues", "gh ", "GITHUB_TOKEN", "secrets."):
        assert word not in text, word
    names = [step.get("name", "") for step in action["runs"]["steps"]]
    assert any("Prove the installed version" in n for n in names)
    install = next(
        s for s in action["runs"]["steps"] if "pip install" in s.get("run", "")
    )
    assert '"homeassistant==$HA_VERSION"' in install["run"]

    compat = _workflow("ha-compat.yaml")
    assert compat["permissions"] == {"contents": "read"}
    job = compat["jobs"]["compat"]
    assert job["permissions"] == {"contents": "read", "issues": "write"}
    uses = [step.get("uses", "") for step in job["steps"]]
    assert uses.index("./.github/actions/ha-tests") < uses.index(
        "actions/github-script@v7"
    )
    issue = job["steps"][uses.index("actions/github-script@v7")]
    assert "failure()" in issue["if"] and "pull_request" in issue["if"]
    assert (
        ".github/actions/ha-tests/**" in _on("ha-compat.yaml")["pull_request"]["paths"]
    )
    # release.yaml tests the beta with the same steps and creates no issue
    release = (WORKFLOWS / "release.yaml").read_text()
    assert "github-script" not in release and "issues" not in release


def _requirements(line: str) -> set[str]:
    words = shlex.split(line.replace("\\\n", " "))
    return {w for w in words[words.index("install") + 1 :] if not w.startswith("-")}


def test_every_job_installs_the_same_test_requirements() -> None:
    """One list in tests.yaml; the other jobs may pin Home Assistant or pysnmp."""
    jobs = _workflow("tests.yaml")["jobs"]

    def line_of(steps: list[dict[str, Any]]) -> str:
        runs = [s["run"] for s in steps if "pip install" in s.get("run", "")]
        return next(
            line for run in runs for line in run.replace("\\\n", " ").splitlines()
            if "pip install" in line and "homeassistant" in line
        )  # fmt: skip

    base = _requirements(line_of(jobs["test"]["steps"]))
    assert "homeassistant" in base and "pysnmp>=7.1.22,<8" in base
    plain = base - {"ruff==0.17.3"}
    assert _requirements(line_of(jobs["mcp"]["steps"])) == plain
    snmp = _requirements(line_of(jobs["snmp-floor"]["steps"]))
    assert snmp == plain - {"pysnmp>=7.1.22,<8"} | {"pysnmp==7.1.22"}
    action = yaml.safe_load(ACTION.read_text(encoding="utf-8"))
    shared = _requirements(line_of(action["runs"]["steps"]))
    assert shared == plain - {"homeassistant"} | {
        "homeassistant==$HA_VERSION",
        "pytest-xdist",
    }


def test_the_local_environment_still_reads_the_line_of_the_test_job() -> None:
    """scripts/test-env.sh takes the first matching line of tests.yaml."""
    import re

    text = (WORKFLOWS / "tests.yaml").read_text(encoding="utf-8")
    lines = text.splitlines()
    first = next(
        i for i, line in enumerate(lines)
        if re.match(r"^\s*pip install homeassistant\s", line)
    )  # fmt: skip
    job_starts = [
        i for i, line in enumerate(lines) if re.match(r"^  [\w-]+:\s*$", line)
    ]
    owner = lines[max(i for i in job_starts if i < first)].strip()
    assert owner == "test:"
    assert "\\" not in lines[first] and "#" not in lines[first]


def test_the_lowest_supported_version_is_a_plain_release() -> None:
    import re

    floor = json.loads((ROOT / "hacs.json").read_text())["homeassistant"]
    assert re.fullmatch(r"\d{4}\.\d{1,2}\.\d+", floor)
