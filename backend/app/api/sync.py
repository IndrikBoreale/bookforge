from fastapi import APIRouter, Response

from app.sync import service, templates
from app.sync.service import SyncResult, SyncStatus
from app.sync.templates import StyleTemplate, TemplateSave

router = APIRouter(prefix="/api", tags=["sync"])


@router.get("/sync")
def sync_status() -> SyncStatus:
    return service.status()


@router.post("/sync/pull")
def sync_pull() -> SyncResult:
    return service.pull()


@router.post("/sync/push")
def sync_push() -> SyncResult:
    return service.push()


@router.get("/style-templates")
def list_templates() -> list[StyleTemplate]:
    return templates.list_templates()


@router.delete("/style-templates/{template_id}", status_code=204)
def delete_template(template_id: str) -> Response:
    templates.delete_template(template_id)
    return Response(status_code=204)


@router.post("/projects/{slug}/style-template", status_code=201)
def save_template(slug: str, data: TemplateSave) -> StyleTemplate:
    return templates.save_from_project(slug, data)
