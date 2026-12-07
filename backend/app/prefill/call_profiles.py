"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Project setup
PROFILES = {
    "prefill": Profile("analysis", "low"),
}
