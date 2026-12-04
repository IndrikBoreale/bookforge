"""Verification after a fix was accepted (M20): one Haiku call checks the changed passages.

Review and state findings: is the contradiction gone? Threads and setups: is the thread
resolved, is the setup paid off? A finding that is not resolved is opened again, so the
author can propose again. New contradictions the edit introduced become open issues with
source "verify" in their chapter (a later review replaces them like its own findings). The
check never blocks the accept (`verify_safely`): if it fails or the budget is used up, the
fix stays accepted with a `skipped` reason, and the author can run it again (`verify`).
"""

import logging

from app.autofix import store
from app.autofix.models import FixVerification, IssueFix, NewProblem
from app.chapters import issues as chapter_issues
from app.chapters import store as chapters
from app.chapters.models import LogicIssue
from app.config import get_settings
from app.costs.tracker import usage_context
from app.craft.service import anchor
from app.errors import AppError
from app.llm import client as llm
from app.llm.tasks import valid_items
from app.projects import store as projects
from app.prompts import load_prompts

log = logging.getLogger(__name__)

T = load_prompts("autofix")
CONTEXT = 400  # Characters of surrounding text on each side of a changed passage
MAX_NEW = 3

SCHEMA = {
    "type": "object",
    "properties": {
        "resolved": {"type": "boolean"},
        "note": {"type": "string"},
        "new_problems": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "chapter": {"type": "integer"},
                    "quote": {"type": "string"},
                    "explanation": {"type": "string"},
                },
                "required": ["chapter", "quote", "explanation"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["resolved", "note", "new_problems"],
    "additionalProperties": False,
}


def _surrounding(text: str, after: str) -> str:
    """The changed passage with some text around it, as it reads now."""
    start = text.find(after)
    if start < 0:
        return after
    a, b = max(0, start - CONTEXT), min(len(text), start + len(after) + CONTEXT)
    return ("…" if a else "") + text[a:b] + ("…" if b < len(text) else "")


def _prompt(slug: str, fix: IssueFix, issue: LogicIssue, t: dict) -> str:
    finding = [f"{t['category']}: {issue.category}"]
    if issue.quote.strip():
        finding.append(f"{t['quote']}: {issue.quote.strip()}")
    finding.append(f"{t['explanation']}: {issue.explanation.strip()}")
    if issue.suggestion.strip():
        finding.append(f"{t['suggestion']}: {issue.suggestion.strip()}")
    parts = [f"## {t['finding']}\n\n" + "\n".join(finding)]
    passages = {p.id: p for p in fix.passages}
    texts: dict[int, str] = {}
    for edit in fix.edits:
        passage = passages.get(edit.passage_id)
        if passage is None:
            continue
        if passage.chapter not in texts:
            texts[passage.chapter] = chapters.current_content(slug, passage.chapter)
        after = (
            edit.replacement if edit.op == "replace" else f"{passage.text}\n\n{edit.replacement}"
        )
        parts.append(
            f"## {t['verify_change'].format(number=passage.chapter)}\n\n"
            f"### {t['verify_before']}\n\n{passage.text}\n\n"
            f"### {t['verify_after']}\n\n{_surrounding(texts[passage.chapter], after)}"
        )
    parts.append(t.get(f"verify_task_{issue.source}", t["verify_task"]))
    return "\n\n".join(parts)


def _new_issues(slug: str, fix: IssueFix, problems: list[NewProblem]) -> list[int]:
    """Problems quoted from a changed chapter become open issues of that chapter."""
    changed = sorted(fix.bases)
    ids = []
    for problem in problems:
        if problem.chapter not in changed or not problem.quote.strip():
            continue
        if anchor(chapters.current_content(slug, problem.chapter), problem.quote) is None:
            continue
        created = chapter_issues.add_issue(
            slug, "verify", [problem.chapter], "contradiction", "medium", problem.quote.strip(),
            problem.explanation.strip(), "",
            chapter_issues.fingerprint("contradiction", [problem.chapter], problem.quote),
        )  # fmt: skip
        ids.append(created.id)
    return ids


def verify(slug: str, fix: IssueFix, issue: LogicIssue) -> IssueFix:
    """Checks the accepted fix and stores the result. Raises budget and Claude errors."""
    t = T[projects.get_project(slug).language]
    with usage_context(action="autofix_verify", chapter=min(fix.bases)):
        result = llm.complete_json(
            system=t["verify_system"],
            prompt=_prompt(slug, fix, issue, t),
            schema=SCHEMA,
            model=get_settings().bookforge_model_fast,
            max_tokens=1500,
            effort="low",
        )
    resolved = result.get("resolved")
    if not isinstance(resolved, bool):
        raise AppError(502, "llm.invalid_json")
    problems = valid_items(result.get("new_problems", [])[:MAX_NEW], NewProblem)
    verification = FixVerification(
        resolved=resolved,
        note=str(result.get("note", "")).strip(),
        new_problems=problems,
        new_issues=_new_issues(slug, fix, problems),
    )
    if not resolved:
        chapter_issues.set_status(slug, issue.id, "open")
    return store.set_verification(slug, fix.id, verification)


def verify_safely(slug: str, fix: IssueFix, issue: LogicIssue) -> IssueFix:
    """`verify` on accept: a failure never blocks it, the fix keeps a `skipped` reason."""
    try:
        return verify(slug, fix, issue)
    except Exception as e:  # The fix is applied; the author still sees the changed text
        detail = e.detail if isinstance(e, AppError) else None
        budget = isinstance(detail, dict) and detail.get("code") == "costs.budget_exceeded"
        log.warning("Verification of accepted fix %s skipped", fix.id, exc_info=not budget)
    skipped = FixVerification(skipped="budget" if budget else "error")
    return store.set_verification(slug, fix.id, skipped)
