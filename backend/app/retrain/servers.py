"""Unloads the style model servers before a retraining run and reloads them afterwards."""

import logging
from concurrent.futures import ThreadPoolExecutor

from app.errors import AppError, conflict
from app.finetune import client
from app.projects.models import STYLE_FAMILIES

log = logging.getLogger(__name__)

GENRES = STYLE_FAMILIES  # one style model per family


def on_all_servers(call):
    """Runs `call(genre)` for every family in parallel: a stopped server costs about 2 s on
    Windows, so six in a row would block the request."""
    with ThreadPoolExecutor(max_workers=len(GENRES)) as pool:
        return list(pool.map(call, GENRES))


def reload_one(genre: str) -> None:
    try:
        client.load(genre)
    except AppError:
        log.warning("Style model server for %s did not reload", genre)


def reload_servers() -> None:
    on_all_servers(reload_one)


def unload_servers() -> None:
    """Frees the GPU; a server without admin endpoints (before M22) blocks the run."""
    results = []
    try:
        results = on_all_servers(lambda genre: client.unload(genre, "training"))
    finally:
        if "unsupported" in results or len(results) < len(GENRES):
            reload_servers()
    if "unsupported" in results:
        raise conflict("retrain.server_outdated")
