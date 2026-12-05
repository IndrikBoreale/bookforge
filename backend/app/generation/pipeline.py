"""Chapter pipeline: scene plan, draft (streamed), revision, entities, approval."""

import json
import logging
from collections.abc import Collection, Iterator
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel

from app.activity import service as activity
from app.bible import store as bible
from app.bible.models import EntityCreate, EntityUpdate
from app.busy import Busy
from app.chapters import issues as chapter_issues
from app.chapters import store as chapters
from app.chapters.models import Chapter
from app.costs.tracker import usage_context, usage_since
from app.errors import AppError, bad_request, conflict
from app.export.book import SCENE_BREAK_RE
from app.generation import context, scenes
from app.generation.prompts import T
from app.genres import service as genres
from app.llm import client as llm
from app.llm import profiles
from app.llm.blocks import system_text
from app.llm.schema import strict_schema
from app.projects import store as projects
from app.projects.models import Project
from app.script_review import service as script_review
from app.text.analysis import words as text_words

log = logging.getLogger(__name__)

# One generation per chapter at a time (draft, passage rewrite, autopilot); key (slug, number)
BUSY = Busy()


def claim_chapter(slug: str, number: int) -> None:
    """Raises chapter.busy if a generation for the chapter runs; pair with release_chapter."""
    BUSY.acquire((slug, number), "chapter.busy", number=number)


def release_chapter(slug: str, number: int) -> None:
    BUSY.release((slug, number))


def chapter_guard(slug: str, number: int):
    return BUSY.guard((slug, number), "chapter.busy", number=number)


def _no_translation(project) -> None:
    projects.require_original(project, "translation.use_retranslate")


def generate_beats(slug: str, number: int) -> Chapter:
    # The scene plan is part of the chapter plan: fixed once the plan is approved
    chapters.require_plan_editable(slug, number)
    project = projects.get_project(slug)
    _no_translation(project)
    script_review.require_ready(slug)
    # M29: structured scenes, stored as canonical Markdown for the scene board
    with chapter_guard(slug, number):
        return scenes.generate(project, number)


def draft_parts(
    slug: str, number: int, feedback: str, exclude: Collection[str] = ()
) -> tuple[list[str], str, str, str]:
    """System blocks, chapter context, task and version kind of a draft or rewrite. The
    chapter context goes out as a cached prefix, so a rewrite reads it from the cache and
    only the task (previous draft and feedback) is new input."""
    project = projects.get_project(slug)
    t = T[project.language]
    base = context.chapter_context(project, number, exclude=exclude)
    previous = chapters.current_content(slug, number)
    if feedback.strip() and previous:
        task = "\n\n".join(
            [
                f"## {t['previous_draft']}\n\n{previous}",
                f"## {t['feedback']}\n\n{feedback.strip()}",
                genres.review_section(project),
                t["task_revise"].format(number=number),
            ]
        )
        kind = "regenerated"
    else:
        task = t["task_draft"].format(number=number, words=context.target_words(project, number))
        kind = "generated"
    return context.system_blocks(project), base, task, kind


def _draft_prompt(
    slug: str, number: int, feedback: str, exclude: Collection[str] = ()
) -> tuple[str, str, str]:
    """System prompt, whole user prompt and kind as single texts (estimates, inspector)."""
    system, base, task, kind = draft_parts(slug, number, feedback, exclude)
    return system_text(system), f"{base}\n\n{task}", kind


