"""LLM connector v1: the output layer (pure functions, no HA import).

Every answer of a connector tool is built here (plan 2026-12-07, concept
sections 4.1 and 5):

* the envelope ``{as_of, sources, gaps, truncated, items}`` (an optional
  ``summary`` for counts that belong to no single item, ``hint`` when the
  list was cut);
* ``device_ref``: a client named by its MAC becomes ``cli_<16 hex>`` under
  the connector's OWN module key, so it never links to the Time Machine's
  ``tmc_`` pseudonym;
* foreign text (host names, SSIDs, router names and model texts) is
  NFKC-normalised, loses control, format and other invisible characters and
  line breaks, has every MAC-shaped part replaced by ``[mac]`` (also glued
  to a name, as in ``shellyplus1pm-<12 hex>``, and a six-character MAC
  suffix such as ``shelly1-<6 hex>``) and is then cut to 64 characters;
  it is only ever placed in the ``untrusted`` sub-object;
* :func:`finalize` is the last barrier: ``mask_for_output(..., macs=True)``,
  at most 16 gaps, the 6 KB limit (items, the lists of one large item, then
  the lists of ``summary`` are cut, ``truncated`` set) and a final check that no MAC address shape is
  left anywhere in the JSON.
"""

from __future__ import annotations

import json
import logging
import math
import re
import unicodedata
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, tzinfo
from typing import Any, Final

from .core_masking import MAC_IN_TEXT_RE, mask_for_output, pseudonymise_identifier

_LOGGER = logging.getLogger(__name__)

MAX_RESPONSE_BYTES: Final = 6144
MAX_TEXT_CHARS: Final = 64
MAX_UNTRUSTED_LIST: Final = 8
MAX_GAPS: Final = 16
MORE_GAPS: Final = "more_gaps"
MAC_PLACEHOLDER: Final = "[mac]"
TRUNCATED_HINT: Final = (
    "The list was cut (limit or answer size); a narrower filter or another "
    "limit returns the rest."
)

ERROR_OUTPUT_TOO_LARGE: Final = "output_too_large"
ERROR_OUTPUT_REJECTED: Final = "output_rejected"

# line and paragraph breaks become a space, every other control or format
# character (C*: Cc, Cf such as bidi overrides and zero-width, Cs, Co, Cn)
# is dropped
_BREAKS: Final = frozenset("\n\r\t\x0b\x0c\x1c\x1d\x1e\x85  ")
_SPACES_RE: Final = re.compile(r"\s+")
# invisible characters that are no C* category: Unicode Default_Ignorable_Code_Point
# (variation selectors, Hangul fillers, the combining grapheme joiner, tags, ...)
# plus the braille blank U+2800
_HIDDEN_RANGES: Final = (
    (0x00AD, 0x00AD),
    (0x034F, 0x034F),
    (0x061C, 0x061C),
    (0x115F, 0x1160),
    (0x17B4, 0x17B5),
    (0x180B, 0x180F),
    (0x200B, 0x200F),
    (0x202A, 0x202E),
    (0x2060, 0x206F),
    (0x2800, 0x2800),
    (0x3164, 0x3164),
    (0xFE00, 0xFE0F),
    (0xFEFF, 0xFEFF),
    (0xFFA0, 0xFFA0),
    (0xFFF0, 0xFFF8),
    (0x1BCA0, 0x1BCA3),
    (0x1D173, 0x1D17A),
    (0xE0000, 0xE0FFF),
)
# a MAC in any spelling, also glued to a name ("esp_<12 hex>"): six hex
# pairs with or without ":", "-", ".", "_" or " " between them, or the Cisco
# form; longer hex runs (ids, pseudonyms) are no MAC
MAC_LIKE_RE: Final = re.compile(
    r"(?<![0-9a-f])(?:(?:[0-9a-f]{2}[:\-._ ]?){5}[0-9a-f]{2}"
    r"|[0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4})(?![0-9a-f])",
    re.IGNORECASE,
)
# the last three bytes of a MAC as a name suffix ("shelly1-A1B2C3",
# "tasmota-<6 hex>-1234"): exactly six hex characters after "-" or "_" at the
# end of a word, with at least one digit (so "-facade" stays a word)
MAC_SUFFIX_RE: Final = re.compile(
    r"(?<=[-_])(?=[0-9a-f]{0,5}[0-9])[0-9a-f]{6}(?![^\W_])", re.IGNORECASE
)


