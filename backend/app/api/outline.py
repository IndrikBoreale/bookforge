from fastapi import APIRouter, Response

from app.generation import context
from app.outline import matrix, pinned, service, store
from app.outline.models import (
    ChapterTarget,
    DeriveResult,
    Outline,
    OutlineGenerate,
    OutlineSave,
    PlanDerive,
    PlanStatus,
    PlotThread,
    Setup,
    SetupInput,
    SetupUpdate,
    ThreadInput,
    ThreadUpdate,
    TrackResult,
)

router = APIRouter(prefix="/api/projects/{slug}", tags=["outline"])


@router.get("/outline")
def get_outline(slug: str) -> Outline:
    return pinned.with_fixed(slug, store.get_outline(slug))


@router.put("/outline")
def save_outline(slug: str, data: OutlineSave) -> Outline:
    saved = store.save_outline(slug, data.entries, data.target_chapters, remap=True)
    return pinned.with_fixed(slug, saved)


@router.get("/story-matrix")
def story_matrix(slug: str) -> matrix.StoryMatrix:
    """M29: chapters against characters, plot threads and setups (no Claude call)."""
    return matrix.build(slug)


@router.get("/outline/target/{number}")
def chapter_target(slug: str, number: int) -> ChapterTarget:
    project = store.projects.get_project(slug)
    return ChapterTarget(words=context.target_words(project, number))


@router.post("/outline/generate")
def generate_outline(slug: str, data: OutlineGenerate) -> Outline:
    outline = service.generate_outline(slug, data.target_chapters, data.instructions)
    return pinned.with_fixed(slug, outline)


@router.post("/outline/derive")
def derive_plan(slug: str, data: PlanDerive) -> DeriveResult:
    return service.derive_plan(slug, data.instructions)


@router.get("/outline/status")
def plan_status(slug: str) -> PlanStatus:
    return service.plan_status(slug)


@router.post("/outline/track/{number}")
def track_chapter(slug: str, number: int) -> TrackResult:
    return service.track_chapter(slug, number)


@router.get("/threads")
def list_threads(slug: str) -> list[PlotThread]:
    return store.list_threads(slug)


@router.post("/threads", status_code=201)
def create_thread(slug: str, data: ThreadInput) -> PlotThread:
    return store.create_thread(slug, data)


@router.patch("/threads/{thread_id}")
def update_thread(slug: str, thread_id: int, data: ThreadUpdate) -> PlotThread:
    return store.update_thread(slug, thread_id, data)


@router.delete("/threads/{thread_id}", status_code=204)
def delete_thread(slug: str, thread_id: int) -> Response:
    store.delete_thread(slug, thread_id)
    return Response(status_code=204)


@router.get("/setups")
def list_setups(slug: str) -> list[Setup]:
    return store.list_setups(slug)


@router.post("/setups", status_code=201)
def create_setup(slug: str, data: SetupInput) -> Setup:
    return store.create_setup(slug, data)


@router.patch("/setups/{setup_id}")
def update_setup(slug: str, setup_id: int, data: SetupUpdate) -> Setup:
    return store.update_setup(slug, setup_id, data)


@router.delete("/setups/{setup_id}", status_code=204)
def delete_setup(slug: str, setup_id: int) -> Response:
    store.delete_setup(slug, setup_id)
    return Response(status_code=204)
