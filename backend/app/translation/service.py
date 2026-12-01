"""Translation project: create, glossary, batch translation, retranslating single chapters."""

import json
import logging
from datetime import UTC, datetime

from app.bible import store as bible
from app.bible.models import EntityCreate, EntityUpdate
from app.chapters import store as chapters
from app.chapters.models import ChapterUpdate
from app.config import get_settings
from app.errors import AppError, bad_request, conflict
from app.generation.prompts import ENTITY_LABELS
from app.genres import service as genres
from app.llm import client as llm
from app.projects import store as projects
from app.projects.db import connect
from app.projects.models import Project, ProjectCreate, ProjectUpdate
from app.series import glossary as series_glossary
from app.translation.models import (
    GlossaryEntry,
    GlossaryUpdate,
    TranslationJob,
    TranslationOverview,
)

log = logging.getLogger(__name__)

TARGET_LANGUAGE = "en"


# --- Project -----------------------------------------------------------------


def require_translation(slug: str) -> tuple[Project, Project]:
    target = projects.get_project(slug)
    if not target.translation_of:
        raise bad_request("translation.not_translation")
    return target, projects.get_project(target.translation_of)


def find_translation(source_slug: str) -> Project | None:
    return next((p for p in projects.list_projects() if p.translation_of == source_slug), None)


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


# --- Glossary ----------------------------------------------------------------


def _row_to_entry(row) -> GlossaryEntry:
    data = dict(row)
    for key in ("aliases", "source_aliases"):
        data[key] = json.loads(data[key])
    data["keep"] = bool(data["keep"])
    return GlossaryEntry.model_validate(data)


def list_glossary(slug: str) -> list[GlossaryEntry]:
    with connect(slug) as conn:
        rows = conn.execute("SELECT * FROM glossary ORDER BY type, source_name").fetchall()
    return [_row_to_entry(r) for r in rows]


