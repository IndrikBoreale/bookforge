import hashlib
import re

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.llm import client as llm
from app.main import create_app
from app.style import passages


def fake_embedder(texts):
    """Deterministische Bag-of-Words-Vektoren statt eines echten Modells."""
    vectors = np.zeros((len(texts), 256), dtype=np.float32)
    for row, text in enumerate(texts):
        for word in re.findall(r"\w+", text.lower()):
            vectors[row, int(hashlib.md5(word.encode()).hexdigest(), 16) % 256] += 1
    return vectors


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("BOOKFORGE_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    # Standard: kein LanguageTool erreichbar. Einzelne Tests simulieren oder nutzen einen Server.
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
