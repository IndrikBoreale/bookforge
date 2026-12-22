"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Pronunciation of the names in the book
PROFILES = {
    "audiobook_lexicon": Profile("analysis", "low"),
}
