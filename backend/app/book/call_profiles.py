"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Whole-book review
PROFILES = {
    "book_review": Profile("analysis", "high"),
}
