"""Translation project: create, glossary, batch translation, retranslating single chapters.

The glossary lives in `glossary.py`, the batch translation in `batch.py`; this module stays
the entry point and re-exports their names.
"""

from app.chapters import store as chapters
from app.errors import bad_request, conflict
from app.genres import service as genres
from app.llm.typed import complete_model
from app.projects import store as projects
from app.projects.models import Project, ProjectCreate, ProjectUpdate
from app.translation.batch import (
    BOOK_SCHEMA,
    CHAPTER_SCHEMA,
    _approved_source_chapters,
    _book_prompt,
    _chapter_prompt,
    latest_job,
    open_chapters,
    poll,
    require_open_chapters,
    start_batch,
    translating_alone,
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
from app.translation.results import _Chapter, _save_book_info, _save_translation
from app.variants import guards as variants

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
    "_save_book_info",
    "_save_translation",
    "_sync_entity",
    "confirm_all",
    "create_translation",
    "find_translation",
    "generate_glossary",
    "latest_job",
    "list_glossary",
    "open_chapters",
    "overview",
    "poll",
    "require_open_chapters",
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
    projects.require_original(source, "translation.is_translation")
    variants.refuse_variant(source, "variants.no_translation")
    if source.language != "de":
        raise bad_request("translation.only_german")
    if source.genre is None:
        raise bad_request("project.genre_missing")
    if find_translation(source_slug):
        raise conflict("translation.exists", slug=find_translation(source_slug).slug)
    slug = f"{source_slug}-en"[:63]
    settings = source.genre_settings
    rules = genres.translate_rules(settings.custom, source.language, TARGET_LANGUAGE)

    target = projects.create_project(
        ProjectCreate(
            slug=slug,
            title=source.title,
            language=TARGET_LANGUAGE,
            genre=source.genre,
            extra_genres=source.extra_genres,
            genre_settings=settings.model_copy(update={"custom": rules}),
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
    require_translation(slug)
    with translating_alone(slug, number):
        _retranslate(slug, number, feedback)


def _retranslate(slug: str, number: int, feedback: str) -> None:
    _target, source = require_translation(slug)
    chapters.require_editable(slug, number)
    if number not in _approved_source_chapters(source.slug):
        raise bad_request("translation.source_not_approved", number=number)
    previous = chapters.current_content(slug, number) if feedback.strip() else ""
    data = complete_model(
        _Chapter,
        profile="translation_chapter",
        system=system_prompt(slug),
        prompt=_chapter_prompt(source.slug, number, previous, feedback),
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


def _same(rules: list[str], original: list[str]) -> list[str]:
    known = {rule.strip() for rule in original}
    return [rule for rule in rules if rule.strip() and rule.strip() in known]


def overview(slug: str) -> TranslationOverview:
    target, source = require_translation(slug)
    return TranslationOverview(
        source=source.slug,
        source_title=source.title,
        glossary=list_glossary(slug),
        job=latest_job(slug),
        source_chapters=_approved_source_chapters(source.slug),
        open_chapters=open_chapters(slug, source.slug),
        untranslated_rules=_same(target.genre_settings.custom, source.genre_settings.custom),
        untranslated_naming_rules=_same(target.naming_rules, source.naming_rules),
    )
