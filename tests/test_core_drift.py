"""Own changes in a drift: which ones, their risk, and the kept baseline."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest
from core_test_provider import (
    short_tmp_path,  # noqa: F401 - short tmp_path (Windows path limit)
    start_env,
    stop_env,
)
from core_testkit import ADMIN_ID, FakeDisks, user_actor

from custom_components.openwrt_router import core_drift, heal_guard
from custom_components.openwrt_router.config_manager import _drift_summary
from custom_components.openwrt_router.config_views import drift_view
from custom_components.openwrt_router.core_drift import (
    count_own,
    highest_risk,
    is_own_change,
    own_actions,
)
from custom_components.openwrt_router.core_models import (
    Actor,
    BackupReason,
    ChangeKind,
    ConfigChange,
    CoreEventType,
    DriftAckState,
    RetentionPolicy,
)

ADMIN = user_actor(ADMIN_ID)
SYSTEM = Actor.system()


@pytest.fixture
def disks():
    with FakeDisks().patch() as fake:
        yield fake


def _change(config, section_type, option, after, *, before="x", risk="high", **kw):
    return ConfigChange(
        kind=kw.pop("kind", ChangeKind.MODIFIED),
        config=config,
        section="s1",
        section_type=section_type,
        option=option,
        before=before,
        after=after,
        risk=risk,
        **kw,
    )


def _event(action, result="ok"):
    return SimpleNamespace(
        type=core_drift.EVENT_OWN_WRITE,
        data={"action": action, "target": "wifi", "result": result},
    )


DISABLED = _change("wireless", "wifi-iface", "disabled", "1")
ENABLED = _change("wireless", "wifi-iface", "disabled", "0")
WIDTH = _change("wireless", "wifi-device", "htmode", "HE80", risk="medium")
PEER = _change("network", "wireguard_wg0", None, {"type": "x"}, before=None)


def test_codes_match_the_guard():
    """The core names the guard's codes as text; they must not drift apart."""
    assert heal_guard.EVENT_MANUAL_ACTION == core_drift.EVENT_OWN_WRITE
    codes = {str(a) for a in heal_guard.ManualAction}
    assert set(core_drift._RULES) <= codes
    assert core_drift._ACTION_FIRMWARE in codes
    assert str(heal_guard.ManualResult.OK) == "ok"


@pytest.mark.parametrize(
    ("change", "action", "own"),
    [
        (DISABLED, "wifi.disable", True),
        (DISABLED, "wifi.enable", False),  # the other direction
        (ENABLED, "wifi.enable", True),
        (replace(ENABLED, after=None), "wifi.enable", True),
        (WIDTH, "wifi.width", True),
        (WIDTH, "wifi.channel", False),
        (_change("wireless", "wifi-iface", "key", "b"), "wifi.password", True),
        (_change("wireless", "wifi-iface", "encryption", "none"), "wifi.password", 0),
        (_change("wireless", "wifi-iface", "ssid", "b"), "wifi.enable", False),
        (_change("firewall", "redirect", "enabled", None), "port.open", True),
        (_change("firewall", "redirect", "enabled", "0"), "port.open", False),
        (_change("firewall", "redirect", "enabled", "0"), "port.close", True),
        (_change("firewall", "redirect", "dest_port", "22"), "port.open", False),
        (PEER, "vpn.device_add", True),
        (PEER, "vpn.device_remove", False),
        (replace(PEER, kind=ChangeKind.REORDERED), "vpn.device_add", False),
        (_change("network", "globals", "x", "y", risk="medium"), "router.firmware", 1),
        (_change("network", "interface", "x", "y"), "router.firmware", False),
        (_change("dropbear", "dropbear", "Port", "1", risk="critical"), "x", False),
        (replace(WIDTH, kind=ChangeKind.NOT_COMPARABLE), "wifi.width", False),
        (WIDTH, "router.reboot", False),
    ],
)
def test_is_own_change(change, action, own):
    assert is_own_change(change, frozenset({action})) is bool(own)


