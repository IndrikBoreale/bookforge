import re
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.chapters import store as chapters
from app.config import get_settings
from app.errors import bad_request
from app.finetune import client, dataset
from app.genres import service as genres
from app.projects import store as projects
from app.projects.models import StyleFamily

router = APIRouter(tags=["style-model"])

Lang = Literal["de", "en"]
# The URL keeps the name "genre"; its values are the style model families.
Genre = StyleFamily


@router.get("/api/style-model/{language}/{genre}")
def status(language: Lang, genre: Genre) -> dict:
    data = dataset.status(language, genre).model_dump()
    data["model"] = client.health(genre)
    data["server_url"] = get_settings().style_model_url_for(genre)
    return data


@router.post("/api/style-model/{language}/{genre}/neutralize")
def neutralize(language: Lang, genre: Genre) -> dict | None:
    return dataset.start_neutralize(language, genre)


@router.get("/api/style-model/{language}/{genre}/job")
def job(language: Lang, genre: Genre) -> dict | None:
    return dataset.poll_neutralize(language, genre)


@router.post("/api/style-model/{language}/{genre}/export")
def export(language: Lang, genre: Genre) -> dict:
    return dataset.export(language, genre)


class RewriteRequest(BaseModel):
    text: str = Field(min_length=1)


def _paragraph_spans(text: str) -> list[tuple[int, str]]:
    """Paragraphs with start position, without surrounding whitespace and without scene breaks."""
    spans = []
    for m in re.finditer(r"(?:(?!\n\s*\n).)+", text, flags=re.S):
        raw = m.group(0)
        stripped = raw.strip()
        if stripped and stripped != "* * *":
            spans.append((m.start() + len(raw) - len(raw.lstrip()), stripped))
    return spans


def _project_model(slug: str) -> tuple[str, str]:
    project = projects.get_project(slug)
    if project.genre is None:
        raise bad_request("project.genre_missing")
    family = genres.style_family(project)
    if family is None:
        raise bad_request("style_model.no_family", genre=project.genre)
    return project.language, family


@router.post("/api/projects/{slug}/chapters/{number}/style-score")
def score_chapter(slug: str, number: int) -> list[dict]:
    language, genre = _project_model(slug)
    spans = _paragraph_spans(chapters.current_content(slug, number))
    if not spans:
        return []
    scores = client.score([t for _, t in spans], language, genre)
    return [
        {"index": i, "offset": offset, "length": len(text), "text": text, "score": round(s, 1)}
        for i, ((offset, text), s) in enumerate(zip(spans, scores, strict=True))
    ]


@router.post("/api/projects/{slug}/style-rewrite")
def rewrite(slug: str, data: RewriteRequest) -> dict:
    language, genre = _project_model(slug)
    return {"original": data.text, "text": client.rewrite(data.text, language, genre)}