GLOSSARY_SCHEMA = {
    "type": "object",
    "properties": {
        "entries": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "source_id": {"type": "integer"},
                    "name": {"type": "string"},
                    "aliases": {"type": "array", "items": {"type": "string"}},
                    "description": {"type": "string"},
                    "keep": {"type": "boolean"},
                    "reason": {"type": "string"},
                },
                "required": ["source_id", "name", "aliases", "description", "keep", "reason"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["entries"],
    "additionalProperties": False,
}

GLOSSARY_SYSTEM = (
    "You are a literary translator preparing a German novel for US readers. You decide how "
    "each name of the story bible appears in the English edition."
)

GLOSSARY_TASK = (
    "For every entry above, give the English name, English aliases and a one or two sentence "
    "English description. Rules: personal names of characters stay unchanged (keep=true). "
    "Place names, organizations, items and terms that carry meaning for the reader (e.g. "
    "Schwarzwald -> Black Forest, Leuchtturmwache -> Lighthouse Watch) are translated "
    "(keep=false); invented or proper place names without obvious meaning stay unchanged. "
    "Use US English. Give a short reason in English. Return one entry per source_id."
)


def generate_glossary(slug: str) -> list[GlossaryEntry]:
    _target, source = require_translation(slug)
    # M18: series entries (negative IDs) whose English names were already confirmed in
    # another volume's translation are taken over without asking Claude again.
    entities = bible.list_entities(source.slug) + series_glossary.source_entities(source.slug)
    if not entities:
        return list_glossary(slug)
    shared = series_glossary.shared_entries(source.slug)
    labels = ENTITY_LABELS["en"]
    lines = [
        f"- source_id {e.id} | {labels[e.type]} | {e.name}"
        + (f" (aliases: {', '.join(e.aliases)})" if e.aliases else "")
        + (f": {e.description}" if e.description else "")
        for e in entities
        if e.id not in shared
    ]
    result = (
        llm.complete_json(
            system=GLOSSARY_SYSTEM,
            prompt="## Story bible (German)\n\n" + "\n".join(lines) + "\n\n" + GLOSSARY_TASK,
            schema=GLOSSARY_SCHEMA,
            effort="low",
        )
        if lines
        else {}
    )
    proposals = {int(e["source_id"]): e for e in result.get("entries", [])}
    confirmed = {e.source_id for e in list_glossary(slug) if e.status == "confirmed"}
    taken_over: list[int] = []
    with connect(slug) as conn:
        for entity in entities:
            if entity.id in confirmed:
                continue
            if entity.id in shared:
                s = shared[entity.id]
                conn.execute(
                    "INSERT OR REPLACE INTO glossary (source_id, type, source_name,"
                    " source_aliases, name, aliases, description, keep, reason, status) VALUES"
                    " (?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed')",
                    (
                        entity.id,
                        entity.type,
                        entity.name,
                        json.dumps(entity.aliases, ensure_ascii=False),
                        s["name"],
                        json.dumps(s["aliases"], ensure_ascii=False),
                        s["description"],
                        int(s["keep"]),
                        s["reason"],
                    ),
                )
                taken_over.append(entity.id)
                continue
            p = proposals.get(entity.id, {})
            keep = bool(p.get("keep", entity.type == "character"))
            conn.execute(
                "INSERT OR REPLACE INTO glossary (source_id, type, source_name, source_aliases,"
                " name, aliases, description, keep, reason, status) VALUES"
                " (?, ?, ?, ?, ?, ?, ?, ?, ?, 'proposed')",
                (
                    entity.id,
                    entity.type,
                    entity.name,
                    json.dumps(entity.aliases, ensure_ascii=False),
                    entity.name if keep else (p.get("name") or entity.name),
                    json.dumps(p.get("aliases", entity.aliases), ensure_ascii=False),
                    p.get("description", ""),
                    int(keep),
                    p.get("reason", ""),
                ),
            )
        # Remove entries that no longer exist in the original (except confirmed ones)
        ids = [e.id for e in entities]
        conn.execute(
            f"DELETE FROM glossary WHERE status = 'proposed' AND source_id NOT IN"
            f" ({','.join('?' * len(ids))})",
            ids,
        )
    for source_id in taken_over:
        _sync_entity(slug, source_id)
    return list_glossary(slug)


def update_entry(slug: str, source_id: int, data: GlossaryUpdate) -> GlossaryEntry:
    _target, _source = require_translation(slug)
    entries = {e.source_id: e for e in list_glossary(slug)}
    if source_id not in entries:
        raise AppError(404, "translation.glossary_not_found", id=source_id)
    entry = entries[source_id]
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if changes.get("keep"):
        changes["name"] = entry.source_name
    merged = entry.model_copy(update=changes)
    with connect(slug) as conn:
        conn.execute(
            "UPDATE glossary SET name=?, aliases=?, description=?, keep=?, status=?"
            " WHERE source_id=?",
            (
                " ".join(merged.name.split()),
                json.dumps(merged.aliases, ensure_ascii=False),
                merged.description,
                int(merged.keep),
                merged.status,
                source_id,
            ),
        )
    if merged.status == "confirmed":
        _sync_entity(slug, source_id)
    updated = {e.source_id: e for e in list_glossary(slug)}[source_id]
    series_glossary.share(_target.translation_of or "", updated)
    return updated


def confirm_all(slug: str) -> list[GlossaryEntry]:
    target, _source = require_translation(slug)
    with connect(slug) as conn:
        conn.execute("UPDATE glossary SET status = 'confirmed'")
    for entry in list_glossary(slug):
        _sync_entity(slug, entry.source_id)
        series_glossary.share(target.translation_of or "", entry)
    return list_glossary(slug)


def _sync_entity(slug: str, source_id: int) -> None:
    """Create a confirmed glossary entry as a Story Bible entry of the translation project."""
    entry = {e.source_id: e for e in list_glossary(slug)}[source_id]
    aliases = [a for a in entry.aliases if a.casefold() != entry.name.casefold()]
    try:
        if entry.target_entity_id:
            try:
                bible.update_entity(
                    slug,
                    entry.target_entity_id,
                    EntityUpdate(name=entry.name, aliases=aliases, description=entry.description),
                )
                return
            except AppError as exc:
                if exc.status_code != 404:
                    raise
        created = bible.create_entity(
            slug,
            EntityCreate(
                type=entry.type, name=entry.name, aliases=aliases, description=entry.description
            ),
        )
        with connect(slug) as conn:
            conn.execute(
                "UPDATE glossary SET target_entity_id = ? WHERE source_id = ?",
                (created.id, source_id),
            )
    except AppError as exc:
        if exc.status_code == 409:
            log.info("Glossary entry %s collides with an existing name", entry.name)
            return
        raise


# --- Translation ----------------------------------------------------------------


def system_prompt(slug: str) -> str:
    _target, source = require_translation(slug)
    glossary = list_glossary(slug)
    lines = [
        f"- {e.source_name} -> {e.name}"
        + (
            f" (aliases: {', '.join(e.source_aliases)} -> {', '.join(e.aliases)})"
            if e.source_aliases
            else ""
        )
        for e in glossary
    ]
    parts = [
        "You are an award-winning literary translator. You translate a German novel into "
        "natural, idiomatic US English for American readers. You keep the author's voice, "
        "rhythm, tone and level of detail. You never add, omit or summarise content.",
        "## Rules\n\n"
        "- Use US spelling and punctuation, with “double quotes” for dialogue.\n"
        "- Keep paragraph breaks. Keep scene breaks as a separate line * * *.\n"
        "- Keep Markdown emphasis (*italic*, **bold**).\n"
        "- Names follow the glossary exactly, including in possessives and compounds.\n"
        "- Translate idioms and cultural references so they read naturally in English.",
        "## Glossary (binding)\n\n" + ("\n".join(lines) or "(empty)"),
    ]
    if source.style_profile.guideline.strip():
        parts.append(
            "## Author's style guide (German, for orientation)\n\n"
            + source.style_profile.guideline.strip()
        )
    genre = genres.prompt_section(projects.get_project(slug))
    if genre:
        parts.append("## Genre conventions for the English text\n\n" + genre)
    return "\n\n".join(parts)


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
    data = dict(row)
    data["chapters"] = json.loads(data["chapters"])
    data["errors"] = json.loads(data["results"])
    data["counts"] = json.loads(data["counts"])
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
