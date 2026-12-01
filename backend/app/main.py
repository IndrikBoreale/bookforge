import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api import (
    autopilot,
    backup,
    book,
    chapters,
    costs,
    craft,
    finetune,
    genres,
    health,
    learning,
    library,
    marketing,
    outline,
    projects,
    script_review,
    script_timeline,
    series,
    style,
    sync,
    timeline,
    translation,
)
from app.config import get_settings
from app.costs.tracker import UsageMiddleware
from app.sync.service import pull_on_startup


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Pull the context on startup without blocking the start.
    threading.Thread(target=pull_on_startup, name="sync-pull", daemon=True).start()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    settings.bookforge_data.mkdir(parents=True, exist_ok=True)

    app = FastAPI(title="BookForge", version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # M13: attributes every Claude call to project, chapter and action
    app.add_middleware(UsageMiddleware)
    app.include_router(health.router)
    app.include_router(projects.router)
    app.include_router(script_review.router)
    app.include_router(library.router)
    app.include_router(style.router)
    app.include_router(chapters.router)
    app.include_router(book.router)
    app.include_router(translation.router)
    app.include_router(learning.router)
    app.include_router(finetune.router)
    app.include_router(genres.router)
    app.include_router(sync.router)
    app.include_router(marketing.router)
    app.include_router(outline.router)
    app.include_router(timeline.router)
    app.include_router(script_timeline.router)
    app.include_router(craft.router)
    app.include_router(series.router)
    app.include_router(backup.router)
    app.include_router(costs.router)
    app.include_router(autopilot.router)
    return app


app = create_app()
