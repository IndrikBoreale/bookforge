"""Passage rewrite (M16): Claude rewrites only a selected passage of a chapter.

Uses the same context as the chapter pipeline (system prompt, chapter context) plus the text
around the passage. Streaming stores nothing; only an accepted rewrite becomes a new version
of kind "passage", so learning can tell it apart from the author's own edits.
"""

import logging
from collections.abc import Iterator

from app.chapters import store as chapters
from app.chapters.models import ChapterDetail, PassageAccept, PassageRequest
from app.errors import AppError, bad_request
from app.generation import context
from app.generation.pipeline import _event, _Guard, _no_translation
from app.genres import service as genres
from app.llm import client as llm
from app.projects import store as projects
from app.text.analysis import words

log = logging.getLogger(__name__)

BEFORE_WORDS = 1500
AFTER_WORDS = 600
MAX_PASSAGE_WORDS = 1500

T = {
    "de": {
        "before": "Kapiteltext vor der Passage (wörtlich)",
        "passage": "Passage, die du neu schreibst",
        "after": "Kapiteltext nach der Passage (wörtlich)",
        "start": "(Die Passage steht am Anfang des Kapitels.)",
        "end": "(Die Passage steht am Ende des Kapitels.)",
        "instruction": "Anweisung des Autors für diese Passage",
        "no_instruction": (
            "(Keine besondere Anweisung. Verbessere die Passage im Sinne der Stilrichtlinie.)"
        ),
        "task": (
            "Schreibe nur die markierte Passage von Kapitel {number} neu, gemäß der Anweisung. "
            "Der Text davor und danach bleibt unverändert: Die neue Passage muss nahtlos an "
            "beide anschließen und darf nichts wiederholen, was davor oder danach steht. Behalte "
            "Inhalt und Fakten, die die Anweisung nicht ändern will. Umfang ungefähr wie das "
            "Original ({words} Wörter), sofern die Anweisung nichts anderes verlangt. Gib nur den "
            "neuen Text der Passage aus: keine Anführungszeichen um die Passage, keine "
            "Überschrift, keine Kommentare."
        ),
    },
    "en": {
        "before": "Chapter text before the passage (verbatim)",
        "passage": "Passage you rewrite",
        "after": "Chapter text after the passage (verbatim)",
        "start": "(The passage is at the start of the chapter.)",
        "end": "(The passage is at the end of the chapter.)",
        "instruction": "Author's instruction for this passage",
        "no_instruction": "(No specific instruction. Improve the passage following the style "
        "guide.)",
        "task": (
            "Rewrite only the marked passage of chapter {number}, following the instruction. "
            "The text before and after stays unchanged: the new passage must connect seamlessly "
            "to both and must not repeat anything that comes before or after. Keep content and "
            "facts the instruction does not ask to change. Length roughly like the original "
            "({words} words) unless the instruction says otherwise. Output only the new text of "
            "the passage: no quotation marks around it, no heading, no comments."
        ),
    },
}


def _head(text: str, n_words: int) -> str:
    tokens = text.split()
    if len(tokens) <= n_words:
        return text
    return " ".join(tokens[:n_words]) + " …"


def _tail(text: str, n_words: int) -> str:
    tokens = text.split()
    if len(tokens) <= n_words:
        return text
    return "… " + " ".join(tokens[-n_words:])


def _validate(data: PassageRequest) -> str:
    if not data.start < data.end <= len(data.content):
        raise bad_request("passage.invalid_range")
    passage = data.content[data.start : data.end]
    n = len(words(passage))
    if n == 0:
        raise bad_request("passage.empty")
    if n > MAX_PASSAGE_WORDS:
        raise bad_request("passage.too_long", max=MAX_PASSAGE_WORDS)
    return passage


def passage_prompt(slug: str, number: int, data: PassageRequest) -> tuple[str, str]:
    project = projects.get_project(slug)
    t = T[project.language]
    passage = _validate(data)
    before = data.content[: data.start].strip()
    after = data.content[data.end :].strip()
    parts = [
        context.chapter_context(project, number),
        f"## {t['before']}\n\n{_tail(before, BEFORE_WORDS) if before else t['start']}",
        f"## {t['passage']}\n\n<passage>\n{passage.strip()}\n</passage>",
        f"## {t['after']}\n\n{_head(after, AFTER_WORDS) if after else t['end']}",
        f"## {t['instruction']}\n\n{data.instruction.strip() or t['no_instruction']}",
        genres.review_section(project),
        t["task"].format(number=number, words=len(words(passage))),
    ]
    return context.system_prompt(project), "\n\n".join(p for p in parts if p)


def _clean(text: str) -> str:
    text = text.strip()
    # Claude sometimes repeats the markers from the prompt
    for marker in ("<passage>", "</passage>"):
        text = text.replace(marker, "")
    return text.strip()


def stream_passage(slug: str, number: int, data: PassageRequest) -> Iterator[str]:
    """Server-sent events: text chunks, at the end done (with the full replacement) or error.
    Nothing is stored; the author accepts or rejects the result."""
    try:
        chapters.require_editable(slug, number)
        _no_translation(projects.get_project(slug))
        system, prompt = passage_prompt(slug, number, data)
        guard = _Guard(slug, number)
        guard.__enter__()
    except AppError as exc:
        yield _event({"type": "error", **exc.detail})
        return
    try:
        parts: list[str] = []
        for piece in llm.stream(system=system, prompt=prompt, effort="high"):
            parts.append(piece)
            yield _event({"type": "text", "text": piece})
        text = _clean("".join(parts))
        if not text:
            raise AppError(502, "llm.empty")
        yield _event({"type": "done", "text": text})
    except AppError as exc:
        yield _event({"type": "error", **exc.detail})
    except Exception:
        log.exception("Passage rewrite failed")
        yield _event({"type": "error", "code": "unknown", "params": {}})
    finally:
        guard.__exit__()


def accept_passage(slug: str, number: int, data: PassageAccept) -> ChapterDetail:
    """Store the accepted rewrite. Unsaved edits of the author are stored first as their own
    "edited" version so they stay attributed to the author and not to Claude."""
    chapters.require_editable(slug, number)
    passage = _validate(data)
    if data.content.strip() != chapters.current_content(slug, number).strip():
        chapters.add_version(slug, number, data.content, "edited")
    # Keep the whitespace around the selection so paragraphs don't merge
    lead = passage[: len(passage) - len(passage.lstrip())]
    trail = passage[len(passage.rstrip()) :]
    replacement = _clean(data.replacement)
    if not replacement:
        raise bad_request("passage.empty")
    new = data.content[: data.start] + lead + replacement + trail
    new += data.content[data.end :]
    chapters.add_version(slug, number, new, "passage", data.instruction.strip())
    return chapters.get_detail(slug, number)
