"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Relationships: of one chapter if the approval's shared call left none, and of the whole book
PROFILES = {
    "relations_chapter": Profile("review", "low"),
    "relations_book": Profile("analysis", "medium"),
}
