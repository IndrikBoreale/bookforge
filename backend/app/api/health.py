from fastapi import APIRouter

from app import __version__
from app.checks import languagetool
from app.config import get_settings
from app.finetune import client as style_model

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "version": __version__,
        "api_key_configured": settings.api_key_configured,
        "data_dir": str(settings.bookforge_data),
        "default_book_language": settings.default_book_language,
        "languagetool": "ok" if languagetool.is_available() else "unavailable",
        "style_model": "ok" if style_model.health() else "unavailable",
    }
