"""Stores what a translation answered: the texts and titles of its chapters and the book details.
The jobs that ask for them are in batch.py."""

import logging
import sqlite3
from collections.abc import Callable
from contextlib import suppress

import yaml
from pydantic import BaseModel, ValidationError

from app.chapters import store as chapters
from app.chapters.models import ChapterUpdate
from app.errors import AppError
from app.llm.tasks import error_code
from app.projects import store as projects
from app.projects.db import connect
from app.projects.models import ProjectUpdate
from app.translation.models import TranslationJob

log = logging.getLogger(__name__)


class _Chapter(BaseModel):
    title: str
    text: str


class _Book(BaseModel):
    title: str
    subtitle: str
    acknowledgements: str
    about_author: str


def _version_since(slug: str, number: int, since: str, text: str | None = None) -> bool:
    """Whether the chapter has got a version since then; with `text`, this translation."""
    sql = "SELECT 1 FROM chapter_versions WHERE chapter = ? AND created_at >= ?"
    values: tuple = (number, since)
    if text is not None:
        sql, values = f"{sql} AND kind = 'translated' AND content = ?", (*values, text)
    with connect(slug) as conn:
        return conn.execute(sql, values).fetchone() is not None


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
