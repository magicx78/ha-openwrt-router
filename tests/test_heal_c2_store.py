"""Self-Healing C2, package C2-B: the store minor 3 (plan
``docs/plans/2026-12-06-self-healing-c2-schreibweg.md``).

Covered here:

* the new record part ``verify`` (package H values: the before snapshot in
  its storable form, attribution, final, escalate, credited, verdict key,
  binding, safety times, the time the outcome was booked): round trip, the
  rules of the model, no router name, IP or MAC in it;
* ``BackupRef`` codes for "no backup" and "backup failed";
* the store minor 3: ``verify`` and the eviction counter live in their own
  top-level section ``extensions``, so a record on disk has only fields an
  older release (minor 2) knows; the migration 1.2 -> 1.3 with Home
  Assistant's real ``Store``; a downgrade (a minor 2 reader) loads a minor 3
  file without a damaged record; a damaged extension never loses a record;
* K1-5: the eviction counter survives a restart;
* I-2: the durable end step writes the end state and the outcome
  (``heal_escalation.apply_outcome``) in one write; nothing in production
  calls it.

No router, no network.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import pathlib
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
import test_heal_store_v1530 as _store_tests
from core_testkit import FakeDisks
from homeassistant.core import HomeAssistant
from test_heal_model_v1530 import _filled_loop, assert_no_credentials, full_action
from test_heal_store_v1530 import (
    KEY,
    R1,
    T0,
    Clock,
    execute,
    new_action,
    on_disk,
    open_store,
    svc,
    to_approved,
)

from custom_components.openwrt_router import heal_escalation as he
from custom_components.openwrt_router import heal_model as hm
from custom_components.openwrt_router import heal_preflight as hp
from custom_components.openwrt_router import heal_store as hs
from custom_components.openwrt_router import heal_verify as hv

disks = _store_tests.disks  # the fake disks fixture of the store tests
S = hm.ActionState
A = hm.Actor
INC = "inc-7"

# The fields of a record in release 1.58.x (store minor 2). An older release
# refuses a record with any other key, so the store must never write one.
FIELDS_MINOR_2 = frozenset(
    {
        "action_id",
        "action_type",
        "approval",
        "audit_refs",
        "backup_ref",
        "cause",
        "components",
        "created_at",
        "decision",
        "execution",
        "expected_impact",
        "flags",
        "history",
        "idempotency_id",
        "incident_id",
        "incident_reopen",
        "incident_type",
        "params",
        "planned_changes",
        "playbook_id",
        "playbook_version",
        "preflight",
        "prerequisites",
        "risk",
        "rollback",
        "router_id",
        "state",
        "state_fingerprint",
        "updated_at",
        "verification",
    }
)
# The top-level keys a minor 2 reader takes from the file (others ignored).
TOP_MINOR_2 = frozenset(
    {"saved_at", "write_seq", "settings", "actions", "loop", "maintenance"}
)


@pytest.fixture
def clock() -> Clock:
    return Clock()


def snapshot(**over: Any) -> hv.VerifySnapshot:
    """A before snapshot with router-supplied names (hashed when stored)."""
    facts: dict[str, Any] = {
        "management_path": hp.known(True, "test", 0.0),
        "clients": hp.known(10, "test", 0.0),
        "services": hp.known((("dnsmasq", True), ("my-own-daemon", True)), "test", 0.0),
        "interfaces": hp.known((("lan", True), ("guest_wlan", True)), "test", 0.0),
        "wan": hp.known("up", "test", 0.0),
        "uptime_s": hp.known(5000, "test", 0.0),
    }
    facts.update(over)
    return hv.VerifySnapshot(
        router_id=R1, incident_id=INC, taken_at=100.0, wall_at=T0, **facts
    )


def full_verify(**over: Any) -> hm.VerifyState:
    """Every field of the new part filled."""
    values: dict[str, Any] = {
        "before": snapshot().to_storable(),
        "attribution": "action",
        "final": True,
        "escalate": False,
        "credited_to_action": True,
        "verdict": "repaired_by_action",
        "binding_hash": "c" * 64,
        "started_at": 700.0,
        "judged_at": 1400.0,
        "outcome_at": 1401.0,
    }
    values.update(over)
    return hm.VerifyState(**values)


async def to_verifying(
    store: hs.SelfHealingStore, action_id: str, verify: hm.VerifyState | None = None
) -> hm.RemediationAction:
    """APPROVED -> EXECUTING (durable) -> VERIFYING with ``verify``."""
    to_approved(store, action_id)
    result = await execute(store, action_id)
    assert result.ok, result.reason
    changes: dict[str, Any] = {
        "execution": dataclasses.replace(
            result.action.execution,
            call_started_at=T0 + 11,
            call_finished_at=T0 + 12,
            call_result=hm.CallResult.OK,
        )
    }
    if verify is not None:
        changes["verify"] = verify
    return store.apply(
        action_id,
        S.VERIFYING,
        actor=A.ENGINE,
        ts=T0 + 13,
        reason="call_finished",
        changes=changes,
    )


# --- the model: the part ``verify`` ---------------------------------------------------


def test_verify_round_trips_every_field() -> None:
    part = full_verify()
    assert hm.VerifyState.from_dict(json.loads(json.dumps(part.to_dict()))) == part
    assert hm.VerifyState() == hm.VerifyState.from_dict({})
    assert hm.VerifyState().is_empty and not part.is_empty
    # the before snapshot comes back as the snapshot it was
    again = hv.VerifySnapshot.from_storable(part.to_dict()["before"])
    assert again == snapshot().hashed()


def test_a_record_with_verify_round_trips() -> None:
    action = dataclasses.replace(full_action(), verify=full_verify())
    data = json.loads(json.dumps(action.to_dict()))
    assert hm.RemediationAction.from_dict(data) == action
    # a record of minor 2 (no key ``verify``) still loads
    plain = full_action().to_dict()
    plain.pop("verify", None)
    assert hm.RemediationAction.from_dict(plain).verify == hm.VerifyState()


def test_the_stored_snapshot_holds_no_router_name() -> None:
    stored = full_verify().to_dict()["before"]
    text = json.dumps(stored)
    assert "my-own-daemon" not in text and "guest_wlan" not in text
    assert "dnsmasq" in text  # a name of the catalog's closed set stays


@pytest.mark.parametrize(
    "name",
    ["192.168.1.10", "aa:bb:cc:dd:ee:ff", "printer.lan", "my-own-daemon"],
)
def test_a_raw_name_ip_or_mac_in_the_snapshot_is_refused(name: str) -> None:
    stored = copy.deepcopy(snapshot().to_storable())
    stored["facts"]["services"]["value"] = [[name, True]]
    with pytest.raises(hm.HealModelError):
        hm.VerifyState(before=stored)
    with pytest.raises(hm.HealModelError):
        hm.VerifyState.from_dict({"before": stored})


@pytest.mark.parametrize(
    "over",
    [
        {"before": {"form": "other"}},
        {"before": "not a mapping"},
        {"attribution": "nobody"},
        {"attribution": 1},
        {"verdict": "Not A Code!"},
        {"binding_hash": "short"},
        {"final": "yes"},
        {"escalate": 1},
        {"credited_to_action": None},
        {"started_at": -1.0},
        {"judged_at": float("nan")},
        {"outcome_at": "now"},
    ],
)
def test_the_part_refuses_damage(over: dict[str, Any]) -> None:
    data = full_verify().to_dict()
    data.update(over)
    with pytest.raises(hm.HealModelError):
        hm.VerifyState.from_dict(data)


def test_unknown_keys_of_the_part_are_refused() -> None:
    data = full_verify().to_dict()
    data["ip"] = "192.168.1.10"
    with pytest.raises(hm.HealModelError):
        hm.VerifyState.from_dict(data)


def test_the_attributions_are_those_of_the_verification() -> None:
    assert hm.VERIFY_ATTRIBUTIONS == frozenset(a.value for a in hv.Attribution)


def test_the_snapshot_rules_are_those_of_the_verification() -> None:
    """heal_model checks the stored form without importing heal_verify;
    these are the same constants."""
    assert hm.VERIFY_SNAPSHOT_FORM == hv.STORABLE_FORM
    assert hm._SNAP_KEYS == hv._STORABLE_KEYS
    assert hm._SNAP_FACT_KEYS == hv._STORABLE_FACT_KEYS
    assert dict(hm._snapshot_closed_names()) == dict(hv._CLOSED_NAMES)
    assert hm._NAME_TOKEN_RE.pattern == hv._TOKEN_RE.pattern
    assert hm.VERIFY_SNAPSHOT_FACTS == frozenset(hv.SNAPSHOT_FACTS)
    assert hm._SNAP_WAN_STATES == frozenset(hv.WAN_STATES)
    assert hm._SNAP_SEVERITIES == frozenset(hv.NOTICED_SEVERITIES)


def _with_fact(name: str, value: Any) -> dict[str, Any]:
    stored = copy.deepcopy(snapshot().to_storable())
    stored["facts"][name] = {
        "value": value,
        "source": "test",
        "age_s": 0.0,
        "reason": None,
    }
    return stored


@pytest.mark.parametrize(
    ("fact", "value"),
    [
        ("incident_status", "annas-iphone.lan"),
        ("incident_status", "fe80:0:0:0:21a:2bff:fe3c:4d5e"),
        ("incident_status", "001a2b3c4d5e"),
        ("incident_status", "10.0.0.1"),
        ("wan", "printer"),
        ("clients", "annas-iphone"),
        ("other_incidents", [["annas-iphone", "annas-iphone"]]),
        ("other_incidents", [["001a2b3c4d5e", "warning"]]),
        ("services", [["annas-iphone", True]]),
        ("radio_clients", [["phy0-ap0", 3]]),
        ("management_path", "yes"),
    ],
)
def test_no_name_address_or_mac_gets_into_any_fact(fact: str, value: Any) -> None:
    with pytest.raises(hm.HealModelError):
        hm.VerifyState(before=_with_fact(fact, value))


def test_the_facts_are_exactly_those_of_the_verification() -> None:
    extra = _with_fact("client_host", [["annas-iphone", 1]])
    with pytest.raises(hm.HealModelError):
        hm.VerifyState(before=extra)
    missing = copy.deepcopy(snapshot().to_storable())
    del missing["facts"]["wan"]
    with pytest.raises(hm.HealModelError):
        hm.VerifyState(before=missing)


def test_the_verification_test_snapshots_are_accepted() -> None:
    """Every snapshot shape of the verification tests stores and comes back
    as the snapshot it was."""
    from test_heal_verify_v1530 import after, before

    for snap in (
        snapshot(),
        before(),
        after(),
        before(wall=None),
        snapshot(radio_clients=hp.known((("phy0-ap0", 4),), "test", 3.5)),
        snapshot(other_incidents=hp.known((("inc-9", "warning"),), "test", 1.0)),
        snapshot(services=hp.unknown("not_collected", "coordinator.data")),
    ):
        part = hm.VerifyState(before=snap.to_storable())
        stored = json.loads(json.dumps(part.to_dict()["before"]))
        assert stored == snap.to_storable()
        assert hv.VerifySnapshot.from_storable(stored) == snap.hashed()


def test_the_heal_model_does_not_load_the_verification() -> None:
    """The model imports no module that loads heal_preflight (test_heal_l1)."""
    text = (_PKG / "heal_model.py").read_text(encoding="utf-8")
    assert "from .heal_verify" not in text and "from .heal_preflight" not in text


def test_the_snapshot_is_frozen() -> None:
    part = full_verify()
    with pytest.raises(TypeError):
        part.before["form"] = "other"  # type: ignore[index]
    with pytest.raises(dataclasses.FrozenInstanceError):
        part.final = False  # type: ignore[misc]


def executing_action() -> hm.RemediationAction:
    """A record in EXECUTING (model only; the store's guards are not run)."""
    action = new_action()
    for i, state in enumerate(
        (S.ANALYZED, S.PROPOSED, S.PREFLIGHT, S.APPROVED, S.EXECUTING), start=1
    ):
        action = hm.transition(action, state, actor=A.ENGINE, ts=T0 + i, reason="step")
    return action


def test_verify_changes_only_with_a_transition() -> None:
    action = executing_action()
    moved = hm.transition(
        action,
        S.VERIFYING,
        actor=A.ENGINE,
        ts=action.updated_at + 1,
        reason="call_finished",
        changes={"verify": full_verify()},
    )
    assert moved.verify == full_verify()
    with pytest.raises(hm.HealModelError):
        moved.with_changes(verify=hm.VerifyState())
    # a new record starts without it
    with pytest.raises(hm.HealModelError):
        new_action(verify=full_verify())


def test_a_terminal_record_keeps_its_verify() -> None:
    action = dataclasses.replace(executing_action(), verify=full_verify())
    ended = hm.transition(
        action, S.VERIFYING, actor=A.ENGINE, ts=action.updated_at + 1, reason="x"
    )
    ended = hm.transition(
        ended, S.RESOLVED, actor=A.ENGINE, ts=ended.updated_at + 1, reason="ok"
    )
    with pytest.raises(hm.TransitionError):
        hm.transition(
            ended,
            S.ESCALATED,
            actor=A.ADMIN,
            ts=ended.updated_at + 1,
            reason="x",
            changes={"verify": hm.VerifyState()},
        )
    assert ended.verify == full_verify()


def test_backup_ref_codes() -> None:
    assert hm.BACKUP_NOT_AVAILABLE == "not_available"
    assert hm.BACKUP_FAILED == "backup_failed"
    none = hm.BackupRef(reason=hm.BACKUP_NOT_AVAILABLE)
    taken = hm.BackupRef(version_id="bkp_" + "5" * 32)
    for ref in (none, taken):
        assert hm.BackupRef.from_dict(json.loads(json.dumps(ref.to_dict()))) == ref
    assert taken.available and not none.available
    assert not hm.BackupRef(reason=hm.BACKUP_FAILED).available


# --- the store: minor 3 and its layout ------------------------------------------------


def test_the_store_is_minor_3() -> None:
    assert (hs.HEAL_STORE_VERSION, hs.HEAL_STORE_MINOR_VERSION) == (1, 3)


async def test_verify_survives_the_store(disks: FakeDisks, clock: Clock) -> None:
    store, _ = await open_store(clock)
    action_id = store.add(new_action()).action.action_id
    before = await to_verifying(store, action_id, full_verify(outcome_at=None))
    await store.async_flush()

    again, result = await open_store(clock)
    assert not result.failed and result.bad_records == 0
    # the restart rule marks it interrupted; the verify part is kept
    loaded = again.get(action_id)
    assert loaded.verify == before.verify
    assert loaded.flags.interrupted


async def test_a_record_on_disk_has_only_fields_of_minor_2(
    disks: FakeDisks, clock: Clock
) -> None:
    store, _ = await open_store(clock)
    with_verify = store.add(new_action()).action.action_id
    await to_verifying(store, with_verify, full_verify(outcome_at=None))
    plain = store.add(svc(2, router_id="rtr_" + "2" * 32)).action.action_id
    await store.async_flush()

    data = on_disk(disks)
    assert set(data) - TOP_MINOR_2 == {"extensions"}
    for record in data["actions"]:
        assert set(record) <= FIELDS_MINOR_2, set(record) - FIELDS_MINOR_2
    ext = data["extensions"]["actions"]
    assert set(ext) == {with_verify}  # an empty part is not written
    assert plain not in ext
    assert ext[with_verify] == {"verify": full_verify(outcome_at=None).to_dict()}
    assert_no_credentials(data)


async def test_the_durable_read_back_checks_the_extension(
    disks: FakeDisks, clock: Clock
) -> None:
    """The read-back must see the record's extension, not only its core."""
    store, _ = await open_store(clock)
    action_id = store.add(new_action()).action.action_id
    await to_verifying(store, action_id, full_verify(outcome_at=None))
    real_read = hs._read_store_file

    def lose_extension(path: Any) -> Any:
        data = real_read(path)
        if isinstance(data, dict):
            data.pop("extensions", None)
        return data

    with patch.object(hs, "_read_store_file", lose_extension):
        result = await store.async_apply_durable_end(
            action_id,
            S.MANUAL_RECOVERY_REQUIRED,
            actor=A.ENGINE,
            ts=T0 + 20,
            reason="cannot_tell",
        )
    assert (result.ok, result.reason) == (False, "not_durable")
    assert store.get(action_id).state is S.VERIFYING


# --- migration 1.2 -> 1.3 and downgrade with Home Assistant's real Store --------------


def _write_file(path: pathlib.Path, minor: int, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"version": 1, "minor_version": minor, "key": KEY, "data": data})
    )


