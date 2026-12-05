import hashlib
import re

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.llm import client as llm
from app.main import create_app
from app.style import passages
from tests.helpers.chapters import FakeClaude


def fake_embedder(texts):
    """Deterministic bag-of-words vectors instead of a real model."""
    vectors = np.zeros((len(texts), 256), dtype=np.float32)
    for row, text in enumerate(texts):
        for word in re.findall(r"\w+", text.lower()):
            vectors[row, int(hashlib.md5(word.encode()).hexdigest(), 16) % 256] += 1
    return vectors


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("BOOKFORGE_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("BOOKFORGE_FAKE_LLM", "false")
    # Default: no LanguageTool reachable. Individual tests simulate or use a server.
    monkeypatch.setenv("LANGUAGETOOL_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("STYLE_MODEL_URL", "http://127.0.0.1:9")
    get_settings.cache_clear()
    passages.set_embedder(fake_embedder)
    llm.reset_llm()
    yield
    get_settings.cache_clear()
    passages.set_embedder(passages.fastembed_embedder)
    llm.reset_llm()


@pytest.fixture
def client():
    return TestClient(create_app())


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
