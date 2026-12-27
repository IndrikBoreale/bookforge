"""Propose located edits for one finding (M20): one writer-model call covering all passages
in all chapters involved, so the edits fit together. Only the replacement texts come back."""

import re
import sqlite3

from pydantic import BaseModel

from app.autofix import store
from app.autofix.locate import locate
from app.autofix.locate_plan import locate_plan
from app.autofix.models import EditOp, FixEdit, IssueFix, Passage
from app.autofix.repetitions import SOURCE as REPETITION
from app.autofix.repetitions import locate_repetition
from app.autofix.sources import PLAN_SOURCES
from app.bible import store as bible
from app.chapters import issues as chapter_issues
from app.chapters import store as chapters
from app.chapters.models import LogicIssue
from app.costs.tracker import usage_context
from app.errors import AppError, conflict
from app.generation import context
from app.llm import client as llm
from app.llm import profiles
from app.llm.schema import strict_schema
from app.projects import store as projects
from app.projects.db import writing
from app.projects.models import Project
from app.prompts import load_prompts
from app.timeline.service import state_text
from app.variants import guards as variants

T = load_prompts("autofix")
CONTEXT_WORDS = 150


class _Edit(BaseModel):
    passage_id: str
    op: EditOp
    replacement: str
    rationale: str


class _Proposal(BaseModel):
    edits: list[_Edit]
    needs_author: bool
    question: str


# The same for every finding: a schema that lists the passages would start the prompt cache over
# whenever their number changes. `known_passages` checks the IDs instead.
SCHEMA = strict_schema(_Proposal)


# "p1", "P1 ", "Passage p1", 'id="p1"' or just "1"; not "p1, p2" and not "chapter 1"
_PASSAGE_ID = re.compile(r"\W*(?:passage\W*)?(?:id\W*)?(?:p\W*)?0*(\d+)\W*", re.IGNORECASE)


def _passage_id(named: object) -> str:
    """The ID Claude means, or "" if it is unclear."""
    match = _PASSAGE_ID.fullmatch(named) if isinstance(named, str) else None
    return f"p{match[1]}" if match else ""


def known_passages(result: dict, passages: list[Passage]) -> dict:
    """The answer with the IDs as given to Claude, if its edits name only these passages. The
    edits belong together, so an unknown one makes the whole answer invalid instead of leaving
    half of a fix."""
    ids = {p.id for p in passages}
    edits = result.get("edits", []) if isinstance(result, dict) else None
    if not isinstance(edits, list):
        raise AppError(502, "llm.invalid_json")
    read = []
    for raw in edits:
        if isinstance(raw, dict):
            raw = {**raw, "passage_id": _passage_id(raw.get("passage_id"))}
            if raw["passage_id"] not in ids:
                raise AppError(502, "llm.invalid_json")
        read.append(raw)
    return {**result, "edits": read}


def _tail(text: str) -> str:
    tokens = text.split()
    return (
        text.strip() if len(tokens) <= CONTEXT_WORDS else "… " + " ".join(tokens[-CONTEXT_WORDS:])
    )


def _head(text: str) -> str:
    tokens = text.split()
    return text.strip() if len(tokens) <= CONTEXT_WORDS else " ".join(tokens[:CONTEXT_WORDS]) + " …"


def _mentioned_bible(slug: str, haystack: str) -> str:
    """Only the Story Bible entries whose name or an alias appears in the passages or the
    finding."""
    lower = haystack.lower()
    lines = []
    for e in bible.visible_entities(slug):
        if not any(n and n.lower() in lower for n in [e.name, *e.aliases]):
            continue
        line = f"- **{e.name}**"
        if e.aliases:
            line += f" ({', '.join(e.aliases)})"
        if e.description:
            line += f": {e.description}"
        if e.attributes:
            line += " " + "; ".join(f"{k}: {v}" for k, v in e.attributes.items())
        lines.append(line)
    return "\n".join(lines)


def _prompt(
    slug: str, issue: LogicIssue, passages, instruction: str, lang: str, book: bool = False
) -> str:
    """book: the book-wide prefix (`book_prefix`) already holds the Story Bible and all
    summaries, so they are left out here."""
    t = T[lang]
    finding = [f"{t['category']}: {issue.category} ({issue.severity})"]
    if issue.quote.strip():
        finding.append(f"{t['quote']}: {issue.quote.strip()}")
    finding.append(f"{t['explanation']}: {issue.explanation.strip()}")
    if issue.suggestion.strip():
        finding.append(f"{t['suggestion']}: {issue.suggestion.strip()}")
    parts = [f"## {t['finding']}\n\n" + "\n".join(finding)]

    summaries = []
    for number in [] if book else sorted({p.chapter for p in passages}):
        summary = chapters.get_chapter(slug, number).summary.strip()
        if summary:
            summaries.append(f"### {t['chapter'].format(number=number)}\n\n{summary}")
    if summaries:
        parts.append(f"## {t['summaries']}\n\n" + "\n\n".join(summaries))

    texts = {n: chapters.current_content(slug, n) for n in {p.chapter for p in passages}}
    blocks = []
    for p in passages:
        text = texts[p.chapter]
        before, after = text[: p.start], text[p.end :]
        blocks.append(
            f"### {t['passage'].format(id=p.id, number=p.chapter)}\n\n"
            f'{_tail(before) or t["start"]}\n\n<passage id="{p.id}">\n{p.text}\n</passage>\n\n'
            f"{_head(after) or t['end']}"
        )
    parts.append(f"## {t['passages']}\n\n" + "\n\n".join(blocks))

    entries = (
        ""
        if book
        else _mentioned_bible(slug, " ".join([issue.explanation, *(p.text for p in passages)]))
    )
    if entries:
        parts.append(f"## {t['bible']}\n\n{entries}")
    state = state_text(slug, lang, max(p.chapter for p in passages))
    if state:
        parts.append(f"## {t['state']}\n\n{state}")
    if instruction.strip():
        parts.append(f"## {t['instruction']}\n\n{instruction.strip()}")
    # Source-specific task: threads and setups (nothing is wrong, something is missing),
    # beta reader findings (the reading experience, not an error), repetitions
    if f"task_{issue.source}" in t:
        parts.append(t[f"task_{issue.source}"])
    parts.append(t["task"])
    return "\n\n".join(parts)