def _event(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _phase(name: str) -> str:
    """M25: step of a draft for the live view (context, writing, saving, extracting)."""
    return _event({"type": "phase", "phase": name})


class SceneCounter:
    """Counts scene breaks (a line `* * *`) in streamed text, across chunk borders.
    `feed` returns the new 0-based scene index when a break was completed, else None."""

    def __init__(self) -> None:
        self.index = 0
        self._line = ""

    def feed(self, piece: str) -> int | None:
        changed = False
        *done, self._line = (self._line + piece).split("\n")
        for line in done:
            if SCENE_BREAK_RE.match(line):
                self.index += 1
                changed = True
        return self.index if changed else None


def stream_draft(
    slug: str, number: int, feedback: str = "", exclude: Collection[str] = ()
) -> Iterator[str]:
    """Server-sent events: text chunks, at the end done (with chapter) or error.
    `exclude` leaves per-chapter context parts out (M25)."""
    yield from _stream_text(slug, number, feedback, exclude=exclude)


def stream_fix(slug: str, number: int, issue_id: int, choice: str = "") -> Iterator[str]:
    """Fixes a logic problem from the whole-book check: Claude rewrites the chapter with
    the problem's explanation as feedback. An accepted chapter is unlocked for this and
    has to pass both checks again. `choice` is the resolution the author picked (M26)."""
    yield from _stream_text(slug, number, choice, issue_id=issue_id)


def expand_target(project: Project, number: int) -> int:
    """Words a chapter should reach: its plan target, at least the chapter minimum."""
    return max(context.target_words(project, number), project.length.chapter_words_min or 0)


def _expand_feedback(project: Project, number: int) -> str:
    content = chapters.current_content(project.slug, number)
    if not content.strip():
        raise bad_request("chapter.no_draft", number=number)
    # Same count as the chapter's word_count, which the UI uses to show the Expand button
    words = len(text_words(content))
    target = expand_target(project, number)
    if words >= target:
        raise bad_request("chapter.not_short", number=number, words=words, target=target)
    return T[project.language]["task_expand"].format(words=words, target=target)


def stream_expand(slug: str, number: int) -> Iterator[str]:
    """Lengthens a chapter below its word target (or the chapter minimum): Claude deepens
    the existing scenes. Like a fix, an accepted chapter is unlocked for this and has to
    pass both checks again."""
    yield from _stream_text(slug, number, "", expand=True)


def _stream_text(
    slug: str,
    number: int,
    feedback: str,
    issue_id: int | None = None,
    expand: bool = False,
    exclude: Collection[str] = (),
) -> Iterator[str]:
    # A fix or an expansion may change an accepted chapter
    unlock = issue_id is not None or expand
    try:
        project = projects.get_project(slug)
        _no_translation(project)
        if expand:
            feedback = _expand_feedback(project, number)
            script_review.require_ready(slug)
        elif issue_id is None:
            chapters.require_editable(slug, number)
            script_review.require_ready(slug)
            chapters.require_writable(slug, number)
        else:
            issue = chapter_issues.require_open(slug, issue_id, number)
            if not chapters.current_content(slug, number).strip():
                raise bad_request("chapter.no_draft", number=number)
            # For a fix, `feedback` carries the author's chosen resolution (M26)
            feedback = chapter_issues.fix_feedback(issue, project.language, feedback)
            script_review.require_ready(slug)
        claim_chapter(slug, number)
    except AppError as exc:
        yield _event({"type": "error", **exc.detail})
        return
    started = datetime.now(UTC).isoformat()
    try:
        yield _phase("context")
        system, base, task, kind = draft_parts(slug, number, feedback, exclude)
        parts: list[str] = []
        action = "rewrite" if kind == "regenerated" else "draft"
        with usage_context(action=action):
            pieces = llm.stream(system=system, prefix=base, prompt=task, **profiles.kwargs("draft"))
        yield _phase("writing")
        scenes = SceneCounter()
        for piece in pieces:
            parts.append(piece)
            yield _event({"type": "text", "text": piece})
            scene = scenes.feed(piece)
            if scene is not None:
                yield _event({"type": "scene", "index": scene})
        text = "".join(parts).strip()
        if not text:
            raise AppError(502, "llm.empty")
        if unlock:
            # Only now, so a failed fix leaves an accepted chapter untouched
            chapters.unlock_for_fix(slug, number)
        yield _phase("saving")
        chapters.add_version(slug, number, text, kind, feedback.strip())
        activity.record(slug, "chapter_drafted", number, version_kind=kind)
        if issue_id is not None:
            chapter_issues.set_status(slug, issue_id, "fixed", fixed_chapter=number)
        yield _phase("extracting")
        yield _event({"type": "status", "code": "chapter.extracting"})
        warning = None
        try:
            with usage_context(action=action):
                extract_entities(slug, number)
        except AppError as exc:
            warning = exc.detail
        except Exception:
            log.exception("Entity extraction failed")
            warning = {"code": "chapter.extraction_failed", "params": {}}
        usage = usage_since(slug, number, started)
        yield _event({"type": "usage", **usage.model_dump()})
        detail = chapters.get_detail(slug, number)
        yield _event(
            {"type": "done", "chapter": detail.model_dump(mode="json"), "warning": warning}
        )
    except AppError as exc:
        yield _event({"type": "error", **exc.detail})
    except Exception:
        log.exception("Generation failed")
        yield _event({"type": "error", "code": "unknown", "params": {}})
    finally:
        release_chapter(slug, number)


class _Entity(BaseModel):
    type: Literal["character", "place", "organization", "item", "term"]
    name: str
    aliases: list[str]
    description: str


class _Entities(BaseModel):
    entities: list[_Entity]


ENTITY_SCHEMA = strict_schema(_Entities)


def extract_entities(slug: str, number: int) -> int:
    """Create new names from the chapter as Bible suggestions. Old, unconfirmed
    suggestions from this chapter are removed first because the text is new."""
    project = projects.get_project(slug)
    t = T[project.language]
    for entity in bible.list_entities(slug):
        if entity.status == "proposed" and entity.first_chapter == number:
            bible.delete_entity(slug, entity.id)

    prompt = "\n\n".join(
        [
            f"## {t['bible']}\n\n{context.bible_text(slug, project.language)}",
            f"## {t['chapter'].format(number=number)}\n\n{chapters.current_content(slug, number)}",
            genres.bible_section(project),
            t["extract_task"].format(number=number),
        ]
    )
    result = llm.complete_json(
        system=t["extract_system"],
        prompt=prompt,
        schema=ENTITY_SCHEMA,
        **profiles.kwargs("entity_extraction"),
    )
    rejected = bible.rejected_names(slug)
    created = 0
    for raw in result.get("entities", []):
        if str(raw.get("name", "")).casefold() in rejected:
            continue
        try:
            bible.create_entity(
                slug,
                EntityCreate(
                    type=raw["type"],
                    name=raw["name"],
                    aliases=raw.get("aliases", []),
                    description=raw.get("description", ""),
                    first_chapter=number,
                    status="proposed",
                ),
            )
            created += 1
        except (AppError, ValueError, KeyError):
            # Name conflict or invalid entry: the existing entry wins.
            continue
    return created


def chapter_summary(slug: str, number: int, lang: str) -> str:
    """The chapter's summary that later chapters (and volumes) get as memory."""
    t = T[lang]
    return llm.complete(
        system=t["summary_system"],
        prompt="\n\n".join(
            [
                f"## {t['chapter'].format(number=number)}\n\n"
                f"{chapters.current_content(slug, number)}",
                t["summary_task"].format(number=number),
            ]
        ),
        **profiles.kwargs("chapter_summary"),
    )


def approve(slug: str, number: int) -> Chapter:
    chapter = chapters.get_chapter(slug, number)
    if chapter.status == "approved":
        raise conflict("chapter.locked", number=number)
    if chapter.version_count == 0:
        raise bad_request("chapter.no_draft", number=number)
    project = projects.get_project(slug)
    # Order of the reviews: first the automatic check, then the author's own review
    if chapter.status != "auto_checked" and not project.translation_of:
        raise conflict("chapter.auto_check_missing", number=number)
    if project.translation_of:
        # Translations don't need a summary as memory
        return chapters.mark_approved(slug, number, "")
    with chapter_guard(slug, number):
        summary = chapter_summary(slug, number, project.language)
    for entity in bible.list_entities(slug):
        if entity.status == "proposed" and entity.first_chapter == number:
            bible.update_entity(slug, entity.id, EntityUpdate(status="confirmed"))
    approved = chapters.mark_approved(slug, number, summary)
    try:
        from app.series.bible import promote_chapter

        promote_chapter(slug, number)
    except Exception:
        log.exception("Promoting entities to the series Bible failed")
    return approved
