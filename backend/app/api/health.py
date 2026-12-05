from fastapi import APIRouter

from app import __version__
from app.checks import languagetool
from app.config import get_settings
from app.finetune import client as style_model
from app.projects.models import STYLE_FAMILIES

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health() -> dict:
    settings = get_settings()
    models = {g: "ok" if style_model.health(g) else "unavailable" for g in STYLE_FAMILIES}
    return {
        "status": "ok",
        "version": __version__,
        "api_key_configured": settings.api_key_configured,
        "fake_llm": settings.bookforge_fake_llm,
        "data_dir": str(settings.bookforge_data),
        "default_book_language": settings.default_book_language,
        "languagetool": "ok" if languagetool.is_available() else "unavailable",
        "style_model": "ok" if "ok" in models.values() else "unavailable",
        "style_models": models,
    }
