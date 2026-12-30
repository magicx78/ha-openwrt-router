"""Master router, package P1: the pure logic (plan 2026-12-01-master-router).

One router entry is made the *master* in its options; it names *follower*
router entries and the Wi-Fi networks (SSIDs) that follow. Switching such a
network at the master switches the same network on the followers. This
module holds everything that needs no Home Assistant and no router:

* :class:`MasterConfig` - the master's options, read defensively;
* :func:`follow_groups` - the effective master -> followers map of the fleet
  (several masters, no chains: a master never follows, a follower follows
  at most one master);
* :func:`ap_networks` / :func:`uplink_ssids` - the AP networks of one router
  and the SSIDs any router uses as its own uplink (STA, mesh), both from
  coordinator data the poll already has (no router call);
* :func:`match_targets` / :func:`plan_follower` - which follower networks a
  master change means (SSID, band-exact where the master has the band too,
  SSID-wide otherwise) and what to do there;
* :func:`selectable_followers` / :func:`validate_master_setup` - the choices
  and the checks of the options dialog (P3) and of the runtime.

Owner decisions F1-F10 (2026-12-01): free choice of the master's networks
(guest preselected), router-side changes passed on (poll edge), catch-up
after a return (at most 24 h old), a self-clearing repair issue, followers
may be switched by hand, an "align once now" box (off by default), no new
entity, followers one after the other with a pause, several masters but no
chains, SSID matching band-exact where the master has the band.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from .const import (
    OPTION_FOLLOW_CATCH_UP,
    OPTION_FOLLOW_FOLLOWERS,
    OPTION_FOLLOW_MASTER_ENABLED,
    OPTION_FOLLOW_NETWORKS,
    RADIO_KEY_BAND,
    RADIO_KEY_ENABLED,
    RADIO_KEY_IFNAME,
    RADIO_KEY_IS_GUEST,
    RADIO_KEY_MODE,
    RADIO_KEY_NETWORK_ENABLED,
    RADIO_KEY_RADIO_OFF,
    RADIO_KEY_SSID,
    RADIO_KEY_UCI_SECTION,
)

_LOGGER = logging.getLogger(__name__)

# Interface modes that serve clients. A network follows only when one of
# these is positively known (UCI "ap", netifd "ap", iwinfo "Master"); no
# mode at all or anything else (sta, client, wds-sta, mesh, adhoc, monitor,
# ...) is never switched: switching a router's own uplink would cut it off
# from Home Assistant. In doubt, a network is left out (review 2026-12-02).
AP_MODES = frozenset({"master", "ap"})


class FollowResult(StrEnum):
    """What one master change did on one follower (for one network)."""

    OK = "ok"  # switched
    UNCHANGED = "unchanged"  # already in the master's state, no router call
    OFFLINE = "offline"  # not loaded or its last poll failed; caught up later
    NOT_PRESENT = "not_present"  # the follower has no such network (no error)
    NOT_SWITCHABLE = "not_switchable"  # found, but no UCI section (iwinfo path)
    REFUSED_BUSY = "refused_busy"  # a Self-Healing repair holds its lock
    FAILED = "failed"  # the router call raised, timed out or was not accepted
    PENDING = "pending"  # queued, not run yet


# Results that keep the master's repair issue open (F4). NOT_PRESENT is
# not a fault: a router without the guest network has nothing to follow.
ISSUE_RESULTS = frozenset(
    {
        FollowResult.OFFLINE,
        FollowResult.NOT_SWITCHABLE,
        FollowResult.REFUSED_BUSY,
        FollowResult.FAILED,
    }
)
# Results after which the follower is caught up on its next good poll (F3).
CATCH_UP_RESULTS = frozenset(
    {FollowResult.OFFLINE, FollowResult.REFUSED_BUSY, FollowResult.FAILED}
)


class SyncState(StrEnum):
    """The read-only comparison of a follower with the master (no router call)."""

    IN_SYNC = "in_sync"
    DIFFERS = "differs"  # allowed (F5: switched by hand); shown, no issue
    NOT_PRESENT = "not_present"
    NOT_SWITCHABLE = "not_switchable"
    OFFLINE = "offline"


# --- options ---------------------------------------------------------------------


def _str_tuple(value: Any) -> tuple[str, ...]:
    """A list of non-empty strings, order kept, duplicates dropped."""
    if not isinstance(value, (list, tuple)):
        return ()
    seen: dict[str, None] = {}
    for item in value:
        if isinstance(item, str) and item and item not in seen:
            seen[item] = None
    return tuple(seen)


@dataclass(frozen=True)
class MasterConfig:
    """The master options of one router entry (only the master's are stored)."""

    enabled: bool = False
    followers: tuple[str, ...] = ()
    networks: tuple[str, ...] = ()
    catch_up: bool = True

    @property
    def active(self) -> bool:
        """On, with at least one follower and one network."""
        return self.enabled and bool(self.followers) and bool(self.networks)


def master_config(options: Any) -> MasterConfig:
    """Read the master options; anything that is not a mapping means off.

    Only a real ``True`` switches the feature on (a mock or a string never
    does), so a router whose options lack the keys behaves as in 1.54.0.
    """
    if not isinstance(options, Mapping):
        return MasterConfig()
    catch_up = options.get(OPTION_FOLLOW_CATCH_UP, True)
    return MasterConfig(
        enabled=options.get(OPTION_FOLLOW_MASTER_ENABLED) is True,
        followers=_str_tuple(options.get(OPTION_FOLLOW_FOLLOWERS)),
        networks=_str_tuple(options.get(OPTION_FOLLOW_NETWORKS)),
        catch_up=catch_up is not False,
    )


@dataclass(frozen=True)
class FollowGroups:
    """The effective master -> followers map of the fleet."""

    followers: Mapping[str, tuple[str, ...]]
    # follower -> its master (each follower has at most one)
    master_of: Mapping[str, str]
    # (master, follower) pairs dropped at runtime, for one log line each
    dropped: tuple[tuple[str, str, str], ...] = ()

    def is_master(self, entry_id: str) -> bool:
        return entry_id in self.followers


def follow_groups(
    configs: Mapping[str, MasterConfig], routers: Iterable[str] | None = None
) -> FollowGroups:
    """Resolve the configured masters into chains-free groups (F9).

    ``configs`` holds the master options of every router entry. Rules, the
    same ones the dialog enforces, checked again here for options written by
    hand or by an older dialog:

    * only active masters count (on, with followers and networks);
    * a master never follows: an active master listed as follower is dropped
      (``"is_master"``), so there are no chains and no loops;
    * the master itself is never its own follower (``"self"``);
    * a follower claimed by two active masters follows neither
      (``"claimed_twice"``): no two masters fight over one router;
    * with ``routers`` given, ids that are not router entries (a removed
      router, a managed switch) are dropped (``"unknown"``).
    """
    known = set(routers) if routers is not None else None
    masters = {mid: cfg for mid, cfg in configs.items() if cfg.active}
    dropped: list[tuple[str, str, str]] = []
    claims: dict[str, list[str]] = {}
    for mid in sorted(masters):
        for fid in masters[mid].followers:
            if fid == mid:
                dropped.append((mid, fid, "self"))
            elif fid in masters:
                dropped.append((mid, fid, "is_master"))
            elif known is not None and fid not in known:
                dropped.append((mid, fid, "unknown"))
            else:
                claims.setdefault(fid, []).append(mid)
    twice = {fid for fid, mids in claims.items() if len(mids) > 1}
    for fid in sorted(twice):
        dropped.extend((mid, fid, "claimed_twice") for mid in claims[fid])
    followers = {
        mid: tuple(
            fid
            for fid in cfg.followers
            if fid in claims and fid not in twice and claims[fid] == [mid]
        )
        for mid, cfg in masters.items()
    }
    followers = {mid: fids for mid, fids in followers.items() if fids}
    master_of = {fid: mid for mid, fids in followers.items() for fid in fids}
    return FollowGroups(
        followers=followers, master_of=master_of, dropped=tuple(dropped)
    )


# --- networks of one router ------------------------------------------------------


@dataclass(frozen=True)
class WifiNet:
    """One Wi-Fi network (wifi-iface) of a router, as its switch sees it."""

    uci_section: str
    ifname: str
    ssid: str
    band: str
    enabled: bool  # the network's own setting, also while its radio is off
    is_guest: bool = False
    radio_off: bool = False

    @property
    def transmits(self) -> bool:
        """What people see: on, and its radio is on too."""
        return self.enabled and not self.radio_off

    @property
    def switchable(self) -> bool:
        """``set_wifi_state`` needs the UCI section (the switch does too)."""
        return bool(self.uci_section)


def _mode(value: Any) -> str:
    return str(value or "").strip().lower()


def network_enabled(radio: Mapping[str, Any]) -> bool:
    """The network's own setting, whether or not its radio is switched off.

    Routers are compared and switched by this one: a radio switched off on
    one router is no reason to switch networks off on the others.
    """
    if radio.get(RADIO_KEY_RADIO_OFF):
        return bool(radio.get(RADIO_KEY_NETWORK_ENABLED, False))
    return bool(radio.get(RADIO_KEY_ENABLED, False))


def ap_networks(
    wifi_radios: Iterable[Any],
    ap_interfaces: Iterable[Any] = (),
    sta_interfaces: Iterable[Any] = (),
) -> list[WifiNet]:
    """The client-serving networks of one router, from its last poll.

    ``wifi_radios`` are what the Wi-Fi switches show. Their mode comes, best
    source first, from the radio itself (``network.wireless`` and iwinfo
    paths), from the AP interface with the same UCI section (``uci get
    wireless``, polled anyway) or from the STA list (UCI fallback: the
    section name). Only a positively known AP mode counts: STA, mesh and
    other non-AP interfaces and networks without any known mode are left
    out, so the master never switches a router's uplink - also with WiFi RF
    on (kernel names in the STA list), with a disabled STA or mesh section
    (the UCI fallback skips it) or after a failed STA read (an empty list).
    """
    mode_of_section: dict[str, str] = {}
    for iface in ap_interfaces or ():
        if isinstance(iface, Mapping):
            section = iface.get(RADIO_KEY_UCI_SECTION)
            if isinstance(section, str) and section and RADIO_KEY_MODE in iface:
                mode_of_section[section] = _mode(iface.get(RADIO_KEY_MODE))
    sta_names = {
        str(sta.get(RADIO_KEY_IFNAME) or "")
        for sta in sta_interfaces or ()
        if isinstance(sta, Mapping)
    } - {""}
    nets: list[WifiNet] = []
    for radio in wifi_radios or ():
        if not isinstance(radio, Mapping):
            continue
        section = str(radio.get(RADIO_KEY_UCI_SECTION) or "")
        ifname = str(radio.get(RADIO_KEY_IFNAME) or "")
        if not section and not ifname:
            continue  # no switch either
        mode = _mode(radio.get(RADIO_KEY_MODE))
        if not mode and section:
            mode = mode_of_section.get(section, "")
        if mode not in AP_MODES:
            continue  # sta, mesh, ... or unknown: never switched
        if (section and section in sta_names) or (ifname and ifname in sta_names):
            continue
        nets.append(
            WifiNet(
                uci_section=section,
                ifname=ifname,
                ssid=str(radio.get(RADIO_KEY_SSID) or ""),
                band=str(radio.get(RADIO_KEY_BAND) or ""),
                enabled=network_enabled(radio),
                is_guest=bool(radio.get(RADIO_KEY_IS_GUEST, False)),
                radio_off=bool(radio.get(RADIO_KEY_RADIO_OFF, False)),
            )
        )
    return nets


def uplink_ssids(
    wifi_radios: Iterable[Any] = (),
    ap_interfaces: Iterable[Any] = (),
    sta_interfaces: Iterable[Any] = (),
) -> set[str]:
    """SSIDs this router uses for its own uplink (STA, mesh) - AK6.

    Such a network must never follow: switching it off at the master would
    cut the router that hangs on it off from Home Assistant.
    """
    out: set[str] = set()
    for sta in sta_interfaces or ():
        if isinstance(sta, Mapping) and sta.get(RADIO_KEY_SSID):
            out.add(str(sta.get(RADIO_KEY_SSID)))
    for item in (*(wifi_radios or ()), *(ap_interfaces or ())):
        if not isinstance(item, Mapping) or RADIO_KEY_MODE not in item:
            continue
        mode = _mode(item.get(RADIO_KEY_MODE))
        if not mode:
            continue  # unknown is no uplink proof (it is not followed either)
        if mode not in AP_MODES and item.get(RADIO_KEY_SSID):
            out.add(str(item.get(RADIO_KEY_SSID)))
    return out


def networks_of(data: Any) -> list[WifiNet]:
    """:func:`ap_networks` of a coordinator's data object (None -> [])."""
    if data is None:
        return []
    return ap_networks(
        getattr(data, "wifi_radios", None) or (),
        getattr(data, "ap_interfaces", None) or (),
        getattr(data, "sta_interfaces", None) or (),
    )


def uplinks_of(data: Any) -> set[str]:
    """:func:`uplink_ssids` of a coordinator's data object (None -> set())."""
    if data is None:
        return set()
    return uplink_ssids(
        getattr(data, "wifi_radios", None) or (),
        getattr(data, "ap_interfaces", None) or (),
        getattr(data, "sta_interfaces", None) or (),
    )


def master_bands(master_nets: Iterable[WifiNet], ssid: str) -> set[str]:
    """The bands on which the master serves ``ssid``."""
    return {net.band for net in master_nets if net.ssid == ssid}


def match_targets(
    ssid: str, band: str, bands_at_master: set[str], follower_nets: Iterable[WifiNet]
) -> list[WifiNet]:
    """The follower networks a master change of ``ssid`` on ``band`` means (F10).

    Same SSID (exact, case-sensitive like Wi-Fi itself) and either the same
    band or a band on which the master does not have this SSID at all. So
    "guest off" on a master with guest on 2.4 GHz only switches a follower's
    guest on 2.4 and 5 GHz, while "Home 5 GHz off" on a master with Home on
    both bands leaves a follower's Home 2.4 GHz alone.
    """
    return [
        net
        for net in follower_nets
        if net.ssid == ssid and (net.band == band or net.band not in bands_at_master)
    ]


@dataclass(frozen=True)
class FollowerPlan:
    """What one master change means for one follower."""

    result: FollowResult  # PENDING = there is something to switch
    to_switch: tuple[WifiNet, ...] = ()


def plan_follower(
    ssid: str,
    band: str,
    enabled: bool,
    bands_at_master: set[str],
    follower_nets: Sequence[WifiNet],
    *,
    has_any_section: bool = True,
) -> FollowerPlan:
    """Decide for one follower: nothing there, not switchable, done or to do.

    ``has_any_section`` False = the follower's radios carry no UCI section at
    all (iwinfo path): it cannot be switched, and a network that is off is
    not even listed there, so a missing network is reported as not
    switchable instead of not present.
    """
    targets = match_targets(ssid, band, bands_at_master, follower_nets)
    if not targets:
        return FollowerPlan(
            FollowResult.NOT_PRESENT if has_any_section else FollowResult.NOT_SWITCHABLE
        )
    if any(not net.switchable for net in targets):
        return FollowerPlan(FollowResult.NOT_SWITCHABLE)
    to_switch = tuple(net for net in targets if net.enabled != enabled)
    if not to_switch:
        return FollowerPlan(FollowResult.UNCHANGED)
    return FollowerPlan(FollowResult.PENDING, to_switch)


def sync_state(
    ssid: str,
    band: str,
    enabled: bool,
    bands_at_master: set[str],
    follower_nets: Sequence[WifiNet] | None,
    *,
    has_any_section: bool = True,
) -> SyncState:
    """Read-only: does the follower match the master for this network?

    ``follower_nets`` None = the follower has no usable poll (offline).
    """
    if follower_nets is None:
        return SyncState.OFFLINE
    plan = plan_follower(
        ssid,
        band,
        enabled,
        bands_at_master,
        follower_nets,
        has_any_section=has_any_section,
    )
    return {
        FollowResult.NOT_PRESENT: SyncState.NOT_PRESENT,
        FollowResult.NOT_SWITCHABLE: SyncState.NOT_SWITCHABLE,
        FollowResult.UNCHANGED: SyncState.IN_SYNC,
    }.get(plan.result, SyncState.DIFFERS)


def has_any_section(data: Any) -> bool:
    """True when at least one radio of the poll carries a UCI section."""
    radios = getattr(data, "wifi_radios", None) or ()
    return (
        any(isinstance(r, Mapping) and r.get(RADIO_KEY_UCI_SECTION) for r in radios)
        or not radios
    )


# --- the options dialog (P3) -----------------------------------------------------


@dataclass(frozen=True)
class RouterView:
    """What the dialog needs to know about one config entry of the domain."""

    entry_id: str
    is_router: bool = True  # False: a managed SNMP switch
    loaded: bool = True  # False: disabled, ignored, not set up
    config: MasterConfig = MasterConfig()


def selectable_followers(
    master_id: str, entries: Iterable[RouterView], keep: Iterable[str] = ()
) -> list[str]:
    """Entries the master may choose as followers (AK1), in the given order.

    Not offered: the master itself, managed switches, entries that are not
    loaded, other active masters and followers of another active master.
    ``keep`` (the stored followers) stay offered while not loaded: a router
    in setup retry is not dropped from the choice without a word (review
    2026-12-02, finding 7). A deleted entry is gone either way.
    """
    kept = set(keep)
    views = list(entries)
    configs = {v.entry_id: v.config for v in views if v.is_router}
    others = {mid: cfg for mid, cfg in configs.items() if mid != master_id}
    taken = follow_groups(others).master_of
    return [
        v.entry_id
        for v in views
        if v.is_router
        and (v.loaded or v.entry_id in kept)
        and v.entry_id != master_id
        and not v.config.active
        and v.entry_id not in taken
    ]


def default_networks(master_nets: Iterable[WifiNet]) -> list[str]:
    """Preselection of the dialog (F1): the master's guest networks."""
    seen: dict[str, None] = {}
    for net in master_nets:
        if net.is_guest and net.ssid:
            seen.setdefault(net.ssid, None)
    return list(seen)


def offered_networks(master_nets: Iterable[WifiNet]) -> list[str]:
    """The master's SSIDs, in order, once each (F1: free choice)."""
    seen: dict[str, None] = {}
    for net in master_nets:
        if net.ssid:
            seen.setdefault(net.ssid, None)
    return list(seen)


# Error keys of the dialog (strings.json "options.error" in P3).
ERROR_NO_FOLLOWERS = "follow_no_followers"
ERROR_NO_NETWORKS = "follow_no_networks"
ERROR_UPLINK_NETWORK = "follow_uplink_network"
ERROR_MASTER_IS_FOLLOWER = "follow_master_is_follower"
ERROR_FOLLOWER_NOT_SELECTABLE = "follow_follower_not_selectable"


def validate_master_setup(
    master_id: str,
    followers: Sequence[str],
    networks: Sequence[str],
    entries: Iterable[RouterView],
    uplinks: set[str],
    keep: Iterable[str] = (),
) -> dict[str, str]:
    """Check a master setup; ``{field: error_key}`` (empty = fine).

    ``uplinks`` is the union of :func:`uplink_ssids` over the fleet (AK6);
    ``keep`` the stored followers (see :func:`selectable_followers`).
    """
    views = list(entries)
    errors: dict[str, str] = {}
    configs = {v.entry_id: v.config for v in views if v.is_router}
    others = {mid: cfg for mid, cfg in configs.items() if mid != master_id}
    if master_id in follow_groups(others).master_of:
        errors["base"] = ERROR_MASTER_IS_FOLLOWER
    if not followers:
        errors[OPTION_FOLLOW_FOLLOWERS] = ERROR_NO_FOLLOWERS
    elif not set(followers) <= set(selectable_followers(master_id, views, keep)):
        errors[OPTION_FOLLOW_FOLLOWERS] = ERROR_FOLLOWER_NOT_SELECTABLE
    if not networks:
        errors[OPTION_FOLLOW_NETWORKS] = ERROR_NO_NETWORKS
    elif set(networks) & uplinks:
        errors[OPTION_FOLLOW_NETWORKS] = ERROR_UPLINK_NETWORK
    return errors


__all__ = [
    "AP_MODES",
    "CATCH_UP_RESULTS",
    "ERROR_FOLLOWER_NOT_SELECTABLE",
    "ERROR_MASTER_IS_FOLLOWER",
    "ERROR_NO_FOLLOWERS",
    "ERROR_NO_NETWORKS",
    "ERROR_UPLINK_NETWORK",
    "ISSUE_RESULTS",
    "FollowGroups",
    "FollowResult",
    "FollowerPlan",
    "MasterConfig",
    "RouterView",
    "SyncState",
    "WifiNet",
    "ap_networks",
    "default_networks",
    "follow_groups",
    "has_any_section",
    "master_bands",
    "master_config",
    "match_targets",
    "networks_of",
    "offered_networks",
    "plan_follower",
    "selectable_followers",
    "sync_state",
    "uplink_ssids",
    "uplinks_of",
    "validate_master_setup",
]
