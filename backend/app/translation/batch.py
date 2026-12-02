"""Batch translation of all approved chapters and the book details."""

import json
from datetime import UTC, datetime

from app.chapters import store as chapters
from app.chapters.models import ChapterUpdate
from app.db import row_to_dict
from app.errors import AppError, bad_request, conflict
from app.llm import client as llm
from app.projects import store as projects
from app.projects.db import connect
from app.projects.models import Project, ProjectUpdate
from app.translation.glossary import list_glossary, system_prompt
from app.translation.models import TranslationJob
from app.translation.projects import require_translation

CHAPTER_SCHEMA = {
    "type": "object",
    "properties": {"title": {"type": "string"}, "text": {"type": "string"}},
    "required": ["title", "text"],
    "additionalProperties": False,
}

BOOK_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "subtitle": {"type": "string"},
        "acknowledgements": {"type": "string"},
        "about_author": {"type": "string"},
    },
    "required": ["title", "subtitle", "acknowledgements", "about_author"],
    "additionalProperties": False,
}


def _chapter_prompt(source_slug: str, number: int, previous: str = "", feedback: str = "") -> str:
    earlier = [c for c in chapters.list_chapters(source_slug) if c.number < number and c.summary]
    chapter = chapters.get_chapter(source_slug, number)
    parts = []
    if earlier:
        parts.append(
            "## Story so far (German summaries, for context only)\n\n"
            + "\n\n".join(f"Chapter {c.number}: {c.summary.strip()}" for c in earlier)
        )
    parts.append(
        f"## Chapter {number} (German original)\n\n"
        f"Title: {chapter.title or '(none)'}\n\n{chapters.current_content(source_slug, number)}"
    )
    if previous:
        parts.append(f"## Current English translation\n\n{previous}")
    if feedback.strip():
        parts.append(f"## Author's feedback on the current translation\n\n{feedback.strip()}")
    parts.append(
        "Translate the chapter. Return the English chapter title (empty if the original has "
        "none) and the complete English text."
        + (" Revise the current translation according to the feedback." if feedback.strip() else "")
    )
    return "\n\n".join(parts)


def _book_prompt(source: Project) -> str:
    b = source.book
    return (
        "Translate these parts of the book into US English. For the title, choose an English "
        "title that would work for US readers (keep it if it is a name). Return empty strings "
        "for empty parts.\n\n"
        f"## Title\n\n{source.title}\n\n"
        f"## Subtitle\n\n{b.subtitle}\n\n## Acknowledgements\n\n{b.acknowledgements}\n\n"
        f"## About the author\n\n{b.about_author}"
    )


def _approved_source_chapters(source_slug: str) -> list[int]:
    return [c.number for c in chapters.list_chapters(source_slug) if c.status == "approved"]


def _row_to_job(row) -> TranslationJob:
    data = row_to_dict(row, json_fields=("chapters", "results", "counts"))
    data["errors"] = data["results"]
    return TranslationJob.model_validate(data)


def latest_job(slug: str) -> TranslationJob | None:
    with connect(slug) as conn:
        row = conn.execute("SELECT * FROM translation_jobs ORDER BY id DESC LIMIT 1").fetchone()
    return _row_to_job(row) if row else None


def start_batch(slug: str) -> TranslationJob:
    target, source = require_translation(slug)
    job = latest_job(slug)
    if job and job.status == "in_progress":
        raise conflict("translation.job_running")
    if any(e.status == "proposed" for e in list_glossary(slug)):
        raise bad_request("translation.glossary_open")
    numbers = _approved_source_chapters(source.slug)
    if not numbers:
        raise bad_request("translation.no_source_chapters")

    system = system_prompt(slug)
    requests = [
        llm.batch_request(
            f"ch-{n}", system=system, prompt=_chapter_prompt(source.slug, n), schema=CHAPTER_SCHEMA
        )
        for n in numbers
    ]
    # Title and book details are always translated too
    requests.append(
        llm.batch_request(
            "book",
            system=system,
            prompt=_book_prompt(source),
            schema=BOOK_SCHEMA,
            max_tokens=8000,
        )
    )
    batch_id = llm.batch_submit(requests)

    for n in numbers:
        chapters.ensure_chapter(slug, n, chapters.get_chapter(source.slug, n).title)
    states = {str(n): "pending" for n in numbers}
    with connect(slug) as conn:
        conn.execute(
            "INSERT INTO translation_jobs (batch_id, status, chapters, created_at)"
            " VALUES (?, 'in_progress', ?, ?)",
            (batch_id, json.dumps(states), datetime.now(UTC).isoformat()),
        )
    return latest_job(slug)


def poll(slug: str) -> TranslationJob | None:
    """Query the batch status and take over finished results."""
    require_translation(slug)
    job = latest_job(slug)
    if job is None or job.status == "ended":
        return job
    info = llm.batch_poll(job.batch_id)
    counts = info.get("counts", {})
    states = dict(job.chapters)
    errors: dict[str, str] = {}
    if info["status"] == "ended":
        results = info.get("results", {})
        for key in list(states):
            outcome = results.get(f"ch-{key}", {"ok": False, "error": "batch.missing"})
            try:
                if not outcome["ok"]:
                    raise AppError(502, outcome["error"])
                data = json.loads(outcome["text"])
                _save_translation(slug, int(key), data)
                states[key] = "done"
            except (AppError, ValueError, KeyError) as exc:
                states[key] = "failed"
                errors[key] = (
                    exc.detail["code"] if isinstance(exc, AppError) else "llm.invalid_json"
                )
        book = results.get("book")
        if book and book.get("ok"):
            try:
                _save_book_info(slug, json.loads(book["text"]))
            except (ValueError, KeyError):
                errors["book"] = "llm.invalid_json"
        elif book:
            errors["book"] = book.get("error", "unknown")
    with connect(slug) as conn:
        conn.execute(
            "UPDATE translation_jobs SET status=?, chapters=?, results=?, counts=?, finished_at=?"
            " WHERE id=?",
            (
                info["status"],
                json.dumps(states),
                json.dumps(errors),
                json.dumps(counts),
                datetime.now(UTC).isoformat() if info["status"] == "ended" else None,
                job.id,
            ),
        )
    return latest_job(slug)


def _save_translation(slug: str, number: int, data: dict) -> None:
    text = str(data["text"]).strip()
    if not text:
        raise AppError(502, "llm.empty")
    chapter = chapters.get_chapter(slug, number)
    if chapter.status == "approved":
        return  # Don't overwrite approved translations
    chapters.add_version(slug, number, text, "translated")
    title = str(data.get("title", "")).strip()
    if title:
        chapters.update_chapter(slug, number, ChapterUpdate(title=title))


def _save_book_info(slug: str, data: dict) -> None:
    target = projects.get_project(slug)
    book = target.book.model_copy(
        update={
            k: str(data.get(k, "")).strip()
            for k in ("subtitle", "acknowledgements", "about_author")
        }
    )
    title = str(data.get("title", "")).strip()
    projects.update_project(slug, ProjectUpdate(book=book, title=title or None))
