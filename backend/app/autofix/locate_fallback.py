"""Fallbacks for locating a finding in one chapter when none of its quotes anchors (M20).

In order: paragraphs naming a Story Bible entry (name or alias) mentioned in the finding,
then local embeddings (fastembed, `style/passages.py`) ranking those paragraphs (or all of
them) against the finding, then, only if the ranking is still ambiguous, one Haiku call
that picks from numbered paragraph excerpts. No result means "cannot locate".
"""

import logging
import re

from app.bible import store as bible
from app.chapters.models import LogicIssue
from app.config import get_settings
from app.costs.tracker import usage_context
from app.llm import client as llm
from app.projects import store as projects
from app.prompts import load_prompts
from app.style import passages as embeddings

log = logging.getLogger(__name__)

T = load_prompts("autofix")
Span = tuple[int, int]

MIN_SIMILARITY = 0.05  # Below: the paragraph has nothing in common with the finding
CLEAR_MARGIN = 0.1  # The best paragraph wins without Haiku if it leads by this much
MAX_RANKED = 8  # Candidates shown to Haiku after ranking
MAX_UNRANKED = 60  # Candidates shown to Haiku when the embeddings are unavailable
MAX_PICKS = 3
EXCERPT_WORDS = 40


def _query(issue: LogicIssue, number: int) -> str:
    """What the finding says about the chapter: its quotes and the explanation. The
    suggestion is left out, it describes the fix rather than the passage."""
    quotes = [q.quote for q in issue.quotes if q.chapter == number]
    return " ".join([*quotes, issue.quote, issue.explanation]).strip()


def _names(slug: str, query: str) -> list[str]:
    """Names and aliases of the Story Bible entries the finding mentions."""
    found = []
    for entity in bible.list_entities(slug):
        names = [n for n in [entity.name, *entity.aliases] if n.strip()]
        if any(_mentions(query, n) for n in names):
            found.extend(names)
    return found


def _mentions(text: str, name: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.IGNORECASE) is not None


def _rank(query: str, texts: list[str]) -> list[float] | None:
    """Cosine similarity of each text to the query; None if the embeddings fail."""
    try:
        vectors = embeddings.embed([query, *texts])
    except Exception:  # Model missing or not downloadable offline: Haiku decides alone
        log.warning("Embeddings unavailable for locating a finding", exc_info=True)
        return None
    return [float(v @ vectors[0]) for v in vectors[1:]]


def _excerpt(text: str) -> str:
    tokens = text.split()
    return " ".join(tokens[:EXCERPT_WORDS]) + (" …" if len(tokens) > EXCERPT_WORDS else "")


def _pick(slug: str, issue: LogicIssue, number: int, text: str, spans: list[Span]) -> list[Span]:
    """One Haiku call: which of the numbered paragraphs is the finding about?"""
    lang = projects.get_project(slug).language
    t = T[lang]
    finding = [f"{t['category']}: {issue.category}"]
    if issue.quote.strip():
        finding.append(f"{t['quote']}: {issue.quote.strip()}")
    finding.append(f"{t['explanation']}: {issue.explanation.strip()}")
    listing = "\n".join(f"[{i}] {_excerpt(text[s:e])}" for i, (s, e) in enumerate(spans, 1))
    prompt = (
        f"## {t['finding']}\n\n" + "\n".join(finding) + "\n\n"
        f"## {t['locate_paragraphs'].format(number=number)}\n\n{listing}\n\n{t['locate_task']}"
    )
    schema = {
        "type": "object",
        "properties": {
            "paragraphs": {"type": "array", "items": {"type": "integer"}},
        },
        "required": ["paragraphs"],
        "additionalProperties": False,
    }
    with usage_context(action="autofix_locate", chapter=number):
        result = llm.complete_json(
            system=t["locate_system"],
            prompt=prompt,
            schema=schema,
            model=get_settings().bookforge_model_fast,
            max_tokens=1000,
            effort="low",
        )
    picked: list[Span] = []
    for raw in result.get("paragraphs", []):
        if isinstance(raw, int) and 1 <= raw <= len(spans) and spans[raw - 1] not in picked:
            picked.append(spans[raw - 1])
    return sorted(picked[:MAX_PICKS])


def fallback(slug: str, issue: LogicIssue, number: int, text: str, spans: list[Span]) -> list[Span]:
    """Paragraph spans of the chapter the finding is about, or [] if it cannot be located."""
    spans = [s for s in spans if re.search(r"\w", text[s[0] : s[1]])]  # Not scene breaks
    query = _query(issue, number)
    if not spans or not query:
        return []
    names = _names(slug, query)
    named = [s for s in spans if any(_mentions(text[s[0] : s[1]], n) for n in names)]
    if len(named) == 1:
        return named
    candidates = named or spans

    scores = _rank(query, [text[s:e] for s, e in candidates])
    if scores is None:
        return _pick(slug, issue, number, text, candidates[:MAX_UNRANKED])
    ranked = sorted(zip(scores, candidates, strict=True), key=lambda x: -x[0])
    if not named:  # Without a name in common, unrelated paragraphs are no candidates
        ranked = [r for r in ranked if r[0] >= MIN_SIMILARITY]
    if not ranked:
        return []
    if len(ranked) == 1 or ranked[0][0] - ranked[1][0] >= CLEAR_MARGIN:
        return [ranked[0][1]]
    shortlist = sorted(span for _, span in ranked[:MAX_RANKED])  # In reading order
    return _pick(slug, issue, number, text, shortlist)