class OutputError(Exception):
    """An answer that must not leave; ``code`` is the fixed error code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def clean_text(value: Any, limit: int = MAX_TEXT_CHARS) -> str | None:
    """Foreign text for the ``untrusted`` block, or None.

    Strings and numbers only (no bool, no container). NFKC first; line
    breaks become a space, control, format and other invisible characters
    are dropped, whitespace runs collapse, every MAC-shaped part and short
    MAC suffix becomes ``[mac]`` (before the cut, so no half MAC is left),
    then the result is cut to ``limit`` and checked once more. Empty ->
    None.
    """
    if isinstance(value, bool) or not isinstance(value, str | int | float):
        return None
    chars: list[str] = []
    for char in unicodedata.normalize("NFKC", str(value)):
        if char in _BREAKS:
            chars.append(" ")
        elif not _hidden(char):
            chars.append(char)
    text = _mask_macs(_SPACES_RE.sub(" ", "".join(chars)).strip())
    # once more after the cut: cutting a longer hex run can leave a MAC
    return _mask_macs(text[:limit]).strip() or None


def _mask_macs(text: str) -> str:
    text = MAC_LIKE_RE.sub(MAC_PLACEHOLDER, text)
    return MAC_SUFFIX_RE.sub(MAC_PLACEHOLDER, text)


def _hidden(char: str) -> bool:
    if unicodedata.category(char).startswith("C"):
        return True
    point = ord(char)
    return any(low <= point <= high for low, high in _HIDDEN_RANGES)


def has_mac_shape(text: str) -> bool:
    """True if ``text`` holds a MAC in any spelling (see MAC_LIKE_RE)."""
    return MAC_LIKE_RE.search(text) is not None


def untrusted(**values: Any) -> dict[str, Any]:
    """The ``untrusted`` sub-object: cleaned strings (or short lists of them)."""
    block: dict[str, Any] = {}
    for name, value in values.items():
        if isinstance(value, list | tuple):
            cleaned = [c for v in value if (c := clean_text(v)) is not None]
            if cleaned:
                block[name] = cleaned[:MAX_UNTRUSTED_LIST]
            continue
        text = clean_text(value)
        if text is not None:
            block[name] = text
    return block


def device_ref(mac: Any, key: bytes) -> str | None:
    """``cli_<16 hex>`` for a client MAC under the connector key; None if
    ``mac`` is not a MAC address."""
    if not isinstance(mac, str):
        return None
    try:
        return pseudonymise_identifier("client", mac, key)
    except (TypeError, ValueError):
        return None


def iso_time(value: Any, tz: tzinfo = UTC) -> str | None:
    """ISO-8601 with offset (seconds) for a datetime, epoch or ISO string.

    A naive datetime counts as UTC. Anything else (bool, NaN, text that is
    no time) gives None.
    """
    when: datetime | None = None
    if isinstance(value, datetime):
        when = value
    elif isinstance(value, int | float) and not isinstance(value, bool):
        if not math.isfinite(value):
            return None
        try:
            when = datetime.fromtimestamp(value, UTC)
        except (OverflowError, OSError, ValueError):
            return None
    elif isinstance(value, str) and value:
        try:
            when = datetime.fromisoformat(value)
        except ValueError:
            return None
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return when.astimezone(tz).isoformat(timespec="seconds")


def envelope(
    items: Iterable[Mapping[str, Any]],
    *,
    as_of: datetime,
    sources: Iterable[str],
    gaps: Iterable[str],
    summary: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The fixed answer shape (``summary`` only when given)."""
    body: dict[str, Any] = {
        "as_of": iso_time(as_of, as_of.tzinfo or UTC),
        "sources": sorted(set(sources)),
        "gaps": sorted(set(gaps)),
        "truncated": False,
        "items": [dict(item) for item in items],
    }
    if summary is not None:
        body["summary"] = dict(summary)
    return body


