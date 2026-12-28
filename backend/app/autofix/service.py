"""Whole-book review auto-fix (M20): entry point. Locate (`locate.py`), propose
(`propose.py`), accept or reject (`apply.py`); proposals with a local diff per edit.
The whole-book page's queue and "Propose all" live in `queue.py`."""

from app.autofix import (
    estimate,  # noqa: F401  registers the "autofix" cost estimate
    store,
)
from app.autofix.apply import accept, reject, verify_again
from app.autofix.models import EditPreview, IssueFix
from app.autofix.propose import propose
from app.autofix.queue import get_queue, poll, propose_all
from app.chapters.diff import diff_texts

__all__ = [
    "accept",
    "get_for_issue",
    "get_queue",
    "poll",
    "propose",
    "propose_all",
    "reject",
    "verify_again",
    "with_previews",
]


def with_previews(fix: IssueFix) -> IssueFix:
    """Each edit as a prose diff of its passage (M16 diff), before and after."""
    passages = {p.id: p for p in fix.passages}
    previews = []
    for edit in fix.edits:
        passage = passages.get(edit.passage_id)
        if passage is None:
            continue
        after = (
            edit.replacement if edit.op == "replace" else f"{passage.text}\n\n{edit.replacement}"
        )
        previews.append(
            EditPreview(
                passage_id=edit.passage_id,
                chapter=passage.chapter,
                op=edit.op,
                segments=diff_texts(passage.text, after),
            )
        )
    return fix.model_copy(update={"previews": previews})


def get_for_issue(slug: str, issue_id: int) -> IssueFix | None:
    fix = store.latest_for_issue(slug, issue_id)
    return with_previews(fix) if fix else None
