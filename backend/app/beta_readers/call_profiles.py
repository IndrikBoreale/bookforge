"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Beta readers (M21); the run's model is the user's choice
PROFILES = {
    "beta_personas": Profile("analysis", "low"),
    "beta_recap": Profile(None, "low"),
    "beta_reaction": Profile(None, "medium"),
    "beta_report": Profile(None, "medium"),
}
