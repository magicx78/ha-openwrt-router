"""Encrypted router archives: format, vault, store and routes.

The promise under test: nobody loses a backup through encryption. Existing
archives stay readable, a conversion that breaks off anywhere leaves a
readable archive, and every encrypted file can be opened on its own.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from config_manager_kit import ON, CmEnv, cm_env, stop
from core_testkit import ADMIN_ID, OTHER_ADMIN_ID, USER_ID, FakeDisks, user_actor
from test_config_views import backup, http, no_min_gap

from custom_components.openwrt_router import config_crypto as crypto
from custom_components.openwrt_router import config_vault as vault_mod
from custom_components.openwrt_router import version_store as vs
from custom_components.openwrt_router.core_errors import (
    ArchiveLockedError,
    AuthorizationError,
    BackupIntegrityError,
    EncryptionStateError,
    PassphraseWrongError,
    RateLimitedError,
    StorageError,
)
from custom_components.openwrt_router.core_models import (
    CONFIG_CATALOG_STORE_KEY,
    CONFIG_ENCRYPTION_STORE_KEY,
    BackupReason,
)
from custom_components.openwrt_router.version_store import VersionStore

PASS = "Blaue Leiter am Ufer 7"
ADMIN = user_actor(ADMIN_ID)
SUBJECT = {"backup_id": "bkp_1", "router_id": "rtr_1", "artifact": "archive"}


@pytest.fixture(autouse=True)
def fast_kdf(monkeypatch):
    """The real cost (64 MiB) is checked once, in its own test."""
    monkeypatch.setattr(crypto, "SCRYPT_PASSPHRASE", (2**4, 8, 1))
    monkeypatch.setattr(crypto, "SCRYPT_RECOVERY", (2**4, 8, 1))


@pytest.fixture
def disks():
    with FakeDisks().patch() as fake:
        yield fake


async def make_backup(env: CmEnv, rid: str | None = None) -> Any:
    result = await env.api.async_create_backup(
        rid or env.rid, reason=BackupReason.MANUAL, actor=ADMIN
    )
    return result.record


async def switch_on(env: CmEnv, passphrase: str = PASS) -> str:
    code = await env.api.async_encryption_prepare(passphrase, actor=ADMIN)
    await env.api.async_encryption_confirm(passphrase, code, actor=ADMIN)
    return code


def folder(env: CmEnv, rid: str | None = None) -> Path:
    return Path(env.core.versions._root) / (rid or env.rid)


def archive_file(env: CmEnv, record: Any) -> Path:
    fresh = env.core.versions.get(record.backup_id)
    return folder(env, record.router_id) / fresh.artifacts["archive"].storage.locator


async def read(env: CmEnv, record: Any) -> bytes:
    return await env.core.versions.async_read_artifact(record.backup_id, "archive")


async def reload_store(env: CmEnv) -> VersionStore:
    """A second store on the same disks and folder (a restart)."""
    store = VersionStore(
        env.hass, env.core.audit, consume=env.core.guard.consume, clock=env.clock.utc
    )
    await store.async_load()
    await store.async_sweep()
    return store


# -- format -------------------------------------------------------------------------


def test_round_trip_with_passphrase_and_recovery_code():
    block, code = crypto.create_key(PASS)
    blob = crypto.seal(b"archive" * 100, block, SUBJECT)
    assert b"archivearchive" not in blob
    typed = f"  {code.lower().replace('-', ' ')} "
    for secret in (PASS, f" {PASS} ", code, typed):
        header = crypto.read_header(blob)  # the file alone is enough
        private = crypto.open_key(header.key, secret)
        assert crypto.unseal(blob, private, SUBJECT) == b"archive" * 100


def test_same_text_typed_differently_opens():
    block, _ = crypto.create_key("Schöne Grüße 2026")
    assert crypto.open_key(block, "Scho\u0308ne Gru\u0308ße 2026")


@pytest.mark.parametrize("secret", ["", "wrong", PASS + "x", "0" * 30, "x" * 5000])
def test_wrong_secret_opens_nothing(secret):
    block, _ = crypto.create_key(PASS)
    with pytest.raises(crypto.WrongSecretError):
        crypto.open_key(block, secret)


def test_every_changed_byte_is_noticed():
    block, _ = crypto.create_key(PASS)
    private = crypto.open_key(block, PASS)
    blob = crypto.seal(b"x" * 40, block, SUBJECT)
    for index in range(len(blob)):
        bad = bytearray(blob)
        bad[index] ^= 1
        with pytest.raises(crypto.SealError):
            crypto.unseal(bytes(bad), private, SUBJECT)
    for size in (0, 5, 20, len(blob) - 1):
        with pytest.raises(crypto.SealError):
            crypto.unseal(blob[:size], private, SUBJECT)


def test_swapped_file_and_foreign_key_are_refused():
    block, _ = crypto.create_key(PASS)
    other, _ = crypto.create_key(PASS)
    blob = crypto.seal(b"data", block, SUBJECT)
    with pytest.raises(crypto.SealError):
        crypto.unseal(blob, crypto.open_key(block, PASS), {**SUBJECT, "backup_id": "x"})
    with pytest.raises(crypto.SealError):
        crypto.unseal(blob, crypto.open_key(other, PASS), SUBJECT)


@pytest.mark.parametrize(
    ("field", "value"), [("n", 2**30), ("n", 1000), ("r", 999), ("p", 99), ("n", "x")]
)
def test_file_cannot_ask_for_gigabytes(field, value):
    block, _ = crypto.create_key(PASS)
    data = block.to_dict()
    data["wraps"][0][field] = value
    with pytest.raises(crypto.SealError):
        crypto.open_key(crypto.KeyBlock.from_dict(data), PASS)


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("short", "passphrase_too_short"),
        ("   elevenchars  ", "passphrase_too_short"),
        ("a" * 201, "passphrase_too_long"),
        ("aaaaaaaaaaaaaaaa", "passphrase_too_simple"),
        ("long enough\nbut", "passphrase_control_characters"),
        (PASS, None),
    ],
)
def test_passphrase_rules(text, reason):
    assert crypto.passphrase_problem(text) == reason


def test_production_cost_is_not_weakened():
    source = Path(crypto.__file__).read_text(encoding="utf-8")
    assert "SCRYPT_PASSPHRASE: Final = (2**16, 8, 2)" in source


def test_file_opens_without_home_assistant(tmp_path):
    """The documented way: the module alone, one file, one secret."""
    block, code = crypto.create_key(PASS)
    path = tmp_path / "bkp_1.archive-sealed-x"
    path.write_bytes(crypto.seal(b"tar bytes", block, SUBJECT))
    alone = tmp_path / "tool" / "config_crypto.py"
    alone.parent.mkdir()
    alone.write_bytes(Path(crypto.__file__).read_bytes())
    script = (
        "import getpass, runpy, sys\n"
        "secret, tool = sys.argv.pop(), sys.argv.pop(1)\n"
        "getpass.getpass = lambda prompt='': secret\n"
        "runpy.run_path(tool, run_name='__main__')\n"
    )

    def call(secret: str) -> int:
        return subprocess.run(
            [sys.executable, "-c", script, str(alone), str(path), secret],
            cwd=tmp_path,
            capture_output=True,
            check=False,
        ).returncode

    out = Path(f"{path}.tar.gz")
    assert call("wrong secret") == 2 and not out.exists()
    assert call(code) == 0
    assert out.read_bytes() == b"tar bytes"
    assert oct(out.stat().st_mode & 0o777) == "0o600"
    assert call(PASS) == 1  # never overwrites


# -- switching on --------------------------------------------------------------------


async def test_nothing_is_encrypted_before_both_secrets_were_typed(disks, tmp_path):
    env = await cm_env(disks, tmp_path)
    first = await make_backup(env)
    code = await env.api.async_encryption_prepare(PASS, actor=ADMIN)
    assert env.api.encryption_status()["active"] is False
    assert not (await make_backup(env)).artifacts["archive"].storage.encrypted
    for passphrase, recovery, reason in (
        (PASS + "x", code, "passphrase_mismatch"),
        (PASS, crypto.new_recovery_code(), "recovery_code_mismatch"),
        (PASS, PASS, "recovery_code_mismatch"),  # the code itself, not twice
        (code, code, "passphrase_mismatch"),
    ):
        with pytest.raises(EncryptionStateError) as err:
            await env.api.async_encryption_confirm(passphrase, recovery, actor=ADMIN)
        assert err.value.reason == reason
        assert env.api.encryption_status()["active"] is False
    with pytest.raises(EncryptionStateError):  # another admin's setup
        await env.api.async_encryption_confirm(
            PASS, code, actor=user_actor(OTHER_ADMIN_ID)
        )
    await env.api.async_encryption_confirm(PASS, code, actor=ADMIN)
    status = env.api.encryption_status()
    assert status["active"] and status["unlocked"]
    assert status["archives_plain"] == 2  # untouched
    assert (await read(env, first)).startswith(b"ARCHIVE")
    with pytest.raises(EncryptionStateError):  # the setup is used up
        await env.api.async_encryption_confirm(PASS, code, actor=ADMIN)
    await stop(env)


async def test_setup_expires(disks, tmp_path):
    env = await cm_env(disks, tmp_path)
    code = await env.api.async_encryption_prepare(PASS, actor=ADMIN)
    env.clock.advance(minutes=16)
    with pytest.raises(EncryptionStateError) as err:
        await env.api.async_encryption_confirm(PASS, code, actor=ADMIN)
    assert err.value.reason == "setup_expired"
    await stop(env)


async def test_only_admin_users(disks, tmp_path):
    env = await cm_env(disks, tmp_path)
    actor = user_actor(USER_ID)
    record = await make_backup(env)
    for call in (
        env.api.async_encryption_prepare(PASS, actor=actor),
        env.api.async_encryption_confirm(PASS, PASS, actor=actor),
        env.api.async_encryption_unlock(PASS, actor=actor),
        env.api.async_encryption_lock(actor=actor),
        env.api.async_encryption_disable(actor=actor),
        env.api.async_convert_archives(actor=actor),
        env.api.async_set_note(record.backup_id, "x", actor=actor),
    ):
        with pytest.raises(AuthorizationError):
            await call
    await stop(env)


# -- new archives, reading, dedup ------------------------------------------------------


async def test_new_archive_is_sealed_and_readable_only_unlocked(disks, tmp_path):
    env = await cm_env(disks, tmp_path)
    await switch_on(env)
    record = await make_backup(env)
    ref = record.artifacts["archive"]
    assert ref.storage.encrypted and ref.storage.storage_format == "sealed-v1"
    raw = archive_file(env, record).read_bytes()
    assert raw.startswith(crypto.MAGIC) and b"ARCHIVE\0" not in raw
    assert not (folder(env) / f"{record.backup_id}.archive").exists()
    assert not record.artifacts["uci"].storage.encrypted
    data = await read(env, record)
    assert data.startswith(b"ARCHIVE") and len(data) == ref.size_bytes

    env.clock.advance(minutes=15)  # the unlock time is over
    assert env.api.encryption_status()["unlocked"] is False
    with pytest.raises(ArchiveLockedError):
        await read(env, record)
    # locked is not damaged: nothing was marked
    assert env.core.versions.get(record.backup_id).usable
    # backups go on without anybody typing a passphrase
    again = await make_backup(env)
    assert again.artifacts["archive"].storage.encrypted
    # and drift checks and comparisons keep working (uci artifact)
    await env.core.versions.async_read_artifact(record.backup_id, "uci")
    await env.api.async_encryption_unlock(PASS, actor=ADMIN)
    assert await read(env, record) == data
    await env.api.async_encryption_lock(actor=ADMIN)
    with pytest.raises(ArchiveLockedError):
        await read(env, record)
    await stop(env)


async def test_scheduled_backup_still_deduplicates(disks, tmp_path):
    env = await cm_env(disks, tmp_path)
    await switch_on(env)
    results = [
        await env.api.async_create_backup(
            env.rid, reason=BackupReason.SCHEDULED, actor=ADMIN
        )
        for _ in range(2)
    ]
    assert [r.created for r in results] == [True, False]
    await stop(env)


async def test_locked_archive_uses_up_no_approval_and_contacts_no_router(
    disks, tmp_path
):
    env = await cm_env(disks, tmp_path, options=ON)
    await switch_on(env)
    record = await make_backup(env)
    await env.api.async_encryption_lock(actor=ADMIN)
    async with http(env.hass) as h:
        bid = record.backup_id
        calls = list(env.provider.calls)
        for path in (f"/versions/{bid}/restore-check", f"/versions/{bid}/validate"):
            resp = await h.post(path)
            assert (resp.status, resp.data["code"]) == (409, "archive_locked"), path
        assert env.provider.calls == calls
        aid = (await h.post(f"/versions/{bid}/export")).data["approval_id"]
        body = {"acknowledge_plaintext": True}
        assert (await h.post(f"/approvals/{aid}/approve", body=body)).status == 200
        resp = await h.post(f"/approvals/{aid}/download")
        assert (resp.status, resp.data["code"]) == (409, "archive_locked")
        resp = await h.post("/encryption/unlock", body={"secret": PASS})
        assert resp.status == 200 and resp.data["unlocked"] is True
        resp = await h.post(f"/approvals/{aid}/download")  # the same approval
        assert resp.status == 200 and resp.body.startswith(b"ARCHIVE")
        # right after unlocking the check runs: no waiting time was started
        assert (await h.post(f"/versions/{bid}/restore-check")).status == 200
    await stop(env)


async def test_damaged_sealed_file_is_marked_corrupt(disks, tmp_path):
    env = await cm_env(disks, tmp_path)
    await switch_on(env)
    record = await make_backup(env)
    path = archive_file(env, record)
    path.write_bytes(path.read_bytes()[:-1] + b"\0\0")
    with pytest.raises(BackupIntegrityError):
        await read(env, record)
    status = env.core.versions.get(record.backup_id).validation.status
    assert status.value == "corrupt"
    await stop(env)


async def test_wrong_secrets_slow_down(disks, tmp_path):
    env = await cm_env(disks, tmp_path)
    await switch_on(env)
    await env.api.async_encryption_lock(actor=ADMIN)
    for _ in range(vault_mod.FREE_ATTEMPTS):
        with pytest.raises(PassphraseWrongError):
            await env.api.async_encryption_unlock("not the passphrase", actor=ADMIN)
    with pytest.raises(RateLimitedError) as err:
        await env.api.async_encryption_unlock(PASS, actor=ADMIN)
    assert 0 < err.value.retry_after <= 60
    env.clock.advance(seconds=61)
    await env.api.async_encryption_unlock(PASS, actor=ADMIN)
    await stop(env)


# -- converting ------------------------------------------------------------------------


async def test_convert_old_archives_and_back(disks, tmp_path):
    env = await cm_env(disks, tmp_path, routers=2)
    records = [await make_backup(env, rid) for rid in env.rids for _ in range(2)]
    plain = [await read(env, r) for r in records]
    old_files = [archive_file(env, r) for r in records]
    await switch_on(env)
    assert env.api.encryption_status()["to_convert"] == 4
    first = await env.api.async_convert_archives(actor=ADMIN, limit=3)
    assert (first.converted, first.failed, first.remaining) == (3, 0, 1)
    await env.api.async_convert_archives(actor=ADMIN)
    status = env.api.encryption_status()
    assert (status["archives_encrypted"], status["archives_plain"]) == (4, 0)
    assert not any(p.exists() for p in old_files)
    assert [await read(env, r) for r in records] == plain
    # a restart: everything is still there and nothing was moved
    store = await reload_store(env)
    assert store.last_sweep.orphaned_moved == store.last_sweep.marked_missing == 0
    await store.vault.async_unlock(PASS)
    for record, data in zip(records, plain, strict=True):
        assert await store.async_read_artifact(record.backup_id, "archive") == data
    # off again: encrypted ones stay encrypted until converted back
    await env.api.async_encryption_disable(actor=ADMIN)
    assert env.api.encryption_status()["archives_encrypted"] == 4
    assert not (await make_backup(env)).artifacts["archive"].storage.encrypted
    await env.api.async_encryption_lock(actor=ADMIN)
    with pytest.raises(ArchiveLockedError):
        await env.api.async_convert_archives(actor=ADMIN)
    await env.api.async_encryption_unlock(PASS, actor=ADMIN)
    back = await env.api.async_convert_archives(actor=ADMIN)
    assert (back.converted, back.remaining) == (4, 0)
    assert [await read(env, r) for r in records] == plain
    assert [archive_file(env, r) for r in records] == old_files
    await stop(env)


async def test_convert_needs_the_passphrase_first(disks, tmp_path):
    env = await cm_env(disks, tmp_path)
    record = await make_backup(env)
    await switch_on(env)
    await env.api.async_encryption_lock(actor=ADMIN)
    with pytest.raises(ArchiveLockedError):
        await env.api.async_convert_archives(actor=ADMIN)
    assert (await read(env, record)).startswith(b"ARCHIVE")
    await stop(env)


async def test_failed_conversions_keep_the_old_archive(disks, tmp_path, monkeypatch):
    env = await cm_env(disks, tmp_path)
    record = await make_backup(env)
    data = await read(env, record)
    await switch_on(env)
    store = env.core.versions
    old = archive_file(env, record)

    async def expect_untouched() -> None:
        result = await env.api.async_convert_archives(actor=ADMIN)
        assert (result.converted, result.failed, result.remaining) == (0, 1, 1)
        assert archive_file(env, record) == old and old.exists()
        assert await read(env, record) == data
        assert [p.name for p in folder(env).iterdir() if "sealed" in p.name] == []

    with patch.object(vs, "_write_atomic", side_effect=OSError("disk full")):
        await expect_untouched()

    def torn(router_dir: str, locator: str) -> bytes:
        blob = real_read(router_dir, locator)
        return blob[:-3] if "sealed" in locator else blob

    real_read = vs._read_file
    with patch.object(vs, "_read_file", side_effect=torn):
        await expect_untouched()

    async def not_written(self: Any, _: Any) -> None:
        """Home Assistant logs a failed store write and does not raise."""

    with patch.object(type(store._catalog), "async_save", not_written):
        await expect_untouched()
    result = await env.api.async_convert_archives(actor=ADMIN)
    assert (result.converted, result.remaining) == (1, 0)
    assert await read(env, record) == data
    await stop(env)


async def test_crash_between_index_and_old_file(disks, tmp_path):
    """The plain copy left behind is removed; the encrypted file is used."""
    env = await cm_env(disks, tmp_path)
    record = await make_backup(env)
    data = await read(env, record)
    old = archive_file(env, record)
    await switch_on(env)
    with patch.object(vs, "_remove_files", return_value=0):
        await env.api.async_convert_archives(actor=ADMIN)
    assert old.exists() and archive_file(env, record).exists()
    os.utime(old, (1, 1))
    store = await reload_store(env)
    assert not old.exists()
    assert not (folder(env).parent / "orphaned").exists()
    await store.vault.async_unlock(PASS)
    assert await store.async_read_artifact(record.backup_id, "archive") == data
    await stop(env)


async def test_crash_before_the_index_change(disks, tmp_path):
    """The old plain file is the valid one; the unused new file goes away."""
    env = await cm_env(disks, tmp_path)
    record = await make_backup(env)
    old_index = json.loads(json.dumps(disks[CONFIG_CATALOG_STORE_KEY].data))
    content = archive_file(env, record).read_bytes()
    await switch_on(env)
    with patch.object(vs, "_remove_files", return_value=0):
        await env.api.async_convert_archives(actor=ADMIN)
    disks[CONFIG_CATALOG_STORE_KEY].data = old_index
    store = await reload_store(env)
    assert await store.async_read_artifact(record.backup_id, "archive") == content
    assert [p for p in folder(env).iterdir() if "sealed" in p.name] == []
    await stop(env)


async def test_version_deleted_while_converting(disks, tmp_path):
    env = await cm_env(disks, tmp_path)
    record = await make_backup(env)
    await switch_on(env)
    store = env.core.versions
    real = store._async_encode

    async def encode(*args: Any) -> Any:
        out = await real(*args)
        store._records.pop(record.backup_id)
        return out

    with patch.object(store, "_async_encode", encode):
        result = await env.api.async_convert_archives(actor=ADMIN)
    assert result.converted == 0
    assert [p for p in folder(env).iterdir() if "sealed" in p.name] == []
    await stop(env)


# -- lost or damaged key document ------------------------------------------------------


@pytest.mark.parametrize("how", ["deleted", "corrupt"])
async def test_lost_key_document_comes_back_from_the_archives(disks, tmp_path, how):
    env = await cm_env(disks, tmp_path)
    code = await switch_on(env)
    record = await make_backup(env)
    data = await read(env, record)
    disk = disks[CONFIG_ENCRYPTION_STORE_KEY]
    disk.data = None
    disk.corrupt = how == "corrupt"
    store = await reload_store(env)
    status = store.encryption_status()
    assert status["active"] and not status["damaged"]  # never silently off
    await store.vault.async_unlock(code)
    assert await store.async_read_artifact(record.backup_id, "archive") == data
    assert disk.data is not None
    await stop(env)


async def test_unusable_keys_never_fall_back_to_plain_text(disks, tmp_path):
    env = await cm_env(disks, tmp_path)
    await switch_on(env)  # on, but no archive holds the key yet
    disks[CONFIG_ENCRYPTION_STORE_KEY].corrupt = True
    env.core.versions.vault = (await reload_store(env)).vault
    assert env.api.encryption_status()["damaged"] is True
    with pytest.raises(StorageError):
        await make_backup(env)
    assert list(folder(env).glob("*.archive*")) == []
    # the administrator can switch it off and set it up again
    await env.api.async_encryption_disable(actor=ADMIN)
    assert not (await make_backup(env)).artifacts["archive"].storage.encrypted
    await switch_on(env)
    await stop(env)


async def test_key_document_that_is_not_written_does_not_switch_on(disks, tmp_path):
    env = await cm_env(disks, tmp_path)

    async def not_written(self: Any, _: Any) -> None:
        """A write Home Assistant only logs."""

    code = await env.api.async_encryption_prepare(PASS, actor=ADMIN)
    vault = env.core.versions.vault
    with (
        patch.object(type(vault._store), "async_save", not_written),
        pytest.raises(StorageError),
    ):
        await env.api.async_encryption_confirm(PASS, code, actor=ADMIN)
    assert env.api.encryption_status()["active"] is False
    await env.api.async_encryption_confirm(PASS, code, actor=ADMIN)
    await stop(env)


async def test_forgotten_passphrase_new_key_and_old_archives(disks, tmp_path):
    env = await cm_env(disks, tmp_path)
    old_code = await switch_on(env)
    old = await make_backup(env)
    data = await read(env, old)
    await env.api.async_encryption_lock(actor=ADMIN)
    await env.api.async_encryption_disable(actor=ADMIN)  # needs no passphrase
    await switch_on(env, "Eine ganz neue Leiter 8")
    new = await make_backup(env)
    assert (await read(env, new)).startswith(b"ARCHIVE")
    with pytest.raises(ArchiveLockedError):
        await read(env, old)
    status = env.api.encryption_status()
    assert (status["archives_locked"], status["to_convert"]) == (1, 1)
    # the old recovery code still opens it and moves it to the new key
    await env.api.async_encryption_unlock(old_code, actor=ADMIN)
    result = await env.api.async_convert_archives(actor=ADMIN)
    assert (result.converted, result.remaining) == (1, 0)
    await env.api.async_encryption_lock(actor=ADMIN)
    await env.api.async_encryption_unlock("Eine ganz neue Leiter 8", actor=ADMIN)
    assert await read(env, old) == data
    store = await reload_store(env)
    assert store.vault.status()["keys"] == 1  # the unused key is gone
    await stop(env)


async def test_change_the_passphrase_without_switching_off(disks, tmp_path):
    env = await cm_env(disks, tmp_path)
    old_code = await switch_on(env)
    record = await make_backup(env)
    data = await read(env, record)
    first = env.core.versions.vault.active_key_id
    new = "Eine ganz neue Leiter 8"

    # only whoever opens the current key may replace it
    await env.api.async_encryption_lock(actor=ADMIN)
    with pytest.raises(ArchiveLockedError):
        await env.api.async_encryption_prepare(new, actor=ADMIN)
    await env.api.async_encryption_unlock(PASS, actor=ADMIN)

    code = await env.api.async_encryption_prepare(new, actor=ADMIN)
    assert env.core.versions.vault.active_key_id == first  # nothing changed yet
    with pytest.raises(EncryptionStateError):
        await env.api.async_encryption_confirm(new, old_code, actor=ADMIN)
    assert env.core.versions.vault.active_key_id == first
    await env.api.async_encryption_confirm(new, code, actor=ADMIN)
    assert env.core.versions.vault.active_key_id != first
    # both keys are open: the older archives move along at once
    result = await env.api.async_convert_archives(actor=ADMIN)
    assert (result.converted, result.remaining) == (1, 0)

    await env.api.async_encryption_lock(actor=ADMIN)
    await env.api.async_encryption_unlock(new, actor=ADMIN)
    assert await read(env, record) == data
    steps = [
        e.data.get("step")
        for e in env.api.events()
        if e.type.endswith("encryption_changed")
    ]
    assert "passphrase_changed" in steps
    store = await reload_store(env)
    assert store.vault.status()["keys"] == 1  # the old key is forgotten
    with pytest.raises(PassphraseWrongError):
        await store.vault.async_unlock(PASS)
    await stop(env)


async def test_archives_of_removed_routers_are_sealed_too(
    disks, tmp_path, monkeypatch
):
    env = await cm_env(disks, tmp_path)
    record = await make_backup(env)
    data = await read(env, record)
    root = folder(env).parent
    name = archive_file(env, record).name
    leftovers = []
    for sub, suffix in (
        ("removed/" + record.router_id, ""),
        ("removed/" + record.router_id + ".1700000000", ""),
        ("orphaned/" + record.router_id, ".1700000000"),
    ):
        (root / sub).mkdir(parents=True)
        leftovers.append(root / sub / (name + suffix))
        leftovers[-1].write_bytes(data)
    foreign = root / "removed" / record.router_id / "notes.txt"
    foreign.write_bytes(b"mine")
    link = root / "orphaned" / record.router_id / ("bkp_" + "0" * 32 + ".archive")
    link.symlink_to(foreign)

    store = env.core.versions
    await store.async_sweep()
    assert store.encryption_status()["leftovers_plain"] == 3
    assert store.encryption_status()["to_convert"] == 0  # encryption is off
    await switch_on(env)
    assert store.encryption_status()["to_convert"] == 4

    # a file that does not read back stays plain
    real = vs._unseal_job
    monkeypatch.setattr(vs, "_unseal_job", lambda *a: b"wrong")
    result = await env.api.async_convert_archives(actor=ADMIN)
    assert (result.converted, result.failed, result.remaining) == (0, 4, 4)
    assert all(p.read_bytes() == data for p in leftovers)
    monkeypatch.setattr(vs, "_unseal_job", real)

    result = await env.api.async_convert_archives(actor=ADMIN, limit=2)
    assert (result.converted, result.remaining) == (2, 2)
    result = await env.api.async_convert_archives(actor=ADMIN)
    assert (result.converted, result.failed, result.remaining) == (2, 0, 0)
    assert not any(p.exists() for p in leftovers)
    for plain in leftovers:
        (sealed,) = plain.parent.glob("*archive-sealed-*")
        blob = sealed.read_bytes()
        head = crypto.read_header(blob)
        private = crypto.open_key(head.key, PASS)
        assert crypto.unseal(blob, private, head.subject) == data
        assert head.subject["router_id"] == record.router_id
    assert foreign.read_bytes() == b"mine" and link.is_symlink()
    await stop(env)


async def test_setup_begun_while_off_replaces_no_key(disks, tmp_path):
    env = await cm_env(disks, tmp_path)
    vault = env.core.versions.vault
    code = await env.api.async_encryption_prepare(PASS, actor=ADMIN)
    setup = vault._setup
    await env.api.async_encryption_confirm(PASS, code, actor=ADMIN)
    vault._setup = setup  # the same dialog sent twice
    with pytest.raises(EncryptionStateError):
        await env.api.async_encryption_confirm(PASS, code, actor=ADMIN)
    await stop(env)


async def test_no_secret_in_stores_events_and_logs(disks, tmp_path, caplog):
    caplog.set_level("DEBUG")
    env = await cm_env(disks, tmp_path)
    code = await switch_on(env)
    await make_backup(env)
    await env.api.async_encryption_lock(actor=ADMIN)
    with pytest.raises(PassphraseWrongError):
        await env.api.async_encryption_unlock("Falsche Leiter 99", actor=ADMIN)
    await env.api.async_encryption_unlock(PASS, actor=ADMIN)
    await env.core.async_flush()
    texts = [json.dumps(d.data) for d in disks.disks.values()]
    texts += [json.dumps(env.hass.fired, default=str), caplog.text]
    texts += [json.dumps(env.core.summary(), default=str)]
    texts += [json.dumps([e.to_dict() for e in env.api.events()], default=str)]
    for needle in (PASS, code, "Falsche Leiter 99"):
        assert not any(needle in t for t in texts), needle
    options = disks.options[CONFIG_ENCRYPTION_STORE_KEY]
    assert options == {"private": True, "atomic_writes": True}
    env.core.close()
    assert not env.core.versions.vault.is_open(env.core.versions.vault.active_key_id)
    await stop(env)


# -- routes: encryption, note, delete, compare -------------------------------------------


async def test_encryption_over_the_routes(disks, tmp_path):
    env = await cm_env(disks, tmp_path, options=ON)
    async with http(env.hass) as h:
        await backup(h, env.rid)
        resp = await h.post("/encryption/prepare", body={"passphrase": "short"})
        assert resp.status == 422
        assert resp.data["details"]["reason"] == "passphrase_too_short"
        resp = await h.post("/encryption/prepare", body={"passphrase": PASS})
        code = resp.data["recovery_code"]
        assert crypto.normalise_recovery_code(code)  # readable, not masked
        assert resp.headers["Cache-Control"] == "no-store"
        resp = await h.post(
            "/encryption/confirm", body={"passphrase": PASS, "recovery_code": code}
        )
        assert resp.status == 200 and resp.data["active"] is True, resp.body
        assert "recovery_code" not in resp.data
        resp = await h.post("/encryption/convert")
        assert (resp.data["converted"], resp.data["remaining"]) == (1, 0)
        versions = (await h.get(f"/routers/{env.rid}/versions")).data["versions"]
        assert versions[0]["encrypted"] is True
        resp = await h.post("/encryption/unlock", body={"secret": "x"})
        assert (resp.status, resp.data["code"]) == (422, "passphrase_wrong")
        for path, body in (
            ("/encryption/unlock", None),
            ("/encryption/unlock", {"secret": 5}),
            ("/encryption/unlock", {"secret": "x" * 401}),
            ("/encryption/lock", {"secret": "x"}),
            ("/encryption/nonsense", None),
        ):
            assert (await h.post(path, body=body)).status == 400, (path, body)
        assert (await h.post("/encryption/disable")).data["active"] is False
        h.bodies = [b for b in h.bodies if code.encode() not in b][-40:]
        h.assert_no_secret(PASS)
    await stop(env)


async def test_note_route(disks, tmp_path):
    env = await cm_env(disks, tmp_path, options=ON)
    async with http(env.hass) as h:
        bid = (await backup(h, env.rid))["backup_id"]
        resp = await h.post(f"/versions/{bid}/note", body={"note": " vor dem Umbau "})
        assert resp.data["note"] == "vor dem Umbau"
        assert (await reload_store(env)).get(bid).note == "vor dem Umbau"
        assert (await h.post(f"/versions/{bid}/note", body={})).status == 400
        for bad in ("x" * 201, "a\nb", 5):
            resp = await h.post(f"/versions/{bid}/note", body={"note": bad})
            assert resp.status == 400, bad
        resp = await h.post(f"/versions/{bid}/note", body={"note": ""})
        assert resp.data["note"] is None
    events = [e for e in env.api.events() if e.type.endswith("backup_note_changed")]
    assert [e.data["has_note"] for e in events] == [True, False]
    await stop(env)


async def test_delete_only_after_an_acknowledged_approval(disks, tmp_path, monkeypatch):
    no_min_gap(monkeypatch)
    env = await cm_env(disks, tmp_path, options=ON)
    async with http(env.hass) as h:
        first = (await backup(h, env.rid))["backup_id"]
        asked = (await h.post(f"/versions/{first}/delete")).data
        assert asked["last_version"] and asked["last_archive"] and asked["baseline"]
        second = (await backup(h, env.rid))["backup_id"]
        asked = (await h.post(f"/versions/{first}/delete")).data
        assert not (asked["last_version"] or asked["last_archive"] or asked["baseline"])
        aid = asked["approval_id"]
        execute, approve = f"/approvals/{aid}/execute", f"/approvals/{aid}/approve"
        assert (await h.post(execute)).status == 409  # not approved
        resp = await h.post(approve)
        assert (resp.status, resp.data["code"]) == (400, "delete_not_acknowledged")
        resp = await h.post(approve, body={"acknowledge_plaintext": True})
        assert resp.status == 400
        files = set(folder(env).iterdir())
        # stored files only: also while the backup option is off
        monkeypatch.setattr(env.runtime, "enabled", lambda _: False)
        resp = await h.post(approve, body={"acknowledge_delete": True})
        assert resp.status == 200
        assert set(folder(env).iterdir()) == files
        resp = await h.post(execute, user=OTHER_ADMIN_ID)  # requester only
        assert resp.status in (403, 409)
        resp = await h.post(execute)
        assert resp.status == 200 and resp.data["result"] == {"deleted": 1}
        assert (await h.post(execute)).status == 409  # once
        listed = (await h.get(f"/routers/{env.rid}/versions")).data["versions"]
        assert [v["backup_id"] for v in listed] == [second]
        assert not [p for p in folder(env).iterdir() if p.name.startswith(first)]
    monkeypatch.undo()
    await stop(env)


async def test_protected_version_cannot_be_deleted(disks, tmp_path):
    env = await cm_env(disks, tmp_path, options=ON)
    async with http(env.hass) as h:
        bid = (await backup(h, env.rid))["backup_id"]
        asked = (await h.post(f"/versions/{bid}/delete")).data
        await h.post(f"/versions/{bid}/protect", body={"protected": True})
        resp = await h.post(f"/versions/{bid}/delete")
        assert (resp.status, resp.data["code"]) == (409, "version_protected")
        # protected between request and execution: still refused
        aid = asked["approval_id"]
        await h.post(f"/approvals/{aid}/approve", body={"acknowledge_delete": True})
        resp = await h.post(f"/approvals/{aid}/execute")
        assert (resp.status, resp.data["code"]) == (409, "version_protected")
        assert (await h.get(f"/versions/{bid}")).status == 200
    await stop(env)


async def test_compare_two_routers_without_contacting_them(disks, tmp_path):
    env = await cm_env(disks, tmp_path, routers=2, options=ON)
    one, two = env.rids
    async with http(env.hass) as h:
        resp = await h.get("/compare", params={"left": one, "right": two})
        assert resp.status == 404
        assert resp.data["details"]["reason"] == "no_usable_version"
        left = (await backup(h, one))["backup_id"]
        right = (await backup(h, two))["backup_id"]
        calls = [c for c in env.provider.calls if c[0] != "compare"]
        resp = await h.get("/compare", params={"left": one, "right": right})
        assert resp.status == 200, resp.body
        assert resp.data["left"]["backup_id"] == left
        assert resp.data["right"]["router_id"] == two
        assert [c for c in env.provider.calls if c[0] != "compare"] == calls
        for params in (
            {"left": one},
            {"left": one, "right": one},
            {"left": "live", "right": two},
            {"left": left, "right": one},
        ):
            assert (await h.get("/compare", params=params)).status == 400, params
    assert env.router_calls() == []
    await stop(env)
