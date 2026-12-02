"""Translation glossary: generate, edit and confirm names, sync them into the Story Bible."""

import json
import logging

from app.bible import store as bible
from app.bible.models import EntityCreate, EntityUpdate
from app.db import row_to_dict
from app.errors import AppError
from app.generation.prompts import ENTITY_LABELS
from app.genres import service as genres
from app.llm import client as llm
from app.projects import store as projects
from app.projects.db import connect
from app.series import glossary as series_glossary
from app.translation.models import GlossaryEntry, GlossaryUpdate
from app.translation.projects import require_translation

log = logging.getLogger(__name__)


def _row_to_entry(row) -> GlossaryEntry:
    data = row_to_dict(row, json_fields=("aliases", "source_aliases"), bool_fields=("keep",))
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
