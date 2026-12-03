import json
from pathlib import Path

import httpx
import pytest

from app.config import get_settings
from app.errors import AppError
from app.finetune import client as style_client
from app.retrain import versions

BASE = "/api/style-model/de/fantasy"


def adapter(folder: Path, trained_at: str = "2026-01-01T00:00:00+00:00") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    info = {"language": "de", "genre": "fantasy", "base_model": "b", "trained_at": trained_at}
    (folder / "bookforge.json").write_text(json.dumps(info))
    (folder / "adapter_model.safetensors").write_bytes(b"x")
    return folder


@pytest.fixture
def model_dir():
    return versions.model_dir("de", "fantasy")


def pointer(folder: Path) -> dict:
    return json.loads((folder / "current.json").read_text())


def test_no_model_folder(client):
    assert client.get(f"{BASE}/versions").json() == {
        "active": None,
        "previous": None,
        "versions": [],
        "reloaded": None,
    }


def test_hand_trained_adapter_is_adopted_as_manual(client, model_dir):
    adapter(model_dir)
    data = client.get(f"{BASE}/versions").json()
    assert data["active"] == "manual"
    assert [(v["id"], v["manual"], v["active"]) for v in data["versions"]] == [
        ("manual", True, True)
    ]
    assert not (model_dir / "current.json").exists()


def test_activate_and_rollback(client, model_dir):
    adapter(model_dir)
    adapter(model_dir / "versions" / "20261201-0100")
    adapter(model_dir / "versions" / "20261202-0100")
    (model_dir / "versions" / "20261203-0100.tmp").mkdir(parents=True)

    data = client.post(f"{BASE}/versions/20261202-0100/activate").json()
    assert data["active"] == "20261202-0100" and data["previous"] == "manual"
    assert data["reloaded"] is False
    assert [v["id"] for v in data["versions"]] == ["20261202-0100", "20261201-0100", "manual"]
    assert pointer(model_dir)["version"] == "20261202-0100"
    assert not (model_dir / "current.json.tmp").exists()

    data = client.post(f"{BASE}/rollback").json()
    assert data["active"] == "manual" and data["previous"] == "20261202-0100"
    # A second rollback switches back.
    assert client.post(f"{BASE}/rollback").json()["active"] == "20261202-0100"


def test_activate_unknown_or_invalid_version(client, model_dir):
    adapter(model_dir)
    for version in ("nope", "..", "20261203-0100.tmp"):
        response = client.post(f"{BASE}/versions/{version}/activate")
        assert response.status_code in (404, 405)
    response = client.post(f"{BASE}/versions/nope/activate")
    assert response.json()["detail"]["code"] == "retrain.version_not_found"
    assert pointer_missing(model_dir)


def pointer_missing(folder: Path) -> bool:
    return not (folder / "current.json").exists()


def test_rollback_without_previous(client, model_dir):
    adapter(model_dir)
    response = client.post(f"{BASE}/rollback")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "retrain.no_previous"


def test_prune_keeps_newest_and_active(model_dir):
    adapter(model_dir)
    ids = [f"2026120{d}-0100" for d in range(1, 6)]
    for version in ids:
        adapter(model_dir / "versions" / version)
    versions.activate("de", "fantasy", ids[0])
    assert versions.prune("de", "fantasy") == [ids[1]]
    left = sorted(p.name for p in (model_dir / "versions").iterdir())
    assert left == [ids[0], *ids[2:]]
    assert (model_dir / "bookforge.json").exists()


@pytest.fixture
def server(monkeypatch):
    """Simulated serve.py with admin endpoints; `state` controls its answers."""
    state = {"language": "de", "loaded": True, "training": False, "admin": True, "calls": []}

    def fake_get(url, timeout=None, **kw):
        body = {"status": "ok", "language": state["language"], "genre": "fantasy"}
        body |= {"loaded": state["loaded"], "training": state["training"]}
        return httpx.Response(200, json=body, request=httpx.Request("GET", url))

    def fake_post(url, json=None, params=None, timeout=None, **kw):
        state["calls"].append((url.removeprefix("http://style.test"), params))
        request = httpx.Request("POST", url)
        if "/admin/" in url and not state["admin"]:
            return httpx.Response(404, json={"detail": "Not Found"}, request=request)
        if not state["loaded"] and "/admin/" not in url:
            code = "style_model.training" if state["training"] else "style_model.unloaded"
            return httpx.Response(503, json={"detail": {"code": code}}, request=request)
        return httpx.Response(200, json={"text": "ok", "scores": [50.0]}, request=request)

    monkeypatch.setattr(httpx, "get", fake_get)
    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setenv("STYLE_MODEL_URL", "http://style.test")
    get_settings.cache_clear()
    return state


def test_activate_reloads_running_server(client, model_dir, server):
    adapter(model_dir)
    adapter(model_dir / "versions" / "20261201-0100")
    data = client.post(f"{BASE}/versions/20261201-0100/activate").json()
    assert data["reloaded"] is True
    assert server["calls"] == [("/admin/load", None)]


@pytest.mark.parametrize(
    ("change", "admin"), [({"language": "en"}, True), ({"training": True}, True), ({}, False)]
)
def test_reload_skipped(client, model_dir, server, change, admin):
    server.update(change, admin=admin)
    adapter(model_dir)
    adapter(model_dir / "versions" / "20261201-0100")
    data = client.post(f"{BASE}/versions/20261201-0100/activate").json()
    assert data["reloaded"] is False
    assert len(server["calls"]) == (0 if change else 1)


def test_unload_and_load_calls(server):
    assert style_client.unload("fantasy", "training") == "ok"
    assert style_client.load("fantasy") == "ok"
    assert server["calls"] == [("/admin/unload", {"reason": "training"}), ("/admin/load", None)]
    server["admin"] = False
    assert style_client.unload("fantasy") == "unsupported"


def test_unload_without_server():
    assert style_client.unload("fantasy", "training") == "not_running"


def test_training_server_maps_to_training_error(server):
    server.update(loaded=False, training=True)
    with pytest.raises(AppError) as exc:
        style_client.rewrite("Text", "de", "fantasy")
    assert exc.value.status_code == 503
    assert exc.value.detail["code"] == "style_model.training"
    server["training"] = False
    with pytest.raises(AppError) as exc:
        style_client.score(["Text"], "de", "fantasy")
    assert exc.value.detail["code"] == "style_model.unavailable"


def test_training_503_from_request_is_mapped(server, monkeypatch):
    # The server unloads between the health check and the request.
    monkeypatch.setattr(style_client, "_check_model", lambda genre, language: None)
    server.update(loaded=False, training=True)
    with pytest.raises(AppError) as exc:
        style_client.rewrite("Text", "de", "fantasy")
    assert exc.value.detail["code"] == "style_model.training"
