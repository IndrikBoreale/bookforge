"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Series recap
PROFILES = {
    "series_recap": Profile("analysis", "low"),
}
