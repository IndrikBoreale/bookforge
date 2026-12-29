"""What a series has cost so far (M33): its volumes with their plot variants and translations."""

from pydantic import BaseModel, Field

from app.costs import tracker
from app.projects import store as projects
from app.series import store


class VolumeCosts(BaseModel):
    slug: str
    cost_usd: float = Field(description="The book with its plot variants and its translations.")
    translations_usd: float = Field(description="The part of it that its translations cost.")


class SeriesCosts(BaseModel):
    cost_usd: float
    volumes: list[VolumeCosts]


def series_costs(slug: str) -> SeriesCosts:
    """Counts what was recorded on this computer, also for a volume or a translation that is not
    here. Each call counts once: for the volume it was made in, else for that of its original."""
    series = store.get_series(slug)
    own = dict.fromkeys(series.volumes, 0.0)
    translations = dict.fromkeys(series.volumes, 0.0)
    unreadable = set(projects.unreadable_projects()) - set(series.volumes)
    # Any of these may be a translation of a volume: then rather an error than too low a sum
    books = projects.list_projects() if unreadable else projects.readable_projects()
    # For calls recorded without an original: the project could not be read when it was filled in
    here = {project.slug: project.translation_of for project in books}
    for book, original, spent in tracker.spent_by_book():
        source = original or here.get(book)
        if book in own:
            own[book] += spent
        elif source in translations:
            translations[source] += spent
    volumes = [
        VolumeCosts(slug=v, cost_usd=own[v] + translations[v], translations_usd=translations[v])
        for v in series.volumes
    ]
    return SeriesCosts(cost_usd=sum(v.cost_usd for v in volumes), volumes=volumes)
