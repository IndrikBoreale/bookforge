import sqlite3
from functools import cache

import httpx
import pytest
from fastapi.testclient import TestClient

from app.backup import instance
from app.config import get_settings
from app.generation import writing
from app.jobs import runner
from app.jobs.queue import worker
from app.llm import client as llm
from app.llm.fake import fake_embedder
from app.main import create_app
from app.style import passages
from tests.helpers import queue
from tests.helpers.chapters import FakeClaude
from tests.helpers.llm import legacy_approval

# LanguageTool and the style models are unreachable by default.
DEAD_URL = "http://127.0.0.1:9"


def _refuse_dead_url(monkeypatch) -> None:
    """Refuse requests to DEAD_URL at once: Windows needs about 1 s to report a refused
    connection, which made every check, review and health call slow. Other URLs pass."""
    for name in ("get", "post"):
        real = getattr(httpx, name)

        def refuse(url, *args, _real=real, **kwargs):
            if str(url).startswith(DEAD_URL):
                raise httpx.ConnectError(f"{DEAD_URL} is unreachable in tests")
            return _real(url, *args, **kwargs)

        monkeypatch.setattr(httpx, name, refuse)


def _skip_disk_sync(monkeypatch) -> None:
    """Test databases are thrown away, so SQLite need not wait for the disk on each commit."""
    real = sqlite3.connect

    def connect(*args, **kwargs):
        conn = real(*args, **kwargs)
        conn.execute("PRAGMA synchronous = OFF")
        return conn

    monkeypatch.setattr(sqlite3, "connect", connect)


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("BOOKFORGE_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("BOOKFORGE_FAKE_LLM", "false")
    # Fakes answer calls with an API schema; test_plan_call.py covers the shipped default (on)
    monkeypatch.setenv("BOOKFORGE_PLAN_SHARES_CACHE", "false")
    # Default: no LanguageTool reachable. Individual tests simulate or use a server.
    monkeypatch.setenv("LANGUAGETOOL_URL", DEAD_URL)
    monkeypatch.setenv("STYLE_MODEL_URL", DEAD_URL)
    _refuse_dead_url(monkeypatch)
    _skip_disk_sync(monkeypatch)
    get_settings.cache_clear()
    passages.set_embedder(fake_embedder)
    # Fakes answer the approval's shared call as the separate calls it replaced
    set_llm = llm.set_llm
    monkeypatch.setattr(llm, "set_llm", lambda fn: set_llm(legacy_approval(fn)))
    llm.reset_llm()
    writing.RUNS.clear()  # Projects of different tests share their slugs
    runner._jobs.clear()
    worker.reset()
    queue.inline(monkeypatch)
    yield
    instance.release()
    get_settings.cache_clear()
    passages.set_embedder(passages.fastembed_embedder)
    llm.reset_llm()


@cache
def _shared_app():
    """One app per test process: building it takes long. Built on the first use, so it
    already sees the isolated environment."""
    return create_app()


@pytest.fixture
def client():
    get_settings().bookforge_data.mkdir(parents=True, exist_ok=True)
    app = _shared_app()
    overrides, state = dict(app.dependency_overrides), dict(vars(app.state)["_state"])
    yield TestClient(app)
    # The next test gets the same app: nothing a test does to it may outlive the test
    assert app.dependency_overrides == overrides, "the test left dependency_overrides changed"
    assert vars(app.state)["_state"] == state, "the test left app.state changed"


@pytest.fixture
def project(client):
    response = client.post("/api/projects", json={"title": "Die Nebelküste", "genre": "fantasy"})
    assert response.status_code == 201
    return response.json()


# Default fake Claude and analysed book of the chapter tests. Modules with their
# own `claude` or `book` fixture override these.
@pytest.fixture
def claude():
    fake = FakeClaude()
    llm.set_llm(fake)
    llm.set_stream_llm(fake.stream)
    return fake


@pytest.fixture
def book(client, project):
    slug = project["slug"]
    client.post(
        f"/api/projects/{slug}/script",
        files=[("files", ("plot.md", "# Plot\nMara hütet den Leuchtturm von Skarvik.".encode()))],
    )
    # The script must be analysed before it may be used for writing
    previous = llm._llm
    llm.set_llm(FakeClaude())
    assert client.post(f"/api/projects/{slug}/script-review/analyze").status_code == 200
    llm.set_llm(previous)
    client.post(
        f"/api/projects/{slug}/bible",
        json={
            "type": "character",
            "name": "Mara Lindqvist",
            "aliases": ["Mara"],
            "description": "Leuchtturmwärterin.",
        },
    )
    return slug
