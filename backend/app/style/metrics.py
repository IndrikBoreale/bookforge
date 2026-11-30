"""Messbare Stilmerkmale eines Textes."""

import re
import statistics
from collections import Counter

from pydantic import BaseModel

from app.text.analysis import Language, is_dialogue, split_paragraphs, split_sentences, words
from app.text.stopwords import BY_LANGUAGE

TOP_N = 25


class TextMetrics(BaseModel):
    word_count: int
    sentence_count: int
    paragraph_count: int
    sentence_length_mean: float
    sentence_length_median: float
    sentence_length_p90: float
    sentence_length_histogram: dict[str, int]
    paragraph_length_mean: float
    dialogue_ratio: float
    lexical_variety: float
    top_words: list[tuple[str, int]]
    top_phrases: list[tuple[str, int]]
    top_sentence_starts: list[tuple[str, int]]


HISTOGRAM_BUCKETS = [(1, 5), (6, 10), (11, 15), (16, 20), (21, 30), (31, 45), (46, 10_000)]


def _bucket_label(lo: int, hi: int) -> str:
    return f"{lo}+" if hi >= 10_000 else f"{lo}-{hi}"


def _percentile(values: list[int], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))
    return float(ordered[idx])


def _variety(tokens: list[str], window: int = 1000) -> float:
    """Wortschatzbreite als mittlere Type-Token-Ratio über feste Fenster (längenunabhängig)."""
    if not tokens:
        return 0.0
    if len(tokens) <= window:
        return len(set(tokens)) / len(tokens)
    ratios = [
        len(set(tokens[i : i + window])) / window
        for i in range(0, len(tokens) - window + 1, window)
    ]
    return sum(ratios) / len(ratios)


def compute_metrics(text: str, language: Language) -> TextMetrics:
    stop = BY_LANGUAGE[language]
    paragraphs = split_paragraphs(text)
    sentence_lengths: list[int] = []
    paragraph_lengths: list[int] = []
    starts: Counter[str] = Counter()
    dialogue_words = 0
    all_tokens: list[str] = []

    for paragraph in paragraphs:
        para_words = words(paragraph)
        paragraph_lengths.append(len(para_words))
        if is_dialogue(paragraph):
            dialogue_words += len(para_words)
        for sentence in split_sentences(paragraph):
            sent_words = words(sentence)
            if not sent_words:
                continue
            sentence_lengths.append(len(sent_words))
            starts[sent_words[0].lower()] += 1
        all_tokens.extend(w.lower() for w in para_words)

    # Dialoge innerhalb eines Absatzes zusätzlich über Anführungszeichen zählen
    if not dialogue_words:
        quoted = re.findall(r"[„“\"»«]([^„“\"»«]{1,400})[“”\"«»]", text)
        dialogue_words = sum(len(words(q)) for q in quoted)

    content = [t for t in all_tokens if t not in stop and len(t) > 2]
    phrases: Counter[str] = Counter()
    for a, b in zip(all_tokens, all_tokens[1:], strict=False):
        if (a not in stop or b not in stop) and len(a) > 2 and len(b) > 2:
            phrases[f"{a} {b}"] += 1

    histogram = {
        _bucket_label(lo, hi): sum(1 for n in sentence_lengths if lo <= n <= hi)
        for lo, hi in HISTOGRAM_BUCKETS
    }
    word_count = len(all_tokens)
    return TextMetrics(
        word_count=word_count,
        sentence_count=len(sentence_lengths),
        paragraph_count=len(paragraphs),
        sentence_length_mean=round(statistics.fmean(sentence_lengths), 2)
        if sentence_lengths
        else 0.0,
        sentence_length_median=float(statistics.median(sentence_lengths))
        if sentence_lengths
        else 0.0,
        sentence_length_p90=_percentile(sentence_lengths, 0.9),
        sentence_length_histogram=histogram,
        paragraph_length_mean=round(statistics.fmean(paragraph_lengths), 2)
        if paragraph_lengths
        else 0.0,
        dialogue_ratio=round(min(1.0, dialogue_words / word_count), 3) if word_count else 0.0,
        lexical_variety=round(_variety(all_tokens), 3),
        top_words=Counter(content).most_common(TOP_N),
        top_phrases=[(p, n) for p, n in phrases.most_common(TOP_N) if n > 1],
        top_sentence_starts=starts.most_common(10),
    )


class AggregatedMetrics(BaseModel):
    sources: int
    word_count: int
    sentence_length_mean: float
    sentence_length_median: float
    sentence_length_p90: float
    paragraph_length_mean: float
    dialogue_ratio: float
    lexical_variety: float
    top_words: list[tuple[str, float]]
    suggested_sentence_target: int
    suggested_sentence_max: int


def aggregate(items: list[tuple[TextMetrics, float]]) -> AggregatedMetrics | None:
    """Gewichteter Mittelwert. Gewicht wirkt pro Quelle, unabhängig von der Buchlänge,
    damit ein langes Fremdbuch eigene Texte nicht überstimmt."""
    items = [(m, w) for m, w in items if w > 0 and m.sentence_count > 0]
    if not items:
        return None
    total = sum(w for _, w in items)

    def avg(attr: str) -> float:
        return round(sum(getattr(m, attr) * w for m, w in items) / total, 3)

    word_scores: Counter[str] = Counter()
    for m, w in items:
        top_total = sum(n for _, n in m.top_words) or 1
        for word, n in m.top_words:
            word_scores[word] += w * n / top_total

    mean = avg("sentence_length_mean")
    p90 = avg("sentence_length_p90")
    return AggregatedMetrics(
        sources=len(items),
        word_count=sum(m.word_count for m, _ in items),
        sentence_length_mean=mean,
        sentence_length_median=avg("sentence_length_median"),
        sentence_length_p90=p90,
        paragraph_length_mean=avg("paragraph_length_mean"),
        dialogue_ratio=avg("dialogue_ratio"),
        lexical_variety=avg("lexical_variety"),
        top_words=[(w, round(s, 3)) for w, s in word_scores.most_common(TOP_N)],
        suggested_sentence_target=max(3, round(mean)),
        suggested_sentence_max=max(5, round(p90 * 1.3)),
    )
