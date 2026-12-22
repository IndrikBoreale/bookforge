"""The recording script of the approved book as a ZIP with one file per chapter, plus an
opening and a closing announcement. SSML for speech synthesis, plain text for a narrator.
Everything is built locally."""

import io
import re
import zipfile
from collections.abc import Callable
from xml.sax.saxutils import escape, quoteattr

from app.audiobook.models import Pronunciation, ScriptFormat, StoredAudiobook
from app.export.book import (
    SCENE_BREAK,
    BookData,
    chapter_heading,
    inline_runs,
    paragraphs,
)
from app.export.typography import normalize
from app.projects.store import slugify
from app.prompts import load_prompts

T = load_prompts("audiobook")
LANG = {"de": "de-DE", "en": "en-US"}
# Characters XML 1.0 does not allow, not even escaped
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
HEADING_PAUSE = '<break time="1500ms"/>'
SCENE_PAUSE = '<break time="2500ms"/>'


def speaker(lexicon: list[Pronunciation], german: bool) -> Callable[[str], str]:
    """Escapes a text for SSML and marks every word of the lexicon with its pronunciation."""
    entries = {e.term: e for e in lexicon if e.ipa or e.spoken}
    if not entries:
        return escape
    terms = "|".join(re.escape(t) for t in sorted(entries, key=len, reverse=True))
    # The German genitive: "Skarviks" is spoken like "Skarvik" plus s
    pattern = re.compile(rf"(?<!\w)({terms})({'s?' if german else ''})(?!\w)")

    def mark(match: re.Match[str]) -> str:
        entry, suffix = entries[match.group(1)], match.group(2)
        word = escape(match.group(0))
        if entry.ipa:
            return f'<phoneme alphabet="ipa" ph={quoteattr(entry.ipa + suffix)}>{word}</phoneme>'
        return f"<sub alias={quoteattr(entry.spoken + suffix)}>{word}</sub>"

    def speak(text: str) -> str:
        parts, end = [], 0
        for match in pattern.finditer(text):
            parts += [escape(text[end : match.start()]), mark(match)]
            end = match.end()
        return "".join([*parts, escape(text[end:])])

    return speak


def _announcement(book: BookData, narrator: str, key: str) -> list[str]:
    t = T[book.project.language]
    info = book.project.book
    lines = [t[key].format(title=book.project.title)]
    if key == "opening" and info.subtitle.strip():
        lines.append(info.subtitle.strip())
    if info.author.strip():
        lines.append(t["author"].format(author=info.author.strip()))
    if narrator.strip():
        lines.append(t["narrator"].format(narrator=narrator.strip()))
    return [line if line[-1] in ".!?…" else line + "." for line in lines]


def _ssml(heading: list[str], body: list[str], lang: str, speak: Callable[[str], str]) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis"'
        f' xml:lang="{LANG[lang]}">',
        *(f"<p>{speak(line)}</p>" for line in heading),
        HEADING_PAUSE,
    ]
    for paragraph in body:
        if paragraph == SCENE_BREAK:
            lines.append(SCENE_PAUSE)
            continue
        runs = []
        for text, bold, italic in inline_runs(paragraph):
            spoken = speak(text)
            level = ' level="strong"' if bold else ""
            runs.append(f"<emphasis{level}>{spoken}</emphasis>" if bold or italic else spoken)
        lines.append(f"<p>{''.join(runs)}</p>")
    return CONTROL_RE.sub("", "\n".join([*lines, "</speak>"])) + "\n"


def _text(heading: list[str], body: list[str], lang: str) -> str:
    plain = [
        T[lang]["scene_break"]
        if p == SCENE_BREAK
        else "".join(text for text, _bold, _italic in inline_runs(p))
        for p in body
    ]
    return "\n\n".join([*heading, *plain]) + "\n"


def _lexicon_text(lexicon: list[Pronunciation]) -> str:
    lines = []
    for entry in sorted(lexicon, key=lambda e: e.term.casefold()):
        ipa = f"[{entry.ipa}]" if entry.ipa else ""
        lines.append(f"{entry.term}: " + " ".join(p for p in (entry.spoken, ipa) if p))
    return "\n".join(lines) + "\n"


def build(book: BookData, stored: StoredAudiobook, fmt: ScriptFormat) -> bytes:
    lang = book.project.language
    t = T[lang]
    speak = speaker(stored.lexicon, lang == "de")
    parts = [(t["opening_file"], _announcement(book, stored.narrator, "opening"), [])]
    for chapter in book.chapters:
        label, title = chapter_heading(lang, chapter)
        body = [p if p == SCENE_BREAK else normalize(p, lang) for p in paragraphs(chapter.content)]
        heading = [f"{label}. {title}" if title else f"{label}."]
        parts.append((slugify(label), heading, body))
    parts.append((t["closing_file"], _announcement(book, stored.narrator, "closing"), []))

    width = max(2, len(str(len(parts))))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for i, (name, heading, body) in enumerate(parts):
            if fmt == "ssml":
                content = _ssml(heading, body, lang, speak)
            else:
                content = _text(heading, body, lang)
            suffix = "ssml" if fmt == "ssml" else "txt"
            archive.writestr(f"{i:0{width}d}-{name}.{suffix}", content)
        if stored.lexicon:
            archive.writestr(f"{t['lexicon_file']}.txt", _lexicon_text(stored.lexicon))
    return out.getvalue()
