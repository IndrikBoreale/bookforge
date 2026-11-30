from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api import (
    book,
    chapters,
    finetune,
    genres,
    health,
    learning,
    library,
    projects,
    style,
    translation,
)
from app.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    settings.bookforge_data.mkdir(parents=True, exist_ok=True)

    app = FastAPI(title="BookForge", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(projects.router)
    app.include_router(library.router)
    app.include_router(style.router)
    app.include_router(chapters.router)
    app.include_router(book.router)
    app.include_router(translation.router)
    app.include_router(learning.router)
    app.include_router(finetune.router)
    app.include_router(genres.router)
    return app


app = create_app()
