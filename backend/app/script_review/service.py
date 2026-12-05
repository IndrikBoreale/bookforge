"""Analyses the script with Claude, stores what was extracted and tracks contradictions.

Writing (scene plan, draft) is blocked until the current script was analysed and every
contradiction is resolved or dismissed. Resolutions are kept as decisions, survive a
re-analysis and are passed to the writer, where they take precedence over the script.
"""

import hashlib
import uuid
from datetime import UTC, datetime
from pathlib import Path

from app import jsonfile
from app.bible import store as bible
from app.bible.models import EntityCreate
from app.busy import Busy
from app.errors import AppError, bad_request, conflict, not_found
from app.generation.prompts import T
from app.llm import client as llm
from app.llm import profiles
from app.projects import store as projects
from app.script_review import chunks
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
from app.script_review.schema import ANALYSIS_SCHEMA

REVIEW_FILE = "script_review.json"

_busy = Busy()


def _path(slug: str) -> Path:
    return projects.project_dir(slug) / REVIEW_FILE


def _load(slug: str) -> StoredReview:
    return jsonfile.read_model(_path(slug), StoredReview, StoredReview(), lenient=False)


def _save(slug: str, stored: StoredReview) -> None:
    jsonfile.write_model(_path(slug), stored)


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


def _script(files: list[tuple[str, str]]) -> str:
    return "\n\n".join(f"### {name}\n\n{content.strip()}" for name, content in files)


def _context(slug: str, lang: str, decisions: list[Decision]) -> list[str]:
    """Story Bible and the author's decisions: stable across the parts of a long script."""
    from app.generation.context import bible_text

    t = T[lang]
    parts = [f"## {t['bible']}\n\n{bible_text(slug, lang)}"]
    if decisions:
        lines = "\n".join(f"- {d.topic}: {d.resolution}" for d in decisions)
        parts.append(f"## {t['script_decisions']}\n\n{lines}")
    return parts


def _prompt(slug: str, lang: str, files: list[tuple[str, str]], decisions: list[Decision]) -> str:
    t = T[lang]
    parts = [f"## {t['script']}\n\n{_script(files)}", *_context(slug, lang, decisions)]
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


def _call(lang: str, prompt: str, file_names: set[str], prefix: str | None = None):
    raw = llm.complete_json(
        system=T[lang]["script_review_system"],
        prompt=prompt,
        schema=ANALYSIS_SCHEMA,
        max_tokens=32000,
        prefix=prefix,
        **profiles.kwargs("script_review"),
    )
    if not isinstance(raw, dict):
        raise AppError(502, "llm.invalid_json")
    return _parse(raw, file_names)


def _run(
    slug: str, lang: str, files: list[tuple[str, str]], decisions: list[Decision]
) -> tuple[ScriptExtraction, list[Contradiction]]:
    """One call for a normal script; a long one is analysed part by part (see chunks.py).
    Every part gets the same system prompt and cached Bible prefix plus a digest of the
    parts before it, so contradictions across parts are still found."""
    file_names = {name for name, _ in files}
    parts = chunks.split(files)
    if len(parts) == 1:
        return _call(lang, _prompt(slug, lang, files, decisions), file_names)
    t = T[lang]
    prefix = "\n\n".join(_context(slug, lang, decisions))
    results: list[tuple[ScriptExtraction, list[Contradiction]]] = []
    for number, part in enumerate(parts, 1):
        heading = t["script_review_part"].format(number=number, total=len(parts))
        sections = [f"## {t['script']} ({heading})\n\n{_script(part)}"]
        if results:
            labels = t["script_review_digest"]
            summary = chunks.digest(results, labels, t["aliases"])
            sections.append(f"## {labels['title']}\n\n{summary}")
        sections += [t["script_review_task"], t["script_review_part_task"]]
        results.append(_call(lang, "\n\n".join(sections), file_names, prefix=prefix))
    return chunks.merge(results)


def analyze(slug: str) -> ScriptReview:
    project = projects.get_project(slug)
    projects.require_original(project, "translation.use_retranslate")
    files = script_files(slug)
    if not files:
        raise bad_request("script.empty")
    with _busy.guard(slug, "script.analysis_busy"):
        stored = _load(slug)
        extraction, contradictions = _run(slug, project.language, files, stored.decisions)
        stored = _load(slug)  # decisions may have changed meanwhile
        stored.analysis = ScriptAnalysis(
            fingerprint=fingerprint(files),
            files=[name for name, _ in files],
            analyzed_at=datetime.now(UTC),
            extraction=extraction,
            contradictions=contradictions,
        )
        _save(slug, stored)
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
