import tempfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Form, UploadFile
from fastapi.responses import FileResponse

from app.backup import archive, auto
from app.backup.models import (
    ArchiveInfo,
    BackupInfo,
    BackupSettings,
    BackupSettingsOut,
    BackupStatus,
    RestoreRequest,
    RestoreResult,
)
from app.projects import store as projects

router = APIRouter(tags=["backup"])


@router.get("/api/backup/settings")
def get_backup_settings() -> BackupSettingsOut:
    return auto.settings_out()


@router.put("/api/backup/settings")
def save_backup_settings(data: BackupSettings) -> BackupSettingsOut:
    return auto.save_settings(data)


@router.post("/api/backup/inspect")
def inspect_archive(file: UploadFile) -> ArchiveInfo:
    return archive.inspect(file.file)


@router.post("/api/backup/import", status_code=201)
def import_archive(
    file: UploadFile,
    background: BackgroundTasks,
    slug: str | None = Form(default=None),
    replace: bool = Form(default=False),
    other_book: bool = Form(default=False),
) -> RestoreResult:
    result = archive.restore(file.file, slug=slug or None, replace=replace, other_book=other_book)
    background.add_task(archive.after_restore, result.project.slug)
    return result


@router.post("/api/projects/{slug}/backup/export")
def export_project(slug: str, background: BackgroundTasks) -> FileResponse:
    project = projects.get_project(slug)
    folder = Path(tempfile.mkdtemp(prefix="bookforge-export-"))
    name = f"{project.slug}{auto.SUFFIX}"
    archive.write_archive(project.slug, folder / name, "manual")

    def cleanup() -> None:
        import shutil

        shutil.rmtree(folder, ignore_errors=True)

    background.add_task(cleanup)
    return FileResponse(folder / name, media_type="application/zip", filename=name)


@router.get("/api/projects/{slug}/backup-status")
def backup_status(slug: str) -> BackupStatus:
    return auto.status(slug)


@router.get("/api/projects/{slug}/backups")
def list_backups(slug: str) -> list[BackupInfo]:
    return auto.list_backups(slug)


@router.post("/api/projects/{slug}/backups", status_code=201)
def create_backup(slug: str) -> BackupInfo:
    return auto.create_backup(slug, "manual")


@router.delete("/api/projects/{slug}/backups/{name}", status_code=204)
def delete_backup(slug: str, name: str) -> None:
    auto.delete_backup(slug, name)


@router.post("/api/projects/{slug}/backups/{name}/restore")
def restore_backup(
    slug: str, name: str, data: RestoreRequest, background: BackgroundTasks
) -> RestoreResult:
    projects.get_project(slug)
    path = auto.backup_path(slug, name)
    if data.mode == "replace":
        result = archive.restore(path, slug=slug, replace=True, other_book=data.other_book)
    else:
        result = archive.restore(path, slug=archive.free_slug(slug))
    background.add_task(archive.after_restore, result.project.slug)
    return result
