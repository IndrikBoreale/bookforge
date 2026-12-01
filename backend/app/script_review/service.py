"""Analyses the script with Claude, stores what was extracted and tracks contradictions.

Writing (scene plan, draft) is blocked until the current script was analysed and every
contradiction is resolved or dismissed. Resolutions are kept as decisions, survive a
re-analysis and are passed to the writer, where they take precedence over the script.
"""

import hashlib
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path

from app.bible import store as bible
from app.bible.models import EntityCreate
from app.errors import AppError, bad_request, conflict, not_found
from app.generation.prompts import T
from app.llm import client as llm
from app.projects import store as projects
from app.script_review.models import (
    AdoptResult,
    Contradiction,
    Decision,
    ExtractedEntity,
    ScriptAnalysis,
    ScriptExtraction,
    ScriptPassage,
    ScriptReview,
    StoredReview,
)

REVIEW_FILE = "script_review.json"

_busy: set[str] = set()
_busy_lock = threading.Lock()

_STRINGS = {"type": "array", "items": {"type": "string"}}

ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "entities": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {
                        "type": "string",
                        "enum": ["character", "place", "organization", "item", "term"],
                    },
                    "name": {"type": "string"},
                    "aliases": _STRINGS,
                    "description": {"type": "string"},
                    "attributes": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "key": {"type": "string"},
                                "value": {"type": "string"},
                            },
                            "required": ["key", "value"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["type", "name", "aliases", "description", "attributes"],
                "additionalProperties": False,
            },
        },
        "plot_points": _STRINGS,
        "timeline": _STRINGS,
        "world_rules": _STRINGS,
        "open_questions": _STRINGS,
        "contradictions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "topic": {"type": "string"},
                    "explanation": {"type": "string"},
                    "passages": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "file": {"type": "string"},
                                "quote": {"type": "string"},
                            },
                            "required": ["file", "quote"],
                            "additionalProperties": False,
                        },
                    },
                    "options": _STRINGS,
                },
                "required": ["topic", "explanation", "passages", "options"],
                "additionalProperties": False,
            },
        },
    },
    "required": [
        "summary",
        "entities",
        "plot_points",
        "timeline",
        "world_rules",
        "open_questions",
        "contradictions",
    ],
    "additionalProperties": False,
}


def _path(slug: str) -> Path:
    return projects.project_dir(slug) / REVIEW_FILE


def _load(slug: str) -> StoredReview:
    path = _path(slug)
    if not path.is_file():
        return StoredReview()
    return StoredReview.model_validate_json(path.read_text("utf-8"))


def _save(slug: str, stored: StoredReview) -> None:
    path = _path(slug)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(stored.model_dump_json(indent=2), "utf-8")
    tmp.replace(path)


def script_files(slug: str) -> list[tuple[str, str]]:
    return [
        (f.name, projects.read_script_file(slug, f.name)) for f in projects.list_script_files(slug)
    ]


def fingerprint(files: list[tuple[str, str]]) -> str:
    digest = hashlib.sha256()
    for name, content in files:
        digest.update(name.encode())
        digest.update(b"\0")
        digest.update(content.encode())
        digest.update(b"\0")
    return digest.hexdigest()


def _bible_keys(slug: str) -> set[str]:
    keys: set[str] = set()
    for entity in bible.list_entities(slug):
        keys.add(entity.name.casefold())
        keys.update(a.casefold() for a in entity.aliases)
    return keys


def _status(stored: StoredReview, files: list[tuple[str, str]]) -> tuple[str, int]:
    if not files:
        return "no_script", 0
    analysis = stored.analysis
    if analysis is None:
        return "not_analyzed", 0
    if analysis.fingerprint != fingerprint(files):
        return "stale", 0
    open_count = sum(1 for c in analysis.contradictions if c.status == "open")
    return ("needs_resolution" if open_count else "ready"), open_count


def get_review(slug: str) -> ScriptReview:
    stored = _load(slug)
    status, open_count = _status(stored, script_files(slug))
    analysis = stored.analysis
    if analysis is not None:
        known = _bible_keys(slug)
        for entity in analysis.extraction.entities:
            names = [entity.name, *entity.aliases]
            entity.in_bible = any(n.casefold() in known for n in names)
    return ScriptReview(
        status=status, open_count=open_count, analysis=analysis, decisions=stored.decisions
    )


