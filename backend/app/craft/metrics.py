"""Computed craft metrics of a chapter: dialogue share, pacing, POV, adverbs, filter words,
repetition. Pure text analysis, no model calls.

Every marker carries an offset into the chapter text so the UI can select the passage in the
editor, exactly like the M4 check issues.
"""

import re
import statistics
from collections import Counter
from typing import Literal

from pydantic import BaseModel

from app.style.metrics import compute_metrics
from app.text.analysis import Language, is_dialogue, split_sentences, words
from app.text.stopwords import BY_LANGUAGE

MarkerKind = Literal["adverb", "filter_word", "repetition", "sentence_start", "pov"]
Person = Literal["first", "third", "unknown"]

SEGMENTS = 10
REPEAT_WINDOW = 40
MAX_MARKERS_PER_KIND = 150

SCENE_BREAK = re.compile(r"^\s*(?:(?:\*\s*){3,}|#{1,3}|-{3,}|~{3,}|(?:\*\s+){2}\*)\s*$")
PARAGRAPH = re.compile(r"(?:(?!\n\s*\n).)+", re.S)
# Quoted speech: German „…“ and »…«, English “…” and "…". Lazy up to the first closing mark.
QUOTED = re.compile(r"[„“\"»][^„\n]{0,800}?[“”\"«]")
WORD = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", re.UNICODE)

ADVERBS_DE = {
    "plötzlich",
    "sehr",
    "wirklich",
    "eigentlich",
    "irgendwie",
    "ziemlich",
    "total",
    "völlig",
    "absolut",
    "unglaublich",
    "extrem",
    "furchtbar",
    "schrecklich",
    "unheimlich",
    "wahnsinnig",
    "langsam",
    "schnell",
    "leise",
    "vorsichtig",
    "sanft",
    "hastig",
    "sichtlich",
    "offensichtlich",
    "tatsächlich",
    "natürlich",
    "einfach",
    "bloß",
    "irgendwann",
    "regelrecht",
    "förmlich",
}
# Words ending in -ly that are not adverbs (or are too common to be useful).
NOT_ADVERBS_EN = {
    "only",
    "family",
    "early",
    "reply",
    "supply",
    "apply",
    "rely",
    "holy",
    "ugly",
    "belly",
    "jelly",
    "bully",
    "lonely",
    "lovely",
    "friendly",
    "silly",
    "ally",
    "italy",
    "july",
    "fly",
    "daily",
    "elderly",
    "curly",
    "chilly",
    "hilly",
    "oily",
    "lily",
    "folly",
    "rally",
    "tally",
    "sally",
    "billy",
    "molly",
    "kelly",
    "emily",
    "assembly",
    "anomaly",
    "monopoly",
    "comply",
    "multiply",
    "imply",
    "costly",
    "likely",
    "unlikely",
    "deadly",
    "ghostly",
    "worldly",
    "scaly",
    "wily",
    "surly",
    "burly",
}
FILTER_WORDS = {
    "de": {
        "sah",
        "sahen",
        "sieht",
        "hörte",
        "hörten",
        "hört",
        "spürte",
        "spürten",
        "spürt",
        "fühlte",
        "fühlten",
        "fühlt",
        "bemerkte",
        "bemerkten",
        "bemerkt",
        "merkte",
        "merkten",
        "dachte",
        "dachten",
        "schien",
        "schienen",
        "scheint",
        "wusste",
        "wussten",
        "beschloss",
        "beobachtete",
        "erkannte",
        "realisierte",
    },
    "en": {
        "saw",
        "sees",
        "heard",
        "hears",
        "felt",
        "feels",
        "noticed",
        "notices",
        "realized",
        "realised",
        "realizes",
        "wondered",
        "wonders",
        "seemed",
        "seems",
        "watched",
        "knew",
        "decided",
        "thought",
    },
}
PRONOUNS = {
    "de": {
        "first": {"ich", "mich", "mir", "mein", "meine", "meinen", "meinem", "meiner", "meines"},
        # "sie" is ambiguous (she/they/formal you) and left out on purpose.
        "third": {"er", "ihn", "ihm", "sein", "seine", "seinen", "seinem", "seiner", "seines"},
        "third_f": {"ihr", "ihre", "ihren", "ihrem", "ihrer", "ihres"},
    },
    "en": {
        "first": {"i", "me", "my", "mine", "myself"},
        "third": {"he", "him", "his", "himself"},
        "third_f": {"she", "her", "hers", "herself"},
    },
}


