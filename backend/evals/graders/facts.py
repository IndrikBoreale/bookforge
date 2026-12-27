"""Approval: which listed facts the summary passes on to later chapters.

Words are compared, not meaning, so this grader never decides alone. A fact it does not find for
sure becomes a question to the owner, with the sentences that come closest. And because a false
sentence can have all the right words, the owner also reads what it takes for found
(suites/approval.py)."""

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


MAX_SHOWN = 3
NOTHING_CLOSE = "no sentence comes close"


def _split(text: str) -> list[str]:
    """The sentences as they were written, each on one line."""
    return [" ".join(s.split()) for s in _END.split(text) if s.strip()]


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


def _closest(raw: list[str], fact: Fact) -> str:
    """For every group of wordings the first sentence that has one of them."""
    keys = [plain(s) for s in raw]
    hits = []
    for group in fact.wordings:
        hits += [i for i, s in enumerate(keys) if any(_has(s, w) for w in group)][:1]
    shown = [raw[i] for i in sorted(set(hits))[:MAX_SHOWN]]
    return " … ".join(f"„{s}“" for s in shown) or NOTHING_CLOSE


def grade(facts: list[Fact], summary: str) -> Grade:
    """Found: one sentence states the fact, or two neighbouring ones do together (a list item
    after its name). Everything else is doubtful, with what the owner needs to decide it."""
    result = Grade()
    raw = _split(summary)
    windows = [*raw, *(f"{a} {b}" for a, b in zip(raw, raw[1:], strict=False))]
    for fact in facts:
        stating = [w for w in windows if _states(plain(w), fact)]
        if any(_sound(plain(w), fact) for w in stating):
            result.found.append(fact.id)
            continue
        result.missed.append(fact.id)
        if fact.critical:
            result.critical_missed.append(fact.id)
        said = f"„{stating[0]}“" if stating else _closest(raw, fact)
        result.doubtful.append((fact.id, said))
    return result


def none_of(facts: list[Fact]) -> Grade:
    """There is no summary, so there is nothing to ask either."""
    return Grade(missed=[f.id for f in facts], critical_missed=[f.id for f in facts if f.critical])
