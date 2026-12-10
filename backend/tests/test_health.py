from app import __version__


def test_health_reports_status(client, tmp_path):
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["api_key_configured"] is False
    assert body["version"] == __version__
    assert body["languagetool"] == "unavailable"
    assert (tmp_path / "data").is_dir()


def test_every_api_module_is_registered():
    import importlib

    from fastapi.routing import APIRoute

    from app.main import api_modules, create_app

    paths = create_app().openapi()["paths"]
    names = api_modules()
    assert "chapters" in names and "health" in names
    for name in names:
        router = importlib.import_module(f"app.api.{name}").router
        for route in router.routes:
            if isinstance(route, APIRoute) and route.include_in_schema:
                for method in route.methods:
                    assert method.lower() in paths.get(route.path, {}), (name, route.path)
