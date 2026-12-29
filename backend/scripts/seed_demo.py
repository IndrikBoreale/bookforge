"""Create a demo data folder for trying BookForge offline and for the end-to-end tests.

Usage: uv run python scripts/seed_demo.py <data dir>
Then start BookForge with BOOKFORGE_DATA=<data dir> and BOOKFORGE_FAKE_LLM=true.

The demo goes through the real API with the offline fake of Claude (app/llm/fake.py), so it
never calls Claude and always matches the current data format:
- project "nebelkueste" (German fantasy) with an analysed script and Story Bible,
- an outline of four chapters with two plot threads and two setups,
- chapter 1 drafted, chapter 2 with an approved scene plan, chapters 3 and 4 planned,
- the series "nebelkueste-saga" with the project as volume 1 and a second volume,
- the English translation project "nebelkueste-en".
"""

import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PROJECT = "nebelkueste"
SERIES = "nebelkueste-saga"
SCRIPT = """# Die Nebelküste

Mara Lindqvist hütet den Leuchtturm von Skarvik. Seit ihr Vater im Nebel verschwand, hält sie
das Feuer allein am Brennen. Als fremde Schiffe vor der Küste auftauchen, muss sie entscheiden,
wem sie das Licht leiht: dem Fischer Jonas Brekke oder dem Orden der Grauen Laterne.
"""
BIBLE = [
    ("character", "Mara Lindqvist", ["Mara"], "Leuchtturmwärterin von Skarvik."),
    ("character", "Jonas Brekke", ["Jonas"], "Fischer am Hafen, Maras Jugendfreund."),
    ("place", "Skarvik", [], "Hafendorf an der Nebelküste."),
]
OUTLINE = [
    ("Das Feuer", "Mara hält das Licht allein.", "Sturmnacht; ein fremdes Schiff."),
    ("Fremde Segel", "Die Fremden kommen an Land.", "Jonas warnt Mara vor dem Orden."),
    ("Die Graue Laterne", "Der Orden fordert das Licht.", "Mara findet das Logbuch."),
    ("Nebelwende", "Mara entscheidet sich.", "Das Feuer erlischt für eine Nacht."),
]
SCENES = """1. **Sturmnacht**
   POV: Mara | Ort: Leuchtturm | Zeit: Nacht | Figuren: Mara Lindqvist
   Mara kämpft gegen den Sturm um das Licht.

2. **Das fremde Schiff**
   POV: Mara | Ort: Klippen | Zeit: Morgengrauen | Figuren: Mara Lindqvist, Jonas Brekke
   Ein Schiff ohne Flagge liegt vor Skarvik."""


def _ok(response, status: int = 200) -> Any:
    if response.status_code != status:
        raise RuntimeError(f"{response.request.url}: {response.status_code} {response.text}")
    return response.json() if response.content else None


def _run(client, path: str) -> None:
    """Adds a task to the queue and waits until it is done."""
    item = _ok(client.post(path))
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        jobs = _ok(client.get("/api/jobs"))["jobs"]
        status = next(j["status"] for j in jobs if j["queue_id"] == item["id"])
        if status == "done":
            return
        if status not in ("waiting", "running"):
            raise RuntimeError(f"{path}: {status}")
        time.sleep(0.05)
    raise RuntimeError(f"{path}: not done in time")


def seed(client) -> dict[str, str]:
    """Create the demo through `client` (a TestClient of an app with the fake installed)."""
    base = f"/api/projects/{PROJECT}"
    _ok(
        client.post(
            "/api/projects",
            json={"title": "Die Nebelküste", "genre": "fantasy", "slug": PROJECT},
        ),
        201,
    )
    files = [("files", ("plot.md", SCRIPT.encode()))]
    _ok(client.post(f"{base}/script", files=files), 201)
    for kind, name, aliases, description in BIBLE:
        entity = {"type": kind, "name": name, "aliases": aliases, "description": description}
        _ok(client.post(f"{base}/bible", json=entity), 201)
    _run(client, f"{base}/script-review/analyze")
    review = _ok(client.get(f"{base}/script-review"))
    # The fake reports contradictions; writing needs them resolved.
    for item in review["analysis"]["contradictions"]:
        if item["status"] == "open":
            resolution = {"resolution": "Es gilt die Fassung des Exposés."}
            _ok(
                client.post(
                    f"{base}/script-review/contradictions/{item['id']}/resolve", json=resolution
                )
            )

    entries = [{"title": t, "goal": g, "events": e, "pov": "Mara"} for t, g, e in OUTLINE]
    _ok(client.put(f"{base}/outline", json={"entries": entries, "target_chapters": len(entries)}))
    _ok(client.post(f"{base}/chapters/planning"))
    threads = [
        {
            "title": "Das Verschwinden des Vaters",
            "planned_open_chapter": 1,
            "planned_resolve_chapter": 4,
        },
        {"title": "Der Orden der Grauen Laterne", "planned_open_chapter": 2},
    ]
    ids = [_ok(client.post(f"{base}/threads", json=t), 201)["id"] for t in threads]
    setups = [
        {
            "description": "Das Logbuch des Vaters",
            "planted_chapter": 1,
            "payoff_chapter": 3,
            "thread_id": ids[0],
        },
        {"description": "Die erloschene Lampe", "planted_chapter": 2, "payoff_chapter": 4},
    ]
    for setup in setups:
        _ok(client.post(f"{base}/setups", json=setup), 201)

    # Chapter 1 drafted, chapter 2 plan approved, chapters 3 and 4 stay planned.
    _ok(client.patch(f"{base}/chapters/1", json={"beats": SCENES}))
    _ok(client.post(f"{base}/chapters/1/plan/approve"))
    draft = client.post(f"{base}/chapters/1/draft", json={"feedback": ""})
    if draft.status_code != 200 or '"type": "error"' in draft.text:
        raise RuntimeError(f"Drafting chapter 1 failed: {draft.text[-500:]}")
    _ok(client.post(f"{base}/chapters/2/beats"))
    _ok(client.post(f"{base}/chapters/2/plan/approve"))

    series = {"title": "Die Nebelküste-Saga", "slug": SERIES, "from_project": PROJECT}
    _ok(client.post("/api/series", json=series), 201)
    volume = _ok(
        client.post(f"/api/series/{SERIES}/volumes/next", json={"title": "Das Leuchtfeuer"}), 201
    )
    translation = _ok(client.post(f"{base}/translations"), 201)
    return {
        "project": PROJECT,
        "series": SERIES,
        "volume": volume["slug"],
        "translation": translation["slug"],
    }


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Usage: uv run python scripts/seed_demo.py <data dir>")
    data = Path(sys.argv[1]).resolve()
    if data.exists() and any(data.iterdir()):
        sys.exit(f"{data} is not empty; choose a new folder so no real data is touched.")
    os.environ["BOOKFORGE_DATA"] = str(data)
    os.environ["BOOKFORGE_FAKE_LLM"] = "true"

    from fastapi.testclient import TestClient

    from app.main import create_app

    created = seed(TestClient(create_app()))
    print(f"Demo data written to {data}: {created}")
    print(f"Start BookForge with BOOKFORGE_DATA={data} and BOOKFORGE_FAKE_LLM=true.")


if __name__ == "__main__":
    main()
