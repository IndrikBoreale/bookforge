"""Batch translation of all approved chapters and the book details.

Every job ends: with its results, or as `failed` once the API does not have them. A failed one
goes on instead of a new batch if the API has them after all (`_resumed`), so nothing is paid
twice. An answer that cannot be used fails only its part. A poll that was cut off (full disk,
locked file, crash) goes on with what is still `pending` and adds no text twice."""

import logging
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress

import yaml
from pydantic import BaseModel, ValidationError

from app import batch_jobs
from app.busy import Busy
from app.chapters import store as chapters
from app.chapters.models import ChapterUpdate
from app.clock import now_iso
from app.errors import AppError, bad_request, conflict
from app.jobs.registry import Entry, register_kind
from app.jobs.sources import batch_entry, polled
from app.llm import batch_calls, profiles
from app.llm import client as llm
from app.llm.schema import strict_schema
from app.llm.tasks import error_code
from app.llm.typed import batch_result
from app.projects import store as projects
from app.projects.db import connect
from app.projects.models import Project, ProjectUpdate
from app.translation.glossary import T, list_glossary, system_prompt
from app.translation.models import TranslationJob
from app.translation.projects import require_target, require_translation

log = logging.getLogger(__name__)

TABLE = "translation_jobs"


class _Chapter(BaseModel):
    title: str
    text: str


class _Book(BaseModel):
    title: str
    subtitle: str
    acknowledgements: str
    about_author: str


CHAPTER_SCHEMA = strict_schema(_Chapter)

BOOK_SCHEMA = strict_schema(_Book)


def _chapter_prompt(source_slug: str, number: int, previous: str = "", feedback: str = "") -> str:
    earlier = [c for c in chapters.list_chapters(source_slug) if c.number < number and c.summary]
    chapter = chapters.get_chapter(source_slug, number)
    parts = []
    if earlier:
        lines = [
            T["summary_line"].format(number=c.number, summary=c.summary.strip()) for c in earlier
        ]
        parts.append(T["story_so_far"] + "\n\n" + "\n\n".join(lines))
    parts.append(
        T["original"].format(
            number=number,
            title=chapter.title or T["no_title"],
            content=chapters.current_content(source_slug, number),
        )
    )
    if previous:
        parts.append(f"{T['current']}\n\n{previous}")
    if feedback.strip():
        parts.append(f"{T['feedback']}\n\n{feedback.strip()}")
    parts.append(T["chapter_task"] + (T["revise"] if feedback.strip() else ""))
    return "\n\n".join(parts)


def _book_prompt(source: Project) -> str:
    b = source.book
    parts = T["book_parts"].format(
        title=source.title,
        subtitle=b.subtitle,
        acknowledgements=b.acknowledgements,
        about_author=b.about_author,
    )
    return T["book_task"] + "\n\n" + parts


def _approved_source_chapters(source_slug: str) -> list[int]:
    return [c.number for c in chapters.list_chapters(source_slug) if c.status == "approved"]


def chapters_to_translate(slug: str, source_slug: str) -> list[int]:
    """What a batch translates. A chapter approved in the translation keeps its text, so its
    result would be paid and thrown away (#563)."""
    done = {c.number for c in chapters.list_chapters(slug) if c.status == "approved"}
    return [n for n in _approved_source_chapters(source_slug) if n not in done]


def require_chapters(slug: str, source_slug: str) -> list[int]:
    """`chapters_to_translate`, or the reason why there are none."""
    if numbers := chapters_to_translate(slug, source_slug):
        return numbers
    if _approved_source_chapters(source_slug):
        raise bad_request("translation.nothing_to_translate")
    raise bad_request("translation.no_source_chapters")


def _chapter_request(source_slug: str, system: str, number: int) -> dict:
    return llm.batch_request(
        f"ch-{number}",
        system=system,
        prompt=_chapter_prompt(source_slug, number),
        schema=CHAPTER_SCHEMA,
        **profiles.kwargs("translation_chapter"),
    )


def _book_request(source: Project, system: str) -> dict:
    return llm.batch_request(
        "book",
        system=system,
        prompt=_book_prompt(source),
        schema=BOOK_SCHEMA,
        max_tokens=8000,
        **profiles.kwargs("translation_book"),
    )


