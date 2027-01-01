#!/usr/bin/env python3
"""Decide whether a commit may be released, and release exactly that commit.

Used by .github/workflows/release.yaml (docs/release-ablauf.md).  Standard
library only, so it runs before anything is installed.  Every decision is a
plain function over facts; the workflow only collects the facts.

    release_gate.py scope      what changed since the last release: which extra
                               checks (OpenWrt VM, Home Assistant beta) the
                               release needs
    release_gate.py verdict    read the results of all check jobs (env NEEDS =
                               toJSON(needs)); exit 1 unless every required one
                               succeeded
    release_gate.py publish    create the release for the checked commit, or
                               explain why not; --dry-run prints the command
                               and creates nothing
    release_gate.py ran        prove from a JUnit file that a test really ran

A doubt never releases: an unknown fact, a failed lookup or a result other
than "success" blocks.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REPOSITORY = "magicx78/ha-openwrt-router"
RELEASE_REF = "refs/heads/main"
RELEASE_EVENTS = ("push", "workflow_dispatch")
INTEGRATION = "custom_components/openwrt_router/"
MANIFEST = INTEGRATION + "manifest.json"

# Jobs of release.yaml that must succeed for every release.
REQUIRED_JOBS = ("scope", "checks", "hassfest", "hacs")
# Jobs that must succeed when "scope" asks for them and are skipped otherwise.
CONDITIONAL_JOBS = ("vm", "beta")

# What runs on the routers.  The same list as the "paths" of
# .github/workflows/openwrt-vm.yaml (tests/test_release_gate_q13.py compares).
VM_PATHS = (
    "custom_components/openwrt_router/router_files/**",
    "custom_components/openwrt_router/pause_files.py",
    "custom_components/openwrt_router/firmware_shell.py",
    "custom_components/openwrt_router/remote_shell.py",
    "custom_components/openwrt_router/wifi_pass_shell.py",
    "custom_components/openwrt_router/dhcp_shell.py",
    "custom_components/openwrt_router/fw_shell.py",
    "custom_components/openwrt_router/fw_model.py",
    "custom_components/openwrt_router/port_openings.py",
    "custom_components/openwrt_router/replace_shell.py",
    "custom_components/openwrt_router/replace_model.py",
    "scripts/openwrt_vm_test.py",
    "scripts/openwrt_vm_firmware_test.py",
    "scripts/openwrt_vm_remote_test.py",
    "scripts/openwrt_vm_wifi_password_test.py",
    "scripts/openwrt_vm_dhcp_test.py",
    "scripts/openwrt_vm_firewall_test.py",
    "scripts/openwrt_vm_replace_test.py",
    ".github/workflows/openwrt-vm.yaml",
)

# A changed module of the integration needs the beta of the next Home
# Assistant when it stores data or sets entries up and tears them down.
BETA_FILES = (INTEGRATION + "__init__.py", INTEGRATION + "store_guard.py")
BETA_MARKS = re.compile(
    r"helpers\.storage|helpers import storage|\bStore\(|store_guard"
    r"|async_setup_entry|async_unload_entry|async_migrate_entry"
)

_TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
_VERSION = re.compile(r"\d+\.\d+\.\d+")
_HA_VERSION = re.compile(r"\d{4}\.\d{1,2}\.\d+(?:b\d+|rc\d+|\.dev\d+)?")
_SHA = re.compile(r"[0-9a-f]{40}")


class GateError(Exception):
    """A fact could not be established; nothing is released."""


# --- scope: which extra checks does this release need? ----------------------


@dataclass(frozen=True)
class Scope:
    """Extra checks for the changes since the last release."""

    vm: bool
    beta: str  # exact version to test, "" when not needed or none is out
    notes: tuple[str, ...] = ()


def _matches(path: str, pattern: str) -> bool:
    if pattern.endswith("/**"):
        return path.startswith(pattern[:-2])
    return fnmatch.fnmatchcase(path, pattern)


def vm_files(changed: Sequence[str]) -> list[str]:
    """Return the changed files that run on a router."""
    return [p for p in changed if any(_matches(p, pat) for pat in VM_PATHS)]


def beta_files(changed: Sequence[str], read: Callable[[str], str | None]) -> list[str]:
    """Return the changed modules that touch storage or the entry life cycle.

    A module that no longer exists counts: what it did is gone or moved.
    """
    found = []
    for path in changed:
        if not (path.startswith(INTEGRATION) and path.endswith(".py")):
            continue
        text = read(path)
        if path in BETA_FILES or text is None or BETA_MARKS.search(text):
            found.append(path)
    return found


def beta_version(versions: Any) -> str:
    """Return the beta in the output of ha_versions.py, "" when none is out.

    The list must name the stable release: an empty or broken list is a
    failed lookup, not "no beta".
    """
    if not isinstance(versions, list) or not all(isinstance(x, dict) for x in versions):
        raise GateError("Die Liste der Home-Assistant-Versionen ist unlesbar.")
    by_channel = {x.get("channel"): x.get("version") for x in versions}
    stable = by_channel.get("stable")
    if not isinstance(stable, str) or not _HA_VERSION.fullmatch(stable):
        raise GateError("Die stabile Home-Assistant-Version ist nicht ermittelt.")
    beta = by_channel.get("beta", "")
    if beta and not (isinstance(beta, str) and _HA_VERSION.fullmatch(beta)):
        raise GateError(f"Unerwartete Beta-Angabe: {beta!r}")
    return beta or ""


def scope(
    changed: Sequence[str], versions: Any, read: Callable[[str], str | None]
) -> Scope:
    """Decide the extra checks from the files changed since the last release."""
    notes: list[str] = []
    on_router = vm_files(changed)
    if on_router:
        notes.append(
            f"OpenWrt-VM nötig: {len(on_router)} geänderte Datei(en), "
            f"die auf dem Router laufen, z. B. {on_router[0]}"
        )
    else:
        notes.append(
            "OpenWrt-VM nicht nötig: nichts geändert, was auf dem Router läuft"
        )
    beta = beta_version(versions)
    stored = beta_files(changed, read)
    if not beta:
        notes.append(
            "Beta: nicht anwendbar, es gibt gerade keine Beta von Home Assistant"
        )
        wanted = ""
    elif stored:
        notes.append(
            f"Beta {beta} nötig: {len(stored)} geänderte Datei(en) zu Speicher "
            f"oder Lebenszyklus, z. B. {stored[0]}"
        )
        wanted = beta
    else:
        notes.append(
            f"Beta {beta} nicht nötig: keine Änderung an Speicher oder Lebenszyklus"
        )
        wanted = ""
    return Scope(vm=bool(on_router), beta=wanted, notes=tuple(notes))


def last_release_tag(tags: Mapping[str, str], head: str) -> str:
    """Return the highest version tag among ``tags`` that is not on ``head``.

    ``tags`` are the version tags reachable from the commit, {name: commit}.
    A tag on the commit itself is the release being made, so the comparison
    reaches back to the release before it.
    """
    older = {
        tuple(int(part) for part in match.groups()): name
        for name, commit in tags.items()
        if commit != head and (match := _TAG.fullmatch(name))
    }
    if not older:
        raise GateError(
            "Kein früheres Release gefunden, mit dem verglichen werden kann."
        )
    return older[max(older)]


# --- verdict: did every required check succeed? ------------------------------


def verdict(needs: Any) -> list[str]:
    """Return the reasons that block the release; empty means all checks passed."""
    if not isinstance(needs, dict):
        return ["Die Ergebnisse der Prüfungen sind unlesbar."]
    problems: list[str] = []

    def result(job: str) -> str | None:
        entry = needs.get(job)
        return entry.get("result") if isinstance(entry, dict) else None

    for job in REQUIRED_JOBS:
        got = result(job)
        if got is None:
            problems.append(f"Pflichtprüfung „{job}“ fehlt.")
        elif got != "success":
            problems.append(f"Pflichtprüfung „{job}“: {got}, nicht bestanden.")

    outputs = (needs.get("scope") or {}).get("outputs")
    outputs = outputs if isinstance(outputs, dict) else {}
    vm, beta = outputs.get("vm"), outputs.get("beta")
    wanted: dict[str, bool | None] = {
        "vm": {"true": True, "false": False}.get(vm) if isinstance(vm, str) else None,
        "beta": (
            None
            if not isinstance(beta, str)
            else False
            if beta == ""
            else True
            if _HA_VERSION.fullmatch(beta)
            else None
        ),
    }
    if result("scope") == "success":
        for job, flag in wanted.items():
            if flag is None:
                problems.append(
                    f"Unklar, ob die Prüfung „{job}“ nötig ist (Angabe: {outputs.get(job)!r})."
                )
    for job in CONDITIONAL_JOBS:
        got = result(job)
        if got is None:
            problems.append(f"Prüfung „{job}“ fehlt.")
        elif wanted[job] is True and got != "success":
            problems.append(f"Prüfung „{job}“ ist nötig: {got}, nicht bestanden.")
        elif wanted[job] is False and got not in ("skipped", "success"):
            problems.append(f"Prüfung „{job}“: {got}.")
    return problems


# --- publish: release exactly the checked commit -----------------------------

# How the existing tag of this version relates to the commit.
TAG_MISSING = "missing"
TAG_HERE = "here"  # points at this commit
TAG_OLDER = "older"  # points at an ancestor: this version is out already
TAG_NEWER = "newer"  # points at a descendant: a later run released it
TAG_ELSEWHERE = "elsewhere"  # neither: a conflict

RELEASE = "release"  # create tag and release on the commit
RELEASE_FOR_TAG = "release-for-tag"  # the tag is there, only the release is missing
NOTHING = "nothing"
BLOCKED = "blocked"


@dataclass(frozen=True)
class Facts:
    """What the release step knows.  ``None`` means: could not be found out."""

    event: str | None
    ref: str | None
    repository: str | None
    sha: str | None  # the commit of the event
    head: str | None  # the commit that is checked out
    checked_sha: str | None  # the commit the gate job passed
    main_head: str | None  # where the release branch points now
    version: str | None  # from the manifest of the checked-out commit
    tag: str | None  # TAG_* for "v<version>"
    release_exists: bool | None


@dataclass(frozen=True)
class Decision:
    action: str
    reason: str
    warnings: tuple[str, ...] = field(default=())


def decide(facts: Facts) -> Decision:
    """Return what the release step does.  Pure: no git, no network."""

    def blocked(reason: str) -> Decision:
        return Decision(BLOCKED, reason)

    if facts.repository != REPOSITORY:
        return blocked(
            f"Releases gibt es nur in {REPOSITORY}, nicht in {facts.repository}."
        )
    if facts.event not in RELEASE_EVENTS:
        return blocked(f"Das Ereignis „{facts.event}“ darf nichts veröffentlichen.")
    if facts.ref != RELEASE_REF:
        return blocked(
            f"Veröffentlicht wird nur von {RELEASE_REF}, nicht von {facts.ref}."
        )
    sha = facts.sha
    if not (isinstance(sha, str) and _SHA.fullmatch(sha)):
        return blocked("Der Stand des Ereignisses ist unbekannt.")
    if facts.checked_sha != sha:
        return blocked(
            f"Die Prüfungen gehören zu {facts.checked_sha}, veröffentlicht würde {sha}."
        )
    if facts.head != sha:
        return blocked(f"Ausgecheckt ist {facts.head}, geprüft wurde {sha}.")
    version = facts.version
    if not (isinstance(version, str) and _VERSION.fullmatch(version)):
        return blocked(f"Die Version im Manifest ist unlesbar: {version!r}")
    tag = f"v{version}"
    if facts.tag is None:
        return blocked(f"Ob es den Tag {tag} schon gibt, ließ sich nicht klären.")

    if facts.tag == TAG_MISSING:
        if facts.main_head is None:
            return blocked(f"Der jetzige Stand von {RELEASE_REF} ist unbekannt.")
        if facts.main_head != sha:
            return Decision(
                NOTHING,
                f"{RELEASE_REF} steht inzwischen auf {facts.main_head}. Dieser ältere "
                f"Lauf veröffentlicht {tag} nicht; das entscheidet der Lauf des neueren Stands.",
            )
        return Decision(
            RELEASE, f"{tag} wird auf dem geprüften Stand {sha} veröffentlicht."
        )

    if facts.tag == TAG_ELSEWHERE:
        return blocked(
            f"Konflikt: Der Tag {tag} zeigt auf einen Stand, der nicht zu {sha} gehört. "
            "Der Tag bleibt, wie er ist."
        )
    if facts.tag == TAG_NEWER:
        return Decision(
            NOTHING, f"{tag} ist schon von einem neueren Stand veröffentlicht worden."
        )
    if facts.tag not in (TAG_HERE, TAG_OLDER):
        return blocked(f"Unbekannte Lage des Tags {tag}: {facts.tag!r}")
    if facts.release_exists is None:
        return blocked(f"Ob es das Release {tag} schon gibt, ließ sich nicht klären.")
    if facts.tag == TAG_HERE:
        if facts.release_exists:
            return Decision(
                NOTHING, f"{tag} ist für genau diesen Stand schon veröffentlicht."
            )
        return Decision(
            RELEASE_FOR_TAG,
            f"Der Tag {tag} zeigt schon auf diesen Stand, das Release fehlt und wird angelegt.",
        )
    # TAG_OLDER: the usual push without a new version
    if facts.release_exists:
        return Decision(NOTHING, f"Keine neue Version: {tag} ist schon veröffentlicht.")
    return Decision(
        NOTHING,
        f"Keine neue Version: Der Tag {tag} liegt auf einem älteren Stand.",
        warnings=(
            (
                f"Zum Tag {tag} fehlt das Release. Dieser Lauf legt es nicht an, "
                "weil der Tag nicht auf den geprüften Stand zeigt."
            ),
        ),
    )


def changelog_section(text: str, version: str) -> str:
    """Return the lines of ``## [version]`` up to the next ``## [`` heading."""
    lines: list[str] = []
    found = False
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        if line.startswith("## ["):
            if found:
                break
            found = line.startswith(f"## [{version}]")
            continue
        if found:
            lines.append(line)
    body = "\n".join(lines).strip("\n")
    return body + "\n" if body.strip() else ""


