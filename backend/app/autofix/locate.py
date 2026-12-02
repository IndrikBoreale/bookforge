"""Locate the passages a finding is about (M20), locally and without Claude.

Anchors the review's verbatim quotes (one per chapter involved, plus the main quote) with
`craft.service.anchor` and widens each hit to its paragraph. A chapter without a hit falls
back to `locate_fallback.py` (Story Bible names, local embeddings, a Haiku pick). A finding
that cannot be located keeps the whole-chapter fix of M3.1 as its fallback.
"""

import re

from app.autofix.locate_fallback import fallback
from app.autofix.models import Passage
from app.chapters import store as chapters
from app.chapters.models import LogicIssue
from app.craft.service import anchor

_PARAGRAPH_BREAK = re.compile(r"\n[ \t]*\n")


def paragraphs(text: str) -> list[tuple[int, int]]:
    """(start, end) of every paragraph, without the surrounding whitespace."""
    spans, last = [], 0
    for match in [*_PARAGRAPH_BREAK.finditer(text), None]:
        end = match.start() if match else len(text)
        chunk = text[last:end]
        if chunk.strip():
            lead = len(chunk) - len(chunk.lstrip())
            spans.append((last + lead, last + len(chunk.rstrip())))
        if match:
            last = match.end()
    return spans


def _paragraph_at(text: str, offset: int) -> tuple[int, int] | None:
    for start, end in paragraphs(text):
        if start <= offset < end:
            return start, end
    return None


def _quotes_for(issue: LogicIssue, number: int) -> list[str]:
    quotes = [q.quote for q in issue.quotes if q.chapter == number and q.quote.strip()]
    if issue.quote.strip() and issue.quote not in quotes:
        quotes.append(issue.quote)  # The main quote may belong to any chapter involved
    return quotes


def _passage(index: int, number: int, text: str, span: tuple[int, int]) -> Passage:
    start, end = span
    return Passage(id=f"p{index + 1}", chapter=number, start=start, end=end, text=text[start:end])


def locate(slug: str, issue: LogicIssue) -> tuple[list[Passage], dict[int, int]]:
    """Passages (paragraphs) in the current text of each chapter involved, and the version
    each chapter was located in."""
    passages: list[Passage] = []
    bases: dict[int, int] = {}
    for number in issue.chapters:
        text = chapters.current_content(slug, number)
        if not text.strip():
            continue
        seen: set[int] = set()
        for quote in _quotes_for(issue, number):
            spot = anchor(text, quote)
            span = _paragraph_at(text, spot[0]) if spot else None
            if span is None or span[0] in seen:
                continue
            seen.add(span[0])
            passages.append(_passage(len(passages), number, text, span))
        if not seen:
            for span in fallback(slug, issue, number, text, paragraphs(text)):
                seen.add(span[0])
                passages.append(_passage(len(passages), number, text, span))
        if seen:
            bases[number] = chapters.list_versions(slug, number)[0].version
    return passages, bases


def reanchor(text: str, original: str) -> tuple[int, int] | None:
    """Find a located paragraph again after the chapter changed: exactly, then tolerant of
    whitespace. None if it was edited away."""
    found = text.find(original)
    if found >= 0:
        return found, found + len(original)
    tokens = original.split()
    if not tokens:
        return None
    match = re.search(r"\s+".join(re.escape(t) for t in tokens), text)
    return (match.start(), match.end()) if match else None
