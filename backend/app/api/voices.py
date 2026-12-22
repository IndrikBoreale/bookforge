from fastapi import APIRouter

from app.bible.models import Voice
from app.voices import service
from app.voices.models import SuggestRequest, VoiceCheckResult

router = APIRouter(prefix="/api/projects/{slug}", tags=["voices"])


@router.post("/voices/suggest")
def suggest(slug: str, data: SuggestRequest) -> Voice:
    """A voice profile drafted by Claude; the author edits and saves it with the entry."""
    return service.suggest(slug, data.entity_id)


@router.post("/chapters/{number}/voices/check")
def check(slug: str, number: int) -> VoiceCheckResult:
    return service.check(slug, number)
