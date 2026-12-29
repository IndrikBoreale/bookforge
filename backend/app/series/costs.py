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
    """Counts what was recorded on this computer, also for a volume that is not here."""
    series = store.get_series(slug)
    spent = tracker.spent_by_book()
    translations = dict.fromkeys(series.volumes, 0.0)
    unreadable = set(projects.unreadable_projects()) - set(series.volumes)
    # Any of these may be a translation of a volume: then rather an error than too low a sum
    books = projects.list_projects() if unreadable else projects.readable_projects()
    for project in books:
        if project.translation_of in translations:
            translations[project.translation_of] += spent.get(project.slug, 0.0)
    volumes = [
        VolumeCosts(
            slug=volume, cost_usd=spent.get(volume, 0.0) + translated, translations_usd=translated
        )
        for volume, translated in translations.items()
    ]
    return SeriesCosts(cost_usd=sum(v.cost_usd for v in volumes), volumes=volumes)
