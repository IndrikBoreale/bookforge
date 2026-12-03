from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.beta_readers import chapter, jobs, personas, report, store
from app.beta_readers import estimate as beta_estimate
from app.beta_readers.models import (
    AddIssuesRequest,
    AddIssuesResult,
    BetaChapter,
    BetaJob,
    BetaReport,
    Persona,
    PersonaCreate,
    PersonaUpdate,
    RunRequest,
    SuggestRequest,
)
from app.costs import estimate as estimates
from app.projects import store as projects

router = APIRouter(prefix="/api/projects/{slug}/beta-readers", tags=["beta-readers"])


@router.get("/personas")
def list_personas(slug: str) -> list[Persona]:
    projects.get_project(slug)
    return store.list_personas(slug)


@router.post("/personas", status_code=201)
def create_persona(slug: str, data: PersonaCreate) -> Persona:
    projects.get_project(slug)
    return store.create_persona(slug, data)


@router.post("/personas/suggest")
def suggest_personas(slug: str, data: SuggestRequest | None = None) -> list[Persona]:
    """Suggests reader personas with Claude; replaces or adds to the current ones."""
    return personas.suggest(slug, data or SuggestRequest())


@router.put("/personas/{persona_id}")
def update_persona(slug: str, persona_id: int, data: PersonaUpdate) -> Persona:
    projects.get_project(slug)
    return store.update_persona(slug, persona_id, data)


@router.delete("/personas/{persona_id}", status_code=204)
def delete_persona(slug: str, persona_id: int) -> Response:
    projects.get_project(slug)
    store.delete_persona(slug, persona_id)
    return Response(status_code=204)


@router.get("/estimate")
def estimate(slug: str, query: Annotated[RunRequest, Query()]) -> estimates.Estimate:
    """Cost of a reading run with this scope and model (M13 action `beta_readers`)."""
    figures = beta_estimate.estimate(slug, query)
    return estimates.make(slug, "beta_readers", *figures)


@router.post("/run", status_code=201)
def start_run(slug: str, data: RunRequest | None = None) -> BetaJob:
    """Starts a reading run (phase A, or B when every recap is cached)."""
    return jobs.start(slug, data or RunRequest())


@router.get("/run")
def run_status(slug: str) -> BetaJob | None:
    """Status of the latest run; advances it through the phases A, B and C."""
    return jobs.poll(slug)


@router.get("/report")
def get_report(slug: str) -> BetaReport:
    projects.get_project(slug)
    return report.load(slug)


@router.get("/chapters/{number}")
def chapter_findings(slug: str, number: int) -> BetaChapter:
    """Reactions and findings of one chapter, anchored in its current text."""
    projects.get_project(slug)
    return chapter.chapter_view(slug, number)


@router.post("/chapters/{number}/issues")
def add_issues(slug: str, number: int, data: AddIssuesRequest | None = None) -> AddIssuesResult:
    """Adds findings as open chapter issues (source `beta_reader`) for the M20 auto-fix."""
    projects.get_project(slug)
    return chapter.add_issues(slug, number, data or AddIssuesRequest())
