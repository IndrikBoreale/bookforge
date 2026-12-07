"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Script analysis
PROFILES = {
    "script_review": Profile("analysis", "medium"),
}
