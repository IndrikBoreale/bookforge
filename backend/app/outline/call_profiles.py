"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Outline: planning, and tracking after an approval on the cheaper review model
PROFILES = {
    "outline_tracking": Profile("review", "low"),
    "outline_generate": Profile("analysis", "high"),
    "outline_derive": Profile("analysis", "high"),
}
