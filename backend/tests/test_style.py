from app.llm import client as llm
from app.style.passages import chunk_passages
from tests.fixtures import DE_PARAGRAPHS, EN_PARAGRAPHS, long_text


def add(client, text, kind):
    files = [("files", (f"{kind}.txt", text.encode()))]
    return client.post("/api/library", files=files, data={"kind": kind}).json()[0]


SHORT = "\n\n".join(["Kurz. Knapp. Klar. Sie ging. Er blieb."] * 60)
LONG = "\n\n".join(
    [
        "Der alte Mann, der seit vielen Jahren am Hafen wohnte, sah den Booten nach, "
        "bis sie im Nebel verschwanden und nur noch das Rufen der Möwen blieb."
    ]
    * 40
)


def test_chunk_passages_respects_bounds():
    passages = chunk_passages(long_text(DE_PARAGRAPHS, repeat=20))
    assert passages
    for p in passages:
        assert 120 <= len(p.split()) <= 300


def test_profile_aggregates_with_own_texts_weighted(client, project):
    slug = project["slug"]
    own = add(client, SHORT, "own")
    ref = add(client, LONG, "reference")

    saved = client.put(
        f"/api/projects/{slug}/style",
        json={
            "sources": [{"item_id": own["id"]}, {"item_id": ref["id"]}],
            "preferred_words": ["Nebel", " nebel ", "Möwe"],
            "forbidden_words": ["plötzlich"],
        },
    ).json()
    assert saved["profile"]["preferred_words"] == ["Nebel", "Möwe"]
    agg = saved["aggregated"]
    own_mean = client.get(f"/api/library/{own['id']}").json()["metrics"]["sentence_length_mean"]
    ref_mean = client.get(f"/api/library/{ref['id']}").json()["metrics"]["sentence_length_mean"]
    assert (own_mean, ref_mean) == (1.4, 27.0)
    assert agg["sentence_length_mean"] == round((own_mean * 3 + ref_mean * 1) / 4, 3)

    applied = client.post(f"/api/projects/{slug}/style/apply-suggestion").json()
    assert applied["targets"]["sentence_length_target"] == round(agg["sentence_length_mean"])
    assert applied["targets"]["sentence_length_max"] >= applied["targets"]["sentence_length_target"]


def test_unknown_source_rejected(client, project):
    response = client.put(
        f"/api/projects/{project['slug']}/style", json={"sources": [{"item_id": 999}]}
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "style.unknown_source"


def test_guideline_requires_sources_and_api_key(client, project):
    slug = project["slug"]
    no_sources = client.post(f"/api/projects/{slug}/style/guideline")
    assert no_sources.json()["detail"]["code"] == "style.no_sources"

    own = add(client, long_text(DE_PARAGRAPHS), "own")
    client.put(f"/api/projects/{slug}/style", json={"sources": [{"item_id": own["id"]}]})
    no_key = client.post(f"/api/projects/{slug}/style/guideline")
    assert no_key.status_code == 400
    assert no_key.json()["detail"]["code"] == "llm.no_api_key"


def test_guideline_generation_with_mocked_claude(client, project):
    slug = project["slug"]
    own = add(client, long_text(DE_PARAGRAPHS, repeat=20), "own")
    client.put(
        f"/api/projects/{slug}/style",
        json={"sources": [{"item_id": own["id"]}], "forbidden_words": ["plötzlich"]},
    )
    calls = []

    def fake_llm(**kwargs):
        calls.append(kwargs)
        return "## Satzbau\n- Kurze Hauptsätze."

    llm.set_llm(fake_llm)
    result = client.post(f"/api/projects/{slug}/style/guideline").json()
    assert result["profile"]["guideline"] == "## Satzbau\n- Kurze Hauptsätze."
    assert result["profile"]["guideline_generated_at"]

    prompt = calls[0]["prompt"]
    assert "eigener Text" in prompt
    assert "Verbotene Wörter: plötzlich" in prompt
    assert "<auszug>" in prompt
    # Excerpts stay short
    excerpt = prompt.split("<auszug>\n")[1].split("\n</auszug>")[0]
    assert len(excerpt.split()) <= 200
    assert calls[0]["effort"] == "medium"

    # A manually edited guide keeps its generation timestamp
    edited = client.put(
        f"/api/projects/{slug}/style",
        json={**result["profile"], "guideline": "Eigene Regeln", "guideline_generated_at": None},
    ).json()
    assert edited["profile"]["guideline"] == "Eigene Regeln"
    assert (
        edited["profile"]["guideline_generated_at"] == result["profile"]["guideline_generated_at"]
    )


def test_guideline_prompt_of_an_english_book_is_english(client):
    created = client.post(
        "/api/projects", json={"title": "The Misty Coast", "genre": "fantasy", "language": "en"}
    ).json()
    slug = created["slug"]
    own = add(client, long_text(EN_PARAGRAPHS, repeat=20), "own")
    client.put(
        f"/api/projects/{slug}/style",
        json={"sources": [{"item_id": own["id"]}], "forbidden_words": ["suddenly"]},
    )
    calls = []
    llm.set_llm(lambda **kwargs: calls.append(kwargs) or "## Rhythm\n- Short sentences.")

    assert client.post(f"/api/projects/{slug}/style/guideline").status_code == 200
    prompt = calls[0]["prompt"]
    assert "Book language: en" in prompt
    assert "(own text, weight" in prompt
    assert "Forbidden words: suddenly" in prompt
    assert "Excerpt from “" in prompt and "<excerpt>" in prompt
    for german in ("Buchsprache", "Quellen", "Satzlänge", "Auszug", "Gewicht"):
        assert german not in prompt


def test_example_search_prefers_matching_passages(client, project):
    slug = project["slug"]
    harbour = "\n\n".join(
        [
            "Die Boote lagen im Hafen, die Netze trockneten, und die Fischer flickten "
            "ihre Netze am Kai, während der Hafenmeister die Boote zählte."
        ]
        * 20
    )
    forest = "\n\n".join(
        [
            "Im Wald standen die Tannen dicht, Moos bedeckte die Wurzeln, und ein Reh "
            "lief zwischen den Bäumen hindurch, bis der Wald still wurde."
        ]
        * 20
    )
    a = add(client, harbour, "reference")
    b = add(client, forest, "own")
    client.put(
        f"/api/projects/{slug}/style",
        json={"sources": [{"item_id": a["id"]}, {"item_id": b["id"]}]},
    )
    hits = client.get(f"/api/projects/{slug}/style/examples", params={"q": "Boote im Hafen"})
    assert hits.status_code == 200
    assert hits.json()[0]["item_id"] == a["id"]
