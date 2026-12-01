"""Story timeline built from the script, before (or alongside) the chapters.

Claude orders what the script says about time into a chronology of the story world and
reports whether the script has enough information for a reliable timeline. Events start
as proposals; the author edits, reorders, adds and confirms them. A regeneration replaces
only proposals, confirmed events keep their text and are placed by Claude.

Events with a chapter number also become proposed time anchors of existing chapters that
have no confirmed anchor yet, so the per-chapter timeline does not start empty.
"""

import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path

from app.chapters import store as chapters
from app.errors import AppError, bad_request, conflict
from app.generation import context
from app.generation.prompts import T as BASE_T
from app.llm import client as llm
from app.outline import store as outline
from app.projects import store as projects
from app.script_review import service as script_review
from app.timeline import store
from app.timeline.models import (
    ScriptEvent,
    ScriptEventInput,
    ScriptTimeline,
    StoredScriptTimeline,
    TimelineUpdate,
)
from app.timeline.prompts import T

TIMELINE_FILE = "script_timeline.json"

_busy: set[str] = set()
_busy_lock = threading.Lock()

SCHEMA = {
    "type": "object",
    "properties": {
        "sufficient": {"type": "boolean"},
        "note": {"type": "string"},
        "events": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "keep": {"type": "integer"},
                    "time_anchor": {"type": "string"},
                    "event": {"type": "string"},
                    "chapter": {"type": "integer"},
                },
                "required": ["keep", "time_anchor", "event", "chapter"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["sufficient", "note", "events"],
    "additionalProperties": False,
}


def _path(slug: str) -> Path:
    return projects.project_dir(slug) / TIMELINE_FILE


def _load(slug: str) -> StoredScriptTimeline:
    path = _path(slug)
    if not path.is_file():
        return StoredScriptTimeline()
    return StoredScriptTimeline.model_validate_json(path.read_text("utf-8"))


def _save(slug: str, stored: StoredScriptTimeline) -> None:
    path = _path(slug)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(stored.model_dump_json(indent=2), "utf-8")
    tmp.replace(path)


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def get_timeline(slug: str) -> ScriptTimeline:
    projects.get_project(slug)  # 404 for unknown projects
    stored = _load(slug)
    stale = False
    if stored.generated_at is not None:
        files = script_review.script_files(slug)
        stale = bool(files) and script_review.fingerprint(files) != stored.fingerprint
    return ScriptTimeline(**stored.model_dump(), stale=stale)


def save_events(slug: str, events: list[ScriptEventInput]) -> ScriptTimeline:
    """Replaces the event list with the author's edited version (order as given)."""
    projects.get_project(slug)
    stored = _load(slug)
    stored.events = [ScriptEvent(**{**e.model_dump(), "id": e.id or _new_id()}) for e in events]
    _save(slug, stored)
    return get_timeline(slug)


def confirm_all(slug: str) -> ScriptTimeline:
    stored = _load(slug)
    for event in stored.events:
        event.status = "confirmed"
    _save(slug, stored)
    return get_timeline(slug)


def _prompt(
    slug: str, lang: str, files: list[tuple[str, str]], confirmed: list[ScriptEvent]
) -> str:
    t = T[lang]
    base = BASE_T[lang]
    script = "\n\n".join(f"### {name}\n\n{content.strip()}" for name, content in files)
    parts = [
        f"## {base['script']}\n\n{script}",
        f"## {base['bible']}\n\n{context.bible_text(slug, lang)}",
    ]
    decisions = script_review.decisions_text(slug)
    if decisions:
        parts.append(f"## {base['script_decisions']}\n\n{decisions}")
    entries = outline.get_outline(slug).entries
    if entries:
        lines = []
        for e in entries:
            line = f"- {base['chapter'].format(number=e.number)}: {e.title}".rstrip(": ")
            if e.events.strip():
                line += f" – {' '.join(e.events.split())}"
            lines.append(line)
        parts.append(f"## {t['outline']}\n\n" + "\n".join(lines))
    if confirmed:
        lines = [f"- {i}: {e.time_anchor or '?'} – {e.event}" for i, e in enumerate(confirmed)]
        parts.append(f"## {t['confirmed_events']}\n\n" + "\n".join(lines))
    parts.append(t["script_task"])
    return "\n\n".join(parts)


def _merge(raw: dict, shown: list[ScriptEvent], confirmed: list[ScriptEvent]) -> list[ScriptEvent]:
    """Claude's chronology with confirmed events placed where Claude put them.

    `shown` are the confirmed events in the prompt (Claude refers to them by index),
    `confirmed` the current ones, which may have been edited meanwhile. Confirmed events
    Claude left out are kept at the end, so the author never loses one."""
    current = {e.id: e for e in confirmed}
    result: list[ScriptEvent] = []
    used: set[str] = set()
    for item in raw.get("events", []):
        if not isinstance(item, dict):
            continue
        keep = item.get("keep")
        if isinstance(keep, int) and 0 <= keep < len(shown):
            event_id = shown[keep].id
            if event_id in current and event_id not in used:
                used.add(event_id)
                result.append(current[event_id])
            continue
        text = " ".join(str(item.get("event", "")).split())
        if not text:
            continue
        chapter = item.get("chapter")
        result.append(
            ScriptEvent(
                id=_new_id(),
                time_anchor=" ".join(str(item.get("time_anchor", "")).split())[:300],
                event=text[:2000],
                chapter=chapter if isinstance(chapter, int) and chapter >= 1 else None,
                status="proposed",
            )
        )
    result.extend(e for e in confirmed if e.id not in used)
    return result


def _apply_to_chapters(slug: str, events: list[ScriptEvent]) -> list[int]:
    """Proposed time anchors for existing chapters without a confirmed one."""
    existing = {c.number for c in chapters.list_chapters(slug)}
    by_chapter: dict[int, list[ScriptEvent]] = {}
    for event in events:
        if event.chapter in existing:
            by_chapter.setdefault(event.chapter, []).append(event)
    applied = []
    for number, items in sorted(by_chapter.items()):
        anchor = next((e.time_anchor for e in items if e.time_anchor), "")
        entry = TimelineUpdate(time_anchor=anchor, events=[e.event for e in items])
        if store.propose_entry(slug, number, entry):
            applied.append(number)
    return applied


def generate(slug: str) -> ScriptTimeline:
    project = projects.get_project(slug)
    if project.translation_of:
        raise bad_request("translation.use_retranslate")
    files = script_review.script_files(slug)
    if not files:
        raise bad_request("script.empty")
    with _busy_lock:
        if slug in _busy:
            raise conflict("timeline.script_busy")
        _busy.add(slug)
    try:
        shown = [e for e in _load(slug).events if e.status == "confirmed"]
        lang = project.language
        raw = llm.complete_json(
            system=T[lang]["script_system"],
            prompt=_prompt(slug, lang, files, shown),
            schema=SCHEMA,
            max_tokens=16000,
            effort="medium",
        )
        if not isinstance(raw, dict):
            raise AppError(502, "llm.invalid_json")
        # Edits made while Claude was working win over the snapshot taken before.
        confirmed = [e for e in _load(slug).events if e.status == "confirmed"]
        events = _merge(raw, shown, confirmed)
        stored = StoredScriptTimeline(
            events=events,
            sufficient=bool(raw.get("sufficient")),
            note=str(raw.get("note", "")).strip(),
            fingerprint=script_review.fingerprint(files),
            generated_at=datetime.now(UTC),
            applied_chapters=_apply_to_chapters(slug, events),
        )
        _save(slug, stored)
    finally:
        with _busy_lock:
            _busy.discard(slug)
    return get_timeline(slug)
