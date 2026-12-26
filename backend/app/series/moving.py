"""What a new order of the volumes hides from them. An entry stays with the book it began in
(`app.series.order`), so a volume that is moved ahead of that book no longer sees it."""

from app.series import bible, order, store
from app.series.models import NoLongerSeen, Series, SeriesUpdate, SeriesUpdated, VolumeEntity


def _seen(series: Series) -> dict[str, list[VolumeEntity]]:
    return {volume: bible.volume_entities(series.slug, volume) for volume in series.volumes}


@order.locked
def _update(slug: str, data: SeriesUpdate) -> tuple[Series, list[NoLongerSeen]]:
    if data.volumes is None:
        return store.update_series(slug, data), []
    before = _seen(store.get_series(slug))
    updated = store.update_series(slug, data)
    hidden = []
    for volume, entries in _seen(updated).items():
        seen = {e.id for e in entries}
        if lost := [e.name for e in before[volume] if e.id not in seen]:
            hidden.append(NoLongerSeen(slug=volume, entries=lost))
    return updated, hidden


def update_series(slug: str, data: SeriesUpdate) -> SeriesUpdated:
    updated, hidden = _update(slug, data)
    return SeriesUpdated(**store.detail(updated).model_dump(), no_longer_seen=hidden)
