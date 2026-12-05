import json

import pytest

from app.llm import client as llm
from app.llm.blocks import system_text
from tests.fixtures import NOTES, PLOT


def analysis(contradictions=None):
    return {
        "summary": "Eine Leuchtturmwärterin hütet das Licht an der Nebelküste.",
        "entities": [
            {
                "type": "character",
                "name": "Mara",
                "aliases": ["Mara Lindqvist"],
                "description": "Leuchtturmwärterin.",
            },
            {"type": "place", "name": "Skarvik", "aliases": [], "description": "Hafendorf."},
            {"type": "place", "name": "Skarvik", "aliases": [], "description": "Doppelt."},
        ],
        "plot_points": ["Mara hütet den Leuchtturm."],
        "timeline": [],
        "world_rules": ["Der Nebel verschluckt Geräusche."],
        "open_questions": ["Wer war Maras Vorgänger?"],
        "contradictions": contradictions
        if contradictions is not None
        else [
            {
                "topic": "Maras Alter",
                "explanation": "Das Alter von Mara unterscheidet sich.",
                "passages": [
                    {"file": "plot.md", "quote": "Mara ist 30 Jahre alt"},
                    {"file": "erfunden.md", "quote": "Mara, 45"},
                ],
                "options": ["Mara ist 30.", "Mara ist 45."],
            }
        ],
    }


SCENE = {
    "title": "Leuchtturm",
    "pov": "",
    "place": "",
    "time": "",
    "characters": [],
    "summary": "Mara steigt hinauf.",
}


class FakeAnalyst:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        if "contradictions" in (kwargs.get("schema") or {}).get("properties", {}):
            return json.dumps(self.result)
        if "scenes" in (kwargs.get("schema") or {}).get("properties", {}):
            return json.dumps({"scenes": [SCENE]})
        raise AssertionError("unexpected call")


@pytest.fixture
def scripted(client, project):
    slug = project["slug"]
    client.post(
        f"/api/projects/{slug}/script",
        files=[
            ("files", ("plot.md", PLOT.encode())),
            ("files", ("figuren.md", NOTES.encode())),
        ],
    )
    return slug


def url(slug, path=""):
    return f"/api/projects/{slug}/script-review{path}"


def test_no_script_needs_no_review(client, project):
    review = client.get(url(project["slug"])).json()
    assert review["status"] == "no_script"
    assert review["analysis"] is None
    empty = client.post(url(project["slug"], "/analyze"))
    assert empty.status_code == 400
    assert empty.json()["detail"]["code"] == "script.empty"


def test_analysis_shows_extraction_and_contradictions(client, scripted):
    assert client.get(url(scripted)).json()["status"] == "not_analyzed"
    fake = FakeAnalyst(analysis())
    llm.set_llm(fake)

    review = client.post(url(scripted, "/analyze")).json()
    assert review["status"] == "needs_resolution"
    assert review["open_count"] == 1
    extraction = review["analysis"]["extraction"]
    assert extraction["summary"].startswith("Eine Leuchtturmwärterin")
    assert [e["name"] for e in extraction["entities"]] == ["Mara", "Skarvik"]
    assert extraction["world_rules"] == ["Der Nebel verschluckt Geräusche."]
    assert extraction["open_questions"] == ["Wer war Maras Vorgänger?"]
    assert set(review["analysis"]["files"]) == {"plot.md", "figuren.md"}

    contradiction = review["analysis"]["contradictions"][0]
    assert contradiction["topic"] == "Maras Alter"
    assert contradiction["status"] == "open"
    # Unknown file names from the model are dropped, the quote stays
    assert [p["file"] for p in contradiction["passages"]] == ["plot.md", ""]

    # The whole script is sent, in the project language
    prompt = fake.calls[0]["prompt"]
    assert "Mara ist 30 Jahre alt" in prompt and "Mara, 45" in prompt
    assert "Alle Texte auf Deutsch" in prompt


