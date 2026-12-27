"""Keys of the encrypted router archives (opt-in, docs/configuration-manager.md).

CORE-INTERNAL. The vault knows which key seals new archives and holds the
private key in memory while an administrator has it unlocked. Format and
cryptography live in :mod:`config_crypto`; the files belong to the
:class:`VersionStore`, which asks the vault to seal and to open.

Rules (nobody may lose a backup through encryption):

* Off by default. Switching on takes two steps: :meth:`async_prepare` shows a
  recovery code, :meth:`async_confirm` wants passphrase AND code typed again
  and proves that both open the key. Until then nothing is encrypted.
* Changing the passphrase is the same two steps while the old key is open. It
  makes a new key, because every file carries its wrapped key: a copy of an
  old file still opens with the old passphrase.
* Existing archives stay as they are; converting them is a separate step.
* Every sealed file carries the wrapped key. If this store is lost, the keys
  come back from the files (:meth:`async_adopt`).
* Sealing never falls back to plain text silently: with an unusable key
  document the state is ``damaged`` and storing an archive fails visibly.
* Passphrase, recovery code and private key are never logged, stored, or put
  into an event; the private key is dropped after ``UNLOCK_SECONDS``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final

from homeassistant.core import HomeAssistant, callback

from . import config_crypto as crypto
from . import core_store
from .const import CONFIG_ENCRYPTION_STORE_MINOR_VERSION
from .core_errors import (
    ArchiveLockedError,
    EncryptionStateError,
    PassphraseWrongError,
    RateLimitedError,
    StorageError,
)
from .core_models import CONFIG_ENCRYPTION_STORE_KEY, CORE_STORE_VERSION

_LOGGER = logging.getLogger(__name__)

UNLOCK_SECONDS: Final = 15 * 60
SETUP_SECONDS: Final = 15 * 60
FREE_ATTEMPTS: Final = 5
_BACKOFF_FIRST_SECONDS: Final = 60
_BACKOFF_MAX_SECONDS: Final = 15 * 60


def migrate_encryption_store(
    old_major: int, old_minor: int, old_data: Any
) -> dict[str, Any]:
    """Store migration of the key document. v1.x: additive minors."""
    if old_major != CORE_STORE_VERSION or not isinstance(old_data, dict):
        raise NotImplementedError(f"encryption store version {old_major} unknown")
    return dict(old_data)


@dataclass(frozen=True, slots=True)
class _Setup:
    block: crypto.KeyBlock
    user_id: str | None
    expires_at: datetime
    replaces: str | None = None  # active key when the setup began


class BackupVault:
    """Which key seals, and the private keys while unlocked."""

    def __init__(self, hass: HomeAssistant, *, clock: Callable[[], datetime]) -> None:
        """Create a locked, inactive vault; :meth:`async_load` reads the keys."""
        self.hass = hass
        self._clock = clock
        # Wrapped private keys: owner-only file, never half written.
        self._store: Any = core_store.create_store(
            hass,
            CORE_STORE_VERSION,
            CONFIG_ENCRYPTION_STORE_KEY,
            minor_version=CONFIG_ENCRYPTION_STORE_MINOR_VERSION,
            migrate=migrate_encryption_store,
            private=True,
            atomic_writes=True,
        )
        self._keys: dict[str, crypto.KeyBlock] = {}
        self._active: str | None = None
        self._setup: _Setup | None = None
        self._private: dict[str, bytes] = {}
        self._unlocked_until: datetime | None = None
        self._timer: Any = None
        self._wrong = 0
        self._wait_until: datetime | None = None
        self.damaged = False
        self._no_document = False
        self.stats = {"unlocks": 0, "wrong_secrets": 0, "keys_recovered": 0}

    # -- load / save -----------------------------------------------------------------

    async def async_load(self) -> None:
        """Read the key document; an unusable one leaves ``damaged``."""
        loaded = await core_store.async_load_store(
            self.hass, self._store, CONFIG_ENCRYPTION_STORE_KEY
        )
        self.damaged = loaded.failed
        self._no_document = loaded.data is None
        data = loaded.data or {}
        raw = data.get("keys")
        for item in raw if isinstance(raw, list) else []:
            try:
                block = crypto.KeyBlock.from_dict(item)
            except crypto.SealError:
                self.damaged = True
                continue
            self._keys[block.key_id] = block
        active = data.get("active")
        if active is None:
            return
        if active in self._keys:
            self._active = active
        else:
            self.damaged = True

    async def async_adopt(
        self, needed: Mapping[str, crypto.KeyBlock | None], newest: str | None
    ) -> None:
        """Take keys back from sealed files after the key document was lost.

        ``needed``: key ids the index names, with the block found in a file.
        ``newest`` is the key of the newest sealed archive: only if the
        document itself was unusable it becomes the active key again.
        """
        if self._no_document and needed:
            self.damaged = True  # deleted file: never "off" by accident
        found = {
            key_id: block
            for key_id, block in needed.items()
            if block is not None and block.key_id == key_id
        }
        missing = {k: b for k, b in found.items() if k not in self._keys}
        if not self.damaged and not missing:
            return
        self._keys.update(missing)
        if self.damaged and newest in self._keys:
            self._active = newest
            self.damaged = False
        self.stats["keys_recovered"] += len(missing)
        _LOGGER.warning(
            "Backup encryption: %d key(s) read back from encrypted archives",
            len(missing),
        )
        if not self.damaged:
            await self._async_save(self._keys, self._active)

    async def async_forget_unused(self, used: set[str]) -> None:
        """Drop keys that neither seal nor open anything (startup only)."""
        keep = {k: b for k, b in self._keys.items() if k == self._active or k in used}
        if not self.damaged and len(keep) != len(self._keys):
            await self._async_save(keep, self._active)

    async def _async_save(
        self, keys: Mapping[str, crypto.KeyBlock], active: str | None
    ) -> None:
        """Write, read back, only then take over (HA only logs write errors)."""
        data = {"active": active, "keys": [b.to_dict() for b in keys.values()]}
        try:
            await self._store.async_save(data)
            written = await self._store.async_load()
        except Exception as err:
            raise StorageError(
                "The encryption keys could not be written",
                details={"cause": type(err).__name__},
            ) from err
        if written != data:
            raise StorageError(
                "The encryption keys were not written",
                details={"reason": "write_not_confirmed"},
            )
        self._keys = dict(keys)
        self._active = active

    # -- state -----------------------------------------------------------------------

    @property
    def active_key_id(self) -> str | None:
        """Key that seals new archives; None = new archives stay plain."""
        return self._active

    @property
    def known_key_ids(self) -> frozenset[str]:
        """Every key the vault can open with the right secret."""
        return frozenset(self._keys)

    def _fresh(self) -> None:
        if self._unlocked_until is not None and self._clock() >= self._unlocked_until:
            self.lock()

    def is_open(self, key_id: str | None) -> bool:
        """True while the private key of ``key_id`` is in memory."""
        self._fresh()
        return key_id in self._private

    def status(self) -> dict[str, Any]:
        """State for the panel and diagnostics (no key material)."""
        self._fresh()
        setup = self._setup
        return {
            "active": self._active is not None,
            "damaged": self.damaged,
            "unlocked": bool(self._private),
            "unlocked_until": self._unlocked_until,
            "setup_pending": setup is not None and self._clock() < setup.expires_at,
            "keys": len(self._keys),
        }

    # -- switching on and off ----------------------------------------------------------

    async def async_prepare(self, passphrase: str, *, user_id: str | None) -> str:
        """First step: new key, returns the recovery code (shown once).

        While the encryption is on this changes the passphrase: whoever does
        that has proven the current one (ArchiveLockedError otherwise).
        """
        if self._active is not None:
            self.require_open(self._active)
        problem = crypto.passphrase_problem(passphrase)
        if problem is not None:
            raise EncryptionStateError("The passphrase is not usable", reason=problem)
        block, code = await self.hass.async_add_executor_job(
            crypto.create_key, passphrase
        )
        self._setup = _Setup(
            block=block,
            user_id=user_id,
            expires_at=self._clock() + timedelta(seconds=SETUP_SECONDS),
            replaces=self._active,
        )
        return code

    async def async_confirm(
        self, passphrase: str, recovery_code: str, *, user_id: str | None
    ) -> None:
        """Second step: both secrets typed again must open the key."""
        setup = self._setup
        if (
            setup is None
            or setup.user_id != user_id
            or self._clock() >= setup.expires_at
        ):
            raise EncryptionStateError(
                "The setup expired; start again", reason="setup_expired"
            )
        self._check_wait()
        private = b""
        for only, secret, reason in (
            (crypto.WRAP_PASSPHRASE, passphrase, "passphrase_mismatch"),
            (crypto.WRAP_RECOVERY, recovery_code, "recovery_code_mismatch"),
        ):
            opened = await self._async_open(setup.block, secret, only=only)
            if opened is None:
                self._count_wrong()
                raise EncryptionStateError(
                    "This does not match the first step", reason=reason
                )
            private = opened
        if self._active != setup.replaces or self._setup is not setup:
            raise EncryptionStateError(
                "The encryption is already on", reason="already_on"
            )
        block = setup.block
        await self._async_save({**self._keys, block.key_id: block}, block.key_id)
        self._setup = None
        self.damaged = False
        self._open({block.key_id: private})

    async def async_disable(self) -> None:
        """New archives are plain again; sealed ones keep their key."""
        if self._active is None and not self.damaged:
            raise EncryptionStateError("The encryption is off", reason="off")
        await self._async_save(self._keys, None)
        self.damaged = False

    # -- unlocking -------------------------------------------------------------------

    async def async_unlock(self, secret: str) -> None:
        """Open every key this passphrase or recovery code fits."""
        if not self._keys:
            raise EncryptionStateError("There is no key to open", reason="off")
        self._check_wait()
        opened: dict[str, bytes] = {}
        for key_id, block in list(self._keys.items()):
            private = await self._async_open(block, secret)
            if private is not None:
                opened[key_id] = private
        if not opened:
            self._count_wrong()
            raise PassphraseWrongError("Neither the passphrase nor the recovery code")
        self._open(opened)

    async def _async_open(
        self, block: crypto.KeyBlock, secret: str, *, only: str | None = None
    ) -> bytes | None:
        def job() -> bytes | None:
            try:
                return crypto.open_key(block, secret, only=only)
            except crypto.WrongSecretError:
                return None

        try:
            return await self.hass.async_add_executor_job(job)
        except crypto.SealError as err:
            _LOGGER.warning("Backup encryption: a stored key is damaged (%s)", err)
            return None

    def _open(self, keys: Mapping[str, bytes]) -> None:
        self._wrong = 0
        self._wait_until = None
        self._private.update(keys)
        self.stats["unlocks"] += 1
        self.touch()

    @callback
    def touch(self) -> None:
        """Restart the unlock time (unlocking, converting many archives)."""
        if not self._private:
            return
        self._cancel_timer()
        self._unlocked_until = self._clock() + timedelta(seconds=UNLOCK_SECONDS)
        self._timer = self.hass.loop.call_later(UNLOCK_SECONDS, self.lock)

    @callback
    def lock(self) -> None:
        """Drop the private keys from memory."""
        self._cancel_timer()
        self._private = {}
        self._unlocked_until = None

    @callback
    def close(self) -> None:
        """Core shutdown: no key and no timer stay behind."""
        self.lock()
        self._setup = None

    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _check_wait(self) -> None:
        if self._wait_until is None:
            return
        left = (self._wait_until - self._clock()).total_seconds()
        if left > 0:
            raise RateLimitedError(
                "Too many wrong attempts", retry_after=left, details={"reason": "wait"}
            )

    def _count_wrong(self) -> None:
        self._wrong += 1
        self.stats["wrong_secrets"] += 1
        over = self._wrong - FREE_ATTEMPTS
        if over >= 0:
            seconds = min(_BACKOFF_FIRST_SECONDS * 2**over, _BACKOFF_MAX_SECONDS)
            self._wait_until = self._clock() + timedelta(seconds=seconds)

    # -- files -----------------------------------------------------------------------

    def sealing_key(self) -> crypto.KeyBlock | None:
        """Key for a new archive, None = plain; StorageError while damaged."""
        if self.damaged:
            raise StorageError(
                "The encryption keys are unreadable; the archive is not stored "
                "in plain text instead",
                details={"reason": "encryption_damaged"},
            )
        return None if self._active is None else self._keys[self._active]

    def require_open(self, key_id: str | None) -> bytes:
        """Private key of ``key_id``; ArchiveLockedError while locked."""
        if not self.is_open(key_id):
            raise ArchiveLockedError(
                "The archive is encrypted; enter the passphrase first",
                details={
                    "reason": "locked" if key_id in self._keys else "unknown_key",
                },
            )
        return self._private[str(key_id)]


__all__ = ["BackupVault", "migrate_encryption_store"]