FULL = full_action()  # one record (its id is random per build)


def _minor_2_data() -> dict[str, Any]:
    """A file as release 1.58.x writes it (every part filled)."""
    record = FULL.to_dict()
    record.pop("verify", None)
    loop = _filled_loop().to_dict()
    return {
        "saved_at": T0,
        "write_seq": 7,
        "settings": hm.HealSettings().to_dict(),
        "actions": [record],
        "loop": loop,
        "maintenance": [],
    }


async def test_migration_from_minor_2_with_the_real_store(
    tmp_path: pathlib.Path,
) -> None:
    path = tmp_path / ".storage" / KEY
    old = _minor_2_data()
    _write_file(path, 2, old)
    hass = HomeAssistant(str(tmp_path))
    try:
        store = hs.SelfHealingStore(hass, clock=Clock())
        result = await store.async_load()
        assert not result.failed and result.bad_records == 0
        full = FULL
        loaded = store.get(full.action_id)
        # nothing lost: the record equals the old one plus the restart rule
        assert loaded.verify == hm.VerifyState()
        assert loaded == hm.apply_restart_recovery(full, ts=loaded.updated_at)
        expected_loop = hm.LoopState.from_dict(old["loop"])
        assert store.loop.attempts == expected_loop.attempts
        assert store.loop.breakers == expected_loop.breakers
        assert store.loop.idempotency == expected_loop.idempotency
        assert store.counters["evicted_terminal"] == 0
        # Home Assistant wrote the migrated file at once, as minor 3
        raw = json.loads(path.read_text())
        assert (raw["version"], raw["minor_version"]) == (1, 3)
        await store.async_flush()
        raw = json.loads(path.read_text())
        assert raw["minor_version"] == 3
        assert raw["data"]["extensions"] == {"actions": {}, "evicted_terminal": 0}
        again = hs.SelfHealingStore(hass, clock=Clock())
        result = await again.async_load()
        assert not result.failed and result.bad_records == 0
        assert again.get(full.action_id).verify == hm.VerifyState()
    finally:
        await hass.async_stop(force=True)


