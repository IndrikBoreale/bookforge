"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Translation
PROFILES = {
    "translation_chapter": Profile("writer", "medium"),
    "translation_book": Profile("writer", "medium"),
    "translation_glossary": Profile("analysis", "low"),
}