def require_ready(slug: str) -> None:
    """Raises if the script must not be used for writing yet."""
    status, open_count = _status(_load(slug), script_files(slug))
    if status == "not_analyzed":
        raise conflict("script.not_analyzed")
    if status == "stale":
        raise conflict("script.changed")
    if status == "needs_resolution":
        raise conflict("script.unresolved_contradictions", count=open_count)


def decisions_text(slug: str) -> str:
    """Resolutions of the author for the system prompt. Empty if there are none."""
    return "\n".join(f"- **{d.topic}**: {d.resolution}" for d in _load(slug).decisions)


def _prompt(slug: str, lang: str, files: list[tuple[str, str]], decisions: list[Decision]) -> str:
    from app.generation.context import bible_text

    t = T[lang]
    script = "\n\n".join(f"### {name}\n\n{content.strip()}" for name, content in files)
    parts = [
        f"## {t['script']}\n\n{script}",
        f"## {t['bible']}\n\n{bible_text(slug, lang)}",
    ]
    if decisions:
        lines = "\n".join(f"- {d.topic}: {d.resolution}" for d in decisions)
        parts.append(f"## {t['script_decisions']}\n\n{lines}")
    parts.append(t["script_review_task"])
    return "\n\n".join(parts)


def _clean(items: list) -> list[str]:
    return [s.strip() for s in items if isinstance(s, str) and s.strip()]


def _attributes(items: list) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        key = " ".join(str(item.get("key", "")).split())[:60]
        value = " ".join(str(item.get("value", "")).split())
        if key and value and key.casefold() not in {k.casefold() for k in result}:
            result[key] = value
    return result


def _parse(raw: dict, file_names: set[str]) -> tuple[ScriptExtraction, list[Contradiction]]:
    entities = []
    seen: set[str] = set()
    for item in raw.get("entities", []):
        try:
            entity = ExtractedEntity(
                type=item["type"],
                name=" ".join(str(item["name"]).split()),
                aliases=_clean(item.get("aliases", [])),
                description=str(item.get("description", "")).strip(),
                attributes=_attributes(item.get("attributes", [])),
            )
        except (KeyError, ValueError):
            continue
        if entity.name and entity.name.casefold() not in seen:
            seen.add(entity.name.casefold())
            entities.append(entity)
    extraction = ScriptExtraction(
        summary=str(raw.get("summary", "")).strip(),
        entities=entities,
        plot_points=_clean(raw.get("plot_points", [])),
        timeline=_clean(raw.get("timeline", [])),
        world_rules=_clean(raw.get("world_rules", [])),
        open_questions=_clean(raw.get("open_questions", [])),
    )
    contradictions = []
    for item in raw.get("contradictions", []):
        topic = str(item.get("topic", "")).strip()
        if not topic:
            continue
        passages = [
            ScriptPassage(
                file=p.get("file", "") if p.get("file", "") in file_names else "",
                quote=str(p.get("quote", "")).strip(),
            )
            for p in item.get("passages", [])
            if str(p.get("quote", "")).strip()
        ]
        contradictions.append(
            Contradiction(
                id=uuid.uuid4().hex[:12],
                topic=topic,
                explanation=str(item.get("explanation", "")).strip(),
                passages=passages,
                options=_clean(item.get("options", [])),
            )
        )
    return extraction, contradictions


def analyze(slug: str) -> ScriptReview:
    project = projects.get_project(slug)
    if project.translation_of:
        raise bad_request("translation.use_retranslate")
    files = script_files(slug)
    if not files:
        raise bad_request("script.empty")
    with _busy_lock:
        if slug in _busy:
            raise conflict("script.analysis_busy")
        _busy.add(slug)
    try:
        stored = _load(slug)
        t = T[project.language]
        raw = llm.complete_json(
            system=t["script_review_system"],
            prompt=_prompt(slug, project.language, files, stored.decisions),
            schema=ANALYSIS_SCHEMA,
            max_tokens=32000,
            effort="medium",
        )
        if not isinstance(raw, dict):
            raise AppError(502, "llm.invalid_json")
        extraction, contradictions = _parse(raw, {name for name, _ in files})
        stored = _load(slug)  # decisions may have changed meanwhile
        stored.analysis = ScriptAnalysis(
            fingerprint=fingerprint(files),
            files=[name for name, _ in files],
            analyzed_at=datetime.now(UTC),
            extraction=extraction,
            contradictions=contradictions,
        )
        _save(slug, stored)
    finally:
        with _busy_lock:
            _busy.discard(slug)
    return get_review(slug)


