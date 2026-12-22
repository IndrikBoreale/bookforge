from fastapi import APIRouter, UploadFile

from app.editor_import import service
from app.editor_import.models import ApplyRequest, EditorImport

router = APIRouter(prefix="/api/projects/{slug}/editor-import", tags=["editor-import"])


@router.get("")
def get_import(slug: str) -> EditorImport | None:
    return service.get_import(slug)


@router.post("")
def import_file(slug: str, file: UploadFile) -> EditorImport:
    """Reads the Word file the editor returned; local, no Claude call."""
    data = file.file.read()
    return service.import_file(slug, file.filename or "lektorat.docx", data)


@router.post("/chapters/{number}")
def apply(slug: str, number: int, data: ApplyRequest) -> EditorImport:
    return service.apply(slug, number, data)
