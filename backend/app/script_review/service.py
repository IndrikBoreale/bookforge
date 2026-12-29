"""Analyses the script with Claude, stores what was extracted and tracks contradictions.

Writing (scene plan, draft) is blocked until the current script was analysed and every
contradiction is resolved or dismissed. Resolutions are kept as decisions, survive a
re-analysis and are passed to the writer, where they take precedence over the script.
"""

import hashlib
from datetime import UTC, datetime

from app.bible import store as bible
from app.bible.models import EntityCreate
from app.busy import Busy
from app.errors import AppError, bad_request, conflict, not_found
from app.jobs.queue.models import QueuedTask
from app.jobs.queue.tasks import register_task
from app.jsonfile import JsonDoc
from app.projects import store as projects
from app.projects.models import Project
from app.script_review.analysis import run_analysis
from app.script_review.models import (
    AdoptResult,
    Contradiction,
    Decision,
    ScriptAnalysis,
    ScriptReview,
    StoredReview,
)

REVIEW_FILE = "script_review.json"

_busy = Busy()


_doc = JsonDoc(
    lambda slug: projects.project_dir(slug) / REVIEW_FILE, StoredReview, StoredReview, lenient=False
)
_load, _save = _doc.load, _doc.save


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
    for entity in bible.visible_entities(slug):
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


def require_script(slug: str) -> tuple[Project, list[tuple[str, str]]]:
    project = projects.get_project(slug)
    projects.require_original(project, "translation.use_retranslate")
    files = script_files(slug)
    if not files:
        raise bad_request("script.empty")
    return project, files


def analyze(slug: str) -> ScriptReview:
    project, files = require_script(slug)
    with _busy.guard(slug, "script.analysis_busy"):
        stored = _load(slug)
        extraction, contradictions = run_analysis(slug, project.language, files, stored.decisions)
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


# --- Queue (M35) ----------------------------------------------------------------


def _current(slug: str) -> bool:
    return _status(_load(slug), script_files(slug))[0] in ("ready", "needs_resolution")


def _analysis_task(item: QueuedTask) -> None:
    # Another task may have had these files read while this one waited: not paid for twice
    analysis = _load(item.project).analysis
    if analysis and analysis.analyzed_at >= item.created_at and _current(item.project):
        return
    analyze(item.project)


def _bible_task(item: QueuedTask) -> dict:
    result = import_to_bible(item.project)
    return {"created": len(result.created), "skipped": len(result.skipped)}


register_task(
    "script_analysis",
    _analysis_task,
    link=lambda slug: f"/projects/{slug}/script",
    check=require_script,
)
register_task(
    "bible_from_script",
    _bible_task,
    link=lambda slug: f"/projects/{slug}/bible",
    check=require_script,
    costs=lambda slug: not _current(slug),
)
