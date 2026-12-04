"""M29: the scene plan of a chapter as structured scenes, stored as canonical Markdown.

Claude returns the scenes as JSON (point of view, place, time, characters, what happens);
`render` writes them into the chapter's `beats` text in one fixed form, which the scene
board in the frontend (`sceneFormat.ts`) reads and writes back. The author may still edit
the plain text; text in another form is shown as a simple list there. The draft prompt
reads `beats` as it is, so no other code needs the structure.

    1. **Title**
       POV: Mara | Place: harbour | Time: evening | Characters: Mara, Jonas
       What happens, and the emotional core of the scene.
"""

from pydantic import BaseModel, Field

from app.chapters import store as chapters
from app.chapters.models import Chapter, ChapterUpdate
from app.config import get_settings
from app.errors import AppError
from app.generation import context
from app.llm import client as llm
from app.llm.schema import strict_schema
from app.llm.tasks import valid_items
from app.projects.models import Project
from app.prompts import load_prompts

S = load_prompts("generation", "scenes")


class Scene(BaseModel):
    title: str = Field(min_length=1)
    pov: str
    place: str
    time: str
    characters: list[str]
    summary: str = Field(min_length=1)


class ScenePlan(BaseModel):
    scenes: list[Scene]


def _one_line(text: str) -> str:
    # The fields share one line separated by "|"; the title sits between "**"
    return " ".join(text.replace("|", "/").replace("**", "").split())


def render(scenes: list[Scene], language: str) -> str:
    labels = S[language]
    blocks = []
    for i, scene in enumerate(scenes, 1):
        fields = [
            (labels["pov"], scene.pov),
            (labels["place"], scene.place),
            (labels["time"], scene.time),
            (labels["characters"], ", ".join(_one_line(c) for c in scene.characters if c.strip())),
        ]
        meta = " | ".join(f"{key}: {_one_line(value)}" for key, value in fields if value.strip())
        lines = [f"{i}. **{_one_line(scene.title)}**"]
        if meta:
            lines.append(f"   {meta}")
        lines += [f"   {line.strip()}" for line in scene.summary.splitlines() if line.strip()]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def generate(project: Project, number: int) -> Chapter:
    """Asks Claude for the scenes of chapter `number` and stores them as its scene plan.
    The caller checks that the plan is editable and holds the chapter guard."""
    prompt = "\n\n".join(
        [
            context.chapter_context(project, number, include_examples=False),
            S[project.language]["task"].format(number=number),
        ]
    )
    raw = llm.complete_json(
        system=context.system_prompt(project),
        prompt=prompt,
        schema=strict_schema(ScenePlan),
        model=get_settings().bookforge_model_writer,
        effort="medium",
    )
    scenes = valid_items((raw or {}).get("scenes", []), Scene)
    if not scenes:
        raise AppError(502, "chapter.no_scenes", number=number)
    beats = render(scenes, project.language)
    return chapters.update_chapter(project.slug, number, ChapterUpdate(beats=beats))
