"""Leichtgewichtige Textanalyse ohne große NLP-Modelle: Sätze, Absätze, Wörter, Sprache."""

import re
from typing import Literal

from app.text.stopwords import DE, EN

Language = Literal["de", "en"]

WORD_RE = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", re.UNICODE)

# Abkürzungen, nach denen kein Satzende folgt.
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

# Satzende: . ! ? … (auch mehrfach), optional schließende Anführungszeichen/Klammern,
# danach Leerraum und ein Satzanfang (Großbuchstabe, Ziffer oder öffnendes Anführungszeichen).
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
            # Initialen wie "J. R." nicht als Satzende werten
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
    # Umlaute und ß sprechen klar für Deutsch.
    de_hits += 3 * len(re.findall(r"[äöüß]", text[:200_000].lower()))
    return "en" if en_hits > de_hits else "de"


def is_dialogue(paragraph: str) -> bool:
    stripped = paragraph.lstrip()
    return bool(stripped) and (stripped[0] in OPEN_QUOTES or stripped.startswith(("—", "–", "- ")))
