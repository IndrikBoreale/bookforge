from fastapi import APIRouter

from app.autofix import service
from app.autofix.models import AcceptRequest, IssueFix, ProposeRequest
from app.chapters import issues
from app.projects import store as projects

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
