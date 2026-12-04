from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.genres import service
from app.projects.models import Genre, StyleFamily

router = APIRouter(prefix="/api/genres", tags=["genres"])


class GenreEntry(BaseModel):
    id: Genre
    label: str
    description: str
    style_family: StyleFamily | None


@router.get("")
def list_genres(language: Literal["de", "en"] = "de") -> list[GenreEntry]:
    infos = [service.load(g, language) for g in service.GENRES]
    return [
        GenreEntry(id=i.genre, **i.model_dump(include={"label", "description", "style_family"}))
        for i in infos
    ]


@router.get("/recipes")
def list_recipes(language: Literal["de", "en"] = "de") -> list[service.GenreRecipe]:
    """Styles without a genre of their own, as combinations of genres and subgenres."""
    return list(service.recipes(language))


@router.get("/{genre}")
def get_genre(genre: Genre, language: Literal["de", "en"] = "de") -> service.GenreInfo:
    return service.load(genre, language)