def test_writing_is_blocked_until_contradictions_are_resolved(client, scripted):
    fake = FakeAnalyst(analysis())
    llm.set_llm(fake)
    client.post(f"/api/projects/{scripted}/chapters", json={"title": "Das Licht"})

    blocked = client.post(f"/api/projects/{scripted}/chapters/1/beats")
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["code"] == "script.not_analyzed"

    review = client.post(url(scripted, "/analyze")).json()
    blocked = client.post(f"/api/projects/{scripted}/chapters/1/beats")
    assert blocked.json()["detail"] == {
        "code": "script.unresolved_contradictions",
        "params": {"count": 1},
    }
    draft = client.post(f"/api/projects/{scripted}/chapters/1/draft", json={"feedback": ""})
    assert '"code": "script.unresolved_contradictions"' in draft.text

    cid = review["analysis"]["contradictions"][0]["id"]
    empty = client.post(url(scripted, f"/contradictions/{cid}/resolve"), json={"resolution": ""})
    assert empty.status_code == 422
    resolved = client.post(
        url(scripted, f"/contradictions/{cid}/resolve"), json={"resolution": "Mara ist 45."}
    ).json()
    assert resolved["status"] == "ready"
    assert resolved["decisions"][0]["resolution"] == "Mara ist 45."

    assert client.post(f"/api/projects/{scripted}/chapters/1/beats").status_code == 200
    # The resolution is passed to the writer and takes precedence over the script
    system = system_text(fake.calls[-1]["system"])
    assert "Klärungen des Autors" in system
    assert "**Maras Alter**: Mara ist 45." in system


def test_changed_script_must_be_analysed_again(client, scripted):
    fake = FakeAnalyst(analysis(contradictions=[]))
    llm.set_llm(fake)
    assert client.post(url(scripted, "/analyze")).json()["status"] == "ready"

    client.post(
        f"/api/projects/{scripted}/script",
        files=[("files", ("plot.md", (PLOT + "\nNeu.").encode()))],
    )
    assert client.get(url(scripted)).json()["status"] == "stale"
    client.post(f"/api/projects/{scripted}/chapters", json={})
    blocked = client.post(f"/api/projects/{scripted}/chapters/1/beats")
    assert blocked.json()["detail"]["code"] == "script.changed"

    # Deleting all files means no script: nothing to check
    client.delete(f"/api/projects/{scripted}/script/plot.md")
    client.delete(f"/api/projects/{scripted}/script/figuren.md")
    assert client.get(url(scripted)).json()["status"] == "no_script"


def test_decisions_survive_reanalysis_and_can_be_withdrawn(client, scripted):
    fake = FakeAnalyst(analysis())
    llm.set_llm(fake)
    review = client.post(url(scripted, "/analyze")).json()
    cid = review["analysis"]["contradictions"][0]["id"]
    client.post(url(scripted, f"/contradictions/{cid}/resolve"), json={"resolution": "45."})

    fake.result = analysis(contradictions=[])
    again = client.post(url(scripted, "/analyze")).json()
    assert again["status"] == "ready"
    assert [d["resolution"] for d in again["decisions"]] == ["45."]
    assert "Maras Alter: 45." in fake.calls[-1]["prompt"]

    withdrawn = client.delete(url(scripted, f"/decisions/{cid}")).json()
    assert withdrawn["decisions"] == []
    assert client.delete(url(scripted, f"/decisions/{cid}")).status_code == 404


def test_dismiss_and_reopen(client, scripted):
    llm.set_llm(FakeAnalyst(analysis()))
    review = client.post(url(scripted, "/analyze")).json()
    cid = review["analysis"]["contradictions"][0]["id"]

    dismissed = client.post(url(scripted, f"/contradictions/{cid}/dismiss")).json()
    assert dismissed["status"] == "ready"
    assert dismissed["analysis"]["contradictions"][0]["status"] == "dismissed"
    assert dismissed["decisions"] == []

    reopened = client.post(url(scripted, f"/contradictions/{cid}/reopen")).json()
    assert reopened["status"] == "needs_resolution"
    missing = client.post(url(scripted, "/contradictions/nope/dismiss"))
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "script.contradiction_not_found"


