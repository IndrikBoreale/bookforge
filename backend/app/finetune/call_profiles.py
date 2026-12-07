"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Style model (M8)
PROFILES = {
    "finetune_dataset": Profile("writer", "low"),
}
