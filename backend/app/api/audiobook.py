from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.audiobook import service
from app.audiobook.models import Audiobook, Pronunciation, ScriptFormat, StoredAudiobook

router = APIRouter(prefix="/api/projects/{slug}/audiobook", tags=["audiobook"])


@router.get("")
def overview(slug: str) -> Audiobook:
    return service.overview(slug)


@router.put("")
def save(slug: str, data: StoredAudiobook) -> Audiobook:
    return service.save(slug, data)


@router.post("/suggest")
def suggest(slug: str) -> list[Pronunciation]:
    """New lexicon entries by Claude; only on the author's request, and not saved."""
    return service.suggest(slug)


@router.post("/export/{fmt}")
def export_script(slug: str, fmt: ScriptFormat) -> FileResponse:
    path = service.export_script(slug, fmt)
    return FileResponse(path, media_type="application/zip", filename=path.name)
