"""Is the OpenWrt release of a router outdated? Pure logic, no I/O.

Input: ``system board`` facts the integration already polls, the version
list of openwrt.org and, per release, the list of devices with an official
image. Output: one :class:`Verdict` per router.

The rule is to say "unknown" whenever the answer is not proven: snapshots,
own builds, other distributions, a device missing from the official list, a
version newer than the source knows, or a source without a fresh answer.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

STATUS_CURRENT: Final = "current"
STATUS_OUTDATED: Final = "outdated"
STATUS_UNKNOWN: Final = "unknown"

REASON_NO_ROUTER_DATA: Final = "no_router_data"
REASON_SNAPSHOT: Final = "snapshot"
REASON_CUSTOM_BUILD: Final = "custom_build"
REASON_VERSION_UNCLEAR: Final = "version_unclear"
REASON_SOURCE_UNAVAILABLE: Final = "source_unavailable"
REASON_NEWER_THAN_SOURCE: Final = "newer_than_source"
REASON_DEVICE_NOT_LISTED: Final = "device_not_listed"

# "24.10.4" or "25.12.0-rc1", nothing before or after it.
_VERSION_RE: Final = re.compile(r"(\d{2})\.(\d{2})\.(\d{1,3})(?:-rc(\d{1,3}))?")
# "r28427-6df0e3d02a"; local commits give "r28427+3-…".
_REVISION_RE: Final = re.compile(r"r\d+-[0-9a-f]+")
_FINAL: Final = 1000  # a final release sorts after its release candidates
_GENERIC: Final = "generic"

type Version = tuple[int, int, int, int]
# target -> ids of the devices with an official image
type Devices = Mapping[str, frozenset[str]]


def parse_version(text: Any) -> Version | None:
    """Sortable form of a numbered release; None for everything else."""
    match = _VERSION_RE.fullmatch(text.strip()) if isinstance(text, str) else None
    if match is None:
        return None
    year, month, patch, rc = match.groups()
    return (int(year), int(month), int(patch), int(rc) if rc else _FINAL)


@dataclass(frozen=True, slots=True)
class ReleaseIndex:
    """The final releases that count: newest per maintained series."""

    stable: str
    oldstable: str | None = None

    @property
    def maintained(self) -> tuple[str, ...]:
        """Newest release of each maintained series, newest series first."""
        return (self.stable, self.oldstable) if self.oldstable else (self.stable,)


def parse_index(payload: Any) -> ReleaseIndex | None:
    """Read ``.versions.json``; None if it does not name a final release."""
    if not isinstance(payload, dict):
        return None
    stable, oldstable = payload.get("stable_version"), payload.get("oldstable_version")
    new, old = parse_version(stable), parse_version(oldstable)
    if new is None or new[3] != _FINAL:
        return None
    if old is None or old[3] != _FINAL or old[:2] >= new[:2]:
        return ReleaseIndex(stable.strip())
    return ReleaseIndex(stable.strip(), oldstable.strip())


def parse_devices(payload: Any) -> dict[str, frozenset[str]] | None:
    """Read ``.overview.json`` of one release; None if it lists no device."""
    profiles = payload.get("profiles") if isinstance(payload, dict) else None
    if not isinstance(profiles, list):
        return None
    found: dict[str, set[str]] = {}
    for item in profiles:
        if not isinstance(item, dict):
            continue
        profile, target = item.get("id"), item.get("target")
        if isinstance(profile, str) and isinstance(target, str):
            found.setdefault(target, set()).add(profile)
    return {target: frozenset(ids) for target, ids in found.items()} or None


@dataclass(frozen=True, slots=True)
class RouterFacts:
    """What ``system board`` says about the installed firmware."""

    version: str | None = None
    revision: str | None = None
    distribution: str | None = None
    target: str | None = None
    board: str | None = None

    @classmethod
    def from_router_info(cls, info: Any) -> RouterFacts:
        """Read the coordinator's ``router_info``."""
        info = info if isinstance(info, Mapping) else {}
        release = info.get("release")
        release = release if isinstance(release, Mapping) else {}

        def text(value: Any) -> str | None:
            return (value.strip() or None) if isinstance(value, str) else None

        return cls(
            version=text(release.get("version")),
            revision=text(release.get("revision")),
            distribution=text(release.get("distribution")),
            target=text(release.get("target")),
            board=text(info.get("board_name")),
        )

    def unclear(self) -> str | None:
        """Why the installed version cannot be compared; None if it can."""
        if self.version is None:
            return REASON_NO_ROUTER_DATA
        if "SNAPSHOT" in self.version.upper():
            return REASON_SNAPSHOT
        if self.distribution is not None and self.distribution != "OpenWrt":
            return REASON_CUSTOM_BUILD
        if parse_version(self.version) is None:
            return REASON_VERSION_UNCLEAR
        if self.distribution is None or self.revision is None:
            return REASON_VERSION_UNCLEAR
        if _REVISION_RE.fullmatch(self.revision) is None:
            return REASON_CUSTOM_BUILD
        return None