async def test_a_minor_2_reader_loads_a_minor_3_file(tmp_path: pathlib.Path) -> None:
    """Downgrade: release 1.58.x reads the file of this release.

    Simulated with the real ``Store``: minor 2 as the code version, and the
    reader of the extension switched off (release 1.58.x has none). Its
    record parser refuses unknown keys; the records on disk have none
    (``test_a_record_on_disk_has_only_fields_of_minor_2``). Result: no
    crash, no damaged record, no hold; only the minor 3 data is gone.
    """
    hass = HomeAssistant(str(tmp_path))
    path = tmp_path / ".storage" / KEY
    try:
        store = hs.SelfHealingStore(hass, clock=Clock())
        await store.async_load()
        action_id = store.add(new_action()).action.action_id
        await to_verifying(store, action_id, full_verify(outcome_at=None))
        store.counters["evicted_terminal"] = 3
        await store.async_flush()
        assert json.loads(path.read_text())["minor_version"] == 3

        with (
            patch.object(hs, "HEAL_STORE_MINOR_VERSION", 2),
            patch.object(hs.SelfHealingStore, "_restore_extensions", _no_extensions),
            patch.object(hm.RemediationAction, "from_dict", _strict_minor_2),
        ):
            old = hs.SelfHealingStore(hass, clock=Clock())
            result = await old.async_load()
            assert not result.failed and result.bad_records == 0
            assert not result.paused
            loaded = old.get(action_id)
            assert loaded.state is S.VERIFYING and loaded.verify == hm.VerifyState()
            assert old.router_hold(R1) is None
            assert old.counters["evicted_terminal"] == 0
            # Home Assistant re-saved the file in the old minor at once
            assert json.loads(path.read_text())["minor_version"] == 2
            # the old release writes its own state (no verify part)
            await old.async_flush()

        # upgrade again: every record loads, the minor 3 data is unknown
        again = hs.SelfHealingStore(hass, clock=Clock())
        result = await again.async_load()
        assert not result.failed and result.bad_records == 0
        assert again.get(action_id).state is S.VERIFYING
        assert again.get(action_id).verify == hm.VerifyState()
    finally:
        await hass.async_stop(force=True)