def release_command(decision: Decision, tag: str, sha: str, notes: Path) -> list[str]:
    """Return the one gh call that creates the release."""
    command = [
        "gh",
        "release",
        "create",
        tag,
        "--title",
        tag,
        "--notes-file",
        str(notes),
    ]
    if decision.action == RELEASE:
        # The commit, never a branch name: the branch may have moved on.
        return [*command, "--target", sha]
    if decision.action == RELEASE_FOR_TAG:
        return [*command, "--verify-tag"]
    raise GateError(f"Für „{decision.action}“ wird nichts angelegt.")


# --- collecting the facts (git, gh) ------------------------------------------

Runner = Callable[[Sequence[str]], "subprocess.CompletedProcess[str]"]


def _run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command), cwd=ROOT, capture_output=True, text=True, check=False
    )


def _git(run: Runner, *args: str) -> str | None:
    done = run(["git", *args])
    return done.stdout.strip() if done.returncode == 0 else None


def remote_ref(run: Runner, ref: str) -> tuple[bool, str | None]:
    """Return (lookup worked, commit of the ref on origin or None)."""
    done = run(["git", "ls-remote", "origin", ref, f"{ref}^{{}}"])
    if done.returncode != 0:
        return False, None
    found: dict[str, str] = {}
    for line in done.stdout.splitlines():
        commit, _, name = line.partition("\t")
        found[name.strip()] = commit.strip()
    # An annotated tag lists its commit as "<ref>^{}".
    return True, found.get(f"{ref}^{{}}") or found.get(ref)


