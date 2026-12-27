"""Die KI-Prompts der README nennen nur Knöpfe, die es in der Integration gibt."""

from __future__ import annotations

import json
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")
PROMPTS = re.findall(r"```text\n(.*?)```", README, re.S)
# Reihenfolge in der README: Installation de/en, Verbinden de/en.
LANGS = ["de", "en", "de", "en"]


def _translations(lang: str) -> dict:
    path = ROOT / "custom_components/openwrt_router/translations" / f"{lang}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _find(node: object, key: str) -> list[str]:
    """Alle Texte unter ``key``, egal in welchem Abschnitt der Optionen."""
    if not isinstance(node, dict):
        return []
    found = [v for k, v in node.items() if k == key and isinstance(v, str)]
    return found + [t for v in node.values() for t in _find(v, key)]


def test_four_prompts() -> None:
    assert len(PROMPTS) == 4


@pytest.mark.parametrize("index", [0, 1])
def test_install_prompt_names_real_buttons(index: int) -> None:
    data = _translations(LANGS[index])
    menu = data["config"]["step"]["rights_ok"]["menu_options"]
    prompt = PROMPTS[index]
    assert data["selector"]["device_kind"]["options"]["router_guided"] in prompt
    assert menu["finish_unchanged"] in prompt
    assert menu["rights_setup"].split(" (")[0] in prompt


@pytest.mark.parametrize("index", [2, 3])
def test_connect_prompt_names_real_switch_and_url(index: int) -> None:
    data = _translations(LANGS[index])
    prompt = PROMPTS[index]
    labels = _find(data["options"], "llm_connector_enabled")
    assert any(text.split(" (llm_")[0] in prompt for text in labels)
    assert data["issues"]["llm_connector_mcp_exposure"]["title"] in prompt
    assert "/api/mcp/openwrt_router" in prompt


@pytest.mark.parametrize("index", range(4))
def test_prompt_keeps_secrets_out_of_the_chat(index: int) -> None:
    rule = {
        "de": "Frage mich nie nach Passwörtern, Tokens oder Schlüsseln.",
        "en": "Never ask me for passwords, tokens or keys.",
    }
    assert rule[LANGS[index]] in PROMPTS[index]


def test_linked_repo_files_exist() -> None:
    links = re.findall(r"ha-openwrt-router/blob/main/([\w./-]+)", "\n".join(PROMPTS))
    assert links
    assert all((ROOT / link).is_file() for link in links)


def test_options_link_to_the_connect_prompt() -> None:
    from custom_components.openwrt_router.config_flow import _LLM_PROMPT_URL

    anchor = _LLM_PROMPT_URL.split("#", 1)[1]
    slugs = [
        re.sub(r"[^\w\- ]", "", line.lstrip("#").strip().lower()).replace(" ", "-")
        for line in README.splitlines()
        if line.startswith("#")
    ]
    assert anchor in slugs
    for lang in ("de", "en"):
        texts = _find(_translations(lang)["options"], "llm_connector_enabled")
        assert any("({prompt_url})" in text for text in texts)
