"""Passage rewrite (M16): Claude rewrites only a selected passage of a chapter.

Uses the same context as the chapter pipeline (system prompt, chapter context) plus the text
around the passage. Streaming stores nothing; only an accepted rewrite becomes a new version
of kind "passage", so learning can tell it apart from the author's own edits.
"""

import logging
import queue
import threading
import time
from collections.abc import Generator, Iterator

from app.chapters import store as chapters
from app.chapters.models import ChapterDetail, PassageAccept, PassageRequest
from app.errors import AppError, bad_request
from app.generation import context
from app.generation.pipeline import (
    ALIVE,
    _event,
    _no_translation,
    claim_chapter,
    release_chapter,
)
from app.genres import service as genres
from app.llm import client as llm
from app.llm import profiles
from app.llm.reading import CLOSE_WAIT
from app.projects import store as projects
from app.prompts import load_prompts
from app.text.analysis import words

log = logging.getLogger(__name__)

BEFORE_WORDS = 1500
AFTER_WORDS = 600
MAX_PASSAGE_WORDS = 1500
# Seconds the other variants wait at most for the first one to begin
START_WAIT = 10.0

T = load_prompts("generation", "passage")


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


def passage_parts(slug: str, number: int, data: PassageRequest) -> tuple[list[str], str, str]:
    """System blocks, chapter context (stable within a chapter, cacheable) and the
    passage-specific rest of the prompt."""
    project = projects.get_project(slug)
    t = T[project.language]
    passage = _validate(data)
    before = data.content[: data.start].strip()
    after = data.content[data.end :].strip()
    parts = [
        f"## {t['before']}\n\n{_tail(before, BEFORE_WORDS) if before else t['start']}",
        f"## {t['passage']}\n\n<passage>\n{passage.strip()}\n</passage>",
        f"## {t['after']}\n\n{_head(after, AFTER_WORDS) if after else t['end']}",
        f"## {t['instruction']}\n\n{data.instruction.strip() or t['no_instruction']}",
        genres.review_section(project),
        t["task"].format(number=number, words=len(words(passage))),
    ]
    return (
        context.system_blocks(project, number),
        context.chapter_context(project, number),
        "\n\n".join(p for p in parts if p),
    )


def _clean(text: str) -> str:
    text = text.strip()
    # Claude sometimes repeats the markers from the prompt
    for marker in ("<passage>", "</passage>"):
        text = text.replace(marker, "")
    return text.strip()


def rewrite_passage(
    slug: str,
    number: int,
    data: PassageRequest,
    *,
    profile: str = "autopilot_passage",
    model: str | None = None,
    effort: llm.Effort | None = None,
) -> str:
    """Non-streamed passage rewrite for automated flows (M19 autopilot). Stores nothing.
    The chapter context is sent as a cached prefix, so several passages of the same chapter
    in a row pay only the cache-read price for it."""
    system, chapter_context, rest = passage_parts(slug, number, data)
    text = _clean(
        llm.complete(
            system=system,
            prompt=rest,
            prefix=chapter_context,
            max_tokens=16000,
            profile=profile,
            model=model or profiles.model(profile),
            effort=effort or profiles.effort(profile),
        )
    )
    if not text:
        raise AppError(502, "llm.empty")
    return text


def _variant_prompt(slug: str, prompt: str, n: int, total: int) -> str:
    """M26: with several variants, each gets its own approach so they really differ."""
    if total == 1:
        return prompt
    t = T[projects.get_project(slug).language]
    approach = t["approaches"][n % len(t["approaches"])]
    variant = t["variant"].format(n=n + 1, total=total, approach=approach)
    return f"{prompt}\n\n{variant}"


def _merge(streams: list[Iterator[str]], begun: threading.Event) -> Iterator[tuple[int, str]]:
    """Reads several streams in parallel threads and yields (variant, piece) as they come.
    A stream sends its request when it is first read. The first one goes out alone and sets
    `begun` once Claude begins to answer; the others follow then, or after START_WAIT, so they
    read the context it wrote to the cache instead of each paying for it.
    An error of one variant ends them all; those that still wait are never sent.
    Closing the generator (client gone) stops the remaining streams after their next piece, an
    empty one while Claude is silent, and waits until they are closed and booked."""
    pieces: queue.Queue = queue.Queue()
    stop = threading.Event()
    done = object()

    def pump(index: int, stream: Iterator[str]) -> None:
        try:
            if index:
                begun.wait(START_WAIT)
            while not stop.is_set() and (piece := next(stream, done)) is not done:
                pieces.put((index, piece, None))
        except Exception as exc:
            pieces.put((index, None, exc))
        finally:
            close = getattr(stream, "close", None)
            if close is not None:
                close()
            pieces.put((index, done, None))

    pumps = [
        threading.Thread(target=pump, args=(index, stream), daemon=True)
        for index, stream in enumerate(streams)
    ]
    for thread in pumps:
        thread.start()
    remaining = len(streams)
    try:
        while remaining:
            index, piece, exc = pieces.get()
            if exc is not None:
                raise exc
            if piece is done:
                remaining -= 1
                continue
            yield index, piece
    finally:
        stop.set()
        begun.set()  # After `stop`, so a variant that still waits ends without a request
        deadline = time.monotonic() + CLOSE_WAIT  # For all of them together
        for thread in pumps:
            thread.join(max(0, deadline - time.monotonic()))


def stream_passage(slug: str, number: int, data: PassageRequest) -> Generator[str]:
    """Server-sent events: text chunks (with their `variant` index), at the end done (with
    the full replacement in `text` and all variants in `variants`) or error. Several
    variants are written in parallel (M26). The chapter context goes out as a cached prefix, as
    in the draft. Nothing is stored; the author accepts one or rejects them."""
    try:
        chapters.require_editable(slug, number)
        _no_translation(projects.get_project(slug))
        system, chapter_context, prompt = passage_parts(slug, number, data)
        claim_chapter(slug, number)
    except AppError as exc:
        yield _event({"type": "error", **exc.detail})
        return
    try:
        total = data.variants
        begun = threading.Event()
        # Started here, so each stream keeps this request's usage context (costs)
        streams = [
            llm.stream(
                system=system,
                prefix=chapter_context,
                prompt=_variant_prompt(slug, prompt, n, total),
                begun=None if n else begun.set,
                **profiles.kwargs("passage_variant"),
            )
            for n in range(total)
        ]
        parts: list[list[str]] = [[] for _ in range(total)]
        for index, piece in _merge(streams, begun):
            if not piece:
                yield ALIVE
                continue
            parts[index].append(piece)
            yield _event({"type": "text", "variant": index, "text": piece})
        texts = [_clean("".join(p)) for p in parts]
        if not any(texts):
            raise AppError(502, "llm.empty")
        variants = [text for text in texts if text]
        yield _event({"type": "done", "text": variants[0], "variants": variants})
    except AppError as exc:
        yield _event({"type": "error", **exc.detail})
    except Exception:
        log.exception("Passage rewrite failed")
        yield _event({"type": "error", "code": "unknown", "params": {}})
    finally:
        release_chapter(slug, number)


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
