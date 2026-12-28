"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Chapter writing (M3, M16, M29) and the work after a draft or an approval. Routine
# extraction and summarising runs on the cheaper review model, Bible suggestions on the fast one
# (compared before the switch, docs/features/costs.md).
PROFILES = {
    "draft": Profile("writer", "high"),
    "passage_variant": Profile("writer", "high"),
    "scene_plan": Profile("writer", "medium"),
    "entity_extraction": Profile("fast", "medium"),
    "chapter_summary": Profile("review", "low"),
    # Rolling "story so far" recap, condensed every few chapters (generation/recap.py)
    "story_recap": Profile("review", "low"),
    # Summary, timeline proposal and plot tracking in one call (generation/approval.py)
    "approval_analysis": Profile("review", "low"),
}
