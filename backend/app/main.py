import importlib
import pkgutil
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__, api
from app.config import get_settings
from app.costs.tracker import UsageMiddleware
from app.llm.tasks import run_safely
from app.retrain import scheduler as retrain_scheduler
from app.sync.service import pull_on_startup
from app.variants.adopt import recover


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    run_safely(recover, "Interrupted adoptions of plot variants could not be repaired")
    # Pull the context on startup without blocking the start.
    threading.Thread(target=pull_on_startup, name="sync-pull", daemon=True).start()
    retrain_scheduler.start_background()
    yield


def api_modules() -> list[str]:
    """Names of all router modules in `app/api/`, sorted; helpers start with `_`."""
    return sorted(m.name for m in pkgutil.iter_modules(api.__path__) if not m.name.startswith("_"))


def include_routers(app: FastAPI) -> None:
    """Register the `router` of every module in `app/api/`, so features never edit this file."""
    for name in api_modules():
        module = importlib.import_module(f"app.api.{name}")
        router = getattr(module, "router", None)
        if router is None:
            raise AttributeError(f"app.api.{name} has no `router`; prefix helper modules with `_`")
        app.include_router(router)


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
    # M22: last request time for the idle check of automatic retraining
    app.add_middleware(retrain_scheduler.ActivityMiddleware)
    include_routers(app)
    if settings.bookforge_fake_llm:
        from app.llm import fake

        fake.install()
    return app


app = create_app()