def _find(stored: StoredReview, contradiction_id: str) -> Contradiction:
    if stored.analysis is not None:
        for item in stored.analysis.contradictions:
            if item.id == contradiction_id:
                return item
    raise not_found("script.contradiction_not_found")


def resolve(slug: str, contradiction_id: str, resolution: str) -> ScriptReview:
    stored = _load(slug)
    item = _find(stored, contradiction_id)
    now = datetime.now(UTC)
    item.status = "resolved"
    item.resolution = resolution.strip()
    item.resolved_at = now
    stored.decisions = [d for d in stored.decisions if d.id != item.id]
    stored.decisions.append(
        Decision(id=item.id, topic=item.topic, resolution=item.resolution, created_at=now)
    )
    _save(slug, stored)
    return get_review(slug)


def dismiss(slug: str, contradiction_id: str) -> ScriptReview:
    """The author considers the passage intentional, nothing is passed to the writer."""
    stored = _load(slug)
    item = _find(stored, contradiction_id)
    item.status = "dismissed"
    item.resolution = ""
    item.resolved_at = datetime.now(UTC)
    stored.decisions = [d for d in stored.decisions if d.id != item.id]
    _save(slug, stored)
    return get_review(slug)


def reopen(slug: str, contradiction_id: str) -> ScriptReview:
    stored = _load(slug)
    item = _find(stored, contradiction_id)
    item.status = "open"
    item.resolution = ""
    item.resolved_at = None
    stored.decisions = [d for d in stored.decisions if d.id != item.id]
    _save(slug, stored)
    return get_review(slug)


def delete_decision(slug: str, decision_id: str) -> ScriptReview:
    stored = _load(slug)
    if not any(d.id == decision_id for d in stored.decisions):
        raise not_found("script.decision_not_found")
    stored.decisions = [d for d in stored.decisions if d.id != decision_id]
    if stored.analysis is not None:
        for item in stored.analysis.contradictions:
            if item.id == decision_id and item.status == "resolved":
                item.status, item.resolution, item.resolved_at = "open", "", None
    _save(slug, stored)
    return get_review(slug)


def adopt_entities(slug: str, names: list[str]) -> AdoptResult:
    """Create selected extracted entities as confirmed Story Bible entries."""
    stored = _load(slug)
    if stored.analysis is None:
        raise conflict("script.not_analyzed")
    wanted = {n.casefold() for n in names}
    created: list[str] = []
    skipped: list[str] = []
    for entity in stored.analysis.extraction.entities:
        if entity.name.casefold() not in wanted:
            continue
        try:
            bible.create_entity(
                slug,
                EntityCreate(
                    type=entity.type,
                    name=entity.name,
                    aliases=entity.aliases,
                    description=entity.description,
                    attributes=entity.attributes,
                ),
            )
            created.append(entity.name)
        except (AppError, ValueError):
            # Name already taken in the Bible: the existing entry wins.
            skipped.append(entity.name)
    return AdoptResult(created=created, skipped=skipped)


def import_to_bible(slug: str) -> AdoptResult:
    """Story Bible from the script: every extracted character, place, organization, item
    and term that is not in the Bible yet becomes a proposal the author confirms or edits.

    Analyses the script first if there is no current analysis. Existing entries are never
    changed, and suggestions the author already rejected are not proposed again.
    """
    status, _ = _status(_load(slug), script_files(slug))
    if status == "no_script":
        raise bad_request("script.empty")
    if status in ("not_analyzed", "stale"):
        analyze(slug)
    stored = _load(slug)
    if stored.analysis is None:
        raise conflict("script.not_analyzed")
    rejected = bible.rejected_names(slug)
    known = _bible_keys(slug)
    created: list[str] = []
    skipped: list[str] = []
    for entity in stored.analysis.extraction.entities:
        names = [entity.name, *entity.aliases]
        # A shared name or alias means the Bible already knows this entity.
        if any(n.casefold() in known or n.casefold() in rejected for n in names):
            skipped.append(entity.name)
            continue
        try:
            bible.create_entity(
                slug,
                EntityCreate(
                    type=entity.type,
                    name=entity.name,
                    aliases=entity.aliases,
                    description=entity.description,
                    attributes=entity.attributes,
                    status="proposed",
                ),
            )
        except (AppError, ValueError):
            skipped.append(entity.name)
            continue
        created.append(entity.name)
        known.update(n.casefold() for n in names)
    return AdoptResult(created=created, skipped=skipped)
