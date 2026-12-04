"""M26: decision cards, i.e. resolution options of whole-book findings and the chosen fix."""

import json

from app.chapters import issues
from app.llm import client as llm
from tests.helpers.chapters import draft, sse
from tests.workflow import accept

FINDING = {
    "category": "contradiction",
    "severity": "high",
    "chapters": [1],
    "quote": "Sie zündete die Lampe an.",
    "explanation": "Die Lampe ist laut Story Bible elektrisch.",
    "suggestion": "Sie schaltet das Licht ein.",
    "options": [
        "Die Lampe ist elektrisch, Kapitel 1 anpassen",
        "  Die Lampe ist eine Öllampe,   Bible anpassen ",
        "die lampe ist elektrisch, kapitel 1 anpassen",  # duplicate, dropped
        "",
        "Vierte Option",
        "Fünfte Option",
    ],
}


def _review(client, book, claude, findings):
    def reviewer(**kwargs):
        schema = kwargs.get("schema")
        if schema and "findings" in schema["properties"]:
            return json.dumps({"findings": findings})
        return claude(**kwargs)

    llm.set_llm(reviewer)
    assert client.post(f"/api/projects/{book}/book/review", json={}).status_code == 200
    llm.set_llm(claude)
    return client.get(f"/api/projects/{book}/chapters/issues", params={"status": "open"}).json()


def _approved_chapter(client, book):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Eins", "brief": "Abend"})
    draft(client, book, 1)
    assert accept(client, book, 1).json()["status"] == "approved"


def test_findings_keep_up_to_three_clean_options(client, book, claude):
    _approved_chapter(client, book)
    issue = _review(client, book, claude, [FINDING])[0]
    assert issue["options"] == [
        "Die Lampe ist elektrisch, Kapitel 1 anpassen",
        "Die Lampe ist eine Öllampe, Bible anpassen",
        "Vierte Option",
    ]
    # A repeated review keeps the issue and updates its options
    again = _review(client, book, claude, [{**FINDING, "options": ["Nur eine"]}])[0]
    assert again["id"] == issue["id"] and again["options"] == ["Nur eine"]


def test_old_findings_without_options(client, book, claude):
    _approved_chapter(client, book)
    finding = {k: v for k, v in FINDING.items() if k != "options"}
    assert _review(client, book, claude, [finding])[0]["options"] == []


def test_fix_with_a_chosen_option(client, book, claude):
    _approved_chapter(client, book)
    issue = _review(client, book, claude, [FINDING])[0]
    choice = issue["options"][1]
    response = client.post(
        f"/api/projects/{book}/chapters/1/issues/{issue['id']}/fix", json={"choice": choice}
    )
    events = sse(response)
    assert events[-1]["type"] == "done"
    feedback = events[-1]["chapter"]["versions"][0]["feedback"]
    assert choice in feedback
    # The author's decision replaces Claude's suggestion
    assert "Sie schaltet das Licht ein." not in feedback
    assert choice in claude.stream_calls[-1]["prompt"]


def test_fix_feedback_without_choice_keeps_the_suggestion(client, book, claude):
    _approved_chapter(client, book)
    issue = issues.get_issue(book, _review(client, book, claude, [FINDING])[0]["id"])
    text = issues.fix_feedback(issue, "de")
    assert "Vorschlag: Sie schaltet das Licht ein." in text
    assert "Entscheidung des Autors" not in text
