"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Voice profiles: draft one from the approved chapters, check a chapter's dialogue
PROFILES = {
    "voice_suggest": Profile("analysis", "medium"),
    "voice_check": Profile("review", "medium"),
}
