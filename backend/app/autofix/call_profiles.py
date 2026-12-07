"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Auto-fix (M20)
PROFILES = {
    "autofix_propose": Profile("writer", "medium"),
    "autofix_locate": Profile("fast", "low"),
    "autofix_verify": Profile("fast", "low"),
}