JOBS = batch_jobs.BatchJob(
    TABLE,
    TranslationJob,
    ("chapters", "results", "counts"),
    load=lambda data: data | {"errors": data["results"]},
)


def latest_job(slug: str) -> TranslationJob | None:
    return JOBS.latest(slug)


def running_job(slug: str) -> TranslationJob | None:
    job = latest_job(slug)
    return job if job and job.status == "in_progress" else None


# What is being sent to Claude right now, before a job or a text says so: the slug for a batch,
# (slug, chapter) for a chapter on its own. Each claims its own key first and then looks for the
# others, so of two requests at the same time at most one pays (#558).
_paying = Busy()


@contextmanager
def paying_for(slug: str, number: int) -> Iterator[None]:
    """While Claude translates this chapter on its own. Refused if a batch pays for it, too."""
    with _paying.guard((slug, number), "translation.job_running"):
        # In this order: a start stores its job before it lets go of its key
        if slug in _paying:
            raise conflict("translation.job_running")
        if (job := running_job(slug)) and str(number) in job.chapters:
            raise conflict("translation.job_running")
        yield


def start_batch(slug: str) -> TranslationJob:
    _target, source = require_translation(slug)
    with _paying.guard(slug, "translation.job_running"):
        if any((slug, n) in _paying for n in _approved_source_chapters(source.slug)):
            raise conflict("translation.job_running")
        return _start(slug, source)


def _start(slug: str, source: Project) -> TranslationJob:
    if running_job(slug):
        raise conflict("translation.job_running")
    if _resumed(slug):
        return latest_job(slug)
    if any(e.status == "proposed" for e in list_glossary(slug)):
        raise bad_request("translation.glossary_open")
    numbers = require_chapters(slug, source.slug)

    system = system_prompt(slug)
    requests = [_chapter_request(source.slug, system, n) for n in numbers]
    # Title and book details are always translated too
    requests.append(_book_request(source, system))
    batch_id = llm.batch_submit(requests)

    # The job first: an empty chapter without it looks as if nobody translated it
    JOBS.insert(slug, batch_id=batch_id, chapters={str(n): "pending" for n in numbers})
    for n in numbers:
        chapters.ensure_chapter(slug, n, chapters.get_chapter(source.slug, n).title)
    return latest_job(slug)


def _resumed(slug: str) -> bool:
    """Whether the last job failed, but the API has its batch now, e.g. with the former API key: it
    is running again then. If the API cannot be asked, its error is raised: nothing is paid
    before that is clear."""
    job = latest_job(slug)
    if job is None or job.status != "failed":
        return False
    since = (job.finished_at or job.created_at).isoformat()
    states = dict(job.chapters)
    for n in [n for n in states if states[n] == "failed" and n not in job.errors]:
        # What the author has got since stays on top
        states[n] = "done" if _version_since(slug, int(n), since) else "pending"
    if "pending" not in states.values():
        return False
    try:
        llm.batch_ask(job.batch_id)
    except AppError as exc:
        if batch_calls.is_lost(exc):
            return False
        raise
    fields = {"status": "in_progress", "finished_at": None, "resumed_at": now_iso()}
    JOBS.update(slug, job.id, chapters=states, **fields)
    return True


def _version_since(slug: str, number: int, since: str, text: str | None = None) -> bool:
    """Whether the chapter has got a version since then; with `text`, this translation."""
    sql = "SELECT 1 FROM chapter_versions WHERE chapter = ? AND created_at >= ?"
    values: tuple = (number, since)
    if text is not None:
        sql, values = f"{sql} AND kind = 'translated' AND content = ?", (*values, text)
    with connect(slug) as conn:
        return conn.execute(sql, values).fetchone() is not None


def poll(slug: str) -> TranslationJob | None:
    """Query the batch status and take over finished results; the original is not needed for it."""
    require_target(slug)
    return JOBS.poll(slug, _take_over)


