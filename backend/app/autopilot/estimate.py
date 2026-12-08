"""Autopilot cost estimate: unit costs of a review, a passage rewrite and a verification."""

from app.autopilot import review
from app.autopilot import settings as autopilot_settings
from app.autopilot.models import AutopilotEstimate, AutopilotSettings
from app.autopilot.state import _require_startable
from app.chapters import store as chapters
from app.costs import pricing, tracker
from app.costs.estimate import THINKING_ALLOWANCE, TOKENS_PER_WORD, tokens
from app.generation import context
from app.llm import profiles
from app.projects import store as projects

REVIEW_OUTPUT = 3000
VERIFY_OUTPUT = 1500
PASSAGE_CONTEXT_WORDS = 2100  # before + after the passage (M16)
PASSAGE_WORDS = 350  # typical passage


def _models(cfg: AutopilotSettings) -> tuple[str, str, str]:
    """Passage writer, reviewer and verifier; the settings may override the last two."""
    return (
        profiles.model("autopilot_passage"),
        cfg.review_model.strip() or profiles.model("autopilot_review"),
        cfg.verify_model.strip() or profiles.model("autopilot_verify"),
    )


def _unit_costs(slug: str, number: int, cfg: AutopilotSettings) -> tuple[float, float, float]:
    """Estimated cost of one full review, one passage rewrite and one verification."""
    project = projects.get_project(slug)
    writer, reviewer, verifier = _models(cfg)
    text = chapters.current_content(slug, number)
    text_tokens = (
        tokens(text)
        if text.strip()
        else int(context.target_words(project, number) * TOKENS_PER_WORD)
    )
    review_input = tokens(review._system(project)) + tokens(
        review.review_prompt(project, number, "")
    )
    review_usd = pricing.cost_usd(
        reviewer,
        input_tokens=review_input + text_tokens,
        output_tokens=REVIEW_OUTPUT + THINKING_ALLOWANCE,
    )
    # Passage rewrite: system prompt and chapter context mostly come from the cache
    cached = tokens(context.system_prompt(project, number)) + tokens(
        context.chapter_context(project, number)
    )
    passage_tokens = int(PASSAGE_WORDS * TOKENS_PER_WORD)
    passage_usd = pricing.cost_usd(
        writer,
        input_tokens=int(PASSAGE_CONTEXT_WORDS * TOKENS_PER_WORD) + passage_tokens + 500,
        cache_read_tokens=cached,
        output_tokens=passage_tokens + THINKING_ALLOWANCE // 2,
    )
    verify_usd = pricing.cost_usd(
        verifier,
        input_tokens=cfg.max_passages * (passage_tokens + 300),
        output_tokens=VERIFY_OUTPUT,
    )
    return review_usd, passage_usd, verify_usd


def estimate(slug: str, number: int) -> AutopilotEstimate:
    _require_startable(slug, number, check_busy=False)
    cfg = autopilot_settings.get(slug)
    chapter = chapters.get_chapter(slug, number)
    draft_usd = 0.0
    if chapter.version_count == 0:
        from app.costs.estimate import estimate as cost_estimate

        draft_usd = cost_estimate(slug, "draft", number).cost_usd
    review_usd, passage_usd, verify_usd = _unit_costs(slug, number, cfg)
    final = review_usd if cfg.final_review else 0
    typical_passages = min(cfg.max_passages * cfg.max_iterations, int(cfg.max_passages * 1.5))
    typical = draft_usd + review_usd + typical_passages * passage_usd + verify_usd + final
    full = (
        draft_usd
        + review_usd
        + cfg.max_iterations * (cfg.max_passages * passage_usd + verify_usd)
        + final
    )
    maximum = min(full, cfg.max_cost_usd)
    typical = min(typical, maximum)
    budget = tracker.get_budget(slug)
    return AutopilotEstimate(
        draft_usd=round(draft_usd, 4),
        review_usd=round(review_usd, 4),
        passage_usd=round(passage_usd, 4),
        typical_usd=round(typical, 4),
        max_usd=round(maximum, 4),
        budget=budget,
        exceeds_budget=budget.limit_usd is not None
        and budget.spent_usd + maximum > budget.limit_usd,
    )
