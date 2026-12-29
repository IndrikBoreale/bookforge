"""Batch translation of all approved chapters and the book details.

Every job ends: with its results, or as `failed` once the API does not have them. A failed one
goes on instead of a new batch if the API has them after all (`_resumed`), so nothing is paid
twice. An answer that cannot be used fails only its part. A poll that was cut off (full disk,
locked file, crash) goes on with what is still `pending` and adds no text twice."""

from collections.abc import Iterator
from contextlib import contextmanager

from app import batch_jobs
from app.busy import Busy
from app.chapters import store as chapters
from app.clock import now_iso
from app.errors import bad_request, conflict
from app.hooks import on_chapter_deleted
from app.jobs.registry import Entry, register_kind
from app.jobs.sources import batch_entry, polled
from app.llm import client as llm
from app.llm import profiles
from app.llm.schema import strict_schema
from app.llm.typed import batch_result
from app.projects.db import connect
from app.projects.models import Project
from app.translation.glossary import T, list_glossary, system_prompt
from app.translation.models import TranslationJob
from app.translation.projects import require_target, require_translation
from app.translation.results import (
    _Book,
    _Chapter,
    _error_of,
    _original_titles,
    _save_book_info,
    _save_part,
    _version_since,
)

TABLE = "translation_jobs"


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
    return JOBS.resume(slug, job.id, job.batch_id, chapters=states, resumed_at=now_iso())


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
        approved = [c.number for c in chapters.list_chapters(slug) if c.status == "approved"]
        if number in approved:  # Meanwhile: the answer would be thrown away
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


def _listed(project: Project) -> list[Entry]:
    if not project.translation_of:
        return []
    job = polled("translation", project.slug, "translation", poll, latest_job)
    states = job.chapters if job else {}
    done = sum(1 for s in states.values() if s != "pending")
    return batch_entry(job, done, len(states))


register_kind("translation", _listed, link=lambda slug, e: f"/projects/{slug}/translation")
