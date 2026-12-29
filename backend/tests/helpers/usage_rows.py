"""Usage rows written straight into `llm_usage`, for tests of the cost reports."""

from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.costs import tracker
from app.costs.tracker import CallInfo, UsageContext
from app.outline import store as outlines
from app.outline.models import OutlineEntryInput
from app.projects import store as projects
from app.projects.models import ProjectCreate

# claude-opus-5-5: USD 20 per million output tokens
MODEL = "claude-opus-5-5"


def call(
    slug: str | None,
    usd: float = 0.0,
    *,
    chapter: int | None = None,
    profile: str | None = "draft",
    action: str = "draft",
    model: str = MODEL,
    batch: bool = False,
    duration_ms: int | None = None,
    stop_reason: str | None = "end_turn",
    prompt_chars: int | None = None,
    input_tokens: int = 0,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> None:
    """One recorded call that cost `usd` (opus 5.5, not batch) plus its prompt tokens."""
    usage = {
        "input_tokens": input_tokens,
        "output_tokens": round(usd / 20 * 1_000_000),
        "cache_read_input_tokens": cache_read_tokens,
        "cache_creation_input_tokens": cache_write_tokens,
    }
    info = CallInfo(
        profile=profile,
        duration_ms=duration_ms,
        stop_reason=stop_reason,
        prompt_chars=prompt_chars,
    )
    ctx = UsageContext(project=slug, chapter=chapter, action=action)
    tracker.record(model, usage, batch=batch, ctx=ctx, info=info)


def measured(slug: str | None, chars_per_token: float, model: str = MODEL) -> None:
    """Enough writing calls for the calibration to count this many characters per token."""
    tokens = round(28_000 / chars_per_token)
    for _ in range(10):
        call(slug, model=model, prompt_chars=28_000, input_tokens=tokens)


def written_chapters(slug: str, count: int) -> None:
    for n in range(1, count + 1):
        chapters.create_chapter(slug, ChapterCreate(title=f"Chapter {n}"))
        chapters.add_version(slug, n, "Mara went up to the lighthouse.", "generated")


def outline(slug: str, count: int) -> None:
    entries = [OutlineEntryInput(title=f"Chapter {n}") for n in range(1, count + 1)]
    outlines.save_outline(slug, entries)


def translation_of(source: str) -> str:
    """An empty translation project of `source`."""
    book = projects.get_project(source)
    data = ProjectCreate(slug=f"{source}-en", title=book.title, language="en", genre=book.genre)
    projects.create_project(data)
    return projects.set_translation_of(data.slug, source).slug