class Marker(BaseModel):
    kind: MarkerKind
    offset: int
    length: int
    text: str
    message_key: str
    message_params: dict = {}


class SceneMetrics(BaseModel):
    index: int
    offset: int
    length: int
    word_count: int
    dialogue_ratio: float
    sentence_length_mean: float
    paragraph_count: int
    person: Person
    viewpoint: str | None


class Segment(BaseModel):
    """A slice of about a tenth of the chapter, the basis of the pacing chart."""

    index: int
    offset: int
    word_count: int
    sentence_length_mean: float
    dialogue_ratio: float
    paragraph_length_mean: float


class CraftMetrics(BaseModel):
    word_count: int
    sentence_count: int
    paragraph_count: int
    dialogue_ratio: float
    sentence_length_mean: float
    sentence_length_p90: float
    sentence_length_histogram: dict[str, int]
    paragraph_length_mean: float
    lexical_variety: float
    adverbs_per_1000: float
    filter_words_per_1000: float
    repetitions_per_1000: float
    person: Person
    scenes: list[SceneMetrics]
    segments: list[Segment]
    top_adverbs: list[tuple[str, int]]
    top_filter_words: list[tuple[str, int]]
    top_repetitions: list[tuple[str, int]]
    markers: list[Marker]


def _paragraph_spans(text: str) -> list[tuple[int, str]]:
    return [(m.start(), m.group(0)) for m in PARAGRAPH.finditer(text) if m.group(0).strip()]


def _quoted_mask(text: str) -> list[tuple[int, int]]:
    """Character ranges that are dialogue: quoted speech and paragraphs opened by a dash."""
    ranges = [(m.start(), m.end()) for m in QUOTED.finditer(text)]
    for start, raw in _paragraph_spans(text):
        if raw.lstrip().startswith(("—", "–", "- ")):
            ranges.append((start, start + len(raw)))
    return sorted(ranges)


def _in_ranges(pos: int, ranges: list[tuple[int, int]]) -> bool:
    # Linear scan is fine: a chapter has a few hundred quotes at most.
    return any(start <= pos < end for start, end in ranges)


def _per_1000(count: int, total: int) -> float:
    return round(count * 1000 / total, 2) if total else 0.0


def _stem(word: str, language: Language) -> str:
    w = word.casefold()
    endings = (
        ("en", "es", "er", "em", "e", "n", "s") if language == "de" else ("ing", "ed", "es", "s")
    )
    for ending in endings:
        if w.endswith(ending) and len(w) - len(ending) >= 4:
            return w[: -len(ending)]
    return w


def _is_adverb(token: str, language: Language) -> bool:
    w = token.casefold()
    if language == "de":
        return w in ADVERBS_DE or (w.endswith("weise") and len(w) > 8)
    return len(w) > 4 and w.endswith("ly") and w not in NOT_ADVERBS_EN


def _scenes(text: str) -> list[tuple[int, int]]:
    """Scene ranges (start, end) split at scene break lines like * * * or ###."""
    breaks = [m for m in re.finditer(r"^.*$", text, flags=re.M) if SCENE_BREAK.match(m.group(0))]
    bounds = []
    start = 0
    for m in breaks:
        if text[start : m.start()].strip():
            bounds.append((start, m.start()))
        start = m.end()
    if text[start:].strip() or not bounds:
        bounds.append((start, len(text)))
    return bounds


