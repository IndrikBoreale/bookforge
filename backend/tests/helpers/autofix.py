"""Shared pieces of the auto-fix tests (M20): findings, the fake fixer, fix helpers."""

import json

from app.llm import client as llm
from tests.helpers.chapters import draft

LAMP = "Sie zündete die Lampe an."
EXPLANATION = "Die Lampe ist laut Story Bible elektrisch."
NOWHERE = "Ein Satz, den es nicht gibt."
CALL = "„Kommst du?“, rief Jonas Brekke vom Hafen in Skarvik."


def finding(chapters, quote=LAMP, quotes=(), explanation=EXPLANATION):
    return {
        "category": "contradiction",
        "severity": "high",
        "chapters": chapters,
        "quote": quote,
        "quotes": [{"chapter": n, "quote": q} for n, q in quotes],
        "explanation": explanation,
        "suggestion": "Mara schaltet das Licht ein.",
    }


class Fixer:
    """Fake Claude: the review returns the given findings, the fix proposal the given edits."""

    def __init__(self, claude, findings):
        self.claude, self.findings = claude, findings
        self.edits, self.question, self.prompts = [], "", []
        self.picks, self.locates = [], []  # Haiku pick of paragraph numbers
        # Haiku verification after accepting (slice 5)
        self.verdict, self.verifies = {"resolved": True, "note": "", "new_problems": []}, []

    def __call__(self, **kwargs):
        schema = kwargs.get("schema")
        if schema and "findings" in schema["properties"]:
            return json.dumps({"findings": self.findings})
        if schema and "paragraphs" in schema["properties"]:
            self.locates.append(kwargs)
            return json.dumps({"paragraphs": self.picks})
        if schema and "new_problems" in schema["properties"]:
            self.verifies.append(kwargs)
            return json.dumps(self.verdict)
        if schema and "needs_author" in schema["properties"]:
            self.prompts.append(kwargs["prompt"])
            return json.dumps(
                {
                    "edits": self.edits,
                    "needs_author": bool(self.question),
                    "question": self.question,
                }
            )
        return self.claude(**kwargs)


def review(client, slug, claude, findings) -> tuple[Fixer, list[dict]]:
    fixer = Fixer(claude, findings)
    llm.set_llm(fixer)
    assert client.post(f"/api/projects/{slug}/book/review", json={}).status_code == 200
    return fixer, client.get(f"/api/projects/{slug}/chapters/issues").json()


def edit(passage_id, replacement, op="replace"):
    return {"passage_id": passage_id, "op": op, "replacement": replacement, "rationale": "Licht."}


def chapter(client, book):
    client.post(f"/api/projects/{book}/chapters", json={"title": "T", "brief": "Abend"})
    draft(client, book, 1)


INSERT = "Jonas fand den Sender im Keller."


def plan(client, book):
    thread = client.post(
        f"/api/projects/{book}/threads",
        json={
            "title": "Das Signal",
            "description": "Wer sendet das Licht?",
            "events": [{"chapter": 1, "kind": "opened", "note": "Licht blinkt"}],
            "planned_resolve_chapter": 1,
        },
    ).json()
    setup = client.post(
        f"/api/projects/{book}/setups",
        json={
            "description": "Rostiger Schlüssel",
            "payoff": "Truhe",
            "planted_chapter": 1,
            "payoff_chapter": 1,
        },
    ).json()
    # Not due yet: planned for a chapter that is not written
    client.post(
        f"/api/projects/{book}/threads",
        json={"title": "Später", "planned_resolve_chapter": 5},
    )
    return thread, setup


def by_source(issues, source):
    return [i for i in issues if i["source"] == source and i["status"] == "open"]


def proposed(client, book, fixer, issue, edits):
    fixer.edits = edits
    url = f"/api/projects/{book}/autofix/issues/{issue['id']}/propose"
    return client.post(url, json={}).json()


def accept_fix(client, book, fix):
    return client.post(f"/api/projects/{book}/autofix/fixes/{fix['id']}/accept", json={}).json()
