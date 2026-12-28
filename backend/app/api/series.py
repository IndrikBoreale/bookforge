"""M18 series: volumes, shared settings, series Bible, volume recaps."""

from fastapi import APIRouter, Response

from app.projects.models import Project
from app.series import bible, costs, moving, recap, removal, store
from app.series.models import (
    FieldsRequest,
    NextVolume,
    OverrideInput,
    PromoteResult,
    Series,
    SeriesCreate,
    SeriesDetail,
    SeriesEntity,
    SeriesEntityCreate,
    SeriesEntityUpdate,
    SeriesUpdate,
    SeriesUpdated,
    SummaryUpdate,
    VolumeAdd,
    VolumeEntity,
)

router = APIRouter(prefix="/api/series", tags=["series"])


@router.get("")
def list_series() -> list[Series]:
    return store.list_series()


@router.post("", status_code=201)
def create_series(data: SeriesCreate) -> SeriesDetail:
    return store.detail(store.create_series(data))


@router.get("/{slug}")
def get_series(slug: str) -> SeriesDetail:
    return store.detail(store.get_series(slug))


@router.get("/{slug}/costs")
def series_costs(slug: str) -> costs.SeriesCosts:
    return costs.series_costs(slug)


@router.patch("/{slug}")
def update_series(slug: str, data: SeriesUpdate) -> SeriesUpdated:
    return moving.update_series(slug, data)


@router.delete("/{slug}", status_code=204)
def delete_series(slug: str) -> Response:
    removal.delete_series(slug)
    return Response(status_code=204)


# --- Volumes ---------------------------------------------------------------------


@router.post("/{slug}/volumes", status_code=201)
def add_volume(slug: str, data: VolumeAdd) -> SeriesDetail:
    return store.detail(store.add_volume(slug, data.project))


@router.post("/{slug}/volumes/next", status_code=201)
def next_volume(slug: str, data: NextVolume) -> Project:
    return store.next_volume(slug, data)


@router.delete("/{slug}/volumes/{project}", status_code=204)
def remove_volume(slug: str, project: str) -> Response:
    removal.remove_volume(slug, project)
    return Response(status_code=204)


@router.post("/{slug}/volumes/{project}/adopt")
def adopt_settings(slug: str, project: str, data: FieldsRequest) -> SeriesDetail:
    return store.detail(store.adopt_settings(slug, project, data.fields))


@router.post("/{slug}/volumes/{project}/reset")
def reset_overrides(slug: str, project: str, data: FieldsRequest) -> Project:
    return store.reset_overrides(slug, project, data.fields)


@router.put("/{slug}/volumes/{project}/summary")
def set_summary(slug: str, project: str, data: SummaryUpdate) -> SeriesDetail:
    recap.set_summary(slug, project, data.summary)
    return store.detail(store.get_series(slug))


@router.post("/{slug}/volumes/{project}/summary")
def generate_summary(slug: str, project: str) -> SeriesDetail:
    recap.generate_summary(slug, project)
    return store.detail(store.get_series(slug))


@router.get("/{slug}/volumes/{project}/bible")
def volume_bible(slug: str, project: str) -> list[VolumeEntity]:
    return bible.volume_entities(slug, project)


@router.post("/{slug}/volumes/{project}/promote")
def promote_all(slug: str, project: str) -> PromoteResult:
    return bible.promote_all(slug, project)


@router.post("/{slug}/volumes/{project}/promote/{entity_id}")
def promote(slug: str, project: str, entity_id: int) -> SeriesEntity:
    return bible.promote(slug, project, entity_id)


# --- Series Bible --------------------------------------------------------------------


@router.get("/{slug}/bible")
def list_entities(slug: str) -> list[SeriesEntity]:
    store.get_series(slug)
    return bible.list_entities(slug)


@router.post("/{slug}/bible", status_code=201)
def create_entity(slug: str, data: SeriesEntityCreate) -> SeriesEntity:
    store.get_series(slug)
    return bible.create_entity(slug, data)


@router.patch("/{slug}/bible/{entity_id}")
def update_entity(slug: str, entity_id: int, data: SeriesEntityUpdate) -> SeriesEntity:
    return bible.update_entity(slug, entity_id, data)


@router.delete("/{slug}/bible/{entity_id}", status_code=204)
def delete_entity(slug: str, entity_id: int) -> Response:
    bible.delete_entity(slug, entity_id)
    return Response(status_code=204)


@router.put("/{slug}/bible/{entity_id}/overrides/{project}")
def set_override(slug: str, entity_id: int, project: str, data: OverrideInput) -> SeriesEntity:
    return bible.set_override(slug, entity_id, project, data)


@router.delete("/{slug}/bible/{entity_id}/overrides/{project}")
def delete_override(slug: str, entity_id: int, project: str) -> SeriesEntity:
    return bible.delete_override(slug, entity_id, project)
