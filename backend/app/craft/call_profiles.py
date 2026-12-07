"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Craft review
PROFILES = {
    "craft": Profile("analysis", "medium"),
}
