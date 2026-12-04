"""Accept or reject a fix proposal (M20).

All edits of a finding are applied together across its chapters, under the chapter lock of
the pipeline so they cannot collide with a generation or the autopilot. If a chapter moved
past its base version, each passage is found again; if that fails, the proposal is stale and
nothing is changed. Every changed chapter gets a version of kind "fix", loses its approval
(M3.1 rule) and runs the free automatic check (M4) right away. Then Haiku verifies the
changed passages (`verify.py`).
"""

import logging
from contextlib import ExitStack

from app.autofix import store
from app.autofix.locate import reanchor
from app.autofix.models import AcceptRequest, FixEdit, IssueFix
from app.autofix.verify import verify, verify_safely
from app.chapters import issues as chapter_issues
from app.chapters import store as chapters
from app.checks import runner
from app.errors import bad_request, conflict
from app.generation.pipeline import chapter_guard
from app.projects import store as projects

log = logging.getLogger(__name__)


def _pending(slug: str, fix_id: int) -> IssueFix:
    fix = store.get_fix(slug, fix_id)
    if fix.status not in ("ready", "needs_author"):
        raise conflict("autofix.not_pending", id=fix_id)
    return fix


def _edited(fix: IssueFix, data: AcceptRequest) -> list[FixEdit]:
    edits = []
    for edit in fix.edits:
        text = data.replacements.get(edit.passage_id, edit.replacement).strip()
        if not text:
            raise bad_request("autofix.empty_replacement")
        edits.append(edit.model_copy(update={"replacement": text}))
    return edits


def _new_texts(slug: str, fix: IssueFix, edits: list[FixEdit]) -> dict[int, str] | None:
    """The changed text of every chapter involved, or None if a passage cannot be found."""
    passages = {p.id: p for p in fix.passages}
    result: dict[int, str] = {}
    for number in sorted({passages[e.passage_id].chapter for e in edits}):
        text = chapters.current_content(slug, number)
        unchanged = chapters.list_versions(slug, number)[0].version == fix.bases.get(number)
        spots = []
        for edit in edits:
            passage = passages[edit.passage_id]
            if passage.chapter != number:
                continue
            if unchanged and text[passage.start : passage.end] == passage.text:
                span = (passage.start, passage.end)
            else:
                span = reanchor(text, passage.text)
            if span is None:
                return None
            spots.append((span, edit))
        # From the end, so earlier offsets stay valid
        for (start, end), edit in sorted(spots, key=lambda s: s[0][0], reverse=True):
            if edit.op == "replace":
                text = text[:start] + edit.replacement + text[end:]
            else:
                text = text[:end] + "\n\n" + edit.replacement + text[end:]
        result[number] = text
    return result


def _auto_check(slug: str, number: int) -> None:
    try:
        report = runner.check_chapter(slug, number)
        if report.content_hash == runner.content_hash(chapters.current_content(slug, number)):
            chapters.mark_auto_checked(slug, number)
    except Exception:  # The fix is stored; the author can still run the check by hand
        log.exception("Automatic check after a fix failed")


def accept(slug: str, fix_id: int, data: AcceptRequest) -> IssueFix:
    projects.require_original(projects.get_project(slug), "autofix.translation")
    fix = _pending(slug, fix_id)
    issue = chapter_issues.get_issue(slug, fix.issue_id)
    if issue.status != "open":
        raise conflict("issue.not_open", id=issue.id)
    if not fix.edits:
        raise conflict("autofix.no_edits", id=fix_id)
    edits = _edited(fix, data)
    with ExitStack() as locks:
        for number in sorted(fix.bases):
            locks.enter_context(chapter_guard(slug, number))
        texts = _new_texts(slug, fix, edits)
        if texts is None:
            store.set_status(slug, fix_id, "stale")
            raise conflict("autofix.stale", id=fix_id)
        feedback = issue.explanation.strip()
        for number, text in texts.items():
            chapters.unlock_for_fix(slug, number)
            chapters.add_version(slug, number, text, "fix", feedback)
    for number in texts:
        _auto_check(slug, number)
    chapter_issues.set_status(slug, issue.id, "fixed", fixed_chapter=min(texts))
    return verify_safely(slug, store.set_status(slug, fix_id, "accepted", edits=edits), issue)


def verify_again(slug: str, fix_id: int) -> IssueFix:
    """Runs the verification of an accepted fix again, e.g. after it was skipped."""
    projects.require_original(projects.get_project(slug), "autofix.translation")
    fix = store.get_fix(slug, fix_id)
    if fix.status != "accepted":
        raise conflict("autofix.not_accepted", id=fix_id)
    return verify(slug, fix, chapter_issues.get_issue(slug, fix.issue_id))


def reject(slug: str, fix_id: int) -> IssueFix:
    _pending(slug, fix_id)
    return store.set_status(slug, fix_id, "rejected")
