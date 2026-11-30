import re
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.chapters import store as chapters
from app.finetune import client, dataset
from app.projects import store as projects

router = APIRouter(tags=["style-model"])

Lang = Literal["de", "en"]


@router.get("/api/style-model/{language}")
def status(language: Lang) -> dict:
    data = dataset.status(language).model_dump()
    data["model"] = client.health()
    return data


@router.post("/api/style-model/{language}/neutralize")
def neutralize(language: Lang) -> dict:
    return dataset.start_neutralize(language)


@router.get("/api/style-model/{language}/job")
def job(language: Lang) -> dict | None:
    return dataset.poll_neutralize(language)


@router.post("/api/style-model/{language}/export")
def export(language: Lang) -> dict:
    return dataset.export(language)


class RewriteRequest(BaseModel):
    text: str = Field(min_length=1)


def _paragraph_spans(text: str) -> list[tuple[int, str]]:
    """Absätze mit Startposition, ohne umgebenden Leerraum und ohne Szenenwechsel."""
    spans = []
    for m in re.finditer(r"(?:(?!\n\s*\n).)+", text, flags=re.S):
        raw = m.group(0)
        stripped = raw.strip()
        if stripped and stripped != "* * *":
            spans.append((m.start() + len(raw) - len(raw.lstrip()), stripped))
    return spans


@router.post("/api/projects/{slug}/chapters/{number}/style-score")
def score_chapter(slug: str, number: int) -> list[dict]:
    language = projects.get_project(slug).language
    spans = _paragraph_spans(chapters.current_content(slug, number))
    if not spans:
        return []
    scores = client.score([t for _, t in spans], language)
    return [
        {"index": i, "offset": offset, "length": len(text), "text": text, "score": round(s, 1)}
        for i, ((offset, text), s) in enumerate(zip(spans, scores, strict=True))
    ]


@router.post("/api/projects/{slug}/style-rewrite")
def rewrite(slug: str, data: RewriteRequest) -> dict:
    language = projects.get_project(slug).language
    return {"original": data.text, "text": client.rewrite(data.text, language)}
