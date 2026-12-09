"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Content classification of one chapter (Batch API)
PROFILES = {
    "content_notes": Profile("fast", "low"),
}
