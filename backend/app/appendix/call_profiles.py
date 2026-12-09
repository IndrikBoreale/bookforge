"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Spoiler-free appendix texts
PROFILES = {
    "appendix": Profile("analysis", "low"),
}
