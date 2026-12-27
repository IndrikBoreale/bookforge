"""The structured calls that plan a chapter before its draft: clarifying questions, scene plan."""

from typing import Any

from pydantic import BaseModel

from app.config import get_settings
from app.generation import context
from app.llm.described import complete_described
from app.llm.typed import complete_model
from app.projects.models import Project


def ask[M: BaseModel](
    model: type[M], project: Project, number: int, *, profile: str, prompt: str, **kwargs: Any
) -> M:
    """Claude's answer as `model`, with the book and the context of chapter `number`.

    With BOOKFORGE_PLAN_SHARES_CACHE the call reads the draft's cached book block (described.py).
    The text stays in the same order, but only the book block has a cache marker: the answers and
    the scene plan become part of the chapter context, so no later call sends the same one."""
    system = context.system_blocks(project, number)
    chapter = context.chapter_context(project, number, include_examples=False)
    if not get_settings().bookforge_plan_shares_cache:
        return complete_model(
            model, profile=profile, system=system, prefix=chapter, prompt=prompt, **kwargs
        )
    book, *changing = system
    return complete_described(
        model,
        profile=profile,
        book=book,
        prompt="\n\n".join([chapter, *changing, prompt]),
        language=project.language,
        **kwargs,
    )
