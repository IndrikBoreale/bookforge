"""Propose located edits for one finding (M20): one writer-model call covering all passages
in all chapters involved, so the edits fit together. Only the replacement texts come back."""

from app.autofix import store
from app.autofix.locate import locate
from app.autofix.models import FixEdit, IssueFix
from app.bible import store as bible
from app.chapters import issues as chapter_issues
from app.chapters import store as chapters
from app.chapters.models import LogicIssue
from app.config import get_settings
from app.costs.tracker import usage_context
from app.errors import AppError, bad_request, conflict
from app.generation import context
from app.llm import client as llm
from app.projects import store as projects
from app.prompts import load_prompts
from app.timeline.service import state_text

T = load_prompts("autofix")
CONTEXT_WORDS = 150


def _schema(ids: list[str]) -> dict:
    return {
        "type": "object",
        "properties": {
            "edits": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "passage_id": {"type": "string", "enum": ids},
                        "op": {"type": "string", "enum": ["replace", "insert_after"]},
                        "replacement": {"type": "string"},
                        "rationale": {"type": "string"},
                    },
                    "required": ["passage_id", "op", "replacement", "rationale"],
                    "additionalProperties": False,
                },
            },
            "needs_author": {"type": "boolean"},
            "question": {"type": "string"},
        },
        "required": ["edits", "needs_author", "question"],
        "additionalProperties": False,
    }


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
    for e in bible.list_entities(slug):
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


def _prompt(slug: str, issue: LogicIssue, passages, instruction: str, lang: str) -> str:
    t = T[lang]
    finding = [f"{t['category']}: {issue.category} ({issue.severity})"]
    if issue.quote.strip():
        finding.append(f"{t['quote']}: {issue.quote.strip()}")
    finding.append(f"{t['explanation']}: {issue.explanation.strip()}")
    if issue.suggestion.strip():
        finding.append(f"{t['suggestion']}: {issue.suggestion.strip()}")
    parts = [f"## {t['finding']}\n\n" + "\n".join(finding)]

    summaries = []
    for number in sorted({p.chapter for p in passages}):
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

    entries = _mentioned_bible(slug, " ".join([issue.explanation, *(p.text for p in passages)]))
    if entries:
        parts.append(f"## {t['bible']}\n\n{entries}")
    state = state_text(slug, lang, max(p.chapter for p in passages))
    if state:
        parts.append(f"## {t['state']}\n\n{state}")
    if instruction.strip():
        parts.append(f"## {t['instruction']}\n\n{instruction.strip()}")
    parts.append(t["task"])
    return "\n\n".join(parts)


def propose(slug: str, issue_id: int, instruction: str = "") -> IssueFix:
    project = projects.get_project(slug)
    if project.translation_of:
        raise bad_request("autofix.translation")
    issue = chapter_issues.get_issue(slug, issue_id)
    if issue.status != "open":
        raise conflict("issue.not_open", id=issue_id)
    passages, bases = locate(slug, issue)
    if not passages:
        raise conflict("autofix.not_located", id=issue_id)

    ids = [p.id for p in passages]
    with usage_context(action="autofix_propose", chapter=passages[0].chapter):
        result = llm.complete_json(
            system=context.system_prompt(project),
            prompt=_prompt(slug, issue, passages, instruction, project.language),
            schema=_schema(ids),
            model=get_settings().bookforge_model_writer,
            effort="medium",
        )

    edits: list[FixEdit] = []
    for raw in result.get("edits", []):
        try:
            edit = FixEdit.model_validate(raw)
        except ValueError:
            continue
        edit.replacement = edit.replacement.strip()
        if (
            edit.passage_id in ids
            and edit.replacement
            and edit.passage_id not in {e.passage_id for e in edits}
        ):
            edits.append(edit)
    question = (result.get("question") or "").strip()
    needs_author = bool(result.get("needs_author")) and bool(question)
    if not edits and not needs_author:
        raise AppError(502, "autofix.empty_proposal")
    return store.create_fix(
        slug,
        issue_id,
        "needs_author" if needs_author else "ready",
        instruction.strip(),
        question if needs_author else "",
        passages,
        edits,
        bases,
    )