def _no_extensions(self: hs.SelfHealingStore, data: Any, damaged: Any) -> None:
    """Release 1.58.x does not read the section ``extensions``."""


_REAL_FROM_DICT = hm.RemediationAction.from_dict


def _strict_minor_2(data: Any) -> hm.RemediationAction:
    """The record parser of release 1.58.x: no key outside minor 2."""
    if not isinstance(data, dict) or set(data) - FIELDS_MINOR_2:
        raise hm.HealModelError("invalid action")
    return _REAL_FROM_DICT(data)


async def test_a_file_written_after_a_downgrade_loads(
    disks: FakeDisks, clock: Clock
) -> None:
    """The old release drops the extension when it writes; this release
    loads such a file with every record (the minor 3 data is unknown)."""
    store, _ = await open_store(clock)
    action_id = store.add(new_action()).action.action_id
    await to_verifying(store, action_id, full_verify(outcome_at=None))
    await store.async_flush()
    data = copy.deepcopy(on_disk(disks))
    data.pop("extensions")
    disks[KEY].data = {"version": 1, "minor_version": 2, "key": KEY, "data": data}
    again, result = await open_store(clock)
    assert not result.failed and result.bad_records == 0 and not result.paused
    assert again.get(action_id).verify == hm.VerifyState()


