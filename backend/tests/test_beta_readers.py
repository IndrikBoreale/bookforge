import json

from app.llm import client as llm


def persona(name: str, patience: str = "medium", **extra) -> dict:
    return {
        "name": name,
        "portrait": f"{name} reads a lot.",
        "age_group": "25-34",
        "reading_habits": "Binge reader on Kindle Unlimited",
        "genre_expectations": "Magic with rules",
        "focus": ["plot", "worldbuilding"],
        "pet_peeves": ["info dumps", "slow openings"],
        "patience": patience,
        **extra,
    }


class FakeLLM:
    def __init__(self, personas: list[dict]):
        self.personas = personas
        self.calls: list[dict] = []

    def __call__(self, **kwargs) -> str:
        self.calls.append(kwargs)
        return json.dumps({"personas": self.personas})


def url(project: dict, rest: str = "") -> str:
    return f"/api/projects/{project['slug']}/beta-readers/personas{rest}"


def test_crud(client, project):
    assert client.get(url(project)).json() == []
    created = client.post(
        url(project),
        json={"name": "  Mia ", "focus": ["plot", "plot", "romance"], "pet_peeves": ["x", " "]},
    )
    assert created.status_code == 201
    mia = created.json()
    assert mia["name"] == "Mia"
    assert mia["focus"] == ["plot", "romance"]
    assert mia["pet_peeves"] == ["x"]
    assert mia["patience"] == "medium" and mia["active"] is True

    updated = client.put(url(project, f"/{mia['id']}"), json={"active": False, "patience": "low"})
    assert updated.status_code == 200
    assert updated.json()["active"] is False
    assert updated.json()["patience"] == "low"
    assert updated.json()["name"] == "Mia"

    assert client.delete(url(project, f"/{mia['id']}")).status_code == 204
    missing = client.put(url(project, f"/{mia['id']}"), json={"name": "X"})
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "beta.persona_not_found"


def test_validation(client, project):
    assert client.post(url(project), json={"name": "   "}).status_code == 422
    assert client.post(url(project), json={"name": "A", "patience": "none"}).status_code == 422
    assert client.post(url(project), json={"name": "A", "focus": ["food"]}).status_code == 422


def test_at_most_five_personas(client, project):
    for i in range(5):
        assert client.post(url(project), json={"name": f"P{i}"}).status_code == 201
    response = client.post(url(project), json={"name": "P6"})
    assert response.status_code == 409
    assert response.json()["detail"] == {"code": "beta.too_many_personas", "params": {"max": 5}}


def test_unknown_project(client):
    response = client.get("/api/projects/nope/beta-readers/personas")
    assert response.status_code == 404


def test_suggest_uses_genre_and_listing(client, project):
    slug = project["slug"]
    client.put(
        f"/api/projects/{slug}/marketing",
        json={
            "blurb": "<p><b>Das Licht erlischt.</b></p>",
            "keywords": ["nordische Fantasy"],
            "categories": [{"path": "Fantasy › Epische Fantasy", "reason": ""}],
        },
    )
    fake = FakeLLM([persona("Mia", "low"), persona("Tom"), persona("Ida", "high"), persona("X")])
    llm.set_llm(fake)
    response = client.post(url(project, "/suggest"), json={})
    assert response.status_code == 200
    names = [p["name"] for p in response.json()]
    assert names == ["Mia", "Tom", "Ida"]  # default count 3, extra answers dropped

    call = fake.calls[0]
    assert call["effort"] == "low"
    assert "Leser-Personas" in call["system"]  # German project, German personas
    prompt = call["prompt"]
    assert "Die Nebelküste" in prompt
    assert "Fantasy" in prompt
    assert "Das Licht erlischt." in prompt and "<b>" not in prompt
    assert "nordische Fantasy" in prompt
    assert "Fantasy › Epische Fantasy" in prompt
    assert "Erstelle 3 Leser-Personas" in prompt


def test_suggest_english_project(client):
    created = client.post(
        "/api/projects", json={"title": "Fog Coast", "genre": "fantasy", "language": "en"}
    )
    project = created.json()
    assert project["language"] == "en"
    fake = FakeLLM([persona("Kayla")])
    llm.set_llm(fake)
    client.post(url(project, "/suggest"), json={"count": 1})
    assert "US market" in fake.calls[0]["system"]


def test_suggest_replaces_or_adds(client, project):
    client.post(url(project), json={"name": "Old"})
    llm.set_llm(FakeLLM([persona("Mia"), persona("Tom")]))
    replaced = client.post(url(project, "/suggest"), json={"count": 2}).json()
    assert [p["name"] for p in replaced] == ["Mia", "Tom"]

    fake = FakeLLM([persona("Ida")])
    llm.set_llm(fake)
    added = client.post(url(project, "/suggest"), json={"count": 1, "replace": False}).json()
    assert [p["name"] for p in added] == ["Mia", "Tom", "Ida"]
    assert "Mia" in fake.calls[0]["prompt"]  # existing personas are named so new ones differ


def test_suggest_add_over_limit_skips_claude(client, project):
    for i in range(4):
        client.post(url(project), json={"name": f"P{i}"})
    fake = FakeLLM([persona("A"), persona("B")])
    llm.set_llm(fake)
    response = client.post(url(project, "/suggest"), json={"count": 2, "replace": False})
    assert response.status_code == 409
    assert fake.calls == []
    assert len(client.get(url(project)).json()) == 4


def test_suggest_drops_invalid_and_fails_when_empty(client, project):
    client.post(url(project), json={"name": "Keep"})
    llm.set_llm(FakeLLM([persona("", "low"), persona("Tom", "lazy")]))
    response = client.post(url(project, "/suggest"), json={})
    assert response.status_code == 502
    assert response.json()["detail"]["code"] == "beta.no_suggestions"
    # A failed suggestion keeps the current personas
    assert [p["name"] for p in client.get(url(project)).json()] == ["Keep"]


def test_suggest_without_api_key(client, project):
    response = client.post(url(project, "/suggest"), json={})
    assert response.status_code >= 400
    assert response.json()["detail"]["code"].startswith("llm.")
