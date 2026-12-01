"""Evaluation of a chapter for the autopilot: cheap local checks first, then Claude.

- check(): LanguageTool and the own rules (M4), free.
- style_scores(): paragraph scores of the local style model (M8), free; None if unavailable.
- full_review(): one Claude call that combines the editorial review (M17), continuity with the
  recorded character state (M12) and the fit with outline, threads and setups (M11), so the
  chapter text is sent once instead of three times.
- verify(): small follow-up call that only checks the rewritten passages.
"""

import logging
import re

from app.autopilot.models import AutopilotFinding
from app.autopilot.prompts import REVIEW, VERIFY
from app.chapters import store as chapters
from app.checks import runner
from app.checks.models import Issue
from app.craft.service import anchor
from app.errors import AppError
from app.genres import service as genres
from app.llm import client as llm
from app.llm.tasks import valid_items
from app.outline import service as outline
from app.projects import store as projects
from app.projects.models import Project

log = logging.getLogger(__name__)

MAX_FINDINGS = 12
PARAGRAPH = re.compile(r"(?:(?!\n\s*\n).)+", re.S)
SCENE_BREAK = "* * *"

_FINDING = {
    "type": "object",
    "properties": {
        "source": {"type": "string", "enum": ["craft", "continuity", "outline"]},
        "category": {"type": "string"},
        "severity": {"type": "string", "enum": ["low", "medium", "high"]},
        "quote": {"type": "string"},
        "comment": {"type": "string"},
        "suggestion": {"type": "string"},
    },
    "required": ["source", "category", "severity", "quote", "comment", "suggestion"],
    "additionalProperties": False,
}

REVIEW_SCHEMA = {
    "type": "object",
    "properties": {"findings": {"type": "array", "items": _FINDING}},
    "required": ["findings"],
    "additionalProperties": False,
}

VERIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "results": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "integer"}, "resolved": {"type": "boolean"}},
                "required": ["id", "resolved"],
                "additionalProperties": False,
            },
        },
        "new_findings": {"type": "array", "items": _FINDING},
    },
    "required": ["results", "new_findings"],
    "additionalProperties": False,
}


def paragraphs(text: str) -> list[tuple[int, int]]:
    """(start, end) of every paragraph without surrounding whitespace and scene breaks."""
    spans = []
    for m in PARAGRAPH.finditer(text):
        raw = m.group(0)
        stripped = raw.strip()
        if stripped and stripped != SCENE_BREAK:
            start = m.start() + len(raw) - len(raw.lstrip())
            spans.append((start, start + len(stripped)))
    return spans


# --- Free checks ---------------------------------------------------------------------


def check(slug: str, text: str) -> tuple[list[Issue], bool]:
    """Issues of the M4 checks and whether LanguageTool was reachable."""
    issues, lt_status = runner.check_text(slug, text)
    return issues, lt_status == "ok"


def style_scores(project: Project, text: str) -> list[tuple[int, int, float]] | None:
    """(start, end, score 0-100) per paragraph, or None if the style model is unavailable."""
    if project.genre is None:
        return None
    from app.finetune import client as style_model

    spans = paragraphs(text)
    if not spans:
        return []
    try:
        scores = style_model.score([text[a:b] for a, b in spans], project.language, project.genre)
    except AppError:
        log.info("Style model not available, autopilot skips the style gate")
        return None
    return [(a, b, s) for (a, b), s in zip(spans, scores, strict=True)]


# --- Claude ----------------------------------------------------------------------------


def _system(project: Project) -> str:
    t = REVIEW[project.language]
    guideline = project.style_profile.guideline.strip()
    if not guideline:
        return t["system"]
    return f"{t['system']}\n\n## {t['style']}\n\n{guideline}"


def review_prompt(project: Project, number: int, text: str) -> str:
    t = REVIEW[project.language]
    chapter = chapters.get_chapter(project.slug, number)
    parts = []
    plan = outline.context_section(project, number)
    if plan:
        parts.append(plan)
    from app.timeline.service import context_section

    state = context_section(project, number)
    if state:
        parts.append(state)
    meta = []
    if chapter.title.strip():
        meta.append(f"{t['title']}: {chapter.title.strip()}")
    if chapter.brief.strip():
        meta.append(f"### {t['brief']}\n\n{chapter.brief.strip()}")
    if chapter.beats.strip():
        meta.append(f"### {t['beats']}\n\n{chapter.beats.strip()}")
    heading = f"## {t['chapter'].format(number=number)}"
    parts.append("\n\n".join([heading, *meta, text]))
    review = genres.review_section(project)
    if review:
        parts.append(review)
    parts.append(t["task"].format(number=number, max=MAX_FINDINGS))
    return "\n\n".join(parts)


def anchored(text: str, findings: list[AutopilotFinding]) -> list[AutopilotFinding]:
    result = []
    for finding in findings:
        spot = anchor(text, finding.quote) if finding.quote.strip() else None
        offset, length = spot if spot else (None, 0)
        result.append(finding.model_copy(update={"offset": offset, "length": length}))
    return result


def full_review(slug: str, number: int, text: str, model: str) -> list[AutopilotFinding]:
    project = projects.get_project(slug)
    result = llm.complete_json(
        system=_system(project),
        prompt=review_prompt(project, number, text),
        schema=REVIEW_SCHEMA,
        model=model,
        effort="medium",
    )
    findings = valid_items(result.get("findings", [])[:MAX_FINDINGS], AutopilotFinding)
    return anchored(text, findings)


def verify(
    slug: str,
    text: str,
    passages: list[tuple[int, int, list[AutopilotFinding]]],
    model: str,
) -> tuple[set[int], list[AutopilotFinding]]:
    """Checks rewritten passages (start, end in the new text, their findings).

    Returns the ids of the resolved findings (index in the flat list over all passages)
    and new findings anchored in the whole text."""
    project = projects.get_project(slug)
    t = VERIFY[project.language]
    parts = []
    flat: list[AutopilotFinding] = []
    for i, (start, end, findings) in enumerate(passages, start=1):
        lines = []
        for finding in findings:
            lines.append(f"- id {len(flat)}: {finding.comment} {finding.suggestion}".strip())
            flat.append(finding)
        parts.append(
            f"## {t['passage'].format(index=i)}\n\n{text[start:end]}\n\n"
            f"### {t['problems']}\n\n" + "\n".join(lines)
        )
    parts.append(t["task"])
    result = llm.complete_json(
        system=t["system"],
        prompt="\n\n".join(parts),
        schema=VERIFY_SCHEMA,
        model=model,
        effort="low",
    )
    resolved = {
        int(r["id"])
        for r in result.get("results", [])
        if isinstance(r, dict) and r.get("resolved") is True and isinstance(r.get("id"), int)
    }
    new = valid_items(result.get("new_findings", [])[:MAX_FINDINGS], AutopilotFinding)
    return {i for i in resolved if 0 <= i < len(flat)}, anchored(text, new)