def _person(counts: Counter[str]) -> Person:
    first, third = counts["first"], counts["third"] + counts["third_f"]
    if first + third < 3:
        return "unknown"
    if first >= 2 * third:
        return "first"
    if third >= 2 * first:
        return "third"
    return "unknown"


def _sentence_lengths(raw: str) -> list[int]:
    lengths = []
    for sentence in split_sentences(" ".join(raw.split())):
        n = len(words(sentence))
        if n:
            lengths.append(n)
    return lengths


def _block_stats(paragraphs: list[tuple[int, str]]) -> tuple[int, float, float, float]:
    """Word count, mean sentence length, dialogue share and mean paragraph length."""
    lengths: list[int] = []
    total = 0
    dialogue = 0
    para_lengths = []
    for _, raw in paragraphs:
        n = len(words(raw))
        total += n
        para_lengths.append(n)
        if is_dialogue(raw):
            dialogue += n
        else:
            dialogue += sum(len(words(m.group(0))) for m in QUOTED.finditer(raw))
        lengths += _sentence_lengths(raw)
    return (
        total,
        round(statistics.fmean(lengths), 2) if lengths else 0.0,
        round(min(1.0, dialogue / total), 3) if total else 0.0,
        round(statistics.fmean(para_lengths), 2) if para_lengths else 0.0,
    )


