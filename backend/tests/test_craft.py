import json

import pytest

from app.craft import metrics
from app.craft.service import anchor
from app.llm import client as llm
from tests.workflow import accept

TEXT_DE = (
    "Mara stieg langsam zum Leuchtturm. Sie sah das Licht. Sie hörte die Wellen. "
    "Sie spürte den Wind auf ihrer Haut, ihre Hände und ihr Gesicht.\n\n"
    "„Kommst du?“, rief Jonas. „Ich sah es auch!“\n\n"
    "Der Leuchtturm stand still. Der Leuchtturm war alt und der Leuchtturm war leer.\n\n"
    "* * *\n\n"
    "Ich ging hinunter zum Hafen. Mir war kalt, und mein Mantel war nass. Ich dachte an "
    "Mara und an mich und an meine Mutter.\n\n"
    "* * *\n\n"
    "Jonas wartete am Steg. Er sah sie kommen und hob plötzlich die Hand. Er lachte, "
    "sein Gesicht war rot vom Wind."
)


def test_scenes_dialogue_and_pacing():
    m = metrics.compute(TEXT_DE, "de", ["Mara", "Jonas"])
    assert [s.index for s in m.scenes] == [1, 2, 3]
    assert m.scenes[0].dialogue_ratio > 0
    assert m.scenes[1].dialogue_ratio == 0
    assert 0 < m.dialogue_ratio < 1
    assert m.segments and sum(s.word_count for s in m.segments) == m.word_count - 0
    for scene in m.scenes:
        body = TEXT_DE[scene.offset : scene.offset + scene.length]
        assert body.strip() == body and "* * *" not in body


def test_markers_point_at_text():
    m = metrics.compute(TEXT_DE, "de", ["Mara", "Jonas"])
    for marker in m.markers:
        assert TEXT_DE[marker.offset : marker.offset + marker.length] == marker.text
    kinds = {(mk.kind, mk.text) for mk in m.markers}
    assert ("adverb", "langsam") in kinds
    assert ("adverb", "plötzlich") in kinds
    # Filter words count in narration only, not in dialogue ("Ich sah es auch!")
    filters = [mk for mk in m.markers if mk.kind == "filter_word"]
    assert {mk.text for mk in filters} >= {"sah", "hörte", "spürte", "dachte"}
    assert not any(TEXT_DE.find("„Ich sah") < mk.offset < TEXT_DE.find("auch!“") for mk in filters)
    assert ("repetition", "Leuchtturm") in kinds
    # Three sentences in a row opening with "Sie"
    assert ("sentence_start", "Sie") in kinds
    assert m.adverbs_per_1000 > 0 and m.filter_words_per_1000 > 0
    # Names are not reported as repetitions
    assert not any(mk.kind == "repetition" and mk.text == "Mara" for mk in m.markers)


def test_pov_switch_is_flagged():
    m = metrics.compute(TEXT_DE, "de", ["Mara", "Jonas"])
    assert [s.person for s in m.scenes] == ["third", "first", "third"]
    assert m.person == "third"
    pov = [mk for mk in m.markers if mk.kind == "pov"]
    assert len(pov) == 1
    assert pov[0].message_params == {"scene": 2, "person": "first", "expected": "third"}
    assert m.scenes[2].viewpoint == "Jonas"


def test_english_adverbs_and_filters():
    text = (
        "He quickly crossed the room. He saw the door. He felt the cold. "
        "She was lonely, and the family slept.\n\n“I saw it,” she said softly."
    )
    m = metrics.compute(text, "en")
    adverbs = {mk.text for mk in m.markers if mk.kind == "adverb"}
    assert adverbs == {"quickly", "softly"}
    filters = {mk.text for mk in m.markers if mk.kind == "filter_word"}
    assert filters == {"saw", "felt"}


def test_anchor_tolerates_whitespace_and_quotes():
    text = "Er ging.\n\n„Kommst du?“, rief Jonas.   Dann  war es still."
    offset, length = anchor(text, "rief Jonas. Dann war es still.")
    assert text[offset : offset + length].startswith("rief Jonas.")
    assert anchor(text, "„Kommst du?“, rief Jonas") is not None
    assert anchor(text, "Das steht nirgends im Text") is None
    assert anchor(text, "") is None


# --- API ------------------------------------------------------------------------------


@pytest.fixture
def book(client, project):
    slug = project["slug"]
    client.post(f"/api/projects/{slug}/bible", json={"type": "character", "name": "Mara"})
    client.post(f"/api/projects/{slug}/bible", json={"type": "character", "name": "Jonas"})
    client.post(f"/api/projects/{slug}/chapters", json={"brief": "Mara findet das Licht."})
    client.put(f"/api/projects/{slug}/chapters/1/content", json={"content": TEXT_DE})
    return slug


