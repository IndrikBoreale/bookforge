from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app


def test_health_reports_status(tmp_path, monkeypatch):
    monkeypatch.setenv("BOOKFORGE_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    get_settings.cache_clear()

    client = TestClient(create_app())
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["api_key_configured"] is False
    assert (tmp_path / "data").is_dir()
    get_settings.cache_clear()
