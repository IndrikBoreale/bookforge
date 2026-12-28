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
from app.hooks import on_chapter_deleted
from app.jobs.registry import Entry, register_kind
from app.jobs.sources import batch_entry, polled
from app.llm import client as llm
from app.llm import profiles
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


def _approved(slug: str) -> set[int]:
    return {c.number for c in chapters.list_chapters(slug) if c.status == "approved"}


def open_chapters(slug: str, source_slug: str) -> list[int]:
    """What a batch translates: approved in the original, not yet approved in the translation."""
    done = _approved(slug)
    return [n for n in _approved_source_chapters(source_slug) if n not in done]


def require_open_chapters(slug: str, source_slug: str) -> list[int]:
    numbers = open_chapters(slug, source_slug)
    if not numbers:
        nothing = not _approved_source_chapters(source_slug)
        # i18n-codes: translation.no_source_chapters translation.all_approved
        reason = "no_source_chapters" if nothing else "all_approved"
        raise bad_request(f"translation.{reason}")
    return numbers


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


# (project, chapter) that Claude translates on its own right now
_alone = Busy()


@contextmanager
def translating_alone(slug: str, number: int) -> Iterator[None]:
    """Around the translation of one chapter. Refused if a batch has the chapter or is being
    started, or if it is being translated already: it would be paid twice, and one text would be
    added on top of the other."""
    with _alone.guard((slug, number), "translation.job_running"):
        # After the claim, as a start looks at the claims after its own. The starts first: one that
        # is over by now has stored its job
        starting = slug in JOBS.starts
        job = running_job(slug)
        if starting or (job and str(number) in job.chapters):
            raise conflict("translation.job_running")
        yield


def start_batch(slug: str) -> TranslationJob:
    require_translation(slug)
    with JOBS.starting(slug, "translation.job_running"):
        return _start(slug)


def _start(slug: str) -> TranslationJob:
    _target, source = require_translation(slug)
    if any((slug, n) in _alone for n in open_chapters(slug, source.slug)):
        raise conflict("translation.job_running")
    if _resumed(slug):
        return latest_job(slug)
    if any(e.status == "proposed" for e in list_glossary(slug)):
        raise bad_request("translation.glossary_open")
    numbers = require_open_chapters(slug, source.slug)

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
    return JOBS.resume(slug, job.id, job.batch_id, chapters=states, resumed_at=now_iso())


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
    return JOBS.poll(slug, _take_over, _give_up)


@on_chapter_deleted
def _forget_chapter(slug: str, number: int) -> None:
    """The author does not want the chapter: its text does not bring it back."""
    key = f'$."{number}"'
    with connect(slug) as conn:
        conn.execute(
            f"UPDATE {TABLE} SET chapters = json_remove(chapters, ?),"
            " results = json_remove(results, ?) WHERE status IN ('in_progress', 'failed')",
            (key, key),
        )


def _waiting(slug: str, job_id: int) -> dict[str, str]:
    """The chapters of the job now: one deleted since the poll began is gone."""
    return JOBS.row(slug, job_id)["chapters"]


def _set_state(slug: str, job_id: int, key: str, state: str) -> None:
    with connect(slug) as conn:
        sql = f"UPDATE {TABLE} SET chapters = json_replace(chapters, ?, ?) WHERE id = ?"
        conn.execute(sql, (f'$."{key}"', state, job_id))


def _give_up(slug: str, row: dict, _code: str) -> None:
    states = {
        n: "failed" if state == "pending" else state
        for n, state in _waiting(slug, row["id"]).items()
    }
    JOBS.close(slug, row["id"], "failed", chapters=states)


def _take_over(slug: str, row: dict) -> None:
    job = TranslationJob.model_validate(JOBS.load(row))

    def as_now(custom_id: str) -> dict | None:
        _target, source = require_translation(slug)
        system = system_prompt(slug)
        if custom_id == "book":
            return _book_request(source, system)
        number = int(custom_id.removeprefix("ch-"))
        if number in _approved(slug):  # Meanwhile: the answer would be thrown away
            return None
        return _chapter_request(source.slug, system, number)

    info = llm.batch_poll(job.batch_id, as_now)
    errors = dict(job.errors)
    if info["status"] == "ended":
        results = info.get("results", {})
        titles = _original_titles(slug)
        for key in job.chapters:
            if _waiting(slug, job.id).get(key) != "pending":
                continue
            outcome = results.get(f"ch-{key}")
            error = _error_of(
                lambda key=key, outcome=outcome: _save_part(
                    slug, int(key), batch_result(outcome, _Chapter), job, titles
                )
            )
            if error:
                errors[key] = error
                JOBS.update(slug, job.id, results=errors)
            _set_state(slug, job.id, key, "failed" if error else "done")
        if book := results.get("book"):
            error = _error_of(
                lambda: _save_book_info(slug, batch_result(book, _Book), keep=bool(job.resumed_at))
            )
            if error:
                errors["book"] = error
    counts = info.get("counts", {})
    JOBS.close(slug, job.id, info["status"], results=errors, counts=counts)
    if info["status"] == "ended":
        llm.batch_done(job.batch_id)


def _original_titles(slug: str) -> dict[int, str] | None:
    """The chapter titles of the original; None if it cannot be read."""
    try:
        source = projects.get_project(slug).translation_of or ""
        return {c.number: c.title for c in chapters.list_chapters(source)}
    except (AppError, ValueError, OSError, yaml.YAMLError, sqlite3.DatabaseError):
        log.warning("The original of %s cannot be read", slug, exc_info=True)
        return None


def _save_part(
    slug: str, number: int, data: _Chapter, job: TranslationJob, titles: dict[int, str] | None
) -> None:
    """One chapter of the batch. `titles`: those of the original."""
    # Missing if BookForge was stopped between the job and its empty chapters
    chapter = chapters.ensure_chapter(slug, number, (titles or {}).get(number, ""))
    if job.resumed_at and chapter.title.strip():
        # The job had failed meanwhile: a title that is not the original's any more is the author's
        original = titles.get(number) if titles is not None else None
        if original is None or chapter.title.strip() != original.strip():
            data = data.model_copy(update={"title": ""})
    _save_translation(slug, number, data, job.created_at.isoformat())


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