REVIEW = {
    "summary": "Solide Szenen, aber der Perspektivwechsel in Szene 2 irritiert.",
    "scenes": [
        {
            "index": 1,
            "tension": 4,
            "pacing": "balanced",
            "goal": "Licht finden",
            "conflict": "Wind",
            "outcome": "Jonas ruft",
            "note": "",
        },
        {
            "index": 2,
            "tension": 14,
            "pacing": "slow",
            "goal": "",
            "conflict": "",
            "outcome": "",
            "note": "Ich-Perspektive",
        },
        {
            "index": 9,
            "tension": 3,
            "pacing": "rushed",
            "goal": "",
            "conflict": "",
            "outcome": "",
            "note": "",
        },
    ],
    "findings": [
        {
            "category": "pov",
            "severity": "high",
            "quote": "Ich ging hinunter   zum Hafen.",
            "comment": "Plötzlich Ich-Erzählerin.",
            "suggestion": "In der dritten Person bleiben.",
        },
        {
            "category": "show_tell",
            "severity": "medium",
            "quote": "Sie spürte den Wind",
            "comment": "Erzählt statt gezeigt.",
            "suggestion": "Den Wind über Wirkung zeigen.",
        },
        {
            "category": "tension",
            "severity": "low",
            "quote": "",
            "comment": "Spannung fällt am Ende ab.",
            "suggestion": "",
        },
    ],
}


def test_metrics_endpoint_without_review(client, book):
    data = client.get(f"/api/projects/{book}/chapters/1/craft").json()
    assert data["review"] is None
    assert data["book_chapters"] == 0
    keys = [c["key"] for c in data["comparisons"]]
    assert "dialogue_ratio" in keys and "adverbs_per_1000" in keys
    assert all(c["book"] is None for c in data["comparisons"])
    assert len(data["metrics"]["scenes"]) == 3


def test_book_average_uses_other_chapters(client, book):
    llm.set_llm(lambda **kwargs: "Zusammenfassung")
    assert accept(client, book, 1).status_code == 200
    assert client.post(f"/api/projects/{book}/chapters", json={}).status_code == 201
    client.put(
        f"/api/projects/{book}/chapters/2/content",
        json={"content": "„Hallo“, sagte Mara. „Hallo“, sagte Jonas.\n\nDann gingen sie."},
    )
    data = client.get(f"/api/projects/{book}/chapters/2/craft").json()
    assert data["book_chapters"] == 1
    dialogue = next(c for c in data["comparisons"] if c["key"] == "dialogue_ratio")
    assert dialogue["book"] is not None and dialogue["book"] < dialogue["value"]


def test_review_with_claude(client, book):
    calls = []

    def fake(**kwargs):
        calls.append(kwargs)
        return json.dumps(REVIEW)

    llm.set_llm(fake)
    response = client.post(f"/api/projects/{book}/chapters/1/craft/review")
    assert response.status_code == 200, response.text
    data = response.json()
    review = data["review"]
    # Prompt: scenes numbered, brief, genre criteria, measured values
    prompt = calls[0]["prompt"]
    assert "### Szene 2" in prompt and "Mara findet das Licht." in prompt
    assert "Genre-Kriterien" in prompt and "Dialoganteil" in prompt
    assert calls[0]["schema"]["required"] == ["summary", "scenes", "findings"]
    # Scenes out of range are dropped, tension is clamped
    assert [s["index"] for s in review["scenes"]] == [1, 2]
    assert review["scenes"][1]["tension"] == 10
    # Quotes are anchored in the text, whole-chapter findings have no offset
    pov, show, tension = review["findings"]
    assert TEXT_DE[pov["offset"] : pov["offset"] + pov["length"]] == "Ich ging hinunter zum Hafen."
    assert TEXT_DE[show["offset"] :].startswith("Sie spürte den Wind")
    assert tension["offset"] is None
    assert data["review_stale"] is False

    # Saved: a reload shows it again, and after an edit it is marked stale and re-anchored
    llm.reset_llm()
    edited = "Vorwort.\n\n" + TEXT_DE
    client.put(f"/api/projects/{book}/chapters/1/content", json={"content": edited})
    again = client.get(f"/api/projects/{book}/chapters/1/craft").json()
    assert again["review_stale"] is True
    moved = again["review"]["findings"][1]
    assert edited[moved["offset"] :].startswith("Sie spürte den Wind")


def test_review_errors(client, book):
    # No API key configured in tests
    response = client.post(f"/api/projects/{book}/chapters/1/craft/review")
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "llm.no_api_key"
    response = client.get(f"/api/projects/{book}/chapters/5/craft")
    assert response.status_code == 404