def encoded_size(payload: Any) -> int:
    """Bytes of the JSON the MCP server sends (``ensure_ascii=False``)."""
    return len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))


def finalize(payload: Mapping[str, Any]) -> tuple[dict[str, Any], int]:
    """Masked, size-limited copy of an envelope and its size in bytes.

    OutputError ``output_too_large`` when even without items it exceeds the
    limit, ``output_rejected`` when a MAC address shape survived masking
    (e.g. as a mapping key). The input is never changed.
    """
    data = dict(mask_for_output(payload, macs=True))
    gaps = data.get("gaps")
    if isinstance(gaps, list) and len(gaps) > MAX_GAPS:
        data["gaps"] = [*gaps[:MAX_GAPS], MORE_GAPS]
    size = encoded_size(data)
    if size > MAX_RESPONSE_BYTES:
        data = _cut(data)
        size = encoded_size(data)
        if size > MAX_RESPONSE_BYTES:
            raise OutputError(ERROR_OUTPUT_TOO_LARGE)
    if MAC_IN_TEXT_RE.search(json.dumps(data, ensure_ascii=False)) is not None:
        _LOGGER.warning("LLM connector: an answer with a MAC address was refused")
        raise OutputError(ERROR_OUTPUT_REJECTED)
    return data, size


def _cut(data: dict[str, Any]) -> dict[str, Any]:
    """Keep the leading items that fit; mark the answer as truncated."""
    items = list(data.get("items") or [])
    data = {**data, "truncated": True, "hint": TRUNCATED_HINT, "items": []}
    budget = MAX_RESPONSE_BYTES - encoded_size(data)
    kept: list[Any] = []
    for item in items:
        # ", " between two items, nothing before the first
        cost = encoded_size(item) + (2 if kept else 0)
        if cost > budget:
            if not kept and (shrunk := _shrink(item, budget)) is not None:
                kept.append(shrunk)  # one large item: its lists are cut
            break
        kept.append(item)
        budget -= cost
    data["items"] = kept
    while kept and encoded_size(data) > MAX_RESPONSE_BYTES:
        kept.pop()
    return _cut_summary(data)


def _shrink(item: Any, budget: int) -> dict[str, Any] | None:
    """``item`` with its longest lists cut from the end until it fits; None
    if it has no list left to cut."""
    if not isinstance(item, Mapping):
        return None
    shrunk = dict(item)
    while encoded_size(shrunk) > budget:
        longest = max(
            (k for k, v in shrunk.items() if isinstance(v, list) and v),
            key=lambda k: encoded_size(shrunk[k]),
            default=None,
        )
        if longest is None:
            return None
        shrunk[longest] = shrunk[longest][:-1]
    return shrunk


def _cut_summary(data: dict[str, Any]) -> dict[str, Any]:
    """Still too large without items: shorten the lists of ``summary``."""
    summary = data.get("summary")
    if encoded_size(data) <= MAX_RESPONSE_BYTES or not isinstance(summary, Mapping):
        return data
    summary = dict(summary)
    data["summary"] = summary
    for key in [k for k, v in summary.items() if isinstance(v, list)]:
        values = list(summary[key])
        while values and encoded_size(data) > MAX_RESPONSE_BYTES:
            values.pop()
            summary[key] = values
    return data


__all__ = [
    "ERROR_OUTPUT_REJECTED",
    "ERROR_OUTPUT_TOO_LARGE",
    "MAC_LIKE_RE",
    "MAC_PLACEHOLDER",
    "MAC_SUFFIX_RE",
    "MAX_GAPS",
    "MAX_RESPONSE_BYTES",
    "MAX_TEXT_CHARS",
    "OutputError",
    "clean_text",
    "device_ref",
    "encoded_size",
    "envelope",
    "finalize",
    "has_mac_shape",
    "iso_time",
    "untrusted",
]
