"""Approval: which listed facts the summary passes on to later chapters.

Words are compared, not meaning. So a sentence that has the right words but also denies something,
or names the wrong person as the one who acts (`unless`), is doubtful: the owner decides."""

import re

from evals.cases import Fact
from evals.graders.matching import Grade, plain

# A sentence, a paragraph or a list item ends; a line break inside a sentence does not end it
_END = re.compile(r"(?<=[.!?;])\s+|\n\s*\n|\n(?=\s*(?:[-*•#]|\d+[.)]))")
_NEGATIONS = {
    "nicht": r"nichts?",
    "kein": r"kein\w*",
    "nie": r"nie|niemals",
    "niemand": r"niemand\w*",
    "weder": r"weder|nirgends",
    "ohne": r"ohne",
    "weigern": r"(?:ver)?weiger\w*",
    "ablehnen": r"lehnt\w*|abgelehnt\w*|ablehn\w*",
    "statt": r"anstatt|stattdessen",
}


def _sentences(text: str) -> list[str]:
    return [plain(s) for s in _END.split(text) if s.strip()]


def _negations(text: str) -> set[str]:
    return {name for name, words in _NEGATIONS.items() if re.search(rf"\b(?:{words})\b", text)}


def _has(sentence: str, wording: str) -> bool:
    """The wording starts a word of the sentence, or stands in one if it is written with a
    leading `~` (German compounds and participles)."""
    start = "" if wording.startswith("~") else r"(?<!\w)"
    return re.search(start + re.escape(plain(wording)), sentence) is not None


def _states(sentence: str, fact: Fact) -> bool:
    return all(any(_has(sentence, w) for w in group) for group in fact.wordings)


def _sound(sentence: str, fact: Fact) -> bool:
    """Nothing in the sentence speaks against the fact: no negation the fact itself does not
    have, and nothing of `unless`."""
    own = plain(" ".join([fact.fact, *(w for group in fact.wordings for w in group)]))
    if _negations(sentence) - _negations(own):
        return False
    return not any(_has(sentence, w) for w in fact.unless)


def grade(facts: list[Fact], summary: str) -> Grade:
    """Found: one sentence states the fact, or two neighbouring ones do together (a list item
    after its name). Doubtful: such a sentence also denies something, or the wordings are only
    spread over the whole text."""
    result = Grade()
    sentences = _sentences(summary)
    pairs = [f"{a} {b}" for a, b in zip(sentences, sentences[1:], strict=False)]
    for fact in facts:
        stating = [s for s in [*sentences, *pairs] if _states(s, fact)]
        if any(_sound(s, fact) for s in stating):
            result.found.append(fact.id)
            continue
        result.missed.append(fact.id)
        if fact.critical:
            result.critical_missed.append(fact.id)
        if stating:
            result.doubtful.append((fact.id, f"„{stating[0]}“"))
        elif _states(" ".join(sentences), fact):
            result.doubtful.append((fact.id, "its words are there, but far apart"))
    return result
