"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Learning stays on analysis because its rules go into every later prompt
PROFILES = {
    "learning": Profile("analysis", "medium"),
}
