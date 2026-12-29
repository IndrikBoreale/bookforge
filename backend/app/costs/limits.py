"""The output ceiling (`max_tokens`) of each call profile, in one place.

Thinking counts towards it, so a higher effort than shipped can cut every answer of a function
with a small ceiling, partly silently and still billed. `tests/test_costs_limits.py` holds this
table against the call sites; where a function has several, the smallest counts.
"""

from app.llm.request import Effort

USUAL = 16_000
LIMITS = {
    "autofix_locate": 1000,
    "autofix_verify": 1500,
    "finetune_dataset": 2000,
    "beta_recap": 4000,
    "content_notes": 4000,
    "chapter_summary": 6000,
    "story_recap": 6000,
    "beta_personas": 8000,
    "outline_tracking": 8000,
    "timeline_propose": 8000,
    "translation_book": 8000,
    "approval_analysis": 12_000,
    "beta_reaction": 24_000,
    "beta_report": 32_000,
    "script_review": 32_000,
    "translation_chapter": 32_000,
    "autopilot_draft": 64_000,
    "book_review": 64_000,
    "draft": 64_000,
    "import_consolidate": 64_000,
    "outline_derive": 64_000,
    "outline_generate": 64_000,
    "passage_variant": 64_000,
}
# The ceiling an effort needs, the shipped one included (xhigh and max: as the API docs advise)
NEEDED: dict[Effort, int] = {"medium": 8000, "high": 16_000, "xhigh": 64_000, "max": 64_000}
_ORDER = ("low", "medium", "high", "xhigh", "max")


def limit(profile: str) -> int:
    return LIMITS.get(profile, USUAL)


def carries(profile: str, effort: Effort, shipped: Effort) -> bool:
    return _ORDER.index(effort) <= _ORDER.index(shipped) or limit(profile) >= NEEDED[effort]
