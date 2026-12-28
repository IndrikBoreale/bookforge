"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Timeline: proposals after an approval on the review model, the check of a chapter on `check`,
# the timeline from the script on analysis
PROFILES = {
    "timeline_propose": Profile("review", "low"),
    "timeline_check": Profile("check", "medium"),
    "timeline_script": Profile("analysis", "medium"),
}
