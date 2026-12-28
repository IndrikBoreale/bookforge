"""Volume summaries and the recap of earlier volumes for the generation context."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from app.chapters import store as chapters
from app.costs.context import usage_context
from app.errors import AppError, bad_request
from app.llm import client as llm
from app.llm import profiles
from app.projects import store as projects
from app.projects.models import Project
from app.series.db import connect
from app.series.prompts import S
from app.variants import guards as variants

log = logging.getLogger(__name__)

# Without a volume summary the recap falls back to the chapter summaries, capped per volume.
FALLBACK_WORDS = 800


@dataclass
class VolumeSummary:
    summary: str = ""
    generated: bool = False
    approved_chapters: int = 0


def _approved(project_slug: str) -> list:
    return [c for c in chapters.list_chapters(project_slug) if c.status == "approved"]


def get_summary(slug: str, project_slug: str) -> VolumeSummary:
    with connect(slug) as conn:
        row = conn.execute(
            "SELECT * FROM volume_summaries WHERE volume = ?", (project_slug,)
        ).fetchone()
    if row is None:
        return VolumeSummary()
    return VolumeSummary(row["summary"], bool(row["generated"]), row["approved_chapters"])


def set_summary(slug: str, project_slug: str, summary: str, generated: bool = False) -> None:
    from app.series.store import get_series

    variants.refuse_series_write(project_slug)
    if project_slug not in get_series(slug).volumes:
        from app.errors import not_found

        raise not_found("series.volume_not_found", slug=project_slug)
    with connect(slug) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO volume_summaries (volume, summary, generated,"
            " approved_chapters, updated_at) VALUES (?, ?, ?, ?, ?)",
            (
                project_slug,
                summary.strip(),
                int(generated),
                len(_approved(project_slug)),
                datetime.now(UTC).isoformat(),
            ),
        )


def _chapter_summaries(project_slug: str, lang: str) -> str:
    from app.generation.prompts import T

    return "\n\n".join(
        f"### {T[lang]['chapter'].format(number=c.number)}"
        + (f": {c.title}" if c.title else "")
        + f"\n\n{c.summary.strip()}"
        for c in _approved(project_slug)
        if c.summary.strip()
    )


def generate_summary(slug: str, project_slug: str) -> str:
    """Condense the approved chapters' summaries into a volume recap (Claude)."""
    from app.series.store import get_series

    variants.refuse_series_write(project_slug)
    series = get_series(slug)
    project = projects.get_project(project_slug)
    if project_slug not in series.volumes:
        from app.errors import not_found

        raise not_found("series.volume_not_found", slug=project_slug)
    s = S[project.language]
    source = _chapter_summaries(project_slug, project.language)
    if not source:
        raise bad_request("series.no_approved_chapters")
    number = series.volumes.index(project_slug) + 1
    # The URL names the series, or the project that is made from it: book the call to the volume
    with usage_context(project=project_slug, chapter=None, action="series_recap"):
        summary = llm.complete(
            system=s["summary_system"],
            prompt=f"## {s['chapters']}\n\n{source}\n\n"
            + s["summary_task"].format(number=number, title=project.title),
            **profiles.kwargs("series_recap"),
        )
    set_summary(slug, project_slug, summary, generated=True)
    return summary


def _cap(text: str, n_words: int) -> str:
    tokens = text.split()
    return text if len(tokens) <= n_words else " ".join(tokens[:n_words]) + " …"


def recap_text(project: Project) -> str:
    """Recap of all volumes before this one; empty for standalone books and volume 1."""
    if not project.series or not project.volume or project.volume < 2:
        return ""
    from app.series.store import get_series

    series = get_series(project.series)
    s = S[project.language]
    parts = [s["recap_intro"].format(number=project.volume, series=series.title)]
    for number, volume in enumerate(series.volumes[: project.volume - 1], start=1):
        try:
            title = projects.get_project(volume).title
        except AppError:
            log.warning("Recap of %s without volume %s: not on this computer", project.slug, volume)
            continue
        except Exception:  # The other volumes still help the chapter being written
            log.exception("Recap of %s without volume %s", project.slug, volume)
            continue
        text = get_summary(series.slug, volume).summary or _cap(
            _chapter_summaries(volume, project.language), FALLBACK_WORDS
        )
        parts.append(
            f"### {s['volume'].format(number=number, title=title)}\n\n{text or s['no_recap']}"
        )
    return "\n\n".join(parts)


def recap_section(project: Project) -> str:
    text = recap_text(project)
    return f"## {S[project.language]['recap']}\n\n{text}\n" if text else ""


def review_task(project: Project) -> str:
    return S[project.language]["review_task"] if recap_text(project) else ""
