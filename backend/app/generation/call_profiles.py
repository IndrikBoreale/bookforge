"""Call profiles of this feature, collected by `app/llm/profiles.py`."""

from app.llm.profiles import Profile

# Chapter writing (M3, M16, M29) and the work after a draft or an approval. Routine
# extraction and summarising runs on the cheaper review model.
PROFILES = {
    "draft": Profile("writer", "high"),
    "passage_variant": Profile("writer", "high"),
    "rewrite_passage": Profile("writer", "medium"),
    "scene_plan": Profile("writer", "medium"),
    "entity_extraction": Profile("review", "low"),
    "chapter_summary": Profile("review", "low"),
    # Rolling "story so far" recap, condensed every few chapters (generation/recap.py)
    "story_recap": Profile("review", "low"),
    # Summary, timeline proposal and plot tracking in one call (generation/approval.py)
    "approval_analysis": Profile("review", "low"),
}
