"""Shared pieces of the outline tests (M11): outline answer, fake Claude, approval."""

import json

import pytest

from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.llm import client as llm
from tests.helpers.llm import flat

OUTLINE = {
    "chapters": [
        {
            "title": "Das Licht",
            "goal": "Mara entdeckt das Signal.",
            "events": "- Sturm",
            "pov": "Mara",
        },
        {
            "title": "Der Fremde",
            "goal": "Ein Fremder strandet.",
            "events": "- Wrack",
            "pov": "Mara",
        },
        {
            "title": "Die Flut",
            "goal": "Das Geheimnis wird gelüftet.",
            "events": "- Flut",
            "pov": "Jonas",
        },
    ],
    "threads": [{"title": "Das Signal", "description": "Wer sendet das Licht?"}],
    "setups": [
        {
            "description": "Ein Schlüssel im Leuchtturm",
            "payoff": "Öffnet die Truhe",
            "planted_chapter": 2,
            "payoff_chapter": 3,
        }
    ],
}


class FakeClaude:
    def __init__(self):
        self.calls = []
        self.track = {"thread_events": [], "new_threads": [], "new_setups": [], "payoffs": []}

    def __call__(self, **kwargs):
        self.calls.append(flat(kwargs))
        if "thread_events" in json.dumps(kwargs.get("schema") or {}):
            return json.dumps(self.track)
        if kwargs.get("schema"):
            return json.dumps(OUTLINE)
        return "Zusammenfassung."

    def stream(self, **kwargs):
        self.calls.append(flat(kwargs))
        yield "Kapiteltext."


@pytest.fixture
def claude():
    fake = FakeClaude()
    llm.set_llm(fake)
    llm.set_stream_llm(fake.stream)
    return fake


def approve_chapter(slug, number, text="Mara findet den Schlüssel."):
    chapters.create_chapter(slug, ChapterCreate(title=f"K{number}"))
    chapters.add_version(slug, number, text, "generated")
    chapters.mark_approved(slug, number, f"Zusammenfassung {number}")
