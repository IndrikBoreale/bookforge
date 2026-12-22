"""M28: how far each paragraph of a chapter text strays from the style profile.

Local and cheap (no Claude): the M2 metrics of one paragraph against the weighted
metrics of the project's style sources. Each axis is a deviation from 0 (as the
profile) to 1 (far off); the score of a paragraph is the mean of its two strongest axes.
"""

import math
import re
from collections import Counter
from typing import Literal

from pydantic import BaseModel

from app.projects import store as projects
from app.style.metrics import AggregatedMetrics
from app.style.profile import overview
from app.text.analysis import Language, is_dialogue, split_sentences, words
from app.text.stopwords import BY_LANGUAGE

Axis = Literal["sentence_length", "long_sentences", "paragraph_length", "dialogue", "word_choice"]
AXES: tuple[Axis, ...] = (
    "sentence_length",
    "long_sentences",
    "paragraph_length",
    "dialogue",
    "word_choice",
)

# Tuned on a real 52,000-word novel against its own profile and 66 books by others: paragraphs
# vary a lot within one style. From 0.5 on, 11 % of the own and 39 % of the foreign ones count.
FAR = math.log(4)  # a ratio of 4 (or 1/4) to the profile counts as fully off
CONFIDENT_WORDS = 40  # shorter paragraphs say little about their sentence and paragraph length
DIALOGUE_TOLERANCE = 0.3  # scenes of talk and of description alternate in every book
REASON = 0.5  # axes from here on are named; a shaded paragraph always has at least one
DIALOGUE_WINDOW = 2  # dialogue is judged over the paragraph and two neighbours on each side
QUOTED = re.compile(r"[„“\"»«]([^„“\"»«]{1,400})[“”\"«»]")
PARAGRAPH_BREAK = re.compile(r"\n[ \t]*\n\s*")


class Reason(BaseModel):
    """For `word_choice`: `word` is the forbidden or repeated word, `value` how often it
    occurs (0 for a forbidden word)."""

    axis: Axis
    value: float
    expected: float
    word: str | None = None


class ParagraphScore(BaseModel):
    start: int
    end: int
    score: float
    axes: dict[Axis, float]
    reasons: list[Reason]


class DriftReport(BaseModel):
    """`available` is false while the project has no style sources with metrics."""

    available: bool
    paragraphs: list[ParagraphScore] = []


def _ratio_deviation(value: float, expected: float) -> float:
    if expected <= 0:
        return 0.0
    return min(1.0, abs(math.log(max(value, 0.5) / expected)) / FAR)


def _paragraphs(text: str) -> list[tuple[int, int]]:
    """Character spans of the paragraphs (blank-line separated), offsets into `text`."""
    spans, at = [], 0
    for brk in PARAGRAPH_BREAK.finditer(text):
        if text[at : brk.start()].strip():
            spans.append((at, brk.start()))
        at = brk.end()
    if text[at:].strip():
        spans.append((at, len(text.rstrip())))
    return spans


def _dialogue_share(paragraph: str, count: int) -> float:
    if not count:
        return 0.0
    if is_dialogue(paragraph):
        return 1.0
    return min(1.0, sum(len(words(q)) for q in QUOTED.findall(paragraph)) / count)


def _word_choice(
    tokens: list[str], stop: set[str] | frozenset[str], forbidden: set[str]
) -> tuple[float, Reason | None]:
    """A forbidden word is fully off; a content word three or more times is a repetition."""
    for token in tokens:
        if token.lower() in forbidden:
            return 1.0, Reason(axis="word_choice", value=0, expected=0, word=token)
    content = Counter(t.lower() for t in tokens if t.lower() not in stop and len(t) > 3)
    if not content:
        return 0.0, None
    word, count = content.most_common(1)[0]
    reason = Reason(axis="word_choice", value=count, expected=0, word=word)
    return min(1.0, max(0, count - 2) / 3), reason


def score_text(
    text: str,
    agg: AggregatedMetrics,
    language: Language,
    forbidden: list[str] | None = None,
) -> list[ParagraphScore]:
    stop = BY_LANGUAGE[language]
    banned = {w.lower() for w in forbidden or [] if " " not in w}
    # Scene breaks and other lines without words are not paragraphs of prose
    spans = [(s, e) for s, e in _paragraphs(text) if words(text[s:e])]
    parts = [text[s:e] for s, e in spans]
    tokens = [words(p) for p in parts]
    shares = [_dialogue_share(p, len(t)) for p, t in zip(parts, tokens, strict=True)]
    long_limit = max(agg.sentence_length_p90, 5)
    scores = []
    for i, ((start, end), part, toks) in enumerate(zip(spans, parts, tokens, strict=True)):
        lengths = [len(words(s)) for s in split_sentences(" ".join(part.split()))]
        lengths = [n for n in lengths if n] or [len(toks)]
        mean = sum(lengths) / len(lengths)
        long_share = sum(1 for n in lengths if n > long_limit) / len(lengths)
        window = shares[max(0, i - DIALOGUE_WINDOW) : i + DIALOGUE_WINDOW + 1]
        dialogue = sum(window) / len(window)
        confidence = min(1.0, len(toks) / CONFIDENT_WORDS)
        choice, choice_reason = _word_choice(toks, stop, banned)
        values = {
            "sentence_length": (round(mean, 1), agg.sentence_length_mean),
            "long_sentences": (round(long_share, 2), 0.1),
            "paragraph_length": (float(len(toks)), agg.paragraph_length_mean),
            "dialogue": (round(dialogue, 2), agg.dialogue_ratio),
        }
        axes: dict[Axis, float] = {
            "sentence_length": confidence * _ratio_deviation(mean, agg.sentence_length_mean),
            "long_sentences": confidence * min(1.0, max(0.0, long_share - 0.1) / 0.5),
            "paragraph_length": confidence * _ratio_deviation(len(toks), agg.paragraph_length_mean),
            "dialogue": min(
                1.0, max(0.0, abs(dialogue - agg.dialogue_ratio) - DIALOGUE_TOLERANCE) / 0.5
            ),
            "word_choice": choice,
        }
        axes = {k: round(v, 2) for k, v in axes.items()}
        strongest = sorted(AXES, key=lambda a: axes[a], reverse=True)[:2]
        reasons = [
            Reason(axis=a, value=values[a][0], expected=round(values[a][1], 2))
            if a in values
            else choice_reason
            for a in strongest
            if axes[a] >= REASON
        ]
        score = round(sum(axes[a] for a in strongest) / 2, 2)
        scores.append(ParagraphScore(start=start, end=end, score=score, axes=axes, reasons=reasons))
    return scores


def paragraph_scores(slug: str, text: str) -> DriftReport:
    data = overview(slug)
    if data.aggregated is None:
        return DriftReport(available=False)
    project = projects.get_project(slug)
    forbidden = project.style_profile.forbidden_words
    return DriftReport(
        available=True,
        paragraphs=score_text(text, data.aggregated, project.language, forbidden),
    )
