from fastapi import APIRouter

from app.autofix import service
from app.autofix.models import (
    AcceptRequest,
    FixJob,
    FixQueue,
    IssueFix,
    ProposeAllResult,
    ProposeRequest,
)
from app.autofix.sources import from_conflict
from app.chapters import issues
from app.chapters.models import LogicIssue
from app.projects import store as projects
from app.timeline.models import StateConflict

router = APIRouter(prefix="/api/projects/{slug}/autofix", tags=["autofix"])


@router.get("/issues/{issue_id}")
def get_fix(slug: str, issue_id: int) -> IssueFix | None:
    """The latest fix proposal of a logic issue, or null."""
    projects.get_project(slug)
    issues.get_issue(slug, issue_id)
    return service.get_for_issue(slug, issue_id)


@router.post("/issues/{issue_id}/propose")
def propose(slug: str, issue_id: int, data: ProposeRequest) -> IssueFix:
    return service.with_previews(service.propose(slug, issue_id, data.instruction))


@router.post("/fixes/{fix_id}/accept")
def accept(slug: str, fix_id: int, data: AcceptRequest) -> IssueFix:
    return service.with_previews(service.accept(slug, fix_id, data))


@router.post("/fixes/{fix_id}/reject")
def reject(slug: str, fix_id: int) -> IssueFix:
    return service.with_previews(service.reject(slug, fix_id))


@router.post("/fixes/{fix_id}/verify")
def verify(slug: str, fix_id: int) -> IssueFix:
    """Runs the Haiku verification of an accepted fix again (failed or skipped on accept)."""
    return service.with_previews(service.verify_again(slug, fix_id))


@router.get("/queue")
def get_queue(slug: str) -> FixQueue:
    """Open findings with their proposal status, for the page of the whole book."""
    projects.get_project(slug)
    return service.get_queue(slug)


@router.post("/propose-all")
def propose_all(slug: str) -> ProposeAllResult:
    """Propose every finding without a proposal: right away, or from 5 on as a batch."""
    return service.propose_all(slug)


@router.get("/job")
def job(slug: str) -> FixJob | None:
    """The latest "Propose all" batch; polls it while it runs."""
    projects.get_project(slug)
    return service.poll(slug)


@router.post("/state-conflicts/{number}")
def state_conflict(slug: str, number: int, data: StateConflict) -> LogicIssue:
    """A conflict of the state check (M12) as an open issue of the chapter, to propose a fix."""
    return from_conflict(slug, number, data)
