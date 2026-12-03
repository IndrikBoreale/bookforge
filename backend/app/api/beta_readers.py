from fastapi import APIRouter, Response

from app.beta_readers import personas, store
from app.beta_readers.models import Persona, PersonaCreate, PersonaUpdate, SuggestRequest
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