# --- damaged files ----------------------------------------------------------------------


def _file_with_extension(ext: Any) -> dict[str, Any]:
    data = _minor_2_data()
    data["extensions"] = ext
    return {"version": 1, "minor_version": 3, "key": KEY, "data": data}


@pytest.mark.parametrize("ext", ["not a dict", [1, 2], {"actions": "no"}])
async def test_a_damaged_extension_section_keeps_every_record(
    disks: FakeDisks, clock: Clock, ext: Any
) -> None:
    disks[KEY].data = _file_with_extension(ext)
    store, result = await open_store(clock)
    full = FULL
    assert not result.failed and result.bad_records == 1
    assert store.get(full.action_id) is not None
    assert store.get(full.action_id).verify == hm.VerifyState()
    assert result.paused and disks[KEY].backups == 1


async def test_a_damaged_verify_keeps_its_record_and_holds_its_router(
    disks: FakeDisks, clock: Clock
) -> None:
    full = FULL
    stored = copy.deepcopy(snapshot().to_storable())
    stored["facts"]["services"]["value"] = [["192.168.1.10", True]]
    disks[KEY].data = _file_with_extension(
        {"actions": {full.action_id: {"verify": {"before": stored}}}}
    )
    store, result = await open_store(clock)
    assert not result.failed and result.bad_records == 1
    loaded = store.get(full.action_id)
    assert loaded is not None and loaded.verify == hm.VerifyState()
    # the record reached EXECUTING: its router is held until an admin acts
    hold = store.router_hold(R1)
    assert hold is not None and hold.until is None
    assert "192.168.1.10" not in json.dumps(on_disk(disks))