def test_adopt_extracted_entities_into_bible(client, scripted):
    slug = scripted
    client.post(
        f"/api/projects/{slug}/bible",
        json={"type": "place", "name": "Skarvik", "aliases": [], "description": "Dorf."},
    )
    llm.set_llm(FakeAnalyst(analysis()))
    review = client.post(url(slug, "/analyze")).json()
    in_bible = {e["name"]: e["in_bible"] for e in review["analysis"]["extraction"]["entities"]}
    assert in_bible == {"Mara": False, "Skarvik": True}

    result = client.post(url(slug, "/entities"), json={"names": ["Mara", "Skarvik"]}).json()
    assert result == {"created": ["Mara"], "skipped": ["Skarvik"]}
    mara = next(e for e in client.get(f"/api/projects/{slug}/bible").json() if e["name"] == "Mara")
    assert mara["status"] == "confirmed"
    assert mara["aliases"] == ["Mara Lindqvist"]
    assert all(
        e["in_bible"] for e in client.get(url(slug)).json()["analysis"]["extraction"]["entities"]
    )


def test_bible_from_script_proposes_new_entities(client, scripted):
    slug = scripted
    client.post(
        f"/api/projects/{slug}/bible",
        json={"type": "place", "name": "Skarvik", "aliases": [], "description": "Dorf."},
    )
    result = analysis([])
    result["entities"][0]["attributes"] = [
        {"key": "Alter", "value": "30"},
        {"key": "alter", "value": "doppelt"},  # duplicate key is dropped
        {"key": "Beruf", "value": ""},  # empty value is dropped
    ]
    result["entities"].append(
        {"type": "term", "name": "Nebelzoll", "aliases": [], "description": "", "attributes": []}
    )
    fake = FakeAnalyst(result)
    llm.set_llm(fake)

    # Not analysed yet: the import runs the analysis first.
    imported = client.post(f"/api/projects/{slug}/bible/from-script").json()
    assert imported == {"created": ["Mara", "Nebelzoll"], "skipped": ["Skarvik"]}
    assert len(fake.calls) == 1
    entities = {e["name"]: e for e in client.get(f"/api/projects/{slug}/bible").json()}
    assert entities["Mara"]["status"] == "proposed"
    assert entities["Mara"]["attributes"] == {"Alter": "30"}
    assert entities["Mara"]["aliases"] == ["Mara Lindqvist"]
    assert entities["Skarvik"]["description"] == "Dorf."  # existing entry untouched

    # A rejected proposal is not proposed again; the current analysis is reused.
    client.delete(f"/api/projects/{slug}/bible/{entities['Nebelzoll']['id']}")
    again = client.post(f"/api/projects/{slug}/bible/from-script").json()
    assert again == {"created": [], "skipped": ["Mara", "Skarvik", "Nebelzoll"]}
    assert len(fake.calls) == 1


def test_bible_from_script_without_script(client, project):
    response = client.post(f"/api/projects/{project['slug']}/bible/from-script")
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "script.empty"


def test_analysis_without_api_key(client, scripted):
    response = client.post(url(scripted, "/analyze"))
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "llm.no_api_key"


def test_outline_proposal_is_blocked_until_contradictions_are_resolved(client, scripted):
    llm.set_llm(FakeAnalyst(analysis()))
    generate = f"/api/projects/{scripted}/outline/generate"

    blocked = client.post(generate, json={})
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["code"] == "script.not_analyzed"

    review = client.post(url(scripted, "/analyze")).json()
    blocked = client.post(generate, json={})
    assert blocked.json()["detail"]["code"] == "script.unresolved_contradictions"

    cid = review["analysis"]["contradictions"][0]["id"]
    client.post(url(scripted, f"/contradictions/{cid}/dismiss"))
    # Past the gate: the fake analyst does not know the outline task
    with pytest.raises(AssertionError, match="unexpected call"):
        client.post(generate, json={})
