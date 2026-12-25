"""Shared pieces of the chapter tests: fake Claude, SSE parsing, drafting."""

import json

from tests.helpers.llm import flat
from tests.workflow import ready_to_write

CHAPTER_ONE = (
    "Mara Lindqvist stieg zum Leuchtturm hinauf.\n\n"
    "„Kommst du?“, rief Jonas Brekke vom Hafen in Skarvik.\n\n* * *\n\n"
    "Sie zündete die Lampe an."
)

SCENES = [
    {
        "title": "Leuchtturm",
        "pov": "Mara",
        "place": "Leuchtturm",
        "time": "Abend",
        "characters": ["Mara Lindqvist"],
        "summary": "Mara bereitet die Nacht vor.",
    },
    {
        "title": "Hafen",
        "pov": "Mara",
        "place": "Hafen von Skarvik",
        "time": "",
        "characters": ["Mara Lindqvist", "Jonas Brekke"],
        "summary": "Jonas ruft.",
    },
]

EMPTY_SCRIPT_ANALYSIS = {
    "summary": "",
    "entities": [],
    "plot_points": [],
    "timeline": [],
    "world_rules": [],
    "open_questions": [],
    "contradictions": [],
}


class FakeClaude:
    """Answers depending on the task in the prompt and records all calls."""

    def __init__(self, chapter_text=CHAPTER_ONE):
        self.calls = []
        self.stream_calls = []
        self.chapter_text = chapter_text
        self.entities = [
            {
                "type": "character",
                "name": "Jonas Brekke",
                "aliases": ["Jonas"],
                "description": "Fischer am Hafen.",
            },
            {"type": "place", "name": "Skarvik", "aliases": [], "description": "Hafendorf."},
            # Conflict with an existing entry: skipped
            {"type": "character", "name": "Mara", "aliases": [], "description": "Doppelt."},
        ]

    def __call__(self, **kwargs):
        self.calls.append(flat(kwargs))
        prompt = kwargs["prompt"]
        schema = kwargs.get("schema")
        if schema and "contradictions" in schema["properties"]:
            return json.dumps(EMPTY_SCRIPT_ANALYSIS)
        if schema and "scenes" in schema["properties"]:
            return json.dumps({"scenes": SCENES})
        if schema:
            return json.dumps({"entities": self.entities})
        if "Fasse Kapitel" in prompt:
            return "Mara entzündet das Licht. Jonas lädt sie ins Dorf ein.\n\nWichtige Fakten: …"
        raise AssertionError(f"Unerwarteter Prompt: {prompt[-200:]}")

    def stream(self, **kwargs):
        self.stream_calls.append(flat(kwargs))
        text = self.chapter_text
        for i in range(0, len(text), 20):
            yield text[i : i + 20]


# M25 live-view events; most tests only look at text, status, done and error
PROGRESS = {"started", "phase", "scene", "usage"}


def sse(response, progress=False):
    events = []
    for block in response.text.split("\n\n"):
        if block.startswith("data: "):
            events.append(json.loads(block[6:]))
    return events if progress else [e for e in events if e["type"] not in PROGRESS]


def draft(client, slug, number, feedback=""):
    ready_to_write(client, slug, number)
    response = client.post(
        f"/api/projects/{slug}/chapters/{number}/draft", json={"feedback": feedback}
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    return sse(response)
