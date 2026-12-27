"""M25: what Claude sees for a chapter draft, as named parts with size and cost."""

from collections.abc import Collection
from typing import Literal

from pydantic import BaseModel

from app.chapters import store as chapters
from app.costs import calibration
from app.costs import estimate as costs
from app.errors import bad_request
from app.generation import context, pipeline
from app.projects import store as projects

PREVIEW_CHARS = 600

Part = Literal["system", "chapter", "task"]


class ContextSection(BaseModel):
    key: str
    part: Part
    chars: int
    tokens: int
    preview: str
    excludable: bool = False
    excluded: bool = False


class ContextReport(BaseModel):
    sections: list[ContextSection]
    # Tokens actually sent: excluded parts are not counted
    tokens: int
    estimate: costs.Estimate


def _item(key: str, part: Part, text: str) -> ContextSection:
    preview = text if len(text) <= PREVIEW_CHARS else text[:PREVIEW_CHARS].rstrip() + " …"
    return ContextSection(
        key=key, part=part, chars=len(text), tokens=costs.tokens(text), preview=preview
    )


@calibration.once()
def report(slug: str, number: int, exclude: Collection[str] = ()) -> ContextReport:
    """The draft prompt split into its parts. The system part is cached between calls;
    excluded per-chapter parts are listed but not counted."""
    project = projects.get_project(slug)
    chapters.get_chapter(slug, number)
    if project.translation_of:
        raise bad_request("chapter.context_translation")
    system = context.system_sections(project, number)
    chapter = context.chapter_sections(project, number)
    _system, prompt, _kind = pipeline._draft_prompt(slug, number, "")
    base = context.join(chapter)
    task = prompt[len(base) :].strip()
    sections = [_item(k, "system", text) for k, text in system]
    for key, text in chapter:
        item = _item(key, "chapter", text)
        item.excludable = key in context.EXCLUDABLE
        item.excluded = item.excludable and key in exclude
        sections.append(item)
    sections.append(_item("task", "task", task))
    return ContextReport(
        sections=sections,
        tokens=sum(s.tokens for s in sections if not s.excluded),
        estimate=costs.estimate(slug, "draft", number, exclude=exclude),
    )
