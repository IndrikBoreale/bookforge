"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Autopilot (M19); review and verify models can be overridden in its settings
PROFILES = {
    "autopilot_draft": Profile("writer", "high"),
    "autopilot_passage": Profile("writer", "medium"),
    "autopilot_review": Profile("review", "medium"),
    "autopilot_verify": Profile("review", "low"),
}
