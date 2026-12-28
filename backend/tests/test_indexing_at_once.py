"""Two approvals shortly after one another work on the same library entry (#526)."""

import threading

import numpy as np
import pytest

from app.db import connect
from app.learning import exemplars
from app.library import store as library
from app.style import passages
from tests.fixtures import DE_PARAGRAPHS, long_text
from tests.helpers.outline import approve_chapter


class FirstWaits:
    """Lets the first call of a function wait while a second run starts."""

    def __init__(self, fn):
        self.fn = fn
        self.waiting, self.go_on = threading.Event(), threading.Event()

    def __call__(self, *args):
        if not self.waiting.is_set():
            self.waiting.set()
            assert self.go_on.wait(10)
        return self.fn(*args)


def overlap(held: FirstWaits, run, before_second) -> None:
    """Two runs, the second while the first is in the middle of its work."""
    first, second = (threading.Thread(target=run, daemon=True) for _ in range(2))
    first.start()
    assert held.waiting.wait(10)
    before_second()
    second.start()
    second.join(0.5)  # Enough to finish if nothing holds it back
    held.go_on.set()
    for thread in (first, second):
        thread.join(10)
        assert not thread.is_alive()


def lengths(texts) -> np.ndarray:
    return np.array([[len(t), 1000] for t in texts], dtype=np.float32)


@pytest.mark.parametrize("repeat", [4, 30])
def test_the_newer_text_is_indexed(client, repeat, caplog):
    old, new = long_text(DE_PARAGRAPHS, 12), long_text(DE_PARAGRAPHS[:2], repeat)
    item = library.add_item("eigen.txt", old.encode(), "own").id
    held = FirstWaits(lengths)
    passages.set_embedder(held)
    path = library.item_dir(item) / library.TEXT_FILE

    overlap(held, lambda: passages.index_item(item), lambda: path.write_text(new, "utf-8"))

    with connect() as conn:
        rows = conn.execute(
            "SELECT text, vector FROM passages WHERE item_id = ? ORDER BY position", (item,)
        ).fetchall()
    assert [r["text"] for r in rows] == passages.chunk_passages(new)
    assert [r["vector"] for r in rows] == [passages.embed([r["text"]])[0].tobytes() for r in rows]
    assert library.get_item(item).index_status == "ready"
    assert not [r for r in caplog.records if r.levelname == "ERROR"]


def test_the_entry_of_a_project_has_every_approved_chapter(client, project, monkeypatch):
    slug = project["slug"]
    approve_chapter(slug, 1, "Erstes Kapitel.")
    held = FirstWaits(exemplars.compute_metrics)
    monkeypatch.setattr(exemplars, "compute_metrics", held)

    overlap(
        held, lambda: exemplars.refresh(slug), lambda: approve_chapter(slug, 2, "Zweites Kapitel.")
    )

    with connect() as conn:
        items = conn.execute("SELECT id FROM library_items WHERE source_project = ?", (slug,))
        [item] = [r["id"] for r in items]
    assert library.read_text(item) == "Erstes Kapitel.\n\nZweites Kapitel."