def has_image(facts: RouterFacts, devices: Devices) -> bool:
    """True if the release has an official image for exactly this device.

    The profile id is the board name with "_" for ",". Targets with the
    single profile "generic" (x86, armsr) serve every board of the target.
    """
    ids = devices.get(facts.target or "")
    if not ids:
        return False
    if ids == {_GENERIC}:
        return True
    return facts.board is not None and facts.board.replace(",", "_") in ids


@dataclass(frozen=True, slots=True)
class Verdict:
    """Answer for one router.

    ``latest`` is the release to compare with: the newest of the installed
    series while that series is maintained, else the newest maintained
    release with an image for this device. ``newer_series`` names a newer
    series' release for this device; it does not make the router outdated.
    """

    status: str
    reason: str | None = None
    latest: str | None = None
    series_maintained: bool | None = None
    newer_series: str | None = None


def needed_releases(facts: RouterFacts, index: ReleaseIndex) -> tuple[str, ...]:
    """Releases whose device list :func:`evaluate` reads for this router."""
    installed = parse_version(facts.version)
    if facts.unclear() is not None or installed is None:
        return ()
    return tuple(
        release
        for release in index.maintained
        if (version := parse_version(release)) is not None and version > installed
    )


def evaluate(
    facts: RouterFacts,
    index: ReleaseIndex | None,
    devices: Mapping[str, Devices],
) -> Verdict:
    """Judge one router; ``devices`` maps a release to its device list."""
    if (reason := facts.unclear()) is not None:
        return Verdict(STATUS_UNKNOWN, reason)
    if index is None:
        return Verdict(STATUS_UNKNOWN, REASON_SOURCE_UNAVAILABLE)
    installed = parse_version(facts.version)
    stable = parse_version(index.stable)
    assert installed is not None and stable is not None  # checked above
    own = next(
        (r for r in index.maintained if (parse_version(r) or ())[:2] == installed[:2]),
        None,
    )
    if own is None and installed > stable:
        return Verdict(STATUS_UNKNOWN, REASON_NEWER_THAN_SOURCE)
    maintained = own is not None

    def image(release: str) -> bool | None:
        listed = devices.get(release)
        return None if listed is None else has_image(facts, listed)

    newer = None
    if own is not None and own != index.stable and image(index.stable):
        newer = index.stable
    if own is not None:
        own_version = parse_version(own)
        assert own_version is not None
        if installed > own_version:
            return Verdict(
                STATUS_UNKNOWN, REASON_NEWER_THAN_SOURCE, series_maintained=True
            )
        if installed == own_version:
            return Verdict(
                STATUS_CURRENT, latest=own, series_maintained=True, newer_series=newer
            )
        candidates: tuple[str, ...] = (own,)
    else:
        candidates = needed_releases(facts, index)
    unread = False
    for release in candidates:
        listed = image(release)
        if listed:
            return Verdict(
                STATUS_OUTDATED,
                latest=release,
                series_maintained=maintained,
                newer_series=newer,
            )
        unread = unread or listed is None
    return Verdict(
        STATUS_UNKNOWN,
        REASON_SOURCE_UNAVAILABLE if unread else REASON_DEVICE_NOT_LISTED,
        series_maintained=maintained,
        newer_series=newer,
    )


def changelog_url(release: str | None) -> str | None:
    """Official change list of a final release."""
    version = parse_version(release)
    if version is None or version[3] != _FINAL:
        return None
    series = f"{version[0]:02d}.{version[1]:02d}"
    return f"https://openwrt.org/releases/{series}/changelog-{series}.{version[2]}"
