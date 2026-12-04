import pytest


def test_create_project_derives_slug_and_defaults(client, project, tmp_path):
    assert project["slug"] == "die-nebelkueste"
    assert project["language"] == "de"
    assert project["style"]["sentence_length_max"] == 30
    assert (tmp_path / "data" / "projects" / project["slug"] / "project.yaml").is_file()


def test_slug_conflict(client, project):
    response = client.post("/api/projects", json={"title": "Die Nebelküste", "genre": "fantasy"})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "project.slug_taken"


def test_list_and_update_project(client, project):
    slug = project["slug"]
    response = client.patch(
        f"/api/projects/{slug}",
        json={"language": "en", "naming_rules": ["Namen klingen bretonisch"]},
    )
    assert response.status_code == 200
    assert response.json()["language"] == "en"
    assert response.json()["title"] == "Die Nebelküste"

    listed = client.get("/api/projects").json()
    assert [p["slug"] for p in listed] == [slug]
    assert listed[0]["naming_rules"] == ["Namen klingen bretonisch"]


@pytest.mark.parametrize("path", ["", "/costs", "/beta-readers/personas"])
def test_unknown_project_is_404(client, path):
    response = client.get(f"/api/projects/nope{path}")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "project.not_found"


def test_unknown_project_and_path_traversal(client):
    assert client.get("/api/projects/gibt-es-nicht").status_code == 404
    assert client.get("/api/projects/..%2F..%2Fetc").status_code == 404


def test_sentence_target_must_not_exceed_max(client, project):
    response = client.patch(
        f"/api/projects/{project['slug']}",
        json={"style": {"sentence_length_target": 40, "sentence_length_max": 20}},
    )
    assert response.status_code == 422