async def test_an_extension_of_an_unknown_record_is_dropped(
    disks: FakeDisks, clock: Clock
) -> None:
    disks[KEY].data = _file_with_extension(
        {"actions": {"rem_" + "e" * 32: {"verify": full_verify().to_dict()}}}
    )
    store, result = await open_store(clock)
    assert not result.failed and result.bad_records == 0 and not result.paused
    await store.async_flush()
    assert on_disk(disks)["extensions"]["actions"] == {}


@pytest.mark.parametrize("value", [-1, "3", True, 1.5, None, 10**12])
async def test_an_unreadable_eviction_counter_means_evicted(
    disks: FakeDisks, clock: Clock, value: Any
) -> None:
    """Unknown stays unknown: the 30-day counters must not count from an
    unreadable number as if nothing was evicted (K1-5)."""
    disks[KEY].data = _file_with_extension({"actions": {}, "evicted_terminal": value})
    store, result = await open_store(clock)
    assert not result.failed and result.bad_records == 0
    assert store.counters["evicted_terminal"] >= 1


@pytest.mark.parametrize("damage", ["corrupt", "not_a_dict"])
async def test_an_unreadable_minor_3_file_starts_empty_and_pauses(
    disks: FakeDisks, clock: Clock, damage: str
) -> None:
    disk = disks[KEY]
    disk.data = _file_with_extension({"actions": {}, "evicted_terminal": 0})
    if damage == "corrupt":
        disk.corrupt = True
    else:
        disk.data["data"] = ["not", "a", "store"]
    store, result = await open_store(clock)
    assert result.failed and store.actions == {}
    assert store.loop.fleet.paused(T0)
    assert store.loop.fleet.reason == hs.REASON_STORE_LOST