def _take_over(slug: str, row: dict) -> None:
    job = TranslationJob.model_validate(JOBS.load(row))

    def as_now(custom_id: str) -> dict:
        _target, source = require_translation(slug)
        system = system_prompt(slug)
        if custom_id == "book":
            return _book_request(source, system)
        return _chapter_request(source.slug, system, int(custom_id.removeprefix("ch-")))

    info = _polled(job, as_now)
    states, errors = dict(job.chapters), dict(job.errors)
    if info is None:
        log.warning("The API has no results for batch %s of %s", job.batch_id, slug)
        states = {n: "failed" if state == "pending" else state for n, state in states.items()}
        JOBS.close(slug, job.id, "failed", chapters=states)
        return
    if info["status"] == "ended":
        results = info.get("results", {})
        for key in [n for n, state in states.items() if state == "pending"]:
            outcome = results.get(f"ch-{key}")
            error = _error_of(
                lambda key=key, outcome=outcome: _save_translation(
                    slug, int(key), batch_result(outcome, _Chapter), row["created_at"]
                )
            )
            states[key] = "failed" if error else "done"
            if error:
                errors[key] = error
            JOBS.update(slug, job.id, chapters=states, results=errors)
        if book := results.get("book"):
            error = _error_of(
                lambda: _save_book_info(slug, batch_result(book, _Book), keep=bool(job.resumed_at))
            )
            if error:
                errors["book"] = error
    counts = info.get("counts", {})
    JOBS.close(slug, job.id, info["status"], chapters=states, results=errors, counts=counts)
    if info["status"] == "ended":
        llm.batch_done(job.batch_id)


def _polled(job: TranslationJob, as_now: Callable[[str], dict]) -> dict | None:
    """The state of the batch, or None if the API does not have it."""
    try:
        return llm.batch_poll(job.batch_id, as_now)
    except AppError as exc:
        if batch_calls.is_lost(exc):
            return None
        raise


def _error_of(save: Callable[[], None]) -> str | None:
    """Stores one part of the results; the error code if it cannot be used. An error of the
    computer (disk, locked file, damaged database) is raised: the next poll tries again."""
    try:
        save()
    except AppError as exc:
        return _stored_code(error_code(exc))
    except Exception as exc:
        of_this_part = (sqlite3.IntegrityError, sqlite3.ProgrammingError, sqlite3.DataError)
        if isinstance(exc, (OSError, sqlite3.DatabaseError)) and not isinstance(exc, of_this_part):
            raise
        # Would fail at every poll, and the job would never end
        log.exception("A part of a batch translation cannot be stored")
        return "translation.not_stored"  # i18n-codes: translation.not_stored
    return None


def _stored_code(code: str) -> str:
    """The job keeps codes only, and the budget's own text needs its figures."""
    # i18n-codes: batch.budget_exceeded
    return "batch.budget_exceeded" if code == "costs.budget_exceeded" else code


def _save_translation(slug: str, number: int, data: _Chapter, since: str | None = None) -> None:
    """`since`: when the job of a batch began. If its text is there already, the last poll was
    stopped before the job knew."""
    text = data.text.strip()
    if not text:
        raise AppError(502, "llm.empty")
    chapter = chapters.get_chapter(slug, number)
    if chapter.status == "approved":
        return  # Don't overwrite approved translations
    if since and _version_since(slug, number, since, text):
        return
    title = data.title.strip()
    if title:
        with suppress(ValidationError):  # Too long: the chapter keeps its title
            chapters.update_chapter(slug, number, ChapterUpdate(title=title))
    # Last: if anything fails before, a second try does not add the text again
    chapters.add_version(slug, number, text, "translated")


def _save_book_info(slug: str, data: _Book, *, keep: bool = False) -> None:
    """`keep`: the job had failed meanwhile, so what the author has filled in since stays."""
    target = projects.get_project(slug)
    names = ("subtitle", "acknowledgements", "about_author")
    new = {k: getattr(data, k).strip() for k in names if not (keep and getattr(target.book, k))}
    title = data.title.strip()
    if keep:  # A translation starts with the title of its original
        try:
            original = projects.stored(target.translation_of or "")
        except (ValueError, OSError, yaml.YAMLError):  # Damaged: the project keeps its title
            original = None
        title = title if original and original.title == target.title else ""
    # An empty title is left out: the project keeps its own (#551)
    changes = {"title": title} if title else {}
    projects.update_project(slug, ProjectUpdate(book=target.book.model_copy(update=new), **changes))


def _listed(project: Project) -> list[Entry]:
    if not project.translation_of:
        return []
    job = polled("translation", project.slug, "translation", poll, latest_job)
    states = job.chapters if job else {}
    done = sum(1 for s in states.values() if s != "pending")
    return batch_entry(job, done, len(states))


register_kind("translation", _listed, link=lambda slug, e: f"/projects/{slug}/translation")
