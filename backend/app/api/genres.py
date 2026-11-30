from typing import Literal

from fastapi import APIRouter

from app.genres import service
from app.projects.models import Genre

router = APIRouter(prefix="/api/genres", tags=["genres"])


@router.get("")
def list_genres(language: Literal["de", "en"] = "de") -> list[dict]:
    return [{"id": g, "label": service.load(g, language).label} for g in service.GENRES]


@router.get("/{genre}")
def get_genre(genre: Genre, language: Literal["de", "en"] = "de") -> service.GenreInfo:
    return service.load(genre, language)
