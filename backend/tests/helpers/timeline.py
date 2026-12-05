"""Fake Claude and book of the timeline tests (M12), also used by the activity tests."""

import json

import pytest

from app.llm import client as llm
from tests.helpers.chapters import CHAPTER_ONE, draft
from tests.helpers.llm import flat
from tests.workflow import accept


class TimelineClaude:
    """Fake Claude for the timeline: answers by schema and records all calls."""

    def __init__(self):
        self.calls = []
        self.stream_calls = []
        self.conflicts = []

    def __call__(self, **kwargs):
        self.calls.append(flat(kwargs))
        schema = kwargs.get("schema")
        prompt = kwargs["prompt"]
        if schema and "time_anchor" in schema["properties"]:
            return json.dumps(
                {
                    "time_anchor": "Tag 1, Abend",
                    "duration": "zwei Stunden",
                    "events": ["Mara entzündet das Licht", "Jonas ruft vom Hafen"],
                    "states": [
                        {
                            "name": "mara",  # case-insensitive match
                            "location": "Leuchtturm von Skarvik",
                            "condition": "Schnittwunde an der linken Hand",
                            "knowledge": "",
                            "possessions": "Schlüssel zur Lampe",
                            "relationships": "",
                            "special": "",
                        },
                        {
                            "name": "Unbekannte Person",  # not in the Bible: skipped
                            "location": "Hafen",
                            "condition": "",
                            "knowledge": "",
                            "possessions": "",
                            "relationships": "",
                            "special": "",
                        },
                    ],
                }
            )
        if schema and "conflicts" in schema["properties"]:
            return json.dumps({"conflicts": self.conflicts})
        if schema:
            return json.dumps({"entities": []})
        if "Fasse Kapitel" in prompt:
            return "Mara entzündet das Licht."
        raise AssertionError(f"Unexpected prompt: {prompt[-200:]}")

    def stream(self, **kwargs):
        self.stream_calls.append(flat(kwargs))
        yield CHAPTER_ONE


@pytest.fixture
def claude():
    fake = TimelineClaude()
    llm.set_llm(fake)
    llm.set_stream_llm(fake.stream)
    return fake


@pytest.fixture
def book(client, project):
    slug = project["slug"]
    mara = client.post(
        f"/api/projects/{slug}/bible",
        json={"type": "character", "name": "Mara Lindqvist", "aliases": ["Mara"]},
    ).json()
    return slug, mara["id"]


def approve_chapter(client, slug, number):
    if number > 1 or not client.get(f"/api/projects/{slug}/chapters").json():
        client.post(f"/api/projects/{slug}/chapters", json={"title": f"K{number}"})
    draft(client, slug, number)
    response = accept(client, slug, number)
    assert response.status_code == 200
