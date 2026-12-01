"""Lightweight text analysis without large NLP models: sentences, paragraphs, words, language."""

import re
from typing import Literal

from app.text.stopwords import DE, EN

Language = Literal["de", "en"]

WORD_RE = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", re.UNICODE)

# Abbreviations that are not followed by a sentence end.
ABBREVIATIONS = {
    "z.b",
    "d.h",
    "u.a",
    "usw",
    "bzw",
    "ca",
    "dr",
    "prof",
    "nr",
    "vgl",
    "evtl",
    "ggf",
    "mr",
    "mrs",
    "ms",
    "st",
    "e.g",
    "i.e",
    "etc",
    "vs",
}

OPEN_QUOTES = "„“‚‘\"'»«›‹"
CLOSE_QUOTES = "“”‘’\"'«»‹›"

# Sentence end: . ! ? … (also repeated), optional closing quotation marks/brackets,
# then whitespace and a sentence start (capital letter, digit or opening quotation mark).
_SENT_END = re.compile(
    r"([.!?…]+[" + re.escape(CLOSE_QUOTES) + r")\]]*)\s+(?=[\"„“‚‘»«›‹(\[]?[A-ZÄÖÜ0-9])"
)


def split_paragraphs(text: str) -> list[str]:
    paragraphs = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    return [" ".join(p.split()) for p in paragraphs if p.strip()]


def split_sentences(paragraph: str) -> list[str]:
    sentences: list[str] = []
    start = 0
    for match in _SENT_END.finditer(paragraph):
        end = match.end(1)
        candidate = paragraph[start:end]
        core = candidate.rstrip(CLOSE_QUOTES + ")]")
        if core.endswith("."):
            token = re.findall(r"([\w.]+)$", core[:-1])
            if token and token[0].lower() in ABBREVIATIONS:
                continue
            # Don't treat initials like "J. R." as a sentence end
            if token and len(token[0]) == 1 and token[0].isupper():
                continue
        sentences.append(candidate.strip())
        start = match.end()
    rest = paragraph[start:].strip()
    if rest:
        sentences.append(rest)
    return sentences


def words(text: str) -> list[str]:
    return WORD_RE.findall(text)


def detect_language(text: str) -> Language:
    sample = [w.lower() for w in words(text[:200_000])]
    if not sample:
        return "de"
    de_hits = sum(1 for w in sample if w in DE)
    en_hits = sum(1 for w in sample if w in EN)
    # Umlauts and ß clearly indicate German.
    de_hits += 3 * len(re.findall(r"[äöüß]", text[:200_000].lower()))
    return "en" if en_hits > de_hits else "de"


def is_dialogue(paragraph: str) -> bool:
    stripped = paragraph.lstrip()
    return bool(stripped) and (stripped[0] in OPEN_QUOTES or stripped.startswith(("—", "–", "- ")))
