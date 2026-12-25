"""What a new plot variant (M31) gets of the threads and setups of its original."""

import json

from tests.helpers.series import write_book
from tests.helpers.variants import add_rows, branch, rows


def test_threads_and_setups_exactly(client, project):
    """Row by row, by the rules of a deleted chapter (test_outline_delete.py), but with the dates
    of the original: adopting compares them."""
    novel = project["slug"]
    write_book(novel, [f"Text {n}." for n in range(1, 5)])

    def events(*items):
        return json.dumps([{"chapter": c, "kind": k, "note": "", "auto": True} for c, k in items])

    add_rows(
        novel,
        "plot_threads",
        {"title": "A", "status": "resolved", "events": events((1, "opened"), (4, "developed"))},
        {"title": "B", "status": "opened", "events": events((1, "resolved"), (3, "developed"))},
        {"title": "C", "proposed": 1, "status": "developed", "events": events((3, "developed"))},
        {"title": "D", "status": "resolved", "events": events((3, "opened"), (4, "resolved"))},
        {"title": "E", "proposed": 1, "events": events((2, "opened"), (3, "developed"))},
        {"title": "From the text", "proposed": 1, "tracked": 1, "events": events((3, "opened"))},
    )
    paid = {"status": "paid_off", "planted_chapter": 1}
    add_rows(
        novel,
        "setups",
        {"description": "F", **paid, "resolved_chapter": 3},
        {"description": "G", **paid, "status": "dropped", "resolved_chapter": 3},
        {"description": "H", **paid},
        {"description": "I", "planted_chapter": 4, "proposed": 1},
        {"description": "J", "planted_chapter": 4},
        {"description": "K", "planted_chapter": 5, "proposed": 1},
        {"description": "L", "proposed": 1},
        {"description": "From the text", "planted_chapter": 4, "proposed": 1, "tracked": 1},
        {"description": "Moved", "planted_chapter": 5, "proposed": 1, "tracked": 1},
    )
    slug = branch(client, novel)
    threads = "SELECT title, status, events, proposed, updated_at FROM plot_threads"
    assert rows(slug, threads) == [
        # Set by hand: the events of the original said "developed" and "resolved"
        ("A", "resolved", events((1, "opened")), 0, "2026-01-01"),
        ("B", "opened", events((1, "resolved")), 0, "2026-01-01"),
        # Planned from the script, a text only developed it
        ("C", "opened", "[]", 1, "2026-01-01"),
        ("D", "opened", "[]", 0, "2026-01-01"),
        ("E", "opened", events((2, "opened")), 1, "2026-01-01"),
    ]
    setups = "SELECT description, status, planted_chapter, resolved_chapter FROM setups"
    assert rows(slug, setups) == [
        ("F", "planted", 1, None),
        ("G", "dropped", 1, None),
        ("H", "paid_off", 1, None),
        ("I", "planted", 4, None),
        ("J", "planted", 4, None),
        ("K", "planted", 5, None),
        ("L", "planted", None, None),
        ("Moved", "planted", 5, None),
    ]
    assert rows(slug, "SELECT DISTINCT updated_at FROM setups") == [("2026-01-01",)]
