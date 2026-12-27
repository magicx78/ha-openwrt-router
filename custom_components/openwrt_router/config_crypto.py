"""Sealed router archives: format, keys and the standalone way to open them.

Why asymmetric: the daily backup runs without anybody at the keyboard. It
needs only the public key, which may lie on the disk. The private key exists
on the disk only wrapped, once by the user's passphrase and once by a
recovery code. Whoever copies the whole Home Assistant folder (or an old
Home Assistant backup) therefore gets no readable archive.

Every sealed file carries the wrapped private key itself. A single file plus
passphrase or recovery code is enough to open it, also without Home
Assistant and without this integration's stores::

    python3 config_crypto.py bkp_0123.archive-sealed

File layout (``sealed-v1``)::

    MAGIC | header length (4 bytes, big endian) | header (JSON) | ciphertext

* key pair X25519, one fresh ephemeral key per file, HKDF-SHA256,
  AES-256-GCM over the whole archive; everything before the ciphertext is
  authenticated, including the version the file belongs to.
* wraps: scrypt + AES-256-GCM over the 32 private bytes.

Standalone on purpose: standard library and ``cryptography`` (a dependency of
Home Assistant itself) only, no relative import, no logging, no network.
CPU-bound and blocking: callers run it in the executor.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import secrets
import struct
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC: Final = b"OWRTSEAL1\n"
FORMAT_VERSION: Final = 1
HEADER_MAX_BYTES: Final = 16 * 1024
KEY_BYTES: Final = 32
NONCE_BYTES: Final = 12
SALT_BYTES: Final = 16

WRAP_PASSPHRASE: Final = "passphrase"
WRAP_RECOVERY: Final = "recovery"

PASSPHRASE_MIN: Final = 12
PASSPHRASE_MAX: Final = 200
_PASSPHRASE_MIN_DISTINCT: Final = 5

# 64 MiB for about half a second on a small computer. The recovery code is
# random (150 bits), a costly derivation would add nothing there.
SCRYPT_PASSPHRASE: Final = (2**16, 8, 2)
SCRYPT_RECOVERY: Final = (2**14, 8, 1)
# Bounds for parameters read from a file (never let it ask for gigabytes).
_SCRYPT_MAX_N: Final = 2**18
_SCRYPT_MAX_R: Final = 16
_SCRYPT_MAX_P: Final = 4

# Crockford base32: no I, L, O, U; what people misread is mapped back.
_CODE_ALPHABET: Final = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_CODE_GROUPS: Final = 6
_CODE_GROUP: Final = 5
_CODE_FIX: Final = str.maketrans({"O": "0", "I": "1", "L": "1"})

_WRAP_INFO: Final = b"openwrt_router.wrap.v1|"
_SEAL_INFO: Final = b"openwrt_router.sealed.v1"


class SealError(Exception):
    """A sealed file or key document is damaged or of an unknown format."""


class WrongSecretError(Exception):
    """Neither passphrase nor recovery code: the wrapped key stays closed."""


@dataclass(frozen=True, slots=True)
class KeyBlock:
    """Public key and wrapped private key: safe to store, useless alone."""

    key_id: str
    public: bytes
    wraps: tuple[Mapping[str, Any], ...] = field(repr=False)

    def to_dict(self) -> dict[str, Any]:
        """JSON form (store document and file header)."""
        return {
            "id": self.key_id,
            "public": _b64(self.public),
            "wraps": [dict(w) for w in self.wraps],
        }

    @classmethod
    def from_dict(cls, data: Any) -> KeyBlock:
        """Checked inverse of :meth:`to_dict`; SealError if unusable."""
        if not isinstance(data, Mapping):
            raise SealError("key block is not an object")
        public = _unb64(data.get("public"), KEY_BYTES)
        wraps = data.get("wraps")
        if data.get("id") != key_id_of(public):
            raise SealError("key id does not match the public key")
        if not isinstance(wraps, list) or not wraps or len(wraps) > 4:
            raise SealError("key block has no wrapped key")
        if not all(isinstance(w, Mapping) for w in wraps):
            raise SealError("wrapped key is not an object")
        return cls(key_id=data["id"], public=public, wraps=tuple(wraps))


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(value: Any, length: int | None = None) -> bytes:
    if not isinstance(value, str):
        raise SealError("missing binary field")
    try:
        data = base64.b64decode(value.encode("ascii"), validate=True)
    except (binascii.Error, UnicodeEncodeError, ValueError):
        raise SealError("bad binary field") from None
    if length is not None and len(data) != length:
        raise SealError("binary field has a wrong length")
    return data


def key_id_of(public: bytes) -> str:
    """Public name of a key pair."""
    return hashlib.sha256(b"openwrt_router.key.v1|" + public).hexdigest()[:16]


# -- passphrase and recovery code ------------------------------------------------------


def normalise_passphrase(value: str) -> str:
    """Same bytes for the same typed text (composed umlauts, outer spaces)."""
    return unicodedata.normalize("NFC", value).strip()


def passphrase_problem(value: str) -> str | None:
    """Reason code why a new passphrase is refused, None if it is fine."""
    text = normalise_passphrase(value)
    if any(unicodedata.category(c) == "Cc" for c in text):
        return "passphrase_control_characters"
    if len(text) < PASSPHRASE_MIN:
        return "passphrase_too_short"
    if len(text) > PASSPHRASE_MAX:
        return "passphrase_too_long"
    if len(set(text)) < _PASSPHRASE_MIN_DISTINCT:
        return "passphrase_too_simple"
    return None


def new_recovery_code() -> str:
    """Random code to write down, e.g. ``7K3QX-…`` (six groups of five)."""
    return "-".join(
        "".join(secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_GROUP))
        for _ in range(_CODE_GROUPS)
    )


def normalise_recovery_code(value: str) -> str | None:
    """The code without separators, None if the text cannot be one."""
    text = "".join(value.split()).replace("-", "").upper().translate(_CODE_FIX)
    if len(text) != _CODE_GROUPS * _CODE_GROUP:
        return None
    return text if all(c in _CODE_ALPHABET for c in text) else None


# -- key pair --------------------------------------------------------------------------


def _derive(secret: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return Scrypt(salt=salt, length=KEY_BYTES, n=n, r=r, p=p).derive(
        secret.encode("utf-8")
    )


def _wrap(kind: str, secret: str, private: bytes, key_id: str) -> dict[str, Any]:
    n, r, p = SCRYPT_PASSPHRASE if kind == WRAP_PASSPHRASE else SCRYPT_RECOVERY
    salt, nonce = os.urandom(SALT_BYTES), os.urandom(NONCE_BYTES)
    aad = _WRAP_INFO + f"{kind}|{key_id}".encode()
    sealed = AESGCM(_derive(secret, salt, n, r, p)).encrypt(nonce, private, aad)
    return {
        "kind": kind,
        "kdf": "scrypt",
        "n": n,
        "r": r,
        "p": p,
        "salt": _b64(salt),
        "nonce": _b64(nonce),
        "data": _b64(sealed),
    }


def create_key(passphrase: str) -> tuple[KeyBlock, str]:
    """New key pair wrapped by ``passphrase`` and by a new recovery code.

    The private key itself is not returned: whoever wants it has to open a
    wrap, which proves that the wrap works.
    """
    private_key = X25519PrivateKey.generate()
    private = private_key.private_bytes_raw()
    public = private_key.public_key().public_bytes_raw()
    key_id = key_id_of(public)
    code = new_recovery_code()
    normal = normalise_recovery_code(code)
    assert normal is not None
    wraps = (
        _wrap(WRAP_PASSPHRASE, normalise_passphrase(passphrase), private, key_id),
        _wrap(WRAP_RECOVERY, normal, private, key_id),
    )
    return KeyBlock(key_id=key_id, public=public, wraps=wraps), code


def open_key(block: KeyBlock, secret: str, *, only: str | None = None) -> bytes:
    """The private key by passphrase or recovery code; WrongSecretError else."""
    candidates = {
        WRAP_RECOVERY: normalise_recovery_code(secret),
        WRAP_PASSPHRASE: normalise_passphrase(secret),
    }
    for kind, text in candidates.items():
        if not text or len(text) > PASSPHRASE_MAX or only not in (None, kind):
            continue
        for wrap in block.wraps:
            if wrap.get("kind") != kind:
                continue
            private = _unwrap(wrap, kind, text, block)
            if private is not None:
                return private
    raise WrongSecretError


def _unwrap(
    wrap: Mapping[str, Any], kind: str, secret: str, block: KeyBlock
) -> bytes | None:
    n, r, p = wrap.get("n"), wrap.get("r"), wrap.get("p")
    if (
        wrap.get("kdf") != "scrypt"
        or not all(type(v) is int for v in (n, r, p))
        or not (2 <= n <= _SCRYPT_MAX_N and n & (n - 1) == 0)
        or not (1 <= r <= _SCRYPT_MAX_R and 1 <= p <= _SCRYPT_MAX_P)
    ):
        raise SealError("unknown key derivation")
    salt = _unb64(wrap.get("salt"), SALT_BYTES)
    nonce = _unb64(wrap.get("nonce"), NONCE_BYTES)
    data = _unb64(wrap.get("data"))
    aad = _WRAP_INFO + f"{kind}|{block.key_id}".encode()
    try:
        private = AESGCM(_derive(secret, salt, n, r, p)).decrypt(nonce, data, aad)
    except InvalidTag:
        return None
    public = X25519PrivateKey.from_private_bytes(private).public_key()
    if public.public_bytes_raw() != block.public:
        raise SealError("wrapped key does not belong to the public key")
    return private


# -- files -----------------------------------------------------------------------------


def _file_cipher(
    shared: bytes, ephemeral: bytes, public: bytes
) -> tuple[AESGCM, bytes]:
    """Key and nonce of one file; the ephemeral key makes both unique."""
    material = HKDF(
        algorithm=hashes.SHA256(),
        length=KEY_BYTES + NONCE_BYTES,
        salt=ephemeral + public,
        info=_SEAL_INFO,
    ).derive(shared)
    return AESGCM(material[:KEY_BYTES]), material[KEY_BYTES:]


def seal(data: bytes, block: KeyBlock, subject: Mapping[str, str]) -> bytes:
    """Encrypt ``data``; ``subject`` names the version (readable, bound)."""
    ephemeral = X25519PrivateKey.generate()
    public = ephemeral.public_key().public_bytes_raw()
    header = json.dumps(
        {
            "v": FORMAT_VERSION,
            "key": block.to_dict(),
            "ephemeral": _b64(public),
            "subject": dict(subject),
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    prefix = MAGIC + struct.pack(">I", len(header)) + header
    shared = ephemeral.exchange(X25519PublicKey.from_public_bytes(block.public))
    cipher, nonce = _file_cipher(shared, public, block.public)
    return prefix + cipher.encrypt(nonce, data, prefix)


@dataclass(frozen=True, slots=True)
class SealedHeader:
    """What a sealed file says about itself without any secret."""

    key: KeyBlock
    ephemeral: bytes
    subject: Mapping[str, Any]
    length: int


def read_header(blob: bytes) -> SealedHeader:
    """Header of a sealed file (also of its first bytes); SealError if bad."""
    start = len(MAGIC) + 4
    if len(blob) < start or not blob.startswith(MAGIC):
        raise SealError("not a sealed archive")
    (size,) = struct.unpack(">I", blob[len(MAGIC) : start])
    if size > HEADER_MAX_BYTES or len(blob) < start + size:
        raise SealError("header is cut off")
    try:
        data = json.loads(blob[start : start + size])
    except (ValueError, RecursionError):
        raise SealError("header is not readable") from None
    if not isinstance(data, dict) or data.get("v") != FORMAT_VERSION:
        raise SealError("unknown format version")
    subject = data.get("subject")
    if not isinstance(subject, dict):
        raise SealError("header names no version")
    return SealedHeader(
        key=KeyBlock.from_dict(data.get("key")),
        ephemeral=_unb64(data.get("ephemeral"), KEY_BYTES),
        subject=subject,
        length=start + size,
    )


def unseal(
    blob: bytes, private: bytes, subject: Mapping[str, str] | None = None
) -> bytes:
    """Decrypt; SealError if damaged, foreign or (``subject``) swapped."""
    header = read_header(blob)
    if subject is not None and dict(header.subject) != dict(subject):
        raise SealError("the file belongs to another version")
    try:
        shared = X25519PrivateKey.from_private_bytes(private).exchange(
            X25519PublicKey.from_public_bytes(header.ephemeral)
        )
        cipher, nonce = _file_cipher(shared, header.ephemeral, header.key.public)
        return cipher.decrypt(nonce, blob[header.length :], blob[: header.length])
    except (InvalidTag, ValueError):
        raise SealError("the file is damaged or needs another key") from None


# -- standalone use --------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    """``python3 config_crypto.py FILE [-o OUT]``: open one sealed archive."""
    import argparse
    import getpass
    import sys

    parser = argparse.ArgumentParser(
        description="Open an encrypted router archive (.archive-sealed)."
    )
    parser.add_argument("file", help="the encrypted file")
    parser.add_argument(
        "-o", "--output", help="where to write the archive (default: FILE.tar.gz)"
    )
    args = parser.parse_args(argv)
    target = args.output or f"{args.file}.tar.gz"
    try:
        with open(args.file, "rb") as handle:
            blob = handle.read()
        header = read_header(blob)
        secret = getpass.getpass("Passphrase or recovery code: ")
        data = unseal(blob, open_key(header.key, secret))
        # Never overwrite; the content is secret: owner only.
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as out:
            out.write(data)
    except WrongSecretError:
        print("Wrong passphrase or recovery code.", file=sys.stderr)
        return 2
    except (SealError, OSError) as err:
        print(f"Not opened: {err}", file=sys.stderr)
        return 1
    print(f"Written: {target} (contains every secret of the router in plain text)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