def book_prefix(slug: str, lang: str) -> str:
    """Story Bible and all chapter summaries: the same for every finding of a "Propose all"
    run, so it is sent as a cached prefix (`llm.complete_json(prefix=...)`)."""
    t = T[lang]
    parts = []
    bible_text = context.bible_text(slug, lang).strip()
    if bible_text:
        parts.append(f"## {t['book_bible']}\n\n{bible_text}")
    summaries = [
        f"### {t['chapter'].format(number=c.number)}\n\n{c.summary.strip()}"
        for c in chapters.list_chapters(slug)
        if c.summary.strip()
    ]
    if summaries:
        parts.append(f"## {t['book_summaries']}\n\n" + "\n\n".join(summaries))
    return "\n\n".join(parts)


def prepare(slug: str, issue_id: int) -> tuple[Project, LogicIssue, list[Passage], dict[int, int]]:
    """Checks and locating, everything before the proposal call."""
    project = projects.get_project(slug)
    projects.require_original(project, "autofix.translation")
    issue = chapter_issues.get_issue(slug, issue_id)
    if issue.status != "open":
        raise conflict("issue.not_open", id=issue_id)
    start = variants.first_open(slug)
    if issue.chapters and max(issue.chapters) < start:
        variants.require_open(slug, *issue.chapters)
    if issue.source == REPETITION:
        passages, bases = locate_repetition(slug, issue)  # Positions are known, no locating
    else:
        passages, bases = (locate_plan if issue.source in PLAN_SOURCES else locate)(slug, issue)
    # A variant only fixes its own chapters
    passages = [p for p in passages if p.chapter >= start]
    bases = {n: version for n, version in bases.items() if n >= start}
    if not passages:
        raise conflict("autofix.not_located", id=issue_id)
    return project, issue, passages, bases


def call_args(
    slug: str,
    project: Project,
    issue: LogicIssue,
    passages: list[Passage],
    instruction: str = "",
    prefix: str = "",
) -> dict:
    """Arguments of the proposal call, for `llm.complete_json` and `llm.batch_request`."""
    return {
        "system": context.system_blocks(project),
        "prompt": _prompt(slug, issue, passages, instruction, project.language, book=bool(prefix)),
        "schema": SCHEMA,
        **profiles.kwargs("autofix_propose"),
        "prefix": prefix or None,
    }


def require_current(conn: sqlite3.Connection, issue_id: int, passages: list[Passage]) -> None:
    """Claude took a while: the finding must still be open and name every chapter the proposal
    changes. A deleted chapter is taken out of its findings (`store.clean_up_findings`)."""
    issue = chapter_issues.get_issue(conn, issue_id)
    if issue.status != "open":
        raise conflict("issue.not_open", id=issue_id)
    if gone := {p.chapter for p in passages} - set(issue.chapters):
        raise conflict("issue.other_chapter", id=issue_id, number=min(gone))


def store_result(
    conn: sqlite3.Connection,
    issue_id: int,
    instruction: str,
    passages: list[Passage],
    bases: dict[int, int],
    result: dict,
) -> IssueFix:
    """Keep the valid edits of a proposal answer and store it as the issue's new proposal, in
    the transaction (`writing`) that checked `require_current`."""
    edits: list[FixEdit] = []
    for raw in known_passages(result, passages).get("edits", []):
        try:
            edit = FixEdit.model_validate(raw)
        except ValueError:
            continue
        edit.replacement = edit.replacement.strip()
        if edit.replacement and edit.passage_id not in {e.passage_id for e in edits}:
            edits.append(edit)
    question = (result.get("question") or "").strip()
    needs_author = bool(result.get("needs_author")) and bool(question)
    if not edits and not needs_author:
        raise AppError(502, "autofix.empty_proposal")
    return store.create_fix(
        conn,
        issue_id,
        "needs_author" if needs_author else "ready",
        instruction.strip(),
        question if needs_author else "",
        passages,
        edits,
        bases,
    )


def propose(slug: str, issue_id: int, instruction: str = "", prefix: str = "") -> IssueFix:
    project, issue, passages, bases = prepare(slug, issue_id)
    with usage_context(action="autofix_propose", chapter=passages[0].chapter):
        # Stays on complete_json: the arguments are shared with the Batch API.
        result = llm.complete_json(
            **call_args(slug, project, issue, passages, instruction, prefix),
            read=lambda raw: known_passages(raw, passages),
        )
    with writing(slug) as conn:
        require_current(conn, issue_id, passages)
        return store_result(conn, issue_id, instruction, passages, bases, result)
