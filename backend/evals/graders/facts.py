"""Approval: which listed facts the summary passes on to later chapters."""

import re

from evals.cases import Fact
from evals.graders.matching import Grade, plain

# A sentence, a paragraph or a list item ends; a line break inside a sentence does not end it
_END = re.compile(r"(?<=[.!?;])\s+|\n\s*\n|\n(?=\s*(?:[-*•#]|\d+[.)]))")


def _sentences(text: str) -> list[str]:
    return [plain(s) for s in _END.split(text) if s.strip()]


def _states(sentence: str, fact: Fact) -> bool:
    """Every group has a wording that starts a word of the sentence, or stands in one if it
    is written with a leading `~` (German compounds and participles)."""

    def has(wording: str) -> bool:
        key = plain(wording)
        start = "" if wording.startswith("~") else r"(?<!\w)"
        return re.search(start + re.escape(key), sentence) is not None

    return all(any(has(w) for w in group) for group in fact.wordings)


def grade(facts: list[Fact], summary: str) -> Grade:
    """Found: one sentence states the fact, or two neighbouring ones do together (a list item
    after its name). Doubtful: the wordings are only spread over the whole text."""
    result = Grade()
    sentences = _sentences(summary)
    pairs = [f"{a} {b}" for a, b in zip(sentences, sentences[1:], strict=False)]
    whole = " ".join(sentences)
    for fact in facts:
        if any(_states(s, fact) for s in [*sentences, *pairs]):
            result.found.append(fact.id)
            continue
        result.missed.append(fact.id)
        if fact.critical:
            result.critical_missed.append(fact.id)
        if _states(whole, fact):
            result.doubtful.append((fact.id, "its words are there, but far apart"))
    return result
