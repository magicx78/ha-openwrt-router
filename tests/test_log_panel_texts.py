"""The log page has a German text for everything ``router_log_model`` produces.

``LOG_TITLE`` in ``frontend/topology/src/log/logTexts.ts`` names every known
code, ``FIELD_NAME`` every field a row can carry. The page would otherwise show
a bare code. Lines are read as text, so both tables keep one entry per line
(``LOG_TITLE``) or ``key: 'text'`` pairs (``FIELD_NAME``).
"""

from __future__ import annotations

import inspect
import re
from pathlib import Path

from custom_components.openwrt_router import router_log_model as model

_TEXTS = (
    Path(model.__file__).parent / "frontend/topology/src/log/logTexts.ts"
).read_text(encoding="utf-8")


def _table(name: str) -> str:
    match = re.search(rf"export const {name}[^{{]*\{{(.*?)\n\}};", _TEXTS, re.S)
    assert match, name
    return match.group(1)


def test_every_code_has_a_title_and_no_title_is_left_over() -> None:
    titles = dict(re.findall(r"^  '([^']+)': '(.+)',$", _table("LOG_TITLE"), re.M))
    assert set(titles) == set(model.CODES) | set(model.PRESENCE_CODES)
    assert len(set(titles.values())) == len(titles), "two codes read the same"


def test_every_field_of_a_row_has_a_name() -> None:
    names = set(re.findall(r"(\w+): '", _table("FIELD_NAME")))
    written = set(re.findall(r'\bout\["(\w+)"\]\s*=', inspect.getsource(model)))
    assert written, "the model no longer writes fields this way"
    assert written | set(model._KEEP_FIELDS) <= names
