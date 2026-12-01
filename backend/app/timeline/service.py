"""Claude-facing part of the timeline: state proposals after approval, the state section
for the generation context, and the per-chapter contradiction check."""

import logging
from datetime import UTC, datetime

from app.bible import store as bible
from app.chapters import store as chapters
from app.errors import bad_request
from app.generation import context
from app.generation.prompts import T as BASE_T
from app.llm import client as llm
from app.projects import store as projects
from app.projects.models import Project
from app.timeline import store
from app.timeline.models import (
    STATE_FIELDS,
    StateCheckReport,
    StateConflict,
    StateFields,
    TimelineUpdate,
)
from app.timeline.prompts import FIELD_LABELS, T

log = logging.getLogger(__name__)

_STATE_PROPS = {f: {"type": "string"} for f in STATE_FIELDS}

PROPOSE_SCHEMA = {
    "type": "object",
    "properties": {
        "time_anchor": {"type": "string"},
        "duration": {"type": "string"},
        "events": {"type": "array", "items": {"type": "string"}},
        "states": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, **_STATE_PROPS},
                "required": ["name", *STATE_FIELDS],
                "additionalProperties": False,
            },
        },
    },
    "required": ["time_anchor", "duration", "events", "states"],
    "additionalProperties": False,
}

CHECK_SCHEMA = {
    "type": "object",
    "properties": {
        "conflicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "enum": [
                            "knowledge",
                            "location",
                            "travel",
                            "injury",
                            "possession",
                            "time",
                            "other",
                        ],
                    },
                    "severity": {"type": "string", "enum": ["high", "medium", "low"]},
                    "entity": {"type": "string"},
                    "quote": {"type": "string"},
                    "explanation": {"type": "string"},
                    "suggestion": {"type": "string"},
                },
                "required": [
                    "category",
                    "severity",
                    "entity",
                    "quote",
                    "explanation",
                    "suggestion",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["conflicts"],
    "additionalProperties": False,
}


def state_text(slug: str, lang: str, number: int) -> str:
    """Timeline and merged entity states as of the end of chapter `number`."""
    t = T[lang]
    labels = FIELD_LABELS[lang]
    lines: list[str] = []
    entries = [e for e in store.recent_entries(slug, number + 1) if e.time_anchor or e.events]
    if entries:
        lines.append(f"### {t['timeline']}")
        for e in entries:
            line = f"- {t['chapter'].format(number=e.chapter)}: {e.time_anchor or '?'}"
            if e.duration:
                line += f" ({t['duration']}: {e.duration})"
            if e.events:
                line += " – " + "; ".join(e.events)
            lines.append(line)
        lines.append("")
    state = store.state_as_of(slug, number)
    for s in state.states:
        lines.append(f"- **{s.name}**")
        for field in STATE_FIELDS:
            value = getattr(s, field)
            if value:
                since = t["since"].format(number=s.since[field])
                lines.append(f"  - {labels[field]} ({since}): {value}")
    return "\n".join(lines).strip()


def context_section(project: Project, number: int) -> str:
    """Section for the chapter context: state as of the previous chapter, plus the time
    anchor the author set for this chapter. Empty if nothing is recorded."""
    if project.translation_of:
        return ""
    t = T[project.language]
    body = state_text(project.slug, project.language, number - 1)
    own = store.get_entry(project.slug, number)
    if own and own.time_anchor:
        line = f"{t['this_chapter_time']}: {own.time_anchor}"
        if own.duration:
            line += f" ({t['duration']}: {own.duration})"
        body = f"{body}\n\n{line}".strip()
    if not body:
        return ""
    title = t["state_section"].format(number=number - 1) if number > 1 else t["state_start"]
    return f"## {title}\n\n{t['state_intro']}\n\n{body}\n"


def _name_index(slug: str) -> dict[str, int]:
    index: dict[str, int] = {}
    for entity in bible.list_entities(slug):
        for name in [entity.name, *entity.aliases]:
            index.setdefault(name.casefold(), entity.id)
    return index


def propose(slug: str, number: int) -> None:
    """Claude proposes time anchor, events and state changes for an approved chapter."""
    project = projects.get_project(slug)
    if project.translation_of:
        raise bad_request("translation.use_retranslate")
    content = chapters.current_content(slug, number)
    if not content.strip():
        raise bad_request("chapter.no_draft", number=number)
    lang = project.language
    t = T[lang]
    base = BASE_T[lang]
    previous = state_text(slug, lang, number - 1) or t["no_state"]
    heading = t["state_section"].format(number=number - 1) if number > 1 else t["state_start"]
    prompt = "\n\n".join(
        [
            f"## {base['bible']}\n\n{context.bible_text(slug, lang)}",
            f"## {heading}\n\n{previous}",
            f"## {base['chapter'].format(number=number)}\n\n{content}",
            t["propose_task"].format(number=number),
        ]
    )
    result = llm.complete_json(
        system=t["propose_system"], prompt=prompt, schema=PROPOSE_SCHEMA, effort="low"
    )
    names = _name_index(slug)
    states: dict[int, StateFields] = {}
    for raw in result.get("states", []):
        entity_id = names.get(str(raw.get("name", "")).strip().casefold())
        if entity_id is None or entity_id in states:
            continue
        states[entity_id] = StateFields(**{f: str(raw.get(f) or "") for f in STATE_FIELDS})
    entry = None
    if result.get("time_anchor") or result.get("events"):
        entry = TimelineUpdate(
            time_anchor=str(result.get("time_anchor") or "")[:300],
            duration=str(result.get("duration") or "")[:300],
            events=[str(e) for e in result.get("events") or []],
        )
    store.replace_proposals(slug, number, entry, states)


def propose_safely(slug: str, number: int) -> None:
    """For the background task after approval: never fails, only logs."""
    try:
        if projects.get_project(slug).translation_of:
            return
        propose(slug, number)
    except Exception:
        log.exception("Timeline proposal failed for chapter %s", number)


def check(slug: str, number: int) -> StateCheckReport:
    """Compares a chapter with the recorded state as of the previous chapter."""
    project = projects.get_project(slug)
    content = chapters.current_content(slug, number)
    if not content.strip():
        raise bad_request("chapter.no_draft", number=number)
    lang = project.language
    t = T[lang]
    base = BASE_T[lang]
    section = context_section(project, number)
    if not section:
        raise bad_request("timeline.no_state")
    prompt = "\n\n".join(
        [
            section,
            f"## {base['chapter'].format(number=number)}\n\n{content}",
            t["check_task"].format(number=number),
        ]
    )
    result = llm.complete_json(
        system=t["check_system"], prompt=prompt, schema=CHECK_SCHEMA, effort="medium"
    )
    conflicts = []
    for raw in result.get("conflicts", []):
        try:
            conflicts.append(StateConflict.model_validate(raw))
        except ValueError:
            continue
    return StateCheckReport(
        chapter=number, as_of=number - 1, created_at=datetime.now(UTC), conflicts=conflicts
    )
