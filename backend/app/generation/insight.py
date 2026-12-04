"""M25: what Claude sees for a chapter draft, as named parts with size and cost."""

from typing import Literal

from pydantic import BaseModel

from app.chapters import store as chapters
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


class ContextReport(BaseModel):
    sections: list[ContextSection]
    tokens: int
    estimate: costs.Estimate


def _item(key: str, part: Part, text: str) -> ContextSection:
    preview = text if len(text) <= PREVIEW_CHARS else text[:PREVIEW_CHARS].rstrip() + " …"
    return ContextSection(
        key=key, part=part, chars=len(text), tokens=costs.tokens(text), preview=preview
    )


def report(slug: str, number: int) -> ContextReport:
    """The draft prompt split into its parts. The system part is cached between calls."""
    project = projects.get_project(slug)
    chapters.get_chapter(slug, number)
    if project.translation_of:
        raise bad_request("chapter.context_translation")
    system = context.system_sections(project)
    chapter = context.chapter_sections(project, number)
    _system, prompt, _kind = pipeline._draft_prompt(slug, number, "")
    base = context.join(chapter)
    task = prompt[len(base) :].strip()
    sections = [_item(k, "system", text) for k, text in system]
    sections += [_item(k, "chapter", text) for k, text in chapter]
    sections.append(_item("task", "task", task))
    return ContextReport(
        sections=sections,
        tokens=sum(s.tokens for s in sections),
        estimate=costs.estimate(slug, "draft", number),
    )
