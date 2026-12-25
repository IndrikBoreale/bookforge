"""Claude-facing part of the timeline: state proposals after approval, the state section
for the generation context, and the per-chapter contradiction check."""

from datetime import UTC, datetime

from pydantic import BaseModel, create_model

from app.bible import store as bible
from app.chapters import reading
from app.chapters import store as chapters
from app.costs import tracker
from app.errors import bad_request
from app.generation import approval, context
from app.generation.prompts import T as BASE_T
from app.hooks import on_chapter_approved
from app.llm.schema import strict_schema
from app.llm.tasks import run_safely
from app.llm.typed import complete_model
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
from app.variants import guards as variants

_State = create_model("StateProposal", name=(str, ...), **{f: (str, ...) for f in STATE_FIELDS})


class _Proposal(BaseModel):
    time_anchor: str
    duration: str
    events: list[str]
    states: list[_State]


PROPOSE_SCHEMA = strict_schema(_Proposal)
# Time anchor, events and the changed states of one chapter (not the 16000 API default)
PROPOSE_MAX_TOKENS = 8000


class _Check(BaseModel):
    conflicts: list[StateConflict]


CHECK_SCHEMA = strict_schema(_Check)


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
    for entity in bible.visible_entities(slug):
        for name in [entity.name, *entity.aliases]:
            index.setdefault(name.casefold(), entity.id)
    return index


def _proposal_prompt(slug: str, number: int) -> approval.Prompt | None:
    """Timeline share of a proposal: Bible and the state before the chapter, then the task."""
    project = projects.get_project(slug)
    if project.translation_of:
        return None
    lang = project.language
    t = T[lang]
    base = BASE_T[lang]
    previous = state_text(slug, lang, number - 1) or t["no_state"]
    heading = t["state_section"].format(number=number - 1) if number > 1 else t["state_start"]
    return approval.Prompt(
        t["propose_system"],
        [f"## {base['bible']}\n\n{context.bible_text(slug, lang)}", f"## {heading}\n\n{previous}"],
        t["propose_task"].format(number=number),
    )


approval.register(approval.ApprovalPart("timeline", _Proposal, _proposal_prompt))


def propose(slug: str, number: int, *, after_approval: bool = False) -> None:
    """Claude proposes time anchor, events and state changes for a chapter. `after_approval`:
    only while the chapter is approved with this text, from the answer of the approval's shared
    call (generation/approval.py) if one waits. The author can ask for a draft too."""
    project = projects.get_project(slug)
    projects.require_original(project, "translation.use_retranslate")
    variants.require_open(slug, number)
    text = reading.read(slug, number, approved=after_approval)
    if not text.content.strip():
        raise bad_request("chapter.no_draft", number=number)
    result = approval.take(slug, number, "timeline") if after_approval else None
    if not isinstance(result, _Proposal):
        part = _proposal_prompt(slug, number)
        assert part is not None
        heading = BASE_T[project.language]["chapter"].format(number=number)
        result = complete_model(
            _Proposal,
            profile="timeline_propose",
            system=part.system,
            prompt="\n\n".join([*part.context, f"## {heading}\n\n{text.content}", part.task]),
            max_tokens=PROPOSE_MAX_TOKENS,
            # Booked to the approval or the request, as before (not to the profile).
            action=tracker.current().action,
        )
    _store_proposal(slug, text, result)


def _store_proposal(slug: str, text: reading.ReadText, result: _Proposal) -> None:
    names = _name_index(slug)
    states: dict[int, StateFields] = {}
    for raw in result.states:
        entity_id = names.get(raw.name.strip().casefold())
        if entity_id is None or entity_id in states:
            continue
        states[entity_id] = StateFields(**{f: getattr(raw, f) for f in STATE_FIELDS})
    entry = None
    if result.time_anchor or result.events:
        entry = TimelineUpdate(
            time_anchor=result.time_anchor[:300],
            duration=result.duration[:300],
            events=result.events,
        )
    with reading.storing(slug, text) as conn:
        store.replace_proposals(conn, text.number, entry, states)


@on_chapter_approved
def propose_safely(slug: str, number: int) -> None:
    """For the background task after approval: never fails, only logs."""

    def task() -> None:
        if projects.get_project(slug).translation_of:
            return
        propose(slug, number, after_approval=True)

    run_safely(task, f"Timeline proposal failed for chapter {number}")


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
    result = complete_model(
        _Check, profile="timeline_check", system=t["check_system"], prompt=prompt
    )
    return StateCheckReport(
        chapter=number, as_of=number - 1, created_at=datetime.now(UTC), conflicts=result.conflicts
    )
