"""LLM connector v1: the output layer (pure functions, no HA import).

Every answer of a connector tool is built here (plan 2026-12-07, concept
sections 4.1 and 5):

* the envelope ``{as_of, sources, gaps, truncated, items}`` (an optional
  ``summary`` for counts that belong to no single item, ``hint`` when the
  list was cut);
* ``device_ref``: a client named by its MAC becomes ``cli_<16 hex>`` under
  the connector's OWN module key, so it never links to the Time Machine's
  ``tmc_`` pseudonym;
* foreign text (host names, SSIDs, router names and model texts) is cut to
  64 characters, loses control and format characters and line breaks, and
  is only ever placed in the ``untrusted`` sub-object of an item;
* :func:`finalize` is the last barrier: ``mask_for_output(..., macs=True)``,
  the 6 KB limit (items are cut, ``truncated`` set) and a final check that
  no MAC address shape is left anywhere in the JSON.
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
TRUNCATED_HINT: Final = (
    "The list was cut to fit the size limit; a narrower filter or a smaller "
    "limit returns the rest."
)

ERROR_OUTPUT_TOO_LARGE: Final = "output_too_large"
ERROR_OUTPUT_REJECTED: Final = "output_rejected"

# line and paragraph breaks become a space, every other control or format
# character (C*: Cc, Cf such as bidi overrides and zero-width, Cs, Co, Cn)
# is dropped
_BREAKS: Final = frozenset("\n\r\t\x0b\x0c\x1c\x1d\x1e\x85  ")
_SPACES_RE: Final = re.compile(r"\s+")


class OutputError(Exception):
    """An answer that must not leave; ``code`` is the fixed error code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def clean_text(value: Any) -> str | None:
    """Foreign text for the ``untrusted`` block, or None.

    Strings and numbers only (no bool, no container); line breaks become a
    space, other control/format characters are dropped, whitespace runs
    collapse, the result is cut to MAX_TEXT_CHARS. Empty -> None.
    """
    if isinstance(value, bool) or not isinstance(value, str | int | float):
        return None
    chars: list[str] = []
    for char in str(value):
        if char in _BREAKS:
            chars.append(" ")
        elif not unicodedata.category(char).startswith("C"):
            chars.append(char)
    text = _SPACES_RE.sub(" ", "".join(chars)).strip()
    return text[:MAX_TEXT_CHARS].strip() or None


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
            break
        kept.append(item)
        budget -= cost
    data["items"] = kept
    while kept and encoded_size(data) > MAX_RESPONSE_BYTES:
        kept.pop()
    return data


__all__ = [
    "ERROR_OUTPUT_REJECTED",
    "ERROR_OUTPUT_TOO_LARGE",
    "MAX_RESPONSE_BYTES",
    "MAX_TEXT_CHARS",
    "OutputError",
    "clean_text",
    "device_ref",
    "encoded_size",
    "envelope",
    "finalize",
    "iso_time",
    "untrusted",
]
