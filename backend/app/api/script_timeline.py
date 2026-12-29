from fastapi import APIRouter

from app.jobs.queue import service as queue
from app.jobs.queue.models import QueuedTask
from app.timeline import script
from app.timeline.models import ScriptTimeline, ScriptTimelineSave

router = APIRouter(prefix="/api/projects/{slug}/script-timeline", tags=["timeline"])


@router.get("")
def get_timeline(slug: str) -> ScriptTimeline:
    return script.get_timeline(slug)


@router.put("")
def save_events(slug: str, data: ScriptTimelineSave) -> ScriptTimeline:
    return script.save_events(slug, data.events)


@router.post("/generate")
def generate(slug: str) -> QueuedTask:
    """Claude builds the story timeline from the script (replaces only proposals).
    Runs in its turn (M35)."""
    return queue.add("script_timeline", slug)


@router.post("/confirm")
def confirm_all(slug: str) -> ScriptTimeline:
    return script.confirm_all(slug)
