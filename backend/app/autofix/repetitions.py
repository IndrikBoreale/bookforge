"""Repeated phrases of the whole-book review as a source of fixes (M20, #167).

Every whole-book review syncs its repetitions (`book.review.repetitions`) into
`chapter_issues` with `source` `repetition`, the phrase as quote and the fingerprint
`repetition:<phrase>`. The phrase's positions are known exactly, so no locating step is
needed: every occurrence after the first becomes a passage (its sentence), and the proposal
varies the wording there.
"""

import re

from app.autofix.models import Passage
from app.chapters import issues
from app.chapters import store as chapters
from app.chapters.models import LogicIssue
from app.projects import store as projects
from app.prompts import load_prompts
from app.text.analysis import CLOSE_QUOTES, WORD_RE

T = load_prompts("autofix")
SOURCE = "repetition"
MAX_PASSAGES = 8  # Occurrences varied per proposal; the rest is reported again
_SENTENCE_END = re.compile(r"[.!?…]+[" + re.escape(CLOSE_QUOTES) + r")\]]*")


def fingerprint(phrase: str) -> str:
    return f"{SOURCE}:{phrase}"


def sync_repetitions(slug: str, found) -> None:
    """Open issues for the repeated phrases of a review (`found`: `Repetition` items); those
    no longer reported are removed, dismissed ones are not created again."""
    project = projects.get_project(slug)
    if project.translation_of:
        return
    t = T[project.language]
    items = {fingerprint(r.phrase): r for r in found}
    dismissed = issues.fingerprints(slug, SOURCE, "dismissed")
    current = issues.fingerprints(slug, SOURCE, "open")
    issues.delete_open(slug, [i for fp, i in current.items() if fp not in items])
    for fp, rep in items.items():
        if fp in dismissed:
            continue
        explanation = t["repetition_found"].format(
            phrase=rep.phrase, total=rep.total, chapters=", ".join(map(str, rep.chapters))
        )
        issues.add_issue(
            slug, SOURCE, rep.chapters, SOURCE, "low", rep.phrase, explanation,
            t["repetition_suggestion"], fp,
        )  # fmt: skip


def occurrences(text: str, phrase: str) -> list[tuple[int, int]]:
    """Character spans of the phrase, matched by words as `repetitions` counts them."""
    target = phrase.split()
    found = [(m.start(), m.end(), m.group().lower()) for m in WORD_RE.finditer(text)]
    size = len(target)
    return [
        (found[i][0], found[i + size - 1][1])
        for i in range(len(found) - size + 1)
        if [w for _, _, w in found[i : i + size]] == target
    ]


def _sentence(text: str, start: int, end: int) -> tuple[int, int]:
    """The sentence around text[start:end], within its paragraph."""
    first = text.rfind("\n", 0, start) + 1
    last = text.find("\n", end)
    last = len(text) if last == -1 else last
    for match in _SENTENCE_END.finditer(text, first, start):
        first = match.end()
    match = _SENTENCE_END.search(text, end, last)
    last = match.end() if match else last
    while first < start and text[first].isspace():
        first += 1
    while last > end and text[last - 1].isspace():
        last -= 1
    return first, last


def locate_repetition(slug: str, issue: LogicIssue) -> tuple[list[Passage], dict[int, int]]:
    """One passage per occurrence after the first (the first stays as it is)."""
    spans: list[tuple[int, int, int]] = []
    texts: dict[int, str] = {}
    for number in sorted(issue.chapters):
        texts[number] = text = chapters.current_content(slug, number)
        for start, end in occurrences(text, issue.quote):
            span = (number, *_sentence(text, start, end))
            if span not in spans:  # Two occurrences in one sentence
                spans.append(span)
    passages = [
        Passage(id=f"p{i}", chapter=n, start=s, end=e, text=texts[n][s:e])
        for i, (n, s, e) in enumerate(spans[1 : MAX_PASSAGES + 1], 1)
    ]
    bases = {
        n: chapters.list_versions(slug, n)[0].version for n in sorted({p.chapter for p in passages})
    }
    return passages, bases
