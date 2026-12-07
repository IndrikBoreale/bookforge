"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Timeline: proposals after an approval on the review model, checks on analysis
PROFILES = {
    "timeline_propose": Profile("review", "low"),
    "timeline_check": Profile("analysis", "medium"),
    "timeline_script": Profile("analysis", "medium"),
}
