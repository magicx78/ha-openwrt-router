"""Manufacturer of a network device from its MAC address (pure, no HA).

The first 24, 28 or 36 bits of a MAC belong to a manufacturer. The public
IEEE lists ship with the integration (``oui_data.bin``, built by
``scripts/build_oui_table.py``): the lookup is local and no address leaves
Home Assistant. The name is that of the network chip or module, which is not
always the brand on the device.

File, gzip-compressed, little-endian::

    8s   magic
    4 I  number of 24, 28 and 36 bit prefixes, number of names
    I[] I[] Q[]   prefixes, each list sorted
    H[] H[] H[]   index of the name of each prefix
    I[]           start of each name in the text, plus its end
    text          UTF-8
"""

from __future__ import annotations

import gzip
import logging
import struct
import sys
from array import array
from bisect import bisect_left
from pathlib import Path

from .mac_utils import is_locally_administered

_LOGGER = logging.getLogger(__name__)

_DATA_FILE = Path(__file__).with_name("oui_data.bin")
_MAGIC = b"OWOUI1\0\0"
_HEADER = struct.Struct("<8s4I")
_DIGITS = (6, 7, 9)  # hex digits of a 24, 28 and 36 bit prefix


class OuiTable:
    """The packed lists: about 1 MB instead of a dict with 58 000 entries."""

    def __init__(self, raw: bytes) -> None:
        """Read the uncompressed file; ValueError when it is damaged."""
        try:
            magic, *counts, names = _HEADER.unpack_from(raw)
        except struct.error as err:
            raise ValueError("header") from err
        if magic != _MAGIC:
            raise ValueError("magic")
        pos = _HEADER.size

        def take(code: str, count: int) -> array:
            nonlocal pos
            part = array(code)
            end = pos + count * part.itemsize
            if end > len(raw):
                raise ValueError("too short")
            part.frombytes(raw[pos:end])
            if sys.byteorder == "big":
                part.byteswap()
            pos = end
            return part

        self._prefixes = [take(c, n) for c, n in zip("IIQ", counts, strict=True)]
        self._indexes = [take("H", n) for n in counts]
        self._starts = take("I", names + 1)
        self._text = raw[pos:]
        if self._starts[-1] != len(self._text):
            raise ValueError("text")

    def __len__(self) -> int:
        """Number of prefixes."""
        return sum(len(p) for p in self._prefixes)

    def find(self, digits: str) -> str | None:
        """Name for a MAC as 12 hex digits; the longest prefix wins."""
        for length, prefixes, indexes in reversed(
            list(zip(_DIGITS, self._prefixes, self._indexes, strict=True))
        ):
            key = int(digits[:length], 16)
            pos = bisect_left(prefixes, key)
            if pos < len(prefixes) and prefixes[pos] == key:
                i = indexes[pos]
                return self._text[self._starts[i] : self._starts[i + 1]].decode()
        return None


def _load() -> OuiTable | None:
    try:
        return OuiTable(gzip.decompress(_DATA_FILE.read_bytes()))
    except (OSError, EOFError, ValueError) as err:
        # Only the manufacturer is missing then; everything else works.
        _LOGGER.warning("Manufacturer list not readable: %s", type(err).__name__)
        return None


# Read on import: Home Assistant imports integrations outside the event loop,
# a lookup during a poll must not touch the disk.
_TABLE = _load()


def lookup_vendor(mac: str | None) -> str | None:
    """Manufacturer for a full MAC address, or None if there is none.

    None as well for a private (randomised) address: it belongs to nobody.
    """
    if _TABLE is None or not isinstance(mac, str) or is_locally_administered(mac):
        return None
    digits = "".join(c for c in mac.lower() if c in "0123456789abcdef")
    return _TABLE.find(digits) if len(digits) == 12 else None
