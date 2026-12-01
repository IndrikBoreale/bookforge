from fastapi import APIRouter

from app.autopilot import service
from app.autopilot import settings as autopilot_settings
from app.autopilot.models import AutopilotEstimate, AutopilotRun, AutopilotSettings, AutopilotState
from app.projects import store as projects

router = APIRouter(prefix="/api/projects/{slug}", tags=["autopilot"])


@router.get("/autopilot/settings")
def get_settings(slug: str) -> AutopilotSettings:
    projects.project_dir(slug)
    return autopilot_settings.get(slug)


@router.put("/autopilot/settings")
def save_settings(slug: str, data: AutopilotSettings) -> AutopilotSettings:
    projects.project_dir(slug)
    return autopilot_settings.save(slug, data)


@router.get("/chapters/{number}/autopilot")
def status(slug: str, number: int) -> AutopilotState:
    return AutopilotState(run=service.load_run(slug, number))


@router.get("/chapters/{number}/autopilot/estimate")
def estimate(slug: str, number: int) -> AutopilotEstimate:
    return service.estimate(slug, number)


@router.post("/chapters/{number}/autopilot")
def start(slug: str, number: int) -> AutopilotRun:
    return service.start(slug, number)


@router.post("/chapters/{number}/autopilot/cancel")
def cancel(slug: str, number: int) -> AutopilotState:
    return AutopilotState(run=service.cancel(slug, number))
