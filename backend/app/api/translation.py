from fastapi import APIRouter

from app.chapters import store as chapters
from app.chapters.models import ChapterDetail
from app.projects.models import Project
from app.translation import service
from app.translation.models import (
    GlossaryEntry,
    GlossaryUpdate,
    RetranslateRequest,
    TranslationJob,
    TranslationOverview,
)

router = APIRouter(prefix="/api/projects/{slug}", tags=["translation"])


@router.post("/translations", status_code=201)
def create_translation(slug: str) -> Project:
    """Englisches Übersetzungsprojekt zu einem deutschen Projekt anlegen."""
    return service.create_translation(slug)


@router.get("/translations")
def get_translation(slug: str) -> Project | None:
    return service.find_translation(slug)


@router.get("/translation")
def overview(slug: str) -> TranslationOverview:
    return service.overview(slug)


@router.post("/translation/glossary")
def generate_glossary(slug: str) -> list[GlossaryEntry]:
    return service.generate_glossary(slug)


@router.patch("/translation/glossary/{source_id}")
def update_glossary(slug: str, source_id: int, data: GlossaryUpdate) -> GlossaryEntry:
    return service.update_entry(slug, source_id, data)


@router.post("/translation/glossary/confirm")
def confirm_glossary(slug: str) -> list[GlossaryEntry]:
    return service.confirm_all(slug)


@router.post("/translation/start")
def start(slug: str) -> TranslationJob:
    return service.start_batch(slug)


@router.get("/translation/job")
def job(slug: str) -> TranslationJob | None:
    return service.poll(slug)


@router.get("/translation/chapters/{number}/source")
def source_text(slug: str, number: int) -> dict:
    return service.source_text(slug, number)


@router.post("/translation/chapters/{number}/retranslate")
def retranslate(slug: str, number: int, data: RetranslateRequest) -> ChapterDetail:
    service.retranslate(slug, number, data.feedback)
    return chapters.get_detail(slug, number)
