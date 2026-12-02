"""Translation project: create, glossary, batch translation, retranslating single chapters.

The glossary lives in `glossary.py`, the batch translation in `batch.py`; this module stays
the entry point and re-exports their names.
"""

from app.chapters import store as chapters
from app.config import get_settings
from app.errors import bad_request, conflict
from app.llm import client as llm
from app.projects import store as projects
from app.projects.models import Project, ProjectCreate, ProjectUpdate
from app.translation.batch import (
    BOOK_SCHEMA,
    CHAPTER_SCHEMA,
    _approved_source_chapters,
    _book_prompt,
    _chapter_prompt,
    _row_to_job,
    _save_book_info,
    _save_translation,
    latest_job,
    poll,
    start_batch,
)
from app.translation.glossary import (
    GLOSSARY_SCHEMA,
    GLOSSARY_SYSTEM,
    GLOSSARY_TASK,
    _row_to_entry,
    _sync_entity,
    confirm_all,
    generate_glossary,
    list_glossary,
    system_prompt,
    update_entry,
)
from app.translation.models import TranslationOverview
from app.translation.projects import TARGET_LANGUAGE, find_translation, require_translation

__all__ = [
    "BOOK_SCHEMA",
    "CHAPTER_SCHEMA",
    "GLOSSARY_SCHEMA",
    "GLOSSARY_SYSTEM",
    "GLOSSARY_TASK",
    "TARGET_LANGUAGE",
    "_approved_source_chapters",
    "_book_prompt",
    "_chapter_prompt",
    "_row_to_entry",
    "_row_to_job",
    "_save_book_info",
    "_save_translation",
    "_sync_entity",
    "confirm_all",
    "create_translation",
    "find_translation",
    "generate_glossary",
    "latest_job",
    "list_glossary",
    "overview",
    "poll",
    "require_translation",
    "retranslate",
    "source_text",
    "start_batch",
    "system_prompt",
    "update_entry",
]


# --- Project -----------------------------------------------------------------


def create_translation(source_slug: str) -> Project:
    source = projects.get_project(source_slug)
    if source.translation_of:
        raise bad_request("translation.is_translation")
    if source.language != "de":
        raise bad_request("translation.only_german")
    if source.genre is None:
        raise bad_request("project.genre_missing")
    if find_translation(source_slug):
        raise conflict("translation.exists", slug=find_translation(source_slug).slug)
    slug = f"{source_slug}-en"[:63]

    target = projects.create_project(
        ProjectCreate(
            slug=slug,
            title=source.title,
            language=TARGET_LANGUAGE,
            genre=source.genre,
            extra_genres=source.extra_genres,
            genre_settings=source.genre_settings,
            description=source.description,
            style=source.style,
            naming_rules=source.naming_rules,
        )
    )
    book = source.book.model_copy(
        update={"subtitle": "", "acknowledgements": "", "about_author": ""}
    )
    projects.update_project(target.slug, ProjectUpdate(book=book, dictionary=source.dictionary))
    return projects.set_translation_of(target.slug, source_slug)


# --- Translation ----------------------------------------------------------------


def retranslate(slug: str, number: int, feedback: str = "") -> None:
    _target, source = require_translation(slug)
    chapters.require_editable(slug, number)
    if number not in _approved_source_chapters(source.slug):
        raise bad_request("translation.source_not_approved", number=number)
    previous = chapters.current_content(slug, number) if feedback.strip() else ""
    data = llm.complete_json(
        system=system_prompt(slug),
        prompt=_chapter_prompt(source.slug, number, previous, feedback),
        schema=CHAPTER_SCHEMA,
        model=get_settings().bookforge_model_writer,
        effort="medium",
        max_tokens=32000,
    )
    _save_translation(slug, number, data)


def source_text(slug: str, number: int) -> dict:
    _target, source = require_translation(slug)
    chapter = chapters.get_chapter(source.slug, number)
    return {
        "number": number,
        "title": chapter.title,
        "content": chapters.current_content(source.slug, number),
    }


def overview(slug: str) -> TranslationOverview:
    _target, source = require_translation(slug)
    return TranslationOverview(
        source=source.slug,
        source_title=source.title,
        glossary=list_glossary(slug),
        job=latest_job(slug),
        source_chapters=_approved_source_chapters(source.slug),
    )
