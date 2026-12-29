"""A finished book on its way into a series: its text, the fake of Claude, the upload."""

import json

from app.errors import AppError

STORY = " ".join(["Die Wellen schlugen an die Klippen."] * 20)


def book(*chapters_: str) -> str:
    return "Die Nebelküste\n\nRoman\n\n" + "\n\n".join(chapters_)


MARA = {"type": "character", "name": "Mara", "description": "Fischerin"}


def fake_llm(calls=None, fail_at=None, entities=(MARA,)):
    """Answers the calls of an import; `entities` is what every chapter suggests."""

    def fake(**kw):
        if calls is not None:
            calls.append(kw)
        if fail_at is not None and len(calls) >= fail_at:
            raise AppError(502, "llm.unavailable")
        if "schema" in kw:
            return json.dumps({"entities": list(entities)})
        return "Zusammenfassung."

    return fake


def upload(client, series, text, name="band1.md", title="Die Nebelküste"):
    return client.post(
        f"/api/series/{series}/volumes/import",
        files={"file": (name, text.encode("utf-8"), "text/markdown")},
        data={"title": title},
    )
