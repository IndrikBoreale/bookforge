"""Eigene Prüfungen ohne LanguageTool: Satzlänge, verbotene Wörter, Namen, Typografie."""

import re
from collections import Counter

from app.checks.models import Issue
from app.text.analysis import split_sentences, words

GERMAN_ENDINGS = r"(?:e|en|em|er|es|n|s)?"


def sentence_spans(text: str) -> list[tuple[int, str]]:
    """Sätze mit Startposition im Originaltext."""
    spans: list[tuple[int, str]] = []
    for para in re.finditer(r"(?:(?!\n\s*\n).)+", text, flags=re.S):
        raw = para.group(0)
        flat = raw.replace("\n", " ")  # gleiche Länge, Positionen bleiben gültig
        cursor = 0
        for sentence in split_sentences(flat):
            idx = flat.find(sentence, cursor)
            if idx < 0:
                continue
            spans.append((para.start() + idx, sentence))
            cursor = idx + len(sentence)
    return spans


def sentence_length(text: str, maximum: int) -> list[Issue]:
    issues = []
    for start, sentence in sentence_spans(text):
        n = len(words(sentence))
        if n > maximum and sentence.strip() != "* * *":
            issues.append(
                Issue(
                    kind="sentence_length",
                    offset=start,
                    length=len(sentence),
                    text=sentence,
                    rule_id="BF:SENTENCE_LENGTH",
                    message_key="check.sentence_too_long",
                    message_params={"words": n, "max": maximum},
                )
            )
    return issues


def forbidden_words(text: str, forbidden: list[str], language: str) -> list[Issue]:
    issues = []
    for phrase in forbidden:
        phrase = phrase.strip()
        if not phrase:
            continue
        ending = GERMAN_ENDINGS if language == "de" and " " not in phrase else ""
        pattern = re.compile(rf"(?<!\w){re.escape(phrase)}{ending}(?!\w)", re.IGNORECASE)
        for m in pattern.finditer(text):
            issues.append(
                Issue(
                    kind="forbidden_word",
                    offset=m.start(),
                    length=m.end() - m.start(),
                    text=m.group(0),
                    rule_id="BF:FORBIDDEN",
                    message_key="check.forbidden_word",
                    message_params={"word": phrase},
                )
            )
    return issues


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def name_parts(names: list[str]) -> set[str]:
    """Einzelwörter aller Namen und Aliase, z.B. 'Mara Lindqvist' -> Mara, Lindqvist."""
    parts = set()
    for name in names:
        for part in words(name):
            if len(part) >= 2:
                parts.add(part)
    return parts


def word_variants(word: str) -> set[str]:
    """Genitiv- und Pluralformen von Namen: Maras, Skarviks, Lindqvist's."""
    w = word.strip("’'")
    variants = {w}
    for suffix in ("’s", "'s", "s", "es", "n"):
        if w.endswith(suffix) and len(w) > len(suffix) + 2:
            variants.add(w[: -len(suffix)])
    return variants


def is_known(word: str, known: set[str]) -> bool:
    folded = {k.casefold() for k in known}
    return any(v.casefold() in folded for v in word_variants(word))


def closest_name(word: str, parts: set[str]) -> str | None:
    """Ähnlichsten Namen finden, wenn das Wort wie ein Tippfehler davon aussieht."""
    if len(word) < 4:
        return None
    best: tuple[int, str] | None = None
    for part in parts:
        if len(part) < 4 or part[0].casefold() != word[0].casefold():
            continue
        limit = 1 if len(part) < 7 else 2
        distance = _levenshtein(word.casefold(), part.casefold())
        if 0 < distance <= limit and (best is None or distance < best[0]):
            best = (distance, part)
    return best[1] if best else None


def name_typos_heuristic(text: str, parts: set[str], known: set[str]) -> list[Issue]:
    """Fallback ohne LanguageTool: großgeschriebene, seltene Wörter nahe an einem Namen."""
    counts = Counter(m.group(0) for m in re.finditer(r"\b[A-ZÄÖÜ][\wäöüß]+", text))
    issues = []
    for m in re.finditer(r"\b[A-ZÄÖÜ][\wäöüß]+", text):
        token = m.group(0)
        if counts[token] > 2 or is_known(token, known):
            continue
        name = closest_name(token, parts)
        if name and counts.get(name, 0) >= counts[token]:
            issues.append(name_issue(m.start(), token, name))
    return issues


def name_issue(offset: int, token: str, name: str) -> Issue:
    return Issue(
        kind="name",
        offset=offset,
        length=len(token),
        text=token,
        rule_id="BF:NAME",
        message_key="check.name_typo",
        message_params={"name": name},
        replacements=[name],
    )


def typography(text: str, language: str) -> list[Issue]:
    issues = []

    def add(m: re.Match, key: str, replacement: str | None = None) -> None:
        issues.append(
            Issue(
                kind="typography",
                offset=m.start(),
                length=m.end() - m.start(),
                text=m.group(0),
                rule_id=f"BF:{key.upper()}",
                message_key=f"check.{key}",
                replacements=[replacement] if replacement else [],
            )
        )

    for m in re.finditer(r'"', text):
        add(m, "straight_quote")
    if language == "de":
        # Englische öffnende Anführungszeichen vor einem Wort statt „
        for m in re.finditer(r"(?:(?<=\s)|^)“(?=\w)", text, flags=re.M):
            add(m, "wrong_quote", "„")
    else:
        for m in re.finditer(r"„", text):
            add(m, "wrong_quote", "“")
    for m in re.finditer(r"(?<!\.)\.\.\.(?!\.)", text):
        add(m, "ellipsis", "…")
    for m in re.finditer(r"(?<=\S)  +(?=\S)", text):
        add(m, "double_space", " ")
    return issues
