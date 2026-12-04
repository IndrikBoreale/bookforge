"""Long scripts are analysed in parts and the results merged (issue #132)."""

import json

from app.llm import client as llm
from app.script_review import chunks

PARAGRAPH = "Der Nebel liegt über Skarvik, und das Licht kreist über dem Wasser. " * 15


def long_file(marker: str, paragraphs: int = 100) -> str:
    body = [f"{PARAGRAPH}({marker} {i})" for i in range(paragraphs)]
    body.insert(paragraphs // 2, marker)
    return "\n\n".join(body)


def part_result(number: int) -> dict:
    """What the fake Claude finds in part <number>: Mara appears in every part under
    different names, the age contradiction is reported twice."""
    mara = [
        {"name": "Mara", "aliases": [], "attributes": [{"key": "Alter", "value": "30"}]},
        {"name": "Mara Lindqvist", "aliases": ["Mara"], "attributes": []},
        {
            "name": "mara",
            "aliases": ["Die Wärterin"],
            "attributes": [{"key": "Alter", "value": "45"}],
        },
    ][number - 1]
    contradiction = {
        "topic": "Maras Alter",
        "explanation": "30 oder 45?",
        "passages": [{"file": "teil3.md", "quote": "Mara, 45"}],
        "options": ["30", "45"],
    }
    return {
        "summary": f"Teil {number}.",
        "entities": [
            {"type": "character", "description": f"Wärterin (Teil {number}).", **mara},
            {
                "type": "place",
                "name": f"Ort {number}",
                "aliases": [],
                "description": "",
                "attributes": [],
            },
        ],
        "plot_points": [f"Handlung {number}"],
        "timeline": [f"Tag {number}"],
        "world_rules": ["Der Nebel verschluckt Geräusche."],
        "open_questions": [f"Frage {number}", "Wer war Maras Vorgänger?"],
        "contradictions": [contradiction] if number >= 2 else [],
    }


class PartsClaude:
    def __init__(self):
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        return json.dumps(part_result(len(self.calls)))


def test_short_script_stays_one_part():
    files = [("a.md", "Kurz.\n\nNoch kürzer."), ("b.md", "Auch kurz.")]
    assert chunks.split(files) == [files]


def test_split_at_file_and_paragraph_boundaries():
    files = [("a.md", long_file("A", 30)), ("b.md", "Klein."), ("c.md", long_file("C", 30))]
    parts = chunks.split(files, budget=12_000)
    assert len(parts) > 3
    for part in parts:
        assert sum(len(name) + len(text) + 8 for name, text in part) <= 12_000
    # Nothing is lost, pieces keep their file name and paragraphs stay whole
    for name, content in files:
        pieces = [text for part in parts for n, text in part if n == name]
        assert "\n\n".join(pieces) == content


def test_long_script_is_analysed_in_parts_and_merged(client, project):
    slug = project["slug"]
    client.post(
        f"/api/projects/{slug}/script",
        files=[
            ("files", ("teil1.md", long_file("Mara ist 30 Jahre alt").encode())),
            ("files", ("teil2.md", long_file("Mara Lindqvist am Leuchtturm").encode())),
            ("files", ("teil3.md", long_file("Mara, 45").encode())),
        ],
    )
    claude = PartsClaude()
    llm.set_llm(claude)

    review = client.post(f"/api/projects/{slug}/script-review/analyze").json()

    assert len(claude.calls) == 3
    assert len({c["system"] for c in claude.calls}) == 1
    assert len({c["prefix"] for c in claude.calls}) == 1  # Bible prefix, cached
    first, second, third = (c["prompt"] for c in claude.calls)
    assert "Mara ist 30 Jahre alt" in first and "Mara, 45" not in first
    assert "Mara, 45" in third and "Teil 3 von 3" in third
    assert "Frühere Teile" not in first
    # Later parts see a digest of earlier ones: names, traits, timeline, reported topics
    assert "Mara" in second and "Alter: 30" in second and "Tag 1" in second
    assert "Maras Alter" in third and "Tag 2" in third

    extraction = review["analysis"]["extraction"]
    mara = extraction["entities"][0]
    assert mara["name"] == "Mara"
    assert set(mara["aliases"]) == {"Mara Lindqvist", "Die Wärterin"}
    assert mara["attributes"] == {"Alter": "30"}
    assert "Teil 1" in mara["description"] and "Teil 3" in mara["description"]
    assert [e["name"] for e in extraction["entities"]] == ["Mara", "Ort 1", "Ort 2", "Ort 3"]
    assert extraction["summary"] == "Teil 1. Teil 2. Teil 3."
    assert extraction["plot_points"] == ["Handlung 1", "Handlung 2", "Handlung 3"]
    assert extraction["timeline"] == ["Tag 1", "Tag 2", "Tag 3"]
    assert extraction["world_rules"] == ["Der Nebel verschluckt Geräusche."]
    assert extraction["open_questions"] == [
        "Frage 1",
        "Wer war Maras Vorgänger?",
        "Frage 2",
        "Frage 3",
    ]
    contradictions = review["analysis"]["contradictions"]
    assert [c["topic"] for c in contradictions] == ["Maras Alter"]
    assert contradictions[0]["passages"][0]["file"] == "teil3.md"
    assert review["status"] == "needs_resolution"