async def test_the_record_of_a_durable_step_in_flight_is_never_evicted(
    disks: FakeDisks, clock: Clock
) -> None:
    """A delayed write while an end step is in flight, over the size limit:
    the ending record (terminal in the view, its hold not yet in memory)
    stays; older terminal records go."""
    store, _ = await open_store(clock)
    action_id = store.add(new_action()).action.action_id
    current = await to_verifying(store, action_id)
    for i in range(3):
        other = store.add(svc(i + 10)).action.action_id
        store.apply(other, S.CANCELLED, actor=A.ENGINE, ts=T0 + 30 + i, reason="x")
    ended = hm.transition(
        current,
        S.MANUAL_RECOVERY_REQUIRED,
        actor=A.ENGINE,
        ts=T0 + 1,  # older than every other terminal record
        reason="cannot_tell",
    )
    store._inflight = (ended, [], hs._LoopPatch())
    store.max_bytes = hs.store_bytes(store.payload()) - 10
    payload = store.payload()
    store._inflight = None
    ids = [r["action_id"] for r in payload["actions"]]
    assert action_id in ids and store.get(action_id) is not None
    assert len(ids) < 4  # something else was evicted


@pytest.mark.parametrize("to_state", [S.RESOLVED, S.MANUAL_RECOVERY_REQUIRED])
async def test_a_durable_end_step_never_evicts_its_own_record(
    disks: FakeDisks, clock: Clock, to_state: S
) -> None:
    """Over the size limit, an end step older than the other terminal
    records: the write evicts those, never the record it is writing."""
    store, _ = await open_store(clock)
    action_id = store.add(new_action()).action.action_id
    await to_verifying(store, action_id)
    for i in range(3):
        other = store.add(svc(i + 10)).action.action_id
        store.apply(other, S.CANCELLED, actor=A.ENGINE, ts=T0 + 30 + i, reason="x")
    await store.async_flush()
    store.max_bytes = hs.store_bytes(store.payload()) + 50
    result = await store.async_apply_durable_end(
        action_id, to_state, actor=A.ENGINE, ts=T0 + 20, reason="end"
    )
    assert result.ok, result.reason
    assert store.get(action_id).state is to_state
    ids = [r["action_id"] for r in on_disk(disks)["actions"]]
    assert action_id in ids


# --- K1-5: the eviction counter survives a restart ------------------------------------


async def test_the_eviction_counter_survives_a_restart(
    disks: FakeDisks, clock: Clock
) -> None:
    store, _ = await open_store(clock)
    for i in range(3):
        action_id = store.add(svc(i)).action.action_id
        store.apply(action_id, S.CANCELLED, actor=A.ENGINE, ts=T0 + i, reason="x")
    assert store._evict_oldest_terminal(2) == 2
    await store.async_flush()
    assert on_disk(disks)["extensions"]["evicted_terminal"] == 2

    again, result = await open_store(clock)
    assert not result.failed and again.counters["evicted_terminal"] == 2
    assert again.stats()["evicted_terminal"] == 2


# --- I-2: the end state and the outcome in one durable write --------------------------


async def test_the_end_and_its_outcome_are_one_write(
    disks: FakeDisks, clock: Clock
) -> None:
    store, _ = await open_store(clock)
    action_id = store.add(new_action()).action.action_id
    await to_verifying(store, action_id)
    key = store.get(action_id).loop_keys[0]
    assert store.loop.breakers.get(key) is None
    saves = len(disks[KEY].saves)

    result = await store.async_apply_durable_end(
        action_id,
        S.MANUAL_RECOVERY_REQUIRED,
        actor=A.ENGINE,
        ts=T0 + 20,
        reason="cannot_tell",
    )
    assert result.ok, result.reason
    assert len(disks[KEY].saves) == saves + 1
    ended = store.get(action_id)
    assert ended.state is S.MANUAL_RECOVERY_REQUIRED
    assert ended.verify.outcome_at == store.loop.terminal_at[action_id]
    # an unknown outcome of a write opens its breaker, in memory and on disk
    assert store.loop.breakers[key].state is hm.BreakerState.OPEN
    data = on_disk(disks)
    record = next(r for r in data["actions"] if r["action_id"] == action_id)
    assert record["state"] == "manual_recovery_required"
    assert data["extensions"]["actions"][action_id]["verify"]["outcome_at"] == (
        ended.verify.outcome_at
    )
    loop = hm.LoopState.from_dict(data["loop"])
    assert loop.breakers[key].state is hm.BreakerState.OPEN
    # the outcome is the one heal_escalation computes
    expected = he.apply_outcome(
        dataclasses.replace(ended, verify=hm.VerifyState()),
        actions=[],
        loop=hm.LoopState(),
        limits=store.settings.limits,
        safe_now=ended.verify.outcome_at,
    )
    assert expected is not None
    assert loop.breakers[key] == expected.breakers[key]

    again, _ = await open_store(clock)
    assert again.loop.breakers[key].state is hm.BreakerState.OPEN
    assert again.get(action_id).verify.outcome_at == ended.verify.outcome_at