def tag_state(run: Runner, tag: str, sha: str) -> str | None:
    """Return TAG_* for the tag on origin, None when the lookup failed."""
    worked, commit = remote_ref(run, f"refs/tags/{tag}")
    if not worked:
        return None
    if commit is None:
        return TAG_MISSING
    if commit == sha:
        return TAG_HERE
    if run(["git", "cat-file", "-e", f"{commit}^{{commit}}"]).returncode != 0:
        return TAG_ELSEWHERE  # not in the history of this checkout
    if run(["git", "merge-base", "--is-ancestor", commit, sha]).returncode == 0:
        return TAG_OLDER
    if run(["git", "merge-base", "--is-ancestor", sha, commit]).returncode == 0:
        return TAG_NEWER
    return TAG_ELSEWHERE


def release_state(run: Runner, repository: str, tag: str) -> bool | None:
    """Return whether the release exists, None when that stayed unclear."""
    done = run(["gh", "api", f"repos/{repository}/releases/tags/{tag}", "--silent"])
    if done.returncode == 0:
        return True
    if "HTTP 404" in done.stderr:
        return False
    return None


def read_version(root: Path) -> str | None:
    try:
        value = json.loads((root / MANIFEST).read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return value if isinstance(value, str) else None


def collect(
    env: Mapping[str, str], run: Runner, root: Path, release_exists: bool | None
) -> Facts:
    """Gather the facts.  ``release_exists`` is given in a dry run (no gh)."""
    sha = env.get("GITHUB_SHA")
    version = read_version(root)
    tag = None
    exists = release_exists
    if sha and _SHA.fullmatch(sha) and version and _VERSION.fullmatch(version):
        tag = tag_state(run, f"v{version}", sha)
        if tag in (TAG_HERE, TAG_OLDER) and exists is None:
            exists = release_state(run, env.get("GITHUB_REPOSITORY", ""), f"v{version}")
    return Facts(
        event=env.get("GITHUB_EVENT_NAME"),
        ref=env.get("GITHUB_REF"),
        repository=env.get("GITHUB_REPOSITORY"),
        sha=sha,
        head=_git(run, "rev-parse", "HEAD"),
        checked_sha=env.get("CHECKED_SHA"),
        main_head=remote_ref(run, RELEASE_REF)[1],
        version=version,
        tag=tag,
        release_exists=exists,
    )


# --- commands ----------------------------------------------------------------


def _output(env: Mapping[str, str], **values: str) -> None:
    """Hand values to later steps and print them."""
    for key, value in values.items():
        if "\n" in value:
            raise GateError(f"Mehrzeiliger Wert für {key}")
        print(f"{key}={value}")
    if target := env.get("GITHUB_OUTPUT"):
        with open(target, "a", encoding="utf-8") as handle:
            handle.writelines(f"{key}={value}\n" for key, value in values.items())


def _summary(env: Mapping[str, str], lines: Sequence[str]) -> None:
    if target := env.get("GITHUB_STEP_SUMMARY"):
        with open(target, "a", encoding="utf-8") as handle:
            handle.writelines(f"- {line}\n" for line in lines)


def cmd_scope(env: Mapping[str, str], run: Runner = _run, root: Path = ROOT) -> int:
    head = _git(run, "rev-parse", "HEAD")
    listed = _git(
        run, "for-each-ref", "--merged", "HEAD",
        "--format=%(refname:short) %(*objectname) %(objectname)", "refs/tags/v*",
    )  # fmt: skip
    if head is None or listed is None:
        raise GateError("Die Tags dieses Stands ließen sich nicht lesen.")
    tags: dict[str, str] = {}
    for line in listed.splitlines():
        parts = line.split()
        # annotated tag: "<name> <commit> <tag object>", plain: "<name> <commit>"
        tags[parts[0]] = parts[1]
    base = last_release_tag(tags, head)
    diff = _git(run, "diff", "--name-only", "--no-renames", base, "HEAD")
    if diff is None:
        raise GateError(f"Der Vergleich mit {base} ist gescheitert.")
    changed = [line for line in diff.splitlines() if line]
    try:
        versions = json.loads(env.get("HA_VERSIONS", ""))
    except ValueError as err:
        raise GateError("Die Liste der Home-Assistant-Versionen fehlt.") from err

    def read(path: str) -> str | None:
        try:
            return (root / path).read_text(encoding="utf-8")
        except OSError:
            return None

    found = scope(changed, versions, read)
    notes = [f"Verglichen mit {base}: {len(changed)} geänderte Datei(en)", *found.notes]
    for note in notes:
        print(note)
    _summary(env, notes)
    _output(env, base=base, vm="true" if found.vm else "false", beta=found.beta)
    return 0


def cmd_verdict(env: Mapping[str, str]) -> int:
    try:
        needs = json.loads(env.get("NEEDS", ""))
    except ValueError:
        needs = None
    problems = verdict(needs)
    if problems:
        for problem in problems:
            print(f"::error::{problem}")
        _summary(env, ["**Kein Release.**", *problems])
        return 1
    print("Alle nötigen Prüfungen dieses Stands sind bestanden.")
    _summary(env, ["Alle nötigen Prüfungen dieses Stands sind bestanden."])
    return 0


def cmd_publish(
    env: Mapping[str, str],
    *,
    dry_run: bool,
    release_exists: bool | None = None,
    run: Runner = _run,
    root: Path = ROOT,
) -> int:
    facts = collect(env, run, root, release_exists if dry_run else None)
    decision = decide(facts)
    for warning in decision.warnings:
        print(f"::warning::{warning}")
    if decision.action == BLOCKED:
        print(f"::error::{decision.reason}")
        _summary(env, ["**Kein Release.**", decision.reason])
        return 1
    print(decision.reason)
    _summary(env, [decision.reason, *decision.warnings])
    if decision.action == NOTHING:
        return 0

    assert facts.version and facts.sha  # decide() checked both
    tag = f"v{facts.version}"
    notes_text = ""
    try:
        notes_text = changelog_section(
            (root / "CHANGELOG.md").read_text(encoding="utf-8"), facts.version
        )
    except OSError:
        pass
    if not notes_text:
        print(f"::warning::Kein Abschnitt für {tag} in CHANGELOG.md, Standardtext")
        notes_text = f"Version {tag} — siehe CHANGELOG.md\n"
    folder = Path(env.get("RUNNER_TEMP") or tempfile.gettempdir())
    notes = folder / "release-notes.md"
    notes.write_text(notes_text, encoding="utf-8")
    command = release_command(decision, tag, facts.sha, notes)
    if dry_run:
        print("Probelauf, nichts wird angelegt:", " ".join(command))
        return 0
    done = run(command)
    sys.stdout.write(done.stdout)
    if done.returncode != 0:
        print(
            f"::error::Das Release {tag} ließ sich nicht anlegen: {done.stderr.strip()}"
        )
        return 1
    worked, commit = remote_ref(run, f"refs/tags/{tag}")
    if not worked or commit != facts.sha:
        print(f"::error::Der Tag {tag} zeigt auf {commit}, erwartet war {facts.sha}.")
        return 1
    print(f"{tag} zeigt auf {facts.sha}.")
    return 0


def test_ran(junit: Path, name: str) -> list[str]:
    """Return why ``name`` does not count as run and passed; empty when it does."""
    try:
        cases = [c for c in ET.parse(junit).iter("testcase") if c.get("name") == name]
    except (OSError, ET.ParseError) as err:
        return [f"Das Testergebnis {junit} ist unlesbar: {err}"]
    if not cases:
        return [f"Der Test {name} ist nicht gelaufen."]
    problems = []
    for case in cases:
        for kind in ("skipped", "failure", "error"):
            if case.find(kind) is not None:
                problems.append(f"Der Test {name} zählt nicht als bestanden: {kind}.")
    return problems


def main(
    argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None
) -> int:
    env = os.environ if env is None else env
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("scope")
    sub.add_parser("verdict")
    publish = sub.add_parser("publish")
    publish.add_argument("--dry-run", action="store_true")
    publish.add_argument(
        "--release-exists", choices=("yes", "no"),
        help="only with --dry-run: assume the release exists or not (no gh call)",
    )  # fmt: skip
    ran = sub.add_parser("ran")
    ran.add_argument("--junit", type=Path, required=True)
    ran.add_argument("--test", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "scope":
            return cmd_scope(env)
        if args.command == "verdict":
            return cmd_verdict(env)
        if args.command == "publish":
            if args.release_exists and not args.dry_run:
                parser.error("--release-exists gilt nur mit --dry-run")
            known = {"yes": True, "no": False, None: None}[args.release_exists]
            return cmd_publish(env, dry_run=args.dry_run, release_exists=known)
        problems = test_ran(args.junit, args.test)
        for problem in problems:
            print(f"::error::{problem}")
        return 1 if problems else 0
    except GateError as err:
        print(f"::error::{err}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
