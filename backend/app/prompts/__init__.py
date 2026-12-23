"""Prompt and label texts per book language, kept in YAML files next to this module.

Layout: app/prompts/<lang>/<feature>.yaml. Every language has the same files with the same
keys (tests/test_prompts.py checks that). A file's top-level keys are either the texts of one
module directly, or named sections when a module uses several groups of texts.

    T = load_prompts("craft")                    # T[lang][key]
    LABELS = load_prompts("timeline", "field_labels")  # LABELS[lang][key]
"""

from functools import cache
from pathlib import Path
from typing import Any

from app import jsonfile

PROMPTS_DIR = Path(__file__).parent
LANGUAGES = ("de", "en")


@cache
def _read(lang: str, feature: str) -> dict[str, Any]:
    path = PROMPTS_DIR / lang / f"{feature}.yaml"
    return jsonfile.load_yaml(path.read_text(encoding="utf-8"))


def load_prompts(feature: str, section: str | None = None) -> dict[str, Any]:
    """Texts of one feature (or one section of it), keyed by book language."""
    return {
        lang: _read(lang, feature) if section is None else _read(lang, feature)[section]
        for lang in LANGUAGES
    }