async def test_a_failed_end_write_changes_neither_record_nor_loop(
    disks: FakeDisks, clock: Clock
) -> None:
    store, _ = await open_store(clock)
    action_id = store.add(new_action()).action.action_id
    before = await to_verifying(store, action_id)
    loop_before = store.loop.to_dict()
    store._store.async_save = AsyncMock(side_effect=OSError("disk full"))
    result = await store.async_apply_durable_end(
        action_id,
        S.MANUAL_RECOVERY_REQUIRED,
        actor=A.ENGINE,
        ts=T0 + 20,
        reason="cannot_tell",
    )
    assert (result.ok, result.reason) == (False, "write_failed")
    assert store.get(action_id) == before
    after = store.loop.to_dict()
    assert after["breakers"] == loop_before["breakers"]
    assert after["attempts"] == loop_before["attempts"]
    assert after["fleet"] == loop_before["fleet"]


async def test_the_end_step_takes_only_end_states(
    disks: FakeDisks, clock: Clock
) -> None:
    store, _ = await open_store(clock)
    action_id = store.add(new_action()).action.action_id
    before = await to_verifying(store, action_id)
    saves = len(disks[KEY].saves)
    result = await store.async_apply_durable_end(
        action_id, S.FAILED, actor=A.ENGINE, ts=T0 + 20, reason="x"
    )
    assert (result.ok, result.reason) == (False, "not_terminal")
    assert store.get(action_id) == before and len(disks[KEY].saves) == saves


async def test_an_end_without_an_outcome_books_nothing(
    disks: FakeDisks, clock: Clock
) -> None:
    """A record that never executed ends with its stamp and no loop change."""
    store, _ = await open_store(clock)
    action_id = store.add(new_action()).action.action_id
    loop_before = store.loop.to_dict()
    result = await store.async_apply_durable_end(
        action_id, S.CANCELLED, actor=A.ENGINE, ts=T0 + 5, reason="not_needed"
    )
    assert result.ok and result.action.state is S.CANCELLED
    assert result.action.verify.outcome_at is not None
    after = store.loop.to_dict()
    assert after["breakers"] == loop_before["breakers"]
    assert after["attempts"] == loop_before["attempts"]


async def test_the_end_step_refuses_after_close_and_before_load(
    disks: FakeDisks, clock: Clock
) -> None:
    store = hs.SelfHealingStore(_hass(), clock=clock, monotonic=clock.mono)
    with pytest.raises(hs.UnknownActionError):
        await store.async_apply_durable_end(
            "rem_" + "1" * 32, S.CANCELLED, actor=A.ENGINE, ts=T0, reason="x"
        )
    store, _ = await open_store(clock)
    action_id = store.add(new_action()).action.action_id
    await store.async_close()
    result = await store.async_apply_durable_end(
        action_id, S.CANCELLED, actor=A.ENGINE, ts=T0 + 5, reason="x"
    )
    assert (result.ok, result.reason) == (False, "closed")


def _hass() -> Any:
    from core_testkit import make_hass

    return make_hass()


# --- only the engine ends a verification (C2-D2) ---------------------------------------

_PKG = (
    pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "openwrt_router"
)


def test_only_the_engine_and_executor_call_the_end_step_or_set_verify() -> None:
    """C2-D2: the engine ends a verification (``async_apply_durable_end``)
    and the engine/executor write ``verify``; nothing else in production."""
    for path in sorted(_PKG.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        if path.name in ("heal_store.py", "heal_model.py"):
            continue
        if path.name in ("heal_engine.py", "heal_executor.py"):
            continue
        assert "async_apply_durable_end" not in text, path.name
        assert "verify=" not in text and ".verify." not in text, path.name
        assert "VerifyState(" not in text, path.name
