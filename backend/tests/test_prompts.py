"""The prompt files in app/prompts/<lang>/ must match across languages."""

import string

import pytest
import yaml

from app.prompts import LANGUAGES, PROMPTS_DIR, load_prompts


def _files(lang: str) -> set[str]:
    return {p.name for p in (PROMPTS_DIR / lang).glob("*.yaml")}


def _shape(value, path=""):
    """Key paths of a prompt file; lists count by length (they are unpacked by position)."""
    if isinstance(value, dict):
        out = set()
        for key, child in value.items():
            out |= _shape(child, f"{path}.{key}" if path else str(key))
        return out
    if isinstance(value, list):
        return {f"{path}[{len(value)}]"}
    return {path}


def _placeholders(value) -> set[str]:
    if isinstance(value, dict):
        return set().union(*(_placeholders(v) for v in value.values()))
    if isinstance(value, list):
        return set().union(*(_placeholders(v) for v in value))
    return {name for _, name, _, _ in string.Formatter().parse(value) if name}


def test_all_languages_have_the_same_files():
    base = _files(LANGUAGES[0])
    assert base
    for lang in LANGUAGES[1:]:
        assert _files(lang) == base


@pytest.mark.parametrize("name", sorted(_files(LANGUAGES[0])))
def test_prompt_files_have_the_same_keys_and_placeholders(name):
    data = {
        lang: yaml.safe_load((PROMPTS_DIR / lang / name).read_text(encoding="utf-8"))
        for lang in LANGUAGES
    }
    base = data[LANGUAGES[0]]
    for lang in LANGUAGES[1:]:
        assert _shape(data[lang]) == _shape(base), f"{lang}/{name}"
        for key in base:
            assert _placeholders(data[lang][key]) == _placeholders(base[key]), (
                f"{lang}/{name}:{key}"
            )


def test_load_prompts_by_language_and_section():
    labels = load_prompts("timeline", "field_labels")
    assert set(labels) == set(LANGUAGES)
    assert labels["de"]["location"] == "Ort"
    assert labels["en"]["location"] == "Location"