def test_only_successful_presses_count():
    events = [_event("wifi.width", "failed"), _event("wifi.disable", "refused_busy")]
    assert own_actions(events) == frozenset()
    assert count_own([WIDTH, DISABLED], events) == 0
    assert count_own([WIDTH, DISABLED], [*events, _event("wifi.width")]) == 1


def test_highest_risk():
    assert highest_risk([]) is None
    assert highest_risk([WIDTH]) == "medium"
    assert highest_risk([WIDTH, DISABLED]) == "high"
    assert highest_risk([replace(WIDTH, risk=None)]) is None


def test_summary_of_an_entry_without_the_new_fields():
    summary = _drift_summary(
        drift_id="d1",
        state="open",
        critical_count=0,
        unknown_count=0,
        comparison="complete",
        baseline_backup_id="b",
        checked_at=None,
    )
    view = drift_view(summary)
    assert (view["changes"], view["highest_risk"], view["own_count"]) == (None, None, 0)


# -- through the Configuration API ------------------------------------------------


async def _backup(env, reason=BackupReason.SCHEDULED):
    result = await env.api.async_create_backup(env.rid, reason=reason, actor=SYSTEM)
    return result.record


def _press(env, action, router_id=None):
    env.api.register_event_prefix(heal_guard.AUDIT_PREFIX, module="self_healing_manual")
    env.api.emit(
        core_drift.EVENT_OWN_WRITE,
        source="self_healing_manual",
        router_id=router_id or env.rid,
        data={"action": action, "target": "wifi", "result": "ok"},
        security_relevant=True,
    )


def _set_hostname(env, name):
    env.provider.live(env.rid)["system"]["@system[0]"]["hostname"] = name


def _wifi_change(report):
    return replace(report, diff=replace(report.diff, changes=(WIDTH,)))


async def test_report_and_event_name_own_changes(disks, tmp_path):
    env = await start_env(disks, tmp_path)
    try:
        _press(env, "wifi.disable")  # before the baseline: explains nothing
        await _backup(env)
        env.provider.drift_hook = _wifi_change
        _set_hostname(env, "changed")
        report = await env.api.async_detect_drift(env.rid, actor=ADMIN)
        assert (report.own_count, report.highest_risk) == (0, "medium")

        _press(env, "wifi.width")
        _set_hostname(env, "changed-again")
        report = await env.api.async_detect_drift(env.rid, actor=ADMIN)
        assert report.drifted and report.ack_state is None  # own is only a label
        assert report.own_count == 1
        events = env.api.events(
            router_id=env.rid, types=[CoreEventType.DRIFT_DETECTED.value]
        )
        assert events[-1].data["own_count"] == 1
        assert events[-1].data["highest_risk"] == "medium"
    finally:
        await stop_env(env)


async def test_unconfirmed_drift_never_becomes_the_baseline(disks, tmp_path):
    """Found 28.12.: the drift version replaced its own baseline the same day,
    so the difference could not be shown any more and the next check was clean."""
    env = await start_env(disks, tmp_path)
    try:
        env.api.set_retention_policy(RetentionPolicy.gfs(), module="config_manager")
        base = await _backup(env)
        _set_hostname(env, "changed")
        first = await env.api.async_detect_drift(env.rid, actor=ADMIN)
        version = await _backup(env, BackupReason.DRIFT)
        assert version.backup_id != base.backup_id

        kept = {r.backup_id for r in await env.api.async_list_backups(env.rid)}
        assert kept == {base.backup_id, version.backup_id}
        second = await env.api.async_detect_drift(env.rid, actor=ADMIN)
        assert second.drift_id == first.drift_id
        assert second.baseline_backup_id == base.backup_id

        ack = await env.api.async_acknowledge_drift(
            env.rid, first.drift_id, state=DriftAckState.KNOWN, actor=ADMIN
        )
        third = await env.api.async_detect_drift(env.rid, actor=ADMIN)
        assert not third.drifted
        assert third.baseline_backup_id == ack.version_id
    finally:
        await stop_env(env)
