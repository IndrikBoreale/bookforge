"""Locate the insertion point of an open plot thread or setup (M20 slice 4).

Threads and setups have no quote. Their candidate chapters (stored as the issue's chapters:
payoff or planned resolution, the thread's events, the last written chapter) are split into
paragraphs; local embeddings shortlist those closest to the thread or setup, and one Haiku
call picks where the text should change or a passage be inserted.
"""

import re

from app.autofix.locate import paragraphs
from app.autofix.locate_fallback import EXCERPT_WORDS, MAX_RANKED, _rank
from app.autofix.models import Passage
from app.chapters import store as chapters
from app.chapters.models import LogicIssue
from app.config import get_settings
from app.costs.tracker import usage_context
from app.llm import client as llm
from app.projects import store as projects
from app.prompts import load_prompts

T = load_prompts("autofix")
MAX_PICKS = 2
TAIL_PARAGRAPHS = 4  # Per chapter when the embeddings are unavailable: the chapter's end

Candidate = tuple[int, int, int]  # chapter, start, end


def _excerpt(text: str) -> str:
    tokens = text.split()
    return " ".join(tokens[:EXCERPT_WORDS]) + (" …" if len(tokens) > EXCERPT_WORDS else "")


def _shortlist(query: str, texts: dict[int, str], found: list[Candidate]) -> list[Candidate]:
    scores = _rank(query, [texts[n][s:e] for n, s, e in found])
    if scores is None:
        tails: list[Candidate] = []
        for number in texts:
            tails.extend([c for c in found if c[0] == number][-TAIL_PARAGRAPHS:])
        return tails
    ranked = sorted(zip(scores, found, strict=True), key=lambda x: -x[0])
    return sorted(c for _, c in ranked[:MAX_RANKED])  # In reading order


def _pick(slug: str, issue: LogicIssue, texts: dict[int, str], shortlist: list[Candidate]):
    t = T[projects.get_project(slug).language]
    finding = [f"{t['category']}: {issue.category}", f"{t['explanation']}: {issue.explanation}"]
    if issue.suggestion.strip():
        finding.append(f"{t['suggestion']}: {issue.suggestion.strip()}")
    listing = "\n".join(
        f"[{i}] ({t['chapter'].format(number=n)}) {_excerpt(texts[n][s:e])}"
        for i, (n, s, e) in enumerate(shortlist, 1)
    )
    prompt = (
        f"## {t['finding']}\n\n" + "\n".join(finding) + "\n\n"
        f"## {t['locate_plan_paragraphs']}\n\n{listing}\n\n{t['locate_plan_task']}"
    )
    schema = {
        "type": "object",
        "properties": {"paragraphs": {"type": "array", "items": {"type": "integer"}}},
        "required": ["paragraphs"],
        "additionalProperties": False,
    }
    with usage_context(action="autofix_locate", chapter=shortlist[0][0]):
        result = llm.complete_json(
            system=t["locate_system"],
            prompt=prompt,
            schema=schema,
            model=get_settings().bookforge_model_fast,
            max_tokens=1000,
            effort="low",
        )
    picked: list[Candidate] = []
    for raw in result.get("paragraphs", []):
        if isinstance(raw, int) and 1 <= raw <= len(shortlist) and shortlist[raw - 1] not in picked:
            picked.append(shortlist[raw - 1])
    return sorted(picked[:MAX_PICKS])


def locate_plan(slug: str, issue: LogicIssue) -> tuple[list[Passage], dict[int, int]]:
    """Passages for a thread or setup issue, and the version each chapter was located in."""
    texts = {n: chapters.current_content(slug, n) for n in issue.chapters}
    texts = {n: text for n, text in texts.items() if text.strip()}
    found = [
        (n, s, e)
        for n, text in texts.items()
        for s, e in paragraphs(text)
        if re.search(r"\w", text[s:e])  # Not scene breaks
    ]
    if not found:
        return [], {}
    query = f"{issue.explanation} {issue.suggestion}".strip()
    picked = _pick(slug, issue, texts, _shortlist(query, texts, found))
    passages = [
        Passage(id=f"p{i}", chapter=n, start=s, end=e, text=texts[n][s:e])
        for i, (n, s, e) in enumerate(picked, 1)
    ]
    bases = {
        n: chapters.list_versions(slug, n)[0].version for n in sorted({p.chapter for p in passages})
    }
    return passages, bases
