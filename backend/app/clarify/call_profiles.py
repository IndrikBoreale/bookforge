"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Questions before a draft
PROFILES = {
    "clarify": Profile("analysis", "medium"),
}
