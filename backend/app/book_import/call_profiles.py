"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Merging the entries of an imported book
PROFILES = {
    "import_consolidate": Profile("review", "medium"),
}
