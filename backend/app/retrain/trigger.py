"""When a retraining is recommended (M22): new data since the active version vs. thresholds.

New data are training pairs whose hash is not in the active version's manifest, plus own
passages that have no neutral version yet (they become pairs once neutralized). Held-out
passages never count, because they are never trained on.
"""

import time
from datetime import UTC, datetime, timedelta

from app.config import get_settings
from app.db import connect
from app.finetune import dataset, neutral_cache
from app.retrain import export, versions
from app.retrain.models import RetrainRecommendation
from app.retrain.settings import load_settings

CACHE_SECONDS = 120
_cache: dict[tuple[str, str, str], tuple[float, RetrainRecommendation]] = {}


def clear_cache() -> None:
    _cache.clear()


def _words(text: str) -> int:
    return len(text.split())


def _parse(value: str | None) -> datetime | None:
    try:
        moment = datetime.fromisoformat(value) if value else None
    except ValueError:
        return None
    if moment is not None and moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment


def last_training(language: str, genre: str, trained_at: str | None) -> datetime | None:
    """The latest finished run (swapped or kept) or the active adapter's training date."""
    with connect() as conn:
        row = conn.execute(
            "SELECT MAX(finished_at) AS at FROM style_model_runs WHERE language = ? AND genre = ?"
            " AND status IN ('swapped', 'kept')",
            (language, genre),
        ).fetchone()
    moments = [m for m in (_parse(row["at"]), _parse(trained_at)) if m]
    return max(moments, default=None)


def _compute(language: str, genre: str, now: datetime) -> RetrainRecommendation:
    settings = load_settings()
    listing = versions.list_versions(language, genre)
    active = next((v for v in listing.versions if v.active), None)
    known = set(export.version_manifest(language, genre, listing.active).get("pair_hashes", []))
    seen = export.manual_seen(language, genre) if listing.active == versions.MANUAL else set()

    passages = dataset.own_passages(language, genre)
    cached = neutral_cache.lookup(language, genre, passages)
    corrections = dataset.correction_pairs(language, genre)
    pairs = [(p, False) for p in corrections] + [((cached[p], p), True) for p in cached]
    new_words = trained_words = new_corrections = 0
    for pair, is_neutral in pairs:
        if export.is_held_out(pair[1]):
            continue
        if export.pair_hash(pair) in known or pair[1] in seen:
            trained_words += _words(pair[1])
        else:
            new_words += _words(pair[1])
            new_corrections += not is_neutral
    uncached = [p for p in passages if p not in cached]
    new_words += sum(_words(p) for p in uncached if not export.is_held_out(p))
    cost = (
        sum(_words(p) for p in uncached)
        * dataset.TOKENS_PER_WORD
        * (dataset.BATCH_PRICE_IN + dataset.BATCH_PRICE_OUT)
        / 1_000_000
    )

    readiness = dataset.readiness(sum(s.words for s in dataset.own_sources(language, genre)))
    words_threshold = max(settings.min_new_words, int(settings.min_new_share * trained_words))
    last = last_training(language, genre, active.trained_at if active else None)
    next_possible = last + timedelta(days=settings.min_days) if last else None
    if readiness == "too_little":
        reason = "not_ready"
    elif active is None:
        reason = "first_training"
    elif new_words < words_threshold and new_corrections < settings.min_new_corrections:
        reason = "not_enough_new_data"
    elif next_possible and now < next_possible:
        reason = "too_recent"
    else:
        reason = "new_data"
    return RetrainRecommendation(
        language=language,
        genre=genre,
        mode=settings.mode(language, genre),
        recommended=reason in ("first_training", "new_data"),
        reason=reason,
        has_adapter=active is not None,
        readiness=readiness,
        new_words=new_words,
        words_threshold=words_threshold,
        new_corrections=new_corrections,
        corrections_threshold=settings.min_new_corrections,
        last_trained_at=last.isoformat() if last else None,
        next_possible_at=next_possible.isoformat() if next_possible else None,
        new_passages=len(uncached),
        neutral_cost_usd=round(cost, 2),
        over_cost_cap=cost > settings.cost_cap_usd,
    )


def recommendation(
    language: str, genre: str, now: datetime | None = None, fresh: bool = False
) -> RetrainRecommendation:
    """Cached for two minutes, because counting reads every own text and approved chapter."""
    key = (str(get_settings().bookforge_data), language, genre)
    hit = _cache.get(key)
    if not fresh and now is None and hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return hit[1]
    result = _compute(language, genre, now or datetime.now(UTC))
    _cache[key] = (time.monotonic(), result)
    return result
