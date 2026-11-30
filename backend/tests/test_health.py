def test_health_reports_status(client, tmp_path):
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["api_key_configured"] is False
    assert (tmp_path / "data").is_dir()
