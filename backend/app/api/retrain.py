from typing import Literal

from fastapi import APIRouter

from app.finetune import client
from app.retrain import runner, versions
from app.retrain.models import RetrainStatus, StyleModelRun, StyleModelVersions

router = APIRouter(tags=["retrain"])

Lang = Literal["de", "en"]
Genre = Literal["fantasy", "scifi"]


def _reload(language: str, genre: str, result: StyleModelVersions) -> StyleModelVersions:
    """Asks the running server of this language/genre to load the new active version.

    A server that is not running, serves another language or is unloaded for a training
    run is left alone; it picks the version up on its next start or load.
    """
    info = client.health(genre)
    if info is None or info.get("language") != language or info.get("training"):
        result.reloaded = False
        return result
    result.reloaded = client.load(genre) == "ok"
    return result


@router.get("/api/style-model/{language}/{genre}/versions")
def list_versions(language: Lang, genre: Genre) -> StyleModelVersions:
    return versions.list_versions(language, genre)


@router.post("/api/style-model/{language}/{genre}/versions/{version}/activate")
def activate(language: Lang, genre: Genre, version: str) -> StyleModelVersions:
    return _reload(language, genre, versions.activate(language, genre, version))


@router.post("/api/style-model/{language}/{genre}/rollback")
def rollback(language: Lang, genre: Genre) -> StyleModelVersions:
    return _reload(language, genre, versions.rollback(language, genre))


@router.get("/api/style-model/retrain")
def retrain_status() -> RetrainStatus:
    return runner.status()


@router.post("/api/style-model/{language}/{genre}/retrain")
def start_retrain(language: Lang, genre: Genre) -> RetrainStatus:
    return runner.start(language, genre)


@router.post("/api/style-model/retrain/cancel")
def cancel_retrain() -> RetrainStatus:
    return runner.cancel()


@router.get("/api/style-model/{language}/{genre}/retrain/history")
def retrain_history(language: Lang, genre: Genre) -> list[StyleModelRun]:
    return runner.history(language, genre)
