from fastapi import APIRouter, BackgroundTasks, Response, UploadFile

from app.bible import store as bible
from app.bible.models import Entity, EntityCreate, EntityType, EntityUpdate
from app.checks import runner
from app.checks.models import DictionaryAdd, IgnoreRequest
from app.jobs.queue import service as queue
from app.jobs.queue.models import QueuedTask
from app.prefill import service as prefill
from app.projects import store
from app.projects.models import Project, ProjectCreate, ProjectUpdate, ScriptFile
from app.sync import templates

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.get("")
def list_projects() -> list[Project]:
    """A book that cannot be read is left out; /api/health names it."""
    return store.readable_projects()


@router.post("", status_code=201)
def create_project(data: ProjectCreate) -> Project:
    if data.template_id:
        templates.get_template(data.template_id)  # check before creating
    project = store.create_project(data)
    if data.template_id:
        project = templates.apply(data.template_id, project)
    return project


@router.get("/{slug}")
def get_project(slug: str) -> Project:
    return store.get_project(slug)


@router.patch("/{slug}")
def update_project(slug: str, data: ProjectUpdate) -> Project:
    return store.update_project(slug, data)


# --- Script ---------------------------------------------------------------


@router.get("/{slug}/script")
def list_script(slug: str) -> list[ScriptFile]:
    return store.list_script_files(slug)


@router.post("/{slug}/script", status_code=201)
async def upload_script(
    slug: str, files: list[UploadFile], background: BackgroundTasks
) -> list[ScriptFile]:
    store.get_project(slug)
    saved = []
    for file in files:
        saved.append(store.save_script_file(slug, file.filename or "", await file.read()))
    background.add_task(prefill.collect_from_script, slug)
    return saved


@router.get("/{slug}/script/{name}")
def read_script(slug: str, name: str) -> dict:
    return {"name": name, "content": store.read_script_file(slug, name)}


@router.delete("/{slug}/script/{name}", status_code=204)
def delete_script(slug: str, name: str) -> Response:
    store.delete_script_file(slug, name)
    return Response(status_code=204)


# --- Story Bible ----------------------------------------------------------


@router.get("/{slug}/bible")
def list_entities(slug: str, type: EntityType | None = None) -> list[Entity]:
    return bible.list_entities(slug, type)


@router.post("/{slug}/bible", status_code=201)
def create_entity(slug: str, data: EntityCreate) -> Entity:
    return bible.create_entity(slug, data)


@router.post("/{slug}/bible/from-script")
def bible_from_script(slug: str) -> QueuedTask:
    """Proposes every character, place, organization, item and term from the script that
    is not in the Bible yet. Analyses the script first if needed. Runs in its turn (M35)."""
    return queue.add("bible_from_script", slug)


@router.patch("/{slug}/bible/{entity_id}")
def update_entity(slug: str, entity_id: int, data: EntityUpdate) -> Entity:
    return bible.update_entity(slug, entity_id, data)


@router.delete("/{slug}/bible/{entity_id}", status_code=204)
def delete_entity(slug: str, entity_id: int) -> Response:
    bible.delete_entity(slug, entity_id, remember_rejection=True)
    return Response(status_code=204)


# --- Checks: dictionary and ignored issues --------------------------------


@router.post("/{slug}/dictionary")
def add_word(slug: str, data: DictionaryAdd) -> list[str]:
    return runner.add_to_dictionary(slug, data.word)


@router.post("/{slug}/ignored-issues", status_code=204)
def ignore_issue(slug: str, data: IgnoreRequest) -> Response:
    store.get_project(slug)
    runner.ignore(slug, data.rule_id, data.text)
    return Response(status_code=204)
