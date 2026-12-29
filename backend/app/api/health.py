from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter

from app import __version__
from app.checks import languagetool
from app.config import get_settings
from app.finetune import client as style_model
from app.projects import store as projects
from app.projects.models import STYLE_FAMILIES

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health() -> dict:
    settings = get_settings()
    # One server per style family, probed in parallel: on Windows a refused localhost
    # connection takes about 2 s, so stopped servers would otherwise add up.
    with ThreadPoolExecutor(max_workers=len(STYLE_FAMILIES)) as pool:
        found = dict(zip(STYLE_FAMILIES, pool.map(style_model.health, STYLE_FAMILIES), strict=True))
    models = {g: "ok" if info else "unavailable" for g, info in found.items()}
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
        "unreadable_projects": projects.unreadable_projects(),
    }