def compute(text: str, language: Language, names: list[str] | None = None) -> CraftMetrics:
    names = names or []
    stop = BY_LANGUAGE[language]
    base = compute_metrics(text, language)
    dialogue_ranges = _quoted_mask(text)
    name_words = {w.casefold() for n in names for w in words(n)}
    pronouns = PRONOUNS[language]
    filters = FILTER_WORDS[language]

    tokens = [(m.start(), m.group(0)) for m in WORD.finditer(text)]
    markers: dict[str, list[Marker]] = {k: [] for k in MarkerKind.__args__}
    adverbs: Counter[str] = Counter()
    filter_hits: Counter[str] = Counter()
    repeats: Counter[str] = Counter()
    last_seen: dict[str, int] = {}

    def add(kind: str, offset: int, token: str, key: str, **params: object) -> None:
        if len(markers[kind]) < MAX_MARKERS_PER_KIND:
            markers[kind].append(
                Marker(
                    kind=kind,
                    offset=offset,
                    length=len(token),
                    text=token,
                    message_key=key,
                    message_params=params,
                )
            )

    for index, (offset, token) in enumerate(tokens):
        lower = token.casefold()
        in_dialogue = _in_ranges(offset, dialogue_ranges)
        if _is_adverb(token, language):
            adverbs[lower] += 1
            add("adverb", offset, token, "craft.marker.adverb", word=token)
        if not in_dialogue and lower in filters:
            filter_hits[lower] += 1
            add("filter_word", offset, token, "craft.marker.filter_word", word=token)
        if lower in stop or len(lower) < (5 if language == "de" else 4) or lower in name_words:
            continue
        stem = _stem(token, language)
        previous = last_seen.get(stem)
        if previous is not None and index - previous <= REPEAT_WINDOW:
            repeats[lower] += 1
            add(
                "repetition",
                offset,
                token,
                "craft.marker.repetition",
                word=token,
                distance=index - previous,
            )
        last_seen[stem] = index

    # Three or more narration sentences in a row that open with the same word.
    run_word, run_length = "", 0
    for start, raw in _paragraph_spans(text):
        if is_dialogue(raw):
            run_word, run_length = "", 0
            continue
        flat = raw.replace("\n", " ")
        cursor = 0
        for sentence in split_sentences(flat):
            idx = flat.find(sentence, cursor)
            if idx < 0:
                continue
            cursor = idx + len(sentence)
            first = words(sentence)
            if not first:
                continue
            opener = first[0]
            if opener.casefold() == run_word:
                run_length += 1
            else:
                run_word, run_length = opener.casefold(), 1
            if run_length == 3:
                pos = start + idx + sentence.find(opener)
                add("sentence_start", pos, opener, "craft.marker.sentence_start", word=opener)

    scenes = []
    scene_person: list[Person] = []
    for index, (start, end) in enumerate(_scenes(text), start=1):
        body = text[start:end]
        paragraphs = [(start + o, raw) for o, raw in _paragraph_spans(body)]
        word_count, mean, dialogue, _ = _block_stats(paragraphs)
        counts: Counter[str] = Counter()
        mentions: Counter[str] = Counter()
        for m in WORD.finditer(body):
            if _in_ranges(start + m.start(), dialogue_ranges):
                continue
            lower = m.group(0).casefold()
            for group, members in pronouns.items():
                if lower in members:
                    counts[group] += 1
        for name in names:
            # Count mentions in narration only: the viewpoint character is named there most.
            for m in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", body):
                if not _in_ranges(start + m.start(), dialogue_ranges):
                    mentions[name] += 1
        person = _person(counts)
        scene_person.append(person)
        lead = body.lstrip()
        offset = start + (len(body) - len(lead))
        scenes.append(
            SceneMetrics(
                index=index,
                offset=offset,
                length=len(lead.rstrip()),
                word_count=word_count,
                dialogue_ratio=dialogue,
                sentence_length_mean=mean,
                paragraph_count=len(paragraphs),
                person=person,
                viewpoint=mentions.most_common(1)[0][0] if mentions else None,
            )
        )

    known = [p for p in scene_person if p != "unknown"]
    chapter_person: Person = Counter(known).most_common(1)[0][0] if known else "unknown"
    for scene in scenes:
        if chapter_person != "unknown" and scene.person not in ("unknown", chapter_person):
            snippet = text[scene.offset : scene.offset + min(scene.length, 60)]
            add(
                "pov",
                scene.offset,
                snippet,
                "craft.marker.pov_person",
                scene=scene.index,
                person=scene.person,
                expected=chapter_person,
            )

    return CraftMetrics(
        word_count=base.word_count,
        sentence_count=base.sentence_count,
        paragraph_count=base.paragraph_count,
        dialogue_ratio=base.dialogue_ratio,
        sentence_length_mean=base.sentence_length_mean,
        sentence_length_p90=base.sentence_length_p90,
        sentence_length_histogram=base.sentence_length_histogram,
        paragraph_length_mean=base.paragraph_length_mean,
        lexical_variety=base.lexical_variety,
        adverbs_per_1000=_per_1000(sum(adverbs.values()), base.word_count),
        filter_words_per_1000=_per_1000(sum(filter_hits.values()), base.word_count),
        repetitions_per_1000=_per_1000(sum(repeats.values()), base.word_count),
        person=chapter_person,
        scenes=scenes,
        segments=_segments(text),
        top_adverbs=adverbs.most_common(10),
        top_filter_words=filter_hits.most_common(10),
        top_repetitions=repeats.most_common(10),
        markers=sorted(
            (m for group in markers.values() for m in group), key=lambda m: (m.offset, m.kind)
        ),
    )


def _segments(text: str) -> list[Segment]:
    """Split the chapter at paragraph boundaries into about SEGMENTS slices of equal words."""
    paragraphs = [
        (o, raw) for o, raw in _paragraph_spans(text) if not SCENE_BREAK.match(raw.strip())
    ]
    total = sum(len(words(raw)) for _, raw in paragraphs)
    if not total:
        return []
    target = total / min(SEGMENTS, len(paragraphs))
    groups: list[list[tuple[int, str]]] = [[]]
    count = 0
    for paragraph in paragraphs:
        if groups[-1] and count >= target * len(groups) and len(groups) < SEGMENTS:
            groups.append([])
        groups[-1].append(paragraph)
        count += len(words(paragraph[1]))
    segments = []
    for index, group in enumerate(groups, start=1):
        word_count, mean, dialogue, para_mean = _block_stats(group)
        segments.append(
            Segment(
                index=index,
                offset=group[0][0],
                word_count=word_count,
                sentence_length_mean=mean,
                dialogue_ratio=dialogue,
                paragraph_length_mean=para_mean,
            )
        )
    return segments
