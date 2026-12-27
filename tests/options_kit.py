"""The options form without its sections, for tests of single fields."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.data_entry_flow import section


def flat_schema(schema: Any) -> dict[Any, Any]:
    """Key -> validator of every field, also those inside a section."""
    out: dict[Any, Any] = {}
    for key, value in schema.schema.items():
        if isinstance(value, section):
            out.update(value.schema.schema)
        else:
            out[key] = value
    return out


def flat_texts(step: Mapping[str, Any]) -> dict[str, dict[str, str]]:
    """``data`` and ``data_description`` of a step with all its sections."""
    out = {part: dict(step.get(part, {})) for part in ("data", "data_description")}
    for part, texts in out.items():
        for sec in step.get("sections", {}).values():
            texts.update(sec.get(part, {}))
    return out
